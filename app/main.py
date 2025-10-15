"""FastAPI application instance.

This module instantiates the FastAPI app, attaches middleware, registers
routers and performs start-up tasks such as database initialisation
and seeding. It is the entry point used by the Uvicorn server.
"""

import asyncio
import uuid

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import RequestIDMiddleware, logger
from app.core.rate_limit import RateLimiterMiddleware
from app.models.database import Balance, Instrument, User, create_all, engine, SessionLocal
from app.api.health import router as health_router
from app.api.public import router as public_router
from app.api.balance import router as balance_router
from app.api.orders import router as orders_router
from app.api.admin import router as admin_router


def create_app() -> FastAPI:
    """Construct the FastAPI application."""
    app = FastAPI(
        title="ZAPPPPPIX",
        description="Azab Adam URFU.",
        version="1.0.0",
    )

    # Middleware: request ID injection and logging
    app.add_middleware(RequestIDMiddleware)
    # Middleware: naive rate limiting
    app.add_middleware(RateLimiterMiddleware)
    # Middleware: CORS (allow all origins by default)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register routers
    app.include_router(health_router)
    app.include_router(public_router)
    app.include_router(balance_router)
    app.include_router(orders_router)
    app.include_router(admin_router)

    @app.on_event("startup")
    async def startup_event() -> None:
        """Initialise the database schema and seed base data."""
        # Ensure tables exist
        create_all()
        # Seed default admin user and base instruments
        with SessionLocal() as session:
            # Create admin user if not present
            existing_admin = (
                session.query(User)
                .filter(User.api_key == settings.admin_token)
                .first()
            )
            if not existing_admin:
                admin = User(
                    id=uuid.uuid4(),
                    name="Admin",
                    role="ADMIN",
                    api_key=settings.admin_token,
                )
                session.add(admin)
                logger.info("Created default admin user", extra={"request_id": "init"})
            # Seed currencies RUB and USD
            for ticker, name, type_ in [
                ("RUB", "Russian Ruble", "CURRENCY"),
                ("USD", "US Dollar", "CURRENCY"),
            ]:
                inst = (
                    session.query(Instrument)
                    .filter(Instrument.ticker == ticker)
                    .first()
                )
                if not inst:
                    session.add(Instrument(ticker=ticker, name=name, type=type_))
                    logger.info(f"Seeded instrument {ticker}", extra={"request_id": "init"})
            session.commit()

    return app


app = create_app()