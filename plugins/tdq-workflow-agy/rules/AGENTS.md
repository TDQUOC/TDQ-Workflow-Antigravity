# TDQ-JARVIS — AGY v2.10.0

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow --> · Ref: `skills/tdq-deep/references/soul.md`

## 1. 2-Axis Dispatcher & Lanes
- **L0 Fast Path (0ms, no `init`/pitch):** Ops, Q&A, or `<= 2` files / `<= 30` LOC fix, `0` choices.
  - **Exclusions & Escape:** Ambiguity/user choices, feature/plan asks, auth, billing, DB/API, multi-module, non-code, or `investigate` MUST open Express/Deep (stop & escalate mid-edit).
- **L1 Express (`quick`, >2f/>30L):** `quick_analyze` (`>=2` gaps -> `full`) -> `# QUICK` -> `[chat approve]` -> implement -> QC -> report.
- **L2-L3 Deep (`full`):** `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.
- **Two-Hat & Domains:** `CONSULT` (3-bucket pitch) in `analyze`/feature asks/`/plan` (not `L0`); `TDQ:GON` in `plan`/`implement`; adaptive QC (`CODE` vs `QC-*`). Role/`--persona` latches pack, else `tdq domains route` (12 packs)/council. `tdq memory`: `0 B` idle, lazy on `init`/`analyze` (`Prompt > kien-truc > Memory`).
- **RIGHT:** `"ssh status"`/`"8L typo"` -> `L0`; `"act as quant"` -> `finance-quant`. **WRONG:** `"improve auth"` -> `L0`, or pitch on `"git push"`.

## 2. Core Invariants
1. Never self-invoke `/plan`; on `/plan`, consult first. Never call `ask_question` (blocked by `PreToolUse`); run `analyze` (pure Markdown tables, `0` widgets), `/tdq-setup`, & gates in plain chat & STOP. Run `implement`/`qc` E2E 1-turn; pause only via `pause --loai`.
2. Mutate state/memory ONLY via `tdq state`/`tdq memory`; never edit `state.json`, `STATE.md`, `.tdq-runtime/**`, `memory/*.json`.
3. Never `--force` push, AI branches (`claude/gemini/antigravity/codex`), or `Co-Authored-By:`.
4. Clean code (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0`, `red->green` tests, Clean Arch).
5. **Research anytime (`analyze`/`spec`/`plan`):** `LSP -> Grep -> Graphify` + MCP (`tdq mcp approve`); run `tdq skill --match` first.
6. Parallel writers: `Workspace: branch` (not `share`). Chat/Zone-1 stay plain (BLUF, Before->After, Mermaid, 3-5 expand topics, `tdq doc url` + `file://`; `0` emojis).
