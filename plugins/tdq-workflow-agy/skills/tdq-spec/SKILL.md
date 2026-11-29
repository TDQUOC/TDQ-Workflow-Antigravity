---
name: tdq-spec
description: Draft a TDQ specification with Before-After narrative and Archify BA preview, then pause for approval.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Write `docs/tdq/spec/<slug>.md` in `doc_lang`:
   - Open with plain-language `> **Tóm tắt dễ hiểu:**` (Before -> After -> Result, sentences <= 35 words).
   - Cover §1 Scope & Modules, §2 Requirements (EARS), §3 Architecture & Contracts (`§3c`), §4 Mandatory Log & Tests, §5 Risks/Out-of-Scope, §6 Definition of Done (`Q1..Qn`) with pre-measured baselines & fallbacks (`R14`).
2. Lint spec: `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/spec/<slug>.md` (must exit 0).
3. For `build` requests, render Archify BA preview (`references/archify-ba.md`):
   - Author `docs/tdq/artifacts/<slug>/truoc-sau.archify.md` -> `tdq_archify.py render` -> `verify` (`status=current`).
4. Register & finish turn:
   - `tdq_state.py set spec_file=docs/tdq/spec/<slug>.md`
   - `tdq_finish.py --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec`
5. Print a concise summary + clickable links to spec & preview HTML, then open `ask_question` for approval.
6. Upon approval: `tdq_state.py approve spec --by "<choice>"` -> `set phase=plan` -> immediately invoke `tdq-plan`.

Template reference: `references/spec-template.md`

Done when: `docs/tdq/spec/<slug>.md` passes `doc_lint.py` and Archify preview is `current`.
Next step: present summary + links, wait for `ask_question` approval, then invoke `tdq-plan`.
