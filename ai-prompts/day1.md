# Day 1 — Nhật ký prompt của InsightHub

Ngày làm việc 02/12/2026, công cụ Codex. Mục tiêu là chuyển ingestion sang ARQ và Redis, sau đó kiểm tra trải nghiệm của người dùng từ lúc upload đến khi hỏi đáp hoặc xóa tài liệu. Các trích đoạn dưới đây giữ nguyên lời trong chat và được xếp theo thứ tự gửi. Phiên này không ghi thông tin model từ `/status`, thời điểm từng prompt hay số liệu usage.

Cách trình bày tham khảo nhật ký của Tuantrung. Phần kết quả và các quyết định bên dưới dựa trên phiên làm việc của repo này. [Mẫu Day 1](https://raw.githubusercontent.com/Tuantrung/insighthub/refs/heads/main/ai-prompts/day1.md)

## Prompt 1 — Tạo AGENTS.md và bổ sung conventions

```text
/init tạo instruction cho Codex với 6 mục Architecture/Conventions/Commands/Constraints/Domain/References
```

Học viên tiếp tục yêu cầu:

```text
Đầy đủ hơn về convension
- Commit: Conventional Commits
- Branch
- PR title
- Secrets
- Logging
Kiểm tra thêm Running-Project-Specification-Student.md để hoàn thiện hướng dẫn
```

**Vì sao hiệu quả.** Yêu cầu thứ hai chỉ rõ năm quy ước cần tra trong đặc tả. Kết quả là người làm lab có thể tra trực tiếp tên nhánh `day1-refactor`, tiêu đề PR và cách ghi log mà tránh đưa nội dung tài liệu vào log. `AGENTS.md` có 6 mục, 64 dòng.

## Prompt 2 — Đọc đường đi của một request upload ở v0

```text
Start Day 1
Đọc api/app/services/ingestion.py và api/app/routers/documents.py.
Giải thích điểm yếu kiến trúc của cách xử lý ingestion hiện tại.
Chưa sửa gì — chỉ phân tích.
```

**Kết quả.** Ở v0, `POST /documents` ghi metadata `pending`, gọi `ingest_document_sync()` ngay trong async handler và đợi `process_document()` xong mới trả `201`. Thời gian giữ request bao gồm cả lúc chờ embedding provider. Muốn tăng số tiến trình ingest cũng phải tăng số tiến trình API.

**Vì sao hiệu quả.** Việc chỉ định cả router lẫn service giúp tìm đúng điểm cần tách. Học viên dành lượt kế tiếp để lập kế hoạch cho worker sau khi đã xác định được pipeline dùng chung.

## Prompt 3 — Lập kế hoạch ARQ worker rồi mới triển khai

Ba yêu cầu trích từ prompt kiến trúc:

> Tái sử dụng trực tiếp hàm `process_document()` hiện có.

> Sử dụng `asyncio.get_running_loop().run_in_executor()` để thực thi `process_document()`.

> Không trả HTTP 202 nếu job chưa được enqueue thành công.

Học viên yêu cầu trình bày kiến trúc hiện tại, kiến trúc đề xuất, Mermaid, danh sách file, trade-off và kế hoạch test. Sau bước lập kế hoạch, học viên gửi “Tiếp tục hoàn thiện các giai đoạn”.

**Kết quả.** API commit metadata, enqueue với job ID theo document ID và trả `202` sau khi xác nhận job. Worker chạy pipeline psycopg đồng bộ trong executor, giới hạn concurrency và khóa dòng trước khi ghi chunk. Gauge `insighthub_ingestion_queue_depth` dùng Redis để đếm các job đã đến hạn và đang chờ worker.

**Vì sao hiệu quả.** Ba yêu cầu trên dẫn tới ba phép thử riêng. Dừng worker để kiểm tra thời gian trả response, gửi lại cùng tài liệu để kiểm tra ghi trùng và làm mất kết nối Redis để kiểm tra trường hợp API không xác nhận được enqueue.

## Prompt 4 — Hiển thị similarity của nguồn trong Chat

Trích từ yêu cầu backend và frontend:

> Tái sử dụng kết quả similarity từ pgvector, không thực hiện thêm truy vấn database hoặc tính toán embedding không cần thiết.

> Nếu nhiều chunk được gộp thành một nguồn tài liệu, sử dụng điểm similarity cao nhất của các chunk thuộc nguồn đó và giữ nguyên thứ tự nguồn hiện tại.

> Không nhầm similarity score với độ chính xác hoặc độ tin cậy của câu trả lời AI.

**Kết quả.** Truy vấn hiện có lấy cosine similarity bằng `1 - cosine_distance`. API giữ danh sách tên trong `sources` và bổ sung `source_details`. Chat hiển thị điểm bên cạnh tên file, giữ được điểm 0 và bỏ phần điểm khi dữ liệu thiếu.

**Vì sao hiệu quả.** Quy tắc gộp chunk và giữ thứ tự giúp kiểm tra cả giá trị lẫn vị trí của từng nguồn. Yêu cầu tương thích ngược cung cấp thêm ca kiểm thử với response cũ chỉ có `sources`.

## Prompt 5 — Bổ sung Compose vào plan và duyệt thực hiện

```text
Cập nhật docker-compose.yml: thêm service redis và ingestion-worker.
Tham chiếu cấu trúc 5 service. api và worker đều cần REDIS_URL.

Thêm vào plan
```

Sau đó học viên gửi “Thực thi plan”.

**Vì sao hiệu quả.** Yêu cầu này bổ sung điều kiện nghiệm thu ở cấp triển khai. Compose mặc định khởi chạy `postgres`, `redis`, `api`, `ingestion-worker` và `web`. API và worker lấy `REDIS_URL` từ cấu hình dùng chung. Ollama thuộc profile tùy chọn. Có thể kiểm tra lại bằng `docker compose config --services`.

## Prompt 6 — Tự cập nhật trạng thái sau khi upload

```text
UploadPanel.tsx: sau khi upload trả 202, document ở trạng thái 'pending'.
Hiện tại user phải reload để thấy status 'ready'.

Thêm auto-polling:
- Poll GET /api/documents mỗi 2 giây khi có bất kỳ document nào ở status='pending'
- Dừng poll khi không còn document 'pending'
- Hiển thị indicator "Worker đang xử lý — tự động cập nhật..."
- Dùng useEffect + setInterval + useRef (tránh closure stale state)
- Cleanup interval khi component unmount
```

**Kết quả.** UploadPanel đưa tài liệu vừa được tiếp nhận vào danh sách và bắt đầu polling. Một ref giữ request đang chạy để tránh chồng request. Khi hết tài liệu pending hoặc khi component unmount, effect dọn interval và hủy request còn lại.

**Vì sao hiệu quả.** Mốc hai giây và điều kiện dừng đều quan sát được trong trình duyệt. Bài thử theo dõi tài liệu từ `pending` sang `ready` và kiểm tra số request ngừng tăng sau đó.

## Prompt 7 — Xóa tài liệu kể cả khi ingestion đang chạy

Trích từ yêu cầu xóa tài liệu:

> Xử lý an toàn khi document đang ở trạng thái `pending` hoặc worker đang xử lý, tránh race condition và dữ liệu mồ côi.

> Trả HTTP 204 khi xóa thành công, HTTP 404 khi không tìm thấy document.

> Bảo đảm tài liệu đã xóa không còn được sử dụng trong retrieval và chat.

Học viên yêu cầu trình bày plan trước khi sửa, rồi chạy tests và smoke test.

**Kết quả.** Endpoint xóa theo ID trong transaction. Khóa dòng phối hợp với worker và khóa ngoại cascade xóa cả chunk lẫn embedding. File upload nằm tạm trong payload ARQ. API dọn job đang chờ, còn worker đã nhận job sẽ giải phóng payload khi kết thúc. Web xác nhận bằng tên file và cập nhật danh sách sau khi xóa.

**Vì sao hiệu quả.** Tình huống nêu trong prompt trở thành một integration test có thể lặp lại. Test cho worker dừng ở bước embedding, gọi DELETE, cho worker chạy tiếp rồi kiểm tra số chunk còn lại bằng 0. Một test khác xóa một trong hai tài liệu trùng tên và kiểm tra nội dung còn được đưa vào chat.

## Kết quả kiểm tra

| Kiểm tra | Kết quả trên stack lab cô lập |
|---|---|
| Stack và Day 1 | 5 service mặc định healthy. `bash scripts/verify-day-1.sh` đạt 11/11. Ở lần chạy trước khi mở PR, upload trả 202 sau 45 ms và lần poll đầu tiên ở giây thứ 5 đã thấy tài liệu ready. |
| Smoke test | `bash scripts/smoke-test.sh` đạt 6/6, gồm upload, chat và Prometheus. |
| Backend | Pytest với PostgreSQL, pgvector và Redis thật đạt 27 test và 2 subtest. Bao phủ retry, replay, lỗi Redis, similarity, xóa đồng thời, xóa trong lúc embed và truy xuất sau khi xóa. |
| Web | TypeScript và production build đạt. Lint đạt với preset kiểm thử tạm `next/core-web-vitals`. Chromium xác minh polling tự dừng, hủy hoặc xác nhận xóa, hiển thị lỗi và xử lý tài liệu đã xóa ở tab khác. |
| Công cụ của lab | `python3 -m unittest discover -s scripts/tests` đạt 27/27. |
| Schema | Giữ nguyên `infra/db/init.sql`; embedding nằm trên từng chunk dưới dạng `vector(1024)`. |

Các phép thử trước khi bổ sung phần Web cũng ghi nhận:

- Khi toàn bộ worker dừng, upload vẫn trả 202 sau 34 ms. Hai job chờ vẫn còn sau khi Redis restart. Khi gửi SIGTERM trong lúc giữ khóa dòng, cả hai tài liệu cuối cùng đều ready với một chunk cho mỗi tài liệu.
- Hai replica API cùng báo queue depth bằng 2 cho cùng một backlog. Với 10.000 job đến hạn trên máy lab, tính mẫu mới mất 62,44 ms và đọc lại từ cache mất 0,62 ms.
- Worker xử lý được TXT, MD, PDF hợp lệ. File rỗng cho 0 chunk, PDF hỏng chuyển sang `failed`.

**Giới hạn đã gặp.** Fallback embedding local sinh vector có giá trị NaN với chuỗi `InsightHub` trên cả v0 và Day 1. pgvector từ chối vector này. Các phép thử dùng provider local, chưa kiểm tra với credential của provider bên ngoài. Nếu Redis gián đoạn đúng lúc DELETE đã commit, dữ liệu tài liệu đã rời PostgreSQL nhưng payload Redis có thể còn đến khi worker xử lý hoặc TTL hết hạn.
