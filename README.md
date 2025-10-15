# Zab‑Dam Exchange API

**Zab‑Dam** is a polished remake of the educational **tochka** trading
platform. It exposes a simple REST API for registering users, placing
market or limit orders and managing account balances. The service is
built with FastAPI, SQLAlchemy and PostgreSQL and is designed to be
straightforward to run in development while remaining clear enough to
evolve into a production‑ready system.

## Features

* **FastAPI** with automatic OpenAPI/Swagger documentation at `/docs` and
  machine‑readable schema at `/openapi.json`.
* **Token‑based authentication** using an API key (``Authorization:
  TOKEN <api_key>``).
* **Admin API** for creating instruments, crediting and debiting user
  balances and deleting users.
* **Order matching engine** supporting market and limit orders with
  simple price/time priority.
* **PostgreSQL database** accessed via SQLAlchemy ORM. A basic
  migration system using Alembic can be added if required.
* **Structured logging** with per‑request IDs and naive rate limiting.
* **Docker Compose** for local development and production parity.
* **Pytest** test suite and GitHub Actions CI pipeline.

## Quick start with Docker

The easiest way to get started is using Docker Compose. This will launch
both a PostgreSQL database and the API server.

```bash
git clone <this repo>
cd zab-dam
cp .env.example .env  # customise values if desired
docker compose up -d --build
```

After the services start you can access the API at http://localhost:8000
and view the interactive documentation at http://localhost:8000/docs.

To stop the containers run:

```bash
docker compose down
```

## Local development

You can run the application locally without Docker provided you have
Python 3.11+ and PostgreSQL installed.

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. Start a PostgreSQL instance and create an empty database, e.g.:

   ```bash
   createdb zab_dam
   ```

4. Copy `.env.example` to `.env` and adjust the `DATABASE_URL` to point
   at your Postgres server. Set a secret `ADMIN_TOKEN`.

5. Run the server:

   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

The API will be available at http://localhost:8000.

## Environment variables

The service is configured via the following environment variables (see
`.env.example`):

| Name                   | Description                                               | Default                           |
|------------------------|-----------------------------------------------------------|-----------------------------------|
| `DATABASE_URL`         | PostgreSQL connection URI                                | `postgresql://postgres:postgres@db:5432/zab_dam` |
| `ADMIN_TOKEN`          | API key granting admin privileges                        | `change-me-admin-token`           |
| `LOG_LEVEL`            | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`)          | `INFO`                            |
| `RATE_LIMIT_PER_MINUTE`| Maximum requests per minute per API key                  | `60`                              |
| `ALLOWED_ORIGINS`      | Comma separated list of CORS origins or `*` for any      | `*`                               |

## API overview

All endpoints are grouped under `/api/v1` except for the health check.

### Health

| Method | Path       | Description                       |
|-------:|-----------|-----------------------------------|
| `GET`  | `/health` | Return `{"status":"ok"}` to signal liveness. |

### Public

| Method | Path                                    | Description                                                          |
|-------:|-----------------------------------------|----------------------------------------------------------------------|
| `POST` | `/api/v1/public/register`               | Register a new user and receive an API key.                         |
| `GET`  | `/api/v1/public/instrument`             | List all tradeable instruments.                                      |
| `GET`  | `/api/v1/public/orderbook/{ticker}`     | Retrieve the aggregated order book (bid/ask levels) for a ticker.    |
| `GET`  | `/api/v1/public/transactions/{ticker}`  | Show recent executed trades for a ticker.                            |

### Authenticated (user)

All user endpoints require the header `Authorization: TOKEN <api_key>`.

| Method | Path                       | Description                                                       |
|-------:|---------------------------|-------------------------------------------------------------------|
| `GET`  | `/api/v1/balance`         | List the current balances of the authenticated user.             |
| `POST` | `/api/v1/order`           | Place a market or limit order.                                    |
| `GET`  | `/api/v1/order`           | List all orders created by the user.                              |
| `GET`  | `/api/v1/order/{order_id}`| Retrieve a single order by ID.                                    |
| `DELETE` | `/api/v1/order/{order_id}`| Cancel an open order.                                           |

### Admin

Admin endpoints require the `ADMIN_TOKEN` configured in the environment.

| Method | Path                                 | Description                                                 |
|-------:|--------------------------------------|-------------------------------------------------------------|
| `POST` | `/api/v1/admin/instrument`           | Create a new instrument.                                    |
| `DELETE`| `/api/v1/admin/instrument/{ticker}` | Delete an instrument and related data.                      |
| `POST` | `/api/v1/admin/balance/deposit`      | Credit a user's balance for a given ticker.                 |
| `POST` | `/api/v1/admin/balance/withdraw`     | Debit a user's balance for a given ticker.                  |
| `DELETE`| `/api/v1/admin/user/{user_id}`       | Delete a user and all their balances, orders and trades.    |

## Example usage via `curl`

The following sequence illustrates a typical trading session. Assume
`ADMIN_TOKEN` is set to `secret123` and the server is running on
`localhost:8000`.

1. Register a new user:

   ```bash
   curl -X POST http://localhost:8000/api/v1/public/register \
        -H "Content-Type: application/json" \
        -d '{"name": "Charlie"}'
   # Response: {"id": "…", "name": "Charlie", "role": "USER", "api_key": "key-…"}
   ```

2. List available instruments:

   ```bash
   curl http://localhost:8000/api/v1/public/instrument
   # Response: [{"ticker":"RUB","name":"Russian Ruble"}, {"ticker":"USD","name":"US Dollar"}, …]
   ```

3. Deposit some RUB into the user account (admin only):

   ```bash
   curl -X POST http://localhost:8000/api/v1/admin/balance/deposit \
        -H "Authorization: TOKEN secret123" \
        -H "Content-Type: application/json" \
        -d '{"user_id": "<id-from-step-1>", "ticker": "RUB", "amount": 10000}'
   # Response: {"success": true}
   ```

4. Place a limit buy order for USD:

   ```bash
   curl -X POST http://localhost:8000/api/v1/order \
        -H "Authorization: TOKEN <api_key-from-step-1>" \
        -H "Content-Type: application/json" \
        -d '{"direction": "BUY", "ticker": "USD", "qty": 10, "price": 75}'
   # Response: {"success": true, "order_id": "…"}
   ```

5. List your orders:

   ```bash
   curl http://localhost:8000/api/v1/order \
        -H "Authorization: TOKEN <api_key>"
   ```

6. Cancel an order:

   ```bash
   curl -X DELETE http://localhost:8000/api/v1/order/<order_id> \
        -H "Authorization: TOKEN <api_key>"
   ```

## Architecture

The service is split into clearly defined modules:

* **`app/core`** – Configuration, logging and rate limiting middleware.
* **`app/models`** – SQLAlchemy ORM models and the session factory.
* **`app/schemas`** – Pydantic models for request and response bodies.
* **`app/services`** – Business logic, namely the trading engine which
  matches orders and updates balances.
* **`app/api`** – API routers grouped by domain (public, orders,
  balances, admin) plus dependency definitions.
* **`app/main.py`** – Application factory that composes the FastAPI app,
  registers middleware, routers and performs start‑up seeding.

### Data model

The database consists of five tables:

| Table       | Purpose                                                             |
|------------|---------------------------------------------------------------------|
| `users`    | Registered users with an API key and role.                           |
| `instruments` | Tradeable instruments identified by a ticker (e.g. USD, RUB).    |
| `balances` | Holdings of a specific instrument per user (composite PK).           |
| `orders`   | Submitted orders with direction, quantity, price and status.         |
| `transactions` | Executed trades capturing buyer, seller, price and quantity.    |

### Matching engine

The matching engine applies a basic price/time priority algorithm. When an
order is submitted it is stored in the ``orders`` table and then matched
against opposing orders:

* **Market orders** execute immediately against the best available limit
  orders until filled or the order book is exhausted. Unfilled market
  orders are cancelled.
* **Limit orders** are matched against existing orders whose prices are
  favourable (e.g. a buy order will match asks priced below or equal
  to the limit). Partial fills update the order status to
  ``PARTIALLY_EXECUTED``. Remaining quantities stay on the book.
* Balances are updated within a critical section protected by an
  asyncio lock to avoid race conditions.

### Limitations

While perfectly adequate for demonstration purposes, this implementation
has several simplifications:

* No persistence beyond PostgreSQL; balances reset when the database
  is lost.
* Matching operates synchronously and may not scale under heavy load.
* Risk checks, order cancels/replaces, advanced order types, margin
  and settlement are not implemented.
* Rate limiting is naïve and not distributed across multiple app
  instances.

## Running tests

Tests are written with `pytest` and can be executed using:

```bash
pytest -q
```

The test suite overrides the database URL to use an in‑memory SQLite
database, seeds the schema and validates the main user flows. See
`tests/test_app.py` for details.

## Contributing

Contributions are welcome! Feel free to open issues or pull requests
with improvements, bug fixes or feature suggestions.