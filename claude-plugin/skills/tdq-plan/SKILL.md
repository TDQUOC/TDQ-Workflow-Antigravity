---
name: tdq-plan
description: Ground and convert an approved TDQ spec into a verified 1-1 §1c checkbox plan with wave benchmark for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. **Ground Before Drafting & Research Anytime:**
   - Read approved Spec (`§1c`, `§2b`, `§3b`, `§3c`, `§5`, `§6`). Run `LSP` `find_references` (plus `Grep` / `Graphify`) on target code symbols before listing `Chạm:` <!-- i18n-allow --> paths; never guess symbols or call-sites.
   - Use `tavily-primary` / `WebSearch` (or read-only `tdq-explorer`) for unfamiliar external APIs; disambiguate new product unknowns directly in plain chat (never call `blocking UI prompt widgets`) and update Brief/Spec before presenting.
2. **Two-Pass Draft** `docs/tdq/plan/<slug>.md` via [plan-template.md](references/plan-template.md):
   - **Pass 1:** Draft `> **Tóm tắt dễ hiểu:**` <!-- i18n-allow -->, pre-filled `Mode thực thi:` (`subagent` for `>= 2` parallelizable waves or active Swarm, else `main` — never leave `<main|subagent>`) <!-- i18n-allow -->, `## Phân bổ Model & Effort` <!-- i18n-allow -->, Before vs After, `Ownership Map`, and task DAG (`Chạm:`/`Cần:`/`Test:`, `(eNm)`). Run `tdq plan --emit-cards --summary --files <targets> --from-spec <spec>` to prefill `§1c#M1..Mn` hints.
   - **Pass 2:** Populate tasks (`<= 30` lines/task, cap `35`, EARS, real `Test:` assertions, `Interface:` / `Giao tiếp:` <!-- i18n-allow -->, `Dùng:` <!-- i18n-allow --> contracts, `## Cụm song song` <!-- i18n-allow -->, `## Luật file nóng` <!-- i18n-allow -->, `- [ ] Q1..Qn`). Ensure every Spec `§1c` `INCLUDED` row `M<k>` maps 1-to-1 to at least one Plan task `Req: §1c#M<k>` line (never cite phantom or `DEFERRED`/`N/A` IDs).
   - **Non-Coding & Investigate Tasks:** For Data/Quant/AI-ML/IoT/Design artifact tasks, target `docs/tdq/artifacts/<slug>/` (`Write`/`Run python3`/`chrome-devtools` checks), omit product `Log & Unit test` tasks when no product source changes, use `Workspace: branch` for concurrent writers, and use `no_worktree + evidence add|merge` for read-only `investigate` shards.
   - **Swarm opt-in:** When Swarm is opted-in or `/swarm` is active, pre-fill `Mode thực thi: subagent — Swarm` <!-- i18n-allow -->, populate `## Phân bổ Model & Effort` <!-- i18n-allow --> from `tdq config show --json` `swarm.role_models` (`Hydrogen` workers, `inherit` planner/QC), settle `--mode subagent`, and follow [swarm-orchestration.md](../tdq-deep/references/swarm-orchestration.md).
   - **Protected Operations:** Declare closed keys (`git:worktree-clean`, `git:worktree-reset`, `mcp:<server>`) in `## Quyền lệnh bảo vệ` <!-- i18n-allow --> (`## Protected Operations` in English; never wildcards `*` or Tier-1 ops).
3. **Verify & 5-Question Semantic Self-Review:**
   - Run `tdq plan --check-all <plan> --from-spec <spec>` (verifies plan, wave DAG, `§3b` pair, and `§1c` `M1..Mn` 1-1 traceability) and `tdq lint <plan>` (`exit 0`).
   - Confirm 5 **Semantic Self-Review** checks PASS: (1) Isolation, (2) Contracts, (3) Acyclic DAG & disjoint wave files, (4) Real `Test:` oracles, (5) `<= 30` lines/task + `1-1` `§1c` coverage.
4. **Register, Size Mode & Finish Phase:**
   - Run `tdq state set plan_file=<plan>`. Run `tdq team assign`, `tdq team wave`, and `tdq bench mo-phong --plan <plan> --thuc-do <json> --he-so-agent 1.5` to finalize the pre-filled `Mode thực thi:` (`subagent` / `swarm` / `main`) from parallelizable wave count and Swarm context. <!-- i18n-allow -->
   - Run `tdq finish --files <plan> --log "Completed plan" --phase plan --urls` (run `tdq doc url <plan> <spec>` if needed).
5. **Plain-Chat Gate & Handoff:**
   - Present per `../tdq-qc-report/references/presentation-standards.md` (BLUF, Mermaid wave graph, summary, recommended mode, `--exclude-op` / `--no-preapprove` note if protected ops exist, 3–5 topics, side-by-side `file:///` + Tailscale/LAN URLs), then STOP (`0` popup).
   - On reply: `tdq state approve plan --by "<choice>"` (`--mode <main|subagent>` honors explicit user override of the pre-filled `Mode thực thi:`, `--exclude-op`, `--no-preapprove`). Re-run `approve plan --mode <mode>` only if `phase="mode"` (`tdq state modes --json`) triggers when mode was omitted. <!-- i18n-allow -->

Done when: `docs/tdq/plan/<slug>.md` passes `--check-all` (including `§1c#M<k>` 1-1), `tdq lint`, and 5-Question Self-Review.
Next step: present summary + links in plain chat, wait for approval, then run `tdq-deep`.
