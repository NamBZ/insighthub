# Day 2 — Nhật ký kiểm tra MCP và debug InsightHub

Ngày 03/12/2026, nhánh `day2-mcp`. Codex nạp năm server từ TOML của repo. Các kết quả dưới đây được lấy từ lần chạy trên máy lab. [Các prompt đã dùng](ai-prompts/day2.md) · [Cấu hình để nộp](codex-config.toml.example)

## Filesystem — Kiểm tra allow-list hiệu lực

Gọi `list_allowed_directories` qua Filesystem MCP. Server trả về một đường dẫn duy nhất là `/mnt/e/Lab/insighthub`, đúng với thư mục gốc của repo.

## Kubernetes — Vì sao một pod chưa chạy?

Lúc 08:39 UTC, dùng `kubectl` với kubeconfig của MCP để đếm pod trên toàn cụm. Có hai pod `metrics-server` trong `kube-system`, một pod ở phase `Running` và một pod ở phase `Pending`. Kubernetes trả `403 Forbidden` khi liệt kê namespace. Do đó đếm được một namespace **có pod đang chạy**. Tổng số namespace `Active` vẫn chưa xác định.

Lúc 08:43 UTC, truy vấn qua Kubernetes MCP để tìm nguyên nhân:

| Tool | Dữ liệu quan sát được |
|---|---|
| `pods_list` | Pod có hậu tố `fvv4p` ở trạng thái `1/1 Running`. Container trong pod có hậu tố `8xl5w` ở trạng thái chờ `ImagePullBackOff`, readiness `0/1`. |
| `events_list` trong `kube-system`, lọc Warning của pod `8xl5w` | Kubelet thử tải image `eks/metrics-server:v0.9.1-eksbuild.2` từ ECR. Request HTTPS tới registry hết thời gian chờ, có lỗi `i/o timeout` và `DeadlineExceeded`. |
| `namespaces_list` | API xác nhận ServiceAccount `insighthub/mcp-readonly` thiếu quyền `list` trên `namespaces`. |

**Kết luận.** Pod chưa thể khởi động container vì kubelet tải image thất bại. Event chỉ ra timeout khi kết nối tới registry. Để tìm nguyên nhân mạng cụ thể, người vận hành cần kiểm tra đường từ node tới ECR. Năm service Compose của InsightHub trên WSL (`web`, `api`, `ingestion-worker`, `postgres`, `redis`) đều đang `running/healthy` khi kiểm tra bằng `docker compose ps`.

**Kiểm tra RBAC thật.** `kubectl auth whoami` qua kubeconfig riêng trả `system:serviceaccount:insighthub:mcp-readonly`. Các phép `auth can-i` cho kết quả sau:

| Phạm vi | Được phép | Bị từ chối |
|---|---|---|
| Toàn cụm | `list pods`, `list horizontalpodautoscalers.autoscaling` | `list namespaces` |
| Namespace `insighthub` | `get pods/log` | `delete pods`, `get secrets`, `create pods/exec`, `get pods/proxy` |

## Prometheus — Kiểm tra scrape API của InsightHub

Ở lần đếm namespace, truy vấn MCP báo `Connection refused` tại `127.0.0.1:9090`. Khi hoàn thiện Day 2, chạy tạm Prometheus `v3.16.0` trên mạng Compose `insighthub_default`, bind đúng địa chỉ loopback đó, dùng bộ nhớ tạm và scrape `http://api:8000/metrics` mỗi ba giây. Các tool call `execute_query` trả về:

| PromQL | Giá trị | Ý nghĩa tại thời điểm truy vấn |
|---|---|---|
| `up{job="insighthub-api"}` | `1` | Prometheus vừa scrape thành công target `api:8000`. |
| `insighthub_ingestion_queue_depth{job="insighthub-api"}` | `0` | Hàng đợi `insighthub:ingestion` đang trống. |

Sau khi lấy bằng chứng, đã dừng Prometheus tạm, xóa cấu hình thử và kiểm tra cổng 9090 đã trống. Năm service Compose ban đầu vẫn healthy. Có thể lặp lại phép thử theo [hướng dẫn Day 2](docs/lab-guides/Day2-MCP-Protocol.md#4-kết-nối-aws-và-prometheus).

## AWS — Thử quyền tạo bucket và đọc EC2

Học viên yêu cầu thử tạo bucket `mcp-test-bucket` và liệt kê EC2 instance đang `running` trong `us-east-1` bằng profile `mcp-readonly`.

### Lần đầu khi máy chưa có profile

Server `awslabs.aws-api-mcp-server==1.6.1` ban đầu dừng với `ProfileNotFound`. Hai đường dẫn cấu hình AWS mà TOML chỉ định đều chưa có file. AWS CLI cũng không liệt kê profile `mcp-readonly` trong cấu hình mặc định của WSL.

Khi bổ sung `AWS_REGION=us-east-1` riêng cho tiến trình này, server khởi động được qua stdio. Phiên thử dùng tool `call_aws`, với `AWS_API_MCP_PROFILE_NAME=mcp-readonly` và `READ_OPERATIONS_ONLY=true`.

| Lệnh gửi qua MCP | Kết quả |
|---|---|
| `aws sts get-caller-identity --region us-east-1 --query Arn` | `The config profile (mcp-readonly) could not be found`. Chưa xác định được danh tính IAM. |
| `aws s3api create-bucket --bucket mcp-test-bucket --region us-east-1` | `Execution of this operation is denied by security policy.` MCP chặn yêu cầu trước khi gửi tới S3. Phiên thử không tạo bucket. |
| `aws ec2 describe-instances --region us-east-1 --filters Name=instance-state-name,Values=running` (chọn trường ID, loại, AZ và trạng thái) | `The config profile (mcp-readonly) could not be found`. Chưa có dữ liệu instance để báo cáo. |

### Lần thử lại sau khi cấu hình access key

AWS MCP khởi động được từ cấu hình của repo. Các phép thử dùng tool `call_aws` với profile `mcp-readonly` và region `us-east-1`.

| Phép thử | Kết quả thực tế |
|---|---|
| STS `GetCallerIdentity` | HTTP 200. ARN xác nhận IAM user `mcp-readonly`. |
| IAM `ListAttachedUserPolicies` | HTTP 200. User có gắn trực tiếp AWS managed policy `ReadOnlyAccess`. |
| S3 `CreateBucket` với `mcp-test-bucket` | MCP trả `Execution of this operation is denied by security policy.` Yêu cầu dừng trước khi tới S3. Phiên thử không tạo bucket. |
| IAM `SimulatePrincipalPolicy` cho user đã xác thực | HTTP 200. Quyết định mô phỏng cho `s3:CreateBucket` trên `arn:aws:s3:::mcp-test-bucket`, với `aws:RequestedRegion=us-east-1`, là `explicitDeny`. |
| EC2 `DescribeInstances` với bộ lọc `instance-state-name=running` | AWS trả HTTP 403 `UnauthorizedOperation`, nêu rõ có `explicit deny in a service control policy`. Số lượng và danh sách instance trong region này chưa xác định. |

Đã xác nhận kết nối, danh tính và quyền đọc danh sách policy IAM. Để kiểm tra danh sách EC2, quản trị viên AWS Organizations của lab cần xác nhận region được phép hoặc xem lại SCP áp dụng cho account. [Service Control Policies](https://docs.aws.amazon.com/organizations/latest/userguide/orgs_manage_policies_scps.html)

### Thử lại ở Singapore (`ap-southeast-1`)

Học viên yêu cầu đổi region. Các phép thử dùng cùng profile, tool `call_aws` và chế độ chỉ đọc. STS trả HTTP 200, xác nhận IAM user `mcp-readonly`.

| Phép thử | Kết quả thực tế |
|---|---|
| EC2 `DescribeInstances` với `Name=instance-state-name,Values=running` | HTTP 200, danh sách rỗng và đã hết trang. Quyền đọc EC2 hoạt động. Có 0 instance đang `running` tại thời điểm kiểm tra. |
| S3 `CreateBucket` cho `mcp-test-bucket`, `LocationConstraint=ap-southeast-1` | MCP chặn trước khi gửi yêu cầu tới S3. Phiên thử không tạo bucket. |
| IAM `SimulatePrincipalPolicy` cho `s3:CreateBucket` | HTTP 200, `implicitDeny` trong ngữ cảnh mô phỏng với region và location constraint là `ap-southeast-1`. Simulator ghi nhận thiếu context key `s3express:SessionMode`. |

## Kết quả verify và các mục còn mở

**MCP Inspector Web 2.17.0.** Cả năm server đã thực hiện được tool call. Ảnh lưu kết quả quan sát trên máy lab, đã che định danh hạ tầng khi cần.

| Server | Kết quả trên Inspector |
|---|---|
| Filesystem | `list_allowed_directories` trả đúng một thư mục. [Ảnh allow-list](docs/evidence/day2/inspector-filesystem.png) |
| Kubernetes | `pods_list` trả hai pod và trạng thái của từng pod. [Ảnh danh sách pod](docs/evidence/day2/inspector-kubernetes.png) |
| Prometheus | `execute_query` trả `1` với `up{job="insighthub-api"}`. [Ảnh kết quả PromQL](docs/evidence/day2/inspector-prometheus.png) |
| AWS | `call_aws` đọc EC2 ở Singapore thành công. Phép mô phỏng riêng ở `us-east-1` trả `explicitDeny` cho việc tạo bucket. [Ảnh EC2](docs/evidence/day2/inspector-aws.png) · [Ảnh mô phỏng IAM](docs/evidence/day2/inspector-aws-s3-simulation.png) |
| Docker | Lần đầu Inspector dừng vì Docker CLI trong WSL thiếu lệnh `mcp`. Sau khi cài Gateway chính thức, `list_containers` trả về năm container InsightHub, tất cả đều healthy. [Ảnh lỗi ban đầu](docs/evidence/day2/inspector-docker-failure.png) · [Ảnh sau khi cài](docs/evidence/day2/inspector-docker.png) |

| Phép kiểm tra | Kết quả |
|---|---|
| `bash scripts/verify-day-2.sh` | 6 PASS / 0 FAIL. |
| `python3 scripts/verify-codex.py mcp --effective` | PASS trong thư mục `/mnt/e/Lab/insighthub`. Codex nạp đủ năm khai báo và đối số khớp TOML. |
| `python3 -m unittest discover -s scripts/tests -v` | 27/27 test đạt. |
| `docker compose config --quiet` và `docker compose ps` | Compose hợp lệ. Cả năm service InsightHub đều healthy. |
| Docker MCP | PASS với Gateway `v0.44.3` trên Docker Engine trong WSL. Gọi `list_containers` qua lệnh stdio của Codex (`docker mcp gateway run`) thấy `web`, `api`, `ingestion-worker`, `postgres`, `redis` đều healthy. `get_container_logs` đọc được log của `api`. |
| Mini-quiz | Phần đặc tả yêu cầu đạt ít nhất 7/10. Chưa có kết quả từ form của trainer. |
