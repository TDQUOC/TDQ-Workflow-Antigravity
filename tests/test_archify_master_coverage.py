"""Regression tests for 2-layer Master Coverage Gate and Python/Rust parity (T4.1)."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

WORKTREE_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = WORKTREE_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import archify_delivery
import archify_registry
import tdq_archify


def _rust_bin() -> Path:
    """Resolve platform-native Rust tdq-dispatch binary path under plugin bin."""
    if sys.platform.startswith("win"):
        name = "tdq-dispatch.exe"
    elif sys.platform == "darwin":
        name = "tdq-dispatch-darwin-arm64"
    else:
        name = "tdq-dispatch-linux-x86_64"
    return WORKTREE_ROOT / "plugins" / "tdq-workflow-agy" / "bin" / name


def _run_rust_cli(project_root: Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    """Run Rust `tdq-dispatch cli ...` directly in UTF-8 mode."""
    env = dict(os.environ, TDQ_LOG=tdq_log, TDQ_RUST_CLI="1", PYTHONDONTWRITEBYTECODE="1")
    return subprocess.run(
        [str(_rust_bin()), "cli", *args],
        cwd=str(project_root),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )


def _run_py_status(project_root: Path) -> tuple[int, dict]:
    """Run Python fallback `tdq_archify.py status` with TDQ_RUST_CLI=0."""
    env = dict(os.environ, TDQ_LOG="0", TDQ_RUST_CLI="0", PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPTS_DIR / "tdq_archify.py"), "status", "--project", str(project_root)],
        cwd=str(WORKTREE_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


def _fake_finalize(diagram_type: str, candidate_path: Path, output_path: Path, **kwargs) -> archify_delivery.FinalizeResult:
    """Write minimal valid SVG/HTML output for isolated sync_master tests."""
    out_p = Path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text('<html><svg viewBox="0 0 200 80"><g data-node-id="s1"></g></svg></html>', encoding="utf-8")
    return archify_delivery.FinalizeResult(
        status=True,
        receipt={"ok": True, "status": "pass", "engine": "fake-finalize", "diagram_type": diagram_type},
    )


def _make_node(
    nid: str,
    *,
    depth: int,
    rel_path: str,
    symbol: str,
    targets: list[str] | None = None,
) -> dict:
    """Build a valid working-tree Logic Node for synthetic registry tests."""
    steps = (
        [{"step_id": f"st_{idx}", "label": f"Step {t}", "summary": f"Connects cleanly to {t}.", "col": idx, "lane": "main", "target_node_id": t}
         for idx, t in enumerate(targets)]
        if targets
        else [{"step_id": "st_0", "label": f"Execute {nid}", "summary": f"Executes leaf responsibility inside {rel_path}.", "col": 0, "lane": "main"}]
    )
    return {
        "node_id": nid,
        "title": f"Flow {nid}",
        "depth": depth,
        "node_kind": "flow_root" if depth == 1 else "decision_branch",
        "hydration_tier": "eager_l1_l2" if depth <= 2 else "lazy_l3_plus",
        "evidence_kind": "working-tree",
        "fingerprint": {
            "symbol_ref": f"{rel_path}::{symbol}",
            "ast_symbol_sha256": None,
            "span_binding": {"path": rel_path, "line": 1, "end_line": 2},
            "render_slice_sha256": None,
            "cache_status": "clean",
            "hash_mode": "python_ast",
        },
        "natural_explanation": {
            "summary": f"Synthetic architecture node representing {nid} in {rel_path}.",
            "what_goes_where": f"Coordinates execution from {rel_path} down its declared steps.",
            "why_it_exists": f"Ensures deterministic coverage verification for {nid}.",
            "edge_cases": ["Missing target node triggers spine verification failure."],
        },
        "io_contract": {"inputs": ["event: dict"], "outputs": ["status: dict"], "side_effects": ["None"]},
        "sources": [{"path": rel_path, "line": 1, "end_line": 2}],
        "reused_by": ["flow_master_pipeline"],
        "tech_stack": ["Python 3"],
        "sub_flow": {"slice_id": f"slice-{nid}", "max_cols": 6, "steps": steps, "edges": []},
    }


def _write_node(reg_dir: Path, node: dict) -> None:
    """Write one Logic Node JSON file into registry/nodes."""
    nodes_dir = reg_dir / "nodes"
    nodes_dir.mkdir(parents=True, exist_ok=True)
    (nodes_dir / f"{node['node_id']}.json").write_text(json.dumps(node, indent=2), encoding="utf-8")


def _write_contract_model(
    root: Path,
    *,
    root_flows: list[str] | None,
    coverage_contract: dict | None,
) -> Path:
    """Write overview.json and master.model.json inside root/docs/tdq/models."""
    models_dir = root / "docs" / "tdq" / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    overview = {
        "schema_version": 1,
        "diagram_type": "architecture",
        "meta": {"title": "Overview", "output": "overview.html", "locale": "en"},
        "components": [{"id": "c1", "type": "backend", "label": "Core", "tag": "core"}],
        "connections": [],
        "flows": [],
    }
    (models_dir / "overview.json").write_text(json.dumps(overview, indent=2), encoding="utf-8")
    reg_cfg: dict = {"path": "docs/tdq/models/registry", "max_depth": 4}
    if root_flows is not None:
        reg_cfg["root_flows"] = root_flows
    if coverage_contract is not None:
        reg_cfg["coverage_contract"] = coverage_contract
    model = {
        "schema_version": 1,
        "title": "Synthetic Master",
        "evidence_kind": "working-tree",
        "source_paths": ["scripts"],
        "views": [{"id": "overview", "type": "architecture", "candidate": "overview.json", "summary": "Overview"}],
        "master": {"overview": "overview", "flows": [], "registry": reg_cfg},
    }
    model_path = models_dir / "master.model.json"
    model_path.write_text(json.dumps(model, indent=2), encoding="utf-8")
    return model_path


def _publish_synthetic(root: Path) -> bool:
    """Run sync_master against root with fake finalize."""
    with mock.patch("tdq_archify.run_finalize", side_effect=_fake_finalize):
        return tdq_archify.sync_master(project=root)


def _setup_base_project(root: Path, *, with_contract: bool = True) -> Path:
    """Create a minimal clean synthetic repo and publish its bundle."""
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "a.py").write_text("def run_a():\n    return 1\n", encoding="utf-8")
    (root / "scripts" / "b.py").write_text("def run_b():\n    return 2\n", encoding="utf-8")
    reg_dir = root / "docs" / "tdq" / "models" / "registry"
    _write_node(reg_dir, _make_node("flow_master_pipeline", depth=1, rel_path="scripts/a.py", symbol="run_a", targets=["flow_sub"]))
    _write_node(reg_dir, _make_node("flow_sub", depth=1, rel_path="scripts/b.py", symbol="run_b"))
    contract = (
        {"master_pipeline_flow": "flow_master_pipeline", "subsystem_flows": ["flow_sub"], "required_globs": ["scripts/*.py"], "excluded": []}
        if with_contract
        else None
    )
    _write_contract_model(root, root_flows=["flow_master_pipeline", "flow_sub"], coverage_contract=contract)
    if not _publish_synthetic(root):
        raise RuntimeError("Failed initial synthetic sync_master")
    return reg_dir


class TestMasterCoverageGate(unittest.TestCase):
    """Verify Layer A/B Master Coverage Gate and Python/Rust CLI parity."""

    def setUp(self) -> None:
        """Create isolated temp directory cleaned automatically."""
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_layer_a_missing_spine_and_wrong_order_fails_both_engines(self) -> None:
        """Missing spine or non-zero root_flows[0] marks status stale in Python and Rust."""
        reg_dir = _setup_base_project(self.root, with_contract=True)
        model_path = self.root / "docs" / "tdq" / "models" / "master.model.json"
        contract = {"master_pipeline_flow": "flow_missing_spine", "subsystem_flows": ["flow_sub"], "required_globs": ["scripts/*.py"]}
        _write_contract_model(self.root, root_flows=["flow_sub"], coverage_contract=contract)
        self.assertFalse(_publish_synthetic(self.root))

        py_rc, py_res = _run_py_status(self.root)
        rs_proc = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root))
        rs_res = json.loads(rs_proc.stdout)
        self.assertEqual((py_rc, rs_proc.returncode), (1, 1))
        self.assertEqual(py_res["status"], "stale")
        self.assertEqual(rs_res["status"], "stale")
        self.assertEqual(py_res["spine_errors"], rs_res["spine_errors"])
        self.assertIn("Spine flow missing from registry: flow_missing_spine", py_res["spine_errors"][0])

        _write_node(reg_dir, _make_node("flow_master_pipeline", depth=2, rel_path="scripts/a.py", symbol="run_a", targets=["flow_sub"]))
        bad_c = {"master_pipeline_flow": "flow_master_pipeline", "subsystem_flows": ["flow_sub"], "required_globs": ["scripts/*.py"]}
        _write_contract_model(self.root, root_flows=["flow_sub", "flow_master_pipeline"], coverage_contract=bad_c)
        model_data = json.loads(model_path.read_text(encoding="utf-8"))
        cov = archify_registry.evaluate_master_coverage(model_data, reg_dir, self.root)
        self.assertFalse(cov["ok"])
        self.assertTrue(any("must be root_flows[0]" in e for e in cov["spine_errors"]))
        self.assertTrue(any("must have depth=1" in e for e in cov["spine_errors"]))

    def test_layer_a_orphan_subsystem_fails_sync_and_status(self) -> None:
        """Disconnected subsystem flow is caught by Layer A BFS check in Python and Rust."""
        reg_dir = _setup_base_project(self.root, with_contract=True)
        _write_node(reg_dir, _make_node("flow_orphan", depth=1, rel_path="scripts/b.py", symbol="run_b"))
        contract = {
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub", "flow_orphan"],
            "required_globs": ["scripts/*.py"],
        }
        _write_contract_model(self.root, root_flows=["flow_master_pipeline", "flow_sub", "flow_orphan"], coverage_contract=contract)
        self.assertFalse(_publish_synthetic(self.root))

        py_rc, py_res = _run_py_status(self.root)
        rs_proc = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root))
        rs_res = json.loads(rs_proc.stdout)
        self.assertEqual((py_rc, rs_proc.returncode), (1, 1))
        self.assertEqual(py_res["status"], "stale")
        self.assertEqual(rs_res["status"], "stale")
        self.assertEqual(py_res["spine_errors"], rs_res["spine_errors"])
        self.assertTrue(any("Spine orphan flow: flow_orphan" in e for e in py_res["spine_errors"]))

    def test_layer_b_unmapped_file_and_excluded_reason_parity(self) -> None:
        """Unmapped new file triggers stale coverage_gaps; valid excluded (>=8 chars) clears it."""
        _setup_base_project(self.root, with_contract=True)
        (self.root / "scripts" / "unmapped_new.py").write_text("def extra():\n    return 3\n", encoding="utf-8")
        self.assertFalse(_publish_synthetic(self.root))

        py_rc, py_gap = _run_py_status(self.root)
        rs_proc = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root))
        rs_gap = json.loads(rs_proc.stdout)
        self.assertEqual((py_rc, rs_proc.returncode), (1, 1))
        self.assertEqual(py_gap["status"], "stale")
        self.assertEqual(rs_gap["status"], "stale")
        self.assertEqual(py_gap["coverage_gaps"], ["scripts/unmapped_new.py"])
        self.assertEqual(rs_gap["coverage_gaps"], ["scripts/unmapped_new.py"])

        short_c = {
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": [{"path": "scripts/unmapped_new.py", "reason": "short"}],
        }
        _write_contract_model(self.root, root_flows=["flow_master_pipeline", "flow_sub"], coverage_contract=short_c)
        _, py_short = _run_py_status(self.root)
        rs_short = json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)
        self.assertEqual(py_short["status"], "stale")
        self.assertEqual(rs_short["status"], "stale")
        self.assertEqual(py_short["spine_errors"], rs_short["spine_errors"])

        valid_c = {
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": [{"path": "scripts/unmapped_new.py", "reason": "Temporary helper excluded from map"}],
        }
        _write_contract_model(self.root, root_flows=["flow_master_pipeline", "flow_sub"], coverage_contract=valid_c)
        self.assertTrue(_publish_synthetic(self.root))
        py_ok_rc, py_ok = _run_py_status(self.root)
        rs_ok_proc = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root))
        rs_ok = json.loads(rs_ok_proc.stdout)
        self.assertEqual((py_ok_rc, rs_ok_proc.returncode), (0, 0))
        self.assertEqual(py_ok["status"], "current")
        self.assertEqual(rs_ok["status"], "current")
        self.assertEqual(py_ok["coverage_gaps"], [])
        self.assertEqual(rs_ok["coverage_gaps"], [])

    def test_legacy_model_without_coverage_contract_stays_current(self) -> None:
        """Models without coverage_contract stay current without emitting coverage keys."""
        _setup_base_project(self.root, with_contract=False)
        py_rc, py_res = _run_py_status(self.root)
        rs_proc = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root))
        rs_res = json.loads(rs_proc.stdout)
        self.assertEqual((py_rc, rs_proc.returncode), (0, 0))
        self.assertEqual(py_res["status"], "current")
        self.assertEqual(rs_res["status"], "current")
        self.assertNotIn("coverage_gaps", py_res)
        self.assertNotIn("coverage_gaps", rs_res)

    def test_rust_tdq_log_and_plan_utf8_regression(self) -> None:
        """TDQ_LOG=0 produces 0 stderr; UTF-8 Vietnamese docstrings never panic plan CLI."""
        _setup_base_project(self.root, with_contract=True)
        rs_off = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root), tdq_log="0")
        rs_on = _run_rust_cli(self.root, "archify", "status", "--project", str(self.root), tdq_log="1")
        self.assertEqual(rs_off.stderr, "")
        self.assertIn("tdq-dispatch cli archify:", rs_on.stderr)

        (self.root / "scripts" / "utf8_mod.py").write_text(
            '"""Ki\u1ec3m th\u1eed ph\u01b0\u01a1ng \u00e1n UTF-8.\nK\u00fd t\u1ef1 bi\u00ean UTF-8."""\nimport os\n',
            encoding="utf-8",
        )
        plan_md = self.root / "PLAN.md"
        plan_md.write_text(
            "# Plan\n\n## P1 -- Test\n- [ ] **T1.1** Task -- Test: `pytest`\n  - Ch\u1ea1m: `scripts/utf8_mod.py`\n  - C\u1ea7n: Kh\u00f4ng\n",
            encoding="utf-8",
        )
        proc = _run_rust_cli(self.root, "plan", "--check-wave", str(plan_md), "--root", str(self.root))
        self.assertNotIn("panicked", proc.stderr.lower())
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_live_repo_master_portal_and_registry_contract(self) -> None:
        """Live repo satisfies 7 root_flows, 100% core coverage, richness gate, and <260 KB."""
        reg_dir = WORKTREE_ROOT / "docs" / "tdq" / "models" / "registry"
        idx = json.loads((reg_dir / "index.json").read_text(encoding="utf-8"))
        self.assertEqual(len(idx["root_flows"]), 7)
        self.assertEqual(idx["root_flows"][0], "flow_master_pipeline")
        self.assertGreaterEqual(idx["node_count"], 42)

        live_nodes = {}
        for nf in sorted((reg_dir / "nodes").glob("*.json")):
            node = json.loads(nf.read_text(encoding="utf-8"))
            live_nodes[node["node_id"]] = node
        self.assertEqual(archify_registry.validate_node_richness(live_nodes, strict=True), [])

        model = json.loads((WORKTREE_ROOT / "docs" / "tdq" / "models" / "master.model.json").read_text(encoding="utf-8"))
        cov = archify_registry.evaluate_master_coverage(model, reg_dir, WORKTREE_ROOT)
        self.assertTrue(cov["ok"], cov["reasons"])
        self.assertGreaterEqual(cov["total_required"], 123)
        self.assertEqual(cov["covered_count"], cov["total_required"])
        self.assertEqual(cov["coverage_gaps"], [])
        self.assertEqual(cov["spine_errors"], [])

        portal_bytes = (WORKTREE_ROOT / "docs" / "architecture" / "index.html").stat().st_size
        self.assertLess(portal_bytes, 260_000)

        py_rc, py_res = _run_py_status(WORKTREE_ROOT)
        rs_off = _run_rust_cli(WORKTREE_ROOT, "archify", "status", tdq_log="0")
        rs_on = _run_rust_cli(WORKTREE_ROOT, "archify", "status", tdq_log="1")
        rs_res = json.loads(rs_off.stdout)
        self.assertEqual((py_rc, rs_off.returncode, rs_on.returncode), (0, 0, 0))
        self.assertEqual(rs_off.stderr, "")
        self.assertRegex(rs_on.stderr, r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z?\] tdq-dispatch cli archify:")
        self.assertEqual(py_res["status"], "current")
        self.assertEqual(rs_res["status"], "current")
        self.assertEqual(py_res["coverage_gaps"], [])
        self.assertEqual(rs_res["coverage_gaps"], [])

    def test_cycle_backslash_prefix_empty_contract_and_child_escape(self) -> None:
        """Handles cycles, backslash/hyphen prefix globs, empty lists, and escaping child_files."""
        reg_dir = _setup_base_project(self.root, with_contract=True)
        _write_node(reg_dir, _make_node("flow_sub", depth=1, rel_path="scripts/b.py", symbol="run_b", targets=["flow_master_pipeline"]))
        (self.root / "scripts-extra").mkdir()
        (self.root / "scripts-extra" / "x.py").write_text("x = 1\n", encoding="utf-8")
        (self.root / "scripts" / "sub").mkdir()
        (self.root / "scripts" / "sub" / "c.py").write_text("c = 1\n", encoding="utf-8")
        contract = {
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts\\*.py", "scripts\\sub\\*.py", "scripts-extra\\*.py"],
            "excluded": [{"path": "scripts-extra\\*.py", "reason": "Sibling hyphen directory excluded"}, {"path": "scripts\\sub\\c.py", "reason": "Nested script excluded"}],
        }
        _write_contract_model(self.root, root_flows=["flow_master_pipeline", "flow_sub"], coverage_contract=contract)
        self.assertTrue(_publish_synthetic(self.root))
        self.assertEqual(_run_py_status(self.root)[1]["status"], "current")
        self.assertEqual(json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)["status"], "current")

        for bad_c in (
            {"master_pipeline_flow": "flow_master_pipeline", "subsystem_flows": [], "required_globs": ["scripts/*.py"]},
            {"master_pipeline_flow": "flow_master_pipeline", "subsystem_flows": ["flow_sub"], "required_globs": []},
        ):
            _write_contract_model(self.root, root_flows=["flow_master_pipeline"], coverage_contract=bad_c)
            self.assertEqual(_run_py_status(self.root)[1]["status"], "invalid")
            self.assertEqual(json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)["status"], "invalid")

        _setup_base_project(self.root, with_contract=True)
        man_p = self.root / "docs" / "architecture" / "manifest.json"
        man = json.loads(man_p.read_text(encoding="utf-8"))
        man["child_files"] = {"../outside.json": "a" * 64}
        man_p.write_text(json.dumps(man), encoding="utf-8")
        self.assertEqual(json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)["status"], "invalid")

    def test_intermediate_symlink_directory_escape_blocked(self) -> None:
        """Symlinked intermediate dir inside source_paths or nodes fails closed as invalid."""
        reg_dir = _setup_base_project(self.root, with_contract=True)
        with tempfile.TemporaryDirectory() as outside_raw:
            outside = Path(outside_raw).resolve()
            (outside / "secret.json").write_text('{"node_id":"evil","depth":1}', encoding="utf-8")
            link_dir = reg_dir / "link_out"
            try:
                os.symlink(outside, link_dir, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                if sys.platform.startswith("win"):
                    subprocess.run(["cmd", "/c", "mklink", "/J", str(link_dir), str(outside)], check=True, capture_output=True)
                else:
                    self.skipTest(f"Symlink creation unavailable on host: {exc}")
            try:
                man_p = self.root / "docs" / "architecture" / "manifest.json"
                man = json.loads(man_p.read_text(encoding="utf-8"))
                man["source_paths"].append("docs/tdq/models/registry/link_out/secret.json")
                man_p.write_text(json.dumps(man), encoding="utf-8")
                rs_src = json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)
                self.assertEqual(rs_src["status"], "invalid")

                idx_p = reg_dir / "index.json"
                idx = json.loads(idx_p.read_text(encoding="utf-8"))
                idx["nodes"].append({"node_id": "evil", "file_path": "link_out/secret.json"})
                idx_p.write_text(json.dumps(idx), encoding="utf-8")
                rs_idx = json.loads(_run_rust_cli(self.root, "archify", "status", "--project", str(self.root)).stdout)
                self.assertEqual(rs_idx["status"], "invalid")
            finally:
                if link_dir.is_symlink():
                    link_dir.unlink()
                elif link_dir.exists():
                    link_dir.rmdir()
