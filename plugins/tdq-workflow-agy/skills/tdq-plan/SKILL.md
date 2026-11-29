---
name: tdq-plan
description: Convert an approved TDQ spec into a verified checkbox plan with wave benchmark, then pause for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. Author `docs/tdq/plan/<slug>.md` following [plan-template.md](references/plan-template.md):
   - Include plain-language `> **Tóm tắt dễ hiểu:**` callout, `## Phân bổ Model & Effort`, Before vs After table, and Ownership Map.
   - Order phases (`P1..Pn`) with checkbox tasks (`- [ ] **T1.1** ... — Test: <cmd>`), explicit `Req:`, `Chạm:`, `Cần:`, `EARS`, and real behavior assertions.
   - Mirror all `§6` DoD items verbatim (`- [ ] Q1..Qn`).
2. Verify plan structure, contracts, and wave graph using packaged scripts:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_plan_scaffold.py" --verify-plan <plan> --from-spec <spec>` (`errors=0`)
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_plan_scaffold.py" --check-wave <plan>` (`errors=0`)
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" <plan>` (`exit 0`)
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" --pair <spec> <plan>` (`exit 0`)
3. Size parallel execution mode after checking wave independence (`--check-wave <plan>`):
   - After `set plan_file=<plan>`, inspect wave readiness via `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_team.py" assign` and `wave`.
   - Recommend `subagent` when `>= 2` disjoint parallel tasks span independent modules across waves; otherwise recommend `main`.
4. Register and finish the turn:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set plan_file=<plan>`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files <plan> --log "Completed plan" --phase plan`
5. Present a concise summary + clickable plan link, then open `ask_question` to approve the plan and choose `subagent` vs `main`.
6. Upon approval, run `tdq-deep` Build Execution immediately in the same turn.

Done when: `docs/tdq/plan/<slug>.md` passes `--verify-plan`, `--check-wave`, and `doc_lint.py`.
Next step: present summary + link, wait for `ask_question` approval + mode, then run `tdq-deep`.
