"""Authentication and authorization utilities.

The service uses a simple token-based authentication scheme. Clients
obtain an API key upon registration via the public API. For all
subsequent authenticated requests, the client must include the key in
the ``Authorization`` header using the format ``TOKEN <api_key>``. A
single administrator key is configured via the environment. No JWT or
OAuth flows are implemented in this sample project.
"""

from typing import Optional

from fastapi import Header, HTTPException, Depends, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.database import User, get_db


def parse_authorization_header(header_value: Optional[str]) -> str:
    """Parse the ``Authorization`` header and return the API key.

    The expected format is ``TOKEN <api_key>``. If the header is missing or
    malformed a 401 error is raised.
    """
    if not header_value:
        # No auth header provided, treat as unauthenticated
        return ""

    try:
        token_type, api_key = header_value.split(" ", 1)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authorization header format",
        )
    if token_type != "TOKEN":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type; expected 'TOKEN'",
        )
    return api_key


def get_current_user(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> Optional[User]:
    """Return the ``User`` associated with the provided API key.

    If no API key is provided this function returns ``None``. If the
    provided key is invalid a 401 error is raised.
    """
    api_key = parse_authorization_header(authorization)
    if not api_key:
        return None
    # Allow the admin token to authenticate as the admin user, even if not
    # persisted in the database. If the token does not exist, fall back to
    # the database lookup.
    if api_key == settings.admin_token:
        # Emulate an admin user record; the admin may not exist in the DB
        return User(
            id=None,  # type: ignore[assignment]
            name="Admin",
            role="ADMIN",
            api_key=api_key,
        )
    user = db.query(User).filter(User.api_key == api_key).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
    return user


def require_auth(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> User:
    """Return the authenticated user or raise a 401 error.

    This dependency ensures that a valid API key was provided.
    """
    user = get_current_user(authorization, db)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization required",
        )
    return user


def require_admin(
    authorization: Optional[str] = Header(None), db: Session = Depends(get_db)
) -> User:
    """Ensure the caller is an administrator.

    The administrator is identified by the API key specified via the
    ``ADMIN_TOKEN`` environment variable. The admin may or may not have a
    backing row in the database. If the caller is not the admin a 403
    error is raised.
    """
    user = get_current_user(authorization, db)
    if not user or user.role != "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return user