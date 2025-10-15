"""Pydantic models for completed trades."""

from datetime import datetime
from pydantic import BaseModel, Field


class TransactionResponse(BaseModel):
    ticker: str
    amount: int
    price: int
    timestamp: datetime = Field(description="Time of the trade execution")