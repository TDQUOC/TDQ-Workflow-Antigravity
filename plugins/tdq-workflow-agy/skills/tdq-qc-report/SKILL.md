---
name: tdq-qc-report
description: Run TDQ QC verification (lite/full/ultra), write the 4-section report + Archify HTML, and ask to commit.
---

# TDQ QC Verification & 4-Section Report

## 1. QC (`references/qc.md`)
- Re-run all unit/integration tests and every DoD command (`Q1..Qn`) fresh after the final edit.
- Verify mandatory `TDQ_LOG=1/0` stderr logging, pure JSON stdout, and zero anti-shortcut violations (`assert True`, mocked-away logic, stale `.pyc`).
- At `muc_qc=ultra`: invoke an independent `tdq-qc-tester` subagent to audit every DoD item and edge case.
- Write evidence to `docs/tdq/qc/<slug>.md`, tick all `- [x] Q...` boxes, flip plan status to `HOÀN THÀNH`, and `tdq_state.py set phase=report`.

## 2. Report & Archify HTML (`references/report-template.md`)
- Write `docs/tdq/reports/<slug>.md` with plain-language `> **Tóm tắt dễ hiểu:**` and all 4 mandatory sections:
  1. **Trước request** (Before state/flow)
  2. **Sau request** (After state/flow)
  3. **Đã test gì** (Exact commands & suites)
  4. **Kết quả test** (Exact counts, benchmark numbers, QC verdict)
- Render Archify report HTML: `tdq_archify.py render ... -> docs/tdq/reports/<slug>.html` (`--evidence-kind working-tree`) and verify `status=current`.
- Run `doc_lint.py` on report + `tdq_finish.py --files <report> --log "..." --phase report`.
- Present concise Before -> After -> Result summary + clickable links in chat, then open `ask_question` for commit/merge approval (never add `Co-Authored-By:` trailers).

Done when: QC passes (`docs/tdq/qc/<slug>.md`), 4-section report + Archify HTML are `current`.
Next step: open `ask_question` for commit/merge approval, then set `phase=idle`.
