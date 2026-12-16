"""Regression tests for macOS Chrome Keychain -25307 guard and ARCHIFY_CHROME wrapper."""
from __future__ import annotations

import ast
import datetime
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import textwrap
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
PLUGIN_SCRIPTS_DIR = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import archify_delivery  # noqa: E402
import tdq_test_process  # noqa: E402


def _cyclomatic(fn_node: ast.AST) -> int:
    """Compute AST cyclomatic complexity for one function without nested defs."""
    score = 1
    for node in ast.walk(fn_node):
        if node is not fn_node and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, (ast.If, ast.IfExp, ast.While, ast.For, ast.AsyncFor, ast.ExceptHandler)):
            score += 1
        elif isinstance(node, ast.comprehension):
            score += len(node.ifs)
        elif isinstance(node, ast.BoolOp):
            score += max(0, len(node.values) - 1)
    return score


def _collect_ast_functions(py_path: Path) -> dict[str, ast.FunctionDef]:
    """Map top-level and Class.method names in py_path to AST nodes."""
    tree = ast.parse(py_path.read_text(encoding="utf-8"))
    found: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            found[node.name] = node
        elif isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, ast.FunctionDef):
                    found[f"{node.name}.{child.name}"] = child
    return found


def _make_fake_chrome(path: Path, body: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    script = body or "#!/bin/sh\nexit 0\n"
    path.write_text(script, encoding="utf-8")
    os.chmod(path, 0o755)
    return path


def test_prepare_darwin_wrapper_execs_flags_and_preserves_fd3_fd4(tmp_path: Path) -> None:
    """Wrapper prepends mock-keychain flags, handles spaces, and preserves fd 3 & fd 4 across exec."""
    target_dir = tmp_path / "dir with spaces"
    chrome = _make_fake_chrome(
        target_dir / "Google Chrome",
        textwrap.dedent(
            """\
            #!/bin/sh
            printf '%s\n' "$@" > "$TEST_ARGS_OUT"
            printf 'fd3_ok\n' >&3
            printf 'fd4_ok\n' >&4
            """
        ),
    )
    out_args = tmp_path / "argv.txt"
    env_in = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "ARCHIFY_CHROME": str(chrome)}
    wrapped_env, wrapper_path = archify_delivery.prepare_darwin_archify_chrome_env(
        env_in, tmp_path / "wrap_dir", system_name="Darwin"
    )
    assert wrapper_path is not None and wrapper_path.is_file()
    assert stat.S_IMODE(wrapper_path.stat().st_mode) & 0o700 == 0o700
    assert wrapped_env["TDQ_ARCHIFY_CHROME_WRAPPED"] == "1"
    assert wrapped_env["TDQ_ARCHIFY_CHROME_REAL"] == str(chrome)
    assert wrapped_env["ARCHIFY_CHROME"] == str(wrapper_path)

    child_probe = textwrap.dedent(
        """
        import fcntl, os, subprocess, sys
        r3_raw, w3_raw = os.pipe()
        r4_raw, w4_raw = os.pipe()
        r3 = fcntl.fcntl(r3_raw, fcntl.F_DUPFD, 10)
        w3 = fcntl.fcntl(w3_raw, fcntl.F_DUPFD, 11)
        r4 = fcntl.fcntl(r4_raw, fcntl.F_DUPFD, 12)
        w4 = fcntl.fcntl(w4_raw, fcntl.F_DUPFD, 13)
        for raw_fd in (r3_raw, w3_raw, r4_raw, w4_raw):
            os.close(raw_fd)
        os.dup2(w3, 3)
        os.dup2(w4, 4)
        os.close(w3)
        os.close(w4)
        try:
            rc = subprocess.call(
                [sys.argv[1], "--headless=new", "--remote-debugging-pipe"],
                pass_fds=(3, 4),
            )
        finally:
            os.close(3)
            os.close(4)
        d3 = os.read(r3, 64).decode("utf-8").strip()
        d4 = os.read(r4, 64).decode("utf-8").strip()
        os.close(r3)
        os.close(r4)
        assert rc == 0 and d3 == "fd3_ok" and d4 == "fd4_ok", (rc, d3, d4)
        """
    )
    run_env = {**wrapped_env, "TEST_ARGS_OUT": str(out_args)}
    proc = subprocess.run(
        [sys.executable, "-B", "-c", child_probe, wrapped_env["ARCHIFY_CHROME"]],
        env=run_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    argv = out_args.read_text(encoding="utf-8").splitlines()
    assert argv[:4] == [
        "--use-mock-keychain",
        "--password-store=basic",
        "--headless=new",
        "--remote-debugging-pipe",
    ]


def test_prepare_darwin_wrapper_idempotent_fail_closed_and_non_darwin_noop(tmp_path: Path) -> None:
    """Explicit invalid ARCHIFY_CHROME fails closed; already-wrapped env and non-Darwin no-op."""
    # Empty / nonexistent explicit ARCHIFY_CHROME must NOT fall back to system Chrome
    for bad_val in ("", str(tmp_path / "missing-chrome")):
        env_bad = {"ARCHIFY_CHROME": bad_val}
        res_env, wp = archify_delivery.prepare_darwin_archify_chrome_env(
            env_bad, tmp_path / "wrap_bad", system_name="Darwin"
        )
        assert wp is None
        assert res_env["ARCHIFY_CHROME"] == bad_val
        assert "TDQ_ARCHIFY_CHROME_WRAPPED" not in res_env

    # Already wrapped idempotency
    chrome = _make_fake_chrome(tmp_path / "RealChrome")
    first_env, first_wp = archify_delivery.prepare_darwin_archify_chrome_env(
        {"ARCHIFY_CHROME": str(chrome)}, tmp_path / "wrap1", system_name="Darwin"
    )
    assert first_wp is not None
    second_env, second_wp = archify_delivery.prepare_darwin_archify_chrome_env(
        first_env, tmp_path / "wrap2", system_name="Darwin"
    )
    assert second_wp is None
    assert second_env["ARCHIFY_CHROME"] == str(first_wp)
    assert not (tmp_path / "wrap2").exists()

    # Linux and Windows are strict no-ops
    for os_name in ("Linux", "Windows"):
        raw = {"ARCHIFY_CHROME": str(chrome)}
        out_env, out_wp = archify_delivery.prepare_darwin_archify_chrome_env(
            raw, tmp_path / f"wrap_{os_name}", system_name=os_name
        )
        assert out_wp is None
        assert out_env == raw


def test_execute_finalize_cleans_wrapper_dir_on_timeout(tmp_path: Path) -> None:
    """_execute_finalize_process removes its temporary wrapper directory even on timeout."""
    chrome = _make_fake_chrome(tmp_path / "CustomChrome")
    created_dirs: list[Path] = []
    real_mkdtemp = archify_delivery.tempfile.mkdtemp

    def spy_mkdtemp(*args, **kwargs):
        d = real_mkdtemp(*args, **kwargs)
        created_dirs.append(Path(d))
        return d

    seen_envs: list[dict[str, str]] = []

    def raise_timeout(*args, **kwargs):
        seen_envs.append(dict(kwargs.get("env") or {}))
        raise subprocess.TimeoutExpired(cmd="node", timeout=1)

    with mock.patch.dict(os.environ, {"ARCHIFY_CHROME": str(chrome)}, clear=False):
        os.environ.pop("TDQ_ARCHIFY_CHROME_WRAPPED", None)
        os.environ.pop("TDQ_ARCHIFY_CHROME_REAL", None)
        with (
            mock.patch("archify_delivery.platform.system", return_value="Darwin"),
            mock.patch.object(archify_delivery.tempfile, "mkdtemp", side_effect=spy_mkdtemp),
            mock.patch("archify_delivery.subprocess.run", side_effect=raise_timeout),
        ):
            proc, diags = archify_delivery._execute_finalize_process(["node", "fake.mjs"], timeout=1)

    assert proc is None
    assert diags and diags[0]["code"] == "delivery/timeout"
    assert len(created_dirs) == 1
    assert not created_dirs[0].exists()
    assert seen_envs[0]["TDQ_ARCHIFY_CHROME_WRAPPED"] == "1"
    assert seen_envs[0]["TDQ_ARCHIFY_CHROME_REAL"] == str(chrome)


def test_private_environment_sets_darwin_wrapper_inside_worker_tmp(tmp_path: Path) -> None:
    """_private_environment injects macOS ARCHIFY_CHROME wrapper under root/tmp and respects invalid values."""
    chrome = _make_fake_chrome(tmp_path / "WorkerChrome")
    with (
        mock.patch.object(tdq_test_process.sys, "platform", "darwin"),
        mock.patch.dict(os.environ, {"ARCHIFY_CHROME": str(chrome)}, clear=False),
    ):
        os.environ.pop("TDQ_ARCHIFY_CHROME_WRAPPED", None)
        os.environ.pop("TDQ_ARCHIFY_CHROME_REAL", None)
        env_ok = tdq_test_process._private_environment(tmp_path / "worker0")

    wrapper = Path(env_ok["ARCHIFY_CHROME"])
    assert wrapper.is_file()
    assert (tmp_path / "worker0" / "tmp") in wrapper.parents
    assert env_ok["TDQ_ARCHIFY_CHROME_REAL"] == str(chrome)
    assert env_ok["TDQ_ARCHIFY_CHROME_WRAPPED"] == "1"

    with (
        mock.patch.object(tdq_test_process.sys, "platform", "darwin"),
        mock.patch.dict(os.environ, {"ARCHIFY_CHROME": ""}, clear=False),
    ):
        os.environ.pop("TDQ_ARCHIFY_CHROME_WRAPPED", None)
        env_bad = tdq_test_process._private_environment(tmp_path / "worker_bad")
    assert env_bad["ARCHIFY_CHROME"] == ""
    assert "TDQ_ARCHIFY_CHROME_WRAPPED" not in env_bad


def test_patch_archify_visual_check_keychain_flags_idempotent_and_fail_closed(tmp_path: Path) -> None:
    """Local visual-check patch adds exact flags once cleanly and fails closed without anchor."""
    vis = tmp_path / "archify" / "bin" / "visual-check.mjs"
    vis.parent.mkdir(parents=True)
    vis.write_text(
        textwrap.dedent(
            """\
            export function chromeVisualBrowserArgs(profileRoot) {
              const args = [
                '--headless=new',
                '--remote-debugging-pipe',
                '--disable-gpu',
              ];
              return args;
            }
            """
        ),
        encoding="utf-8",
    )

    first = archify_delivery.patch_archify_visual_check_keychain_flags(tmp_path)
    assert first["ok"] is True and first["changed"] is True
    patched = vis.read_text(encoding="utf-8")
    assert "'--use-mock-keychain'" in patched
    assert "'--password-store=basic'" in patched

    second = archify_delivery.patch_archify_visual_check_keychain_flags(tmp_path)
    assert second["ok"] is True and second["changed"] is False
    assert patched.count("'--use-mock-keychain'") == 1
    assert patched.count("'--password-store=basic'") == 1

    # Missing anchor fails closed without mutating unrelated file
    vis.write_text("export function otherFn() { return []; }\n", encoding="utf-8")
    bad = archify_delivery.patch_archify_visual_check_keychain_flags(tmp_path)
    assert bad["ok"] is False


def test_tdq_log_zero_silences_wrapper_and_launcher(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """TDQ_LOG=0 emits 0 B stderr across wrapper & Chrome launcher; TDQ_LOG=1 logs ISO timestamps."""
    import tdq_devtool_mcp

    chrome = _make_fake_chrome(tmp_path / "QuietChrome")
    monkeypatch.setenv("TDQ_LOG", "0")
    capsys.readouterr()

    archify_delivery.prepare_darwin_archify_chrome_env(
        {"ARCHIFY_CHROME": ""}, tmp_path / "w_bad", system_name="Darwin"
    )
    archify_delivery.prepare_darwin_archify_chrome_env(
        {"ARCHIFY_CHROME": str(chrome)}, tmp_path / "w_ok", system_name="Darwin"
    )
    archify_delivery.patch_archify_visual_check_keychain_flags(tmp_path / "missing_archify")
    with (
        mock.patch.object(tdq_devtool_mcp, "is_port_open", return_value=False),
        mock.patch.object(tdq_devtool_mcp, "get_chrome_executable", return_value=""),
    ):
        assert tdq_devtool_mcp.ensure_chrome_running() is False
    assert capsys.readouterr().err == ""

    monkeypatch.setenv("TDQ_LOG", "1")
    archify_delivery.prepare_darwin_archify_chrome_env(
        {"ARCHIFY_CHROME": str(chrome)}, tmp_path / "w_log", system_name="Darwin"
    )
    lines = capsys.readouterr().err.strip().splitlines()
    assert lines
    assert re.search(r"^\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] archify_delivery:", lines[0])
    assert datetime.datetime.fromisoformat(lines[0][1 : lines[0].index("]")])

    touched_fns = {
        "archify_delivery.py": (
            "_now",
            "_is_executable_file",
            "_first_darwin_chrome",
            "_resolve_darwin_chrome_executable",
            "_is_already_wrapped_darwin_chrome",
            "_log_for_env",
            "prepare_darwin_archify_chrome_env",
            "_find_visual_check_path",
            "patch_archify_visual_check_keychain_flags",
            "_prepare_finalize_env",
            "_log_finalize_stderr",
            "_execute_finalize_process",
        ),
        "tdq_test_process.py": (
            "_attach_darwin_archify_chrome_wrapper",
            "_private_environment",
            "IsolatedJob.__init__",
            "IsolatedJob.__enter__",
        ),
        "tdq_devtool_mcp.py": ("_chrome_launch_args",),
    }
    for fname, names in touched_fns.items():
        fn_map = _collect_ast_functions(PLUGIN_SCRIPTS_DIR / fname)
        for name in names:
            assert name in fn_map, f"Missing {fname}::{name}"
            node = fn_map[name]
            loc = (node.end_lineno or node.lineno) - node.lineno + 1
            cyc = _cyclomatic(node)
            assert loc <= 50, f"{fname}::{name} has {loc} LOC (> 50)"
            assert cyc <= 10, f"{fname}::{name} has cyc={cyc} (> 10)"


def test_isolated_job_tdq_log_zero_silences_wrapper_when_env_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """IsolatedJob(env={'TDQ_LOG': '0'}) emits 0 B stderr even when os.environ['TDQ_LOG'] == '1'."""
    chrome = _make_fake_chrome(tmp_path / "JobChrome")
    monkeypatch.setenv("TDQ_LOG", "1")
    monkeypatch.setenv("ARCHIFY_CHROME", str(chrome))
    monkeypatch.delenv("TDQ_ARCHIFY_CHROME_WRAPPED", raising=False)
    capsys.readouterr()

    with mock.patch.object(tdq_test_process.sys, "platform", "darwin"):
        with tdq_test_process.IsolatedJob(tmp_path, env={"TDQ_LOG": "0"}) as job:
            assert Path(job.env["ARCHIFY_CHROME"]).name == "archify-chrome-wrapper.sh"
    assert capsys.readouterr().err == ""


def test_isolated_job_explicit_empty_archify_chrome_stays_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Explicit empty ARCHIFY_CHROME passed to IsolatedJob stays fail-closed even when outer env is wrapped."""
    outer_wrap = _make_fake_chrome(tmp_path / "archify-chrome-wrapper.sh")
    outer_real = _make_fake_chrome(tmp_path / "OuterRealChrome")
    monkeypatch.setenv("ARCHIFY_CHROME", str(outer_wrap))
    monkeypatch.setenv("TDQ_ARCHIFY_CHROME_WRAPPED", "1")
    monkeypatch.setenv("TDQ_ARCHIFY_CHROME_REAL", str(outer_real))

    with mock.patch.object(tdq_test_process.sys, "platform", "darwin"):
        with tdq_test_process.IsolatedJob(
            tmp_path, env={"ARCHIFY_CHROME": "", "TDQ_LOG": "0"}
        ) as job:
            assert job.env["ARCHIFY_CHROME"] == ""
            assert "TDQ_ARCHIFY_CHROME_WRAPPED" not in job.env
            assert "TDQ_ARCHIFY_CHROME_REAL" not in job.env


def test_prepare_darwin_rewraps_when_archify_chrome_overridden_to_real_binary(
    tmp_path: Path,
) -> None:
    """If TDQ_ARCHIFY_CHROME_WRAPPED=1 is inherited while ARCHIFY_CHROME points to another real binary, rewrap it."""
    bin1 = _make_fake_chrome(tmp_path / "ChromeOne")
    bin2 = _make_fake_chrome(tmp_path / "ChromeTwo")
    env_in = {
        "ARCHIFY_CHROME": str(bin2),
        "TDQ_ARCHIFY_CHROME_WRAPPED": "1",
        "TDQ_ARCHIFY_CHROME_REAL": str(bin1),
        "TDQ_LOG": "0",
    }
    wrapped_env, wrapper_path = archify_delivery.prepare_darwin_archify_chrome_env(
        env_in, tmp_path / "rewrap", system_name="Darwin"
    )
    assert wrapper_path is not None and wrapper_path.name == "archify-chrome-wrapper.sh"
    assert wrapped_env["TDQ_ARCHIFY_CHROME_REAL"] == str(bin2)
    assert wrapped_env["TDQ_ARCHIFY_CHROME_WRAPPED"] == "1"
    assert wrapped_env["ARCHIFY_CHROME"] == str(wrapper_path)


def test_isolated_job_does_not_leak_archify_delivery_logs_when_tdq_log_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """IsolatedJob.__enter__ never leaks foreign archify_delivery stderr lines even when TDQ_LOG=1."""
    chrome = _make_fake_chrome(tmp_path / "QuietOnChrome")
    monkeypatch.setenv("TDQ_LOG", "1")
    monkeypatch.setenv("ARCHIFY_CHROME", str(chrome))
    monkeypatch.delenv("TDQ_ARCHIFY_CHROME_WRAPPED", raising=False)
    capsys.readouterr()

    with mock.patch.object(tdq_test_process.sys, "platform", "darwin"):
        with tdq_test_process.IsolatedJob(tmp_path) as job:
            assert Path(job.env["ARCHIFY_CHROME"]).name == "archify-chrome-wrapper.sh"
    assert capsys.readouterr().err == ""
