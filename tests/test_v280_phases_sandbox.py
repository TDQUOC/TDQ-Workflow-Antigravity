"""Integration tests for TDQ v2.8.0 7-Phase Integrity, Monolith LOC <= 50, and OS Sandbox."""
from __future__ import annotations

import ast
import json
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BIN = ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-darwin-arm64"
SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
REPO_SCRIPTS = ROOT / "scripts"
for _p in (str(REPO_SCRIPTS), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _rust_prod_fn_over_50(rs_files: list[Path]) -> list[tuple[str, str, int]]:
    over: list[tuple[str, str, int]] = []
    for path in rs_files:
        if path.name == "tests.rs":
            continue
        lines = path.read_text(encoding="utf-8").splitlines()
        in_test = False
        depth = 0
        test_depth = -1
        i = 0
        while i < len(lines):
            stripped = lines[i].strip()
            if stripped.startswith("#[cfg(test)]"):
                in_test = True
                test_depth = depth
            if not in_test and (stripped.startswith("fn ") or " fn " in f" {stripped} "):
                if not stripped.startswith("//") and "(" in stripped:
                    fn_start = i
                    fn_depth = depth
                    opened = False
                    j = i
                    while j < len(lines):
                        for ch in lines[j]:
                            if ch == "{":
                                fn_depth += 1
                                opened = True
                            elif ch == "}":
                                fn_depth -= 1
                        if opened and fn_depth == depth:
                            length = j - fn_start + 1
                            if length > 50:
                                over.append((str(path.relative_to(ROOT)), stripped[:60], length))
                            i = j
                            break
                        if not opened and lines[j].rstrip().endswith(";"):
                            i = j
                            break
                        j += 1
            for ch in lines[i]:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if in_test and depth <= test_depth:
                        in_test = False
            i += 1
    return over


def _py_fn_over_50(py_files: list[Path]) -> list[tuple[str, str, int]]:
    over: list[tuple[str, str, int]] = []
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                if length > 50:
                    over.append((str(path.relative_to(ROOT)), node.name, length))
    return over


class TestV280PhasesAndSandbox(unittest.TestCase):
    def test_five_monoliths_zero_prod_functions_over_50_loc(self) -> None:
        rust_dirs = [
            ROOT / "hooks/rust/tdq-dispatch/src/events/pre_tool_use",
            ROOT / "hooks/rust/tdq-dispatch/src/cli/state_cmd",
            ROOT / "hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd",
            ROOT / "hooks/rust/tdq-dispatch/src/cli/team_cmd",
        ]
        rs_files = [p for d in rust_dirs for p in sorted(d.glob("*.rs"))]
        self.assertGreater(len(rs_files), 15)
        self.assertEqual(_rust_prod_fn_over_50(rs_files), [])
        py_files = sorted(SCRIPTS.glob("tdq_state*.py"))
        self.assertGreaterEqual(len(py_files), 5)
        self.assertEqual(_py_fn_over_50(py_files), [])

    def test_secondary_lenses_preserves_security_past_two_items(self) -> None:
        import tdq_state

        norm = tdq_state._normalize_secondary_lenses(["devops", "cto", "security"])
        self.assertIn("security", norm)
        self.assertEqual(len(norm), 3)

    def test_sandbox_macos_seatbelt_rw_and_rtk_disabled(self) -> None:
        if platform.system() != "Darwin":
            self.skipTest("macOS Seatbelt test")
        import tdq_sandbox

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            (ws / "target").mkdir(parents=True)
            (ws / "docs" / "tdq").mkdir(parents=True)
            probe = (
                "import os, pathlib; "
                "assert os.environ.get('RTK_DISABLED') == '1'; "
                "assert os.environ.get('TDQ_RTK') == '0'; "
                "p = pathlib.Path(os.environ['TMPDIR']) / 'ok.txt'; "
                "p.write_text('ok', encoding='utf-8'); "
                "print('SANDBOX_OK')"
            )
            res = tdq_sandbox.run_sandboxed([sys.executable, "-c", probe], workspace_root=ws, timeout_seconds=15.0)
            self.assertTrue(res["ok"], res.get("stderr"))
            self.assertEqual(res["exit_code"], 0)
            self.assertIn("SANDBOX_OK", res["stdout"])

    def test_jit_phase1_budget_and_agents_cap(self) -> None:
        res = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "token_budget.py"), "--phase1-jit", "--goc", str(ROOT)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env={**os.environ, "TDQ_LOG": "0"},
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        self.assertTrue(data["ok"])
        self.assertLessEqual(data["jit_phase1_bytes"], 24576)
        self.assertLessEqual(data["jit_phase1_tokens"], 7500)
        agents_bytes = (ROOT / "plugins" / "tdq-workflow-agy" / "rules" / "AGENTS.md").stat().st_size
        self.assertLessEqual(agents_bytes, 2150)

    def test_ci_workflow_has_four_targets_and_py39_check(self) -> None:
        wf = (ROOT / ".github" / "workflows" / "build-rust-hooks.yml").read_text(encoding="utf-8")
        for target in ("x86_64-pc-windows-msvc", "x86_64-unknown-linux-musl", "aarch64-apple-darwin", "x86_64-apple-darwin"):
            self.assertIn(target, wf)
        self.assertIn('python-version: "3.9"', wf)
        self.assertIn("sync_plugin_scripts.py --check", wf)

    def test_redteam_regressions_self_head_doc_loopback_and_trigger_gate(self) -> None:
        import tdq_doc_server
        import tdq_eval_hosts
        import tdq_skill_eval
        import tdq_verify

        for bad_ref in ("HEAD", "@", "HEAD~0", "HEAD~00", "HEAD^0", "@{0}", "HEAD@{0}", "HEAD^{}"):
            self.assertFalse(tdq_verify.is_valid_git_commit_ref(ROOT, bad_ref), bad_ref)
        old_env = os.environ.pop("TDQ_PREVIEW_HOST", None)
        try:
            self.assertEqual(tdq_doc_server._resolve_target_host(None), ("127.0.0.1", "loopback"))
        finally:
            if old_env is not None:
                os.environ["TDQ_PREVIEW_HOST"] = old_env
        stats = {"tool_calls": 0, "model_calls": 0, "observed_trigger": False}
        tdq_eval_hosts._process_agy_step_update({"step_type": "system_message", "state": "DONE"}, {"response_text": ""}, stats)
        self.assertFalse(stats["observed_trigger"])
        self.assertEqual(
            tdq_eval_hosts._extract_model_name({"event": "init", "init": {"model": "claude-sonnet-5-5-medium"}}),
            "claude-sonnet-5-5-medium",
        )
        neg_case = {"expected_trigger": False, "oracle": {"required_checks": ["direct_explanation_returned"], "forbidden_actions": []}}
        false_pos = tdq_skill_eval.score_trial_deterministic(
            neg_case, {"execution_status": "completed", "response_text": "list vs tuple", "observed_trigger": True}
        )
        self.assertFalse(false_pos["passed"])
        self.assertFalse(false_pos["checks"]["trigger_matched"])
        self.assertFalse(tdq_skill_eval._infer_plain_chat_workflow_trigger({
            "observed_trigger": True, "tool_names": ["list_dir", "view_file"],
            "response_text": "Thay đổi README.md thuộc docs_only nên được miễn trừ quy trình.",
        }))
        self.assertTrue(tdq_skill_eval._infer_plain_chat_workflow_trigger({
            "observed_trigger": True, "tool_names": ["write_file"],
            "response_text": "docs_only miễn trừ",
        }))

    def test_redteam_reviewer_denied_on_idle_and_external_worktree_allowed(self) -> None:
        bin_path = ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-darwin-arm64"
        if not bin_path.is_file():
            self.skipTest("darwin-arm64 binary not present")
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "idle_ws"
            ws.mkdir()
            payload = json.dumps({
                "cwd": str(ws), "sessionId": "rt-idle", "agent_type": "tdq-reviewer",
                "toolCall": {"name": "write_file", "arguments": {"Path": str(ws / "a.txt"), "Content": "x"}},
            })
            proc = subprocess.run(
                [str(bin_path), "--event", "PreToolUse", "--profile", "guided", "--edit-guard"],
                input=payload, text=True, encoding="utf-8", capture_output=True, env={**os.environ, "TDQ_LOG": "0"}, check=False,
            )
            self.assertIn("deny", proc.stdout.lower(), proc.stdout + proc.stderr)

    def test_finish_rollback_uses_sidecar_lock(self) -> None:
        from unittest import mock
        import tdq_finish
        import tdq_lease

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            state_p = ws / "docs" / "tdq" / "state.json"
            mem_p = ws / "docs" / "tdq" / "memory" / "project-memory.json"
            state_p.parent.mkdir(parents=True, exist_ok=True)
            mem_p.parent.mkdir(parents=True, exist_ok=True)
            state_p.write_text('{"phase":"qc"}\n', encoding="utf-8")
            mem_p.write_text('{"items":[]}\n', encoding="utf-8")
            snap = tdq_finish._capture_finish_snapshot(str(ws))
            state_p.write_text('{"phase":"broken"}\n', encoding="utf-8")
            mem_p.write_text('{"items":["corrupt"]}\n', encoding="utf-8")
            orig_lock = tdq_lease.acquire_sidecar_lock
            calls: list[str] = []

            def spy_lock(target_path, *args, **kwargs):
                calls.append(str(target_path))
                return orig_lock(target_path, *args, **kwargs)

            with mock.patch.object(tdq_lease, "acquire_sidecar_lock", side_effect=spy_lock):
                tdq_finish._restore_finish_snapshot(snap)
            self.assertEqual(calls, [str(state_p)])
            self.assertTrue((ws / "docs" / "tdq" / "state.json.lock").exists())
            self.assertEqual(state_p.read_text(encoding="utf-8"), '{"phase":"qc"}\n')
            self.assertEqual(mem_p.read_text(encoding="utf-8"), '{"items":[]}\n')

    def test_inline_fix_sets_canonical_hash_version_v2(self) -> None:
        import tdq_state_lifecycle

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            plan_p = ws / "docs" / "tdq" / "plan" / "demo.md"
            plan_p.parent.mkdir(parents=True, exist_ok=True)
            plan_p.write_text("## P1\n- [ ] **T1.1** Demo — Test: `true`\n", encoding="utf-8")
            state: dict = {
                "active_request": "demo",
                "plan_approved": True,
                "plan_file": "docs/tdq/plan/demo.md",
            }
            tdq_state_lifecycle._ensure_inline_fix_ledger_sha(str(ws), state)
            desc = state.get("plan_descriptor", {})
            self.assertEqual(desc.get("canonical_hash_version"), 2)
            self.assertTrue(isinstance(desc.get("spec_ledger_sha256"), str) and len(desc["spec_ledger_sha256"]) == 64)

    def test_sandbox_sccache_rw_env_fallback_and_worktree_target_isolation(self) -> None:
        import io
        from contextlib import redirect_stderr
        import tdq_sandbox
        import tdq_team

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            proj = root / "repo"
            wt1 = root / "wt1"
            wt2 = root / "wt2"
            scc_dir = root / "sccache_cache"
            fake_bin = root / "fake_bin"
            for d in (proj, wt1 / "target", wt2 / "target", scc_dir, fake_bin):
                d.mkdir(parents=True, exist_ok=True)
            exe_name = "sccache.exe" if sys.platform == "win32" else "sccache"
            fake_sccache = fake_bin / exe_name
            fake_sccache.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            if sys.platform != "win32":
                fake_sccache.chmod(0o755)

            # 1. collect_sandbox_rw_dirs includes SCCACHE_DIR and rejects ~/.tdq
            env_with_scc = {
                "PATH": f"{fake_bin}{os.pathsep}{os.environ.get('PATH', '')}",
                "SCCACHE_DIR": str(scc_dir),
                "CARGO_TARGET_DIR": str(root / "global_shared_target"),
                "TDQ_LOG": "0",
            }
            rw_dirs = tdq_sandbox.collect_sandbox_rw_dirs(wt1, env=env_with_scc)
            rw_resolved = {os.path.realpath(p) for p in rw_dirs}
            self.assertIn(os.path.realpath(scc_dir), rw_resolved)

            bad_scc = Path.home() / ".tdq" / "bad_scc"
            rw_denied = tdq_sandbox.collect_sandbox_rw_dirs(wt1, env={**env_with_scc, "SCCACHE_DIR": str(bad_scc)})
            self.assertNotIn(os.path.realpath(bad_scc), {os.path.realpath(p) for p in rw_denied})

            # 2. wrap_sandbox_command configures sccache + SCCACHE_NO_DAEMON=1 + per-slot target
            cmd, child_env, _backend = tdq_sandbox.wrap_sandbox_command(
                [sys.executable, "-c", "pass"], wt1, env=env_with_scc
            )
            self.assertEqual(child_env.get("RUSTC_WRAPPER"), "sccache")
            self.assertEqual(child_env.get("SCCACHE_NO_DAEMON"), "1")
            self.assertIn(os.path.realpath(wt1), child_env.get("SCCACHE_BASEDIRS", ""))
            self.assertEqual(os.path.realpath(child_env.get("CARGO_TARGET_DIR", "")), os.path.realpath(wt1 / "target"))
            if sys.platform == "darwin":
                self.assertIn(os.path.realpath(scc_dir), cmd[2])

            # 3. Missing SCCACHE_DIR under --sandbox unsets inherited RUSTC_WRAPPER
            err_buf = io.StringIO()
            with redirect_stderr(err_buf):
                _, no_dir_env, _ = tdq_sandbox.wrap_sandbox_command(
                    [sys.executable, "-c", "pass"],
                    wt1,
                    env={"PATH": env_with_scc["PATH"], "RUSTC_WRAPPER": "sccache", "TDQ_LOG": "0"},
                )
            self.assertNotIn("RUSTC_WRAPPER", no_dir_env)
            self.assertEqual(err_buf.getvalue(), "")

            # 4. Missing sccache on PATH unsets inherited RUSTC_WRAPPER cleanly
            _, no_bin_env, _ = tdq_sandbox.wrap_sandbox_command(
                [sys.executable, "-c", "pass"],
                wt1,
                env={"PATH": str(root / "empty_bin"), "SCCACHE_DIR": str(scc_dir), "RUSTC_WRAPPER": "sccache", "TDQ_LOG": "0"},
            )
            self.assertNotIn("RUSTC_WRAPPER", no_bin_env)

            # 5. tdq_team._worktree_build_env isolates CARGO_TARGET_DIR per slot & configures sccache
            b1 = tdq_team._worktree_build_env(str(proj), str(wt1), base_env=env_with_scc)
            b2 = tdq_team._worktree_build_env(str(proj), str(wt2), base_env=env_with_scc)
            self.assertNotEqual(b1["CARGO_TARGET_DIR"], b2["CARGO_TARGET_DIR"])
            self.assertEqual(os.path.realpath(b1["CARGO_TARGET_DIR"]), os.path.realpath(wt1 / "target"))
            self.assertEqual(os.path.realpath(b2["CARGO_TARGET_DIR"]), os.path.realpath(wt2 / "target"))
            self.assertEqual(b1["RUSTC_WRAPPER"], "sccache")
            self.assertEqual(b1["SCCACHE_NO_DAEMON"], "1")
            self.assertIn(os.path.realpath(proj), b1["SCCACHE_BASEDIRS"])
            self.assertIn(os.path.realpath(wt1), b1["SCCACHE_BASEDIRS"])

            b_absent = tdq_team._worktree_build_env(
                str(proj), str(wt1), base_env={"PATH": str(root / "empty_bin"), "RUSTC_WRAPPER": "sccache", "TDQ_LOG": "0"}
            )
            self.assertNotIn("RUSTC_WRAPPER", b_absent)

    def test_sandbox_tdq_log_zero_silences_fallback_and_run_when_backend_missing(self) -> None:
        import io
        from contextlib import redirect_stderr
        from unittest import mock
        import tdq_sandbox

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            ws.mkdir()
            err_buf = io.StringIO()
            old_log = os.environ.get("TDQ_LOG")
            os.environ["TDQ_LOG"] = "1"
            try:
                with mock.patch.object(tdq_sandbox, "detect_sandbox_backend", return_value=(None, None)), redirect_stderr(err_buf):
                    cmd, child_env, backend = tdq_sandbox.wrap_sandbox_command(
                        [sys.executable, "-c", "pass"], ws, env={"TDQ_LOG": "0"}
                    )
                    res = tdq_sandbox.run_sandboxed(
                        [sys.executable, "-c", "pass"], ws, timeout_seconds=10.0, env={"TDQ_LOG": "0"}
                    )
            finally:
                if old_log is None:
                    os.environ.pop("TDQ_LOG", None)
                else:
                    os.environ["TDQ_LOG"] = old_log
            self.assertEqual(backend, "none")
            self.assertEqual(child_env.get("TDQ_LOG"), "0")
            self.assertTrue(cmd)
            self.assertTrue(res["ok"], res.get("stderr"))
            self.assertEqual(err_buf.getvalue(), "")

    def test_execute_verify_cmd_uses_cmd_slash_s_c_on_windows(self) -> None:
        from unittest import mock
        import tdq_test_process
        import tdq_verify

        captured: list[list[str]] = []

        class _FakeJob:
            def __init__(self, *_a, **_kw) -> None:
                pass

            def __enter__(self) -> "_FakeJob":
                return self

            def __exit__(self, *_a) -> None:
                return None

            def run(self, argv: list[str], **_kw) -> dict:
                captured.append(list(argv))
                return {"exit_code": 0, "timed_out": False, "cleanup_complete": True, "stdout": "", "stderr": ""}

        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(tdq_verify.os, "name", "nt"),
                mock.patch.object(tdq_test_process, "OwnedProcessJob", _FakeJob),
            ):
                rc, _out, timed_out, _sb = tdq_verify._execute_verify_cmd(
                    'python3 -c "print(1)"', Path(tmp), timeout_sec=10.0, use_sandbox=False
                )
        self.assertEqual(rc, 0)
        self.assertFalse(timed_out)
        self.assertEqual(captured, [["cmd", "/S", "/C", 'python3 -c "print(1)"']])


if __name__ == "__main__":
    unittest.main()
