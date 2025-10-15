"""Environment-based configuration for the Zab‑Dam application.

This module reads configuration values from environment variables and
provides a ``Settings`` object with sensible defaults. A minimal
implementation is used instead of Pydantic's ``BaseSettings`` to avoid
introducing additional runtime dependencies.
"""

import os
from functools import lru_cache
from typing import List


class Settings:
    """Read-only application settings loaded from environment variables."""

    def __init__(self) -> None:
        # Connection URI for the PostgreSQL database
        self.database_url: str = os.getenv(
            "DATABASE_URL", "postgresql://postgres:postgres@db:5432/zapppppix"
        )
        # Admin API token used for privileged endpoints
        self.admin_token: str = os.getenv("ADMIN_TOKEN", "change-me-admin-token")
        # Logging level
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")
        # Rate limiting: maximum requests per minute per key
        try:
            self.rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "60"))
        except ValueError:
            self.rate_limit_per_minute = 60
        # CORS allowed origins (comma separated), '*' means any
        origins = os.getenv("ALLOWED_ORIGINS", "*")
        if origins == "*" or not origins:
            self.allowed_origins: List[str] = ["*"]
        else:
            self.allowed_origins = [o.strip() for o in origins.split(",") if o.strip()]


@lru_cache()
def get_settings() -> Settings:
    """Return a cached ``Settings`` instance."""
    return Settings()


settings: Settings = get_settings()