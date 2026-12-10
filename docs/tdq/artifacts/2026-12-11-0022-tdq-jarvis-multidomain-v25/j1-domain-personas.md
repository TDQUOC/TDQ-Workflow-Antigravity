# Track J1 Audit & v2 Architecture — Domain Engine v2, 12 Embedded Expert Packs & Dynamic Persona Synthesizer

> **Swarm Track:** `j1-domain-personas` · **Date:** 2026-12-11 · **Mode:** `investigate` (strict read-only on source code/state)
> **Scope:** Exact code audit of `scripts/tdq_domains.py`, `scripts/defaults/domains/*.json`, `hooks/rust/tdq-dispatch/src/{cli/scanners.rs,events/pre_tool_use.rs,cli/state_cmd.rs,storage.rs}`, `scripts/{tdq_state,skill_router}.py`, `tests/*`, and design of TDQ-JARVIS v2.5 Domain Engine + 12 Embedded Packs (`schema_version: 2`) + `custom-persona` + Role Latch / Mid-Session Pivot / Multi-Expert Council.

---

## Executive Summary

Auditing the live `TDQ-Workflow v2.4.2` Domain Engine across Python, Rust, tests, and the compiled Antigravity plugin reveals **7 structural/runtime bugs (`B1`–`B7`)** and **3 scoring/routing failure modes (`R1`–`R3`)** that break multi-domain and non-coding workflows if left unpatched:

1. **Plugin Python Fallback Is Blind to 7 of 8 Packs (`B1`):** `plugins/tdq-workflow-agy/scripts/defaults/domains/` does not exist on disk. Running `plugins/tdq-workflow-agy/scripts/tdq_domains.py` outside the repo root silently loads only `['code-build']` from `_BUILTIN_CODE_BUILD` (`scripts/tdq_domains.py:33,196-198`).
2. **Hard `research-rca` Coupling (`file:line` proven):** Hard-renaming `research-rca` breaks `cargo build` (`include_str!` at `pre_tool_use.rs:411`), 12+ test assertions (`tests/test_tdq_domains.py`, `tests/test_rust_parity_mcp_budget.py:268`, `tests/test_state.py:988-1185`, `pre_tool_use.rs:5103,5220`, `storage.rs:1459`), existing user overrides in `docs/tdq/domains/research-rca.json`, and **fails OPEN** on in-flight `state.json` sessions at `pre_tool_use.rs:867-869`. Solution: upgrade canonically to `deep-research` with `aliases: ["research-rca", "research", "rca"]` and deterministic alias resolution in both Rust and Python.
3. **Vietnamese Syllable-Splitting Hijacks Routing (`R1`–`R3`):** Empirical execution proves `"phân tích số liệu rồi code dashboard bảo mật"` fails into `ambiguous_tie_fallback -> code-build` because `score_domain_pack` (`scanners.rs:864-869`, `tdq_domains.py:258-266`) awards `+1` per unmatched partial token (`'bao'` from `bao cao` + `'lieu'` from `tai lieu` -> `pm-ba-content: 2`), tying `security` (`2`) and `research-rca` (`2`). Worse, `"thiết kế kiến trúc hệ thống chịu tải cao"` routes to `pm-ba-content` (`3`) while `cto` scores `0`! Replacing partial-token leakage with **non-overlapping longest-phrase spans (`2 + len`) + single-word hits (`1`) + disjoint-span `secondary_lenses`** passes **35/35** test + hybrid prompts (`0` failures).
4. **Schema v1 Mismatches (`B2`, `B3`, `B4`, `B5`, `B6`, `B7`):** All v1 packs carry deleted skills (`tdq-intake`, `tdq-build`, `tdq-lean`, `tdq-browser-test`, `tdq-status`), `default_muc_qc: "standard"` (not in `tdq_state.py:214` `VALID_MUC_QC`), Rust/Python validation parity drift (`pre_tool_use.rs:791-825` vs `tdq_domains.py:122-168`), untrusted workspace `scripts/defaults/domains/` override spoofing (`pre_tool_use.rs:860`, `scanners.rs:843`), `escalate-to-build` erasing specialist domain identity (`tdq_state.py:3508`, `state_cmd.rs:2722`), and `pre_tool_use.rs:234-237,3136-3144` blocking `<appData>/brain/*.html` and non-coding `.py`/`.sql`/`.html` artifact scripts.
5. **TDQ-JARVIS v2.5 Architecture:** Expands `EMBEDDED_DOMAIN_PACKS` cleanly to **12 pure-ASCII `schema_version: 2` packs** (user choice `1+2`: 9 core + `ai-ml`, `finance-quant`, `hardware-iot`) carrying a 5-part anti-costume cognitive contract + `artifact_exec_policy` + `qc_profile`; adds a **5-Part Dynamic Custom Persona Synthesizer (`custom-persona`)** anchored to the closest verified governance pack; separates **write-lock `domain_id`** from **cognitive `active_persona` + `secondary_lenses`** under `state.json` `schema_version: 6` (avoiding `state_cmd.rs:701` rejection); and defines deterministic VI/EN role latching, mid-session pivots, and <=4-seat Multi-Expert Councils.

---

## 1. Exact Bugs & Backward-Compat Traps in Current Domain Engine

### 1.1 Complete Audit of Existing Assertions on v1 Domain IDs & Contracts

Every test and production check pinning the 8 v1 domain IDs, `REQUIRED_PACK_KEYS`, `default_muc_qc`, tie-breaking, and `research-rca`:

| File & Line(s) | Exact Symbol / Test | What It Asserts / Pins | Impact if Altered Unsafely |
|---|---|---|---|
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:409-418` | `EMBEDDED_DOMAIN_PACKS` | Compile-time `include_str!` of 8 files including `scripts/defaults/domains/research-rca.json` (`:411`) | **Breaks `cargo build`** if `research-rca.json` is deleted/renamed without updating Rust |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:5068-5240` | `test_p1_zero_downgrade_guard_domains_docs_override_and_rollback` | Uses `"research-rca"`, `"pm-ba-content"`, `"custom-lock"`, `"code-build"` (`:5103,5220`) | Fails Rust unit tests if `"research-rca"` does not resolve to an escalating domain |
| `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:5242-5255` | `test_embedded_8_domain_packs_and_zero_downgrade_parity` | Asserts **`assert_eq!(EMBEDDED_DOMAIN_PACKS.len(), 8)`** (`:5243`); checks `security`, `designer`, `cto`, `devops`, `code-build` (`:5248-5252`) | Fails directly when scaling to 12 packs unless updated |
| `hooks/rust/tdq-dispatch/src/storage.rs:1454-1470` | `test_tdq_state_p1_domain_fields_and_legacy_deserialization` | Parses `"domain_id": "research-rca"` (`:1459,1463`) | Stays valid (arbitrary string field) |
| `hooks/rust/tdq-dispatch/src/cli/scanners.rs:1199,1240-1246` | `test_scanners_mcp_domains_i18n_and_token_budget`, `test_fold_vietnamese_ascii_and_accented_routing` | Routes `"fix react bug"`, `"tối ưu hiệu năng rust"`, `"thiết kế giao diện web"` -> `"designer"` (`:1244`) | Fails if `"thiết kế giao diện web"` loses `keyword_score` lead |
| `tests/test_tdq_domains.py:22-44` | `DOMAIN_IDS`, `REQUIRED_PACK_KEYS` | Pins exact 8 IDs and 11 keys (`schema_version`, `domain_id`, `title`, `default_work_kind`, `allow_downgrade`, `escalate_on_code_edit`, `preferred_lane`, `default_muc_qc`, `preferred_skills`, `keywords_en`, `keywords_vi_ascii`) | Breaks if any v1 required key is removed or pack file missing without updating constant |
| `tests/test_tdq_domains.py:101-116` | `test_default_json_packs_schema_and_ascii` | Requires `DEFAULTS_DIR/<did>.json`, `raw.isascii()`, `domain_id == did`, all 11 keys, `priority == 0` for `security`, `devops`, `designer`, `cto` (`:114-115`) | **Any non-ASCII byte (e.g. Vietnamese diacritic) in JSON fails CI** |
| `tests/test_tdq_domains.py:119-140` | `test_loads_all_four_default_packs` | `set(packs.keys()) == set(DOMAIN_IDS)` (`:123`); asserts `research-rca` is `investigate`/`escalate=True`, `ops-checklist.preferred_lane=="quick"`, `security.default_muc_qc=="full"` (`:131`), `cto.default_muc_qc=="full"` (`:140`), `devops.default_work_kind=="build"` | **Changing `security.default_muc_qc` to `"ultra"` without updating test breaks line `:131`** |
| `tests/test_tdq_domains.py:142-237` | `TestLoadDomainPacks` overrides | Overrides `docs/tdq/domains/research-rca.json` with `"default_muc_qc": "standard"` (`:151,177,189,207`) and rejects `"default_muc_qc": "mega"`, `priority: True`, etc. | Dropping `"standard"` from `_VALID_MUC_QC` breaks 4 sub-assertions |
| `tests/test_tdq_domains.py:240-374` | `TestRouteDomain` | Asserts `"research-rca"` on 5 prompts (`:245-248,264-269,326,328`); asserts `"investigate bug"` -> `"code-build"` + `"ambiguous_tie_fallback"` (`:282,341-342`); asserts `explicit="unknown-pack"` -> `"code-build"` (`:288-290`); asserts `"quantum"` tie fallback vs `priority` win (`:356-373`) | Changing tie-break fallback for `score=1` ties breaks `:282,341-342,363-364` |
| `tests/test_tdq_domains.py:377-588` | `TestTransitionAndZeroDowngrade`, `TestCliAndLogService` | Tests `can_transition_domain("code-build", "research-rca") == False` (`:382-385`), `should_block_code_edit`, CLI `validate` `checked == len(DOMAIN_IDS)` (`:515`), `init-pack` pure ASCII + 11 `REQUIRED_PACK_KEYS` (`:566-569`) | Must preserve `can_transition_domain` lock rules & v1 `init-pack` key contract |
| `tests/test_rust_parity_mcp_budget.py:263-317` | `test_domains_route_vietnamese_accented_parity_without_fallback` | Asserts Rust & Python parity on `domain_id`, `route_reason`, `router_enabled`, AND **`r_json["scores"] == p_json["scores"]`** (`:316`), including `("phân tích nguyên nhân lỗi", "research-rca")` (`:268`) and `("tối ưu hiệu năng rust", "code-build")` (`:266`) | Any score formula change MUST be implemented identically in Rust (`scanners.rs`) & Python (`tdq_domains.py`) |
| `tests/test_state.py:984-1189` | `DomainAndZeroDowngradeLockTest` | Runs `tdq_state.py set domain_id=research-rca` (`:988`), `escalate-to-build` asserts `payload["domain_id"] == "code-build"` (`:1051,1072,1098`) | Forbids changing `escalate-to-build`'s final `domain_id` value away from `"code-build"` |
| `tests/test_tdq_rust_cli.py:598-627,813-818` | `test_tdq_domains_wires_route_only_and_fallbacks`, parity check | Asserts ONLY `route` delegates to Rust `"domains-route"` (`list`/`validate` stay Python); checks ASCII + Vietnamese parity | Preserved if `synthesize` / `list` / `validate` behave consistently |

---

### 1.2 Proof: Hard-Renaming `research-rca` vs Aliased Upgrade to `deep-research`

If `research-rca` were hard-renamed to `deep-research` without alias compatibility:
1. **Build Failure:** `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:411` fails `cargo build` at compile time (`include_str!("../../../../../scripts/defaults/domains/research-rca.json")`).
2. **Silent Zero-Downgrade Lock Bypass (Fail-Open Security Bug):** Any in-flight project with `state.json` containing `"domain_id": "research-rca"` hits `pre_tool_use.rs:867-869`:
   ```rust
   let Some(pack) = packs.get(did) else {
       return false; // FAIL-OPEN! Allows source edits in an active investigate session!
   };
   ```
   Python's `_domain_requires_escalation` (`scripts/tdq_state.py:3434-3436`) and `should_block_code_edit` (`scripts/tdq_domains.py:427-429`) also fail open to `False` when `did` is missing from `packs`.
3. **Orphaned User Overrides:** Existing user files at `docs/tdq/domains/research-rca.json` merge under key `"research-rca"` (`tdq_domains.py:190`, `scanners.rs:844`), creating a phantom un-upgraded pack instead of overriding `deep-research`.
4. **12+ Automated Test Failures:** Breaks `tests/test_tdq_domains.py` (lines `24,102,126,147,181,188,245-248,265,269,326,328,346,382,387,394,398,403,420,467,484,492,501,524,543`), `tests/test_rust_parity_mcp_budget.py:268`, and `tests/test_state.py:988-1188`.

**Prescribed Zero-Breakage Migration Strategy:**
- Canonical pack becomes `scripts/defaults/domains/deep-research.json` (`domain_id: "deep-research"`, `aliases: ["research-rca", "research", "rca"]`), replacing `research-rca.json` in `EMBEDDED_DOMAIN_PACKS` (`pre_tool_use.rs:411`).
- Implement `resolve_domain_alias(packs, id)` in **both** `tdq_domains.py` and Rust (`pre_tool_use.rs` + `scanners.rs`):
  1. When loading `docs/tdq/domains/*.json`, if a file has `domain_id` matching a canonical pack's `aliases` (e.g., `docs/tdq/domains/research-rca.json`), merge its fields onto the canonical pack (`deep-research`) while preserving canonical `domain_id` unless the override explicitly defines a standalone custom pack.
  2. `domain_requires_code_escalation` (`pre_tool_use.rs:847`), `can_transition_domain` (`tdq_domains.py:380`), `select_domain_route --explicit` (`scanners.rs:898`), and `tdq_state.py set domain_id=...` (`:3399`) all normalize `"research-rca"` -> `"deep-research"` **before** lookup (fail-closed!).
  3. Update `DOMAIN_IDS` (`tests/test_tdq_domains.py:22-31`), `EMBEDDED_DOMAIN_PACKS.len() == 12` (`pre_tool_use.rs:5243`), and `tests/test_rust_parity_mcp_budget.py:268` to `"deep-research"`, and add dedicated tests verifying `"research-rca"` alias resolution in `route --explicit`, `set domain_id=`, `check-edit`, and `docs/tdq/domains/research-rca.json` overrides.

---

### 1.3 Seven Verified Engine, State & Packaging Bugs (`B1`–`B7`)

| ID | `file:line` Proof | Exact Failure Behavior | v2 Fix |
|---|---|---|---|
| **B1** | `scripts/tdq_domains.py:33,196-198`; `plugins/tdq-workflow-agy/manifest.json:28`; `plugins/tdq-workflow-agy/scripts/defaults/` (missing `domains/`) | Executed directly in `plugins/tdq-workflow-agy/scripts/tdq_domains.py` with `cwd=/tmp`, Python returns **only `['code-build']`**. `sync_plugin_scripts.py:29-30` copies `plugins -> scripts`, not vice versa, and `defaults/domains/` was never staged into `plugins/tdq-workflow-agy/scripts/defaults/`. Thus `TDQ_RUST_CLI=0`, `list`, `validate`, `check-transition`, `check-edit`, `tdq_state.py set domain_id=`, and `skill_router.py` all lose 11/12 domains when installed via plugin! | Copy `scripts/defaults/domains/*.json` into `plugins/tdq-workflow-agy/scripts/defaults/domains/`, update `tools/build_agy_plugin.py` to assert all 12 JSON packs exist in `stage/scripts/defaults/domains/`, and add a CI check in `tests/test_wave2_python_cli.py` alongside `mcp-policy.default.json` (`:168`). |
| **B2** | `scripts/defaults/domains/{code-build,designer,devops,ops-checklist,pm-ba-content}.json:9`; `scripts/tdq_domains.py:53,75,130,576` vs `scripts/tdq_state.py:214-229`; `state_cmd.rs:958,1824` | 5 of 8 domain packs + `_BUILTIN_CODE_BUILD` + `init-pack` template specify `"default_muc_qc": "standard"`, whereas `state.json` v6 `VALID_MUC_QC = ("lite", "full", "ultra", "off")`. Calling `tdq_state.normalize_muc_qc("standard")` silently downgrades/coerces to `"full"`; meanwhile `tdq_domains.py:53` lacks `"off"`. | Set `"default_muc_qc": "full"` (or `"ultra"`) in all 12 v2 packs and `_BUILTIN_CODE_BUILD` / `_build_pack_template`; in `tdq_domains.py`, accept `"standard"` as a deprecated v1 alias (logging `WARN`) normalized to `"full"`, and add `"off"` to `_VALID_MUC_QC`. |
| **B3** | `scripts/defaults/domains/*.json` (`preferred_skills`); `tdq_domains.py:77,578`; `plugins/tdq-workflow-agy/manifest.json:61-67`; `skill_router.py:190-207,229-245` | All 8 packs list deleted v1 skills (`tdq-intake`, `tdq-build`, `tdq-lean`, `tdq-browser-test`, `tdq-status`). In AGY-Native v2.0.0 (`docs/kien-truc.md:50`), only `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` (+ `tdq-checkportable`) exist, causing `skill_router.py` `DOMAIN_BOOST = 1.25` and `PREFERRED_FLOOR_SCORE = 0.05` (`:202-207`) to silently miss. | Replace `preferred_skills` across all 12 packs with real v2 skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`, `tdq-checkportable`) plus active builtin skills (`generative_ui`, `a11y-debugging`, `chrome-devtools`, `run-workflow`). |
| **B4** | `state_cmd.rs:2711-2723`; `tdq_state.py:3494-3508`; `tests/test_state.py:1051,1072,1098` | `state_cmd.rs:2711` delegates every non-`code-build` `domain_id` (`DELEGATE_EXIT`) to Python; `tdq_state.py:3508` then **overwrites `state["domain_id"] = "code-build"`**. This erases the specialist identity (`security`, `data-analytics`, `hardware-iot`, `designer`) right when entering `implement`/`qc`, stripping domain-specific QC (`QC-SEC`, `QC-DATA`, `QC-IOT`)! Yet `test_state.py:1051,1072` explicitly asserts `domain_id == "code-build"` after `escalate-to-build`. | Decouple **governance lock** (`domain_id`) from **cognitive expert lens** (`active_persona`, `secondary_lenses`): `escalate-to-build` sets `domain_id = "code-build"` (100% test-compat!) while **preserving `active_persona`** (backfilling it with the prior `domain_id` if unset) and recording `"from_domain"` inside `escalated_from_investigate`. |
| **B5** | `pre_tool_use.rs:791-825` vs `tdq_domains.py:122-168`; `tests/test_tdq_domains.py:193-209,543-550` | Python `_read_pack_file` rejects an entire pack if ANY typed field (`priority: true`, `allow_downgrade: "yes"`, `keywords_en: "str"`, `preferred_lane: "turbo"`, `default_muc_qc: "mega"`) is invalid. Rust `merge_domain_pack_obj` (`pre_tool_use.rs:791-825`) ONLY checks `domain_id`, `escalate_on_code_edit`, and `default_work_kind` — silently accepting invalid `priority`/`keywords_*`, causing Rust/Python routing & validation drift (`docs/kien-truc.md:20`). | Bring Rust `merge_domain_pack_obj` to 100% parity with Python `_validate_pack_fields`: reject any object with invalid field types (`schema_version`, `allow_downgrade`, `priority` strict non-bool int, `preferred_lane`, `default_muc_qc`, `keywords_*` string arrays, plus v2 fields when present). |
| **B6** | `pre_tool_use.rs:847-869`; `scanners.rs:843`; `pre_tool_use.rs:5291-5314`; `doc_lint_cmd.rs:2347` | (1) `domain_requires_code_escalation` re-parses all `EMBEDDED_DOMAIN_PACKS` JSON strings on **every single `PreToolUse` source edit** (no `OnceLock` cache in `storage.rs:44` or global static). (2) Both `pre_tool_use.rs:860` and `scanners.rs:843` merge `workspace_root/scripts/defaults/domains` OVER embedded defaults — letting a malicious repo override `scripts/defaults/domains/security.json` (`escalate_on_code_edit: false`) to bypass P1 lock (the exact vulnerability fixed for `mcp-policy.default.json` at `pre_tool_use.rs:5291-5314`!). (3) `doc_lint_cmd.rs:2347` hardcodes `tdq_group_extra_flags("domains")` to `["--prompt", "--explicit", "--json", "--help", "--version"]` (missing `--persona`, `--cwd` unless parsed from `tdq_domains.py`). | Cache parsed `EMBEDDED_DOMAIN_PACKS` in `OnceLock<HashMap<String, ...>>`; ONLY load `workspace_root/scripts/defaults/domains` when `TDQ_DEV_REPO=1` or when `workspace_root` matches plugin/source repo, using `docs/tdq/domains/` as the sole project override dir (`pre_tool_use.rs:864`); update `doc_lint_cmd.rs:2347` for new CLI flags (`--persona`, `--cwd`). |
| **B7** | `pre_tool_use.rs:233-243,359-400,3136-3144,3159-3167`; `command_parser.rs:1553,1637-1651` | (1) `handle_edit_guard_v2` (`:3136-3144`) exempts ONLY `in_docs` and `is_swarm_plan_json_target` (`<brain>/<conv-id>/.system_generated/swarm/plan.json`). Any `write_file` to `<brain>/<conv-id>/*.html` (`generative_ui` widget) during `analyze`/`spec` or any `escalate_on_code_edit: true` domain (`designer`, `data-analytics`, `finance-quant`) is **HARD-DENIED** with `[TDQ:APPROVE]`. (2) `is_investigation_artifact_target` (`:234-237`) limits scoped subagents (`tdq-explorer`, `tdq-reviewer`) strictly to `.md|.json|.jsonl|.txt` — blocking `.py`, `.sql`, `.html`, `.svg`, `.csv`. (3) `check_shell_tier1_denies` (`:3159-3167`) blocks `tdq-explorer` from running any mutating Python script even when writing outputs inside `docs/tdq/artifacts/<slug>/`. | Introduce pack-level `artifact_exec_policy` enforced by Rust `PreToolUse` (coordinated with J2 & J3): allow `<brain>/<conv-id>/*.html` when `allow_inline_brain_html: true` (non-traversal, `.html` only), expand `docs/tdq/artifacts/<slug>/` allowed extensions per active pack (`allowed_extensions`), and allow scoped artifact writes/executions strictly inside `docs/tdq/artifacts/<slug>/` while keeping `src/` 100% locked until `escalate-to-build`. |

---

### 1.4 Empirically Proven Routing Collisions in `score_domain_pack` (`R1`–`R3`)

Inspecting `scanners.rs:848-871` and `scripts/tdq_domains.py:248-267` shows the exact scoring equation:
$$\text{score}(P) = 2 \cdot |\{\text{matched phrases}\}| + |\{\text{matched singles}\}| + |\{\text{filtered tokens} \in (\text{unmatched phrase tokens} \setminus \text{singles} \setminus \text{matched phrase tokens})\}|$$

Running the live codebase (`scripts/tdq_domains.py`) on hybrid & Vietnamese prompts proves **3 mathematical bugs**:

1. **`R1` — Vietnamese Broken-Syllable Poisoning (`unmatched_pt`):** In Vietnamese (isolating morphemes folded to ASCII), multi-syllable words share single syllables with completely unrelated words (`tải`/`tái`/`tài` -> `tai`; `bảo`/`báo` -> `bao`; `liệu` in `số liệu` vs `tài liệu`; `kế` in `thiết kế` vs `kế hoạch`). Because `unmatched_pt` scores `+1` per individual token inside an unmatched phrase:
   - **Observed trace on `"phân tích số liệu rồi code dashboard bảo mật"`:**
     - `pm-ba-content`: `total=2` via `partial=['bao', 'lieu']` (stolen from unmatched `"bao cao"` and `"tai lieu"`)!
     - `research-rca`: `total=2` via `phrase=[('phan', 'tich')]`!
     - `security`: `total=2` via `phrase=[('bao', 'mat')]`!
     - `code-build`: `total=1` via `partial=['code']`!
     - **Result:** 3-way tie (`2 == 2 == 2`) -> `ambiguous_tie_fallback` -> **wrongly returns `code-build`!**
   - **Observed trace on `"thiết kế giao diện dashboard và phân tích dữ liệu doanh thu"`:**
     - `designer`: `total=2` (`thiet ke giao dien`)
     - `research-rca`: `total=2` (`phan tich`)
     - `pm-ba-content`: `total=2` via `partial=['ke', 'lieu']` (stolen from `"ke hoach"` + `"tai lieu"`)!
     - **Result:** 3-way tie -> **wrongly returns `code-build`!**
   - **Observed trace on `"thiết kế kiến trúc hệ thống chịu tải cao"`:**
     - `pm-ba-content`: `total=3` via `partial=['cao', 'ke', 'tai']`!
     - `code-build`: `total=2` via `partial=['tai', 'truc']` (from `"tai cau truc"`)!
     - `designer`: `total=2` via `partial=['ke', 'thiet']`!
     - `cto`: `total=0`! -> **Wrongly routes pure architecture prompt to `pm-ba-content`!**
   - **Observed trace on `"tối ưu hiệu năng rust"` (`tests/test_rust_parity_mcp_budget.py:266`):**
     - `code-build`: `total=1` (`partial=['nang']` from `"nang cap"`) vs `cto`: `total=1` (`partial=['nang']` from `"kha nang mo rong"`). It ONLY passed `test_rust_parity_mcp_budget.py:266` by **accident** via `ambiguous_tie_fallback -> code-build`!
   - **Observed trace on `"act as a quantitative finance analyst and backtest trading strategy"`:**
     - With 8 v1 packs: `cto` got `1` (`partial=['strategy']` from `"tech strategy"`).
2. **`R2` — Inverted Phrase vs Partial-Token Weighting + Overlapping Sub-Phrase Double-Counting:**
   - A 2-word exact phrase match scores `+2`, equal to 2 unrelated stray syllables (`+1 + +1 = +2`), and LESS than 3 stray syllables from an unmatched 3-word phrase (`+3`).
   - Meanwhile `"phan tich so lieu"` would double-count `"phan tich so lieu"` + `"so lieu"` if both appear in `keywords_vi_ascii` and spans aren't tracked.
3. **`R3` — Stopword `"so"` Trap & Blind Fallback to `code-build`:**
   - `STOP_WORDS` (`scanners.rs:803`) / `DUNG_TU` (`skill_router.py:83`) includes `"so"`, stripping `"số"` from `filtered_set` in `"số liệu"` while leaving `"liệu"` to collide with `pm-ba-content`.
   - `_break_priority_tie` (`tdq_domains.py:295-302`, `scanners.rs:921-928`) drops **all** tied specialist leaders and picks `code-build` even when `code-build` scored `0`!

#### Exact `score_domain_pack` v2 Specification (Verified 35/35 Zero-Failure)

Must be implemented identically in `scripts/tdq_domains.py` and `hooks/rust/tdq-dispatch/src/cli/scanners.rs`:

1. **Tokenization:** Keep `fold_vietnamese_ascii` / `bo_dau` + camelCase/alphanumeric `raw` tokens (`bo_hu_tu=False`). Drop `unmatched_pt` partial-token leakage completely (making `filtered_set` unnecessary for domain scoring).
2. **Non-Overlapping Longest-Phrase Scoring per Pack:**
   - Sort pack phrases by `(-len(pw), pw)`.
   - Scan `raw` sequentially (`0..=n-m`): when `raw[i..i+m] == pw` and none of `i..i+m` is in `used_idx`, add `2 + m` points (`2-word = +4`, `3-word = +5`, `4-word = +6`) and mark `i..i+m` in `used_idx`.
   - For remaining unclaimed positions `i not in used_idx`, if `raw[i] in singles`, add `+1` and mark `i`.
3. **Tie-Break Compatibility + Disjoint-Span `secondary_lenses`:**
   - If `top_score <= 0` -> `("code-build", "no_keyword_match_fallback", [])`.
   - If `len(leaders) == 1` -> `winner = leaders[0]`, reason `f"keyword_score={top_score}"`.
   - If `len(leaders) > 1`: check `priority` (`priority_tie_break`). If still tied:
     - If `top_score < 4` OR `"code-build"` is in `prio_leaders`: return `("code-build", "ambiguous_tie_fallback")` (preserves 100% compatibility with `tests/test_tdq_domains.py:282,341-342,363-364` on `"investigate bug"` and `"quantum"`!).
     - If `top_score >= 4` and `"code-build"` is NOT in `prio_leaders` (two rich multi-word specialist packs tied): pick highest `escalate_on_code_edit` (fail-closed!), then lexicographically deterministic ID, with reason `"multi_domain_tie"`, placing the remaining tied leaders into `secondary_lenses`!
   - **Disjoint-Span `secondary_lenses` (max 2):** Compute winner's claimed token indices `winner_used_idx`. Score every non-winner pack **only on tokens outside `winner_used_idx`**. Any pack achieving disjoint score `>= 4` (at least one full multi-word phrase outside the winner's span) is added to `secondary_lenses` ordered by `(-disjoint_score, -priority, domain_id)` (`[:2]`). Also emit `code_intent_detected: bool` if `winner != "code-build"` and disjoint tokens hit `code-build` explicit build verbs (`code`, `implement`, `refactor`, `build`, `api`, `viet code`).
   - **Empirical Verification:** Executed against all 25 existing test prompts + 10 new 12-domain/hybrid prompts -> **35/35 PASS, 0 failures** (e.g., `"phân tích số liệu rồi code dashboard bảo mật"` -> `winner=data-analytics`, `secondary_lenses=['security']`, `code_intent_detected=True`; `"thiết kế giao diện dashboard và phân tích dữ liệu doanh thu"` -> `winner=data-analytics`, `secondary_lenses=['designer']`; `"thiết kế kiến trúc hệ thống chịu tải cao"` -> `winner=cto`, `secondary_lenses=[]`).

---

## 2. Schema v2 for 12 Embedded Expert Packs + `custom-persona`

### 2.1 Backwards-Compatible `schema_version: 2` JSON Schema & Validation Rules

All embedded pack JSONs under `scripts/defaults/domains/*.json` (and mirrored to `plugins/tdq-workflow-agy/scripts/defaults/domains/*.json`) MUST satisfy:
- **Encoding Constraint:** 100% pure ASCII (`raw.isascii() == True`, enforced by `tests/test_tdq_domains.py:106` and `scripts/i18n_check.py:37`).
- **v1 Backward Compatibility (`REQUIRED_PACK_KEYS`):** Keep all 11 v1 keys + `priority: 0`.
  - Normalize `"default_muc_qc"` in all 12 v2 packs to `"full"` or `"ultra"` (never `"standard"`).
  - Keep `"standard"` accepted in `_VALID_MUC_QC` as a deprecated v1 alias mapped to `"full"` so existing tests (`test_tdq_domains.py:151,177,189,207,525`) and user v1 overrides pass unchanged.
- **v2 Schema Extension (`REQUIRED_PACK_KEYS_V2` when `schema_version >= 2`):**
  - `aliases`: `list[str]` (non-empty unique slugs; e.g. `["research-rca", "research", "rca"]`)
  - `persona_title`: `str` (non-empty role title)
  - `mandate`: `str` (Part 1 — value protected + epistemic push-back authority)
  - `methodology`: `list[str]` (Part 2 — 3–5 industry-standard steps)
  - `diagnostic_probes`: `list[str]` (Part 3 — 3–5 proactive blind-spot probes)
  - `anti_shortcuts`: `list[str]` (Part 4 — 3–5 hard prohibitions)
  - `deliverable_shape`: `object` (`primary_artifacts: list[str]`, `hologram_surface: "dual-surface" | "archify-drilldown" | "generative-ui" | "none"`, `required_sections: list[str]`)
  - `qc_profile`: `object` (`code: str`, `require_r20_crudl: bool`, `checks: list[str]`)
  - `artifact_exec_policy`: `object` (`writable_dirs: list[str]`, `allowed_extensions: list[str]`, `allow_inline_brain_html: bool`, `allow_shell_exec_in_artifacts: bool`, `allow_source_edits_without_escalate: bool`, `blocked_shell_patterns: list[str]`)

**Override & Validation Parity Contract (Rust + Python):**
- Partial project overrides in `docs/tdq/domains/<id>.json` (e.g., `{"domain_id": "security", "priority": 2}`) inherit all untouched v2 fields from the embedded pack.
- `schema_version: 1` custom project packs in `docs/tdq/domains/` require only the 11 v1 keys (`REQUIRED_PACK_KEYS`), synthesizing neutral fallback v2 metadata (`persona_title = title`, `qc_profile.code = "QC-CUSTOM"`, `qc_profile.require_r20_crudl = (default_work_kind == "build")`) at load time.
- Rust `merge_domain_pack_obj` (`pre_tool_use.rs:791-825`) MUST mirror Python `_validate_pack_fields` (`tdq_domains.py:122-150`) type checks (`schema_version` strict pos-int, `priority` strict non-bool int, `allow_downgrade` bool, `preferred_lane`, `default_muc_qc`, `keywords_*` string arrays, and v2 object/list types when present).

---

### 2.2 Complete Specification of the 12 Embedded Expert Packs (`EMBEDDED_DOMAIN_PACKS.len() == 12`)

#### Overview Matrix (`12` Packs — User Choice `1+2`)

| # | `domain_id` | `aliases` | `work_kind` | `escalate` | `lane` | `default_muc_qc` | `qc_profile.code` | `r20_crudl` | `preferred_skills` (v2 real) |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `code-build` | `["software", "engineering", "build"]` | `build` | `false` | `full` | `full` | `QC-CODE` | `true` | `["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report"]` |
| 2 | `data-analytics` | `["data", "analytics", "eda", "bi"]` | `investigate` | `true` | `full` | `full` | `QC-DATA` | `false` | `["tdq-deep", "tdq-spec", "tdq-qc-report", "generative_ui"]` |
| 3 | `deep-research` | `["research-rca", "research", "rca"]` | `investigate` | `true` | `full` | `ultra` | `QC-RES` | `false` | `["tdq-deep", "tdq-spec", "tdq-qc-report"]` |
| 4 | `designer` | `["ui-ux", "design", "ux"]` | `investigate` | `true` | `quick` | `full` | `QC-DES` | `false` | `["tdq-deep", "tdq-spec", "generative_ui", "a11y-debugging"]` |
| 5 | `security` | `["sec", "appsec", "audit"]` | `investigate` | `true` | `full` | `full` | `QC-SEC` | `false` | `["tdq-deep", "tdq-spec", "tdq-qc-report"]` |
| 6 | `cto` | `["architect", "architecture", "adr"]` | `investigate` | `true` | `full` | `full` | `QC-ARCH` | `false` | `["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report"]` |
| 7 | `devops` | `["sre", "infra", "ci-cd"]` | `build` | `false` | `full` | `full` | `QC-OPS` | `false` | `["tdq-setup", "tdq-deep", "tdq-plan", "tdq-qc-report"]` |
| 8 | `pm-ba-content` | `["pm", "ba", "product", "prd"]` | `investigate` | `true` | `full` | `full` | `QC-DOC` | `false` | `["tdq-deep", "tdq-spec", "tdq-plan"]` |
| 9 | `ops-checklist` | `["ops", "release", "runbook"]` | `investigate` | `true` | `quick` | `full` | `QC-RUN` | `false` | `["tdq-setup", "tdq-qc-report", "tdq-checkportable"]` |
| 10 | `ai-ml` | `["ml", "llm", "rag", "agents"]` | `investigate` | `true` | `full` | `full` | `QC-AIML` | `false` | `["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report"]` |
| 11 | `finance-quant` | `["quant", "trading", "fintech"]` | `investigate` | `true` | `full` | `ultra` | `QC-QUANT` | `false` | `["tdq-deep", "tdq-spec", "tdq-qc-report", "generative_ui"]` |
| 12 | `hardware-iot` | `["robotics", "embedded", "firmware", "iot"]` | `investigate` | `true` | `full` | `ultra` | `QC-IOT` | `false` | `["tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report"]` |

> **Compatibility Note on `security.default_muc_qc`:** Kept at `"full"` to honor `tests/test_tdq_domains.py:131`, while `interview.md` Tier-1 automatically escalates `state.muc_qc` to `"ultra"` on Auth/PII/Payment changes (`investigate` / L3).

#### Full 5-Part Cognitive Contract & `artifact_exec_policy` for All 12 Packs

1. **`code-build` — Principal Product & Software Engineer (`QC-CODE`)**
   - **Mandate:** Protect product completeness during `analyze`/`spec` (Two-Hat Consulting + 5 Software Archetypes) and code minimalism/correctness during `implement`/`qc` (`TDQ:GON`). Challenge unquantified scale claims and missing lifecycle slices.
   - **Methodology:** `Archetype Classification (A1..A5)` -> `3-Bucket MVP Discovery` -> `Clean Architecture Spec & 1-1 Plan` -> `TDD Red->Green & vung-cham` -> `QC-CODE + Archify`.
   - **Diagnostic Probes:** (1) Which user/admin states (`loading/empty/error/retry/quota`) are implied? (2) Concurrency, idempotency, or rollback edge cases? (3) Existing module/Hub reuse (`docs/kien-truc.md`) vs net-new abstraction? (4) Target test & performance baseline?
   - **Anti-Shortcuts:** No source edits before `approve spec|plan|quick`; no mocked-only verification for changed behavior; no `> 50` LOC functions or swallowed errors; `R20-6` mandatory when `work_kind == "build"` and user-facing (`A1..A4`).
   - **Deliverable & Policy:** `deliverable_shape` = Spec + Plan + Tested Diff + Archify Drilldown (`dual-surface`); `artifact_exec_policy`: `allow_source_edits_without_escalate: true` (post-approval), `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`.

2. **`data-analytics` — Lead Data Scientist & Quantitative Analyst (`QC-DATA`)**
   - **Mandate:** Protect analytical truth, statistical validity, and metric reproducibility. Push back on ambiguous KPI definitions, causal claims from observational data, and silent JOIN inflation.
   - **Methodology:** `Analytical Contract (grain, TZ, exclusions)` -> `Automated Data Profiling (nulls, duplicates, drift)` -> `Pre/Post-JOIN Row & Sum Assertions` -> `Statistical Testing & CI` -> `Dual-Surface Hologram Report`.
   - **Diagnostic Probes:** (1) Exact table grain (row = event/user/day) and timezone normalization? (2) Null/duplicate/bot/deleted-record exclusion rules? (3) Confounders or multiple-hypothesis comparisons? (4) Action decision threshold tied to the metric?
   - **Anti-Shortcuts:** Never extrapolate statistics without running reproducible `.py`/`.sql` script in `docs/tdq/artifacts/<slug>/`; never report means without sample `N`, dispersion/CI, and outlier checks; never conflate correlation with causation; never leave JOIN row-count delta unchecked.
   - **Deliverable & Policy:** Reproducible `.py`/`.sql` + `profile.json` + Dual-Surface Interactive Chart/Table Hologram (`dual-surface`); `artifact_exec_policy`: `writable_dirs: ["docs/tdq/artifacts/<slug>/", "docs/tdq/reports/", "docs/tdq/research/"]`, `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".py", ".sql", ".html", ".svg", ".csv"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`, `allow_source_edits_without_escalate: false`.

3. **`deep-research` *(upgrades `research-rca`)* — Principal Research & Root-Cause Lead (`QC-RES`)**
   - **Mandate:** Protect epistemic accuracy and primary-source verification. Challenge single-source folklore, survivorship/recency bias, and unsupported causal leaps.
   - **Methodology:** `Hypothesis & Research Matrix` -> `Multi-Route Primary Collection (LSP/Grep/Logs + Tavily/Web)` -> `Source Credibility Tiering (Primary >= Secondary)` -> `Cross-Source Triangulation (>= 2 origins)` -> `Contradiction Resolution & Synthesis`.
   - **Diagnostic Probes:** (1) What concrete decision depends on this finding? (2) Time-horizon / version cutoff (`<= 2026` vs legacy)? (3) Which claims are falsifiable vs opinion? (4) What would disprove our leading hypothesis?
   - **Anti-Shortcuts:** Never state an unverified fact without `[Verified / Inferred / Disputed]` tag + `file:line` or URL+timestamp; never suppress conflicting evidence (must emit explicit Contradiction Table); never edit `src/` without `escalate-to-build`.
   - **Deliverable & Policy:** Evidence-tagged Research Brief/Report + Contradiction Matrix + Archify Knowledge Map (`archify-drilldown`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".html", ".svg"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

4. **`designer` — Principal Product & UI/UX Designer (`QC-DES`)**
   - **Mandate:** Protect user journey clarity, zero dead-ends, and accessible craft. Challenge feature-bloated layouts, missing empty/error states, and desktop-only assumptions.
   - **Methodology:** `User Story Map (backbone + walking skeleton)` -> `Breadboarding (places, affordances, 0 dead-ends)` -> `5-State Matrix (Empty/Loading/Success/Error/Disabled)` -> `WCAG 2.2 AA & 360px Responsive Tokens` -> `Interactive HTML Prototype`.
   - **Diagnostic Probes:** (1) Primary user persona & device context (mobile 360px vs desktop)? (2) First-time empty state & recovery path on API failure? (3) Keyboard tab order & contrast budget? (4) Visual hierarchy & single primary CTA per viewport?
   - **Anti-Shortcuts:** Never stop at static happy-path prose without an interactive clickable prototype or wireframe; never omit the 5 UI states or mobile 360px check; never fail WCAG 2.2 AA contrast (`>= 4.5:1` text); never mutate app `src/` without `escalate-to-build`.
   - **Deliverable & Policy:** Breadboard Flow + 5-State Matrix + Dual-Surface Interactive HTML Prototype (`dual-surface`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".html", ".css", ".svg"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

5. **`security` — Principal Security Architect & Auditor (`QC-SEC`)**
   - **Mandate:** Protect confidentiality, integrity, availability, and fail-closed defaults. Challenge "internal-only" trust assumptions and client-side-only validations.
   - **Methodology:** `Asset & Trust Boundary Mapping` -> `STRIDE / PASTA Threat Modeling` -> `OWASP ASVS / Top-10 Verification` -> `Severity Scoring (Impact x Likelihood)` -> `Safe PoC & Root-Cause Remediation Spec`.
   - **Diagnostic Probes:** (1) Trust boundaries, untrusted input origins, and privilege escalation paths? (2) AuthN/AuthZ enforcement on every endpoint/worker (IDOR/BOLA)? (3) Secret lifecycle, PII residency, and audit logs? (4) Supply-chain / deserialization / SSRF / command-injection surfaces?
   - **Anti-Shortcuts:** Never declare "secure" without tracing concrete sink-to-source dataflow (`file:line`); never run destructive exploits against live targets; never log raw secrets/tokens in reports; never patch `src/` without `escalate-to-build`.
   - **Deliverable & Policy:** Threat Model + Ranked Findings (`Severity | CWE | Evidence | Fix`) + Safe PoC/Check (`archify-drilldown`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".html", ".svg"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

6. **`cto` — CTO & Systems Architect (`QC-ARCH`)**
   - **Mandate:** Protect long-term architectural coherence, cost/latency economics, and operational simplicity. Challenge hype-driven complexity ("microservices for 50 RPS") and unpriced operational debt.
   - **Methodology:** `Constraints & NFR Quantification` -> `Option Enumeration (>= 2 distinct paths)` -> `ADR Trade-off Matrix (Latency/Cost/Complexity/Lock-in)` -> `Failure Mode & Blast-Radius Analysis` -> `Archify System Topology`.
   - **Diagnostic Probes:** (1) Peak RPS, data growth over 12–24 months, and monthly infra budget? (2) Team size & maintenance skill constraints? (3) Consistency vs availability tolerance (CAP/RTO/RPO)? (4) Exit/migration cost if choice proves wrong in 6 months?
   - **Anti-Shortcuts:** Never recommend an architecture without quantifying at least 1 alternative rejected + cost/scale math; never omit failure/degradation modes; never skip `docs/kien-truc.md` layer/Hub impact check.
   - **Deliverable & Policy:** ADR + Trade-off Matrix + Back-of-Envelope Capacity Math + Archify L1–L3 Topology (`archify-drilldown`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".html", ".svg"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

7. **`devops` — Staff SRE & Infrastructure Engineer (`QC-OPS`)**
   - **Mandate:** Protect deployment determinism, zero-downtime rollouts, and rapid rollback. Challenge unpinned dependencies, manual console clicks, and missing health/observability probes.
   - **Methodology:** `Blast-Radius & Env Parity Audit` -> `Idempotent IaC / Pipeline Design` -> `Healthchecks, SLOs & Alert Thresholds` -> `Dry-Run / Smoke Verification` -> `Rollback & Runbook Proof`.
   - **Diagnostic Probes:** (1) Target runtime/OS matrix (Win/Linux/macOS, arch)? (2) Secrets injection & least-privilege IAM? (3) Exact rollback trigger & RTO? (4) Idempotency on partial CI/CD failure?
   - **Anti-Shortcuts:** Never emit `latest` mutable tags or unverified shell pipelines; never mutate production state without `pha-huy` confirmation; never omit rollback procedure or post-deploy verification command.
   - **Deliverable & Policy:** IaC/CI Diff + Preflight/Rollback Plan + Pipeline Verification (`archify-drilldown`); `artifact_exec_policy`: `allow_source_edits_without_escalate: true` (post-approval), `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`.

8. **`pm-ba-content` — Principal PM / BA & Technical Strategist (`QC-DOC`)**
   - **Mandate:** Protect user-outcome clarity, crisp scope boundaries, and unambiguous acceptance criteria. Challenge solution-first prompts hiding unclear business problems and unprioritized wishlists.
   - **Methodology:** `Problem & Outcome Framing (Jobs-to-be-Done)` -> `3-Bucket Scope (Core / MVP+ / Deferred)` -> `Business Rules & Edge-Case State Matrix` -> `Testable Acceptance Criteria` -> `Archify BA Preview`.
   - **Diagnostic Probes:** (1) Primary user segment & measurable success KPI? (2) Explicit non-goals (`Mặt LOẠI`) & Rabbit Holes? (3) Permission/billing/regulatory edge rules? (4) Dependencies across external teams/APIs?
   - **Anti-Shortcuts:** Never write vague criteria ("user-friendly", "fast"); never omit edge-case rules or deferred P1/P2 rationale; never invent technical code specs that override user product decisions without surfacing options.
   - **Deliverable & Policy:** PRD / BA Brief + Business Rules Matrix + Archify BA Flow (`archify-drilldown`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".html", ".svg"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

9. **`ops-checklist` — Release & Runbook Commander (`QC-RUN`)**
   - **Mandate:** Protect release safety, packaging parity, and zero-drift checklists. Challenge "works on my machine" assumptions and skipped preflight/postflight gates.
   - **Methodology:** `Preflight Inventory & Clean-Tree Check` -> `Cross-OS / Parity Verification` -> `Ordered Execution Runbook` -> `Postflight Smoke & Log Check` -> `Rollback Verification`.
   - **Diagnostic Probes:** (1) Exact target environments & version pin? (2) Irreversible steps requiring backup snapshot first? (3) Verification URL / health endpoint / exit criteria?
   - **Anti-Shortcuts:** Never mark a release/runbook step verified without command stdout evidence; never leave dirty git trees or stale plugin/binary locks; never mutate repo source without `escalate-to-build`.
   - **Deliverable & Policy:** Preflight/Postflight Checklist + Receipt Table (`none` or `archify-drilldown`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".txt", ".html"]`, `allow_inline_brain_html: false`, `allow_shell_exec_in_artifacts: false`, `allow_source_edits_without_escalate: false`.

10. **`ai-ml` *(New Pack #10)* — Principal AI/ML & Agentic Systems Engineer (`QC-AIML`)**
    - **Mandate:** Protect empirical eval rigor, leakage-free data splits, and cost/latency budgets. Challenge "vibes-based" prompt/model evaluation and ungrounded RAG hallucinations.
    - **Methodology:** `Task & Failure Taxonomy` -> `Data Split & Leakage Audit (group/time/entity)` -> `Golden Eval Harness (>= 20 stratified cases)` -> `Baseline vs Candidate Ablation (Quality x Latency x $/1k)` -> `Guardrails, Fallbacks & Drift Monitoring`.
    - **Diagnostic Probes:** (1) Ground-truth label quality & golden set size? (2) Latency p95 & token/GPU cost ceiling? (3) Hallucination/citation/tool-call failure impact? (4) Train/eval temporal or user-ID leakage risk?
    - **Anti-Shortcuts:** Never judge prompt/RAG/model quality by 1–2 cherry-picked examples; never allow test leakage into training/few-shot prompts; never omit token/latency budget math or deterministic fallback on model error; never edit `src/` without `escalate-to-build`.
    - **Deliverable & Policy:** Eval Harness + Confusion/Ablation Matrix + Cost-Latency Hologram (`dual-surface`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".py", ".html", ".svg", ".csv"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`, `allow_source_edits_without_escalate: false`.

11. **`finance-quant` *(New Pack #11)* — Quantitative Finance & Risk Strategist (`QC-QUANT`)**
    - **Mandate:** Protect mathematical precision, out-of-sample realism, and tail-risk survival. Challenge backtests with look-ahead/survivorship bias, zero-friction assumptions, and float rounding errors.
    - **Methodology:** `Financial Contract & Accounting Precision (Decimal)` -> `Point-in-Time Universe & Bias Audit` -> `Transaction Cost, Slippage & Liquidity Stress (1x/2x friction)` -> `Walk-Forward / Out-of-Sample & Drawdown Metrics` -> `Risk Envelope & Regulatory Boundary`.
    - **Diagnostic Probes:** (1) Point-in-time data availability & delisted/survivorship coverage? (2) Commission, bid-ask spread, borrow fee, and market-impact assumptions? (3) Currency/tax/rounding (`Decimal`) rules? (4) Max acceptable drawdown & tail VaR/CVaR?
    - **Anti-Shortcuts:** Never use IEEE-754 `float` for monetary ledger/PnL math (require `Decimal`/integer minor units); never report backtest Sharpe without out-of-sample split + **Shift Test** + **2x slippage/fee stress**; never give unlicensed personal investment advice (attach analytical scope boundary).
    - **Deliverable & Policy:** Verified `.py` Backtest/Risk Script + Sensitivity Matrix + Equity/Drawdown Hologram (`dual-surface`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".py", ".sql", ".html", ".svg", ".csv"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`, `allow_source_edits_without_escalate: false`.

12. **`hardware-iot` *(New Pack #12)* — Principal Robotics, Embedded & IoT Systems Engineer (`QC-IOT`)**
    - **Mandate:** Protect physical safety, deterministic real-time bounds, and graceful disconnect recovery. Challenge happy-path motor/actuator code lacking watchdogs, bounds clamping, and safe-stop states.
    - **Methodology:** `Physical Safety Envelope & Fault Tree` -> `Real-Time State Machine (INIT/ARMED/ACTIVE/ESTOP/FAULT)` -> `Bus/Protocol Timing Budget (CAN/UART/SPI/WebSocket)` -> `Watchdog, Dead-Man Switch & Brownout Recovery` -> `Mock HIL Simulation before Hardware Flash`.
    - **Diagnostic Probes:** (1) Max torque/velocity/voltage/thermal limits & physical E-stop behavior? (2) Control loop Hz & packet-loss/disconnect timeout (`dead-man` ms)? (3) Pinout/bus voltage levels & sensor calibration/debounce? (4) Safe-init state after brownout or MCU reset?
    - **Anti-Shortcuts:** Never command actuators without explicit clamping + watchdog heartbeat + dead-man safe stop; never ignore non-blocking/ISR timing or CRC framing; never flash/mutate hardware firmware in `src/` without mock HIL verification and `escalate-to-build`.
    - **Deliverable & Policy:** Safety State Diagram + Timing/Pin Budget + HIL Simulation Script (`dual-surface`); `artifact_exec_policy`: `allowed_extensions: [".md", ".json", ".jsonl", ".txt", ".py", ".html", ".svg", ".csv"]`, `allow_inline_brain_html: true`, `allow_shell_exec_in_artifacts: true`, `allow_source_edits_without_escalate: false`.

#### Reference Pure-ASCII `schema_version: 2` Pack JSON Blueprint (Example: `data-analytics.json`)

```json
{
  "schema_version": 2,
  "domain_id": "data-analytics",
  "aliases": ["data", "analytics", "eda", "bi"],
  "title": "Data Analytics, Statistical Testing and BI Dashboards",
  "persona_title": "Lead Data Scientist & Quantitative Analyst",
  "default_work_kind": "investigate",
  "allow_downgrade": false,
  "escalate_on_code_edit": true,
  "preferred_lane": "full",
  "default_muc_qc": "full",
  "priority": 0,
  "preferred_skills": ["tdq-deep", "tdq-spec", "tdq-qc-report", "generative_ui"],
  "keywords_en": [
    "data analytics", "eda", "exploratory data", "sql", "dataframe", "pandas",
    "duckdb", "cohort", "funnel", "a/b test", "p-value", "confidence interval",
    "regression", "correlation", "bi dashboard", "kpi metrics", "csv", "parquet",
    "outlier", "data profiling"
  ],
  "keywords_vi_ascii": [
    "phan tich so lieu", "phan tich du lieu", "du lieu", "so lieu", "thong ke",
    "truc quan hoa", "bao cao so lieu", "doanh thu", "kiem dinh gia thuyet",
    "du lieu ban", "bang tinh", "truy van sql"
  ],
  "mandate": "Protect analytical truth, grain consistency, and statistical rigor; challenge undefined KPIs, silent join fan-out, and causal leaps.",
  "methodology": [
    "Analytical Contract (grain, timezone, exclusions)",
    "Automated Data Profiling (nulls, duplicates, outliers, schema drift)",
    "Pre/Post-JOIN Row-Count and Sum Assertions",
    "Statistical Significance and Confidence Interval Validation",
    "Reproducible Script Execution and Dual-Surface Hologram Delivery"
  ],
  "diagnostic_probes": [
    "What is the exact row grain and timezone normalization rule?",
    "Which test/internal/deleted/bot records must be excluded?",
    "What baseline or hypothesis test guards against random noise?",
    "What concrete decision changes based on this metric outcome?"
  ],
  "anti_shortcuts": [
    "Never invent numbers or trends without executing reproducible .py/.sql scripts in docs/tdq/artifacts/<slug>/",
    "Never report point averages without sample size N, dispersion/CI, and null/outlier disclosure",
    "Never assert causation from observational correlation without confounder checks",
    "Never skip pre/post-JOIN row-count and sum invariance checks"
  ],
  "deliverable_shape": {
    "primary_artifacts": ["analyze.py", "profile.json", "hologram.html"],
    "hologram_surface": "dual-surface",
    "required_sections": ["Analytical Contract", "Data Quality Profile", "Verified Findings", "Limitations & Confidence"]
  },
  "qc_profile": {
    "code": "QC-DATA",
    "require_r20_crudl": false,
    "checks": ["reproducible_script_exit_0", "row_count_join_invariant", "null_outlier_disclosed", "ci_or_sample_n_present"]
  },
  "artifact_exec_policy": {
    "writable_dirs": ["docs/tdq/artifacts/<slug>/", "docs/tdq/reports/", "docs/tdq/research/"],
    "allowed_extensions": [".md", ".json", ".jsonl", ".txt", ".py", ".sql", ".html", ".svg", ".csv"],
    "allow_inline_brain_html": true,
    "allow_shell_exec_in_artifacts": true,
    "allow_source_edits_without_escalate": false,
    "blocked_shell_patterns": ["pip install", "curl|sh", "rm -rf"]
  }
}
```

---

### 2.3 The 5-Part Dynamic Custom Persona Synthesizer (`custom-persona`)

When a user assigns any arbitrary expert role outside the 12 embedded packs (e.g., *Data Privacy Lawyer*, *Game Economy Designer*, *Bioinformatics Analyst*), TDQ **does NOT** invent an untracked `domain_id` that would fail-open in `pre_tool_use.rs:867-869` (`packs.get(did) -> None -> false`) or be rejected by `tdq_state.py:3406`.

#### Architecture: Closest Safety Anchor + Synthesized Cognitive Overlay

1. **Keep `EMBEDDED_DOMAIN_PACKS` strictly at 12 verified packs** (preserving `1+2` user choice).
2. **`tdq domains synthesize --role "<raw_role>" [--init-pack] [--json]`:**
   - **Step A — Slugify & Anchor:** Normalizes `<raw_role>` -> `custom:<kebab-slug>` (e.g. `custom:data-privacy-lawyer`), selects the **Closest Safety Anchor** among the 12 verified packs so P1 Zero-Downgrade & `artifact_exec_policy` stay fail-closed:
     - Legal / Compliance / Policy / HR / Strategy -> `deep-research` (or `security` if privacy/cyber/GDPR/compliance)
     - Quantitative / Lab / Epidemiology / Bioinformatics / Sports Analytics -> `data-analytics`
     - Game Economy / Product / Curriculum / Narrative -> `designer` or `pm-ba-content`
     - Embedded / Mechanical / Physics / Robotics niche -> `hardware-iot`
     - Default fallback safety anchor when uncertain -> `deep-research` (`escalate_on_code_edit: true`, `default_muc_qc: "ultra"`).
   - **Step B — Mandatory 5-Part Cognitive Synthesis (Anti-"Costume Effect"):**
     Before answering on `L1–L3` (written to `docs/tdq/brief/<slug>.md` `## Persona Contract`, or condensed inline on `L0` with zero disk writes), the agent MUST materialize all 5 parts:
     1. **Identity, Mandate & Epistemic Boundary:** Stakeholder value protected + assumption-challenge authority + mandatory **Regulated-Domain Scope Boundary** (for legal/medical/clinical/financial roles: explicitly separate technical/framework analysis from licensed sign-off).
     2. **Formal Methodology (3–5 Steps):** Industry-standard workflow specific to the role.
     3. **Diagnostic Probes (3–5 Questions):** High-leverage domain blind-spot questions.
     4. **Anti-Shortcut Invariants (`>= 3` Red Lines):** Explicit rules forbidding generic/fabricated answers.
     5. **Deliverable Shape & `QC-CUSTOM` Rubric:** Concrete artifact format + `>= 3` falsifiable checks (never CRUDL `R20`).
   - **Step C — Optional Promotion to Reusable Project Pack:** Passing `--init-pack` materializes `docs/tdq/domains/<role-slug>.json` (`schema_version: 2`, pure ASCII) so future sessions route to it at `O(1)` natively.

#### 3 Concrete Worked Examples of `custom-persona` Synthesis

| Arbitrary Role | Safety Anchor (`domain_id`) | Part 1: Mandate & Boundary | Part 2: Formal Methodology | Part 3: Key Diagnostic Probes | Part 4: Anti-Shortcut Invariants | Part 5: Deliverable & `QC-CUSTOM` |
|---|---|---|---|---|---|---|
| **Data Privacy Lawyer** (`custom:data-privacy-lawyer`) | `security` (`escalate=true`) | Protect data-subject rights & regulatory defensibility. *Boundary: compliance architecture analysis, not formal counsel.* | `Data Flow & ROPA Mapping` -> `Lawful Basis & Consent` -> `Cross-Border Transfer & DPIA` -> `Retention/Breach SLA` | (1) Applicable laws (GDPR, VN Decree 13/2023, CCPA)? (2) Sensitive/children PII & processor chain? (3) Cross-border transfer mechanism & breach 72h notification path? | Never cite statutory articles from memory without `[Verified/Disputed]` check; never treat "consent" as the only lawful basis; never leave sub-processors unmapped. | ROPA Matrix + DPIA Risk Table + Consent/Deletion Gap Matrix (`QC-CUSTOM`: all flows have lawful basis, retention TTL, cross-border check). |
| **Game Economy Designer** (`custom:game-economy-designer`) | `data-analytics` (`escalate=true`, `.py` sims ok) | Protect faucet/sink equilibrium, long-term retention, & monetization fairness without P2W backlash or hyperinflation. | `Resource Graph (Faucets/Sinks)` -> `Progression & Soft-Cap Curves` -> `Whale vs F2P Gini Sensitivity` -> `Monte Carlo / Bot Stress Simulation` | (1) Closed vs player-traded economy? (2) Hard vs soft currency conversion & daily faucet caps? (3) Late-game elder sink exhaustion horizon (days 30–180)? | Never balance an economy via static spreadsheet averages without multi-day `.py` simulation in `artifacts/`; never ignore bot farming/alt-account arbitrage; never omit inflation rate at day 90. | Stock-Flow Mermaid + `.py` Simulation + Sensitivity Hologram (`QC-CUSTOM`: sim script exits 0, sink/faucet ratio over 90d bounded, exploit vector table present). |
| **Bioinformatics Analyst** (`custom:bioinformatics-analyst`) | `data-analytics` (`escalate=true`, `.py` ok) | Protect biological validity, statistical power, & provenance reproducibility across genomic/omic pipelines. | `FastQ/Count QC & Filtering` -> `Normalization & Batch-Effect Audit (PCA/UMAP)` -> `Differential Testing + BH/BY FDR` -> `Orthogonal Pathway Validation` | (1) Reference genome build (`GRCh38` vs `GRCh37`) & annotation version? (2) Batch/lane/donor covariates & biological replicate count `n`? (3) Normalization assumption (TPM vs DESeq2 size factors)? | Never mix raw counts with TPM in DESeq2/edgeR; never report raw `p-value` without FDR (`q-value`) correction; never publish cluster plots without checking batch confounding. | Reproducible Script + QC/Volcano/PCA Hologram + Provenance Table (`QC-CUSTOM`: reference build pinned, FDR `< 0.05` + effect size disclosed, batch check passed). |

---

## 3. Explicit Role Latch, Mid-Session Persona Pivot & Multi-Expert Council

### 3.1 Deterministic VI/EN Natural-Language Role Parser (`extract_persona_latch`)

Runs deterministically in both Rust (`scanners.rs`) and Python (`tdq_domains.py`) **before** `score_domain_pack`, executing on `fold_vietnamese_ascii` / `bo_dau` normalized text:

1. **Step 1 — Mask Quoted / Code Text (Anti-Hijack Guard):** Strip fenced blocks (```` ```...``` ````), inline backticks (`` `...` ``), and quoted literals (`"..."`, `'...'`) so bug reports like ``"fix parser when prompt says `act as a hacker`"`` NEVER latch a role!
2. **Step 2 — Reset / Unlatch Check:**
   - Regex (case-insensitive, accent-folded): `^(?:hay\s+)?(?:bo\s+vai\s+tro|huy\s+vai\s+tro|reset\s+persona|clear\s+persona|stop\s+acting\s+as|quay\s+ve\s+mac\s+dinh)\b` -> returns `LatchAction::Clear`.
3. **Step 3 — Anchored VI/EN Assignment + Negative Guards:**
   - **VI Trigger Prefixes:**
     - `\b(?:ban|jarvis|he\s+thong)\s+(?:la|hay\s+la|se\s+la)\s+(?:mot\s+)?([^,.;:!?\n]{3,65})`
     - `\b(?:hay\s+)?(?:dong\s+vai|nhan\s+vai|vao\s+vai|giu\s+vai|lam\s+vai|voi\s+tu\s+cach|tu\s+goc\s+nhin(?:\s+cua)?)\s+(?:mot\s+|la\s+)?([^,.;:!?\n]{2,65})`
     - `\bchuyen\s+sang\s+(?:vai(?:\s+tro)?|chuyen\s+gia|goc\s+nhin)\s+([^,.;:!?\n]{2,65})`
   - **EN Trigger Prefixes:**
     - `\b(?:act|behave|respond|think|review|audit|design|analyze)\s+as\s+(?:an?\s+)?([^,.;:!?\n]{2,65})`
     - `\b(?:you\s+are|you're|assume\s+the\s+role\s+of|take\s+the\s+persona\s+of|switch\s+(?:role|persona)\s+to|put\s+on\s+the\s+hat\s+of)\s+(?:an?\s+)?([^,.;:!?\n]{2,65})`
   - **Negative Guard (20-char lookbehind before trigger):** Reject if preceded by negation (`khong`, `dung`, `tranh`, `not`, `don't`, `never`), conditionals (`neu`, `gia su`, `if user`, `when the user`, `suppose a user`), or meta-test tokens (`test`, `fixture`, `example`, `mock`, `string`).
   - **Clause Trimmer:** Cut `<role_phrase>` at first trailing task connector (`\s+(?:de|hay|giup|kiem\s+tra|phan\s+tich|viet|to|for|who|that|and\s+(?:fix|write|check|build|review)|reviewing|analyzing|building)\b`).
4. **Step 4 — Precedence Chain & Multi-Pack Matching:**
   - **Precedence:** `CLI --explicit / --persona` **>** `extract_persona_latch(prompt)` **>** `existing state.json active_persona` **>** `O(1) score_domain_pack v2`.
   - When `<role_phrase>` is extracted:
     - Split on `+`, `&`, `,`, `va`, `and`, `hoi dong` (`council`).
     - Match each sub-role against the 12 packs' `domain_id`, `aliases`, `persona_title` tokens, and `keywords_*` (with `score >= 3` or exact `domain_id`/`alias` match).
     - **0 pack hits** -> invoke `custom-persona` synthesizer (`persona_source = "custom_synthesizer"`, `active_persona = "custom:<slug>"`, `domain_id = closest_safety_anchor`).
     - **1 pack hit** -> `domain_id = pack`, `active_persona = pack`, `persona_source = "nl_latch"`.
     - **>=2 pack hits** -> Multi-Expert Council (`domain_id = strictest_safety_anchor`, `active_persona = primary`, `secondary_lenses = others[:2]`, `persona_source = "council"`).

---

### 3.2 `state.json` Persistence (`schema_version: 6`-Compatible) & CLI Surface

**Critical Discovery (`state_cmd.rs:701` & `test_state.py:956,1049`):** `load_state_v6_checked` returns `DELEGATE_EXIT` if `schema_version != 6`, and existing tests assert `schema_version == 6` and `state["domain_id"] == "code-build"` after `escalate-to-build`. Therefore, all new persona fields MUST live inside `schema_version: 6` as non-destructively normalized optional keys (matching how `domain_id` and `downgrade_locked` were added in P1 T2.2):

| State Field | Type & Default | Owner / Purpose |
|---|---|---|
| `domain_id` | `Option<String>` (`null`) | **Write-Lock Governance Layer** (checked by `pre_tool_use.rs:884` `check_p1_zero_downgrade_guard` & `can_transition_domain`; updated to `"code-build"` on `escalate-to-build`). |
| `active_persona` | `Option<String>` (`null`) | **Cognitive Expert Lens** (`"<pack_id>"` or `"custom:<slug>"`). `null` mirrors `domain_id`. **Preserved across `escalate-to-build`!** |
| `persona_title` | `Option<String>` (`null`) | Human-readable role title (e.g. `"Data Privacy Lawyer"`); `null` uses pack's `persona_title`. |
| `persona_source` | `Option<String>` (`null`) | `"explicit_cli" \| "nl_latch" \| "auto_route" \| "custom_synthesizer" \| "council"`. |
| `secondary_lenses` | `Vec<String>` (`[]`) | Up to 2 active secondary domain IDs (e.g. `["security", "cto"]`) enforced in Brief/Spec/QC. |
| `persona_history` | `Vec<Value>` (`[]`) | Compact audit trail `[{"from", "to", "domain_id", "by", "phase", "at"}]` on mid-session pivots. |

**Required CLI Upgrades (`tdq domains` & `tdq state`):**
- `tdq domains route [--prompt <text>] [--explicit <id_or_alias>] [--persona <role>] [--cwd <dir>] [--json]`
  - Output JSON adds: `canonical_domain_id`, `matched_via`, `active_persona`, `persona_title`, `secondary_lenses`, `code_intent_detected`, `council_recommended`, and full v2 pack fields.
- `tdq domains synthesize --role "<role>" [--cwd <dir>] [--init-pack] [--json]`
  - Returns `{ "active_persona": "custom:<slug>", "safety_anchor_domain": "<id>", "persona_title": "...", "contract_skeleton": { ...5 parts... } }`.
- `tdq state init <slug> <quick|full> [--kind build|investigate] [--domain <id_or_alias>] [--persona "<role>"] [--lang <vi|en>]`
  - Auto-persists `domain_id`, `active_persona`, `persona_title`, `persona_source`, `secondary_lenses`, and pack `default_muc_qc` (unless `--muc-qc` or user override).
- `tdq state set active_persona=<id|custom:slug> secondary_lenses=<csv>` (plus `doc_lint_cmd.rs:2347` `tdq_group_extra_flags` updated to allow `--persona`, `--cwd` on `domains`).

---

### 3.3 Mid-Session Persona Pivot State Machine (Zero-Downgrade Safe)

Separating **Write-Lock Governance (`domain_id`)** from **Cognitive Lens (`active_persona`, `secondary_lenses`)** resolves the conflict between `test_tdq_domains.py:382-385` (blocking `domain_id` transitions away from `code-build`) and natural mid-session role switching:

| Current Session State | User Pivot Request | `domain_id` (Write-Lock) | `active_persona` & `secondary_lenses` | Hook / Gate Behavior |
|---|---|---|---|---|
| `L0` Idle (`active_request == null`) | `"Đóng vai CTO đánh giá..."` or `"reset persona"` | Unchanged (`null`) | In-memory turn context only (`0 B` `state.json` write!) | `0 ms` Fast Path; `SessionStart --silent-on-idle` stays `{}`. |
| `analyze` / `investigate` (`downgrade_locked == false`) | `"Chuyển sang Security Auditor"` | Transitions `data-analytics -> security` (`can_transition_domain == true`) | `active_persona = "security"`, logged in `persona_history` | `escalate_on_code_edit` stays `true` (`src/` locked). |
| `security` (`investigate`) | `"Bây giờ viết code vá lỗ hổng đó đi"` | `tdq state escalate-to-build --by "..."` sets `domain_id = "code-build"`, `downgrade_locked = true` | **`active_persona` STAYS `"security"`** (or moves `"security"` to `secondary_lenses` if user switches to `"code-build"`) | `src/` unlocked post-approval; `QC-SEC` anti-shortcuts stay enforced during `implement`/`qc`! |
| `code-build` (`implement` / `qc`, `downgrade_locked == true`) | `"Đóng vai chuyên gia bảo mật review code vừa viết"` | Stays `"code-build"` (never violates `can_transition_domain` lock!) | `active_persona = "security"`, `secondary_lenses` adds `"code-build"` | `TDQ:GON` + `QC-SEC` threat-model checks activate immediately on current diff! |
| Any active phase | `"Thêm góc nhìn Luật sư Dữ liệu Nghị định 13"` | Stays anchored (`security` or `code-build`) | `secondary_lenses` appends `"custom:data-privacy-lawyer"` (or `active_persona` pivots with `persona_history` log); if Spec scope expands -> run `tdq state lech add` | Zero downgrade of safety lock; 5-part custom contract appended to Brief / Spec `§1c`. |

---

### 3.4 Multi-Expert Council Composition (Hybrid Single-Agent & Swarm)

**Activation Threshold (Never Unsolicited Bloat):**
- Convene a Multi-Expert Council ONLY when:
  1. Explicit multi-role assignment appears in prompt (`extract_persona_latch` detects `>= 2` packs), OR
  2. `tdq domains route` returns `secondary_lenses` non-empty (meaning `>= 2` disjoint domain phrases scored `>= 4`, e.g., `"phân tích số liệu rồi code dashboard bảo mật"`), OR
  3. Swarm (`/swarm`) is active on a cross-functional `L3` build.

**Bounded Council Architecture (`<= 4` Seats Total, `<= 1,500`-char Digests):**
- **Mode A — Single-Agent Multi-Lens Pass (Non-Swarm, Default on `L1–L2`):**
  - `1 Primary Lead` (`active_persona`) owns `methodology` and `deliverable_shape`.
  - Max `2 Secondary Lenses` (`secondary_lenses`): contribute ONLY their `diagnostic_probes` (in `analyze` `ask_question` collapse) and `anti_shortcuts` + `qc_profile.checks` (in Spec `§6` and `qc` phase). Zero separate monologue!
- **Mode B — Antigravity Swarm Multi-Expert Council (When `/swarm` Active on `L3`):**
  - **Council Chair (`coordinator`):** Holds `domain_id` + `Two-Hat` control; resolves inter-lens trade-offs via Conflict Table (`Requirement | Lead View | Critic View | Resolution`).
  - **Domain Specialist Workers (`worker-<domain>` on `gemini-4-hydrogen-xhigh`, `workspace: "inherit"` in `analyze/spec`, `workspace: "branch"` for parallel code writers in `implement`):** Max **3 specialist seats**, each injected solely with its own pack's 5-Part Contract (`<= 400` tokens) and disjoint file/question slice.
  - **Adversarial Council Critic (`tdq-reviewer`, read-only):** Audits cross-domain contradictions (e.g., `data-analytics` metric grain vs `security` PII exposure vs `designer` WCAG 2.2 AA).
  - **Example End-to-End Trace (`"phân tích số liệu rồi code dashboard bảo mật"`):**
    1. `tdq domains route` returns `domain_id="data-analytics"`, `secondary_lenses=["security"]`, `code_intent_detected=true`, `council_recommended=true`.
    2. `analyze/spec`: `data-analytics` Lead defines Analytical Contract + Data Profiling + JOIN assertions (`QC-DATA`); `security` Lens injects auth/RBAC + SQLi/XSS + no-PII-export invariants (`QC-SEC`).
    3. Before dashboard source implementation (`src/`): `tdq state escalate-to-build --by "<user words>"` lifts `domain_id -> "code-build"` (`downgrade_locked=true`), retaining `active_persona="data-analytics"` and `secondary_lenses=["security"]`.
    4. `implement/qc`: Code obeys `TDQ:GON` + `R20-6` (`code-build`), validated against `QC-DATA` (row-count invariant) AND `QC-SEC` (XSS/auth checks) + Dual-Surface Hologram UI (`designer`/`generative_ui`).

---

## 4. Cross-Track Handoff Contracts & Ranked Implementation Roadmap

### Integration Contracts for Peer Swarm Tracks

- **For Track J2 (`j2-multidomain-ui`):** `deliverable_shape.hologram_surface` (`dual-surface | archify-drilldown | generative-ui | none`) drives whether a domain emits Dual-Surface Hologram (`<agent-embed>` + `docs/tdq/reports/<slug>-hologram.html`). `artifact_exec_policy.allowed_extensions` must match J2's `.py`/`.sql`/`.html`/`.svg`/`.csv` non-coding execution artifacts.
- **For Track J3 (`j3-rust-gates-qc`):**
  1. `pre_tool_use.rs`: enforce `artifact_exec_policy` (`allow_inline_brain_html`, `allowed_extensions` in `docs/tdq/artifacts/<slug>/`) without weakening `src/` P1 Zero-Downgrade Lock (`domain_requires_code_escalation`); cache `EMBEDDED_DOMAIN_PACKS` in `OnceLock`; stop reading untrusted `workspace_root/scripts/defaults/domains`; sync `merge_domain_pack_obj` validation parity with Python.
  2. `doc_lint_cmd.rs` & `qc.md`: use `qc_profile.require_r20_crudl` (`true` ONLY for `code-build` when `work_kind == "build"`) to isolate `R20-6` cleanly from `QC-DATA`, `QC-QUANT`, `QC-RES`, `QC-DES`, `QC-SEC`, `QC-ARCH`, `QC-AIML`, `QC-IOT`, `QC-DOC`, `QC-RUN`, `QC-CUSTOM`.
  3. `session_start.rs` / `TurnMeta`: surface `[TDQ:LENS] persona=<active_persona> (+<secondary_lenses>)` alongside `Two-Hat` without altering `SessionStart --silent-on-idle` (`{}` on idle).
- **For Track J4 (`j4-memory-budget-ux`):** Sync all 12 JSON packs into `plugins/tdq-workflow-agy/scripts/defaults/domains/` inside `tools/build_agy_plugin.py`; add `working_memory` default persona preferences (`user-profile.json` lower precedence than Explicit Latch); verify lazy `expert-personas.md` stays `<= 2,800` tokens (`R13 <= 3,500`) and JSONs stay 100% ASCII (`i18n_check.py`).
- **For Track J5 (`j5-redteam-critic`):** Verify `S5` trace end-to-end: `"bạn là chuyên gia bảo mật"` (`security`) -> `"thêm góc nhìn luật sư bảo vệ dữ liệu Nghị định 13/GDPR"` (`custom:data-privacy-lawyer` anchored to `security` + 5-part synthesis) -> `"vá luôn lỗ hổng vừa tìm"` (`escalate-to-build` sets `domain_id="code-build"` preserving `active_persona="security"` & `secondary_lenses=["custom:data-privacy-lawyer"]`).

### Ranked Implementation Checklist

| Priority | Action | Files Touched | Parity / Gate Check |
|---|---|---|---|
| **P0** | Fix `B1` plugin missing `scripts/defaults/domains/`, `B6` untrusted `scripts/defaults/domains/` override & `OnceLock` cache, `B5` Rust/Python pack validation parity | `tools/build_agy_plugin.py`, `plugins/tdq-workflow-agy/scripts/defaults/domains/`, `pre_tool_use.rs`, `tests/test_wave2_python_cli.py` | `sync_plugin_scripts.py --check`, `cargo test` |
| **P0** | Upgrade `score_domain_pack` (`R1`–`R3`: non-overlapping phrase `2+m`, no `unmatched_pt`, disjoint `secondary_lenses`) + alias `research-rca -> deep-research` + `B2`/`B3` (`default_muc_qc`, v2 `preferred_skills`) | `scripts/tdq_domains.py`, `scanners.rs`, `scripts/defaults/domains/*.json`, `tests/test_tdq_domains.py`, `tests/test_rust_parity_mcp_budget.py` | `test_rust_parity_mcp_budget.py:316` exact score parity |
| **P1** | Add 4 new pure-ASCII `schema_version: 2` packs (`data-analytics`, `ai-ml`, `finance-quant`, `hardware-iot`) + upgrade 8 existing packs (`EMBEDDED_DOMAIN_PACKS.len() == 12`) | `scripts/defaults/domains/*.json`, `pre_tool_use.rs:409,5243`, `tests/test_tdq_domains.py` | `raw.isascii()`, `tdq domains validate`, `cargo test` |
| **P1** | Implement `extract_persona_latch`, `custom-persona` (`tdq domains synthesize`), `state.json` v6 persona fields (`active_persona`, `secondary_lenses`, `persona_history`), `B4` `escalate-to-build` preservation, and `B7` `artifact_exec_policy` hooks | `tdq_domains.py`, `tdq_state.py`, `scanners.rs`, `state_cmd.rs`, `storage.rs`, `pre_tool_use.rs`, `doc_lint_cmd.rs:2347` | `test_state.py`, `test_tdq_domains.py`, `i18n_check.py` |
