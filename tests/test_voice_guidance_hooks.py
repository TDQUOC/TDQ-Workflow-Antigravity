"""TDD contract tests for T1.3 softened gate_guidance and anti-leak hook messages."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import tdq_state_render
from tools.patches import gate_guidance


def test_gate_guidance_softened_and_synced_with_json() -> None:
    """guidance JSON and Python defaults match, soften VUNG/PLAIN, and preserve locked tokens."""
    raw = json.loads((ROOT / "tools" / "patches" / "gate_guidance.json").read_text(encoding="utf-8"))
    entries = raw["guidance_codes"]
    assert set(entries.keys()) == set(gate_guidance.ALL_AGY_CODES)
    assert len(gate_guidance.ALL_AGY_CODES) == 24

    vung = entries["VUNG"]
    assert "VÙNG FILE được cấp" not in vung["chuyen_gi"]  # i18n-allow
    assert "phạm vi tệp" in vung["chuyen_gi"]  # i18n-allow

    plain = entries["PLAIN"]
    assert "<=60 từ/ý" not in plain["lam_gi"]  # i18n-allow
    assert "<=60w/item" not in plain["model_hint"]
    assert "dịch gượng" in plain["lam_gi"] or "quen thuộc" in plain["lam_gi"]  # i18n-allow
    assert "calque" in plain["model_hint"].lower() or "natural" in plain["model_hint"].lower()

    for code, entry in entries.items():
        hint = entry["model_hint"]
        assert hint.isascii(), f"{code} model_hint must be ASCII"
        assert len(f"[TDQ:{code}] {hint}") <= 160, f"{code} model_hint too long: {len(hint)}"
        assert gate_guidance.GUIDANCE_TABLE[code] == entry, f"{code} py/json drift"

    assert "duyệt" in entries["GIT"]["lam_gi"]  # i18n-allow
    assert "chat" in entries["GIT"]["lam_gi"]
    assert "plain chat" in entries["APPROVE"]["model_hint"].lower()


def test_session_start_rule_line_forbids_echoing_raw_tdq_tags() -> None:
    """RULE_LINE no longer orders printing checkmark [TDQ:<CODE>] into user chat."""
    text = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "events" / "session_start.rs").read_text(
        encoding="utf-8"
    )
    assert "then print \\u{2713} [TDQ:<CODE>]" not in text
    assert "never echo raw [TDQ:*] tags" in text


def test_pre_tool_use_chat_interview_preserves_tokens_without_telegraphic_note() -> None:
    """pre_tool_use/mod.rs keeps [TDQ:CHAT-INTERVIEW] + Pure Visual Markdown Tables without 1 line Pro."""
    text = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "events" / "pre_tool_use" / "mod.rs").read_text(
        encoding="utf-8"
    )
    assert "[TDQ:CHAT-INTERVIEW]" in text
    assert "Pure Visual Markdown Tables" in text
    assert "1 line Pro, 1 line Risk, 1 line Example" not in text
    assert "no [TDQ:*] tags" in text


def test_progress_note_guides_natural_translation_rust_and_python_parity() -> None:
    """Both Rust storage.rs and Python tdq_state_render.py keep markers and add anti-leak note."""
    before = "- [x] **T1.1** A\n- [ ] **T1.2** B\n"
    after = "- [x] **T1.1** A\n- [x] **T1.2** B\n- [ ] **T1.3** C\n"
    vi_note = tdq_state_render.format_plan_tick_progress_note(before, after, "vi") or ""
    en_note = tdq_state_render.format_plan_tick_progress_note(before, after, "en") or ""
    assert "[TDQ:PROGRESS]" in vi_note and "2/3" in vi_note
    assert "đợt này phân/mở thêm 1 task" in vi_note  # i18n-allow
    assert "không chép nhãn máy" in vi_note  # i18n-allow
    assert "[TDQ:PROGRESS]" in en_note and "2/3" in en_note
    assert "without raw tags" in en_note

    rs_text = (ROOT / "hooks" / "rust" / "tdq-dispatch" / "src" / "storage.rs").read_text(encoding="utf-8")
    assert "không chép nhãn máy" in rs_text  # i18n-allow
    assert "without raw tags" in rs_text
