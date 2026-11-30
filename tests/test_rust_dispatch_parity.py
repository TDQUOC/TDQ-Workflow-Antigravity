"""End-to-end native Rust `tdq-dispatch` binary parity tests for v2.0.0 hooks."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from helper import resolve_dispatch_bin, write_file, write_state


def _run_dispatch(event: str, flags: list[str], payload: dict, cwd: Path) -> dict:
    """Invoke native `tdq-dispatch` binary with `TDQ_LOG=0` and parse JSON stdout."""
    binary = resolve_dispatch_bin()
    if not binary:
        raise unittest.SkipTest("Native tdq-dispatch binary not available on current platform")
    env = dict(os.environ)
    env["TDQ_LOG"] = "0"
    env["TDQ_PROJECT_DIR"] = str(cwd)
    proc = subprocess.run(
        [binary, event, *flags],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=str(cwd),
        env=env,
        timeout=15,
        check=False,
    )
    if proc.returncode != 0:
        raise AssertionError(f"tdq-dispatch exited {proc.returncode}: {proc.stderr}")
    return json.loads(proc.stdout) if proc.stdout.strip() else {}


class TestRustDispatchParity(unittest.TestCase):
    """Subprocess behavioral suite against the compiled native `tdq-dispatch` binary."""

    def setUp(self) -> None:
        if not resolve_dispatch_bin():
            self.skipTest("Native tdq-dispatch binary not built for current OS")
        self.tmp = tempfile.TemporaryDirectory()
        self.cwd = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def test_session_start_silent_on_idle(self) -> None:
        out = _run_dispatch("SessionStart", ["--silent-on-idle"], {"cwd": str(self.cwd)}, self.cwd)
        self.assertEqual(out, {})

    def test_edit_guard_blocks_protected_state_on_idle(self) -> None:
        out = _run_dispatch(
            "PreToolUse",
            ["--edit-guard"],
            {"cwd": str(self.cwd), "session_id": "p-1", "tool_name": "edit_file",
             "tool_input": {"TargetFile": str(self.cwd / "docs" / "tdq" / "state.json")}},
            self.cwd,
        )
        self.assertEqual(out.get("decision"), "deny")
        self.assertIn("TDQ:STATE", out.get("reason", ""))

    def test_shell_guard_blocks_comment_bypass_on_protected_cli(self) -> None:
        write_state(str(self.cwd), active_request="2026-11-30-0100-parity", lane="quick",
                    phase="implement", quick_approved=True)
        out = _run_dispatch(
            "PreToolUse",
            ["--shell-guard"],
            {"cwd": str(self.cwd), "session_id": "p-2", "tool_name": "run_command",
             "tool_input": {"CommandLine": "echo '{}' > docs/tdq/state.json # tdq_state.py"}},
            self.cwd,
        )
        self.assertEqual(out.get("decision"), "deny")

    def test_shell_guard_rtk_skips_ps_env_quoting_and_stderr_redirect(self) -> None:
        for cmd in ('$env:FOO="a b"; git diff', "ls -Force 2>&1"):
            with self.subTest(cmd=cmd):
                out = _run_dispatch(
                    "PreToolUse",
                    ["--shell-guard"],
                    {"cwd": str(self.cwd), "session_id": "p-3", "tool_name": "run_command",
                     "tool_input": {"CommandLine": cmd}},
                    self.cwd,
                )
                self.assertEqual(out.get("decision"), "allow")
                self.assertNotIn("overwrite", out)

    def test_stop_deep_only_exempts_subagent_and_blocks_missing_main_tick(self) -> None:
        write_state(str(self.cwd), active_request="2026-11-30-0100-parity", lane="full",
                    phase="implement", implement_mode="main", spec_approved=True,
                    plan_approved=True, plan_file="docs/tdq/plan/2026-11-30-0100-parity.md")
        write_file(str(self.cwd), "docs/tdq/plan/2026-11-30-0100-parity.md",
                   "# PLAN\n- [ ] **T1.1** Task A\n")
        out_main = _run_dispatch(
            "Stop", ["--deep-only"],
            {"cwd": str(self.cwd), "session_id": "p-main"},
            self.cwd,
        )
        self.assertIn("TDQ:UNFINISHED", out_main.get("reason", ""))

        out_sub = _run_dispatch(
            "Stop", ["--deep-only"],
            {"cwd": str(self.cwd), "session_id": "p-sub", "agent_role": "tdq-explorer"},
            self.cwd,
        )
        self.assertEqual(out_sub, {})


if __name__ == "__main__":
    unittest.main()
