# BRIEF — Phân tích lỗi duyệt UI ở gate, lệch kênh hỏi-duyệt và xử lý chậm gần đây

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> mở request phân tích nguyên nhân tại sao duyệt bằng question interface ở gate lại không được, và có lúc hỏi duyệt bằng question interface có lúc bắt chat, tìm nguyên nhân và resreach phương án xử lí triệt để. và check nguyên nhân vì vài request gần đây thấy mọi thứ xử lí lâu hơn hẳn là tại sao?

- **Mục tiêu:** Điều tra nguyên nhân gốc rễ (`work_kind=investigate`, `domain_id=research-rca`) và research phương án xử lý triệt để cho 3 vấn đề:
  1. Bấm duyệt qua question interface (`ask_question`) ở gate hook vẫn bị chặn không qua cổng;
  2. Không đồng nhất kênh hỏi-duyệt (lúc dùng question interface UI, lúc lại bắt trả lời trong chat);
  3. Đo đạc và chỉ rõ nguyên nhân các request gần đây xử lý chậm hơn hẳn trước đây.
- **Phạm vi:** Phân tích mã nguồn hooks (`hooks/hooks.json`, `hooks/rust/tdq-dispatch/`, `hooks/scripts/`, `tools/patches/`, `plugins/tdq-workflow-agy/`), định nghĩa kỹ năng (`skills/tdq-*`), dữ liệu thực thi (`docs/tdq/timing.jsonl`, `.tdq-runtime/`, `docs/workinglog/`) và cấu hình Antigravity + MCP (`rtk`, `caveman`, `lsp`, `archify`, `graphify`). Chưa sửa mã sản phẩm trong nhánh điều tra này trừ khi người dùng duyệt nâng cấp sang `build`.
- **Điểm chưa rõ:** Phạm vi đầu ra mong muốn (chỉ RCA + phương án hay kèm bước chuẩn bị vá), mốc bắt đầu thấy chậm và khâu chậm rõ nhất, cùng định hướng triệt để giữa ép dùng UI toàn phần vs tách kênh UI/chat.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-29: 42 skill trên đĩa, cộng skill built-in trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `antigravity-guide` | built-in | DÙNG | Tra cứu kiến trúc Antigravity 2.0, hooks, sidecars và plugin runtime để xử lý triệt để UI gate |
| `agy-customizations` | built-in | DÙNG | Kiểm tra cơ chế load plugin, lifecycle hooks và thứ tự ưu tiên cấu hình trên Antigravity |
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-checkportable`, `tdq-lean` | plugin:tdq-workflow-agy | NỀN | Quy trình TDQ điều phối request investigate và tổng hợp báo cáo |
| Đã xét 49 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Điểm vào & Tam giác khảo sát 3 chiều (mức nông)

Kiến trúc tham chiếu từ [docs/kien-truc.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/kien-truc.md): tách 5 tầng Luật (`skills/`), Adapter/Plugin (`plugins/tdq-workflow-agy/`), CLI (`scripts/`), Hook (`hooks/rust/` + `hooks/scripts/`) và Test (`tests/`). Nhịp làm việc dùng chuẩn `tdq-conventions` và `investigate-mode.md`.

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `pre_tool_use.rs`, `stop_streak.rs`, `main.rs` | LSP (`find_references`: 4 vị trí quanh `evaluate_ui_tool_approval`) + Graphify (`affected` 2 bước nhảy) + Grep | Đường nóng xử lý `PostToolUse`/`PreToolUse` cho `ask_question`, ghi `turn-meta`/`turns-*.jsonl` và kiểm `[TDQ:GIT]`/`[TDQ:APPROVE]` |
| `plugins/tdq-workflow-agy/hooks.json`, `tools/patches/{agy_manifests,agy_hooks,agy_dispatch,skills_and_agents}.py` | Grep (`ask_question\|AskUserQuestion`) | Khai báo matcher `ask_question\|ask_user_question` ở bản biên dịch Antigravity và ánh xạ tool sang bản gốc |
| `skills/tdq-conventions/references/user-facing-block.md`, `skills/tdq-intake/references/{lane-decision,interview}.md`, `plugins/tdq-workflow-agy/rules/AGENTS.md` | Grep (`ask_question\|AskUserQuestion`) | Chứa luật yêu cầu UI trước nhưng vẫn giữ mẫu chat `"nhắn 1a"`, `"duyệt spec"` gây lệch cách hỏi giữa các pha |
| `docs/tdq/timing.jsonl`, `docs/tdq/.tdq-runtime/turns-*.jsonl`, `scripts/{tdq_timing,tdq_archify,tdq_finish,rtk_integration,tdq_mcp_launcher.mjs}` | Kiểm log trực tiếp (`timing.jsonl` 16 request gần nhất + `turns-abe6cf12-*.jsonl`) | Ghi nhận tổng thời gian tăng mạnh ở `implement`/`qc`/`report` (`71–374m`) kèm các tác vụ nền (`SessionStart` cold ~2.3s, `manifest` ~2.285 dòng, test suite 5.136 ca) |

### Sự thật đã xác nhận & giả thuyết cần kiểm chứng ở `implement`

- **Sự thật ban đầu từ log thật:**
  1. Ở request `2026-11-29-1026`, bấm nút `A1` trên `ask_question` lúc `11:58:23` (`Duyệt push 4 ref...`) trả lời về model nhưng `turns-abe6cf12-...jsonl` và `turn-meta` không ghi dòng `git_grant` hay cập nhật `last_user_sig`; chỉ khi user gõ `"duyệt git push"` ở chat (`PreInvocation`), `[TDQ:GIT]` mới mở khóa. Ngược lại, `ask_question` chọn lane lúc `12:12:40` vẫn qua trơn vì `tdq_state.py init` không bị hook cổng chặn.
  2. Trong `timing.jsonl` 16 request gần đây, nhiều phiên `full` kéo dài rõ rệt ở `implement`/`qc`/`report` (như `1537-uu-tien-interface` `351.6m`, `0105-sua-hook-duyet-ui` `557.3m`, `1026-bumpver` `100.1m` với riêng `qc`/`report` + test song song/solo, `SessionStart` đo trực tiếp tới `2.3s` ở cold route).
- **Giả thuyết falsifiable (kiểm sâu ở pha `implement`):**
  - `H1 (UI gate fail)`: Antigravity IDE không nạp lại `hooks.json` giữa phiên khi cập nhật plugin hoặc không kích hoạt sự kiện `PostToolUse` (hoặc payload `response`/`toolInput` khác cấu trúc) đối với built-in tool `ask_question`.
  - `H2 (Lệch kênh hỏi UI vs chat)`: Xung đột trực tiếp giữa rule "Native Question UI First" và các prompt template mẫu trong `skills/tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build` + ràng buộc `bash_gate`/`prompt_context` buộc agent luân phiên hỏi UI rồi lại bắt gõ chat để né kẹt `[TDQ:APPROVE]`/`[TDQ:GIT]`.
  - `H3 (Độ trễ tăng gần đây)`: Tổng thời gian phình to do cộng hưởng giữa nhiều lớp gần đây (`SessionStart` chạy Python `rtk` probe + `setup_status`, bọc MCP `caveman` node wrapper, `manifest.json` của Archify quét ~2.285 `source_paths` mỗi lần render/verify/finish, test suite `5.136+` ca với contention phải rerun solo, cùng số vòng subagent/compaction/cổng hỏi).

### Quyết định đã chốt, ràng buộc & hướng nghiên cứu

- **Phạm vi chốt (`A+B+C`):** Thực hiện RCA đầy đủ 3 vấn đề, chạy benchmark/đo kiểm thực nghiệm trực tiếp (độ trễ từng khâu hook, MCP `caveman`, `rtk`, `Archify`, `Graphify`, `test` và hành vi thực tế của `ask_question` trên Antigravity), kèm thiết kế sẵn gói phương án + vùng file tác động để sẵn sàng nâng sang `build` (`escalate-to-build`) sau khi duyệt báo cáo. Chưa sửa code sản phẩm trong nhánh `docs/loi-duyet-ui-va-cham`.
- **Định hướng UI & an toàn:** Mục tiêu triệt để là dùng `ask_question` UI cho mọi câu hỏi và cổng duyệt trên Antigravity (`[TDQ:APPROVE]`, `[TDQ:GIT]`), giữ toàn vẹn 4 chốt chống giả mạo (`mcp_wrapper`, `subagent`, `Other` phủ định/sai cổng, `turn_closed`) và chỉ fallback chat cho CLI thuần không có popup UI.
- **Mốc đo độ trễ:** So sánh giai đoạn trước/sau các đợt tối ưu Rust, RTK, Caveman wrapper, Archify HTML manifest & test suite (vài ngày gần đây) trên cả 2 tầng: (1) micro-latency mỗi lần gọi hook/MCP/CLI, và (2) macro-duration từng pha trong `docs/tdq/timing.jsonl` và workinglog.
- **Mức QC:** `full` (DoD + đối chiếu chéo toàn bộ log/bằng chứng + kiểm chứng lại số đo benchmark thực nghiệm).
- **Lý do giữ phương án nghiên cứu đa chiều (`H1`–`H3`):** Chưa kết luận sớm do trong cùng một phiên Antigravity có lúc `ask_question` qua được (init) còn lúc gặp gate `[TDQ:GIT]` lại kẹt; cần tách rạch ròi lỗi từ cơ chế host Antigravity (cache plugin/reload, `PostToolUse` event firing, payload schema) vs lỗi logic code trong `hooks/rust` & `skills/`.

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research tài liệu Antigravity & mã nội bộ | CÓ | Kiểm tra cơ chế `hooks.json`, built-in `ask_question`, `agy-customizations`, `antigravity-guide` và web/API docs |
| Phỏng vấn (Scope, Chi tiết, `muc_qc`) | CÓ | Đã hoàn tất 5 câu hỏi chốt phạm vi `A+B+C`, triệu chứng chậm và `muc_qc=full` |
| Đặc tả (`Spec`, bỏ HTML preview) | CÓ | Request `full + investigate`: chốt giả thuyết falsifiable, phép đo thực nghiệm và DoD `Q1`–`Q4` (miễn `spec-preview` theo `investigate-mode.md`) |
| Kế hoạch (`Plan`) | CÓ | Chia trục điều tra song song rời nhau (`Tier 2` 3–4 shard + bằng chứng `evidence.jsonl`) và tiêu chí `QC-I1..I4` |
| Thực thi điều tra (`Implement`) | CÓ | Phân tích code/skills, tái hiện & kiểm tra payload hook, đo benchmark độ trễ đa tầng, research phương án triệt để và nháp báo cáo |
| Kiểm định (`QC full`) | CÓ | Kiểm chứng chéo `QC-I1..I4`, chạy lại benchmark xác nhận, kiểm `doc_lint` và `tdq_meta_gate` |
| Báo cáo & Archify HTML (`Report`) | CÓ | Hoàn thiện báo cáo RCA, xuất `Archify HTML` sơ đồ nhân-quả một lần tại `report`, hỏi đóng nhánh hay `escalate-to-build` |

## Hỏi đáp

1. **Request này bạn muốn phạm vi bao quanh những mặt nào? (chọn nhiều được)**
   - Đã chọn (`A, B, C`): RCA đầy đủ 3 vấn đề + phương án xử lý triệt để (chưa sửa code ngay); Đo kiểm thực nghiệm trực tiếp + benchmark độ trễ từng khâu & hành vi hook UI thật; Chuẩn bị sẵn gói nâng sang `build` (`escalate-to-build`).
2. **Với hiện tượng vài request gần đây xử lý lâu hơn hẳn, bạn cảm nhận chậm rõ nhất từ mốc nào và ở khâu nào?**
   - Đã chọn (`A`): Cả tương tác lẫn trọn quy trình từ vài ngày gần đây — sau các đợt thêm Rust, RTK, Caveman, Archify thấy cả bước gọi tool/hook lẫn tổng thời gian 1 request đều chậm hẳn.
3. **Định hướng triệt để bạn mong muốn cho cơ chế hỏi-duyệt giữa question interface (`ask_question`) và chat là gì?**
   - Đã chọn (`A`): Ưu tiên nghiên cứu cách dùng 100% `ask_question` UI cho mọi gate trên Antigravity nếu xử lý được triệt để, chỉ fallback chat trên CLI thuần.
4. **Request này bạn muốn QC tới mức nào?**
   - Đã chọn (`A`): `full` — DoD + đối chiếu chéo toàn bộ log/bằng chứng + kiểm chứng lại số đo benchmark.
5. **Bạn muốn bổ sung thêm triệu chứng, cấu hình máy hoặc lưu ý nào khác không?**
   - Đã chọn (`A`): Không, đủ rồi — làm tiếp đi.
