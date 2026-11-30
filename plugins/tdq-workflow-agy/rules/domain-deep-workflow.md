---
trigger: model_decision
description: When opening, specifying, planning, implementing, or reporting any TDQ Express or Deep Path request in Antigravity.
---

# Domain Rule: TDQ Deep Path Lifecycle & Quality

## 1. Phase Sequence & Plain Chat Approval Gates
- Full pipeline: `analyze -> spec -> [plain chat approve spec] -> plan -> [plain chat approve plan + mode] -> implement (red->green) -> qc -> report -> [plain chat commit/merge] -> [set phase=idle]`.
- Express lane (`quick`): `analyze -> quick_analyze -> mini-plan -> [plain chat approve quick] -> implement -> qc -> report -> [set phase=idle]`.
- Never open `ask_question` at document approval gates (`spec`, `plan`, `quick`, `commit`); always present full summary + clickable links in a plain chat turn and record `tdq_state.py approve <target> --by "<user reply>"`.
- Before writing code or specs, run `skill_inventory.py --match "<task>" --files ... --json` to auto-detect and load relevant built-in/plugin skills.
- Never claim Done before updating `docs/workinglog/YYYY-MM-DD.md` (`tdq_finish.py`), ticking plan boxes (`- [x] **T...**`; dispatched subagents use `[>]`), passing real tests, and verifying a clean git tree.

## 2. Clean Code Lean Ladder (`TDQ:GON`)
1. Read targeted line ranges (`StartLine`/`EndLine`); never invent signatures; keep functions `<= 50` lines with fail-closed checks and ISO-8601 stderr logs (`TDQ_LOG=0` disables).
2. Reuse repo helpers or stdlib first; preserve Clean Architecture layers; require real `red -> green` behavior tests (`0` `assert True` or mocked-away assertions).
3. Cap subagent digests at `<= 1,500` chars (`path:line — symbol — note`); store detailed evidence in `docs/tdq/qc/<slug>.md` or `docs/tdq/reports/<slug>.md`.

## 3. Two-Layer Narrative & Archify Deliverables
- Lead `spec`, `plan`, and `report` with a plain-language `> **Tóm tắt dễ hiểu:**` callout (Before -> After -> Result, sentences `<= 35` words, `0` middle-dot walls).
- Reports require 4 sections matching `doc_lang` (**Trước request / Before Request**, **Sau request / After Request**, **Đã test gì / What Was Tested**, **Kết quả test / Test Result**) plus Archify HTML (`docs/tdq/reports/<slug>.html`).
- For code builds, render and verify the Archify BA preview HTML with the spec before presenting it in chat (`tdq_archify.py`).
