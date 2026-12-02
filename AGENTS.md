# InsightHub — hướng dẫn cho Codex

## Architecture

- Dự án lab RAG Notebook, phát triển qua 7 ngày; đọc code hiện tại trước khi sửa.
- `web/`: Next.js 15 App Router, standalone output.
- `api/`: FastAPI, psycopg3, PostgreSQL 16 + pgvector 0.8.2.
- Bản v0 ingest đồng bộ trong API. `ingestion-worker/` là bài tập Day 1, chưa có implementation.
- Day 1 tách worker ARQ + Redis; cập nhật mục này khi refactor hoàn tất.
- `infra/`, `observability/`, `security/`, `chatops-bot/`: các bài lab tiếp theo.

## Conventions

- Python: PEP 8, type hints; giữ phong cách code hiện có.
- Commit theo Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`).
- Hướng dẫn học viên viết bằng tiếng Việt; tên API và biến giữ tiếng Anh.
- Thay đổi vừa đủ cho task; không tự hoàn thành các bài lab khác.

## Commands

```bash
bash scripts/verify-setup.sh       # kiểm tra công cụ và Codex CLI
docker compose config --quiet     # kiểm tra cấu hình Compose
docker compose up --build         # chạy stack
bash scripts/smoke-test.sh        # cần stack đang chạy; upload dữ liệu mẫu
docker compose logs -f api
python3 scripts/verify-codex.py agents
bash scripts/verify-day-1.sh       # sau bài refactor Day 1; cần stack
bash scripts/verify-day-2.sh       # sau cấu hình MCP Day 2
python3 -m unittest discover -s scripts/tests -v
```

Chạy verify phù hợp phần vừa sửa. Báo rõ phần PASS, FAIL và kiểm tra chưa chạy.
Các script verify Day 1–7 kiểm tra artifact học viên, không phải tất cả đều PASS ở v0.

## Constraints

- Không hardcode hoặc commit credentials; dùng biến môi trường và `.env` được ignore.
- Không đọc/in nội dung `.env`, auth token hoặc private key nếu task không cần.
- `EMBEDDING_DIM` phải khớp `VECTOR(n)` trong `infra/db/init.sql`.
- pgvector >= 0.8.2. Giữ schema và API contract trừ khi task yêu cầu đổi.
- `process_document()` phải idempotent khi worker retry.
- Code psycopg sync trong worker async cần executor/thread để không block event loop.
- Không tự apply Terraform, xóa volume/DB hoặc deploy production khi chưa được yêu cầu.
- MCP: giới hạn filesystem vào repo; dùng kubeconfig/IAM read-only cho lab quan sát.
- Codex là công cụ phát triển. Không đổi LLM provider của app chỉ vì đổi coding agent.

## Domain

- Upload → chunk → embed → lưu pgvector → retrieve → generate câu trả lời có nguồn.
- Day 1: API enqueue rồi trả HTTP 202; worker chuyển tài liệu từ pending sang ready/failed.
- Generation và embedding có provider riêng. Thiếu key có thể dùng fallback của ứng dụng.
- Lưu prompt và kết quả kiểm tra trong artifact của ngày tương ứng khi làm bài lab.

## References

- `GETTING_STARTED.md`: cài đặt và chạy dự án.
- `docs/CODEX.md`: đăng nhập, permissions, MCP và kiểm tra Codex.
- `Running-Project-Specification-Student.md`: yêu cầu và tiêu chí bài tập.
- `docs/lab-guides/`, `docs/DAILY-WORKFLOW.md`: hướng dẫn và artifact từng ngày.
