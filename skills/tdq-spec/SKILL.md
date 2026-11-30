---
name: tdq-spec
description: Draft a Vietnamese/English TDQ specification with Before-After Archify BA preview, then present it in plain chat for approval.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Draft `docs/tdq/spec/<slug>.md` in `doc_lang` using [spec-template.md](references/spec-template.md):
   - Open with plain-language `> **Tóm tắt dễ hiểu:**` (Before -> After -> Result, sentences `<= 35` words, `0` wrapped numbers).
   - Complete `§1` Scope, `§1b` Roadmap, `§2` Outputs, `§2b` Module Boundaries, `§2c` Flow & Before-After table, `§3`/`§3b` (`DÙNG` / `KHÔNG` / `NỀN`), `§3c`/`§3d`, `§4` (`TDQ_LOG=0`), `§5`, `§6` 5-column DoD (`Q1..Qn` with pre-measured baselines), and empty `§7`.
   - For `Work kind: investigate`, `§2b`, Archify BA preview, and R14 numeric baselines are waived.
2. Lint spec before rendering preview:
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/spec/<slug>.md`
3. For `build` requests, author `docs/tdq/artifacts/<slug>/truoc-sau.archify.md` per [archify-ba.md](references/archify-ba.md), then render and verify:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" check`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type explainer --candidate docs/tdq/artifacts/<slug>/truoc-sau.archify.md --out docs/tdq/spec/<slug>-preview.html --document docs/tdq/spec/<slug>.md --request <slug> --lane full --evidence-kind planned`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/spec/<slug>.md --manifest docs/tdq/spec/<slug>-preview.manifest.json`
4. Register and close the turn:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set spec_file=docs/tdq/spec/<slug>.md`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec`
5. Present the full Before -> After summary, module/DoD overview, clickable `file:///` links to spec and preview HTML, and explicit approval choices in a plain chat turn and STOP (never call `ask_question` at this gate).
6. Upon user's reply in chat, record consent and hand off immediately:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" approve spec --by "<choice>"`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=plan`
   - Invoke `tdq-plan`.

Done when: `docs/tdq/spec/<slug>.md` passes `doc_lint.py` and Archify preview manifest status is `current`.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat, then invoke `tdq-plan`.
