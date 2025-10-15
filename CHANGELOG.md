# Change Log for Zab‑Dam Exchange

All notable changes to this project will be documented in this file.

## 1.0.0 – Professional remake of “tochka” (2025-10-09)

This release is a ground‑up rewrite of the original **tochka** exchange
back‑end with a focus on production readiness, maintainability and
extensibility.

### Highlights

* **Structured project layout** – The source code is organised into
  clear packages (``app/core``, ``app/models``, ``app/services``,
  ``app/api``, ``app/schemas``) which separate concerns and make the
  codebase easier to navigate.
* **Environment‑driven configuration** – All runtime settings such as
  database connection strings, admin API key and rate limits are
  configured via environment variables loaded from a ``.env`` file.
* **PostgreSQL and SQLAlchemy** – Uses SQLAlchemy 2 with a
  synchronous engine. Tables are created automatically on startup
  (or via Alembic migrations in future).
* **FastAPI with middleware** – Added middleware for:
  * Structured logging with per‑request identifiers.
  * Simple in‑memory rate limiting configurable per API key.
  * CORS support with configurable origins.
* **Authentication improvements** – Centralised token parsing and
  admin privilege checks in ``app/core/security.py``. The admin token
  is supplied via an environment variable instead of being hardcoded.
* **Automatic seeding** – Base instruments (RUB, USD) and an admin
  account are seeded on startup if they do not already exist.
* **Data models with Pydantic 2** – Separate Pydantic models for
  requests and responses provide precise type hints and JSON schema
  generation.
* **Rate limiting** – A naive fixed‑window rate limiter prevents
  unlimited API calls. Limits are configurable and per API key.
* **Testing & CI** – Added a ``tests/`` directory with end‑to‑end
  pytest cases that run against an in‑memory SQLite database. A
  GitHub Actions workflow runs linting and tests on every push and
  pull request.

### Behavioural differences

While the API surface remains compatible with the original *tochka* project,
there are a few intentional changes:

* The ``/health`` endpoint now returns ``{"status": "ok"}`` instead of
  ``{"status": "healthy"}`` for brevity.
* A rate limiter returns HTTP 429 when the request budget is exceeded.
* The admin API key is no longer persisted in the database and can be
  rotated by changing the environment variable.
* Errors are returned in a consistent JSON format with HTTP status codes
  reflecting the nature of the failure.
* The request log format includes a unique request identifier which is
  also exposed via the ``X-Request-ID`` response header.

For a full description of the API see the interactive documentation at
``/docs`` once the service is running.