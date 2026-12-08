# Phase `spec` Quality, Speed & Parity Audit (`w3-spec`)

Date: 2026-12-08 · Scope: Read-only audit of Phase `spec` (`tdq-spec`, `doc_lint`, `tdq_archify` / `archify_*`, and Rust CLI parity in `tdq-dispatch`).

---

## 1. Spec Quality Gates: High-Value Checks vs Busywork / False Positives / Bugs

| Gate / Section | Implementation (`file:line`) | High-Value Bug Prevention | Busywork, False Positives, Gaps, or Bugs |
|---|---|---|---|
| **Zone 1 vs Zone 2 (`R16`, `R18`)** | `skills/tdq-spec/SKILL.md:15`; `skills/tdq-spec/references/spec-template.md:3`; `scripts/doc_lint.py:1648-2191`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:1706-2548` | Prevents wall-of-text callouts (`>120w`), run-on sentences (`>35w`), dense raw paths/functions/flags in prose, and hollow phrases (`"cải thiện hiệu năng chung"`). Across all 10 recent specs (`>= 2026-11-30`), 100% pass R16/R18 with `0` `allow` waivers (`0.00–0.73` backticks/100w). | **1) Rule conflict with Brief verbatim copy:** `tdq-spec/SKILL.md:10`, `interview.md:30`, and `analyze-research.md:111` tell the agent to copy Brief `Mặt LOẠI` *verbatim* into Spec `§1`, yet R18 enforces `<=3` backticks/100w + `0` raw paths/flags on `§1` (`doc_lint.py:1842`). In 3 of 5 `2026-12-*` briefs with backticked `Mặt LOẠI` (`2026-12-02-0129`, `12-02-1329`, `12-04-1041`), verbatim copy yields **11.1–16.7 backticks/100w** (up to 34 backticks & 3 raw paths), failing R18 and forcing manual Vietnamese paraphrasing.<br>**2) Template-vs-linter trap in `§3d`:** `spec-template.md:94` templates `` `<Khái niệm A>`: <giải thích> `` with backticks inside `§3d`, which sits in R18 Zone 1 (`doc_lint.py:1842`), blowing the `3/100w` cap if 3+ terms are backticked.<br>**3) R16/R18 English callout mismatch:** `R18` accepts `> **Plain summary:**` (`doc_lint.py:1832`, `doc_lint_cmd.rs:2443`), while `R16` rejects it (`> **Tóm tắt dễ hiểu:**` only at `doc_lint.py:1661`, `doc_lint_cmd.rs:1800`). |
| **`R14` (`Đo trước` + `Dự phòng nếu trượt`)** | `scripts/doc_lint.py:1505-1646`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:954-1174`; `scripts/tdq_state.py:2586-2611` | Enforced at `approve spec`; forces prior measurements before inventing numeric SLA/budget thresholds (`175/451` `§6` rows across 77 specs `>= 2026-11` triggered R14; `0`/`1` presence checks stay exempt at `doc_lint.py:1541`). | **1) Trivial falsifiability:** `re.search(r"\d", do)` (`doc_lint.py:1579`, `doc_lint_cmd.rs:1098`) accepts any digit (including unverified estimates), while `78/451` rows put `—` in `Đo trước` by phrasing `PASS` without units/comparators.<br>**2) Unit false-positives:** `R14_DON_VI` (`doc_lint.py:1519`) flags non-SLA counts like `2 dòng` or `>= 2 test`.<br>**3) Gate asymmetry:** `approve spec` runs R14 + Archify, never running R8/R10/R11/R16/R18/R19 (those only run on `tdq lint` / `tdq finish`). |
| **`R19` (`§1b` + empty `§7`)** | `scripts/doc_lint.py:2196-2386`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:2550-2810` | Empty `§7` (`_r19_check_7`) genuinely prevents unclosed `?` product ambiguities from leaking into `plan` (`tdq-spec/SKILL.md:17`). | **1) `§1b` busywork:** Repeats Brief `### Lộ trình` (`analyze-research.md:116-121`) verbatim and hardcodes Vietnamese `CÓ`/`BỎ` (`doc_lint.py:2206`, `doc_lint_cmd.rs:2694`), breaking `--lang en` specs.<br>**2) Confirmed self-waiver bug:** `_r19_has_file_waiver` (`doc_lint.py:2249`, `doc_lint_cmd.rs:2616`) matches `<!-- spec-skip-r19 -->` *inside inline backticks*, causing `docs/tdq/spec/2026-12-01-1546-restore-tdq-core-behavior.md:122` to silently waive R19 (`file_waiver=True`). |
| **`R8` (`§3b` B0 verdict copying)** | `scripts/doc_lint.py:336-392, 1385-1422`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:528-604, 2910-2931` | Useful ONLY for `DÙNG` rows via `tdq lint --pair` (verifies Plan has `Dùng/Để/Ra/Kiểm/Không dùng cho` blocks). | **1) Copying overhead:** Across 77 specs `>= 2026-11`, `427` `§3b` rows = `136 DÙNG (31.9%)`, `192 NỀN (45.0%)`, `99 KHÔNG (23.2%)`. Re-copying `NỀN`/`KHÔNG` from Brief `### Năng lực dùng được` is busywork (`68.1%` of rows).<br>**2) English spec breakage:** `cells[2].lower() == "phán quyết"` (`doc_lint.py:364`, `doc_lint_cmd.rs:547`) and Vietnamese-only verdicts/reasons cause English `--lang en` specs with `| Skill | Source | Verdict |` to fail R8 on the header row itself! |
| **`R10` (`§2b` module grounding)** | `scripts/doc_lint.py:432-499`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:641-712`; `scripts/tdq_plan_scaffold.py:308-432` | Intended to force LSP/Grep/Graphify boundary checks before `plan` splits tasks. | **Paper tiger / unconsumed section:** R10 only checks heading prefix `"2b. ranh giới module"` (`doc_lint.py:440`, `doc_lint_cmd.rs:703`) — not table rows, file existence, or English headings. Worse, `tdq plan --from-spec` / `--verify-plan` parses **`§3c`**, NOT `§2b` (`tdq_plan_scaffold.py:313,426`; `plan_cmd.rs:947`), leaving `§2b` duplicating Brief's `Bản đồ vùng chạm` and Spec `§2`/`§3c`. |
| **`R11` (No test commands in spec)** | `scripts/doc_lint.py:501-537`; `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs:714-763` | Prevents sealing brittle `tests/test_*.py` / `-k` paths inside `spec_sha256`. | Scans fenced ``` blocks (no `in_fence` guard at `doc_lint.py:529`, `doc_lint_cmd.rs:736`) and accepts *any* `allow Rx` comment rather than specifically `allow R11` (`doc_lint.py:530`, `doc_lint_cmd.rs:737`). |

---

## 2. Speed, Tool-Call & Token Burn Audit (Archify BA, CLI, Gates)

### 2.1 Empirical Phase `spec` Telemetry (`docs/tdq/timing.jsonl`, `n=18` v2.x specs `>= 2026-11-29`)
- **Wall clock (`n=18`)**: median **`758.0s` (12.6 min)**, mean **`1,441.0s`**, min `37.0s`, max `8,230.0s` (includes unattributed user pause at the Spec plain-chat approval gate).
- **Tool wait (`tool_call_seconds`, `n=15` with data)**: median **`112.0s`**, mean **`159.5s`**, max `467.0s`.
- **Archify Drill-Down tool tax (`>= 2026-11-30`)**:
  - `build` specs with Archify Drill-Down (`n=6`: `11-30-1607`, `12-01-0029`, `12-01-1116`, `12-01-1546`, `12-03-1818`, `12-04-1041`): `tool_call_seconds` = `222s, 112s, 239s, 262s, 197s, 170s` -> **median `209.5s`**.
  - `investigate` specs waiving Archify (`n=3`: `12-02-0129`, `12-02-1329`, `12-03-2228`): `tool_call_seconds` = `58s, 88s, 53s` -> **median `58.0s`** (**3.6x faster** tool execution).

### 2.2 Per-Spec Artifact Size & Token Burn (`>= 2026-11-30`)
Measured across 10 specs `>= 2026-11-30` (7 with `preview-drilldown.json`):
- **`docs/tdq/spec/<slug>.md`**: `154–238` lines (avg `190L`), `19.9–42.4 KB` (avg `27.1 KB` ≈ **~6.8k output tokens**).
- **`docs/tdq/artifacts/<slug>/preview-drilldown.json`** (`n=7`): `245–1,086` lines (avg `715L`), `18.3–49.1 KB` (avg `32.4 KB` ≈ **~7.4k output tokens**, peaking at **~11.2k tokens** in `2026-12-04-1041`). **Authoring `preview-drilldown.json` burns more output tokens than the entire Spec Markdown itself.**
- **Zero reuse in `report-drilldown.json`**: In **4 of 6** completed build requests (`2026-12-01-0029`, `12-01-1116`, `12-01-1546`, `12-05-2236`), `report-drilldown.json` (`11.7–33.2 KB`) has **`0` shared `node_id`s** with `preview-drilldown.json` — the full JSON graph is authored twice from scratch (`spec` + `report`).
- **3 redundant visual representations in one phase**: `build` specs write Mermaid in `§2c`, a Before/After table in `§2c` (`spec-template.md:55-73`), `preview-drilldown.json` (`archify-ba.md:11-16`), AND another Mermaid + summary in the plain-chat gate (`tdq-spec/SKILL.md:27`).
- **Broken `archify-ba.md:9` pointer**: Instructs `"Read the installed Archify SKILL.md and the selected schema/example"`, which does not exist in `skills/` or `~/.gemini/antigravity/builtin/` (`render_drilldown_standalone` is pure Python at `tdq_archify.py:1846`, `archify_portal.py:1530`), forcing extra search/read calls into `archify_registry.py`/`archify_portal.py` or old 23–49 KB candidates to infer the JSON schema.

### 2.3 CLI Latencies, Whole-Repo Manifest Tax & Redundant Calls (`TDQ_LOG=0`)
Measured on macOS arm64 (`./bin/tdq-dispatch-darwin-arm64` vs `python3 -B -X utf8`):
- `tdq lint <spec>`: Rust **`10.2 ms`** vs Python **`38.3 ms`**.
- `tdq archify render --type drilldown` (without `--document`): **`58.5 ms`** (Rust passthrough -> Python) vs `52.9 ms` direct Python.
- `archify-hash --project . --json`: **`321.2 ms`** to walk/SHA-256 all ~1,085 non-excluded repo files.
- `tdq archify verify`: Rust **`15.1 ms`** vs Python **`194.7 ms`** (12.9x faster), **but** when stale it dumps **`149,377 B`** to stdout!
- `tdq doc url --no-start`: Rust **`3.4 ms`** (cold start delegates exit `20` at `doc_cmd.rs:642` to Python daemon).
- `tdq finish --dry-run`: Rust **`2.9 ms`**.

**Structural CLI friction in `tdq-spec/SKILL.md:18-31`**:
1. **Whole-repo manifest bloat (`tdq_archify.py:1769-1778`)**: `_deliver_render_manifest` calls `source_fingerprint(project_root)` with no target scoping even for `--evidence-kind planned`. Every `*-preview.manifest.json` is **`191–282 KB`** (`1,043–1,519` files in both `source_paths` and `source_files`). Any unrelated edit or CRLF/LF change anywhere in the repo marks the spec preview `stale` (`archify_artifacts.py:821-830`, `state_cmd.rs:1909-1913`), blocking `approve spec`!
2. **Redundant tool-call chain (~12–16 tool calls cleanly; ~16–22 with retries)**:
   - Step 3 runs `tdq lint` -> Step 4 runs `archify render` (`archify-hash` 1,085 files) + `archify verify` (re-checks 1,085 files immediately!) -> Step 5 runs `state set spec_file` + `doc url` + `finish --files ... --phase spec`.
   - `finish_cmd.rs:969-989` (`tdq finish`) *redundantly* re-runs `doc_lint` on `spec.md`, re-sets `phase=spec` (already `spec`), re-walks `docs/architecture/manifest.json` (`step_archify`), and re-runs `doc url --no-start` (yet cannot replace `tdq doc url` because `--no-start` at `finish_cmd.rs:916` skips cold daemon startup).
   - On approval, `tdq state approve spec` + `tdq state set phase=plan` costs 2 more CLI calls, and `approve spec` **always** delegates to Python (`state_cmd.rs:2025,2326`) and re-hashes all 1,085 files a 3rd/4th time.
3. **Plain-chat gate (`SKILL.md:27`, `R17`)**: Prevents `[TDQ:APPROVE]` popup collisions cleanly, at the cost of a mandatory human round-trip stop before `plan` (unlike `quick`, which merges brief + mini-plan into 1 chat gate).

---

## 3. Cross-Artifact Duplication & Python ↔ Rust Parity Gaps

### 3.1 Duplication Across `brief/<slug>.md`, `spec/<slug>.md`, and `plan/<slug>.md`
| Concept | Brief (`analyze-research.md:93-125`) | Spec (`spec-template.md:6-118`) | Plan (`plan-template.md:9-103`) | Waste / Drift Impact |
|---|---|---|---|---|
| **Roadmap (`Lộ trình`)** | `### Lộ trình` (3 rows) | `## 1b. Lộ trình` (exact 3 rows, R19-enforced) | — | Copied verbatim; R19 forces re-stating Brief decisions. |
| **Capabilities (`B0`)** | `### Năng lực dùng được` | `## 3b. Năng lực & công cụ` (R8-enforced) | `- Dùng:/Để:/Ra:/Kiểm:/Không dùng cho:` (`--pair` R8) | 68.1% of `§3b` (`NỀN`/`KHÔNG`) copied from Brief without downstream consumer. |
| **Scope (`In / Out`)** | `### Phạm vi đã chốt` (`Mặt CHỌN`/`Mặt LOẠI`) | `## 1. Mục tiêu & phạm vi` | `Ngoài phạm vi: GIỮ NGUYÊN` per task | Verbatim `Mặt LOẠI` copy breaks R18 when Brief uses backticks/paths. |
| **Module / File Map** | `## Hiểu & kiến thức` touch table | `## 2b. Ranh giới module` (R10) + `§2` + `§3c` | `Ownership Map` + `Chạm:` | `§2b` is ignored by `tdq plan --from-spec`, which parses `§3c` (`tdq_plan_scaffold.py:426`). |
| **Before -> After** | — | `§2c` Mermaid + table + `preview-drilldown.json` | `## Thiết kế Trước vs Sau` (`plan-template.md:47-52`) | 4th copy of Before/After across 2 phases (`plan` already links spec HTML). |
| **DoD / QC Matrix** | — | `## 6. QC & Definition of Done` (`Q1..Qn`) | `## Definition of Done` (`- [ ] Q1..Qn`) | Copied verbatim from `§6` to Plan DoD (`plan-template.md:100`). |

### 3.2 Python vs Rust Parity & Staleness Gaps
1. **`tdq state approve spec` ALWAYS falls back to Python (`state_cmd.rs:2018-2026, 2325-2331`)**: `spec_needs_r14_delegate` returns `DELEGATE_EXIT` (20) whenever `## 6.` appears in the spec (100% of full specs!), even though `doc_lint_cmd::r14_loi` (`doc_lint_cmd.rs:1128`) is already implemented in Rust! Rust also discards `--bo-qua-do` (`state_cmd.rs:2331`).
2. **`state_cmd.rs` duplicates & under-implements `archify_status.rs` (`state_cmd.rs:1810-1916` vs `archify_status.rs:486-930`)**:
   - `state_cmd.rs:1812-1816` (`archify_source_fingerprint`) delegates exit `20` whenever `source_paths` is non-empty (100% of manifests rendered by `tdq_archify.py:1777`), ignoring `archify_status.rs`'s cached `explicit_paths` support (`archify_status.rs:230-303, 486`).
   - `state_cmd.rs:1833` omits `_check_doc_path_matches_manifest` (`archify_status.rs:843`, `archify_artifacts.py:1043`).
3. **Stale CLI guidance in BOTH `state_cmd.rs` and `tdq_state.py`**:
   - Archify gate refusal (`state_cmd.rs:2046`, `tdq_state.py:2636`) still prints legacy `python3 scripts/tdq_archify.py render ... --type architecture` instead of `tdq archify render --type drilldown ...`.
   - `ROW_SPEC` (`state_cmd.rs:89-95`, `tdq_state.py:1595-1603`) still prints `"Present a spec summary of at most 50 lines in chat"` (obsoleted by `2026-11-30-1607`) and legacy `python3 scripts/tdq_state.py` commands instead of `tdq`.
4. **`archify render` / `sync-master` Python-only (`archify_status.rs:1738, 1768`)**: `archify_status.rs` handles only `status` and `verify` (note: lacks `--repo-root` flag alias accepted by `render`), delegating `render` to Python.
5. **`doc_lint.py` vs `doc_lint_cmd.rs` parity / shared edge bugs**:
   - **Rust vs Python divergence**: `r19_has_skip` in Rust (`doc_lint_cmd.rs:2555-2557`) uses `.is_some_and(...)` so zero-space `<!-- spec-skip-r19-->` returns `false`, while Python (`doc_lint.py:2201`) returns `True`. `doc_lint_cmd.rs:3011` delegates unknown flags (e.g. `--help`) to Python (`doc_lint.py:2433`), which fails with `not found: --help`.
   - **Shared bugs in both**: `_r19_has_file_waiver` matches `<!-- spec-skip-r19 -->` inside backticks (`doc_lint.py:2249`, `doc_lint_cmd.rs:2616`); `rule_r11` lacks `in_fence` check and matches any `allow Rx` (`doc_lint.py:529-530`, `doc_lint_cmd.rs:736-737`); `spec3b_rows` splits on `|` without handling `\|` (`doc_lint.py:363`, `doc_lint_cmd.rs:542`).
   - **i18n broken for `--lang en` specs**: `rule_r8` (`"phán quyết"`, `DÙNG/KHÔNG/NỀN`), `rule_r10` (`"2b. ranh giới module"`), `rule_r16` (`"Tóm tắt dễ hiểu:"`), and `rule_r19` (`CÓ`/`BỎ`) all fail English specs despite `R14` and `R18` supporting English aliases.

---

## 4. Prioritized Optimizations (Spec Phase)

| Rank | Optimization | Impact (Speed / Tokens / Quality) | Risk / Effort |
|---|---|---|---|
| **P0-1** | **Scope `spec` preview manifest to referenced files (or doc+candidate only) when `--evidence-kind planned`** (`tdq_archify.py:1769-1778`) | Eliminates `191–282 KB` manifests hashing 1,085 unrelated files, stops false `stale` blocks at `approve spec`, cuts `149 KB` verify error dumps, saves ~320ms/render. | Low / Small |
| **P0-2** | **Wire `doc_lint_cmd::r14_loi` + `archify_status::verify_document_and_manifest` directly into `state_cmd.rs` `approve spec`** (`state_cmd.rs:1810-2077, 2325`) & auto-advance `phase=plan` on `approve spec` | Eliminates Python fallback (`exit 20`) on every `approve spec` + saves 1 CLI round-trip (`set phase=plan`); fixes missing `document_path` check and stale `--type architecture` / `ROW_SPEC` hints. | Low / Small |
| **P0-3** | **Compact / Schema-guided `preview-drilldown.json` + reuse into `report-drilldown.json`** (`archify-ba.md`, `archify_portal.py`, `archify_registry.py`) | Add an inline canonical minimal drilldown JSON example in `archify-ba.md` (remove dead `Archify SKILL.md` ref); cap spec preview to `L1->L2` summary (`<= 4–6` nodes, relaxing leaf `summary`/multi-node `sub_flow` requirements for `--evidence-kind planned` or generating `preview-drilldown.json` scaffold from `§2b`/`§3c` via `tdq archify scaffold`). **Saves ~4,000–8,000 output tokens + 1–2 retries per spec**, and enables updating preview -> report rather than rewriting 0-overlap JSONs. | Medium / Medium |
| **P1-1** | **Eliminate `brief` <-> `spec` duplication & fix `Mặt LOẠI` vs `R18` collision** (`tdq-spec/SKILL.md`, `spec-template.md`, `doc_lint`) | Reference Brief `### Lộ trình` & `NỀN/KHÔNG` rows (or let `§3b` list `DÙNG` + summary row only) instead of copying 68.1% boilerplate; parse/ground `§2b` in `plan --from-spec` or merge `§2b` + `§2` + `§3c` touch table; clarify `Mặt LOẠI` in `§1` as natural prose (or exempt `§1 NGOÀI phạm vi` backticks in R18) and remove backticks from `spec-template.md:94`. | Low / Medium |
| **P1-2** | **Collapse Step 5 (`state set spec_file` + `doc url` + `finish`) into one command (`tdq finish --spec <file> --urls`)** (`skills/tdq-spec/SKILL.md:24-26`, `finish_cmd.rs:916`) | Have `tdq finish --urls` ensure doc server (drop `--no-start` when `--urls` is passed) and auto-register `spec_file` when `--phase spec` + `--files` points to `docs/tdq/spec/*.md`; skips redundant `doc_lint` (if already linted) / no-op `set phase=spec`. Cuts **2 CLI calls** per spec. | Low / Small |
| **P1-3** | **Fix `doc_lint` parity & correctness bugs** (`doc_lint.py` + `doc_lint_cmd.rs`) | Strip `INLINE_CODE` in `_r19_has_file_waiver`; fix Rust `r19_has_skip` (`is_none_or`); add `in_fence` + rule-specific `allow R11` in `rule_r11`; add `--lang en` aliases (`Plain summary` in R16, `Verdict`/`YES`/`SKIP` in R8/R19, `2b. module boundaries` in R10); run R8/R10/R16/R18/R19 inside `tdq state approve spec` (or warn) so broken specs cannot be approved if `tdq finish` was skipped. | Low / Small |
