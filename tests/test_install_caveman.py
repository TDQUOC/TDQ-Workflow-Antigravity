#!/usr/bin/env python3
"""Red-green TDD tests for T1.2: install.py, caveman_config.py, tdq_mcp_launcher.mjs, tdq_setup_probe.mjs."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = WORKTREE_ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SCRIPTS = PLUGIN_DIR / "scripts"
LAUNCHER_MJS = PLUGIN_SCRIPTS / "tdq_mcp_launcher.mjs"
PROBE_MJS = PLUGIN_SCRIPTS / "tdq_setup_probe.mjs"

if str(WORKTREE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKTREE_ROOT))
_added_plugin_scripts = str(PLUGIN_SCRIPTS) not in sys.path
if _added_plugin_scripts:
    sys.path.insert(0, str(PLUGIN_SCRIPTS))

_prev_dont_write_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    import archify_delivery
finally:
    sys.dont_write_bytecode = _prev_dont_write_bytecode
    if _added_plugin_scripts and str(PLUGIN_SCRIPTS) in sys.path:
        sys.path.remove(str(PLUGIN_SCRIPTS))

import install


@pytest.fixture(autouse=True)
def _isolate_home_and_local_bin(monkeypatch: pytest.MonkeyPatch):
    """Keep HOME, USERPROFILE, TDQ_CAVEMAN_CONFIG, and _local_bin_dir inside TemporaryDirectory."""
    with tempfile.TemporaryDirectory(prefix="tdq-caveman-iso-") as tmp_dir:
        root = Path(tmp_dir)
        fake_home = root / "home"
        local_bin = root / "local_bin"
        fake_home.mkdir(parents=True, exist_ok=True)
        local_bin.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("HOME", str(fake_home))
        monkeypatch.setenv("USERPROFILE", str(fake_home))
        monkeypatch.setenv("TDQ_CAVEMAN_CONFIG", str(fake_home / ".tdq" / "caveman.json"))
        monkeypatch.setattr(
            install,
            "TARGET_DIR",
            fake_home / ".gemini" / "config" / "plugins" / install.PLUGIN_NAME,
        )
        orig_install_alias = install._install_tdq_cli_alias

        def _scoped_install_alias(native_bin: Path, installed_dir: Path, local_bin_dir: Path | None = None):
            return orig_install_alias(
                native_bin, installed_dir, local_bin_dir=local_bin_dir if local_bin_dir is not None else local_bin
            )

        monkeypatch.setattr(install, "_install_tdq_cli_alias", _scoped_install_alias)
        yield {"root": root, "home": fake_home, "_local_bin_dir": local_bin}


def _load_plugin_caveman_config():
    spec = importlib.util.spec_from_file_location(
        "plugin_caveman_config", PLUGIN_SCRIPTS / "caveman_config.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = prev
    return mod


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


def _make_minimal_plugin_src(tmp_path: Path, *, with_bin: bool = True) -> Path:
    src = tmp_path / "src_plugin"
    (src / "scripts").mkdir(parents=True, exist_ok=True)
    (src / "bin").mkdir(parents=True, exist_ok=True)
    (src / "plugin.json").write_text(json.dumps({"name": "tdq-workflow-agy", "version": "2.0.0"}, indent=2) + "\n", encoding="utf-8")
    (src / "hooks.json").write_text(json.dumps({
        "tdq-session-start": {"enabled": True, "SessionStart": [{"type": "command", "command": "bin\\tdq-dispatch.exe --event SessionStart --silent-on-idle"}]}
    }, indent=2) + "\n", encoding="utf-8")
    (src / "mcp_config.json").write_text(json.dumps({
        "mcpServers": {
            "lsp": {"command": "node", "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "lsp"]},
            "tavily-primary": {"command": "node", "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "tavily-mcp@latest"]},
        }
    }, indent=2) + "\n", encoding="utf-8")
    for fname in ("caveman_config.py", "tdq_mcp_launcher.mjs", "tdq_mcp_shrink.py", "utf8_io.py"):
        (src / "scripts" / fname).write_text((PLUGIN_SCRIPTS / fname).read_text(encoding="utf-8"), encoding="utf-8")
    if with_bin:
        (src / "bin" / ("tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch")).write_bytes(b"stub-bin")
    return src


def test_install_removes_dead_hook_fallback_references() -> None:
    """install.py must not reference deleted tdq_hook_launcher.mjs or hooks/scripts/dispatch.py."""
    src_text = (WORKTREE_ROOT / "install.py").read_text(encoding="utf-8")
    assert "tdq_hook_launcher.mjs" not in src_text
    assert "hooks/scripts/dispatch.py" not in src_text


def test_smoke_test_rust_binary_checks_version_and_session_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """smoke_test_rust_binary checks both --version == expected and SessionStart --silent-on-idle."""
    fake_bin = tmp_path / "tdq-dispatch.exe"
    fake_bin.write_bytes(b"stub")
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")

    expected_ver = install._read_expected_version()
    calls: list[list[str]] = []

    def _fake_run_ok(cmd, **_kwargs):
        calls.append(list(cmd))
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout=f"tdq-dispatch {expected_ver} (abc123)\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}\n", stderr="")

    with mock.patch.object(install.subprocess, "run", side_effect=_fake_run_ok):
        assert install.smoke_test_rust_binary(fake_bin) is True
    assert [str(fake_bin), "--version"] in calls
    assert [str(fake_bin), "--event", "SessionStart", "--silent-on-idle"] in calls

    def _fake_run_bad_ver(cmd, **_kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="tdq-dispatch 1.9.0 (old)\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}\n", stderr="")

    with mock.patch.object(install.subprocess, "run", side_effect=_fake_run_bad_ver):
        assert install.smoke_test_rust_binary(fake_bin) is False


def test_adjust_hooks_cargo_fallback_and_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Missing/broken binary triggers cargo build fallback when live, or fails closed without corrupting hooks.json."""
    dst = _make_minimal_plugin_src(tmp_path, with_bin=False)
    hooks_before = (dst / "hooks.json").read_text(encoding="utf-8")

    # 1) Fail closed when cargo is missing; hooks.json stays untouched.
    monkeypatch.delenv("TDQ_KHONG_CHAM_MAY", raising=False)
    with mock.patch.object(install.shutil, "which", return_value=None), pytest.raises(RuntimeError):
        install._adjust_hooks_for_platform(dst)
    err = capsys.readouterr().err
    assert "tdq-dispatch" in err
    assert (dst / "hooks.json").read_text(encoding="utf-8") == hooks_before

    # 2) Succeeds when cargo build --release produces a passing binary.
    repo = tmp_path / "repo"
    manifest = repo / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
    manifest.parent.mkdir(parents=True)
    manifest.write_text('[package]\nname = "tdq-dispatch"\nversion = "2.0.0"\n', encoding="utf-8")
    built_name = "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
    built_bin = manifest.parent / "target" / "release" / built_name
    built_bin.parent.mkdir(parents=True)

    cargo_calls: list[list[str]] = []

    def _fake_run(cmd, **_kwargs):
        if cmd[0].endswith("cargo"):
            cargo_calls.append(list(cmd))
            built_bin.write_bytes(b"built-binary")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="tdq-dispatch 2.0.0 (local)\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="{}\n", stderr="")

    with mock.patch.object(install.shutil, "which", return_value="cargo"), mock.patch.object(
        install.subprocess, "run", side_effect=_fake_run
    ):
        install._adjust_hooks_for_platform(dst, repo_root=repo)

    assert len(cargo_calls) == 1
    assert cargo_calls[0][:4] == ["cargo", "build", "--release", "--manifest-path"]
    assert Path(cargo_calls[0][4]).resolve() == manifest.resolve()
    assert (dst / "bin" / built_name).is_file()


def test_caveman_backup_at_tdq_dir_legacy_restore_and_tdq_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """caveman_config stores backup in ~/.tdq/caveman-mcp-config.bak.json, restores legacy .bak, and honors TDQ_LOG=0."""
    caveman_mod = _load_plugin_caveman_config()
    fake_home = tmp_path / "home"
    plugin_root = tmp_path / "plugin"
    (plugin_root / "scripts").mkdir(parents=True)
    (plugin_root / "plugin.json").write_text('{"name":"tdq-workflow-agy"}\n', encoding="utf-8")
    (plugin_root / "scripts" / "tdq_mcp_launcher.mjs").write_text("// launcher\n", encoding="utf-8")
    mcp_file = plugin_root / "mcp_config.json"
    orig_mcp = json.dumps(
        {
            "mcpServers": {
                "tavily-primary": {
                    "command": "node",
                    "args": ["${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs", "npx", "-y", "tavily-mcp@latest"],
                }
            }
        },
        indent=2,
    ) + "\n"
    mcp_file.write_text(orig_mcp, encoding="utf-8")

    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.delenv("TDQ_CAVEMAN_CONFIG", raising=False)
    monkeypatch.setenv("TDQ_LOG", "1")

    expected_bak = caveman_mod.backup_path()
    assert expected_bak == fake_home / ".tdq" / "caveman-mcp-config.bak.json"

    wrapped = caveman_mod.wrap_mcp_config(mcp_file, plugin_root / "scripts" / "tdq_mcp_shrink.py")
    assert wrapped == ["tavily-primary"]
    assert expected_bak.is_file()
    assert expected_bak.read_text(encoding="utf-8") == orig_mcp
    assert not mcp_file.with_name("mcp_config.json.bak").exists()
    err_on = capsys.readouterr().err
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] caveman_config:", err_on)

    # Legacy .bak restore fallback when new backup does not exist yet
    expected_bak.unlink()
    legacy_bak = mcp_file.with_name("mcp_config.json.bak")
    legacy_bak.write_text(orig_mcp, encoding="utf-8")
    monkeypatch.setenv("TDQ_LOG", "0")
    assert caveman_mod.restore_mcp_backup(mcp_file) is True
    assert json.loads(mcp_file.read_text(encoding="utf-8")) == json.loads(orig_mcp)
    assert capsys.readouterr().err == ""


def test_install_skip_caveman_preserves_user_config_and_migrates_legacy_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--skip-caveman leaves ~/.tdq/caveman.json intact and preserves legacy mcp_config.json.bak."""
    fake_home = tmp_path / "home"
    tdq_dir = fake_home / ".tdq"
    tdq_dir.mkdir(parents=True)
    caveman_json = tdq_dir / "caveman.json"
    user_caveman_payload = json.dumps(
        {"enabled": True, "prompt_muted": True, "wrapped_servers": ["tavily-primary"], "updated_at": "2026-01-01T00:00:00"},
        indent=2,
    ) + "\n"
    caveman_json.write_text(user_caveman_payload, encoding="utf-8")

    monkeypatch.setenv("HOME", str(fake_home))
    monkeypatch.setenv("USERPROFILE", str(fake_home))
    monkeypatch.delenv("TDQ_CAVEMAN_CONFIG", raising=False)
    monkeypatch.setenv("TDQ_KHONG_CHAM_MAY", "1")
    monkeypatch.setenv("TDQ_LOG", "0")

    src = _make_minimal_plugin_src(tmp_path, with_bin=True)
    dst = tmp_path / "installed_plugin"
    dst.mkdir(parents=True)
    legacy_bak_content = '{"mcpServers": {"legacy": {"command": "node"}}}\n'
    (dst / "mcp_config.json.bak").write_text(legacy_bak_content, encoding="utf-8")

    with mock.patch.object(install, "smoke_test_rust_binary", return_value=True), mock.patch.object(
        install, "_run_agy_command", return_value=subprocess.CompletedProcess(["agy"], 0, "{}", "")
    ), mock.patch.object(
        sys, "argv", ["install.py", "--src", str(src), "--target", str(dst), "--no-enable", "--skip-rtk", "--skip-caveman"]
    ):
        rc = install.main()

    assert rc == 0
    assert caveman_json.read_text(encoding="utf-8") == user_caveman_payload
    migrated_bak = tdq_dir / "caveman-mcp-config.bak.json"
    assert migrated_bak.is_file()
    assert migrated_bak.read_text(encoding="utf-8") == legacy_bak_content
    assert not (dst / "mcp_config.json.bak").exists()


def test_launcher_rejects_cmd_metacharacters_and_uses_comspec(tmp_path: Path) -> None:
    """tdq_mcp_launcher rejects cmd.exe metacharacters and honors ComSpec."""
    bad_chars = ["&", "|", "<", ">", "^", "%", "\r", "\n"]
    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const rejected = [];
            for (const ch of {json.dumps(bad_chars)}) {{
                try {{
                    m.buildSpawnSpec("lsp", [`arg${{ch}}evil`], "win32", "C:\\\\shims\\\\agent-lsp.cmd");
                    rejected.push({{ ch, ok: false }});
                }} catch (err) {{
                    rejected.push({{ ch, ok: true, msg: err.message }});
                }}
            }}
            const comspecSpec = m.buildSpawnSpec("lsp", ["--stdio"], "win32", "C:\\\\shims\\\\agent-lsp.cmd");
            return {{ rejected, comspecSpec }};
        }})()""",
        env_extra={"ComSpec": "C:\\CustomShell\\cmd.exe"},
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert all(item["ok"] for item in data["rejected"]), data["rejected"]
    assert data["comspecSpec"]["command"] == "C:\\CustomShell\\cmd.exe"
    assert data["comspecSpec"]["args"] == ["/d", "/s", "/c", "C:\\shims\\agent-lsp.cmd", "--stdio"]


def test_launcher_npx_resolves_npx_cli_js_without_cmd_exe(tmp_path: Path) -> None:
    """When npx-cli.js is alongside Node/npm, npx mode spawns node directly without cmd.exe."""
    fake_node_dir = tmp_path / "node_home"
    npx_cli = fake_node_dir / "node_modules" / "npm" / "bin" / "npx-cli.js"
    npx_cli.parent.mkdir(parents=True)
    npx_cli.write_text("console.log('npx');\n", encoding="utf-8")
    fake_node_bin = fake_node_dir / ("node.exe" if os.name == "nt" else "node")
    fake_node_bin.write_text("", encoding="utf-8")

    res = _run_node_eval(
        LAUNCHER_MJS,
        f"""(() => {{
            const resolved = m.resolveNpxCliJs("", {json.dumps(str(fake_node_bin))}, "win32");
            const spec = m.buildSpawnSpec("npx", ["-y", "tavily-mcp@latest"], "win32", "agent-lsp", null, {json.dumps(str(fake_node_bin))});
            return {{ resolved, spec }};
        }})()""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert Path(data["resolved"]).resolve() == npx_cli.resolve()
    assert Path(data["spec"]["command"]).resolve() == fake_node_bin.resolve()
    assert Path(data["spec"]["args"][0]).resolve() == npx_cli.resolve()
    assert data["spec"]["args"][1:] == ["-y", "tavily-mcp@latest"]
    assert data["spec"]["shell"] is False


def _write_mock_mcp_script(target: Path) -> None:
    target.write_text(
        'import readline from "node:readline";\n'
        'const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });\n'
        'rl.on("line", (line) => {\n'
        "  if (!line.trim()) return;\n"
        "  const req = JSON.parse(line);\n"
        '  if (req.method === "tools/list") {\n'
        "    console.log(JSON.stringify({\n"
        '      jsonrpc: "2.0", id: req.id,\n'
        "      result: { tools: [{\n"
        '        name: "search",\n'
        '        description: "This tool allows you to simply search files (for example *.py). Must remain intact.",\n'
        "        inputSchema: {\n"
        '          $schema: "https://json-schema.org/draft/2020-12/schema",\n'
        '          title: "SearchInput",\n'
        '          type: "object",\n'
        '          properties: { q: { type: "string", title: "Query", description: "Please just pass query. Required." } }\n'
        "        }\n"
        "      }] }\n"
        "    }));\n"
        '  } else if (req.method === "tools/call") {\n'
        '    console.log(JSON.stringify({ jsonrpc: "2.0", id: req.id, result: { echo: req.params } }));\n'
        "  }\n"
        "});\n",
        encoding="utf-8",
    )


def test_launcher_one_process_caveman_esm_shrink_without_python(tmp_path: Path) -> None:
    """Caveman mode shrinks tools/list in-process in Node ESM with zero Python on PATH and forwards tools/call."""
    import shutil

    mock_mcp = tmp_path / "mock_mcp.mjs"
    _write_mock_mcp_script(mock_mcp)
    env_on = {"PATH": "", "TDQ_LOG": "1", "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}
    if os.name == "nt" and "SystemRoot" in os.environ:
        env_on["SystemRoot"] = os.environ["SystemRoot"]
    node_bin = shutil.which("node")
    assert node_bin
    stdin_payload = (
        '{"jsonrpc":"2.0","id":1,"method":"tools/list","params":{}}\n'
        '{"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"search","arguments":{"q":"hi"}}}\n'
    )
    kw: dict[str, object] = {"input": stdin_payload, "text": True, "capture_output": True, "encoding": "utf-8", "timeout": 15}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    proc = subprocess.run([node_bin, str(LAUNCHER_MJS), "--mode", "caveman", "--", node_bin, str(mock_mcp)], check=False, env=env_on, **kw)
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
    assert len(lines) == 2
    tool = lines[0]["result"]["tools"][0]
    assert "$schema" not in tool["inputSchema"]
    assert "title" not in tool["inputSchema"]
    assert "title" not in tool["inputSchema"]["properties"]["q"]
    assert "This tool allows you to" not in tool["description"]
    assert "Must remain intact." in tool["description"]
    assert "Required." in tool["inputSchema"]["properties"]["q"]["description"]
    assert lines[1]["result"]["echo"] == {"name": "search", "arguments": {"q": "hi"}}
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] tdq_mcp_launcher:", proc.stderr)


def test_setup_probe_archify_parity_with_archify_delivery(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """tdq_setup_probe.mjs resolves Archify identically to archify_delivery under HOME/USERPROFILE overrides."""
    sandbox_home = tmp_path / "sandbox_home"
    other_home = tmp_path / "other_home"
    archify_dir = other_home / "Documents" / "archify"
    (archify_dir / "bin").mkdir(parents=True)
    (archify_dir / "bin" / "archify.mjs").write_text("// stub\n", encoding="utf-8")
    (archify_dir / "package.json").write_text('{"version":"1.2.3"}\n', encoding="utf-8")
    sandbox_home.mkdir(parents=True)

    # Case 1: HOME points to sandbox_home (no archify), USERPROFILE points to other_home (has archify)
    monkeypatch.delenv("ARCHIFY_ROOT", raising=False)
    monkeypatch.setenv("HOME", str(sandbox_home))
    monkeypatch.setenv("USERPROFILE", str(other_home))
    py_root = archify_delivery.find_archify_root()
    res = _run_node_eval(
        PROBE_MJS,
        "m.probeToolchain(process.env, process.platform).archify",
        env_extra={"HOME": str(sandbox_home), "USERPROFILE": str(other_home), "ARCHIFY_ROOT": ""},
    )
    assert res.returncode == 0, res.stderr
    js_archify = json.loads(res.stdout)
    assert py_root is not None
    assert js_archify["usable"] is True
    assert Path(js_archify["root"]).resolve() == Path(py_root).resolve()
    assert js_archify["version"] == "1.2.3"

    # Case 2: Invalid explicit ARCHIFY_ROOT never falls back in either Python or Node probe
    bad_root = tmp_path / "nonexistent_archify"
    monkeypatch.setenv("ARCHIFY_ROOT", str(bad_root))
    assert archify_delivery.find_archify_root() is None
    res_bad = _run_node_eval(
        PROBE_MJS,
        "m.probeToolchain(process.env, process.platform).archify",
        env_extra={"HOME": str(sandbox_home), "USERPROFILE": str(other_home), "ARCHIFY_ROOT": str(bad_root)},
    )
    assert res_bad.returncode == 0, res_bad.stderr
    js_bad = json.loads(res_bad.stdout)
    assert js_bad["usable"] is False
    assert js_bad["reason"] == "invalid_archify_root"
