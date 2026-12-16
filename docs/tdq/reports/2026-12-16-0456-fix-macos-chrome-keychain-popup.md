# BÁO CÁO — Chặn hộp thoại macOS Chrome Keychain -25307 trong môi trường cô lập

Ngày: 2026-12-16 · Mã yêu cầu: 2026-12-16-0456-fix-macos-chrome-keychain-popup (7/7 task & QC Vòng 1–2 cùng 4/4 DoD tick đủ: T1.1..T3.2, QC1.1..QC1.2, Q1..Q4) · Domain: code-build · Persona: macOS Systems & Browser Security Engineer · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Khi chạy kiểm thử trong thư mục cô lập trên máy Mac, trình duyệt ngầm không tìm thấy chuỗi khóa mặc định nên bật hộp thoại hỏi mật khẩu Chrome. Đợt sửa này tự động gắn cặp cờ kho khóa giả lập trên hai đường thực thi trong kho mã và vá thẳng bộ công cụ tại máy. Toàn bộ bài kiểm thử thực địa đạt xanh sạch với 0 cảnh báo chuỗi khóa trong nhật ký hệ thống macOS.

**Trước request (trạng thái/flow):** Môi trường kiểm thử tách thư mục gốc sang vùng tạm trống, khiến trình duyệt ngầm của Archify trên máy Mac gọi dịch vụ chuỗi khóa thất bại và bật hộp thoại chặn màn hình; bộ mở trình duyệt gỡ lỗi cũng chưa đồng bộ cờ kho khóa giả lập theo từng hệ điều hành.

**Sau request (trạng thái/flow):** Luồng thực thi trên máy Mac tự động chèn cờ kho khóa giả lập trước khi trình duyệt khởi chạy và vẫn giữ nguyên kênh ống dẫn gỡ lỗi, đồng thời đồng bộ đầy đủ qua ba hướng bảo vệ:
- **Lớp bọc trong kho mã:** Bộ xuất báo cáo và bộ cô lập tiến trình kiểm thử tự tạo lớp bọc tạm có quyền thực thi riêng trên máy Mac để nạp cờ kho khóa giả lập, giữ nguyên kênh truyền lệnh ngầm và tự dọn sạch sau khi chạy xong.
- **Vá thất bại an toàn và tĩnh lặng nhật ký:** Nếu biến trình duyệt tùy chỉnh bị để trống hoặc trỏ sai đường dẫn, hệ thống từ chối chạy mà không tự ý đổi sang trình duyệt hệ thống, đồng thời giữ kênh lỗi im lặng khi tắt nhật ký hoặc khởi tạo môi trường kiểm thử.
- **Đồng bộ gỡ lỗi đa hệ điều hành và bản cài tại máy:** Bộ mở trình duyệt gỡ lỗi áp dụng cờ phù hợp riêng cho máy Mac và Linux trong khi giữ nguyên Windows, còn bản cài Archify trên máy cũng được vá kiểm tra lặp lại an toàn.

```mermaid
flowchart LR
  A["Trước: HOME tạm trống → thiếu chuỗi khóa"] --> B["Chrome bật hộp thoại hỏi mật khẩu -25307"]
  C["Sau: Môi trường cô lập trên macOS"] --> D["Lớp bọc tạm chèn 2 cờ kho khóa giả lập"]
  D --> E["Giữ nguyên ống dẫn gỡ lỗi & dọn tạm sạch"]
  C --> F["Bộ gỡ lỗi MCP + bản cài tại máy đồng bộ cờ"]
  E --> G["Chạy thật xanh sạch · 0 lỗi -25307"]
  F --> G
```

**Đã test gì / Phương pháp kiểm chứng:**
- Chạy 8 bộ kiểm thử đơn vị và tích hợp (`tests/test_macos_chrome_keychain_guard.py`, `tests/test_archify_delivery.py`, `tests/test_no_window_flags.py`, `tests/test_tdq_mcp_full_access.py`, `tests/test_plugin_scripts_parity.py`, `tests/test_tdq_test_process.py`, `tests/test_runtime_logging.py`, `tests/test_archify_logging.py`) và bộ `node --test /Users/tdq/.local/share/archify/test/visual-check.test.mjs`.
- Chạy kiểm thử thực địa qua `scripts/tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh` trong `HOME` cô lập trên macOS, đối chiếu trực tiếp bằng `/usr/bin/log show --start "2026-12-16 12:47:05"` (kể cả `--info --debug`) lọc `-25307`, `errSecNoDefaultKeychain` và `SecurityAgent Chrome`.
- Kiểm định sổ cái `tdq verify --all --serial --no-cache --json`, `tdq finish --pre-qc`, `tdq_test.py smoke-e2e --changed`, `cargo test --locked`, `scripts/sync_plugin_scripts.py --check`, `scripts/tdq_archify.py status`, quét AST (`<= 50` LOC / `cyc <= 10` / `cog <= 15`) trên tất cả hàm chạm và kiểm tra `0 .pyc`.
- QC độc lập 2 vòng: Vòng 1 phát hiện 4 lỗi tích hợp (`TDQ_LOG=0`/`1` rò log từ `IsolatedJob.__enter__`, múi giờ `_now()`, `base_env` chưa truyền `self.env`, và kiểm tra tên wrapper khi ghi đè `ARCHIFY_CHROME`); đã vá ở `QC1.1..QC1.2` (giữ `_now()` nguyên ISO không múi giờ theo hợp đồng `test_archify_delivery.py:832` và dùng `emit_log=False` trong `_attach_darwin_archify_chrome_wrapper`) rồi chạy lại Vòng 2 (`tdq-qc-tester` + `tdq-reviewer`).

**Kết quả test / Kết quả kiểm chứng:**
- **QC Vòng 2:** `tdq-qc-tester` (`VERDICT: PASS`) và `tdq-reviewer` (`VERDICT: PASS`); hoàn thành `4/4` tiêu chí DoD (`Q1..Q4`) và `4/4` yêu cầu Spec (`M1..M4`).
- **Bộ kiểm thử đơn vị & Node:** `140 passed, 7 skipped in 11.83s` (7 ca Windows skip hợp lệ trên macOS; trong đó `test_tdq_test_process.py` `21 passed`, `test_runtime_logging.py` `12 passed`, `test_archify_logging.py` `33 passed`, `test_tdq_log_toggle_for_serve_directory` `1 passed`); `visual-check.test.mjs` đạt `103 pass, 0 fail, 1 skipped` (`104 tests` trong `25.32s`).
- **Chạy thật `HOME` cô lập & Unified Log:** `test_archify_e2e.py` đạt `3 passed, 6 subtests passed in 9.63s` (`[TDQ:TEST] PASS in 10.46s`); `/usr/bin/log show` ghi nhận `0` bản ghi `-25307`, `errSecNoDefaultKeychain` hay `SecurityAgent Chrome`.
- **Sổ cái, Smoke E2E, Rust & Vệ sinh kho:** `tdq verify --all --serial --no-cache --json` `8/8 PASS` (`ok=true, passed=8, failed=0`); `smoke-e2e --changed` `186 passed, 0 skipped in 20.28s`; `cargo test --locked` `267 passed` (`261 + 6`); `sync_plugin_scripts --check` `0 drift`; `tdq_archify.py status` `current` (`132/132 covered, 0 gaps, 0 spine_errors`); AST max `38 LOC / cyc=10 / cog=15`; `TDQ_LOG=0` xuất `0 B` stderr; `0 .pyc`.

**Đầu ra:** `plugins/tdq-workflow-agy/scripts/{archify_delivery.py,tdq_test_process.py,tdq_devtool_mcp.py}`, `scripts/{archify_delivery.py,tdq_test_process.py,tdq_devtool_mcp.py}`, `tests/{test_macos_chrome_keychain_guard.py,test_tdq_mcp_full_access.py}`, `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, `docs/{architecture/,tdq/models/registry/,tdq/qc/2026-12-16-0456-fix-macos-chrome-keychain-popup.md}` · **Tạo tác:** `docs/tdq/artifacts/2026-12-16-0456-fix-macos-chrome-keychain-popup/` · **Archify HTML:** `docs/tdq/reports/2026-12-16-0456-fix-macos-chrome-keychain-popup.html`

**Giới hạn:**
- Kho git ngoài `/Users/tdq/.local/share/archify` giữ thay đổi cục bộ trên `archify/bin/visual-check.mjs` theo lựa chọn `1C` (không mở PR upstream `tt-a1i/archify`).
- Theo phương án `2A`, profile `chrome-dev-profile` trên macOS/Linux có thể cần đăng nhập lại 1 lần khi dùng `--password-store=basic`; Windows giữ nguyên không đổi.
- Khi chạy `tdq_archify.py sync-master`, công cụ sinh lại 4 file sidecar chưa theo dõi git (`docs/architecture/runtime-verification.{browser-check,delivery,finalize-summary,finalize}.json`); đã dọn sạch để giữ cây git chuẩn.
- `tdq-reviewer` ghi nhận 1 lưu ý `[LOW]` không chặn: nếu caller truyền bản sao `{**os.environ, "ARCHIFY_CHROME": ""}` giữ nguyên key `TDQ_ARCHIFY_CHROME_WRAPPED=1`, `IsolatedJob.__init__` không xóa key metadata thừa khỏi `self.env` (lớp `prepare_darwin_archify_chrome_env` vẫn fail-closed khi chạy thật).
- Phát hiện tách biệt ngoài phạm vi request: `tests/test_tdq_runtime_bench.py::test_runtime_all_scenarios_use_real_processes_and_persist_proof` có flake sẵn có ở kịch bản `join` khi `TDQ_LOG` bật mặc định (`scripts/tdq_test.py:1387` lazy `import tdq_ccr` kéo `scripts/setup_status.py:34` gọi `sys.path.insert(0, ...)` làm xê dịch `sys.path` trong lúc thread 2 chạy `importlib.metadata.distributions()` ở `tdq_test_receipt._runtime_identity()`, dẫn tới nhân đôi danh sách `packages`); đã ghi nhận riêng để xử lý ở đợt khác mà không chạm code ngoài phạm vi.

**Lệch spec chờ duyệt:** `0` (`tdq state lech list`: `no spec deviation recorded`).

**Git:** chưa commit (đang dừng trên nhánh `feat/fix-macos-chrome-keychain-popup` gốc `b98e4bb7`, chờ bạn xác nhận `"commit"` hoặc `"chưa"`).

## Thời gian
```text
Request `2026-12-16-0456-fix-macos-chrome-keychain-popup` · lane full · opened at 2026-12-16T04:59:01+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 10 min | 3 min [partial] | 15s [partial] | — [unavailable] | 3 min [partial] | 7 min [partial] | 1 |
| spec | 8 min | 4 min [partial] | 49s [partial] | — [unavailable] | 4 min [partial] | 4 min [partial] | 2 |
| plan | 6h 48min | 6 min [partial] | 1 min [partial] | — [unavailable] | 6 min [partial] | 6h 41min [partial] | 2 |
| implement | 6 min | 6 min [partial] | 1 min [partial] | — [unavailable] | 6 min [partial] | 0s [partial] | 1 |
| qc | 45 min | 45 min [partial] | 9 min [partial] | — [unavailable] | 45 min [partial] | 7s [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 7h 57min | 1h 04min [partial] | 12 min [partial] | — [unavailable] | 1h 04min [partial] | 6h 52min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 7 min (1 turn(s))
MD/Code ratio: 0.27x (spec 122L + plan 116L / code 876L)

## Agent Role Telemetry

No agent role telemetry recorded yet.
```

## Thân PR
**Tóm tắt:** Khắc phục triệt để lỗi hộp thoại macOS Chrome Keychain `-25307` (`errSecNoDefaultKeychain` từ `SecItemAdd`) khi chạy kiểm thử cô lập `HOME` bằng cơ chế bọc `ARCHIFY_CHROME` `0700` bảo toàn pipe `fd 3/4` trên macOS trong `archify_delivery.py` và `tdq_test_process.py`, đồng bộ cờ Keychain 3 hệ điều hành trong `tdq_devtool_mcp.py`, và vá idempotent `visual-check.mjs` (`1C + 2A`). · **Trước/Sau:** Xem báo cáo trực quan Archify HTML tại `docs/tdq/reports/2026-12-16-0456-fix-macos-chrome-keychain-popup.html` và hồ sơ QC tại `docs/tdq/qc/2026-12-16-0456-fix-macos-chrome-keychain-popup.md`. · **Đã kiểm:** `tdq verify --all --serial --no-cache --json` (`8/8 PASS`), `140 passed, 7 skipped` trên 8 suite Python, `visual-check.test.mjs` (`103 pass, 0 fail`), chạy thật `test_archify_e2e.py` (`3 passed, 6 subtests`) với `/usr/bin/log show` ghi nhận `0` bản ghi `-25307`, `smoke-e2e --changed` (`186 passed`), `cargo test --locked` (`267/267`), `sync_plugin_scripts --check` (`0 drift`), `tdq_archify status` (`current 132/132`), AST `K-3` (`<=50/10/15`), `TDQ_LOG=0` (`0 B`), `0 .pyc`. · **Rủi ro hồi quy:** Bảo vệ bởi suite hồi quy chuyên biệt `tests/test_macos_chrome_keychain_guard.py` (kể cả test pipe `fd 3/4`, fail-closed, nested `IsolatedJob`, `TDQ_LOG=0/1`), `test_tdq_mcp_full_access.py`, và chạy thực địa kiểm chứng log hệ thống macOS; mọi giới hạn cục bộ được liệt kê rõ trong mục `Giới hạn`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-16-0456-fix-macos-chrome-keychain-popup.manifest.json -->
<!-- manifest_digest: de89da9374cd1ea569a50859610da8da8aae643576b7e358672343edce78a8bf -->
<!-- tdq-archify-binding:end -->