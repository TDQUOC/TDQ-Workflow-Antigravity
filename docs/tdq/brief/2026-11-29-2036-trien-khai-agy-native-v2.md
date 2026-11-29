# 2026-11-29-2036-trien-khai-agy-native-v2

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> mở request thực hiện xử lí tdq workflow theo Phương án B — Kiến trúc AGY-Native v2 từ đầu (KHUYẾN NGHỊ ĐÍCH) theo report và báo cáo trên giúp tôi

### Đọc hiểu bước đầu

- **Mục tiêu:** Triển khai thực tế **Phương án B — Kiến trúc `AGY-Native v2`** đã chốt trong 2 báo cáo [2026-11-29-1912-chuyen-chan-sang-nhac-nho.md](../reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md) (`PA2`) và [2026-11-29-1945-tai-thiet-ke-agy-nhanh.md](../reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md) (kèm đủ 8 biện pháp gia cố Red-Team `AV-1..AV-8`), chuyển `TDQ-Workflow-Antigravity` sang kiến trúc **100% Antigravity-only siêu nhẹ, chạy nhanh ngang Antigravity gốc ở Fast Path** trong khi giữ nguyên cột sống chất lượng `Spec → Plan → QC → Archify HTML` cho Deep Path.
- **Phạm vi dự kiến:**
  1. **Rust `tdq-dispatch` & `hooks.json` O(1) AGY-only:** Thêm `DecisionKind::Ask`/`ForceAsk` trong `protocol.rs`, chế độ `--profile guided|strict`, `--edit-guard` O(1) (fast-allow khi `idle`, bảo vệ `state.json`/`.tdq-runtime/`, `APPROVE` & `SCOPED-WRITE` khi Deep), `--mcp-guard` regex hẹp (`overwrite` cho `start_lsp`/`blast_radius` + `ask` cho MCP `destructive` ngoài `~/.tdq/mcp-policy.json` cấp user, tách `[TDQ:MCP-POLICY]`), `Stop --deep-only` O(1), `SessionStart --silent-on-idle`; xóa `PostToolUse`, `PreInvocation` động, `PostInvocation` và bỏ bọc `node.exe` trên đường nóng (installer sinh `<INSTALLER_BIN>` theo OS).
  2. **Prompt & Rules & Skills & Agents siêu gọn:** Bỏ pin 8.4 KB trong `~/.gemini/GEMINI.md`, nén `rules/AGENTS.md` xuống ~1.8 KB tĩnh 100% (3 làn có ngưỡng số + RIGHT/WRONG + <= 6 bất biến), tách `rules/domain-deep-workflow.md` (`model_decision`) + `glob` rules; hợp nhất 12 skills → 5 progressive skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`); thu gọn 8 agents → 4 agents (khóa `tools:` đọc thuần ở `tdq-reviewer` / `tdq-security-reviewer`, dùng `Workspace: branch` thay `tdq_team.py` worktree).
  3. **Dọn sạch 100% đa-host & legacy:** Xóa adapter/script/hook dành riêng cho Claude Code, Codex CLI, OpenCode, Aider, Paperclip, `tdq_portable`, và các file `.pyc` lọt gói; cập nhật `docs/kien-truc.md`, `reminder-codes.md`, build lại binary `tdq-dispatch`, chạy kiểm định & benchmark tốc độ thực đo.
- **Nhánh & trạng thái:** `lane=full`, `work_kind=build`, `loai_request=feature`, nhánh `feature/trien-khai-agy-native-v2` (từ `dev`). Toolchain sẵn sàng: `cargo 1.99.0`, `rustc 1.99.0`, `Python 3.13.15`, `Node v24.21.0`, `251` module test hiện hữu, bản hiện tại `0.111.0`.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: 42 skill trên đĩa (23 khớp bộ lọc, 19 ẩn), cộng skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-setup`, `tdq-lean` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành pipeline `full + build` cho đợt đại tu `AGY-Native v2` |
| Đã xét 35 skill khác (gồm 19 skill ẩn trên đĩa + các skill built-in khác lĩnh vực) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Đối chiếu vùng chạm 3 chiều (Triangulation)

| Vùng file chạm | Phát hiện qua lớp nào | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/{protocol.rs,main.rs,events/pre_tool_use.rs,events/session_start.rs,events/stop_streak.rs,events/mod.rs}` | Grep + Graphify (`handle_pre_tool_use_for_host`) | Thêm `DecisionKind::Ask/ForceAsk`, `--profile guided\|strict`, `--edit-guard` O(1), `--mcp-guard` regex hẹp (`overwrite` + `ask`), `Stop --deep-only`, `SessionStart --silent-on-idle`; biên dịch lại `tdq-dispatch.exe` |
| `scripts/mcp_policy.py`, `scripts/tdq_config.py`, `scripts/tdq_setup.py`, `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_simulate_verify.py` | Grep + Graphify (`evaluate_tool_call`) | Bổ sung user trust `~/.tdq/mcp-policy.json`, `approve --server`, tách `[TDQ:MCP-POLICY]`, gỡ pin 8.4 KB `GEMINI.md`, vá Windows `Path`/`PATH` & `caveman` `.cmd` `EINVAL` |
| `plugins/tdq-workflow-agy/{plugin.json,hooks.json,rules/*,skills/*,agents/*,bin/*}` & `skills/` | Đọc trực tiếp + báo cáo `1945` | Dựng lớp `AGY-Native v2`: `AGENTS.md` ~1.8 KB, `domain-deep-workflow.md` (`model_decision`), 5 skills, 4 agents (`tools:` đọc thuần ở `tdq-reviewer`), `hooks.json` O(1) gọi thẳng binary |
| `tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, `scripts/build_portable.py` | Grep (`_HOOK_CMD_PREFIXES`) | Sinh `<INSTALLER_BIN>` theo OS (`bin\tdq-dispatch.exe` Win / `./bin/tdq-dispatch` Unix), cài cục bộ v2.0.0 và gỡ khối `<!-- TDQ:TOOLS -->` cũ khỏi `~/.gemini/GEMINI.md` |
| `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`, ~52 script/hook non-AGY & test cũ tương ứng | Kiểm kê báo cáo `1945` (`t1-1-overhead-multihost.md`) | Xóa sạch khỏi nhánh này (lịch sử giữ nguyên ở `dev` / tag `v0.111.0`); tinh gọn lại bộ test AGY-v2 |

### Tri thức & quyết định đã chốt

- **Xóa sạch đa-host/legacy:** Xóa toàn bộ adapter/hook/script dành riêng cho Claude Code, Codex, OpenCode, Aider, Paperclip, portable bundle và các test chỉ khóa hành vi đa-host/cũ khỏi nhánh này (lịch sử còn nguyên trên git).
- **Lõi Deep Path giữ & tinh gọn:** Giữ nguyên các script lõi đã chạy ổn (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_setup.py`, `tdq_finish.py`, `mcp_policy.py`, `doc_lint.py`, `tdq_simulate_verify.py`, `tdq_mcp_launcher.mjs`) và viết mới hoàn toàn lớp `AGY-Native v2` (`AGENTS.md` ~1.8 KB, `domain-deep-workflow.md`, 5 skills, 4 agents, `hooks.json` O(1), Rust `tdq-dispatch`, `install_agy_plugin.py`).
- **Phiên bản & phạm vi cài đặt:** Nâng lên **`v2.0.0`**, biên dịch `tdq-dispatch.exe`, cài và kiểm chứng thực tế trên **Antigravity local máy này** (không đụng máy `haolt`, không push).
- **Mức QC đã chốt:** **`ultra`** — DoD + `cargo test` + trọn bộ `pytest` AGY-v2 + smoke E2E + đo lại benchmark tốc độ Trước → Sau + live runtime test trên plugin cài thật + 1 subagent QC độc lập (`tdq-qc-tester`).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất 11 nguồn nghiên cứu web chính thống ở request `2026-11-29-1945-tai-thiet-ke-agy-nhanh` |
| Interview | CÓ | Đã chốt đủ 4 quyết định: xóa sạch đa-host, giữ lõi Deep Path + viết mới lớp AGY-v2, nâng `v2.0.0` cài local (không đụng `haolt`), và `muc_qc=ultra` |
| Archify BA preview (`spec`) | CÓ | Bắt buộc theo `work_kind=build` (`_archify_gate`) — trực quan Trước → Sau của kiến trúc `AGY-Native v2` |
| Triển khai theo module (`implement`) | CÓ | 6 module rõ ràng: Rust `tdq-dispatch` → MCP/Config/Launcher → Lớp `AGY-Native v2` (rules/5 skills/4 agents/`hooks.json`) → Dọn đa-host & tinh gọn tests → Build `v2.0.0` + cài local → Benchmark & cập nhật docs |
| QC độc lập + Live runtime (`ultra`) | CÓ | Người dùng chốt `muc_qc=ultra` — `cargo test` + `pytest` trọn bộ AGY-v2 + `tdq_simulate_verify.py` + benchmark thực đo + 1 subagent `tdq-qc-tester` độc lập |

## Hỏi đáp

1. **Xử lý tệp đa-host và legacy cũ:**
   - **Trả lời:** Xóa sạch các tệp đa-host/legacy khỏi nhánh này (toàn bộ lịch sử vẫn còn nguyên ở git tag `v0.111.0` / commit cũ) và tinh gọn lại bộ test khớp đúng `AGY-Native v2`.
2. **Mức độ "từ đầu" cho tầng script Deep Path:**
   - **Trả lời:** Giữ & tinh gọn các script lõi Deep Path đã chạy ổn (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_setup.py`, `tdq_finish.py`, `mcp_policy.py`, `doc_lint.py`) + viết mới hoàn toàn lớp `AGY-Native v2` (`rules/AGENTS.md`, 5 skills, 4 agents, O(1) `hooks.json`, Rust `tdq-dispatch`, installer) để vừa sạch gọn vừa ít rủi ro hồi quy.
3. **Phiên bản mục tiêu & phạm vi cài đặt thực tế:**
   - **Trả lời:** Nâng lên `v2.0.0`, biên dịch `tdq-dispatch.exe`, cài và verify trên Antigravity local máy này thôi (chưa đụng máy `haolt`).
4. **Mức QC cho request này:**
   - **Trả lời:** `ultra` — như `full`, thêm live runtime test trên plugin cài thật + 1 subagent QC độc lập kiểm lại.

