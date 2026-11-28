"""V1 & V2 Verification: Antigravity strict validator, staged installer, AST, and doc linters."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

WORKSPACE = Path(__file__).resolve().parent.parent
PLUGIN_DIR = WORKSPACE / "plugins" / "tdq-workflow-agy"
TOOLS_DIR = WORKSPACE / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import build_agy_plugin  # noqa: E402
from patches import common_utils  # noqa: E402

pytestmark = pytest.mark.smoke


def _run(cmd, cwd=WORKSPACE):
    kw = {"cwd": str(cwd), "capture_output": True, "text": True, "encoding": "utf-8", "timeout": 60}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(cmd, **kw)


def test_v1_agy_plugin_validate_strict_json():
    res = _run(["agy.EXE", "plugin", "validate", str(PLUGIN_DIR), "--strict", "--json"])
    assert res.returncode == 0, f"agy validate failed: {res.stdout}\n{res.stderr}"
    data = json.loads(res.stdout)
    assert data["name"] == "tdq-workflow-agy"
    assert data["findings"] == []
    assert data["components"] == {
        "agents": 8,
        "hooks": 6,
        "mcpServers": 3,
        "rules": 10,
        "sidecars": 0,
        "skills": 12,
    }


def test_v1_hooks_json_windows_cmd_c_no_quotes_and_protojson():
    import os
    import subprocess

    hooks_data = json.loads((PLUGIN_DIR / "hooks.json").read_text(encoding="utf-8"))
    commands = []

    def _walk(node):
        if isinstance(node, dict):
            if "command" in node:
                commands.append(node["command"])
            for v in node.values():
                _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(hooks_data)
    assert commands, "hooks.json must contain hook commands"
    valid_prefixes = (
        "node scripts/tdq_hook_launcher.mjs --event ",
        "bin\\tdq-dispatch.exe --event ",
        "./bin/tdq-dispatch --event ",
        "python -X utf8 hooks/scripts/dispatch.py --event ",
    )
    for cmd in commands:
        assert '"' not in cmd, f"Windows cmd /c escapes double quotes in command: {cmd!r}"
        assert cmd.startswith("node scripts/tdq_hook_launcher.mjs --event "), (
            f"Compiled plugin hooks.json must use multi-OS launcher, got: {cmd!r}"
        )
        assert any(cmd.startswith(prefix) for prefix in valid_prefixes), (
            f"Unexpected hook command: {cmd!r}"
        )

    mcp_raw = (PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8")
    for leaked in ("Users\\admin", "Users/admin", "npx.cmd"):
        assert leaked not in mcp_raw, f"Portable mcp_config.json leaked {leaked!r}"
    assert "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs" in mcp_raw
    assert "${PLUGIN_DATA}/chrome-devtools-profile" in mcp_raw

    post_entries = hooks_data["tdq-post-tool-observe"]["PostToolUse"]
    assert len(post_entries) == 1
    for removed in ("run_command", "read_file", "view_file"):
        assert removed not in post_entries[0]["matcher"]

    scripts_dir = PLUGIN_DIR / "hooks" / "scripts"
    assert (scripts_dir / "dispatch.py").is_file()
    assert (scripts_dir / "gate_guidance.py").is_file()
    assert not (scripts_dir / "stop_batch_checker.py").exists()
    assert not (scripts_dir / "doc_file_gate.py").exists()
    assert not (scripts_dir / "strategic_compact_gate.py").exists()

    if os.name == "nt":
        for cmd in dict.fromkeys(commands):
            res = subprocess.run(
                ["cmd", "/c", cmd],
                cwd=str(PLUGIN_DIR),
                input="{}",
                text=True,
                capture_output=True,
                encoding="utf-8",
                check=False,
            )
            assert res.returncode == 0, f"cmd /c {cmd!r} failed: {res.stderr}\n{res.stdout}"
            parsed = json.loads(res.stdout.strip())
            assert isinstance(parsed, dict)


def test_v1_install_dry_run_and_staged_validate(tmp_path):
    installer = WORKSPACE / "tools" / "install_agy_plugin.py"
    dry = _run([sys.executable, str(installer), "--dry-run", "--target", str(tmp_path / "tdq-workflow-agy")])
    assert dry.returncode == 0
    assert json.loads(dry.stdout)["dry_run"] is True

    staged = tmp_path / "tdq-workflow-agy"
    inst = _run([sys.executable, str(installer), "--target", str(staged), "--sync-local-mcp"])
    assert inst.returncode == 0
    val = _run(["agy.EXE", "plugin", "validate", str(staged), "--strict", "--json"])
    assert val.returncode == 0, val.stdout
    assert json.loads(val.stdout)["findings"] == []

    # Repo portable mcp_config must stay untouched by --sync-local-mcp
    assert "${PLUGIN_ROOT}/scripts/tdq_mcp_launcher.mjs" in (PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8")

    # Test offline fallback when BOTH OS binary and node are unavailable
    import install_agy_plugin
    from unittest import mock

    no_rt = tmp_path / "no-rt"
    (no_rt / "scripts").mkdir(parents=True)
    (no_rt / "hooks.json").write_text((PLUGIN_DIR / "hooks.json").read_text(encoding="utf-8"), encoding="utf-8")
    with mock.patch.object(install_agy_plugin.shutil, "which", return_value=None):
        st = install_agy_plugin._ensure_binary_executable_and_hooks(no_rt)
    assert st["engine"] == "python_fallback"
    assert "hooks/scripts/dispatch.py --event" in (no_rt / "hooks.json").read_text(encoding="utf-8")

    stale_marker = staged / "stale_obsolete.txt"
    stale_marker.write_text("stale", encoding="utf-8")
    reinst = _run([sys.executable, str(installer), "--target", str(staged)], cwd=staged)
    assert reinst.returncode == 0, f"in-place reinstall failed under locked dir: {reinst.stderr}"
    assert not stale_marker.exists()


def test_v2_python_ast_and_md_budgets_and_no_traps():
    py_count, ast_errs = common_utils.verify_all_py_ast(PLUGIN_DIR)
    assert py_count >= 80
    assert ast_errs == []

    md_count, md_violations = common_utils.check_md_byte_budgets(PLUGIN_DIR)
    assert md_count == 22
    assert md_violations == []

    pjson = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    assert "userConfig" not in pjson
    mcp = json.loads((PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8"))
    assert "variables" not in mcp
    assert set(mcp["mcpServers"].keys()) == {"lsp", "chrome-devtools", "tavily-primary"}

    tb = _run([sys.executable, "-X", "utf8", "scripts/token_budget.py", "--kiem"], cwd=PLUGIN_DIR)
    assert tb.returncode == 0, tb.stdout + tb.stderr

    for folder in ("skills", "rules", "agents"):
        dl = _run([sys.executable, "-X", "utf8", "scripts/doc_lint.py", folder], cwd=PLUGIN_DIR)
        assert dl.returncode == 0, f"doc_lint failed on {folder}: {dl.stdout}\n{dl.stderr}"


def test_v2_multiplatform_binary_magic_bytes():
    """Verify the 3 packaged Rust binaries carry distinct native PE, ELF, and Mach-O headers."""
    bin_dir = PLUGIN_DIR / "bin"
    win_bin = bin_dir / "tdq-dispatch.exe"
    linux_bin = bin_dir / "tdq-dispatch-linux-x86_64"
    darwin_bin = bin_dir / "tdq-dispatch-darwin-arm64"

    for path in (win_bin, linux_bin, darwin_bin):
        assert path.is_file(), f"Missing packaged binary: {path}"

    win_hdr = win_bin.read_bytes()[:4]
    linux_hdr = linux_bin.read_bytes()[:4]
    darwin_hdr = darwin_bin.read_bytes()[:4]

    assert win_hdr.startswith(b"MZ"), f"Unexpected Windows header: {win_hdr!r}"
    assert linux_hdr.startswith(b"\x7fELF"), f"Unexpected Linux header: {linux_hdr!r}"
    assert darwin_hdr in (
        b"\xcf\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xca\xfe\xba\xbe",
    ), f"Unexpected macOS Mach-O header: {darwin_hdr!r}"

    distinct_sizes = {win_bin.stat().st_size, linux_bin.stat().st_size, darwin_bin.stat().st_size}
    assert len(distinct_sizes) == 3, f"Expected 3 distinct binary sizes, got {distinct_sizes}"
    assert min(distinct_sizes) > 0

    assert build_agy_plugin.verify_binary_magic(win_bin, "windows")
    assert build_agy_plugin.verify_binary_magic(linux_bin, "linux")
    assert build_agy_plugin.verify_binary_magic(darwin_bin, "darwin")
    assert not build_agy_plugin.verify_binary_magic(win_bin, "linux")
    assert not build_agy_plugin.verify_binary_magic(win_bin, "darwin")


def test_v2_build_verify_binary_magic_and_stage_guard(tmp_path: Path):
    """Verify verify_binary_magic and _stage_rust_binaries reject cross-OS PE overrides."""
    pe_fake = tmp_path / "fake.exe"
    elf_fake = tmp_path / "fake-linux"
    macho_fake = tmp_path / "fake-darwin"
    pe_fake.write_bytes(b"MZ\x90\x00dummy")
    elf_fake.write_bytes(b"\x7fELF\x02\x01dummy")
    macho_fake.write_bytes(b"\xcf\xfa\xed\xfedummy")

    assert build_agy_plugin.verify_binary_magic(pe_fake, "windows")
    assert not build_agy_plugin.verify_binary_magic(pe_fake, "linux")
    assert not build_agy_plugin.verify_binary_magic(pe_fake, "darwin")
    assert build_agy_plugin.verify_binary_magic(elf_fake, "linux")
    assert not build_agy_plugin.verify_binary_magic(elf_fake, "windows")
    assert build_agy_plugin.verify_binary_magic(macho_fake, "darwin")
    assert not build_agy_plugin.verify_binary_magic(tmp_path / "missing", "linux")
    assert not build_agy_plugin.verify_binary_magic(pe_fake, "unknown-os")

    upstream = tmp_path / "upstream"
    prebuilt = upstream / "hooks" / "rust" / "tdq-dispatch" / "prebuilt"
    prebuilt.mkdir(parents=True)
    existing_bin = tmp_path / "existing_bin"
    existing_bin.mkdir(parents=True)
    stage_bin = tmp_path / "stage_bin"

    win_bytes = b"MZ\x90\x00pe"
    linux_bytes = b"\x7fELF\x02\x01elf"
    darwin_arm_bytes = b"\xcf\xfa\xed\xfemacho-arm64"
    darwin_x64_bytes = b"\xcf\xfa\xed\xfemacho-x64"

    (prebuilt / "tdq-dispatch.exe").write_bytes(win_bytes)
    (existing_bin / "tdq-dispatch-linux-x86_64").write_bytes(b"MZ\x90\x00wrong-pe")
    (existing_bin / "tdq-dispatch-darwin-arm64").write_bytes(darwin_arm_bytes)
    (existing_bin / "tdq-dispatch-darwin-x64").write_bytes(darwin_x64_bytes)

    ver = build_agy_plugin.agy_manifests.PLUGIN_VERSION
    bin_versions = {
        "tdq-dispatch.exe": {
            "version": ver,
            "sha256": hashlib.sha256(win_bytes).hexdigest(),
        },
        "tdq-dispatch-linux-x86_64": {
            "version": ver,
            "sha256": hashlib.sha256(linux_bytes).hexdigest(),
        },
        "tdq-dispatch-darwin-arm64": {
            "version": ver,
            "sha256": hashlib.sha256(darwin_arm_bytes).hexdigest(),
        },
        "tdq-dispatch-darwin-x64": {
            "version": ver,
            "sha256": hashlib.sha256(darwin_x64_bytes).hexdigest(),
        },
    }
    (existing_bin / "bin-versions.json").write_text(json.dumps(bin_versions), encoding="utf-8")
    (prebuilt / "bin-versions.json").write_text(json.dumps(bin_versions), encoding="utf-8")

    ok_probe = subprocess.CompletedProcess(["probe", "--version"], 0, f"tdq-dispatch {ver} (dev)\n", "")
    with mock.patch.object(build_agy_plugin.subprocess, "run", return_value=ok_probe):
        # Cross-OS PE masquerading as Linux ELF must raise RuntimeError
        with pytest.raises(RuntimeError, match="tdq-dispatch-linux-x86_64"):
            build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)

        # Cross-OS PE masquerading as macOS Mach-O must also raise RuntimeError
        (existing_bin / "tdq-dispatch-linux-x86_64").write_bytes(linux_bytes)
        (existing_bin / "tdq-dispatch-darwin-arm64").write_bytes(b"MZ\x90\x00wrong-pe")
        with pytest.raises(RuntimeError, match="tdq-dispatch-darwin-arm64"):
            build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)

        # Valid native headers across all 4 targets succeed in strict mode
        (existing_bin / "tdq-dispatch-darwin-arm64").write_bytes(darwin_arm_bytes)
        staged = build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)

    expected_targets = {bin_name: target_os for target_os, bin_name in build_agy_plugin._BINARY_TARGETS}
    assert set(staged.keys()) == set(expected_targets.keys())
    for bin_name, path in staged.items():
        assert build_agy_plugin.verify_binary_magic(path, expected_targets[bin_name])


def _write_fake_upstream(tmp_path: Path, version: str | None = None) -> tuple[Path, Path]:
    """Create a minimal upstream tree with tdq_rust_cli.py and tdq_claude_hook_launcher.mjs."""
    version = version or build_agy_plugin.agy_manifests.PLUGIN_VERSION
    upstream = tmp_path / "upstream"
    for rel in ("scripts", "hooks/scripts", "skills/tdq-intake", "agents", "hooks/rust/tdq-dispatch/prebuilt"):
        (upstream / rel).mkdir(parents=True, exist_ok=True)
    (upstream / "scripts" / "tdq_rust_cli.py").write_text(
        (WORKSPACE / "scripts" / "tdq_rust_cli.py").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (upstream / "scripts" / "tdq_claude_hook_launcher.mjs").write_text(
        (WORKSPACE / "scripts" / "tdq_claude_hook_launcher.mjs").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (upstream / "skills" / "tdq-intake" / "SKILL.md").write_text(
        "---\nname: tdq-intake\ndescription: Intake gate\n---\n\n# tdq-intake\n",
        encoding="utf-8",
    )
    (upstream / "agents" / "tdq-explorer.md").write_text(
        "---\nname: tdq-explorer\ndescription: Explorer\n---\n\n# Explorer\n",
        encoding="utf-8",
    )
    (upstream / ".claude-plugin").mkdir(parents=True, exist_ok=True)
    (upstream / ".claude-plugin" / "plugin.json").write_text(
        json.dumps({"name": "tdq-workflow", "version": version}),
        encoding="utf-8",
    )
    return upstream, upstream / "hooks" / "rust" / "tdq-dispatch" / "prebuilt"


def test_v2_verify_binary_version_host_and_cross_os(tmp_path: Path):
    """Verify host binary checks `--version` and cross-OS binary checks bin-versions.json."""
    host_bin_name = {
        "windows": "tdq-dispatch.exe",
        "linux": "tdq-dispatch-linux-x86_64",
        "darwin": "tdq-dispatch-darwin-arm64",
    }.get(build_agy_plugin._current_host_os(), "tdq-dispatch")
    cross_bin_name = (
        "tdq-dispatch-linux-x86_64"
        if build_agy_plugin._current_host_os() != "linux"
        else "tdq-dispatch.exe"
    )
    host_bin = tmp_path / host_bin_name
    cross_bin = tmp_path / cross_bin_name
    host_bin.write_bytes(b"MZ\x90\x00host")
    cross_bytes = b"\x7fELF\x02\x01cross"
    cross_bin.write_bytes(cross_bytes)

    with mock.patch.object(
        build_agy_plugin.subprocess,
        "run",
        return_value=subprocess.CompletedProcess([str(host_bin), "--version"], 0, "tdq-dispatch 0.108.0 (abc)\n", ""),
    ):
        assert build_agy_plugin.verify_binary_version(host_bin, "0.108.0")
        assert not build_agy_plugin.verify_binary_version(host_bin, "0.109.0")

    with mock.patch.object(
        build_agy_plugin.subprocess,
        "run",
        return_value=subprocess.CompletedProcess([str(host_bin), "--version"], 0, '{"injectSteps": []}\n', ""),
    ):
        assert not build_agy_plugin.verify_binary_version(host_bin, "0.108.0")

    with mock.patch.object(
        build_agy_plugin.subprocess,
        "run",
        return_value=subprocess.CompletedProcess([str(host_bin), "--version"], 1, "", "err"),
    ):
        assert not build_agy_plugin.verify_binary_version(host_bin, "0.108.0")

    cross_sha = hashlib.sha256(cross_bytes).hexdigest()
    good_map = {cross_bin_name: {"version": "0.108.0", "sha256": cross_sha}}
    assert build_agy_plugin.verify_binary_version(cross_bin, "0.108.0", good_map)
    assert not build_agy_plugin.verify_binary_version(cross_bin, "0.109.0", good_map)
    assert not build_agy_plugin.verify_binary_version(
        cross_bin, "0.108.0", {cross_bin_name: {"version": "0.108.0", "sha256": "0" * 64}}
    )
    assert not build_agy_plugin.verify_binary_version(cross_bin, "0.108.0", None)


def test_v2_strict_stage_fails_on_missing_darwin_x64_or_version_skew(tmp_path: Path):
    """Strict mode must fail closed on missing darwin-x64, missing metadata, or host skew."""
    assert ("darwin", "tdq-dispatch-darwin-x64") in build_agy_plugin._BINARY_TARGETS

    upstream, prebuilt = _write_fake_upstream(tmp_path)
    existing_bin = tmp_path / "existing_bin"
    existing_bin.mkdir()
    stage_bin = tmp_path / "stage_bin"

    win_bytes = b"MZ\x90\x00pe"
    linux_bytes = b"\x7fELF\x02\x01elf"
    darwin_arm_bytes = b"\xcf\xfa\xed\xfemacho-arm64"
    darwin_x64_bytes = b"\xcf\xfa\xed\xfemacho-x64"

    (prebuilt / "tdq-dispatch.exe").write_bytes(win_bytes)
    (prebuilt / "tdq-dispatch-linux-x86_64").write_bytes(linux_bytes)
    (prebuilt / "tdq-dispatch-darwin-arm64").write_bytes(darwin_arm_bytes)

    ver = build_agy_plugin.agy_manifests.PLUGIN_VERSION
    ok_probe = subprocess.CompletedProcess(["probe", "--version"], 0, f"tdq-dispatch {ver} (dev)\n", "")
    with mock.patch.object(build_agy_plugin.subprocess, "run", return_value=ok_probe):
        # Missing darwin-x64 fails closed
        with pytest.raises(RuntimeError, match="tdq-dispatch-darwin-x64"):
            build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)

        # Adding darwin-x64 without bin-versions.json fails closed for cross-OS metadata
        (prebuilt / "tdq-dispatch-darwin-x64").write_bytes(darwin_x64_bytes)
        with pytest.raises(RuntimeError, match="bin-versions|version"):
            build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)

    # With complete metadata, host binary skew still fails closed
    (prebuilt / "bin-versions.json").write_text(
        json.dumps({
            "tdq-dispatch.exe": {"version": ver, "sha256": hashlib.sha256(win_bytes).hexdigest()},
            "tdq-dispatch-linux-x86_64": {"version": ver, "sha256": hashlib.sha256(linux_bytes).hexdigest()},
            "tdq-dispatch-darwin-arm64": {"version": ver, "sha256": hashlib.sha256(darwin_arm_bytes).hexdigest()},
            "tdq-dispatch-darwin-x64": {"version": ver, "sha256": hashlib.sha256(darwin_x64_bytes).hexdigest()},
        }),
        encoding="utf-8",
    )
    skew_probe = subprocess.CompletedProcess(["probe", "--version"], 0, "tdq-dispatch 0.107.0 (old)\n", "")
    with mock.patch.object(build_agy_plugin.subprocess, "run", return_value=skew_probe), \
            pytest.raises(RuntimeError, match="version"):
        build_agy_plugin._stage_rust_binaries(upstream, stage_bin, existing_bin)


def test_v2_allow_host_only_skew_warns_and_copies_rust_launchers(tmp_path: Path, capsys):
    """--allow-host-only-skew warns on missing cross-OS bins while strictly checking host binary."""
    upstream, prebuilt = _write_fake_upstream(tmp_path)
    host_bin_name = {
        "windows": "tdq-dispatch.exe",
        "linux": "tdq-dispatch-linux-x86_64",
        "darwin": "tdq-dispatch-darwin-arm64",
    }.get(build_agy_plugin._current_host_os(), "tdq-dispatch")
    magic = {
        "windows": b"MZ\x90\x00host",
        "linux": b"\x7fELF\x02\x01host",
        "darwin": b"\xcf\xfa\xed\xfehost",
    }[build_agy_plugin._current_host_os()]
    (prebuilt / host_bin_name).write_bytes(magic)
    output_dir = tmp_path / "out_plugin"

    orig_run = subprocess.run
    ver = build_agy_plugin.agy_manifests.PLUGIN_VERSION
    ok_probe = subprocess.CompletedProcess(["probe", "--version"], 0, f"tdq-dispatch {ver} (dev)\n", "")

    def _mock_probe(cmd, *args, **kwargs):
        if isinstance(cmd, (list, tuple)) and len(cmd) >= 2 and cmd[-1] == "--version":
            return ok_probe
        return orig_run(cmd, *args, **kwargs)

    with mock.patch.dict(os.environ, {"TDQ_LOG": "1"}), \
            mock.patch.object(build_agy_plugin, "_copy_upstream_assets", wraps=build_agy_plugin._copy_upstream_assets), \
            mock.patch.object(build_agy_plugin.agy_manifests, "generate_two_tier_rules"), \
            mock.patch.object(build_agy_plugin.skills_and_agents, "transform_skills"), \
            mock.patch.object(build_agy_plugin.skills_and_agents, "transform_agents"), \
            mock.patch.object(build_agy_plugin.skills_and_agents, "relock_token_budget"), \
            mock.patch.object(build_agy_plugin.agy_hooks, "apply_all"), \
            mock.patch.object(build_agy_plugin.agy_dispatch, "apply_dispatch"), \
            mock.patch.object(build_agy_plugin.cli_fixes_a, "apply_all"), \
            mock.patch.object(build_agy_plugin.cli_fixes_b, "apply_all"), \
            mock.patch.object(build_agy_plugin.subprocess, "run", side_effect=_mock_probe):
        rc = build_agy_plugin.main([
            "--upstream", str(upstream),
            "--output", str(output_dir),
            "--allow-host-only-skew",
        ])
        captured = capsys.readouterr()
    assert rc == 0
    assert "warning" in captured.err.lower()
    assert (output_dir / "scripts" / "tdq_rust_cli.py").is_file()
    assert (output_dir / "scripts" / "tdq_claude_hook_launcher.mjs").is_file()
    assert (output_dir / "bin" / host_bin_name).is_file()

    # Host binary skew must STILL fail closed even with --allow-host-only-skew
    skew_probe = subprocess.CompletedProcess(["probe", "--version"], 0, "tdq-dispatch 0.107.0 (old)\n", "")
    with mock.patch.object(build_agy_plugin.subprocess, "run", return_value=skew_probe):
        rc_fail = build_agy_plugin.main([
            "--upstream", str(upstream),
            "--output", str(output_dir),
            "--allow-host-only-skew",
        ])
    assert rc_fail != 0


def test_v2_plain_language_presentation_synced_in_plugin():
    """Verify compiled AGY plugin carries plain-language presentation updates."""
    agents_md = (PLUGIN_DIR / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    assert "Default plain-language narrative across `spec`, `plan`, and `report`" in agents_md

    block_md = (
        PLUGIN_DIR / "skills" / "tdq-conventions" / "references" / "user-facing-block.md"
    ).read_text(encoding="utf-8")
    assert "## Plain-Language Narrative Rule" in block_md

    report_md = (
        PLUGIN_DIR / "skills" / "tdq-build" / "references" / "report-template.md"
    ).read_text(encoding="utf-8")
    assert "Tóm tắt dễ hiểu:" in report_md
    assert "compress each item into ONE line" not in report_md

    spec_md = (
        PLUGIN_DIR / "skills" / "tdq-spec" / "references" / "spec-template.md"
    ).read_text(encoding="utf-8")
    assert "Tóm tắt dễ hiểu:" in spec_md


def test_v2_version_synced_with_claude_plugin():
    """Verify compiled AGY plugin version matches .claude-plugin/plugin.json."""
    claude_ver = json.loads(
        (WORKSPACE / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )["version"]
    pjson = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    mjson = json.loads((PLUGIN_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert pjson["version"] == claude_ver
    assert mjson["version"] == claude_ver
    assert (PLUGIN_DIR / "README.md").read_text(encoding="utf-8").startswith(
        f"# TDQ Workflow (`tdq-workflow-agy`) — Google Antigravity Native Plugin (`v{claude_ver}`)"
    )


def test_post_tool_ask_matchers(tmp_path):
    """Verify PostToolUse matchers accept AskUserQuestion (Claude) and ask_question|ask_user_question (AGY)."""
    import re

    claude_hooks = json.loads((WORKSPACE / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    claude_post_matcher = claude_hooks["hooks"]["PostToolUse"][0]["matcher"]
    rx_claude = re.compile(f"^(?:{claude_post_matcher})$")
    claude_ok = bool(rx_claude.match("AskUserQuestion"))

    build_agy_plugin.agy_manifests.generate_hooks_json(tmp_path)
    agy_hooks = json.loads((tmp_path / "hooks.json").read_text(encoding="utf-8"))
    agy_post_matcher = agy_hooks["tdq-post-tool-observe"]["PostToolUse"][0]["matcher"]
    rx_agy = re.compile(f"^(?:{agy_post_matcher})$")
    agy_ok = bool(rx_agy.match("ask_question") and rx_agy.match("ask_user_question"))
    decoy_ok = bool(rx_claude.match("ask_other") or rx_agy.match("ask_other"))

    assert claude_ok is True and agy_ok is True and decoy_ok is False

