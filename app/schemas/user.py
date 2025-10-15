"""Pydantic models for user accounts."""

from pydantic import BaseModel, Field

from .common import UserRole


class NewUserRequest(BaseModel):
    """Payload for registering a new user."""

    name: str = Field(..., min_length=3, max_length=64, description="User display name")


class UserResponse(BaseModel):
    """Representation of a user returned to clients."""

    id: str
    name: str
    role: UserRole
    api_key: str