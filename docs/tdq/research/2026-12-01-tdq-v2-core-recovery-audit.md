# Kiểm toán Toàn diện TDQ Workflow v2.1.0 & Phương án Khôi phục Bộ lõi

Ngày: 2026-12-01 · Trạng thái: `CHƯA THI CÔNG (backlog note — gom làm một lượt ở request sau)` · Nhánh đối chiếu: `dev` (`HEAD` v2.1.0) vs đỉnh pre-v2.0.0 (`3812f6ae`, trước commit `6ce03f5e` xóa `13,979` dòng / `191` tệp)

---

## 1. Ghi nhận chốt Phương án 1 (Chưa thi công — gom vào request khôi phục tổng hợp)

### Bằng chứng thực nghiệm trước vs sau điểm gãy `6ce03f5e` (2026-11-29)
- **8 request ngay trước `6ce03f5e` (tới `2026-11-29-2036`):** `8/8` brief có mục `## Hỏi đáp` (trung bình `67.1` dòng), `2/8` request (`1210` dài `183` dòng, `1945` dài `164` dòng) có hồ sơ `docs/tdq/research/<slug>.md`, mọi request `full` dành `4–15` phút ở pha `analyze`.
- **6 request sau `6ce03f5e` (`2026-11-29-2312` → `2026-12-01-1116`):** `0/6` brief có `## Hỏi đáp` (2 request đầu `2312`/`2353` còn `48`/`61` dòng, 4 request sau `728b7332` từ `11-30-1237` tụt còn `16–26` dòng), `0/6` có `docs/tdq/research/<slug>.md`, và `3/6` request (`1237`, `0029`, `1116`) có `0` lần vào pha `analyze` (`1116` thậm chí có `brief_file: null`).

### Phạm vi tệp chính xác của Phương án 1 (Option A — Zero Rust Rebuild)
Phương án này khôi phục toàn bộ phần lõi bị mất tại tầng hướng dẫn + 2 tệp tham chiếu gọn, không đụng binary Rust 3 OS hay phá hợp đồng `skills == 5`:

1. `plugins/tdq-workflow-agy/rules/AGENTS.md` *(giữ nguyên LF, raw `<= 2,500 B`; hiện `2,437 B`, chỉ dư `63 B`; giữ nguyên các chuỗi `chất lượng > runtime > context cost`, `<= 2`, `<= 30`, `RIGHT`, `WRONG`)*:
   - Thêm điều kiện loại trừ prompt mơ hồ / còn phần user phải quyết khỏi Fast Path, kèm Escape rule quay về quy trình chuẩn nếu phát sinh mơ hồ giữa chừng.
   - Sửa cụm `"short disambiguation/setup"` thành cho phép rõ **phỏng vấn làm rõ 1 hoặc nhiều vòng** bằng `ask_question` (chỉ cấm `ask_question` tại 4 cổng duyệt tài liệu).
   - Bổ sung tuyên ngôn ngắn quyền Research Anytime.
2. `plugins/tdq-workflow-agy/rules/domain-deep-workflow.md` *(hiện `4,150 B` / `26 L`, trần `500 L`; đồng thời sửa lỗi tồn đọng R5 48 từ ở L25 và gắn `<!-- i18n-allow -->` ở L26)*:
   - Khóa thứ tự bắt buộc `set phase=analyze` / `quick_analyze` ngay sau `init`.
   - Khẳng định quyền Research Anytime ở cả `analyze`, `spec`, `plan`.
   - Phân tách rạch ròi giữa Interview (`ask_question`) và 4 cổng Approval Gates (plain chat), cùng luật chạy E2E 1 mạch xuyên `implement -> qc -> report`.
3. `plugins/tdq-workflow-agy/rules/domain-mcp-first.md` *(hiện `940 B` / `10 L`, trần `500 L`)*:
   - Khẳng định quyền Research Anytime ở `analyze`, `spec`, `plan`: kết hợp tìm kiếm nội bộ 3 tầng (`LSP -> Grep -> Graphify`), tra cứu ngoài (`tavily-primary` / `search_web` / docs chính thức), và Chrome DevTools MCP cho SPA động, ghi findings vào `docs/tdq/research/<slug>.md` kèm digest `<= 1,500` ký tự.
4. `plugins/tdq-workflow-agy/skills/tdq-deep/SKILL.md` + mirror LF `skills/tdq-deep/SKILL.md` *(giữ `<= 100 L`, hiện `38 L`, dư `62 L`)*:
   - Thêm bắt buộc `tdq state set phase=analyze` ngay sau `init`.
   - Đảo đúng thứ tự: đọc prompt + kiểm kê tài nguyên → Tam Giác Khảo Sát 3 Chiều & Research Anytime → Phỏng vấn có cấu trúc + hỏi `muc_qc` → rồi mới viết `docs/tdq/brief/<slug>.md` + `set brief_file=...` → Exit Gate `0` câu hỏi đổi sản phẩm rồi mới `set phase=spec`.
   - Khôi phục chữ `Interview` ở tiêu đề mục 2, làm rõ nhánh Express (`quick_analyze`: không cắt bước tư duy, chỉ gộp tệp và cổng) và nhánh bug triage gọn, trỏ tới 2 tệp reference mới.
5. **2 tệp reference mới** dưới `plugins/tdq-workflow-agy/skills/tdq-deep/references/` + mirror LF `skills/tdq-deep/references/` *(mỗi tệp `<= 3,500` token, `<= 500 L`, câu `<= 40` từ, sạch R17 & i18n)*:
   - `analyze-research.md`: phân rã prompt + kiểm kê tài nguyên (`docs/kien-truc.md`, B0 `tdq skill --match` + 4 lý do đóng, code/config/brief-report cũ), Tam Giác Khảo Sát 3 Chiều chọn lớp theo loại truy vấn, quyền Research Anytime (gồm mở subagent read-only `tdq-explorer` ở mọi pha), Bug Triage gọn, Express `quick_analyze`, và mẫu Brief 3 mục chuẩn (`## Nguyên văn`, `## Hiểu & kiến thức` kèm `### Phạm vi đã chốt` & `### Lộ trình`, `## Hỏi đáp`) khớp `spec-template.md`.
   - `interview.md`: Phỏng vấn 2 tầng tinh gọn — Tầng 1 Scope có điều kiện (4 dấu hiệu kích hoạt, bối cảnh bằng số thay câu hỏi trừu tượng, ghi `Vòng scope: BỎ — lý do` nếu bỏ, chép mặt loại sang Spec `§1`), Tầng 2 Chi tiết 7 trục + Karpathy Push-back (nêu giả định, đưa cách đơn giản hơn ở lựa chọn A kèm tradeoff) + vòng lặp 0 đoán mò + back-edge quay lại từ `spec`/`plan` + hỏi `muc_qc`. Đặt đúng tên `interview.md` sẽ tự làm sống lại con trỏ `per interview.md` ở `tdq_state.py:1736` và `state_cmd.rs:204`.
6. `plugins/tdq-workflow-agy/skills/tdq-spec/SKILL.md` + mirror LF *(giữ `<= 100 L`, hiện `28 L`, dư `72 L`)*:
   - Thêm bước Grounding & Research Anytime: đọc brief và `docs/kien-truc.md`, dựng `§2b` bằng LSP/Graphify thay vì đoán theo tên thư mục, đo baseline R14 trước duyệt, và quay về `analyze` nếu `§7 Câu hỏi còn mở` chưa rỗng.
7. `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md` + mirror LF *(giữ `<= 132 L`, hiện `27 L`, dư `105 L`)*:
   - Khôi phục `Ground Before Drafting` & Research Anytime: dùng LSP `find_references` xác minh symbol/chữ ký/call-site trước khi viết `Chạm:`, tra docs/web khi đụng API lạ, quay lại hỏi nếu phát sinh điểm mơ hồ.
8. `plugins/tdq-workflow-agy/agents/tdq-explorer.md` + mirror LF `agents/tdq-explorer.md`:
   - Kích hoạt hướng dẫn dùng `search_web` (đã khai báo sẵn ở dòng 4 nhưng thiếu hướng dẫn trong body) và cho phép chạy read-only research ở mọi pha `analyze`, `spec`, `plan` (ghi `docs/tdq/research/<slug>.md`, trả digest `<= 1,500` ký tự).

---

## 2. Tại sao pha `implement` gần đây hỏi người dùng thay vì chạy E2E hết plan?

Hiện tượng agent dừng giữa chừng ở pha `implement` để hỏi lại người dùng xảy ra do **sụp đổ đồng thời ở cả 2 tầng** (Instruction + Hook cưỡng chế):

### A. Tầng Instruction — Mất hoàn toàn luật chạy E2E 1 mạch & 4 ngoại lệ `pause --loai`
- Commit `6ce03f5e` xóa sạch `tdq-build/SKILL.md` (`171 L`), `tdq-conventions/SKILL.md` (`209 L`), và `reminder-codes.md` (`86 L`); sau đó commit `3e8058e9` đổi tiêu đề `## 3` trong `tdq-deep/SKILL.md` và xóa nốt 4 chữ cuối `(One-Turn After Plan Approval)`.
- **Luật gốc (`tdq-build/SKILL.md:17-35`, `tdq-conventions/SKILL.md:66-72`) từng khóa chặt:**
  - Vào `implement` ngay trong lượt người dùng duyệt plan, chạy liên tục **1 mạch `implement -> qc -> fix (<= 3 vòng) -> report`**, cấm dừng giữa chừng để hỏi `"tiếp tục không?"`.
  - **Chỉ được dừng** khi rơi vào đúng **4 mã `pause --loai`** (`mat-truy-cap`, `pha-huy`, `dau-vao-user`, `tran-qc`).
  - Trượt ngưỡng số không phải điểm dừng (áp dụng phương án dự phòng §6 → ghi `tdq state lech add` → chạy tiếp); blocker kỹ thuật có phương án hợp lý thì tự chọn, ghi log và đi tiếp.
- **Hiện trạng (`HEAD` v2.1.0):**
  - `AGENTS.md:17` viết `"reserve ask_question for short disambiguation/setup"` trong khi không có câu nào cấm hỏi giữa `implement`/`qc`, vô tình bật đèn xanh cho agent gọi `ask_question` giữa lúc đang code.
  - `tdq-deep/SKILL.md:16,26-32` chỉ liệt kê tên 4 mã `pause --loai` mà **không định nghĩa điều kiện kích hoạt**, mất luôn luật chạy trọn plan 1 lượt, mất hướng dẫn xử lý khi `tdq-implementer` trả `STATUS: blocked` (`tdq-implementer.md:20`), và không khẳng định chuyển thẳng `implement -> qc -> report` trong cùng lượt.
  - `tdq_state.py:1649-1658` vẫn giữ nguyên văn luật gốc nhưng tệp Python này không nạp vào prompt.

### B. Tầng Hook & Runtime Guard — 6 lỗ hổng thực tế trong `hooks.json` v2 & Rust
1. **`[TDQ:ASK]` đã thành dead code ở v2 (`hooks.json:1-52`, `pre_tool_use.rs:2308-2333, 3291-3348`):** `handle_ask_tool` (vốn chặn/cảnh báo khi gọi tool hỏi UI giữa `implement|qc`) chỉ nối vào nhánh legacy (`:3341-3348`); bản v2 trong `hooks.json` chỉ có 3 matcher (`edit_file|...`, `run_command`, `mcp_.*|call_mcp_tool`), nên `ask_question` lọt qua 100% không qua `PreToolUse` lẫn `Stop`.
2. **BUG `reset_stop_streak()` không bao giờ chạy ở v2 (`storage.rs:1064`):** Hàm reset streak chỉ có 2 nơi gọi là `events/post_tool_use.rs:83` (`PostToolUse`) và `events/user_prompt_submit.rs:66` (`UserPromptSubmit`) — nhưng cả 2 event này đã bị xóa khỏi `hooks.json` v2! Kết hợp với `stop_streak.rs:303-306` hạ ngưỡng còn `streak > 1`, `Stop --deep-only` chỉ chặn tối đa đúng **1 lần**, rồi từ lần dừng thứ 2 sẽ thả `{}` suốt chừng nào `plan_sha` chưa đổi.
3. **Thả luôn khi `continuation_active == Some(true)` (`stop_streak.rs:269-271`):** Ngược bản legacy (`:242-248`), bản `--deep-only` thấy cờ `continuation_active == true` là trả `{}` ngay.
4. **Miễn trừ toàn bộ khi `implement_mode = "subagent"` còn `[~]` hoặc `[>]` (`stop_streak.rs:298-302`):** Điều kiện `has_in_flight = tick.dispatched_count > 0 || (subagent_mode && tick.doing_count > 0)` cho phép leader dừng hỏi người dùng thoải mái chỉ cần còn 1 task đang đánh dấu `[~]` hoặc `[>]`.
5. **Mù tại biên `implement -> qc -> report` & bỏ `[TDQ:TICK]` (`stop_streak.rs:300`, `storage.rs:623-646`, `pre_tool_use.rs:2932-2984`):** `parse_task_checkbox` chỉ đếm checkbox in đậm `- [ ] **T...**` (không đếm `- [ ] Q1`), nên khi code xong task (`open_count == 0`) thì pha `qc` không được `Stop` giữ lại; đồng thời `handle_edit_guard_v2` đã bỏ `check_tick_gates`, khiến agent sửa code mà `plan_sha` vẫn đứng yên, khuếch đại thêm lỗi số (2).
6. **`SessionStart` & `guided` profile (`session_start.rs:412-415`, `tdq-config.json:66`):** `SessionStart --silent-on-idle` bỏ mất dòng nhắc chạy trọn plan 1 lượt, còn `enforcement_profile: "guided"` bật popup `force_ask`/`ask` khi gặp một số lệnh git/MCP dễ làm đứt mạch E2E.

---

## 3. Kiểm toán nhịp Basic Turn gốc (`3812f6ae`) vs Hiện hành (`HEAD` v2.1.0)

| Chặng / Lane | Nhịp Basic Turn gốc (`3812f6ae`) | Sai lệch / Lỗ hổng trên `HEAD` (v2.1.0) | Dẫn chứng `file:line` |
|---|---|---|---|
| **Fast Path (`<= 2` file, `<= 30` LOC)** | Chỉ áp dụng khi không còn gì người dùng phải quyết + Escape rule bắt buộc. | Thiếu **Ambiguity Gate** & Escape rule → agent tự đoán để ép prompt mơ hồ vào Fast Path. | `AGENTS.md:6-8` |
| **Express (`quick`)** | Giữ tư duy `quick_analyze` (B1 bắt buộc, B0/B2 ghi lý do nếu bỏ), chỉ gộp tài liệu/cổng. | 4 file lệch nhau; `init quick` giữ `phase="idle"` → `edit_guard_v2` cho sửa code trước `approve quick`! | `AGENTS.md:9`, `domain-deep-workflow.md:10`, `tdq-deep/SKILL.md:14-15,22`, `tdq_state.py:323,1888-1891,3684-3701`, `pre_tool_use.rs:2955` |
| **Deep: `init -> analyze`** | `init` → mở nhánh → `set phase=analyze` → khảo sát/research/phỏng vấn + chốt `muc_qc` → viết Brief → Exit Gate → `spec`. | **Phase-Idle Hole:** `tdq-deep/SKILL.md` quên `set phase=analyze` (`edit_guard_v2` & `shell_guard_v2` coi như `idle`); viết brief trước `Analyze`; `plugin.json:6` xóa hẳn `analyze`. | `tdq-deep/SKILL.md:14-24`, `pre_tool_use.rs:2955,3114`, `plugin.json:6` |
| **Deep: `spec -> plan`** | `approve spec` → `set phase=plan` → `tdq-plan` cùng lượt → trình Plan chờ duyệt. | Handoff `approve -> plan` đúng nhịp, nhưng thiếu Grounding/Research Anytime, thiếu đo R14 trước, thiếu back-edge khi `§7` còn câu hỏi mở. | `tdq-spec/SKILL.md:8-28`, `spec-template.md:101,108,117` |
| **Deep: `plan -> mode -> implement`** | `approve plan --mode ...` nhảy thẳng build; nếu thiếu mode mới dừng ở `phase="mode"`. | **Pha `mode` ẩn:** duyệt plan thiếu `--mode` đẩy state vào `phase="mode"` khiến `edit_guard_v2` chặn mọi sửa code, nhưng 0/26 tệp `.md` của plugin nhắc `phase=mode` hay `tdq state modes`. `tdq-deep/SKILL.md:27` gọi thừa `set phase=implement`. | `tdq_state.py:41,2780-2785`, `pre_tool_use.rs:2973`, `tdq-plan/SKILL.md:23-24`, `tdq-deep/SKILL.md:27` |
| **Deep: `implement -> qc`** | Chạy trọn 1 mạch, tick `[~]`/`[>]`/`[x]` ngay, `team check`/`sweep --clean`, sang `qc` cùng lượt. | Mất luật E2E 1 lượt & cấm hỏi; mất xử lý `STATUS: blocked`; thiếu `check`/`sweep --clean` trước `set phase=qc` (dù `tdq_state.py:2832` chặn khi còn worktree mở). | `tdq-deep/SKILL.md:26-32`, `tdq_state.py:2832`, `tdq-implementer.md:20` |
| **Deep: `qc -> report`** | Chạy `Q1..Qn`, `QC-F1..F4`, vòng sửa `<= 3` lượt không hỏi lại, sync Master Portal, chuyển thẳng `report` cùng lượt. | `tdq-qc-report/SKILL.md:8-17` thiếu khẳng định chạy liền 1 lượt và **bỏ sót Master Registry Gate** (`sync-master` + `status=current`). | `tdq-qc-report/SKILL.md:8-17`, `qc.md:30,32` |
| **Deep: `report -> commit/merge -> idle`** | User chọn `commit` hoặc `chưa` → duyệt/bác `lech_spec` → commit + merge `--no-ff` về `nhanh_goc` + xóa nhánh + clear 3 key nhánh → `set phase=idle`. | **Bug thụt dòng ở `report-template.md:16-21`:** nhánh `"commit"` thiếu lệnh merge về `nhanh_goc`, còn khối `git switch ... && git merge --no-ff ... && git branch -d ...` + clear 3 key nhánh bị thụt nhầm vào dưới nhánh `"chưa"`! `tdq-qc-report/SKILL.md:29,32` cũng bỏ sót xử lý `lech_spec` & reset 3 key nhánh. | `report-template.md:14-22,53`, `tdq-qc-report/SKILL.md:29,32`, `tdq_state.py:1683-1684` |

---

## 4. Tổng kiểm kê toàn bộ tính năng TDQ Workflow (`3812f6ae` vs `HEAD` v2.1.0)

So sánh quy mô: `3812f6ae` có **12 skills / 81 tệp**, **8 agents**, **10 rules**, **`hooks.json` 120 dòng**; `HEAD` có **5 skills / 11 tệp**, **4 agents**, **11 rules**, **`hooks.json` 52 dòng** (cùng `26` tệp `.md` trong `plugins/tdq-workflow-agy/{rules,skills,agents}/`).

### A. Đã mất — Ảnh hưởng chất lượng cao (11 nhóm)
1. **Phân tích yêu cầu & kiểm kê tài nguyên:** Brief 3 mục (`Nguyên văn` / `Hiểu & kiến thức` / `Hỏi đáp`), hồ sơ `docs/kien-truc.md`, kiểm kê B0 kèm 4 lý do đóng, `issue-triage` cho lỗi, Express `quick_analyze`, và Exit Gate `analyze -> spec`.
2. **Quyền Research Anytime mọi pha (`analyze`/`spec`/`plan`):** `tavily.md` (multi-route search + digest `<= 1,500` ký tự vào `docs/tdq/research/<slug>.md`), read-only subagent mọi pha (`subagent-tuning.md:67-73`), chỉ dẫn 3-layer search cụ thể trong `spec §2b` và `plan Chạm:`, `Ground Before Drafting` (`planner-rules.md`).
3. **Phỏng vấn có cấu trúc 2 tầng:** `scope-round.md` (4 dấu hiệu kích hoạt + bối cảnh bằng số) + `interview.md` (7 trục hỏi + Karpathy Push-back + vòng lặp 0 đoán mò + back-edge từ `spec`/`plan`).
4. **Luật chạy E2E 1 mạch pha `implement -> qc -> report` & 4 ngoại lệ `pause --loai`:** Gỡ bỏ cùng `tdq-build/SKILL.md`, `tdq-conventions/SKILL.md`, `reminder-codes.md` (`[TDQ:ASK]`).
5. **Thang 7 bậc `TDQ:GON` ("Build less than asked") + `Search before creating` + Sàn độ phức tạp (Cyclomatic `<= 10`, Cognitive `<= 15`) + 5 câu SOLID:** Từng nằm ở `tdq-build/references/rules/chung.md` (`233 L`) và `clean-code.md` (`121 L`); `HEAD` chỉ còn 3 gạch đầu dòng ở `domain-deep-workflow.md:16-19`.
6. **Accessibility-First 5-Layer UI Audit (`tdq-browser-test` + `scenario-template.md`):** Quy chuẩn kiểm UI bằng Accessibility Tree (`take_snapshot` + `uid` + console/network + responsive desktop/mobile) trước pixel diff bị xóa ở `6ce03f5e`; `tdq-qc-report/SKILL.md:11-12` chỉ còn nhắc `tdq_vision_diff.py`.
7. **Crash / Drift Recovery (`tdq-check-status` + `bang-lech.md`):** Quy trình `tdq_checkstatus.py report` đối chiếu đĩa thật với `state.json` hỏng (`D1`), chống `init`/`reset` ghi đè request đang chạy dở khi đổi máy hoặc mất context.
8. **Over-engineering & Sổ nợ Kỹ thuật (`tdq-lean` + `ponytail:`):** 3 chế độ `review|audit|debt`, 5 tag thu gọn (`delete|stdlib|native|yagni|shrink`) và quy trình thu nợ theo ngưỡng (`tdq_no.py`).
9. **Vòng đời tri thức `knowledge-template.md` (O12):** Chuẩn 4 trạng thái (`candidate|reviewed|rejected|superseded`), khóa `auto_policy: false` chống tự bơm bài học chưa duyệt vào prompt, và rà secret.
10. **Phương pháp Debug-RCA (`tdq-debugger`):** Kỷ luật tách `Point-of-Commitment` vs `Manifestation` + `Counterfactual Falsification Test` không còn trong 4 agent hiện hành.
11. **Luật One-Batch, Anti-Batch TDD (`red -> Edit -> green`) & 5 ca bắt buộc Re-read (`context-budget.md`):** Chống gộp edit-test làm mất bằng chứng đỏ thật và chống vừa quên ngữ cảnh vừa đọc thừa.

### B. Suy yếu, đứt dây nối, gãy link & công cụ "mồ côi" (Orphan / Broken Link)
- **`[BROKEN LINK]` thực tế:** `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md:19` và `plan-template.md:6` gọi `tdq_bench.py simulate`, nhưng `tdq_bench.py` **không tồn tại** trong `plugins/tdq-workflow-agy/scripts/` (chỉ có ở `scripts/tdq_bench.py` repo-only; `passthrough.rs` cũng không hỗ trợ `bench`).
- **Lệnh bị Rust hook cưỡng chế nhưng `0` tài liệu v2.1.0 nhắc (`[ORPHAN 100%]`):**
  - `tdq state escalate-to-build` (bị `pre_tool_use.rs:802,841` chặn ở `investigate`).
  - `tdq state reset-breaker` (bị `pre_tool_use.rs:638,651` chặn khi P0 breaker mở).
  - `tdq state modes` (`0` kết quả trên toàn bộ 26 tệp `.md` của plugin, kể cả khi rơi vào `phase="mode"`).
- **Script/CLI có sẵn trong plugin (`53` tệp top-level / `55` đệ quy) nhưng `0` trích dẫn (`[ORPHAN]`):** `tdq domains` (`tdq_domains.py`, 8 domain pack), `tdq test` (`smoke-e2e` có `0` hit; `vung-cham` chỉ còn `2` hit rải rác ở `qc.md:28` và `plan-template.md`), `tdq budget` (`token_budget.py`), `tdq config`, `tdq lease`, `tdq readiness`, `tdq devtool-mcp`, `tdq state eval-enable|hotfix|reset|phases-doc`, `tdq_no.py`, `tdq_worktree_registry.py`, `tdq_eval_contract.py`.
- **Script repo-only (`24` tệp ngoài ở `scripts/`: `22` `.py` + `bootstrap.ps1/.sh`) đứt dây nối:** `tdq_knowledge.py` (`30` bài ở `docs/tdq/knowledge/`), `tdq_harvest.py`, `tdq_checkstatus.py`, `tdq_eval.py`, `tdq_skill_eval.py`, `tdq_meta_gate.py`, `token_audit.py`, `doc_dup.py`, `i18n_check.py`, `search_replay.py`.
- **9 cụm trong skill/template còn tên nhưng mất ruột hoặc sai dây nối:** Dev Behavior QC Card (`qc.md:47-50` mất `Auto Meta-Gate`, `QC-F1` mất `tdq_meta_gate.py` & `smoke-e2e --changed`); Vision Test Loop (`ANTI-1..6`, trần 3 vòng, plateau `0.2%`, exit `3`); QC Fix-Loop (`R15-Compact`, tách `vung-cham` vs `tron-bo`); Two-Pass Plan V2 (Pass-1 scaffolder `--files`/`--emit-cards`, Adaptive `> 300` LOC split, 5-Question Self-Review); Team Mode (`LY_DO_GIU`, `check` trước `merge`, `sweep --clean`, `evidence add/merge`, `packet`, `HOT FILE`); Investigation Mode (4 tầng Breakeven, `QC-I1..I4` chi tiết); Subagent Tuning (thang 4 tầng Model/Effort AGY 2.0); Opt-in Skill Eval & Spec Self-check (`R11`, Fresher Check 9 ô, `tdq-status`); và luồng merge + Master Registry Gate cuối Report (`report-template.md:16-21`, `tdq-qc-report/SKILL.md:8-17`).

### C. Còn nguyên hoặc đã có bản v2 tốt hơn (KHÔNG nên khôi phục bản cũ)
- **Còn nguyên / Nâng cấp chuẩn v2:** `soul.md` (`146 L` giữ nguyên văn, chỉ cần sửa đường dẫn cũ ở L65); Khung Report 4 phần + 2-Zone User-First (`R16`+`R18`) + Archify 4-level Drill-Down + Tailscale/LAN URL; Khung cốt lõi `qc.md` (`lite|full|ultra`, cap `120s`, `lech add`); `domain-git-safety.md`; `domain-mcp-first.md` nền tảng; Master Portal 7-flow & Cổng độ phủ 2 lớp.
- **Cố ý bỏ khi chuyển sang AGY-Native v2.0.0+:** Lớp đa-host/CLI cũ (`tdq-checkportable`, `codex-mode`, `ultracode`, `CLAUDE_PLUGIN_ROOT`, `plugin-routing`, `mode-gate`); `user-facing-block.md` (`164 L`) & popup duyệt cũ (đã thay bằng Plain-Chat UX); `lane-decision.md` ép hỏi chọn lane cho cả việc nhỏ; 7 file nạp luật ngôn ngữ thủ công (đã thay bằng `rules/lang-*.md` `trigger: glob`); gộp `tdq-security-reviewer` vào `tdq-reviewer` read-only thật sự; tinh gọn 8 → 4 agent để giữ always-on `<= 5,000 B`.

---

## 5. Lộ trình gom 1 lượt khôi phục ưu tiên P0 / P1 / P2

### Đợt 1 — Gom chung 1 request "Zero Rust Rebuild" (P0 + P1)
- **P0 — Vá lỗi gãy thực thi & Khôi phục vòng đời lõi:**
  1. Khôi phục **3 trụ cột tiền kỳ** theo Phương án 1 ở Mục 1 (`AGENTS.md`, `domain-deep-workflow.md`, `domain-mcp-first.md`, `tdq-deep`/`tdq-spec`/`tdq-plan` `SKILL.md`, 2 ref `analyze-research.md` & `interview.md`, `tdq-explorer.md`).
  2. Khôi phục **pha `implement -> qc -> report` E2E 1 mạch** + định nghĩa đủ **4 mã `pause --loai`** + tự xử lý blocker / `lech add` + xử lý `tdq-implementer` `STATUS: blocked`.
  3. Xử lý tường minh **`phase="mode"` ẩn** (`tdq state modes` khi duyệt plan thiếu mode, bỏ `set phase=implement` thừa ở `tdq-deep/SKILL.md:27`), và bổ sung chỉ dẫn 2 lệnh bị hook cưỡng chế là `tdq state escalate-to-build` & `tdq state reset-breaker`.
  4. Vá 3 bug runbook/link hiện hữu: sửa thụt dòng merge nhánh ở `report-template.md:16-21` + thêm Master Registry Gate & chốt `lech_spec` vào `tdq-qc-report/SKILL.md`; xử lý broken link `tdq_bench.py` (ship vào plugin hoặc đổi quy trình chuẩn); dọn `soul.md:65` và đồng bộ `plugin.json:6` ↔ `tools/patches/agy_manifests.py:20`.
- **P1 — Khôi phục kỷ luật Quality, Plan, QC & Team (vẫn Zero Rust Rebuild):**
  1. Thêm `tdq-deep/references/build-quality.md` (`<= 3,500` token): Thang 7 bậc `TDQ:GON` + `Search before creating` + sàn Cyclomatic `<= 10` / Cognitive `<= 15` + 5 câu SOLID + Anti-Batch TDD (`red -> edit -> green`) & 5 ca bắt buộc re-read.
  2. Nối lại dây đứt: đưa `tdq_meta_gate.py` & `tdq test vung-cham` / `smoke-e2e --changed` vào `qc.md` `QC-F1` & Dev Behavior QC Card; khôi phục Accessibility-first UI check (`take_snapshot`/console/network) trước `tdq_vision_diff.py` + trần 3 vòng/plateau; bổ sung Pass-1 scaffolder (`tdq plan`) & 5-Question Self-Review vào `tdq-plan`; bổ sung `tdq team check`/`sweep --clean`/`evidence add|merge`.
  3. Bổ sung Debug-RCA vào `tdq-explorer`/`tdq-reviewer` và nối lại `tdq domains`, `tdq devtool-mcp`, `tdq_checkstatus.py` (khi khôi phục phiên hỏng).

### Đợt 2 — Hardening Rust Hooks / Linter (P2 — tách đợt có nhịp build 3 OS qua CI/remote)
- Vá bug `reset_stop_streak()` không bao giờ chạy ở v2 (`hooks/rust/tdq-dispatch`), siết lại `Stop --deep-only` (`continuation_active`, biên `implement -> qc`, trạng thái `subagent` in-flight) trong khi giữ đúng `<= 5` entry của `hooks.json`.
- Tùy chọn thêm: rule `doc_lint` R19 kiểm `§1b`/`§7` rỗng (Python + Rust + 3-OS binary), `tdq-lean`, `knowledge-template.md`, `eval-enable`, và thang Model/Effort AGY 2.0.

---

## 6. Ràng buộc & Bẫy kỹ thuật bắt buộc tuân thủ khi thi công sau này

1. **Ngân sách Always-on & Cấu trúc (`tests/test_agy_v2_budget.py`):** `AGENTS.md <= 2,500 B` đo raw bytes (bắt buộc giữ `LF`, không thêm `CRLF`); tổng `AGENTS.md + 5 skill desc + 4 agent desc <= 5,000 B` (hiện `3,503 B`); giữ đúng `5` skills, `4` agents, `<= 5` entries trong `hooks.json`; giữ nguyên `version: "2.1.0"` và các chuỗi neo bắt buộc.
2. **Bẫy `doc_lint.py` R17 (`doc_lint.py:1253-1306`):** Cấm tuyệt đối chuỗi `AskUserQuestion`; trong `rules/*.md` và `tdq-deep`/`spec`/`plan`/`qc-report` (cả `SKILL.md` lẫn `references/*.md`), mệnh đề nhắc `ask_question` không có phủ định đứng trước **cấm chứa từ `confirm`, `approve*`, `commit`, `merge`** (dùng `clarify` / `interview` / `disambiguate`); nếu cùng mệnh đề có `quick` / `mini-plan` / `express` + `ask_question` thì bắt buộc phải có `clarify` / `interview` / `disambiguate` / `ambiguity`.
3. **R5, R9 & i18n:** Mọi câu `<= 40` từ (`R5`); gắn `<!-- i18n-allow -->` cho mọi mẫu/tiêu đề tiếng Việt đặt trong `skills/`; không đặt file reference mới dưới `references/rules/` để tránh `R9`.
4. **Dual-Tree Parity, Token Lock & Master Portal:** Mirror `1-1` dùng `LF` giữa `plugins/tdq-workflow-agy/skills/` ↔ `skills/` và `plugins/tdq-workflow-agy/agents/` ↔ `agents/`; chạy `py -3 scripts/token_budget.py` (mỗi ref `<= 3,500` token) rồi copy `docs/tdq/token-budget.json` sang `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json` và chạy `sync_plugin_scripts.py`; chạy `tdq archify sync-master` (do `docs/architecture/manifest.json` băm toàn bộ `41` file rules/skills/agents; không thêm file mới vào `rules/*.md` nếu không cập nhật `registry/`); giữ `0 .pyc` & `0 __pycache__` trong `plugins/tdq-workflow-agy/`.
5. **Bộ kiểm chuẩn sau sửa:** Chạy `doc_lint.py` trên cả `plugins/tdq-workflow-agy/rules/` lẫn `skills/`, `i18n_check.py`, `tdq_meta_gate.py`, `token_budget.py --kiem`, `sync_plugin_scripts.py --check`, `agy plugin validate --strict plugins/tdq-workflow-agy`, và toàn bộ test liên quan (`test_agy_v2_budget.py`, `test_doc_lint.py`, `test_doc_lint_approval_ux.py`, `test_token_budget_lock.py`, `test_plugin_scripts_parity.py`, `test_install_agy_v2.py`, `test_archify_master_coverage.py`).
