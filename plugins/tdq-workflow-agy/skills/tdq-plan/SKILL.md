---
name: tdq-plan
description: Ground and convert an approved TDQ spec into a verified checkbox plan with wave benchmark, then present in plain chat for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. **Ground Before Drafting & Research Anytime:**
   - Read approved Spec (`§2b`, `§3b`, `§3c`, `§5`, `§6`). Run `LSP` `find_references` (plus `Grep` / `Graphify`) on every target symbol before listing `Chạm:` <!-- i18n-allow --> paths (never guess symbols or call-sites).
   - Use `tavily-primary` / `search_web` / official docs (or read-only `tdq-explorer`) for unfamiliar external APIs. If a new ambiguity surfaces, disambiguate via `ask_question` and update Brief/Spec before presenting.
2. **Two-Pass Draft** `docs/tdq/plan/<slug>.md` via [plan-template.md](references/plan-template.md):
   - **Pass 1:** Draft `> **Tóm tắt dễ hiểu:**` <!-- i18n-allow -->, `## Phân bổ Model & Effort` <!-- i18n-allow -->, Before vs After table, `Ownership Map`, and task DAG (`Chạm:`/`Cần:`/`Test:`, `(eNm)`, split `> 300` LOC). Run `tdq plan --files <targets> --from-spec <spec>` and `tdq plan --emit-cards --files <targets> --from-spec <spec>` to extract real AST/spec anchors.
   - **Pass 2:** Populate tasks (`<= 30` lines/task, cap `35`, EARS, real assertions, `Dùng:` <!-- i18n-allow --> contracts, `## Cụm song song` <!-- i18n-allow -->, `## Luật file nóng` <!-- i18n-allow -->, verbatim `- [ ] Q1..Qn`). Use `[~]` in-progress, `[>]` dispatched, `[x]` done.
   - **Swarm opt-in:** When Swarm is opted-in or `/swarm` is active, populate `## Phân bổ Model & Effort` <!-- i18n-allow --> from `tdq config show --json` `swarm.role_models` (`Hydrogen` workers, `inherit` planner/QC) and still settle execution via `--mode subagent` (state schema v6) while orchestrating per [swarm-orchestration.md](../tdq-deep/references/swarm-orchestration.md).
   - **Protected Operations:** Declare needed closed keys (`git:worktree-clean`, `git:worktree-reset`, `mcp:<server>`) in `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations` for English plans; never wildcards `*` or Tier-1 ops).
3. **Verify & 5-Question Semantic Self-Review:**
   - Run `tdq plan --verify-plan <plan> --from-spec <spec>`, `tdq plan --check-wave <plan>`, `tdq lint <plan>`, and `tdq lint --pair <spec> <plan>` (`exit 0`).
   - Confirm 5 **Semantic Self-Review** checks PASS: (1) Isolation (self-contained cards), (2) Contracts (`Ownership Map` + `Consumes`/`Produces`), (3) DAG & Waves (acyclic `Cần:` <!-- i18n-allow -->, disjoint same-wave files), (4) Oracles (`Test:` rejects dummy stubs), (5) Shape & Budget (`<= 30` lines/task, 0 placeholders).
4. **Size Mode & Register:**
   - Run `tdq state set plan_file=<plan>`.
   - Run `tdq team assign`, `tdq team wave`, and `tdq bench mo-phong --plan <plan> --thuc-do <json> --he-so-agent 1.5` (`subagent` when disjoint parallel waves win on measured `T_team` vs `T_main`; else `main`).
5. **Compute URLs & Finish Phase:**
   - Run `tdq doc url <plan> <spec>` and `tdq finish --files <plan> --log "Completed plan" --phase plan`.
6. **Present in Plain Chat (Approval Gate):**
   - Auto-transform the plan into a plain-language chat presentation per `../tdq-qc-report/references/presentation-standards.md` (BLUF opening, Mermaid wave diagram, phased summary, `subagent` vs `main` recommendation, and 3–5 numbered expansion topics right above links). Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question` at this gate).
   - When `## Quyền lệnh bảo vệ` <!-- i18n-allow --> is present, summarize the requested ops and invite the user to review or exclude any via `--exclude-op <csv>` or `--no-preapprove` in their chat reply.
7. **Mode Settlement & One-Turn Handoff to `tdq-deep`:**
   - If the user's reply specifies a mode, run `tdq state approve plan --by "<choice>" --mode <main|subagent>` (pass `--exclude-op <csv>` or `--no-preapprove` if requested) and invoke `tdq-deep` immediately in the same turn to run `implement -> qc -> report` E2E.
   - If the user omits a mode, `approve plan --by "<choice>"` enters `phase="mode"`: run `tdq state modes --json`, present selectable modes (`chon_duoc: true`) in plain chat, STOP, then run `approve plan --mode <mode> --by "<choice>"` and invoke `tdq-deep` (never call `set phase=implement`).

Done when: `docs/tdq/plan/<slug>.md` passes `--verify-plan`, `--check-wave`, `tdq lint`, `--pair`, and 5-Question Self-Review.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat, settle mode if needed, then run `tdq-deep`.
