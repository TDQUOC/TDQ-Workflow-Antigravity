# S1 Code Grounding — Module Boundaries, Version Bump Spots & Token/Registry Mechanics (`TDQ-JARVIS v2.5.0`)

> **Request:** `2026-12-11-0127-tdq-jarvis-v25-build` · **Worker:** `s1-spec-code-ground` · **Baseline:** `feat/2026-12-11-0127-tdq-jarvis-v25-build` @ `b295c440` (`tdq-workflow-agy` `v2.4.2`) · **Constraint:** Read-only audit; zero source/state edits.

---

## Executive Summary (BLUF)

Direct inspection of disk files, live `tdq` CLI execution, and full `rg -n --hidden` scans identified four concrete grounding facts that `Spec §2` must lock before coding:

1. **Version Bump Lockstep (`2.4.2` → `2.5.0`):** Exactly **19 active files** (including 1 runtime stamp `docs/tdq/.tdq-phat-hanh.json` checked by `session_start.rs:117` against `CARGO_PKG_VERSION`) contain live `2.4.2` strings/assertions that must bump together, while **historical entries** (`CHANGELOG.md:5`, `docs/kien-truc.md:51`, past `docs/tdq/{brief,artifacts,reports,research}/`) must remain untouched. `plugins/tdq-workflow-agy/README.md:5` also carries a stale `tdq-dispatch 2.4.2` bullet not emitted by `tools/patches/agy_manifests.py:285-295`.
2. **`token_budget.py` Has No `--khoa` Flag & Bans Fallbacks:** Neither `scripts/token_budget.py` nor Rust `scanners.rs:1141` accepts `--khoa`. Re-locking runs via `python3 scripts/token_budget.py [--goc <dir>]` (`!kiem` -> `DELEGATE_EXIT = 20` in Rust -> Python `sinh_khoa`). When `anthropic_tokenizer` is absent in system Python and `.venv-tokens/` (currently **missing on this Mac**), `token_budget.py` **strictly refuses heuristic fallback** and exits `3` (`ThieuThuVienDem`). Additionally, `tools/patches/skills_and_agents.py:159` hardcodes a Windows-only `C:\Users\admin\...` path in `relock_token_budget()`, and `sinh_khoa()` writes only `docs/tdq/token-budget.json`, so `scripts/defaults/token-budget.json` and `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` must be explicitly synced.
3. **Master Registry `sync-master` Contract (`123/123` → `124+/124+`):** Live `tdq archify status` reports `status="current"`, `required=123`, `covered=123`, `gaps=0`, `spine_errors=0` across `75` nodes and `7` `root_flows`. Adding `scripts/tdq_memory.py` matches `required_globs` (`scripts/*.py`) and **will fail `tdq archify status` with a `coverage_gap`** unless bound (`evidence_kind: "working-tree"`, valid `symbol_ref`) into `docs/tdq/models/registry/nodes/` before `tdq archify sync-master`.
4. **`soul.md` Two-Hat Marker Guard (`session_start.rs:260-287`):** Rust strictly slices between verbatim `"<!-- luat-gon:bat-dau -->"` and `"<!-- luat-gon:ket-thuc -->"`, then filters `### ` headings (`### Intensity table`, `### RIGHT / WRONG for this law`, `### Extra at level ultra`). Hat 1 (`TDQ:CONSULT`) rules MUST stay outside those markers; Hat 2 (`TDQ:GON`) subsections inside must keep exact `### ` header spellings and never place a `## ` heading after a skipped `### ` block.

---

## 1. Exact Version Bump Inventory (`2.4.2` → `2.5.0`)

Verified via `rg -n --hidden --no-ignore-vcs -F '2.4.2' .` (excluding `hooks/rust/tdq-dispatch/target/**`).

### 1.1 Files That MUST Bump in Lockstep (`v2.5.0`)

| Group | Exact `file:line` | Current Text / Value | Source vs Generated / Lockstep Role |
|---|---|---|---|
| **Rust Crate** | `hooks/rust/tdq-dispatch/Cargo.toml:3` | `version = "2.4.2"` | Primary Rust `CARGO_PKG_VERSION` (read by `lib.rs:21,28`, `mod.rs:164,170`, `session_start.rs:117`). |
| **Rust Lock** | `hooks/rust/tdq-dispatch/Cargo.lock:285` | `version = "2.4.2"` (`tdq-dispatch` pkg) | Auto-refreshed by `cargo test --locked` / `cargo check` after `Cargo.toml:3` bump (note: `--locked` fails if `Cargo.lock` is stale!). |
| **Root Config** | `tdq-config.json:2` | `"version": "2.4.2",` | Source config copied by `tools/build_agy_plugin.py:541-543`. |
| **Plugin Config** | `plugins/tdq-workflow-agy/tdq-config.json:2` | `"version": "2.4.2",` | Generated copy of `tdq-config.json`. |
| **Rust CLI Shim (Src)** | `scripts/tdq_rust_cli.py:35` | `DEFAULT_PLUGIN_VERSION = "2.4.2"` | Fallback version when `plugin.json` is unreadable (`:132`). |
| **Rust CLI Shim (Mirror)** | `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py:35` | `DEFAULT_PLUGIN_VERSION = "2.4.2"` | LF-synced copy via `scripts/sync_plugin_scripts.py` / `build_agy_plugin.py`. |
| **Installer** | `install.py:128,129` | `default: str = "2.4.2"` + docstring | Default expected version fallback in `_read_expected_version()`. |
| **Build Patcher Source** | `tools/patches/agy_manifests.py:8,12,19,78,146` | `PLUGIN_VERSION = "2.4.2"`, docstrings, description, `_AGENTS_MD_V2` header `# TDQ Workflow — AGY-Native v2.4.2` | **Single source of truth** for compiled plugin manifests (`plugin.json`, `manifest.json`, `README.md`, `rules/AGENTS.md`). |
| **Build Entrypoint** | `tools/build_agy_plugin.py:2,620` | Docstring & `argparse` description (`v2.4.2`) | Build CLI metadata. |
| **Patchers Pkg** | `tools/patches/__init__.py:1` | Package docstring (`v2.4.2`) | Build package metadata. |
| **Compiled `plugin.json`** | `plugins/tdq-workflow-agy/plugin.json:4,6` | `"version": "2.4.2"`, `"description": "AGY-Native v2.4.2 ..."` | Generated by `agy_manifests.generate_plugin_json` (`:11-42`); read by `tdq_rust_cli.py:119` & `install.py:133`. |
| **Compiled `manifest.json`** | `plugins/tdq-workflow-agy/manifest.json:3` | `"version": "2.4.2",` | Generated by `agy_manifests.generate_manifest_and_readme` (`:266-284`); checked against `Cargo.toml` in `.github/workflows/build-rust-hooks.yml:120-125`! |
| **Compiled `AGENTS.md`** | `plugins/tdq-workflow-agy/rules/AGENTS.md:1` | `# TDQ Workflow — AGY-Native v2.4.2` | Overwritten by `agy_manifests.generate_two_tier_rules` (`:257-264`) from `_AGENTS_MD_V2`. |
| **Compiled `README.md`** | `plugins/tdq-workflow-agy/README.md:1,5` | Line `1` (`v2.4.2`) generated by `agy_manifests.py:286`; **Line `5`** (`tdq-dispatch 2.4.2`) is stale leftover text not emitted by `agy_manifests.py:285-295` | Re-run `build_agy_plugin.py` regenerates clean `README.md` (removes/updates line 5 if `agy_manifests.py` keeps template). |
| **Test Assertions** | `tests/test_agy_v2_budget.py:118,120,124` | `assert plugin_meta["version"] == "2.4.2"`, `assert cfg.get("version") == "2.4.2"` | Hardcoded version assertions (`test_manifests_version_2_0_0_and_mcp_policy_guidance`). |
| **Test Assertions** | `tests/test_install_agy_v2.py:153,154` | `assert agy_manifests.PLUGIN_VERSION == "2.4.2"` | Hardcoded `PLUGIN_VERSION` assertion (`test_agy_manifests_v2_plugin_and_hooks_json`). |
| **Repo README** | `README.md:1,3,145,147,187,208` | Title, badge `version-2.4.2`, §5 headings/body, hook version `2.4.2` | Active user-facing documentation. |
| **Antigravity README** | `README-Antigravity.md:3,18` | `v2.4.2`, `tdq-dispatch 2.4.2` | Active distribution documentation. |
| **Architecture Doc** | `docs/kien-truc.md:1,3,28` | `# Hồ sơ kiến trúc — TDQ Workflow (AGY-Native v2.4.2)`, status line (`:3`), Hub header (`:28`) | Active architecture contract (bump lines `1, 3, 28` + append `2026-12-11 (v2.4.2 → v2.5.0)` bullet under `## Đã chốt`; **preserve line `51`**). |
| **Runtime Stamp** | `docs/tdq/.tdq-phat-hanh.json:2` | `"phien_ban": "2.4.2",` | Checked by `session_start.rs:117` (`phien_ban == CARGO_PKG_VERSION`) and `scripts/tdq_setup.py:1631-1689`. If left at `2.4.2` after Rust binary hits `2.5.0`, non-silent `SessionStart` falls back to `DelegatePython` (`stamp_ready` returns `false`). Note `tdq_setup.py:1666-1678` checks legacy `.claude-plugin`/`.codex-plugin` paths (`None` in AGY-Native), so `docs/tdq/.tdq-phat-hanh.json` must be refreshed explicitly during P2 setup/install! |

> **Critical Release Lockstep Rules (`build-rust-hooks.yml:118-146`, `tdq_rust_cli.py:191-203`, `build_agy_plugin.py:420-448`):**
> - Do **NOT** bump `Cargo.toml` or `manifest.json` / `plugin.json` out of sync: CI fails if `manifest.json` != `Cargo.toml` or binary `--version` != `Cargo.toml`.
> - Once `plugin.json` becomes `2.5.0`, `tdq_rust_cli.py:191-203` rejects any `2.4.2` binary and silently falls back to Python, and `build_agy_plugin.py:442-448` raises `RuntimeError` unless `--allow-host-only-skew` is passed (dev builds) or all 4 target binaries (`tdq-dispatch.exe`, `tdq-dispatch-linux-x86_64`, `tdq-dispatch-darwin-arm64`, `tdq-dispatch-darwin-x64`) + `bin-versions.json` are staged at `2.5.0`. Note: `plugins/tdq-workflow-agy/bin/` and `bin/` currently contain 3 binaries (missing `tdq-dispatch-darwin-x64`) and no `hooks/rust/tdq-dispatch/prebuilt/` folder.

### 1.2 Historical Lines That MUST NOT Be Bumped

| File / Pattern | Exact Lines | Why Excluded |
|---|---|---|
| `CHANGELOG.md:5` | `## 2.4.2 — 2026-12-08` | Historical release section; add a new `## 2.5.0 — 2026-12-11` section **above** line `5`. |
| `docs/kien-truc.md:51` | `- 2026-12-08 (v2.4.1 → v2.4.2): ...` | Historical `## Đã chốt` ledger entry; append a new `v2.4.2 → v2.5.0` bullet below it. |
| `docs/tdq/brief/**`, `docs/tdq/artifacts/**`, `docs/tdq/reports/**`, `docs/tdq/research/**` | e.g. `2026-12-10-2348-*`, `2026-12-11-0022-*`, `2026-12-11-0127-*` (baseline notes) | Immutable historical request records & audit evidence (`v2.4.2` baseline provenance). |
| `hooks/rust/tdq-dispatch/target/**` | `target/debug/build/.../*.d`, `target/flycheck0/*` | Generated Cargo build artifacts; regenerated automatically on `cargo build`/`test`. |

---

## 2. `token_budget.py` Re-Lock & Master Registry Mechanics

### 2.1 `scripts/token_budget.py` + `scripts/skill_tokens.py` + Rust `scanners.rs`

1. **CLI Surface (Correction — `--khoa` Flag Does NOT Exist):**
   - `scripts/token_budget.py:163-170` defines ONLY `--kiem` (`store_true`) and `--goc` (`default=ROOT`). There is **no `--khoa` flag** (passing `--khoa` exits `2` via `argparse`).
   - **Check mode (`--kiem`):** `python3 scripts/token_budget.py --kiem [--goc <dir>]` (`:174-194`). First tries Rust `tdq-dispatch cli --expect-version <v> token-budget --kiem --goc <dir>` (`single_spawn=True`); on `None` (disabled/mismatch), falls back to Python `kiem_khoa(args.goc)` (returning exit `1` if any `skills/*/references/**/*.md` exists while `_resolve_lock_path(args.goc)` is `None`).
   - **Generate / Re-lock mode (no `--kiem`):** `python3 scripts/token_budget.py [--goc <dir>]` (`:195-202`).
   - **Rust `scanners.rs:1140-1184` (`run_token_budget`):** Supports `--kiem` and `--goc <dir>` ONLY. Whenever `!kiem` (`:1154-1156`), Rust returns `DELEGATE_EXIT = 20` so `tdq budget` / `tdq token-budget` (via `cli/mod.rs:91` or `cli/passthrough.rs:21`) delegates generation to Python `token_budget.py`.
   - **`tdq finish` callers:** `scripts/tdq_finish.py:192-217` runs `token_budget.sinh_khoa(project)` when `.md` files under watched paths change (skipping cleanly on `ThieuThuVienDem`). By contrast, Rust `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs:548-590` only calls `run_budget_cmd(&["--kiem", "--goc", ...])` and returns `skip: no token counter on this machine` when generation (`[]`) yields `DELEGATE_EXIT` or lockfile is missing.

2. **Token Counting Mechanics (ZERO Heuristic Fallback):**
   - `sinh_khoa(goc)` (`token_budget.py:108-133`) collects `skills/*/references/**/*.md` (`VUNG`, `:52,76-81`) sorted by POSIX relative path, reads UTF-8 text, and resolves a real counter via `scripts/skill_tokens.py`:
     1. `skill_tokens.nap_bo_dem()` (`skill_tokens.py:91-103`): tries `from anthropic_tokenizer import count_tokens` in the running Python process.
     2. On `ImportError` -> raises `ThieuThuVienDem` -> `token_budget.py:123-124` calls `skill_tokens.dem_qua_venv(van)` (`skill_tokens.py:113-129`), which spawns **one batch JSON subprocess** using `VENV_PYTHON` = `os.environ.get("TDQ_TOKENS_VENV")` or `<ROOT>/.venv-tokens/bin/python` (POSIX) / `<ROOT>/.venv-tokens/Scripts/python.exe` (Windows) (`skill_tokens.py:46-48`).
     3. If `VENV_PYTHON` does not exist or fails (`proc.returncode != 0`), `dem_qua_venv` raises `ThieuThuVienDem`, and `token_budget.py:198-201` prints `"token_budget.py: no token counter — see scripts/skill_tokens.py to install one"` and **exits `3`**. **No `bytes/4` or character-count heuristic exists anywhere in `token_budget.py` or `skill_tokens.py`** (`context_surface.py:45` uses `BYTES_PER_TOKEN = 4` solely for surface estimation tables, explicitly disallowed by `skill_tokens.py:19-20` for R13).
   - **Live Environment Observation on Mac:** Both `python3 -c 'import anthropic_tokenizer'` and `ls .venv-tokens/` fail today (`ModuleNotFoundError` / missing directory). `python3 scripts/token_budget.py --kiem` currently passes (exit `0`) via SHA-256 verification against the existing lockfile, **but re-locking new/edited `.md` references for `v2.5.0` will exit `3` until `.venv-tokens` is created** (`python3 -m venv .venv-tokens && .venv-tokens/bin/pip install anthropic-tokenizer==0.1.0`, `skill_tokens.py:49-50`).
   - **Build Trap in `tools/patches/skills_and_agents.py:155-171`:** `tools/build_agy_plugin.py:590` calls `relock_token_budget(stage)`, which hardcodes a Windows developer path (`C:\Users\admin\...\.venv-tokens\Scripts\python.exe`) if `TDQ_TOKENS_VENV` is unset, then invokes `stage/scripts/token_budget.py --goc <stage>`. On macOS/Linux, `stage` has no `.venv-tokens/`, so `build_agy_plugin.py` will fail at line `590` unless `TDQ_TOKENS_VENV` is exported (or `relock_token_budget` also checks `<WORKSPACE_ROOT>/.venv-tokens/bin/python`).

3. **Verification Rules (`kiem_khoa`, `scanners.rs:1117-1138`, `doc_lint_cmd.rs:964-994`, `doc_lint.py:574-598`):**
   - `sha_file(duong)` (`token_budget.py:66-73`) & Rust (`scanners.rs:1126-1127`, `doc_lint_cmd.rs:986`): read UTF-8, normalize `\r\n` -> `\n`, compute lowercase hex `SHA-256`.
   - Cap constant: `TRAN_TOKEN = 3500` (`token_budget.py:48`, `scanners.rs:1133`, `doc_lint_cmd.rs:989`).
   - Emits 3 exact finding types per file in `skills/*/references/**/*.md`: missing record in lock, `sha256` mismatch (stale), or `token > 3500`.
   - Also consumed by `scripts/doc_index.py:262-265` (triggers auto-TOC indexing when `token >= 2000` or `lines >= 90`) and `scripts/tdq_meta_gate.py:349-360`.

4. **All 3 `token-budget.json` Paths Verified on Disk:**

| Path | Current State | SHA-256 | Update Behavior |
|---|---|---|---|
| `docs/tdq/token-budget.json` | 50 lines, 12 entries (`max = 3,196` tok: `presentation-standards.md`) | `27fe6579924be7425bced5ad4cacbb1da6b9e91a3219712544f300c781ef8145` | Written directly by `token_budget.sinh_khoa(ROOT)`. Primary lookup in `_resolve_lock_path` / `resolve_budget_lock_path` / `resolve_token_lock_path`. |
| `scripts/defaults/token-budget.json` | Identical (50 lines, 12 entries) | `27fe6579924be7425bced5ad4cacbb1da6b9e91a3219712544f300c781ef8145` | Bundled fallback when `docs/tdq/token-budget.json` is absent (`scanners.rs:1112`, `doc_lint_cmd.rs:910`, `token_budget.py:90`). **NOT auto-updated by `sinh_khoa(ROOT)` — must be copied explicitly!** |
| `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` | Identical (50 lines, 12 entries) | `27fe6579924be7425bced5ad4cacbb1da6b9e91a3219712544f300c781ef8145` | Plugin mirror synced from/to `scripts/defaults/` via `sync_plugin_scripts.py` / `build_agy_plugin.py` (Note: `sync_plugin_scripts.py` copies `plugins/.../scripts/` -> `scripts/`, while `build_agy_plugin.py` copies `scripts/` -> `plugins/.../scripts/` — sync direction matters!). |

### 2.2 Master Registry & `tdq archify sync-master` Mechanics

1. **Live Baseline (`tdq archify status`):**
   - Output verified live: `status: "current"`, `manifest_path: "docs/architecture/manifest.json"`, `required=123`, `covered=123`, `gaps=0`, `spine_errors=0`.
   - `docs/tdq/models/master.model.json:100-120` (`coverage_contract`) defines:
     - `master_pipeline_flow`: `"flow_master_pipeline"` (must be `root_flows[0]`, `depth=1`, non-empty `sub_flow.steps`).
     - `subsystem_flows` (`6` reachable roots): `flow_system_overview`, `flow_pipeline_lifecycle`, `flow_rust_cli`, `flow_hooks_gates`, `flow_search_archify`, `flow_setup_mcp_verify`.
     - `required_globs` (**123 matched files today**):
       - `hooks/rust/tdq-dispatch/src/*.rs` + `src/cli/*.rs` + `src/events/*.rs` -> `30` files
       - `scripts/*.py` -> `73` files
       - `plugins/tdq-workflow-agy/rules/*.md` -> `11` files
       - `plugins/tdq-workflow-agy/skills/*/SKILL.md` -> `5` files
       - `plugins/tdq-workflow-agy/agents/*.md` -> `4` files
   - `docs/tdq/models/registry/index.json`: `schema_version: "1.0"`, `max_depth: 6`, `node_count: 75` (`75` files in `docs/tdq/models/registry/nodes/`), `3` recorded anchor cycles (`gate_stop_verify -> flow_hooks_gates`, `detail_cycle_dfs_guard -> op_ast_dirty_compute`, `life_finish_qc_idle -> flow_master_pipeline`).

2. **Current 7 Spine Flows & 75 Registered Nodes (`docs/tdq/models/registry/nodes/`):**

| Root Spine Flow (`col/step` chain) | Direct Step Nodes | Leaf / Sub-Flow Nodes Linked Beneath (`75` total) |
|---|---|---|
| `flow_master_pipeline` (`root_flows[0]`) | Links `st_stage_1`..`st_stage_6` across the 6 subsystem flows below | — |
| `flow_system_overview` (`5` steps) | `sys_rules_core`, `sys_skills_pack`, `sys_agents_roles`, `sys_config_domains`, `sys_runtime_foundation` | `sys_rules_domain_mcp`, `sys_rules_lang_app`, `sys_rules_lang_infra`, `sys_skills_qc_setup`, `life_auto_skill`, `sys_agent_reviewer`, `sys_knowledge_debt`, `sys_debt_markers` |
| `flow_pipeline_lifecycle` (`6` steps) | `life_state_machine`, `life_auto_skill`, `life_doc_lint_plan`, `life_multi_agent`, `life_timing_transcript`, `life_finish_qc_idle` | `life_pause_resume`, `life_lease_lock`, `life_token_budget`, `life_doc_hygiene`, `life_plan_scaffold_detail`, `life_token_step_audit`, `life_ccr_store`, `arch_incremental_sync` |
| `flow_rust_cli` (`6` steps) | `rust_cli_frontdoor`, `rust_cli_wave1_core`, `rust_cli_wave2_tools`, `rust_cli_wave3_orch`, `rust_cli_passthrough`, `rust_cli_3os_build` | `rust_cli_skill_doc`, `rust_cli_team_ledger` |
| `flow_hooks_gates` (`5` steps) | `hook_lifecycle_observers`, `gate_command_rtk`, `gate_search_order`, `gate_edit_guard`, `gate_stop_verify` | `hook_post_events`, `hook_rust_infra`, `rtk_probe_rewrite`, `detail_rtk_collision_guard`, `arch_lsp_ladder`, `gate_deny_handler`, `stop_disk_diff_check`, `detail_stop_unfinished_check` |
| `flow_search_archify` (`6` steps) | `arch_lsp_ladder`, `gate_search_order`, `arch_model_validate`, `arch_incremental_sync`, `arch_portal_build`, `arch_delivery_engine` | `search_triangle_rules`, `op_ast_dirty_compute`, `detail_tree_sitter_sha256`, `detail_cycle_dfs_guard`, `op_stage_slices_svg`, `arch_richness_coverage_gate`, `detail_atomic_publish` |
| `flow_setup_mcp_verify` (`6` steps) | `setup_installer_state`, `setup_mcp_security`, `setup_doc_server`, `verify_test_engine`, `verify_eval_vision`, `verify_simulate_sync` | `setup_status_html`, `setup_devtools_mcp`, `verify_test_reporting`, `verify_skill_runtime_bench`, `verify_vision_diff` |

3. **Exact Files & Contract Needed for `tdq archify sync-master` in `v2.5.0`:**
   - **`scripts/tdq_memory.py` (REQUIRED for Coverage Gate):** Matches `scripts/*.py` in `required_globs`. Must be added either to a new Logic Node (e.g. `docs/tdq/models/registry/nodes/sys_working_memory.json` with `evidence_kind: "working-tree"`, `symbol_ref: "scripts/tdq_memory.py:<entry_fn>"`, valid `span_binding`, and linked as a `sub_flow` step from `sys_config_domains.json` or `flow_system_overview.json` so it stays reachable from `flow_master_pipeline`) or into an existing node's `sources` array (`sys_knowledge_debt.json` / `life_finish_qc_idle.json`). *Warning:* `sync_master` runs `sync_registry_index(..., include_planned=False)` (`tdq_archify.py:1156`), so every node in `docs/tdq/models/registry/nodes/` MUST use `evidence_kind: "working-tree"` (never `"planned"`).
   - **`skills/tdq-deep/references/product-discovery.md` & `skills/tdq-deep/references/expert-personas.md` (+ plugin mirrors):** Not matched by `required_globs` (which only checks `skills/*/SKILL.md`), **but** covered by `master.model.json:5-13` `source_paths` (`"skills"`, `"plugins/tdq-workflow-agy/skills"`). Update `sys_skills_pack.json` (`what_goes_where` + `sources`) to register both reference handbooks, and update `sys_rules_core.json` / `hook_lifecycle_observers.json` for `soul.md` Two-Hat.
   - **12 Domain Packs (`scripts/defaults/domains/*.json` & `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`):** Covered by `source_paths: ["scripts"]` (though not in `required_globs`); update `sys_config_domains.json` (`natural_explanation`, `sources`, note rename `research-rca.json` -> `deep-research.json` + 4 new packs) and any changed view JSON (`docs/tdq/models/overview.json`, `docs/tdq/models/pipeline-lifecycle.json`, `docs/tdq/models/hooks-and-gates.json`, `docs/tdq/models/search-and-archify.json`).
   - **Any new `.rs` module** (if added under `hooks/rust/tdq-dispatch/src/`): also matches `required_globs` and must be bound in `docs/tdq/models/registry/nodes/`.
   - **Sync execution order (`tdq_archify.py:1549-1590`):** Run `build_agy_plugin.py` + `sync_plugin_scripts.py` FIRST so `plugins/tdq-workflow-agy/` mirrors are 0-drift before `tdq archify sync-master` computes AST/file hashes and rebuilds `docs/architecture/{index.html,registry-bundle.js,manifest.json,nodes/,slices/,*.html}`; finish by verifying `tdq archify status` outputs `status="current"`, `coverage_gaps=[]`, `spine_errors=[]`.

---

## 3. `soul.md` Two-Hat Guardrails & Module Boundary Map (`Spec §2b`)

### 3.1 How `session_start.rs` Parses `skills/tdq-deep/references/soul.md`

Verified in `skills/tdq-deep/references/soul.md:1-175` and `hooks/rust/tdq-dispatch/src/events/session_start.rs:260-287,354-384,503-549`:

1. **Exact Marker Lookup (`session_start.rs:260-269`):**
   - If `muc_gat == "off"`, returns `Some("")` without reading `soul.md`.
   - Otherwise reads `plugin_root.join("skills/tdq-deep/references/soul.md")` and searches for **exact literal substrings**:
     - `<!-- luat-gon:bat-dau -->` (`raw.find(...)`)
     - `<!-- luat-gon:ket-thuc -->` (`rest.find(...)`)
   - Missing either marker (or wrong order) causes `filter_gon_law_body` to return `None`, forcing `handle_session_start` (`:355-357`) to abort into `RouteOutcome::DelegatePython`!
2. **Line-by-Line `### ` Subsection Filter (`session_start.rs:270-286`):**
   - Slices `body = rest[..end].trim()`, iterates `body.lines()`, and toggles `dropping` **ONLY** when `line.starts_with("### ")`:
     - `muc_gat == "lite"` drops: `### Intensity table`, `### RIGHT / WRONG for this law`, `### Extra at level ultra`.
     - `muc_gat == "full"` (or default `_`) drops: `### RIGHT / WRONG for this law`, `### Extra at level ultra`.
     - `muc_gat == "ultra"` drops nothing (`&[]`).
3. **Mandatory Invariants When Updating `soul.md` to Two-Hat (`TDQ:CONSULT` vs `TDQ:GON`):**
   - **Keep Hat 1 (`TDQ:CONSULT`) OUTSIDE `<!-- luat-gon:bat-dau --> .. <!-- luat-gon:ket-thuc -->`:** Because `filter_gon_law_body` injects this slice specifically under `[TDQ:GON] ... climb this ladder before you create anything`, placing consulting rules inside those markers would inject `TDQ:CONSULT` text inside `TDQ:GON` during `implement`! Place the Two-Hat Routing Law above line `140` (or in its own `<!-- luat-tu-van:bat-dau -->` / `## Two-Hat Law` section above `<!-- luat-gon:bat-dau -->`).
   - **Keep exact `<!-- luat-gon:bat-dau -->`, `<!-- luat-gon:ket-thuc -->`, and `### ` headers verbatim:** No HTML comments or trailing punctuation on `### Intensity table`, `### Extra at level ultra`, or `### RIGHT / WRONG for this law` lines. Never insert a `## ` heading inside the `luat-gon` markers after a skipped `### ` subsection (since `## ` does not start with `### `, `dropping` would remain `true` and swallow trailing lines).
   - **Keep `doc_lint` R9 & R13 & `doc_index.py` passing:** Retain `## When it applies`, `## What to do`, and `## Self-check` (R9, `tests/test_doc_lint.py:440`), stay `<= 3,500` tokens (`2,755` tokens today = `745` tok margin), refresh `<!-- muc-luc-dong: ... -->` (`soul.md:2-7`) via `python3 scripts/doc_index.py skills/tdq-deep/references/soul.md`, fix line `175`'s stale command (`tests/test_soul_rules.py` does not exist on disk; `tests/test_token_budget_lock.py` + `tests/test_doc_lint.py` do), and keep `skills/tdq-deep/references/soul.md` and `plugins/tdq-workflow-agy/skills/tdq-deep/references/soul.md` byte-identical LF.

### 3.2 Module Boundary Map (Ready for `Spec §2b`)

| # | Module | Exact File Paths (incl. `NEW v2.5.0` targets) | Dependencies (Calls / Reads / Writes) | `Spec §2` Deliverable / Contract |
|---|---|---|---|---|
| 1 | **Always-On Rules & Soul (`Two-Hat`)** | `skills/tdq-deep/references/soul.md`, `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow,domain-mcp-first,domain-git-safety,lang-*}.md`, `tools/patches/agy_manifests.py` | Read by Antigravity host & Rust `session_start.rs`; generated from `agy_manifests.py`; checked by `test_agy_v2_budget.py` & `doc_lint`. | `AGENTS.md <= 2,468 B` (`2-Axis` router + `0 B` L0 guard); `soul.md` Two-Hat keeping `luat-gon` markers; `domain-deep-workflow.md` Consulting + Hologram rules. |
| 2 | **Progressive Skills & Handbooks** | `skills/{tdq-deep,tdq-spec,tdq-plan,tdq-qc-report,tdq-setup}/SKILL.md`, `skills/tdq-deep/references/{analyze-research,interview,build-quality,governance-addons,swarm-orchestration}.md`, `skills/tdq-deep/references/{product-discovery,expert-personas}.md` **(NEW v2.5.0)**, `skills/tdq-spec/references/{spec-template,archify-ba}.md`, `skills/tdq-plan/references/plan-template.md`, `skills/tdq-qc-report/references/{qc,report-template,presentation-standards}.md`, plus `plugins/tdq-workflow-agy/skills/**` | Loaded lazily on skill call / `tdq skill --match`; read by `doc_lint`, `doc_index.py`, `token_budget.py`; transformed by `tools/patches/skills_and_agents.py`. | Add `product-discovery.md` & `expert-personas.md` (`<= 2,800` tok each); update `spec-template.md` (`§1c` Archetypes), `plan-template.md` (`§1c#Mk` trace), `qc.md` (13 QC profiles), `report-template.md`. |
| 3 | **Subagents & Swarm Isolation** | `agents/{tdq-explorer,tdq-implementer,tdq-qc-tester,tdq-reviewer}.md`, `plugins/tdq-workflow-agy/agents/*.md`, `scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/cli/{team_cmd,worktree_registry}.rs` | Spawned via `invoke_subagent` / `swarm`; guarded by `pre_tool_use.rs`; uses `tdq_lease.py`, `tdq_worktree_registry.py`, `tdq-config.json` (`swarm.*`, `team.*`). | Keep `tdq-reviewer.md` strictly read-only; add pre-spec/Skeptic audit guidance & artifact subagent allowance (`docs/tdq/artifacts/<slug>/`). |
| 4 | **Rust Hook Dispatcher & Guards** | `hooks/rust/tdq-dispatch/src/{main,lib,protocol,storage,lock,command_parser}.rs`, `hooks/rust/tdq-dispatch/src/events/{mod,session_start,pre_tool_use,stop_streak,post_tool_use,pre_invocation,post_invocation,user_prompt_submit,notification}.rs` | Invoked via `plugins/tdq-workflow-agy/hooks.json` (`5` entries / `3` events); reads `state.json`, `soul.md`, `turn-meta-<sid>.json`, `EMBEDDED_DOMAIN_PACKS`, `resolve_memory_home()`. | Dual-channel `Two-Hat + Active Lens` `TurnMeta` latch; `protocol.rs` `inject_steps + overwrite` merge; `is_agy_brain_artifact_target`; subagent `artifacts/<slug>/` + `command_parser.rs` `cd`/abs-path; `resolve_memory_home()` protection. |
| 5 | **Rust CLI Front-Door & State Machine** | `hooks/rust/tdq-dispatch/src/cli/{mod,passthrough,state_cmd,finish_cmd,config_cmd,skill_cmd,timing_cmd,ccr_hash}.rs`, `scripts/{tdq_rust_cli,tdq_state,tdq_finish,tdq_config,tdq_timing,tdq_ccr,tdq_lease,tdq_readiness,tdq_lsp,tdq_graphify,skill_inventory,skill_router}.py` | `tdq <group>` frontdoor & `tdq_rust_cli.py` shim (`DELEGATE_EXIT=20` passthrough); sole writer of `docs/tdq/state.json` (schema 6) & `STATE.md`. | `state.json` v6 lens fields (`active_persona`, `secondary_lenses`, `persona_history`); `escalate-to-build` preserving lenses & `active_persona`; `is_diagnostic_artifact_path` exemptions in `finish_cmd.rs`/`state_cmd.rs`; `verify_report_sections` aliases; `TDQ:CONSULT`/`GON` stdout echo. |
| 6 | **Domain Persona Router & Packs** | `scripts/tdq_domains.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs` (`run_domains_route`), `scripts/defaults/domains/*.json` (12 packs: `research-rca` -> `deep-research` + `data-analytics`, `ai-ml`, `finance-quant`, `hardware-iot` **(NEW v2.5.0)**), `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json` **(NEW mirror)**, `tdq-config.json` | Embedded in Rust via `include_str!` (`pre_tool_use.rs` + `scanners.rs`); read by `tdq_state.py` / `state_cmd.rs` & `pre_tool_use.rs` write-lock. | 12 pure-ASCII `schema_version: 2` packs + `custom-persona` (`tdq domains synthesize`); non-overlapping `2+m` VI/EN scorer + `secondary_lenses`; Rust `OnceLock` cache & `merge_domain_pack_obj` parity; prefix-sliced `extract_persona_latch` (no Rust lookbehind). |
| 7 | **JARVIS Working Memory** | `scripts/tdq_memory.py` **(NEW v2.5.0)**, `plugins/tdq-workflow-agy/scripts/tdq_memory.py` **(NEW v2.5.0)**, `hooks/rust/tdq-dispatch/src/cli/passthrough.rs`, `scripts/tdq_harvest.py`, `scripts/tdq_knowledge.py`, `docs/tdq/memory/**` & `~/.gemini/tdq-memory/**` (runtime) | Wired into `tdq memory` passthrough, `tdq state init`/`analyze` (`[TDQ:MEM]`), `tdq finish` settled-source harvest, `pre_tool_use.rs` guard. | Two-tier memory (`project-memory.json` + user preferences); `0 B` idle / conditional `L0` read; slug-safe PII redaction regex (`2026-12-11-0022` safe); strict settled-only harvesting (`[Disputed]` excluded). |
| 8 | **Doc Lint (`R1`–`R20-6`), Plan & Token Lock** | `scripts/{doc_lint,tdq_plan_scaffold,token_budget,skill_tokens,doc_index,doc_dup,i18n_check,tdq_meta_gate}.py`, `hooks/rust/tdq-dispatch/src/cli/{doc_lint_cmd,plan_cmd,scanners}.rs`, `docs/tdq/token-budget.json`, `{scripts,plugins/tdq-workflow-agy/scripts}/defaults/token-budget.json` | Enforced on `approve spec|plan|quick`, `tdq finish`, `tdq_meta_gate`, and CI; `token_budget.py` delegates `--kiem` to Rust `scanners.rs` and generation to `skill_tokens.py` + `anthropic-tokenizer`. | `R10`/`R14`/`R16` (extension-anchored `:line`, `·` metadata), `R18` (Zone-1 stop headings, stat labels, no metric backticks), `R19` (domain `§1b`), Archetype-aware `R20-6`, `1-1` `§1c#Mk` trace, and 3-copy `token-budget.json` re-lock. |
| 9 | **Archify, Hologram UI & Doc Server** | `scripts/{tdq_archify,archify_model,archify_registry,archify_portal,archify_artifacts,archify_delivery,tdq_doc_server,tdq_devtool_mcp,tdq_vision_diff}.py`, `hooks/rust/tdq-dispatch/src/cli/{archify_status,doc_cmd}.rs`, `docs/tdq/models/{master.model.json,registry/**}`, `docs/architecture/**` | Reads `master.model.json` & `registry/nodes/*.json`; serves previews via Python HTTP + `Tailscale`; validates via `chrome-devtools` MCP & `archify_status.rs` (`check_report_before_idle`). | `tdq archify render --type hologram` (valid 3-part `manifest.json` + `:where(:root)` dual-theme); macOS `/Applications/Tailscale.app/...` probe + loopback `127.0.0.1` alignment + `.csv/.tsv/.webp`; `tdq archify sync-master` binding `tdq_memory.py` (`0` gaps). |
| 10 | **Build, Installer & Verification Suite** | `tools/{build_agy_plugin,install_agy_plugin,run_full_verification}.py`, `tools/patches/{__init__,common_utils,agy_manifests,agy_hooks,agy_dispatch,agy_launchers,cli_fixes_a,cli_fixes_b,skills_and_agents,gate_guidance}.py`, `install.py`, `scripts/sync_plugin_scripts.py`, `.github/workflows/{build-rust-hooks,test}.yml`, `tests/test_*.py` | Compiles `plugins/tdq-workflow-agy/` (`sync_tree_inplace`), stages 4-target Rust binaries (`bin-versions.json`), enforces 0-drift LF & `<= 24 KB` ref caps, runs Rust + Python parity suites. | Fix `build_agy_plugin.py:537,588`, `cli_fixes_a.py:544`, `common_utils.py` `__future__` guard, `skills_and_agents.py` venv resolution, `manifest.json` (`tdq_doc_server.py`, `tdq_memory.py`), `build-rust-hooks.yml` globs; 3-OS `2.5.0` binary build + Mac/Ubuntu install verification. |
