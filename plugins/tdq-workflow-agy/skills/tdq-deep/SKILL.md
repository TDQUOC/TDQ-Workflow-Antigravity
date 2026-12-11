---
name: tdq-deep
description: Orchestrate TDQ Express/Deep requests across 12 expert packs, custom-persona, Two-Hat discovery, lazy memory, and E2E execution.
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Route (2-Axis), Memory & Pause
- Check `tdq state next` first (fallback: `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/<script>.py"`). On drift (`D1`), follow recovery in `references/governance-addons.md`.
- Open when `> 2` files / `> 30` LOC or excluded/non-code domain: route Axis-2 via `tdq domains route --prompt "<ask>" [--explicit <id>] [--persona "<role>"] --json` across 12 packs (or `tdq domains synthesize --role "<role>"` for `custom-persona`; `references/expert-personas.md`), then run `tdq state init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> [--domain <id>] [--persona <role>] --lang <vi|en>`. Open branch and run `tdq state set phase=analyze` (`quick_analyze` on `quick`).
- **Lazy Working Memory (`tdq memory`):** Keep `0 B` idle. Load `[TDQ:MEM]` (`<= 400` chars) on `init`/`analyze` via `tdq memory show --digest`; enforce `Prompt > kien-truc > Spec > project-memory > user-profile`. Never hand-edit `memory/*.json`.
- Pause ONLY via `tdq state pause --loai <kind> --ly-do "<why>"` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`); resume via `tdq state resume`.

## 2. Two-Hat Discovery (`TDQ:CONSULT`), Research & Interview
- **Survey (`references/analyze-research.md`):** Read prompt and `docs/kien-truc.md`, run `tdq skill --match "<task>" --files <paths> --json`, and search `LSP -> Grep -> Graphify`. Offload `tdq-explorer` / `tavily-primary` / `search_web` / `chrome-devtools` notes to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- **Step B3 (`references/product-discovery.md`):** Under `TDQ:CONSULT`, run silent `B3` discovery (`L0..L3` depth, 5 Software Archetypes `A1..A5`, Story Map + Blueprint + Breadboard, SVPG 4 Risks, 3-Bucket Pitch) after `B0`/`B1` and before clarifying questions on `L2`/`L3` (inline `L1` check on `quick`; skip `L0`).
- **Interview & `muc_qc` (`references/interview.md`):** Collapse active persona probes, Bucket 2 recommendations, `muc_qc` (`lite|full|ultra`, never `off`), and Swarm opt-in into `1-2` `ask_question` rounds until `0` open ambiguities remain. Set `tdq state set muc_qc=<level>`, write Brief (`### B3`, `## Hỏi đáp` <!-- i18n-allow -->), and set `brief_file`.
- **Opt-In Antigravity Swarm (`references/swarm-orchestration.md`):** On `full` lane only (skip `quick`; never Fast Path `<= 2` files / `<= 30` LOC), when `swarm.ask_on_open` is enabled and `/swarm` is inactive, include opt-in in the first `ask_question`; follow `references/swarm-orchestration.md` (and `<= 4`-seat Council if multi-lens) if accepted, otherwise never call `swarm` tools.
- **Express (`quick`), Build & Investigate:** On `quick`, draft brief + `<= 60`-line `# QUICK` plan, run `tdq doc url`, post summary per `../tdq-qc-report/references/presentation-standards.md`, STOP, then `tdq state approve quick --by "<choice>"`. On `full` `build`, run `set phase=spec` -> `tdq-spec`. On `investigate`, non-code scripts run inside `docs/tdq/artifacts/<slug>/` (`src/` locked until `tdq state escalate-to-build --by "<user words>"`, preserving `active_persona`/`secondary_lenses`).

## 3. Lean Execution (`TDQ:GON`) & Closing (`references/build-quality.md`)
- **Mode settlement:** Run `tdq state approve plan --by "<choice>"` (`--mode <main|subagent>`, `--exclude-op <csv>`, `--no-preapprove`). If omitted across flags, state, and Plan `Mode thực thi:`, state enters `phase="mode"`: run `tdq state modes`, ask in plain chat, STOP, then re-run `approve plan --mode <mode>` (never call `set phase=implement` manually). <!-- i18n-allow -->
- **One-Turn E2E:** Run `implement` (`TDQ:GON` ladder, Anti-Batch TDD, `<= 50` LOC/fn, `tdq test vung-cham`) -> `qc` (`<= 3` rounds) -> `report` continuously. Run `tdq state lech add` on unreachable metrics, resolve worker `STATUS: blocked`, and run `tdq state reset-breaker` after root fixes.
- **Subagent & Finish:** Run `tdq team` (`assign`, `audit`, `wave`, `open`, `packet` with `Workspace: branch` for writers, `no_worktree + evidence` for read-only investigation shards), `tdq team check` -> `merge`, and `tdq team sweep --clean` before `phase=qc`. `tdq finish` auto-harvests settled decisions only on `--phase report|idle`; verify clean tree.
- Status: `tdq timing status` (`tdq timing show` full). See `references/governance-addons.md` for recovery/add-ons.

Done when: active phase deliverables are verified on disk and `tdq finish` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
