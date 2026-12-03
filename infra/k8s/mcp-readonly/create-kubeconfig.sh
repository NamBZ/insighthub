#!/usr/bin/env bash
# Chạy bằng danh tính vận hành có quyền tạo token cho insighthub/mcp-readonly.
set -euo pipefail
umask 077

usage() {
    printf 'Cách dùng: bash %s <context-lab> [kubeconfig-nguồn]\n' "${0##*/}"
    echo 'Dùng một file nguồn chứa context lab. Đích là ~/.kube/mcp-viewer.kubeconfig.'
}

if [[ ${1:-} == --help || ${1:-} == -h ]]; then
    usage
    exit 0
fi
if (( $# < 1 || $# > 2 )) || [[ -z $1 ]]; then
    usage >&2
    exit 2
fi

context=$1
source_config=${2:-${KUBECONFIG:-$HOME/.kube/config}}
output_dir=$HOME/.kube
output=$output_dir/mcp-viewer.kubeconfig
if [[ ! -f $source_config || ! -r $source_config ]]; then
    echo "Hãy chỉ định một file kubeconfig nguồn đọc được chứa context lab." >&2
    exit 1
fi
if [[ $source_config -ef $output || -L $output || -d $output ]]; then
    echo "Đích phải là file kubeconfig riêng, khác kubeconfig nguồn." >&2
    exit 1
fi
mkdir -p -- "$output_dir"
repo_dir=$(cd -P -- "$(dirname -- "${BASH_SOURCE[0]}")/../../.." && pwd -P)
case "$(cd -P -- "$output_dir" && pwd -P)/" in
    "$repo_dir/"*) echo "Hãy lưu kubeconfig bên ngoài repo." >&2; exit 1 ;;
esac

stage_dir=$(mktemp -d "$output_dir/.mcp-readonly.XXXXXXXX")
trap 'rm -rf -- "$stage_dir"' EXIT
trap 'exit 1' HUP INT TERM
# Chỉ lấy cấu hình cluster. --flatten trên kubeconfig nguồn còn đọc cả client-key.
source_kubectl=(kubectl --kubeconfig "$source_config" --context "$context")
"${source_kubectl[@]}" config view --minify --raw -o 'jsonpath={.clusters[0].cluster}' \
    > "$stage_dir/cluster.json"

python3 - "$stage_dir/cluster.json" "$source_config" "${source_kubectl[@]}" \
    > "$stage_dir/kubeconfig" <<'PY'
import base64
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

cluster_file, source_config, *kubectl = sys.argv[1:]
source = json.loads(Path(cluster_file).read_text())
endpoint = urlsplit(source["server"])
if endpoint.scheme != "https" or not endpoint.hostname or source.get("insecure-skip-tls-verify"):
    sys.exit("API server phải dùng HTTPS và xác minh chứng chỉ.")
if endpoint.username is not None or endpoint.query or endpoint.fragment:
    sys.exit("URL API server phải chỉ chứa địa chỉ và đường dẫn.")
cluster = {"server": source["server"]}
if source.get("tls-server-name"):
    cluster["tls-server-name"] = source["tls-server-name"]
if source.get("proxy-url"):
    proxy = urlsplit(source["proxy-url"])
    if proxy.username is not None or proxy.query or proxy.fragment:
        sys.exit("URL proxy chứa thông tin xác thực hoặc tham số riêng.")
    cluster["proxy-url"] = source["proxy-url"]
if source.get("certificate-authority-data"):
    cluster["certificate-authority-data"] = source["certificate-authority-data"]
elif source.get("certificate-authority"):
    cert = Path(source_config).parent / source["certificate-authority"]
    cluster["certificate-authority-data"] = base64.b64encode(cert.read_bytes()).decode("ascii")

namespace = "insighthub"
account = "mcp-readonly"
result = subprocess.run(
    [*kubectl, "-n", namespace, "create", "token", account, "--duration=1h"],
    stdout=subprocess.PIPE, text=True,
)
if result.returncode:
    sys.exit("Không cấp được token cho insighthub/mcp-readonly.")
token = result.stdout.strip()
if not token or any(ch.isspace() for ch in token):
    sys.exit("API server không trả về token hợp lệ.")
config = {
    "apiVersion": "v1",
    "kind": "Config",
    "clusters": [{"name": "lab", "cluster": cluster}],
    "users": [{"name": account, "user": {"token": token}}],
    "contexts": [{"name": account, "context": {
        "cluster": "lab", "user": account, "namespace": namespace,
    }}],
    "current-context": account,
}
json.dump(config, sys.stdout, indent=2)
print()
PY

chmod 600 -- "$stage_dir/kubeconfig"
mv -f -- "$stage_dir/kubeconfig" "$output"
printf 'Đã ghi kubeconfig cho insighthub/mcp-readonly vào %s\n' "$output"
