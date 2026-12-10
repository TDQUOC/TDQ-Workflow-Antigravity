# Codebase Budget, Build-Pipeline & Telemetry Audit (`w2-codebase-token-audit`)

- **Request:** `2026-12-10-2348-proactive-product-consulting-v25` (`TDQ-Workflow-Antigravity` v2.4.2, HEAD `10017968`, macOS `arm64`, `tdq-dispatch 2.4.2 (78ace7ba)`)
- **Scope:** Strictly read-only empirical audit of byte/line/token caps, `i18n_check.py`, `tools/build_agy_plugin.py`, every module in `tools/patches/`, 6-surface LF sync rules (`docs/kien-truc.md`), and `docs/tdq/timing.jsonl` (`228` records) to design an Adaptive Budget & Latency Model for v2.5 Discovery Depth `L0..L3`.

---

## 1. Quantitative Budget, Cap & i18n Audit

### 1.1 Always-On Prompt & Rules Surface (`plugins/tdq-workflow-agy/rules/`)

Always-on context is bounded by **two nested hard caps**:
1. **`AGENTS.md <= 2,500 B` LF-only** (`tests/test_agy_v2_budget.py:52`, `tests/test_core_behavior_recovery.py:151-152`, `tests/test_swarm_docs_opt_in.py:386`, `tests/test_presentation_standards.py:66`). Also **`"swarm"` is banned** in `AGENTS.md` (`test_swarm_docs_opt_in.py:387`), and 14 canonical substrings are asserted across `test_agy_v2_budget.py:74-76`, `test_core_behavior_recovery.py:155-164`, and `test_presentation_standards.py:68`.
2. **Total Always-On <= 5,000 B** (`AGENTS.md` bytes + 5 `SKILL.md` `description:` bytes + 4 `agents/*.md` `description:` bytes; `test_agy_v2_budget.py:48-68`, `test_core_behavior_recovery.py:166-176`, `test_swarm_docs_opt_in.py:389-403`).
3. **Every `rules/*.md` file `< 24,000 B`** (`tools/patches/common_utils.py:226-238`, strict `<`) and **<= 500 lines** (`scripts/doc_lint.py:134,313-317`, `doc_lint_cmd.rs:16,493`).

| File (`plugins/tdq-workflow-agy/rules/`) | Trigger | Raw / LF Bytes | Lines | Cap | Remaining Headroom |
|---|---|---:|---:|---|---:|
| `AGENTS.md` | always-on | **2,484 B** | 22 | `<= 2,500 B` | **16 B** |
| `domain-deep-workflow.md` | `model_decision` | **4,124 B** | 21 | `< 24,000 B` / `<= 500 L` | `19,876 B` / `479 L` |
| `domain-mcp-first.md` | `model_decision` | **1,312 B** | 11 | `< 24,000 B` / `<= 500 L` | `22,688 B` / `489 L` |
| `domain-git-safety.md` | `model_decision` | **551 B** | 10 | `< 24,000 B` / `<= 500 L` | `23,449 B` / `490 L` |
| 7 `lang-*.md` combined (`csharp`, `go`, `python`, `rust`, `shell-powershell`, `sql-migration`, `typescript`) | `glob` | **2,650 B** (306–555 B each) | 9–11 each | `< 24,000 B` each | `23,445–23,694 B` |
| **Total `rules/*.md` (11 files)** | — | **11,121 B** | — | — | — |

**Always-On Budget Breakdown (Measured):**
- `AGENTS.md`: **`2,484 B`** (only **`16 B`** left under `2,500 B`!)
- 5 Skill `description:` fields (`655 B` total): `tdq-deep` (`132 B`), `tdq-plan` (`131 B`), `tdq-qc-report` (`127 B`), `tdq-setup` (`135 B`), `tdq-spec` (`130 B`)
- 4 Agent `description:` fields (`420 B` total): `tdq-explorer.md` (`107 B`), `tdq-implementer.md` (`109 B`), `tdq-qc-tester.md` (`104 B`), `tdq-reviewer.md` (`100 B`)
- **Total Always-On = `3,559 B / 5,000 B` (`1,441 B` total headroom, but `AGENTS.md` cap itself is `99.4%` saturated at `16 B` remaining).**

### 1.2 Skills & References (`skills/*/SKILL.md` & `skills/*/references/**/*.md`)

Enforcement layers:
- **`SKILL.md` line caps (`doc_lint` R6):** `scripts/doc_lint.py:41-133,313-323` and `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:175-186` enforce `SKILL_LINE_LIMITS` (`tdq-deep: 100`, `tdq-spec: 100`, `tdq-plan: 132`, `tdq-qc-report: 100`, `tdq-setup: 132`). **Gotcha:** `tests/test_presentation_standards.py:73-79` hardcodes `<= 100` lines for ALL four of `tdq-deep`, `tdq-spec`, `tdq-plan`, and `tdq-qc-report`, making the effective CI line cap for `tdq-plan/SKILL.md` **100 lines**, not 132.
- **`SKILL.md` byte cap:** `< 24,000 B` (`tools/patches/common_utils.py:226-238`, strict `<`).
- **`references/**/*.md` token lock (`doc_lint` R13):** `scripts/token_budget.py:48-52,136-160` and `doc_lint_cmd.rs:18,964-994` enforce **`<= 3,500` real `anthropic-tokenizer` tokens** per reference file via SHA-256 lockfiles (`docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` — all 3 must be LF byte-identical per `tests/test_core_behavior_recovery.py:181-189`).
- **`references/**/*.md` build byte cap:** `< 24,000 B` (`tools/build_agy_plugin.py:463-473`, `check_reference_md_budgets`, strict `<`). Note: `token_budget.py --kiem` passes in both Python and Rust (`0` findings across all `12` reference files). Neither `anthropic_tokenizer` nor `tiktoken` is installed on this host, so re-locking requires an environment with `.venv-tokens` or `tiktoken`.

| File | Total Bytes | Body / Desc Bytes | Lines | Cap | Remaining Headroom |
|---|---:|---:|---:|---|---:|
| `skills/tdq-deep/SKILL.md` | 4,056 B | 3,887 / 132 B | 30 | `<= 100 L` / `< 24k B` | **70 L** / 19,944 B |
| `skills/tdq-spec/SKILL.md` | 3,778 B | 3,611 / 130 B | 35 | `<= 100 L` / `< 24k B` | **65 L** / 20,222 B |
| `skills/tdq-plan/SKILL.md` | 4,887 B | 4,719 / 131 B | 33 | `<= 132 L` (`<= 100 L` test) | **67 L** (99 L lint) |
| `skills/tdq-qc-report/SKILL.md` | 4,560 B | 4,391 / 127 B | 32 | `<= 100 L` / `< 24k B` | **68 L** / 19,440 B |
| `skills/tdq-setup/SKILL.md` | 5,060 B | 4,887 / 135 B | 68 | `<= 132 L` / `< 24k B` | **64 L** / 18,940 B |

| Reference File (`skills/*/references/*.md`) | Bytes (LF) | Headroom `< 24,000 B` | Lines | Locked Tokens | Headroom `<= 3,500` | B/Token |
|---|---:|---:|---:|---:|---:|---:|
| `tdq-deep/references/analyze-research.md` | 9,411 B | 14,589 B | 125 | 2,916 | **584 tok** | 3.23 |
| `tdq-deep/references/build-quality.md` | 9,859 B | 14,141 B | 85 | 2,865 | **635 tok** | 3.44 |
| `tdq-deep/references/governance-addons.md` | 7,388 B | 16,612 B | 103 | 2,346 | **1,154 tok** | 3.15 |
| `tdq-deep/references/interview.md` | 9,260 B | 14,740 B | 94 | 2,615 | **885 tok** | 3.54 |
| `tdq-deep/references/soul.md` | 9,654 B | 14,346 B | 175 | 2,755 | **745 tok** | 3.50 |
| `tdq-deep/references/swarm-orchestration.md` | 11,225 B | 12,775 B | 141 | 3,108 | **392 tok** | 3.61 |
| `tdq-plan/references/plan-template.md` | 6,991 B | 17,009 B | 106 | 3,039 | **461 tok** | 2.30 |
| `tdq-qc-report/references/presentation-standards.md` | 10,632 B | 13,368 B | 94 | 3,196 | **304 tok** | 3.33 |
| `tdq-qc-report/references/qc.md` | 5,471 B | 18,529 B | 70 | 1,971 | **1,529 tok** | 2.78 |
| `tdq-qc-report/references/report-template.md` | 5,776 B | 18,224 B | 59 | 1,995 | **1,505 tok** | 2.90 |
| `tdq-spec/references/archify-ba.md` | 5,377 B | 18,623 B | 104 | 1,614 | **1,886 tok** | 3.33 |
| `tdq-spec/references/spec-template.md` | 6,501 B | 17,499 B | 124 | 2,995 | **505 tok** | 2.17 |
| **Total (12 files, 100% SHA-256 & mirror clean)** | **97,545 B** | — | **1,280** | **31,415** | — | — |

**Key quantitative insight for v2.5:** `R13` (`3,500` tokens) binds ~2–3× tighter than `24,000 B` (`7.6 KB` at `2.17 B/tok` for Vietnamese-dense templates, `~12.6 KB` at `3.61 B/tok` for pure English). Both `analyze-research.md` (`584 tok` left) and `interview.md` (`885 tok` left) lack capacity for a full Product Discovery framework, Domain Archetype matrix, B3 steps, and 3 industrial examples (`~2,200–2,900` tokens) — **a new sibling `skills/tdq-deep/references/product-discovery.md` (`<= 3,000 tok` / `<= 10.5 KB`) is mathematically required** (`token_budget.py:44-48` explicitly forbids squeezing laws to fit).

### 1.3 Subagents (`agents/*.md`) & 3-Tier i18n Enforcement (`scripts/i18n_check.py`)

| Agent (`agents/*.md` & `plugins/.../agents/*.md`) | Bytes (LF) | Lines | Desc Bytes | Model | Mirror Parity |
|---|---:|---:|---:|---|---|
| `tdq-explorer.md` | 2,330 B | 31 | 107 B | `flash` | Match |
| `tdq-implementer.md` | 1,267 B | 21 | 109 B | `inherit` | Match |
| `tdq-qc-tester.md` | 1,051 B | 18 | 104 B | `inherit` | Match |
| `tdq-reviewer.md` | 1,555 B | 21 | 100 B | `inherit` | Match (read-only) |

- **Agent Caps:** `MAX_LINES_ANY = 500` (`doc_lint.py:134`); exact 4-file roster, YAML keys (`name`, `description`, `tools`, `model`), `name == stem`, and `tdq-reviewer.md` strictly read-only (`NO edit_file|write_file|run_command`) enforced by `scripts/tdq_simulate_verify.py:1184-1204` and `tests/test_agy_v2_budget.py:93-112`. Frontmatter `description` bytes count toward the `<= 5,000 B` always-on budget (`test_agy_v2_budget.py:59-68`).
- **3-Tier i18n Rules (`docs/kien-truc.md:43`, `scripts/i18n_check.py:4-45,96-154`, `scripts/tdq_meta_gate.py:43,312-337`):**
  - **Tier 1** (`skills/`, `agents/`, `rules/`) & **Tier 2** (`scripts/` code comments, docstrings, machine strings) MUST be ASCII/English (any Vietnamese diacritic `[àá...đ]` fails unless the line contains `i18n-allow` or sits inside a fenced block immediately preceded by `<!-- i18n-allow... -->`, `i18n_check.py:96-135`).
  - **Tier 3** (user deliverables under `docs/tdq/{brief,spec,plan,qc,reports}`) follows `doc_lang` (default `vi`).
  - **Live scan:** `skills/`, `agents/`, and `plugins/tdq-workflow-agy/{rules,skills,agents}/` pass **`0` Vietnamese lines in `53` files** (`doc_lint` also reports **`0` violations across `32` files**). Conversely, `scripts/` + `plugins/.../scripts/` still carry **`1,321` legacy Vietnamese lines across `138` files**, causing `python3 scripts/tdq_meta_gate.py --all` to FAIL (`3/4 checks`, `699` i18n findings in `105` files). New v2.5 docs/scripts MUST pass `i18n_check.py` cleanly so `--files` meta-gate checks stay green.

---

## 2. Build Pipeline (`tools/build_agy_plugin.py`), `tools/patches/*` & 6-Surface Sync Traps

`docs/kien-truc.md:20-23` defines 6 LF-synced surfaces (`skills/`, `plugins/.../skills/`, `agents/`, `plugins/.../agents/`, `scripts/`, `plugins/.../scripts/`) plus Rust (`hooks/rust/tdq-dispatch/` -> `bin/` + `plugins/.../bin/`) and `docs/tdq/models/registry/`. Dry-running `tools/build_agy_plugin.py` and every module in `tools/patches/` against the live v2.4.2 repo exposed **12 concrete traps**:

| # | Module & Exact Location | Failure / Overwrite Trap | Empirical Proof & v2.5 Consequence |
|---:|---|---|---|
| **T1** | `tools/build_agy_plugin.py:588` + `tools/patches/agy_hooks.py:2152,3286-3315` | `hooks/scripts/` was deleted in v2.0.0 (`docs/kien-truc.md:50`), yet `build_agy_plugin.py` unconditionally calls `agy_hooks.apply_all(stage/"hooks"/"scripts")` -> `_patch_bash_gate` reads missing `bash_gate.py`. | **Crashes with `FileNotFoundError`** unless `TDQ_EXTERNAL_UPSTREAM` points to an external legacy Claude repo. Also skips `agy_dispatch.apply_dispatch` parity unless bypassed. |
| **T2** | `tools/patches/cli_fixes_a.py:544-561` | `_patch_remaining_a` unconditionally patches `scripts/tdq_codex_mcp.py`, which does not exist in `TDQ-Workflow-Antigravity`. | **Reproduced live in temp stage:** `cli_fixes_a._patch_remaining_a` throws `FileNotFoundError: .../scripts/tdq_codex_mcp.py`. |
| **T3** | `tools/patches/common_utils.py:176-223` + `tools/patches/cli_fixes_b.py:206-215` | `ensure_utf8_import` skips only `#!` and module docstrings, inserting `import os ... import utf8_io` **before** `from __future__ import annotations`. `verify_all_py_ast` runs `ast.parse()` only, which ignores `__future__` ordering. | **Reproduced live:** `cli_fixes_b` mutates `scripts/skill_inventory.py`, `ast.parse()` reports `0` errors, while Python `compile()` throws `SyntaxError: from __future__ imports must occur at the beginning of the file` at line 21! Any new v2.5 script using `from __future__` + `ensure_utf8_import` silently breaks at runtime. |
| **T4** | `tools/build_agy_plugin.py:537-539` | `_copy_upstream_assets` copies `portable_src/skills/tdq-checkportable` (which still exists at `portable_src/skills/tdq-checkportable/SKILL.md`) into `stage/skills/tdq-checkportable`. | Injects a **6th skill** into `plugins/tdq-workflow-agy/skills/`, failing `test_agy_v2_budget.py:95-97` (strict 5 skills) and `test_swarm_docs_opt_in.py:369` (root vs plugin mirror parity). |
| **T5** | `tools/patches/skills_and_agents.py:12-24,81-110` | `transform_skills` (`_rewrite_skill_text`) runs unconditionally on `skills/**/*.md`, rewriting `` `Grep` ``->`` `grep_search` ``, `` `Edit` ``->`` `edit_file` ``, `` `Write` ``->`` `write_file` ``, `` `Read` ``->`` `read_file` ``, `` `Task` ``->`` `invoke_subagent` ``, `"CLAUDE.md"`->`"AGENTS.md"`. | **Reproduced live:** mutates **6 already-synced root files** (`analyze-research.md` L41/44/52, `build-quality.md` L37/75, `tdq-plan/SKILL.md` L10, `plan-template.md` L64, `tdq-spec/SKILL.md` L11, `spec-template.md` L123), instantly breaking `test_swarm_docs_opt_in.py:374-379` mirror parity and invalidating `token-budget.json` SHA-256! **v2.5 risk:** any CRUD/discovery doc writing `` `Read` ``/`` `Write` `` gets mangled into `` `read_file` ``/`` `write_file` `` in the plugin copy. |
| **T6** | `tools/patches/skills_and_agents.py:53-78,137-152` | `transform_agents` overwrites every `agents/tdq-*.md` YAML header from hardcoded `AGENT_FRONTMATTERS`. `tdq-qc-tester.md` description in `AGENT_FRONTMATTERS` (`"Independently verifies..."`) already diverges from `agents/tdq-qc-tester.md:3` (`"Independent QC auditor..."`). | **Reproduced live:** `tdq-qc-tester.md` fails idempotency (`idempotent=False`), creating root↔plugin drift; any v2.5 edit to `agents/*.md` frontmatter is wiped unless mirrored in `skills_and_agents.py`. |
| **T7** | `tools/patches/agy_manifests.py:8,64-112,146-264` | `generate_two_tier_rules` overwrites `plugins/.../rules/*.md` from Python string literals (`_AGENTS_MD_V2`, `_DOMAIN_DEEP_WORKFLOW_BODY`, `_LANG_RULE_SPECS`, `_DOMAIN_RULE_SPECS`); `PLUGIN_VERSION = "2.4.2"` is hardcoded (`agy_manifests.py:8`, asserted in `test_agy_v2_budget.py:120,124`); `generate_hooks_json` writes OS-specific bin path (`bin\tdq-dispatch.exe` vs `./bin/tdq-dispatch`). | Direct edits to `plugins/tdq-workflow-agy/rules/AGENTS.md` or `domain-deep-workflow.md` are wiped on rebuild unless `agy_manifests.py` is updated in lockstep. Version bump to `2.5.0` requires syncing `agy_manifests.py`, `tdq-config.json` (root+plugin), `Cargo.toml`, and `test_agy_v2_budget.py`. |
| **T8** | `tools/patches/skills_and_agents.py:155-171` + `cli_fixes_b.py:232-249` | `relock_token_budget` hardcodes personal Windows path `C:\Users\admin\...\.venv-tokens\Scripts\python.exe` (caught neither by `check_bundle_portability` nor AST), writes ONLY `stage/docs/tdq/token-budget.json` (creating unwanted `plugins/.../docs/`), leaves all 3 `scripts/defaults/` + repo `token-budget.json` stale, and `cli_fixes_b` injects `tiktoken` fallback only in staged `skill_tokens.py` (absent in `scripts/skill_tokens.py:99-103`). | Crashes exit `3` on macOS/Linux without `.venv-tokens`; fails `test_core_behavior_recovery.py:181-188` (3-copy equality); risks `anthropic_tokenizer` vs `tiktoken` count drift near `3,500`-token caps (`presentation-standards.md` 3,196, `swarm-orchestration.md` 3,108). |
| **T9** | `tools/build_agy_plugin.py:36-41,166-211,404-449` | `_stage_rust_binaries` requires 4 targets (`exe`, `linux-x86_64`, `darwin-arm64`, `darwin-x64`) + `bin-versions.json` for cross-OS SHA/version verification. | `tdq-dispatch-darwin-x64` and `bin-versions.json` are absent from `bin/` and `plugins/.../bin/`, so `build_agy_plugin.py` fails unless `--allow-host-only-skew` is passed. |
| **T10** | `scripts/sync_plugin_scripts.py:29-30,61-96` vs `tools/build_agy_plugin.py:528-530` | `sync_plugin_scripts.py` syncs **reverse** (`plugins/.../scripts/` -> `scripts/`, `56` files only, ignoring `33` repo-only files like `tdq_meta_gate.py`, `i18n_check.py`, `defaults/domains/*.json`), whereas `build_agy_plugin.py` copies `scripts/` -> `stage/scripts/` (`EXCLUDED_SCRIPTS = 7` files) and `cli_fixes_a/b` mutate `11` staged scripts. | Editing `scripts/<file>.py` and running `sync_plugin_scripts.py` **overwrites your edits** from `plugins/.../scripts/`. Adding a new v2.5 runtime script under `scripts/` without copying to `plugins/.../scripts/` + updating `manifest.json` leaves it missing from the plugin. |
| **T11** | `tools/patches/agy_launchers.py` + `tools/patches/gate_guidance.py` | `agy_launchers.py` overwrites `tdq_hook_launcher.mjs` & `tdq_mcp_launcher.mjs`; `agy_dispatch.py` copies `gate_guidance.{py,json}` into `hooks/scripts/` (dead in v2.4.2, while `test_agy_v2_budget.py:128` still validates `tools/patches/gate_guidance.json`). | `gate_guidance.py` & `agy_launchers.py` are pure generated sources: direct edits to `plugins/.../scripts/*.mjs` are wiped on rebuild. |
| **T12** | `tools/build_agy_plugin.py:463-508` + `common_utils.py:226-238` | `check_reference_md_budgets` & `check_md_byte_budgets` enforce strict `< 24,000 B` (`size >= 24000` fails); `check_bundle_portability` scans `mcp_config.json`, `hooks.json`, `scripts/*.mjs`, and `skills/**/*` for `Users\admin`, `Users/admin`, `Add_on_for_claude`, and `sys.executable` (only in runtime/mjs). | Any leaked personal path in new `skills/` docs fails build; any `rules/*.md`, `SKILL.md`, or `references/*.md >= 24,000 B` fails build even if under 500 lines. |

**Effective v2.5 Sync Matrix (9 surfaces, expanding the "6 surfaces" rule in `docs/kien-truc.md:21-23`):**
1. `skills/**` <-> `plugins/tdq-workflow-agy/skills/**` (0 LF drift, `i18n=0`, `doc_lint=0`)
2. `agents/*.md` <-> `plugins/tdq-workflow-agy/agents/*.md` + `tools/patches/skills_and_agents.py:AGENT_FRONTMATTERS`
3. `scripts/*.py` <-> `plugins/tdq-workflow-agy/scripts/*.py` (`sync_plugin_scripts.py --check = 0 drift`) + `plugins/tdq-workflow-agy/manifest.json`
4. `plugins/tdq-workflow-agy/rules/*.md` <-> `tools/patches/agy_manifests.py` (`_AGENTS_MD_V2`, `_DOMAIN_RULE_SPECS`)
5. `docs/tdq/token-budget.json` <-> `scripts/defaults/token-budget.json` <-> `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` (identical LF SHA-256)
6. `hooks/rust/tdq-dispatch/src/**` <-> 3-OS binaries in `bin/` <-> `plugins/tdq-workflow-agy/bin/`
7. `tdq-config.json` <-> `plugins/tdq-workflow-agy/tdq-config.json` <-> `scripts/tdq_config.py` / `config_cmd.rs`
8. `docs/tdq/models/registry/` (`tdq archify sync-master` -> `0` gaps/errors when core architecture/skills/rules/CLI change)
9. `tests/test_agy_v2_budget.py`, `tests/test_core_behavior_recovery.py`, `tests/test_swarm_docs_opt_in.py`, `tests/test_presentation_standards.py`.

---

## 3. Telemetry Audit (`docs/tdq/timing.jsonl`) & Adaptive Budget/Latency Model (`L0..L3`)

### 3.1 Empirical Telemetry Findings (`228` records total; `88` schema v2: `76` `full`, `12` `quick`)

Since the `2026-12-08-1137` audit (`225` lines, `N=18` recent `full` / `73` all v2 `full`), 3 new records landed (`L226` `2026-12-08-1137`, `L227` `2026-12-08-1231`, `L228` `2026-12-08-2113` — the first closed **v2.4.2** build):

| Cohort | Phase | n | Median Wall | Max Wall | Med Tool Wait | Med API Wait | Med Unattr |
|---|---|---:|---:|---:|---:|---:|---:|
| **`ALL_V2_FULL`** (`N=76`) | `analyze` | 73 | `644.0s` (`10.7m`) | `68,594.0s` | — | — | — |
| | `spec` | 74 | `583.0s` (`9.7m`) | `29,617.0s` | — | — | — |
| | `plan` | 74 | `569.5s` (`9.5m`) | `115,258.0s` | — | — | — |
| | `mode` | 31 | `261.0s` (`4.3m`) | `36,066.0s` | — | — | — |
| | **`ASP (a+s+p)`** | **75** | **`2,498.0s` (`41.6m`)** | — | **29.5% med / 32.9% agg of non-idle** | — | — |
| **`RECENT_V2X_FULL`** (`>=2026-11-29`, `N=21`) | `analyze` | 19 | `500.0s` (`8.3m`) | `2,057.0s` | `99.0s` (`n=16` AGY) | `70.0s` (`n=1`, L228) | `370.0s` (`n=16`) |
| | `spec` | 20 | `758.0s` (`12.6m`) | `8,230.0s` | `112.0s` (`n=17` AGY) | `8.0s` (`n=1`, L228) | `563.0s` (`n=17`) |
| | `plan` | 20 | `360.5s` (`6.0m`) | `25,166.0s` | `105.0s` (`n=17` AGY) | `195.0s` (`n=1`, L228) | `255.0s` (`n=17`) |
| | `mode` | 4 | `458.5s` (`7.6m`) | `1,064.0s` | — | — | — |
| | **`ASP (a+s+p)`** | **21** | **`1,706.0s` (`28.4m`)** | — | **`316.0s` (`5.3m` sum)** | **22.1% med / 26.3% agg of non-idle** | — |
| **`L228` v2.4.2** (`2026-12-08-2113`) | `analyze / spec / plan` | 1 | `942s / 2,325s / 247s` (`mode=None`) | — | `167s / 78s / 102s` | `70s / 8s / 195s` | `707s / 2,241s / 52s` |
| **`ALL_V2_QUICK`** (`N=12`) | `analyze` (`quick`) | 11 | `346.0s` (`5.8m`) | `2,413.0s` | `31.0%` med non-idle | — | — |

**Authoring Output Token Cost (`brief + research + spec + preview-drilldown.json + plan`) across Recent Full Builds:**
- `2026-12-04-1041`: `140,738 B` (`137.4 KB`), `1,626` lines (`brief` 10.7 KB, `spec` 42.6 KB, `preview_json` 49.1 KB, `plan` 38.4 KB) -> `~35k` output tokens.
- `2026-12-05-2236`: `125,012 B` (`122.1 KB`), `1,476` lines (`brief` 10.7 KB, `spec` 27.8 KB, `preview_json` 43.9 KB, `plan` 42.7 KB) -> `~31k` output tokens.
- `2026-12-08-1231` (v2.4.1 doc-heavy): `82,036 B` (`80.1 KB`), `754` lines (`brief` 7.2 KB, `research` 9.6 KB, `spec` 24.7 KB, `preview_json` 18.1 KB, `plan` 22.4 KB) -> `~20k` output tokens.
- `2026-12-08-2113` (v2.4.2): `132,351 B` (`129.2 KB`), `944` lines (`brief` 14.9 KB, `spec` 45.8 KB, `preview_json` 24.8 KB, `plan` 46.8 KB) -> `~33k` output tokens. Note that v2.4.2 **eliminated `phase="mode"`** (`mode=None`, saving `261–458.5s`) and tracked `user_gate_seconds=109.0s` while halving `preview-drilldown.json` (`49.1 KB -> 18.1–24.8 KB`).

**Live CLI & Hook Overhead on macOS `arm64` (`tdq-dispatch 2.4.2`, 5-run median, `TDQ_LOG=0`):**
- `SessionStart --silent-on-idle`: **`2.44 ms`** (`146 B`) | `PreToolUse --edit-guard`: **`3.27 ms`** | `PreToolUse ask_question`: **`2.62 ms`** | `Stop --deep-only`: **`2.56 ms`**
- `tdq state get --json`: **`2.89 ms`** | `tdq config show --json`: **`2.58 ms`** (`3,035 B`) | `tdq skill --match --json`: **`6.50 ms`** (`1,150 B`) | `tdq lint` (32 rules/skills/agents): **`11.79 ms`**.

### 3.2 Adaptive Budget & Latency Model for Discovery Depth `L0..L3`

Design invariant: **NEVER tax `L0`/`L1` with extra turns, extra CLI spawns, or consulting prose; keep `L2`/`L3` inside `R13 <= 3,500 tok`, `< 24,000 B`, and `AGENTS.md <= 2,500 B`.**

| Depth | Trigger & Lane | Always-On Delta | Lazy Ref Load (Input Tokens) | Discovery Output Budget | Added Human Gates & Latency |
|---|---|---|---|---|---|
| **`L0` Fast Path** | Clear prompt, `0` choices, `<= 2` files, `<= 30` LOC, non-excluded domain (or Q&A) | **`0 B`** (keep `AGENTS.md <= 2,500 B`, total `<= 5,000 B`) | **`0 tok`** (`tdq-deep` & `domain-deep-workflow.md` NOT loaded) | **`0 B` / `0 tok`** (no brief/spec/plan) | **`0` gates · `~0 ms`** (only existing `2.4–3.3 ms` Rust hooks) |
| **`L1` Express (`quick`)** | `> 2` files or `> 30` LOC, clear product outcome, low-risk non-excluded domain | **`0 B`** | `tdq-deep/SKILL.md` (`~1.1k` tok) + `analyze-research.md` (`2,916` tok); **SKIP `product-discovery.md`** (`0` added tok) | `+1` line trace (`Bỏ Discovery: L1 clear scope`) in mini-plan (`<= 60 L`) | **`0` added gates · `~0 ms` added tool wait** (1 existing plain-chat `approve quick` gate) |
| **`L2` Guided Discovery (`full`)** | Multi-module feature, new UX/API/data flow, non-CRUD/stateful/transactional domain, `>= 1` Tier-1 trigger | **`0 B`** in `AGENTS.md` (route via `domain-deep-workflow.md` + `tdq-deep/SKILL.md`) | **`+2,200–2,800 tok`** (`product-discovery.md` single-read, hard cap `<= 3,000 tok` / `< 11 KB`) | **`<= 2,500 B` (`~700–900 tok`)** compact Discovery Block inside `brief/<slug>.md` (archetype + 3-bucket pitch + defaults; **referenced, NOT duplicated** in `spec`/`plan`) | **`0` extra round-trips:** collapse Archetype defaults + Tier-1 + `muc_qc` into **1** `ask_question` turn; `+10–25s` LLM drafting, `0 ms` added CLI latency |
| **`L3` Deep Inception (`full`)** | Greenfield product, multi-actor billing/auth/hardware/robotics/real-time, or ambiguous business model | **`0 B`** in `AGENTS.md` | **`product-discovery.md` (`<= 3k tok`)** + `interview.md` (`2,615 tok`) + `analyze-research.md` (`2,916 tok`) = `~8.5k tok` ref ceiling | **`<= 4,500 B` (`~1,200–1,500 tok`)** Discovery Matrix in `brief` + `docs/tdq/research/<slug>.md` (`<= 1,500`-char digest offload) | **Max `2` `ask_question` rounds** (Framing -> Edge/Risk sign-off); cap `brief <= 12 KB`, `preview-drilldown.json <= 25 KB` so total `ASP` stays `<= 25–30k` output tok (`<= 1,700s` target wall) |

### 3.3 Exact v2.5 File & Budget Placement Rules (Zero-Regression Guardrails)

1. **Keep `AGENTS.md <= 2,500 B` (`16 B` left):** Do NOT bloat `AGENTS.md` (and NEVER mention `"swarm"` in it per `test_swarm_docs_opt_in.py:387`). Put the `L0..L3` depth selector trigger (`L0/L1 skip`, `L2/L3 load product-discovery.md`) in `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` (`+~220 B` -> `4,344 B / 24,000 B`, loaded ONLY on Express/Deep = **`0 B` cost on `L0`**) and `tools/patches/agy_manifests.py:_DOMAIN_DEEP_WORKFLOW_BODY`.
2. **Create `skills/tdq-deep/references/product-discovery.md` (both `skills/` and `plugins/.../skills/`):** Budget at **`<= 3,000` locked tokens (`~9.5–10.5 KB` English + `i18n-allow` fences)** — leaving `>= 500` tokens headroom under `R13` (`3,500 tok`) and `>= 13 KB` under `< 24,000 B`.
3. **Wire pointers in `SKILL.md` cleanly within line caps:**
   - `tdq-deep/SKILL.md`: currently `30/100` lines (`+2–4` lines -> `32–34/100` lines, `66+` lines headroom).
   - `tdq-spec/SKILL.md`: currently `35/100` lines (`+1–2` lines -> `36–37/100` lines for archetype completeness check in `§2b`/`§3c`/`§6`).
   - Keep `tdq-plan/SKILL.md <= 100` lines (`test_presentation_standards.py:79`) and **avoid backticked `` `Read` ``/`` `Write` ``/`` `Edit` ``/`` `Grep` ``/`` `Task` ``** in any new `.md` unless `skills_and_agents.py:_rewrite_skill_text` is updated (Trap T5).
4. **Do NOT run `tools/build_agy_plugin.py` blindly:** Update `tools/patches/agy_manifests.py`, fix `common_utils.ensure_utf8_import` (`__future__` guard, Trap T3), fix `cli_fixes_a.py` (`tdq_codex_mcp.py`, Trap T2) and `build_agy_plugin.py:537,588` (`tdq-checkportable` / absent `hooks/scripts/`, Traps T1/T4), and sync all 3 `token-budget.json` files + `tdq archify sync-master` before QC.
