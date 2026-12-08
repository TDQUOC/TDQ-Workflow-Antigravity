---
name: tdq-spec
description: Ground and draft a Vietnamese/English TDQ spec (R14/R16/R18/R19) with Archify BA preview, then present in plain chat for approval.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Ground and research anytime before drafting:
   - Read `docs/tdq/brief/<slug>.md` and `docs/kien-truc.md`. Summarize `Mặt LOẠI` <!-- i18n-allow --> naturally in `§1` (`0` raw paths/flags); put technical exclusions in Zone 2 (`§3`).
   - Ground `§2b` module boundaries via `LSP` (`find_symbol`/`find_references`) -> `Grep` -> `Graphify` (never guess from folder names).
   - **Research Anytime:** Use read-only `tdq-explorer` or `tavily-primary` / `search_web` / `chrome-devtools` for unknown APIs or behavior. Save notes to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
   - Measure every `§6` numeric baseline (`Đo trước` <!-- i18n-allow --> + fallback) before drafting `§6` (`R14`).
2. Draft `docs/tdq/spec/<slug>.md` in `doc_lang` using [spec-template.md](references/spec-template.md):
   - Keep **Zone 1** (`> **Tóm tắt dễ hiểu:**` <!-- i18n-allow -->, `§1`, `§2c`, `§3d` — natural prose, `<= 60` words/item, `<= 3` backticks/100w, `0` raw paths/flags/functions) separate from **Zone 2** (`§2`, `§2b`, `§3`, `§3b`, `§3c`, `§4`, `§5`, `§6`).
   - In `§3b`, list `DÙNG` rows plus 1 compact `NỀN/KHÔNG` <!-- i18n-allow --> summary row referencing the Brief. Fill `§1b` (`Research` and `Interview` `CÓ`/`BỎ` <!-- i18n-allow --> + reason) and keep `§7` strictly empty (`R19`). For `investigate`, `§2b`, Archify preview, and `R14` numeric baselines are waived.
   - **Back-edge to `analyze`:** If `§7` has open outcome-changing questions, stop drafting, disambiguate via `ask_question`, update Brief `## Hỏi đáp` <!-- i18n-allow -->, and empty `§7` before continuing.
3. Lint spec (`R8`, `R10`, `R11`, `R14`, `R16`, `R18`, `R19`) before rendering preview:
   `tdq lint docs/tdq/spec/<slug>.md`
4. For `build` requests, scaffold and refine `docs/tdq/artifacts/<slug>/preview-drilldown.json` per [archify-ba.md](references/archify-ba.md), then render and verify:
   - `tdq archify scaffold --from-spec docs/tdq/spec/<slug>.md --out docs/tdq/artifacts/<slug>/preview-drilldown.json --request <slug>`
   - `tdq archify render --type drilldown --candidate docs/tdq/artifacts/<slug>/preview-drilldown.json --out docs/tdq/spec/<slug>-preview.html --document docs/tdq/spec/<slug>.md --request <slug> --lane full --evidence-kind planned`
   - `tdq archify verify --document docs/tdq/spec/<slug>.md --manifest docs/tdq/spec/<slug>-preview.manifest.json`
5. Register, compute live web URLs, and finish phase (`archify=skip` for doc-only `--phase spec`):
   - `tdq state set spec_file=docs/tdq/spec/<slug>.md`
   - `tdq doc url docs/tdq/spec/<slug>.md docs/tdq/spec/<slug>-preview.html`
   - `tdq finish --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec --urls`
6. Auto-transform the spec into a plain-language chat presentation per `../tdq-qc-report/references/presentation-standards.md` (BLUF opening, Mermaid diagram, jargon-free summary, 3–5 numbered expansion topics right above links, approval choices). Place clickable `file:///` and live Tailscale/LAN HTTP URLs side by side for every `.md`/`.html` file, then STOP (never call `ask_question` at this gate).
7. Upon user's reply in chat, record consent and hand off immediately in the same turn:
   - `tdq state approve spec --by "<choice>"`
   - `tdq state set phase=plan`
   - Invoke `tdq-plan`.

Done when: `docs/tdq/spec/<slug>.md` passes `tdq lint` (including R19) and Archify preview manifest status is `current`.
Next step: present summary + clickable links in a plain chat turn, wait for user's reply in chat, then invoke `tdq-plan`.
