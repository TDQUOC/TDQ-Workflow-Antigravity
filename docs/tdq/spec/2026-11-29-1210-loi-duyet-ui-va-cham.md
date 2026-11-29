# SPEC — Điều tra lỗi duyệt UI ở gate, lệch kênh UI/chat và xử lý chậm gần đây

Ngày: 2026-11-29 · Bản: 1.0 · Brief: ../brief/2026-11-29-1210-loi-duyet-ui-va-cham.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Gần đây, nút bấm duyệt trên hộp thoại bị cổng an toàn chặn, cách hỏi lúc dùng hộp thoại lúc bắt gõ chat, và nhiều yêu cầu mất thời gian lâu hơn hẳn. Đợt điều tra này sẽ đối chiếu mã nguồn, nhật ký phiên chạy và đo đạc trực tiếp từng khâu từ lúc mở phiên tới lúc đóng sổ. Kết quả sẽ chỉ ra nguyên nhân gốc rễ, xếp hạng phương án sửa triệt để và chuẩn bị sẵn hồ sơ để chuyển sang vá mã ngay khi bạn đồng ý.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Phạm vi điều tra (miễn ranh giới module sản phẩm)
- 2c. Luồng điều tra & Sơ đồ phân tích
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật điều tra & Kiểm chứng giả thuyết
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Thực hiện điều tra nguyên nhân gốc rễ (`RCA`) kèm bằng chứng thực nghiệm và thiết kế giải pháp triệt để cho 3 vấn đề trên nhánh `docs/loi-duyet-ui-va-cham` (sẵn sàng chuyển sang `build` khi người dùng duyệt sau báo cáo):
  1. Vì sao bấm duyệt qua question interface (`ask_question`) ở các gate bảo vệ (`[TDQ:GIT]`, `[TDQ:APPROVE]`) vẫn bị hook chặn lại, trong khi các câu hỏi ngoài gate (chọn lane, phỏng vấn) vẫn nhận đáp án UI bình thường;
  2. Vì sao hệ thống không đồng nhất giữa dùng `ask_question` UI và bắt người dùng gõ trong chat giữa các pha/cổng; kèm research kỹ thuật để đạt mục tiêu ưu tiên dùng `100%` `ask_question` UI trên Antigravity (chỉ fallback chat trên CLI thuần) mà vẫn giữ chặt 4 lớp chống giả mạo và quy tắc git an toàn;
  3. Vì sao vài request gần đây (sau các đợt bổ sung `tdq-dispatch` Rust, `rtk`, `caveman` MCP wrapper, Archify manifest, bộ test >5.100 ca) xử lý lâu hơn hẳn trước đây ở cả hai tầng: độ trễ từng bước gọi tool/hook lẫn tổng thời gian hoàn thành một request.
- **Trong phạm vi:**
  - Đối chiếu chuỗi sự kiện thực tế từ `docs/tdq/.tdq-runtime/turns-*.jsonl`, `turn-meta-*.json`, transcript các phiên `0018`/`0105`/`1026`, mã nguồn `hooks/rust/tdq-dispatch/`, `hooks/scripts/`, `tools/patches/`, `plugins/tdq-workflow-agy/`, `skills/`, và tài liệu built-in Antigravity (`antigravity-guide`, `agy-customizations`).
  - Research sâu (`search_web` / docs chính thức) về hành vi Antigravity lifecycle hooks (`PostToolUse` vs `PreInvocation`), built-in `ask_question`, hot-reload plugin và kiến trúc thay thế (nếu host không kích hoạt `PostToolUse` trên UI tool).
  - Chạy bộ script đo kiểm thực nghiệm (`docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/`) đo độ trễ cold/warm của `SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `Stop`, `tdq_mcp_launcher.mjs` (`caveman` wrapper vs trực tiếp), `rtk_integration`, `tdq_archify` (`render`/`verify`/`sync-master`), `tdq_finish` và xu hướng chuỗi `docs/tdq/timing.jsonl` qua nhiều mốc phiên bản.
  - Tổng hợp ma trận phương án sửa triệt để + bản thiết kế vùng file tác động sẵn sàng cho `tdq_state.py escalate-to-build`.
- **NGOÀI phạm vi:**
  - Chưa chỉnh sửa mã nguồn sản phẩm (`hooks/`, `scripts/`, `skills/`, `plugins/`) hoặc phát hành plugin/git push trong request `investigate` này; mọi thay đổi mã thực tế sẽ đi qua luồng `escalate-to-build` (hoặc request `bugfix` kế tiếp) sau khi báo cáo được duyệt.
  - Không thay đổi cấu hình cá nhân ngoài repo (`GEMINI.md`, `CLAUDE.md`, `~/.claude/`).

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research tài liệu Antigravity & mã nội bộ | CÓ | Kiểm tra cơ chế `hooks.json`, built-in `ask_question`, `agy-customizations`, `antigravity-guide` và web/API docs |
| Phỏng vấn (Scope, Chi tiết, `muc_qc`) | CÓ | Đã hoàn tất 5 câu hỏi chốt phạm vi `A+B+C`, triệu chứng chậm và `muc_qc=full` |
| Đặc tả (`Spec`, bỏ HTML preview) | CÓ | Request `full + investigate`: chốt giả thuyết falsifiable, phép đo thực nghiệm và DoD `Q1`–`Q4` (miễn `spec-preview` theo `investigate-mode.md`) |
| Kế hoạch (`Plan`) | CÓ | Chia trục điều tra song song rời nhau (`Tier 2` 3–4 shard + bằng chứng `evidence.jsonl`) và tiêu chí `QC-I1..I4` |
| Thực thi điều tra (`Implement`) | CÓ | Phân tích code/skills, tái hiện & kiểm tra payload hook, đo benchmark độ trễ đa tầng, research phương án triệt để và nháp báo cáo |
| Kiểm định (`QC full`) | CÓ | Kiểm chứng chéo `QC-I1..I4`, chạy lại benchmark xác nhận, kiểm `doc_lint` và `tdq_meta_gate` |
| Báo cáo & Archify HTML (`Report`) | CÓ | Hoàn thiện báo cáo RCA, xuất `Archify HTML` sơ đồ nhân-quả một lần tại `report`, hỏi đóng nhánh hay `escalate-to-build` |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Nhật ký nghiên cứu Antigravity & phương án UI gate | `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md` | Có đủ truy vấn, nguồn tài liệu chính thức/nội bộ, đối chiếu payload `ask_question` và xếp hạng >= 2 phương án triệt để |
| 2 | Sổ bằng chứng xác nhận/bác bỏ & kết quả benchmark độ trễ | `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/` (`evidence.jsonl`, shard `.md`, script benchmark & output) | `100%` `[EV-xxx]` và `path:line` đối chiếu tồn tại trên đĩa; mỗi giả thuyết `H1`–`H3` có ít nhất 1 phép thử đối chứng định lượng |
| 3 | Báo cáo RCA & gói thiết kế sẵn sàng `escalate-to-build` | `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md` | Nêu rõ Điểm cam kết (`Point-of-Commitment`) vs Điểm biểu hiện cho cả 3 vấn đề, bảng số đo độ trễ đa tầng, bảng đánh đổi phương án triệt để và vùng file chạm dự kiến |
| 4 | Sơ đồ trực quan nhân-quả & hồ sơ kiểm định `QC-I1..I4` | `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.html` & `docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md` | `tdq_archify verify` trả `current`, `QC-I1..I4` đạt `100%`, `doc_lint` & `tdq_meta_gate` đạt `0` lỗi |

## 2b. Phạm vi điều tra (miễn ranh giới module sản phẩm)

Miễn lập bảng ranh giới sửa code `§2b` theo `investigate-mode.md` (`Work kind: investigate`, không thêm/sửa mã chạy sản phẩm). Trong gói đề xuất chuyển pha `escalate-to-build`, vùng mã nguồn cần rà soát được chia thành 4 cụm đọc độc lập: Cụm A (`hooks/rust/tdq-dispatch/`, `hooks/scripts/`, `tools/patches/`, `~/.gemini/config/plugins/tdq-workflow-agy/`), Cụm B (`skills/`, `agents/`, `rules/`), Cụm C (`scripts/{tdq_mcp_launcher.mjs,rtk_integration.py,tdq_setup_state.py,tdq_archify.py,archify_artifacts.py,tdq_finish.py,tdq_test.py}`), và Cụm D (`docs/tdq/timing.jsonl`, `.tdq-runtime/`, `transcript.jsonl`).

## 2c. Luồng điều tra & Sơ đồ kiến trúc

*(Bản `spec-preview` Archify HTML được miễn cho `Work kind: investigate` theo `investigate-mode.md:13`; sơ đồ Archify HTML chính thức sẽ xuất một lần ở pha `report`.)*

```mermaid
flowchart TD
    S[Bắt đầu điều tra 3 luồng song song] --> A1[Trục 1: Payload & Lifecycle UI Gate]
    S --> A2[Trục 2: Nhất quán Skill/Prompt UI vs Chat + Research AGY]
    S --> A3[Trục 3: Profiling độ trễ Hook, MCP, Archify, Timing & Test]
    A1 --> F[Kiểm chứng đối chứng & loại trừ giả thuyết H1]
    A2 --> F2[So sánh phương án triệt để đạt 100% UI + an toàn H2]
    A3 --> F3[Đo ms từng bước + phân rã wall clock request gần đây H3]
    F & F2 & F3 --> E[Hội tụ bằng chứng evidence.jsonl + QC-I1..I4]
    E --> R[Báo cáo RCA + Archify HTML + Gói sẵn escalate-to-build]
```

| Khía cạnh | Hiện tượng quan sát được (Trước) | Đích phân tích cần chứng minh (Sau điều tra) |
|---|---|---|
| Duyệt UI tại Gate (`H1`) | Bấm `ask_question` chọn lane chạy thông, nhưng bấm `ask_question` ở `[TDQ:GIT]` (`11:58:23`) vẫn bị `PreToolUse` chặn vì `turn-meta.git_grants=[]` | Chỉ ra chính xác tầng nào rơi tín hiệu (IDE host `PostToolUse`, runtime `hooks.json` cache chưa reload, hay schema parser/matcher) kèm log đối chứng |
| Kênh UI vs Chat (`H2`) | Một số chỗ gọi `ask_question` UI, một số chỗ hoặc sau khi bị gate chặn lại phải xin chữ trong chat | Lập bản đồ toàn bộ điểm hỏi trong `skills/` + `rules/`, xác định phương án chuẩn hóa `100%` UI an toàn trên Antigravity hoặc cơ chế đồng bộ bất biến |
| Độ trễ xử lý gần đây (`H3`) | Nhiều request gần đây phình thời gian ở `implement`/`qc`/`report` (`71–374m`) kèm cảm giác từng bước gọi tool chậm hơn | Phân tách rõ phần trăm độ trễ do từng lớp (cold `SessionStart`, `caveman` MCP wrapper, `rtk` probe, `archify` >2.200 file scan, `xdist` solo rerun, số vòng subagent/chặn hook) |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra đa trục theo mô hình **Fan-out Tier 2 (`investigate-mode.md`)** gồm 3 shard rời vùng file + bước thực nghiệm đối chứng (`Point-of-Commitment` vs `Manifestation Step` + Falsification Test):
  - Kết hợp đồng thời đọc mã/log thực tế (`turns-abe6cf12-*.jsonl`, `timing.jsonl`, transcript `0105` & `1026`), gọi `search_web` + đọc tài liệu nội bộ `antigravity-guide` & `agy-customizations`, và viết script benchmark đo ms độc lập dưới `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/`.
- **Vì:** Cả 3 câu hỏi gắn với nhiều tầng độc lập (Antigravity host lifecycle, Rust/Python hook engine, chỉ dẫn skill, MCP node launcher và hạ tầng Archify/pytest). Cách làm đối chứng đo bằng số liệu thực giúp tránh sửa mò vào triệu chứng (ví dụ tránh lặp lại tình trạng vá regex trong `post_tool_use.rs` mà thực tế `PostToolUse` của host không phát sự kiện cho `ask_question`).
- **Đã loại:** Không chỉ đọc tĩnh mã nguồn rồi suy đoán nguyên nhân, vì lần vá `2026-11-29-0105` chỉ test bằng payload JSON giả lập (`HookPayload::from_json_str`) mà chưa kiểm chứng payload/lifecycle thực sự của tiến trình Antigravity IDE.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `antigravity-guide` | built-in | DÙNG | Tra cứu kiến trúc Antigravity 2.0, hooks, sidecars và plugin runtime để xử lý triệt để UI gate |
| `agy-customizations` | built-in | DÙNG | Kiểm tra cơ chế load plugin, lifecycle hooks và thứ tự ưu tiên cấu hình trên Antigravity |
| `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-conventions`, `tdq-setup`, `tdq-status`, `tdq-check-status`, `tdq-checkportable`, `tdq-lean` | plugin:tdq-workflow-agy | NỀN | Quy trình TDQ điều phối request investigate và tổng hợp báo cáo |
| Đã xét 49 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật điều tra & Kiểm chứng giả thuyết

- **Từng bước thực thi điều tra (`Point-of-Commitment RCA`):**
  1. **Bước 1 (Tái dựng dòng sự kiện UI Gate — `H1`):** Kiểm tra toàn bộ dấu vết thực tế của `ask_question` trong `turns-*.jsonl`, `turn-meta-*.json`, log hệ thống `~/.gemini/` (nếu đọc được trong phạm vi cho phép), `hooks.json`, `post_tool_use.rs`, `tools/patches/`, đối chiếu tài liệu `antigravity-guide`/`agy-customizations` và `search_web`. Thực hiện test đối chứng so sánh: (a) bản cài `~/.gemini/` đã reload vs chưa reload, (b) event nào thực sự được Antigravity phát cho `ask_question` (`PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`), (c) payload JSON thực tế (hoặc lý do không phát).
  2. **Bước 2 (Kiểm toán kênh UI vs Chat — `H2` & Research phương án triệt để):** Quét toàn bộ điểm hỏi-duyệt trong `skills/tdq-*`, `plugins/tdq-workflow-agy/rules/`, `pre_tool_use.rs`/`prompt_context.rs`. Nghiên cứu từ `2`–`3` góc: nếu Antigravity không phát `PostToolUse` (hoặc không có `response`) cho `ask_question`, các cơ chế xác thực đầu-cuối nào khả thi (đọc transcript tool call verified từ host `PreToolUse` trước đó kết hợp kết quả trả về trong transcript cục bộ, đồng bộ qua sidecar/PreInvocation bridge, hay thay đổi cơ chế nạp hook / yêu cầu restart / phân tách cổng)? Đánh giá từng phương án theo 4 tiêu chí: tính triệt để, an toàn chống giả mạo (`EV-005`/Q6), trải nghiệm người dùng và chi phí bảo trì.
  3. **Bước 3 (Phân rã & đo kiểm độ trễ — `H3`):**
     - Phân tích chuỗi lịch sử `docs/tdq/timing.jsonl` (~30 request gần nhất trước và sau các mốc `0.105`–`0.110`, bóc tách ảnh hưởng idle/chờ user vs thời gian thực thi máy, so sánh số vòng subagent, compaction, số lần chạy `tron-bo` & solo rerun).
     - Chạy benchmark đo lặp (`N >= 5` mẫu, tính median & p95) cho: `tdq-dispatch.exe` (`SessionStart` cold vs `PreToolUse`/`PostToolUse` hot), `tdq_mcp_launcher.mjs` có và không bọc `caveman`, `rtk` probe/rewrite overhead, `tdq_archify.py verify`/`sync-master`/`status` (đo chi phí quét ~2.285 `source_paths`), `tdq_finish.py`, và chi phí `xdist` contention ở bộ test.
  4. **Bước 4 (Hội tụ bằng chứng & gói `escalate-to-build`):** Gộp vào `evidence.jsonl`, xác minh `QC-I1..I4`, lập bảng xếp hạng nguyên nhân gốc rễ (`Point-of-Commitment` + % đóng góp độ trễ) và bảng file/hàm tác động dự kiến cho bước `build`.
- **Độ phức tạp phân tích & đo đạc:**
  - Thời gian (Time Complexity): $O(R \log R + B \cdot N + S)$ với $R$ là số bản ghi `timing.jsonl` / `turns-*.jsonl`, $B$ là số vi kịch bản benchmark lặp $N = 5$ mẫu trên mỗi thành phần, $S$ là tập skill/hook cần đối chiếu tĩnh.
  - Không gian (Space Complexity): $O(E)$ chỉ lưu shard tóm tắt và số đo vào `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/` (dữ liệu thô dài dùng `tdq_ccr` hoặc raw shard thay vì nhồi ngữ cảnh).
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *Bẫy nhầm lẫn thời gian treo tường (`treo_tuong_giay`):* Trong `timing.jsonl`, cột thời gian bao gồm cả lúc hệ thống chờ người dùng bấm duyệt qua đêm hoặc nghỉ tay (`model_giay=null`, `api_request_seconds` unavailable) → phải tách riêng ca thực sự do máy chậm (latency từng tool call, subagent turn, solo rerun, `SessionStart` 2.3s) khỏi thời gian chờ người dùng hoặc compaction.
  - *Thiếu quyền đọc log nội bộ IDE hoặc biến môi trường khác nhau:* Nếu không có telemetry trực tiếp của binary Antigravity IDE cho `ask_question`, phải dùng test đối chứng kiểm chứng được (`logs` đã ghi trong repo `.tdq-runtime/turns-*.jsonl`, `~/.gemini/` config, `search_web`, `agy` CLI / docs) và gắn nhãn rõ độ tin cậy (`Verified` / `Single-source` / `Inferred`) theo `QC-I4`.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan:** Việc bấm nút trên hộp thoại mà bảo vệ cửa (`PreToolUse`) vẫn chặn giống như bạn ấn nút mở barrier ở quầy tự động, camera quầy thu tiền thấy bạn đã bấm, nhưng dây tín hiệu nối từ nút bấm đó về chốt khóa barrier lại không cắm vào đúng cổng sự kiện — nên bảo vệ cửa chỉ tin tờ giấy bạn viết tay đưa thẳng qua ô kính chat. Còn hệ thống chạy chậm giống như mỗi người đi qua cửa phải kiểm tra 3 lớp thẻ phụ (`rtk`, `caveman`, `Archify` kiểm kê 2.285 hồ sơ) cộng thêm thời gian xếp hàng chạy lại bài kiểm tra do máy quá tải CPU.
- **Thuật ngữ dự án:**
  - `Point-of-Commitment`: Bước/giả định sai sớm nhất sinh ra toàn chuỗi lỗi phía sau, phân biệt với nơi lỗi lộ ra (`Manifestation Step`, tức lúc `[TDQ:GIT]` hoặc `[TDQ:APPROVE]` chặn lệnh).
  - `PostToolUse vs PreInvocation`: Hai điểm móc sự kiện khác nhau của host Antigravity — một cái chạy ngay sau tool hoàn tất trong lượt, cái kia chạy trước khi gửi prompt người dùng mới cho model.
  - `Caveman MCP Wrapper` & `Archify Manifest`: Hai cơ chế gần đây bọc mọi lệnh MCP để nén dữ liệu (`tdq_mcp_launcher.mjs`) và kiểm tra tính toàn vẹn `source_paths` cho bản đồ HTML.

## 4. Yêu cầu bắt buộc

- Request `Work kind: investigate` — không thêm/sửa mã chạy sản phẩm trong nhánh này; nếu viết script benchmark hoặc phân tích độ trễ thì chỉ đặt dưới `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/`, bật log tiến trình mặc định ra stderr (`TDQ_LOG=0` tắt được) và có dòng kiểm chứng đọc lại kết quả sạch.
- Không đặt placeholder, không gắn `Co-Authored-By:` hoặc chữ ký AI; mọi khẳng định gốc rễ phải gắn ID `[EV-xxx]` và nhãn tin cậy `QC-I4`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ từ `docs/kien-truc.md`:
- `Chỉ scripts/tdq_state.py được ghi docs/tdq/state.json; mọi nơi khác chỉ đọc qua CLI.` — áp dụng khi kiểm tra/lưu state trong toàn bộ tiến trình điều tra.
- `Cấm tự ý sửa hoặc xóa cấu hình ngoài repo (~/.claude/, GEMINI.md, CLAUDE.md, cài đặt ~/.gemini/ của user) hay sửa mã sản phẩm khi chưa chuyển pha build.` — mọi thử nghiệm benchmark chỉ chạy trên thư mục tạm `tempfile` / artifact nội bộ.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Không tiếp cận được mã nguồn đóng của binary Antigravity IDE | Không đọc trực tiếp lý do bên trong IDE không phát `PostToolUse` cho `ask_question` | Kết hợp bằng chứng thực nghiệm trên `~/.gemini/` + `turns-*.jsonl`, docs built-in (`agy-customizations`, `antigravity-guide`) và `search_web` chính thức, gắn nhãn `Inferred` nếu cần |
| `timing.jsonl` có các request bị người dùng treo qua đêm làm méo trung bình | Dễ quy nhầm thời gian user nghỉ sang hệ thống chậm | Phân tích theo từng giai đoạn, lọc outlier, so sánh `workinglog` từng batch, số lần `run_command`/`pytest`, và đo micro-latency trực tiếp từng khâu |
| Tài liệu web / MCP search trả kết quả dài làm phình ngữ cảnh | Chậm phiên điều tra hiện tại | Giao research/shard nặng qua subagent hoặc trích xuất ngắn `<= 1.500` ký tự vào `docs/tdq/research/` và shard artifact |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS |
|---|---|---|
| Q1 | Bằng chứng RCA đầy đủ cho `H1` (`ask_question` bị gate chặn) & `H2` (lệch UI/chat) | Tối thiểu 1 chuỗi bằng chứng xác thực từ log/payload/code nội bộ + tài liệu Antigravity chứng minh rõ Điểm cam kết (`Point-of-Commitment`) và loại trừ được các giả thuyết sai; toàn bộ điểm hỏi trong `skills/` + `hooks/` được kiểm kê `100%` |
| Q2 | Nghiên cứu & thiết kế phương án triệt để sẵn sàng `escalate-to-build` | Tài liệu `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md` có ít nhất 2 phương án xử lý triệt để hướng tới `100%` `ask_question` UI trên Antigravity (giữ 4 chốt chống giả mạo), đánh giá rõ khả thi kỹ thuật và liệt kê danh sách file/hàm tác động dự kiến |
| Q3 | Đo đạc định lượng nguyên nhân chậm gần đây (`H3`) | Có bảng phân rã dữ liệu lịch sử từ `timing.jsonl`/`workinglog` + script benchmark chạy đo lặp `>= 5` lần cho mỗi thành phần nghi vấn (`SessionStart`, `PreToolUse`, `caveman` MCP wrapper, `rtk`, `tdq_archify` manifest/render, `pytest` contention) với số đo ms/giây cụ thể và kiểm chứng chạy lại |
| Q4 | Kiểm định bằng chứng `QC-I1..I4`, tài liệu & Archify HTML ở `report` | `100%` `[EV-xxx]` và `path:line` đối chiếu tồn tại thật trên đĩa (`0` lỗ hổng `QC-I1/I2`), có bước phản biện Red-Team (`QC-I3`) và nhãn tin cậy `QC-I4`; `doc_lint`, `tdq_meta_gate` và `tdq_archify verify` trên báo cáo cuối đạt `0` lỗi, `git diff` không chạm mã ngoài `docs/` |

## 7. Câu hỏi còn mở

Không có.
