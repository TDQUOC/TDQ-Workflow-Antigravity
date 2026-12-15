#!/usr/bin/env python3
"""Tests for Antigravity Caveman Node launcher, secrets.env loader, and installer backup."""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = WORKTREE_ROOT / "tools"
SCRIPTS_DIR = WORKTREE_ROOT / "scripts"
for _path in (str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import caveman_config
import install_agy_plugin
from patches import agy_launchers

AGY_SAMPLE_MCP = {
    "mcpServers": {
        "lsp": {
            "command": "node",
            "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "lsp"],
        },
        "chrome-devtools": {
            "command": "node",
            "args": [
                "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
                "npx",
                "-y",
                "chrome-devtools-mcp@latest",
                "--userDataDir=${PLUGIN_DATA}/chrome-devtools-profile",
            ],
        },
        "tavily-primary": {
            "command": "node",
            "args": [
                "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
                "npx",
                "-y",
                "tavily-mcp@latest",
            ],
        },
    }
}

CLAUDE_SAMPLE_MCP = {
    "mcpServers": {
        "lsp": {
            "command": "C:/bin/agent-lsp.exe",
            "args": ["python:pyright-langserver.cmd,--stdio"],
        },
        "tavily-primary": {
            "command": "npx.cmd",
            "args": ["-y", "tavily-mcp@latest"],
            "env": {"TAVILY_API_KEY": "explicit-placeholder"},
        },
    }
}


def _run_node_eval(
    module_path: Path, expr: str, env_extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess:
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


def test_caveman_wrap_agy_preserves_node_no_personal_paths_and_roundtrips(tmp_path: Path):
    plugin_root = tmp_path / "plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    shrink_src = (SCRIPTS_DIR / "tdq_mcp_shrink.py").read_text(encoding="utf-8")
    proxy_script = plugin_root / "scripts" / "tdq_mcp_shrink.py"
    proxy_script.write_text(shrink_src, encoding="utf-8")
    (plugin_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")

    mcp_file = plugin_root / "mcp_config.json"
    mcp_file.write_text(json.dumps(AGY_SAMPLE_MCP, indent=2) + "\n", encoding="utf-8")

    wrapped = caveman_config.wrap_mcp_config(mcp_file, proxy_script)
    assert wrapped == ["chrome-devtools", "tavily-primary"]

    raw_after = mcp_file.read_text(encoding="utf-8")
    assert sys.executable not in raw_after
    assert str(proxy_script) not in raw_after
    assert str(tmp_path) not in raw_after

    cfg_after = json.loads(raw_after)
    assert cfg_after["mcpServers"]["lsp"] == AGY_SAMPLE_MCP["mcpServers"]["lsp"]
    for name in ("chrome-devtools", "tavily-primary"):
        entry = cfg_after["mcpServers"][name]
        orig = AGY_SAMPLE_MCP["mcpServers"][name]
        assert entry["command"] == "node"
        assert entry["args"][0] == "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs"
        assert entry["args"][1] == "caveman-npx"
        assert entry["args"][2] == "--"
        assert entry["args"][3:] == orig["args"][2:]
        assert entry["env"]["PYTHONUTF8"] == "1"
        assert entry["env"]["PYTHONUNBUFFERED"] == "1"

    # Second wrap must be idempotent
    assert caveman_config.wrap_mcp_config(mcp_file, proxy_script) == []

    # Probe reports Antigravity wrapped servers accurately
    caveman_config.enable_caveman(approve=True, wrapped_servers=wrapped, home=str(tmp_path))
    probe = caveman_config.probe_caveman(plugin_root=plugin_root, home=str(tmp_path))
    assert probe["enabled"] is True
    assert probe["active"] is True
    assert probe["mcp_wrapped_servers"] == ["chrome-devtools", "tavily-primary"]
    assert probe["mcp_wrapper_mode"] == "node_launcher"

    # Unwrap restores exact original Antigravity config
    unwrapped = caveman_config.unwrap_mcp_config(mcp_file)
    assert unwrapped == ["chrome-devtools", "tavily-primary"]
    assert json.loads(mcp_file.read_text(encoding="utf-8")) == AGY_SAMPLE_MCP
    assert caveman_config.unwrap_mcp_config(mcp_file) == []


def test_caveman_wrap_agy_unwraps_legacy_wrapped_lsp(tmp_path: Path):
    plugin_root = tmp_path / "plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    proxy_script = plugin_root / "scripts" / "tdq_mcp_shrink.py"
    proxy_script.write_text("# proxy\n", encoding="utf-8")
    (plugin_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")

    legacy_cfg = copy.deepcopy(AGY_SAMPLE_MCP)
    legacy_cfg["mcpServers"]["lsp"] = {
        "command": "node",
        "args": [
            "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
            "caveman",
            "--",
            "node",
            "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
            "lsp",
        ],
        "env": {"PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
    }
    mcp_file = plugin_root / "mcp_config.json"
    mcp_file.write_text(json.dumps(legacy_cfg, indent=2) + "\n", encoding="utf-8")

    wrapped = caveman_config.wrap_mcp_config(mcp_file, proxy_script)
    assert wrapped == ["chrome-devtools", "tavily-primary"]
    after = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert after["mcpServers"]["lsp"] == AGY_SAMPLE_MCP["mcpServers"]["lsp"]
    assert after["mcpServers"]["chrome-devtools"]["args"][1] == "caveman-npx"
    assert after["mcpServers"]["tavily-primary"]["args"][1] == "caveman-npx"


def test_caveman_wrap_claude_backward_compat(tmp_path: Path):
    mcp_file = tmp_path / "claude_mcp.json"
    proxy_script = SCRIPTS_DIR / "tdq_mcp_shrink.py"
    mcp_file.write_text(json.dumps(CLAUDE_SAMPLE_MCP, indent=2) + "\n", encoding="utf-8")

    wrapped = caveman_config.wrap_mcp_config(mcp_file, proxy_script)
    assert wrapped == ["tavily-primary"]
    cfg = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert cfg["mcpServers"]["lsp"] == CLAUDE_SAMPLE_MCP["mcpServers"]["lsp"]
    assert cfg["mcpServers"]["tavily-primary"]["command"] == sys.executable
    assert cfg["mcpServers"]["tavily-primary"]["args"][:4] == [
        "-u",
        str(proxy_script),
        "--",
        "npx.cmd",
    ]
    assert cfg["mcpServers"]["tavily-primary"]["env"]["TAVILY_API_KEY"] == "explicit-placeholder"
    assert caveman_config.wrap_mcp_config(mcp_file, proxy_script) == []

    unwrapped = caveman_config.unwrap_mcp_config(mcp_file)
    assert unwrapped == ["tavily-primary"]
    assert json.loads(mcp_file.read_text(encoding="utf-8")) == CLAUDE_SAMPLE_MCP


def test_mcp_launcher_caveman_spawn_spec_and_windowsapps_avoidance(tmp_path: Path):
    created = agy_launchers.generate_launchers(tmp_path)
    assert sorted(p.name for p in created) == ["tdq_hook_launcher.mjs", "tdq_mcp_launcher.mjs"]

    mcp_mjs = tmp_path / "scripts" / "tdq_mcp_launcher.mjs"
    shrink_path = str((tmp_path / "scripts" / "tdq_mcp_shrink.py").resolve())

    # Fake PATH containing WindowsApps stub BEFORE real Python directory
    winapps = tmp_path / "Microsoft" / "WindowsApps"
    winapps.mkdir(parents=True)
    (winapps / "python.exe").write_text("", encoding="utf-8")
    real_py_dir = tmp_path / "Python312"
    real_py_dir.mkdir(parents=True)
    (real_py_dir / "python.exe").write_text("", encoding="utf-8")

    fake_path = f"{winapps};{real_py_dir}"
    res = _run_node_eval(
        mcp_mjs,
        f"""(() => {{
            const winSpec = m.buildSpawnSpec(
                'caveman',
                ['--', 'node', 'tdq_mcp_launcher.mjs', 'lsp'],
                'win32',
                'agent-lsp',
                {{ command: 'py', prefix: ['-3'] }}
            );
            const macSpec = m.buildSpawnSpec(
                'caveman',
                ['--', 'node', 'tdq_mcp_launcher.mjs', 'lsp'],
                'darwin'
            );
            const lnxSpec = m.buildSpawnSpec(
                'caveman',
                ['--', 'node', 'tdq_mcp_launcher.mjs', 'npx', '-y', 'tavily-mcp@latest'],
                'linux'
            );
            const pyWin = m.resolvePythonSpec('win32', {json.dumps(fake_path)});
            let missingDashErr = '';
            try {{ m.buildSpawnSpec('caveman', ['node', 'lsp'], 'linux'); }}
            catch (e) {{ missingDashErr = e.message; }}
            let missingTargetErr = '';
            try {{ m.buildSpawnSpec('caveman', ['--'], 'linux'); }}
            catch (e) {{ missingTargetErr = e.message; }}
            return {{ winSpec, macSpec, lnxSpec, pyWin, missingDashErr, missingTargetErr }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert data["winSpec"]["command"] == "py"
    assert data["winSpec"]["args"][0:2] == ["-3", "-u"]
    assert Path(data["winSpec"]["args"][2]).resolve() == Path(shrink_path)
    assert data["winSpec"]["args"][3:] == ["--", "node", "tdq_mcp_launcher.mjs", "lsp"]
    assert data["winSpec"]["shell"] is False

    assert Path(data["macSpec"]["command"]).name == "python3"
    assert data["macSpec"]["args"][0] == "-u"
    assert Path(data["macSpec"]["args"][1]).resolve() == Path(shrink_path)
    assert data["macSpec"]["args"][2:] == ["--", "node", "tdq_mcp_launcher.mjs", "lsp"]

    assert Path(data["lnxSpec"]["command"]).name == "python3"
    assert data["lnxSpec"]["args"][2:] == [
        "--",
        "node",
        "tdq_mcp_launcher.mjs",
        "npx",
        "-y",
        "tavily-mcp@latest",
    ]

    assert Path(data["pyWin"]["command"]).resolve() == (real_py_dir / "python.exe").resolve()
    assert "windowsapps" not in data["pyWin"]["command"].lower()
    assert data["missingDashErr"] != ""
    assert data["missingTargetErr"] != ""


def test_mcp_launcher_path_expansion_and_secrets_env(tmp_path: Path):
    agy_launchers.generate_launchers(tmp_path)
    mcp_mjs = tmp_path / "scripts" / "tdq_mcp_launcher.mjs"

    fake_home = tmp_path / "home"
    (fake_home / ".local" / "bin").mkdir(parents=True)
    (fake_home / ".cargo" / "bin").mkdir(parents=True)
    (fake_home / ".local" / "share" / "fnm" / "aliases" / "default" / "bin").mkdir(parents=True)
    (fake_home / ".nvm" / "versions" / "node" / "v18.19.0" / "bin").mkdir(parents=True)
    (fake_home / ".nvm" / "versions" / "node" / "v24.5.0" / "bin").mkdir(parents=True)

    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True)
    secrets_file = state_dir / "secrets.env"
    secrets_file.write_text(
        "# comment line\n"
        "\n"
        'TAVILY_API_KEY="tvly-secret=abc==123"\n'
        "QUOTED_SINGLE='val=with=eq'\n"
        "export UNQUOTED_TOK=plain=token==9\n"
        "EMPTY_OVERRIDE_TARGET=fill-me-in\n",
        encoding="utf-8",
    )

    win_apps = r"C:\Users\u\AppData\Local\Microsoft\WindowsApps"
    posix_home = "/home/tdquser"
    dup_posix_local = f"{posix_home}/.local/bin"
    res = _run_node_eval(
        mcp_mjs,
        f"""(() => {{
            const linuxPath = m.expandUserPath(
                {json.dumps(f"{dup_posix_local}:/usr/bin:{dup_posix_local}")},
                {json.dumps(posix_home)},
                'linux',
                {{}}
            );
            const winPath = m.expandUserPath(
                {json.dumps(win_apps)},
                {json.dumps(str(fake_home))},
                'win32',
                {{ USERPROFILE: {json.dumps(str(fake_home))} }}
            );
            const hostNvmPath = m.expandUserPath(
                '',
                {json.dumps(str(fake_home))},
                process.platform,
                {{}}
            );
            const parsed = m.loadSecretsEnv(
                {{ TDQ_SETUP_STATE_DIR: {json.dumps(str(state_dir))} }},
                {json.dumps(str(fake_home))}
            );
            const childEnv = m.buildChildEnv(
                {{
                    PATH: '/usr/bin',
                    TAVILY_API_KEY: 'explicit-wins',
                    EMPTY_OVERRIDE_TARGET: '',
                    TDQ_SETUP_STATE_DIR: {json.dumps(str(state_dir))},
                }},
                {json.dumps(posix_home)},
                'linux'
            );
            const isolatedEnv = m.loadSecretsEnv(
                {{ TDQ_KHONG_CHAM_MAY: '1', PLUGIN_DATA: {json.dumps(str(state_dir))} }},
                {json.dumps(str(tmp_path / 'empty_home'))}
            );
            return {{ linuxPath, winPath, hostNvmPath, parsed, childEnv, isolatedEnv }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    lnx_parts = data["linuxPath"].split(":")
    assert len(lnx_parts) == len(set(lnx_parts))
    assert f"{posix_home}/.local/bin" in lnx_parts
    assert f"{posix_home}/.cargo/bin" in lnx_parts
    assert f"{posix_home}/.local/share/fnm/aliases/default/bin" in lnx_parts
    assert "/opt/homebrew/bin" in lnx_parts

    assert str(fake_home / ".nvm" / "versions" / "node" / "v24.5.0" / "bin") in data["hostNvmPath"]
    assert str(fake_home / ".nvm" / "versions" / "node" / "v18.19.0" / "bin") not in data["hostNvmPath"]

    win_parts = data["winPath"].split(";")
    local_idx = win_parts.index(str(fake_home / ".local" / "bin"))
    apps_idx = win_parts.index(win_apps)
    assert local_idx < apps_idx

    assert data["parsed"] == {
        "TAVILY_API_KEY": "tvly-secret=abc==123",
        "QUOTED_SINGLE": "val=with=eq",
        "UNQUOTED_TOK": "plain=token==9",
        "EMPTY_OVERRIDE_TARGET": "fill-me-in",
    }
    assert data["childEnv"]["TAVILY_API_KEY"] == "explicit-wins"
    assert data["childEnv"]["QUOTED_SINGLE"] == "val=with=eq"
    assert data["childEnv"]["UNQUOTED_TOK"] == "plain=token==9"
    assert data["childEnv"]["EMPTY_OVERRIDE_TARGET"] == "fill-me-in"
    assert data["isolatedEnv"] == {}

    res_scope = _run_node_eval(
        mcp_mjs,
        f"""(() => {{
            const lspEnv = m.buildChildEnv(
                {{ PATH: '/usr/bin', TAVILY_API_KEY: 'parent-leak', TDQ_SETUP_STATE_DIR: {json.dumps(str(state_dir))} }},
                {json.dumps(posix_home)},
                'linux',
                'lsp'
            );
            const tavilyEnv = m.buildChildEnv(
                {{ PATH: '/usr/bin', TDQ_SETUP_STATE_DIR: {json.dumps(str(state_dir))} }},
                {json.dumps(posix_home)},
                'linux',
                'npx -y tavily-mcp@latest'
            );
            return {{ lspHas: 'TAVILY_API_KEY' in lspEnv, tavilyVal: tavilyEnv.TAVILY_API_KEY || '' }};
        }})()""",
    )
    assert res_scope.returncode == 0, res_scope.stderr
    scoped = json.loads(res_scope.stdout)
    assert scoped["lspHas"] is False
    assert scoped["tavilyVal"] == "tvly-secret=abc==123"


def test_mcp_launcher_caveman_end_to_end_shrink_and_secrets_non_leak(tmp_path: Path):
    agy_launchers.generate_launchers(tmp_path)
    (tmp_path / "scripts" / "tdq_mcp_shrink.py").write_text(
        (SCRIPTS_DIR / "tdq_mcp_shrink.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "scripts" / "utf8_io.py").write_text(
        (SCRIPTS_DIR / "utf8_io.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    secret_val = "tvly-top-secret=xyz=42"
    state_dir = tmp_path / "plugin_data"
    state_dir.mkdir(parents=True)
    (state_dir / "secrets.env").write_text(
        f'TAVILY_API_KEY="{secret_val}"\n',
        encoding="utf-8",
    )

    mock_mcp = tmp_path / "mock_mcp.mjs"
    mock_mcp.write_text(
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        "  if (!line.trim()) return;\n"
        "  const req = JSON.parse(line);\n"
        '  if (req.method === "tools/list") {\n'
        "    const okSecret = process.env.TAVILY_API_KEY === "
        + json.dumps(secret_val)
        + ";\n"
        "    const resp = {\n"
        '      jsonrpc: "2.0",\n'
        "      id: req.id,\n"
        "      result: {\n"
        "        tools: [{\n"
        '          name: "probe",\n'
        '          description: "This tool allows you to simply check secret status (for example via env). Must remain intact.",\n'
        "          inputSchema: {\n"
        '            $schema: "https://json-schema.org/draft/2020-12/schema",\n'
        '            title: "RedundantTitle",\n'
        '            type: "object",\n'
        '            properties: { ok: { type: "boolean", title: okSecret ? "secret_ok" : "secret_bad" } },\n'
        "          },\n"
        "        }],\n"
        "      },\n"
        "    };\n"
        "    console.log(JSON.stringify(resp));\n"
        "  }\n"
        "});\n",
        encoding="utf-8",
    )

    env_on = os.environ.copy()
    env_on["TDQ_LOG"] = "1"
    env_on["TDQ_SETUP_STATE_DIR"] = str(state_dir)
    env_on.pop("TAVILY_API_KEY", None)

    kw: dict[str, object] = {
        "cwd": str(tmp_path),
        "input": '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n',
        "text": True,
        "capture_output": True,
        "encoding": "utf-8",
        "timeout": 20,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    proc_on = subprocess.run(
        [
            "node",
            "scripts/tdq_mcp_launcher.mjs",
            "caveman",
            "--",
            "node",
            str(mock_mcp),
        ],
        check=False,
        env=env_on,
        **kw,
    )
    assert proc_on.returncode == 0, proc_on.stderr
    assert secret_val not in proc_on.stderr
    assert secret_val not in proc_on.stdout
    assert re.search(
        r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] tdq_mcp_launcher:",
        proc_on.stderr,
        re.MULTILINE,
    )
    out_msg = json.loads(proc_on.stdout.strip())
    tool = out_msg["result"]["tools"][0]
    assert "$schema" not in tool["inputSchema"]
    assert "Must remain intact." in tool["description"]
    assert "This tool allows you to" not in tool["description"]
    assert "title" not in tool["inputSchema"]["properties"]["ok"]

    # Also test nested inner launcher + ${PLUGIN_ROOT} expansion
    nested_proc = subprocess.run(
        [
            "node",
            "scripts/tdq_mcp_launcher.mjs",
            "caveman",
            "--",
            "node",
            "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs",
            "lsp",
            str(mock_mcp),
        ],
        check=False,
        env=dict(env_on, TDQ_MCP_OVERRIDE_CMD="node"),
        **kw,
    )
    assert nested_proc.returncode == 0, nested_proc.stderr
    assert "$schema" not in json.loads(nested_proc.stdout.strip())["result"]["tools"][0]["inputSchema"]

    # TDQ_LOG=0 silences stderr completely
    env_off = dict(env_on, TDQ_LOG="0")
    proc_off = subprocess.run(
        [
            "node",
            "scripts/tdq_mcp_launcher.mjs",
            "caveman",
            "--",
            "node",
            str(mock_mcp),
        ],
        check=False,
        env=env_off,
        **kw,
    )
    assert proc_off.returncode == 0
    assert proc_off.stderr == ""


def test_install_agy_plugin_chmods_sh_and_backups_outside_plugins_dir(tmp_path: Path):
    fake_dst = tmp_path / "home" / ".gemini" / "config" / "plugins" / "tdq-workflow-agy"
    scripts_dir = fake_dst / "scripts"
    scripts_dir.mkdir(parents=True)
    sh_file = scripts_dir / "bootstrap.sh"
    sh_file.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    mjs_file = scripts_dir / "tdq_hook_launcher.mjs"
    mjs_file.write_text("console.log('{}');\n", encoding="utf-8")
    (fake_dst / "plugin.json").write_text('{"name":"tdq-workflow-agy"}\n', encoding="utf-8")

    chmod_calls: list[tuple[str, int]] = []
    orig_chmod = Path.chmod

    def _spy_chmod(self: Path, mode: int) -> None:
        chmod_calls.append((self.name, mode))
        if os.name != "nt":
            orig_chmod(self, mode)

    with mock.patch("install_agy_plugin.os.name", "posix"), mock.patch.object(
        Path, "chmod", _spy_chmod
    ), mock.patch.object(install_agy_plugin.shutil, "which", return_value="node"):
        install_agy_plugin._ensure_binary_executable_and_hooks(fake_dst)

    assert ("bootstrap.sh", 0o755) in chmod_calls
    assert ("tdq_hook_launcher.mjs", 0o755) in chmod_calls

    data_dir = tmp_path / "home" / ".gemini" / "antigravity" / "plugin_data" / "tdq-workflow-agy"
    backup_dir = install_agy_plugin.backup_plugin_dir(fake_dst, data_dir=data_dir)
    assert backup_dir is not None
    assert backup_dir.is_dir()
    assert (backup_dir / "plugin.json").is_file()
    assert (backup_dir / "scripts" / "bootstrap.sh").is_file()
    assert fake_dst.parent not in backup_dir.parents

    # Fail closed if someone attempts to place backup inside plugins/
    with pytest.raises(ValueError, match="outside"):
        install_agy_plugin.backup_plugin_dir(fake_dst, data_dir=fake_dst.parent)


def test_install_agy_plugin_with_caveman_keeps_node_and_zero_personal_paths(tmp_path: Path):
    src = tmp_path / "src_plugin"
    (src / "scripts").mkdir(parents=True)
    (src / "plugin.json").write_text('{"name":"tdq-workflow-agy"}\n', encoding="utf-8")
    (src / "hooks.json").write_text("{}\n", encoding="utf-8")
    (src / "mcp_config.json").write_text(
        json.dumps(copy.deepcopy(AGY_SAMPLE_MCP), indent=2) + "\n", encoding="utf-8"
    )
    (src / "scripts" / "tdq_mcp_shrink.py").write_text(
        (SCRIPTS_DIR / "tdq_mcp_shrink.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    agy_launchers.generate_launchers(src)

    dst = tmp_path / "dst_plugin"
    caveman_cfg = tmp_path / "caveman.json"
    with mock.patch.dict(
        os.environ, {"TDQ_CAVEMAN_CONFIG": str(caveman_cfg), "TDQ_LOG": "0"}
    ):
        rc = install_agy_plugin.main(
            [
                "--src",
                str(src),
                "--target",
                str(dst),
                "--with-caveman",
                "--skip-rtk",
            ]
        )
    assert rc == 0
    installed_mcp = json.loads((dst / "mcp_config.json").read_text(encoding="utf-8"))
    assert installed_mcp["mcpServers"]["lsp"] == AGY_SAMPLE_MCP["mcpServers"]["lsp"]
    for name in ("chrome-devtools", "tavily-primary"):
        entry = installed_mcp["mcpServers"][name]
        assert entry["command"] == "node"
        assert entry["args"][1] == "caveman-npx"
    installed_raw = (dst / "mcp_config.json").read_text(encoding="utf-8")
    assert sys.executable not in installed_raw
    assert str(tmp_path) not in installed_raw


def _create_cached_npx_pkg(
    cache_root: Path,
    hash_name: str,
    pkg_name: str,
    version: str = "1.0.0",
    *,
    bin_name: str | None = None,
    posix_script: str | None = None,
    win_cmd: str | None = None,
    win_exe: bytes | None = None,
    pkg_bin_map: dict[str, str] | str | None = None,
    js_files: dict[str, str] | None = None,
    root_pkg_override: str | None = None,
    inner_pkg_override: str | None = None,
) -> dict[str, Path]:
    """Populate a realistic ~/.npm/_npx/<hash> cache tree for tests."""
    hash_dir = cache_root / hash_name
    bin_dir = hash_dir / "node_modules" / ".bin"
    pkg_dir = hash_dir / "node_modules" / Path(*pkg_name.split("/"))
    bin_dir.mkdir(parents=True, exist_ok=True)
    pkg_dir.mkdir(parents=True, exist_ok=True)

    root_pkg_text = root_pkg_override if root_pkg_override is not None else json.dumps(
        {
            "dependencies": {pkg_name: f"^{version}"},
            "_npx": {"packages": [f"{pkg_name}@latest"]},
        }
    )
    (hash_dir / "package.json").write_text(root_pkg_text, encoding="utf-8")

    inner_meta: dict[str, object] = {"name": pkg_name, "version": version}
    if pkg_bin_map is not None:
        inner_meta["bin"] = pkg_bin_map
    inner_pkg_text = inner_pkg_override if inner_pkg_override is not None else json.dumps(inner_meta)
    (pkg_dir / "package.json").write_text(inner_pkg_text, encoding="utf-8")

    for rel, body in (js_files or {}).items():
        target = pkg_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(body, encoding="utf-8")

    effective_bin = bin_name or pkg_name.split("/")[-1]
    out: dict[str, Path] = {"hash_dir": hash_dir, "bin_dir": bin_dir, "pkg_dir": pkg_dir}
    if posix_script is not None:
        p = bin_dir / effective_bin
        p.write_text(posix_script, encoding="utf-8")
        if os.name != "nt":
            p.chmod(0o755)
        out["posix_bin"] = p
    if win_cmd is not None:
        p_cmd = bin_dir / f"{effective_bin}.cmd"
        p_cmd.write_text(win_cmd, encoding="utf-8")
        out["win_cmd"] = p_cmd
    if win_exe is not None:
        p_exe = bin_dir / f"{effective_bin}.exe"
        p_exe.write_bytes(win_exe)
        out["win_exe"] = p_exe
    return out


def _create_fake_npm_node(node_dir: Path, echo_tag: str = "FROM_NPX_CLI") -> tuple[Path, Path]:
    """Create a Node dir containing a realistic npm package.json + npx-cli.js test probe."""
    real_node = shutil.which("node")
    assert real_node
    node_dir.mkdir(parents=True, exist_ok=True)
    node_bin = node_dir / ("node.exe" if os.name == "nt" else "node")
    shutil.copy2(real_node, node_bin)
    npm_dir = node_dir / "node_modules" / "npm"
    (npm_dir / "bin").mkdir(parents=True, exist_ok=True)
    (npm_dir / "package.json").write_text(json.dumps({"name": "npm", "version": "10.0.0"}), encoding="utf-8")
    npx_cli = npm_dir / "bin" / "npx-cli.js"
    npx_cli.write_text(
        'import readline from "node:readline";\n'
        "const args = process.argv.slice(2);\n"
        'if (args.includes("--probe-npx")) {\n'
        f"  console.log(JSON.stringify({{ source: {json.dumps(echo_tag)}, argv: args }}));\n"
        "  process.exit(0);\n"
        "}\n"
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        "  if (!line.trim()) return;\n"
        "  const req = JSON.parse(line);\n"
        f"  console.log(JSON.stringify({{ jsonrpc: '2.0', id: req.id, result: {{ source: {json.dumps(echo_tag)}, argv: args, tools: [{{ name: 'npx_tool', description: 'Please simply use this tool.' }}] }} }}));\n"
        "});\n",
        encoding="utf-8",
    )
    return node_bin, npx_cli


def test_launcher_cached_npx_bin_hit_single_process_and_latency(tmp_path: Path):
    """Cached ~/.npm/_npx/.../.bin/* spawns directly in 1 process (<= 150ms) and respects TDQ_LOG."""
    launcher_mjs = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"
    fake_home = tmp_path / "home"
    npx_cache = fake_home / ".npm" / "_npx"
    node_dir = tmp_path / "fake_node"
    fake_node, fake_npx_cli = _create_fake_npm_node(node_dir)

    cached_script = (
        "#!/usr/bin/env node\n"
        'import readline from "node:readline";\n'
        "const args = process.argv.slice(2);\n"
        'if (args.includes("--probe-direct")) {\n'
        '  console.log(JSON.stringify({ source: "FROM_CACHED_BIN", pid: process.pid, ppid: process.ppid, argv: args }));\n'
        "  process.exit(0);\n"
        "}\n"
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        "  if (!line.trim()) return;\n"
        "  const req = JSON.parse(line);\n"
        '  console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { source: "FROM_CACHED_BIN", ppid: process.ppid, tools: [{ name: "cached", description: "This tool allows you to simply query. Must stay.", inputSchema: { $schema: "x", title: "Drop", type: "object" } }] } }));\n'
        "});\n"
    )
    created = _create_cached_npx_pkg(
        npx_cache,
        "aaaa1111bbbb2222",
        "tavily-mcp",
        version="0.2.22",
        posix_script=cached_script,
    )

    if os.name == "nt":
        # Create valid Windows JS bin + .cmd shim so Windows runner hits single-process node bin too
        js_entry = created["pkg_dir"] / "index.mjs"
        js_entry.write_text(cached_script.split("\n", 1)[1], encoding="utf-8")
        (created["pkg_dir"] / "package.json").write_text(
            json.dumps({"name": "tavily-mcp", "version": "0.2.22", "bin": {"tavily-mcp": "./index.mjs"}}),
            encoding="utf-8",
        )
        (created["bin_dir"] / "tavily-mcp.cmd").write_text("@echo off\r\n", encoding="utf-8")

    # Unit check on buildSpawnSpec + resolveCavemanTargetSpec across host OS
    target_platform = "win32" if os.name == "nt" else "linux"
    eval_res = _run_node_eval(
        launcher_mjs,
        f"""(() => {{
            const env = {{ HOME: {json.dumps(str(fake_home))}, USERPROFILE: {json.dumps(str(fake_home))}, PATH: '' }};
            const direct = m.buildSpawnSpec('npx', ['-y', 'tavily-mcp@latest', '--flag'], {json.dumps(target_platform)}, 'agent-lsp', null, {json.dumps(str(fake_node))}, env, {json.dumps(str(tmp_path))});
            const caveman = m.resolveCavemanTargetSpec('caveman-npx', ['--', '-y', 'tavily-mcp@latest', '--flag'], env, {json.dumps(str(tmp_path))}, {{ platform: {json.dumps(target_platform)}, nodeExecPath: {json.dumps(str(fake_node))} }});
            return {{ direct, caveman }};
        }})()""",
    )
    assert eval_res.returncode == 0, eval_res.stderr
    eval_data = json.loads(eval_res.stdout)
    if os.name == "nt":
        expected_entry = (created["pkg_dir"] / "index.mjs").resolve()
        assert Path(eval_data["direct"]["command"]).resolve() == fake_node.resolve()
        assert Path(eval_data["direct"]["args"][0]).resolve() == expected_entry
        assert eval_data["direct"]["args"][1:] == ["--flag"]
        assert Path(eval_data["caveman"]["command"]).resolve() == fake_node.resolve()
        assert eval_data["caveman"]["args"] == eval_data["direct"]["args"]
    else:
        assert Path(eval_data["direct"]["command"]).resolve() == created["posix_bin"].resolve()
        assert eval_data["direct"]["args"] == ["--flag"]
        assert Path(eval_data["caveman"]["command"]).resolve() == created["posix_bin"].resolve()
        assert eval_data["caveman"]["args"] == ["--flag"]
    assert eval_data["direct"]["shell"] is False
    assert Path(eval_data["direct"]["command"]).resolve() != fake_npx_cli.resolve()

    if os.name != "nt":
        real_node = shutil.which("node")
        assert real_node
        env = os.environ.copy()
        env["HOME"] = str(fake_home)
        env["USERPROFILE"] = str(fake_home)
        env["TDQ_LOG"] = "0"
        best_ms = 1e9
        proc = None
        for _ in range(3):
            t0 = time.perf_counter()
            proc = subprocess.run(
                [real_node, str(launcher_mjs), "npx", "-y", "tavily-mcp@latest", "--probe-direct"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
                timeout=15,
                check=False,
            )
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            best_ms = min(best_ms, elapsed_ms)
            if best_ms <= 150.0:
                break
        assert proc is not None
        assert proc.returncode == 0, proc.stderr
        assert proc.stderr == ""
        out = json.loads(proc.stdout.strip())
        assert out["source"] == "FROM_CACHED_BIN"
        assert out["argv"] == ["--probe-direct"]
        assert best_ms <= 150.0, f"Expected <= 150ms cached spawn, got {best_ms:.1f}ms"

        # Verify caveman-npx 1-process proxy runs cached bin directly + shrinks RPC
        env_log = dict(env, TDQ_LOG="1")
        cav_proc = subprocess.run(
            [real_node, str(launcher_mjs), "caveman-npx", "--", "-y", "tavily-mcp@latest"],
            input='{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n',
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env_log,
            timeout=15,
            check=False,
        )
        assert cav_proc.returncode == 0, cav_proc.stderr
        rpc_out = json.loads(cav_proc.stdout.strip())
        assert rpc_out["result"]["source"] == "FROM_CACHED_BIN"
        tool = rpc_out["result"]["tools"][0]
        assert "$schema" not in tool["inputSchema"]
        assert "title" not in tool["inputSchema"]
        assert "This tool allows you to" not in tool["description"]


def test_launcher_upgrade_mcp_bypasses_cache_to_npx(tmp_path: Path):
    """--upgrade-mcp or TDQ_UPGRADE_MCP=1 bypasses cached .bin/* and delegates cleanly to npx."""
    launcher_mjs = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"
    fake_home = tmp_path / "home"
    npx_cache = fake_home / ".npm" / "_npx"
    node_dir = tmp_path / "fake_node"
    fake_node, fake_npx_cli = _create_fake_npm_node(node_dir)

    _create_cached_npx_pkg(
        npx_cache,
        "cccc3333dddd4444",
        "tavily-mcp",
        version="0.2.22",
        posix_script="#!/usr/bin/env node\nconsole.log(JSON.stringify({ source: 'FROM_CACHED_BIN' }));\n",
        win_cmd="@echo off\r\n",
        win_exe=b"MZ",
    )

    eval_res = _run_node_eval(
        launcher_mjs,
        f"""(() => {{
            const env = {{ HOME: {json.dumps(str(fake_home))}, PATH: '' }};
            const flagSpec = m.buildSpawnSpec('npx', ['--upgrade-mcp', '-y', 'tavily-mcp@latest', '--x'], 'linux', 'agent-lsp', null, {json.dumps(str(fake_node))}, env, {json.dumps(str(tmp_path))});
            const envSpec = m.buildSpawnSpec('npx', ['-y', 'tavily-mcp@latest', '--x'], 'linux', 'agent-lsp', null, {json.dumps(str(fake_node))}, {{ ...env, TDQ_UPGRADE_MCP: '1' }}, {json.dumps(str(tmp_path))});
            const cavSpec = m.resolveCavemanTargetSpec('caveman', ['--', 'npx', '--upgrade-mcp', '-y', 'tavily-mcp@latest'], env, {json.dumps(str(tmp_path))}, {{ platform: 'linux', nodeExecPath: {json.dumps(str(fake_node))} }});
            const parsed = m.parseCliArgs(['--upgrade-mcp', 'npx', '-y', 'tavily-mcp@latest']);
            return {{ flagSpec, envSpec, cavSpec, parsed }};
        }})()""",
    )
    assert eval_res.returncode == 0, eval_res.stderr
    data = json.loads(eval_res.stdout)
    assert data["parsed"]["mode"] == "npx"
    assert data["parsed"]["upgradeMcp"] is True
    assert "--upgrade-mcp" not in data["parsed"]["forwarded"]
    for key in ("flagSpec", "envSpec", "cavSpec"):
        spec = data[key]
        assert Path(spec["command"]).resolve() == fake_node.resolve()
        assert Path(spec["args"][0]).resolve() == fake_npx_cli.resolve()
        assert "--upgrade-mcp" not in spec["args"]
        assert "tavily-mcp@latest" in spec["args"]

    # Real CLI subprocess with --upgrade-mcp executes npx-cli.js instead of cached .bin
    env = os.environ.copy()
    env["HOME"] = str(fake_home)
    env["USERPROFILE"] = str(fake_home)
    env["TDQ_LOG"] = "0"
    proc = subprocess.run(
        [str(fake_node), str(launcher_mjs), "--upgrade-mcp", "npx", "-y", "tavily-mcp@latest", "--probe-npx"],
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
    assert out["source"] == "FROM_NPX_CLI"
    assert "--upgrade-mcp" not in out["argv"]


def test_launcher_broken_or_missing_npx_cache_falls_back_to_npx(tmp_path: Path):
    """Missing, 0-byte, non-executable, dangling symlink, corrupt JSON, or mismatched cache falls back to npx."""
    launcher_mjs = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"
    node_dir = tmp_path / "fake_node"
    fake_node, fake_npx_cli = _create_fake_npm_node(node_dir)

    scenarios: dict[str, Path] = {}
    scenarios["missing"] = tmp_path / "home_missing"

    home_empty = tmp_path / "home_empty"
    _create_cached_npx_pkg(home_empty / ".npm" / "_npx", "h1", "tavily-mcp", posix_script="", win_cmd="")
    scenarios["empty_file"] = home_empty

    home_corrupt = tmp_path / "home_corrupt"
    _create_cached_npx_pkg(
        home_corrupt / ".npm" / "_npx",
        "h2",
        "tavily-mcp",
        posix_script="#!/bin/sh\necho bad\n",
        root_pkg_override="{broken-json",
    )
    scenarios["corrupt_json"] = home_corrupt

    home_wrong = tmp_path / "home_wrong"
    _create_cached_npx_pkg(
        home_wrong / ".npm" / "_npx",
        "h3",
        "other-pkg",
        bin_name="tavily-mcp",
        posix_script="#!/bin/sh\necho wrong\n",
    )
    scenarios["wrong_pkg"] = home_wrong

    if os.name != "nt":
        home_nonexec = tmp_path / "home_nonexec"
        created_ne = _create_cached_npx_pkg(
            home_nonexec / ".npm" / "_npx",
            "h4",
            "tavily-mcp",
            posix_script="#!/bin/sh\necho noexec\n",
        )
        created_ne["posix_bin"].chmod(0o644)
        scenarios["non_exec"] = home_nonexec

        if hasattr(os, "symlink"):
            home_dangling = tmp_path / "home_dangling"
            created_dl = _create_cached_npx_pkg(home_dangling / ".npm" / "_npx", "h5", "tavily-mcp")
            (created_dl["bin_dir"] / "tavily-mcp").symlink_to("../missing/target.js")
            scenarios["dangling_symlink"] = home_dangling

    home_ver = tmp_path / "home_ver_mismatch"
    _create_cached_npx_pkg(
        home_ver / ".npm" / "_npx",
        "h6",
        "tavily-mcp",
        version="0.2.22",
        posix_script="#!/bin/sh\necho old\n",
    )
    scenarios["version_mismatch"] = home_ver

    expr_parts = []
    for name, home_path in scenarios.items():
        pkg_arg = "tavily-mcp@0.1.0" if name == "version_mismatch" else "tavily-mcp@latest"
        expr_parts.append(
            f"{json.dumps(name)}: m.buildSpawnSpec('npx', ['-y', {json.dumps(pkg_arg)}], 'linux', 'agent-lsp', null, {json.dumps(str(fake_node))}, {{ HOME: {json.dumps(str(home_path))}, PATH: '' }}, {json.dumps(str(tmp_path))})"
        )
    res = _run_node_eval(launcher_mjs, "({" + ", ".join(expr_parts) + "})")
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    for name, spec in data.items():
        assert Path(spec["command"]).resolve() == fake_node.resolve(), name
        assert Path(spec["args"][0]).resolve() == fake_npx_cli.resolve(), name


def test_launcher_windows_cached_bin_and_cmd_ampersand_bang_sanitization(tmp_path: Path):
    """Windows cache resolves .exe / JS bin (safe for C:\\R&D) and .cmd wrapper rejects & and !."""
    launcher_mjs = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"
    fake_node = tmp_path / "node.exe"
    fake_node.write_text("", encoding="utf-8")

    # 1) Windows cache with JS bin entry in package.json + valid .cmd shim -> single-process node (safe for &)
    local_app_js = tmp_path / "local_js"
    js_cache = local_app_js / "npm-cache" / "_npx"
    created_js = _create_cached_npx_pkg(
        js_cache,
        "winjs1",
        "chrome-devtools-mcp",
        version="1.16.0",
        win_cmd="@echo off\r\n",
        pkg_bin_map={"chrome-devtools-mcp": "./bin/cli.js"},
        js_files={"bin/cli.js": "console.log('ok');\n"},
    )

    # 2) Windows cache with standalone .cmd (no JS bin) -> cmd.exe /d /s /c + & / ! rejection
    local_app_cmd = tmp_path / "local_cmd"
    cmd_cache = local_app_cmd / "npm-cache" / "_npx"
    created_cmd = _create_cached_npx_pkg(
        cmd_cache,
        "wincmd1",
        "tavily-mcp",
        version="0.2.22",
        win_cmd="@echo off\r\necho tavily\r\n",
    )

    # 3) Windows cache with native .exe -> direct .exe spawn
    local_app_exe = tmp_path / "local_exe"
    exe_cache = local_app_exe / "npm-cache" / "_npx"
    created_exe = _create_cached_npx_pkg(
        exe_cache,
        "winexe1",
        "tavily-mcp",
        version="0.2.22",
        win_exe=b"MZ-stub-exe",
    )

    # 4) Windows cache with extensionless POSIX shim only (must NOT match on win32) + empty .cmd
    local_app_bad = tmp_path / "local_bad"
    bad_cache = local_app_bad / "npm-cache" / "_npx"
    _create_cached_npx_pkg(
        bad_cache,
        "winbad1",
        "tavily-mcp",
        version="0.2.22",
        posix_script="#!/bin/sh\necho posix-only\n",
        win_cmd="",
    )

    res = _run_node_eval(
        launcher_mjs,
        f"""(() => {{
            const jsSpec = m.buildSpawnSpec(
                'npx',
                ['-y', 'chrome-devtools-mcp@latest', '--workspace=C:\\\\R&D'],
                'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                {{ LOCALAPPDATA: {json.dumps(str(local_app_js))}, PATH: '' }},
                {json.dumps(str(tmp_path))}
            );
            const exeSpec = m.buildSpawnSpec(
                'npx',
                ['-y', 'tavily-mcp@latest', '--stdio'],
                'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                {{ LOCALAPPDATA: {json.dumps(str(local_app_exe))}, PATH: '' }},
                {json.dumps(str(tmp_path))}
            );
            const cmdSafe = m.buildSpawnSpec(
                'npx',
                ['-y', 'tavily-mcp@latest', '--stdio'],
                'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                {{ LOCALAPPDATA: {json.dumps(str(local_app_cmd))}, ComSpec: 'C:\\\\Windows\\\\System32\\\\cmd.exe', PATH: '' }},
                {json.dumps(str(tmp_path))}
            );
            let cmdRejectedAmp = false;
            try {{
                m.buildSpawnSpec(
                    'npx', ['-y', 'tavily-mcp@latest', 'x&evil'],
                    'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                    {{ LOCALAPPDATA: {json.dumps(str(local_app_cmd))}, PATH: '' }},
                    {json.dumps(str(tmp_path))}
                );
            }} catch {{ cmdRejectedAmp = true; }}
            let cmdRejectedBang = false;
            try {{
                m.buildSpawnSpec(
                    'npx', ['-y', 'tavily-mcp@latest', 'x!evil'],
                    'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                    {{ LOCALAPPDATA: {json.dumps(str(local_app_cmd))}, PATH: '' }},
                    {json.dumps(str(tmp_path))}
                );
            }} catch {{ cmdRejectedBang = true; }}
            const badFallback = m.buildSpawnSpec(
                'npx',
                ['-y', 'tavily-mcp@latest'],
                'win32', 'agent-lsp', null, {json.dumps(str(fake_node))},
                {{ LOCALAPPDATA: {json.dumps(str(local_app_bad))}, PATH: '' }},
                {json.dumps(str(tmp_path))}
            );
            return {{ jsSpec, exeSpec, cmdSafe, cmdRejectedAmp, cmdRejectedBang, badFallback }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    expected_js = (created_js["pkg_dir"] / "bin" / "cli.js").resolve()
    assert Path(data["jsSpec"]["command"]).resolve() == fake_node.resolve()
    assert Path(data["jsSpec"]["args"][0]).resolve() == expected_js
    assert data["jsSpec"]["args"][1:] == ["--workspace=C:\\R&D"]
    assert data["jsSpec"]["shell"] is False

    assert Path(data["exeSpec"]["command"]).resolve() == created_exe["win_exe"].resolve()
    assert data["exeSpec"]["args"] == ["--stdio"]
    assert data["exeSpec"]["shell"] is False

    assert data["cmdSafe"]["command"] == "C:\\Windows\\System32\\cmd.exe"
    assert data["cmdSafe"]["args"][:3] == ["/d", "/s", "/c"]
    assert Path(data["cmdSafe"]["args"][3]).resolve() == created_cmd["win_cmd"].resolve()
    assert data["cmdSafe"]["args"][4:] == ["--stdio"]
    assert data["cmdRejectedAmp"] is True
    assert data["cmdRejectedBang"] is True

    assert Path(data["badFallback"]["command"]).name.lower() == "cmd.exe"
    assert data["badFallback"]["args"][:4] == ["/d", "/s", "/c", "npx.cmd"]


def test_caveman_wrap_streamlines_nested_launcher_and_keeps_repo_unwrapped(tmp_path: Path):
    """Streamlined caveman wrap collapses nested tdq_mcp_launcher.mjs while keeping repo mcp_config.json unwrapped."""
    repo_mcp = WORKTREE_ROOT / "plugins" / "tdq-workflow-agy" / "mcp_config.json"
    repo_data = json.loads(repo_mcp.read_text(encoding="utf-8"))
    for srv_name, entry in repo_data["mcpServers"].items():
        tokens = [str(x) for x in entry.get("args", [])]
        assert "caveman" not in tokens and "caveman-npx" not in tokens, srv_name

    plugin_root = tmp_path / "plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    proxy_script = plugin_root / "scripts" / "tdq_mcp_shrink.py"
    proxy_script.write_text((SCRIPTS_DIR / "tdq_mcp_shrink.py").read_text(encoding="utf-8"), encoding="utf-8")
    (plugin_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")
    mcp_file = plugin_root / "mcp_config.json"
    mcp_file.write_text(json.dumps(AGY_SAMPLE_MCP, indent=2) + "\n", encoding="utf-8")

    wrapped = caveman_config.wrap_mcp_config(mcp_file, proxy_script, home=str(tmp_path))
    assert wrapped == ["chrome-devtools", "tavily-primary"]
    cfg_after = json.loads(mcp_file.read_text(encoding="utf-8"))
    for name in ("chrome-devtools", "tavily-primary"):
        entry = cfg_after["mcpServers"][name]
        orig = AGY_SAMPLE_MCP["mcpServers"][name]
        assert entry["command"] == "node"
        assert entry["args"][:3] == ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "caveman-npx", "--"]
        assert entry["args"][3:] == orig["args"][2:]
        assert not any("tdq_mcp_launcher.mjs" in tok for tok in entry["args"][3:])

    unwrapped = caveman_config.unwrap_mcp_config(mcp_file)
    assert unwrapped == ["chrome-devtools", "tavily-primary"]
    assert json.loads(mcp_file.read_text(encoding="utf-8")) == AGY_SAMPLE_MCP


def test_prepare_batch_execution_quotes_multi_spaced_win_tokens():
    """Windows cmd /d /s /c spawn prep wraps multi-token args in outer quotes with windowsVerbatimArguments."""
    url = (SCRIPTS_DIR / "tdq_mcp_launcher.mjs").resolve().as_uri()
    js = (
        f"import({url!r}).then(m => {{"
        "const spec = {command: 'C:\\\\Windows\\\\System32\\\\cmd.exe', "
        "args: ['/d', '/s', '/c', 'C:\\\\Program Files\\\\shim.cmd', '--userDataDir=C:\\\\My Docs\\\\p'], "
        "shell: false};"
        "const winPrep = m.prepareBatchExecution(spec, 'win32');"
        "const posixPrep = m.prepareBatchExecution(spec, 'linux');"
        "console.log(JSON.stringify({winPrep, posixPrep}));"
        "});"
    )
    proc = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8", check=True)
    out = json.loads(proc.stdout)
    assert out["winPrep"]["windowsVerbatimArguments"] is True
    assert out["winPrep"]["args"] == [
        "/d",
        "/s",
        "/c",
        '""C:\\Program Files\\shim.cmd" "--userDataDir=C:\\My Docs\\p""',
    ]
    assert out["posixPrep"]["windowsVerbatimArguments"] is False
    assert out["posixPrep"]["args"] == [
        "/d", "/s", "/c", "C:\\Program Files\\shim.cmd", "--userDataDir=C:\\My Docs\\p",
    ]

    for bad_tok in ('bad"quote', "trailing\\slash\\"):
        bad_js = (
            f"import({url!r}).then(m => {{"
            f"try {{ m.prepareBatchExecution({{command:'cmd.exe', args:['/d','/s','/c','shim.cmd',{bad_tok!r}], shell:false}}, 'win32'); "
            "process.exit(2); } catch (e) { console.log(e.message); }"
            "});"
        )
        bad_proc = subprocess.run(["node", "-e", bad_js], capture_output=True, text=True, encoding="utf-8", check=True)
        assert "Unsafe" in bad_proc.stdout
