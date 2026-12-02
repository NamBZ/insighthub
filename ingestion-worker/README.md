# Ingestion worker

`POST /documents` ghi metadata vào PostgreSQL rồi enqueue file qua ARQ. API trả
HTTP 202 với `id`, `filename`, `status=pending` và `chunk_count=0` sau khi xác nhận
job. Dùng `GET /documents` và tìm theo ID để xem trạng thái cuối. Khi danh sách
còn tài liệu `pending`, giao diện tự cập nhật mỗi 2 giây và dừng khi tất cả
tài liệu đã chuyển sang `ready` hoặc `failed`.

## Khởi chạy

Dùng Docker Compose có hỗ trợ build context `service:api` (Compose 2.22+).
Từ thư mục gốc, tạo `.env` từ `.env.example` nếu chưa có. Điền
`POSTGRES_PASSWORD` và kiểm tra `DATABASE_URL`, `REDIS_URL`. Với volume
`pgdata` hiện hữu, dùng đúng tài khoản và mật khẩu đã khởi tạo volume.
Compose truyền cùng cấu hình embedding cho API và worker. Có thể dùng
`EMBEDDING_PROVIDER=local` khi kiểm thử không có API key.

```bash
docker compose config --quiet
docker compose up -d --build --wait
bash scripts/smoke-test.sh
bash scripts/verify-day-1.sh
docker compose up -d --scale ingestion-worker=2
docker compose logs -f ingestion-worker
```

Image worker kế thừa runtime non-root của API. ARQ chạy
`worker.settings.WorkerSettings`. Mỗi replica có executor và DB pool riêng.
`INGESTION_CONCURRENCY` mặc định 2, `INGESTION_MAX_TRIES` mặc định 3 lần chạy
tổng cộng, `INGESTION_TIMEOUT_SECONDS` mặc định 540 giây. Lỗi kết nối DB tạm
thời được thử lại sau 5 rồi 10 giây. ARQ có thêm 60 giây để chốt trạng thái.
Thread đang thực thi có thể sống lâu hơn timeout. Khóa dòng khi ghi kết quả
ngăn một thread về muộn ghi đè trạng thái cuối hoặc tạo chunk trùng.
Khi toàn bộ worker dừng, Redis giữ payload đến hạn hết hiệu lực của ARQ
(mặc định 24 giờ từ lịch chạy ban đầu cho job tức thời).

## Quan sát

Scrape `api:8000/metrics` để đọc `insighthub_ingestion_queue_depth`. Chỉ tính ID
trong queue đã đến hạn, còn payload và chưa có lease đang chạy. Job chạy,
job deferred và retry đang backoff được loại khỏi mẫu. Kết quả được cache chung
15 giây trong Redis. Scrape từng replica worker ở cổng 9090 để thu counter
`insighthub_ingestion_errors_total`, cùng tên với counter lỗi enqueue ở API.
ARQ healthcheck theo hostname của từng container.

```promql
max by (cluster, queue) (insighthub_ingestion_queue_depth)
```

Mỗi API replica quan sát cùng một queue. Truy vấn trên lấy một giá trị cho mỗi
queue trong cluster. Redis mất kết nối cho kết quả `NaN`. Việc tính mẫu đọc ID
và key trạng thái ngay trong Redis, chi phí tỷ lệ với số job đến hạn.

## Khi upload trả 503 hoặc tài liệu kẹt pending

Response 503 chứa `id` nếu metadata đã commit. Nếu Redis mất kết nối trước khi
gửi lệnh enqueue, API chuyển tài liệu sang `failed`. Nếu mất ACK sau khi gửi,
API kiểm tra lại job và trạng thái DB. Khi chưa có bằng chứng, tài liệu vẫn
`pending`. Tra `GET /documents`, log theo ID và kiểm tra Redis cùng worker trước
khi quyết định upload lại. Mỗi HTTP POST mới tạo một tài liệu mới.

Job dùng ID `ingest:<document_id>`. Transaction ghi chunk khóa dòng tài liệu
rồi kiểm tra lại trạng thái. Nếu đã ready, lần phát lại trả chunk_count đã lưu.
Nếu đã failed hoặc bị xóa, worker không ghi chunk. Nếu API dừng giữa DB commit
và enqueue, hoặc Redis mất payload, DB chỉ còn metadata. Phải dùng lại file
gốc để phục hồi. Khi DB không ghi được lỗi cuối hoặc job hết hạn trước khi
chạy, bản ghi cũng có thể còn pending. Named volume Redis và AOF giảm rủi ro
mất payload khi restart.

## Test tích hợp

Trên một Compose project kiểm thử riêng có DB và Redis đang chạy, dùng lệnh sau
tại gốc repo. Bộ test tạo tài liệu riêng, kiểm tra ghi đồng thời và thu hồi các
dòng test. Các test queue dùng tên queue riêng.

```bash
docker compose run --rm -T --no-deps -e DAY1_INTEGRATION=1 \
  -v "$PWD/api/tests:/app/tests:ro" ingestion-worker \
  python -m unittest discover -s tests -v
```
