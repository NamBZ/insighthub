#!/usr/bin/env bash
# InsightHub — Verify Day 2 (MCP Protocol)
set -u

PASS=0; FAIL=0
green(){ printf "\033[32m%s\033[0m\n" "$1"; }
red(){ printf "\033[31m%s\033[0m\n" "$1"; }
ok(){ green "  [PASS] $1"; PASS=$((PASS+1)); }
ng(){ red "  [FAIL] $1"; FAIL=$((FAIL+1)); }

echo "=== InsightHub — Verify Day 2 (MCP) ==="

# Codex uses TOML instead of JSON. Keep the original checks and thresholds.
CONFIG=".codex/config.toml"
CONFIG_VALID=0
mcp_query() {
  python3 - "$CONFIG" "$1" <<'PY'
import sys
import tomllib

with open(sys.argv[1], "rb") as stream:
    config = tomllib.load(stream)
servers = config.get("mcp_servers", {})
field = sys.argv[2]
if field == "count":
    print(len(servers))
elif field == "args":
    for server in servers.values():
        for arg in server.get("args", []):
            print(arg)
elif field == "filesystem":
    for arg in servers.get("filesystem", {}).get("args", []):
        print(arg)
PY
}

# Valid configuration + ≥4 servers, as in the original script.
if [ -f "$CONFIG" ]; then
  if mcp_query valid >/dev/null 2>&1; then
    CONFIG_VALID=1
    ok "$CONFIG valid TOML"
    COUNT=$(mcp_query count)
    if [ "$COUNT" -ge 4 ]; then
      ok "$CONFIG có $COUNT MCP server (≥4)"
    else
      ng "$CONFIG chỉ có $COUNT server (cần ≥4)"
    fi
    # Keep the original @latest/@main check; do not require a new version format.
    if mcp_query args | grep -qE '@latest|@main'; then
      ng "Có server dùng @latest hoặc @main (KHÔNG pin version)"
    else
      ok "MCP server args không dùng @latest hoặc @main"
    fi
  else
    ng "$CONFIG không valid TOML (cần Python 3.11+)"
  fi
else
  ng "$CONFIG không tồn tại"
fi

# Keep the CLI check optional, as before. Codex lists config, not connectivity.
if command -v codex >/dev/null 2>&1; then
  if (set -o pipefail; codex mcp list --json 2>/dev/null | python3 -c '
import json, sys
try:
    servers = json.load(sys.stdin)
    valid = isinstance(servers, list) and any(
        isinstance(server, dict) and server.get("name") and server.get("enabled", True)
        for server in servers
    )
except (ValueError, TypeError):
    valid = False
sys.exit(0 if valid else 1)
'); then
    ok "codex mcp list có server được bật (chưa xác nhận kết nối)"
  else
    ng "codex mcp list lỗi hoặc không có server được bật"
  fi
fi

# Keep the original file-existence check, including the docs/ fallback.
if [ -f debug-session-day2.md ] || [ -f docs/debug-session-day2.md ]; then
  ok "debug-session-day2.md tồn tại"
else
  ng "debug-session-day2.md không tồn tại (1 case study)"
fi

# Keep the original broad allow-list rejection, separate from the other checks.
if [ "$CONFIG_VALID" -eq 1 ]; then
  if mcp_query filesystem | grep -qE '^/$|^\$HOME$|/home/[^/]+$'; then
    ng 'Filesystem MCP allow-list quá rộng (root, $HOME)'
  else
    ok "Filesystem MCP allow-list hợp lý"
  fi
fi

# Codex has no connection probe in `mcp list`; do not report it as Connected.
echo "[MANUAL] Kết nối MCP: mở /mcp và gọi tool read-only; lưu kết quả trong debug log."

echo
echo "=== Kết quả: $PASS PASS / $FAIL FAIL ==="
[ "$FAIL" -eq 0 ] && green "✅ Day 2 kiểm tra tự động OK; cần xác nhận kết nối MCP" || { red "❌ Có FAIL — xem Day2-Spec.md"; exit 1; }
