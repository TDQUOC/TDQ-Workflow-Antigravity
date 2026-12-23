"""End-to-end native Rust `tdq-dispatch` binary parity tests for v2.0.0 hooks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from helper import ROOT, resolve_dispatch_bin, write_file, write_state

SCRIPTS_DIR = os.path.join(ROOT, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
CARGO_TOML = os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "Cargo.toml")
EXE_NAME = "tdq-dispatch.exe" if sys.platform == "win32" else "tdq-dispatch"
_BUILT_WORKTREE_BIN: str | None = None


def _ensure_worktree_rust_bin() -> str:
    """Build and return the worktree's fresh `tdq-dispatch` debug binary."""
    global _BUILT_WORKTREE_BIN
    if _BUILT_WORKTREE_BIN and os.path.isfile(_BUILT_WORKTREE_BIN):
        return _BUILT_WORKTREE_BIN
    target_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    bin_path = (
        os.path.join(target_dir, "debug", EXE_NAME)
        if target_dir
        else os.path.join(ROOT, "hooks", "rust", "tdq-dispatch", "target", "debug", EXE_NAME)
    )
    subprocess.run(
        ["cargo", "build", "--manifest-path", CARGO_TOML, "--locked"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        encoding="utf-8",
        text=True,
    )
    _BUILT_WORKTREE_BIN = bin_path
    return bin_path


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def _seed_git_verify_workspace(cwd: Path, plan_body: str, slug: str = "2026-12-15-0330-parity") -> None:
    import tdq_verify

    write_file(str(cwd), "Cargo.toml", "[package]\nname = \"demo\"\nversion = \"0.1.0\"\n")
    write_file(str(cwd), "src/a.py", "def a():\n    return 1\n")
    write_file(str(cwd), "src/b.py", "def b():\n    return 2\n")
    write_file(str(cwd), "tests/test_a.py", "import unittest\nclass TA(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n")
    write_file(str(cwd), "tests/test_b.py", "import unittest\nclass TB(unittest.TestCase):\n    def test_b(self):\n        self.assertTrue(True)\n")
    _git(cwd, "init", "-b", "main")
    _git(cwd, "config", "user.email", "t@example.com")
    _git(cwd, "config", "user.name", "Test")
    _git(cwd, "add", "-A")
    _git(cwd, "commit", "-m", "base")

    plan_rel = f"docs/tdq/plan/{slug}.md"
    write_file(str(cwd), plan_rel, plan_body)
    import tdq_state_gates
    plan_sha = tdq_state_gates.canonical_plan_sha256_text(plan_body)
    _lp, core_sha = tdq_verify.mint_spec_ledger(cwd, slug, plan_rel, plan_sha)
    write_state(
        str(cwd),
        schema_version=6,
        active_request=slug,
        lane="full",
        work_kind="build",
        phase="qc",
        spec_approved=True,
        plan_approved=True,
        plan_file=plan_rel,
        plan_sha256=plan_sha,
        plan_descriptor={"spec_ledger_sha256": core_sha},
    )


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

    def test_verify_cone_diff_hash_parity_and_hub_invalidation(self) -> None:
        import tdq_state_io
        import tdq_verify

        plan_body = "\n".join([
            "# PLAN",
            "- [x] **T1.1** Slice A — Test: `echo a`",
            "  - Req: `M1`",
            "  - Chạm: `src/a.py`",  # i18n-allow
            "- [x] **T1.2** Slice B — Test: `echo b`",
            "  - Req: `M2`",
            "  - Chạm: `src/b.py`",  # i18n-allow
            "## Definition of Done",
            "- [ ] Q1 Global gate — `echo q1`",
        ])
        _seed_git_verify_workspace(self.cwd, plan_body)

        clean_global = tdq_state_io.worktree_diff_sha256(str(self.cwd))
        self.assertTrue(clean_global)
        self.assertEqual(tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/a.py"]), clean_global)

        # Edit M2 only: M1 cone stays equal to clean_global; M2 cone & global diff change.
        write_file(str(self.cwd), "src/b.py", "def b():\n    return 20\n")
        self.assertEqual(tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/a.py"]), clean_global)
        self.assertNotEqual(tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/b.py"]), clean_global)

        # Edit related test for M1 (`tests/test_a.py`): M1 cone changes!
        write_file(str(self.cwd), "tests/test_a.py", "import unittest\nclass TA(unittest.TestCase):\n    def test_a(self):\n        self.assertEqual(1, 1)\n")
        m1_with_test = tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/a.py"])
        self.assertNotEqual(m1_with_test, clean_global)

        # Modify a core hub file (`Cargo.toml`): ALL M<k> cones switch to global diff!
        write_file(str(self.cwd), "Cargo.toml", "[package]\nname = \"demo\"\nversion = \"0.2.0\"\n")
        hub_global = tdq_state_io.worktree_diff_sha256(str(self.cwd))
        self.assertEqual(tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/a.py"]), hub_global)
        self.assertEqual(tdq_verify.compute_cone_diff_sha256(self.cwd, ["src/b.py"]), hub_global)

        # Run Rust and Python verify --all --no-cache --json on same repo and verify exact receipt hash parity.
        rust_bin = _ensure_worktree_rust_bin()
        env_rust = {**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(self.cwd)}
        r_rust = subprocess.run(
            [rust_bin, "cli", "verify", "--all", "--no-cache", "--json", "--cwd", str(self.cwd)],
            cwd=str(self.cwd), capture_output=True, text=True, encoding="utf-8", env=env_rust, timeout=30,
        )
        self.assertEqual(r_rust.returncode, 0, r_rust.stderr + r_rust.stdout)
        self.assertEqual(r_rust.stderr, "")
        rust_res = {item["id"]: item for item in json.loads(r_rust.stdout)["results"]}

        env_py = {**os.environ, "TDQ_LOG": "0", "TDQ_RUST_CLI": "0", "TDQ_PROJECT_DIR": str(self.cwd)}
        r_py = subprocess.run(
            [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_verify.py"), "--all", "--no-cache", "--json", "--cwd", str(self.cwd)],
            cwd=str(self.cwd), capture_output=True, text=True, encoding="utf-8", env=env_py, timeout=30,
        )
        self.assertEqual(r_py.returncode, 0, r_py.stderr + r_py.stdout)
        self.assertEqual(r_py.stderr, "")
        py_res = {item["id"]: item for item in json.loads(r_py.stdout)["results"]}

        for mid in ("M1", "M2"):
            self.assertEqual(rust_res[mid]["receipt"]["cone_diff_sha256"], hub_global)
            self.assertEqual(py_res[mid]["receipt"]["cone_diff_sha256"], hub_global)
        self.assertEqual(rust_res["Q1"]["receipt"]["worktree_diff_sha256"], hub_global)
        self.assertEqual(py_res["Q1"]["receipt"]["worktree_diff_sha256"], hub_global)
        self.assertNotIn("cone_diff_sha256", rust_res["Q1"]["receipt"])
        self.assertNotIn("cone_diff_sha256", py_res["Q1"]["receipt"])

    def test_verify_all_dedup_dag_parallel_and_serial_parity(self) -> None:
        with tempfile.TemporaryDirectory() as trace_dir:
            trace_file = Path(trace_dir) / "trace.jsonl"
            trace_ro1 = Path(trace_dir) / "trace.jsonl.ro1"
            trace_ro2 = Path(trace_dir) / "trace.jsonl.ro2"
            write_file(
                str(self.cwd),
                "tests/test_ro1.py",
                "import json, os, time, unittest\n"
                "class R1(unittest.TestCase):\n"
                "    def test_1(self):\n"
                "        t0 = time.monotonic()\n"
                "        time.sleep(0.25)\n"
                "        t1 = time.monotonic()\n"
                "        with open(os.environ['TDQ_TRACE_FILE'] + '.ro1', 'a', encoding='utf-8') as f:\n"
                "            f.write(json.dumps({'name': 'ro1', 's': t0, 'e': t1}) + '\\n')\n",
            )
            write_file(
                str(self.cwd),
                "tests/test_ro2.py",
                "import json, os, time, unittest\n"
                "class R2(unittest.TestCase):\n"
                "    def test_2(self):\n"
                "        t0 = time.monotonic()\n"
                "        time.sleep(0.25)\n"
                "        t1 = time.monotonic()\n"
                "        with open(os.environ['TDQ_TRACE_FILE'] + '.ro2', 'a', encoding='utf-8') as f:\n"
                "            f.write(json.dumps({'name': 'ro2', 's': t0, 'e': t1}) + '\\n')\n",
            )
            c1 = "python3 -B -m unittest tests/test_ro1.py"
            c2 = "python3 -B -m unittest tests/test_ro2.py"
            plan_body = "\n".join([
                "# PLAN",
                f"- [x] **T1.1** M1 — Test: `{c1} && {c2}`",
                "  - Req: `M1`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                f"- [x] **T1.2** M2 — Test: `{c2} && {c1}`",
                "  - Req: `M2`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                f"- [x] **T1.3** M3 — Test: `sh -c \"{c1}\"`",
                "  - Req: `M3`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                f"- [x] **T1.4** M4 — Test: `{c2}`",
                "  - Req: `M4`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                "## Definition of Done",
                "- [ ] Q1 Global — `echo done`",
            ])
            _seed_git_verify_workspace(self.cwd, plan_body)
            rust_bin = _ensure_worktree_rust_bin()

            for label, cmd_prefix, extra_env in (
                ("rust", [rust_bin, "cli", "verify"], {}),
                ("python", [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_verify.py")], {"TDQ_RUST_CLI": "0"}),
            ):
                def _read_spans() -> list[dict]:
                    items = []
                    for tf in (trace_ro1, trace_ro2):
                        if tf.exists():
                            items.extend(json.loads(ln) for ln in tf.read_text(encoding="utf-8").splitlines() if ln.strip())
                    return sorted(items, key=lambda row: row["s"])

                # 1. Default parallel mode: 7 raw subcommand appearances -> 3 unique subcommands executed (>= 50% reduction!), ro1 & ro2 overlap.
                for tf in (trace_ro1, trace_ro2):
                    tf.write_text("", encoding="utf-8")
                env_par = {
                    **os.environ,
                    "TDQ_LOG": "0",
                    "TDQ_PROJECT_DIR": str(self.cwd),
                    "TDQ_TRACE_FILE": str(trace_file),
                    **extra_env,
                }
                if "TDQ_RUST_CLI" not in extra_env:
                    env_par.pop("TDQ_RUST_CLI", None)
                r_par = subprocess.run(
                    [*cmd_prefix, "--all", "--no-cache", "--json", "--cwd", str(self.cwd)],
                    cwd=str(self.cwd), capture_output=True, text=True, encoding="utf-8", env=env_par, timeout=30,
                )
                self.assertEqual(r_par.returncode, 0, f"{label}: {r_par.stderr} {r_par.stdout}")
                par_json = json.loads(r_par.stdout)
                self.assertEqual(par_json["executed_subcommands"], 3, f"{label}: {par_json}")
                self.assertGreaterEqual(par_json["deduped_subcommands"], 4, f"{label}: {par_json}")
                spans = _read_spans()
                self.assertEqual(len(spans), 2, f"{label}: each unittest must execute exactly once, got {spans}")
                by_name = {s["name"]: s for s in spans}
                self.assertLess(max(by_name["ro1"]["s"], by_name["ro2"]["s"]), min(by_name["ro1"]["e"], by_name["ro2"]["e"]),
                                f"{label}: expected parallel overlap, got {spans}")

                # 2. --serial mode: still deduplicates, but executes sequentially without overlap.
                for tf in (trace_ro1, trace_ro2):
                    tf.write_text("", encoding="utf-8")
                r_ser = subprocess.run(
                    [*cmd_prefix, "--all", "--serial", "--no-cache", "--json", "--cwd", str(self.cwd)],
                    cwd=str(self.cwd), capture_output=True, text=True, encoding="utf-8", env=env_par, timeout=30,
                )
                self.assertEqual(r_ser.returncode, 0, f"{label}: {r_ser.stderr} {r_ser.stdout}")
                ser_spans = _read_spans()
                self.assertEqual(len(ser_spans), 2, label)
                self.assertLessEqual(ser_spans[0]["e"], ser_spans[1]["s"] + 0.02, f"{label}: --serial must not overlap: {ser_spans}")

    def test_verify_mutator_commands_run_serially_and_short_circuit_parity(self) -> None:
        with tempfile.TemporaryDirectory() as trace_dir:
            trace_file = Path(trace_dir) / "mut.jsonl"
            flag_file = Path(trace_dir) / "should_not_exist.txt"
            m1_cmd = (
                "python3 -c \"import json, os, time; t0=time.monotonic(); time.sleep(0.15); "
                "t1=time.monotonic(); open(os.environ['TDQ_TRACE_FILE'],'a').write(json.dumps({'n':'m1','s':t0,'e':t1})+'\\n')\""
            )
            m2_cmd = (
                "python3 -c \"import json, os, time; t0=time.monotonic(); time.sleep(0.15); "
                "t1=time.monotonic(); open(os.environ['TDQ_TRACE_FILE'],'a').write(json.dumps({'n':'m2','s':t0,'e':t1})+'\\n')\""
            )
            m3_cmd = f"python3 -c \"import sys; sys.exit(1)\" && python3 -c \"open(r'{flag_file}','w').write('x')\""
            plan_body = "\n".join([
                "# PLAN",
                f"- [x] **T1.1** Mut1 — Test: `{m1_cmd}`",
                "  - Req: `M1`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                f"- [x] **T1.2** Mut2 — Test: `{m2_cmd}`",
                "  - Req: `M2`",
                "  - Chạm: `src/b.py`",  # i18n-allow
                f"- [x] **T1.3** ShortCircuit — Test: `{m3_cmd}`",
                "  - Req: `M3`",
                "  - Chạm: `src/a.py`",  # i18n-allow
                "## Definition of Done",
                "- [ ] Q1 Global — `echo done`",
            ])
            _seed_git_verify_workspace(self.cwd, plan_body)
            rust_bin = _ensure_worktree_rust_bin()

            for label, cmd_prefix, extra_env in (
                ("rust", [rust_bin, "cli", "verify"], {}),
                ("python", [sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_verify.py")], {"TDQ_RUST_CLI": "0"}),
            ):
                trace_file.write_text("", encoding="utf-8")
                if flag_file.exists():
                    flag_file.unlink()
                env_m = {**os.environ, "TDQ_LOG": "0", "TDQ_PROJECT_DIR": str(self.cwd), "TDQ_TRACE_FILE": str(trace_file), **extra_env}
                if "TDQ_RUST_CLI" not in extra_env:
                    env_m.pop("TDQ_RUST_CLI", None)
                proc = subprocess.run(
                    [*cmd_prefix, "--all", "--no-cache", "--json", "--cwd", str(self.cwd)],
                    cwd=str(self.cwd), capture_output=True, text=True, encoding="utf-8", env=env_m, timeout=30,
                )
                self.assertEqual(proc.returncode, 1, f"{label}: M3 exit 1 must fail --all")
                self.assertFalse(flag_file.exists(), f"{label}: && must short-circuit second mutator")
                spans = [json.loads(ln) for ln in trace_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
                self.assertEqual(len(spans), 2, label)
                self.assertLessEqual(spans[0]["e"], spans[1]["s"] + 0.02, f"{label}: mutators must run serially: {spans}")


class TestHubBackupAndLechParity(unittest.TestCase):
    """T2.2 (§1c#M3): Rust & Python parity for cmd_lech_add, isolated hub-backup, and atomic lech bac."""

    def test_hub_backup_and_1file_rollback_parity(self) -> None:
        import tdq_state_gates
        import tdq_verify

        rust_bin = _ensure_worktree_rust_bin()
        for label, runner_kind in (("rust", "rust"), ("python", "python")):
            with tempfile.TemporaryDirectory() as tmp:
                write_file(tmp, "Cargo.toml", "[package]\nname='x'\nversion='0.1.0'\n")
                write_file(tmp, "scripts/tdq_verify.py", "#!/usr/bin/env python3\nprint('orig')\n")
                if os.name != "nt":
                    os.chmod(os.path.join(tmp, "scripts/tdq_verify.py"), 0o755)
                write_file(tmp, "src/a.py", "x = 1\n")
                for g in (["init", "-b", "main"], ["config", "user.email", "t@t.com"], ["config", "user.name", "t"], ["add", "."], ["commit", "-m", "base"]):
                    subprocess.run(["git", *g], cwd=tmp, check=True, capture_output=True)

                def _run(*args: str) -> subprocess.CompletedProcess[str]:
                    if runner_kind == "rust":
                        return subprocess.run([rust_bin, "cli", "state", *args, "--cwd", tmp], cwd=tmp, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "TDQ_LOG": "0"})
                    return subprocess.run([sys.executable, "-B", os.path.join(SCRIPTS_DIR, "tdq_state.py"), *args], cwd=tmp, capture_output=True, text=True, encoding="utf-8", env={**os.environ, "TDQ_RUST_CLI": "0", "TDQ_LOG": "0", "TDQ_PROJECT_DIR": tmp})

                slug = "2026-12-15-1001-bkp"
                self.assertEqual(_run("init", slug, "full", "--bo-qua-lsp", "unit test").returncode, 0, label)
                plan_rel = f"docs/tdq/plan/{slug}.md"
                write_file(tmp, plan_rel, "- [x] **T1.1** A — Test: `echo ok`\n  - Req: M1\n  - Chạm: `src/a.py`\n\n## DoD\n- [ ] Q1 Global — `echo q1`\n")
                psha = tdq_state_gates.canonical_plan_sha256(os.path.join(tmp, plan_rel))
                lpath, _ = tdq_verify.mint_spec_ledger(tmp, slug, plan_rel, psha)
                lg = json.loads(lpath.read_text(encoding="utf-8"))
                for e in lg["entries"]:
                    e["receipt"] = {"exit": 0, "output_sha256": "aaa"}
                lpath.write_text(json.dumps(lg, indent=2), encoding="utf-8")

                r_add = _run("lech", "add", "--kind", "metric", "--q", "Q2", "--nguong", "1", "--do", "2", "--chon", "1.5", "--ly-do", "ok", "--ledger-id", "M1", "--waiver-kind", "threshold_delta")
                self.assertEqual(r_add.returncode, 0, f"{label}: {r_add.stderr}")

                r_bkp = _run("lech", "hub-backup", "--file", "scripts/tdq_verify.py", "--reason", "qc hub fix", "--json")
                self.assertEqual(r_bkp.returncode, 0, f"{label}: {r_bkp.stderr}")
                bkp_obj = json.loads(r_bkp.stdout)
                self.assertIsInstance(bkp_obj["id"], int, label)
                expected_mode = "100644" if os.name == "nt" else "100755"
                self.assertEqual(bkp_obj["pre_edit_mode"], expected_mode, label)
                self.assertTrue(bkp_obj["backup_ref"].startswith(f"refs/tdq-backups/{slug}/"), label)

                st_qc_path = Path(tmp, "docs/tdq/state.json")
                st_qc_obj = json.loads(st_qc_path.read_text(encoding="utf-8"))
                st_qc_obj["phase"] = "qc"
                st_qc_path.write_text(json.dumps(st_qc_obj, indent=2), encoding="utf-8")
                write_file(tmp, "scripts/tdq_verify.py", "tampered\n")
                write_file(tmp, "src/a.py", "dirty = True\n")
                r_bac = _run("lech", "bac", str(bkp_obj["id"]), "--by", "revert hub")
                self.assertEqual(r_bac.returncode, 0, f"{label}: {r_bac.stderr}")
                self.assertIn("print('orig')", Path(tmp, "scripts/tdq_verify.py").read_text(encoding="utf-8"), label)
                self.assertEqual(Path(tmp, "src/a.py").read_text(encoding="utf-8"), "dirty = True\n", label)
                st_after = json.loads(Path(tmp, "docs/tdq/state.json").read_text(encoding="utf-8"))
                self.assertEqual(st_after["phase"], "implement", label)
                self.assertEqual(st_after["phase_history"][-1]["phase"], "implement", label)
                lg2 = json.loads(lpath.read_text(encoding="utf-8"))
                self.assertTrue(all(e.get("receipt") is None for e in lg2["entries"]), label)

                # Non-Hub glob invalidation wipes glob-matched allowed_files (src/**) and spares unrelated
                import tdq_state_lifecycle
                lg2["entries"] = [
                    {"id": "M1", "allowed_files": ["src/**"], "related_tests": [], "receipt": {"exit": 0}, "fallback_receipt": {"exit": 0}},
                    {"id": "M2", "allowed_files": ["other/**"], "related_tests": [], "receipt": {"exit": 0}, "fallback_receipt": None},
                ]
                lpath.write_text(json.dumps(lg2, indent=2), encoding="utf-8")
                tdq_state_lifecycle._invalidate_ledger_on_lech_bac(tmp, slug, "src/sub/mod.py")
                lg3 = json.loads(lpath.read_text(encoding="utf-8"))
                self.assertIsNone(lg3["entries"][0]["receipt"], label)
                self.assertIsNone(lg3["entries"][0]["fallback_receipt"], label)
                self.assertIsNotNone(lg3["entries"][1]["receipt"], label)


if __name__ == "__main__":
    unittest.main()
