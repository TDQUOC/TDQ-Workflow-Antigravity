# TDQ Workflow — AGY-Native v2.1.0

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Source of Truth: `skills/tdq-deep/references/soul.md`

## 1. Three Lanes (Pick Fast, Escalate Safely)
- **Zero-Ceremony Fast Path** (NO `tdq state init`, NO spec/plan):
  - Pure Q&A, code reading, explanations, status checks, or small edits `<= 2` files AND `<= 30` LOC diff.
  - **Exclusions (MUST escalate to Deep Path):** auth/security, payment/billing, DB schema/migration, public API contract, multi-module refactor, or formal investigation (`investigate`).
- **Express Lane** (`tdq state init <slug> quick`): bounded tasks > 2 files or > 30 LOC -> brief + mini-plan -> plain chat approval -> implement -> QC -> report.
- **Deep Path** (`tdq state init <slug> full` via `tdq-deep` skill): features, refactors, investigations, or excluded domains -> `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement (red->green) -> qc -> report`.

**Routing Examples**
- **RIGHT:** "Rename variable `cnt` to `count` in `util.py` (1 file, 6 LOC)" -> Fast Path direct edit + run test.
- **WRONG:** "Add OAuth JWT refresh + DB migration" -> Fast Path (excluded security/schema domain; MUST open Deep Path).

## 2. Six Core Invariants
1. Never switch into harness `/plan` mode. At approval gates (`quick`, `spec`, `plan`, `commit`), present structured summary + clickable links in a plain chat turn and STOP (never call `ask_question` for approval; reserve `ask_question` for short disambiguation/setup).
2. Mutate workflow state ONLY via `tdq state` (fallback: `scripts/tdq_state.py`); never hand-edit `state.json`, `STATE.md`, or `.tdq-runtime/**`.
3. Never force-push (`--force`), use AI branch prefixes (`claude`/`gemini`/`antigravity`/`codex`), or add `Co-Authored-By:` trailers.
4. Keep code clean (`<= 50` LOC/function, no swallowed errors, `TDQ_LOG=0` disables stderr logging, real `red->green` tests); preserve Clean Architecture layers.
5. Search order: LSP (`start_lsp`/`find_symbol`/`find_references`) -> Grep -> Graphify. Auto-check relevant skills via `tdq skill --match` before execution; use MCP tools first (`tdq mcp approve --server <name>`).
6. Concurrent writers MUST use `Workspace: branch` (never `share`). Keep chat & Zone-1 natural (Before -> After -> Result, Mermaid for flows, Tailscale/LAN URL beside `.html`/`.md`; symbols `➤ · — → – …` only, no emojis).
