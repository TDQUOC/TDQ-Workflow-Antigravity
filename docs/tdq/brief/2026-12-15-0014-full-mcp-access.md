# BRIEF — Full MCP Access Across All Projects (v2.8.1)

Ngày: 2026-12-15 · Slug: 2026-12-15-0014-full-mcp-access · Lane: full · Work kind: build · Domain: code-build · Persona: Principal Product & Software Engineer
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Nguyên văn
"tôi muốn phương án xử lí để full quyền mcp dù ở project nào hãy check và tổng hợp lại xem đề xuất này đã xử lí đc luôn chưa?" -> "đi hướng 2 giúp tôi mở reqeust deep swarm xử lí giúp tôi nha" -> `1a 2a 3a 4 đúng` (khởi phát từ ghi chú sự cố Windows `HTTP 404` / `401 Admin` Tailscale Serve `/vlog/`, `Access denied` của `chrome-devtools-mcp` sau khi chuyển workspace sang `E:\`, bẫy đường dẫn chứa `&`, mất cấu hình sau `install.py`, đụng lockfile đa cửa sổ, giới hạn 64 ký tự và parity `tdq mcp approve`).

## Hiểu & kiến thức
| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tools/patches/agy_launchers.py` | `Grep` + `LSP` + Swarm `#92` | SSOT `agy_launchers.py` đè `.mjs` khi build; bổ sung đọc `~/.tdq/chrome-devtools.json` (`all_drives`, `isolated_when_locked`), Windows Node/npx lookup, chỉ check `&` trong nhánh `.cmd`/`.bat` và truyền `spec.cwd` cho cả Caveman lẫn Direct |
| `scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py` | `Grep` + `read_file` + Swarm `#91` | Thay thế luồng legacy `~/.claude.json` bằng quản lý `~/.tdq/chrome-devtools.json`, sync `~/.gemini/config/mcp_config.json` (`--memoryDebugging` an toàn), kiểm tra/dọn stale lockfile và mở rộng `antigravity-cli` `trustedWorkspaces` |
| `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py` | `Grep` + `read_file` + Swarm `#91` | Bảo toàn thiết lập Chrome MCP khi cài/update plugin mà giữ nguyên `mcp_config.json` portable vượt `_PERSONAL_PATH_RE`; tích hợp scan/apply và chẩn đoán Windows Tailscale proxy vào `tdq_setup.py` |
| `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`, `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json` | `LSP` + `Grep` + Swarm `#93` | Hỗ trợ `tdq mcp approve --server a,b` đa server (Rust + Python parity); đồng bộ phân loại tool Chrome mở rộng giữa `v2_policy.rs` và `mcp-policy.default.json` |
| `scripts/tdq_doc_server.py`, `plugins/tdq-workflow-agy/scripts/tdq_doc_server.py`, `hooks/rust/tdq-dispatch/src/cli/doc_cmd.rs` | `Grep` + `read_file` + Swarm `#91` | Bổ sung chế độ chẩn đoán & gợi ý/phục vụ Windows Local HTTP Proxy (`127.0.0.1`) thay `Path` mount khi `tailscale serve` thiếu quyền Local Admin |
| `tests/test_agy_launcher_v2.py`, `tests/test_caveman_agy_launcher.py`, `tests/test_install_caveman.py`, `tests/test_install_agy_v2.py`, `tests/test_mcp_policy_v2.py`, `tests/test_tdq_mcp_full_access.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs` | `Grep` + baseline run | Khóa TDD red→green cho từng yêu cầu `M1..Mn`, parity Rust/Python, Windows path `&`, lockfile fallback và build portability |

- Thiết kế đã chốt: tách cấu hình quyền/tính năng Chrome MCP sang tệp user-level `~/.tdq/chrome-devtools.json` (`workspace_mode: "all_drives"`, `profile_mode: "isolated_when_locked"`) để `tdq_mcp_launcher.mjs` inject lúc chạy mà `mcp_config.json` của plugin vẫn giữ nguyên portable; giữ tên server `chrome-devtools` trên plugin (`<= 27` ký tự cho 63 tool không drop) và bật `--memoryDebugging` tại user-level `~/.gemini/config/mcp_config.json` (prefix 20 ký tự, đủ 14/14 tool memory). Xem chi tiết tại `docs/tdq/research/2026-12-15-0014-full-mcp-access.md`.

### Năng lực dùng được
| Kỹ năng | Nguồn | Phán quyết | Lý do / Dùng làm gì |
|---|---|---|---|
| `chrome-devtools` | `plugin:chrome-devtools-plugin` | `DÙNG` | Đối chiếu schema/flag thực tế của `chrome-devtools-mcp v1.16.0` và kiểm thử cấu hình user-level |
| `plugin` | `builtin` | `DÙNG` | Kiểm chuẩn gói `tdq-workflow-agy` (`agy plugin validate --strict`) và tránh cảnh báo/drift manifest |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` | `plugin:tdq-workflow-agy` | `NỀN` | Quy trình mở rộng Deep Path, Spec, Plan, Setup và QC Ultra của TDQ Workflow |
| 27 kỹ năng còn lại (`mcp-app-development`, `a11y-debugging`, `finance-quant`, ...) | `builtin` / `plugin` | `KHÔNG` | khác lĩnh vực |

### Phạm vi đã chốt
- B3 & Archetype (`L3, A3 pipeline-cli`):
  - **Core Ask (`Now`):** `~/.tdq/chrome-devtools.json` + `tdq_mcp_launcher.mjs` mặc định `all_drives` + `isolated_when_locked` + giữ cấu hình qua mọi lần update plugin; sửa lỗi `&` trong đường dẫn Windows; giữ tên `chrome-devtools` + bật `--memoryDebugging` tại user-level.
  - **MVP+ Recommended (`Now`):** `[H|S|M]` Đồng bộ SSOT `tools/patches/agy_launchers.py` (`v2.8.x`) để không bị `build_agy_plugin.py` ghi đè; `[H|S|L]` `tdq mcp approve --server s1,s2` đa server + đồng bộ `v2_policy.rs`; `[M|S|L]` `tdq_setup.py` + `install.py` cấu hình `trustedWorkspaces` + dọn stale Chrome locks + hỗ trợ Windows Tailscale `127.0.0.1` HTTP proxy.
  - **Deferred & Rabbit Holes (`Later`):** Tự động gắn ổ mạng UNC `\\wsl.localhost\...` (trừ khi user khai báo trong `workspaces` của `~/.tdq/chrome-devtools.json`), đổi tên server plugin xuống `<= 8` ký tự (đã loại ở `2A` vì phá tương thích tên tool).
- Mặt CHỌN: Full quyền mọi ổ đĩa (`1A all_drives`), giữ tương thích 64-char (`2A`), tự fallback `--isolated` khi profile bị giữ khóa (`3A`), mở rộng `tdq mcp approve`, `tdq_setup`, `trustedWorkspaces`, `tdq_doc_server` (`4 đúng`).
- Mặt LOẠI: Không đổi tên server `chrome-devtools` trong `plugins/tdq-workflow-agy/mcp_config.json`; không dùng `--allowUnrestrictedPaths`; không chèn đường dẫn cá nhân vào gói plugin đóng gói; không tự bật `tailscale funnel` công khai hay `mcp_quarantine_enabled=false`.
- Bối cảnh: Repo `TDQ-Workflow-Antigravity` (`AGY-Native v2.8.0`), đa nền tảng Windows (Python `py -3`, Node `npx-cli.js`, ổ `C:`/`D:`/`E:` + ký tự `&`) và macOS/Linux; ngưỡng `<= 50` LOC/hàm (`K-3`), 0 drift 6 bề mặt (`K-1`).
- Mức đầu tư suy ra: `đầy đủ` (`muc_qc=ultra`, `L3`) — vì chạm trực tiếp ranh giới bảo mật hệ thống tệp (`C:/` trong `all_drives`), command batch injection (`assertSafeBatchArgs`), hook policy `PreToolUse` và CLI Rust/Python.

### Giả định & Bẫy
- **Rủi ro đã chấp nhận từ `1A (all_drives)`:** Bật mặc định mở toàn bộ ổ `C:/`, `D:/`, `E:/`... cho `chrome-devtools-mcp` giúp mọi project (kể cả upload tệp ngoài `cwd` trên `C:/`) không bao giờ vướng `Access denied`, nhưng đổi lại browser MCP về lý thuyết có quyền đọc tới `C:\Users\<user>\.ssh`, `.gemini`, `.tdq\secrets.env` nếu trang web độc hại thực hiện prompt injection. Người dùng vẫn có thể hạ về `"workspace_mode": "safe_drives_plus_cwd"` hoặc `"scoped"` trong `~/.tdq/chrome-devtools.json`.
- **Bẫy SSOT `agy_launchers.py`:** `tools/build_agy_plugin.py:652` gọi `agy_launchers.generate_launchers(stage)` bằng mã nguồn `MCP_LAUNCHER_MJS` nằm trong `tools/patches/agy_launchers.py` (hiện đang tụt lại bản `v1`). Phải đồng bộ `agy_launchers.py` với `scripts/tdq_mcp_launcher.mjs` (`v2`) nếu không mọi bản build mới sẽ mất tính năng.
- **Bẫy ký tự `&` trên Windows (`assertSafeBatchArgs`):** Chỉ được phép bỏ qua `assertSafeBatchArgs` khi thực sự spawn qua `node npx-cli.js` (`shell: false`) hoặc POSIX; nhánh fallback `wrapBatchSpawn` (`cmd.exe /d /s /c` cho `.cmd`/`.bat` trên Windows) BẮT BUỘC giữ nguyên `assertSafeBatchArgs` fail-closed để chặn command injection.
- **Bẫy `DevToolsActivePort` vs `--isolated`:** Trong `chrome-devtools-mcp`, `userDataDir` và `isolated` xung đột cứng (`CONFLICTING_ARGS`); khi fallback `--isolated`, launcher phải loại bỏ `--userDataDir=...` khỏi `args` trước khi thêm `--isolated`. Chỉ tự động dọn `SingletonLock` khi xác nhận PID đã chết (`kill(pid, 0) == ESRCH`), không xóa lock của Chrome đang sống.
- **Bẫy Windows `tailscale serve`:** `Path` handler trên Windows bắt buộc Windows Local Admin (`401`), chỉ hướng dẫn/chẩn đoán và dùng `127.0.0.1:<port>` loopback proxy ở user-space; không tự động leo thang UAC hay bật `tailscale funnel`.

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã đối chiếu `chrome-devtools-mcp v1.16.0` và tài liệu chính thức `tailscale serve` Windows (`docs/tdq/research/2026-12-15-0014-full-mcp-access.md`) |
| Interview | BỎ | Đã phỏng vấn Vòng 1 chat (`1a 2a 3a 4 đúng`) và dùng miễn `--no-ask-reason followup` do Stop hook chưa ghi lượt |
| QC độc lập (agent) | CÓ | Bắt buộc ở mức `ultra` (`L3`: security boundary + Rust/Python CLI + launcher + installer) |

## Hỏi đáp
<!-- interview-skip: followup — Round 1 plain-chat discovery (1a 2a 3a 4 đúng) completed verbatim below; Stop hook kept analyze_chat_turns=0 on Antigravity PLANNER_RESPONSE transcript schema -->
- Round 1 (`2026-12-15T00:16:00+07:00`):
  1. Phạm vi mặc định `~/.tdq/chrome-devtools.json` (`1A all_drives` vs `1B safe_drives_plus_cwd`) -> User chọn **`1a`** -> Chốt `workspace_mode: "all_drives"` mặc định, mở trọn mọi ổ đang có + `cwd` (đã ghi rõ rủi ro `.ssh`/`.tdq` trên `C:` vào `### Giả định & Bẫy`), hỗ trợ tùy chỉnh `safe_drives_plus_cwd` / `scoped` trong config user-level.
  2. Giới hạn 64 ký tự `tdq-workflow-agy_chrome-devtools` (`2A giữ tên + user-level memoryDebugging` vs `2B đổi tên <= 8 ký tự`) -> User chọn **`2a`** -> Giữ nguyên server name `chrome-devtools` trong plugin (`0` breaking changes, `0` tool bị drop ở chế độ plugin), cấu hình thêm `--memoryDebugging` tại user-level `~/.gemini/config/mcp_config.json`.
  3. Chiến lược đa cửa sổ Chrome profile (`3A isolated_when_locked` vs `3B luôn --isolated`) -> User chọn **`3a`** -> Giữ `--userDataDir` để giữ cookie ở cửa sổ chính, tự phát hiện lock đang sống để chuyển sang `--isolated` (gỡ `--userDataDir`) cho cửa sổ song song.
  4. Giả định phạm vi (4a `tdq mcp approve` đa server + `v2_policy.rs`, 4b `tdq_setup.py`/`install.py` cấu hình `trustedWorkspaces` & dọn stale lock, 4c `tdq_doc_server.py`/`tdq_setup.py` hỗ trợ Windows Tailscale proxy) -> User chọn **`4 đúng`** -> Đưa toàn bộ vào phạm vi build `§1c` & `§2`.
