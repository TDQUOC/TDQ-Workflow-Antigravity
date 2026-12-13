# TDQ-JARVIS — AGY v2.6.0

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow --> · Ref: `skills/tdq-deep/references/soul.md`

## 1. 2-Axis Dispatcher & Lanes
- **L0 Fast Path (0ms, NO `tdq state init`/pitch):** Ops/CLI, Q&A, or clear `<= 2` files / `<= 30` LOC fix with 0 choices.
  - **Exclusions & Escape:** Ambiguity/user choices, feature/plan ideas, auth, billing, DB schema, public API, multi-module, non-code domains, or `investigate` MUST open Express/Deep (stop & escalate mid-edit).
- **L1 Express (`quick`, >2 files/>30 LOC):** `quick_analyze` (upgrade `full` if >=2 gaps) -> mini-plan -> `[chat approve]` -> implement -> QC -> report.
- **L2-L3 Deep (`full`):** `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.
- **Two-Hat & Consulting:** `CONSULT` (3-bucket pitch) in `analyze`/plain-chat feature asks/`/plan` (never `L0`); `TDQ:GON` in `plan`/`implement`; adaptive QC (`CODE` vs `DATA/RES/DES/SEC/ARCH/AIML/QUANT/IOT`). Role/`--persona` latches pack or `custom-persona`; else `tdq domains route` (12 packs) or council. `tdq memory` loads lazily on `init`/`analyze` (`Prompt > kien-truc > Memory`, `0 B` idle).
- **RIGHT:** `"ssh status"` / `"8L typo"` -> `L0`; `"act as quant"` -> `finance-quant` + `QC-QUANT`. **WRONG:** `"improve auth"` -> `L0`, or pitch on `"git push"`.

## 2. Core Invariants
1. Never self-invoke `/plan`; on user `/plan`, consult first. Never call `ask_question` (blocked by `PreToolUse`); run `analyze` interviews (`tdq-deep/SKILL.md` Widget+Markdown), `/tdq-setup`, and `quick`/`spec`/`plan`/`commit` gates in plain chat & STOP. Run `implement`/`qc` E2E 1-turn; pause only via 4 `pause --loai` kinds.
2. Mutate state/memory ONLY via `tdq state`/`tdq memory` (`scripts/tdq_state.py`); never edit `state.json`, `STATE.md`, `.tdq-runtime/**`, `memory/*.json`.
3. Never `--force` push, AI branches (`claude`/`gemini`/`antigravity`/`codex`), or `Co-Authored-By:`.
4. Clean code (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0`, real `red->green` tests); keep Clean Architecture.
5. **Research anytime (`analyze`/`spec`/`plan`):** `LSP -> Grep -> Graphify` + MCP (`tdq mcp approve --server <name>`); run `tdq skill --match` first.
6. Concurrent writers use `Workspace: branch` (never `share`). Chat & Zone-1 stay plain (BLUF, Before->After, Mermaid, 3-5 numbered expand topics, Tailscale/LAN URL beside `.html`/`.md`; `➤ · — → – …`, 0 emojis).
