# Báo cáo Request: Phát hành đồng bộ 0.110.0, xuất nhánh release, push GitHub và tạo GitHub Release

- Request: `2026-11-29-1026-bumpver-release-push`
- Nhánh làm việc: `chore/bumpver-release-push` (đã merge vào `dev = d80f9661` và xóa nhánh tạm) · Ngày: `2026-11-29`
- Gói phát hành cục bộ: `tdq-workflow-agy` v`0.110.0`

> **Tóm tắt dễ hiểu:** Phiên bản mới `0.110.0` đã được đồng bộ trên toàn bộ tệp cấu hình, tài liệu và ba bộ nhị phân Rust cho Windows, Linux và macOS. Toàn bộ gói mở rộng Antigravity, bản cài đặt cục bộ và bản đồ kiến trúc đều đã vượt qua kiểm định bảo mật và trọn bộ kiểm thử. Nhánh phát triển, nhánh chính, nhánh phát hành Antigravity, thẻ phiên bản và trang phát hành công khai trên GitHub cũng đã được xuất bản đồng bộ.

- [Xem sơ đồ tương tác (Archify HTML)](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1026-bumpver-release-push.html)
- Spec: [2026-11-29-1026-bumpver-release-push.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-1026-bumpver-release-push.md) · Plan: [2026-11-29-1026-bumpver-release-push.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-1026-bumpver-release-push.md) · QC: [2026-11-29-1026-bumpver-release-push.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md)

## 1. Trước request

Sau khi nhánh `dev` tiếp nhận bản vá lỗi hook duyệt UI tại commit `7f7e1f7b`, toàn bộ hệ sinh thái phát hành vẫn đang dừng ở phiên bản cũ `0.109.0`:

- Tất cả `8/8` tệp nguồn và manifest (`Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/agy_manifests.py`, `tools/patches/__init__.py`) cùng `plugins/tdq-workflow-agy/` vẫn mang chuỗi phiên bản `0.109.0`.
- Các binary `tdq-dispatch` đa nền tảng trong `bin/` và bản cài `~/.gemini/config/plugins/tdq-workflow-agy/` vẫn ở `0.109.0`.
- Master Map `docs/architecture/` đang `stale` với `10` lý do sau đợt vá hook duyệt UI; `CHANGELOG.md` và `README.md` chưa có mục phát hành mới nhất (`0.110.0`) và số test thực đo mới.
- Kho từ xa `origin` (`dev`, `main`, `release/antigravity`) đang cũ hơn `dev` cục bộ, và chưa có tag hay trang phát hành `v0.110.0`.

## 2. Sau request

Request đã đồng bộ và xuất bản toàn diện lên mốc `0.110.0`:

- **Đồng bộ phiên bản `8/8` + `4/4` gói Antigravity (`T1.1`–`T1.3`, `T2.1`):** Nâng đồng loạt lên `0.110.0` tại đủ `8` tệp nguồn gốc, gói biên dịch `plugins/tdq-workflow-agy/` (`287` tệp cài đặt) và cài đặt đồng bộ sang `~/.gemini/config/plugins/tdq-workflow-agy/` mà vẫn bảo toàn `rtk 1.2.0` cùng `3` MCP server bọc Caveman (`lsp`, `chrome-devtools`, `tavily-primary`).
- **Biên dịch & kiểm chứng Rust `tdq-dispatch` trên `3` hệ điều hành thật (`T1.1`, `T1.4`):** Biên dịch bản release `0.110.0 (7f7e1f7b)` cho Windows x64 (`bin/tdq-dispatch.exe`), Linux x86_64 musl qua SSH `ubuntu-100-95` (`bin/tdq-dispatch-linux-x86_64`), và macOS arm64 qua SSH `mbair` (`bin/tdq-dispatch-darwin-arm64`), xóa sạch `/tmp/tdq-build-0110*` trên cả 2 máy từ xa; target `darwin-x64` giữ bàn giao CI hợp lệ qua `--allow-host-only-skew`.
- **Làm mới Graphify & Master Map `current` (`T2.2`):** Chạy `graphify extract . --code-only` (`10,439` nút, `27,883` cạnh, `399` cộng đồng) và `tdq_archify.py sync-master`, đưa `docs/architecture/manifest.json` và `status.json` về `current` (`0` lý do `stale`).
- **Cập nhật tài liệu phát hành (`T3.3`):** Bổ sung `## 0.110.0 — 2026-11-29` vào `CHANGELOG.md` (`442 <= 500` dòng), nâng `README-Antigravity.md` lên `v0.110.0`, và cập nhật badge + số test `5.136 passed` trong `README.md`.
- **Kiểm định độc lập & Xuất bản công khai (`T4.1`–`T4.2`):** `tdq-security-reviewer` (`080d104a`) và `tdq-qc-tester` (`cd97934b`) xác nhận sạch toàn bộ tiêu chí `Q1`–`Q4`; sau xác nhận `duyệt git push` từ người dùng, đã hợp nhất `chore/bumpver-release-push` (`f159b90d`) vào `dev@d80f9661` và xóa nhánh tạm, xuất `main@70d3a6de` (`220` file) + `release/antigravity@5604383e` (`222` file), gắn tag `v0.110.0` (`44918cdb`), đẩy đồng bộ `4/4` ref lên `origin` và phát hành [GitHub Release v0.110.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.110.0).

## 3. Đã test gì

Toàn bộ kiểm thử được thực thi sau khi hoàn tất đồng bộ phiên bản, tài liệu và gói cài đặt cục bộ:

- Rust unit test & parity trên `3` hệ điều hành thật (`cargo test --quiet` trên Windows, SSH `ubuntu-100-95`, SSH `mbair`; `tests/test_rust_dispatch_parity.py` và probe trực tiếp `tdq-dispatch.exe` trên `~/.gemini/` về `--version`, trung vị độ trễ, `TDQ_LOG=0/1`, stdin rỗng và JSON lỗi).
- Đóng gói & xác thực gói Antigravity (`tools/run_full_verification.py`, `agy.EXE plugin validate --strict --json`, đối chiếu SHA-256 `3` chiều `bin/` vs `plugins/tdq-workflow-agy/bin/` vs `~/.gemini/`, kiểm tra rò đường dẫn `Users/admin`).
- Kiểm thử mức `full` (`scripts/tdq_test.py smoke-e2e --changed --workers auto`, `tron-bo --workers auto --fresh --reuse off` kèm chạy lại solo `-vv` cho ca tranh chấp CPU).
- Kiểm tra kiến trúc, linter & vệ sinh phát hành (`tdq_archify.py status`, `tests/test_kien_truc.py tests/test_archify_*.py`, `tests/test_runtime_contracts.py tests/test_tdq_archify.py`, `doc_lint.py`, `i18n_check.py`, `tests/test_docs_consistency.py`, `tdq_meta_gate.py --all --check-cli`, AST `<= 50` dòng và biên lớp, `timing.jsonl` size, `Co-Authored-By:` = 0, `build_portable.py --dry-run`).
- Kiểm định độc lập song song bằng `tdq-security-reviewer` (`080d104a`, model `pro`) và `tdq-qc-tester` (`cd97934b`, model `inherit`).

## 4. Kết quả test

- **Rust 3 OS thật & Parity:** `cargo test --quiet` đạt **57 passed, 0 failed** trên cả Windows x64 (`0.47s`), Linux musl (`ubuntu-100-95`) và macOS arm64 (`mbair`); parity `tests/test_rust_dispatch_parity.py`: **60 passed**. Bản cài `~/.gemini/` in `tdq-dispatch 0.110.0 (7f7e1f7b)`, trung vị `5` mẫu `9.2 ms` (`<= 50 ms`), `TDQ_LOG=0` trả `0` byte stderr, `TDQ_LOG=1` xuất ISO UTC chuẩn, magic bytes PE/ELF/Mach-O hợp lệ.
- **Đóng gói AGY & đồng bộ 3 chiều (`run_full_verification.py` lượt QC `2026-11-29T11:54:00+07:00`):** **`pytest_passed: 28/28`**, **`agy_validate_findings: 0`** (cả gói nguồn lẫn staged), SHA-256 khớp `3/3` (`tdq-dispatch.exe`: `61d4ba2cfb988209...`, `linux-x86_64`: `232aeb1f0d646ae4...`, `darwin-arm64`: `1f53a8c3e7afb961...`), `~/.gemini/` khớp `220/222` tệp (chỉ khác hợp lệ ở `hooks.json` & `mcp_config.json` cục bộ), `0` rò `Users/admin`.
- **Full suite mức `full`:**
  - `smoke-e2e --changed --workers auto`: **430 passed, 239 subtests passed** (`172.70s`, `status=PASS`, `sha256: 9253d98a2359ce5c51b204254b5b1b76862d3e4fe2f011e3eaccb487281e099e`).
  - `tron-bo --workers auto --fresh --reuse off`: **5134 passed, 2 failed, 37 skipped, 3137 subtests passed** (`372.20s`, `5173` ca thu thập, `sha256: dd43bb3d0af7407c7fe14751b9442827b0abd1659d67cd4001c4c5fe0b2d9151`). Cả `2` ca fail dưới xdist song song đã vượt qua khi chạy solo không tranh chấp CPU: `tests/test_setup_log_service.py` (**7 passed in 39.41s**) và `tests/test_rust_latency_benchmark.py::test_measure_hook_latency` (**1 passed in 24.92s**, Hot Direct `17.97 ms <= 25.0`, Hot Shell `27.22 ms <= 32.0`, Weighted `35.85 ms <= 40.0`, `8.0x faster`) — tổng cộng **`5,136` ca riêng biệt PASS, `0` lỗi thật**.
  - Kiểm thử mục tiêu bởi `tdq-qc-tester` sau sửa `README.md:247`: `test_docs_consistency.py` (**9 passed, 19 subtests passed in 0.28s**) và tổ hợp solo `test_setup_log_service` + `test_rust_dispatch_parity` + `test_rust_latency_benchmark` (**68 passed in 173.40s**).
- **Kiến trúc, Tài liệu & Vệ sinh phát hành:** `tdq_archify.py status` = **`current`** (`0` reasons); `test_runtime_contracts + test_tdq_archify`: **57 passed**; `test_kien_truc + test_archify_*`: **86 passed, 3 skipped**; AST `<= 50` dòng (`0` vi phạm mới) & biên lớp `QC_F3_AST_BOUNDARY_OK`; `doc_lint.py` `0` lỗi; `tdq_meta_gate.py --all --check-cli`: **`PASS (4/4 checks, 0.02s)`**; `timing.jsonl` = `0.5447 MB < 50 MB`; `Co-Authored-By:` = `0`.
- **Phán quyết độc lập:** `tdq-security-reviewer` (`080d104a`): **`0 security finding(s) · status: CLEAN`** · `tdq-qc-tester` (`cd97934b`): **`VERDICT: PASS everything (DEFECTS: None)`**.

## Đầu ra

- Phiên bản & tài liệu: `hooks/rust/tdq-dispatch/Cargo.toml`, `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `docs/tdq/.tdq-phat-hanh.json`, `scripts/tdq_rust_cli.py`, `tools/build_agy_plugin.py`, `tools/patches/__init__.py`, `tools/patches/agy_manifests.py`, `CHANGELOG.md`, `README.md`, `README-Antigravity.md`, `docs/verification_evidence.json`.
- Nhị phân, gói & kiến trúc: `bin/tdq-dispatch.exe`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/`, `~/.gemini/config/plugins/tdq-workflow-agy/`, `graphify-out/`, `docs/architecture/`.
- Hồ sơ TDQ & biên nhận: [QC](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/qc/2026-11-29-1026-bumpver-release-push.md), [Báo cáo Archify HTML](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1026-bumpver-release-push.html), [release-receipt.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-11-29-1026-bumpver-release-push/release-receipt.json), [GitHub Release v0.110.0](https://github.com/TDQUOC/TDQ-Workflow-Antigravity/releases/tag/v0.110.0), và [nhật ký 2026-11-29](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/workinglog/2026-11-29.md).

## Giới hạn

- **Trích nguyên văn `lsp_bo_qua` trong `docs/tdq/state.json`:**
  - `ly_do`: `LSP check dat 5/8 bac (thieu jsconfig/Cargo o root va python:. CHUA_KIEM); da doi chieu 3 chieu LSP+Grep+Graphify cho dot chore bumpver va release`
  - `at`: `2026-11-29T10:28:21+07:00`
  - `module`: `python:. → CHUA_KIEM (chưa chạy kịch bản)` (đã đối chiếu 3 chiều LSP + Grep + Graphify trong `analyze`).
- Đóng gói dùng `--allow-host-only-skew` cho riêng target `tdq-dispatch-darwin-x64` (Windows không biên dịch chéo macOS Intel; giao lại cho GitHub Actions CI `build-rust-hooks.yml`).
- Trong `tron-bo` song song (`-n auto`), `test_setup_log_service.py` và `test_rust_latency_benchmark.py` nhạy tải CPU và đã đạt `100%` khi chạy solo (`7/7` và `1/1` không lỗi).

## Lệch spec chờ duyệt

- `tdq_state.py lech list`: `0 item(s), 0 pending` (bám sát spec niêm phong `6353b40ddd31a47dedcbe43495bfc5e4135b4c0d4c9fe8bc030b81dee0c04b1e`).

## Git

- Nhánh làm việc `chore/bumpver-release-push` đã hợp nhất `--no-ff` vào `dev@d80f9661` và xóa sạch nhánh tạm (`0` worktree mở); `origin` đã đồng bộ `4/4` ref (`dev=d80f9661`, `main=70d3a6de`, `release/antigravity=5604383e`, `refs/tags/v0.110.0=44918cdb` trỏ `70d3a6de`) cùng trang phát hành `v0.110.0`.

### Thời gian thực hiện (`tdq_timing.py show`)

Request `2026-11-29-1026-bumpver-release-push` · lane full · opened at 2026-11-29T10:28:21+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 1s | 1 |
| analyze | 15 min | 1 |
| spec | 9 min | 1 |
| plan | 5 min | 2 |
| mode | 6 min | 1 |
| implement | 45 min | 2 |
| qc | 9 min | 1 |
| report | 19s | 1 |
| Total | 1h 28min | |

Chú thích nguyên văn từ công cụ `tdq_timing.py show`:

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

*(Bổ sung ngoài bản quét transcript của CLI trên: phiên `qc` đã chạy song song `tdq-security-reviewer` `080d104a` [model `pro`, `CLEAN`] và `tdq-qc-tester` `cd97934b` [model `inherit`, `PASS everything`].)*

## Thân PR (soạn sẵn)

- **Tóm tắt:** Đồng bộ toàn bộ chuỗi phiên bản, manifest, binary `tdq-dispatch` 3 hệ điều hành (`Windows x64`, `Linux musl`, `macOS arm64`), gói `plugins/tdq-workflow-agy/`, bản cài cục bộ, Graphify, Master Map `docs/architecture/`, `CHANGELOG.md` và `README*` từ `0.109.0` lên `0.110.0`.
- **Kiểm chứng:** `cargo test` `57/57` trên cả `3` OS thật; parity `60/60`; `run_full_verification.py` `28/28` + `0` findings `agy --strict`; `smoke-e2e` `430/430`; `tron-bo` `5134/5173` + solo `7/7` & `1/1` (`5,136` distinct passed); `tdq_archify.py status` = `current`; `tdq_meta_gate` `PASS (4/4)`; `tdq-security-reviewer` `CLEAN`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1026-bumpver-release-push.manifest.json -->
<!-- manifest_digest: 128ad08945c99cc82a6f46b6fa67068dfa79b47d128be5ff3a5ec57d2f6a78a5 -->
<!-- tdq-archify-binding:end -->