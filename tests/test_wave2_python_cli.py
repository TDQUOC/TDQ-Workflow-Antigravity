"""Wave 2 (T2.1) red->green tests for plugins/tdq-workflow-agy/scripts/ upgrades."""

from __future__ import annotations

import concurrent.futures
import importlib.util
import json
import sys
import textwrap
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_SCRIPTS = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"


def _load_plugin_module(
    name: str,
    monkeypatch: pytest.MonkeyPatch | None = None,
    *,
    bind_name: bool = False,
) -> ModuleType:
    """Load a module directly from plugins/tdq-workflow-agy/scripts/ without leaking sys.modules."""
    mod_name = name if bind_name else f"_wave2_{name}"
    path = PLUGIN_SCRIPTS / f"{name}.py"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    assert spec is not None and spec.loader is not None, f"missing module {path}"
    mod = importlib.util.module_from_spec(spec)
    if monkeypatch is not None:
        monkeypatch.setitem(sys.modules, mod_name, mod)
    else:
        sys.modules[mod_name] = mod
    prev_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = prev_bytecode
    return mod


def _load_isolated_plugin_stack(
    monkeypatch: pytest.MonkeyPatch, *names: str
) -> dict[str, ModuleType]:
    """Load plugin modules in an isolated monkeypatched sys.path/sys.modules scope."""
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.syspath_prepend(str(PLUGIN_SCRIPTS))
    for dep in (
        "utf8_io",
        "tdq_ten_lenh",
        "tdq_rust_cli",
        "tdq_config",
        "tdq_lsp",
        "lsp_module",
        "tdq_transcript_cache",
        "tdq_transcript",
        "tdq_state",
    ):
        _load_plugin_module(dep, monkeypatch, bind_name=True)
    return {name: _load_plugin_module(name, monkeypatch, bind_name=True) for name in names}


def _write_fake_bin(
    directory: Path,
    name_stem: str,
    *,
    version_out: str,
    expect_ver: str | None = None,
    stdout_payload: str = "ok\n",
    log_file: Path | None = None,
) -> Path:
    py_file = directory / f"{name_stem}.py"
    py_file.write_text(
        textwrap.dedent(
            f"""
            import json
            import sys
            args = sys.argv[1:]
            log_path = {str(log_file)!r}
            if log_path and log_path != "None":
                with open(log_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(args) + "\\n")
            if args == ["--version"]:
                sys.stdout.write({version_out!r})
                sys.exit(0)
            exp = {expect_ver!r}
            if len(args) >= 3 and args[0] == "cli" and args[1] == "--expect-version":
                if exp is not None and args[2] != exp:
                    sys.exit(20)
            sys.stdout.write({stdout_payload!r})
            sys.exit(0)
            """
        ).lstrip(),
        encoding="utf-8",
    )
    if sys.platform.startswith("win"):
        wrapper = directory / f"{name_stem}.cmd"
        wrapper.write_text(
            f'@echo off\r\n"{sys.executable}" -X utf8 "{py_file}" %*\r\n',
            encoding="utf-8",
        )
    else:
        wrapper = directory / f"{name_stem}.sh"
        wrapper.write_text(
            f'#!/bin/sh\nexec "{sys.executable}" -X utf8 "{py_file}" "$@"\n',
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
    return wrapper


def test_rust_cli_candidate_fallback_and_single_spawn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = _load_plugin_module("tdq_rust_cli")
    mod._VERSION_CACHE.clear()
    monkeypatch.delenv("TDQ_RUST_BIN", raising=False)
    monkeypatch.delenv("TDQ_RUST_CLI", raising=False)
    monkeypatch.delenv("TDQ_HOOK_ENGINE", raising=False)

    stale_dir = tmp_path / "stale"
    fresh_dir = tmp_path / "fresh"
    stale_dir.mkdir()
    fresh_dir.mkdir()
    stale_log = tmp_path / "stale.jsonl"
    fresh_log = tmp_path / "fresh.jsonl"
    stale_bin = _write_fake_bin(
        stale_dir,
        "stale",
        version_out="tdq-dispatch 0.111.0 (old)\n",
        expect_ver="0.111.0",
        log_file=stale_log,
    )
    fresh_bin = _write_fake_bin(
        fresh_dir,
        "fresh",
        version_out="tdq-dispatch 2.0.0 (new)\n",
        expect_ver="2.0.0",
        stdout_payload="spec\n",
        log_file=fresh_log,
    )

    monkeypatch.setattr(mod, "_candidate_binaries", lambda _root=None: [stale_bin, fresh_bin])
    res = mod.try_run_rust_cli("state-get", ["phase"], expected_version="2.0.0", repo_root=tmp_path)
    assert res == (0, "spec\n", "")

    mod._VERSION_CACHE.clear()
    fresh_log.unlink(missing_ok=True)
    res_single = mod.try_run_rust_cli(
        "state-get",
        ["phase"],
        expected_version="2.0.0",
        repo_root=tmp_path,
        single_spawn=True,
    )
    assert res_single == (0, "spec\n", "")
    calls = [json.loads(line) for line in fresh_log.read_text(encoding="utf-8").splitlines()]
    assert calls == [["cli", "--expect-version", "2.0.0", "state-get", "phase"]]


def test_mcp_policy_default_json_and_type_text_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    default_json = PLUGIN_SCRIPTS / "defaults" / "mcp-policy.default.json"
    assert default_json.is_file(), "missing bundled defaults/mcp-policy.default.json"
    data = json.loads(default_json.read_text(encoding="utf-8"))
    assert "type_" not in data.get("read_prefixes", [])
    assert "type_hierarchy" in data.get("read_prefixes", [])

    mod = _load_plugin_module("mcp_policy")
    monkeypatch.setenv("TDQ_USER_MCP_POLICY", str(tmp_path / "user-mcp.json"))
    # Even if write_prefixes does not explicitly list type_text, it must NOT classify as read.
    custom_policy = {
        "trusted_servers": [],
        "read_prefixes": data["read_prefixes"],
        "write_prefixes": ["write_"],
        "approved_tools": {},
    }
    assert mod.classify_tool_tier("chrome-devtools", "type_text", data) == "write"
    assert mod.classify_tool_tier("untrusted_srv", "type_text", custom_policy) == "write"
    assert mod.classify_tool_tier("other", "type_hierarchy", custom_policy) == "read"


def test_tdq_state_investigate_waives_lsp_next_skips_rust_and_clean_refs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    src = (PLUGIN_SCRIPTS / "tdq_state.py").read_text(encoding="utf-8")
    for dead in ("CLAUDE_PLUGIN_ROOT", "tdq_vungfile.py", "tdq_skill_eval.py", "tdq-intake", "tdq-build"):
        assert dead not in src, f"dead reference {dead!r} still in tdq_state.py"
    assert "scripts/tdq_codex.py check" not in src

    stack = _load_isolated_plugin_stack(monkeypatch, "tdq_rust_cli", "lsp_module", "tdq_state")
    rust_cli = stack["tdq_rust_cli"]
    lsp_mod = stack["lsp_module"]
    state_mod = stack["tdq_state"]

    assert state_mod.plugin_root_cmd("python3 scripts/tdq_state.py next") == (
        'python3 "${PLUGIN_ROOT}/scripts/tdq_state.py" next'
    )

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TDQ_PROJECT_DIR", str(tmp_path))
    # Force unproven LSP so investigate auto-waive branch is exercised deterministically.
    monkeypatch.setattr(lsp_mod, "cong_init", lambda _cwd: (False, ["python: unproven"]))
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    monkeypatch.setenv("TDQ_RUST_CLI", "0")
    state_mod.cli(["init", "2026-11-30-0100-inv-test", "full", "--kind", "investigate"])
    monkeypatch.delenv("TDQ_RUST_CLI", raising=False)
    err = capsys.readouterr().err
    assert "investigate" in err.lower()
    saved = state_mod.load(tmp_path)
    assert saved is not None
    assert saved["work_kind"] == "investigate"
    assert isinstance(saved["lsp_bo_qua"], dict)
    assert len(saved["phase_history"]) == 1

    calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(
        rust_cli,
        "try_run_rust_cli",
        lambda sub, args, **_kw: calls.append((sub, list(args))) or None,
    )
    capsys.readouterr()
    state_mod.cli(["next"])
    assert len(calls) == 1 and calls[0][0] == "state"
    capsys.readouterr()
    state_mod.cli(["next", "--brief"])
    assert len(calls) == 2 and calls[1][0] == "state-next"


def test_incremental_transcript_cache_append_truncate_negative_and_speed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stack = _load_isolated_plugin_stack(monkeypatch, "tdq_transcript", "tdq_timing")
    trans_mod = stack["tdq_transcript"]
    timing_mod = stack["tdq_timing"]

    proj = tmp_path / "proj"
    proj.mkdir()
    log_file = tmp_path / "agy_session.jsonl"
    foreign_file = tmp_path / "foreign.jsonl"
    foreign_file.write_text(
        json.dumps({"type": "session_meta", "payload": {"cwd": str(tmp_path / "other"), "id": "other-s"}})
        + "\n",
        encoding="utf-8",
    )

    def _entry(ts: str, step: int, end_ts: str | None = None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = [
            {
                "type": "USER_INPUT",
                "workspace_root": str(proj),
                "conversation_id": "conv-1",
                "step_index": step,
                "created_at": ts,
            }
        ]
        if end_ts:
            rows.append(
                {
                    "type": "PLANNER_RESPONSE",
                    "workspace_root": str(proj),
                    "conversation_id": "conv-1",
                    "step_index": step,
                    "created_at": ts,
                    "completed_at": end_ts,
                }
            )
        return rows

    initial_rows = _entry("2026-11-30T00:00:00Z", 1, "2026-11-30T00:00:05Z")
    log_file.write_text(
        "".join(json.dumps(r) + "\n" for r in initial_rows), encoding="utf-8"
    )

    # Cold incremental read
    cold_stats: dict[str, Any] = {}
    cold = trans_mod.read_transcripts(
        proj, tmp_path, cache="incremental", request_id="req-inc", cache_stats=cold_stats
    )
    baseline = trans_mod.read_transcripts(proj, tmp_path, cache="off")
    assert cold == baseline
    assert cold_stats["bytes_incremental"] == log_file.stat().st_size + foreign_file.stat().st_size

    # Warm unchanged read: 0 bytes read from JSONL
    warm_stats: dict[str, Any] = {}
    warm = trans_mod.read_transcripts(
        proj, tmp_path, cache="incremental", request_id="req-inc", cache_stats=warm_stats
    )
    assert warm == baseline
    assert warm_stats["bytes_incremental"] == 0
    assert warm_stats["hits"] >= 2

    # Append 1 new span: only appended bytes parsed
    appended_rows = _entry("2026-11-30T00:00:10Z", 2, "2026-11-30T00:00:14Z")
    appended_bytes = "".join(json.dumps(r) + "\n" for r in appended_rows).encode("utf-8")
    with log_file.open("ab") as fh:
        fh.write(appended_bytes)

    inc_stats: dict[str, Any] = {}
    inc = trans_mod.read_transcripts(
        proj, tmp_path, cache="incremental", request_id="req-inc", cache_stats=inc_stats
    )
    expected_after_append = trans_mod.read_transcripts(proj, tmp_path, cache="off")
    assert inc == expected_after_append
    assert inc_stats["bytes_incremental"] == len(appended_bytes)
    assert len(inc["spans"]) == 2

    # Truncate file: resets cleanly from offset 0
    log_file.write_text(
        "".join(json.dumps(r) + "\n" for r in initial_rows), encoding="utf-8"
    )
    trunc_stats: dict[str, Any] = {}
    trunc = trans_mod.read_transcripts(
        proj, tmp_path, cache="incremental", request_id="req-inc", cache_stats=trunc_stats
    )
    assert trunc == baseline
    assert trunc_stats["bytes_incremental"] == log_file.stat().st_size
    assert len(trunc["spans"]) == 1

    # Corrupt cache file falls back cleanly
    for cf in (proj / "docs/tdq/cache/req-inc/transcripts").glob("inc-*.json"):
        cf.write_text("{corrupt", encoding="utf-8")
    assert trans_mod.read_transcripts(proj, tmp_path, cache="incremental", request_id="req-inc") == baseline

    # Timing CLI defaults to incremental and runs <= 150 ms warm on a multi-MB transcript
    parser = timing_mod._build_parser()
    assert parser.parse_args(["status"]).transcript_cache == "incremental"
    big_log = tmp_path / "big_agy.jsonl"
    big_line = json.dumps({
        "type": "GENERIC",
        "workspace_root": str(proj),
        "conversation_id": "conv-big",
        "step_index": 1,
        "content": "Created At: 2026-11-30T00:00:01Z\nCompleted At: 2026-11-30T00:00:02Z\n" + ("x" * 2048),
    }) + "\n"
    big_log.write_text(big_line * 2000, encoding="utf-8")
    assert big_log.stat().st_size > 4_000_000
    state_obj = {
        "active_request": "req-big",
        "started_at": "2026-11-30T00:00:00Z",
        "phase_history": [{"phase": "implement", "at": "2026-11-30T00:00:00Z"}],
        "lane": "full",
    }
    monkeypatch.setattr(timing_mod.tdq_state, "load", lambda _p: state_obj)
    timing_mod.main(["status", "--project", str(proj), "--transcript-dir", str(big_log), "--now", "2026-11-30T00:01:00Z"])
    t_warm = time.perf_counter()
    rc_warm = timing_mod.main(["status", "--project", str(proj), "--transcript-dir", str(big_log), "--now", "2026-11-30T00:01:00Z"])
    warm_ms = (time.perf_counter() - t_warm) * 1000.0
    assert rc_warm == 0
    assert warm_ms <= 150.0, f"warm tdq_timing status took {warm_ms:.1f} ms (> 150 ms)"


def test_archify_default_model_and_token_budget_lockfile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    archify_src = (PLUGIN_SCRIPTS / "tdq_archify.py").read_text(encoding="utf-8")
    assert "docs/architecture/master.model.json" not in archify_src
    assert '"docs") / "tdq" / "models" / "master.model.json"' in archify_src

    stack = _load_isolated_plugin_stack(monkeypatch, "tdq_rust_cli", "token_budget")
    tb_mod = stack["token_budget"]
    monkeypatch.setattr(stack["tdq_rust_cli"], "try_run_rust_cli", lambda *_a, **_kw: None)

    ref = tmp_path / "skills" / "tdq-demo" / "references" / "rule.md"
    ref.parent.mkdir(parents=True)
    ref.write_text("# Rule\nBody\n", encoding="utf-8")
    # Missing docs/tdq/token-budget.json with non-empty references -> exit 1 + explicit error
    rc = tb_mod.main(["--kiem", "--goc", str(tmp_path)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "token-budget.json" in (captured.out + captured.err)

    # Bundled defaults fallback when goc == ROOT
    fake_root = tmp_path / "plugin_root"
    (fake_root / "skills" / "tdq-demo" / "references").mkdir(parents=True)
    fake_ref = fake_root / "skills" / "tdq-demo" / "references" / "rule.md"
    fake_ref.write_text("# Rule\nBody\n", encoding="utf-8")
    fake_scripts = fake_root / "scripts" / "defaults"
    fake_scripts.mkdir(parents=True)
    (fake_scripts / "token-budget.json").write_text(
        json.dumps(
            {
                "skills/tdq-demo/references/rule.md": {
                    "token": 50,
                    "sha256": tb_mod.sha_file(str(fake_ref)),
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(tb_mod, "ROOT", str(fake_root))
    monkeypatch.setattr(tb_mod, "SCRIPTS_DIR", str(fake_root / "scripts"))
    assert tb_mod.main(["--kiem", "--goc", str(fake_root)]) == 0


def test_simulate_verify_parallel_t3_t4_t5(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stack = _load_isolated_plugin_stack(
        monkeypatch, "rtk_integration", "archify_delivery", "tdq_devtool_mcp", "tdq_setup_state", "tdq_simulate_verify"
    )
    sim_mod = stack["tdq_simulate_verify"]

    monkeypatch.setattr(sim_mod, "_run_t1_manifest_and_probe", lambda *_a: {"status": "PASS"})
    monkeypatch.setattr(sim_mod, "_run_t2_lifecycle_hooks", lambda *_a: {"status": "PASS"})
    monkeypatch.setattr(sim_mod, "_run_t6_agents_and_subagent_hooks", lambda *_a: {"status": "PASS"})

    def _slow(label: str):
        def _fn(*_a: Any) -> Any:
            time.sleep(0.40)
            res = {"status": "PASS", "label": label}
            return (res, {}) if label == "T3" else res

        return _fn

    monkeypatch.setattr(sim_mod, "_run_t3_mcp_handshakes", _slow("T3"))
    monkeypatch.setattr(sim_mod, "_run_t4_lsp_and_graphify", _slow("T4"))
    monkeypatch.setattr(sim_mod, "_run_t5_rtk_and_archify", _slow("T5"))

    used_executors: list[int | None] = []
    real_tpe = concurrent.futures.ThreadPoolExecutor

    class SpyPool(real_tpe):
        def __init__(self, max_workers: int | None = None, *args: Any, **kwargs: Any) -> None:
            used_executors.append(max_workers)
            super().__init__(max_workers, *args, **kwargs)

    monkeypatch.setattr(sim_mod.concurrent.futures, "ThreadPoolExecutor", SpyPool)
    t0 = time.monotonic()
    layers, addons = sim_mod._execute_all_layers(
        tmp_path, tmp_path / "sb", tmp_path / "data", time.monotonic() + 10.0, None
    )
    elapsed = time.monotonic() - t0
    assert used_executors == [3]
    assert list(layers.keys()) == ["T1", "T2", "T3", "T4", "T5", "T6"]
    assert addons == {}
    assert elapsed < 1.0, f"T3/T4/T5 ran sequentially ({elapsed:.2f}s)"


def test_dead_refs_and_agent_alignment_cleanup() -> None:
    monkeypatch_paths = {
        "lsp_module": _load_plugin_module("lsp_module"),
        "tdq_config": _load_plugin_module("tdq_config"),
        "tdq_ten_lenh": _load_plugin_module("tdq_ten_lenh"),
    }
    lsp_cands = monkeypatch_paths["lsp_module"]._agy_mcp_candidate_files()
    assert any(".gemini/config/mcp_config.json" in p.replace("\\", "/") for p in lsp_cands)
    assert all(".gemini/antigravity/mcp_config.json" not in p.replace("\\", "/") for p in lsp_cands)

    tiers = monkeypatch_paths["tdq_config"].ROLE_DEFAULT_TIERS
    assert "tdq-build-resolver" not in tiers
    for agent in ("tdq-explorer", "tdq-implementer", "tdq-qc-tester", "tdq-reviewer"):
        assert agent in tiers

    assert "tdq_checkportable" not in monkeypatch_paths["tdq_ten_lenh"].can_nhac_ten_lenh(
        nen_tang="win32", tim_lenh=lambda _n: None
    )

    for fname, forbidden in (
        ("tdq_team.py", ("handoff-schema.json", "tdq-build-resolver", "tdq-conventions")),
        ("tdq_setup.py", ("tdq_codex_mcp",)),
        ("tdq_lsp.py", ("~/.gemini/antigravity/mcp_config.json",)),
        ("tdq_devtool_mcp.py", ("~/.gemini/antigravity/mcp_config.json",)),
        ("tdq_test.py", ('"hooks/scripts"',)),
    ):
        text = (PLUGIN_SCRIPTS / fname).read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{fname} still contains {token!r}"


def test_tdq_state_tron_bo_vuot_avoids_tdq_test_import(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stack = _load_isolated_plugin_stack(monkeypatch, "tdq_rust_cli", "tdq_ten_lenh", "tdq_state")
    state_mod = stack["tdq_state"]
    monkeypatch.delitem(sys.modules, "tdq_test", raising=False)

    ledger = tmp_path / "docs" / "tdq" / ".tdq-test.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"request": "2026-11-30-req", "kind": "tron-bo", "ok": True},
        {"request": "2026-11-30-req", "kind": "tron-bo", "action": "reused", "ok": True},
        {"request": "2026-11-30-req", "kind": "tron-bo", "action": "joined", "ok": True},
        {"request": "2026-11-30-req", "kind": "tron-bo", "ok": False},
        {"request": "2026-11-30-req", "kind": "tron-bo", "ok": True},
    ]
    ledger.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    st = {"active_request": "2026-11-30-req", "phase": "implement"}
    assert state_mod._tron_bo_vuot(str(tmp_path), st) is None
    assert "tdq_test" not in sys.modules

    ledger.write_text(
        ledger.read_text(encoding="utf-8")
        + json.dumps({"request": "2026-11-30-req", "kind": "tron-bo", "ok": True})
        + "\n",
        encoding="utf-8",
    )
    assert state_mod._tron_bo_vuot(str(tmp_path), st) == (4, 3)
    assert "tdq_test" not in sys.modules


def test_tdq_timing_snapshot_cache_hit_invalidation_and_now_independence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stack = _load_isolated_plugin_stack(
        monkeypatch, "tdq_transcript_cache", "tdq_transcript", "tdq_timing"
    )
    timing_mod = stack["tdq_timing"]
    tdir = tmp_path / "transcripts"
    tdir.mkdir(parents=True, exist_ok=True)
    log_file = tdir / "sess.jsonl"
    lines = [
        json.dumps({"type": "session_meta", "timestamp": "2026-11-29T00:00:00Z",
                    "payload": {"id": "s1", "cwd": str(tmp_path)}}),
        json.dumps({"type": "response_item", "timestamp": "2026-11-29T00:00:10Z",
                    "payload": {"type": "function_call", "call_id": "t1", "name": "read_file"}}),
        json.dumps({"type": "response_item", "timestamp": "2026-11-29T00:00:25Z",
                    "payload": {"type": "function_call_output", "call_id": "t1"}}),
    ]
    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    state = {
        "active_request": "2026-11-30-snap",
        "lane": "full",
        "started_at": "2026-11-29T00:00:00Z",
        "phase_history": [{"phase": "implement", "at": "2026-11-29T00:00:00Z"}],
    }
    stats1: dict[str, Any] = {}
    r1 = timing_mod.tong_hop(
        state, "2026-11-29T00:01:00Z", str(tdir), project_dir=str(tmp_path),
        cache="incremental", cache_stats=stats1,
    )
    assert r1["metrics"]["tool_call_seconds"]["seconds"] == pytest.approx(15.0)
    snaps = list((tmp_path / "docs" / "tdq" / "cache" / "2026-11-30-snap" / "transcripts").glob("snap-*.json"))
    assert len(snaps) == 1

    # Hit with different --now
    stats2: dict[str, Any] = {}
    r2 = timing_mod.tong_hop(
        state, "2026-11-29T00:00:20Z", str(tdir), project_dir=str(tmp_path),
        cache="incremental", cache_stats=stats2,
    )
    assert stats2.get("hits", 0) >= 1
    assert r2["metrics"]["tool_call_seconds"]["seconds"] == pytest.approx(10.0)

    # Append new span -> automatic invalidation
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "response_item", "timestamp": "2026-11-29T00:00:30Z",
                             "payload": {"type": "function_call", "call_id": "t2", "name": "read_file"}}) + "\n")
        fh.write(json.dumps({"type": "response_item", "timestamp": "2026-11-29T00:00:40Z",
                             "payload": {"type": "function_call_output", "call_id": "t2"}}) + "\n")
    r3 = timing_mod.tong_hop(
        state, "2026-11-29T00:01:00Z", str(tdir), project_dir=str(tmp_path),
        cache="incremental", cache_stats={},
    )
    assert r3["metrics"]["tool_call_seconds"]["seconds"] == pytest.approx(25.0)
