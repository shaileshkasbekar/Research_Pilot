from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import create_access_token, hash_password, verify_password
from app.database.models import ResearchProject, User
from app.database.session import get_db
from app.schemas import (
    DeleteAccountRequest,
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdate,
    RegisterRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])
auth_limit = rate_limit("auth", "auth_rate_limit_per_minute")


@router.post(
    "/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(auth_limit)]
)
def register(body: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=email, full_name=body.full_name, hashed_password=hash_password(body.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(auth_limit)])
def login(body: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # Same error for unknown email and wrong password: do not reveal which accounts exist.
    if user is None or not verify_password(body.password, user.hashed_password) or not user.is_active:
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return TokenResponse(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(body: ProfileUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    user.full_name = body.full_name
    db.commit()
    db.refresh(user)
    return user


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(auth_limit)])
def change_password(
    body: PasswordChangeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    if not verify_password(body.current_password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Your current password is incorrect")
    if body.current_password == body.new_password:
        raise HTTPException(status_code=400, detail="The new password must be different from the current one")
    user.hashed_password = hash_password(body.new_password)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(auth_limit)])
def delete_account(
    body: DeleteAccountRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> Response:
    """Permanently delete the account and all research (requires the password)."""
    if not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=400, detail="Password is incorrect")
    active = db.scalar(
        select(ResearchProject.id).where(
            ResearchProject.owner_id == user.id, ResearchProject.status.in_(("queued", "planning", "running"))
        )
    )
    if active:
        raise HTTPException(status_code=409, detail="Cancel your running research before deleting the account")
    project_ids = list(db.scalars(select(ResearchProject.id).where(ResearchProject.owner_id == user.id)))
    db.delete(user)
    db.commit()
    try:
        from app.rag.vector_store import VectorStore

        store = VectorStore()
        for pid in project_ids:
            store.delete_project(pid)
    except Exception:  # noqa: BLE001 - vector cleanup is best-effort
        pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)
