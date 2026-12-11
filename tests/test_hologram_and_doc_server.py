"""TDD tests for Dual-Surface Hologram renderer and Tailscale/static extensions."""
from __future__ import annotations

import ast
import http.client
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
if str(PLUGIN_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))

import tdq_archify  # noqa: E402
import tdq_doc_server  # noqa: E402


def _make_analytics_candidate() -> dict:
    return {
        "title": "Revenue Cohort <script>alert(1)</script> Audit",
        "domain_id": "data-analytics",
        "kind": "dashboard",
        "summary": "Verified 1:1 join conservation across 42,100 orders (p < 0.01).",
        "kpis": [
            {"label": "Orders (N)", "value": "42,100", "delta": "+4.2%", "status": "success"},
            {"label": "Net Revenue", "value": "$1.42M", "delta": "+6.1%", "status": "success"},
            {"label": "Null Key Rate", "value": "0.02%", "delta": "PASS", "status": "success"},
        ],
        "metrics": {
            "grain": "order_id",
            "timezone": "UTC",
            "row_conservation": True,
            "wilson_ci_95": [0.118, 0.132],
            "p_adj_fdr": 0.004,
        },
        "series": [
            {
                "name": "Conversion %",
                "points": [
                    {"label": "W1", "value": 11.2},
                    {"label": "W2", "value": 12.1},
                    {"label": "W3", "value": 12.8},
                    {"label": "W4", "value": 12.5},
                ],
            }
        ],
        "tables": [
            {
                "title": "Segment Breakdown",
                "columns": ["Segment", "N", "Conv %", "FDR p_adj"],
                "rows": [
                    ["Mobile Web", "24,000", "11.4%", "0.003"],
                    ["Desktop", "18,100", "13.9%", "0.004"],
                ],
            }
        ],
    }


def _make_designer_candidate() -> dict:
    return {
        "title": "SaaS Onboarding Prototype",
        "domain_id": "designer",
        "kind": "prototype",
        "summary": "5-state responsive checkout flow with WCAG 2.2 AA contrast.",
        "kpis": [
            {"label": "Contrast", "value": "7.5:1", "status": "success"},
            {"label": "Min Target", "value": "44x44px", "status": "success"},
        ],
        "states": [
            {"id": "empty", "label": "Empty", "title": "No Workspace Yet", "body": "Create your first team workspace.", "cta": "Create Workspace"},
            {"id": "loading", "label": "Loading", "title": "Provisioning Workspace", "body": "Checking billing status...", "cta": "Cancel"},
            {"id": "populated", "label": "Populated", "title": "Acme Corp Ready", "body": "12 seats active on Pro plan.", "cta": "Continue"},
            {"id": "degraded", "label": "Degraded", "title": "Cached Plan Pricing", "body": "Live tax lookup offline; retry available.", "cta": "Retry Tax"},
            {"id": "error", "label": "Error", "title": "Card Declined", "body": "Check card digits; form values preserved.", "cta": "Update Card"},
        ],
    }


def _extract_json_script(html_text: str, script_id: str) -> dict:
    pat = re.compile(
        rf'<script\b[^>]*id=["\']{re.escape(script_id)}["\'][^>]*>(.*?)</script>',
        re.IGNORECASE | re.DOTALL,
    )
    match = pat.search(html_text)
    assert match is not None, f"Missing <script id={script_id!r}>"
    body = match.group(1)
    assert "<" not in body, "Raw '<' leaked inside JSON script block"
    return json.loads(body)


def _http_get(base_url: str, path: str) -> tuple[int, dict[str, str], bytes]:
    host_port = base_url.split("://", 1)[1].rstrip("/")
    conn = http.client.HTTPConnection(host_port, timeout=5)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, {k.lower(): v for k, v in resp.getheaders()}, resp.read()
    finally:
        conn.close()


class TestHologramValidationAndRendering:
    def test_validate_hologram_data_accepts_domains_and_rejects_invalid(self) -> None:
        assert tdq_archify.validate_hologram_data(_make_analytics_candidate())["domain_id"] == "data-analytics"
        assert tdq_archify.validate_hologram_data(_make_designer_candidate())["domain_id"] == "designer"
        assert tdq_archify.validate_hologram_data(
            {"title": "Quant", "kind": "finance-quant", "metrics": {"sharpe": 1.42}}
        )["kind"] == "finance-quant"

        for bad in (
            "not-a-dict",
            {"domain_id": "data-analytics", "summary": "ok"},
            {"title": "   ", "domain_id": "data-analytics", "summary": "ok"},
            {"title": "Missing Domain", "summary": "ok"},
            {"title": "Empty Payload", "domain_id": "data-analytics"},
            {"title": "Bad KPIs", "domain_id": "data-analytics", "kpis": "nope"},
            {"title": "Bad States", "domain_id": "designer", "states": []},
            {"title": "Bad Metrics", "domain_id": "finance-quant", "metrics": 42},
            {"title": "Bad Evidence", "domain_id": "data-analytics", "summary": "ok", "evidence_kind": "bogus"},
        ):
            with pytest.raises(ValueError):
                tdq_archify.validate_hologram_data(bad)

    def test_surface2_hologram_html_tokens_xss_and_mobile_contract(self) -> None:
        html_analytics = tdq_archify.render_hologram_html(_make_analytics_candidate())
        assert tdq_archify.validate_hologram_html(html_analytics) == []
        assert 'name="viewport" content="width=device-width, initial-scale=1"' in html_analytics
        assert ":where(:root)" in html_analytics
        assert '[data-theme="dark"]' in html_analytics
        assert '[data-theme="light"]' in html_analytics
        assert "@media (prefers-color-scheme: dark)" in html_analytics
        assert "https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js" in html_analytics
        assert "var(--vscode-" not in html_analytics
        assert "var(--app-" not in html_analytics
        assert "overflow-x: hidden" in html_analytics or "overflow-x:hidden" in html_analytics
        assert "</script><script>" not in html_analytics
        payload = _extract_json_script(html_analytics, "tdq-hologram-data")
        assert payload["title"] == "Revenue Cohort <script>alert(1)</script> Audit"

        html_designer = tdq_archify.render_hologram_html(_make_designer_candidate())
        assert tdq_archify.validate_hologram_html(html_designer) == []
        designer_payload = _extract_json_script(html_designer, "tdq-hologram-data")
        assert len(designer_payload["states"]) == 5

    def test_surface1_inline_widget_strict_generative_ui_compliance(self) -> None:
        for cand in (_make_analytics_candidate(), _make_designer_candidate()):
            widget = tdq_archify.render_inline_widget_html(cand)
            assert tdq_archify.validate_inline_widget_html(widget) == []
            assert '<body class="bg-transparent text-[var(--foreground)] antialiased p-0 m-0">' in widget
            assert "https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js" in widget
            assert ":root" not in widget
            assert "var(--vscode-" not in widget
            assert "var(--app-" not in widget
            assert "100vh" not in widget
            assert "h-screen" not in widget
            assert "min-h-screen" not in widget
            assert "overflow-y-auto" not in widget
            assert widget.count("data-holo-control-row") <= 1
            assert "themechange" in widget
            _extract_json_script(widget, "tdq-hologram-widget-data")

        base_ok = tdq_archify.render_inline_widget_html(_make_analytics_candidate())
        for mut_fn in (
            lambda s: s.replace("</head>", "<style>:root { --foreground: #000; }</style></head>"),
            lambda s: s.replace("var(--foreground)", "var(--vscode-editor-foreground)"),
            lambda s: s.replace("var(--card-border)", "var(--app-border)"),
            lambda s: s.replace('class="py-2', 'class="h-screen py-2'),
            lambda s: s.replace('class="py-2', 'style="height: 100vh" class="py-2'),
            lambda s: s.replace('class="py-2', 'class="overflow-y-auto py-2'),
            lambda s: s.replace('height="150"', 'height="520"'),
            lambda s: s.replace("</body>", '<div data-holo-control-row="2">extra</div></body>'),
        ):
            assert tdq_archify.validate_inline_widget_html(mut_fn(base_ok)), "Expected validator failure"

    def test_cli_render_hologram_3part_manifest_binding_and_verify(self, tmp_path: Path) -> None:
        (tmp_path / "docs" / "tdq" / "artifacts" / "2026-12-11-demo").mkdir(parents=True)
        (tmp_path / "docs" / "tdq" / "reports").mkdir(parents=True)
        cand_path = tmp_path / "docs" / "tdq" / "artifacts" / "2026-12-11-demo" / "hologram-data.json"
        cand_path.write_text(json.dumps(_make_analytics_candidate(), indent=2), encoding="utf-8")
        doc_path = tmp_path / "docs" / "tdq" / "reports" / "2026-12-11-demo.md"
        doc_path.write_text("# Report\n\nSummary body.\n", encoding="utf-8")
        out_html = tmp_path / "docs" / "tdq" / "reports" / "2026-12-11-demo.html"
        widget_html = tmp_path / "brain" / "2026-12-11-demo-widget.html"

        script = PLUGIN_SCRIPTS / "tdq_archify.py"
        env = {**os.environ, "TDQ_LOG": "0", "TDQ_RUST_CLI": "0"}
        res = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8", str(script),
                "render", "--type", "hologram",
                "--candidate", str(cand_path),
                "--out", str(out_html),
                "--widget-out", str(widget_html),
                "--document", str(doc_path),
                "--request", "2026-12-11-demo",
                "--evidence-kind", "working-tree",
                "--repo-root", str(tmp_path),
            ],
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=20, check=False,
        )
        assert res.returncode == 0, res.stderr
        assert res.stderr == ""
        parsed = json.loads(res.stdout)
        assert parsed["ok"] is True
        assert parsed["diagram_type"] == "hologram"
        assert parsed["binding"] == "bound"
        assert Path(parsed["widget_path"]).is_file()
        assert out_html.is_file()
        assert out_html.with_suffix(".receipt.json").is_file()
        man_path = out_html.with_suffix(".manifest.json")
        assert man_path.is_file()
        man = json.loads(man_path.read_text(encoding="utf-8"))
        for part in ("document", "candidate", "artifact"):
            assert man[f"{part}_path"]
            assert len(man[f"{part}_digest"]) == 64
        assert "<!-- tdq-archify-binding:start -->" in doc_path.read_text(encoding="utf-8")

        ver = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8", str(script),
                "verify", "--document", str(doc_path), "--manifest", str(man_path),
                "--project", str(tmp_path), "--json",
            ],
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=15, check=False,
        )
        assert ver.returncode == 0, ver.stdout
        assert ver.stderr == ""
        v_data = json.loads(ver.stdout)
        assert v_data["status"] == "current"
        assert v_data["reasons"] == []

        # If native Rust binary is built locally, verify Rust `archify verify` also returns current.
        rust_bin = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / (
            "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
        )
        if rust_bin.is_file():
            r_ver = subprocess.run(
                [
                    str(rust_bin), "cli", "archify", "verify",
                    "--document", str(doc_path), "--manifest", str(man_path),
                    "--project", str(tmp_path), "--json",
                ],
                capture_output=True, text=True, encoding="utf-8",
                env={**os.environ, "TDQ_LOG": "0"}, timeout=15, check=False,
            )
            assert r_ver.returncode == 0, r_ver.stdout
            assert json.loads(r_ver.stdout) == v_data

        # Editing bound document turns verify status from current to stale.
        doc_path.write_text("# Report\n\nModified body.\n", encoding="utf-8")
        stale = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8", str(script),
                "verify", "--document", str(doc_path), "--manifest", str(man_path),
                "--project", str(tmp_path), "--json",
            ],
            capture_output=True, text=True, encoding="utf-8", env=env, timeout=15, check=False,
        )
        assert stale.returncode == 1
        assert json.loads(stale.stdout)["status"] == "stale"

    def test_hologram_rollback_and_widget_type_guard(self, tmp_path: Path) -> None:
        (tmp_path / "docs" / "tdq" / "artifacts" / "rb").mkdir(parents=True)
        (tmp_path / "docs" / "tdq" / "reports").mkdir(parents=True)
        cand = tmp_path / "docs" / "tdq" / "artifacts" / "rb" / "hologram-data.json"
        cand.write_text(json.dumps(_make_designer_candidate()), encoding="utf-8")
        doc = tmp_path / "docs" / "tdq" / "reports" / "rb.md"
        doc.write_text("# Original\n", encoding="utf-8")
        out_html = tmp_path / "docs" / "tdq" / "reports" / "rb.html"
        widget_html = tmp_path / "brain" / "rb-widget.html"
        widget_html.parent.mkdir(parents=True)
        widget_html.write_text("<!-- previous widget -->", encoding="utf-8")

        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
            mock.patch.object(tdq_archify, "bind_document", side_effect=RuntimeError("bind boom")),
            mock.patch.object(
                sys, "argv",
                [
                    "tdq_archify.py", "render", "--type", "hologram",
                    "--candidate", str(cand), "--out", str(out_html),
                    "--widget-out", str(widget_html), "--document", str(doc),
                    "--repo-root", str(tmp_path),
                ],
            ),
        ):
            assert tdq_archify.main() == 1
        assert not out_html.exists()
        assert widget_html.read_text(encoding="utf-8") == "<!-- previous widget -->"
        assert doc.read_text(encoding="utf-8") == "# Original\n"

        with (
            mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
            mock.patch.object(
                sys, "argv",
                [
                    "tdq_archify.py", "render", "--type", "drilldown",
                    "--candidate", str(cand), "--out", str(out_html),
                    "--widget-out", str(widget_html), "--repo-root", str(tmp_path),
                ],
            ),
        ):
            assert tdq_archify.main() == 1


class TestDocServerStaticAndTailscale:
    def test_serves_csv_tsv_webp_with_nosniff_and_allows_doc_url(self, tmp_path: Path) -> None:
        art_dir = tmp_path / "docs" / "tdq" / "artifacts" / "demo"
        art_dir.mkdir(parents=True)
        (tmp_path / ".tdq-runtime").mkdir(parents=True)
        (art_dir / "metrics.csv").write_text("col,val\na,1\n", encoding="utf-8")
        (art_dir / "rows.tsv").write_text("col\tval\na\t1\n", encoding="utf-8")
        (art_dir / "chart.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPVP8 ")
        (tmp_path / "root.csv").write_text("bad,root\n", encoding="utf-8")

        server, base_url, _ = tdq_doc_server.start_in_process_server(tmp_path, host="127.0.0.1", port=0)
        try:
            for rel, expected_mime in (
                ("/docs/tdq/artifacts/demo/metrics.csv", "text/csv"),
                ("/docs/tdq/artifacts/demo/rows.tsv", "text/tab-separated-values"),
                ("/docs/tdq/artifacts/demo/chart.webp", "image/webp"),
            ):
                st, hdrs, _ = _http_get(base_url, rel)
                assert st == 200
                assert expected_mime in hdrs["content-type"]
                assert hdrs["x-content-type-options"] == "nosniff"
            st_root, _, _ = _http_get(base_url, "/root.csv")
            assert st_root == 403
        finally:
            server.shutdown()
            server.server_close()

        urls = tdq_doc_server.build_doc_urls(
            tmp_path,
            [
                "docs/tdq/artifacts/demo/metrics.csv",
                "docs/tdq/artifacts/demo/rows.tsv",
                "docs/tdq/artifacts/demo/chart.webp",
            ],
            ensure=False,
            base_url="http://127.0.0.1:18470",
        )
        assert len(urls) == 3
        assert urls[0]["http_url"].endswith("/metrics.csv")
        assert urls[1]["http_url"].endswith("/rows.tsv")
        assert urls[2]["http_url"].endswith("/chart.webp")

    def test_macos_tailscale_binary_fallback_and_https_serve_urls(self, tmp_path: Path) -> None:
        fake_mac_ts = tmp_path / "Tailscale"
        fake_mac_ts.write_text("#!/bin/sh\n", encoding="utf-8")
        with (
            mock.patch("shutil.which", return_value=None),
            mock.patch("platform.system", return_value="Darwin"),
            mock.patch.object(tdq_doc_server, "_MACOS_TAILSCALE_EXE", fake_mac_ts),
        ):
            assert tdq_doc_server._find_tailscale_exe() == str(fake_mac_ts)

        repo = tmp_path / "repo"
        (repo / "docs" / "tdq" / "reports").mkdir(parents=True)
        (repo / "docs" / "tdq" / "artifacts" / "slug").mkdir(parents=True)
        (repo / ".tdq-runtime").mkdir(parents=True)
        (repo / "docs" / "tdq" / "reports" / "my report.html").write_text("<html></html>", encoding="utf-8")
        (repo / "docs" / "tdq" / "artifacts" / "slug" / "out.csv").write_text("a,b\n1,2\n", encoding="utf-8")

        serve_payload = {
            "TCP": {"443": {"HTTPS": True}},
            "Web": {
                "box.tail99896.ts.net:443": {
                    "Handlers": {
                        "/tdq-workflow-reports": {"Proxy": "http://192.168.1.92:18470/docs/tdq/reports"},
                        "/docs": {"Proxy": "http://192.168.1.92:18470/docs"},
                    }
                }
            },
        }
        proc = mock.MagicMock(returncode=0, stdout=json.dumps(serve_payload), stderr="")
        with (
            mock.patch.dict(os.environ, {"TDQ_PREVIEW_HOST": "127.0.0.1", "TDQ_LOG": "0"}),
            mock.patch.object(tdq_doc_server, "_find_tailscale_exe", return_value="/mock/Tailscale"),
            mock.patch("subprocess.run", return_value=proc),
        ):
            urls = tdq_doc_server.build_doc_urls(
                repo,
                ["docs/tdq/reports/my report.html", "docs/tdq/artifacts/slug/out.csv"],
                ensure=False,
            )
        assert urls[0]["tailscale_url"] == "https://box.tail99896.ts.net/tdq-workflow-reports/my%20report.html"
        assert "[Tailscale](https://box.tail99896.ts.net/tdq-workflow-reports/my%20report.html)" in urls[0]["markdown_pair"]
        assert "[URL](http://127.0.0.1:18470/docs/tdq/reports/my%20report.html)" in urls[0]["markdown_pair"]
        assert urls[1]["tailscale_url"] == "https://box.tail99896.ts.net/docs/tdq/artifacts/slug/out.csv"

    def test_rust_vs_python_doc_url_csv_webp_and_tailscale_serve_parity(self, tmp_path: Path) -> None:
        rust_bin = ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / (
            "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
        )
        if not rust_bin.is_file() or os.name == "nt":
            pytest.skip("Release tdq-dispatch binary not built or non-POSIX mock shell")

        repo = tmp_path / "repo"
        for sub in ("reports", "spec", "plan", "qc", "artifacts/s1"):
            (repo / "docs" / "tdq" / sub).mkdir(parents=True)
        (repo / ".tdq-runtime").mkdir(parents=True)
        files = [
            "docs/tdq/reports/demo.html",
            "docs/tdq/spec/demo.md",
            "docs/tdq/plan/demo.md",
            "docs/tdq/qc/demo.md",
            "docs/tdq/artifacts/s1/data.csv",
            "docs/tdq/artifacts/s1/grid.tsv",
            "docs/tdq/artifacts/s1/shot.webp",
        ]
        for rel in files:
            (repo / rel).write_text("ok\n", encoding="utf-8")

        mock_bin = tmp_path / "bin"
        mock_bin.mkdir()
        ts_payload = json.dumps({
            "TCP": {"443": {"HTTPS": True}},
            "Web": {
                "demo.tail99896.ts.net:443": {
                    "Handlers": {
                        "/tdq-workflow-reports": {"Proxy": "http://127.0.0.1:18470/docs/tdq/reports"},
                        "/tdq-workflow-spec": {"Proxy": "http://127.0.0.1:18470/docs/tdq/spec"},
                        "/tdq-workflow-plan": {"Proxy": "http://127.0.0.1:18470/docs/tdq/plan"},
                        "/tdq-workflow-qc": {"Proxy": "http://127.0.0.1:18470/docs/tdq/qc"},
                        "/docs": {"Proxy": "http://127.0.0.1:18470/docs"},
                    }
                }
            },
        })
        ts_exe = mock_bin / "tailscale"
        ts_exe.write_text(f"#!/bin/sh\nprintf '%s\\n' '{ts_payload}'\n", encoding="utf-8")
        ts_exe.chmod(0o755)

        env = {
            **os.environ,
            "PATH": f"{mock_bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "TDQ_PREVIEW_HOST": "127.0.0.1",
            "TDQ_LOG": "0",
        }
        py_script = PLUGIN_SCRIPTS / "tdq_doc_server.py"
        for fmt_flags in (["--json"], []):
            r_proc = subprocess.run(
                [str(rust_bin), "cli", "doc", "url", *files, "--root", str(repo), "--no-start", *fmt_flags],
                capture_output=True, text=True, encoding="utf-8", env=env, timeout=15, check=False,
            )
            p_proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(py_script), "url", *files, "--root", str(repo), "--no-start", *fmt_flags],
                capture_output=True, text=True, encoding="utf-8", env={**env, "TDQ_RUST_CLI": "0"}, timeout=15, check=False,
            )
            assert r_proc.returncode == p_proc.returncode == 0, r_proc.stderr or p_proc.stderr
            assert r_proc.stderr == "" and p_proc.stderr == ""
            if fmt_flags:
                r_data = json.loads(r_proc.stdout)
                assert r_data == json.loads(p_proc.stdout)
                assert r_data["urls"][0]["tailscale_url"] == "https://demo.tail99896.ts.net/tdq-workflow-reports/demo.html"
                assert r_data["urls"][4]["tailscale_url"] == "https://demo.tail99896.ts.net/docs/tdq/artifacts/s1/data.csv"
            else:
                assert r_proc.stdout == p_proc.stdout
                assert "https://demo.tail99896.ts.net/tdq-workflow-qc/demo.md" in r_proc.stdout


class TestCleanCodeParityAndHygiene:
    def test_clean_code_functions_le_50_loc_and_i18n_and_sync(self) -> None:
        rendered = tdq_archify.render_hologram_html(_make_analytics_candidate())
        tampered = rendered.replace("</body>", '<iframe src="https://evil.example/frame"></iframe></body>')
        errs = tdq_archify.validate_hologram_html(tampered)
        assert any("iframe" in e.lower() for e in errs)

        targets = (
            PLUGIN_SCRIPTS / "tdq_archify.py",
            PLUGIN_SCRIPTS / "tdq_doc_server.py",
        )
        for path in targets:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    loc = (node.end_lineno or node.lineno) - node.lineno + 1
                    assert loc <= 50, f"{path.name}:{node.name} is {loc} LOC (> 50)"

        i18n = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8",
                str(ROOT / "scripts" / "i18n_check.py"),
                str(PLUGIN_SCRIPTS / "tdq_archify.py"),
                str(PLUGIN_SCRIPTS / "tdq_doc_server.py"),
                str(ROOT / "scripts" / "tdq_archify.py"),
                str(ROOT / "scripts" / "tdq_doc_server.py"),
            ],
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "TDQ_LOG": "0"}, timeout=15, check=False,
        )
        assert i18n.returncode == 0, i18n.stdout

        sync = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts" / "sync_plugin_scripts.py"), "--check"],
            capture_output=True, text=True, encoding="utf-8",
            env={**os.environ, "TDQ_LOG": "0"}, timeout=15, check=False,
        )
        assert sync.returncode == 0, sync.stdout
