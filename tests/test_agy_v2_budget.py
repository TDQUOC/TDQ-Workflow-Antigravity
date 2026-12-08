"""Budget and structural contract tests for TDQ AGY-Native v2.0.0 content layer."""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "tdq-workflow-agy"
FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", re.DOTALL)


def _extract_frontmatter_field(path: Path, field: str) -> str:
    """Return single-line YAML frontmatter value for `field`."""
    match = FRONTMATTER_RE.match(path.read_text(encoding="utf-8"))
    assert match, f"Missing YAML frontmatter in {path}"
    for line in match.group(1).splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip()
    return ""


def _count_hook_entries(hooks_data: dict) -> tuple[int, set[str], list[str]]:
    """Return (total_entries, event_names, command_strings) from hooks.json."""
    total = 0
    events: set[str] = set()
    commands: list[str] = []
    for group in hooks_data.values():
        if not isinstance(group, dict):
            continue
        for key, items in group.items():
            if key == "enabled" or not isinstance(items, list):
                continue
            events.add(key)
            for entry in items:
                if isinstance(entry, dict) and "hooks" in entry:
                    for sub in entry["hooks"]:
                        total += 1
                        commands.append(str(sub.get("command", "")))
                elif isinstance(entry, dict):
                    total += 1
                    commands.append(str(entry.get("command", "")))
    return total, events, commands


def test_always_on_prompt_budget_under_5000_bytes() -> None:
    """AGENTS.md + 5 skill descriptions + 4 agent summaries MUST stay <= 5,000 B."""
    agents_md = PLUGIN / "rules" / "AGENTS.md"
    assert agents_md.is_file()
    agents_bytes = len(agents_md.read_bytes())
    assert agents_bytes <= 2500, f"AGENTS.md too large: {agents_bytes} B"

    skill_dirs = sorted(p for p in (PLUGIN / "skills").iterdir() if p.is_dir())
    skill_desc_bytes = sum(
        len(_extract_frontmatter_field(d / "SKILL.md", "description").encode("utf-8"))
        for d in skill_dirs
    )
    agent_files = sorted((PLUGIN / "agents").glob("*.md"))
    agent_desc_bytes = sum(
        len(_extract_frontmatter_field(f, "description").encode("utf-8"))
        for f in agent_files
    )
    total_bytes = agents_bytes + skill_desc_bytes + agent_desc_bytes
    assert total_bytes <= 5000, (
        f"Always-on budget exceeded: {total_bytes} B "
        f"(AGENTS={agents_bytes}, skills={skill_desc_bytes}, agents={agent_desc_bytes})"
    )


def test_agents_md_contains_soul_fast_path_thresholds_and_examples() -> None:
    """AGENTS.md must keep canonical Soul, numeric Fast Path limits, and RIGHT/WRONG."""
    text = (PLUGIN / "rules" / "AGENTS.md").read_text(encoding="utf-8")
    assert "chất lượng > runtime > context cost" in text
    assert "<= 2" in text and "<= 30" in text
    assert "RIGHT" in text and "WRONG" in text
    assert (PLUGIN / "rules" / "domain-deep-workflow.md").is_file()


def test_hooks_json_is_o1_five_entries_three_events_direct_rust() -> None:
    """hooks.json must have <= 5 entries, 3 events only, and zero Node wrapper."""
    hooks = json.loads((PLUGIN / "hooks.json").read_text(encoding="utf-8"))
    total, events, commands = _count_hook_entries(hooks)
    assert total <= 5, f"Expected <= 5 hook entries, got {total}"
    assert events == {"SessionStart", "PreToolUse", "Stop"}, f"Unexpected events: {events}"
    for forbidden in ("PostToolUse", "PreInvocation", "PostInvocation"):
        assert forbidden not in events
    for cmd in commands:
        assert "tdq_hook_launcher.mjs" not in cmd
        assert "tdq-dispatch" in cmd


def test_five_progressive_skills_and_four_clean_agents_with_readonly_reviewer() -> None:
    """Plugin ships exactly 5 progressive skills and 4 agents; tdq-reviewer is read-only."""
    expected_skills = ["tdq-deep", "tdq-plan", "tdq-qc-report", "tdq-setup", "tdq-spec"]
    actual_skills = sorted(p.name for p in (PLUGIN / "skills").iterdir() if p.is_dir())
    assert actual_skills == expected_skills
    assert (PLUGIN / "skills" / "tdq-deep" / "references" / "soul.md").is_file()

    expected_agents = [
        "tdq-explorer.md",
        "tdq-implementer.md",
        "tdq-qc-tester.md",
        "tdq-reviewer.md",
    ]
    actual_agents = sorted(p.name for p in (PLUGIN / "agents").glob("*.md"))
    assert actual_agents == expected_agents

    reviewer_tools = _extract_frontmatter_field(PLUGIN / "agents" / "tdq-reviewer.md", "tools")
    for banned in ("edit_file", "write_file", "run_command"):
        assert banned not in reviewer_tools, f"tdq-reviewer.md must not declare {banned}"
    assert "read_file" in reviewer_tools
    assert "## Quyền lệnh bảo vệ" in (PLUGIN / "skills" / "tdq-plan" / "references" / "plan-template.md").read_text(encoding="utf-8")  # i18n-allow
    assert "--exclude-op" in (PLUGIN / "skills" / "tdq-plan" / "SKILL.md").read_text(encoding="utf-8")


def test_manifests_version_2_0_0_and_mcp_policy_guidance() -> None:
    """plugin.json, tdq-config.json, and gate_guidance.json reflect AGY-Native v2.4.2."""
    plugin_meta = json.loads((PLUGIN / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_meta["version"] == "2.4.2"

    for cfg_path in (ROOT / "tdq-config.json", PLUGIN / "tdq-config.json"):
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        assert cfg.get("version") == "2.4.2"
        assert cfg["p0"]["enforcement_profile"] == "guided"
        assert "paperclip_bridge" not in cfg

    guidance = json.loads((ROOT / "tools" / "patches" / "gate_guidance.json").read_text(encoding="utf-8"))
    assert "MCP-POLICY" in guidance["guidance_codes"]
    assert "MCP-POLICY" in guidance["all_agy_codes"]
