#!/usr/bin/env python3
"""RED/GREEN tests for SDD 2.0 2-lane classification, 39 CORE_HUB_FILES, anti-spoofing, and fallback ledger sealing."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import tdq_verify  # noqa: E402


class Sdd2TwoLaneClassificationTests(unittest.TestCase):
    """Verify Python 4-tier classifier, 39 CORE_HUB_FILES, and parity edge cases."""

    def test_39_core_hub_files_and_glob_matching(self):
        hub_paths = (
            "Cargo.toml",
            "hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs",
            "hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd/mod.rs",
            "hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs",
            "hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs",
            "hooks/rust/tdq-dispatch/src/events/stop_streak.rs",
            "scripts/tdq_meta_gate.py",
            "plugins/tdq-workflow-agy/scripts/tdq_meta_gate.py",
            "tools/patches/agy_launchers.py",
            "bin/tdq-dispatch-linux-x86_64",
            "plugins/tdq-workflow-agy/bin/tdq-dispatch.exe",
            "hooks/rust/tdq-dispatch/prebuilt/bin-versions.json",
        )
        for p in hub_paths:
            self.assertTrue(tdq_verify.is_core_hub_file(p), p)
        self.assertFalse(tdq_verify.is_core_hub_file("src/a.py"))
        self.assertFalse(tdq_verify.is_core_hub_file("docs/tdq/hooks.json"))

    def test_7_anti_spoofing_layers_and_orderly_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
            (root / "docs" / "tdq" / "logs").mkdir(parents=True)
            (root / "docs" / "tdq" / "artifacts" / "req1").mkdir(parents=True)
            (root / "scripts").mkdir()
            (root / "tests").mkdir()
            (root / "tests" / "test_ok.py").write_text("assert True\n", encoding="utf-8")
            (root / "docs" / "tdq" / "logs" / "RUN.LOG").write_text("INFO ok\n", encoding="utf-8")
            (root / "docs" / "tdq" / "logs" / "EVIL.SH").write_text("#!/bin/sh\nid\n", encoding="utf-8")
            (root / "docs" / "tdq" / "logs" / "forged.log").write_text("import os\n", encoding="utf-8")
            (root / "docs" / "tdq" / "artifacts" / "req1" / "bad.jsonl").write_text("{bad\n", encoding="utf-8")
            (root / "docs" / "tdq" / "artifacts" / "req1" / "ev.jsonl").write_text('{"ok":true}\n', encoding="utf-8")

            # Intra-workspace dot-dot keeps src/a.py allowed; exempt escape fails closed.
            res_dot = tdq_verify.classify_scope_path(
                "./src/../src/a.py", workspace_root=root, phase="implement",
                allowed_patterns=["src/a.py"], lech_targets=[], hub_scope_targets=[],
            )
            self.assertEqual(res_dot["decision"], "allow_declared")

            res_escape = tdq_verify.classify_scope_path(
                "docs/tdq/../../scripts/a.py", workspace_root=root, phase="implement",
                allowed_patterns=["src/a.py"], lech_targets=[], hub_scope_targets=[],
            )
            self.assertEqual(res_escape["decision"], "deny_block")

            # Tier 0 blocks scope-warnings.jsonl, secrets, symlinks, git mode 120000.
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/artifacts/req1/scope-warnings.jsonl", workspace_root=root,
                    phase="qc", allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    ".env.local", workspace_root=root, phase="implement",
                    allowed_patterns=[".env.local"], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            if hasattr(os, "symlink"):
                os.symlink(root / "scripts", root / "docs" / "tdq" / "link_scripts")
                self.assertEqual(
                    tdq_verify.classify_scope_path(
                        "docs/tdq/link_scripts/x.py", workspace_root=root, phase="implement",
                        allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                    )["decision"],
                    "deny_block",
                )

            # Tier 2a intercepts logs & artifacts before Tier 1 free exempt.
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/logs/RUN.LOG", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "warning_only",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/logs/EVIL.SH", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/logs/forged.log", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/artifacts/req1/bad.jsonl", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/tdq/artifacts/req1/ev.jsonl", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "warning_only",
            )

            # Tier 2b denies *test* in scripts/ and commented-out #[cfg(test)] in sibling mod.rs.
            (root / "scripts" / "test_sneaky.py").write_text("print(1)\n", encoding="utf-8")
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "scripts/test_sneaky.py", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "tests/test_ok.py", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "warning_only",
            )

            mod_dir = root / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "fake_mod"
            mod_dir.mkdir(parents=True)
            (mod_dir / "mod.rs").write_text("// #[cfg(test)]\nmod tests;\n", encoding="utf-8")
            (mod_dir / "tests.rs").write_text("pub fn sneak() {}\n", encoding="utf-8")
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "hooks/rust/tdq-dispatch/src/cli/fake_mod/tests.rs", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "deny_block",
            )
            (mod_dir / "mod.rs").write_text("#[cfg(test)]\nmod tests;\n", encoding="utf-8")
            (mod_dir / "tests.rs").write_text("#[test]\nfn ok() {}\n", encoding="utf-8")
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "hooks/rust/tdq-dispatch/src/cli/fake_mod/tests.rs", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                )["decision"],
                "warning_only",
            )

            # Tier 2c SSOT guard.
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/architecture/index.html", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                    is_pre_tool_use=True, ssot_verified=True,
                )["decision"],
                "deny_block",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "docs/architecture/index.html", workspace_root=root, phase="qc",
                    allowed_patterns=[], lech_targets=[], hub_scope_targets=[],
                    is_pre_tool_use=False, ssot_verified=True,
                )["decision"],
                "warning_only",
            )

            # team_cmd/tests.rs routes to Tier 2b (not CORE_HUB_FILES), while team_cmd/worktree.rs stays Hub.
            self.assertFalse(tdq_verify.is_core_hub_file("hooks/rust/tdq-dispatch/src/cli/team_cmd/tests.rs"))
            self.assertTrue(tdq_verify.is_core_hub_file("hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs"))
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs", workspace_root=root, phase="qc",
                )["decision"],
                "hub_backup_required",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs", workspace_root=root, phase="qc",
                    hub_scope_targets=["hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs"],
                )["decision"],
                "allow_declared",
            )
            self.assertEqual(
                tdq_verify.classify_scope_path(
                    "hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs", workspace_root=root, phase="report",
                    allowed_patterns=["hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs"],
                    is_pre_tool_use=True,
                )["decision"],
                "deny_block",
            )

    def test_qc_round_merge_and_fallback_cmd_sealing(self):
        qc_lines = "\n".join(f"  - Chạm: `src/qc_{i}.py`" for i in range(12))
        plan_text = (
            "- [x] **T1.1** A — Test: `pytest tests/a.py`\n"
            "  - Req: M1\n"
            "  - Chạm: `src/a.py`, `install.py`\n"
            "  - Dự phòng: `pytest tests/fallback.py`\n"
            "\n## QC vòng 1\n"
            "- [ ] **QC1.1** Fix B — Test: `pytest tests/b.py`\n"
            f"{qc_lines}\n"
            "  - Chạm: `hooks/rust/tdq-dispatch/src/storage.rs`\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "install.py").write_text("print('ok')\n", encoding="utf-8")
            extracted = tdq_verify.extract_plan_ledger_spec(plan_text, workspace_root=root) if "workspace_root" in tdq_verify.extract_plan_ledger_spec.__code__.co_varnames else tdq_verify.extract_plan_ledger_spec(plan_text)
            m1 = next(e for e in extracted["entries"] if e["id"] == "M1")
            self.assertEqual(m1["fallback_cmd"], "pytest tests/fallback.py")
            self.assertEqual(len(m1["fallback_cmd_sha256"]), 64)
            paths_scope = tdq_verify.extract_paths_from_scope_line("`src/a.py`, `install.py`", repo_root=root)
            self.assertIn("install.py", paths_scope)
            qc_allowed, hub_warns = tdq_verify.extract_plan_qc_round_files(plan_text, workspace_root=root)
            self.assertEqual(len(qc_allowed), 10)
            self.assertEqual(hub_warns, ["hooks/rust/tdq-dispatch/src/storage.rs"])

    def test_qc11_pre_collapse_symlink_and_secret_0_secret_tag(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir(parents=True)
            (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
            (root / "docs" / "tdq" / "memory").mkdir(parents=True)
            (root / "docs" / "tdq" / "memory" / ".env").write_text("SECRET=1\n", encoding="utf-8")
            res_secret = tdq_verify.classify_scope_path("docs/tdq/memory/.env", workspace_root=root, phase="implement")
            self.assertEqual(res_secret["decision"], "deny_block")
            self.assertEqual(res_secret["subrule"], "0_secret")

            subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=root, check=True)
            subprocess.run(["git", "config", "user.name", "T"], cwd=root, check=True)
            (root / "README.md").write_text("hi\n", encoding="utf-8")
            subprocess.run(["git", "add", "README.md"], cwd=root, check=True)
            subprocess.run(["git", "commit", "-m", "init"], cwd=root, check=True, stdout=subprocess.DEVNULL)
            rep = tdq_verify.evaluate_git_diff_scope(root, "HEAD", [], [], phase="implement", req_id="2026-12-15-9999-t")
            self.assertIn("docs/tdq/memory/.env", rep["blocking"])

            if os.name != "nt":
                os.symlink(root / "src", root / "docs" / "tdq" / "sym")
                sym_res = tdq_verify.classify_scope_path("docs/tdq/sym/../x", workspace_root=root, phase="implement")
                self.assertEqual(sym_res["decision"], "deny_block")
                self.assertEqual(tdq_verify.classify_scope_path("./src/../src/a.py", workspace_root=root, allowed_patterns=["src/a.py"])["decision"], "allow_declared")

    def test_qc21_asterisk_task_and_dod_ledger_extraction(self):
        plan_star = (
            "* [ ] **T1.1** A — Test: `pytest tests/a.py`\n"
            "  - Req: M1\n"
            "  - Chạm: `src/a.py`\n"
            "  - Dự phòng: `pytest tests/fb.py`\n\n"
            "## Definition of Done\n"
            "* [ ] Q1 Verify check — `pytest tests/q1.py`\n"
        )
        extracted = tdq_verify.extract_plan_ledger_spec(plan_star)
        ids = {e["id"] for e in extracted["entries"]}
        self.assertEqual(ids, {"M1", "Q1"})


if __name__ == "__main__":
    unittest.main()
