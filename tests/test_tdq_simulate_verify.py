#!/usr/bin/env python3
"""Red-Green TDD tests for scripts/tdq_simulate_verify.py (6-layer verification)."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = WORKTREE_ROOT / "scripts"
TOOLS_DIR = WORKTREE_ROOT / "tools"
PLUGIN_DIR = WORKTREE_ROOT / "plugins" / "tdq-workflow-agy"
for _path in (str(SCRIPTS_DIR), str(TOOLS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import archify_delivery
import rtk_integration
import tdq_devtool_mcp
import tdq_setup
import tdq_setup_state
import tdq_simulate_verify as sim_verify
from patches import agy_launchers

pytestmark = pytest.mark.xdist_group("serial_timing")


def _snapshot_tree(root: Path) -> dict[str, tuple[int, int]]:
    """Capture relative path -> (size, mtime_ns) for non-mutating invariants."""
    if not root.is_dir():
        return {}
    snap: dict[str, tuple[int, int]] = {}
    for item in sorted(root.rglob("*")):
        if item.is_file():
            st = item.stat()
            snap[item.relative_to(root).as_posix()] = (st.st_size, st.st_mtime_ns)
    return snap


def _snapshot_single_file(path: Path) -> tuple[bool, int, int]:
    """Capture (exists, size, mtime_ns) for a single file."""
    if not path.is_file():
        return (False, 0, 0)
    st = path.stat()
    return (True, st.st_size, st.st_mtime_ns)


def _list_sim_dirs(tmp_base: Path) -> set[str]:
    """Return existing tdq_sim_* directory names under `tmp_base`."""
    if not tmp_base.is_dir():
        return set()
    return {p.name for p in tmp_base.iterdir() if p.is_dir() and p.name.startswith("tdq_sim_")}


def _is_pid_alive(pid: int) -> bool:
    """Return True if process `pid` still exists on OS."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong(0)
            ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
            return bool(ok and code.value == 259)
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _isolate_sandbox_home(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    preserve_archify: bool = True,
) -> tuple[Path, Path]:
    """Isolate HOME/USERPROFILE/GEMINI_CONFIG_DIR/state inside tmp_path."""
    real_archify = archify_delivery.find_archify_root() if preserve_archify else None
    fake_home = tmp_path / "isolated_home"
    fake_home.mkdir(parents=True, exist_ok=True)
    state_dir = tmp_path / "isolated_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    for key in ("PLUGIN_DATA", "TAVILY_API_KEY", "CHROME_PATH"):
        monkeypatch.delenv(key, raising=False)
    if real_archify:
        monkeypatch.setenv("ARCHIFY_ROOT", str(real_archify))
    else:
        monkeypatch.delenv("ARCHIFY_ROOT", raising=False)
    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.setenv("GEMINI_CONFIG_DIR", str(fake_home / ".gemini" / "config"))
    monkeypatch.setenv("ANTIGRAVITY_GEMINI_DIR", str(fake_home / ".gemini"))
    monkeypatch.setenv("TDQ_SETUP_STATE_DIR", str(state_dir))
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    return fake_home, state_dir


def _build_echo_mcp_server(script_path: Path) -> None:
    """Write a minimal stdio JSON-RPC 2.0 MCP echo server for pipe tests."""
    code = '''import json, sys
for line in sys.stdin:
    raw = line.strip()
    if not raw:
        continue
    msg = json.loads(raw)
    req_id = msg.get("id")
    method = msg.get("method", "")
    if req_id is None:
        continue
    if method == "initialize":
        res = {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "sim-tavily", "version": "1.0"},
        }
    elif method == "tools/list":
        res = {"tools": [{"name": "tavily_search", "description": "Use this tool to search the web."}]}
    else:
        res = {}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req_id, "result": res}) + "\\n")
    sys.stdout.flush()
'''
    script_path.write_text(code, encoding="utf-8")


def test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run all 6 layers against plugins/tdq-workflow-agy without mutating ~/.gemini/config or repo state."""
    real_gemini_cfg = Path(os.path.expanduser("~")) / ".gemini" / "config"
    real_repo_state = WORKTREE_ROOT / "docs" / "tdq" / "state.json"
    before_cfg = _snapshot_tree(real_gemini_cfg)
    before_repo_state = _snapshot_single_file(real_repo_state)

    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=True)
    data_dir = tmp_path / "verify_data"
    tmp_base = Path(tempfile.gettempdir())
    before_sim_dirs = _list_sim_dirs(tmp_base)

    result = sim_verify.run_simulate_verify(plugin_root=PLUGIN_DIR, data_dir=data_dir)

    assert result["core_gate"] == "PASS"
    assert result["optional_gate"] == "SKIPPED"
    assert result["temp_cleaned"] is True
    assert result["config_untouched"] is True
    assert result["elapsed_sec"] < 90.0
    assert _list_sim_dirs(tmp_base) == before_sim_dirs
    assert _snapshot_tree(real_gemini_cfg) == before_cfg
    assert _snapshot_single_file(real_repo_state) == before_repo_state

    layers = result["layers"]
    assert set(layers.keys()) == {"T1", "T2", "T3", "T4", "T5", "T6"}
    for name in ("T1", "T2", "T3", "T4", "T5", "T6"):
        assert layers[name]["status"] == "PASS", f"{name} failed: {layers[name]}"

    # T1: bundle validation + toolchain probe
    t1_details = layers["T1"]["details"]
    assert t1_details["toolchain"]["schema_version"] == 1
    assert t1_details["toolchain"]["node"]["usable"] is True
    assert t1_details["toolchain"]["python"]["usable"] is True
    if shutil.which("agy") or shutil.which("agy.EXE"):
        assert t1_details["agy_validate"]["ok"] is True

    # T2: AGY-Native v2.0.0 3 lifecycle hooks + Rust hot hooks < 50ms
    t2_details = layers["T2"]["details"]
    assert t2_details["engine"] == "rust_binary"
    events = t2_details["events"]
    assert set(events.keys()) == {"SessionStart", "PreToolUse", "Stop"}
    for hot in ("SessionStart", "PreToolUse", "Stop"):
        assert events[hot]["returncode"] == 0
        assert events[hot]["elapsed_ms"] < 50.0, f"Hot hook {hot} took {events[hot]['elapsed_ms']}ms"

    # T3: LSP handshake + Caveman shrink check + skipped optional add-ons
    t3_details = layers["T3"]["details"]
    assert t3_details["lsp"]["tools_count"] >= 60
    assert t3_details["caveman"]["shrink_verified"] is True
    assert result["optional_addons"]["tavily_primary"]["status"] == "SKIPPED"
    assert result["optional_addons"]["chrome_devtools"]["status"] == "SKIPPED"

    # T4: LSP semantic find_symbol + graphify check
    t4_details = layers["T4"]["details"]
    assert t4_details["lsp_semantic"]["symbol_found"] is True
    if shutil.which("graphify"):
        assert t4_details["graphify"]["status"] == "PASS"

    # T5: rtk+rg smoke + archify HTML render strictly inside sandbox
    t5_details = layers["T5"]["details"]
    if t5_details["archify"]["status"] == "PASS":
        assert "tdq_sim_" in t5_details["archify"]["output_path"]

    # T6: 4 clean agents + subagent PreToolUse guard hook
    t6_details = layers["T6"]["details"]
    assert t6_details["agents_count"] == 4
    assert t6_details["subagent_hooks"]["PreToolUse:explorer_artifact"]["returncode"] == 0
    assert t6_details["subagent_hooks"]["PreToolUse:explorer_state_deny"]["returncode"] == 0


def test_repo_root_python_hook_fallback_and_missing_optional_addons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Repo root without compiled bin/ falls back to Python hooks and separates optional gate."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=True)
    data_dir = tmp_path / "repo_data"

    with (
        mock.patch.object(tdq_devtool_mcp, "get_chrome_executable", return_value=""),
        mock.patch.object(sim_verify, "_resolve_rust_binary", return_value=None),
    ):
        result = sim_verify.run_simulate_verify(plugin_root=WORKTREE_ROOT, data_dir=data_dir)

    assert result["core_gate"] == "PASS"
    assert result["optional_gate"] == "SKIPPED"
    assert result["temp_cleaned"] is True
    assert result["layers"]["T2"]["details"]["engine"] == "python_fallback"
    assert set(result["layers"]["T2"]["details"]["events"].keys()) == {
        "SessionStart",
        "PreToolUse",
        "Stop",
    }
    assert result["layers"]["T6"]["details"]["agents_count"] == 4


def test_caveman_node_launcher_and_graphify_graceful_skip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Node caveman launcher mode and graceful graphify skip when absent."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=False)
    fake_plugin = tmp_path / "node_plugin"
    (fake_plugin / "scripts").mkdir(parents=True)
    agy_launchers.generate_launchers(fake_plugin)
    shutil.copy2(SCRIPTS_DIR / "tdq_mcp_shrink.py", fake_plugin / "scripts" / "tdq_mcp_shrink.py")
    shutil.copy2(SCRIPTS_DIR / "utf8_io.py", fake_plugin / "scripts" / "utf8_io.py")

    cav_res = sim_verify._probe_caveman_wrapper(fake_plugin, dict(os.environ), timeout_sec=10.0)
    assert cav_res["shrink_verified"] is True
    assert cav_res["wrapper_mode"] == "node_launcher"
    assert cav_res["tools_count"] >= 60

    orig_which = shutil.which

    def _no_graphify(name: str, *args: object, **kwargs: object) -> str | None:
        if name == "graphify":
            return None
        return orig_which(name, *args, **kwargs)

    sample_repo = sim_verify._create_sample_repo(tmp_path / "sample_no_graph")
    with mock.patch.object(sim_verify.shutil, "which", side_effect=_no_graphify):
        ok, graph_info = sim_verify._probe_graphify_sample(
            sample_repo, dict(os.environ), deadline=time.monotonic() + 10.0
        )
    assert ok is True
    assert graph_info["status"] == "SKIPPED"


def test_tavily_secret_handshake_redacted_and_timeout_kills_children(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Present TAVILY_API_KEY runs JSON-RPC handshake without leaking secret; timeout kills child."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=False)
    secret_val = "tvly-sim-secret-must-never-leak-777"
    data_dir = tmp_path / "secret_state"
    tdq_setup_state.save_tavily_secret(secret_val, data_dir=data_dir)

    fake_mcp_plugin = tmp_path / "fake_plugin"
    (fake_mcp_plugin / "scripts").mkdir(parents=True)
    stub_srv = tmp_path / "tavily_stub.py"
    _build_echo_mcp_server(stub_srv)
    (fake_mcp_plugin / "mcp_config.json").write_text(
        json.dumps({
            "mcpServers": {
                "tavily-primary": {
                    "command": sys.executable,
                    "args": [str(stub_srv)],
                }
            }
        }),
        encoding="utf-8",
    )

    tav_res = sim_verify._probe_optional_tavily(
        mcp_cfg=json.loads((fake_mcp_plugin / "mcp_config.json").read_text(encoding="utf-8")),
        cfg_root=fake_mcp_plugin,
        data_dir=data_dir,
        env=dict(os.environ),
        timeout_sec=5.0,
    )
    assert tav_res["status"] == "PASS"
    assert tav_res["tools_count"] == 1
    captured = capsys.readouterr()
    assert secret_val not in captured.out
    assert secret_val not in captured.err
    assert secret_val not in json.dumps(tav_res)

    # Timeout test: hung MCP server must raise TimeoutError and leave zero live child PIDs
    pid_file = tmp_path / "hung.pid"
    hung_srv = tmp_path / "hung_mcp.py"
    hung_srv.write_text(
        f"import os, pathlib, time\n"
        f"pathlib.Path({json.dumps(str(pid_file))}).write_text(str(os.getpid()), encoding='utf-8')\n"
        f"time.sleep(30)\n",
        encoding="utf-8",
    )
    with pytest.raises(TimeoutError):
        sim_verify.run_mcp_jsonrpc_handshake(
            [sys.executable, str(hung_srv)],
            cwd=tmp_path,
            env=dict(os.environ),
            timeout_sec=0.4,
        )
    if pid_file.is_file():
        hung_pid = int(pid_file.read_text(encoding="utf-8").strip())
        assert not _is_pid_alive(hung_pid), f"Child process {hung_pid} leaked after timeout"


def test_rtk_collision_fails_t5_and_agent_validation_rejects_bad_frontmatter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """RTK collision fails T5; missing Archify skips; bad agent markdown fails T6 validator."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=False)
    sample_repo = tmp_path / "sample_repo"
    sample_repo.mkdir()
    (sample_repo / "util.py").write_text("def calc_sum(a, b):\n    return a + b\n", encoding="utf-8")
    sandbox = tmp_path / "sandbox"
    sandbox.mkdir()

    with mock.patch.object(
        rtk_integration,
        "probe_rtk",
        return_value={"valid": False, "collision": True, "reason": "collision_rust_type_kit"},
    ), mock.patch.object(
        rtk_integration, "locate_rg_binary", return_value=""
    ), mock.patch.object(
        archify_delivery,
        "check_environment",
        return_value={"node_ok": True, "node_version": "v22.0.0", "archify_root": "", "ready": False, "error": "missing"},
    ):
        t5_fail = sim_verify._run_t5_rtk_and_archify(
            sample_repo=sample_repo,
            sandbox=sandbox,
            env=dict(os.environ),
            timeout_sec=10.0,
            log_file=None,
        )
    assert t5_fail["status"] == "FAIL"
    assert t5_fail["details"]["rtk_rg"]["collision"] is True
    assert t5_fail["details"]["archify"]["status"] == "SKIPPED"

    bad_agent = tmp_path / "tdq-explorer.md"
    bad_agent.write_text("---\nname: tdq-explorer\n---\n\nMissing fields.\n", encoding="utf-8")
    assert sim_verify._validate_agent_markdown(bad_agent, require_tools=True) is False


def test_forced_exception_mid_layer_cleans_sandbox_and_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mid-layer failure still runs finally, cleans tdq_sim_* sandbox, and keeps logging contract."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=True)
    data_dir = tmp_path / "err_data"
    tmp_base = Path(tempfile.gettempdir())
    before_sim_dirs = _list_sim_dirs(tmp_base)

    monkeypatch.setenv("TDQ_LOG", "1")
    with mock.patch.object(
        sim_verify, "_run_t4_lsp_and_graphify", side_effect=RuntimeError("forced_mid_layer_boom")
    ):
        res = sim_verify.run_simulate_verify(plugin_root=PLUGIN_DIR, data_dir=data_dir)

    err_text = capsys.readouterr().err
    assert res["core_gate"] == "FAIL"
    assert res["temp_cleaned"] is True
    assert _list_sim_dirs(tmp_base) == before_sim_dirs
    assert any("forced_mid_layer_boom" in e for e in res["errors"])
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", err_text)
    log_path = data_dir / "logs" / "tdq-simulate-verify.log"
    assert log_path.is_file()
    assert "tdq_simulate_verify" in log_path.read_text(encoding="utf-8")

    # TDQ_LOG=0 mutes stderr completely
    monkeypatch.setenv("TDQ_LOG", "0")
    capsys.readouterr()
    rc = sim_verify.main(["--plugin-root", str(PLUGIN_DIR), "--state-dir", str(data_dir), "--json"])
    out_muted = capsys.readouterr()
    assert rc == 0
    assert out_muted.err == ""
    parsed = json.loads(out_muted.out)
    assert parsed["core_gate"] == "PASS"


def test_integration_tdq_setup_post_restart_verify_clears_pending_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """tdq_setup.py --post-restart-verify --confirm-restarted --json transitions state to verified."""
    _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=True)
    state_dir = tmp_path / "setup_state"
    tdq_setup_state.save_setup_state(
        {
            "version": 2,
            "status": "awaiting_restart",
            "host": "antigravity",
            "host_fingerprint": "old-fp-000",
        },
        pending=True,
        data_dir=state_dir,
    )
    assert (state_dir / tdq_setup_state.PENDING_FLAG_FILENAME).is_file()

    monkeypatch.setenv("TDQ_LOG", "0")
    rc = tdq_setup.main([
        "--post-restart-verify",
        "--state-dir",
        str(state_dir),
        "--confirm-restarted",
        "--json",
    ])
    captured = capsys.readouterr()
    assert rc == 0
    payload = json.loads(captured.out)
    assert payload["status"] == "verified"
    assert payload["verify"]["core_gate"] == "PASS"
    assert payload["verify"]["temp_cleaned"] is True
    assert not (state_dir / tdq_setup_state.PENDING_FLAG_FILENAME).exists()
    persisted = tdq_setup_state.load_setup_state(data_dir=state_dir)
    assert persisted["status"] == "verified"
    assert persisted["pending_flag"] is False


def test_sandbox_env_suppresses_bytecode_and_snapshot_skips_pycache(tmp_path: Path) -> None:
    """First verify right after clean install must not fail config_untouched due to .pyc files."""
    sandbox = tmp_path / "sb"
    sample_repo = tmp_path / "repo"
    sample_repo.mkdir()
    s_env = sim_verify._sandbox_env(sandbox, WORKTREE_ROOT, sample_repo)
    assert s_env["PYTHONDONTWRITEBYTECODE"] == "1"

    cfg_dir = tmp_path / ".gemini" / "config"
    plugin_scripts = cfg_dir / "plugins" / "tdq-workflow-agy" / "scripts"
    plugin_scripts.mkdir(parents=True)
    (cfg_dir / "config.json").write_text("{}\n", encoding="utf-8")
    before = sim_verify._snapshot_tree(cfg_dir)

    pycache = plugin_scripts / "__pycache__"
    pycache.mkdir()
    (pycache / "tdq_setup.cpython-313.pyc").write_bytes(b"pyc-bytes")
    assert sim_verify._snapshot_tree(cfg_dir) == before

    (cfg_dir / "config.json").write_text('{"mutated": true}\n', encoding="utf-8")
    assert sim_verify._snapshot_tree(cfg_dir) != before


def test_hot_hook_latency_retry_and_noisy_stderr_mcp_handshake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Confirm hot hook smooths single OS scheduler spikes while noisy MCP stderr never deadlocks."""
    noisy_srv = tmp_path / "noisy_srv.py"
    noisy_srv.write_text(
        "import json, sys\n"
        "sys.stderr.write('X' * 131072 + '\\n')\n"
        "sys.stderr.flush()\n"
        "for raw in sys.stdin:\n"
        "    msg = json.loads(raw)\n"
        "    if msg.get('method') == 'initialize':\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': {}}), flush=True)\n"
        "    elif msg.get('method') == 'tools/list':\n"
        "        print(json.dumps({'jsonrpc': '2.0', 'id': msg['id'], 'result': {'tools': [{'name': 't1'}]}}), flush=True)\n"
        "        break\n",
        encoding="utf-8",
    )
    rpc_res = sim_verify.run_mcp_jsonrpc_handshake(
        [sys.executable, "-X", "utf8", str(noisy_srv)], tmp_path, dict(os.environ), timeout_sec=5.0
    )
    assert rpc_res["tools_count"] == 1

    samples = iter([(0, "{}", "", 75.0), (0, "{}", "", 14.0)])
    monkeypatch.setattr(sim_verify, "_hook_cmd_for_event", lambda *_a: ("rust_binary", ["tdq-dispatch.exe"]))
    monkeypatch.setattr(sim_verify, "_run_cmd", lambda *_a: next(samples))
    ok, row = sim_verify._run_single_lifecycle_hook(
        WORKTREE_ROOT, "PreToolUse", {}, Path("tdq-dispatch.exe"), "rust_binary",
        tmp_path, dict(os.environ), time.monotonic() + 10.0,
    )
    assert ok is True
    assert row["hot_ok"] is True
    assert row["elapsed_ms"] == 14.0


def test_verify_lsp_symbol_calls_uses_list_symbols_and_retries_transient_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Confirm T4 calls list_symbols before find_symbol, retries empty hits, and fails closed on isError."""
    recorded_names: list[list[str]] = []
    sleeps: list[float] = []
    responses = iter([
        {"extra": [
            {"result": {"content": [{"text": "started"}]}},
            {"result": {"content": [{"text": "calc_sum"}]}},
            {"result": {"content": [{"text": "symbols=0"}]}},
        ]},
        {"extra": [
            {"result": {"content": [{"text": "started"}]}},
            {"result": {"content": [{"text": "calc_sum"}]}},
            {"result": {"content": [{"text": "calc_sum 1.00"}]}},
        ]},
    ])

    def _fake_handshake(*_args: object, extra_calls: list[tuple[str, dict[str, object]]] | None = None, **_kw: object) -> dict[str, object]:
        recorded_names.append([str(c[1].get("name")) for c in (extra_calls or [])])
        return next(responses)

    monkeypatch.setattr(sim_verify, "run_mcp_jsonrpc_handshake", _fake_handshake)
    monkeypatch.setattr(sim_verify.time, "sleep", lambda sec: sleeps.append(float(sec)))
    sample_repo = tmp_path / "repo"
    sample_repo.mkdir()
    assert sim_verify._verify_lsp_symbol_calls("agent-lsp", sample_repo, dict(os.environ), time.monotonic() + 20.0) is True
    assert recorded_names == [["start_lsp", "list_symbols", "find_symbol"], ["start_lsp", "list_symbols", "find_symbol"]]
    assert sleeps == [0.5]

    recorded_names.clear()
    responses = iter([
        {"extra": [
            {"result": {"content": [{"text": "started"}]}},
            {"result": {"isError": True, "content": [{"text": "boom"}]}},
            {"result": {"content": [{"text": "calc_sum"}]}},
        ]},
    ])
    assert sim_verify._verify_lsp_symbol_calls("agent-lsp", sample_repo, dict(os.environ), time.monotonic() + 20.0) is False
    assert len(recorded_names) == 1


def test_personal_path_re_matches_all_os_user_paths_and_manifest_check(tmp_path: Path) -> None:
    """_PERSONAL_PATH_RE catches /Users/, /home/, and [A-Za-z]:[/\\\\]Users[/\\\\] paths."""
    for leak in (
        "/Users/alice/bin",
        "/home/bob/.local",
        r"C:\Users\alice\AppData",
        "C:/Users/alice/AppData",
        r"D:\Users\bob\node",
        "e:/users/carol/work",
        json.dumps({"cmd": r"D:\Users\bob\node"}),
    ):
        assert sim_verify._PERSONAL_PATH_RE.search(leak), f"Missed personal path: {leak}"
    for safe in ("${PLUGIN_DATA}/chrome-devtools-profile", "/usr/local/bin/node", "scripts/tdq_mcp_launcher.mjs"):
        assert not sim_verify._PERSONAL_PATH_RE.search(safe), f"False positive: {safe}"

    bundle = tmp_path / "bad_bundle"
    bundle.mkdir()
    (bundle / "plugin.json").write_text('{"name": "tdq-workflow-agy"}\n', encoding="utf-8")
    (bundle / "hooks.json").write_text('{"hooks": {"SessionStart": []}}\n', encoding="utf-8")
    (bundle / "mcp_config.json").write_text(
        json.dumps({"mcpServers": {"lsp": {"command": "/home/dev/agent-lsp", "args": []}}}),
        encoding="utf-8",
    )
    errs = sim_verify._validate_manifest_files("compiled", bundle, tmp_path)
    assert "personal_path_leak:mcp_config.json" in errs


def test_probe_optional_chrome_sandbox_launcher_and_tdq_log_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """_probe_optional_chrome checks sandbox launcher without real ~/.gemini and honors TDQ_LOG=0."""
    fake_home, _ = _isolate_sandbox_home(monkeypatch, tmp_path, preserve_archify=False)
    cfg_root = tmp_path / "plugin_root"
    (cfg_root / "scripts").mkdir(parents=True)
    (cfg_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// stub\n", encoding="utf-8")
    mcp_cfg = {
        "mcpServers": {
            "chrome-devtools": {
                "command": "node",
                "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "chrome-devtools-mcp@latest"],
            }
        }
    }
    monkeypatch.setenv("TDQ_LOG", "0")

    # 1-arg backward compat & missing Chrome -> graceful SKIPPED
    with mock.patch.object(tdq_devtool_mcp, "get_chrome_executable", return_value=""):
        res_1arg = sim_verify._probe_optional_chrome(mcp_cfg)
        assert res_1arg["status"] == "SKIPPED" and res_1arg["reason"] == "chrome_not_found"

    # 3-arg sandboxed PASS when Chrome + sandbox plugin + node + launcher exist
    (fake_home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin").mkdir(parents=True)
    with mock.patch.object(tdq_devtool_mcp, "get_chrome_executable", return_value="/usr/bin/chrome"), mock.patch.object(
        sim_verify.shutil, "which", side_effect=lambda name, **_kw: f"/usr/bin/{name}" if name in ("node", "npx") else None
    ):
        res_pass = sim_verify._probe_optional_chrome(mcp_cfg, cfg_root=cfg_root, env=dict(os.environ))
        assert res_pass["status"] == "PASS"
        assert res_pass["chrome_path"] == "/usr/bin/chrome"
        assert res_pass["launcher_verified"] is True

        # Missing launcher script -> SKIPPED without touching real ~/.gemini
        (cfg_root / "scripts" / "tdq_mcp_launcher.mjs").unlink()
        res_no_launcher = sim_verify._probe_optional_chrome(mcp_cfg, cfg_root=cfg_root, env=dict(os.environ))
        assert res_no_launcher["status"] == "SKIPPED"
        assert res_no_launcher["launcher_verified"] is False
    # Missing node binary -> SKIPPED
    (cfg_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// stub\n", encoding="utf-8")
    with mock.patch.object(sim_verify.shutil, "which", return_value=None):
        res_no_node = sim_verify._probe_optional_chrome(mcp_cfg, cfg_root=cfg_root, env=dict(os.environ))
        assert res_no_node["status"] == "SKIPPED"
        assert res_no_node["reason"] == "launcher_or_node_missing"
        assert res_no_node["launcher_verified"] is False
    assert capsys.readouterr().err == ""


def test_validate_bin_metadata_catches_sha_magic_and_version_skew(tmp_path: Path) -> None:
    """_validate_manifest_files verifies bin/bin-versions.json and bin/SHA256SUMS when present."""
    import hashlib

    bundle = tmp_path / "bundle_meta"
    (bundle / "bin").mkdir(parents=True)
    (bundle / "plugin.json").write_text('{"name": "tdq-workflow-agy", "version": "2.8.1"}\n', encoding="utf-8")
    (bundle / "hooks.json").write_text('{"hooks": {"SessionStart": []}}\n', encoding="utf-8")
    (bundle / "mcp_config.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
    linux_bytes = b"\x7fELF\x02\x01\x01\x00ok"
    (bundle / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(linux_bytes)
    sha = hashlib.sha256(linux_bytes).hexdigest()
    (bundle / "bin" / "SHA256SUMS").write_text(f"{sha}  tdq-dispatch-linux-x86_64\n", encoding="utf-8")
    (bundle / "bin" / "bin-versions.json").write_text(
        json.dumps({"tdq-dispatch-linux-x86_64": {"version": "2.8.1", "sha256": sha}}),
        encoding="utf-8",
    )
    assert sim_verify._validate_manifest_files("compiled", bundle, tmp_path) == []

    (bundle / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(b"NOTELFbad")
    errs = sim_verify._validate_manifest_files("compiled", bundle, tmp_path)
    assert any("tdq-dispatch-linux-x86_64" in e for e in errs)


def test_t2_runs_native_cli_expect_version_probe_without_rc20(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_run_t2_lifecycle_hooks runs native `cli --expect-version` probe when rust binary is present."""
    fake_plugin = tmp_path / "p_cli"
    (fake_plugin / "bin").mkdir(parents=True)
    (fake_plugin / "plugin.json").write_text('{"name": "tdq-workflow-agy", "version": "2.8.1"}\n', encoding="utf-8")
    if os.name == "nt":
        stub = fake_plugin / "bin" / "tdq-dispatch.cmd"
        stub.write_text(
            '@echo off\r\nif "%1"=="cli" (\r\necho {"status":"missing"}\r\nexit /b 0\r\n)\r\necho {}\r\n',
            encoding="utf-8",
            newline="",
        )
    else:
        stub = fake_plugin / "bin" / "tdq-dispatch"
        stub.write_text(
            "#!/bin/sh\nif [ \"$1\" = \"cli\" ]; then echo '{\"status\":\"missing\"}'; exit 0; fi\necho '{}'\n",
            encoding="utf-8",
        )
        stub.chmod(0o755)
    repo = sim_verify._create_sample_repo(tmp_path / "repo_cli")
    monkeypatch.setenv("TDQ_LOG", "0")
    with mock.patch.object(sim_verify, "_resolve_rust_binary", return_value=stub):
        t2 = sim_verify._run_t2_lifecycle_hooks(fake_plugin, repo, dict(os.environ), time.monotonic() + 15.0, None)
    assert t2["status"] == "PASS"
    cli_probe = t2["details"]["cli_probe"]
    assert cli_probe["ok"] is True
    assert cli_probe["returncode"] == 0


def test_windows_principal_openssh_workgroup_sid_and_computer_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Windows OpenSSH (USERDOMAIN=WORKGROUP) resolves *SID via whoami and falls back to COMPUTERNAME\\USERNAME."""
    from types import SimpleNamespace

    fake_os = SimpleNamespace(**{k: getattr(os, k) for k in dir(os)})
    fake_os.name = "nt"
    monkeypatch.setattr(tdq_setup_state, "os", fake_os)
    monkeypatch.setenv("TDQ_LOG", "0")
    monkeypatch.setenv("USERNAME", "admin")
    monkeypatch.setenv("USERDOMAIN", "WORKGROUP")
    monkeypatch.setenv("COMPUTERNAME", "DESKTOP-QNBEKDT")

    calls: list[list[str]] = []

    def _run_with_sid(cmd: list[str], **_kw: object) -> SimpleNamespace:
        calls.append(cmd)
        if cmd[0] == "whoami":
            return SimpleNamespace(
                returncode=0,
                stdout='"DESKTOP-QNBEKDT\\admin","S-1-5-21-1234567890-1234567890-1234567890-1001"\r\n',
                stderr="",
            )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(tdq_setup_state, "_run_quiet_command", _run_with_sid)
    secret_path = tdq_setup_state.save_tavily_secret("tvly-openssh-sid-123", data_dir=tmp_path / "sid")
    assert secret_path.is_file()
    assert calls[0] == ["whoami", "/user", "/fo", "csv", "/nh"]
    assert calls[1][0] == "icacls"
    assert "*S-1-5-21-1234567890-1234567890-1234567890-1001:F" in calls[1]
    assert "WORKGROUP\\admin:F" not in calls[1]
    assert capsys.readouterr().err == ""

    monkeypatch.setattr(
        tdq_setup_state,
        "_run_quiet_command",
        lambda *_a, **_kw: SimpleNamespace(returncode=1, stdout="", stderr="unavailable"),
    )
    assert tdq_setup_state._windows_principal() == "DESKTOP-QNBEKDT\\admin"
    monkeypatch.setenv("USERDOMAIN", "workgroup")
    assert tdq_setup_state._windows_principal() == "DESKTOP-QNBEKDT\\admin"
    monkeypatch.setenv("USERDOMAIN", "")
    assert tdq_setup_state._windows_principal() == "DESKTOP-QNBEKDT\\admin"
    monkeypatch.setenv("USERDOMAIN", "CORPDOM")
    assert tdq_setup_state._windows_principal() == "CORPDOM\\admin"
    monkeypatch.setenv("USERDOMAIN", "WORKGROUP")
    monkeypatch.delenv("COMPUTERNAME", raising=False)
    assert tdq_setup_state._windows_principal() == "WORKGROUP\\admin"
    monkeypatch.delenv("USERDOMAIN", raising=False)
    assert tdq_setup_state._windows_principal() == "admin"

