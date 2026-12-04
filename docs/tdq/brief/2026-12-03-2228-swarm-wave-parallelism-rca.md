# BRIEF — Phân tích Nguyên nhân & Đề xuất Tăng độ Song song Cho Wave/Swarm trong `TDQ-Workflow`

Ngày: 2026-12-03 · Mã yêu cầu: `2026-12-03-2228-swarm-wave-parallelism-rca` · Lane: `full` · Work kind: `investigate` · Ngôn ngữ: `vi`

## Nguyên văn
> "/swarm  hiện tại tôi đang thấy dù là có chạy subagent và swarm nhưng có vẻ như nó vẫn chia quá nhiều đợt, liệu rằng có cách nào chia nhiều agent cùng lúc hơn không và xử lí nhanh hơn không? hãy resreach , phân tích lịch sử và cho tôi nguyên nhân và đề xuất trong report"

Đính kèm ảnh chụp phiên thật trên máy MacBook Air (`Zed2CamDepth`, plan `2026-12-03-2031-zed2-tron2-recording-research.md`, Swarm Graph `ZED 2 + TRON 2A Full-Data Recording Feasibility`):
- Plan bị cắt thành **5 wave tuần tự** (`Wave 1: T1.1..T1.3`, `Wave 2: T2.1..T2.2`, `Wave 3: T3.1..T3.2`, `Wave 4: T4.1..T4.2`, `Wave 5: T5.1`) trước khi chạy QC và báo cáo.
- Dấu vết Coordinator cho thấy chuỗi tuần tự: `Checked swarm status` → `Thought` → `merge T1.2` → `Killed worker @w1-t12` → `Edited plan +1 -1` → `Waiting` → `merge T1.1` → `Killed worker @w1-t11` → `Edited plan +1 -1`, trong khi chỉ còn `w1-t13` chạy và Waves 2–5 đứng chờ toàn bộ.

## Bối cảnh & Rà soát hệ thống

### Kiểm kê kỹ năng (Step B0 — `scripts/skill_inventory.py --match`)
Quét `36` kỹ năng hoạt động, khớp `5/36` kỹ năng liên quan trực tiếp cùng bộ kỹ năng nền TDQ:

| Kỹ năng | Nguồn | Phán quyết | Lý do |
|---|---|---|---|
| `swarm` (`native_swarm`) | `builtin` | `DÙNG` | Phân tích nguyên thủy Antigravity Swarm (`tasks`, `n`, `fork`, `channels`, `@name` P2P, `swarm_wait`, `model` switch, `kill` vs giữ `waiting`) và vận hành đội thám hiểm/nghiên cứu hiện tại |
| `run-workflow` | `builtin` | `DÙNG` | Đối chiếu năng lực DAG Python bất đồng bộ (`agent`, `parallel`, `pipeline`, `call_tool`, `trajectory`, JSON `schema`) với `native_swarm` và `tdq team` |
| `swarm_pane` | `builtin` | `DÙNG` | Đọc cấu trúc `plan.json` Overview để đối chiếu lịch sử và quản lý Swarm UI trong phiên nghiên cứu |
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | `NỀN` | Khung quy trình Deep Path `investigate` (`analyze -> spec -> plan -> implement -> qc -> report`) và chuẩn Archify Drill-Down HTML |
| `swarm_monitor`, `swarm_narrator` | `builtin` | `BỎ` | Quy tắc hệ thống cấm coordinator đọc hoặc dựng narrator thay cho Overview |
| Đã xét `27` kỹ năng còn lại | `builtin` / `plugin` | `BỎ` | Khác lĩnh vực |

### Nguồn dữ liệu & ranh giới đọc thuần (Read-Only Evidence Map)

| Nguồn | Phạm vi đọc / thực thi | Quyền ghi |
|---|---|---|
| Kho mã & lịch sử cục bộ (Windows) | `scripts/tdq_team.py`, `scripts/tdq_bench.py`, `scripts/tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/{cli/team_cmd.rs,events/pre_tool_use.rs,cli/state_cmd.rs}`, `plugins/tdq-workflow-agy/skills/**`, `docs/tdq/{team/*.json,plan/*.md,reports/*.md,timing.jsonl}`, `docs/kien-truc.md`, `tdq-config.json` | Chỉ đọc (`0` sửa mã sản phẩm) |
| Lịch sử Antigravity Swarm Windows | `C:\Users\admin\.gemini\antigravity\brain\*\.system_generated\swarm\{swarm.json,plan.json,members.json,board.jsonl}` (`6` phiên, gồm phiên `abe6cf12`) | Chỉ đọc |
| Lịch sử Antigravity Swarm MacBook Air (`mbair`, `100.78.55.36`) | SSH key-based đọc thuần `~/.gemini/antigravity/brain/*/.system_generated/swarm/` (`6` phiên: `4b098063`, `19c6f9c8`, `f01ec7cf`, `19927e69`, `7e4b3946`, `6569c8cd`), `~/.tdq`, `~/docs/tdq` | Chỉ đọc; tôn trọng TCC OS không chạm `/Users/tdq/Documents` |
| Nghiên cứu Web SOTA | `native_swarm` vs `run-workflow`, tài liệu DAG ready-queue, merge-queue (`Bors`/`Graphite`/`Trunk`), worktree pool, nghiên cứu giới hạn mở rộng đa tác tử (`arxiv:2512.08296`, Anthropic, Cursor, GitButler) | Chỉ đọc |
| Kịch bản mô phỏng tái lập (Replay Simulator) | Đọc `docs/tdq/plan/*.md` & trace Swarm để mô phỏng so sánh Baseline Wave-Barrier vs DAG Ready-Queue, trần `4` vs `6`/`8`, giữ worker ấm + `integrator` pipeline | Chỉ xuất tài liệu & kịch bản phân tích dưới `docs/tdq/{artifacts,research,qc,reports}/` |

### Phạm vi đã chốt
- **Mặt CHỌN:**
  - Kiểm toán định lượng toàn bộ lịch sử thực thi đa tác tử của `TDQ-Workflow-Antigravity` trên máy cục bộ Windows (`67` request trong `docs/tdq/team/`, `222` bản ghi `timing.jsonl`, `6` phiên Swarm Windows) cộng với ảnh chụp `Zed2CamDepth` và toàn bộ `6` phiên Antigravity Swarm trên MacBook Air (`mbair` qua SSH đọc thuần) để đo chính xác số đợt, tỷ lệ wave 1 task, tỷ lệ giữ `tu_lam`, độ trễ straggler, churn `kill`-rồi-tạo-mới và thời gian chết tại coordinator.
  - Mổ xẻ từng điểm nghẽn trong mã nguồn `tdq_team.py`, `team_cmd.rs`, `pre_tool_use.rs`, `tdq_bench.py`, `tdq_plan_scaffold.py` và bộ luật `tdq-deep`/`tdq-plan`/`swarm-orchestration.md`.
  - Nghiên cứu Web SOTA và đối chiếu năng lực gốc Antigravity (`native_swarm` + `run-workflow`) để đề xuất bộ giải pháp theo mục tiêu **cân bằng tốc độ và an toàn merge** (`chất lượng > runtime > context`).
  - Chạy mô phỏng định lượng chỉ đọc trên các plan lịch sử thật (so sánh Wave-Barrier trần `4` hiện tại với DAG Ready-Queue liên tục, nới trần có kiểm soát `4 -> 6/8`, nới TCAS/hot-file và giữ worker ấm + `integrator` pipeline), xuất ma trận giải pháp kèm lộ trình triển khai để người dùng quyết định bước tiếp theo.
- **Mặt LOẠI:**
  - Không chỉnh sửa bất kỳ mã nguồn sản phẩm, hook Rust, script CLI, cấu hình hay kỹ năng nào của `TDQ-Workflow-Antigravity` trong yêu cầu điều tra này (chỉ sửa nếu sau này người dùng duyệt mở rộng sang build).
  - Không vượt rào quyền hệ điều hành macOS TCC để truy cập `/Users/tdq/Documents` trên `mbair` (chỉ đọc dữ liệu Swarm và log nằm trong vùng `~/.gemini/antigravity/brain/` và `~/.tdq`, `~/docs/tdq` được phép).
  - Không lưu trữ, in lại hay truyền tải mật khẩu/PIN truy cập của người dùng trong tài liệu, mã mô phỏng hay bảng tin Swarm.
  - Không thay đổi giá trị trạng thái qua thao tác ghi tay hay bỏ qua các ràng buộc an toàn git (`worktree` sạch, kiểm tra xung đột trước merge).
- **Bối cảnh:** Hệ thống `TDQ-Workflow-Antigravity` v`2.3.0` chạy song song hai luồng `tdq team` (Python/Rust worktree + `TRAN_SONG_SONG=4` + TCAS AST) và Antigravity `native_swarm`; dữ liệu đo trải dài `67` request phát triển plugin nội bộ và `6` phiên nghiên cứu/triển khai thực tế bên ngoài trên MacBook Air (`240` bài đăng, tới `101` thành viên Swarm trong một phiên).
- **Mức đầu tư suy ra:** Tôi hiểu là: `full` (`muc_qc = full`) vì cuộc điều tra kết hợp dữ liệu thực địa đa máy (Windows + `mbair`), đối chiếu mã nguồn lõi Python/Rust, SOTA học thuật/công nghiệp và mô phỏng định lượng có tái lập để làm căn cứ quyết định thiết kế kiến trúc điều phối v2.4+.

### Điểm nổi bật từ trinh sát nền (`analyze` — 4 Swarm Explorers)
1. **Lịch sử cục bộ (`exp-history-local`, `67` request `docs/tdq/team/*.json` + `6` Swarm Windows):**
   - `779` task tổng: **`364` task (`46.7%`) bị giữ `tu_lam`**, trong đó **`file-luat` chiếm `223` (`61.3%` số task giữ)**, `vung-khoa` `108` (`29.7%`), `mcp` `23` (`6.3%`).
   - `443` đợt (`wave`): **`284` đợt chỉ có `1` task (`64.1%`)**; trung bình `1.76` task/đợt, trung vị `1` task/đợt; `55.1%` số task rơi vào đợt `>= 3`; `64/67` request (`95.5%`) có `>= 3` đợt (tối đa `14`).
   - Trên `6` phiên Swarm Windows (`104` thành viên): **`78` bị `killed` (`75%` churn)**; thời gian chờ từ `[done]` cuối đến hành động kế tiếp của coordinator trung vị `67s`, trung bình `327s` (tối đa `7,493s`; riêng phiên `abe6cf12`: trung vị `60s`, trung bình `260s`, đỉnh đồng thời `6`).
2. **Lịch sử thực địa MacBook Air (`exp-history-mbair`, `6` phiên Swarm trên `mbair`):**
   - Tổng `230` thành viên (`224` worker; **`215` bị `killed` = `96.0%` churn**); `230/230` worker dùng `workspace="inherit"` do đã tách worktree `tdq/2026-*` (`55` worktree ở `4b098063`, `37` ở `19c6f9c8`).
   - Phiên đúng với ảnh chụp `ZED 2 + TRON 2A` (`4b098063-9517-4d98-a2c9-c19e36a475c6`): **`240` bài đăng**, **`101` thành viên (`98 killed / 3 alive`)**, đỉnh đồng thời `5`, nhưng **độ song song trung bình chỉ `0.88` worker đang chạy trong giờ cao điểm burst** (`0.34` toàn phiên); `67` cụm thì `50` cụm (`74.6%`) chỉ có 1 worker; **chờ straggler cuối wave trung vị `162s` (tối đa `1,296s`)**; tổng thời gian trễ nối giữa `[done]` → `brief` kế tiếp qua `53` lượt là **`134.4 phút`** (trung vị `84s`, trung bình `152s`; tương tự ở `19c6f9c8` mất **`143.7 phút`**, trung vị `126s`, trung bình `163s`).
3. **Điểm nghẽn trong mã & luật TDQ (`exp-wave-code`):**
   - Cản trở cứng `TRAN_SONG_SONG = 4` ở cả `scripts/tdq_team.py:101` lẫn `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:29`; `lenh_cum` (`:1164`) chặn `in_flight + ready >= 4` và không tự nạp bù slot khi 1 worker xong sớm nếu điều phối chạy theo barie đợt.
   - Hàm `dispatch_ready_waves` (`scripts/tdq_team.py:918`) là mã chết (`0` caller sản xuất trong `scripts/`/`hooks/`), trong khi kế hoạch và mô phỏng `tdq_bench.py:290-296` vẫn tính chi phí theo barie từng đợt `max(t_task)`.
   - `detect_tcas_collision` (`scripts/tdq_team.py:659-688`) đẩy `dot += 1` cho MỌI cạnh `ast.Import` / `ImportFrom` giữa hai file, kể cả import chỉ đọc không đổi chữ ký.
   - `TIEN_TO_FILE_LUAT` (`scripts/tdq_team.py:93`) ép toàn bộ task chạm `skills/`, `hooks/`, `rules/` thành `tu_lam`; `pre_tool_use.rs:1720-1724` ép Swarm worker dùng `inherit` khi có `WORKTREE:`, buộc mỗi task trả đủ vòng đời git worktree (`open -> check -> rebase -> merge --no-ff -> rm` + retry `.lock` 3 lần).
4. **Nền tảng Antigravity & Web SOTA (`exp-platform-sota`):**
   - `native_swarm` hỗ trợ sẵn `tasks`/`n`, `fork` ấm, giữ worker `waiting` (0 token) để tái sử dụng không cần `kill`, `channels` (`@#area`), và bàn giao P2P `author <-> verifier <-> integrator` bằng `#seq`; `run-workflow` hỗ trợ DAG Python `agent`/`parallel`/`pipeline`/`flash_lite` không tốn thuế ngữ cảnh bảng tin.
   - SOTA (`Bors`/`Graphite`/`Trunk`, Cursor multi-agent locks, Anthropic multi-agent research, `arxiv:2512.08296`) khẳng định scheduling theo hàng đợi sẵn sàng DAG + đường găng giảm hẳn đuôi chờ straggler, merge hàng đợi theo lô/tác tử tích hợp riêng giúp giải phóng coordinator, và độ lợi song song bão hòa/tăng xung đột mạnh sau ngưỡng `6–8` writer không tách hợp đồng.

## Hỏi đáp

### Vòng 1 — Chốt phạm vi, mục tiêu tối ưu, độ sâu báo cáo & `muc_qc` (`2026-12-03T22:32:20+07:00`)
- **`A1` (Phạm vi nguồn lịch sử & nghiên cứu):** Chọn cả 4 lựa chọn:
  1. `(Recommended)` Kho `TDQ-Workflow-Antigravity` hiện tại (`docs/tdq/{plan,reports,team,timing.jsonl}`, `scripts/tdq_team.py`, `tdq_bench.py`, `team_cmd.rs`, lịch sử Swarm board/transcript) + ảnh chụp `Zed2CamDepth`.
  2. Nghiên cứu SOTA web (multi-agent DAG scheduling, merge-queue/worktree pooling, so sánh Antigravity `native_swarm` vs `run-workflow`).
  3. Mô phỏng định lượng read-only trên các plan lịch sử thật (so sánh Wave-Barrier hiện tại vs DAG Ready-Queue, trần `4` vs `6/8`, tái sử dụng worker ấm).
  4. Nguồn bổ sung trên máy MacBook Air qua Tailscale SSH: *"máy trên ssh macbook air trong tailscale network với tdq và [redacted]"* — đã xác minh kết nối `ssh mbair` dùng khóa riêng không cần mật khẩu (PIN được ẩn theo quy tắc bảo mật) và đã thấy 6 phiên Antigravity Swarm thực tế dưới `~/.gemini/antigravity/brain/*/.system_generated/swarm/` (giữ nguyên vùng TCC OS `/Users/tdq/Documents`).
- **`A2` (Mục tiêu tối ưu & ngưỡng đánh đổi):** `(Recommended) Cân bằng tốc độ và an toàn merge` — giảm mạnh số đợt chờ và wall-clock nhưng giữ nguyên kiểm soát xung đột git và chất lượng (`chất lượng > runtime > context`).
- **`A3` (Độ sâu đầu ra báo cáo):** `(Recommended) Báo cáo nguyên nhân gốc có bằng chứng lịch sử + ma trận giải pháp đề xuất và lộ trình triển khai (chỉ nghiên cứu read-only, chưa sửa code TDQ)`.
- **`A4` (`muc_qc`):** `(Recommended) full` — Kiểm tra DoD + đối chiếu toàn bộ số liệu/trích dẫn `file:line` + `Doc Lint` & Archify HTML.

## Lộ trình
1. `analyze` (xong): Phỏng vấn 4 trục + 4 luồng Swarm trinh sát song song (Windows, `mbair`, mã TDQ, Antigravity + Web SOTA).
2. `spec` (đang vào): Chốt các giả thuyết nguyên nhân `H1..H7`, phương pháp kiểm chứng dữ liệu đa máy, đặc tả kịch bản mô phỏng replay read-only và bộ DoD `Q1..Q6` rồi dừng tại cổng duyệt Spec bằng chat thường.
3. `plan`: Chia shard nghiên cứu & mô phỏng chạy song song trên Swarm (explorer/worker `gemini-4-hydrogen-*`, QC/Red-Team `inherit`).
4. `implement` (`investigate`, 0 sửa mã sản phẩm): Hợp nhất `evidence.jsonl` đa máy, chạy mô phỏng replay lịch sử, tổng hợp `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md`.
5. `qc` (`full`) -> `report`: Xuất báo cáo 2 vùng kèm Archify Drill-Down HTML 4 tầng (`current`) và trình bày tại cổng commit.
