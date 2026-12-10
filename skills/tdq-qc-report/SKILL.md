---
name: tdq-qc-report
description: Execute domain-adaptive TDQ QC (13 profiles + QC-F5), render Dual-Surface Hologram/Archify HTML, and present before commit.
---

# TDQ QC Verification & 4-Section Report

## 1. Domain-Adaptive QC (`references/qc.md`)
- Run **`implement -> qc -> fix (<= 3 rounds) -> report`** continuously (`TDQ:GON`); pause ONLY via the 4 closed `pause --loai` kinds.
- Select the matching QC profile from active `domain_id`, `active_persona`, and `secondary_lenses` in `references/qc.md` (`QC-CODE` unioned with `QC-DATA`, `QC-QUANT`, `QC-AIML`, `QC-IOT`, `QC-RES`, `QC-DES`, `QC-SEC`, `QC-ARCH`, `QC-OPS`, `QC-DOC`, `QC-RUN`, or `QC-CUSTOM`; never apply CRUDL to non-CRUD domains/investigations).
- Run one fresh CLI/script check per DoD item (`Q1..Qn`) + `QC-F1..F5` (`QC-F5` verifies Spec `§1c` `INCLUDED` `M1..Mn` + active persona deliverables): `tdq test vung-cham` per fix, `tdq test tron-bo` + `smoke-e2e --changed` after final edit (`code`), `tdq_meta_gate.py`, `cargo test --locked`, `TDQ_LOG=1/0`, and `0 .pyc`.
- **Master & UI Gates:** Run `tdq archify sync-master` (`status=current`, `0` gaps/spine errors) when core code/CLI/hooks/rules/skills change. For UI/HTML/prototypes, verify WCAG 2.2 AA (`360px` + `1280px`), `chrome-devtools` `take_snapshot`, `0` console/network errors (`tdq devtool-mcp`) BEFORE `tdq_vision_diff.py` (`<= 3` rounds, exit `3` pause).
- At `muc_qc=ultra`: invoke independent `tdq-qc-tester` + read-only `tdq-reviewer` Red-Team. On FAIL: add `R15-Compact` `- [ ] **QCn.1**` tasks (`<= 3` rounds), log `tdq state lech add` on slipped metrics, record proof in `docs/tdq/qc/<slug>.md`, tick `[x]`, set `HOÀN THÀNH` <!-- i18n-allow -->, and `tdq state set phase=report`.

## 2. Report & Dual-Surface Hologram / Archify HTML (`references/report-template.md`)
- Author `docs/tdq/reports/<slug>.md` with two clean zones. Keep **Zone 1** (`> **Tóm tắt dễ hiểu:**`, **Trước request**, **Sau request**, Mermaid flow) concise (`<= 60` words/bullet, `<= 3` backticks/100w, `0` raw paths/flags/backticked metrics). Place **Đã test gì** (or **Phương pháp kiểm chứng**), **Kết quả test** (or **Kết quả kiểm chứng**), outputs/artifacts, `tdq state lech list`, verbatim `tdq timing show`, and conditional `## Thân PR` in **Zone 2**. <!-- i18n-allow -->
- Render and verify interactive HTML after final Markdown edits (`Richness Gate` / Hologram validation):
  - Code/Arch builds: `tdq archify render --type drilldown --candidate docs/tdq/artifacts/<slug>/report-drilldown.json --out docs/tdq/reports/<slug>.html --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
  - Data/Quant/AI-ML/IoT/Design Holograms: `tdq archify render --type hologram --candidate docs/tdq/artifacts/<slug>/hologram-data.json --out docs/tdq/reports/<slug>.html [--widget-out <brain>/<conv-id>/<slug>-widget.html] --document docs/tdq/reports/<slug>.md --request <slug> --evidence-kind working-tree`
  - Verify manifest: `tdq archify verify --document docs/tdq/reports/<slug>.md --manifest docs/tdq/reports/<slug>.manifest.json`
- Lint, compute live URLs, and auto-harvest settled decisions (`tdq finish` harvests user-settled state/brief entries only on `--phase report|idle`):
  - `tdq lint docs/tdq/reports/<slug>.md` · `tdq doc url docs/tdq/reports/<slug>.md docs/tdq/reports/<slug>.html docs/tdq/qc/<slug>.md`
  - `tdq finish --files docs/tdq/reports/<slug>.md --log "Completed QC and report" --phase report`
- Present per `references/presentation-standards.md` (BLUF, Mermaid, outcomes & limits, pending `lech_spec`, 3–5 numbered topics, side-by-side `file:///` + Tailscale/LAN URLs), then STOP (`0` popup, `0` `Co-Authored-By:`). On `"commit"`: commit on `<nhanh_request>`, `git switch <nhanh_goc> && git merge --no-ff <nhanh_request> && git branch -d <nhanh_request>`, clear branch keys, `set phase=idle`; on `"chưa"` <!-- i18n-allow -->, leave cleanly uncommitted.

Done when: adaptive QC passes (`docs/tdq/qc/<slug>.md`), Master Registry is `current` (if core), report passes `tdq lint`, and HTML manifest is `current`.
Next step: present summary + links in plain chat, wait for commit/merge reply, then close to `phase=idle`.
