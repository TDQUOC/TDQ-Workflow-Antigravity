"""TDD contracts for Layer-1 voice rule (`domain-chat-voice.md`) and rule byte budgets."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins" / "tdq-workflow-agy"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.patches import agy_manifests  # noqa: E402

AGENTS_LOCKED = (
    "chất lượng > runtime > context cost",  # i18n-allow: canonical Soul line
    "<= 2",
    "<= 30",
    "RIGHT",
    "WRONG",
    "Markdown",
    "BLUF",
    "expand",
    "Exclusions & Escape",
    "Ambiguity/user choices",
    "ask_question",
    "plain chat",
    "E2E 1-turn",
    "pause --loai",
    "Research anytime",
)

DEEP_RULE_LOCKED = (
    "Strict Explicit-Only Swarm",
    "`swarm.ask_on_open = false`",
    "/swarm",
    "plain chat",
    "tdq-deep/references/swarm-orchestration.md",
    "presentation-standards.md",
)

VOICE_RULE_EXPECTED = (
    "trigger: model_decision",
    "5s",
    "3s",
    "[TDQ:*]",
    "B3 Mirror",
    "Bucket",
    "Chrome",
    "Git",
    "Rust",
    "Python",
    "Hook",
    "mock keychain",
    "Tailscale",
    "MCP",
    "skills/tdq-qc-report/references/voice-and-examples-vi.md",
)


def _extract_frontmatter_description(path: Path) -> str:
    """Extract the YAML frontmatter `description` value from a Markdown file."""
    text = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---", text, flags=re.DOTALL)
    if not match:
        return ""
    for line in match.group(1).splitlines():
        if line.startswith("description:"):
            return line.split(":", 1)[1].strip().strip("\"'")
    return ""


def _snapshot_rules(rules_dir: Path) -> dict[str, bytes]:
    """Read all generated rule Markdown files as raw bytes keyed by filename."""
    return {p.name: p.read_bytes() for p in sorted(rules_dir.glob("*.md"))}


def test_voice_rule_generated_and_idempotent_lf(tmp_path: Path) -> None:
    """`generate_two_tier_rules` emits `domain-chat-voice.md` deterministically with LF endings."""
    agy_manifests.generate_two_tier_rules(tmp_path)
    rules_dir = tmp_path / "rules"
    first_run = _snapshot_rules(rules_dir)

    assert "domain-chat-voice.md" in first_run
    voice_text = first_run["domain-chat-voice.md"].decode("utf-8")
    for snippet in VOICE_RULE_EXPECTED:
        assert snippet in voice_text, f"Missing voice rule snippet: {snippet!r}"

    agy_manifests.generate_two_tier_rules(tmp_path)
    second_run = _snapshot_rules(rules_dir)
    assert second_run == first_run, "generate_two_tier_rules must be byte-idempotent"
    for name, raw in second_run.items():
        assert b"\r\n" not in raw, f"{name} must use LF line endings only"
        assert b"\r" not in raw, f"{name} must not contain CR bytes"


def test_generated_rules_and_always_on_byte_budgets(tmp_path: Path) -> None:
    """Generated rules respect per-file, total (<= 9,200 B), and always-on (<= 5,000 B) caps."""
    agy_manifests.generate_two_tier_rules(tmp_path)
    snap = _snapshot_rules(tmp_path / "rules")

    assert "domain-chat-voice.md" in snap
    agents_bytes = len(snap["AGENTS.md"])
    assert agents_bytes <= 2150, f"AGENTS.md exceeds 2,150 B: {agents_bytes} B"

    for name, raw in snap.items():
        assert len(raw) <= 2200, f"{name} exceeds 2,200 B: {len(raw)} B"

    total_rules_bytes = sum(len(raw) for raw in snap.values())
    assert total_rules_bytes <= 9200, f"rules/*.md total exceeds 9,200 B: {total_rules_bytes} B"

    skill_desc_bytes = sum(
        len(_extract_frontmatter_description(d / "SKILL.md").encode("utf-8"))
        for d in sorted((PLUGIN / "skills").iterdir())
        if d.is_dir()
    )
    agent_desc_bytes = sum(
        len(_extract_frontmatter_description(f).encode("utf-8"))
        for f in sorted((PLUGIN / "agents").glob("*.md"))
    )
    always_on = agents_bytes + skill_desc_bytes + agent_desc_bytes
    assert always_on <= 5000, f"always_on exceeds 5,000 B: {always_on} B"


def test_locked_substrings_and_r17_swarm_safety(tmp_path: Path) -> None:
    """Locked test phrases remain intact; AGENTS.md has zero `swarm`; ask_question stays negated."""
    agy_manifests.generate_two_tier_rules(tmp_path)
    snap = _snapshot_rules(tmp_path / "rules")

    agents_text = snap["AGENTS.md"].decode("utf-8")
    for snippet in AGENTS_LOCKED:
        assert snippet in agents_text, f"Missing locked AGENTS.md phrase: {snippet!r}"
    assert "swarm" not in agents_text.lower(), "AGENTS.md must not contain 'swarm'"
    assert re.search(r"never call `ask_question`", agents_text, flags=re.IGNORECASE)

    deep_text = snap["domain-deep-workflow.md"].decode("utf-8")
    for snippet in DEEP_RULE_LOCKED:
        assert snippet in deep_text, f"Missing locked domain-deep-workflow.md phrase: {snippet!r}"
    assert "3-5" in deep_text or "3\u20135" in deep_text
    assert re.search(r"never call `ask_question`", deep_text, flags=re.IGNORECASE)


def test_generated_rules_i18n_clean_and_soul_only_allow_marker(tmp_path: Path) -> None:
    """`i18n_check.py` reports 0 Vietnamese lines; `i18n-allow` appears only on the Soul line."""
    agy_manifests.generate_two_tier_rules(tmp_path)
    rules_dir = tmp_path / "rules"

    res = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts" / "i18n_check.py"), str(rules_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"i18n_check failed:\n{res.stdout}\n{res.stderr}"

    for rule_path in sorted(rules_dir.glob("*.md")):
        lines = rule_path.read_text(encoding="utf-8").splitlines()
        marked = [line for line in lines if "i18n-allow" in line]
        if rule_path.name == "AGENTS.md":
            assert len(marked) == 1, f"Expected 1 i18n-allow line in AGENTS.md, got: {marked}"
            assert "chất lượng > runtime > context cost" in marked[0]  # i18n-allow
        else:
            assert not marked, f"Unexpected i18n-allow in {rule_path.name}: {marked}"
