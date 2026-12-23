# SPEC — Hỗ trợ đầy đủ Claude Code (`claude-plugin`) & Codex CLI (`codex-plugin`) kèm Add-on & `tdq-setup`

Ngày: 2026-12-19 · Bản: 1.2 · Brief: ../brief/2026-12-19-2212-multi-host-claude-codex-plugins.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại bộ công cụ chỉ chạy trọn vẹn trên Antigravity và chưa cài thẳng được cho Claude Code hay Codex. Bản nâng cấp bổ sung hai gói mới cho Claude Code và Codex ngay ở gốc dự án, dùng chung một nguồn mã với lõi Rust đa nền tảng. Cả hai công cụ sẽ nhận đủ bảo vệ thao tác, tìm kiếm ba tầng, tối ưu ngữ cảnh và lệnh cài đặt an toàn.

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Đưa toàn bộ quy trình `TDQ-Workflow` (`v2.10.0`), toàn bộ add-on (tìm kiếm 3 tầng `LSP -> Grep -> Graphify`, `RTK`, `Caveman`, `CCR`, `Archify`, `Vision Diff`, `OS Sandbox`, `Chrome DevTools`, `Tavily`) và skill `tdq-setup` hoạt động đầy đủ trên cả **Claude Code** (`claude 2.1.352+`) và **Codex CLI** (`codex-cli 0.179.0+`) qua hai thư mục mới ở gốc repo (`claude-plugin/`, `codex-plugin/`), đồng bộ tự động từ một nguồn gốc duy nhất và kiểm chứng trên macOS cùng máy test Windows (`$TDQ_REMOTE_TEST_HOST`).
- **Trong phạm vi:**
  - Tạo gói `claude-plugin/` (`.claude-plugin/plugin.json`, `hooks/hooks.json`, `.mcp.json`, `agents/*.md`, `skills/`, `CLAUDE.md`, `scripts/`, `bin/`, `tdq-config.json`, `README.md`) và gói `codex-plugin/` (`.codex-plugin/plugin.json`, `plugin.json`, `hooks.json`, `.mcp.json`, `config.toml.template`, `AGENTS.md`, `skills/`, `scripts/`, `bin/`, `tdq-config.json`, `README.md`), kèm `.agents/plugins/marketplace.json` và gói subagent mẫu `codex-plugin/codex-agents/*.toml` (do `RawPluginManifest` không nạp `agents`, trình setup cài sang `~/.codex/agents/*.toml`).
  - Mở rộng lõi Rust `hooks/rust/tdq-dispatch/src/` (`protocol.rs`, `main.rs`, `events/pre_tool_use/*.rs`, `events/session_start.rs`, `events/stop_streak.rs`, `cli/mod.rs`) hỗ trợ `HostKind::Codex` + vá `HostKind::Claude`, cập nhật `is_plugin_install_root` nhận `.claude-plugin`/`.codex-plugin`, sửa `DelegatePython` trả hành vi Rust chuẩn cho Claude/Codex, nhận diện MCP `mcp__plugin_<plugin>_<server>__<tool>`, và chuẩn hóa `updatedInput` không rò `CommandLine`.
  - Cập nhật lớp chạy chung & add-on (`scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `scripts/tdq_lsp.py`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py`, `scripts/i18n_check.py`) hỗ trợ đủ 3 host (`PLUGIN_ROOT`/`CLAUDE_PLUGIN_ROOT`/`CODEX_PLUGIN_ROOT`, `.mcp.json`, `config.toml` TOML, bỏ qua `claude-plugin`/`codex-plugin` khi quét Graphify/LSP dự án) và thêm `scripts/tdq_hook_exec.mjs` để chạy nhị phân đúng OS.
  - Chuẩn hóa kiến trúc đồng bộ một nguồn (`K-1` cập nhật trong `docs/kien-truc.md`): chọn danh sách file runtime dùng chung tại `scripts/` (lọc theo manifest plugin) làm nguồn gốc để `tools/build_multi_host_plugins.py` và `scripts/sync_plugin_scripts.py` đồng bộ byte LF `0` drift sang cả `plugins/tdq-workflow-agy/scripts/`, `claude-plugin/scripts/` và `codex-plugin/scripts/` (rút bước `cli_fixes_a/b` khỏi luồng mặc định của `tools/build_agy_plugin.py`, chỉ giữ khi có cờ `--legacy-upstream`).
  - Tách cấu hình đa host sang `scripts/tdq_setup_hosts.py`, sửa `scripts/tdq_setup.py` (gỡ chặn `is_antigravity_host()` ở hàm vào và dọn luồng cũ v1 khi chạy đa host), nâng `skills/tdq-setup/SKILL.md` và `install.py` hỗ trợ `--host antigravity|claude|codex|all|auto`, `--dry-run`, `--scan-json`, `--apply-manifest`, `--backup`, khóa `.bak` rollback và đồng bộ `~/.local/bin/tdq`.
  - Cập nhật `docs/tdq/models/master.model.json` + `docs/tdq/models/registry/nodes/*.json` bao phủ toàn bộ file mới (`tdq_setup_hosts.py`, `tdq_hook_exec.mjs`, `claude-plugin/`, `codex-plugin/`) và biên dịch mới `4/4` nhị phân Rust đồng bộ trên cả `5` thư mục `bin/`.
- **NGOÀI phạm vi:** Không tăng ngân sách hoặc phá vỡ hợp đồng `plugins/tdq-workflow-agy/`; không xóa `claude-export/`, `portable_src/`, `.claude/settings.json`; không lưu bất kỳ IP nội bộ, bearer token 9Router hoặc mật khẩu SSH nào vào repo; không tự ý bump version hay push Git trước khi được duyệt.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đối chiếu chuẩn Claude Code và Codex `0.179.0` (schema nhúng + CLI) trong `docs/tdq/research/2026-12-19-2212-multi-host-claude-codex-plugins.md` |
| Interview | CÓ | Vòng 1 chốt đủ `1A`, `2A`, `3A`, `4A`, giữ thư mục cũ và cài `codex-cli 0.179.0` trên macOS |
| PRE-SPEC-UX-AUDIT | CÓ | Vòng 1 chỉ ra 6 lỗi lớn (vá ở Bản 1.1); Vòng 2 chỉ ra 2 lỗi trung bình và 1 lỗi nhẹ (vá ở Bản 1.2); Vòng 3 kiểm định lại và xác nhận `VERDICT: PASS` (`0` lỗi tồn đọng) |
| QC độc lập (agent) | CÓ | Độ phức tạp `L3` chạm lõi Rust, 3 gói plugin và bộ cài đa nền tảng nên đặt `muc_qc = ultra` (`tdq-qc-tester` + `tdq-reviewer`) |

## 1c. Hoàn chỉnh MVP

Archetype: A3 pipeline-cli

| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Lõi Rust `tdq-dispatch` hỗ trợ đầy đủ `Claude` & `Codex` | INCLUDED | KHI nhận sự kiện `SessionStart`, `PreToolUse` hoặc `Stop` với `--host claude` hay `--host codex`, HỆ THỐNG PHẢI nhận diện plugin root của cả `.claude-plugin`/`.codex-plugin`, chuẩn hóa công cụ (`MultiEdit`, `NotebookEdit`, `shell`, `exec_command`, `apply_patch` đa file, `mcp__plugin_<plugin>_<server>__<tool>`), chạy `SessionStart`/`Stop` thuần Rust không rớt `DelegatePython`, xuất `updatedInput` chỉ chứa `"command"` và tuân thủ `additionalProperties: false` | Property + Example-GWT: kiểm khớp Draft-07 schema `codex 0.179.0` (`permissionDecision: allow` chỉ đi kèm `updatedInput`) và `claude 2.1.352`; `cargo test --locked` PASS `100%` | §2#1, §3c |
| M2 | Bộ khởi chạy MCP & toàn bộ add-on đa nền tảng | INCLUDED | NƠI một máy trạm chạy `Antigravity`, `Claude Code` hoặc `Codex`, `tdq_mcp_launcher.mjs`, `tdq_lsp.py`, `caveman_config.py`, `tdq_devtool_mcp.py`, `tdq_rust_cli.py`, `rtk_integration.py` và các module add-on (`Graphify`, `CCR`, `Archify`, `Vision Diff`, `OS Sandbox`, `Tavily`) PHẢI phân giải đúng gốc plugin/data (gồm `CLAUDE_PLUGIN_ROOT`, `CODEX_PLUGIN_ROOT`, `CODEX_HOME`, `import.meta.url`), đọc/ghi chuẩn JSON + TOML theo host và loại trừ `claude-plugin/`/`codex-plugin/` khỏi quét dự án | Property: 0 lỗi tìm đường dẫn trên cả 3 host; test đơn vị trên JSON + TOML giả lập và smoke add-on PASS `100%` | §2#2, §3c |
| M3 | Gói `claude-plugin/` chuẩn Claude Code | INCLUDED | KHI chạy `claude plugin validate --strict --json claude-plugin/`, HỆ THỐNG PHẢI báo hợp lệ với `0` lỗi và `0` cảnh báo, cung cấp đủ 5 skill (điều chỉnh nhắc tool Claude), 4 agent trong `agents/*.md` với `tdq-reviewer` khóa rõ `tools: [Read, Grep, Glob]` + `disallowedTools: [Edit, Write, MultiEdit, NotebookEdit, Bash]`, `CLAUDE.md` rõ thứ tự ưu tiên, `.mcp.json` và `hooks/hooks.json` đa HĐH | Example-GWT + Metric: `claude plugin validate --strict --json claude-plugin/` trả `"success": true` với `"manifest"` và `"contents"` đầy đủ; smoke `claude 2.1.352` PASS | §2#3 |
| M4 | Gói `codex-plugin/` chuẩn Codex CLI `0.179.0` | INCLUDED | KHI nạp `codex-plugin/` qua `.agents/plugins/marketplace.json` và cài thêm phần mở rộng subagent vào `~/.codex/agents/*.toml`, HỆ THỐNG PHẢI đạt chuẩn `RawPluginManifest` (`plugin.json` + `.codex-plugin/plugin.json`), `hooks.json` hợp schema `codex 0.179.0`, `.mcp.json` + `config.toml.template`, `AGENTS.md <= 32 KiB`, bật `multi_agent_v2 = true` trong cấu hình user Codex, và khóa `tdq-reviewer.toml` với `sandbox_mode = "read-only"` | Property + Example-GWT: kiểm tra JSON/TOML hợp schema `codex 0.179.0`, `codex plugin marketplace add` / `list` nhận diện plugin và kiểm thử hook/subagent Codex PASS | §2#4 |
| M5 | Kiến trúc đồng bộ một nguồn & kiểm tra `0` độ lệch | INCLUDED | Luôn lấy danh sách runtime cho phép tại `scripts/` làm nguồn chân lý (cập nhật `K-1` trong `docs/kien-truc.md` và `sync_plugin_scripts.py`); KHI chạy `build_multi_host_plugins.py` hai lần liên tiếp, HỆ THỐNG PHẢI đồng bộ khớp từng byte LF cho cả `plugins/tdq-workflow-agy/`, `claude-plugin/` và `codex-plugin/` (rút `cli_fixes_a/b` khỏi luồng mặc định `build_agy_plugin.py`) và bảo toàn nguyên ngân sách `K-4` | Property (Idempotency): `hash(run1) == hash(run2)`; `sync_plugin_scripts.py --check` = `0 drift` trên cả 3 plugin; `token_budget.py --kiem` = `0`; `i18n_check.py` = `0`; `test_agy_v2_budget.py` PASS | §2#5, §3c |
| M6 | Skill `tdq-setup` & trình cài đặt đa host (`install.py`) | INCLUDED | KHI người dùng chạy `tdq-setup` (`--host antigravity\|claude\|codex\|all\|auto`) hoặc `install.py --host ...`, HỆ THỐNG PHẢI bỏ qua nhánh cưỡng bức host Antigravity khi truyền `--host` tường minh, quét độc lập 7 bậc + add-on của host đích, hỏi duyệt một lượt ở chat thường rồi cập nhật nguyên tử cấu hình riêng (`~/.gemini/config/`, `~/.claude.json` + `~/.claude/`, `~/.codex/config.toml` + `hooks.json` + `agents/*.toml`), nạp `.bak` và giữ nguyên symlink `tdq` | Example-GWT: chạy `--scan-json`, `--dry-run` và cài cô lập trên `HOME` giả cho từng host (`antigravity`, `claude`, `codex`, `all`) chứng minh 0 ghi đè chéo và rollback sạch | §2#6 |
| M7 | Đóng gói `4/4` nhị phân, Archify & kiểm chứng 2 máy | INCLUDED | KHI hoàn tất thay đổi Rust và cấu trúc plugin, HỆ THỐNG PHẢI biên dịch mới đủ `4/4` target (`darwin-arm64`, `darwin-x64`, `linux-x86_64` musl, `win32-x64` MSVC), đồng bộ khớp `SHA256SUMS` trên cả `5` thư mục `bin/`, đăng ký toàn bộ file mới vào Archify Master Registry (`status=current`), và kiểm thử thực tế `claude` + `codex` trên macOS cùng máy Windows (`$TDQ_REMOTE_TEST_HOST`) | Metric + Example-GWT: `targets_verified == 4`; `archify status == current` (`gaps == 0`); Windows + Ubuntu build đạt; có biên bản kiểm thử `claude` + `codex` thật (hoặc `lech add` trung thực) | §2#7 |
| M8 | An toàn, bảo mật secret, khôi phục & `dry-run` (`R20-6`) | INCLUDED | NẾU LỖI khi ghi cấu hình, kiểm tra thiếu quyền hay phát hiện thao tác phá hủy (`git push --force`, nhánh AI, sửa trực tiếp `state.json`, lộ secret), HỆ THỐNG PHẢI chặn fail-closed, hỗ trợ `--dry-run` bất biến đĩa, phục hồi nguyên trạng từ `.bak`, tắt log khi `TDQ_LOG=0` (`0 B` stderr) và tuyệt đối `0` secret/IP nội bộ/mật khẩu trong repo | Property + Guardrail: `--dry-run` không đổi SHA cây file; `TDQ_LOG=0` -> `0 B` stderr; quét secret/IP trả `0` hit; mọi guard bảo mật khóa cứng trên cả 3 host | §2#8, §3c |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Lõi Rust đa host (`HostKind::Codex`, `apply_patch`, `Claude` parity) | `hooks/rust/tdq-dispatch/src/` (`protocol.rs`, `main.rs`, `events/pre_tool_use/*.rs`, `events/session_start.rs`, `events/stop_streak.rs`, `cli/mod.rs`) | `cargo test --locked` xanh `100%` (gồm unit + integration test cho `HostKind::Codex`, `apply_patch`, `mcp__plugin_*`) |
| 2 | Bộ chạy MCP, executor & add-on đa nền tảng | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_hook_exec.mjs`, `scripts/caveman_config.py`, `scripts/tdq_lsp.py`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py`, `scripts/i18n_check.py` | Bộ kiểm thử đơn vị cho cả 3 host (`PLUGIN_ROOT`, `CLAUDE_PLUGIN_ROOT`, `CODEX_HOME`, TOML + JSON) PASS `100%` |
| 3 | Thư mục gói Claude Code đầy đủ | `claude-plugin/` (`.claude-plugin/plugin.json`, `hooks/hooks.json`, `.mcp.json`, `agents/*.md`, `skills/`, `CLAUDE.md`, `scripts/`, `bin/`, `tdq-config.json`, `README.md`) | `claude plugin validate --strict --json claude-plugin/` trả `"success": true` & `0` lỗi/cảnh báo |
| 4 | Thư mục gói Codex CLI đầy đủ kèm marketplace & agent templates | `codex-plugin/` (`.codex-plugin/plugin.json`, `plugin.json`, `hooks.json`, `.mcp.json`, `config.toml.template`, `codex-agents/*.toml`, `skills/`, `AGENTS.md`, `scripts/`, `bin/`, `tdq-config.json`, `README.md`), `.agents/plugins/marketplace.json` | Khớp 100% schema `codex 0.179.0`, `codex plugin marketplace add` / `list` nhận diện chuẩn |
| 5 | Bộ sinh một nguồn, tài liệu kiến trúc `K-1` & đồng bộ 3 plugin | `tools/build_multi_host_plugins.py`, `tools/patches/multi_host_templates.py`, cập nhật `scripts/sync_plugin_scripts.py`, `tools/build_agy_plugin.py`, `docs/kien-truc.md` (`K-1`) | Chạy 2 lần cho hash giống hệt nhau; `0` drift ở cả 3 plugin; `token_budget.py --kiem` & `i18n_check.py` = `0` |
| 6 | Trình setup & cài đặt đa host (`tdq-setup` + `install.py`) | `scripts/tdq_setup_hosts.py`, `scripts/tdq_setup.py`, `skills/tdq-setup/SKILL.md`, `install.py` | Kiểm thử cô lập `--host antigravity\|claude\|codex\|all`, `--dry-run`, `--scan-json`, `.bak` rollback & khóa `tdq` PASS |
| 7 | Bộ nhị phân 4 HĐH (`5` thư mục `bin/`), Archify & kiểm chứng 2 máy | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `claude-plugin/bin/`, `codex-plugin/bin/`, `docs/tdq/models/master.model.json`, `docs/tdq/models/registry/nodes/*.json`, `docs/architecture/` | `SHA256SUMS` khớp trên cả 5 nơi, `archify status == current` (`gaps=0`), kiểm thử sống Claude + Codex |
| 8 | Bộ kiểm thử bảo mật, `dry-run`, `TDQ_LOG=0` & báo cáo QC | Nhóm test đa host mới + `docs/tdq/qc/2026-12-19-2212-multi-host-claude-codex-plugins.md` | Toàn bộ pytest mới + hồi quy PASS `100%`, `0` secret/IP rò rỉ, `0` `.pyc` |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| Nhân Hook & Protocol Rust | `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/main.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/*.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/cli/mod.rs`, `hooks/rust/tdq-dispatch/tests/` | Không (lõi độc lập) | 1 |
| Lớp chạy MCP & Add-on chung | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_hook_exec.mjs`, `scripts/caveman_config.py`, `scripts/tdq_lsp.py`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py`, `scripts/i18n_check.py` | Nhân Rust (`tdq` CLI) | 2 |
| Bộ sinh đa host & Adapter tĩnh | `tools/build_multi_host_plugins.py`, `tools/patches/multi_host_templates.py`, `scripts/sync_plugin_scripts.py`, `tools/build_agy_plugin.py`, `docs/kien-truc.md`, `plugins/tdq-workflow-agy/`, `claude-plugin/`, `codex-plugin/`, `.agents/plugins/marketplace.json` | Lớp MCP & Add-on chung | 3, 4, 5 |
| Trình cài đặt & `tdq-setup` đa host | `scripts/tdq_setup_hosts.py`, `scripts/tdq_setup.py`, `skills/tdq-setup/SKILL.md`, `install.py` | Bộ sinh đa host & Lớp MCP | 6 |
| Đóng gói nhị phân, Archify & Kiểm thử | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `claude-plugin/bin/`, `codex-plugin/bin/`, `docs/tdq/models/`, `docs/architecture/`, `tests/`, `docs/tdq/qc/` | Toàn bộ module trên | 7, 8 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    Src["Một nguồn mã chung<br/>(Lõi Rust, Script, Add-on, Skill)"] --> Gen["Bộ sinh tự động<br/>& kiểm tra đồng bộ"]
    Gen --> Agy["Gói Antigravity<br/>(Giữ nguyên ổn định)"]
    Gen --> Claude["Gói Claude Code<br/>(claude-plugin)"]
    Gen --> Codex["Gói Codex<br/>(codex-plugin)"]
    Setup["Lệnh Setup đa nền tảng<br/>(Tự nhận diện & sao lưu)"] --> Agy
    Setup --> Claude
    Setup --> Codex
```

| Khía cạnh | Trước | Sau |
|---|---|---|
| Hỗ trợ nhiều công cụ | Chỉ gói cho Antigravity dùng đầy đủ; Claude Code thiếu cấu trúc gói và công cụ chỉnh sửa gộp, còn Codex chưa có giao thức hook lẫn cấu hình riêng | Một nguồn sinh ra đồng bộ cả ba gói độc lập cho Antigravity, Claude Code và Codex mà không làm nặng bản Antigravity |
| Add-on và cài đặt | Trình cài đặt khóa cứng vào cấu hình Antigravity nên dễ bỏ sót công cụ hoặc ghi nhầm đường dẫn giữa các công cụ | Tự nhận diện đúng môi trường, cài đầy đủ tìm kiếm ba tầng và các add-on kèm bản sao lưu an toàn trước khi sửa |

## 3. Cách tiếp cận & lý do

- **Delta:** `NEW` `claude-plugin/`, `codex-plugin/`, `.agents/plugins/marketplace.json`, `tools/build_multi_host_plugins.py`, `tools/patches/multi_host_templates.py`, `scripts/tdq_setup_hosts.py`, `scripts/tdq_hook_exec.mjs`, `HostKind::Codex`; `MODIFIES` `hooks/rust/tdq-dispatch/src/`, `scripts/sync_plugin_scripts.py`, `scripts/tdq_mcp_launcher.mjs`, `scripts/caveman_config.py`, `scripts/tdq_lsp.py`, `scripts/tdq_devtool_mcp.py`, `scripts/tdq_rust_cli.py`, `scripts/rtk_integration.py`, `scripts/i18n_check.py`, `scripts/tdq_setup.py`, `skills/tdq-setup/SKILL.md`, `install.py`, `tools/build_agy_plugin.py`, `docs/kien-truc.md`, `docs/tdq/models/`.
- **Drivers:** Người dùng yêu cầu mở rộng toàn bộ TDQ-Workflow, add-on và `tdq-setup` sang `claude-plugin/` và `codex-plugin/` tại gốc repo, giữ `plugins/tdq-workflow-agy/` sạch ngân sách (`K-4`), đảm bảo 0 độ lệch giữa 3 nơi (`K-1`) và bảo toàn các thư mục di sản.
- **Options & Outcome (MADR-lite):**
  - Chọn **1A** (`claude-plugin/` và `codex-plugin/` ở gốc repo) — loại phương án lồng vào `plugins/` để đúng cấu trúc người dùng yêu cầu và giữ nguyên `plugins/tdq-workflow-agy/`.
  - Chọn **2A** (một nguồn chân lý duy nhất ở `scripts/` theo manifest cho phép -> đồng bộ sang 3 plugin, cập nhật `K-1`) — loại chép tay 3 bản rời rạc để chặn triệt để lệch mã khi nâng cấp Rust/MCP/add-on.
  - Chọn **3A** (`scripts/tdq_setup_hosts.py` + `tdq_setup.py --host` + `install.py --host`) — loại cài tay dễ gãy TOML/JSON giữa Windows và POSIX.
  - Chọn **4A** (`codex-cli 0.179.0` + `claude 2.1.352` trên macOS kèm kiểm thử từ xa qua biến môi trường `$TDQ_REMOTE_TEST_HOST`) — bảo đảm không lộ IP hay khóa truy cập vào Git.
- **Consequences:** Mọi thay đổi script/skill chung đều cập nhật qua `build_multi_host_plugins.py` và xác minh khớp 5 thư mục `bin/`, đổi lại 3 nền tảng dùng chung một lõi kiểm soát an toàn và add-on đồng bộ.

## 3b. Năng lực & công cụ

| Skill / Add-on | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | DÙNG | Điều phối luồng khám phá, thiết kế và thực thi SDD 2.0 cho yêu cầu hiện tại |
| `tdq-spec` | `plugin:tdq-workflow-agy` | DÙNG | Chuẩn hóa đặc tả R14–R20, dựng bản xem trước Archify BA và kiểm chứng |
| `tdq-plan` | `plugin:tdq-workflow-agy` | DÙNG | Chia kế hoạch ánh xạ 1-1 `M1..M8` thành danh sách task thực thi và bench đội ngũ |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | DÙNG | Kiểm định mức `ultra`, dựng báo cáo 2 vùng và HTML Archify Drilldown |
| `tdq-setup` | `plugin:tdq-workflow-agy` | DÙNG | Đối tượng trực tiếp nâng cấp đa host trong `M6` (7 bậc tìm kiếm + toàn bộ add-on) |
| `plugin` | `built-in` | DÙNG | Đối chiếu chuẩn đóng gói plugin khi dựng `claude-plugin/` & `codex-plugin/` |
| `agy-customizations` | `built-in` | DÙNG | Tham chiếu cấu trúc rules/skills/hooks bản địa để ánh xạ chéo không mất tính năng |
| `migrate-agent-settings` | `built-in` | DÙNG | Đối chiếu chuyển đổi giữa định dạng Antigravity sang Claude Code và Codex |
| `tdq-workflow-agy_lsp` | `mcp:lsp` | DÙNG | Truy vấn `find_references`, `get_diagnostics` trên mã Rust và Python |
| Các skill miền khác (12 pack miền, trình duyệt, media) | `user`/`plugin`/`built-in` | NỀN/KHÔNG | Khác lĩnh vực (không phải đóng gói plugin đa host; chi tiết trong Brief; riêng `chrome-devtools` chỉ được cấu hình làm add-on mục tiêu) |

## 3c. Giải thuật & Xử lý cốt lõi

- **Bước 1 — Mở rộng Rust `tdq-dispatch` cho 3 Host (`protocol.rs`, `main.rs`, `events/`, `cli/mod.rs`):**
  1. **Host & Plugin Root (`protocol.rs`, `main.rs`):** Thêm `HostKind::Codex` (`--host codex` hoặc `TDQ_HOST=codex` hoặc nhận `CODEX_THREAD_ID`/`CODEX_TOOL_CALL_ID`). Mở rộng `is_plugin_install_root()` nhận `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `CLAUDE_PLUGIN_ROOT`, `CODEX_PLUGIN_ROOT` và thư mục `claude-plugin`/`codex-plugin`.
  2. **Chuẩn hóa công cụ & `apply_patch` (`pre_tool_use/mod.rs`, `guards.rs`):**
     - Bổ sung `MultiEdit` vào `dispatch_v2_by_tool_name` (`L235`, trước đây chỉ có ở nhánh cũ `L410`), cùng `NotebookEdit`, `shell`, `exec_command`, `apply_patch`.
     - Viết hàm trích xuất danh sách file từ nội dung `apply_patch` (`*** Update File: <p>`, `*** Add File: <p>`, `*** Delete File: <p>`, `*** Move to: <p>`); kiểm tra từng path qua `READONLY`/`STATE`/`VUNG`/`APPROVE`/`TICK` (nếu có `apply_patch` nhưng không parse được path nào -> fail-closed).
     - Hỏi user & Subagent: nhận `ask_question`, `AskUserQuestion`, `request_user_input`; nhận `invoke_subagent`, `swarm`, `define_subagent`, `Task`, `Agent`, `spawn_agent`.
  3. **Chuẩn hóa tên tool MCP (`mcp_policy.rs`, `v2_policy.rs`):** Hỗ trợ mẫu `mcp__plugin_<plugin>_<server>__<tool>` của Claude Code (tách bỏ phần tiền tố `plugin_<plugin>_` để lấy đúng tên server như `lsp`, `chrome-devtools`, `tavily-primary` thay vì hiểu nhầm là `plugin_tdq-workflow-claude_lsp`), bổ sung baseline tin cậy cho `tdq-workflow-claude_*` và `tdq-workflow-codex_*`.
  4. **Xuất JSON chuẩn Wire Schema (`protocol.rs`):**
     - `to_codex_json`: tuân thủ `additionalProperties: false` của `codex 0.179.0` cho cả 3 sự kiện: (a) `SessionStart` xuất `{"continue": true, "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": "..."}}` (hợp schema `session-start.command.output`, kèm `systemMessage` khi cần); (b) `PreToolUse` chỉ gắn `"permissionDecision": "allow"` khi đi kèm `"updatedInput"` (với shell rewrite thì chỉ đặt `{"command": "..."}`, **xóa** khóa `CommandLine`), nếu chỉ cho phép hoặc tiêm `additionalContext` thì **bỏ** `permissionDecision`, khi chặn trả `"permissionDecision": "deny"` (hoặc `"ask"`) kèm `"permissionDecisionReason"`; (c) `Stop` / `SubagentStop` xuất `{}` khi cho qua và `{"decision": "block", "reason": "<chuỗi khác rỗng>"}` khi chặn. `to_claude_json` cũng xóa `CommandLine` khỏi `updatedInput`, chỉ giữ `"command"`.
     - `SessionStart` (`session_start.rs`) & `Stop` (`stop_streak.rs`): mở fast-path Rust cho cả `HostKind::Claude` và `HostKind::Codex` (`can_run_rust_session_start` không còn từ chối host != `Agy`), tránh rớt vào `DelegatePython` trả `{}`; trong `Stop`, nếu subagent dừng trên Claude/Codex vẫn trả kết quả kiểm tra Rust hoặc `{}` sạch thay vì im lặng sai lệch.
  5. **Đa HĐH cho `hooks.json` (`scripts/tdq_hook_exec.mjs`):** Tại bản đóng gói tĩnh (`claude-plugin/hooks/hooks.json`, `codex-plugin/hooks.json`), gọi qua bộ chọn nhị phân nhẹ `node "${CLAUDE_PLUGIN_ROOT}/scripts/tdq_hook_exec.mjs" --host claude --event ...` (`${PLUGIN_ROOT}` trên Codex) để tự chọn `tdq-dispatch-<os>-<arch>` trên mọi HĐH ngay khi người dùng chạy `--plugin-dir` (không lỗi `tdq` symlink mode hay `.exe`/ARM64). Khi chạy `install.py --host ...` hoặc `tdq-setup --host ...`, trình cài đặt ghi **đường dẫn tuyệt đối đã phân giải** tới nhị phân bản địa (như `<plugin-root-hoặc-install-dir>/bin/tdq-dispatch-<os>-<arch>` kèm `.exe` trên Windows, hoặc `${CLAUDE_PLUGIN_ROOT}` / `${PLUGIN_ROOT}` bên trong plugin) vào cấu hình user để hoạt động ổn định ngoài `cwd` gốc, bỏ qua lớp Node và giữ độ trễ `< 4 ms` (giữ nguyên `plugins/tdq-workflow-agy/hooks.json` gọi thẳng nhị phân `5` entries / `3` events).

- **Bước 2 — Tổng quát hóa MCP Launcher & Add-on (`scripts/`):**
  - `tdq_mcp_launcher.mjs`: phân giải `pluginRoot` (`PLUGIN_ROOT -> CLAUDE_PLUGIN_ROOT -> CODEX_PLUGIN_ROOT -> import.meta.url/..`) và `pluginData` (`PLUGIN_DATA -> CLAUDE_PLUGIN_DATA -> TDQ_SETUP_STATE_DIR -> ~/.tdq/plugin-data/<host>`); thay đồng bộ mọi placeholder `${PLUGIN_ROOT}`, `${CLAUDE_PLUGIN_ROOT}`, `${PLUGIN_DATA}`, `${CLAUDE_PLUGIN_DATA}`; giữ nguyên proxy Caveman 1 tiến trình, fallback profile Chrome DevTools khi bị lock + vỏ bọc chống Keychain `-25307`, và `TDQ_LOG=0`.
  - `caveman_config.py`, `tdq_lsp.py`, `tdq_devtool_mcp.py`: thêm hỗ trợ `--host` + phân tích/cập nhật file TOML (`~/.codex/config.toml` bằng parser/writer chuẩn không phụ thuộc lib ngoài trên Python 3.9+, bảo toàn comment/section khác qua backup `.bak`) bên cạnh `~/.claude.json`, `~/.claude/settings.json` và `~/.gemini/config/mcp_config.json`; `tdq_lsp.py` và `cli/mod.rs` (`is_graphify_excluded_rel`) thêm `claude-plugin`, `codex-plugin` vào danh sách loại trừ; `tdq_rust_cli.py` thêm tìm nhị phân trong `claude-plugin/bin`, `codex-plugin/bin` và đọc manifest `.claude-plugin`/`.codex-plugin`.
  - `rtk_integration.py`, `tdq_graphify.py`, `tdq_ccr.py`, `tdq_archify.py`, `tdq_vision_diff.py`, `tdq_sandbox.py`: giữ parity 100% giữa 3 host qua thư mục `scripts/` đồng bộ.

- **Bước 3 — Sinh một nguồn (`tools/build_multi_host_plugins.py`) & Cấu trúc 3 Plugin:**
  - **Thống nhất `K-1`:** Cập nhật `docs/kien-truc.md` (`K-1`) và `scripts/sync_plugin_scripts.py`: nguồn chân lý của 64 script runtime nằm tại `scripts/` (lọc theo manifest plugin trong `plugins/tdq-workflow-agy/manifest.json#scripts` + script mới như `tdq_setup_hosts.py`, `tdq_hook_exec.mjs`), còn `build_multi_host_plugins.py` đồng bộ LF sang cả 3 plugin (`--check` fail nếu bất kỳ plugin nào lệch). `build_agy_plugin.py` gỡ `cli_fixes_a/b` khỏi luồng mặc định (chỉ chạy khi truyền `--legacy-upstream`). `i18n_check.py` quét cả tài nguyên nguồn và bỏ qua file sinh tạm nếu đánh dấu `generated`, giữ `0` lỗi trên `skills/`, `agents/`, `rules/`.
  - **`claude-plugin/`:** `.claude-plugin/plugin.json`, `hooks/hooks.json` (`{"hooks": {...}}`), `.mcp.json` (`${CLAUDE_PLUGIN_ROOT}`), `CLAUDE.md` (ngắn gọn, rõ thứ tự ưu tiên: nạp ở mức plugin, không ghi đè `<project>/CLAUDE.md`), 4 `agents/*.md` (`tdq-reviewer.md` có cả `tools: [Read, Grep, Glob]` lẫn `disallowedTools: [Edit, Write, MultiEdit, NotebookEdit, Bash]`, `permissionMode: plan`, `model: inherit`), 5 `skills/` (nối 100% tính năng 7 pha + add-on sang công cụ Claude).
  - **`codex-plugin/` & `.agents/plugins/marketplace.json`:** `.codex-plugin/plugin.json` kèm `plugin.json` gốc (`name`, `version`, `description`, `skills`, `mcpServers`, `hooks`, `interface`), `hooks.json` (`--host codex`, giữ trường đúng `codex 0.179.0`), `.mcp.json` + `config.toml.template`, `AGENTS.md` (`<= 32 KiB`, nêu rõ thứ tự cây thư mục `$CODEX_HOME/AGENTS.md` -> `<project>/AGENTS.md` và tránh xung đột), 5 `skills/`, và `codex-agents/*.toml` (do `RawPluginManifest` không khai báo `agents`, trình setup cài vào `~/.codex/agents/*.toml` và bật `[features] multi_agent_v2 = true`, với `tdq-reviewer.toml` đặt `sandbox_mode = "read-only"`).

- **Bước 4 — Đa host `tdq-setup` (`scripts/tdq_setup_hosts.py`) & `install.py`:**
  - `scripts/tdq_setup.py`: truyền cờ `--host antigravity|claude|codex|all|auto`; **chỉ** gọi luồng Antigravity khi host là `antigravity` (hoặc `auto` đang chạy trong IDE Antigravity khi không truyền `--host` khác), dọn xung đột luồng cũ v1 ở `L2438` khi gọi qua module mới `scripts/tdq_setup_hosts.py`.
  - `scripts/tdq_setup_hosts.py` & `install.py`: quét (`--scan-json`), hỏi duyệt 1 lượt ở chat thường (khớp nguyên tắc `tdq-setup` không tự ý cài trước khi duyệt), ghi file nguyên tử kèm `.truoc-tdq.bak` rollback, xử lý xoay khóa file EXE / symlink `~/.local/bin/tdq`, cấu hình đúng thư mục từng host và giữ hoàn toàn sạch bí mật (mọi kiểm thử 9Router trên Windows `$TDQ_REMOTE_TEST_HOST` đọc cấu hình/key từ biến môi trường và `$CODEX_HOME` tạm).

| Trạng thái / Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| `apply_patch` trên Codex | Đường dẫn đích chạm `docs/tdq/state.json` hoặc ngoài `Chạm:` ở `implement`/`qc` | Chặn (`permissionDecision: "deny"`) + giải thích tự nhiên | Fail-closed nếu nội dung patch thiếu header hoặc có ký tự đường dẫn bất hợp lệ |
| `PreToolUse` cho phép trên Codex | Không tạo `updatedInput` (allow hoặc tiêm ngữ cảnh) | Bỏ field `permissionDecision`, xuất `{}` hoặc `additionalContext` | Tránh lỗi `unsupported permissionDecision:allow` của `codex 0.179.0` |
| Tool MCP dạng `mcp__plugin_<p>_<s>__<t>` | Tool do plugin Claude phát ra | Bóc đúng tên server `<s>` để so khớp policy / baseline | Từ chối fail-closed nếu server ngoài danh sách tin cậy |
| Chạy `tdq_setup.py --host codex\|claude` từ trong Antigravity | Có cờ `--host` tường minh khác `antigravity` | Đi thẳng vào nhánh `claude` / `codex` (hoặc cả hai với `all`) | Không bị hàm phát hiện host Antigravity cướp luồng xử lý |
| Lỗi giữa chừng khi cài đặt / nâng cấp | Kiểm tra smoke thất bại hoặc lỗi I/O | Phục hồi nguyên trạng tệp cấu hình từ `.truoc-tdq.bak` | Giữ cờ `--dry-run` không ghi đĩa; xử lý khóa file EXE/symlink an toàn |

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Hãy hình dung hệ thống giống một củ sạc đa chấu chuẩn quốc tế. Phần lõi bên trong chỉ làm một bản duy nhất, còn ba đầu cắm giúp gắn vừa khít vào Antigravity, Claude Code và Codex mà không phải chép tay rời rạc.
- **Thuật ngữ:**
  - **Gói plugin theo host:** Thư mục chứa tệp khai báo, hook và danh sách công cụ viết đúng quy chuẩn riêng mà từng trình trợ lý AI biết cách tự nạp.
  - **Sinh một nguồn:** Cơ chế chỉ sửa mã nguồn dùng chung ở một chỗ rồi chạy script để tự động cập nhật đồng đều sang cả ba thư mục phân phối.
  - **Cổng bảo vệ đầu vào:** Bộ kiểm tra chạy ngay trước khi trợ lý sửa tệp hoặc chạy lệnh để ngăn ghi nhầm dữ liệu nhạy cảm hay phá hỏng lịch sử mã nguồn.

## 4. Yêu cầu bắt buộc

- Tuân thủ hiến chương `K-1..K-5` tại `docs/kien-truc.md` (kèm cập nhật mô tả `K-1` phản ánh đúng nguồn chân lý đa plugin tại `scripts/` -> `plugins/tdq-workflow-agy/`, `claude-plugin/`, `codex-plugin/`):
  - `K-1`: Rust <-> Python parity; 3 plugin khớp byte LF; `skills/` không nhúng code dài.
  - `K-2`: Chỉ `tdq state` ghi `docs/tdq/state.json` & `STATE.md`; `plugins/tdq-workflow-agy/hooks.json` giữ nguyên `3` events / `5` entries.
  - `K-3`: Hàm mới `<= 50` dòng (`cyc <= 10`, `cog <= 15`), `TDQ_LOG=0` -> `0 B` stderr, fail-closed, red->green TDD.
  - `K-4`: `plugins/tdq-workflow-agy/` giữ nguyên ngân sách (`AGENTS.md <= 2,150 B`, `rules/*.md <= 2,200 B`, tổng `<= 9,200 B`, `always_on <= 5,000 B`, `references/*.md <= 3,500` tok) và `i18n_check.py = 0`.
  - `K-5`: Đăng ký đầy đủ tệp mới vào `docs/tdq/models/` và chạy `tdq archify sync-master` giữ `gaps=0`; mọi báo cáo/Spec giữ sạch Zone 1 (`R16`/`R18`).
- **Delta bảo mật:** `0` secret, API key, mật khẩu SSH hoặc IP riêng tư trong mã nguồn/tài liệu git; giữ nguyên các thư mục di sản (`claude-export/`, `portable_src/`, `.claude/settings.json`).

## 5. Ràng buộc & rủi ro

- Tham chiếu Hiến chương: `K-1..K-5` — áp dụng trực tiếp tại `hooks/rust/tdq-dispatch/`, `scripts/`, `tools/`, `plugins/tdq-workflow-agy/`, `claude-plugin/`, `codex-plugin/` và `docs/tdq/models/`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Codex `0.179.0` không hỗ trợ nạp `agents/` trong `plugin.json` và mặc định tắt `multi_agent_v2` | Subagent Codex sẽ không xuất hiện nếu chỉ đóng gói trong `codex-plugin/` | Sinh `codex-agents/*.toml` và để `tdq-setup --host codex` cài sang `~/.codex/agents/` kèm bật `multi_agent_v2 = true` |
| Xung đột file `AGENTS.md` / `CLAUDE.md` khi mở lại chính repo `TDQ-Workflow-Antigravity` | Luật cho Claude/Codex bị trộn hoặc ghi đè file gốc dự án | Đặt file luật host cô lập bên trong `claude-plugin/`, `codex-plugin/` và mức user `~/.claude/`, `~/.codex/`, ghi rõ thứ tự ưu tiên |
| Thay đổi luồng `K-1` / rút `cli_fixes_a/b` làm hỏng bản `tdq-workflow-agy` | Gây drift hoặc gãy bộ test `test_agy_v2_budget.py` | Giữ `cli_fixes_a/b` sau cờ `--legacy-upstream`, khóa checksum 3 plugin và chạy toàn bộ bộ test Antigravity sau mỗi wave |
| Rò rỉ token 9Router hoặc địa chỉ IP nội bộ khi test host Windows (`$TDQ_REMOTE_TEST_HOST`) | Lộ thông tin nhạy cảm vào lịch sử Git | Đọc hoàn toàn từ biến môi trường và `$CODEX_HOME` tạm ngoài repo; kiểm regex secret + IP riêng tư ở bước QC |
| Gói `@openai/codex-win32-x64` bị thiếu trên máy test Windows | Chưa chạy được `codex` trên Windows từ xa | Kiểm tra sửa/cài lại gói trên máy test qua biến môi trường hoặc ghi nhận trung thực qua `lech add` nếu thiếu quyền |

## 6. QC & Definition of Done

| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Rust `cargo test --locked` (`HostKind::Codex` & `Claude` parity) | Unit + integration test đạt `100%` (gồm test mới cho `HostKind::Codex`, `apply_patch`, `MultiEdit`, `mcp__plugin_*`, `SessionStart`) | `261` unit + `6` integration đạt trên macOS (`0` failed) | Cô lập case phụ thuộc hệ tệp (như NTFS bit), sửa mã cho đến khi macOS/Linux xanh `100%` |
| Q2 | Chuẩn `claude-plugin/` & kiểm định `claude 2.1.352` | `claude plugin validate --strict --json claude-plugin/` trả `"success": true` (`0` errors, `0` warnings) và smoke hook `PreToolUse`/`Stop` trên `claude 2.1.352` PASS | `0 (greenfield)` — thử trên `plugins/tdq-workflow-agy/` ra `manifest: null`, `contents: []` | Sửa field manifest/frontmatter theo JSON báo lỗi; nếu dịch vụ model từ xa offline thì dùng kiểm thử CLI cục bộ với harness giả lập |
| Q3 | Chuẩn `codex-plugin/` & kiểm định `codex 0.179.0` | Khớp 100% schema `RawPluginManifest` + `PreToolUse`/`SessionStart`/`Stop`, `AGENTS.md <= 32 KiB`, `codex-agents/*.toml` hợp lệ, và smoke CLI `codex` (`macOS` + `$TDQ_REMOTE_TEST_HOST`) PASS | `0 (greenfield)` — `codex 0.179.0` sẵn sàng trên macOS (`hooks=true`, `plugins=true`); Windows đang thiếu gói con `@openai/codex-win32-x64` | Nếu dịch vụ model từ xa hoặc máy Windows lỗi gói NPM, xác minh trọn bộ schema + `codex plugin marketplace add` cục bộ + Rust `--host codex` harness và ghi `lech add` |
| Q4 | Bộ sinh một nguồn, `0` drift & ngân sách `K-4` | Chạy `build_multi_host_plugins.py` 2 lần cho hash LF giống hệt; `sync_plugin_scripts.py --check` = `0 drift` ở cả 3 plugin; `token_budget.py --kiem` = `0`; `i18n_check.py` = `0`; `plugins/tdq-workflow-agy/` giữ `AGENTS.md <= 2,150 B`, `rules/ <= 9,200 B`, `always_on <= 5,000 B` | `AGENTS.md = 2,121 B`, `rules/ = 8,260 B`, `always_on = 3,212 B`, `token_budget --kiem` (`checked=16 findings=0`), `0 drift` | Rút gọn văn bản tham chiếu vượt trần và chạy lại bộ đồng bộ LF trên tất cả file sinh |
| Q5 | Đa nền tảng `tdq-setup`, `install.py` & đủ add-on | Test cô lập `--host antigravity\|claude\|codex\|all`, `--dry-run`, `--scan-json`, `.bak` rollback và khóa symlink `tdq` PASS `100%`; đủ add-on (`LSP`, `Graphify`, `RTK`, `Caveman`, `CCR`, `Archify`, `Vision Diff`, `OS Sandbox`, `Chrome DevTools`, `Tavily`) chạy chuẩn trên 3 host | `archify status = current (133/133)`; `tdq_setup.py` đang có nhánh ép host Antigravity | Tách add-on tùy chọn (`chrome-devtools`, `tavily`) theo `Optional Add-on Gate` để không chặn phần lõi tìm kiếm 3 tầng |
| Q6 | Đóng gói `4/4` nhị phân Rust (`5` thư mục `bin/`) & Archify | Biên dịch mới đủ `4/4` target từ cùng SHA, khớp `SHA256SUMS` ở cả `5` thư mục (`prebuilt/`, `bin/`, `plugins/tdq-workflow-agy/bin/`, `claude-plugin/bin/`, `codex-plugin/bin/`), `build_agy_plugin.py --verify` PASS (`4/4`) và `tdq archify status` = `current` (`gaps = 0`) | `4/4` target đang ở bản `2.10.0 (800a1d01)` trên 3 thư mục `bin/` cũ | Nếu máy build Linux/Windows tắt hoặc lỗi mạng, giữ bản dự phòng đã xác minh cho OS đó và ghi nhận qua `lech add` |
| Q7 | Hồi quy toàn kho, bảo mật secret & log sạch | Trọn bộ pytest đa host + hồi quy (`>= 15` bộ) PASS `100%`, `TDQ_LOG=0` trả `0 B` stderr, `0` hit quét secret/IP trên diff, `0` tệp `.pyc` rò rỉ và các thư mục di sản giữ nguyên | `213` test hồi quy cũ PASS, `0` tệp `.pyc` | Sửa ngay test lỗi, xóa `.pyc` phát sinh và dọn secret trước khi chuyển sang pha QC |

DoD: Đủ `M1..M8` hoàn thành, `Q1..Q7` đạt kiểm chứng độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer` `VERDICT: PASS`) và bản Archify BA/Drilldown đạt `current`.

## 7. Câu hỏi còn mở

(RỖNG — toàn bộ nhánh quyết định đã chốt xong ở Vòng 1.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-19-2212-multi-host-claude-codex-plugins-preview.manifest.json -->
<!-- manifest_digest: e5a063226d0b6a7f9097dfbfc62122dd5dcf22f6a26dcb2af482454a820a46cf -->
<!-- tdq-archify-binding:end -->