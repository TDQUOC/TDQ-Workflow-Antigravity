# BÁO CÁO — Kiểm kê cơ chế chặn cứng TDQ Workflow và đề xuất chuyển sang nhắc nhở & hướng dẫn

Ngày: 2026-11-29 · Mã yêu cầu: 2026-11-29-1912-chuyen-chan-sang-nhac-nho (6/6 task)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow có hàng chục chốt chặn cứng ở hook Rust, hook Python, bộ lọc MCP ngoài và lệnh CLI, gây tắc nghẽn lặp lại với công cụ như Roblox Studio. Báo cáo này chưa sửa mã nguồn mà kiểm kê đủ mọi điểm chặn và giới hạn ba host. Chúng tôi so sánh ba phương án thiết kế và khuyến nghị giữ nhóm chốt bảo mật tối thiểu, hạ toàn bộ chốt quy trình và MCP ghi về nhắc nhở có hướng dẫn.

**Trước request (trạng thái/flow):** Triết lý ban đầu ngày 2026-07-29 chủ trương hook chỉ nhắc mà không chặn cứng vì lý do chưa duyệt, nhưng qua nhiều đợt bổ sung (search gate, LSP gate, approve gate và gói P0 MCP Quarantine), hệ thống đã phình lên 31 điểm chặn trong Rust, 33 điểm chặn trong Python hooks và 9 nhóm cổng từ chối ở CLI. Trải nghiệm thực tế trên Antigravity gặp ma sát mạnh nhất ở MCP bên thứ ba (như `robloxstudio`) do bị chặn lẻ từng tool mà agent không được phép tự duyệt.
**Sau request (trạng thái/flow):** Hoàn thành bộ hồ sơ kiểm kê và đề xuất kiến trúc mà không chỉnh sửa bất kỳ tệp mã nguồn nào ngoài `docs/`:
- **Kiểm kê toàn hệ thống:** Chuẩn hóa 94 bản ghi bằng chứng đối chiếu dòng mã thực (`EV-001` đến `EV-094`) phủ đủ Rust `tdq-dispatch`, Python fallback hooks, cổng CLI, MCP Quarantine P0 và 3 host (Antigravity, Claude Code, Codex).
- **Phát hiện 6 điểm lệch Rust ↔ Python và 3 giới hạn host:** Chỉ rõ Antigravity 2.0 chưa hỗ trợ chèn nhắc đồng bộ tại `PreToolUse` (chỉ có hàng đợi sau lượt hoặc `ask`/`force_ask`), lỗi rơi nhắc mềm trên `--host claude`, và 5 nguyên nhân cộng hưởng khiến MCP bên thứ ba bị kẹt.
- **So sánh 3 phương án và chốt 1 khuyến nghị:** Đưa ma trận đánh đổi giữa `PA1` (Mềm toàn phần), `PA2` (Cân bằng giữ chốt an toàn tối thiểu — **khuyến nghị**) và `PA3` (Chặn có lối thoát nhanh) kèm lộ trình 4 đợt cho request triển khai sau.
**Đã test gì:** Xác minh cơ học `QC-I1` (100% mã `[EV-xxx]` và `path:line` trong biên dòng thực, 0 placeholder, `git diff --name-only dev` chỉ dưới `docs/`), đối chiếu trực tiếp mã nguồn `QC-I2`, phản biện rủi ro đa host `QC-I3`, gắn nhãn độ tin cậy `QC-I4`, và chạy `doc_lint.py` trên toàn bộ brief, spec, plan, report.
**Kết quả test:** 94/94 bằng chứng khớp đường dẫn và biên dòng thực trên đĩa (`BAD=0`), 0 tệp mã nguồn ngoài `docs/` bị thay đổi, `doc_lint.py` thoát 0; hoàn thành 4/4 hạng mục DoD (`Q1`–`Q4`).
**Đầu ra:** `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`, `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl`, `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` · **Archify HTML:** `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.html`
**Giới hạn:** Request thuộc loại `investigate` theo đúng yêu cầu chưa chỉnh sửa mã nguồn; mọi đề xuất trong báo cáo cần người dùng chốt phương án trước khi mở request triển khai code riêng. Eval: chưa kích hoạt (opt-in).
**Lệch spec chờ duyệt:** không có.
**Git:** chưa commit (đang trên nhánh `docs/chuyen-chan-sang-nhac-nho`, sẽ hỏi duyệt commit và gộp về `dev`).

---

## 1. Toàn cảnh kiểm kê các điểm chặn cứng trong TDQ Workflow

Toàn bộ kết quả kiểm kê được neo vào sổ bằng chứng `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl` (94 bản ghi `[EV-001]`–`[EV-094]`, tất cả ở mức tin cậy **`Verified`** — đọc và đối chiếu trực tiếp trên đĩa).

| Lớp hệ thống | Số điểm chặn cứng xác minh | Phân loại mềm hóa (đánh giá kỹ thuật) | Bằng chứng đại diện |
|---|---:|---|---|
| **Rust `tdq-dispatch`** (`pre_tool_use.rs`, `stop_streak.rs`) | **31 điểm** (29 `PreToolUse` + 2 `Stop`; 0 điểm ở 6 event còn lại) | 17 chốt nên giữ cứng · 14 chốt có thể mềm hóa | `[EV-001]`–`[EV-031]` (`Verified`) |
| **Python fallback hooks** (`hooks/scripts/*.py` + delta plugin AGY) | **33 quy tắc chặn** (10 tệp khác xác minh 0 hard-block; 2 script chưa wire) | 17 chốt quy trình/tool có thể mềm hóa · 16 chốt an toàn/ranh giới | `[EV-039]`–`[EV-071]` (`Verified`) |
| **Cổng từ chối tầng CLI** (`tdq_state.py`, `doc_lint.py`) | **9 nhóm cổng** (LSP init, R14, Archify, R15, strict approve, phase, eval, zero-downgrade, doc_lint) | 6 nhóm đã có bypass hoặc nên giữ nhẹ · 3 nhóm giữ bất biến state | `[EV-072]`–`[EV-080]` (`Verified`) |
| **Giao thức 3 Host** (Antigravity, Claude Code, Codex) | **7 điểm cấu trúc giao thức** | 1 giới hạn cứng ở AGY `PreToolUse`, 2 lỗ hổng cần vá ở Rust | `[EV-032]`–`[EV-038]` (`Verified`) |
| **MCP Quarantine P0 & Lịch sử thiết kế** | **14 bằng chứng gốc rễ & mốc lịch sử** | Nguyên nhân ma sát lớn nhất với MCP bên thứ ba | `[EV-081]`–`[EV-094]` (`Verified`) |

### 1.1. Phân loại toàn bộ điểm chặn theo 4 tầng rủi ro

| Tầng rủi ro | Nhóm điểm chặn cụ thể | Mã & Bằng chứng | Đánh giá ma sát hiện tại | Chuyển sang `reminder`/`instruct`? |
|---|---|---|---|---|
| **Tầng 1 — Bảo mật & Phá hủy không thể hoàn tác** | Force-push Git (`--force`/`-f`), trailer AI (`Co-Authored-By`), nhánh AI cấm, `git push`/`reset --hard`/`clean -f` thiếu `git_grants` hoặc bởi subagent; lệnh shell RCE (`curl/wget/iwr \| bash/iex`) và `-ExecutionPolicy Bypass`; khóa byte tệp `tdq_lease` | `[EV-006]`–`[EV-011]`, `[EV-024]`–`[EV-026]`, `[EV-054]`, `[EV-064]`, `[EV-071]`, `[EV-088]` (`Verified`) | **Thấp** — chỉ kích hoạt khi có hành vi nguy hiểm thật | **Giữ chặn cứng** ở `PA2`/`PA3` (ở `PA2`, có thể dùng AGY `ask`/`force_ask` cho `git push` thay vì từ chối cộc lốc) |
| **Tầng 2 — Toàn vẹn State & Cô lập Subagent** | Ghi tay `docs/tdq/state.json`, `STATE.md`, `.tdq-runtime/**` (edit hoặc shell); subagent vai trò đọc (`explorer`, `reviewer`, `qc-tester`, `debugger`, `browser`) ghi file/shell ngoài shard; Codex ngoài `TDQ_CODEX_VUNG`; khóa `zero_downgrade` khi `work_kind=investigate` tường minh; P0 breaker/budget (khi thật sự kích hoạt) | `[EV-001]`–`[EV-004]`, `[EV-019]`, `[EV-020]`, `[EV-022]`, `[EV-023]`, `[EV-039]`–`[EV-044]`, `[EV-048]`, `[EV-052]`, `[EV-053]`, `[EV-055]`, `[EV-066]`, `[EV-079]` (`Verified`) | **Thấp–Trung bình** (trừ `budget` dính lỗi cộng dồn không lọc slug `[EV-090]` và `zero_downgrade` gán nhầm domain theo từ khóa `[EV-091]`) | **Giữ cứng lõi** (state/readonly subagent/lease); **làm mềm** `breaker` (half-open/warn) và `budget` (sửa lọc slug + cảnh báo mềm mặc định) |
| **Tầng 3 — Kỷ luật quy trình, Tìm kiếm & Stop** | Cổng duyệt sửa code khi còn cổng chờ (`TDQ:APPROVE`), `TDQ:TICK` (0 task `[~]`, >1 `[~]`, sửa liên tiếp >=3 Py / >=8 Rust), `TDQ:SEARCH` (bỏ qua LSP/Graphify), `TDQ:LSP` (`start_lsp` thiếu `language_id`, `blast_radius` quá rộng), `TDQ:SUBAGENT` (`swarm add`, `Workspace`), `TDQ:TEAM` (pha sớm / leader chạm file đã giao), `Stop` (`TDQ:UNFINISHED`, `TDQ:LOG`, `TDQ:TICK`, `TDQ:WORKTREE`) | `[EV-012]`–`[EV-018]`, `[EV-021]`, `[EV-027]`–`[EV-031]`, `[EV-045]`–`[EV-047]`, `[EV-049]`–`[EV-051]`, `[EV-056]`, `[EV-057]`, `[EV-059]`–`[EV-063]`, `[EV-065]`, `[EV-067]`–`[EV-070]` (`Verified`) | **Cao** — hay cắt ngang giữa luồng làm việc, buộc agent chạy lặp hoặc đổi cách làm | **Chuyển mạnh sang `reminder`/`instruct` + tự sửa tham số (`overwrite`)** cho `TICK`, `SEARCH`, `LSP`, `SUBAGENT`, `Stop LOG/TICK` (riêng `APPROVE` tùy phương án: giữ chốt nhẹ hoặc nhắc mạnh kèm 1 lần xác nhận) |
| **Tầng 4 — MCP Quarantine P0 & Cổng CLI** | MCP Quarantine (`mcp_policy.py` + `pre_tool_use.rs:1112` + `lsp_gate.py:186`) chặn mọi MCP tool ngoài 7 server nội bộ và ngoài 18 tiền tố đọc; cổng CLI (`init` LSP Rung 8, `approve spec` R14/Archify, R15 plan, `set phase=idle` report, `doc_lint.py`) | `[EV-005]`, `[EV-058]`, `[EV-072]`–`[EV-087]` (`Verified`) | **Rất cao ở MCP Quarantine** (điểm gây bức xúc chính trên `haolt`); **Thấp–Trung bình ở CLI** (đa số đã có cờ `--bo-qua-*`) | **Hạ MCP Quarantine về mặc định mềm (`warn`/`remind`)** hoặc tắt mặc định cho `write`, tách mã riêng khỏi `READONLY`, thêm trust cấp user theo server; giữ các cổng CLI có `--bo-qua-*` rõ ràng |

---

## 2. Giải phẫu nguyên nhân gốc rễ: Vì sao TDQ Workflow chặn nhiều & lệch giữa các lớp?

### 2.1. Năm nguyên nhân cộng hưởng ở MCP Quarantine P0 (ca điển hình `robloxstudio` trên `haolt`)

1. **Bật mặc định fail-closed và không có env override (`[EV-081]`, `Verified`):** `scripts/tdq_config.py:122` bật `"mcp_quarantine_enabled": True` mặc định, không có biến môi trường tắt nhanh như P1. Tệ hơn, Rust `pre_tool_use.rs:348-354` chỉ đọc `docs/tdq/config.json` trong dự án và bỏ qua `tdq-config.json` của plugin — nên tắt ở cấp plugin không có tác dụng trên hot-path Rust.
2. **Phép giao `baseline_trusted & trusted` vô hiệu hóa cấu hình dự án (`[EV-082]`, `[EV-083]`, `[EV-084]`, `Verified`):** Danh sách gốc ở `scripts/defaults/mcp-policy.default.json:4-12` đóng kín 7 server nội bộ (không có `robloxstudio`, `unity`, `figma`, `github`…). Vì cả Python (`scripts/mcp_policy.py:467`) lẫn Rust (`pre_tool_use.rs:1147`) đều tính `full_trusted = baseline_trusted & trusted`, mọi khai báo `trusted_servers` hay `mcp_policy.py preset apply` ở dự án đều không thể nâng một MCP ngoài lên mức tin cậy.
3. **Duyệt lẻ từng `server::tool` kèm SHA-256, không có wildcard `--server` (`[EV-085]`, `Verified`):** `scripts/mcp_policy.py:806` bắt buộc đủ 2 tham số `server` và `tool`; một server có 15–30 tool ghi như Roblox Studio sẽ tạo 15–30 lần chặn rời rạc.
4. **Nghịch lý tự duyệt và dùng nhầm mã thẻ `[TDQ:READONLY]` (`[EV-086]`, `[EV-087]`, `Verified`):** Agent tuân thủ quy tắc an toàn không tự chạy lệnh `approve` để vượt chốt kiểm tra quyền, nên buộc phải dừng lại nhờ người dùng copy-paste PowerShell; đồng thời mã chặn lại dùng chung `[TDQ:READONLY]` — thẻ hướng dẫn `tools/patches/gate_guidance.json:95` vốn viết cho *"Subagent vai trò chỉ đọc gọi công cụ đổi file"*, gây hiểu nhầm trực tiếp.
5. **Trôi kiến trúc so với mốc `2026-07-29` và `soul.md` (`[EV-092]`, `[EV-093]`, `[EV-094]`, `Verified`):** Tài liệu quy chuẩn `skills/tdq-conventions/references/reminder-codes.md:50` vẫn ghi chỉ có 4 điểm chặn, trong khi thực tế đã lên 8+ mã chặn cứng. Điều này vi phạm trực tiếp bất biến chống kẹt `2026-10-03` (`docs/kien-truc.md:92-93`) và làm giảm chất lượng/runtime theo `soul.md:30`.

### 2.2. Sáu điểm lệch pha (Drift) giữa Rust `tdq-dispatch`, Python gốc và Plugin AGY

| # | Điểm lệch phát hiện | Rust `tdq-dispatch` | Python gốc / Plugin AGY | Bằng chứng |
|---|---|---|---|---|
| 1 | Ngưỡng `TDQ:TICK` edit streak | Nhắc mềm ở `4..8`, chặn từ `>= 8` | Chặn cứng ngay từ `>= 3` (`edit_gate.py:416`) | `[EV-014]`, `[EV-050]` (`Verified`) |
| 2 | Ngưỡng `TDQ:UNFINISHED` Stop streak & terminal reasons | Thả sau 2 lần (`dem > 2`), tập `TERMINAL_STOP_REASONS` riêng | Thả sau 3 lần (`dem > 3`), tập terminal khác (`_common.py:120`) | `[EV-030]`, `[EV-061]`, `[EV-065]` (`Verified`) |
| 3 | Leader sửa tay `state.json` / `STATE.md` | Chặn cứng mọi agent (`pre_tool_use.rs:1808`) | Chỉ nhắc `remind(TDQ:STATE)` với leader (`edit_gate.py:248`) | `[EV-020]`, `[EV-044]` (`Verified`) |
| 4 | Nhóm chặn `bash_gate.py` (git grants, force-push, RCE, approve shell) | Chặn cứng đầy đủ | Root `hooks/scripts/bash_gate.py` bỏ trống; chỉ bản plugin AGY có | `[EV-006]`–`[EV-011]`, `[EV-024]`, `[EV-028]`, `[EV-071]` (`Verified`) |
| 5 | Tự sửa tham số (`overwrite`) ở `lsp_gate` | Tự điền `language_id` đơn ngữ, nhưng chặn `blast_radius` | Root Python chặn hết; plugin AGY tự `overwrite` cả `blast_radius` | `[EV-017]`, `[EV-029]`, `[EV-059]`, `[EV-060]` (`Verified`) |
| 6 | Lỗi deadlock P0 `budget_caps` | Cộng dồn toàn file `.tdq-agent-telemetry.jsonl` không lọc slug | `tdq_timing.py:448-475` cũng không lọc slug → `reset-breaker` không mở được | `[EV-002]`, `[EV-090]` (`Verified`) |

---

## 3. Khác biệt giao thức 3 Host và 3 điều kiện kỹ thuật bắt buộc trước khi mềm hóa

| Sự kiện | Antigravity 2.0 (`HostKind::Agy`) | Claude Code (`HostKind::Claude`) | Codex CLI (`>= 0.147.0`) |
|---|---|---|---|
| **`PreToolUse` — Cho chạy + Nhắc ngay (Sync Remind)** | **KHÔNG hỗ trợ** (`ag_hooks.md:306-320`, `[EV-032]`). Chỉ có thể trả `allow` và đẩy nhắc vào `pending-reminders-<sid>.jsonl` (tới mô hình ở `PostInvocation`/`PreInvocation` **sau khi tool đã chạy**). | **Hỗ trợ đầy đủ** (`permissionDecision: "allow"` + `additionalContext`, `protocol.rs:256-279`, `[EV-033]`). | **Hỗ trợ đầy đủ** ở giao thức host (`additionalContext`, `codex-native-layers.md:66,73`, `[EV-038]`), nhưng `.codex/hooks.json` hiện chỉ wire 2 matcher Python. |
| **`PreToolUse` — Hỏi xác nhận native (`ask`) & Sửa tham số** | Có `decision: "ask" \| "force_ask"` (nhưng `DecisionKind` ở `protocol.rs:59-65` **chưa cài**) và `overwrite` (`[EV-032]`). | Có `permissionDecision: "ask"` và `updatedInput`, nhưng `protocol.rs:273` return sớm nên **chưa gộp được `additionalContext` + `updatedInput`** (`[EV-033]`). | Hỗ trợ `ask` ở giao thức host; chưa nối Rust `HostKind` (`[EV-037]`). |
| **`Stop` — Cho dừng + Nhắc cùng lượt** | **KHÔNG hỗ trợ** (`ag_hooks.md:518`, `[EV-035]`): `reason` chỉ chèn khi `decision == "continue"`. | `stop_streak.rs:155-157` trả `allow` → `{}`; `protocol.rs` chưa sinh top-level `systemMessage` (`[EV-036]`). | Hỗ trợ chuẩn Claude ở host nhưng TDQ cố ý không wire `Stop` ở `.codex/hooks.json`. |

**Ba việc kỹ thuật bắt buộc phải sửa đồng thời khi chuyển sang `reminder`/`instruct`:**
1. **Vá hố đen hàng đợi nhắc trên `--host claude` (`[EV-034]`, `Verified`):** Hiện `queue_remind_once` (`pre_tool_use.rs:101`) ghi vào `pending-reminders` rồi trả `allow` → `{}` trên Claude, mà Claude không có `PreInvocation`/`PostInvocation`, nên lời nhắc mềm bị mất im lặng. Cần sửa helper thành host-aware (`Agy` → deferred queue; `Claude`/`Codex` → sync `additionalContext`).
2. **Khai thác `DecisionKind::Ask` trên Antigravity (`[EV-032]`, `Verified`):** Với các thao tác cần xác nhận thay vì từ chối cứng (ví dụ MCP `destructive` lần đầu hoặc `git push`), dùng `decision: "ask"` / `"force_ask"` trên AGY thay cho `deny` để hiện hộp thoại xác nhận native thay vì bắt người dùng mở terminal chạy CLI.
3. **Gộp `additionalContext` + `updatedInput` trong `to_claude_json` (`[EV-033]`, `Verified`):** Bỏ nhánh return sớm tại `protocol.rs:273` để một lệnh vừa tự sửa tham số an toàn (như `blast_radius`, `Workspace: "inherit"`, `rtk rewrite`) vừa gửi hướng dẫn cho mô hình.

---

## 4. So sánh 3 phương án thiết kế và Phản biện rủi ro (`QC-I3`)

### 4.1. Ma trận so sánh 3 phương án

| Tiêu chí | PA1 — Mềm toàn phần *(Remind-Only)* | PA2 — Cân bằng giữ chốt an toàn tối thiểu *(ĐỀ XUẤT KHUYẾN NGHỊ)* | PA3 — Chặn có lối thoát nhanh *(Fast Escape Hatch)* |
|---|---|---|---|
| **Triết lý mặc định** | Chuyển 100% hook sang `allow` + `reminder`/`instruct`; chặn cứng chuyển sang công tắc opt-in `strict` | **Mặc định mềm cho quy trình & MCP `write`**, chỉ giữ chặn cứng đúng **Tầng 1 + lõi Tầng 2** (bảo mật/phá hủy, state, subagent readonly) | Giữ hầu hết điểm chặn cứng như hiện nay, bổ sung lối thoát nhanh (`--server` wildcard, biến env bypass, 1-click unlock) |
| **Xử lý MCP Quarantine P0** | Tắt chặn hoàn toàn; chỉ nhắc 1 lần khi gọi verb `destructive` trên server ngoài baseline | Đặt mặc định chế độ `warn` (nhắc + hướng dẫn, không chặn `write`); chỉ dùng `ask`/chặn với `destructive` trên server chưa tin cậy; thêm danh sách tin cậy cấp user `~/.tdq/mcp-policy.json` hỗ trợ theo server; tách mã `[TDQ:MCP-POLICY]` khỏi `[TDQ:READONLY]` | Giữ `mcp_quarantine_enabled=true` mặc định; thêm `approve --server <srv>`, biến `TDQ_MCP_QUARANTINE_ENABLED=0`, và để Rust đọc cả `tdq-config.json` của plugin |
| **Xử lý cổng quy trình (`SEARCH`, `TICK`, `LSP`, `SUBAGENT`, `Stop`)** | Tất cả chuyển sang `reminder`/`instruct` (nhắc ở `PreInvocation`/`PostInvocation` trên AGY, sync `additionalContext` trên Claude) | **Hạ toàn bộ nhóm này sang `reminder`/`instruct` + tự sửa tham số (`overwrite`)**: `TICK`, `SEARCH`, `LSP` (`overwrite` `language_id`/`blast_radius`), `SUBAGENT` (`overwrite` `Workspace`), `Stop` `LOG`/`TICK` nhắc sớm ở `PostInvocation`/`PreToolUse`; `UNFINISHED` giữ tối đa 1 nhắc tiếp hoặc thả mềm | Giữ nguyên chặn cứng cho `SEARCH`, `TICK`, `LSP`, `Stop`; đồng bộ lại ngưỡng Rust và Python cho khớp nhau |
| **Xử lý chốt an toàn cốt lõi (`GIT` phá hủy, `RCE`, `STATE`, `READONLY` subagent, `APPROVE`)** | Đều hạ sang nhắc (chỉ bật cứng khi user đặt `strict`) | **Giữ chặn cứng (nhỏ gọn, ~10 quy tắc không gây ồn):** `git push --force`, `Co-Authored-By`, nhánh AI cấm, `curl\|bash` / `-ep bypass`, ghi tay `state.json`/`.tdq-runtime/`, cô lập subagent `READONLY`, khóa `tdq_lease`; riêng `APPROVE` và `zero_downgrade` chuyển thành **nhắc mạnh + tùy chọn `strict`** (hoặc giữ ở `work_kind=investigate` tường minh) | Giữ chặn cứng tất cả (~25+ quy tắc) |
| **Ma sát UX thực tế** | **Thấp nhất** (0 chặn đột ngột) | **Rất thấp** (không bao giờ chặn MCP ngoài hay chặn vòng lặp tìm kiếm/tick; chỉ dừng khi chạm thao tác phá hủy thật sự) | **Vẫn còn ma sát lần đầu** ở mỗi dự án/server mới trước khi gõ lệnh bypass |
| **Rủi ro mất an toàn (`QC-I3`)** | **Cao** — model yếu (Flash/Haiku) dễ bỏ qua lời nhắc trên AGY (do AGY nhắc trễ sau khi tool đã chạy!), dẫn tới ghi hỏng `state.json`, subagent đọc sửa source code, hoặc force-push | **Thấp (kiểm soát được)** — mọi hành vi có thể phá hủy dữ liệu hoặc làm hỏng state machine đều còn chốt cứng; các quy tắc quy trình cho phép agent tự sửa ở bước kế tiếp mà không phá hỏng dữ liệu | **Thấp về kỷ luật, Trung bình về cấu hình** — nếu nới `trusted_servers` cấp repo dễ mở lại lỗ hổng repo độc hại; nếu không nới thì vẫn phiền user |
| **Mức khớp với `soul.md` & `docs/kien-truc.md`** | Khớp `2026-07-29`, nhưng yếu ở bảo vệ Tầng 1 (`soul.md`) với model yếu | **Khớp cao nhất** — khôi phục tinh thần `2026-07-29` + bất biến chống kẹt `2026-10-03` + giữ đúng ranh giới chất lượng Tầng 1 của `soul.md` | Trung bình — giảm triệu chứng nhưng giữ nguyên tư thế phòng thủ gây nhiễu |

### 4.2. Phản biện rủi ro theo từng nhóm điểm đề xuất hạ cấp (`QC-I3`)

1. **Hạ `MCP Quarantine` (`EV-005`, `EV-058`) từ `deny` xuống `warn`/user-trust:**
   - *Rủi ro nếu hạ:* Một MCP server lạ từ repo không tin cậy có thể gọi tool xóa/chạy mã từ xa không hỏi trước.
   - *Cách kiểm soát ở PA2:* Không tin cậy mù theo `docs/tdq/mcp-policy.json` của repo untrusted; đặt danh sách tin cậy theo server ở **cấp user** (`~/.tdq/mcp-policy.json` ngoài repo), nhắc cảnh báo rõ với verb `write` và dùng `decision: "ask"` (AGY/Claude) cho verb `destructive` chưa có trong user trust.
2. **Hạ `TDQ:SEARCH` (`EV-057`) và `TDQ:TICK` (`EV-012`–`EV-014`, `EV-049`–`EV-050`) xuống `reminder`/`instruct`:**
   - *Rủi ro nếu hạ:* Agent có thể quay lại thói quen grep mò tốn token hoặc quên tick plan liên tục; trên AGY, lời nhắc chỉ tới **sau** khi lệnh grep/edit vừa chạy xong (`[EV-032]`).
   - *Cách kiểm soát ở PA2:* Nhắc rõ hành động sửa ngay kèm tên lệnh (`start_lsp` / tick plan) vào `PostInvocation` trên AGY và sync `additionalContext` trên Claude; phần kiểm soát chất lượng cuối cùng vẫn được chốt ở pha `QC` và `tdq_finish.py` thay vì cắt ngang từng thao tác nhỏ.
3. **Hạ `TDQ:LSP` (`EV-017`, `EV-018`, `EV-029`, `EV-059`, `EV-060`) xuống `overwrite` + `reminder`:**
   - *Rủi ro nếu hạ:* Gọi `start_lsp` thiếu `language_id` trên repo đa ngôn ngữ hoặc `blast_radius` quá rộng có thể làm treo `agent-lsp` (`[EV-017]`, `[EV-029]`).
   - *Cách kiểm soát ở PA2:* Ưu tiên **tự sửa tham số (`overwrite`)** cho những gì sửa được (`language_id` đơn ngữ, `scope="exported"`, `include_transitive=false`), chỉ giữ chặn nhẹ/nhắc lỗi rõ khi không thể tự sửa an toàn (như `changed_files` rỗng hoặc `>3` file trên `blast_radius`).
4. **Hạ `TDQ:APPROVE` (`EV-021`, `EV-028`, `EV-046`) và `Stop` (`EV-030`, `EV-031`, `EV-061`–`EV-063`):**
   - *Rủi ro nếu hạ:* Tái diễn ca `play3clone` (agent vội sửa code khi user chưa duyệt spec/plan) hoặc kết thúc lượt quên chạy `tdq_finish.py`.
   - *Cách kiểm soát ở PA2:* Chốt thành 1 biến cấu hình rõ ràng (`enforcement_profile: "guided" | "strict"`, mặc định `"guided"`): ở `"guided"`, bơm `[TDQ:APPROVE]` / `[TDQ:LOG]` như nhắc nhở bắt buộc kèm hướng dẫn xử lý ngay (hoặc giữ chặn duy nhất cho sửa code trước khi duyệt ở chế độ `"strict"` nếu bạn muốn), đồng thời giảm `Stop` streak xuống tối đa 1 lần nhắc thay vì kẹt 3–4 vòng.

---

## 5. Đề xuất khuyến nghị & Lộ trình triển khai cho request tiếp theo

**Khuyến nghị chính thức:** Chọn **PA2 — Cân bằng giữ chốt an toàn tối thiểu** với công tắc hồ sơ `enforcement_profile: "guided" (mặc định) | "strict"` trong `tdq-config.json` / `docs/tdq/config.json`.

### Lộ trình triển khai 4 đợt đề xuất (chưa thực hiện trong request này)

1. **Đợt 1 — Hạ tầng nhắc nhở đa host & vá lỗi nền (ưu tiên cao nhất):**
   - Sửa `queue_remind_once` (`pre_tool_use.rs:101`) thành host-aware (AGY deferred queue · Claude/Codex sync `additionalContext`).
   - Bổ sung `DecisionKind::Ask` trong `protocol.rs:59-65` cho AGY và gộp `additionalContext + updatedInput` trong `to_claude_json` (`protocol.rs:273`).
   - Cho Rust `read_p0_config_val` đọc cả cấu hình plugin `tdq-config.json` + env override, đồng thời sửa lỗi cộng dồn `budget_caps` lọc đúng theo `active_request`.
2. **Đợt 2 — Gỡ nút thắt MCP Quarantine P0 (giải quyết ngay vấn đề `robloxstudio` trên `haolt`):**
   - Tách mã cảnh báo MCP ra khỏi `[TDQ:READONLY]` (dùng `[TDQ:MCP-POLICY]`).
   - Chuyển mặc định MCP `write` sang nhắc mềm (`warn`) hoặc xác nhận native `ask` cho `destructive`; bổ sung tệp tin cậy theo server cấp user (`~/.tdq/mcp-policy.json`) và lệnh `mcp_policy.py approve --server <name>`.
3. **Đợt 3 — Chuyển cổng quy trình sang `reminder`/`instruct` & xóa drift Rust ↔ Python:**
   - Hạ `TDQ:SEARCH`, `TDQ:TICK`, `TDQ:SUBAGENT`, `TDQ:TEAM` (pha/assign), `Stop` (`LOG`/`TICK`/`UNFINISHED`) sang mô hình `guided` (`reminder`/`instruct` + `overwrite` tham số an toàn).
   - Đồng bộ 100% giữa Rust `tdq-dispatch`, root `hooks/scripts/*.py` và `plugins/tdq-workflow-agy/hooks/scripts/*.py` (xóa 6 điểm drift đã nêu ở §2.2 và dọn 2 script unwired `doc_file_gate.py`, `stop_batch_checker.py`).
4. **Đợt 4 — Đồng bộ tài liệu luật, build binary Rust & cập nhật plugin:**
   - Cập nhật `docs/kien-truc.md` (`## Đã chốt`) và `skills/tdq-conventions/references/reminder-codes.md` khớp 100% danh sách cổng thực tế.
   - Build lại `tdq-dispatch.exe`, chạy toàn bộ unit test + smoke E2E, rồi cài cập nhật cho Antigravity local và máy `haolt`.

---

## Thời gian

Request `2026-11-29-1912-chuyen-chan-sang-nhac-nho` · lane full · opened at 2026-11-29T19:14:25+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 1s | — [partial] | 1s [partial] | — [unavailable] | 1s [partial] | 0s [partial] | 1 |
| analyze | 4 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 2 min [partial] | 1 |
| spec | 37s | — [partial] | 8s [partial] | — [unavailable] | 8s [partial] | 29s [partial] | 1 |
| plan | 5 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 2 min [partial] | 1 |
| implement | 12 min | — [partial] | 6 min [partial] | — [unavailable] | 6 min [partial] | 6 min [partial] | 1 |
| Total | 22 min | — [partial] | 10 min [partial] | — [unavailable] | 10 min [partial] | 12 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source;no_confirmed_span_in_window
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Thân PR (soạn sẵn)

**Tóm tắt:** Kiểm kê đầy đủ toàn bộ các điểm chặn cứng trong TDQ Workflow (Rust `tdq-dispatch`, Python fallback hooks, MCP Quarantine P0, cổng CLI và giao thức 3 host) và đề xuất lộ trình chuyển sang mô hình `reminder` & `instruct` theo phương án cân bằng giữ chốt an toàn tối thiểu (`PA2`), chưa thay đổi mã nguồn.
**Trước/Sau:** Không sửa mã nguồn; xem sơ đồ trực quan so sánh hiện trạng và đề xuất tại `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.html`.
**Đã kiểm:**
- `QC-I1`: kiểm cơ học 94/94 bản ghi trong `evidence.jsonl` khớp đĩa (`BAD=0`), 0 file ngoài `docs/` (`git diff --name-only dev`)
- `QC-I2`–`QC-I4`: đối chiếu nguồn trực tiếp, phản biện rủi ro đa host và gắn nhãn độ tin cậy `Verified` trong `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`
- `py -3 -X utf8 scripts/doc_lint.py` pass exit 0 trên brief, spec, plan, report
**Rủi ro hồi quy:** Không có (chỉ bổ sung tài liệu khảo sát và đề xuất dưới `docs/`, không sửa bất kỳ tệp mã nguồn hay cấu hình runtime nào).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1912-chuyen-chan-sang-nhac-nho.manifest.json -->
<!-- manifest_digest: d255e5d048848c3b734bd9a4185fed9421cc5691572ea93f089d5c38dfe8ab8b -->
<!-- tdq-archify-binding:end -->