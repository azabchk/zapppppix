#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"

need(){ command -v "$1" >/dev/null || { echo "Missing $1"; exit 1; }; }
for b in curl jq awk sort sed; do need "$b"; done

banner(){ printf "\n== %s ==\n" "$*"; }
subst(){ local p="$1" v="$2"; echo "$p" | sed -E "s/\{[^}]+\}/$v/g"; }

# ---------- 0) Health & Docs ----------
banner "Versions"
curl --version | head -n1; jq --version

banner "Health"
curl -sS -w "\nHTTP %{http_code}\n" "${BASE_URL}/health" || true

banner "Docs & OpenAPI"
curl -sS -o /dev/null -w "Swagger /docs -> HTTP %{http_code}\n" "${BASE_URL}/docs"
OPENAPI="$(curl -sS "${BASE_URL}/openapi.json")" || { echo "Cannot fetch /openapi.json"; exit 1; }
echo "$OPENAPI" | jq -r '.info.title, .openapi' | sed 's/^/  /'
echo; echo "Paths (first 20):"; echo "$OPENAPI" | jq -r '.paths | keys[]' | head -n 20 | sed 's/^/  /'

# ---------- 1) Discover endpoints ----------
banner "Discovering endpoints"
PUB_INSTRUMENT=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)instrument$";"i"))|.key' | head -n1)
[[ -z "${PUB_INSTRUMENT:-}" ]] && PUB_INSTRUMENT="/api/v1/public/instrument"
ORDERBOOK_PATH=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("orderbook";"i"))|.key' | head -n1)
TRADES_PATH=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)(trades|transactions)(\\b|/)";"i"))|.key' | head -n1)
ORDER_POST=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.post)|select(.key|test("(^|/)order$";"i"))|.key' | head -n1)
ORDER_GETBY=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)order/\\{[^}]+\\}$";"i"))|.key' | head -n1)
ORDER_DELBY=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.delete)|select(.key|test("(^|/)order/\\{[^}]+\\}$";"i"))|.key' | head -n1)
BALANCE_GET=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)balance$";"i"))|.key' | head -n1)

echo "  instrument:        ${PUB_INSTRUMENT}"
echo "  orderbook:         ${ORDERBOOK_PATH:-<none>}"
echo "  trades/transactions:${TRADES_PATH:-<none>}"
echo "  order(POST):       ${ORDER_POST:-<none>}"
echo "  order GET {id}:    ${ORDER_GETBY:-<none>}"
echo "  order DELETE {id}: ${ORDER_DELBY:-<none>}"
echo "  balance(GET):      ${BALANCE_GET:-<none>}"

# ---------- 2) Auth headers (user/admin) ----------
USER_HNAME="${FORCE_USER_HEADER_NAME:-}"
USER_HVAL="${FORCE_USER_HEADER_VALUE:-}"
ADMIN_HNAME="${FORCE_ADMIN_HEADER_NAME:-}"
ADMIN_HVAL="${FORCE_ADMIN_HEADER_VALUE:-}"

user_auth=(); admin_auth=()
[[ -n "$USER_HNAME" && -n "$USER_HVAL" ]] && user_auth=(-H "$USER_HNAME: $USER_HVAL")
[[ -n "$ADMIN_HNAME" && -n "$ADMIN_HVAL" ]] && admin_auth=(-H "$ADMIN_HNAME: $ADMIN_HVAL")

if [[ -n "$USER_HNAME" ]]; then echo "User auth header: $USER_HNAME"; else echo "User auth header: <none>"; fi
if [[ -n "$ADMIN_HNAME" ]]; then echo "Admin auth header: $ADMIN_HNAME"; else echo "Admin auth header: <none>"; fi

# ---------- 3) exchange_base_30 ----------
banner "Instruments"
curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq '.[0]' | sed 's/^/  /' || true
TICKER="$(curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq -r '.[0].ticker' || echo "")"
echo "Picked TICKER=${TICKER}"

if [[ -n "${ORDERBOOK_PATH:-}" && -n "${TICKER}" && "${TICKER}" != "null" ]]; then
  banner "OrderBook (depth=5)"
  if grep -q '{' <<<"$ORDERBOOK_PATH"; then
    ob="$(subst "$ORDERBOOK_PATH" "$TICKER")"
    curl -sS "${BASE_URL}${ob}?depth=5" | jq || true
  else
    curl -sS "${BASE_URL}${ORDERBOOK_PATH}?ticker=${TICKER}&depth=5" | jq || true
  fi
fi

# ---------- 4) exchange_simple_10 ----------
BUY_ID=""
if [[ -n "${ORDER_POST:-}" && -n "${ORDER_GETBY:-}" && -n "${TICKER}" && "${TICKER}" != "null" ]]; then
  banner "Create BUY limit order"
  CREATE_RES="$(curl -sS -i -X POST "${BASE_URL}${ORDER_POST}" \
      "${user_auth[@]}" -H "Content-Type: application/json" \
      -d "{\"ticker\":\"${TICKER}\",\"side\":\"buy\",\"type\":\"limit\",\"price\":100,\"quantity\":1}")"
  echo "$CREATE_RES" | sed -n '1,10p'   # يظهر الـ status headers للسكرينشوت
  BUY_ID="$(echo "$CREATE_RES" | tail -n +1 | jq -r '.id' 2>/dev/null || echo "")"
  echo "BUY_ID=${BUY_ID}"

  if [[ -z "${BUY_ID}" || "${BUY_ID}" == "null" ]]; then
    echo "NOTE: If status was 401, set FORCE_USER_HEADER_NAME/VALUE and retry."
  else
    banner "Get BUY order"
    p="$(subst "$ORDER_GETBY" "$BUY_ID")"
    curl -sS "${BASE_URL}${p}" "${user_auth[@]}" | jq || true
  fi

  banner "Negative (missing fields) -> expect 422"
  curl -sS -o /dev/null -w "HTTP %{http_code}\n" \
    -X POST "${BASE_URL}${ORDER_POST}" "${user_auth[@]}" \
    -H "Content-Type: application/json" -d '{"ticker":"'"${TICKER}"'"}'
else
  banner "Skipping order create/get (endpoints not found)"
fi

# ---------- 5) exchange_basic_40_minimal ----------
if [[ -n "${ORDER_POST:-}" && -n "${BUY_ID}" && "${BUY_ID}" != "null" && -n "${TICKER}" && "${TICKER}" != "null" ]]; then
  banner "Create SELL limit order (match BUY)"
  SELL_ID="$(
    curl -sS -X POST "${BASE_URL}${ORDER_POST}" \
      "${user_auth[@]}" -H "Content-Type: application/json" \
      -d "{\"ticker\":\"${TICKER}\",\"side\":\"sell\",\"type\":\"limit\",\"price\":100,\"quantity\":1}" \
    | jq -r '.id'
  )"
  echo "SELL_ID=${SELL_ID}"

  if [[ -n "${ORDERBOOK_PATH:-}" ]]; then
    banner "OrderBook after match (depth=5)"
    if grep -q '{' <<<"$ORDERBOOK_PATH"; then
      ob="$(subst "$ORDERBOOK_PATH" "$TICKER")"
      curl -sS "${BASE_URL}${ob}?depth=5" | jq || true
    else
      curl -sS "${BASE_URL}${ORDERBOOK_PATH}?ticker=${TICKER}&depth=5" | jq || true
    fi
  fi

  if [[ -n "${TRADES_PATH:-}" ]]; then
    banner "Recent trades/transactions"
    if grep -q '{' <<<"$TRADES_PATH"; then
      tr="$(subst "$TRADES_PATH" "$TICKER")"
      curl -sS "${BASE_URL}${tr}?limit=5" | jq || true
    else
      curl -sS "${BASE_URL}${TRADES_PATH}?ticker=${TICKER}&limit=5" | jq || true
    fi
  else
    echo "No trades/transactions endpoint detected in OpenAPI"
  fi
else
  banner "Skipping match/transactions (missing endpoints or BUY_ID)"
fi

# ---------- 6) exchange_speed_boy_10 ----------
banner "Warmup"
curl -sS -o /dev/null "${BASE_URL}${PUB_INSTRUMENT}" || true

banner "30x timing (time_total)"
for i in {1..30}; do
  curl -s -o /dev/null -w "%{time_total}\n" "${BASE_URL}${PUB_INSTRUMENT}"
done | tee /tmp/times.txt

N=$(wc -l < /tmp/times.txt)
K50=$(( (N+1)/2 ))
K95=$(( (95*N + 99)/100 ))   # ceil(0.95*N)

banner "p50 / p95"
sort -n /tmp/times.txt | awk -v k1="$K50" -v k2="$K95" -v n="$N" '
  NR==k1 {p50=$1}
  NR==k2 {p95=$1}
  END {printf "p50=%.4fs  p95=%.4fs  (n=%d)\n", p50, p95, n}
'

# ---------- 7) exchange_optional_10 ----------
if [[ -n "${ORDER_DELBY:-}" && -n "${BUY_ID}" && "${BUY_ID}" != "null" ]]; then
  banner "Cancel BUY (DELETE order)"
  d="$(subst "$ORDER_DELBY" "$BUY_ID")"
  curl -i -X DELETE "${BASE_URL}${d}" "${user_auth[@]}" || true
else
  banner "Skipping cancel (no DELETE /order/{id} or no BUY_ID)"
fi

banner "DONE ✅"
