#!/usr/bin/env python3
"""Deterministic Tier-1 Eval runner for TDQ Workflow v2.8.0 (M1..M13).

Supports `--dry-run`, `--only <comma-list>`, `--out <json-path>`, `--bin <path>`.
Zero model calls. Every subprocess probe enforces `start_new_session=True` and
unconditional process-group cleanup (`live_pgids == 0`). `TDQ_LOG=0` mutes stderr.
"""
from __future__ import annotations

import argparse
import ast
import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
PLUGIN_DIR = ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SCRIPTS = PLUGIN_DIR / "scripts"
DEFAULT_BIN = PLUGIN_DIR / "bin" / (
    "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch-darwin-arm64"
)
OFFLINE_CORPUS = ROOT / "evals" / "tdq-upgrade-offline.json"

CHECK_ORDER = (
    "hang_probes", "mcp_eof", "lease_parity", "rtk_latency", "memory_latency",
    "rtk_skips", "jit_budget", "offline_corpus", "addon_matrix", "monolith_loc",
    "win_linux_static", "binaries_ci",
)


def _log(msg: str) -> None:
    """Emit one ISO-8601 UTC diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"[{ts}] run_v280_eval: {msg}", file=sys.stderr)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes()) if path.is_file() else "0" * 64


def _clean_env(extra: Optional[Dict[str, str]] = None) -> Dict[str, str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra:
        env.update(extra)
    return env


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return round(ordered[idx], 3)


def _kill_pgid_and_reap(proc: Optional[subprocess.Popen[Any]], pgid: Optional[int]) -> None:
    if pgid is not None and os.name != "nt":
        try:
            os.killpg(pgid, signal.SIGKILL)
        except OSError:
            pass
    if proc is not None:
        for name in ("stdin", "stdout", "stderr"):
            stream = getattr(proc, name, None)
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        try:
            proc.wait(timeout=1.5)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except Exception:
                pass


def _count_live_markers(tracked_pgids: List[int], markers: List[str]) -> Tuple[int, List[int]]:
    alive: List[int] = []
    for pgid in sorted(set(tracked_pgids)):
        if os.name == "nt":
            continue
        try:
            os.killpg(pgid, 0)
            alive.append(pgid)
        except ProcessLookupError:
            pass
        except PermissionError:
            alive.append(pgid)
    if markers and os.name != "nt":
        try:
            out = subprocess.check_output(
                ["ps", "-axo", "pid,pgid,command"], text=True, timeout=2.0, stdin=subprocess.DEVNULL
            )
            my_pid = os.getpid()
            for line in out.splitlines():
                if any(m in line for m in markers):
                    parts = line.strip().split(None, 2)
                    if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                        if int(parts[0]) != my_pid and int(parts[1]) not in alive:
                            alive.append(int(parts[1]))
        except Exception:
            pass
    return len(alive), alive


def _kill_marked_processes(markers: List[str]) -> int:
    killed = 0
    if not markers or os.name == "nt":
        return 0
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid,command"], text=True, timeout=2.0, stdin=subprocess.DEVNULL
        )
        my_pid = os.getpid()
        for line in out.splitlines():
            if any(m in line for m in markers):
                parts = line.strip().split(None, 1)
                if parts and parts[0].isdigit() and int(parts[0]) != my_pid:
                    try:
                        os.kill(int(parts[0]), signal.SIGKILL)
                        killed += 1
                    except OSError:
                        pass
    except Exception:
        pass
    return killed


def _spawn_timed(
    cmd: List[str],
    cwd: Path,
    timeout_sec: float,
    tracked_pgids: List[int],
    *,
    keep_stdin_open: bool = False,
    stdin_payload: Optional[str] = None,
    extra_env: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    t0 = time.monotonic()
    proc: Optional[subprocess.Popen[str]] = None
    pgid: Optional[int] = None
    timed_out, rc, out_txt, err_txt = False, None, "", ""
    kwargs: Dict[str, Any] = {
        "cwd": str(cwd), "env": _clean_env(extra_env),
        "stdin": subprocess.PIPE if (keep_stdin_open or stdin_payload is not None) else subprocess.DEVNULL,
        "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True,
    }
    if os.name != "nt":
        kwargs["start_new_session"] = True
    try:
        proc = subprocess.Popen(cmd, **kwargs)
        pgid = proc.pid
        tracked_pgids.append(pgid)
        try:
            if keep_stdin_open:
                rc = proc.wait(timeout=timeout_sec)
                out_txt = proc.stdout.read() if proc.stdout else ""
                err_txt = proc.stderr.read() if proc.stderr else ""
            else:
                out_txt, err_txt = proc.communicate(input=stdin_payload, timeout=timeout_sec)
                rc = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
    finally:
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        _kill_pgid_and_reap(proc, pgid)
    return {"timed_out": timed_out, "rc": rc, "elapsed_ms": elapsed_ms, "stdout": out_txt, "stderr": err_txt}


def _run_hook_once(bin_path: Path, cwd: Path, event: str, flags: List[str], payload: str) -> Tuple[int, str, float]:
    t0 = time.perf_counter()
    res = subprocess.run(
        [str(bin_path), "--event", event, *flags],
        input=payload, text=True, capture_output=True, cwd=str(cwd),
        env=_clean_env(), timeout=5.0,
    )
    return res.returncode, res.stdout.strip(), (time.perf_counter() - t0) * 1000.0


def _probe_setsid_and_cpu(tmp: Path, markers: List[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    try:
        from tdq_test_process import OwnedProcessJob  # type: ignore
        marker = f"tdq_v280_setsid_{os.getpid()}_{int(time.time())}"
        markers.append(marker)
        code = (
            "import subprocess, sys, time; "
            f"subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(20) #{marker}'], "
            "start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
            "time.sleep(20)"
        )
        with OwnedProcessJob(tmp, timeout_seconds=0.4, env=_clean_env()) as job:
            res = job.run([sys.executable, "-B", "-c", code], phase="setsid_probe")
        survivors = _kill_marked_processes([marker])
        setsid_res = {"passed": bool(res.get("timed_out")) and survivors == 0,
                      "timed_out": res.get("timed_out"), "survivors_before_cleanup": survivors}
        with OwnedProcessJob(tmp, timeout_seconds=1.5, idle_timeout_seconds=0.25, compile_exemption_seconds=5.0, env=_clean_env()) as job:
            cpu_res = job.run([sys.executable, "-B", "-c", "import time; t=time.monotonic()+0.45\nwhile time.monotonic()<t: _=sum(i*i for i in range(8000))"], phase="cpu_probe")
        cpu_probe = {"passed": cpu_res.get("exit_code") == 0 and not cpu_res.get("idle_timed_out"),
                     "cpu_run_rc": cpu_res.get("exit_code"), "idle_timed_out": bool(cpu_res.get("idle_timed_out"))}
        return setsid_res, cpu_probe
    finally:
        if str(PLUGIN_SCRIPTS) in sys.path:
            sys.path.remove(str(PLUGIN_SCRIPTS))


def _check_hooks_json_timeouts() -> Dict[str, Any]:
    hooks = json.loads((PLUGIN_DIR / "hooks.json").read_text(encoding="utf-8"))
    total, timeouts, events = 0, 0, set()
    for group in hooks.values():
        if not isinstance(group, dict):
            continue
        for ev, entries in group.items():
            if ev == "enabled" or not isinstance(entries, list):
                continue
            events.add(ev)
            for item in entries:
                subs = item.get("hooks", [item]) if isinstance(item, dict) else []
                for sub in subs:
                    total += 1
                    t_val = sub.get("timeout") if isinstance(sub, dict) else None
                    if isinstance(t_val, (int, float)) and not isinstance(t_val, bool) and t_val > 0:
                        timeouts += 1
    passed = events == {"SessionStart", "PreToolUse", "Stop"} and total == 5 and timeouts == 5
    return {"passed": passed, "events": sorted(events), "entries": total, "timeouts": timeouts}


def check_hang_probes(bin_path: Path) -> Dict[str, Any]:
    """Run 5 real anti-hang probes with unconditional PGID cleanup."""
    tracked, markers = [], []
    with tempfile.TemporaryDirectory(prefix="tdq_v280_hang_") as td:
        tmp = Path(td)
        try:
            p_arg = _spawn_timed([str(bin_path), "unknown_v280_arg"], tmp, 0.8, tracked, keep_stdin_open=True)
            p_pipe = _spawn_timed([str(bin_path), "--event", "PreToolUse", "--profile", "guided", "--shell-guard"],
                                  tmp, 1.0, tracked, keep_stdin_open=True)
            p_setsid, p_cpu = _probe_setsid_and_cpu(tmp, markers)
            p_hooks = _check_hooks_json_timeouts()
        finally:
            _kill_marked_processes(markers)
            for pgid in tracked:
                _kill_pgid_and_reap(None, pgid)
    live_cnt, live_list = _count_live_markers(tracked, markers)
    probes = {
        "unknown_arg_rc2": {"passed": (not p_arg["timed_out"]) and p_arg["rc"] == 2 and p_arg["elapsed_ms"] <= 500.0, **p_arg},
        "open_stdin_pipe": {"passed": (not p_pipe["timed_out"]) and p_pipe["rc"] in (124, 2) and p_pipe["elapsed_ms"] <= 750.0, **p_pipe},
        "setsid_grandchild_sweep": p_setsid,
        "pgid_compile_cpu_exemption": p_cpu,
        "hooks_json_5_timeouts": p_hooks,
    }
    passed = all(v["passed"] for v in probes.values()) and live_cnt == 0
    return {"passed": passed, "live_pgids": live_cnt, "alive_pgids": live_list, "probes": probes}


def _run_mcp_eof_probe(cmd: List[str], marker: str, extra_env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    tracked: List[int] = []
    proc: Optional[subprocess.Popen[str]] = None
    pgid: Optional[int] = None
    ready, timed_out, rc = False, False, None
    t0 = time.monotonic()
    try:
        kwargs: Dict[str, Any] = {
            "cwd": str(ROOT), "env": _clean_env(extra_env),
            "stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True,
        }
        if os.name != "nt":
            kwargs["start_new_session"] = True
        proc = subprocess.Popen(cmd, **kwargs)
        pgid = proc.pid
        tracked.append(pgid)
        ready = (proc.stdout.readline().strip() == "READY") if proc.stdout else False
        if proc.stdin:
            proc.stdin.close()
        try:
            rc = proc.wait(timeout=2.5)
        except subprocess.TimeoutExpired:
            timed_out = True
    finally:
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        survivors = _kill_marked_processes([marker])
        _kill_pgid_and_reap(proc, pgid)
    live_cnt, _ = _count_live_markers(tracked, [marker])
    return {"passed": ready and (not timed_out) and survivors == 0 and live_cnt == 0,
            "ready": ready, "timed_out": timed_out, "rc": rc, "elapsed_ms": elapsed_ms,
            "survivors_before_cleanup": survivors, "live_pgids": live_cnt}


def check_mcp_eof(_bin_path: Path) -> Dict[str, Any]:
    """Verify tdq_mcp_launcher.mjs (lsp/caveman) & tdq_mcp_shrink.py EOF+200ms cleanup."""
    stub_code = (
        "import signal, subprocess, sys, time; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "marker = sys.argv[1]; "
        "subprocess.Popen([sys.executable, '-B', '-c', f'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(20) #{marker}'], "
        "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        "print('READY', flush=True); time.sleep(20)"
    )
    leader_exit_code = (
        "import signal, subprocess, sys; "
        "marker = sys.argv[1]; "
        "subprocess.Popen([sys.executable, '-B', '-c', f'import signal,time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(20) #{marker}'], "
        "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); "
        "print('READY', flush=True); sys.stdin.read(); sys.exit(0)"
    )
    with tempfile.TemporaryDirectory(prefix="tdq_v280_mcp_") as td:
        tmp = Path(td)
        stub = tmp / "stub.py"
        stub.write_text(stub_code, encoding="utf-8")
        exit_stub = tmp / "exit_stub.py"
        exit_stub.write_text(leader_exit_code, encoding="utf-8")
        m_lsp, m_cav, m_shr = f"mk_lsp_{os.getpid()}", f"mk_cav_{os.getpid()}", f"mk_shr_{os.getpid()}"
        m_cav_ex, m_shr_ex = f"mk_cav_ex_{os.getpid()}", f"mk_shr_ex_{os.getpid()}"
        wrap_sh = tmp / "lsp_wrap.sh"
        wrap_sh.write_text(f'#!/bin/sh\nexec "{sys.executable}" -B "{stub}" "{m_lsp}"\n', encoding="utf-8")
        wrap_sh.chmod(0o755)
        launcher = PLUGIN_SCRIPTS / "tdq_mcp_launcher.mjs"
        shrinker = PLUGIN_SCRIPTS / "tdq_mcp_shrink.py"
        node_bin = shutil.which("node") or "node"
        probes = {
            "launcher_lsp": _run_mcp_eof_probe([node_bin, str(launcher), "lsp"], m_lsp,
                                               {"TDQ_MCP_OVERRIDE_CMD": str(wrap_sh), "TDQ_MCP_EOF_GRACE_MS": "200"}),
            "launcher_caveman": _run_mcp_eof_probe([node_bin, str(launcher), "caveman", "--", sys.executable, "-B", str(stub), m_cav],
                                                   m_cav, {"TDQ_MCP_EOF_GRACE_MS": "200"}),
            "launcher_caveman_leader_exit": _run_mcp_eof_probe([node_bin, str(launcher), "caveman", "--", sys.executable, "-B", str(exit_stub), m_cav_ex],
                                                               m_cav_ex, {"TDQ_MCP_EOF_GRACE_MS": "200"}),
            "shrink_py": _run_mcp_eof_probe([sys.executable, "-B", str(shrinker), "--", sys.executable, "-B", str(stub), m_shr],
                                            m_shr, {"TDQ_MCP_EOF_GRACE_S": "0.2"}),
            "shrink_py_leader_exit": _run_mcp_eof_probe([sys.executable, "-B", str(shrinker), "--", sys.executable, "-B", str(exit_stub), m_shr_ex],
                                                        m_shr_ex, {"TDQ_MCP_EOF_GRACE_S": "0.2"}),
        }
    passed = all(v["passed"] for v in probes.values())
    return {"passed": passed, "live_pgids": sum(v["live_pgids"] for v in probes.values()), "probes": probes}


def _seed_lease_file(
    leases_dir: Path,
    name: str,
    pid: int,
    expires_at: float,
    pid_start_time: Optional[str] = None,
) -> Path:
    path = leases_dir / f"{name}.json"
    payload: Dict[str, Any] = {
        "lease_id": name, "owner": f"worker-{pid}", "pid": pid, "expires_at": expires_at, "ttl_sec": 10,
    }
    if pid_start_time:
        payload["pid_start_time"] = pid_start_time
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def check_lease_parity(bin_path: Path) -> Dict[str, Any]:
    """Verify Rust tdq lease <-> Python tdq_lease.py live-PID reclaim parity."""
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    live_proc: Optional[subprocess.Popen[str]] = None
    live_pgid: Optional[int] = None
    try:
        import tdq_lease  # type: ignore
        with tempfile.TemporaryDirectory(prefix="tdq_v280_lease_") as td:
            tmp = Path(td)
            dead_child = subprocess.Popen([sys.executable, "-B", "-c", "pass"])
            dead_pid = dead_child.pid
            dead_child.wait(timeout=3)
            live_proc = subprocess.Popen(
                [sys.executable, "-B", "-c", "import time; time.sleep(20)"],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                start_new_session=(os.name != "nt"),
            )
            live_pgid = live_proc.pid
            leases_dir = tmp / "docs" / "tdq" / "leases"
            leases_dir.mkdir(parents=True, exist_ok=True)
            past = time.time() - 60.0
            live_start = tdq_lease._process_start_time(live_proc.pid)
            dead_f = _seed_lease_file(leases_dir, "dead-task", dead_pid, past)
            live_f = _seed_lease_file(leases_dir, "live-task", live_proc.pid, past, pid_start_time=live_start)
            rust_rec = subprocess.run([str(bin_path), "tdq", "lease", "reclaim", "--cwd", str(tmp)],
                                      capture_output=True, text=True, env=_clean_env(), timeout=5)
            dead_r, live_r = (not dead_f.exists()), live_f.exists()
            dead_py_f = _seed_lease_file(leases_dir, "dead-task-py", dead_pid, past)
            with contextlib.redirect_stdout(io.StringIO()):
                py_rc = tdq_lease.main(["reclaim", "--cwd", str(tmp)])
            dead_p, live_p = (not dead_py_f.exists()), live_f.exists()
            passed = rust_rec.returncode == 0 and py_rc == 0 and dead_r and live_r and dead_p and live_p and bool(live_start)
            return {"passed": passed, "dead_reclaimed_rust": dead_r, "live_preserved_rust": live_r,
                    "dead_reclaimed_py": dead_p, "live_preserved_py": live_p, "pid_start_time_bound": bool(live_start)}
    finally:
        _kill_pgid_and_reap(live_proc, live_pgid)
        if str(PLUGIN_SCRIPTS) in sys.path:
            sys.path.remove(str(PLUGIN_SCRIPTS))


def check_rtk_latency(bin_path: Path) -> Dict[str, Any]:
    """Run 5x20 AB/BA PreToolUse latency benchmark (p95 <= 15 ms, fast-path < 0.5 ms internal)."""
    with tempfile.TemporaryDirectory(prefix="tdq_v280_rtk_lat_") as td:
        tmp = Path(td)
        (tmp / "docs" / "tdq").mkdir(parents=True)
        (tmp / "docs" / "tdq" / "state.json").write_text(
            json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-bench", "phase": "implement", "lane": "full"}),
            encoding="utf-8",
        )
        pay_a = json.dumps({"cwd": str(tmp), "sessionId": "rtk-b", "toolCall": {"name": "run_command", "arguments": {"CommandLine": "echo baseline"}}})
        pay_b = json.dumps({"cwd": str(tmp), "sessionId": "rtk-b", "toolCall": {"name": "run_command", "arguments": {"CommandLine": "cargo test"}}})
        _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"], pay_a)
        _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"], pay_b)
        times_a: List[float] = []
        times_b: List[float] = []
        rewritten_b, errors = 0, 0
        for batch in range(1, 6):
            order = ("A", "B") if batch % 2 == 1 else ("B", "A")
            for _ in range(20):
                for var in order:
                    rc, out, ms = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"],
                                                 pay_a if var == "A" else pay_b)
                    if rc != 0:
                        errors += 1
                    if var == "A":
                        times_a.append(ms)
                    else:
                        times_b.append(ms)
                        if "rtk " in out:
                            rewritten_b += 1
    all_t = times_a + times_b
    p50_a, p95_a = _percentile(times_a, 0.50), _percentile(times_a, 0.95)
    p50_b, p95_b = _percentile(times_b, 0.50), _percentile(times_b, 0.95)
    overall_p95 = _percentile(all_t, 0.95)
    fast_delta = round(p50_b - p50_a, 3)
    passed = errors == 0 and overall_p95 <= 15.0 and p95_b <= 15.0 and rewritten_b == 100 and fast_delta < 2.0
    return {
        "passed": passed, "batches": 5, "samples_per_batch": 20, "errors": errors,
        "a_p50_ms": p50_a, "a_p95_ms": p95_a, "b_p50_ms": p50_b, "b_p95_ms": p95_b,
        "overall_p95_ms": overall_p95, "fast_path_delta_p50_ms": fast_delta, "b_rewritten_count": rewritten_b,
    }


def check_memory_latency(bin_path: Path) -> Dict[str, Any]:
    """Benchmark native `tdq memory show` p50 < 3.0 ms over 20 runs."""
    with tempfile.TemporaryDirectory(prefix="tdq_v280_mem_") as td:
        tmp = Path(td)
        (tmp / "docs" / "tdq" / "memory").mkdir(parents=True)
        (tmp / "docs" / "tdq" / "state.json").write_text(
            json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-mem", "phase": "analyze"}),
            encoding="utf-8",
        )
        (tmp / "docs" / "tdq" / "memory" / "project-memory.json").write_text(
            json.dumps({
                "schema_version": 1, "scope": "project",
                "entries": [{
                    "id": "mem-probe1", "kind": "decision", "domain_id": "code-build",
                    "key": "probe", "summary": "probe entry", "source": "settled_doc",
                    "confidence": 0.85, "pinned": False, "use_count": 0, "ttl_days": 90,
                    "created_at": "2026-12-14T10:00:00+00:00", "last_used_at": "2026-12-14T10:00:00+00:00",
                }],
            }),
            encoding="utf-8",
        )
        subprocess.run([str(bin_path), "tdq", "memory", "show", "--cwd", str(tmp)],
                       stdin=subprocess.DEVNULL, capture_output=True, env=_clean_env(), timeout=5)
        samples: List[float] = []
        errors = 0
        for _ in range(20):
            t0 = time.perf_counter()
            res = subprocess.run([str(bin_path), "tdq", "memory", "show", "--cwd", str(tmp)],
                                 stdin=subprocess.DEVNULL, capture_output=True, env=_clean_env(), timeout=5)
            samples.append((time.perf_counter() - t0) * 1000.0)
            if res.returncode != 0:
                errors += 1
    p50_ms, p95_ms = _percentile(samples, 0.50), _percentile(samples, 0.95)
    return {"passed": errors == 0 and p50_ms < 3.0, "samples": 20, "errors": errors, "p50_ms": p50_ms, "p95_ms": p95_ms}


def check_rtk_skips(bin_path: Path) -> Dict[str, Any]:
    """Verify git grep, pytest --json, node --test, tdq_*, QC role skip RTK; cargo/pytest/ruff rewrite."""
    with tempfile.TemporaryDirectory(prefix="tdq_v280_skips_") as td:
        tmp = Path(td)
        (tmp / "docs" / "tdq").mkdir(parents=True)
        (tmp / "docs" / "tdq" / "state.json").write_text(
            json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-skip", "phase": "implement", "lane": "full"}),
            encoding="utf-8",
        )
        cases = [
            ("skip_git_grep", "git grep read_payload", None, False),
            ("skip_pytest_json", "pytest --json", None, False),
            ("skip_node_test", "node --test", None, False),
            ("skip_tdq_script", "python3 scripts/tdq_state.py next", None, False),
            ("skip_qc_role", "pytest -q", "tdq-qc-tester", False),
            ("rewrite_cargo_test", "cargo test", None, True),
            ("rewrite_pytest", "pytest -q", None, True),
            ("rewrite_ruff", "ruff check .", None, True),
        ]
        results: Dict[str, Any] = {}
        for label, cmd, role, expect_rw in cases:
            body: Dict[str, Any] = {"cwd": str(tmp), "sessionId": "skip-eval",
                                    "toolCall": {"name": "run_command", "arguments": {"CommandLine": cmd}}}
            if role:
                body["agent_type"] = role
            rc, out, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"], json.dumps(body))
            rewritten = "rtk " in out and '"overwrite"' in out
            results[label] = {"passed": rc == 0 and rewritten == expect_rw, "rewritten": rewritten, "expected": expect_rw}
    return {"passed": all(v["passed"] for v in results.values()), "cases": results}


def check_jit_budget(_bin_path: Path) -> Dict[str, Any]:
    """Verify AGENTS.md <= 2,150 B, token_budget.py --check, and Phase 1 JIT <= 24 KB / 7,500 tok."""
    agents = PLUGIN_DIR / "rules" / "AGENTS.md"
    agents_bytes = len(agents.read_bytes()) if agents.is_file() else 999999
    tb_script = str(PLUGIN_SCRIPTS / "token_budget.py")
    tb_res = subprocess.run([sys.executable, "-B", "-X", "utf8", tb_script, "--check", "--goc", str(ROOT)],
                            cwd=str(ROOT), capture_output=True, text=True, env=_clean_env(), timeout=15)
    jit_res = subprocess.run([sys.executable, "-B", "-X", "utf8", tb_script, "--phase1-jit", "--goc", str(ROOT)],
                             cwd=str(ROOT), capture_output=True, text=True, env=_clean_env(), timeout=15)
    jit_data = json.loads(jit_res.stdout) if jit_res.returncode == 0 and jit_res.stdout.strip() else {}
    total_bytes = int(jit_data.get("jit_phase1_bytes", 999999))
    total_tokens = int(jit_data.get("jit_phase1_tokens", 999999))
    passed = (
        agents_bytes <= 2150
        and tb_res.returncode == 0
        and bool(jit_data.get("ok"))
        and total_bytes <= 24576
        and total_tokens <= 7500
    )
    return {
        "passed": passed, "agents_bytes": agents_bytes, "token_budget_rc": tb_res.returncode,
        "phase1_jit_bytes": total_bytes, "phase1_jit_tokens": total_tokens,
        "worst_stage": jit_data.get("worst_stage"),
    }


def _eval_offline_parser_and_hooks(bin_path: Path, case: Dict[str, Any], tmp: Path) -> bool:
    cid, inp = case["id"], case["input"]
    if cid in ("P01", "P02", "P03", "P04"):
        phase = "analyze"
        (tmp / "docs" / "tdq" / "state.json").write_text(
            json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-off", "phase": phase, "lane": "full"}),
            encoding="utf-8",
        )
        tname = "PowerShell" if inp.get("tool") == "PowerShell" else "run_command"
        pay = json.dumps({"cwd": str(tmp), "sessionId": f"off-{cid}", "toolCall": {"name": tname, "arguments": {"CommandLine": inp["command"]}}})
        rc, out, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"], pay)
        if cid == "P02":
            tf = tmp / "docs" / "tdq" / ".tdq-runtime" / "turns-off-P02.jsonl"
            return rc == 0 and ("khai_niem" not in (tf.read_text(encoding="utf-8") if tf.exists() else ""))
        if cid == "P04":
            try:
                toks = shlex.split(inp["command"])
                if len(toks) >= 3 and toks[0] in ("bash", "sh"):
                    shlex.split(toks[2])
                return False
            except ValueError:
                return rc == 0 and '"overwrite"' not in out
        return rc == 0 and '"decision":"allow"' in out
    if cid in ("H01", "H02"):
        raw = json.dumps(inp["payload"])
        rc, out, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--edit-guard"], raw)
        return rc == 0 and '"decision":"deny"' not in out
    if cid == "H03":
        (tmp / "docs" / "tdq" / "state.json").write_text(
            json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-off", "phase": "plan", "plan_approved": False}),
            encoding="utf-8",
        )
        pay = json.dumps({"session_id": "off-h03", "user_prompt": inp["prompt"], "origin": inp.get("origin")})
        rc, _, _ = _run_hook_once(bin_path, tmp, "UserPromptSubmit", [], pay)
        st = json.loads((tmp / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
        return rc == 0 and st.get("plan_approved") is False
    return False


def _eval_offline_identity_case(cid: str, tmp: Path, tdq_state: Any) -> bool:
    base = "# Plan\n\n## Tasks\n\n- [ ] **T1.1** Task\n  - Req: M1\n  - Chạm: `a.py`\n  - Test: `pytest -q`\n"
    p = tmp / f"plan_{cid}.md"
    p.write_text(base, encoding="utf-8")
    sha_before = tdq_state.canonical_plan_sha256(str(p))
    if cid == "I01":
        p.write_text(base.replace("- [ ]", "- [x]"), encoding="utf-8")
        return tdq_state.canonical_plan_sha256(str(p)) == sha_before
    if cid == "I02":
        p.write_text(base.replace("pytest -q", "pytest -k fail"), encoding="utf-8")
        return tdq_state.canonical_plan_sha256(str(p)) != sha_before
    p.write_text(base + "\nLegacy note [x]\n", encoding="utf-8")
    return tdq_state.canonical_plan_sha256(str(p)) != sha_before


def _eval_offline_e02_scope(tdq_eval_contract: Any) -> bool:
    cell = {"host": "fixture", "model": "eval-v1", "permission_profile": "isolated",
            "tool_aliases": {"shell": ["Bash"]}, "cache_profile": "cold"}
    plan = tdq_eval_contract.create_eval_plan(
        plan_version="v1", experiment_id="exp-e02", targets={"skills/a/SKILL.md": "a" * 64},
        base_identity="b" * 40, candidate_identity="c" * 64, change_kind="behavioral",
        hypothesis="scope", evaluation_kind="mechanism", corpus_id="c1",
        dev_cases_sha256="d" * 64, holdout_cases_sha256="e" * 64, rubric_version="v1",
        scorer_version="v1", expected_triggers=["T1.2"], negative_cases=[],
        required_metrics=["trigger_accuracy", "outcome_quality", "efficiency_metrics"],
        cells=[cell], repetitions=1, order_policy="AB_BA", thresholds={"min_pairs": 1},
    )
    row = dict(cell, case_id="T1.1", repetition=1, variant="A",
               experiment_hash=tdq_eval_contract.compute_experiment_hash(plan),
               trial_id="t1", raw_trace_sha256="1" * 64, outcome_sha256="2" * 64, provenance="synthetic/offline",
               expected_trigger=True, observed_trigger=True, trigger_provenance="ev", execution_status="completed",
               passed=True, score=1.0, checks={"ok": True},
               tokens={"input_tokens": 1, "output_tokens": 1, "cache_read_tokens": 0, "cache_write_tokens": 0})
    gate = tdq_eval_contract.check_eval_gate(plan, stage="pre_report", actual_target_hashes=plan["targets"], evidence_records=[row])
    return gate["verdict"] == "INCOMPLETE" and gate["passed"] is False


def _eval_offline_identity_eval_retrieval(case: Dict[str, Any], tmp: Path) -> bool:
    cid, inp = case["id"], case["input"]
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import skill_inventory  # type: ignore
        import tdq_eval_contract  # type: ignore
        import tdq_eval_hosts  # type: ignore
        import tdq_state  # type: ignore

        if cid in ("I01", "I02", "I03"):
            return _eval_offline_identity_case(cid, tmp, tdq_state)
        if cid in ("E01", "E03"):
            parsed = tdq_eval_hosts.parse_trace_stream([json.dumps(x) for x in inp["trace"]])
            norm = tdq_eval_contract.normalize_trial_metrics(parsed)
            return norm["outcome_quality"]["passed"] is not True and parsed.get("execution_status") in (
                ("failed",) if cid == "E03" else ("incomplete", "missing")
            )
        if cid == "E02":
            return _eval_offline_e02_scope(tdq_eval_contract)
        sdir = tmp / ".agents" / "skills" / f"s-{cid.lower()}"
        sdir.mkdir(parents=True, exist_ok=True)
        (sdir / "SKILL.md").write_text(f"---\nname: s-{cid.lower()}\ndescription: {inp['description']}\n---\nBody\n", encoding="utf-8")
        recs = skill_inventory.inventory_records(str(tmp), home=str(tmp), use_agy_cli=False)
        filt, _ = skill_inventory._filter(recs, inp["query"])
        matched = skill_inventory.match_skills(recs, inp["query"], include_framework=True)
        return any(x[0] == f"s-{cid.lower()}" for x in filt) or any(m["name"] == f"s-{cid.lower()}" for m in matched["matches"])
    finally:
        if str(SCRIPTS_DIR) in sys.path:
            sys.path.remove(str(SCRIPTS_DIR))


def _delta_rust_state_and_hooks(bin_path: Path, tmp: Path) -> Dict[str, bool]:
    out: Dict[str, bool] = {}
    (tmp / "docs" / "tdq" / "plan").mkdir(parents=True)
    plan_f = tmp / "docs" / "tdq" / "plan" / "2026-12-14-0100-d.md"
    txt_a = "# Plan A\nTop note A\n\n## Tasks\n- [ ] **T1.1** ok\n"
    txt_b = "# Plan B\nTop note B\n\n## Tasks\n- [ ] **T1.1** ok\n"
    plan_f.write_text(txt_a, encoding="utf-8")
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    try:
        import tdq_state_gates  # type: ignore
        h1 = tdq_state_gates.canonical_plan_sha256_text(txt_a)
        h2 = tdq_state_gates.canonical_plan_sha256_text(txt_b)
    finally:
        if str(PLUGIN_SCRIPTS) in sys.path:
            sys.path.remove(str(PLUGIN_SCRIPTS))
    (tmp / "docs" / "tdq" / "state.json").write_text(
        json.dumps({
            "schema_version": 6, "active_request": "2026-12-14-0100-d",
            "phase": "implement", "lane": "full", "spec_approved": True,
            "plan_approved": True, "plan_file": "docs/tdq/plan/2026-12-14-0100-d.md",
            "plan_sha256": h1,
        }), encoding="utf-8",
    )
    plan_f.write_text(txt_b, encoding="utf-8")
    pay_drift = json.dumps({"cwd": str(tmp), "sessionId": "d-top", "toolCall": {"name": "edit_file", "arguments": {"TargetFile": str(tmp / "src.py")}}})
    rc_d, out_d, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--edit-guard"], pay_drift)
    out["canonical_plan_top_edit"] = h1 != h2 and rc_d == 0 and '"decision":"deny"' in out_d
    (tmp / "docs" / "tdq" / "state.json").write_text(
        json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-d", "phase": "analyze", "lane": "full"}), encoding="utf-8"
    )
    subprocess.run([str(bin_path), "tdq", "state", "set", "secondary_lenses=cto,code-build,security", "--cwd", str(tmp)],
                   capture_output=True, text=True, env=_clean_env(), timeout=5)
    st = json.loads((tmp / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    out["secondary_lenses_keep_security"] = "security" in (st.get("secondary_lenses") or [])
    pay_r = json.dumps({"cwd": str(tmp), "sessionId": "d-r", "toolCall": {"name": "run_command", "arguments": {"CommandLine": "python3 -c \"print(open('docs/tdq/.tdq-runtime/spec-ledger-x.json').read())\""}}})
    rc_r, out_r, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--shell-guard"], pay_r)
    out["pretooluse_allow_open_read"] = rc_r == 0 and '"decision":"allow"' in out_r
    (tmp / "docs" / "tdq" / "state.json").write_text(
        json.dumps({"schema_version": 6, "active_request": "2026-12-14-0100-d", "phase": "qc", "lane": "full"}), encoding="utf-8"
    )
    pay_rev = json.dumps({"cwd": str(tmp), "sessionId": "d-rev", "agent_type": "tdq-reviewer",
                          "toolCall": {"name": "write_file", "arguments": {"TargetFile": str(tmp / "docs" / "tdq" / "artifacts" / "2026-12-14-0100-d" / "note.md")}}})
    rc_rev, out_rev, _ = _run_hook_once(bin_path, tmp, "PreToolUse", ["--profile", "guided", "--edit-guard"], pay_rev)
    out["reviewer_readonly_deny"] = rc_rev == 0 and '"decision":"deny"' in out_rev
    return out


def _eval_fixed_bug_deltas(bin_path: Path) -> Dict[str, Any]:
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import tdq_eval_hosts  # type: ignore
        import tdq_skill_eval  # type: ignore
        with tempfile.TemporaryDirectory(prefix="tdq_v280_delta_") as td:
            deltas = _delta_rust_state_and_hooks(bin_path, Path(td))
            parsed_agy = tdq_eval_hosts.parse_trace_stream([
                json.dumps({"type": "system", "model": "gemini-4-hydrogen-xhigh"}),
                json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "OK"}]}}),
                json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "OK"}),
            ], host="antigravity")
            deltas["agy_stream_json_parse"] = parsed_agy.get("execution_status") == "completed" and parsed_agy.get("host") == "antigravity"
            corpus_d = json.loads((ROOT / "evals" / "skill-quality" / "corpus.json").read_text(encoding="utf-8"))
            deltas["corpus_splits_loader"] = len(tdq_skill_eval._extract_corpus_cases(corpus_d)) >= 12
    finally:
        if str(SCRIPTS_DIR) in sys.path:
            sys.path.remove(str(SCRIPTS_DIR))
    return {"passed": all(deltas.values()), "passed_count": sum(1 for v in deltas.values() if v),
            "total_count": len(deltas), "cases": deltas}


def check_offline_corpus(bin_path: Path) -> Dict[str, Any]:
    """Execute all 16 invariant cases in tdq-upgrade-offline.json plus fixed-bug delta checks."""
    corpus = json.loads(OFFLINE_CORPUS.read_text(encoding="utf-8"))
    inv_results: Dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="tdq_v280_off_") as td:
        tmp = Path(td)
        (tmp / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True)
        for case in corpus["cases"]:
            cid = case["id"]
            if case["group"] in ("parser", "hooks"):
                ok = _eval_offline_parser_and_hooks(bin_path, case, tmp)
            else:
                ok = _eval_offline_identity_eval_retrieval(case, tmp)
            inv_results[cid] = {"passed": bool(ok), "group": case["group"], "split": case["split"]}
    invariant_diff = sum(1 for v in inv_results.values() if not v["passed"])
    deltas = _eval_fixed_bug_deltas(bin_path)
    passed = len(inv_results) == 16 and invariant_diff == 0 and deltas["passed"]
    return {
        "passed": passed, "invariant_total": len(inv_results), "invariant_diff": invariant_diff,
        "invariant_cases": inv_results, "fixed_bug_delta_cases": deltas,
    }


def _check_addon_scripts_and_py39(bin_path: Path) -> Dict[str, Any]:
    results: Dict[str, Any] = {}
    six_scripts = [
        PLUGIN_SCRIPTS / "doc_lint.py", PLUGIN_SCRIPTS / "tdq_lsp.py",
        PLUGIN_SCRIPTS / "tdq_setup.py", PLUGIN_SCRIPTS / "tdq_team.py",
        SCRIPTS_DIR / "setup_status.py", SCRIPTS_DIR / "tdq_runtime_bench.py",
    ]
    py39 = "/usr/bin/python3"
    py39_ok = True
    for sp in six_scripts:
        comp = subprocess.run([py39, "-B", "-m", "py_compile", str(sp)], capture_output=True, text=True, timeout=5)
        imp = subprocess.run([py39, "-B", "-c", f"import sys; sys.path.insert(0, {str(PLUGIN_SCRIPTS)!r}); sys.path.insert(0, {str(SCRIPTS_DIR)!r}); import {sp.stem}"],
                             capture_output=True, text=True, env=_clean_env(), timeout=8)
        if comp.returncode != 0 or imp.returncode != 0:
            py39_ok = False
    results["python_3_9_6"] = py39_ok
    sync = subprocess.run([sys.executable, "-B", "-X", "utf8", str(SCRIPTS_DIR / "sync_plugin_scripts.py"), "--check"],
                          cwd=str(ROOT), capture_output=True, text=True, env=_clean_env(), timeout=10)
    results["sync_plugin_scripts"] = sync.returncode == 0
    manifest = json.loads((PLUGIN_DIR / "manifest.json").read_text(encoding="utf-8"))
    disk_scripts = {p.name for p in PLUGIN_SCRIPTS.iterdir() if p.is_file() and p.suffix in (".py", ".mjs")}
    man_scripts = set(manifest.get("scripts") or [])
    results["manifest_complete"] = disk_scripts.issubset(man_scripts) and man_scripts.issubset(disk_scripts)
    arch = subprocess.run([str(bin_path), "tdq", "archify", "status", "--json"],
                          cwd=str(ROOT), capture_output=True, text=True, env=_clean_env(), timeout=10)
    results["archify"] = arch.returncode == 0
    return results


def _verify_seatbelt_sandbox(tmp: Path) -> bool:
    sb_py = PLUGIN_SCRIPTS / "tdq_sandbox.py"
    sb_rs = ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "sandbox.rs"
    if not (sb_py.is_file() and sb_rs.is_file()):
        return False
    if sys.platform != "darwin":
        return True
    import tdq_sandbox  # type: ignore
    fake_home = tmp / "fake_home"
    chrome_dir = fake_home / "Library" / "Application Support" / "Google" / "Chrome"
    tdq_dir = fake_home / ".tdq"
    chrome_dir.mkdir(parents=True, exist_ok=True)
    tdq_dir.mkdir(parents=True, exist_ok=True)
    cookie_file = chrome_dir / "Cookies"
    cookie_file.write_text("secret-cookie", encoding="utf-8")
    env_override = dict(_clean_env(), HOME=str(fake_home))
    probe_code = (
        "import os, pathlib, sys; "
        "assert os.environ.get('RTK_DISABLED')=='1' and os.environ.get('TDQ_RTK')=='0'; "
        f"p_c = pathlib.Path({str(cookie_file)!r}); "
        f"p_t = pathlib.Path({str(tdq_dir / 'probe.tmp')!r}); "
        "denied_read = False\n"
        "try:\n p_c.read_text()\nexcept PermissionError:\n denied_read = True\n"
        "denied_write = False\n"
        "try:\n p_t.write_text('x')\nexcept PermissionError:\n denied_write = True\n"
        "assert denied_read and denied_write, f'read={denied_read} write={denied_write}'"
    )
    if hasattr(tdq_sandbox, "run_sandboxed"):
        sr = tdq_sandbox.run_sandboxed(
            [sys.executable, "-B", "-c", probe_code],
            workspace_root=tmp,
            extra_rw_dirs=[fake_home],
            env=env_override,
            timeout_seconds=10.0,
        )
        return bool(sr.get("ok")) and sr.get("exit_code") == 0
    return False


def _check_addon_integrations_and_sandbox(bin_path: Path) -> Dict[str, Any]:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))
    results: Dict[str, Any] = {}
    try:
        import caveman_config  # type: ignore
        import lsp_module  # type: ignore
        import mcp_policy  # type: ignore
        import rtk_integration  # type: ignore
        import tdq_graphify  # type: ignore
        import tdq_mcp_shrink  # type: ignore

        node_bin = shutil.which("node") or "node"
        nc = subprocess.run([node_bin, "--check", str(PLUGIN_SCRIPTS / "tdq_mcp_launcher.mjs")],
                            capture_output=True, text=True, timeout=5)
        with tempfile.TemporaryDirectory(prefix="tdq_v280_add_") as td:
            tmp = Path(td)
            (tmp / ".tdq").mkdir(parents=True, exist_ok=True)
            (tmp / ".tdq" / "caveman.json").write_text('{"mute_prompt": true}', encoding="utf-8")
            cfg = caveman_config.load_config(home=str(tmp))
            shr = tdq_mcp_shrink.transform_rpc_response(
                {"jsonrpc": "2.0", "id": 1, "result": {"tools": [{"name": "t", "description": "A. B.", "inputSchema": {"type": "object", "required": ["x"]}}]}},
                "tools/list",
            )
            call_msg = {"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "ok"}]}}
            call_ok = tdq_mcp_shrink.transform_rpc_response(call_msg, "tools/call") == call_msg
            results["caveman"] = nc.returncode == 0 and bool(cfg.get("prompt_muted")) and shr["result"]["tools"][0]["inputSchema"]["required"] == ["x"] and call_ok
            results["rtk"] = "grep" in rtk_integration.REQUIRED_EXCLUDE_COMMANDS and "rg" in rtk_integration.REQUIRED_EXCLUDE_COMMANDS
            results["lsp"] = any(".gemini/config/mcp_config.json" in p.replace("\\", "/") for p in lsp_module._agy_mcp_candidate_files())
            results["graphify"] = tdq_graphify.freshness(tmp).stale is True
            dt_src = (PLUGIN_SCRIPTS / "tdq_devtool_mcp.py").read_text(encoding="utf-8")
            policy = json.loads((PLUGIN_SCRIPTS / "defaults" / "mcp-policy.default.json").read_text(encoding="utf-8"))
            results["devtools_mcp"] = ".gemini/antigravity/mcp_config.json" not in dt_src and mcp_policy.classify_tool_tier("chrome-devtools", "type_text", policy) == "write"
            results["seatbelt_sandbox"] = _verify_seatbelt_sandbox(tmp)
    except Exception as exc:
        results["error"] = str(exc)
    finally:
        if str(PLUGIN_SCRIPTS) in sys.path:
            sys.path.remove(str(PLUGIN_SCRIPTS))
    return results


def check_addon_matrix(bin_path: Path) -> Dict[str, Any]:
    """Verify Caveman, RTK, LSP, Graphify, Archify, DevTools MCP, Py 3.9.6, sync, manifest, Sandbox."""
    part1 = _check_addon_scripts_and_py39(bin_path)
    part2 = _check_addon_integrations_and_sandbox(bin_path)
    merged = {**part1, **part2}
    required = ("caveman", "rtk", "lsp", "graphify", "archify", "devtools_mcp",
                "python_3_9_6", "sync_plugin_scripts", "manifest_complete", "seatbelt_sandbox")
    passed = all(merged.get(k) is True for k in required)
    return {"passed": passed, "matrix": merged}


def _consume_rust_raw_string(src: str, i: int) -> Optional[Tuple[str, int]]:
    m = re.match(r"b?r(#*)\"", src[i:])
    if not m:
        return None
    hashes = m.group(1)
    start_body = i + len(m.group(0))
    end_tok = '"' + hashes
    end_idx = src.find(end_tok, start_body)
    end_pos = (end_idx + len(end_tok)) if end_idx >= 0 else len(src)
    masked = "".join("\n" if c == "\n" else " " for c in src[i:end_pos])
    return masked, end_pos


def _consume_rust_char_or_str(src: str, i: int) -> Tuple[str, int]:
    if src[i] == "'":
        m = re.match(r"'(?:\\.|[^'\\\n])'", src[i:])
        if m:
            return " " * len(m.group(0)), i + len(m.group(0))
        return "'", i + 1
    out = [" "]
    j = i + 1
    while j < len(src) and src[j] != '"':
        if src[j] == "\\" and j + 1 < len(src):
            out.append("\n" if src[j + 1] == "\n" else " ")
            out.append(" ")
            j += 2
        else:
            out.append("\n" if src[j] == "\n" else " ")
            j += 1
    if j < len(src):
        out.append(" ")
        j += 1
    return "".join(out), j


def _strip_rust_strings_and_comments(src: str) -> str:
    out: List[str] = []
    i, n, blk_depth = 0, len(src), 0
    while i < n:
        ch = src[i]
        if blk_depth > 0:
            if src[i:i + 2] == "/*":
                blk_depth += 1; out.append("  "); i += 2
            elif src[i:i + 2] == "*/":
                blk_depth -= 1; out.append("  "); i += 2
            else:
                out.append("\n" if ch == "\n" else " "); i += 1
            continue
        if src[i:i + 2] == "//":
            end = src.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i)); i = end
        elif src[i:i + 2] == "/*":
            blk_depth = 1; out.append("  "); i += 2
        elif ch in ("r", "b") and (raw_res := _consume_rust_raw_string(src, i)) is not None:
            out.append(raw_res[0]); i = raw_res[1]
        elif ch in ('"', "'"):
            piece, i = _consume_rust_char_or_str(src, i)
            out.append(piece)
        else:
            out.append(ch); i += 1
    return "".join(out)


def _measure_rust_fn_end(lines: List[str], start_idx: int, start_depth: int) -> Tuple[int, int, Optional[int]]:
    depth, j, opened, seen_semi = start_depth, start_idx, False, False
    while j < len(lines):
        for c in lines[j]:
            if c == "{":
                depth += 1; opened = True
            elif c == "}":
                depth -= 1
            elif c == ";" and not opened:
                seen_semi = True
        if seen_semi and not opened:
            return j, depth, None
        if opened and depth == start_depth:
            return j, depth, (j + 1) - (start_idx + 1) + 1
        j += 1
    return len(lines) - 1, depth, None


def _rust_prod_fn_over_50(path: Path) -> List[Dict[str, Any]]:
    lines = _strip_rust_strings_and_comments(path.read_text(encoding="utf-8")).splitlines()
    violations: List[Dict[str, Any]] = []
    depth, skip_test_depth, i, pending_cfg_test = 0, None, 0, False
    fn_re = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+|unsafe\s+|const\s+|extern\s+(?:\"[^\"]*\"\s+)?)?fn\s+([A-Za-z_][A-Za-z0-9_]*)")
    while i < len(lines):
        ln = lines[i]
        if skip_test_depth is not None:
            depth += ln.count("{") - ln.count("}")
            if depth < skip_test_depth:
                skip_test_depth = None
            i += 1
            continue
        if "#[cfg(test)]" in ln:
            pending_cfg_test = True
        elif pending_cfg_test and "mod " in ln and "{" in ln:
            depth += ln.count("{") - ln.count("}")
            skip_test_depth = depth
            pending_cfg_test = False
            i += 1
            continue
        elif pending_cfg_test and ";" in ln and "{" not in ln:
            pending_cfg_test = False
            i += 1
            continue
        m = fn_re.match(ln)
        if m:
            is_cfg_test_fn = pending_cfg_test
            pending_cfg_test = False
            end_idx, depth, loc = _measure_rust_fn_end(lines, i, depth)
            if not is_cfg_test_fn and loc is not None and loc > 50:
                violations.append({"file": str(path.relative_to(ROOT)), "fn": m.group(1), "loc": loc})
            i = end_idx + 1
            continue
        depth += ln.count("{") - ln.count("}")
        i += 1
    return violations


def check_monolith_loc(_bin_path: Path) -> Dict[str, Any]:
    """Check 0 production functions > 50 LOC across the 5 split monoliths."""
    violations: List[Dict[str, Any]] = []
    missing_splits: List[str] = []
    rust_dirs = [
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "events" / "pre_tool_use",
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "team_cmd",
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "state_cmd",
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "doc_lint_cmd",
    ]
    for rdir in rust_dirs:
        rs_files = sorted(rdir.rglob("*.rs")) if rdir.is_dir() else []
        if not rs_files:
            missing_splits.append(str(rdir.relative_to(ROOT)))
            fallback = rdir.with_suffix(".rs")
            if fallback.is_file():
                violations.extend(_rust_prod_fn_over_50(fallback))
        else:
            for rf in rs_files:
                if rf.name == "tests.rs":
                    continue
                violations.extend(_rust_prod_fn_over_50(rf))
    py_files = sorted(PLUGIN_SCRIPTS.glob("tdq_state*.py"))
    if len(py_files) < 2:
        missing_splits.append("plugins/tdq-workflow-agy/scripts/tdq_state_*.py")
    for pf in py_files:
        tree = ast.parse(pf.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                loc = (node.end_lineno or node.lineno) - node.lineno + 1
                if loc > 50:
                    violations.append({"file": str(pf.relative_to(ROOT)), "fn": node.name, "loc": loc})
    return {"passed": not violations and not missing_splits,
            "missing_splits": missing_splits, "violations_count": len(violations), "violations": violations[:25]}


def check_win_linux_static(_bin_path: Path) -> Dict[str, Any]:
    """Verify Windows/Linux static fixes (WindowsApps, ReplaceFileW, \\\\?\\UNC\\, verify_cmd)."""
    ps1 = (ROOT / "install.ps1").read_text(encoding="utf-8")
    pass_rs = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "passthrough.rs").read_text(encoding="utf-8")
    lock_rs = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "lock.rs").read_text(encoding="utf-8")
    stor_rs = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "storage.rs").read_text(encoding="utf-8")
    ver_rs = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "cli" / "verify_cmd.rs").read_text(encoding="utf-8")
    checks = {
        "windows_apps_stub_skip": ("WindowsApps" in ps1) and ("WindowsApps" in pass_rs),
        "replace_file_w_atomic": ("ReplaceFileW" in lock_rs) and ("fs::remove_file(target_path)" not in lock_rs),
        "unc_prefix_handling": (r"\\?\UNC\\" in stor_rs or r"\\?\UNC" in stor_rs),
        "verify_cmd_bounded": ("c.output()" not in ver_rs) and ("--all" in ver_rs),
    }
    return {"passed": all(checks.values()), "checks": checks}


def check_binaries_ci(bin_path: Path) -> Dict[str, Any]:
    """Verify 2.8.0 binaries, bin/ <-> plugin/bin/ SHA-256 parity, and CI 4-target+Py3.9+sync."""
    ver_res = subprocess.run([str(bin_path), "--version"], capture_output=True, text=True, env=_clean_env(), timeout=5)
    ver_ok = ver_res.returncode == 0 and "2.8.0" in ver_res.stdout
    exe_p = PLUGIN_DIR / "bin" / "tdq-dispatch.exe"
    exe_ok = exe_p.is_file() and exe_p.stat().st_size > 0
    sha_matches: Dict[str, bool] = {}
    for bfile in sorted((ROOT / "bin").iterdir()):
        if bfile.is_file():
            plug_b = PLUGIN_DIR / "bin" / bfile.name
            sha_matches[bfile.name] = plug_b.is_file() and _sha256_file(bfile) == _sha256_file(plug_b)
    wf_txt = (ROOT / ".github" / "workflows" / "build-rust-hooks.yml").read_text(encoding="utf-8")
    targets = ("x86_64-pc-windows-msvc", "x86_64-unknown-linux-musl", "aarch64-apple-darwin", "x86_64-apple-darwin")
    ci_ok = all(t in wf_txt for t in targets) and ("3.9" in wf_txt) and ("sync_plugin_scripts" in wf_txt)
    passed = ver_ok and exe_ok and bool(sha_matches) and all(sha_matches.values()) and ci_ok
    return {"passed": passed, "version_output": ver_res.stdout.strip(), "exe_ok": exe_ok,
            "sha_matches": sha_matches, "ci_ok": ci_ok}


CHECK_HANDLERS: Dict[str, Callable[[Path], Dict[str, Any]]] = {
    "hang_probes": check_hang_probes,
    "mcp_eof": check_mcp_eof,
    "lease_parity": check_lease_parity,
    "rtk_latency": check_rtk_latency,
    "memory_latency": check_memory_latency,
    "rtk_skips": check_rtk_skips,
    "jit_budget": check_jit_budget,
    "offline_corpus": check_offline_corpus,
    "addon_matrix": check_addon_matrix,
    "monolith_loc": check_monolith_loc,
    "win_linux_static": check_win_linux_static,
    "binaries_ci": check_binaries_ci,
}


def _select_checks(only_csv: Optional[str]) -> Tuple[List[str], Optional[str]]:
    if not only_csv:
        return list(CHECK_ORDER), None
    requested = [x.strip() for x in only_csv.split(",") if x.strip()]
    unknown = [x for x in requested if x not in CHECK_HANDLERS]
    if unknown:
        return [], f"unknown_checks:{','.join(unknown)}"
    seen = set()
    ordered = [x for x in requested if not (x in seen or seen.add(x))]
    return ordered, None


def _compute_provenance(report_body: Dict[str, Any], bin_path: Path) -> str:
    payload = {
        "report": report_body,
        "bin_sha256": _sha256_file(bin_path),
        "offline_corpus_sha256": _sha256_file(OFFLINE_CORPUS),
    }
    canon = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return _sha256_bytes(canon.encode("utf-8"))


def _emit_report(report: Dict[str, Any], out_arg: Optional[str]) -> None:
    if out_arg:
        out_p = Path(out_arg).resolve()
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint for deterministic Tier-1 v2.8.0 evaluation."""
    parser = argparse.ArgumentParser(description="Deterministic Tier-1 Eval runner for TDQ v2.8.0.")
    parser.add_argument("--dry-run", action="store_true", help="Validate plan and paths without executing probes.")
    parser.add_argument("--only", help="Comma-separated list of check names to run.")
    parser.add_argument("--out", help="Output JSON report path.")
    parser.add_argument("--bin", default=str(DEFAULT_BIN), help="Path to tdq-dispatch binary.")
    args = parser.parse_args(argv)
    selected, err = _select_checks(args.only)
    if err:
        print(json.dumps({"verdict": "FAIL", "reason": err}, indent=2))
        return 2
    bin_path = Path(args.bin).resolve()
    if not bin_path.is_file():
        print(json.dumps({"verdict": "FAIL", "reason": f"missing_binary:{bin_path}"}, indent=2))
        return 2
    if args.dry_run:
        body: Dict[str, Any] = {
            "schema_version": "tdq-v280-eval/v1", "verdict": "DRY_RUN", "dry_run": True,
            "bin_path": str(bin_path), "invariant_diff": 0, "selected_checks": selected,
            "checks": {k: {"status": "dry_run"} for k in selected},
        }
        body["provenance_sha256"] = _compute_provenance(body, bin_path)
        _emit_report(body, args.out)
        return 0
    _log(f"running {len(selected)} check(s)")
    checks_out = {name: CHECK_HANDLERS[name](bin_path) for name in selected}
    inv_diff = checks_out.get("offline_corpus", {}).get("invariant_diff", 0)
    passed_cnt = sum(1 for v in checks_out.values() if v.get("passed"))
    verdict = "PASS" if (passed_cnt == len(checks_out) and inv_diff == 0) else "FAIL"
    report: Dict[str, Any] = {
        "schema_version": "tdq-v280-eval/v1", "verdict": verdict, "dry_run": False,
        "bin_path": str(bin_path), "invariant_diff": inv_diff,
        "checks_passed": passed_cnt, "checks_total": len(checks_out), "checks": checks_out,
    }
    report["provenance_sha256"] = _compute_provenance(report, bin_path)
    _emit_report(report, args.out)
    return 0 if verdict == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
