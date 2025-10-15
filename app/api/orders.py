"""Endpoints for placing and managing orders."""

import uuid
from typing import List, Optional, Union

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.orm import Session

from app.api.deps import db_session, require_auth
from app.models.database import Balance, Order
from app.schemas.order import (
    CreateOrderResponse,
    LimitOrderBody,
    LimitOrderResponse,
    MarketOrderBody,
    MarketOrderResponse,
    OrderStatus,
)
from app.services.trading_engine import TradingEngine

router = APIRouter(prefix="/api/v1", tags=["orders"])


@router.post(
    "/order",
    summary="Submit a new order",
    response_model=CreateOrderResponse,
    description="Place a market or limit order. Requires authentication.",
)
async def create_order(
    body: Union[LimitOrderBody, MarketOrderBody],
    user=Depends(require_auth),
    db: Session = Depends(db_session),
) -> CreateOrderResponse:
    engine = TradingEngine(db)
    try:
        order_id = await engine.create_order(user, body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return CreateOrderResponse(success=True, order_id=order_id)


@router.get(
    "/order",
    summary="List your orders",
    response_model=List[Union[LimitOrderResponse, MarketOrderResponse]],
    description="Return all orders created by the authenticated user.",
)
def list_orders(user=Depends(require_auth), db: Session = Depends(db_session)) -> List[Union[LimitOrderResponse, MarketOrderResponse]]:
    orders = db.query(Order).filter(Order.user_id == user.id).all()
    result: List[Union[LimitOrderResponse, MarketOrderResponse]] = []
    for order in orders:
        base = dict(
            id=str(order.id),
            status=OrderStatus(order.status),
            user_id=str(order.user_id),
            timestamp=order.timestamp,
        )
        if order.order_type == "LIMIT":
            body = LimitOrderBody(
                direction=order.direction,
                ticker=order.ticker,
                qty=order.qty,
                price=order.price,
            )
            result.append(LimitOrderResponse(**base, body=body, filled=order.filled))
        else:
            body = MarketOrderBody(
                direction=order.direction, ticker=order.ticker, qty=order.qty
            )
            result.append(MarketOrderResponse(**base, body=body))
    return result


@router.get(
    "/order/{order_id}",
    summary="Get order details",
    response_model=Union[LimitOrderResponse, MarketOrderResponse],
    description="Return a single order by its identifier.",
)
def get_order(
    order_id: str = Path(..., description="Identifier of the order"),
    user=Depends(require_auth),
    db: Session = Depends(db_session),
) -> Union[LimitOrderResponse, MarketOrderResponse]:
    try:
        uuid.UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order_id format")
    order = (
        db.query(Order)
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    base = dict(
        id=str(order.id),
        status=OrderStatus(order.status),
        user_id=str(order.user_id),
        timestamp=order.timestamp,
    )
    if order.order_type == "LIMIT":
        body = LimitOrderBody(
            direction=order.direction,
            ticker=order.ticker,
            qty=order.qty,
            price=order.price,
        )
        return LimitOrderResponse(**base, body=body, filled=order.filled)
    body = MarketOrderBody(direction=order.direction, ticker=order.ticker, qty=order.qty)
    return MarketOrderResponse(**base, body=body)


@router.delete(
    "/order/{order_id}",
    summary="Cancel an order",
    response_model=dict,
    description="Cancel an open order. Returns success=true on success.",
)
def cancel_order(
    order_id: str = Path(..., description="Identifier of the order"),
    user=Depends(require_auth),
    db: Session = Depends(db_session),
) -> dict:
    try:
        uuid.UUID(order_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order_id format")
    engine = TradingEngine(db)
    if engine.cancel_order(order_id, user):
        return {"success": True}
    raise HTTPException(status_code=404, detail="Order not found or cannot be cancelled")