# J4 Audit & Specification — JARVIS Working Memory, Exact Byte/Token Budgets & Build-Patch Collision Map

> Investigation: `2026-12-11-0022-tdq-jarvis-multidomain-v25` · Track: `j4-memory-budget-ux` (Read-Only Repo Audit) · Baseline HEAD: `b8c6e042` (`TDQ-Workflow-Antigravity v2.4.2`, `tdq-dispatch 2.4.2 (78ace7ba)`)

---

## Executive Findings Summary

1. **Existing Knowledge Scripts Cover Only Workinglog Bug Snippets & Are Unwired (`scripts/tdq_harvest.py:20-21,49-115`, `scripts/tdq_knowledge.py:25-157`):** Both scripts are repo-only (absent from `plugins/tdq-workflow-agy/scripts/` and `manifest.json`), carry legacy Vietnamese strings (`i18n_check.py` unsafe), have no cross-project user-profile tier, no `tdq memory` CLI, no TTL/compaction, and no secret/PII redaction on write.
2. **Critical Working Memory Anti-Poisoning & Token-Density Traps Found:**
   - **Direct-Edit Bypass (`pre_tool_use.rs:295-326,3115`):** `is_protected_state_norm` protects `state.json`, `STATE.md`, `mcp-policy.json`, and `.tdq-runtime/**`, leaving `docs/tdq/memory/*` and `~/.gemini/tdq-memory/*` open to raw `write_file`/shell mutations that would bypass secret redaction and prompt-injection checks.
   - **Vietnamese Token-Density Trap (`docs/tdq/token-budget.json:46-48`):** Dense Vietnamese markdown measures **`2.17 B/token`** (`spec-template.md`). A naive `4 B/tok` cap (`4,800 B`) for `project-memory.json` would reach `~2,210` tokens on Vietnamese notes; capping `project-memory.json` at **`<= 2,600 B`** guarantees `<= 1,200` tokens across both English and Vietnamese.
3. **Exact `AGENTS.md` Upgrade Verified at `2,473 / 2,500 B` (`27 B` Headroom):** Upgraded full text incorporating the 2-Axis JARVIS Cognitive Dispatcher + Working Memory measured **`2,473 B`** (`19` lines, LF-only, `"swarm"` absent), passing all 4 pytest contract suites (`test_agy_v2_budget.py`, `test_core_behavior_recovery.py`, `test_presentation_standards.py`, `test_swarm_docs_opt_in.py`), `scripts/i18n_check.py` (`0`), `scripts/doc_lint.py` (`0`), and Rust `tdq-dispatch tdq lint` (`0`). Always-On total stays **`~3,674 / 5,000 B`**.
4. **Silent Build/Sync Collisions Uncovered Beyond Prior Traps (`T1`–`T12`):**
   - `plugins/tdq-workflow-agy/scripts/defaults/domains/` **does not exist**, while `tdq_domains.py:33` resolves `DEFAULT_DOMAINS_DIR` relative to itself — breaking `tdq domains list|validate|check-edit` from installed plugins unless `domains/*.json` are bundled there.
   - `plugins/tdq-workflow-agy/manifest.json` lists **`53`** scripts while `plugins/tdq-workflow-agy/scripts/` holds **`54`** (`tdq_doc_server.py` missing from `manifest.json`).
   - `plugins/tdq-workflow-agy/hooks.json:7,19,28,37,48` commits Windows-only `"bin\\tdq-dispatch.exe"` (`agy_manifests.py:66`), which breaks direct workspace loading on macOS/Linux unless `tools/install_agy_plugin.py:221-241` rewrites it.
   - `pre_tool_use.rs:5243` hard-asserts `EMBEDDED_DOMAIN_PACKS.len() == 8` and `pre_tool_use.rs:867` returns `false` (fail-open zero-downgrade!) on unknown `domain_id` (`research-rca` rename risk).
   - `.github/workflows/build-rust-hooks.yml:8-13` omits `scripts/defaults/domains/**` from `push.paths`, so editing/adding domain JSONs without `.rs` changes skips 3-OS binary rebuilds!

---

## Part 1 — JARVIS Working Memory Architecture (`0 B` Always-On Overhead)

### 1.1 Baseline Gap Audit (`tdq_harvest.py`, `tdq_knowledge.py`, `session_start.rs`, `pre_tool_use.rs`)

| Component | Current Reality (`file:line`) | Gap / Risk for JARVIS v2.5 |
|---|---|---|
| `scripts/tdq_harvest.py` | Lines `20-21,49-115,159-204`: regex-scans last 3 `docs/workinglog/*.md` files for `Lỗi\|Bug\|Issue` + `Khắc phục\|Fix` into `docs/tdq/knowledge/{candidates,approved}/*.md` | Repo-only (`EXCLUDED` from `plugins/tdq-workflow-agy/scripts/` & `manifest.json`); no cross-project user profile; no CLI `tdq memory`; not wired into `tdq state init` or `tdq finish`; no compaction/TTL |
| `scripts/tdq_knowledge.py` | Lines `22-49,104-157`: validates 4 states + 6 `SECRET_PATTERNS`; rejects whole file on secret hit | Vietnamese comments/logs (`i18n_check.py` violations); lacks PII/DSN/cloud-key patterns (`AKIA`, `AIza`, `xox`, `sk_live`, JWT, email/phone); does not redact/sanitize |
| `session_start.rs` | Lines `387-399`: `handle_session_start_silent_on_idle` returns `HookDecision::empty_json()` (`{}`) when `active_request` is empty or `phase == "idle"`, locked by `test_rust_dispatch_parity.py:49-51` | Must NEVER inject memory on idle (`0 B` invariant); memory digest must load lazily only on `tdq state init` / `analyze` or `tdq memory show` |
| `pre_tool_use.rs` | Lines `295-326,3115`: `is_state_target` blocks raw edits to `state.json`, `STATE.md`, `mcp-policy.json`, `.tdq-runtime/**` | Does NOT protect `docs/tdq/memory/*` or `~/.gemini/tdq-memory/*`; LLM could write raw unredacted secrets or prompt injections directly |
| `storage.rs` & `tdq_test_process.py` | `storage.rs:178-234` checks `TDQ_KHONG_CHAM_MAY`, `GEMINI_CONFIG_DIR`, `HOME`/`USERPROFILE` before touching `~/.gemini` | Naive `Path.home() / ".gemini/tdq-memory/user-profile.json"` would leak or mutate the developer's real profile during `unittest`/`pytest` runs |

### 1.2 Two-Tier Lazy Storage Specification

| Tier | Path & Scope | Hard Size & Entry Cap | What Lives Here |
|---|---|---|---|
| **Tier 1 (User Cross-Project)** | `<memory_home>/user-profile.json` (`~/.gemini/tdq-memory/user-profile.json`) | `<= 24` entries · `<= 2,600 B` UTF-8 (`<= 1,000` tok) · POSIX `0600` | Default `doc_lang`, preferred default personas/domains (`preferred_personas`), communication/chart prefs (`working_style`), banned patterns (`anti_prefs`), per-domain user defaults |
| **Tier 2 (Project Scoped)** | `docs/tdq/memory/project-memory.json` (SSOT JSON; human view via `tdq memory show`) | `<= 40` raw entries (`<= 30` post-compact) · **`<= 2,600 B` UTF-8** (`<= 1,200` tokens even at `2.17 B/tok` VI density) | Settled project architecture/decisions, domain glossary/metrics (`grain`, `TZ=UTC+7`, SLO baselines), recurring repo pitfalls, active persona defaults |

**Cross-OS Path & Test Sandbox Resolution (`resolve_memory_home()`):**
1. If `TDQ_MEMORY_DIR` env is non-empty -> `Path(TDQ_MEMORY_DIR)` (allows deterministic test isolation).
2. If `TDQ_KHONG_CHAM_MAY == "1"` and `TDQ_MEMORY_DIR` is unset (or `HOME`/`USERPROFILE` points outside temp dir) -> return `None` (read returns empty defaults, write is a safe no-op; prevents unit tests from polluting host `~/.gemini/`).
3. If `GEMINI_CONFIG_DIR` is set -> strip trailing `/config` (mirroring `storage.rs:194-206`) and join `tdq-memory`.
4. Otherwise -> `(HOME on POSIX | USERPROFILE on Windows) / ".gemini" / "tdq-memory"`.

**Exact Schema v1 (`project-memory.json` & `user-profile.json`):**
```json
{
  "schema_version": 1,
  "scope": "project",
  "updated_at": "2026-12-11T00:30:00+07:00",
  "auto_policy": false,
  "entries": [
    {
      "id": "mem-a1b2c3d4",
      "kind": "decision",
      "domain_id": "data-analytics",
      "key": "order-grain-tz",
      "summary": "Orders table grain is 1 row/line_item; revenue timestamps stored UTC, report in Asia/Ho_Chi_Minh.",
      "source": "user_explicit",
      "evidence": "docs/tdq/brief/2026-12-10-revenue.md",
      "confidence": 0.95,
      "pinned": true,
      "use_count": 3,
      "ttl_days": null,
      "created_at": "2026-12-10T10:00:00+07:00",
      "last_used_at": "2026-12-11T00:15:00+07:00",
      "superseded_by": null
    }
  ]
}
```
- Valid `kind`: `"decision" | "glossary" | "metric" | "persona_pref" | "anti_pref" | "pitfall"`.
- Valid `source`: `"user_explicit"` (`confidence=0.95`, `ttl_days=null`), `"settled_doc"` (`confidence=0.85`, `ttl_days=90`), `"auto_harvest"` (`confidence=0.70`, `ttl_days=60`).
- `user-profile.json` adds top-level `"defaults": {"doc_lang": "vi", "preferred_personas": [], "working_style": []}` alongside `entries` (`max 24`).

### 1.3 CLI Contract (`tdq memory` — Python `scripts/tdq_memory.py` + Rust Passthrough)

Wire `"memory" => Some("tdq_memory.py")` in `hooks/rust/tdq-dispatch/src/cli/passthrough.rs:16-43` and add `"memory"` to `frontdoor_help_text()` in `hooks/rust/tdq-dispatch/src/cli/mod.rs:49-74` (Phase 2 option: native Rust `memory_cmd.rs` fast-path for `show --digest` in `< 3 ms`).

| Subcommand | Flags | Behavior & Output Contract |
|---|---|---|
| `tdq memory show` | `[--scope project\|user\|all] [--domain <id>] [--digest] [--chars 400] [--json] [--cwd <path>]` | Pure read-only. `--digest` outputs 1 compact `[TDQ:MEM]` block `<= 400` chars (or empty stdout `0 B` when no entries exist). Increments `use_count`/`last_used_at` ONLY when `--touch` is passed (never mutates on plain `show`). |
| `tdq memory remember` | `--key <slug> --summary "<text>" [--kind <kind>] [--scope project\|user] [--domain <id>] [--evidence <path>] [--pin] [--json] [--cwd <path>]` | Runs Secret/PII sanitizer + prompt-injection gate + conflict check; upserts by `(scope, domain_id, key)` (marking older entry `superseded_by`); auto-compacts if count/bytes exceed cap; atomic write (`tempfile` + `os.replace` 5x NTFS retry + sidecar lock). |
| `tdq memory forget` | `<id_or_key> [--scope project\|user\|all] [--json] [--cwd <path>]` | Removes matching entry (or marks forgotten) deterministically; returns exit `1` if not found (`--json` `{ "removed": 0 }`). |
| `tdq memory compact` | `[--scope project\|user\|all] [--dry-run] [--json] [--cwd <path>]` | Runs scoring + TTL pruning + supersession dedupe until `entries <= 30` (`user <= 24`) and serialized UTF-8 `<= 2,600 B`. |

All subcommands emit ISO-8601 stderr diagnostics disabled by `TDQ_LOG=0` and keep stdout pure JSON under `--json`.

### 1.4 Security, Anti-Poisoning, Compaction & Zero-Cost Lifecycle Guards

1. **Host-Enforced Write Lock (`pre_tool_use.rs:295-326`, `command_parser.rs`):**
   - Extend `is_protected_state_norm` (`pre_tool_use.rs:295`) and `mutates_tdq_state()` (`command_parser.rs`) to block raw `edit_file`/`write_file` and shell redirections targeting `docs/tdq/memory/**` and `.gemini/tdq-memory/**`. Return `[TDQ:STATE]` directing edits through `tdq memory remember|forget|compact`.
   - Subagents with `agent_role` set (e.g., `tdq-explorer`, `tdq-reviewer`, `tdq-implementer` in `workspace:"branch"`) cannot directly write `user-profile.json`; only the coordinator/main turn commits settled memories via `tdq memory` or `tdq finish`.
2. **Mandatory Before-Write Secret, PII & Prompt-Injection Sanitizer:**
   - **Secret Regexes (extends `tdq_knowledge.py:25-32`):** Anthropic (`sk-ant-...`), OpenAI (`sk-...`), GitHub (`gh[pousr]_...`), AWS (`AKIA[0-9A-Z]{16}`), Google (`AIza[0-9A-Za-z_-]{35}`), Slack (`xox[baprs]-...`), Stripe (`[sr]k_(live|test)_[0-9a-zA-Z]{16,}`), Private Key headers, JWT (`eyJ[A-Za-z0-9_-]+\.eyJ...`), DB credentials in URI (`\w+://[^:\s]+:[^@\s]+@`), Bearer tokens, generic `api_key|secret|password|token\s*[:=]\s*...`.
   - **PII Regexes:** Email (`[\w.+-]+@[\w-]+\.[\w.-]+`), payment card (Luhn-valid 13–19 digits), SSN/CCCD patterns (`\b\d{3}-\d{2}-\d{4}\b`), phone sequences (`(?:\+?\d[\d\s-]{8,}\d)`).
   - **Action Policy:**
     - Explicit `tdq memory remember`: redact matched substrings to `[REDACTED:SECRET]` / `[REDACTED:PII]` BEFORE disk write; if `> 60%` of `summary` was redacted or raw secret remains after normalization, **fail closed** (exit `1`, no disk write, zero raw secret echoed in stderr/stdout).
     - Prompt-injection filter: reject entries matching instruction-override phrases (`ignore (all )?previous`, `disable (security|guard|qc|zero-downgrade)`, `bypass R\d+`, `<system>`, `auto_policy\s*:\s*true`).
     - `auto_policy` is hardcoded `false` in schema validation (memory is context hints only, never executable workflow policy).
3. **Strict Conflict Precedence Hierarchy:**
   `1. Explicit User Prompt > 2. docs/kien-truc.md > 3. Active Spec / Brief > 4. docs/tdq/memory/project-memory.json > 5. ~/.gemini/tdq-memory/user-profile.json`
   - Any working memory entry conflicting with (1)–(3) is ignored for that request and queued for `forget` / `supersede` at `tdq finish`.
4. **Scoring, TTL & Anti-Rot Compaction Formula:**
   $$\text{score}(e) = \text{confidence} \times 0.5^{\frac{\text{age\_days}}{30}} + \min(\text{use\_count}, 5) \times 0.08 + \mathbb{1}[\text{pinned}] \times 0.35$$
   - Expired unpinned entries (`age_days > ttl_days` and `use_count == 0` over window) are dropped first on `compact`.
   - Remaining entries exceeding `30` items (or `> 2,600 B` project / `2,600 B` user) drop lowest `score(e)` first (`pinned` entries protected unless explicit `tdq memory forget`).
5. **Zero-Cost Lazy Surface & `tdq finish` Auto-Harvest Wiring:**
   - **Idle / `L0` (`0 B`, `0 ms`):** `SessionStart --silent-on-idle` (`session_start.rs:387-399`) remains `{}`. `L0` tasks NEVER call `tdq memory`.
   - **Lazy Load (`<= 400` chars):** `tdq state init` (`state_cmd.rs:1538` / `tdq_state.py`) and `tdq state next` during `analyze`/`quick_analyze` read memory (in Rust `state_cmd` directly in `< 0.5 ms` with `0` Python spawn, or `tdq_memory.digest()` in Python) and emit 1 line `[TDQ:MEM] <top<=400c>` ONLY if memory entries exist (`0 B` when empty). `analyze-research.md §1` Step 0 also notes `tdq memory show --digest` when filtering by `--domain`.
   - **Auto-Harvest (`tdq finish` at `finish_cmd.rs:1061` & `tdq_finish.py:450`):** Add `step_memory` after `step_phase`:
     - On intermediate calls (`--phase spec|plan|qc` or unset): `memory=skip (phase != report/idle)` (`0 ms` overhead).
     - On `--phase report|idle`: harvest ONLY from **user-settled local artifacts** (`state.json` `domain_id`/`active_persona`/`muc_qc`, `brief/<slug>.md` `### Phạm vi đã chốt` / `## Hỏi đáp` final choices, `docs/kien-truc.md` `## Đã chốt`, `reports/<slug>.md` lessons) — NEVER from raw web scrapes or CSVs. Sanitize via Secret/PII + injection filter, upsert as `source="auto_harvest"`, and run `compact()`.
   - **Config Kill-Switch (`tdq-config.json`, `tdq_config.py`, `config_cmd.rs`):** Add `"memory": {"enabled": true, "auto_harvest_on_finish": true, "digest_max_chars": 400, "project_max_bytes": 2600, "project_max_entries": 40, "user_max_entries": 24, "ttl_days": 60}` + env `TDQ_MEMORY_ENABLED=0`.

---

## Part 2 — Exact Byte & Token Budget Engineering (`AGENTS.md <= 2,500 B` & `R13 <= 3,500` tok)

### 2.1 Measured v2.4.2 Baseline (Verified Directly on Disk)

| Surface | Count / Files | Measured Bytes (LF) | Hard Cap | Remaining Headroom |
|---|---:|---:|---|---|
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | 1 file (22 L) | **2,484 B** | `<= 2,500 B` | **16 B** |
| 5 `SKILL.md` `description:` fields | 5 fields | **655 B** (`132+131+127+135+130`) | Shared in `<= 5,000 B` | — |
| 4 `agents/*.md` `description:` fields | 4 fields | **420 B** (`107+109+104+100`) | Shared in `<= 5,000 B` | — |
| **Total Always-On Prompt** | 10 surfaces | **3,559 B** | **`<= 5,000 B`** (`test_agy_v2_budget.py:65`) | **1,441 B** |
| `domain-deep-workflow.md` | 1 file (21 L) | **4,124 B** | `< 24,000 B` / `<= 500 L` | **19,876 B** |
| 5 `SKILL.md` bodies | 5 files (30–68 L) | `3,778–5,060 B` | **`<= 100 L`** (`test_presentation_standards.py:79`) / `< 24k B` | **32–70 L** |
| 12 `skills/*/references/*.md` | 12 files (1,280 L) | **97,545 B** | `R13 <= 3,500` tok (`token_budget.py:48`) & `< 24k B` | `304–1,886` tok |

### 2.2 Exact Full Text of Upgraded `AGENTS.md` (`2,473 / 2,500 B`)

Empirically verified via Python + `scripts/i18n_check.py` + `scripts/doc_lint.py` + native Rust `tdq-dispatch tdq lint`:
- **UTF-8 bytes:** **`2,473 B`** (`<= 2,485 B` target, **`27 B` headroom** under `2,500 B`, `19` lines, `0` CRLF).
- **Forbidden `"swarm"` check:** **`0` occurrences** (`test_swarm_docs_opt_in.py:387` PASS).
- **Required test substrings (`14/14` PASS):** `"chất lượng > runtime > context cost"`, `"<= 2"`, `"<= 30"`, `"RIGHT"`, `"WRONG"` (`test_agy_v2_budget.py:74-76`); `"Exclusions & Escape"`, `"Ambiguity/user choices"`, `"ask_question"`, `"plain chat"`, `"E2E 1-turn"`, `"pause --loai"`, `"Research anytime"` (`test_core_behavior_recovery.py:155-164`); `"BLUF"`, `"expand"` (`test_presentation_standards.py:68`).
- **`i18n_check.py`:** exit `0` (`0` violations) · **`doc_lint.py`:** exit `0` (`0` violations, including R5/R17) · **Rust `tdq lint`:** exit `0` (`0` violations).

```markdown
# TDQ-JARVIS — AGY v2.5

> Soul: **chất lượng > runtime > context cost** <!-- i18n-allow --> · Ref: `skills/tdq-deep/references/soul.md`

## 1. 2-Axis Dispatcher & Lanes
- **L0 Fast Path (0ms, NO `tdq state init`/pitch):** Ops/CLI (`git`, `ssh`, `status`), Q&A, or clear `<= 2` files / `<= 30` LOC fix with 0 choices.
  - **Exclusions & Escape:** Ambiguity/user choices, feature/plan ideas, auth, billing, DB schema, public API, multi-module, non-code domains, or `investigate` MUST open Express/Deep (stop & escalate mid-edit).
- **L1 Express (`quick`, >2 files/>30 LOC):** `quick_analyze` (upgrade `full` if >=2 gaps) -> mini-plan -> `[chat approve]` -> implement -> QC -> report.
- **L2-L3 Deep (`full`):** `analyze -> spec -> [chat approve] -> plan -> [chat approve] -> implement -> qc -> report`.
- **Two-Hat & Plain-Chat Consulting:** `CONSULT` (3-bucket pitch) in `analyze`/plain-chat feature/plan asks/`/plan` (never `L0`); `TDQ:GON` in `plan`/`implement`; adaptive QC (`CODE` vs `DATA/RES/DES/SEC/ARCH/AIML/QUANT/IOT`). Explicit role/`--persona` latches pack or `custom-persona`; else `tdq domains route` (12 packs) or council. `tdq memory` loads lazily on `init`/`analyze` (`Prompt > kien-truc > Memory`, `0 B` idle).
- **RIGHT:** `"ssh status"` / `"8L typo"` -> `L0`; `"act as quant, backtest"` -> `finance-quant` + `QC-QUANT`. **WRONG:** `"improve auth"` -> `L0`, or pitch on `"git push"`.

## 2. Core Invariants
1. Never self-invoke `/plan`; on user `/plan`, consult first. Use `ask_question` for `analyze`/ambiguity; at `quick`/`spec`/`plan`/`commit` approvals post summary + links in plain chat & STOP (never `ask_question` for approval). Run `implement`/`qc` E2E 1-turn; pause only via 4 `pause --loai` kinds.
2. Mutate state/memory ONLY via `tdq state`/`tdq memory` (`scripts/tdq_state.py`); never edit `state.json`, `STATE.md`, `.tdq-runtime/**`, `memory/*.json`.
3. Never `--force` push, AI branches (`claude`/`gemini`/`antigravity`/`codex`), or `Co-Authored-By:`.
4. Clean code (`<= 50` LOC/fn, no swallowed errors, `TDQ_LOG=0`, real `red->green` tests); keep Clean Architecture.
5. **Research anytime (`analyze`/`spec`/`plan`):** `LSP -> Grep -> Graphify` + MCP (`tdq mcp approve --server <name>`); run `tdq skill --match` first.
6. Concurrent writers use `Workspace: branch` (never `share`). Chat & Zone-1 stay plain (BLUF, Before->After, Mermaid, 3-5 numbered expand topics, Tailscale/LAN URL beside `.html`/`.md`; `➤ · — → – …`, 0 emojis).
```

*Sync requirement:* Copy verbatim into `plugins/tdq-workflow-agy/rules/AGENTS.md` AND `_AGENTS_MD_V2` in `tools/patches/agy_manifests.py:146-168`.

### 2.3 Complete File-by-File Budget Allocation (`Always-On`, `rules/`, `SKILL.md`, `R13 <= 3,500` tok)

| Target File | Current Measured | v2.5 Target Cap | Headroom | Budget Engineering Rules & Content Placement |
|---|---:|---:|---:|---|
| `rules/AGENTS.md` | `2,484 B` | **`2,473 B`** (`<= 2,500 B`) | `27 B` | Exact text above (`0` `"swarm"`, `0` CRLF, `i18n=0`, `lint=0`) |
| 5 `SKILL.md` + 4 `agents/` `description:` | `1,075 B` | **`<= 1,250 B`** | `> 1,270 B` (total `<= 5k`) | Expand `tdq-deep` (`+65 B`), `tdq-qc-report` (`+30 B`), `tdq-reviewer` (`+35 B`) -> total Always-On `~3,674 / 5,000 B` |
| `rules/domain-deep-workflow.md` | `4,124 B` (`21 L`) | **`~5,350 B`** (`<= 24k B`, `<= 500 L`) | `~18.6 KB` | Add 2-Axis routing, `tdq memory` lazy hooks, non-coding execution & `R20-6` isolation; sync `agy_manifests.py:170,224` |
| `tdq-deep/SKILL.md` | `30 L` (`4,056 B`) | **`<= 45 L`** (`<= 100 L` CI) | `55+ L` | Wire `tdq memory show --digest`, `tdq domains route`, `product-discovery.md`, `expert-personas.md`, `tdq finish` harvest |
| `tdq-spec/SKILL.md` | `35 L` (`3,778 B`) | **`<= 44 L`** (`<= 100 L` CI) | `56+ L` | Wire domain-adaptive Spec (`§1c`/`§2b` waivers for non-code) + `PRE-SPEC-UX-AUDIT` `L3\|ultra` trigger |
| `tdq-plan/SKILL.md` | `33 L` (`4,887 B`) | **`<= 40 L`** (`<= 100 L` CI) | `60+ L` | Wire `§1c` `M1..Mn` 1-1 check + non-coding task cards (`test_presentation_standards.py:79` caps at **100 L**, NOT `132`) |
| `tdq-qc-report/SKILL.md` | `32 L` (`4,560 B`) | **`<= 42 L`** (`<= 100 L` CI) | `58+ L` | Wire Domain-Adaptive QC (`QC-CODE` vs `DATA/QUANT/AIML/IOT/RES/DES/SEC/ARCH`) + Dual-Surface Hologram (`Archify` + `generative_ui`) |
| `tdq-deep/references/product-discovery.md` *(NEW)* | `0` | **`<= 2,800` tok** (`<= 9.2 KB` EN) | `>= 700` tok | Two-Hat (`CONSULT -> GON`), `L0..L3`, 5 Software Archetypes, `B3` inception, 3-Bucket Pitch, 3 few-shots (`FS-1..3`). **Avoid backticked `` `Read`/`Write`/`Edit`/`Grep`/`Task` `` (T5)** |
| `tdq-deep/references/expert-personas.md` *(NEW)* | `0` | **`<= 2,800` tok** (`<= 9.2 KB` EN) | `>= 700` tok | Axis-2 Latch + Pivot + Precedence; compact 5-part table for all **12 embedded packs** (`~1,560` tok); 5-part `custom-persona` Synthesizer; Multi-Expert Council |
| `tdq-deep/references/analyze-research.md` | `2,916` tok (`9,411 B`, `3.23 B/tok`) | **`<= 3,300` tok** (`<= 10.6 KB`) | `>= 200` tok | Add `+90` tok in `§1` (`tdq memory --digest` + `tdq domains route`), `+210` tok inline `L1` check in `§5` (0 extra file reads on `L1`), `+50` tok in `§6` Brief |
| `tdq-qc-report/references/qc.md` | `1,971` tok (`5,471 B`, `2.78 B/tok`) | **`<= 3,300` tok** (`<= 9.6 KB`) | `>= 200` tok | Write new `QC-F5` (`§1c` journey check) + 12-domain QC Matrix (`QC-CODE` `R20-6` isolation vs `QC-DATA/QUANT/...`) in **ASCII EN** (`~3.4 B/tok`, `<= +1,150` tok -> `~3,120` tok total) |
| `tdq-qc-report/references/presentation-standards.md` | `3,196` tok (`10,632 B`, `3.33 B/tok`) | **`<= 3,410` tok** | `>= 90` tok | Tightest existing ref (`304` tok headroom)! Add ONLY `pitch` context row + compact `§6` (`<= 180` tok) + Dual-Surface pointer; offload examples to `product-discovery.md` |
| `tdq-spec/references/spec-template.md` | `2,995` tok (`6,501 B`, `2.17 B/tok`) | **`<= 3,350` tok** | `>= 150` tok | **`2.17 B/tok` VI Density Trap!** Max budget for new Vietnamese lines is **`<= 750 B`** (`§1c` compact `M1..Mn` + non-coding Mode Note); keep detailed tables in `product-discovery.md` |
| `tdq-plan/references/plan-template.md` | `3,039` tok (`6,991 B`, `2.30 B/tok`) | **`<= 3,320` tok** | `>= 180` tok | **`2.30 B/tok` VI Density Trap!** Max budget for additions is **`<= 640 B`** (`Req: §1c#M1` + non-coding task hint) |
| `tdq-spec/references/archify-ba.md` | `1,614` tok (`5,377 B`) | **`<= 2,100` tok** | `>= 1,400` tok | Add 3-Bucket `ba-preview` (`Core Ask`/`MVP Added`/`Defer`/`Rabbit Hole` under `sub_flow.steps <= 6`) |
| `tdq-qc-report/references/report-template.md` | `1,995` tok (`5,776 B`) | **`<= 2,650` tok** | `>= 850` tok | Add Domain-Adaptive Report shapes (`Data/Quant/Research/Design/Security`) + Dual-Surface Hologram (`<agent-embed>` vs Tailscale standalone) |
| `tdq-deep/references/interview.md` & `governance-addons.md` | `2,615` / `2,346` tok | **`<= 2,900` / `<= 2,700` tok** | `600+ / 800+` | `interview.md`: Two-Hat + Memory precedence (`+180` tok). `governance-addons.md`: add `tdq memory` CLI row & update `tdq domains` to `12` packs (`+150` tok) |

**Token Re-Lock Constraint (`token_budget.py:18,108-133`):** `anthropic-tokenizer` is absent on this macOS host (`python3 scripts/token_budget.py --kiem` passes purely via SHA-256 comparison). Before merging any `.md` edits under `skills/*/references/`, regenerate `docs/tdq/token-budget.json` on a host with `.venv-tokens` (`anthropic-tokenizer==0.1.0`) and mirror **byte-for-byte LF** to `scripts/defaults/token-budget.json` and `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` (`test_core_behavior_recovery.py:181-189`).

---

## Part 3 — `tools/build_agy_plugin.py`, `tools/patches/*`, `EMBEDDED_DOMAIN_PACKS` & 3-OS Build Audit

### 3.1 Complete Patch & Build Pipeline Collision Audit

| Module & Exact `file:line` | What It Mutates / Checks | Collision / Overwrite Risk for JARVIS v2.5 (`4` new domains + `expert-personas.md` + `tdq_memory.py`) | Required Preventive Action |
|---|---|---|---|
| `tools/build_agy_plugin.py:537-539,588` + `tools/patches/agy_hooks.py:3286-3315` | Copies `portable_src/skills/tdq-checkportable` (`:537`); calls `agy_hooks.apply_all(stage/"hooks"/"scripts")` (`:588`) | **Fatal Crash + Test Failure:** `hooks/scripts/` was deleted in v2.0.0 -> `FileNotFoundError` in `agy_hooks._patch_bash_gate`; `tdq-checkportable` injects a 6th skill failing `test_agy_v2_budget.py:95-97` | Remove `tdq-checkportable` copy (`:537-539`); guard `hooks/scripts` check behind `is_dir()` (only for `--upstream` legacy Claude builds) |
| `tools/patches/cli_fixes_a.py:544-561` | `_patch_remaining_a` unconditionally opens `scripts/tdq_codex_mcp.py` | **Fatal Crash:** `FileNotFoundError` because `tdq_codex_mcp.py` does not exist in `TDQ-Workflow-Antigravity` | Guard `if cm_path.is_file():` in `cli_fixes_a.py:544` (or retire dead legacy patches) |
| `tools/patches/common_utils.py:176-210` + `tools/patches/cli_fixes_b.py:206-215` | `ensure_utf8_import` skips `#!` & docstrings ONLY, inserting `import os ...` **before** `from __future__ import annotations`; `verify_all_py_ast` runs `ast.parse()` only | **Silent Runtime `SyntaxError`:** If `tdq_memory.py` uses `from __future__` without `"import utf8_io"` already present (or if patched via `cli_fixes_b`), `compile()` fails while `ast.parse()` passes (`skill_inventory.py` fails today!) | 1) Have `tdq_memory.py` import `utf8_io` cleanly **after** `from __future__ import annotations` (matching `tdq_domains.py:11-30`). 2) Fix `ensure_utf8_import` to skip `from __future__` lines |
| `tools/patches/agy_manifests.py:8,64-67,146-285` | Overwrites `rules/*.md` from `_AGENTS_MD_V2` & `_DOMAIN_RULE_SPECS`; hardcodes `PLUGIN_VERSION="2.4.2"`; writes OS-specific `hooks.json`; builds `manifest.json` | **Silent Wipes + OS Drift:** Rebuilds overwrite `AGENTS.md` & `domain-deep-workflow.md`; current repo `plugins/.../hooks.json:7` has Windows `"bin\\tdq-dispatch.exe"`; `plugins/.../manifest.json` lists `53` scripts vs `54` in `scripts/` (missing `tdq_doc_server.py`)! | Update `_AGENTS_MD_V2`, `_DOMAIN_DEEP_WORKFLOW_BODY`, `_DOMAIN_RULE_SPECS`; bump `PLUGIN_VERSION` in lockstep across 9 locations; include `tdq_memory.py` + `tdq_doc_server.py` in `manifest.json` |
| `tools/patches/skills_and_agents.py:12-24,53-78,81-110,137-171` | Rewrites `` `Read` ``->`` `read_file` ``, `` `Write` ``->`` `write_file` ``, `` `Edit` ``->`` `edit_file` ``, `` `Grep` ``->`` `grep_search` ``, `` `Task` ``->`` `invoke_subagent` ``; overwrites `agents/*.md` headers; hardcodes `C:\Users\admin\...\.venv-tokens` & writes stray `plugins/.../docs/tdq/token-budget.json` | **Parity & Lock Breakage:** Mutates `product-discovery.md` / `expert-personas.md` if they backtick `` `Read`/`Write`/`Edit`/`Grep`/`Task` `` (already mutates 6 root files!); wipes `tdq-reviewer.md` description unless `AGENT_FRONTMATTERS` (`:72-77`) updated; creates stale/unwanted plugin `docs/` lockfile | 1) Never put backticked `` `Read`/`Write`/`Edit`/`Grep`/`Task` `` in new MDs; update `_rewrite_skill_text` safely. 2) Sync `AGENT_FRONTMATTERS` (`tdq-qc-tester.md` + `tdq-reviewer.md`). 3) Write lock to `scripts/defaults/token-budget.json` & repo `docs/tdq/`, not `plugins/.../docs/` |
| `tools/patches/agy_launchers.py:553-559` + `agy_dispatch.py:273-284` + `gate_guidance.py/.json` | `agy_launchers` creates `tdq_hook_launcher.mjs` (absent from current `plugins/.../scripts/`); `agy_dispatch` writes dead `hooks/scripts/`; `test_agy_v2_budget.py:128` asserts `gate_guidance.json` | Adding `tdq_hook_launcher.mjs` during build changes `manifest.json` script list vs current hand-synced `plugins/.../scripts/` | Keep `manifest.json` & `install_agy_plugin.py:242` consistent; keep `gate_guidance.json` valid for `test_agy_v2_budget.py:128` (`MCP-POLICY` present) |
| `scripts/sync_plugin_scripts.py:29-30` vs `plugins/tdq-workflow-agy/scripts/defaults/` | Syncs **reverse** (`plugins/.../scripts/` -> `scripts/`); `plugins/.../scripts/defaults/domains/` is **missing today** | **Reverse Overwrite + Missing Plugin Domains:** Editing `scripts/tdq_*.py` and running `sync_plugin_scripts.py` reverts edits! Installing plugin outside repo misses `defaults/domains/*.json` for Python `tdq domains list\|validate\|check-edit` (`tdq_domains.py:33`) | Always copy new/edited scripts (`tdq_memory.py`, `tdq_finish.py`, `tdq_state.py`, `tdq_domains.py`, `doc_lint.py`, `tdq_config.py`) AND `defaults/domains/*.json` INTO `plugins/tdq-workflow-agy/scripts/` first, then verify `sync_plugin_scripts.py --check` (`0 drift`) |
| `tools/build_agy_plugin.py:463-508` + `common_utils.py:226-238` | Enforces `< 24,000 B` strict (`>= 24,000` fails) on `rules/*.md`, `SKILL.md`, `references/**/*.md`; scans personal path leaks (`Users/admin`, `Add_on_for_claude`) | Fails build if any new doc reaches `24,000 B` or leaks local `/Users/tdq` / `Users/admin` paths | Keep `product-discovery.md` & `expert-personas.md` `<= 9.2 KB` (`<< 24,000 B`); avoid personal paths in all `skills/`/`rules/` |

### 3.2 `EMBEDDED_DOMAIN_PACKS` (`pre_tool_use.rs:409`) & Domain JSON Schema Collisions

1. **Hardcoded Rust Array & Test Count (`pre_tool_use.rs:409-418,5243`):**
   - `EMBEDDED_DOMAIN_PACKS` currently embeds 8 JSONs via `include_str!("../../../../../scripts/defaults/domains/<id>.json")`. Adding `data-analytics.json`, `ai-ml.json`, `finance-quant.json`, `hardware-iot.json` and upgrading `research-rca.json` -> `deep-research.json` changes the count to **12**, breaking `assert_eq!(EMBEDDED_DOMAIN_PACKS.len(), 8)` (`pre_tool_use.rs:5243`).
2. **Fail-Open `research-rca` Alias Hole (`pre_tool_use.rs:847-880,5220` + `scanners.rs:898` + `tests/test_state.py:988` + `tests/test_tdq_domains.py:22-31,123,206,226,232,245-248`):**
   - `domain_requires_code_escalation` (`pre_tool_use.rs:867`) returns `false` if `domain_id` is absent from `packs`! If `research-rca.json` is replaced by `deep-research.json` WITHOUT resolving `"aliases": ["research-rca"]` in BOTH Rust (`pre_tool_use.rs:847`, `scanners.rs:898`) and Python (`tdq_domains.py:193,343,427`), any open `state.json` carrying `"domain_id": "research-rca"` silently loses its Zero-Downgrade lock AND breaks `test_state.py` + `test_tdq_domains.py` + `pre_tool_use.rs:5220`!
   - **Fix:** Add `"aliases"` handling in `load_all_domain_packs` / `tdq_domains.py` (mapping `"research-rca" -> "deep-research"` during `--explicit` route & `domain_requires_code_escalation` lookup) OR keep `"research-rca"` registered in alias lookup, and update `DOMAIN_IDS` (`test_tdq_domains.py:22`) + `EMBEDDED_DOMAIN_PACKS.len() == 12` (`pre_tool_use.rs:5243`).
3. **Pure-ASCII JSON & `default_muc_qc` Compatibility (`test_tdq_domains.py:106` & `tdq_domains.py:53`):**
   - `test_default_json_packs_schema_and_ascii` (`test_tdq_domains.py:106`) enforces `raw.isascii()` on every `scripts/defaults/domains/*.json`. All 12 v2 JSONs MUST stay pure ASCII (no Vietnamese accents or `→`/`·`).
   - Keep `"standard"` inside `_VALID_MUC_QC` (`tdq_domains.py:53`) so legacy project overrides in `docs/tdq/domains/*.json` remain valid while all 12 built-in v2 packs emit `lite|full|ultra`.

### 3.3 Cross-OS Build, Binary & Deployment Audit (`macOS arm64`, `Linux x86_64`, `Windows x86_64`)

1. **Missing `darwin-x64` & `bin-versions.json` (`bin/` & `plugins/tdq-workflow-agy/bin/`):**
   - On disk today: `tdq-dispatch-darwin-arm64` (`3,367,984 B`), `tdq-dispatch-linux-x86_64` (`4,298,312 B`), `tdq-dispatch.exe` (`3,719,168 B`). Absent: `tdq-dispatch-darwin-x64` and `bin-versions.json` (`build_agy_plugin.py:36-41,166-229`). Local `build_agy_plugin.py` fails unless `--allow-host-only-skew` is passed.
2. **Linux `x86_64` (`ubuntu@100.87.73.108`) Static `musl` vs Host `glibc` Trap (`build-rust-hooks.yml:28-31`):**
   - CI compiles `x86_64-unknown-linux-musl` (statically linked, portable across Ubuntu/Debian/Alpine releases). Building directly on `ubuntu@100.87.73.108` with plain `cargo build --release` links host `glibc`, risking `GLIBC_2.xx not found` on older Linux hosts. Always build on Ubuntu with `cargo build --release --target x86_64-unknown-linux-musl --locked` (requires `musl-tools`)!
3. **Silent Embedded-JSON Stale Binary Trigger Trap (`.github/workflows/build-rust-hooks.yml:8-13`):**
   - `build-rust-hooks.yml` triggers ONLY on `hooks/rust/tdq-dispatch/**` and `.github/workflows/build-rust-hooks.yml`. Adding/editing `scripts/defaults/domains/*.json` (which `pre_tool_use.rs:409` embeds via `include_str!`) does **NOT** trigger CI binary builds! Must add `'scripts/defaults/domains/**'` and `'scripts/defaults/mcp-policy.default.json'` to `push.paths` & `pull_request.paths`.
4. **Windows `WinError 32` & `hooks.json` OS Specialization (`common_utils.py:59-81`, `install_agy_plugin.py:221-241`):**
   - Always run `python3 tools/install_agy_plugin.py --skip-rtk --skip-caveman` (or `tdq setup`) after building on each OS (`macOS arm64`, `ubuntu@100.87.73.108`, `Windows x86_64`) so `_ensure_binary_executable_and_hooks` stages `bin/tdq-dispatch` (`0755`), rotates any locked Windows `.exe`, and rewrites `hooks.json` command prefix (`./bin/tdq-dispatch` vs `bin\tdq-dispatch.exe`).

### 3.4 Exact 9-Surface Sync & Build Order for v2.5 Implementation

Execute in this exact sequence to guarantee **`0` silent overwrites** and green CI across all 3 OSes:
1. **Patch Build Pipeline First:** Fix `build_agy_plugin.py:537,588` (`tdq-checkportable` & missing `hooks/scripts/`), `cli_fixes_a.py:544` (`tdq_codex_mcp.py`), `common_utils.py:176` (`__future__` guard), `skills_and_agents.py` (`AGENT_FRONTMATTERS` + `token-budget.json` 3-copy target + safe `_rewrite_skill_text`), and `build-rust-hooks.yml:8-13` (`scripts/defaults/domains/**`).
2. **Author Pure-ASCII v2 Domain JSONs + Sync Defaults:** Write all 12 `schema_version: 2` JSONs into BOTH `scripts/defaults/domains/` AND `plugins/tdq-workflow-agy/scripts/defaults/domains/` (LF, pure ASCII).
3. **Implement Runtime Scripts + Mirror:** Write/update `tdq_memory.py`, `tdq_domains.py`, `tdq_state.py`, `tdq_finish.py`, `doc_lint.py`, `tdq_config.py` in `plugins/tdq-workflow-agy/scripts/`, run `sync_plugin_scripts.py` + `sync_plugin_scripts.py --check`, and update `plugins/tdq-workflow-agy/manifest.json` (adding `tdq_memory.py` + `tdq_doc_server.py`).
4. **Implement Rust Parity & Compile 3 OS Binaries:** Update `pre_tool_use.rs` (`EMBEDDED_DOMAIN_PACKS` = 12, memory write guard, Two-Hat), `scanners.rs`, `state_cmd.rs`, `finish_cmd.rs`, `doc_lint_cmd.rs`, `config_cmd.rs`, `passthrough.rs` (`"memory"`), `mod.rs`. Run `cargo test --locked`, then compile `darwin-arm64`, `linux-x86_64` (`musl` via `ubuntu@100.87.73.108` or CI), and `windows-x86_64`, updating `bin/` + `plugins/tdq-workflow-agy/bin/` + `bin-versions.json`.
5. **Sync Rules, Skills, Agents & Patch Constants:** Update `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}` identically with `tools/patches/agy_manifests.py`; sync `skills/**` <-> `plugins/tdq-workflow-agy/skills/**` (`product-discovery.md`, `expert-personas.md`, updated `SKILL.md`s & refs) and `agents/tdq-reviewer.md` <-> `plugins/tdq-workflow-agy/agents/tdq-reviewer.md`; run `i18n_check.py` & `tdq lint` (`0` findings).
6. **Re-Lock Token Budget & Master Portal:** Regenerate `docs/tdq/token-budget.json` (on `.venv-tokens` host), copy LF-identical to `scripts/defaults/token-budget.json` and `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, bump version across all 9 version locations, run `tdq archify sync-master` (`0` gaps), and run `tdq_meta_gate.py --files ...` + `pytest` / `unittest`.
