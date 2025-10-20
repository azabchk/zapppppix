# Exchange API — Evidence Package

## How to run locally
```bash
bash exchange_evidence.sh
# Requires: curl, jq
```

## Auth header format
We use: `Authorization: TOKEN <api_key>`.

## Artifacts
- health.txt — /health 200
- docs_status.txt, openapi.txt — Swagger /docs (200) and /openapi.json
- instrument_first.json — first instrument
- orderbook_before.json, orderbook_after.json — depth snapshots
- order_buy.headers.txt, order_buy.json, order_buy.id.txt — BUY created (200/201 + order_id)
- order_sell.headers.txt, order_sell.json, order_sell.id.txt — SELL created for matching
- transactions.json — latest trades (shows executed trade)
- negative_422.txt — validation error with missing fields
- speed_p50_p95.txt — latency (n=30)
- balance.headers.txt, balance.json — proves auth works
- (optional) deposit.* — admin deposit evidence if provided
- (optional) cancel.* — DELETE evidence, if supported

## Rubric mapping
- exchange_base_30 → health, docs/openapi, instrument, orderbook_before
- exchange_simple_10 → order_buy.*
- exchange_basic_40_minimal → order_sell.*, orderbook_after, transactions
- exchange_speed_boy_10 → speed_p50_p95
- exchange_optional_10 → negative_422 (and/or cancel)
