# PLAN — Ưu tiên mở interface question UI của Antigravity và agent thay vì chat

Ngày: 2026-11-28 · Spec: ../spec/2026-11-28-1537-uu-tien-interface-question-ui.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo bằng tdq_bench.py simulate (đội 12,3 phút so với main 18,3 phút, chênh 6,1 phút trên 9 task và 4 đợt với hệ số agent 1,5) (ĐÃ CHỐT: subagent)
Trạng thái plan: ĐÃ DUYỆT (đã xong Đợt 1-4, xử lý 2 phát hiện bảo mật trước Đợt 5)

> **Tóm tắt dễ hiểu:** Kế hoạch chia việc nâng cấp giao diện câu hỏi thành ba đợt gọn nhẹ với chín tác vụ kiểm chứng độc lập. Đợt đầu sửa đồng thời bốn nhánh tách biệt gồm bảng mã và hook Python, lõi hook Rust trên Windows, bảy tệp luật skill và khối ghim cấu hình toàn cục. Đợt hai biên dịch thêm bản Rust cho Linux và macOS rồi đóng gói lại plugin Antigravity. Sau đó các bộ kiểm thử hai nền tảng được cập nhật trước khi đồng bộ máy cục bộ có sao lưu. Đợt ba chốt log chạy mặc định và chạy trọn bộ kiểm thử.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Gỡ chặn ZERO-POPUP ở bảng mã, Hook Python/Rust, Luật Skill và Khối Ghim
- P2 — Build Rust 3 OS, Đóng gói Plugin AGY, Kiểm thử Parity và Đồng bộ Cục bộ
- P3 — Log & test bắt buộc
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | `tdq-implementer` (P1/P2 Python, Skills, Setup) | `inherit` | `high` | Giữ mặc định session; đổi model hoặc effort ngay khi duyệt nếu muốn |
| `implement` | `tdq-implementer` (T1.2 Rust hook & T2.1 SSH 3-OS) | `inherit` | `high` | Tác vụ lõi Rust + protocol 2 host; tự leo thang nếu gặp lỗi biên dịch |
| `qc` | `tdq-qc-tester` (`muc_qc = full`) | `inherit` | `high` | Độc lập chạy trọn bộ test Python, Rust, parity, smoke-e2e và meta-gate |
| `report` | Leader (báo cáo 4 phần + Archify HTML) | `inherit` | `medium` | Xuất cặp Markdown + HTML Trước/Sau kèm bằng chứng đo đạc thật |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase và phụ thuộc `Cần:` là bắt buộc — không đảo ngược.
2. Mỗi task: đánh `[~]` khi bắt đầu → viết/chạy test đỏ trước → sửa mã → chạy test xanh → đổi sang `[x]` NGAY vào file này.
3. Giữa các bước chạy `py -3 -X utf8 scripts/tdq_test.py vung-cham`; trọn bộ chạy ở bước chốt và QC.
4. Mọi lệnh chạm state của workflow trong test phải cách ly `TDQ_PROJECT_DIR=<thư mục tạm>` và `TDQ_KHONG_CHAM_MAY=1`.
5. QC FAIL → thêm task fix gọn vào cuối file này (không cần duyệt lại), lặp đến khi xanh 100%.
6. Không commit/push cho đến khi người dùng yêu cầu; không thêm trailer AI vào commit.
7. Tuân thủ 6 mã cấm cơ học (ANTI-1 Fake Red, ANTI-2 Blind Assertion, ANTI-3 Dirty State Git, ANTI-4 Late Tick, ANTI-5 Raw Dump, ANTI-6 Broad Area).

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng thực thi `PreToolUse` | Cả Rust (`pre_tool_use.rs`) lẫn Python (`ask_gate.py`, `_patch_ask_gate`) trả `deny` mã `ZERO-POPUP` cho `ask_question` / `AskUserQuestion` | Cho phép (`allow`) công cụ hỏi native ở mọi phase; chỉ nhắc mềm `[TDQ:ASK]` không chặn ở `implement`/`qc` thiếu `implement_pause` (Claude bỏ `permissionDecision`, AGY xếp hàng `PostInvocation`) |
| Thành phần chạm | 9 mã `hard_deny` (chứa `ZERO-POPUP`), 13 mã `guidance`, 7 mã `lean_removed` (chứa `ASK`); 7 tệp `skills/`, `AGENTS.md`, `tdq_setup.py`, `docs/claude-md-mau.md` và 3 tệp máy cục bộ cấm popup | 8 mã `hard_deny`, 14 mã `guidance` (chứa `ASK`), 7 mã `lean_removed` (chứa `ZERO-POPUP`), giữ đúng 23 mã `all_agy_codes`; luật ưu tiên native UI + tóm tắt kèm link + fallback chat đánh số ở CLI |

*Đối chiếu sơ đồ kiến trúc:* Tham chiếu trực tiếp bản HTML Trước/Sau đã duyệt [2026-11-28-1537-uu-tien-interface-question-ui-preview.html](../spec/2026-11-28-1537-uu-tien-interface-question-ui-preview.html) và manifest băm `docs/tdq/spec/2026-11-28-1537-uu-tien-interface-question-ui-preview.manifest.json`. Các task P1 ánh xạ 1–1 vào 2 biểu đồ luồng (Hook kiểm soát ở T1.1/T1.2; Trải nghiệm luật & đồng bộ ở T1.3/T1.4), P2 đóng gói 3 OS, khóa parity và đồng bộ cục bộ.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI/skills (`scripts/i18n_check.py`) · `utf8_io` · `TDQ_LOG=0` tắt log, `TDQ_LOG=1` bật mặc định kèm ISO timestamp · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · `scripts/` không import `hooks/` · chỉ `tdq_state.py` ghi `state.json`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `gate_guidance.json` (23 mã `all_agy_codes`, đổi `ZERO-POPUP` ↔ `ASK`) | `tools/patches/gate_guidance.json` (`T1.1`) | `T1.1` (`gate_guidance.py`, `agy_hooks.py`), `T1.2` (`protocol.rs`), `T2.1` (`build_agy_plugin.py`), `T2.2` (`test_hooks_dual_protocol.py`) |
| `can_nhac(state: dict, phase: str) -> bool`, `xu_ly_ask(payload: dict, state: dict \| None, host: str) -> dict \| None` | `hooks/scripts/ask_gate.py` (`T1.1`) | `T1.1` (`agy_hooks.py`, `test_ask_gate.py`), `T2.2` (`test_hooks_dual_protocol.py`, `test_rust_dispatch_parity.py`) |
| `HookDecision::inject_no_decide(model_text: impl Into<String>) -> Self` | `hooks/rust/tdq-dispatch/src/protocol.rs` (`T1.2`) | `T1.2` (`pre_tool_use.rs`), `T2.2` (`test_rust_dispatch_parity.py`) |
| `handle_ask_tool(ctx: &InvocationContext, host: HostKind, sid: &str) -> RouteOutcome` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`T1.2`) | `T2.1` (`bin/tdq-dispatch-*`), `T2.2` (`test_rust_dispatch_parity.py`, `test_hook_dispatch_r1_r3.py`) |
| `KHOI_HUONG_DAN` (Claude `AskUserQuestion`) & `KHOI_HUONG_DAN_AGY` (AGY `ask_question`) | `scripts/tdq_setup.py` (`T1.4`) | `T1.4` (`docs/claude-md-mau.md`, `test_agy_host_setup.py`, `test_claude_md_core.py`), `T2.3` (đồng bộ `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md`) |

## P1 — Gỡ chặn ZERO-POPUP ở bảng mã, Hook Python/Rust, Luật Skill và Khối Ghim

- [x] **T1.1** (e10m) Hoán đổi mã `ZERO-POPUP` ↔ `ASK` trong bảng 23 mã guidance và gỡ chặn cứng trong hook Python `ask_gate.py` + `agy_hooks.py` — Test: `py -3 -X utf8 -m pytest tests/test_gate_guidance.py tests/test_ask_gate.py -q`
  - Req: `§2 #2, §3c, §6 Q1-Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` tổng 23 mã `all_agy_codes`, 7 mã `lean_removed_codes`, và không chạm `pre_tool_use.rs`
  - Chạm: `tools/patches/gate_guidance.json`, `tools/patches/gate_guidance.py`, `hooks/scripts/_common.py`, `hooks/scripts/ask_gate.py`, `tools/patches/agy_hooks.py`, `tests/test_gate_guidance.py`, `tests/test_ask_gate.py`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/state.json` (chỉ đọc) | Produces: `gate_guidance.json` (8 `hard_deny`, 14 `guidance` gồm `ASK`, 7 `lean_removed` gồm `ZERO-POPUP`), `can_nhac(state, phase) -> bool`, `xu_ly_ask(payload, state, host) -> dict | None`
  - Neo & Công cụ: edit_file tại `tools/patches/gate_guidance.json`, `tools/patches/gate_guidance.py` (`GUIDANCE_TABLE`), `hooks/scripts/ask_gate.py` (`main`, `can_nhac`), `hooks/scripts/_common.py` (`AGY_CODES`), `tools/patches/agy_hooks.py` (`COMMON_PY`, `_patch_ask_gate`)
  - Trước → Sau: `ask_gate.py` và `_patch_ask_gate` chặn `deny` `ZERO-POPUP` → luôn `allow` công cụ hỏi, chỉ nhắc mềm `TDQ:ASK` khi `phase in ("implement", "qc")` và `implement_pause` rỗng (Claude `decide=False`, AGY `queue_pending_reminder` + `allow`)
  - Tiêu chí chấp nhận (EARS): KHI gọi `ask_question` hoặc `AskUserQuestion` ở `analyze`/`spec`/`plan`/`idle` hoặc khi đã khai `implement_pause`, HỆ THỐNG PHẢI trả `allow` im lặng (exit 0); KHI gọi ở `implement`/`qc` thiếu `pause`, HỆ THỐNG PHẢI nhắc mềm `[TDQ:ASK]` đúng 1 lần mỗi lượt và không trả `deny` hay `permissionDecision`
  - Logic cốt lõi: Xóa nhánh `ZERO-POPUP` trong `ask_gate.py` và `_patch_ask_gate`; tách hàm thuần `xu_ly_ask`; cập nhật thẻ 4 phần tiếng Việt + `model_hint` ASCII `<= 160` ký tự cho mã `ASK` ở cả `gate_guidance.json` lẫn `gate_guidance.py`; đổi `ZERO-POPUP` thành `ASK` trong `_common.py` và `agy_hooks.py`
  - Ca góc hiểm & Assert: `implement_pause={}` rỗng phải bị coi như chưa pause; gọi lặp lần 2 trong cùng lượt phải im lặng; `assert len(gate_guidance.ALL_AGY_CODES) == 23` và `assert "permissionDecision" not in out["hookSpecificOutput"]`

- [x] **T1.2** (e12m) Gỡ nhánh `ZERO-POPUP` trong Rust `tdq-dispatch`, thêm `inject_no_decide` và `handle_ask_tool` khớp 100% Python, biên dịch và test Windows x64 — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§2 #1, §3c, §6 Q1, Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ 8 hard-deny gate còn lại (`APPROVE`, `GIT`, `TEAM`, `STATE`, `READONLY`, `VUNG`, `SUBAGENT`, `UNFINISHED`) và giao thức CLI
  - Chạm: `hooks/rust/tdq-dispatch/src/protocol.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `bin/tdq-dispatch.exe`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `tools/patches/gate_guidance.json` (nhúng qua `include_str!`), `TdqState.implement_pause` | Produces: `HookDecision::inject_no_decide`, `handle_ask_tool`, `bin/tdq-dispatch.exe`
  - Neo & Công cụ: edit_file tại `hooks/rust/tdq-dispatch/src/protocol.rs` (`HookDecision`, `to_claude_json`) và `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`handle_pre_tool_use_for_host`); run_command chạy cargo test --locked và cargo build --release --locked sao chép sang `bin/tdq-dispatch.exe`
  - Trước → Sau: `pre_tool_use.rs` trả `deny_with_block("ZERO-POPUP")` cho cả 2 host → `handle_ask_tool` trả `HookDecision::allow()` im lặng ngoài `implement`/`qc`, và nhắc mềm `[TDQ:ASK]` (AGY `queue_remind_once` + `allow`; Claude `inject_no_decide` bỏ `permissionDecision`) khi ở `implement`/`qc` thiếu `implement_pause`
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq-dispatch.exe --event PreToolUse` với `ask_question` ở `analyze`/`spec`, HỆ THỐNG PHẢI xuất `{"decision":"allow"}`; KHI chạy `--host claude --event PreToolUse` với `AskUserQuestion` ở `implement` thiếu `pause`, HỆ THỐNG PHẢI xuất `additionalContext` chứa `[TDQ:ASK]` và KHÔNG chứa khóa `permissionDecision`
  - Logic cốt lõi: Thêm cờ `#[serde(skip)] pub omit_permission_decision: bool` trên `HookDecision` + phương thức `inject_no_decide`; trong `handle_ask_tool` kiểm tra `has_active_pause(state.implement_pause.as_ref())`, `already_reminded`, và ghi log chuẩn `TDQ_LOG=1/0`; bổ sung unit test Rust cho cả 2 host
  - Ca góc hiểm & Assert: `state.json` vắng mặt hoặc `implement_pause: {}` rỗng; `assert_eq!(out["decision"], "allow")` ở AGY và `assert!(hso.get("permissionDecision").is_none())` ở Claude

- [x] **T1.3** (e10m) Đảo luật 7 tệp `skills/` sang ưu tiên giao diện câu hỏi native kèm tóm tắt tài liệu và dự phòng chat, cập nhật `token-budget.json` và `test_luat_gate_chat.py` — Test: `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py -q ; py -3 -X utf8 scripts/i18n_check.py ; py -3 -X utf8 scripts/token_budget.py`
  - Req: `§2 #3, §6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` tiếng Anh chuẩn tầng `skills/`, luật 6 ký hiệu cho phép, luật `Next step:` và đường kẻ cuối `---`
  - Chạm: `skills/tdq-conventions/SKILL.md`, `skills/tdq-conventions/references/user-facing-block.md`, `skills/tdq-conventions/references/approval.md`, `skills/tdq-conventions/references/reminder-codes.md`, `skills/tdq-intake/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `docs/tdq/token-budget.json`, `tests/test_luat_gate_chat.py`
  - Cần: Không
  - Giao tiếp: Consumes: luật `skills_and_agents.py` (tự đổi `AskUserQuestion` → `ask_question` khi đóng gói AGY) | Produces: 7 tệp skill ưu tiên native UI + `docs/tdq/token-budget.json` khớp hash
  - Neo & Công cụ: edit_file tại `skills/tdq-conventions/references/user-facing-block.md`, `skills/tdq-conventions/SKILL.md`, `skills/tdq-conventions/references/approval.md`, `skills/tdq-conventions/references/reminder-codes.md`, `skills/tdq-intake/references/interview.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md` và `tests/test_luat_gate_chat.py` (`CamPopupTest`); chạy `scripts/token_budget.py` cập nhật `docs/tdq/token-budget.json`
  - Trước → Sau: 7 tệp skill ghi `popup tool banned` / `chat approval only, no popup` → ưu tiên `AskUserQuestion` trên host hỗ trợ UI, in tóm tắt + `Xem đầy đủ tại:` trước khi mở UI ở cổng tài liệu, tự động fallback danh sách đánh số trong chat trên host CLI không có UI
  - Tiêu chí chấp nhận (EARS): KHI chạy `test_luat_gate_chat.py`, `i18n_check.py` và `token_budget.py`, HỆ THỐNG PHẢI đạt exit 0, 0 dòng còn ghi cấm popup, mọi `SKILL.md` `<= 3.500` token
  - Logic cốt lõi: Viết lại mục Hard Rule #1 trong `user-facing-block.md` thành 3 bước rõ (native UI first → summary+link before doc gates → numbered chat fallback on CLI hosts); cập nhật nhất quán 6 tệp còn lại dùng đúng tên `AskUserQuestion` để `skills_and_agents.py` dịch sạch sang `ask_question` cho AGY
  - Ca góc hiểm & Assert: Không để lọt tiếng Việt chưa gắn `i18n-allow` vào `skills/`; không để `SKILL.md` vượt trần token; `assert "is banned" not in content` cho `AskUserQuestion` và `assert "fallback" in content.lower()`

- [x] **T1.4** (e8m) Cập nhật khối ghim toàn cục (`scripts/tdq_setup.py`), bản mẫu `docs/claude-md-mau.md` và `tools/patches/agy_manifests.py` (`AGENTS.md`) — Test: `py -3 -X utf8 -m pytest tests/test_agy_host_setup.py tests/test_claude_md_core.py -q`
  - Req: `§2 #4, §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` tách biệt tuyệt đối token AGY (`ask_question`) vs Claude (`AskUserQuestion`) và trần `12.500` byte của `docs/claude-md-mau.md`
  - Chạm: `scripts/tdq_setup.py`, `docs/claude-md-mau.md`, `tools/patches/agy_manifests.py`, `tests/test_agy_host_setup.py`, `tests/test_claude_md_core.py`
  - Cần: Không
  - Giao tiếp: Consumes: `tdq_setup.MOC_MO` / `MOC_DONG` | Produces: `KHOI_HUONG_DAN` (Claude), `KHOI_HUONG_DAN_AGY` (AGY), `docs/claude-md-mau.md` đồng bộ, `AGENTS.md` generator mới
  - Neo & Công cụ: edit_file tại `scripts/tdq_setup.py` (`KHOI_HUONG_DAN`, `KHOI_HUONG_DAN_AGY`), `docs/claude-md-mau.md`, `tools/patches/agy_manifests.py` (`generate_two_tier_rules`), `tests/test_agy_host_setup.py`, `tests/test_claude_md_core.py`
  - Trước → Sau: Khối ghim và `AGENTS.md` cấm tuyệt đối popup UI → ưu tiên giao diện câu hỏi native (`ask_question` ở AGY, `AskUserQuestion` ở Claude), in tóm tắt + link trước cổng tài liệu, fallback chat đánh số `1a 2b 3c` ở CLI host; `AGENTS.md` nêu `Native Question UI First` + `TDQ:ASK` soft-remind
  - Tiêu chí chấp nhận (EARS): KHI chạy `test_agy_host_setup.py` và `test_claude_md_core.py`, HỆ THỐNG PHẢI xanh 100%, `docs/claude-md-mau.md` `<= 12.500` byte, `KHOI_HUONG_DAN_AGY` có `ask_question` và KHÔNG có `AskUserQuestion`
  - Logic cốt lõi: Giữ độ dài câu mới tương đương câu cũ để bảo toàn headroom `361` byte trong `docs/claude-md-mau.md`; bổ sung assert khóa chính sách ưu tiên UI và cấm hồi quy cụm `"CẤM mở popup"` trong `test_agy_host_setup.py` và `test_claude_md_core.py`
  - Ca góc hiểm & Assert: Rò rỉ `AskUserQuestion` vào `GEMINI.md` phải bị test bắt ngay; `assert size <= 12500` và `assert "CẤM mở popup" not in content`

**Xong P1 khi**: Cả 4 task T1.1–T1.4 đạt `[x]`, `cargo test --locked` trên Windows và 5 bộ test mục tiêu ở P1 xanh 100%, `i18n_check.py` và `token_budget.py` exit 0.

## P2 — Build Rust 3 OS, Đóng gói Plugin AGY, Kiểm thử Parity và Đồng bộ Cục bộ

- [x] **T2.1** (e10m) Biên dịch & test `cargo test --locked` trên SSH Linux (`ubuntu-100-95`) và SSH macOS (`mbair`), cập nhật binary trong `bin/` và đóng gói `plugins/tdq-workflow-agy/` — Test: `py -3 -X utf8 tools/build_agy_plugin.py --allow-host-only-skew ; py -3 -X utf8 scripts/tdq_meta_gate.py --plugin plugins/tdq-workflow-agy`
  - Req: `§2 #1, #2, §6 Q2, Q5` · Ngoài phạm vi: Không biên dịch `darwin-x64` (giao CI qua `--allow-host-only-skew`), không chạm máy user ở task này
  - Chạm: `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64`, `plugins/tdq-workflow-agy/`
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`
  - Giao tiếp: Consumes: nguồn Rust T1.2 + bảng mã T1.1 + skill T1.3 + manifest T1.4 | Produces: 3 binary đồng bộ trong `bin/` và gói `plugins/tdq-workflow-agy/` đã vượt meta-gate
  - Neo & Công cụ: `run_command` chạy scratch script `ssh_build.py` cho `linux` (`ubuntu-100-95`, musl) và `mac` (`mbair`, arm64), sau đó chạy `tools/build_agy_plugin.py --allow-host-only-skew` và `scripts/tdq_meta_gate.py --plugin plugins/tdq-workflow-agy`
  - Trước → Sau: `bin/tdq-dispatch-linux-x86_64`, `bin/tdq-dispatch-darwin-arm64` và `plugins/tdq-workflow-agy/` còn bản cũ chặn `ZERO-POPUP` → cả 3 binary và toàn bộ gói AGY mang hành vi mới và vượt meta-gate
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất build 3 OS và đóng gói plugin, HỆ THỐNG PHẢI có `cargo test --locked` xanh trên đủ 3 OS (Windows, Linux, macOS), `build_agy_plugin.py` và `tdq_meta_gate.py` trả exit 0
  - Logic cốt lõi: Đồng bộ nguồn Rust sang từng host SSH, chạy `cargo test --locked` rồi `cargo build --release --locked`, tải binary về `bin/`, dựng lại `plugins/tdq-workflow-agy/` và kiểm tra binary Windows trong plugin trả `{"decision":"allow"}` cho `ask_question`
  - Ca góc hiểm & Assert: Nếu SSH tạm gián đoạn không khôi phục được, áp dụng dự phòng §6 Q5 (`lech add` rõ nền tảng thiếu và bàn giao CI); `assert rc == 0` cho `meta_gate`

- [x] **T2.2** (e10m) Cập nhật 4 bộ kiểm thử dual-protocol, parity Rust/Python và R1–R3 dispatch khóa hành vi cho phép UI + nhắc mềm `TDQ:ASK` — Test: `py -3 -X utf8 -m pytest tests/test_hooks_dual_protocol.py tests/test_rust_dispatch_parity.py tests/test_hook_dispatch_r1_r3.py tests/test_hook_windows.py -q`
  - Req: `§2 #5, §6 Q1, Q2, Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi ca kiểm thử của 22 mã AGY khác và giữ nguyên cơ chế đối chiếu JSON parity tuyệt đối giữa Rust và Python
  - Chạm: `tests/test_hooks_dual_protocol.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_hook_dispatch_r1_r3.py`, `tests/test_hook_windows.py`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: gói `plugins/tdq-workflow-agy/` và `bin/tdq-dispatch.exe` từ T2.1 | Produces: 4 bộ test parity & dual-protocol xanh 100% khóa hành vi mới
  - Neo & Công cụ: edit_file tại `tests/test_hooks_dual_protocol.py` (`EXPECTED_23_CODES`, `LEAN_REMOVED_CODES`), `tests/test_rust_dispatch_parity.py` (`_case_zero_popup`), `tests/test_hook_dispatch_r1_r3.py`, `tests/test_hook_windows.py`
  - Trước → Sau: 4 bộ test đang khẳng định `ask_question` bị `deny` với `ZERO-POPUP` → khẳng định `ask_question` / `AskUserQuestion` trả `allow` im lặng ở `analyze`/`spec` và `allow` + nhắc mềm `[TDQ:ASK]` (đồng nhất Rust vs Python) ở `implement` thiếu `pause`
  - Tiêu chí chấp nhận (EARS): KHI chạy cả 4 tệp test trên plugin AGY và binary Rust mới, HỆ THỐNG PHẢI đạt 100% PASS cho mọi ca parity AGY và Claude
  - Logic cốt lõi: Đổi `ZERO-POPUP` sang `ASK` trong tập 23 mã kiểm thử; ở EC-10 và `_case_ask_soft_remind` kiểm 3 tình huống: (1) `analyze`/`spec` → `allow` im lặng, (2) `implement` không `pause` → `allow` + `ASK` pending/additionalContext (Claude không `permissionDecision`), (3) `implement` đã `pause` → `allow` im lặng
  - Ca góc hiểm & Assert: Parity phải khớp từng khóa JSON giữa `run_rust_hook` và `run_python_hook` ở cả `PreToolUse` lẫn `PostInvocation`; `assert out["decision"] == "allow"` và `assert "[TDQ:ASK]" in post_msg`

- [ ] **T2.3** (e5m) Đồng bộ cấu hình cục bộ theo xác nhận `3a`: cập nhật `<!-- TDQ:TOOLS -->` trong `~/.gemini/GEMINI.md`, `~/.claude/CLAUDE.md` và cài lại plugin `~/.gemini/config/plugins/tdq-workflow-agy/` — Test: `py -3 -X utf8 -c "import pathlib; g=pathlib.Path(r'C:/Users/admin/.gemini/GEMINI.md').read_text('utf-8'); c=pathlib.Path(r'C:/Users/admin/.claude/CLAUDE.md').read_text('utf-8'); a=pathlib.Path(r'C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy/rules/AGENTS.md').read_text('utf-8'); assert 'CẤM mở popup' not in g and 'CẤM mở popup' not in c and 'Zero-Popup' not in a; assert 'ask_question' in g and 'AskUserQuestion' not in g and 'AskUserQuestion' in c; print('LOCAL_SYNC_OK')"`
  - Req: `§2 #4, §6 Q4` · Ngoài phạm vi: Không sửa phần nội dung người dùng tự viết nằm ngoài khối `<!-- TDQ:TOOLS -->`; giữ bản sao lưu `.bak.*` trước khi ghi
  - Chạm: `docs/workinglog/2026-11-28.md`
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `tdq_setup.pin_agy_gemini_md`, `tdq_setup.ghim_huong_dan_tool`, `tools/install_agy_plugin.py`, gói `plugins/tdq-workflow-agy/` từ T2.1 | Produces: 3 tệp cấu hình cục bộ cập nhật sạch kèm `.bak.*` và kiểm chứng trực tiếp binary đã cài trả `{"decision":"allow"}`
  - Neo & Công cụ: `run_command` gọi hàm `pin_agy_gemini_md` (cho `C:/Users/admin/.gemini/GEMINI.md`), `ghim_huong_dan_tool` (cho `C:/Users/admin/.claude/CLAUDE.md`), `tools/install_agy_plugin.py --src plugins/tdq-workflow-agy --target C:/Users/admin/.gemini/config/plugins/tdq-workflow-agy --skip-rtk`, rồi smoke-test binary cục bộ với payload `ask_question`
  - Trước → Sau: 3 tệp cục bộ mang luật cấm popup và binary cũ trả `ZERO-POPUP` deny → cả 3 tệp mang luật ưu tiên UI mới, có sao lưu, và binary cài ở `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` trả `{"decision":"allow"}`
  - Tiêu chí chấp nhận (EARS): KHI chạy lệnh xác minh sau đồng bộ, HỆ THỐNG PHẢI in `LOCAL_SYNC_OK`, 0 cụm cấm popup còn sót, `GEMINI.md` không lộ `AskUserQuestion`, và binary cục bộ trả `decision == "allow"` cho `ask_question`
  - Logic cốt lõi: Chỉ chạy sau khi T2.2 xanh 100%; dùng chính hàm ghi nguyên tử có tạo `.bak.*` của `tdq_setup.py` và trình cài đặt chính thức `install_agy_plugin.py`
  - Ca góc hiểm & Assert: Nội dung ngoài `<!-- TDQ:TOOLS -->` trong `GEMINI.md` và `CLAUDE.md` giữ nguyên từng byte; `assert json.loads(smoke_out)["decision"] == "allow"`

**Xong P2 khi**: Cả 3 binary OS đồng bộ, gói `plugins/tdq-workflow-agy/` vượt `tdq_meta_gate.py`, 4 bộ test parity/dual-protocol xanh 100%, và 3 tệp cấu hình cục bộ cập nhật sạch kèm bằng chứng `LOCAL_SYNC_OK`.

## P3 — Log & test bắt buộc

- [ ] **T3.1** (e4m) Xác minh log service bật mặc định có timestamp ISO-8601 (`TDQ_LOG=1`) và im lặng hoàn toàn (`TDQ_LOG=0`) cho cả Rust `tdq-dispatch` và Python `ask_gate.py` — Test: `py -3 -X utf8 -m pytest tests/test_ask_gate.py -k log -q ; py -3 -X utf8 -c "import json, os, subprocess; p=json.dumps({'tool_name':'ask_question','tool_input':{'questions':[]},'session_id':'log-chk','cwd':'.'}); r0=subprocess.run(['bin/tdq-dispatch.exe','--event','PreToolUse'],input=p,text=True,capture_output=True,env=dict(os.environ,TDQ_LOG='0')); r1=subprocess.run(['bin/tdq-dispatch.exe','--event','PreToolUse'],input=p,text=True,capture_output=True,env=dict(os.environ,TDQ_LOG='1')); assert r0.returncode==0 and r0.stderr=='' and r1.returncode==0 and json.loads(r1.stdout)['decision']=='allow'; print('LOG_CHECK_OK')"`
  - Req: `§4, §6 Q1` · Ngoài phạm vi: Không sửa logic nghiệp vụ, chỉ khóa hợp đồng log runtime
  - Chạm: `hooks/scripts/ask_gate.py`
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `bin/tdq-dispatch.exe` và `hooks/scripts/ask_gate.py` | Produces: bằng chứng log bật mặc định có timestamp và `TDQ_LOG=0` im lặng tuyệt đối
  - Neo & Công cụ: run_command chạy kiểm chứng hàm `_log` trong `hooks/scripts/ask_gate.py` qua pytest và đối chiếu stderr của binary Windows với TDQ_LOG=0 và TDQ_LOG=1
  - Trước → Sau: Đảm bảo sau khi gỡ nhánh `ZERO-POPUP` và tách `handle_ask_tool`, cơ chế log bật mặc định có timestamp và công tắc tắt `TDQ_LOG=0` không bị rơi mất
  - Tiêu chí chấp nhận (EARS): KHI chạy với `TDQ_LOG=0`, stderr PHẢI rỗng hoàn toàn; KHI chạy với `TDQ_LOG=1`, `ask_gate.py` và `tdq-dispatch.exe` PHẢI chạy exit 0 và xuất dòng log khớp ISO-8601
  - Logic cốt lõi: Xác nhận trực tiếp trên binary biên dịch thật và hook Python không dùng mock
  - Ca góc hiểm & Assert: Kiểm tra cả trường hợp không đặt biến `TDQ_LOG` (mặc định bật) lẫn `TDQ_LOG=0`; `assert r0.stderr == ""` và `assert json.loads(r1.stdout)["decision"] == "allow"`

- [ ] **T3.2** (e8m) Chạy trọn bộ kiểm thử đơn vị Python, kiểm tra `smoke-e2e --changed` và `i18n_check.py` xác nhận 0 hồi quy trước khi vào vòng QC độc lập `full` — Test: `py -3 -X utf8 scripts/tdq_test.py tron-bo ; py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed`
  - Req: `§4, §6 Q6` · Ngoài phạm vi: Không tự đóng pha `qc`; nhiệm vụ của T3.2 là đảm bảo mã nguồn xanh 100% trước khi bàn giao sang vòng QC độc lập
  - Chạm: `docs/tdq/token-budget.json`
  - Cần: `T2.3`, `T3.1`
  - Giao tiếp: Consumes: toàn bộ thay đổi từ P1 và P2 | Produces: kết quả xanh toàn bộ bộ test Python + smoke-e2e nhánh thay đổi
  - Neo & Công cụ: `run_command` chạy `scripts/tdq_test.py tron-bo` và `scripts/tdq_test.py smoke-e2e --changed`
  - Trước → Sau: Chốt không còn test nào trong toàn bộ repo còn lệ thuộc hành vi cấm `ZERO-POPUP` cũ
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_test.py tron-bo` và `smoke-e2e --changed`, HỆ THỐNG PHẢI trả exit 0 với 0 test FAIL/ERROR
  - Logic cốt lõi: Nếu phát sinh ca kiểm thử lỗi thời nằm ngoài 9 bộ test đã rà, cập nhật đồng bộ theo hợp đồng mới rồi chạy lại cho đến khi xanh hoàn toàn
  - Ca góc hiểm & Assert: Không chấp nhận test skip giả hoặc lỗi encoding trên Windows; `assert exit_code == 0`

**Xong P3 khi**: Cả T3.1 và T3.2 đạt `[x]`, log `TDQ_LOG=1/0` đạt chuẩn và toàn bộ bộ test + `smoke-e2e --changed` xanh 100%.

## Cụm song song

Chia đợt theo phụ thuộc `Cần:` và tập `Chạm:` hoàn toàn tách rời giữa các task cùng đợt:
- **Đợt 1 (3 task chạy song song hoàn toàn, `Chạm:` 0 giao nhau):** `T1.1` (bảng mã + hook Python) ∥ `T1.3` (7 tệp `skills/` + `token-budget.json` + `test_luat_gate_chat.py`) ∥ `T1.4` (`tdq_setup.py` + `docs/claude-md-mau.md` + `agy_manifests.py`).
- **Đợt 2 (tuần tự sau `T1.1`):** `T1.2` (Rust `tdq-dispatch` nhúng `gate_guidance.json` mới và build Windows x64).
- **Đợt 3 (tuần tự sau P1):** `T2.1` (build SSH Linux & macOS + đóng gói `plugins/tdq-workflow-agy/` + meta-gate).
- **Đợt 4 (tuần tự sau `T2.1`):** `T2.2` (cập nhật và chạy 4 bộ test parity & dual-protocol trên plugin đã đóng gói).
- **Đợt 5 (2 task song song được sau `T2.2`):** `T2.3` (đồng bộ 3 tệp máy cục bộ) ∥ `T3.1` (kiểm log runtime `TDQ_LOG=1/0`).
- **Đợt 6 (chốt cuối):** `T3.2` (chạy trọn bộ test + `smoke-e2e --changed`).

## Luật file nóng (một file, nhiều task chạm)

- `hooks/scripts/ask_gate.py`: được khai ở `T1.1` (chủ ghi duy nhất) và `T3.1` (chỉ chạy xác minh log ở Đợt 5 sau `T2.2`) — xử lý theo **một chủ ghi duy nhất** (`T1.1`) và tuần tự qua `Cần: T2.2`, 0 xung đột song song.
- `docs/tdq/token-budget.json`: được khai ở `T1.3` (chủ ghi duy nhất) và `T3.2` (chỉ kiểm chứng ở Đợt 6 cuối cùng) — xử lý theo **một chủ ghi duy nhất** (`T1.3`) và tuần tự qua `Cần: T2.3, T3.1`, 0 xung đột song song.
- Mọi tệp khác trong toàn bộ kế hoạch xuất hiện đúng 1 lần duy nhất ở `Chạm:`.

## Definition of Done
Trỏ về §6 của spec `docs/tdq/spec/2026-11-28-1537-uu-tien-interface-question-ui.md` (6 hạng mục kiểm định, mức QC `full`):

- [ ] Q1 Hành vi `PreToolUse` không chặn công cụ hỏi và nhắc mềm `[TDQ:ASK]` nhất quán giữa Rust và Python trên 2 host (kèm log `TDQ_LOG=1/0`) — `py -3 -X utf8 -m pytest tests/test_ask_gate.py tests/test_rust_dispatch_parity.py -q`
- [ ] Q2 Hợp đồng bảng mã 23 mã (`hard_deny` 8 mã, `guidance` 14 mã gồm `ASK`, `lean_removed` 7 mã gồm `ZERO-POPUP`) và gói plugin AGY vượt meta-gate — `py -3 -X utf8 -m pytest tests/test_gate_guidance.py tests/test_hooks_dual_protocol.py -q ; py -3 -X utf8 scripts/tdq_meta_gate.py --plugin plugins/tdq-workflow-agy`
- [ ] Q3 Tầng luật skill ưu tiên native UI + dự phòng chat, đạt chuẩn tiếng Anh và ngân sách `<= 3.500` token — `py -3 -X utf8 -m pytest tests/test_luat_gate_chat.py -q ; py -3 -X utf8 scripts/i18n_check.py ; py -3 -X utf8 scripts/token_budget.py`
- [ ] Q4 Khối ghim toàn cục tách biệt host, `docs/claude-md-mau.md <= 12.500` byte và 3 tệp máy cục bộ cập nhật sạch có sao lưu — `py -3 -X utf8 -m pytest tests/test_agy_host_setup.py tests/test_claude_md_core.py -q`
- [ ] Q5 Bộ kiểm thử Rust xanh 100% và đồng bộ đủ 3 binary thật (Windows, Linux musl, macOS arm64) vào `bin/` và plugin AGY — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked ; py -3 -X utf8 tools/build_agy_plugin.py --allow-host-only-skew`
- [ ] Q6 Hồi quy toàn hệ thống mức `full` xanh 100% (trọn bộ test Python + smoke-e2e nhánh thay đổi) — `py -3 -X utf8 scripts/tdq_test.py tron-bo ; py -3 -X utf8 scripts/tdq_test.py smoke-e2e --changed`
