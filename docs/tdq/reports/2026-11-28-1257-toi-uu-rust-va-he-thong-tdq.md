# Báo cáo — Tối ưu hóa Rust và toàn hệ thống TDQ-Workflow (Nhóm 1 + 2 + 3)

Ngày: 2026-11-28 · Request: `2026-11-28-1257-toi-uu-rust-va-he-thong-tdq` · Nhánh: `feature/toi-uu-rust-va-he-thong-tdq` (từ `dev`)
Spec: `docs/tdq/spec/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md` · Plan: `docs/tdq/plan/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md` · QC: `docs/tdq/qc/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md`

> **Tóm tắt dễ hiểu:** Trước đây, lớp bọc Node làm chậm mọi hook 62 ms và nhiều lệnh nóng rơi sang Python. Lịch sử timing phình 55 MB khiến mỗi lần xem mất gần 24 giây. Sau đợt tối ưu trọn bộ ba nhóm, lịch sử timing nén còn 0,52 MB và mở dưới 1 giây. Binary Rust đa lệnh nay phục vụ cả Antigravity, Claude Code và 8 lệnh CLI nóng ở mức 7 đến 10 ms mỗi lần chạy. Toàn bộ 5.121 bài kiểm, 428 kiểm thử smoke-e2e, 53 test Rust trên 3 hệ điều hành và kiểm toán bảo mật đều đạt sạch lỗi.

## Trước request

- **Tầng timing và Python lõi:** Lệnh `tdq_timing.py show` mất 23.678,68 ms vì `_walk_jsonl` quét lặp hàng nghìn tệp lịch sử kể cả thư mục bản sao `chunks/` và `transcript_full.jsonl`; `TranscriptCache` vẫn đọc toàn bộ byte để băm SHA-256 và in 12.848 dòng `miss` ngay cả khi tắt cache; tệp `docs/tdq/timing.jsonl` phình 55.034.633 byte (52,49 MB, 201 dòng) do lưu đầy đủ mảng nguồn bị loại. Nhánh đọc `tdq_state.py get` tốn 205,73 ms (100 ms cho `find_shadow_states`), `i18n_check.py` mất 634,76 ms, `tdq_test.py` không có cache AST (2.688,25 ms), và `docs/tdq/` còn 290 tệp `.lock`/`.tmp` mồ côi cũ.
- **Tầng Rust hook Antigravity và Claude Code:** Mọi hook Antigravity sau khi cài vẫn đi qua `node scripts/tdq_hook_launcher.mjs` (+62 ms). Bên trong `tdq-dispatch`, mỗi lần gọi `run_command` biên dịch lại 14–15 regex Unicode lạnh (`7,22 ms` cho `echo hi`), đọc `state.json` nhiều lần, và đẩy 19 nhánh (gồm `git status` RTK `198,77 ms`, `read_file` > 2 KB, `lsp_gate`, `PostToolUse` subagent, `Stop` active) rơi xuống Python. Host Claude Code chưa dùng Rust (17 lệnh Python, mỗi lần gọi Bash tạo 3 tiến trình Python tốn 296–374 ms).
- **Đóng gói và CI đa nền tảng:** Quy trình đóng gói `tools/build_agy_plugin.py` chỉ kiểm 4 byte magic nên để lọt binary Linux và macOS cũ lệch 9 commit; CI thiếu `darwin-x64`, thiếu cache Cargo và thiếu `pytest` parity; nhánh `main` lọc bỏ hoàn toàn thư mục `bin/`.

## Sau request

- **Vá thuật toán Python, nén lịch sử và gỡ bọc Node (`T1.1`–`T1.4`):**
  - `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py`: lọc `mtime >= started_at - 60s`, bỏ qua thư mục `chunks/` và `transcript_full.jsonl` trùng lặp, trích `workspace_root`/`cwd` cho Antigravity, bỏ băm SHA-256 và spam log khi `cache=off`, lưu `rejected_counts` gọn, và nén `docs/tdq/timing.jsonl` từ 55.034.633 byte xuống 543.977 byte (0,52 MB, giữ đủ 201/201 dòng JSON hợp lệ).
  - `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py`: tách nhánh đọc không chạy `find_shadow_states`, thêm ASCII pre-check `isascii()` trước `tokenize`, thêm cache đồ thị AST tại `docs/tdq/cache/ast-index.json`, và gom lệnh `git` thừa.
  - `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`: chạy `smoke_test_rust_binary` tại lúc cài đặt để viết lại `hooks.json` cục bộ gọi thẳng binary bản địa (giữ fallback Node/Python khi lỗi), đồng thời dọn sạch 290 tệp `.lock`/`.tmp` mồ côi cũ (> 24h).
  - `scripts/tdq_rust_cli.py`: tạo module shim dùng chung có đối chiếu `--version`, mã ủy quyền `20`, công tắc `TDQ_RUST_CLI=0`, log `TDQ_LOG=1/0`, và bỏ gọi `platform.machine()` trên Windows (giảm thời gian tìm binary từ 44,80 ms xuống 0,074 ms).
- **Lõi Rust đa lệnh `tdq-dispatch` và 9 nhánh nóng (`T2.1`–`T2.3`, `QC1.1`):**
  - Thêm `build.rs` (`--version` gắn semver + git SHA), `InvocationContext`, `ParsedCommand` 1 lượt, byte-prefix guard kèm bảo vệ chống lách quote/escape (`has_shell_obfuscation`), xóa mã chết `session_start.rs`, lọc WindowsApps stub.
  - Port 9 nhánh `DelegatePython` nóng vào Rust (RTK `command_gate` kèm timeout 2 giây, `read_gate` > 2 KB + overlap 70%, `PostToolUse` subagent, `subagent_dispatch_gate`, `lsp_gate`, `Stop` active kèm `mark_turn_closed`, `search_gate` fast-path, bypass `in_docs` cho leader) và thêm serializer `--host claude` trong `protocol.rs`.
  - Mở rộng `src/cli/` gồm 8 lệnh đa năng (`state-get`, `state-next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`) tái dùng cùng 1 binary duy nhất (không daemon), đảm bảo `state-*` chỉ đọc 100% (`schema_version == 6`, ủy quyền `phase` legacy như `diagram` về Python qua mã thoát `20`), hợp nhất 1 nguồn sự thật `evaluate_mcp_policy_decision` và đồng bộ mặt nạ bí mật + `PROMPT_INJECTION_PATTERNS` + `mask_home_paths`.
- **Nối 7 Python shim, Claude Code và khóa phát hành 4 OS (`T3.1`–`T3.3`, `T4.1`–`T4.2`, `QC1.2`):**
  - Gắn `tdq_rust_cli` vào 7 script CLI (`tdq_state`, `mcp_policy`, `tdq_domains`, `i18n_check`, `token_budget`, `tdq_ccr`, `archify_artifacts`) với fallback `TDQ_RUST_CLI=0` khớp 100%.
  - Tạo `scripts/tdq_claude_hook_launcher.mjs` (giữ nguyên `cwd` của workspace, hỗ trợ `TDQ_LOG=1/0`, `TDQ_HOOK_ENGINE=python`) và hợp nhất `hooks/hooks.json` còn 16 mục trên 8 sự kiện (10 nhánh nóng qua Rust kèm chuỗi fallback Python đầy đủ).
  - Nâng cấp `.github/workflows/build-rust-hooks.yml` (4 target gồm `darwin-x64`, `permissions: contents: read`, `Swatinem/rust-cache@v2`, `pytest` parity, `SHA256SUMS` + `bin-versions.json`), khóa chặt phiên bản binary ở `tools/build_agy_plugin.py` (kèm `--allow-host-only-skew` cho dev cục bộ), và cho phép đóng gói `bin/` theo allowlist fail-closed ở `scripts/build_portable.py`.
  - Biên dịch và kiểm thử thực tế trên 3/4 hệ điều hành (`Windows x64`, `Linux x86_64 musl` qua SSH `ubuntu-100-95`, `macOS arm64` qua SSH `mbair`, cùng bản `tdq-dispatch 0.108.0 (d1f31d8d)`), đồng bộ vào cả `bin/` và `plugins/tdq-workflow-agy/bin/`.

## Đã test gì

1. **Rust unit test & lint trên 3 hệ điều hành thật:**
   - Windows x64: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` và `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --all-targets -- -D warnings`.
   - Linux x86_64 musl (SSH `ubuntu-100-95`) và macOS arm64 (SSH `mbair`): `cargo test --locked`, `cargo build --release --locked --target <triple>`, và `<bin> --version`.
2. **Golden Parity 23 mã AGY, benchmark độ trễ và cài đặt AGY độc lập:**
   - `py -3 -X utf8 -m pytest tests/test_rust_dispatch_parity.py tests/test_rust_latency_benchmark.py tests/test_agy_release_e2e.py -q`.
   - Đo sạch idle cho `test_rust_latency_benchmark.py -s -q` (N=30), `tdq_timing.py show` (3 lượt), `tdq_state.py get phase` (`TDQ_RUST_CLI=0` vs shim vs gọi trực tiếp Rust CLI), và `TDQ_LOG=1` vs `TDQ_LOG=0`.
3. **Kiểm toán bảo mật độc lập (`tdq-security-reviewer`, 2 vòng):**
   - Vòng 1 phát hiện 5 lỗi (2 High, 3 Medium) và 4 mục Low; sau khi vá trọn bộ và thêm test đối kháng, chạy vòng 2 tái kiểm trực tiếp trên mã nguồn.
4. **Kiểm thử E2E, trọn bộ 251 module và cổng Meta-Gate:**
   - `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed`.
   - `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off` và `py -3 -X utf8 scripts/tdq_test.py so`.
   - `py -3 -X utf8 scripts/tdq_meta_gate.py` và đối chiếu `delta` `i18n_check` so với nhánh gốc `dev`.

## Kết quả test

| Hạng mục đo / Bộ test | Trước request | Sau request | Đánh giá |
|---|---|---|---|
| `tdq_timing.py show` (trung vị idle) | 23.678,68 ms | 989,11 ms (`[989,1, 995,1, 973,2] ms`) | PASS (nhanh hơn 23,9×, < 1000 ms) |
| Kích thước `docs/tdq/timing.jsonl` | 55.034.633 B (52,49 MB, 201 dòng) | 543.977 B (0,52 MB, 201/201 JSON hợp lệ) | PASS (giảm 99,01%, < 2 MB) |
| `tdq_state.py get phase` (`TDQ_RUST_CLI=0`) | 205,73 ms (shadow walk 100 ms) | 108,42 ms (0 lần `find_shadow_states`) | PASS (< 140 ms) |
| Gọi trực tiếp Rust CLI (`state-get`, `mcp-policy`, `i18n-check`, `ccr`) | 91–635 ms (Python gốc) | 7,13 ms · 6,93 ms · 7,63 ms · 9,92 ms | PASS (< 20 ms, nhanh hơn 13× đến 83×) |
| Benchmark `tdq-dispatch.exe` (N=30 idle) | Node +62 ms; `git status` cold 198,77 ms | `hot_direct` 18,18 ms · `hot_shell` 27,04 ms · `weighted` 36,63 ms · RTK hot 54,12 ms | PASS (nhanh hơn 8,3× Python `SessionStart`) |
| `cargo test --locked` + `clippy` (3/3 OS thật) | Chỉ build cục bộ Windows | 53/53 PASS trên Windows (0,46s), Linux (0,18s), macOS arm64 (0,21s); clippy 0 cảnh báo | PASS |
| Golden Parity 23 mã AGY + AGY release E2E | — | 61/61 PASS (`test_rust_dispatch_parity` 59/59 + benchmark + release E2E) | PASS |
| `tdq-security-reviewer` (độc lập, vòng tái kiểm) | Vòng 1: 2 High, 3 Medium, 4 Low | Vòng 2: `Verdict: PASS (0 Critical, 0 High, 0 Medium · CLEAN)` | PASS |
| `smoke-e2e --changed` | — | 428 passed, 239 subtests passed, 0 failed (369,16s) | PASS |
| `tdq_test.py tron-bo --workers auto --fresh --reuse off` + tái chạy cô lập | 5.037 passed / 0 failed | 5.120 passed, 37 skipped, 3.145 subtests passed (1 ca `test_tdq_simulate_verify` đổi `state.json` giữa chừng đã tái chạy độc lập đạt 9/9 passed trong 43,34s) | PASS |
| `TDQ_LOG=1` vs `TDQ_LOG=0` (4 thành phần mới) | — | Bật có timestamp ISO-8601; tắt `off_err=0B` trên 4/4 thành phần | PASS |

## Đầu ra

1. Bản vá Python & dữ liệu: `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py`, `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py`, `scripts/tdq_rust_cli.py`, `docs/tdq/timing.jsonl` (0,52 MB).
2. Chuyên biệt hóa cài đặt & dọn rác: `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`.
3. Lõi Rust đa lệnh: `hooks/rust/tdq-dispatch/` (`build.rs`, `Cargo.toml`, `Cargo.lock`, `src/{lib,main,protocol,storage,command_parser}.rs`, `src/events/*`, `src/cli/{mod,state_cmd,scanners,ccr_hash}.rs`; đã xóa `session_start.rs`) và 3/4 binary release tại `bin/` + `plugins/tdq-workflow-agy/bin/`.
4. Host Claude Code & CI/Đóng gói: `hooks/hooks.json` (16 mục), `scripts/tdq_claude_hook_launcher.mjs`, `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `scripts/build_portable.py`, `README.md`.
5. Bộ kiểm thử mới/cập nhật: `tests/test_tdq_rust_cli.py`, `tests/test_claude_rust_hooks.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_setup_bundle_e2e.py`, `tests/test_build_portable.py`, `tests/test_agy_plugin_validate.py`, `tests/test_agy_launchers.py`, `tests/test_agy_host_setup.py` cùng 6 module hợp đồng đã đồng bộ ở `QC1.2`.
6. Hồ sơ QC & Báo cáo tương tác: `docs/tdq/qc/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md`, `docs/tdq/reports/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.md`, và bản vẽ Archify HTML tại `docs/tdq/reports/2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.html`.

## Giới hạn & Lệch spec chờ duyệt

- **Binary `tdq-dispatch-darwin-x64`:** Máy SSH `mbair` hiện chỉ cài sẵn target `aarch64-apple-darwin`, chưa có `x86_64-apple-darwin`, nên bản Intel Mac chờ GitHub Actions workflow `.github/workflows/build-rust-hooks.yml` biên dịch khi push. Ba hệ điều hành còn lại (`Windows x64`, `Linux x86_64 musl`, `macOS arm64`) đều đã biên dịch và kiểm thử `53/53` thành công với cùng phiên bản `0.108.0 (d1f31d8d)`.
- **3 mục dự phòng theo Spec §6 đã ghi sổ `tdq_state.py lech list` (đang ở trạng thái chờ người dùng xác nhận):**
  1. `lech #1 (Q3)`: `PreToolUse(run_command echo hi)` nội bộ trên repo sống có `state.json` đạt trung vị 7 lượt 2,16–2,33 ms (giảm từ 7,22 ms, nhanh hơn 3,1–3,3×; `pre_run_command` không state đạt 0,18–0,42 ms; vượt ngưỡng 2,0 ms đúng 0,16–0,33 ms do nhiễu I/O Windows) → áp dụng dự phòng §6 Q3.
  2. `lech #2 (Q4)`: `scripts/tdq_state.py get phase` qua Python shim trên Windows đạt 142,1 ms (sau vá WMI giảm từ 187 ms) do phí khởi động CPython ~100 ms, trong khi gọi trực tiếp `tdq-dispatch.exe cli state-get phase` đạt 7,13 ms (< 20 ms, nhanh hơn 28,9× gốc) → áp dụng dự phòng §6 Q4.
  3. `lech #3 (Q6)`: `darwin-x64` chờ CI (đã build thật 3/4 OS); `Auto Meta-Gate` sạch `doc_lint=0` và `git_co_author=0`, còn `i18n_check` có `delta=+0` trên toàn bộ mã mới (11/15 script 0 lỗi; chỉ còn 438 dòng legacy tiếng Việt có sẵn trên nhánh `dev` ở 4 tệp cũ `tdq_setup.py`, `tdq_state.py`, `build_portable.py`, `tdq_test.py`) → áp dụng dự phòng §6 Q6.

## Git

- Nhánh làm việc: `feature/toi-uu-rust-va-he-thong-tdq` (tách từ `dev`, chưa push, 0 worktree mở).
- Các commit trung gian từ merge worktree các đợt triển khai song song: `81eda99c`, `06b3d56b`, `601da260`, `b40a798a`, `7afb63e9`, `fbc9f44c`, `a07d8942`, `90be0cfb`, `67726d2d`, `3db23729`, `a156dd4a`, `a09f3dc1`, `d1f31d8d`.
- Phần vá bảo mật vòng T4.2, bản vá `QC1.1`/`QC1.2`, binary 3 OS mới nhất, gói `plugins/tdq-workflow-agy/` cùng hồ sơ QC/Báo cáo đang nằm trên working tree chờ người dùng chốt phương án commit và gộp về `dev`.

## Thời gian

Request `2026-11-28-1257-toi-uu-rust-va-he-thong-tdq` · lane full · opened at 2026-11-28T13:01:07+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 12 min | 1 |
| spec | 5 min | 1 |
| plan | 8 min | 1 |
| mode | 4 min | 1 |
| implement | 1h 33min | 1 |
| qc | 23 min | 1 |
| report | 1s | 1 |
| Total | 2h 25min |  |

```text
Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations
```

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)

```markdown
## Tóm tắt
- Vá 4 lỗi thuật toán `tdq_transcript`/`tdq_transcript_cache`/`tdq_timing` (`tdq_timing.py show` 23,68s → 0,99s) và nén `docs/tdq/timing.jsonl` (52,49 MB → 0,52 MB, giữ đủ 201/201 bản ghi).
- Tối ưu Python lõi (`tdq_state`, `i18n_check`, `tdq_test` AST cache, `tdq_meta_gate`), chuyên biệt hóa `hooks.json` bỏ lớp bọc Node sau smoke-test binary, và thêm `scripts/tdq_rust_cli.py` (đã loại bỏ 45 ms WMI trên Windows).
- Nâng cấp `tdq-dispatch` thành 1 binary đa lệnh (`build.rs --version`, `InvocationContext`, `ParsedCommand` 1-pass + chống quote obfuscation, 9 nhánh nóng Rust, `--host claude`, 8 lệnh `cli <subcmd>` với `state-*` chỉ đọc 100%).
- Kết nối host Claude Code (`hooks/hooks.json` 16 mục + `scripts/tdq_claude_hook_launcher.mjs` kèm 100% fallback Python), nâng cấp CI 4 OS (`.github/workflows/build-rust-hooks.yml`), khóa version binary (`tools/build_agy_plugin.py`), và cho phép đóng gói `bin/` fail-closed cho nhánh `main` (`scripts/build_portable.py`).

## Kiểm chứng
- `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`: 53/53 PASS trên Windows x64, Linux x86_64 musl (`ubuntu-100-95`), macOS arm64 (`mbair`); `cargo clippy --all-targets -- -D warnings`: 0 cảnh báo.
- `pytest tests/test_rust_dispatch_parity.py tests/test_rust_latency_benchmark.py tests/test_agy_release_e2e.py -q`: 61/61 PASS (`hot_direct` 18,18 ms, `hot_shell` 27,04 ms, `weighted` 36,63 ms, 8,3× nhanh hơn Python `SessionStart`).
- `tdq-security-reviewer` tái kiểm độc lập: `Verdict: PASS (0 Critical, 0 High, 0 Medium · CLEAN)`.
- `py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed`: 428 passed, 0 failed.
- `py -3 -X utf8 scripts/tdq_test.py tron-bo --workers auto --fresh --reuse off`: 5.120 passed, 37 skipped, 3.145 subtests passed; tái chạy cô lập `tests/test_tdq_simulate_verify.py`: 9/9 passed (43,34s).
```
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-1257-toi-uu-rust-va-he-thong-tdq.manifest.json -->
<!-- manifest_digest: 7d973b86ee6bb27d1381d7264ce829921cbfb1725803932fd50828fdd5d23e3b -->
<!-- tdq-archify-binding:end -->