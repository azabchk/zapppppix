"""Common dependency utilities for API endpoints.

This module contains reusable dependency functions for injecting common
objects such as the database session, authenticated user and request
logger into route handlers.
"""

from typing import Optional, Generator

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user, require_auth as _require_auth, require_admin as _require_admin
from app.models.database import get_db, User
from app.core.logging import get_logger


def db_session() -> Generator[Session, None, None]:
    """Dependency that yields a SQLAlchemy session."""
    yield from get_db()


def current_user(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> Optional[User]:
    """Return the currently authenticated user or ``None``.

    If no ``Authorization`` header is provided the result is ``None``. If the
    token format is invalid or the API key is unknown an HTTP 401 error
    is raised.
    """
    return get_current_user(authorization, db)


def require_auth(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> User:
    """Require that the caller is an authenticated user."""
    return _require_auth(authorization, db)


def require_admin(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> User:
    """Require that the caller is an administrator."""
    return _require_admin(authorization, db)


def request_logger(request: Request) -> object:
    """Return a logger augmented with the current request ID.

    Use this dependency in route handlers to log messages tied to the
    request. See :mod:`app.core.logging` for details.
    """
    return get_logger(request)