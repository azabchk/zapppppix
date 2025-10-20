#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"

need(){ command -v "$1" >/dev/null || { echo "Missing $1"; exit 1; }; }
for b in curl jq awk sort sed; do need "$b"; done

banner(){ printf "\n== %s ==\n" "$*"; }
subst(){ local p="$1" v="$2"; echo "$p" | sed -E "s/\{[^}]+\}/$v/g"; }
show_status(){ sed -n '1,12p' "$1"; }  # print top response headers for screenshots

# ----- Detect/prepare auth -----
USER_HNAME="${FORCE_USER_HEADER_NAME:-}"
USER_HVAL="${FORCE_USER_HEADER_VALUE:-}"
ADMIN_HNAME="${FORCE_ADMIN_HEADER_NAME:-}"
ADMIN_HVAL="${FORCE_ADMIN_HEADER_VALUE:-}"

user_auth=(); admin_auth=()
[[ -n "$USER_HNAME" && -n "$USER_HVAL" ]] && user_auth=(-H "$USER_HNAME: $USER_HVAL")
[[ -n "$ADMIN_HNAME" && -n "$ADMIN_HVAL" ]] && admin_auth=(-H "$ADMIN_HNAME: $ADMIN_HVAL")

banner "Versions"
curl --version | head -n1; jq --version

banner "Health"
curl -sS -w "\nHTTP %{http_code}\n" "${BASE_URL}/health" || true

banner "Docs & OpenAPI"
curl -sS -o /dev/null -w "Swagger /docs -> HTTP %{http_code}\n" "${BASE_URL}/docs"
OPENAPI="$(curl -sS "${BASE_URL}/openapi.json")" || { echo "Cannot fetch /openapi.json"; exit 1; }
echo "$OPENAPI" | jq -r '.info.title, .openapi' | sed 's/^/  /'
echo; echo "Paths (first 20):"; echo "$OPENAPI" | jq -r '.paths | keys[]' | head -n 20 | sed 's/^/  /'

banner "Discovering endpoints"
PUB_INSTRUMENT=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)instrument$";"i"))|.key' | head -n1)
[[ -z "${PUB_INSTRUMENT:-}" ]] && PUB_INSTRUMENT="/api/v1/public/instrument"
ORDERBOOK_PATH=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("orderbook";"i"))|.key' | head -n1)
TRADES_PATH=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)(trades|transactions)(\\b|/)";"i"))|.key' | head -n1)
ORDER_POST=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.post)|select(.key|test("(^|/)order$";"i"))|.key' | head -n1)
ORDER_GETBY=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.get)|select(.key|test("(^|/)order/\\{[^}]+\\}$";"i"))|.key' | head -n1)
ORDER_DELBY=$(echo "$OPENAPI" | jq -r '.paths|to_entries[]|select(.value.delete)|select(.key|test("(^|/)order/\\{[^}]+\\}$";"i"))|.key' | head -n1)

echo "  instrument:        ${PUB_INSTRUMENT}"
echo "  orderbook:         ${ORDERBOOK_PATH:-<none>}"
echo "  trades/transactions:${TRADES_PATH:-<none>}"
echo "  order(POST):       ${ORDER_POST:-<none>}"
echo "  order GET {id}:    ${ORDER_GETBY:-<none>}"
echo "  order DELETE {id}: ${ORDER_DELBY:-<none>}"

# ----- Instruments -----
banner "Instruments"
curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq '.[0]' | sed 's/^/  /' || true
TICKER="$(curl -sS "${BASE_URL}${PUB_INSTRUMENT}" | jq -r '.[0].ticker' || echo "")"
echo "Picked TICKER=${TICKER}"

# ----- Ensure user auth (auto-register if not provided) -----
if [[ ${#user_auth[@]} -eq 0 ]]; then
  banner "Register temp user (auto)"
  REG_JSON=$(curl -sS -X POST "${BASE_URL}/api/v1/public/register" \
    -H "Content-Type: application/json" \
    -d "{\"name\":\"Azab-$(date +%s)\"}")
  echo "$REG_JSON" | jq
  USER_API_KEY=$(jq -r '.api_key' <<<"$REG_JSON")
  USER_ID=$(jq -r '.id' <<<"$REG_JSON")
  user_auth=(-H "Authorization: TOKEN ${USER_API_KEY}")
  echo "Using Authorization: TOKEN <api_key>"
else
  echo; echo "User auth header: ${USER_HNAME}"
fi

# ----- Optional admin deposit (if admin auth provided) -----
if [[ -n "${ADMIN_HNAME:-}" && -n "${ADMIN_HVAL:-}" && -n "${TICKER:-}" && "${TICKER}" != "null" ]]; then
  banner "Admin deposit for user (optional step)"
  # If USER_ID doesn't exist (auth came from env), try to get it via /api/v1/balance or skip
  : "${USER_ID:=}"
  if [[ -z "${USER_ID}" ]]; then
    echo "USER_ID not set; skipping deposit unless your API accepts token-only deposit."
  fi
  curl -sS -X POST "${BASE_URL}/api/v1/admin/balance/deposit" \
    "${admin_auth[@]}" -H "Content-Type: application/json" \
    -d "$(jq -n --arg uid "${USER_ID:-}" --arg tk "$TICKER" --arg amt "100000" \
          '{user_id:$uid, ticker:$tk, amount:($amt|tonumber)}')" | jq || true
else
  echo; echo "Admin deposit: skipped (no FORCE_ADMIN_* provided)"
fi

# ----- OrderBook snapshot -----
if [[ -n "${ORDERBOOK_PATH:-}" && -n "${TICKER}" && "${TICKER}" != "null" ]]; then
  banner "OrderBook (depth=5)"
  if grep -q '{' <<<"$ORDERBOOK_PATH"; then
    ob="$(subst "$ORDERBOOK_PATH" "$TICKER")"
    curl -sS "${BASE_URL}${ob}?depth=5" | jq || true
  else
    curl -sS "${BASE_URL}${ORDERBOOK_PATH}?ticker=${TICKER}&depth=5" | jq || true
  fi
fi

# helper to build correct body (direction/qty)
mk_limit(){ local dir="$1" q="$2" p="$3" tk="$4"; jq -n --arg d "$dir" --argjson q "$q" --argjson p "$p" --arg t "$tk" '{ticker:$t, direction:$d, qty:$q, price:$p}'; }

# ----- Create BUY -----
BUY_ID=""
if [[ -n "${ORDER_POST:-}" && -n "${ORDER_GETBY:-}" && -n "${TICKER}" && "${TICKER}" != "null" ]]; then
  banner "Create BUY limit order (direction/qty)"
  BODY="$(mk_limit BUY 1 100 "${TICKER}")"
  curl -sS -D /tmp/buy.h -o /tmp/buy.json -X POST "${BASE_URL}${ORDER_POST}" "${user_auth[@]}" -H "Content-Type: application/json" -d "$BODY"
  show_status /tmp/buy.h
  BUY_ID="$(jq -r '.order_id // .id // empty' /tmp/buy.json)"
  echo "BUY_ID=${BUY_ID}"
  if [[ -z "${BUY_ID}" ]]; then echo "BUY create body:"; cat /tmp/buy.json; fi

  if [[ -n "${BUY_ID}" && "${BUY_ID}" != "null" ]]; then
    banner "Get BUY order"
    p="$(subst "$ORDER_GETBY" "$BUY_ID")"
    curl -sS "${BASE_URL}${p}" "${user_auth[@]}" | jq || true
  fi

  banner "Negative (missing fields) -> expect 422"
  curl -sS -o /dev/null -w "HTTP %{http_code}\n" \
    -X POST "${BASE_URL}${ORDER_POST}" "${user_auth[@]}" \
    -H "Content-Type: application/json" -d '{"ticker":"'"${TICKER}"'"}'
else
  banner "Skipping order create/get (missing endpoints or ticker)"
fi

# ----- Create SELL & show results -----
if [[ -n "${ORDER_POST:-}" && -n "${BUY_ID}" && "${BUY_ID}" != "null" ]]; then
  banner "Create SELL limit order (match)"
  BODY="$(mk_limit SELL 1 100 "${TICKER}")"
  curl -sS -D /tmp/sell.h -o /tmp/sell.json -X POST "${BASE_URL}${ORDER_POST}" "${user_auth[@]}" -H "Content-Type: application/json" -d "$BODY"
  show_status /tmp/sell.h
  SELL_ID="$(jq -r '.order_id // .id // empty' /tmp/sell.json)"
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
  fi
else
  banner "Skipping match/transactions (no BUY_ID)"
fi

# ----- Speed test -----
banner "Warmup"
curl -sS -o /dev/null "${BASE_URL}${PUB_INSTRUMENT}" || true

banner "30x timing (time_total)"
for i in {1..30}; do
  curl -s -o /dev/null -w "%{time_total}\n" "${BASE_URL}${PUB_INSTRUMENT}"
done | tee /tmp/times.txt

N=$(wc -l < /tmp/times.txt)
K50=$(( (N+1)/2 ))
K95=$(( (95*N + 99)/100 ))

banner "p50 / p95"
sort -n /tmp/times.txt | awk -v k1="$K50" -v k2="$K95" -v n="$N" 'NR==k1{p50=$1} NR==k2{p95=$1} END{printf "p50=%.4fs  p95=%.4fs  (n=%d)\n", p50, p95, n}'

# ----- Optional delete -----
if [[ -n "${ORDER_DELBY:-}" && -n "${BUY_ID}" && "${BUY_ID}" != "null" ]]; then
  banner "Cancel BUY (DELETE)"
  d="$(subst "$ORDER_DELBY" "$BUY_ID")"
  curl -i -X DELETE "${BASE_URL}${d}" "${user_auth[@]}" || true
else
  banner "Skipping cancel (no DELETE /order/{id} or no BUY_ID)"
fi

banner "DONE ✅"
