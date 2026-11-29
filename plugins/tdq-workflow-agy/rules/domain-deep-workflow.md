---
trigger: model_decision
description: When opening or running a TDQ Express or Deep Path request (analyze, spec, plan, implement, QC, or report) in Antigravity.
---

# Domain Rule: TDQ Deep Path Lifecycle & Quality

## 1. Phase Sequence & Gates
- Full pipeline: `analyze -> spec -> [ask_question approve spec] -> plan -> [ask_question approve plan + mode] -> implement (red->green per task) -> qc -> report -> [set phase=idle]`.
- Express lane (`quick`): `analyze -> quick_analyze -> mini-plan -> [ask_question approve quick] -> implement -> qc -> report -> [set phase=idle]`.
- Record every user approval via `tdq_state.py approve <spec|plan|quick> --by "<exact user choice>"` and never edit code before approval.
- Never claim Done before updating `docs/workinglog/YYYY-MM-DD.md` (`tdq_finish.py`), ticking plan boxes (`- [x] **T...**`), passing real tests, and verifying a clean git tree (docs/logs/graphify auto-carry).

## 2. Clean Code & 7-Rung Lean Ladder (`TDQ:GON`)
1. Read targeted line ranges (`StartLine`/`EndLine`); never invent signatures.
2. Reuse repo helpers or stdlib before adding files/classes; delete dead code instead of commenting it out.
3. Functions `<= 50` lines, shallow nesting, fail-closed checks, real diagnostics.
4. Triage Before Touch: on Refactor/Clean Architecture asks, preserve clean layer boundaries rather than flattening to minimize diff lines.
5. Default-on ISO-8601 stderr logging (`TDQ_LOG=0` toggles off) + real behavior tests (`red -> green`; zero `assert True` or mocked-away assertions).
6. Cap subagent digests at `<= 1,500` chars (`path:line — symbol — note`); write full evidence to `docs/tdq/qc/<slug>.md` or `docs/tdq/reports/<slug>.md`.

## 3. Two-Layer Narrative & Archify Deliverables
- Lead `spec`, `plan`, and `report` with a plain-language `> **Tóm tắt dễ hiểu:**` callout (Before -> After -> Result, sentences `<= 35` words, no middle-dot walls).
- Reports require 4 sections (**Before Request**, **After Request**, **What Was Tested**, **Test Result**) plus Archify HTML (`docs/tdq/reports/<slug>.html`).
- For code builds, render an Archify BA preview HTML with the spec before requesting approval (`tdq_archify.py`).
