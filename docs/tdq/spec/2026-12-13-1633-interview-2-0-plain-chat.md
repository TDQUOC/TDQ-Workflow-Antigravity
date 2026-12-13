# SPEC — Nâng cấp Quy trình Phân tích & Phỏng vấn Plain-Chat Interview 2.0 (v2.6.0)

Ngày: 2026-12-13 · Bản: 1.0 · Brief: ../brief/2026-12-13-1633-interview-2-0-plain-chat.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Domain: code-build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Quy trình phỏng vấn trước đây bị ép gọn vào một vòng cửa sổ trắc nghiệm, trộn nhiều câu cấu hình và thiếu kiểm soát thực thi khiến đặc tả hay tự đoán. Đợt nâng cấp này tắt hoàn toàn cửa sổ câu hỏi, đưa toàn bộ trao đổi lên khung chat trực quan kèm thẻ tương tác bấm chọn nhanh và bộ kiểm tra chặn nhảy cóc. Kết quả là mọi yêu cầu được hỏi sâu, dễ đọc và đồng bộ thẳng lên bản cài đặt trên máy ở phiên bản hai chấm sáu.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 1c. Hoàn chỉnh MVP
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi
- Mục tiêu: Nâng cấp toàn diện quy trình phân tích và phỏng vấn sang phiên bản hai chấm sáu theo hướng thuần chat trực quan, bỏ hẳn cửa sổ trắc nghiệm bật lên.
  - Nâng tỷ lệ câu hỏi thực chất lên từ 75 phần trăm trở lên và chặn triệt để việc lập đặc tả khi chưa phỏng vấn hoặc thiếu bản tóm tắt đạt chuẩn.
- Trong phạm vi:
  - Tắt cứng cửa sổ hỏi đáp ở tầng kiểm soát công cụ trên mọi thư mục làm việc và mọi giai đoạn, kèm công tắc ghi đè dự phòng khi dự án ngoài cần mở lại.
  - Hợp nhất toàn bộ luồng tương tác người dùng sang khung chat gồm pha phân tích, thiết lập công cụ, câu hỏi mở lúc viết đặc tả, ẩn số khi lập kế hoạch và lúc tạm dừng sự cố.
  - Thiết kế lại giao diện câu hỏi trong chat theo mẫu kết hợp thẻ tương tác nhúng trực tiếp cùng bảng so sánh gọn, mỗi phương án có đủ một dòng điểm mạnh, một dòng rủi ro và một dòng ví dụ thực tế ngắn.
  - Bơm câu hỏi chuẩn đoán theo lĩnh vực đúng thời điểm, tách sạch câu cấu hình khỏi vòng khám phá, tự suy mức kiểm định theo rủi ro và tắt tự động gợi ý bầy tác nhân.
  - Xây dựng bộ đếm lượt trao đổi chat và bộ kiểm tra chất lượng bản tóm tắt yêu cầu, chặn chuyển pha sang đặc tả trên cả luồng sâu lẫn luồng nhanh trừ trường hợp miễn trừ có chứng cứ đầy đủ.
  - Nâng cấp bộ đo thời gian chờ phản hồi trong chat, bổ sung bộ kiểm thử tự động và bài đánh giá chất lượng phỏng vấn, nâng phiên bản lên hai chấm sáu, biên dịch bản thực thi cho máy macOS hiện tại và đồng bộ thẳng vào thư mục plugin người dùng.
- NGOÀI phạm vi:
  - Không thêm loại sự kiện mới vào cấu hình bộ gác và không thay đổi cấu trúc lược đồ lưu trạng thái hiện hành.
  - Không can thiệp hay viết lại giao diện gốc của trình soạn thảo; thẻ tương tác dùng cơ chế nhúng có sẵn.
  - Không bắt buộc biên dịch bản thực thi cho hệ điều hành Linux ngay trên máy macOS hiện tại do chưa cài bộ biên dịch chéo tương ứng; giới hạn này sẽ ghi minh bạch trong báo cáo bàn giao.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã tổng hợp 4 mũi Swarm nội bộ + 6 nghiên cứu SOTA 2025–2026 (`SWE-RPG`, `ClarifyCodeBench`, `SAGE-Agent`, `InvThink`, `SatisFix`, `Buçinca 2021`) tại `../research/2026-12-13-1611-audit-analyze-interview-workflow.md`. |
| Interview | CÓ | Đã phỏng vấn 2 vòng trực tiếp trong chat (Vòng 1 chốt phạm vi chặn toàn cục, độ chặt cổng, bump 2.6.0 & xử lý trả lời nhanh; Vòng 2 xem thử thẻ tương tác `<agent-embed>` và chốt kiểu `1B + 2B`) ghi đủ tại Brief `../brief/2026-12-13-1633-interview-2-0-plain-chat.md`. |
| QC độc lập (agent) | CÓ | Thay đổi chạm lõi Rust hooks, State Machine, Doc Linter, 5 skills và plugin user-level; bắt buộc chạy `muc_qc=ultra` (`tdq-qc-tester` + `tdq-reviewer` Red-Team + `PRE-SPEC-UX-AUDIT`). |

## 1c. Hoàn chỉnh MVP
Archetype: A3
| ID | Hạng mục | Trạng thái | Lý do / Tiêu chí | Đối chiếu |
|---|---|---|---|---|
| M1 | Chặn cứng `ask_question` UI toàn cục tại Rust `PreToolUse` kèm công tắc ghi đè (`docs/tdq/config.json` / env) | BẮT BUỘC | Chặn mọi pha & mọi workspace trước khi gọi `stash_pending_ui_call`; trả thông điệp chuyển hướng Plain Chat (< 1ms); ghi đè bật lại được qua `TDQ_DISABLE_ASK_QUESTION_UI=0` hoặc `docs/tdq/config.json` | §2#1, §2#2 |
| M2 | Giao thức Plain-Chat Interview 2.0 (3 nhịp `Recon -> Discovery -> Settle`) & Redesign trực quan (`1B + 2B`) | BẮT BUỘC | Mở rộng `tdq-deep/SKILL.md` (`~75–85` dòng, `<= 100`), gỡ `Single-Round Collapse` và trần `1–2 rounds`, tách 0% Meta khỏi Discovery, chuẩn hóa `<agent-embed>` Question Card Widget (`<= 450px`, `bg-transparent`, `0` `:root`, wrap `360px`, tap `>= 44px`, tương phản `>= 4.5:1`, copy-box dự phòng) + Visual Markdown Cards (1 dòng Được · 1 dòng Rủi ro · 1 dòng Ví dụ) và High-Risk Echo Lock | §2#3 |
| M3 | Hợp nhất toàn bộ luồng ngoài `analyze` sang Plain Chat (`/tdq-setup`, `tdq-spec`, `tdq-plan`, `tdq_setup.py`, `AGENTS.md`) | BẮT BUỘC | Không còn chỉ dẫn tích cực gọi `ask_question` ở bất kỳ skill/rule/template nào; `/tdq-setup` in 1 bảng danh mục trong chat chờ xác nhận (giữ `"setupfully tdq-workflow"` chạy thẳng); `AGENTS.md <= 2,500 B` | §2#3, §2#4 |
| M4 | Đồng bộ cấu hình `interview` + `swarm` (`ask_on_open: false`, `hydrogen-xhigh`) & vá `PHASE_TABLE` / `designer` | BẮT BUỘC | Xóa 6 mâu thuẫn tài liệu `C-1..C-6`; xóa `"do NOT stop to wait for the user here"` khỏi `ROW_QUICK_ANALYZE`; đổi `designer.json` sang `preferred_lane: "full"`; `tdq state init` mở thẳng `phase="analyze"` | §2#2, §2#5 |
| M5 | Ống dẫn `diagnostic_probes` & JIT Hook Injection + `Stop` Hook `analyze_chat_turns` (0 event mới) | BẮT BUỘC | `tdq domains route` ghi `<= 3` probes vào `.tdq-runtime/domain-probes.json` (giữ luật ghi đơn `state.json`); `PreToolUse` tách `consult_probes_sig`, xả bộ đếm chờ ở lối vào và bơm 1 dòng JIT ở `analyze`; `Stop` hook tăng `analyze_chat_turns += 1` và ghi `last_analyze_stop_ts` vào `TurnMeta`; giữ đúng 3 events / 5 entries trong `hooks.json` | §2#1, §2#5 |
| M6 | Luật `R17` Plain-Chat Everywhere, Luật Brief `R21`, kiểm chéo `R19`, cổng `set phase=spec` & `approve quick`, bảo vệ `tdq_memory` | BẮT BUỘC | Parity 100% Python/Rust; chặn `set phase=spec` (`full`) và `approve quick` (`quick`) khi `slug >= R21_MOC` mà thiếu Brief đạt `R21` hoặc `analyze_chat_turns == 0` trừ Verified Exemption (`--no-ask-reason` trên cả `set` và `approve quick`); chặn `tdq_memory` harvest Brief miễn trừ/nông | §2#5, §2#6 |
| M7 | Đo lường `analyze_chat_wait_sec` & Bộ Test / Eval chất lượng phỏng vấn | BẮT BUỘC | `timing_cmd.rs` + `tdq_timing.py` đo thời gian chờ chat ở `analyze`; thêm test `R21`, `PreToolUse` deny, `Stop` counter, `R17`; nâng cấp `evals/skill-quality/corpus.json` sang tên skill v2 | §2#7, §2#8 |
| M8 | Nâng phiên bản `2.6.0`, biên dịch Rust macOS `darwin-arm64`, đồng bộ 6 bề mặt LF & plugin user-level | BẮT BUỘC | Đồng bộ version `2.6.0` ở `Cargo.toml`, `tdq-config.json`, `plugin.json`, `AGENTS.md`, `CHANGELOG.md`; build `tdq-dispatch-darwin-arm64`, đồng bộ `~/.gemini/config/plugins/tdq-workflow-agy/` & `tdq archify sync-master` | §2#9 |
| M9 | An toàn vận hành, miễn trừ xác thực, bảo toàn 268 Brief lịch sử & cơ chế rollback (R20-6 Core Safety) | BẮT BUỘC | `R21` và cổng `set phase=spec` / `approve quick` chỉ áp từ `slug >= R21_MOC = "2026-12-13-0000"` (`0` lỗi giả trên 268 Brief cũ & test slug cũ); miễn trừ `--no-ask-reason prd|deterministic|followup` chống kẹt ca có PRD sẵn; tắt nhanh chặn UI qua `TDQ_DISABLE_ASK_QUESTION_UI=0` hoặc `docs/tdq/config.json`; giữ nguyên `schema_version: 6` và `VALID_PHASES` | §2#1, §2#5, §2#6, §2#8 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Rust Hook Engine: Hard-Deny `ask_question`, JIT probe latch & `Stop` hook `analyze_chat_turns` | `hooks/rust/tdq-dispatch/src/events/{pre_tool_use.rs,stop_streak.rs,session_start.rs}`, `src/storage.rs` | `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked` xanh; test deny `ask_question` ở `idle/analyze/spec/implement`, `0` `pending_ui_call` rò rỉ, `analyze_chat_turns` tăng khi `Stop` ở `analyze` |
| 2 | Cấu hình `interview` + `swarm` chuẩn hóa & `designer` lane | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `scripts/tdq_config.py`, `hooks/rust/tdq-dispatch/src/cli/config_cmd.rs`, `scripts/defaults/domains/designer.json` (+ plugin mirror) | `tdq config show --json` xuất khối `interview` (`disable_ask_question_ui: true`) & `swarm.ask_on_open: false`, `worker: "gemini-4-hydrogen-xhigh"`; `designer.json` `preferred_lane == "full"` |
| 3 | Luật & Skills Plain-Chat Interview 2.0 (kèm mẫu `<agent-embed>` Widget + Visual Markdown `1B+2B`) | `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}`, `skills/tdq-deep/{SKILL.md,references/{interview.md,product-discovery.md,analyze-research.md,swarm-orchestration.md}}`, `skills/{tdq-spec,tdq-plan,tdq-setup}/SKILL.md` (+ mirror `plugins/tdq-workflow-agy/skills/`) | `AGENTS.md <= 2,500 B`, total always-on `<= 5,000 B`, `tdq-deep/SKILL.md <= 100` dòng, `tdq_meta_gate.py --all` PASS, `diff -rq` 0 drift |
| 4 | Dọn mẫu quy tắc cũ trong `tdq_setup.py` | `scripts/tdq_setup.py` (+ mirror `plugins/tdq-workflow-agy/scripts/tdq_setup.py`) | `git grep -n 'AskUserQuestion\|ask_question' scripts/tdq_setup.py` trả `0` dòng hướng dẫn tích cực dùng UI |
| 5 | State Machine, Domain Probes Pipeline & Memory Guard (Parity Python/Rust) | `scripts/tdq_state.py`, `scripts/tdq_domains.py`, `scripts/tdq_memory.py`, `hooks/rust/tdq-dispatch/src/cli/{state_cmd.rs,scanners.rs,finish_cmd.rs}` (+ plugin mirror) | `tdq state init` mở thẳng `phase=analyze` (có `--phase idle`, đồng bộ `ghi_moc_phase` & `_unfinished()`); `tdq domains route` ghi `.tdq-runtime/domain-probes.json` (0 ghi `state.json`); `set phase=spec` & `approve quick` (`slug >= R21_MOC`) chặn khi stub/`analyze_chat_turns==0` và pass khi có Brief `R21` hoặc `--no-ask-reason`; `tdq_memory` bỏ qua Brief `interview-skip` |
| 6 | Doc Linter `R17` Plain-Chat Everywhere, `R21` Brief Semantic Lint & `R19` Cross-Check (Parity Python/Rust) | `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` (+ plugin mirror) | `tdq lint` chặn mọi chỉ dẫn gọi `ask_question` (`R17`), chặn Brief stub `>= 2026-12-13` (`R21`), trả `0` lỗi trên 268 Brief cũ, chặn Spec `Interview \| CÓ` khi Brief nguồn rỗng (`R19`) |
| 7 | Telemetry đo chờ phỏng vấn trong chat | `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `scripts/tdq_timing.py` (+ plugin mirror) | Test xác nhận `analyze_chat_wait_sec` & `analyze_chat_turns` ghi và hiển thị đúng trong `tdq timing show` |
| 8 | Bộ kiểm thử tự động & Eval chất lượng phỏng vấn v2 | Bộ kiểm thử Python mới cho `R21`/`R17`/cổng chuyển pha + cập nhật suite ngân sách, kiểm chuẩn và `evals/skill-quality/corpus.json` | Chạy trọn bộ kiểm thử Python (`uv run --with pytest pytest`) PASS 100%; `cargo test --locked` PASS 100% |
| 9 | Phiên bản `2.6.0`, binary Rust `darwin-arm64`, đồng bộ user-level & Master Registry | `hooks/rust/tdq-dispatch/Cargo.toml`, `plugins/tdq-workflow-agy/{plugin.json,bin/tdq-dispatch-darwin-arm64}`, `CHANGELOG.md`, `docs/kien-truc.md`, `~/.gemini/config/plugins/tdq-workflow-agy/`, `docs/tdq/models/registry/` | `tdq --version` báo `2.6.0`; `diff -rq` repo vs `~/.gemini/config/plugins/tdq-workflow-agy/` = `0 drift`; `tdq archify sync-master` trả `status=current` |

## 2b. Ranh giới module
| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| Hook Engine (Rust) | `hooks/rust/tdq-dispatch/src/{storage.rs,events/pre_tool_use.rs,events/stop_streak.rs,events/session_start.rs}` | Config & Domains | 1, 5 |
| Config & Domains | `tdq-config.json`, `scripts/{tdq_config.py,tdq_domains.py,defaults/domains/designer.json}`, `hooks/rust/tdq-dispatch/src/cli/{config_cmd.rs,scanners.rs}` | không | 2, 5 |
| State & Memory | `scripts/{tdq_state.py,tdq_memory.py}`, `hooks/rust/tdq-dispatch/src/cli/{state_cmd.rs,finish_cmd.rs}` | Hook Engine, Config & Domains, Doc Linter | 5 |
| Doc Linter | `scripts/doc_lint.py`, `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | không | 6 |
| Prompt, Rules & Setup | `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}`, `skills/tdq-{deep,spec,plan,setup}/**`, `scripts/tdq_setup.py` | Config & Domains | 3, 4 |
| Telemetry | `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs`, `scripts/tdq_timing.py` | Hook Engine | 7 |
| Verification & Release | `tests/**`, `evals/skill-quality/corpus.json`, `hooks/rust/tdq-dispatch/Cargo.toml`, `plugins/tdq-workflow-agy/{plugin.json,bin/*}`, `CHANGELOG.md`, `docs/kien-truc.md` | Tất cả module trên | 8, 9 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Guard as Bộ gác công cụ
    participant Agent as Trợ lý điều phối
    participant State as Máy trạng thái & Kiểm chuẩn
    User->>Agent: Gửi yêu cầu mới
    Agent->>State: Khởi tạo phiên (vào thẳng pha phân tích) và định tuyến lĩnh vực
    State-->>Agent: Lưu tối đa 3 câu hỏi chuẩn đoán theo lĩnh vực
    Guard-->>Agent: Bơm nhắc ngữ cảnh phỏng vấn và chặn cửa sổ trắc nghiệm
    Agent-->>User: Trình bày hiểu bài ngắn, thẻ tương tác nhúng và bảng so sánh trong chat
    Note over Agent,Guard: Kết thúc lượt — bộ gác dừng tự tăng bộ đếm lượt hỏi chat và lưu mốc thời gian
    User->>Agent: Trả lời ngắn theo mã hoặc phản biện tự do
    Agent->>State: Ghi tóm tắt yêu cầu và chuyển sang pha đặc tả
    State-->>Agent: Kiểm tra cấu trúc hỏi đáp và số lượt trao đổi trước khi mở cổng đặc tả
```

HTML Trước/Sau theo [Archify BA](archify-ba.md) là nội dung chính; bảng dưới bổ trợ nhanh:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng phỏng vấn | Khởi tạo kẹt trạng thái chờ, gộp 1 vòng cửa sổ trắc nghiệm trộn câu cấu hình và ẩn bước khám phá | Vào thẳng pha phân tích, 3 nhịp rõ ràng trong khung chat với thẻ tương tác nhúng kèm bảng so sánh gọn |
| Kiểm soát thực thi | Không chặn cửa sổ câu hỏi, không kiểm tra bản tóm tắt yêu cầu, tự do nhảy thẳng sang đặc tả trong 1 lượt | Chặn cứng cửa sổ câu hỏi ở tầng công cụ, đếm lượt trao đổi chat, kiểm tra nội dung bản tóm tắt có miễn trừ xác thực |
| Đo lường & Độ sâu | Không ghi nhận lượt trao đổi, tỷ lệ câu cấu hình chiếm 50 đến 100 phần trăm, 47 câu chuẩn đoán bị bỏ quên | Bơm đúng câu chuẩn đoán theo lĩnh vực, 0 phần trăm câu cấu hình ở vòng khám phá, đo đủ lượt hỏi và thời gian chờ |

## 3. Cách tiếp cận & lý do
- Chọn: Chặn cứng `ask_question` ngay tại Rust `PreToolUse` (`handle_ask_tool`), đếm `analyze_chat_turns` ngay tại Rust `Stop` (`handle_stop_deep_only`), lưu probes & runtime metadata thuần trong `.tdq-runtime/{domain-probes.json,turn-meta-<sid>.json}` (tôn trọng tuyệt đối luật ghi đơn `state.json`), mở rộng `tdq-deep/SKILL.md` lên `~75–85` dòng (`<= 100`), và dùng cặp `<agent-embed>` Question Card Widget + Visual Markdown Cards (`1B + 2B`) — Vì:
  - Giữ nguyên **100%** ngân sách `hooks.json` (`3` events, `<= 5` entries, cấm `PostToolUse` theo bộ test ngân sách AGY v2) và `schema_version: 6` / `VALID_PHASES`.
  - Tránh lỗi deadlock khi đếm lượt hỏi từ `ask_question` vốn đã bị tắt; không thể giả mạo `analyze_chat_turns >= 1` trong 1 lượt duy nhất.
  - Phù hợp hoàn toàn kết quả thực chứng trên 268 Brief và đối chuẩn SOTA (`SWE-RPG`, `SAGE-Agent`, `Buçinca 2021`, `Anthropic Context Engineering`).
- Đã loại:
  - *Thêm hook `PostToolUse` để theo dõi phỏng vấn* — Vì: bị khóa cứng bởi bộ kiểm ngân sách hook AGY v2 (`<= 5` entries, đúng 3 events, cấm `PostToolUse`).
  - *Chỉ cấm `ask_question` bằng prompt mà không chặn bằng Rust hook* — Vì: system prompt nền của IDE vẫn quảng cáo tool `ask_question`, dễ gây rò rỉ gọi nhầm theo thói quen (~50% coin-flip adherence).
  - *Áp luật Brief `R21` cho toàn bộ file lịch sử mà không có mốc ngày* — Vì: 268 Brief cũ trước 2026-12-13 sẽ bị lỗi giả hàng loạt khi chạy `tdq lint`.
  - *Giữ `ask_question` với nhãn `(Recommended)` và chỉ sửa lời nhắc* — Vì: xung đột yêu cầu trực tiếp của người dùng về việc tắt hẳn UI popup và chuyển sang thẻ tương tác + chat trực quan.

## 3b. Năng lực & công cụ
Phán quyết chỉ nhận `DÙNG` / `KHÔNG` / `NỀN`; ưu tiên MCP-First.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | `plugin:tdq-workflow-agy` | DÙNG | Điều phối quy trình và nâng cấp trực tiếp thân skill + 4 references (M2, M4) |
| `tdq-spec` | `plugin:tdq-workflow-agy` | DÙNG | Lập Spec R14–R20, Archify BA preview và chuyển back-edge `§7` sang Plain Chat (M3) |
| `tdq-plan` | `plugin:tdq-workflow-agy` | DÙNG | Lập Plan 1-1 `§1c` và chuyển phần hỏi ẩn số sang Plain Chat (M3) |
| `tdq-setup` | `plugin:tdq-workflow-agy` | DÙNG | Chuyển 3 cổng xác nhận cài đặt sang Plain Chat (M3) |
| `tdq-qc-report` | `plugin:tdq-workflow-agy` | DÙNG | QC `ultra`, đồng bộ Master Registry và xuất báo cáo HTML (M8) |
| `generative_ui` | `builtin` | DÙNG | Quy chuẩn thiết kế `<agent-embed>` Question Card Widget `<= 450px` (M2) |
| `tdq-workflow-agy_lsp` | MCP | DÙNG | Kiểm tra symbol & blast radius cho Python/Rust trước khi sửa (M1, M5, M6, M7) |
| Đã xét 21 skill khác | plugin/builtin | NỀN/KHÔNG | Khác lĩnh vực hoặc không dùng Swarm mới (chi tiết tại Brief `../brief/2026-12-13-1633-interview-2-0-plain-chat.md`) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Từng bước (Step-by-step):**
  1. **Config Resolution (`tdq-config.json`, `docs/tdq/config.json`, `tdq_config.py`, `config_cmd.rs`):** Thêm khối `interview` với mặc định `disable_ask_question_ui = true`, `channel = "plain_chat"`, `question_ui_mode = "widget_plus_markdown"`, `option_include_example = true`, `max_questions_per_round = 4`, `auto_derive_muc_qc = true`. Thứ tự ưu tiên chuẩn TDQ: biến môi trường `TDQ_DISABLE_ASK_QUESTION_UI` (`0`/`false` -> bật lại UI) > **`docs/tdq/config.json`** (override cấp dự án) > `plugins/tdq-workflow-agy/tdq-config.json` / `tdq-config.json` (mặc định plugin) > mặc định cứng `true`. Đồng bộ `swarm.ask_on_open = false`, `swarm.role_models.worker = "gemini-4-hydrogen-xhigh"`.
  2. **Rust `PreToolUse` Hard-Deny, Wait Flush & JIT Probe Latch (`pre_tool_use.rs`):**
     - Ngay tại **lối vào `handle_pre_tool_use_with_options`** (chỉ với main agent `role_opt.is_none()`, trước định tuyến allow/deny): nếu `phase == "analyze"` và `TurnMeta.last_analyze_stop_ts` tồn tại, tính `wait_sec = max(0, now - last_analyze_stop_ts)`, cộng dồn vào `TurnMeta.analyze_chat_wait_sec` và xóa `last_analyze_stop_ts` để không bỏ lỡ lượt bị deny.
     - Trong `handle_ask_tool` (dòng `:2640`): đọc `resolve_disable_ask_question_ui(ctx)` **ngay đầu hàm, trước `stash_pending_ui_call` (`:2648`) và trước kiểm tra `ctx.state()`**. Nếu `true`, ghi log `deny_ui_disabled` (khi `TDQ_LOG=1`) và trả ngay `HookDecision::deny("[TDQ:CHAT-INTERVIEW] Giao diện ask_question đã tắt (interview.disable_ask_question_ui=true). Hãy trình bày câu hỏi trực tiếp trong chat bằng Thẻ Widget (<agent-embed>) + bảng Visual Markdown Cards (mỗi PA: 1 dòng Được, 1 dòng Rủi ro, 1 dòng Ví dụ) và dừng lượt chờ người dùng trả lời.")`.
     - Trong `maybe_attach_two_hat_latch` (dòng `:4258`): theo dõi chữ ký riêng `consult_probes_sig` trong `TurnMeta` (tách biệt hoàn toàn khỏi `active_lens_sig` để không bị che khuất). Khi `phase == "analyze"` và `consult_probes_sig` chưa khớp request hiện tại, đọc `<= 3` câu rút gọn (`<= 280` chars) từ `.tdq-runtime/domain-probes.json` và đính kèm 1 dòng JIT: `[TDQ:CONSULT | plain-chat | lens=<id> | probes=<p1; p2; p3> | MUST read interview.md & product-discovery.md]`.
  3. **Rust `Stop` Hook Chat Turn Counter (`stop_streak.rs`, `storage.rs`):**
     - Mở rộng `TurnMeta` (`storage.rs`) thêm các trường `#[serde(default)]`: `analyze_chat_turns: u32`, `last_analyze_stop_ts: Option<String>`, `analyze_chat_wait_sec: f64`, `analyze_request_slug: Option<String>`, `consult_probes_sig: Option<String>`.
     - Trong `handle_stop_deep_only` (`stop_streak.rs:287`): ngay sau kiểm tra `is_terminal_stop`, subagent, và đọc `state`, nếu `!req.is_empty() && phase == "analyze"`: nạp `TurnMeta`, nếu `analyze_request_slug != Some(req)` thì reset bộ đếm về `0` và gán `req`; tăng `analyze_chat_turns += 1`, đặt `last_analyze_stop_ts = Some(now_iso_utc())`, ghi atomic vào `.tdq-runtime/turn-meta-<sid>.json`, rồi vẫn trả `HookDecision::empty_json()` (0 chặn, O(1)).
  4. **Domain Probes & `tdq state init` / `set phase=spec` / `approve quick` Gates (`tdq_domains.py`, `scanners.rs`, `tdq_state.py`, `state_cmd.rs`):**
     - `tdq domains route` ghi tóm tắt `<= 3` `diagnostic_probes` **chỉ vào `.tdq-runtime/domain-probes.json`** (tuyệt đối không ghi `state.json`, giữ nguyên luật ghi đơn ở `docs/kien-truc.md:22`); ở chế độ text ngắn in thêm 1 dòng `Probes: ...`.
     - `tdq state init` mở mặc định `phase = "analyze"` (hỗ trợ `--phase idle` cho ca đặc thù), đồng bộ `ghi_moc_phase(state, state["phase"], ...)` và kiểm tra `_unfinished()` để tránh false warning khi vừa khởi tạo; giữ nguyên `VALID_PHASES` & `schema_version = 6`; xóa chuỗi `"do NOT stop to wait for the user here"` khỏi `ROW_QUICK_ANALYZE` và cập nhật `PHASE_TABLE["analyze"]`.
     - `tdq state set brief_file=<path>` kiểm tra tệp tồn tại trên đĩa khi `active_request >= R21_MOC ("2026-12-13-0000")` (chấp nhận đường dẫn tương đối từ `workspace_root`, bảo toàn 100% test slug cũ).
     - Hỗ trợ cờ tùy chọn `--no-ask-reason <prd|deterministic|followup>` trên **cả** `tdq state set phase=spec` (`full`) **lẫn** `tdq state approve quick` (`quick`). Khi `active_request >= R21_MOC ("2026-12-13-0000")`:
       1. Yêu cầu `brief_file` đã đăng ký, tồn tại trên đĩa và PASS `R21`.
       2. Tổng hợp `analyze_chat_turns` từ tất cả `.tdq-runtime/turn-meta-*.json` khớp `active_request` (bài test CLI độc lập seed trực tiếp `.tdq-runtime/turn-meta-test.json`, không thêm field lạ vào `state.json`).
       3. Chỉ cho phép đi tiếp khi `analyze_chat_turns >= 1` HOẶC có `--no-ask-reason <prd|deterministic|followup>` khớp thẻ `<!-- interview-skip: <type> — <reason >= 20 chars> -->` + `### Giả định & Bẫy` có `>= 2` mục. Ngược lại trả exit non-zero kèm chỉ dẫn sửa rõ ràng.
  5. **Doc Linter `R17`, `R21`, `R19` Parity (`doc_lint.py`, `doc_lint_cmd.rs`):**
     - **`R17` (Plain-Chat Everywhere):** Bỏ qua dòng nằm trong code fence (`doc.in_fence[idx]`); giữ đúng cú pháp miễn trừ chuẩn **`<!-- doc-lint: allow R17 -->`**; giữ đủ và mở rộng tập từ phủ định (`never|do not|don't|cannot|can't|ban(ned)?|forbid(den)?|avoid|without|zero|no|disable(d)?|deny|denied|block(ed)?|instead of|rather than`); cấm mọi chỉ dẫn tích cực gọi `ask_question` trên toàn bộ `skills/*/SKILL.md`, `skills/*/references/*.md`, `rules/*.md`.
     - **`R21` (Brief Semantic Lint — chỉ kích hoạt với slug `>= R21_MOC = "2026-12-13-0000"`):** Kiểm tra file `docs/tdq/brief/<slug>.md` bắt buộc có: (a) `## Nguyên văn` (hoặc `## Nguyên văn yêu cầu`) không rỗng; (b) `### B3` hoặc `### Phạm vi đã chốt` không placeholder (`TBD`/`...`); (c) `### Giả định & Bẫy` có `>= 1` mục (hoặc `>= 2` mục khi có thẻ `<!-- interview-skip -->`); (d) `## Hỏi đáp` có `>= 1` cặp Q&A thực chất không chỉ gồm từ khóa Meta (`muc_qc`/`swarm`/`output format`), HOẶC có thẻ `<!-- interview-skip: (prd|deterministic|followup) — <reason >= 20 chars> -->`.
     - **`R19` Cross-Check (`>= R21_MOC`):** Nếu Spec `§1b` ghi `Interview | CÓ` thì xác minh tệp Brief khai báo ở header tồn tại và đạt `R21` (không trống `## Hỏi đáp`).
  6. **Memory Harvest Guard (`tdq_memory.py`, `finish_cmd.rs`):** Bỏ qua auto-harvest mục `## Hỏi đáp` / `Phạm vi đã chốt` nếu Brief chứa `<!-- interview-skip: ... -->` hoặc không đạt `R21`.
  7. **Chat Interview Redesign (`1B + 2B`) & Non-Analyze Flows (`skills/`, `rules/`, `tdq_setup.py`):**
     - `tdq-deep/SKILL.md` (`~75–85` dòng) và `interview.md` quy định chuẩn mỗi vòng phỏng vấn trong chat luôn gồm: (a) **Thẻ Widget tương tác `<agent-embed>`** tuân thủ WCAG 2.2 AA: tab từng câu, `<= 450px` chiều cao, `bg-transparent`, `0` `:root`, wrap gọn ở `360px` (`min-w-0`), nút/tab đạt vùng chạm tối thiểu `44px` trên mobile, độ tương phản `>= 4.5:1` bằng biến ngữ nghĩa host, nút 1-click Copy **kèm ô copy-box chọn nhanh dự phòng** khi `navigator.clipboard` bị chặn; (b) **Bảng Visual Markdown Cards gọn** ngay bên dưới (mỗi phương án đúng 3 dòng súc tích: `Được` · `Rủi ro` · `Ví dụ`, tối đa 3–4 câu/vòng, 0 câu Meta); (c) **High-Risk Echo Lock** (khi user trả lời nhanh *"chọn phương án an toàn nhất"*, chốt thẳng phương án an toàn và ghi rõ rủi ro vào `### Giả định & Bẫy`).
     - Chuyển `/tdq-setup`, `tdq-spec` `§7`, `tdq-plan` ẩn số, và `tdq_setup.py` sang 100% Plain Chat.
- **Độ phức tạp / Hợp đồng:**
  - `PreToolUse` hard-deny `ask_question` & `Stop` `analyze_chat_turns`: Time $O(1)$, Space $O(1)$ (< 2ms I/O trên 1 file JSON `< 2 KB`).
  - `R21` Brief lint & `R17` scan: Time $O(L)$ với $L$ là số dòng tài liệu, Space $O(L)$.
- **Ca góc hiểm:**
  - *Workspace không có `docs/tdq/state.json` (L0 / `/tdq-setup` máy mới):* `PreToolUse` vẫn đọc config plugin gốc (`disable_ask_question_ui = true`) và chặn `ask_question` sạch, không crash khi `ctx.state()` là `None`.
  - *Tệp `turn-meta-*.json` bị hỏng JSON hoặc nhiều session ID:* Fail-safe đọc bỏ qua file lỗi, tổng hợp `analyze_chat_turns` qua mọi session khớp `active_request`, không làm treo hook.
  - *User dán sẵn PRD 500 dòng không cần phỏng vấn:* Agent chạy `tdq state set phase=spec --no-ask-reason prd` kèm `<!-- interview-skip: prd — ... -->` và `>= 2` dòng `### Giả định & Bẫy` -> qua cổng trơn tru, không bị hỏi rác.
  - *Trình duyệt/môi trường không render `<agent-embed>`:* Bảng Visual Markdown Cards ngay bên dưới trong chat đảm bảo đọc đủ 100% thông tin và trả lời nhanh bằng `1A 2B`.

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Quy trình cũ giống phòng khám phát sẵn tờ trắc nghiệm tô đáp án đầu tiên rồi cho tự mua thuốc mà không kiểm tra đơn.
  - Bản hai chấm sáu bỏ hẳn tờ trắc nghiệm cứng nhắc, chuyển sang bàn tư vấn có thẻ chọn kèm ví dụ thực tế và đặt chốt kiểm tra ở cửa phòng trước khi kê đơn.
- **Thuật ngữ:**
  - Bộ gác trước công cụ: lớp kiểm tra tự động chạy ngay trước khi trợ lý gọi một công cụ, dùng để chặn cửa sổ hỏi đáp và bơm gợi ý chuyên sâu đúng pha.
  - Bộ đếm lượt chat: con số tăng lên mỗi khi trợ lý dừng lại nhường lời cho người dùng trong pha phân tích, giúp chứng minh đã có đối thoại thực tế qua ranh giới lượt.
  - Miễn trừ có chứng cứ: lối đi hợp lệ khi người dùng đã cung cấp tài liệu yêu cầu cực kỳ đầy đủ, cho phép bỏ qua vòng hỏi nhưng vẫn phải ghi rõ lý do và các rủi ro đã kiểm tra.

## 4. Yêu cầu bắt buộc
- Log service Rust/Python giữ mặc định ISO-8601 stderr và tắt sạch hoàn toàn khi `TDQ_LOG=0` (kiểm chứng cả `TDQ_LOG=1` và `TDQ_LOG=0`).
- Hàm mới hoặc hàm sửa giữ `<= 50` LOC/hàm (`cyc <= 10`, `cog <= 15`), không nuốt lỗi im lặng, không để `TODO`/placeholder stub.
- Mọi thay đổi ở `scripts/`, `skills/`, `agents/`, `tdq-config.json` phải đồng bộ `0 drift` LF sang `plugins/tdq-workflow-agy/` (6 bề mặt theo `docs/kien-truc.md`) và chạy `scripts/i18n_check.py` exit `0`.
- Mọi tính năng CLI mới (`R17`, `R21`, `R19`, `set phase=spec`, `domains route`, `config`, `timing`) giữ 100% parity hành vi giữa Rust (`hooks/rust/tdq-dispatch/`) và Python (`scripts/`).
- Phát triển theo đúng chu kỳ TDD `red -> green`; có unit test cho mọi đường rẽ mới và chạy sạch bằng một lệnh.

## 5. Ràng buộc & rủi ro
Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `hooks/rust/tdq-dispatch/` và `scripts/` giữ 100% parity hành vi CLI; `scripts/` **không** được import từ bên ngoài luồng CLI độc lập và `plugins/tdq-workflow-agy/scripts/` phải giữ 0 drift LF với `scripts/`. — chạm ở `scripts/{tdq_state.py,doc_lint.py,tdq_domains.py,tdq_config.py,tdq_memory.py,tdq_timing.py,tdq_setup.py}` và `hooks/rust/tdq-dispatch/src/cli/*`.
- 6 bề mặt đồng bộ (`skills/`, `plugins/tdq-workflow-agy/skills/`, `agents/`, `plugins/tdq-workflow-agy/agents/`, `scripts/`, `plugins/tdq-workflow-agy/scripts/`) luôn khớp từng byte LF; `skills/` chỉ nhắc tên lệnh `tdq <group>`, cấm chép code script vào skill. — chạm ở toàn bộ `skills/` và `plugins/tdq-workflow-agy/`.
- Chỉ `tdq state` (`hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` và `scripts/tdq_state.py`) được ghi `docs/tdq/state.json` và `docs/tdq/STATE.md` (schema 6); mọi nơi khác chỉ đọc qua CLI. — chạm ở `state_cmd.rs`, `tdq_state.py` (`TurnMeta` và `domain-probes.json` nằm trong `.tdq-runtime/`, không sửa trái phép `state.json`).
- File code mới bắt buộc nằm trong `hooks/rust/tdq-dispatch/`, `scripts/` (kèm mirror `plugins/tdq-workflow-agy/scripts/`), hoặc `tools/`; đổi module kiến trúc lõi, CLI, hook, rule/skill phải cập nhật `docs/tdq/models/registry/` (`tdq archify sync-master`). — chạm ở bước hoàn tất QC và cập nhật Master Registry.
- `tests/` gọi được vào mọi tầng; không tầng runtime nào được import `tests/`. — chạm ở bộ kiểm thử `R21`/phỏng vấn mới và các bộ kiểm thử cập nhật.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Các test cũ trong `tests/` (như `test_doc_lint_approval_ux.py`, `test_jarvis_e2e_s1_s6.py`, `pre_tool_use.rs` tests) đang giả định `ask_question` được phép ở `analyze` hoặc `init` dừng ở `idle` | Có thể FAIL test hồi quy nếu đổi mặc định đột ngột | Rà toàn bộ test gọi `ask_question` / `init` trước khi sửa; cung cấp `--phase idle` & `TDQ_DISABLE_ASK_QUESTION_UI=0` cho test đặc thù và cập nhật các bài test phản ánh hợp đồng v2.6.0 mới |
| Mở rộng `tdq-deep/SKILL.md` vượt trần 100 dòng hoặc làm `AGENTS.md` vượt `2,500 B` | FAIL `test_agy_v2_budget.py` và `test_doc_lint_approval_ux.py` | Giữ `AGENTS.md <= 2,400 B` (ngắn hơn bản cũ nhờ gộp 1 kênh Plain Chat) và khóa `tdq-deep/SKILL.md` ở mức `72–85` dòng; kiểm bằng `tdq_meta_gate.py --all` |
| Binary Rust Linux (`tdq-dispatch-linux-x86_64`) không có toolchain `x86_64-unknown-linux-gnu` cài sẵn trên máy macOS hiện tại | Bản binary Linux trong repo chưa khớp v2.6.0 ngay tại máy cục bộ | Build ngay bản macOS `darwin-arm64` và thử cross-compile Windows `x86_64-pc-windows-gnu` (đã có target cài sẵn); ghi rõ giới hạn Linux vào báo cáo và `lech_spec` nếu không build được cục bộ |
| Chặn `set phase=spec` quá gắt làm phiền user khi đã đưa sẵn đặc tả chi tiết | Tăng ma sát UX | Áp dụng Verified Exemption (`--no-ask-reason prd|deterministic|followup` + `<!-- interview-skip -->` + `>= 2` dòng `### Giả định & Bẫy`) và mốc `R21_MOC = "2026-12-13-0000"` |

## 6. QC & Definition of Done
Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Rust Hook Hard-Deny `ask_question` & `Stop` Counter (`cargo test --locked`) | `100%` test Rust PASS (`>= 198` tests), `ask_question` bị `deny` trên mọi pha (`0` `pending_ui_call` rò), `Stop` tăng `analyze_chat_turns` ở `analyze` | 191 passed (186 lib + 5 bin, 4.67s); `ask_question` hiện `0%` bị chặn | Phân tách kiểm tra unit từng handler, khắc phục lỗi logic và re-run `cargo test --locked` |
| Q2 | Ngân sách Always-On & Hooks O(1) (suite ngân sách AGY v2) | `AGENTS.md <= 2,500 B`, tổng always-on `<= 5,000 B`, `hooks.json` đúng `3` events / `<= 5` entries (`0` `PostToolUse`) | `AGENTS.md = 2,421 B`; `hooks.json = 5` entries / `3` events (PASS) | Cắt gọn câu thừa trong `AGENTS.md` hoặc đưa ví dụ chi tiết sang `interview.md` |
| Q3 | Giới hạn dòng Skill & Luật `R17` Plain-Chat Everywhere (suite Approval UX) | `tdq-deep/SKILL.md <= 100` dòng; `0` vi phạm `R17` trên toàn bộ `skills/` & `rules/`; `R17` phát hiện lỗi khi thử chèn chỉ dẫn gọi `ask_question` | `tdq-deep/SKILL.md = 30` dòng; hiện có `6` điểm ngoài `analyze` gọi `ask_question` | Rút gọn bảng minh họa trong `SKILL.md` sang `interview.md` và cập nhật bộ regex `R17` đồng bộ Python/Rust |
| Q4 | Luật Brief `R21`, kiểm chéo `R19` & Cổng `set phase=spec` / `approve quick` (suite kiểm chuẩn Brief & Interview) | Brief stub 5 dòng `>= 2026-12-13` bị chặn (exit `1`); `0` lỗi giả trên toàn bộ `268` Brief lịch sử; `set phase=spec` (`full`) & `approve quick` (`quick`) chặn khi `analyze_chat_turns == 0` (`slug >= R21_MOC`) và mở khi đủ điều kiện hoặc có Verified Exemption | Hiện `0` luật cấu trúc chạy trên `docs/tdq/brief/` (stub 5 dòng exit `0`), `0` check ở `set phase=spec` & `approve quick` | Tinh chỉnh heuristic tách Q&A thực chất vs Meta của `R21` và kiểm lại trên toàn tập 268 Brief |
| Q5 | Parity Rust/Python, Meta-Gate, Sync 6 bề mặt & Plugin user-level | `tdq_meta_gate.py --all` PASS; `i18n_check.py` exit `0`; `diff -rq` 6 bề mặt & `~/.gemini/config/plugins/tdq-workflow-agy/` = `0 drift`; `tdq --version` = `2.6.0`; `TDQ_LOG=0` xuất `0` dòng log stderr | `tdq_meta_gate` PASS (4/4); version hiện `2.5.0`; `0 drift` hiện tại | Chạy `sync_plugin_scripts.py` / copy chuẩn LF và rebuild `tdq-dispatch-darwin-arm64` rồi đối chiếu lại |
| Q6 | Bộ Test Python & Master Registry Archify (`muc_qc=ultra`) | `uv run --with pytest pytest` PASS `100%` toàn bộ suite; `tdq archify sync-master` trả `status=current` (`0` gaps); `tdq-qc-tester` + `tdq-reviewer` Red-Team xác nhận PASS | 33/33 test mục tiêu PASS (5.20s); chưa chạy full suite cho tính năng mới | Tách lỗi thành task `QCn.1` (`<= 3` vòng), sửa tận gốc hoặc ghi `lech add` nếu dính giới hạn OS Linux cross-compile |

DoD: Đạt đủ `Q1`–`Q6`, bản binary macOS `darwin-arm64` v2.6.0 đã biên dịch và cài sống tại `~/.gemini/config/plugins/tdq-workflow-agy/` (`tdq --version` báo `2.6.0`), Master Registry `status=current`, và QC `ultra` (`tdq-qc-tester` + `tdq-reviewer`) xác nhận PASS không còn lỗi Critical/High.

## 7. Câu hỏi còn mở
(Không còn câu hỏi mở — toàn bộ quyết định đã được chốt trực tiếp qua 2 vòng phỏng vấn trong chat và lưu tại Brief `../brief/2026-12-13-1633-interview-2-0-plain-chat.md`.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-13-1633-interview-2-0-plain-chat-preview.manifest.json -->
<!-- manifest_digest: 631d0c34083ae9d124976bc960cc68e9fb4ff48bfadd8727ad7145869e2e33a6 -->
<!-- tdq-archify-binding:end -->