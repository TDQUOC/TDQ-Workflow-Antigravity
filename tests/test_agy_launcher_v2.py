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
