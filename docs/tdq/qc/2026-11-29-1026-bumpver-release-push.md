# QC — Phát hành đồng bộ 0.110.0, xuất nhánh release, push GitHub và tạo GitHub Release

- Request: `2026-11-29-1026-bumpver-release-push`
- Spec: [2026-11-29-1026-bumpver-release-push.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-1026-bumpver-release-push.md)
- Plan: [2026-11-29-1026-bumpver-release-push.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-1026-bumpver-release-push.md)
- Nhánh: `chore/bumpver-release-push` (`HEAD = c24935d1`, từ `dev = 7f7e1f7b`)
- Mức QC: `full` (`smoke_e2e=CÓ`, `full_suite=CÓ`, `independent_qc=CÓ`)

## Dev Behavior QC Card

| Kiểm tra | Tiêu chí | Kết quả đo thực tế | Trạng thái |
|---|---|---|---|
| `QC-F1` | AST giới hạn `<= 50` dòng trên hàm sửa | Chỉ đụng `4` tệp tooling/CLI để bump chuỗi `0.110.0` (không thêm logic hàm mới; hai hàm nền `tools/build_agy_plugin.py:build` 52L và `tools/patches/agy_manifests.py:generate_two_tier_rules` 83L đã có từ trước `dev`) | PASS |
| `QC-F2` | Vệ sinh mã & cam kết chữ ký | `0` `Co-Authored-By:` trên `origin/dev..HEAD` (13 commit) và `dev..HEAD` (8 commit); `0` placeholder/`TODO`/`FIXME`/`NotImplementedError`; `0` tệp `.gitignore`/`.github/` thay đổi | PASS |
| `QC-F3` | Biên lớp `docs/kien-truc.md` (`AST_BOUNDARY_VIOLATIONS`) | `scripts/` không import `hooks/` hoặc `tests/`; `hooks/scripts/` không import `tests/` (`QC_F3_AST_BOUNDARY_OK`, `0` vi phạm) | PASS |
| `QC-F4` | Kiểm toán độc lập (`tdq-security-reviewer` + `tdq-qc-tester`) | `tdq-security-reviewer` (`080d104a`, model `pro`): `0 security finding(s) · status: CLEAN`; `tdq-qc-tester` (`cd97934b`, model `inherit`): `VERDICT: PASS everything`, `DEFECTS: None` | PASS |
| SOLID & SRP | Không làm phồng tầng, không nhân bản logic | Không sửa logic hook duyệt UI từ `7f7e1f7b`; mọi bảng điều phối phiên bản đi qua hằng số tập trung (`DEFAULT_PLUGIN_VERSION`, `PLUGIN_VERSION`) | PASS |
| Parity Rust vs Python | Khớp `60/60` giữa `tdq-dispatch.exe` và `dispatch.py` | Chạy trực tiếp `tests/test_rust_dispatch_parity.py` (`60 passed`, và gộp chung với `test_setup_log_service.py` + `test_rust_latency_benchmark.py` đạt `68 passed in 173.40s` ở lượt QC độc lập) | PASS |

## Kiểm định Definition of Done (`Q1`–`Q5`)

| # | Hạng mục DoD | Lệnh kiểm tra thực tế | Kết quả đo được | Trạng thái |
|---|---|---|---|---|
| `Q1` | Đồng nhất `0.110.0` tại `8/8` tệp nguồn + `4/4` tệp gói AGY, `CHANGELOG <= 500`, `README*` | `rg -n "0\.110\.0" ...`; `doc_lint.py`; `test_docs_consistency.py`; `tdq_meta_gate.py --all --check-cli`; `i18n_check.py` | Khớp đủ `8/8` tệp nguồn + `4/4` tệp `plugins/tdq-workflow-agy/`; `CHANGELOG.md` dài `442` dòng; `README.md:247` ghi đúng `5.136 passed`; `test_docs_consistency` `9 passed, 19 subtests passed` (`0.28s`); `Auto Meta-Gate: PASS (4/4 checks, 0.02s)`; `0` lỗi i18n | PASS |
| `Q2` | `3` binary `tdq-dispatch` (`Windows x64`, `Linux musl` qua `ubuntu-100-95`, `macOS arm64` qua `mbair`) `0.110.0` & dọn `/tmp/tdq-build-0110*` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --quiet`; `--version`; kiểm tra magic bytes PE/ELF/Mach-O | Windows `57 passed`, `ubuntu-100-95` `57 passed`, `mbair` `57 passed`; `tdq-dispatch 0.110.0 (7f7e1f7b)`; magic `4d5a9000` (MZ), `7f454c46` (ELF), `cffaedfe` (Mach-O); `0` tệp thừa trong `/tmp/tdq-build-0110*`; `darwin-x64` bàn giao CI theo `--allow-host-only-skew` | PASS |
| `Q3` | Gói `plugins/tdq-workflow-agy/` & cài cục bộ `~/.gemini/` (`0` findings, SHA `3/3`, `TDQ_LOG=0/1`, `0` leak) | `py -3 -X utf8 tools/run_full_verification.py`; `agy plugin validate --strict --json`; kiểm tra SHA-256 `3` chiều & probe `TDQ_LOG=0/1` | `pytest_passed: 28/28`, `agy_validate_findings: 0` (cả bản gói & staged); SHA-256 khớp `3/3` (`tdq-dispatch.exe`: `61d4ba2cfb988209`, `linux-x86_64`: `232aeb1f0d646ae4`, `darwin-arm64`: `1f53a8c3e7afb961`); `~/.gemini/` khớp `220/222` tệp (chỉ khác hợp lệ ở `hooks.json` đường dẫn cục bộ & `mcp_config.json` bọc Caveman + RTK `1.2.0`); `TDQ_LOG=0` trả `0` byte stderr; `TDQ_LOG=1` xuất `[2026-11-29T04:47:03Z] tdq-dispatch: ...`; probe stdin rỗng / JSON lỗi / `TDQ_RUST_CLI=0` đều an toàn; `0` chuỗi `Users/admin` trong tệp văn bản gói phân phối | PASS |
| `Q4` | Kiểm thử mức `full`, Graphify & Master Map `current`, security CLEAN | `tdq_test.py smoke-e2e --changed --workers auto`; `tron-bo --workers auto --fresh --reuse off`; solo rerun `pytest`; `tdq_archify.py status` | `smoke-e2e`: `430 passed, 239 subtests passed` (`172.70s`, `sha256: 9253d98a...`); `tron-bo`: `5134 passed, 2 failed, 37 skipped, 3137 subtests passed` (`372.20s`, `5173` thu thập); `2` ca tranh chấp CPU chạy solo đạt `100%` (`test_setup_log_service.py` `7 passed in 39.41s`, `test_rust_latency_benchmark.py::test_measure_hook_latency` `1 passed in 24.92s` với Hot Direct `17.97 ms <= 25.0`, Hot Shell `27.22 ms <= 32.0`, Weighted `35.85 ms <= 40.0`, `8.0x faster`), tổng hợp `5,136` ca PASS (`0` lỗi thật); `tdq-qc-tester` rerun thêm `68 passed` + `28/28` `run_full_verification.py` (`2026-11-29T11:54:00+07:00`); `tdq_archify.py status` đạt `current` (`0` reasons); security `CLEAN` | PASS |
| `Q5` | Hợp nhất `dev`, xuất `main` + `release/antigravity`, tag `v0.110.0`, push `4` ref & `gh release` (`T4.2`) | `git merge --no-ff`; `build_portable.py --sinh-main/--sinh-release-agy`; `git push origin dev main release/antigravity v0.110.0`; `git ls-remote origin`; `gh release view v0.110.0 --repo TDQUOC/TDQ-Workflow-Antigravity` | Nhánh `chore/bumpver-release-push` hợp nhất `--no-ff` vào `dev@d80f9661` và đã xóa; `main@70d3a6de` (`220` file, `0` `docs/`), `release/antigravity@5604383e` (`222` file), tag `v0.110.0` (`44918cdb` → `70d3a6de`); `git ls-remote origin` khớp `4/4`; GitHub Release [v0.110.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.110.0); `docs/tdq/timing.jsonl` `0.5447 MB < 50 MB`; `Co-Authored-By:` = `0`; biên nhận [release-receipt.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1026-bumpver-release-push/release-receipt.json) | PASS |

## Rà soát kỷ luật & lệch spec

- Bộ đếm `tdq_test.py so`: `full-suite runs: 1 of budget 3 · radius misses: 0`.
- Kiểm lệch spec (`tdq_state.py lech list`): `0 item(s), 0 pending`.
- Không nới ngưỡng assert hay skip thêm bất kỳ ca test nào (`0` skipped mới trong phần sửa đổi; `37` skipped là mặc định platform/host trong bộ kiểm thử gốc).
- Giao khoán (`tdq_timing.py roles`): `self` (`7/7`), `tdq-qc-tester` (`6/6` + `1` lượt QC độc lập `cd97934b`), `tdq-implementer` (`2/2`), và `tdq-security-reviewer` (`080d104a`).
