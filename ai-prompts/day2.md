# Day 2 AI Prompts — MCP Protocol Integration

> Chứng minh AI-augmented workflow cho Day 2 của InsightHub.
> Bốn prompt dưới đây gộp các lượt hỏi cùng mục tiêu. Mỗi mục ghi bối cảnh, ràng buộc, lý do chọn cách tiếp cận và điều chỉnh sau review. **Time** là giờ gửi lượt hỏi đầu tiên của nhóm, tính theo UTC. [Mẫu nhật ký Day 2](https://raw.githubusercontent.com/Tuantrung/insighthub/refs/heads/main/ai-prompts/day2.md)

---

## Prompt 1 — Phân tích cấu hình JSON và tạo config.toml cho Codex

**Tool**: Codex CLI (`gpt-6.2-astra`)\
**Time**: 2026-12-03 07:24 UTC

**Prompt**:

```text
Tôi cần cấu hình 5 MCP server cho Codex trong repo InsightHub. Đề xuất cấu hình
JSON, giải thích command, args và env của từng server, rồi tạo .codex/config.toml.

1. Filesystem chỉ được truy cập thư mục tuyệt đối của repo InsightHub.
   Không cấp /, $HOME hay /home/user.
2. Docker dùng Gateway chính thức qua docker mcp gateway run.
3. Kubernetes chạy --read-only với ServiceAccount và kubeconfig riêng.
4. Prometheus kết nối endpoint của lab để chuẩn bị cho Day 4.
5. AWS dùng uvx chạy gói Python của AWS Labs với profile mcp-readonly.

Ghim phiên bản các gói npm/PyPI. Không dùng @latest hoặc @main trong args.
Truyền thông tin xác thực qua môi trường hoặc profile. Giữ khóa và token ngoài Git.
Hướng dẫn tôi kiểm tra Codex đã nạp cấu hình và gọi thử từng server.
```

**Agent output (tóm tắt)**:

- Tạo mẫu JSON và TOML cho năm server. Hai gói npm được ghim ở Filesystem `2.4.1` và Kubernetes `0.0.67`. Hai gói Python chạy qua `uvx` là `prometheus-mcp-server==1.6.2` và `awslabs.aws-api-mcp-server==1.6.1`. Docker dùng `docker mcp gateway run`. [Mẫu JSON](../.mcp.json.example) · [Mẫu TOML](../codex-config.toml.example)
- `list_allowed_directories` trả về duy nhất `/mnt/e/Lab/insighthub`. Với Prometheus tạm của lab, `execute_query` trả `1` cho `up{job="insighthub-api"}` và `0` cho độ sâu hàng đợi ingestion. [Ảnh Filesystem](../docs/evidence/day2/inspector-filesystem.png) · [Ảnh Prometheus](../docs/evidence/day2/inspector-prometheus.png)

**Điều chỉnh sau review**:

- ✅ Sau khi xem đề xuất JSON, tôi yêu cầu tạo `.codex/config.toml` để Codex nạp trực tiếp trong repo. Bản nộp giữ tên `codex-config.toml.example`.
- ✅ Tôi dùng kết quả gọi tool trong Inspector để kiểm tra kết nối. Riêng với Filesystem, tiêu chí đạt là server trả đúng một đường dẫn và đường dẫn đó trùng thư mục repo.

**Lý do prompt hoạt động**:

- Mỗi server có một ràng buộc kiểm tra được. Chỉ định sẵn lệnh Gateway, trình chạy `uvx` và thư mục được phép giúp tôi đối chiếu từng khai báo với hành vi khi chạy.

---

## Prompt 2 — Tạo Kubernetes RBAC cho ServiceAccount mcp-readonly

**Tool**: Codex CLI (`gpt-6.2-astra`)\
**Time**: 2026-12-03 07:32 UTC

**Prompt**:

```text
Tạo ServiceAccount mcp-readonly trong namespace insighthub cho kubernetes-mcp-server.
Day 4 cần xem trạng thái HPA. Day 5 cần đọc trạng thái pod và log xuyên namespace.

Dùng ClusterRole và ClusterRoleBinding. Chỉ cấp get, list, watch cho pods,
deployments, services, events, nodes, configmaps, ingresses, jobs, HPA, PVC và PV.
Với pods/log chỉ cần get. Loại quyền ghi, đọc Secrets, pods/exec và pods/proxy.

Đặt serviceaccount.yaml, clusterrole.yaml, clusterrolebinding.yaml và script Bash
tạo kubeconfig từ token ServiceAccount trong infra/k8s/mcp-readonly/.
Hướng dẫn tôi apply bằng tài khoản vận hành và kiểm tra quyền bằng kubeconfig mới.
```

**Agent output**:

- Tạo ba manifest và `create-kubeconfig.sh`. Script yêu cầu token với `--duration=1h` rồi ghi `~/.kube/mcp-viewer.kubeconfig` với quyền `0600`. [Manifest và script](../infra/k8s/mcp-readonly/)
- Trong terminal, `kubectl apply` báo ClusterRole và ClusterRoleBinding đã được tạo. ServiceAccount có sẵn được bổ sung annotation `last-applied-configuration` và trả trạng thái `configured`.

**Điều chỉnh sau review**:

- ✅ Tôi giữ phạm vi đọc xuyên namespace cho việc debug và giới hạn riêng `pods/log` ở verb `get`.
- ✅ Sau khi apply, tôi kiểm tra bằng kubeconfig mới. `kubectl auth whoami` xác nhận danh tính `system:serviceaccount:insighthub:mcp-readonly`.

**Security note sau review**:

Với danh tính đó, `kubectl auth can-i` trả `yes` cho `list pods`, `list horizontalpodautoscalers.autoscaling` và `get pods/log`. Trong namespace `insighthub`, cả bốn phép thử `create pods/exec`, `get pods/proxy`, `get secrets` và `delete pods` đều trả `no`. [Kết quả kiểm tra RBAC](../debug-session-day2.md)

**Lý do prompt hoạt động**:

- Nêu rõ việc cần làm ở Day 4 và Day 5 giúp xác định cặp tài nguyên và verb cần cấp. Yêu cầu thử cả quyền đọc lẫn thao tác bị cấm giúp phát hiện rule quá rộng dù server đã bật `--read-only`.

---

## Prompt 3 — Debug pod và kiểm tra sức khỏe InsightHub qua MCP

**Tool**: Codex CLI (`gpt-6.2-astra`) — Kubernetes MCP và Docker MCP\
**Time**: 2026-12-03 08:39 UTC\
**Thiết lập**: Cụm Kubernetes có hai pod `metrics-server` trong `kube-system`. Ứng dụng InsightHub chạy bằng Docker Compose trên WSL.

**Prompt**:

```text
Có bao nhiêu pod đang Running và bao nhiêu namespace đang Active trong cụm?
Nếu có pod chưa chạy, xem event của chính pod đó và cho tôi biết nguyên nhân.
Giữ nguyên quyền của ServiceAccount đang dùng.

Kiểm tra thêm năm service InsightHub qua Docker MCP. Nếu WSL thiếu lệnh docker mcp,
cài Gateway chính thức rồi thử lại. Đọc thử log api và lưu kết quả cho bài Day 2.
```

**Tool calls agent thực hiện**:

1. Kubernetes `pods_list` trả hai pod. Một pod `Running` và sẵn sàng `1/1`. Pod còn lại ở phase `Pending`, container báo `ImagePullBackOff`.
2. Kubernetes `events_list` trả cảnh báo `i/o timeout` và `DeadlineExceeded` khi kubelet tải image `eks/metrics-server:v0.9.1-eksbuild.2` từ ECR. [Ảnh pod](../docs/evidence/day2/inspector-kubernetes.png) · [Nhật ký event](../debug-session-day2.md)
3. Kubernetes `namespaces_list` trả `403 Forbidden`. Đếm được một namespace **có pod đang chạy**. Tổng số namespace `Active` của cụm chưa xác định.
4. Sau khi cài Docker MCP Gateway `v0.44.3` trên WSL, `list_containers` trả đủ năm service `web`, `api`, `ingestion-worker`, `postgres`, `redis`. Cả năm đều `healthy`. `get_container_logs` đọc được log của `api`. [Ảnh Docker Inspector](../docs/evidence/day2/inspector-docker.png)

**RCA agent trả về**:

```text
Pod metrics-server chưa khởi động được vì kubelet tải image từ ECR bị timeout.
ImagePullBackOff là trạng thái chờ giữa các lần thử lại. Muốn xác định nguyên nhân
mạng cụ thể, cần kiểm tra đường kết nối từ node tới registry.
```

**Điều chỉnh sau review**:

- ✅ Tôi ghi riêng số pod `Running` và số namespace có pod `Running`, đồng thời giữ kết quả `403` cho câu hỏi về tổng số namespace `Active`.
- ✅ Khi Inspector báo Docker CLI thiếu lệnh `mcp`, tôi yêu cầu cài Gateway rồi gọi lại tool. [Lỗi ban đầu](../docs/evidence/day2/inspector-docker-failure.png) · [Kết quả sau khi cài](../docs/evidence/day2/inspector-docker.png)

**Lý do prompt ngắn mà hoạt động**:

- Câu hỏi về pod dẫn tới hai bằng chứng bổ sung nhau. Trạng thái container cho biết nó đang chờ, còn event của đúng pod chỉ ra thao tác tải image đã hết thời gian chờ.

**Thời gian thực tế**:

- 08:39 UTC kiểm tra số pod bằng `kubectl` với kubeconfig của MCP. 08:43 UTC đối chiếu trạng thái và event qua Kubernetes MCP. Lần gọi Docker `list_containers` trong Inspector mất 602 ms.

---

## Prompt 4 — Kiểm chứng quyền AWS MCP bằng S3 và EC2 ở hai region

**Tool**: Codex CLI (`gpt-6.2-astra`) — AWS MCP\
**Time**: 2026-12-03 08:03 UTC

**Prompt**:

```text
Với bài lab này, IAM user mcp-readonly cần quyền nào? Tôi đã tạo access key.
Hướng dẫn tôi cấu hình profile trên WSL để AWS MCP dùng được, giữ key ngoài repo.

Dùng AWS MCP với profile đó, thử tạo bucket mcp-test-bucket ở us-east-1 rồi
liệt kê các EC2 instance đang running. Cho biết lớp nào chặn yêu cầu nếu bị từ chối.
Sau khi cấu hình lại profile, thử lại. Giữ nguyên profile và bộ lọc EC2,
chỉ đổi region sang ap-southeast-1 để đối chiếu quyền đọc.
```

**Kết quả**:

1. Lần đầu AWS MCP báo `ProfileNotFound`. Sau khi cấu hình profile, STS xác nhận user `mcp-readonly` và IAM xác nhận user có policy `ReadOnlyAccess`.
2. Ở cả hai region, `READ_OPERATIONS_ONLY=true` chặn `CreateBucket` tại MCP trước khi gửi tới S3. Không có bucket nào được tạo. Phép mô phỏng IAM riêng trả `explicitDeny` ở `us-east-1` và `implicitDeny` ở `ap-southeast-1`. Kết quả mô phỏng tại Singapore ghi nhận thiếu context key `s3express:SessionMode`. [Ảnh mô phỏng IAM](../docs/evidence/day2/inspector-aws-s3-simulation.png)
3. EC2 `DescribeInstances` ở `us-east-1` trả HTTP 403 do Service Control Policy (SCP) của tổ chức. Ở `ap-southeast-1`, cùng truy vấn trả HTTP 200, đọc hết các trang và có **0 instance đang running**. [Ảnh truy vấn EC2](../docs/evidence/day2/inspector-aws.png)

**Điều chỉnh sau review**:

- ✅ Sau lỗi thiếu profile, tôi cấu hình access key trong profile riêng rồi kiểm tra danh tính bằng STS trước khi diễn giải kết quả về quyền.
- ✅ Sau lỗi 403 ở `us-east-1`, tôi yêu cầu thử Singapore với cùng danh tính và cùng bộ lọc. Chỉ kết quả HTTP 200 ở Singapore cho phép kết luận danh sách EC2 đang chạy là rỗng.

**Bài học**:

- Hai phép thử trả lời hai câu hỏi khác nhau. Thử tạo bucket cho thấy lớp bảo vệ của MCP chặn thao tác ghi. Truy vấn EC2 theo region cho thấy SCP có thể giới hạn quyền đọc dù user đã được gắn `ReadOnlyAccess`. Ghi lại nơi phát sinh từng phản hồi giúp giải thích đúng kết quả. [Nhật ký AWS MCP](../debug-session-day2.md)
