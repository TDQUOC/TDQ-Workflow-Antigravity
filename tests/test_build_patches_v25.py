#!/usr/bin/env python3
"""Red-Green TDD contract tests for TDQ-JARVIS v2.5 build pipeline and patches (T1.5)."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import stat
import sys
from pathlib import Path
from unittest import mock

import pytest

WORKTREE_ROOT = Path(__file__).resolve().parents[1]
TOOLS_DIR = WORKTREE_ROOT / "tools"
SCRIPTS_DIR = WORKTREE_ROOT / "scripts"
WORKFLOW_YML = WORKTREE_ROOT / ".github" / "workflows" / "build-rust-hooks.yml"

for _entry in (str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import build_agy_plugin
from patches import cli_fixes_a, common_utils, skills_and_agents

CANONICAL_SKILLS = ("tdq-deep", "tdq-plan", "tdq-qc-report", "tdq-setup", "tdq-spec")
CANONICAL_AGENTS = (
    "tdq-explorer.md",
    "tdq-implementer.md",
    "tdq-qc-tester.md",
    "tdq-reviewer.md",
)


def _write_fake_tokens_venv(base_dir: Path) -> Path:
    """Create a fake .venv-tokens interpreter with a stub anthropic_tokenizer module."""
    pkg_dir = base_dir / "fake_site_pkg"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "anthropic_tokenizer.py").write_text(
        "def count_tokens(text: str) -> int:\n"
        "    return max(1, len((text or '').split()))\n",
        encoding="utf-8",
    )
    venv_dir = base_dir / ".venv-tokens"
    if os.name == "nt":
        py_bin = venv_dir / "Scripts" / "python.exe"
        py_bin.parent.mkdir(parents=True, exist_ok=True)
        cmd_wrapper = venv_dir / "Scripts" / "python.cmd"
        cmd_wrapper.write_text(
            f'@echo off\nset "PYTHONPATH={pkg_dir}"\n"{sys.executable}" %*\n',
            encoding="utf-8",
        )
        return cmd_wrapper
    py_bin = venv_dir / "bin" / "python"
    py_bin.parent.mkdir(parents=True, exist_ok=True)
    py_bin.write_text(
        "#!/bin/sh\n"
        f'PYTHONPATH="{pkg_dir}" exec "{sys.executable}" "$@"\n',
        encoding="utf-8",
    )
    py_bin.chmod(0o755)
    return py_bin


def _stage_minimal_token_scripts(stage: Path) -> None:
    """Copy runtime scripts into stage/scripts so token_budget.py imports cleanly."""
    common_utils.copy_clean_tree(
        SCRIPTS_DIR, stage / "scripts", exclude_names=common_utils.EXCLUDED_SCRIPTS
    )


def _populate_minimal_skills_and_agents(root: Path, *, include_portable_check: bool) -> None:
    """Write 5 canonical skills, 1 locked reference, 4 agents, and optional portable_src."""
    for sk in CANONICAL_SKILLS:
        sk_dir = root / "skills" / sk
        sk_dir.mkdir(parents=True, exist_ok=True)
        (sk_dir / "SKILL.md").write_text(
            f"---\nname: {sk}\ndescription: Minimal {sk} skill.\n---\n\n# {sk}\n",
            encoding="utf-8",
        )
    ref_dir = root / "skills" / "tdq-deep" / "references"
    ref_dir.mkdir(parents=True, exist_ok=True)
    ref_text = "# Sample Reference\n\nMinimal rule body.\n"
    (ref_dir / "sample-ref.md").write_text(ref_text, encoding="utf-8")
    digest = hashlib.sha256(ref_text.encode("utf-8")).hexdigest()
    (root / "scripts" / "defaults" / "token-budget.json").write_text(
        json.dumps({"skills/tdq-deep/references/sample-ref.md": {"token": 6, "sha256": digest}})
        + "\n",
        encoding="utf-8",
    )
    if include_portable_check:
        cp_dir = root / "portable_src" / "skills" / "tdq-checkportable"
        cp_dir.mkdir(parents=True, exist_ok=True)
        (cp_dir / "SKILL.md").write_text(
            "---\nname: tdq-checkportable\ndescription: Unwanted.\n---\n",
            encoding="utf-8",
        )
    agents_dir = root / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    for ag in CANONICAL_AGENTS:
        tools = "[read_file, search_web, send_message]" if ag == "tdq-reviewer.md" else "[read_file]"
        (agents_dir / ag).write_text(
            f"---\nname: {ag[:-3]}\ndescription: Agent.\ntools: {tools}\nmodel: inherit\n---\n\n# {ag}\n",
            encoding="utf-8",
        )


def _create_minimal_agy_upstream(root: Path, *, include_portable_check: bool = True) -> Path:
    """Build a minimal AGY-Native v2+ upstream repository tree without hooks/scripts."""
    (root / "scripts" / "defaults" / "domains").mkdir(parents=True, exist_ok=True)
    common_utils.copy_clean_tree(
        SCRIPTS_DIR, root / "scripts", exclude_names=common_utils.EXCLUDED_SCRIPTS
    )
    _populate_minimal_skills_and_agents(root, include_portable_check=include_portable_check)
    (root / "tdq-config.json").write_text('{"version": "2.4.2"}\n', encoding="utf-8")
    return root


def test_build_removes_checkportable_guards_hooks_and_stages_domains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """build() omits tdq-checkportable, skips missing hooks/scripts, and validates domain packs."""
    monkeypatch.setenv("TDQ_LOG", "0")
    upstream = _create_minimal_agy_upstream(tmp_path / "upstream", include_portable_check=True)
    out = tmp_path / "plugin_out"

    with (
        mock.patch.object(build_agy_plugin, "_stage_rust_binaries", return_value={}),
        mock.patch.object(
            build_agy_plugin.agy_hooks,
            "apply_all",
            side_effect=AssertionError("agy_hooks.apply_all must not run when hooks/scripts absent"),
        ),
    ):
        stats = build_agy_plugin.build(
            upstream=upstream, output=out, allow_host_only_skew=True
        )

    assert stats["status"] == "OK"
    actual_skills = sorted(p.name for p in (out / "skills").iterdir() if p.is_dir())
    assert actual_skills == list(CANONICAL_SKILLS)
    assert not (out / "skills" / "tdq-checkportable").exists()
    assert not (out / "hooks").exists()
    assert not (out / "docs" / "tdq" / "token-budget.json").exists()

    domain_file = out / "scripts" / "defaults" / "domains" / "code-build.json"
    assert domain_file.is_file()
    raw = domain_file.read_bytes()
    assert b"\r" not in raw and raw.decode("utf-8").isascii()


def test_build_rejects_non_ascii_and_crlf_domain_pack_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Staging validation fails when scripts/defaults/domains/*.json has non-ASCII or CRLF."""
    monkeypatch.setenv("TDQ_LOG", "0")

    bad_ascii = tmp_path / "bad_ascii"
    (bad_ascii / "scripts" / "defaults" / "domains").mkdir(parents=True)
    (bad_ascii / "scripts" / "defaults" / "domains" / "broken.json").write_text(
        '{"domain_id": "broken", "note": "ti\u1ebfng Vi\u1ec7t"}\n', encoding="utf-8"
    )
    _, errs_ascii = build_agy_plugin.check_domain_pack_defaults(bad_ascii)
    assert errs_ascii and any("non-ASCII" in msg for msg in errs_ascii)

    bad_crlf = tmp_path / "bad_crlf"
    (bad_crlf / "scripts" / "defaults" / "domains").mkdir(parents=True)
    (bad_crlf / "scripts" / "defaults" / "domains" / "crlf.json").write_bytes(
        b'{"domain_id": "crlf"}\r\n'
    )
    _, errs_crlf = build_agy_plugin.check_domain_pack_defaults(bad_crlf)
    assert errs_crlf and any("CRLF" in msg for msg in errs_crlf)

    repo_count, repo_errs = build_agy_plugin.check_domain_pack_defaults(WORKTREE_ROOT)
    assert repo_count >= 8
    assert repo_errs == []


def test_build_real_worktree_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Compiling the actual worktree succeeds cleanly on macOS with allow_host_only_skew=True."""
    monkeypatch.setenv("TDQ_LOG", "0")
    out = tmp_path / "real_plugin_out"
    stats = build_agy_plugin.build(
        upstream=WORKTREE_ROOT, output=out, allow_host_only_skew=True
    )
    assert stats["status"] == "OK"
    assert sorted(p.name for p in (out / "skills").iterdir() if p.is_dir()) == list(CANONICAL_SKILLS)
    assert not (out / "hooks").exists()
    assert not (out / "docs" / "tdq" / "token-budget.json").exists()
    assert (out / "scripts" / "defaults" / "token-budget.json").is_file()
    staged_domains = sorted((out / "scripts" / "defaults" / "domains").glob("*.json"))
    assert len(staged_domains) >= 8
    for dom in staged_domains:
        raw = dom.read_bytes()
        assert b"\r" not in raw and raw.decode("utf-8").isascii()


def test_cli_fixes_a_handles_missing_and_present_codex_mcp(tmp_path: Path) -> None:
    """_patch_remaining_a skips missing tdq_codex_mcp.py cleanly and patches it when present."""
    scripts_dir = tmp_path / "scripts"
    common_utils.copy_clean_tree(
        SCRIPTS_DIR, scripts_dir, exclude_names=common_utils.EXCLUDED_SCRIPTS
    )
    assert not (scripts_dir / "tdq_codex_mcp.py").exists()

    # Must not raise FileNotFoundError when tdq_codex_mcp.py is absent
    cli_fixes_a.apply_all(scripts_dir)

    # When tdq_codex_mcp.py is present, NEW-07 fallback still applies cleanly and idempotently
    cm_dir = tmp_path / "with_cm"
    cm_dir.mkdir()
    cm_path = cm_dir / "tdq_codex_mcp.py"
    cm_path.write_text(
        "def find_lsp(muc, claude_json):\n"
        '    if not isinstance(muc, dict) or not muc.get("command"):\n'
        '        return None, f"{claude_json} has no mcpServers.lsp"\n'
        "    return muc, None\n",
        encoding="utf-8",
    )
    cli_fixes_a._patch_remaining_a(cm_dir)
    patched = cm_path.read_text(encoding="utf-8")
    assert '"mcp_config.json"' in patched
    compile(patched, str(cm_path), "exec")
    cli_fixes_a._patch_remaining_a(cm_dir)
    assert cm_path.read_text(encoding="utf-8") == patched


@pytest.mark.parametrize(
    "label,source",
    [
        (
            "single_line_future_with_shebang_encoding_doc",
            '#!/usr/bin/env python3\n'
            '# -*- coding: utf-8 -*-\n'
            '"""Multi-line module\n'
            'docstring.\n'
            '"""\n'
            'from __future__ import annotations\n\n'
            'import json\n',
        ),
        (
            "multiline_parenthesized_future",
            '#!/usr/bin/env python3\n'
            '"""Module doc."""\n\n'
            'from __future__ import (\n'
            '    annotations,\n'
            '    # keep comment inside parens\n'
            '    division,\n'
            ')\n\n'
            'import sys\n',
        ),
        (
            "multiple_future_statements_with_comments",
            '# coding: utf-8\n'
            'from __future__ import annotations\n'
            '# separator comment\n'
            'from __future__ import print_function\n'
            'VALUE = 1\n',
        ),
        (
            "backslash_continued_future",
            'from __future__ import \\\n'
            '    annotations\n'
            'import os\n',
        ),
        (
            "raw_docstring_without_future",
            '# -*- coding: utf-8 -*-\n'
            'r"""Raw docstring."""\n'
            'import os\n',
        ),
    ],
)
def test_ensure_utf8_import_skips_all_future_imports_and_compiles(
    tmp_path: Path, label: str, source: str
) -> None:
    """ensure_utf8_import places utf8_io after all __future__ imports so compile() passes."""
    target = tmp_path / f"{label}.py"
    target.write_text(source, encoding="utf-8")

    changed = common_utils.ensure_utf8_import(target)
    assert changed is True
    patched = target.read_text(encoding="utf-8")
    assert "import utf8_io" in patched
    compile(patched, "<file>", "exec")

    # Idempotent on second call
    assert common_utils.ensure_utf8_import(target) is False
    assert target.read_text(encoding="utf-8") == patched


def test_ensure_utf8_import_fixes_real_skill_inventory_and_verify_catches_bad_future(
    tmp_path: Path,
) -> None:
    """Real skill_inventory.py compiles after ensure_utf8_import; verify_all_py_ast catches misplaced __future__."""
    si_copy = tmp_path / "skill_inventory.py"
    si_copy.write_text((SCRIPTS_DIR / "skill_inventory.py").read_text(encoding="utf-8"), encoding="utf-8")
    assert common_utils.ensure_utf8_import(si_copy) is True
    compile(si_copy.read_text(encoding="utf-8"), str(si_copy), "exec")

    bad_dir = tmp_path / "bad_py"
    bad_dir.mkdir()
    (bad_dir / "broken_future.py").write_text(
        "import os\nfrom __future__ import annotations\n",
        encoding="utf-8",
    )
    checked, errors = common_utils.verify_all_py_ast(bad_dir)
    assert checked == 1
    assert len(errors) == 1 and "__future__" in errors[0]


def test_skills_and_agents_no_hardcoded_path_and_dynamic_venv_resolution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """skills_and_agents removes hardcoded Windows paths and resolves TDQ_TOKENS_VENV dynamically."""
    src_text = (WORKTREE_ROOT / "tools" / "patches" / "skills_and_agents.py").read_text(
        encoding="utf-8"
    )
    assert "C:\\Users\\admin" not in src_text
    assert "Users/admin" not in src_text

    repo_posix = tmp_path / "repo_posix"
    posix_py = repo_posix / ".venv-tokens" / "bin" / "python"
    posix_py.parent.mkdir(parents=True)
    posix_py.write_text("", encoding="utf-8")

    monkeypatch.delenv("TDQ_TOKENS_VENV", raising=False)
    assert skills_and_agents._resolve_tokens_python(repo_posix) == str(posix_py)

    repo_win = tmp_path / "repo_win"
    win_py = repo_win / ".venv-tokens" / "Scripts" / "python.exe"
    win_py.parent.mkdir(parents=True)
    win_py.write_bytes(b"")
    assert skills_and_agents._resolve_tokens_python(repo_win) == str(win_py)

    custom_env_py = tmp_path / "custom_python"
    custom_env_py.write_text("", encoding="utf-8")
    monkeypatch.setenv("TDQ_TOKENS_VENV", str(custom_env_py))
    assert skills_and_agents._resolve_tokens_python(repo_posix) == str(custom_env_py)

    monkeypatch.delenv("TDQ_TOKENS_VENV", raising=False)
    empty_repo = tmp_path / "empty_repo"
    empty_repo.mkdir()
    with mock.patch.object(importlib.util, "find_spec", return_value=object()):
        assert skills_and_agents._resolve_tokens_python(empty_repo) == sys.executable
    with mock.patch.object(importlib.util, "find_spec", return_value=None):
        assert skills_and_agents._resolve_tokens_python(empty_repo) is None


def test_relock_token_budget_syncs_defaults_without_stray_docs_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """relock_token_budget writes scripts/defaults/token-budget.json and never leaves docs/tdq/token-budget.json."""
    monkeypatch.setenv("TDQ_LOG", "0")
    stage = tmp_path / "stage"
    _stage_minimal_token_scripts(stage)
    ref_dir = stage / "skills" / "tdq-deep" / "references"
    ref_dir.mkdir(parents=True)
    ref_file = ref_dir / "sample.md"
    ref_file.write_text("# Sample\n\nOne two three four five.\n", encoding="utf-8", newline="\n")

    if os.name == "nt":
        # Windows cannot execute .cmd directly via os.execv; mock tokenizer generation cleanly.
        expected_hash = hashlib.sha256(ref_file.read_bytes()).hexdigest()
        defaults_lock = stage / "scripts" / "defaults" / "token-budget.json"
        defaults_lock.parent.mkdir(parents=True, exist_ok=True)
        defaults_lock.write_text(
            json.dumps({"skills/tdq-deep/references/sample.md": {"token": 7, "sha256": expected_hash}})
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
        monkeypatch.setenv("TDQ_TOKENS_VENV", str(tmp_path / "missing_py"))
        assert skills_and_agents.relock_token_budget(stage, repo_root=tmp_path) == 0
    else:
        fake_repo = tmp_path / "fake_repo"
        fake_py = _write_fake_tokens_venv(fake_repo)
        monkeypatch.delenv("TDQ_TOKENS_VENV", raising=False)
        assert skills_and_agents.relock_token_budget(stage, repo_root=fake_repo) == 0
        assert fake_py.is_file()

    defaults_lock = stage / "scripts" / "defaults" / "token-budget.json"
    assert defaults_lock.is_file()
    assert b"\r\n" not in defaults_lock.read_bytes()
    data = json.loads(defaults_lock.read_text(encoding="utf-8"))
    assert "skills/tdq-deep/references/sample.md" in data
    assert not (stage / "docs" / "tdq" / "token-budget.json").exists()
    assert not (stage / "docs").exists()

    # Negative check: stale lock without tokenizer must raise RuntimeError
    ref_file.write_text("# Modified\n\nChanged content.\n", encoding="utf-8")
    monkeypatch.setenv("TDQ_TOKENS_VENV", str(tmp_path / "nonexistent_py"))
    with pytest.raises(RuntimeError, match="token_budget"):
        skills_and_agents.relock_token_budget(stage, repo_root=tmp_path)


def test_build_invokes_legacy_hooks_patchers_when_hooks_scripts_exists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """When legacy upstream has hooks/scripts/, build() invokes agy_hooks and agy_dispatch."""
    monkeypatch.setenv("TDQ_LOG", "0")
    upstream = _create_minimal_agy_upstream(tmp_path / "legacy", include_portable_check=True)
    (upstream / "hooks" / "scripts").mkdir(parents=True)
    (upstream / "hooks" / "scripts" / "dummy.py").write_text("VALUE = 1\n", encoding="utf-8")
    out = tmp_path / "legacy_out"

    with (
        mock.patch.object(build_agy_plugin, "_stage_rust_binaries", return_value={}),
        mock.patch.object(build_agy_plugin.agy_hooks, "apply_all") as hooks_mock,
        mock.patch.object(build_agy_plugin.agy_dispatch, "apply_dispatch") as dispatch_mock,
    ):
        stats = build_agy_plugin.build(
            upstream=upstream, output=out, allow_host_only_skew=True
        )

    assert stats["status"] == "OK"
    hooks_mock.assert_called_once()
    dispatch_mock.assert_called_once()
    assert not (out / "skills" / "tdq-checkportable").exists()


def test_agent_frontmatters_keeps_tdq_reviewer_strictly_readonly(tmp_path: Path) -> None:
    """AGENT_FRONTMATTERS and transform_agents preserve tdq-reviewer.md with 0 write/command tools."""
    meta = skills_and_agents.AGENT_FRONTMATTERS["tdq-reviewer.md"]
    tools = list(meta["tools"])  # type: ignore[arg-type]
    for banned in ("edit_file", "write_file", "run_command", "Edit", "Write", "Bash"):
        assert banned not in tools
    assert "read_file" in tools

    stage = tmp_path / "stage"
    agents_dir = stage / "agents"
    agents_dir.mkdir(parents=True)
    (agents_dir / "tdq-reviewer.md").write_text(
        "---\nname: tdq-reviewer\ntools: [read_file, edit_file, run_command]\n---\n\n# Reviewer\n",
        encoding="utf-8",
    )
    assert skills_and_agents.transform_agents(stage) == 1
    out = (agents_dir / "tdq-reviewer.md").read_text(encoding="utf-8")
    for banned in ("edit_file", "write_file", "run_command"):
        line = next(ln for ln in out.splitlines() if ln.startswith("tools:"))
        assert banned not in line
    assert "NO edit_file|write_file|run_command" in out


def test_build_rust_hooks_workflow_includes_domain_and_mcp_policy_paths() -> None:
    """build-rust-hooks.yml triggers on domains/** and mcp-policy.default.json for push and PR."""
    raw = WORKFLOW_YML.read_text(encoding="utf-8")
    push_block = raw.split("  push:", 1)[1].split("  pull_request:", 1)[0]
    pr_block = raw.split("  pull_request:", 1)[1].split("  workflow_dispatch:", 1)[0]
    for block_name, block in (("push", push_block), ("pull_request", pr_block)):
        assert "'hooks/rust/tdq-dispatch/**'" in block, f"Missing rust path in {block_name}"
        assert "'scripts/defaults/domains/**'" in block, f"Missing domains/** in {block_name}"
        assert "'scripts/defaults/mcp-policy.default.json'" in block, (
            f"Missing mcp-policy.default.json in {block_name}"
        )


def test_owned_patch_functions_respect_50_loc_limit() -> None:
    """All functions in modified/created T1.5 build/patch modules stay <= 50 lines."""
    targets = (
        WORKTREE_ROOT / "tools" / "build_agy_plugin.py",
        WORKTREE_ROOT / "tools" / "patches" / "common_utils.py",
        WORKTREE_ROOT / "tools" / "patches" / "skills_and_agents.py",
        WORKTREE_ROOT / "tests" / "test_build_patches_v25.py",
    )
    for path in targets:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                assert span <= 50, f"{path.name}:{node.name} has {span} lines (> 50)"

    cli_tree = ast.parse(
        (WORKTREE_ROOT / "tools" / "patches" / "cli_fixes_a.py").read_text(encoding="utf-8")
    )
    patch_rem = next(
        n
        for n in ast.walk(cli_tree)
        if isinstance(n, ast.FunctionDef) and n.name == "_patch_remaining_a"
    )
    assert (patch_rem.end_lineno - patch_rem.lineno + 1) <= 50


def _seed_4target_bins(bin_dir: Path, version: str, host_exe: Path | None) -> None:
    """Populate 4 target binaries with valid magic bytes (using real host exe when given)."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    magic_map = {
        "tdq-dispatch.exe": b"MZ\x90\x00test-win",
        "tdq-dispatch-linux-x86_64": b"\x7fELF\x02\x01\x01\x00test-lin",
        "tdq-dispatch-darwin-arm64": b"\xcf\xfa\xed\xfetest-arm64",
        "tdq-dispatch-darwin-x64": b"\xcf\xfa\xed\xfetest-x64",
    }
    for _, name in build_agy_plugin._BINARY_TARGETS:
        dst = bin_dir / name
        if host_exe is not None and build_agy_plugin._is_host_target(
            "darwin" if "darwin" in name else ("windows" if name.endswith(".exe") else "linux"), name
        ):
            dst.write_bytes(host_exe.read_bytes())
        else:
            dst.write_bytes(magic_map[name])
        if os.name != "nt":
            dst.chmod(0o755)


def test_build_writes_merged_bin_versions_and_strict_verify(tmp_path: Path) -> None:
    """build() and --verify enforce 4/4 magic, bin-versions.json, SHA256SUMS without skew."""
    upstream = _create_minimal_agy_upstream(tmp_path / "up", include_portable_check=False)
    ver = build_agy_plugin._expected_plugin_version(upstream, upstream / "bin")
    host_bin = WORKTREE_ROOT / "plugins" / "tdq-workflow-agy" / "bin" / "tdq-dispatch"
    real_host = host_bin if host_bin.is_file() else None
    prebuilt = upstream / "hooks" / "rust" / "tdq-dispatch" / "prebuilt"
    _seed_4target_bins(prebuilt, ver, real_host)
    _seed_4target_bins(upstream / "bin", ver, real_host)
    with mock.patch.object(build_agy_plugin, "_probe_host_binary_version", return_value=(True, ver)):
        build_agy_plugin.write_bin_metadata_files(prebuilt, ver)
        build_agy_plugin.write_bin_metadata_files(upstream / "bin", ver)
        out = tmp_path / "out"
        res = build_agy_plugin.build(upstream=upstream, output=out, allow_host_only_skew=False)
        assert res["status"] == "OK"
        assert (out / "bin" / "bin-versions.json").is_file()
        assert (out / "bin" / "SHA256SUMS").is_file()
        v_res = build_agy_plugin.verify_release_bundle(upstream=upstream, output=out)
        assert v_res["targets_verified"] == 4
        assert v_res["status"] == "OK"


def test_verify_release_bundle_rejects_missing_or_tampered_target(tmp_path: Path) -> None:
    """Strict verify fails closed on missing darwin-x64 or tampered linux sha256."""
    upstream = _create_minimal_agy_upstream(tmp_path / "up2", include_portable_check=False)
    ver = build_agy_plugin._expected_plugin_version(upstream, upstream / "bin")
    prebuilt = upstream / "hooks" / "rust" / "tdq-dispatch" / "prebuilt"
    _seed_4target_bins(prebuilt, ver, None)
    _seed_4target_bins(upstream / "bin", ver, None)
    with mock.patch.object(build_agy_plugin, "_probe_host_binary_version", return_value=(True, ver)):
        build_agy_plugin.write_bin_metadata_files(prebuilt, ver)
        build_agy_plugin.write_bin_metadata_files(upstream / "bin", ver)
        out = tmp_path / "out2"
        build_agy_plugin.build(upstream=upstream, output=out, allow_host_only_skew=False)
        (out / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(b"\x7fELFtampered")
        with pytest.raises(RuntimeError):
            build_agy_plugin.verify_release_bundle(upstream=upstream, output=out)
        (out / "bin" / "tdq-dispatch-darwin-x64").unlink()
        assert build_agy_plugin.main(["--verify", "--upstream", str(upstream), "--output", str(out)]) == 1


def test_install_prepare_unix_binary_refreshes_stale_copy(tmp_path: Path) -> None:
    """_prepare_unix_binary replaces existing stale tdq-dispatch when target binary changes."""
    import install_agy_plugin

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    target_name = install_agy_plugin._unix_target_binary_name()
    (bin_dir / target_name).write_bytes(b"new-v281-binary")
    (bin_dir / "tdq-dispatch").write_bytes(b"stale-v280-binary")
    res = install_agy_plugin._prepare_unix_binary(bin_dir)
    assert res is not None
    assert (bin_dir / "tdq-dispatch").read_bytes() == b"new-v281-binary"
