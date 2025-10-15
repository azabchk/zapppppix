"""Administrative API endpoints."""

import uuid
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api.deps import db_session, require_admin
from app.models.database import Balance, Instrument, Order, Transaction, User
from app.schemas.admin import DepositWithdrawRequest
from app.schemas.common import OkResponse
from app.schemas.instrument import InstrumentRequest

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


@router.post(
    "/instrument",
    response_model=OkResponse,
    summary="Create a new instrument",
    description="Add a new trading instrument. Requires admin privileges.",
)
def add_instrument(
    request: InstrumentRequest,
    _admin=Depends(require_admin),
    db: Session = Depends(db_session),
) -> OkResponse:
    existing = db.query(Instrument).filter(Instrument.ticker == request.ticker).first()
    if existing:
        raise HTTPException(status_code=400, detail="Instrument already exists")
    instrument = Instrument(ticker=request.ticker, name=request.name)
    db.add(instrument)
    db.commit()
    return OkResponse(success=True)


@router.delete(
    "/instrument/{ticker}",
    response_model=OkResponse,
    summary="Remove an instrument",
    description="Delete an instrument and all associated orders/balances/transactions.",
)
def delete_instrument(
    ticker: str = Path(..., description="Ticker symbol"),
    _admin=Depends(require_admin),
    db: Session = Depends(db_session),
) -> OkResponse:
    inst = db.query(Instrument).filter(Instrument.ticker == ticker).first()
    if not inst:
        raise HTTPException(status_code=404, detail="Instrument not found")
    # Remove balances, orders and transactions for this ticker
    db.query(Balance).filter(Balance.ticker == ticker).delete()
    db.query(Order).filter(Order.ticker == ticker).delete()
    db.query(Transaction).filter(Transaction.ticker == ticker).delete()
    db.delete(inst)
    db.commit()
    return OkResponse(success=True)


@router.post(
    "/balance/deposit",
    response_model=OkResponse,
    summary="Deposit funds",
    description="Credit a user's balance for a given instrument.",
)
def deposit(
    request: DepositWithdrawRequest,
    _admin=Depends(require_admin),
    db: Session = Depends(db_session),
) -> OkResponse:
    try:
        uuid.UUID(request.user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id format")
    user = db.query(User).filter(User.id == request.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    instrument = db.query(Instrument).filter(Instrument.ticker == request.ticker).first()
    if not instrument:
        raise HTTPException(status_code=404, detail="Instrument not found")
    # Upsert balance
    balance = (
        db.query(Balance)
        .filter(Balance.user_id == request.user_id, Balance.ticker == request.ticker)
        .first()
    )
    if not balance:
        balance = Balance(
            user_id=request.user_id, ticker=request.ticker, amount=request.amount
        )
        db.add(balance)
    else:
        balance.amount += request.amount
    db.commit()
    return OkResponse(success=True)


@router.post(
    "/balance/withdraw",
    response_model=OkResponse,
    summary="Withdraw funds",
    description="Debit a user's balance for a given instrument.",
)
def withdraw(
    request: DepositWithdrawRequest,
    _admin=Depends(require_admin),
    db: Session = Depends(db_session),
) -> OkResponse:
    try:
        uuid.UUID(request.user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id format")
    balance = (
        db.query(Balance)
        .filter(Balance.user_id == request.user_id, Balance.ticker == request.ticker)
        .first()
    )
    if not balance or balance.amount < request.amount:
        raise HTTPException(status_code=400, detail="Insufficient funds")
    balance.amount -= request.amount
    db.commit()
    return OkResponse(success=True)


@router.delete(
    "/user/{user_id}",
    response_model=OkResponse,
    summary="Delete a user",
    description="Remove a user and all their data from the system.",
)
def delete_user(
    user_id: str = Path(..., description="Identifier of the user"),
    _admin=Depends(require_admin),
    db: Session = Depends(db_session),
) -> OkResponse:
    try:
        uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid user_id format")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    # Remove all related data
    db.query(Transaction).filter(
        (Transaction.buyer_id == user.id) | (Transaction.seller_id == user.id)
    ).delete()
    db.query(Balance).filter(Balance.user_id == user.id).delete()
    db.query(Order).filter(Order.user_id == user.id).delete()
    db.delete(user)
    db.commit()
    return OkResponse(success=True)