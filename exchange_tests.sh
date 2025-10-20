#!/usr/bin/env bash
set -euo pipefail

# ===== Config =====
BASE_URL="${BASE_URL:-http://localhost:8000}"

# ===== Requirements =====
for bin in curl jq awk sort; do
  command -v "$bin" >/dev/null || { echo "Missing $bin"; exit 1; }
done

echo "== Versions =="
curl --version | head -n1
jq --version
echo

# ===== 0) Health & Docs =====
echo "== Health =="
curl -sS -w "\nHTTP %{http_code}\n" "${BASE_URL}/health" || true
echo

echo "== Docs & OpenAPI =="
curl -sS -o /dev/null -w "Swagger /docs -> HTTP %{http_code}\n" "${BASE_URL}/docs"
OPENAPI="$(curl -sS "${BASE_URL}/openapi.json")" || { echo "Cannot fetch /openapi.json"; exit 1; }
echo "$OPENAPI" | jq -r '.info.title, .openapi' | sed 's/^/  /'
echo

# ===== 1) Discover endpoints from OpenAPI =====
echo "== Discovering endpoints from OpenAPI =="

# Instruments endpoint (fallback to known path if not found)
PUB_INSTRUMENT=$(echo "$OPENAPI" | jq -r '
  .paths
  | to_entries[]
  | select(.value.get)
  | select(.key|test("instrument$";"i"))
  | .key' | head -n1)
[[ -z "${PUB_INSTRUMENT:-}" ]] && PUB_INSTRUMENT="/api/v1/public/instrument"

# Orders (POST) and Get Order by ID
ORDERS_PATH=$(echo "$OPENAPI" | jq -r '
  .paths
  | to_entries[]
  | select(.value.post)
  | select(.key|test("orders$";"i"))
  | .key' | head -n1)
GET_ORDER_PATH=$(echo "$OPENAPI" | jq -r '
  .paths
  | to_entries[]
  | select(.value.get)
  | select(.key|test("orders/\\{.*\\}$";"i"))
  | .key' | head -n1)

# Orderbook & Trades
ORDERBOOK_PATH=$(echo "$OPENAPI" | jq -r '
  .paths
  | to_entries[]
  | select(.value.get)
  | select(.key|test("orderbook";"i"))
  | .key' | head -n1)
TRADES_PATH=$(echo "$OPENAPI" | jq -r '
  .paths
  | to_entries[]
  | select(.value.get)
  | select(.key|test("trades$";"i"))
  | .key' | head -n1)

echo "  instrument: ${PUB_INSTRUMENT}"
echo "  orders(POST): ${ORDERS_PATH:-<none>}"
echo "  order get:    ${GET_ORDER_PATH:-<none>}"
echo "  orderbook:    ${ORDERBOOK_PATH:-<none>}"
echo "  trades:       ${TRADES_PATH:-<none>}"
echo

# ===== 2) Discover auth header (Bearer or apiKey in header) =====
AUTH_HEADER_NAME=""
AUTH_HEADER_VALUE=""

if echo "$OPENAPI" | jq -e '.components.securitySchemes | to_entries[] | select(.value.type=="http" and .value.scheme=="bearer")' >/dev/null 2>&1; then
  AUTH_HEADER_NAME="Authorization"
  AUTH_HEADER_VALUE="Bearer ${ADMIN_TOKEN:-}"
elif echo "$OPENAPI" | jq -e '.components.securitySchemes | to_entries[] | select(.value.type=="apiKey" and .value.in=="header")' >/dev/null 2>&1; then
  AUTH_HEADER_NAME=$(echo "$OPENAPI" | jq -r '.components.securitySchemes | to_entries[] | select(.value.type=="apiKey" and .value.in=="header") | .value.name' | head -n1)
  AUTH_HEADER_VALUE="${ADMIN_TOKEN:-}"
fi

auth_args=()
if [[ -n "$AUTH_HEADER_NAME" && -n "$AUTH_HEADER_VALUE" ]]; then
  auth_args=(-H "$AUTH_HEADER_NAME: $AUTH_HEADER_VALUE")
  echo "== Auth header detected: ${AUTH_HEADER_NAME}"
else
  echo "== No auth header detected in OpenAPI (public endpoints only or auth not required)"
fi
echo

# ===== 3) exchange_base_30 =====
echo "== Instruments =="
curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq '.[0]' | sed 's/^/  /' || true
TICKER="$(curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq -r '.[0].ticker' || echo "")"
echo "Picked TICKER=${TICKER}"
echo

# ===== 4) exchange_simple_10 (Create/Get) =====
BUY_ID=""
if [[ -n "${ORDERS_PATH:-}" && -n "${GET_ORDER_PATH:-}" && -n "${TICKER:-}" && "${TICKER}" != "null" && -n "${TICKER}" ]]; then
  echo "== Create BUY limit order =="
  BUY_ID="$(
    curl -sS -X POST "${BASE_URL}${ORDERS_PATH}" \
      "${auth_args[@]}" -H "Content-Type: application/json" \
      -d "{\"ticker\":\"${TICKER}\",\"side\":\"buy\",\"type\":\"limit\",\"price\":100,\"quantity\":1}" \
    | jq -r '.id'
  )"
  echo "BUY_ID=${BUY_ID}"
  echo

  echo "== Get BUY order =="
  curl -sS "${BASE_URL}${GET_ORDER_PATH/${'\{id\}'}/${BUY_ID}}" "${auth_args[@]}" | jq || true
  echo

  echo "== Negative (missing fields) -> expect 422 =="
  curl -sS -o /dev/null -w "HTTP %{http_code}\n" \
    -X POST "${BASE_URL}${ORDERS_PATH}" "${auth_args[@]}" \
    -H "Content-Type: application/json" -d '{"ticker":"'"${TICKER}"'"}'
  echo
else
  echo "== Skipping order tests (orders endpoints not found in OpenAPI) =="
  echo
fi

# ===== 5) exchange_basic_40_minimal (match + orderbook + trades) =====
if [[ -n "${ORDERS_PATH:-}" && -n "${ORDERBOOK_PATH:-}" && -n "${TRADES_PATH:-}" && -n "${BUY_ID:-}" && "${BUY_ID}" != "null" && -n "${BUY_ID}" ]]; then
  echo "== Create SELL limit order (match) =="
  SELL_ID="$(
    curl -sS -X POST "${BASE_URL}${ORDERS_PATH}" \
      "${auth_args[@]}" -H "Content-Type: application/json" \
      -d "{\"ticker\":\"${TICKER}\",\"side\":\"sell\",\"type\":\"limit\",\"price\":100,\"quantity\":1}" \
    | jq -r '.id'
  )"
  echo "SELL_ID=${SELL_ID}"
  echo

  echo "== OrderBook (depth=5) =="
  curl -sS "${BASE_URL}${ORDERBOOK_PATH}?ticker=${TICKER}&depth=5" | jq || true
  echo

  echo "== Recent trades =="
  curl -sS "${BASE_URL}${TRADES_PATH}?ticker=${TICKER}&limit=5" | jq || true
  echo
else
  echo "== Skipping match/orderbook/trades (endpoints missing or no BUY_ID) =="
  echo
fi

# ===== 6) exchange_speed_boy_10 (p50/p95) =====
echo "== Warmup ==" 
curl -sS -o /dev/null "${BASE_URL}${PUB_INSTRUMENT}" || true
echo

echo "== 30x timing (time_total) =="
for i in {1..30}; do
  curl -s -o /dev/null -w "%{time_total}\n" "${BASE_URL}${PUB_INSTRUMENT}"
done | tee /tmp/times.txt

N=$(wc -l < /tmp/times.txt)
K50=$(( (N+1)/2 ))
K95=$(( (95*N + 99)/100 ))   # ceil(0.95*N)

echo "== p50 / p95 =="
sort -n /tmp/times.txt | awk -v k1="$K50" -v k2="$K95" -v n="$N" '
  NR==k1 {p50=$1}
  NR==k2 {p95=$1}
  END {printf "p50=%.4fs  p95=%.4fs  (n=%d)\n", p50, p95, n}
'
echo

# ===== 7) exchange_optional_10 =====
if [[ -n "${BUY_ID:-}" && "${BUY_ID}" != "null" && -n "${GET_ORDER_PATH:-}" ]]; then
  echo "== Cancel BUY (if supported) =="
  # try DELETE /orders/{id}
  DEL_PATH="${GET_ORDER_PATH}"
  DEL_PATH="${DEL_PATH/\{id\}/$BUY_ID}"
  curl -i -X DELETE "${BASE_URL}${DEL_PATH}" "${auth_args[@]}" || true
  echo
else
  echo "== Skipping cancel (no BUY_ID or path not detected) =="
  echo
fi

echo "== DONE ✅ =="

