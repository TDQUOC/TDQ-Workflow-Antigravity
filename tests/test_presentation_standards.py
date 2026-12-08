"""Behavioral contract tests for TDQ Natural Chat Presentation Standards."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "tdq-workflow-agy"
ROOT_STD = ROOT / "skills" / "tdq-qc-report" / "references" / "presentation-standards.md"
PLUGIN_STD = PLUGIN / "skills" / "tdq-qc-report" / "references" / "presentation-standards.md"

WIRED_SKILLS = (
    "tdq-deep/SKILL.md",
    "tdq-spec/SKILL.md",
    "tdq-plan/SKILL.md",
    "tdq-qc-report/SKILL.md",
)
WIRED_TEMPLATES = (
    "tdq-qc-report/references/report-template.md",
    "tdq-spec/references/spec-template.md",
    "tdq-plan/references/plan-template.md",
)


def _read_lf(path: Path) -> str:
    """Read UTF-8 text and assert no CRLF endings drift into skill files."""
    raw = path.read_bytes()
    assert b"\r\n" not in raw, f"Unexpected CRLF line endings in {path}"
    return raw.decode("utf-8")


def test_presentation_standards_exists_synced_and_follows_soul_shape() -> None:
    """SSOT presentation-standards.md must exist in both trees with 3-part Soul structure."""
    assert ROOT_STD.is_file(), f"Missing {ROOT_STD}"
    assert PLUGIN_STD.is_file(), f"Missing {PLUGIN_STD}"
    root_text = _read_lf(ROOT_STD)
    plugin_text = _read_lf(PLUGIN_STD)
    assert root_text == plugin_text, "Drift between skills/ and plugins/ presentation-standards.md"
    for heading in ("## When it applies", "## What to do", "## Self-check"):
        assert heading in root_text, f"Missing Soul Principle 3 heading: {heading}"
    assert "RIGHT" in root_text and "WRONG" in root_text


def test_presentation_standards_contains_six_core_rules_and_expansion_contract() -> None:
    """Verify TDQ-PRES-1..6, 5 contexts, jargon table, 3-5 numbered topics, and 2-layer drill-down."""
    text = _read_lf(ROOT_STD)
    for code in ("TDQ-PRES-1", "TDQ-PRES-2", "TDQ-PRES-3", "TDQ-PRES-4", "TDQ-PRES-5", "TDQ-PRES-6"):
        assert code in text, f"Missing standard identifier: {code}"
    for ctx in ("quick", "spec", "plan", "report", "investigate"):
        assert ctx in text, f"Missing presentation context: {ctx}"
    assert "BLUF" in text
    assert "Jargon Translation" in text
    assert "3–5" in text or "3-5" in text
    assert "Muốn hiểu sâu thêm?" in text  # i18n-allow: canonical Vietnamese footer heading
    assert "Layer 2a" in text and "Layer 2b" in text


def test_rules_skills_and_templates_wire_presentation_standards_with_zero_drift() -> None:
    """2 rules, 4 skills, and 3 templates must wire presentation-standards.md and match mirrors."""
    agents_path = PLUGIN / "rules" / "AGENTS.md"
    deep_rule_path = PLUGIN / "rules" / "domain-deep-workflow.md"
    agents_bytes = agents_path.read_bytes()
    assert len(agents_bytes) <= 2500, f"AGENTS.md exceeds 2500 B: {len(agents_bytes)} B"
    agents_text = agents_bytes.decode("utf-8")
    assert "BLUF" in agents_text and "expand" in agents_text.lower()
    deep_text = _read_lf(deep_rule_path)
    assert "presentation-standards.md" in deep_text
    assert "3-5" in deep_text or "3–5" in deep_text

    for rel in WIRED_SKILLS:
        root_p = ROOT / "skills" / rel
        plug_p = PLUGIN / "skills" / rel
        r_txt = _read_lf(root_p)
        p_txt = _read_lf(plug_p)
        assert r_txt == p_txt, f"Skill mirror drift: {rel}"
        assert len(r_txt.splitlines()) <= 100, f"{rel} exceeds 100 lines"
        assert "presentation-standards.md" in r_txt, f"{rel} missing presentation-standards.md ref"

    for rel in WIRED_TEMPLATES:
        root_p = ROOT / "skills" / rel
        plug_p = PLUGIN / "skills" / rel
        r_txt = _read_lf(root_p)
        p_txt = _read_lf(plug_p)
        assert r_txt == p_txt, f"Template mirror drift: {rel}"
        assert "presentation-standards.md" in r_txt, f"{rel} missing presentation-standards.md ref"


def test_token_budget_lock_and_i18n_clean_for_presentation_files() -> None:
    """Token lockfile must cover presentation-standards.md (<=3500 tokens) and i18n must be 0."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import token_budget  # noqa: E402

    findings = token_budget.kiem_khoa(str(ROOT))
    assert findings == [], f"Token budget findings: {findings}"
    lock = json.loads((ROOT / "docs" / "tdq" / "token-budget.json").read_text(encoding="utf-8"))
    key = "skills/tdq-qc-report/references/presentation-standards.md"
    assert key in lock, f"Missing lock entry for {key}"
    assert 0 < lock[key]["token"] <= 3500, f"Unexpected token count: {lock[key]}"

    targets = [
        str(ROOT_STD),
        str(PLUGIN / "rules" / "AGENTS.md"),
        str(PLUGIN / "rules" / "domain-deep-workflow.md"),
        *(str(ROOT / "skills" / rel) for rel in WIRED_SKILLS),
        *(str(ROOT / "skills" / rel) for rel in WIRED_TEMPLATES),
    ]
    res = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts" / "i18n_check.py"), *targets],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"i18n_check failed:\n{res.stdout}\n{res.stderr}"
