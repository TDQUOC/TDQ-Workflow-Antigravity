#!/usr/bin/env python3
"""Behavior tests for T2.1: Multi-host tdq_mcp_launcher.mjs and tdq_hook_exec.mjs."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

WORKSPACE = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = WORKSPACE / "scripts"
LAUNCHER_MJS = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"
HOOK_EXEC_MJS = SCRIPTS_DIR / "tdq_hook_exec.mjs"


def _run_node_eval(
    module_path: Path, expr: str, env_extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    code = (
        f"import * as m from {json.dumps(module_path.resolve().as_uri())};\n"
        f"const out = ({expr});\n"
        "console.log(JSON.stringify(out === undefined ? null : out));\n"
    )
    env = os.environ.copy()
    env.setdefault("TDQ_LOG", "0")
    if env_extra:
        env.update(env_extra)
    kw: dict[str, object] = {
        "input": code,
        "text": True,
        "capture_output": True,
        "encoding": "utf-8",
        "env": env,
        "timeout": 15,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(["node", "--input-type=module", "-"], check=False, **kw)


def _host_dispatch_name() -> str:
    if sys.platform == "win32":
        return "tdq-dispatch.exe"
    if sys.platform == "darwin":
        machine = os.uname().machine.lower()
        return "tdq-dispatch-darwin-arm64" if machine in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
    return "tdq-dispatch-linux-x86_64"


def _count_js_fn_loc(path: Path) -> list[tuple[str, int]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    violations: list[tuple[str, int]] = []
    cur_fn = None
    start_ln = 0
    brace_depth = 0
    for idx, line in enumerate(lines, 1):
        match = re.match(r"^(?:export )?function (\w+)", line)
        if match and brace_depth == 0:
            cur_fn = match.group(1)
            start_ln = idx
        brace_depth += line.count("{") - line.count("}")
        if cur_fn and brace_depth == 0 and idx > start_ln:
            loc = idx - start_ln + 1
            if loc > 50:
                violations.append((cur_fn, loc))
            cur_fn = None
    return violations


def test_mjs_syntax_clean_and_function_loc_budget() -> None:
    """Both .mjs files pass node --check and keep every helper <= 50 LOC."""
    assert LAUNCHER_MJS.is_file(), f"Missing {LAUNCHER_MJS}"
    assert HOOK_EXEC_MJS.is_file(), f"Missing {HOOK_EXEC_MJS}"
    node_bin = shutil.which("node")
    assert node_bin

    for target in (LAUNCHER_MJS, HOOK_EXEC_MJS):
        proc = subprocess.run(
            [node_bin, "--check", str(target)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f"{target.name} syntax check failed: {proc.stderr}"
        assert _count_js_fn_loc(target) == [], f"Functions > 50 LOC in {target.name}"

    launcher_src = LAUNCHER_MJS.read_text(encoding="utf-8")
    assert not re.search(r"\b(?:async|await)\b", launcher_src)


def test_launcher_plugin_root_and_data_priority_chains(tmp_path: Path) -> None:
    """resolvePluginRoot and defaultPluginDataDir follow 3-host priority chains."""
    fake_home = tmp_path / "home dir"
    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const home = {json.dumps(str(fake_home))};
            return {{
                rootAll: m.resolvePluginRoot({{
                    PLUGIN_ROOT: "/p root",
                    CLAUDE_PLUGIN_ROOT: "/c root",
                    CODEX_PLUGIN_ROOT: "/x root",
                }}),
                rootClaude: m.resolvePluginRoot({{
                    PLUGIN_ROOT: "  ",
                    CLAUDE_PLUGIN_ROOT: "/c root",
                    CODEX_PLUGIN_ROOT: "/x root",
                }}),
                rootCodex: m.resolvePluginRoot({{
                    CODEX_PLUGIN_ROOT: "/x root",
                }}),
                rootFallback: m.resolvePluginRoot({{}}),
                dataAll: m.defaultPluginDataDir({{
                    PLUGIN_DATA: "/pd",
                    CLAUDE_PLUGIN_DATA: "/cpd",
                    TDQ_SETUP_STATE_DIR: "/st",
                }}, home),
                dataClaudeEnv: m.defaultPluginDataDir({{
                    CLAUDE_PLUGIN_DATA: "/cpd",
                    TDQ_SETUP_STATE_DIR: "/st",
                }}, home),
                dataStateEnv: m.defaultPluginDataDir({{
                    TDQ_SETUP_STATE_DIR: "/st",
                }}, home),
                dataDefaultAgy: m.defaultPluginDataDir({{}}, home),
                dataDefaultClaude: m.defaultPluginDataDir({{ CLAUDE_PLUGIN_ROOT: "/opt/claude-plugin" }}, home),
                dataDefaultCodex: m.defaultPluginDataDir({{ CODEX_PLUGIN_ROOT: "/opt/codex-plugin" }}, home),
                dataHostCodexHome: m.defaultPluginDataDir({{ CODEX_HOME: "/home/u/.codex" }}, home),
            }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert data["rootAll"] == "/p root"
    assert data["rootClaude"] == "/c root"
    assert data["rootCodex"] == "/x root"
    assert Path(data["rootFallback"]).resolve() == WORKSPACE.resolve()

    assert data["dataAll"] == "/pd"
    assert data["dataClaudeEnv"] == "/cpd"
    assert data["dataStateEnv"] == "/st"
    assert Path(data["dataDefaultAgy"]) == fake_home / ".gemini" / "antigravity" / "plugin_data" / "tdq-workflow-agy"
    assert Path(data["dataDefaultClaude"]) == fake_home / ".tdq" / "plugin-data" / "claude"
    assert Path(data["dataDefaultCodex"]) == fake_home / ".tdq" / "plugin-data" / "codex"
    assert Path(data["dataHostCodexHome"]) == fake_home / ".tdq" / "plugin-data" / "codex"


def test_launcher_four_placeholder_expansion_in_args_and_config(tmp_path: Path) -> None:
    """All 4 placeholders expand in launcher args, CLI mode, and chrome-devtools config."""
    plugin_root = tmp_path / "claude plugin"
    plugin_data = tmp_path / "plugin data"
    (plugin_root / "ws dir").mkdir(parents=True)
    plugin_data.mkdir(parents=True)
    cfg_file = plugin_data / "chrome.json"
    cfg_file.write_text(
        json.dumps({
            "workspace_mode": "scoped",
            "workspaces": ["${CLAUDE_PLUGIN_ROOT}/ws dir", "${PLUGIN_ROOT}/ws dir"],
            "extra_args": [
                "--chromeArg=--use-mock-keychain",
                "--chromeArg=--password-store=basic",
                "--customData=${CLAUDE_PLUGIN_DATA}/extra",
                "--legacyData=${PLUGIN_DATA}/extra",
            ],
            "profile_mode": "shared",
        }),
        encoding="utf-8",
    )

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const env = {{
                CLAUDE_PLUGIN_ROOT: {json.dumps(str(plugin_root))},
                CLAUDE_PLUGIN_DATA: {json.dumps(str(plugin_data))},
                TDQ_CHROME_DEVTOOLS_CONFIG: "${{CLAUDE_PLUGIN_DATA}}/chrome.json",
                TDQ_LOG: "0",
            }};
            const expanded = m.expandTemplateArgs(
                [
                    "${{PLUGIN_ROOT}}/a",
                    "${{CLAUDE_PLUGIN_ROOT}}/b",
                    "--userDataDir=${{PLUGIN_DATA}}/p1",
                    "--alt=${{CLAUDE_PLUGIN_DATA}}/p2",
                ],
                "",
                env,
                {json.dumps(str(tmp_path))}
            );
            const cfg = m.loadChromeDevtoolsConfig(env, {json.dumps(str(tmp_path))});
            const injected = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", "--chromeArg=--use-mock-keychain"],
                {{ env, homeDir: {json.dumps(str(tmp_path))}, cwd: {json.dumps(str(tmp_path))} }}
            );
            return {{ expanded, cfg, injected }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    assert res.stderr == ""
    data = json.loads(res.stdout)

    assert data["expanded"] == [
        f"{plugin_root}/a",
        f"{plugin_root}/b",
        f"--userDataDir={plugin_data}/p1",
        f"--alt={plugin_data}/p2",
    ]
    assert data["cfg"]["workspaces"] == [f"{plugin_root}/ws dir", f"{plugin_root}/ws dir"]
    assert f"--customData={plugin_data}/extra" in data["cfg"]["extra_args"]
    assert f"--legacyData={plugin_data}/extra" in data["cfg"]["extra_args"]
    assert "--chromeArg=--use-mock-keychain" in data["injected"]
    assert "--chromeArg=--password-store=basic" in data["injected"]
    assert f"--workspace={plugin_root / 'ws dir'}" in data["injected"]


def test_launcher_cli_spaces_chrome_lock_keychain_and_tdq_log_zero(tmp_path: Path) -> None:
    """CLI expansion preserves spaces, keychain flags, profile isolation fallback, and 0 B stderr."""
    node_bin = shutil.which("node")
    assert node_bin

    fake_node_dir = tmp_path / "node bin"
    npx_cli = fake_node_dir / "node_modules" / "npm" / "bin" / "npx-cli.js"
    npx_cli.parent.mkdir(parents=True)
    npx_cli.write_text(
        'console.log(JSON.stringify({ argv: process.argv.slice(2), cwd: process.cwd() }));\n',
        encoding="utf-8",
    )
    fake_node = fake_node_dir / ("node.exe" if os.name == "nt" else "node")
    shutil.copy2(node_bin, fake_node)

    plugin_root = tmp_path / "codex plugin"
    plugin_data = tmp_path / "codex data"
    plugin_root.mkdir()
    locked_profile = plugin_data / "chrome devtools profile"
    locked_profile.mkdir(parents=True)
    if hasattr(os, "symlink"):
        (locked_profile / "SingletonLock").symlink_to(f"host-{os.getpid()}")

    cfg_path = tmp_path / "chrome spaces.json"
    cfg_path.write_text(
        json.dumps({
            "workspace_mode": "cwd",
            "extra_args": ["--chromeArg=--use-mock-keychain", "--chromeArg=--password-store=basic"],
            "profile_mode": "isolated_when_locked",
        }),
        encoding="utf-8",
    )

    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["CODEX_PLUGIN_ROOT"] = str(plugin_root)
    env["CLAUDE_PLUGIN_DATA"] = str(plugin_data)
    env["TDQ_CHROME_DEVTOOLS_CONFIG"] = str(cfg_path)
    env["PATH"] = f"{fake_node_dir}{os.pathsep}{env.get('PATH', '')}"

    proc = subprocess.run(
        [
            str(fake_node),
            str(LAUNCHER_MJS),
            "npx",
            "-y",
            "chrome-devtools-mcp@latest",
            "--userDataDir=${CLAUDE_PLUGIN_DATA}/chrome devtools profile",
            "--rootCheck=${PLUGIN_ROOT}/scripts",
        ],
        cwd=str(tmp_path),
        input="",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    out = json.loads(proc.stdout.strip())
    argv_out = out["argv"]
    assert f"--rootCheck={plugin_root}/scripts" in argv_out
    assert "--chromeArg=--use-mock-keychain" in argv_out
    assert "--chromeArg=--password-store=basic" in argv_out
    if hasattr(os, "symlink"):
        assert "--isolated" in argv_out
        assert all("chrome devtools profile" not in tok for tok in argv_out)


def test_hook_exec_cross_os_binary_resolution_and_symlink_guard(tmp_path: Path) -> None:
    """tdq_hook_exec.mjs selects exact OS/arch tdq-dispatch binary and never uses tdq symlinks."""
    assert HOOK_EXEC_MJS.is_file(), f"Missing {HOOK_EXEC_MJS}"

    root_spaces = tmp_path / "my plugin root"
    bin_dir = root_spaces / "bin"
    bin_dir.mkdir(parents=True)
    for name in (
        "tdq-dispatch-darwin-arm64",
        "tdq-dispatch-darwin-x64",
        "tdq-dispatch-linux-x86_64",
        "tdq-dispatch.exe",
        "tdq",
    ):
        (bin_dir / name).write_text("stub", encoding="utf-8")

    fallback_root = tmp_path / "fallback root"
    (fallback_root / "bin").mkdir(parents=True)
    (fallback_root / "bin" / "tdq-dispatch").write_text("stub", encoding="utf-8")

    trap_root = tmp_path / "trap root"
    (trap_root / "bin").mkdir(parents=True)
    (trap_root / "bin" / "tdq").write_text("cli", encoding="utf-8")
    if hasattr(os, "symlink"):
        (trap_root / "bin" / "tdq-dispatch-darwin-arm64").symlink_to(trap_root / "bin" / "tdq")
        (trap_root / "bin" / "tdq-dispatch-linux-x86_64").symlink_to(trap_root / "bin" / "tdq")

    res = _run_node_eval(
        HOOK_EXEC_MJS,
        f"""(() => {{
            const rs = {json.dumps(str(root_spaces))};
            const fb = {json.dumps(str(fallback_root))};
            const tr = {json.dumps(str(trap_root))};
            return {{
                names: {{
                    macArm: m.nativeBinaryName("darwin", "arm64"),
                    macX64: m.nativeBinaryName("darwin", "x64"),
                    lnxX64: m.nativeBinaryName("linux", "x64"),
                    winX64: m.nativeBinaryName("win32", "x64"),
                }},
                resolved: {{
                    macArm: m.resolveNativeDispatchPath(rs, "darwin", "arm64"),
                    macX64: m.resolveNativeDispatchPath(rs, "darwin", "x64"),
                    lnxX64: m.resolveNativeDispatchPath(rs, "linux", "x64"),
                    winX64: m.resolveNativeDispatchPath(rs, "win32", "x64"),
                    posixFallback: m.resolveNativeDispatchPath(fb, "darwin", "arm64"),
                    winNoFallback: m.resolveNativeDispatchPath(fb, "win32", "x64"),
                    trapArm: m.resolveNativeDispatchPath(tr, "darwin", "arm64"),
                    trapLnx: m.resolveNativeDispatchPath(tr, "linux", "x64"),
                }},
                roots: {{
                    prio1: m.resolvePluginRoot({{ PLUGIN_ROOT: "/p", CLAUDE_PLUGIN_ROOT: "/c", CODEX_PLUGIN_ROOT: "/x" }}),
                    prio2: m.resolvePluginRoot({{ CLAUDE_PLUGIN_ROOT: "/c", CODEX_PLUGIN_ROOT: "/x" }}),
                    prio3: m.resolvePluginRoot({{ CODEX_PLUGIN_ROOT: "/x" }}),
                }},
            }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert data["names"] == {
        "macArm": "tdq-dispatch-darwin-arm64",
        "macX64": "tdq-dispatch-darwin-x64",
        "lnxX64": "tdq-dispatch-linux-x86_64",
        "winX64": "tdq-dispatch.exe",
    }
    assert data["resolved"]["macArm"] == str(root_spaces / "bin" / "tdq-dispatch-darwin-arm64")
    assert data["resolved"]["macX64"] == str(root_spaces / "bin" / "tdq-dispatch-darwin-x64")
    assert data["resolved"]["lnxX64"] == str(root_spaces / "bin" / "tdq-dispatch-linux-x86_64")
    assert Path(data["resolved"]["winX64"]).name == "tdq-dispatch.exe"
    assert data["resolved"]["posixFallback"] == str(fallback_root / "bin" / "tdq-dispatch")
    assert data["resolved"]["winNoFallback"] is None
    if hasattr(os, "symlink"):
        assert data["resolved"]["trapArm"] is None
        assert data["resolved"]["trapLnx"] is None
    assert data["roots"] == {"prio1": "/p", "prio2": "/c", "prio3": "/x"}


def test_hook_exec_e2e_stdin_exit_code_spaces_and_fail_closed(tmp_path: Path) -> None:
    """tdq_hook_exec.mjs forwards stdin/args, keeps TDQ_LOG=0 silent, and fails closed if missing/invalid."""
    node_bin = shutil.which("node")
    assert node_bin

    plugin_root = tmp_path / "plugin with spaces"
    bin_dir = plugin_root / "bin"
    bin_dir.mkdir(parents=True)
    target_bin = bin_dir / _host_dispatch_name()
    if sys.platform == "win32":
        pytest.skip("POSIX shebang mock binary test")

    target_bin.write_text(
        f"#!{node_bin}\n"
        'import fs from "node:fs";\n'
        'const input = fs.readFileSync(0, "utf8");\n'
        'const parsed = input.trim() ? JSON.parse(input) : {};\n'
        'const exitCode = Number(parsed.wantExit ?? 0);\n'
        'console.log(JSON.stringify({ ok: true, argv0: process.argv[1], args: process.argv.slice(2), stdin: parsed, pluginRoot: process.env.PLUGIN_ROOT }));\n'
        'process.exit(exitCode);\n',
        encoding="utf-8",
    )
    os.chmod(target_bin, stat.S_IRWXU | stat.S_IRGRP | stat.S_IXGRP)

    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["CLAUDE_PLUGIN_ROOT"] = str(plugin_root)
    for k in ("PLUGIN_ROOT", "CODEX_PLUGIN_ROOT"):
        env.pop(k, None)

    proc_ok = subprocess.run(
        [
            node_bin,
            str(HOOK_EXEC_MJS),
            "--host",
            "claude",
            "--event",
            "PreToolUse",
            "--edit-guard",
        ],
        input=json.dumps({"tool_name": "Edit", "wantExit": 0}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
        check=False,
    )
    assert proc_ok.returncode == 0, proc_ok.stderr
    assert proc_ok.stderr == ""
    out = json.loads(proc_ok.stdout.strip())
    assert out["ok"] is True
    assert Path(out["argv0"]).name != "tdq"
    assert out["args"] == ["--host", "claude", "--event", "PreToolUse", "--edit-guard"]
    assert out["stdin"]["tool_name"] == "Edit"
    assert out["pluginRoot"] == str(plugin_root)

    # Propagates non-zero child exit code faithfully
    proc_rc = subprocess.run(
        [node_bin, str(HOOK_EXEC_MJS), "--host", "codex", "--event", "PreToolUse"],
        input=json.dumps({"wantExit": 2}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env,
        timeout=15,
        check=False,
    )
    assert proc_rc.returncode == 2
    assert proc_rc.stderr == ""

    # Missing binary fails closed with {"continue":false} and respects TDQ_LOG=0 vs TDQ_LOG=1
    missing_root = tmp_path / "missing bin root"
    missing_root.mkdir()
    env_missing_silent = dict(env, CLAUDE_PLUGIN_ROOT=str(missing_root), TDQ_LOG="0")
    proc_missing_silent = subprocess.run(
        [node_bin, str(HOOK_EXEC_MJS), "--host", "claude", "--event", "SessionStart"],
        input="{}",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env_missing_silent,
        timeout=15,
        check=False,
    )
    assert proc_missing_silent.returncode != 0
    assert proc_missing_silent.stderr == ""
    assert json.loads(proc_missing_silent.stdout.strip()) == {"continue": False}

    env_missing_logged = dict(env_missing_silent, TDQ_LOG="1")
    proc_missing_logged = subprocess.run(
        [node_bin, str(HOOK_EXEC_MJS), "--host", "claude", "--event", "SessionStart"],
        input="{}",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=env_missing_logged,
        timeout=15,
        check=False,
    )
    assert proc_missing_logged.returncode != 0
    assert re.search(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] tdq_hook_exec:", proc_missing_logged.stderr)
    assert json.loads(proc_missing_logged.stdout.strip()) == {"continue": False}

    # 0-byte invalid binary also fails closed cleanly
    invalid_root = tmp_path / "invalid bin root"
    (invalid_root / "bin").mkdir(parents=True)
    (invalid_root / "bin" / _host_dispatch_name()).write_bytes(b"")
    proc_invalid = subprocess.run(
        [node_bin, str(HOOK_EXEC_MJS), "--host", "codex", "--event", "Stop"],
        input="{}",
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=dict(env, CODEX_PLUGIN_ROOT=str(invalid_root), CLAUDE_PLUGIN_ROOT="", TDQ_LOG="0"),
        timeout=15,
        check=False,
    )
    assert proc_invalid.returncode != 0
    assert proc_invalid.stderr == ""
    assert json.loads(proc_invalid.stdout.strip()) == {"continue": False}


def test_codex_plugin_data_env_and_placeholder_expansion(tmp_path: Path) -> None:
    """CODEX_PLUGIN_DATA resolves in defaultPluginDataDir, resolveSecretsEnvPath, and expandTemplateArgs."""
    c_data = tmp_path / "codex data"
    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const env = {{ CODEX_PLUGIN_DATA: {json.dumps(str(c_data))}, CODEX_PLUGIN_ROOT: {json.dumps(str(tmp_path))} }};
            return {{
                dataDir: m.defaultPluginDataDir(env, {json.dumps(str(tmp_path))}),
                secretsPath: m.resolveSecretsEnvPath(env, {json.dumps(str(tmp_path))}),
                expanded: m.expandTemplateArgs(["--userDataDir=${{CODEX_PLUGIN_DATA}}/profile"], "", env, {json.dumps(str(tmp_path))}),
            }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout)
    assert out["dataDir"] == str(c_data)
    assert out["secretsPath"] == str(c_data / "secrets.env")
    assert out["expanded"] == [f"--userDataDir={c_data}/profile"]
