# InsightHub — hướng dẫn cho Codex

## Architecture

- Dự án lab RAG Notebook, phát triển qua 7 ngày; đọc code hiện tại trước khi sửa.
- `web/`: Next.js 15 App Router, standalone output.
- `api/`: FastAPI, psycopg3, PostgreSQL 16 + pgvector 0.8.2.
- API commit metadata và enqueue qua Redis. `ingestion-worker/` chạy ARQ và gọi `process_document()` trong executor. API và worker dùng cùng runtime image.
- `infra/`, `observability/`, `security/`, `chatops-bot/`: các bài lab tiếp theo.

## Conventions

- **Commit** theo Conventional Commits. Dùng `<type>(<scope>): <mô tả ngắn>`, có thể bỏ `(<scope>)` khi thay đổi áp dụng cho cả repo. Chọn type theo thay đổi (`feat`, `fix`, `refactor`, `docs`, `test`, `ci`, `chore`, `perf`). Ví dụ `docs(lab): bổ sung quy ước đặt tên nhánh`.
- **Branch** theo mẫu `day{N}-<topic>` cho mỗi ngày lab. Viết chủ đề bằng chữ thường, nối các từ bằng dấu gạch ngang, như `day1-refactor`, `day2-mcp` và `day5-chatops-bot`.
- **PR title** theo mẫu `[Day N] <mô tả ngắn>`, với `N` khớp số ngày của nhánh. PR nộp bài refactor Day 1 dùng đúng tiêu đề `[Day 1] Refactor ingestion async + Redis queue`.
- **Secrets** được truyền qua biến môi trường. Khi chạy local, lưu giá trị thật trong `.env` đã được Git bỏ qua. Khi thêm biến, cập nhật `.env.example` bằng giá trị trống hoặc ví dụ an toàn. Không hardcode hay đưa khóa, token hoặc mật khẩu thật vào Git, PR, log hoặc artifact nộp bài.
- **Logging** trong Python dùng `logging.getLogger(...)` theo module. Dùng `INFO` cho tiến trình bình thường, `WARNING` khi phải retry hoặc dùng fallback, `ERROR` khi thao tác thất bại. Với ingestion, ghi `document_id`, trạng thái và số chunk khi có. Tránh ghi nội dung tài liệu hoặc câu hỏi của người dùng vào log.
  - Day 1 khuyến khích worker ghi log JSON có cấu trúc, mỗi sự kiện một dòng.
  - Day 5 yêu cầu ChatOps ghi audit log JSON cho mỗi lần gọi công cụ. Ghi thời điểm, người gọi, tên công cụ, tham số đã lọc thông tin nhạy cảm, trạng thái phê duyệt và kết quả tóm tắt theo `chatops-bot/app/audit.py`.
- Code Python tuân thủ PEP 8, có type hints và giữ phong cách hiện có. Với bài refactor Day 1, dùng `ruff format` và kiểm tra kiểu bằng `mypy --strict`.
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
bash scripts/verify-day-1.sh       # kiểm tra worker, HTTP 202 và trạng thái ready
bash scripts/verify-day-2.sh       # sau cấu hình MCP Day 2
python3 -m unittest discover -s scripts/tests -v
```

Chạy verify phù hợp phần vừa sửa. Báo rõ phần PASS, FAIL và kiểm tra chưa chạy.
Các script verify Day 1–7 kiểm tra artifact học viên, không phải tất cả đều PASS ở v0.

## Constraints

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
- Khi làm bài lab, lưu ít nhất 3 prompt thực tế của ngày vào `ai-prompts/day{N}.md`, kèm lý do prompt hiệu quả và phần học viên đã điều chỉnh. Nộp kết quả verify cùng artifact của ngày.

## References

- `GETTING_STARTED.md`: cài đặt và chạy dự án.
- `docs/CODEX.md`: đăng nhập, permissions, MCP và kiểm tra Codex.
- `Running-Project-Specification-Student.md` quy định cách đặt tên nhánh, commit, PR (§4.3), cách ghi prompt (§4.4) và tiêu chí Day 1 (§5.4).
- `docs/lab-guides/`, `docs/DAILY-WORKFLOW.md`: hướng dẫn và artifact từng ngày.
