"""Unit, integration, and security tests for tdq_doc_server module."""
from __future__ import annotations

import http.client
import json
import os
import re
import socket
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_DIR = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS_DIR = WORKTREE_DIR / "scripts"
_added_plugin_scripts = str(PLUGIN_SCRIPTS_DIR) not in sys.path
if _added_plugin_scripts:
    sys.path.insert(0, str(PLUGIN_SCRIPTS_DIR))
try:
    import tdq_doc_server  # noqa: E402
finally:
    if _added_plugin_scripts and str(PLUGIN_SCRIPTS_DIR) in sys.path:
        sys.path.remove(str(PLUGIN_SCRIPTS_DIR))


@pytest.fixture(autouse=True)
def _isolate_tailscale_probe_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Isolate on-disk Tailscale probe cache per test so mock probes never collide."""
    monkeypatch.setenv("TDQ_TAILSCALE_CACHE_DIR", str(tmp_path / "_ts_cache"))


def _http_request(
    base_url: str,
    method: str,
    raw_path: str,
) -> tuple[int, dict[str, str], bytes]:
    """Perform a direct HTTP request without proxy interference."""
    host_port = base_url.split("://", 1)[1].rstrip("/")
    conn = http.client.HTTPConnection(host_port, timeout=5)
    try:
        conn.request(method, raw_path)
        resp = conn.getresponse()
        body = resp.read()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, headers, body
    finally:
        conn.close()


def _create_sample_repo(root: Path) -> Path:
    """Create a sample repo layout with allowed docs and sensitive non-doc files."""
    (root / "docs" / "tdq" / "spec").mkdir(parents=True)
    (root / "docs" / "architecture").mkdir(parents=True)
    (root / "scripts").mkdir()
    (root / "plugins").mkdir()
    (root / "hooks").mkdir()
    (root / "tests").mkdir()
    (root / ".git").mkdir()
    (root / ".tdq-runtime").mkdir()

    (root / "README.md").write_text("# Root Readme\n\nHello root.\n", encoding="utf-8")
    (root / "CHANGELOG.md").write_text("# Changelog\n\n- v1.0\n", encoding="utf-8")
    (root / ".env").write_text("SECRET_TOKEN=top_secret_env\n", encoding="utf-8")
    (root / ".git" / "config").write_text("[core]\n\trepositoryformatversion = 0\n", encoding="utf-8")
    (root / ".tdq-runtime" / "doc-server.json").write_text('{"pid": 1}\n', encoding="utf-8")
    (root / "scripts" / "tdq_state.py").write_text("print('secret script')\n", encoding="utf-8")
    (root / "plugins" / "plugin.py").write_text("print('plugin')\n", encoding="utf-8")
    (root / "hooks" / "hook.py").write_text("print('hook')\n", encoding="utf-8")
    (root / "tests" / "sample.py").write_text("assert True\n", encoding="utf-8")

    (root / "docs" / "architecture" / "index.html").write_text(
        "<!DOCTYPE html><html><body><h1>Master Portal</h1></body></html>",
        encoding="utf-8",
    )
    (root / "docs" / "tdq" / "spec" / "preview.html").write_text(
        "<!DOCTYPE html><html><meta charset='utf-8'><body><p>Preview OK</p></body></html>",
        encoding="utf-8",
    )
    (root / "docs" / "tdq" / "spec" / "style.css").write_text("body { color: #111; }", encoding="utf-8")
    (root / "docs" / "tdq" / "spec" / "app.js").write_text("window.ok = true;", encoding="utf-8")
    (root / "docs" / "tdq" / "spec" / "data.json").write_text('{"ok": true}', encoding="utf-8")
    (root / "docs" / "tdq" / "spec" / "icon.svg").write_text("<svg></svg>", encoding="utf-8")
    (root / "docs" / "tdq" / "spec" / "note.txt").write_text("plain text", encoding="utf-8")

    # Disallowed extensions placed inside docs/
    (root / "docs" / "evil.py").write_text("print('nope')\n", encoding="utf-8")
    (root / "docs" / "secret.env").write_text("API_KEY=12345\n", encoding="utf-8")
    (root / "docs" / "run.ps1").write_text("Write-Host 'nope'\n", encoding="utf-8")
    (root / "docs" / "cert.key").write_text("PRIVATE KEY\n", encoding="utf-8")
    (root / "docs" / "main.rs").write_text("fn main() {}\n", encoding="utf-8")
    (root / "docs" / "run.sh").write_text("echo nope\n", encoding="utf-8")
    return root


class TestHostValidationAndResolution:
    """Tests for validate_bind_host and 3-tier resolve_preview_host."""

    @pytest.mark.parametrize(
        "host",
        [
            "100.64.0.1",
            "100.70.184.78",
            "100.127.255.254",
            "10.0.0.1",
            "172.16.0.1",
            "172.31.255.254",
            "192.168.10.188",
            "127.0.0.1",
        ],
    )
    def test_validate_bind_host_allows_private_tailscale_and_loopback(self, host: str) -> None:
        assert tdq_doc_server.validate_bind_host(host) == host

    @pytest.mark.parametrize(
        "bad_host",
        [
            "0.0.0.0",
            "",
            "   ",
            "localhost",
            "example.com",
            "8.8.8.8",
            "1.1.1.1",
            "172.32.0.1",
            "100.63.255.255",
            "100.128.0.1",
            "169.254.1.10",
            "127.0.0.2",
            "::1",
            "::",
            "not-an-ip",
        ],
    )
    def test_validate_bind_host_rejects_unsafe_hosts(self, bad_host: str) -> None:
        with pytest.raises(ValueError):
            tdq_doc_server.validate_bind_host(bad_host)

    def test_env_override_valid_and_invalid(self) -> None:
        res = tdq_doc_server.resolve_preview_host(env={"TDQ_PREVIEW_HOST": "192.168.50.10"})
        assert res == {"host": "192.168.50.10", "source": "env"}

        res_ts = tdq_doc_server.resolve_preview_host(env={"TDQ_PREVIEW_HOST": "100.70.1.2"})
        assert res_ts == {"host": "100.70.1.2", "source": "env"}

        res_lo = tdq_doc_server.resolve_preview_host(env={"TDQ_PREVIEW_HOST": "127.0.0.1"})
        assert res_lo == {"host": "127.0.0.1", "source": "env"}

        for bad in ("0.0.0.0", "8.8.8.8", "example.com", "invalid"):
            with pytest.raises(ValueError):
                tdq_doc_server.resolve_preview_host(env={"TDQ_PREVIEW_HOST": bad})

    def test_priority_1_tailscale_status_json_running(self) -> None:
        payload = {
            "BackendState": "Running",
            "Self": {
                "TailscaleIPs": [
                    "fd7a:115c:a1e0::1",
                    "100.70.184.78",
                ],
            },
        }
        proc = mock.MagicMock(returncode=0, stdout=json.dumps(payload), stderr="")
        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value="tailscale"),
            mock.patch("subprocess.run", return_value=proc) as mock_run,
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "100.70.184.78", "source": "tailscale"}
        assert mock_run.call_args.kwargs.get("timeout") == 2

    def test_priority_1_tailscale_stopped_falls_back_to_lan(self) -> None:
        payload = {
            "BackendState": "Stopped",
            "Self": {"TailscaleIPs": ["100.70.184.78"]},
        }
        proc = mock.MagicMock(returncode=0, stdout=json.dumps(payload), stderr="")
        fake_sock = mock.MagicMock()
        fake_sock.getsockname.return_value = ("192.168.10.188", 54321)
        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value="tailscale"),
            mock.patch("subprocess.run", return_value=proc),
            mock.patch("socket.socket", return_value=fake_sock),
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "192.168.10.188", "source": "lan"}

    def test_priority_1_tailscale_ip_fallback_when_status_fails(self) -> None:
        def fake_run(cmd: list[str], **_kwargs: object) -> mock.MagicMock:
            if "status" in cmd:
                return mock.MagicMock(returncode=1, stdout="", stderr="err")
            return mock.MagicMock(returncode=0, stdout="100.88.12.34\n", stderr="")

        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value="tailscale"),
            mock.patch("subprocess.run", side_effect=fake_run),
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "100.88.12.34", "source": "tailscale"}

    def test_priority_1_tailscale_windows_fallback_path(self, tmp_path: Path) -> None:
        fake_exe = tmp_path / "tailscale.exe"
        fake_exe.write_text("stub", encoding="utf-8")
        with (
            mock.patch("shutil.which", return_value=None),
            mock.patch("platform.system", return_value="Windows"),
            mock.patch.object(tdq_doc_server, "_WINDOWS_TAILSCALE_EXE", fake_exe),
        ):
            assert tdq_doc_server._find_tailscale_exe() == str(fake_exe)

    def test_priority_1_interface_fallback_when_cli_absent(self) -> None:
        addrinfo = [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.5", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("100.90.1.2", 0)),
        ]
        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value=None),
            mock.patch("socket.getaddrinfo", return_value=addrinfo),
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "100.90.1.2", "source": "tailscale"}

    def test_priority_2_lan_and_rejects_link_local_or_cgnat(self) -> None:
        fake_sock = mock.MagicMock()
        fake_sock.getsockname.side_effect = [
            ("169.254.10.20", 12345),
            ("10.0.1.42", 12346),
        ]
        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value=None),
            mock.patch("socket.getaddrinfo", return_value=[]),
            mock.patch("socket.socket", return_value=fake_sock),
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "10.0.1.42", "source": "lan"}

    def test_priority_3_loopback_fallback_when_offline(self) -> None:
        fake_sock = mock.MagicMock()
        fake_sock.connect.side_effect = OSError("Network unreachable")
        with (
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value=None),
            mock.patch("socket.getaddrinfo", side_effect=OSError("no host")),
            mock.patch("socket.socket", return_value=fake_sock),
        ):
            res = tdq_doc_server.resolve_preview_host(env={})
        assert res == {"host": "127.0.0.1", "source": "loopback"}


class TestDocServerSecurityAndServing:
    """Security and functional tests using in-process ephemeral server."""

    def test_rejects_binding_to_wildcard_or_public_ip(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        for bad_host in ("0.0.0.0", "8.8.8.8", "example.com"):
            with pytest.raises(ValueError):
                tdq_doc_server.start_in_process_server(repo, host=bad_host, port=0)

    def test_security_blocks_traversal_outside_docs_and_bad_extensions(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        server, base_url, _ = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            blocked_paths = [
                "/../.env",
                "/%2e%2e/.git/config",
                "/docs/../../.env",
                "/%5c..%5c.env",
                "/docs/%00preview.html",
                "/.env",
                "/.git/config",
                "/.tdq-runtime/doc-server.json",
                "/scripts/tdq_state.py",
                "/plugins/plugin.py",
                "/hooks/hook.py",
                "/tests/sample.py",
                "/docs/evil.py",
                "/docs/secret.env",
                "/docs/run.ps1",
                "/docs/cert.key",
                "/docs/main.rs",
                "/docs/run.sh",
                "/",
            ]
            for req_path in blocked_paths:
                status, headers, body = _http_request(base_url, "GET", req_path)
                assert status in (400, 403, 404), f"Expected rejection for {req_path}, got {status}"
                assert b"top_secret_env" not in body
                assert b"secret script" not in body
                assert b"PRIVATE KEY" not in body
                assert headers.get("cache-control") == "no-store"
                assert headers.get("x-content-type-options") == "nosniff"
                assert headers.get("referrer-policy") == "no-referrer"

            # Explicitly disallowed extensions under docs/ must be 403
            for ext_path in ("/docs/evil.py", "/docs/secret.env", "/docs/run.ps1", "/docs/cert.key"):
                status, _, _ = _http_request(base_url, "GET", ext_path)
                assert status == 403, f"Expected 403 for {ext_path}, got {status}"
        finally:
            server.shutdown()
            server.server_close()

    def test_security_blocks_symlink_escape(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside_secret.txt"
        outside.write_text("OUTSIDE_SECRET_DATA", encoding="utf-8")
        repo = _create_sample_repo(tmp_path / "repo")
        link_outside = repo / "docs" / "escape.txt"
        link_env = repo / "docs" / "leak_env.txt"

        symlink_supported = True
        try:
            link_outside.symlink_to(outside)
            link_env.symlink_to(repo / ".env")
        except (OSError, NotImplementedError):
            symlink_supported = False

        server, base_url, _ = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            if symlink_supported:
                for path in ("/docs/escape.txt", "/docs/leak_env.txt"):
                    status, _, body = _http_request(base_url, "GET", path)
                    assert status == 403
                    assert b"OUTSIDE_SECRET_DATA" not in body
                    assert b"top_secret_env" not in body
            else:
                (repo / "docs" / "escape.txt").write_text("stub", encoding="utf-8")
                real_resolve = Path.resolve

                def fake_resolve(path_obj: Path, strict: bool = False) -> Path:
                    if path_obj.name == "escape.txt":
                        return outside
                    return real_resolve(path_obj, strict=strict)

                with mock.patch.object(Path, "resolve", fake_resolve):
                    status, _, body = _http_request(base_url, "GET", "/docs/escape.txt")
                    assert status == 403
                    assert b"OUTSIDE_SECRET_DATA" not in body
        finally:
            server.shutdown()
            server.server_close()

    def test_security_rejects_mutating_methods_with_405(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        server, base_url, _ = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            for method in ("POST", "PUT", "DELETE", "PATCH", "OPTIONS"):
                status, headers, _ = _http_request(base_url, method, "/docs/tdq/spec/preview.html")
                assert status == 405
                assert headers.get("allow") == "GET, HEAD"
                assert headers.get("cache-control") == "no-store"
                assert headers.get("x-content-type-options") == "nosniff"
                assert headers.get("referrer-policy") == "no-referrer"
        finally:
            server.shutdown()
            server.server_close()

    def test_serves_health_html_assets_and_root_markdown(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        server, base_url, info = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            status, headers, body = _http_request(base_url, "GET", "/__tdq_health")
            assert status == 200
            assert "application/json" in headers["content-type"]
            health = json.loads(body.decode("utf-8"))
            assert health["ok"] is True
            assert health["host"] == "127.0.0.1"
            assert health["port"] == info["port"]
            assert health["pid"] == os.getpid()
            assert Path(health["repo_root"]).resolve() == repo.resolve()

            # Raw HTML served as-is
            status, headers, body = _http_request(base_url, "GET", "/docs/tdq/spec/preview.html")
            assert status == 200
            assert headers["content-type"] == "text/html; charset=utf-8"
            assert b"<p>Preview OK</p>" in body

            # Directory with index.html under docs/ works; directory without index.html returns 404
            status, _, body = _http_request(base_url, "GET", "/docs/architecture/")
            assert status == 200
            assert b"Master Portal" in body

            status, _, body = _http_request(base_url, "GET", "/docs/tdq/spec/")
            assert status == 404
            assert b"preview.html" not in body

            # Allowed static asset types
            for req, mime in (
                ("/docs/tdq/spec/style.css", "text/css"),
                ("/docs/tdq/spec/app.js", "javascript"),
                ("/docs/tdq/spec/data.json", "application/json"),
                ("/docs/tdq/spec/icon.svg", "image/svg+xml"),
                ("/docs/tdq/spec/note.txt", "text/plain"),
            ):
                st, hdr, _ = _http_request(base_url, "GET", req)
                assert st == 200, f"GET {req} failed"
                assert mime in hdr["content-type"].lower()

            # Allowlisted root README.md and CHANGELOG.md
            st_r, hdr_r, body_r = _http_request(base_url, "GET", "/README.md")
            assert st_r == 200
            assert "text/html" in hdr_r["content-type"]
            assert b"Root Readme" in body_r

            st_c, _, body_c = _http_request(base_url, "GET", "/CHANGELOG.md?raw=1")
            assert st_c == 200
            assert b"# Changelog" in body_c

            # HEAD works without body
            st_h, hdr_h, body_h = _http_request(base_url, "HEAD", "/docs/tdq/spec/preview.html")
            assert st_h == 200
            assert body_h == b""
            assert int(hdr_h["content-length"]) > 0
        finally:
            server.shutdown()
            server.server_close()

    def test_markdown_reader_features_utf8_raw_and_xss_defense(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        md_content = (
            "# Title UTF-8 Ti\u1ebfng Vi\u1ec7t\n\n"
            "## Section Two\n"
            "### Sub Three\n"
            "#### Sub Four\n\n"
            "> Quoted summary with **bold** and `inline_code`\n\n"
            "- Bullet A with [safe link](https://example.com/page)\n"
            "- Bullet B with [rel doc](preview.html)\n"
            "- XSS link [click me](javascript:alert(1)) and [evil](JaVaScRiPt:alert(2))\n"
            "- Data link [bad](data:text/html,<script>alert(3)</script>)\n\n"
            "1. First item\n"
            "2. Second item\n\n"
            "| Col A | Col B |\n"
            "|---|---|\n"
            "| Val 1 | **Val 2** |\n\n"
            "```mermaid\n"
            "flowchart LR\n"
            "  A --> B\n"
            "```\n\n"
            "```python\n"
            "x = '<script>boom()</script>'\n"
            "```\n\n"
            "Raw XSS probe: <script>alert('xss')</script> <img src=x onerror=alert(1)>\n"
        )
        md_file = repo / "docs" / "tdq" / "spec" / "reader.md"
        md_file.write_text(md_content, encoding="utf-8", newline="\n")

        server, base_url, _ = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            # Rendered HTML reader
            status, headers, body = _http_request(base_url, "GET", "/docs/tdq/spec/reader.md")
            assert status == 200
            assert headers["content-type"] == "text/html; charset=utf-8"
            html_text = body.decode("utf-8")

            assert "<h1>Title UTF-8 Ti\u1ebfng Vi\u1ec7t</h1>" in html_text
            assert "<h2>Section Two</h2>" in html_text
            assert "<h3>Sub Three</h3>" in html_text
            assert "<h4>Sub Four</h4>" in html_text
            assert "<blockquote>" in html_text
            assert "<strong>bold</strong>" in html_text
            assert "<code>inline_code</code>" in html_text
            assert "<ul>" in html_text and "<ol>" in html_text
            assert "<table>" in html_text and "<th>Col A</th>" in html_text
            assert '<pre class="code mermaid-src">' in html_text
            assert 'href="https://example.com/page"' in html_text
            assert 'href="preview.html"' in html_text
            assert "?raw=1" in html_text
            assert "View raw Markdown" in html_text

            # XSS checks: no unescaped <script>, no onerror attribute, no javascript:/data: href
            assert "<script>" not in html_text
            assert "&lt;script&gt;alert(" in html_text
            assert "<img " not in html_text
            assert "javascript:" not in html_text.lower()
            assert 'href="data:' not in html_text.lower()

            # Raw mode (?raw=1)
            raw_status, raw_headers, raw_body = _http_request(
                base_url, "GET", "/docs/tdq/spec/reader.md?raw=1",
            )
            assert raw_status == 200
            assert raw_headers["content-type"] == "text/markdown; charset=utf-8"
            assert raw_body == md_file.read_bytes()
            assert raw_body.decode("utf-8") == md_content
        finally:
            server.shutdown()
            server.server_close()


class TestBuildUrlsDaemonAndCli:
    """Tests for build_doc_urls, ensure_server/stop_server daemon lifecycle, CLI, and TDQ_LOG."""

    def test_build_doc_urls_formatting_and_validation(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        spaced = repo / "docs" / "tdq" / "spec" / "my spec.md"
        spaced.write_text("# Spaced\n", encoding="utf-8")

        urls = tdq_doc_server.build_doc_urls(
            repo,
            [repo / "docs" / "tdq" / "spec" / "preview.html", "docs/tdq/spec/my spec.md", "README.md"],
            ensure=False,
            base_url="http://100.70.184.78:18470",
        )
        assert len(urls) == 3
        first = urls[0]
        assert first["file_uri"] == (repo / "docs" / "tdq" / "spec" / "preview.html").resolve().as_uri()
        assert first["http_url"] == "http://100.70.184.78:18470/docs/tdq/spec/preview.html"
        assert first["source"] == "tailscale"
        assert first["markdown_pair"] == (
            f"[preview.html]({first['file_uri']}) \u00b7 [URL]({first['http_url']})"
        )
        assert urls[1]["http_url"] == "http://100.70.184.78:18470/docs/tdq/spec/my%20spec.md"
        assert urls[2]["http_url"] == "http://100.70.184.78:18470/README.md"

        with pytest.raises(ValueError):
            tdq_doc_server.build_doc_urls(
                repo,
                ["scripts/tdq_state.py"],
                ensure=False,
                base_url="http://127.0.0.1:18470",
            )
        with pytest.raises(ValueError):
            tdq_doc_server.build_doc_urls(
                repo,
                [".env"],
                ensure=False,
                base_url="http://127.0.0.1:18470",
            )

    def test_ensure_reuse_host_change_and_stop_lifecycle(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        state_file = repo / "docs" / "tdq" / ".tdq-runtime" / "doc-server.json"
        state_file.unlink(missing_ok=True)
        try:
            started = tdq_doc_server.ensure_server(repo, host="127.0.0.1", port=0)
            assert started["ok"] is True
            assert started["reused"] is False
            assert started["host"] == "127.0.0.1"
            assert started["port"] > 0
            assert state_file.is_file()

            # Verify live HTTP serving from detached daemon
            st, _, body = _http_request(started["base_url"], "GET", "/docs/tdq/spec/preview.html")
            assert st == 200
            assert b"Preview OK" in body

            # Second ensure with same host reuses existing daemon
            reused = tdq_doc_server.ensure_server(repo, host="127.0.0.1", port=0)
            assert reused["ok"] is True
            assert reused["reused"] is True
            assert reused["pid"] == started["pid"]
            assert reused["port"] == started["port"]

            # Simulate host change in state file -> old daemon stopped, new daemon spawned
            saved = json.loads(state_file.read_text(encoding="utf-8"))
            saved["host"] = "192.168.10.188"
            state_file.write_text(json.dumps(saved), encoding="utf-8")

            restarted = tdq_doc_server.ensure_server(repo, host="127.0.0.1", port=0)
            assert restarted["ok"] is True
            assert restarted["reused"] is False
            assert restarted["pid"] != started["pid"]

            # Stop server cleanly and verify state removal + unreachable port
            stopped = tdq_doc_server.stop_server(repo)
            assert stopped["ok"] is True
            assert stopped["stopped"] is True
            assert not state_file.exists()
            assert tdq_doc_server._probe_health("127.0.0.1", restarted["port"], timeout=0.3) is None
        finally:
            tdq_doc_server.stop_server(repo)
            tdq_doc_server._terminate_pid(started["pid"])

    def test_cli_tdq_log_zero_emits_zero_stderr_and_one_emits_iso(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        script = PLUGIN_SCRIPTS_DIR / "tdq_doc_server.py"
        env_quiet = os.environ.copy()
        env_quiet["TDQ_LOG"] = "0"
        env_quiet["TDQ_PREVIEW_HOST"] = "127.0.0.1"

        proc_quiet = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(script),
                "url",
                "docs/tdq/spec/preview.html",
                "--root",
                str(repo),
                "--no-start",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env_quiet,
            timeout=15,
            check=False,
        )
        assert proc_quiet.returncode == 0
        assert proc_quiet.stderr == ""
        parsed = json.loads(proc_quiet.stdout)
        assert parsed["ok"] is True
        assert len(parsed["urls"]) == 1
        assert parsed["urls"][0]["http_url"].endswith("/docs/tdq/spec/preview.html")

        env_loud = os.environ.copy()
        env_loud["TDQ_LOG"] = "1"
        env_loud["TDQ_PREVIEW_HOST"] = "127.0.0.1"
        proc_loud = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(script),
                "status",
                "--root",
                str(repo),
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env_loud,
            timeout=15,
            check=False,
        )
        assert proc_loud.returncode == 0
        assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", proc_loud.stderr)

        # Runtime error branch with TDQ_LOG=0 also emits 0 stderr
        proc_err = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(script),
                "url",
                ".env",
                "--root",
                str(repo),
                "--no-start",
                "--json",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env_quiet,
            timeout=15,
            check=False,
        )
        assert proc_err.returncode == 1
        assert proc_err.stderr == ""
        err_payload = json.loads(proc_err.stdout)
        assert err_payload["ok"] is False

    def test_port_rotation_when_preferred_port_is_busy(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        (repo / ".tdq-runtime" / "doc-server.json").unlink(missing_ok=True)
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = int(blocker.getsockname()[1])
        try:
            started = tdq_doc_server.ensure_server(repo, host="127.0.0.1", port=busy_port)
            assert started["ok"] is True
            assert started["port"] > busy_port
        finally:
            blocker.close()
            tdq_doc_server.stop_server(repo)

    def test_cli_ensure_status_stop_roundtrip(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        (repo / ".tdq-runtime" / "doc-server.json").unlink(missing_ok=True)
        script = PLUGIN_SCRIPTS_DIR / "tdq_doc_server.py"
        env = os.environ.copy()
        env["TDQ_LOG"] = "0"
        env["TDQ_PREVIEW_HOST"] = "127.0.0.1"
        try:
            p_ensure = subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-X",
                    "utf8",
                    str(script),
                    "ensure",
                    "--root",
                    str(repo),
                    "--port",
                    "0",
                    "--json",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=15,
                check=False,
            )
            assert p_ensure.returncode == 0
            assert p_ensure.stderr == ""
            ensure_data = json.loads(p_ensure.stdout)
            assert ensure_data["ok"] is True
            assert ensure_data["reused"] is False

            p_status = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script), "status", "--root", str(repo), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=15,
                check=False,
            )
            assert p_status.returncode == 0
            status_data = json.loads(p_status.stdout)
            assert status_data["running"] is True
            assert status_data["host_matches"] is True

            p_stop = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script), "stop", "--root", str(repo), "--json"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=15,
                check=False,
            )
            assert p_stop.returncode == 0
            stop_data = json.loads(p_stop.stdout)
            assert stop_data["ok"] is True
            assert stop_data["stopped"] is True
        finally:
            tdq_doc_server.stop_server(repo)

    def test_favicon_returns_204_and_stale_pid_is_not_killed(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path)
        server, base_url, _ = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
        try:
            status, _, body = _http_request(base_url, "GET", "/favicon.ico")
            assert status == 204
            assert body == b""
        finally:
            server.shutdown()
            server.server_close()

        # Stale state file with an unverified PID must NOT trigger _terminate_pid
        state_file = repo / "docs" / "tdq" / ".tdq-runtime" / "doc-server.json"
        state_file.parent.mkdir(parents=True, exist_ok=True)
        state_file.write_text(
            json.dumps({"pid": 999999, "host": "127.0.0.1", "port": 1, "repo_root": str(repo)}),
            encoding="utf-8",
        )
        from unittest.mock import patch

        with patch.object(tdq_doc_server, "_terminate_pid") as mock_kill:
            res = tdq_doc_server.stop_server(repo)
        mock_kill.assert_not_called()
        assert res["ok"] is True and res["stopped"] is False
        assert not state_file.exists()

    def test_serve_cli_parser_accepts_port_and_host(self) -> None:
        parser = tdq_doc_server._build_arg_parser()
        args = parser.parse_args(["serve", "--host", "127.0.0.1", "--port", "18475", "--prefix", "/vlog/"])
        assert args.command == "serve"
        assert args.host == "127.0.0.1"
        assert args.port == 18475
        assert args.prefix == "/vlog/"

    def test_serve_prefix_proxy_routing_and_traversal_guards(self, tmp_path: Path) -> None:
        assert tdq_doc_server.validate_mount_prefix("/vlog/") == "/vlog"
        for bad_prefix in ("/vlog/../../", "vlog", "/", "", "/vlog/.tdq-runtime", "/.TDQ-RUNTIME", "/.Git"):
            with pytest.raises(ValueError):
                tdq_doc_server.validate_mount_prefix(bad_prefix)

        repo = _create_sample_repo(tmp_path / "prefix_repo")
        (repo / "index.html").write_text("<html><body>Prefix Index</body></html>", encoding="utf-8")
        (repo / "literal%20file.html").write_text("<html>Literal Percent</html>", encoding="utf-8")
        (repo / "secret.py").write_text("SECRET = 'nope'\n", encoding="utf-8")
        (repo / "docs" / ".tdq-runtime").mkdir(parents=True, exist_ok=True)
        (repo / "docs" / ".tdq-runtime" / "state.json").write_text("{}\n", encoding="utf-8")
        reports_dir = repo / "docs" / "tdq" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "demo.html").write_text("<html>Report OK</html>", encoding="utf-8")
        (repo / ".git").mkdir(parents=True, exist_ok=True)
        (repo / ".git" / "secret.json").write_text('{"k":1}\n', encoding="utf-8")
        if hasattr(os, "symlink"):
            (repo / "safe_git.json").symlink_to(repo / ".git" / "secret.json")

        server, base_url, info = tdq_doc_server.start_in_process_server(
            repo, host="127.0.0.1", port=0, prefix="/vlog/"
        )
        try:
            tdq_doc_server._write_state_atomic(repo, {
                "host": "127.0.0.1",
                "port": info["port"],
                "prefix": "/vlog",
                "pid": os.getpid(),
                "repo_root": str(repo),
            })
            assert info["prefix"] == "/vlog"
            st_pref = tdq_doc_server.server_status(repo)
            assert st_pref["base_url"] == f"http://127.0.0.1:{info['port']}/vlog"
            urls_no_start = tdq_doc_server.build_doc_urls(repo, ["docs/tdq/reports/demo.html"], ensure=False)
            assert urls_no_start[0]["http_url"] == f"http://127.0.0.1:{info['port']}/vlog/docs/tdq/reports/demo.html"
            st, _, body = _http_request(base_url, "GET", "/vlog/index.html")
            assert st == 200 and b"Prefix Index" in body
            st_root, _, body_root = _http_request(base_url, "GET", "/vlog/")
            assert st_root == 200 and b"Prefix Index" in body_root
            st_doc, _, body_doc = _http_request(base_url, "GET", "/vlog/docs/tdq/reports/demo.html")
            assert st_doc == 200 and b"Report OK" in body_doc
            st_health, _, _ = _http_request(base_url, "GET", "/__tdq_health")
            assert st_health == 200

            for unmatched in ("/other/index.html", "/vlog2/index.html", "/docs/tdq/reports/demo.html"):
                st_miss, _, _ = _http_request(base_url, "GET", unmatched)
                assert st_miss == 404, unmatched

            for blocked in (
                "/vlog/../.env",
                "/vlog/secret.py",
                "/vlog/.git/config",
                "/vlog/.Git/config",
                "/vlog/.TDQ-RUNTIME/doc-server.json",
                "/vlog/docs/.TDQ-RUNTIME/state.json",
                "/vlog/%252e%252e/.env",
            ):
                st_blk, _, _ = _http_request(base_url, "GET", blocked)
                assert st_blk in (403, 404), blocked
            if hasattr(os, "symlink"):
                st_sym, _, _ = _http_request(base_url, "GET", "/vlog/safe_git.json")
                assert st_sym == 403

            # Single-decode check: %2520 decodes once to literal "%20" in filename
            st_lit, _, body_lit = _http_request(base_url, "GET", "/vlog/literal%2520file.html")
            assert st_lit == 200 and b"Literal Percent" in body_lit

            # Prefixed daemon must NOT be reused by unprefixed ensure_server (_try_reuse_running)
            reused = tdq_doc_server._try_reuse_running(
                repo,
                {"host": "127.0.0.1", "port": info["port"], "prefix": "/vlog", "pid": os.getpid()},
                "127.0.0.1",
                "env",
            )
            assert reused is None
        finally:
            server.shutdown()
            server.server_close()

        cli_proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(PLUGIN_SCRIPTS_DIR / "tdq_doc_server.py"),
                "serve",
                "--root",
                str(repo),
                "--prefix",
                "/vlog/../../",
            ],
            cwd=str(repo),
            env={**os.environ, "TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )
        assert cli_proc.returncode != 0
        assert cli_proc.stderr == ""

    def test_server_status_detects_windows_path_mount_and_emits_proxy_hint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unittest import mock

        repo = _create_sample_repo(tmp_path / "win_ts_repo")
        serve_json = json.dumps({
            "TCP": {"443": {"HTTPS": True}},
            "Web": {
                "unity-pc-rtx3060.tail99896.ts.net:443": {
                    "Handlers": {
                        "/vlog": {"Path": r"E:\Dịch thuật & Speech\VTranslateDataLog"},
                        "/": {"Proxy": "http://127.0.0.1:9109"},
                    }
                }
            },
        })
        proc = subprocess.CompletedProcess(["tailscale"], 0, stdout=serve_json, stderr="")
        with mock.patch("sys.platform", "win32"), mock.patch.object(
            tdq_doc_server, "_find_tailscale_exe", return_value="tailscale"
        ), mock.patch.object(tdq_doc_server, "_run_tailscale_cmd", return_value=proc):
            status = tdq_doc_server.server_status(repo)
        assert status["windows_path_mounts"] == [
            {
                "host": "unity-pc-rtx3060.tail99896.ts.net:443",
                "mount": "/vlog",
                "path": r"E:\Dịch thuật & Speech\VTranslateDataLog",
            }
        ]
        assert status["proxy_hint"] is not None
        assert "127.0.0.1" in status["proxy_hint"]
        assert "--prefix /vlog" in status["proxy_hint"]

        # Root '/' mount must NOT emit invalid '--prefix /'
        monkeypatch.setenv("TDQ_TAILSCALE_CACHE_DIR", str(tmp_path / "_ts_cache_root"))
        root_json = json.dumps({
            "Web": {"box.ts.net:443": {"Handlers": {"/": {"Path": r"E:\Logs"}}}},
        })
        root_proc = subprocess.CompletedProcess(["tailscale"], 0, stdout=root_json, stderr="")
        with mock.patch("sys.platform", "win32"), mock.patch.object(
            tdq_doc_server, "_find_tailscale_exe", return_value="tailscale"
        ), mock.patch.object(tdq_doc_server, "_run_tailscale_cmd", return_value=root_proc):
            root_st = tdq_doc_server.server_status(repo)
        assert "--prefix" not in (root_st["proxy_hint"] or "")
        assert "--set-path / http://127.0.0.1:" in (root_st["proxy_hint"] or "")

    def test_non_windows_never_probes_windows_tailscale_path_mounts(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path / "non_win_repo")
        for plat in ("darwin", "linux"):
            with mock.patch("sys.platform", plat), mock.patch.dict(
                os.environ, {"TDQ_PREVIEW_HOST": "127.0.0.1"}
            ), mock.patch.object(
                tdq_doc_server, "_find_tailscale_exe", side_effect=AssertionError("must not probe on macOS/Linux")
            ), mock.patch.object(
                tdq_doc_server, "_run_tailscale_cmd", side_effect=AssertionError("must not run tailscale")
            ):
                win_mounts = tdq_doc_server._detect_windows_tailscale_path_mounts()
                assert win_mounts == []
                st = tdq_doc_server.server_status(repo)
                assert st["windows_path_mounts"] == []
                assert st["proxy_hint"] is None

    def test_tailscale_status_and_serve_probes_use_60s_ttl_cache(self, tmp_path: Path) -> None:
        repo = _create_sample_repo(tmp_path / "ts_ttl_repo")
        fake_ts = tmp_path / "tailscale"
        fake_ts.write_text("#!/bin/sh\n", encoding="utf-8")
        status_payload = json.dumps({
            "BackendState": "Running",
            "Self": {"TailscaleIPs": ["100.70.184.78"]},
        })
        serve_payload = json.dumps({
            "TCP": {"443": {"HTTPS": True}},
            "Web": {
                "box.ts.net:443": {
                    "Handlers": {"/docs": {"Proxy": "http://127.0.0.1:18470/docs"}}
                }
            },
        })
        calls: list[list[str]] = []

        def fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
            calls.append(list(cmd))
            if len(cmd) >= 2 and cmd[1] == "status":
                return subprocess.CompletedProcess(cmd, 0, stdout=status_payload, stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=serve_payload, stderr="")

        now_box = [1000.0]
        with mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value=str(fake_ts)), mock.patch(
            "subprocess.run", side_effect=fake_run
        ), mock.patch("time.time", side_effect=lambda: now_box[0]):
            assert tdq_doc_server.resolve_preview_host(env={}) == {"host": "100.70.184.78", "source": "tailscale"}
            assert tdq_doc_server.resolve_preview_host(env={}) == {"host": "100.70.184.78", "source": "tailscale"}
            assert len(calls) == 1

            urls1 = tdq_doc_server.build_doc_urls(
                repo, ["docs/tdq/spec/preview.html"], ensure=False, base_url="http://127.0.0.1:18470"
            )
            urls2 = tdq_doc_server.build_doc_urls(
                repo, ["docs/tdq/spec/preview.html"], ensure=False, base_url="http://127.0.0.1:18470"
            )
            assert urls1[0]["tailscale_url"] == "https://box.ts.net/docs/tdq/spec/preview.html"
            assert urls2[0]["tailscale_url"] == urls1[0]["tailscale_url"]
            assert len(calls) == 2

            # Advance clock past 60s TTL -> refreshes
            now_box[0] = 1061.0
            assert tdq_doc_server.resolve_preview_host(env={}) == {"host": "100.70.184.78", "source": "tailscale"}
            assert len(calls) == 3

    def test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity(self, tmp_path: Path) -> None:
        rust_bin_name = (
            "tdq-dispatch.exe"
            if os.name == "nt"
            else ("tdq-dispatch-darwin-arm64" if sys.platform == "darwin" else "tdq-dispatch-linux-x86_64")
        )
        rust_bin = WORKTREE_DIR / "bin" / rust_bin_name
        if not rust_bin.is_file():
            pytest.skip(f"Rust binary not built at {rust_bin}")

        repo = _create_sample_repo(tmp_path / "rust_prefix_repo")
        reports_dir = repo / "docs" / "tdq" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)
        (reports_dir / "demo.html").write_text("<html>Rust Prefix OK</html>", encoding="utf-8")

        server, _, info = tdq_doc_server.start_in_process_server(
            repo, host="127.0.0.1", port=0, prefix="/vlog"
        )
        env = {**os.environ, "TDQ_LOG": "0", "TDQ_PREVIEW_HOST": "127.0.0.1"}
        spawned_daemon = False
        try:
            tdq_doc_server._write_state_atomic(repo, {
                "host": "127.0.0.1",
                "port": info["port"],
                "prefix": "/vlog",
                "pid": os.getpid(),
                "repo_root": str(repo),
            })
            st_proc = subprocess.run(
                [str(rust_bin), "cli", "doc", "status", "--root", str(repo), "--json"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=10,
                check=False,
            )
            assert st_proc.returncode == 0, st_proc.stderr
            st_payload = json.loads(st_proc.stdout)
            assert st_payload["base_url"] == f"http://127.0.0.1:{info['port']}/vlog"

            url_proc = subprocess.run(
                [str(rust_bin), "cli", "doc", "url", "docs/tdq/reports/demo.html", "--root", str(repo), "--no-start", "--json"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=10,
                check=False,
            )
            assert url_proc.returncode == 0, url_proc.stderr
            url_payload = json.loads(url_proc.stdout)
            assert url_payload["urls"][0]["http_url"] == f"http://127.0.0.1:{info['port']}/vlog/docs/tdq/reports/demo.html"

            ens_proc = subprocess.run(
                [str(rust_bin), "cli", "doc", "ensure", "--root", str(repo), "--json"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=10,
                check=False,
            )
            assert ens_proc.returncode == 20, ens_proc.stdout + ens_proc.stderr

            # Verify tdq_doc_server.py with Rust forwarding active does NOT reuse the /vlog server
            py_ens = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(PLUGIN_SCRIPTS_DIR / "tdq_doc_server.py"), "ensure", "--root", str(repo), "--json"],
                cwd=str(repo),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )
            assert py_ens.returncode == 0, py_ens.stderr
            py_payload = json.loads(py_ens.stdout)
            spawned_daemon = bool(py_payload.get("ok") and not py_payload.get("reused"))
            assert py_payload["port"] != info["port"]
            assert py_payload["reused"] is False
            assert "/vlog" not in py_payload["base_url"]
        finally:
            if spawned_daemon:
                subprocess.run(
                    [str(rust_bin), "cli", "doc", "stop", "--root", str(repo)],
                    cwd=str(repo),
                    env=env,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
            server.shutdown()
            server.server_close()

