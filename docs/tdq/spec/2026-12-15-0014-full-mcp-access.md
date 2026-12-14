# SPEC — Full MCP Access Across All Projects (v2.8.1)

Ngày: 2026-12-15 · Bản: 1.1 · Brief: ../brief/2026-12-15-0014-full-mcp-access.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây các công cụ trình duyệt chỉ mở thư mục tạm nên hay bị chặn khi đổi dự án sang ổ đĩa khác. Dấu và trong tên thư mục cũng gây lỗi, cấu hình hay mất sau cập nhật, và mở nhiều cửa sổ dễ đụng khóa hồ sơ. Bản nâng cấp tách quyền vào hồ sơ cá nhân để tự mở toàn bộ ổ đĩa và tránh đụng khóa đa cửa sổ. Đồng thời hệ thống sửa lỗi tên thư mục, cấp quyền nhiều máy chủ và hỗ trợ máy chủ web cục bộ trên Windows.

## 1. Mục tiêu & phạm vi
- Mục tiêu: Đạt quyền truy cập MCP ổn định xuyên suốt mọi dự án và mọi ổ đĩa (Windows/macOS/Linux), giữ cấu hình qua mọi lần nâng cấp `tdq-workflow-agy`, hỗ trợ mở nhiều cửa sổ song song, đồng bộ `tdq mcp approve` đa server và hỗ trợ Windows Tailscale proxy không cần Local Admin.
- Trong phạm vi: `tdq_mcp_launcher.mjs` + SSOT `tools/patches/agy_launchers.py`, `tdq_devtool_mcp.py`, `tdq_setup.py`, `tdq_simulate_verify.py`, `install.py` + `tools/install_agy_plugin.py`, `hooks/rust/tdq-dispatch` (`scanners.rs`, `v2_policy.rs`, `doc_cmd.rs`), `scripts/mcp_policy.py` + `mcp-policy.default.json`, `tdq_doc_server.py`, bộ kiểm thử, binary Rust và Master Archify.
- NGOÀI phạm vi: Không đổi tên server trình duyệt trong gói plugin để bảo toàn tương thích tên công cụ cũ; không bật cơ chế bỏ kiểm tra đường dẫn không an toàn vốn đã lỗi thời; không đưa đường dẫn máy cá nhân vào cấu hình đóng gói sẵn; không tự tạo cấu hình cho CLI ngoài nếu máy không dùng, không bật công khai Internet và không tắt kiểm duyệt bảo mật hệ thống.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã đối chiếu mã nguồn `chrome-devtools-mcp v1.16.0` và tài liệu `tailscale serve` Windows (`../research/2026-12-15-0014-full-mcp-access.md`) |
| Interview | BỎ | Đã phỏng vấn Vòng 1 chat (`1a 2a 3a 4 đúng`) và dùng miễn `--no-ask-reason followup` do Stop hook chưa ghi lượt |
| PRE-SPEC-UX-AUDIT | CÓ | `PASS` (đã xác nhận qua `tdq-reviewer` trên bản Spec v1.1 cho A3/L3) |
| QC độc lập (agent) | CÓ | Bắt buộc kiểm thử độc lập toàn diện trước khi tích hợp về nhánh `dev` |

## 1c. Hoàn chỉnh MVP
Archetype: A3
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Cấu hình động `~/.tdq/chrome-devtools.json` & mở full ổ đĩa (kèm opt-down A3) | INCLUDED | Luôn khi `tdq_mcp_launcher.mjs` khởi chạy `chrome-devtools-mcp` (cả trực tiếp và qua `caveman`, trừ khi `TDQ_CHROME_DEVTOOLS_CONFIG=0`), PHẢI đọc đồng bộ `~/.tdq/chrome-devtools.json` (mặc định `workspace_mode="all_drives"` mở mọi ổ đĩa `C:/`..`Z:/` hoặc `/` + `cwd`, đồng thời hỗ trợ hạ mức sang `"safe_drives_plus_cwd"`, `"scoped"` hoặc `"cwd"` qua config/`tdq_setup.py`), chèn `--workspace=` không trùng lặp và gắn cờ mặc định (`--acceptInsecureCerts`, `--experimentalIncludeAllPages`, `--categoryNetworkMocks`, `--categoryExtensions`, `--experimentalVision`, `--no-usage-statistics`) | Property + Example-GWT: giả lập ổ đĩa + file JSON `all_drives` vs `safe_drives_plus_cwd` vs `scoped`, verify `args` đúng mọi chế độ, `plugins/tdq-workflow-agy/mcp_config.json` giữ 0 path cá nhân, `TDQ_LOG=0` -> `0 B` stderr | §2#1, §2#2 |
| M2 | An toàn ký tự `&`, `childEnv.PATH` & `spec.cwd` Windows `npx-cli.js` | INCLUDED | KHI `buildSpawnSpec` khởi chạy `npx` với đối số chứa `&` (như `E:\Web, MCP & Tự động hóa\...`), PHẢI truyền `childEnv` vào `resolveNpxCliJs(readEnvPath(childEnv, platform), nodeExecPath, platform)` (bổ sung `NVM_HOME`, `NVM_SYMLINK`, `APPDATA\fnm`, `scoop\shims`, `Volta`, `ProgramFiles\nodejs`, `APPDATA\npm`, `realpathSync`), đặt rõ `spec.cwd` cho cả `runCavemanProxy` lẫn `runDirectProxy`, chạy `node npx-cli.js` (`shell=false`), và chỉ giữ guardrail `assertSafeBatchArgs` trong nhánh fallback `wrapBatchSpawn` (`.cmd`/`.bat` trên `win32`) | Example-GWT + Guardrail: `buildSpawnSpec("npx", ["--workspace=E:/Web, MCP & Tự động hóa"], "win32")` với `npx-cli.js` giả lập trên `childEnv.PATH` trả `shell=false` và `cwd` xác định; nhánh `.cmd` vẫn reject `&` fail-closed | §2#1 |
| M3 | Đa cửa sổ `isolated_when_locked` đồng bộ + SSOT `agy_launchers.py` | INCLUDED | NẾU LỖI hoặc KHI `profile_mode="isolated_when_locked"` phát hiện đồng bộ (0 async race nuốt `stdin`) `userDataDir` đang bị tiến trình Chrome sống giữ khóa (`SingletonLock` PID sống trên POSIX; Windows `lockfile` mở `r+` lỗi `EBUSY`/`EACCES`/`EPERM` trong khi `ENOENT` bỏ qua; `DevToolsActivePort` còn sống) VÀ không có cờ kết nối ngoài (`--browserUrl`/`--wsEndpoint`/`--autoConnect`), PHẢI gỡ toàn bộ dạng `--userDataDir` (`=...` và cặp 2 tham số `--userDataDir <dir>` / `--user-data-dir`) TRƯỚC bước `ensureUserDataDir` rồi thêm `--isolated` (chỉ dọn `SingletonLock` khi PID đã chết); mọi sửa đổi trên `tdq_mcp_launcher.mjs` PHẢI khớp 0 drift với SSOT `tools/patches/agy_launchers.py`, `scripts/` và `plugins/` | Example-GWT + Metric: live lock -> gỡ cả 2 dạng `--userDataDir` và bật `--isolated`; `--browserUrl` -> không chèn `--isolated`; Windows `ENOENT` không hiểu nhầm là locked; `sync_plugin_scripts.py --check` báo `0` drift | §2#1, §2#2 |
| M4 | Bảo toàn Update, giới hạn 64 ký tự (`2A`), chống xung đột profile & verify sandbox | INCLUDED | Luôn giữ tên server `chrome-devtools` trong `plugins/tdq-workflow-agy/mcp_config.json` (không bật `--memoryDebugging` trên plugin để 0 tool vượt 64 ký tự), VÀ KHI chạy `--with-full-mcp` (trên `install.py`, `tools/install_agy_plugin.py`, `tdq_setup.py --setupfully`/`--apply-manifest`) PHẢI ghi `~/.tdq/chrome-devtools.json`, chỉ đồng bộ thêm user-level `~/.gemini/config/mcp_config.json` (`--memoryDebugging` + `all_drives` + `.bak` rollback, giữ nguyên `userDataDir` riêng của user như `ChromeDevProfile` tách biệt `chrome-devtools-profile` của plugin), chỉ cập nhật `trustedWorkspaces` trong `~/.gemini/antigravity-cli/settings.json` nếu tệp đó đã tồn tại, dọn stale lock trong `tdq_devtool_mcp.py` (tách Antigravity khỏi luồng ghi `~/.claude.json`), tôn trọng `--dry-run`/`TDQ_KHONG_CHAM_MAY=1`, và mở rộng `_PERSONAL_PATH_RE` (`/Users/`, `/home/`, `[A-Za-z]:[/\\]Users[/\\]`) + probe sandbox-safe trong `tdq_simulate_verify.py` | Property + Dry-run/Rollback: `--dry-run` ghi `0` byte; `mcp_config.json` plugin không chứa personal path; user `mcp_config.json` rollback qua `.bak`; `tdq_simulate_verify.py` `T1..T6 PASS` | §2#3, §2#4, §2#5 |
| M5 | Parity `tdq mcp approve --server a,b` & đồng bộ 4 bảng phân loại tool | INCLUDED | KHI người dùng gọi `tdq mcp approve --server a,b` (Rust `scanners.rs` và Python `mcp_policy.py`), PHẢI tách theo dấu phẩy, chuẩn hóa, khử trùng lặp và ghi đủ mọi server vào `~/.tdq/mcp-policy.json` với JSON thống nhất (`ok`, `server`, `servers`, `added`, `added_servers`, `trusted_servers`, `policy_path` — fail-closed exit `2` nếu chứa phần tử rỗng hoặc `--project`); đồng thời PHẢI đồng bộ toàn bộ bảng phân loại (`v2_policy.rs`, `mcp_policy.rs`, `mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`) cho `query_`/`analyze_`/`compare_`/`mock_`/`install_`/`click`/`close_` của Chrome v1.16.0 | Example-GWT + Parity test: Rust và Python `tdq mcp approve --server figma,supabase --json` trả cùng `servers=["figma","supabase"]`, đơn server giữ nguyên `server="figma"`; cả Rust v1/v2 lẫn Python phân loại khớp 100% ở `cargo test` & `pytest` | §2#6 |
| M6 | Chẩn đoán & Proxy HTTP cục bộ Windows cho Tailscale (`doc_cmd.rs` + `tdq_doc_server.py`) | INCLUDED | NƠI môi trường Windows có `tailscale serve status --json` chỉ có `Path`/`File` mount hoặc thiếu `Proxy` (dẫn tới lỗi `401 Unauthorized` khi sửa từ shell thường), `doc_cmd.rs`, `tdq_doc_server.py` và `tdq_setup.py` PHẢI hỗ trợ tham số `--prefix <mount>` phục vụ HTTP loopback `127.0.0.1:<port>` khớp prefix (`/<mount>/...` và `--set-path` proxy matching), đồng thời trả chẩn đoán user-space rõ ràng (lệnh proxy `http://127.0.0.1:<port>` thay `Path`) trong `status`/`scan-json` | Example-GWT: kiểm thử `--prefix /vlog/` ánh xạ đúng tới `--root` ở `tdq_doc_server.py`, `_match_tailscale_serve_url` và chẩn đoán Windows `Path` thiếu Admin chạy offline PASS | §2#4, §2#7 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | `tdq_mcp_launcher.mjs` v2.8.1 (chrome-devtools config, `&` safe `npx-cli.js`, `childEnv.PATH`, `spec.cwd`, đồng bộ lockfile fallback) | `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs` | Node/pytest tests PASS, `0` drift giữa `scripts/` và `plugins/` |
| 2 | SSOT launcher generator đồng bộ v2.8.1 | `tools/patches/agy_launchers.py` | `generate_launchers()` sinh mã khớp 100% byte với `scripts/tdq_mcp_launcher.mjs` |
| 3 | Quản lý Chrome MCP Antigravity-native, `trustedWorkspaces` an toàn, dọn stale profile lock | `scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` | Unit tests sync `.bak`, `--dry-run`, stale lock cleanup & tách khỏi `~/.claude.json` PASS |
| 4 | Installer, Setup `--with-full-mcp` & Verify sandbox (`_PERSONAL_PATH_RE` mở rộng + launcher probe) | `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `scripts/tdq_simulate_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py` | `test_install_agy_v2.py` + `tdq_simulate_verify.py` (`T1..T6` + `chrome_devtools`) PASS |
| 5 | Bảo toàn `mcp_config.json` portable khi cập nhật & cô lập `CHROME_DEV_PROFILE` | `install.py`, `tools/install_agy_plugin.py` | Plugin `mcp_config.json` pass `_PERSONAL_PATH_RE` (0 personal paths), user `mcp_config.json` giữ riêng `userDataDir` |
| 6 | Rust/Python `tdq mcp approve --server a,b` & đồng bộ phân loại `v2_policy`/`mcp_policy` | `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/{v2_policy.rs,mcp_policy.rs}`, `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `plugins/tdq-workflow-agy/scripts/*` | `cargo test --locked` + `test_mcp_policy_v2.py` + parity toàn bộ bảng phân loại PASS |
| 7 | Windows Tailscale Local HTTP Proxy (`--prefix`, chẩn đoán `401 Path` fallback) | `scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs` | Unit tests `--prefix` proxy & chẩn đoán Windows Tailscale trong cả Rust và Python PASS |
| 8 | Bộ kiểm thử hồi quy, build Rust binary local & đồng bộ Master Archify | `bin/`, `plugins/tdq-workflow-agy/bin/`, `docs/tdq/models/registry/` | `cargo test --locked`, toàn bộ pytest vùng chạm, `sync_plugin_scripts.py --check`, `i18n_check.py`, `token_budget.py`, `tdq archify status` đạt `current` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Launcher & SSOT | `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py` | Không phụ thuộc Python; chạy trên Node `>= 18` | 1, 2, 8 |
| DevTools Manager | `scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` | `tdq_ten_lenh`, `utf8_io`, gọi từ `tdq_setup.py` & `install.py` | 3, 4, 8 |
| Installer, Setup & Verify | `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`, `scripts/tdq_simulate_verify.py`, `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py`, `bin/`, `plugins/tdq-workflow-agy/bin/`, `docs/tdq/models/registry/` | `tdq_devtool_mcp`, `caveman_config`, `tdq_setup_state`, `patches.common_utils` | 4, 5, 8 |
| MCP Policy (Rust + Py) | `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mcp_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `scripts/mcp_policy.py`, `plugins/tdq-workflow-agy/scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json` | Giữ 100% parity CLI/JSON/tier giữa Rust & Python (`K-1`) và embedded `include_str!` | 6, 8 |
| Doc Proxy Server (Rust + Py) | `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs`, `scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py` | Stdlib `http.server` + Tailscale CLI status probe | 7, 8 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    Config["Hồ sơ quyền cá nhân trên máy"] --> Launcher["Bộ khởi chạy MCP thông minh"]
    Project["Thư mục dự án đang mở"] --> Launcher
    Launcher -->|"Quét ổ đĩa đang có và kiểm tra khóa đồng bộ"| ChromeMCP["Máy chủ trình duyệt Chrome"]
    Installer["Trình cài đặt và cập nhật tiện ích"] -->|"Giữ nguyên cấu hình cá nhân"| Config
    PolicyCLI["Công cụ cấp quyền máy chủ ngoài"] -->|"Ghi danh sách tin cậy chung"| TrustStore["Kho tin cậy nhiều máy chủ"]
```
Trước và sau nâng cấp:
| Khía cạnh | Trước | Sau |
|---|---|---|
| Luồng cấp quyền dự án mới | Mặc định khóa ở thư mục tạm, đổi ổ đĩa bị chặn và cài lại tiện ích là mất cấu hình | Đọc cấu hình cá nhân bên ngoài tiện ích, tự mở toàn bộ ổ đĩa hiện có và giữ nguyên sau cập nhật |

## 3. Cách tiếp cận & lý do
- **Delta:** `MODIFIES` MCP launcher, `tdq_devtool_mcp`, installer/setup, `tdq_simulate_verify`, `tdq mcp approve` + `v2_policy`, và `tdq_doc_server`/`doc_cmd`.
- **Drivers:** Người dùng chuyển workspace sang `E:\Web, MCP & Tự động hóa\...` (có dấu `&`), cần chạy đa project song song không lỗi lockfile, giữ nguyên hiệu lực sau mọi lần chạy `install.py`, không dính drop 5 tool memory vì giới hạn 64 ký tự Antigravity, và tránh lỗi `401 Admin` của Tailscale Windows.
- **Options & Outcome (MADR-lite):** Chọn **Cấu hình động user-level (`~/.tdq/chrome-devtools.json`) + giữ tên `chrome-devtools` ở plugin + `--memoryDebugging` chỉ trên user-level (`2A`) + kiểm tra lock đồng bộ `isolated_when_locked` (`3A`)**; loại bỏ cách nhúng path vào `plugins/tdq-workflow-agy/mcp_config.json` (vi phạm `_PERSONAL_PATH_RE`), loại `--allowUnrestrictedPaths` (`deprecated` + vô hiệu khi client có `roots`), và loại đổi tên server plugin (gãy tương thích tên tool cũ).
- **Consequences:** Gói plugin vẫn 100% portable (`0` path cá nhân); vì `1A` mở `all_drives` bao gồm `C:/`, setup luôn nhắc cảnh báo bảo mật về `.ssh`/`.gemini`/`.tdq/secrets.env` và cho phép hạ về `safe_drives_plus_cwd` / `scoped` qua `~/.tdq/chrome-devtools.json`.

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; ưu tiên MCP-First.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | DÙNG | Đối chiếu hành vi/flags `chrome-devtools-mcp v1.16.0` ở đầu ra §2#1, §2#3 |
| `plugin` | `builtin` | DÙNG | Kiểm chuẩn gói plugin `tdq-workflow-agy` (`agy plugin validate --strict`) ở §2#8 |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` | `plugin:tdq-workflow-agy` | NỀN | Khung điều phối TDQ Workflow hiện hành |
| Khác (27) | user/plugin/built-in | KHÔNG | khác lĩnh vực (xem Brief) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước trong `tdq_mcp_launcher.mjs` (`<= 50` LOC/hàm):**
  1) Đọc `~/.tdq/chrome-devtools.json` (hoặc `TDQ_CHROME_DEVTOOLS_CONFIG`); nếu `TDQ_CHROME_DEVTOOLS_CONFIG=0` thì bỏ qua inject (giữ sạch mock test cũ); nếu thiếu/lỗi JSON thì fallback cấu hình mặc định (`workspace_mode: "all_drives"`, `profile_mode: "isolated_when_locked"`, `extra_args` chuẩn trừ `--memoryDebugging`).
  2) Tiền xử lý đối số TRƯỚC rẽ nhánh `caveman`/`npx` khi phát hiện `chrome-devtools-mcp` trong `resolvedArgs`: tách/chèn `--workspace=` theo `workspace_mode` (`all_drives` quét `A..Z` trên `win32` qua `fs.statSync` + `cwd`, `safe_drives_plus_cwd`, `scoped`, `cwd`) không trùng lặp.
  3) Kiểm tra lock ĐỒNG BỘ (không `await` trước khi gắn `process.stdin`): bỏ qua đổi profile nếu `resolvedArgs` đã chứa `--browserUrl`/`--wsEndpoint`/`--autoConnect`. Ngược lại đọc `userDataDir` ở cả dạng `--userDataDir=<v>` lẫn 2 đối số (`--userDataDir`, `<v>` / `--user-data-dir`): POSIX kiểm tra `SingletonLock` symlink `<host>-<pid>` (`process.kill(pid, 0)`: chết -> `unlinkSync`, sống -> `locked`); Windows kiểm tra `lockfile` qua `fs.openSync(p, "r+")` (`EBUSY`/`EACCES`/`EPERM` -> `locked`, `ENOENT` -> không locked). Nếu `locked` và `isolated_when_locked` -> xóa sạch tất cả dạng `--userDataDir` rồi thêm `--isolated`. Sau bước này mới gọi `ensureUserDataDir(finalArgs)`.
  4) `buildNpxSpawnSpec` nhận `envVars = childEnv` (dùng `readEnvPath(childEnv, platform)` để tìm `npx-cli.js` trong Windows `NVM_HOME`/`NVM_SYMLINK`/`APPDATA\fnm`/`scoop\shims`/`Volta`/`ProgramFiles\nodejs`/`APPDATA\npm`), trả `shell: false` và `cwd: process.cwd()`; chỉ nhánh `wrapBatchSpawn` (`.cmd`/`.bat` trên `win32`) mới gọi `assertSafeBatchArgs`. Cả `runCavemanProxy` lẫn `runDirectProxy` truyền `cwd: spec.cwd` vào `spawn()`.
- **Hợp đồng:** Time $O(D + A)$ ($D \le 26$ ổ đĩa, $A$ số đối số), Space $O(A)$.
- **Ca góc hiểm:**

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| JSON `~/.tdq/chrome-devtools.json` hỏng | `JSON.parse` ném lỗi | Fallback cấu hình mặc định | Không crash MCP startup, log ngắn trừ `TDQ_LOG=0` |
| Có `--browserUrl` / `--wsEndpoint` / `--autoConnect` | Đối số kết nối trình duyệt ngoài | Bỏ qua chèn `--isolated` | Không bao giờ tạo lỗi `CONFLICTING_ARGS` của `chrome-devtools-mcp` |
| Dạng 2 tham số `--userDataDir <dir>` khi profile bị khóa | Lock sống phát hiện đồng bộ | Xóa cả flag lẫn giá trị `<dir>`, thêm `--isolated` | Tránh xung đột `userDataDir` + `isolated` và không tạo thư mục thừa |
| Thư mục `args` chứa `&` qua `npx-cli.js` | Tìm thấy `npx-cli.js` | Chạy `node npx-cli.js` (`shell=false`) | Miễn nhiễm metacharacter shell |
| Fallback `npx.cmd` chứa `&` | Không có `npx-cli.js` trên `win32` | Throw lỗi `Unsafe shell metacharacter` | Giữ fail-closed chống cmd.exe injection |
| Windows `lockfile` trả `ENOENT` | Tệp khóa chưa tồn tại | Coi như chưa bị khóa (`locked=false`) | Mở đúng `userDataDir` bình thường |
| `tdq mcp approve --server "a, ,b"` | Chuỗi có phần tử rỗng sau split hoặc `--project` | Thoát exit `2`, không ghi tệp | Fail-closed không lưu entry rỗng |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Tiện ích đặt một thẻ quyền riêng trong ví cá nhân của người dùng thay vì viết lên biển hiệu tòa nhà, nên sơn sửa tòa nhà vẫn không mất quyền.
- **Thuật ngữ:** Cấu hình động cá nhân là tệp thiết lập nằm ở thư mục tài khoản, sống độc lập với vòng đời nâng cấp của tiện ích.

## 4. Yêu cầu bắt buộc
- Tuân thủ `K-3`: mọi hàm mới/sửa giữ `<= 50` dòng (`cyc <= 10`, `cog <= 15`), `TDQ_LOG=0` tắt 100% stderr (`0 B`), fail-closed trên mọi nhánh bảo mật (`assertSafeBatchArgs`, `--project` write reject, corrupt policy deny), viết test red→green trước khi vá.
- Mọi tính năng mới trong `tdq_mcp_launcher.mjs` giữ tương thích ngược 100% với các unit test hiện có (`test_agy_launcher_v2.py`, `test_caveman_agy_launcher.py`, `test_install_caveman.py`).

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md`:
- `K-1` — Parity Rust/Python & 6 bề mặt đồng bộ LF tại `scanners.rs`/`v2_policy.rs`/`doc_cmd.rs` ↔ `mcp_policy.py`/`tdq_doc_server.py`, `scripts/` ↔ `plugins/tdq-workflow-agy/scripts/` và SSOT `tools/patches/agy_launchers.py`.
- `K-2` — Single-writer & `hooks.json` giữ nguyên 3 events / 5 entries.
- `K-3` — Clean Code & TDD `<= 50` LOC/fn, `TDQ_LOG=0`, fail-closed.
- `K-4` — Không viết tiếng Việt vào tầng 1-2 (`skills/`, `agents/`, machine logs/strings ngoài các chuỗi đánh dấu `i18n-allow`).
- `K-5` — Cập nhật `docs/tdq/models/registry/` (`tdq archify sync-master`) sau khi đổi module lõi.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Chế độ `all_drives` mở ổ `C:/` tiếp cận `.ssh`/`.gemini`/`.tdq` nếu web độc hại prompt injection | Cao | Ghi cảnh báo rõ trong setup & docs; luôn giữ tùy chọn hạ về `safe_drives_plus_cwd` / `scoped` qua `~/.tdq/chrome-devtools.json` hoặc CLI `tdq_setup.py` |
| `agy_launchers.py` bị tụt so với `scripts/tdq_mcp_launcher.mjs` | Cao | Cập nhật đồng bộ SSOT `tools/patches/agy_launchers.py` và thêm test kiểm tra khớp byte giữa `generate_launchers()` và `scripts/tdq_mcp_launcher.mjs` |
| Cài đặt song song user `chrome-devtools` và plugin `chrome-devtools` đụng chung profile Chrome | Trung bình | Giữ tách biệt `userDataDir` riêng của user (như `ChromeDevProfile`) với `${PLUGIN_DATA}/chrome-devtools-profile`, chỉ sync user config khi có cờ `--with-full-mcp` + backup `.bak` |

## 6. QC & Definition of Done
Ngưỡng số có đơn vị phải có `Đo trước` & `Dự phòng` (R14).
| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Bộ test launcher, caveman, installer, MCP policy (`8` files pytest) | Tất cả unit & integration tests (cũ + mới) PASS `0 failed` | `76 passed, 11 subtests passed in 4.81s` (`pytest 9.2.0` via `uv`) | Tách hàm helper hoặc khoanh vùng hồi quy từng module |
| Q2 | Bộ test Rust `tdq-dispatch` | Toàn bộ lib + bin tests PASS `0 failed`, `cargo build --release` thành công | `231 passed (lib) + 6 passed (bin) in 5.66s` | Khắc phục parity test Rust trước khi build binary |
| Q3 | Ký tự `&` trên Windows `buildSpawnSpec("npx", ...)` + fail-closed `.cmd` | Chạy `node` với đường dẫn có `&` trả `shell=false` (`PASS`), còn `.cmd` fallback vẫn ném lỗi `fail-closed` | `AMP_RESULT=FAIL` (`Unsafe shell metacharacter rejected for cmd.exe`) | Mở rộng candidate paths tìm `npx-cli.js` từ `process.execPath` |
| Q4 | Đồng bộ SSOT `agy_launchers.py` & 6 bề mặt (`sync_plugin_scripts.py --check`) | `0` drift giữa `tools/patches/agy_launchers.py`, `scripts/` và `plugins/tdq-workflow-agy/scripts/` | Trạng thái trước: `agy_launchers.py` dài `559` dòng (`v1`) lệch với `852` dòng của `.mjs` (`v2`) | Đồng bộ thẳng từ SSOT `generate_launchers()` rồi chạy sync script |
| Q5 | Multi-server `tdq mcp approve --server a,b` + parity 3 bảng phân loại | Cả Rust và Python trả cùng JSON `servers=["figma","supabase"]` và phân loại khớp 100% across 3 bảng | Trạng thái trước: lưu sai thành 1 chuỗi gộp `"figma,supabase"` (`1` phần tử) và `query` lệch tier giữa Rust/Python | Tách chuỗi sớm tại parser & đồng bộ chuẩn 3 bảng tier |
| Q6 | Sandbox 6-tier verify (`_PERSONAL_PATH_RE` rộng), i18n, ngân sách token & `<= 50` LOC/hàm | `tdq_simulate_verify` `core_gate=PASS`, `i18n_check` `0` dòng Việt ở tầng 1-2, `token_budget` `0` findings, `TDQ_LOG=0` = `0 B` stderr | `core_gate=PASS (5.283s)`, `i18n 0 findings (24 files)`, `token_budget checked=15 findings=0` | Chia nhỏ hàm và kiểm lại stderr guard từng file |

DoD: Đủ `Q1..Q6` PASS, `tdq archify sync-master` đạt `current` (`0` gaps), binary Rust cập nhật ở `bin/` + `plugins/tdq-workflow-agy/bin/`, và báo cáo HTML Dual-Surface + QC report `ultra` sẵn sàng trước khi commit.

## 7. Câu hỏi còn mở
(RỖNG — toàn bộ nhánh đã chốt tại Brief `docs/tdq/brief/2026-12-15-0014-full-mcp-access.md`.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-15-0014-full-mcp-access-preview.manifest.json -->
<!-- manifest_digest: c93e005eec90da080ee911d1a169d936d2d56d5163235e1cdb49dfce8ee246f3 -->
<!-- tdq-archify-binding:end -->