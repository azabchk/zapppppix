"""Shared pydantic models and enumerations.

This module defines common enumerations and base classes used by other
schemas. Separating these definitions simplifies the schema modules
and avoids circular import dependencies.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field


class Direction(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(str, Enum):
    NEW = "NEW"
    EXECUTED = "EXECUTED"
    PARTIALLY_EXECUTED = "PARTIALLY_EXECUTED"
    CANCELLED = "CANCELLED"


class UserRole(str, Enum):
    USER = "USER"
    ADMIN = "ADMIN"


class OkResponse(BaseModel):
    """A simple acknowledgement wrapper used by several endpoints."""

    success: bool = True