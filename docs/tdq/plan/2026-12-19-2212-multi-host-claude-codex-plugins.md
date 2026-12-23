# PLAN — Hỗ trợ đầy đủ Claude Code (`claude-plugin`) & Codex CLI (`codex-plugin`) kèm Add-on & `tdq-setup`

Ngày: 2026-12-19 · Spec: ../spec/2026-12-19-2212-multi-host-claude-codex-plugins.md (bản 1.2, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent (MẶC ĐỊNH lúc duyệt nếu bạn không đổi; bạn được đổi sang `--mode main` lúc duyệt)
Trạng thái plan: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Kế hoạch chia `11` đầu việc thành `5` đợt để vừa làm nhanh gọn vừa giữ an toàn cho lõi hệ thống đang chạy. Ba đợt đầu tách luồng song song rõ ràng giữa lõi xử lý sự kiện, bộ chạy công cụ chung, bộ sinh một nguồn, hai gói plugin mới và trình cài đặt đa nền tảng. Hai đợt cuối mới hợp nhất đóng gói nhị phân cho bốn hệ điều hành, cập nhật sơ đồ tổng thể và kiểm định chéo mức cao nhất trên macOS lẫn máy Windows từ xa.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`flash` cho explorer, `inherit` cho implementer/QC; không bật `/swarm` trừ khi user yêu cầu rõ).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T2.1`, `T2.2`, `T3.1`) | `tdq-implementer` (nhánh cô lập) | `inherit` | `high` | Chạy song song bằng `Workspace: branch`, tách biệt hoàn toàn vùng file |
| `implement` (`T1.1`, `T1.2`, `T3.2`, `T3.3`, `T4.1`) | Leader (`tu_lam` theo luật `mcp`/`file-luat`) | `inherit` | `high` | Giữ trên Leader vì chạm `hooks/`, `plugins/`, `skills/`, `.agents/`, `CLAUDE.md`/`AGENTS.md` hoặc dùng MCP |
| `explore` (tra cứu ký hiệu / schema khi cần) | `tdq-explorer` | `flash` | `medium` | Chỉ đọc mã và đối chiếu hợp đồng; nâng mức khi gặp lỗi lạ |
| `implement` (`T5.1..T6.2`) | Leader trên nhánh `feat` | `inherit` | `high` | Biên dịch đủ `4` hệ điều hành, kiểm `5` thư mục `bin/`, Archify và test 2 máy |
| `qc / audit` (Mức `ultra`) | `tdq-qc-tester` + `tdq-reviewer` | `inherit` | `xhigh` | Kiểm định độc lập toàn bộ yêu cầu và rà lỗi bảo mật cuối |
| `report` (Tổng hợp & HTML) | Leader | `inherit` | `medium` | Xuất báo cáo hai vùng, Archify HTML và mở xem qua Tailscale |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c` và bản xem trước Archify HTML đang hiệu lực:
- **Trước:** Hệ thống chỉ phục vụ đầy đủ cho Antigravity; lõi xử lý chưa hiểu giao thức mới của Codex, lớp chạy chung còn gắn cứng đường dẫn cũ, trình cài đặt hay bị nhánh mặc định chiếm luồng và chưa có hai thư mục phân phối chuẩn cho Claude Code hay Codex.
- **Sau:** Toàn bộ nhân xử lý, lớp tìm kiếm ba tầng, các add-on mở rộng, bộ sinh từ một nguồn và trình cài đặt đều hỗ trợ tự nhiên cả ba công cụ, giữ nguyên ổn định cho Antigravity, giữ nguyên các thư mục cũ và không rò dữ liệu nhạy cảm.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Tuân thủ Hiến chương `K-1..K-5` (`docs/kien-truc.md`: parity Rust <-> Python, một nguồn chân lý tại `scripts/` đồng bộ LF sang `3` plugin, `<= 50` dòng/hàm, `TDQ_LOG=0` ra `0 B` stderr, `K-4` ngân sách `plugins/tdq-workflow-agy/`, `0` secret/IP riêng/`/Users/` cứng, giữ `claude-export/`, `portable_src/`, `.claude/settings.json`).

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `HostKind::Codex`, `to_codex_json`, `is_plugin_install_root`, `is_graphify_excluded_rel` | `hooks/rust/tdq-dispatch/src/protocol.rs`, `main.rs`, `cli/mod.rs` (`T1.1`) | `events/*` (`T1.2`), `tests/`, `T5.1` |
| `apply_patch` parser, `MultiEdit`, `mcp__plugin_*`, Rust `SessionStart`/`Stop` fast-path | `hooks/rust/tdq-dispatch/src/events/*` (`T1.2`) | `T3.2`, `T3.3`, `T5.1`, `T6.2` |
| `PLUGIN_ROOT`/`CLAUDE_PLUGIN_ROOT`/`CODEX_PLUGIN_ROOT` & `tdq_hook_exec.mjs` | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_hook_exec.mjs` (`T2.1`) | `T3.1`, `T3.2`, `T3.3`, `T4.1` |
| Bộ add-on `--host` & TOML/JSON (`caveman`, `lsp`, `devtool`, `rust_cli`, `rtk`, `i18n`) | `scripts/{caveman_config,tdq_lsp,tdq_devtool_mcp,tdq_rust_cli,rtk_integration,i18n_check}.py` (`T2.2`) | `T3.1`, `T4.1`, `T6.2` |
| Nguồn chuẩn `K-1`, `build_multi_host_plugins.py` & `sync_plugin_scripts.py --check` | `docs/kien-truc.md`, `tools/build_multi_host_plugins.py`, `tools/patches/multi_host_templates.py` (`T3.1`) | `T3.2`, `T3.3`, `T5.1`, `T6.2` |
| Gói `claude-plugin/` & đồng bộ `plugins/tdq-workflow-agy/` | `claude-plugin/`, `plugins/tdq-workflow-agy/` (`T3.2`) | `T5.1`, `T6.2` |
| Gói `codex-plugin/`, `.agents/plugins/marketplace.json` & `codex-agents/*.toml` | `codex-plugin/`, `.agents/plugins/marketplace.json` (`T3.3`) | `T4.1` runtime / `T5.1` |
| Đa host `tdq_setup_hosts.py`, `tdq_setup.py --host`, `SKILL.md` & `install.py` | `scripts/tdq_setup_hosts.py`, `scripts/tdq_setup.py`, `install.py` (`T4.1`) | `T3.2`, `T3.3`, `T6.1`, `T6.2` |
| `4/4` nhị phân trên `5` thư mục `bin/`, Archify Master & test 2 máy | `bin/`, `prebuilt/`, `*/bin/`, `docs/tdq/models/`, `docs/architecture/` (`T5.1`) | `T6.1`, `T6.2` |

## P1 — Lõi Rust `tdq-dispatch` đa host
- [x] **T1.1** (e20m) Mở rộng `HostKind::Codex`, `to_codex_json`, `is_plugin_install_root` và loại trừ `claude-plugin`/`codex-plugin` — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked protocol`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` đầu ra cho `HostKind::Agy` và hành vi chặn đường dẫn nhạy cảm
  - Chạm: `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`
  - Cần: `Không`
  - Giao tiếp: Consumes: Wire schema `codex 0.179.0` & `claude 2.1.352` (`Spec §3c`) | Produces: `HostKind::Codex`, `to_codex_json`, `to_claude_json`, `is_plugin_install_root`, `is_graphify_excluded_rel`
  - Neo & Công cụ: Edit `hooks/rust/tdq-dispatch/src/protocol.rs` tại `HostKind`, `to_claude_json`; `hooks/rust/tdq-dispatch/src/main.rs` tại `is_plugin_install_root`; `hooks/rust/tdq-dispatch/src/cli/mod.rs` tại `is_graphify_excluded_rel`
  - Trước → Sau: Chỉ có `Agy`/`Claude`, `to_claude_json` sót `CommandLine`, root plugin không nhận `.claude-plugin`/`.codex-plugin` → đủ `3` host chuẩn schema `additionalProperties: false`
  - Tiêu chí chấp nhận (EARS): KHI nhận `--host codex` hoặc `CODEX_THREAD_ID`, HỆ THỐNG PHẢI trả JSON khớp schema `codex 0.179.0`, bỏ `permissionDecision` khi không có `updatedInput`, và xóa `CommandLine` khỏi `updatedInput`
  - Logic cốt lõi: Thêm `HostKind::Codex` + `to_codex_json` cho `SessionStart`/`PreToolUse`/`Stop`; mở rộng `is_plugin_install_root` & `is_graphify_excluded_rel` cho `.claude-plugin`/`.codex-plugin`
  - Ca góc hiểm & Assert: `PreToolUse` chỉ tiêm `additionalContext` không được chứa `"permissionDecision": "allow"`, `Stop` block phải có `reason` khác rỗng · `assert cmd_only == true`
  - Dùng: `tdq-workflow-agy_lsp` (mcp)
    - Để: Kiểm tra toàn bộ điểm gọi `HostKind` và `to_json_for_host` trước bước đỏ | Ra: Bản đồ caller Rust sạch cảnh báo | Kiểm: `cargo test --locked protocol` PASS | Không dùng cho: Không chỉnh logic `pre_tool_use` của `T1.2`
  - Dùng: `tdq-deep`
    - Để: Đối chiếu chuẩn phân lớp SDD 2.0 khi mở rộng `HostKind::Codex` | Ra: Mã lõi Rust `protocol/main/cli` sạch cảnh báo | Kiểm: `cargo test --locked protocol` PASS | Không dùng cho: Không tự mở rộng phạm vi ngoài `M1`

- [x] **T1.2** (e25m) Chuẩn hóa `apply_patch`, `MultiEdit`, `mcp__plugin_*` và mở fast-path Rust `SessionStart`/`Stop` cho Claude/Codex — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§1c#M1` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `261` unit + `6` integration test cũ trên `HostKind::Agy`
  - Chạm: `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/guards.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mcp_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/v2_policy.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/tests.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `HostKind::Codex` (`T1.1`) | Produces: Normalized `apply_patch`/`MultiEdit`/`mcp__plugin_*` guards + Rust `SessionStart`/`Stop`
  - Neo & Công cụ: Edit `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mod.rs` tại `dispatch_v2_by_tool_name`; `hooks/rust/tdq-dispatch/src/events/pre_tool_use/mcp_policy.rs` tại `extract_mcp_server_and_tool`; `hooks/rust/tdq-dispatch/src/events/session_start.rs` tại `can_run_rust_session_start`
  - Trước → Sau: Thiếu `MultiEdit`/`apply_patch`, `mcp__plugin_*` hiểu sai tên server, `SessionStart` Claude/Codex rớt `{}` → đủ guard thống nhất và fast-path Rust sạch
  - Tiêu chí chấp nhận (EARS): KHI nhận `apply_patch` đa tệp hoặc `mcp__plugin_<p>_<s>__<t>`, HỆ THỐNG PHẢI kiểm tra từng đường dẫn fail-closed và bóc đúng tên server `<s>`
  - Logic cốt lõi: Parser 4 loại header `apply_patch`, nhận `MultiEdit`/`NotebookEdit`/`shell`/`exec_command`/`request_user_input`/`spawn_agent`, bỏ chặn `host != Agy` ở `SessionStart`/`Stop`
  - Ca góc hiểm & Assert: `apply_patch` rỗng/sai định dạng bị từ chối fail-closed · `assert server == "lsp"` khi phân giải `mcp__plugin_tdq_lsp__find_references`
  - Dùng: `tdq-workflow-agy_lsp` (mcp)
    - Để: Kiểm tham chiếu `handle_pre_tool_use_with_options` và `can_run_rust_session_start` | Ra: Bộ handler & unit tests cho 3 host | Kiểm: `cargo test --locked` PASS 100% | Không dùng cho: Không tự build nhị phân release (để `T5.1`)

## P2 — Lớp chạy MCP, Hook Executor & Add-on chung
- [x] **T2.1** (e15m) Tổng quát hóa `tdq_mcp_launcher.mjs` và tạo bộ chọn nhị phân đa HĐH `tdq_hook_exec.mjs` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_mcp_launcher.py tests/test_agy_launcher_v2.py`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` cơ chế 1 proxy Caveman, bọc Chrome Keychain macOS và `TDQ_LOG=0`
  - Chạm: `scripts/tdq_mcp_launcher.mjs`
  - Sinh ra: `scripts/tdq_hook_exec.mjs`, `tests/test_multi_host_mcp_launcher.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: Biến môi trường `PLUGIN_ROOT`/`CLAUDE_PLUGIN_ROOT`/`CODEX_PLUGIN_ROOT` & `PLUGIN_DATA` | Produces: Cross-host MCP launcher & `tdq_hook_exec.mjs`
  - Neo & Công cụ: Edit `scripts/tdq_mcp_launcher.mjs` tại `defaultPluginDataDir`; tạo `scripts/tdq_hook_exec.mjs` tự chọn `tdq-dispatch-<os>-<arch>`
  - Trước → Sau: Khóa placeholder vào một biến môi trường đơn và `hooks.json` khó dùng chung 3 HĐH → giải mã đồng bộ 3 host + launcher Node `< 50` dòng
  - Tiêu chí chấp nhận (EARS): KHI chạy dưới `Antigravity`, `Claude Code` hoặc `Codex`, HỆ THỐNG PHẢI phân giải đúng gốc plugin/data và gọi đúng nhị phân OS/arch
  - Logic cốt lõi: Thứ tự tìm gốc `PLUGIN_ROOT -> CLAUDE_PLUGIN_ROOT -> CODEX_PLUGIN_ROOT -> thư mục cha`, thay cả 4 placeholder root/data, tránh lỗi symlink `tdq` mode
  - Ca góc hiểm & Assert: Thư mục lock Chrome hay đường dẫn có khoảng trắng vẫn mở được, `TDQ_LOG=0` ra `0 B` stderr · `assert resolved_root == plugin_dir`
  - Dùng: `agy-customizations`
    - Để: Đối chiếu đường dẫn plugin root/data chuẩn giữa Antigravity, Claude và Codex | Ra: `tdq_mcp_launcher.mjs`, `tdq_hook_exec.mjs` & tests | Kiểm: `pytest` xanh 100% | Không dùng cho: Không sửa cấu hình người dùng

- [x] **T2.2** (e20m) Nâng cấp toàn bộ add-on (`LSP`, `Caveman`, `DevTools`, `Rust CLI`, `RTK`, `i18n`) hỗ trợ 3 host và TOML — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_addons.py tests/test_caveman_setup.py`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ quy ước đọc JSON Antigravity hiện hữu và danh sách cờ `tdq` cũ
  - Chạm: `scripts/caveman_config.py`, `scripts/tdq_lsp.py`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py`, `scripts/i18n_check.py`
  - Sinh ra: `tests/test_multi_host_addons.py`
  - Cần: `Không`
  - Giao tiếp: Consumes: Đường dẫn cấu hình Antigravity JSON, Claude JSON và Codex TOML | Produces: Multi-host TOML/JSON adapters & project scan excludes
  - Neo & Công cụ: Edit `scripts/caveman_config.py` tại `wrap_mcp_config`; `scripts/tdq_devtool_mcp.py` tại `sync_chrome_devtools_config`; `scripts/tdq_rust_cli.py` tại `resolve_rust_cli_binary`; `scripts/tdq_lsp.py`; `scripts/rtk_integration.py`; `scripts/i18n_check.py` tại `scan_file`
  - Trước → Sau: Add-on chỉ ghi `~/.gemini/config/mcp_config.json`, thiếu TOML Codex, chưa loại trừ `claude-plugin`/`codex-plugin` → đọc/ghi chuẩn JSON + TOML theo `--host`
  - Tiêu chí chấp nhận (EARS): KHI truyền `--host codex` hoặc `claude`, HỆ THỐNG PHẢI cập nhật đúng cấu hình JSON/TOML bảo toàn comment và giữ sạch quét LSP/i18n
  - Logic cốt lõi: Thêm TOML section/server updater thuần Python `3.9+` không cần thư viện ngoài, loại `claude-plugin`/`codex-plugin` khỏi quét mã nguồn dự án, hỗ trợ 3 manifest plugin
  - Ca góc hiểm & Assert: Chạy wrap/sync trên `~/.codex/config.toml` đang có section khác vẫn giữ nguyên phần còn lại · `assert toml_sections_preserved == True`
  - Dùng: `tdq-setup`
    - Để: Bảo đảm mọi add-on hoạt động đồng nhất khi được gọi từ trình cài đặt đa host | Ra: 6 script add-on đa nền tảng & tests | Kiểm: `pytest` xanh 100% | Không dùng cho: Không ghi file cấu hình thật của user khi chạy test

## P3 — Bộ sinh một nguồn (`M5`) & 2 Gói Plugin Mới (`M3`, `M4`)
- [x] **T3.1** (e20m) Thống nhất `K-1`, cập nhật `sync_plugin_scripts.py` + `build_agy_plugin.py` và tạo `build_multi_host_plugins.py` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_builder.py tests/test_build_patches_v25.py`
  - Req: `§1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` logic dự phòng dưới cờ `--legacy-upstream` và không phá cấu trúc `plugins/tdq-workflow-agy/`
  - Chạm: `docs/kien-truc.md`, `scripts/sync_plugin_scripts.py`, `tools/build_agy_plugin.py`
  - Sinh ra: `tools/patches/multi_host_templates.py`, `tools/build_multi_host_plugins.py`, `tests/test_multi_host_builder.py`
  - Cần: `T2.1`, `T2.2`
  - Giao tiếp: Consumes: Shared runtime scripts (`T2.1`, `T2.2`) & manifest allowlist | Produces: Updated `K-1` SSOT contract, 3-plugin LF parity checker, multi-host bundle generator CLI
  - Neo & Công cụ: Edit `scripts/sync_plugin_scripts.py` tại `check_parity` và `sync_all`; `tools/build_agy_plugin.py` tại `build`; tạo `tools/build_multi_host_plugins.py` (kèm `--verify-bins` kiểm `5` thư mục `bin/`)
  - Trước → Sau: `K-1` và `cli_fixes_a/b` gây rủi ro ghi ngược bản `scripts/` → `scripts/` là nguồn duy nhất sinh ra `3` plugin, `cli_fixes_a/b` lùi sau `--legacy-upstream`
  - Tiêu chí chấp nhận (EARS): KHI chạy `build_multi_host_plugins.py` `2` lần liên tiếp hoặc `--verify-bins`, HỆ THỐNG PHẢI tạo cây tệp LF khớp từng byte (`hash1 == hash2`) ở cả `3` gói plugin và kiểm khớp `SHA256SUMS` đủ `5` thư mục `bin/`
  - Logic cốt lõi: Cập nhật `K-1` trong `docs/kien-truc.md`, mở rộng `sync_plugin_scripts.py --check` kiểm cả `claude-plugin/scripts/` và `codex-plugin/scripts/`, tách template adapter sang `multi_host_templates.py`
  - Ca góc hiểm & Assert: Chạy `build_multi_host_plugins.py --check` phát hiện ngay nếu có 1 byte `CRLF` hoặc lệch file · `assert run1_digest == run2_digest`
  - Dùng: `plugin`
    - Để: Chuẩn hóa quy tắc ánh xạ manifest và cấu trúc đóng gói 3 gói plugin | Ra: Bộ sinh một nguồn `tools/build_multi_host_plugins.py` | Kiểm: `pytest` & `sync_plugin_scripts.py --check` PASS | Không dùng cho: Không tự sửa cấu hình cá nhân
  - Dùng: `migrate-agent-settings`
    - Để: Ánh xạ chéo hooks, rules và subagents giữa Antigravity, Claude và Codex | Ra: Template adapter chuẩn hóa `tools/patches/multi_host_templates.py` | Kiểm: `test_multi_host_builder.py` PASS | Không dùng cho: Không tự cài trực tiếp sang `~/.claude` hay `~/.codex`

- [x] **T3.2** (e20m) Sinh gói `claude-plugin/` chuẩn Claude Code & đồng bộ `plugins/tdq-workflow-agy/` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_claude_plugin_bundle.py tests/test_agy_v2_budget.py && claude plugin validate --strict --json claude-plugin/`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` ngân sách `K-4` (`AGENTS <= 2,150 B`, `rules <= 9,200 B`, `always_on <= 5,000 B`) của `plugins/tdq-workflow-agy/`
  - Chạm: `plugins/tdq-workflow-agy/manifest.json`, `plugins/tdq-workflow-agy/skills/tdq-setup/SKILL.md`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/scripts/caveman_config.py`, `plugins/tdq-workflow-agy/scripts/tdq_lsp.py`, `plugins/tdq-workflow-agy/scripts/tdq_devtool_mcp.py`, `plugins/tdq-workflow-agy/scripts/tdq_rust_cli.py`, `plugins/tdq-workflow-agy/scripts/rtk_integration.py`, `plugins/tdq-workflow-agy/scripts/tdq_setup.py`
  - Sinh ra: `plugins/tdq-workflow-agy/scripts/tdq_hook_exec.mjs`, `plugins/tdq-workflow-agy/scripts/tdq_setup_hosts.py`, `claude-plugin/.claude-plugin/plugin.json`, `claude-plugin/hooks/hooks.json`, `claude-plugin/.mcp.json`, `claude-plugin/CLAUDE.md`, `claude-plugin/tdq-config.json`, `claude-plugin/README.md`, `claude-plugin/skills/**`, `claude-plugin/skills/tdq-deep/SKILL.md`, `claude-plugin/agents/**`, `claude-plugin/agents/tdq-reviewer.md`, `claude-plugin/scripts/**`, `claude-plugin/scripts/tdq_hook_exec.mjs`, `tests/test_claude_plugin_bundle.py`
  - Cần: `T1.2`, `T3.1`, `T4.1`
  - Giao tiếp: Consumes: Multi-host bundle generator & setup (`T3.1`, `T4.1`) | Produces: Strict Claude plugin bundle & synced Antigravity bundle
  - Neo & Công cụ: Gọi `build_multi_host_plugins.py --target agy --target claude` sinh `.claude-plugin/plugin.json`, `hooks/hooks.json`, `CLAUDE.md`, `5` skill & `4` agent (`tdq-reviewer.md`)
  - Trước → Sau: Chưa có thư mục `claude-plugin/` ở gốc và `claude plugin validate` trả manifest rỗng → gói `claude-plugin/` đạt `success: true`, `0` lỗi/cảnh báo
  - Tiêu chí chấp nhận (EARS): KHI chạy `claude plugin validate --strict --json claude-plugin/`, HỆ THỐNG PHẢI trả `"success": true` với `tdq-reviewer.md` khóa chỉ đọc chặt
  - Logic cốt lõi: Khai báo `tools: [Read, Grep, Glob]` + `disallowedTools: [Edit, Write, MultiEdit, NotebookEdit, Bash]` + `permissionMode: plan`, dùng `tdq_hook_exec.mjs` trong `hooks/hooks.json`
  - Ca góc hiểm & Assert: Không làm phình ngân sách `plugins/tdq-workflow-agy/` và không ghi đè `<project>/CLAUDE.md` · `assert validate_json["success"] is True`
  - Dùng: `agy-customizations`
    - Để: Bảo đảm cấu trúc plugin Claude Code và phân quyền frontmatter chuẩn | Ra: Toàn bộ gói `claude-plugin/` & sync Antigravity | Kiểm: `claude plugin validate --strict --json` + `test_agy_v2_budget.py` PASS | Không dùng cho: Không tự đóng gói nhị phân vào `bin/`

- [x] **T3.3** (e20m) Sinh gói `codex-plugin/` chuẩn Codex `0.179.0`, `.agents/plugins/marketplace.json` & `codex-agents/*.toml` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_codex_plugin_bundle.py`
  - Req: `§1c#M4` · Ngoài phạm vi: `CẤM` thêm trường `agents` vào `plugin.json` (do `RawPluginManifest` không nạp trường này)
  - Sinh ra: `codex-plugin/.codex-plugin/plugin.json`, `codex-plugin/plugin.json`, `codex-plugin/hooks.json`, `codex-plugin/.mcp.json`, `codex-plugin/config.toml.template`, `codex-plugin/AGENTS.md`, `codex-plugin/tdq-config.json`, `codex-plugin/README.md`, `codex-plugin/skills/**`, `codex-plugin/skills/tdq-deep/SKILL.md`, `codex-plugin/codex-agents/**`, `codex-plugin/codex-agents/tdq-reviewer.toml`, `codex-plugin/scripts/**`, `codex-plugin/scripts/tdq_hook_exec.mjs`, `.agents/plugins/marketplace.json`, `tests/test_codex_plugin_bundle.py`
  - Cần: `T1.2`, `T3.1`, `T4.1`
  - Giao tiếp: Consumes: Multi-host bundle generator & setup (`T3.1`, `T4.1`) | Produces: Codex `0.179.0` plugin bundle & marketplace catalog
  - Neo & Công cụ: Gọi `build_multi_host_plugins.py --target codex` sinh `RawPluginManifest`, `hooks.json`, `.mcp.json`, `AGENTS.md`, `codex-agents/*.toml` & `marketplace.json`
  - Trước → Sau: Chưa có gói Codex hay danh mục marketplace → đủ gói `codex-plugin/` khớp Draft-07 schema `0.179.0` kèm `tdq-reviewer.toml` `read-only`
  - Tiêu chí chấp nhận (EARS): KHI nạp qua `marketplace.json` hoặc kiểm schema `codex 0.179.0`, HỆ THỐNG PHẢI hợp lệ `RawPluginManifest`, `AGENTS.md <= 32 KiB` và `codex-agents/*.toml` chuẩn
  - Logic cốt lõi: Tách subagent `.toml` ra `codex-agents/` để `tdq-setup` cài sang `~/.codex/agents/` kèm `multi_agent_v2 = true`; đặt biến môi trường chuẩn `${PLUGIN_ROOT}` / `${PLUGIN_DATA}`
  - Ca góc hiểm & Assert: Template cấu hình không chứa bất kỳ khóa hay IP thật nào, `tdq-reviewer.toml` khóa `sandbox_mode = "read-only"` · `assert len(agents_md.encode()) <= 32768`
  - Dùng: `plugin`
    - Để: Kiểm tra đúng chuẩn `RawPluginManifest` và danh mục `.agents/plugins/marketplace.json` | Ra: Gói `codex-plugin/` hoàn chỉnh | Kiểm: `test_codex_plugin_bundle.py` & `codex plugin marketplace` PASS | Không dùng cho: Không tự bật `multi_agent_v2` vào `~/.codex/` thật ở bước sinh

## P4 — Đa host `tdq-setup` & `install.py`
- [x] **T4.1** (e25m) Tách đa host sang `tdq_setup_hosts.py`, sửa chặn `is_antigravity_host()`, nâng cấp `tdq-setup/SKILL.md` & `install.py` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_setup.py`
  - Req: `§1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` khả năng cài đặt cô lập cho Antigravity và bảo vệ symlink `~/.local/bin/tdq`
  - Chạm: `scripts/tdq_setup.py`, `skills/tdq-setup/SKILL.md`, `install.py`
  - Sinh ra: `scripts/tdq_setup_hosts.py`, `tests/test_multi_host_setup.py`
  - Cần: `T2.1`, `T2.2`
  - Giao tiếp: Consumes: Cross-host launcher (`T2.1`) & TOML/JSON add-on adapters (`T2.2`) | Produces: Multi-host setup orchestrator, un-hijacked entrypoint & multi-host installer CLI
  - Neo & Công cụ: Edit `scripts/tdq_setup.py` tại `main`; `install.py` tại `main`; tạo `scripts/tdq_setup_hosts.py`; cập nhật `skills/tdq-setup/SKILL.md`
  - Trước → Sau: `tdq_setup.py` bị `is_antigravity_host()` cướp luồng và còn vết v1 cũ → tách `tdq_setup_hosts.py` hỗ trợ `--host antigravity|claude|codex|all|auto`, `--dry-run`, `.truoc-tdq.bak`
  - Tiêu chí chấp nhận (EARS): KHI chạy `--host claude|codex|all` hay `--dry-run`, HỆ THỐNG PHẢI bỏ qua nhánh cưỡng bức Antigravity, ghi đường dẫn nhị phân tuyệt đối và hoàn tác sạch khi lỗi
  - Logic cốt lõi: Ghi cấu hình user riêng từng công cụ (`~/.claude.json`, `~/.claude/settings.json`, `~/.codex/config.toml` + `multi_agent_v2 = true` + `~/.codex/agents/*.toml`) kèm backup `.truoc-tdq.bak`; sửa symlink/EXE lock
  - Ca góc hiểm & Assert: Test cô lập với `--dry-run` không đổi SHA đĩa và cài nhiều host không đè chéo nhau · `assert dry_run_changed == 0`
  - Dùng: `tdq-setup`
    - Để: Chuẩn hóa quy trình hỏi duyệt 1 lượt và cấu hình đủ 7 bậc + add-on từng host | Ra: Trình setup/installer đa host | Kiểm: `test_multi_host_setup.py` PASS 100% | Không dùng cho: Không tự động ghi đè `~/.codex/` hay `~/.claude/` thật ngoài bước QC có kiểm soát

## P5 — Biên dịch `4/4` nhị phân, Archify Master & Kiểm chứng 2 máy
- [x] **T5.1** (e25m) Build `4/4` target Rust, đồng bộ `5` thư mục `bin/`, cập nhật Archify Master & kiểm chứng sống Claude/Codex trên macOS + Windows — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_agy_plugin.py --verify && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_multi_host_plugins.py --verify-bins && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/sync_plugin_scripts.py --check && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/tdq_archify.py status`
  - Req: `§1c#M7` · Ngoài phạm vi: `CẤM` ghi IP riêng hay khóa 9Router vào kho mã nguồn và `CẤM` tự sửa mã sản phẩm nếu không qua `T1..T4`
  - Chạm: `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch-darwin-x64`, `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch.exe`, `bin/SHA256SUMS`, `bin/bin-versions.json`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-darwin-arm64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-darwin-x64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch-linux-x86_64`, `hooks/rust/tdq-dispatch/prebuilt/tdq-dispatch.exe`, `hooks/rust/tdq-dispatch/prebuilt/SHA256SUMS`, `hooks/rust/tdq-dispatch/prebuilt/bin-versions.json`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-x64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch-linux-x86_64`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`, `plugins/tdq-workflow-agy/bin/SHA256SUMS`, `plugins/tdq-workflow-agy/bin/bin-versions.json`, `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/index.json`, `docs/tdq/models/registry/nodes/flow_setup_mcp_verify.json`, `docs/architecture/index.html`, `docs/architecture/overview.html`, `docs/architecture/manifest.json`, `docs/architecture/registry-bundle.js`
  - Sinh ra: `claude-plugin/bin/tdq-dispatch-darwin-arm64`, `claude-plugin/bin/tdq-dispatch-darwin-x64`, `claude-plugin/bin/tdq-dispatch-linux-x86_64`, `claude-plugin/bin/tdq-dispatch.exe`, `claude-plugin/bin/SHA256SUMS`, `claude-plugin/bin/bin-versions.json`, `codex-plugin/bin/tdq-dispatch-darwin-arm64`, `codex-plugin/bin/tdq-dispatch-darwin-x64`, `codex-plugin/bin/tdq-dispatch-linux-x86_64`, `codex-plugin/bin/tdq-dispatch.exe`, `codex-plugin/bin/SHA256SUMS`, `codex-plugin/bin/bin-versions.json`
  - Cần: `T3.2`, `T3.3`
  - Giao tiếp: Consumes: Mã Rust (`T1.2`), `claude-plugin/` (`T3.2`), `codex-plugin/` (`T3.3`) | Produces: `4/4` binaries trên `5` nơi, Archify `current` (`gaps=0`), biên bản test sống 2 máy
  - Neo & Công cụ: Build `4/4` target từ cùng SHA, đồng bộ `5` thư mục `bin/`, cập nhật `docs/tdq/models/master.model.json` & chạy `tdq archify sync-master`, thử `claude` + `codex` trên macOS & `$TDQ_REMOTE_TEST_HOST`
  - Trước → Sau: Bản nhị phân mới chưa build cho cả 4 OS, Archify chưa có file mới, chưa test sống trên 2 máy → `SHA256SUMS` khớp 5 nơi, `archify status = current`, đủ biên bản kiểm chứng thật
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất đóng gói và kiểm thử sống, HỆ THỐNG PHẢI khớp `4/4` nhị phân ở `5` thư mục `bin/` và `tdq archify status` trả `current`
  - Logic cốt lõi: Biên dịch Windows MSVC + Linux musl + macOS arm64/x64, đăng ký toàn bộ file mới vào `master.model.json` & nodes, chạy test cô lập trên `$TDQ_REMOTE_TEST_HOST` đọc cấu hình 9Router qua `$CODEX_HOME` tạm
  - Ca góc hiểm & Assert: Nếu gói `@openai/codex-win32-x64` thiếu trên Windows không tự sửa được thì ghi nhận qua `lech add` · `assert targets_verified == 4`
  - Dùng: `tdq-spec`
    - Để: Đối chiếu phạm vi đầu ra `M1..M8` và ràng buộc Archify Master Registry | Ra: Bảng kiểm phạm vi + Archify `current` | Kiểm: `tdq archify status` PASS (`gaps = 0`) | Không dùng cho: Không tự ý `commit` hay `push`
  - Dùng: `tdq-plan`
    - Để: Bảo đảm `5` thư mục `bin/` khớp đúng bản đồ sở hữu và sóng triển khai | Ra: `4/4` nhị phân & biên bản test sống 2 máy | Kiểm: `build_agy_plugin.py --verify` PASS | Không dùng cho: Không sửa ngược kế hoạch ngoài phạm vi đã duyệt

## P6 — Log, Bảo mật & Bộ Test Hồi quy
- [x] **T6.1** (e10m) Kiểm tra `TDQ_LOG=0`, `--dry-run`, `.bak` rollback, quét secret/IP và xóa `.pyc` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_security_hygiene.py`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` các thư mục di sản (`claude-export/`, `portable_src/`, `.claude/settings.json`)
  - Sinh ra: `tests/test_multi_host_security_hygiene.py`
  - Cần: `T5.1`
  - Giao tiếp: Consumes: Toàn bộ thay đổi mã & plugin (`T1.1..T5.1`) | Produces: Security, log-silence & hygiene test suite
  - Neo & Công cụ: Kiểm tra `TDQ_LOG=0` -> `0 B` stderr trên Rust/Node/Python, quét secret/IP riêng/`/Users/` trên diff và xóa `.pyc`
  - Trước → Sau: Chưa có bộ test tự động chặn lộ thông tin 9Router/IP test hay rò stderr → khóa cứng kiểm tra an toàn trước khi chốt QC
  - Tiêu chí chấp nhận (EARS): KHI chạy với `TDQ_LOG=0` hoặc `--dry-run`, HỆ THỐNG PHẢI trả `0 B` stderr, `0` thay đổi đĩa và `0` phát hiện secret/IP riêng trong repo
  - Logic cốt lõi: Kiểm tra danh sách thư mục cũ còn nguyên, xác nhận `0` chuỗi khóa 9Router hay IP riêng tư trong các thư mục phân phối/tài liệu
  - Ca góc hiểm & Assert: Quét toàn bộ `claude-plugin/`, `codex-plugin/`, `plugins/`, `scripts/`, `docs/` · `assert secret_ip_hits == 0 and pyc_count == 0`
  - Dùng: `tdq-qc-report`
    - Để: Chuẩn hóa tiêu chí sạch dữ liệu nhạy cảm và log trước kiểm định cuối | Ra: `tests/test_multi_host_security_hygiene.py` | Kiểm: `pytest` xanh 100% | Không dùng cho: Không tự ý sửa `docs/tdq/state.json`

- [x] **T6.2** (e15m) Chạy trọn bộ hồi quy đa host, ngân sách token, i18n 3 plugin và lập hồ sơ QC `ultra` — Test: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_mcp_launcher.py tests/test_multi_host_addons.py tests/test_multi_host_builder.py tests/test_claude_plugin_bundle.py tests/test_codex_plugin_bundle.py tests/test_multi_host_setup.py tests/test_multi_host_security_hygiene.py tests/test_agy_v2_budget.py tests/test_agy_launcher_v2.py tests/test_build_patches_v25.py tests/test_caveman_setup.py tests/test_archify_master_coverage.py && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_multi_host_plugins.py --check && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/token_budget.py --kiem && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/ plugins/tdq-workflow-agy/skills/ plugins/tdq-workflow-agy/agents/ claude-plugin/skills/ claude-plugin/agents/ codex-plugin/skills/`
  - Req: `§1c#M8` · Ngoài phạm vi: `CẤM` bỏ qua hoặc nới lỏng assertion khi kiểm định mức `ultra`
  - Sinh ra: `docs/tdq/qc/2026-12-19-2212-multi-host-claude-codex-plugins.md`
  - Cần: `T6.1`
  - Giao tiếp: Consumes: Toàn bộ sản phẩm `T1.1..T6.1` | Produces: Báo cáo QC độc lập & chữ ký DoD
  - Neo & Công cụ: Chạy đầy đủ bộ pytest, `token_budget.py --kiem`, `i18n_check.py`, `tools/build_multi_host_plugins.py --check` (`2x`) và tổng hợp `docs/tdq/qc/`
  - Trước → Sau: Chưa xác minh tích hợp đồng thời trên cả 3 plugin + lõi Rust + Archify → tất cả bộ test mới/cũ và kiểm tra độc lập đều PASS `100%`
  - Tiêu chí chấp nhận (EARS): KHI chạy toàn bộ kiểm định kết thúc, HỆ THỐNG PHẢI đạt `0` ca lỗi trên Rust, Python, i18n, token budget và kiểm định chéo `ultra`
  - Logic cốt lõi: Kết hợp kết quả từ `tdq-qc-tester` và `tdq-reviewer` sau sửa lỗi cuối, kiểm `hash(run1) == hash(run2)` và lưu bằng chứng đầy đủ
  - Ca góc hiểm & Assert: Không để lọt cảnh báo i18n hoặc `.pyc` phát sinh sau lượt test cuối · `assert exit_code == 0 and pyc_count == 0`
  - Dùng: `tdq-qc-report`
    - Để: Chốt chứng cứ `tdq-qc-tester` + `tdq-reviewer` mức `ultra` trước khi dựng báo cáo | Ra: Hồ sơ QC xanh 100% | Kiểm: Toàn bộ lệnh `Test:` và DoD `Q1..Q7` PASS | Không dùng cho: Không tự ý bump version hay push Git

**Xong P6 khi**: Toàn bộ `11` đầu việc `T1.1..T6.2` đạt PASS 100%, không còn lỗi hồi quy và hồ sơ QC mức `ultra` đã được kiểm chứng độc lập.

## Cụm song song
- **Wave 1 (Song song kết hợp — `T2.1`, `T2.2` `Workspace: branch`; `T1.1` chạy trên Leader):** `T2.1` (Node MCP & hook launcher) và `T2.2` (Python add-on adapters) giao `tdq-implementer` chạy nhánh cô lập, còn Leader giữ `T1.1` (Rust protocol/main/cli) theo quy tắc `mcp`/`file-luat` — không đụng chung file.
- **Wave 2 (Song song kết hợp — `T3.1` `Workspace: branch`; `T1.2`, `T4.1` chạy tuần tự trên Leader):** `T3.1` (`K-1` + `build_multi_host_plugins.py`) giao `tdq-implementer` chạy nhánh cô lập, còn Leader giữ `T1.2` (Rust event guards + `mcp`) và `T4.1` (`tdq_setup_hosts.py` + `skills/tdq-setup/SKILL.md` `file-luat`) — tách biệt hoàn toàn vùng file.
- **Wave 3 (Tuần tự trên Leader — `T3.2`, `T3.3` chạm `file-luat`):** Leader sinh tuần tự `T3.2` (`claude-plugin/` + đồng bộ `plugins/tdq-workflow-agy/`) và `T3.3` (`codex-plugin/` + `.agents/plugins/marketplace.json`) vì chạm `plugins/*/skills/`, `hooks.json`, `CLAUDE.md`, `AGENTS.md`, `.agents/`.
- **Wave 4 (Tuần tự trên Leader):** `T5.1` build `4/4` target nhị phân, kiểm khớp `5` thư mục `bin/` qua `tools/build_multi_host_plugins.py --verify-bins`, cập nhật `master.model.json` & `sync-master`, chạy test sống `claude` + `codex` trên macOS và `$TDQ_REMOTE_TEST_HOST`.
- **Wave 5 (Tuần tự — Kiểm định độc lập `ultra`):** `T6.1` -> `T6.2` do Leader phối hợp `tdq-qc-tester` và `tdq-reviewer` hoàn tất trước pha báo cáo.

## Luật file nóng
- Không có file nào bị hai task cùng ghi trong cùng một wave ở Wave 1, Wave 2 và Wave 3; các task chạm `hooks/`, `plugins/`, `skills/`, `.agents/`, `CLAUDE.md`, `AGENTS.md` hoặc dùng `mcp` đi đúng đường `tu_lam` trên Leader theo `tdq_team.py`.
- Thư mục `bin/` ở cả `claude-plugin/` và `codex-plugin/` cùng `plugins/tdq-workflow-agy/bin/` và `docs/tdq/models/` chỉ có duy nhất `T5.1` (Wave 4) ghi sau khi Wave 3 sinh xong cấu trúc plugin.

## Quyền lệnh bảo vệ
- `git:worktree-clean` — Dọn worktree cô lập sau các đợt chạy song song bằng `tdq team sweep --clean --force-clean`
- `git:worktree-reset` — Đưa worktree trong phạm vi yêu cầu về trạng thái sạch khi giải quyết xung đột hợp nhất
- `mcp:tdq-workflow-agy_lsp` — Cho phép dùng máy chủ MCP LSP đã chốt trong Spec để kiểm tra tham chiếu và chẩn đoán mã nguồn

## Definition of Done
- [x] Q1 Rust `cargo test --locked` (gồm `HostKind::Codex`, `apply_patch`, `MultiEdit`, `mcp__plugin_*`, `SessionStart`) PASS `100%` — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] Q2 Gói `claude-plugin/` hợp chuẩn (`"success": true`, `0` lỗi/cảnh báo) & kiểm thử `claude 2.1.352` PASS — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_claude_plugin_bundle.py && claude plugin validate --strict --json claude-plugin/`
- [x] Q3 Gói `codex-plugin/`, `codex-agents/*.toml`, `.agents/plugins/marketplace.json` & kiểm thử `codex 0.179.0` đạt chuẩn — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_codex_plugin_bundle.py`
- [x] Q4 Sinh một nguồn `2x` idempotent, `0 drift` 3 plugin, `token_budget.py --kiem = 0`, `i18n_check.py = 0` & giữ nguyên ngân sách Antigravity — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_builder.py tests/test_agy_v2_budget.py && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_multi_host_plugins.py --check && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/sync_plugin_scripts.py --check && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/token_budget.py --kiem && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/i18n_check.py skills/ agents/ plugins/tdq-workflow-agy/rules/ plugins/tdq-workflow-agy/skills/ plugins/tdq-workflow-agy/agents/ claude-plugin/skills/ claude-plugin/agents/ codex-plugin/skills/`
- [x] Q5 Đa nền tảng `tdq-setup` (`--host antigravity|claude|codex|all`, `--dry-run`, `--scan-json`, `.bak` rollback) & đủ add-on PASS `100%` — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_mcp_launcher.py tests/test_multi_host_addons.py tests/test_multi_host_setup.py tests/test_caveman_setup.py`
- [x] Q6 Đủ `4/4` nhị phân khớp `SHA256SUMS` trên cả `5` thư mục `bin/` & `tdq archify status` trả `current` — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_agy_plugin.py --verify && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B tools/build_multi_host_plugins.py --verify-bins && PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B scripts/tdq_archify.py status`
- [x] Q7 Trọn bộ hồi quy đa host (`>= 15` bộ kiểm thử), `TDQ_LOG=0` trả `0 B` stderr, `0` secret/IP rò rỉ, `0 .pyc` & giữ thư mục cũ PASS — `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python3 -B -m pytest -q tests/test_multi_host_security_hygiene.py tests/test_agy_launcher_v2.py tests/test_build_patches_v25.py tests/test_archify_master_coverage.py`
