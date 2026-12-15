#!/usr/bin/env python3
"""OS-level command sandboxing (macOS Seatbelt `sandbox-exec`, Linux `bwrap`).

Allows broad read access while restricting writes strictly to declared
workspace build/state directories and temporary directories, never touching
`~/.tdq` or Chrome `--userDataDir` profiles. Always injects `TDQ_RTK=0`,
`RTK_DISABLED=1`, and `TDQ_KHOI_TAO_NEN=0` into sandboxed child environments.

Env: TDQ_LOG=0 silences ISO-8601 stderr diagnostics.
"""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

import tdq_test_process  # noqa: E402
import utf8_io  # noqa: E402,F401

SANDBOX_ENV_OVERRIDES = {
    "TDQ_RTK": "0",
    "RTK_DISABLED": "1",
    "TDQ_KHOI_TAO_NEN": "0",
}
_WORKSPACE_RW_REL = ("target", os.path.join("docs", "tdq"), ".pytest_cache")


def _log(message: str, env: Mapping[str, str] | None = None) -> None:
    """Emit one ISO-8601 diagnostic line to stderr unless TDQ_LOG=0."""
    active = os.environ if env is None else env
    if str(active.get("TDQ_LOG", os.environ.get("TDQ_LOG", "1"))) != "0":
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        print(f"[{stamp}] tdq_sandbox: {message}", file=sys.stderr)


def sandbox_env(base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return a copy of `base_env` with RTK and background-init disabled."""
    merged = dict(os.environ if base_env is None else base_env)
    merged.update(SANDBOX_ENV_OVERRIDES)
    return merged


def _home_candidates(env: Mapping[str, str]) -> list[Path]:
    homes: list[Path] = []
    for key in ("HOME", "USERPROFILE"):
        raw = str(env.get(key) or "").strip()
        if raw:
            homes.append(Path(raw).expanduser())
    try:
        homes.append(Path.home())
    except RuntimeError:
        pass
    return _dedupe_resolved(homes)


def _dedupe_resolved(paths: Sequence[Path]) -> list[Path]:
    out: list[Path] = []
    seen: set[str] = set()
    for raw in paths:
        for cand in (raw, Path(os.path.realpath(os.fspath(raw)))):
            key = os.fspath(cand)
            if key and key not in seen:
                seen.add(key)
                out.append(cand)
    return out


def _extract_user_data_args(extra_argv: Sequence[str]) -> list[Path]:
    found: list[Path] = []
    items = [str(a) for a in extra_argv]
    for idx, arg in enumerate(items):
        for prefix in ("--user-data-dir=", "--userDataDir="):
            if arg.startswith(prefix):
                val = arg[len(prefix):].strip()
                if val:
                    found.append(Path(val).expanduser())
        if arg in ("--user-data-dir", "--userDataDir") and idx + 1 < len(items):
            val = items[idx + 1].strip()
            if val:
                found.append(Path(val).expanduser())
    return found


def forbidden_chrome_profile_paths(
    env: Mapping[str, str] | None = None,
    extra_argv: Sequence[str] = (),
) -> list[Path]:
    """Return browser profile paths denied for BOTH read and write inside sandbox."""
    active_env = os.environ if env is None else env
    candidates: list[Path] = []
    for home in _home_candidates(active_env):
        candidates.extend([
            home / "Library" / "Application Support" / "Google" / "Chrome",
            home / "Library" / "Application Support" / "Chromium",
            home / "Library" / "Application Support" / "Microsoft Edge",
            home / "Library" / "Application Support" / "BraveSoftware",
            home / ".config" / "google-chrome",
            home / ".config" / "chromium",
            home / ".config" / "microsoft-edge",
            home / ".config" / "BraveSoftware",
        ])
    for key in ("CHROME_USER_DATA_DIR", "USER_DATA_DIR"):
        raw = str(active_env.get(key) or "").strip()
        if raw:
            candidates.append(Path(raw).expanduser())
    candidates.extend(_extract_user_data_args(extra_argv))
    return _dedupe_resolved(candidates)


def denied_write_paths(
    env: Mapping[str, str] | None = None,
    extra_argv: Sequence[str] = (),
) -> list[Path]:
    """Return paths that sandboxed processes must NEVER write to (`~/.tdq` + browser profiles)."""
    active_env = os.environ if env is None else env
    candidates: list[Path] = [home / ".tdq" for home in _home_candidates(active_env)]
    candidates.extend(forbidden_chrome_profile_paths(active_env, extra_argv=extra_argv))
    return _dedupe_resolved(candidates)


def _is_under_any(path: Path, roots: Sequence[Path]) -> bool:
    real_p = Path(os.path.realpath(os.fspath(path)))
    for root in roots:
        real_r = Path(os.path.realpath(os.fspath(root)))
        if real_p == real_r or real_p.is_relative_to(real_r):
            return True
    return False


def allowed_rw_paths(
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    env: Mapping[str, str] | None = None,
    extra_argv: Sequence[str] = (),
) -> list[Path]:
    """Return resolved RW paths excluding `~/.tdq` and Chrome profile roots."""
    active_env = os.environ if env is None else env
    ws = Path(workspace_root).resolve()
    raw: list[Path] = [ws / rel for rel in _WORKSPACE_RW_REL]
    for var in ("TMPDIR", "TMP", "TEMP", "TDQ_TEST_JOB_ROOT", "SCCACHE_DIR"):
        val = str(active_env.get(var) or "").strip()
        if val:
            raw.append(Path(val))
    if os.name != "nt":
        raw.extend([Path("/private/tmp"), Path("/tmp"), Path("/private/var/folders")])
    raw.extend(Path(p) for p in extra_rw_dirs)
    denied = denied_write_paths(active_env, extra_argv=extra_argv)
    filtered = [p for p in _dedupe_resolved(raw) if not _is_under_any(p, denied)]
    return filtered


def collect_sandbox_rw_dirs(
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    env: Mapping[str, str] | None = None,
    extra_argv: Sequence[str] = (),
) -> list[Path]:
    """Alias matching Rust `sandbox::collect_sandbox_rw_dirs`."""
    return allowed_rw_paths(workspace_root, extra_rw_dirs=extra_rw_dirs, env=env, extra_argv=extra_argv)


def _sbpl_escape(path: Path) -> str:
    text = os.fspath(path).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def build_seatbelt_profile(
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    env: Mapping[str, str] | None = None,
    extra_argv: Sequence[str] = (),
) -> str:
    """Build macOS Seatbelt SBPL profile matching Rust `sandbox.rs` (deny-default + trailing denies)."""
    active_env = os.environ if env is None else env
    rw_paths = allowed_rw_paths(workspace_root, extra_rw_dirs, env=active_env, extra_argv=extra_argv)
    chrome_paths = forbidden_chrome_profile_paths(active_env, extra_argv=extra_argv)
    tdq_paths = _dedupe_resolved([home / ".tdq" for home in _home_candidates(active_env)])
    allow_rules = " ".join(f"(subpath {_sbpl_escape(p)})" for p in rw_paths)
    chrome_rules = " ".join(f"(subpath {_sbpl_escape(p)})" for p in chrome_paths)
    tdq_rules = " ".join(f"(subpath {_sbpl_escape(p)})" for p in tdq_paths)
    lines = [
        "(version 1)",
        "(deny default)",
        "(allow process*)",
        "(allow signal)",
        "(allow sysctl-read)",
        "(allow mach-lookup)",
        "(allow ipc-posix*)",
        "(allow file-read*)",
        '(allow file-write* (literal "/dev/null") (literal "/dev/zero") '
        '(literal "/dev/dtracehelper") (literal "/dev/tty") (regex #"^/dev/fd/"))',
    ]
    if allow_rules:
        lines.append(f"(allow file-write* {allow_rules})")
    if chrome_rules:
        lines.append(f"(deny file-read* file-write* {chrome_rules})")
    if tdq_rules:
        lines.append(f"(deny file-write* {tdq_rules})")
    return "\n".join(lines)


def build_bwrap_command(
    argv: Sequence[str],
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """Build Linux bubblewrap command mounting `/` RO, binding RW dirs, then masking Chrome & `~/.tdq`."""
    active_env = os.environ if env is None else env
    bwrap_bin = shutil.which("bwrap") or "bwrap"
    cmd = [bwrap_bin, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc"]
    for rw in allowed_rw_paths(workspace_root, extra_rw_dirs, env=active_env, extra_argv=argv):
        if rw.exists():
            cmd.extend(["--bind", os.fspath(rw), os.fspath(rw)])
    for cdir in forbidden_chrome_profile_paths(active_env, extra_argv=argv):
        if cdir.is_dir():
            cmd.extend(["--tmpfs", os.fspath(cdir)])
    for home in _home_candidates(active_env):
        tdq_dir = home / ".tdq"
        if tdq_dir.is_dir():
            cmd.extend(["--ro-bind", os.fspath(tdq_dir), os.fspath(tdq_dir)])
    cmd.append("--")
    cmd.extend(os.fspath(a) for a in argv)
    return cmd


def detect_sandbox_backend() -> tuple[str, str] | tuple[None, None]:
    """Detect `(backend_name, executable_path)` for the active host OS."""
    if sys.platform == "darwin":
        sb = shutil.which("sandbox-exec") or ("/usr/bin/sandbox-exec" if os.path.isfile("/usr/bin/sandbox-exec") else None)
        return ("sandbox-exec", sb) if sb else (None, None)
    if sys.platform.startswith("linux"):
        bw = shutil.which("bwrap")
        return ("bwrap", bw) if bw else (None, None)
    return None, None


def _linked_git_project_root(workspace_root: Path, env: Mapping[str, str]) -> Path | None:
    """Resolve linked worktree's parent repository root via TDQ_PROJECT_DIR or .git commondir."""
    env_dir = str(env.get("TDQ_PROJECT_DIR") or "").strip()
    if env_dir and os.path.isdir(env_dir):
        return Path(env_dir)
    git_file = workspace_root / ".git"
    if not git_file.is_file():
        return None
    try:
        raw = git_file.read_text(encoding="utf-8")
    except OSError:
        return None
    gd_raw = next((ln.strip()[7:].strip() for ln in raw.splitlines() if ln.strip().startswith("gitdir:")), "")
    if not gd_raw:
        return None
    gd = Path(gd_raw) if Path(gd_raw).is_absolute() else (workspace_root / gd_raw)
    try:
        common_raw = (gd / "commondir").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    cp = Path(common_raw) if Path(common_raw).is_absolute() else (gd / common_raw)
    return cp.parent if common_raw else None


def _resolve_sccache_basedirs(workspace_root: Path, env: Mapping[str, str]) -> str:
    """Build OS-separated deduplicated absolute `SCCACHE_BASEDIRS` for repo and worktree roots."""
    roots: list[Path] = [workspace_root.resolve()]
    proj = _linked_git_project_root(workspace_root, env)
    if proj is not None:
        roots.append(proj.resolve())
    ordered = [os.fspath(p) for p in _dedupe_resolved(roots) if p.is_absolute()]
    existing = str(env.get("SCCACHE_BASEDIRS") or "").strip()
    if existing:
        for item in existing.split(os.pathsep):
            clean = item.strip()
            if clean and os.path.isabs(clean) and clean not in ordered:
                ordered.append(clean)
    return os.pathsep.join(ordered)


def _configure_sandbox_build_env(
    child_env: dict[str, str],
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]],
    extra_argv: Sequence[str],
) -> None:
    """Enforce per-workspace CARGO_TARGET_DIR and configure in-process sccache or safe fallback."""
    ws = Path(workspace_root).resolve()
    ws_target = Path(os.path.realpath(os.fspath(ws))) / "target"
    allowed_targets = [ws_target, *(Path(p).resolve() for p in extra_rw_dirs)]
    cur_tgt = str(child_env.get("CARGO_TARGET_DIR") or "").strip()
    if not cur_tgt or not _is_under_any(Path(cur_tgt), allowed_targets):
        child_env["CARGO_TARGET_DIR"] = os.fspath(ws_target)
    sccache_exe = shutil.which("sccache", path=child_env.get("PATH"))
    raw_scc = str(child_env.get("SCCACHE_DIR") or "").strip()
    denied = denied_write_paths(child_env, extra_argv=extra_argv)
    valid_scc_dir = bool(raw_scc) and not _is_under_any(Path(raw_scc), denied)
    if sccache_exe and valid_scc_dir:
        child_env["RUSTC_WRAPPER"] = "sccache"
        child_env["SCCACHE_NO_DAEMON"] = "1"
        child_env["SCCACHE_BASEDIRS"] = _resolve_sccache_basedirs(ws, child_env)
    else:
        had_wrapper = child_env.pop("RUSTC_WRAPPER", None)
        if had_wrapper or sccache_exe:
            _log("sccache disabled in sandbox (missing sccache or SCCACHE_DIR); omitted RUSTC_WRAPPER", env=child_env)


def wrap_sandbox_command(
    argv: Sequence[str],
    workspace_root: str | os.PathLike[str],
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    env: Mapping[str, str] | None = None,
    *,
    require_sandbox: bool = False,
) -> tuple[list[str], dict[str, str], str]:
    """Wrap `argv` with OS sandbox + sanitized child env; return `(cmd, env, backend)`."""
    if not argv:
        raise ValueError("argv must not be empty")
    child_env = sandbox_env(env)
    cmd_strs = [os.fspath(a) for a in argv]
    _configure_sandbox_build_env(child_env, workspace_root, extra_rw_dirs, cmd_strs)
    backend, exe = detect_sandbox_backend()
    if backend == "sandbox-exec" and exe:
        profile = build_seatbelt_profile(
            workspace_root, extra_rw_dirs=extra_rw_dirs, env=child_env, extra_argv=cmd_strs
        )
        return [exe, "-p", profile, "--", *cmd_strs], child_env, "sandbox-exec"
    if backend == "bwrap" and exe:
        return build_bwrap_command(cmd_strs, workspace_root, extra_rw_dirs=extra_rw_dirs, env=child_env), child_env, "bwrap"
    if require_sandbox:
        raise RuntimeError(f"OS sandbox backend unavailable on platform {sys.platform}")
    _log(f"sandbox backend unavailable on {sys.platform}; executing with env isolation only", env=child_env)
    return cmd_strs, child_env, "none"


def _filter_sandbox_stderr(stderr_text: str) -> str:
    lines = [
        ln for ln in stderr_text.splitlines(keepends=True)
        if not ln.startswith(("sandbox-exec:", "bwrap:"))
    ]
    return "".join(lines)


def run_sandboxed(
    argv: Sequence[str],
    workspace_root: str | os.PathLike[str],
    *,
    extra_rw_dirs: Sequence[str | os.PathLike[str]] = (),
    timeout_seconds: float = 120.0,
    env: Mapping[str, str] | None = None,
    require_sandbox: bool = False,
) -> dict[str, Any]:
    """Execute `argv` inside the OS sandbox under OwnedProcessJob PGID ownership."""
    wrapped, child_env, backend = wrap_sandbox_command(
        argv, workspace_root, extra_rw_dirs=extra_rw_dirs, env=env, require_sandbox=require_sandbox
    )
    _log(f"running backend={backend} workspace={workspace_root}", env=child_env)
    with tdq_test_process.OwnedProcessJob(
        workspace_root,
        timeout_seconds=timeout_seconds,
        idle_timeout_seconds=min(90.0, timeout_seconds),
        env=child_env,
    ) as job:
        proc = job.run(wrapped, phase="sandbox")
    clean_err = _filter_sandbox_stderr(proc.get("stderr", ""))
    exit_code = 124 if proc.get("timed_out") else proc.get("exit_code")
    ok = exit_code == 0 and not proc.get("timed_out") and proc.get("cleanup_complete")
    return {
        "ok": bool(ok),
        "exit_code": exit_code if exit_code is not None else 1,
        "backend": backend,
        "stdout": proc.get("stdout", ""),
        "stderr": clean_err,
        "timed_out": bool(proc.get("timed_out")),
        "cleanup_complete": bool(proc.get("cleanup_complete")),
    }


def _parse_cli_args(argv: Sequence[str]) -> tuple[dict[str, Any], list[str], int]:
    opts: dict[str, Any] = {
        "workspace": os.getcwd(), "rw": [], "timeout": 120.0,
        "require_sandbox": False, "json": False,
    }
    i = 0
    items = list(argv)
    while i < len(items):
        arg = items[i]
        if arg == "--":
            return opts, items[i + 1:], -1
        if arg in ("-h", "--help"):
            print("Usage: tdq_sandbox.py [--workspace DIR] [--rw DIR] [--timeout SEC] [--require-sandbox] [--json] -- <cmd...>")
            return opts, [], 0
        if arg == "--json":
            opts["json"] = True
        elif arg == "--require-sandbox":
            opts["require_sandbox"] = True
        elif arg in ("--workspace", "--rw", "--timeout") and i + 1 < len(items):
            val = items[i + 1]
            if arg == "--workspace":
                opts["workspace"] = val
            elif arg == "--rw":
                opts["rw"].append(val)
            else:
                opts["timeout"] = float(val)
            i += 1
        elif arg.startswith("-"):
            print(f"Unknown option: {arg}", file=sys.stderr)
            return opts, [], 2
        else:
            return opts, items[i:], -1
        i += 1
    return opts, [], -1


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for executing commands inside the OS sandbox."""
    import json
    raw = sys.argv[1:] if argv is None else argv
    try:
        opts, cmd, rc = _parse_cli_args(raw)
    except ValueError as exc:
        print(f"Invalid argument: {exc}", file=sys.stderr)
        return 2
    if rc >= 0:
        return rc
    if not cmd:
        print("Missing command to run inside sandbox.", file=sys.stderr)
        return 2
    try:
        res = run_sandboxed(
            cmd, opts["workspace"], extra_rw_dirs=opts["rw"],
            timeout_seconds=opts["timeout"], require_sandbox=opts["require_sandbox"],
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Sandbox execution failed: {exc}", file=sys.stderr)
        return 1
    if opts["json"]:
        print(json.dumps(res, ensure_ascii=False))
    else:
        if res["stdout"]:
            sys.stdout.write(res["stdout"])
        if res["stderr"]:
            sys.stderr.write(res["stderr"])
    return 0 if res["ok"] else int(res["exit_code"] or 1)


if __name__ == "__main__":
    sys.exit(main())
