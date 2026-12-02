#!/usr/bin/env python3
"""Offline checks for Codex lab artifacts; MCP connectivity is reviewed in the log."""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path


SECTIONS = {
    "Architecture": {"architecture", "kiến trúc"},
    "Conventions": {"conventions", "quy ước code", "quy ước"},
    "Commands": {"commands", "lệnh thường dùng"},
    "Constraints": {"constraints", "ràng buộc", "lưu ý quan trọng cho ai agent"},
    "Domain": {"domain", "domain knowledge", "kiến thức miền"},
    "References": {"references", "tham khảo", "tài liệu tham khảo"},
}
REQUIRED_SERVERS = {"filesystem", "docker", "kubernetes", "prometheus"}
PLACEHOLDER = re.compile(r"<[^>]+>|/ABSOLUTE/|PINNED[_ -]|@VERSION\b|\bTODO\b", re.I)


def agents_errors(path):
    text = path.read_text(encoding="utf-8")
    errors = []
    if len(text.splitlines()) > 200:
        errors.append("AGENTS.md vượt 200 dòng (quy ước lab)")
    headings = {s.strip().casefold() for s in re.findall(r"^## (.+)$", text, re.M)}
    for section, aliases in SECTIONS.items():
        if not headings.intersection(aliases):
            errors.append(f"AGENTS.md thiếu mục {section}")
    if re.search(r"<!--.*?(?:học viên điền|TODO|TRỐNG).*?-->", text, re.I | re.S):
        errors.append("AGENTS.md còn placeholder chưa hoàn thiện")
    return errors


def config_errors(config, root):
    errors = []
    servers = config.get("mcp_servers", {})
    if not isinstance(servers, dict):
        return ["mcp_servers phải là bảng TOML"]
    active = {}
    for name, server in servers.items():
        if not isinstance(server, dict):
            errors.append(f"{name}: cấu hình phải là bảng TOML")
            continue
        enabled = server.get("enabled", True)
        if not isinstance(enabled, bool):
            errors.append(f"{name}: enabled phải là boolean")
        elif enabled:
            active[name] = server
    if len(active) < 4:
        errors.append("Cần ít nhất 4 MCP server bật")
    missing = REQUIRED_SERVERS - active.keys()
    if missing:
        errors.append("Thiếu server bật: " + ", ".join(sorted(missing)))
    for name, server in active.items():
        command, url = server.get("command"), server.get("url")
        if bool(command) == bool(url):
            errors.append(f"{name}: cần đúng một command (stdio) hoặc url (HTTP)")
        if command and (not isinstance(command, str) or not command.strip()):
            errors.append(f"{name}: command phải là chuỗi không rỗng")
        if url and (not isinstance(url, str) or not re.match(r"^https?://", url)):
            errors.append(f"{name}: url phải là HTTP(S)")
        args = server.get("args", [])
        if not isinstance(args, list) or not all(isinstance(arg, str) for arg in args):
            errors.append(f"{name}: args phải là mảng chuỗi")
            continue
        values = json.dumps(server, ensure_ascii=False)
        if PLACEHOLDER.search(values):
            errors.append(f"{name}: còn placeholder, cần điền cấu hình thật")
        if re.search(r"@(latest|main|master)\b|:latest\b", values):
            errors.append(f"{name}: version động latest/main/master không được chấp nhận")
        launcher = Path(command).name if isinstance(command, str) else ""
        if launcher in {"npx", "uvx"}:
            # Lab examples support npx [-y|--yes] package and uvx package.
            packages = [arg for arg in args if arg not in ("-y", "--yes")]
            package = packages[0] if packages else ""
            pattern = r"@\d+\.\d+\.\d+(?:[-+][\w.-]+)?$" if launcher == "npx" else r"==\d+\.\d+\.\d+(?:[\w.-]+)?$"
            if not re.search(pattern, package):
                errors.append(f"{name}: pin phiên bản chính xác cho package {launcher}")
        for field in ("env_vars",):
            value = server.get(field, [])
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                errors.append(f"{name}: {field} phải là mảng tên biến môi trường")
        if name == "filesystem":
            # This lab requires a local filesystem MCP, scoped exactly to this repo.
            if not command or url:
                errors.append("filesystem: cần stdio server local với allow-list repo")
            paths = [arg for arg in args if arg.startswith(("/", "~", "$", "."))]
            if not paths:
                errors.append("filesystem: thiếu đường dẫn allow-list tuyệt đối của repo")
            for arg in paths:
                if not Path(arg).is_absolute() or Path(arg).resolve() != root.resolve():
                    errors.append("filesystem: mọi allow-list path phải là đường dẫn tuyệt đối của repo")
                    break
    return errors


def effective_errors(config):
    """Check configuration discovery only; never print CLI output containing env secrets."""
    if not shutil.which("codex"):
        return ["Thiếu Codex CLI; xem docs/CODEX.md"]
    try:
        result = subprocess.run(
            ["codex", "mcp", "list", "--json"], capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.TimeoutExpired):
        return ["Không chạy được codex mcp list --json (hoặc quá 30 giây)"]
    if result.returncode:
        return ["codex mcp list --json thất bại; kiểm tra CLI/config/trust trong terminal"]
    try:
        entries = json.loads(result.stdout)
        if not isinstance(entries, list) or not all(
            isinstance(item, dict) and isinstance(item.get("name"), str) for item in entries
        ):
            raise ValueError("unexpected schema")
        effective = {item["name"]: item for item in entries}
    except (ValueError, TypeError):
        return ["codex mcp list --json trả schema không hợp lệ; kiểm tra phiên bản CLI"]
    errors = []
    for name, server in config["mcp_servers"].items():
        if not server.get("enabled", True):
            continue
        actual = effective.get(name, {})
        if not actual or not actual.get("enabled", True):
            errors.append(f"{name}: chưa có/bị tắt trong cấu hình Codex hiệu lực; kiểm tra trust")
            continue
        transport = actual.get("transport", {})
        if not isinstance(transport, dict):
            errors.append(f"{name}: transport trong CLI JSON không hợp lệ")
            continue
        fields = ("command", "args") if server.get("command") else ("url",)
        if any(transport.get(key, [] if key == "args" else None) != server.get(key, [] if key == "args" else None) for key in fields):
            errors.append(f"{name}: cấu hình hiệu lực khác artifact; kiểm tra config layers/trust")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifact", choices=("agents", "mcp"))
    parser.add_argument("path", nargs="?", help="Mặc định AGENTS.md hoặc .codex/config.toml")
    parser.add_argument("--effective", action="store_true", help="So cấu hình MCP với Codex CLI")
    args = parser.parse_args()
    path = Path(args.path or ("AGENTS.md" if args.artifact == "agents" else ".codex/config.toml"))
    try:
        if args.artifact == "agents":
            errors = agents_errors(path)
        else:
            with path.open("rb") as stream:
                config = tomllib.load(stream)
            errors = config_errors(config, Path.cwd())
            if args.effective and not errors:
                errors.extend(effective_errors(config))
    except (OSError, ValueError) as exc:
        # Do not echo TOML contents or secret values in parse errors.
        errors = [f"Không đọc/parse được {path} ({type(exc).__name__})"]
    for error in errors:
        print(f"[FAIL] {error}")
    if errors:
        return 1
    print(f"[PASS] {path}: cấu trúc hợp lệ")
    if args.artifact == "mcp":
        print("[INFO] Chưa kiểm tra kết nối MCP; review /mcp và tool calls trong debug log.")
        print("[INFO] Version binary/container cần đối chiếu với tài liệu cài đặt đã pin.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
