"""Balance-related endpoints."""

from typing import Dict, Optional

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from app.api.deps import db_session, require_auth
from app.models.database import Balance

router = APIRouter(prefix="/api/v1", tags=["balance"])


@router.get(
    "/balance",
    summary="Retrieve account balances",
    description="Return the current balances for all instruments held by the authenticated user.",
    response_model=Dict[str, int],
)
def get_balances(user=Depends(require_auth), db: Session = Depends(db_session)) -> Dict[str, int]:
    balances = (
        db.query(Balance)
        .filter(Balance.user_id == user.id)
        .all()
    )
    return {bal.ticker: bal.amount for bal in balances}