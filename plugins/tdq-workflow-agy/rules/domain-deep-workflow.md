---
trigger: model_decision
description: When opening, specifying, planning, implementing, or reporting TDQ Express/Deep requests.
---

# Domain Rule: TDQ Deep Path Invariants

## 1. Routing, Lanes & Discovery Invariants
- **Routing & Lanes:** Route Axis-2 via `tdq domains route` (12 packs/`custom-persona`; `expert-personas.md`). `full`: `analyze -> spec -> plan -> implement -> qc -> report`; `quick`: `# QUICK` (`<= 60`L, light `R14`).
- **Two-Hat & `R20`:** `CONSULT` (`product-discovery.md`) governs `analyze/spec//plan`; `TDQ:GON` (`soul.md`) governs `plan/implement/qc`. Enforce `R20-1..6` (`§1c` `A1..A5`; never CRUDL on `A2..A4`) on `build` Specs only; `investigate` keeps scripts in `artifacts/<slug>/` (`src/` locked until `escalate-to-build`) under `QC-*`.
- **Memory:** `0 B` idle; load `[TDQ:MEM]` (`<= 400` chars) on `init/analyze` (`Prompt > kien-truc > Spec > memory > profile`). Never edit `memory/*.json` or harvest `[Disputed]`/`interview-skip`.
- **Plain-Chat Interviews (0 `ask_question`, 0 Widgets):** NEVER call `ask_question` (blocked by `PreToolUse`). Read `interview.md` & `product-discovery.md` first. Run discovery in plain chat via **100% Pure Markdown Tables** (`2B`, `0` `<agent-embed>`, `0` Meta Qs), then STOP (`analyze_chat_turns >= 1` or `--no-ask-reason` + `R21`).
- **Strict Explicit-Only Swarm (`swarm.ask_on_open = false`):** NEVER call `swarm` or ask for Swarm unless user invokes `/swarm` or sets `swarm.ask_on_open: true` (`full` only, plain chat only); see `tdq-deep/references/swarm-orchestration.md`.

## 2. Quality, Presentation & Reports
- **Code & Presentation:** Target reads, `<= 50` LOC/fn, fail closed, `TDQ_LOG=0`, `red->green` tests. Follow `presentation-standards.md` (BLUF, Before->After, Mermaid, `0` raw paths/flags, `3–5` expand topics, `tdq doc url`).
- **Interview vs Hologram:** Interviews use pure Markdown tables (`0` `<agent-embed>`). Reports (`docs/tdq/reports/<slug>.html`: `--type drilldown`, or `--type hologram` on reports/UI prototypes only, never `investigate` specs) MUST use inline CSS (`0` CDN Tailwind) and state Before/After, What Was Tested, and Test Result.
