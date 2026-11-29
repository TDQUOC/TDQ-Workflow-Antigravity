#!/usr/bin/env python3
"""Benchmark TDQ-Workflow hook, MCP/Caveman, RTK, Archify, and gate latencies.

Measures reproducible micro-latencies in an isolated tempfile sandbox without
modifying repository state, and decomposes macro timing history from
`docs/tdq/timing.jsonl` and `docs/tdq/.tdq-test.jsonl`.

Env:
    TDQ_LOG=0   Disable ISO-8601 stderr progress logs (0 bytes on stderr).
"""

from __future__ import annotations

import argparse
from datetime import datetime
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from typing import Any

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)


def _configure_utf8_stdio() -> None:
    """Reconfigure stdout and stderr to UTF-8 on Windows without failing."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except (OSError, ValueError):
                pass


def _log_enabled() -> bool:
    """Return True unless TDQ_LOG=0 silences stderr logging."""
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message: str) -> None:
    """Emit one ISO-8601 timestamped line to stderr when logging is enabled."""
    if not _log_enabled():
        return
    stamp = datetime.now().astimezone().isoformat(timespec="seconds")
    sys.stderr.write(f"[{stamp}] bench_latency: {message}\n")
    sys.stderr.flush()


def _percentile(sorted_vals: list[float], ratio: float) -> float:
    """Compute linear-interpolated percentile from a non-empty sorted list."""
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = ratio * (len(sorted_vals) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


def summarize_samples(samples: list[float]) -> dict[str, Any]:
    """Summarize latency samples in ms; raise ValueError on empty or invalid input."""
    if not samples:
        raise ValueError("samples must not be empty")
    cleaned: list[float] = []
    for raw in samples:
        if isinstance(raw, bool):
            raise ValueError("samples must contain finite numbers, not bool")
        val = float(raw)
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"sample must be finite and non-negative, got {raw!r}")
        cleaned.append(val)
    ordered = sorted(cleaned)
    return {
        "count": len(ordered),
        "min_ms": round(ordered[0], 3),
        "median_ms": round(statistics.median(ordered), 3),
        "mean_ms": round(statistics.fmean(ordered), 3),
        "p95_ms": round(_percentile(ordered, 0.95), 3),
        "max_ms": round(ordered[-1], 3),
    }


def _subprocess_kwargs(
    cwd: Path | str | None, env: dict[str, str] | None, stdin_text: str | None
) -> dict[str, Any]:
    """Build deterministic subprocess.run keyword arguments."""
    kw: dict[str, Any] = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "check": False,
    }
    if cwd is not None:
        kw["cwd"] = str(cwd)
    if env is not None:
        kw["env"] = env
    if stdin_text is None:
        kw["stdin"] = subprocess.DEVNULL
    else:
        kw["input"] = stdin_text
    if os.name == "nt":
        kw["creationflags"] = CREATE_NO_WINDOW
    return kw


def measure_subprocess(
    cmd: list[str],
    *,
    runs: int = 5,
    warmup: int = 1,
    cwd: Path | str | None = None,
    env: dict[str, str] | None = None,
    stdin_text: str | None = None,
    timeout: float = 30.0,
) -> dict[str, Any]:
    """Execute `cmd` `warmup + runs` times and return latency stats in ms."""
    if runs < 1:
        raise ValueError("runs must be >= 1")
    if warmup < 0:
        raise ValueError("warmup must be >= 0")
    kw = _subprocess_kwargs(cwd, env, stdin_text)
    for _ in range(warmup):
        subprocess.run(cmd, timeout=timeout, **kw)
    raw_ms: list[float] = []
    codes: set[int] = set()
    last_out, last_err = 0, 0
    for _ in range(runs):
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, timeout=timeout, **kw)
        elapsed = (time.perf_counter() - t0) * 1000.0
        raw_ms.append(elapsed)
        codes.add(int(proc.returncode))
        last_out = len((proc.stdout or "").encode("utf-8", errors="replace"))
        last_err = len((proc.stderr or "").encode("utf-8", errors="replace"))
    stats = summarize_samples(raw_ms)
    return {
        **stats,
        "samples": len(raw_ms),
        "samples_ms": [round(val, 3) for val in raw_ms],
        "returncodes": sorted(codes),
        "last_stdout_bytes": last_out,
        "last_stderr_bytes": last_err,
    }


def _find_repo_root(start: Path | None = None) -> Path:
    """Resolve repository root containing `.git`."""
    cur = (start or Path(__file__)).resolve()
    for parent in (cur, *cur.parents):
        if (parent / ".git").exists():
            return parent
    return Path.cwd().resolve()


def _resolve_tools(repo_root: Path) -> dict[str, Any]:
    """Locate binaries and launchers present on this workspace and host."""
    plugin_root = repo_root / "plugins" / "tdq-workflow-agy"
    exe_name = "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
    dispatch_bin = plugin_root / "bin" / exe_name
    if not dispatch_bin.is_file():
        dispatch_bin = repo_root / "bin" / exe_name
    return {
        "python": sys.executable,
        "node": shutil.which("node"),
        "rtk": shutil.which("rtk"),
        "graphify": shutil.which("graphify"),
        "plugin_root": str(plugin_root),
        "tdq_dispatch": str(dispatch_bin) if dispatch_bin.is_file() else None,
        "dispatch_py": str(plugin_root / "hooks" / "scripts" / "dispatch.py"),
        "hook_launcher": str(plugin_root / "scripts" / "tdq_hook_launcher.mjs"),
        "mcp_launcher": str(plugin_root / "scripts" / "tdq_mcp_launcher.mjs"),
    }


def _write_sandbox_docs(tmp_ws: Path, prompt_sha: str) -> None:
    """Create minimal state, turn-meta, plan, and note files in sandbox."""
    tdq_dir = tmp_ws / "docs" / "tdq"
    for sub in (".tdq-runtime", "plan", "team", "notes"):
        (tdq_dir / sub).mkdir(parents=True, exist_ok=True)
    state = {
        "schema_version": 6,
        "active_request": "bench-req",
        "lane": "full",
        "phase": "implement",
        "work_kind": "build",
        "nhanh_goc": "dev",
        "plan_file": "docs/tdq/plan/bench-req.md",
    }
    state_path = tdq_dir / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    meta = {
        "last_user_sig": f"prompt:{prompt_sha}",
        "prompt_sha": prompt_sha,
        "turn_closed": False,
        "pending_gates": [],
        "git_grants": [],
    }
    for sid in ("bench-sid", "bench-mid-sid"):
        meta_path = tdq_dir / ".tdq-runtime" / f"turn-meta-{sid}.json"
        meta_path.write_text(json.dumps(meta), encoding="utf-8")
        (tdq_dir / ".tdq-runtime" / f"turns-{sid}.jsonl").write_text(
            json.dumps({"kind": "turn", "sid": sid}) + "\n", encoding="utf-8"
        )
        now = time.time() + 2.0
        os.utime(meta_path, (now, now))
    (tdq_dir / "plan" / "bench-req.md").write_text(
        "# Bench Plan\n\n- [x] **T1.1** Done\n- [ ] **T1.2** Next\n"
        "  - Chạm: `foo.py`\n  - Cần: `Không`\n",
        encoding="utf-8",
    )
    (tdq_dir / "notes" / "bench-note.md").write_text("# Note\n\nSandbox note.\n", encoding="utf-8")


def _write_mock_mcp(tmp_ws: Path) -> Path:
    """Write a minimal stdio JSON-RPC server replying to tools/list and exiting."""
    mock_path = tmp_ws / "mock_mcp.mjs"
    code = (
        'import readline from "node:readline";\n'
        "const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n"
        'rl.on("line", (line) => {\n'
        "  if (!line.trim()) return;\n"
        "  const req = JSON.parse(line);\n"
        '  if (req.method === "tools/list") {\n'
        "    const resp = {\n"
        '      jsonrpc: "2.0", id: req.id,\n'
        "      result: { tools: [{\n"
        '        name: "sample_tool",\n'
        '        description: "Use this tool to inspect data (e.g. demo). Never skip checks.",\n'
        '        inputSchema: { $schema: "https://json-schema.org/draft/2020-12/schema",\n'
        '          title: "SampleInput", type: "object",\n'
        '          properties: { q: { type: "string", description: "Please simply pass query." } } }\n'
        "      }] }\n"
        "    };\n"
        '    process.stdout.write(JSON.stringify(resp) + "\\n");\n'
        "  }\n"
        "});\n"
        'rl.on("close", () => process.exit(0));\n'
    )
    mock_path.write_text(code, encoding="utf-8")
    return mock_path


def _create_sandbox(tmp_root: Path, repo_root: Path) -> dict[str, Any]:
    """Create isolated workspace and home directories inside `tmp_root`."""
    import hashlib

    tmp_ws = tmp_root / "ws"
    tmp_home = tmp_root / "home"
    (tmp_ws / ".git").mkdir(parents=True, exist_ok=True)
    for sub in (".tdq", ".gemini", ".local/bin", "setup_state"):
        (tmp_home / sub).mkdir(parents=True, exist_ok=True)
    (tmp_ws / "foo.py").write_text("x = 1\n", encoding="utf-8")
    prompt_text = "continue bench"
    prompt_sha = hashlib.sha256(prompt_text.encode("utf-8")).hexdigest()[:16]
    _write_sandbox_docs(tmp_ws, prompt_sha)
    assign_env = dict(os.environ, TDQ_PROJECT_DIR=str(tmp_ws), TDQ_LOG="0")
    subprocess.run(
        [sys.executable, "-X", "utf8", str(repo_root / "scripts" / "tdq_team.py"), "assign"],
        cwd=str(tmp_ws),
        env=assign_env,
        capture_output=True,
        check=False,
    )
    mock_mcp = _write_mock_mcp(tmp_ws)
    return {
        "ws": tmp_ws,
        "home": tmp_home,
        "mock_mcp": mock_mcp,
        "prompt_text": prompt_text,
        "ws_uri": tmp_ws.resolve().as_uri(),
    }


def _sandbox_env(sandbox: dict[str, Any], tools: dict[str, Any], extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build isolated environment pointing state/config/RTK DB into tempfile."""
    env = dict(os.environ)
    home = str(sandbox["home"])
    ws = str(sandbox["ws"])
    env.update({
        "HOME": home,
        "USERPROFILE": home,
        "PLUGIN_ROOT": str(tools["plugin_root"]),
        "TDQ_PROJECT_DIR": ws,
        "TDQ_HOST": "agy",
        "TDQ_KHOI_TAO_NEN": "0",
        "TDQ_KHONG_CHAM_MAY": "1",
        "TDQ_SETUP_STATE_DIR": str(sandbox["home"] / "setup_state"),
        "TDQ_CAVEMAN_CONFIG": str(sandbox["home"] / ".tdq" / "caveman.json"),
        "RTK_DB_PATH": str(sandbox["home"] / "rtk_history.db"),
        "RTK_SUPPRESS_HOOK_WARNING": "1",
    })
    if tools.get("rtk"):
        env["TDQ_RTK_BIN"] = str(tools["rtk"])
    if extra:
        env.update(extra)
    return env


def _hook_payloads(sandbox: dict[str, Any]) -> dict[str, str]:
    """Build JSON stdin payloads for hook latency measurements."""
    ws = sandbox["ws"]
    uri = sandbox["ws_uri"]
    return {
        "read": json.dumps({"conversation_id": "bench-sid", "toolName": "read_file",
                            "toolInput": {"path": str(ws / "foo.py")}, "workspacePaths": [uri]}),
        "echo": json.dumps({"conversation_id": "bench-sid", "toolName": "run_command",
                            "toolInput": {"CommandLine": "echo ok"}, "workspacePaths": [uri]}),
        "git": json.dumps({"conversation_id": "bench-sid", "toolName": "run_command",
                           "toolInput": {"CommandLine": "git status"}, "workspacePaths": [uri]}),
        "ask": json.dumps({"conversation_id": "bench-sid", "toolName": "ask_question",
                           "toolInput": {"questions": [{"question": "Approve spec?", "options": ["duyệt spec", "Edit"]}]},
                           "response": "duyệt spec", "workspacePaths": [uri]}),
        "sess": json.dumps({"conversation_id": "bench-sid", "workspacePaths": [uri]}),
        "pre_mid": json.dumps({"conversation_id": "bench-mid-sid", "lastUserInput": sandbox["prompt_text"],
                               "workspacePaths": [uri]}),
        "pre_new": json.dumps({"conversation_id": "bench-new-sid", "lastUserInput": "new user prompt",
                               "source": "resume", "workspacePaths": [uri]}),
    }


def _hook_specs(sandbox: dict[str, Any], tools: dict[str, Any]) -> list[dict[str, Any]]:
    """Build benchmark specs for Rust, Node-launcher, and Python hook paths."""
    env_base = _sandbox_env(sandbox, tools)
    env_no_rtk = _sandbox_env(sandbox, tools, {"TDQ_RTK": "0"})
    ws = sandbox["ws"]
    pay = _hook_payloads(sandbox)
    rust = tools["tdq_dispatch"]
    def rust_row(name: str, desc: str, event: str, key: str, env: dict[str, str] = env_base) -> dict[str, Any]:
        return {"name": name, "category": "hooks", "description": desc,
                "cmd": [rust, "--event", event] if rust else None, "cwd": ws, "env": env, "stdin": pay[key]}
    return [
        rust_row("hook_rust_session_start", "tdq-dispatch SessionStart (delegates to Python session_start.py)", "SessionStart", "sess"),
        rust_row("hook_rust_pre_inv_new_turn", "tdq-dispatch PreInvocation new turn (delegates to Python prompt_context.py)", "PreInvocation", "pre_new"),
        rust_row("hook_rust_pre_inv_mid_turn", "tdq-dispatch PreInvocation mid-turn (pure Rust fast path)", "PreInvocation", "pre_mid"),
        rust_row("hook_rust_pretool_read", "tdq-dispatch PreToolUse read_file (pure Rust hot path)", "PreToolUse", "read"),
        rust_row("hook_rust_pretool_bash_builtin", "tdq-dispatch PreToolUse run_command 'echo ok' (no RTK spawn)", "PreToolUse", "echo"),
        rust_row("hook_rust_pretool_bash_rtk", "tdq-dispatch PreToolUse run_command 'git status' (spawns rtk rewrite)", "PreToolUse", "git"),
        rust_row("hook_rust_pretool_bash_rtk_off", "tdq-dispatch PreToolUse run_command 'git status' with TDQ_RTK=0", "PreToolUse", "git", env_no_rtk),
        rust_row("hook_rust_posttool_ask_ui", "tdq-dispatch PostToolUse ask_question UI bridge (pure Rust)", "PostToolUse", "ask"),
        {"name": "hook_node_launcher_pretool_read", "category": "hooks",
         "description": "node tdq_hook_launcher.mjs -> tdq-dispatch PreToolUse read_file",
         "cmd": [tools["node"], tools["hook_launcher"], "--event", "PreToolUse"] if tools["node"] else None,
         "cwd": ws, "env": env_base, "stdin": pay["read"]},
        {"name": "hook_python_dispatch_pretool_read", "category": "hooks",
         "description": "Python fallback dispatch.py --event PreToolUse read_file",
         "cmd": [tools["python"], "-X", "utf8", tools["dispatch_py"], "--event", "PreToolUse"],
         "cwd": ws, "env": env_base, "stdin": pay["read"]},
    ]


def _mcp_and_rtk_specs(repo_root: Path, sandbox: dict[str, Any], tools: dict[str, Any]) -> list[dict[str, Any]]:
    """Build benchmark specs for MCP launcher/Caveman proxy and RTK overhead."""
    env_base = _sandbox_env(sandbox, tools)
    node = tools["node"]
    rtk = tools["rtk"]
    rpc_req = '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'
    mock_js = str(sandbox["mock_mcp"])
    env_lsp = _sandbox_env(sandbox, tools, {"TDQ_MCP_OVERRIDE_CMD": node or ""})
    return [
        {"name": "mcp_mock_direct", "category": "mcp_caveman",
         "description": "Direct Node stdio mock MCP tools/list baseline",
         "cmd": [node, mock_js] if node else None,
         "cwd": sandbox["ws"], "env": env_base, "stdin": rpc_req},
        {"name": "mcp_launcher_raw_lsp", "category": "mcp_caveman",
         "description": "tdq_mcp_launcher.mjs raw mode without Caveman proxy",
         "cmd": [node, tools["mcp_launcher"], "lsp", mock_js] if node else None,
         "cwd": sandbox["ws"], "env": env_lsp, "stdin": rpc_req},
        {"name": "mcp_launcher_caveman", "category": "mcp_caveman",
         "description": "tdq_mcp_launcher.mjs caveman -> Python tdq_mcp_shrink.py -> mock MCP",
         "cmd": [node, tools["mcp_launcher"], "caveman", "--", node, mock_js] if node else None,
         "cwd": sandbox["ws"], "env": env_base, "stdin": rpc_req},
        {"name": "rtk_version", "category": "rtk",
         "description": "rtk --version process startup check",
         "cmd": [rtk, "--version"] if rtk else None,
         "cwd": sandbox["ws"], "env": env_base, "stdin": None},
        {"name": "rtk_rewrite_git_status", "category": "rtk",
         "description": "rtk rewrite -- git status (invoked by PreToolUse per candidate cmd)",
         "cmd": [rtk, "rewrite", "--", "git status"] if rtk else None,
         "cwd": repo_root, "env": env_base, "stdin": None},
        {"name": "git_status_direct", "category": "rtk",
         "description": "Direct git status --short on repo (control)",
         "cmd": ["git", "status", "--short"],
         "cwd": repo_root, "env": env_base, "stdin": None},
        {"name": "rtk_exec_git_status", "category": "rtk",
         "description": "rtk git status --short with isolated RTK_DB_PATH",
         "cmd": [rtk, "git", "status", "--short"] if rtk else None,
         "cwd": repo_root, "env": env_base, "stdin": None},
    ]


def _archify_and_gate_specs(repo_root: Path, sandbox: dict[str, Any], tools: dict[str, Any]) -> list[dict[str, Any]]:
    """Build benchmark specs for Archify, Graphify, doc_lint, meta_gate, team, and finish."""
    py = tools["python"]
    env_repo = dict(os.environ)
    env_repo["TDQ_LOG"] = "0"
    env_sb = _sandbox_env(sandbox, tools)
    rep_md = "docs/tdq/reports/2026-11-29-1026-bumpver-release-push.md"
    rep_man = "docs/tdq/reports/2026-11-29-1026-bumpver-release-push.manifest.json"
    spec_md = "docs/tdq/spec/2026-11-29-1210-loi-duyet-ui-va-cham.md"
    specs: list[dict[str, Any]] = [
        {"name": "archify_status_master", "category": "archify_graphify",
         "description": "tdq_archify.py status (master manifest: 50 source_paths, 261 source_files)",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_archify.py"), "status", "--project", str(repo_root)],
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "archify_verify_report", "category": "archify_graphify",
         "description": "tdq_archify.py verify (report manifest: 1,113 explicit source_paths hashed in Python)",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_archify.py"), "verify",
                 "--document", rep_md, "--manifest", rep_man, "--project", str(repo_root)],
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "archify_rust_cli_hash", "category": "archify_graphify",
         "description": "tdq-dispatch cli archify-hash --project . --json (Rust full-repo SHA-256)",
         "cmd": [tools["tdq_dispatch"], "cli", "archify-hash", "--project", str(repo_root), "--json"] if tools["tdq_dispatch"] else None,
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "graphify_query_readonly", "category": "archify_graphify",
         "description": "graphify query over 14.98 MB graphify-out/graph.json (read-only)",
         "cmd": [tools["graphify"], "query", "SessionStart", "--graph", str(repo_root / "graphify-out" / "graph.json")] if tools["graphify"] else None,
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "doc_lint_spec", "category": "gates_bookkeeping",
         "description": "doc_lint.py on 1 active spec file",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "doc_lint.py"), spec_md],
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "tdq_meta_gate_spec", "category": "gates_bookkeeping",
         "description": "tdq_meta_gate.py --files on 1 spec file",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_meta_gate.py"), "--repo", str(repo_root), "--files", spec_md],
         "cwd": repo_root, "env": env_repo, "stdin": None},
        {"name": "tdq_team_wave_sandbox", "category": "gates_bookkeeping",
         "description": "tdq_team.py wave on isolated sandbox state/team map",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_team.py"), "wave"],
         "cwd": sandbox["ws"], "env": env_sb, "stdin": None},
        {"name": "tdq_finish_sandbox_turn", "category": "gates_bookkeeping",
         "description": "tdq_finish.py --files docs/tdq/notes/bench-note.md on isolated sandbox",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_finish.py"),
                 "--files", "docs/tdq/notes/bench-note.md", "--log", "bench"],
         "cwd": sandbox["ws"], "env": env_sb, "stdin": None},
        {"name": "tdq_timing_show_json", "category": "gates_bookkeeping",
         "description": "tdq_timing.py show --json on repo (post-0.109.0 mtime optimization)",
         "cmd": [py, "-X", "utf8", str(repo_root / "scripts" / "tdq_timing.py"), "show", "--json"],
         "cwd": repo_root, "env": env_repo, "stdin": None},
    ]
    return specs


def _run_spec(spec: dict[str, Any], runs: int, warmup: int) -> dict[str, Any]:
    """Execute one benchmark spec or record uninstalled status cleanly."""
    cmd = spec.get("cmd")
    base = {
        "name": spec["name"],
        "category": spec["category"],
        "description": spec["description"],
    }
    if not cmd:
        return {
            **base,
            "installed": False,
            "samples": 0,
            "samples_ms": [],
            "count": 0,
            "min_ms": 0.0,
            "median_ms": 0.0,
            "mean_ms": 0.0,
            "p95_ms": 0.0,
            "max_ms": 0.0,
            "returncodes": [],
            "cmd_display": "",
            "notes": "binary_not_installed",
        }
    _log(f"running {spec['name']} (runs={runs}, warmup={warmup})")
    res = measure_subprocess(
        [str(part) for part in cmd],
        runs=runs,
        warmup=warmup,
        cwd=spec.get("cwd"),
        env=spec.get("env"),
        stdin_text=spec.get("stdin"),
    )
    return {
        **base,
        "installed": True,
        "cmd_display": " ".join(Path(str(cmd[0])).name if i == 0 else str(p) for i, p in enumerate(cmd)),
        **res,
    }


def _record_era(rec: dict[str, Any]) -> str:
    """Bucket a timing.jsonl record into its release era."""
    day = str(rec.get("started_at") or rec.get("slug") or "")[:10]
    if day <= "2026-11-11":
        return "era_a_pre_agy"
    if day <= "2026-11-20":
        return "era_b_agy_early"
    if day <= "2026-11-24":
        return "era_c_v0102_0107"
    return "era_d_v0108_0110"


def _is_investigate_slug(slug: str) -> bool:
    """Identify docs/investigate requests vs code/release requests."""
    tokens = (
        "research", "paperclip-features", "paperclip-tdq", "paperclip-3phase",
        "mo-rong", "kha-thi", "loi-hook", "trinh-bay-de-hieu",
        "toi-uu-runtime", "cai-thien-qc",
    )
    return any(tok in slug for tok in tokens)


def _summarize_era_group(items: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate wall, implement, qc, and gate durations (seconds) for a group."""
    if not items:
        return {"count": 0}
    walls = [float(x.get("treo_tuong_giay") or 0.0) for x in items]
    impls, qcs, gates = [], [], []
    for item in items:
        ph = {p.get("phase"): float(p.get("treo_tuong_giay") or 0.0) for p in (item.get("phases") or [])}
        impls.append(ph.get("implement", 0.0))
        qcs.append(ph.get("qc", 0.0))
        gates.append(sum(ph.get(k, 0.0) for k in ("idle", "spec", "plan", "mode", "report")))
    return {
        "count": len(items),
        "wall_median_min": round(statistics.median(walls) / 60.0, 2),
        "wall_max_min": round(max(walls) / 60.0, 2),
        "implement_median_min": round(statistics.median(impls) / 60.0, 2),
        "qc_median_min": round(statistics.median(qcs) / 60.0, 2),
        "gates_median_min": round(statistics.median(gates) / 60.0, 2),
    }


def _extract_gate_wait_outliers(recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """List recent records (Era C-D) where a gate/idle phase exceeded 30 minutes."""
    outliers: list[dict[str, Any]] = []
    for rec in recs:
        if _record_era(rec) not in ("era_c_v0102_0107", "era_d_v0108_0110"):
            continue
        ph = {p.get("phase"): float(p.get("treo_tuong_giay") or 0.0) for p in (rec.get("phases") or [])}
        big_gates = {k: round(v / 60.0, 1) for k, v in ph.items() if k in ("idle", "spec", "plan", "mode", "report") and v > 1800.0}
        if big_gates:
            outliers.append({
                "slug": rec.get("slug"),
                "wall_min": round(float(rec.get("treo_tuong_giay") or 0.0) / 60.0, 1),
                "implement_min": round(ph.get("implement", 0.0) / 60.0, 1),
                "gate_wait_min": big_gates,
            })
    return outliers


def _analyze_timing_history(repo_root: Path) -> dict[str, Any]:
    """Summarize docs/tdq/timing.jsonl separating user-wait gates from active phases."""
    timing_path = repo_root / "docs" / "tdq" / "timing.jsonl"
    if not timing_path.is_file():
        return {"present": False}
    recs = [json.loads(line) for line in timing_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    v2_recs = [r for r in recs if r.get("schema_version") == 2]
    avail_v2 = [r for r in v2_recs if (r.get("metrics") or {}).get("observed_union_seconds", {}).get("quality") != "unavailable"]
    eras: dict[str, list[dict[str, Any]]] = {}
    for rec in recs:
        eras.setdefault(_record_era(rec), []).append(rec)
    era_summary = {}
    for key, items in sorted(eras.items()):
        full_items = [x for x in items if x.get("lane") == "full"]
        code_full = [x for x in full_items if not _is_investigate_slug(str(x.get("slug") or ""))]
        inv_full = [x for x in full_items if _is_investigate_slug(str(x.get("slug") or ""))]
        era_summary[key] = {
            "all": _summarize_era_group(items),
            "full_code_release": _summarize_era_group(code_full),
            "full_investigate": _summarize_era_group(inv_full),
        }
    return {
        "present": True,
        "records_total": len(recs),
        "schema_v1": len(recs) - len(v2_recs),
        "schema_v2": len(v2_recs),
        "v2_with_host_metrics": len(avail_v2),
        "last_host_metrics_slug": avail_v2[-1].get("slug") if avail_v2 else None,
        "eras": era_summary,
        "recent_gate_wait_outliers": _extract_gate_wait_outliers(recs),
    }


def _analyze_test_ledger(repo_root: Path) -> dict[str, Any]:
    """Summarize test durations from docs/tdq/.tdq-test.jsonl."""
    ledger_path = repo_root / "docs" / "tdq" / ".tdq-test.jsonl"
    if not ledger_path.is_file():
        return {"present": False}
    rows = []
    for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    recent = [r for r in rows if str(r.get("ts") or "") >= "2026-11-26"]
    by_kind: dict[str, list[float]] = {}
    for r in recent:
        kind = str(r.get("kind") or "unknown")
        dur = r.get("seconds")
        if isinstance(dur, (int, float)) and dur >= 0:
            by_kind.setdefault(kind, []).append(float(dur))
    kind_stats = {
        k: {
            "runs": len(vals),
            "min_s": round(min(vals), 2),
            "median_s": round(statistics.median(vals), 2),
            "max_s": round(max(vals), 2),
        }
        for k, vals in sorted(by_kind.items())
    }
    return {
        "present": True,
        "records_total": len(rows),
        "recent_since_2026_11_26": len(recent),
        "by_kind": kind_stats,
    }


def _build_totals(by_name: dict[str, dict[str, Any]], repo_root: Path) -> dict[str, Any]:
    """Compute cross-component deltas and repo artifact sizes."""
    def med(name: str) -> float:
        return float((by_name.get(name) or {}).get("median_ms") or 0.0)

    graph_file = repo_root / "graphify-out" / "graph.json"
    master_manifest = repo_root / "docs" / "architecture" / "manifest.json"
    master_sf = 0
    if master_manifest.is_file():
        master_sf = len(json.loads(master_manifest.read_text(encoding="utf-8")).get("source_files") or {})
    return {
        "deltas_ms": {
            "rtk_pretool_rewrite_overhead_ms": round(med("hook_rust_pretool_bash_rtk") - med("hook_rust_pretool_bash_rtk_off"), 3),
            "rtk_exec_overhead_ms": round(med("rtk_exec_git_status") - med("git_status_direct"), 3),
            "node_hook_wrapper_overhead_ms": round(med("hook_node_launcher_pretool_read") - med("hook_rust_pretool_read"), 3),
            "python_vs_rust_pretool_ms": round(med("hook_python_dispatch_pretool_read") - med("hook_rust_pretool_read"), 3),
            "caveman_mcp_startup_overhead_ms": round(med("mcp_launcher_caveman") - med("mcp_mock_direct"), 3),
            "raw_launcher_startup_overhead_ms": round(med("mcp_launcher_raw_lsp") - med("mcp_mock_direct"), 3),
            "archify_python_verify_vs_rust_hash_ms": round(med("archify_verify_report") - med("archify_rust_cli_hash"), 3),
        },
        "repo_footprint": {
            "test_modules": len(list((repo_root / "tests").glob("test_*.py"))),
            "master_manifest_source_files": master_sf,
            "graphify_graph_bytes": graph_file.stat().st_size if graph_file.is_file() else 0,
        },
    }


def run_benchmark(repo_root: Path, runs: int = 5, warmup: int = 1) -> dict[str, Any]:
    """Run all isolated component benchmarks and gather macro timing history."""
    tools = _resolve_tools(repo_root)
    with tempfile.TemporaryDirectory(prefix="tdq-bench-") as tmp_dir:
        sandbox = _create_sandbox(Path(tmp_dir), repo_root)
        specs = (
            _hook_specs(sandbox, tools)
            + _mcp_and_rtk_specs(repo_root, sandbox, tools)
            + _archify_and_gate_specs(repo_root, sandbox, tools)
        )
        rows = [_run_spec(spec, runs=runs, warmup=warmup) for spec in specs]

    by_name = {row["name"]: row for row in rows}
    timing_history = _analyze_timing_history(repo_root)
    test_history = _analyze_test_ledger(repo_root)
    totals = _build_totals(by_name, repo_root)
    return {
        "meta": {
            "measured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "platform": sys.platform,
            "python_version": sys.version.split()[0],
            "runs": runs,
            "warmup": warmup,
            "repo_root": str(repo_root),
            "installed_tools": {k: bool(v) for k, v in tools.items() if k in ("node", "rtk", "graphify", "tdq_dispatch")},
            "rtk_installed": bool(tools.get("rtk")),
        },
        "benchmarks": rows,
        "components": by_name,
        "totals": totals,
        "timing_history": timing_history,
        "test_history": test_history,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for bench_latency."""
    parser = argparse.ArgumentParser(description="Measure TDQ hook, MCP/Caveman, RTK, Archify, and gate latency.")
    parser.add_argument("--runs", type=int, default=5, help="Number of measured runs per component (>= 1, default 5)")
    parser.add_argument("--warmup", type=int, default=-1, help="Warmup runs before measurement (default: 1 if runs>=2 else 0)")
    parser.add_argument("--out", default=None, help="Output JSON path (prints to stdout if omitted)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for bench_latency."""
    _configure_utf8_stdio()
    args = _parse_args(argv)
    if args.runs < 1:
        sys.stderr.write("Error: --runs must be >= 1\n")
        return 2
    warmup = (1 if args.runs >= 2 else 0) if args.warmup < 0 else args.warmup
    if warmup < 0:
        sys.stderr.write("Error: --warmup must be >= 0\n")
        return 2
    repo_root = _find_repo_root()
    _log(f"starting benchmark runs={args.runs} warmup={warmup} repo={repo_root}")
    report = run_benchmark(repo_root, runs=args.runs, warmup=warmup)
    encoded = json.dumps(report, indent=2, ensure_ascii=False) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(encoded, encoding="utf-8")
        _log(f"wrote report to {out_path} ({len(report['benchmarks'])} components)")
    else:
        sys.stdout.write(encoded)
    return 0


if __name__ == "__main__":
    sys.exit(main())
