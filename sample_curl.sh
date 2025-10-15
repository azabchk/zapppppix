#!/usr/bin/env bash
# zapppppix demo script — register user, seed balance (admin), place order, list orders

set -Eeuo pipefail
IFS=$'\n\t'

########################################
# Config & helpers
########################################

# Load .env if present
if [[ -f ./.env ]]; then set -a; source ./.env; set +a; fi

BASE_URL="${BASE_URL:-http://localhost:8000}"
ADMIN_TOKEN="${ADMIN_TOKEN:-REPLACE_WITH_REAL_TOKEN}"

# Trim any stray newlines (e.g., from copy/paste)
ADMIN_TOKEN="$(printf %s "$ADMIN_TOKEN" | tr -d '\r\n')"

# Requirements
command -v curl >/dev/null || { echo "curl is not installed"; exit 1; }
command -v jq   >/dev/null || { echo "jq is not installed";   exit 1; }

# Sanity checks
if [[ -z "${ADMIN_TOKEN}" || "${ADMIN_TOKEN}" == "REPLACE_WITH_REAL_TOKEN" ]]; then
  echo "ERROR: ADMIN_TOKEN is missing. Put a real token in .env (ADMIN_TOKEN=...)" >&2
  exit 1
fi

# curl flags (portable)
CURL_FLAGS=(-sS -f)

# Simple JSON POST
json_post () {
  local url="$1"; shift
  local data="$1"; shift
  curl "${CURL_FLAGS[@]}" -X POST "$url" \
    -H "Content-Type: application/json" \
    -d "$data" "$@"
}

########################################
# 0) Wait for API health (with retries)
########################################
echo "Waiting for API health at: ${BASE_URL}/health"
for i in {1..30}; do
  if curl "${CURL_FLAGS[@]}" "${BASE_URL}/health" >/dev/null; then
    echo "API is healthy ✅"
    break
  fi
  sleep 1
  if [[ $i -eq 30 ]]; then
    echo "ERROR: API not healthy after waiting." >&2
    exit 1
  fi
done

########################################
# 1) Register a user (Public)
########################################
NAME="Trader-$(date +%s)"
echo "Registering user: ${NAME} ..."
USER_JSON="$(json_post "${BASE_URL}/api/v1/public/register" "{\"name\":\"${NAME}\"}")"
echo "Register response:"
echo "$USER_JSON" | jq

API_KEY="$(printf %s "$USER_JSON" | jq -er '.api_key')"
USER_ID="$(printf %s "$USER_JSON" | jq -er '.id')"

echo "Extracted user:"
echo "  id:      ${USER_ID}"
echo "  api_key: ${API_KEY}"

########################################
# 2) List instruments (Public)
########################################
echo "Listing instruments ..."
curl "${CURL_FLAGS[@]}" "${BASE_URL}/api/v1/public/instrument" | jq

########################################
# 3) Deposit funds as ADMIN
#    Auth header format: Authorization: TOKEN <ADMIN_TOKEN>
########################################
echo "Depositing RUB=10000 to user ${USER_ID} (admin endpoint) ..."
json_post \
  "${BASE_URL}/api/v1/admin/balance/deposit" \
  "{\"user_id\":\"${USER_ID}\",\"ticker\":\"RUB\",\"amount\":10000}" \
  -H "Authorization: TOKEN ${ADMIN_TOKEN}"

echo # newline

########################################
# 4) Place a BUY limit order as the USER
#    Auth header: Authorization: TOKEN <USER_API_KEY>
########################################
echo "Placing limit BUY order: 10 USD @ 75 ..."
ORDER_JSON="$(json_post \
  "${BASE_URL}/api/v1/order" \
  '{"direction":"BUY","ticker":"USD","qty":10,"price":75}' \
  -H "Authorization: TOKEN '"${API_KEY}"'" )"

echo "Order response:"
echo "$ORDER_JSON" | jq

########################################
# 5) List current orders for the USER
########################################
echo "Current orders:"
curl "${CURL_FLAGS[@]}" \
  -H "Authorization: TOKEN ${API_KEY}" \
  "${BASE_URL}/api/v1/order" | jq

echo "✅ Done."
