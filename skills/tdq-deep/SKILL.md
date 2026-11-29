---
name: tdq-deep
description: Open, resume, or run a TDQ Express/Deep Path request (analyze, build, status, lean audit).
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open or Resume Request
- Check existing state: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" next` (Unix: `python3 -X utf8 ...`).
- Open new request (when > 2 files, > 30 LOC, or excluded domain):
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`
- Open request branch from base branch (`dev` if present), record `loai_request`, `nhanh_goc`, `nhanh_request`, `muc_qc` (`lite|full|ultra`), and write `docs/tdq/brief/<slug>.md`.

## 2. Analyze & Interview
- Triangulate code with LSP (`start_lsp`/`find_symbol`/`find_references`) -> Grep -> Graphify.
- Resolve real ambiguities via `ask_question` (recommended option first). Never switch into harness `/plan` mode.
- Express (`quick`): write brief + mini-plan -> `ask_question` approve -> `tdq_state.py approve quick --by "<choice>"` -> implement -> QC -> report.
- Full (`full`): transition `tdq_state.py set phase=spec` and invoke `tdq-spec`.

## 3. Build Execution (One-Turn After Plan Approval)
- Record approval: `tdq_state.py approve plan --by "<choice>" --mode <main|subagent>` and `set phase=implement`.
- Execute phases in dependency order: mark `[~]`, write failing real test (`red`), implement cleanly (`<= 50` LOC/fn, `TDQ_LOG=0` toggle), verify green, tick `[x]` immediately.
- Concurrent code subagents MUST run with `Workspace: branch` (never `share`).
- When all tasks pass, transition `set phase=qc` and invoke `tdq-qc-report`.

Status check: `py -3 -X utf8 scripts/tdq_timing.py status`

Done when: active phase deliverables are verified on disk and `tdq_finish.py` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
