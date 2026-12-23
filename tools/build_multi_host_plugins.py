"""Single-source multi-host plugin builder (`plugins/tdq-workflow-agy`, `claude-plugin`, `codex-plugin`)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
TOOLS_DIR = Path(__file__).resolve().parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
for entry in (str(TOOLS_DIR), str(SCRIPTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import build_agy_plugin
import sync_plugin_scripts
from patches import multi_host_templates as tpl

VALID_TARGETS = ("agy", "claude", "codex")
PLUGIN_BIN_REL_DIRS = (
    "bin",
    "hooks/rust/tdq-dispatch/prebuilt",
    "plugins/tdq-workflow-agy/bin",
    "claude-plugin/bin",
    "codex-plugin/bin",
)
_TEXT_CHECK_EXTS = frozenset({".py", ".mjs", ".js", ".json", ".sh", ".ps1", ".md", ".toml"})


def _write_lf_if_changed(path: Path, data: bytes) -> bool:
    """Write normalized LF bytes only when file content differs."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file() and path.read_bytes() == data:
        return False
    tmp = path.with_name(f".{path.name}.tmp.{os.getpid()}")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return True


def _write_text_lf(path: Path, text: str) -> bool:
    """Encode UTF-8 LF text and write deterministically."""
    return _write_lf_if_changed(path, text.replace("\r\n", "\n").encode("utf-8"))


def _remove_stale_under(base_dir: Path, keep_rels: set[str]) -> None:
    """Remove files/dirs inside `base_dir` outside `keep_rels` (including `.pyc`)."""
    if not base_dir.is_dir():
        return
    for item in sorted(base_dir.rglob("*"), reverse=True):
        if item.is_file():
            rel = item.relative_to(base_dir).as_posix()
            if item.suffix == ".pyc" or "__pycache__" in item.parts or rel not in keep_rels:
                item.unlink()
        elif item.is_dir() and item != base_dir and not any(item.iterdir()):
            item.rmdir()


def load_plugin_version(repo_root: Path) -> str:
    """Resolve canonical plugin version from `tdq-config.json` or `manifest.json`."""
    for rel in ("tdq-config.json", "plugins/tdq-workflow-agy/manifest.json"):
        cfg = repo_root / rel
        if cfg.is_file():
            val = json.loads(cfg.read_text(encoding="utf-8")).get("version")
            if isinstance(val, str) and val.strip():
                return val.strip()
    return "2.11.0"


def _sync_one_skill_file(
    item: Path, src_skills: Path, dst_skills: Path, host: str
) -> str:
    """Sync one skill file with LF normalization and return its relative POSIX path."""
    rel = item.relative_to(src_skills)
    if item.name == "SKILL.md" and len(rel.parts) == 2:
        _write_text_lf(dst_skills / rel, tpl.adapt_skill_markdown(item.read_text(encoding="utf-8"), host))
    else:
        raw = item.read_bytes()
        if item.suffix.lower() in _TEXT_CHECK_EXTS:
            raw = raw.replace(b"\r\n", b"\n")
        _write_lf_if_changed(dst_skills / rel, raw)
    return rel.as_posix()


def _sync_skills_tree(repo_root: Path, plugin_dir: Path, host: str) -> list[str]:
    """Sync root `skills/` to `plugin_dir/skills/`, adapting SKILL.md cleanly per host."""
    src_skills = repo_root / "skills"
    dst_skills = plugin_dir / "skills"
    if not src_skills.is_dir():
        return []
    keep_rels: set[str] = set()
    skill_names: list[str] = []
    for sdir in sorted(p for p in src_skills.iterdir() if p.is_dir()):
        skill_names.append(sdir.name)
        for item in sorted(sdir.rglob("*")):
            if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc":
                keep_rels.add(_sync_one_skill_file(item, src_skills, dst_skills, host))
    _remove_stale_under(dst_skills, keep_rels)
    return skill_names


def _find_canonical_bin_source(repo_root: Path) -> Path | None:
    """Locate canonical directory holding all 4 compiled `tdq-dispatch` binaries."""
    required = [name for _, name in build_agy_plugin._BINARY_TARGETS]
    candidates = (
        repo_root / "bin",
        repo_root / "hooks" / "rust" / "tdq-dispatch" / "prebuilt",
        repo_root / "plugins" / "tdq-workflow-agy" / "bin",
    )
    for cand in candidates:
        if all((cand / name).is_file() for name in required):
            return cand
    return None


def _sync_bins_if_available(repo_root: Path, plugin_dir: Path) -> None:
    """Copy canonical 4/4 binaries + checksum metadata into `plugin_dir/bin/` when present."""
    src_bin = _find_canonical_bin_source(repo_root)
    if src_bin is None:
        return
    dst_bin = plugin_dir / "bin"
    dst_bin.mkdir(parents=True, exist_ok=True)
    if src_bin.resolve() == dst_bin.resolve():
        return
    keep_names = {name for _, name in build_agy_plugin._BINARY_TARGETS} | {"SHA256SUMS", "bin-versions.json"}
    for fname in sorted(keep_names):
        src_f = src_bin / fname
        if src_f.is_file():
            dst_f = dst_bin / fname
            _write_lf_if_changed(dst_f, src_f.read_bytes())
            if os.name != "nt" and fname not in {"SHA256SUMS", "bin-versions.json"}:
                dst_f.chmod(0o755)
    _remove_stale_under(dst_bin, keep_names)


def _sync_agy_agents(repo_root: Path, plugin_dir: Path) -> None:
    """Keep `plugins/tdq-workflow-agy/agents/` synced LF with root `agents/`."""
    src_agents = repo_root / "agents"
    dst_agents = plugin_dir / "agents"
    if not src_agents.is_dir():
        return
    keep_rels: set[str] = set()
    for item in sorted(src_agents.glob("*.md")):
        keep_rels.add(item.name)
        _write_text_lf(dst_agents / item.name, item.read_text(encoding="utf-8"))
    _remove_stale_under(dst_agents, keep_rels)


def _build_agy_target(repo_root: Path) -> dict[str, object]:
    """Sync allowlisted SSOT scripts, skills, agents, and bins for `plugins/tdq-workflow-agy/`."""
    plugin_dir = repo_root / "plugins" / "tdq-workflow-agy"
    allow_rels = sync_plugin_scripts._load_allowlisted_rels(repo_root)
    sync_plugin_scripts._sync_plugin_scripts(repo_root, "plugins/tdq-workflow-agy", allow_rels)
    skills = _sync_skills_tree(repo_root, plugin_dir, "agy")
    _sync_agy_agents(repo_root, plugin_dir)
    _sync_bins_if_available(repo_root, plugin_dir)
    return {"target": "agy", "skills": len(skills), "scripts": len(allow_rels)}


def _sync_claude_agents(repo_root: Path, plugin_dir: Path) -> list[str]:
    """Generate Claude Code `agents/*.md` frontmatters from root `agents/*.md`."""
    src_agents = repo_root / "agents"
    dst_agents = plugin_dir / "agents"
    names: list[str] = []
    if not src_agents.is_dir():
        return names
    for item in sorted(src_agents.glob("*.md")):
        names.append(item.name)
        rendered = tpl.render_claude_agent_markdown(item.read_text(encoding="utf-8"), item.name)
        _write_text_lf(dst_agents / item.name, rendered)
    _remove_stale_under(dst_agents, set(names))
    return names


def _sync_tdq_config(repo_root: Path, plugin_dir: Path) -> None:
    """Copy root `tdq-config.json` with LF line endings into `plugin_dir/tdq-config.json`."""
    src_cfg = repo_root / "tdq-config.json"
    if src_cfg.is_file():
        _write_text_lf(plugin_dir / "tdq-config.json", src_cfg.read_text(encoding="utf-8"))


def _remove_stale_claude_docs(plugin_dir: Path) -> None:
    """Remove plugin-root `CLAUDE.md` and `rules/AGENTS.md` rejected or unneeded by Claude strict validator."""
    for rel in ("CLAUDE.md", "rules/AGENTS.md"):
        stale = plugin_dir / rel
        if stale.is_file():
            stale.unlink()
    rules_dir = plugin_dir / "rules"
    if rules_dir.is_dir() and not any(rules_dir.iterdir()):
        rules_dir.rmdir()


def _build_claude_target(repo_root: Path, version: str) -> dict[str, object]:
    """Compile standalone `claude-plugin/` from single-source assets."""
    plugin_dir = repo_root / "claude-plugin"
    allow_rels = sync_plugin_scripts._load_allowlisted_rels(repo_root)
    sync_plugin_scripts._sync_plugin_scripts(repo_root, "claude-plugin", allow_rels)
    skills = _sync_skills_tree(repo_root, plugin_dir, "claude")
    agents = _sync_claude_agents(repo_root, plugin_dir)
    _write_text_lf(plugin_dir / ".claude-plugin" / "plugin.json", tpl.build_claude_plugin_json(version))
    _write_text_lf(plugin_dir / "hooks" / "hooks.json", tpl.build_claude_hooks_json())
    _write_text_lf(plugin_dir / ".mcp.json", tpl.build_claude_mcp_json())
    _sync_tdq_config(repo_root, plugin_dir)
    _remove_stale_claude_docs(plugin_dir)
    _write_text_lf(plugin_dir / "README.md", tpl.build_claude_readme(version, skills, agents))
    _sync_bins_if_available(repo_root, plugin_dir)
    return {"target": "claude", "skills": len(skills), "agents": len(agents), "scripts": len(allow_rels)}


def _sync_codex_agents(repo_root: Path, plugin_dir: Path) -> list[str]:
    """Generate Codex `codex-agents/*.toml` profiles from root `agents/*.md`."""
    src_agents = repo_root / "agents"
    dst_agents = plugin_dir / "codex-agents"
    names: list[str] = []
    if not src_agents.is_dir():
        return names
    for item in sorted(src_agents.glob("*.md")):
        out_name = item.stem + ".toml"
        names.append(out_name)
        rendered = tpl.render_codex_agent_toml(item.read_text(encoding="utf-8"), item.name)
        _write_text_lf(dst_agents / out_name, rendered)
    _remove_stale_under(dst_agents, set(names))
    return names


def _build_codex_target(repo_root: Path, version: str) -> dict[str, object]:
    """Compile standalone `codex-plugin/` and `.agents/plugins/marketplace.json`."""
    plugin_dir = repo_root / "codex-plugin"
    allow_rels = sync_plugin_scripts._load_allowlisted_rels(repo_root)
    sync_plugin_scripts._sync_plugin_scripts(repo_root, "codex-plugin", allow_rels)
    skills = _sync_skills_tree(repo_root, plugin_dir, "codex")
    agents = _sync_codex_agents(repo_root, plugin_dir)
    manifest_json = tpl.build_codex_plugin_json(version)
    _write_text_lf(plugin_dir / ".codex-plugin" / "plugin.json", manifest_json)
    _write_text_lf(plugin_dir / "plugin.json", manifest_json)
    _write_text_lf(plugin_dir / "hooks.json", tpl.build_codex_hooks_json())
    _write_text_lf(plugin_dir / ".mcp.json", tpl.build_codex_mcp_json())
    _sync_tdq_config(repo_root, plugin_dir)
    _write_text_lf(plugin_dir / "AGENTS.md", tpl.build_codex_agents_md(version))
    _write_text_lf(plugin_dir / "config.toml.template", tpl.build_codex_config_template())
    _write_text_lf(plugin_dir / "README.md", tpl.build_codex_readme(version, skills, agents))
    _write_text_lf(repo_root / ".agents" / "plugins" / "marketplace.json", tpl.build_codex_marketplace_json(version))
    _sync_bins_if_available(repo_root, plugin_dir)
    return {"target": "codex", "skills": len(skills), "agents": len(agents), "scripts": len(allow_rels)}


def _normalize_targets(targets: list[str] | None) -> list[str]:
    """Resolve requested target flags cleanly without duplicates."""
    raw = targets or ["all"]
    out: list[str] = []
    for item in raw:
        expanded = list(VALID_TARGETS) if item == "all" else [item]
        for t in expanded:
            if t not in VALID_TARGETS:
                raise ValueError(f"Unsupported plugin target: {t}")
            if t not in out:
                out.append(t)
    return out


def build_all(repo_root: Path = ROOT_DIR, targets: list[str] | None = None) -> dict[str, object]:
    """Build and sync selected targets (`agy`, `claude`, `codex`) idempotently with LF parity."""
    resolved = _normalize_targets(targets)
    version = load_plugin_version(repo_root)
    results: dict[str, object] = {}
    for target in resolved:
        if target == "agy":
            results["agy"] = _build_agy_target(repo_root)
        elif target == "claude":
            results["claude"] = _build_claude_target(repo_root, version)
        elif target == "codex":
            results["codex"] = _build_codex_target(repo_root, version)
    return {"ok": True, "version": version, "targets": results}


def _scan_text_hygiene(root: Path, errors: list[str]) -> None:
    """Reject CRLF line endings in text files and any `.pyc` bytecode under `root`."""
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix == ".pyc" or "__pycache__" in path.parts:
            errors.append(f"forbidden-pyc: {path}")
        elif path.suffix.lower() in _TEXT_CHECK_EXTS and b"\r\n" in path.read_bytes():
            errors.append(f"crlf-detected: {path}")


def check_all(repo_root: Path = ROOT_DIR, targets: list[str] | None = None) -> list[str]:
    """Verify LF parity across all built plugin trees, scripts, templates, and manifests."""
    errors = list(sync_plugin_scripts.check_multi_plugin_parity(repo_root))
    resolved = _normalize_targets(targets)
    target_dirs = {
        "agy": repo_root / "plugins" / "tdq-workflow-agy",
        "claude": repo_root / "claude-plugin",
        "codex": repo_root / "codex-plugin",
    }
    for t in resolved:
        if target_dirs[t].is_dir():
            _scan_text_hygiene(target_dirs[t], errors)
    return errors


def verify_all_bins(repo_root: Path = ROOT_DIR) -> dict[str, object]:
    """Strictly verify 4/4 binaries and SHA256SUMS across all 5 binary directories."""
    bin_dirs = [repo_root / rel for rel in PLUGIN_BIN_REL_DIRS]
    expected_version = build_agy_plugin._expected_plugin_version(repo_root, bin_dirs[0])
    meta_map = build_agy_plugin._load_bin_versions_map(*bin_dirs)
    if not meta_map:
        raise RuntimeError("Missing bin-versions.json metadata across the 5 bin directories")
    ref_hashes: dict[str, str] = {}
    for bdir in bin_dirs:
        build_agy_plugin._verify_bin_dir_strict(bdir, expected_version, meta_map, ref_hashes)
    return {"ok": True, "version": expected_version, "dirs_verified": len(bin_dirs), "targets": len(ref_hashes)}


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint supporting `--target`, `--check`, `--verify-bins`, and `--repo-root`."""
    ap = argparse.ArgumentParser(description="Build/sync Antigravity, Claude Code, and Codex plugins.")
    ap.add_argument("--repo-root", type=Path, default=ROOT_DIR)
    ap.add_argument("--target", action="append", choices=[*VALID_TARGETS, "all"])
    ap.add_argument("--check", action="store_true", help="Fail non-zero on drift, CRLF, or .pyc artifacts.")
    ap.add_argument("--verify-bins", action="store_true", help="Strictly verify 4/4 binaries across all 5 bin dirs.")
    args = ap.parse_args(argv)
    try:
        if args.verify_bins:
            print(json.dumps(verify_all_bins(args.repo_root), indent=2))
            return 0
        if args.check:
            errs = check_all(args.repo_root, args.target)
            for err in errs:
                print(err)
            return 1 if errs else 0
        print(json.dumps(build_all(args.repo_root, args.target), indent=2))
        return 0
    except (OSError, RuntimeError, ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
