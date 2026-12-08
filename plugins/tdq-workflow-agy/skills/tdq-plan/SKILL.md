---
name: tdq-plan
description: Ground and convert an approved TDQ spec into a verified checkbox plan with wave benchmark, then present in plain chat for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. **Ground Before Drafting & Research Anytime:**
   - Read approved Spec (`§2b`, `§3b`, `§3c`, `§5`, `§6`). Run `LSP` `find_references` (plus `Grep` / `Graphify`) on every target symbol before listing `Chạm:` <!-- i18n-allow --> paths (never guess symbols or call-sites).
   - Use `tavily-primary` / `search_web` / official docs (or read-only `tdq-explorer`) for unfamiliar external APIs. Disambiguate new product unknowns via `ask_question` and update Brief/Spec before presenting.
2. **Two-Pass Draft** `docs/tdq/plan/<slug>.md` via [plan-template.md](references/plan-template.md):
   - **Pass 1:** Draft `> **Tóm tắt dễ hiểu:**` <!-- i18n-allow -->, `Mode thực thi:` (`main|subagent`) <!-- i18n-allow -->, `## Phân bổ Model & Effort` <!-- i18n-allow -->, concise Before vs After, `Ownership Map`, and task DAG (`Chạm:`/`Cần:`/`Test:`, `(eNm)`, split `> 300` LOC). Run `tdq plan --emit-cards --summary --files <targets> --from-spec <spec>` to extract compact AST/spec anchors.
   - **Pass 2:** Populate tasks (`<= 30` lines/task, cap `35`, EARS, real `Test:` assertions, `Interface:` / `Giao tiếp:` <!-- i18n-allow -->, `Dùng:` <!-- i18n-allow --> contracts, `## Cụm song song` <!-- i18n-allow -->, `## Luật file nóng` <!-- i18n-allow -->, verbatim `- [ ] Q1..Qn`). Use `[~]` in-progress, `[>]` dispatched, `[x]` done.
   - **Swarm opt-in:** When Swarm is opted-in or `/swarm` is active, populate `## Phân bổ Model & Effort` <!-- i18n-allow --> from `tdq config show --json` `swarm.role_models` (`Hydrogen` workers, `inherit` planner/QC) and settle execution via `--mode subagent` while orchestrating per [swarm-orchestration.md](../tdq-deep/references/swarm-orchestration.md).
   - **Protected Operations:** Declare needed closed keys (`git:worktree-clean`, `git:worktree-reset`, `mcp:<server>`) in `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations` for English plans; never wildcards `*` or Tier-1 ops).
3. **Verify & 5-Question Semantic Self-Review:**
   - Run `tdq plan --check-all <plan> --from-spec <spec>` (runs `--verify-plan` + `--check-wave` + `lint --pair` in one command) and `tdq lint <plan>` (`exit 0`).
   - Confirm 5 **Semantic Self-Review** checks PASS: (1) Isolation (self-contained cards), (2) Contracts (`Ownership Map` + `Consumes`/`Produces`), (3) DAG & Waves (acyclic `Cần:` <!-- i18n-allow -->, disjoint same-wave files), (4) Oracles (real `Test:`, zero dummy stubs), (5) Shape & Budget (`<= 30` lines/task, 0 placeholders).
4. **Register & Size Mode (`subagent` Only When Needed):**
   - Run `tdq state set plan_file=<plan>`.
   - When `Mode thực thi:` is `subagent` (or when `main` vs `subagent` is genuinely ambiguous), run `tdq team assign`, `tdq team wave`, and `tdq bench mo-phong --plan <plan> --thuc-do <json> --he-so-agent 1.5` (`subagent` wins on measured `T_team` vs `T_main`). Defer `tdq team assign`/`wave` on clear `main` plans. <!-- i18n-allow -->
5. **Compute URLs & Finish Phase:**
   - Run `tdq finish --files <plan> --log "Completed plan" --phase plan --urls` (skips full-repo Archify scan for doc-only `--phase plan` and prints paired URLs; run `tdq doc url <plan> <spec>` if needed).
6. **Present in Plain Chat (Approval Gate):**
   - Auto-transform the plan into a plain-language chat presentation per `../tdq-qc-report/references/presentation-standards.md` (BLUF opening, Mermaid wave diagram, phased summary, recommended execution mode, and 3–5 numbered expansion topics above links). Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side, then STOP (never call `ask_question` at this gate).
   - When `## Quyền lệnh bảo vệ` <!-- i18n-allow --> is present, summarize requested ops and invite `--exclude-op <csv>` or `--no-preapprove` in chat.
7. **Mode Settlement & One-Turn Handoff to `tdq-deep`:**
   - Run `tdq state approve plan --by "<choice>"` (append `--mode <main|subagent>`, `--exclude-op <csv>`, or `--no-preapprove` if specified). When `--mode` is omitted, `approve plan` defaults to the Plan's `Mode thực thi:` and enters `implement` directly; invoke `tdq-deep` in the same turn for E2E execution. <!-- i18n-allow -->
   - Only if `Mode thực thi:` and `--mode` are both omitted does state enter `phase="mode"`: run `tdq state modes --json`, present selectable modes in plain chat, STOP, then re-run `approve plan --mode <mode> --by "<choice>"` (never call `set phase=implement`). <!-- i18n-allow -->

Done when: `docs/tdq/plan/<slug>.md` passes `--check-all`, `tdq lint`, and 5-Question Self-Review.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat, then run `tdq-deep`.
