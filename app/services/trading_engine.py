"""Order matching engine.

This module contains the core business logic for matching buy and sell
orders. It accepts new orders from API endpoints, persists them to the
database and attempts to match them against existing orders. Completed
trades result in transaction records and balance updates. Concurrency is
controlled via an asyncio lock to prevent race conditions when
concurrent requests modify balances.

The matching algorithm implemented here is intentionally simple: it
matches orders strictly on price/time priority and executes entire
fills whenever possible. In a real exchange engine you would want to
implement more sophisticated order book management, market data
generation and risk controls.
"""

import asyncio
import random
import uuid
from datetime import datetime
from typing import Dict, List, Optional, Tuple, Union

from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.logging import logger
from app.models.database import (
    Balance,
    Instrument,
    Order,
    Transaction,
    User,
)
from app.schemas.order import (
    LimitOrderBody,
    MarketOrderBody,
)


# Global lock used to serialise balance updates. Without this lock the
# concurrent execution of multiple trades can corrupt account balances due
# to race conditions. Although this simple lock will reduce throughput it
# suffices for a toy engine. Consider using database row level locking
# or serialisable isolation in production.
balance_update_lock: asyncio.Lock = asyncio.Lock()


class TradingEngine:
    """High-level trading engine for order matching and balance updates."""

    def __init__(self, db: Session) -> None:
        self.db = db

    async def create_order(
        self, user: User, order_data: Union[LimitOrderBody, MarketOrderBody]
    ) -> str:
        """Persist a new order and attempt to match it against the order book.

        Parameters
        ----------
        user:
            The user placing the order. Their balances will be checked to
            ensure sufficient funds exist.
        order_data:
            The order definition as submitted by the client.

        Returns
        -------
        str
            The unique identifier of the newly created order.
        """
        # Verify instrument exists
        instrument = self.db.query(Instrument).filter(
            Instrument.ticker == order_data.ticker
        ).first()
        if not instrument:
            raise ValueError("Instrument not found")

        # Pre-check balances for buy and sell orders
        if order_data.direction == "BUY":
            # Market orders use price=1 as a fallback for estimating cost
            expected_price = getattr(order_data, "price", 1) or 1
            total_cost = order_data.qty * expected_price
            rub_balance = (
                self.db.query(Balance)
                .filter(Balance.user_id == user.id, Balance.ticker == "RUB")
                .first()
            )
            if not rub_balance or rub_balance.amount < total_cost:
                raise ValueError("Insufficient funds to buy")
        else:  # SELL
            asset_balance = (
                self.db.query(Balance)
                .filter(Balance.user_id == user.id, Balance.ticker == order_data.ticker)
                .first()
            )
            if not asset_balance or asset_balance.amount < order_data.qty:
                raise ValueError("Insufficient asset quantity to sell")

        order_id = str(uuid.uuid4())
        order_type = "LIMIT" if isinstance(order_data, LimitOrderBody) else "MARKET"

        order = Order(
            id=order_id,
            user_id=user.id,
            ticker=order_data.ticker,
            direction=order_data.direction,
            qty=order_data.qty,
            price=getattr(order_data, "price", None),
            order_type=order_type,
            status="NEW",
            filled=0,
        )
        self.db.add(order)

        if order_type == "MARKET":
            await self._execute_market_order(order)
        else:
            await self._try_execute_limit_order(order)

        self.db.commit()
        return order_id

    async def _execute_market_order(self, order: Order) -> None:
        """Match a market order against existing limit orders."""
        opposite_direction = "SELL" if order.direction == "BUY" else "BUY"
        # Determine orderbook side to match against
        limit_orders = (
            self.db.query(Order)
            .filter(
                Order.ticker == order.ticker,
                Order.direction == opposite_direction,
                Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
                Order.order_type == "LIMIT",
            )
            .order_by(Order.price.asc() if order.direction == "BUY" else Order.price.desc())
            .all()
        )
        remaining_qty = order.qty
        for opposite in limit_orders:
            if remaining_qty <= 0:
                break
            available_qty = opposite.qty - opposite.filled
            execute_qty = min(remaining_qty, available_qty)
            if execute_qty <= 0:
                continue
            # Price is taken from the opposite order
            trade_price = opposite.price
            transaction = Transaction(
                ticker=order.ticker,
                amount=execute_qty,
                price=trade_price,
                buyer_id=order.user_id if order.direction == "BUY" else opposite.user_id,
                seller_id=order.user_id if order.direction == "SELL" else opposite.user_id,
            )
            self.db.add(transaction)
            order.filled += execute_qty
            opposite.filled += execute_qty
            remaining_qty -= execute_qty
            # Update statuses
            opposite.status = (
                "EXECUTED" if opposite.filled >= opposite.qty else "PARTIALLY_EXECUTED"
            )
            await self._update_balances_after_trade(order, opposite, execute_qty, trade_price)
        # Update market order status
        if order.filled >= order.qty:
            order.status = "EXECUTED"
        elif order.filled > 0:
            order.status = "PARTIALLY_EXECUTED"
        else:
            order.status = "CANCELLED"

    async def _try_execute_limit_order(self, order: Order) -> None:
        """Attempt to match a limit order with opposite orders at favourable prices."""
        opposite_direction = "SELL" if order.direction == "BUY" else "BUY"
        if order.direction == "BUY":
            candidates = (
                self.db.query(Order)
                .filter(
                    Order.ticker == order.ticker,
                    Order.direction == opposite_direction,
                    Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
                    Order.price <= order.price,
                )
                .order_by(Order.price.asc())
                .all()
            )
        else:
            candidates = (
                self.db.query(Order)
                .filter(
                    Order.ticker == order.ticker,
                    Order.direction == opposite_direction,
                    Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
                    Order.price >= order.price,
                )
                .order_by(Order.price.desc())
                .all()
            )
        remaining_qty = order.qty
        for opposite in candidates:
            if remaining_qty <= 0:
                break
            available_qty = opposite.qty - opposite.filled
            execute_qty = min(remaining_qty, available_qty)
            if execute_qty <= 0:
                continue
            execution_price = opposite.price
            transaction = Transaction(
                ticker=order.ticker,
                amount=execute_qty,
                price=execution_price,
                buyer_id=order.user_id if order.direction == "BUY" else opposite.user_id,
                seller_id=order.user_id if order.direction == "SELL" else opposite.user_id,
            )
            self.db.add(transaction)
            order.filled += execute_qty
            opposite.filled += execute_qty
            remaining_qty -= execute_qty
            opposite.status = (
                "EXECUTED" if opposite.filled >= opposite.qty else "PARTIALLY_EXECUTED"
            )
            await self._update_balances_after_trade(order, opposite, execute_qty, execution_price)
        if order.filled >= order.qty:
            order.status = "EXECUTED"
        elif order.filled > 0:
            order.status = "PARTIALLY_EXECUTED"

    async def _update_balances_after_trade(
        self,
        new_order: Order,
        opposite_order: Order,
        qty: int,
        price: int,
    ) -> None:
        """Apply balance changes for both buyer and seller.

        Balances are updated inside a critical section protected by
        ``balance_update_lock`` to avoid concurrent modifications.
        """
        buyer_id = new_order.user_id if new_order.direction == "BUY" else opposite_order.user_id
        seller_id = new_order.user_id if new_order.direction == "SELL" else opposite_order.user_id
        total_cost = qty * price
        changes: Dict[Tuple[str, str], int] = {}

        def add_change(user_id: str, ticker: str, delta: int) -> None:
            key = (user_id, ticker)
            changes[key] = changes.get(key, 0) + delta

        # Buyer receives asset and pays RUB
        add_change(buyer_id, new_order.ticker, qty)
        add_change(buyer_id, "RUB", -total_cost)
        # Seller loses asset and receives RUB
        add_change(seller_id, new_order.ticker, -qty)
        add_change(seller_id, "RUB", total_cost)
        # Sort changes to avoid deadlocks when using ON CONFLICT update
        sorted_changes = sorted(changes.items(), key=lambda x: (str(x[0][0]), x[0][1]))
        async with balance_update_lock:
            for (user_id, ticker), delta in sorted_changes:
                if delta == 0:
                    continue
                await self._upsert_balance_with_retry(user_id, ticker, delta)

    async def _upsert_balance_with_retry(
        self, user_id: str, ticker: str, delta: int, max_retries: int = 3
    ) -> None:
        """Attempt to upsert a balance with retry on deadlock."""
        for attempt in range(max_retries):
            try:
                upsert_sql = text(
                    """
                    INSERT INTO balances (user_id, ticker, amount, updated_at)
                    VALUES (:user_id, :ticker, :amount, :updated_at)
                    ON CONFLICT (user_id, ticker) DO UPDATE
                    SET amount = balances.amount + :amount,
                        updated_at = :updated_at
                    """
                )
                self.db.execute(
                    upsert_sql,
                    {
                        "user_id": user_id,
                        "ticker": ticker,
                        "amount": delta,
                        "updated_at": datetime.utcnow(),
                    },
                )
                break
            except OperationalError as exc:
                # Retry on deadlocks
                if "deadlock detected" in str(exc).lower() and attempt < max_retries - 1:
                    wait_time = random.uniform(0.01, 0.1) * (2**attempt)
                    await asyncio.sleep(wait_time)
                    continue
                else:
                    raise

    def cancel_order(self, order_id: str, user: User) -> bool:
        """Cancel an order if it belongs to the user and is not fully executed."""
        order = (
            self.db.query(Order)
            .filter(
                Order.id == order_id,
                Order.user_id == user.id,
                Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
            )
            .first()
        )
        if not order:
            return False
        order.status = "CANCELLED"
        self.db.commit()
        return True

    def get_orderbook(self, ticker: str, limit: int = 10) -> Dict[str, List[Tuple[int, int]]]:
        """Return the aggregated order book for the specified ticker.

        The response contains two lists of (price, quantity) tuples for bids
        and asks. Only outstanding quantities from open limit orders are
        included, sorted by price.
        """
        bids = (
            self.db.query(Order)
            .filter(
                Order.ticker == ticker,
                Order.direction == "BUY",
                Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
                Order.order_type == "LIMIT",
            )
            .order_by(Order.price.desc())
            .all()
        )
        asks = (
            self.db.query(Order)
            .filter(
                Order.ticker == ticker,
                Order.direction == "SELL",
                Order.status.in_(["NEW", "PARTIALLY_EXECUTED"]),
                Order.order_type == "LIMIT",
            )
            .order_by(Order.price.asc())
            .all()
        )
        bid_levels: Dict[int, int] = {}
        ask_levels: Dict[int, int] = {}
        for bid in bids:
            qty = bid.qty - bid.filled
            if qty <= 0:
                continue
            bid_levels[bid.price] = bid_levels.get(bid.price, 0) + qty
        for ask in asks:
            qty = ask.qty - ask.filled
            if qty <= 0:
                continue
            ask_levels[ask.price] = ask_levels.get(ask.price, 0) + qty
        bid_list = sorted(bid_levels.items(), key=lambda x: -x[0])[:limit]
        ask_list = sorted(ask_levels.items(), key=lambda x: x[0])[:limit]
        return {
            "bid_levels": bid_list,
            "ask_levels": ask_list,
        }