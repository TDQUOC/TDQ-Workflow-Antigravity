"""Tests for Archify Drill-Down UI richness, Richness Gate CLI wiring, and tdq_finish URLs."""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

_TESTS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _TESTS_DIR.parent
_SCRIPTS_DIR = _REPO_ROOT / "scripts"
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))


def _make_rich_node(
    node_id: str,
    *,
    title: str,
    depth: int = 1,
    view_group: str = "both",
    subtitle: str = "Python 3 · O(V + E)",
    tech_stack: list[str] | None = None,
    algorithm: Any = None,
    steps: list[dict[str, Any]] | None = None,
    edges: list[dict[str, Any]] | None = None,
    slice_id: str | None = None,
) -> dict[str, Any]:
    """Build a rich Logic Node passing validate_node_richness(strict=True)."""
    node: dict[str, Any] = {
        "node_id": node_id,
        "title": title,
        "depth": depth,
        "node_kind": "flow_root" if depth == 1 else "decision_branch",
        "hydration_tier": "eager_l1_l2" if depth <= 2 else "lazy_l3_plus",
        "evidence_kind": "working-tree",
        "view_group": view_group,
        "subtitle": subtitle,
        "tech_stack": tech_stack if tech_stack is not None else ["Python 3", "SVG"],
        "algorithm": algorithm
        if algorithm is not None
        else {
            "summary": "Deterministic graph traversal with cycle guard",
            "steps": ["Validate schema", "Compute layout", "Render SVG cards"],
            "complexity": "O(V + E)",
        },
        "natural_explanation": {
            "summary": f"Explains {title} with clear end-to-end responsibilities.",
            "what_goes_where": "Receives validated payloads and routes results to downstream stages.",
            "why_it_exists": "Keeps user view understandable while exposing developer internals.",
            "edge_cases": ["Cycle back-edges open breadcrumb anchor banner"],
        },
        "io_contract": {
            "inputs": ["candidate_json: dict"],
            "outputs": ["interactive_html: str"],
            "side_effects": ["Emits ISO-8601 stderr log when TDQ_LOG!=0"],
        },
        "sources": [{"path": "scripts/archify_portal.py", "line": 10, "end_line": 45}],
        "reused_by": ["flow-after"],
    }
    if steps is not None:
        node["sub_flow"] = {
            "slice_id": slice_id or f"slice-{node_id}",
            "max_cols": 4,
            "steps": steps,
            "edges": edges or [],
        }
    return node


def _make_rich_candidate() -> dict[str, Any]:
    """Create a multi-flow Before/After rich drilldown candidate with leaf steps and edge labels."""
    nodes = {
        "flow-before": _make_rich_node(
            "flow-before",
            title="Luồng cũ một tầng tĩnh",  # i18n-allow
            depth=1,
            view_group="before",
            subtitle="Static SVG",
            tech_stack=["HTML", "SVG"],
            algorithm="Single-pass flat template substitution",
            steps=[
                {
                    "step_id": "b1",
                    "label": "Hiển thị sơ đồ phẳng cũ",  # i18n-allow
                    "col": 0,
                    "lane": "main",
                    "summary": "Renders static image without click drill-down.",
                    "tech_badge": "Explainer",
                }
            ],
            edges=[],
        ),
        "flow-after": _make_rich_node(
            "flow-after",
            title="Luồng tương tác bốn tầng mới",  # i18n-allow
            depth=1,
            view_group="after",
            subtitle="Python 3 · Richness Gate",
            tech_stack=["Python 3", "SVG", "HTML5"],
            steps=[
                {
                    "step_id": "s1",
                    "label": "Kiểm tra độ giàu mô tả nút",  # i18n-allow
                    "col": 0,
                    "lane": "main",
                    "summary": "Validates prose richness and technical depth.",
                    "tech_badge": "Richness Gate",
                    "target_node_id": "node-rich-gate",
                },
                {
                    "step_id": "s2",
                    "label": "Báo lỗi khi thiếu mô tả",  # i18n-allow
                    "col": 1,
                    "lane": "error",
                    "summary": "Stops rendering when a node summary duplicates its title.",
                    "tech_badge": "Fail-Closed",
                },
            ],
            edges=[
                {"from": "s1", "to": "s2", "label": "Thiếu dữ liệu"},  # i18n-allow
            ],
        ),
        "node-rich-gate": _make_rich_node(
            "node-rich-gate",
            title="Cổng kiểm định độ giàu",  # i18n-allow
            depth=2,
            view_group="after",
            tech_stack=["Python 3", "AST"],
            algorithm="Linear scan O(V + E) over nodes and sub_flow links",
            steps=[
                {
                    "step_id": "g1",
                    "label": "Quét từng nút và cạnh liên kết",  # i18n-allow
                    "col": 0,
                    "lane": "main",
                    "summary": "Checks summary length and target_node_id integrity.",
                    "tech_badge": "Validator",
                }
            ],
        ),
    }
    return {
        "title": "Archify Drill-Down Upgrade Preview",
        "evidence_kind": "planned",
        "root_flows": ["flow-before", "flow-after"],
        "nodes": nodes,
    }


def _extract_portal_js(html_text: str) -> str:
    """Extract the final inline runtime <script> body from rendered portal HTML."""
    scripts = re.findall(r"<script(?![^>]*\bsrc=)(?![^>]*type=\"application/json\")[^>]*>(.*?)</script>", html_text, flags=re.DOTALL)
    for block in reversed(scripts):
        if "buildSubflowSvg" in block:
            return block
    return ""


class TestDrilldownSvgAndDrawerUi(unittest.TestCase):
    """Tests for upgraded SVG cards, arrow markers, edge labels, 2-tab drawer, and Before/After filter."""

    def test_svg_card_geometry_marker_edge_labels_wrap_and_leaf_attributes(self) -> None:
        import archify_portal

        cand = _make_rich_candidate()
        vi_html = archify_portal.render_drilldown_standalone(cand, doc_lang="vi", strict=True)
        en_html = archify_portal.render_drilldown_standalone(cand, doc_lang="en", strict=True)

        self.assertIn('<marker id="tdq-arrow"', vi_html)
        self.assertIn('marker-end', vi_html)
        self.assertIn("url(#tdq-arrow)", vi_html)
        self.assertIn("220", vi_html)
        self.assertIn("84", vi_html)
        self.assertIn("268", vi_html)
        self.assertIn("116", vi_html)
        self.assertIn("5 3", vi_html)
        self.assertIn("wrapLabel", vi_html)
        self.assertNotIn("lbl.slice(0, 17)", vi_html)
        self.assertIn("data-leaf-step-id", vi_html)
        self.assertIn("data-owner-node-id", vi_html)
        self.assertIn("ed.label", vi_html)

        self.assertIn("bước", vi_html)  # i18n-allow
        self.assertIn("Mô tả", vi_html)  # i18n-allow
        self.assertIn("steps", en_html)
        self.assertIn("Details", en_html)

    def test_drawer_two_tabs_user_dev_cta_and_before_after_switcher(self) -> None:
        import archify_portal

        cand = _make_rich_candidate()
        vi_html = archify_portal.render_drilldown_standalone(cand, doc_lang="vi", strict=True)
        en_html = archify_portal.render_drilldown_standalone(cand, doc_lang="en", strict=True)

        for html_out in (vi_html, en_html):
            for required_id in (
                'id="drawer-tabs"',
                'data-drawer-tab="user"',
                'data-drawer-tab="dev"',
                'id="drawer-panel-user"',
                'id="drawer-panel-dev"',
                'id="portal-view-groups"',
                'id="drawer-title"',
                'id="drawer-badges"',
                'id="drawer-explanation"',
                'id="drawer-io"',
                'id="drawer-sources"',
                'id="drawer-mini-flow"',
                'id="drawer-drill-btn"',
                "data-view-group",
                "tech_stack",
                "algorithm",
                "showCycleAnchor",
            ):
                self.assertIn(required_id, html_out)

        self.assertIn("Người dùng", vi_html)  # i18n-allow
        self.assertIn("Đi sâu vào luồng bên trong →", vi_html)  # i18n-allow
        self.assertIn("Trước", vi_html)  # i18n-allow
        self.assertIn("Sau", vi_html)  # i18n-allow
        self.assertIn("Tất cả", vi_html)  # i18n-allow

        self.assertIn("User", en_html)
        self.assertIn("Drill into sub-flow →", en_html)
        self.assertIn("Before", en_html)
        self.assertIn("After", en_html)

    def test_compact_index_and_light_node_preserve_rich_metadata(self) -> None:
        import archify_portal

        cand = _make_rich_candidate()
        node = cand["nodes"]["flow-after"]
        entry = archify_portal._compact_index_entry(None, node)
        self.assertEqual(entry["view_group"], "after")
        self.assertEqual(entry["subtitle"], "Python 3 · Richness Gate")
        self.assertEqual(entry["tech_stack"], ["Python 3", "SVG", "HTML5"])
        self.assertTrue(entry["has_subflow"])
        self.assertEqual(entry["subflow_step_count"], 2)

        light = archify_portal._build_light_candidate_node(
            node, "flow-after", node["title"], 1, "planned", node["sources"]
        )
        self.assertEqual(light["tech_stack"], ["Python 3", "SVG", "HTML5"])
        self.assertEqual(light["view_group"], "after")
        self.assertEqual(light["subtitle"], "Python 3 · Richness Gate")
        self.assertIsInstance(light["algorithm"], dict)

    def test_portal_js_syntax_and_wrap_label_vietnamese_via_node(self) -> None:
        """Verify generated portal JS parses cleanly and wrapLabel wraps Vietnamese by word."""
        node_bin = shutil.which("node")
        if not node_bin:
            self.skipTest("Node.js not installed")

        import archify_portal

        html_out = archify_portal.render_drilldown_standalone(_make_rich_candidate(), doc_lang="vi", strict=True)
        js_code = _extract_portal_js(html_out)
        self.assertTrue(js_code, "Portal runtime script not found")

        with tempfile.TemporaryDirectory() as tmp:
            js_file = Path(tmp) / "portal.js"
            js_file.write_text(js_code, encoding="utf-8")
            chk = subprocess.run(
                [node_bin, "--check", str(js_file)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)

            match = re.search(r"function wrapLabel\b[\s\S]*?\n  \}", js_code)
            self.assertIsNotNone(match, "wrapLabel function definition missing")
            assert match is not None
            probe = (
                match.group(0)
                + "\n"
                + 'const a = wrapLabel("Kiểm tra độ giàu mô tả", 24, 2);\n'  # i18n-allow
                + 'const b = wrapLabel("Xác thực phiên đăng nhập người dùng hệ thống", 24, 2);\n'  # i18n-allow
                + "console.log(JSON.stringify({a, b}));\n"
            )
            run = subprocess.run(
                [node_bin, "-e", probe],
                capture_output=True,
                text=True,
                encoding="utf-8",
                check=False,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            res = json.loads(run.stdout)
            self.assertEqual(res["a"], ["Kiểm tra độ giàu mô tả"])  # i18n-allow
            self.assertEqual(len(res["b"]), 2)
            self.assertTrue(res["b"][0].startswith("Xác thực"))  # i18n-allow
            self.assertGreater(len(res["b"][0]), 18)

    def test_xss_escaping_in_rich_fields_and_edge_labels(self) -> None:
        import archify_portal

        xss = "</script><script>alert(1)</script><img src=x onerror=alert(2)>"
        cand = _make_rich_candidate()
        node = cand["nodes"]["flow-after"]
        node["title"] = f"Safe {xss}"
        node["subtitle"] = f"Sub {xss}"
        node["tech_stack"] = [f"Tech {xss}"]
        node["algorithm"] = {"summary": f"Alg {xss}", "steps": [f"Step {xss}"], "complexity": f"O(1) {xss}"}
        node["sub_flow"]["steps"][0]["label"] = f"Label {xss}"
        node["sub_flow"]["steps"][0]["tech_badge"] = f"Badge {xss}"
        node["sub_flow"]["steps"][0]["summary"] = f"Sum {xss}"
        node["sub_flow"]["edges"][0]["label"] = f"Edge {xss}"

        html_out = archify_portal.render_drilldown_standalone(cand, doc_lang="vi", strict=True)
        self.assertNotIn("<script>alert(1)</script>", html_out)
        self.assertNotIn("<img src=x onerror=alert(2)>", html_out)
        self.assertNotIn("onclick=", html_out.lower())
        scripts = re.findall(r"<script\b[^>]*>(.*?)</script>", html_out, flags=re.DOTALL)
        for block in scripts:
            self.assertNotIn("</script>", block.lower())
            self.assertNotIn("<img", block.lower())

    def test_lazy_portal_shell_stays_under_300kb_with_20_rich_nodes(self) -> None:
        import archify_portal

        nodes: dict[str, dict[str, Any]] = {}
        slices: dict[str, str] = {}
        root_steps = []
        for idx in range(1, 20):
            nid = f"node-{idx:02d}"
            depth = 2 if idx <= 6 else (3 if idx <= 13 else 4)
            target = f"node-{idx + 6:02d}" if idx <= 13 else None
            steps = [
                {
                    "step_id": f"st-{idx}",
                    "label": f"Bước xử lý số {idx} với nhãn đầy đủ",  # i18n-allow
                    "col": 0,
                    "lane": "main",
                    "summary": f"Detailed step description for node {idx}.",
                    "tech_badge": "Python 3",
                    **({"target_node_id": target} if target else {}),
                }
            ]
            nodes[nid] = _make_rich_node(
                nid,
                title=f"Thành phần kiến trúc {idx}",  # i18n-allow
                depth=depth,
                view_group="after" if idx % 2 == 0 else "before",
                steps=steps if target else None,
            )
            if target:
                slices[f"slice-{nid}"] = (
                    f'<svg viewBox="0 0 600 200"><!-- {"x" * 25000} -->'
                    f'<g data-node-id="{target}"><rect width="120" height="40"/></g></svg>'
                )
            if idx <= 4:
                root_steps.append(
                    {
                        "step_id": f"r{idx}",
                        "label": f"Nhánh chính {idx}",  # i18n-allow
                        "col": idx - 1,
                        "lane": "main",
                        "target_node_id": nid,
                    }
                )
        nodes["flow-root"] = _make_rich_node(
            "flow-root",
            title="Luồng tổng thể dự án",  # i18n-allow
            depth=1,
            view_group="after",
            steps=root_steps,
            edges=[{"from": "r1", "to": "r2", "label": "Chuyển tiếp"}],  # i18n-allow
        )
        slices["slice-flow-root"] = (
            f'<svg viewBox="0 0 800 240"><!-- {"y" * 25000} -->'
            '<g data-node-id="node-01"><rect width="120" height="40"/></g></svg>'
        )
        index = {"root_flows": ["flow-root"], "max_depth": 6, "nodes": []}
        lazy_html = archify_portal.build_portal_shell(index, slices, nodes, mode="lazy", doc_lang="vi")
        self.assertLess(len(lazy_html.encode("utf-8")), 300_000)


class TestRichnessGatePortalAndCli(unittest.TestCase):
    """Tests for strict=True Richness Gate in archify_portal and tdq_archify CLI."""

    def _shallow_candidate(self) -> dict[str, Any]:
        return {
            "title": "Shallow Candidate",
            "evidence_kind": "planned",
            "root_flows": ["r1"],
            "nodes": {
                "r1": {
                    "node_id": "r1",
                    "title": "Duplicate Title Node",
                    "depth": 1,
                    "natural_explanation": {
                        "summary": "Duplicate Title Node",
                        "what_goes_where": "",
                        "why_it_exists": "",
                        "edge_cases": [],
                    },
                }
            },
        }

    def test_render_drilldown_standalone_strict_rejects_shallow_and_non_strict_allows(self) -> None:
        import archify_portal

        shallow = self._shallow_candidate()
        with self.assertRaises(ValueError) as ctx:
            archify_portal.render_drilldown_standalone(shallow, strict=True)
        self.assertIn("Richness Gate failed", str(ctx.exception))

        # Default strict=False remains backward-compatible for legacy fixtures
        legacy_out = archify_portal.render_drilldown_standalone(shallow)
        self.assertIn("window.__TDQ_ARCHIFY_REGISTRY__", legacy_out)

        # Rich candidate passes strict=True
        rich_out = archify_portal.render_drilldown_standalone(_make_rich_candidate(), strict=True)
        self.assertIn('<marker id="tdq-arrow"', rich_out)

        # Additional strict=True rejections: empty summary, short summary, dead link, missing root sub_flow
        bad_cases = [
            ("empty-summary", {"nodes": {"n1": {"node_id": "n1", "title": "Auth", "depth": 1, "natural_explanation": {"summary": "", "what_goes_where": "Validates input safely.", "why_it_exists": "", "edge_cases": []}}}}),
            ("short-summary", {"nodes": {"n1": {"node_id": "n1", "title": "Auth", "depth": 1, "natural_explanation": {"summary": "Too short.", "what_goes_where": "Validates input safely.", "why_it_exists": "", "edge_cases": []}}}}),
            ("dead-target", {
                "root_flows": ["n1"],
                "nodes": {
                    "n1": _make_rich_node(
                        "n1",
                        title="Root Node",
                        depth=1,
                        steps=[{"step_id": "s1", "label": "Missing target", "col": 0, "lane": "main", "target_node_id": "ghost-node"}],
                    )
                },
            }),
            ("missing-root-subflow", {
                "root_flows": ["n1"],
                "nodes": {
                    "n1": _make_rich_node("n1", title="Root Without Steps", depth=1, steps=None),
                    "n2": _make_rich_node("n2", title="Child Leaf", depth=2, steps=None),
                },
            }),
        ]
        for label, payload in bad_cases:
            with self.subTest(strict_case=label):
                with self.assertRaises(ValueError) as bad_ctx:
                    archify_portal.render_drilldown_standalone(payload, strict=True)
                self.assertIn("Richness Gate failed", str(bad_ctx.exception))

    def test_tdq_archify_cli_render_drilldown_enforces_strict_by_default(self) -> None:
        import tdq_archify

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shallow_cand = root / "shallow.json"
            shallow_cand.write_text(json.dumps(self._shallow_candidate()), encoding="utf-8")
            rich_cand = root / "rich.json"
            rich_cand.write_text(json.dumps(_make_rich_candidate()), encoding="utf-8")
            out_html = root / "preview.html"

            # 1. Shallow candidate rejected by default with status=fail
            out_buf = io.StringIO()
            err_buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
                contextlib.redirect_stdout(out_buf),
                contextlib.redirect_stderr(err_buf),
                mock.patch.object(
                    sys,
                    "argv",
                    [
                        "tdq_archify.py",
                        "render",
                        "--type",
                        "drilldown",
                        "--candidate",
                        str(shallow_cand),
                        "--out",
                        str(out_html),
                        "--repo-root",
                        str(root),
                    ],
                ),
            ):
                rc_fail = tdq_archify.main()
            self.assertNotEqual(rc_fail, 0)
            self.assertFalse(out_html.exists())
            receipt_fail = json.loads(out_buf.getvalue())
            self.assertEqual(receipt_fail["status"], "fail")
            self.assertFalse(receipt_fail["ok"])
            self.assertIn("Richness Gate failed", receipt_fail.get("error", ""))

            # 2. Rich candidate succeeds with TDQ_LOG=0 producing 0 stderr bytes
            out_ok = io.StringIO()
            err_ok = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
                contextlib.redirect_stdout(out_ok),
                contextlib.redirect_stderr(err_ok),
                mock.patch.object(
                    sys,
                    "argv",
                    [
                        "tdq_archify.py",
                        "render",
                        "--type",
                        "drilldown",
                        "--candidate",
                        str(rich_cand),
                        "--out",
                        str(out_html),
                        "--repo-root",
                        str(root),
                    ],
                ),
            ):
                rc_ok = tdq_archify.main()
            self.assertEqual(rc_ok, 0)
            self.assertTrue(out_html.is_file())
            self.assertEqual(err_ok.getvalue(), "")
            receipt_ok = json.loads(out_ok.getvalue())
            self.assertEqual(receipt_ok["status"], "pass")

            # 3. Explicit --allow-shallow bypasses strict check for legacy candidates
            legacy_out = root / "legacy.html"
            out_legacy = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TDQ_LOG": "0"}),
                contextlib.redirect_stdout(out_legacy),
                mock.patch.object(
                    sys,
                    "argv",
                    [
                        "tdq_archify.py",
                        "render",
                        "--type",
                        "drilldown",
                        "--candidate",
                        str(shallow_cand),
                        "--out",
                        str(legacy_out),
                        "--repo-root",
                        str(root),
                        "--allow-shallow",
                    ],
                ),
            ):
                rc_legacy = tdq_archify.main()
            self.assertEqual(rc_legacy, 0)
            self.assertTrue(legacy_out.is_file())

            # 4. TDQ_ARCHIFY_STRICT=0 env override bypasses strict gate
            env_out = root / "env_legacy.html"
            out_env = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TDQ_LOG": "0", "TDQ_ARCHIFY_STRICT": "0"}),
                contextlib.redirect_stdout(out_env),
                mock.patch.object(
                    sys,
                    "argv",
                    [
                        "tdq_archify.py",
                        "render",
                        "--type",
                        "drilldown",
                        "--candidate",
                        str(shallow_cand),
                        "--out",
                        str(env_out),
                        "--repo-root",
                        str(root),
                    ],
                ),
            ):
                rc_env = tdq_archify.main()
            self.assertEqual(rc_env, 0)
            self.assertTrue(env_out.is_file())


class TestTdqFinishDocUrls(unittest.TestCase):
    """Tests for side-by-side Tailscale/LAN URL output in tdq_finish.py."""

    def test_collect_doc_urls_filters_docs_and_includes_bound_html_without_spawning(self) -> None:
        import tdq_doc_server
        import tdq_finish

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            docs_dir = root / "docs" / "tdq" / "spec"
            docs_dir.mkdir(parents=True)
            spec_md = docs_dir / "demo.md"
            preview_html = docs_dir / "demo-preview.html"
            manifest_json = docs_dir / "demo-preview.manifest.json"
            preview_html.write_text("<!doctype html><html></html>", encoding="utf-8")
            manifest_json.write_text(
                json.dumps({"artifact_path": "docs/tdq/spec/demo-preview.html"}),
                encoding="utf-8",
            )
            spec_md.write_text(
                "# Demo Spec\n\n"
                "<!-- tdq-archify-binding:start -->\n"
                "<!-- manifest: demo-preview.manifest.json -->\n"
                "<!-- tdq-archify-binding:end -->\n",
                encoding="utf-8",
            )
            readme = root / "README.md"
            readme.write_text("# Readme\n", encoding="utf-8")
            code_py = root / "src.py"
            code_py.write_text("x = 1\n", encoding="utf-8")
            secret_env = root / ".env"
            secret_env.write_text("SECRET=1\n", encoding="utf-8")

            with (
                mock.patch.dict(os.environ, {"TDQ_PREVIEW_HOST": "100.64.0.10", "TDQ_LOG": "0"}),
                mock.patch.object(tdq_doc_server, "build_doc_urls", wraps=tdq_doc_server.build_doc_urls) as spy,
            ):
                urls = tdq_finish._collect_doc_urls(
                    str(root),
                    [str(spec_md), str(readme), str(code_py), str(secret_env)],
                )

            spy.assert_called_once()
            self.assertFalse(spy.call_args.kwargs.get("ensure", True))
            rels = [item["relative_path"] for item in urls]
            self.assertEqual(
                rels,
                ["docs/tdq/spec/demo.md", "README.md", "docs/tdq/spec/demo-preview.html"],
            )
            for item in urls:
                self.assertIn("file:///", item["file_uri"])
                self.assertTrue(item["http_url"].startswith("http://100.64.0.10:"))
                self.assertIn("· [URL](http://100.64.0.10:", item["markdown_pair"])

    def test_finish_cli_urls_flag_prints_block_and_tdq_log_0_is_silent(self) -> None:
        script = _SCRIPTS_DIR / "tdq_finish.py"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "docs" / "workinglog").mkdir(parents=True)
            doc = root / "docs" / "note.md"
            doc.write_text("# Note\n\n- Short clean line.\n", encoding="utf-8")
            env = {
                **os.environ,
                "TDQ_PROJECT_DIR": str(root),
                "TDQ_PREVIEW_HOST": "100.70.184.78",
                "TDQ_LOG": "0",
            }
            for flag in ("--urls", "--print-urls"):
                with self.subTest(flag=flag):
                    proc = subprocess.run(
                        [sys.executable, "-B", "-X", "utf8", str(script), "--files", str(doc), flag],
                        cwd=str(root),
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        env=env,
                        timeout=30,
                        check=False,
                    )
                    self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
                    self.assertEqual(proc.stderr, "")
                    self.assertIn("URLs:", proc.stdout)
                    self.assertIn("http://100.70.184.78:", proc.stdout)
                    self.assertIn("file:///", proc.stdout)

            # Without --urls, stdout remains <= 200 chars and TDQ_LOG=0 produces 0 stderr
            proc_compact = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(script), "--files", str(doc)],
                cwd=str(root),
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=30,
                check=False,
            )
            self.assertEqual(proc_compact.returncode, 0, proc_compact.stdout + proc_compact.stderr)
            self.assertEqual(proc_compact.stderr, "")
            self.assertLessEqual(len(proc_compact.stdout), 200)
            self.assertNotIn("URLs:", proc_compact.stdout)

    def test_portal_prefers_structured_subflow_svg_and_resolves_leaf_step_ids(self) -> None:
        """mountActiveStage prefers interactive buildSubflowSvg over stale slices and resolves step_id."""
        import archify_portal

        html_out = archify_portal.render_drilldown_standalone(_make_rich_candidate(), doc_lang="vi", strict=True)
        js_code = _extract_portal_js(html_out)
        self.assertIn("hasStructuredSteps ? buildSubflowSvg(ownerNode, highlightId) : null", js_code)
        self.assertIn("await selectLeafStep(state.mountedOwnerId, nodeId);", js_code)
        self.assertIn("miniBox.appendChild(el(\"span\", \"\", UI.no_subflow));", js_code)


if __name__ == "__main__":
    unittest.main()
