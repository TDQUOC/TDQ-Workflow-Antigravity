---
name: tdq-deep
description: Orchestrate TDQ Express/Deep Path tasks (analyze, research, interview, build, investigate, status) for >2 files or excluded domains.
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Resume, or Pause Request
- Check `tdq state next` first (fallback: `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/<script>.py"`). On drift (`D1`), follow recovery in `references/governance-addons.md`.
- Open when `> 2` files / `> 30` LOC or excluded domain: `tdq state init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`. Create the request branch, then run `tdq state set phase=analyze` (`quick_analyze` on `quick`).
- Pause ONLY via `tdq state pause --loai <kind> --ly-do "<why>"` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`); resume via `tdq state resume`.

## 2. Analyze, Research Anytime & Interview
- **Survey (`references/analyze-research.md`):** Read prompt and `docs/kien-truc.md`, run `tdq skill --match "<task>" --files <paths> --json`, and search in order `LSP -> Grep -> Graphify`. Offload `tdq-explorer` / `tavily-primary` / `search_web` / `chrome-devtools` findings to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- **Interview & `muc_qc` (`references/interview.md`):** Collapse Tier-1 scope, 7-axis unknowns, `muc_qc` (`lite|full|ultra`, never `off`), and Swarm opt-in into `ask_question` rounds until `0` open ambiguities remain. Set `tdq state set muc_qc=<level>`, write 3-section `docs/tdq/brief/<slug>.md`, and set `brief_file`.
- **Opt-In Antigravity Swarm (`references/swarm-orchestration.md`):** On `full` lane only (skip `quick`; never Fast Path `<= 2` files / `<= 30` LOC), when `swarm.ask_on_open` is enabled and `/swarm` is inactive, include opt-in in the first `ask_question`; follow `references/swarm-orchestration.md` if accepted, otherwise never call `swarm` tools.
- **Express (`quick`):** Write brief + `<= 60`-line `# QUICK` mini-plan, run `tdq doc url`, present plain-language summary per `../tdq-qc-report/references/presentation-standards.md` + side-by-side links, and STOP (never call `ask_question` for approval). Reply triggers `tdq state approve quick --by "<choice>"` (lightweight `R14`, no `--type flow`) -> `implement -> qc -> report`.
- **Full (`build`) / Investigate:** On `build`, run `tdq state set phase=spec` and invoke `tdq-spec`. On `investigate`, fan out `tdq-explorer` (`tdq team evidence add|merge`), present findings per `../tdq-qc-report/references/presentation-standards.md`, and run `tdq state escalate-to-build --by "<user words>"` before editing source.

## 3. Build Execution & Team Coordination (`references/build-quality.md`)
- **Mode settlement:** Run `tdq state approve plan --by "<choice>"` (`--mode <main|subagent>`, `--exclude-op <csv>`, `--no-preapprove`). If mode is omitted across flags, state, and Plan `Mode thực thi:`, state enters `phase="mode"`: run `tdq state modes`, ask in plain chat, STOP, then re-run `approve plan --mode <mode>` (never call `set phase=implement` manually). <!-- i18n-allow -->
- **One-Turn E2E:** Run `implement` (`TDQ:GON` ladder, Anti-Batch TDD, `<= 50` LOC/fn, `tdq test vung-cham`) -> `qc` (`<= 3` rounds) -> `report` continuously. Run `tdq state lech add` on unreachable `§6` metrics, resolve worker `STATUS: blocked` directly, and run `tdq state reset-breaker` only after fixing a P0 breaker root cause.
- **Subagent & Cleanup:** Run `tdq team` (`assign`, `audit`, `wave`, `open`, `packet` with `Workspace: branch`), `tdq team check` -> `merge`, and `tdq team sweep --clean` (`--force-clean` if needed) before `set phase=qc`. See `references/governance-addons.md` for optional add-ons.

## 4. Status & Closing
- Status: `tdq timing status` · Full table: `tdq timing show`.
- Done when: active phase deliverables are verified on disk and `tdq finish` succeeded.
- Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
