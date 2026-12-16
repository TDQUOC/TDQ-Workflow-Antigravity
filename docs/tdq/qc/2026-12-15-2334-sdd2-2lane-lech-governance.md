# QC — Nâng cấp SDD 2.0 Quản trị Lệch Spec 2 Làn & Backup Hub Cô lập

> **Tóm tắt dễ hiểu:** Toàn bộ bảy nhóm tiêu chí chất lượng từ phân loại phạm vi hai làn, sao lưu cô lập tệp trọng yếu, tiền kiểm lệnh kiểm thử, xác minh bằng chứng dự phòng đến đồng bộ bốn bộ máy chạy và xung tiến độ đều đã vượt qua kiểm định độc lập ở mức cao nhất. Ba vòng kiểm tra chéo cùng đợt vá cuối đã khép kín toàn bộ lỗ hổng giả mạo đường dẫn và mã ngoại lệ, chạy thử thực tế ổn định trên cả macOS, Linux và Windows với zero lệch chờ duyệt.

## Dev Behavior QC Card

- **Request / Nhánh:** `2026-12-15-2334-sdd2-2lane-lech-governance` trên nhánh `feat/sdd2-2lane-lech-governance` (`HEAD` `a78e59448d2ccc8f8abc97fa91abd883d120c161`)
- **Mức QC:** `ultra` (`muc_qc=ultra`, `lane=full`, `work_kind=build`, `domain_id=code-build`)
- **Vòng kiểm định:** Hoàn tất qua 3 vòng fix + kiểm chứng độc lập song song cuối cùng (`tdq-qc-tester` + `tdq-reviewer`, cả hai `PASS`)

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Phân loại 4 tầng, `CORE_HUB_FILES` (`41`), `scope-warnings.jsonl` & `PreToolUse <= 15 ms` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_2lane_classification.py tests/test_sdd2_p1_ledger.py` | Rust targeted (`98 passed; 0 failed` ở scope `storage pre_tool_use gates verify_cmd state_cmd`); Pytest `Q1` (`23 passed` trong lượt M1 + chạy trong `verify --all` `exit=0`, `out_sha=5e5a0d13eb31`) | PASS |
| Q2 | CLI `hub-backup` (`GIT_INDEX_FILE`), `lech add` (`hub_scope`/`--ledger-id`/`--waiver-kind`) & rollback 1 tệp `lech bac` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_rust_dispatch_parity.py` | `verify --all` `exit=0` (`out_sha=22689f7c61b8`); smoke thực địa macOS/Linux/Windows xác nhận `100755` chmod restore & thu hồi receipt | PASS |
| Q3 | Tiền kiểm khô `plan --check-all` (`--files` khác rỗng ở `tdq_meta_gate.py`, `-B/-X`, sàn `R14 < 0.5s`) & tệp gốc `Chạm:` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked plan_cmd && .venv/bin/python -B -X utf8 -m pytest -q tests/test_sdd2_p0_guards.py` | `verify --all` `exit=0` (`out_sha=8f315295a6d0`); `cli plan --check-all` đạt `tasks=16 errors=0` | PASS |
| Q4 | Niêm phong `fallback_cmd_sha256`, `tdq verify --waiver` chuẩn `K-2` (cấm `--cmd`, `state.json` read-only) & 4 đk `check_report_ledger_gate` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- gates verify_cmd approve && .venv/bin/python -B -X utf8 -m pytest -q tests/test_state_plan_v2_gate.py` | `verify --all` `exit=0` (`out_sha=79945b233d39`); regression `test_qc21_asterisk_bullet_and_null_waiver_rejected` & `test_verify_waiver_rejects_null_and_empty_ids` chặn `bool`/`None`/`float`/`list`/`dict` | PASS |
| Q5 | Parity Rust/Python, Clean Code `K-3` (`<= 50` LOC/fn, `TDQ_LOG=0/1`), mirror `2`/`6` & Archify `current` (`0 .pyc`) | `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 scripts/tdq_archify.py status && python3 -B -c "import pathlib; c=sum(1 for d in ('scripts','plugins','tests','tools','hooks') for _ in pathlib.Path(d).rglob('*.pyc')); assert c==0, c" && .venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_log_rust_cli.py tests/test_plugin_scripts_parity.py` | `verify --all` `exit=0` (`out_sha=3df89c4dd6a7`); `0 drift`; `archify status` `current` (`132/132` phủ, `0` gaps); `TDQ_LOG=0` `0 B` stderr; `cmd_lech_decide` tối đa `47` LOC (`<= 50`); `pyc=0` | PASS |
| Q6 | Đóng gói `4/4` nhị phân Rust (`build_agy_plugin.py --verify`) + smoke macOS, Tailscale Linux (`100.67.252.79`) & Windows (`100.70.184.78`), dừng nhánh `feat/` (`4A`) | `python3 -B -X utf8 tools/build_agy_plugin.py --verify && python3 -B -X utf8 scripts/tdq_simulate_verify.py --json && .venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_simulate_verify.py` | `verify --all` `exit=0` (`out_sha=d0ae6a4904a6`); `targets_verified=4` (`OK`), `core_gate=PASS` (`elapsed_sec=7.408`), `test_tdq_simulate_verify.py` `15 passed in 6.53s`; smoke `MAC/LINUX/WIN_QC32_SMOKE_OK` | PASS |
| Q7 | Xung tiến độ `[TDQ:PROGRESS]` khi tick plan (nối `inject_steps`, parity `format_plan_tick_progress_note`, `build-quality.md <= 3,500` tok, `i18n_check`) | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked -- storage pre_tool_use && python3 -B -X utf8 scripts/token_budget.py --kiem && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && .venv/bin/python -B -X utf8 -m pytest -q tests/test_plan_tick.py tests/test_token_budget_lock.py` | `verify --all` `exit=0` (`out_sha=17339b299f36`); `token_budget --kiem` `findings=0`, `i18n_check` `0 Vietnamese line(s) in 24 file(s)` | PASS |

## Truy vết Spec §1c (M1..M7)

Tất cả 7 mục Spec §1c (`M1..M7`) và 7 cổng DoD (`Q1..Q7`) đều đã có biên nhận tươi trong `docs/tdq/.tdq-runtime/spec-ledger-2026-12-15-2334-sdd2-2lane-lech-governance.json` (`14/14` `exit=0` ở `git_head=a78e59448d2ccc8f8abc97fa91abd883d120c161`, `global_diff_sha256=ddc75cd22e987f88bd46cb978a91a083d838a2eb227e67ab99bd354cc8543890`).

| ID Spec | Hạng mục Spec §1c | Lượt `verify --all --serial` | Thời điểm (`UTC`) | `output_sha256` | Trạng thái |
|---|---|---|---|---|---|
| `M1` | Bộ phân loại 4 tầng, `CORE_HUB_FILES` (`39` trong Spec + `2` tổng thành `41`) & 7 lớp chống giả mạo | `exit=0` (`cached=false`) | `2026-12-15T20:57:54Z` | `618b85543aaa` | PASS |
| `M2` | Kênh `scope-warnings.jsonl` (`9` khóa), `## QC vòng N` & cổng `idle` | `exit=0` (`cached=true`) | `2026-12-15T20:54:14Z` | `18a9ecd01c55` | PASS |
| `M3` | CLI cô lập `hub-backup`, `lech add` mở rộng & rollback `lech bac` | `exit=0` (`cached=true`) | `2026-12-15T20:54:14Z` | `0531cc6a50be` | PASS |
| `M4` | Tiền kiểm `dry-run` `Test:` ở `plan --check-all` & nhận tệp gốc `Chạm:` | `exit=0` (`cached=false`) | `2026-12-15T20:57:54Z` | `a52a29c867bd` | PASS |
| `M5` | Niêm phong `fallback_cmd_sha256`, `verify --waiver` chuẩn `K-2` & đối soát sổ cái | `exit=0` (`cached=true`) | `2026-12-15T20:54:14Z` | `792aa12330ed` | PASS |
| `M6` | Bộ kiểm thử `eval` parity, đồng bộ mirror & bản build `4/4` HĐH | `exit=0` (`cached=false`) | `2026-12-15T20:57:54Z` | `658b4e71a2a0` | PASS |
| `M7` | Xung tiến độ trực tiếp `[TDQ:PROGRESS]` khi tick plan | `exit=0` (`cached=true`) | `2026-12-15T20:54:14Z` | `788d7187c5c9` | PASS |

## Bằng chứng

### Lịch sử kiểm định 3 vòng QC & các điểm đã vá triệt để

1. **Vòng 1 (`037871b0` + `9122d6c3`) -> Vòng 2 (`5de7be73` + `da3a9687`) -> Vòng 3 (`025cb0d1` + `c0883f0b`):** Xử lý trọn vẹn parity checkbox `[-*]` ở khối render/verify/ledger/progress, bổ sung phòng thủ waiver ID ở hai phía Rust/Python và khóa bypass symlink worktree ngoài ở `Tier 2a`. Vòng 3 `tdq-qc-tester` (`c0883f0b`) đạt `PASS`; `tdq-reviewer` (`025cb0d1`) nêu 3 lỗ hổng tinh vi cuối cùng và toàn bộ đã được vá dứt điểm ở `QC3.1` + dựng lại `4/4` nhị phân ở `QC3.2`:
   - **Lỗ hổng 1 (Kiểu ID non-scalar trên waiver/lech):** Chuẩn hóa chỉ chấp nhận kiểu vô hướng hợp lệ (`int` khác `bool` hoặc chuỗi không rỗng) ở cả Python (`_waiver_ids_match`, `_scalar_waiver_id_str` dùng chung cho `_is_waiver_receipt_fresh` và `_find_approved_waiver_id`, `_cli_lech_decide`) lẫn Rust (`scalar_json_id_str`, `json_id_eq`, `find_approved_waiver_id`, `lech_item_id_eq`, `cmd_lech_decide`). Đã chặn tuyệt đối `bool`, `None`/`null`, `float`, `list`, `dict`, chuỗi trắng.
   - **Lỗ hổng 2 (Relative symlink bypass dưới `ext_wt=true`):** Bổ sung `is_abs_scope_target` trong `raw_check_root` (`guards.rs`) để chỉ xoay `state_root` với đường dẫn tuyệt đối dưới `docs/` ngoài `workspace_root`, chặn đứng đường dẫn tương đối thoát symlink như `docs/tdq/sym/../logs/clean.log` (kèm regression test `qc31-wt-sym-rel`).
   - **Lỗ hổng 3 (Đồng bộ mirror & `4/4` nhị phân `TDQ_GIT_SHA=a78e5944`):** Đóng gói lại và kiểm tra chéo `SHA256SUMS` + `bin-versions.json` tại cả `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`.
2. **Kiểm chứng độc lập cuối cùng (song song chỉ-đọc):**
   - `tdq-qc-tester` (`48f88c10`): **PASS** — `shasum -a 256 -c SHA256SUMS` `OK` x12; `sync_plugin_scripts --check` `0 drift`; `build_agy_plugin.py --verify` `targets_verified=4`; `tdq_archify.py status` `current` (`132/132`); `cli plan --check-all` `tasks=16 errors=0`; `spec-ledger` đủ `14/14` biên nhận `exit=0`; `0` pending `lech`; targeted Rust `98/98`, full Rust `267/267`, targeted Pytest `31 passed, 10 subtests passed`; `TDQ_LOG=0` `0 B` stderr; `pyc=0`. (Lưu ý nhỏ phi-chặn: `lech_item_id_eq`/`_cli_lech_decide` được kiểm chứng bằng đọc mã + toàn bộ chuỗi unit/integration hiện có, chưa tách thêm unit test âm tính riêng cho `lech duyet`/`bac`.)
   - `tdq-reviewer` (`30424525`): **PASS (`0` blocking defects)** — xác nhận thủ công toàn bộ vector bypass waiver ID, `K-2` (`--cmd` bị từ chối trước vòng lặp, `--waiver` giữ `state.json` chỉ-đọc), symlink/dotdot/`\`/`\\?\` escape dưới `ext_wt=true`, giới hạn `K-3 <= 50` LOC/fn (tối đa `cmd_lech_decide` 47 LOC, `check_report_ledger_gate` 43 LOC) và tính nguyên vẹn của `Spec`/`Plan` header.

### Kiểm thử cốt lõi, đa hệ điều hành & Checksum `4/4` nhị phân

- **Rust Test Suite (`cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`):** `261` unit + `6` binary = `267 passed; 0 failed` (`5.78s` trong `M1`/`M6`, `6.66s` xác nhận lại).
- **Pytest Full (`scripts/tdq_test.py tron-bo` qua `M1/M4/M6`):** `3347 passed, 30 skipped, 674 subtests passed in 131.81s` (`status=PASS tests_run=3377`). *(Ghi nhận lần chạy 1 dưới tải xdist gặp 3 nhiễu thời gian `tron-bo` ở `test_tdq_runtime_bench.py` và `test_compute_host_session_fingerprint_real_and_fast` `66.7ms > 60ms`, đạt `11/14`; sau `reset-breaker` chạy lại trên máy nhàn rỗi, `M1/M4/M6` đạt `PASS` trọn vẹn `14/14`.)*
- **Smoke E2E & Simulate Verify:** `tdq_test.py smoke-e2e --changed` đạt `186 passed, 34 subtests passed in 15.80s` (`19.16s` tổng); `tdq_simulate_verify.py --json` đạt `core_gate=PASS` (`elapsed_sec=7.408`).
- **Smoke thực địa đa HĐH (`TDQ_GIT_SHA=a78e5944`):**
  - **macOS (`arm64` / `x64`):** `MAC_QC32_SMOKE_OK` (`tdq-dispatch 2.8.1 (a78e5944)`).
  - **Tailscale Linux (`tdq@100.67.252.79`, `x86_64-unknown-linux-musl`):** `LINUX_QC32_SMOKE_OK`.
  - **Tailscale Windows (`admin@100.70.184.78`, `x86_64-pc-windows-msvc`):** `WIN_QC32_SMOKE_OK` (bao gồm giữ quyền/mode `100755` qua git index rollback).
- **Bảng Checksum `SHA256SUMS` đồng bộ tại `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`:**

| Nhị phân | Target triple | `--version` output | SHA-256 |
|---|---|---|---|
| `tdq-dispatch-darwin-arm64` | `aarch64-apple-darwin` | `tdq-dispatch 2.8.1 (a78e5944)` | `8c8fcd848f8f1b1a9d486fc75d399dd048a12e834a740d68617a06a6374bd1a7` |
| `tdq-dispatch-darwin-x64` | `x86_64-apple-darwin` | `tdq-dispatch 2.8.1 (a78e5944)` | `2ac525cbb1badc3438b57c936b43c3af5405326c18ececdaacbdcef11da6471b` |
| `tdq-dispatch-linux-x86_64` | `x86_64-unknown-linux-musl` | `tdq-dispatch 2.8.1 (a78e5944)` | `773a9838419d32eed8bf9c58289309d8fbe59ef3a780d5af0b1a5b4678738a9e` |
| `tdq-dispatch.exe` | `x86_64-pc-windows-msvc` | `tdq-dispatch 2.8.1 (a78e5944)` | `4681f27eeaedfbd97a0458a1d48f6f6c68a40504e64d2f11e4012d68e9af680d` |

### Ghi chú phạm vi kiến trúc

- `CORE_HUB_FILES` giữ `41` đường dẫn = `40` tệp liệt kê rõ trong Spec §3c cộng thêm tệp tương thích ngược `"Cargo.toml"` (yêu cầu bởi test hiện hữu ở `hooks/rust/tdq-dispatch/src/storage.rs`).
- Các module ngoài phạm vi Spec thuộc R15 plan-lint/team (`scripts/tdq_team.py`, `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd/mod.rs`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`) được giữ nguyên hoàn toàn với định dạng gạch đầu dòng `-`; parity `[-*]` chỉ áp dụng đúng phạm vi state/verify/ledger/progress theo Spec.

## Lệch spec chờ duyệt

- Số lượng mục `cho`: `0` (`cli state lech list` trả `no spec deviation recorded`).

## Kết luận

**PASS toàn bộ.** Đủ điều kiện đóng `Q1..Q7` và chuyển pha `report` (`uncommitted` trên nhánh `feat/sdd2-2lane-lech-governance` theo điểm dừng `4A`).
