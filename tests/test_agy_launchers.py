"""Unit and integration tests for multi-OS Node.js hook and MCP launchers."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

WORKSPACE = Path(__file__).resolve().parent.parent
TOOLS_DIR = WORKSPACE / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


def _file_uri(path: Path) -> str:
    return path.resolve().as_uri()


def _run_node_eval(module_path: Path, expr: str, env_extra=None) -> subprocess.CompletedProcess:
    code = (
        f'import * as m from {json.dumps(_file_uri(module_path))};\n'
        f'const out = ({expr});\n'
        'console.log(JSON.stringify(out === undefined ? null : out));\n'
    )
    env = os.environ.copy()
    env.setdefault("TDQ_LOG", "0")
    if env_extra:
        env.update(env_extra)
    kw = {"input": code, "text": True, "capture_output": True, "encoding": "utf-8", "env": env, "timeout": 15}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(["node", "--input-type=module", "-"], **kw)


def test_generate_launchers_creates_valid_mjs_files(tmp_path: Path):
    from patches import agy_launchers

    created = agy_launchers.generate_launchers(tmp_path)
    names = sorted(p.name for p in created)
    assert names == ["tdq_hook_launcher.mjs", "tdq_mcp_launcher.mjs"]
    for path in created:
        assert path.is_file()
        assert path.parent.name == "scripts"
        res = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True, encoding="utf-8", check=False)
        assert res.returncode == 0, f"node --check failed on {path.name}: {res.stderr}"


def test_hook_launcher_platform_binary_and_python_resolution(tmp_path: Path):
    from patches import agy_launchers

    agy_launchers.generate_launchers(tmp_path)
    hook_mjs = tmp_path / "scripts" / "tdq_hook_launcher.mjs"

    matrix = _run_node_eval(
        hook_mjs,
        """({
            win64: m.resolveBinaryName('win32', 'x64'),
            macArm: m.resolveBinaryName('darwin', 'arm64'),
            macX64: m.resolveBinaryName('darwin', 'x64'),
            lnx64: m.resolveBinaryName('linux', 'x64'),
            other: m.resolveBinaryName('freebsd', 'x64'),
            winPy: m.selectPythonFallback('win32'),
            unixPy: m.selectPythonFallback('linux'),
            stubWin: m.isWindowsAppsStub('C:\\\\Users\\\\u\\\\AppData\\\\Local\\\\Microsoft\\\\WindowsApps\\\\python.exe'),
            realPy: m.isWindowsAppsStub('C:\\\\Python312\\\\python.exe')
        })""",
    )
    assert matrix.returncode == 0, matrix.stderr
    data = json.loads(matrix.stdout)
    assert data["win64"] == "tdq-dispatch.exe"
    assert data["macArm"] == "tdq-dispatch-darwin-arm64"
    assert data["macX64"] == "tdq-dispatch-darwin-x64"
    assert data["lnx64"] == "tdq-dispatch-linux-x86_64"
    assert data["other"] is None
    assert data["winPy"][0]["cmd"] == "py"
    assert data["unixPy"][0]["cmd"] == "python3"
    assert data["stubWin"] is True
    assert data["realPy"] is False


def test_hook_launcher_python_fallback_and_fail_open_logging(tmp_path: Path):
    from patches import agy_launchers

    agy_launchers.generate_launchers(tmp_path)
    hook_mjs = tmp_path / "scripts" / "tdq_hook_launcher.mjs"
    dispatch_dir = tmp_path / "hooks" / "scripts"
    dispatch_dir.mkdir(parents=True, exist_ok=True)
    dispatch_py = dispatch_dir / "dispatch.py"
    dispatch_py.write_text(
        "import json, os, sys\n"
        "payload = json.loads(sys.stdin.read() or '{}')\n"
        "print(json.dumps({'decision': 'allow', 'plugin_root': os.environ.get('PLUGIN_ROOT', ''), 'saw': payload.get('k')}))\n",
        encoding="utf-8",
    )

    kw = {
        "cwd": str(tmp_path),
        "input": '{"k": "probe"}',
        "text": True,
        "capture_output": True,
        "encoding": "utf-8",
        "timeout": 15,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    # Fallback when binary is absent -> runs dispatch.py cleanly with PLUGIN_ROOT + default log on stderr
    env_on = dict(os.environ, TDQ_LOG="1")
    res_py = subprocess.run(["node", "scripts/tdq_hook_launcher.mjs", "--event", "PreToolUse"], env=env_on, **kw)
    assert res_py.returncode == 0, res_py.stderr
    out_py = json.loads(res_py.stdout.strip())
    assert out_py["decision"] == "allow"
    assert Path(out_py["plugin_root"]).resolve() == tmp_path.resolve()
    assert out_py["saw"] == "probe"
    assert "tdq_hook_launcher:" in res_py.stderr

    # TDQ_LOG=0 silences stderr completely even when fallback -> fail-open (remove dispatch.py)
    dispatch_py.unlink()
    env_off = dict(os.environ, TDQ_LOG="0")
    res_fail_open_quiet = subprocess.run(
        ["node", "scripts/tdq_hook_launcher.mjs", "--event", "Stop"], env=env_off, **kw
    )
    assert res_fail_open_quiet.returncode == 0
    assert json.loads(res_fail_open_quiet.stdout.strip()) == {}
    assert res_fail_open_quiet.stderr == ""


def test_mcp_launcher_resolution_user_data_dir_and_logging(tmp_path: Path):
    from patches import agy_launchers

    agy_launchers.generate_launchers(tmp_path)
    mcp_mjs = tmp_path / "scripts" / "tdq_mcp_launcher.mjs"

    fake_home = tmp_path / "fakehome"
    local_bin = fake_home / ".local" / "bin"
    local_bin.mkdir(parents=True, exist_ok=True)
    for bin_name in ("agent-lsp", "agent-lsp.exe"):
        fake_lsp = local_bin / bin_name
        fake_lsp.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
        if os.name != "nt":
            fake_lsp.chmod(0o755)

    res = _run_node_eval(
        mcp_mjs,
        f"""({{
            lspWin: m.resolveAgentLspCommand('', {json.dumps(str(fake_home))}, 'win32'),
            lspUnix: m.resolveAgentLspCommand('/usr/bin', {json.dumps(str(fake_home))}, 'darwin'),
            specNpxWin: m.buildSpawnSpec('npx', ['-y', 'tavily-mcp@latest'], 'win32'),
            specNpxUnix: m.buildSpawnSpec('npx', ['-y', 'tavily-mcp@latest'], 'linux'),
            specLsp: m.buildSpawnSpec('lsp', [], 'linux', '/opt/homebrew/bin/agent-lsp')
        }})""",
    )
    assert res.returncode == 0, res.stderr
    data = json.loads(res.stdout)
    assert Path(data["lspWin"]) == local_bin / "agent-lsp.exe"
    assert Path(data["lspUnix"]) == local_bin / "agent-lsp"
    assert data["specNpxWin"]["command"] == "cmd.exe"
    assert data["specNpxWin"]["args"] == ["/d", "/s", "/c", "npx.cmd", "-y", "tavily-mcp@latest"]
    assert data["specNpxWin"]["shell"] is False
    assert data["specNpxUnix"]["command"] == "npx"
    assert data["specNpxUnix"]["shell"] is False
    assert data["specLsp"] == {"command": "/opt/homebrew/bin/agent-lsp", "args": [], "shell": False}

    # Test real child spawn with auto-created --userDataDir and TDQ_LOG on/off
    echo_script = tmp_path / "mock_lsp.mjs"
    echo_script.write_text("console.log(JSON.stringify(process.argv.slice(2)));", encoding="utf-8")
    profile_dir = tmp_path / "data" / "chrome-devtools-profile"
    env_log = dict(os.environ, TDQ_LOG="1", TDQ_MCP_OVERRIDE_CMD="node")
    kw = {"cwd": str(tmp_path), "text": True, "capture_output": True, "encoding": "utf-8", "timeout": 15}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    run_on = subprocess.run(
        ["node", "scripts/tdq_mcp_launcher.mjs", "lsp", str(echo_script), f"--userDataDir={profile_dir}"],
        env=env_log,
        **kw,
    )
    assert run_on.returncode == 0, run_on.stderr
    assert profile_dir.is_dir()
    assert f"--userDataDir={profile_dir}" in json.loads(run_on.stdout.strip())
    assert "tdq_mcp_launcher:" in run_on.stderr

    env_quiet = dict(os.environ, TDQ_LOG="0", TDQ_MCP_OVERRIDE_CMD="node")
    run_off = subprocess.run(
        ["node", "scripts/tdq_mcp_launcher.mjs", "lsp", str(echo_script)], env=env_quiet, **kw
    )
    assert run_off.returncode == 0
    assert run_off.stderr == ""


def test_smoke_test_rust_binary_pass_fail_and_logging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """smoke_test_rust_binary validates rc==0 + JSON object stdout, logs ISO timestamps, and respects TDQ_LOG=0."""
    import re
    import shutil
    from unittest import mock

    import install_agy_plugin

    missing = tmp_path / "missing-bin.exe"
    assert install_agy_plugin.smoke_test_rust_binary(missing) is False

    fake_bin = tmp_path / ("tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch")
    fake_bin.write_bytes(b"stub")

    monkeypatch.setenv("TDQ_LOG", "1")
    ok_proc = subprocess.CompletedProcess([str(fake_bin)], 0, stdout='{"decision":"allow"}\n', stderr="")
    with mock.patch.object(install_agy_plugin.subprocess, "run", return_value=ok_proc) as run_mock:
        assert install_agy_plugin.smoke_test_rust_binary(fake_bin) is True
    call_args, call_kw = run_mock.call_args
    assert call_args[0] == [str(fake_bin), "--event", "PostInvocation"]
    assert call_kw["input"] == "{}"
    assert call_kw["timeout"] == 3
    if os.name == "nt":
        assert call_kw.get("creationflags") == getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    err_on = capsys.readouterr().err
    assert re.search(r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\]", err_on)

    monkeypatch.setenv("TDQ_LOG", "0")
    for bad_proc in (
        subprocess.CompletedProcess([str(fake_bin)], 1, stdout="{}", stderr="boom"),
        subprocess.CompletedProcess([str(fake_bin)], 0, stdout="[]", stderr=""),
        subprocess.CompletedProcess([str(fake_bin)], 0, stdout="not-json", stderr=""),
    ):
        with mock.patch.object(install_agy_plugin.subprocess, "run", return_value=bad_proc):
            assert install_agy_plugin.smoke_test_rust_binary(fake_bin) is False
    with mock.patch.object(
        install_agy_plugin.subprocess, "run", side_effect=subprocess.TimeoutExpired(str(fake_bin), 3)
    ):
        assert install_agy_plugin.smoke_test_rust_binary(fake_bin) is False
    assert capsys.readouterr().err == ""

    # Real binary integration check when compiled binary exists in repo (runs in tmp_path)
    real_bin = WORKSPACE / "plugins" / "tdq-workflow-agy" / "bin" / (
        "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch-linux-x86_64"
    )
    if real_bin.is_file() and os.name == "nt":
        copied = tmp_path / "real_bin" / "tdq-dispatch.exe"
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(real_bin, copied)
        assert install_agy_plugin.smoke_test_rust_binary(copied) is True


def test_ensure_binary_executable_and_hooks_three_branches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """_ensure_binary_executable_and_hooks handles (a) smoke pass -> direct binary, (b) fail -> Node, (c) no Node -> dispatch.py."""
    from unittest import mock

    import install_agy_plugin

    repo_hooks = WORKSPACE / "plugins" / "tdq-workflow-agy" / "hooks.json"
    repo_hooks_raw = repo_hooks.read_text(encoding="utf-8")
    assert "node scripts/tdq_hook_launcher.mjs --event" in repo_hooks_raw

    def _make_plugin_dir(name: str, with_bin: bool = True, with_mjs: bool = True) -> Path:
        dst = tmp_path / name
        (dst / "bin").mkdir(parents=True, exist_ok=True)
        (dst / "scripts").mkdir(parents=True, exist_ok=True)
        (dst / "hooks.json").write_text(repo_hooks_raw, encoding="utf-8")
        if with_mjs:
            (dst / "scripts" / "tdq_hook_launcher.mjs").write_text("console.log('{}');\n", encoding="utf-8")
        if with_bin:
            bin_name = "tdq-dispatch.exe" if os.name == "nt" else "tdq-dispatch"
            (dst / "bin" / bin_name).write_bytes(b"stub")
        return dst

    # (a) Smoke test passes -> hooks.json rewritten to direct binary, direct_binary=True
    dst_pass = _make_plugin_dir("pass_case")
    with mock.patch.object(install_agy_plugin, "smoke_test_rust_binary", return_value=True):
        st_pass = install_agy_plugin._ensure_binary_executable_and_hooks(dst_pass)
    assert st_pass["engine"] == "rust"
    assert st_pass["direct_binary"] is True
    assert st_pass["binary"] is not None
    parsed_pass = json.loads((dst_pass / "hooks.json").read_text(encoding="utf-8"))
    expected_prefix = "bin\\tdq-dispatch.exe --event" if os.name == "nt" else "./bin/tdq-dispatch --event"
    assert parsed_pass["tdq-session-start"]["SessionStart"][0]["command"].startswith(expected_prefix)
    assert "tdq_hook_launcher.mjs" not in (dst_pass / "hooks.json").read_text(encoding="utf-8")

    # (a2) POSIX branch check even when running on Windows
    dst_posix = tmp_path / "posix_case"
    (dst_posix / "bin").mkdir(parents=True, exist_ok=True)
    (dst_posix / "scripts").mkdir(parents=True, exist_ok=True)
    (dst_posix / "hooks.json").write_text(repo_hooks_raw, encoding="utf-8")
    (dst_posix / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(b"elf")
    with mock.patch.object(install_agy_plugin.os, "name", "posix"), mock.patch.object(
        install_agy_plugin.sys, "platform", "linux"
    ), mock.patch.object(install_agy_plugin, "smoke_test_rust_binary", return_value=True):
        st_posix = install_agy_plugin._ensure_binary_executable_and_hooks(dst_posix)
    assert st_posix["engine"] == "rust"
    assert st_posix["direct_binary"] is True
    parsed_posix = json.loads((dst_posix / "hooks.json").read_text(encoding="utf-8"))
    assert parsed_posix["tdq-session-start"]["SessionStart"][0]["command"].startswith("./bin/tdq-dispatch --event")

    # (b) Binary fails smoke test + Node available -> keep node tdq_hook_launcher.mjs
    dst_node = _make_plugin_dir("fail_with_node")
    with mock.patch.object(install_agy_plugin, "smoke_test_rust_binary", return_value=False), mock.patch.object(
        install_agy_plugin.shutil, "which", return_value="node"
    ):
        st_node = install_agy_plugin._ensure_binary_executable_and_hooks(dst_node)
    assert st_node["engine"] == "node_python_fallback"
    assert st_node["direct_binary"] is False
    assert st_node["binary"] is None
    parsed_node = json.loads((dst_node / "hooks.json").read_text(encoding="utf-8"))
    assert parsed_node["tdq-session-start"]["SessionStart"][0]["command"].startswith(
        "node scripts/tdq_hook_launcher.mjs --event"
    )

    # (c) Binary fails smoke test + Node missing -> fallback to dispatch.py
    dst_py = _make_plugin_dir("fail_no_node")
    with mock.patch.object(install_agy_plugin, "smoke_test_rust_binary", return_value=False), mock.patch.object(
        install_agy_plugin.shutil, "which", return_value=None
    ):
        st_py = install_agy_plugin._ensure_binary_executable_and_hooks(dst_py)
    assert st_py["engine"] == "python_fallback"
    assert st_py["direct_binary"] is False
    parsed_py = json.loads((dst_py / "hooks.json").read_text(encoding="utf-8"))
    assert "hooks/scripts/dispatch.py --event" in parsed_py["tdq-session-start"]["SessionStart"][0]["command"]
