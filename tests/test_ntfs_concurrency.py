"""V3 Stress & Live Transcript Verification: 8-process NTFS concurrency + real brain transcript."""
import importlib.util
import json
import multiprocessing
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
PLUGIN_DIR = WORKSPACE / "plugins" / "tdq-workflow-agy"
SCRIPTS_DIR = PLUGIN_DIR / "scripts"
HOOKS_DIR = WORKSPACE / "hooks" / "scripts"
REAL_SUBAGENT_TRANSCRIPT = Path(
    r"C:\Users\admin\.gemini\antigravity\brain\3b9ddf2b-58ed-4fbd-86f1-72cd99655459\.system_generated\logs\transcript.jsonl"
)


def _worker_observe(args):
    cwd_str, scripts_dir_str, worker_id, count = args
    sys.dont_write_bytecode = True
    if scripts_dir_str not in sys.path:
        sys.path.insert(0, scripts_dir_str)
    import tdq_state
    for idx in range(count):
        tdq_state.turn_log_append(
            cwd_str, "observe", session="stress-conv", event="stress", worker=worker_id, seq=idx
        )


def test_ntfs_8process_320_writes_zero_loss(tmp_path):
    root_scripts = WORKSPACE / "scripts"
    ctx = multiprocessing.get_context("spawn")
    tasks = [(str(tmp_path), str(root_scripts), w, 40) for w in range(8)]
    with ctx.Pool(processes=8) as pool:
        pool.map(_worker_observe, tasks)

    if str(root_scripts) not in sys.path:
        sys.path.insert(0, str(root_scripts))
    import tdq_state
    parsed = tdq_state.turn_log_read(str(tmp_path), session="stress-conv")
    assert len(parsed) == 320, f"Expected 320 rows, got {len(parsed)}"
    assert len({(r["worker"], r["seq"]) for r in parsed}) == 320


def test_real_antigravity_transcript_parsing():
    prev_bytecode = sys.dont_write_bytecode
    inserted = False
    sys.dont_write_bytecode = True
    try:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
            inserted = True
        spec = importlib.util.spec_from_file_location("_agy_plugin_tdq_transcript", SCRIPTS_DIR / "tdq_transcript.py")
        tdq_transcript = importlib.util.module_from_spec(spec)
        sys.modules["_agy_plugin_tdq_transcript"] = tdq_transcript
        spec.loader.exec_module(tdq_transcript)
    finally:
        if inserted and str(SCRIPTS_DIR) in sys.path:
            sys.path.remove(str(SCRIPTS_DIR))
        sys.dont_write_bytecode = prev_bytecode

    if REAL_SUBAGENT_TRANSCRIPT.is_file():
        content = REAL_SUBAGENT_TRANSCRIPT.read_bytes()
    else:
        rows = [
            {"step_index": 0, "type": "USER_INPUT", "created_at": "2026-11-13T10:00:00Z", "content": "Inspect codebase"},
            {
                "step_index": 1,
                "type": "PLANNER_RESPONSE",
                "created_at": "2026-11-13T10:00:05Z",
                "tool_calls": [{"id": "tc-1", "name": "run_command", "arguments": '"{\\"CommandLine\\": \\"py -3 --version\\"}"'}],
            },
        ]
        content = "\n".join(json.dumps(r) for r in rows).encode("utf-8") + b"\n"
    trace = tdq_transcript._parse_snapshot(content)
    assert len(trace) > 0
    hosts = {h for row in trace for h in row[0].get("_hosts", [])}
    caps = {c for row in trace for c in row[1].get("_capabilities", [])}
    assert "antigravity" in hosts
    assert "tool" in caps
    assert tdq_transcript._decode_double_json('{"CommandLine": "py -3 --version"}') == {"CommandLine": "py -3 --version"}
