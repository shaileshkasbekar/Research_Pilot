"""Password hashing (bcrypt), JWT access tokens, stream tokens and email-link tokens."""
import hashlib
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import get_settings


def hash_password(password: str) -> str:
    # bcrypt only uses the first 72 bytes; we enforce a max length at the API layer.
    return bcrypt.hashpw(password.encode("utf-8")[:72], bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:72], hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "typ": "access",
        "iat": now,
        "exp": now + timedelta(minutes=s.access_token_expire_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> int | None:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]})
        # Tokens issued before v2 carry no "typ"; anything else (e.g. a stream token) is rejected.
        if payload.get("typ", "access") != "access":
            return None
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def create_stream_token(user_id: int, project_id: int) -> str:
    """Short-lived token for one project's live event stream.

    Browsers' EventSource cannot send an Authorization header, so the stream URL carries
    this token instead. It is scoped to a single project, expires quickly and cannot be
    used as a login token.
    """
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "typ": "stream",
        "pid": project_id,
        "iat": now,
        "exp": now + timedelta(seconds=s.stream_token_ttl_seconds),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_stream_token(token: str, project_id: int) -> int | None:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]})
        if payload.get("typ") != "stream" or payload.get("pid") != project_id:
            return None
        return int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


# ---------------------------------------------------------------- one-purpose tokens (email links)
def fingerprint(value: str) -> str:
    """Short hash of a value the token depends on (password hash, email address)."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def create_purpose_token(user_id: int, purpose: str, bound_to: str, ttl: timedelta) -> str:
    """Signed link token for "reset" (password reset) or "verify" (email verification).

    `bound_to` is fingerprinted into the token: a reset token is bound to the current password
    hash, so it stops working once the password changes (single use); a verification token is
    bound to the email address it was sent to.
    """
    s = get_settings()
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "typ": purpose, "fp": fingerprint(bound_to), "iat": now, "exp": now + ttl}
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_purpose_token(token: str, purpose: str) -> tuple[int, str] | None:
    s = get_settings()
    try:
        payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub"]})
        if payload.get("typ") != purpose or not payload.get("fp"):
            return None
        return int(payload["sub"]), str(payload["fp"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
