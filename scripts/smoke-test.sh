#!/usr/bin/env bash
# InsightHub — Smoke test ingestion async
# Chạy SAU khi `docker compose up` đã chạy xong.
# Kiểm tra pipeline RAG end-to-end: health → upload → chat.

set -u

API="${API_BASE_URL:-http://localhost:8000}"
WEB="${WEB_BASE_URL:-http://localhost:3000}"
PASS=0
FAIL=0

green(){ printf "\033[32m%s\033[0m\n" "$1"; }
red(){ printf "\033[31m%s\033[0m\n" "$1"; }

echo "=== InsightHub Smoke Test ==="
echo

# 1. API health
echo "[1] API liveness..."
if curl -sf "$API/healthz" >/dev/null; then
  green "    PASS — API sống"
  PASS=$((PASS+1))
else
  red "    FAIL — API không phản hồi $API/healthz"
  FAIL=$((FAIL+1))
fi

# 2. API readiness (DB)
echo "[2] API readiness (DB)..."
if curl -sf "$API/readyz" >/dev/null; then
  green "    PASS — DB sẵn sàng"
  PASS=$((PASS+1))
else
  red "    FAIL — DB chưa sẵn sàng"
  FAIL=$((FAIL+1))
fi

# 3. Web health
echo "[3] Web health..."
if curl -sf "$WEB/api/health" >/dev/null; then
  green "    PASS — Web sống"
  PASS=$((PASS+1))
else
  red "    FAIL — Web không phản hồi"
  FAIL=$((FAIL+1))
fi

# 4. Upload tài liệu mẫu
echo "[4] Upload tài liệu mẫu..."
upload_body=$(mktemp)
trap 'rm -f "$upload_body"' EXIT
http_code=$(curl -sS -o "$upload_body" -w '%{http_code}' -F "file=@sample-docs/so-tay-van-hanh.md" "$API/documents")
doc_id=$(python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["id"] if d["status"] == "pending" else "")' < "$upload_body")
status=""
if [[ "$http_code" == "202" && "$doc_id" =~ ^[0-9]+$ ]]; then
  for ((i=0; i<30; i++)); do
    status=$(curl -fsS "$API/documents" | python3 -c '
import json, sys
print(next((d["status"] for d in json.load(sys.stdin) if d["id"] == int(sys.argv[1])), ""))
' "$doc_id")
    [[ "$status" == "ready" || "$status" == "failed" ]] && break
    sleep 1
  done
fi
if [[ "$status" == "ready" ]]; then
  green "    PASS — Upload 202, tài liệu $doc_id đã ready"
  PASS=$((PASS+1))
else
  red "    FAIL — HTTP $http_code, document_id=$doc_id, status=$status"
  FAIL=$((FAIL+1))
fi

# 5. Chat query
echo "[5] Truy vấn RAG..."
CHAT=$(curl -sf -X POST "$API/chat" \
  -H "Content-Type: application/json" \
  -d '{"question":"InsightHub có mấy thành phần chính?"}' 2>/dev/null)
if echo "$CHAT" | grep -q '"answer"'; then
  green "    PASS — Chat trả về câu trả lời"
  PASS=$((PASS+1))
else
  red "    FAIL — Chat lỗi. Response: $CHAT"
  FAIL=$((FAIL+1))
fi

# 6. Metrics endpoint
echo "[6] Prometheus metrics..."
if curl -sf "$API/metrics" | grep -q "^insighthub_ingestion_queue_depth"; then
  green "    PASS — /metrics expose số liệu"
  PASS=$((PASS+1))
else
  red "    FAIL — /metrics không có dữ liệu"
  FAIL=$((FAIL+1))
fi

echo
echo "=== Kết quả: $PASS PASS / $FAIL FAIL ==="
[ "$FAIL" -eq 0 ] && green "InsightHub hoạt động đầy đủ." || red "Có lỗi — xem log: docker compose logs"
exit "$FAIL"
