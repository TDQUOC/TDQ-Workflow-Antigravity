"""Zero-drift parity, legacy cleanup, rule metadata, and zero-bytecode tests for plugin SSOT."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"


def _load_sync_module():
    """Load `scripts/sync_plugin_scripts.py` explicitly without polluting `sys.modules`."""
    spec = importlib.util.spec_from_file_location(
        "sync_plugin_scripts_under_test", ROOT / "scripts" / "sync_plugin_scripts.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_plugin_scripts_zero_drift() -> None:
    """Every file under `plugins/tdq-workflow-agy/scripts/` matches `scripts/` with LF normalization."""
    sync_mod = _load_sync_module()
    drift = sync_mod.check_parity()
    assert drift == [], f"Plugin/root script drift detected: {drift}"


def test_legacy_duplicate_trees_removed() -> None:
    """Legacy `hooks/scripts/` and `skills/tdq-conventions/` stay deleted after A3 cleanup."""
    assert not (ROOT / "hooks" / "scripts").exists()
    assert not (ROOT / "skills" / "tdq-conventions").exists()


def test_plugin_contains_zero_pyc_files() -> None:
    """Bundled plugin directory stays completely free of `.pyc` / `__pycache__` artifacts."""
    pyc_files = [p.relative_to(PLUGIN_ROOT).as_posix() for p in PLUGIN_ROOT.rglob("*.pyc")]
    assert pyc_files == [], f"Unexpected .pyc files in plugin: {pyc_files}"


def test_all_lang_rules_have_yaml_description() -> None:
    """All 7 `lang-*.md` rule files declare valid YAML frontmatter with a non-empty `description:`."""
    lang_files = sorted((PLUGIN_ROOT / "rules").glob("lang-*.md"))
    assert len(lang_files) == 7, f"Expected 7 lang-*.md files, found {[p.name for p in lang_files]}"
    for path in lang_files:
        text = path.read_text(encoding="utf-8")
        assert text.startswith("---\n"), f"{path.name} missing YAML frontmatter start"
        end_idx = text.find("\n---\n", 4)
        assert end_idx != -1, f"{path.name} missing YAML frontmatter end"
        frontmatter = text[4:end_idx]
        desc_lines = [ln for ln in frontmatter.splitlines() if ln.startswith("description:")]
        assert desc_lines, f"{path.name} missing description in frontmatter"
        assert desc_lines[0].split(":", 1)[1].strip(), f"{path.name} has empty description"


def test_check_parity_detects_single_line_drift_and_sync_repairs(tmp_path: Path) -> None:
    """Negative test: 1 differing line fails check_parity(); sync_all() restores LF parity."""
    sync_mod = _load_sync_module()
    src = tmp_path / "plugin_scripts"
    dst = tmp_path / "root_scripts"
    src.mkdir()
    dst.mkdir()

    (src / "sample.py").write_bytes(b"VALUE = 1\n")
    (dst / "sample.py").write_bytes(b"VALUE = 2\r\n")

    drift = sync_mod.check_parity(src, dst)
    assert drift == ["mismatch: sample.py"]

    changed = sync_mod.sync_all(src, dst)
    assert changed == 1
    assert sync_mod.check_parity(src, dst) == []
    assert b"\r\n" not in (dst / "sample.py").read_bytes()


def test_prebuilt_and_bin_targets_declared_for_all_four_platforms() -> None:
    """build_agy_plugin enforces 4/4 strict OS/arch targets with zero optional leftovers."""
    import sys

    tools_dir = str(ROOT / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    import build_agy_plugin

    target_names = {name for _, name in build_agy_plugin._BINARY_TARGETS}
    assert target_names == {
        "tdq-dispatch.exe",
        "tdq-dispatch-linux-x86_64",
        "tdq-dispatch-darwin-arm64",
        "tdq-dispatch-darwin-x64",
    }
    assert build_agy_plugin._OPTIONAL_BINARY_TARGETS == ()
    assert set(build_agy_plugin._TARGET_TRIPLE_MAP.keys()) == target_names
