"""Unit and contract tests for TDQ team configuration, validation, and env overrides."""

from __future__ import annotations

import importlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
ROOT_CFG_PATH = ROOT / "tdq-config.json"
PLUGIN_CFG_PATH = PLUGIN_ROOT / "tdq-config.json"
CLI_SCRIPT = SCRIPTS_DIR / "tdq_config.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

tdq_config = importlib.import_module("tdq_config")

ISO_LOG_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[^\]]*\]\s+tdq_config:\s+")

EXPECTED_TEAM_CONFIG: dict[str, Any] = {
    "max_parallel_branches": 6,
    "allow_doc_only_file_luat": True,
    "tcas_mode": "symbol",
    "reuse_check_cache": True,
    "worktree_pool_default": False,
}

ENV_SCRUB_KEYS = (
    "TDQ_MAX_PARALLEL_BRANCHES",
    "TDQ_ALLOW_DOC_ONLY_FILE_LUAT",
    "TDQ_REUSE_CHECK_CACHE",
    "TDQ_TCAS_MODE",
    "TDQ_SWARM_ASK_ON_OPEN",
    "TDQ_MAX_QC_SUBAGENTS",
    "TDQ_DOMAIN_ROUTER_ENABLED",
    "TDQ_ZERO_DOWNGRADE_ENABLED",
    "TDQ_ENFORCEMENT_PROFILE",
    "TDQ_MCP_QUARANTINE_ENABLED",
    "PAPERCLIP_BRIDGE_ENABLED",
    "TDQ_PAPERCLIP_BRIDGE_ENABLED",
    "TDQ_PROJECT_DIR",
)


def _scrub_tdq_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove TDQ config env overrides so tests see clean default/project precedence."""
    for key in ENV_SCRUB_KEYS:
        monkeypatch.delenv(key, raising=False)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write UTF-8 JSON content to `path`, creating parent directories."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _write_project_config(project_dir: Path, payload: dict[str, Any]) -> None:
    """Write `<project_dir>/docs/tdq/config.json` with UTF-8 JSON content."""
    _write_json(project_dir / "docs" / "tdq" / "config.json", payload)


def _run_config_cli(
    args: list[str],
    *,
    cwd: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run `scripts/tdq_config.py` in pure-Python mode (`TDQ_RUST_CLI=0`)."""
    env = dict(os.environ)
    for key in ENV_SCRUB_KEYS:
        env.pop(key, None)
    env["TDQ_RUST_CLI"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if extra_env:
        env.update(extra_env)
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "env": env,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "timeout": 15,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run([sys.executable, "-B", "-X", "utf8", str(CLI_SCRIPT), *args], **kwargs)


def test_tdq_config_json_files_have_identical_team_defaults() -> None:
    """Root and plugin `tdq-config.json` match with LF normalization and define exact `team` defaults."""
    root_bytes = ROOT_CFG_PATH.read_bytes().replace(b"\r\n", b"\n")
    plugin_bytes = PLUGIN_CFG_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert root_bytes == plugin_bytes, "Root and plugin tdq-config.json must match (LF-normalized)"

    parsed = json.loads(plugin_bytes.decode("utf-8"))
    assert "paperclip_bridge" not in parsed
    assert parsed.get("team") == EXPECTED_TEAM_CONFIG
    for section in ("version", "qc", "agents", "p0", "p1", "swarm"):
        assert section in parsed


def test_default_config_and_resolve_team_config_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`DEFAULT_CONFIG`, `load_config()`, and `resolve_team_config()` expose exact `team` defaults."""
    _scrub_tdq_env(monkeypatch)
    assert tdq_config.DEFAULT_CONFIG.get("team") == EXPECTED_TEAM_CONFIG

    loaded = tdq_config.load_config(cwd=tmp_path)
    assert loaded.get("team") == EXPECTED_TEAM_CONFIG

    resolved_path = tdq_config.resolve_team_config(cwd=tmp_path)
    resolved_str = tdq_config.resolve_team_config(cwd=str(tmp_path))
    assert resolved_path == EXPECTED_TEAM_CONFIG
    assert resolved_str == EXPECTED_TEAM_CONFIG
    assert type(resolved_path["max_parallel_branches"]) is int

    monkeypatch.setenv("TDQ_PROJECT_DIR", str(tmp_path))
    assert tdq_config.resolve_team_config() == EXPECTED_TEAM_CONFIG


def test_merge_precedence_env_over_project_over_plugin_over_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Merge order enforces `env > project > plugin > defaults` for all `team` fields."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")
    plugin_dir, project_dir = tmp_path / "plugin", tmp_path / "project"
    project_dir.mkdir()
    monkeypatch.setattr(tdq_config, "PLUGIN_ROOT", plugin_dir)

    plugin_team = {
        "max_parallel_branches": 10,
        "allow_doc_only_file_luat": False,
        "tcas_mode": "import",
        "reuse_check_cache": False,
        "worktree_pool_default": True,
    }
    _write_json(plugin_dir / "tdq-config.json", {"team": plugin_team})
    assert tdq_config.resolve_team_config(cwd=project_dir) == plugin_team

    _write_project_config(
        project_dir,
        {"team": {"max_parallel_branches": 4, "tcas_mode": "  SYMBOL  ", "reuse_check_cache": "yes", "worktree_pool_default": 0}},
    )
    assert tdq_config.resolve_team_config(cwd=project_dir) == {
        "max_parallel_branches": 4,
        "allow_doc_only_file_luat": False,
        "tcas_mode": "symbol",
        "reuse_check_cache": True,
        "worktree_pool_default": False,
    }

    monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", "12")
    monkeypatch.setenv("TDQ_TCAS_MODE", "IMPORT")
    env_cfg = tdq_config.resolve_team_config(cwd=project_dir)
    assert env_cfg["max_parallel_branches"] == 12
    assert env_cfg["tcas_mode"] == "import"
    assert capsys.readouterr().err == ""


def test_invalid_project_overrides_warn_and_fallback_to_previous(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Invalid project `team` values emit ISO-8601 stderr WARN and preserve plugin/default values."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")
    plugin_dir, project_dir = tmp_path / "plugin", tmp_path / "project"
    monkeypatch.setattr(tdq_config, "PLUGIN_ROOT", plugin_dir)
    plugin_team = {
        "max_parallel_branches": 9,
        "allow_doc_only_file_luat": False,
        "tcas_mode": "import",
        "reuse_check_cache": False,
        "worktree_pool_default": True,
    }
    _write_json(plugin_dir / "tdq-config.json", {"team": plugin_team})
    _write_project_config(
        project_dir,
        {"team": {"max_parallel_branches": True, "allow_doc_only_file_luat": "maybe", "tcas_mode": "ast", "reuse_check_cache": 42, "worktree_pool_default": "invalid"}},
    )
    assert tdq_config.resolve_team_config(cwd=project_dir) == plugin_team
    err = capsys.readouterr().err
    assert ISO_LOG_RE.search(err) and "WARN" in err

    _write_project_config(project_dir, {"team": "not-an-object"})
    assert tdq_config.resolve_team_config(cwd=project_dir)["max_parallel_branches"] == 9
    assert "WARN" in capsys.readouterr().err


def test_max_parallel_branches_clamping_and_strict_int_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`max_parallel_branches` clamps valid ints to `[1, 16]` with WARN and rejects bools/empty/non-ints."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")
    _write_project_config(tmp_path, {"team": {"max_parallel_branches": 8}})

    for valid_val, expected in (("1", 1), ("16", 16), (" 7 ", 7)):
        monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", valid_val)
        assert tdq_config.resolve_team_config(cwd=tmp_path)["max_parallel_branches"] == expected
        assert capsys.readouterr().err == ""

    for raw_clamp, clamped in (("0", 1), ("-5", 1), ("17", 16), ("64", 16)):
        monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", raw_clamp)
        cfg = tdq_config.load_config(cwd=tmp_path)
        assert cfg["team"]["max_parallel_branches"] == clamped
        assert tdq_config.resolve_team_config(cwd=tmp_path)["max_parallel_branches"] == clamped
        err = capsys.readouterr().err
        assert ISO_LOG_RE.search(err) and "WARN" in err

    for bad_env in ("true", "false", "True", "FALSE", "", "   ", "3.5", "abc", "1_0"):
        monkeypatch.setenv("TDQ_MAX_PARALLEL_BRANCHES", bad_env)
        cfg = tdq_config.load_config(cwd=tmp_path)
        assert cfg["team"]["max_parallel_branches"] == 8
        err = capsys.readouterr().err
        assert ISO_LOG_RE.search(err)
        assert "WARN" in err
        assert "TDQ_MAX_PARALLEL_BRANCHES" in err

    monkeypatch.delenv("TDQ_MAX_PARALLEL_BRANCHES", raising=False)
    for raw_json, clamped_json in ((0, 1), (-2, 1), (17, 16), (32, 16)):
        _write_project_config(tmp_path, {"team": {"max_parallel_branches": raw_json}})
        assert tdq_config.resolve_team_config(cwd=tmp_path)["max_parallel_branches"] == clamped_json
        assert "WARN" in capsys.readouterr().err

    for bad_json in (True, False, "true", "false", "", "abc", 4.5, None):
        _write_project_config(tmp_path, {"team": {"max_parallel_branches": bad_json}})
        assert tdq_config.resolve_team_config(cwd=tmp_path)["max_parallel_branches"] == 6
        assert "WARN" in capsys.readouterr().err


def test_team_bool_and_tcas_mode_env_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`TDQ_ALLOW_DOC_ONLY_FILE_LUAT`, `TDQ_REUSE_CHECK_CACHE`, and `TDQ_TCAS_MODE` override or warn/fallback."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")
    _write_project_config(
        tmp_path,
        {
            "team": {
                "allow_doc_only_file_luat": True,
                "reuse_check_cache": True,
                "tcas_mode": "import",
            }
        },
    )

    for raw_false in ("0", "false", "no", "off"):
        monkeypatch.setenv("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", raw_false)
        monkeypatch.setenv("TDQ_REUSE_CHECK_CACHE", raw_false)
        cfg = tdq_config.resolve_team_config(cwd=tmp_path)
        assert cfg["allow_doc_only_file_luat"] is False
        assert cfg["reuse_check_cache"] is False

    for raw_true in ("1", "TRUE", "yes", "on"):
        monkeypatch.setenv("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", raw_true)
        monkeypatch.setenv("TDQ_REUSE_CHECK_CACHE", raw_true)
        cfg = tdq_config.resolve_team_config(cwd=tmp_path)
        assert cfg["allow_doc_only_file_luat"] is True
        assert cfg["reuse_check_cache"] is True

    monkeypatch.setenv("TDQ_TCAS_MODE", "  SyMbOl ")
    assert tdq_config.resolve_team_config(cwd=tmp_path)["tcas_mode"] == "symbol"
    assert capsys.readouterr().err == ""

    monkeypatch.setenv("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "maybe")
    monkeypatch.setenv("TDQ_REUSE_CHECK_CACHE", "nope")
    monkeypatch.setenv("TDQ_TCAS_MODE", "regex")
    preserved = tdq_config.load_config(cwd=tmp_path)["team"]
    err = capsys.readouterr().err
    assert preserved["allow_doc_only_file_luat"] is True
    assert preserved["reuse_check_cache"] is True
    assert preserved["tcas_mode"] == "import"
    for var_name in ("TDQ_ALLOW_DOC_ONLY_FILE_LUAT", "TDQ_REUSE_CHECK_CACHE", "TDQ_TCAS_MODE"):
        assert var_name in err
    assert ISO_LOG_RE.search(err) and "WARN" in err


def test_resolve_team_config_validates_partial_and_malformed_loaded_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`resolve_team_config()` sanitizes partial or malformed `load_config()` payloads safely."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")

    monkeypatch.setattr(tdq_config, "load_config", lambda cwd=None: {"team": "bad"})
    assert tdq_config.resolve_team_config(cwd=tmp_path) == EXPECTED_TEAM_CONFIG
    assert "WARN" in capsys.readouterr().err

    monkeypatch.setattr(
        tdq_config,
        "load_config",
        lambda cwd=None: {
            "team": {
                "max_parallel_branches": 99,
                "tcas_mode": "IMPORT",
                "allow_doc_only_file_luat": "bad",
                "extra_unknown": "ignored",
            }
        },
    )
    sanitized = tdq_config.resolve_team_config(cwd=tmp_path)
    assert "WARN" in capsys.readouterr().err
    assert sanitized == {
        "max_parallel_branches": 16,
        "allow_doc_only_file_luat": True,
        "tcas_mode": "import",
        "reuse_check_cache": True,
        "worktree_pool_default": False,
    }


def test_cli_tdq_log_silence_and_warn_contract_for_team_env(tmp_path: Path) -> None:
    """`TDQ_LOG=1` logs ISO-8601 WARN on invalid/clamped team env while `TDQ_LOG=0` silences stderr."""
    invalid_env = {
        "TDQ_MAX_PARALLEL_BRANCHES": "true",
        "TDQ_ALLOW_DOC_ONLY_FILE_LUAT": "maybe",
        "TDQ_REUSE_CHECK_CACHE": "nope",
        "TDQ_TCAS_MODE": "bogus",
    }
    loud = _run_config_cli(
        ["show", "--json", "--cwd", str(tmp_path)],
        cwd=tmp_path,
        extra_env={**invalid_env, "TDQ_LOG": "1"},
    )
    assert loud.returncode == 0, loud.stderr
    assert not ISO_LOG_RE.search(loud.stdout)
    assert json.loads(loud.stdout)["team"] == EXPECTED_TEAM_CONFIG
    assert ISO_LOG_RE.search(loud.stderr)
    assert "WARN" in loud.stderr
    for var_name in invalid_env:
        assert var_name in loud.stderr

    silent = _run_config_cli(
        ["show", "--json", "--cwd", str(tmp_path)],
        cwd=tmp_path,
        extra_env={**invalid_env, "TDQ_LOG": "0"},
    )
    assert silent.returncode == 0, silent.stderr
    assert json.loads(silent.stdout)["team"] == EXPECTED_TEAM_CONFIG
    assert silent.stderr == ""

    clamped_silent = _run_config_cli(
        ["show", "--json", "--cwd", str(tmp_path)],
        cwd=tmp_path,
        extra_env={"TDQ_MAX_PARALLEL_BRANCHES": "25", "TDQ_TCAS_MODE": "IMPORT", "TDQ_LOG": "0"},
    )
    assert clamped_silent.returncode == 0, clamped_silent.stderr
    team_json = json.loads(clamped_silent.stdout)["team"]
    assert team_json["max_parallel_branches"] == 16
    assert team_json["tcas_mode"] == "import"
    assert clamped_silent.stderr == ""
