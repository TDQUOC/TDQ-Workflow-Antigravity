---
name: tdq-qc-report
description: Execute TDQ QC verification (lite/full/ultra), render 4-section report + Archify HTML, and present in plain chat before commit.
---

# TDQ QC Verification & 4-Section Report

## 1. QC (`references/qc.md`)
- Re-run all unit/integration tests and every DoD command (`Q1..Qn`) fresh after the final edit.
- Verify mandatory `TDQ_LOG=1/0` stderr logging, pure JSON stdout, and zero anti-shortcut violations (`assert True`, mocked-away logic, stale `.pyc`).
- When UI or HTML changed, run visual diff verification:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_vision_diff.py" --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>`
- At `muc_qc=ultra`: invoke an independent `tdq-qc-tester` subagent (and read-only `tdq-reviewer` Red-Team) to audit every DoD item and edge case.
- Record all test commands and measured counts in `docs/tdq/qc/<slug>.md`.
- Tick all `- [x] Q...` boxes, update plan header status to `HOÀN THÀNH` <!-- i18n-allow: canonical plan status -->, and run:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=report`

## 2. Report & Archify Drill-Down HTML (`references/report-template.md`)
- Write `docs/tdq/reports/<slug>.md` with two clean zones:
  - **Zone 1 (User-Facing, `R16` + `R18`):** `> **Tóm tắt dễ hiểu:**`, **Trước request**, **Sau request**, and a Mermaid flow diagram in natural language (`<= 60` words/bullet, `<= 3` backticks/100w, `0` raw file paths/flags/functions).
  - **Zone 2 (Dev & Test):** **Đã test gì**, **Kết quả test**, outputs/limits/deviations, and verbatim timing table from `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_timing.py" show`.
- Render and verify the paired 4-level Archify Drill-Down HTML report (`Richness Gate` enforced) after final Markdown edits:
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type drilldown --candidate docs/tdq/artifacts/<slug>/report-drilldown.json --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`
- Lint report, compute live web URLs, and close the phase:
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/reports/<slug>.md`
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_doc_server.py" url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/qc/<slug>.md`
  - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files docs/tdq/reports/<slug>.md --log "Completed QC and report" --phase report`
- Present a User-First natural Before -> After -> Result summary, Mermaid flow diagram, and commit/merge choices in a plain chat turn. Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question`; never add `Co-Authored-By:` trailers).

Done when: QC passes (`docs/tdq/qc/<slug>.md`), 4-section report passes `doc_lint.py`, and Archify HTML manifest is `current`.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat for commit/merge, then set `phase=idle`.
