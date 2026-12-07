#!/usr/bin/env python3
"""Tests for T1.1: protected operations parser, allowlist validator, and verify_plan wiring."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
SCRIPTS_DIR = os.path.join(ROOT_DIR, "scripts")
PLUGIN_SCRIPT = os.path.join(ROOT_DIR, "plugins", "tdq-workflow-agy", "scripts", "tdq_plan_scaffold.py")
ROOT_SCRIPT = os.path.join(SCRIPTS_DIR, "tdq_plan_scaffold.py")

for _p in (TESTS_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import tdq_plan_scaffold as scaffold  # noqa: E402
import tdq_ten_lenh  # noqa: E402


def _write(root: str, rel_path: str, content: str) -> str:
    full = os.path.join(root, rel_path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as fh:
        fh.write(content)
    return full


def _run_verify_cli(cwd: str, plan_path: str, tdq_log: str = "0"):
    env = dict(os.environ)
    env["TDQ_PROJECT_DIR"] = cwd
    env["TDQ_RUST_CLI"] = "0"
    env["TDQ_LOG"] = tdq_log
    proc = tdq_ten_lenh.chay_subprocess(
        [sys.executable, "-B", ROOT_SCRIPT, "--verify-plan", plan_path, "--root", cwd],
        cwd=cwd,
        env=env,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        text=True,
        timeout=60,
    )
    return proc.returncode, proc.stdout, proc.stderr


class TestValidateProtectedOpKey(unittest.TestCase):
    """Closed allowlist validation for Git and MCP protected operation keys."""

    def test_accepts_five_exact_git_keys(self):
        for key in (
            "git:worktree-clean",
            "git:worktree-reset",
            "git:repo-clean",
            "git:repo-reset",
            "git:push",
        ):
            self.assertIsNone(scaffold.validate_protected_op_key(key), key)

    def test_accepts_valid_mcp_server_and_tool_keys(self):
        for key in (
            "mcp:github",
            "mcp:github::create_issue",
            "mcp:my-server.v1_2",
            "mcp:server0::tool.1-2_3",
            "mcp:salesforce",
        ):
            self.assertIsNone(scaffold.validate_protected_op_key(key), key)

    def test_rejects_wildcards_special_chars_and_tier1_terms(self):
        rejected = (
            "",
            "git:commit",
            "git:checkout",
            "bash:rm",
            "mcp:all",
            "mcp:any",
            "mcp:all::create",
            "mcp:github::all",
            "mcp:github::any",
            "mcp:github*",
            "mcp:github::*",
            "mcp:github?",
            "mcp:github/tool",
            "mcp:github\\tool",
            "mcp:foo bar",
            "mcp:github\n",
            "mcp:.hidden",
            "mcp:-dash",
            "mcp:_under",
            "mcp:a::b::c",
            "mcp::tool",
            "mcp:server:",
            "force",
            "git:push --force",
            "git:force-push",
            "co-author",
            "co_author",
            "delete-main",
            "delete-branch",
            "curl",
            "bash:curl",
            "mcp:curl",
            "mcp:github::force_push",
        )
        for key in rejected:
            err = scaffold.validate_protected_op_key(key)
            self.assertIsInstance(err, str, f"Expected rejection for {key!r}")
            self.assertTrue(len(err) > 0)


class TestParseProtectedOpsSection(unittest.TestCase):
    """Section extraction, delimiters, ignore rules, deduplication, and SHA-256."""

    def test_absent_section_and_empty_indicators_return_empty_no_errors(self):
        self.assertEqual(scaffold.parse_protected_ops_section("# Plan\n## P1 — core\n"), ([], None, []))
        for empty_body in (
            "Không có",
            "(không có)",
            "none",
            "(NONE)",
            "- Không có",
            "* (none)",
            "<!-- - git:push — commented -->",
            "```\n- bad_inside_fence — should be ignored\n```",
            "~~~\n- git:push --force — ignored\n~~~",
        ):
            doc = f"# Plan\n## Protected Operations\n{empty_body}\n## P1 — core\n"
            ops, sha, errs = scaffold.parse_protected_ops_section(doc)
            self.assertEqual((ops, sha, errs), ([], None, []), empty_body)

    def test_parses_bilingual_headings_delimiters_dedup_and_exact_sha256(self):
        doc = "\n".join([
            "# PLAN",
            "```markdown",
            "## Protected Operations",
            "- bash:curl — inside fence must not trigger section",
            "```",
            "<!-- ## Protected Operations -->",
            "## Quyền lệnh bảo vệ (Pre-approved)",  # i18n-allow
            "<!--",
            "- git:repo-reset — inside multiline html comment",
            "-->",
            "- `GIT:PUSH` — Push   release\ttag: v1.0 - rc1",
            "* `mcp:github::create_issue`: Open tracking issue <!-- inline note -->",
            "- git:worktree-clean - Clean stale worktree",
            "- `mcp:postgres`–Run migration check",
            "- git:push — Duplicate key with different reason",
            "```",
            "- invalid_in_fence — ignored",
            "## Fake Heading Inside Fence",
            "```",
            "- git:repo-clean—Clean untracked artifacts",
            "## P1 — core",
            "- not_in_section — ignored",
        ])
        ops, sha, errs = scaffold.parse_protected_ops_section(doc)
        self.assertEqual(errs, [])
        self.assertEqual(
            ops,
            ["git:push", "mcp:github::create_issue", "git:worktree-clean", "mcp:postgres", "git:repo-clean"],
        )
        expected_canonical = "\n".join([
            "git:push | Push release tag: v1.0 - rc1",
            "mcp:github::create_issue | Open tracking issue",
            "git:worktree-clean | Clean stale worktree",
            "mcp:postgres | Run migration check",
            "git:repo-clean | Clean untracked artifacts",
        ])
        expected_sha = hashlib.sha256(expected_canonical.encode("utf-8")).hexdigest()
        self.assertEqual(sha, expected_sha)
        self.assertEqual(len(sha), 64)

    def test_collects_all_errors_and_clears_ops_and_sha(self):
        doc = "\n".join([
            "## Protected Operations",
            "- git:push — Valid first entry",
            "git:repo-clean — Missing bullet prefix",
            "- git:worktree-clean",
            "- git:repo-reset — ok",
            "- git:push --force — Force push disallowed",
            "- mcp:all — Wildcard server disallowed",
        ])
        ops, sha, errs = scaffold.parse_protected_ops_section(doc)
        self.assertEqual(ops, [])
        self.assertIsNone(sha)
        self.assertEqual(len(errs), 5, errs)


class TestVerifyPlanProtectedOps(unittest.TestCase):
    """Wiring into verify_plan, CLI exit code, TDQ_LOG=0, and plugin byte parity."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        _write(self.cwd, "src/app.py", "def run() -> int:\n    return 1\n")

    def _plan_header(self, ops_block: str) -> str:
        return "\n".join([
            "# PLAN — test",
            ops_block,
            "## P1 — core",
            "- [ ] **T1.1** (e5m) Update `run` — Test: `py -3 -m pytest`",
            "  - Chạm: `src/app.py`",  # i18n-allow
            "  - Neo & Công cụ: `Edit` on `src/app.py` at `run()`",  # i18n-allow
            "  - Ca góc hiểm & Assert:",  # i18n-allow
            "    - Tiêu chí: `assert run() == 1`",  # i18n-allow
            "",
        ])

    def test_verify_plan_passes_valid_ops_and_respects_tdq_log_0(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-05-valid-ops.md",
            self._plan_header("## Protected Operations\n- `git:push` — Push release tag after tests\n"),
        )
        rc, errs = scaffold.verify_plan(plan, self.cwd)
        self.assertEqual(rc, 0, errs)
        self.assertEqual(errs, [])

        cli_rc, cli_out, cli_err = _run_verify_cli(self.cwd, plan, tdq_log="0")
        self.assertEqual(cli_rc, 0, cli_out + cli_err)
        self.assertEqual(cli_err.strip(), "")

    def test_verify_plan_and_cli_fail_with_exit_1_on_invalid_ops_key(self):
        plan = _write(
            self.cwd,
            "docs/tdq/plan/2026-12-05-bad-ops.md",
            self._plan_header("## Quyền lệnh bảo vệ\n- `git:push --force` — Disallowed force push\n"),  # i18n-allow
        )
        rc, errs = scaffold.verify_plan(plan, self.cwd)
        self.assertEqual(rc, 1)
        self.assertTrue(any("force" in e.lower() for e in errs), errs)

        cli_rc, _out, cli_err = _run_verify_cli(self.cwd, plan, tdq_log="0")
        self.assertEqual(cli_rc, 1)
        self.assertIn("force", cli_err.lower())

    def test_root_and_plugin_scaffold_scripts_are_byte_identical(self):
        with open(ROOT_SCRIPT, "rb") as fh_root, open(PLUGIN_SCRIPT, "rb") as fh_plugin:
            self.assertEqual(fh_root.read(), fh_plugin.read())

    def test_preapprove_skill_docs_synced_and_template_has_protected_ops(self):
        """Pre-approval template & swarm/deep docs match 1-to-1 between plugin and root skills."""
        from pathlib import Path

        repo_root = Path(__file__).resolve().parent.parent
        plugin_skills = repo_root / "plugins" / "tdq-workflow-agy" / "skills"
        root_skills = repo_root / "skills"
        tpl = (plugin_skills / "tdq-plan" / "references" / "plan-template.md").read_text(encoding="utf-8")
        self.assertIn("## Quyền lệnh bảo vệ", tpl)  # i18n-allow
        skill_doc = (plugin_skills / "tdq-plan" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("--exclude-op", skill_doc)
        doc_pairs = (
            "tdq-plan/SKILL.md",
            "tdq-plan/references/plan-template.md",
            "tdq-deep/SKILL.md",
            "tdq-deep/references/build-quality.md",
            "tdq-deep/references/swarm-orchestration.md",
        )
        for rel in doc_pairs:
            self.assertEqual(
                (plugin_skills / rel).read_bytes(),
                (root_skills / rel).read_bytes(),
                f"Skill doc drift detected in {rel}",
            )


if __name__ == "__main__":
    unittest.main()
