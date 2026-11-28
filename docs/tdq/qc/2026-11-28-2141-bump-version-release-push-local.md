# QC — Nâng phiên bản 0.109.0, phát hành đa nhánh, đẩy Git và cập nhật cục bộ
Ngày: 2026-11-28 · Plan: ../plan/2026-11-28-2141-bump-version-release-push-local.md (Vòng 1)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Dev Behavior QC Card
- Auto Meta-Gate: PASS (2/2 checks, 0.11s)
- Luồng đổi: Đồng bộ phiên bản `0.109.0` qua toàn bộ manifest đa host (`Claude`, `Codex`, `Antigravity`, `Cargo.toml`, `scripts/tdq_rust_cli.py`), biên dịch và test Rust trên 3 hệ điều hành thật (`Windows x64`, `Linux x86_64 musl` trên `ubuntu-100-95`, `macOS arm64` trên `mbair`), cài mới `~/.gemini/config/plugins/tdq-workflow-agy`, làm mới tài liệu/Master Map `current`, kiểm chứng `full`, rồi hợp nhất `dev`, xuất `main` + `release/antigravity`, gắn annotated tag `v0.109.0` và đẩy cả 4 ref lên `origin`.
- Chạy thử thật (Before -> After + Bằng chứng tươi): Trước yêu cầu các gói/nhị phân dừng ở `0.108.0`, `docs/architecture/` bị `stale` 49 lý do và `origin/dev` trễ 48 commit. Sau khi thực thi: `cargo test --locked` đạt `55/55` trên cả 3 OS, `agy.EXE plugin validate --strict --json` trả `"findings": []`, `smoke-e2e --changed` đạt `428/428` (`0` fail), `tron-bo` đạt `5.126 passed` kèm 2 ca tranh chấp CPU xdist chạy cô lập đạt PASS (tổng `5.128 passed`, `0` fail thực chất), `tdq_archify.py status` báo `current` (`0` lý do), bản cài cục bộ `~/.gemini/` đạt `0.109.0` giữ nguyên RTK `1.2.0` + Caveman 3 server, và `git ls-remote origin` khớp SHA cả 4 ref (`dev`, `main`, `release/antigravity`, tag `v0.109.0`).
- Rủi ro còn lại: `darwin-x64` chưa biên dịch cục bộ trên Windows (được bàn giao hợp lệ qua `--allow-host-only-skew` cho GitHub Actions CI); `git push origin` ghi nhận cảnh báo kích thước tệp lịch sử `docs/tdq/timing.jsonl` (`52.49 MB` > mức khuyến nghị `50 MB`, dưới giới hạn cứng `100 MB` của GitHub); hàm `main()` sẵn có của `tools/run_full_verification.py` dài `131` dòng (chỉ thêm `+8/-1` dòng điều kiện `--allow-host-only-skew`, giữ nguyên để tránh refactor ngoài phạm vi).

## Bảng tổng hợp kiểm định (`muc_qc = full`)

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Đồng bộ chuỗi phiên bản `0.109.0` đa host, `tdq_rust_cli.py`, tham chiếu động và `CHANGELOG.md <= 500` dòng | Kiểm tra JSON/TOML/Python pins + `py -3 -X utf8 scripts/doc_lint.py CHANGELOG.md README.md README-Antigravity.md` | Toàn bộ manifest, `Cargo.toml`, `scripts/tdq_rust_cli.py`, `tools/` mang `0.109.0`; `CHANGELOG.md` 434 dòng; `doc_lint` thoát 0 (`0` vi phạm) | PASS |
| Q2 | Biên dịch & `cargo test --locked` Rust `0.109.0` trên 3 OS thật và khớp SHA-256 `bin/` <-> `plugins/` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` + đối chiếu SHA-256 3 binary giữa `bin/`, `plugins/` và `~/.gemini/` | Windows `55/55` (`0.49s`), Linux `ubuntu-100-95` `55/55` (`0.19s`), macOS `mbair` `55/55` (`0.23s`), đã dọn `/tmp/tdq-build-0109*` (`CLEAN_TMP_OK`); `sha_3os_match=3/3` | PASS |
| Q3 | Đóng gói `plugins/tdq-workflow-agy/` (`0` findings), cài local `~/.gemini/` giữ RTK/Caveman và kiểm `GEMINI.md`/`CLAUDE.md` | `agy.EXE plugin validate plugins/tdq-workflow-agy --strict --json` + kiểm `~/.gemini/` + `log-verify.json` | `findings: []`; `~/.gemini/config/plugins/tdq-workflow-agy/plugin.json` & `tdq_rust_cli.py` đạt `0.109.0` (RTK `1.2.0`, Caveman 3 server); `TDQ_LOG=1/0` đạt chuẩn (`overall_pass: true`) | PASS |
| Q4 | Tài liệu `README*`, Graphify và Master Map `current` (`0` lý do `stale`) | Kiểm `README.md`/`README-Antigravity.md` + `py -3 -X utf8 scripts/tdq_archify.py status --project .` | `README.md` mang `0.109.0`, badge `5128%20passed` / `5.128 passed`, `L80` mô tả native UI; `tdq_archify.py status` báo `status: current`, `reasons: []` | PASS |
| Q5 | Hồi quy `full`, merge `dev`, xuất `main` + `release/antigravity`, tag `v0.109.0` và `git ls-remote origin` | `run_full_verification.py`, 6-file pytest, `smoke-e2e --changed`, `tron-bo` + tái kiểm cô lập, `git ls-remote origin` | `run_full_verification` 27/27, 6-file 139/139, `smoke-e2e` 428/428, `tron-bo` 5.126+2=5.128 passed (0 fail thật); 4 ref trên `origin` khớp `release-receipt.json` (`tag_points_to_main=True`) | PASS |
| QC-F1 | `tdq_meta_gate.py`, `smoke-e2e --changed`, `tron-bo`, `tdq_test.py so` và cụm module chạm | `py -3 -X utf8 scripts/tdq_meta_gate.py` + `scripts/tdq_test.py so` + `pytest -q tests/test_agy_plugin_validate.py tests/test_tdq_rust_cli.py tests/test_build_portable.py` | `Auto Meta-Gate: PASS (2/2 checks, 0.11s)`; `full-suite runs: 1 of budget 3`, `radius misses: 0`; touched pytest `73 passed, 4 subtests passed in 25.24s` | PASS |
| QC-F2 | Kiểm thử hồi quy vùng chạm theo mọi dòng `Chạm:` | Ánh xạ mọi node `Chạm:` từ `T1.1`..`T4.1` tới suite kiểm thử đã chạy | Mọi vùng chạm đều có kiểm thử thực thi đạt xanh (Rust crate -> `cargo test` 55/55; CLI -> `test_tdq_rust_cli.py`; AGY tools/bundle -> `test_agy_*` + `run_full_verification` 27/27; Docs -> `doc_lint.py`; Archify -> `status`; Release plumbing -> `test_build_portable.py` + `ls-remote`); không có mục nào `KHÔNG CÓ TEST` | PASS |
| QC-F3 | Bảo toàn 4 ràng buộc kiến trúc ở Spec §5 | Kiểm số dòng `CHANGELOG.md`, luồng lọc `--sinh-main`/`--sinh-release-agy`, `scripts/i18n_check.py`, và lịch sử ghi `state.json` | `CHANGELOG.md` 434 <= 500 dòng; `main` lọc giữ 220/8160, `release/antigravity` lọc giữ 222/8160 (216 tệp text 0 CRLF); `i18n_check.py` = 0 lỗi tiếng Việt ở 3 tệp Python đã sửa; `state.json` chỉ sửa qua `tdq_state.py` | PASS |
| QC-F4 | Clean Code Invariants & 5 SOLID trên mã sửa (`tools/build_agy_plugin.py`, `tools/run_full_verification.py`) | Đọc mã nguồn sửa đổi + đo AST độ dài hàm và docstring | Phần sửa dùng hàm thủ tục theo kiến trúc sẵn có (không thêm class/tầng mới): `_build_host_rust_binary` (18 dòng), `_resolve_binary_source` (27 dòng), `_stage_single_binary` (44 dòng) đều <= 50 dòng, có docstring tiếng Anh, fail-closed (`RuntimeError` / `failures`), không trùng lặp logic; ngoại lệ duy nhất hàm `main()` sẵn có của `run_full_verification.py` dài 131 dòng từ trước | PASS |

## Bằng chứng

### Q1
```text
Q1_PASS: changelog_lines=434, doc_lint=0
```

### Q2
```text
Q2_PASS: ['test result: ok. 51 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.49s', 'test result: ok. 4 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s', 'test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s'] sha_3os_match=3/3
SSH ubuntu-100-95 (linux-musl): cargo test --locked 55 passed (0.19s), CLEAN_TMP_OK
SSH mbair (darwin-arm64): cargo test --locked 55 passed (0.23s), CLEAN_TMP_OK
```

### Q3
```text
Q3_PASS: agy_findings=0, local_0.109.0=True, log_verify=True
install_agy_plugin: 294 files -> C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy
rtk 1.2.0 preserved; caveman wrapped ['lsp', 'chrome-devtools', 'tavily-primary']
```

### Q4
```text
Q4_PASS: readme_5128=True, archify=current
{"status": "current", "reasons": [], "manifest_path": "docs/architecture/manifest.json"}
```

### Q5
```text
tron-bo --workers auto --fresh --reuse off: 5126 passed, 37 skipped, 3137 subtests, 2 parallel-CPU flakes
Isolated rerun (task-33669): test_full_six_layer_verify_compiled_plugin_and_snapshot_invariant PASSED
Solo idle CPU rerun (task-33692): test_measure_hook_latency PASSED (Hot Direct 18.64 ms <= 25.0 ms, Weighted 35.85 ms <= 40.0 ms, 8.1x faster)
smoke-e2e --changed --workers auto --fresh: 428 passed, 0 skipped, 239 subtests, 0 failed (145.67s)
Q5_LS_REMOTE:
e5bcb9fd215d51d3ca8a48bf5ede49a9cebc0a4d	refs/heads/dev
8f044ea6bc37457b2706b8538b0066ed6f02e946	refs/heads/main
51f06d51f286815b6f160c55225482db87aea30a	refs/heads/release/antigravity
fccc092c70077b85b97c19310b757205ef8e01f6	refs/tags/v0.109.0
```

### QC-F1 — QC-F4
```text
META_GATE: Auto Meta-Gate: PASS (2/2 checks, 0.11s)
TDQ_TEST_SO: full-suite runs: 1 of budget 3 | radius misses: 0
TOUCHED_PYTEST: 73 passed, 4 subtests passed in 25.24s
I18N_CHECK_RC=0: 0 Vietnamese line(s) in 3 file(s)
AST_FN tools/build_agy_plugin.py:_build_host_rust_binary lines=18 docstring=True
AST_FN tools/build_agy_plugin.py:_resolve_binary_source lines=27 docstring=True
AST_FN tools/build_agy_plugin.py:_stage_single_binary lines=44 docstring=True
AST_FN tools/run_full_verification.py:main lines=131 docstring=False
```

## Lệch spec chờ duyệt
không có (việc đổi host SSH Linux từ `serverai` sang `ubuntu-100-95` đã được người dùng phê duyệt qua `ask_question` ở chặng `T1.2`; target `darwin-x64` nằm ngoài phạm vi cục bộ và bàn giao cho CI qua `--allow-host-only-skew` như đã chốt trong Spec §1).

## Kết luận
PASS — Đạt trọn bộ 5/5 hạng mục DoD (`Q1`–`Q5`) và 4/4 cổng cố định (`QC-F1`–`QC-F4`) ở mức `full`, sẵn sàng chuyển sang pha `report`.
