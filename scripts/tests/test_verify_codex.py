"""Regression checks for Codex artifact validation; no network or account access."""

import contextlib
import copy
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "verify-codex.py"
spec = importlib.util.spec_from_file_location("verify_codex", MODULE_PATH)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class CodexVerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.config = {"mcp_servers": {
            "filesystem": {
                "command": "npx",
                "args": ["-y", "@modelcontextprotocol/server-filesystem@1.2.3", str(self.root)],
            },
            "docker": {"command": "/opt/mcp/docker", "args": []},
            "kubernetes": {"command": "/opt/mcp/kubernetes", "args": ["--read-only"]},
            "prometheus": {"url": "http://localhost:9091/mcp"},
        }}

    def errors(self):
        return verify.config_errors(self.config, self.root)

    def entries(self):
        return [{"name": name, "enabled": True, "transport": copy.deepcopy(server)}
                for name, server in self.config["mcp_servers"].items()]

    def effective(self, entries=None, code=0, stdout=None):
        output = json.dumps(self.entries() if entries is None else entries) if stdout is None else stdout
        result = subprocess.CompletedProcess([], code, stdout=output, stderr="secret-value")
        with patch.object(verify.shutil, "which", return_value="/bin/codex"), patch.object(
            verify.subprocess, "run", return_value=result
        ):
            return verify.effective_errors(self.config)

    def test_valid_stdio_and_http(self):
        self.assertEqual(self.errors(), [])
        self.assertEqual(self.effective(), [])

    def test_template_does_not_pass(self):
        with (MODULE_PATH.parents[1] / "codex-config.toml.template").open("rb") as stream:
            template = verify.tomllib.load(stream)
        self.assertTrue(verify.config_errors(template, self.root))

    def test_disabled_server_does_not_count(self):
        self.config["mcp_servers"]["docker"]["enabled"] = False
        self.assertTrue(any("docker" in error for error in self.errors()))

    def test_wrong_or_missing_server_names(self):
        self.config["mcp_servers"]["other"] = self.config["mcp_servers"].pop("docker")
        self.assertTrue(any("docker" in error for error in self.errors()))

    def test_bad_types_and_transports(self):
        for server in ("bad", {"enabled": "false"}, {"args": "bad"},
                       {"command": "npx", "url": "https://example.com"},
                       {"url": "not-a-url"}, {"command": ["npx"]}):
            with self.subTest(server=server):
                self.config["mcp_servers"]["docker"] = server
                self.assertTrue(self.errors())

    def test_dynamic_or_missing_package_versions_fail(self):
        for suffix in ("", "@latest", "@main", "@^1.2.3", "@1", "@<PINNED_VERSION>"):
            with self.subTest(suffix=suffix):
                self.config["mcp_servers"]["filesystem"]["args"][1] = "@modelcontextprotocol/server-filesystem" + suffix
                self.assertTrue(self.errors())

    def test_uvx_requires_exact_version(self):
        server = {"command": "uvx", "args": ["mcp-docker"]}
        self.config["mcp_servers"]["docker"] = server
        self.assertTrue(self.errors())
        server["args"] = ["mcp-docker==1.2.3"]
        self.assertEqual(self.errors(), [])

    def test_filesystem_all_paths_must_be_repo(self):
        for path in ("/", str(Path.home()), "$HOME", "~", ".", "/tmp"):
            with self.subTest(path=path):
                self.config["mcp_servers"]["filesystem"]["args"][2:] = [str(self.root), path]
                self.assertTrue(self.errors())

    def test_filesystem_needs_allowlist(self):
        self.config["mcp_servers"]["filesystem"]["args"].pop()
        self.assertTrue(self.errors())

    def test_filesystem_cannot_be_remote(self):
        self.config["mcp_servers"]["filesystem"] = {"url": "https://example.com/mcp"}
        self.assertTrue(self.errors())

    def test_missing_cli_fails(self):
        with patch.object(verify.shutil, "which", return_value=None):
            self.assertTrue(verify.effective_errors(self.config))

    def test_cli_error_and_bad_json_do_not_leak_secrets(self):
        for kwargs in ({"code": 1, "stdout": "secret-value"}, {"stdout": "secret-value"},
                       {"stdout": "{}"}, {"stdout": "[null]"}):
            with self.subTest(kwargs=kwargs):
                errors = self.effective(**kwargs)
                self.assertTrue(errors)
                self.assertNotIn("secret-value", " ".join(errors))

    def test_missing_disabled_or_overridden_effective_server(self):
        self.assertTrue(self.effective(entries=[]))
        entries = self.entries()
        entries[0]["enabled"] = False
        self.assertTrue(self.effective(entries=entries))
        entries = self.entries()
        entries[0]["transport"]["args"].append("/")
        self.assertTrue(self.effective(entries=entries))

    def test_cli_timeout_fails(self):
        with patch.object(verify.shutil, "which", return_value="/bin/codex"), patch.object(
            verify.subprocess, "run", side_effect=subprocess.TimeoutExpired("codex", 30)
        ):
            self.assertTrue(verify.effective_errors(self.config))

    def test_agents_requires_named_six_sections_not_count_only(self):
        path = self.root / "AGENTS.md"
        path.write_text("\n".join("## " + key for key in verify.SECTIONS))
        self.assertEqual(verify.agents_errors(path), [])
        path.write_text("\n".join("## Section " + str(i) for i in range(6)))
        self.assertEqual(len(verify.agents_errors(path)), 6)

    def test_agents_limit_and_unfinished_placeholder(self):
        path = self.root / "AGENTS.md"
        path.write_text("\n".join("## " + key for key in verify.SECTIONS) + "\n" * 201)
        self.assertTrue(verify.agents_errors(path))
        path.write_text("\n".join("## " + key for key in verify.SECTIONS) + "\n<!-- Học viên điền -->")
        self.assertTrue(verify.agents_errors(path))

    def test_invalid_toml_returns_failure_without_values(self):
        path = self.root / "config.toml"
        path.write_text('token = "secret-value" invalid')
        output = io.StringIO()
        with patch("sys.argv", ["verify-codex.py", "mcp", str(path)]), contextlib.redirect_stdout(output):
            self.assertEqual(verify.main(), 1)
        self.assertNotIn("secret-value", output.getvalue())

    def test_missing_file_returns_failure(self):
        with patch("sys.argv", ["verify-codex.py", "agents", str(self.root / "missing.md")]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(verify.main(), 1)


class CodexShellIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("verify-day-1.sh", "verify-day-2.sh", "verify-setup.sh", "verify-codex.py"):
            shutil.copy2(MODULE_PATH.parent / name, scripts / name)
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"])

    def tool(self, name, source):
        path = self.bin / name
        path.write_text("#!/usr/bin/env bash\n" + source)
        path.chmod(0o755)

    def run_script(self, name):
        return subprocess.run(["bash", "scripts/" + name], cwd=self.root, env=self.env,
                              capture_output=True, text=True, timeout=10)

    def day2_fixture(self):
        config_dir = self.root / ".codex"
        config_dir.mkdir()
        config = ""
        entries = []
        for name in sorted(verify.REQUIRED_SERVERS):
            args = [str(self.root)] if name == "filesystem" else []
            config += f"[mcp_servers.{name}]\ncommand = \"/opt/mcp/{name}\"\nargs = {json.dumps(args)}\n"
            entries.append({"name": name, "enabled": True,
                            "transport": {"command": f"/opt/mcp/{name}", "args": args}})
        (config_dir / "config.toml").write_text(config)
        (self.root / "codex-config.toml.example").write_text(config)
        (self.root / "debug-session-day2.md").write_text("Fixture debug evidence; manual review required.")
        (self.root / "servers.json").write_text(json.dumps(entries))
        self.tool("codex", 'cat servers.json\n')

    def test_day2_valid_config_requires_manual_connectivity_review(self):
        self.day2_fixture()
        result = self.run_script("verify-day-2.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("[MANUAL]", result.stdout)
        self.assertIn("6 PASS / 0 FAIL", result.stdout)

    def test_day2_preserves_log_existence_and_no_extra_submission_requirement(self):
        self.day2_fixture()
        (self.root / "debug-session-day2.md").write_text("")
        (self.root / "codex-config.toml.example").unlink()
        result = self.run_script("verify-day-2.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        # The original docs/ fallback is still accepted.
        (self.root / "docs").mkdir()
        (self.root / "debug-session-day2.md").rename(self.root / "docs/debug-session-day2.md")
        self.assertEqual(self.run_script("verify-day-2.sh").returncode, 0)

    def test_day2_missing_log_still_fails(self):
        self.day2_fixture()
        (self.root / "debug-session-day2.md").unlink()
        result = self.run_script("verify-day-2.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("debug-session-day2.md không tồn tại", result.stdout)

    def test_day2_checks_are_independent_and_preserve_pass_fail_counts(self):
        self.day2_fixture()
        path = self.root / ".codex/config.toml"
        path.write_text('[mcp_servers.filesystem]\ncommand = "npx"\n'
                        'args = ["server@latest", "/"]\n')
        result = self.run_script("verify-day-2.sh")
        self.assertNotEqual(result.returncode, 0)
        for message in ("chỉ có 1 server", "@latest hoặc @main", "allow-list quá rộng",
                        "3 PASS / 3 FAIL"):
            self.assertIn(message, result.stdout)

    def test_day2_no_fixed_names_or_new_package_version_format(self):
        self.day2_fixture()
        path = self.root / ".codex/config.toml"
        # The original script counts declared servers and rejects only latest/main.
        path.write_text("\n".join(
            f'[mcp_servers.server{i}]\ncommand = "npx"\nargs = ["package@1"]'
            for i in range(4)
        ))
        self.assertEqual(self.run_script("verify-day-2.sh").returncode, 0)

    def test_day2_malformed_toml_does_not_stop_other_checks(self):
        self.day2_fixture()
        (self.root / ".codex/config.toml").write_text('secret = "sensitive-value" invalid')
        result = self.run_script("verify-day-2.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("không valid TOML", result.stdout)
        self.assertIn("debug-session-day2.md tồn tại", result.stdout)
        self.assertNotIn("sensitive-value", result.stdout + result.stderr)

    def test_day2_cli_failure_cannot_pass_from_valid_stdout(self):
        self.day2_fixture()
        self.tool("codex", 'cat servers.json\nexit 1\n')
        result = self.run_script("verify-day-2.sh")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("codex mcp list lỗi", result.stdout)

    def test_day2_missing_cli_still_skips_optional_check(self):
        self.day2_fixture()
        (self.bin / "codex").unlink()
        for name in ("bash", "python3", "grep"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.env["PATH"] = str(self.bin)
        result = self.run_script("verify-day-2.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("5 PASS / 0 FAIL", result.stdout)

    def test_setup_keeps_installation_check_without_new_login_requirement(self):
        for name in ("git", "docker", "npm", "pip3", "kubectl", "helm", "terraform", "aws", "cursor", "ngrok"):
            self.tool(name, 'echo fixture-version\n')
        self.tool("node", 'if [ "$1" = "-p" ]; then echo 20; else echo v20; fi\n')
        self.tool("codex", 'if [ "$1" = "login" ]; then exit 1; fi\necho fixture-codex\n')
        result = self.run_script("verify-setup.sh")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Codex CLI", result.stdout)
        self.assertNotIn("đăng nhập", result.stdout)


if __name__ == "__main__":
    unittest.main()
