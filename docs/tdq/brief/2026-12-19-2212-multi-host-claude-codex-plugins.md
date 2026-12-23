# BRIEF — Đóng gói đa nền tảng `claude-plugin` & `codex-plugin` (kèm Add-on & `tdq-setup`)

Ngày: 2026-12-19 · Request: `2026-12-19-2212-multi-host-claude-codex-plugins` · Domain: `code-build` · `muc_qc: ultra`

## Nguyên văn

> "okay vậy tôi muốn handle thêm một folder codex-plugin và một folder claude-plugin trong project này và mở request handle và resreach để đưa full tdq-workflow antigraviity và add-on của nó để full tương thích cho codex và claude và cả skill setup luôn nha"
>
> Câu trả lời phỏng vấn Vòng 1: `1A 2A 3A 4A cài codex máy này có thể lấy $TDQ_REMOTE_TEST_HOST (9Router wire_api=responses, Authorization=<9router-local-token>, default_subagent_model=gpt-6.1-sol) cho cả claude cli và codex cli để test và có thể gọi qua máy đó để test claude cli và codex cli trên máy đó - giữ thư mục cũ`

## Khám phá sản phẩm & Phạm vi (`B3`)

### B3
- **Archetype (`R20`):** `A3 pipeline-cli` (bộ đóng gói đa nền tảng, router hook Rust, MCP launcher, trình cài đặt đa host và kiểm thử tự động).
- **User Story Backbone:** `Cài đặt & Setup (install.py / tdq-setup --host) -> Khởi tạo phiên (SessionStart + Rules/AGENTS.md/CLAUDE.md) -> Bảo vệ công cụ & Tối ưu (PreToolUse + RTK/Caveman/MCP/Sandbox) -> Quy trình 7 pha & Subagent (tdq-deep/spec/plan/qc-report) -> Kiểm định & Đồng bộ (single-source generator + 4/4 binaries + claude/codex live tests)`.
- **Service Blueprint:**
  - *Frontstage:* 3 thư mục plugin độc lập sẵn sàng cài (`plugins/tdq-workflow-agy/`, `claude-plugin/`, `codex-plugin/`), 5 skills và lệnh `tdq-setup` theo host.
  - *Backstage:* Lõi Rust `tdq-dispatch` hỗ trợ đủ `HostKind::{Agy, Claude, Codex}`, bộ khởi chạy MCP đa biến môi trường `tdq_mcp_launcher.mjs`, trình cài đặt tách config theo từng công cụ và bộ sinh một nguồn giữ `0` độ lệch.
  - *Hỗ trợ:* `agent-lsp`, `rg`, `rtk`, `graphify`, `archify`, `chrome-devtools`, `tavily-primary`, cùng máy kiểm thử Claude/Codex trên macOS và Windows (qua 9Router cục bộ, không lưu secret trong repo).
- **Bucket 1 — Cốt lõi (`Now`):** Thêm `claude-plugin/` và `codex-plugin/` ngay ở gốc repo; mở rộng `tdq-dispatch` (`HostKind::Codex`, `apply_patch`/`shell`/`MultiEdit`, `SessionStart` đa host, `updatedInput` chuẩn Codex/Claude); mở rộng `tdq_mcp_launcher.mjs`, `caveman_config.py`, `tdq_lsp.py`, `tdq_devtool_mcp.py`, `tdq-setup` và `install.py` tương thích đủ add-on cho Antigravity, Claude Code và Codex.
- **Bucket 2 — Hoàn thiện & Bảo vệ (`MVP+ Now`):** Bộ sinh từ một nguồn gốc (`tools/build_multi_host_plugins.py`) kèm kiểm tra 0 drift và bất biến `2x` idempotent; cài đặt nguyên tử có `.bak` rollback bảo toàn cấu hình riêng của từng host; kiểm chứng thật qua `claude plugin validate --strict`, `codex 0.179.0`, máy Windows `$TDQ_REMOTE_TEST_HOST`, `4/4` nhị phân Rust và `tdq archify sync-master`.
- **Bucket 3 — Hoãn & Ngoài phạm vi (`Later / Out`):** Giữ nguyên các thư mục di sản (`claude-export/`, `portable_src/`, `.claude/settings.json`), không xóa hay sửa ngược hợp đồng `plugins/tdq-workflow-agy/`, không lưu khóa/mật khẩu thật vào kho mã nguồn và không tự động bump version/push khi chưa có lệnh duyệt cuối.

### Giả định & Bẫy
- **Rủi ro lộ khóa truy cập khi kiểm thử 9Router / SSH:** Không ghi bất kỳ token hay mật khẩu nào vào tệp cấu hình mẫu hay mã nguồn theo dõi bởi Git; khi test 9Router dùng cấu hình tạm cô lập (`$CODEX_HOME` hoặc biến môi trường).
- **Sai khác giao thức `PreToolUse` ở `codex-cli 0.179.0`:** Codex bật `additionalProperties: false` và **từ chối** `"permissionDecision": "allow"` nếu không đi kèm `"updatedInput"`, đồng thời gửi chỉnh sửa tệp dưới tên `apply_patch` (nhiều file trong một khối văn bản). Cần ánh xạ riêng `HostKind::Codex` trong `protocol.rs` và parser header của `apply_patch`.
- **Lệch đường dẫn nhị phân trong `hooks.json` giữa Windows và macOS/Linux:** Windows dùng `.exe`, macOS/Linux không dùng `.exe` và còn phụ thuộc kiến trúc `arm64`/`x64`. Cần cơ chế gọi/nhận diện nhị phân an toàn đa hệ điều hành trong bộ cài và bundle đóng gói.
- **Nguy cơ trôi mã giữa 3 plugin (`K-1`) & phá vỡ `plugins/tdq-workflow-agy/` (`K-4`):** Nhân đôi thủ công 62 script và 4 nhị phân sang 3 nơi sẽ lệch ngay lần sửa tiếp theo. Phải sinh từ một nguồn gốc, khóa kiểm tra byte LF và chạy lại toàn bộ bộ test `tdq-workflow-agy`.
- **Phụ thuộc `codex-win32-x64` trên máy Windows:** Khảo sát phát hiện gói NPM `@openai/codex` trên máy test Windows (`$TDQ_REMOTE_TEST_HOST`) đang thiếu `@openai/codex-win32-x64` — bước kiểm thử Windows cần kiểm tra/sửa gói hoặc ghi rõ ngoại lệ nếu bị chặn quyền.

## Hỏi đáp

1. **Vị trí thư mục mới:** Chọn **1A** — đặt `claude-plugin/` và `codex-plugin/` ngay tại thư mục gốc repo; giữ nguyên `plugins/tdq-workflow-agy/` và các thư mục cũ (`claude-export/`, `portable_src/`, `.claude/settings.json`).
2. **Cách đồng bộ mã giữa 3 nền tảng:** Chọn **2A** — duy trì một nguồn mã dùng chung và chạy bộ sinh tự động ra cả 3 plugin kèm kiểm tra 0 drift từng byte LF.
3. **Nâng cấp `tdq-setup` và `install.py`:** Chọn **3A** — hỗ trợ `--host antigravity|claude|codex|all` (mặc định tự nhận diện), cài đủ 3-tier search và add-on (LSP, Graphify, RTK, Caveman, CCR, Archify, Vision Diff, OS Sandbox, Chrome DevTools, Tavily) vào đúng tệp cấu hình riêng từng host kèm backup `.bak`, không đụng chéo nhau.
4. **Cài Codex CLI & kiểm chứng thực tế:** Chọn **4A** — đã cài `codex-cli 0.179.0` trên macOS và rà schema thực tế; kiểm chứng cả `claude 2.1.352` (local), `codex 0.179.0` (local + schema/stdin harness) và gọi kiểm thử thực tế trên máy test Windows (`$TDQ_REMOTE_TEST_HOST`) qua 9Router (cô lập token qua biến môi trường).
5. **Mức QC mặc định (`muc_qc`):** Tự suy diễn **`ultra`** vì thay đổi chạm lõi hook Rust (`protocol.rs`, `pre_tool_use`, `session_start`), 3 gói plugin đa nền tảng và trình cài đặt (bạn có thể yêu cầu hạ xuống `full` bất cứ lúc nào trước khi chốt Spec).
