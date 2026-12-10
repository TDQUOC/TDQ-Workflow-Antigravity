# Track J3 Deep Audit & Design Spec: Rust Hook Guards, Zero-Downgrade Lock, Multi-Domain `doc_lint` & Deterministic QC Gates

> **Metadata:** Track `J3` (`j3-rust-gates-qc`) · Mission `2026-12-11-0022-tdq-jarvis-multidomain-v25` · Mode `STRICT READ-ONLY Audit + Design Spec`
> **Rust Baseline Verified:** `cargo check --locked` (`0.10s`, exit `0`) · `cargo test --locked -- --test-threads=4` (`167` passed in `src/lib.rs` + `5` passed in `src/main.rs`, `0` failed)

---

## Executive Summary: Top Critical Rust / Hook / Lint Traps Found

| # | Severity | Trap / Defect | Exact Grounding (`file:line`) | Impact on TDQ-JARVIS v2.5 Multi-Domain |
|---|---|---|---|---|
| **T1** | **CRITICAL** | Scoped subagent extension whitelist blocks `.py`/`.sql`/`.html`/`.csv`/`.png`/`.svg` in `docs/tdq/artifacts/<slug>/` | `pre_tool_use.rs:233-243`, `:3050-3069`, `:3159-3168` | Leader can write `.py`/`.html`, **but** delegated subagents (`tdq-explorer`, `tdq-debugger`, `tdq-reviewer`, `tdq-qc-tester`) get `[TDQ:SCOPED-WRITE]` / readonly shell blocks when writing scripts, charts, or datasets. |
| **T2** | **CRITICAL** | Shell absolute-path or `cd`-relative redirects into `docs/tdq/artifacts/<slug>/` trigger `[TDQ:APPROVE]` | `command_parser.rs:1641-1651`, `pre_tool_use.rs:3851-3855` | `mutates_outside_docs_any` requires literal `docs/...` prefix; `> /abs/.../docs/tdq/artifacts/...` or `cd docs/... && ... > out.txt` fails as "outside docs" in `analyze|spec|plan` and all `investigate` domains. |
| **T3** | **CRITICAL** | `generative_ui` / `<appData>/brain/<conv-id>/` widgets & `scratch/` writes are blocked outside `workspace_root` | `pre_tool_use.rs:359-400`, `:3081-3144`, `:2057-2059` | Only `<brain>/<conv-id>/.system_generated/swarm/plan.json` (for leader) is exempt. Writing HTML widgets or brain artifacts is hard-denied in `analyze|spec|plan`, all `investigate` domains, and `escalate_on_code_edit=true` packs. |
| **T4** | **CRITICAL** | `escalate-to-build` wipes `domain_id` to `"code-build"`, permanently erasing Security/Domain Lens | `state_cmd.rs:2711-2733`, `scripts/tdq_state.py:3494-3524`, `scripts/tdq_domains.py:396-397` | Transitioning `security` -> `code-build` + `downgrade_locked=true` blocks switching back and drops `QC-SEC`; delegates exit `20` to Python; `full` reset collides with investigate `spec.md` (`R14`/`§2b`/`R20-6`); `quick` skips `quick_approved` reset. |
| **T5** | **CRITICAL** | `protocol.rs::to_claude_json` silently drops `overwrite` whenever `inject_steps` is also set | `protocol.rs:314-357` | Any naive Two-Hat or Active-Lens `inject_steps` injection alongside RTK/LSP/Worktree `overwrite` on `--host claude` destroys command rewriting unless `TurnMeta` + `to_claude_json` merge are enforced. |
| **T6** | **HIGH** | Artifact `.py` files under `docs/tdq/artifacts/` poison `tdq finish` (Archify + Graphify) and `init`, while `tdq_doc_server.py` blocks `.csv` | `finish_cmd.rs:726-731`, `:828-832`; `state_cmd.rs:1563`; `tdq_doc_server.py:64-79` | `doc_lint` `R15` exempts `docs/tdq/artifacts/`, **but** `finish_cmd.rs` does not — treating `analyze_data.py` as product code; local HTML dashboards fetching `.csv` hit `403 FORBIDDEN`. |
| **T7** | **HIGH** | `doc_lint` `R14`, `R16`, `R18`, `R19` & proposed `R20-6` false-fail across Data, Quant, Security, Design & Research docs | `doc_lint_cmd.rs:1015-1179`, `:2071-2155`, `:2637-2860`, `:3030-3101` | `R16` `:\d+\b` matches `CVSS:9.8`/`CWE:89`/`N:500`; `R18` has no `investigate` bypass and flags `p_value(0.03)`/`sharpe_ratio(1.8)`; `R19` demands `Interview` rows; `R14`/`R20-6` break non-software `build` packs. |

---

## Section 1: Deep Audit of Hidden Traps in `pre_tool_use.rs`, `command_parser.rs` & `state_cmd.rs`

### 1.1 Scenario 1A — `data-analytics` / `finance-quant` Writing & Executing `docs/tdq/artifacts/<slug>/analyze_data.py`, `.sql`, `.html`

#### Exact Execution Trace Across `phase` × `work_kind` × Actor
Under `plugins/tdq-workflow-agy/hooks.json:1-52`, AGY invokes `PreToolUse --profile guided` with `--edit-guard`, `--shell-guard`, and `--mcp-guard`.

1. **Leader `write_file` / `edit_file` -> `docs/tdq/artifacts/<slug>/analyze_data.py` (`.sql`, `.html`):**
   - `handle_edit_guard_v2` (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3128-3144`) allows immediately if `active_req.is_empty() || phase == "idle"` (`:3128-3130`).
   - When active and `role_opt.is_none()` (leader), `check_edit_role_scope` (`:3131-3135`) is skipped.
   - Lines `:3136-3144` compute `in_docs = resolve_rel_in_project(raw_target, workspace_root).map(|r| r.eq_ignore_ascii_case("docs") || r.to_ascii_lowercase().starts_with("docs/")).unwrap_or(false)`.
   - Because `in_docs == true` regardless of extension, `check_code_edit_gates` is **NOT** called. **Leader writes to `.py`, `.sql`, `.html`, `.csv`, `.png` inside `docs/tdq/artifacts/<slug>/` SUCCEED across ALL 6 phases (`analyze|spec|plan|implement|qc|report`) and BOTH `work_kind=investigate|build`.**
   - *Note:* In legacy `handle_edit_tool` (`:2057-2059`), paths inside `docs/` likewise avoid code gates, while out-of-workspace targets delegate to Python.

2. **Subagent `write_file` / `edit_file` -> `docs/tdq/artifacts/<slug>/analyze_data.py` (`.sql`, `.html`) [TRAP T1]:**
   - When `role_opt` is `Some(role)`, `check_edit_role_scope` (`:3043-3079`) runs **before** `in_docs` (`:3131-3135`):
     - If `low_role.contains("qc-tester")` (`:3050-3060`), `is_qc_report_target` restricts writes strictly to `docs/tdq/qc/*.md`. Writing `.py`/`.html`/`.json` to `docs/tdq/artifacts/<slug>/` **FAILS**.
     - If `is_scoped_artifact_role(role)` (`tdq-explorer`, `tdq-debugger`, `tdq-reviewer` at `:3061-3069`), `is_investigation_artifact_target` (`:200-249`) enforces `ext_art` at `:234-237`:
       ```rust
       let ext_art = fname.ends_with(".md") || fname.ends_with(".json") || fname.ends_with(".jsonl") || fname.ends_with(".txt");
       ```
       And blocks `evidence*` plus `(trial_|rec_)*.json` (`:239-240`).
     - Therefore **any delegated subagent attempting to create `analyze_data.py`, `query.sql`, `hologram.html`, `summary.csv`, or `chart.png` under `docs/tdq/artifacts/<slug>/` is HARD-DENIED (`[TDQ:SCOPED-WRITE]`) in ALL phases and BOTH `work_kind`s!**
   - Furthermore, readonly subagents are denied any shell mutator/redirection (`pre_tool_use.rs:3159-3168`), so a subagent cannot even bypass via `cat <<'EOF' > docs/tdq/artifacts/.../analyze_data.py`.

3. **Shell Execution & Output Redirection (`handle_shell_guard_v2` & `command_parser.rs`) [TRAP T2]:**
   - `handle_shell_guard_v2` (`pre_tool_use.rs:3851-3855`) invokes `parsed.mutates_outside_docs_any()`.
   - `mutates_outside_docs_any_from_cleaned` (`hooks/rust/tdq-dispatch/src/command_parser.rs:1641-1651`) inspects every shell segment (`split_shell_segments(cleaned, false)`):
     ```rust
     static RE_DOCS: OnceLock<Regex> = OnceLock::new();
     let docs = compiled_regex(&RE_DOCS, r#"(?i-u)(?:^|[\s'"=])(?:\.[\\/])?docs[\\/]"#);
     // flagged if:
     // (part_has_shell_mutator_depth(part, 0) && (!docs.is_match(part) || part.contains("..")))
     // OR part_stdout_targets_depth(part, 0) has target where !collapse_path_token(t).to_ascii_lowercase().starts_with("docs/")
     ```
   - Exact phase × `work_kind` matrix for shell commands:
     | Shell Command Pattern | `analyze\|spec\|plan` (any `work_kind`) | `implement\|qc\|report` (`work_kind=investigate` or `escalate_on_code_edit=true`) | `implement\|qc\|report` (`work_kind=build`, `escalate_on_code_edit=false`) |
     |---|---|---|---|
     | `python3 docs/tdq/artifacts/<slug>/analyze_data.py` (reads repo CSV/SQLite, prints to stdout) | **ALLOW** (no shell mutator/redirect token) | **ALLOW** (no shell mutator/redirect token) | **ALLOW** |
     | `python3 docs/tdq/artifacts/<slug>/analyze_data.py > docs/tdq/artifacts/<slug>/out.json` | **ALLOW** (`norm.starts_with("docs/")`) | **ALLOW** | **ALLOW** |
     | `python3 .../analyze_data.py > /abs/repo/docs/tdq/artifacts/<slug>/out.json` | **DENY `[TDQ:APPROVE]`** (`norm` starts with `/abs/...`, not `docs/`) | **DENY `P1 Zero-Downgrade Lock`** | **ALLOW** (or tick gate if applicable) |
     | `cd docs/tdq/artifacts/<slug> && python3 analyze_data.py > out.json` | **DENY `[TDQ:APPROVE]`** (`norm` is `"out.json"`, not `docs/...`) | **DENY `P1 Zero-Downgrade Lock`** | **ALLOW** |
     | `sqlite3 data.db < docs/tdq/artifacts/<slug>/q.sql` vs `... -csv ... > data.csv` | Input `< docs/...` **ALLOW**; stdout `> data.csv` **DENY** | Input `< docs/...` **ALLOW**; stdout `> data.csv` **DENY** | **ALLOW** |

4. **Downstream Lifecycle Collateral Traps [TRAP T6]:**
   - **False Code Detection in `tdq finish` (`finish_cmd.rs:726-731`, `:828-832`):** While `doc_lint_cmd.rs:1255-1274` defines `is_diagnostic_artifact_path` to exempt `docs/tdq/artifacts/` and `docs/tdq/bench/` from `R15` `is_product_source_path`, **`finish_cmd.rs` does NOT exclude `docs/tdq/artifacts/`** when `has_code_or_master_file` and `step_graphify` scan `CODE_EXTS` (which includes `"py"`). Result: a pure `data-analytics` `investigate` run with `analyze_data.py` in `docs/tdq/artifacts/<slug>/` triggers code-project Archify freshness checks & `graphify`!
   - **False LSP Detection in `cmd_init` (`state_cmd.rs:1563`):** `dir_has_lsp_source_files(root)` triggers `DELEGATE_EXIT` (`20`) to Python on future `tdq state init` runs if artifact `.py` files exist under `docs/tdq/artifacts/`.
   - **Local Doc Server `403 FORBIDDEN` on `.csv` (`tdq_doc_server.py:64-79`, `doc_cmd.rs:24`):** `doc_cmd.rs:24` allows `tdq doc url` on `.html`, `.htm`, `.md`, and `tdq_doc_server.py:64-79` allows `.html`, `.json`, `.svg`, `.png`, `.txt`, etc., **but omits `.csv`, `.tsv`, `.parquet`, `.py`, `.sql`**. Any Hologram HTML dashboard under `docs/tdq/artifacts/<slug>/hologram.html` that uses `fetch('./clean.csv')` receives HTTP `403`!

#### Exact Fixes for 1A
1. **`pre_tool_use.rs:200-249`:** Extend `is_investigation_artifact_target` for active artifact roles to permit `.py`, `.sql`, `.html`, `.csv`, `.svg`, `.png` **exclusively inside `docs/tdq/artifacts/<active_slug>/`** (retaining the block on `evidence*` and `(trial_|rec_)*.json`, and rejecting any path outside the active slug).
2. **`command_parser.rs:1641-1651`:** Resolve redirect/mutator path tokens against `workspace_root` (mirroring `resolve_rel_in_project`) and track intra-command `cd <subpath>` prefixes per `&&`/`;` chain so `/abs/repo/docs/tdq/artifacts/...` and `cd docs/tdq/artifacts/<slug> && ... > out.json` normalize to `docs/tdq/artifacts/...` instead of tripping `[TDQ:APPROVE]`.
3. **`finish_cmd.rs:726-731, 828-832` & `state_cmd.rs` (`dir_has_lsp_source_files`):** Reuse `is_diagnostic_artifact_path` (`docs/tdq/artifacts/`, `docs/tdq/bench/`) so analytical scripts never count as product source files.
4. **`tdq_doc_server.py:64-79` + Track J2 Dashboard Contract:** Require Hologram HTML reports to inline JSON/JS datasets cleanly (zero runtime external file dependency), AND whitelist read-only `.csv`/`.tsv` under `docs/tdq/artifacts/` in `_ALLOWED_EXTENSIONS` for downloadable sanitized tables.

---

### 1.2 Scenario 1B — Writing `generative_ui` Widgets or `swarm/plan.json` to `/Users/tdq/.gemini/antigravity/brain/<conv-id>/...`

#### Exact Line Trace (`pre_tool_use.rs:359-400`, `:2057-2059`, `:3136-3144`)
- `is_swarm_plan_json_target` (`pre_tool_use.rs:359-400`) normalizes paths relative to `<appDataDir>/brain` and matches **ONLY**:
  ```rust
  segs.len() == 4
      && !matches!(segs[0], "" | "." | "..")
      && segs[1] == ".system_generated"
      && segs[2] == "swarm"
      && segs[3] == "plan.json"
  ```
- In `handle_edit_guard_v2` (`:3136-3144`):
  - `resolve_rel_in_project(raw_target, workspace_root)` returns `None` for any path outside `workspace_root` -> `in_docs = false`.
  - `allow_swarm_plan = role_opt.is_none() && is_swarm_plan_json_target(raw_target)` (`:3139`).
  - If `!in_docs && !allow_swarm_plan` (`:3140`), execution enters `check_code_edit_gates(workspace_root, sid, state, phase)` (`:3081-3103`):
    - **If `phase` in `analyze|spec|plan|mode` OR `cong_dang_cho(state).is_some()` (`:3093`):** **HARD-DENIED (`[TDQ:APPROVE]`)**.
    - **If `phase` in `implement|qc|report` AND (`work_kind == "investigate"` OR domain has `escalate_on_code_edit == true`):** **HARD-DENIED (`P1 Zero-Downgrade Lock` at `:870-927`)** — affecting ALL investigative/design/research/data/quant/security packs!
    - **If `phase` in `implement|qc|report` in `code-build` (`work_kind == "build"`, `plan_approved == true`):** still gated by `check_tick_gates` (requires an active `[~]` or `all_done` task in `plan.md`).
- **Two Additional Sub-Traps:**
  1. **Swarm subagents:** Even `swarm/plan.json` is denied for any non-coordinator worker (`role_opt.is_some()` makes `allow_swarm_plan = false`).
  2. **Legacy `handle_edit_tool` (`:2057-2059`):** Missing `is_swarm_plan_json_target` altogether — out-of-workspace paths return `RouteOutcome::DelegatePython`.

#### Exact Fix for 1B
Replace `is_swarm_plan_json_target` with `is_agy_brain_artifact_target(raw_target, role_opt)`:
- Canonicalize cleanly (reject empty, `.`, `..` segments; enforce prefix under `<appDataDir>/brain/<conv-id>/`).
- For leader (`role_opt.is_none()`):
  - **Permit:** `<brain>/<conv-id>/.system_generated/swarm/plan.json`
  - **Permit:** `<brain>/<conv-id>/*.{md,html,json,svg,png}` (standalone AGY artifacts & `generative_ui` HTML artifact files)
  - **Permit:** `<brain>/<conv-id>/scratch/*.{md,html,json,jsonl,txt,csv,svg,png}`
  - **Reject:** any other path inside `<brain>/<conv-id>/.system_generated/**` (protects logs/transcripts/internal metadata) AND reject executable code extensions (`.rs`, `.py`, `.sh`, `.ts`, `.js`, `.go`) unless inside workspace `implement` after gates pass.
- Mirror the exact same guard in legacy `handle_edit_tool` (`:2057`) and Python fallback (`scripts/tdq_state.py`) to keep `RouteOutcome` consistent.

---

### 1.3 Scenario 1C — `security` (`work_kind=investigate`, `escalate_on_code_edit=true`) -> "fix it now" -> `tdq state escalate-to-build`

#### Exact Line Trace (`pre_tool_use.rs:847-927`, `state_cmd.rs:1832, 2711-2733`, `scripts/tdq_state.py:3494-3524`, `scripts/tdq_domains.py:396-397`)
1. **Trigger & Windows-Only Guidance Trap:**
   - When the user says "fix it now" and the agent attempts a source edit while `domain_id == "security"`, `check_p1_zero_downgrade_guard` (`pre_tool_use.rs:847-927`) matches **both** `escalate_on_code_edit == true` (`:870-876`) and `default_work_kind == "investigate"` (`:877-880`).
   - It blocks the edit with message (`:923`):
     `P1 Zero-Downgrade Lock (<domain> requires escalate-to-build before editing source). Run: py -3 -X utf8 scripts/tdq_state.py escalate-to-build --by "<user request words>"`
   - **Trap:** `py -3 -X utf8` is Windows-only and fails on macOS/Linux (`zsh: command not found: py`)!

2. **Rust `DELEGATE_EXIT` (`20`) Cold-Path Trap:**
   - `validate_set_field` (`state_cmd.rs:1832`) delegates `"domain_id" => return Err(DELEGATE_EXIT)`.
   - `cmd_escalate_to_build` (`state_cmd.rs:2711-2713`) checks:
     ```rust
     if state.get("domain_id").and_then(|v| v.as_str()).is_some_and(|d| !d.is_empty() && d != "code-build") {
         return DELEGATE_EXIT;
     }
     ```
   - Thus, **100% of multi-domain escalations** (including `security -> code-build`) bounce to Python with exit `20`.

3. **Domain Identity & Lens Erasure Trap [TRAP T4]:**
   - Both `state_cmd.rs:2721-2724` and `scripts/tdq_state.py:3494-3524` (`:3508`) execute:
     - `work_kind = "build"`
     - `domain_id = "code-build"`
     - `downgrade_locked = true`
     - `escalated_from_investigate = { by, at, inline_fix }`
   - **Defect:** The previous `domain_id` (`"security"`) and `active_persona` are overwritten with `"code-build"` without persisting `origin_domain_id` or adding `"security"` to `secondary_lenses`! Meanwhile `downgrade_locked = true` + `tdq_domains.py:396-397` locks out switching back to `"security"`. **Result:** While writing the security fix and running `qc`, the agent forgets its AppSec Threat Lens and skips `QC-SEC` verification!

4. **Comparison: `tdq state escalate-to-build` (`full`) vs `--inline-fix`:**
   | State Field / Gate | `escalate-to-build` (no `--inline-fix`, `lane=full`) | `escalate-to-build` (no `--inline-fix`, `lane=quick`) | `escalate-to-build --inline-fix` |
   |---|---|---|---|
   | `work_kind` / `domain_id` / `downgrade_locked` | `"build"` / `"code-build"` / `true` (`:2721-2723`) | `"build"` / `"code-build"` / `true` | `"build"` / `"code-build"` / `true` |
   | `plan_approved` / `quick_approved` | Resets `plan_approved = false` if `true` (`:2726-2728`) | **BUG:** `quick_approved` NOT reset (`:2725` only checks `lane == Some("full")`) | Unchanged (`:2725` skipped) |
   | `phase` | If `mode\|implement\|qc` -> resets to `"plan"` (`:2729-2732`) | Unchanged! (Stays in `implement\|qc` without reset) | Unchanged! If `analyze\|spec`, `:3093` STILL blocks code edits! |
   | Spec / Approve Cascade | **DEADLOCK RISK:** `spec.md` authored under `security`/`investigate` lacks `§2b`/`R14`/`§1c`, so `approve plan` (`run_approve_gates`) under `build` rejects the existing `spec.md`! | Skips plan re-approval, directly hits `implement`/`qc` | Works cleanly ONLY if already in `implement\|qc` AND `plan.md` has a `[~]`/`all_done` tick (otherwise `check_tick_gates` blocks); in `analyze\|spec` it still blocks! |
   | Return-to-Idle (`check_report_before_idle`) | Requires `report.md` + `Archify` (`build` rules) | Requires `report.md` + `Archify` | Requires `report.md` + `Archify` |

#### Exact Fixes for 1C
1. **Cross-OS Hint (`pre_tool_use.rs:923`):** Emit `tdq state escalate-to-build --by "<user request words>"` (using the `tdq` Rust/wrapper CLI rather than `py -3 -X utf8`).
2. **Preserve Domain Lineage (`state_cmd.rs:2721-2733` + `scripts/tdq_state.py:3494-3524`):**
   - Save `origin_domain_id = prev_domain_id` (e.g., `"security"`) and `origin_persona = prev_persona`.
   - Append `prev_domain_id` into `secondary_lenses` (deduped, capped at `2`) so `QC` evaluates **`QC-CODE` + `QC-SEC`** together!
   - Remove the `:2711-2713` `DELEGATE_EXIT` guard once `EMBEDDED_DOMAIN_PACKS` (`pre_tool_use.rs`) / config pack lookup in Rust updates `qc_profiles` directly — making `escalate-to-build` O(1) in Rust!
3. **Fix Phase & Lane State Machine:**
   - `--inline-fix`: Only permit inline bypass of `plan_approved` when `phase` is `implement` or `qc` AND `--by` explicitly quotes the user; if `phase` is `analyze|spec|plan`, fail fast with a clear message telling the agent to either complete `plan` or escalate via `lane=quick` + record the fix task. When `--inline-fix` succeeds in `implement|qc` without an active `[~]` task in `plan.md`, register a scoped `inline_fix_tick` / quick fix target so `check_tick_gates` doesn't immediately block the very fix it just authorized.
   - `full` reset (`not inline_fix`): On `lane=quick`, also reset `quick_approved = false` and set `phase = "plan"` (matching `full` safety). In `run_approve_gates` (`state_cmd.rs` + `tdq_state.py`), when `state.escalated_from_investigate` is present, accept either an amended `spec.md` OR an explicit `Escalated Remediation §1c` table inside `plan.md` so an investigate-origin `spec.md` never deadlocks `approve plan`!

---

## Section 2: Two-Hat (`TDQ:CONSULT` vs `TDQ:GON`) + Active Expert Lens Without Breaking RTK `overwrite`

### 2.1 Root Cause of Current Protocol & SessionStart Hazards

1. **`protocol.rs::to_claude_json` Drops `overwrite` (`hooks/rust/tdq-dispatch/src/protocol.rs:314-357`):**
   - Lines `:314-338` execute `if let Some(steps) = &self.inject_steps { ... return Value::Object(...); }` **BEFORE** lines `:339-357` (`if let Some(ov) = &self.overwrite { ... }`).
   - Because `to_claude_json` returns early when `inject_steps` is populated, **any hook decision carrying BOTH `inject_steps` and `overwrite` (RTK rewrite, Worktree rewrite, LSP rewrite) silently discards `overwrite`!**
   - **Mandatory Protocol Fix:** Refactor `to_claude_json` (`:314-357`) so `inject_steps` and `overwrite` are **merged into the same `hookSpecificOutput` JSON object** (`additionalContext` + `permissionDecision: "allow"` + `updatedInput`), rather than mutually exclusive early returns. Add a dedicated unit test asserting both `additionalContext` and `updatedInput` coexist in `to_claude_json` output.

2. **`SessionStart` Non-Silent Branch Hardcodes `TDQ:GON` (`events/session_start.rs:359-384`):**
   - `handle_session_start` (`:359-384`) injects `[TDQ:GON]` and emits `"code": "TDQ:GON"` even when `phase == "analyze" || phase == "spec"`.
   - Meanwhile `hooks.json` invokes `SessionStart --silent-on-idle` (`handle_session_start_silent_on_idle` at `:387-418`), which returns `HookDecision::empty_json()` (`{}`) when `active_request` is empty or `phase == "idle"`, and emits **strictly 1 single line** (`!msg.contains('\n')` verified at `:471`) `[TDQ:NEXT] ...` when active.

---

### 2.2 Complete Two-Hat + Active Expert Lens Architecture

#### A. State & `TurnMeta` Schema (`storage.rs`, `state_cmd.rs`, `scripts/tdq_state.py`)
Extend `TdqState` (`storage.rs:19-40`) and `state.json` schema with 4 lightweight, backward-compatible optional fields:
- `active_persona`: `Option<String>` (short display label, e.g., `"Staff AppSec Engineer"`, `"Quant Researcher"`, `"Custom: GDPR/NĐ13 Officer"`)
- `secondary_lenses`: `Vec<String>` (max `2` items, e.g., `["security"]` on escalation or `["custom:gdpr-nd13"]` on mid-session pivot `S5`)
- `origin_domain_id`: `Option<String>` (written on `escalate-to-build`)
- `domain_source`: `Option<String>` (`"auto" | "explicit_user" | "custom_persona" | "escalated"`)

Extend `TurnMeta` (`storage.rs:331-346`) with 3 latch fields:
- `active_hat_req`: `Option<String>` (active request id/name)
- `active_hat_key`: `Option<String>` (`"CONSULT"` | `"GON"`)
- `active_lens_sig`: `Option<String>` (`"<domain_id>|<active_persona>|<secondary_lenses_joined>"`)

#### B. Deterministic Hat State Function (`compute_hat(state) -> "CONSULT" | "GON"`)
- **`CONSULT`** (`TDQ:CONSULT`): whenever `phase` is `"analyze"` or `"spec"`, OR `cong_dang_cho(state).is_some()` (e.g., pending clarification/spec approval), OR `phase == "plan"` while `plan_approved == false` AND `work_kind == "investigate"` exploratory framing is active. *(More simply & aligned with `2026-12-10-2348` Round 1: `phase in ["analyze", "spec"] || cong_dang_cho(state).is_some()` -> `TDQ:CONSULT`; `phase in ["plan", "implement", "qc", "report"] && cong_dang_cho(state).is_none()` -> `TDQ:GON`.)*
- **Wait — `SessionStart` alignment (`session_start.rs:359-384`):** Update `handle_session_start` to call `compute_hat(state)` instead of unconditionally emitting `TDQ:GON` during `analyze`/`spec`.

#### C. Three-Surface Zero-Regression Injection Pipeline
| Surface | Idle (`L0`: `active_request=""` or `phase=="idle"`) | Active (`L1–L3`) | RTK `overwrite` & `\n` Safety |
|---|---|---|---|
| **1. `SessionStart --silent-on-idle`** (`session_start.rs:387-418`) | **`{}` (`empty_json()`, `0 B` overhead)** | Appends compact suffix on the **same single line** (`0` `\n`): `[TDQ:NEXT] ... · hat:CONSULT · lens:security(AppSec Auditor)` | Preserves `:471` `!msg.contains('\n')` test invariant 100%. |
| **2. `state_cmd.rs` & `tdq_state.py` `echo_state`** (non-`--json` transitions: `init`, `set`, `approve`, `escalate-to-build`, `domain`) | Prints normal minimal idle line (`0` lens injection) | Emits immediate banner line in CLI stdout: `[TDQ:CONSULT\|lens=<domain_id>:<persona>(+<sec>)]` or `[TDQ:GON\|lens=...]` | Zero hook overhead; fires instantaneously when user/agent runs a state command (including mid-session persona pivots `S5` or `escalate-to-build`!). |
| **3. `PreToolUse` `TurnMeta` Latch** (`pre_tool_use.rs` + `storage.rs`) | **No-op** (returns `Allow` cleanly) | Fires ONLY when `(active_req, hat, lens_sig)` != `(TurnMeta.active_hat_req, active_hat_key, active_lens_sig)` — injecting a 1-line `[TDQ:<HAT> \| lens=<domain>:<persona>] <constraint>` reminder and latching `TurnMeta`. | **Strict Guard Order:** ONLY inject if `decision.decision == Allow && decision.overwrite.is_none() && decision.inject_steps.is_none()`. If `--shell-guard` executes `try_rtk_rewrite` (`overwrite.is_some()`), latch **skips** and waits for the next non-rewritten tool call. Plus `to_claude_json` (`protocol.rs:314-357`) is fixed so `inject_steps + overwrite` merge cleanly on all hosts. |

**Why `active_lens_sig` matters for Scenario `S5`:** In `S5`, a session starts in `security` (`hat=CONSULT` or `GON`), then mid-turn adds `"chuyên gia tuân thủ dữ liệu Nghị định 13/GDPR"` (`secondary_lenses: ["custom:nd13-gdpr"]`) and later triggers `escalate-to-build` (`domain_id="code-build"`, `secondary_lenses=["security","custom:nd13-gdpr"]`). Even if `phase` stays `"implement"`, `active_lens_sig` changes, immediately breaking the `TurnMeta` latch once and switching the active mental model without re-spamming subsequent tool calls!

---

## Section 3: Deterministic Multi-Domain `doc_lint` Audit & 12 QC Gate Profiles

### 3.1 Audit of `doc_lint` `R1..R19` + Proposed `R20-6` (`doc_lint_cmd.rs` & `doc_lint.py`)

Both Rust (`hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`) and Python (`scripts/doc_lint.py`) **must maintain 100% parity** (tested by `tests/test_rust_dispatch_parity.py`) and extract `Domain:` and `Work kind:` directly from document headers (`domain_id` optional CLI override / `state.json` fallback) with **zero exit-20 Python delegation**.

| Rule | Exact Grounding (`doc_lint_cmd.rs`) | False-Fail Trap on Non-Code / Multi-Domain Docs | Exact Rust + Python Parity Fix |
|---|---|---|---|
| **`R10`** (`§2b`) | Requires architecture/impl `§2b` sections on `spec.md` | Non-software `build` domains (`data-analytics` SQL/ETL, `finance-quant` strategy, `designer` prototype, `docs-comms`) don't have Backend/Frontend/API layers. | When `Domain:` is non-software (`data-analytics`, `finance-quant`, `designer`, `docs-comms`, `deep-research`, `security`), accept domain-equivalent `§2b` (`Pipeline/Data Model`, `Strategy Rules`, `UI States/Components`, `Outline/Audience`) instead of code-tier layers. |
| **`R14`** (`Đo trước` + `Dự phòng`) | `:1015-1072, 1116-1179`: triggers on ANY comparator (`<=`, `>=`, `<`, `>`, `tối đa`) or unit (`MB\|GB\|KB\|%\|ms\|giây\|phút\|token\|ký tự\|dòng\|s`) with num `!= 0, 1` unless `is_investigate_doc`. | Falsely fails `build` specs/plans containing statistical/financial/design/accessibility targets (`Sharpe >= 1.5`, `MaxDD <= 10%`, `95% CI`, `p < 0.05`, `>= 4.5:1` WCAG contrast, `>= 2` sources, `100%` row match) that lack a software benchmark `Đo trước` digit. | Keep strict `Đo trước` + `Dự phòng nếu trượt` for engineering runtime/perf SLAs in `code-build`/`ai-ml`/`hardware-iot`/`ops-infra`; recognize domain-equivalent baseline headers (`Baseline / Benchmark`, `Ngưỡng chuẩn / Tham chiếu`, `Fallback / Kiểm chứng`) and exempt statistical significance (`p < 0.05`, `CI`, `95%`) & WCAG contrast (`>= 4.5:1`). |
| **`R16`** (`Summary Callout`) | `:2071-2088, 2145-2155`: `<=120w`, `<=35w/sent`, `<=6` backticks/100w, `0` raw paths, `0` `:line` via `r":\d+\b"` where `!prev_char.is_numeric()`, opening lines `<= 2` `·`. | **Severe false-fail!** `!prev_char.is_numeric()` before `:\d+` matches `CVSS:9.8`, `CWE:89`, `CVE:2024`, `N:5000`, `P:0.01`, `ratio:3`, `tier:1`! Also `· <= 2` rejects `Domain: security · Persona: AppSec · Work kind: investigate · Risk: High`. | Narrow `:line` matcher to actual code/file references (`[\w./-]+\.(?:rs\|py\|ts\|tsx\|js\|jsx\|go\|java\|kt\|sql\|md\|json\|ya?ml\|toml\|sh\|html\|css):\d+\b`). Exempt header metadata strips starting with `Domain:` / `Work kind:` / `Persona:` from the `· <= 2` check. |
| **`R18`** (`Zone 1 Plain Text`) | `:2637-2860` (`meta_re` at `:2783`): **NO `investigate` exemption!** Scans `reports` up to `## 3.\|## 4.\|Đã test gì\|What was tested\|Chi tiết kỹ thuật\|Thời gian\|**Đã test gì`, caps `<=60w`/item, `<=3` backticks/100w, rejects `snake_case(...)` and `--cli-flags` and raw paths. | 1. Statistical/quant identifiers (`p_value(0.03)`, `sharpe_ratio(1.8)`, `max_drawdown(-12%)`) trigger `snake_case(...)`!<br>2. Backticking formulas/tickers/SQL tables in Quant/Data Executive Summaries hits `> 3/100w` (note: unbackticked `$12,500` currency passes, only backticked tokens count!).<br>3. `meta_re` omits `Domain:`, `Persona:`, `Dataset:`, `Confidence:`.<br>4. Custom report section titles miss the Zone-1 terminator regex so `R18` scans Zone 2 technical tables! | 1. Add `Domain:`, `Persona:`, `Secondary lenses:`, `Dataset:`, `Confidence:` to `meta_re` (`:2783`).<br>2. When `Domain:` is `data-analytics`, `finance-quant`, `deep-research`, `ai-ml`, or `security` (`investigate`), treat statistical function labels (`p_value(...)`, `sharpe_ratio(...)`, `cagr(...)`, `var_95(...)`) outside backticks as metrics, not code APIs.<br>3. Require report templates across all domains to start Zone 2 explicitly at `## 3.` / `Chi tiết kỹ thuật` so Zone 1 keeps plain executive prose (`<=3` backticks/100w). |
| **`R19`** (`Spec §1b / §7`) | `:3030-3101`: **NO `investigate` exemption!** Requires `## 1b.` with `Research` and `Interview` rows, and empty `## 7.`. | `security`, `data-analytics`, `finance-quant`, `deep-research` specs fail `R19` when they have `Dataset Audit` / `Threat Scope` / `Source Triangulation` instead of literal `Interview` rows, or put appendix data in `## 7.`. | Require `Interview` row strictly when `Work kind: build` on product-UX domains (`code-build`, `designer`, `hardware-iot`, `ai-ml`); accept domain-appropriate `§1b` grounding rows (`Dataset Audit`, `Source Triangulation`, `Threat Model`, `Baseline Run`) for Data/Quant/Research/Security/Ops/Docs. |
| **`R20-6`** *(v2.5 proposed)* | Proposed `§1c <-> Plan` traceability & 5 Software Archetypes (`CRUDL`) from `2026-12-10-2348` | If gated only on `Work kind: build`, non-software `build` domains (`data-analytics` ETL, `finance-quant` strategy, `designer` prototype, `docs-comms`) falsely fail CRUDL / Software Archetype `§1c` validation! | Gate `R20-6` software CRUDL/Archetype checks strictly on **`Work kind: build` AND `Domain in {code-build, ai-ml, hardware-iot, ops-infra}`** (software deliverables); use domain-native `§1c` tables (Metric/Schema `§1c`, Strategy Rule `§1c`, Screen/State `§1c`) for Data/Quant/Design! |

---

### 3.2 Deterministic QC Gate Specifications for All 12 Profiles

Every profile inherits the universal foundation (**`QC-F`**: `0` unresolved `P0/P1` blockers, every output claim backed by directly observed file/tool/data evidence, `0` leaked secrets/tokens) and composes cleanly when `secondary_lenses` is non-empty (e.g., `escalate-to-build` from `security` enforces `QC-CODE ∪ QC-SEC`).

| Profile | Domain(s) | Deterministic Machine-Checkable Checks (CLI / Script / Regex / Artifact Assertions) | Pass Threshold |
|---|---|---|---|
| **`QC-CODE`** | `code-build` (+ escalated code fixes) | 1. **TDD & Traceability:** `R20-1..6` (`§1c` <-> `plan.md` rows 1:1) + Test-before-Impl evidence in `plan.md` / git log.<br>2. **Clean Code (`soul.md`):** AST/line check verifying modified/new functions `<= 50` LOC (or justified invariant).<br>3. **Build & Test Gate:** `cargo test` / `pytest` / `npm test` executed *after final edit* with explicit count (`N passed; 0 failed; 0 skipped`).<br>4. **Archify & Diff Scope:** `tdq finish` verifies Archify freshness (`docs/kien-truc.md`) & `git diff --name-only` matches `plan.md` scope. | Exit `0` on build, lint, all tests, `doc_lint`, and `finish`. |
| **`QC-DATA`** | `data-analytics` | 1. **Automated Profiling Artifact:** `docs/tdq/artifacts/<slug>/profile.json` exists with `row_count`, `null_rates`, `duplicate_keys`, `date_range` per input table.<br>2. **Row-Count & Aggregate Conservation:** Script asserts `input_rows == clean_rows + dropped_rows` (`dropped_rows` categorized by reason; `0` silent NaN coercion).<br>3. **Reproducibility:** Script (`analyze_data.py`/`.sql`) in `docs/tdq/artifacts/<slug>/` exits `0` deterministically.<br>4. **Metric Completeness & Hologram Integrity:** Regex checks every headline metric has `N=`, time window, and denominator; Hologram HTML embeds serialized JSON matching `profile.json` (`0` synthetic placeholders) and passes `tdq doc url`. | `0` conservation errors; script exits `0`; Hologram HTTP `200`. |
| **`QC-QUANT`** | `finance-quant` | 1. **All `QC-DATA` checks** PLUS:<br>2. **Zero-Lookahead / Point-in-Time Assertion:** Backtest runner programmatically asserts `signal_timestamp < fill_timestamp` and strict In-Sample vs Out-of-Sample date boundary (`train_end < oos_start`).<br>3. **Cost & Slippage Realism:** Output JSON `quant_audit.json` contains both `gross_return` and `net_return` with non-zero `fee_bps` + `slippage_bps` (unless explicitly `0`-fee instrument documented).<br>4. **Mandatory Risk & Sample Table:** `Sharpe`, `Sortino` or `Calmar`, `Max Drawdown %`, `Trade Count N`, `Win Rate %`, `Expectancy`, explicit currency (`USD`/`VND`), plus parameter sensitivity matrix (`>= 3` grid points). | Lookahead assertions `== 0`; `net_return` & all 5 risk fields populated. |
| **`QC-RES`** | `deep-research` | 1. **Triangulation Coverage:** Every core claim row in deliverable/evidence matrix cites `>= 2` independent sources (URL/doc/file + date).<br>2. **Epistemic Tagging Regex:** Deterministic scan verifies every major conclusion carries `[Verified]`, `[Inferred]`, or `[Disputed]`.<br>3. **Contradiction Register:** Mandatory `Contradictions / Open Disagreements` table present (explicit `"None found after checking X vs Y"` if unanimous).<br>4. **Citation Hygiene:** `0` broken local `file://` links and `0` unverified numbers in Zone 1 (`R16`/`R18`). | `100%` core claims tagged & sourced; `0` broken links. |
| **`QC-DES`** | `designer` | 1. **Breadboard Reachability Check:** Flow graph (`screens` × `actions`) verified `0` orphan screens and `0` dead-end transitions.<br>2. **5-State Coverage Matrix:** Each key view has explicit specs/mocks for all 5 states (`Empty`, `Loading`, `Error`, `Loaded`, `Partial/Edge`).<br>3. **WCAG 2.2 AA Token Check:** Scriptable color/CSS audit verifies normal text contrast `>= 4.5:1`, large text/UI `>= 3.0:1`, interactive target size `>= 24x24px` (mobile `>= 44x44px`).<br>4. **Live Prototype Check:** `docs/tdq/artifacts/<slug>/*.html` served via `tdq doc url` returns HTTP `200` with `0` unbundled broken assets. | `0` dead ends; `5/5` states per view; WCAG AA ratios pass; HTTP `200`. |
| **`QC-SEC`** | `security` | 1. **Structured Threat Surface:** Findings mapped to `STRIDE` / `OWASP` + affected asset/component.<br>2. **Grounded Proof Per Finding:** Each finding carries `[Severity + CVSS/CWE]`, verified `file:line` or reproducible command PoC, blast radius, and concrete remediation control/patch.<br>3. **Zero Secret Leakage:** Regex secret scan across `docs/` and working memory reports `0` unredacted API keys, JWTs, or private keys.<br>4. **Escalation Composition:** If remediated via `escalate-to-build`, runs **`QC-SEC ∪ QC-CODE`** including a regression test proving the attack vector is rejected. | `0` ungrounded findings; `0` leaked secrets; PoC/regression verified. |
| **`QC-ARCH`** | `architecture` | 1. **ADR & Trade-Off Matrix:** `>= 2` concrete architectural options compared with cost, latency/scale, and reversibility (`1-way` vs `2-way` door).<br>2. **Boundary & Diagram Validity:** Mermaid code blocks pass syntax rules (quoted labels with `()`, supported diagram header); module boundaries verified against repo via `rg`/AST (`0` hallucinated files).<br>3. **Failure Mode & NFR Envelope:** Explicit SLOs (`p95`, throughput, concurrency) + SPOF / degradation / rollback behavior table. | `>= 2` options + `0` invalid Mermaid blocks + `0` stale symbols. |
| **`QC-AIML`** | `ai-ml` | 1. **Split & Leakage Guard:** Eval script asserts `train ∩ val == ∅` and `val ∩ test == ∅` (exact row/ID/doc hash check).<br>2. **Baseline Delta Table:** Compares candidate against simple deterministic/prompt baseline using pinned model/seed and hardware/API runtime.<br>3. **Deterministic Eval Output:** `docs/tdq/artifacts/<slug>/eval_results.json` exits `0` reporting primary metric (`F1`/`RMSE`/`Pass@k`), latency `p95`, and cost/1k calls.<br>4. **Error Slice Taxonomy:** `>= 3` concrete failure slices with root causes + prompt-injection/guardrail test when user input is untrusted. | `0` split overlap; `eval_results.json` exits `0`; `>= 3` slices. |
| **`QC-IOT`** | `hardware-iot` | 1. **Electrical & Power Budget Sheet:** Script/table checks voltage domain compatibility (`3.3V` vs `5V` level-shifting), `I_peak`, `I_sleep`, thermal headroom, and battery-life formula (`mAh / avg_mA`).<br>2. **Protocol & Timing Budget:** Pinout map (`0` pin conflicts) + bus timing/baud/payload cadence (`UART`/`I2C`/`SPI`/`BLE`/`MQTT`).<br>3. **Firmware / HAL Build & Watchdog:** Toolchain check (`cargo`/`pio`/`idf.py` compile or HAL mock test) exits `0`; explicit brownout/sensor-disconnect fail-safe state machine verified. | `0` pin/voltage conflicts; build/HAL tests exit `0`; fail-safe defined. |
| **`QC-OPS`** | `ops-infra` | 1. **Dry-Run / Static Validation:** `terraform validate`/`plan`, `kubectl --dry-run=client`/`diff`, `helm lint`, `shellcheck`, or `docker build` exits `0` (where tools exist).<br>2. **Rollback & Blast-Radius Gate:** Exact executable rollback command + `RTO`/`RPO` + blast radius documented.<br>3. **Security & Idempotency:** `0` hardcoded secrets; least-privilege IAM/ports; re-running apply/provisioning step is idempotent + health probes/alerts defined. | Dry-run/lint exits `0`; `0` plaintext secrets; verified rollback steps. |
| **`QC-DOC`** | `docs-comms` | 1. **Readability & Lint:** `doc_lint` passes (`R16`/`R18` Zone-1 clarity, `i18n_check.py` exit `0` where scoped).<br>2. **Command / API Truth Check:** Every documented CLI flag, endpoint, env var, and snippet cross-checked against current codebase (`0` dead flags/symbols).<br>3. **Link Integrity & Structure:** Automated link checker confirms `0` broken local `file://` or relative links; Prerequisites + Quickstart + Troubleshooting present. | `doc_lint` exit `0`; `0` broken links; `100%` CLI/API verified. |
| **`QC-CUSTOM`** | `custom` / `custom-persona` (e.g., Legal `NĐ13/GDPR`, Ops SOP) | 1. **Confirmed Custom Rubric:** `>= 3` user-confirmed measurable acceptance criteria captured in `spec.md` / `brief.md`.<br>2. **1:1 Evidence Matrix:** Table mapping `Criterion -> Deterministic Check/Artifact -> Observed Result` (`0` unverified criteria).<br>3. **Universal Grounding & Redaction:** Every number/stat tagged `[Verified/Inferred/Disputed]` + `0` PII/secret leaks.<br>4. **Multi-Lens Union:** Automatically unions checks from any active `secondary_lenses` (e.g., `QC-CUSTOM ∪ QC-SEC` in `S5`). | `100%` rubric rows verified; `0` PII/secret leaks; union checks pass. |

---

## Section 4: Rust & Python Parity Test Plan (For Implementation Phase)

Add symmetric tests to `hooks/rust/tdq-dispatch/src/` unit tests **and** `tests/test_rust_dispatch_parity.py`:

1. **`test_edit_guard_v2_data_subagent_artifacts_slug_only`:** Assert scoped subagent writing `docs/tdq/artifacts/<active_slug>/analyze_data.py` & `.html` is **ALLOWED**, while writing `docs/tdq/artifacts/<other_slug>/x.py` or `src/x.py` is **DENIED** (`[TDQ:SCOPED-WRITE]`).
2. **`test_shell_guard_v2_abs_and_cd_docs_artifact_redirects`:** Assert `> /repo/docs/tdq/artifacts/<slug>/out.json` and `cd docs/tdq/artifacts/<slug> && python3 analyze.py > out.json` pass in `analyze`/`investigate`, while `> src/out.json` and `> docs/../src/out.json` remain **DENIED**.
3. **`test_edit_guard_v2_agy_brain_generative_ui_allow_vs_deny`:** Assert leader writing `<brain>/<conv-id>/widget.html` and `<brain>/<conv-id>/scratch/chart.html` and `<brain>/<conv-id>/.system_generated/swarm/plan.json` is **ALLOWED** during `analyze`/`investigate`, while `<brain>/<conv-id>/.system_generated/logs/transcript.jsonl` or `<brain>/<conv-id>/exploit.py` is **DENIED**.
4. **`test_escalate_to_build_preserves_origin_and_secondary_lenses`:** Escalating `security` -> `code-build` sets `origin_domain_id="security"`, adds `"security"` to `secondary_lenses`, handles natively in Rust (no exit `20`), resets `quick_approved=false` on `lane=quick` (non-inline), and enforces `--inline-fix` phase rule.
5. **`test_protocol_to_claude_json_merges_inject_steps_and_overwrite`:** Assert `HookDecision::allow().with_inject_steps(...).with_overwrite(...)` preserves **both** `updatedInput` and `additionalContext` on Claude host.
6. **`test_turn_meta_hat_lens_latch_never_clobbers_rtk_overwrite`:** Assert RTK shell rewrite (`overwrite.is_some()`) emits ONLY RTK `overwrite` without losing it, and defers lens latch to the next non-rewritten allow decision; verify `SessionStart --silent-on-idle` outputs `{}` (`0 B`) on idle and single-line (`0` `\n`) with `hat:` + `lens:` when active.
7. **`test_doc_lint_multidomain_r14_r16_r18_r19_r20_parity`:** Assert `CVSS:9.8`, `CWE:89`, `N:5000`, `p_value(0.03)`, `sharpe_ratio(1.8)`, `Sharpe >= 1.5`, and `Domain: ... · Persona: ...` pass in Rust `doc_lint_cmd.rs` and Python `doc_lint.py` with identical exit codes and error keys, while broken code references (`src/auth.rs:42` in Zone 1) still fail.
