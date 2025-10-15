"""Pydantic models for administrative operations."""

from pydantic import BaseModel, Field


class DepositWithdrawRequest(BaseModel):
    user_id: str = Field(..., description="Identifier of the user")
    ticker: str = Field(..., description="Ticker symbol of the instrument")
    amount: int = Field(..., gt=0, description="Amount to deposit or withdraw")