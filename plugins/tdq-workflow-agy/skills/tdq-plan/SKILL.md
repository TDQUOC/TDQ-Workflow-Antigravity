---
name: tdq-plan
description: Convert an approved TDQ spec into a verified checkbox plan with wave benchmark, then present it in plain chat for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. Author `docs/tdq/plan/<slug>.md` following [plan-template.md](references/plan-template.md):
   - Include `> **Tóm tắt dễ hiểu:**` callout, `## Phân bổ Model & Effort`, Before vs After table, Ownership Map, and `## Cụm song song`.
   - Order phases (`P1..Pn`) with tasks (`- [ ] **T1.1** (eNm) ... — Test: <cmd>`), explicit `Req:`, `Chạm:`, `Cần:`, `EARS`, real assertions, and `Dùng:` skill contracts (`<= 30` lines/task). Use `[~]` in-progress, `[>]` dispatched to subagent, `[x]` done.
   - Mirror all `§6` DoD items verbatim (`- [ ] Q1..Qn`).
2. Verify plan structure, contracts, and wave graph:
   - `tdq plan --verify-plan <plan> --from-spec <spec>` (`errors=0`)
   - `tdq plan --check-wave <plan>` (`errors=0`)
   - `tdq lint <plan>` and `tdq lint --pair <spec> <plan>` (`exit 0`)
3. Size parallel execution mode after `check-wave`:
   - `tdq state set plan_file=<plan>`
   - Inspect `tdq team assign`, `wave`, and `tdq_bench.py simulate` (`subagent` when `>= 2` disjoint parallel tasks span independent modules; else `main`).
4. Compute web URLs and finish the turn:
   - `tdq doc url <plan> <spec>`
   - `tdq finish --files <plan> --log "Completed plan" --phase plan`
5. Present a User-First natural summary, Mermaid wave diagram, Wave/Model table, and `subagent` vs `main` recommendation in a plain chat turn. Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question` at this gate).
6. Upon user's reply in chat, run `tdq-deep` Build Execution immediately in the same turn.

Done when: `docs/tdq/plan/<slug>.md` passes `--verify-plan`, `--check-wave`, `tdq lint`, and `--pair`.
Next step: present summary + clickable link in a plain chat turn, wait for user's reply in chat, then run `tdq-deep`.
