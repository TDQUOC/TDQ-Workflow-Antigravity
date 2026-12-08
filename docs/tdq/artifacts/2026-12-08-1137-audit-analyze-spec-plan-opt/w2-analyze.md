# Phase `analyze` & `quick_analyze` Audit (`w2-analyze`)

> **Scope:** Read-only code, config, hook, and live CLI inspection of Phase `analyze` and Express `quick_analyze` in `TDQ-Workflow-Antigravity` (`v2.4.0`, commit `8acd89bd`). Zero source/config mutations performed.

---

## Executive Summary

Phase `analyze` & `quick_analyze` have a strong conceptual backbone — weighted 4-root `tdq skill --match`, 3-section `brief`, 2-tier structured interview with numeric grounding + `muc_qc`, scoped `tdq-explorer` research offload (`docs/tdq/research/<slug>.md`, `<= 1,500`-char digest), and a strict boundary between `ask_question` interviews and plain-chat approval gates.

However, empirical inspection uncovered **4 concrete runtime bugs/drifts**, **severe cross-layer instruction duplication** (`74,280 B` across `rules/` + `tdq-deep/` + `tdq-explorer.md`), **dead or contradictory search/LSP enforcement**, and **unnecessary Express ceremony** (notably `approve quick` secretly enforcing an undocumented Archify `--type flow` render gate while skipping `R14` measurement checks).

---

## 1. Quality & Friction Audit (B0, B1, B2, Interview + `muc_qc` + Swarm Opt-In)

### 1.1 Step B0: `tdq skill --match` (`skill_inventory.py` & `skill_cmd.rs`)
- **Strengths:**
  - Scans 4 AGY roots (`workspace`, `user`, `plugin:<id>`, `builtin`) natively in Rust (`hooks/rust/tdq-dispatch/src/cli/skill_cmd.rs:714-748`), caching `agy plugin list --json` in `.tdq-runtime/agy-plugins-cache.json` keyed by `plugin_config_signature` (`skill_cmd.rs:485-610`).
  - Closed 3-verdict output (`DÙNG` / `NỀN` / `KHÔNG` + 4 closed reasons in `skills/tdq-deep/references/analyze-research.md:20-32`) prevents silent skill omissions and is enforced downstream by `doc_lint` R8 (`scripts/doc_lint.py:380-391`).
- **Friction & Quality Gaps:**
  1. **`--files` tokenizes path segments into `norm_query` and leaks `FRAMEWORK_SKILLS`:** Both `skill_cmd.rs:914-927` and `scripts/skill_inventory.py:674-683` combine `format!("{} {}", query, files.join(" "))` into `norm_query` and `q_tokens`.
     - **Observed live:** Running `TDQ_LOG=0 tdq skill --match "audit analyze spec plan workflow" --files "skills/tdq-deep/SKILL.md,scripts/tdq_state.py" --json` returned `tdq-deep` as **top #1 (`score=11`, `matched_terms: ["analyze", "deep", "tdq"]`)** even though `--include-framework` was NOT set (`exact_name_requested` matched `"tdq-deep"` inside the file path `skills/tdq-deep/SKILL.md`), and `"SKILL.md"` added token `"md"` to boost `migrate-workflows` (`score=4`, `matched_terms: ["md", "skill", "skills", "workflow"]`).
  2. **Hardcoded static trigger/extension tables:** `DOMAIN_TRIGGERS` (`27` skills) and `EXTENSION_BONUSES` (`18` extensions) are duplicated as static constants in `scripts/skill_inventory.py:64-193` and `skill_cmd.rs:54-103`. Newly installed Marketplace/partner plugins receive zero domain/extension boost unless both files are edited.
  3. **Python fallback lacks plugin cache:** `scripts/skill_inventory.py:348-371` invokes `agy plugin list --json` (5s timeout) on every run without `.tdq-runtime/agy-plugins-cache.json`.
  4. **Noisy `--tat-ca` fallback:** `analyze-research.md:18` instructs `re-run with --tat-ca, then sweep visible built-in skills in context`, dumping the full inventory into context when `--match` misses.

### 1.2 Step B1: 3-Dimension Survey Triangle (`LSP -> Grep -> Graphify`)
- **Layer-order contradiction across active instructions:**
  - `plugins/tdq-workflow-agy/rules/AGENTS.md:21`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md:12`, `plugins/tdq-workflow-agy/rules/domain-mcp-first.md:9`, `agents/tdq-explorer.md:13-15`, and `ROW_QUICK_ANALYZE` (`hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:188,195`; `scripts/tdq_state.py:1710-1712,1726`) enforce **`LSP -> Grep -> Graphify`** or **`LSP -> Graphify -> Grep`** (`"grep is the last layer"`).
  - Conversely, `skills/tdq-deep/references/analyze-research.md:36-43` (and `skills/tdq-deep/SKILL.md:23`) mandates query-type routing and puts **`1. Broad Sweep (Grep)`** first (`Unlimited Grep quota in analyze and quick_analyze`).
- **`TDQ:SEARCH` search-order gate is dead in AGY-Native v2.4.0:**
  - `plugins/tdq-workflow-agy/hooks.json:13-41` defines `PreToolUse` matchers ONLY for edit/ask (`--edit-guard`), `run_command` (`--shell-guard`), and `mcp_.*|call_mcp_tool` (`--mcp-guard`). It does **not** attach to `grep_search`, `find_by_name`, `search_directory`, `read_file`, or `view_file`.
  - Under `--shell-guard`, `handle_shell_guard_v2` (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3747-3789`) never invokes `is_search_or_dump_command` (unlike legacy `handle_command_tool` at `pre_tool_use.rs:2152`, which returns `DelegatePython`).
  - `hooks/scripts/search_gate.py` was removed in v2.0.0 (`hooks/scripts/` has `0` `.py` files), and `hooks/rust/tdq-dispatch/src/main.rs:280-297` converts `DelegatePython` into `{}` (`v2-noop` allow) unless `TDQ_DELEGATE_ON_COLD=1`.
- **Graphify friction & stale passthrough:**
  - `tdq graphify` passthrough (`hooks/rust/tdq-dispatch/src/cli/passthrough.rs:39` -> `scripts/tdq_graphify.py`) is a silent no-op: `scripts/tdq_graphify.py:1-109` has no `main()` or `if __name__ == "__main__"`, exiting `0` with zero output (`analyze-research.md:42` explicitly warns of this).
  - `.graphifyignore:11-24` excludes `tests/`, `docs/`, `skills/`, `agents/`, and `plugins/tdq-workflow-agy/`, giving Graphify zero visibility on workflow, skill, doc, or test tasks.
  - On this repo, `graphify-out/graph.json` is `7,768` minutes (~5.4 days) stale (`tdq_lsp.bac7`), and `tdq_graphify.freshness(".")` returns `Outcome(ok=False, stale=True, message='Graphify full inputs changed...')`.
- **`blast_radius` guard vs docs drift:** `evaluate_blast_radius_v2` (`pre_tool_use.rs:3791-3831`) silently rewrites `changed_files` to first 3, `scope` to `"exported"`, and `include_transitive` to `false` (blocking only on empty `changed_files` or open circuit breaker), while `analyze-research.md:44` still presents the limits as manual rules.

### 1.3 Step B2: Web/MCP Research & `tdq-explorer`
- **Broken failover config reference:** `analyze-research.md:60` prescribes failing over from `tavily-primary` to `tavily-backup`, but `plugins/tdq-workflow-agy/mcp_config.json:1-30` defines only `lsp`, `chrome-devtools`, and `tavily-primary` (`tavily-backup` does not exist).
- **`tdq-explorer` tool/model drift:** `agents/tdq-explorer.md:4-5,16` grants `search_web` (no Tavily/Chrome MCP tool names in frontmatter `tools:`) and hardcodes `model: flash`, whereas `ROW_QUICK_ANALYZE` (`state_cmd.rs:190`) instructs handing `tavily-primary` B2 research to a subagent, and `tdq-config.json:91` sets `swarm.role_models.explorer = "gemini-4-hydrogen-high"`.
- **Misleading scoped-write error text:** `is_investigation_artifact_target` (`pre_tool_use.rs:246-256`) correctly allows both `docs/tdq/artifacts/<slug>/*` and flat `docs/tdq/research/<slug>*.md`, yet the deny message at `pre_tool_use.rs:2993` only mentions `docs/tdq/artifacts/{}/`.

### 1.4 2-Tier Interview + `muc_qc` + Swarm Opt-In
- **Strengths:** Clean separation between `ask_question` (clarification/scope/`muc_qc`) and plain-chat consent gates (`quick`, `spec`, `plan`, `commit`) backed by `handle_ask_tool` (`pre_tool_use.rs:2374-2399`). `muc_qc` (`lite|full|ultra`, never offering `off`) + `Karpathy push-back` (`skills/tdq-deep/references/interview.md:50-75`) prevent silent assumptions.
- **Friction & Gaps:**
  1. **Multi-round latency if followed literally:** `interview.md:14-31,66` frames Tier 1 (3–5 scope dimensions + up to 4 numeric groups + inference line correction), Tier 2 (7 axes), and `muc_qc` (`at the end of analyze`) sequentially, risking 2–3 user round-trips unless manually collapsed into one `ask_question` call.
  2. **Over-eager `swarm.ask_on_open: true`:** `tdq-config.json:85-86` defaults `ask_on_open: true` across `ask_lanes: ["full", "quick"]`, forcing `tdq-deep/SKILL.md:26`, `domain-deep-workflow.md:14`, `interview.md:57-61`, and `skills/tdq-deep/references/swarm-orchestration.md:9-15` to ask about Swarm even on small Express (`quick`) edits — conflicting with lightweight Express speed and user rules restricting Swarm to explicit user requests.
  3. **Swarm `plan.json` blocked by `--edit-guard` in `analyze`:** `swarm-orchestration.md:92,113` directs writing `<appData>/brain/<conversation-id>/.system_generated/swarm/plan.json` after spawning initial workers. Because that path lies outside `workspace_root`, `resolve_rel_in_project` returns `None`, so `in_docs` in `handle_edit_guard_v2` (`pre_tool_use.rs:3062-3068`) evaluates to `false` (`unwrap_or(false)`), and `check_code_edit_gates` (`pre_tool_use.rs:3019-3027`) **denies writing `plan.json` with `[TDQ:APPROVE]`** during `analyze`/`spec`/`plan`/`mode`.
  4. **Unwired Swarm PreToolUse guards:** `plugins/tdq-workflow-agy/hooks.json:13-41` has no `swarm|invoke_subagent` matcher, and `handle_pre_tool_use_with_options` (`pre_tool_use.rs:3950-3994`) bypasses `handle_subagent_dispatch` whenever `--edit-guard`/`--shell-guard`/`--mcp-guard` is set — leaving `pre_tool_use.rs:1752-1786` (`workspace:"share"` deny, `implement_mode != "subagent"` deny, `WORKTREE:` `"branch"->"inherit"` rewrite) unexecuted under the shipped `hooks.json`.

---

## 2. Token/Context Overhead & Instruction Duplication

### 2.1 Measured Footprint
- `plugins/tdq-workflow-agy/rules/AGENTS.md`: `22` lines, `2,463 B` (always-on; note `docs/kien-truc.md:123` claims `2,199 B` from v2.0.0)
- `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`: `32` lines, `6,965 B` (model-decision; dense 1-line paragraphs up to 170+ words)
- `plugins/tdq-workflow-agy/rules/domain-mcp-first.md`: `11` lines, `1,312 B`
- `plugins/tdq-workflow-agy/rules/domain-git-safety.md`: `10` lines, `551 B`
- `skills/tdq-deep/SKILL.md`: `44` lines, `5,950 B` (capped at `100` lines in `doc_lint.py:131`, average `135 B/line`)
- `skills/tdq-deep/references/*.md` (6 files): `694` lines, `55,124 B`, **`16,100` locked tokens** (`docs/tdq/token-budget.json`):
  - `swarm-orchestration.md`: `141` lines, `11,225 B`, `3,108` tok
  - `analyze-research.md`: `125` lines, `9,454 B`, `2,907` tok
  - `build-quality.md`: `85` lines, `9,859 B`, `2,865` tok
  - `interview.md`: `94` lines, `8,944 B`, `2,525` tok
  - `soul.md`: `146` lines, `8,254 B`, `2,349` tok
  - `governance-addons.md`: `103` lines, `7,388 B`, `2,346` tok
- `agents/tdq-explorer.md`: `27` lines, `1,915 B`
- **Combined `rules/` (core 4) + `tdq-deep` + `tdq-explorer`:** **`840` lines / `74,280 B`**.

### 2.2 Duplication Matrix (Same Rule Repeated 4–8 Times)
| Rule / Topic | Occurrences across `rules/`, `tdq-deep/`, `references/` |
|---|---|
| 4 plain-chat gates / `phase="mode"` | **8 files:** `AGENTS.md`, `domain-deep-workflow.md`, `domain-mcp-first.md`, `tdq-deep/SKILL.md`, `analyze-research.md`, `interview.md`, `build-quality.md`, `governance-addons.md` (+ `PHASE_TABLE`) |
| 3-tier search (`LSP`/`Grep`/`Graphify`) / B1 | **7 files:** `AGENTS.md`, `domain-deep-workflow.md`, `domain-mcp-first.md`, `tdq-deep/SKILL.md`, `analyze-research.md`, `build-quality.md`, `governance-addons.md` (+ `tdq-explorer.md`) |
| `TDQ:GON` / `<= 50` LOC | **8 files:** `AGENTS.md`, `domain-deep-workflow.md`, `domain-mcp-first.md`, `tdq-deep/SKILL.md`, `soul.md`, `analyze-research.md`, `interview.md`, `build-quality.md` |
| Swarm opt-in / `workspace:"branch"` | **6 files:** `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `interview.md`, `swarm-orchestration.md`, `build-quality.md`, `governance-addons.md` |
| 2-tier Interview / `muc_qc` | **6 files:** `AGENTS.md`, `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, `analyze-research.md`, `interview.md`, `swarm-orchestration.md` |
| B2 / Research Anytime (`1,500` chars) | **5 files:** `AGENTS.md`, `domain-deep-workflow.md`, `domain-mcp-first.md`, `tdq-deep/SKILL.md`, `analyze-research.md` (+ `tdq-explorer.md`) |

- **Primary bloat vector:** `domain-deep-workflow.md` (`6,965 B`) acts as a compressed second copy of `tdq-deep/SKILL.md` (`5,950 B`), `interview.md`, `build-quality.md`, and `tdq-qc-report`, inflating model-decision rule context on every Deep/Express turn. Similarly, `tdq-deep/SKILL.md:32-38` (`Section 3: Build Execution & Team Coordination`) duplicates `build-quality.md` while only Phase `analyze`/`quick_analyze` needs `tdq-deep` upfront.
- **Broken token telemetry scripts:** `scripts/skill_tokens.py:55-61` (`KHOI_PHASE`) and `scripts/doc_lint.py:63-137` (`SKILL_LINE_LIMITS`, `NEEDS_TEMPLATE`) still reference removed v1 skills (`tdq-conventions`, `tdq-intake`, `tdq-build`), causing `skill_tokens.py --theo-phase` to skip non-existent skills and misreport phase token budgets.

---

## 3. Real Bugs & Drifts (Code + Live Probe Verified)

### Bug 1 (CRITICAL): `python3 scripts/tdq_state.py` Silently Returns `{}` (`rc=0`) on Delegated Subcommands
- **Observed live reproduction (isolated `/tmp` project with 1 `.py` file):**
  - `python3 -B -X utf8 scripts/tdq_state.py init 2026-12-08-1140-demo full --cwd <tmp>` -> **exit `0`, stdout `"{}\n"`, stderr `"[...] tdq-dispatch: event=cli route=hot sid=default ms=0.03\n"`** — created **no `state.json`**, skipped the LSP gate, and exited success!
  - By contrast, `tdq state init ... --cwd <tmp>` -> exit `2`, properly enforcing the LSP gate (`LSP is not proven...`), and `python3` in an empty dir (without `.py` files) -> exit `0`, `✅ init: ...`.
- **Root cause (`scripts/tdq_rust_cli.py:84-99, 208-215, 237-266`):**
  1. `_candidate_binaries()` returns `[plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64, bin/tdq-dispatch-darwin-arm64, hooks/rust/tdq-dispatch/target/release/tdq-dispatch]`.
  2. When candidate #1 (`v2.4.0`) legitimately returns `DELEGATE_EXIT = 20` (`tdq_rust_cli.py:35`), `_run_candidate_binary` returns `None` (`tdq_rust_cli.py:237-240`).
  3. **Bug:** `try_run_rust_cli` (`tdq_rust_cli.py:260-266`) **does not stop on `DELEGATE_EXIT`**; it loops to candidate #2 (also `20`) and then candidate #3 (`hooks/rust/tdq-dispatch/target/release/tdq-dispatch`, a stale `Nov 24 18:31` build pre-dating `cli` subcommand support).
  4. Because `tdq_state.py:3698,3711` (and `try_forward_to_rust_cli` at `tdq_rust_cli.py:269`) passes `single_spawn=True`, `_verify_binary` (`--version`) is skipped (`tdq_rust_cli.py:209`). The stale binary interprets `"cli"` as an unknown hook event (`--event cli`), prints `"{}"` (`HookDecision::empty_json()`), and exits `0`!
- **Affected `tdq_state.py` commands (whenever `state_cmd.rs` returns `DELEGATE_EXIT=20`):**
  - `init` when `dir_has_lsp_source_files(root)` is `true` (`state_cmd.rs:1457-1458`).
  - `set phase=idle` when report manifest has `evidence_kind == "committed"` or `child_files` (`state_cmd.rs:1897-1898`), or `archify_source_fingerprint` delegates (`state_cmd.rs:1816,1827`).
  - `set plan_file=...` when `plan_needs_r15_delegate` (`state_cmd.rs:1713-1714`), `set domain_id=...` (`state_cmd.rs:1698`), `set phase=implement|report` when `eval_enabled` is truthy (`state_cmd.rs:1644-1645`), `approve spec` (`R14`, `state_cmd.rs:2326-2327`), `approve plan|quick` (`R15`, `state_cmd.rs:2321-2322`).

### Bug 2 (HIGH): Rung 2 / Rung 6 / Rung 8 / `smoke_lsp` Failures Forcing `--bo-qua-lsp` on `init`
Running `TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check` live on this repo failed with **`check_rc=3`, `4/8 bậc ĐẠT`, `smoke 2/3 tầng trả lời được`**:
- **Rung 2 false fail (`scripts/tdq_lsp.py:316-334, 427-438`):** `_disk_layout_is_agy()` returns `False` when `~/.claude` or `~/.claude.json` coexists with `~/.gemini`. `bac2_mcp()` then ignores `~/.gemini/config/plugins/tdq-workflow-agy/mcp_config.json` and reports `THIẾU (chưa đăng ký trong ~/.claude.json)` — even while `bac4_quyen_tool()` (`tdq_lsp.py:570`) checks `_agy_mcp_configs()` unconditionally and reports `ĐẠT`!
- **Rung 6 false fail (`scripts/tdq_lsp.py:741-787`):** `bac6_cau_hinh_goc_import()` checks ONLY `os.listdir(project)` (repo root) instead of module roots from `lsp_module.do_module`, falsely claiming **`Rust thiếu Cargo.toml`** (which resides at `hooks/rust/tdq-dispatch/Cargo.toml`). Meanwhile `tdq_lsp._language_files` (`461-468`) and `lsp_module._file_cua_git` (`124-142`) fail to skip `plugins/`, `docs/architecture/`, and `docs/tdq/artifacts/`, aggregating standalone `.mjs` files + plugin duplicates + `registry-bundle.js` into `javascript:. (6 file · không có file mốc)` — triggering a Group B blocker (`jsconfig.json`)!
- **`smoke_lsp` false fail (`scripts/tdq_setup.py:516-518`):** Runs bare `agent-lsp doctor` without filtering to project languages; exited `1` (`LSP TRƯỢT · agent-lsp doctor`) because unused `jdtls` (Java) failed, even though Python (`pyright-langserver`), Rust (`rust-analyzer`), and TS/JS (`typescript-language-server`) all reported `Status: ok`.
- **Rung 8 `init` friction (`scripts/lsp_module.py:38, 338-344`; `scripts/tdq_state.py:3234-3266`):** Requires 3-call MCP verification per detected module (`javascript:.`, `python:.`, `rust:hooks/rust/tdq-dispatch`) every `24h`, causing nearly all recent `build` requests (`docs/tdq/reports/2026-11-02`..`11-29`) to open via `--bo-qua-lsp`. Note also `state_cmd.rs:1457-1460` delegates `init` to Python whenever `dir_has_lsp_source_files(root)` is true (and drops `--bo-qua-lsp` in its fallback branch).

### Bug 3 (HIGH): `docs/kien-truc.md` Severe Staleness
`tdq-deep/SKILL.md:23` and `analyze-research.md:10` instruct reading `docs/kien-truc.md` completely in every `analyze` phase, yet:
- Lines `3-4`: still marked `NHÁP — chờ user chốt` (`2026-08-15`).
- `## Tầng` (`10-17`) & `## Luật gọi` (`21-29`): still describe deleted `.claude-plugin/`, `.codex-plugin/`, `.opencode/plugins/`, `build_portable.py --sinh-agy`, and `hooks/scripts/` (`6` Claude Code hooks on `5` events; `hooks/scripts/` is now empty), and assert `Chỉ scripts/tdq_state.py được ghi docs/tdq/state.json` (ignoring Rust `state_cmd.rs`).
- `## Hub` (`36-43`): still lists deleted `cmd_build()` from `build_portable.py`.
- `## Đã chốt` (`46-118`): points to removed v1 files (`skills/tdq-conventions/`, `skills/tdq-build/`, `hooks/scripts/{luat_gon,search_gate,lsp_gate}.py`). Even the `2026-11-29` `v2.0.0` note (`119-129`) is stale vs `v2.4.0` (`AGENTS.md` is `2,463 B`, not `2,199 B`).

### Bug 4 (MEDIUM): `state_cmd.rs` vs `tdq_state.py` Timezone Drift & Missing `luat-gon` Markers
- **Mixed timezone offsets in `state.json`:** `state_cmd.rs:346-348` (`now_iso_offset`) appends `+00:00` onto UTC timestamps, whereas `tdq_state.py:500-501` (`now_iso`) writes local offset (`+07:00`). Observed live in today's `docs/tdq/state.json`: `phase_history` has `11:37:27+07:00` (`idle`) followed by `04:37:27+00:00` (`analyze`).
- **Missing `<!-- luat-gon:bat-dau -->` markers in `soul.md`:** `hooks/rust/tdq-dispatch/src/events/session_start.rs:264-269` looks for `<!-- luat-gon:bat-dau -->` ... `<!-- luat-gon:ket-thuc -->` inside `skills/tdq-deep/references/soul.md`, which contains neither marker (`0` matches in `skills/`), forcing non-`--silent-on-idle` `SessionStart` calls to fall back to `DelegatePython`.

---

## 4. Express (`quick_analyze`) vs Deep (`analyze`) Audit

### 4.1 Unnecessary Ceremony Still Paid by Express
1. **Undocumented Archify Flow HTML Gate on `approve quick` (`state_cmd.rs:2028-2055`, `tdq_state.py:2651-2690`):** `run_approve_archify_gate` / `_archify_gate` skips `target == "plan"`, skips `spec` on non-`full` lanes, **and DOES NOT skip `target == "quick"`**. Unless `work_kind == "investigate"` or `--bo-qua-archify` is passed, `approve quick` refuses approval until `docs/tdq/plan/<slug>-flow.html` + `.manifest.json` (`--type flow`) are rendered — an extra heavy Archify pass completely unmentioned in `tdq-deep/SKILL.md:28`, `analyze-research.md:75-87`, and `ROW_QUICK`.
2. **Duplicate Brief + Mini-Plan authoring:** `quick_analyze` (`tdq-deep/SKILL.md:27-28`, `state_cmd.rs:192`, `tdq_state.py:1721`) instructs writing the full 3-section `docs/tdq/brief/<slug>.md` AND then a `<= 40`-line `docs/tdq/plan/<slug>.md`, duplicating scope, touch table, capabilities, and B0/B2 skip reasons across two files.
3. **Hostile `R15` vs `<= 40`-line cap collision (`doc_lint.py:651-657, 836-902`):** `R15` recognizes Express only if `# QUICK` or `Lane: quick` appears in the first 15 lines (`_is_quick_plan`), which neither `tdq-deep/SKILL.md:28` nor `analyze-research.md:75-87` requires; otherwise `R15-Full` (8 sub-fields/task + `## Phân bổ Model & Effort`) fires. Even under `# QUICK`, `R15-Compact` demands 5 sub-fields per code task + `Ownership Map` (`>= 2` tasks) + `DoD` inside `<= 40` lines.
4. **Swarm Opt-In prompt on Express (`tdq-config.json:85-86`, `interview.md:57-58`):** `ask_lanes` includes `"quick"`, forcing Swarm opt-in questions on small 3-file Express tweaks.
5. **Contradictory chat summary cap (`state_cmd.rs:205`, `tdq_state.py:1741`):** `ROW_QUICK` still mandates `"present a summary of at most 10 lines in chat"`, directly contradicting `domain-deep-workflow.md:28` (`Do NOT cram chat replies into an 8–16 line cap`) and `tdq-deep/SKILL.md:28`.

### 4.2 Checks Missed in Express
- **No `R14` (`Đo trước` + fallback) check:** `approve quick` skips `_r14_gate` (`tdq_state.py:2591`, `state_cmd.rs:2325`).
- **No explicit `implement_mode` or `plan_file` state binding:** `approve quick` jumps straight to `phase="implement"` (`state_cmd.rs:2303-2305`) leaving `implement_mode = null` (unless `--mode` is passed) and `plan_file = null` (relying on implicit `docs/tdq/plan/<slug>.md` fallback at `pre_tool_use.rs:3276-3281`).
- **Late Master Architecture Coverage awareness:** `domain-deep-workflow.md:19` blocks `phase=report`->`idle` unless `docs/tdq/models/registry/` has 0 gaps, yet `quick_analyze` has no lightweight check to flag `registry/` updates upfront before implementation.

---

## 5. Ranked Optimization Proposals

| Rank | Optimization | Quality Impact | Speed / Token Impact | Effort / Risk |
|---|---|---|---|---|
| **P0-1** | **Stop `DELEGATE_EXIT` fallthrough in `tdq_rust_cli.py` + purge stale `target/release/tdq-dispatch`:** When any verified candidate returns `20`, immediately return `None` to Python (never iterate to stale `target/release/`), and always verify binary version or match single resolved binary. | Fixes silent `{}` no-ops on `init`, `set phase=idle`, `approve`, `set plan_file` | Eliminates extra failed process spawns on delegated commands | **Low** (10 LOC in `scripts/tdq_rust_cli.py`) |
| **P0-2** | **Fix `tdq_lsp.py` Rung 2/6 + `smoke_lsp` + exclude `plugins/` & `docs/`:** Let `bac2_mcp` check `_agy_mcp_configs()` unconditionally; check module roots in `bac6`; ignore `plugins/`, `docs/architecture/`, `docs/tdq/artifacts/` in file sniffs; filter `agent-lsp doctor` to project languages in `smoke_lsp`. | Unblocks real LSP checks instead of normalizing `--bo-qua-lsp` across every request | Removes `~8-12` manual MCP verification calls when false modules (`javascript:.`) disappear | **Medium** (`tdq_lsp.py`, `lsp_module.py`, `tdq_setup.py`, `config_cmd.rs`) |
| **P1-1** | **Fix `tdq skill --match --files` leak + unify plugin cache:** Tokenize `--files` only for `file_bonus` (extension/glob), never merge file paths into `norm_query`/`q_tokens` for `exact_name_requested` or word matching; add `.tdq-runtime/agy-plugins-cache.json` to Python `skill_inventory.py`; derive triggers from `SKILL.md` frontmatter keywords. | Eliminates false `tdq-deep` / `migrate-workflows` B0 noise; supports new Marketplace plugins automatically | Saves B0 re-runs (`--tat-ca`) and removes up to 5s Python `agy plugin list` spawn | **Low–Med** (`skill_cmd.rs`, `skill_inventory.py`) |
| **P1-2** | **Align Express (`quick_analyze`) contract:** Exempt `approve quick` from Archify `--type flow` (render Archify once at `report`), fold `quick` brief + mini-plan into 1 file (`# QUICK` header auto-recognized by `R15-Compact`, `<= 60` lines), set `swarm.ask_lanes: ["full"]`, remove the stale `<= 10`-line chat cap in `ROW_QUICK`, and run lightweight `R14` numeric check on `approve quick`. | Closes R14 blind spot while removing contradictory/impossible Express rules | Saves 1 full file write + 1 Archify HTML render + 1 Swarm interview prompt per Express request | **Medium** (`state_cmd.rs`, `tdq_state.py`, `tdq-config.json`, `tdq-deep` docs) |
| **P1-3** | **Deduplicate `domain-deep-workflow.md` + `tdq-deep/SKILL.md` + refresh `docs/kien-truc.md`:** Trim `domain-deep-workflow.md` (`6,965 B` -> `~1.5 KB` phase pointers) and `tdq-deep/SKILL.md` Section 3 (pointer to `build-quality.md`); fix `docs/kien-truc.md` to match AGY-Native v2.4.0; update `skill_tokens.py` (`KHOI_PHASE`) and `doc_lint.py` (`SKILL_LINE_LIMITS`, `NEEDS_TEMPLATE`). | Eliminates conflicting B1 search orders, missing `tavily-backup`, and stale v1 file paths | Cuts **~6–8 KB** (~1,800–2,500 tokens) of duplicate/stale always-loaded/phase context | **Low–Med** (docs + `doc_lint.py`/`skill_tokens.py`) |
| **P2-1** | **Allow Swarm `plan.json` in `--edit-guard` + wire `swarm` hook or clean docs + unify `tdq graphify` CLI:** Exempt `<appData>/brain/*/.system_generated/swarm/plan.json` from `in_docs=false` `[TDQ:APPROVE]` denial; remove dead `TDQ:SEARCH` rhetoric (or enforce `search_gate` natively); add `main()` CLI to `tdq_graphify.py` (`freshness`, `status`, `query`); fix `state_cmd.rs` local timezone offset & `soul.md` `luat-gon` markers. | Fixes broken `plan.json` writes in `analyze` and makes `tdq graphify` functional | Reduces hook retries & dead shell calls during `analyze` | **Medium** (`pre_tool_use.rs`, `tdq_graphify.py`, `state_cmd.rs`) |
