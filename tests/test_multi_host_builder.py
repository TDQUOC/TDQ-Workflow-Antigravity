#!/usr/bin/env python3
"""RED->GREEN TDD tests for T3.1: single-source multi-host plugin builder and 3-plugin script parity."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import sys
from pathlib import Path
from unittest import mock

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = REPO_ROOT / "tools"
SCRIPTS_DIR = REPO_ROOT / "scripts"
for entry in (str(REPO_ROOT), str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)


def _seed_fake_repo(base: Path) -> Path:
    repo = base / "repo"
    (repo / "scripts" / "defaults" / "domains").mkdir(parents=True)
    (repo / "plugins" / "tdq-workflow-agy" / "scripts" / "defaults" / "domains").mkdir(parents=True)
    (repo / "plugins" / "tdq-workflow-agy" / "rules").mkdir(parents=True)
    (repo / "plugins" / "tdq-workflow-agy" / "skills" / "tdq-deep").mkdir(parents=True)
    (repo / "plugins" / "tdq-workflow-agy" / "agents").mkdir(parents=True)

    manifest = {
        "name": "tdq-workflow-agy",
        "version": "2.11.0",
        "host": "antigravity",
        "scripts": ["alpha.py", "tdq_hook_exec.mjs", "tdq_mcp_launcher.mjs", "tdq_setup_hosts.py"],
        "skills": ["tdq-deep"],
        "agents": ["tdq-reviewer.md"],
        "mcp_servers": ["lsp"],
    }
    (repo / "plugins" / "tdq-workflow-agy" / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    (repo / "tdq-config.json").write_text('{"version": "2.11.0"}\n', encoding="utf-8")

    # Shared SSOT scripts/ + non-allowlisted repo-only script
    (repo / "scripts" / "alpha.py").write_bytes(b'"""Alpha."""\nVAL = 1\n')
    (repo / "scripts" / "tdq_hook_exec.mjs").write_bytes(b"export function main() { return 0; }\n")
    (repo / "scripts" / "tdq_mcp_launcher.mjs").write_bytes(b"export function resolvePluginRoot() { return ''; }\n")
    (repo / "scripts" / "tdq_setup_hosts.py").write_bytes(b'"""Setup."""\nHOST = "multi"\n')
    (repo / "scripts" / "repo_only_tool.py").write_bytes(b"# repo-only script not shipped\n")
    (repo / "scripts" / "defaults" / "domains" / "code-build.json").write_bytes(b'{"domain_id":"code-build"}\n')

    # Root skills & agents (including tdq-reviewer with AGY tools)
    (repo / "skills" / "tdq-deep" / "references").mkdir(parents=True)
    (repo / "skills" / "tdq-deep" / "SKILL.md").write_text(
        "---\nname: tdq-deep\ndescription: Orchestrate workflow.\n---\n\nUse `edit_file`, `run_command`, `${PLUGIN_ROOT}`.\n",
        encoding="utf-8",
    )
    (repo / "skills" / "tdq-deep" / "references" / "soul.md").write_text("# Soul\n", encoding="utf-8")
    (repo / "agents").mkdir(parents=True)
    (repo / "agents" / "tdq-reviewer.md").write_text(
        "---\nname: tdq-reviewer\ndescription: Read-only reviewer.\ntools: [read_file, search_web, send_message]\nmodel: inherit\n---\n\n# Reviewer\n",
        encoding="utf-8",
    )
    (repo / "agents" / "tdq-explorer.md").write_text(
        "---\nname: tdq-explorer\ndescription: Explorer.\ntools: [read_file, write_file, run_command]\nmodel: flash\n---\n\n# Explorer\n",
        encoding="utf-8",
    )
    (repo / "agents" / "tdq-implementer.md").write_text(
        "---\nname: tdq-implementer\ndescription: Implementer.\ntools: [read_file, edit_file, write_file, run_command]\nmodel: inherit\n---\n\n# Implementer\n",
        encoding="utf-8",
    )
    (repo / "agents" / "tdq-qc-tester.md").write_text(
        "---\nname: tdq-qc-tester\ndescription: QC Tester.\ntools: [read_file, edit_file, write_file, run_command]\nmodel: inherit\n---\n\n# QC\n",
        encoding="utf-8",
    )
    return repo


def _dir_lf_digest(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            h.update(p.relative_to(root).as_posix().encode("utf-8"))
            h.update(b"\0")
            h.update(p.read_bytes())
    return h.hexdigest()


def test_build_multi_host_plugins_idempotent_lf_and_check_catches_crlf(tmp_path: Path) -> None:
    """Running builder 2x produces identical hashes; --check detects 1-byte CRLF or drift."""
    import build_multi_host_plugins

    repo = _seed_fake_repo(tmp_path)
    res1 = build_multi_host_plugins.build_all(repo_root=repo, targets=["agy", "claude", "codex"])
    assert res1["ok"] is True
    snap1 = {t: _dir_lf_digest(repo / p) for t, p in (("agy", "plugins/tdq-workflow-agy"), ("claude", "claude-plugin"), ("codex", "codex-plugin"))}

    res2 = build_multi_host_plugins.build_all(repo_root=repo, targets=["agy", "claude", "codex"])
    assert res2["ok"] is True
    snap2 = {t: _dir_lf_digest(repo / p) for t, p in (("agy", "plugins/tdq-workflow-agy"), ("claude", "claude-plugin"), ("codex", "codex-plugin"))}
    assert snap1 == snap2

    # Non-allowlisted repo script must NOT leak into plugin bundles
    for p in ("plugins/tdq-workflow-agy/scripts", "claude-plugin/scripts", "codex-plugin/scripts"):
        assert (repo / p / "tdq_hook_exec.mjs").is_file()
        assert not (repo / p / "repo_only_tool.py").exists()

    # Check mode passes cleanly
    assert build_multi_host_plugins.main(["--repo-root", str(repo), "--check"]) == 0

    # Inject 1 CRLF byte into claude-plugin/scripts/alpha.py -> --check MUST fail!
    target_alpha = repo / "claude-plugin" / "scripts" / "alpha.py"
    target_alpha.write_bytes(b'"""Alpha."""\r\nVAL = 1\n')
    assert build_multi_host_plugins.main(["--repo-root", str(repo), "--check"]) == 1


def test_sync_plugin_scripts_ssot_from_root_to_three_plugins(tmp_path: Path) -> None:
    """sync_plugin_scripts reads manifest allowlist and checks/syncs scripts/ -> 3 plugins."""
    import build_multi_host_plugins
    import sync_plugin_scripts

    repo = _seed_fake_repo(tmp_path)
    build_multi_host_plugins.build_all(repo_root=repo, targets=["agy", "claude", "codex"])
    assert sync_plugin_scripts.check_multi_plugin_parity(repo) == []

    # Mutate codex-plugin mirror -> detected immediately; sync repairs cleanly
    mirror = repo / "codex-plugin" / "scripts" / "alpha.py"
    mirror.write_bytes(b"VAL = 999\r\n")
    drift = sync_plugin_scripts.check_multi_plugin_parity(repo)
    assert any("codex-plugin/scripts/alpha.py" in item for item in drift)

    changed = sync_plugin_scripts.sync_multi_plugin_scripts(repo)
    assert changed >= 1
    assert sync_plugin_scripts.check_multi_plugin_parity(repo) == []
    assert b"\r\n" not in mirror.read_bytes()


def test_build_agy_plugin_gates_cli_fixes_behind_legacy_upstream(tmp_path: Path) -> None:
    """cli_fixes_a/b stay skipped unless legacy_upstream=True is explicitly requested."""
    import build_agy_plugin

    stage = tmp_path / "stage"
    (stage / "scripts").mkdir(parents=True)
    with (
        mock.patch.object(build_agy_plugin.cli_fixes_a, "apply_all") as mock_a,
        mock.patch.object(build_agy_plugin.cli_fixes_b, "apply_all") as mock_b,
        mock.patch.object(build_agy_plugin.agy_manifests, "generate_plugin_json"),
        mock.patch.object(build_agy_plugin.agy_manifests, "generate_logo_svg"),
        mock.patch.object(build_agy_plugin.agy_manifests, "generate_hooks_json"),
        mock.patch.object(build_agy_plugin.agy_manifests, "generate_mcp_config"),
        mock.patch.object(build_agy_plugin.agy_manifests, "generate_two_tier_rules"),
        mock.patch.object(build_agy_plugin.skills_and_agents, "relock_token_budget"),
        mock.patch.object(build_agy_plugin.agy_launchers, "generate_launchers"),
    ):
        build_agy_plugin._apply_stage_transforms(tmp_path, stage)
        mock_a.assert_not_called()
        mock_b.assert_not_called()

        build_agy_plugin._apply_stage_transforms(tmp_path, stage, legacy_upstream=True)
        mock_a.assert_called_once()
        mock_b.assert_called_once()


def test_verify_bins_checks_all_five_bin_dirs_and_detects_skew(tmp_path: Path) -> None:
    """--verify-bins checks 4/4 binaries + SHA256SUMS across all 5 directories."""
    import build_agy_plugin
    import build_multi_host_plugins

    repo = _seed_fake_repo(tmp_path)
    bin_dirs = (
        repo / "bin",
        repo / "hooks" / "rust" / "tdq-dispatch" / "prebuilt",
        repo / "plugins" / "tdq-workflow-agy" / "bin",
        repo / "claude-plugin" / "bin",
        repo / "codex-plugin" / "bin",
    )
    magic_map = {
        "tdq-dispatch.exe": b"MZ\x90\x00test-win",
        "tdq-dispatch-linux-x86_64": b"\x7fELF\x02\x01\x01\x00test-lin",
        "tdq-dispatch-darwin-arm64": b"\xcf\xfa\xed\xfetest-arm64",
        "tdq-dispatch-darwin-x64": b"\xcf\xfa\xed\xfetest-x64",
    }
    for bdir in bin_dirs:
        bdir.mkdir(parents=True, exist_ok=True)
        for name, data in magic_map.items():
            fp = bdir / name
            fp.write_bytes(data)
            if os.name != "nt":
                fp.chmod(0o755)
        with mock.patch.object(build_agy_plugin, "_probe_host_binary_version", return_value=(True, "2.11.0")):
            build_agy_plugin.write_bin_metadata_files(bdir, "2.11.0")

    with mock.patch.object(build_agy_plugin, "_probe_host_binary_version", return_value=(True, "2.11.0")):
        assert build_multi_host_plugins.main(["--repo-root", str(repo), "--verify-bins"]) == 0
        # Tamper 1 binary in codex-plugin/bin -> must fail!
        (repo / "codex-plugin" / "bin" / "tdq-dispatch-linux-x86_64").write_bytes(b"\x7fELFtamper")
        assert build_multi_host_plugins.main(["--repo-root", str(repo), "--verify-bins"]) == 1


def test_kien_truc_k1_and_builder_hygiene_and_loc_limits() -> None:
    """docs/kien-truc.md documents K-1 SSOT; builder files satisfy <= 50 LOC and clean hygiene."""
    kien = (REPO_ROOT / "docs" / "kien-truc.md").read_text(encoding="utf-8")
    assert "claude-plugin/" in kien and "codex-plugin/" in kien
    assert "build_multi_host_plugins" in kien

    for mod_path in (
        TOOLS_DIR / "build_multi_host_plugins.py",
        TOOLS_DIR / "patches" / "multi_host_templates.py",
        SCRIPTS_DIR / "sync_plugin_scripts.py",
    ):
        text = mod_path.read_text(encoding="utf-8")
        assert "/Users/tdq" not in text
        assert "100.67." not in text and "100.70." not in text and "sk_9router" not in text
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                loc = (node.end_lineno or node.lineno) - node.lineno + 1
                assert loc <= 50, f"{mod_path.name}:{node.name} has {loc} LOC (> 50)"
