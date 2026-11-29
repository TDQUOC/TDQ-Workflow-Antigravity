---
name: tdq-plan
description: Convert an approved TDQ spec into a verified checkbox plan with wave benchmark, then pause for approval.
---

# TDQ Plan & Wave Benchmark

## Steps
1. Write `docs/tdq/plan/<slug>.md` following `references/plan-template.md`:
   - Plain-language `> **Tóm tắt dễ hiểu:**` callout + `## Phân bổ Model & Effort` + Before vs After table + Ownership Map.
   - Ordered phases (`P1..Pn`) with checkbox tasks (`- [ ] **T1.1** ... — Test: <cmd>`), explicit `Req:`, `Chạm:`, `Cần:`, `EARS`, and real behavior assertions.
   - Mirror §6 DoD items verbatim (`- [ ] Q1..Qn`).
2. Verify plan & wave graph:
   - `tdq_plan_scaffold.py --verify-plan <plan> --from-spec <spec>` (`errors=0`)
   - `tdq_plan_scaffold.py --check-wave <plan>` (`errors=0`)
   - `doc_lint.py <plan>` and `doc_lint.py --pair <spec> <plan>` (`exit 0`)
3. Register & finish turn:
   - `tdq_state.py set plan_file=<plan>`
   - `tdq_finish.py --files <plan> --log "Completed plan" --phase plan`
4. Present concise summary + clickable link, then open `ask_question` to approve plan and pick execution mode (`subagent` vs `main`).
5. Upon approval, run `tdq-deep` Build Execution immediately in the same turn.

Done when: `docs/tdq/plan/<slug>.md` passes `--verify-plan`, `--check-wave`, and `doc_lint.py`.
Next step: present summary + link, wait for `ask_question` approval + mode, then run `tdq-deep`.
