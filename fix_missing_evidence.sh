#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://localhost:8000}"

need(){ command -v "$1" >/dev/null || { echo "Missing $1"; exit 1; }; }
for b in curl jq; do need "$b"; done

mkdir -p deliverables/outputs

# 1) اكتشف التيكر
TICKER=$(curl -sS "$BASE_URL/api/v1/public/instrument" | jq -r '.[0].ticker')
echo "TICKER=$TICKER"

# 2) سجّل مستخدم مؤقت وخُذ api_key/user_id
REG_JSON=$(curl -sS -X POST "$BASE_URL/api/v1/public/register" \
  -H "Content-Type: application/json" -d "{\"name\":\"Azab-$(date +%s)\"}")
echo "$REG_JSON" | tee deliverables/outputs/register_fix.json
USER_API_KEY=$(jq -r '.api_key' <<<"$REG_JSON")
USER_ID=$(jq -r '.id' <<<"$REG_JSON")

USER_AUTH_H="Authorization: TOKEN ${USER_API_KEY}"

# 3) إيداع أدمن للمستخدم الجديد (يحتاج FORCE_ADMIN_* من البيئة)
jq -n --arg uid "$USER_ID" --arg tk "$TICKER" --arg amt "100000" \
  '{user_id:$uid, ticker:$tk, amount:($amt|tonumber)}' > /tmp/deposit.json

curl -sS -D deliverables/outputs/deposit.headers.txt \
     -o deliverables/outputs/deposit.json \
     -X POST "$BASE_URL/api/v1/admin/balance/deposit" \
     -H "$FORCE_ADMIN_HEADER_NAME: $FORCE_ADMIN_HEADER_VALUE" \
     -H "Content-Type: application/json" -d @/tmp/deposit.json | jq .

# 4) لقطة الدفتر قبل (للسجل)
curl -sS "$BASE_URL/api/v1/public/orderbook/${TICKER}?depth=5" \
  | jq > deliverables/outputs/orderbook_before_fix.json

# 5) BUY (direction/qty) + التقاط order_id
jq -n --arg t "$TICKER" '{ticker:$t, direction:"BUY", qty:1, price:100}' > /tmp/buy_body.json
curl -sS -D deliverables/outputs/order_buy_fix.headers.txt \
     -o deliverables/outputs/order_buy_fix.json \
     -X POST "$BASE_URL/api/v1/order" \
     -H "$USER_AUTH_H" -H "Content-Type: application/json" -d @/tmp/buy_body.json
BUY_ID=$(jq -r '.order_id // .id // empty' deliverables/outputs/order_buy_fix.json)
echo "BUY_ID=$BUY_ID" | tee deliverables/outputs/order_buy_fix.id.txt

# 6) SELL للمطابقة
jq -n --arg t "$TICKER" '{ticker:$t, direction:"SELL", qty:1, price:100}' > /tmp/sell_body.json
curl -sS -D deliverables/outputs/order_sell_fix.headers.txt \
     -o deliverables/outputs/order_sell_fix.json \
     -X POST "$BASE_URL/api/v1/order" \
     -H "$USER_AUTH_H" -H "Content-Type: application/json" -d @/tmp/sell_body.json
SELL_ID=$(jq -r '.order_id // .id // empty' deliverables/outputs/order_sell_fix.json)
echo "SELL_ID=$SELL_ID" | tee deliverables/outputs/order_sell_fix.id.txt

# 7) لقطة الدفتر بعد + الصفقات الأخيرة
curl -sS "$BASE_URL/api/v1/public/orderbook/${TICKER}?depth=5" \
  | jq > deliverables/outputs/orderbook_after.json

curl -sS "$BASE_URL/api/v1/public/transactions/${TICKER}?limit=5" \
  | jq > deliverables/outputs/transactions.json

echo "✅ Completed: BUY/SELL + orderbook_after + transactions"
