---
name: tdq-deep
description: Orchestrate TDQ Express/Deep Path tasks (analyze, build, investigate, status, auto-skill matching) for >2 files or excluded domains.
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Resume, or Pause Request
- CLI fallback: prefer `tdq <group> ...` on `PATH`; if `tdq` is unavailable, substitute `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/<script>.py"` (`${PLUGIN_ROOT}` is `~/.gemini/config/plugins/tdq-workflow-agy` or `plugins/tdq-workflow-agy`).
- Check active state first: `tdq state next`.
- Open a new request when scope exceeds `<= 2` files / `<= 30` LOC or enters an excluded domain:
  `tdq state init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`
- Open the request branch from base (`dev` if present), record `loai_request`, `nhanh_goc`, `nhanh_request`, `muc_qc` (`lite|full|ultra`), and write `docs/tdq/brief/<slug>.md`.
- Pause cleanly (`pause --loai <mat-truy-cap|pha-huy|dau-vao-user|tran-qc> --ly-do "<why>"`) and resume (`resume`).

## 2. Analyze, Auto-Skill & Investigate Mode
- Run `tdq skill --match "<task>" --files <paths> --json` at task start to discover and read relevant built-in or plugin `SKILL.md` guides.
- Triangulate code via `LSP` (`start_lsp` / `find_symbol` / `find_references`) -> `Grep` -> `Graphify`.
- Resolve real scope/design ambiguities via `ask_question` (recommended option first). Never switch into harness `/plan` mode.
- **Express (`quick`):** Write brief + mini-plan, then run `tdq doc url` for live links. Present a User-First natural summary + Mermaid flow + side-by-side `file:///` and Tailscale/LAN URLs in a plain chat turn and STOP (never call `ask_question`). On reply, run `tdq state approve quick --by "<choice>"` -> implement -> QC -> report.
- **Full (`build`):** Transition `tdq state set phase=spec` and invoke `tdq-spec`.
- **Investigate (`--kind investigate`):** Fan out parallel `tdq-explorer` subagents (`evidence` shards under `docs/tdq/artifacts/<slug>/`); waives spec `§2b` and Archify BA preview.

## 3. Build Execution & Multi-Agent Coordination
- Record plan approval (`approve plan --by "<choice>" --mode <main|subagent>`) and run `set phase=implement`.
- Execute phases in order: mark `[~]` (or `[>]` when dispatched to subagent), write failing real test (`red`), implement (`<= 50` LOC/fn, `TDQ_LOG=0` toggle), verify green, and tick `[x]` immediately.
- **Subagent mode (`tdq team`):** Inspect `assign`, `audit`, `wave`; open isolated task branches (`Workspace: branch`, never `share`) via `open`, then `merge` and `clean`.
- **Threshold deviation:** Record unavoidable DoD deviations with `tdq state lech add --q Qn --nguong "..." --do "..." --chon "..." --ly-do "..."`.
- **Master Registry gate:** Requests adding or modifying core architecture, CLI, hooks, rules, skills, or workflow stages MUST update `docs/tdq/models/registry/`, run `tdq archify sync-master`, and verify `tdq archify status` reports `status=current` with `coverage_gaps=[]` and `spine_errors=[]` before `qc -> report -> idle`.
- When all tasks pass, transition `set phase=qc` and invoke `tdq-qc-report`.

## 4. Status & Timing
- Status check: `tdq timing status` · Full table: `tdq timing show`.

Done when: active phase deliverables are verified on disk and `tdq finish` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
