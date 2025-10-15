"""Database setup and SQLAlchemy models.

This module defines the SQLAlchemy ORM models used by the application and
provides a session factory for interacting with the database. When the
application starts it will call ``create_all`` to create missing tables.

The model layer deliberately uses synchronous SQLAlchemy. Although
asynchronous database interaction can improve throughput under heavy
concurrency, synchronous access simplifies the code and is sufficient
for this learning project. If you plan to deploy this service at
scale, consider migrating to the async APIs provided by SQLAlchemy
2.0.
"""

import uuid
from datetime import datetime
from typing import Generator

from sqlalchemy import (
    create_engine,
    Column,
    String,
    Integer,
    DateTime,
    ForeignKey,
    Float,
    UniqueConstraint,
    event,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, Session

from app.core.config import settings


# Create a synchronous engine for PostgreSQL. The connection URI is read
# from the environment. ``pool_pre_ping`` helps recover from dropped
# connections.
engine = create_engine(
    settings.database_url, pool_pre_ping=True, future=True, echo=False
)

# Configure a scoped session factory. Sessions are not thread-safe but
# FastAPI creates a new session per request by default through dependency
# injection.
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


class User(Base):
    """Application user.

    A user has a unique API key used for authentication and an associated
    role. Two roles exist: ``USER`` and ``ADMIN``. Balances and orders
    depend on the user.
    """

    __tablename__ = "users"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    role = Column(String, default="USER")  # "USER" or "ADMIN"
    api_key = Column(String, unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    balances = relationship("Balance", back_populates="user", cascade="all, delete-orphan")
    orders = relationship("Order", back_populates="user", cascade="all, delete-orphan")


class Instrument(Base):
    """Tradeable instrument such as a currency or stock.

    Instruments are uniquely identified by their ticker. The default type
    is ``STOCK`` but other types may be stored. Transactions and orders
    reference instruments.
    """

    __tablename__ = "instruments"

    ticker = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    type = Column(String, default="STOCK")
    created_at = Column(DateTime, default=datetime.utcnow)

    orders = relationship("Order", back_populates="instrument", cascade="all, delete-orphan")
    transactions = relationship(
        "Transaction", back_populates="instrument", cascade="all, delete-orphan"
    )


class Balance(Base):
    """Balance of a specific instrument held by a user.

    The composite primary key prevents duplicate rows per (user, ticker).
    The ``amount`` is stored as an integer representing whole units.
    """

    __tablename__ = "balances"

    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    ticker = Column(String, ForeignKey("instruments.ticker"), primary_key=True)
    amount = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="balances")
    instrument = relationship("Instrument")


class Order(Base):
    """Order placed by a user.

    Orders can be either ``LIMIT`` or ``MARKET`` and may represent a
    request to buy or sell an instrument. The ``filled`` quantity
    captures the portion of the order that has already executed.
    """

    __tablename__ = "orders"

    id = Column(PG_UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    ticker = Column(String, ForeignKey("instruments.ticker"), nullable=False)
    direction = Column(String, nullable=False)  # "BUY" or "SELL"
    qty = Column(Integer, nullable=False)
    price = Column(Integer, nullable=True)  # price is null for market orders
    status = Column(String, default="NEW")  # NEW, EXECUTED, PARTIALLY_EXECUTED, CANCELLED
    filled = Column(Integer, default=0)
    order_type = Column(String, nullable=False)  # "LIMIT" or "MARKET"
    timestamp = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="orders")
    instrument = relationship("Instrument", back_populates="orders")


class Transaction(Base):
    """A completed trade between a buyer and seller.

    The ``amount`` and ``price`` capture the executed quantity and price per
    unit. ``buyer_id`` and ``seller_id`` reference the participating
    users. This table grows over time and may be pruned or archived in
    production deployments.
    """

    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String, ForeignKey("instruments.ticker"), nullable=False)
    amount = Column(Integer, nullable=False)
    price = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    buyer_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"))
    seller_id = Column(PG_UUID(as_uuid=True), ForeignKey("users.id"))

    instrument = relationship("Instrument", back_populates="transactions")
    buyer = relationship("User", foreign_keys=[buyer_id])
    seller = relationship("User", foreign_keys=[seller_id])


def get_db() -> Generator[Session, None, None]:
    """Yield a new database session for a request.

    Sessions are scoped to individual requests. They are committed or rolled
    back in the route handlers. The session is closed automatically when
    the request is finished.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_all() -> None:
    """Create all database tables.

    This helper is invoked during application startup. It ensures the
    database schema exists before the API begins handling requests. In
    production deployments you should use Alembic migrations instead of
    calling ``create_all`` directly.
    """
    Base.metadata.create_all(bind=engine)