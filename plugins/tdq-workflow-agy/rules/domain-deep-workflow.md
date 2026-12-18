---
trigger: model_decision
description: When opening, specifying, planning, implementing, or reporting TDQ Express/Deep requests.
---

# Domain Rule: TDQ Deep Path Invariants

## 1. Lanes & Discovery
- **Routing:** Axis-2 via `tdq domains route` (`expert-personas.md`). `full`: `analyze->spec->plan->implement->qc->report`; `quick`: `# QUICK` (`<= 60`L).
- **Two-Hat & `R20`:** `CONSULT` (`analyze/spec//plan`); `TDQ:GON` (`plan/implement/qc`). `R20-1..6` (`§1c` `A1..A5`, no CRUDL on `A2..A4`) on `build` Specs; `investigate` locks `src/` until `escalate-to-build`.
- **Memory:** `0 B` idle; load `[TDQ:MEM]` (`<= 400` chars) on `init/analyze` (`Prompt > kien-truc > Spec > memory > profile`). Never edit `memory/*.json`.
- **Plain-Chat Interviews:** Never call `ask_question` (blocked). Read `interview.md` & `product-discovery.md` first; use **Pure Markdown Tables** (`0` `<agent-embed>`, `0` Meta Qs), then STOP (`analyze_chat_turns >= 1` or `--no-ask-reason`).
- **Strict Explicit-Only Swarm (`swarm.ask_on_open = false`):** Only run `swarm` on explicit `/swarm` (`full`, plain chat); see `tdq-deep/references/swarm-orchestration.md`.

## 2. Quality & Reports
- **Code & Output:** `<= 50` LOC/fn, fail closed, `TDQ_LOG=0`, `red->green`. Follow `presentation-standards.md` (BLUF, Before->After, Mermaid, `3-5` expand topics, `tdq doc url`).
- **HTML:** Interviews use Markdown tables only. Reports (`.html`: `drilldown`, or `hologram` on reports/UI only) use inline CSS (`0` CDN Tailwind) with Before/After & test proof.
