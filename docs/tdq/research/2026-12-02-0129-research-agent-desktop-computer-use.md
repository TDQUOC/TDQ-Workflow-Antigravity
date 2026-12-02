# Nghiên cứu Toàn diện `agent-desktop`, Hệ sinh thái Computer Use & Thiết kế Tích hợp `TDQ-Workflow v2.2.0`

Ngày: 2026-12-02 · Request: `2026-12-02-0129-research-agent-desktop-computer-use` · Nguồn chứng thực: `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/evidence.jsonl` (`65` bản ghi `EV-S1..S4`) · Phạm vi: `100%` read-only (không chạy lệnh ghi GUI, không sửa mã sản phẩm, `0` PII).

> **Tóm tắt điều hành:** `vercel-labs/agent-desktop` là hạ tầng điều khiển desktop theo kiến trúc phân tầng sạch (`Rust` `6` crate, `PlatformAdapter` `4` subtrait, pipeline `5` giai đoạn trên `60` lệnh, C-ABI `v6`) dùng cây Accessibility bản địa thay cho vòng lặp ảnh chụp màn hình (`~273 tokens` vùng Apple Maps, mô phỏng giảm `~84%` token theo nguồn web thứ cấp `Single-source`; lưu ý repo gốc `1.0.2` chưa có benchmark `%` VLM đối chiếu trực tiếp) `[EV-S1-01, EV-S2-01, EV-S4-01]`. Đo thực nghiệm trên Windows `v1.1.0` cho thấy đường non-UIA đạt `15.69–18.00 ms`, còn đường khởi tạo UIA chịu nền tối thiểu `45.53–48.32 ms`, trong khi gọi qua `powershell.exe` đội thêm `+121.99` tới `+133.89 ms` `[EV-S3-01..02, EV-S3-12]`. Đối chiếu `4` nhóm (`16` công cụ) trên `8` trục cho thấy phương án tối ưu nhất cho `TDQ-Workflow v2.2.0` là **Option 1 (`4.90/5.00`)**: nạp kỹ năng theo ngữ cảnh + gọi CLI bản địa có cổng lọc PII và phối hợp `chrome-devtools` / `tdq_vision_diff.py`, giữ nguyên `AGENTS.md` ở `2,463 B` (`0 B` phình ngữ cảnh nền) và binary `tdq-dispatch` ở mức `3.17–4.15 MB` `[EV-S4-14..16]`.

---

## 1. Kiến trúc 6 Crate, `PlatformAdapter`, OS Adapters, C-ABI FFI v6 & Pipeline 5 Chặng

### 1.1 Cargo Workspace 6 Thành viên & Hàng rào Phụ thuộc
`agent-desktop` (`v1.0.2`, Rust edition `2024`, MSRV `1.89`, Apache-2.0) tổ chức thành `6` thành viên (`5` default-members và `crates/ffi` build theo profile riêng) `[EV-S1-01]`:

| Thành viên | Package | Vai trò & Ràng buộc phụ thuộc | Nguồn |
|---|---|---|---|
| `crates/core` | `agent-desktop-core` | Domain phi nền tảng (`19` module), `PlatformAdapter`, ref lifecycle, `60` command handler; chỉ dùng `8` crate thuần (`serde`, `serde_json`, `thiserror`, `tracing`, `rustc-hash`, `base64`, `libc`, `smallvec`), cấm import platform crate | `[EV-S1-01, EV-S1-02]` |
| `crates/macos` | `agent-desktop-macos` | `AXUIElement`, `core-foundation`, `CGEventPost`, cầu nối Obj-C (`build.rs`) và helper `agent-desktop-macos-helper` | `[EV-S1-01, EV-S1-05]` |
| `crates/windows` | `agent-desktop-windows` | `uiautomation 0.25`, `windows 0.62.2` (WinRT/WGC/D3D11/UIA), `windows-sys 0.61` (`SendInput`/HiDPI/Security), `png 0.18.1` | `[EV-S1-01, EV-S1-06]` |
| `crates/linux` | `agent-desktop-linux` | `zbus 5.19` (AT-SPI2), `x11rb 0.14` (`xtest`, `randr`, `composite`, `damage`, `shape`, `xkb`), `rustix 1.1.5`, helper `agent-desktop-linux-clipboard-owner` | `[EV-S1-01, EV-S1-07]` |
| `crates/ffi` | `agent-desktop-ffi` | Xuất `cdylib` + `rlib` C-ABI `v6` (`agent_desktop.h`), ép `panic = "unwind"` (khác profile `release` dùng `panic = "abort"`, `<= 15 MB`) | `[EV-S1-01, EV-S1-08]` |
| `src` | `agent-desktop` | Binary CLI `clap 4.6`, command policy, macOS socket command host, batch runner, kết nối adapter qua `build_adapter()` | `[EV-S1-01, EV-S1-02]` |

Kiểm soát kiến trúc ép tự động qua `check-architecture.sh` (`check_architecture.py` tự gieo lỗi giả lập trước khi quét đồ thị dependency và lexer tự viết) và `check-rust-file-size.sh` (giới hạn `<= 400` dòng/`.rs`, cấm comment `//`/`/* */` ngoài doc comment `///`/`//!`, cấm `unwrap`/`expect` ngoài test) `[EV-S1-03]`.

### 1.2 `PlatformAdapter` 4 Subtrait & Cơ chế Nội tại 3 OS Adapter
`PlatformAdapter` hợp thành từ `4` subtrait (`ObservationOps`, `ActionOps`, `InputOps`, `SystemOps`) với blanket impl và mặc định trả `AdapterError::not_supported` cho phần không hỗ trợ `[EV-S1-04]`:
- **macOS (`crates/macos`):** Trong bản `1.0.2`, lệnh không cần tiến trình gọi được forward qua Unix socket sang command host sống `15` phút (`IDLE_TIMEOUT = 900s`, `MAX_REQUEST_BYTES = 1 MiB`) giữ `RetainedRefSession` trong `thread_local!`; khi gặp `PERM_DENIED`, host tự thoát sau phản hồi để lần sau nhận quyền TCC mới `[EV-S1-05]`.
- **Windows (`crates/windows`):** CLI gọi `ensure_owned_process_mta_and_dpi()` bật COM MTA + `PerMonitorAwareV2`, còn FFI dùng `bootstrap_hosted_library()` (`CoIncrementMTAUsage`) an toàn khi host đang ở STA; trước khi inject input, `ensure_target_integrity_allows_input` đọc `TokenIntegrityLevel` để chặn UIPI sớm bằng `PERM_DENIED` (`0x80070005`); `renderer_activation_attempted` tách settle Chromium theo `(pid, process_instance)` và `CLICK_CHAIN` thử `InvokePattern` trước `LegacyIAccessible` `[EV-S1-06]`.
- **Linux (`crates/linux`):** Giao tiếp AT-SPI2 qua `zbus` dùng D-Bus đồng thời trên `GetChildren` vì `Cache.GetItems` **không** được dùng trong bản production (`GTK3`/Chromium báo `UnknownMethod`, `Qt` trả rỗng dù có node); Wayland gửi phím qua `org.gnome.Mutter.RemoteDesktop` và từ chối pointer/window ops qua `physical_pointer_refusal`; khay hệ thống đi qua `org.kde.StatusNotifierWatcher` `[EV-S1-07, EV-S1-04]`.

### 1.3 C-ABI FFI v6 (`crates/ffi`) & Khoảng trống Parity Đã Xác nhận
C-ABI `v6` (`AD_ABI_VERSION_MAJOR = 6`, `ad_init`) chặn lệch phiên bản, bọc mọi entrypoint `extern "C"` trong `trap_panic*` (`catch_unwind`, yêu cầu `profile release-ffi` với `panic = "unwind"` vì `crates/ffi/src/lib.rs` đặt `compile_error!` nếu `abort`) và kiểm soát layout bằng C11 `_Static_assert` trong `agent_desktop.h` `[EV-S1-08]`. Giới hạn tài nguyên khóa cứng `AD_MAX_STRING_BYTES = 1 MiB`, `MAX_FFI_LIST_ITEMS = 100_000`, `MAX_FFI_IMAGE_BYTES = 512 MiB`; `AdAdapter` là thread-safe (`Mutex<HashMap>`) còn `AdNativeHandle` bắt buộc thread-affine trong `thread_local! HANDLES` và `LAST_ERROR` giữ nguyên qua các lần gọi thành công `[EV-S1-09]`.

> **Hai parity gap FFI trọng yếu (`v1.0.2`):** (1) `ad_snapshot` gán cứng `window_id = None`, `skeleton = false`, `root_ref = None` nên chỉ chụp cửa sổ đang focus và mất duyệt cây từng phần; (2) `ad_close_app` và `ad_drag` chỉ trả `AdResult`, bỏ hoàn toàn `OperationReport` (`disposition`, `steps`, `target`) `[EV-S1-10, EV-S4-02]`.

### 1.4 Pipeline Thực thi 5 Chặng Trên 60 Lệnh
CLI công bố `60` lệnh (`56` lệnh vận hành + `4` lệnh held-input `key-down`, `key-up`, `mouse-down`, `mouse-up` luôn fail-closed với `ACTION_NOT_SUPPORTED`) `[EV-S1-11]`:

```mermaid
flowchart TD
    S1["1. Ingress & Preflight: parse 60 lenh, chan bare @eN, check PermissionReport & --agent-id"]
    S2["2. Observation: observe_tree + Chromium backoff (25ms -> 400ms) + RefStore (1 MiB, 128->96)"]
    S3["3. Auto-Wait & Actionability: poll 5000ms (khong giu lease) -> InteractionLease -> strict resolve + 5-point hit-test"]
    S4["4. Dispatch & Verify: headless semantic vs --headed vat ly + settle loop 50ms toi 400ms"]
    S5["5. Output & Recovery: JSON v2.5 (exit 0/1/2), retry='safe' chi khi delivery='not_delivered'"]

    S1 --> S2 --> S3 --> S4 --> S5
```

- **Chặng 1 (Ingress & Preflight):** Lỗi parse CLI trả `INVALID_ARGS` (exit `2`); ref `@eN` không có snapshot ID bị từ chối; chế độ `--multi-agent` ép có `--agent-id`; batch chạy tuần tự không nguyên tử và tự chụp `SignalBaseline` trước `wait --event`; lỗi `Unknown` trên lệnh đọc hoặc `InvalidArgs` nâng lên `not_delivered` (`retry: safe`) `[EV-S1-11, EV-S1-12]`.
- **Chặng 2 (Observation & Ref Lifecycle):** `observe_tree` (`DEFAULT_SNAPSHOT_TIMEOUT_MS = 3_000`) cấp `InteractionLease` tạm thời để `activate_renderer_accessibility` và thử lại theo cấp số nhân `25 ms -> 400 ms`; `--skeleton` kẹp `max_depth <= 3` kèm anchor khoan tiếp, `--compact` gộp wrapper đơn con; hết budget thì full snapshot trả `complete: false, truncated: true` còn `--root` trả `TIMEOUT`; `RefStore` chặn `1 MiB` mỗi `refmap.json` và tỉa `128 -> 96` snapshot `[EV-S1-13, EV-S1-14]`.
- **Chặng 3 (Auto-Wait & Actionability):** Poll `5,000 ms` (`type` cộng `30 ms/char`, `0` lease trong lúc chờ); khi sẵn sàng mới lấy `InteractionLease`, chạy `resolve_element_strict` (`0` ứng viên -> `STALE_REF`, `>= 2` -> `AMBIGUOUS_TARGET`), kiểm `5` điểm `receives_events_check` và cuộn `scroll_ref_into_view` tối đa `1` lần `[EV-S1-15]`.
- **Chặng 4–5 (Dispatch, Settle & DeliverySemantics):** Tách rạch ròi `headless` semantic và `--headed` vật lý; hành động thay đổi state chạy vòng lặp đọc lại `50 ms` tới `400 ms` cho ra `delivered_verified`, `delivered_unverified` (field mật khẩu/thiếu đọc lại) hoặc `ACTION_FAILED` (`post_action_verification`); `disposition.retry` chỉ là `"safe"` khi `delivery == "not_delivered"` và chỉ khi đó mới kèm `RecoveryHint` `[EV-S1-16, EV-S1-17]`.

---

## 2. Ưu điểm, Nhược điểm, Bẫy 3 Hệ điều hành & Biến động 3 Phiên bản

### 2.1 Ưu điểm Đã Kiểm chứng
- **Hiệu quả ngữ cảnh (`zero-vision`):** Dùng cây A11y chuẩn hóa và `--skeleton`/`--root`/`--compact` giúp tác tử tránh tải ảnh màn hình nhiều vòng (`~273 tokens` trên khung Apple Maps, mô phỏng tiết kiệm `~84%` token theo bài viết thứ cấp `Single-source`; lưu ý repo gốc `1.0.2` chưa có benchmark `%` đối chiếu VLM thuần ảnh) `[EV-S2-01, EV-S4-01]`.
- **Tốc độ bản địa & `headless` thực sự:** Thực thi CLI liên kết sẵn `~21 ms` (so với `~146 ms` Node launcher fallback); trên probe GTK4 Linux, `Cache.GetItems` đọc trong `5.96–18.67 ms` median (nhanh gấp `~7x` duyệt song song D-Bus dù adapter production hiện vẫn dùng D-Bus đồng thời để tương thích rộng) `[EV-S2-02, EV-S1-07]`. Thao tác mặc định không cướp chuột/focus và không ghi đè clipboard `[EV-S2-03]`.
- **An toàn giao dịch & kiểm chứng thực nghiệm:** `DeliverySemantics` chống double-click/toggle mù, `InteractionLease` tuần tự hóa đa tác tử `[EV-S2-04]`, và mọi điểm dị biệt OS đều có bằng chứng trong `probes/` và `docs/solutions/`.

### 2.2 Nhược điểm, Điểm nghẽn & Bẫy theo Nền tảng
- **Giao diện không hỗ trợ & Cold-start/Occlusion:** Hoàn toàn mù trên `<canvas>`, WebGL, game, Skia/ImGui (chỉ còn tọa độ `--xy` / screenshot); nội dung DOM web cần `launch --cdp` (bản `1.3.0` cảnh báo cổng `--cdp` mở cho user cục bộ) `[EV-S2-05]`. Khi khởi động nguội, Chromium/Electron Windows lần đầu chỉ trả `13` vs `172` node ổn định (`A1-5`, thiếu `13.2x`, vẫn cần `10–25 s` settle dù có `--force-renderer-accessibility`) `[EV-S2-06]`; Electron bị cửa sổ khác che đè bị đóng băng node qua `8 s` settle + `16 s` giữ theo dõi (`A1-6`) `[EV-S2-07]`; đọc sớm WPF gán vĩnh viễn `HwndWrapper` với `0` node con suốt `30 s` (`A1-7`/`A1-8`) `[EV-S2-08]`; macOS `AXEnhancedUserInterface` chịu debounce `2 s` và có thể trả `kAXErrorNotImplemented` dù đã ghi `[EV-S2-09]`.
- **Windows:** Cửa sổ thu nhỏ có `Window` `Rect.Empty` nhưng con ở `-32000` vẫn báo `IsOffscreen=false` (`A1-2`/`A5-3`) `[EV-S2-10]`; `type`, `right-click`, `double-click`, `triple-click`, `focus` bắt buộc `--headed` (`POLICY_DENIED` nếu headless) `[EV-S2-11]`; File Explorer gán `AutomationId` theo chỉ số hàng khiến `5/29` dòng trỏ nhầm tệp sau refresh nếu thiếu so khớp chữ (`A7-3`) `[EV-S2-12]`; gỡ `7` UIA handler sau chuỗi ẩn/hiện cửa sổ kéo dài `86,184 ms` vs `63.75 ms` nền (`A8-3`) `[EV-S2-12]`; UIPI từ Medium sang High cho đọc UIA nhưng nuốt `SendInput` mà vẫn báo `6 events accepted, lastError = 0` (`A9-2`/`A9-3`), còn Session 0/Server Core/Secure Desktop không hỗ trợ `[EV-S2-13]`. PowerShell splat `@` nuốt `@snapshot_id:eN` và ACL chủ sở hữu `status` báo `PERM_DENIED` khi trộn quyền admin (`A11-2`) `[EV-S3-05]`.
- **Linux:** Wayland (GNOME) từ chối toàn bộ pointer gestures (`ACTION_NOT_SUPPORTED`), không chạy window ops, `cursor-overlay` `rendered: false`, đòi `wl-clipboard`, và `screenshot` bật hộp thoại GNOME Portal (`~25 s` timeout, không nằm trên cây AT-SPI) `[EV-S2-14]`. `AccessibleId` trống `100%` ở GTK3 (`0/89`), GTK4 (`0/572`), Chromium (`0/650`), Gecko (`0/247`), còn Qt 6.11 trùng `5/22` `objectName` ở list/combo `[EV-S2-15]`. AT-SPI ghi lỗi nhưng trả thành công giả ở GTK3 đã hủy/Gecko/read-only; ATK trên Ubuntu 22.04 bị abort ở `Action.GetActions`; GTK4 `set_visibility(False)`/`InputPurpose.PASSWORD`/`Adw.PasswordEntryRow` mang `role 61` thay vì `role 40` nên `GetText` làm **rò mật khẩu plaintext** `[EV-S2-16]`.
- **macOS:** Đòi cấp TCC (`Accessibility`/`Device Control`, `Screen Recording`, `Automation`) theo app terminal gốc (vào qua `tmux`/SSH không suy ra được bundle), command host yêu cầu `TMPDIR` `0700`, Finder `AXConfirm` thành công giả, `AXShowMenu` trả nhầm `kAXErrorCannotComplete`, và `0` hỗ trợ giữ phím/chuột toàn hệ thống `[EV-S2-17]`.
- **Scaling & Rò rỉ PII:** Trần `1 MiB` `RefMap`, giới hạn `128` snapshot/namespace, CLI Windows/Linux phi trạng thái thiếu `RetainedRefSession` nên phần tử giống hệt nhau bị chặn bằng `AMBIGUOUS_TARGET` từ bản `1.1.0` `[EV-S2-18]`. Mọi snapshot JSON, clipboard, screenshot, debug HTML, `session --screenshots` và helper `jev-desktop` (gửi tối đa `60` ký tự value lên `api.typesafe.ai`, ngay cả `--no-values` vẫn lọt PII trong label/tiêu đề/`argv`) đều chứa PII thô `[EV-S2-19]`.

### 2.3 Bảng Đối chiếu 3 Phiên bản (kèm Ghi chú `1.4.0` mới phát hành)
*Ghi chú (`Single-source` — dựa trên changelog/tag chưa chạy binary cục bộ cho `v1.3.1` & `1.4.0`): Ngày `2026-12-02` trên npm/GitHub ghi nhận thêm bản `1.4.0` (`2026-11-29`, envelope `2.7`, foreground gate, effect witness, `wait --surface`, guest VM socket) `[EV-S2-20]`.*

| Tiêu chí | `1.0.2` (Repo cục bộ — `Verified`) | `1.1.0` (Windows CLI cài sẵn — `Verified` trên Win / `Single-source` mục khác) | `v1.3.1` (Public Release Tag `v1.3.1` — `Single-source`) |
|---|---|---|---|
| Ngày & Envelope | `2026-10-30` · Envelope `2.5` | `2026-11-02` · Envelope `2.6` | `2026-11-13` · Envelope `2.6` *(lên `2.7` ở `1.4.0`)* `[EV-S2-20]` |
| C-ABI Major | `6` (đủ `exact` FFI) | `7` (`ad_resolve_element_exact` / `ad_execute_ref_action_exact_with_policy` trả `ACTION_NOT_SUPPORTED`) | `7` (`crates/ffi/include/agent_desktop.h`) `[EV-S2-20]` |
| Số lệnh & Giao thức | `60` lệnh (`56` + `4` held) | `60` lệnh; siết `identity_unproven` / `AMBIGUOUS_TARGET` trên Win/Linux; gỡ macOS command host mặc định | `61` lệnh (`+sandbox`) + `agent-desktop mcp`, `--stdin`, macOS `libproc`, VM session cô lập, `rustix 1.1.6` `[EV-S2-20]` |
| Tính năng OS mới | Baseline 5 surface macOS | Thêm `--surface dock` / `menu-bar-extras`, `--app` nền, `type --interval-ms`, sửa overlay 200% DPI Win | Kế thừa `1.1.0` + `1.2.0` nâng overlay macOS, bảo toàn partial snapshot & `wait` khi timeout `[EV-S2-20]` |

---

## 3. Đo Thực nghiệm Chỉ-đọc trên Windows (`agent-desktop` v1.1.0)

Phép đo thực hiện trên binary `<APPDATA_NPM>\node_modules\agent-desktop\bin\agent-desktop-win32-x64.exe` (`3,701,248` B, `17` benchmark, `warmup=1` + `runs=5`, `mutating_commands_run = 0`) `[EV-S3-01, EV-S3-04]`.

### 3.1 Chi phí Wrapper Khi Gọi `version` (`stdout = 108 B`, `~27 tokens`)

| Cách gọi | Median (ms) | Min–Max (ms) | P95 (ms) | Chênh lệch vs `.exe` trực tiếp | Nguồn |
|---|---:|---:|---:|---|---|
| Gọi trực tiếp `agent-desktop-win32-x64.exe` | **16.57** | `15.30–17.64` | `17.53` | Mốc chuẩn (`0.00`) | `[EV-S3-01]` |
| `cmd.exe /c agent-desktop.cmd` | **34.87** | `33.34–37.02` | `36.98` | `+18.30 ms` (`2.10x`) | `[EV-S3-03]` |
| `node bin/agent-desktop` (Node launcher `5,041 B`) | **74.63** | `71.51–76.32` | `76.01` | `+58.06 ms` (`4.50x`) | `[EV-S3-03, EV-S3-04]` |
| `powershell.exe -NoProfile -File agent-desktop.ps1` | **138.56** | `137.20–141.95` | `141.54` | `+121.99 ms` (`8.36x`) | `[EV-S3-02]` |
| `powershell.exe -NoProfile -Command "agent-desktop ..."` | **150.46** | `147.61–153.43` | `153.18` | `+133.89 ms` (`9.08x`) | `[EV-S3-02]` |

Cả `.ps1` lẫn `.cmd` đều gọi thẳng `.exe` mà không qua Node, nên độ trễ `+122–134 ms` đến thuần túy từ khởi động CLR PowerShell (`~8.4x–9.1x` thời gian chạy thực của binary) `[EV-S3-02, EV-S3-04]`.

### 3.2 Hai Tầng Độ trễ & Hiện tượng Môi trường Sandbox / ACL
- **Tầng Non-UIA (`15.69–18.00 ms`):** `skills get desktop` đạt **`15.69 ms`** (`7,385 B` / `1,847 est. tokens`, zero-I/O) `[EV-S3-12]`; `list-displays` **`16.32 ms`** (liệt kê đủ `3` màn hình `1920x1080` tại `x=0, 1920, 3840`, `405 B`) `[EV-S3-08]`; `list-windows` **`17.81 ms`** và `list-apps` **`18.00 ms`** `[EV-S3-09]`.
- **Tầng Khởi tạo UIA (`45.53–48.32 ms`):** `status` (cô lập `AGENT_DESKTOP_HOME`: `45.53 ms`, `499 B`, trả `9` surface Windows; mặc định: `46.06 ms`, `PERM_DENIED`) `[EV-S3-05, EV-S3-06]`, `permissions` (`48.11 ms`, `accessibility: granted`) `[EV-S3-07]`, `snapshot` (`-i`, `--compact`, `--skeleton`, `--max-depth 2`, `--surface taskbar`: `45.64–48.32 ms`) `[EV-S3-10, EV-S3-11]`. Chênh lệch **`~29–30 ms`** giữa hai tầng là chi phí cố định khởi tạo adapter/COM UIA mỗi lần gọi CLI `[EV-S3-12]`.
- **Hai biên môi trường thực đo:** (1) Do shell chạy trên desktop cô lập `WinSta0\exebox-<REDACTED_ID>`, `ctypes EnumWindows` trả `0` (`hwnd_count = 0`) nên mọi lệnh phụ thuộc `EnumWindows` thất bại an toàn bằng `INTERNAL` (`list-apps`, `list-windows`, `snapshot`) hoặc `WINDOW_NOT_FOUND` (`taskbar`) / `INVALID_ARGS` (`desktop`, liệt kê `9` surface hợp lệ) mà không rò cửa sổ cross-desktop `[EV-S3-09..11]`; (2) `status` mặc định trả `PERM_DENIED` vì `<HOME>\.agent-desktop\latest_snapshot_id` mang owner `BUILTIN\Administrators` dưới token Medium IL và khắc phục ngay khi đặt `AGENT_DESKTOP_HOME=<TEMP>` `[EV-S3-05, EV-S3-06]`.

---

## 4. So sánh 4 Nhóm Computer Use (8 Trục) & Tích hợp `TDQ-Workflow v2.2.0`

### 4.1 Ma trận 8 Trục × 4 Nhóm Công cụ (Điều kiện đo gắn kèm từng chỉ số)

| Trục | `agent-desktop` (Baseline) | Nhóm A: OS A11y / Desktop MCP & CLI (`Windows-MCP`, `terminator`, `Peekaboo`, `Macuse`, `macos-ui-automation-mcp`, `DesktopCommanderMCP`, `nut.js`, `PyAutoGUI`) | Nhóm B: Vision GUI Agents (`Anthropic computer-use`, `OpenAI CUA`, `ByteDance UI-TARS 1.5/2.0`) | Nhóm C: Hybrid A11y + Vision (`OmniParser v2` + `UFO2`) | Nhóm D: Browser-Boundary (`Playwright MCP`, `chrome-devtools-mcp`, `browser-use`, `agent-browser`) |
|---|---|---|---|---|---|
| **1. Grounding** | Pure OS A11y (`AX`/`UIA`/`AT-SPI2`) -> `@snapshot_id:eN` (`[EV-S1-05..07]`) | Pure A11y (`terminator`), Hybrid nhẹ (`Windows-MCP`, `Peekaboo`), Pixel (`PyAutoGUI`, `nut.js`), Dev-env (`DesktopCommanderMCP`, không GUI) `[EV-S4-04..08]` | Pure pixel screenshot -> tọa độ `(x,y)` (`zoom` ở Anthropic; `UI-TARS-2` ghép terminal/FS) `[EV-S4-09..11]` | `UFO2` ưu tiên Windows UIA, fallback sang `OmniParser v2` (YOLOv9-E bbox + caption) `[EV-S4-12]` | Browser DOM/CDP/A11y refs (`agent-browser` `-i @eN`; `chrome-devtools-mcp` `take_snapshot`) `[EV-S4-13]` |
| **2. Tốc độ & Độ trễ** | CLI `~21 ms` (`16.57 ms` Win `version`, `45.5–48.3 ms` UIA floor) `[EV-S2-02, EV-S3-01, EV-S3-12]` | `terminator` tốc độ UIA; `Windows-MCP` `0.2–0.5s` (`0.7–2.5s+` tải cao, `Single-source`) `[EV-S4-04, EV-S4-05]` | `1–5s+` VLM round-trip mỗi bước (OSWorld trần `100 steps`) `[EV-S4-09, EV-S4-11]` | `OmniParser v2` `0.6s/frame` (A100) / `0.8s` (RTX 4090) + LLM; `UFO2` giảm vòng nhờ speculative multi-action (`Single-source`) `[EV-S4-12]` | CDP cấp ms; `agent-browser` giữ daemon tránh cold start `[EV-S4-13]` |
| **3. Token & Schema** | `0` MCP schema bloat; `~273 tok` vùng; mô phỏng `-84%` (`31K` vs `198K`, `Single-source`; repo `1.0.2` chưa có benchmark `%` VLM đối chiếu) `[EV-S4-01]` | MCP tools tốn schema cố định (`Windows-MCP` `~250–1,200` tok/step); `PyAutoGUI`/`nut.js` `0` tok nếu hardcode (`Single-source`) `[EV-S4-04, EV-S4-08]` | Cao nhất: Anthropic `466–499` prompt + `735`/tool + `1,036`–`1,196` tok/ảnh (`$3/$15` Sonnet, `$5/$25` Opus); `UI-TARS` self-host GPU (`Single-source`) `[EV-S4-09..11]` | Gọn hơn pure pixel; `UFO2` cắt tới `51.5%` chi phí inference/token (`Single-source`) `[EV-S4-12]` | `Playwright MCP`/`chrome-devtools-mcp` tốn `13.7K–17K` initial schema; `agent-browser` `~200–400 tok` (`-82%` đến `-93%`, `Single-source`) `[EV-S4-13]` |
| **4. Headless vs Focus** | `headless` mặc định; `--headed` mới chiếm chuột/focus `[EV-S2-03]` | `terminator` background; `Peekaboo` chụp không cướp focus nhưng inject input; `Windows-MCP`/`PyAutoGUI`/`nut.js` cướp focus `[EV-S4-04..08]` | Cướp chuột/focus -> sản xuất buộc chạy trong VM/Docker/Xvfb `[EV-S4-09, EV-S4-10]` | `UFO2` ưu tiên UIA nền, chỉ GUI khi fallback `[EV-S4-12]` | `headless` cô lập theo tab/profile browser `[EV-S4-13]` |
| **5. `<canvas>` / Game** | Mù `100%` (trả cây rỗng) `[EV-S2-05, EV-S4-03]` | `Peekaboo` / `nut.js` / `PyAutoGUI` nhìn pixel; `terminator` mù `[EV-S4-05..08]` | Toàn diện (`UI-TARS-2` `47.5%`, Sonnet 4.5 `61.4%`, Claude 4.6/Opus `66%–72.7%` `Single-source`; OpenAI CUA `38.1%` đầu `Single-source` -> `72.6–74.2%` 2026 `Unverified`) `[EV-S4-09..11]` | `OmniParser v2` + GPT-4o đạt `39.6` trên ScreenSpot Pro (`Single-source`) `[EV-S4-12]` | Yếu bên trong `<canvas>`; mù `100%` ngoài trình duyệt `[EV-S4-13]` |
| **6. Độ phủ OS** | Win + macOS + Linux X11 (Wayland hạn chế) `[EV-S2-14, EV-S4-01]` | Đa số đơn OS: `Windows-MCP`/`terminator` (Win), `Peekaboo`/`Macuse`/`macos-ui-automation-mcp` (macOS); `nut.js`/`PyAutoGUI` (3 OS) `[EV-S4-04..08]` | Độc lập OS qua framebuffer/VM `[EV-S4-09..11]` | `OmniParser v2` đa OS; `UFO2` chỉ hỗ trợ Windows `[EV-S4-12]` | Đa OS nhưng chỉ trong trình duyệt `[EV-S4-13]` |
| **7. Stale-Ref & Xác định** | Rất cao: `@snapshot_id:eN`, lease, `5`-point occlusion, `DeliverySemantics` `[EV-S1-15..17]` | `terminator` cao; `Windows-MCP` trung bình; `PyAutoGUI`/`nut.js` dễ lệch DPI `[EV-S4-05, EV-S4-08]` | Xác suất pixel; không có `STALE_REF` `[EV-S4-09, EV-S4-10]` | Neo UIA trước khi fallback bbox giảm trượt `[EV-S4-12]` | Rất cao qua DOM/CDP/Playwright refs `[EV-S4-13]` |
| **8. Bảo mật & PII** | Tôn trọng UIPI/system block; nhưng snapshot/screenshot/`jev-desktop` lộ PII thô `[EV-S2-13, EV-S2-19]` | `Windows-MCP` chạm trần UIPI/UAC; `Peekaboo` đòi `Screen Recording + AX`; `PyAutoGUI` 0 guardrail `[EV-S4-04, EV-S4-06]` | Rò màn hình lên cloud VLM nếu không cô lập VM `[EV-S4-09, EV-S4-10]` | Tùy model (local giảm lộ ảnh); `UFO2` chịu UIPI `[EV-S4-12]` | Tách ly theo browser profile (`ChromeDevProfile`), không chạm app ngoài `[EV-S4-13, EV-S4-16]` |

### 4.2 Hơn gì · Thua gì · Chọn công cụ nào
- **So với Nhóm A:** `agent-desktop` thắng ở chuẩn hóa `3` OS trong `1` CLI (`0` schema bloat MCP) và kỷ luật `InteractionLease`/`DeliverySemantics`; thua `terminator` về persistent UIA selector trên bài toán thuần Windows và thua `Peekaboo` về hybrid vision trên macOS 15+. **Chọn `agent-desktop`** cho app native đa OS; **`terminator`** cho hệ ERP/WPF thuần Windows; **`Peekaboo`** cho macOS 15+ nhiều icon thiếu AX; **`DesktopCommanderMCP`** chỉ cho shell/FS `[EV-S4-04..08]`.
- **So với Nhóm B & Nhóm C:** `agent-desktop` thắng áp đảo về chi phí (`-84%` token mô phỏng `Single-source` — repo `1.0.2` chưa có benchmark `%` đối chiếu VLM) và tốc độ (`~21–48 ms` vs `1–5s+`/bước, không cần GPU `RTX 4090`/`A100`), nhưng thua `100%` ở `<canvas>`/game/VNC và không có suy luận thị giác khi thiếu `accname`. **Chọn Nhóm B** (`Anthropic computer-use`, `OpenAI CUA`, hoặc `UI-TARS-2` self-hosted) khi chạy trong VM cô lập trên UI tự vẽ; lấy mô hình **`UFO2`** (A11y-first + Vision fallback có chọn lọc) cho bài toán Windows hỗn hợp `[EV-S4-09..12]`.
- **So với Nhóm D:** `agent-desktop` xử lý được OS file dialog, system tray, Electron chưa mở CDP và luồng chéo app; nhưng thua toàn diện *bên trong* trình duyệt về DOM/console/network và chịu cold-start/debounce của renderer A11y. **Chọn `chrome-devtools-mcp`** hoặc **`agent-browser`** (`-82%` đến `-93%` token) cho mọi bài kiểm web/HTML `[EV-S4-13]`.

### 4.3 Chấm điểm 3 Phương án Tích hợp & Kiến trúc 3 Tầng trên `TDQ-Workflow v2.2.0`
Bất biến hiện tại của `TDQ-Workflow v2.2.0`: `AGENTS.md = 2,463 B` (`<= 2,500 B`, chỉ dư `37 B`), tổng always-on `= 3,538 B` (`<= 5,000 B`), `5` plugin skills, `tdq-dispatch` nặng `3.17–4.15 MB` (`7` crate, `panic = "abort"`), `3` MCP servers qua Caveman shrink + `~/.tdq/mcp-policy.json`, và chuẩn `0` PII lọt transcript (`redact_ccr_secrets` + `mask_home_paths`) `[EV-S4-14..16]`.

| Tiêu chí (Trọng số) | Option 1: Progressive Skill + Local CLI (`skill_inventory` + `tdq` PII guard) | Option 2: Nhúng C-ABI FFI vào `tdq-dispatch` | Option 3: Dedicated MCP Wrapper (`tdq_mcp_launcher.mjs`) |
|---|---|---|---|
| **Always-on Budget (`25%`)** | **5/5** (`0 B` vào `AGENTS.md`, `0` MCP bloat) `[EV-S4-14]` | **4/5** (`0 B` `AGENTS.md`, thêm tài liệu CLI) | **2/5** (bọc `60` lệnh bơm hàng nghìn tok `tools/list`) `[EV-S4-13]` |
| **Build & Đa OS (`20%`)** | **5/5** (dùng binary cài sẵn, `0` đụng `Cargo.toml`) `[EV-S4-15]` | **1/5** (đụng `panic=unwind` vs `abort`, phình tới `15 MB`, Obj-C/WinRT/D-Bus) `[EV-S1-01, EV-S4-02]` | **2/5** (`agent-desktop` không có MCP trong `v1.0.2`/`1.1.0`, phải tự bảo trì lớp dịch; dù `v1.2+` mới thêm `mcp`) `[EV-S2-20]` |
| **Tính năng & Tin cậy (`25%`)** | **5/5** (đủ `60` lệnh, `--skeleton`, `--root`, `DeliverySemantics`) `[EV-S1-13]` | **2/5** (mất `window_id`/`--skeleton`/`--root` ở `ad_snapshot` và mất `OperationReport`) `[EV-S1-10]` | **4/5** (thêm 1 hop JSON-RPC qua stdio) |
| **Bảo mật & Chống PII (`20%`)** | **5/5** (`--shell-guard` / Group C chặn `session --screenshots`, `jev-desktop`, `clipboard read`; đẩy payload > `32 KB` qua `tdq ccr`) `[EV-S4-16]` | **4/5** (phải tự viết lại bộ lọc trong Rust) | **3/5** (dù có `mcp-policy`, snapshot thô vẫn vào chat history) `[EV-S4-16]` |
| **Khả năng khám phá (`10%`)** | **4/5** (`tdq skill --match` + rule `model_decision`) `[EV-S4-14]` | **3/5** (ẩn trong subcommand `tdq`) | **5/5** (lộ diện tự động như MCP tool) |
| **Tổng điểm (Weighted)** | **4.90 / 5.00 — CHỌN (TỐI ƯU)** | **2.65 / 5.00 — LOẠI** | **3.00 / 5.00 — DỰ PHÒNG CÓ ĐIỀU KIỆN** |

**Thiết kế 3 tầng tích hợp đề xuất (giữ `0 B` bloat vào `AGENTS.md`):**
1. **Tầng 1 — Web & Archify HTML (`qc.md` hiện hữu):** Luôn dùng `chrome-devtools` MCP (`take_snapshot`, console, network) hoặc `agent-browser` cho HTML/SPA để đọc DOM/mạng sạch và tránh `2 s` debounce AX trên macOS `[EV-S2-09, EV-S4-16]`.
2. **Tầng 2 — Native Desktop & Cross-App OS (`Option 1`):** Bổ sung on-demand skill (ở root `workspace`/`user` hoặc tài liệu tham chiếu dưới trần `3,500` tok) + từ khóa vào `DOMAIN_TRIGGERS` (`skill_inventory.py`) + 1 ánh xạ Group C `tdq desktop` (`passthrough.rs`) gọi trực tiếp `.exe` (tránh `powershell.exe` `+122–134 ms`), ép đặt `AGENT_DESKTOP_HOME` tách quyền, **chặn fail-closed** `session --screenshots`, `jev-desktop`, `clipboard read` không phép, và chuyển output lớn qua `tdq ccr` `[EV-S3-02, EV-S3-05, EV-S4-15, EV-S4-16]`.
3. **Tầng 3 — Visual Regression & Điểm mù `<canvas>` (bài học `Peekaboo` + `UFO2`):** Khi snapshot trả rỗng node, chụp giới hạn cửa sổ qua `tdq_vision_diff.py` (`--ignore-boxes`, `<= 3` vòng) để kiểm sai lệch pixel; chỉ kích hoạt grounding pixel cục bộ (`Peekaboo` macOS 15+, `OmniParser v2` Windows có GPU, hoặc `--headed click` qua User Gate) khi bắt buộc bấm bên trong `<canvas>` `[EV-S4-06, EV-S4-12, EV-S4-16]`.
