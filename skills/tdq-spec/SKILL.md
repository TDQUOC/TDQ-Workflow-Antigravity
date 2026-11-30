---
name: tdq-spec
description: Draft a Vietnamese/English TDQ specification with Before-After Archify BA preview, then present it in plain chat for approval.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Draft `docs/tdq/spec/<slug>.md` in `doc_lang` using [spec-template.md](references/spec-template.md):
   - Separate **Zone 1** (user-facing: `> **Tóm tắt dễ hiểu:**`, `§1`, `§2c`, `§3d` — natural language, `<= 60` words/item, `<= 3` backticks/100w, `0` raw file paths/flags/functions) from **Zone 2** (`§2`, `§2b`, `§3`, `§3b`, `§3c`, `§4`, `§5`, `§6`).
   - Complete `§1`–`§6` (`§3b` `DÙNG` / `KHÔNG` / `NỀN`, `§6` 5-column DoD `Q1..Qn` with pre-measured baselines) and empty `§7`. For `Work kind: investigate`, `§2b`, Archify preview, and R14 numeric baselines are waived.
2. Lint spec (`R14`, `R16`, `R18`) before rendering preview:
   `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/doc_lint.py" docs/tdq/spec/<slug>.md`
3. For `build` requests, author `docs/tdq/artifacts/<slug>/preview-drilldown.json` per [archify-ba.md](references/archify-ba.md) (4-level interactive drill-down with `tech_stack`, `algorithm`, `view_group`, rich explanations, passing `Richness Gate`), then render and verify:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" render --type drilldown --candidate docs/tdq/artifacts/<slug>/preview-drilldown.json --out docs/tdq/spec/<slug>-preview.html --document docs/tdq/spec/<slug>.md --request <slug> --lane full --evidence-kind planned`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_archify.py" verify --document docs/tdq/spec/<slug>.md --manifest docs/tdq/spec/<slug>-preview.manifest.json`
4. Register, compute live web URLs, and close the turn:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set spec_file=docs/tdq/spec/<slug>.md`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_doc_server.py" url docs/tdq/spec/<slug>.md docs/tdq/spec/<slug>-preview.html`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_finish.py" --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec`
5. Present a User-First natural Before -> After summary, Mermaid flow diagram, and approval choices in a plain chat turn. Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question` at this gate).
6. Upon user's reply in chat, record consent and hand off immediately:
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" approve spec --by "<choice>"`
   - `py -3 -X utf8 "${PLUGIN_ROOT}/scripts/tdq_state.py" set phase=plan`
   - Invoke `tdq-plan`.

Done when: `docs/tdq/spec/<slug>.md` passes `doc_lint.py` and Archify preview manifest status is `current`.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat, then invoke `tdq-plan`.
