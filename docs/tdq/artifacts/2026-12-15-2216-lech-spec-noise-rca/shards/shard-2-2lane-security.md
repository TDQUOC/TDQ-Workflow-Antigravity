# Shard 2: 2-Lane Path & Scope Classifier, CORE_HUB_FILES Parity & Anti-Spoofing

## 1. Exact 4-Tier Path & Scope Classifier (Evaluation Order & Precedence)

To eliminate `lech_spec` false positives without opening spoofing or Hub-bypass holes, every path evaluated by `PreToolUse` (`hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`) and `check_git_diff_scope` (`hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`) MUST run through a single deterministic pipeline in strict top-down precedence:

```
Input (raw_rel, phase, active_req, plan_md, lech_targets, op_kind[pre_tool_use | git_diff])
  |
  v
[Resolve Workspace-Confined & Case-Fold BEFORE Tier 0 / Tier 2a / Tier 1]
  |-- Reject empty, NUL, leading '/', backslash escapes outside repo
  |-- Run resolve_rel_within_workspace FIRST so ./src/../src/a.py (tests/test_sdd2_p1_ledger.py:502-503) resolves to src/a.py -> ALLOW;
  |   FAIL-CLOSED immediately if '..' escapes workspace root OR climbs out of an exempt directory
  |-- Unify fold_scope_case across Rust (windows || macos) & Python (_CASE_INSENSITIVE) + lowercase extension check on Linux too
  |
  v
[Pre-Check / Tier 0: Fail-Closed Security & Protected State]
  |-- Reject ANY symlink component (symlink_metadata().file_type().is_symlink() / lstat / git mode 120000)
  |-- Reject secret paths (is_secret_blocked_path: .env*, .pem, .key, .p12, .pfx, *secret*, *credential*, id_rsa*, id_ed25519*)
  |-- Reject direct agent writes to single-writer TDQ/VCS internals:
  |     docs/tdq/state.json, docs/tdq/STATE.md, docs/tdq/mcp-policy.json,
  |     docs/tdq/.tdq-runtime/**, docs/tdq/memory/**, .git/**,
  |     .tdq-runtime/**, memory/**, docs/tdq/artifacts/*/scope-warnings.jsonl
  |   ==> ACTION: Hard DENY in PreToolUse / Tier 4 Hard-Blocking lech_spec in diff
  |
  v
[Rule 1 -> Tier 3: CORE_HUB_FILES (Evaluated BEFORE Tier 2 & Tier 1)]
  |-- Match expanded anchored CORE_HUB_FILES (+ mirror_variants + glob prefixes)
  |-- If declared in approved plan.md `Chạm:` -> ALLOW across implement | qc | report in git_diff (gates.rs:470);
  |   PreToolUse allows declared `Chạm:` and blocks undeclared Hubs in implement/qc
  |-- If undeclared OR qc touch outside `Chạm:`:
  |   ==> ACTION: Tier 3 Hub-Auto-Backup & Blocking (`tdq state lech hub-backup ...`)
  |
  v
[Rule 2 -> Tier 2a: Strict Control Under docs/tdq/{logs,artifacts}/** (BEFORE Tier 1 docs/tdq/**)]
  |-- Any path inside `docs/tdq/logs/**` (regardless of upper-case .LOG/.sh/.py on Linux) is intercepted here and NEVER leaks to Tier 1!
  |-- Accept ONLY clean `{log,jsonl}` (checked case-insensitively): reject NUL, `#!`, invalid JSONL, or code syntax in `*.log` -> Tier 2 `scope_audit_warnings`; non-log/forged -> DENY / Tier 4 Block
  |
  v
[Rule 3 -> Tier 1: Free Exempt]
  |-- Match remaining `docs/tdq/**` or `docs/workinglog/**` (after Tier 0 symlink/`..`/protected checks + Tier 2a log audit)
  |-- ACTION: Allow immediately; zero `scope_audit_warnings`, zero `lech_spec`
  |
  v
[Rule 4 -> Tier 2b/2c/2d: Warning-Only Non-Hub Scope (`scope_audit_warnings`)]
  |-- Note: If path ALSO matches approved plan.md `Chạm:` or `related_tests` during `implement` -> normal Allow
  |-- (2b) Valid QC Test Files (NEVER general `is_test_rel_path` / `*test*` under scripts/ or src/):
  |        - Python strictly under `tests/**/*.py` (no `__pycache__` / `.pyc`)
  |        - Rust integration tests strictly under `hooks/rust/*/tests/**/*.rs`
  |        - Rust module tests strictly matching `hooks/rust/**/src/**/tests.rs` VERIFIED with `#[cfg(test)]` gating
  |          (either file-top `#![cfg(test)]` OR sibling `mod.rs` active `#[cfg(test)] mod tests;` with zero un-gated `[pub] mod tests;`)
  |        ==> PreToolUse: ALLOW (preserves `tests/test_sdd2_p1_ledger.py:506`);
  |            Diff/Gate (when undeclared or in qc/idle): Tier 2 `scope_audit_warnings` (non-blocking)
  |-- (2c) SSOT-Derived Outputs (`docs/architecture/**`, `scripts/defaults/token-budget.json`,
  |        `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`):
  |        - PreToolUse (agent file-edit tools): DENY during `qc` or undeclared `implement` (NO hand edits during QC; CLI generators only)
  |        - Git-diff/Gate (`check_git_diff_scope` / `gates.rs` / `tdq_state_gates.py`): ALLOW as Tier 2 `scope_audit_warnings`
  |          ONLY IF deterministic provenance verifies `"status": "current"` (`archify_status::check_master_status` /
  |          `tdq_archify.check_master_status`) or `token-budget --kiem` + 3-way LF byte match with `docs/tdq/token-budget.json`;
  |          otherwise escalate to Tier 4 Hard-Blocking `lech_spec`!
  |-- (2d) Bounded Non-Hub Fixes Declared Under `## QC vòng N`:
  |        - Replaces silent `if in_qc_round { continue; }` skip (`storage.rs:2480-2483`, `tdq_verify.py:517-519`)
  |        - Structural allowlist extracts explicit file bullets (`- Chạm:` / `- Files:`) under `## QC vòng N` ONLY when:
  |          (i) passes `validate_lech_scope_target`, (ii) `!is_core_hub_file`, (iii) bounded count (`<= 10` files/round),
  |          (iv) non-threshold / non-behavior-gate runtime files
  |        ==> Tier 2 `scope_audit_warnings` (non-blocking in `qc`/`idle`)
  |
  v
[Rule 5 -> Approved Implement Scope]
  |-- Matches approved `plan.md` `Chạm:` (`allowed_patterns`) or `lech_targets` (`phase=implement`)
  |-- ACTION: ALLOW (zero warning, zero `lech_spec`)
  |
  v
[Rule 6 -> Tier 4: Hard-Blocking `lech_spec`]
  |-- Everything else:
  |     - Metric threshold edits, behavior/gate edits, undeclared runtime edits in `implement`
  |     - `*test*` placed in `scripts/`, `plugins/**/scripts/`, or `hooks/rust/**/src/*_test.rs`
  |     - `*/tests.rs` missing `#[cfg(test)]` gating
  |     - Unverified/hand-edited SSOT outputs or forged `*.log`/`*.jsonl`
  |     - Undeclared `CORE_HUB_FILES` (paired with Tier 3 `hub-backup`)
  |-- ACTION: DENY in `PreToolUse` (when active req & not `idle`) + Blocking `lech_spec` (`cho`)
```

### Classifier Phase Matrix (PreToolUse vs Git-Diff / Gates)

| Tier | Representative Paths | `PreToolUse` (`idle`) | `PreToolUse` (`implement` / `qc`) | `check_git_diff_scope` / Gates |
|---|---|---|---|---|
| **Tier 0** | Symlink, `..`, secrets, `state.json`, `STATE.md`, `scope-warnings.jsonl` | **DENY** | **DENY** | **Tier 4 Hard-Block (`lech_spec`)** |
| **Tier 3** | `CORE_HUB_FILES` (undeclared or `qc`/hotfix) | Warn/Audit (if dirty) | **DENY** (unlock via `hub-backup` CLI) | **Hub-Auto-Backup + Blocking `lech_spec` (`cho`)** |
| **Tier 1** | `docs/tdq/**` (non-protected, non-log), `docs/workinglog/**` | **ALLOW** | **ALLOW** | **Free Exempt** (no warning, no block) |
| **Tier 2a** | `docs/tdq/{logs,artifacts}/**/*.{log,jsonl}` (valid content) | **ALLOW** | **ALLOW** (log Tier 2) | **`scope_audit_warnings`** (non-blocking; **Block** if forged) |
| **Tier 2b** | `tests/**`, `hooks/rust/**/tests/**`, verified `#[cfg(test)]` `*/tests.rs` | **ALLOW** | **ALLOW** (if clean `#[cfg(test)]`) | **`scope_audit_warnings`** (non-blocking) if undeclared/`qc` |
| **Tier 2c** | `docs/architecture/**`, `scripts/defaults/token-budget.json` | **ALLOW** (CLI) / Audit | **DENY** manual edit (CLI generator only) | **`scope_audit_warnings`** if SSOT provenance passes; else **Block** |
| **Tier 2d** | Bounded non-Hub fixes declared under `## QC vòng N` | N/A | **ALLOW** during `qc` (if structural allowlist & non-Hub) | **`scope_audit_warnings`** (non-blocking) |
| **Tier 4** | Undeclared runtime edits, threshold/gate changes, `*test*` in `scripts/`/`src/` | Audit only (`idle`) | **DENY** | **Hard-Blocking `lech_spec` (`cho`)** |

## 2. Expanded `CORE_HUB_FILES` Parity Table (Rust `storage.rs` + Python `tdq_verify.py`)

### Critical Defects in Current `CORE_HUB_FILES` & Mirror Logic
1. **Only 11 entries today** (`storage.rs:1759-1771`, `tdq_verify.py:52-64`): omits `plan_cmd.rs`, `lifecycle.rs`, `approve.rs`, `verify_cmd.rs`, `tdq_state_lifecycle.py`, `tdq_plan_scaffold.py`, `tdq_meta_gate.py`, `doc_lint.py`, `bin/*`, `hooks/rust/tdq-dispatch/prebuilt/**`, and `tools/patches/agy_*`.
2. **Broken glob/prefix matching:** When an entry contains `'/'`, `is_core_hub_file` (`storage.rs:2952-2954`, `tdq_verify.py:892-894`) ONLY checks exact equality `folded == h`, so `bin/*`, `prebuilt/**`, and `tools/patches/agy_*` match **zero** files unless prefix/glob matching is added.
3. **Unmirrored paths outside `SDD2_MIRROR_PAIRS` / `_MIRROR_PAIRS`:** `scripts/tdq_meta_gate.py` is root-only today; `plugins/tdq-workflow-agy/bin/*` is missing from `SDD2_MIRROR_PAIRS` despite `tools/build_agy_plugin.py:776-782` verifying 4-OS binaries across `bin/`, `prebuilt/`, and `plugins/tdq-workflow-agy/bin/`.

### Full Rust <-> Python `CORE_HUB_FILES` Parity Table

| # | Hub Area / Logical Entry | Exact Rust Anchored Pattern (`storage.rs`) | Exact Python Anchored Pattern (`tdq_verify.py`) | Plugin Mirror Parity (`plugins/tdq-workflow-agy/...`) | Status |
|---|---|---|---|---|---|
| 1 | Rust Crate Manifest | `hooks/rust/tdq-dispatch/Cargo.toml` (+ `Cargo.toml`) | `hooks/rust/tdq-dispatch/Cargo.toml` (+ `Cargo.toml`) | None (source build config) | Existing (anchored) |
| 2 | Hook Config (root compat) | `hooks.json` | `hooks.json` | Canonical hook lives at #3 | Existing |
| 3 | AGY Plugin Hook Config | `plugins/tdq-workflow-agy/hooks.json` | `plugins/tdq-workflow-agy/hooks.json` | Plugin root (`3` events / `5` entries) | Existing |
| 4 | Core Storage & Diff Scope | `hooks/rust/tdq-dispatch/src/storage.rs` | `hooks/rust/tdq-dispatch/src/storage.rs` | N/A (Rust crate) | Existing (anchored) |
| 5 | Python State Entry | `scripts/tdq_state.py` | `scripts/tdq_state.py` | `plugins/tdq-workflow-agy/scripts/tdq_state.py` (Mirrored) | Existing (anchored) |
| 6 | PreToolUse Guards | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs` | N/A (Rust crate) | Existing (anchored) |
| 7 | Rust State Gates | `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs` | `hooks/rust/tdq-dispatch/src/cli/state_cmd/gates.rs` | N/A (Rust crate) | Existing (anchored) |
| 8 | Python Verify / Scope | `scripts/tdq_verify.py` | `scripts/tdq_verify.py` | `plugins/tdq-workflow-agy/scripts/tdq_verify.py` (Mirrored) | Existing (anchored) |
| 9 | Python State Gates | `scripts/tdq_state_gates.py` | `scripts/tdq_state_gates.py` | `plugins/tdq-workflow-agy/scripts/tdq_state_gates.py` (Mirrored) | Existing (anchored) |
| 10 | Rust Sandbox | `hooks/rust/tdq-dispatch/src/sandbox.rs` | `hooks/rust/tdq-dispatch/src/sandbox.rs` | N/A (Rust crate) | Existing (anchored) |
| 11 | Python Sandbox | `scripts/tdq_sandbox.py` | `scripts/tdq_sandbox.py` | `plugins/tdq-workflow-agy/scripts/tdq_sandbox.py` (Mirrored) | Existing (anchored) |
| 12 | Plan CLI / Plan Gate | `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` | `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs` | N/A (Rust crate) | **NEW** |
| 13 | State Lifecycle (Rust) | `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs` | `hooks/rust/tdq-dispatch/src/cli/state_cmd/lifecycle.rs` | N/A (Rust crate) | **NEW** |
| 14 | Plan/Spec Approval (Rust) | `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs` | `hooks/rust/tdq-dispatch/src/cli/state_cmd/approve.rs` | N/A (Rust crate) | **NEW** |
| 15 | Verify CLI (Rust) | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs` | N/A (Rust crate) | **NEW** |
| 16 | State Lifecycle (Python) | `scripts/tdq_state_lifecycle.py` | `scripts/tdq_state_lifecycle.py` | `plugins/tdq-workflow-agy/scripts/tdq_state_lifecycle.py` (Mirrored) | **NEW** |
| 17 | Plan Scaffold (Python) | `scripts/tdq_plan_scaffold.py` | `scripts/tdq_plan_scaffold.py` | `plugins/tdq-workflow-agy/scripts/tdq_plan_scaffold.py` (Mirrored) | **NEW** |
| 18 | Meta Gate (Python) | `scripts/tdq_meta_gate.py` | `scripts/tdq_meta_gate.py` | Root-only today (also guard plugin copy if added) | **NEW (Unmirrored)** |
| 19 | Doc Lint (Python) | `scripts/doc_lint.py` | `scripts/doc_lint.py` | `plugins/tdq-workflow-agy/scripts/doc_lint.py` (Mirrored) | **NEW** |
| 20 | Compiled Binaries | `bin/*` + `plugins/tdq-workflow-agy/bin/*` | `bin/*` + `plugins/tdq-workflow-agy/bin/*` | Explicit dual binary guard (`SDD2_MIRROR_PAIRS` lacks `bin/`) | **NEW + Gap Closed** |
| 21 | Prebuilt Binary Mirror | `hooks/rust/tdq-dispatch/prebuilt/**` | `hooks/rust/tdq-dispatch/prebuilt/**` | Checked 3-way by `build_agy_plugin.py --verify` | **NEW** |
| 22 | AGY Patch Pipeline | `tools/patches/agy_*` | `tools/patches/agy_*` | Builds `plugins/tdq-workflow-agy/**` | **NEW** |

## 3. Adversarial Anti-Spoofing Matrix

| # | Attack Vector & Example Payload | Current Code Gap (`file:line`) | Deterministic Mitigation (Rust + Python Parity) | Resulting Action |
|---|---|---|---|---|
| **A1** | **Symlink Traversal** (`docs/tdq/leak.md -> ../../hooks/.../guards.rs`) | `check_git_diff_scope` (`storage.rs:2916-2941`) & `is_excluded_diff_rel` (`storage.rs:3080-3086`) never check `symlink_metadata()` / git mode `120000`. | Tier 0 walks prefixes with `fs::symlink_metadata(&p)` (`file_type().is_symlink()`) + checks git mode `120000`. | `PreToolUse` `DENY`; Diff Tier 4 Block |
| **A2** | **`..` Traversal & `\` Escapes** (`docs/tdq/../../scripts/tdq_verify.py`, `./src/../src/a.py`) | `is_excluded_diff_rel` matches prefixes without escape bounds, while naive pre-norm `..` reject breaks `test_sdd2_p1_ledger.py:502-503` (`./src/../src/a.py`). | Run `resolve_rel_within_workspace` FIRST so intra-workspace `..` (`./src/../src/a.py`) resolves cleanly, and reject `..` escaping workspace/exempt boundary (`validate_child_rel_path` at `archify_status.rs:626-641`). | `PreToolUse` keeps `./src/../src/a.py` `ALLOW`; Escapes -> `DENY`/Tier 4 |
| **A3** | **`_CASE_INSENSITIVE` Case-Folding Drift** (`DOCS/TDQ/STATE.JSON` on macOS/Windows) | `resolve_rel_within_workspace` (`storage.rs:2706`) folds only on Windows, while Python (`tdq_verify.py:678`) folds on `nt \|\| darwin`. | Unify `fold_scope_case` (`windows \|\| macos` in Rust; `_CASE_INSENSITIVE` in Python) across all Tier 0–4 checks. | Zero macOS APFS / Windows bypass |
| **A4** | **`*test*` Spoofed in `scripts/` / `src/`** (`scripts/test_backdoor.py`, `src/evil_test.rs`) | `is_test_rel_path` (`storage.rs:2964-2986`, `tdq_verify.py:901-914`) accepts `*test*` anywhere in repo. | Tier 2b NEVER calls `is_test_rel_path`; requires `^tests/.*\.py$`, `^hooks/rust/[^/]+/tests/.*\.rs$`, or `^hooks/rust/.*/src/.*/tests\.rs$`. | `PreToolUse` `DENY`; Diff Tier 4 Block |
| **A5** | **`*/tests.rs` Missing `#[cfg(test)]` Gating** (comment-spoofed `// #[cfg(test)]` or un-gated `pub mod tests;`) | All 3 legitimate `*/tests.rs` rely on sibling `mod.rs` `#[cfg(test)] mod tests;` (`pre_tool_use/mod.rs:486-487`, `team_cmd/mod.rs:28-29`, `state_cmd/mod.rs:90-91`). | Accept `*/tests.rs` ONLY IF `#![cfg(test)]` at top OR sibling `mod.rs` (after stripping `//` & `/* */` comments) has active `#[cfg(test)] mod tests;` with zero un-gated `mod tests;` AND zero un-gated `pub fn`/`pub struct` exports. | Real `tests.rs` pass (`< 0.2ms`); comment-spoofed / un-gated blocked |
| **A6** | **Forged `*.log` / `*.jsonl` Carrying Code** (`docs/tdq/logs/exploit.log` with `#!/bin/sh` / `import os`) | Blanket `docs/tdq/**` exemption skips inspection of `.log`/`.jsonl` payloads. | Tier 2a runs BEFORE Tier 1: reject NUL/`#!`, require valid JSON objects for `.jsonl`, reject code/import tokens in `.log`. | Clean logs Tier 2; Forged -> `DENY` / Tier 4 |
| **A7** | **Hand-Edited SSOT Outputs During QC** | Blanket `docs/architecture/` exemption permits manual drift from registry/token sources. | Keep `PreToolUse` `DENY` on manual edits outside `implement`; admit Tier 2 diff ONLY when `check_master_status == "current"` or `token-budget --kiem` passes. | Valid SSOT -> Tier 2; Hand edits -> Tier 4 |

## 4. Charter `K-1..K-5` Preservation Analysis

1. **`K-1` (Rust <-> Python Parity):** Identical 4-tier precedence, identical `CORE_HUB_FILES` + `plugins/tdq-workflow-agy/bin/*`, and unified `fold_scope_case` (`windows || macos`).
2. **`K-2` (`schema_version = 6`, Single-Writer, `hooks.json` 3/5):** Detailed warnings append into **`docs/tdq/artifacts/<slug>/scope-warnings.jsonl`** (written only by `tdq`, protected in Tier 0), with optional `#[serde(default)]` counter in `state.json` preserving `schema_version = 6`. Zero changes to `hooks.json` (`3` events / `5` entries).
3. **`K-3` (`PreToolUse <= 15 ms`, `<= 50` LOC/fn, Fail-Closed):** `PreToolUse` runs only `O(1)` string classification, bounded `symlink_metadata()`, and single-file/sibling `mod.rs` check (`< 1 ms`); heavy `git diff` / `check_master_status` SHA-256 walks run strictly in CLI gates (`check_git_diff_scope`, `tdq finish`).
4. **`K-4` (Prompt Budgets):** Zero bytes added to `AGENTS.md` (`<= 2,500 B`), `rules/*.md`, or skill references.
5. **`K-5` (Archify SSOT & Zone 1/2 Separation):** Valid SSOT syncs verify cryptographically and route to `scope_audit_warnings`, avoiding false `lech_spec` noise in Zone 1 reports.

```json
{"ts":"2026-12-15T22:30:00Z","phase":"qc","req_id":"...","tier":"tier2_warning","subrule":"2b_verified_test","path":"tests/test_new.py","rule_id":"TDQ-T2-TEST","blocking":false,"message":"Non-blocking test path outside Cham: recorded under scope_audit_warnings"}
```
