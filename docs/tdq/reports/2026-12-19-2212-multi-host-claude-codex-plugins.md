# REPORT — Đóng gói Đa nền tảng Claude Code & OpenAI Codex cho TDQ-Workflow

Ngày: 2026-12-20 · Yêu cầu: `2026-12-19-2212-multi-host-claude-codex-plugins` · Nhánh: `feat/multi-host-claude-codex-plugins` · QC: `ultra` (PASS) · Phiên bản: `v2.10.0`
Tài liệu liên quan: [Spec](../spec/2026-12-19-2212-multi-host-claude-codex-plugins.md) · [Plan](../plan/2026-12-19-2212-multi-host-claude-codex-plugins.md) · [QC](../qc/2026-12-19-2212-multi-host-claude-codex-plugins.md)

> **Tóm tắt dễ hiểu:** Hệ thống đã mở rộng toàn bộ quy trình, bộ công cụ phụ trợ và trình cài đặt của TDQ-Workflow sang hai gói plugin gốc cho Claude Code và OpenAI Codex. Mọi thành phần lõi bằng Rust, script điều phối và kỹ năng đều sinh tự động từ một nguồn chung duy nhất nên không lo lệch phiên bản. Gói Antigravity nguyên bản và các thư mục tương thích cũ vẫn được giữ nguyên ổn định, bảo đảm nhẹ ngữ cảnh. Toàn bộ 11 đầu việc và 7 tiêu chí nghiệm thu đều vượt qua 3 vòng kiểm định độc lập mức cao nhất.

## 1. Trước khi nâng cấp

- Chỉ có môi trường Antigravity dùng được đầy đủ bộ quy trình, kiểm soát an toàn và tìm kiếm ba tầng.
- Khi dùng Claude Code hoặc Codex, trợ lý thiếu tệp khai báo đúng chuẩn riêng, thiếu bộ phân tích bản vá đa tệp và chưa nhận đủ tên công cụ của hai nền tảng mới.
- Trình cài đặt cũ mặc định ép luồng cấu hình về Antigravity nên dễ bỏ sót hoặc ghi nhầm đường dẫn giữa các công cụ khác nhau.

## 2. Sau khi nâng cấp

```mermaid
flowchart LR
    Src["Một nguồn chung duy nhất<br/>Rust · Script · Skill · Agent"] --> Gen["Bộ sinh tự động và kiểm tra đồng bộ"]
    Gen --> Agy["Gói Antigravity<br/>Giữ nguyên ổn định"]
    Gen --> Claude["Gói Claude Code<br/>Đạt chuẩn strict"]
    Gen --> Codex["Gói OpenAI Codex<br/>Marketplace cục bộ và agent TOML"]
    Setup["Trình cài đặt đa host<br/>Tự nhận diện và sao lưu"] --> Agy
    Setup --> Claude
    Setup --> Codex
```

- **Nhân kiểm soát bằng Rust đa nền tảng:** Hỗ trợ cả ba môi trường, bóc tách từng đường dẫn tệp trong bản vá của Codex và chặn sửa nhầm kế hoạch khi dùng chỉnh sửa gộp trên Claude Code.
- **Hai gói plugin độc lập ở thư mục gốc:** Dựng hoàn chỉnh gói cho Claude Code kèm quy tắc đọc chỉ xem ở đánh giá viên, và gói Codex kèm danh mục marketplace nội bộ cùng cấu hình mẫu sạch.
- **Bộ chạy công cụ và add-on đồng bộ:** Tự nhận diện biến thư mục plugin theo từng công cụ, hỗ trợ thêm và cập nhật cấu hình TOML an toàn cho Codex bên cạnh JSON của Claude và Antigravity.
- **Trình cài đặt thông minh kèm hoàn tác:** Chỉ ghi thay đổi khi được yêu cầu rõ, tự động sao lưu tệp cũ trước khi sửa và hoàn nguyên nguyên trạng nếu gặp lỗi giữa chừng.

## 3. Kết quả kiểm định dễ hiểu

- Kiểm thử bằng Rust (`270` ca) và Python (`105` ca qua `13` bộ) đạt xanh hoàn toàn trên macOS, kèm `270/270` bài test Rust gốc chạy trực tiếp trên máy chủ Linux và kiểm chứng thực tế trên cả Windows lẫn Linux từ xa.
- Gói Claude Code vượt qua kiểm tra nghiêm ngặt của công cụ chính thức trên cả macOS, Windows và Linux với không một lỗi hay cảnh báo nào, đồng thời chạy thử trực tiếp thành công qua router trên Windows và Linux.
- Gói Codex được công cụ chính thức trên cả macOS, Windows và Linux nạp từ danh mục nội bộ, cài đặt thành công và chạy thử trực tiếp với bộ hook khởi tạo và kết thúc phiên chuẩn qua router.
- Bộ tài liệu, báo cáo kiểm định và cấu hình mẫu hoàn toàn không lộ địa chỉ mạng nội bộ, mã khóa hay đường dẫn cá nhân, đồng thời không phát sinh tệp biên dịch tạm trong các gói plugin.

---

## Chi tiết kỹ thuật (Zone 2)

### A. Đầu ra & Bằng chứng `Q1..Q7` (`11/11` task, `15/15` `tdq verify --all` PASS)

| Hạng mục | Phạm vi kỹ thuật chính | Kết quả đo thực tế | Trạng thái |
|---|---|---|---|
| **Q1** (`M1`) | `hooks/rust/tdq-dispatch/src/{protocol,main}.rs`, `cli/mod.rs`, `events/{post_tool_use,session_start,stop_streak}.rs`, `events/pre_tool_use/{mod,guards,mcp_policy,v2_policy,tests}.rs` | `cargo test --locked`: `264` unit + `6` bin = `270 passed, 0 failed`; `apply_patch` tước khóa `Path`/`TargetFile` giả mạo; `MultiEdit` mô phỏng mảng `edits[]` khóa sửa cấu trúc `plan_file`; `Stop`/`SubagentStop` dùng `handle_stop_streak_for_host` | PASS |
| **Q2** (`M3`) | `claude-plugin/` (`.claude-plugin/plugin.json`, `hooks/hooks.json`, `.mcp.json`, `tdq-config.json`, `README.md`, `agents/*.md`, `skills/*/SKILL.md`, `scripts/**`, `bin/**`) | `tests/test_claude_plugin_bundle.py`: `5 passed`; `claude plugin validate --strict --json`: `"success": true`, `0` lỗi, `0` cảnh báo trên cả 3 hệ điều hành (macOS `2.1.352`, Windows `2.1.353`, Linux `2.1.353`); `claude -p --plugin-dir` sống qua 9Router trên Windows & Linux PASS; `doc_lint.py claude-plugin/skills`: `0` lỗi (`lech #46` miễn root `CLAUDE.md`) | PASS |
| **Q3** (`M4`) | `codex-plugin/` (`.codex-plugin/plugin.json`, `plugin.json`, `hooks.json`, `.mcp.json`, `AGENTS.md`, `config.toml.template`, `tdq-config.json`, `README.md`, `codex-agents/*.toml`), `.agents/plugins/marketplace.json` | `tests/test_codex_plugin_bundle.py`: `5 passed`; `codex 0.179.0` trên cả macOS, Windows (`@openai/codex-win32-x64`) & Linux (`x86_64`) `plugin marketplace add` -> `plugin list --available --json` -> `plugin add tdq-workflow@tdq-workflow-local` & `codex exec` sống (`SessionStart`/`Stop` hooks + 9Router `cx/gpt-6.1-sol`) PASS; `tdq_hook_exec.mjs` gốc trên Linux `< 2 ms` PASS; `tdq-reviewer.toml` khóa `sandbox_mode = "read-only"`; `AGENTS.md <= 32 KiB`; `config.toml.template` dùng `[features] hooks = true` & `multi_agent_v2 = true` | PASS |
| **Q4** (`M5`) | `tools/build_multi_host_plugins.py`, `tools/patches/multi_host_templates.py`, `scripts/sync_plugin_scripts.py`, `tools/build_agy_plugin.py`, `docs/kien-truc.md` (`K-1`) | `tests/test_multi_host_builder.py`, `test_agy_v2_budget.py`, `test_plugin_scripts_parity.py`: `16 passed`; `--check` `2x` hash LF đồng nhất; `0 drift` 3 plugin; `token_budget.py --kiem` `checked=16 findings=0`; `i18n_check.py`: `0` dòng VI trên `108` tệp; giữ nguyên ngân sách `K-4` & `cli_fixes_a/b` sau `--legacy-upstream` | PASS |
| **Q5** (`M2`, `M6`) | `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_hook_exec.mjs`, `scripts/tdq_setup_hosts.py`, `scripts/tdq_setup.py`, `scripts/{caveman_config,rtk_integration,tdq_devtool_mcp,tdq_lsp,tdq_rust_cli,i18n_check}.py`, `tools/patches/agy_launchers.py`, `skills/tdq-setup/SKILL.md`, `install.py` | `32 passed` trên `4` bộ kiểm thử setup/launcher/add-on; thực thi thật không giả lập `apply_host_setup("claude"\|"codex", ..., with_caveman=True, with_full_mcp=True)` xanh; `--check-rtk` không ghi đĩa; Python `3.9` runtime `import install` đạt nhờ `from __future__ import annotations`; toàn bộ hàm mới `<= 50` LOC (`cyc <= 10`, `cog <= 15`) | PASS |
| **Q6** (`M7`) | `bin/`, `hooks/rust/tdq-dispatch/prebuilt/`, `plugins/tdq-workflow-agy/bin/`, `claude-plugin/bin/`, `codex-plugin/bin/`, `docs/tdq/models/`, `docs/architecture/` | Biên dịch mới trọn `4/4` nền tảng `darwin-arm64`, `darwin-x64`, `x86_64-unknown-linux-musl` (`static-pie` + `270/270` cargo test gốc trên Linux) & Windows MSVC tại `d954c20c`; `build_agy_plugin.py --verify` (`targets_verified: 4`) & `build_multi_host_plugins.py --verify-bins` (`dirs_verified: 5, targets: 4`) khớp `SHA256SUMS` và `bin-versions.json`; `tdq_archify.py status` = `current` (`required=134 covered=134 gaps=0`, `#3` đã build bổ sung hoàn chỉnh) | PASS |
| **Q7** (`M8`) | `tests/test_multi_host_security_hygiene.py`, `docs/tdq/qc/2026-12-19-2212-multi-host-claude-codex-plugins.md` | `47 passed` (trọn `13` bộ pytest: `105 passed`); `tdq_verify.py --all`: `15/15` biên nhận xanh (`git=d954c20c`); `TDQ_LOG=0` -> `0 B` stderr (Rust/Node/Python); `0` `.pyc`; `0` secret/IP riêng/đường dẫn cá nhân; giữ nguyên `claude-export/`, `portable_src/`, `.claude/settings.json` | PASS |

### B. Tóm tắt Kiểm định Độc lập `ultra` (`3` vòng)

- **Vòng 1 (`VERDICT: FAIL`):** Phát hiện `8` lỗi (`_build_host_hooks` thiếu chia 3 matcher và còn `SubagentStop`; `apply_antigravity_setup` sai tên `apply_setup_manifest`; `dispatch_cli` thiếu cờ `--apply-manifest` nên ghi đè khi chạy `--check-rtk`; `guards.rs` chưa tước khóa đường dẫn giả ở `apply_patch` và bỏ sót `MultiEdit edits[]`; `main.rs` chưa đi qua `handle_stop_streak_for_host`; `install.py` thiếu `from __future__ import annotations`; `tdq_mcp_launcher.mjs` thiếu `${CODEX_PLUGIN_DATA}`; `doc_lint` báo 4 `[R17]` + `codex_hooks` cũ).
- **Vòng 2 (`VERDICT: FAIL`):** Xác nhận vá hết `8` lỗi vòng 1, phát hiện thêm `1` lỗi `HIGH` tại `scripts/tdq_setup_hosts.py:360` do `caveman_config.wrap_mcp_config(...)` trả `list[str]` nhưng gọi `.get(...)` khi bật `with_caveman=True`.
- **Vòng 3 (`VERDICT: PASS`):** Sau khi tách `_apply_caveman_addon`, đồng bộ 3 gói plugin và chạy kiểm thử thực tế không mock, cả `tdq-reviewer` và `tdq-qc-tester` đều kết luận **`VERDICT: PASS`** với `0` lỗi tồn đọng. Hồ sơ chi tiết: [QC Report](../qc/2026-12-19-2212-multi-host-claude-codex-plugins.md).

### C. Danh sách Mục lệch Cần Người dùng Duyệt (`lech_spec`)

- **`#1` (`SCOPE`):** `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs` — bổ sung nhánh `HostKind::Codex` theo yêu cầu exhaustive match của Rust compiler.
- **`#2` (`HUB`):** `tools/patches/agy_launchers.py` — đồng bộ byte-identical `MCP_LAUNCHER_MJS` với `scripts/tdq_mcp_launcher.mjs` (đã tạo backup tại `refs/tdq-backups/2026-12-19-2212-multi-host-claude-codex-plugins/2`).
- **`#3` (`Q6` — Đã build bổ sung trên máy Linux `x86_64`):** Máy build Linux đầu tiên ngoại tuyến nên trước đó tạm giữ bản fallback `2.10.0`; sau đó đã biên dịch mới trực tiếp trên máy chủ Linux `x86_64` với Rust `1.100.1` (`target x86_64-unknown-linux-musl`, `static-pie`, `tdq-dispatch 2.10.0 (d954c20c)`), vượt qua `270/270` unit test gốc và đồng bộ `SHA256SUMS` / `bin-versions.json` trọn vẹn `4/4` nền tảng trên cả 5 thư mục `bin/`, kèm kiểm chứng sống cả `claude 2.1.353` lẫn `codex 0.179.0` qua 9Router trên Linux. Mục ghi nhận `#3` có thể duyệt khép lại cùng lượt commit.
- **`#4` (`Q3` — Đã khắc phục bổ sung trên Windows):** Trước đó máy Windows thiếu gói `@openai/codex-win32-x64`; sau khi cài bổ sung `@openai/codex@0.179.0` toàn cục, đã xác minh sống trên Windows cả `codex --version`, `plugin marketplace add`, `plugin add`, `codex exec` với hook `SessionStart`/`Stop` (cấu hình 9Router qua `cx/gpt-6.1-sol` và khóa API hợp lệ của 9Router) lẫn `claude plugin validate --strict` + `claude -p --plugin-dir` (đã dọn sạch môi trường thử nghiệm tạm). Mục ghi nhận `#4` trong sổ trạng thái có thể duyệt khép lại cùng lượt commit.
- **`#46` (`Q2`):** Bỏ `claude-plugin/CLAUDE.md` vì `claude plugin validate --strict` cấm đặt `CLAUDE.md` tại gốc plugin; quy tắc host đặt gọn trong `claude-plugin/README.md` và `skills/`.
- **`#5..#45` (`SCOPE`):** Các tệp nút và sidecar cache trong `docs/architecture/` và `docs/tdq/models/registry/nodes/` do lệnh `scripts/tdq_archify.py sync-master` tự động cập nhật khi đồng bộ bản đồ Master (`K-5`).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-19-2212-multi-host-claude-codex-plugins.manifest.json -->
<!-- manifest_digest: 4e0642bbe542d162e2a611a1ac2d4cb03351c9114af88967fbdfefed16d37511 -->
<!-- tdq-archify-binding:end -->