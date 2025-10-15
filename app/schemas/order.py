"""Pydantic models for orders and the order book."""

from datetime import datetime
from typing import List, Optional, Tuple, Union

from pydantic import BaseModel, Field

from .common import Direction, OrderStatus


class LimitOrderBody(BaseModel):
    """Definition of a limit order provided by the client."""

    direction: Direction
    ticker: str
    qty: int = Field(..., ge=1, description="Number of units to trade")
    price: int = Field(..., gt=0, description="Limit price per unit")


class MarketOrderBody(BaseModel):
    """Definition of a market order provided by the client."""

    direction: Direction
    ticker: str
    qty: int = Field(..., ge=1, description="Number of units to trade")


class OrderBase(BaseModel):
    """Shared fields returned for both limit and market orders."""

    id: str
    status: OrderStatus
    user_id: str
    timestamp: datetime = Field(description="Order timestamp")


class LimitOrderResponse(OrderBase):
    """Response model for a limit order."""

    body: LimitOrderBody
    filled: int = 0


class MarketOrderResponse(OrderBase):
    """Response model for a market order."""

    body: MarketOrderBody


class CreateOrderResponse(BaseModel):
    """Acknowledgement returned when a new order is created."""

    success: bool = True
    order_id: str


class OrderBookLevel(BaseModel):
    price: int
    qty: int


class OrderBook(BaseModel):
    bid_levels: List[OrderBookLevel]
    ask_levels: List[OrderBookLevel]