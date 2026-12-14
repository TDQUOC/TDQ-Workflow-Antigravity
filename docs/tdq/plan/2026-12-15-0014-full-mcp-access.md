# PLAN — Full MCP Access Across All Projects (v2.8.1)

Ngày: 2026-12-15 · Spec: ../spec/2026-12-15-0014-full-mcp-access.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Chạy Swarm `Workspace: branch` song song (mô phỏng `tdq bench`: `90.2` phút swarm / `90.0` phút team vs `100.0` phút `main`, tiết kiệm `10.0` phút với `--mac-dinh` và khớp yêu cầu deep swarm) (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia làm ba đợt thực thi để không giẫm chân lên cùng một tệp. Đợt đầu chạy bốn nhánh song song xử lý bộ khởi chạy thông minh, trình quản lý cấu hình trình duyệt, chính sách cấp quyền và máy chủ cầu nối tài liệu. Đợt hai tích hợp vào trình cài đặt và bộ kiểm tra hộp cát, rồi đợt cuối đồng bộ tiện ích, biên dịch nhị phân và chạy toàn bộ bài kiểm thử.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (Swarm dùng `tdq config show --json` `swarm.role_models` + quy tắc user: `gemini-4-hydrogen-xhigh` cho workers/integrator, `gemini-4-carbon-low` cho monitor, `inherit` cho QC/reviewer).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `worker`, `worker_complex`, `integrator` (`w1-*`, `w2-*`) | `gemini-4-hydrogen-xhigh` | `xhigh` | Đổi in-place qua `swarm{action:"model"}` nếu cạn quota |
| `implement / qc` | `monitor` | `gemini-4-carbon-low` | `low` | Theo dõi nhịp hoạt động swarm, không đọc nhiều tệp |
| `qc / report` | `qc_tester`, `redteam_reviewer` | `inherit` | `xhigh` | QC độc lập mức `ultra` + Red-Team reviewer |

## Thiết kế Trước vs Sau
- Đối chiếu trực tiếp bản xem trước kiến trúc của đặc tả đã duyệt.
- Trước: khóa mặc định thư mục tạm, dễ mất cấu hình khi cập nhật và treo khóa khi mở nhiều dự án.
- Sau: dùng hồ sơ quyền cá nhân độc lập, chạy đa cửa sổ mượt mà, cấp quyền hàng loạt và hỗ trợ proxy Windows.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-4` (`docs/kien-truc.md`: parity Rust/Python, 6 bề mặt đồng bộ LF, `<= 50` LOC/fn, `TDQ_LOG=0`, giữ `hooks.json` 3/5 và `schema_version=6`).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `~/.tdq/chrome-devtools.json` schema (`workspace_mode`, `profile_mode`, `extra_args`) | `scripts/tdq_mcp_launcher.mjs` (`T1.1`, `T1.2`) | `scripts/tdq_devtool_mcp.py` (`T1.3`), `scripts/tdq_setup.py` (`T2.1`), `install.py` (`T2.1`) |
| `resolveNpxCliJs(childEnv.PATH)` + `wrapBatchSpawn` `&` guard + `spec.cwd` | `scripts/tdq_mcp_launcher.mjs` (`T1.1`) | `tools/patches/agy_launchers.py` (`T1.2`), `tests/test_agy_launcher_v2.py` |
| Sync profile lock probe + `--isolated` `CONFLICTING_ARGS` guard | `scripts/tdq_mcp_launcher.mjs` (`T1.2`) | `tools/patches/agy_launchers.py` (`T1.2`), `scripts/tdq_devtool_mcp.py` (`T1.3`) |
| `sync_user_chrome_mcp` + `clean_stale_chrome_locks` + `trustedWorkspaces` | `scripts/tdq_devtool_mcp.py` (`T1.3`) | `install.py` (`T2.1`), `tools/install_agy_plugin.py` (`T2.1`), `scripts/tdq_setup.py` (`T2.1`) |
| `approve --server a,b --json` (`server`, `servers`, `added_servers`) + 4 tier tables | `hooks/rust/tdq-dispatch/src/cli/scanners.rs` + `scripts/mcp_policy.py` (`T1.4`, `T1.5`) | `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{v2_policy.rs,mcp_policy.rs}`, `scripts/defaults/mcp-policy.default.json` |
| `serve --prefix` + Windows Tailscale `401` proxy hint | `scripts/tdq_doc_server.py` + `doc_cmd.rs` (`T1.6`) | `scripts/tdq_setup.py` (`T2.1`), `tests/test_tdq_doc_server.py` |

## P1 — Nền tảng Launcher, DevTools Manager, MCP Policy & Doc Proxy (Đợt 1 song song 4 nhánh)

- [x] **T1.1** (e12m) Bộ đọc cấu hình động `~/.tdq/chrome-devtools.json`, quét ổ đĩa Windows/POSIX, `childEnv.PATH` Windows Node lookup, `spec.cwd` và bỏ qua `&` khi chạy `npx-cli.js` — Test: `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py tests/test_install_caveman.py -q`
  - Req: `§1c#M1, §1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` chặn `&` trong `wrapBatchSpawn` (`.cmd`/`.bat`), không inject khi `TDQ_CHROME_DEVTOOLS_CONFIG=0` hoặc target không phải `chrome-devtools-mcp`
  - Chạm: `scripts/tdq_mcp_launcher.mjs`, `tests/test_agy_launcher_v2.py`
  - Cần: Không
  - Giao tiếp: Consumes: `~/.tdq/chrome-devtools.json`, `env`, `forwardedArgs` | Produces: `buildSpawnSpec`, `resolveAvailableDrives`, `injectChromeDevtoolsConfig` (`spec.cwd` gắn vào `runCavemanProxy` và `runDirectProxy`)
  - Neo & Công cụ: Edit `scripts/tdq_mcp_launcher.mjs` tại `buildUserBinDirs` (L101), `resolveNpxCliJs` (L334), `buildNpxSpawnSpec` (L374), `runCavemanProxy` (L774), `main` (L825)
  - Trước → Sau: `process.env` & check `&` trước `npx-cli.js` → dùng `childEnv.PATH`, thêm NVM/fnm/scoop/Volta/ProgramFiles/npm, `cwd: spec.cwd`, auto `--workspace=` + flags trước rẽ nhánh Caveman
  - Tiêu chí chấp nhận (EARS): KHI chạy `buildSpawnSpec("npx", ["--workspace=E:/Web, MCP & Tự động hóa"], "win32")` có `npx-cli.js`, HỆ THỐNG PHẢI trả `shell=false` không lỗi; nhánh `.cmd` vẫn reject `&`; hỗ trợ đủ `all_drives`, `safe_drives_plus_cwd`, `scoped`, `cwd`
  - Logic cốt lõi: 1) Tách helper `<= 50` LOC: `loadChromeDevtoolsConfig`, `resolveAvailableDrives`, `injectChromeDevtoolsArgs`; 2) Inject trước Caveman/Direct; 3) Truyền `childEnv` vào `buildNpxSpawnSpec`
  - Ca góc hiểm & Assert: JSON cấu hình hỏng -> fallback mặc định `0` crash; `TDQ_LOG=0` -> `0 B` stderr; `assert spec["shell"] is False` cho `&` qua `npx-cli.js` và raises khi fallback `.cmd`
  - Dùng: `chrome-devtools`
    - Để: đối chiếu CLI flags của `chrome-devtools-mcp v1.16.0` | Ra: mapping flags chính xác không chứa `--allowUnrestrictedPaths` | Kiểm: verify schema flags trên unit test `test_agy_launcher_v2.py` PASS | Không dùng cho: chạy trình duyệt live khi test đơn vị

- [x] **T1.2** (e10m) Kiểm tra khóa hồ sơ trình duyệt đồng bộ (`isolated_when_locked` + 2-arg `--userDataDir` + `--browserUrl` guard) và đồng bộ SSOT `tools/patches/agy_launchers.py` — Test: `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py -q`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` không xóa `SingletonLock` khi PID đang sống và không chạy `async` trước khi gắn `process.stdin`
  - Chạm: `scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`, `tests/test_agy_launcher_v2.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `resolvedArgs`, `userDataDir` | Produces: `isUserDataDirLockedSync`, `applyProfileLockFallback`, `agy_launchers.generate_launchers()` khớp 100%
  - Neo & Công cụ: Edit `scripts/tdq_mcp_launcher.mjs` (`ensureUserDataDir` L437) và `tools/patches/agy_launchers.py` (`generate_launchers` L553)
  - Trước → Sau: Gắn cứng `--userDataDir` và `agy_launchers.py` tụt bản `v1` → check lock đồng bộ trước `ensureUserDataDir`, gỡ 1-arg & 2-arg `--userDataDir` để bật `--isolated`, SSOT khớp 0 drift
  - Tiêu chí chấp nhận (EARS): NẾU LỖI/KHI phát hiện đồng bộ khóa sống (`SingletonLock` PID sống hoặc Windows `lockfile` `EBUSY`/`EACCES`/`EPERM`) mà không có `--browserUrl`/`--wsEndpoint`/`--autoConnect`, PHẢI gỡ mọi `--userDataDir` và thêm `--isolated`; Windows `ENOENT` trả `locked=false`
  - Logic cốt lõi: 1) Check `hasExternalBrowserTarget` + `extractUserDataDir` (1 & 2 arg); 2) `isUserDataDirLockedSync` không dùng `await`; 3) Cập nhật `MCP_LAUNCHER_MJS` trong `agy_launchers.py` khớp từng byte
  - Ca góc hiểm & Assert: `--browserUrl` + live lock không bao giờ chèn `--isolated`; `generate_launchers()` tạo ra nội dung khớp 100% `scripts/tdq_mcp_launcher.mjs`

- [x] **T1.3** (e12m) Nâng cấp `tdq_devtool_mcp.py` thuần Antigravity: quản lý `~/.tdq/chrome-devtools.json`, sync `~/.gemini/config/mcp_config.json` (`--memoryDebugging` + `.bak`), `trustedWorkspaces` an toàn và dọn stale locks — Test: `uv run --with pytest python -m pytest tests/test_tdq_mcp_full_access.py tests/test_auto_update_setup.py -q`
  - Req: `§1c#M1, §1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` đọc tương thích ngược khi test truyền rõ `claude_json_path`; không tự tạo mới `~/.gemini/antigravity-cli/settings.json` khi tệp chưa tồn tại
  - Chạm: `scripts/tdq_devtool_mcp.py`
  - Sinh ra: `tests/test_tdq_mcp_full_access.py`
  - Cần: Không
  - Giao tiếp: Consumes: `home`, `workspace_mode`, `dry_run` | Produces: `sync_chrome_devtools_config`, `sync_user_gemini_mcp`, `sync_agy_cli_trusted_workspaces`, `clean_stale_chrome_locks`
  - Neo & Công cụ: Edit `scripts/tdq_devtool_mcp.py` tại `get_dev_profile_dir` (L133), `_check_devtool_agy` (L209), `check_devtool_setup` (L255), `setup_devtool_mcp` (L295)
  - Trước → Sau: Gọi `setup_devtool_mcp` ghi `~/.claude.json` & `--browserUrl=9222` → ghi `~/.tdq/chrome-devtools.json`, cập nhật `~/.gemini/config/mcp_config.json` (bật `--memoryDebugging`, giữ riêng `userDataDir`), hỗ trợ `dry_run` & `.bak` rollback
  - Tiêu chí chấp nhận (EARS): Luôn khi gọi với `dry_run=True` hoặc `TDQ_KHONG_CHAM_MAY=1`, PHẢI ghi `0` byte xuống đĩa; ghi thực tạo `.bak`, không đụng profile `chrome-devtools-profile` của plugin, chỉ cập nhật `trustedWorkspaces` khi tệp settings có sẵn
  - Logic cốt lõi: 1) Chia nhỏ helper `<= 50` LOC cho `~/.tdq/chrome-devtools.json`, `~/.gemini/config/mcp_config.json` (`_atomic_write` + `.bak`), dọn lock chết (`SingletonLock` / Windows unlocked); 2) Mở rộng opt-down `safe_drives_plus_cwd`
  - Ca góc hiểm & Assert: Tệp `mcp_config.json` lỗi JSON -> fail-closed không ghi đè; `tests/test_tdq_mcp_full_access.py` verify `TDQ_LOG=0` -> `stderr == ""` và rollback `.bak`

- [x] **T1.4** (e10m) Hỗ trợ `tdq mcp approve --server a,b` đa server đồng bộ Rust (`scanners.rs`) và Python (`mcp_policy.py`) với JSON backward-compatible — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && uv run --with pytest python -m pytest tests/test_mcp_policy_v2.py -q`
  - Req: `§1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` từ chối fail-closed `--project` và `approve <server> <tool>` giữ nguyên chữ ký cũ
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `scripts/mcp_policy.py`, `tests/test_mcp_policy_v2.py`
  - Cần: Không
  - Giao tiếp: Consumes: `--server "a,b"` hoặc `--server a` | Produces: JSON `{ok, server, servers, added, added_servers, trusted_servers, policy_path}` trong cả Rust & Python
  - Neo & Công cụ: Edit `scanners.rs` tại `approve_user_server` (L445), `handle_mcp_approve` (L533); edit `mcp_policy.py` tại `approve_server` (L802), `_cmd_approve` (L857)
  - Trước → Sau: Truyền `--server figma,supabase` lưu nguyên chuỗi `"figma,supabase"` thành 1 mục → tách dấu phẩy, trim, lowercase dedup, reject chuỗi/phần tử rỗng exit `2`
  - Tiêu chí chấp nhận (EARS): KHI truyền `--server figma,supabase`, cả Rust và Python PHẢI lưu đủ `["figma", "supabase"]` vào `~/.tdq/mcp-policy.json`; KHI có phần tử rỗng như `"figma,"` PHẢI thoát exit `2` fail-closed
  - Logic cốt lõi: 1) Helper `parse_server_list` ở cả Rust và Python (`<= 50` LOC); 2) Dùng `append_unique_ci` / `_append_unique_strings`; 3) Trả JSON giữ `server` cho tương thích + bổ sung `servers`, `added_servers`
  - Ca góc hiểm & Assert: `--server ""` hoặc `--server "a,,b"` -> exit `2`; `--server robloxstudio` vẫn giữ nguyên `data["server"] == "robloxstudio"` & `data["added"] is True`

- [x] **T1.5** (e8m) Đồng bộ đủ 4 bảng phân loại tool Chrome v1.16.0 (`v2_policy.rs`, `mcp_policy.rs`, `mcp_policy.py`, `mcp-policy.default.json`) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && uv run --with pytest python -m pytest tests/test_mcp_policy_v2.py tests/test_rust_parity_mcp_budget.py -q`
  - Req: `§1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi test hiện có (`list_issues`, `create_issue`, `type_text`, `type_hierarchy`, `delete_*`/`exec_*`)
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mcp_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `tests/test_mcp_policy_v2.py`
  - Cần: `T1.4`
  - Giao tiếp: Consumes: `V2_READ_WORDS`, `V2_DESTRUCTIVE_VERBS`, `read_prefixes`, `write_prefixes` | Produces: phân loại nhất quán trên cả 4 bảng cho tool Chrome mở rộng
  - Neo & Công cụ: Edit `v2_policy.rs` (L346-375), `mcp_policy.rs` (L17-24, L218), `mcp_policy.py` (L32-143), `mcp-policy.default.json` (L13-59)
  - Trước → Sau: `query_` chỉ là `Read` ở `v2_policy.rs` còn ở Python/default là `Write`; `mock_network`, `install_*`, `analyze_heapsnapshot_contexts`, `compare_heapsnapshots` chưa đồng bộ → đồng bộ đủ `query_`/`analyze_`/`compare_`/`close_heapsnapshot` & `mock_`/`install_`/`click`
  - Tiêu chí chấp nhận (EARS): KHI phân loại bất kỳ công cụ nào trong tập Chrome v1.16.0 ở chế độ untrusted lẫn trusted, cả Rust (`v1`/`v2`) và Python PHẢI cho ra cùng đúng bậc `Read`/`Write`/`Destructive`
  - Logic cốt lõi: 1) So khớp từng phần tử `read_prefixes`/`V2_READ_WORDS` (`query_`, `analyze_`, `compare_`) và `write_prefixes` (`mock_`, `install_`, `emulate`, `resize_`, `set_`); 2) Bổ sung unit tests parity Rust & Python
  - Ca góc hiểm & Assert: `mock_network`/`install_extension`/`install_pwa` -> `Write`; `query_heapsnapshot_objects`/`analyze_heapsnapshot_contexts`/`compare_heapsnapshots` -> `Read`; mọi hàm `mcp_policy.py` vẫn `<= 50` dòng

- [x] **T1.6** (e10m) Bổ sung chế độ `--prefix` HTTP proxy & chẩn đoán Windows Tailscale `401 Path` trong `tdq_doc_server.py` và `doc_cmd.rs` — Test: `uv run --with pytest python -m pytest tests/test_tdq_doc_server.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` chặn path traversal, symlink và các đuôi file ngoài `_ALLOWED_EXTENSIONS`; không tự gọi lệnh UAC hay `tailscale funnel`
  - Chạm: `scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_tdq_doc_server.py`
  - Cần: Không
  - Giao tiếp: Consumes: `serve --prefix /vlog/`, `tailscale serve status --json` | Produces: strip/route `--prefix` về `repo_root` an toàn + trường chẩn đoán `windows_path_mounts` / `proxy_hint` trong `status` & Python proxy handler
  - Neo & Công cụ: Edit `tdq_doc_server.py` (`_resolve_docs_file`/handler & `serve` parser L1451-1524); edit `doc_cmd.rs` (`StatusPayload` L50, `handle_status`)
  - Trước → Sau: `tdq_doc_server.py` chỉ serve tại `/` (nên `tailscale serve --set-path /vlog/ http://127.0.0.1:<port>` bị lệch đường dẫn `/vlog/...`) và `status` không cảnh báo `Path` mount Windows → hỗ trợ `--prefix` cắt tiền tố an toàn và cảnh báo `Path` vs `Proxy`
  - Tiêu chí chấp nhận (EARS): KHI chạy với `--prefix /vlog/` và nhận request `GET /vlog/index.html`, PHẢI phục vụ đúng `<root>/index.html` trả HTTP `200` (vẫn chặn `..` traversal trả `403/404`); KHI phát hiện Windows `Path` mount trong `tailscale serve status --json`, `status --json` PHẢI trả gợi ý proxy `127.0.0.1`
  - Logic cốt lõi: 1) Validate `--prefix` hợp lệ (`/seg`); 2) Strip prefix trong handler trước `_resolve_safe_doc_path`; 3) Phát hiện handler `Path` trong JSON `tailscale serve status --json` của `status`
  - Ca góc hiểm & Assert: `--prefix "/vlog/../../"` bị `ValueError`; request không khớp `--prefix` trả `404`; `TDQ_LOG=0` -> `0 B` stderr

**Xong P1 khi**: Cả 4 nhánh Wave 1 PASS test đơn vị từng vùng chạm (`test_agy_launcher_v2`, `test_tdq_mcp_full_access`, `test_mcp_policy_v2`, `test_tdq_doc_server`, `cargo test`) với 0 xung đột file.

## P2 — Tích hợp Installer, Setup & Hộp cát kiểm chứng (Đợt 2 phụ thuộc Wave 1)

- [x] **T2.1** (e12m) Tích hợp `--with-full-mcp` & `--chrome-workspace-mode` vào `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py` (giữ `mcp_config.json` plugin portable, dọn stale Chrome lock & hỗ trợ Windows Tailscale proxy probe) — Test: `uv run --with pytest python -m pytest tests/test_install_agy_v2.py tests/test_tdq_setup.py tests/test_auto_update_setup.py -q`
  - Req: `§1c#M4, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` `plugins/tdq-workflow-agy/mcp_config.json` không chứa path cá nhân và không tự sửa user-level config khi chưa có opt-in `--with-full-mcp` (hoặc `--setupfully`)
  - Chạm: `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `tests/test_install_agy_v2.py`, `tests/test_tdq_setup.py`
  - Cần: `T1.1, T1.2, T1.3, T1.6`
  - Giao tiếp: Consumes: `tdq_devtool_mcp` API (`T1.3`), CLI args `--with-full-mcp`, `--chrome-workspace-mode`, `--skip-full-mcp` | Produces: cấu hình user-level bền vững sau cài/update plugin + manifest scan mới
  - Neo & Công cụ: Edit `install.py` (`_build_arg_parser` L553, `main` L592), `tools/install_agy_plugin.py` (`parse_args` L514, `main` L557), `scripts/tdq_setup.py` (`scan_setup_manifest` L2904, `apply_setup_manifest` L3211)
  - Trước → Sau: Cập nhật plugin ghi đè `mcp_config.json` mất cấu hình Chrome MCP và setup bỏ qua ổ đĩa/`trustedWorkspaces`/Tailscale proxy → hỗ trợ `--with-full-mcp`, kiểm tra & dọn stale Chrome lock, cảnh báo bảo mật `all_drives` và tích hợp Tailscale proxy probe
  - Tiêu chí chấp nhận (EARS): Luôn khi chạy `install.py` / `install_agy_plugin.py` `--dry-run`, PHẢI ghi `0` byte; khi chạy `--with-full-mcp`, PHẢI tạo `~/.tdq/chrome-devtools.json` + giữ `plugins/tdq-workflow-agy/mcp_config.json` 0 personal path + bảo toàn user profile tách biệt
  - Logic cốt lõi: 1) Gọi `tdq_devtool_mcp` từ `install.py`, `install_agy_plugin.py` & `tdq_setup.py` (`<= 50` LOC/hàm); 2) Thêm vào `scan_setup_manifest` tình trạng `chrome_full_mcp`, `stale_chrome_locks`, `windows_tailscale_proxy`
  - Ca góc hiểm & Assert: `TDQ_KHONG_CHAM_MAY=1` không sửa file thật; giữ nguyên backup `.bak` khi update user `mcp_config.json`; `test_tdq_setup.py` và `test_install_agy_v2.py` PASS
  - Dùng: `plugin`
    - Để: kiểm chứng cấu trúc plugin Antigravity không phát sinh lỗi `agy plugin validate` | Ra: plugin hợp lệ `0` lỗi | Kiểm: `tdq_simulate_verify.py` T1 PASS | Không dùng cho: thay đổi manifest ngoài phạm vi plugin

- [x] **T2.2** (e10m) Mở rộng `_PERSONAL_PATH_RE` (`/Users/`, `/home/`, `[A-Za-z]:[/\\]Users[/\\]`) và kiểm tra sandbox-safe Chrome launcher trong `scripts/tdq_simulate_verify.py` — Test: `uv run --with pytest python -m pytest tests/test_tdq_simulate_verify.py -q`
  - Req: `§1c#M4` · Ngoài phạm vi: `GIỮ NGUYÊN` hành vi Optional Add-on Gate (`SKIPPED` không làm fail `core_gate`)
  - Chạm: `scripts/tdq_simulate_verify.py`, `tests/test_tdq_simulate_verify.py`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `mcp_config.json`, `plugin_root`, `temp sandbox` | Produces: `_PERSONAL_PATH_RE` rộng hơn + `_probe_optional_chrome` kiểm tra lệnh launcher không phụ thuộc cứng `~/.gemini`
  - Neo & Công cụ: Edit `scripts/tdq_simulate_verify.py` tại `_PERSONAL_PATH_RE` (L75), `_probe_optional_chrome` (L914-928)
  - Trước → Sau: `_PERSONAL_PATH_RE` bỏ sót `D:\Users\...`, `C:/Users/...`, `/home/...`; `_probe_optional_chrome` chỉ check `~/.gemini` thật → bắt mọi rò rỉ personal path đa nền tảng và probe command `tdq_mcp_launcher.mjs` ngay trong sandbox
  - Tiêu chí chấp nhận (EARS): KHI manifest chứa `D:\Users\admin` hoặc `/home/dev` hoặc `C:/Users/admin`, `T1` PHẢI bắt lỗi `personal_path_leak`; `_probe_optional_chrome` xác thực cả đường dẫn `tdq_mcp_launcher.mjs`
  - Logic cốt lõi: 1) Cập nhật regex `_PERSONAL_PATH_RE`; 2) Đọc arg launcher từ `mcp_cfg` để check file launcher tồn tại + an toàn sandbox `tmpdir`
  - Ca góc hiểm & Assert: Đường dẫn portable `${PLUGIN_ROOT}` / `${PLUGIN_DATA}` vẫn 100% PASS; `test_tdq_simulate_verify.py` bổ sung 2 test cases mới PASS

**Xong P2 khi**: `test_install_agy_v2.py`, `test_tdq_setup.py`, `test_auto_update_setup.py`, `test_tdq_simulate_verify.py` đều PASS `0 failed` và `git status` không rò rỉ file thật.

## Cụm song song
- **Wave 1 (4 Swarm workers `Workspace: branch`, chạy đồng thời với `0` file trùng nhau):**
  - `w1-launcher` (`T1.1`, `T1.2` tuần tự): `scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`, `tests/test_agy_launcher_v2.py`
  - `w1-devtool-mgr` (`T1.3`): `scripts/tdq_devtool_mcp.py`, `tests/test_tdq_mcp_full_access.py`
  - `w1-policy-rust-py` (`T1.4`, `T1.5` tuần tự): `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{v2_policy.rs,mcp_policy.rs,tests.rs}`, `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `tests/test_mcp_policy_v2.py`
  - `w1-doc-proxy` (`T1.6`): `scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_tdq_doc_server.py`
- **Wave 2 (1 Swarm worker `Workspace: branch` sau khi hợp nhất Wave 1 về nhánh feature):**
  - `w2-setup-installer` (`T2.1`, `T2.2` tuần tự): `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `scripts/tdq_simulate_verify.py`, `tests/test_install_agy_v2.py`, `tests/test_tdq_setup.py`, `tests/test_tdq_simulate_verify.py`
- **Wave 3 (`Px` — chạy tuần tự tại workspace gốc / single integrator sau khi hợp nhất Wave 2):**
  - `T3.1`, `T3.2` đồng bộ `plugins/tdq-workflow-agy/scripts/` via `sync_plugin_scripts.py`, biên dịch Rust release binary, sync Master Archify và chạy verification toàn vùng.

## Luật file nóng (một file, nhiều task chạm)
- `scripts/tdq_mcp_launcher.mjs` (`T1.1`, `T1.2`): Gán duy nhất cho `w1-launcher` làm tuần tự `T1.1 -> T1.2`.
- `scripts/mcp_policy.py` & `tests/test_mcp_policy_v2.py` (`T1.4`, `T1.5`): Gán duy nhất cho `w1-policy-rust-py` làm tuần tự `T1.4 -> T1.5`.
- `plugins/tdq-workflow-agy/scripts/**` (`T3.1`): Không worker nào ở Wave 1-2 sửa tay bản mirror trong `plugins/`; duy nhất `T3.1` ở Wave 3 chạy `scripts/sync_plugin_scripts.py` để giữ 0 drift LF tuyệt đối (`K-1`).

## P3 — Đồng bộ 6 bề mặt, Build Rust Binary, Log & Test toàn vùng (Đợt 3 sau Wave 2)

- [x] **T3.1** (e8m) Đồng bộ mirror `plugins/tdq-workflow-agy/scripts/` via `sync_plugin_scripts.py`, cập nhật `tools/patches/agy_launchers.py` parity check, build release Rust `tdq-dispatch` (`darwin-arm64` và `x86_64-pc-windows-gnu` nếu toolchain có sẵn) vào `bin/` + `plugins/tdq-workflow-agy/bin/`, và chạy `tdq archify sync-master` — Test: `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check && cargo build --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --release --locked`
  - Req: `§1c#M3, §1c#M4, §1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` `hooks.json` 3/5 và `schema_version=6`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/mcp_policy.py`, `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`, `bin/`, `plugins/tdq-workflow-agy/bin/`, `docs/tdq/models/registry/`
  - Cần: `T1.4, T1.5, T2.1, T2.2`
  - Giao tiếp: Consumes: `scripts/*`, `hooks/rust/tdq-dispatch/*` | Produces: 0 drift mirror, binary `tdq-dispatch` mới, Master Archify `current`
  - Neo & Công cụ: Run `scripts/sync_plugin_scripts.py`, `cargo build --release --locked`, `tdq archify sync-master`
  - Trước → Sau: Code mới nằm ở `scripts/` & `hooks/rust/` → phản chiếu byte-exact sang plugin mirror và binary phát hành + Master Archify
  - Tiêu chí chấp nhận (EARS): Luôn khi kết thúc `T3.1`, `sync_plugin_scripts.py --check` PHẢI báo `0 drift item(s)`, `tdq archify status --json` đạt `status="current"` và `0` gaps
  - Logic cốt lõi: 1) Sync script mirrors; 2) Build Rust binary bản host + Windows GNU; 3) Sync Archify master
  - Ca góc hiểm & Assert: Dọn `"figma,supabase"` thừa từ bước đo baseline trong `~/.tdq/mcp-policy.json` cá nhân nếu còn; `0` tệp `.pyc` trong `plugins/`

- [x] **T3.2** (e8m) Kiểm thử bắt buộc `TDQ_LOG=0` (0 B stderr), chạy toàn bộ test Rust + Pytest vùng chạm + `tdq_simulate_verify.py` + `i18n_check.py` + `token_budget.py` + giới hạn `<= 50` LOC/hàm — Test: `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py tests/test_install_caveman.py tests/test_install_agy_v2.py tests/test_mcp_policy_v2.py tests/test_rust_parity_mcp_budget.py tests/test_tdq_mcp_shrink.py tests/test_agy_v2_budget.py tests/test_tdq_doc_server.py tests/test_tdq_setup.py tests/test_tdq_simulate_verify.py tests/test_tdq_mcp_full_access.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§1c#M1, §1c#M2, §1c#M4, §1c#M5, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` không nới lỏng hoặc skip test hiện có
  - Chạm: `tests/test_tdq_mcp_full_access.py`
  - Cần: `T3.1`
  - Giao tiếp: Consumes: bundle sau đồng bộ & binary mới | Produces: bằng chứng PASS toàn bộ `Q1..Q6`
  - Neo & Công cụ: Run `pytest`, `cargo test`, `tdq_simulate_verify.py`, `i18n_check.py`, `token_budget.py`
  - Trước → Sau: Chưa có kiểm chứng tích hợp cuối → toàn bộ suite + sandbox 6-tier `PASS`
  - Tiêu chí chấp nhận (EARS): KHI chạy với `TDQ_LOG=0`, mọi script & binary mới PHẢI xuất `0 B` trên stderr; toàn bộ test PASS và mọi hàm sửa/mới giữ `<= 50` dòng
  - Logic cốt lõi: 1) Chạy `TDQ_LOG=0` stderr check trên launcher, `devtool_mcp`, `mcp_policy`, `doc_server`, Rust `tdq`; 2) Chạy full vùng chạm + `tdq_simulate_verify.py`
  - Ca góc hiểm & Assert: `assert core_gate == "PASS"` và `0` Vietnamese lines in `skills/ agents/`

**Xong P3 khi**: `sync_plugin_scripts.py --check` (`0 drift`), `cargo test --locked`, toàn bộ pytest vùng chạm (`0 failed`), `tdq_simulate_verify` (`core_gate=PASS`), `i18n_check`, `token_budget`, `TDQ_LOG=0` (`0 B` stderr), `tdq archify status` (`current`) đều PASS.

## Quyền lệnh bảo vệ
- git:worktree-clean — Dọn worktree cô lập sau khi hợp nhất Wave 1 và Wave 2 bằng `tdq team sweep --clean --force-clean`
- git:worktree-reset — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi xử lý xung đột hợp nhất
- mcp:tdq-workflow-agy_lsp — Gọi máy chủ LSP đọc/kiểm tra tham chiếu biểu tượng trong suốt pha `implement` và `qc`

## Definition of Done
- [x] Q1 Bộ test Python vùng chạm (`12` suites pytest) đều PASS `0 failed` — `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py tests/test_install_caveman.py tests/test_install_agy_v2.py tests/test_mcp_policy_v2.py tests/test_rust_parity_mcp_budget.py tests/test_tdq_mcp_shrink.py tests/test_agy_v2_budget.py tests/test_tdq_doc_server.py tests/test_tdq_setup.py tests/test_tdq_simulate_verify.py tests/test_tdq_mcp_full_access.py -q`
- [x] Q2 Bộ test Rust `tdq-dispatch` PASS `0 failed` và `cargo build --release --locked` thành công — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] Q3 Đường dẫn chứa `&` (`E:\Web, MCP & Tự động hóa`) qua `buildSpawnSpec("npx", ...)` dùng `npx-cli.js` trả `shell=false` (`PASS`), còn nhánh `.cmd` fallback vẫn reject fail-closed — `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py -q`
- [x] Q4 `tools/patches/agy_launchers.py`, `scripts/` và `plugins/tdq-workflow-agy/scripts/` đạt `0` drift item(s) — `python3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
- [x] Q5 `tdq mcp approve --server a,b --json` (Rust & Python) trả cùng JSON và 4 bảng phân loại tool Chrome v1.16.0 khớp 100% — `uv run --with pytest python -m pytest tests/test_mcp_policy_v2.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] Q6 Sandbox 6-tier `tdq_simulate_verify` (`_PERSONAL_PATH_RE` rộng) `core_gate=PASS`, `i18n_check` `0` findings, `token_budget` `0` findings, `TDQ_LOG=0` = `0 B` stderr, mọi hàm `<= 50` dòng — `python3 -B -X utf8 plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py --plugin-root plugins/tdq-workflow-agy --json && python3 -B -X utf8 scripts/i18n_check.py skills/ agents/ && python3 -B -X utf8 scripts/token_budget.py --check`

## QC vòng 1 — fix

- [x] **QC1.1** Vá bảo mật HTTP proxy `--prefix` & Tailscale `proxy_hint` theo Red-Team (`[HIGH]` `.TDQ-RUNTIME`/`.Git` phân biệt hoa thường, `[LOW]` double `unquote`, bỏ `--prefix /` khi mount gốc, và kiểm tra `prefix` trong `_try_reuse_running`) — Test: `uv run --with pytest python -m pytest tests/test_tdq_doc_server.py tests/test_hologram_and_doc_server.py tests/test_rust_parity_skill_doc.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `tests/test_tdq_doc_server.py`
  - Vị trí neo: `_parse_relative_segments` (L417), `_resolve_docs_file` (L471), `validate_mount_prefix` (L500), `_resolve_root_static_file` (L528), `_try_reuse_running` (L1115), `_build_windows_proxy_hint` (L1281), `doc_cmd.rs::build_windows_proxy_hint` (L918)
  - Trước → Sau: Kiểm tra chính xác `.tdq-runtime`/`.git` phân biệt hoa thường, decode URL 2 lần và sinh `--prefix /` cho mount `/` → so khớp `.lower()`, truyền `already_decoded=True` để decode 1 lần, bỏ `--prefix` khi mount là `/` và không tái sử dụng daemon khác `prefix`
  - Logic: 1) So khớp `seg.lower()` tại mọi nhánh đường dẫn; 2) Bỏ giải mã lặp trong `_parse_relative_segments`; 3) So sánh `prefix` trong `_try_reuse_running`; 4) Bỏ `--prefix` khi `mount == "/"` trong cả Rust và Python
  - Tiêu chí: `GET /vlog/.TDQ-RUNTIME/doc-server.json` & `/vlog/.Git/config` trả `403/404`; `literal%2520file.html` trả `200`; root `/` `proxy_hint` không chứa `--prefix`

- [x] **QC1.2** Vá `[MEDIUM]` chặn `!` (`cmd.exe /V:ON`) trong `wrapBatchSpawn` và dọn gọi thừa `isDevToolsActivePortValidSync` trên `tdq_mcp_launcher.mjs` + SSOT `agy_launchers.py` — Test: `uv run --with pytest python -m pytest tests/test_agy_launcher_v2.py tests/test_caveman_agy_launcher.py -q && python3 -B -X utf8 scripts/sync_plugin_scripts.py --check`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py`, `tests/test_agy_launcher_v2.py`
  - Vị trí neo: `wrapBatchSpawn` (`probeWin32LockSync`/`probePosixLockSync` L790-836, `agy_launchers.py::generate_launchers` L553)
  - Trước → Sau: `[&|<>^%\r\n]` bỏ sót `!` và gọi `isDevToolsActivePortValidSync` không dùng kết quả → `[&|<>^%!\r\n]` chặn `!` trên `.cmd`/`.bat` và dùng kết quả `DevToolsActivePort` rõ ràng + đồng bộ byte-exact SSOT
  - Logic: 1) Thêm `!` vào `UNSAFE_BATCH_CHARS_RE`; 2) Dọn lời gọi vô tác dụng ở `probeWin32LockSync` và dùng ở `probePosixLockSync` khi không có PID sống; 3) Đồng bộ `agy_launchers.py` và mirror
  - Tiêu chí: `buildNpxSpawnSpec(["-y", "pkg!evil"], "win32", ...)` ném lỗi fail-closed ở nhánh `.cmd`, còn `npx-cli.js` vẫn `shell=false`; `generate_launchers()` khớp từng byte `tdq_mcp_launcher.mjs`

- [x] **QC1.3** Vá `BLOCKER-1` (`_probe_tree_sitter_support` nhận user `site-packages` trong `uv`/virtualenv cô lập khi `tree-sitter` cài ở `--user`) và đảm bảo 0 `.pyc` — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_tdq_setup.py -q`
  - Chạm: `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `scripts/tdq_setup.py`, `tests/test_tdq_setup.py`
  - Vị trí neo: `_probe_tree_sitter_support` (L1165-1173)
  - Trước → Sau: Chạy `tdq verify` qua `uv run --with pytest` bị tắt `ENABLE_USER_SITE` khiến `TestTreeSitterSetup` FAIL dù máy đã cài `--user tree-sitter*` → `_ensure_user_site_for_tree_sitter()` nạp `site.getusersitepackages()` vào cuối `sys.path` nếu trong virtualenv và thư mục `tree_sitter` tồn tại
  - Logic: 1) Nếu `sys.prefix != sys.base_prefix` và `PYTHONNOUSERSITE != "1"`, kiểm `site.getusersitepackages()` chứa `tree_sitter` thì append vào `sys.path`; 2) Vẫn giữ `sys.modules["tree_sitter_rust"] = None` fail-closed; 3) Đồng bộ `scripts/tdq_setup.py`
  - Tiêu chí: `uv run --with pytest python -m pytest tests/test_tdq_setup.py -q` xanh 100% không cần truyền thêm `--with tree-sitter`

- [x] **QC1.4** Vá đồng bộ `--prefix` trên Rust `doc_cmd.rs` (`try_reuse_running`, `compute_status`), Python `tdq_doc_server.py` (`server_status` + chặn symlink nội bộ tới `.git`/`.tdq-runtime`), và test Rust forwarding — Test: `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest python -m pytest tests/test_tdq_doc_server.py tests/test_hologram_and_doc_server.py tests/test_rust_parity_skill_doc.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Chạm: `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `scripts/tdq_doc_server.py`, `tests/test_tdq_doc_server.py`, `bin/`, `plugins/tdq-workflow-agy/bin/`
  - Vị trí neo: `doc_cmd.rs::try_reuse_running` (L555) & `compute_status` (L581), `tdq_doc_server.py::server_status` (L1310) & `_resolve_root_static_file` (L530)
  - Trước → Sau: Rust `try_reuse_running` tái sử dụng server đang gắn `--prefix`, `status`/`url --no-start` đánh rơi `prefix`, và symlink nội bộ tới `.git/*.json` trả `200` → Rust & Python đồng bộ từ chối reuse khi có `prefix`, giữ `prefix` trong `status`/`url --no-start`, và chặn hậu-resolve `.git`/`.tdq-runtime` trả `403`
  - Logic: 1) `try_reuse_running` từ chối mọi `prefix` khác rỗng ở `state` và `health`; 2) `compute_status`/`server_status` gắn `prefix` đã chuẩn hóa vào `base_url`; 3) `_resolve_docs_file`/`_resolve_root_static_file` kiểm `resolved.relative_to(root).parts` sau symlink; 4) Rebuild binary release và test cả nhánh Rust forwarding
  - Tiêu chí: `cli doc ensure` không reuse server `--prefix /vlog`; `status`/`url --no-start` trả URL chứa `/vlog`; symlink nội bộ tới `.git` trả `403`; mọi test Python + Rust xanh 100%

