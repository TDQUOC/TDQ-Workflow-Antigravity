# Shard 1: Kiến trúc Workspace, Adapter Hệ điều hành, C-ABI FFI v6 và Pipeline Thực thi 5 Giai đoạn

Tài liệu này phân tích và kiểm chứng trực tiếp kiến trúc nội tại của `vercel-labs/agent-desktop` (`v1.0.2`, JSON envelope `v2.5`, repo gốc `<AGENT_DESKTOP_REPO>`, 100% read-only). Mọi chi tiết kỹ thuật, hằng số, kiểu dữ liệu và luồng thực thi đều được đối chiếu trực tiếp từ mã nguồn Rust, cấu hình Cargo/cbindgen và script kiểm tra kiến trúc.

---

## 1. Kiến trúc Workspace & Nguyên tắc Đảo ngược Phụ thuộc

### 1.1 Sáu thành viên Workspace và Vai trò

`agent-desktop` là một Cargo workspace sử dụng Rust edition `2024`, MSRV `1.89`, giấy phép `Apache-2.0`, phiên bản `1.0.2` (`Cargo.toml:1-10`). Thành viên mặc định (`default-members`) gồm 5 crate, còn `crates/ffi` được build riêng theo profile phù hợp (`Cargo.toml:2-3`):

| Thành viên (`Cargo.toml:2`) | Tên Package | Vai trò & Phụ thuộc chính | Nguồn kiểm chứng |
|---|---|---|---|
| `crates/core` | `agent-desktop-core` | Mô hình domain phi nền tảng, trait `PlatformAdapter` + 4 subtrait, locator/actionability/ref allocation/session/trace/wait, và 60 command handlers. Chỉ phụ thuộc 8 crate thuần: `serde`, `serde_json`, `thiserror`, `tracing`, `rustc-hash`, `base64`, `libc`, `smallvec`. | `crates/core/Cargo.toml:1-19`, `crates/core/src/lib.rs:3-21` |
| `crates/macos` | `agent-desktop-macos` | Adapter macOS (`MacOSAdapter`) dùng `accessibility-sys` (`0.2.0`), `core-foundation` (`0.10.1`), `core-foundation-sys` (`0.8.7`), `core-graphics` (`0.25.0`), cầu nối Objective-C (`build.rs`) và helper binary `agent-desktop-macos-helper`. | `crates/macos/Cargo.toml:1-40`, `crates/macos/build.rs:4-13` |
| `crates/windows` | `agent-desktop-windows` | Adapter Windows (`WindowsAdapter`) dùng `uiautomation` (`0.25`), `windows` (`0.62.2` WinRT/WGC/D3D11/UIA), `windows-sys` (`0.61` Win32/SendInput/HiDPI/Security), `png` (`0.18.1`). Không có helper binary riêng. | `crates/windows/Cargo.toml:1-64` |
| `crates/linux` | `agent-desktop-linux` | Adapter Linux (`LinuxAdapter`) dùng `zbus` (`5.19.0`), `x11rb` (`0.14.0` với `composite`, `damage`, `randr`, `res`, `shape`, `xkb`, `xtest`), `rustix` (`1.1.5`), `async-io` (`2.6.0`), `futures-lite` (`2.6.1`), `png` (`0.18.1`) và helper binary `agent-desktop-linux-clipboard-owner`. | `crates/linux/Cargo.toml:1-29` |
| `crates/ffi` | `agent-desktop-ffi` | Thư viện `cdylib` + `rlib` xuất C-ABI v6 (`libagent_desktop_ffi.{dylib,so,dll}`) và header C `crates/ffi/include/agent_desktop.h`. Kết nối core với OS adapter theo `#[cfg(target_os)]` (hoặc `stub-adapter`). | `crates/ffi/Cargo.toml:1-42`, `crates/ffi/src/adapter.rs:102-128` |
| `src` | `agent-desktop` | Binary CLI chính (`clap` `4.6`), command policy, macOS command host, batch runner, visual debug HTML capture và dispatcher. Kết nối core với OS adapter theo `#[cfg(target_os)]` trong `build_adapter()`. | `src/Cargo.toml:1-64`, `src/main.rs:358-377` |

### 1.2 Các Build Profiles

Cấu hình profile trong `Cargo.toml:45-68` giải quyết đồng thời hai yêu cầu đối nghịch giữa binary CLI (tối ưu kích thước) và thư viện C-ABI FFI (an toàn unwind qua ranh giới FFI):

- **`release` (`Cargo.toml:45-56`):** `opt-level = "z"`, `lto = true`, `codegen-units = 1`, `strip = true`, `panic = "abort"`. CI áp trần dung lượng binary CLI release tối đa **15 MB** (`AGENTS.md:22, 249`). Hai crate nóng về traversal và serialization được override lên `opt-level = 3`: `agent-desktop-core` (`Cargo.toml:52-53`) và `agent-desktop-macos` (`Cargo.toml:55-56`).
- **`ci` (`Cargo.toml:58-64`):** Kế thừa `release` nhưng giảm `opt-level = 1`, `lto = false`, `codegen-units = 16`, `strip = false`, `debug = 1` để rút ngắn thời gian build kiểm thử CI.
- **`release-ffi` (`Cargo.toml:66-68`):** Kế thừa `release` nhưng override `panic = "unwind"`. Bắt buộc phải dùng profile này khi build `agent-desktop-ffi`, vì `crates/ffi/src/lib.rs:35-38` đặt compile-time guard `#[cfg(panic = "abort")] compile_error!(...)` để đảm bảo `catch_unwind` trong `trap_panic*` hoạt động đúng.

### 1.3 Quy tắc Đảo ngược Phụ thuộc & Cổng Kiểm soát Kiến trúc

Hệ thống ép buộc kiến trúc phân lớp nghiêm ngặt ở cả mức biên dịch và script kiểm tra tĩnh:

1. **Cách ly tuyệt đối của Core (`AGENTS.md:101-114`, `scripts/check_architecture.py:22-84`):**
   - `agent-desktop-core` không bao giờ import bất kỳ platform crate nào, và ba platform crate không bao giờ import lẫn nhau.
   - Chỉ duy nhất hai crate thuộc `WIRING_PACKAGES` (`agent-desktop` và `agent-desktop-ffi`) được phép kết nối core với platform crate thông qua `[target.'cfg(target_os = ...)'.dependencies]` (`src/Cargo.toml:18-26`, `crates/ffi/Cargo.toml:22-30`) và hàm `build_adapter()` (`src/main.rs:358-377`, `crates/ffi/src/adapter.rs:108-128`).
   - `scripts/check-architecture.sh` gọi `scripts/check_architecture.py` (chạy bằng `cargo metadata --no-deps --offline` + lexer tự viết), tự **gieo lỗi giả lập (self-test plant violation)** cho mọi quy tắc trước khi quét repo (`scripts/check-architecture.sh:6-8`, `AGENTS.md:148-154`) nhằm tránh trường hợp rule hỏng mà vẫn pass ngầm.
   - Các kiểm tra bắt buộc của `check_architecture.py`: danh sách 8 dependency cho phép của core (`CORE_DEPENDENCIES`), 19 domain folder của core (`CORE_DOMAINS`), 5 layer folder của mỗi platform crate (`tree`, `actions`, `input`, `system`, `notifications` + optional `bin`), vị trí đặt trait impl (`CAPABILITY_HOMES`), và `CORE_OS_ALLOWLIST` cho mã `#[cfg]` trong core.
2. **Chất lượng mã nguồn (`scripts/check-rust-file-size.sh`, `crates/core/src/lib.rs:1`, `src/main.rs:1`):**
   - Giới hạn tối đa **400 dòng** cho mỗi file `.rs` viết tay (`limit=400`, miễn trừ file có `@generated` trong 5 dòng đầu; `scripts/check-rust-file-size.sh:18-45`).
   - **Cấm hoàn toàn inline `//` comment và `/* */` block comment** (`scripts/check_rust_comments.py`, được tự kiểm tra fixture bằng `scripts/check_rust_comments_test.py` trước khi quét; `scripts/check-rust-file-size.sh:151-180`); chỉ cho phép doc comment `///` và `//!`.
   - Cấm `unwrap()` và `expect()` ngoài test bằng `#![cfg_attr(not(test), deny(clippy::unwrap_used, clippy::expect_used))]` ở root của `core`, `ffi` và `src` (`crates/core/src/lib.rs:1`, `crates/ffi/src/lib.rs:1`, `src/main.rs:1`), đồng thời cấm `dbg!` và `unused_must_use` ở mức workspace (`Cargo.toml:28, 32`).
   - Giới hạn thiết kế (`AGENTS.md:172-173`): tối đa 7 fields/struct, 5 params/function, chỉ `lib.rs` được `pub use` ra ngoài, module nội bộ dùng `pub(crate)`.

### 1.4 Trait `PlatformAdapter` và 4 Subtraits

Trong `crates/core/src/adapter/mod.rs:32-34`, `PlatformAdapter` là một supertrait kết hợp 4 subtrait với blanket implementation:

```rust
pub trait PlatformAdapter: ObservationOps + ActionOps + InputOps + SystemOps {}
impl<T: ObservationOps + ActionOps + InputOps + SystemOps> PlatformAdapter for T {}
```

Mọi phương thức trên cả 4 subtrait (ngoại trừ một số query/hook có giá trị mặc định trung tính như `is_nonspatial_target -> false`, `permission_report -> PermissionState::Unknown`, `physical_pointer_refusal -> None`, `keyboard_needs_window_activation -> true`) đều có cài đặt mặc định trả về `Err(AdapterError::not_supported("<method_name>"))`:

- **`ObservationOps` (`crates/core/src/adapter/observation.rs:30-289`):** `observe_tree`, `list_windows`, `list_apps`, `get_tree`, `resolve_element_strict`, `resolve_locator_anchor`, `list_surfaces`, `resolve_shell_surface`, `get_live_value`, `get_text_selection`, `get_live_state`, `get_live_actions`, `get_live_element`, `get_element_bounds`, `get_insertion_caret`, `get_focused_insertion_caret`, `observe_pointer`, `hit_test`, `confirm_pointer_receiver`.
- **`ActionOps` (`crates/core/src/adapter/actions.rs:6-38`):** `execute_action`, `scroll_into_view`, `scroll_ref_into_view` (mặc định gọi `scroll_into_view` rồi trả `Ok(None)` buộc core resolve lại từ đầu).
- **`InputOps` (`crates/core/src/adapter/input.rs:9-76`):** `physical_pointer_refusal`, `keyboard_needs_window_activation`, `mouse_event`, `key_event`, `drag`, `clear_clipboard`, `get_clipboard_content`, `set_clipboard_content`.
- **`SystemOps` (`crates/core/src/adapter/system.rs:10-364`):** `update_cursor_overlay`, `run_cursor_overlay_child`, `acquire_interaction_lease`, `permission_report`, `activate_renderer_accessibility`, `request_permissions`, `start_permission_guide`, `focus_window`, `launch_app`, `process_owns_tcp_listener`, `process_state`, `supported_surfaces`, `subscribe_wait`, `open_system_surface`, `open_session`, `capture_signal_baseline`, `close_app`, `is_protected_process`, `is_blocked_combo`, `screenshot`, `screenshot_window_frame`, `list_displays`, `focused_window`, `press_key_for_app`, `press_key_for_window`, `wait_for_menu`, `window_op`, `resolve_window_strict`, `check_notification_support`, `list_notifications`, `dismiss_notification`, `dismiss_all_notifications`, `notification_action`.

---

## 2. Cơ chế Nội tại của Ba OS Adapter

### 2.1 Adapter macOS (`crates/macos`)

- **Native API & Bridges:** Dùng `accessibility-sys` (`AXUIElementCreateApplication`, `AXUIElementCreateSystemWide`, `AXUIElementCopyMultipleAttributeValues`, `AXUIElementPerformAction`, `AXUIElementSetAttributeValue`), `core-foundation` (`CFRetain`/`CFRelease`/`CFHash`), `core-graphics` (`CGEventPost`), cùng các file Objective-C biên dịch qua `xcrun clang -fobjc-arc` trong `crates/macos/build.rs:4-60` (`appkit_bridge.m`, `launch_bridge.m`, `screen_bridge.m`, `cursor_overlay_*_bridge.m`, `permission_guide_bridge.m`).
- **Helper Binary:** `agent-desktop-macos-helper` (`crates/macos/Cargo.toml:29-31`, `crates/macos/src/bin/agent-desktop-macos-helper.rs:1-3`) gọi `agent_desktop_macos::clipboard_helper_from_env()` để xử lý pasteboard tách biệt.
- **Command Host 15 phút & `RetainedRefSession`:**
  - Trên macOS, `src/main.rs:134-144` kiểm tra `!cmd.needs_caller_process()` để forward argv + session + `cwd` qua Unix socket tới background command host (`src/command_host/mod.rs:10, 49-101`, `IDLE_TIMEOUT = 900s`, `MAX_REQUEST_BYTES = 1 MiB`, `IO_TIMEOUT = 5s`).
  - Host khởi tạo `RetainedRefSession::start()` (`crates/macos/src/tree/resolve/retained.rs:18-62`) gắn `RetainedStore` vào `thread_local!` trên main thread của host với format token `"{pid}:{process}:{generation}"`. Nhờ giữ `AXUIElement` sống trong bộ nhớ giữa các lệnh CLI rời rạc, các hàng tái sử dụng con trỏ không bị aliasing. Khi phát hiện `PERM_DENIED` hoặc `accessibility.state == "denied"`, host đánh dấu `reported_missing_permission` để tự thoát sau khi trả lời (`src/command_host/mod.rs:75-83, 106-116`), giúp lần gọi tiếp theo spawn host mới nhận quyền TCC vừa được cấp.

### 2.2 Adapter Windows (`crates/windows`)

- **COM MTA & HiDPI Bootstrap:**
  - CLI gọi `ensure_owned_process_mta_and_dpi()` (`src/main.rs:265`, `crates/windows/src/system/runtime/com_runtime.rs:43-49`) khởi tạo COM MTA (`CoInitializeEx`, chấp nhận `RPC_E_CHANGED_MODE` nếu host thread đã vào apartment) và bật `PerMonitorAwareV2`.
  - Thư viện FFI (`cdylib`) không sở hữu thread của caller nên gọi `bootstrap_hosted_library()` (`crates/ffi/src/adapter.rs:117`, `crates/windows/src/system/runtime/com_runtime.rs:58-79`), dùng `CoIncrementMTAUsage` (tác dụng toàn tiến trình, giữ cookie suốt vòng đời process, an toàn kể cả khi host thread đang ở STA) và cài đặt `WindowsPrivateFile`.
- **Kiểm tra UIPI Elevation (`crates/windows/src/input/elevation.rs:37-110`):**
  - Trước khi tiêm input vật lý vào ref đích, `ensure_target_integrity_allows_input` đọc Mandatory Label RID của caller và target qua `GetTokenInformation(..., TokenIntegrityLevel, ...)`. Nếu `target_rid > caller_rid`, adapter từ chối ngay với `ErrorCode::PermDenied`, `platform_detail` là `COM HRESULT 0x80070005 (E_ACCESSDENIED: ...)` và `disposition: not_delivered` (tránh lỗi `SendInput` trả về thành công giả dù bị UIPI nuốt).
- **Activation Chain & Chromium Cache:**
  - `WindowsAdapter` giữ `renderer_activation_attempted: Mutex<HashSet<ProcessIdentity>>` (`crates/windows/src/adapter.rs:22-49`) keyed theo `(pid, process_instance)` để tách biệt trạng thái settle Chromium giữa các process trong batch/FFI.
  - Thực thi semantic dùng engine chuỗi trong `crates/windows/src/actions/chain.rs:109-128`: `CLICK_CHAIN` thử `InvokePattern.Invoke` trước, rồi mới tới `LegacyIAccessible` default action (`continue_after_unverified_delivery: false`), và dừng ngay nếu một bước trước đã có khả năng gây `delivery_occurred` nhằm tránh double-action.

### 2.3 Adapter Linux (`crates/linux`)

- **AT-SPI2 qua `zbus` & X11 qua `x11rb`:**
  - Giao tiếp AT-SPI2 thực hiện trực tiếp qua D-Bus bằng `zbus` `5.19.0` (`org.a11y.atspi.Accessible`, `Component`, `Action`, `Text`, `Value`, `Selection`, `Registry`) với `SharedBus` (`crates/linux/src/adapter.rs:11-24`).
  - *Lưu ý xác minh thực tế:* Tài liệu trinh sát từng nhắc khả năng dùng `Cache.GetItems` cho GTK4, nhưng kiểm chứng trực tiếp trong `crates/linux/src` và `probes/linux/FINDINGS.md:70, 438` cho thấy **`Cache.GetItems` KHÔNG được sử dụng trong code Linux adapter** (GTK3, Chromium và VS Code trả về `org.freedesktop.DBus.Error.UnknownMethod`, còn Qt 6.11 trả về danh sách rỗng dù có node), nên adapter dùng concurrent D-Bus calls trên cây `GetChildren`.
  - X11 sử dụng `x11rb` `0.14.0` với các extension `xtest` (`xtest_sink.rs`), `randr`, `composite`, `damage`, `shape`, `xkb` (`crates/linux/Cargo.toml:19`).
- **Wayland & Hệ thống Tray/Clipboard:**
  - Trên Wayland, tiêm phím (`press`/`type`) đi qua D-Bus `org.gnome.Mutter.RemoteDesktop` và `org.gnome.Mutter.ScreenCast` (`crates/linux/src/input/wayland/remote_desktop.rs:13-70`). Các thao tác con trỏ và quản lý cửa sổ không hỗ trợ trên Wayland bị từ chối rõ ràng qua `physical_pointer_refusal`.
  - Mục khay hệ thống (non-spatial tray targets) định tuyến qua `org.kde.StatusNotifierWatcher` (`/StatusNotifierWatcher`, `crates/linux/src/adapter.rs:34-48`, `crates/linux/src/system/tray/watcher.rs:6-49`).
  - Helper binary `agent-desktop-linux-clipboard-owner` (`crates/linux/Cargo.toml:27-29`, `crates/linux/src/bin/agent-desktop-linux-clipboard-owner.rs:1-3`) giữ quyền sở hữu X11 clipboard selection ngoài vòng đời tiến trình CLI ngắn hạn.

---

## 3. Tầng C-ABI FFI v6 (`crates/ffi`)

### 3.1 Phiên bản ABI, Panic Boundary và C11 Layout Guards

- **`AD_ABI_VERSION_MAJOR = 6` (`crates/ffi/src/abi_version.rs:15-50`):** Xuất hàm `ad_abi_version() -> u32` và `ad_init(expected_major: u32) -> AdResult` (trả `ErrInvalidArgs` nếu lệch version).
- **Panic Trap (`crates/ffi/src/ffi_try.rs:17-81`):** Mọi entrypoint `extern "C"` đều bọc trong `trap_panic` / `trap_panic_ptr` / `trap_panic_const_ptr` / `trap_panic_void` dùng `catch_unwind(AssertUnwindSafe(...))`. Khi có Rust panic, nó không allocate heap mà gán static message `"rust panic in FFI boundary"` vào thread-local `LAST_ERROR` và trả `AD_RESULT_ERR_INTERNAL` (hoặc null pointer).
- **C11 `_Static_assert` (`crates/ffi/cbindgen.toml:54-168`):** Header `crates/ffi/include/agent_desktop.h` sinh tự động bởi `cbindgen` kèm khối `#ifndef AGENT_DESKTOP_ABI_ASSERTS` chứa các `_Static_assert` kiểm tra `sizeof`, `_Alignof == 8`, và `offsetof` cho toàn bộ struct `repr(C)` (`AdDragParams`, `AdAction`, `AdActionStep`, `AdActionResult`, `AdDeliverySemantics`, `AdRefEntry`, `AdExactRefEntry`, `AdExactWindowInfo`, `AdExactSurfaceInfo`, `AdDisplayInfo`, `AdWaitArgs`, `AdNode`, `AdFindQuery`, v.v.).

### 3.2 Giới hạn Bộ nhớ, Thread Safety và Mô hình Lỗi

- **Giới hạn tài nguyên (`crates/ffi/include/agent_desktop.h:66`, `crates/ffi/src/resource.rs:18-97`):**
  - `AD_MAX_STRING_BYTES = 1024 * 1024` (**1 MiB**) cho cả chuỗi vào và chuỗi ra (`validate_output_string`).
  - `MAX_FFI_LIST_ITEMS = 100_000` (`validate_list_len`).
  - `MAX_FFI_IMAGE_BYTES = 512 * 1024 * 1024` (**512 MiB**), kèm giới hạn kích thước ảnh `1..=100_000` px và `scale_factor` hữu hạn trong `(0.0, 16.0]`.
- **Thread-safe `AdAdapter` vs Thread-affine `AdNativeHandle`:**
  - `AdAdapter` lưu trong bảng toàn cục `OnceLock<Mutex<HashMap<usize, Arc<AdAdapter>>>>` (`crates/ffi/src/adapter.rs:16-64`), an toàn khi gọi từ bất kỳ host thread nào; các thao tác đột biến được tuần tự hóa bằng cross-process `InteractionLease`.
  - Ngược lại, `AdNativeHandle` (trả về từ các hàm resolve chính xác) lưu trong `thread_local! static HANDLES: RefCell<HashMap<usize, NativeHandleRecord>>` dùng `Rc<NativeHandle>` (`crates/ffi/src/actions/native_handle.rs:13-94`), **bắt buộc thread-affine**: phải sử dụng và giải phóng bằng `ad_free_handle(adapter, &mut handle)` trên đúng adapter và đúng thread đã tạo ra nó.
- **Mô hình Lỗi `LAST_ERROR` (`crates/ffi/src/error.rs:80-257`):** Dùng `thread_local! static LAST_ERROR` mô phỏng POSIX `errno`. Con trỏ từ `ad_last_error_message()`, `ad_last_error_suggestion()`, `ad_last_error_platform_detail()` giữ nguyên hiệu lực qua mọi lần gọi FFI *thành công* tiếp theo trên cùng thread và chỉ bị ghi đè khi có lần gọi *thất bại* mới. `ErrorCode` (16 mã) và các error variant của `AdResult` giữ song ánh 1-1 (`error_code_to_result`, `crates/ffi/src/error.rs:99-118`).

### 3.3 Khoảng trống Tương đương (FFI Parity Gaps) đã Xác nhận

1. **`ad_snapshot` thiếu `window_id`, `--skeleton`, `--root` (`crates/ffi/src/commands/snapshot.rs:46-50, 98-108`):** Hàm C `ad_snapshot` luôn gán `window_id: None`, `skeleton: false`, `root_ref: None` — chỉ chụp được cửa sổ đang focus của app và chưa hỗ trợ duyệt cây lũy tiến (progressive traversal).
2. **`ad_close_app` và `ad_drag` không trả `OperationReport` (`crates/ffi/src/apps/close.rs:18-44`, `crates/ffi/src/input/drag.rs:15-38`, `docs/json-output.md:111`):** Cả hai hàm chỉ trả về `AdResult` status code và loại bỏ phần `OperationReport` (`disposition`, `steps`, `target`) khi thành công, dù CLI v2.5 đã trả đầy đủ các trường này trong `data`.

---

## 4. Pipeline Thực thi 5 Giai đoạn & 60 Lệnh

CLI (`src/cli/mod.rs:34-169`) định nghĩa đúng **60 subcommands**: **56 lệnh vận hành** và **4 lệnh held-input fail-closed** (`key-down`, `key-up`, `mouse-down`, `mouse-up` — tất cả gọi `input_hold_policy::reject(...)` trả `ACTION_NOT_SUPPORTED` ở chế độ stateless, `crates/core/src/commands/input_hold_policy.rs:3-12`, `key_down.rs:16-18`, `key_up.rs:16-18`, `mouse_down.rs:23-26`, `mouse_up.rs:23-26`).

```mermaid
flowchart TD
    S1["Giai doan 1: Ingress (CLI / Batch / FFI / macOS Host) & Policy Preflight"]
    S1A["Parse & Reject bare @eN -> INVALID_ARGS (exit 2)"]
    S1B["PermissionReport & --multi-agent --agent-id check -> PERM_DENIED / INVALID_ARGS"]
    S2["Giai doan 2: Observation & @snapshot_id:eN Ref Lifecycle"]
    S2A["observe_tree + Chromium backoff (25ms -> 400ms) + RefAlloc / RefStore (1 MiB, 128->96)"]
    S3["Giai doan 3: Auto-Wait (5000ms + 30ms/char) & Actionability"]
    S3A["Poll loop (no lease) -> Acquire InteractionLease -> resolve_element_strict"]
    S3B["5-point hit-test + Occlusion gate -> scroll_ref_into_view (1x recovery)"]
    S4["Giai doan 4: Dispatch (Headless Semantic vs --headed Physical) & Verification"]
    S4A["execute_verified_action: 50ms settle loop up to 400ms"]
    S5["Giai doan 5: JSON v2.5 Envelope & Error Recovery"]
    S5A["ok:true (exit 0) | ok:false (exit 1/2) + disposition.retry == safe -> RecoveryHint"]

    S1 --> S1A --> S1B --> S2 --> S2A --> S3 --> S3A --> S3B --> S4 --> S4A --> S5 --> S5A
```

### Giai đoạn 1: Ingress & Policy Preflight
- **CLI & Exit Code 2 (`src/main.rs:95-118`):** `Cli::try_parse()` phân tích 60 subcommand; lỗi parse phát JSON envelope `INVALID_ARGS` với exit code `2` (`EXIT_INVALID_ARGS = 2`, `src/main.rs:33`).
- **macOS Command Host (`src/main.rs:134-144`):** Các lệnh không yêu cầu caller process được forward qua Unix socket sang host giữ `RetainedRefSession`.
- **Batch Runner (`src/batch/execution.rs:15-169`):** Chạy tuần tự, không nguyên tử (`atomic: false`, `order: "sequential"`, `batch_retries: false`), chia sẻ deadline tổng và tự chụp trước `SignalBaseline` nếu phần tử kế tiếp là `wait --event` (`src/batch/execution.rs:61-95`).
- **Policy Preflight (`src/command_policy/mod.rs:15-139`, `crates/core/src/refs/ref_token.rs:19-60`):**
  - `validate_args` gọi `validate_ref_id` -> `resolve_ref_target`, từ chối mọi ref dạng bare `@eN` với `INVALID_ARGS` (bắt buộc `@<snapshot_id>:e<N>`).
  - Nếu `policy_for(cmd) != PermissionNeed::None`, `main` lấy `PermissionReport`; thiếu quyền Accessibility hoặc Screen Recording bị chặn sớm với `PERM_DENIED` và `disposition: not_delivered`.
  - Khi bật `--multi-agent` trên session cursor overlay, `preflight_context` bắt buộc có `--agent-id` (hoặc `AGENT_DESKTOP_AGENT_ID`) cho mọi lệnh `is_mutating()` dùng Accessibility (`src/command_policy/mod.rs:114-131`).
- **Dispatch (`src/dispatch/mod.rs:32-41`, `src/dispatch/disposition.rs:9-24`):** Bảng `match` tường minh tới `crates/core/src/commands/*::execute()`. Lỗi của lệnh read-only hoặc lỗi `InvalidArgs` có delivery `unknown` được nâng thành `not_delivered` (`retry: "safe"`) qua `settle_unknown_delivery`.

### Giai đoạn 2: Observation & Vòng đời `@snapshot_id:eN`
- **Thu thập cây & Kích hoạt Chromium (`crates/core/src/snapshot/mod.rs:33-50, 297`, `crates/core/src/tree/renderer_accessibility.rs:13-63`):** Định tuyến shell surface (`StartMenu`, `Taskbar`, `SystemTray`, v.v.) qua `resolve_shell_surface` hoặc cửa sổ ứng dụng mục tiêu. Gọi `observe_tree` với `DEFAULT_SNAPSHOT_TIMEOUT_MS = 3_000`. Nếu renderer Chromium/Electron chưa bật accessibility, core lấy `InteractionLease`, gọi `activate_renderer_accessibility`, nhả lease và retry với exponential backoff **`25ms` -> `400ms`** (`retry_delay.saturating_mul(2).min(400ms)`).
- **Các chế độ rút gọn & cắt ngân sách:**
  - `--skeleton` giới hạn `max_depth = min(max_depth, 3)` khi không có `--root` (`crates/core/src/commands/snapshot.rs:35-40`); `plan_skeleton_anchors` cấp ref cho các container bị cắt nhánh nếu chúng có bằng chứng định danh (`name`, `description`, typed `native_id`, hoặc `bounds_hash`) để agent có thể khoan tiếp (`crates/core/src/refs/ref_alloc.rs:191-235`).
  - `--compact` gộp chuỗi node wrapper một con rỗng (`is_collapsible`, `crates/core/src/refs/ref_alloc.rs:95-124`) và lược bỏ bounds.
  - Khi hết budget ở full snapshot: vẫn trả `ok: true` với `"complete": false`, `"truncated": true`, `"nodes_observed"`, và `"subtree_truncated": true` trên các nhánh bị cắt (`commands/snapshot.rs:147-150`, `CONCEPTS.md:33-35`). Ngược lại, `--root <ref>` yêu cầu toàn vẹn cây con (`into_accessibility_tree()`) nên trả lỗi `TIMEOUT` nếu hết ngân sách (`crates/core/src/snapshot/snapshot_ref.rs:35-37, 69`).
- **Cấp phát & Lưu trữ RefMap (`crates/core/src/refs/ref_alloc.rs:61-93`, `crates/core/src/refs/mod.rs:15`, `crates/core/src/refs/refs_store.rs:16-18`, `refs_store_prune.rs:92-119`):**
  - Chỉ node có role trong `INTERACTIVE_ROLES` hoặc có primary action khác bộ ba phổ biến `{SetFocus, RightClick, ScrollTo}` (cùng skeleton anchors) mới được cấp `@e1..@eN` theo thứ tự depth-first, sau đó gắn tiền tố thành `@<snapshot_id>:eN`.
  - `RefStore` khóa ghi và lưu `refmap.json` dưới `~/.agent-desktop[/sessions/<id>]/snapshots/<id>/refmap.json` (có thể đổi bằng `AGENT_DESKTOP_HOME`), giới hạn **1 MiB** (`MAX_REFMAP_BYTES = 1_048_576`), giữ tối đa **128** snapshot mỗi namespace và cắt tỉa về **96** (`PRUNE_LOW_WATER = 96`) theo thứ tự cũ nhất.

### Giai đoạn 3: Auto-Wait, Lease, Strict Resolution & Actionability
- **Auto-Wait (`crates/core/src/ref_action/ref_action_wait.rs:80-126`, `crates/core/src/wait/deadline.rs:8`, `crates/core/src/commands/type_text.rs:10-22`):** Ngân sách mặc định `DEFAULT_OPERATION_TIMEOUT_MS = 5_000 ms`; riêng `type` cộng thêm `30 ms/char` (`TYPING_BUDGET_PER_CHAR_MS = 30`). Với `--timeout-ms 0`, chạy single-shot bỏ qua poll loop. Trong poll loop, hệ thống **không giữ `InteractionLease`**; các lỗi cấu trúc (không hỗ trợ action, policy, không editable) fail-fast ngay không chờ hết budget (`CONCEPTS.md:186`).
- **Lease & `resolve_element_strict` (`crates/core/src/ref_action/mod.rs:60-132`, `crates/core/src/refs/ref_identity.rs:50-159`):** Khi sẵn sàng hành động, core lấy machine-wide `InteractionLease` (trên Unix là `ProcessLeaseGuard` + file lock `/tmp/agent-desktop-<uid>/interaction.lock`, `crates/core/src/session/interaction_lease.rs:108-135`), rồi tái định danh hoàn toàn qua `resolve_element_strict` theo thứ bậc:
  1. Kiểm tra `pid` + `process_instance` generation token (`ref_action/mod.rs:65-72`);
  2. `retained_object` (nếu chạy trong macOS host);
  3. Typed `native_id` (`AxIdentifier`/`AxDOMIdentifier`, `AutomationId`, `accessible-id`/DOM `id`);
  4. `stable_text_match` theo role (loại trừ giá trị mutable của text field);
  5. Positional `path` trước -> bounded broad search -> geometry dương có diện tích duy nhất làm phương sách cuối cùng (`CONCEPTS.md:113-116`).
  Kết quả `0` ứng viên -> `STALE_REF`; `>= 2` ứng viên -> `AMBIGUOUS_TARGET`.
- **Actionability & 5-Point Hit-Test (`crates/core/src/actionability/evaluate.rs:111-194`, `crates/core/src/actionability/receives_events.rs:16-89`, `crates/core/src/ref_action/mod.rs:86-122`):**
  - Kiểm tra `visible`, `stability`, `enabled`, `editable`, `action_supported`, `policy`.
  - Với physical pointer delivery, `receives_events_check` quét tối đa **5 điểm** `(0.5,0.5), (0.25,0.25), (0.75,0.25), (0.25,0.75), (0.75,0.75)` qua `adapter.hit_test` (`ReachesTarget` / `InterceptedBy` / `Unknown` — fail-open khi `Unknown`).
  - Nếu mục tiêu nằm ngoài vùng nhìn thấy/bị che khuất có thể cuộn, core gọi `scroll_ref_into_view` đúng một lần để phục hồi và kiểm tra lại actionability.

### Giai đoạn 4: Dispatch (Headless Semantic vs `--headed` Physical) & Post-Action Verification
- **Phân tách Policy (`CONCEPTS.md:223-236`, `src/ref_action/ref_action_single.rs:18-29`):** Mặc định là **headless** (chỉ dùng semantic A11y APIs, không cướp focus, không di chuyển chuột). Cờ toàn cục `--headed` mở khóa focus cửa sổ chính xác (`focus_entry_window`) và nhập liệu vật lý (`CGEvent` trên macOS, `SendInput` trên Windows, `XTest` / `Mutter RemoteDesktop` trên Linux).
- **Xác minh sau hành động (`crates/core/src/actions/post_action.rs:7-139, 234-262`):** Các action thay đổi trạng thái (`set-value`, `type`, `clear`, `check`, `uncheck`, `toggle`, `expand`, `collapse`) đọc lại `get_live_element` trong vòng lặp settle bước **`50ms` tối đa `400ms`** (hoặc kéo dài theo drain phím vật lý tới `deadline`):
  - Khớp hậu điều kiện -> `delivered_verified`.
  - Trường bảo mật (`secure_field`) bị che giá trị hoặc thiếu bằng chứng đọc lại -> `delivered_unverified`.
  - Mâu thuẫn hậu điều kiện (ví dụ semantic `set-value` không đổi giá trị) -> trả `ACTION_FAILED` kèm `details.kind: "post_action_verification"`, `details.post_state`, và `disposition.retry == "unsafe"` (`delivered_unverified`) để caller không gửi lặp mù quáng.

### Giai đoạn 5: JSON v2.5 Envelope, Recovery & Exit Codes
- **Cấu trúc Envelope (`crates/core/src/response/output.rs:7-55`, `docs/json-output.md:85-112`):**
  - Thành công (**exit `0`**): `{"version":"2.5","ok":true,"command":"...","data":{...}}`. Các lệnh thao tác trả `OperationReport` (`disposition`, `steps` với `mechanism`: `semantic_api` | `physical_synthetic`, `target`, `post_state`) và bỏ hoàn toàn các cờ boolean cũ như `clicked`/`closed`.
  - Lỗi (**exit `1`** cho lỗi thực thi có cấu trúc, **exit `2`** cho `INVALID_ARGS` lúc parse CLI): `{"version":"2.5","ok":false,"command":"...","error":{"code","message","disposition":{"delivery","retry"},"recovery"?,"suggestion"?,"platform_detail"?,"details"?}}`.
- **Quy tắc Retry An toàn (`crates/core/src/actions/delivery_semantics.rs:46-54`, `crates/core/src/response/output.rs:58-96`):**
  - `disposition.retry` là `"safe"` **khi và chỉ khi** `disposition.delivery == "not_delivered"`. Các trạng thái `delivery_uncertain`, `delivered_unverified`, `delivered_verified` đều ánh xạ thành `"unsafe"`.
  - `error.recovery` (`RecoveryHint`) chỉ được gắn vào envelope khi `disposition.retry == "safe"`, cung cấp `strategy` (`refresh_snapshot_then_retry_original`, `request_explicit_policy_then_retry_original`, `inspect_state_then_retry_original`) và `retry_after_ms: 250` cho `Timeout`/`AppUnresponsive`.
