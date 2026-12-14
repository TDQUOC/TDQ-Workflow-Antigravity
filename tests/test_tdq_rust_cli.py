"""Tests for scripts/tdq_rust_cli.py — shared Rust CLI shim and binary resolver."""

from __future__ import annotations

import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _write_fake_binary(
    tmp_path: Path,
    *,
    version_out: str | None = None,
    version_rc: int = 0,
    cli_rc: int = 0,
    cli_stdout: str = "",
    cli_stderr: str = "",
    sleep_sec: float = 0.0,
    record_log: Path | None = None,
) -> Path:
    """Create a real executable wrapper in tmp_path backed by Python."""
    if version_out is None:
        import tdq_rust_cli

        version_out = f"tdq-dispatch {tdq_rust_cli.DEFAULT_PLUGIN_VERSION} (abc1234)"
    py_script = tmp_path / "fake_tdq_dispatch.py"
    py_script.write_text(
        textwrap.dedent(
            f"""
            import json
            import os
            import sys
            import time

            args = sys.argv[1:]
            record_path = {str(record_log)!r}
            if record_path and record_path != "None":
                with open(record_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(args) + "\\n")

            if args == ["--version"]:
                sys.stdout.write({version_out!r})
                sys.exit({version_rc})

            if {sleep_sec!r} > 0:
                time.sleep({sleep_sec!r})

            stdin_data = sys.stdin.read()
            payload_out = {cli_stdout!r}
            if payload_out == "__ECHO__":
                payload_out = json.dumps({{
                    "args": args,
                    "stdin": stdin_data,
                    "cwd": os.getcwd(),
                }})
            sys.stdout.write(payload_out)
            sys.stderr.write({cli_stderr!r})
            sys.exit({cli_rc})
            """
        ).lstrip(),
        encoding="utf-8",
    )
    if sys.platform.startswith("win"):
        wrapper = tmp_path / "fake_tdq_dispatch.cmd"
        wrapper.write_text(
            f'@echo off\r\n"{sys.executable}" -X utf8 "{py_script}" %*\r\n',
            encoding="utf-8",
        )
    else:
        wrapper = tmp_path / "fake_tdq_dispatch.sh"
        wrapper.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" -X utf8 "{py_script}" "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
    return wrapper


@pytest.fixture(autouse=True)
def _clean_env_and_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep each test isolated from inherited env vars and module cache."""
    for key in (
        "TDQ_RUST_CLI",
        "TDQ_HOOK_ENGINE",
        "TDQ_RUST_BIN",
        "TDQ_LOG",
        "TDQ_RUST_DEV",
        "TDQ_RUST_SINGLE_SPAWN",
        "TDQ_RUST_CLI_DEBUG",
    ):
        monkeypatch.delenv(key, raising=False)
    import tdq_rust_cli

    tdq_rust_cli._VERSION_CACHE.clear()


@pytest.mark.parametrize(
    ("plat", "arch", "names"),
    [
        ("win32", "AMD64", ("tdq-dispatch.exe",)),
        ("linux", "x86_64", ("tdq-dispatch-linux-x86_64", "tdq-dispatch")),
        ("darwin", "arm64", ("tdq-dispatch-darwin-arm64", "tdq-dispatch")),
        ("darwin", "x86_64", ("tdq-dispatch-darwin-x64", "tdq-dispatch")),
    ],
)
def test_resolve_binary_names_by_platform(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    plat: str,
    arch: str,
    names: tuple[str, ...],
) -> None:
    import tdq_rust_cli

    monkeypatch.setattr(sys, "platform", plat)
    monkeypatch.setattr(platform, "machine", lambda: arch)
    if hasattr(os, "uname"):
        monkeypatch.setattr(os, "uname", lambda: SimpleNamespace(machine=arch))

    for idx, name in enumerate(names):
        repo = tmp_path / f"case_{idx}"
        target = repo / "bin" / name
        target.parent.mkdir(parents=True)
        target.write_bytes(b"bin")
        assert tdq_rust_cli.resolve_rust_cli_binary(repo) == target


def test_resolve_binary_priority_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")

    release_bin = tmp_path / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / "tdq-dispatch.exe"
    release_bin.parent.mkdir(parents=True)
    release_bin.write_bytes(b"release")
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == release_bin

    root_bin = tmp_path / "bin" / "tdq-dispatch.exe"
    root_bin.parent.mkdir(parents=True)
    root_bin.write_bytes(b"root")
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == root_bin

    plugin_bin = tmp_path / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe"
    plugin_bin.parent.mkdir(parents=True)
    plugin_bin.write_bytes(b"plugin")
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == plugin_bin

    env_bin = tmp_path / "custom" / "override.exe"
    env_bin.parent.mkdir(parents=True)
    env_bin.write_bytes(b"env")
    monkeypatch.setenv("TDQ_RUST_BIN", str(env_bin))
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == env_bin


def test_candidate_binaries_excludes_target_release_unless_dev_or_no_packaged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")

    release_bin = tmp_path / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / "tdq-dispatch.exe"
    release_bin.parent.mkdir(parents=True)
    release_bin.write_bytes(b"release")
    assert tdq_rust_cli._candidate_binaries(tmp_path) == [release_bin]

    root_bin = tmp_path / "bin" / "tdq-dispatch.exe"
    root_bin.parent.mkdir(parents=True)
    root_bin.write_bytes(b"root")
    assert tdq_rust_cli._candidate_binaries(tmp_path) == [root_bin]

    plugin_bin = tmp_path / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe"
    plugin_bin.parent.mkdir(parents=True)
    plugin_bin.write_bytes(b"plugin")
    assert tdq_rust_cli._candidate_binaries(tmp_path) == [plugin_bin, root_bin]

    monkeypatch.setenv("TDQ_RUST_DEV", "1")
    assert tdq_rust_cli._candidate_binaries(tmp_path) == [plugin_bin, root_bin, release_bin]


def test_disabled_by_env_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    bin_path = _write_fake_binary(tmp_path, cli_stdout="ok")
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    monkeypatch.setenv("TDQ_RUST_CLI", "0")
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None

    monkeypatch.delenv("TDQ_RUST_CLI")
    monkeypatch.setenv("TDQ_HOOK_ENGINE", "python")
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None


def test_missing_binary_returns_none(tmp_path: Path) -> None:
    import tdq_rust_cli

    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) is None
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None


def test_rc_20_delegates_to_python(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    bin_path = _write_fake_binary(tmp_path, cli_rc=20)
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    res = tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path)
    assert res is None


@pytest.mark.parametrize("single_spawn", [False, True])
def test_rc_20_verified_binary_stops_loop_never_falls_through(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    single_spawn: bool,
) -> None:
    import tdq_rust_cli

    ver = tdq_rust_cli.DEFAULT_PLUGIN_VERSION
    d1, d2 = tmp_path / "cand1", tmp_path / "cand2"
    d1.mkdir()
    d2.mkdir()
    log1, log2 = tmp_path / "cand1.jsonl", tmp_path / "cand2.jsonl"
    cand1 = _write_fake_binary(
        d1,
        version_out=f"tdq-dispatch {ver} (ok)\n",
        cli_rc=20,
        record_log=log1,
    )
    cand2 = _write_fake_binary(
        d2,
        version_out="tdq-dispatch 0.100.0 (stale)\n",
        cli_rc=0,
        cli_stdout="{}\n",
        record_log=log2,
    )
    monkeypatch.setattr(tdq_rust_cli, "_candidate_binaries", lambda _root=None: [cand1, cand2])
    monkeypatch.setenv("TDQ_LOG", "0")

    res1 = tdq_rust_cli.try_run_rust_cli(
        "doc-lint",
        ["file.md"],
        expected_version=ver,
        repo_root=tmp_path,
        single_spawn=single_spawn,
    )
    assert res1 is None
    assert capsys.readouterr().err == ""
    assert not log2.exists()

    res2 = tdq_rust_cli.try_run_rust_cli(
        "doc-lint",
        ["file.md"],
        expected_version=ver,
        repo_root=tmp_path,
        single_spawn=single_spawn,
    )
    assert res2 is None
    assert capsys.readouterr().err == ""
    assert not log2.exists()

    calls1 = [json.loads(line) for line in log1.read_text(encoding="utf-8").splitlines()]
    if single_spawn:
        assert calls1 == [
            ["cli", "--expect-version", ver, "doc-lint", "file.md"],
            ["--version"],
            ["cli", "--expect-version", ver, "doc-lint", "file.md"],
        ]
    else:
        assert calls1 == [
            ["--version"],
            ["cli", "doc-lint", "file.md"],
            ["cli", "doc-lint", "file.md"],
        ]


def test_single_spawn_version_mismatch_rc_20_skips_to_fresh_binary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    ver = tdq_rust_cli.DEFAULT_PLUGIN_VERSION
    stale_dir, fresh_dir = tmp_path / "stale", tmp_path / "fresh"
    stale_dir.mkdir()
    fresh_dir.mkdir()
    stale_log, fresh_log = tmp_path / "stale.jsonl", tmp_path / "fresh.jsonl"
    stale_bin = _write_fake_binary(
        stale_dir,
        version_out="tdq-dispatch 2.4.0 (old)\n",
        cli_rc=20,
        record_log=stale_log,
    )
    fresh_bin = _write_fake_binary(
        fresh_dir,
        version_out=f"tdq-dispatch {ver} (new)\n",
        cli_rc=0,
        cli_stdout="ok\n",
        record_log=fresh_log,
    )
    monkeypatch.setattr(tdq_rust_cli, "_candidate_binaries", lambda _root=None: [stale_bin, fresh_bin])

    res = tdq_rust_cli.try_run_rust_cli(
        "state-get",
        ["phase"],
        expected_version=ver,
        repo_root=tmp_path,
        single_spawn=True,
    )
    assert res == (0, "ok\n", "")
    assert [json.loads(line) for line in stale_log.read_text(encoding="utf-8").splitlines()] == [
        ["cli", "--expect-version", ver, "state-get", "phase"],
        ["--version"],
    ]
    assert [json.loads(line) for line in fresh_log.read_text(encoding="utf-8").splitlines()] == [
        ["cli", "--expect-version", ver, "state-get", "phase"],
    ]


def test_version_mismatch_and_legacy_json_return_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    bin_path = _write_fake_binary(tmp_path, version_out="tdq-dispatch 0.107.0 (oldsha)")
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))
    assert (
        tdq_rust_cli.try_run_rust_cli(
            "state-get", ["phase"], expected_version="0.108.0", repo_root=tmp_path
        )
        is None
    )

    legacy_dir = tmp_path / "legacy"
    legacy_dir.mkdir()
    legacy_bin = _write_fake_binary(legacy_dir, version_out="{}\n")
    monkeypatch.setenv("TDQ_RUST_BIN", str(legacy_bin))
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None


def test_default_expected_version_reads_plugin_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    plugin_json = tmp_path / "plugins" / "tdq-workflow-agy" / "plugin.json"
    plugin_json.parent.mkdir(parents=True)
    plugin_json.write_text(json.dumps({"version": "0.200.0"}), encoding="utf-8")

    bin_path = _write_fake_binary(tmp_path, version_out="tdq-dispatch 0.108.0 (abc)")
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None


def test_happy_path_and_version_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    ver = tdq_rust_cli.DEFAULT_PLUGIN_VERSION
    expected_prefix = ".".join(ver.split(".")[:2])
    record_log = tmp_path / "calls.jsonl"
    bin_path = _write_fake_binary(
        tmp_path,
        version_out=f"tdq-dispatch {ver} (abc1234)\n",
        cli_rc=0,
        cli_stdout="__ECHO__",
        cli_stderr="diag-err\n",
        record_log=record_log,
    )
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    first = tdq_rust_cli.try_run_rust_cli(
        "ccr", ["summarize", "--stdin"], stdin_text="hello", repo_root=tmp_path
    )
    assert first is not None
    rc, out, err = first
    assert rc == 0
    assert err == "diag-err\n"
    data = json.loads(out)
    assert data["args"] == ["cli", "ccr", "summarize", "--stdin"]
    assert data["stdin"] == "hello"
    assert Path(data["cwd"]).resolve() == tmp_path.resolve()

    second = tdq_rust_cli.try_run_rust_cli(
        "state-get", ["phase"], expected_version=expected_prefix, repo_root=tmp_path
    )
    assert second is not None and second[0] == 0

    calls = [json.loads(line) for line in record_log.read_text(encoding="utf-8").splitlines()]
    version_calls = [c for c in calls if c == ["--version"]]
    assert len(version_calls) == 1

    # Bump mtime_ns to prove cache invalidates on binary replacement.
    stat_now = bin_path.stat()
    os.utime(bin_path, ns=(stat_now.st_atime_ns, stat_now.st_mtime_ns + 1_000_000))
    third = tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path)
    assert third is not None and third[0] == 0
    calls_after = [json.loads(line) for line in record_log.read_text(encoding="utf-8").splitlines()]
    assert len([c for c in calls_after if c == ["--version"]]) == 2


def test_nonzero_exit_other_than_20_is_returned(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    bin_path = _write_fake_binary(tmp_path, cli_rc=1, cli_stdout="violation\n")
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    res = tdq_rust_cli.try_run_rust_cli("i18n-check", ["scripts/"], repo_root=tmp_path)
    assert res == (1, "violation\n", "")


def test_timeout_and_oserror_return_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import tdq_rust_cli

    slow_bin = _write_fake_binary(tmp_path, sleep_sec=2.0)
    monkeypatch.setenv("TDQ_RUST_BIN", str(slow_bin))
    monkeypatch.setattr(tdq_rust_cli, "_CLI_TIMEOUT_SEC", 0.2)
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None

    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    bad_bin = bad_dir / ("tdq-dispatch.exe" if sys.platform.startswith("win") else "tdq-dispatch")
    bad_bin.write_bytes(b"not-an-executable-binary")
    if not sys.platform.startswith("win"):
        bad_bin.chmod(0o644)
    monkeypatch.setenv("TDQ_RUST_BIN", str(bad_bin))
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None


def test_tdq_log_iso_timestamp_and_mute(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import tdq_rust_cli

    bin_path = _write_fake_binary(tmp_path, cli_rc=20)
    monkeypatch.setenv("TDQ_RUST_BIN", str(bin_path))

    monkeypatch.setenv("TDQ_LOG", "1")
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None
    err_on = capsys.readouterr().err
    assert re.search(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] tdq_rust_cli:", err_on, re.M)

    tdq_rust_cli._VERSION_CACHE.clear()
    monkeypatch.setenv("TDQ_LOG", "0")
    assert tdq_rust_cli.try_run_rust_cli("state-get", ["phase"], repo_root=tmp_path) is None
    err_off = capsys.readouterr().err
    assert err_off == ""


@pytest.fixture(scope="session")
def compiled_rust_bin() -> Path | None:
    """Locate existing native `tdq-dispatch` binary or compile once when Cargo is available."""
    import tdq_rust_cli

    existing = tdq_rust_cli.resolve_rust_cli_binary(ROOT)
    if existing is not None and existing.is_file():
        return existing
    crate_dir = ROOT / "hooks" / "rust" / "tdq-dispatch"
    exe = "tdq-dispatch.exe" if sys.platform.startswith("win") else "tdq-dispatch"
    debug_bin = crate_dir / "target" / "debug" / exe
    if debug_bin.is_file():
        return debug_bin
    cargo = shutil.which("cargo")
    if cargo is None:
        return None
    manifest = crate_dir / "Cargo.toml"
    lock_flag = "--locked" if (crate_dir / "Cargo.lock").is_file() else "--offline"
    proc = subprocess.run(
        [cargo, "build", "--manifest-path", str(manifest), lock_flag],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"cargo build failed:\n{proc.stdout}\n{proc.stderr}"
    assert debug_bin.is_file(), f"missing compiled binary at {debug_bin}"
    return debug_bin


def _write_v6_state(project: Path, **overrides: object) -> Path:
    import tdq_state

    state = tdq_state.default_state()
    state.update(overrides)
    state_file = project / "docs" / "tdq" / "state.json"
    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state_file


def test_tdq_state_wires_read_only_and_never_intercepts_writes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import tdq_rust_cli
    import tdq_state

    _write_v6_state(tmp_path, active_request="2026-11-28-1257-demo", lane="full", phase="spec")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TDQ_PROJECT_DIR", str(tmp_path))

    calls: list[tuple[str, list[str]]] = []

    def fake_rust(subcmd: str, args: list[str], **_kwargs: object) -> tuple[int, str, str] | None:
        calls.append((subcmd, list(args)))
        if subcmd == "state-get":
            return (0, "spec\n", "")
        if subcmd == "state-next":
            return (0, "[TDQ:NEXT] 2026-11-28-1257-demo · lane full · phase spec · Project: demo\n", "")
        return None

    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", fake_rust)
    tdq_state.cli(["get", "phase"])
    assert capsys.readouterr().out.strip() == "spec"
    tdq_state.cli(["next", "--brief"])
    assert "[TDQ:NEXT] 2026-11-28-1257-demo" in capsys.readouterr().out
    assert [c[0] for c in calls] == ["state-get", "state-next"]

    # Fallback when Rust returns None (e.g. exit 20)
    calls.clear()
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda sub, args, **_kw: None)
    tdq_state.cli(["get", "phase"])
    assert capsys.readouterr().out.strip() == "spec"

    # Write commands forward via `state` in Rust-first v2.1+ and fall back cleanly when Rust returns None
    write_calls: list[str] = []
    monkeypatch.setattr(
        tdq_rust_cli,
        "try_run_rust_cli",
        lambda sub, _args, **_kw: write_calls.append(sub) or None,
    )
    tdq_state.cli(["set", "phase=analyze"])
    tdq_state.cli(["pause", "--loai", "dau-vao-user", "--ly-do", "waiting"])
    tdq_state.cli(["resume"])
    tdq_state.cli(["reset"])
    tdq_state.cli(["init", "2026-11-28-1400-fresh", "nhanh", "--bo-qua-lsp", "test"])
    assert write_calls == ["state", "state", "state", "state", "state"]
    final_st = json.loads((tmp_path / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))
    assert final_st["active_request"] == "2026-11-28-1400-fresh" and final_st["phase"] == "analyze"


def test_mcp_policy_wires_check_only_and_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """mcp_policy delegates to Rust `mcp` first and falls back cleanly to Python when None."""
    import mcp_policy
    import tdq_rust_cli

    monkeypatch.setenv("TDQ_USER_MCP_POLICY", str(tmp_path / "user-mcp-policy.json"))
    monkeypatch.setenv("TDQ_RUST_CLI", "0")
    assert mcp_policy.main(["check", "tdq-workflow-agy_lsp", "find_symbol", "--cwd", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "allow"

    routed: list[str] = []
    monkeypatch.delenv("TDQ_RUST_CLI", raising=False)
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda sub, *_a, **_kw: routed.append(sub) or None)
    assert mcp_policy.main(["approve", "srv", "tool_a", "--cwd", str(tmp_path), "--json"]) == 0
    assert mcp_policy.main(["reset", "--cwd", str(tmp_path), "--json"]) == 0
    assert routed == ["mcp", "mcp"]


def test_tdq_domains_wires_route_only_and_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import tdq_domains
    import tdq_rust_cli

    calls: list[tuple[str, list[str]]] = []

    def fake_rust(subcmd: str, args: list[str], **_kwargs: object) -> tuple[int, str, str] | None:
        calls.append((subcmd, list(args)))
        return (0, json.dumps({"domain_id": "code-build", "route_reason": "rust"}), "")

    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", fake_rust)
    assert tdq_domains.main(["route", "fix bug", "--cwd", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["route_reason"] == "rust"
    assert len(calls) == 1 and calls[0][0] == "domains-route"

    # Fallback on None
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda *_a, **_kw: None)
    assert tdq_domains.main(["route", "fix bug", "--cwd", str(tmp_path), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["domain_id"] == "code-build"

    # Non-route commands must NOT route to Rust
    non_route: list[str] = []
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda sub, *_a, **_kw: non_route.append(sub) or None)
    assert tdq_domains.main(["list", "--cwd", str(tmp_path)]) == 0
    assert tdq_domains.main(["validate", "--cwd", str(tmp_path)]) == 0
    assert non_route == []


def test_i18n_check_wires_main_and_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import i18n_check
    import tdq_rust_cli

    sample = tmp_path / "clean.py"
    sample.write_text("def ok():\n    return 1\n", encoding="utf-8")

    calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        tdq_rust_cli,
        "try_run_rust_cli",
        lambda sub, args, **_kw: calls.append((sub, list(args))) or (0, "0 Vietnamese line(s) in 1 file(s)\n", ""),
    )
    assert i18n_check.main([str(sample)]) == 0
    assert "0 Vietnamese line(s)" in capsys.readouterr().out
    assert calls == [("i18n-check", [str(sample)])]

    # Fallback on None
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda *_a, **_kw: None)
    assert i18n_check.main([str(sample)]) == 0
    assert "0 Vietnamese line(s) in 1 file(s)" in capsys.readouterr().out


def test_token_budget_wires_kiem_only_and_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import tdq_rust_cli
    import token_budget

    calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        tdq_rust_cli,
        "try_run_rust_cli",
        lambda sub, args, **_kw: calls.append((sub, list(args))) or (1, "err line\n", ""),
    )
    assert token_budget.main(["--kiem", "--goc", str(tmp_path)]) == 1
    assert "err line" in capsys.readouterr().out
    assert calls and calls[0][0] == "token-budget"

    # Fallback on None
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda *_a, **_kw: None)
    assert token_budget.main(["--kiem", "--goc", str(tmp_path)]) == 0


def test_tdq_ccr_wires_cli_and_buffers_stdin_on_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import tdq_ccr
    import tdq_rust_cli

    store_dir = tmp_path / "ccr_store"
    payload = b"hello buffered stdin payload"

    seen_stdin: list[str | None] = []

    def fake_delegate(_sub: str, _args: list[str], stdin_text: str | None = None, **_kw: object) -> None:
        seen_stdin.append(stdin_text)

    class _FakeStdin:
        def __init__(self, raw: bytes) -> None:
            self.buffer = io.BytesIO(raw)

    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", fake_delegate)
    monkeypatch.setattr(sys, "stdin", _FakeStdin(payload))

    rc = tdq_ccr.main(["--store-dir", str(store_dir), "ingest", "-"])
    assert rc == 0
    assert seen_stdin == [payload.decode("utf-8")]
    meta = json.loads(capsys.readouterr().out)
    assert tdq_ccr.retrieve_record(meta["id"], store_dir=store_dir) == payload


def test_archify_artifacts_wires_source_fingerprint_and_fallbacks(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import archify_artifacts
    import tdq_rust_cli

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET=1\n", encoding="utf-8")

    # Fast path filters exclusions even if stub returns extra keys
    monkeypatch.setattr(
        tdq_rust_cli,
        "try_run_rust_cli",
        lambda sub, _args, **_kw: (
            0,
            json.dumps({"src/a.py": "abc123", ".env.local": "leak"}),
            "",
        )
        if sub == "archify-hash"
        else None,
    )
    fp = archify_artifacts.source_fingerprint(tmp_path)
    assert fp == {"src/a.py": "abc123"}

    # Fallback cleanly to Python walk when None
    monkeypatch.setattr(tdq_rust_cli, "try_run_rust_cli", lambda *_a, **_kw: None)
    fp_py = archify_artifacts.source_fingerprint(tmp_path)
    assert list(fp_py.keys()) == ["src/a.py"] and len(fp_py["src/a.py"]) == 64


def _run_script(
    script_name: str,
    args: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdin_bytes: bytes | None = None,
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / script_name), *args],
        cwd=str(cwd),
        env=env,
        input=stdin_bytes,
        capture_output=True,
        check=False,
    )


def test_real_rust_binary_symmetry_across_all_seven_scripts(
    tmp_path: Path,
    compiled_rust_bin: Path | None,
) -> None:
    if compiled_rust_bin is None:
        pytest.skip("cargo not available in environment")

    import archify_artifacts
    import tdq_rust_cli

    base_env = {**os.environ, "TDQ_LOG": "0"}
    base_env.pop("TDQ_HOOK_ENGINE", None)
    env_rust = {**base_env, "TDQ_RUST_CLI": "1", "TDQ_RUST_BIN": str(compiled_rust_bin)}
    env_py = {**base_env, "TDQ_RUST_CLI": "0"}

    # 1. tdq_state.py: get + next --brief + write command untouched
    proj = tmp_path / "p1"
    _write_v6_state(proj, active_request="2026-11-28-1257-sym", lane="full", phase="spec")
    env_p1_r = {**env_rust, "TDQ_PROJECT_DIR": str(proj)}
    env_p1_p = {**env_py, "TDQ_PROJECT_DIR": str(proj)}
    r_get = _run_script("tdq_state.py", ["get", "phase"], cwd=proj, env=env_p1_r)
    p_get = _run_script("tdq_state.py", ["get", "phase"], cwd=proj, env=env_p1_p)
    assert r_get.returncode == p_get.returncode == 0
    assert r_get.stdout == p_get.stdout == b"spec\r\n" if sys.platform.startswith("win") else r_get.stdout == p_get.stdout
    assert r_get.stdout.decode().strip() == p_get.stdout.decode().strip() == "spec"

    r_next = _run_script("tdq_state.py", ["next", "--brief"], cwd=proj, env=env_p1_r)
    p_next = _run_script("tdq_state.py", ["next", "--brief"], cwd=proj, env=env_p1_p)
    assert r_next.returncode == p_next.returncode == 0
    assert r_next.stdout.decode("utf-8").split("Project:")[0] == p_next.stdout.decode("utf-8").split("Project:")[0]

    r_set = _run_script("tdq_state.py", ["set", "phase=analyze"], cwd=proj, env=env_p1_r)
    assert r_set.returncode == 0
    assert json.loads((proj / "docs" / "tdq" / "state.json").read_text(encoding="utf-8"))["phase"] == "analyze"

    # 2. mcp_policy.py: v2 user-trust policy allow & guided write check
    for cli_args in (
        ["check", "tdq-workflow-agy_lsp", "find_symbol", "--cwd", str(proj), "--json"],
        ["check", "custom_srv", "write_item", "--cwd", str(proj), "--json"],
    ):
        r_mcp = _run_script("mcp_policy.py", cli_args, cwd=proj, env=env_rust)
        p_mcp = _run_script("mcp_policy.py", cli_args, cwd=proj, env=env_py)
        assert r_mcp.returncode == p_mcp.returncode
        rj, pj = json.loads(r_mcp.stdout), json.loads(p_mcp.stdout)
        assert (rj["decision"], rj["tier"], rj["sha256"]) == (pj["decision"], pj["tier"], pj["sha256"])
    logged_mcp = _run_script(
        "mcp_policy.py",
        ["check", "tdq-workflow-agy_lsp", "find_symbol", "--cwd", str(proj)],
        cwd=proj,
        env={**env_rust, "TDQ_LOG": "1"},
    )
    assert b"mcp-policy:" in logged_mcp.stderr or b"mcp_policy:" in logged_mcp.stderr

    # 3. tdq_domains.py: ASCII route + non-ASCII Vietnamese delegation parity
    for prompt in ("fix react component bug", "s\u1eeda l\u1ed7i react component"):
        r_dom = _run_script("tdq_domains.py", ["route", prompt, "--cwd", str(proj), "--json"], cwd=proj, env=env_rust)
        p_dom = _run_script("tdq_domains.py", ["route", prompt, "--cwd", str(proj), "--json"], cwd=proj, env=env_py)
        assert r_dom.returncode == p_dom.returncode == 0
        assert json.loads(r_dom.stdout)["domain_id"] == json.loads(p_dom.stdout)["domain_id"]

    # 4. i18n_check.py: md violation + --kind delegation parity
    md_bad = proj / "note.md"
    md_bad.write_text("Ti\u1ebfng Vi\u1ec7t c\u1ea7n ki\u1ec3m tra\n", encoding="utf-8")
    py_bad = proj / "mod.py"
    py_bad.write_text("# ghi ch\u00fa ti\u1ebfng Vi\u1ec7t\nx = 1\n", encoding="utf-8")
    r_i18n = _run_script("i18n_check.py", ["--json", str(md_bad)], cwd=proj, env=env_rust)
    p_i18n = _run_script("i18n_check.py", ["--json", str(md_bad)], cwd=proj, env=env_py)
    assert r_i18n.returncode == p_i18n.returncode == 1
    assert len(json.loads(r_i18n.stdout)["findings"]) == len(json.loads(p_i18n.stdout)["findings"]) == 1
    r_kind = _run_script("i18n_check.py", ["--kind", "comment", "--json", str(py_bad)], cwd=proj, env=env_rust)
    p_kind = _run_script("i18n_check.py", ["--kind", "comment", "--json", str(py_bad)], cwd=proj, env=env_py)
    assert r_kind.returncode == p_kind.returncode == 1
    assert json.loads(r_kind.stdout)["findings"] == json.loads(p_kind.stdout)["findings"]

    # 5. token_budget.py: --kiem parity
    ref = proj / "skills" / "tdq-demo" / "references" / "rule.md"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text("# Rule\nBody\n", encoding="utf-8")
    (proj / "docs" / "tdq" / "token-budget.json").write_text("{}", encoding="utf-8")
    r_tb = _run_script("token_budget.py", ["--kiem", "--goc", str(proj)], cwd=proj, env=env_rust)
    p_tb = _run_script("token_budget.py", ["--kiem", "--goc", str(proj)], cwd=proj, env=env_py)
    assert r_tb.returncode == p_tb.returncode == 1
    assert r_tb.stdout == p_tb.stdout

    # 6. tdq_ccr.py: ingest file + ingest stdin + summarize + retrieve -o + gc
    ccr_r = proj / "ccr_r"
    ccr_p = proj / "ccr_p"
    sample_bytes = b"alpha\nbeta\ngamma\n"
    sample_file = proj / "sample_ccr.txt"
    sample_file.write_bytes(sample_bytes)
    r_ing_f = _run_script("tdq_ccr.py", ["--store-dir", str(ccr_r), "ingest", str(sample_file)], cwd=proj, env=env_rust)
    p_ing_f = _run_script("tdq_ccr.py", ["--store-dir", str(ccr_p), "ingest", str(sample_file)], cwd=proj, env=env_py)
    assert r_ing_f.returncode == p_ing_f.returncode == 0
    rf_meta, pf_meta = json.loads(r_ing_f.stdout), json.loads(p_ing_f.stdout)
    assert (rf_meta["id"], rf_meta["sha256"], rf_meta["bytes"]) == (pf_meta["id"], pf_meta["sha256"], pf_meta["bytes"])

    r_ing = _run_script("tdq_ccr.py", ["--store-dir", str(ccr_r), "ingest", "-"], cwd=proj, env=env_rust, stdin_bytes=sample_bytes)
    p_ing = _run_script("tdq_ccr.py", ["--store-dir", str(ccr_p), "ingest", "-"], cwd=proj, env=env_py, stdin_bytes=sample_bytes)
    assert r_ing.returncode == p_ing.returncode == 0
    rmeta, pmeta = json.loads(r_ing.stdout), json.loads(p_ing.stdout)
    assert (rmeta["id"], rmeta["sha256"], rmeta["bytes"]) == (pmeta["id"], pmeta["sha256"], pmeta["bytes"])

    out_r, out_p = proj / "out_r.txt", proj / "out_p.txt"
    assert _run_script("tdq_ccr.py", ["--store-dir", str(ccr_r), "retrieve", rmeta["id"], "-o", str(out_r)], cwd=proj, env=env_rust).returncode == 0
    assert _run_script("tdq_ccr.py", ["--store-dir", str(ccr_p), "retrieve", pmeta["id"], "-o", str(out_p)], cwd=proj, env=env_py).returncode == 0
    assert out_r.read_bytes() == out_p.read_bytes() == sample_bytes

    txt_f = proj / "note.txt"
    txt_f.write_text("line1\nline2\n", encoding="utf-8")
    r_sum = _run_script("tdq_ccr.py", ["--store-dir", str(ccr_r), "summarize", str(txt_f)], cwd=proj, env=env_rust)
    assert r_sum.returncode == 0 and b"CCR_ID=" in r_sum.stdout

    # 7. archify_artifacts.py: source_fingerprint parity with real binary
    (proj / ".env.local").write_text("X=1\n", encoding="utf-8")
    (proj / "credentials.json").write_text("{}\n", encoding="utf-8")
    (proj / ".git").mkdir(exist_ok=True)
    (proj / ".git" / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    tdq_rust_cli._VERSION_CACHE.clear()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("TDQ_RUST_BIN", str(compiled_rust_bin))
        mp.setenv("TDQ_RUST_CLI", "1")
        mp.setenv("TDQ_LOG", "0")
        fp_rust = archify_artifacts.source_fingerprint(proj)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("TDQ_RUST_CLI", "0")
        fp_py = archify_artifacts.source_fingerprint(proj)
    assert fp_rust == fp_py


def test_read_expected_version_installed_plugin_root_and_forwarding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Installed plugin `<PLUGIN_ROOT>/plugin.json` is read directly without false rc=20."""
    import importlib.util

    inst = tmp_path / "installed" / "plugins" / "tdq-workflow-agy"
    (inst / "scripts").mkdir(parents=True)
    (inst / "bin").mkdir(parents=True)
    (inst / ".claude-plugin").mkdir(parents=True)
    shutil.copy2(SCRIPTS_DIR / "tdq_rust_cli.py", inst / "scripts" / "tdq_rust_cli.py")
    shutil.copy2(SCRIPTS_DIR / "utf8_io.py", inst / "scripts" / "utf8_io.py")
    (inst / "plugin.json").write_text(json.dumps({"version": "2.8.0"}), encoding="utf-8")
    (inst / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "2.7.0"}), encoding="utf-8")

    spec = importlib.util.spec_from_file_location("_inst_tdq_rust_cli", inst / "scripts" / "tdq_rust_cli.py")
    assert spec is not None and spec.loader is not None
    inst_mod = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(inst_mod)

    assert inst_mod._read_expected_version(None) == "2.8.0"

    # Also verify repo layout & .claude-plugin fallback
    repo_root = tmp_path / "repo"
    (repo_root / "plugins" / "tdq-workflow-agy").mkdir(parents=True)
    (repo_root / ".claude-plugin").mkdir(parents=True)
    (repo_root / "plugins" / "tdq-workflow-agy" / "plugin.json").write_text(json.dumps({"version": "2.9.0"}), encoding="utf-8")
    (repo_root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"version": "2.7.0"}), encoding="utf-8")
    assert inst_mod._read_expected_version(repo_root) == "2.9.0"

    # Single-spawn forwarding succeeds with installed version when binary matches 2.8.0
    log_file = tmp_path / "inst_calls.jsonl"
    fake_bin = _write_fake_binary(
        inst / "bin",
        version_out="tdq-dispatch 2.8.0 (inst)\n",
        cli_rc=0,
        cli_stdout="spec\n",
        record_log=log_file,
    )
    monkeypatch.setenv("TDQ_RUST_BIN", str(fake_bin))
    monkeypatch.setenv("TDQ_LOG", "0")
    rc = inst_mod.try_forward_to_rust_cli("state-get", ["phase"], single_spawn=True)
    assert rc == 0
    assert capsys.readouterr().out == "spec\n"
    assert json.loads(log_file.read_text(encoding="utf-8").splitlines()[0]) == [
        "cli", "--expect-version", "2.8.0", "state-get", "phase"
    ]

    # TDQ_RUST_CLI=0 keeps Python fallback intact
    monkeypatch.setenv("TDQ_RUST_CLI", "0")
    assert inst_mod.try_forward_to_rust_cli("state-get", ["phase"], single_spawn=True) is None


def test_try_forward_to_rust_cli_fast_path_latency(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    compiled_rust_bin: Path | None,
) -> None:
    """Warm single_spawn Rust CLI forwarding completes cleanly without rc=20."""
    if compiled_rust_bin is None:
        pytest.skip("cargo not available")
    import time
    import tdq_rust_cli

    proj = tmp_path / "fast_proj"
    _write_v6_state(proj, active_request="2026-12-15-0100-fast", lane="full", phase="implement")
    monkeypatch.setenv("TDQ_RUST_BIN", str(compiled_rust_bin))
    monkeypatch.setenv("TDQ_PROJECT_DIR", str(proj))
    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.chdir(proj)

    # Warm once for OS page cache, then measure
    assert tdq_rust_cli.try_forward_to_rust_cli("state-get", ["phase"], single_spawn=True) == 0
    capsys.readouterr()

    t0 = time.perf_counter()
    rc = tdq_rust_cli.try_forward_to_rust_cli("state-get", ["phase"], single_spawn=True)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert rc == 0
    assert capsys.readouterr().out.strip() == "implement"
    assert elapsed_ms <= 25.0, f"expected fast Rust spawn, got {elapsed_ms:.2f}ms"
