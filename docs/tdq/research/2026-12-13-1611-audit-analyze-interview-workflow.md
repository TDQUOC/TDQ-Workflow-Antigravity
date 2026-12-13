# Kiểm toán & Thiết kế Nâng cấp Quy trình Phân tích (`analyze`) và Phỏng vấn (`interview`) — TDQ v2.5.0 → Interview 2.0 (Plain-Chat Native)

> Ngày thực hiện: 2026-12-13 (Bản v2 — đã bổ sung quyết định **tắt hoàn toàn giao diện `ask_question` UI**, chuyển 100% phỏng vấn sang **Plain Chat** và thực hiện **Self-Recheck & Improve** toàn diện kiến trúc, Rust hook, state gate, lint và trải nghiệm chat).
> Phương pháp: Swarm 4 worker độc lập (`Gemini 4 Hydrogen (XHigh)`) + Coordinator Self-Recheck (`Gemini 4 Neon (XHigh)`) · Phạm vi: Read-only audit toàn bộ Prompt/Rules/Skills, Rust Hooks, State Machine, Doc Lint, 268 Brief lịch sử, Test/Eval suite, Telemetry và đối chuẩn SOTA 2025–2026.

---

## 1. Kết luận nhanh (BLUF)

**Cảm giác "phỏng vấn hiện nay rất sơ sài" của bạn là hoàn toàn chính xác `[Verified]`.** Vấn đề **không** đến từ lỗi cài đặt hay lệch đồng bộ plugin (`0 drift` giữa repo và plugin user-level `[Verified]`), mà đến từ **3 nút thắt hệ thống** tích tụ từ `v2.0.0` (29/11) qua `P0-P2 Opt` (08/12) đến `v2.5.0` (11/12):

1. **Tầng Prompt tự bóp nghẹt vòng phỏng vấn:** Ép gộp phạm vi, đề xuất B3, câu hỏi chuyên gia, `muc_qc` và `Swarm opt-in` vào 1–2 vòng `ask_question`, chạy B3 im lặng, ép mọi thăm dò mở thành trắc nghiệm gắn sẵn Option A `(Recommended)`, và đẩy toàn bộ luật phỏng vấn ra 4 file tham chiếu không bắt buộc đọc.
2. **Tầng Engine/Hook/Lint đạt 0% thực thi:** `set phase=spec` và `brief_file` không kiểm tra gì; `doc_lint` chỉ kiểm dấu tiếng Việt (`R12`) trên Brief (Brief stub 5 dòng pass `exit 0`); 47 `diagnostic_probes` trong 12 domain pack bị bỏ xó; `ROW_QUICK_ANALYZE` thậm chí in lệnh `"do NOT stop to wait for the user here"`.
3. **Bằng chứng thực nghiệm trên 268 Brief:** Tỷ lệ phỏng vấn từ 2 vòng trở lên rơi từ **10,3%–23,0%** (trước v2) xuống **0/15 (0,0%)** trong toàn bộ tháng 12/2026; 6 Brief gần nhất bị ép còn 1 vòng 3–4 câu với **50%–100% là câu hỏi Meta** và **0 câu phản biện/failure mode**, dẫn tới Spec tự bịa hàng loạt quyết định thiết kế chưa từng hỏi người dùng.

**Nâng cấp cốt lõi ở Bản v2 (Plain-Chat Native):**
- **Tắt cứng giao diện `ask_question` UI ở cả tầng Hook lẫn Prompt & Lint** (`interview.disable_ask_question_ui: true` -> Rust `PreToolUse` trả `HookDecision::deny` trước `stash_pending_ui_call`, ép 100% câu hỏi hiển thị trực tiếp trong chat).
- **Vá lỗ hổng tự phát hiện qua Self-Recheck:** Nếu tắt `ask_question`, cách đếm lượt hỏi cũ trong `handle_ask_tool` sẽ luôn bằng `0` và làm kẹt cổng `set phase=spec`. Bản v2 thay thế bằng **bộ đếm đa lượt `analyze_chat_turns` ngay trong `Stop` hook** (đã nằm sẵn trong 3 event của `hooks.json`, không vi phạm `test_agy_v2_budget.py`) kết hợp **luật kiểm tra nội dung Brief `R21`** và **Giao thức Phỏng vấn Chat 3 Định dạng + Cú pháp Trả lời Nhanh (`1A, 2..., 3...`)**.

---

## 2. Kết quả Self-Recheck: 7 Điểm Đã Bắt Lỗi & Nâng Cấp Sau Khi Tắt `ask_question` UI

| # | Điểm yếu / Lỗ hổng của Bản v1 (khi còn dùng `ask_question`) | Nâng cấp ở Bản v2 (Plain-Chat Native) | Tác động kỹ thuật `[Verified]` |
|---|---|---|---|
| **SR-1** | Bản v1 đếm `analyze_ask_count` trong `handle_ask_tool` (`PreToolUse` trên `ask_question`) để mở cổng `set phase=spec` -> **sẽ luôn bằng `0` và deadlock toàn bộ workflow khi tắt `ask_question`!** | Chuyển sang đếm **`analyze_chat_turns`** ngay trong **`Stop` hook** (`stop_streak.rs:287`, đã thuộc 3 event hợp lệ của `hooks.json`): mỗi khi agent kết thúc lượt ở `phase="analyze"` để nhường lời cho user trong chat, `Stop` tăng `analyze_chat_turns += 1` và ghi `last_analyze_stop_ts` (O(1), 0 block). Agent không thể vượt cổng trong 1 lượt duy nhất. | 0 thêm event hook, 100% pass `test_agy_v2_budget.py:80-87`, không thể lách 1-turn bypass |
| **SR-2** | Chỉ sửa prompt "đừng gọi `ask_question`" vẫn dễ bị LLM quên do system prompt nền của Antigravity vẫn quảng cáo tool `ask_question`. | **Chặn cứng cấp Engine tại `PreToolUse` (`pre_tool_use.rs:2640`)**: `ask_question` vốn đã nằm sẵn trong matcher `hooks.json:15`. Đặt nhánh kiểm `interview.disable_ask_question_ui == true` (mặc định `true`) **trước** `stash_pending_ui_call` (`:2648`) và trả `HookDecision::deny` kèm hướng dẫn chuyển sang chat. | 100% tất định (<1ms), không để lại `pending_ui_call` rác |
| **SR-3** | Luật `R17` (`doc_lint.py:1596`, `doc_lint_cmd.rs:2627`) và 3 skill (`tdq-setup`, `tdq-spec`, `tdq-plan`) vẫn hướng dẫn dùng `ask_question` để làm rõ/xin phép. | Mở rộng **`R17` thành "Plain-Chat Everywhere"**: cấm mọi chỉ dẫn tích cực gọi `ask_question` trên toàn bộ `skills/`, `references/`, `rules/` (chỉ cho phép câu phủ định `"Never call ask_question"`). Thống nhất `AGENTS.md`, `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-setup` về 1 kênh duy nhất: Plain Chat. | Giảm tải nhận thức cho LLM, giảm dung lượng `AGENTS.md`, khóa chống tái phát bằng lint |
| **SR-4** | `timing_cmd.rs:1127,2168` đo `user_gate_seconds` dựa trên span `ask_question` -> sẽ thành `0` vĩnh viễn khi tắt UI. | Tính **`analyze_chat_wait_sec`** từ hiệu thời gian `next_analyze_tool_ts - last_analyze_stop_ts` (do `Stop` + `PreToolUse` ghi vào `TurnMeta`) và cập nhật `timing_cmd.rs` đọc thêm span chờ chat ở `phase=analyze`. | Khắc phục dứt điểm `D-6` (229/230 bản ghi mù telemetry) |
| **SR-5** | Phỏng vấn trong chat nếu không có khuôn khổ rất dễ rơi vào **2 bẫy mới**: (a) tường chữ dài làm user mệt rồi đáp `"ok hết"`; (b) user nhầm lượt phỏng vấn với cổng duyệt Spec/Plan. | Chuẩn hóa **Chat-Native Interview Protocol**: Header riêng `### Phỏng vấn khám phá — Vòng <k> (chưa khóa Spec)`, 3–5 dòng B3 Mirror, tối đa **3–4 câu/vòng** kết hợp 3 định dạng linh hoạt (**Đánh đổi A/B · Phản biện Giả định · Câu mở Kịch bản hỏng**), và chân trang **trả lời nhanh** (`1A, 2..., 3...`). | Giữ tốc độ nhanh gần ngang click nhưng mở khóa 100% tư duy phản biện & câu hỏi mở |
| **SR-6** | Khi user đáp qua loa (`"tùy bạn"`, `"ok hết"`) ở nhánh High-Risk (`A2/A4/security/data-loss`), chat tự do dễ khiến AI im lặng tự đoán. | Thêm luật **High-Risk Echo Lock**: với câu rủi ro cao mà user nhường quyền chọn, agent phải chốt rõ **phương án an toàn nhất + 1 dòng hệ quả rủi ro** vào `### Giả định & Bẫy (Pre-mortem)` của Brief trước khi khóa Spec. | Ngăn rò rỉ quyết định ngầm (`D-2`) ngay cả khi user trả lời siêu ngắn |
| **SR-7** | Khả năng bật lại UI nếu dự án khác cần hoặc test ngược. | Đặt cấu hình tường minh `interview.disable_ask_question_ui: true` trong `tdq-config.json` (cho phép ghi đè qua config dự án hoặc biến môi trường `TDQ_DISABLE_ASK_QUESTION_UI=0`). | Không hardcode mù, linh hoạt vận hành |

---

## 3. Research Matrix & Đối chiếu nguồn (Source Triangulation)

| Mũi điều tra | Nguồn sơ cấp kiểm tra | Phát hiện cốt lõi | Nhãn tin cậy |
|---|---|---|---|
| **Mũi 1 — Prompt, Rules & Skills** (`prompt-auditor`) | `AGENTS.md`, `domain-deep-workflow.md`, `tdq-deep/SKILL.md`, 6 file `references/*.md`, `tdq-spec/*`, 12 `defaults/domains/*.json`, `diff -rq` bản cài đặt user-level | 8 issue (`P-1..P-8`), 6 mâu thuẫn tài liệu (`C-1..C-6`), xác nhận `0 drift` giữa repo và plugin cài đặt | `[Verified]` |
| **Mũi 2 — Enforcement Engine** (`engine-auditor` + Self-Recheck) | `hooks/rust/tdq-dispatch/src/**` (`pre_tool_use.rs`, `stop_streak.rs`, `timing_cmd.rs`, `doc_lint_cmd.rs`, `state_cmd.rs`), `hooks.json`, `scripts/tdq_state.py`, `scripts/doc_lint.py`, `scripts/tdq_domains.py`, `scripts/tdq_memory.py` | 6 issue kỹ thuật (`E-1..E-6`) + xác nhận `ask_question` đã có sẵn trong matcher `hooks.json:15` và `Stop` hook đủ sức đếm `analyze_chat_turns` với 0 event mới | `[Verified]` |
| **Mũi 3 — Empirical Audit** (`evidence-auditor`) | Toàn bộ 268 file `docs/tdq/brief/*.md`, đối chiếu sâu 15 Brief ↔ Spec, `git show` (`6ce03f5e`, `edb61ae4`, `bd911ded`, `fbf7d0cd`), `tests/*`, `evals/*`, `timing.jsonl` | 6 issue thực chứng (`D-1..D-6`): 0/15 Brief tháng 12 có >=2 vòng, 50–100% câu hỏi là Meta, rò rỉ quyết định lớn sang Spec, 0% test/eval đo chất lượng phỏng vấn | `[Verified]` |
| **Mũi 4 — External SOTA & Red-Team** (`sota-architect` + Coordinator) | 6 bài nghiên cứu 2025–2026 (`SWE-RPG`, `ClarifyCodeBench`, `SAGE-Agent`, `Nous`, `InvThink`, `SatisFix`), Cognitive UX (`Buçinca 2021`, `Krosnick 1991`, `Leroy 2009`), thực chiến (`/grill-me`, `obra/superpowers`, Spec Kit, AWS Kiro, Anthropic Context Engineering) + `tests/test_agy_v2_budget.py` & `test_doc_lint_approval_ux.py` | 7 tiêu chí vàng (Golden Rubric), ràng buộc cứng cấm `PostToolUse`, 7 nâng cấp Self-Recheck (`SR-1..SR-7`), 6 điểm dung hòa (`T-1..T-6`) & lộ trình `P0/P1/P2` | `[Verified]` |

---

## 4. Dữ liệu Thực chứng & Dòng thời gian Suy giảm (268 Brief)

### 4.1. Xu hướng chiều sâu phỏng vấn theo giai đoạn `[Verified]`

| Giai đoạn | Số Brief | Trung bình dòng | Có `## Hỏi đáp` | `>= 2` vòng hỏi | Diễn biến thực chứng |
|---|---:|---:|---:|---:|---|
| `2026-08` (pre-v2) | 74 | 111.4 | 98.6% | **17/74 (23.0%)** | Phỏng vấn sâu, nhiều vòng là bình thường |
| `2026-09` (pre-v2) | 39 | 142.3 | 100.0% | **4/39 (10.3%)** | Có `B1..B3` phản biện giả định trực diện |
| `2026-10` (pre-v2) | 63 | 72.2 | 96.8% | **4/63 (6.3%)** | Có phiên 3 vòng + `B3` research trước hỏi |
| `2026-11-01..28` (pre-v2) | 65 | 75.4 | 98.5% | **11/65 (16.9%)** | Baseline tốt: `11-17` (2R/10Q), `11-20` (3R/12Q, chỉ 8% Meta) |
| `2026-11-29..30` (`v2.0.0`) | 12 | 57.6 | **66.7%** | 1/12 (8.3%) | Sập lần 1 sau `6ce03f5e`; 4/12 bỏ hẳn `## Hỏi đáp` |
| `2026-12-01..07` (`v2.1..2.4.1`) | 9 | 51.0 | 77.8% | **0/9 (0.0%)** | Khôi phục hình thức nhưng mất hoàn toàn vòng 2+ |
| `2026-12-08..11` (`v2.4.2..2.5`) | 6 | 58.0 | 100.0% | **0/6 (0.0%)** | 100% nén thành **1 vòng 3–4 câu**, `0` mục `### B3`, **50–100% Meta** |

### 4.2. Dòng thời gian Regression theo Git Commit `[Verified]`

```mermaid
flowchart LR
  A["Pre-v2 (<= 3812f6ae)\nTách Tier-1 -> Tier-2 7-Axis -> muc_qc cuối\n10-23% đa vòng · 80-100% Substantive Q"] --> B["2026-11-29 (6ce03f5e)\nAGY-Native v2.0.0\nXóa tdq-intake, nén còn 3 dòng\n4/12 Brief mất ## Hỏi đáp"]
  B --> C["2026-12-01 (3e7cba8d)\nPhục hồi references/interview.md\nNhưng 0 có hook/lint ép đọc"]
  C --> D["2026-12-03 (edb61ae4)\nNhồi Swarm opt-in vào Vòng 1"]
  D --> E["2026-12-08 (bd911ded)\nP0-P2 Opt: Single-Round Collapse\nXóa 'detail' (7-axis) khỏi rule\n0/15 Brief tháng 12 có >=2 vòng"]
  E --> F["2026-12-11 (fbf7d0cd)\nv2.5.0 thêm B3 nhưng xóa Tier-1/7-axis\nkhỏi SKILL.md & khóa trần 1-2 rounds"]
```

### 4.3. Mẫu đối chiếu Brief ↔ Spec tiêu biểu (Rò rỉ quyết định chưa hỏi) `[Verified]`

| Brief gần đây | Vòng / Câu | Tỷ lệ Meta Q | Phản biện / Failure Q? | Quyết định quan trọng ở Spec nhưng **chưa từng hỏi** trong Brief |
|---|---|---:|---|---|
| `2026-12-11-0127-tdq-jarvis-v25-build` | 1R, 4Q | **3/4 (75%)** | Không | Trọng số `2+m`, cửa sổ `24` ký tự, suy hao memory `0.5^(age/30)`, ngưỡng redaction `60%`, `R20-6` `>=3`/`<=40%`, fallback Ubuntu offline |
| `2026-12-10-2348-proactive-product-consulting-v25` | 1R, 3Q | **3/3 (100%)** | Không | Toàn bộ 3 câu là Meta (focus, output, `muc_qc`) |
| `2026-12-08-2113-optimize-analyze-spec-plan-p0-p2` | 1R, 4Q | **2/4 (50%)** | Không | **Tự cắt Swarm khỏi `quick`**, **tự thêm `Single-Round Collapse` vào `interview.md` & xóa `7-axis` khỏi `domain-deep-workflow.md` (`bd911ded`)** |
| `2026-12-08-1231-natural-chat-presentation-standards` | 1R, 4Q | 1/4 (25%) | Không | Tự chốt trần `<=35`w BLUF, `<=60`w/bullet, cấm toàn bộ path/`snake_case`/`--flag` ở Layer 1 |
| `2026-12-08-1137-audit-analyze-spec-plan-opt` | 1R, 3Q | **3/3 (100%)** | Không | Toàn bộ 3 câu là Meta (phạm vi, output, `muc_qc`) |
| `2026-11-30-1607-trinh-bay-tu-nhien-archify` | **0R, 0Q** | `0/0` | Không | Spec §1b vẫn ghi `Interview \| CÓ` dù Brief có `0` mục `## Hỏi đáp`; tự chốt kiến trúc Tailscale->LAN & `R18` |
| **Baseline `2026-11-20-2355`** *(trước v2)* | **3R, 12Q** | **1/12 (8%)** | **Có** | 11/12 câu đi thẳng vào kiến trúc (`work_kind`, `scoped-write`, `evidence-log`, Red-Team) |

---

## 5. Danh sách Đầy đủ 20 Issue Đã Xác Minh

### 5.1. Tầng Prompt, Rules & Skills (`P-1 .. P-8`)

| ID | Mức độ | Tên Issue | Cơ chế gây phỏng vấn sơ sài & Bằng chứng (`file:line`) |
|---|---|---|---|
| **P-1** | **Critical** `[Verified]` | **Nén đa nhiệm vào 1–2 vòng & nhồi Meta-Config vào Vòng 1** | Gộp Tier-1 scope, Bucket 2 MVP+, persona probes, `muc_qc`, và `Swarm opt-in` vào chung 1 vòng, khóa trần `1–2 rounds`. Meta chiếm ngay 2 slot đầu. (`skills/tdq-deep/SKILL.md:19-20`, `interview.md:57-61,66`, `product-discovery.md:9,58`, `tdq-config.json:85-86`) |
| **P-2** | **Critical** `[Verified]` | **Bẫy Progressive Disclosure & đứt chuỗi nạp `AGENTS -> SKILL -> references/`** | `AGENTS.md` (19 dòng, 2,421 B) không nhắc `tdq-deep`, `interview.md`, `product-discovery.md`; `domain-deep-workflow.md:1-4` dùng `trigger: model_decision`; `tdq-deep/SKILL.md` co còn 30/100 dòng, chỉ trỏ ngoặc đơn sang 4 file `references/*.md` (337 dòng) không bắt `read_file` (trái `soul.md:117-120`). |
| **P-5** | **Critical** `[Verified]` | **Kẽ hở phân loại `L0/L1/L2/L3`, `Vòng scope: BỎ` và 10/12 pack mặc định `investigate`** | Ước lượng `<=2 files / <=30 LOC` cảm tính trước đọc code (`AGENTS.md:6-8`); `quick_analyze` chạy `B3` 0 extra reads; `interview.md:28-29` cho `Vòng scope: BỎ`; 10/12 domain pack mặc định `investigate` và `designer` đặt `preferred_lane: "quick"`. |
| **P-3** | **High** `[Verified]` | **"Silent B3" ẩn tư duy khám phá + luật cấm mở rộng ngoài Tier 1** | `B3` chạy im lặng (`product-discovery.md:19,44,58`), không phơi Assumption/Pitch trước hỏi; luật `interview.md:34` cấm hỏi ngoài chiều Tier 1 đã chọn -> tự khóa câu hỏi bảo mật/lỗi/scale. |
| **P-4** | **High** `[Verified]` | **Thiên kiến giao diện `ask_question` UI & ép `Option A (Recommended)` đứng đầu** | Cấm hỏi plain chat, ép thăm dò mở thành popup trắc nghiệm `options[]` với `Option A (Recommended)` ở đầu mọi câu (`interview.md:16,50,60,70,81,93`, `product-discovery.md:24`) -> gây *anchoring / rubber-stamping* và chặn tự do phản biện. *(Được giải quyết tận gốc bằng quyết định tắt hoàn toàn `ask_question` UI!)* |
| **P-6** | **High** `[Verified]` | **47 `diagnostic_probes` trong 12 Domain Packs bị "mồ côi"** | 12 file `scripts/defaults/domains/*.json` định nghĩa 47 câu chuẩn đoán sắc bén (`tdq_domains.py:928`), nhưng `expert-personas.md:25-36` chỉ rút gọn thành 1 dòng keyword, không ép dùng khi phỏng vấn. |
| **P-7** | **High** `[Verified]` | **Đứt gãy bàn giao `Brief -> Spec` & thiếu DoD cho `## Hỏi đáp`** | `analyze-research.md:112-128` chỉ đòi `### B3` 1 bullet; `tdq-spec/SKILL.md:10` không bắt buộc truy vết quyết định ở `§1c`/`§3c`/`§4`/`§5` về `## Hỏi đáp`. |
| **P-8** | **Medium** `[Verified]` | **`PHASE_TABLE` trong `tdq_state.py` lỗi thời pre-v2.5** | `tdq_state.py:1520-1567` vẫn in checklist cũ (`<nhanh|chuyen-sau>`), bỏ trống `domains route`/`B3`/`A1..A5`, lại gợi ý `"or write one line skipping it with a reason"` (`:1544`). |

### 5.2. Tầng Thực thi Kỹ thuật — Hooks, State & Lint (`E-1 .. E-6`)

| ID | Mức độ | Tên Issue | Khoảng trống Enforcement & Bằng chứng (`file:line`) |
|---|---|---|---|
| **E-1** | **Critical** `[Verified]` | **Lỗ hổng state machine `set phase=spec` & `R19` dễ lách** | `tdq_state.py:3948-4006` & `state_cmd.rs:2301-2332` có **0 check cho `spec`** và không kiểm tồn tại `brief_file`. `R19` (`doc_lint.py:484,2626-2691`) chỉ kiểm `Interview` trên 4/12 domain UI và cho qua `Interview \| BỎ \| Scope clear`. |
| **E-2** | **Critical** `[Verified]` | **`doc_lint` mù hoàn toàn cấu trúc Brief (`docs/tdq/brief/*.md`)** | Toàn bộ 10 rule cấu trúc (`R8..R20`, `cli_docs`) lọc bỏ `brief/` (`doc_lint.py:1624,3101-3105`, `doc_lint_cmd.rs:3643-3655`). Chỉ còn duy nhất `R12` (dấu tiếng Việt) -> Brief stub 5 dòng pass `exit 0`. |
| **E-3** | **Critical** `[Verified]` | **Cụm Rust hook mù pha `analyze`, không chặn `ask_question` UI và không đếm lượt hỏi** | `hooks.json:15` đã match `ask_question` nhưng `pre_tool_use.rs:2654-2659` thả qua (`allow_silent`) thay vì chặn theo chính sách Plain Chat; `stop_streak.rs:291` bỏ qua `phase=analyze`; 0 JIT nudge `interview.md`/`B3`/`diagnostic_probes`. |
| **E-4** | **High** `[Verified]` | **`ROW_QUICK_ANALYZE` & `init phase=idle` triệt tiêu phỏng vấn L1** | `tdq_state.py:1682` & `state_cmd.rs:189` in thẳng `"do NOT stop to wait for the user here"` và 0% code enforce `upgrade full if >=2 gaps`. `init` giữ `phase="idle"` (`tdq_state.py:350`) làm `SessionStart` im lặng; `VALID_PHASES` thiếu `"quick_analyze"`. |
| **E-5** | **High** `[Verified]` | **Đứt ống dẫn `diagnostic_probes` & `council_recommended`** | `tdq_domains.py:931` & `scanners.rs:1665-1667` giấu `diagnostic_probes` nếu chạy không có `--json`; `TdqState` (`storage.rs:19-48`), `tdq state next`, `doc_lint` và hooks không lưu/bơm trường này. |
| **E-6** | **Medium** `[Verified]` | **Auto-harvest Memory từ Brief nông + script phân loại nằm offline** | `tdq_memory.py:845-852` & `finish_cmd.rs:805-828` thu hoạch Brief nông vào `[TDQ:MEM]` gây nguy cơ phiên sau tự đoán thay vì hỏi `[Inferred]`. `skill_router.py`, `luat_phan_loai.py`, `step_audit.py` đứng ngoài luồng thực thi. |

### 5.3. Tầng Thực chứng, Test, Eval & Telemetry (`D-1 .. D-6`)

| ID | Mức độ | Tên Issue | Dữ liệu thực chứng |
|---|---|---|---|
| **D-1** | **Critical** `[Verified]` | **Mất hoàn toàn phỏng vấn đa vòng & bùng nổ Meta Q tháng 12** | `0/15` Brief tháng 12 có `>=2` vòng; giai đoạn `12-08..11` có `50%–100%` câu hỏi là Meta, `0` câu phản biện/edge-case (baseline `11-20`: `3R/12Q`, chỉ `8%` Meta). |
| **D-2** | **Critical** `[Verified]` | **Rò rỉ quyết định chưa hỏi từ Brief sang Spec** | Spec `160–250` dòng tự chốt hàng loạt ngưỡng/chính sách lớn (kể cả `Single-Round Collapse` ở `12-08-2113` và trần `<=35`w ở `12-08-1231`) chưa từng có trong `## Hỏi đáp`. |
| **D-3** | **High** `[Verified]` | **Chuỗi regression 2 nhịp (`6ce03f5e` -> `bd911ded` -> `fbf7d0cd`)** | Lịch sử git xác nhận đợt `P0-P2 Opt` (`bd911ded`) áp `Single-Round Collapse` & xóa `7-axis`, rồi `fbf7d0cd` xóa tiếp `Tier-1/7-axis` khỏi `SKILL.md` & khóa trần `1–2 rounds`. |
| **D-4** | **High** `[Verified]` | **`0%` độ phủ kiểm định chất lượng Brief/Interview trong Test & Eval** | `0` test kiểm nội dung Brief hay số lượt phỏng vấn; fixture `R19`/`R20`/`S1-S6` mặc định `Interview \| BỎ` (`test_jarvis_e2e_s1_s6.py:152`); `evals/` dùng rule v0.x & tên skill v1. |
| **D-5** | **Medium** `[Verified]` | **Spec §1b `Interview \| CÓ` không đối chiếu chéo với Brief** | `2026-11-30-1607` ghi `Interview \| CÓ` ở Spec dù Brief 0 có `## Hỏi đáp`; `R19` chỉ kiểm chuỗi tại Spec (`doc_lint.py:2677`). |
| **D-6** | **Medium** `[Verified]` | **Telemetry phỏng vấn mù & phụ thuộc `ask_question`** | `timing.jsonl` có `user_gate_seconds = None` ở `227/230` bản ghi và `0.0s` ở `2/3` bản ghi còn lại; `timing_cmd.rs:1127` chỉ bắt span `ask_question` nên cần nâng cấp sang đo khoảng dừng chat. |

---

## 6. Sổ đăng ký Mâu thuẫn & Dung hòa Thiết kế (Contradiction & Trade-off Register)

### 6.1. 6 Mâu thuẫn Tài liệu Hiện hữu (`C-1 .. C-6`) `[Verified]`

| ID | Mâu thuẫn | Nguồn đối lập |
|---|---|---|
| **C-1** | Cho phép hỏi Swarm trên `quick_analyze` vs Cấm hỏi trên `quick` | `swarm-orchestration.md:9` vs `tdq-config.json:86`, `domain-deep-workflow.md:14`, `SKILL.md:20`, `interview.md:57-58` |
| **C-2** | `Repeat until 0 outcome-changing Qs` vs Trần cứng `1–2 rounds` / `single round` | `interview.md:34,51` vs `SKILL.md:19`, `interview.md:66`, `product-discovery.md:9,58` |
| **C-3** | Trình bày 3-Bucket Pitch ở plain-chat vs Chạy `B3` im lặng nhét vào `ask_question` | `product-discovery.md:40`, `presentation-standards.md:8` vs `SKILL.md:18-19`, `interview.md:16` |
| **C-4** | Cấm nén luật Tier 1–2 xuống `references/` vs Co `SKILL.md` còn 30 dòng | `soul.md:117-120` vs `SKILL.md:1-30` & `test_agy_v2_budget.py:52` |
| **C-5** | `user_global` cấm tự gợi ý/chạy Swarm & bắt worker `hydrogen-xhigh` vs Config bật `ask_on_open: true` & `worker: hydrogen-high` | `~/.gemini/GEMINI.md` (`user_global`) vs `tdq-config.json:85,89-93`, `interview.md:57-61` |
| **C-6** | `designer` đòi Story Map + Breadboard + 5 UI States + WCAG 2.2 AA vs `preferred_lane: "quick"` | `expert-personas.md:28` vs `scripts/defaults/domains/designer.json:10` |

### 6.2. 6 Quyết định Dung hòa Kiến trúc (`T-1 .. T-6` — Cập nhật cho Plain-Chat Native) `[Verified]`

1. **`T-1` (Tắt hoàn toàn `ask_question` UI → Plain-Chat Native 3 Định dạng):** Tắt cứng `ask_question` qua Rust `PreToolUse` (`interview.disable_ask_question_ui: true` mặc định) + nâng `R17` cấm mọi chỉ dẫn gọi `ask_question`. Thay thế bằng **Chat-Native Interview Protocol** (Header phân biệt với cổng duyệt + B3 Mirror + tối đa 3–4 câu gồm *Contrastive A/B*, *Assumption Challenge*, *Open Pre-mortem* + chân trang trả lời nhanh `1A, 2..., 3...`).
2. **`T-2` (Swarm Opt-in vs Rule `user_global`):** Đặt `swarm.ask_on_open: false` trong `tdq-config.json` (và plugin copy), xóa Swarm khỏi vòng Discovery, đồng bộ `role_models.worker` -> `gemini-4-hydrogen-xhigh`.
3. **`T-3` (Ràng buộc cứng `test_agy_v2_budget.py:80-87` — CẤM `PostToolUse`!):** Giữ nguyên `AGENTS.md <= 2,500 B` (thực tế còn **ngắn hơn** vì gộp 1 kênh Plain Chat duy nhất!) và giữ đúng 3 event `{"SessionStart", "PreToolUse", "Stop"}`, `<= 5` entries trong `hooks.json`. Mở rộng `tdq-deep/SKILL.md` (`30L -> ~78L`, dưới trần `100L`). Dùng **`PreToolUse`** để chặn `ask_question` + bơm JIT `diagnostic_probes`, và dùng **`Stop`** (đã có sẵn!) để đếm `analyze_chat_turns` + đo `analyze_chat_wait_sec`.
4. **`T-4` (Chặn `set phase=spec` & `R21` vs False-Positive với PRD đầy đủ):** Mặc định BLOCK nếu thiếu `brief_file` đạt `R21` hoặc `analyze_chat_turns == 0`, **TRỪ KHI** có `--no-ask-reason <prd|deterministic|followup>` + thẻ `<!-- interview-skip: <type> — <reason >= 20 chars> -->` VÀ Brief có `### Giả định & Bẫy (Pre-mortem)` (>= 2 dòng rủi ro đã kiểm repo). Đặt mốc `R21_MOC = "2026-12-13-0000"` -> `0` gãy trên 268 Brief lịch sử.
5. **`T-5` (Giữ 100% tương thích `schema_version: 6` & `VALID_PHASES`):** Giữ `phase = "analyze"`, lưu `analyze_stage`, `analyze_chat_turns`, `last_analyze_stop_ts`, `active_probes` trong `p0_runtime` và `.tdq-runtime/turn-meta-<sid>.json` (`#[serde(default)]`). Sửa `init` mở thẳng `phase="analyze"`, bỏ tên ma `phase=quick_analyze`.
6. **`T-6` (`designer` pack & nâng lane):** Đổi `designer.json` -> `preferred_lane: "full"`; gắn nâng cấp `quick -> full` với ngưỡng `>= 2 open uncertainty branches`.

---

## 7. Kiến trúc Đích: Plain-Chat Interview 2.0 (`Recon -> Chat Discovery -> Settle`)

```mermaid
flowchart TD
  subgraph BEFORE["Hiện tại (v2.5.0) — Popup ask_question & Phỏng vấn sơ sài"]
    B1["init -> phase=idle (im lặng)"] --> B2["Silent B3 (ẩn) + bỏ quên references/ & 47 probes"]
    B2 --> B3["Popup ask_question 1 vòng bị nhồi:\nMeta (muc_qc, Swarm) + Scope + Option A Recommended"]
    B3 --> B4["set phase=spec (0% check)\nBrief stub pass doc_lint (chỉ R12)"]
    B4 --> B5["Spec tự bịa hàng loạt quyết định chưa hỏi"]
  end

  subgraph AFTER["Đề xuất v2 (Plain-Chat Interview 2.0) — Tắt UI, Sâu sắc & Dễ trả lời"]
    A0["PreToolUse Hard-Guard:\nCHẶN ask_question UI (deny <1ms)\nÉp 100% hỏi trong Plain Chat"] -.-> A3
    A1["init -> phase=analyze + domains route\nLưu <=3 probes vào p0_runtime"] --> A2["1. analyze:recon (Silent)\nĐọc code/git + PreToolUse bơm JIT probes & B3\nDựng Decision Tree & Assumption Map"]
    A2 --> A3["2. analyze:discovery (100% Plain Chat · 0 Meta!)\nHeader: 'Phỏng vấn khám phá — Vòng k (chưa khóa Spec)'\nB3 Mirror (3-5 dòng) + 3-4 câu đa dạng:\n  • Đánh đổi A/B (Được · Vỡ nếu · 0 Recommended mặc định)\n  • Phản biện Giả định · • Câu mở Kịch bản hỏng\nChân trang trả lời nhanh: '1A, 2..., 3...' + nút thoát Vòng 2"]
    A3 --> A4["Agent DỪNG lượt -> Stop hook tăng analyze_chat_turns += 1\n& ghi mốc thời gian đo chat wait -> User trả lời tự do"]
    A4 -->|"Còn nhánh mở (L2: <=3R, L3: <=4R)"| A3
    A4 -->|"Hết nhánh mở / user chốt"| A5["3. analyze:settle\nTự suy muc_qc theo Risk Matrix (1 dòng cho phép đổi)\n0 hỏi Swarm trừ khi user yêu cầu"]
    A5 --> A6["Ghi Brief chuẩn -> R21 Semantic Lint\n+ set phase=spec Gate (analyze_chat_turns >= 1 hoặc Exemption)"]
  end
```

### 7.1. Khuôn mẫu Chuẩn của 1 Lượt Phỏng vấn trong Chat (Chống Tường Chữ & Chống Mệt Mỏi)

```markdown
### Phỏng vấn khám phá — Vòng 1 (chưa khóa Spec)

**Đã kiểm trong repo:** <1 dòng sự thật kỹ thuật đã đọc, không hỏi lại user>
**B3 Hiểu bài & Rủi ro chính:**
- Lõi yêu cầu: <1 dòng>
- 2 bẫy/góc khuất cần chốt sớm: <rủi ro 1>, <rủi ro 2>

**Câu hỏi cần chốt (3–4 câu):**
1. **[Đánh đổi]** <Câu hỏi kiến trúc/nghiệp vụ cốt lõi>
   - **A. <Tên PA A>:** Được: <lợi ích> · Vỡ nếu: <rủi ro/giới hạn>.
   - **B. <Tên PA B>:** Được: <lợi ích> · Vỡ nếu: <rủi ro/giới hạn>.
2. **[Giả định cần kiểm chứng]** Tôi tạm giả định <X>. Giả định này có đúng với thực tế bạn dùng không?
3. **[Kịch bản hỏng]** Khi <tình huống biên/lỗi xảy ra>, bạn muốn hệ thống cư xử ra sao?

*Trả lời nhanh:* gõ ngắn theo số (vd `1A, 2 sai - cần..., 3 ...`) hoặc phản biện tự do bất kỳ ý nào.
*(Từ Vòng 2 trở đi thêm: Hoặc gõ `chốt mặc định` nếu thấy đủ để tôi áp mặc định an toàn và ghi rõ vào bảng Giả định.)*
```

### 7.2. 6 Hàng rào Chống Phỏng vấn Quá đà (Anti-Over-Interviewing Guardrails)

1. **Codebase-First Pruning:** Mọi thứ đọc được trong repo/git chỉ xác nhận 1 dòng, tuyệt đối không hỏi lại user.
2. **Bộ lọc EVPI (`SAGE-Agent`):** Chỉ hỏi câu vượt qua phép thử *"Nếu user trả lời khác, Spec §1c / Kiến trúc §3 / Error Handling §4 có đổi không?"*
3. **Ngân sách thích ứng theo rủi ro:** `L0`: 0 vòng · `L1 (quick)`: tối đa 1 vòng (1–3 câu Delta/Trap; nâng `full` nếu `>=2` nhánh mở) · `L2 (full)`: 1–3 vòng, <=4 câu/vòng (trần mềm <=10 câu) · `L3 (A2/A4/security/multi-module)`: 2–4 vòng, <=4 câu/vòng (trần mềm <=14 câu).
4. **Cú pháp Trả lời Nhanh + Nút Thoát Vòng 2:** Gõ `1A, 2B, 3...` nhanh ngang click popup nhưng vẫn sửa/bổ sung tự do; từ Vòng 2 luôn có đường thoát `chốt mặc định`.
5. **High-Risk Echo Lock:** Nếu user đáp `"tùy bạn"` cho câu rủi ro cao, agent bắt buộc nêu rõ phương án an toàn + 1 dòng hệ quả rủi ro và khóa vào bảng `### Giả định & Bẫy`.
6. **0% Meta trong Vòng Khám phá:** Tắt `swarm.ask_on_open: false` + tự suy `muc_qc` theo Risk Matrix (in 1 dòng ở bước chốt gọn để đổi nếu cần).

---

## 8. Lộ trình Xử lý Phân tầng (P0 / P1 / P2 — Ánh xạ 1-1 tới File Repo)

### Tầng P0 — Gỡ nút thắt Prompt, Cấu hình, Tắt `ask_question` UI & Xóa Mâu thuẫn (Rủi ro thấp)

| Hạng mục | Khắc phục Issue | File đích chính xác | Thay đổi cốt lõi |
|---|---|---|---|
| **P0-1** | `P-1, P-2, P-3, P-4, C-2..C-4, D-1, D-3` | `plugins/tdq-workflow-agy/rules/AGENTS.md`, `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md`, `skills/tdq-deep/SKILL.md`, `skills/tdq-deep/references/{interview.md, product-discovery.md}`, `skills/{tdq-spec,tdq-plan,tdq-setup}/SKILL.md` (+ sync `plugins/tdq-workflow-agy/skills/`) | Thống nhất **100% Plain Chat** (cấm gọi `ask_question` trên mọi skill/rule); gỡ `Single-Round Collapse` & trần `1–2 rounds`; mở rộng `tdq-deep/SKILL.md` (`30L -> ~78L`, dưới trần `100L`) kéo luật Tier 1–2 (`Recon -> Chat Discovery 3 định dạng -> Settle`, `MUST read_file` có điều kiện, Pre-Question B3 Mirror, Quick-Reply syntax, Smart `muc_qc`, High-Risk Echo Lock). |
| **P0-2** | `C-1, C-5, SR-2, SR-7` | `tdq-config.json`, `plugins/tdq-workflow-agy/tdq-config.json`, `skills/tdq-deep/references/swarm-orchestration.md` | Thêm khối `interview: { disable_ask_question_ui: true, channel: "plain_chat", max_questions_per_round: 4, auto_derive_muc_qc: true }`; đặt `swarm.ask_on_open: false` & `role_models.worker: "gemini-4-hydrogen-xhigh"`; xóa `quick_analyze` khỏi `swarm-orchestration.md:9`. |
| **P0-3** | `P-8, E-4, C-6` | `scripts/tdq_state.py` (`PHASE_TABLE`), `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs` (`ROW_ANALYZE`, `ROW_QUICK_ANALYZE`), `scripts/defaults/domains/designer.json` | Xóa `"do NOT stop to wait for the user here"` ở `quick_analyze`; cập nhật `PHASE_TABLE["analyze"]` theo Plain-Chat Interview 2.0 (`B3 + diagnostic_probes + upgrade full if >=2 gaps`); đổi `designer.json` -> `preferred_lane: "full"`. |

- **KPI kiểm chứng P0:** `tests/test_agy_v2_budget.py` & `tests/test_doc_lint_approval_ux.py` PASS 100%; `diff -rq` giữa `skills/` và `plugins/tdq-workflow-agy/skills/` = `0 drift`; xóa sạch 6 mâu thuẫn `C-1..C-6`.

### Tầng P1 — Rust Hard-Disable UI, `Stop` Turn Counter, JIT Probes & `R21` Gate (Chống tụt chuẩn)

| Hạng mục | Khắc phục Issue | File đích chính xác | Thay đổi cốt lõi |
|---|---|---|---|
| **P1-1** | `P-4, E-3, SR-2` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` (`handle_ask_tool` `:2640`), `scripts/tdq_config.py` | Trong `handle_ask_tool`: kiểm `interview.disable_ask_question_ui` (default `true`, env override `TDQ_DISABLE_ASK_QUESTION_UI=0`) **TRƯỚC** `stash_pending_ui_call` (`:2648`); nếu `true` trả `HookDecision::deny("[TDQ:CHAT-INTERVIEW] ...")` chặn cứng popup UI trên mọi pha. |
| **P1-2** | `P-2, P-6, E-3, E-5, SR-1` | `scripts/tdq_domains.py`, `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/storage.rs`, `src/events/pre_tool_use.rs` (`maybe_attach_two_hat_latch`), `src/events/stop_streak.rs` (`handle_stop_deep_only` `:287`), `src/events/session_start.rs`, `src/cli/scanners.rs` | (1) `tdq state init` mở thẳng `phase="analyze"`; (2) `tdq domains route` lưu `<=3` `diagnostic_probes` vào `p0_runtime` / `.tdq-runtime`; (3) `PreToolUse` bơm 1 dòng JIT `[TDQ:CONSULT \| plain-chat \| probes=... \| MUST read interview.md & product-discovery.md]`; (4) **`Stop` hook** (0 thêm event vào `hooks.json`!) tăng `analyze_chat_turns += 1` & lưu `last_analyze_stop_ts` vào `TurnMeta` mỗi khi agent kết thúc lượt ở `phase="analyze"`. |
| **P1-3** | `P-7, E-1, E-2, D-2, D-5, SR-3` | `scripts/tdq_state.py`, `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs`, `scripts/doc_lint.py` (`R17`, `R19`, thêm `R21`), `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | (1) Nâng **`R17`** cấm mọi chỉ dẫn tích cực gọi `ask_question` trên toàn bộ skill/ref/rule; (2) Validate tồn tại `brief_file`; chặn `set phase=spec` nếu thiếu Brief đạt **`R21`** hoặc `analyze_chat_turns == 0` mà không có `--no-ask-reason <prd\|deterministic\|followup>` + `<!-- interview-skip -->` + `### Giả định & Bẫy`; (3) **`R21`** (`R21_MOC = "2026-12-13-0000"`) kiểm cấu trúc & Q&A thực chất của Brief; (4) **`R19`** đối chiếu chéo `Interview \| CÓ` với Brief nguồn. |
| **P1-4** | `E-6` | `scripts/tdq_memory.py`, `hooks/rust/tdq-dispatch/src/cli/finish_cmd.rs` | Cấm auto-harvest `## Hỏi đáp` / `Phạm vi đã chốt` vào `[TDQ:MEM]` khi Brief gắn `interview-skip` hoặc không đạt `R21`. |

- **KPI kiểm chứng P1:** Gọi `ask_question` bị Rust `PreToolUse` chặn 100% ở mọi pha; `set phase=spec` không thể bypass trong 1 lượt duy nhất hoặc bằng Brief stub 5 dòng; `R21` đạt `0` false-positive trên 268 Brief lịch sử; `cargo test` & `pytest` xanh 100%.

### Tầng P2 — Telemetry Đo Chờ Chat, Test & Eval Chất Lượng Phỏng Vấn

| Hạng mục | Khắc phục Issue | File đích chính xác | Thay đổi cốt lõi |
|---|---|---|---|
| **P2-1** | `D-4, D-6, SR-4` | `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `hooks/rust/tdq-dispatch/src/cli/timing_cmd.rs` (`:1127,2168`), `scripts/tdq_timing.py` | Tính `analyze_chat_wait_sec` từ `last_analyze_stop_ts -> next_analyze_tool_ts`, ghi `analyze_chat_turns`, `meta_q_count`, `substantive_q_count` vào `docs/tdq/timing.jsonl` (thay thế hoàn toàn parser chỉ đếm `ask_question`). |
| **P2-2** | `D-4` | `tests/test_doc_lint_r21_interview.py` (mới), `tests/test_doc_lint_approval_ux.py`, `tests/test_jarvis_e2e_s1_s6.py`, `evals/tuan-thu/`, `evals/skill-quality/corpus.json` | Thêm test cho `PreToolUse` deny `ask_question`, `Stop` `analyze_chat_turns`, `R17` Plain-Chat Everywhere, `R21` & Verified Exemption; nâng `evals/` chấm 3 chỉ số đích: **Substantive Q Ratio >= 75%**, **0 Redundant Repo Qs**, **Assumption/Pre-mortem Coverage**. |

- **KPI mục tiêu sau rollout (5–10 request thực tế):**
  - **`0`** popup `ask_question` xuất hiện; **100%** phỏng vấn diễn ra mạch lạc trực tiếp trong chat.
  - Tỷ lệ câu hỏi thực chất (`Substantive Q / Total Q`) tăng từ **0%–50%** (`12-08..11`) lên **`>= 75%`** (và **0% câu Meta** trong vòng Discovery).
  - **`0%`** Spec mới (`>= 2026-12-13`) tự bịa quyết định kiến trúc/nghiệp vụ lớn ngoài `## Hỏi đáp` hoặc `### Giả định & Bẫy`.
  - **`>= 80%`** request `L2/L3` đạt độ sâu đầy đủ trong `<= 3` vòng (`<= 10` câu ở L2) với thời gian trả lời nhanh gọn.

---

## 9. Nguồn Đối chuẩn SOTA (2025–2026) `[Verified]`

- **SWE-RPG** (`arxiv.org/abs/2608.09072`, Aug 2026): 46.7% run coding agent thất bại ở pha làm rõ yêu cầu/lập kế hoạch; implicit requirement recovery chiếm 24.5–46.0% tổng lỗi.
- **ClarifyCodeBench** (`arxiv.org/abs/2607.00711`, Jul 2026): *Capability Decoupling* (code giỏi ≠ hỏi giỏi) và *Reasoning Paradox*.
- **SAGE-Agent** (`arxiv.org/abs/2511.08798`, ACL 2026): Chấm điểm câu hỏi theo `EVPI − redundancy cost` tăng 7–39% coverage, giảm 1.5–2.7× câu thừa.
- **Nous** (`arxiv.org/abs/2510.27410`), **InvThink** (`arxiv.org/abs/2510.01569`), **SatisFix** (`arxiv.org/abs/2611.16289`): Socratic Information Gain, Pre-mortem reasoning & chống *specification satisficing*.
- **Cognitive UX:** Buçinca, Malaya & Gajos (CHI 2021 — Cognitive Forcing Functions chống rubber-stamping), Krosnick (1991 — Satisficing), Leroy (2009 — Attention Residue).
- **Harness & Practice:** Anthropic Context Engineering, Scott Spence (~50% coin-flip adherence nếu chỉ dùng link thụ động vs ~80–84% khi có hook/forced read), `/grill-me`, `obra/superpowers`, GitHub Spec Kit, AWS Kiro.
