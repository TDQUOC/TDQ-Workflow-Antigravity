#!/usr/bin/env python3
"""Comprehensive red->green tests for TDQ SDD 2.0 Milestone P2 Task T3.2 (§1c#M10)."""
from __future__ import annotations

import functools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from helper import ROOT  # noqa: E402

SCRIPTS_DIR = os.path.join(ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import tdq_archify  # noqa: E402
import tdq_plan_scaffold  # noqa: E402
import tdq_timing  # noqa: E402

CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
RUST_BIN = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)


@functools.lru_cache(maxsize=1)
def _ensure_rust_bin() -> str:
    """Build debug `tdq-dispatch` once per test process so Rust parity uses latest code."""
    subprocess.run(
        ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
        text=True,
    )
    return RUST_BIN


def _run_py(script: str, cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [sys.executable, "-B", os.path.join(SCRIPTS_DIR, script), *args],
        cwd=str(cwd),
        capture_output=True,
        encoding="utf-8",
        text=True,
        timeout=30,
        env=env,
    )


def _run_rust(subcmd: str, cwd: str | Path, *args: str, tdq_log: str = "0") -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": str(cwd)}
    return subprocess.run(
        [_ensure_rust_bin(), "cli", subcmd, *args],
        stdin=subprocess.DEVNULL,
        cwd=str(cwd),
        capture_output=True,
        encoding="utf-8",
        text=True,
        timeout=30,
        env=env,
    )


def _write(cwd: str | Path, rel: str, content: str) -> str:
    path = Path(cwd, rel)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8", newline="\n")
    return str(path)


def _git(cwd: str | Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        check=True,
        capture_output=True,
        encoding="utf-8",
        text=True,
        timeout=15,
    )
    return proc.stdout.strip()


def _init_git_repo(cwd: str | Path) -> None:
    _git(cwd, "init")
    _git(cwd, "config", "user.name", "TDQ Test")
    _git(cwd, "config", "user.email", "tdq@example.com")


def _spec_with_1c(rows_1c: str, sec3c: str = "| `src/app.py` | `fn_a(x: int) -> int` |") -> str:
    return "\n".join([
        "# SPEC - Demo",
        "",
        "Date: 2026-12-15 · Version: 1.0",
        "Lane: full · Work kind: build · Domain: code-build",
        "",
        "## 1c. MVP Scope",
        "Archetype: A3",
        "| ID | Item | Status | Criteria | Oracle | Ref |",
        "|---|---|---|---|---|---|",
        rows_1c,
        "",
        "## 3c. Contracts",
        "| File | Contract |",
        "|---|---|",
        sec3c,
        "",
    ])


class TestPbtOracleScaffolding(unittest.TestCase):
    """Requirement 1: PBT Oracle scaffolding for .py/.rs/.ts/.js with Python<->Rust parity."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        _write(self.cwd, "docs/tdq/state.json", '{"doc_lang": "en"}\n')
        _write(self.cwd, "src/core.py", "def encode(x: int) -> int:\n    return x\n")
        _write(self.cwd, "src/lib.rs", "pub fn decode(x: i64) -> i64 {\n    x\n}\n")
        _write(self.cwd, "src/client.ts", "export function norm(x: number): number {\n  return x;\n}\n")
        _write(self.cwd, "src/util.js", "export function fmt(x) {\n  return x;\n}\n")

    def test_emits_hypothesis_proptest_fastcheck_parity_when_oracle_property(self) -> None:
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-12-15-0100-pbt.md",
            _spec_with_1c(
                "\n".join([
                    "| M1 | Encode roundtrip (`src/core.py`) | INCLUDED | KHI encode -> PHAI idempotent | Property: roundtrip | §2#1 |",
                    "| M2 | Rust codec (`src/lib.rs`) | INCLUDED | WHILE running -> PHAI preserve | Property | §2#2 |",
                    "| M3 | TS client (`src/client.ts`) | INCLUDED | KHI norm -> PHAI monotonic | Oracle: Property | §2#3 |",
                    "| M4 | JS helper (`src/util.js`) | INCLUDED | KHI fmt -> PHAI pure | Property | §2#4 |",
                ]),
                "| `src/core.py` | `encode(x: int) -> int` |",
            ),
        )
        for target, markers in (
            ("src/core.py", ("Hypothesis", "@given(", "@settings(max_examples=100)")),
            ("src/lib.rs", ("proptest", "proptest!", "#[test]", "fn prop_")),
            ("src/client.ts", ("fast-check", "fc.assert(", "fc.property(", "numRuns: 100")),
            ("src/util.js", ("fast-check", "fc.assert(", "fc.property(", "numRuns: 100")),
        ):
            with self.subTest(target=target):
                py_res = _run_py(
                    "tdq_plan_scaffold.py", self.cwd,
                    "--emit-cards", "--files", target, "--from-spec", spec,
                )
                rs_res = _run_rust(
                    "plan", self.cwd,
                    "--emit-cards", "--files", target, "--from-spec", spec,
                )
                self.assertEqual(py_res.returncode, 0, py_res.stderr)
                self.assertEqual(rs_res.returncode, 0, rs_res.stderr)
                self.assertEqual(py_res.stderr, "")
                self.assertEqual(rs_res.stderr, "")
                self.assertEqual(rs_res.stdout, py_res.stdout)
                for marker in markers:
                    self.assertIn(marker, py_res.stdout)

    def test_backward_compatible_without_property_and_ignores_template_placeholder(self) -> None:
        spec_gwt = _write(
            self.cwd,
            "docs/tdq/spec/2026-12-15-0101-gwt.md",
            _spec_with_1c(
                "\n".join([
                    "| M1 | Core encode | INCLUDED | KHI input -> PHAI exact | Example-GWT: exact | §2#1 |",
                    "| M2 | Template default | INCLUDED | KHI run -> PHAI ok | Example-GWT / Property / Metric | §2#2 |",
                    "| M3 | Future deferred | DEFERRED | Backlog | Property | - |",
                ]),
                "| `src/core.py` | `encode(x: int) -> int` |",
            ),
        )
        py_gwt = _run_py("tdq_plan_scaffold.py", self.cwd, "--emit-cards", "--files", "src/core.py", "--from-spec", spec_gwt)
        rs_gwt = _run_rust("plan", self.cwd, "--emit-cards", "--files", "src/core.py", "--from-spec", spec_gwt)
        self.assertEqual(py_gwt.returncode, 0)
        self.assertEqual(rs_gwt.stdout, py_gwt.stdout)
        self.assertNotIn("PBT (", py_gwt.stdout)
        self.assertNotIn("@settings(max_examples=100)", py_gwt.stdout)

        # Explicit --emit-pbt forces PBT stubs both with --emit-cards and standalone.
        py_flag = _run_py(
            "tdq_plan_scaffold.py", self.cwd,
            "--emit-cards", "--emit-pbt", "--files", "src/core.py", "--from-spec", spec_gwt,
        )
        rs_flag = _run_rust(
            "plan", self.cwd,
            "--emit-cards", "--emit-pbt", "--files", "src/core.py", "--from-spec", spec_gwt,
        )
        self.assertEqual(py_flag.returncode, 0, py_flag.stderr)
        self.assertEqual(rs_flag.stdout, py_flag.stdout)
        self.assertIn("@given(", py_flag.stdout)
        self.assertIn("@settings(max_examples=100)", py_flag.stdout)

        py_only = _run_py("tdq_plan_scaffold.py", self.cwd, "--emit-pbt", "--files", "src/lib.rs")
        rs_only = _run_rust("plan", self.cwd, "--emit-pbt", "--files", "src/lib.rs")
        self.assertEqual(py_only.returncode, 0, py_only.stderr)
        self.assertEqual(rs_only.stdout, py_only.stdout)
        self.assertIn("proptest!", py_only.stdout)

    def test_four_col_inline_oracle_property_and_selective_task_matching(self) -> None:
        spec = _write(
            self.cwd,
            "docs/tdq/spec/2026-12-15-0102-inline.md",
            "\n".join([
                "# SPEC - Inline",
                "",
                "## 1c. MVP",
                "Archetype: A3",
                "| ID | Item | Status | Criteria | Ref |",
                "|---|---|---|---|---|",
                "| M1 | Core encode (`src/core.py`) | INCLUDED | KHI run -> PHAI idempotent (`Oracle: Property`) | §2#1 |",
                "| M2 | Rust lib (`src/lib.rs`) | INCLUDED | KHI run -> PHAI exact (`Oracle: Example-GWT`) | §2#2 |",
                "",
                "## 3c. Contracts",
                "| `src/core.py` | `encode(x: int) -> int` |",
                "| `src/lib.rs` | `decode(x: i64) -> i64` |",
                "",
            ]),
        )
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-15-0102-inline.md",
            "\n".join([
                "# PLAN",
                "## P1 — Core",
                "- [ ] **T1.1** Encode — Test: `pytest`",
                "  - Chạm: `src/core.py`",
                "- [ ] **T1.2** Decode — Test: `cargo test`",
                "  - Chạm: `src/lib.rs`",
                "",
            ]),
        )
        py_res = _run_py("tdq_plan_scaffold.py", self.cwd, "--emit-cards", plan, "--from-spec", spec)
        rs_res = _run_rust("plan", self.cwd, "--emit-cards", plan, "--from-spec", spec)
        self.assertEqual(py_res.returncode, 0, py_res.stderr)
        self.assertEqual(rs_res.stdout, py_res.stdout)
        self.assertIn("PBT (Hypothesis)", py_res.stdout)
        self.assertNotIn("PBT (proptest)", py_res.stdout)


class TestUnifiedRustPythonParser(unittest.TestCase):
    """Requirement 2: Unified Rust Python structural parser matches Python AST rules."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def test_multiline_decorators_docstrings_inline_defs_and_assigns_parity(self) -> None:
        _write(
            self.cwd,
            "src/complex_mod.py",
            "\n".join([
                '"""Module doc',
                "def fake_in_doc():",
                "    pass",
                '"""',
                "MAX_ITEMS = 42",
                "TYPED_FLAG: bool = True",
                "compare_check = MAX_ITEMS == 42",
                "",
                "def _helper(x: int): return x + 1",
                "",
                "class Engine:",
                "    @dec(",
                '        tag="v2",',
                "    )",
                "    async def process(",
                "        self,",
                "        item: str = 'a:b',  # colon in str",
                "    ) -> str:",
                '        """Docstring',
                "@fake_dec",
                "def fake_inner(): pass",
                '        """',
                "        def inner_hidden():",
                "            return item",
                "        return inner_hidden()",
                "",
            ]),
        )
        py_res = _run_py("tdq_plan_scaffold.py", self.cwd, "--files", "src/complex_mod.py")
        rs_res = _run_rust("plan", self.cwd, "--files", "src/complex_mod.py")
        self.assertEqual(py_res.returncode, 0, py_res.stderr)
        self.assertEqual(rs_res.returncode, 0, rs_res.stderr)
        for out in (py_res.stdout, rs_res.stdout):
            self.assertIn("ANCHOR_CONFIDENCE: HIGH", out)
            self.assertIn("`_helper` L9-9:", out)
            self.assertIn("`Engine` L11-25:", out)
            self.assertIn("`Engine.process` L12-25:", out)
            self.assertNotIn("fake_in_doc", out)
            self.assertNotIn("fake_inner", out)
            self.assertNotIn("inner_hidden", out)
        self.assertIn("`_helper` L9-9: `def _helper(x: int):`", rs_res.stdout)
        self.assertIn("`Engine` L11-25: `class Engine:`", rs_res.stdout)
        self.assertIn("`Engine.process` L12-25: `async def process(self, item: str = 'a:b',) -> str:`", rs_res.stdout)

        # Standard multiline + decorated functions produce byte-for-byte identical output.
        _write(
            self.cwd,
            "src/clean_parity.py",
            "\n".join([
                "@dec",
                "async def run_job(",
                "    name,",
                "    retries=3,",
                "):",
                "    return name",
                "",
            ]),
        )
        p_clean = _run_py("tdq_plan_scaffold.py", self.cwd, "--files", "src/clean_parity.py")
        r_clean = _run_rust("plan", self.cwd, "--files", "src/clean_parity.py")
        self.assertEqual(r_clean.stdout, p_clean.stdout)

        # Verify plan accepts top-level assign MAX_ITEMS & TYPED_FLAG, rejects missing, handles team packet parity.
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-15-0200-parser.md",
            "\n".join([
                "# PLAN",
                "## P1 — Parser",
                "- [ ] **T1.1** Update `Engine.process` — Test: `python3 -m unittest -v`",
                "  - Chạm: `src/complex_mod.py`",
                "  - Neo & Công cụ: `Edit` on `src/complex_mod.py` at `Engine.process()`, `MAX_ITEMS`, `TYPED_FLAG`",
                "  - Ca góc hiểm & Assert:",
                "    - Tiêu chí: `assert _helper(1) == 2`",
                "",
            ]),
        )
        v_py = _run_py("tdq_plan_scaffold.py", self.cwd, "--verify-plan", plan)
        v_rs = _run_rust("plan", self.cwd, "--verify-plan", plan)
        self.assertEqual(v_py.returncode, 0, v_py.stderr)
        self.assertEqual(v_rs.returncode, 0, v_rs.stderr)

        pkt_py = _run_py("tdq_team.py", self.cwd, "packet", "T1.1", "--plan", plan, "--format", "json")
        pkt_rs = _run_rust("team", self.cwd, "packet", "T1.1", "--plan", plan, "--format", "json")
        self.assertEqual(pkt_py.returncode, 0, pkt_py.stderr)
        self.assertEqual(pkt_rs.returncode, 0, pkt_rs.stderr)
        span_py = json.loads(pkt_py.stdout)["symbol_spans"][0]
        span_rs = json.loads(pkt_rs.stdout)["symbol_spans"][0]
        self.assertEqual(span_rs["symbol"], "Engine.process")
        self.assertEqual((span_rs["start_line"], span_rs["end_line"]), (span_py["start_line"], span_py["end_line"]))

    def test_broken_python_syntax_returns_empty_without_panic(self) -> None:
        _write(self.cwd, "src/broken.py", "def broken(:\n    return 1\n")
        py_res = _run_py("tdq_plan_scaffold.py", self.cwd, "--files", "src/broken.py")
        rs_res = _run_rust("plan", self.cwd, "--files", "src/broken.py")
        self.assertEqual(py_res.returncode, 0)
        self.assertEqual(rs_res.stdout, py_res.stdout)


class TestArchifyPlannedEvidence(unittest.TestCase):
    """Requirement 3: Stabilize Archify --evidence-kind planned for Greenfield and Brownfield."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.doc = Path(_write(self.repo, "docs/tdq/spec/2026-12-15-0300-gf.md", "# Spec\n\nPlanned preview.\n"))
        self.out_html = self.repo / "docs/tdq/spec/2026-12-15-0300-gf-preview.html"

    def _drilldown_candidate(self, rel_path: str, source_paths: list[str]) -> Path:
        cand = {
            "title": "Planned Preview",
            "evidence_kind": "planned",
            "root_flows": ["n1"],
            "nodes": {
                "n1": {
                    "node_id": "n1",
                    "title": "Planned Entry Flow",
                    "depth": 1,
                    "tech_stack": ["Python 3"],
                    "natural_explanation": {
                        "summary": "Planned architectural flow coordinating Greenfield and Brownfield modules.",
                        "what_goes_where": "Maps planned module boundaries before implementation begins.",
                        "why_it_exists": "Validates architecture upfront without requiring unbuilt source files.",
                        "edge_cases": [],
                    },
                    "sources": [{"path": p, "line": 1, "end_line": 1} for p in source_paths],
                }
            },
        }
        p = Path(_write(self.repo, rel_path, json.dumps(cand, indent=2)))
        return p

    def test_greenfield_missing_targets_hashes_candidate_and_parent_roots_and_verifies_current(self) -> None:
        _write(self.repo, "pyproject.toml", "[project]\nname = 'demo'\n")
        _write(self.repo, "src/__init__.py", "# root package\n")
        cand = self._drilldown_candidate(
            "docs/tdq/artifacts/2026-12-15-0300-gf/preview.json",
            ["src/new_feat/engine.py", "src/new_feat/sub/api.rs"],
        )
        res = _run_py(
            "tdq_archify.py",
            self.repo,
            "render",
            "--type", "drilldown",
            "--evidence-kind", "planned",
            "--candidate", str(cand),
            "--out", str(self.out_html),
            "--document", str(self.doc),
            "--project", str(self.repo),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        manifest_path = self.out_html.with_suffix(".manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["evidence_kind"], "planned")
        self.assertIn("docs/tdq/artifacts/2026-12-15-0300-gf/preview.json", manifest["source_files"])
        self.assertIn("src/__init__.py", manifest["source_files"])
        self.assertEqual(
            manifest.get("planned_missing_targets"),
            ["src/new_feat/engine.py", "src/new_feat/sub/api.rs"],
        )

        ver = _run_py(
            "tdq_archify.py",
            self.repo,
            "verify",
            "--document", str(self.doc),
            "--manifest", str(manifest_path),
            "--project", str(self.repo),
        )
        self.assertEqual(ver.returncode, 0, ver.stdout + ver.stderr)
        self.assertEqual(json.loads(ver.stdout)["status"], "current")

    def test_greenfield_empty_repo_no_roots_still_renders_and_verifies_current(self) -> None:
        ext_cand = Path(_write(self.repo, "docs/tdq/artifacts/2026-12-15-0300-gf/empty_repo.json", json.dumps({
            "title": "Pure Greenfield",
            "evidence_kind": "planned",
            "root_flows": ["n1"],
            "nodes": {
                "n1": {
                    "node_id": "n1",
                    "title": "Greenfield Root",
                    "depth": 1,
                    "tech_stack": ["Rust"],
                    "natural_explanation": {
                        "summary": "Pure Greenfield architecture before any source or config files exist.",
                        "what_goes_where": "New crate under crates/core/src/lib.rs.",
                        "why_it_exists": "Tests empty workspace handling without crashing planned render.",
                        "edge_cases": [],
                    },
                    "sources": [{"path": "crates/core/src/lib.rs", "line": 1, "end_line": 1}],
                }
            },
        })))
        res = _run_py(
            "tdq_archify.py",
            self.repo,
            "render",
            "--type", "drilldown",
            "--evidence-kind", "planned",
            "--candidate", str(ext_cand),
            "--out", str(self.out_html),
            "--document", str(self.doc),
            "--project", str(self.repo),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        manifest_path = self.out_html.with_suffix(".manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("planned_missing_targets"), ["crates/core/src/lib.rs"])
        ver = _run_py(
            "tdq_archify.py",
            self.repo,
            "verify",
            "--document", str(self.doc),
            "--manifest", str(manifest_path),
            "--project", str(self.repo),
        )
        self.assertEqual(ver.returncode, 0, ver.stdout + ver.stderr)
        self.assertEqual(json.loads(ver.stdout)["status"], "current")

    def test_brownfield_normalizes_module_roots_and_preserves_stale_detection(self) -> None:
        _write(self.repo, "scripts/alpha.py", "def a():\n    return 1\n")
        _write(self.repo, "scripts/beta.py", "def b():\n    return 2\n")
        cand = self._drilldown_candidate(
            "docs/tdq/artifacts/2026-12-15-0300-gf/brownfield.json",
            ["./scripts/alpha.py", "scripts/{alpha,beta}.py", "scripts/", "scripts/future_new.py"],
        )
        res = _run_py(
            "tdq_archify.py",
            self.repo,
            "render",
            "--type", "drilldown",
            "--evidence-kind", "planned",
            "--candidate", str(cand),
            "--out", str(self.out_html),
            "--document", str(self.doc),
            "--project", str(self.repo),
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        manifest_path = self.out_html.with_suffix(".manifest.json")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(len(manifest["source_paths"]), len(set(manifest["source_paths"])))
        self.assertIn("scripts/alpha.py", manifest["source_files"])
        self.assertIn("scripts/beta.py", manifest["source_files"])
        self.assertEqual(manifest.get("planned_missing_targets"), ["scripts/future_new.py"])

        ver_ok = tdq_archify.verify_document_and_manifest(self.doc, manifest_path, self.repo)
        self.assertEqual(ver_ok["status"], "current")

        # Modifying a hashed Brownfield file must still invalidate binding (status == "stale").
        _write(self.repo, "scripts/alpha.py", "def a():\n    return 999\n")
        ver_stale = tdq_archify.verify_document_and_manifest(self.doc, manifest_path, self.repo)
        self.assertEqual(ver_stale["status"], "stale")


class TestMdToCodeRatioTelemetry(unittest.TestCase):
    """Requirement 4: Anti-bloat md_to_code_ratio telemetry across Python and Rust."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_compute_md_ratio_zero_division_and_rounding(self) -> None:
        self.assertIsNone(tdq_timing.compute_md_ratio(200, 200, 0))
        self.assertIsNone(tdq_timing.compute_md_ratio(150, 0, -3))
        self.assertEqual(tdq_timing.compute_md_ratio(200, 200, 100), 4.0)
        self.assertEqual(tdq_timing.compute_md_ratio(100, 50, 100), 1.5)
        self.assertEqual(tdq_timing.compute_md_ratio(0, 0, 10), 0.0)

    def _setup_git_timing_repo(self, spec_lines: int, plan_lines: int, code_lines: int) -> None:
        _init_git_repo(self.cwd)
        _write(self.cwd, "src/app.py", "def base():\n    return 0\n")
        _git(self.cwd, "add", "src/app.py")
        _git(self.cwd, "commit", "-m", "base")

        spec_body = "\n".join(f"spec line {i}" for i in range(spec_lines)) + ("\n" if spec_lines else "")
        plan_body = "\n".join(f"plan line {i}" for i in range(plan_lines)) + ("\n" if plan_lines else "")
        spec_rel = "docs/tdq/spec/2026-12-15-0400-md.md"
        plan_rel = "docs/tdq/plan/2026-12-15-0400-md.md"
        _write(self.cwd, spec_rel, spec_body)
        _write(self.cwd, plan_rel, plan_body)

        if code_lines > 0:
            added = "\n".join(f"x_{i} = {i}" for i in range(code_lines)) + "\n"
            _write(self.cwd, "src/app.py", "def base():\n    return 0\n" + added)

        state = {
            "schema_version": 6,
            "active_request": "2026-12-15-0400-md",
            "lane": "full",
            "phase": "report",
            "spec_file": spec_rel,
            "plan_file": plan_rel,
            "started_at": "2026-12-15T10:00:00+00:00",
            "phase_history": [{"phase": "implement", "at": "2026-12-15T10:00:00+00:00"}],
        }
        _write(self.cwd, "docs/tdq/state.json", json.dumps(state))

    def test_bloat_warning_and_healthy_ratio_parity_show_and_close(self) -> None:
        # 300 MD lines / 100 code lines = 3.0x > 2.5x -> bloat_warning=True
        self._setup_git_timing_repo(spec_lines=180, plan_lines=120, code_lines=100)
        now_iso = "2026-12-15T10:05:00+00:00"
        missing_tdir = str(self.cwd / "no_logs")

        py_show = _run_py("tdq_timing.py", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        rs_show = _run_rust("timing", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(py_show.returncode, 0, py_show.stderr)
        self.assertEqual(rs_show.returncode, 0, rs_show.stderr)
        self.assertEqual(rs_show.stdout, py_show.stdout)
        self.assertIn("MD/Code ratio: 3.00x (spec 180L + plan 120L / code 100L) [BLOAT > 2.5x]", py_show.stdout)

        py_js = _run_py("tdq_timing.py", self.cwd, "show", "--json", "--now", now_iso, "--transcript-dir", missing_tdir)
        rs_js = _run_rust("timing", self.cwd, "show", "--json", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(json.loads(rs_js.stdout), json.loads(py_js.stdout))
        md_obj = json.loads(py_js.stdout)["md_to_code"]
        self.assertEqual(
            md_obj,
            {"spec_lines": 180, "plan_lines": 120, "changed_code_lines": 100, "ratio": 3.0, "bloat_warning": True},
        )

        # Preserve pre-existing historical timing.jsonl records when closing.
        legacy_line = '{"slug":"2026-08-01-legacy","treo_tuong_giay":120,"model_giay":10,"phases":[]}\n'
        _write(self.cwd, "docs/tdq/timing.jsonl", legacy_line)
        rs_close = _run_rust("timing", self.cwd, "close", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(rs_close.returncode, 0, rs_close.stderr)
        rows = (self.cwd / "docs/tdq/timing.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(rows), 2)
        self.assertEqual(json.loads(rows[0])["slug"], "2026-08-01-legacy")
        self.assertEqual(json.loads(rows[1])["md_to_code"], md_obj)

        # Healthy ratio <= 2.5 (150 MD / 100 code = 1.50x) -> no bloat warning.
        _write(self.cwd, "docs/tdq/spec/2026-12-15-0400-md.md", "\n".join(f"s{i}" for i in range(90)) + "\n")
        _write(self.cwd, "docs/tdq/plan/2026-12-15-0400-md.md", "\n".join(f"p{i}" for i in range(60)) + "\n")
        py_ok = _run_py("tdq_timing.py", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        rs_ok = _run_rust("timing", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(rs_ok.stdout, py_ok.stdout)
        self.assertIn("MD/Code ratio: 1.50x (spec 90L + plan 60L / code 100L)", py_ok.stdout)
        self.assertNotIn("[BLOAT > 2.5x]", py_ok.stdout)

    def test_zero_code_change_omits_ratio_line_and_never_divides_by_zero(self) -> None:
        self._setup_git_timing_repo(spec_lines=120, plan_lines=0, code_lines=0)
        now_iso = "2026-12-15T10:05:00+00:00"
        missing_tdir = str(self.cwd / "no_logs")

        py_show = _run_py("tdq_timing.py", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        rs_show = _run_rust("timing", self.cwd, "show", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(py_show.returncode, 0, py_show.stderr)
        self.assertEqual(rs_show.stdout, py_show.stdout)
        self.assertNotIn("MD/Code ratio:", py_show.stdout)

        py_js = _run_py("tdq_timing.py", self.cwd, "show", "--json", "--now", now_iso, "--transcript-dir", missing_tdir)
        rs_js = _run_rust("timing", self.cwd, "show", "--json", "--now", now_iso, "--transcript-dir", missing_tdir)
        self.assertEqual(json.loads(rs_js.stdout), json.loads(py_js.stdout))
        self.assertIsNone(json.loads(py_js.stdout)["md_to_code"]["ratio"])
        self.assertFalse(json.loads(py_js.stdout)["md_to_code"]["bloat_warning"])

        # Legacy record formatting without md_to_code remains error-free.
        legacy = {
            "schema_version": 2,
            "slug": "2026-11-01-old",
            "lane": "full",
            "started_at": "2026-11-01T00:00:00+00:00",
            "treo_tuong_giay": 10.0,
            "phases": [],
            "metrics": {
                k: {"seconds": None, "quality": "unavailable", "reason": "none"}
                for k in tdq_timing.METRIC_KEYS
            },
            "attribution": "project_window",
            "diagnostics": [],
            "role_telemetry": [],
        }
        rendered = tdq_timing.bang_markdown(legacy)
        self.assertNotIn("MD/Code ratio:", rendered)


if __name__ == "__main__":
    unittest.main()
