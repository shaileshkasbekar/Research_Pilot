"""Text extraction for uploaded documents (PDF, Word .docx, plain text / Markdown).

The extracted text is treated exactly like a web page: it is cleaned by the same
prompt-injection sanitizer, and later becomes one research source whose claims are
extracted, quoted and verified like any other source.
"""
import io
from dataclasses import dataclass

from app.config import get_settings
from app.tools.sanitize import sanitize_web_content

ALLOWED = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
}
MIN_TEXT = 200


class DocumentError(ValueError):
    """The file cannot be used (wrong type, too large, no readable text...)."""


@dataclass
class ExtractedDocument:
    text: str
    content_type: str
    pages: int | None
    injections_removed: int


def _extension(filename: str) -> str:
    dot = filename.rfind(".")
    return filename[dot:].lower() if dot != -1 else ""


def _pdf_text(data: bytes) -> tuple[str, int]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentError("This PDF is password-protected. Remove the password and upload it again.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except DocumentError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise DocumentError(f"This PDF could not be read ({exc.__class__.__name__}).") from exc
    return "\n\n".join(pages), len(pages)


def _docx_text(data: bytes) -> str:
    from docx import Document as DocxDocument

    try:
        doc = DocxDocument(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - python-docx raises several zip/xml errors
        raise DocumentError("This Word file could not be read.") from exc
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text for cell in row.cells))
    return "\n".join(parts)


def extract_document(filename: str, data: bytes) -> ExtractedDocument:
    settings = get_settings()
    ext = _extension(filename)
    if ext not in ALLOWED:
        raise DocumentError("Only PDF, Word (.docx), .txt and .md files can be uploaded.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise DocumentError(f"The file is larger than {settings.max_upload_mb} MB.")
    if not data:
        raise DocumentError("The file is empty.")

    pages = None
    # Check the real file type from its first bytes, not only the name.
    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise DocumentError("This file is not a valid PDF.")
        raw, pages = _pdf_text(data)
    elif ext == ".docx":
        if not data.startswith(b"PK"):
            raise DocumentError("This file is not a valid Word (.docx) document.")
        raw = _docx_text(data)
    else:
        if b"\x00" in data[:4096]:
            raise DocumentError("This does not look like a text file.")
        raw = data.decode("utf-8", errors="replace")

    text, removed = sanitize_web_content(raw, settings.max_document_chars)
    if len(text) < MIN_TEXT:
        hint = " Scanned PDFs (pictures of pages) have no text layer and need OCR first." if ext == ".pdf" else ""
        raise DocumentError("The file contains too little readable text." + hint)
    return ExtractedDocument(text=text, content_type=ALLOWED[ext], pages=pages, injections_removed=removed)
