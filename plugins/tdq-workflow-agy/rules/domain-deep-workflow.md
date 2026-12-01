---
trigger: model_decision
description: When opening, specifying, planning, implementing, or reporting any TDQ Express or Deep Path request in Antigravity.
---

# Domain Rule: TDQ Deep Path Lifecycle & Quality

## 1. Phase Sequence & Plain Chat Approval Gates
- Full pipeline: `analyze -> spec -> [plain chat approve spec] -> plan -> [plain chat approve plan + mode] -> implement (red->green) -> qc -> report -> [plain chat commit/merge] -> [set phase=idle]`.
- Express lane (`quick`): `analyze -> quick_analyze -> mini-plan -> [plain chat approve quick] -> implement -> qc -> report -> [set phase=idle]`.
- Never open `ask_question` at document approval gates (`spec`, `plan`, `quick`, `commit`); always present full summary + clickable links in a plain chat turn and record `tdq state approve <target> --by "<user reply>"`.
- Before writing code or specs, run `tdq skill --match "<task>" --files ... --json` to auto-detect and load relevant built-in/plugin skills.
- **Master Architecture Coverage Lock:** Any Express or Deep request adding or altering core architecture modules, CLI commands, hooks, rules, skills, or workflow stages MUST update `docs/tdq/models/registry/` and run `tdq archify sync-master`. Verify `tdq archify status --json` returns `status=current`, `0` `coverage_gaps`, and `0` `spine_errors` BEFORE QC PASS (`phase=report`) and closing to `phase=idle`.
- Never claim Done before updating `docs/workinglog/YYYY-MM-DD.md` (`tdq finish`), ticking plan boxes (`- [x] **T...**`; dispatched subagents use `[>]`), passing real tests, and verifying a clean git tree.

## 2. Clean Code Lean Ladder (`TDQ:GON`)
1. Read targeted line ranges (`StartLine`/`EndLine`); never invent signatures; keep functions `<= 50` lines with fail-closed checks and ISO-8601 stderr logs (`TDQ_LOG=0` disables).
2. Reuse repo helpers or stdlib first; preserve Clean Architecture layers; require real `red -> green` behavior tests (`0` `assert True` or mocked-away assertions).
3. Cap subagent digests at `<= 1,500` chars (`path:line — symbol — note`); store detailed evidence in `docs/tdq/qc/<slug>.md` or `docs/tdq/reports/<slug>.md`.

## 3. Two-Zone User-First Narrative, Archify Drill-Down & Side-by-Side Web URLs
- **Zone 1 (Chat & User-Facing Top Sections):** Write natural everyday language matching `doc_lang` (Before -> After -> Result). Keep nearly `0` raw file paths, `snake_case()` names, or `--flags` in Zone 1; keep popular technology names (Python, Rust, Mermaid, SVG, Chrome, Tailscale) and insert concise Mermaid diagrams whenever explaining flows, pipelines, or algorithms. Do NOT cram chat replies into an 8–16 line cap; pass `tdq lint` `R16` + `R18` (`<= 60` words/bullet, `<= 3` backticks/100w in Zone 1, `0` hollow boilerplate). Move raw paths, EARS, assertions, and commands into **Zone 2** (lower half of `spec`/`plan`/`report`).
- **Archify Drill-Down Default:** For code builds and reports, default to `--type drilldown` (4-level interactive HTML with `Richness Gate`, User/Dev drawer tabs, and Before/After filter) via `tdq archify`, verified to `status=current` before presenting in chat.
- **Master Architecture Portal Completeness:** `docs/architecture/index.html` and `docs/tdq/models/registry/` are ONLY valid when exposing the Full End-to-End Pipeline (`master_pipeline_flow` as `root_flows[0]`) linking every subsystem flow (`0` orphan flows). Maintain `0` `coverage_gaps` across all `coverage_contract.required_globs` (Python and Rust `tdq archify status` / `sync-master`).
- **Mandatory Side-by-Side Web URL for `.html` & `.md`:** Whenever referencing any `.html` or `.md` file in chat (Spec, Plan, Brief, Report, Archify HTML, Master Portal, notes), ALWAYS run `tdq doc url <files>` and place the live HTTP URL (Tailscale IPv4 priority -> local LAN IPv4 fallback -> `127.0.0.1`) right next to the clickable `file:///` link.
- **4-Section Reports:** Reports require 4 sections matching `doc_lang` (**Trước request / Before Request**, **Sau request / After Request**, **Đã test gì / What Was Tested**, **Kết quả test / Test Result**) plus paired Archify Drill-Down HTML (`docs/tdq/reports/<slug>.html`).
