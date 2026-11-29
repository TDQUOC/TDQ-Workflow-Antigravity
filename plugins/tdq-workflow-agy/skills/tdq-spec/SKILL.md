---
name: tdq-spec
description: Draft a TDQ specification with Before-After narrative and Archify BA preview, then pause for approval.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Draft `docs/tdq/spec/<slug>.md` in `doc_lang` using [spec-template.md](references/spec-template.md):
   - Open with plain-language `> **Tóm tắt dễ hiểu:**` (Before -> After -> Result, sentences `<= 35` words, `0` wrapped numbers).
   - Complete `§1` Scope & Modules, `§1b` Roadmap, `§2` Concrete Outputs, `§2b` Module Boundaries, and `§2c` Flow & Before-After table.
   - Complete `§3` Approach & Rejected Alternatives, `§3b` MCP-first Capabilities (`DÙNG` / `KHÔNG` / `NỀN`), `§3c` Algorithm & Contracts, and `§3d` Mental Model.
   - Complete `§4` Mandatory Log (`TDQ_LOG=0`) & Tests, `§5` Risks & Out-of-Scope, `§6` 5-column DoD (`Q1..Qn` with pre-measured R14 baselines and fallbacks), and an empty `§7`.
   - For `Work kind: investigate`, `§2b`, Archify BA preview, and R14 numeric baselines are waived; keep `§3b` and `§6`.
2. Lint spec before rendering preview:
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/spec/<slug>.md`
3. For `build` requests, author `docs/tdq/artifacts/<slug>/truoc-sau.archify.md` per [archify-ba.md](references/archify-ba.md), then render and verify:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" check`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type explainer --candidate docs/tdq/artifacts/<slug>/truoc-sau.archify.md --out docs/tdq/spec/<slug>-preview.html --document docs/tdq/spec/<slug>.md --request <slug> --lane full --evidence-kind planned`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/spec/<slug>.md --manifest docs/tdq/spec/<slug>-preview.manifest.json`
4. Register and close the turn:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set spec_file=docs/tdq/spec/<slug>.md`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec`
5. Present a concise summary + clickable links to spec and preview HTML, then open `ask_question` for approval.
6. Upon approval, record consent and hand off immediately:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" approve spec --by "<choice>"`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=plan`
   - Invoke `tdq-plan`.

Done when: `docs/tdq/spec/<slug>.md` passes `doc_lint.py` and Archify preview manifest status is `current`.
Next step: present summary + links, wait for `ask_question` approval, then invoke `tdq-plan`.
