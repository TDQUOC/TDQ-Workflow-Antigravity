---
name: tdq-qc-report
description: Run TDQ QC verification (lite/full/ultra), write the 4-section report + Archify HTML, and ask to commit.
---

# TDQ QC Verification & 4-Section Report

## 1. QC (`references/qc.md`)
- Re-run all unit/integration tests and every DoD command (`Q1..Qn`) fresh after the final edit.
- Verify mandatory `TDQ_LOG=1/0` stderr logging, pure JSON stdout, and zero anti-shortcut violations (`assert True`, mocked-away logic, stale `.pyc`).
- When UI or HTML changed, run visual diff verification:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_vision_diff.py" --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>`
- At `muc_qc=ultra`: invoke an independent `tdq-qc-tester` subagent to audit every DoD item and edge case.
- Record all test commands and measured counts in `docs/tdq/qc/<slug>.md`.
- Tick all `- [x] Q...` boxes, update plan header status to `HOÀN THÀNH` <!-- i18n-allow: canonical plan status -->, and run:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=report`

## 2. Report & Archify HTML (`references/report-template.md`)
- Write `docs/tdq/reports/<slug>.md` with plain-language `> **Tóm tắt dễ hiểu:**` and all 4 mandatory sections:
  1. **Trước request** (Before state/flow)
  2. **Sau request** (After state/flow)
  3. **Đã test gì** (Exact commands & suites)
  4. **Kết quả test** (Exact counts, benchmark numbers, QC verdict)
- Paste verbatim timing table from: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_timing.py" show`
- Render and verify the paired Archify HTML report after final Markdown edits:
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type explainer --candidate <archify.md> --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`
- Lint report and close the phase:
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/reports/<slug>.md`
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files docs/tdq/reports/<slug>.md --log "Completed QC and report" --phase report`
- Present a concise Before -> After -> Result summary + clickable links in chat, then open `ask_question` for commit/merge approval (never add `Co-Authored-By:` trailers).

Done when: QC passes (`docs/tdq/qc/<slug>.md`), 4-section report passes `doc_lint.py`, and Archify HTML manifest is `current`.
Next step: open `ask_question` for commit/merge approval, then set `phase=idle`.
