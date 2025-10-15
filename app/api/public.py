"""Public API endpoints not requiring authentication."""

from datetime import timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import db_session
from app.models.database import Instrument, Transaction, User
from app.schemas.instrument import InstrumentResponse
from app.schemas.order import OrderBook, OrderBookLevel
from app.schemas.transaction import TransactionResponse
from app.schemas.user import NewUserRequest, UserResponse
from app.services.trading_engine import TradingEngine

router = APIRouter(prefix="/api/v1/public", tags=["public"])


@router.post(
    "/register",
    response_model=UserResponse,
    summary="Register a new user",
    description="Create a new account and return an API key for subsequent authenticated requests.",
)
def register_user(
    new_user: NewUserRequest, db: Session = Depends(db_session)
) -> UserResponse:
    # Generate a new UUID for the user and API key
    import uuid  # import lazily to avoid circular imports
    user_id = uuid.uuid4()
    api_key = f"key-{uuid.uuid4()}"
    # Persist the user
    user = User(id=user_id, name=new_user.name, role="USER", api_key=api_key)
    db.add(user)
    db.commit()
    return UserResponse(id=str(user.id), name=user.name, role=user.role, api_key=user.api_key)


@router.get(
    "/instrument",
    response_model=List[InstrumentResponse],
    summary="List instruments",
    description="Return all available instruments."
)
def list_instruments(db: Session = Depends(db_session)) -> List[InstrumentResponse]:
    instruments = db.query(Instrument).all()
    return [InstrumentResponse(ticker=inst.ticker, name=inst.name) for inst in instruments]


@router.get(
    "/orderbook/{ticker}",
    response_model=OrderBook,
    summary="Retrieve the order book for a ticker",
    description="Aggregate outstanding limit orders into bid and ask levels."
)
def get_orderbook(
    ticker: str,
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(db_session),
) -> OrderBook:
    engine = TradingEngine(db)
    book = engine.get_orderbook(ticker, limit)
    return OrderBook(
        bid_levels=[OrderBookLevel(price=price, qty=qty) for price, qty in book["bid_levels"]],
        ask_levels=[OrderBookLevel(price=price, qty=qty) for price, qty in book["ask_levels"]],
    )


@router.get(
    "/transactions/{ticker}",
    response_model=List[TransactionResponse],
    summary="Recent trades",
    description="Return the most recent executed trades for a ticker."
)
def get_transactions(
    ticker: str,
    limit: int = Query(10, ge=1, le=100),
    db: Session = Depends(db_session),
) -> List[TransactionResponse]:
    trades = (
        db.query(Transaction)
        .filter(Transaction.ticker == ticker)
        .order_by(Transaction.timestamp.desc())
        .limit(limit)
        .all()
    )
    return [
        TransactionResponse(
            ticker=tr.ticker,
            amount=tr.amount,
            price=tr.price,
            timestamp=tr.timestamp.replace(tzinfo=timezone.utc)
            if tr.timestamp.tzinfo is None
            else tr.timestamp,
        )
        for tr in trades
    ]