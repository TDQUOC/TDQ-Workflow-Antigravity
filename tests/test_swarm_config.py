"""Unit and contract tests for TDQ swarm configuration, role model resolution, and logging."""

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

EXPECTED_SWARM_CONFIG: dict[str, Any] = {
    "ask_on_open": True,
    "ask_lanes": ["full", "quick"],
    "strict_opt_in": True,
    "role_models": {
        "worker": "gemini-4-hydrogen-high",
        "worker_complex": "gemini-4-hydrogen-xhigh",
        "explorer": "gemini-4-hydrogen-high",
        "integrator": "gemini-4-hydrogen-xhigh",
        "monitor": "gemini-4-hydrogen-high",
        "planner": "inherit",
        "plan_verifier": "inherit",
        "qc_tester": "inherit",
        "redteam_reviewer": "inherit",
    },
    "workspace_policy": {
        "concurrent_writers": "branch",
        "readers_verifiers_integrator": "inherit",
    },
}

ENV_SCRUB_KEYS = (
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


def _write_project_config(project_dir: Path, payload: dict[str, Any]) -> None:
    """Write `<project_dir>/docs/tdq/config.json` with UTF-8 JSON content."""
    cfg_path = project_dir / "docs" / "tdq" / "config.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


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


def test_tdq_config_json_files_have_identical_swarm_defaults() -> None:
    """Root and plugin `tdq-config.json` match with LF normalization and define exact `swarm` defaults."""
    root_bytes = ROOT_CFG_PATH.read_bytes().replace(b"\r\n", b"\n")
    plugin_bytes = PLUGIN_CFG_PATH.read_bytes().replace(b"\r\n", b"\n")
    assert root_bytes == plugin_bytes, "Root and plugin tdq-config.json must match (LF-normalized)"

    parsed = json.loads(plugin_bytes.decode("utf-8"))
    assert "paperclip_bridge" not in parsed
    assert parsed.get("swarm") == EXPECTED_SWARM_CONFIG


def test_default_config_load_config_and_legacy_role_tiers_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`DEFAULT_CONFIG` and `load_config()` expose `swarm` defaults without altering legacy tiers."""
    _scrub_tdq_env(monkeypatch)
    assert tdq_config.DEFAULT_CONFIG.get("swarm") == EXPECTED_SWARM_CONFIG

    loaded = tdq_config.load_config(cwd=tmp_path)
    assert loaded.get("swarm") == EXPECTED_SWARM_CONFIG
    assert tdq_config.ROLE_DEFAULT_TIERS == {
        "tdq-explorer": 1,
        "explorer": 1,
        "tdq-implementer": 2,
        "implementer": 2,
        "tdq-qc-tester": 3,
        "qc-tester": 3,
        "tdq-reviewer": 3,
        "reviewer": 3,
    }
    legacy = tdq_config.resolve_model_for_role("tdq-implementer", cwd=tmp_path)
    assert legacy["base_tier"] == 2
    assert legacy["recommended_swarm_model"] == "gemini-4-hydrogen-high"


def test_resolve_swarm_config_and_role_model_defaults_and_aliases(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`resolve_swarm_config` and `resolve_swarm_role_model` normalize all role aliases and complex flag."""
    _scrub_tdq_env(monkeypatch)
    swarm_cfg = tdq_config.resolve_swarm_config(cwd=tmp_path)
    assert swarm_cfg == EXPECTED_SWARM_CONFIG

    expected_aliases = {
        "w": "gemini-4-hydrogen-high",
        "worker": "gemini-4-hydrogen-high",
        "implementer": "gemini-4-hydrogen-high",
        "tdq-implementer": "gemini-4-hydrogen-high",
        "worker-complex": "gemini-4-hydrogen-xhigh",
        "worker_complex": "gemini-4-hydrogen-xhigh",
        "tdq-explorer": "gemini-4-hydrogen-high",
        "explorer": "gemini-4-hydrogen-high",
        "integrator": "gemini-4-hydrogen-xhigh",
        "monitor": "gemini-4-hydrogen-high",
        "planner": "inherit",
        "plan-verifier": "inherit",
        "plan_verifier": "inherit",
        "tdq-qc-tester": "inherit",
        "qc-tester": "inherit",
        "qc_tester": "inherit",
        "tdq-reviewer": "inherit",
        "redteam-reviewer": "inherit",
        "redteam_reviewer": "inherit",
        "reviewer": "inherit",
        "unknown-role": "gemini-4-hydrogen-high",
        "": "gemini-4-hydrogen-high",
    }
    for alias, expected_model in expected_aliases.items():
        assert tdq_config.resolve_swarm_role_model(alias, cwd=tmp_path) == expected_model
        assert (
            tdq_config.resolve_swarm_role_model(f"  {alias.upper()}  ", cwd=tmp_path)
            == expected_model
        )

    assert (
        tdq_config.resolve_swarm_role_model("worker", complex_task=True, cwd=tmp_path)
        == "gemini-4-hydrogen-xhigh"
    )
    assert (
        tdq_config.resolve_swarm_role_model("w", complex_task=True, cwd=tmp_path)
        == "gemini-4-hydrogen-xhigh"
    )
    assert (
        tdq_config.resolve_swarm_role_model("tdq-implementer", complex_task=True, cwd=tmp_path)
        == "gemini-4-hydrogen-xhigh"
    )
    assert (
        tdq_config.resolve_swarm_role_model("unknown-role", complex_task=True, cwd=tmp_path)
        == "gemini-4-hydrogen-xhigh"
    )
    assert (
        tdq_config.resolve_swarm_role_model("explorer", complex_task=True, cwd=tmp_path)
        == "gemini-4-hydrogen-high"
    )
    assert (
        tdq_config.resolve_swarm_role_model("qc-tester", complex_task=True, cwd=tmp_path)
        == "inherit"
    )


def test_project_override_and_invalid_fallbacks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Project `docs/tdq/config.json` overrides valid fields and falls back with WARN on invalid fields."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")

    _write_project_config(
        tmp_path,
        {
            "swarm": {
                "ask_on_open": False,
                "ask_lanes": ["full"],
                "strict_opt_in": False,
                "role_models": {
                    "worker": "  gemini-4-neon-high  ",
                    "planner": "gemini-4-carbon-high",
                    "explorer": "inherit",
                },
                "workspace_policy": {
                    "concurrent_writers": "share",
                },
            }
        },
    )
    cfg = tdq_config.resolve_swarm_config(cwd=tmp_path)
    assert cfg["ask_on_open"] is False
    assert cfg["ask_lanes"] == ["full"]
    assert cfg["strict_opt_in"] is False
    assert cfg["workspace_policy"]["concurrent_writers"] == "share"
    assert cfg["workspace_policy"]["readers_verifiers_integrator"] == "inherit"
    assert tdq_config.resolve_swarm_role_model("worker", cwd=tmp_path) == "gemini-4-neon-high"
    assert tdq_config.resolve_swarm_role_model("planner", cwd=tmp_path) == "gemini-4-carbon-high"
    assert tdq_config.resolve_swarm_role_model("explorer", cwd=tmp_path) == "inherit"
    assert tdq_config.resolve_swarm_role_model("qc-tester", cwd=tmp_path) == "inherit"
    capsys.readouterr()

    # Invalid overrides warn to stderr and fall back per key to defaults.
    _write_project_config(
        tmp_path,
        {
            "swarm": {
                "ask_on_open": "maybe",
                "ask_lanes": [],
                "strict_opt_in": 99,
                "role_models": {
                    "worker": "   ",
                    "qc_tester": 123,
                    "planner": "gemini-4-neon-xhigh",
                },
                "workspace_policy": {
                    "concurrent_writers": "invalid-mode",
                    "readers_verifiers_integrator": "",
                },
            }
        },
    )
    fallback_cfg = tdq_config.resolve_swarm_config(cwd=tmp_path)
    err = capsys.readouterr().err
    assert "WARN" in err
    assert fallback_cfg["ask_on_open"] is True
    assert fallback_cfg["strict_opt_in"] is True
    assert fallback_cfg["ask_lanes"] == ["full", "quick"]
    assert fallback_cfg["role_models"]["worker"] == "gemini-4-hydrogen-high"
    assert fallback_cfg["role_models"]["qc_tester"] == "inherit"
    assert fallback_cfg["role_models"]["planner"] == "gemini-4-neon-xhigh"
    assert fallback_cfg["workspace_policy"] == EXPECTED_SWARM_CONFIG["workspace_policy"]
    assert tdq_config.resolve_swarm_role_model("worker", cwd=tmp_path) == "gemini-4-hydrogen-high"
    assert tdq_config.resolve_swarm_role_model("qc-tester", cwd=tmp_path) == "inherit"

    for bad_lanes in ("full", ["full", "   "], ["full", 123]):
        _write_project_config(tmp_path, {"swarm": {"ask_lanes": bad_lanes}})
        assert tdq_config.resolve_swarm_config(cwd=tmp_path)["ask_lanes"] == ["full", "quick"]
        assert "WARN" in capsys.readouterr().err

    monkeypatch.setattr(
        tdq_config,
        "load_config",
        lambda cwd=None: {"swarm": {"role_models": {"worker": "custom-model"}, "workspace_policy": "bad"}},
    )
    partial_cfg = tdq_config.resolve_swarm_config(cwd=tmp_path)
    partial_err = capsys.readouterr().err
    assert "WARN" in partial_err
    assert partial_cfg["role_models"]["worker"] == "custom-model"
    assert partial_cfg["role_models"]["explorer"] == "gemini-4-hydrogen-high"
    assert partial_cfg["role_models"]["qc_tester"] == "inherit"
    assert partial_cfg["workspace_policy"] == EXPECTED_SWARM_CONFIG["workspace_policy"]


def test_tdq_swarm_ask_on_open_env_override_and_invalid_handling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """`TDQ_SWARM_ASK_ON_OPEN` overrides project config when valid and warns/preserves when invalid."""
    _scrub_tdq_env(monkeypatch)
    monkeypatch.setenv("TDQ_LOG", "1")
    _write_project_config(tmp_path, {"swarm": {"ask_on_open": True}})

    for raw_false in ("0", "false", "no", "off"):
        monkeypatch.setenv("TDQ_SWARM_ASK_ON_OPEN", raw_false)
        assert tdq_config.load_config(cwd=tmp_path)["swarm"]["ask_on_open"] is False
        assert tdq_config.resolve_swarm_config(cwd=tmp_path)["ask_on_open"] is False

    _write_project_config(tmp_path, {"swarm": {"ask_on_open": False}})
    for raw_true in ("1", "true", "yes", "on"):
        monkeypatch.setenv("TDQ_SWARM_ASK_ON_OPEN", raw_true)
        assert tdq_config.resolve_swarm_config(cwd=tmp_path)["ask_on_open"] is True
    capsys.readouterr()

    monkeypatch.setenv("TDQ_SWARM_ASK_ON_OPEN", "maybe")
    preserved = tdq_config.load_config(cwd=tmp_path)["swarm"]["ask_on_open"]
    err = capsys.readouterr().err
    assert preserved is False
    assert ISO_LOG_RE.search(err)
    assert "WARN" in err
    assert "TDQ_SWARM_ASK_ON_OPEN" in err


def test_cli_tdq_log_contract_on_invalid_swarm_env(tmp_path: Path) -> None:
    """`TDQ_LOG=1` emits ISO-8601 stderr warning on invalid env while `stdout` stays pure JSON; `TDQ_LOG=0` is silent."""
    loud = _run_config_cli(
        ["show", "--json", "--cwd", str(tmp_path)],
        cwd=tmp_path,
        extra_env={"TDQ_SWARM_ASK_ON_OPEN": "maybe", "TDQ_LOG": "1"},
    )
    assert loud.returncode == 0, loud.stderr
    assert not ISO_LOG_RE.search(loud.stdout)
    loud_json = json.loads(loud.stdout)
    assert loud_json["swarm"] == EXPECTED_SWARM_CONFIG
    assert ISO_LOG_RE.search(loud.stderr)
    assert "WARN" in loud.stderr
    assert "TDQ_SWARM_ASK_ON_OPEN" in loud.stderr

    silent = _run_config_cli(
        ["show", "--json", "--cwd", str(tmp_path)],
        cwd=tmp_path,
        extra_env={"TDQ_SWARM_ASK_ON_OPEN": "maybe", "TDQ_LOG": "0"},
    )
    assert silent.returncode == 0, silent.stderr
    silent_json = json.loads(silent.stdout)
    assert silent_json["swarm"] == EXPECTED_SWARM_CONFIG
    assert silent.stderr == ""
