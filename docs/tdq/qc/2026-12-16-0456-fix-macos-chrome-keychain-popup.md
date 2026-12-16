# QC — Chặn hộp thoại macOS Chrome Keychain -25307 trong môi trường cô lập
Ngày: 2026-12-16 · Plan: ../plan/2026-12-16-0456-fix-macos-chrome-keychain-popup.md (Vòng 2)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card
- Luồng đổi: (1) Bọc `ARCHIFY_CHROME` trên macOS qua script `0700` chèn `--use-mock-keychain --password-store=basic` trước `"$@"` và giữ nguyên pipe `fd 3/4` trong `_execute_finalize_process` (`archify_delivery.py`) cùng `_private_environment` / `IsolatedJob` (`tdq_test_process.py`, `emit_log=False`, truyền `base_env=self.env`, fail-closed khi `ARCHIFY_CHROME` rỗng/hỏng, dọn wrapper tạm trong `finally`); (2) Đồng bộ `_chrome_launch_args` theo 3 hệ điều hành (`Darwin`: cả 2 cờ, `Linux`: `--password-store=basic`, `Windows`: giữ nguyên) trong `tdq_devtool_mcp.py`; (3) Vá idempotent `chromeVisualBrowserArgs` trong `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`.
- Chạy thử thật (Before → After + Bằng chứng tươi): Trước vá, chạy `tests/test_archify_e2e.py` trên `HOME` cô lập phát sinh `SecItemAdd` -> `MacOS error: -25307 (errSecNoDefaultKeychain)` và bật hộp thoại `SecurityAgent` Chrome. Sau vá (vòng 2), `tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh` đạt `3 passed, 6 subtests passed in 9.63s` (`E2E_RC=0`, `[TDQ:TEST] PASS in 10.46s`), `/usr/bin/log show --start "2026-12-16 12:47:05"` xác nhận `0` bản ghi `-25307`, `errSecNoDefaultKeychain` hay `SecurityAgent` Chrome (cả mặc định lẫn `--info --debug`).
- Auto Meta-Gate & Smoke E2E: `tdq finish --pre-qc` PASS (`pyc_cleaned=0 budget=ok r5_r17=ok i18n=ok crlf=ok`), `tdq_test.py smoke-e2e --changed` PASS (`186/3388` collected, `0 skipped` in `20.28s`), `cargo test --locked` (`261 + 6 = 267 passed`), `tdq verify --all --serial --json` (`8/8 PASS` không cache và có cache), `tdq archify status` (`current`, `132/132`).
- Rủi ro còn lại: (a) Bản cài cục bộ `~/.local/share/archify` có diff cục bộ trên `visual-check.mjs` do chọn phương án `1C`; (b) Trên `macOS`/`Linux`, profile `chrome-dev-profile` có thể cần đăng nhập lại 1 lần khi dùng `--password-store=basic` theo `2A`; (c) Ghi nhận `[LOW]` non-blocking từ `tdq-reviewer`: nếu caller copy nguyên `{**os.environ, "ARCHIFY_CHROME": ""}` kèm sẵn `TDQ_ARCHIFY_CHROME_WRAPPED=1`, `IsolatedJob.__init__` không pop key `TDQ_ARCHIFY_CHROME_WRAPPED` khỏi `self.env` (nhưng runtime vẫn fail-closed trong `prepare_darwin_archify_chrome_env`); (d) Ghi nhận tách biệt ngoài phạm vi: `tests/test_tdq_runtime_bench.py::test_runtime_all_scenarios_use_real_processes_and_persist_proof` có flake sẵn có trước request tại kịch bản `join` khi `TDQ_LOG` không tắt (`tdq_test.py:1387` lazy `import tdq_ccr` kéo `setup_status.py:34` gọi `sys.path.insert(0, ...)` làm lệch `sys.path` trong lúc thread 2 gọi `importlib.metadata.distributions()`, khiến `packages` bị nhân đôi).

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Test wrapper macOS & cờ launcher MCP (`<= 15s`) | `.venv/bin/python -B -X utf8 -m pytest -q tests/test_macos_chrome_keychain_guard.py tests/test_archify_delivery.py tests/test_no_window_flags.py tests/test_tdq_mcp_full_access.py` | 4 suite + 4 suite mở rộng đạt `140 passed, 7 skipped in 11.83s` | PASS |
| Q2 | Parity 2 bề mặt (`0 drift`), AST `<= 50 LOC` (`K-3`), `TDQ_LOG=0`, Archify `current` & `0 .pyc` | `scripts/sync_plugin_scripts.py --check && scripts/tdq_archify.py status && rglob('*.pyc') && pytest -q tests/test_plugin_scripts_parity.py tests/test_tdq_mcp_full_access.py` | `0 drift`, `current (132/132)`, `pyc=0`, AST max `38 LOC / cyc=10 / cog=15` | PASS |
| Q3 | Bản vá cục bộ `visual-check.mjs` đủ 2 cờ & pass Node test | `node --test /Users/tdq/.local/share/archify/test/visual-check.test.mjs` | `104 tests`, `103 pass, 0 fail, 1 skipped` (`25320.09ms`) | PASS |
| Q4 | Chạy thật `test_archify_e2e.py` `HOME` cô lập & unified log macOS `0` `-25307` | `scripts/tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh && /usr/bin/log show --start "2026-12-16 12:47:05" ...` | `3 passed, 6 subtests passed in 9.63s`, unified log `0` dòng khớp | PASS |

## Truy vết Spec §1c (M1..M4)
| M<k> | Plan Task(s) | Changed File(s) | Verified By Command + Result |
|---|---|---|---|
| M1 | `T1.1`, `QC1.1`, `QC1.2` | `plugins/tdq-workflow-agy/scripts/archify_delivery.py`, `scripts/archify_delivery.py`, `plugins/tdq-workflow-agy/scripts/tdq_test_process.py`, `scripts/tdq_test_process.py`, `tests/test_macos_chrome_keychain_guard.py` | `tdq verify --all --serial --no-cache --json` `M1 rc=0` + `140 passed, 7 skipped` |
| M2 | `T1.2`, `T3.1`, `QC1.2` | `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `scripts/tdq_devtool_mcp.py`, `tests/test_tdq_mcp_full_access.py` | `tdq verify --all --serial --no-cache --json` `M2 rc=0` + `AST <= 50 LOC / cyc<=10 / cog<=15` |
| M3 | `T2.1`, `QC1.2` | `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, `docs/tdq/models/registry/`, `docs/architecture/` | `M3 rc=0`, `0 drift`, `node --test` `103 pass, 0 fail`, `status=current (132/132)` |
| M4 | `T3.2`, `QC1.2` | `tests/test_macos_chrome_keychain_guard.py`, toàn bộ bộ kiểm chứng E2E | `M4 rc=0`, `test_archify_e2e.py` `3 passed`, `/usr/bin/log show` `0` lỗi `-25307` |

## Bằng chứng
### Diễn biến QC Vòng 1 → Fix (`QC1.1..QC1.2`) → Vòng 2
- **Vòng 1 (`VERDICT: FAIL`):** Phát hiện 4 lỗi tích hợp: (1) `IsolatedJob(..., env={"TDQ_LOG": "0"})` rò dòng log `archify_delivery:` khi `os.environ["TDQ_LOG"]=="1"` (`test_tdq_test_process.py` 1 fail); (2) `archify_delivery._now()` không kèm múi giờ khiến `test_runtime_logging.py` fail 3/12 vì nhận dòng log `archify_delivery:` từ `IsolatedJob.__enter__`; (3) `_attach_darwin_archify_chrome_wrapper` đọc `os.environ` thay vì `self.env`; (4) `_is_already_wrapped_darwin_chrome` chưa kiểm tra `Path(wrapper).name == "archify-chrome-wrapper.sh"`. Trong lần thử sửa đầu, thêm múi giờ vào `_now()` làm `test_archify_delivery.py:832` fail regex `\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\] archify_delivery:`, nên đã quay lại giữ `_now()` nguyên định dạng và tắt hẳn `emit_log=False` tại `_attach_darwin_archify_chrome_wrapper`.
- **Vòng 2 (`tdq-qc-tester` + `tdq-reviewer` đều `VERDICT: PASS`):** Đã kiểm chứng độc lập trên working tree cuối.

### Q1..Q4 & Ledger & Unified Log
```text
tdq verify --all --serial --no-cache --json -> ok=true passed=8 failed=0 (M1..M4, Q1..Q4 exit=0)
8 pytest suites -> 140 passed, 7 skipped in 11.83s (test_tdq_test_process 21 passed, test_runtime_logging 12 passed, test_archify_logging 33 passed, test_tdq_log_toggle_for_serve_directory 1 passed)
smoke-e2e --changed -> PASS tests=186 skipped=0 in 20.28s
cargo test --locked -> 261 + 6 = 267 passed
visual-check.test.mjs -> 104 tests, 103 pass, 0 fail, 1 skipped
vung-cham test_archify_e2e.py -> 3 passed, 6 subtests passed in 9.63s; /usr/bin/log show -> 0 hits (-25307 / errSecNoDefaultKeychain / SecurityAgent Chrome)
AST max (16-17 touched fns) -> _private_environment 38 LOC / cyc=10 / cog=15 (all within <=50 / <=10 / <=15)
```

## Lệch spec chờ duyệt
không có

## Kết luận
PASS toàn bộ (`Q1..Q4` và `M1..M4` đều đạt ở Vòng 2 sau khi xử lý dứt điểm 4 lỗi Vòng 1; `0` `.pyc`; `0` lệch spec chờ duyệt).
