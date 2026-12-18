import hmac
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user
from app.core.rate_limit import rate_limit
from app.core.security import (
    create_access_token,
    create_purpose_token,
    decode_purpose_token,
    fingerprint,
    hash_password,
    verify_password,
)
from app.database.models import ResearchProject, User
from app.database.session import get_db
from app.schemas import (
    DeleteAccountRequest,
    ForgotPasswordRequest,
    LoginRequest,
    PasswordChangeRequest,
    ProfileUpdate,
    RegisterRequest,
    ResetPasswordRequest,
    TokenRequest,
    TokenResponse,
    UserOut,
)
from app.services import email_service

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
    _send_verification(user)
    return TokenResponse(access_token=create_access_token(user.id), user=UserOut.model_validate(user))


def _link(path: str, token: str) -> str:
    return f"{get_settings().app_base_url.rstrip('/')}{path}?token={token}"


def _send_verification(user: User) -> None:
    ttl = timedelta(hours=get_settings().email_verify_ttl_hours)
    token = create_purpose_token(user.id, "verify", user.email, ttl)
    email_service.send_verification(user.email, user.full_name, _link("/verify-email", token))


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(auth_limit)])
def forgot_password(body: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Email a password-reset link. Always answers the same way, so it cannot reveal which accounts exist."""
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user is not None and user.is_active:
        ttl = timedelta(minutes=get_settings().password_reset_ttl_minutes)
        token = create_purpose_token(user.id, "reset", user.hashed_password, ttl)
        email_service.send_password_reset(user.email, user.full_name, _link("/reset-password", token))
    return {"detail": "If an account exists for this email, a reset link has been sent."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(auth_limit)])
def reset_password(body: ResetPasswordRequest, db: Session = Depends(get_db)) -> Response:
    decoded = decode_purpose_token(body.token, "reset")
    user = db.get(User, decoded[0]) if decoded else None
    # The token is bound to the password hash it was issued for, so it works only once.
    if user is None or not user.is_active or not hmac.compare_digest(decoded[1], fingerprint(user.hashed_password)):
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired. Please request a new one.")
    user.hashed_password = hash_password(body.new_password)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/verify-email/send", status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(auth_limit)])
def resend_verification(user: User = Depends(get_current_user)) -> dict:
    if user.email_verified:
        return {"detail": "Your email is already verified."}
    _send_verification(user)
    return {"detail": "Verification email sent.", "email_configured": email_service.email_configured()}


@router.post("/verify-email", response_model=UserOut, dependencies=[Depends(auth_limit)])
def verify_email(body: TokenRequest, db: Session = Depends(get_db)) -> User:
    decoded = decode_purpose_token(body.token, "verify")
    user = db.get(User, decoded[0]) if decoded else None
    if user is None or not hmac.compare_digest(decoded[1], fingerprint(user.email)):
        raise HTTPException(status_code=400, detail="This verification link is invalid or has expired.")
    if not user.email_verified:
        user.email_verified = True
        user.email_verified_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
    return user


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
