---
name: tdq-deep
description: Orchestrate TDQ Express/Deep Path tasks (analyze, research, interview, build, investigate, status) for >2 files or excluded domains.
---

# TDQ Deep Path & Express Orchestrator

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow: canonical Soul line --> · Ref: `references/soul.md`

## 1. Open, Resume, or Pause Request
- CLI fallback: prefer `tdq <group> ...` on `PATH`; if unavailable, run `py -3 -B -X utf8 "${PLUGIN_ROOT}/scripts/<script>.py"`.
- Check state first: `tdq state next`. If state crashed or drifted (`D1`), follow recovery in `references/governance-addons.md` (`tdq_checkstatus.py report`) instead of `init`.
- Open a new request when scope exceeds `<= 2` files / `<= 30` LOC or enters an excluded domain:
  `tdq state init <YYYY-MM-DD-HHMM-slug> <full|quick> --kind <build|investigate> --lang <vi|en>`
- Open the request branch from base (`dev` if present), set `loai_request`, `nhanh_goc`, `nhanh_request`, and run `tdq state set phase=analyze` (`quick` resolves to `quick_analyze`; never stay `idle`).
- Pause ONLY for 4 closed `tdq state pause --loai <kind> --ly-do "<why>"` kinds, and resume via `tdq state resume`:
  - `mat-truy-cap`: lost access, network, permission, or broken tool with no safe workaround.
  - `pha-huy`: destructive or hard-to-undo action (data loss, DB schema, breaking public API, push/publish).
  - `dau-vao-user`: secret, credential, payment input, or adding/dropping a Spec `§2` deliverable.
  - `tran-qc`: QC fix loop exhausted 3 rounds (`QC3.x` failed).

## 2. Analyze, Research Anytime & Interview
- **Resource audit & survey (`references/analyze-research.md`):** Read prompt and `docs/kien-truc.md`. Run `tdq skill --match "<task>" --files <paths> --json` (B0). Triangulate via `Grep` / `LSP` / `Graphify` (3-Dimension Triangle).
- **Research anytime (`analyze`/`spec`/`plan`):** Launch read-only `tdq-explorer` subagents or use `tavily-primary` / `search_web` / `chrome-devtools` (`tdq devtool-mcp`). Offload findings to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- **Interview (`references/interview.md`):** Clarify Tier-1 scope, numeric context, Tier-2 7-axis details, and `muc_qc` (`lite|full|ultra`, never offer `off`) via 1+ `ask_question` rounds until 0 open ambiguities remain. Also disambiguate `quick` unknowns in `quick_analyze`.
- **Opt-In Antigravity Swarm (`references/swarm-orchestration.md`):** During initial interview clarification on `full`/`quick` (never Fast Path `<= 2` files / `<= 30` LOC), when `swarm.ask_on_open` (`tdq config show --json`) is enabled and `/swarm` is not already active, ask whether to enable Antigravity Swarm in the first `ask_question` round; follow `references/swarm-orchestration.md` if accepted, otherwise never call `swarm` tools.
- **Brief & Exit Gate (after survey + interview):** Record `tdq state set muc_qc=<lite|full|ultra>`, write 3-section `docs/tdq/brief/<slug>.md`, and run `tdq state set brief_file=docs/tdq/brief/<slug>.md`. Verify `0` open outcome-changing questions before advancing.
- **Express (`quick`):** Draft brief + `<= 40`-line mini-plan, run `tdq doc url`, follow `../tdq-qc-report/references/presentation-standards.md` to present a plain-language BLUF + Before->After summary + Mermaid + 3–5 numbered expansion topics + side-by-side `file:///` and HTTP links in plain chat, and STOP (never call `ask_question` for consent). On reply, run `tdq state approve quick --by "<choice>"` -> `implement -> qc -> report`.
- **Full (`build`):** Run `tdq state set phase=spec` and invoke `tdq-spec`.
- **Investigate (`--kind investigate`):** Fan out parallel `tdq-explorer` workers (`tdq team evidence add|merge` under `docs/tdq/artifacts/<slug>/`); waives Spec `§2b` and Archify preview. Deliver findings in plain language per `../tdq-qc-report/references/presentation-standards.md` (BLUF, 3–5 themes, numbered expansion footer). Run `tdq state escalate-to-build --by "<user words>"` before any source edit.

## 3. Build Execution & Team Coordination (`references/build-quality.md`)
- **Mode settlement:** Record plan consent via `tdq state approve plan --by "<choice>" --mode <main|subagent>` (append `--exclude-op <csv>` or `--no-preapprove` if requested). If `--mode` was omitted, state enters `phase="mode"`: run `tdq state modes`, present selectable modes in plain chat, STOP, then re-run `approve plan --mode <mode> --by "<choice>"` (do NOT call `set phase=implement` manually).
- **One-Turn E2E `implement -> qc -> report`:** Declare needed `git:worktree-clean`, `git:worktree-reset`, or `mcp:<server>` keys upfront in the Plan for uninterrupted execution across `implement` and `qc` (auto-expires at `report`). Once in `implement`, run all tasks, `qc` (`<= 3` fix rounds), and `report` continuously in one turn; never stop midway or call `ask_question` except for the 4 `pause --loai` kinds above.
- **Quality & TDD:** Climb `TDQ:GON` 7-rung ladder + 5 SOLID checks; keep functions `<= 50` LOC (`cyc <= 10`, `cog <= 15`); use Anti-Batch TDD (`[~]` -> red -> edit -> green -> `[x]`) and `tdq test vung-cham` per task.
- **Blockers, slips & breaker:** Apply `§6` fallback and `tdq state lech add` on unreachable metrics. Resolve technical blockers or `tdq-implementer` `STATUS: blocked` directly (diagnose, adjust touched paths or contracts, escalate model, or finish inline). Run `tdq state reset-breaker` only after fixing a P0 breaker root cause.
- **Subagent mode (`tdq team`):** Run `assign`, `audit`, `wave`, `open`, `packet` (`Workspace: branch`, never `share`). Run `tdq team check <branch>` before `merge`, then `tdq team sweep --clean` (add `--force-clean` if ignored artifacts block cleanup; prefer it over hand-written `git clean -fdx` shell loops) before `set phase=qc` and `tdq-qc-report`.
- **Add-ons (`references/governance-addons.md`):** Optional `tdq-lean`, `knowledge-template`, `eval-enable`, `tdq domains`, and AGY 2.0 model/effort ladder.

## 4. Status & Timing
- Status check: `tdq timing status` · Full table: `tdq timing show`.

Done when: active phase deliverables are verified on disk and `tdq finish` succeeded.
Next step: invoke `tdq-spec`, `tdq-plan`, or `tdq-qc-report` matching the current phase.
