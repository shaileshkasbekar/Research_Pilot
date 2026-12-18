"""Uploaded documents: upload, list and delete. A document is attached to a research
project when the user starts research with it, and becomes one of its sources."""
import hashlib

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.database.models import Document, User
from app.database.session import get_db
from app.schemas import DocumentOut
from app.services.documents import DocumentError, extract_document

router = APIRouter(prefix="/api/documents", tags=["documents"])
upload_limit = rate_limit("upload", "research_rate_limit_per_minute")


def document_out(doc: Document) -> DocumentOut:
    out = DocumentOut.model_validate(doc)
    out.chars = len(doc.text or "")
    return out


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(upload_limit)])
async def upload_document(
    file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)  # never read more than the limit into memory
    filename = (file.filename or "document").replace("\\", "/").split("/")[-1][:255] or "document"
    try:
        extracted = extract_document(filename, data)
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    doc = Document(
        owner_id=user.id,
        filename=filename,
        content_type=extracted.content_type,
        size_bytes=len(data),
        pages=extracted.pages,
        text=extracted.text,
        text_hash=hashlib.sha256(extracted.text.encode("utf-8")).hexdigest(),
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return document_out(doc)


@router.get("", response_model=list[DocumentOut])
def list_documents(
    unused: bool = Query(default=False, description="Only documents not yet used by a research project"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = select(Document).where(Document.owner_id == user.id)
    if unused:
        query = query.where(Document.project_id.is_(None))
    return [document_out(d) for d in db.scalars(query.order_by(Document.id.desc()).limit(100)).all()]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None or doc.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.project_id is not None:
        raise HTTPException(status_code=409, detail="This document is part of a research project; delete the project instead")
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
