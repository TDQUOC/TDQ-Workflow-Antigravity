---
name: tdq-deep
description: Open, resume, or run a TDQ Express/Deep Path request (analyze, build, status, lean audit).
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Resume, or Pause Request
- Check active state first: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" next` (Unix: `python3 -X utf8 ...`).
- Open a new request when scope exceeds `<= 2` files / `<= 30` LOC or enters an excluded domain:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`
- Open the request branch from the base branch (`dev` if present), record `loai_request`, `nhanh_goc`, `nhanh_request`, `muc_qc` (`lite|full|ultra`), and write `docs/tdq/brief/<slug>.md`.
- Pause cleanly when blocked:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" pause --loai <mat-truy-cap|pha-huy|dau-vao-user|tran-qc> --ly-do "<why>"`
- Resume a paused request cleanly: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" resume`.

## 2. Analyze, Interview & Investigate Mode
- Triangulate code with LSP (`start_lsp` / `find_symbol` / `find_references`) -> Grep -> Graphify.
- Resolve real ambiguities via `ask_question` (recommended option first). Never switch into harness `/plan` mode.
- **Express (`quick`):** Write brief + mini-plan -> open `ask_question` -> `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" approve quick --by "<choice>"` -> implement -> QC -> report.
- **Full (`build`):** Transition `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=spec` and invoke `tdq-spec`.
- **Investigate (`--kind investigate`):** Fan out independent code reads across parallel `tdq-explorer` subagents (Shard+Merge) and manage evidence shards under `docs/tdq/artifacts/<slug>/`:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" evidence <subcommand>`
  - `Work kind: investigate` waives spec `§2b` and Archify BA preview.

## 3. Build Execution & Multi-Agent Coordination
- Record plan approval:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" approve plan --by "<choice>" --mode <main|subagent>`
- Transition `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=implement`.
- Execute phases in dependency order: mark `[~]`, write failing real test (`red`), implement cleanly (`<= 50` LOC/fn, `TDQ_LOG=0` toggle), verify green, and tick `[x]` immediately.
- **Subagent mode (`tdq_team.py`):** Coordinate waves using `tdq_team.py`:
  - Assign map and audit: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" assign` and `audit`
  - Inspect ready wave: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" wave`
  - Open isolated task branch/worktree (`Workspace: branch`, never `share`): `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" open`
  - Merge verified work and clean up: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" merge` and `clean`
- **Scope or threshold deviation:** Record unavoidable DoD deviations before changing out-of-plan work:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" lech add --q Qn --nguong "<threshold>" --do "<measured>" --chon "<choice>" --ly-do "<why>"`
- When all tasks pass, transition `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=qc` and invoke `tdq-qc-report`.

## 4. Status & Timing
- Status check: `py -3 -X utf8 ${PLUGIN_ROOT}/scripts/tdq_timing.py status`
- Full request timing table: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_timing.py" show`

Done when: active phase deliverables are verified on disk and `tdq_finish.py` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
