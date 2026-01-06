#!/usr/bin/env bash
set -euo pipefail

API_BASE_URL="${API_BASE_URL:-http://localhost:8000}"
TENANT_ID="${TENANT_ID:-}"
FIREBASE_TOKEN="${FIREBASE_TOKEN:-}"

TMP_DIR="${TMP_DIR:-/tmp}"
RESP_BODY="${TMP_DIR}/helpo_test_resp.json"

if [[ -z "${TENANT_ID}" ]]; then
  echo "Missing TENANT_ID. Set TENANT_ID before running."
  exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "curl is required."
  exit 1
fi

request() {
  local method="$1"
  local url="$2"
  local data="${3:-}"
  local auth_header=()
  local tenant_header=()
  local content_header=()

  if [[ -n "${FIREBASE_TOKEN}" ]]; then
    auth_header=(-H "Authorization: Bearer ${FIREBASE_TOKEN}")
    tenant_header=(-H "X-Tenant-ID: ${TENANT_ID}")
  fi

  if [[ -n "${data}" ]]; then
    content_header=(-H "Content-Type: application/json")
  fi

  local code
  if [[ -n "${data}" ]]; then
    code=$(curl -sS -o "${RESP_BODY}" -w "%{http_code}" -X "${method}" \
      "${auth_header[@]}" "${tenant_header[@]}" "${content_header[@]}" \
      "${url}" -d "${data}")
  else
    code=$(curl -sS -o "${RESP_BODY}" -w "%{http_code}" -X "${method}" \
      "${auth_header[@]}" "${tenant_header[@]}" \
      "${url}")
  fi

  echo "${code}"
}

expect_success_or_skip() {
  local code="$1"
  local label="$2"
  if [[ "${code}" =~ ^2 ]]; then
    echo "[PASS] ${label}"
  elif [[ "${code}" == "403" ]]; then
    echo "[SKIP] ${label} (feature disabled or access denied)"
  else
    echo "[FAIL] ${label} (HTTP ${code})"
    cat "${RESP_BODY}"
    exit 1
  fi
}

echo "== Helpo OS Test Checklist (Smoke) =="

code=$(request "GET" "${API_BASE_URL}/health")
expect_success_or_skip "${code}" "health check"

if [[ -z "${FIREBASE_TOKEN}" ]]; then
  echo "[INFO] FIREBASE_TOKEN missing. Skipping authenticated API tests."
  exit 0
fi

code=$(request "GET" "${API_BASE_URL}/api/auth/me")
expect_success_or_skip "${code}" "auth me"

code=$(request "GET" "${API_BASE_URL}/api/menu/items")
expect_success_or_skip "${code}" "menu list"

ITEM_ID=$(python - <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    if data and isinstance(data, list) and "id" in data[0]:
        print(data[0]["id"])
except Exception:
    pass
PY
"${RESP_BODY}")

if [[ -z "${ITEM_ID}" ]]; then
  echo "[FAIL] No menu items found. Seed data is required."
  exit 1
fi

code=$(request "GET" "${API_BASE_URL}/api/orders")
expect_success_or_skip "${code}" "orders list"

draft_payload=$(cat <<JSON
{"tenant_id":"${TENANT_ID}","phone":"SIMULATOR_001","customer_name":"Test Customer","items":[{"id":${ITEM_ID},"quantity":1}],"order_type":"DELIVERY","payment_method":"CASH","address":"Test Street 1"}
JSON
)
code=$(request "POST" "${API_BASE_URL}/api/shop/draft" "${draft_payload}")
expect_success_or_skip "${code}" "shop draft"

token=$(python - <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    print(data.get("token",""))
except Exception:
    pass
PY
"${RESP_BODY}")

if [[ -z "${token}" ]]; then
  echo "[FAIL] Draft token missing."
  exit 1
fi

checkout_payload=$(cat <<JSON
{"tenant_id":"${TENANT_ID}","phone":"SIMULATOR_001","customer_name":"Test Customer","items":[{"id":${ITEM_ID},"quantity":1}],"order_type":"DELIVERY","payment_method":"CASH","address":"Test Street 1"}
JSON
)
code=$(request "POST" "${API_BASE_URL}/api/shop/checkout" "${checkout_payload}")
expect_success_or_skip "${code}" "shop checkout"

order_id=$(python - <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    print(data.get("order_id",""))
except Exception:
    pass
PY
"${RESP_BODY}")

if [[ -z "${order_id}" ]]; then
  echo "[FAIL] Order id missing after checkout."
  exit 1
fi

code=$(request "GET" "${API_BASE_URL}/api/shop/order/${order_id}")
expect_success_or_skip "${code}" "shop order status"

code=$(request "POST" "${API_BASE_URL}/api/shop/submit" "${checkout_payload}")
expect_success_or_skip "${code}" "shop submit (cash)"

order_code=$(python - <<'PY'
import json, sys
try:
    data = json.load(open(sys.argv[1]))
    print(data.get("order_code",""))
except Exception:
    pass
PY
"${RESP_BODY}")

if [[ -n "${order_code}" ]]; then
  code=$(request "GET" "${API_BASE_URL}/api/shop/${TENANT_ID}/track/${order_code}")
  expect_success_or_skip "${code}" "tracking info"
fi

if [[ -n "${DRIVER_PIN:-}" ]]; then
  driver_login=$(cat <<JSON
{"tenant_id":"${TENANT_ID}","pin_code":"${DRIVER_PIN}"}
JSON
)
  code=$(request "POST" "${API_BASE_URL}/api/driver/login" "${driver_login}")
  expect_success_or_skip "${code}" "driver login"
else
  echo "[INFO] DRIVER_PIN not set. Skipping driver app tests."
fi

echo "== Done =="
