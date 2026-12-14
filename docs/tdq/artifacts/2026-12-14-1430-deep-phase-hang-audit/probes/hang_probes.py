#!/usr/bin/env python3
"""Read-only empirical probes for TDQ hang & Swarm stall audit (T1.3).

Safety guarantees:
- NEVER modifies product code (`hooks/`, `plugins/`, `scripts/`, `skills/`, `rules/`, `tests/`, `.github/`).
- Every child process runs with `start_new_session=True` and `timeout <= 5.0`s (`2.5`s for hang tests).
- `finally` blocks unconditionally execute `os.killpg(pgid, signal.SIGKILL)`, reap children, and delete `/tmp/tdq_hang_probe_*`.
- Reports `live_pgids` (must be `0`) and exact `timing_rows` (`236`) in `probe_results.json`.
"""

from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
import pathlib
import shutil
import signal
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any

REPO_ROOT = pathlib.Path(__file__).resolve().parents[5]
ARTIFACT_DIR = pathlib.Path(__file__).resolve().parents[1]
PROBE_RESULTS_PATH = pathlib.Path(__file__).resolve().with_name("probe_results.json")
BIN_PATH = REPO_ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch-darwin-arm64"
TIMING_PATH = REPO_ROOT / "docs" / "tdq" / "timing.jsonl"
DOC_SERVER_PATH = REPO_ROOT / ".tdq-runtime" / "doc-server.json"
SCRIPTS_DIR = REPO_ROOT / "scripts"

PROBE_TIMEOUT_SEC = 2.5  # strictly <= 5.0s
MARKER = "tdq_hang_probe_dd8c6903"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _kill_and_reap(proc: subprocess.Popen[Any] | None, pgid: int | None, tracked_pgids: list[int]) -> None:
    if pgid is not None:
        if pgid not in tracked_pgids:
            tracked_pgids.append(pgid)
        try:
            os.killpg(pgid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except PermissionError:
            pass
    if proc is not None:
        for stream_name in ("stdin", "stdout", "stderr"):
            stream = getattr(proc, stream_name, None)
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


def _count_live_pgids(tracked_pgids: list[int]) -> tuple[int, list[int]]:
    alive: list[int] = []
    for pgid in sorted(set(tracked_pgids)):
        try:
            os.killpg(pgid, 0)
            alive.append(pgid)
        except ProcessLookupError:
            pass
        except PermissionError:
            alive.append(pgid)

    # Also inspect `ps` to ensure zero orphan processes matching our isolated `/tmp/tdq_hang_probe_` marker
    try:
        out = subprocess.check_output(
            ["ps", "-axo", "pid,pgid,command"],
            text=True,
            timeout=2.0,
            stdin=subprocess.DEVNULL,
        )
        my_pid = os.getpid()
        for line in out.splitlines():
            if MARKER in line or "/tmp/tdq_hang_probe_" in line:
                parts = line.strip().split(None, 2)
                if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                    pid = int(parts[0])
                    pgid = int(parts[1])
                    if pid != my_pid and pgid not in alive:
                        alive.append(pgid)
    except Exception:
        pass
    return len(alive), alive


def _clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TDQ_PROBE_MARKER"] = MARKER
    if extra:
        env.update(extra)
    return env


def _spawn_timed(
    cmd: list[str],
    *,
    cwd: pathlib.Path,
    keep_stdin_open: bool,
    stdin_payload: str | None = None,
    timeout_sec: float = PROBE_TIMEOUT_SEC,
    tracked_pgids: list[int],
    extra_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    assert timeout_sec <= 5.0
    t0 = time.monotonic()
    proc: subprocess.Popen[str] | None = None
    pgid: int | None = None
    hung = False
    rc: int | None = None
    stdout_txt = ""
    stderr_txt = ""
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=_clean_env(extra_env),
            stdin=subprocess.PIPE if (keep_stdin_open or stdin_payload is not None) else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        pgid = proc.pid
        tracked_pgids.append(pgid)

        if keep_stdin_open:
            try:
                rc = proc.wait(timeout=timeout_sec)
                stdout_txt = proc.stdout.read() if proc.stdout else ""
                stderr_txt = proc.stderr.read() if proc.stderr else ""
            except subprocess.TimeoutExpired:
                hung = True
        else:
            try:
                stdout_txt, stderr_txt = proc.communicate(input=stdin_payload, timeout=timeout_sec)
                rc = proc.returncode
            except subprocess.TimeoutExpired:
                hung = True
    finally:
        elapsed_ms = round((time.monotonic() - t0) * 1000.0, 2)
        _kill_and_reap(proc, pgid, tracked_pgids)

    return {
        "hung_timeout": hung,
        "status": "HUNG_CONFIRMED" if hung else f"EXITED_RC_{rc}",
        "returncode": rc,
        "elapsed_ms": elapsed_ms,
        "timeout_window_sec": timeout_sec,
        "pgid": pgid,
        "stdout_sample": stdout_txt.strip()[:240],
        "stderr_sample": stderr_txt.strip()[:240],
    }


def probe_1_stdin_lint_missing_tdq(tracked_pgids: list[int]) -> dict[str, Any]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_p1_"))
    try:
        sample_md = tmp / "sample.md"
        sample_md.write_text("# Sample\n\n## Mục tiêu\nProbe sample.\n", encoding="utf-8")

        missing_tdq_open = _spawn_timed(
            [str(BIN_PATH), "lint", str(sample_md)],
            cwd=REPO_ROOT,
            keep_stdin_open=True,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        missing_tdq_devnull = _spawn_timed(
            [str(BIN_PATH), "lint", str(sample_md)],
            cwd=REPO_ROOT,
            keep_stdin_open=False,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        with_tdq_open = _spawn_timed(
            [str(BIN_PATH), "tdq", "lint", str(sample_md)],
            cwd=REPO_ROOT,
            keep_stdin_open=True,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )

        passed = (
            missing_tdq_open["hung_timeout"] is True
            and missing_tdq_devnull["hung_timeout"] is False
            and missing_tdq_devnull["returncode"] == 0
            and missing_tdq_devnull["stdout_sample"] == "{}"
            and with_tdq_open["hung_timeout"] is False
        )
        return {
            "id": "probe_1_stdin_lint_missing_tdq",
            "layer": "Stdin/EOF",
            "passed": passed,
            "summary": (
                "Invoking tdq-dispatch-darwin-arm64 without 'tdq' turns 'lint' into a hook event "
                "and blocks forever on io::stdin().read_to_string() when stdin stays open; with "
                "</dev/null it falsely prints '{}' and skips lint; with 'tdq lint' it exits immediately."
            ),
            "cases": {
                "missing_tdq_stdin_open": missing_tdq_open,
                "missing_tdq_stdin_devnull": missing_tdq_devnull,
                "with_tdq_prefix_stdin_open": with_tdq_open,
            },
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def probe_2_stdin_hook_event_pipe(tracked_pgids: list[int]) -> dict[str, Any]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_p2_"))
    try:
        (tmp / "docs" / "tdq").mkdir(parents=True)
        hook_open = _spawn_timed(
            [str(BIN_PATH), "--event", "PreToolUse"],
            cwd=tmp,
            keep_stdin_open=True,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        hook_eof = _spawn_timed(
            [str(BIN_PATH), "--event", "PreToolUse"],
            cwd=tmp,
            keep_stdin_open=False,
            stdin_payload="{}",
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        passed = (
            hook_open["hung_timeout"] is True
            and hook_eof["hung_timeout"] is False
            and hook_eof["returncode"] == 0
        )
        return {
            "id": "probe_2_stdin_hook_event_pipe",
            "layer": "Stdin/EOF",
            "passed": passed,
            "summary": (
                "Hook dispatch (--event PreToolUse) calls unbounded io::stdin().read_to_string() "
                "with no timeout or TTY check: open stdin pipe hangs indefinitely, closed EOF exits < 50ms."
            ),
            "cases": {
                "hook_pretooluse_stdin_open": hook_open,
                "hook_pretooluse_stdin_eof": hook_eof,
            },
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _setup_isolated_verify_workspace(root: pathlib.Path, sleep_cmd: str) -> None:
    slug = "probe-hang-verify"
    docs_tdq = root / "docs" / "tdq"
    for sub in ("spec", "plan", ".tdq-runtime", "leases"):
        (docs_tdq / sub).mkdir(parents=True, exist_ok=True)

    spec_path = docs_tdq / "spec" / f"{slug}.md"
    spec_path.write_text("# Spec\n\n## M1\nProbe hang.\n", encoding="utf-8")

    plan_path = docs_tdq / "plan" / f"{slug}.md"
    plan_path.write_text(
        f"# Plan\n\n## Danh sách task\n\n- [ ] **T1.1**: Sleep hang probe\n  - Req: M1\n  - Chạm: `docs/tdq/spec/{slug}.md`\n  - Test: `{sleep_cmd}`\n",
        encoding="utf-8",
    )
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import tdq_state  # noqa: E402
        import tdq_verify  # noqa: E402

        plan_sha = tdq_state.canonical_plan_sha256(plan_path)
        _ledger_path, ledger_sha = tdq_verify.mint_spec_ledger(
            root, slug, f"docs/tdq/plan/{slug}.md", plan_sha
        )
    finally:
        if str(SCRIPTS_DIR) in sys.path:
            sys.path.remove(str(SCRIPTS_DIR))
    spec_sha = _sha256_file(spec_path)

    state = {
        "schema_version": 6,
        "active_request": slug,
        "phase": "implement",
        "lane": "full",
        "work_kind": "code",
        "implement_mode": "subagent",
        "spec_approved": True,
        "spec_file": f"docs/tdq/spec/{slug}.md",
        "spec_sha256": spec_sha,
        "plan_approved": True,
        "plan_file": f"docs/tdq/plan/{slug}.md",
        "plan_sha256": plan_sha,
        "plan_descriptor": {
            "version": 1,
            "target": "plan",
            "request": slug,
            "file": f"docs/tdq/plan/{slug}.md",
            "lane": "full",
            "sha256": plan_sha,
            "spec_ledger_sha256": ledger_sha,
        },
    }
    (docs_tdq / "state.json").write_text(json.dumps(state, indent=2), encoding="utf-8")


def probe_3_verify_cmd_and_child_tree_no_timeout(tracked_pgids: list[int]) -> dict[str, Any]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_p3_"))
    try:
        # Spawn a parent + child sleep tagged with MARKER so verify_cmd spawns a 2-level process tree
        sleep_cmd = (
            f"python3 -B -c 'import subprocess,sys,time; "
            f"p=subprocess.Popen([sys.executable,\"-B\",\"-c\",\"import time; time.sleep(15) #{MARKER}\"]); "
            f"time.sleep(15)'"
        )
        _setup_isolated_verify_workspace(tmp, sleep_cmd)

        verify_hang = _spawn_timed(
            [str(BIN_PATH), "tdq", "verify", "M1", "--cwd", str(tmp)],
            cwd=tmp,
            keep_stdin_open=False,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )

        # Also check passthrough path latency & zero timeout on tdq_verify.py fallback when invoked directly
        py_verify_hang = _spawn_timed(
            [sys.executable, "-B", str(SCRIPTS_DIR / "tdq_verify.py"), "M1", "--cwd", str(tmp)],
            cwd=tmp,
            keep_stdin_open=False,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )

        passed = (
            verify_hang["hung_timeout"] is True
            and py_verify_hang["hung_timeout"] is True
        )
        return {
            "id": "probe_3_verify_cmd_and_child_tree_no_timeout",
            "layer": "Subprocess/Timeout",
            "passed": passed,
            "summary": (
                "Both Rust cli/verify_cmd.rs (`c.output()`) and Python tdq_verify.py (`subprocess.run(..., timeout=None)`) "
                "lack any command timeout or process-group teardown; child sleep trees hang past the 2.5s window until "
                "external `os.killpg` reaps the entire PGID."
            ),
            "cases": {
                "rust_tdq_verify_sleep15": verify_hang,
                "python_tdq_verify_sleep15": py_verify_hang,
            },
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _probe_http_health(url: str, timeout_sec: float = 1.5) -> dict[str, Any]:
    t0 = time.monotonic()
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = resp.read(256).decode("utf-8", errors="replace")
            return {
                "reachable": True,
                "status": resp.status,
                "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
                "body_sample": body.strip()[:180],
            }
    except urllib.error.HTTPError as exc:
        return {
            "reachable": True,
            "status": exc.code,
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
            "error": str(exc),
        }
    except Exception as exc:
        return {
            "reachable": False,
            "status": None,
            "elapsed_ms": round((time.monotonic() - t0) * 1000.0, 2),
            "error": f"{type(exc).__name__}: {exc}",
        }


def probe_4_lock_lease_and_daemon_port(tracked_pgids: list[int]) -> dict[str, Any]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_p4_"))
    lock_holder_proc: subprocess.Popen[str] | None = None
    lock_holder_pgid: int | None = None
    sys.path.insert(0, str(SCRIPTS_DIR))
    try:
        import tdq_lease  # noqa: E402

        (tmp / "docs" / "tdq" / "leases").mkdir(parents=True, exist_ok=True)
        (tmp / "docs" / "tdq" / ".tdq-runtime").mkdir(parents=True, exist_ok=True)

        # 4A. Passive expired lease DoS (`O_EXCL` raises FileExistsError even when expired until manual reclaim)
        acq_expired = tdq_lease.acquire_lease(tmp, "task-hang", "worker-dead", ttl_sec=-10)
        lease_file = tmp / "docs" / "tdq" / "leases" / "task-hang.json"
        lease_file_created = lease_file.exists()
        status_before = _spawn_timed(
            [str(BIN_PATH), "tdq", "lease", "status"],
            cwd=tmp,
            keep_stdin_open=False,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        persists_after_status = lease_file.exists()
        reacquire_blocked: dict[str, Any]
        try:
            res = tdq_lease.acquire_lease(tmp, "task-hang", "worker-new", ttl_sec=300)
            reacquire_blocked = {"blocked": False, "returned": res}
        except FileExistsError as exc:
            reacquire_blocked = {"blocked": True, "exception": f"FileExistsError: {exc}"}

        reclaim_res = _spawn_timed(
            [str(BIN_PATH), "tdq", "lease", "reclaim"],
            cwd=tmp,
            keep_stdin_open=False,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        lease_file_existed_just_after_reclaim = lease_file.exists()
        reacquire_after_reclaim_raw = tdq_lease.acquire_lease(tmp, "task-hang", "worker-new", ttl_sec=300)
        reacquired_exists = lease_file.exists()
        reacquire_after_reclaim = (
            reacquire_after_reclaim_raw
            if isinstance(reacquire_after_reclaim_raw, dict)
            else {"returned": str(reacquire_after_reclaim_raw), "file_exists": reacquired_exists}
        )

        # 4B. Sidecar flock contention timeout when a live process holds flock
        target_file = tmp / "docs" / "tdq" / ".tdq-runtime" / "shared.json"
        target_file.write_text("{}", encoding="utf-8")
        lock_file = pathlib.Path(str(target_file) + ".lock")
        holder_code = (
            "import fcntl, sys, time; "
            "f=open(sys.argv[1],'a+'); "
            "fcntl.flock(f.fileno(), fcntl.LOCK_EX|fcntl.LOCK_NB); "
            "print('LOCKED', flush=True); "
            f"time.sleep(15) #{MARKER}"
        )
        lock_holder_proc = subprocess.Popen(
            [sys.executable, "-B", "-c", holder_code, str(lock_file)],
            cwd=str(tmp),
            env=_clean_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        lock_holder_pgid = lock_holder_proc.pid
        tracked_pgids.append(lock_holder_pgid)
        ready_line = lock_holder_proc.stdout.readline().strip() if lock_holder_proc.stdout else ""

        t_lock0 = time.monotonic()
        lock_timed_out = False
        lock_error = ""
        try:
            with tdq_lease.acquire_sidecar_lock(target_file, timeout_sec=0.25):
                pass
        except Exception as exc:
            lock_timed_out = True
            lock_error = f"{type(exc).__name__}: {exc}"
        lock_wait_ms = round((time.monotonic() - t_lock0) * 1000.0, 2)

        _kill_and_reap(lock_holder_proc, lock_holder_pgid, tracked_pgids)
        lock_holder_proc = None
        lock_holder_pgid = None

        # 4C. Live read-only check of doc-server.json vs Tailscale Serve port 18473
        doc_server_meta: dict[str, Any] = {}
        doc_server_health: dict[str, Any] = {}
        doc_server_loopback_health: dict[str, Any] = {}
        if DOC_SERVER_PATH.exists():
            doc_server_meta = json.loads(DOC_SERVER_PATH.read_text(encoding="utf-8"))
            host = doc_server_meta.get("host")
            port = doc_server_meta.get("port")
            url = doc_server_meta.get("url") or (f"http://{host}:{port}" if host and port else None)
            if url:
                doc_server_health = _probe_http_health(f"{url.rstrip('/')}/__tdq_health")
            if port:
                doc_server_loopback_health = _probe_http_health(f"http://127.0.0.1:{port}/__tdq_health")

        ts_18473_health = _probe_http_health("http://127.0.0.1:18473/__tdq_health")
        ts_bin = shutil.which("tailscale") or "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
        ts_mounts: list[str] = []
        if pathlib.Path(ts_bin).exists():
            ts_status_probe = _spawn_timed(
                [ts_bin, "serve", "status", "--json"],
                cwd=REPO_ROOT,
                keep_stdin_open=False,
                timeout_sec=PROBE_TIMEOUT_SEC,
                tracked_pgids=tracked_pgids,
            )
            if ts_status_probe["returncode"] == 0 and ts_status_probe["stdout_sample"]:
                try:
                    ts_full = subprocess.check_output(
                        [ts_bin, "serve", "status", "--json"],
                        text=True,
                        timeout=2.0,
                        stdin=subprocess.DEVNULL,
                    )
                    ts_data = json.loads(ts_full)
                    for _host, web_cfg in (ts_data.get("Web") or {}).items():
                        for path_key, handler in (web_cfg.get("Handlers") or {}).items():
                            ts_mounts.append(f"{path_key}->{handler.get('Proxy')}")
                except Exception:
                    pass

        passed = (
            lease_file_created
            and persists_after_status is True
            and reacquire_blocked.get("blocked") is True
            and reclaim_res["returncode"] == 0
            and not lease_file_existed_just_after_reclaim
            and ready_line == "LOCKED"
            and lock_timed_out is True
        )
        return {
            "id": "probe_4_lock_lease_and_daemon_port",
            "layer": "Lock/Lease + Daemon/Restart",
            "passed": passed,
            "summary": (
                "Expired leases remain passive on disk after `tdq lease status` and block new "
                "workers via O_EXCL (raising FileExistsError) until explicit `tdq lease reclaim`; "
                "sidecar flock contention raises TimeoutError at 250ms; live doc-server binds only "
                "one IP while Tailscale Serve points to port 18473."
            ),
            "cases": {
                "lease_expired_acquire": acq_expired if isinstance(acq_expired, dict) else {"returned": str(acq_expired)},
                "lease_status_cmd": status_before,
                "expired_persists_after_status": persists_after_status,
                "reacquire_blocked_while_expired": reacquire_blocked,
                "lease_reclaim_cmd": reclaim_res,
                "reacquire_after_reclaim": reacquire_after_reclaim,
                "sidecar_lock_holder_ready": ready_line,
                "sidecar_lock_timed_out": lock_timed_out,
                "sidecar_lock_wait_ms": lock_wait_ms,
                "sidecar_lock_error": lock_error,
                "live_doc_server_meta": {
                    "host": doc_server_meta.get("host"),
                    "port": doc_server_meta.get("port"),
                    "pid": doc_server_meta.get("pid"),
                    "url": doc_server_meta.get("url"),
                },
                "live_doc_server_health": doc_server_health,
                "live_doc_server_loopback_health": doc_server_loopback_health,
                "live_127_0_0_1_18473_health": ts_18473_health,
                "live_tailscale_mounts": ts_mounts,
            },
        }
    finally:
        if str(SCRIPTS_DIR) in sys.path:
            sys.path.remove(str(SCRIPTS_DIR))
        _kill_and_reap(lock_holder_proc, lock_holder_pgid, tracked_pgids)
        shutil.rmtree(tmp, ignore_errors=True)


def probe_5_stop_streak_swarm_bypass_and_timing(tracked_pgids: list[int]) -> dict[str, Any]:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_p5_"))
    try:
        docs_tdq = tmp / "docs" / "tdq"
        (docs_tdq / "plan").mkdir(parents=True, exist_ok=True)
        (docs_tdq / "plan" / "probe-swarm.md").write_text(
            "# Plan\n\n- [>] **T1.1** (`M1`): In flight on swarm worker\n",
            encoding="utf-8",
        )
        (docs_tdq / "state.json").write_text(
            json.dumps(
                {
                    "schema_version": 6,
                    "active_request": "probe-swarm",
                    "phase": "implement",
                    "lane": "full",
                    "implement_mode": "subagent",
                    "plan_file": "docs/tdq/plan/probe-swarm.md",
                }
            ),
            encoding="utf-8",
        )

        stop_payload = json.dumps(
            {
                "cwd": str(tmp),
                "hook_event_name": "Stop",
                "transcript_path": "",
            }
        )
        stop_probe = _spawn_timed(
            [str(BIN_PATH), "--event", "Stop", "--deep-only"],
            cwd=tmp,
            keep_stdin_open=False,
            stdin_payload=stop_payload,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )

        timing_stats = collect_timing_stats()
        passed = (
            stop_probe["hung_timeout"] is False
            and stop_probe["returncode"] == 0
            and stop_probe["stdout_sample"] == "{}"
            and timing_stats["timing_rows"] == 236
        )
        return {
            "id": "probe_5_stop_streak_swarm_bypass_and_timing",
            "layer": "Swarm/Watchdog",
            "passed": passed,
            "summary": (
                "Stop --deep-only returns '{}' without any swarm_monitor/watchdog reminder when a task "
                "is marked `[>]` (dispatched), permitting Coordinator to sleep indefinitely on `swarm_wait`. "
                "timing.jsonl contains 236 rows (140 v1, 96 v2) with 0/96 confirmed background_job_seconds."
            ),
            "cases": {
                "stop_hook_with_dispatched_task": stop_probe,
                "timing_stats": timing_stats,
            },
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def collect_timing_stats() -> dict[str, Any]:
    rows = [json.loads(line) for line in TIMING_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    v1 = [r for r in rows if r.get("schema_version") != 2]
    v2 = [r for r in rows if r.get("schema_version") == 2]

    def v2_metric(r: dict[str, Any], key: str) -> float | None:
        return ((r.get("metrics") or {}).get(key) or {}).get("seconds")

    bg_reasons: dict[str, int] = {}
    for r in v2:
        bg = (r.get("metrics") or {}).get("background_job_seconds") or {}
        k = f"{bg.get('quality')}:{bg.get('reason')}"
        bg_reasons[k] = bg_reasons.get(k, 0) + 1

    latest = rows[-1] if rows else {}
    latest_impl = next(
        (ph for ph in (latest.get("phases") or []) if ph.get("phase") == "implement"),
        {},
    )
    return {
        "timing_rows": len(rows),
        "v1_rows": len(v1),
        "v2_rows": len(v2),
        "v1_wall_gt_3600": sum(1 for r in v1 if (r.get("treo_tuong_giay") or 0) > 3600),
        "v2_wall_gt_3600": sum(1 for r in v2 if (r.get("treo_tuong_giay") or 0) > 3600),
        "v2_unattributed_none": sum(1 for r in v2 if v2_metric(r, "unattributed_seconds") is None),
        "v2_unattributed_gt_1800": sum(1 for r in v2 if (v2_metric(r, "unattributed_seconds") or 0) > 1800),
        "v2_unattributed_gt_3600": sum(1 for r in v2 if (v2_metric(r, "unattributed_seconds") or 0) > 3600),
        "v2_bg_confirmed_count": sum(1 for r in v2 if v2_metric(r, "background_job_seconds") is not None),
        "v2_bg_availability_reasons": bg_reasons,
        "latest_slug": latest.get("slug"),
        "latest_wall_sec": latest.get("treo_tuong_giay"),
        "latest_unattributed_sec": v2_metric(latest, "unattributed_seconds"),
        "latest_implement_wall_sec": latest_impl.get("treo_tuong_giay"),
        "latest_implement_unattributed_sec": v2_metric(latest_impl, "unattributed_seconds"),
    }


def _find_leftover_tmps() -> list[str]:
    roots = {pathlib.Path("/tmp"), pathlib.Path(tempfile.gettempdir())}
    found: list[str] = []
    for root in sorted(roots):
        if root.exists():
            for p in root.glob("tdq_hang_probe_*"):
                found.append(str(p))
    return sorted(set(found))


def run_verify_only() -> int:
    if not PROBE_RESULTS_PATH.exists():
        print(f"ERROR: {PROBE_RESULTS_PATH} missing; run without --verify-only first.", file=sys.stderr)
        return 1
    tracked_pgids: list[int] = []
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tdq_hang_probe_vo_"))
    try:
        sample_md = tmp / "sample.md"
        sample_md.write_text("# Verify\n\n## Check\nOK.\n", encoding="utf-8")
        # Fast (<50ms) sanity probes only so verify-only completes in <1s
        quick_lint = _spawn_timed(
            [str(BIN_PATH), "tdq", "lint", str(sample_md)],
            cwd=REPO_ROOT,
            keep_stdin_open=True,
            timeout_sec=PROBE_TIMEOUT_SEC,
            tracked_pgids=tracked_pgids,
        )
        assert quick_lint["hung_timeout"] is False
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    leftover_tmps = _find_leftover_tmps()
    live_count, alive_pgids = _count_live_pgids(tracked_pgids)
    timing_stats = collect_timing_stats()
    existing = json.loads(PROBE_RESULTS_PATH.read_text(encoding="utf-8"))

    assert existing.get("live_pgids") == 0, f"stale probe_results live_pgids={existing.get('live_pgids')}"
    assert len(existing.get("probes", [])) >= 4, "expected >= 4 probes in probe_results.json"
    assert timing_stats["timing_rows"] == 236, f"expected 236 timing rows, got {timing_stats['timing_rows']}"
    assert live_count == 0, f"live probe pgids detected: {alive_pgids}"
    assert not leftover_tmps, f"leftover temp dirs: {leftover_tmps}"

    print(
        json.dumps(
            {
                "mode": "verify-only",
                "ok": True,
                "probes_recorded": len(existing.get("probes", [])),
                "timing_rows": timing_stats["timing_rows"],
                "live_pgids": live_count,
                "leftover_tmps": leftover_tmps,
                "quick_lint_ms": quick_lint["elapsed_ms"],
            }
        )
    )
    return 0


def run_all_probes() -> int:
    t_start = time.monotonic()
    tracked_pgids: list[int] = []
    probes = [
        probe_1_stdin_lint_missing_tdq(tracked_pgids),
        probe_2_stdin_hook_event_pipe(tracked_pgids),
        probe_3_verify_cmd_and_child_tree_no_timeout(tracked_pgids),
        probe_4_lock_lease_and_daemon_port(tracked_pgids),
        probe_5_stop_streak_swarm_bypass_and_timing(tracked_pgids),
    ]
    leftover_tmps = _find_leftover_tmps()
    live_count, alive_pgids = _count_live_pgids(tracked_pgids)
    timing_stats = collect_timing_stats()
    total_elapsed_sec = round(time.monotonic() - t_start, 3)

    try:
        actual_head = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(REPO_ROOT), text=True, stdin=subprocess.DEVNULL, timeout=5
        ).strip()
    except Exception:
        actual_head = "unknown"

    payload = {
        "schema_version": 1,
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "repo_head": actual_head,
        "probe_timeout_sec": PROBE_TIMEOUT_SEC,
        "total_elapsed_sec": total_elapsed_sec,
        "live_pgids": live_count,
        "alive_pgids": alive_pgids,
        "tracked_pgids_cleaned": len(set(tracked_pgids)),
        "leftover_tmps": leftover_tmps,
        "timing_rows": timing_stats["timing_rows"],
        "timing_stats": timing_stats,
        "probes": probes,
    }
    PROBE_RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROBE_RESULTS_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "mode": "full",
                "ok": all(p["passed"] for p in probes) and live_count == 0 and not leftover_tmps,
                "total_elapsed_sec": total_elapsed_sec,
                "live_pgids": live_count,
                "timing_rows": timing_stats["timing_rows"],
                "probe_statuses": {p["id"]: p["passed"] for p in probes},
            }
        )
    )
    return 0 if (all(p["passed"] for p in probes) and live_count == 0 and not leftover_tmps) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Safe read-only hang & swarm probes for TDQ v2.7.0 audit (T1.3).")
    parser.add_argument("--verify-only", action="store_true", help="Run fast sanity check verifying live_pgids == 0 and timing_rows == 236.")
    args = parser.parse_args()
    if args.verify_only:
        return run_verify_only()
    return run_all_probes()


if __name__ == "__main__":
    raise SystemExit(main())
