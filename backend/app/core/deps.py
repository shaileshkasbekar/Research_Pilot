"""FastAPI dependencies shared by routes."""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.models import ResearchProject, User
from app.database.session import get_db

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    user_id = decode_access_token(creds.credentials)
    if user_id is None:
        raise unauthorized
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized
    return user


def get_owned_project(project_id: int, user: User, db: Session) -> ResearchProject:
    """Authorization: a user may only access their own projects.

    Returns 404 (not 403) so we do not reveal which project ids exist.
    """
    project = db.get(ResearchProject, project_id)
    if project is None or project.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Research project not found")
    return project
