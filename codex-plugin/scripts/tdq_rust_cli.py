#!/usr/bin/env python3
"""Shared Python-to-Rust CLI shim for TDQ multi-call `tdq-dispatch`.

Locates the platform-specific `tdq-dispatch` binary, verifies its `--version`
against the expected plugin version (cached per binary path and `mtime_ns`),
and executes `tdq-dispatch cli <subcmd> ...`. Returns `None` on disable flags,
missing/incompatible binaries, errors, or exit code 20 so callers fall back to
pure Python transparently.

Env:
    TDQ_RUST_CLI=0          Disable Rust CLI delegation and return None.
    TDQ_HOOK_ENGINE=python  Disable Rust execution globally and return None.
    TDQ_RUST_BIN            Explicit path override for the `tdq-dispatch` binary.
    TDQ_RUST_DEV=1          Include `target/release` fallback even when packaged binaries exist.
    TDQ_LOG=0               Mute ISO-8601 diagnostic logs on stderr.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import utf8_io  # noqa: F401 — forces UTF-8 stdio on Windows

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PLUGIN_VERSION = "2.11.0"
DELEGATE_EXIT_CODE = 20
_CLI_TIMEOUT_SEC = 15.0
_VERSION_TIMEOUT_SEC = 5.0
_VERSION_RE = re.compile(r"\b(\d+\.\d+(?:\.\d+)*)\b")
_VERSION_CACHE: dict[tuple[str, int], tuple[bool, str, str]] = {}


def _log_enabled() -> bool:
    """Return True unless TDQ_LOG=0 disables stderr diagnostics."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message: str) -> None:
    """Emit one ISO-8601 timestamped diagnostic line on stderr."""
    if _log_enabled():
        stamp = datetime.now().replace(microsecond=0).isoformat()
        print(f"[{stamp}] tdq_rust_cli: {message}", file=sys.stderr)


def _subprocess_kwargs() -> dict[str, Any]:
    """Return Windows CREATE_NO_WINDOW flags when running on Windows."""
    if os.name == "nt" or sys.platform.lower().startswith("win"):
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _platform_binary_names() -> tuple[tuple[str, ...], str]:
    """Return candidate binary names and release exe name for current OS/arch."""
    plat = sys.platform.lower()
    if plat.startswith("win"):
        return ("tdq-dispatch.exe",), "tdq-dispatch.exe"
    if hasattr(os, "uname"):
        arch = os.uname().machine.lower()
    else:
        import platform

        arch = platform.machine().lower()
    if plat == "darwin":
        arch_bin = (
            "tdq-dispatch-darwin-arm64"
            if arch in ("arm64", "aarch64")
            else "tdq-dispatch-darwin-x64"
        )
        return (arch_bin, "tdq-dispatch"), "tdq-dispatch"
    if arch in ("x86_64", "amd64", "x64"):
        return ("tdq-dispatch-linux-x86_64", "tdq-dispatch"), "tdq-dispatch"
    return ("tdq-dispatch",), "tdq-dispatch"


def _effective_roots(repo_root: Path | None) -> list[Path]:
    """Return ordered plugin/repo roots from explicit arg, host env vars, or script parent."""
    if repo_root is not None:
        return [Path(repo_root)]
    roots: list[Path] = []
    seen: set[str] = set()
    for env_key in ("PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT", "CODEX_PLUGIN_ROOT"):
        raw = os.environ.get(env_key, "").strip()
        if raw:
            cand = Path(raw).expanduser()
            key = os.path.normcase(os.path.abspath(cand))
            if key not in seen:
                seen.add(key)
                roots.append(cand)
    fallback_key = os.path.normcase(os.path.abspath(PLUGIN_ROOT))
    if fallback_key not in seen:
        roots.append(PLUGIN_ROOT)
    return roots


def _resolve_env_override_bin(env_bin: str, repo_root: Path | None) -> list[Path]:
    """Resolve explicit `TDQ_RUST_BIN` path or relative path under repo/plugin roots."""
    cand = Path(env_bin)
    if cand.is_file():
        return [cand.resolve()]
    bases = (Path(repo_root) if repo_root is not None else None, PLUGIN_ROOT.parent.parent, PLUGIN_ROOT)
    for base in bases:
        if base is not None and (base / env_bin).is_file():
            return [(base / env_bin).resolve()]
    return []


def _collect_root_binaries(
    root: Path,
    names: tuple[str, ...],
    native_exe: str,
    allow_release_if_empty: bool,
) -> list[Path]:
    """Collect packaged and optional target/release binaries under one root."""
    bin_dirs = (
        root / "plugins" / "tdq-workflow-agy" / "bin",
        root / "claude-plugin" / "bin",
        root / "codex-plugin" / "bin",
        root / "bin",
    )
    found = [bdir / name for bdir in bin_dirs for name in names if (bdir / name).is_file()]
    if (allow_release_if_empty and not found) or os.environ.get("TDQ_RUST_DEV") == "1":
        release_bin = root / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / native_exe
        if release_bin.is_file():
            found.append(release_bin)
    return found


def _candidate_binaries(repo_root: Path | None = None) -> list[Path]:
    """Return existing `tdq-dispatch` candidates in priority order."""
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin:
        return _resolve_env_override_bin(env_bin, repo_root)

    names, native_exe = _platform_binary_names()
    candidates: list[Path] = []
    for root in _effective_roots(repo_root):
        candidates.extend(_collect_root_binaries(root, names, native_exe, not candidates))
    return candidates


def resolve_rust_cli_binary(repo_root: Path | None = None) -> Path | None:
    """Locate `tdq-dispatch` binary in env override, repo bin, plugin bin, or release."""
    cands = _candidate_binaries(repo_root)
    return cands[0] if cands else None


def _read_expected_version(repo_root: Path | None) -> str:
    """Read expected plugin version from repo or multi-host plugin manifests."""
    for root in _effective_roots(repo_root):
        manifests = (
            root / "plugins" / "tdq-workflow-agy" / "plugin.json",
            root / "claude-plugin" / ".claude-plugin" / "plugin.json",
            root / "codex-plugin" / ".codex-plugin" / "plugin.json",
            root / "codex-plugin" / "plugin.json",
            root / "plugin.json",
            root / ".claude-plugin" / "plugin.json",
            root / ".codex-plugin" / "plugin.json",
        )
        for manifest in manifests:
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            version = data.get("version") if isinstance(data, dict) else None
            if isinstance(version, str) and version.strip():
                return version.strip()
    return DEFAULT_PLUGIN_VERSION


def _probe_binary_version(bin_path: Path) -> tuple[bool, str, str]:
    """Run `<bin> --version` once per `(path, mtime_ns)` and extract version."""
    try:
        mtime_ns = bin_path.stat().st_mtime_ns
    except OSError as exc:
        return False, "", f"stat failed: {exc}"

    cache_key = (str(bin_path), mtime_ns)
    cached = _VERSION_CACHE.get(cache_key)
    if cached is not None:
        return cached

    result = _run_version_probe(bin_path)
    _VERSION_CACHE[cache_key] = result
    return result


def _run_version_probe(bin_path: Path) -> tuple[bool, str, str]:
    """Execute `<bin> --version` and parse a non-legacy version string."""
    try:
        proc = subprocess.run(
            [str(bin_path), "--version"],
            check=False,
            input="",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=_VERSION_TIMEOUT_SEC,
            **_subprocess_kwargs(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, "", f"--version failed: {exc}"

    if proc.returncode != 0:
        return False, "", f"--version exited {proc.returncode}"

    lines = (proc.stdout or "").strip().splitlines()
    first_line = lines[0].strip() if lines else ""
    if not first_line or first_line.startswith("{"):
        return False, "", "legacy or empty --version output"

    match = _VERSION_RE.search(first_line)
    if not match:
        return False, "", f"unparseable version output: {first_line[:40]}"
    return True, match.group(1), first_line


def _version_matches(actual: str, expected: str) -> bool:
    """Check exact or boundary-safe prefix match between actual and expected versions."""
    exp = expected.strip()
    if not exp:
        return True
    return actual == exp or actual.startswith((f"{exp}.", f"{exp}-", f"{exp}+"))


def _verify_binary(
    bin_path: Path, expected_version: str | None, repo_root: Path | None
) -> bool:
    """Verify binary supports `--version` and matches expected version prefix."""
    ok, actual, reason = _probe_binary_version(bin_path)
    if not ok:
        _log(f"skipping rust cli ({bin_path.name}): {reason}")
        return False
    target = expected_version if expected_version is not None else _read_expected_version(repo_root)
    if not _version_matches(actual, target):
        _log(f"version mismatch for {bin_path.name}: got {actual}, expected {target}")
        return False
    return True


def _build_run_kwargs(stdin_text: str | None, repo_root: Path | None) -> dict[str, Any]:
    """Build subprocess keyword arguments for executing `tdq-dispatch cli`."""
    run_kwargs: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": _CLI_TIMEOUT_SEC,
        "cwd": str(repo_root) if repo_root is not None else None,
        **_subprocess_kwargs(),
    }
    if stdin_text is None:
        run_kwargs["stdin"] = subprocess.DEVNULL
    else:
        run_kwargs["input"] = stdin_text
    return run_kwargs


def _run_candidate_binary(
    bin_path: Path,
    subcmd: str,
    args: list[str],
    stdin_text: str | None,
    expected_version: str | None,
    repo_root: Path | None,
    single_spawn: bool,
) -> tuple[str, tuple[int, str, str] | None]:
    """Execute one candidate binary and return status (`ok`, `delegate`, or `skip`)."""
    use_single = single_spawn or os.environ.get("TDQ_RUST_SINGLE_SPAWN", "0") == "1"
    if use_single:
        target = expected_version if expected_version is not None else _read_expected_version(repo_root)
        cmd = [str(bin_path), "cli", "--expect-version", target, subcmd, *args]
    else:
        if not _verify_binary(bin_path, expected_version, repo_root):
            return "skip", None
        cmd = [str(bin_path), "cli", subcmd, *args]

    try:
        proc = subprocess.run(cmd, **_build_run_kwargs(stdin_text, repo_root))
    except (OSError, subprocess.SubprocessError) as exc:
        _log(f"rust cli error on {subcmd}: {exc}")
        return "skip", None

    if proc.returncode == DELEGATE_EXIT_CODE:
        if use_single and not _verify_binary(bin_path, expected_version, repo_root):
            return "skip", None
        if not use_single or os.environ.get("TDQ_RUST_CLI_DEBUG") == "1":
            _log(f"rust cli delegated subcmd={subcmd} (rc={DELEGATE_EXIT_CODE})")
        return "delegate", None
    return "ok", (proc.returncode, proc.stdout, proc.stderr)


def try_run_rust_cli(
    subcmd: str,
    args: list[str],
    stdin_text: str | None = None,
    expected_version: str | None = None,
    repo_root: Path | None = None,
    single_spawn: bool = False,
) -> tuple[int, str, str] | None:
    """Run `tdq-dispatch cli <subcmd> ...` or return `None` to delegate to Python."""
    if os.environ.get("TDQ_RUST_CLI", "1") == "0" or os.environ.get("TDQ_HOOK_ENGINE") == "python":
        return None

    candidates = _candidate_binaries(repo_root)
    if not candidates:
        _log(f"binary missing for subcmd={subcmd}; falling back to python")
        return None
    for bin_path in candidates:
        status, res = _run_candidate_binary(
            bin_path, subcmd, args, stdin_text, expected_version, repo_root, single_spawn
        )
        if status == "ok":
            return res
        if status == "delegate":
            return None
    return None


def try_forward_to_rust_cli(subcmd: str, argv: list[str], single_spawn: bool = True) -> int | None:
    """Delegate a script CLI invocation to `tdq-dispatch cli <subcmd>` and replay stdio/rc."""
    res = try_run_rust_cli(subcmd, list(argv), single_spawn=single_spawn)
    if res is None:
        return None
    rc, out, err = res
    if err:
        sys.stderr.write(err)
    if out:
        sys.stdout.write(out)
    return rc
