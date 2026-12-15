# Shard 3: `GIT_INDEX_FILE` Hub Backup, `Test:` Pre-Check & `spec-ledger` Reconciliation

## Executive Summary

| Track | Root Gap (Observed Evidence) | Target Contract | Parity & Safety Invariants |
|---|---|---|---|
| **1. Hub Backup & 1-File Rollback** | `PreToolUse` (`guards.rs:1575-1617`) has a `<= 15 ms` read-only budget (`docs/kien-truc.md:25-26`); spawning `git` (`storage.rs:2838`) inside hooks would violate latency and single-writer rules, while `cmd_lech_decide` (`lifecycle.rs:509-552`) does zero rollback. | `PreToolUse` stays pure lookup-only (`<= 15 ms`, `K-3`) and hard-denies unprotected Hub touches with `tdq state lech hub-backup --file <rel_path> --reason "<why>"`. Out-of-hook `tdq state` runs isolated `GIT_INDEX_FILE` plumbing to `refs/tdq-backups/<slug>/<id>`, appends a `hub_scope` item (`cho`) unlocking **only** `target`, and `tdq state lech bac` performs exact 1-file blob restore + ledger freshness reset. | Real `.git/index`, `HEAD`, `git_head` (`gates.rs:434`), and unrelated dirty files stay 100% untouched. `phase=idle` stays strictly blocked while `trang_thai == "cho"` (`gates.rs:618-623`). `is_secret_blocked_path` (`team_cmd/worktree.rs:262-281`) blocks secret files before plumbing. |
| **2. `plan --check-all` Dry-Validator & Scope Parsers** | `plan_cmd.rs:3687-3716` (`check_all`) runs before `approve plan` freezes `cmd_sha256` (`approve.rs:725-751, 838-850`) yet never validates `Test:` command segments; `extract_paths_from_text` (`storage.rs:2247-2268`) drops slashless files like `install.py` (`reports/2026-12-15-0014-full-mcp-access.md:37`); `iter_plan_tasks_and_dod` (`storage.rs:2462-2503`) skips all `## QC vòng N` lines. | `check_all` reuses `verify_cmd::split_safe_and_subcommands` (`verify_cmd.rs:298`) to dry-check binary/script existence, required flags (`tdq_meta_gate.py --files`, `i18n_check.py <paths>`), `pyproject.toml` presence for `uv run`, and `R14` hardware floor sanity (no `< 0.5s` SLA over uncached `test_tdq_readiness.py`). Scope extraction accepts slashless root files on `Chạm:`/`Sinh ra:` via `repo_root.join(tok).is_file()` and parses bounded non-Hub `## QC vòng N` targets. | Eliminates noise `#4` (`install.py`), `#18` (`Q4`), `#19` (`Q6`), bare `i18n_check.py` exit `2`, and `uv run pytest` failures **before** `cmd_sha256` freeze, with 100% Rust <-> Python parity (`scripts/tdq_verify.py:1335`, `tdq_plan_scaffold.py`). |
| **3. `spec-ledger` <-> `lech_spec` Reconciliation** | `build_lech_item` (`lifecycle.rs:418-461`) lacks `ledger_entry_id`, `target` (for waivers), and `waiver_kind`; `check_report_ledger_gate` (`gates.rs:493-535`, `scripts/tdq_state_gates.py:1242`) ignores `lech_spec` completely. | Extend `build_lech_item` with `ledger_entry_id` (matching `entry.id`), `target`, and `waiver_kind` (`threshold_delta` / `scope_filter`). Reconcile in `check_report_ledger_gate` ONLY when `entry_receipt_valid` fails solely on the waived criterion/scope **AND** `(duyet + matching entry.id + fresh git_head == cur_head + fresh worktree_diff_sha256 + passing fallback_receipt with exit == 0 and valid output_sha256)`. | Zero blind bypass on `duyet`; `cmd_sha256` / `plan_sha256` tampering stays non-waivable (`verify_ledger_against_state_and_plan`). Preserves `schema_version = 6` (`K-2`) via additive optional fields. |

## Pillar 1: Out-of-Hook CLI `hub-backup` + `lech bac` 1-File Rollback Contract

### 1.1 Why `PreToolUse` Must Stay Pure Lookup-Only (`<= 15 ms`, `K-3`)
- `check_cham_scope_guard` (`guards.rs:1575-1617`) executes inside every `PreToolUse` `Edit`/`Write` hook invocation, while `git_cmd_lines` (`storage.rs:2838`) is a 15-second subprocess runner; spawning `git` inside `PreToolUse` breaks `K-3` (`<= 15 ms`) and Single-Writer (`docs/kien-truc.md:25-26`).
- On `Edit`/`Write` targeting a Hub path (`is_core_hub_file`) during `implement`/`qc`: if `state.lech_spec` already holds a valid active `hub_scope` entry (`target == norm_rel`, `trang_thai in ("cho", "duyet")`, non-empty `backup_ref`), unlock strictly **that single `norm_rel` file**; otherwise perform `0` writes and emit an immediate hard deny returning `tdq state lech hub-backup --file <rel_path> --reason "<why>"`.

### 1.2 Preflight Safety Guards (Fail-Closed Before Temp Index or State Mutation)
1. **Active Request & Reason:** Require active SDD2 slug and non-empty `--reason` (`<= 400` chars).
2. **Path Normalization & Traversal:** Normalize via `normalize_scope_path`; reject empty, `..`, `.git/**`, `.tdq-runtime/**`, trailing `/`.
3. **Secret Guard (`is_secret_blocked_path`):** Call `crate::cli::team_cmd::is_secret_blocked_path(&norm_rel)` (`team_cmd/worktree.rs:262-281`) rejecting `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*secret*`, `*credential*`, `id_rsa*`, `id_ed25519*`.
4. **Symlink & Target Existence Guard:** Call `fs::symlink_metadata(&abs_target)` whenever `abs_target` (or ancestor dirs) exists to reject `is_symlink()` unconditionally; if the Hub target is brand-new and absent from both disk and `HEAD`, record `existed_at_backup: false` (`pre_edit_blob_sha: null`, `pre_edit_mode: null`) cleanly matching `blueprint §5`.
5. **Repo Integrity & Conflict Guards:** Reject `<git_dir>/MERGE_HEAD`, `rebase-merge`, `rebase-apply`, `CHERRY_PICK_HEAD`, `REVERT_HEAD`, non-empty `git ls-files --unmerged`, or broken/unborn `HEAD^{commit}` / `HEAD^{tree}`.
6. **Idempotency:** If `state.lech_spec` already holds `kind == "hub_scope"`, `trang_thai == "cho"`, and `target == norm_rel`, return that existing `id` and `backup_ref`.

### 1.3 Isolated `GIT_INDEX_FILE` Plumbing Sequence & Invariance Proof
```text
[Preflight OK]
   |
   v  create 0700 temp dir; path = <tmp_dir>/hub.idx (NEVER pre-touch 0-byte file!)
   |  RAII Drop / finally { GIT_INDEX_FILE=path git reset -q; unlink(path); rmdir(tmp_dir); }
   |
   +-(1) GIT_INDEX_FILE=<tmp> git read-tree HEAD
   +-(2) pre_edit_blob_sha = git hash-object -w --path=<norm_rel> -- <abs_target>
   |     GIT_INDEX_FILE=<tmp> git update-index --add --cacheinfo <mode>,<pre_edit_blob_sha>,<norm_rel>
   +-(3) backup_tree = GIT_INDEX_FILE=<tmp> git write-tree
   +-(4) backup_commit = git commit-tree <backup_tree> -p <git_head> -m "tdq hub-backup: <id> <norm_rel>"
   +-(5) git update-ref refs/tdq-backups/<slug>/<id> <backup_commit> ""
   |
   v  atomic state lock + append hub_scope (trang_thai="cho") + STATE.md mirror
```
- **Critical `0`-byte pitfall avoided:** Git rejects a pre-created 0-byte index file with `"index file smaller than expected"`, so only the parent `0700` temp directory is created before `git read-tree HEAD`.
- **Real `.git/index`, `git_head` (`gates.rs:434`), and dirty worktree preserved 100%:** `HEAD` never advances, existing `spec-ledger` receipts do not go stale, and unrelated dirty edits remain untouched.

### 1.4 Extended `lech_spec` Schema & 1-File `cmd_lech_decide` / `lech bac` Rollback
```json
{
  "id": 12,
  "kind": "hub_scope",
  "trang_thai": "cho",
  "target": "hooks/rust/tdq-dispatch/src/storage.rs",
  "ly_do": "Add slashless root-file check on Cham: lines",
  "existed_at_backup": true,
  "pre_edit_blob_sha": "e3b0c442...",
  "pre_edit_mode": "100644",
  "backup_ref": "refs/tdq-backups/2026-12-15-2216-lech-spec-noise-rca/12",
  "git_head": "7c211433...",
  "ledger_entry_id": "M2"
}
```
- **`lech bac` 1-file restore (via `git cat-file blob`, NOT `git checkout` or `git reset --hard`):** Handle both `existed_at_backup == false` (remove newly created file cleanly) and `true` (verify `backup_ref^{tree}` and `ls-tree` blob SHA == `pre_edit_blob_sha`, preserve `pre_edit_mode` `100755`/`100644` from index/Windows metadata, stream `git cat-file blob <pre_edit_blob_sha>` via temp file + atomic `rename` onto `target`), clear `receipt = None` on `SpecLedgerEntry` matching `allowed_files`/`related_tests` AND clear ALL receipts when `is_core_hub_file(target)` (`has_dirty_hub`), set `trang_thai = "bac"`, keep `refs/tdq-backups/...`, and demote `qc`/`report` -> `implement`.

## Pillar 2: `plan --check-all` Dry-Validator & `R14` + `extract_paths_from_text` Fixes

### 2.1 Static Dry-Validation Before `cmd_sha256` Freeze
Inside `check_all` (`plan_cmd.rs:3687-3716`, before `mint_sdd2_ledger_for_approve` at `approve.rs:725-751`):
1. Split compound `&&` commands via `verify_cmd::split_safe_and_subcommands` (`verify_cmd.rs:298`, parity `tdq_verify.py:1335`), tokenize with `split_shell_words` (`verify_cmd.rs:318`), and strip env/`uv run`/Python flags (`-B`, `-X <opt>`, `-u`, `-E`, `-s`, `-O`) via shared `pub strip_env_and_uv_prefix` (`verify_cmd.rs:342`). Keep 1-arg `extract_plan_ledger_spec(&raw)` signature and add `extract_plan_dry_check_entries(&raw)`.
2. Verify `uv run` -> `pyproject.toml` exists (unless `--no-project`); `cargo` -> `Cargo.toml` / `--manifest-path` exists; `python`/`bash`/`./scripts/...` -> script exists on disk OR declared in `Sinh ra:` of the same Plan.
3. Enforce required selector flags: `tdq_meta_gate.py` MUST pass `--files <nonempty path...>` (reject empty `--files` hitting `tdq_meta_gate.py:484`), `--changed`, or `--staged`; `i18n_check.py` MUST receive positional path(s) (`EXIT_SYNTAX=2`).
4. Enforce `R14` hardware floor sanity: reject `< 0.5s` cold-process SLA assertions over uncached multi-process or live smoke suites (`tests/test_tdq_readiness.py:119-131` `chay_smoke` floor `~401-548 ms`) before `cmd_sha256` freezes.

### 2.2 Slashless Root Files & Bounded Non-Hub `## QC vòng N`
- Keep `extract_paths_from_text` (`storage.rs:2247-2268`) conservative on prose (`'/'` or `SDD2_ROOT_FILES`), and add `extract_paths_from_scope_line` for `Chạm:`/`Sinh ra:` lines accepting slashless tokens ONLY when `fs::symlink_metadata(repo_root.join(tok)).is_file()` (or valid extension/canonical build file in `Sinh ra:`), rejecting bare snake_case prose tokens (`related_tests`).
- Replace the blanket `if in_qc_round { continue; }` skip (`storage.rs:2462-2503`) with bounded non-Hub `Chạm:`/`Sinh ra:` parsing (`!is_core_hub_file`, `<= 10` files/round); any `CORE_HUB_FILES` inside `## QC vòng N` triggers a HUB escalation requiring `hub-backup`.

## Pillar 3: `spec-ledger` <-> `lech_spec` Reconciliation (`check_report_ledger_gate`)
- Extend `build_lech_item` (`lifecycle.rs:418-461`, parity `tdq_state_lifecycle.py:863`) with `ledger_entry_id` (`entry.id`, auto-defaulted from `q` for `metric`), `target`, `waiver_kind` (`threshold_delta` / `scope_filter` / `hub_scope`), and optional `fallback_receipt`. At `approve plan`, `mint_sdd2_ledger_for_approve` freezes optional Plan `Dự phòng:`/`Fallback:` command into `entry.fallback_cmd` + `entry.fallback_cmd_sha256` so `tdq verify <entry.id> --waiver <lech_id>` NEVER uses banned CLI `--cmd` (`verify_cmd.rs:59-62`) and executes only the frozen fallback digest.
- In `check_report_ledger_gate` (`gates.rs:493-535`, parity `tdq_state_gates.py:1242-1280`): NEVER bypass `verify_ledger_against_state_and_plan`, handle both `snap.is_some()` and `snap.is_none()` (`gates.rs:432-440` `rec_head == ""`), and ONLY unlock a failed `entry_receipt_valid` (`gates.rs:421`) when ALL 4 guards hold on an item `w` in `state.lech_spec`:
  1. `w.trang_thai == "duyet"` AND `w.ledger_entry_id == entry.id` AND `w.waiver_kind in ("threshold_delta", "scope_filter")`;
  2. When `snap.is_some()` & `cur_head` non-empty: `w.fallback_receipt.git_head == snap.git_head` AND `worktree_diff_sha256 == snap.global_diff_sha256` (when `snap.is_none()`, `git_head == ""` cleanly);
  3. `w.fallback_receipt.cmd_sha256 == entry.fallback_cmd_sha256`;
  4. `w.fallback_receipt.exit == 0` with valid 64-hex `output_sha256`.

## Cross-Runtime Parity Matrix (`K-1..K-5`)

| Component | Rust Authoritative (`hooks/rust/tdq-dispatch/src/`) | Python Fallback (`scripts/`) | Parity Notes |
|---|---|---|---|
| Hook Scope & Hub Guard | `events/pre_tool_use/guards.rs:1575-1689`, `cli/team_cmd/worktree.rs:262-281` | N/A (hooks dispatch through Rust binary) | Hook stays `<= 15 ms`, zero `git` spawn, invokes `is_secret_blocked_path` in CLI not hook |
| `lech` CLI & `hub-backup` / `bac` | `cli/state_cmd/lifecycle.rs:418-577` | `tdq_state_lifecycle.py:863-955, 1319-1328` | Identical JSON keys & isolated `GIT_INDEX_FILE` plumbing |
| Report Ledger & `idle` Gates | `cli/state_cmd/gates.rs:376-623` | `tdq_state_gates.py:1218-1280` | Identical 4-part reconciliation (`duyet` + `entry.id` + `git_head` + `worktree_diff_sha256` + `fallback_receipt`) |
| `check_all` Dry-Validator | `cli/plan_cmd.rs:3687-3716`, `cli/verify_cmd.rs:298-357` | `tdq_plan_scaffold.py`, `tdq_verify.py:1335-1393` | Both invoke `split_safe_and_subcommands` before `cmd_sha256` freeze |
| Scope & QC Round Extraction | `storage.rs:1743-1772, 2155-2268, 2462-2503` | `tdq_plan_scaffold.py`, `tdq_state_gates.py` | Identical slashless `is_file()` rule on `Chạm:`/`Sinh ra:` and bounded non-Hub `## QC vòng N` handling |
