---
name: tdq-qc-report
description: Execute TDQ QC verification (lite/full/ultra), render 4-section report + Archify HTML, and present in plain chat before commit.
---

# TDQ QC Verification & 4-Section Report

## 1. QC (`references/qc.md`)
- Run **`implement -> qc -> fix (<= 3 rounds) -> report`** continuously in one turn. Never pause to ask `"continue?"` (only the 4 closed `pause --loai` kinds apply).
- Re-run all unit/integration tests (`tdq test vung-cham` per fix round, `tdq test tron-bo` + `smoke-e2e --changed` at `QC-F1` and final fix), `py -3 -B -X utf8 scripts/tdq_meta_gate.py`, and every DoD command (`Q1..Qn`) fresh after the final edit.
- Verify mandatory `TDQ_LOG=1/0` stderr logging, pure JSON stdout, and zero anti-shortcut violations (`assert True`, mocked-away logic, stale `.pyc`).
- **Master Registry Gate:** Whenever core architecture, CLI, hooks, rules, skills, or workflow stages changed, run `tdq archify sync-master` and verify `tdq archify status` returns `status=current`, `0` `coverage_gaps`, and `0` `spine_errors` before QC PASS.
- **UI Accessibility-First & Visual Diff:** When UI or HTML changed, audit Accessibility Tree (`chrome-devtools` `take_snapshot` + `uid`), console errors, network requests, and responsive layout (`tdq devtool-mcp`) BEFORE running `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/tdq_vision_diff.py" --source <ref.png> --dist <actual.png> --out-dir docs/tdq/artifacts/<slug>` (`<= 3` rounds, `0.2%` plateau, exit `3` Figma pause).
- At `muc_qc=ultra`: invoke an independent `tdq-qc-tester` subagent (and read-only `tdq-reviewer` Red-Team) to audit every DoD item and edge case.
- On FAIL: add `R15-Compact` `- [ ] **QCn.1**` tasks (`<= 3` rounds) without re-approval. Record measured counts in `docs/tdq/qc/<slug>.md`, tick `- [x] Q...`, set plan status `HOÀN THÀNH` <!-- i18n-allow: canonical plan status -->, and run `tdq state set phase=report`.

## 2. Report & Archify Drill-Down HTML (`references/report-template.md`)
- Write `docs/tdq/reports/<slug>.md` with two clean zones:
  - **Zone 1 (User-Facing, `R16` + `R18`):** `> **Tóm tắt dễ hiểu:**`, **Trước request**, **Sau request**, and a Mermaid flow diagram in natural language (`<= 60` words/bullet, `<= 3` backticks/100w, `0` raw file paths/flags/functions). <!-- i18n-allow: canonical Zone 1 headings -->
  - **Zone 2 (Dev & Test):** **Đã test gì**, **Kết quả test**, outputs/limits, pending `tdq state lech list` items, and verbatim timing table from `tdq timing show`. <!-- i18n-allow: canonical Zone 2 headings -->
- Render and verify the paired 4-level Archify Drill-Down HTML report (`Richness Gate` enforced) after final Markdown edits:
  - `tdq archify render --type drilldown --candidate docs/tdq/artifacts/<slug>/report-drilldown.json --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
  - `tdq archify verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`
- Lint report, compute live web URLs, and close the phase:
  - `tdq lint docs/tdq/reports/<slug>.md`
  - `tdq doc url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/qc/<slug>.md`
  - `tdq finish --files docs/tdq/reports/<slug>.md --log "Completed QC and report" --phase report`
- Auto-transform the finished report into a plain-language chat presentation per `references/presentation-standards.md` (BLUF opening, Mermaid flow diagram, jargon-free outcomes & limits, pending `lech_spec` items, 3–5 numbered expansion topics right above links, and commit/merge choices). Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question`; never add `Co-Authored-By:` trailers).
- On reply: settle `tdq state lech duyet|bac <id> --by "<choice>"` (`lech bac` re-enters `set phase=implement`). On `"commit"`, commit on `<nhanh_request>`, run `git switch <nhanh_goc> && git merge --no-ff <nhanh_request> && git branch -d <nhanh_request>`, clear the 3 branch keys (`tdq state set loai_request=null nhanh_goc=null nhanh_request=null`), then `set phase=idle`; on `"chưa"` <!-- i18n-allow -->, leave uncommitted cleanly without merging/deleting.

Done when: QC passes (`docs/tdq/qc/<slug>.md`), Master Registry is `current`, 4-section report passes `tdq lint`, and Archify HTML manifest is `current`.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat for commit/merge, then clear branch keys and set `phase=idle`.
