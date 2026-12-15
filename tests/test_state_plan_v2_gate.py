#!/usr/bin/env python3
"""Tests for T1.4: tdq_state R15 pre-approval gate, multiline Cham targets, and tdq_eval RE_TICK."""
from __future__ import annotations

import contextlib
import importlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from helper import ROOT, read_state, run_state_cli

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import tdq_eval
import tdq_state


def _valid_full_plan(slug: str = "2026-11-20-0200-valid") -> str:
    return (
        f"# PLAN — {slug}\n\n"
        "Ngày: 2026-11-20 · Lane: full\n\n"  # i18n-allow
        "## Ownership Map\n\n"
        "| Contract | Owner | Users |\n"
        "|---|---|---|\n"
        "| `run` | `src/app.py` | `T1.1` |\n\n"
        "## P1 — Core\n\n"
        "- [ ] **T1.1** (e10m) Implement runner — Test: `py -3 -m unittest tests/test_app.py`\n"
        "  - Req: `§2 #1` · Ngoài phạm vi: `GIỮ NGUYÊN` CLI flags\n"  # i18n-allow
        "  - Chạm: `src/app.py`\n"  # i18n-allow
        "  - Neo & Công cụ: `Edit` on `src/app.py` (`run()`)\n"  # i18n-allow
        "  - Trước → Sau: `run()` returns None -> returns status dict\n"  # i18n-allow
        "  - Tiêu chí chấp nhận (EARS): KHI call `run()`, HỆ THỐNG PHẢI return dict\n"  # i18n-allow
        "  - Logic cốt lõi:\n"  # i18n-allow
        "    1. Parse payload.\n"
        "    2. Return status dict.\n"
        "  - Ca góc hiểm & Assert:\n"  # i18n-allow
        "    - Ca hiểm: empty dict\n"  # i18n-allow
        "    - Tiêu chí: `assert run({})['ok'] is True`\n\n"  # i18n-allow
        "## Cụm song song\n\n"  # i18n-allow
        "Single cluster.\n\n"
        "## Definition of Done\n\n"
        "- [ ] Q1 App — `py -3 -m unittest tests/test_app.py`\n"
    )


def _valid_quick_plan() -> str:
    return (
        "# QUICK — Fix parser\n\n"
        "Ngày: 2026-11-20 · Lane: quick\n\n"  # i18n-allow
        "## P1 — Quick\n\n"
        "- [ ] **T1.1** (e5m) Patch parser — Test: `py -3 -m unittest tests/test_app.py`\n"
        "  - Chạm: `src/app.py`\n"  # i18n-allow
        "  - Vị trí neo: `src/app.py` (`parse()`)\n"  # i18n-allow
        "  - Trước → Sau: old parse -> new parse\n"  # i18n-allow
        "  - Logic: Parse input cleanly.\n"
        "  - Tiêu chí: `assert parse('a')['ok'] is True`\n\n"  # i18n-allow
        "## Definition of Done\n\n"
        "- [ ] Q1 Parser — `py -3 -m unittest tests/test_app.py`\n"
    )


def _write_file(base_dir: str, rel_path: str, content: str) -> str:
    full = os.path.join(base_dir, rel_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return full


class TestExtractPlanTargets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = self.tmp.name

    def test_single_and_multiline_cham_skips_fences_and_resets_cleanly(self):
        plan_rel = "docs/tdq/plan/2026-11-20-0010-targets.md"
        plan_md = (
            "# PLAN — Targets\n\n"
            "```markdown\n"
            "- Chạm: `ignored/in_backtick_fence.py`\n"  # i18n-allow
            "```\n\n"
            "- [ ] **T1.1** Single line — Test: `pytest`\n"
            "  - Chạm: `scripts\\a.py`, `scripts/b.py`, ``\n"  # i18n-allow
            "  - Logic: keep working.\n\n"
            "- [ ] **T1.2** Multiline — Test: `pytest`\n"
            "  - Chạm: `scripts/b.py`\n"  # i18n-allow
            "    - `skills/tdq-plan/SKILL.md`\n"
            "    - `tests\\test_foo.py`\n"
            "  - Tham chiếu: `scripts/ignored_ref.py`\n"  # i18n-allow
            "    - `scripts/ignored_nested_ref.py`\n"
            "  - Logic:\n"
            "    ```python\n"
            "    - Chạm: `ignored/nested_fence.py`\n"  # i18n-allow
            "    ```\n\n"
            "- [ ] **T1.3** Top-level and tilde fence — Test: `pytest`\n"
            "Chạm:\n"  # i18n-allow
            "  - `docs/top.md`\n"
            "  ~~~\n"
            "  - `ignored/in_tilde_fence.py`\n"
            "  ~~~\n"
            "  - `ignored/after_tilde_fence.py`\n\n"
            "Logic: `ignored/after_blank.py`\n"
        )
        _write_file(self.cwd, plan_rel, plan_md)
        targets = tdq_state._extract_plan_targets(self.cwd, {"plan_file": plan_rel})
        self.assertEqual(
            targets,
            [
                "scripts/a.py",
                "scripts/b.py",
                "skills/tdq-plan/SKILL.md",
                "tests/test_foo.py",
                "docs/top.md",
            ],
        )

    def test_missing_or_empty_state_returns_empty_list(self):
        self.assertEqual(tdq_state._extract_plan_targets(self.cwd, {}), [])
        self.assertEqual(
            tdq_state._extract_plan_targets(self.cwd, {"plan_file": "docs/tdq/plan/missing.md"}),
            [],
        )


class TestSetPlanFileR15Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = self.tmp.name

    def test_set_plan_file_blocks_bad_post_cutoff_plan_and_keeps_state(self):
        slug = "2026-11-20-0100-bad-plan"
        rc, _, err = run_state_cli(self.cwd, "init", slug, "full", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        plan_rel = f"docs/tdq/plan/{slug}.md"
        _write_file(
            self.cwd,
            plan_rel,
            "# PLAN — Bad\n\nNgày: 2026-11-20 · Lane: full\n\n"  # i18n-allow
            "- [ ] **T1.1** (e5m) Missing fields — Test: `pytest`\n"
            "  - Chạm: `src/app.py`\n"  # i18n-allow
            "  - Logic: TBD\n",
        )
        rc, _, err = run_state_cli(self.cwd, "set", f"plan_file={plan_rel}")
        self.assertEqual(rc, 1, err)
        self.assertIn("R15", err)
        self.assertIn("TBD", err.upper())
        self.assertIsNone(read_state(self.cwd)["plan_file"])

    def test_set_plan_file_null_and_valid_and_legacy_succeed(self):
        slug = "2026-11-20-0200-valid"
        rc, _, err = run_state_cli(self.cwd, "init", slug, "full", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        plan_rel = f"docs/tdq/plan/{slug}.md"
        _write_file(self.cwd, plan_rel, _valid_full_plan(slug))

        rc, _, err = run_state_cli(self.cwd, "set", f"plan_file={plan_rel}")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["plan_file"], plan_rel)

        rc, _, err = run_state_cli(self.cwd, "set", "plan_file=null")
        self.assertEqual(rc, 0, err)
        self.assertIsNone(read_state(self.cwd)["plan_file"])

        old_slug = "2026-08-19-0900-legacy"
        rc, _, err = run_state_cli(self.cwd, "init", old_slug, "full", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        old_rel = f"docs/tdq/plan/{old_slug}.md"
        _write_file(
            self.cwd,
            old_rel,
            "# PLAN — Legacy\n\nNgày: 2026-08-19 · Lane: full\n\n"  # i18n-allow
            "- [ ] **T1.1** (e5m) Legacy without logic — Test: `pytest`\n"
            "  - Chạm: `src/app.py`\n",  # i18n-allow
        )
        rc, _, err = run_state_cli(self.cwd, "set", f"plan_file={old_rel}")
        self.assertEqual(rc, 0, err)
        self.assertEqual(read_state(self.cwd)["plan_file"], old_rel)


class TestApproveR15Gate(unittest.TestCase):
    ISO_RE = r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}\]"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = self.tmp.name

    def _setup_full_with_spec(self, slug: str) -> str:
        rc, _, err = run_state_cli(self.cwd, "init", slug, "full", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        spec_rel = f"docs/tdq/spec/{slug}.md"
        _write_file(self.cwd, spec_rel, "# Spec\n\n## 1. Goal\n\nDemo.\n")
        rc, _, err = run_state_cli(self.cwd, "set", "phase=spec", f"spec_file={spec_rel}")
        self.assertEqual(rc, 0, err)
        rc, _, err = run_state_cli(
            self.cwd, "approve", "spec", "--by", "approve spec", "--bo-qua-do", "test", "--bo-qua-archify", "test"
        )
        self.assertEqual(rc, 0, err)
        return f"docs/tdq/plan/{slug}.md"

    def test_approve_plan_blocks_tampered_plan_then_allows_valid(self):
        slug = "2026-11-20-0300-plan-gate"
        plan_rel = self._setup_full_with_spec(slug)
        plan_abs = _write_file(self.cwd, plan_rel, _valid_full_plan(slug))
        rc, _, err = run_state_cli(self.cwd, "set", "phase=plan", f"plan_file={plan_rel}")
        self.assertEqual(rc, 0, err)

        # Tamper plan after registration to ensure approve plan also runs R15 gate.
        with open(plan_abs, "w", encoding="utf-8") as fh:
            fh.write(_valid_full_plan(slug).replace("assert run({})['ok'] is True", "assert True"))
        rc, _, err = run_state_cli(
            self.cwd, "approve", "plan", "--mode", "main", "--by", "approve plan", "--bo-qua-archify", "test"
        )
        self.assertEqual(rc, 1, err)
        self.assertIn("R15", err)
        self.assertIn("ANTI-2", err)
        self.assertRegex(err, self.ISO_RE)
        self.assertFalse(read_state(self.cwd)["plan_approved"])

        with open(plan_abs, "w", encoding="utf-8") as fh:
            fh.write(_valid_full_plan(slug))
        rc, _, err = run_state_cli(
            self.cwd, "approve", "plan", "--mode", "main", "--by", "approve plan", "--bo-qua-archify", "test"
        )
        self.assertEqual(rc, 0, err)
        self.assertTrue(read_state(self.cwd)["plan_approved"])

    def test_approve_quick_without_plan_file_fails_open_exit_0(self):
        slug = "2026-11-20-0400-quick-nofile"
        rc, _, err = run_state_cli(self.cwd, "init", slug, "quick", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        rc, _, err = run_state_cli(
            self.cwd, "approve", "quick", "--by", "duyet nhanh", "--bo-qua-archify", "test"  # i18n-allow
        )
        self.assertEqual(rc, 0, err)
        self.assertTrue(read_state(self.cwd)["quick_approved"])

    def test_approve_quick_with_invalid_plan_blocked_exit_1(self):
        bad_cases = {
            "missing_compact": (
                "# QUICK — Missing\n\nNgày: 2026-11-20 · Lane: quick\n\n"  # i18n-allow
                "- [ ] **T1.1** (e5m) Patch — Test: `pytest`\n"
                "  - Chạm: `src/app.py`\n"  # i18n-allow
            ),
            "tbd_placeholder": _valid_quick_plan().replace("Parse input cleanly.", "TBD"),
            "anti2_assert_true": _valid_quick_plan().replace("assert parse('a')['ok'] is True", "assert True"),
        }
        for name, content in bad_cases.items():
            with self.subTest(case=name):
                sub_dir = os.path.join(self.cwd, name)
                os.makedirs(sub_dir, exist_ok=True)
                slug = f"2026-11-20-0500-{name.replace('_', '-')}"
                rc, _, err = run_state_cli(sub_dir, "init", slug, "quick", "--bo-qua-lsp", "unit test")
                self.assertEqual(rc, 0, err)
                _write_file(sub_dir, f"docs/tdq/plan/{slug}.md", content)
                rc, _, err = run_state_cli(
                    sub_dir, "approve", "quick", "--by", "duyet nhanh", "--bo-qua-archify", "test"  # i18n-allow
                )
                self.assertEqual(rc, 1, err)
                self.assertIn("R15", err)
                self.assertFalse(read_state(sub_dir)["quick_approved"])

    def test_approve_quick_with_valid_r15_compact_succeeds(self):
        slug = "2026-11-20-0600-quick-valid"
        rc, _, err = run_state_cli(self.cwd, "init", slug, "quick", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        _write_file(self.cwd, f"docs/tdq/plan/{slug}.md", _valid_quick_plan())
        rc, _, err = run_state_cli(
            self.cwd, "approve", "quick", "--by", "duyet nhanh", "--bo-qua-archify", "test"  # i18n-allow
        )
        self.assertEqual(rc, 0, err)
        self.assertTrue(read_state(self.cwd)["quick_approved"])

    def test_legacy_pre_cutoff_minimal_plan_passes_set_and_approve_plan(self):
        slug = "2026-08-19-0900-legacy-eval"
        plan_rel = self._setup_full_with_spec(slug)
        _write_file(
            self.cwd,
            plan_rel,
            "# PLAN — Legacy Eval\n\nNgày: 2026-08-19 · Lane: full\n\n"  # i18n-allow
            "- [ ] **T1.1** (e5m) Minimal task — Test: `pytest`\n"
            "  - Chạm: `src/app.py`\n",  # i18n-allow
        )
        rc, _, err = run_state_cli(self.cwd, "set", "phase=plan", f"plan_file={plan_rel}")
        self.assertEqual(rc, 0, err)
        rc, _, err = run_state_cli(
            self.cwd, "approve", "plan", "--mode", "main", "--by", "approve plan"
        )
        self.assertEqual(rc, 0, err)
        self.assertTrue(read_state(self.cwd)["plan_approved"])

    def test_tdq_log_0_mutes_warning_but_still_blocks_exit_1(self):
        slug = "2026-11-20-0700-log-mute"
        rc, _, err = run_state_cli(self.cwd, "init", slug, "full", "--bo-qua-lsp", "unit test")
        self.assertEqual(rc, 0, err)
        plan_rel = f"docs/tdq/plan/{slug}.md"
        _write_file(
            self.cwd,
            plan_rel,
            "# PLAN — Bad\n\nNgày: 2026-11-20 · Lane: full\n\n"  # i18n-allow
            "- [ ] **T1.1** (e5m) Bad — Test: `pytest`\n  - Chạm: `src/app.py`\n  - Logic: TBD\n",  # i18n-allow
        )
        old_log = os.environ.get("TDQ_LOG")
        os.environ["TDQ_LOG"] = "0"
        try:
            rc, _, err = run_state_cli(self.cwd, "set", f"plan_file={plan_rel}")
        finally:
            if old_log is None:
                os.environ.pop("TDQ_LOG", None)
            else:
                os.environ["TDQ_LOG"] = old_log
        self.assertEqual(rc, 1)
        self.assertIn("R15", err)
        self.assertNotRegex(err, self.ISO_RE)

    def test_package_import_and_missing_doc_lint_fail_open(self):
        pkg_mod = importlib.import_module("scripts.tdq_state")
        self.assertTrue(hasattr(pkg_mod, "_kiem_r15_plan"))
        slug = "2026-11-20-0800-pkg"
        plan_abs = _write_file(
            self.cwd,
            f"docs/tdq/plan/{slug}.md",
            _valid_full_plan(slug).replace("assert run({})['ok'] is True", "assert True"),
        )
        buf = io.StringIO()
        with contextlib.redirect_stderr(buf), self.assertRaises(SystemExit) as ctx:
            pkg_mod._kiem_r15_plan(self.cwd, plan_abs, "full")
        self.assertEqual(ctx.exception.code, 1)
        self.assertIn("R15", buf.getvalue())
        self.assertIn("ANTI-2", buf.getvalue())
        with mock.patch.object(pkg_mod, "_import_doc_lint", return_value=None):
            pkg_mod._kiem_r15_plan(self.cwd, plan_abs, "full")


class TestEvalReTick(unittest.TestCase):
    def test_re_tick_matches_all_task_marks_and_ids(self):
        samples = [
            ("- [ ] **T1** first", (" ", "T1")),
            ("- [>] **T2.1a** variant", (">", "T2.1a")),
            ("- [~] **QC1.1** qc task", ("~", "QC1.1")),
            ("- [x] **T1.4** done", ("x", "T1.4")),
            ("- [ ] **QC2** bare qc", (" ", "QC2")),
        ]
        for line, expected in samples:
            with self.subTest(line=line):
                m = tdq_eval.RE_TICK.search(line)
                self.assertIsNotNone(m, f"RE_TICK failed to match {line!r}")
                self.assertEqual((m.group(1), m.group(2)), expected)

    def test_chuyen_tick_tracks_qc_and_variant_ids(self):
        phien = {
            "goi": [
                {
                    "ten": "Edit",
                    "file": "docs/tdq/plan/p.md",
                    "input": {"new_string": "- [~] **QC1.1** fix"},
                },
                {
                    "ten": "Edit",
                    "file": "docs/tdq/plan/p.md",
                    "input": {"new_string": "- [x] **QC1.1** fix"},
                },
                {
                    "ten": "Edit",
                    "file": "docs/tdq/plan/p.md",
                    "input": {"new_string": "- [>] **T2.1a** split"},
                },
            ]
        }
        self.assertEqual(
            tdq_eval._chuyen_tick(phien),
            [(0, "QC1.1", "~"), (1, "QC1.1", "x"), (2, "T2.1a", ">")],
        )


class TestReportLedgerConeAndSpe6Gate(unittest.TestCase):
    """T3.1 (§1c#M7): cone_diff_sha256 for M<k>, strict global for Q<n>, fail-closed .git diff."""

    def setUp(self):
        import shutil
        import subprocess

        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = self.tmp.name
        self._shutil = shutil
        self._subp = subprocess
        _write_file(self.cwd, "Cargo.toml", '[package]\nname = "demo"\nversion = "0.1.0"\n')
        _write_file(self.cwd, "src/m1.py", "def f1():\n    return 1\n")
        _write_file(self.cwd, "src/m2.py", "def f2():\n    return 2\n")
        self._git("init", "-b", "main")
        self._git("config", "user.email", "t@example.com")
        self._git("config", "user.name", "Test")
        self._git("add", "-A")
        self._git("commit", "-m", "base")

    def _git(self, *args: str) -> None:
        self._subp.run(["git", "-C", self.cwd, *args], check=True, capture_output=True, encoding="utf-8", text=True)

    def _run_py_state(self, *args: str, tdq_log: str = "0") -> tuple[int, str, str]:
        env = {**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": tdq_log, "TDQ_PROJECT_DIR": self.cwd}
        proc = self._subp.run(
            [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_state.py"), *args],
            cwd=self.cwd,
            capture_output=True,
            encoding="utf-8",
            text=True,
            env=env,
            timeout=30,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

    def _seed_ledger_workspace(self) -> tuple[str, str]:
        import json
        import tdq_verify

        slug = "2026-12-15-0330-cone-gate"
        plan_rel = f"docs/tdq/plan/{slug}.md"
        plan_md = "\n".join([
            f"# PLAN — {slug}",
            "",
            "Mode thực thi: main",  # i18n-allow
            "",
            "## P1 — Slices",
            "- [x] **T1.1** Slice M1 — Test: `echo m1`",
            "  - Req: `§1c#M1`",
            "  - Chạm: `src/m1.py`",  # i18n-allow
            "- [x] **T1.2** Slice M2 — Test: `echo m2`",
            "  - Req: `§1c#M2`",
            "  - Chạm: `src/m2.py`, `Cargo.toml`",  # i18n-allow
            "",
            "## Definition of Done",
            "- [ ] Q1 Global check — `echo q1`",
            "",
        ])
        plan_abs = _write_file(self.cwd, plan_rel, plan_md)
        plan_sha = tdq_state.canonical_plan_sha256(plan_abs)
        lpath, core_sha = tdq_verify.mint_spec_ledger(self.cwd, slug, plan_rel, plan_sha)
        _write_file(self.cwd, f"docs/tdq/qc/{slug}.md", "# QC\nPASS\n")
        st = tdq_state.default_state()
        st.update({
            "active_request": slug,
            "lane": "full",
            "work_kind": "build",
            "phase": "qc",
            "spec_approved": True,
            "plan_approved": True,
            "implement_mode": "main",
            "plan_file": plan_rel,
            "plan_sha256": plan_sha,
            "plan_descriptor": {"spec_ledger_sha256": core_sha, "canonical_hash_version": 2},
        })
        _write_file(self.cwd, "docs/tdq/state.json", json.dumps(st, indent=2))
        return slug, str(lpath)

    def test_m2_edit_keeps_m1_cone_valid_invalidates_m2_and_q1_and_hub_invalidates_all(self):
        import json
        import tdq_verify

        _, lpath = self._seed_ledger_workspace()
        snap0 = tdq_verify.capture_worktree_diff_snapshot(self.cwd)
        self.assertIsNotNone(snap0)
        head = snap0["git_head"]
        c_m1 = tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/m1.py"], snap0)
        c_m2 = tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/m2.py"], snap0)
        g0 = snap0["global_diff_sha256"]

        def _write_receipts(r_m1: dict, r_m2: dict, r_q1: dict) -> None:
            ledger = json.loads(open(lpath, encoding="utf-8").read())
            mapping = {"M1": r_m1, "M2": r_m2, "Q1": r_q1}
            for e in ledger["entries"]:
                e["receipt"] = mapping[e["id"]]
            open(lpath, "w", encoding="utf-8").write(json.dumps(ledger, indent=2))

        _write_receipts(
            {"exit": 0, "output_sha256": "aaa", "git_head": head, "cone_diff_sha256": c_m1},
            {"exit": 0, "output_sha256": "bbb", "git_head": head, "cone_diff_sha256": c_m2},
            {"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": g0},
        )
        rc, _, err = self._run_py_state("set", "phase=report")
        self.assertEqual(rc, 0, err)
        self.assertEqual(err, "")

        # Edit M2's file only -> M1 stays valid, M2 & Q1 invalidate!
        self._run_py_state("set", "phase=qc")
        _write_file(self.cwd, "src/m2.py", "def f2():\n    return 22\n")
        rc_edit, _, err_edit = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_edit, 1)
        self.assertIn("M2", err_edit)
        self.assertIn("Q1", err_edit)
        self.assertNotIn("M1", err_edit)

        # Re-verify M2 & Q1 ONLY (keep M1's original clean cone receipt!) -> report passes!
        snap1 = tdq_verify.capture_worktree_diff_snapshot(self.cwd)
        c_m2_new = tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/m2.py"], snap1)
        _write_receipts(
            {"exit": 0, "output_sha256": "aaa", "git_head": head, "cone_diff_sha256": c_m1},
            {"exit": 0, "output_sha256": "bbb", "git_head": head, "cone_diff_sha256": c_m2_new},
            {"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": snap1["global_diff_sha256"]},
        )
        rc_ok, _, err_ok = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_ok, 0, err_ok)

        # Edit CORE_HUB_FILES (Cargo.toml) -> invalidates ALL M1, M2, and Q1!
        self._run_py_state("set", "phase=qc")
        _write_file(self.cwd, "Cargo.toml", '[package]\nname = "demo"\nversion = "0.2.0"\n')
        rc_hub, _, err_hub = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_hub, 1)
        for eid in ("M1", "M2", "Q1"):
            self.assertIn(eid, err_hub)

    def test_q_cone_forbidden_legacy_m_allowed_and_missing_git_diff_fails_closed(self):
        import json
        import tdq_verify

        _, lpath = self._seed_ledger_workspace()
        snap = tdq_verify.capture_worktree_diff_snapshot(self.cwd)
        head = snap["git_head"]
        g0 = snap["global_diff_sha256"]

        def _set_all(rec_by_id: dict) -> None:
            ledger = json.loads(open(lpath, encoding="utf-8").read())
            for e in ledger["entries"]:
                e["receipt"] = rec_by_id[e["id"]]
            open(lpath, "w", encoding="utf-8").write(json.dumps(ledger, indent=2))

        # 1. Legacy M1/M2 carrying only worktree_diff_sha256 passes against global_diff_sha256
        _set_all({
            "M1": {"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": g0},
            "M2": {"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": g0},
            "Q1": {"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": g0},
        })
        rc_leg, _, err_leg = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_leg, 0, err_leg)

        # 2. Q1 with cone_diff_sha256 (alone OR alongside worktree_diff_sha256) ALWAYS rejected!
        self._run_py_state("set", "phase=qc")
        for q_rec in (
            {"exit": 0, "output_sha256": "ccc", "git_head": head, "cone_diff_sha256": g0},
            {"exit": 0, "output_sha256": "ccc", "git_head": head, "worktree_diff_sha256": g0, "cone_diff_sha256": g0},
        ):
            _set_all({
                "M1": {"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": g0},
                "M2": {"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": g0},
                "Q1": q_rec,
            })
            rc_q, _, err_q = self._run_py_state("set", "phase=report")
            self.assertEqual(rc_q, 1)
            self.assertIn("Q1", err_q)

        # 3. Missing worktree_diff_sha256 on Q1 inside .git is rejected!
        _set_all({
            "M1": {"exit": 0, "output_sha256": "aaa", "git_head": head, "worktree_diff_sha256": g0},
            "M2": {"exit": 0, "output_sha256": "bbb", "git_head": head, "worktree_diff_sha256": g0},
            "Q1": {"exit": 0, "output_sha256": "ccc", "git_head": head},
        })
        rc_missing_diff, _, err_missing_diff = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_missing_diff, 1)
        self.assertIn("Q1", err_missing_diff)

        # 4. Corrupt .git fails closed even when receipts exist!
        self._shutil.rmtree(os.path.join(self.cwd, ".git"))
        os.makedirs(os.path.join(self.cwd, ".git"), exist_ok=True)
        _set_all({
            "M1": {"exit": 0, "output_sha256": "aaa", "git_head": head},
            "M2": {"exit": 0, "output_sha256": "bbb", "git_head": head},
            "Q1": {"exit": 0, "output_sha256": "ccc", "git_head": head},
        })
        rc_corrupt, _, err_corrupt = self._run_py_state("set", "phase=report", tdq_log="0")
        self.assertEqual(rc_corrupt, 1)
        self.assertIn("fail-closed", err_corrupt.lower())
        self.assertNotRegex(err_corrupt, r"\[\d{4}-\d{2}-\d{2}T")

    def test_2lane_scope_warnings_jsonl_hub_block_and_4guard_waiver_report_gate(self):
        import json
        import tdq_state_gates
        import tdq_verify

        # 1. Clean .log + undeclared tests/*.py emit 9-key scope-warnings.jsonl without blocking phase=qc, schema_version=6
        slug, lpath = self._seed_ledger_workspace()
        Path = __import__("pathlib").Path
        Path(self.cwd, "docs", "tdq", "logs").mkdir(parents=True, exist_ok=True)
        Path(self.cwd, "docs", "tdq", "logs", "qc.log").write_text("INFO qc ok\n", encoding="utf-8")
        Path(self.cwd, "tests").mkdir(exist_ok=True)
        Path(self.cwd, "tests", "test_extra.py").write_text("assert True\n", encoding="utf-8")
        snap = tdq_verify.capture_worktree_diff_snapshot(self.cwd)
        head, g0 = snap["git_head"], snap["global_diff_sha256"]
        ledger = json.loads(open(lpath, encoding="utf-8").read())
        for e in ledger["entries"]:
            e["receipt"] = {"exit": 0, "output_sha256": "ok", "git_head": head, "worktree_diff_sha256": g0}
        open(lpath, "w", encoding="utf-8").write(json.dumps(ledger, indent=2))
        rc_qc, _, err_qc = self._run_py_state("set", "phase=qc")
        self.assertEqual(rc_qc, 0, err_qc)
        warn_file = Path(self.cwd, "docs", "tdq", "artifacts", slug, "scope-warnings.jsonl")
        self.assertTrue(warn_file.is_file(), "expected scope-warnings.jsonl written")
        rec0 = json.loads(warn_file.read_text(encoding="utf-8").splitlines()[0])
        self.assertEqual(
            set(rec0.keys()),
            {"ts", "phase", "req_id", "tier", "subrule", "path", "rule_id", "blocking", "message"},
        )
        self.assertFalse(rec0["blocking"])
        st_now = json.loads(Path(self.cwd, "docs", "tdq", "state.json").read_text(encoding="utf-8"))
        self.assertEqual(st_now["schema_version"], 6)

        # 2. Undeclared CORE_HUB_FILES edit blocks with hub-backup hint
        Path(self.cwd, "scripts").mkdir(exist_ok=True)
        Path(self.cwd, "scripts", "tdq_verify.py").write_text("# hub touch\n", encoding="utf-8")
        rc_hub, _, err_hub = self._run_py_state("set", "phase=report")
        self.assertEqual(rc_hub, 1)
        self.assertIn("hub-backup", err_hub)

        # 3. 4-guard check_report_ledger_gate handles non-git snap=None and rejects wrong waiver_kind
        import tempfile
        with tempfile.TemporaryDirectory() as ng:
            slug = "2026-12-15-9991-nongit"
            plan_rel = f"docs/tdq/plan/{slug}.md"
            Path(ng, "docs/tdq/plan").mkdir(parents=True)
            plan_txt = "- [x] **T1.1** A — Test: `pytest tests/a.py`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `pytest tests/fb.py`\n"
            Path(ng, plan_rel).write_text(plan_txt, encoding="utf-8")
            Path(ng, "src").mkdir(exist_ok=True)
            Path(ng, "src/a.py").write_text("x=1\n", encoding="utf-8")
            import tdq_state_gates as gmod
            psha = gmod.canonical_plan_sha256(ng + "/" + plan_rel)
            _, csha = tdq_verify.mint_spec_ledger(ng, slug, plan_rel, psha)
            lp = tdq_verify.spec_ledger_path(ng, slug)
            lg = json.loads(lp.read_text(encoding="utf-8"))
            fb_sha = lg["entries"][0]["fallback_cmd_sha256"]
            lg["entries"][0]["fallback_receipt"] = {
                "exit": 0, "output_sha256": "aaa", "cmd_sha256": fb_sha, "waiver_id": 1, "git_head": "",
            }
            lp.write_text(json.dumps(lg, indent=2), encoding="utf-8")
            st_ng = {
                "schema_version": 6, "active_request": slug, "lane": "full", "work_kind": "build",
                "plan_approved": True, "plan_file": plan_rel, "plan_sha256": psha,
                "plan_descriptor": {"spec_ledger_sha256": csha},
                "lech_spec": [{"id": 1, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"}],
            }
            tdq_state_gates._check_report_ledger_gate(ng, st_ng)
            # Wrong waiver_kind hub_scope must be rejected
            st_ng["lech_spec"][0]["waiver_kind"] = "hub_scope"
            with self.assertRaises(SystemExit):
                tdq_state_gates._check_report_ledger_gate(ng, st_ng)

    def test_qc21_asterisk_bullet_and_null_waiver_rejected(self):
        import json
        import tempfile
        from pathlib import Path
        import tdq_state_gates
        import tdq_state_render
        import tdq_verify

        plan_txt = "* [x] **T1.1** A — Test: `pytest tests/a.py`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `pytest tests/fb.py`\n\n## Definition of Done\n* [ ] Q1 DoD check\n"
        plan_ticked = "* [x] **T1.1** A — Test: `pytest tests/a.py`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `pytest tests/fb.py`\n\n## Definition of Done\n* [x] Q1 DoD check\n"
        self.assertEqual(tdq_state_gates.canonical_plan_sha256_text(plan_txt), tdq_state_gates.canonical_plan_sha256_text(plan_ticked))
        self.assertEqual(tdq_state_render._count_plan_tasks(plan_txt), (1, 1, 0, []))
        self.assertIn("1/1", tdq_state_render.format_plan_tick_progress_note(plan_txt.replace("* [x] **T1.1**", "* [ ] **T1.1**"), plan_txt, "vi") or "")

        with tempfile.TemporaryDirectory() as ng:
            slug = "2026-12-15-9990-qc21null"
            plan_rel = f"docs/tdq/plan/{slug}.md"
            Path(ng, "docs/tdq/plan").mkdir(parents=True)
            Path(ng, plan_rel).write_text(plan_txt, encoding="utf-8")
            Path(ng, "src").mkdir(exist_ok=True)
            Path(ng, "src/a.py").write_text("x=1\n", encoding="utf-8")
            psha = tdq_state_gates.canonical_plan_sha256(ng + "/" + plan_rel)
            _, csha = tdq_verify.mint_spec_ledger(ng, slug, plan_rel, psha)
            lp = tdq_verify.spec_ledger_path(ng, slug)
            lg = json.loads(lp.read_text(encoding="utf-8"))
            fb_sha = lg["entries"][0]["fallback_cmd_sha256"]
            lg["entries"][0]["fallback_receipt"] = {"exit": 0, "output_sha256": "aaa", "cmd_sha256": fb_sha, "waiver_id": None, "git_head": ""}
            lp.write_text(json.dumps(lg, indent=2), encoding="utf-8")
            st_ng = {
                "schema_version": 6, "active_request": slug, "lane": "full", "work_kind": "build",
                "plan_approved": True, "plan_file": plan_rel, "plan_sha256": psha,
                "plan_descriptor": {"spec_ledger_sha256": csha},
                "lech_spec": [{"id": None, "kind": "metric", "q": "M1", "ledger_entry_id": "M1", "waiver_kind": "threshold_delta", "trang_thai": "duyet"}],
            }
            Path(ng, "docs/tdq/state.json").write_text(json.dumps(st_ng), encoding="utf-8")
            Path(ng, plan_rel).write_text(plan_ticked, encoding="utf-8")
            dod_st = tdq_state_render.dod_tick_state(ng)
            self.assertEqual((dod_st["total"], dod_st["done"], dod_st["all_done"]), (1, 1, True))
            with self.assertRaises(SystemExit):
                tdq_state_gates._check_report_ledger_gate(ng, st_ng)
            self.assertIsNone(tdq_verify._find_approved_waiver_id(Path(ng), "M1", "None")[0])
            self.assertIsNone(tdq_verify._find_approved_waiver_id(Path(ng), "M1", "")[0])
            for bad_id, s_id in (([], "[]"), ({}, "{}"), (1.5, "1.5"), (True, "True"), (None, "None")):
                self.assertFalse(tdq_state_gates._waiver_ids_match(bad_id, s_id))
                self.assertFalse(tdq_state_gates._waiver_ids_match(bad_id, bad_id))
                entry_bad = dict(lg["entries"][0], fallback_receipt={"exit": 0, "output_sha256": "a", "cmd_sha256": fb_sha, "waiver_id": bad_id, "git_head": ""})
                self.assertFalse(tdq_verify._is_waiver_receipt_fresh(entry_bad, fb_sha, s_id, False, "none", False, "", False, ""))
            self.assertTrue(tdq_state_gates._waiver_ids_match(1, "1"))


if __name__ == "__main__":
    unittest.main()
