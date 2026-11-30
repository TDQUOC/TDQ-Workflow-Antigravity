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
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_plan_scaffold.py" --verify-plan <plan> --from-spec <spec>` (`errors=0`)
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_plan_scaffold.py" --check-wave <plan>` (`errors=0`)
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" <plan>` and `doc_lint.py --pair <spec> <plan>` (`exit 0`)
3. Size parallel execution mode after `check-wave`:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set plan_file=<plan>`
   - Inspect `tdq_team.py assign`, `wave`, and `tdq_bench.py simulate` (`subagent` when `>= 2` disjoint parallel tasks span independent modules; else `main`).
4. Compute web URLs and finish the turn:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_doc_server.py" url <plan> <spec>`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files <plan> --log "Completed plan" --phase plan`
5. Present a User-First natural summary, Mermaid wave diagram, Wave/Model table, and `subagent` vs `main` recommendation in a plain chat turn. Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question` at this gate).
6. Upon user's reply in chat, run `tdq-deep` Build Execution immediately in the same turn.

Done when: `docs/tdq/plan/<slug>.md` passes `--verify-plan`, `--check-wave`, `doc_lint.py`, and `--pair`.
Next step: present summary + clickable link in a plain chat turn, wait for user's reply in chat, then run `tdq-deep`.
