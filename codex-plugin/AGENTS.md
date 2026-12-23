# TDQ-JARVIS — OpenAI Codex CLI v2.11.0

> Soul: **quality > runtime > context cost** · Ref: `skills/tdq-deep/references/soul.md`

## 1. 2-Axis Dispatcher & Lanes
- **L0 Fast Path:** Ops, Q&A, or `<= 2` files / `<= 30` LOC fix with `0` design choices.
  - Escalate ambiguity, auth, billing, DB/API, multi-module, non-code, or `investigate` to Express/Deep.
- **L1 Express (`quick`):** `quick_analyze` (`>= 2` gaps -> `full`) -> `# QUICK` -> chat approve -> implement -> QC -> report.
- **L2-L3 Deep (`full`):** `analyze -> spec -> approve -> plan -> approve -> implement -> qc -> report`.

## 2. Core Invariants
1. Run `analyze` interviews and approval gates as plain Markdown tables and STOP for user review.
2. Mutate state/memory ONLY via `tdq state` / `tdq memory`; never edit `docs/tdq/state.json`, `STATE.md`, or `memory/*.json`.
3. `apply_patch` and `shell` calls pass `PreToolUse` safety guards (`--host codex`); never bypass READONLY/STATE/APPROVE gates.
4. Never `--force` push, AI branches (`claude/gemini/antigravity/codex`), or `Co-Authored-By:` trailers.
5. Clean code (`<= 50` LOC/fn, fail closed, `TDQ_LOG=0`, red->green tests) & LSP -> Grep -> Graphify search.
6. Use `codex-agents/*.toml` profiles (`tdq-reviewer` runs under `sandbox_mode = "read-only"`).
