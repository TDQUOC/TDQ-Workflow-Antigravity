"""Contract tests for TDQ friendly concise voice across root skills and agents (T1.2)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import token_budget  # noqa: E402

FRONTMATTER_RE = re.compile(r"^---\n(.*?)\n---\n(.*)$", re.DOTALL)
VIET_RE = re.compile(
    "[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợ"  # i18n-allow
    "ùúủũụưừứửữựỳýỷỹỵđ]",  # i18n-allow
    re.IGNORECASE,
)

DEEP_SKILL = ROOT / "skills" / "tdq-deep" / "SKILL.md"
INTERVIEW_REF = ROOT / "skills" / "tdq-deep" / "references" / "interview.md"
DISCOVERY_REF = ROOT / "skills" / "tdq-deep" / "references" / "product-discovery.md"
PRES_STD = ROOT / "skills" / "tdq-qc-report" / "references" / "presentation-standards.md"
VOICE_EXAMPLES = ROOT / "skills" / "tdq-qc-report" / "references" / "voice-and-examples-vi.md"
AGENT_FILES = (
    ROOT / "agents" / "tdq-explorer.md",
    ROOT / "agents" / "tdq-implementer.md",
    ROOT / "agents" / "tdq-qc-tester.md",
    ROOT / "agents" / "tdq-reviewer.md",
)


def _read_lf(path: Path) -> str:
    assert path.is_file(), f"Missing file: {path}"
    raw = path.read_bytes()
    assert b"\r\n" not in raw, f"CRLF line endings found in {path}"
    return raw.decode("utf-8")


def _extract_frontmatter_field(text: str, field: str) -> str:
    match = FRONTMATTER_RE.match(text)
    assert match, "Missing LF YAML frontmatter"
    for line in match.group(1).splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip()
    return ""


def _est_tokens(text: str) -> int:
    return token_budget._estimate_text_tokens(text)


def test_tdq_deep_skill_stage_2b_natural_voice_and_locked_tokens() -> None:
    text = _read_lf(DEEP_SKILL)
    assert len(text.splitlines()) <= 100
    for token in (
        "Plain-Chat Interview 2.0",
        "swarm.ask_on_open",
        "/swarm",
        "ask_question",
        "references/interview.md",
        "presentation-standards.md",
        "set phase=analyze",
        "mat-truy-cap",
        "pha-huy",
        "dau-vao-user",
        "tran-qc",
        'phase="mode"',
        "tdq state modes",
        "escalate-to-build",
        "reset-breaker",
        "## Hỏi đáp",  # i18n-allow
        "Grounded Recommendation",
        "Pure Visual Markdown Tables",
        "Lựa chọn | Điểm được | Điểm cần cân nhắc",  # i18n-allow
        "Đề xuất",  # i18n-allow
        "Vì sao đề xuất",  # i18n-allow
        "Chỉ chọn",  # i18n-allow
        "Mặc định an toàn",  # i18n-allow
        "1A 2A",
    ):
        assert token in text, f"Missing {token!r} in tdq-deep/SKILL.md"
    assert "Lựa chọn | Được | Vỡ nếu | Ví dụ cụ thể" not in text  # i18n-allow
    assert "4-column" not in text
    assert "plus a 3-5 line **B3 Mirror**" not in text
    assert "never leak internal `B3 Mirror`" in text


def test_interview_ref_uses_natural_3_col_table_without_telegraphic_cap() -> None:
    text = _read_lf(INTERVIEW_REF)
    assert _est_tokens(text) <= 2600, f"interview.md too large: {_est_tokens(text)} est tokens"
    for token in (
        "Plain-Chat Everywhere Contract",
        "swarm.ask_on_open",
        "/swarm",
        "ask_question",
        "## Hỏi đáp",  # i18n-allow
        "Grounded Recommendation",
        "Vì sao đề xuất",  # i18n-allow
        "Chỉ chọn",  # i18n-allow
        "Mặc định an toàn",  # i18n-allow
        "Lựa chọn | Điểm được | Điểm cần cân nhắc",  # i18n-allow
        "1A 2A",
    ):
        assert token in text, f"Missing {token!r} in interview.md"
    assert "Do NOT attach automatic `(Recommended)` bias" not in text
    assert "<= 15` words/cell" not in text
    assert "Lựa chọn | Được | Vỡ nếu | Ví dụ cụ thể" not in text  # i18n-allow
    assert "4-column" not in text
    assert "plus a 3–5 line **B3 Mirror**" not in text
    for forbidden_leak in ("B3 Mirror", "Bucket", "Mặt CHỌN", "A1..A5"):  # i18n-allow
        assert forbidden_leak in text, f"Expected explicit no-leak rule for {forbidden_leak}"
    assert "never leak" in text.lower() or "never dump" in text.lower()


def test_product_discovery_keeps_internal_scaffolds_out_of_chat() -> None:
    text = _read_lf(DISCOVERY_REF)
    assert _est_tokens(text) <= 2600, f"product-discovery.md too large: {_est_tokens(text)} est tokens"
    for scaffold in ("A1..A5", "3-Bucket", "B3"):
        assert scaffold in text
    assert "surface a 3-5 line **B3 Mirror** in plain chat" not in text
    assert "Surface the 3-5 line **B3 Mirror** in plain chat" not in text
    assert "surface a concise B3 Mirror in plain chat" not in text
    lower = text.lower()
    assert "internal" in lower and ("never leak" in lower or "never dump" in lower)
    for label in ("B3 Mirror", "Bucket 1/2/3", "Mặt CHỌN", "A1..A5"):  # i18n-allow
        assert label in text, f"Expected explicit prohibition mentioning {label}"


def test_presentation_standards_compact_pointer_and_locked_rules() -> None:
    text = _read_lf(PRES_STD)
    assert len(text.encode("utf-8")) <= 11400, f"presentation-standards.md grew too large: {len(text.encode('utf-8'))} B"
    assert _est_tokens(text) <= 3350, f"presentation-standards.md est tokens too high: {_est_tokens(text)}"
    for token in (
        "## When it applies",
        "## What to do",
        "## Self-check",
        "TDQ-PRES-1",
        "TDQ-PRES-2",
        "TDQ-PRES-3",
        "TDQ-PRES-4",
        "TDQ-PRES-5",
        "TDQ-PRES-6",
        "quick",
        "spec",
        "plan",
        "report",
        "investigate",
        "BLUF",
        "Jargon Translation",
        "Muốn hiểu sâu thêm?",  # i18n-allow
        "Layer 2a",
        "Layer 2b",
        "voice-and-examples-vi.md",
        "Newbie",
        "Master",
    ):
        assert token in text, f"Missing {token!r} in presentation-standards.md"


def test_voice_and_examples_vi_covers_5_contexts_and_fenced_i18n_rules() -> None:
    text = _read_lf(VOICE_EXAMPLES)
    assert _est_tokens(text) <= 2600, f"voice-and-examples-vi.md est tokens too high: {_est_tokens(text)}"
    for required in (
        "L0",
        "Progress",
        "Error",
        "analyze",
        "spec",
        "plan",
        "report",
        "investigate",
        "Calque",
        "Newbie",
        "Master",
        "<!-- i18n-allow:",
    ):
        assert required in text, f"Missing {required!r} in voice-and-examples-vi.md"

    lines = text.splitlines()
    in_fence = False
    fence_exempt = False
    exempt_blocks = 0
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not in_fence and stripped.startswith("```"):
            in_fence = True
            prev = lines[idx - 1].strip() if idx > 0 else ""
            fence_exempt = prev.startswith("<!--") and "i18n-allow" in prev
            if fence_exempt:
                exempt_blocks += 1
            continue
        if in_fence and stripped == "```":
            in_fence = False
            fence_exempt = False
            continue
        if VIET_RE.search(line):
            assert in_fence and fence_exempt, (
                f"Vietnamese text outside exempted fenced block at line {idx + 1}: {line}"
            )
    assert exempt_blocks >= 6, f"Expected >= 6 exempted example/table blocks, got {exempt_blocks}"


def test_agents_add_plain_summary_without_bloating_frontmatter_or_reviewer_tools() -> None:
    total_desc_bytes = 0
    for agent_path in AGENT_FILES:
        text = _read_lf(agent_path)
        desc = _extract_frontmatter_field(text, "description")
        desc_b = len(desc.encode("utf-8"))
        assert desc_b <= 140, f"{agent_path.name} description bloated: {desc_b} B"
        total_desc_bytes += desc_b
        body = FRONTMATTER_RE.match(text).group(2)
        assert "dual-audience" in body.lower(), f"{agent_path.name} missing dual-audience rule"
        assert "[TDQ:*]" in body, f"{agent_path.name} missing [TDQ:*] no-leak rule"
        assert "calque" in body.lower(), f"{agent_path.name} missing no-calque rule"

    assert total_desc_bytes <= 500, f"Combined agent description bytes too high: {total_desc_bytes}"
    reviewer_tools = _extract_frontmatter_field(_read_lf(ROOT / "agents" / "tdq-reviewer.md"), "tools")
    for forbidden in ("edit_file", "write_file", "run_command"):
        assert forbidden not in reviewer_tools, f"tdq-reviewer must remain read-only (found {forbidden})"
    assert "read_file" in reviewer_tools


def test_root_skills_and_agents_pass_i18n_check_zero_findings() -> None:
    res = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / "i18n_check.py"), "skills/", "agents/"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert res.returncode == 0, f"i18n_check failed:\n{res.stdout}\n{res.stderr}"
    assert "0 Vietnamese line(s)" in res.stdout, res.stdout
