"""Integration tests for TDQ v2.8.0 Anti-Hang (L1..L5), Caveman/RTK/LSP/Py3.9 & Sync Parity."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-darwin-arm64"
SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


def _run_hook(args: list[str], stdin_open: bool = False, payload: bytes = b"") -> tuple[int, str, float]:
    t0 = time.perf_counter()
    if stdin_open:
        proc = subprocess.Popen(
            [str(BIN), *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "TDQ_LOG": "0"},
        )
        try:
            rc = proc.wait(timeout=3.0)
            out = (proc.stdout.read() or b"").decode("utf-8", errors="replace")
        finally:
            for stream in (proc.stdin, proc.stdout, proc.stderr):
                if stream:
                    stream.close()
        return rc, out, (time.perf_counter() - t0) * 1000.0
    res = subprocess.run(
        [str(BIN), *args],
        input=payload,
        capture_output=True,
        timeout=5.0,
        env={**os.environ, "TDQ_LOG": "0"},
        check=False,
    )
    return res.returncode, res.stdout.decode("utf-8", errors="replace"), (time.perf_counter() - t0) * 1000.0


class TestV280AntiHangAndAddons(unittest.TestCase):
    def test_l1_unknown_arg_fails_fast_without_hanging(self) -> None:
        rc, _, elapsed = _run_hook(["unknown-invalid-subcmd"], stdin_open=True)
        self.assertEqual(rc, 2)
        self.assertLess(elapsed, 500.0)

    def test_l1_open_pipe_fail_closed_pretool_and_fail_open_session(self) -> None:
        rc_pre, _, ms_pre = _run_hook(["--event", "PreToolUse", "--shell-guard"], stdin_open=True)
        self.assertEqual(rc_pre, 124)
        self.assertLess(ms_pre, 1500.0)
        rc_ss, out_ss, ms_ss = _run_hook(["--event", "SessionStart"], stdin_open=True)
        self.assertEqual(rc_ss, 0)
        self.assertEqual(out_ss.strip(), "{}")
        self.assertLess(ms_ss, 1500.0)

    def test_hooks_json_has_five_timeouts_and_three_events(self) -> None:
        hooks = json.loads((ROOT / "plugins" / "tdq-workflow-agy" / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(hooks), 3)
        self.assertGreaterEqual(str(hooks).count("'timeout'"), 5)

    def test_caveman_and_rtk_skip_json_git_grep_and_qc(self) -> None:
        import rtk_integration

        for cmd in ("git grep foo", "pytest --json", "node --test", "python3 scripts/doc_lint.py a.md"):
            self.assertTrue(rtk_integration.should_skip_rewrite(cmd), f"expected skip for {cmd}")
        self.assertTrue(rtk_integration.should_skip_rewrite("pytest -q", role="tdq-qc-tester"))

    def test_memory_show_native_under_threshold_and_zero_stderr(self) -> None:
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            res = subprocess.run(
                [str(BIN), "tdq", "memory", "show", "--scope", "project", "--digest", "--json"],
                capture_output=True,
                env={**os.environ, "TDQ_LOG": "0"},
                check=False,
            )
            times.append((time.perf_counter() - t0) * 1000.0)
            self.assertEqual(res.returncode, 0)
            self.assertEqual(res.stderr, b"")
        times.sort()
        self.assertLess(times[len(times) // 2], 10.0)

    def test_python39_compile_and_sync_parity(self) -> None:
        py39 = "/usr/bin/python3"
        targets = [
            "plugins/tdq-workflow-agy/scripts/doc_lint.py",
            "plugins/tdq-workflow-agy/scripts/tdq_lsp.py",
            "plugins/tdq-workflow-agy/scripts/tdq_setup.py",
            "plugins/tdq-workflow-agy/scripts/tdq_team.py",
            "plugins/tdq-workflow-agy/scripts/tdq_sandbox.py",
            "scripts/setup_status.py",
            "scripts/tdq_runtime_bench.py",
        ]
        res = subprocess.run([py39, "-m", "py_compile", *targets], cwd=ROOT, capture_output=True, check=False)
        self.assertEqual(res.returncode, 0, res.stderr.decode("utf-8", errors="replace"))
        sync = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "scripts/sync_plugin_scripts.py", "--check"],
            cwd=ROOT,
            capture_output=True,
            check=False,
        )
        self.assertEqual(sync.returncode, 0, sync.stdout.decode("utf-8", errors="replace"))

    def test_mcp_shrink_eof_grace_kills_stubborn_child_group(self) -> None:
        stubborn = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(30)"
        t0 = time.perf_counter()
        proc = subprocess.Popen(
            [sys.executable, "-u", str(SCRIPTS / "tdq_mcp_shrink.py"), "--", sys.executable, "-c", stubborn],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "TDQ_LOG": "0", "TDQ_MCP_EOF_GRACE_S": "0.2"},
        )
        assert proc.stdin is not None
        proc.stdin.close()
        rc = proc.wait(timeout=5.0)
        for stream in (proc.stdout, proc.stderr):
            if stream:
                stream.close()
        self.assertLess(time.perf_counter() - t0, 3.0)
        self.assertIsNotNone(rc)

    def test_manifest_lists_all_new_plugin_scripts(self) -> None:
        manifest = json.loads((ROOT / "plugins" / "tdq-workflow-agy" / "manifest.json").read_text(encoding="utf-8"))
        listed = set(manifest.get("scripts", []))
        for name in ("tdq_sandbox.py", "tdq_state_io.py", "tdq_state_gates.py", "tdq_state_lifecycle.py", "tdq_state_render.py"):
            self.assertIn(name, listed)

    def test_lease_live_pid_reclaim_parity(self) -> None:
        import tdq_lease

        with tempfile.TemporaryDirectory() as tmp:
            leases_dir = Path(tmp) / "docs" / "tdq" / "leases"
            leases_dir.mkdir(parents=True)
            dead = leases_dir / "dead.json"
            dead.write_text(
                json.dumps({"lease_id": "dead", "owner": "worker", "pid": 9999999, "expires_at": 1.0, "ttl_sec": 1}),
                encoding="utf-8",
            )
            res = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "tdq_lease.py"), "reclaim", "--cwd", tmp],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env={**os.environ, "TDQ_LOG": "0"},
                check=False,
            )
            self.assertEqual(res.returncode, 0)
            self.assertFalse(dead.exists())


if __name__ == "__main__":
    unittest.main()
