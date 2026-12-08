# TDQ Workflow — AGY-Native v2.4.0

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Source of Truth: `skills/tdq-deep/references/soul.md`

## 1. Three Lanes (Pick Fast, Escalate Safely)
- **Zero-Ceremony Fast Path** (NO `tdq state init`, NO spec/plan):
  - Clear prompt needing zero user decisions AND `<= 2` files, `<= 30` LOC diff (or pure Q&A/read/status).
  - **Exclusions & Escape:** Ambiguity/user choices, auth/security, billing, DB schema, public API, multi-module refactor, or `investigate` MUST open Express/Deep; if ambiguity or scope breaks mid-edit, stop and escalate.
- **Express Lane** (`tdq state init <slug> quick`): > 2 files or > 30 LOC -> `set phase=analyze` -> brief + mini-plan -> `[chat approve]` -> implement -> QC -> report.
- **Deep Path** (`tdq state init <slug> full` via `tdq-deep`): features, refactors, investigations, or excluded domains -> `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.

**Routing Examples**
- **RIGHT:** "Rename `cnt` to `count` in `util.py` (1 file, 6 LOC)" -> clear prompt, Fast Path edit + test.
- **WRONG:** "Improve auth UX" (ambiguous) or "Add OAuth JWT + DB migration" -> Fast Path (MUST open Deep Path).

## 2. Six Core Invariants
1. Never enter `/plan` mode. Use `ask_question` for 1+ clarifying interview rounds in `analyze` or when ambiguity appears. At `quick`/`spec`/`plan`/`commit` approval gates, post summary + links in plain chat and STOP (never call `ask_question` for approval). Run `implement`/`qc` E2E 1-turn; never call `ask_question` except 4 `pause --loai` kinds.
2. Mutate state ONLY via `tdq state` (fallback: `scripts/tdq_state.py`); never hand-edit `state.json`, `STATE.md`, or `.tdq-runtime/**`.
3. Never force-push (`--force`), use AI branch prefixes (`claude`/`gemini`/`antigravity`/`codex`), or add `Co-Authored-By:` trailers.
4. Keep code clean (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0` disables stderr log, real `red->green` tests); preserve Clean Architecture.
5. **Research anytime (`analyze`/`spec`/`plan`):** 3-tier code search (`LSP -> Grep -> Graphify`) + web/docs MCP (`tdq mcp approve --server <name>`). Run `tdq skill --match` before acting.
6. Concurrent writers MUST use `Workspace: branch` (never `share`). Keep chat & Zone-1 plain-language (BLUF, Before->After, Mermaid, 3-5 numbered expand topics, Tailscale/LAN URL beside `.html`/`.md`; `➤ · — → – …` only, no emojis).
