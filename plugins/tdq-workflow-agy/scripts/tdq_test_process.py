"""Own test process trees and isolate jobs without changing the caller's HOME.

Windows starts a stdlib-only bootstrap waiting for a pipe message. The target
cannot start until assignment to a kill-on-close Job Object succeeds. POSIX
uses a new process group; children that deliberately leave it are unsupported.
Load this module as a pytest plugin to isolate xdist worker homes as well.
Logs contain lifecycle metadata only; TDQ_LOG=0 disables them.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import uuid


_BOOTSTRAP = (
    "import json,os,subprocess,sys; "
    "c=json.loads(sys.stdin.buffer.readline()); "
    "c=f'cmd /S /C \"{c[3]}\"' if (os.name=='nt' and isinstance(c,list) and len(c)==4 "
    "and str(c[0]).lower() in ('cmd','cmd.exe') and str(c[1]).upper()=='/S' "
    "and str(c[2]).upper()=='/C') else c; "
    "child=subprocess.Popen(c,stdin=subprocess.DEVNULL); "
    "sys.exit(child.wait())"
)


def _attach_darwin_archify_chrome_wrapper(env, scratch, base_env=None):
    if sys.platform != "darwin":
        return
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import archify_delivery

    source = os.environ if base_env is None else base_env
    seed = {"PATH": source.get("PATH", os.environ.get("PATH", ""))}
    for key in (
        "TDQ_LOG",
        "ARCHIFY_CHROME",
        "TDQ_ARCHIFY_CHROME_REAL",
        "TDQ_ARCHIFY_CHROME_WRAPPED",
    ):
        if key in source:
            seed[key] = source[key]
    wrapped, _ = archify_delivery.prepare_darwin_archify_chrome_env(
        seed, scratch / "archify-chrome", system_name="Darwin", emit_log=False
    )
    for key in ("ARCHIFY_CHROME", "TDQ_ARCHIFY_CHROME_REAL", "TDQ_ARCHIFY_CHROME_WRAPPED"):
        if key in wrapped:
            env[key] = wrapped[key]


def _private_environment(root, base_env=None):
    home = root / "home"
    scratch = root / "tmp"
    for directory in (home, scratch, home / "roaming", home / "local"):
        directory.mkdir(parents=True, exist_ok=True)
    env = {
        "HOME": str(home), "USERPROFILE": str(home),
        "TMP": str(scratch), "TEMP": str(scratch), "TMPDIR": str(scratch),
        "APPDATA": str(home / "roaming"), "LOCALAPPDATA": str(home / "local"),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "PYTHONUSERBASE": str(home / ".python"),
        "CODEX_HOME": str(home / ".codex"),
        "CLAUDE_CONFIG_DIR": str(home / ".claude"),
        "GEMINI_CONFIG_DIR": str(home / ".gemini"),
        "HOMEDRIVE": home.drive, "HOMEPATH": str(home)[len(home.drive):],
        "TDQ_KHOI_TAO_NEN": "0", "TDQ_KHONG_CHAM_MAY": "1",
    }
    try:
        real_home = Path.home()
    except RuntimeError:
        real_home = None
    if real_home is not None:
        for var_name, subdir in (("CARGO_HOME", ".cargo"), ("RUSTUP_HOME", ".rustup")):
            existing = os.environ.get(var_name, "").strip()
            candidate = Path(existing) if existing else (real_home / subdir)
            if candidate.is_dir():
                env[var_name] = str(candidate)
        archify_src = real_home / ".local" / "share" / "archify"
        archify_dst = home / ".local" / "share" / "archify"
        if archify_src.is_dir() and not archify_dst.exists():
            try:
                archify_dst.parent.mkdir(parents=True, exist_ok=True)
                os.symlink(archify_src, archify_dst)
            except OSError:
                pass
    _attach_darwin_archify_chrome_wrapper(env, scratch, base_env=base_env)
    return env


def pytest_load_initial_conftests(early_config, parser, args):
    """Set a worker's private home before importing project conftest/tests."""
    root = os.environ.get("TDQ_TEST_JOB_ROOT")
    if not root:
        return
    worker = os.environ.get("PYTEST_XDIST_WORKER", "controller")
    if not worker.replace("-", "").isalnum():
        raise ValueError("Invalid worker identity")
    os.environ.update(_private_environment(Path(root) / "workers" / worker))
    tempfile.tempdir = None


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64),
        ("flags", wintypes.DWORD), ("minimum", ctypes.c_size_t),
        ("maximum", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
        ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in
                ("reads", "writes", "others", "read_bytes", "write_bytes",
                 "other_bytes")]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits), ("io", _IoCounters),
        ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t),
        ("peak_job_memory", ctypes.c_size_t),
    ]


class _Accounting(ctypes.Structure):
    _fields_ = [
        ("user_time", ctypes.c_int64), ("kernel_time", ctypes.c_int64),
        ("period_user", ctypes.c_int64), ("period_kernel", ctypes.c_int64),
        ("page_faults", wintypes.DWORD), ("total", wintypes.DWORD),
        ("active", wintypes.DWORD), ("terminated", wintypes.DWORD),
    ]


def _kernel_api():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    declarations = {
        "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
        "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int,
                                     ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
        "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
        "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
        "QueryInformationJobObject": ([wintypes.HANDLE, ctypes.c_int,
                                       ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.c_void_p], wintypes.BOOL),
        "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        "OpenProcess": ([wintypes.DWORD, wintypes.BOOL, wintypes.DWORD], wintypes.HANDLE),
        "WaitForSingleObject": ([wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD),
    }
    for name, (arguments, result) in declarations.items():
        function = getattr(api, name)
        function.argtypes, function.restype = arguments, result
    return api


def _windows_pid_alive(pid):
    """Inspect a PID for smoke evidence; never terminate by this identity."""
    api = _kernel_api()
    handle = api.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        if ctypes.get_last_error() == 87:  # ERROR_INVALID_PARAMETER: no PID
            return False
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return api.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT
    finally:
        api.CloseHandle(handle)


class _WindowsJob:
    mechanism = "windows-job"

    def __init__(self):
        self.api = _kernel_api()
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = _ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(
                self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, child):
        if not self.api.AssignProcessToJobObject(self.handle, int(child._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def stop(self, deadline=None):
        if not self.api.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        deadline = time.monotonic() + 5 if deadline is None else deadline
        while time.monotonic() < deadline:
            account = _Accounting()
            if not self.api.QueryInformationJobObject(
                    self.handle, 1, ctypes.byref(account), ctypes.sizeof(account), None):
                raise ctypes.WinError(ctypes.get_last_error())
            if account.active == 0:
                return True
            time.sleep(.01)
        return False

    def close(self):
        if self.handle:
            self.api.CloseHandle(self.handle)
            self.handle = None


_EXEMPT_COMMS = frozenset({
    "cargo", "rustc", "ld", "lld", "ld.lld", "rust-lld",
    "gcc", "g++", "clang", "clang++", "cc", "cc1", "cc1plus",
    "pytest", "py.test", "node", "tsc",
})
_WRAPPER_COMMS = frozenset({"rtk", "env", "uv", "npx", "nice", "nohup", "timeout"})


def _parse_ps_cpu_seconds(raw: str) -> float:
    text = raw.strip()
    if not text:
        return 0.0
    days = 0
    if "-" in text:
        d_part, text = text.split("-", 1)
        try:
            days = int(d_part)
        except ValueError:
            return 0.0
    parts = text.split(":")
    try:
        if len(parts) == 3:
            return days * 86400 + int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
        if len(parts) == 2:
            return days * 86400 + int(parts[0]) * 60 + float(parts[1])
        return float(parts[0])
    except ValueError:
        return 0.0


def _posix_ps_snapshot() -> list[dict] | None:
    try:
        out = subprocess.check_output(
            ["ps", "-eo", "pid=,pgid=,ppid=,time=,comm="],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    rows = []
    for line in out.splitlines():
        parts = line.split(None, 4)
        if len(parts) < 5:
            continue
        try:
            rows.append({
                "pid": int(parts[0]), "pgid": int(parts[1]), "ppid": int(parts[2]),
                "cpu": _parse_ps_cpu_seconds(parts[3]), "comm": parts[4].strip(),
            })
        except ValueError:
            continue
    return rows


def _posix_pid_args(pids: set[int]) -> dict[int, str]:
    if not pids:
        return {}
    pid_arg = ",".join(str(p) for p in sorted(pids))
    try:
        out = subprocess.check_output(
            ["ps", "-p", pid_arg, "-o", "pid=,args="],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return {}
    result = {}
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[0].isdigit():
            result[int(parts[0])] = parts[1].strip()
    return result


def _collect_tree_pids(rows: list[dict], root_pid: int | None, root_pgid: int | None) -> set[int]:
    pids: set[int] = set()
    if root_pid is not None:
        pids.add(root_pid)
    for row in rows:
        if root_pgid is not None and row["pgid"] == root_pgid:
            pids.add(row["pid"])
    changed = True
    while changed:
        changed = False
        for row in rows:
            if row["ppid"] in pids and row["pid"] not in pids:
                pids.add(row["pid"])
                changed = True
    return pids


def _norm_cmd_token(token: str) -> str:
    base = os.path.basename(token.strip()).lower()
    return base[:-4] if base.endswith(".exe") else base


def _has_exempt_process(tree_rows: list[dict], pid_args: dict[int, str]) -> bool:
    for row in tree_rows:
        comm_base = _norm_cmd_token(row["comm"])
        if comm_base in _EXEMPT_COMMS:
            return True
        raw_args = pid_args.get(row["pid"], "")
        if not raw_args:
            continue
        try:
            tokens = shlex.split(raw_args)
        except ValueError:
            tokens = raw_args.split()
        scan_all = comm_base in _WRAPPER_COMMS or any(_norm_cmd_token(t) == "rtk" for t in tokens[:3])
        for idx, tok in enumerate(tokens[:12]):
            if not scan_all and idx > 0 and tok in ("-c", "-e"):
                break
            if _norm_cmd_token(tok) in _EXEMPT_COMMS:
                return True
    return False


def _find_token_pids(run_token: str | None) -> set[int]:
    if os.name == "nt" or not run_token:
        return set()
    marker = f"TDQ_RUN_TOKEN={run_token}"
    self_pid = os.getpid()
    if os.path.isdir("/proc"):
        return _find_token_pids_proc(marker.encode("utf-8"), self_pid)
    return _find_token_pids_ps(marker, self_pid)


def _find_token_pids_proc(marker_bytes: bytes, self_pid: int) -> set[int]:
    found: set[int] = set()
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == self_pid:
            continue
        try:
            raw = Path("/proc", name, "environ").read_bytes()
        except OSError:
            continue
        if marker_bytes in raw.split(b"\x00"):
            found.add(int(name))
    return found


def _token_matches_line(text: str, marker: str) -> bool:
    idx = text.find(marker)
    while idx != -1:
        before_ok = idx == 0 or text[idx - 1].isspace()
        after_pos = idx + len(marker)
        after_ok = after_pos == len(text) or text[after_pos].isspace()
        if before_ok and after_ok:
            return True
        idx = text.find(marker, idx + 1)
    return False


def _find_token_pids_ps(marker: str, self_pid: int) -> set[int]:
    try:
        out = subprocess.check_output(
            ["ps", "eww", "-ax", "-o", "pid=,command="],
            stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            text=True, encoding="utf-8", errors="replace", timeout=3,
        )
    except (OSError, subprocess.SubprocessError):
        return set()
    found: set[int] = set()
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) >= 2 and parts[0].isdigit():
            pid = int(parts[0])
            if pid != self_pid and _token_matches_line(parts[1], marker):
                found.add(pid)
    return found


def _sweep_posix_pids(pids: set[int], deadline: float) -> bool:
    for pid in sorted(pids):
        if pid == os.getpid():
            continue
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    while time.monotonic() < deadline:
        alive = False
        for pid in pids:
            if pid == os.getpid():
                continue
            try:
                os.kill(pid, 0)
                alive = True
            except ProcessLookupError:
                continue
            except PermissionError:
                alive = True
        if not alive:
            return True
        time.sleep(0.01)
    return False


def _pgid_has_live_process(pid: int) -> bool:
    """Return True if process `pid` or any process-group member still exists on POSIX."""
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        pass
    except PermissionError:
        return True
    rows = _posix_ps_snapshot()
    if rows is None:
        return True
    return any(r["pid"] == pid or r["pgid"] == pid for r in rows)


class _PosixGroup:
    mechanism = "posix-process-group"

    def __init__(self):
        self.pid = None

    def assign(self, child):
        self.pid = child.pid

    def stop(self, deadline=None):
        if self.pid is None:
            return True
        try:
            os.killpg(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            return True
        except PermissionError:
            rows = _posix_ps_snapshot()
            pids = {self.pid}
            if rows is not None:
                pids.update(r["pid"] for r in rows if r["pgid"] == self.pid)
            for pid in sorted(pids):
                try:
                    os.kill(pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
        return True

    def verify(self, deadline=None):
        if self.pid is None:
            return True
        deadline = time.monotonic() + 5 if deadline is None else deadline
        while time.monotonic() < deadline:
            try:
                os.killpg(self.pid, 0)
            except ProcessLookupError:
                return True
            except PermissionError:
                if not _pgid_has_live_process(self.pid):
                    return True
            time.sleep(.01)
        return False

    def close(self):
        pass


class OwnedProcessJob:
    """Own a process tree with bounded cleanup while preserving caller env."""

    def __init__(self, repo, *, timeout_seconds=1800, idle_timeout_seconds=90,
                 compile_exemption_seconds=300, env=None,
                 temp_parent=None, cancel_event=None):
        if not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be finite and positive")
        if idle_timeout_seconds is not None and (
                not math.isfinite(idle_timeout_seconds) or idle_timeout_seconds <= 0):
            raise ValueError("idle_timeout_seconds must be finite and positive")
        if not math.isfinite(compile_exemption_seconds) or compile_exemption_seconds <= 0:
            raise ValueError("compile_exemption_seconds must be finite and positive")
        self.repo = Path(repo).resolve(strict=True)
        if not self.repo.is_dir():
            raise ValueError("repo must be a directory")
        self.original_env = dict(os.environ)
        self.env = {**self.original_env, **(env or {})}
        self.timeout_seconds = timeout_seconds
        self.idle_timeout_seconds = idle_timeout_seconds
        self.compile_exemption_seconds = compile_exemption_seconds
        self.cancel_event = cancel_event
        self.temp_parent = temp_parent
        self.root = None
        self.deadline = None
        self._temporary = None
        self._sequence = 0
        self._active_run = None

    def __enter__(self):
        self.deadline = time.monotonic() + self.timeout_seconds
        self._cleanup_deadline = None
        self._temporary = tempfile.TemporaryDirectory(prefix="tdq-", dir=self.temp_parent)
        self.root = Path(self._temporary.name).resolve()
        return self

    def __exit__(self, exc_type, exc, traceback):
        deadline = self._cleanup_deadline
        if deadline is None:
            deadline = time.monotonic() + 5
        try:
            while True:
                try:
                    self._temporary.cleanup()
                    break
                except OSError as error:
                    # Windows can report zero active processes before inherited
                    # output handles finish closing. Spend only the budget left.
                    remaining = deadline - time.monotonic()
                    if getattr(error, "winerror", None) != 32 or remaining <= 0:
                        raise
                    time.sleep(min(.01, remaining))
        finally:
            self.deadline = None

    def _log(self, result):
        if self.env.get("TDQ_LOG") == "0":
            return
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_test_process reason={result['reason']} "
              f"phase={result['phase']} "
              f"exit_code={result['exit_code']} "
              f"wall={result['duration_seconds']:.6f} "
              f"cleanup={result['cleanup_seconds']:.6f} "
              f"cleanup_complete={result['cleanup_complete']}", file=sys.stderr)

    def _interruption(self):
        if self.cancel_event is not None and self.cancel_event.is_set():
            return "cancelled"
        if time.monotonic() >= self.deadline:
            return "timeout"
        return None

    def _output_bytes(self) -> int:
        active = self._active_run
        if not active:
            return 0
        total = 0
        for key in ("out", "err"):
            path = active.get(key)
            if path is not None:
                try:
                    total += path.stat().st_size
                except OSError:
                    pass
        return total

    def _check_idle_exemption(self, child, prev_cpu: float | None) -> tuple[bool, float | None]:
        if os.name == "nt":
            owner = (self._active_run or {}).get("owner")
            if owner is not None and getattr(owner, "handle", None):
                acc = _Accounting()
                if owner.api.QueryInformationJobObject(owner.handle, 1, ctypes.byref(acc), ctypes.sizeof(acc), None):
                    cpu_total = float(acc.user_time + acc.kernel_time)
                    return (prev_cpu is not None and cpu_total > prev_cpu), cpu_total
            return False, prev_cpu
        rows = _posix_ps_snapshot()
        if rows is None:
            return False, prev_cpu
        root_row = next((r for r in rows if r["pid"] == child.pid), None)
        root_pgid = root_row["pgid"] if root_row else child.pid
        tree_pids = _collect_tree_pids(rows, child.pid, root_pgid)
        tree_pids |= _find_token_pids((self._active_run or {}).get("token"))
        tree_rows = [r for r in rows if r["pid"] in tree_pids]
        curr_cpu = sum(r["cpu"] for r in tree_rows)
        cpu_active = prev_cpu is not None and curr_cpu > prev_cpu
        pid_args = _posix_pid_args(tree_pids)
        return (_has_exempt_process(tree_rows, pid_args) or cpu_active), curr_cpu

    def _idle_tick(self, child, state: dict) -> str | None:
        idle_limit = self.idle_timeout_seconds
        if idle_limit is None:
            return None
        now = time.monotonic()
        cur_bytes = self._output_bytes()
        if cur_bytes != state["bytes"]:
            state["bytes"], state["active"] = cur_bytes, now
            return None
        if now - state["sample"] >= min(1.0, idle_limit * 0.4):
            _, state["cpu"] = self._check_idle_exemption(child, state["cpu"])
            state["sample"] = now
        if now - state["active"] >= idle_limit and now >= state["exempt_until"]:
            exempt, state["cpu"] = self._check_idle_exemption(child, state["cpu"])
            if exempt:
                state["exempt_until"] = now + self.compile_exemption_seconds
                state["active"] = now
                return None
            return "idle-timeout"
        return None

    def _wait(self, child):
        now = time.monotonic()
        state = {"bytes": self._output_bytes(), "active": now, "sample": now, "exempt_until": 0.0, "cpu": None}
        while True:
            reason = self._interruption() or self._idle_tick(child, state)
            if reason:
                return None, reason
            try:
                return child.wait(timeout=min(.05, max(.001, self.deadline - time.monotonic()))), "exited"
            except subprocess.TimeoutExpired:
                continue
            except KeyboardInterrupt:
                return None, "cancelled"

    def _launch(self, argv, owner, stdout, stderr, run_token=None):
        options = {"start_new_session": True} if os.name != "nt" else {
            "creationflags": subprocess.CREATE_NO_WINDOW}
        spawn_env = dict(self.env)
        if run_token:
            spawn_env["TDQ_RUN_TOKEN"] = run_token
        child = subprocess.Popen(
            [sys.executable, "-I", "-S", "-c", _BOOTSTRAP],
            cwd=self.repo, env=spawn_env, stdin=subprocess.PIPE,
            stdout=stdout, stderr=stderr, **options)
        try:
            owner.assign(child)
            child.stdin.write(json.dumps([os.fspath(arg) for arg in argv]).encode("utf-8") + b"\n")
            child.stdin.close()
            return child
        except BaseException:
            child.stdin.close()
            child.kill()
            child.wait(timeout=5)
            raise

    @staticmethod
    def _cleanup(owner, child):
        started = time.monotonic()
        deadline = started + 5
        complete = True
        run_token = getattr(owner, "run_token", None) if owner is not None else None
        pre_pids: set[int] = set()
        if os.name != "nt" and run_token and child is not None:
            rows = _posix_ps_snapshot()
            tree = _collect_tree_pids(rows, child.pid, getattr(owner, "pid", None)) if rows is not None else set()
            pre_pids = tree | _find_token_pids(run_token)
        try:
            if owner is not None:
                complete = owner.stop(deadline=deadline)
            if child is not None:
                child.wait(timeout=max(0, deadline - time.monotonic()))
            if isinstance(owner, _PosixGroup):
                complete = owner.verify(deadline=deadline) and complete
            if os.name != "nt" and run_token:
                post_pids = pre_pids | _find_token_pids(run_token)
                if post_pids:
                    complete = _sweep_posix_pids(post_pids, deadline=deadline) and complete
        except (OSError, subprocess.TimeoutExpired):
            complete = False
        finally:
            if owner is not None:
                owner.close()
        return complete, time.monotonic() - started

    def _execute(self, argv, stdout, stderr, out_path=None, err_path=None):
        owner = child = None
        exit_code = None
        run_token = uuid.uuid4().hex
        reason = self._interruption()
        try:
            if reason is None:
                owner = _WindowsJob() if os.name == "nt" else _PosixGroup()
                owner.run_token = run_token
                self._active_run = {"token": run_token, "out": out_path, "err": err_path, "owner": owner}
                child = self._launch(argv, owner, stdout, stderr, run_token=run_token)
                exit_code, reason = self._wait(child)
        except KeyboardInterrupt:
            reason = "cancelled"
        except (OSError, subprocess.SubprocessError):
            reason = "launch-error"
        finally:
            self._cleanup_deadline = time.monotonic() + 5
            complete, cleanup_seconds = self._cleanup(owner, child)
            self._active_run = None
        return {
            "exit_code": exit_code, "reason": reason,
            "timed_out": reason in ("timeout", "idle-timeout"),
            "idle_timed_out": reason == "idle-timeout",
            "cancelled": reason == "cancelled",
            "cleanup_complete": complete, "cleanup_seconds": cleanup_seconds,
            "ownership": {"mechanism": owner.mechanism if owner else "not-started",
                          "root_pid": child.pid if child else None,
                          "run_token": run_token,
                          "assignment_verified": child is not None,
                          "verified": child is not None and complete,
                          "cleanup_scope": "job-object" if os.name == "nt"
                          else "process-group"},
        }

    def run(self, argv, *, phase):
        """Return process facts, not test PASS; duration_seconds aliases wall.

        wall_seconds includes cleanup_seconds. execute_seconds excludes cleanup;
        consumers must not add wall/duration to cleanup when aggregating time.
        """
        if self.deadline is None:
            raise RuntimeError("Process job must be entered before run")
        if not argv:
            raise ValueError("argv must not be empty")
        started = time.monotonic()
        self._sequence += 1
        out_path = self.root / f"{self._sequence}.out"
        err_path = self.root / f"{self._sequence}.err"
        with out_path.open("wb") as stdout, err_path.open("wb") as stderr:
            result = self._execute(argv, stdout, stderr, out_path=out_path, err_path=err_path)
        wall_seconds = time.monotonic() - started
        result.update({
            "schema_version": 1, "phase": phase,
            "stdout": out_path.read_text(encoding="utf-8", errors="replace"),
            "stderr": err_path.read_text(encoding="utf-8", errors="replace"),
            "duration_seconds": wall_seconds, "wall_seconds": wall_seconds,
            "execute_seconds": max(0.0, wall_seconds - result["cleanup_seconds"]),
            "paths": {"home": self.env.get("HOME"), "temp": self.env.get("TMP", self.env.get("TEMP")),
                      "basetemp": str(self.root / "pytest")},
        })
        self._log(result)
        return result


class IsolatedJob(OwnedProcessJob):
    """Layer private pytest homes onto the shared process ownership primitive."""

    def __init__(self, repo, *, timeout_seconds=1800, idle_timeout_seconds=90,
                 compile_exemption_seconds=300, env=None,
                 temp_parent=None, cancel_event=None):
        super().__init__(repo, timeout_seconds=timeout_seconds,
                         idle_timeout_seconds=idle_timeout_seconds,
                         compile_exemption_seconds=compile_exemption_seconds,
                         env=env, temp_parent=temp_parent,
                         cancel_event=cancel_event)
        for key in ("PYTEST_XDIST_WORKER", "PYTEST_XDIST_WORKER_COUNT",
                    "PYTEST_XDIST_TESTRUNUID", "PYTEST_CURRENT_TEST"):
            self.env.pop(key, None)
        if env and "ARCHIFY_CHROME" in env and "TDQ_ARCHIFY_CHROME_WRAPPED" not in env:
            self.env.pop("TDQ_ARCHIFY_CHROME_WRAPPED", None)
            self.env.pop("TDQ_ARCHIFY_CHROME_REAL", None)

    def __enter__(self):
        super().__enter__()
        try:
            self.env.update(_private_environment(self.root / "workers" / "controller", base_env=self.env))
            scripts_dir = Path(__file__).resolve().parent
            repo_scripts = (self.repo / "scripts").resolve()
            if (
                repo_scripts.is_dir()
                and repo_scripts != scripts_dir
                and (repo_scripts / "tdq_test_manifest.py").is_file()
                and (scripts_dir / "tdq_test_manifest.py").is_file()
                and (repo_scripts / "tdq_test_manifest.py").read_bytes()
                == (scripts_dir / "tdq_test_manifest.py").read_bytes()
            ):
                scripts_dir = repo_scripts
            scripts = str(scripts_dir)
            self.env["PYTHONPATH"] = scripts + os.pathsep + self.env.get("PYTHONPATH", "")
            self.env["TDQ_TEST_JOB_ROOT"] = str(self.root)
            return self
        except BaseException:
            super().__exit__(*sys.exc_info())
            raise

    def pytest_args(self):
        """Return plugin and per-job basetemp arguments, preserving tmpdir."""
        return ["-p", "tdq_test_process", "--basetemp=" + str(self.root / "pytest")]
