# W5 Red-Team Critic & Integrator — Kiểm toán Chéo, Phản biện & Thiết kế Hoàn chỉnh TDQ-Workflow v2.5

> Ngày: 2026-12-10 · Request: `2026-12-10-2348-proactive-product-consulting-v25` · Vai trò: `w5-redteam-critic`  
> Phạm vi: Đọc-chỉ trên mã nguồn; kiểm chứng chéo toàn bộ báo cáo của `w1-product-methodology`, `w2-codebase-token-audit`, `w3-rust-gates`, `w4-consulting-ux` và đối chiếu trực tiếp với tệp nguồn, test và lệnh CLI/Rust thực tế.

---

## Tóm tắt Điều hành (BLUF)

1. **Giả thuyết gốc trong Brief đã được hiệu chỉnh theo sự thật mã nguồn:** Trong AGY-Native v2.4.2 (`plugins/tdq-workflow-agy/hooks.json:7`), `SessionStart` chạy với `--silent-on-idle` (`session_start.rs:387-431`) — trả `{}` khi `idle` và đúng 1 dòng `[TDQ:NEXT]` khi active, **không** tiêm `[TDQ:GON]`. Nguyên nhân thực sự khiến agent thụ động là: (a) `AGENTS.md` (`2,484 / 2,500 B`, chỉ còn **16 B**) dồn 100% cho làn kỹ thuật và Clean Code; (b) `interview.md:50` (`Karpathy Push-back`) chỉ đẩy lùi theo 1 chiều ít code; (c) đường fallback non-silent `session_start.rs:359-384` vẫn tiêm `[TDQ:GON]` vào `analyze`/`spec` và làm **nhiễm độc** `already_reminded` khiến pha `implement` bị mất thang 7 bậc.
2. **Kiến trúc tổng hợp `w1..w4` giải quyết triệt để cả CRUD lẫn Non-CRUD nhưng còn 6 lỗi/mâu thuẫn nội bộ mà Red-Team vừa bắt được:**
   - *(1)* `w1` đề xuất `product-discovery.md` `~10.5–12.5 KB` theo trần `< 24 KB`, bỏ qua trần **`R13 <= 3,500` tokens** (`~3,870` tokens -> **gãy build**); đồng thời `w1`/`w4` yêu cầu `L1` Express kiểm tra Archetype nhưng `w2` lại cho `L1` bỏ qua `product-discovery.md`.
   - *(2)* `w3` đề xuất gắn `injectSteps` chung với `overwrite` (RTK rewrite) trong `PreToolUse`, nhưng `protocol.rs:314-357` (`to_claude_json`) `return` sớm khi có `inject_steps` làm rơi mất `overwrite`; và `w3` đề xuất thêm marker vào `soul.md` dù `soul.md:10` cấm sửa khi chưa có user duyệt.
   - *(3)* `w3` chỉ đặt `R20-3(c)` chặn dòng `N/A` mâu thuẫn keyword — **bị lách dễ dàng** nếu spec S2/S3 *quên hẳn* không viết dòng `Webhook Idempotency` hay `Watchdog/E-Stop` trong `§1c`! Cần bổ sung **`R20-6`** khóa độ phủ chiều bắt buộc theo Archetype.
   - *(4)* Chưa worker nào chỉ ra nguy cơ nhầm lẫn giữa **`state.json["domain_id"]`** (`scripts/defaults/domains/*.json`, khóa P1 `escalate_on_code_edit` tại `pre_tool_use.rs:847`) với **`Spec §1c Archetype`** (`stateful-crudl`..`internal-refactor`), và lệch chuẩn tên ID (`MVP-1` ở `w1` vs `M1` ở `w3`).
   - *(5)* `w4` đề xuất gọi `tdq-reviewer` Pre-Spec UX Audit khi `>= 2` `MVP Added` — sẽ kích hoạt subagent cho hầu hết mọi feature `L2`, làm phình lại độ trễ ASP (`28.4 phút` trung vị đã đo từ `timing.jsonl`); và `w4` tính nhầm tổng Always-On là `3,676 B` (số đo thực là **`3,559 B`**).
   - *(6)* `w4` cho phép `tdq state set lane=full` khi nâng cấp từ `quick`, nhưng `state_cmd.rs:1813` / `tdq_state.py:3882` chưa dọn `plan_file` `# QUICK` cũ và chưa chặn hạ `full -> quick` khi `downgrade_locked=true`.
3. **Bản thiết kế TDQ-Workflow v2.5 hợp nhất** sửa toàn bộ 6 lỗ hổng trên, vượt qua cả 4 kịch bản Stress-Test **`S1`–`S4`** (Media, Stripe Billing, Robot `Tron2` Real-Time, Fast-Path 15 dòng `0ms` overhead), giữ nguyên 6 bề mặt LF + 12 bẫy `build_agy_plugin.py`, và đi kèm lộ trình triển khai **P0 → P1 → P2**.

---

## Phần 1 — Kiểm chứng Chéo `file:line`, Số đo & Tính tương thích (`w1..w4` Audit)

Mọi số liệu dưới đây đã được `w5-redteam-critic` chạy kiểm chứng lại trực tiếp trên repo `TDQ-Workflow-Antigravity`:

| Chủ đề & Claim từ `w1..w4` | Nguồn thực tế đã kiểm | Kết quả kiểm chứng | Lỗi / Điều chỉnh Red-Team |
|---|---|---|---|
| **Always-On Budget:** `w2` (`3,559 B`), `w4` (`3,676 B`), `AGENTS.md` (`2,484 / 2,500 B`) | `plugins/tdq-workflow-agy/rules/AGENTS.md`, `tests/test_agy_v2_budget.py:47-68`, `test_core_behavior_recovery.py:147-176` | **Đo thực tế:** `AGENTS.md = 2,484 B` (dư **16 B**), 5 skill desc = `655 B`, 4 agent desc = `420 B` -> **Tổng = `3,559 / 5,000 B`** (`w2` đúng 100%, `w4` sai `+117 B`). | Không ảnh hưởng pass/fail (`<= 5,000 B`), nhưng mọi tính toán headroom phải lấy chuẩn **`3,559 B`**. |
| **Bản nháp `AGENTS.md` v2.5 của `w4`:** `2,477 B`, 0 `"swarm"`, đủ 14 chuỗi test, pass `R17` & `i18n_check` | Chạy `doc_lint.py` (`rule_r1..r6, rule_r17`) & `i18n_check.py` trên bản nháp `w4-consulting-ux.md:32-52` | **PASS:** `2,477 B`, `0` CRLF, `"swarm"` = `False`, `14/14` chuỗi test có mặt, `doc_lint R1..R6,R17 = []`, `i18n = []`. | **Sửa ngữ nghĩa trigger (`w4:41`):** Cần đổi `"feature idea/design/dev plan"` thành `"request to build, plan, or design a feature/product"` để câu hỏi Q&A thuần túy (*"giải thích cơ chế webhook?"*) không kích nhầm 3-Bucket Pitch. |
| **Trần Token `R13` vs `< 24 KB`:** `w2` (`31,415 tok / 12 file`), `w1` (`product-discovery.md ~10.5–12.5 KB`) | `docs/tdq/token-budget.json`, `scripts/token_budget.py:48`, `doc_lint_cmd.rs:18`, `tools/build_agy_plugin.py:463` | **Xác nhận:** 12 file = `31,415` tokens (`analyze-research=2,916`, `interview=2,615`, `spec-template=2,995`, `presentation-standards=3,196`, `qc=1,971`, `archify-ba=1,614`). Trên macOS hiện tại **thiếu cả** `anthropic_tokenizer`, `tiktoken`, `anthropic`. | **Lỗi nghiêm trọng của `w1`:** `12.5 KB` tiếng Anh có thể đạt `~3,870 tok > 3,500 tok` (`R13` FAIL). Phải khóa `product-discovery.md <= 2,800 tok` (`~8.5–9.5 KB`), và nhúng bảng L1 3 dòng vào `analyze-research.md §5` (`~180 tok -> ~3,096 tok`) để L1 không phải đọc file mới. |
| **Hooks & `SessionStart`:** `w3` vs `w1` (`hooks.json`, `session_start.rs`, `pre_tool_use.rs`, `protocol.rs`) | `plugins/tdq-workflow-agy/hooks.json:4-51`, `session_start.rs:337-431`, `user_prompt_submit.rs:68-78`, `protocol.rs:314-357`, `cargo test session_start` (`5 passed`) | **`w3` đúng:** `hooks.json` chỉ nối 3 event (`SessionStart --silent-on-idle`, `PreToolUse`, `Stop --deep-only`); `--silent-on-idle` trả `{}` khi idle và 1 dòng `[TDQ:NEXT]` khi active; non-silent tiêm `TDQ:GON` sai pha (`:368`) và làm bẩn `already_reminded`. | **2 điểm `w3` thiếu:** (a) `PreToolUse` không bắt `read_file`/`grep_search`/`search_web`, nên chỉ dựa vào `PreToolUse` sẽ trễ vài turn sau `set phase=analyze` -> phải kết hợp **stdout echo ngay trong `state_cmd.rs`/`tdq_state.py`** + `PreToolUse` latch; (b) `protocol.rs:314-357` (`to_claude_json`) return sớm nếu có `inject_steps`, làm rớt `overwrite` -> `PreToolUse` **phải bỏ qua** inject nếu `decision.overwrite.is_some()`. |
| **12 Bẫy Build (`w2` T1..T12) & `skills_and_agents.py`:** | `tools/build_agy_plugin.py`, `tools/patches/{agy_manifests,cli_fixes_a,cli_fixes_b,common_utils,skills_and_agents}.py`, `scripts/skill_inventory.py:13`, `portable_src/skills/` | **Xác nhận:** `skill_inventory.py:13` có `from __future__` (gãy nếu chạy `ensure_utf8_import`), `tdq_codex_mcp.py` vắng mặt, `portable_src/skills/tdq-checkportable` tồn tại, `skills_and_agents.py:86-96` đổi `` `Read` ``->`` `read_file` `` / `` `Write` ``->`` `write_file` ``, `agy_manifests.py:146-263` ghi đè `rules/*.md`. | **Cấm đặt** `` `Read` ``/`` `Write` ``/`` `Edit` ``/`` `Grep` ``/`` `Task` `` trong backtick ở mọi file `skills/**/*.md` mới (hoặc dọn T5 trong `skills_and_agents.py` trước). |
| **Telemetry `timing.jsonl` & `R17` trên `w4`:** | `docs/tdq/timing.jsonl` (`228` dòng), `scripts/doc_lint.py:1474-1559`, `archify_registry.py:698`, `archify_portal.py:485-564,832-894` | **Xác nhận:** `ASP` med toàn bộ (`n=75`) = `2,498.0s` (`41.6m`), gần đây (`n=21`) = `1,706.0s` (`28.4m`). `R17` trên dòng `quick_analyze` của `w4` pass nhờ dấu `_`, `archify_registry.py:698` khóa cứng `1..6` steps. | **`archify scaffold --from-spec` (`tdq_archify.py`):** phải chừa tối đa `4` bước `mod-*` khi Spec có `Deferred`/`Rabbit Holes` để auto-sinh `st-defer` + `st-guard` không vượt trần `6` bước của `archify_registry.py:698`. |
| **Xung đột khái niệm `domain_id` vs `Archetype` & `M1` vs `MVP-1`:** | `scripts/defaults/domains/*.json` (8 pack), `pre_tool_use.rs:847`, `state_cmd.rs:1832`, `w1:155`, `w3:128` | `state.json["domain_id"]` là **Role Pack** (`code-build`, `pm-ba-content`, `research-rca`) phục vụ P1 Zero-Downgrade Lock. | **Phải tách bạch:** `domain_id` ở `state.json` (quyền sửa code), `Archetype` ở Brief & Spec `§1c` (độ phủ sản phẩm). Thống nhất mã lát cắt là **`M1..Mn`** và thẻ Plan **`Req: §1c#M1`** (cấm trộn `MVP-1`). |

---

## Phần 2 — Các Lỗ hổng & Rủi ro Over-Engineering Cần Vá Trước Khi Code

### 2.1 Lỗ hổng trong đề xuất ban đầu + `w1..w4`
1. **Lỗ hổng "Bỏ trống hoàn toàn" trong `R20` (`w3`):** `R20-3(c)` chỉ kiểm tra dòng nào đã viết là `KHÔNG ÁP DỤNG` mà trùng signal nhóm `SIG_*` trong spec. Nếu LLM làm ẩu bằng cách **không liệt kê** dòng `Webhook Idempotency` (ở S2 Stripe) hay `Watchdog/E-Stop` (ở S3 Robot) trong bảng `§1c` — chỉ điền 2 dòng `INCLUDED` tầm thường (`M1 UI`, `M2 Backend`) + 1 dòng `DEFERRED` + 1 dòng `N/A` vô thưởng vô phạt — thì `R20-1..4` của `w3` vẫn **PASS**!
   - **Vá (`R20-6` — Mandatory Dimension Coverage):** Với mọi `Archetype != internal-refactor`, bắt buộc có `>= 1` dòng `INCLUDED` trong `§1c` chứa nhóm từ khóa khôi phục/an toàn lõi của đúng archetype đó (ví dụ `realtime-control`: `watchdog|heartbeat|e-stop|disconnect|timeout|clamp|mất kết nối|an toàn`; `transactional-auth`: `webhook|idempoten|signature|rbac|cancel|refund|audit|phân quyền`; `stateful-crudl`: `delete|manage|recovery|quota|empty|error|xóa|khôi phục|rỗng`; `pipeline-cli`: `idempoten|eval|fallback|budget|dry-run|exit|stderr`).
2. **Va chạm `R18` Zone 1 nếu nhồi bảng kỹ thuật vào `§1c`:** `R18` kiểm rất gắt Zone 1 (`<= 60` từ/bullet, `<= 3` backticks/100w, `0` đường dẫn/hàm thô).
   - **Vá:** Giữ **Zone 1** là `§1` (`Trong phạm vi` gắn tag `[Yêu cầu gốc]` / `[Đề xuất MVP]`; `NGOÀI phạm vi` gắn tag `[Hẹn P1/P2]` / `[Tránh bẫy]` — văn xuôi tự nhiên, 0 jargon, 100% hợp chuẩn `R18` hiện có), còn **`§1c` là bảng hợp đồng Zone 2** (`Archetype`, `M1..Mn`, `Đối chiếu §2 / Plan`).
3. **Sửa `soul.md` không có user duyệt (`w3:88`):** `soul.md:10` quy định mọi thay đổi `soul.md` đều cần user duyệt. Không tự ý thêm block vào `soul.md` trong bản vá tự động; trong bản thiết kế v2.5 đưa mục sửa `soul.md` (1 dòng làm rõ phạm vi pha `plan|mode|implement|qc` cho `TDQ:GON` và khối `luat-tu-van`) thành **hạng mục trình user duyệt riêng ở cổng Spec** của request build v2.5! Trong lúc chưa có `luat-tu-van` ở `soul.md`, `session_start.rs` đọc từ `product-discovery.md` hoặc fallback chuỗi `[TDQ:CONSULT]` biên dịch sẵn.
4. **Rủi ro thiếu tokenizer khi build (`w2` Trap T8):** Trên macOS dev host thiếu `anthropic_tokenizer`/`tiktoken`. Do đó mọi chỉnh sửa `skills/*/references/*.md` bắt buộc chạy kèm bản cập nhật đồng bộ 3 file `token-budget.json` trên môi trường có `.venv-tokens`/CI, hoặc nâng cấp `skill_tokens.py` + `build_agy_plugin.py` để CI auto-verify token cap không lệ thuộc đường dẫn `C:\Users\admin\...`.

### 2.2 Cắt bỏ Over-Engineering (Giữ ASP `<= 25–30 phút`, L0 `0ms`)
- **Cắt 1:** Không gọi `tdq-reviewer` Pre-Spec UX Audit cho mọi `L2` có `>= 2` MVP addition (`w4:136`). Chỉ gọi **1 lần duy nhất (`<= 4` `read_file`)** khi `L3` (`realtime-control`, `transactional-auth`, greenfield `>= 4` luồng) **HOẶC** `muc_qc == ultra`.
- **Cắt 2:** Không thêm hook event mới (`UserPromptSubmit`, `PostToolUse`) vào `hooks.json` — giữ nguyên 5 entry / 3 event O(1) (`2.4–3.3 ms`).
- **Cắt 3:** Không tách `L1` Express ra file tham chiếu riêng — gói gọn bảng sanity 3 dòng vào `analyze-research.md §5` (`~180` tokens) để Express không tốn thêm lượt đọc file.
- **Cắt 4:** Không nhét `3–5` dòng câu hỏi mở vào chat khi L0/L1 sạch; L0 (`<= 2` file / `<= 30` LOC / ops/CLI/bug fix rõ) giữ nguyên **0 ceremony, 0 ms, 0 token phụ**.

---

## Phần 3 — Trace Step-by-Step 4 Kịch bản Stress-Test (`S1`–`S4`) qua Kiến trúc v2.5 Tinh chỉnh

| Bước Pipeline v2.5 | **S1:** *"Làm tính năng Record Session"* | **S2:** *"Thêm đăng ký Pro & Stripe"* | **S3:** *"Điều khiển robot Tron2 WS/Joystick"* | **S4:** *"Đổi cờ CLI & sửa parse JSON 15 dòng"* |
|---|---|---|---|---|
| **0. Entry (`AGENTS.md` 2,477 B / Hooks)** | **Free chat / `/plan`:** kích rule Consultant (`build/design a feature`) -> Pitch 3 nhóm + mở Deep `full`. **Nếu thử `quick`:** `L1` trong `analyze-research.md §5` bắt thiếu `>= 2` lát cắt -> `ask_question` nâng `tdq state set lane=full` (xóa `plan_file` `# QUICK` cũ). | `AGENTS.md` loại `billing/auth` khỏi L0 & `quick` -> bắt buộc vào thẳng `full` (`L3`). | `AGENTS.md` / `quick_analyze` bắt từ khóa `hardware safety`/`realtime` -> ép lên `full` (`L3`). Không có câu hỏi CRUDL vô lý! | `SessionStart --silent-on-idle` trả `{}` (`2.4 ms`). `AGENTS.md` nhận diện **`L0` Fast Path** (`<= 2` file, `<= 30` LOC, sửa lỗi rõ) -> **0 `tdq state init`**, **0 pitch**, **0 câu hỏi**. |
| **1. `analyze` (`TDQ:CONSULT` Hat)** | `state_cmd` echo + `PreToolUse` latch nạp `[TDQ:CONSULT]`. `B3` chọn Hybrid **`stateful-crudl` + `realtime-control`**. Silent Service Blueprint phát hiện thiếu: (M2) Library+Playback+Cascade Delete, (M3) IndexedDB WAL + init-header cache khi crash/rớt mạng, (M4) Quota & dọn orphan blob. **1 vòng `ask_question`** gộp Bucket 2 `[Impact\|Effort\|Risk]` + `muc_qc` + Swarm. | `B3` chọn **`transactional-auth`**. Đề xuất mặc định có lập trường: *dùng Stripe Checkout + Customer Portal, chỉ mở khóa qua Webhook có chữ ký + khóa DB `event_id`*. 1–2 vòng `ask_question` chốt seat/RBAC, grace period `past_due`, hoãn coupon/đa tiền tệ sang P2. | `B3` chọn **`realtime-control`** + `B2` check protocol. Blueprint phơi đủ: (M1) Control Lease 1 người lái, (M2) Watchdog `150–250ms` + Dead-Man + E-Stop về `0` vận tốc khi mất WS/lag tab, (M3) Coalesce/Clamp tần số + Telemetry HUD + Fault log + Mock WS CI test. Hoãn SLAM sang P2. | Bỏ qua hoàn toàn (`L0`). Agent chạy `LSP find_references` kiểm caller nội bộ (nếu phát hiện cờ public cho khách hàng ngoài -> tự nâng L1/L2 thêm alias `--dryrun` deprecated; nếu nội bộ -> sửa thẳng). |
| **2. `spec` & Gates (`R18` / `R19` / `R20` / `Archify` / `Skeptic`)** | `§1` viết prose tự nhiên `[Yêu cầu gốc]`/`[Đề xuất MVP]`/`[Hẹn P1/P2]`/`[Tránh bẫy]` (đạt `R18`). `§1c` khóa `M1..M4 INCLUDED`, `M5 DEFERRED (P2)`, `M6 N/A (free-tier >=20c)`. `R20-1..6` PASS. `Archify ba-preview`: `<= 6` steps, `st-guard` ghi rõ bẫy `MediaRecorder` header chunk #0. | `§1c` khóa `M1..M4 INCLUDED` (FSM, Signed Webhook+Idempotent `event_id`, Portal+Grace+RBAC, Audit Log). `R20-3` + `R20-6` chặn tuyệt đối nếu thử ghi `N/A` hoặc bỏ quên dòng Webhook/Auth. `tdq-reviewer` Pre-Spec UX Audit (`L3`) kiểm `3DS`/`dispute`/cold-start trước khi trình chat duyệt. | `§1c` khóa `M1..M3 INCLUDED`, `M4 DEFERRED`, `M5 Billing N/A (>=20c)`. `R20-3` + `R20-6` PASS vì không ép CRUDL và kiểm đủ dòng `Watchdog/Disconnect/E-Stop`. `tdq-reviewer` (`L3`) rà trạng thái `FAULT -> clear` & tab-freeze. | Không tạo Spec, không tạo Archify, không gọi `tdq-reviewer`. |
| **3. `plan -> implement -> qc` (`TDQ:GON` Hat)** | `set phase=plan` in echo + `PreToolUse` đổi sang `[TDQ:GON]`. `plan --check-all` & `approve plan` khóa 1-1 `Req: §1c#M1..M4`. `TDQ:GON` ngăn over-engineer (không dựng server transcode). `QC-F5` test thật luồng: Record -> Giả lập crash/reload -> Replay -> Xóa sạch blob. | `plan --check-all` kiểm 1-1 `M1..M4`. Implement tối giản dùng SDK chuẩn Stripe. `QC-F5` test replay webhook trùng `event_id`, event đến sai thứ tự, tenant khác gọi API, và hủy gói qua Portal. | `TDQ:GON` giữ WS bridge gọn nhẹ (`<= 50` LOC/fn). `QC-F5` test tự động ngắt WS -> watchdog đưa vận tốc về `0`, tranh quyền 2 tab, và kiểm UI qua mock hardware (`0` cần robot thật). | Chạy 1 turn `red -> green` unit test cho parse JSON rỗng + test cờ `--dry-run`, báo kết quả gọn. **Tổng overhead v2.5 = `0 ms`, `0 token`.** |

---

## Phần 4 — Kiến trúc Tổng thể `TDQ-Workflow v2.5` & Lộ trình Triển khai P0 / P1 / P2

### 4.1 Sơ đồ Kiến trúc Hợp nhất (Two-Hat + L0–L3 + Dual-Channel Rust Gates)

```
User Prompt
  ├─► [L0 Fast Path] (<=2 files, <=30 LOC, ops/CLI/clear fix, non-excluded)
  │     └─► SessionStart {} (2.4ms) -> Edit + red->green -> Done (0 consulting overhead)
  │
  ├─► [Free Chat / /plan Product Ask] (AGENTS.md 2,477 B rule)
  │     └─► Silent Archetype check -> Plain-Chat 3-Bucket Pitch -> Open Deep (`full`)
  │
  ├─► [L1 Express (`quick`)]
  │     └─► `analyze-research.md §5` inline check -> (<2 gaps: #QUICK <=40L) | (>=2 gaps/excluded: `ask_question` -> `set lane=full`)
  │
  └─► [L2/L3 Deep (`full`)]
        ├─ Hat 1 `TDQ:CONSULT` (`state_cmd` echo + `PreToolUse TurnMeta` latch)
        │    └─► `B0/B1/B2` + `B3` (`product-discovery.md <=2.8k tok`: 5 Archetypes + Service Blueprint + Rabbit Holes)
        │    └─► `interview.md`: 1 collapsed `ask_question` (Bucket 2 + `muc_qc` + Swarm) -> `Brief`
        │    └─► `tdq-spec`: `§1` Zone-1 pitch + `§1c` (`M1..Mn`, Zone 2) + `ba-preview` (`<=6` steps) + [`tdq-reviewer` UX Audit if `L3`|`ultra`]
        │    └─► Gate `approve spec`: `R19` + `R20 (R20-1..6)` + `R14` + `Archify`
        │
        └─ Hat 2 `TDQ:GON` (`set phase=plan` echo + `PreToolUse` latch + `soul.md` 7-rung ladder in `implement`)
             └─► `tdq-plan`: `--check-all` & `approve plan` enforce 1-1 `Req: §1c#M1..Mn`
             └─► `implement` -> `qc` (`QC-F1..F4` + `QC-F5` E2E Journey `J1..Jm`) -> `report` (`reusable_node_ids`)
```

### 4.2 Lộ trình Triển khai Xếp hạng P0 / P1 / P2 (Kèm Tệp Mục tiêu & Ràng buộc 9 Bề mặt)

> **Lưu ý đồng bộ 9 bề mặt trước khi bắt tay code:** Mọi thay đổi rule/skill/agent/script/config đều phải giữ đồng bộ LF giữa root và `plugins/tdq-workflow-agy/`, cập nhật `tools/patches/{agy_manifests,skills_and_agents,cli_fixes_a,cli_fixes_b,common_utils}.py`, đồng bộ 3 bản `token-budget.json`, đồng bộ `docs/tdq/models/registry/` (`tdq archify sync-master`), và kiểm qua 5 suite `test_rust*_parity*.py`.

#### **P0 — Nền tảng Cốt lõi, Chống Vỡ Build & Hai Mũ Tư duy (Bắt buộc làm trước)**
1. **Dọn 4 bẫy build nghiêm trọng (`build_agy_plugin.py` & `tools/patches/*`):**
   - Sửa `tools/patches/common_utils.py:176-223` (`ensure_utf8_import` phải nhảy qua `from __future__` để không làm `skill_inventory.py` lỗi runtime), `tools/patches/cli_fixes_a.py:544` (bỏ/guard `tdq_codex_mcp.py`), `tools/build_agy_plugin.py:537,588` (bỏ copy `portable_src/skills/tdq-checkportable` và `agy_hooks` khi `hooks/scripts/` không tồn tại), và đồng bộ mô tả `tdq-qc-tester.md` trong `skills_and_agents.py:66-71`.
   - Khắc phục T5 (`skills_and_agents.py:86-96`) để không biến `` `Read` ``/`` `Write` `` thành `` `read_file` ``/`` `write_file` `` trên các file skill đã thuần AGY.
2. **Tạo `skills/tdq-deep/references/product-discovery.md` (`<= 2,800` tokens / `~8.5–9.5 KB`, 100% English + `i18n-allow`):**
   - Đóng gói 5 Archetypes (`stateful-crudl`, `realtime-control`, `pipeline-cli`, `transactional-auth`, `internal-refactor`), Service Blueprint + Breadboard + SVPG 4 Risks + Rabbit Holes, 3-Bucket Pitch `[Impact|Effort|Risk]`, `L0–L3` Routing, và 3 compact few-shots (`FS-1..3` + ghi chú `TXN-SEC` & `L0`).
3. **Cập nhật Luồng Rules, `tdq-deep`, `interview.md`, `analyze-research.md` (`AGENTS.md <= 2,500 B`):**
   - Đưa bản sửa `AGENTS.md` (`<= 2,485 B`, chuẩn hóa trigger intent build/plan tránh Q&A false positive, không chứa `"swarm"`, pass `R17` + 14 chuỗi test) vào đồng thời `plugins/tdq-workflow-agy/rules/AGENTS.md` và `tools/patches/agy_manifests.py:_AGENTS_MD_V2`.
   - Cập nhật `domain-deep-workflow.md` + `_DOMAIN_DEEP_WORKFLOW_BODY`, `tdq-deep/SKILL.md` (`+3` dòng chỉ trỏ `B3` & `L0..L3`), `analyze-research.md §5` (bảng sanity `L1` Express + `### B3` trong Brief template), và `interview.md` (thay màn hỏi ISO 25010 bằng Opinionated `B3` Pitch, giữ `<= 2,800` tokens).
4. **Cơ chế Hai Mũ theo Pha (`session_start.rs`, `pre_tool_use.rs`, `storage.rs`, `state_cmd.rs`, `tdq_state.py`):**
   - Sửa `session_start.rs:359-384` dùng mã `already_reminded` theo pha (`TDQ:CONSULT`, `TDQ:GON:plan`, `TDQ:GON`) để không làm nhiễm `implement`; giữ `--silent-on-idle` trả `{}` khi idle và thêm hậu tố 1 dòng `· hat:...` khi active.
   - Thêm `active_hat_req` + `active_hat_key` (`#[serde(default)]`) vào `TurnMeta` (`storage.rs:331-346`) và helper `maybe_attach_two_hat_inject` vào `pre_tool_use.rs` (**bỏ qua** nếu `decision.overwrite.is_some()` hoặc `decision != Allow` hoặc `idle` hoặc subagent).
   - Thêm echo 1 dòng chuyển mũ vào stdout khi chuyển pha trong `state_cmd.rs` / `tdq_state.py`; chặn hạ `lane=quick` khi `downgrade_locked=true` hoặc `spec_approved=true`, và dọn `plan_file` `# QUICK` khi nâng `lane=full`.
   - *(Lưu ý Soul)* Trình user duyệt riêng việc thêm 1 dòng xác định phạm vi pha (`plan|mode|implement|qc`) vào khối `TDQ:GON` trong `soul.md` ở bước duyệt Spec.

#### **P1 — Cổng Cứng Spec `§1c`, Anti-Gaming `R20`, Đối chiếu Plan 1-1 & QC E2E**
1. **Schema `discovery` (`tdq-config.json`, `config_cmd.rs`, `tdq_config.py`):**
   - Thêm khối `discovery` (`enabled`, `depth_default`, `consult_hat_in_hooks`, `r20_mode`, `trace_1c_mode`, `quick_auto_escalate`, `quick_escalate_min_gaps`, `skeptic_audit_enabled`) kèm env override `TDQ_DISCOVERY_*` và giữ nguyên output text mặc định của `tdq config show`.
2. **Nâng cấp `spec-template.md`, `tdq-spec/SKILL.md` & `R20` (`doc_lint_cmd.rs` + `doc_lint.py`):**
   - Trong `spec-template.md`: thêm hướng dẫn tag `[Yêu cầu gốc]`/`[Đề xuất MVP]`/`[Hẹn P1/P2]`/`[Tránh bẫy]` vào `§1` (Zone 1 `R18`) và bảng `## 1c. Hoàn chỉnh MVP & Phạm vi sản phẩm` (`Archetype:`, `M1..Mn`, Zone 2).
   - Cài đặt **`R20-1..R20-6`** (`R20_MOC = "2026-12-11-0000"`, miễn `investigate`/`quick`, hỗ trợ `--strict` và `--lang vi|en`, khóa 5 nhóm `SIG_*`, `<= 40% N/A`, cấm giả mạo `internal-refactor`, và bắt buộc `R20-6` độ phủ chiều an toàn/khôi phục theo Archetype).
   - Tích hợp `r19_check_text` + `r20_check_text` vào `approve spec` (`state_cmd.rs` & `tdq_state.py`), và nhẹ nhàng kiểm multi-gap/excluded domain trong `approve quick` (fail-open khi chưa có file `# QUICK`).
3. **Đối chiếu Spec `§1c` ↔ Plan 1-1 (`plan_cmd.rs`, `tdq_plan_scaffold.py`, `doc_lint_cmd.rs`, `doc_lint.py`, `state_cmd.rs`):**
   - Chia sẻ hàm `check_spec_1c_traceability` qua `--pair`, `plan --check-all`, và `approve plan`: ép 100% `M<k>` `INCLUDED` có ít nhất 1 task non-QC trỏ `Req: §1c#M<k>`, cấm `Req: <spec §req>`, cấm phantom ID và cấm task kéo `DEFERRED`/`N/A` vào Plan.
   - Nâng cấp `--emit-cards --from-spec` điền sẵn `Req: §1c#M1` khi khớp `§2`.
4. **QC E2E User Journey (`skills/tdq-qc-report/references/qc.md`):**
   - Bổ sung **`QC-F5`** + bảng hành trình `J1..Jm` trong template QC, miễn chỉ khi `investigate` hoặc `internal-refactor` (`0` luồng user).

#### **P2 — Trải nghiệm Visual Archify, Chat Pitch, Pre-Spec UX Audit & Phát hành 3-OS**
1. **Archify 3-Bucket BA Preview (`skills/tdq-spec/references/archify-ba.md` & `scripts/tdq_archify.py`):**
   - Cập nhật `tdq archify scaffold --from-spec` chừa slot (tối đa `4` `mod-*` steps trên `lane:"main"`) để tự sinh `st-defer` (`lane:"branch"`) và `st-guard` (`lane:"error"`) nằm gọn trong trần `1..6` steps của `archify_registry.py:698` (`<= 12 KB` JSON).
2. **Plain-Chat Pitch & Pre-Spec UX Audit (`presentation-standards.md`, `tdq-reviewer.md`, `skills_and_agents.py`):**
   - Thêm context `pitch` + `### 6` vào `presentation-standards.md` (`<= 210` tokens -> tổng `~3,406 / 3,500` tokens).
   - Thêm `PRE-SPEC-UX-AUDIT` (`<= 1,500` ký tự, rubric 5 điểm) vào `agents/tdq-reviewer.md` với trigger giới hạn chặt cho **`L3` hoặc `muc_qc == ultra`** (không chạy đại trà ở `L2`).
3. **Nâng cấp CI & Lockstep Release `2.5.0` (`.github/workflows/build-rust-hooks.yml` + 4 tệp version):**
   - Mở rộng `build-rust-hooks.yml:87` chạy đủ **5 suite `test_rust*_parity*.py`** trên Windows, Linux, macOS trước khi đóng gói `SHA256SUMS` + `bin-versions.json`.
   - Bump đồng bộ `"2.5.0"` trên `Cargo.toml`, `agy_manifests.py`, `tdq_rust_cli.py`, `tdq-config.json` (+ plugin + `test_agy_v2_budget.py`) và khóa lại 3 bản `token-budget.json` + `tdq archify sync-master`.
