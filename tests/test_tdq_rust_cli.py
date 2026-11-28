"""Tests for scripts/tdq_rust_cli.py — shared Rust CLI shim and binary resolver."""

from __future__ import annotations

import json
import os
import platform
import re
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _write_fake_binary(
    tmp_path: Path,
    *,
    version_out: str = "tdq-dispatch 0.108.0 (abc1234)",
    version_rc: int = 0,
    cli_rc: int = 0,
    cli_stdout: str = "",
    cli_stderr: str = "",
    sleep_sec: float = 0.0,
    record_log: Path | None = None,
) -> Path:
    """Create a real executable wrapper in tmp_path backed by Python."""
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
    for key in ("TDQ_RUST_CLI", "TDQ_HOOK_ENGINE", "TDQ_RUST_BIN", "TDQ_LOG"):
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

    plugin_bin = tmp_path / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch.exe"
    plugin_bin.parent.mkdir(parents=True)
    plugin_bin.write_bytes(b"plugin")
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == plugin_bin

    root_bin = tmp_path / "bin" / "tdq-dispatch.exe"
    root_bin.parent.mkdir(parents=True)
    root_bin.write_bytes(b"root")
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == root_bin

    env_bin = tmp_path / "custom" / "override.exe"
    env_bin.parent.mkdir(parents=True)
    env_bin.write_bytes(b"env")
    monkeypatch.setenv("TDQ_RUST_BIN", str(env_bin))
    assert tdq_rust_cli.resolve_rust_cli_binary(tmp_path) == env_bin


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

    record_log = tmp_path / "calls.jsonl"
    bin_path = _write_fake_binary(
        tmp_path,
        version_out="tdq-dispatch 0.108.0 (abc1234)\n",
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
        "state-get", ["phase"], expected_version="0.108", repo_root=tmp_path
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
