"""End-to-end tests for the zab-dam exchange API.

These tests exercise the most important user flows: registration,
instrument listing, admin operations, order placement and retrieval.
"""

import os
import uuid
from typing import Dict, List

import pytest
from fastapi.testclient import TestClient

# Before importing the application, override the database URL to use an
# in-memory SQLite database. This must be done before any modules from
# ``app`` are imported, otherwise the original PostgreSQL engine will
# already be initialised.
os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["ADMIN_TOKEN"] = "test-admin-token"

from app.main import create_app
from app.models.database import create_all, SessionLocal


@pytest.fixture(scope="session")
def client() -> TestClient:
    # Initialise the SQLite database and seed instruments
    create_all()
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_registration_and_instruments(client: TestClient) -> None:
    # Register a new user
    response = client.post(
        "/api/v1/public/register", json={"name": "Alice"}
    )
    assert response.status_code == 200
    user = response.json()
    assert "api_key" in user
    api_key = user["api_key"]
    # Ensure instruments include RUB and USD
    resp2 = client.get("/api/v1/public/instrument")
    assert resp2.status_code == 200
    instruments = resp2.json()
    tickers = {inst["ticker"] for inst in instruments}
    assert "RUB" in tickers and "USD" in tickers
    # No trades yet, order book and transactions should be empty lists
    resp3 = client.get(f"/api/v1/public/orderbook/USD?limit=10")
    assert resp3.status_code == 200
    ob = resp3.json()
    assert ob["bid_levels"] == [] and ob["ask_levels"] == []
    resp4 = client.get(f"/api/v1/public/transactions/USD?limit=10")
    assert resp4.status_code == 200
    assert resp4.json() == []


def test_admin_deposit_and_order_flow(client: TestClient) -> None:
    # Register Bob
    resp = client.post("/api/v1/public/register", json={"name": "Bob"})
    user = resp.json()
    bob_id = user["id"]
    bob_key = user["api_key"]
    # Deposit 1000 RUB to Bob via admin
    resp_dep = client.post(
        "/api/v1/admin/balance/deposit",
        headers={"Authorization": f"TOKEN {os.environ['ADMIN_TOKEN']}"},
        json={"user_id": bob_id, "ticker": "RUB", "amount": 1000},
    )
    assert resp_dep.status_code == 200
    # Bob places a limit order to buy USD at price 70 qty 10
    order_body = {"direction": "BUY", "ticker": "USD", "qty": 10, "price": 70}
    resp_order = client.post(
        "/api/v1/order",
        headers={"Authorization": f"TOKEN {bob_key}"},
        json=order_body,
    )
    assert resp_order.status_code == 200
    order_id = resp_order.json()["order_id"]
    # Bob lists his orders
    resp_list = client.get(
        "/api/v1/order",
        headers={"Authorization": f"TOKEN {bob_key}"},
    )
    assert resp_list.status_code == 200
    orders = resp_list.json()
    assert any(o["id"] == order_id for o in orders)
    # Bob cancels the order
    resp_cancel = client.delete(
        f"/api/v1/order/{order_id}",
        headers={"Authorization": f"TOKEN {bob_key}"},
    )
    assert resp_cancel.status_code == 200