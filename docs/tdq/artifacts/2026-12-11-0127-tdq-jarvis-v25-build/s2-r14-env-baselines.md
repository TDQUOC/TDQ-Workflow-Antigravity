# Spec Grounding S2: Exact `R14` Numeric Baselines & Mac + Ubuntu (`100.87.73.108`) Readiness

> **Swarm Worker:** `s2-spec-env-r14` · **Request:** `2026-12-11-0127-tdq-jarvis-v25-build` · **Branch/HEAD:** `feat/2026-12-11-0127-tdq-jarvis-v25-build` (`dev@b295c440`)
> **Scope:** Strictly read-only measurements on `/Users/tdq/Documents/TDQ-Workflow-Antigravity` (`darwin-arm64`) and read-only SSH/Tailscale probe of `ubuntu@100.87.73.108`. Zero source/state edits.

---

## Executive Summary (BLUF)

All `Spec §6` `R14` `Đo trước` baselines were measured directly on `darwin-arm64`, alongside a read-only probe of `ubuntu@100.87.73.108`:

1. **Tight Prompt & Token Ceilings:** `plugins/tdq-workflow-agy/rules/AGENTS.md` is **`2,484 B`** (`16 B` below the `2,500 B` cap), total Always-On is **`3,559 / 5,000 B`**, and `skills/tdq-qc-report/references/presentation-standards.md` is **`3,196 / 3,500 tok`** (`304 tok` headroom). `anthropic_tokenizer` and `.venv-tokens` are **absent** on this Mac (`token_budget.py --kiem` passes via SHA-256 lock only).
2. **Routing Baseline Failure (`2/10` PASS):** `tdq domains route` executes in **`3.71 ms` median** (`3.28–6.93 ms` installed CLI; `2.97 ms` median repo Rust binary; `58.50 ms` median Python fallback) — **100% parity** between Rust and Python — but scores only **`2/10` (`20%`)** on the 10 multi-domain/Vietnamese benchmark prompts due to missing v2 packs (`data-analytics`, `finance-quant`, `hardware-iot`, `ai-ml`) and Vietnamese syllable leakage (`pm-ba-content` / `security` / `devops` stealing partial tokens).
3. **Test Runner Split on Mac:** `cargo test --locked` passes **`172/172`** (`167` lib + `5` bin) in **`4.75s`**. System `python3` (`3.12.16`) lacks `pytest` and `PIL`, causing `python3 -m unittest discover -s tests` to hit **`53` loader errors** across the 150 `test_*.py` files (`88` pure `unittest`, `62` `pytest`-style/dependent). However, **`uv run --offline --no-project --with pytest`** (`pytest 9.2.0` + `xdist 3.8.0` cached offline) passes all 6 target Python suites (**`116 passed, 66 subtests` in `10.00s`**) when **`TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64`** is exported (without it, all `10` cases in `test_rust_parity_mcp_budget.py` skip!).
4. **Remote Ubuntu Target Currently Offline (`exit 255`):** `ssh -o BatchMode=yes -o ConnectTimeout=5 ubuntu@100.87.73.108` timed out (`Operation timed out`), corroborated by `Tailscale status`: `100.87.73.108 (ubuntu-nuc-tron2)` is **`offline, last seen 3h ago, tx 47460 rx 0`**. Local Mac can natively compile `darwin-arm64` and `windows-x86_64` (`x86_64-w64-mingw32-gcc` installed), lacks `musl-gcc`/`docker`/`zig`/`gh` for `linux-x86_64`, and lacks `x86_64-apple-darwin` target + `bin-versions.json` — making `--allow-host-only-skew` + CI `.github/workflows/build-rust-hooks.yml` (or waking Ubuntu) essential `Dự phòng nếu trượt` items in `Spec §6`.

---

## 1. Local Mac (`darwin-arm64`) `R14` `Đo trước` Baselines

### 1a. Always-On Prompt Byte Budget (`plugins/tdq-workflow-agy/`)

Measured directly on `plugins/tdq-workflow-agy/` (enforced by `tests/test_agy_v2_budget.py:47-69` and `tests/test_core_behavior_recovery.py:165-177`):

| Surface / File | Exact Bytes | Lines | Cap / Limit | Headroom | Notes |
|---|---:|---:|---:|---:|---|
| `rules/AGENTS.md` | **2,484 B** | — | `<= 2,500 B` | **16 B** | `0` CRLF (`\r\n`); target v2.5 `<= 2,468 B` |
| `skills/tdq-deep/SKILL.md` (`description:`) | 132 B | 30 L (`4,056 B` total) | `<= 100 L` body | — | — |
| `skills/tdq-plan/SKILL.md` (`description:`) | 131 B | 33 L (`4,887 B` total) | `<= 100 L` body | — | — |
| `skills/tdq-qc-report/SKILL.md` (`description:`) | 127 B | 32 L (`4,560 B` total) | `<= 100 L` body | — | — |
| `skills/tdq-setup/SKILL.md` (`description:`) | 135 B | 68 L (`5,060 B` total) | `<= 100 L` body | — | — |
| `skills/tdq-spec/SKILL.md` (`description:`) | 130 B | 35 L (`3,778 B` total) | `<= 100 L` body | — | — |
| **Subtotal — 5 `SKILL.md` descriptions** | **655 B** | — | — | — | — |
| `agents/tdq-explorer.md` (`description:`) | 107 B | (`2,330 B` total) | — | — | — |
| `agents/tdq-implementer.md` (`description:`) | 109 B | (`1,267 B` total) | — | — | — |
| `agents/tdq-qc-tester.md` (`description:`) | 104 B | (`1,051 B` total) | — | — | — |
| `agents/tdq-reviewer.md` (`description:`) | 100 B | (`1,555 B` total) | — | — | Read-only (`NO edit_file\|write_file\|run_command`) |
| **Subtotal — 4 `agents/*.md` descriptions** | **420 B** | — | — | — | — |
| **Total Always-On (`AGENTS + 5 skills + 4 agents`)** | **3,559 B** | — | **`<= 5,000 B`** | **1,441 B** | Verified `2484 + 655 + 420 = 3559` |
| `rules/domain-deep-workflow.md` *(on-demand rule)* | 4,124 B | 21 L | `< 24,000 B` | 19,876 B | — |
| `scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/` | — | — | `0` VI findings | Clean (`exit 0`) | `0 Vietnamese line(s) in 32 file(s)` |

### 1b. `token-budget.json` & Reference File Token Baselines (`12` Files)

Lockfile parity across `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, and `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`:
- **3-copy SHA-256:** All 3 files are byte-for-byte LF identical (`27fe6579924be7425bced5ad4cacbb1da6b9e91a3219712544f300c781ef8145`).
- **`python3 -B -X utf8 scripts/token_budget.py --kiem`:** `exit 0` (`tdq-dispatch cli token-budget: kiem checked=12 findings=0`).
- **Build byte ceiling (`tools/build_agy_plugin.py:463-475`):** All 12 files are well below `< 24,000 B` (max is `11,225 B`).
- **Tokenizer state on Mac:** `anthropic_tokenizer` is **not installed** (`Python 3.12.16`: `ModuleNotFoundError: No module named 'anthropic_tokenizer'`) and `.venv-tokens` does **not** exist (`scripts/token_budget.py` generation exits `3`).

| Reference File (`skills/*/references/*.md`) | Locked Tokens | Size (Bytes) | Density (`B/tok`) | Cap (`R13`) | Headroom (`tok`) | SHA Match & Plugin Mirror |
|---|---:|---:|---:|---:|---:|---|
| **`skills/tdq-qc-report/references/presentation-standards.md`** *(MAX)* | **3,196** | 10,632 B | 3.33 | 3,500 | **304** | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/swarm-orchestration.md` | 3,108 | 11,225 B | 3.61 | 3,500 | 392 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-plan/references/plan-template.md` | 3,039 | 6,991 B | **2.30** | 3,500 | 461 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-spec/references/spec-template.md` | 2,995 | 6,501 B | **2.17** | 3,500 | 505 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/analyze-research.md` | 2,916 | 9,411 B | 3.23 | 3,500 | 584 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/build-quality.md` | 2,865 | 9,859 B | 3.44 | 3,500 | 635 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/soul.md` | 2,755 | 9,654 B | 3.50 | 3,500 | 745 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/interview.md` | 2,615 | 9,260 B | 3.54 | 3,500 | 885 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-deep/references/governance-addons.md` | 2,346 | 7,388 B | 3.15 | 3,500 | 1,154 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-qc-report/references/report-template.md` | 1,995 | 5,776 B | 2.90 | 3,500 | 1,505 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-qc-report/references/qc.md` | 1,971 | 5,471 B | 2.78 | 3,500 | 1,529 | `sha_ok=True`, `plugin_identical=True` |
| `skills/tdq-spec/references/archify-ba.md` | 1,614 | 5,377 B | 3.33 | 3,500 | 1,886 | `sha_ok=True`, `plugin_identical=True` |
| **Total (`12` reference files)** | **31,415** | **97,545 B** | 3.11 avg | `<= 3,500`/file | **Max `3,196`** | All 12 valid & synced |

### 1c. Rust Test Suite Baseline (`cargo test --locked`)

- **Command:** `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- **Toolchain (`darwin-arm64`):** `rustc 1.100.0 (0ef1bc386 2026-11-09)`, `cargo 1.100.0 (3acc79c0c 2026-11-05)`
- **Exit / Wall Clock:** `exit 0`, **`4.75s`** total wall clock (`0.09s` incremental build):
  - `src/lib.rs`: **`167 passed, 0 failed`** (`4.22s`)
  - `src/main.rs`: **`5 passed, 0 failed`** (`0.01s`)
  - `Doc-tests`: `0 tests` (`0.00s`)
  - **Combined:** **`172 passed, 0 failed`**

### 1d. Python Test Suite Runner Baseline on Mac

**Environment Audit:**
- System `python3` (`/Users/tdq/.local/bin/python3`, Python `3.12.16`) has **neither `pytest` nor `Pillow` (`PIL`)** installed (`/usr/bin/python3` also lacks `pytest`).
- Out of **`150`** `tests/test_*.py` files: **`88`** are pure `unittest` modules and **`62`** are `pytest`-style/dependent (`import pytest`, `@pytest.mark`, `tmp_path`, or bare `def test_*()`).
- **`python3 -B -X utf8 -m unittest discover -s tests` (both with and without `-t tests`):** discovers `2,057` test cases with **`53` loader errors** (failing to import `pytest` or `PIL`).
- **`uv` offline cache (`uv run --offline --no-project --with pytest --with pytest-xdist`):** **`pytest 9.2.0`** and **`pytest-xdist 3.8.0`** ARE cached offline! `pytest --collect-only -q tests/` collects **`3,092` tests** across `149` modules with **`1` collection error** (`tests/test_tdq_vision_diff.py:11`: `ModuleNotFoundError: No module named 'PIL'`).

**Measured Timings on the 6 Spec-Critical Python Test Files:**

| Test File | `python3 -B -X utf8 -m unittest` | Offline `pytest` (Default Env) | Offline `pytest` (`TDQ_RUST_BIN=./bin/tdq-dispatch-darwin-arm64`) | Trap / Runner Notes |
|---|---|---|---|---|
| `tests/test_tdq_domains.py` | `18` passed (`0.925s` / `0.98s` wall) | `18 passed, 29 subtests` (`1.09s` / `1.22s` wall) | `18 passed, 29 subtests` | Uses `DOMAIN_IDS` (`8` packs) & `research-rca` |
| `tests/test_state.py` | **Fails** without `PYTHONPATH=tests` (`No module named 'helper'`); with `PYTHONPATH=tests`: `73` passed (`6.236s` / `6.31s` wall) | `73 passed, 37 subtests` (`6.38s` / `6.49s` wall) | `73 passed, 37 subtests` | Fails 4 tests if `TDQ_LOG=0` is set globally (asserts stderr warnings!) |
| `tests/test_agy_v2_budget.py` | `0` tests (`rc=5`, bare functions) | `5 passed` (`0.02s` / `0.12s` wall) | `5 passed` | Pins `AGENTS.md <= 2500`, Always-On `<= 5000`, `version == "2.4.2"` |
| `tests/test_core_behavior_recovery.py` | Error (`rc=1`, `No module named 'pytest'`) | `6 passed` (`0.62s` / `0.72s` wall) | `6 passed` | Direct `tests/helper.py` picks `plugins/.../bin/tdq-dispatch-darwin-arm64` |
| `tests/test_presentation_standards.py` | `0` tests (`rc=5`, bare functions) | `4 passed` (`0.05s` / `0.15s` wall) | `4 passed` | Checks `TDQ-PRES-1..6`, `100` line SKILL cap, `token_budget`, `i18n_check` |
| `tests/test_rust_parity_mcp_budget.py` | Error (`rc=1`, `No module named 'pytest'`) | **`10 skipped`** (`0.03s` / `0.13s` wall) | **`10 passed`** (`1.11s` / `1.28s` wall) | `_resolve_release_binary()` only checks `target/release/tdq-dispatch` or `plugins/.../bin/tdq-dispatch` unless `TDQ_RUST_BIN` is set! |
| **Combined 6-file run** | Partial (`91` runnable only w/ `PYTHONPATH=tests`) | `106 passed, 10 skipped` | **`116 passed, 66 subtests` in `10.00s`** (`10.11s` wall) | Clean `exit 0` via `uv run --offline --no-project --with pytest` |

### 1e. `tdq domains route` Baseline Accuracy & Latency (`10` Multi-Domain / Vietnamese Prompts)

Evaluated cleanly against an empty temporary `--cwd` across 3 entrypoints:
1. Installed `tdq domains route --prompt ... --cwd <tmp> --json` (`/Users/tdq/.local/bin/tdq` -> `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch`)
2. Repo Rust binary `./bin/tdq-dispatch-darwin-arm64 cli domains-route route ... --cwd <tmp> --json`
3. Python fallback `python3 -B -X utf8 scripts/tdq_domains.py route --prompt ... --cwd <tmp> --json` (`TDQ_RUST_CLI=0`)

**Aggregate Baseline Result:**
- **Accuracy:** **`2/10` (`20%` PASS, `8/10` FAIL)** — 100% Rust ↔ Python score & winner parity.
- **Latency (`10` prompts):**
  - Installed `tdq` CLI: **`min = 3.28 ms` · `median = 3.71 ms` · `mean = 4.02 ms` · `max = 6.93 ms`**
  - Repo `./bin/tdq-dispatch-darwin-arm64`: **`min = 2.72 ms` · `median = 2.97 ms` · `mean = 3.10 ms` · `max = 4.56 ms`**
  - Python fallback (`TDQ_RUST_CLI=0`): **`min = 56.44 ms` · `median = 58.50 ms` · `mean = 61.92 ms` · `max = 84.74 ms`** (~`15–20x` slower than Rust)

| ID | Benchmark Prompt (from `j1` / `j5` / `v2.5`) | Expected v2.5 Domain | Baseline Winner (`route_reason`) | Pass? | Non-Zero Baseline Scores | `tdq` (`ms`) | Repo Rust (`ms`) | Python (`ms`) |
|---|---|---|---|---|---:|---:|---:|---:|
| `P01` | `phân tích số liệu rồi code dashboard bảo mật` | `data-analytics` *(+`security`)* | `code-build` (`ambiguous_tie_fallback`) | **FAIL** | `pm-ba-content:2, research-rca:2, security:2, code-build:1` | 6.9 | 3.1 | 59.9 |
| `P02` | `thiết kế giao diện dashboard và phân tích dữ liệu doanh thu` | `data-analytics` *(+`designer`)* | `code-build` (`ambiguous_tie_fallback`) | **FAIL** | `designer:2, pm-ba-content:2, research-rca:2` | 3.5 | 3.0 | 59.0 |
| `P03` | `thiết kế kiến trúc hệ thống chịu tải cao` | `cto` | `pm-ba-content` (`keyword_score=3`) | **FAIL** | `pm-ba-content:3, code-build:2, designer:2` (`cto:0`) | 3.7 | 2.9 | 84.7 |
| `P04` | `act as a quantitative finance analyst and backtest trading strategy` | `finance-quant` | `cto` (`keyword_score=1`) | **FAIL** | `cto:1` | 4.5 | 4.6 | 68.7 |
| `P05` | `Xây hệ thống điều khiển robot Tron2 qua WebSocket/Joystick thời gian thực với chế độ an toàn khi mất kết nối.` | `hardware-iot` | `security` (`keyword_score=2`) | **FAIL** | `security:2, pm-ba-content:1` | 3.7 | 3.0 | 60.9 |
| `P06` | `Phân tích bộ dữ liệu giao dịch CSV bị thiếu/trùng và backtest chiến lược momentum trên danh mục crypto.` | `finance-quant` *(or `data-analytics`)* | `research-rca` (`keyword_score=3`) | **FAIL** | `research-rca:3, cto:2, designer:2, pm-ba-content:1` | 3.7 | 3.1 | 57.7 |
| `P07` | `Thiết kế trải nghiệm và prototype giao diện luồng onboarding & nâng cấp gói cho ứng dụng SaaS.` | `designer` | `designer` (`keyword_score=7`) | **PASS** | `designer:7, code-build:2, cto:1, ops-checklist:1, pm-ba-content:1` | 3.3 | 2.8 | 58.0 |
| `P08` | `Nghiên cứu và đối chiếu các benchmark thực tế giữa DuckDB, Polars và ClickHouse-Local cho pipeline EDA 50GB trên laptop.` | `deep-research` *(v1 `research-rca`)* | `code-build` (`ambiguous_tie_fallback`) | **FAIL** | `devops:1, research-rca:1` | 3.5 | 2.7 | 56.9 |
| `P09` | `Bạn là chuyên gia bảo mật, hãy kiểm toán API upload và xuất dữ liệu của module export_api.` | `security` | `security` (`keyword_score=4`) | **PASS** | `security:4, pm-ba-content:2, code-build:1, ops-checklist:1` | 3.4 | 2.8 | 56.9 |
| `P10` | `Xây pipeline RAG và đánh giá mô hình LLM chống prompt injection với golden dataset.` | `ai-ml` | `code-build` (`ambiguous_tie_fallback`) | **FAIL** | `devops:2, research-rca:2, cto:1, security:1` | 3.9 | 2.9 | 56.4 |

### 1f. Binary Inventory, Packaging Parity & Installer/Builder CLI Flags

**Binary Inventory (`bin/` and `plugins/tdq-workflow-agy/bin/` are SHA-256 identical today):**

| File Name | Size (Bytes) | Mode | Binary Format / Magic | SHA-256 (identical in `bin/` & `plugins/.../bin/`) | Status / Note |
|---|---:|---|---|---|---|
| `tdq-dispatch-darwin-arm64` | 3,367,984 B | `0755` | `Mach-O 64-bit executable arm64` | `abaeee988ccef3016821c5c0138b2c94aa30b451eb3e09b4d063f47e6a162e0c` | `--version` -> `tdq-dispatch 2.4.2 (78ace7ba)` |
| `tdq-dispatch-linux-x86_64` | 4,298,312 B | `0755` | `ELF 64-bit LSB static-pie x86-64` | `b3e15fa98fbb41910b5ebddcf8e6a5dde6ecc578d0758a789e6351a3d6857fbb` | Stripped `musl` static-pie |
| `tdq-dispatch.exe` | 3,719,168 B | `0644` | `PE32+ executable (console) x86-64` | `01585f7d12c111a061779afed27a3a59d00d01f1c7a7183dda5cd999c788c0e5` | Windows executable |
| `tdq-dispatch-darwin-x64` | **MISSING** | — | — | — | Required by `_BINARY_TARGETS` (`build_agy_plugin.py:40`) |
| `bin-versions.json` | **MISSING** | — | — | — | Absent in `bin/`, `plugins/.../bin/`, and `hooks/rust/tdq-dispatch/prebuilt/` |
| `tdq-dispatch` *(unversioned)* | Absent in repo; present in `~/.gemini/config/plugins/.../bin/` | `0755` | Copy of `darwin-arm64` | — | Created at install time by `install_agy_plugin.py:90-103` |

**Packaging & Manifest Drift Found:**
- `plugins/tdq-workflow-agy/manifest.json`: `"version": "2.4.2"`, declares **`53`** scripts while `plugins/tdq-workflow-agy/scripts/` holds **`54`** files (missing `tdq_doc_server.py`).
- `plugins/tdq-workflow-agy/scripts/defaults/`: contains only `['mcp-policy.default.json', 'token-budget.json']` — **`domains/` directory is missing**.
- `plugins/tdq-workflow-agy/hooks.json`: currently committed with Windows prefix `"bin\\tdq-dispatch.exe --event ..."` (`install_agy_plugin.py:240` rewrites it to `"./bin/tdq-dispatch --event"` on POSIX installs).
- Working-memory dirs (`docs/tdq/memory/`, `~/.gemini/tdq-memory/`): **do not exist yet** (`0 B` baseline).
- Local Tailscale (`https://tdqs-macbook-air.tail99896.ts.net`): active tailnet-only serve (`11` routes including `/tdq-workflow-{qc,spec,plan,reports} -> http://192.168.1.92:18470/...` and `http://127.0.0.1:...` proxies).

**Builder & Installer Flags (`--help` & Code Verification):**
- **`tools/build_agy_plugin.py --help`:**
  - `--upstream UPSTREAM` (source dir), `--output OUTPUT` (destination plugin dir), **`--allow-host-only-skew`** (*"Warn and allow missing/unprobed cross-OS binaries in local dev builds while still verifying host binary `--version`."*).
  - **Without `--allow-host-only-skew` (`build_agy_plugin.py:166-229, 371-399, 442-448`):** `_stage_rust_binaries` checks all 4 `_BINARY_TARGETS` (`windows`, `linux`, `darwin-arm64`, `darwin-x64`); cross-OS binaries MUST pass `_verify_cross_binary_version` against `bin-versions.json` (`version` + optional `sha256`). Missing `darwin-x64` or missing `bin-versions.json` causes an immediate `RuntimeError` unless `--allow-host-only-skew` is supplied! Note that `--allow-host-only-skew` still strictly enforces `--version` on the host binary (`darwin-arm64`).
- **`tools/install_agy_plugin.py --help`:**
  - `--src SRC`, `--target TARGET` (default `~/.gemini/config/plugins/tdq-workflow-agy`), `--gemini-md GEMINI_MD`, `--dry-run`, `--sync-local-mcp`, `--with-rtk`, `--skip-rtk`, `--with-caveman`, `--without-caveman`, `--skip-caveman`, `--backup`.

---

## 2. Remote Ubuntu Target (`ubuntu@100.87.73.108`) & Cross-OS Toolchain Probe

### 2a. Exact Read-Only SSH Probe Output

- **Command executed:** `ssh -o BatchMode=yes -o ConnectTimeout=5 ubuntu@100.87.73.108 '...'`
- **Result:** **`exit 255`** — `ssh: connect to host 100.87.73.108 port 22: Operation timed out`
- **Tailscale Peer State (`/Applications/Tailscale.app/Contents/MacOS/Tailscale status`):**
  - `100.87.73.108    ubuntu-nuc-tron2    tdq17072000@    linux    active; relay "tdq-vps"; offline, last seen 3h ago, tx 47460 rx 0`
- **Impact:** Remote repo path, Ubuntu `git status -sb`, Ubuntu `rustc`/`cargo`/`rustup` targets, `musl-gcc`, `x86_64-w64-mingw32-gcc`, and remote `anthropic-tokenizer` could **not** be measured because `ubuntu-nuc-tron2` is powered off / offline at baseline time.

### 2b. Local Mac Cross-Compilation & Tokenizer Capability Matrix

| Capability | Mac (`darwin-arm64`) Observed | Ubuntu (`100.87.73.108`) Observed | Build Implication for `v2.5.0` |
|---|---|---|---|
| Native `darwin-arm64` Rust build | **READY** (`rustc 1.100.0`, `cargo 1.100.0`, `aarch64-apple-darwin`) | N/A | Compiles natively via `cargo build --release` |
| `darwin-x64` (`x86_64-apple-darwin`) | **TARGET NOT INSTALLED** (`rustup target list --installed` omits it) | N/A | Requires `rustup target add x86_64-apple-darwin` or GitHub Actions `.github/workflows/build-rust-hooks.yml` |
| `windows-x86_64` (`tdq-dispatch.exe`) | **READY (`gnu`)** (`x86_64-pc-windows-gnu` target + `/opt/homebrew/bin/x86_64-w64-mingw32-gcc` installed) | Unknown (**OFFLINE**) | Mac can cross-compile `x86_64-pc-windows-gnu` locally without Windows CI |
| `linux-x86_64` (`musl` static) | **NOT AVAILABLE** (`musl-gcc`, `docker`, `zig`, `cargo-zigbuild`, `cross`, `gh` all absent) | Unknown (**OFFLINE**, last seen `3h ago`) | Blocked locally until `ubuntu-nuc-tron2` wakes (`musl-tools` needed for `x86_64-unknown-linux-musl`) OR GitHub Actions CI runs |
| `anthropic_tokenizer` (`.venv-tokens`) | **NOT INSTALLED** (`ModuleNotFoundError`; `.venv-tokens` absent) | Unknown (**OFFLINE**) | Must provision `.venv-tokens` (`anthropic-tokenizer==0.1.0`) before `token_budget.py` lock regeneration |

---

## 3. Ready-to-Use `Spec §6` `R14` Baseline & Fallback Table

Copy these verified values directly into `Spec §6` (`Đo trước | Ngưỡng đạt (v2.5.0) | Dự phòng nếu trượt`):

| Gate / Metric | `Đo trước` (Verified Baseline on `darwin-arm64`) | `Ngưỡng đạt` (`v2.5.0` DoD) | `Dự phòng nếu trượt` (Concrete Fallback) |
|---|---|---|---|
| **Always-On `AGENTS.md` + Total** | `AGENTS.md = 2,484 B` (`16 B` margin); Total Always-On = `3,559 B` (`655 B` skills + `420 B` agents) | `AGENTS.md <= 2,468 B` (`<= 2,500 B` hard cap); Total `<= 5,000 B`; `i18n = 0` | Trim non-test prose phrases while keeping all 14 CI test substrings (`test_agy_v2_budget.py`, `test_presentation_standards.py`); never drop `L0` thresholds (`<= 2` files / `<= 30` LOC). |
| **Reference `token-budget.json` (`R13`)** | Max ref = `presentation-standards.md` at `3,196 tok` (`10,632 B`); `12` refs = `31,415 tok`; `token_budget.py --kiem` `checked=12 findings=0`; **`anthropic_tokenizer` absent on Mac** | All `14` refs (`+product-discovery.md`, `+expert-personas.md`) `<= 3,500 tok` & `< 24,000 B`; 3 `token-budget.json` copies byte-identical LF; `--kiem` `exit 0` | Provision `.venv-tokens` (`uv venv .venv-tokens && uv pip install anthropic-tokenizer==0.1.0`) on Mac (or Ubuntu once online) to run `token_budget.py`; if a ref exceeds `3,500 tok`, split overflow tables to a lazy sibling doc rather than raising `TRAN_TOKEN`. |
| **Rust Unit Suite (`cargo test --locked`)** | `172 passed, 0 failed` (`167` lib `4.22s` + `5` bin `0.01s`; wall `4.75s`) | `>= 185 passed, 0 failed` (covering `EMBEDDED_DOMAIN_PACKS == 12`, `R16`/`R18`/`R19`/`R20-6`, `Two-Hat`, `artifact_exec_policy`, `resolve_memory_home`) | Fix failing parity assertions before compiling release binaries; never relax `assert_eq!` or skip tests. |
| **Python Test Suites (Mac)** | System `python3` (`3.12.16`) lacks `pytest`/`PIL` (`unittest discover` hits `53` loader errors across `150` files); offline `uv --with pytest` runs 6 Spec suites = `116 passed, 66 subtests` in `10.00s` (requires `TDQ_RUST_BIN`, else `10 skipped` in `test_rust_parity_mcp_budget.py`) | Run via `uv run --offline --no-project --with pytest` + `TDQ_RUST_BIN` = `0` failed, `0` skipped on all 6 core suites + updated v2.5 suites (`test_tdq_domains`, `test_state`, `test_agy_v2_budget`, `test_core_behavior_recovery`, `test_presentation_standards`, `test_rust_parity_mcp_budget`, `test_tdq_memory`) | Always pass `TDQ_RUST_BIN` (or stage `target/release/tdq-dispatch`) so parity tests never silently skip; never set global `TDQ_LOG=0` when running `test_state.py` (`4` warning assertions). |
| **Domain Router Accuracy & Latency** | **`2/10` (`20%`)** on 10 multi-domain/VI prompts; `tdq` CLI median **`3.71 ms`** (`max 6.93 ms`), repo Rust **`2.97 ms`**, Python **`58.50 ms`** | **`10/10` (`100%`)** on 10 benchmark prompts + `100%` Rust/Python score parity; Rust CLI latency **`<= 15 ms`** (`median <= 8 ms`) | Adjust non-overlapping phrase weights (`2+m`) / `keywords_vi_ascii` in both `scanners.rs` and `tdq_domains.py` identically until `10/10` and `test_tdq_domains.py` (`research-rca` alias) pass simultaneously. |
| **3-OS Binaries, `bin-versions.json` & Mac+Ubuntu Deploy** | `bin/` has `darwin-arm64` (`3,367,984 B`), `linux-x86_64` (`4,298,312 B`), `.exe` (`3,719,168 B`); missing `darwin-x64` & `bin-versions.json`; **`ubuntu@100.87.73.108` OFFLINE (`ssh` exit `255`, last seen `3h ago`)** | Build `v2.5.0` `darwin-arm64` + `windows-x86_64` (local) + `linux-x86_64` (`musl`) + `darwin-x64`, emit `bin-versions.json`, `build_agy_plugin.py` green, `install_agy_plugin.py` verified on Mac + Ubuntu | Build `darwin-arm64` + `x86_64-pc-windows-gnu` locally on Mac and pass `--allow-host-only-skew` for local Mac `install_agy_plugin.py` verification; trigger `.github/workflows/build-rust-hooks.yml` (adds `darwin-x64` + `musl` + `bin-versions.json`) and complete Ubuntu user-level install once `ubuntu-nuc-tron2` (`100.87.73.108`) is brought online by the user. |
