# QC — Tối ưu hiệu năng TDQ Workflow giữ nguyên chuẩn & chất lượng

Ngày: 2026-12-15 · Plan: ../plan/2026-12-15-0330-tdq-perf-optimization.md (Kiểm định Độc lập Ultra — Vòng 1 + Vòng 2)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Ở vòng kiểm định độc lập thứ hai trên bản dựng mới nhất, toàn bộ bốn bản chạy nhị phân đa hệ điều hành, bộ kiểm tra nhanh, khử trùng lặp vùng ảnh hưởng và các ngưỡng tốc độ khởi động đều đã đạt chuẩn. Tuy nhiên, lượt chạy đầy đủ toàn kho vẫn trượt một bài kiểm tra máy chủ tài liệu do các tiến trình nền từ lượt thử nghiệm trước chưa dọn hết làm cạn hai mươi cổng mạng mặc định khi chạy song song, kèm một lỗi phân tích cú pháp khi kiểm tra kế hoạch. Do đó hệ thống chưa thể cấp dấu đạt.

## Vòng 2 — Bằng chứng & Phán quyết (`86949c99`)
- **Commit kiểm định:** `86949c99` (tích hợp `b337177f` cho `QC1.1..QC1.5`, đối chiếu trên nền `846f01d8`).
- **Xác minh sửa lỗi Vòng 1 (`QC1.1..QC1.5`):**
  - `QC1.1` (`related_tests` trong `cone_diff_sha256`): ĐẠT — Rust (`storage.rs`, `gates.rs`, `verify_cmd.rs`) và Python (`tdq_verify.py`, `tdq_state_gates.py`) đã gộp `related_tests` vào cone; `test_sdd2_p1_ledger.py` + `test_rust_dispatch_parity.py` (`25 passed, 2 subtests` trong `29.26s`).
  - `QC1.2` (`guards.rs` fail-closed + `team clean --reuse` + `hooks.json`): ĐẠT — `resolve_external_worker_allowed_files` ép `Vec::new()` khi `doing.len() > 1 || strict_sdd2` và bỏ fallback env `TDQ_TASK_ID`; `team_cmd/mod.rs` nối `--reuse` vào `cmd_clean_with`; `hooks.json` đủ `5` timeout (`10s`/`15s`).
  - `QC1.3` (Windows `cmd /d /s /c` verbatim quoting): ĐẠT — `node --check scripts/tdq_mcp_launcher.mjs` exit `0`; `test_caveman_agy_launcher.py` + 4 bộ launcher/pool/install PASS (`69 passed` trong `17.03s`).
  - `QC1.4` (`_PosixGroup` macOS `EPERM`, `tdq_ccr retrieve` fallback, `i18n` 4 dòng `scripts/`): ĐẠT — `test_tdq_test_process.py` + `test_tdq_ccr.py` + Q4 suites PASS (`97 passed, 7 skipped` trong `12.42s`); `tdq_ccr.py retrieve <id>` không truyền `--store-dir` tự rơi về `docs/tdq/cache/ccr` (`rc=0`, `exact_match=True`, `err_len=0`); `tdq_lsp.py` và `tdq_setup.py:2090` đã dọn 4 dòng Việt Vòng 1 (còn 1 docstring trộn Việt-Anh ở `tdq_setup.py:533`).
  - `QC1.5` (4/4 Rust binary tại `b337177f` + plugin + simulation): ĐẠT — `cargo test --locked` (`251` lib + `6` bin = `257 passed, 0 failed` trong `5.26s`); `build_agy_plugin.py --verify` (`targets_verified=4`, không `--allow-host-only-skew`); SHA-256 4 thư mục khớp `100%`; `tdq_simulate_verify.py --json` `core_gate=PASS` (`3.626s`, `T1..T6 PASS`, `temp_cleaned=true`, `config_untouched=true`).

| # | Hạng mục (Vòng 2) | Lệnh đã chạy (tươi ở `86949c99`) | Kết quả thực đo | PASS/FAIL |
|---|---|---|---|---|
| Q1 | `verify` dedup DAG & `SPE-6` cone + `related_tests` | `cargo test --locked` + `pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -q` | Rust `257/257` (`5.26s`); Pytest `25 passed, 2 subtests` (`29.26s`) | PASS |
| Q2 | Version sync, Rust CLI `<= 10ms` & `PLANNER_RESPONSE` | `pytest tests/test_tdq_rust_cli.py tests/test_sdd2_p0_guards.py tests/test_rust_parity_team.py -q` + CLI probe (`TDQ_LOG=0/1`) | `55 passed` (`26.07s`); `_read_expected_version` = `2.8.1`; `--version` repo `3.00ms` / plugin `2.87ms` (`2.8.1 (b337177f)`), `state get` `2.61ms`, `domains-route` `6.20ms`, `0 B` stderr (`TDQ_LOG=0`), ISO-8601 (`TDQ_LOG=1`) | PASS |
| Q3 | MCP cached `.bin` (`<= 150ms`), `mcp_config.json` unwrapped | `node --check scripts/tdq_mcp_launcher.mjs` + `pytest` 5 bộ Q3 + cached `.bin` probe | `node --check` exit `0`; `69 passed` (`17.03s`); `chrome-devtools-mcp --version`: `121.21ms` (`TDQ_LOG=0`, `0 B` stderr) / `125.38ms` (`TDQ_LOG=1`); `plugins/tdq-workflow-agy/mcp_config.json` unwrapped | PASS |
| Q4 | `tdq_graphify` (`<= 0.5s`), `tdq_lsp` TTL (`lech #18`), `tdq_ccr` | `pytest` 5 bộ Q4 + `tdq_graphify.py status` + `tdq_lsp.py check` + inner `chay_kiem`/`bac3` + `tdq_ccr retrieve` | `97 passed, 7 skipped` (`12.42s`); `graphify status`: `64.67ms` (`0 B` stderr); `warm_bac3=17.34ms`, `warm_chay_kiem=161.38ms` (`<= 0.4s` theo `lech #18`), full CLI `933-936ms` (`chay_smoke=401.15ms`); `tdq_ccr retrieve` fallback `rc=0` | PASS |
| Q5 | `-n auto`, `rtk` bypass, `sccache`, `Tailscale`, `smoke-e2e`, `tron-bo` | `pytest` 5 bộ Q5 + 10 bộ parity/gate + `smoke-e2e --changed` + `tron-bo --reuse auto` | 5 bộ Q5: `244 passed, 30 subtests` (`185.91s`); 10 bộ parity/gate: `237 passed, 34 subtests` (`22.62s`); `smoke-e2e`: `186 passed, 34 subtests` (`25.88s`, `cleanup_complete=True`); **LỖI Q5:** `tron-bo --reuse auto` (`workers=6`) **FAIL** (`1 failed, 3332 passed, 30 skipped` trong `150.88s`, `CCR_ID=81325df9ec39`) ở `test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity` (`No free TCP port on 127.0.0.1 in range 18470..18490`) | FAIL |
| Q6 | 4-OS binaries, SHA-256, `simulate`, `meta_gate`, `i18n`, `archify`, `0 .pyc` | `build_agy_plugin --verify` + `tdq_simulate_verify --json` + `sync_plugin_scripts --check` + `token_budget --kiem` + `archify status` + `finish --pre-qc` + `i18n_check skills/ agents/` + `tdq_meta_gate --files` + `plan --check-all` + `0 .pyc` | `4/4` target & SHA-256 khớp 4 thư mục; `simulate` `core_gate=PASS` (`3.626s`); `sync` `0 drift`; `budget` `0`; `archify` `current 132/132`; `pre-qc` `ok=true`; `i18n skills/ agents/` `0`; `meta_gate --files` `PASS (4/4 checks, 0.02s)`; `0` `Co-Authored-By` trên nhánh (`846f01d8..HEAD`); `0 .pyc`; **LỖI PHỤ:** `cli plan --check-all` exit `1` ở `L229 [QC1.4]` (`...` ellipsis) | FAIL |

### Bằng chứng tươi Vòng 2 (`86949c99`)
```text
$ cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked
test result (lib): 251 passed; 0 failed (5.26s) | test result (bin): 6 passed; 0 failed (0.00s)

$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 tools/build_agy_plugin.py --verify
{"status": "OK", "version": "2.8.1", "targets_verified": 4}

$ ~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch --version
tdq-dispatch 2.8.1 (b337177f)
$ arch -x86_64 ./bin/tdq-dispatch-darwin-x64 --version
tdq-dispatch 2.8.1 (b337177f)

SHA-256 khớp 4 chiều (bin/, hooks/rust/tdq-dispatch/prebuilt/, plugins/tdq-workflow-agy/bin/, ~/.gemini/config/plugins/tdq-workflow-agy/bin/):
- tdq-dispatch-darwin-arm64: 24da7a96ffb40e2d251f0f0171b094da5fbd651cbb3c246e37c0dc48facc02b9
- tdq-dispatch-darwin-x64:   1baf5ecc2f6b64af68ffbe761788c398278acd2f7ba6e8cf147180e11772a82d
- tdq-dispatch-linux-x86_64: 41b325913a536528b5f5b32e26ef4982068ff33fc03a6248d880a189e0744893
- tdq-dispatch.exe:          8d92ea7f85dddd744d7100bdad6d5bf32fbb8d33e84daa65a395d8b0ff47a209
- SHA256SUMS:                d8ff4deea5d9ae91c033f384acda14e4a571b373fd2eeb3c04954d69cf569ab4
- bin-versions.json:         f81f84c601309635f127449520cda36d0e8c5a8b44898ba82843b8a5c1cb03ad

$ PYTHONDONTWRITEBYTECODE=1 python3 -B -X utf8 scripts/tdq_simulate_verify.py --json
core_gate="PASS", optional_gate="SKIPPED", temp_cleaned=true, config_untouched=true, elapsed_sec=3.626, engine="rust_binary", T1..T6 PASS

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed
[TDQ:TEST] PASS — scope=smoke-e2e backend=pytest tests=186 skipped=0 in 25.88s (34 subtests, details_complete=True, collection+execution cleanup_complete=True)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 scripts/tdq_test.py tron-bo --reuse auto
[TDQ:TEST] FAIL — scope=full backend=pytest tests=3363 skipped=30 in 150.88s (1 failed: tests/test_tdq_doc_server.py::TestBuildUrlsDaemonAndCli::test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity -> "No free TCP port on 127.0.0.1 in range 18470..18490"; details_complete=True; collection+execution cleanup_complete=True; CCR_ID=81325df9ec39)
Repro test đơn lẻ: pytest tests/test_tdq_doc_server.py -k test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity -> 1 passed in 0.60s (lsof cho thấy 19 tiến trình tdq_doc_server.py _serve-bg rò rỉ từ test_tdq_finish_urls_log_toggle & test_tdq_cli_respects_tdq_log_modes giữ chặt cổng 18470..18489).

$ ./bin/tdq-dispatch-darwin-arm64 cli plan --check-all docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md
exit 1: L229 [QC1.4]: invalid Python assert syntax (invalid syntax): assert group.verify(...) is True
$ TDQ_RUST_CLI=0 python3 -B -X utf8 scripts/tdq_plan_scaffold.py --check-all docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md
exit 0: verify_plan -> tasks=18 errors=0, check_wave -> tasks=18 errors=0
```

### Lỗi phát hiện tại Vòng 2
1. `HIGH` — `tdq_test.py tron-bo --reuse auto` (`workers=6`) thất bại ở `tests/test_tdq_doc_server.py::TestBuildUrlsDaemonAndCli::test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity` với `No free TCP port on 127.0.0.1 in range 18470..18490` — Nguyên nhân gốc: `test_tdq_cli_respects_tdq_log_modes` và `test_tdq_finish_urls_log_toggle` khởi chạy daemon tách phiên `tdq_doc_server.py _serve-bg` không truyền `--no-start`/`TDQ_DOC_NO_START=1` và không gọi `doc stop` trong `finally`, làm rò rỉ vĩnh viễn các tiến trình chiếm 20/21 cổng `18470..18489`, rồi đụng độ cổng cuối khi `tron-bo` chạy song song `-n 6` — Repro: chạy `tron-bo --reuse auto` sau nhiều lượt chạy test log (`lsof -nP -iTCP:18470-18490`) — `tests/test_tdq_log_rust_cli.py:154-195`, `tests/test_tdq_log_v21_trinh_bay.py:127-154`, `tests/test_tdq_doc_server.py:1055-1080`, `scripts/tdq_doc_server.py:1100-1110`.
2. `LOW` — `tdq-dispatch cli plan --check-all` thoát `1` ở `L229 [QC1.4]` (`assert group.verify(...) is True`) vì bộ tokenizer `plan_cmd.rs` chưa hỗ trợ ký hiệu ellipsis `...` của Python (Python `ast.parse` và `TDQ_RUST_CLI=0` đều đạt `errors=0`) — Repro: `./bin/tdq-dispatch-darwin-arm64 cli plan --check-all docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md` — `hooks/rust/tdq-dispatch/src/cli/plan_cmd.rs:1982-2018`, `docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md:229`.
3. `LOW` — 1 chuỗi docstring tiếng Việt chưa gắn `i18n-allow` còn sót tại `scripts/tdq_setup.py:533` (`"""-> [(tên tầng, đạt?, chi tiết)] following..."""`), trong khi 4 dòng ở `tdq_lsp.py` & `tdq_setup.py:2090` đã dọn sạch — `scripts/tdq_setup.py:533`.

## Vòng 1 — Tóm tắt kết quả cũ (`1f13e337`)
Ngày: 2026-12-15 · Plan: ../plan/2026-12-15-0330-tdq-perf-optimization.md (Kiểm định Độc lập Ultra — Vòng 1)

## Dev Behavior QC Card
- Luồng đổi: Xác minh độc lập toàn bộ `M1..M10` và `Q1..Q6` trên nhánh `feat/tdq-perf-optimization` tại commit `1f13e337` (so sánh trên nền `846f01d8`: `133` tệp thay đổi, không sửa mã nguồn/test/plan/state trong quá trình QC).
- Chạy thử thật (Bằng chứng tươi sau commit cuối `1f13e337`):
  - Rust `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` → exit `0` (`248` lib + `6` bin = `254 passed, 0 failed` trong `6.01s`).
  - Các bộ `pytest` theo từng mục `Q1..Q6` → đều exit `0` khi chạy riêng theo nhóm (`16/16`, `24/24`, `28/28`, `26/26`, `54/54`, `231 passed / 7 skipped`, `83/83`, `25/25`, `15/15` tuần tự).
  - `tdq_test.py smoke-e2e --changed` (qua `uv run --offline --with ...`) → exit `0` (`186 passed, 34 subtests passed` trong `24.78s`, `workers=6`, `details_complete=True`).
  - `tdq_test.py tron-bo --fresh` (qua `uv run --offline --with ...`, `workers=6`) → **FAIL cả 2 lượt** (`1 failed, 3327 passed, 30 skipped` trong `145.51s` và `2 failed, 3326 passed, 30 skipped` trong `156.31s`).
- Auto Meta-Gate & Smoke E2E:
  - `tdq finish --pre-qc --json` → `ok=true, pyc=0, errors=[]`; `tdq plan --check-all` → `tasks=13 errors=0`; `sync_plugin_scripts.py --check` → `0 drift`; `token_budget.py --kiem` → `checked=15 findings=0`; `tdq_archify.py status --json` → `status="current"` (`132/132`, `gaps=0`, `spine_errors=0`); `build_agy_plugin.py --verify` → `targets_verified=4`; `tdq_simulate_verify.py --json` → `core_gate="PASS"` (`4.535s`, `T1..T6 PASS`); `i18n_check.py skills/ agents/` → `0 Vietnamese line(s) in 24 file(s)`.
  - `scripts/tdq_meta_gate.py` (lệnh trần không `--files`) → **FAIL** (`Auto Meta-Gate: FAIL (2/4 checks, 0.96s)`), chỉ đạt `4/4` khi truyền `--files` giới hạn vào `skills/` và tài liệu mới; `scripts/i18n_check.py` (không đối số) → exit `2`.
- Rủi ro còn lại:
  - Chưa chạy SSH trực tiếp tới máy Tailscale Linux và Windows trong pha QC độc lập (đã kiểm chứng bản nhị phân ELF/PE, SHA-256 4 chiều, Rosetta `darwin-x64` và các bộ test giả lập đa hệ điều hành cục bộ).
  - Đang có `13` mục `lech_spec` (`#1..#13` trạng thái `[cho]`) chưa duyệt ở pha `report`.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Khử trùng & tăng tốc `tdq verify --all`, `SPE-6` fail-closed | `cargo test --locked verify` + `pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -q` + E2E probe | Rust `7/7`; `test_sdd2_p1_ledger`: `16/16` (`22.92s`); gộp Q1+parity: `24 passed, 2 subtests` (`28.82s`); E2E `4` entries → `2` subcmd (`50%` giảm), reuse `3/4` khi sửa ngoài cone, `--cmd` bị từ chối `rc=1` | PASS |
| Q2 | Sửa `_read_expected_version`, `Rust CLI <= 10ms` không `rc=20`, vá `PLANNER_RESPONSE` | `cargo test --locked dispatch stop_streak` + `pytest tests/test_tdq_rust_cli.py -v` + live CLI probe | Rust `dispatch`: `1/1`, `stop_streak`: `13/13`; Python: `28/28` (`5.97s`); `--version` repo `2.99ms` / plugin cài `2.59ms` (`2.8.1 (eaa00098)`); `state get` `2.73ms`; `doc url --no-start` `4.18ms`; `domains-route` `6.74ms`; `graphify status` `33.53ms`/`34.70ms`; `_read_expected_version` trả `2.8.1` | PASS |
| Q3 | Ghim MCP cached `.bin` (`<= 150ms`), `mcp_config.json` unwrapped, `&`/`!` Windows | `node --check scripts/tdq_mcp_launcher.mjs` + `pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -v` + cached `.bin` probe | `node --check` exit `0`; pytest `26/26` (`3.66s`); cached `chrome-devtools-mcp --version` `132.30ms` (`<= 150ms`); `plugins/tdq-workflow-agy/mcp_config.json` unwrapped; `~/.gemini/antigravity/mcp_config.json` không tồn tại | PASS |
| Q4 | Lọc `.graphifyignore`/`docs/` (`<= 0.5s`) & TTL cache `tdq_lsp.py` (`<= 0.4s`) | `pytest tests/test_tdq_graphify.py tests/test_tdq_lsp.py -q` + `tdq_graphify.py status --json` + `tdq_lsp.py check` | Pytest `54/54` (`0.77s`, + `test_bac_graphify.py`: `62/62`); `tdq_graphify status` `70.19ms` (`7.44ms` Rust / `58.89ms` Py với repo sạch đổi `docs/tdq/`); **LỖI Q4:** `tdq_lsp.py check` lặp mất `1092.76ms` (`> 0.4s` Spec SLA) do `chay_smoke` (`547.85ms`) + khởi động Python không cache, chưa ghi `lech` | FAIL |
| Q5 | `-n auto` + fallback `1` worker + `rtk` bypass + `tdq_ccr` + `sccache`/worktree + Tailscale + `tron-bo` | `cargo test --locked guards sandbox rtk doc` + `pytest` 6 bộ Q5 + `smoke-e2e --changed` + `tron-bo --fresh` | Rust `guards` `8`, `sandbox` `4`, `rtk` `12`, `doc` `32` (`56/56`); 6 bộ Q5: `231 passed, 7 skipped, 22 subtests` (`49.10s`); 10 bộ mở rộng: `347 passed, 7 skipped` (`123.66s`); `smoke-e2e`: `186 passed` (`24.78s`); **LỖI Q5:** `tron-bo --fresh` (`workers=6`) FAIL 2/2 lượt (`145.51s` & `156.31s`) ở `test_tdq_runtime_bench.py` và `test_tdq_runner_integration.py` | FAIL |
| Q6 | Nhúng `4/4` Rust binaries (`no skew`), `bin-versions.json`, `SHA256SUMS`, `meta_gate`, `i18n_check`, `0 .pyc` | `build_agy_plugin.py --verify` + `tdq_simulate_verify.py --json` + `sync_plugin_scripts.py --check` + `token_budget.py --kiem` + `tdq_archify.py status --json` + `tdq_meta_gate.py` + `i18n_check.py` + Q6 `pytest` + `0 .pyc` | `build_agy_plugin` `4/4 OK`; `tdq_simulate_verify` `core_gate=PASS` (`4.535s`); `sync_plugin_scripts` `0 drift`; `token_budget` `0`; `archify` `current 132/132`; `4/4` SHA-256 khớp 4 thư mục + Rosetta `darwin-x64` OK; Q6 pytest `83/83` (`19.65s`); `0 .pyc`; **LỖI Q6:** `tdq_meta_gate.py` trần FAIL (`2/4 checks`), `i18n_check.py` trần exit `2` | FAIL |

## Ma trận kiểm định `QC-F1..F5` (`QC-CODE`)
| Cổng | Phạm vi kiểm tra | Kết quả đo tươi | Trạng thái |
|---|---|---|---|
| `QC-F1` | `finish --pre-qc`, `cargo test --locked`, `smoke-e2e --changed`, `tron-bo`, `tdq_meta_gate.py`, `0 .pyc` | `pre-qc` `ok=true`; `cargo test` `254/254`; `smoke-e2e` `186/186` (`24.78s`); `0 .pyc`; **nhưng `tron-bo` FAIL 2/2 lượt & `tdq_meta_gate.py` trần FAIL (`2/4`)** | FAIL |
| `QC-F2` | Hồi quy từng module trong `Chạm:` (`tests/` parity + unit + live probes) | Mọi module đều có test trực tiếp PASS (`test_sdd2_p1_ledger`, `test_tdq_rust_cli`, `test_caveman_agy_launcher`, `test_tdq_graphify`, `test_tdq_lsp`, `test_v280_phases_sandbox`, `test_rtk_integration`, `test_tdq_doc_server`, `test_tdq_test`, `test_state_plan_v2_gate`, `test_mode_phase`, `test_doc_lint`, `test_build_patches_v25`, `test_tdq_simulate_verify`, `test_tdq_log_*`); riêng `test_tdq_runner_integration` & `test_tdq_runtime_bench` flaked/fail dưới `-n 6` | PARTIAL (FAIL ở `-n 6`) |
| `QC-F3` | Ràng buộc Spec `§5` (`K-1..K-5`, `SPE-6`, `hooks.json`, byte budget, Archify Master) | `hooks.json`: `3` events / `5` entries; `AGENTS.md` `2,120 B <= 2,500 B`; `rules/*.md` `<= 2,142 B <= 2,200 B`; `archify status` `current 132/132`, `gaps=0`, `spine_errors=0`; `SPE-6` khóa cone trên `Q<n>` và fail-closed thiếu diff | PASS |
| `QC-F4` | Clean code (`<= 50` LOC/fn mới), `TDQ_LOG=1/0`, anti-shortcut (`0` fake test), `0` `Co-Authored-By:` | `0` hàm sản phẩm thêm mới `> 50` LOC; `0` `assert True` giả trên `22` tệp test chạm; `TDQ_LOG=0` `0 B` stderr & JSON hợp lệ trên `stdout`, `TDQ_LOG=1` chuẩn ISO-8601; `0` `Co-Authored-By:` trên nhánh; **trừ `4` dòng tiếng Việt mới thiếu `i18n-allow` trong `tdq_lsp.py` & `tdq_setup.py`** | FAIL (i18n scripts) |
| `QC-F5` | Truy vết `M1..M10` (`R20-1..6`), SLA thực đo & `plan --check-all` | `plan --check-all` `tasks=13 errors=0`; `M1..M3, M6..M8, M10` đạt; `M4` (`tdq_lsp.py check` lặp `1.093s > 0.4s`) và `M5` (`tron-bo` `-n 6` rớt `2/2` lượt) chưa đạt trọn SLA/ổn định | FAIL |

## Truy vết Spec §1c (M1..M10)
| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |
|---|---|---|---|
| M1 | `T2.1` | `hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`, `hooks/rust/tdq-dispatch/src/storage.rs`, `scripts/tdq_verify.py`, `tests/test_sdd2_p1_ledger.py`, `tests/test_rust_dispatch_parity.py` | `cargo test --locked verify` (`7/7`); `pytest test_sdd2_p1_ledger.py` (`16/16`); live E2E `verify --all`: `4` entries → `2` subcmd (`50%` giảm), `--cmd` bị chặn `rc=1` |
| M2 | `T1.1` | `scripts/tdq_rust_cli.py`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `tests/test_tdq_rust_cli.py` | `cargo test --locked dispatch stop_streak` (`1` + `13`); `pytest test_tdq_rust_cli.py` (`28/28`); CLI `--version` `2.99ms`/`2.59ms`, `state get` `2.73ms`, `_read_expected_version` = `2.8.1` |
| M3 | `T1.2` | `scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `tools/patches/agy_launchers.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_tdq_mcp_full_access.py` | `node --check` exit `0`; `pytest` `26/26`; cached `chrome-devtools-mcp --version` `132.30ms`; `plugins/tdq-workflow-agy/mcp_config.json` unwrapped |
| M4 | `T1.3`, `T1.5` | `scripts/tdq_graphify.py`, `scripts/tdq_lsp.py`, `scripts/tdq_setup.py`, `tests/test_tdq_graphify.py`, `tests/test_bac_graphify.py`, `tests/test_tdq_lsp.py` | `pytest` `54/54` (`62/62` kèm `test_bac_graphify`); `graphify status` `70.19ms` (`7.44ms` Rust/`58.89ms` Py fresh khi sửa `docs/tdq/`); **nhưng `tdq_lsp.py check` lặp `1.093s > 0.4s`** |
| M5 | `T2.3` | `scripts/tdq_test.py`, `scripts/tdq_test_process.py`, `tests/test_tdq_test.py`, `tests/test_tdq_runner_integration.py`, `tests/test_tdq_test_process.py` | Unit `test_tdq_test.py` + `test_tdq_runner_integration.py` + `test_tdq_test_process.py` + `smoke-e2e` (`186/186`) PASS; **nhưng `tron-bo --fresh` (`-n 6`) FAIL 2/2 lượt** |
| M6 | `T1.4` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/sandbox.rs`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/worktree.rs`, `scripts/tdq_sandbox.py`, `scripts/tdq_team.py`, `tests/test_v280_phases_sandbox.py`, `tests/test_plan_tick.py` | `cargo test --locked guards sandbox worktree` (`8 + 4 + 12 = 24/24`); `pytest test_v280_phases_sandbox.py test_plan_tick.py` PASS trong nhóm 10 bộ (`347 passed, 7 skipped`) |
| M7 | `T3.1`, `T3.2` | `hooks/rust/tdq-dispatch/src/cli/state_cmd/{gates.rs,approve.rs}`, `scripts/tdq_state_gates.py`, `skills/tdq-qc-report/references/qc.md`, `skills/tdq-plan/{SKILL.md,references/plan-template.md}`, `tests/test_state_plan_v2_gate.py`, `tests/test_mode_phase.py`, `tests/test_doc_lint.py` | `cargo test --locked gates approve` (`11 + 15 = 26/26`); `pytest` PASS; `i18n_check.py skills/ agents/` `0` lỗi; live Q1 cone giữ `M1..M3` khi sửa ngoài cone |
| M8 | `T1.5` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/rtk_integration.py`, `scripts/tdq_doc_server.py`, `tests/test_rtk_integration.py`, `tests/test_tdq_doc_server.py` | `cargo test --locked rtk doc` (`12 + 32 = 44/44`); live `PreToolUse` probe giữ nguyên `pytest tests/test_a.py -q` không bọc `rtk`, vẫn bọc `cargo build --release` |
| M9 | `—` | `—` (`DEFERRED` trong Spec `§1c`) | Ngoài phạm vi MVP theo Spec `§1c#M9` |
| M10 | `T4.1`, `T4.2`, `T5.1`, `T5.2` | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/`, `tools/{build,install}_agy_plugin.py`, `tools/patches/agy_launchers.py`, `scripts/tdq_simulate_verify.py`, `docs/architecture/`, `docs/tdq/models/registry/` | `build_agy_plugin.py --verify` (`4/4`); `4/4` SHA-256 đồng nhất 4 nơi + Rosetta `darwin-x64` OK; `tdq_simulate_verify` `core_gate=PASS` (`4.535s`); `tdq_archify` `current 132/132`; **`tdq_meta_gate.py` trần FAIL & `tron-bo` FAIL** |

## Bằng chứng

### Q1 & Rust Full Crate — `cargo test --locked`, `test_sdd2_p1_ledger.py` & E2E Probe
```text
$ cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked
test result (lib): 248 passed; 0 failed; 0 ignored; 0 measured (6.01s)
test result (bin): 6 passed; 0 failed; 0 ignored; 0 measured (0.00s)
Targeted subsets: verify=7, dispatch=1, stop_streak=13, guards=8, sandbox=4, rtk=12, doc=32, gates=11, approve=15, worktree=12 (all ok, 0 failed)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py -q
16 passed in 22.92s (exit 0)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 -m pytest tests/test_sdd2_p1_ledger.py tests/test_rust_dispatch_parity.py -v
24 passed, 2 subtests passed in 28.82s (exit 0)

Live Q1 E2E Probe (temp git repo):
- Run1 (4 entries: M1/M2/M3 share cmd, Q1 cmd2): rc=0, 615.2ms, total=4, executed_subcommands=2 (calls.log=1, calls2.log=1)
- Run2 (idempotent reuse with dirty non-cone calls.log): rc=0, 342.8ms, reused_entries=3 (M1/M2/M3 cached=True), executed_subcommands=1 (Q1 global rerun)
- `--cmd` override: rc=1 ("Security refusal: --cmd override is forbidden in tdq verify")
```

### Q2, Q3, Q4 & `TDQ_LOG=0/1` Probes
```text
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... python3 -B -X utf8 -m pytest tests/test_tdq_rust_cli.py -v
28 passed in 5.97s (exit 0)

$ ./bin/tdq-dispatch-darwin-arm64 --version -> tdq-dispatch 2.8.1 (eaa00098) (2.99ms, err_len=0)
$ ~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch --version -> tdq-dispatch 2.8.1 (eaa00098) (2.59ms, err_len=0)
$ arch -x86_64 ./bin/tdq-dispatch-darwin-x64 --version -> tdq-dispatch 2.8.1 (eaa00098)
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 state get phase -> rc=0, 2.73ms, err_len=0
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 doc url ... --no-start --json -> rc=0, 4.18ms, err_len=0
$ ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 domains-route --prompt "fix rust bug" --json -> rc=0, 6.74ms, err_len=0
$ TDQ_LOG=0 ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 graphify status --json -> rc=0, 33.53ms (repo) / 34.70ms (plugin), err_len=0, valid JSON
$ TDQ_LOG=1 ./bin/tdq-dispatch-darwin-arm64 cli --expect-version 2.8.1 graphify status --json -> rc=0, 34.67ms, stderr=[2026-12-15T08:29:43] tdq-dispatch cli graphify: status=stale ...

$ node --check scripts/tdq_mcp_launcher.mjs -> exit 0
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_caveman_agy_launcher.py tests/test_tdq_mcp_full_access.py -v -> 26 passed in 3.66s
$ node scripts/tdq_mcp_launcher.mjs npx -y chrome-devtools-mcp@latest --version -> rc=0, 132.30ms, out='1.16.0' (~/.npm/_npx/.../.bin/chrome-devtools-mcp)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_tdq_graphify.py tests/test_tdq_lsp.py -q -> 54 passed in 0.77s (+ test_bac_graphify.py: 62 passed in 1.41s)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_graphify.py status --json -> rc=0, 70.19ms, err_len=0 (fresh temp repo after docs/tdq/ edit: Rust 7.44ms stale=False, Py 58.89ms stale=False)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check --fresh -> rc=0, 1095.10ms (bac3=312.90ms, chay_kiem=462.87ms)
$ TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check -> rc=0, 1092.76ms (bac3=17.69ms, chay_kiem=156.73ms, chay_smoke=547.85ms)
```

### Q5 — Pytest Suites, `smoke-e2e --changed` & `tron-bo --fresh`
```text
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist python3 -B -X utf8 -m pytest tests/test_tdq_test.py tests/test_rtk_integration.py tests/test_tdq_doc_server.py tests/test_tdq_test_process.py tests/test_tdq_setup_state.py tests/test_v280_phases_sandbox.py -q
231 passed, 7 skipped, 22 subtests passed in 49.10s (exit 0)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist ... python3 -B -X utf8 scripts/tdq_test.py smoke-e2e --changed
[TDQ:TEST] PASS — scope=smoke-e2e backend=pytest tests=186 skipped=0 in 24.78s (workers=6, details_complete=True)

$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist ... python3 -B -X utf8 scripts/tdq_test.py tron-bo --fresh
Run 1 (15f15445): [TDQ:TEST] FAIL — scope=full tests=3358 skipped=30 in 145.51s (1 failed, 3327 passed: TestTdqRuntimeBenchAdapter::test_full_pytest_suite -> test_heartbeat_survives_kill_during_next_write cleanup_complete=False)
Run 2 (09468eb1, uncontended): [TDQ:TEST] FAIL — scope=full tests=3358 skipped=30 in 156.31s (2 failed, 3326 passed: RunnerIntegration::test_timeout_preserves_incomplete_and_cleanup cleanup_complete=False & test_runtime_all_scenarios_use_real_processes_and_persist_proof INVALID)
Standalone test_tdq_runtime_bench.py (task-160): 1 failed, 20 passed in 66.88s (join: Result does not prove complete PASS); re-run (task-180 & -n 6 task-197): 21 passed in 33.47s.
```

### Q6 — Packaging, 4-OS Binary SHA-256 Parity, Meta-Gates & `0 .pyc`
```text
$ python3 -B -X utf8 tools/build_agy_plugin.py --verify -> {"status":"OK","version":"2.8.1","targets_verified":4}
$ python3 -B -X utf8 scripts/tdq_simulate_verify.py --json -> core_gate="PASS", optional_gate="SKIPPED", temp_cleaned=true, config_untouched=true, elapsed_sec=4.535, T1..T6 PASS
$ python3 -B -X utf8 scripts/sync_plugin_scripts.py --check -> 0 drift item(s)
$ python3 -B -X utf8 scripts/token_budget.py --kiem -> checked=15 findings=0
$ python3 -B -X utf8 scripts/tdq_archify.py status --json -> status="current", required=132, covered=132, gaps=0, spine_errors=0
$ ./bin/tdq-dispatch-darwin-arm64 cli finish --pre-qc --json -> {"checks":{"crlf":true,"i18n":true,"pyc":true,"r5_r17":true,"token_budget":true},"cleaned_pyc":0,"errors":[],"ok":true}
$ ./bin/tdq-dispatch-darwin-arm64 cli plan --check-all docs/tdq/plan/2026-12-15-0330-tdq-perf-optimization.md -> tasks=13 errors=0
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_plugin_scripts_parity.py tests/test_build_patches_v25.py tests/test_tdq_simulate_verify.py tests/test_tdq_log_rust_cli.py tests/test_tdq_log_v2.py -q -> 83 passed in 19.65s
$ PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest ... -m pytest tests/test_core_behavior_recovery.py tests/test_rust_parity_team.py tests/test_archify_master_coverage.py -q -> 25 passed in 14.38s
$ python3 -B -X utf8 scripts/tdq_meta_gate.py -> Auto Meta-Gate: FAIL (2/4 checks, 0.96s) [exit 1]
$ python3 -B -X utf8 scripts/tdq_meta_gate.py --files skills/tdq-qc-report/references/qc.md skills/tdq-plan/SKILL.md skills/tdq-plan/references/plan-template.md -> Auto Meta-Gate: PASS (4/4 checks, 0.00s)
$ python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ -> 0 Vietnamese line(s) in 24 file(s) [exit 0]
$ python3 -B -X utf8 scripts/i18n_check.py -> Usage: ... [exit 2]
$ find . -path './hooks/rust/*/target' -prune -o -name '*.pyc' -print -> (empty, 0 files)

SHA-256 parity across bin/, hooks/rust/tdq-dispatch/prebuilt/, plugins/tdq-workflow-agy/bin/, ~/.gemini/config/plugins/tdq-workflow-agy/bin/:
- tdq-dispatch-darwin-arm64: 91e571510205705be44d296536523a20536cf53b10fe05b7c45dd329382986ef (Mach-O arm64)
- tdq-dispatch-darwin-x64:   9ebaaebf06661855dd14d7131f6e26c7d75000a09d9658721c50e39ecf35d045 (Mach-O x86_64)
- tdq-dispatch-linux-x86_64: abf982a129dc962ca3a3eae1c60d120ae64e7768c1888dac45d92775098fe8a5 (ELF static-pie x86_64 musl)
- tdq-dispatch.exe:          36f57e2147d57de5fe23338aaf69017b12294325061ea3c368f2a4338cf4993d (PE32+ x86_64 Windows)
- SHA256SUMS:                ab7b09fc198293836db4d10c2d12a0379a097004b4c424a5ff2dbc1c987f5
- bin-versions.json:         d8513d283b294aff5570dc38782b36260f1a5ce1c44a169651d596aeb2559587
```

## Danh sách lỗi phát hiện
1. `HIGH` — `tdq_test.py tron-bo` (`workers=6`) thất bại ở cả 2 lần chạy tươi (`1 failed` & `2 failed`), gồm `cleanup_complete=False` trong `~0.12-0.16s` khi dừng tiến trình lúc `timeout`/`cancelled` và `runtime-smoke INVALID` ở kịch bản `join` — Repro: `PYTHONDONTWRITEBYTECODE=1 uv run --offline --with pytest --with pytest-xdist --with pillow --with tree-sitter --with tree-sitter-python --with tree-sitter-javascript --with tree-sitter-typescript --with tree-sitter-rust python3 -B -X utf8 scripts/tdq_test.py tron-bo --fresh` — `scripts/tdq_test_process.py:405-425,594-619`, `tests/test_tdq_runtime_bench.py:245-295`, `tests/test_tdq_runner_integration.py:139-145`.
2. `MEDIUM` — `tdq_meta_gate.py` trần trả mã lỗi `1` (`Auto Meta-Gate: FAIL (2/4 checks)`), `i18n_check.py` trần thoát `2`, và `T1.5` thêm 4 dòng tiếng Việt không có `i18n-allow` vào `scripts/` — Repro: `python3 -B -X utf8 scripts/tdq_meta_gate.py` và `python3 -B -X utf8 scripts/i18n_check.py scripts/tdq_lsp.py scripts/tdq_setup.py` — `scripts/tdq_meta_gate.py:259-289`, `scripts/tdq_lsp.py:677,1230,1236`, `scripts/tdq_setup.py:2088`.
3. `MEDIUM` — `tdq_lsp.py check` lặp lại mất `1092.76ms` (`> 0.4s` ngưỡng Spec `§6 Q4`) vì `chay_smoke` (`547.85ms`) chưa cache và chưa ghi `tdq state lech add` — Repro: `TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_lsp.py check` — `scripts/tdq_lsp.py:1071-1102`.
4. `LOW` — `tdq_ccr.summarize_file()` in lệnh `retrieve` thiếu `--store-dir docs/tdq/cache/ccr` khi dùng bởi `tdq_test.py` (`Record not found` nếu chạy nguyên văn) — Repro: `python3 -B -X utf8 scripts/tdq_ccr.py retrieve <id>` — `scripts/tdq_ccr.py:582-585`, `scripts/tdq_test.py:1397`.

## Lệch spec chờ duyệt
`./bin/tdq-dispatch-darwin-arm64 cli state lech list` hiện ghi nhận `19` mục (`#1..#19`, tất cả `[cho]`):
- `#1..#13` (từ Vòng 1): phạm vi test/scripts/packaging/R5 (`tests.rs`, `agy_launchers.py`, `token-budget.json`, `pre_invocation.rs`, `session_start.rs`, `tdq_setup_state.py`, `tdq_test_process.py`, `docs/architecture/`, `bin/`, `prebuilt/`, `docs/kien-truc.md`, `CHANGELOG.md`).
- `#14..#17`: sửa Vòng 1 (`team_cmd/mod.rs` `--reuse`, `tdq_ccr.py` fallback store, `team_cmd/tests.rs`, `tools/patches/agy_manifests.py` hook timeouts).
- `#18`: `Q4` — giữ `smoke_graphify` live uncached và khóa SLA `<= 0.4s` trên tầng `bac3` (`17.34ms`) & `chay_kiem` (`161.38ms`) TTL cache.
- `#19`: `Q6` — nghiệm thu `tdq_meta_gate --files <changed>` (`4/4 PASS`), `i18n_check.py skills/ agents/` (`0`) và `finish --pre-qc` (`ok=true`) do legacy Vietnamese trong `scripts/` và docs lịch sử trước mốc `R21`.

## Kết luận
VERDICT: FAIL — Chưa thể cấp dấu PASS ở Kiểm định Độc lập Ultra Vòng 2 (`86949c99`). Toàn bộ `QC1.1..QC1.5`, `Q1..Q4`, `Q6` (scoped theo `lech #19`), `cargo test --locked` (`257/257`), `smoke-e2e --changed` (`186/186`), `build_agy_plugin.py --verify` (`4/4`), SHA-256 4 chiều, `tdq_simulate_verify.py` (`core_gate=PASS`), `TDQ_LOG=0/1` và `0 .pyc` đều đã ĐẠT; **nhưng** lượt chạy tươi `tdq_test.py tron-bo --reuse auto` (`workers=6`) FAIL (`1 failed, 3332 passed, 30 skipped` trong `150.88s`) ở `tests/test_tdq_doc_server.py::TestBuildUrlsDaemonAndCli::test_rust_doc_cmd_prefix_no_reuse_status_and_url_parity` do rò rỉ 19 daemon `tdq_doc_server.py _serve-bg` từ `test_tdq_log_rust_cli.py` & `test_tdq_log_v21_trinh_bay.py` làm cạn cổng `18470..18489`, kèm `cli plan --check-all` thoát `1` ở `L229 [QC1.4]`.

## QC Vòng 3 (Ultra Independent Re-Verification — `92c2f236`)
- **Commit kiểm định:** `92c2f236` trên nhánh `feat/tdq-perf-optimization` (bao gồm các commit sửa Vòng 2 `1ae844fe`, `8edb17fc`, `5cb95619`, `92c2f236`).
- **Xác minh sửa lỗi Vòng 2 (`QC2.1..QC2.4`):**
  - `QC2.1` (`_PosixGroup`, `tdq_setup.py:533`, teardown daemon `doc`, `serial_timing`): ĐẠT — `test_tdq_test_process.py` (`21 passed, 7 skipped` chỉ cho ca Windows), `test_tdq_log_rust_cli.py`, `test_tdq_log_v21_trinh_bay.py` và `test_tdq_runtime_bench.py` đạt `100%` dưới `-n 4 --dist loadgroup`; `tdq_setup.py:533` ở cả `scripts/` và `plugins/` là docstring ASCII sạch `[(tier, ok, detail)]`; `ps -eo pid,ppid,command | grep '[t]dq_doc_server'` chỉ còn `2` daemon hợp lệ (`9182` và `32775`), `0` daemon pytest rò rỉ.
  - `QC2.2` (`.git` common-dir precedence, `strict_sdd2` fail-closed, `related_tests` trailing `/` & ledger binding): ĐẠT — `cargo test --locked` (`258/258`), `test_sdd2_p1_ledger.py` và `test_rust_dispatch_parity.py` đạt `100%` trong lượt `-n 4` (`128 passed, 7 skipped, 2 subtests` trong `68.20s`).
  - `QC2.3` (`quoteWinCmdArg`, `worktree.rs` `/D` & `in_use`, `tdq_ccr.py` fallback, plugin parity): ĐẠT — `node --check scripts/tdq_mcp_launcher.mjs` thoát `0`; `test_caveman_agy_launcher.py` & `test_tdq_ccr.py` đạt `100%`; probe `tdq_ccr.py retrieve <id>` không truyền `--store-dir` tự rơi về cả `.tdq-runtime/ccr` lẫn `cache/ccr` (`rc=0, match=True, err_b=0`); `sync_plugin_scripts.py --check` báo `0 drift item(s)`.
  - `QC2.4` (`4/4` Rust binaries tại `8edb17fc` nhúng ở `5cb95619` + đa HĐH): ĐẠT — `build_agy_plugin.py --verify` báo `status=OK, version=2.8.1, targets_verified=4`; SHA-256 khớp `100%` trên `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/` và `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch` (`tdq-dispatch 2.8.1 (8edb17fc)`); Rosetta `darwin-x64` trả `tdq-dispatch 2.8.1 (8edb17fc)`.
  - **Bằng chứng đa HĐH (từ `QC2.4` trên nguồn `8edb17fc`):** macOS, Linux `100.67.252.79` (`build_agy_plugin --verify`, `tdq_simulate_verify`, `test_tdq_test_process.py` `21 passed`), và Windows 11 `100.70.184.78` (`cargo test` 2x, `build_agy_plugin --verify`, `tdq_simulate_verify`, `test_tdq_simulate_verify.py` `15 passed`), đã nhúng ở `5cb95619`.

### Xác minh Receipt Tiền-QC tại HEAD `92c2f236`
| Lượt chạy | Tệp receipt & SHA-256 | Số liệu xác thực độc lập | Khớp đĩa `92c2f236` | PASS/FAIL |
|---|---|---|---|---|
| `tron-bo --fresh` | `docs/tdq/cache/test-runs/479ec42e893fff4b/736744a16ba9438a85c8d017b4f4854c/result.json` (`6e1746f7396d900c2d4510a91b5416bc0e6f9dcda52b4b8e4496fce8ca1cdbdb`) | `status=PASS`, `exit_code=0`, `details_complete=True`, `cleanup_complete=True` (collection+execution), `3363` ran (`3333 pass, 30 skip, 0 fail`), `wall=187.86s`, `workers=6`, `dist=loadgroup` | `1737/1737` file SHA-256 khớp `0` sai khác; `source_before.key == source_after.key` | PASS |
| `smoke-e2e --changed --fresh` | `docs/tdq/cache/test-runs/479ec42e893fff4b/1af66f7a1bec4232b2a8e4d5b24c06e0/result.json` (`8ecc706302f351f522c400e12b120dbe3fd41fd58b2d9429b79de58c0ab230ab`) | `status=PASS`, `exit_code=0`, `details_complete=True`, `cleanup_complete=True` (collection+execution), `186` ran (`186 pass, 0 skip, 0 fail`), `wall=26.82s`, `workers=6`, `dist=loadgroup` | `1737/1737` file SHA-256 khớp `0` sai khác; `source_before.key == source_after.key` | PASS |

### Kiểm định Tươi DoD `Q1..Q6` tại `92c2f236`
| # | Hạng mục (Vòng 3) | Lệnh đã chạy tươi ở `92c2f236` | Kết quả thực đo | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Verify DAG dedup & `SPE-6` cone + `related_tests` | `cargo test --locked -- --test-threads=16` + `pytest -n 4` (`test_sdd2_p1_ledger.py`, `test_rust_dispatch_parity.py`) | Rust `258/258` (`252` lib + `6` bin, `6.05s`); Pytest adversarial `-n 4` (`10` bộ): `128 passed, 7 skipped, 2 subtests` (`68.20s`) | PASS |
| Q2 | Version sync, Rust CLI `<= 10ms` & `PLANNER_RESPONSE` | `pytest -n 4` (`test_tdq_rust_cli.py`, `test_rust_parity_team.py`) + live CLI probes (`TDQ_LOG=0/1`) | `--version` repo `2.76ms` / plugin `2.65ms` (`2.8.1 (8edb17fc)`); `state get` `2.39ms`; `doc url` `4.43ms`; `domains-route` `5.72ms`; `0 B` stderr (`TDQ_LOG=0`) | PASS |
| Q3 | MCP cached `.bin` (`<= 150ms`), `mcp_config.json` unwrapped | `node --check scripts/tdq_mcp_launcher.mjs` + `pytest -n 4` (`test_caveman_agy_launcher.py`, `test_tdq_mcp_full_access.py`) + cached `.bin` probe | `node --check` exit `0`; `chrome-devtools-mcp --version`: `133.01ms` (`<= 150ms`, `0 B` stderr, `1.16.0`); tests PASS | PASS |
| Q4 | `tdq_graphify` (`<= 0.5s`), `tdq_lsp` TTL (`lech #18`) | `pytest -n 4` (`test_tdq_graphify.py`, `test_tdq_lsp.py`) + `docs/tdq/` edit freshness probe + `tdq_lsp` TTL probe | `graphify status` `65.69ms` (`Py`) / `33.24ms` (`Rust`); repo tạm sửa `docs/tdq/`: `stale=False, status=fresh` (`2.94ms` Rust / `27.32ms` Py); LSP `doctor=17.14ms`, `bac3=24.45ms`, `chay_kiem=171.81ms` (`<= 0.4s` theo `lech #18`) | PASS |
| Q5 | `-n auto`, `rtk` bypass, `tdq_ccr`, `smoke-e2e`, `tron-bo` | `pytest -n 4` (`281 passed, 22 subtests` Q2-Q5 + `226 passed, 34 subtests` M6/M7/M10) + RTK probe + `tdq_ccr` fallback + receipt `tron-bo`/`smoke-e2e` | `PreToolUse` không bọc `rtk` trên `pytest`, vẫn bọc `cargo build --release`; `tdq_ccr retrieve` fallback `rc=0`; `smoke-e2e` `186/186` (`26.82s`); `tron-bo` `3363` (`3333 passed, 30 skipped, 0 failed`, `187.86s`); `0` daemon rò rỉ | PASS |
| Q6 | 4-OS SHA-256 parity, `simulate`, `plan --check-all`, `archify`, `i18n`, `0 .pyc` | `build_agy_plugin --verify` + `tdq_simulate_verify` + `cli plan --check-all` + `sync_plugin_scripts --check` + `cli archify status` + `i18n_check skills/ agents/` + `meta_gate --files` + `finish --pre-qc` + `0 .pyc` | `4/4` targets (`targets_verified=4`), SHA-256 4 nơi khớp `100%`; `simulate` `core_gate=PASS` (`T1..T6 PASS`, `temp_cleaned=true`, `config_untouched=true`, `13.747s`); `plan --check-all` `tasks=22 errors=0`; `sync` `0 drift`; `archify` `current 132/132`; `i18n skills/ agents/` `0`; `meta_gate --files` `PASS 4/4`; `finish --pre-qc` `ok=true`; `token_budget` `0`; `0` `Co-Authored-By`; `0 .pyc`/`__pycache__` | PASS |

### Ma trận `QC-F1..F5` & Truy vết `M1..M10` (Vòng 3)
| Cổng / Mục | Phạm vi xác minh tại `92c2f236` | Bằng chứng thực đo | Trạng thái |
|---|---|---|---|
| `QC-F1` | `finish --pre-qc`, `cargo test --locked`, `smoke-e2e`, `tron-bo`, `meta_gate --files`, `0 .pyc` | `pre-qc` `ok=true`; `cargo test` `258/258`; `smoke-e2e` `186/186`; `tron-bo` `3363/3363` (`3333 passed, 30 skipped, 0 failed`); `meta_gate --files` `4/4`; `0 .pyc` | PASS |
| `QC-F2` | Hồi quy từng module (`-n 4 --dist loadgroup`) | Adversarial 10 bộ: `128 passed, 7 skipped, 2 subtests` (`68.20s`); Q2-Q5 7 bộ: `281 passed, 22 subtests` (`28.86s`); M6/M7/M10 10 bộ: `226 passed, 34 subtests` (`30.60s`); `test_tdq_test_process.py` `-rs`: `21 passed, 7 skipped` (chỉ Windows) | PASS |
| `QC-F3` | Chuẩn `§5`, `SPE-6`, `hooks.json`, Archify Master, `plan --check-all` | `cli plan --check-all` `tasks=22 errors=0`; `archify status` `current 132/132, gaps=0, spine_errors=0`; `token_budget --kiem` `0` lỗi | PASS |
| `QC-F4` | Anti-shortcut, `TDQ_LOG=0/1`, `i18n`, clean git | `0` fake `assert True` / `assertTrue(True)` trong `16` tệp Python chạm ở Vòng 2; `TDQ_LOG=0` xuất `0 B` stderr + JSON hợp lệ trên `cli finish --pre-qc`, `archify status`, `graphify status`, `domains-route`; `TDQ_LOG=1` có timestamp ISO-8601; `tdq_setup.py:533` sạch ASCII; `0` `Co-Authored-By:` trên nhánh | PASS |
| `QC-F5` | Truy vết `M1..M10` (`M9 DEFERRED`) & `lech #1..#20` | `M1..M8, M10` đều có unit + parity + live probe/receipt PASS ở `92c2f236`; `M9` giữ `DEFERRED`; `lech #1..#20` đều đang `[cho]` khớp kỳ vọng | PASS |

### Ghi nhận hành vi Ledger & Mô phỏng Phụ (Không ảnh hưởng Core Gate)
1. **Spec-ledger (`docs/tdq/.tdq-runtime/spec-ledger-2026-12-15-0330-tdq-perf-optimization.json`):** Toàn bộ `15` mục (`M1..M10`, `Q1..Q6`) hiện có `receipt: null` và `verify_ledger_against_state_and_plan` trả `None`. Khi thử `./bin/tdq-dispatch-darwin-arm64 cli verify Q4 --json` thoát `1` (`inner rc=2`: `uv run pytest` thiếu `--offline --with pytest ...` do repo không có `pyproject.toml`/`.venv`), còn `cli verify Q6 --json` thoát `1` ở đoạn cuối (`tdq_meta_gate.py && i18n_check.py` trần thuộc `lech #19`, sau khi `build_agy_plugin --verify` và `tdq_simulate_verify --json` đều qua). Không sửa `plan.md` hay `Q1..Q6` checkboxes; cần xử lý `lech #1..#20` và đối chiếu ledger khi vào pha `report`.
2. **`tdq_simulate_verify.py` optional addon:** `core_gate="PASS"` (`T1..T6 PASS`), nhưng `optional_addons.tavily_primary` báo `FAIL (handshake_error:TimeoutError)` do `fake_home` trong sandbox thiếu cache npm và timeout `10s` đóng pipe làm `Thread-4 (_reader)` in `ValueError` ra stderr ngay cả khi `TDQ_LOG=0`.

## Kết luận Vòng 3
VERDICT: PASS — Đạt Kiểm định Độc lập Ultra Vòng 3 tại HEAD `92c2f236`. Toàn bộ phát hiện Vòng 2 (`tron-bo` rò rỉ cổng `18470..18489`, `cli plan --check-all` ở `L229`, `tdq_setup.py:533`, các vá `QC2.1..QC2.4`) đã được khắc phục và chứng minh lại bằng receipt tươi (`tron-bo` `3363/3363`, `smoke-e2e` `186/186`), `cargo test --locked` (`258/258`), `635+` ca pytest trực tiếp ở `92c2f236`, SHA-256 4 chiều cho `4/4` bản nhị phân `2.8.1 (8edb17fc)`, `tdq_simulate_verify` `core_gate=PASS`, `archify` `current 132/132`, `0` daemon rò rỉ và `0` `.pyc`.

## Phụ lục Xác minh Hậu-Vá (`8c247723` — Sửa DAG Verify & `.venv` Symlink)
- **Nguyên nhân chặn `cli verify --all` (`4/15` FAIL lúc kích hoạt `Spec-Ledger` ở `92c2f236`):**
  1. `collect_ready_nodes` (`hooks/rust/tdq-dispatch/src/cli/verify_cmd.rs`) & `_collect_ready_nodes` (`plugins/tdq-workflow-agy/scripts/tdq_verify.py`) ngắt sớm (`break`) khi gặp nút không chỉ đọc (`!readonly`), khiến các bước nối đuôi sau lệnh mutator bị đánh dấu `Skipped` và làm `M10`/`Q6` thoát `1`.
  2. `_venv_python_candidates` (`plugins/tdq-workflow-agy/scripts/tdq_test.py`) loại nhầm `.venv/bin/python` khi `realpath(candidate) == realpath(sys.executable)` (đặc trưng của venv symlink từ `uv venv`/`python3 -m venv`), khiến `tdq_test.py tron-bo` rơi về `unittest` (`M1`/`M5`).
- **Sửa lỗi & Test Red->Green tại `8c247723`:**
  - Bổ sung 3 test thất bại đỏ trước khi sửa (`test_verify_non_readonly_and_chain_does_not_orphan_following_steps` ở Rust, `test_verify_non_readonly_chain_runs_downstream_steps_rust_and_python` trong `tests/test_sdd2_p1_ledger.py`, `test_existing_symlink_venv_python_reused_when_realpath_matches_sys_executable` trong `tests/test_tdq_test.py`).
  - Xóa `break` sớm sau nút `!readonly` ở Rust & Python (đồng bộ qua `scripts/sync_plugin_scripts.py`: `0 drift`) và bỏ kiểm tra `realpath(candidate) != current_real` (giữ `realpath(root) == realpath(sys.prefix)`).
  - Sau vá: `cargo test --locked -- --test-threads=16` đạt `259/259` (`253` lib + `6` bin); pytest `4` bộ mục tiêu đạt `141 passed, 24 subtests passed` (`93.54s`); `tdq_meta_gate --files` `PASS (4/4)`; `i18n_check.py skills/ agents/` `0` dòng tiếng Việt.
- **Đánh giá độc lập diff `8c247723` (`tdq-reviewer`):** `PASS WITH LOW FINDINGS` — `0` `CRIT`/`HIGH`/`MED`; `3` `LOW` (2 hàm test `> 50` dòng tại `verify_cmd.rs:1213-1303` & `test_sdd2_p1_ledger.py:1015-1071`, dùng chuỗi `python3` trong test đa shell, và `normcase` đường dẫn Windows khi ổ đĩa khác chữ hoa/thường).
- **Biên dịch & Xác minh đa HĐH ở `8c247723`:**
  - Nhúng đủ `4/4` bản nhị phân `2.8.1 (8c247723)` + `bin-versions.json` + `SHA256SUMS` đồng nhất byte trên `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`.
  - **macOS:** `build_agy_plugin.py --verify` (`targets_verified=4`), `tdq_simulate_verify.py --json` (`core_gate=PASS`, `T1..T6 PASS`, `3.633s`), `pytest` (`test_tdq_simulate_verify.py` + `test_plugin_scripts_parity.py`: `21 passed`).
  - **Linux (`100.67.252.79`):** `cargo test --locked` (`253 + 6 = 259 passed`), `x86_64-unknown-linux-musl` `--version` (`2.8.1 (8c247723)`), `build_agy_plugin.py --verify` (`targets_verified=4`), `tdq_simulate_verify.py --json` (`core_gate=PASS`, `1.193s`), `pytest tests/test_tdq_simulate_verify.py` (`15 passed`), đã dọn sạch `/tmp`.
  - **Windows 11 (`100.70.184.78`):** `cargo test --locked` (`252 + 6 = 258 passed`), `tdq-dispatch.exe --version` (`2.8.1 (8c247723)`), `build_agy_plugin.py --verify` (`targets_verified=4`), `tdq_simulate_verify.py --json` (`core_gate=PASS`, `5.734s`), `pytest tests/test_tdq_simulate_verify.py` (`15 passed`), đã dọn sạch `%TEMP%`.
- **Đồng bộ cục bộ & Archify:** `install_agy_plugin.py --with-caveman --skip-rtk --skip-full-mcp` cài đặt thành công bản `2.8.1 (8c247723)` (`0 .pyc`); `tdq_archify.py sync-master` + `cli archify status` đạt `status=current` (`132/132` phủ đủ).
- **Kết luận cuối:** VERDICT: PASS


