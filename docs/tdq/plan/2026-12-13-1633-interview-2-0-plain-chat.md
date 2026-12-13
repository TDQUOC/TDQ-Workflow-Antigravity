# PLAN — Nâng cấp Quy trình Phân tích & Phỏng vấn Plain-Chat Interview 2.0 (v2.6.0)

Ngày: 2026-12-13 · Spec: ../spec/2026-12-13-1633-interview-2-0-plain-chat.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: main — 10 task chạm chung crate Rust (Cargo build tăng dần 0.02s–2s so với biên dịch lạnh 60–90s trên từng worktree cô lập) và đòi hỏi khóa chặt parity Rust/Python liên hoàn; vẫn gọi subagent độc lập cho QC mức ultra (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia thành bốn đợt tuần tự để giữ nguyên tốc độ biên dịch và đồng bộ chặt giữa Rust với Python. Đợt đầu chuẩn hóa cấu hình, giao diện câu hỏi trong chat và bộ kiểm chuẩn tài liệu; đợt hai dựng bộ gác chặn cửa sổ trắc nghiệm, bộ đếm lượt chat và cổng kiểm tra trạng thái; hai đợt cuối hoàn thiện kiểm thử, nâng bản hai chấm sáu và cài sống lên máy hiện tại.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Cấu hình, Prompt Plain-Chat & Bộ Kiểm Chuẩn
- P2 — Bộ Gác Rust, Máy Trạng Thái, Bộ Nhớ & Đo Lường
- Cụm song song
- Luật file nóng
- P3 — Log & test bắt buộc
- P4 — Đóng gói v2.6.0, Đồng bộ User-Level & Master Registry
- Quyền lệnh bảo vệ
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được đổi `model` / `effort` lúc duyệt (`flash` cho explorer, `inherit` cho implementer/QC; nếu user yêu cầu chạy Swarm thì worker chính dùng `gemini-4-hydrogen-xhigh`, vai trò còn lại chọn thích ứng).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` | Luồng chính (`main`) | `inherit` (`Gemini 4 Neon XHigh`) | `xhigh` | Giữ chung Cargo cache & khóa parity Rust/Python |
| `qc` (`ultra`) | `tdq-qc-tester` (độc lập) | `inherit` | `high` | Chạy lại DoD, biên lỗi & ghi bằng chứng `docs/tdq/qc/` |
| `qc` (`ultra`) | `tdq-reviewer` (Red-Team đọc thuần) | `inherit` | `xhigh` | Soi diff, bypass hook, `R17`/`R21` & parity |
| `report` | Luồng chính (`main`) | `inherit` | `high` | Báo cáo 2 vùng, Archify HTML & Tailscale URL |

## Quy tắc thi hành (áp cho mọi task)
1. Đúng thứ tự phụ thuộc `Cần:`; tick `[~]` đang làm · `[x]` xong ngay sau chu kỳ TDD test đỏ → code → test xanh.
2. Chạy `tdq test vung-cham` / `cargo test --locked` sau mỗi task sửa mã nguồn; không để sót `.pyc`; nếu QC FAIL tạo task `QCn.1` (tối đa 3 vòng).
3. Chạy `tdq archify sync-master` (`0 coverage_gaps`, `0 spine_errors`) và đối chiếu `diff -rq` 6 bề mặt LF + plugin user-level trước khi chốt QC PASS.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng & Giao tiếp | Phỏng vấn bị nén thành một vòng cửa sổ trắc nghiệm trộn câu cấu hình; thiết lập công cụ và các pha sau vẫn bật cửa sổ hỏi đáp | Chặn cứng cửa sổ trắc nghiệm ở mọi thư mục; toàn bộ câu hỏi hiển thị trực tiếp trong chat bằng thẻ tương tác nhúng kèm bảng so sánh gọn có ví dụ thực tế |
| Cổng kiểm soát & Đo lường | Không kiểm tra bản tóm tắt yêu cầu, tự do nhảy sang đặc tả trong một lượt và bỏ quên 47 câu hỏi chuẩn đoán theo lĩnh vực | Tự bơm tối đa 3 câu hỏi chuẩn đoán, đếm lượt trao đổi chat ngay ở sự kiện dừng sẵn có và chặn chuyển pha khi thiếu hỏi đáp trừ trường hợp miễn trừ có chứng cứ |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Ngôn ngữ: English comments/CLI (`scripts/i18n_check.py` exit `0`) · UTF-8 LF · `TDQ_LOG=0` tắt sạch stderr · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · giữ nguyên `schema_version = 6`, `VALID_PHASES` và đúng `3` events / `<= 5` entries trong `hooks.json`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `interview` config (`disable_ask_question_ui`, `resolve_interview_config`) | `tdq-config.json`, `scripts/tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs` (`T1.1`) | `T2.1` (`pre_tool_use.rs`), `T3.1`, `T4.1` |
| `.tdq-runtime/domain-probes.json` (tối đa 3 probes) | `scripts/tdq_domains.py`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs` (`T1.1`) | `T2.1` (`pre_tool_use.rs`, `session_start.rs`), `T2.2` (`state_cmd.rs`, `tdq_state.py`) |
| `TurnMeta` (`analyze_chat_turns`, `last_analyze_stop_ts`, `analyze_chat_wait_sec`, `analyze_request_slug`, `consult_probes_sig`) | `hooks/rust/tdq-dispatch/src/storage.rs` (`T2.1`) | `T2.1` (`pre_tool_use.rs`, `stop_streak.rs`, `timing_cmd.rs`), `T2.2` (`tdq_state.py`, `state_cmd.rs`) |
| `R17` Plain-Chat Everywhere, `R21` (`R21_MOC = "2026-12-13-0000"`), `R19` Cross-Check | `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` (`T1.4`) | `T2.2` (`tdq_state.py`, `state_cmd.rs`, `tdq_memory.py`, `finish_cmd.rs`), `T3.1` |
| Cổng `set phase=spec` & `approve quick` (`--no-ask-reason`) | `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` (`T2.2`) | `T3.1` (`tests/test_doc_lint_r21_interview.py`, `tests/test_state.py`) |
| Giao thức Plain-Chat Interview 2.0 (`1B + 2B`) | `skills/tdq-deep/{SKILL.md,references/interview.md}` (`T1.2`) | `T1.3` (`AGENTS.md`, `domain-deep-workflow.md`, `tdq-setup`, `tdq-spec`, `tdq-plan`), `T4.1` |

## P1 — Cấu hình, Prompt Plain-Chat & Bộ Kiểm Chuẩn

- [x] **T1.1** (e15m) Chuẩn hóa cấu hình phỏng vấn, Swarm, chuyển gói thiết kế sang luồng sâu và xuất bộ đệm probes — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked config_cmd && uv run --with pytest pytest tests/test_tdq_config.py tests/test_tdq_domains.py -q`
  - Req: `§1c#M4, §1c#M5` · Ngoài phạm vi: `GIỮ NGUYÊN` luật ghi đơn `state.json` (không ghi từ `tdq_domains.py`)
  - Chạm / Sinh ra: `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `scripts/tdq_config.py`, `scripts/tdq_domains.py`, `scripts/defaults/domains/designer.json`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`
  - Cần: Không
  - Giao tiếp: Consumes: `env`, `docs/tdq/config.json`, `tdq-config.json`, 12 domain JSON | Produces: `resolve_interview_config()`, bộ đệm probes runtime (`<= 3` probes)
  - Neo & Công cụ: Edit `scripts/tdq_config.py` (`resolve_swarm_config`), `scripts/tdq_domains.py` (`_cmd_route`), `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/scanners.rs`, `scripts/defaults/domains/designer.json`
  - Trước → Sau: `swarm.ask_on_open=true`, `worker=hydrogen-high`, `designer=quick`, probes biến mất khi không có `--json` → thêm khối `interview` (`disable_ask_question_ui=true`, `env > docs/tdq/config.json > plugin > true`), `swarm.ask_on_open=false`, `worker=hydrogen-xhigh`, `designer=full`, lưu probes vào `.tdq-runtime/domain-probes.json` và in dòng `Probes:` ở text thường
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq config show --json` hoặc `tdq domains route`, HỆ THỐNG PHẢI trả đủ khối `interview` đúng thứ tự ưu tiên và ghi tối đa 3 probes vào `.tdq-runtime/domain-probes.json` mà không đụng `state.json`
  - Ca góc hiểm & Assert: `TDQ_DISABLE_ASK_QUESTION_UI=0` ghi đè `docs/tdq/config.json`; `assert resolve_interview_config()["disable_ask_question_ui"] is True`

- [x] **T1.2** (e20m) Nâng cấp `tdq-deep` sang Plain-Chat Interview 2.0 (Widget `<agent-embed>` + Visual Markdown `1B+2B`) — Test: `uv run --with pytest pytest tests/test_agy_v2_budget.py -q && python3 scripts/i18n_check.py skills/tdq-deep/SKILL.md skills/tdq-deep/references/interview.md skills/tdq-deep/references/product-discovery.md skills/tdq-deep/references/analyze-research.md skills/tdq-deep/references/swarm-orchestration.md`
  - Req: `§1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` trần `<= 100` dòng của `tdq-deep/SKILL.md` và luật gốc `soul.md`
  - Chạm / Sinh ra: `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/interview.md`, `skills/tdq-deep/references/product-discovery.md`, `skills/tdq-deep/references/analyze-research.md`, `skills/tdq-deep/references/swarm-orchestration.md`
  - Cần: Không
  - Giao tiếp: Consumes: chuẩn `generative_ui` & `interview` config | Produces: quy trình 3 nhịp `Recon -> Chat Discovery -> Settle` với chuẩn Widget `<= 450px` WCAG 2.2 AA (`360px` wrap, `>= 44px` tap, `>= 4.5:1` contrast, copy-box fallback) + bảng Visual Markdown (Được · Rủi ro · Ví dụ)
  - Neo & Công cụ: Edit trực tiếp 5 file trong `skills/tdq-deep/`; giữ mọi lệnh trong `SKILL.md` dạng `tdq <group>`
  - Trước → Sau: `SKILL.md` 30 dòng gộp `1-2 ask_question rounds` + `Single-Round Collapse` + `silent B3` + Swarm opt-in trên `quick` → `SKILL.md` `~75–85` dòng kéo luật Tier 1–2 lên thân skill, cấm `ask_question`, tách 0% Meta khỏi Discovery, Smart `muc_qc`, High-Risk Echo Lock, xóa `quick_analyze` khỏi `swarm-orchestration.md:9`
  - Tiêu chí chấp nhận (EARS): KHI mở pha `analyze`, HỆ THỐNG PHẢI buộc đọc `interview.md` & `product-discovery.md`, hiển thị B3 Mirror + Widget `<agent-embed>` + bảng Visual Markdown `1B+2B` với `0` câu Meta
  - Dùng: `tdq-deep`
  - Để: Bám đúng cấu trúc skill điều phối pha `analyze` và khung dòng cho phép
  - Ra: `skills/tdq-deep/SKILL.md` (`<= 100` dòng) và 4 file `references/*.md` sạch mâu thuẫn `C-1..C-5`
  - Kiểm: `python3 scripts/i18n_check.py skills/tdq-deep/SKILL.md && wc -l skills/tdq-deep/SKILL.md`
  - Không dùng cho: Sửa code Rust/Python hay thay đổi `soul.md`
  - Dùng: `generative_ui`
  - Để: Bảo đảm mẫu thẻ `<agent-embed>` trong `interview.md` đạt chuẩn `bg-transparent`, `0` `:root`, `<= 450px` và WCAG 2.2 AA
  - Ra: Mẫu hợp đồng HTML Widget chuẩn cho mọi vòng phỏng vấn chat trong `skills/tdq-deep/references/interview.md`
  - Kiểm: `python3 scripts/doc_lint.py skills/tdq-deep/references/interview.md`
  - Không dùng cho: Tạo dashboard standalone ngoài mục đích phỏng vấn

- [x] **T1.3** (e15m) Hợp nhất toàn bộ luồng ngoài `analyze` sang 100% Plain Chat (luật lõi, `tdq-setup`, `tdq-spec`, `tdq-plan`, `tdq_setup`) — Test: `uv run --with pytest pytest tests/test_agy_v2_budget.py -q && python3 scripts/i18n_check.py plugins/tdq-workflow-agy/rules/AGENTS.md plugins/tdq-workflow-agy/rules/domain-deep-workflow.md skills/tdq-spec/SKILL.md skills/tdq-plan/SKILL.md skills/tdq-setup/SKILL.md`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` chế độ chạy thẳng `"setupfully tdq-workflow"` và trần `AGENTS.md <= 2,500 B`
  - Chạm / Sinh ra: `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `skills/tdq-setup/SKILL.md`, `scripts/tdq_setup.py`
  - Cần: Không
  - Giao tiếp: Consumes: hợp đồng Plain-Chat Everywhere | Produces: 0 chỉ dẫn tích cực gọi `ask_question` trên toàn bộ rules/skills và template `tdq_setup.py`
  - Neo & Công cụ: Edit `plugins/tdq-workflow-agy/rules/AGENTS.md` (header `v2.6.0` + luật 1), `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-setup/SKILL.md`, `skills/tdq-spec/SKILL.md`, `skills/tdq-plan/SKILL.md`, `scripts/tdq_setup.py`
  - Trước → Sau: 6 vị trí ngoài `analyze` hướng dẫn mở popup `ask_question` → toàn bộ chuyển sang bảng xác nhận ngắn trong Plain Chat & STOP (`tdq_setup.py` xóa 2 dòng ưu tiên `AskUserQuestion`/`ask_question`)
  - Tiêu chí chấp nhận (EARS): KHI chạy `/tdq-setup`, back-edge `§7` hoặc gặp ẩn số ở `tdq-plan`, HỆ THỐNG PHẢI hỏi và nhận xác nhận 100% qua Plain Chat; `AGENTS.md <= 2,500 B`
  - Dùng: `tdq-setup`
  - Để: Bảo toàn nguyên tắc consent user-space (`0 sudo`) và giữ chế độ `"setupfully tdq-workflow"`
  - Ra: `skills/tdq-setup/SKILL.md` và `scripts/tdq_setup.py` thuần Plain Chat
  - Kiểm: `python3 scripts/doc_lint.py skills/tdq-setup/SKILL.md`
  - Không dùng cho: Thay đổi trình cài đặt gói hệ điều hành hay cấu hình MCP ngoài scope
  - Dùng: `tdq-spec`
  - Để: Chuẩn hóa luồng back-edge `§7 -> analyze` không gọi `ask_question`
  - Ra: `skills/tdq-spec/SKILL.md` đạt chuẩn `R17` mới
  - Kiểm: `python3 scripts/doc_lint.py skills/tdq-spec/SKILL.md`
  - Không dùng cho: Sửa mẫu `spec-template.md` nếu đã thuần Plain Chat
  - Dùng: `tdq-plan`
  - Để: Chuẩn hóa bước làm rõ ẩn số sản phẩm giữa pha lập kế hoạch bằng Plain Chat
  - Ra: `skills/tdq-plan/SKILL.md` đạt chuẩn `R17` mới
  - Kiểm: `python3 scripts/doc_lint.py skills/tdq-plan/SKILL.md`
  - Không dùng cho: Thay đổi định dạng checkbox `§1c` hay cơ chế wave benchmark

- [x] **T1.4** (e20m) Nâng cấp Doc Linter `R17` Plain-Chat Everywhere, thêm `R21` Brief Semantic Lint & nâng `R19` Cross-Check (Parity Python/Rust) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked doc_lint_cmd && python3 scripts/doc_lint.py docs/tdq/brief/ && python3 scripts/doc_lint.py skills/ plugins/tdq-workflow-agy/rules/`
  - Req: `§1c#M6, §1c#M9` · Ngoài phạm vi: `GIỮ NGUYÊN` kết quả PASS (`0` lỗi giả) trên toàn bộ 268 Brief trước `R21_MOC = "2026-12-13-0000"`
  - Chạm / Sinh ra: `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs`
  - Cần: `T1.2, T1.3`
  - Giao tiếp: Consumes: `docs/tdq/{brief,spec}/*.md`, `skills/**`, `rules/**` | Produces: `rule_r17` (Plain-Chat Everywhere), `rule_r21` (`R21_MOC`), `rule_r19` (Brief cross-check) có hàm dùng chung gọi được từ `tdq_state`
  - Neo & Công cụ: Edit `r17_loi()` (`doc_lint.py:1585`), `rule_r19` (`:2528`), `OUTPUT_DIRS` (`:1624,3101`) và hàm tương ứng ở `doc_lint_cmd.rs:2588,3643`
  - Trước → Sau: `R17` chỉ cấm `ask_question` ở gate duyệt; `docs/tdq/brief/` chỉ chạy `R12`; `R19` không kiểm Brief nguồn → `R17` cấm mọi chỉ dẫn tích cực gọi `ask_question` (bỏ code fence, giữ `<!-- doc-lint: allow R17 -->` & full negations); `R21` kiểm cấu trúc + Q&A thực chất (lọc pure Meta) hoặc `<!-- interview-skip -->` từ `R21_MOC`; `R19` kiểm chéo Brief khi Spec ghi `Interview | CÓ`
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint` trên Brief stub 5 dòng có slug `>= 2026-12-13-0000`, HỆ THỐNG PHẢI báo lỗi `[R21]` exit `1`; KHI chạy trên 268 Brief cũ, HỆ THỐNG PHẢI trả `0` lỗi `[R21]`
  - Ca góc hiểm & Assert: Code fence ví dụ chứa `ask_question` không báo giả; Brief có `<!-- interview-skip: prd — ... -->` nhưng `< 2` dòng rủi ro phải fail `[R21]`

**Xong P1 khi**: Toàn bộ config `interview`/`swarm`, 5 skill + 2 rule thuần Plain Chat, và `doc_lint` `R17`/`R19`/`R21` (Python & Rust) chạy xanh trên toàn bộ `skills/`, `rules/` và 268 Brief lịch sử.

## P2 — Bộ Gác Rust, Máy Trạng Thái, Bộ Nhớ & Đo Lường

- [x] **T2.1** (e25m) Triển khai Rust Hook Hard-Deny `ask_question`, JIT Probe Latch, `Stop` Hook `analyze_chat_turns` & Chat Wait Telemetry — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked pre_tool_use stop_streak storage timing_cmd && uv run --with pytest pytest tests/test_tdq_timing.py -q`
  - Req: `§1c#M1, §1c#M5, §1c#M7, §1c#M9` · Ngoài phạm vi: `GIỮ NGUYÊN` `hooks.json` (`3` events, `<= 5` entries, `0` `PostToolUse`)
  - Chạm / Sinh ra: `hooks/rust/tdq-dispatch/src/storage.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/events/stop_streak.rs`, `hooks/rust/tdq-dispatch/src/events/session_start.rs`, `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `scripts/tdq_timing.py`
  - Cần: `T1.1`
  - Giao tiếp: Consumes: `resolve_interview_config()`, `.tdq-runtime/domain-probes.json`, `HookPayload` | Produces: `HookDecision::deny` cho `ask_question`, `TurnMeta` (`analyze_chat_turns`, `last_analyze_stop_ts`, `analyze_chat_wait_sec`, `analyze_request_slug`, `consult_probes_sig`), báo cáo `timing` chờ chat
  - Neo & Công cụ: Tra cứu LSP `find_references` rồi Edit `hooks/rust/tdq-dispatch/src/storage.rs` (`TurnMeta`), `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`handle_ask_tool`, `maybe_attach_two_hat_latch`, `handle_pre_tool_use_with_options`), `hooks/rust/tdq-dispatch/src/events/stop_streak.rs` (`handle_stop_deep_only`), `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `scripts/tdq_timing.py`
  - Trước → Sau: `ask_question` thả qua `allow_silent`; `Stop` bỏ qua `analyze`; `timing` chỉ đo span `ask_question` → chặn cứng `ask_question` trước `stash_pending_ui_call` trên mọi workspace/pha; lối vào `PreToolUse` (`role_opt.is_none()`) xả `last_analyze_stop_ts`; tách `consult_probes_sig` bơm JIT probes; `Stop` tăng `analyze_chat_turns` O(1); `timing` hiển thị `analyze_chat_wait_sec` & `analyze_chat_turns`
  - Tiêu chí chấp nhận (EARS): KHI gọi `ask_question` ở bất kỳ pha nào kể cả chưa có `state.json`, HỆ THỐNG PHẢI trả `deny` với `0` `pending_ui_call`; KHI `Stop` chạy ở `phase=analyze`, HỆ THỐNG PHẢI tăng `analyze_chat_turns` và vẫn trả `{}`
  - Ca góc hiểm & Assert: `TDQ_DISABLE_ASK_QUESTION_UI=0` mở lại `ask_question`; subagent dừng lượt không làm tăng `analyze_chat_turns` và không xả `last_analyze_stop_ts`
  - Dùng: `tdq-workflow-agy_lsp` (mcp)
  - Để: Tra cứu toàn bộ call-site của `TurnMeta` và `handle_pre_tool_use_with_options` bằng `find_references` trước bước sửa
  - Ra: Diff Rust gọn không bỏ sót caller và biên dịch sạch `0` warning
  - Kiểm: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Không dùng cho: Chỉnh sửa file bằng MCP edit (chỉ dùng tra cứu read-only)

- [x] **T2.2** (e25m) Cập nhật State Machine (`init=analyze`, cổng `set phase=spec` & `approve quick`, `--no-ask-reason`) & Memory Harvest Guard (Parity Python/Rust) — Test: `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked state_cmd finish_cmd && uv run --with pytest pytest tests/test_state.py tests/test_tdq_memory.py -q`
  - Req: `§1c#M4, §1c#M6, §1c#M9` · Ngoài phạm vi: `GIỮ NGUYÊN` `schema_version = 6` và `VALID_PHASES`
  - Chạm / Sinh ra: `scripts/tdq_state.py`, `scripts/tdq_memory.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs`
  - Cần: `T1.1, T1.4, T2.1`
  - Giao tiếp: Consumes: `.tdq-runtime/turn-meta-*.json`, `.tdq-runtime/domain-probes.json`, `doc_lint` `R21` | Produces: `init` mở `phase=analyze` (`--phase idle` opt-in), `set brief_file` check đĩa (`>= R21_MOC`), cổng `set phase=spec` & `approve quick` kèm `--no-ask-reason`, chặn `tdq_memory` harvest Brief miễn trừ/nông
  - Neo & Công cụ: Edit `_cli_init()` (`tdq_state.py:3892`), `_apply_set_lens_or_phase()` (`:3929`), `_cli_approve()` (`:2880`), `PHASE_TABLE` (`:1520-1690`), `_harvest_brief*` (`tdq_memory.py:845`), và đối ứng Rust `state_cmd.rs`, `finish_cmd.rs`
  - Trước → Sau: `init` kẹt `idle`, `ROW_QUICK_ANALYZE` cấm dừng hỏi, `set phase=spec` & `approve quick` có `0` check Brief/lượt chat, memory thu hoạch cả Brief skip → `init` vào thẳng `analyze` (đồng bộ `ghi_moc_phase` & `_unfinished()`); `PHASE_TABLE` in hướng dẫn Plain-Chat + `active_probes`; `set phase=spec` & `approve quick` (`slug >= R21_MOC`) đòi Brief `R21` + `analyze_chat_turns >= 1` hoặc `--no-ask-reason prd|deterministic|followup` hợp lệ; `tdq_memory` bỏ qua Brief `interview-skip`
  - Tiêu chí chấp nhận (EARS): KHI chạy `set phase=spec` hoặc `approve quick` với slug `>= 2026-12-13-0000` mà `analyze_chat_turns == 0` và thiếu `--no-ask-reason`, HỆ THỐNG PHẢI chặn với exit `1` và in hướng dẫn khắc phục rõ ràng
  - Ca góc hiểm & Assert: Slug `< 2026-12-13-0000` đi qua êm (`0` gãy test cũ); `--no-ask-reason prd` khớp `<!-- interview-skip: prd — ... -->` + `>= 2` dòng rủi ro -> exit `0`

**Xong P2 khi**: Toàn bộ Rust Hook Engine, State Machine, Doc Linter, Memory Guard và Telemetry hoạt động đồng nhất 100% giữa Python và Rust.

## Cụm song song
- Chế độ mặc định là **`main`** (tuần tự trên nhánh `feat/interview-2-0-plain-chat` để chia sẻ chung Cargo cache và khóa parity ngay tức thì). Nếu user đổi sang `--mode subagent`, DAG hỗ trợ song song không chồng chéo file như sau (ép `Workspace: branch` cho các writer song song):
  - **Đợt 1 (song song 3 luồng):** `T1.1` (Config/Domains) · `T1.2` (`tdq-deep` skills) · `T1.3` (Rules + non-analyze skills + `tdq_setup.py`) → **0 chồng chéo file**.
  - **Đợt 2 (song song 2 luồng):** `T1.4` (Doc Linter `R17`/`R19`/`R21`, sau `T1.2, T1.3`) · `T2.1` (Rust Hook Engine + Telemetry, sau `T1.1`) → **0 chồng chéo file**.
  - **Đợt 3 (tuần tự hội tụ):** `T2.2` (State & Memory) → `T3.1` (Tests/Evals) → `T3.2` (Log/Meta-Gate) → `T4.1` (Build & Sync v2.6.0) → `T4.2` (Master Sync & QC `ultra`).

## Luật file nóng (một file, nhiều task chạm)
- `tdq-config.json` & `plugins/tdq-workflow-agy/tdq-config.json`: chạm bởi `T1.1` (khối `interview`/`swarm`) và `T4.1` (bump version `2.6.0`) — đã nối tuần tự cứng qua DAG (`T4.1` sau `T3.2 -> T3.1 -> T2.2 -> T1.1`), không bao giờ ghi đồng thời.
- `scripts/tdq_setup.py`, `scripts/tdq_config.py`, `scripts/tdq_domains.py`, `scripts/doc_lint.py`, `scripts/tdq_state.py`, `scripts/tdq_memory.py`, `scripts/tdq_timing.py` và `skills/**`: bản gốc chỉnh ở `T1.1..T2.2`, bước nhân bản sang gương `plugins/tdq-workflow-agy/{skills,scripts}/` gom duy nhất về `T4.1` (1 chủ ghi duy nhất, `0` xung đột).

## P3 — Log & test bắt buộc

- [x] **T3.1** (e20m) Viết unit/integration test `R21`/`R17`/Deny UI/`Stop` Counter & cập nhật Eval chất lượng phỏng vấn — Test: `uv run --with pytest pytest tests/test_doc_lint_r21_interview.py tests/test_doc_lint_approval_ux.py tests/test_agy_v2_budget.py tests/test_state.py tests/test_jarvis_e2e_s1_s6.py -q && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
  - Req: `§1c#M7, §1c#M9` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ các ca kiểm thử không liên quan trong `tests/`
  - Chạm / Sinh ra: `tests/test_doc_lint_r21_interview.py`, `tests/test_doc_lint_approval_ux.py`, `tests/test_agy_v2_budget.py`, `tests/test_state.py`, `tests/test_jarvis_e2e_s1_s6.py`, `evals/skill-quality/corpus.json`
  - Cần: `T1.2, T1.3, T2.1, T2.2`
  - Giao tiếp: Consumes: toàn bộ CLI Python/Rust mới | Produces: suite test phủ 100% đường rẽ `M1..M9` & `evals/skill-quality/corpus.json` chuẩn v2.6.0
  - Neo & Công cụ: Write `tests/test_doc_lint_r21_interview.py` (`test_r21_fails_5_line_stub_and_meta_only_qa_for_new_slugs`, `test_r21_zero_false_positives_on_all_historical_repo_briefs`, `test_state_init_brief_gate_full_and_quick_and_legacy_preservation`, `test_interview_config_precedence_and_domain_probes_runtime_isolation`, `test_memory_harvest_skips_exempt_or_stub_briefs_and_keeps_valid_briefs`); cập nhật assertion R17/init trong `test_doc_lint_approval_ux.py`, `test_state.py`, `test_jarvis_e2e_s1_s6.py` và `corpus.json`
  - Trước → Sau: `0` test kiểm Brief/Interview và `evals/` dùng tên skill v1 → phủ đủ test đỏ→xanh cho cả Python & Rust và corpus eval v2.6.0 (Substantive Q Ratio, Codebase-First, Pre-mortem Coverage)
  - Tiêu chí chấp nhận (EARS): KHI chạy toàn bộ suite kiểm thử Python & Rust, HỆ THỐNG PHẢI đạt `100%` PASS không bỏ sót ca biên nào

- [x] **T3.2** (e8m) Kiểm chứng log service (`TDQ_LOG=1/0`), Meta-Gate & sạch `.pyc` — Test: `TDQ_LOG=0 python3 scripts/doc_lint.py docs/tdq/spec/2026-12-13-1633-interview-2-0-plain-chat.md 2>&1 && python3 scripts/tdq_meta_gate.py --all`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` định dạng log ISO-8601 stderr mặc định
  - Chạm / Sinh ra: kiểm chứng trực tiếp trên các script & binary đã sửa (không sửa file ngoài lỗi phát hiện)
  - Cần: `T3.1`
  - Giao tiếp: Consumes: toàn bộ `scripts/`, `skills/`, `rules/`, binary debug Rust | Produces: bằng chứng `TDQ_LOG=1` xuất ISO-8601, `TDQ_LOG=0` ra `0` dòng stderr, `tdq_meta_gate --all` PASS, `0` `.pyc`
  - Neo & Công cụ: Run `TDQ_LOG=1` / `TDQ_LOG=0`, `tdq_meta_gate.py --all`, `i18n_check.py`, và dọn `__pycache__` nếu có
  - Trước → Sau: Chưa có bằng chứng Meta-Gate & `TDQ_LOG=0` sau loạt thay đổi v2.6.0 → xác nhận `PASS` toàn bộ
  - Tiêu chí chấp nhận (EARS): KHI đặt `TDQ_LOG=0`, HỆ THỐNG PHẢI xuất đúng `0` dòng log stderr và `tdq_meta_gate.py --all` trả exit `0`

## P4 — Đóng gói v2.6.0, Đồng bộ User-Level & Master Registry

- [x] **T4.1** (e15m) Nâng phiên bản `2.6.0`, đồng bộ 6 bề mặt LF, biên dịch Rust `darwin-arm64` & cài sống user-level — Test: `tdq --version && diff -rq skills plugins/tdq-workflow-agy/skills && diff -rq plugins/tdq-workflow-agy/skills ~/.gemini/config/plugins/tdq-workflow-agy/skills && uv run --with pytest pytest tests/test_agy_v2_budget.py tests/test_doc_lint_approval_ux.py tests/test_doc_lint_r21_interview.py -q`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` các cấu hình host ngoài thư mục plugin TDQ; ghi nhận minh bạch nếu Linux target chưa có toolchain cục bộ
  - Chạm / Sinh ra: `hooks/rust/tdq-dispatch/Cargo.toml`, `tdq-config.json`, `plugins/tdq-workflow-agy/{plugin.json,tdq-config.json,skills/**,scripts/**,bin/tdq-dispatch-darwin-arm64}`, `CHANGELOG.md`, `docs/kien-truc.md`, `~/.gemini/config/plugins/tdq-workflow-agy/`, `/Users/tdq/.local/bin/tdq`
  - Cần: `T3.2`
  - Giao tiếp: Consumes: mã nguồn Rust/Python/Skills đã xanh test | Produces: bản phát hành `2.6.0` đồng bộ 0 drift LF từ repo tới plugin user-level macOS
  - Neo & Công cụ: Cập nhật version `2.6.0`, chạy `scripts/sync_plugin_scripts.py` + đồng bộ `skills/` sang `plugins/tdq-workflow-agy/skills/`, chạy `cargo build --release --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`, thử cross-compile Windows `x86_64-pc-windows-gnu`, sao chép binary & plugin sang `~/.gemini/config/plugins/tdq-workflow-agy/` và `/Users/tdq/.local/bin/tdq`
  - Trước → Sau: Version `2.5.0` chạy luật phỏng vấn cũ → Version `2.6.0` chạy sống ngay trên máy này với `PreToolUse` chặn cứng `ask_question` UI
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq --version`, HỆ THỐNG PHẢI in `2.6.0` và `diff -rq` giữa repo với `~/.gemini/config/plugins/tdq-workflow-agy/` cho `0` khác biệt nội dung

- [x] **T4.2** (e10m) Đồng bộ Archify Master Registry & kiểm thử toàn bộ chuẩn bị QC `ultra` — Test: `tdq archify sync-master && uv run --with pytest pytest -q`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` dữ liệu lịch sử các request cũ trong `docs/tdq/`
  - Chạm / Sinh ra: `docs/tdq/models/registry/**`
  - Cần: `T4.1`
  - Giao tiếp: Consumes: toàn bộ repo v2.6.0 đã đồng bộ | Produces: Master Registry `status=current` (`0 coverage_gaps`, `0 spine_errors`) và trọn bộ test xanh sẵn sàng bàn giao QC `ultra`
  - Neo & Công cụ: Chạy `tdq archify sync-master`, kiểm tra `tdq test tron-bo` / `uv run --with pytest pytest` và chuyển pha `qc` chạy `tdq-qc-tester` + `tdq-reviewer`
  - Trước → Sau: Master Registry phản ánh bản v2.5.0 → cập nhật khớp 100% kiến trúc v2.6.0
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq archify sync-master`, HỆ THỐNG PHẢI trả `status=current`, `0` gaps và `0` spine errors
  - Dùng: `tdq-qc-report`
  - Để: Bảo đảm thứ tự đồng bộ Master Registry, QC `ultra` độc lập và lập báo cáo 2 vùng + Archify HTML
  - Ra: `docs/tdq/qc/2026-12-13-1633-interview-2-0-plain-chat.md`, `docs/tdq/reports/2026-12-13-1633-interview-2-0-plain-chat.{md,html}`
  - Kiểm: `tdq archify sync-master && tdq lint docs/tdq/reports/2026-12-13-1633-interview-2-0-plain-chat.md`
  - Không dùng cho: Bỏ qua vòng sửa lỗi `QCn.1` hoặc commit khi chưa có lệnh từ user

## Quyền lệnh bảo vệ
- mcp:tdq-workflow-agy_lsp — Tra cứu symbol & phạm vi ảnh hưởng read-only cho Python và Rust trong pha triển khai

## QC vòng 1 — fix

- [x] **QC1.1** (e20m) Vá 7 lỗi Red-Team (`tdq-reviewer`) & 4 lỗi độc lập (`tdq-qc-tester`: đồng bộ 3 bản `token-budget.json`, loại bỏ mâu thuẫn hook-vs-hook `ask_question` trong `gate_guidance.json`/`gate_guidance.py`, giữ `set phase=analyze` trong `skills/tdq-deep/SKILL.md`, giữ từ khóa `scope` ở `PHASE_TABLE["analyze"]`, cập nhật test chặn cứng `ask_question` UI, dọn 14 `.pyc` sót), khóa chặt `allow R21` / lọc Q&A có hàng rào code / chống phát lại Brief cũ / parity Python-Rust (`active_persona`, `atomic_write_file`, `flush_analyze_chat_wait`, `quick_analyze`, `<= 50` LOC/fn) và biên dịch lại bản `2.6.0` — Test: `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --all-targets -- -D warnings && cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked && PYTHONDONTWRITEBYTECODE=1 uv run --with pytest pytest tests/test_doc_lint_r21_interview.py tests/test_core_behavior_recovery.py tests/test_gate_guidance.py tests/test_next.py tests/test_build_patches_v25.py tests/test_state.py tests/test_tdq_memory.py tests/test_timing.py tests/test_tdq_domains.py tests/test_doc_lint_approval_ux.py tests/test_agy_v2_budget.py tests/test_jarvis_e2e_s1_s6.py tests/test_mcp_policy_v2.py -q`
  - Lỗi QC: `tdq-reviewer` phát hiện 7 điểm (2 HIGH: `allow R21` lách cổng `enforce_always` & memory, `R21` Q&A chấp nhận code fence / văn xuôi / từ meta `workflow|prd|spec`; 4 MEDIUM: phát lại Brief cũ khác slug, `maybe_attach_two_hat_latch` 68 LOC & `handle_pre_tool_use_for_host` bỏ sót `flush_analyze_chat_wait`, `tdq_domains.py` rơi `active_persona` & `scanners.rs` ghi không nguyên tử trên Windows, `session_start.rs` thiếu `quick_analyze` & chuỗi cũ; 1 LOW: `bool` là `int`, `doc_lint is None` fail-open, `open()` không đóng); `tdq-qc-tester` phát hiện 4 điểm (HIGH #1 lệch 3 bản `token-budget.json`, HIGH #2 `gate_guidance.json`/`gate_guidance.py` nhúng trong Rust vẫn bảo mở `ask_question`, MEDIUM #3 3 test cũ `test_core_behavior_recovery.py`/`test_next.py`, LOW #4 14 tệp `.pyc` ngoài `plugins/`).
  - Sửa: Khóa toàn bộ 7 điểm Red-Team + 4 điểm QC Tester đồng nhất trên `plugins/tdq-workflow-agy/scripts/`, `tools/patches/gate_guidance.{json,py}`, `skills/tdq-deep/SKILL.md` và Rust `hooks/rust/tdq-dispatch/src/`, đồng bộ 3 bản `token-budget.json` (+ plugin user-level), dọn sạch toàn bộ `__pycache__/*.pyc`, thêm test Red-Team mới, biên dịch & cài lại binary `2.6.0` macOS/Windows (inode mới + codesign).
  - Kiểm lại: `cargo clippy --locked --all-targets -- -D warnings`, `cargo test --locked`, toàn bộ suite Python liên quan + `tdq lint` toàn cây Brief/Spec/Plan/Skills + `tdq archify sync-master` + tái thẩm định `tdq-reviewer` & `tdq-qc-tester` đạt `PASS`.

## Definition of Done

- [x] Q1 Rust Hook Hard-Deny `ask_question` & `Stop` Counter (`>= 198` tests PASS, `0` `pending_ui_call` rò) — `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`
- [x] Q2 Ngân sách Always-On (`AGENTS.md <= 2,500 B`, tổng `<= 5,000 B`) & Hooks O(1) (`3` events, `<= 5` entries, `0` `PostToolUse`) — `uv run --with pytest pytest tests/test_agy_v2_budget.py -q`
- [x] Q3 Giới hạn dòng `tdq-deep/SKILL.md <= 100` & Luật `R17` Plain-Chat Everywhere (`0` vi phạm toàn repo) — `uv run --with pytest pytest tests/test_doc_lint_approval_ux.py -q && tdq lint skills/ plugins/tdq-workflow-agy/rules/`
- [x] Q4 Luật Brief `R21` (stub 5 dòng exit `1`, `0` lỗi giả trên 268 Brief cũ), kiểm chéo `R19` & Cổng `set phase=spec` / `approve quick` — `uv run --with pytest pytest tests/test_doc_lint_r21_interview.py -q && python3 scripts/doc_lint.py docs/tdq/brief/`
- [x] Q5 Parity Rust/Python, Meta-Gate, `i18n_check`, `TDQ_LOG=0`, Sync 6 bề mặt LF & Plugin user-level (`tdq --version` = `2.6.0`) — `python3 scripts/tdq_meta_gate.py --all && tdq --version && diff -rq skills plugins/tdq-workflow-agy/skills && diff -rq plugins/tdq-workflow-agy/skills ~/.gemini/config/plugins/tdq-workflow-agy/skills`
- [x] Q6 Toàn bộ Python test suite PASS, Archify Master Registry `status=current` & QC `ultra` (`tdq-qc-tester` + `tdq-reviewer`) PASS — `uv run --with pytest pytest -q && tdq archify sync-master`
