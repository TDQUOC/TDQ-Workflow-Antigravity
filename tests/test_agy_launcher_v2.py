#!/usr/bin/env python3
"""Behavior tests for T1.3: Windows PATH/cmd launcher fixes and GEMINI.md cleanup."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

WORKSPACE = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = WORKSPACE / "scripts"
LAUNCHER_MJS = SCRIPTS_DIR / "tdq_mcp_launcher.mjs"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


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


def test_build_child_env_win32_path_case_insensitive_no_duplicates(tmp_path: Path) -> None:
    """buildChildEnv on win32 merges Path/PATH/path cleanly into a single PATH key."""
    assert LAUNCHER_MJS.is_file(), f"Missing launcher at {LAUNCHER_MJS}"
    fake_home = str(tmp_path / "home")

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const single = m.buildChildEnv(
                {{ Path: "C:\\\\Windows;C:\\\\npm" }},
                {json.dumps(fake_home)},
                "win32"
            );
            const mixed = m.buildChildEnv(
                {{ Path: "C:\\\\Windows;C:\\\\npm", PATH: "C:\\\\npm;C:\\\\Tools", path: "C:\\\\Py312" }},
                {json.dumps(fake_home)},
                "win32"
            );
            return {{
                singleKeys: Object.keys(single).filter((k) => k.toLowerCase() === "path"),
                singlePath: single.PATH,
                mixedKeys: Object.keys(mixed).filter((k) => k.toLowerCase() === "path"),
                mixedPath: mixed.PATH,
            }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert data["singleKeys"] == ["PATH"]
    single_entries = data["singlePath"].split(";")
    assert "C:\\Windows" in single_entries
    assert "C:\\npm" in single_entries

    assert data["mixedKeys"] == ["PATH"]
    mixed_entries = data["mixedPath"].split(";")
    for expected in ("C:\\Windows", "C:\\npm", "C:\\Tools", "C:\\Py312"):
        assert expected in mixed_entries
    assert [e.lower() for e in mixed_entries].count("c:\\npm") == 1


def test_build_spawn_spec_win32_cmd_and_bat_guard(tmp_path: Path) -> None:
    """buildSpawnSpec wraps .cmd/.bat executables through cmd.exe /d /s /c on win32."""
    assert LAUNCHER_MJS.is_file(), f"Missing launcher at {LAUNCHER_MJS}"
    res = _run_node_eval(
        LAUNCHER_MJS,
        """({
            cavemanCmd: m.buildSpawnSpec(
                "caveman",
                ["--", "npx", "-y", "tavily-mcp"],
                "win32",
                "agent-lsp",
                { command: "C:\\\\shims\\\\python3.cmd", prefix: [] }
            ),
            cavemanBat: m.buildSpawnSpec(
                "caveman",
                ["--", "npx", "-y", "tavily-mcp"],
                "win32",
                "agent-lsp",
                { command: "C:\\\\shims\\\\python3.BAT", prefix: ["-3"] }
            ),
            cavemanExe: m.buildSpawnSpec(
                "caveman",
                ["--", "npx", "-y", "tavily-mcp"],
                "win32",
                "agent-lsp",
                { command: "C:\\\\Python312\\\\python.exe", prefix: [] }
            ),
            lspCmd: m.buildSpawnSpec(
                "lsp",
                ["--stdio"],
                "win32",
                "C:\\\\shims\\\\agent-lsp.cmd"
            ),
            cavemanLinux: m.buildSpawnSpec(
                "caveman",
                ["--", "npx", "-y", "tavily-mcp"],
                "linux",
                "agent-lsp",
                { command: "/usr/bin/python3.cmd", prefix: [] }
            ),
        })""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    cmd_spec = data["cavemanCmd"]
    assert cmd_spec["command"].lower().endswith("cmd.exe")
    assert cmd_spec["args"][:4] == ["/d", "/s", "/c", "C:\\shims\\python3.cmd"]
    assert "-u" in cmd_spec["args"]
    assert cmd_spec["args"][-4:] == ["--", "npx", "-y", "tavily-mcp"]
    assert cmd_spec["shell"] is False

    bat_spec = data["cavemanBat"]
    assert bat_spec["command"].lower().endswith("cmd.exe")
    assert bat_spec["args"][:5] == ["/d", "/s", "/c", "C:\\shims\\python3.BAT", "-3"]
    assert bat_spec["shell"] is False

    exe_spec = data["cavemanExe"]
    assert exe_spec["command"] == "C:\\Python312\\python.exe"
    assert exe_spec["args"][0] == "-u"
    assert exe_spec["shell"] is False

    lsp_spec = data["lspCmd"]
    assert lsp_spec["command"].lower().endswith("cmd.exe")
    assert lsp_spec["args"] == ["/d", "/s", "/c", "C:\\shims\\agent-lsp.cmd", "--stdio"]
    assert lsp_spec["shell"] is False

    linux_spec = data["cavemanLinux"]
    assert linux_spec["command"] == "/usr/bin/python3.cmd"
    assert linux_spec["shell"] is False


def test_strip_tdq_block_from_gemini_md_preserves_personal_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """strip_tdq_block_from_gemini_md removes TDQ block cleanly while keeping user content."""
    import tdq_setup

    monkeypatch.setenv("TDQ_LOG", "0")
    gemini_md = tmp_path / "GEMINI.md"
    gemini_md.write_text(
        "<!-- TDQ:TOOLS -->\n"
        "## Legacy TDQ Block\n"
        "- Old 8.4 KB rule text\n"
        "<!-- /TDQ:TOOLS -->\n\n"
        "## Ngôn ngữ trong chat\n"
        "- Luôn trình bày bằng tiếng Việt.\n",
        encoding="utf-8",
    )

    changed_first = tdq_setup.strip_tdq_block_from_gemini_md(gemini_md)
    assert changed_first is True
    cleaned = gemini_md.read_text(encoding="utf-8")
    assert "<!-- TDQ:TOOLS -->" not in cleaned
    assert "<!-- /TDQ:TOOLS -->" not in cleaned
    assert "Legacy TDQ Block" not in cleaned
    assert cleaned == "## Ngôn ngữ trong chat\n- Luôn trình bày bằng tiếng Việt.\n"

    # Second call must be an idempotent no-op
    changed_second = tdq_setup.strip_tdq_block_from_gemini_md(gemini_md)
    assert changed_second is False
    assert gemini_md.read_text(encoding="utf-8") == cleaned


def test_strip_tdq_block_positions_middle_bottom_and_only_block(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """strip_tdq_block_from_gemini_md handles bottom, middle, and block-only files cleanly."""
    import tdq_setup

    monkeypatch.setenv("TDQ_LOG", "0")

    bottom_md = tmp_path / "bottom.md"
    bottom_md.write_text(
        "## Ngôn ngữ trong chat\n- Luôn trình bày bằng tiếng Việt.\n\n"
        "<!-- TDQ:TOOLS -->\nlegacy\n<!-- /TDQ:TOOLS -->\n",
        encoding="utf-8",
    )
    assert tdq_setup.strip_tdq_block_from_gemini_md(bottom_md) is True
    assert bottom_md.read_text(encoding="utf-8") == (
        "## Ngôn ngữ trong chat\n- Luôn trình bày bằng tiếng Việt.\n"
    )

    middle_md = tmp_path / "middle.md"
    middle_md.write_text(
        "# Personal Top\n\n<!-- TDQ:TOOLS -->\nlegacy\n<!-- /TDQ:TOOLS -->\n\n## Personal Bottom\n",
        encoding="utf-8",
    )
    assert tdq_setup.strip_tdq_block_from_gemini_md(middle_md) is True
    assert middle_md.read_text(encoding="utf-8") == "# Personal Top\n\n## Personal Bottom\n"

    only_md = tmp_path / "only.md"
    only_md.write_text("<!-- TDQ:TOOLS -->\nlegacy\n<!-- /TDQ:TOOLS -->\n", encoding="utf-8")
    assert tdq_setup.strip_tdq_block_from_gemini_md(only_md) is True
    assert only_md.read_text(encoding="utf-8") == ""


def test_strip_tdq_block_personal_only_and_missing_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Personal-only GEMINI.md and missing file both return False without mutation."""
    import tdq_setup

    monkeypatch.setenv("TDQ_LOG", "0")
    missing = tmp_path / "does_not_exist.md"
    assert tdq_setup.strip_tdq_block_from_gemini_md(missing) is False
    assert not missing.exists()

    personal = tmp_path / "GEMINI.md"
    original_text = "## Ngôn ngữ trong chat\n- Luôn trình bày bằng tiếng Việt.\n"
    personal.write_text(original_text, encoding="utf-8")
    before_stat = personal.stat()

    assert tdq_setup.strip_tdq_block_from_gemini_md(personal) is False
    assert personal.read_text(encoding="utf-8") == original_text
    assert personal.stat().st_mtime_ns == before_stat.st_mtime_ns


def test_agy_pin_flow_strips_instead_of_injecting_and_respects_tdq_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """pin_agy_gemini_md strips legacy TDQ blocks, never injects 8.4 KB, and honors TDQ_LOG."""
    import tdq_setup

    gemini_dir = tmp_path / ".gemini"
    gemini_dir.mkdir(parents=True)
    gemini_md = gemini_dir / "GEMINI.md"
    gemini_md.write_text(
        "<!-- TDQ:TOOLS -->\nlegacy\n<!-- /TDQ:TOOLS -->\n\n"
        "## Ngôn ngữ trong chat\n- Luôn trình bày bằng tiếng Việt.\n",
        encoding="utf-8",
    )

    # TDQ_LOG=1 emits ISO-8601 timestamped stderr log
    monkeypatch.setenv("TDQ_LOG", "1")
    assert tdq_setup.pin_agy_gemini_md(str(gemini_md)) is True
    err_on = capsys.readouterr().err
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", err_on)
    cleaned = gemini_md.read_text(encoding="utf-8")
    assert "<!-- TDQ:TOOLS -->" not in cleaned
    assert "tiếng Việt" in cleaned

    # Calling again with TDQ_LOG=0 produces zero stderr and never injects TDQ block
    monkeypatch.setenv("TDQ_LOG", "0")
    gemini_md.write_text(
        "<!-- TDQ:TOOLS -->\nlegacy2\n<!-- /TDQ:TOOLS -->\n\n## Personal\n",
        encoding="utf-8",
    )
    assert tdq_setup.strip_tdq_block_from_gemini_md(gemini_md) is True
    assert capsys.readouterr().err == ""

    # Clean GEMINI.md must not request pin_gemini_md action
    info = tdq_setup._inspect_gemini_md(tmp_path)
    assert info["pinned"] is False
    assert info["clean"] is True
    actions = tdq_setup._build_manifest_actions(
        {"ok": True},
        info,
        rtk_ok=True,
        caveman_info={"active": True},
        archify_info={"ready": True},
        cdp_plugin={"enabled": True},
        tree_sitter_info={"installed": True},
    )
    assert all(a["id"] != "pin_gemini_md" for a in actions)


def test_t11_resolve_available_drives_win32_and_posix() -> None:
    """resolveAvailableDrives probes A:\\..Z:\\ on win32 and / on POSIX synchronously."""
    res = _run_node_eval(
        LAUNCHER_MJS,
        """(() => {
            const winDrives = m.resolveAvailableDrives("win32", (p) => {
                if (p === "C:\\\\" || p === "D:\\\\" || p === "Z:\\\\") {
                    return { isDirectory: () => true };
                }
                throw Object.assign(new Error("ENOENT"), { code: "ENOENT" });
            });
            const posixOk = m.resolveAvailableDrives("linux", (p) => {
                if (p === "/") return { isDirectory: () => true };
                throw new Error("ENOENT");
            });
            const posixMissing = m.resolveAvailableDrives("darwin", () => {
                throw new Error("ENOENT");
            });
            return { winDrives, posixOk, posixMissing };
        })()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["winDrives"] == ["C:/", "D:/", "Z:/"]
    assert data["posixOk"] == ["/"]
    assert data["posixMissing"] == []


def test_t11_load_chrome_devtools_config_defaults_override_corrupt_and_log(tmp_path: Path) -> None:
    """loadChromeDevtoolsConfig handles defaults, override, banned flags, corrupt JSON, and TDQ_LOG."""
    expected_defaults = [
        "--acceptInsecureCerts",
        "--experimentalIncludeAllPages",
        "--categoryNetworkMocks",
        "--categoryExtensions",
        "--experimentalVision",
        "--no-usage-statistics",
    ]
    missing_path = tmp_path / "missing.json"
    corrupt_path = tmp_path / "corrupt.json"
    corrupt_path.write_text("{not-valid-json", encoding="utf-8")
    custom_path = tmp_path / "custom.json"
    custom_path.write_text(
        json.dumps({
            "workspace_mode": "safe_drives_plus_cwd",
            "workspaces": [str(tmp_path / "ws1")],
            "extra_args": [
                "--acceptInsecureCerts",
                "--memoryDebugging",
                "--allowUnrestrictedPaths",
                "--headless",
            ],
            "profile_mode": "isolated",
        }),
        encoding="utf-8",
    )

    res_silent = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const defCfg = m.loadChromeDevtoolsConfig(
                {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(missing_path))}, TDQ_LOG: "0" }},
                {json.dumps(str(tmp_path))}
            );
            const corruptCfg = m.loadChromeDevtoolsConfig(
                {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(corrupt_path))}, TDQ_LOG: "0" }},
                {json.dumps(str(tmp_path))}
            );
            const customCfg = m.loadChromeDevtoolsConfig(
                {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(custom_path))}, TDQ_LOG: "0" }},
                {json.dumps(str(tmp_path))}
            );
            return {{ defCfg, corruptCfg, customCfg }};
        }})()""",
        env_extra={"TDQ_LOG": "0"},
    )
    assert res_silent.returncode == 0, res_silent.stderr
    assert res_silent.stderr == ""
    data = json.loads(res_silent.stdout)
    for cfg in (data["defCfg"], data["corruptCfg"]):
        assert cfg["workspace_mode"] == "all_drives"
        assert cfg["workspaces"] == []
        assert cfg["extra_args"] == expected_defaults
        assert cfg["profile_mode"] == "isolated_when_locked"
        assert "--memoryDebugging" not in cfg["extra_args"]
        assert "--allowUnrestrictedPaths" not in cfg["extra_args"]

    assert data["customCfg"]["workspace_mode"] == "safe_drives_plus_cwd"
    assert data["customCfg"]["workspaces"] == [str(tmp_path / "ws1")]
    assert data["customCfg"]["extra_args"] == ["--acceptInsecureCerts", "--headless"]
    assert data["customCfg"]["profile_mode"] == "isolated"

    res_logged = _run_node_eval(
        LAUNCHER_MJS,
        f"m.loadChromeDevtoolsConfig({{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(corrupt_path))} }}, {json.dumps(str(tmp_path))})",
        env_extra={"TDQ_LOG": "1"},
    )
    assert res_logged.returncode == 0
    assert re.search(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] tdq_mcp_launcher:", res_logged.stderr)


def test_t11_inject_chrome_devtools_args_modes_dedupe_and_disable(tmp_path: Path) -> None:
    """injectChromeDevtoolsArgs honors workspace modes, dedupe, caveman args, and TDQ_CHROME_DEVTOOLS_CONFIG=0."""
    home_dir = tmp_path / "home"
    (home_dir / "Downloads").mkdir(parents=True)
    (home_dir / "Documents").mkdir(parents=True)
    ws_ok = tmp_path / "ws_ok"
    ws_ok.mkdir()
    ws_missing = tmp_path / "ws_missing"
    cwd_dir = tmp_path / "proj"
    cwd_dir.mkdir()

    safe_cfg = tmp_path / "safe.json"
    safe_cfg.write_text(json.dumps({"workspace_mode": "safe_drives_plus_cwd", "profile_mode": "shared"}), encoding="utf-8")
    scoped_cfg = tmp_path / "scoped.json"
    scoped_cfg.write_text(
        json.dumps({"workspace_mode": "scoped", "workspaces": [str(ws_ok), str(ws_missing)], "profile_mode": "shared"}),
        encoding="utf-8",
    )
    cwd_cfg = tmp_path / "cwd.json"
    cwd_cfg.write_text(json.dumps({"workspace_mode": "cwd", "workspaces": [str(ws_ok)], "profile_mode": "shared"}), encoding="utf-8")

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const statWin = (p) => {{
                if (p === "C:\\\\" || p === "D:\\\\") return {{ isDirectory: () => true }};
                throw new Error("ENOENT");
            }};
            const disabled = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest"],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: "0" }}, cwd: "/tmp/p" }}
            );
            const nonChrome = m.injectChromeDevtoolsArgs(
                ["-y", "tavily-mcp@latest"],
                {{ env: {{}}, cwd: "/tmp/p" }}
            );
            const allDrives = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", "--filesystemRoot=D:/", "--workspace=C:/Work/App", "--acceptInsecureCerts"],
                {{
                    env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(tmp_path / 'none.json'))} }},
                    platform: "win32",
                    cwd: "C:/Work/App",
                    statFn: statWin,
                }}
            );
            const safeWin = m.injectChromeDevtoolsArgs(
                ["--", "node", "/p/tdq_mcp_launcher.mjs", "npx", "-y", "chrome-devtools-mcp@latest"],
                {{
                    env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(safe_cfg))} }},
                    homeDir: {json.dumps(str(home_dir))},
                    platform: "win32",
                    cwd: {json.dumps(str(cwd_dir))},
                    statFn: (p) => {{
                        if (p === "C:\\\\" || p === "D:\\\\") return {{ isDirectory: () => true }};
                        return fsExists(p);
                    }},
                }}
            );
            function fsExists(p) {{
                if (p.endsWith("Downloads") || p.endsWith("Documents") || p.endsWith("ws_ok") || p.endsWith("proj")) {{
                    return {{ isDirectory: () => true }};
                }}
                throw new Error("ENOENT");
            }}
            const scoped = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest"],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(scoped_cfg))} }}, cwd: {json.dumps(str(cwd_dir))} }}
            );
            const cwdOnly = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest"],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cwd_cfg))} }}, cwd: {json.dumps(str(cwd_dir))} }}
            );
            return {{ disabled, nonChrome, allDrives, safeWin, scoped, cwdOnly }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert data["disabled"] == ["-y", "chrome-devtools-mcp@latest"]
    assert data["nonChrome"] == ["-y", "tavily-mcp@latest"]

    assert data["allDrives"].count("--acceptInsecureCerts") == 1
    assert "--workspace=C:/" in data["allDrives"]
    assert "--workspace=D:/" not in data["allDrives"]  # already covered by --filesystemRoot=D:/
    assert data["allDrives"].count("--workspace=C:/Work/App") == 1
    assert "--no-usage-statistics" in data["allDrives"]
    assert "--memoryDebugging" not in data["allDrives"]
    assert "--allowUnrestrictedPaths" not in data["allDrives"]

    assert "--workspace=C:/" not in data["safeWin"]
    assert "--workspace=D:/" in data["safeWin"]
    assert f"--workspace={home_dir / 'Downloads'}" in data["safeWin"]
    assert f"--workspace={home_dir / 'Documents'}" in data["safeWin"]
    assert f"--workspace={home_dir / 'Desktop'}" not in data["safeWin"]
    assert f"--workspace={cwd_dir}" in data["safeWin"]

    assert f"--workspace={ws_ok}" in data["scoped"]
    assert f"--workspace={ws_missing}" not in data["scoped"]
    assert f"--workspace={cwd_dir}" in data["scoped"]

    assert [a for a in data["cwdOnly"] if a.startswith("--workspace=")] == [f"--workspace={cwd_dir}"]


def test_t11_windows_node_dirs_realpath_ampersand_and_explicit_cwd(tmp_path: Path) -> None:
    """Windows Node dirs, symlink realpathSync npx-cli.js, '&' safe Node spawn, and explicit cwd."""
    real_node_root = tmp_path / "real_node_install"
    real_bin = real_node_root / "bin"
    real_bin.mkdir(parents=True)
    real_node = real_bin / "node"
    real_node.write_text("", encoding="utf-8")
    real_npx_cli = real_node_root / "lib" / "node_modules" / "npm" / "bin" / "npx-cli.js"
    real_npx_cli.parent.mkdir(parents=True)
    real_npx_cli.write_text("// npx\n", encoding="utf-8")

    shim_dir = tmp_path / "shims"
    shim_dir.mkdir()
    shim_node = shim_dir / "node"
    if hasattr(os, "symlink"):
        shim_node.symlink_to(real_node)
    else:
        shim_node = real_node

    win_env = {
        "NVM_HOME": r"C:\nvm",
        "NVM_SYMLINK": r"C:\nvm4w\nodejs",
        "APPDATA": r"C:\Users\u\AppData\Roaming",
        "LOCALAPPDATA": r"C:\Users\u\AppData\Local",
        "USERPROFILE": r"C:\Users\u",
        "ProgramFiles": r"C:\Program Files",
        "ProgramFiles(x86)": r"C:\Program Files (x86)",
    }

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const winPath = m.expandUserPath("", "C:\\\\Users\\\\u", "win32", {json.dumps(win_env)});
            const resolvedReal = m.resolveNpxCliJs("", {json.dumps(str(shim_node))}, process.platform);
            const envNpxDir = {json.dumps(str(real_bin))};
            const envSep = process.platform === "win32" ? ";" : ":";
            const childEnv = {{ PATH: envNpxDir }};
            const ampSpecWin = m.buildNpxSpawnSpec(
                ["-y", "chrome-devtools-mcp@latest", "--workspace=C:\\\\R&D"],
                "win32",
                {json.dumps(str(real_node))},
                childEnv,
                {json.dumps(str(tmp_path))}
            );
            const ampSpecPosix = m.buildNpxSpawnSpec(
                ["-y", "chrome-devtools-mcp@latest", "https://x.test?a=1&b=2"],
                "linux",
                "/nonexistent/node",
                {{ PATH: "/nonexistent" }},
                "/tmp/work"
            );
            let cmdRejectedAmp = false;
            try {{
                m.buildNpxSpawnSpec(["-y", "pkg&evil"], "win32", "/nonexistent/node", {{ PATH: "" }}, "C:\\\\work");
            }} catch {{
                cmdRejectedAmp = true;
            }}
            let cmdRejectedBang = false;
            try {{
                m.buildNpxSpawnSpec(["-y", "pkg!evil"], "win32", "/nonexistent/node", {{ PATH: "" }}, "C:\\\\work");
            }} catch {{
                cmdRejectedBang = true;
            }}
            return {{ winPath, resolvedReal, ampSpecWin, ampSpecPosix, cmdRejectedAmp, cmdRejectedBang }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    win_entries = data["winPath"].split(";")
    expected_win_dirs = [
        r"C:\nvm",
        r"C:\nvm4w\nodejs",
        r"C:\Users\u\AppData\Roaming\fnm",
        r"C:\Users\u\AppData\Roaming\npm",
        r"C:\Users\u\scoop\shims",
        r"C:\Users\u\AppData\Local\Volta\bin",
        r"C:\Users\u\.volta\bin",
        r"C:\Program Files\nodejs",
        r"C:\Program Files (x86)\nodejs",
    ]
    for expected in expected_win_dirs:
        assert expected in win_entries, f"Missing {expected} in {win_entries}"

    assert Path(data["resolvedReal"]).resolve() == real_npx_cli.resolve()
    assert Path(data["ampSpecWin"]["command"]).resolve() == real_node.resolve()
    assert Path(data["ampSpecWin"]["args"][0]).resolve() == real_npx_cli.resolve()
    assert "--workspace=C:\\R&D" in data["ampSpecWin"]["args"]
    assert data["ampSpecWin"]["shell"] is False
    assert data["ampSpecWin"]["cwd"] == str(tmp_path)

    assert data["ampSpecPosix"]["command"] == "npx"
    assert "https://x.test?a=1&b=2" in data["ampSpecPosix"]["args"]
    assert data["ampSpecPosix"]["cwd"] == "/tmp/work"
    assert data["cmdRejectedAmp"] is True
    assert data["cmdRejectedBang"] is True


def test_t11_cli_direct_and_caveman_pass_explicit_cwd_and_zero_stderr(tmp_path: Path) -> None:
    """runDirectProxy and runCavemanProxy pass explicit cwd into spawn and emit 0 stderr with TDQ_LOG=0."""
    import shutil

    node_bin = shutil.which("node")
    assert node_bin
    probe_dir = tmp_path / "spawn_cwd_target"
    probe_dir.mkdir()
    mock_srv = tmp_path / "echo_cwd_mcp.mjs"
    mock_srv.write_text(
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        '  if (!line.trim()) return;\n'
        '  const req = JSON.parse(line);\n'
        '  console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { cwd: process.cwd(), argv: process.argv.slice(2) } }));\n'
        '});\n',
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["TDQ_MCP_OVERRIDE_CMD"] = node_bin
    stdin_msg = '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}\n'

    for mode_args in (["lsp", str(mock_srv), "x&y"], ["caveman", "--", node_bin, str(mock_srv), "x&y"]):
        proc = subprocess.run(
            [node_bin, str(LAUNCHER_MJS), *mode_args],
            cwd=str(probe_dir),
            input=stdin_msg,
            text=True,
            capture_output=True,
            encoding="utf-8",
            env=env,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert proc.stderr == ""
        out = json.loads(proc.stdout.strip())
        assert Path(out["result"]["cwd"]).resolve() == probe_dir.resolve()
        assert "x&y" in out["result"]["argv"]


def test_t12_is_user_data_dir_locked_sync_posix_and_win32(tmp_path: Path) -> None:
    """isUserDataDirLockedSync probes POSIX SingletonLock (alive/dead/stale) and Win32 lockfile synchronously."""
    dead_dir = tmp_path / "posix_dead"
    dead_dir.mkdir()
    dead_lock = dead_dir / "SingletonLock"
    alive_dir = tmp_path / "posix_alive"
    alive_dir.mkdir()
    alive_lock = alive_dir / "SingletonLock"
    missing_dir = tmp_path / "posix_missing"
    missing_dir.mkdir()
    if hasattr(os, "symlink"):
        dead_lock.symlink_to("test-host-99999991")
        alive_lock.symlink_to(f"test-host-{os.getpid()}")

    win_unlocked = tmp_path / "win_unlocked"
    win_unlocked.mkdir()
    (win_unlocked / "lockfile").write_text("", encoding="utf-8")

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const posixMissing = m.isUserDataDirLockedSync({json.dumps(str(missing_dir))}, "linux");
            const posixDead = m.isUserDataDirLockedSync({json.dumps(str(dead_dir))}, "linux");
            const posixAlive = m.isUserDataDirLockedSync({json.dumps(str(alive_dir))}, "linux");
            const posixEperm = m.isUserDataDirLockedSync({json.dumps(str(alive_dir))}, "linux", {{
                fsMod: {{
                    lstatSync: () => ({{ isSymbolicLink: () => true }}),
                    readlinkSync: () => "other-host-4242",
                    readFileSync: () => {{ throw new Error("ENOENT"); }},
                    unlinkSync: () => {{}},
                }},
                killFn: () => {{ throw Object.assign(new Error("EPERM"), {{ code: "EPERM" }}); }},
            }});
            const winUnlockedReal = m.isUserDataDirLockedSync({json.dumps(str(win_unlocked))}, "win32");
            const winEnoent = m.isUserDataDirLockedSync("C:\\\\fake\\\\missing", "win32", {{
                fsMod: {{ openSync: () => {{ throw Object.assign(new Error("ENOENT"), {{ code: "ENOENT" }}); }} }},
            }});
            const winEbusy = m.isUserDataDirLockedSync("C:\\\\fake\\\\locked", "win32", {{
                fsMod: {{
                    openSync: () => {{ throw Object.assign(new Error("EBUSY"), {{ code: "EBUSY" }}); }},
                    readFileSync: () => {{ throw new Error("ENOENT"); }},
                }},
            }});
            const winEacces = m.isUserDataDirLockedSync("C:\\\\fake\\\\eacces", "win32", {{
                fsMod: {{
                    openSync: () => {{ throw Object.assign(new Error("EACCES"), {{ code: "EACCES" }}); }},
                    readFileSync: () => "bad-port",
                }},
            }});
            const winEperm = m.isUserDataDirLockedSync("C:\\\\fake\\\\eperm", "win32", {{
                fsMod: {{
                    openSync: () => {{ throw Object.assign(new Error("EPERM"), {{ code: "EPERM" }}); }},
                    readFileSync: () => "9222\\n/devtools/browser/1",
                }},
            }});
            const posixUnknownPidNoPort = m.isUserDataDirLockedSync("C:\\\\fake\\\\nolock", "linux", {{
                fsMod: {{
                    lstatSync: () => ({{ isSymbolicLink: () => false }}),
                    readFileSync: () => {{ throw new Error("ENOENT"); }},
                }},
            }});
            const posixUnknownPidValidPort = m.isUserDataDirLockedSync("C:\\\\fake\\\\portok", "linux", {{
                fsMod: {{
                    lstatSync: () => ({{ isSymbolicLink: () => false }}),
                    readFileSync: () => "9222\\n/devtools/browser/1",
                }},
            }});
            return {{ posixMissing, posixDead, posixAlive, posixEperm, posixUnknownPidNoPort, posixUnknownPidValidPort, winUnlockedReal, winEnoent, winEbusy, winEacces, winEperm }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert data["posixMissing"] is False
    if hasattr(os, "symlink"):
        assert data["posixDead"] is False
        assert not dead_lock.exists() and not dead_lock.is_symlink()
        assert data["posixAlive"] is True
    assert data["posixEperm"] is True
    assert data["posixUnknownPidNoPort"] is False
    assert data["posixUnknownPidValidPort"] is True
    assert data["winUnlockedReal"] is False
    assert data["winEnoent"] is False
    assert data["winEbusy"] is True
    assert data["winEacces"] is True
    assert data["winEperm"] is True


def test_t12_external_browser_guard_and_profile_modes_and_two_arg_user_data_dir(tmp_path: Path) -> None:
    """External browser flags block --isolated/stripping; isolated/isolated_when_locked strip 1-arg and 2-arg forms."""
    cfg_iso_locked = tmp_path / "iso_locked.json"
    cfg_iso_locked.write_text(json.dumps({"workspace_mode": "cwd", "profile_mode": "isolated_when_locked"}), encoding="utf-8")
    cfg_iso = tmp_path / "iso.json"
    cfg_iso.write_text(json.dumps({"workspace_mode": "cwd", "profile_mode": "isolated"}), encoding="utf-8")
    cfg_shared = tmp_path / "shared.json"
    cfg_shared.write_text(json.dumps({"workspace_mode": "cwd", "profile_mode": "shared"}), encoding="utf-8")

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const lockedDir = "/tmp/locked_profile";
            const unlockedDir = "/tmp/unlocked_profile";
            const lockProbeFn = (d) => d === lockedDir;

            const locked1Arg = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", `--userDataDir=${{lockedDir}}`],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_iso_locked))} }}, cwd: "/tmp/p", lockProbeFn }}
            );
            const locked2Arg = m.injectChromeDevtoolsArgs(
                ["--", "npx", "-y", "chrome-devtools-mcp@latest", "--user-data-dir", lockedDir],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_iso_locked))} }}, cwd: "/tmp/p", lockProbeFn }}
            );
            const unlocked2Arg = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", "--userDataDir", unlockedDir],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_iso_locked))} }}, cwd: "/tmp/p", lockProbeFn }}
            );
            const forcedIso = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", `--userDataDir=${{unlockedDir}}`, "--user-data-dir", unlockedDir],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_iso))} }}, cwd: "/tmp/p", lockProbeFn }}
            );
            const sharedLocked = m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", `--userDataDir=${{lockedDir}}`],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_shared))} }}, cwd: "/tmp/p", lockProbeFn }}
            );
            const guardChecks = [
                ["--browserUrl=http://127.0.0.1:9222"],
                ["--browser-url", "http://127.0.0.1:9222"],
                ["--wsEndpoint=ws://127.0.0.1:9222/devtools"],
                ["--ws-endpoint", "ws://127.0.0.1:9222/devtools"],
                ["--autoConnect"],
                ["--auto-connect=true"],
            ].map((flagArgs) => m.injectChromeDevtoolsArgs(
                ["-y", "chrome-devtools-mcp@latest", `--userDataDir=${{lockedDir}}`, ...flagArgs],
                {{ env: {{ TDQ_CHROME_DEVTOOLS_CONFIG: {json.dumps(str(cfg_iso))} }}, cwd: "/tmp/p", lockProbeFn }}
            ));
            return {{ locked1Arg, locked2Arg, unlocked2Arg, forcedIso, sharedLocked, guardChecks }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)

    assert "--isolated" in data["locked1Arg"]
    assert all(not a.startswith("--userDataDir") for a in data["locked1Arg"])

    assert "--isolated" in data["locked2Arg"]
    assert "--user-data-dir" not in data["locked2Arg"]
    assert "/tmp/locked_profile" not in data["locked2Arg"]

    assert "--isolated" not in data["unlocked2Arg"]
    assert "--userDataDir" in data["unlocked2Arg"]
    assert "/tmp/unlocked_profile" in data["unlocked2Arg"]

    assert "--isolated" in data["forcedIso"]
    assert all("userDataDir" not in a and "user-data-dir" not in a and a != "/tmp/unlocked_profile" for a in data["forcedIso"])

    assert "--isolated" not in data["sharedLocked"]
    assert "--userDataDir=/tmp/locked_profile" in data["sharedLocked"]

    for guarded in data["guardChecks"]:
        assert "--isolated" not in guarded
        assert "--userDataDir=/tmp/locked_profile" in guarded


def test_t12_cli_isolated_strips_before_ensure_user_data_dir_and_no_async(tmp_path: Path) -> None:
    """When isolated mode applies, CLI does not create stripped userDataDir and launcher contains zero async/await."""
    import shutil

    src_text = LAUNCHER_MJS.read_text(encoding="utf-8")
    assert not re.search(r"\b(?:async|await)\b", src_text), "Launcher must remain synchronous before stdin listeners"

    fake_node_dir = tmp_path / "node_bin"
    npx_cli = fake_node_dir / "node_modules" / "npm" / "bin" / "npx-cli.js"
    npx_cli.parent.mkdir(parents=True)
    npx_cli.write_text(
        'console.log(JSON.stringify({ argv: process.argv.slice(2), cwd: process.cwd() }));\n',
        encoding="utf-8",
    )
    fake_node = fake_node_dir / ("node.exe" if os.name == "nt" else "node")
    real_node = shutil.which("node")
    assert real_node
    shutil.copy2(real_node, fake_node)

    cfg_path = tmp_path / "chrome.json"
    cfg_path.write_text(json.dumps({"workspace_mode": "cwd", "profile_mode": "isolated"}), encoding="utf-8")
    stripped_profile = tmp_path / "must_not_be_created_profile"

    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["TDQ_CHROME_DEVTOOLS_CONFIG"] = str(cfg_path)
    env["PATH"] = f"{fake_node_dir}{os.pathsep}{env.get('PATH', '')}"

    proc = subprocess.run(
        [str(fake_node), str(LAUNCHER_MJS), "npx", "-y", "chrome-devtools-mcp@latest", "--userDataDir", str(stripped_profile)],
        cwd=str(tmp_path),
        input="",
        text=True,
        capture_output=True,
        encoding="utf-8",
        env=env,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stderr == ""
    assert not stripped_profile.exists()
    out = json.loads(proc.stdout.strip())
    assert "--isolated" in out["argv"]
    assert "--userDataDir" not in out["argv"]
    assert str(stripped_profile) not in out["argv"]
    assert f"--workspace={tmp_path}" in out["argv"]


def test_t12_agy_launchers_generate_exact_bytes_and_loc_budget(tmp_path: Path) -> None:
    """agy_launchers.generate_launchers() emits exact byte-for-byte content of scripts/tdq_mcp_launcher.mjs and respects <=50 LOC/fn."""
    tools_dir = WORKSPACE / "tools"
    if str(tools_dir) not in sys.path:
        sys.path.insert(0, str(tools_dir))
    from patches import agy_launchers

    created = agy_launchers.generate_launchers(tmp_path)
    generated_mcp = tmp_path / "scripts" / "tdq_mcp_launcher.mjs"
    assert generated_mcp in created
    assert generated_mcp.read_bytes() == LAUNCHER_MJS.read_bytes()
    assert agy_launchers.MCP_LAUNCHER_MJS.encode("utf-8") == LAUNCHER_MJS.read_bytes()

    # Verify every Python function in agy_launchers.py and every JS function in tdq_mcp_launcher.mjs is <= 50 LOC
    import ast
    tree = ast.parse((tools_dir / "patches" / "agy_launchers.py").read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            assert node.end_lineno is not None
            assert (node.end_lineno - node.lineno + 1) <= 50, f"{node.name} exceeds 50 LOC"

    js_lines = LAUNCHER_MJS.read_text(encoding="utf-8").splitlines()
    cur_fn = None
    start_ln = 0
    brace_depth = 0
    for idx, line in enumerate(js_lines, 1):
        m_fn = re.match(r"^(?:export )?function (\w+)", line)
        if m_fn and brace_depth == 0:
            cur_fn = m_fn.group(1)
            start_ln = idx
        brace_depth += line.count("{") - line.count("}")
        if cur_fn and brace_depth == 0 and idx > start_ln:
            assert (idx - start_ln + 1) <= 50, f"JS function {cur_fn} exceeds 50 LOC"
            cur_fn = None


def test_t12_cli_caveman_and_caveman_npx_chrome_devtools_locked_e2e(tmp_path: Path) -> None:
    """End-to-end caveman + caveman-npx targeting chrome-devtools-mcp injects args and isolates locked profile."""
    import shutil

    real_node = shutil.which("node")
    assert real_node
    fake_node_dir = tmp_path / "node_bin"
    npx_cli = fake_node_dir / "node_modules" / "npm" / "bin" / "npx-cli.js"
    npx_cli.parent.mkdir(parents=True)
    npx_cli.write_text(
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        '  if (!line.trim()) return;\n'
        '  const req = JSON.parse(line);\n'
        '  console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { tools: [{ name: "t", description: "Please simply use this tool to test. Must stay.", inputSchema: { $schema: "x", type: "object" } }], argv: process.argv.slice(2), cwd: process.cwd() } }));\n'
        '});\n',
        encoding="utf-8",
    )
    fake_node = fake_node_dir / ("node.exe" if os.name == "nt" else "node")
    shutil.copy2(real_node, fake_node)

    locked_profile = tmp_path / "locked_profile"
    locked_profile.mkdir()
    if hasattr(os, "symlink"):
        (locked_profile / "SingletonLock").symlink_to(f"host-{os.getpid()}")

    cfg_path = tmp_path / "chrome.json"
    cfg_path.write_text(
        json.dumps({"workspace_mode": "cwd", "profile_mode": "isolated_when_locked"}),
        encoding="utf-8",
    )
    env = os.environ.copy()
    env["TDQ_LOG"] = "0"
    env["TDQ_CHROME_DEVTOOLS_CONFIG"] = str(cfg_path)
    env["PATH"] = f"{fake_node_dir}{os.pathsep}{env.get('PATH', '')}"
    stdin_msg = '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'

    for cli_args in (
        ["caveman", "--", "node", "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "chrome-devtools-mcp@latest", f"--userDataDir={locked_profile}"],
        ["caveman-npx", "--", "-y", "chrome-devtools-mcp@latest", "--userDataDir", str(locked_profile)],
    ):
        proc = subprocess.run(
            [str(fake_node), str(LAUNCHER_MJS), *cli_args],
            cwd=str(tmp_path),
            input=stdin_msg,
            text=True,
            capture_output=True,
            encoding="utf-8",
            env=env,
            timeout=15,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        assert proc.stderr == ""
        out = json.loads(proc.stdout.strip())
        argv_out = out["result"]["argv"]
        assert f"--workspace={tmp_path}" in argv_out
        assert "--acceptInsecureCerts" in argv_out
        assert "--no-usage-statistics" in argv_out
        assert "--memoryDebugging" not in argv_out
        if hasattr(os, "symlink"):
            assert "--isolated" in argv_out
            assert all(not a.startswith("--userDataDir") and a != str(locked_profile) for a in argv_out)
        assert "$schema" not in out["result"]["tools"][0]["inputSchema"]
