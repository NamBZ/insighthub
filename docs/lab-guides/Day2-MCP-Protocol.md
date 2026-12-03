# Lab Guide — Day 2: MCP Protocol — USB-C cho AI Agents

> **Module 7 — AI-Native DevOps** · Pillar A: Develop with AI
> Thời lượng: 2.5 giờ (150 phút) · Running project: **InsightHub**

---

## Mục tiêu buổi học

Kết thúc Day 2, học viên có thể:

1. Giải thích kiến trúc MCP: Host / Client / Server, JSON-RPC, transports.
2. Cấu hình ≥ 4 MCP server cho Codex CLI (filesystem, docker, kubernetes, prometheus).
3. Debug InsightHub bằng natural language qua MCP thay vì gõ kubectl/docker thủ công.
4. Áp dụng nguyên tắc least-privilege khi cấp quyền cho AI agent.

**Daily Artifact:** `docker-compose` đủ 5 service chạy được + `.codex/config.toml` cấu hình 4+ server + log 1 phiên debug InsightHub qua MCP.

---

## Chuẩn bị trước buổi

- [ ] Refactor Day 1 hoàn tất (5 service)
- [ ] Đọc spec MCP overview tại modelcontextprotocol.io
- [ ] Profile AWS `mcp-readonly` dùng IAM user hoặc role chỉ có quyền `ReadOnlyAccess` trong account lab
- [ ] kubeconfig context cho lab cluster đã setup
- [ ] Docker Desktop đang chạy

---

## Segment 1 — Recap & Hook (10 phút)

**Demo before/after của trainer:**

- *Before:* debug 1 pod InsightHub crash — `kubectl get pods` → `kubectl describe` → `kubectl logs` → đọc → suy luận. Mất ~25 phút.
- *After:* hỏi Codex CLI: *"Pod nào của InsightHub đang lỗi? Lấy log và tóm tắt nguyên nhân."* → ~45 giây.

**Hook:** "Sự khác biệt không phải Codex thông minh hơn bạn. Là Codex **kết nối được** vào cluster. MCP là cái cổng kết nối đó."

---

## Segment 2 — Concept: Kiến trúc MCP (40 phút)

### 2.1. MCP là gì

Model Context Protocol — chuẩn mở để AI agent kết nối tới tool và data source bên ngoài. Ví von: **USB-C cho AI** — một chuẩn cắm, mọi thiết bị.

Bối cảnh 2026: MCP đã được donate cho **Agentic AI Foundation** (dưới Linux Foundation). ~97M downloads/tháng. Anthropic, OpenAI, Google, AWS, Microsoft đều support.

### 2.2. Ba thành phần

| Thành phần | Vai trò | Ví dụ |
|---|---|---|
| **Host** | Ứng dụng AI chứa agent | Codex CLI, Cursor |
| **Client** | Kết nối 1-1 với 1 server, nằm trong host | (ẩn — host quản lý) |
| **Server** | Expose tool/resource cho agent | kubernetes-mcp-server, docker MCP |

### 2.3. Transports

| Transport | Đặc điểm | Dùng khi |
|---|---|---|
| **stdio** | Server chạy local, giao tiếp qua stdin/stdout | DevOps local — credentials không rời máy |
| **Streamable HTTP** | Server remote, qua HTTP | Server dùng chung cho team, scale |

**Cho khóa học: stdio** — vì credentials (kubeconfig, AWS key) ở lại máy học viên, không gửi đi đâu.

### 2.4. MCP primitives

- **Tools** — hành động agent gọi được (list pods, get logs...).
- **Resources** — dữ liệu agent đọc được (file, config...).
- **Prompts** — prompt template dựng sẵn.
- **Sampling / Elicitation** — server xin host gọi LLM / hỏi người dùng.

### 2.5. Roadmap 2026

Stateless HTTP, Tasks primitive, official registry — MCP đang chuẩn hóa nhanh.

---

## Segment 3 — Best Practice: Bảo mật MCP (30 phút)

### 3.1. Credentials stay local

Với stdio transport, MCP server chạy trên máy bạn, dùng credentials của bạn. Codex (LLM) chỉ nhận **kết quả tool call**, không nhận credentials.

### 3.2. Least-privilege — nguyên tắc quan trọng nhất

> **MCP server kế thừa quyền của bạn. Nếu kubeconfig của bạn là cluster-admin, thì Codex cũng là cluster-admin.**

Phòng vệ:
- Kubernetes: tạo ServiceAccount riêng + ClusterRole **read-only**, kubeconfig riêng cho MCP.
- AWS: IAM user `mcp-readonly` với `ReadOnlyAccess`.
- Dùng cờ `--read-only` của kubernetes-mcp-server.
- Blast radius bị giới hạn bởi RBAC, không phải bởi "thiện chí" của MCP server.

### 3.3. Context pinning

Rủi ro thật: bạn bảo "xóa pod kẹt ở staging", agent chạy nhầm context `production`. Luôn pin context cụ thể trong cấu hình MCP server.

### 3.4. Allow-list cho filesystem

Filesystem MCP chỉ cấp đúng thư mục cần thiết, không cấp toàn bộ `/`.

---

## Segment 4 — Live Demo + Lab: Cấu hình MCP cho InsightHub (50 phút)

### 1. Chuẩn bị máy chạy Codex

Chạy các lệnh trong Bash trên WSL (gõ `bash` nếu đang dùng zsh). Bản Filesystem MCP đã ghim cần Node.js 24 trở lên. Bài lab dùng Python 3.11 trở lên, `uv` (có `uvx`), `kubectl`, AWS CLI v2 và Codex CLI. `npx` và `uvx` tự tải đúng phiên bản server ghi trong TOML ở lần chạy đầu. [Cài Node.js](https://nodejs.org/en/download) · [Cài uv](https://docs.astral.sh/uv/getting-started/installation/) · [Cài kubectl](https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/) · [Cài AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) · [Cài và đăng nhập Codex](../CODEX.md)

```bash
cd /mnt/e/Lab/insighthub
node --version
python3 --version
uvx --version
kubectl version --client
aws --version
codex --version
docker mcp version
```

Nếu lệnh cuối báo `unknown command: docker mcp`, mở Docker Desktop trên Windows. Trong **Settings → Resources → WSL Integration**, bật distro đang chạy Codex. Bật **Enable Docker MCP Toolkit** trong **Settings → Beta features** nếu phiên bản Desktop hiển thị tùy chọn này. Chọn **Apply**, mở lại terminal WSL và thử lại lệnh trên. [Docker Desktop với WSL](https://docs.docker.com/desktop/features/wsl/) · [Cài MCP Toolkit](https://docs.docker.com/ai/mcp-catalog-and-toolkit/get-started/)

Trong **MCP Toolkit → Profiles**, mở hoặc tạo profile `default`, thêm server **Docker** (ID `docker`) từ catalog nếu cần xem container. Chạy `docker mcp profile show default` để kiểm tra. Codex tự chạy `docker mcp gateway run` qua stdio với profile này. Tool Docker trong catalog có thể thực hiện cả lệnh ghi trên engine. Bài lab dùng lệnh đọc như `docker ps`. [Profile mặc định của Gateway](https://docs.docker.com/ai/mcp-catalog-and-toolkit/profiles/#default-profile) · [Docker trong MCP Catalog](https://hub.docker.com/mcp/server/docker/overview)

**Máy lab dùng Docker Engine trực tiếp trong WSL.** Trên máy này, CLI plugin chính thức của Docker đã được cài tại `~/.docker/cli-plugins/docker-mcp`. Bản Linux amd64 là `v0.44.3` (pre-release). Profile Gateway `default` dùng proxy chỉ đọc cho project Compose `insighthub`. Trong TOML cục bộ, `enabled_tools = ["list_containers", "get_container_logs"]` giới hạn hai tool mà Codex được gọi. [Bản phát hành của Docker](https://github.com/docker/mcp-gateway/releases/tag/v0.44.3)

Để kiểm tra trên máy lab, chạy `docker mcp version`, rồi `docker mcp gateway run --dry-run`. Mở phiên Codex mới trong repo, gõ `/mcp` và thử “Dùng Docker MCP gọi `list_containers`, cho biết service InsightHub nào chưa healthy.” Để xem log, thử “Dùng Docker MCP đọc log của service `api` và tóm tắt lỗi nếu có.”

Proxy `insighthub-mcp-docker-observe-1` dùng chính sách khởi động `unless-stopped`. Proxy lọc danh sách theo project và tên của năm service trong lab, đồng thời giới hạn mỗi lần đọc ở 100 dòng log gần nhất. [Cấu hình proxy](../../scripts/mcp/docker-proxy.cfg)

### 2. Cài RBAC và cấp kubeconfig cho Kubernetes MCP

Dùng kubeconfig của **người vận hành** có quyền quản lý RBAC và tạo token cho ServiceAccount. Chọn đúng context từ danh sách. Nếu cần cluster local mới, có thể tạo trong **Docker Desktop → Kubernetes → Create cluster**, rồi kiểm tra lại danh sách context từ WSL. [Kubernetes trong Docker Desktop](https://docs.docker.com/desktop/use-desktop/kubernetes/)

```bash
operator_config="$HOME/.kube/config"
kubectl --kubeconfig "$operator_config" config get-contexts -o name
lab_context=docker-desktop   # Thay bằng tên context lab vừa liệt kê.
operator=(kubectl --kubeconfig "$operator_config" --context "$lab_context")
"${operator[@]}" get namespace insighthub
```

Nếu Kubernetes trả `NotFound`, chạy `"${operator[@]}" create namespace insighthub`. Sau đó cài ba manifest và cấp token trong cùng terminal Bash.

```bash
"${operator[@]}" apply -f infra/k8s/mcp-readonly/
bash infra/k8s/mcp-readonly/create-kubeconfig.sh "$lab_context" "$operator_config"
```

Script ghi `~/.kube/mcp-viewer.kubeconfig` với quyền `0600` và yêu cầu token có thời hạn một giờ. Cluster quyết định thời hạn thực tế. Khi nhận `Unauthorized` do token hết hạn, chạy lại lệnh Bash trên bằng cùng kubeconfig vận hành, rồi mở phiên Codex mới. [Script cấp kubeconfig](../../infra/k8s/mcp-readonly/create-kubeconfig.sh) · [Kubernetes TokenRequest](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/kubectl_create_token/)

### 3. Kiểm tra bằng danh tính của MCP

```bash
viewer="$HOME/.kube/mcp-viewer.kubeconfig"
kubectl --kubeconfig "$viewer" auth whoami
kubectl --kubeconfig "$viewer" auth can-i list hpa -A                       # yes
kubectl --kubeconfig "$viewer" auth can-i get pods --subresource=log -n insighthub  # yes
kubectl --kubeconfig "$viewer" auth can-i get secrets -n insighthub          # no
kubectl --kubeconfig "$viewer" auth can-i create pods --subresource=exec -n insighthub  # no
kubectl --kubeconfig "$viewer" auth can-i delete pods -n insighthub          # no
kubectl --kubeconfig "$viewer" get hpa -A
```

`auth whoami` phải hiện `system:serviceaccount:insighthub:mcp-readonly`. `auth can-i` chỉ hỏi API về quyền. Kết quả `no` là kết quả mong đợi cho ba phép thử cuối về Secrets, exec và xóa pod. `get hpa -A` có thể trả `No resources found` nếu cluster lab chưa có HPA.

### 4. Kết nối AWS và Prometheus

**AWS.** TOML dùng profile `mcp-readonly` trong thư mục AWS riêng. Với IAM Identity Center, chọn account lab và role đã được cấp permission set chỉ chứa `ReadOnlyAccess`. Chạy các lệnh dưới đây trong WSL. `aws configure sso` chỉ cần chạy khi thiết lập profile, còn `aws sso login` dùng lại khi phiên hết hạn. So sánh ARN trả về với account và role dự kiến. Quyền thực tế do IAM cấp cho danh tính đó. [Cấu hình SSO cho AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sso.html) · [Policy ReadOnlyAccess](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/ReadOnlyAccess.html)

```bash
(
  set -e
  export AWS_CONFIG_FILE="$HOME/.aws/mcp-readonly/config"
  export AWS_SHARED_CREDENTIALS_FILE="$HOME/.aws/mcp-readonly/credentials"
  install -d -m 700 "$HOME/.aws/mcp-readonly"
  aws configure sso --profile mcp-readonly
  aws sso login --profile mcp-readonly
  aws sts get-caller-identity --profile mcp-readonly --query Arn --output text
)
```

Nếu lab đã cấp IAM profile bằng phương thức khác, đặt đường dẫn tới hai file profile riêng trong `[mcp_servers.aws.env]` và kiểm tra ARN với cùng hai đường dẫn. Dùng IAM policy simulation khi cần lưu bằng chứng một hành động ghi bị từ chối.

**Prometheus.** Khi stack Day 4 sẵn sàng, MCP cần truy cập được `PROMETHEUS_URL`, mặc định là `http://127.0.0.1:9090`. Nếu Prometheus chạy trong cluster, thực hiện các lệnh sau ở terminal đang có biến `operator`, rồi giữ terminal đó mở. Thay tên namespace, Service và cổng bằng giá trị thật từ lệnh đầu. Quyền port-forward thuộc về người vận hành. [Port-forward của kubectl](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_port-forward/)

```bash
"${operator[@]}" get services -A
prom_namespace=monitoring
prom_service=prometheus-operated
prom_port=9090
"${operator[@]}" -n "$prom_namespace" port-forward --address 127.0.0.1 \
  "svc/$prom_service" "9090:$prom_port"
```

Nếu endpoint yêu cầu bearer token, cung cấp `PROMETHEUS_TOKEN` trong môi trường của terminal khởi chạy Codex. TOML đã khai báo `env_vars` cho biến này. Với endpoint local đã port-forward và cho phép truy cập trực tiếp, kiểm tra bằng `curl -fsS http://127.0.0.1:9090/-/ready`.

<details>
<summary>Kiểm tra Prometheus MCP với stack Compose khi chưa cài Prometheus Day 4</summary>

Khi API của Compose đang chạy, có thể mở một Prometheus tạm trên cổng loopback 9090 còn trống. Ví dụ này dùng mạng mặc định `insighthub_default` của repo:

```bash
prom_config=$(mktemp)
cat > "$prom_config" <<'YAML'
global:
  scrape_interval: 3s
scrape_configs:
  - job_name: insighthub-api
    static_configs:
      - targets: ['api:8000']
YAML
chmod 644 "$prom_config"
prom_container=$(docker run -d --rm --network insighthub_default \
  -p 127.0.0.1:9090:9090 \
  --mount "type=bind,src=$prom_config,dst=/etc/prometheus/prometheus.yml,readonly" \
  --tmpfs /prometheus:rw,nosuid,nodev,noexec,size=96m,uid=65534,gid=65534,mode=0700 \
  prom/prometheus:v3.16.0)
```

Sau lượt scrape đầu tiên, gọi `execute_query` qua MCP với `up{job="insighthub-api"}`. Giá trị `1` xác nhận kết nối tới API của lab. Khi kiểm tra xong, chạy hai lệnh sau trong cùng terminal:

```bash
docker stop "$prom_container"
rm -- "$prom_config"
```

</details>

### 5. Mở Codex và gọi tool

Trong terminal chạy Codex, vào thư mục gốc repo. Bản làm việc đã có `.codex/config.toml`. Với checkout mới, tạo file từ bản mẫu. Nếu đã có cấu hình cá nhân trong repo, ghép các bảng `mcp_servers` còn thiếu. Trên máy khác, thay các đường dẫn tuyệt đối của Filesystem, kubeconfig và AWS trong TOML bằng đường dẫn thật. Giữ allow-list Filesystem đúng một thư mục gốc của InsightHub. [Bản mẫu năm server](../../codex-config.toml.example)

```bash
cd /mnt/e/Lab/insighthub
mkdir -p .codex
if [ ! -e .codex/config.toml ]; then cp codex-config.toml.example .codex/config.toml; fi
codex
```

Khi Codex yêu cầu trust, kiểm tra rồi chấp nhận repo lab này. Trong Codex, gõ `/mcp` và thử từng prompt. Ở một terminal khác trong repo, `python3 scripts/verify-codex.py mcp --effective` đối chiếu năm khai báo với cấu hình mà Codex đã nạp. Tool call thành công xác nhận kết nối đến dịch vụ. [MCP trong Codex CLI](https://developers.openai.com/codex/mcp)

| Server | Prompt có thể dùng ngay trong Codex | Kết quả cần đối chiếu |
|---|---|---|
| Filesystem | “Dùng Filesystem MCP gọi `list_allowed_directories`.” | Chỉ có thư mục gốc InsightHub. |
| Docker | “Dùng Docker MCP liệt kê container InsightHub và trạng thái health của từng service.” | So với `docker compose ps` trong repo khi stack đang chạy. |
| Kubernetes | “Dùng Kubernetes MCP xem pod và HPA trong namespace `insighthub`. Nếu có pod lỗi, lấy 20 dòng log cuối.” | Trạng thái pod, log và số replica của HPA nếu có workload. |
| Prometheus | “Dùng Prometheus MCP truy vấn `up`, rồi lấy `insighthub_ingestion_queue_depth` trong 15 phút qua.” | Trạng thái scrape target và lịch sử độ sâu hàng đợi sau khi Day 4 cấu hình scrape API. |
| AWS | “Dùng AWS MCP gọi STS GetCallerIdentity và cho biết role nào đang dùng.” | Account và ARN trùng với lần kiểm tra bằng AWS CLI. |

Lưu một phiên debug thật vào `debug-session-day2.md` với prompt, tool đã gọi, kết quả đã lọc dữ liệu nhạy cảm và nguyên nhân tìm được. Chạy `bash scripts/verify-day-2.sh` để kiểm tra artifact của buổi học.


---

## Segment 5 — Workshop & Mini-quiz (20 phút)

**Mini-quiz 10 câu** (trainer chuẩn bị) — ví dụ:
1. stdio vs HTTP transport khác nhau ở đâu?
2. Vì sao credentials không rời máy với stdio?
3. MCP server kế thừa quyền từ đâu?
4. Context pinning giải quyết rủi ro gì?

Học viên hoàn thiện `.codex/config.toml`, commit bản đã làm sạch `codex-config.toml.example`.

---

## Daily Artifact — Checklist nộp

| # | Artifact | Cách verify |
|---|---|---|
| 1 | `docker-compose` 5 service | `docker compose up` OK |
| 2 | `codex-config.toml.example` đã làm sạch, 4+ server | `codex mcp list --json` + `/mcp` và tool call read-only thành công |
| 3 | Log phiên debug qua MCP | Học viên lưu transcript phiên Codex CLI debug InsightHub |
| 4 | Verify least-privilege | Screenshot hành động ghi bị IAM từ chối |

---

## Troubleshooting

| Triệu chứng | Nguyên nhân | Xử lý |
|---|---|---|
| MCP server không nạp tools ở lần đầu | `npx` hoặc `uvx` chưa tải được gói | Kiểm tra kết nối tới registry và dùng đúng phiên bản trong `.codex/config.toml` |
| Kubernetes MCP không thấy cluster | KUBECONFIG sai đường dẫn | Dùng đường dẫn tuyệt đối, không `~` |
| `kubectl get pods` OK nhưng MCP fail | MCP dùng kubeconfig khác | Kiểm tra biến `KUBECONFIG` trong cấu hình MCP |
| AWS MCP cho phép cả hành động ghi | Dùng nhầm profile admin | Đảm bảo `AWS_PROFILE=mcp-readonly` |
| Codex không gọi MCP tool | Tool search chưa load | Hỏi cụ thể hơn, hoặc kiểm tra `/mcp` và thử tool call read-only |

---

## Homework (chuẩn bị Day 3)

1. Hoàn thiện `.codex/config.toml` nếu chưa xong.
2. Cài Terraform v1.9+, tflint, checkov, GitHub CLI.
3. Đọc bài "Effective context engineering for AI agents" của Anthropic.
4. Đảm bảo lab cluster còn chạy được.

---

## Ghi chú cho Trainer

- Tên package MCP server thay đổi nhanh — kiểm tra lại tên/lệnh chính xác 1 ngày trước buổi học tại modelcontextprotocol.io và repo containers/kubernetes-mcp-server.
- containers/kubernetes-mcp-server là lựa chọn breadth tốt nhất (Go, npm/PyPI, có `--read-only`, secrets masking, `/k8s-diagnose`).
- Pin version trong `.codex/config.toml` để tránh break giữa khóa (Risk R6).
- Chuẩn bị sẵn 1 service InsightHub "lỗi có chủ đích" cho Bước 5.
- Nếu lab cluster chưa sẵn sàng: dùng kind/k3d local, kubernetes-mcp-server vẫn hoạt động.
