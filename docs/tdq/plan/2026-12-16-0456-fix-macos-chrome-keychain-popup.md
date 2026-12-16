# PLAN — Chặn hộp thoại macOS Chrome Keychain -25307 trong môi trường cô lập

Ngày: 2026-12-16 · Spec: ../spec/2026-12-16-0456-fix-macos-chrome-keychain-popup.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: main (MẶC ĐỊNH lúc duyệt nếu user không đổi; user được đổi qua --mode)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành bốn đợt tuần tự để sửa triệt để hộp thoại hỏi chuỗi khóa trên máy Mac. Đợt đầu vừa xây lớp bọc trong kho mã vừa đồng bộ bộ mở trình duyệt gỡ lỗi ở hai luồng độc lập. Hai đợt sau vá bản cài tại máy, đồng bộ bản sao và kiểm chứng chạy thật để xác nhận sạch hoàn toàn lỗi.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`flash` cho explorer, `inherit` cho implementer/QC; Swarm dùng `tdq config show` `swarm.role_models`: `gemini-4-hydrogen-*` cho workers/monitor/integrator, `inherit` cho planner/QC).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | Luồng chính thực thi (`main`) | `inherit` | `high` | Có thể đổi sang `subagent` lúc duyệt nếu muốn tách 2 worker đợt 1 |
| `qc` | `tdq-qc-tester` + `tdq-reviewer` | `inherit` | `high` | Mức `full`: rà soát chéo clean code, 3 HĐH và log hệ thống macOS |
| `report` | Tổng hợp & Archify HTML (`main`) | `inherit` | `medium` | Xuất báo cáo Markdown, HTML drilldown và Tailscale Serve |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c` và bản xem trước Archify HTML `current` (tách lớp bọc trong kho, đồng bộ bộ cờ khởi chạy và vá bản cài tại máy theo quy trình bốn đợt).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-5` (`docs/kien-truc.md`: parity `6` bề mặt, single-writer `state.json`, `<= 50` LOC/hàm, `TDQ_LOG=0` xuất `0 B` stderr, giữ `hooks.json` 3/5 và `schema_version=6`, đồng bộ Master Archify `current`).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `_resolve_darwin_chrome_executable`, `prepare_darwin_archify_chrome_env`, `patch_archify_visual_check_keychain_flags` | `plugins/tdq-workflow-agy/scripts/archify_delivery.py` (`T1.1`) | `scripts/tdq_test_process.py` (`T1.1`), `T2.1`, `tests/test_macos_chrome_keychain_guard.py` |
| `_private_environment` (`darwin` `ARCHIFY_CHROME` wrapper) | `plugins/tdq-workflow-agy/scripts/tdq_test_process.py` (`T1.1`) | `tests/test_archify_e2e.py` (`T3.2`), `tests/test_macos_chrome_keychain_guard.py` |
| `_chrome_launch_args` (3-OS keychain flags) | `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` (`T1.2`) | `ensure_chrome_running`, `tests/test_tdq_mcp_full_access.py`, `tests/test_no_window_flags.py` |
| `chromeVisualBrowserArgs` (local `--use-mock-keychain`, `--password-store=basic`) | `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs` (`T2.1`) | Node `visual-check.test.mjs`, `ChromeVisualBrowser` |

## P1 — Vỏ bọc ARCHIFY_CHROME & Bộ cờ Chrome DevTools MCP
- [x] **T1.1** (e12m) Cài đặt helper bọc `ARCHIFY_CHROME` trên macOS và nối vào `_execute_finalize_process` cùng `_private_environment` — Test: `.venv/bin/python -B -X utf8 -m pytest -q tests/test_macos_chrome_keychain_guard.py tests/test_archify_delivery.py`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` hành vi Linux/Windows, không bypass biến `ARCHIFY_CHROME` rỗng hoặc hỏng khi caller truyền sai
  - Chạm: `plugins/tdq-workflow-agy/scripts/archify_delivery.py`, `scripts/archify_delivery.py`, `plugins/tdq-workflow-agy/scripts/tdq_test_process.py`, `scripts/tdq_test_process.py`
  - Sinh ra: `tests/test_macos_chrome_keychain_guard.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `env: Mapping[str, str], wrapper_dir: Path | None` | Produces: `dict[str, str]` + wrapper script `0700` dùng `exec "$TDQ_ARCHIFY_CHROME_REAL" --use-mock-keychain --password-store=basic "$@"`
  - Neo & Công cụ: Edit `plugins/tdq-workflow-agy/scripts/archify_delivery.py` tại `_execute_finalize_process` (`L559-578`), Edit `plugins/tdq-workflow-agy/scripts/tdq_test_process.py` tại `_private_environment` (`L38-74`), đồng bộ sang `scripts/`, Write `tests/test_macos_chrome_keychain_guard.py`
  - Trước → Sau: `_execute_finalize_process` & `_private_environment` chạy Chrome mặc định thiếu mock keychain trên `HOME` cô lập → tự tạo wrapper `0700` trên `darwin`, giữ `fd 3/4` và dọn thư mục tạm trong `finally`
  - Tiêu chí chấp nhận (EARS): KHI chạy `_execute_finalize_process` hoặc `_private_environment` trên `darwin`, HỆ THỐNG PHẢI bọc `ARCHIFY_CHROME` hợp lệ với `TDQ_ARCHIFY_CHROME_WRAPPED=1` và giữ fail-closed nếu đường dẫn tùy chỉnh sai
  - Logic cốt lõi: `_resolve_darwin_chrome_executable` không fallback khi `ARCHIFY_CHROME` đã đặt mà hỏng; `prepare_darwin_archify_chrome_env` ghi script không nội suy shell qua `TDQ_ARCHIFY_CHROME_REAL`; cung cấp thêm `patch_archify_visual_check_keychain_flags()` cho `T2.1`
  - Ca góc hiểm & Assert: Wrapper giữ nguyên `fd 3/4` trên `--remote-debugging-pipe`, chống lặp khi `TDQ_ARCHIFY_CHROME_WRAPPED=1` · `assert wrapped["TDQ_ARCHIFY_CHROME_WRAPPED"] == "1" and "Linux" not in wrapped_non_darwin`

- [x] **T1.2** (e8m) Cập nhật `_chrome_launch_args` theo 3 hệ điều hành trong `tdq_devtool_mcp.py` & bổ sung test hồi quy — Test: `.venv/bin/python -B -X utf8 -m pytest -q tests/test_tdq_mcp_full_access.py tests/test_no_window_flags.py`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` cờ `0x08000000` trên Windows, không thay đổi logic sync `mcp_config.json` hay profile dir
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `scripts/tdq_devtool_mcp.py`, `tests/test_tdq_mcp_full_access.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: `chrome_exe: str, port: int, profile_dir: str` | Produces: `list[str]` chứa cờ Keychain phù hợp theo `platform.system()`
  - Neo & Công cụ: Edit `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` tại `_chrome_launch_args` (`L1111-1122`), đồng bộ sang `scripts/tdq_devtool_mcp.py`, Edit `tests/test_tdq_mcp_full_access.py`
  - Trước → Sau: `_chrome_launch_args` thiếu cờ kho khóa giả lập → gắn `--use-mock-keychain` + `--password-store=basic` trên `Darwin`, `--password-store=basic` trên `Linux`, giữ nguyên `Windows`
  - Tiêu chí chấp nhận (EARS): Luôn sinh danh sách tham số đúng cho 3 HĐH với hàm `<= 50` LOC (`cyc <= 10`, `cog <= 15`, `K-3`) và `TDQ_LOG=0` không in stderr
  - Logic cốt lõi: Kiểm tra `platform.system().lower()` một lần trong `_chrome_launch_args`, nối đúng cờ cho `darwin`/`linux`, giữ nguyên `test_tdq_devtool_mcp_launch_chrome_flags` và kiểm tra AST complexity sẵn có
  - Ca góc hiểm & Assert: Giả lập `Darwin`/`Linux`/`Windows` đều ra thứ tự cờ hợp lệ không trùng lặp · `assert "--use-mock-keychain" in darwin_args and "--use-mock-keychain" not in win_args`

**Xong P1 khi**: Cả 2 file test mới/cập nhật cho Đợt 1 đạt `exit=0`, `0` vi phạm AST `<= 50` dòng/hàm.

## P2 — Vá cục bộ visual-check.mjs, đồng bộ mirror & Master Archify
- [x] **T2.1** (e8m) Vá idempotent `visual-check.mjs` (`1C`), kiểm tra Node test, đồng bộ 2 bề mặt script & cập nhật Master Registry Archify — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && node --test /Users/tdq/.local/share/archify/test/visual-check.test.mjs && python3 -B -X utf8 scripts/tdq_archify.py status`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` không push PR lên `tt-a1i/archify`, giữ `ChromeVisualBrowser` test Windows tại dòng 421 xanh
  - Chạm: `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/arch_delivery_engine.json`, `docs/tdq/models/registry/nodes/verify_test_engine.json`, `docs/tdq/models/registry/nodes/setup_devtools_mcp.json`, `docs/architecture/index.html`, `docs/architecture/manifest.json`, `docs/architecture/registry-bundle.js`, `docs/architecture/nodes/arch_delivery_engine.json`, `docs/architecture/nodes/verify_test_engine.json`, `docs/architecture/nodes/setup_devtools_mcp.json`
  - Cần: `T1.1, T1.2`
  - Giao tiếp: Consumes: Script đồng bộ từ `T1.1`, `T1.2` | Produces: `visual-check.mjs` có đủ 2 cờ + `0 drift` + Master Registry `current`
  - Neo & Công cụ: Vá bản cài `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs`, chạy `scripts/sync_plugin_scripts.py` và `scripts/tdq_archify.py sync-master`
  - Trước → Sau: Bản cài Archify tại máy thiếu cờ mock keychain và registry bị lệch hash sau sửa script → vá sạch idempotent tại chỗ, pass `visual-check.test.mjs` và đồng bộ `current` `132/132`
  - Tiêu chí chấp nhận (EARS): KHI chạy `sync_plugin_scripts.py --check`, `node --test`, và `tdq_archify.py status`, HỆ THỐNG PHẢI báo `0 drift`, `0 fail`, và trạng thái `current`
  - Logic cốt lõi: Gọi helper vá cục bộ từ `T1.1` để bảo đảm idempotent không chèn trùng cờ; chạy `sync_plugin_scripts.py` rồi `tdq_archify.py sync-master` để cập nhật hash node liên quan
  - Ca góc hiểm & Assert: Gọi patch 2 lần không tạo phần tử trùng trong tham số khởi chạy · `assert status == "current" and drift == 0`
  - Dùng: `chrome-devtools` (mcp)
    - Để: Kiểm tra hiển thị báo cáo HTML và đồng bộ Archify `current` | Ra: `visual-check.mjs` vá sạch + Master Registry `current` | Kiểm: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && node --test /Users/tdq/.local/share/archify/test/visual-check.test.mjs && python3 -B -X utf8 scripts/tdq_archify.py status` | Không dùng cho: Sửa logic layout của `visual-check.mjs`

**Xong P2 khi**: `visual-check.test.mjs` pass `100%`, `sync_plugin_scripts --check` `0` drift, và `tdq_archify.py status` đạt `current`.

## P3 — Log & test bắt buộc
- [x] **T3.1** (e6m) Kiểm định `TDQ_LOG=0/1`, chuẩn AST `<= 50` LOC/fn và sạch `.pyc` — Test: `.venv/bin/python -B -X utf8 -m pytest -q tests/test_macos_chrome_keychain_guard.py -k tdq_log`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ kênh log chuẩn của các module không chạm
  - Chạm: `tests/test_macos_chrome_keychain_guard.py`
  - Cần: `T1.1, T1.2, T2.1`
  - Giao tiếp: Consumes: `archify_delivery`, `tdq_devtool_mcp` với `TDQ_LOG=0` và `TDQ_LOG=1` | Produces: `0 B` stderr khi `TDQ_LOG=0`, log ISO hợp lệ khi `TDQ_LOG=1`
  - Neo & Công cụ: Bổ sung ca test `test_tdq_log_zero_silences_wrapper_and_launcher` trong `tests/test_macos_chrome_keychain_guard.py`
  - Trước → Sau: Chưa có phép đo tự động cho `TDQ_LOG=0/1` trên các helper wrapper mới → khóa chặt đầu ra stderr bằng test `capsys`
  - Tiêu chí chấp nhận (EARS): KHI bật `TDQ_LOG=0`, HỆ THỐNG PHẢI trả về đúng `0 B` trên `stderr`, còn khi `TDQ_LOG=1` ghi dòng log có mốc ISO
  - Logic cốt lõi: Kiểm tra trực tiếp bằng `capsys` cho cả helper wrapper lẫn `_chrome_launch_args` / `ensure_chrome_running`, kết hợp quét AST `<= 50` dòng
  - Ca góc hiểm & Assert: Gọi helper với path sai dưới `TDQ_LOG=0` vẫn không rò stderr · `assert capsys.readouterr().err == ""`

- [x] **T3.2** (e10m) Chạy toàn bộ regression unit tests và xác nhận thực địa `test_archify_e2e.py` cô lập `HOME` kèm đối chiếu unified log macOS (`0` lỗi `-25307`) — Test: `.venv/bin/python -B -X utf8 -m pytest -q tests/test_macos_chrome_keychain_guard.py tests/test_archify_delivery.py tests/test_no_window_flags.py tests/test_tdq_mcp_full_access.py && python3 -B -X utf8 scripts/tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh`
  - Req: `§1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` không chạy `tron-bo` toàn kho nếu chưa tới pha QC, không commit/push git
  - Chạm: `tests/test_macos_chrome_keychain_guard.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: Bộ suite unit + `tests/test_archify_e2e.py` dưới `tdq_test.py` cô lập `HOME` | Produces: Kết quả PASS và biên nhận unified log `0` lỗi `-25307`
  - Neo & Công cụ: Chạy `pytest` trên 4 suite unit, `tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh`, và `/usr/bin/log show --last 5m` lọc `SecurityAgent`/`SecItemAdd` + `-25307`
  - Trước → Sau: Chạy `test_archify_e2e.py` trước sửa làm bật hộp thoại Keychain và sinh lỗi `-25307` trong unified log → chạy thật sau sửa đạt `exit=0` và `0` bản ghi `-25307`
  - Tiêu chí chấp nhận (EARS): KHI chạy xong `tests/test_archify_e2e.py` qua `tdq_test.py` dưới `HOME` cô lập, HỆ THỐNG PHẢI đạt `exit=0` và truy vấn unified log không có `-25307` hay `errSecNoDefaultKeychain`
  - Logic cốt lõi: Bổ sung thêm assertion end-to-end trong `tests/test_macos_chrome_keychain_guard.py` chạy `visual-check.mjs` hoặc wrapper giả lập giữ pipe `fd 3/4` và đo log thực tế sau `tdq_test.py`
  - Ca góc hiểm & Assert: Tiến trình Chrome khởi tạo qua `--remote-debugging-pipe` trong `HOME` trống hoàn toàn · `assert rc == 0 and "-25307" not in log_out`

**Xong P3 khi**: Đạt `0` lỗi trên 4 suite unit, `tdq_test.py vung-cham` trên `tests/test_archify_e2e.py` PASS, và macOS unified log không có `-25307` phát sinh mới.

## Cụm song song
- **Wave 1:** `T1.1` (`archify_delivery.py`, `tdq_test_process.py`, `test_macos_chrome_keychain_guard.py`) || `T1.2` (`tdq_devtool_mcp.py`, `test_tdq_mcp_full_access.py`) — không giao file nhau; nếu chọn `subagent`, cấp `Workspace: branch` tách biệt.
- **Wave 2:** `T2.1` (vá cục bộ `visual-check.mjs`, `sync_plugin_scripts.py`, `tdq_archify.py sync-master`) sau khi Đợt 1 xong.
- **Wave 3 -> 4:** `T3.1` -> `T3.2` tuần tự trên chủ ghi duy nhất.

## Luật file nóng (một file, nhiều task chạm)
- `tests/test_macos_chrome_keychain_guard.py` được tạo ở `T1.1` và mở rộng ở `T3.1`, `T3.2` — chỉ giao cho một luồng tuần tự (`T1.1 -> T3.1 -> T3.2`), tuyệt đối không sửa đồng thời ở 2 subagent.

## Definition of Done
- [x] Q1 Bộ test wrapper macOS & cờ launcher MCP pass `0` lỗi (`<= 15s`) — `.venv/bin/python -B -X utf8 -m pytest -q tests/test_macos_chrome_keychain_guard.py tests/test_archify_delivery.py tests/test_no_window_flags.py tests/test_tdq_mcp_full_access.py`
- [x] Q2 Parity 2 bề mặt script (`0 drift`), Clean Code AST (`<= 50` LOC/hàm, `TDQ_LOG=0` `0 B` stderr), `tdq_archify.py status` `current` & `0 .pyc` — `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && python3 -B -X utf8 scripts/tdq_archify.py status && python3 -B -c "import pathlib; c=sum(1 for d in ('scripts','plugins','tests','tools','hooks') for _ in pathlib.Path(d).rglob('*.pyc')); assert c==0, c" && .venv/bin/python -B -X utf8 -m pytest -q tests/test_plugin_scripts_parity.py tests/test_tdq_mcp_full_access.py`
- [x] Q3 Bản vá cục bộ `/Users/tdq/.local/share/archify/archify/bin/visual-check.mjs` chứa đủ 2 cờ và pass `visual-check.test.mjs` — `node --test /Users/tdq/.local/share/archify/test/visual-check.test.mjs`
- [x] Q4 Chạy thật `tests/test_archify_e2e.py` qua `tdq_test.py` cô lập `HOME` (`exit=0`) & đối chiếu unified log macOS `0` lỗi `-25307` — `python3 -B -X utf8 scripts/tdq_test.py vung-cham --files tests/test_archify_e2e.py --khong-ep-tron-bo --fresh`

## QC vòng 1 — fix
- [x] **QC1.1** Sửa 4 lỗi vòng 1: tắt log ngoại lai (`emit_log=False`) và tôn trọng `TDQ_LOG`/`ARCHIFY_CHROME` của `IsolatedJob` (kể cả khi kế thừa lồng nhau), siết điều kiện idempotency theo tên wrapper `archify-chrome-wrapper.sh`, giữ nguyên định dạng ISO không múi giờ trong `archify_delivery._now()` theo hợp đồng `test_archify_delivery.py:832`, và thêm test hồi quy (`plugins/tdq-workflow-agy/scripts/archify_delivery.py`, `plugins/tdq-workflow-agy/scripts/tdq_test_process.py`, `tests/test_macos_chrome_keychain_guard.py`)
- [x] **QC1.2** Đồng bộ mirror (`scripts/sync_plugin_scripts.py`), đồng bộ Master Archify (`sync-master` + dọn 4 file sidecar `runtime-verification.*.json` nếu sinh lại), xác minh lại toàn bộ 8 suite hồi quy (`test_macos_chrome_keychain_guard.py`, `test_archify_delivery.py`, `test_no_window_flags.py`, `test_tdq_mcp_full_access.py`, `test_plugin_scripts_parity.py`, `test_tdq_test_process.py`, `test_runtime_logging.py`, `test_archify_logging.py`), chạy thực địa `test_archify_e2e.py` + unified log `0` `-25307`, `cli verify --all --serial --json` `8/8 PASS`
