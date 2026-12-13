"""Golden parity tests comparing Rust `tdq timing|config|lease|readiness|lsp` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
ISO_LOG_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _resolve_release_binary() -> Path | None:
    bin_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    candidates: list[Path] = []
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin:
        candidates.append(Path(env_bin))
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if cargo_target:
        candidates.append(Path(cargo_target) / "release" / bin_name)
    for cand in [
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / bin_name,
        ROOT / "bin" / bin_name,
        PLUGIN_ROOT / "bin" / bin_name,
        Path(cargo_target) / "release" / bin_name if cargo_target else None,
        Path(os.environ.get("LOCALAPPDATA", "")) / "Temp" / "tdq_tgt_t33" / "release" / bin_name,
    ]:
        if cand is not None and cand.is_file():
            return cand
    return None


@pytest.fixture(scope="module")
def tdq_binaries(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_release_binary()
    if exe is None:
        pytest.skip("Native tdq-dispatch release binary not built")
    work = tmp_path_factory.mktemp("tdq_t33_bin")
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = work / alias_name
    shutil.copy2(exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias, exe


def _run_tdq(
    tdq_bin: Path,
    args: list[str],
    *,
    cwd: Path,
    rust_cli: bool = True,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    for key in (
        "TDQ_MAX_QC_SUBAGENTS",
        "TDQ_ENFORCEMENT_PROFILE",
        "TDQ_MCP_QUARANTINE_ENABLED",
        "TDQ_DOMAIN_ROUTER_ENABLED",
        "TDQ_ZERO_DOWNGRADE_ENABLED",
        "TDQ_SWARM_ASK_ON_OPEN",
        "TDQ_MAX_PARALLEL_BRANCHES",
        "TDQ_ALLOW_DOC_ONLY_FILE_LUAT",
        "TDQ_TCAS_MODE",
        "TDQ_REUSE_CHECK_CACHE",
        "TDQ_WORKTREE_POOL_DEFAULT",
        "TDQ_HOST",
    ):
        env.pop(key, None)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )


def _run_dispatch_cli(
    dispatch_exe: Path,
    subcmd: str,
    args: list[str],
    *,
    cwd: Path,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = "0"
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env.pop("TDQ_RUST_CLI", None)
    env.pop("TDQ_HOOK_ENGINE", None)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(dispatch_exe), "cli", subcmd, *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        check=False,
    )


def _write_state(proj: Path, data: dict[str, Any]) -> None:
    path = proj / "docs" / "tdq" / "state.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_timing_no_open_request_and_roles_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj = tmp_path / "empty_timing"
    proj.mkdir()

    for args in (["timing", "show"], ["timing", "status"], ["timing", "show", "--json"], ["timing", "close"]):
        r = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True)
        p = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False)
        assert r.returncode == p.returncode == 0
        assert r.stdout == p.stdout

    assert not (proj / "docs" / "tdq" / "timing.jsonl").exists()
    assert _run_dispatch_cli(dispatch_exe, "timing", ["show", "--project", str(proj)], cwd=proj).returncode == 0

    _write_jsonl(
        proj / "docs" / "tdq" / ".tdq-agent-telemetry.jsonl",
        [
            {"slug": "req-1", "agent_role": "tdq-implementer", "task_id": "T1", "attempt": 1, "status": "done", "elapsed_s": 12.4, "model": "m1"},
            {"slug": "req-1", "agent_role": "tdq-implementer", "task_id": "T2", "attempt": 2, "status": "done", "elapsed_s": 8.0, "model": "m1"},
            {"slug": "req-2", "agent_role": "tdq-reviewer", "task_id": "T3", "attempt": 1, "status": "pass", "elapsed_s": 4.0, "model": "m2"},
        ],
    )
    for args in (["timing", "roles", "--json"], ["timing", "roles"], ["timing", "roles", "--slug", "req-1", "--json"]):
        r = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True)
        p = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False)
        assert r.returncode == p.returncode == 0
        if "--json" in args:
            assert json.loads(r.stdout) == json.loads(p.stdout)
        else:
            assert r.stdout == p.stdout


def test_timing_show_status_close_claude_codex_agy_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj_r = tmp_path / "t_rust"
    proj_p = tmp_path / "t_py"
    for proj in (proj_r, proj_p):
        proj.mkdir()
        _write_state(
            proj,
            {
                "active_request": "2026-11-30-1000-timing-parity",
                "lane": "full",
                "phase": "implement",
                "started_at": "2026-11-30T10:00:00+00:00",
                "phase_history": [
                    {"phase": "analyze", "at": "2026-11-30T10:00:00+00:00"},
                    {"phase": "implement", "at": "2026-11-30T10:00:10+00:00"},
                ],
            },
        )
        tdir = proj / "transcripts"
        _write_jsonl(
            tdir / "claude.jsonl",
            [
                {"type": "api-request", "id": "req1", "timestamp": "2026-11-30T10:00:00Z", "cwd": str(proj), "sessionId": "s1"},
                {"type": "assistant", "requestRef": "req1", "uuid": "u1", "timestamp": "2026-11-30T10:00:08Z", "cwd": str(proj), "sessionId": "s1", "message": {"content": [], "stop_reason": "end_turn"}},
                {"type": "assistant", "timestamp": "2026-11-30T10:00:05Z", "cwd": str(proj), "sessionId": "s1", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Read", "input": {}}]}},
                {"type": "user", "timestamp": "2026-11-30T10:00:15Z", "cwd": str(proj), "sessionId": "s1", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]}},
            ],
        )
        _write_jsonl(
            tdir / "agy_transcript.jsonl",
            [
                {"type": "USER_INPUT", "step_index": 1, "created_at": "2026-11-30T10:00:16Z", "workspace_root": str(proj), "conversation_id": "agy-1"},
                {"type": "PLANNER_RESPONSE", "step_index": 1, "created_at": "2026-11-30T10:00:16Z", "completed_at": "2026-11-30T10:00:18Z", "workspace_root": str(proj), "conversation_id": "agy-1"},
            ],
        )

    now_iso = "2026-11-30T10:00:20+00:00"
    for cmd_base in (["timing", "show"], ["timing", "status"], ["timing", "show", "--json"]):
        r = _run_tdq(tdq_bin, [*cmd_base, "--now", now_iso, "--transcript-dir", str(proj_r / "transcripts")], cwd=proj_r, rust_cli=True)
        p = _run_tdq(tdq_bin, [*cmd_base, "--now", now_iso, "--transcript-dir", str(proj_p / "transcripts")], cwd=proj_p, rust_cli=False)
        assert r.returncode == p.returncode == 0, (r.stderr, p.stderr)
        if "--json" in cmd_base:
            rj, pj = json.loads(r.stdout), json.loads(p.stdout)
            rj.pop("sources", None)
            pj.pop("sources", None)
            assert rj == pj
        else:
            assert r.stdout == p.stdout

    # Close writes timing.jsonl once (idempotent second close).
    rc_close = _run_tdq(tdq_bin, ["timing", "close", "--now", now_iso, "--transcript-dir", str(proj_r / "transcripts")], cwd=proj_r, rust_cli=True)
    py_close = _run_tdq(tdq_bin, ["timing", "close", "--now", now_iso, "--transcript-dir", str(proj_p / "transcripts")], cwd=proj_p, rust_cli=False)
    assert rc_close.returncode == py_close.returncode == 0
    _run_tdq(tdq_bin, ["timing", "close", "--now", "2026-11-30T10:05:00+00:00", "--transcript-dir", str(proj_r / "transcripts")], cwd=proj_r, rust_cli=True)
    lines_r = (proj_r / "docs" / "tdq" / "timing.jsonl").read_text(encoding="utf-8").splitlines()
    lines_p = (proj_p / "docs" / "tdq" / "timing.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines_r) == len(lines_p) == 1
    assert json.loads(lines_r[0])["treo_tuong_giay"] == json.loads(lines_p[0])["treo_tuong_giay"] == 20.0

    # Native CLI executes directly without rc=20 fallback.
    assert _run_dispatch_cli(dispatch_exe, "timing", ["status", "--now", now_iso, "--project", str(proj_r)], cwd=proj_r).returncode == 0


def test_config_show_max_qc_and_env_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj = tmp_path / "cfg_proj"
    (proj / "docs" / "tdq").mkdir(parents=True)
    (proj / "docs" / "tdq" / "config.json").write_text(
        json.dumps({"qc": {"ultra_max_subagents": 7}, "p0": {"enforcement_profile": "strict"}}),
        encoding="utf-8",
    )

    for args, env_ov in [
        (["config", "show", "--json", "--cwd", str(proj)], None),
        (["config", "show", "--cwd", str(proj)], None),
        (["config", "max-qc", "--json", "--cwd", str(proj)], None),
        (["config", "max-qc", "--cwd", str(proj)], {"TDQ_MAX_QC_SUBAGENTS": "unlimited"}),
    ]:
        r = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True, extra_env=env_ov)
        p = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False, extra_env=env_ov)
        assert r.returncode == p.returncode == 0
        if "--json" in args:
            assert json.loads(r.stdout) == json.loads(p.stdout)
        else:
            assert r.stdout == p.stdout

    assert _run_dispatch_cli(dispatch_exe, "config", ["max-qc", "--cwd", str(proj)], cwd=proj).returncode == 0


def _run_config_json(
    tdq_bin: Path,
    proj: Path,
    *,
    rust_cli: bool,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> tuple[subprocess.CompletedProcess[str], dict[str, Any]]:
    proc = _run_tdq(
        tdq_bin,
        ["config", "show", "--json", "--cwd", str(proj)],
        cwd=proj,
        rust_cli=rust_cli,
        tdq_log=tdq_log,
        extra_env=extra_env,
    )
    assert proc.returncode == 0, proc.stderr
    return proc, json.loads(proc.stdout)


def test_swarm_config_defaults_and_project_override_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "swarm_cfg_proj"
    proj.mkdir()

    _, r_def = _run_config_json(tdq_bin, proj, rust_cli=True)
    _, p_def = _run_config_json(tdq_bin, proj, rust_cli=False)
    assert r_def["swarm"] == p_def["swarm"] == {
        "ask_on_open": False,
        "ask_lanes": ["full"],
        "strict_opt_in": True,
        "role_models": {
            "worker": "gemini-4-hydrogen-xhigh",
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
    assert r_def["interview"] == p_def["interview"] == {
        "disable_ask_question_ui": True,
        "channel": "plain_chat",
        "question_ui_mode": "widget_plus_markdown",
        "option_include_example": True,
        "max_questions_per_round": 4,
        "auto_derive_muc_qc": True,
    }

    cfg_path = proj / "docs" / "tdq" / "config.json"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text(
        json.dumps({"swarm": {"ask_on_open": False, "role_models": {"worker": "gemini-4-neon-high"}}}),
        encoding="utf-8",
    )
    _, r_ov = _run_config_json(tdq_bin, proj, rust_cli=True)
    _, p_ov = _run_config_json(tdq_bin, proj, rust_cli=False)
    assert r_ov["swarm"] == p_ov["swarm"]
    assert r_ov["swarm"]["ask_on_open"] is False
    assert r_ov["swarm"]["role_models"]["worker"] == "gemini-4-neon-high"
    assert r_ov["swarm"]["role_models"]["planner"] == "inherit"


def test_swarm_config_env_override_and_log_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "swarm_env_proj"
    proj.mkdir()

    _, r_off = _run_config_json(tdq_bin, proj, rust_cli=True, extra_env={"TDQ_SWARM_ASK_ON_OPEN": "0"})
    _, p_off = _run_config_json(tdq_bin, proj, rust_cli=False, extra_env={"TDQ_SWARM_ASK_ON_OPEN": "0"})
    assert r_off["swarm"] == p_off["swarm"]
    assert r_off["swarm"]["ask_on_open"] is False

    for tdq_log in ("1", "0"):
        r_inv, r_json = _run_config_json(
            tdq_bin, proj, rust_cli=True, tdq_log=tdq_log, extra_env={"TDQ_SWARM_ASK_ON_OPEN": "maybe"}
        )
        p_inv, p_json = _run_config_json(
            tdq_bin, proj, rust_cli=False, tdq_log=tdq_log, extra_env={"TDQ_SWARM_ASK_ON_OPEN": "maybe"}
        )
        assert r_json["swarm"] == p_json["swarm"]
        assert r_json["swarm"]["ask_on_open"] is False
        if tdq_log == "1":
            for proc in (r_inv, p_inv):
                assert any(
                    ISO_LOG_RE.search(line) and "WARN" in line and "TDQ_SWARM_ASK_ON_OPEN" in line
                    for line in proc.stderr.splitlines()
                ), proc.stderr
        else:
            assert r_inv.stderr == ""
            assert p_inv.stderr == ""


def test_lease_status_reclaim_and_readiness_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    for name, use_rust in (("r", True), ("p", False)):
        proj = tmp_path / f"lease_{name}"
        ldir = proj / "docs" / "tdq" / "leases"
        ldir.mkdir(parents=True)
        now = time.time()
        (ldir / "keep.json").write_text(json.dumps({"lease_id": "keep", "owner": "a", "expires_at": now + 600}), encoding="utf-8")
        (ldir / "drop.json").write_text(json.dumps({"lease_id": "drop", "owner": "b", "expires_at": now - 60}), encoding="utf-8")

        st = _run_tdq(tdq_bin, ["lease", "status", "--cwd", str(proj)], cwd=proj, rust_cli=use_rust)
        assert st.returncode == 0
        assert json.loads(st.stdout)["count"] == 2

        rec = _run_tdq(tdq_bin, ["lease", "reclaim", "--cwd", str(proj)], cwd=proj, rust_cli=use_rust)
        assert rec.returncode == 0
        rec_j = json.loads(rec.stdout)
        assert rec_j == {"reclaimed": ["drop"], "count": 1}
        assert (ldir / "keep.json").is_file()
        assert not (ldir / "drop.json").exists()
        assert (ldir / "drop.json.lock").exists()

    # Readiness silent parity + native dispatch check.
    r_rd = _run_tdq(tdq_bin, ["readiness"], cwd=tmp_path, rust_cli=True)
    p_rd = _run_tdq(tdq_bin, ["readiness"], cwd=tmp_path, rust_cli=False)
    assert r_rd.returncode == p_rd.returncode == 0
    assert r_rd.stdout == p_rd.stdout == ""
    assert _run_dispatch_cli(dispatch_exe, "readiness", [], cwd=tmp_path).returncode == 0


def test_lsp_module_kich_ban_ghi_kiem_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj_r = tmp_path / "lsp_r"
    proj_p = tmp_path / "lsp_p"
    for proj in (proj_r, proj_p):
        proj.mkdir()
        (proj / "a.py").write_text("def shared_helper_fn():\n    return 1\n", encoding="utf-8")
        (proj / "b.py").write_text("from a import shared_helper_fn\nshared_helper_fn()\n", encoding="utf-8")
        (proj / "c.py").write_text("from a import shared_helper_fn\nshared_helper_fn()\n", encoding="utf-8")

    r_kb = _run_tdq(tdq_bin, ["lsp", "kich-ban"], cwd=proj_r, rust_cli=True)
    p_kb = _run_tdq(tdq_bin, ["lsp", "kich-ban"], cwd=proj_p, rust_cli=False)
    assert r_kb.returncode == p_kb.returncode == 0
    assert "shared_helper_fn" in r_kb.stdout
    assert "shared_helper_fn" in p_kb.stdout
    assert (proj_r / "docs" / "tdq" / ".tdq-lsp-module.json").is_file()

    # Record passing reference count (DAT) -> exit 0, then failing (TRUOT) -> exit 3.
    r_ok = _run_tdq(tdq_bin, ["lsp", "ghi-kiem", "python:.", "5"], cwd=proj_r, rust_cli=True)
    p_ok = _run_tdq(tdq_bin, ["lsp", "ghi-kiem", "python:.", "5"], cwd=proj_p, rust_cli=False)
    assert r_ok.returncode == p_ok.returncode == 0
    assert r_ok.stdout == p_ok.stdout

    r_fail = _run_tdq(tdq_bin, ["lsp", "ghi-kiem", "python:.", "1"], cwd=proj_r, rust_cli=True)
    p_fail = _run_tdq(tdq_bin, ["lsp", "ghi-kiem", "python:.", "1"], cwd=proj_p, rust_cli=False)
    assert r_fail.returncode == p_fail.returncode == 3
    assert r_fail.stdout == p_fail.stdout

    # Check delegates cleanly (rc=20 on direct cli).
    assert _run_dispatch_cli(dispatch_exe, "lsp", ["check"], cwd=proj_r).returncode == 20


def test_tdq_log_zero_vs_enabled_contract(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "log_proj"
    proj.mkdir()

    silent = _run_tdq(tdq_bin, ["config", "max-qc", "--cwd", str(proj)], cwd=proj, rust_cli=True, tdq_log="0")
    assert silent.returncode == 0
    assert silent.stderr == ""

    loud = _run_tdq(tdq_bin, ["config", "max-qc", "--cwd", str(proj)], cwd=proj, rust_cli=True, tdq_log="1")
    assert loud.returncode == 0
    assert ISO_LOG_RE.search(loud.stderr)


def test_team_config_defaults_project_env_and_log_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "team_cfg_proj"
    proj.mkdir()

    _, r_def = _run_config_json(tdq_bin, proj, rust_cli=True)
    _, p_def = _run_config_json(tdq_bin, proj, rust_cli=False)
    assert r_def["team"] == p_def["team"] == {
        "max_parallel_branches": 6,
        "allow_doc_only_file_luat": True,
        "tcas_mode": "symbol",
        "reuse_check_cache": True,
        "worktree_pool_default": False,
    }

    cfg_path = proj / "docs" / "tdq" / "config.json"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text(
        json.dumps({"team": {"max_parallel_branches": 99, "tcas_mode": "import"}}),
        encoding="utf-8",
    )
    _, r_ov = _run_config_json(tdq_bin, proj, rust_cli=True)
    _, p_ov = _run_config_json(tdq_bin, proj, rust_cli=False)
    assert r_ov["team"] == p_ov["team"]
    assert r_ov["team"]["max_parallel_branches"] == 16
    assert r_ov["team"]["tcas_mode"] == "import"

    env_ov = {
        "TDQ_MAX_PARALLEL_BRANCHES": "0",
        "TDQ_ALLOW_DOC_ONLY_FILE_LUAT": "0",
        "TDQ_TCAS_MODE": "SYMBOL",
        "TDQ_REUSE_CHECK_CACHE": "off",
        "TDQ_WORKTREE_POOL_DEFAULT": "1",
    }
    _, r_env = _run_config_json(tdq_bin, proj, rust_cli=True, extra_env=env_ov)
    _, p_env = _run_config_json(tdq_bin, proj, rust_cli=False, extra_env=env_ov)
    assert r_env["team"] == p_env["team"] == {
        "max_parallel_branches": 1,
        "allow_doc_only_file_luat": False,
        "tcas_mode": "symbol",
        "reuse_check_cache": False,
        "worktree_pool_default": True,
    }

    for tdq_log in ("1", "0"):
        r_bad, r_j = _run_config_json(
            tdq_bin, proj, rust_cli=True, tdq_log=tdq_log, extra_env={"TDQ_MAX_PARALLEL_BRANCHES": "abc"}
        )
        p_bad, p_j = _run_config_json(
            tdq_bin, proj, rust_cli=False, tdq_log=tdq_log, extra_env={"TDQ_MAX_PARALLEL_BRANCHES": "abc"}
        )
        assert r_j["team"] == p_j["team"]
        if tdq_log == "1":
            for proc in (r_bad, p_bad):
                assert ISO_LOG_RE.search(proc.stderr), proc.stderr
        else:
            assert r_bad.stderr == ""
            assert p_bad.stderr == ""
