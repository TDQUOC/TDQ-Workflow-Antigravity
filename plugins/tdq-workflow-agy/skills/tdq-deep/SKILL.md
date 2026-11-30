---
name: tdq-deep
description: Orchestrate TDQ Express/Deep Path tasks (analyze, build, investigate, status, auto-skill matching) for >2 files or excluded domains.
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Resume, or Pause Request
- Convention: when `${PLUGIN_ROOT}` is unset in direct commands, substitute `~/.gemini/config/plugins/tdq-workflow-agy` (installed) or `plugins/tdq-workflow-agy` (repo root).
- Check active state first: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" next` (Unix: `python3 -X utf8 ...`).
- Open a new request when scope exceeds `<= 2` files / `<= 30` LOC or enters an excluded domain:
  `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`
- Open the request branch from base (`dev` if present), record `loai_request`, `nhanh_goc`, `nhanh_request`, `muc_qc` (`lite|full|ultra`), and write `docs/tdq/brief/<slug>.md`.
- Pause cleanly (`pause --loai <mat-truy-cap|pha-huy|dau-vao-user|tran-qc> --ly-do "<why>"`) and resume (`resume`).

## 2. Analyze, Auto-Skill & Investigate Mode
- Run `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/skill_inventory.py" --match "<task>" --files <paths> --json` at task start to discover and read relevant built-in or plugin `SKILL.md` guides.
- Triangulate code via `LSP` (`start_lsp` / `find_symbol` / `find_references`) -> `Grep` -> `Graphify`.
- Resolve real scope/design ambiguities via `ask_question` (recommended option first). Never switch into harness `/plan` mode.
- **Express (`quick`):** Write brief + mini-plan, then run `tdq_doc_server.py url` for live links. Present a User-First natural summary + Mermaid flow + side-by-side `file:///` and Tailscale/LAN URLs in a plain chat turn and STOP (never call `ask_question`). On reply, run `tdq_state.py approve quick --by "<choice>"` -> implement -> QC -> report.
- **Full (`build`):** Transition `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=spec` and invoke `tdq-spec`.
- **Investigate (`--kind investigate`):** Fan out parallel `tdq-explorer` subagents (`evidence` shards under `docs/tdq/artifacts/<slug>/`); waives spec `§2b` and Archify BA preview.

## 3. Build Execution & Multi-Agent Coordination
- Record plan approval (`approve plan --by "<choice>" --mode <main|subagent>`) and run `set phase=implement`.
- Execute phases in order: mark `[~]` (or `[>]` when dispatched to subagent), write failing real test (`red`), implement (`<= 50` LOC/fn, `TDQ_LOG=0` toggle), verify green, and tick `[x]` immediately.
- **Subagent mode (`tdq_team.py`):** Inspect `assign`, `audit`, `wave`; open isolated task branches (`Workspace: branch`, never `share`) via `open`, then `merge` and `clean`.
- **Threshold deviation:** Record unavoidable DoD deviations with `tdq_state.py lech add --q Qn --nguong "..." --do "..." --chon "..." --ly-do "..."`.
- When all tasks pass, transition `set phase=qc` and invoke `tdq-qc-report`.

## 4. Status & Timing
- Status check: `py -3 -X utf8 ${PLUGIN_ROOT}/scripts/tdq_timing.py status` · Full table: `tdq_timing.py show`.

Done when: active phase deliverables are verified on disk and `tdq_finish.py` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
