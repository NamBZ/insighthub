# InsightHub — Getting Started (Student Edition)

> **Module 7: AI-Native DevOps · Running Project**
> File này là **bước đầu tiên** của bạn với InsightHub. Đọc xong → setup xong → ready Day 1.
> Thời gian: ~45-60 phút (làm 1 lần, lab thông suốt cả khoá).

---

## Tổng quan 30 giây

**InsightHub** = web app RAG Notebook (như Google NotebookLM):
- User upload tài liệu → hệ thống chunk + embed → lưu pgvector.
- Hỏi câu hỏi → retrieve + LLM generate câu trả lời.

**Bạn KHÔNG xây app từ đầu**. App code đã có sẵn. Nhiệm vụ của bạn qua **7 ngày**:

| Day | Việc làm trên InsightHub |
|---|---|
| 1 | Refactor: tách `ingestion-worker` + Redis queue. Cập nhật `AGENTS.md`. |
| 2 | Cấu hình MCP servers (4+). Debug qua MCP. |
| 3 | AI sinh Terraform + GitHub Actions. Deploy lên K8s. |
| 4 | Instrument Prometheus + anomaly detection + AI RCA. |
| 5 | Build Slack ChatOps bot có MCP backend. |
| 6 | Red-team với Promptfoo + LiteLLM gateway + cost dashboard. |
| 7 | Demo production-grade deployment. |

---

## 1. Trước khi clone — Pre-class checklist

Kiểm tra máy bạn đã sẵn sàng. Mỗi item phải PASS:

| # | Yêu cầu | Verify |
|---|---|---|
| 1 | macOS / Linux / Windows + WSL2 | `uname -a` |
| 2 | RAM ≥ 16GB | Activity Monitor / System Settings |
| 3 | Disk free ≥ 30GB | `df -h` |
| 4 | Docker Desktop running | `docker info` |
| 5 | Node.js 20+ | `node -v` |
| 6 | Python 3.11+ | `python3 --version` |
| 7 | Git 2.40+ | `git --version` |
| 8 | Codex CLI | `codex --version` |
| 9 | (Day 3+) kubectl, helm, terraform, aws-cli | `kubectl version --client && helm version && terraform -version && aws --version` |
| 10 | GitHub SSH key | `ssh -T git@github.com` |

**Cài thiếu:**
```bash
# macOS
brew install docker node@20 python@3.11 git kubectl helm terraform awscli
npm install -g @openai/codex
codex login
codex login status

# Linux (Debian/Ubuntu)
# Follow each tool's official install guide
```

---

Xem [docs/CODEX.md](docs/CODEX.md) để chọn đăng nhập ChatGPT/API key, cấu hình permissions và MCP.

## 2. Clone repo + setup môi trường

```bash
# 1. Clone (trainer cung cấp URL repo)
git clone <repo-url> insighthub
cd insighthub

# 2. Tạo .env nếu chưa có
cp -n .env.example .env
# Điền POSTGRES_PASSWORD cho DB mới. Nếu dùng volume cũ, giữ nguyên
# DATABASE_URL và dùng đúng tài khoản, mật khẩu đã khởi tạo volume.

# (Tùy chọn) Mở .env và điền API key thật cho chất lượng tốt:
#   ANTHROPIC_API_KEY=sk-ant-...
#   VOYAGE_API_KEY=pa-...
#   EMBEDDING_PROVIDER=voyage
#
# Không điền cũng được — hệ thống chạy chế độ fallback (local embedding + extractive answer).

# 3. Verify môi trường
bash scripts/verify-setup.sh
# → Phải pass tất cả core tools. Fix mọi [FAIL] trước khi tiếp tục.
```

---

## 3. Chạy stack Day 1 và smoke test

```bash
# Khởi động web, api, postgres, redis và ingestion-worker
docker compose up --build
# → Lần đầu mất 3-5 phút build image. Lần sau nhanh hơn (cached layers).

# Mở terminal khác, smoke test
bash scripts/smoke-test.sh
```

**Output mong đợi**:
```
[1] API liveness... PASS
[2] API readiness (DB)... PASS
[3] Web health... PASS
[4] Upload tài liệu mẫu... PASS
[5] Truy vấn RAG... PASS
[6] Prometheus metrics... PASS
=== Kết quả: 6 PASS / 0 FAIL ===
```

**Mở browser**:
- Web UI: http://localhost:3000
- API docs: http://localhost:8000/docs
- Metrics: http://localhost:8000/metrics

Upload sample doc → hỏi câu hỏi → thấy answer (có thể không chính xác lắm nếu dùng local fallback, NHƯNG pipeline phải end-to-end).

---

## 4. Tour codebase 5 phút

```
insighthub/
├── 📦 web/                     # Next.js 15 frontend — CHO SẴN, không sửa
├── 📦 api/                     # FastAPI gateway — CHO SẴN (Day 1 sẽ refactor 1 service)
│   ├── app/main.py             # entrypoint
│   ├── app/routers/            # /chat, /documents, /health
│   ├── app/services/           # ingestion, embeddings, llm, retrieval
│   │   └── ingestion.py        # ⚠️ Day 1 refactor TARGET
│   └── app/core/               # config, db, metrics
├── 📦 ingestion-worker/        # ARQ worker dùng chung pipeline với API
├── 📦 chatops-bot/             # ⚠️ Skeleton — Day 5 bạn hoàn thiện
├── 📦 infra/db/init.sql        # Postgres schema + pgvector + HNSW index
├── 📦 infra/                   # ⚠️ TRỐNG — Day 3 bạn sinh Terraform
├── 📦 observability/           # ⚠️ TRỐNG — Day 4 bạn thêm Prometheus rules
├── 📦 security/                # ⚠️ Day 6 — Promptfoo config
├── 📦 sample-docs/             # Tài liệu mẫu (có 1 file chứa injection cho Day 6)
├── 📦 docs/
│   ├── lab-guides/             # Hướng dẫn từng Day (mở khi đến ngày đó)
│   ├── pre-reading/            # Tài liệu đọc trước
│   └── TRAINER-SETUP.md        # (cho trainer — bạn có thể bỏ qua)
├── scripts/
│   ├── verify-setup.sh         # Check môi trường
│   ├── smoke-test.sh           # Test upload 202 → ready → chat
│   └── verify-day-{1..7}.sh    # Verify artifact mỗi Day
├── docker-compose.yml          # Day 1 — 5 service
├── .env.example                # Template env vars
├── codex-config.toml.template   # Day 2 — merge → .codex/config.toml (xem docs/CODEX.md)
└── AGENTS.md                   # Hướng dẫn Codex — cập nhật theo bài lab
```

**3 file quan trọng nhất:**

1. **`AGENTS.md`** — "bộ não persistent" của AI agent. Có sẵn 6 section; Day 1 cập nhật theo code sau refactor.
2. **`api/app/services/ingestion.py`** — chứa logic ingest. Day 1 refactor target.
3. **`docker-compose.yml`** — Day 1 thêm Redis + ingestion-worker → thành 5 service.

---

## 5. Workflow hàng ngày (Day 1-6)

```
┌─────────────────────────────────────────────────────────────┐
│  Trước buổi học (đêm hôm trước, 1 giờ)                       │
│  └─ Đọc docs/pre-reading/DayN-*.md                          │
│  └─ Đọc docs/lab-guides/DayN-*.md (skim — overview)         │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│  Trong buổi học (2.5h tại lớp)                              │
│  └─ Mentor giảng + demo + Q&A                                │
│  └─ Bạn follow + bắt đầu lab                                 │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│  Sau buổi học (homework — 1-2h)                              │
│  └─ Hoàn thiện artifact theo docs/lab-guides/DayN            │
│  └─ Chạy `bash scripts/verify-day-N.sh`                     │
│  └─ Commit + push lên repo cá nhân                          │
│  └─ Submit qua Slack #day{N}-submissions (link PR + verify) │
└─────────────────────────────────────────────────────────────┘
                          ↓
┌─────────────────────────────────────────────────────────────┐
│  Trong vòng 24h: Trainer return rubric qua Slack DM         │
└─────────────────────────────────────────────────────────────┘
```

### Branch convention

```bash
# Mỗi Day → 1 branch
git checkout -b day1-refactor

# Sau khi hoàn thiện
git push origin day1-refactor
gh pr create --title "[Day 1] Refactor ingestion async + Redis queue" \
             --body "See ai-prompts/day1.md for AI workflow."
```

### Submission format (Slack)

```
Day 1 — <Your Name>

✓ Repo: https://github.com/<u>/insighthub
✓ AGENTS.md: <URL>
✓ PR refactor: <URL>
✓ Prompt log: ai-prompts/day1.md
✓ Verify output:
   bash scripts/verify-day-1.sh → 7 PASS / 0 FAIL ✓
   docker compose ps → 5 service Running
```

---

## 6. Chế độ chạy: 4 mode

InsightHub hỗ trợ 4 mode provider — đổi qua `.env`, không sửa code:

### Mode A: Gemini (DEFAULT — recommend cho lab) 🌟

Free tier hào phóng. 1 key cho cả LLM + embedding.

```bash
# .env
LLM_PROVIDER=gemini
GEMINI_API_KEY=<paste-key-here>

EMBEDDING_PROVIDER=gemini
# Embedding model + dim mặc định đã set, không cần đổi
```

→ Đăng ký free tại https://aistudio.google.com/apikey (Google account đủ).
→ Quality tốt, đủ cho Day 1-7. Free tier ~1500 req/day.

### Mode B: Anthropic Claude + Voyage embedding

Premium quality. 2 keys.

```bash
LLM_PROVIDER=anthropic
ANTHROPIC_API_KEY=sk-ant-...

EMBEDDING_PROVIDER=voyage
VOYAGE_API_KEY=pa-...
```

→ Chất lượng cao nhất cho RAG. Khuyến nghị cho production demo.
→ Cost ~$15-30/khoá per student.

### Mode C: Ollama on-prem (deepseek-r1:14b) 🏢

Không cần API key. Run local — phù hợp enterprise concern data privacy.

```bash
# Khởi động với profile ollama
docker compose --profile ollama up --build

# Pull model (lần đầu ~9GB, 5-15 phút)
docker compose exec ollama ollama pull deepseek-r1:14b

# .env
LLM_PROVIDER=ollama
EMBEDDING_PROVIDER=ollama
```

→ Yêu cầu RAM ≥ 16GB. Có GPU NVIDIA tốt hơn (uncomment GPU block trong compose).
→ Chất lượng kém hơn Gemini/Claude nhưng zero cloud cost.
→ Hữu ích cho lab demo "AI on-prem" Day 6.

### Mode D: Local fallback (no API key, no Ollama)

```bash
LLM_PROVIDER=gemini      # vẫn để vậy
GEMINI_API_KEY=          # trống → fallback extractive

EMBEDDING_PROVIDER=local # hash-based deterministic
```

→ Pipeline chạy được nhưng retrieval rất kém, answer chỉ trích đoạn.
→ Chỉ dùng cho smoke test trước Day 1, KHÔNG đủ cho Day 7.

**Khuyến nghị lộ trình**:
- Day 1-7: **Mode A (Gemini)** cho 95% học viên.
- Day 6 (Security): demo thêm **Mode C (Ollama)** khi nói về data privacy.
- **Mode D** chỉ khi smoke test môi trường.

---

## 7. Cost expectations

InsightHub là **lab cá nhân**. Tách chi phí coding agent và chi phí runtime:

| Thành phần | Cách theo dõi |
|---|---|
| Codex đăng nhập ChatGPT | Usage/giới hạn theo gói của tài khoản |
| Codex dùng OpenAI API key | Usage và billing OpenAI theo model/token thực tế |
| RAG generation + embedding | Billing riêng của Gemini/Anthropic/Voyage/OpenAI đã chọn |
| AWS (Day 3+) | AWS Budgets, theo tài nguyên triển khai |
| GitHub Actions / Grafana | Usage theo gói tài khoản |

Không cộng một mức phí Codex cố định vào lab: cách đăng nhập và model quyết định
chi phí. `/status` cho biết trạng thái phiên, không thay thế trang billing.
Day 6 dùng gateway để giới hạn chi phí các request thực sự đi qua gateway.
Xem [hướng dẫn Codex](docs/CODEX.md) cho đăng nhập, MCP và gateway.

---

## 8. Troubleshooting nhanh

| Problem | Fix |
|---|---|
| `docker compose up` báo port conflict | Stop other apps using 8000, 5432, 3000; `docker compose down` |
| `EMBEDDING_DIM mismatch` error trong logs | `.env` `EMBEDDING_DIM` phải khớp `VECTOR(n)` trong `infra/db/init.sql` |
| Web/API không thấy nhau | `API_INTERNAL_URL=http://api:8000` (dùng service name, không localhost) |
| `pgvector extension not found` | `docker compose down -v` (xóa volume cũ) + `docker compose up` (init lại) |
| Upload PDF lỗi extract | PDF có thể là image-only → cần OCR. Thử file .md/.txt trước. |
| Chat answer "Không tìm thấy" | Embedding mode local kém — chuyển sang `voyage` với API key |
| `codex` không chạy | `npm install -g @openai/codex` + Node 20+; `codex login` |

**Còn vướng?** Xem [`docs/STUDENT-FAQ.md`](docs/STUDENT-FAQ.md) hoặc hỏi Slack `#help`.

---

## 9. Tham khảo nhanh — Endpoints

### API (FastAPI, port 8000)

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Service info |
| `GET` | `/healthz` | Liveness probe |
| `GET` | `/readyz` | Readiness (check DB) |
| `GET` | `/metrics` | Prometheus metrics |
| `GET` | `/docs` | OpenAPI Swagger UI |
| `POST` | `/documents` | Upload file (multipart) |
| `GET` | `/documents` | List all documents |
| `DELETE` | `/documents/{id}` | Xóa tài liệu, chunk và embedding. Trả `204` khi thành công hoặc `404` khi tài liệu không tồn tại. |
| `POST` | `/chat` | RAG query `{question, top_k?}` |

Bạn có thể xóa cả tài liệu đang `pending`. Sau khi transaction xóa hoàn tất, các lượt chat mới sẽ không truy xuất được các chunk của tài liệu đó. Nội dung upload chỉ được giữ tạm trong job ARQ. Nếu Redis mất kết nối, payload còn lại sẽ được dọn khi worker nhận job hoặc khi payload hết TTL. Nếu tài liệu bị xóa ngay lúc upload đang enqueue, request upload có thể trả `410 Gone`.

`POST /chat` trả `sources` là danh sách tên file. Trường `source_details` bổ sung điểm cosine similarity theo cùng thứ tự.

```json
{
  "sources": ["guide.pdf", "notes.md"],
  "source_details": [
    {"filename": "guide.pdf", "similarity": 0.9237},
    {"filename": "notes.md", "similarity": 0.0}
  ]
}
```

Ví dụ trên trích phần nguồn của response. Mỗi điểm là giá trị cao nhất trong các chunk được truy xuất mang cùng tên file, tính bằng `1 - cosine_distance`. Điểm có thể âm hoặc bằng 0. API trả `null` khi nguồn thiếu điểm hợp lệ. Chat hiển thị hai chữ số thập phân cho biết mức tương đồng giữa câu hỏi và nội dung nguồn.

### Web (Next.js, port 3000)

| Path | Mô tả |
|---|---|
| `/` | Upload UI + Chat UI |
| `/api/health` | Liveness probe |
| `/api/documents` | Proxy → backend |
| `/api/documents/{id}` | Proxy lệnh `DELETE` từ nút Xóa trong danh sách tài liệu |
| `/api/proxy` | Generic proxy → backend |

### Database (Postgres, port 5432)

```bash
docker compose exec postgres psql -U insighthub -d insighthub

# Quick queries:
SELECT * FROM documents ORDER BY created_at DESC LIMIT 5;
SELECT count(*) FROM chunks;
SELECT extversion FROM pg_extension WHERE extname = 'vector';
```

---

## 10. Khi nào đọc tài liệu nào

| Vấn đề bạn đang gặp | Đọc |
|---|---|
| "Lý thuyết Day N — vì sao thế?" | `docs/pre-reading/DayN-*.md` |
| "Day N tôi phải làm gì?" | `docs/lab-guides/DayN-*.md` |
| "Setup tool này thế nào?" | `tools-handbook-v3/DayN-*.md` (trainer cung cấp) |
| "Yêu cầu nộp + rubric?" | `Running-Project-Specification-Student.md` (trainer cung cấp) |
| "Lỗi này fix thế nào?" | `docs/STUDENT-FAQ.md` |
| "Workflow daily submission?" | `docs/DAILY-WORKFLOW.md` |

---

## 11. Tự kiểm tra trước Day 1

Trả lời ✅ trước khi đến Day 1:

```
[ ] bash scripts/verify-setup.sh → all PASS
[ ] docker compose up → 5 service Running
[ ] bash scripts/smoke-test.sh → 6 PASS / 0 FAIL
[ ] Mở http://localhost:3000 → upload sample doc → hỏi câu hỏi → có answer
[ ] Đã đọc docs/pre-reading/Day1-AI-Coding-Agents.md
[ ] codex --version works + codex login status OK
[ ] Đã kiểm tra usage/billing Codex theo tài khoản ChatGPT hoặc OpenAI API
[ ] GitHub repo cá nhân tạo xong + add SSH key
[ ] Slack workspace InsightHub Lab joined (#help, #day1-submissions...)
```

Nếu 9/9 ✅ → ready Day 1.

---

## Lời nhắn

7 ngày sắp tới là một hành trình thực tế. Bạn sẽ:
- **Refactor** một codebase production-like bằng AI agent (Day 1).
- **Sinh Terraform + pipeline** bằng AI và policy gate (Day 3).
- **Build observability stack** với AI RCA (Day 4).
- **Build ChatOps bot** an toàn cho production (Day 5).
- **Red team** chính app mình + build cost discipline (Day 6).

Khác biệt giữa "vibe-coder" và "AI-native engineer" sau Module 7:
- Vibe-coder: AI bảo gì làm nấy.
- AI-native: hiểu code AI sinh, kiểm tra mỗi step, kiểm soát cost.

**Hẹn gặp ở Day 1.** 🚀

---

*Getting Started v3.0 · InsightHub Running Project · Module 7 AI-Native DevOps*
