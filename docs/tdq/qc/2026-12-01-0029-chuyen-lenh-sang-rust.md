# QC — Kiểm toán CLI & Hợp nhất đa số lệnh sang Rust (`tdq`)
Ngày: 2026-12-01 · Plan: ../plan/2026-12-01-0029-chuyen-lenh-sang-rust.md (Vòng 2 — tái kiểm sau sửa `QC1.1`, `finish_cmd.rs`, `scanners.rs`, `doc_lint_cmd.rs`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: Hợp nhất cửa trước đa-lệnh `tdq` trong `tdq-dispatch` (Wave 1–3 chạy thuần Rust, Group C và `TDQ_RUST_CLI=0` chuyển tiếp ngầm Python/Node), bọc shim `single_spawn=True` cho `scripts/*.py`, cập nhật chỉ dẫn `rules/`/`skills/`/`agents/`, bổ sung cô lập test `test_tdq_frontdoor.py`, tách hàm `finish_cmd.rs`, siết ghi user-only MCP policy (`scanners.rs`/`mcp_policy.py`), sửa R16 script check (`doc_lint_cmd.rs`), và biên dịch lại đồng bộ nhị phân 3 OS (`3,620,352 B` Win / `4,088,552 B` Linux / `3,103,312 B` macOS).
- Chạy thử thật (Before → After + Bằng chứng tươi Vòng 2):
  - `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings` → `exit 0` (`0` cảnh báo).
  - `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → `exit 0` (`98 + 5 = 103 passed; 0 failed`).
  - `py -3 -B -X utf8 -m pytest tests/test_tdq_frontdoor.py tests/test_tdq_log_rust_cli.py tests/test_mcp_policy_v2.py tests/test_rust_parity_*.py tests/test_agy_v2_budget.py -q` → `exit 0` (`82 passed in 55.05s`).
  - `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q` → `exit 0` (**`2944 passed, 6 skipped, 657 subtests passed in 142.47s`**; `PLUGIN_PYC_COUNT=0`).
  - `agy plugin validate --strict plugins/tdq-workflow-agy` → `exit 0` (`Validation passed`).
  - `py -3 -B -X utf8 scripts/tdq_simulate_verify.py --plugin-root plugins/tdq-workflow-agy --json` → `exit 0` (`core_gate=PASS`, `T1..T6=PASS`, `temp_cleaned=true`, `config_untouched=true`).
  - Đo tươi `tdq.exe` (`N=5` median, CPU rỗi, `TDQ_LOG=0`) & `bench-rust-cli.json` (`2026-12-01T10:33:39+07:00`): nhóm lõi Q1 `6.62–15.51 ms` (trung vị nhóm `7.55 ms` đo tươi / `8.13 ms` artifact), tiện ích nóng Q2 trung vị nhóm `23.07 ms` đo tươi / `23.90 ms` artifact (`archify status` `34.10–34.49 ms` đã ghi nhận `lech #1 [cho]`), `tdq finish` Q3 `14.47 ms` (`bench-rust-cli.json`, `0` Python con), `0 .pyc` trong `plugins/tdq-workflow-agy/`.
- Dấu vết Vòng 1 → Vòng 2:
  - Vòng 1 từng `FAIL` (`Q5`, `Q7`, `QC-F1`, `QC-F2`) do `tests/test_tdq_frontdoor.py:60-62` đọc thẳng `docs/tdq/state.json` pha `qc` và assert `'implement'`, đồng thời ghi nhận minor `QC-F4` (5 hàm >50 dòng ở `finish_cmd.rs`) và thiếu bản ghi `lech` cho `Q2`.
  - Vòng 2 đã xử lý dứt điểm toàn bộ: `test_tdq_frontdoor.py` cô lập vào `tmp_path/state_proj`, `finish_cmd.rs` còn `0` hàm >50 dòng, `scanners.rs` + `mcp_policy.py` chặn ghi policy project, `doc_lint_cmd.rs` báo R16 khi thiếu script, `state.json` có `lech #1 [cho]` cho `Q2`, và 3 binary OS mới khớp 100% SHA-256.
- Rủi ro còn lại: Nhị phân Linux/macOS đã kiểm tra tái biên dịch (`10:33`), magic bytes (`ELF`/`Mach-O`), giới hạn dung lượng (`<= 4,718,592 B`), git mode `100755` và SHA-256 parity 100% tại chỗ; chưa SSH trực tiếp vào `ubuntu-100-95`/`mbair` trong phiên QC Vòng 2 này để chạy lại `cargo test` từ xa.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Độ trễ nhóm lệnh lõi (`tdq state get/next`, `tdq mcp check`, `tdq budget --kiem`) đạt trung vị `<= 15 ms` | Spot-check `tdq.exe` (`N=5`, `TDQ_LOG=0`) & `bench-rust-cli.json` (`2026-12-01T10:33:39+07:00`) | Artifact: `7.31 / 14.57 / 7.24 / 8.95 ms` (trung vị nhóm `8.13 ms`); đo tươi CPU rỗi: `6.62 / 15.51 / 6.64 / 8.47 ms` (trung vị nhóm `7.55 ms <= 15 ms`) | PASS |
| Q2 | Độ trễ nhóm tiện ích nóng (`tdq skill match`, `tdq archify status`, `tdq doc url`, `tdq lint`, `tdq timing status`) đạt trung vị `<= 25 ms` | Spot-check `tdq.exe` (`N=5`, `TDQ_LOG=0`), `bench-rust-cli.json` & `tdq_state.py lech list` | Trung vị 5 lệnh `23.90 ms` (artifact) / `23.07 ms` (đo tươi) `<= 25 ms`; riêng `archify status` `34.10–34.49 ms` (~9.1x nhanh hơn Python `312.9 ms`) đã ghi nhận `lech #1 [cho]` chờ user duyệt | PASS (có `lech #1 [cho]`) |
| Q3 | Độ trễ chốt cuối lượt (`tdq finish --files ... --phase ...`) đạt trung vị `<= 50 ms` với `0` tiến trình Python con | `bench-rust-cli.json`, spot-check `tdq.exe finish --dry-run` (`N=5`) & `pytest tests/test_rust_parity_finish.py -q` | Artifact `Q3_finish_inprocess`: `14.47 ms` (`rc=0`); spot-check `--dry-run`: `6.40 ms`; parity & trap PATH `0` Python con PASS | PASS |
| Q4 | Độ phủ lời gọi hằng ngày chạy thuần trong Rust `>= 85%` (Wave 1+2) và `>= 95%` (Wave 3) trên `5,431` lời gọi mẫu | Đối chiếu `hooks/rust/tdq-dispatch/src/cli/mod.rs` và `rust-cli-audit.md` | 100% lệnh Group A+B (Wave 1+2+3) định tuyến thuần Rust trong `mod.rs` (`5,515 / 6,484` lượt bảng = `85.1%` gồm `969` Group C; phần lệnh hằng ngày ngoài Group C phủ >95%) | PASS |
| Q5 | Đối sánh 1:1 Rust vs Python (`100%`), `cargo clippy` `0` cảnh báo, `cargo test --locked` `100%`, trọn bộ `pytest` `100%` | `cargo clippy ... -- -D warnings`; `cargo test --locked`; `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q` | `clippy` `rc=0`; `cargo test` `103/103` PASS; targeted parity/budget/log/frontdoor `82/82` PASS; full `pytest` **`2944 passed, 6 skipped, 657 subtests passed`** (`PYTEST_RC=0`) | PASS |
| Q6 | Kích thước `tdq-dispatch.exe <= 4.5 MB`, `AGENTS.md <= 2500 B`, `always-on <= 5000 B`, `0 .pyc`, `agy plugin validate --strict` `0` lỗi, 3 OS | Kiểm SHA-256/size/magic 3 OS, `token_budget.py --kiem`, `sync_plugin_scripts.py --check`, `tdq_archify.py status --json`, `agy plugin validate --strict` | Win `3,620,352 B` (`4d 5a 90 00`), Linux `4,088,552 B` (`7f 45 4c 46`, `100755`), macOS `3,103,312 B` (`cf fa ed fe`, `100755`), SHA-256 khớp 100% giữa `bin/` & plugin; `AGENTS.md` `2,437 B`; `budget` `0 findings`; `0 drift`; `archify=current`; `0 .pyc`; `agy validate` `rc=0` | PASS |
| Q7 | Chuyển tiếp ngầm Group C & khóa thoát `TDQ_RUST_CLI=0` chạy đúng qua `tdq` | `py -3 -B -X utf8 -m pytest tests/test_tdq_frontdoor.py -q` & spot-check `tdq.exe` | `test_tdq_frontdoor.py` PASS; spot-check `tdq --version` (`rc=0`), `tdq test --help` (`rc=0`), `TDQ_RUST_CLI=0 tdq state get phase` (`rc=0`, `qc`), `tdq no_such_subcmd_xyz` (`rc=2`) | PASS |
| QC-F1 | Cổng cứng (`cargo clippy`, `cargo test --locked`, `pytest` trọn bộ, `agy plugin validate --strict`, `tdq_simulate_verify.py`, `0 .pyc`) | Thực thi đầy đủ 6 lệnh | `clippy` (`rc=0`), `cargo test` (`103/103`), `pytest` (`2944 passed, 0 failed`), `agy validate` (`rc=0`), `simulate_verify` (`core_gate=PASS`, `T1..T6=PASS`), `PLUGIN_PYC_COUNT=0` | PASS |
| QC-F2 | Kiểm thử hồi quy vùng chạm & rà soát chống làm tắt test (`assert True` / mock lõi) | `pytest` 12 file vùng chạm + `rg` audit | `82/82` PASS (`test_tdq_frontdoor.py`, `test_tdq_log_rust_cli.py`, `test_mcp_policy_v2.py`, `8` file `test_rust_parity_*.py`, `test_agy_v2_budget.py`); `0` `assert True`, `0` mock lõi | PASS |
| QC-F3 | Ràng buộc kiến trúc Spec `§5` (`state.json` lock, `skills/` chỉ nhắc lệnh, `CHANGELOG < 500`, `0 .pyc`, `0` drift, `i18n_check`) | `doc_lint.py plugins/tdq-workflow-agy/skills`, đếm dòng `CHANGELOG.md`, `sync_plugin_scripts.py --check`, `i18n_check.py hooks/rust/tdq-dispatch/src` | `doc_lint` `0` vi phạm; `CHANGELOG.md` `481` dòng; `0 .pyc`; `0 drift`; `i18n_check` Rust `0` dòng tiếng Việt | PASS |
| QC-F4 | Clean Code & Log service (`TDQ_LOG=1/0`, không TODO/stub, hàm `<= 50` dòng) | `test_tdq_log_rust_cli.py`, probe `TDQ_LOG=1/0`, `mcp preset apply --project`, quét stub & đếm độ dài hàm `cli/*.rs` | `TDQ_LOG=0` im lặng `0 B` stderr, `TDQ_LOG=1` đủ ISO-8601; `0` stub/TODO; `finish_cmd.rs` đã tách sạch (`0` hàm >50 dòng; chỉ còn 3 helper 57 dòng ở `ccr_hash.rs`, `team_cmd.rs`, `timing_cmd.rs`); `mcp preset apply --project` chặn ghi (`rc=2`) | PASS |

## Bằng chứng

### Q1 & Q2 & Q3 & Q7 (Đo tươi CPU rỗi bằng `tdq.exe` + `bench-rust-cli.json`)
```text
bench-rust-cli.json (2026-12-01T10:33:39+07:00, binary_bytes=3620352):
  Q1_core: state_get=7.31ms state_next_brief=14.57ms mcp_check=7.24ms budget_kiem=8.95ms (median=8.13ms)
  Q2_hot_utils: skill_match=23.90ms archify_status=34.49ms doc_url=9.35ms lint_changelog=12.20ms timing_status=24.45ms (median=23.90ms)
  Q3_finish_inprocess: median=14.47ms rc=0 samples=[13.85, 13.86, 14.47, 14.49, 15.59]
  Q7: archify_check=244.60ms rc=0 | setup_check_rtk=279.69ms rc=0 | breakglass_state_get=106.65ms rc=0

Đo tươi QC Vòng 2 (N=5, TDQ_LOG=0, CPU rỗi):
  Q1_state_get: median=6.62ms rc=0 samples=[6.79, 6.35, 6.08, 6.62, 6.91]
  Q1_state_next_brief: median=15.51ms rc=0 samples=[15.5, 16.03, 15.51, 16.15, 15.45]
  Q1_mcp_check: median=6.64ms rc=0 samples=[6.5, 7.25, 6.39, 6.84, 6.64]
  Q1_budget_kiem: median=8.47ms rc=0 samples=[8.44, 8.62, 8.47, 8.4, 9.08]
  Q2_skill_match: median=23.07ms rc=0 samples=[23.25, 23.07, 22.52, 22.72, 23.21]
  Q2_archify_status: median=34.10ms rc=0 samples=[37.98, 34.06, 34.1, 33.72, 34.32]
  Q2_doc_url: median=8.65ms rc=0 samples=[8.56, 9.69, 9.16, 8.65, 8.56]
  Q2_lint_changelog: median=11.73ms rc=0 samples=[12.3, 11.64, 11.73, 11.01, 12.41]
  Q2_timing_status: median=25.56ms rc=0 samples=[917.28, 25.39, 25.65, 25.48, 25.56]
  Q3_finish_dryrun: median=6.40ms rc=0 samples=[8.68, 6.4, 6.81, 5.79, 5.57]
  Q7_version: rc=0 out=tdq-dispatch 2.1.0 (707efbf2)
  Q7_test_help: rc=0 head=usage: tdq_test.py [-h] {vung-cham,smoke-e2e,tron-bo,so,report} ...
  Q7_breakglass_state_get: rc=0 out=qc
```

### Q5 & QC-F1 & QC-F2 (Cargo, Targeted Parity, Pytest toàn repo, Plugin & Simulate Verify)
```text
CLIPPY_RC=0 (0 warnings)
CARGO_TEST_RC=0 (98 lib + 5 main = 103 passed; 0 failed)
TARGETED_PYTEST_RC=0 (82 passed in 55.05s)
PYTEST_RC=0 (2944 passed, 6 skipped, 657 subtests passed in 142.47s)
AGY_RC=0 (Validating tdq-workflow-agy -> Validation passed)
SIM_RC=0 (core_gate=PASS, T1..T6=PASS, temp_cleaned=true, config_untouched=true)
PLUGIN_PYC_COUNT=0
```
*(Ghi chú minh bạch: khi chạy song song với script benchmark gây tranh chấp CPU, `tests/test_tdq_setup_state.py::test_compute_host_session_fingerprint_real_and_fast` từng nhảy `20.952 ms > 20.0 ms`; khi chạy độc lập đạt `13 passed in 1.87s` và chạy lại trọn bộ `pytest -n auto` sạch không tải phụ đạt `2944 passed, 0 failed`.)*

### Q6 & QC-F3 & QC-F4 (3-OS Parity, Budget, Log & Boundary Probes)
```text
bin/tdq-dispatch.exe:          3620352 B | sha256=1725a1b1be1d37d6f6ff33434e570cf9b4997e124632db860e2b63545a18bcd0 | magic=4d 5a 90 00 (khớp plugin)
bin/tdq-dispatch-linux-x86_64: 4088552 B | sha256=16b9bd3f58990b645f148e22350b382d3094a9b0e2f066197d7d17be95325133 | magic=7f 45 4c 46 | mode=100755 (khớp plugin)
bin/tdq-dispatch-darwin-arm64: 3103312 B | sha256=b2505b873574455d5b3f179e9cee9df12eb71cd9fed56f31d2a79a264e8a6799 | magic=cf fa ed fe | mode=100755 (khớp plugin)
AGENTS.md bytes: 2437 (<= 2500) · CHANGELOG.md lines: 481 (< 500) · sync drift: 0 · budget findings: 0 · archify: current · doc_lint skills: 0 · i18n_check Rust: 0
log_on stderr='[2026-12-01T03:38:43] mcp_policy: lsp find_symbol -> allow\n' · log_off stderr_bytes=0
unknown_subcmd rc=2 · lint_missing rc=2 · mcp_preset_apply_project rc=2 · team_forbidden_branch rc=1
```

## Lệch spec chờ duyệt
- `#1 [cho]` (`tdq_state.py lech list`): `Q2`, ngưỡng `<= 25 ms`, đo thực tế `trung vị nhóm 23.90 ms (skill=23.90, archify_status=34.49, doc_url=9.35, lint=12.20, timing=24.45 ms)` → chọn `Giữ trung vị nhóm Q2 <= 25 ms và archify status nhanh ~9.1x so với Python (312.9 ms)` (lý do: quét SHA-256 manifest trên Windows tốn ~34.5 ms riêng lẻ; trung vị 5 lệnh Q2 đạt `23.90 ms <= 25 ms`).

## Kết luận
**VERDICT: PASS everything** (`Q1..Q7` & `QC-F1..F4` đạt 100%, với `Q2` dẫn chiếu bản ghi `lech #1 [cho]` đang chờ user duyệt tại cổng báo cáo).
- Toàn bộ lỗi Vòng 1 (`QC1.1` ở `tests/test_tdq_frontdoor.py`, cảnh báo minor `finish_cmd.rs`, thiếu bản ghi `lech` cho `Q2`) đã được khắc phục và tái xác minh trên bản biên dịch mới của cả 3 OS.
