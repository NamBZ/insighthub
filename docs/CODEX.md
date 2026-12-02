# Sử dụng Codex với InsightHub

Codex CLI là coding agent của khóa học. Đăng nhập Codex độc lập với các key
Gemini/Anthropic/Voyage/OpenAI dùng cho ứng dụng RAG trong `.env`.

## Cài đặt và đăng nhập

Dùng terminal Linux/macOS hoặc WSL2 trên Windows, Node.js 20+ theo môi trường lab:

```bash
npm install -g @openai/codex
codex --version
codex login
codex login status
```

`codex login` cho phép đăng nhập bằng tài khoản ChatGPT có quyền dùng Codex.
Máy không mở được browser có thể dùng `codex login --device-auth` nếu tài khoản
cho phép. Với API billing, đặt `OPENAI_API_KEY` qua secret manager hoặc nhập ẩn
trong shell rồi truyền qua stdin:

```bash
read -r -s -p 'OpenAI API key: ' OPENAI_API_KEY
printf '\n'
export OPENAI_API_KEY
printenv OPENAI_API_KEY | codex login --with-api-key
unset OPENAI_API_KEY
codex login status
```

Ví dụ nhập key trên dùng Bash. Không dán key vào prompt, file Git hoặc đối số lệnh.
Không cần API key nếu đã đăng nhập ChatGPT. Chi phí/giới hạn phụ thuộc cách đăng nhập;
kiểm tra trang usage/billing của tài khoản, không coi ngân sách cảnh báo là hard cap.

## Hướng dẫn repo và phiên làm việc

Chạy `codex` từ thư mục gốc InsightHub. Repo đã có `AGENTS.md` gồm sáu mục:
Architecture, Conventions, Commands, Constraints, Domain, References.
Đọc và cập nhật nội dung theo trạng thái code; không ghi đè bằng template mới.
Với repo chưa có file này, `/init` tạo bản nháp để review.

Codex đọc hướng dẫn theo phạm vi thư mục; `AGENTS.md` trong thư mục con có thể bổ sung
hoặc ghi đè hướng dẫn chung. Giới hạn 200 dòng là quy ước của bài lab, không phải
ngưỡng cố định mà Codex ngừng đọc.

```bash
codex                         # phiên tương tác
codex exec 'Giải thích luồng ingestion hiện tại, không sửa file.'
codex exec --json 'Tóm tắt kiến trúc, không sửa file.'  # JSONL events
```

Trong phiên tương tác:

- `/status`: kiểm tra model, context và cấu hình phiên; không phải hóa đơn USD.
- `/model`: chọn model và reasoning effort khả dụng cho tài khoản.
- `/permissions`: xem/đổi quyền trong phạm vi policy của máy hoặc tổ chức.
- `/plan`: lập kế hoạch trước khi thực hiện thay đổi lớn.
- `/diff`, `/review`: kiểm tra thay đổi trước khi commit.
- `/new`: bắt đầu task mới với context mới; `/compact`: thu gọn context hiện tại.
- `/mcp`: xem tool MCP đã nạp; gọi thử tool read-only để kiểm tra kết nối thật.

Dừng lượt đang chạy bằng Ctrl+C khi agent lặp sai, rồi thu hẹp prompt.
Lưu prompt log với model thực tế từ `/status`, kết quả verify và nguồn số liệu usage.
Không dùng các cờ/lệnh riêng của agent khác như `--max-turns`, `--output-format` hay `/cost`.

## Permissions và cấu hình dự án

Cấu hình cá nhân ở `~/.codex/config.toml`; cấu hình repo ở `.codex/config.toml`.
Codex chỉ nạp lớp cấu hình repo khi bạn đã review và trust dự án. Policy quản trị
có thể giới hạn những gì cấu hình repo được phép thay đổi.

Repo cung cấp `codex-config.toml.template` để copy hoặc merge thủ công:

```bash
mkdir -p .codex
# Chỉ copy nếu chưa có config. Nếu đã có, mở hai file và merge các mục cần dùng.
if [ ! -e .codex/config.toml ]; then
  cp codex-config.toml.template .codex/config.toml
fi
```

Template dùng `workspace-write`, `on-request` và tắt network của sandbox.
Đây là cấu hình tương thích CLI cho lab; nếu môi trường đã quản lý permission profiles,
giữ policy đó và chỉ merge phần MCP. Không trộn permission profiles với `sandbox_mode`.
Sandbox và approvals không thay thế RBAC/IAM của server MCP.

Cấu hình `.codex/config.toml` cục bộ được ignore vì chứa đường dẫn máy và có thể có
thông tin nhạy cảm. Nộp bản đã loại secrets dưới tên `codex-config.toml.example`
cho bài Day 2; không copy nguyên cấu hình cá nhân hay auth store vào Git.

## MCP Day 2

Codex dùng bảng TOML `[mcp_servers.<name>]`. Không dùng JSON `mcpServers`.
Cần ít nhất bốn server bật: `filesystem`, `docker`, `kubernetes`, `prometheus`.
Template cố ý chưa bật server: học viên chọn implementation theo lab, pin version,
điền lệnh/args theo tài liệu của server rồi kiểm tra với MCP Inspector.

Ví dụ filesystem (thay placeholder bằng version đã xác minh và đường dẫn tuyệt đối):

```toml
[mcp_servers.filesystem]
command = "npx"
args = ["-y", "@modelcontextprotocol/server-filesystem@<PINNED_VERSION>", "/absolute/path/insighthub"]

[mcp_servers.kubernetes]
command = "/absolute/path/to/pinned/kubernetes-mcp-server"
args = ["--read-only"]
env_vars = ["KUBECONFIG"]
```

`<PINNED_VERSION>` và executable trên là chỗ cần điền, không phải lệnh chạy sẵn.
TOML không tự mở rộng `$HOME`, `~` hay `$(pwd)` trong args. Dùng đường dẫn tuyệt đối.
Export biến mà server cần trước khi khởi động Codex:

```bash
export KUBECONFIG="$HOME/.kube/mcp-viewer.kubeconfig"
codex
```

`env_vars` chuyển biến môi trường sang stdio server mà không lưu giá trị secret.
Server HTTP dùng `url` và, khi cần bearer token, `bearer_token_env_var`.
Server dùng OAuth có thể cần `codex mcp login <name>`.

Lệnh `codex mcp add` tiện cho cấu hình cá nhân trong `~/.codex/config.toml`:

```bash
# Thay VERSION đã pin trước khi chạy; đây là cấu hình user, không tạo artifact repo.
codex mcp add filesystem -- npx -y @modelcontextprotocol/server-filesystem@VERSION "$PWD"
# Biến không chứa secret có thể truyền bằng --env:
codex mcp add kubernetes --env KUBECONFIG="$HOME/.kube/mcp-viewer.kubeconfig" -- /absolute/path/to/pinned/kubernetes-mcp-server --read-only
codex mcp list
codex mcp list --json
```

Để nộp bài và chia sẻ cấu hình, dùng bảng TOML trong repo và bản `.example` đã làm sạch.
Tránh khai báo trùng tên server ở nhiều lớp cấu hình.

`codex mcp list` chỉ liệt kê cấu hình hiệu lực, **không kiểm tra kết nối**.
Sau khi cấu hình, mở lại Codex trong repo đã trust, dùng `/mcp`, rồi yêu cầu gọi một
tool read-only của từng server (list files, container status, list pods, PromQL).
Ghi kết quả thành công hoặc lỗi vào `debug-session-day2.md`, kèm một case debug.
Không cần tạo tài nguyên thật để kiểm tra quyền: dùng `kubectl auth can-i` hoặc
IAM policy simulation cho các hành động ghi.

```bash
python3 scripts/verify-codex.py agents
bash scripts/verify-day-2.sh
```

Các script `verify-setup.sh`, `verify-day-1.sh`, `verify-day-2.sh` giữ các tiêu chí
kiểm tra của bản gốc khi chuyển sang Codex:

- Setup kiểm tra CLI đã cài; tự chạy `codex login status` để kiểm tra đăng nhập.
- Day 1 kiểm tra file `AGENTS.md`, ≤200 dòng và ≥5 heading cấp 2 (loose match cũ).
  Nội dung bài lab vẫn yêu cầu đủ sáu mục; người review kiểm tra chất lượng nội dung.
- Day 2 báo riêng cú pháp TOML, ≥4 server khai báo, args không có `@latest`/`@main`,
  CLI nếu đã cài, file debug log và filesystem allow-list không quá rộng.
  Không bắt buộc tên server cố định hay file `.example` để script trả PASS.

`python3 scripts/verify-codex.py agents` và `python3 scripts/verify-codex.py mcp --effective`
là kiểm tra bổ sung nghiêm ngặt hơn, chạy riêng khi cần. Chúng không thay thế các
kiểm tra cũ trong script từng ngày. Bản `.example` đã làm sạch vẫn là hướng dẫn nộp bài.

Khác biệt cần lưu ý: `codex mcp list` không thử kết nối như CLI cũ. Script không
báo Connected từ danh sách cấu hình; kết nối phải được xác nhận qua `/mcp` và tool call
read-only trong debug log. PASS tự động chưa xác nhận bước này.

## Gateway và chi phí

InsightHub/ChatOps vẫn có các provider riêng. Nếu bài Day 6 route Codex qua gateway,
cần chế độ API key, model được gateway hỗ trợ và endpoint tương thích Responses API.
Cấu hình custom `model_provider` với `base_url`, `env_key`, `wire_api = "responses"`
theo tài liệu chính thức; kiểm tra request thật qua gateway trước khi tuyên bố budget
đã được áp dụng. Đổi biến `ANTHROPIC_BASE_URL` của ứng dụng không cấu hình Codex.
Đăng nhập ChatGPT không tự dùng budget hoặc virtual key của gateway ứng dụng.

## Tài liệu chính thức

Đã đối chiếu với CLI 0.172.0 và tài liệu ngày 2026-12-02. Model, giá và quyền truy cập
có thể khác theo tài khoản; dùng `/model`, `/status` và trang billing thực tế.

- [Codex quickstart](https://developers.openai.com/codex/quickstart)
- [Authentication](https://developers.openai.com/codex/auth)
- [AGENTS.md](https://developers.openai.com/codex/guides/agents-md)
- [Config basics](https://developers.openai.com/codex/config-basic)
- [MCP](https://developers.openai.com/codex/mcp)
- [CLI reference](https://developers.openai.com/codex/cli/reference)
- [CLI slash commands](https://developers.openai.com/codex/cli/slash-commands)
