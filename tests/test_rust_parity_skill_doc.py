"""Golden parity tests comparing Rust `tdq skill` and `tdq doc` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
SCRIPTS_DIR = PLUGIN_ROOT / "scripts"
ISO_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
import tdq_doc_server


def _resolve_release_binary() -> Path | None:
    bin_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    candidates: list[Path] = []
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin:
        candidates.append(Path(env_bin))
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if cargo_target:
        candidates.append(Path(cargo_target) / "release" / bin_name)
    candidates.extend([
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / bin_name,
        PLUGIN_ROOT / "bin" / bin_name,
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


@pytest.fixture(scope="module")
def tdq_binaries(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_release_binary()
    if exe is None:
        pytest.skip("Native tdq-dispatch release binary not built")
    work = tmp_path_factory.mktemp("tdq_skill_doc_bin")
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = work / alias_name
    shutil.copy2(exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias, exe


def _run_tdq(
    tdq_bin: Path,
    args: list[str],
    *,
    cwd: Path,
    rust_cli: bool = True,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )


def _write_skill(root: Path, skill_dir: str, frontmatter: str) -> Path:
    path = root / skill_dir / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter.strip()}\n---\n\n# Body\n", encoding="utf-8")
    return path


def _build_4root_fixture(tmp_path: Path) -> tuple[Path, Path]:
    home = tmp_path / "home"
    proj = tmp_path / "project"
    builtin_dir = home / ".gemini" / "antigravity" / "builtin" / "skills"
    plugins_dir = home / ".gemini" / "config" / "plugins"
    user_dir = home / ".gemini" / "config" / "skills"

    _write_skill(
        builtin_dir,
        "run-workflow",
        "name: run-workflow\ndescription: >-\n  Execute multi-step workflows and fan-out tasks.\n",
    )
    _write_skill(
        builtin_dir,
        "automation",
        "name: automation\ndescription: Schedule recurring cron jobs and background timers.\n",
    )
    _write_skill(
        plugins_dir / "chrome-devtools-plugin" / "skills",
        "debug-optimize-lcp",
        "name: debug-optimize-lcp\n"
        "description: Guides debugging and optimizing Largest Contentful Paint (LCP) and web page speed.\n"
        'globs:\n  - "*.html"\n  - "*.css"\n',
    )
    (plugins_dir / "chrome-devtools-plugin" / "plugin.json").write_text(
        json.dumps({"name": "chrome-devtools-plugin"}), encoding="utf-8"
    )
    _write_skill(
        plugins_dir / "disabled-plugin" / "skills",
        "hidden-skill",
        "name: hidden-skill\ndescription: Disabled via config.json.\n",
    )
    (plugins_dir / "disabled-plugin" / "plugin.json").write_text(
        json.dumps({"name": "disabled-plugin"}), encoding="utf-8"
    )
    _write_skill(
        plugins_dir / "shipped-off" / "skills",
        "shipped-off-skill",
        "name: shipped-off-skill\ndescription: Disabled by plugin.json.\n",
    )
    (plugins_dir / "shipped-off" / "plugin.json").write_text(
        json.dumps({"name": "shipped-off", "disabled": True}), encoding="utf-8"
    )
    _write_skill(
        plugins_dir / "tdq-workflow-agy" / "skills",
        "tdq-spec",
        "name: tdq-spec\ndescription: Draft a TDQ specification with Before-After narrative.\n",
    )
    (plugins_dir / "tdq-workflow-agy" / "plugin.json").write_text(
        json.dumps({"name": "tdq-workflow-agy"}), encoding="utf-8"
    )
    (home / ".gemini" / "config" / "config.json").write_text(
        json.dumps({"plugins": {"disabled-plugin": {"enabled": False}}}), encoding="utf-8"
    )
    _write_skill(
        user_dir,
        "custom-helper",
        'name: custom-helper\ndescription: Personal helper skill.\ntrigger: "custom helper"\n',
    )
    _write_skill(
        proj / ".agents" / "skills",
        "ws-checker",
        'name: ws-checker\ndescription: Workspace Python checker.\nglobs: ["*.py"]\n',
    )
    return home, proj


def _build_doc_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "doc_repo"
    (repo / "docs" / "tdq" / "spec").mkdir(parents=True)
    (repo / ".tdq-runtime").mkdir(parents=True)
    (repo / "README.md").write_text("# Readme\n", encoding="utf-8")
    (repo / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (repo / "docs" / "tdq" / "spec" / "preview.html").write_text(
        "<!DOCTYPE html><html><body>OK</body></html>", encoding="utf-8"
    )
    (repo / "docs" / "tdq" / "spec" / "my spec.md").write_text(
        "# Tiếng Việt Spec\n\nNội dung.\n", encoding="utf-8"
    )
    return repo


def test_skill_inventory_and_loc_parity(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    home, proj = _build_4root_fixture(tmp_path)
    env = {"HOME": str(home), "USERPROFILE": str(home), "TDQ_KHONG_CHAM_MAY": "1"}

    for extra_args in [
        ["--project", str(proj), "--json", "--no-agy-cli"],
        ["--project", str(proj), "--loc", "lcp", "--json", "--no-agy-cli"],
        ["--project", str(proj), "--loc", "lcp", "--no-agy-cli"],
        ["--project", str(proj), "--loc", "lcp", "--tat-ca", "--no-agy-cli"],
    ]:
        r_res = _run_tdq(tdq_bin, ["skill", *extra_args], cwd=proj, rust_cli=True, extra_env=env)
        p_res = _run_tdq(tdq_bin, ["skill", *extra_args], cwd=proj, rust_cli=False, extra_env=env)
        assert r_res.returncode == p_res.returncode == 0, r_res.stderr
        if "--json" in extra_args:
            assert json.loads(r_res.stdout) == json.loads(p_res.stdout)
        else:
            assert r_res.stdout == p_res.stdout

    # Verify direct Rust CLI handles `skill` natively without rc=20 fallback.
    direct = subprocess.run(
        [str(dispatch_exe), "cli", "skill", "--project", str(proj), "--json", "--no-agy-cli"],
        cwd=str(proj),
        env={**os.environ, **env, "TDQ_LOG": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert direct.returncode == 0


@pytest.mark.parametrize(
    "match_args",
    [
        ["--match", "toi uu LCP trang web app.html", "--files", "web/app.html", "--top", "3"],
        ["--match", "chay workflow song song", "--top", "5"],
        ["--match", "run tdq-spec for auth", "--top", "5"],
        ["--match", "python checker", "--files", "app/main.py", "--top", "3"],
        ["--match", "nonexistent_term_xyz", "--top", "3"],
    ],
)
def test_skill_match_json_and_table_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path, match_args: list[str]
) -> None:
    tdq_bin, _ = tdq_binaries
    home, proj = _build_4root_fixture(tmp_path)
    env = {"HOME": str(home), "USERPROFILE": str(home), "TDQ_KHONG_CHAM_MAY": "1"}

    for fmt_args in [["--json"], []]:
        args = ["skill", "--project", str(proj), "--no-agy-cli", *match_args, *fmt_args]
        r_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True, extra_env=env)
        p_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False, extra_env=env)
        assert r_res.returncode == p_res.returncode == 0
        if fmt_args:
            assert json.loads(r_res.stdout) == json.loads(p_res.stdout)
        else:
            assert r_res.stdout == p_res.stdout


def test_skill_env_overrides_and_agy_plugin_cache(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    home, proj = _build_4root_fixture(tmp_path)
    alt_builtin = tmp_path / "alt_builtin"
    _write_skill(alt_builtin, "env-builtin-skill", "name: env-builtin-skill\ndescription: Override root.\n")

    res_ov = subprocess.run(
        [str(dispatch_exe), "cli", "skill", "--project", str(proj), "--json", "--no-agy-cli"],
        cwd=str(proj),
        env={
            **os.environ,
            "HOME": str(home),
            "USERPROFILE": str(home),
            "TDQ_LOG": "0",
            "TDQ_AGY_BUILTIN_SKILLS": str(alt_builtin),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert res_ov.returncode == 0
    names_ov = {s["name"] for s in json.loads(res_ov.stdout)["skills"]}
    assert "env-builtin-skill" in names_ov
    assert "run-workflow" not in names_ov

    # Mock `agy` CLI on PATH and verify cache hits on second run and invalidates on mtime change.
    bin_dir = tmp_path / "mock_bin"
    bin_dir.mkdir()
    counter = tmp_path / "agy_calls.txt"
    payload = json.dumps([
        {
            "name": "chrome-devtools-plugin",
            "enabled": False,
            "path": str(home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin"),
        }
    ])
    if platform.system() == "Windows":
        (bin_dir / "agy.cmd").write_text(
            f"@echo off\r\necho call>>\"{counter}\"\r\necho {payload}\r\n",
            encoding="utf-8",
        )
    else:
        sh = bin_dir / "agy"
        sh.write_text(f"#!/bin/sh\necho call >> '{counter}'\nprintf '%s\\n' '{payload}'\n", encoding="utf-8")
        sh.chmod(0o755)

    env_agy = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}",
        "TDQ_KHONG_CHAM_MAY": "0",
        "TDQ_NO_AGY_CLI": "0",
    }
    first = _run_tdq(tdq_bin, ["skill", "--project", str(proj), "--json"], cwd=proj, rust_cli=True, extra_env=env_agy)
    assert first.returncode == 0
    assert "debug-optimize-lcp" not in {s["name"] for s in json.loads(first.stdout)["skills"]}
    assert (proj / ".tdq-runtime" / "agy-plugins-cache.json").is_file()
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 1

    for use_rust in (True, False):
        second = _run_tdq(tdq_bin, ["skill", "--project", str(proj), "--json"], cwd=proj, rust_cli=use_rust, extra_env=env_agy)
        assert second.returncode == 0
        assert len(counter.read_text(encoding="utf-8").splitlines()) == 1

    # Delete cache and verify Python populates and hits `.tdq-runtime/agy-plugins-cache.json`.
    (proj / ".tdq-runtime" / "agy-plugins-cache.json").unlink()
    py_first = _run_tdq(tdq_bin, ["skill", "--project", str(proj), "--json"], cwd=proj, rust_cli=False, extra_env=env_agy)
    assert py_first.returncode == 0
    assert "debug-optimize-lcp" not in {s["name"] for s in json.loads(py_first.stdout)["skills"]}
    assert (proj / ".tdq-runtime" / "agy-plugins-cache.json").is_file()
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 2
    py_second = _run_tdq(tdq_bin, ["skill", "--project", str(proj), "--json"], cwd=proj, rust_cli=False, extra_env=env_agy)
    assert py_second.returncode == 0
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 2

    time.sleep(0.02)
    cfg = home / ".gemini" / "config" / "config.json"
    cfg.write_text(cfg.read_text(encoding="utf-8"), encoding="utf-8")
    third = _run_tdq(tdq_bin, ["skill", "--project", str(proj), "--json"], cwd=proj, rust_cli=True, extra_env=env_agy)
    assert third.returncode == 0
    assert len(counter.read_text(encoding="utf-8").splitlines()) == 3


def test_skill_files_do_not_leak_framework_skill_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    home, proj = _build_4root_fixture(tmp_path)
    _write_skill(
        home / ".gemini" / "config" / "plugins" / "tdq-workflow-agy" / "skills",
        "tdq-deep",
        "name: tdq-deep\ndescription: Orchestrate TDQ Express/Deep Path tasks.\n",
    )
    _write_skill(
        proj / ".agents" / "skills",
        "md-helper",
        'name: md-helper\ndescription: Helper for markdown documents.\nglobs: ["*.md"]\n',
    )
    env = {"HOME": str(home), "USERPROFILE": str(home), "TDQ_KHONG_CHAM_MAY": "1"}
    args = [
        "skill", "--project", str(proj), "--no-agy-cli",
        "--match", "edit markdown guide", "--files", "skills/tdq-deep/SKILL.md", "--json",
    ]
    r_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True, extra_env=env)
    p_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False, extra_env=env)
    assert r_res.returncode == p_res.returncode == 0
    r_data = json.loads(r_res.stdout)
    p_data = json.loads(p_res.stdout)
    assert r_data == p_data
    assert all(m["name"] != "tdq-deep" for m in r_data["matches"])
    assert r_data["matches"][0]["name"] == "md-helper"


def test_doc_status_and_url_no_start_parity(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    repo = _build_doc_repo(tmp_path)
    env = {"TDQ_PREVIEW_HOST": "127.0.0.1"}

    for args in [
        ["doc", "status", "--root", str(repo), "--json"],
        ["doc", "status", "--root", str(repo)],
        ["doc", "url", "docs/tdq/spec/my spec.md", "docs/tdq/spec/preview.html", "--root", str(repo), "--no-start"],
        ["doc", "url", "docs/tdq/spec/my spec.md", "docs/tdq/spec/preview.html", "--root", str(repo), "--no-start", "--json"],
        ["doc", "url", ".env", "--root", str(repo), "--no-start", "--json"],
    ]:
        r_res = _run_tdq(tdq_bin, args, cwd=repo, rust_cli=True, extra_env=env)
        p_res = _run_tdq(tdq_bin, args, cwd=repo, rust_cli=False, extra_env=env)
        assert r_res.returncode == p_res.returncode
        if "--json" in args:
            assert json.loads(r_res.stdout) == json.loads(p_res.stdout)
        else:
            assert r_res.stdout == p_res.stdout

    # Reject unsafe TDQ_PREVIEW_HOST just like Python.
    bad = _run_tdq(
        tdq_bin,
        ["doc", "status", "--root", str(repo), "--json"],
        cwd=repo,
        rust_cli=True,
        extra_env={"TDQ_PREVIEW_HOST": "0.0.0.0"},
    )
    assert bad.returncode == 1
    assert json.loads(bad.stdout)["ok"] is False

    # `tdq doc serve --help` returns rc=20 from Rust CLI and passes through to Python.
    direct_serve = subprocess.run(
        [str(dispatch_exe), "cli", "doc", "serve", "--help"],
        cwd=str(repo),
        env={**os.environ, "TDQ_LOG": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert direct_serve.returncode == 20
    passthru = _run_tdq(tdq_bin, ["doc", "serve", "--help"], cwd=repo, rust_cli=True)
    assert passthru.returncode == 0
    assert "usage:" in passthru.stdout.lower()


def test_doc_live_server_url_status_ensure_and_stop_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    repo = _build_doc_repo(tmp_path)
    env = {"TDQ_PREVIEW_HOST": "127.0.0.1"}

    server, _base_url, info = tdq_doc_server.start_in_process_server(repo, host="127.0.0.1", port=0)
    try:
        state_path = repo / ".tdq-runtime" / "doc-server.json"
        state_path.write_text(
            json.dumps({
                "pid": os.getpid(),
                "host": "127.0.0.1",
                "source": "env",
                "port": info["port"],
                "repo_root": str(repo.resolve()),
            }),
            encoding="utf-8",
        )
        for args in [
            ["doc", "status", "--root", str(repo), "--json"],
            ["doc", "status", "--root", str(repo)],
            ["doc", "ensure", "--root", str(repo), "--json"],
            ["doc", "url", "docs/tdq/spec/my spec.md", "docs/tdq/spec/preview.html", "README.md", "--root", str(repo)],
            ["doc", "url", "docs/tdq/spec/my spec.md", "docs/tdq/spec/preview.html", "--root", str(repo), "--json"],
        ]:
            r_res = _run_tdq(tdq_bin, args, cwd=repo, rust_cli=True, extra_env=env)
            p_res = _run_tdq(tdq_bin, args, cwd=repo, rust_cli=False, extra_env=env)
            assert r_res.returncode == p_res.returncode == 0
            if "--json" in args:
                assert json.loads(r_res.stdout) == json.loads(p_res.stdout)
            else:
                assert r_res.stdout == p_res.stdout

        # Confirm Rust handled `ensure` and `url` directly without delegating (rc != 20).
        for sub in [
            ["doc", "ensure", "--root", str(repo), "--json"],
            ["doc", "url", "docs/tdq/spec/preview.html", "--root", str(repo)],
        ]:
            d = subprocess.run(
                [str(dispatch_exe), "cli", *sub],
                cwd=str(repo),
                env={**os.environ, **env, "TDQ_LOG": "0"},
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=15,
                check=False,
            )
            assert d.returncode == 0
    finally:
        server.shutdown()
        server.server_close()

    # Cold `ensure` / `url` without `--no-start` delegates (rc=20) so Python spawns daemon, then stop works.
    (repo / ".tdq-runtime" / "doc-server.json").unlink(missing_ok=True)
    cold = subprocess.run(
        [str(dispatch_exe), "cli", "doc", "url", "docs/tdq/spec/preview.html", "--root", str(repo)],
        cwd=str(repo),
        env={**os.environ, **env, "TDQ_LOG": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert cold.returncode == 20

    try:
        spawned = _run_tdq(
            tdq_bin,
            ["doc", "url", "docs/tdq/spec/preview.html", "--root", str(repo), "--json"],
            cwd=repo,
            rust_cli=True,
            extra_env=env,
        )
        assert spawned.returncode == 0
        url_data: dict[str, Any] = json.loads(spawned.stdout)
        assert url_data["ok"] is True

        stopped = _run_tdq(tdq_bin, ["doc", "stop", "--root", str(repo), "--json"], cwd=repo, rust_cli=True, extra_env=env)
        assert stopped.returncode == 0
        stop_data = json.loads(stopped.stdout)
        assert stop_data["ok"] is True and stop_data["stopped"] is True
    finally:
        tdq_doc_server.stop_server(repo)


def test_skill_and_doc_tdq_log_contract(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_binaries
    home, proj = _build_4root_fixture(tmp_path)
    repo = _build_doc_repo(tmp_path)

    s_quiet = _run_tdq(
        tdq_bin,
        ["skill", "--project", str(proj), "--json", "--no-agy-cli"],
        cwd=proj,
        rust_cli=True,
        tdq_log="0",
        extra_env={"HOME": str(home), "USERPROFILE": str(home)},
    )
    assert s_quiet.returncode == 0 and s_quiet.stderr == ""

    s_loud = _run_tdq(
        tdq_bin,
        ["skill", "--project", str(proj), "--json", "--no-agy-cli"],
        cwd=proj,
        rust_cli=True,
        tdq_log="1",
        extra_env={"HOME": str(home), "USERPROFILE": str(home)},
    )
    assert s_loud.returncode == 0 and ISO_RE.search(s_loud.stderr)

    d_quiet = _run_tdq(
        tdq_bin,
        ["doc", "status", "--root", str(repo), "--json"],
        cwd=repo,
        rust_cli=True,
        tdq_log="0",
        extra_env={"TDQ_PREVIEW_HOST": "127.0.0.1"},
    )
    assert d_quiet.returncode == 0 and d_quiet.stderr == ""

    d_loud = _run_tdq(
        tdq_bin,
        ["doc", "status", "--root", str(repo), "--json"],
        cwd=repo,
        rust_cli=True,
        tdq_log="1",
        extra_env={"TDQ_PREVIEW_HOST": "127.0.0.1"},
    )
    assert d_loud.returncode == 0 and ISO_RE.search(d_loud.stderr)
