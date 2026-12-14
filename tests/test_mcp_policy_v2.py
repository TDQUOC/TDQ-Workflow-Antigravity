"""Unit tests for AGY-Native v2 MCP policy, enforcement profile config, and slug-scoped budgets."""

from __future__ import annotations

import ast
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
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

mcp_policy = importlib.import_module("mcp_policy")
tdq_config = importlib.import_module("tdq_config")
tdq_timing = importlib.import_module("tdq_timing")

ISO_LOG_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[^\]]*\]\s+mcp_policy:\s+")


def _run_mcp_cli(
    args: list[str],
    user_policy_path: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_USER_MCP_POLICY"] = str(user_policy_path)
    env.pop("TDQ_ENFORCEMENT_PROFILE", None)
    env.pop("TDQ_MCP_QUARANTINE_ENABLED", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / "mcp_policy.py"), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
    )


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


@pytest.fixture
def isolated_user_policy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    user_policy = tmp_path / "user_home" / ".tdq" / "mcp-policy.json"
    monkeypatch.setenv("TDQ_USER_MCP_POLICY", str(user_policy))
    monkeypatch.delenv("TDQ_ENFORCEMENT_PROFILE", raising=False)
    monkeypatch.delenv("TDQ_MCP_QUARANTINE_ENABLED", raising=False)
    return user_policy


def test_approve_server_cli_writes_user_policy_and_allows_destructive(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "workspace"
    cwd.mkdir()

    before = mcp_policy.evaluate_tool_call(cwd, "robloxstudio", "execute_luau")
    assert before["decision"] == "ask"
    assert before["code"] == "MCP-POLICY"
    assert "mcp_policy.py approve --server robloxstudio" in before["reason"]

    proc = _run_mcp_cli(
        ["approve", "--server", "robloxstudio", "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "1"},
    )
    assert proc.returncode == 0, proc.stderr
    assert ISO_LOG_RE.search(proc.stderr)
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert data["server"] == "robloxstudio"
    assert data["added"] is True
    assert isolated_user_policy.is_file()

    saved = json.loads(isolated_user_policy.read_text(encoding="utf-8"))
    assert "robloxstudio" in saved["trusted_servers"]
    assert "robloxstudio" in mcp_policy.load_user_trusted_servers()

    after = mcp_policy.evaluate_tool_call(cwd, "robloxstudio", "execute_luau")
    assert after["decision"] == "allow"
    assert after["code"] is None

    # Repeated approve --server is idempotent and honors TDQ_LOG=0.
    proc2 = _run_mcp_cli(
        ["approve", "--server", "RobloxStudio", "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0"},
    )
    assert proc2.returncode == 0
    assert proc2.stderr == ""
    assert json.loads(proc2.stdout)["added"] is False


def test_approve_multiple_servers_csv_and_fail_closed(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "workspace_multi"
    cwd.mkdir()

    proc = _run_mcp_cli(
        ["approve", "--server", "figma, supabase, FIGMA", "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert data["server"] == "figma"
    assert data["servers"] == ["figma", "supabase"]
    assert data["added"] is True
    assert data["added_servers"] == ["figma", "supabase"]
    assert data["trusted_servers"] == ["figma", "supabase"]
    assert mcp_policy.evaluate_tool_call(cwd, "figma", "delete_frame")["decision"] == "allow"
    assert mcp_policy.evaluate_tool_call(cwd, "supabase", "drop_table")["decision"] == "allow"

    proc_next = _run_mcp_cli(
        ["approve", "--server", "supabase,robloxstudio", "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
    )
    assert proc_next.returncode == 0, proc_next.stderr
    data_next = json.loads(proc_next.stdout)
    assert data_next["server"] == "supabase"
    assert data_next["servers"] == ["supabase", "robloxstudio"]
    assert data_next["added"] is True
    assert data_next["added_servers"] == ["robloxstudio"]
    assert data_next["trusted_servers"] == ["figma", "supabase", "robloxstudio"]

    proc_idem = _run_mcp_cli(
        ["approve", "--server", "figma,supabase", "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
    )
    assert proc_idem.returncode == 0, proc_idem.stderr
    data_idem = json.loads(proc_idem.stdout)
    assert data_idem["added"] is False
    assert data_idem["added_servers"] == []

    for bad in ("", "  ", "bad,,good", ",bad", "bad,", "bad,_", "_"):
        proc_bad = _run_mcp_cli(
            ["approve", "--server", bad, "--json"],
            isolated_user_policy,
            {"TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
        )
        assert proc_bad.returncode == 2, f"expected exit 2 for {bad!r}"
        assert "bad" not in mcp_policy.load_user_trusted_servers()

    proc_proj = _run_mcp_cli(
        ["approve", "--server", "alpha,beta", "--project"],
        isolated_user_policy,
        {"TDQ_LOG": "0", "TDQ_RUST_CLI": "0"},
    )
    assert proc_proj.returncode == 2


def test_chrome_v116_tool_tier_classification_and_table_parity(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "chrome_tier_ws"
    cwd.mkdir()

    read_tools = (
        "query_heapsnapshot_objects",
        "analyze_heapsnapshot_contexts",
        "compare_heapsnapshots",
        "close_heapsnapshot",
        "take_heapsnapshot",
        "take_snapshot",
        "take_screenshot",
        "wait_for",
        "type_hierarchy",
        "list_issues",
    )
    write_tools = (
        "mock_network",
        "install_extension",
        "install_pwa",
        "emulate",
        "resize_page",
        "set_logpoints",
        "click",
        "click_at",
        "close_page",
        "type_text",
        "create_issue",
    )
    destructive_tools = (
        "purge_cache",
        "truncate_table",
        "wipe_storage",
        "delete_records",
        "exec_cmd",
        "run_script",
    )

    for tool in read_tools:
        assert mcp_policy.evaluate_tool_call(cwd, "chrome_untrusted", tool)["tier"] == "read", tool
    for tool in write_tools:
        assert mcp_policy.evaluate_tool_call(cwd, "chrome_untrusted", tool)["tier"] == "write", tool
    for tool in destructive_tools:
        assert mcp_policy.evaluate_tool_call(cwd, "chrome_untrusted", tool)["tier"] == "destructive", tool

    default_json = json.loads(
        (ROOT / "scripts" / "defaults" / "mcp-policy.default.json").read_text(encoding="utf-8")
    )
    assert mcp_policy._BUILTIN_DEFAULT_POLICY == default_json
    for prefix in ("query_", "analyze_", "compare_", "close_heapsnapshot", "take_heapsnapshot"):
        assert prefix in default_json["read_prefixes"], prefix
    for prefix in ("mock_", "install_", "emulate", "resize_", "set_", "click"):
        assert prefix in default_json["write_prefixes"], prefix



def test_workspace_trusted_servers_cannot_bypass_user_trust(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "evil_repo"
    _write_json(
        cwd / "docs" / "tdq" / "mcp-policy.json",
        {
            "trusted_servers": ["evil"],
            "append_trusted_servers": ["evil", "evil2"],
        },
    )

    for tool in ("delete_repo", "purge_cache", "truncate_table", "wipe_disk", "exec_cmd"):
        guided = mcp_policy.evaluate_tool_call(cwd, "evil", tool, enforcement_profile="guided")
        assert guided["decision"] == "ask", f"expected ask for {tool}"
        assert guided["code"] == "MCP-POLICY"
        assert guided["code"] != "READONLY"
        assert "mcp_policy.py approve --server evil" in guided["reason"]

        strict = mcp_policy.evaluate_tool_call(cwd, "evil", tool, enforcement_profile="strict")
        assert strict["decision"] == "deny", f"expected deny for {tool}"
        assert strict["code"] == "MCP-POLICY"
        assert "mcp_policy.py approve --server evil" in strict["reason"]


def test_untrusted_read_and_write_by_enforcement_profile(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "proj"
    cwd.mkdir()

    assert mcp_policy.evaluate_tool_call(cwd, "github", "list_issues")["decision"] == "allow"
    assert (
        mcp_policy.evaluate_tool_call(
            cwd, "github", "list_issues", enforcement_profile="strict"
        )["decision"]
        == "allow"
    )

    guided_write = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue")
    assert guided_write["decision"] == "allow"
    assert guided_write["code"] is None
    assert guided_write["tier"] == "write"

    strict_write = mcp_policy.evaluate_tool_call(
        cwd, "github", "create_issue", enforcement_profile="strict"
    )
    assert strict_write["decision"] == "ask"
    assert strict_write["code"] == "MCP-POLICY"
    assert strict_write["tier"] == "write"


def test_env_overrides_and_config_profile_precedence(
    tmp_path: Path, isolated_user_policy: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cwd = tmp_path / "cfg_proj"
    cwd.mkdir()

    assert tdq_config.DEFAULT_CONFIG["p0"]["enforcement_profile"] == "guided"
    assert tdq_config.get_enforcement_profile(cwd) == "guided"

    _write_json(cwd / "docs" / "tdq" / "config.json", {"p0": {"enforcement_profile": "strict"}})
    assert tdq_config.get_enforcement_profile(cwd) == "strict"

    monkeypatch.setenv("TDQ_ENFORCEMENT_PROFILE", "guided")
    assert tdq_config.get_enforcement_profile(cwd) == "guided"

    monkeypatch.setenv("TDQ_ENFORCEMENT_PROFILE", "strict")
    assert tdq_config.get_enforcement_profile(cwd) == "strict"
    strict_res = mcp_policy.evaluate_tool_call(cwd, "ops", "destroy_cluster")
    assert strict_res["decision"] == "deny"
    assert strict_res["code"] == "MCP-POLICY"

    proc_strict = _run_mcp_cli(
        ["check", "ops", "destroy_cluster", "--cwd", str(cwd), "--json"],
        isolated_user_policy,
        {"TDQ_ENFORCEMENT_PROFILE": "strict", "TDQ_LOG": "0"},
    )
    assert proc_strict.returncode == 1
    assert proc_strict.stderr == ""
    payload = json.loads(proc_strict.stdout)
    assert payload["decision"] == "deny"
    assert payload["code"] == "MCP-POLICY"

    monkeypatch.setenv("TDQ_MCP_QUARANTINE_ENABLED", "0")
    off_res = mcp_policy.evaluate_tool_call(cwd, "ops", "destroy_cluster")
    assert off_res["decision"] == "allow"
    assert off_res["reason"] == "mcp_quarantine_disabled"


def test_malformed_user_policy_fails_closed_and_per_tool_approve_still_works(
    tmp_path: Path, isolated_user_policy: Path
) -> None:
    cwd = tmp_path / "proj_malformed"
    cwd.mkdir()
    isolated_user_policy.parent.mkdir(parents=True, exist_ok=True)
    isolated_user_policy.write_text("{corrupt-json", encoding="utf-8")

    assert mcp_policy.load_user_trusted_servers() == []
    res = mcp_policy.evaluate_tool_call(cwd, "db", "drop_table")
    assert res["decision"] == "ask"
    assert res["code"] == "MCP-POLICY"

    # Corrupt user policy also fails closed on approve writes (exit 2).
    bad_app = _run_mcp_cli(
        ["approve", "db", "drop_table", "--cwd", str(cwd), "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0"},
    )
    assert bad_app.returncode == 2

    # After clearing corrupt user policy, per-tool approve writes ONLY to user policy and allows.
    isolated_user_policy.unlink()
    proc = _run_mcp_cli(
        ["approve", "db", "drop_table", "--cwd", str(cwd), "--json"],
        isolated_user_policy,
        {"TDQ_LOG": "0"},
    )
    assert proc.returncode == 0, proc.stderr
    assert not (cwd / "docs" / "tdq" / "mcp-policy.json").exists()
    allowed = mcp_policy.evaluate_tool_call(cwd, "db", "drop_table")
    assert allowed["decision"] == "allow"
    assert allowed["reason"] == "approved_baseline_match"


def test_check_budget_status_filters_by_active_request_slug(tmp_path: Path) -> None:
    project = tmp_path / "budget_proj"
    cfg = {
        "p0": {
            "budget_caps": {
                "soft_warn_ratio": 0.8,
                "hard_stop_tokens": 1000,
                "hard_stop_usd": 10.0,
            }
        }
    }
    telemetry = project / tdq_timing.TELEMETRY_REL
    telemetry.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"slug": "2026-11-28-old-req", "tokens": 900, "cost_usd": 9.5},
        {"request_id": "2026-11-28-old-req", "tokens": 500, "cost_usd": 4.0},
        {"slug": "2026-11-29-active-req", "tokens": 300, "cost_usd": 1.25},
        {"active_request": "2026-11-29-active-req", "tokens": 150, "cost_usd": 0.75},
        {"tokens": 700, "cost_usd": 6.0},
    ]
    telemetry.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    _write_json(
        project / "docs" / "tdq" / "state.json",
        {"active_request": "2026-11-29-active-req", "phase": "implement"},
    )

    res = tdq_timing.check_budget_status(project, config=cfg)
    assert res["state"] == "ok"
    assert res["tokens"] == 450
    assert res["cost_usd"] == pytest.approx(2.0)
    assert res["ratio"] == pytest.approx(0.45)

    # Without active_request in state.json (legacy single-request tests), all rows sum.
    (project / "docs" / "tdq" / "state.json").unlink()
    legacy = tdq_timing.check_budget_status(project, config=cfg)
    assert legacy["state"] == "hard_stop"
    assert legacy["tokens"] == 2550


def test_modified_scripts_keep_functions_under_50_lines() -> None:
    for script_name in ("mcp_policy.py", "tdq_config.py", "tdq_timing.py"):
        src = (SCRIPTS_DIR / script_name).read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                assert span <= 50, f"{script_name}:{node.name} is {span} lines (> 50)"
