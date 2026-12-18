# QC Evidence — T3.1 & T3.2 (Package A: Friendly Concise Voice)

Date: 2026-12-19 · Request: `2026-12-19-0058-fix-tdq-friendly-concise-voice` · Branch: `feat/fix-tdq-friendly-concise-voice`

## 1. T3.1 — `TDQ_LOG=0/1` & Calque `--warn` Verification

- Command: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v21_trinh_bay.py -q`
  - Result: **`19 passed in 8.29s`** (`exit 0`).
- Direct parity probe on temp `docs/tdq/reports/2026-12-19-9999-calque-clean.md` containing `"cặp cờ kho khóa giả lập"`:
  - `rust_log0_warn0`: `rc=0`, `stdout=0 B`, `stderr=0 B`
  - `python_log0_warn0`: `rc=0`, `stdout=0 B`, `stderr=0 B`
  - `rust_log0_warn1`: `rc=0`, `stdout=451 B` (2 `[WARN]` lines), `stderr=0 B`
  - `python_log0_warn1`: `rc=0`, `stdout=451 B` (2 `[WARN]` lines), `stderr=0 B`
  - `rust_log1_warn0`: `rc=0`, `stdout=0 B`, `stderr=826 B` (ISO-8601 UTC + 2 `[WARN]` lines)
  - `python_log1_warn0`: `rc=0`, `stdout=0 B`, `stderr=826 B` (ISO-8601 local + 2 `[WARN]` lines)
  - `rust_log1_warn1`: `rc=0`, `stdout=451 B`, `stderr=826 B`
  - `python_log1_warn1`: `rc=0`, `stdout=451 B`, `stderr=826 B`
  - Assertion: `CALQUE_LOG_PARITY=OK`.
- Note on path scoping: non-`docs/tdq/reports/` paths intentionally skip report-only `R16`/`R18`/calque checks (`0 B` stdout/stderr under `TDQ_LOG=0`).

## 2. T3.2 — Regression Suite Summary

- Targeted Python regression (15 suites, `env -u TDQ_LOG`): **`213 passed in 17.82s`** (`exit 0`).
- Rust crate (`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet`):
  - Unit tests: **`261 passed; 0 failed`** (`6.17s`)
  - Integration tests: **`6 passed; 0 failed`** (`0.01s`)
  - Doc tests: **`0 passed; 0 failed`**
- Plugin script sync (`scripts/sync_plugin_scripts.py --check`): **`0 drift item(s)`** (`exit 0`).
- Token budget lock (`scripts/token_budget.py --kiem`): **`checked=16 findings=0`** (`exit 0`).
- English source gate (`scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/`): **`0 Vietnamese line(s) in 37 file(s)`** (`exit 0`).
- Bytecode check: 2 `.pyc` files generated in `scripts/__pycache__/` (`tdq_rust_cli.cpython-312.pyc`, `utf8_io.cpython-312.pyc`, timestamp `02:06`) were removed -> **`PYC_COUNT_AFTER=0`** (`0` in `plugins/`).

## 3. Historical Reports Parity (`Q6` — `docs/tdq/reports/`, 243 files)

- Command: `PYTHONDONTWRITEBYTECODE=1 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/reports/`
  - Result: `exit 1` — **241/243** pass with `0` violations; **2 pre-existing** November reports fail `[R16]`:
    1. `docs/tdq/reports/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md:6` (`48 words > 35`)
    2. `docs/tdq/reports/2026-11-29-2036-trien-khai-agy-native-v2.md:7` (`50 words > 35`)
  - Baseline comparison against pre-Package-A backup binary (`/Users/tdq/.gemini/antigravity/plugin_data/tdq-workflow-agy/backups/20261219-020533/bin/tdq-dispatch-darwin-arm64`):
    - **`ALL_243_EXACT_MATCH= True`** (`BAK rc=1 lines=2`, `NEW rc=1 lines=2`, `NEW_STDERR_BYTES=0`).
  - Under `TDQ_LOG=1`, new calque soft warnings surfaced truthfully on historical prose (non-blocking, `0` new violation(s)):
    - `2026-12-14-1611-tdq-v280-upgrade-eval.md` (`móc kiểm tra`)
    - `2026-12-15-0330-tdq-perf-optimization.md` (`bản chạy gốc nhanh`)
    - `2026-12-15-2216-lech-spec-noise-rca.md` (`móc kiểm tra`)
    - `2026-12-16-0456-fix-macos-chrome-keychain-popup.md` (9 hits including `cặp cờ kho khóa giả lập`, `kho khóa giả lập`, `chuỗi khóa mặc định`)
  - Logged honestly as `lech_spec` `Q6` (leaving historical reports untouched per `T3.2` scope).

## 4. T2.2 Runtime & Install Verification

- `scripts/tdq_simulate_verify.py --json`: `T1..T6` all `PASS`, `errors: []`, `tavily_primary: PASS`, `rtk_rg: PASS`, `archify: PASS` (156,583 B), `rust_binary` hooks `3.07–3.67 ms`.
- `tools/install_agy_plugin.py --backup`: `126` files installed, backup at `/Users/tdq/.gemini/antigravity/plugin_data/tdq-workflow-agy/backups/20261219-020533`, Caveman preserved (`['chrome-devtools', 'tavily-primary']`), `rtk 1.2.1` + `rg` ready.
- Live CLI: `/Users/tdq/.local/bin/tdq --version` -> `tdq-dispatch 2.9.0 (75058383)`.
- `tests/test_core_behavior_recovery.py tests/test_rust_parity_doc_lint.py -q`: **`16 passed in 3.47s`**.
- Open `lech_spec`: `id=1` (`HUB` backup on `tools/patches/agy_manifests.py`), `id=2` (`Q5` Tailscale Linux/Windows SSH & musl linker fallback), `id=3` (`Q6` 2 pre-existing Nov R16 hits).

## 5. Independent Ultra QC (`tdq-qc-tester` & `tdq-reviewer`)

Independent re-verification ran after final edits on branch `feat/fix-tdq-friendly-concise-voice` with `env -u TDQ_LOG PYTHONDONTWRITEBYTECODE=1`, using the release binary `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64` against pure Python (`TDQ_RUST_CLI=0`).

### DoD Matrix (`Q1..Q6`)

| Item | Command / Check | Verified Output Excerpt | Status |
|---|---|---|---|
| **Q1** | `pytest tests/test_agy_v2_budget.py tests/test_voice_rules_budget.py -q && scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/` | `9 passed in 0.09s`; `0 Vietnamese line(s) in 37 file(s)`; `AGENTS=2120 B`, `domain-chat-voice.md=774 B`, `rules total=8259 B`, `always_on=3211 B` (all under caps) | `PASS` |
| **Q2** | `scripts/token_budget.py --kiem && pytest tests/test_core_behavior_recovery.py tests/test_voice_skills_examples.py -q` + 3-copy LF hash | `kiem checked=16 findings=0`; `13 passed in 0.84s`; 3 `token-budget.json` copies identical LF (`2530 B`, `sha256=7a6ba281...868e`) | `PASS` |
| **Q3** | 12-suite pytest (`test_agy_v2_budget.py` .. `test_voice_lint_parity.py`) | `184 passed in 9.92s` (`0 failed`) | `PASS` |
| **Q4** | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --quiet && pytest tests/test_voice_lint_parity.py tests/test_tdq_log_rust_cli.py -q` + release-binary probes | Cargo `261 passed` unit + `6 passed` integration + `0` doc (`0 failed`); pytest `18 passed in 6.39s`; `COMMON_TECH_NOUNS` `96/96` & `CALQUE_WARNINGS` `8/8` exact Rust/Python match | `PASS` |
| **Q5** | `tools/build_agy_plugin.py --verify && tdq archify status --json` + 3-dir SHA256/metadata + live plugin comparison | `targets_verified: 4`, `status: "OK"`; archify `status="current"`, `required=133 covered=133 gaps=0 spine_errors=0`; all 3 `bin/` dirs + `SHA256SUMS` + `bin-versions.json` match; `/Users/tdq/.local/bin/tdq --version` -> `2.9.0 (75058383)`; live plugin matches 126/126 files (`hooks.json` POSIX cmd + `mcp_config.json` `caveman-npx` install templates expected; `bin/tdq-dispatch` matches `darwin-arm64`) | `PASS` (waiver `lech id=2`) |
| **Q6** | `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/reports/` vs backup `20261219-020533` + `sync_plugin_scripts.py --check` | `243` `.md` reports: `EXACT_MATCH=True` (`rc=1`, `0 B` stderr muted, exact same 2 Nov `[R16]` lines, `0` new regressions); `TDQ_LOG=1` emits `12` soft `[WARN]` calque lines with identical stdout; `0 drift item(s)`; `skills/` (`21`) & `agents/` (`4`) mirrors match byte-for-byte | `PASS` (waiver `lech id=3`) |

### Edge-Case Probes & Anti-Shortcut Audit

- **Release binary (`tdq-dispatch-darwin-arm64`) vs pure Python (`TDQ_RUST_CLI=0`):**
  - `--warn` stripping: `--warn <missing.md>` -> `rc=2`, `⚠️ not found` (identical, no `DELEGATE_EXIT=20` leak); `--warn` alone -> `rc=2` usage; `--warn --no-such-flag` -> `rc=2`, `⚠️ not found: --no-such-flag`; `--help` -> exact verbatim match including `--warn`.
  - Calque logging on temp `docs/tdq/reports/2026-12-19-9001-calque.md`: `TDQ_LOG=0` -> `0 B` stderr (`stdout=0 B` without `--warn`, `439 B` with `--warn`); `TDQ_LOG=1` -> `796 B` ISO-8601 stderr (`stdout` identical); out-of-scope `random-note.md` -> `rc=0`, `0 B` stdout/stderr.
  - Non-exempt backticks in Zone 1: `scripts/demo.py` (`/`), `run_check()` (`()`), `--dry-run` (`--flag`), and `` `a` `b` `c` `d` `` all still trigger `rc=1` with exact stdout parity between release Rust and pure Python; 14-item tech-noun sample (`Chrome`..`HTML`, incl. `mock keychain`) returns `rc=0`, `0 B`.
- **New test files audit (`tests/test_voice_*.py`):** All 4 suites contain concrete assertions (no `assert True` or mocked-out core logic). `test_voice_lint_parity.py` genuinely forces `TDQ_RUST_CLI=0` for Python and runs the compiled Rust binary. `r18_calque_warnings` is 27 lines in Rust (`vi_prose.rs:637`) and 26 lines in Python (`doc_lint.py:2777`), cleanly within `<= 50` LOC/fn.
- **Bytecode & git boundary:** `0` `.pyc` files before audit; 3 transient `.pyc` created under `tools/patches/__pycache__/` during one audit probe were removed, re-verified `0` `.pyc` across `plugins/`, `scripts/`, `tools/`, `tests/`. `git status -s plugins/` shows only the intended modified/new Package A files (no stray `build_agy_plugin.py` artifacts).
- **Hook/guidance contracts:** `gate_guidance.json` has `24` codes, max `[TDQ:<code>] <model_hint>` length `146 <= 160`. Diffs on `session_start.rs`, `pre_tool_use/mod.rs`, `storage.rs`, and `tdq_state_render.py` preserve required markers (`[TDQ:CHAT-INTERVIEW]`, `Pure Visual Markdown Tables`, `đợt này phân/mở thêm`, `{done}/{total}`) while removing raw-tag echoing and telegraphic hints.
- **Waivers verified truthful (`tdq state lech list`):**
  - `id=1` (`HUB`): backup ref logged for `tools/patches/agy_manifests.py`.
  - `id=2` (`Q5`): `tdq-dispatch-linux-x86_64` unchanged since `b6ba8ac0` and truthfully labeled `tdq-dispatch 2.9.0 (c9eabb97)` in `bin-versions.json` (`darwin-*` at `75058383`, `.exe` at `75058383+pkgA-gnu`).
  - `id=3` (`Q6`): 2 pre-existing Nov `[R16]` findings (`2026-11-28-1257`, `2026-11-29-2036`) match backup binary byte-for-byte.

### Non-Blocking Findings

- `LOW` — Pre-existing generator drift outside this diff: `generate_two_tier_rules()` emits `lang-python.md` (`528 B`) and `lang-sql-migration.md` (`293 B`) vs untouched `plugins/tdq-workflow-agy/rules/` (`555 B` and `310 B`, total `8215 B` gen vs `8259 B` plugin, both `<= 9200 B`). Repro: diff `generate_two_tier_rules(tmp_path)` against `plugins/tdq-workflow-agy/rules/`. Refs: `tools/patches/agy_manifests.py:182,207`.
- `LOW` — Automated coverage gap (manually verified PASS above): `tests/test_voice_lint_parity.py` targets `target/debug/tdq-dispatch` and omits direct test cases for `()`, `--flag`, and `--warn` + missing/bad flags. Refs: `tests/test_voice_lint_parity.py:10,78`.
- `LOW` — Pre-existing untracked `*.lock` and `2026-12-14` eval files remain in workspace `git status`, unrelated to `plugins/tdq-workflow-agy/`.

**VERDICT: PASS**

## 6. Cross-OS Rebuild & Real Verification (Linux `musl` & Windows `MSVC`)

User authorized real SSH build and verification on both Tailscale hosts via password auth (`expect`, no credentials saved to repo). Result: **`4/4` binaries are now freshly rebuilt from `75058383`** and synced identically across `hooks/rust/tdq-dispatch/prebuilt/`, `bin/`, and `plugins/tdq-workflow-agy/bin/`.

| Target | Host & Toolchain | Version & SHA-256 | Test & Runtime Evidence |
|---|---|---|---|
| `tdq-dispatch-darwin-arm64` | Local macOS (`aarch64-apple-darwin`) | `2.9.0 (75058383)` · `b3991608...c0e3a` | `261+6` cargo PASS; live plugin installed (`126` files) |
| `tdq-dispatch-darwin-x64` | Local macOS (`x86_64-apple-darwin`) | `2.9.0 (75058383)` · `755f1a75...305e5` | `build_agy_plugin.py --verify` OK (`targets_verified: 4`) |
| `tdq-dispatch-linux-x86_64` | `tdq-NUC12DCMv7` Ubuntu (`rustc 1.100.1`, static `musl`) | `2.9.0 (75058383)` · `6ef6b8dd...768d5` (`5.2 MB`, `statically linked`) | Build `44.41s`; cargo `261` unit (`0.64s`) + `6` integration (`0.00s`) PASS; `LINUX_PARITY_PROBE=OK`; hooks: `SessionStart 0.23 ms`, `PreToolUse 2.67 ms`, `Stop 0.18 ms`; temp dirs cleaned |
| `tdq-dispatch.exe` | Windows build `10.0.26100.7840` (`rustc 1.99.0`, native `x86_64-pc-windows-msvc`) | `2.9.0 (75058383)` · `95efdb1a...952cd` (`4.6 MB`) | Build `2m 11s`; cargo `259/260` unit PASS (`1` pre-existing NTFS POSIX-bit assertion in `state_cmd/tests.rs:622`: left `100644`, right `100755`, unrelated to Package A); `WIN_PARITY_PROBE=OK`; hooks: `SessionStart 0.95 ms`, `PreToolUse 2.36 ms`; temp dirs cleaned |

- Bundle & sync re-verified after 4/4 update:
  - `tools/build_agy_plugin.py --verify`: `status: "OK"`, `targets_verified: 4`.
  - `scripts/sync_plugin_scripts.py --check`: `0 drift item(s)`.
  - `tools/install_agy_plugin.py --backup`: `126` files installed, backup at `/Users/tdq/.gemini/antigravity/plugin_data/tdq-workflow-agy/backups/20261219-024323`, Caveman preserved, `rtk 1.2.1` + `rg` ready.
  - `scripts/tdq_archify.py sync-master` + `tdq archify status --json`: `status: "current"`, `required=133 covered=133 gaps=0 spine_errors=0`.
- Note on `lech id=2` (`Q5`): technically **resolved** (all `4/4` binaries freshly rebuilt and tested on real Linux + Windows). Kept untouched in `state.json` for user confirmation alongside `#1` (`HUB`) and `#3` (`Q6`).
- Pre-existing Windows test finding (`LOW`, outside Package A): `cli::state_cmd::tests::test_hub_backup_isolated_index_exec_mode_brand_new_and_1file_lech_bac_rollback` expects POSIX `100755` on NTFS (`src/cli/state_cmd/tests.rs:622`).

**UPDATED CROSS-OS VERDICT: PASS (4/4 targets rebuilt & verified)**
