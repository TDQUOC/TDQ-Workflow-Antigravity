---
name: tdq-spec
description: Draft a domain-adaptive TDQ spec (R14/R16/R18/R19, archetype R20 §1c) with Archify BA preview and L3/ultra UX skeptic audit.
---

# TDQ Spec & Archify BA Preview

## Steps
1. Ground and research anytime before drafting:
   - Read `docs/tdq/brief/<slug>.md`, active persona/domain 5-part contract (`../tdq-deep/references/expert-personas.md`), and `docs/kien-truc.md` (or domain baseline contract if absent). Summarize `Mặt LOẠI` <!-- i18n-allow --> in `§1`; move technical exclusions to Zone 2 (`§3`).
   - Ground `§2b` module or domain component boundaries via `LSP` -> `Grep` -> `Graphify`; use `tdq-explorer` / `tavily-primary` / `WebSearch` / `chrome-devtools` for unknowns (`docs/tdq/research/<slug>.md`, `<= 1,500`-char digest).
   - Measure `§6` numeric engineering baselines (`Đo trước` <!-- i18n-allow --> + fallback, or `0 (greenfield)` baseline when unmeasured) before drafting `§6` (`R14`).
2. Draft `docs/tdq/spec/<slug>.md` in `doc_lang` using [spec-template.md](references/spec-template.md):
   - Keep **Zone 1** (`> **Tóm tắt dễ hiểu:**` <!-- i18n-allow -->, `§2c`, `§3d` — `<= 60` words/item, `<= 3` backticks/100w, `0` raw paths/flags/backticked metrics) separate from **Zone 2** (`§1..§6`).
   - Populate `§1b` (`Research` plus `Interview` or domain grounding rows `Dataset Audit` / `Source Triangulation` / `Threat Scope` / `Baseline Run` with `CÓ`/`BỎ` <!-- i18n-allow -->) and keep `§7` empty (`R19`). List `DÙNG` + 1 `NỀN/KHÔNG` <!-- i18n-allow --> row in `§3b`.
   - **Archetype `§1c` & `R20` Isolation:** On `Work kind: build` software Specs (`>= 2026-12-12` or explicit `## 1c.`), include `## 1c.` with `Archetype: A1..A5`, `>= 3` `M1..Mn` rows (`A1..A4`), `<= 40%` `N/A`, `A5` anti-spoof guard, and the Archetype's `R20-6` core safety row (`../tdq-deep/references/product-discovery.md`; NEVER force CRUDL on `A2..A4`). On non-software/investigate domains, use domain-native `§1c` contracts (`§2b` uses Pipeline/Dataset/Strategy/UI States/Components/Outline; `R14` statistical `p < 0.05` / WCAG ratios exempt).
   - **Back-edge to `analyze`:** If `§7` has open outcome-changing questions, stop, present them directly in plain chat using `tdq-deep/references/interview.md` pure Markdown table cards (never call `blocking UI prompt widgets`), update Brief `## Hỏi đáp` <!-- i18n-allow -->, and empty `§7`.
3. Lint spec (`R8`, `R10`, `R11`, `R14`, `R16`, `R18`, `R19`, `R20`) before preview:
   `tdq lint docs/tdq/spec/<slug>.md`
4. **Pre-Spec UX Skeptic Audit (`L3` / `ultra`, or `L2` with `>= 2` UI/state surfaces):** Run read-only `tdq-reviewer` `PRE-SPEC-UX-AUDIT` on `docs/tdq/spec/<slug>.md` to challenge missing `§1c` safety/recovery slices, Breadboard dead-ends, or `A5` spoofing before rendering preview.
5. Render BA preview for `Work kind: build` specs via [archify-ba.md](references/archify-ba.md) (never render Archify previews for `investigate` specs). Use `--type hologram` (self-contained inline CSS, `0` external CDN Tailwind) only for `report` dashboards or explicit UI `build` prototypes:
   - `tdq archify scaffold --from-spec docs/tdq/spec/<slug>.md --out docs/tdq/artifacts/<slug>/preview-drilldown.json --request <slug>`
   - `tdq archify render --type drilldown --candidate docs/tdq/artifacts/<slug>/preview-drilldown.json --out docs/tdq/spec/<slug>-preview.html --document docs/tdq/spec/<slug>.md --request <slug> --lane full --evidence-kind planned`
   - `tdq archify verify --document docs/tdq/spec/<slug>.md --manifest docs/tdq/spec/<slug>-preview.manifest.json`
6. Register, compute URLs, and close phase:
   - `tdq state set spec_file=docs/tdq/spec/<slug>.md` · `tdq doc url docs/tdq/spec/<slug>.md docs/tdq/spec/<slug>-preview.html`
   - `tdq finish --files docs/tdq/spec/<slug>.md --log "Completed spec" --phase spec --urls`
7. Present per `../tdq-qc-report/references/presentation-standards.md` (BLUF, Mermaid, plain summary, 3–5 numbered topics, side-by-side `file:///` + Tailscale/LAN links), then STOP (`0` popup). On reply: `tdq state approve spec --by "<choice>"` -> `tdq state set phase=plan` -> invoke `tdq-plan`.

Done when: `docs/tdq/spec/<slug>.md` passes `tdq lint` (`R19` + `R20`), `L3`/`ultra` skeptic check (if triggered) passes, and preview manifest is `current`.
Next step: present summary + links in plain chat, wait for approval, then invoke `tdq-plan`.
