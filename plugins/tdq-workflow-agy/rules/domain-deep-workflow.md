---
trigger: model_decision
description: When opening, specifying, planning, implementing, or reporting any TDQ Express or Deep Path request in Antigravity.
---

# Domain Rule: TDQ Deep Path Lifecycle & Quality

## 1. Phase Sequence, Research, Interview & E2E Execution
- **Init & Analyze:** After `tdq state init <slug> <full|quick>` and opening the branch, run `tdq state set phase=analyze` (`quick_analyze` on `quick`); never remain `phase=idle`.
- **Lanes:** Full runs `analyze -> spec -> [chat approve spec] -> plan -> [chat approve plan] -> implement -> qc -> report -> [chat commit]`. Express (`quick`) uses brief + `<= 60`-line `# QUICK` mini-plan (`quick_analyze -> [chat approve quick] -> implement -> qc -> report`); `approve quick` runs lightweight `R14` and skips `--type flow`.
- **Research (`analyze`/`spec`/`plan`):** Run `tdq skill --match "<task>" --files ... --json` first (`tdq-deep/references/analyze-research.md`). Search `LSP -> Grep -> Graphify`, launch read-only `tdq-explorer` or use `tavily-primary` / `search_web` / `chrome-devtools`, saving notes to `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest).
- **Interview vs Plain-Chat Gates (`tdq-deep/references/interview.md`):** Use `ask_question` in `analyze` (collapsing Tier-1, `muc_qc`, Swarm) or on new ambiguity. NEVER call `ask_question` at approval gates (`quick`, `spec`, `plan`, `commit`); post summary + links in plain chat, STOP, then run `tdq state approve <target> --by "<reply>"`.
- **Opt-In Antigravity Swarm Prompt:** At `analyze` (`full`) start, if `swarm.ask_on_open` is `true` (`swarm.ask_lanes` excludes `quick`) and no Swarm is active (NEVER ask on Fast Path `<= 2` files / `<= 30` LOC; skip if `/swarm` was already invoked), offer opt-in in `ask_question`; if declined, NEVER call any `swarm` tool; if accepted, follow `tdq-deep/references/swarm-orchestration.md`.
- **Plan Mode Default:** `approve plan --by "<reply>"` settles `implement_mode` from `--mode`, state, or Plan `Mode thực thi:` (`main|subagent`). Only if unset everywhere does state enter `phase="mode"`: run `tdq state modes --json`, ask in plain chat, STOP, then re-run `approve plan --mode <mode> --by "<reply>"`. <!-- i18n-allow -->
- **One-Turn E2E & Recovery (`tdq-deep/references/build-quality.md`):** Run `implement -> qc (<= 3` rounds) `-> report` continuously. Pause ONLY via `tdq state pause --loai <kind>` (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`). Run `tdq state lech add` on metric slips, `tdq state escalate-to-build` before code edits from `investigate`, and `tdq state reset-breaker` after fixing root causes.
- **Master Lock & Finish:** Update `docs/tdq/models/registry/` and run `tdq archify sync-master` (`0` gaps/errors) before QC PASS when altering core modules, CLI, hooks, rules, or skills. Run `tdq finish` and verify a clean git tree before Done.

## 2. Clean Code & Two-Zone Presentation
- **`TDQ:GON` (`tdq-deep/references/soul.md`):** Read targeted ranges, reuse helpers, keep functions `<= 50` LOC (`cyc <= 10`, `cog <= 15`), fail closed, toggle logs via `TDQ_LOG=0`, write real `red -> green` tests, and cap digests at `<= 1,500` chars.
- **Zone 1 & `presentation-standards.md` (`TDQ-PRES-1..6`):** Auto-transform `quick`, `spec`, `plan`, `report`, and `investigate` into plain `doc_lang` prose (BLUF, Before -> After + Mermaid, `0` raw paths/flags/rules in Layer 1, explicit risks). End with **3–5 numbered expansion topics** (`Muốn hiểu sâu thêm?` / `Want to dive deeper?`), expanding `Layer 2a` before `Layer 2b`. <!-- i18n-allow: canonical Vietnamese footer heading -->
- **Archify, Side-by-Side URLs & Reports:** Default builds/reports to `--type drilldown` (Master Portal uses `master_pipeline_flow` at `root_flows[0]`, `0` orphans). Run `tdq doc url <files>` for every `.md`/`.html` reference to place Tailscale/LAN URLs beside `file:///`. Reports require 4 sections (**Trước request / Before Request**, **Sau request / After Request**, **Đã test gì / What Was Tested**, **Kết quả test / Test Result**) plus paired Archify HTML. <!-- i18n-allow: canonical 4-section report headings -->
