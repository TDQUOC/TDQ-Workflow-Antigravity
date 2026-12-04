# Shard 3 — Kiểm toán Nền tảng Antigravity & Tổng hợp SOTA Điều phối Multi-Agent

> Phạm vi: Đối chiếu năng lực gốc của Antigravity (`native_swarm`, `run-workflow`) với cơ chế hiện hành của `tdq team` / TDQ Swarm, và tổng hợp bằng chứng SOTA về lập lịch DAG, hàng đợi merge, worktree, phân rã hợp đồng, cùng ngưỡng suy giảm hiệu năng khi mở rộng số lượng agent lập trình.

---

## 1. Ma trận 8 trục: `native_swarm` vs `run-workflow` vs `tdq team`

| Trục so sánh | `native_swarm` (`native_swarm/SKILL.md`) | `run-workflow` (`run-workflow/SKILL.md`) | `tdq team` + TDQ Swarm (`tdq_team.py`, `swarm-orchestration.md`) |
| :--- | :--- | :--- | :--- |
| **1. Mô hình điều phối & lập lịch** | Bảng tin hướng sự kiện (`post_message`, `read_board`, `swarm_wait`); coordinator điều phối kết hợp P2P thích nghi (`:21-35, 306-310`). | DAG bất đồng bộ viết bằng Python (`agent`, `parallel`, `pipeline`, `phase`), thực thi tất định theo mã (`:62-69`). | Lập lịch tĩnh theo rào cản wave (`chia_dot`), giới hạn `TRAN_SONG_SONG = 4`, `lenh_cum` chặn ở ngưỡng 4 và không tự nạp bù (`tdq_team.py:101, 599, 1164`). |
| **2. Cách ly workspace & Git** | `inherit` / `share` (bản sao working copy dùng chung repo) / `branch` (clone cô lập); `kill` xóa workspace (`:239-249`). | `workspace="inherit" \| "branch" \| "share"` theo từng `agent()`; dọn khi kết thúc script (`:75-77, 170-171`). | Mở/đóng `git worktree` + nhánh `tdq/<slug>/<task>` riêng (`lenh_mo`/`_thu_don`); `pre_tool_use.rs:1720-1724` ép `Workspace="inherit"` nếu brief chứa `WORKTREE:`. |
| **3. Kênh giao tiếp & thuế ngữ cảnh** | Bảng tin dùng chung (`main` + `channels`); mọi member trả context cho thông điệp nhìn thấy; tham chiếu `#seq` giảm copy-paste (`:52, 162-165, 260-282`). | **0 thuế bảng tin**: script Python lọc và truyền đúng lát dữ liệu cần thiết vào prompt/args (`:140-142, 176-177`). | Brief tự chứa (`TASK:`, `WORKTREE:`, `VÙNG FILE:`, `TEST:`, `TRẢ VỀ:`) vì worktree/branch không có `docs/tdq/` chưa track (`swarm-orchestration.md:80-81`). |
| **4. Giữ trạng thái ấm & tái sử dụng** | `waiting` tốn 0 token khi ngủ và giữ nguyên lịch sử hội thoại; `fork:"<member>"` rẽ nhánh từ ngữ cảnh ấm; `kill` hủy vĩnh viễn (`:142-151, 234-238, 328-330`). | `a = agent(...)` giữ hội thoại qua nhiều lượt `await a(...)` trong suốt workflow; `await agent(...)` chạy một lượt (`:66, 103-119`). | Dù `swarm-orchestration.md:45` có ghi nhận `fork`, luồng thực thi theo wave thường `kill` sau mỗi đợt và dựng lại worker/worktree mới cho đợt sau. |
| **5. Phân tầng Model & chịu lỗi Quota** | Mặc định chạy cùng model với coordinator (`:68-70`); hỗ trợ `swarm{action:"model"}` đổi model tại chỗ giữ nguyên hội thoại khi hết quota (`:356-370`). | Tham số `model="inherit" \| "flash_lite" \| "flash" \| "pro"` cho từng node để tối ưu chi phí fan-out (`:85-87`). | `swarm-model-policy.md:11-16` ghim `gemini-4-hydrogen-*` cho workers/monitor và `inherit` cho planner/QC; kiểm tra quota bằng `swarm{action:"models"}`. |
| **6. Ngữ nghĩa lỗi & hủy tác vụ** | Lỗi 1 worker không hủy anh em; hỗ trợ thử lại, đổi model tại chỗ hoặc `kill` riêng worker bị lặp (`:168-170, 356-360`). | `parallel()` là **fail-fast**: 1 node lỗi (hoặc thoát mà không gọi `finish`) hủy toàn bộ các node song song còn lại (`:80-81, 173-175`). | `lenh_kiem` / `lenh_hop` chặn nhánh lỗi (`rebase-hong`, `xung-dot`, `test-*`) trước merge và giữ nguyên worktree để sửa (`tdq_team.py:1708-1737`). |
| **7. Hợp đồng đầu ra & lập trình hóa** | Văn bản tự do trên board (quy ước `[done]`), phụ thuộc vào prompt và `verifier` kiểm chéo (`:159-162, 214-218`). | Bắt buộc JSON `schema` qua tool `finish`; gọi tool trực tiếp qua `call_tool()` (có `ToolError.denied`) và đọc `trajectory()` (`:69, 78-82, 126-142`). | Hợp đồng qua Plan Markdown, `doc_lint` và `state.json` schema v6 (`implement_mode="subagent"`, `swarm-orchestration.md:19`). |
| **8. Luồng tích hợp & hiển thị UI** | Swarm UI live (`open_board`, `plan.json` trong `swarm_pane`), `monitor` chống treo, hỗ trợ P2P `author <-> verifier <-> integrator` (`:116-120, 194-210, 307-310`). | Hiển thị card theo `phase`/`role` trong bước workflow; agent ẩn khỏi danh sách conversation chính (`:36-37, 97-99, 168-169`). | Leader chạy tuần tự `lenh_kiem` -> `_rebase_len_tich_hop` -> `_kiem_test_cua_task` -> `merge --no-ff` -> `_thu_don` (`tdq_team.py:1638-1756`). |

---

## 2. Năng lực gốc Antigravity đang bị dùng dưới mức hoặc lệch pha

### 2.1. Các cơ chế của `native_swarm` chưa được khai thác hết trong TDQ-Workflow
1. **`tasks` sharded fan-out & `n` homogeneous copies (`native_swarm/SKILL.md:125-129`):** Cho phép sinh `<name>-1`..`<name>-k` chỉ bằng **một** lệnh `swarm{action:"add"}`, đồng thời gọi/dọn theo nhóm qua `@<name>` hoặc `kill{name:"<name>"}`. TDQ hiện gọi `add` rời rạc cho từng task trong từng wave.
2. **`fork:"<member>"` (`native_swarm/SKILL.md:234-238`):** Cho phép nhánh worker mới thừa kế toàn bộ file đã đọc và quyết định thiết kế của `coordinator` hoặc một `explorer`/`author` trước đó. Dùng `fork` loại bỏ chi phí "cold-start" (đọc lại codebase từ đầu) khi tách nhánh điều tra hoặc thay thế worker.
3. **Tái sử dụng worker ở trạng thái `waiting` thay cho vòng lặp `kill` -> `add` (`native_swarm/SKILL.md:142-151, 328-330`):** Worker ở trạng thái `waiting` tốn **0 token** khi ngủ và giữ nguyên ngữ cảnh repo. Ngược lại, `kill` là vĩnh viễn và xóa luôn workspace `share`/`branch`, buộc đợt sau phải cấp phát lại từ đầu.
4. **Phân kênh `channel` & đánh thức `@#area` (`native_swarm/SKILL.md:250-282, 301-305`):** Khi swarm vượt ~8 workers hoặc có >=2 miền độc lập, gom trao đổi vào kênh vùng (`#parser`, `#ui`) và giữ `main` im lặng giúp worker vùng khác không bị đánh thức oan; `@#area` thay thế `@all` cho câu hỏi liên vùng.
5. **Pipeline ngang hàng `author <-> verifier <-> integrator` (`native_swarm/SKILL.md:306-310`, `swarm-orchestration.md:34-41`):** Tài liệu quy định `@name` là chuông đánh thức, không dùng để CC `@coordinator` ở bước trung gian. Khi `author` bàn giao `#seq` trực tiếp cho `@verifier` rồi tới `@integrator`, `coordinator` thoát khỏi đường găng kiểm tra/merge nối tiếp.
6. **`swarm_wait{since, mentions_only}` (`native_swarm/SKILL.md:316-324`):** Ngủ 0-token và thức dậy theo sự kiện, tránh vòng lặp polling `read_board`/`status`; cần truyền `since` là `seq` cao nhất đã đọc để không ngủ sót tin nhắn đến đồng thời.

### 2.2. Khi nào `run-workflow` thắng `native_swarm` và ngược lại
- **`run-workflow` thắng áp đảo** khi tác vụ là **DAG tất định, fan-out/fan-in có cấu trúc** (quét N file, kiểm chứng nhiều module, trích xuất JSON có cấu trúc, tổng hợp dữ liệu):
  - Ép kiểu đầu ra bằng `schema` qua `finish` (`run-workflow/SKILL.md:78-82`), loại bỏ lỗi parse report tự do.
  - **0 thuế bảng tin**: `N` worker không phải đọc lịch sử chat của nhau.
  - Hỗ trợ `model="flash_lite"` / `"flash"` / `"pro"` theo từng bước (`:85-87`) và `call_tool()` / `trajectory()` (`:126-142`) để lọc dữ liệu bằng Python trước khi gọi LLM.
  - **Rủi ro đánh đổi:** `parallel()` có ngữ nghĩa **fail-fast** — 1 nhánh lỗi sẽ hủy toàn bộ anh em đang chạy (`:173-175`), và các agent trong `run-workflow` không thể giao tiếp P2P hay phản ứng trước thay đổi kế hoạch động.
- **`native_swarm` thắng áp đảo** khi tác vụ cần **điều phối thích nghi, trạng thái ấm nhiều vòng và quan sát trực tiếp**:
  - Hỗ trợ đàm phán P2P (`author <-> verifier <-> integrator`), tham chiếu `#seq`, giữ slot `waiting` qua nhiều nhiệm vụ, đổi model tại chỗ khi cạn quota (`swarm{action:"model"}`), và hiển thị tiến độ trực tiếp trên Swarm UI (`open_board`).

---

## 3. Tổng hợp SOTA Đa Agent Lập Trình (Web Research)

### 3.1. Lập lịch Ready-Queue theo Critical Path vs Rào cản Wave đồng bộ
- Trong hệ thống DAG đa agent (như phân tích lập lịch DAG LLM trên `arxiv.org/abs/2512.08296` và các bộ lập lịch nhận biết đường găng trên `openreview.net` / `llm-d.ai`), **rào cản đồng bộ theo tầng (level-synchronized barrier)** tạo ra **"bẫy trễ đuôi" (barrier tail-latency trap)**: nếu 4/5 nhánh xong sớm nhưng nhánh thứ 5 chậm, toàn bộ đợt tiếp theo bị treo dù nhánh con của 4 nhánh đầu đã sẵn sàng.
- **SOTA thay thế:** **Dynamic Ready-Queue (List Scheduling theo Critical Path / Slack)**. Ngay khi mọi nút cha của một task hoàn tất, task đó vào hàng đợi sẵn sàng; các nút nằm trên đường găng (longest dependent path tới sink) được ưu tiên cấp slot trước để tối thiểu hóa makespan và giữ độ lấp đầy slot liên tục.

### 3.2. Hàng đợi Merge suy đoán (Speculative Batching) vs Checkout-Merge nối tiếp
- Khi nhiều agent tạo commit/PR đồng thời, hai nhánh đều "xanh" riêng lẻ trên nền `main` cũ vẫn có thể gây **xung đột ngữ nghĩa (semantic conflict)** khi gộp lại (ví dụ: A đổi tên hàm, B thêm lời gọi tên cũ).
- Mô hình **Merge Queue nối tiếp** kiểu **Bors** (ghép từng nhánh vào nhánh thử nghiệm + chạy test) đảm bảo an toàn cho `main`, nhưng nhanh chóng trở thành cổ chai thông lượng khi số nhánh song song tăng (`trunk.io`, `mergify.com`).
- **SOTA thay thế (`graphite.com`, `trunk.io`):** **Speculative Batching + Parallel CI + Bisection**. Hàng đợi gộp thử một lô $K$ nhánh đã duyệt và chạy CI song song; nếu lô đạt, toàn bộ $K$ nhánh hạ cánh cùng lúc; nếu lô gãy, hệ thống dùng **tìm kiếm nhị phân (bisection)** để tách nhanh nhánh lỗi ra mà vẫn cho các nhánh sạch hạ cánh.

### 3.3. Cô lập cục bộ: `git worktree` Pooling vs Virtual Branches (`GitButler`)
- Tạo mới và xóa `git worktree` cho từng task tuy chia sẻ `.git` object database nhưng vẫn tốn I/O checkout, tạo index, cài dependency và chạy `git clean -fdx` khi tái sử dụng pool. Đồng thời, worktree chỉ cô lập **hệ thống file**, không cô lập **runtime** (cổng mạng localhost, DB cục bộ, lockfile trình quản lý gói như `package-lock.json` / `poetry.lock`).
- **SOTA thay thế (`gitbutler.com`):** **Virtual / Parallel Branches trong cùng một workspace (`but commit`)** cho phép các agent ghi thay đổi vào nhiều nhánh logic song song trong một thư mục làm việc duy nhất, tránh nhân bản build cache và `node_modules`. Khi vẫn dùng `git worktree`, SOTA khuyến nghị **Pool slot ấm cố định** + cấp phát cổng/env tách biệt theo slot thay vì tạo/xóa ad-hoc.

### 3.4. Phân cấp Planner-Worker-Judge & Contract-First / Interface-Freeze
- **Nghiên cứu thực nghiệm của Cursor (`cursor.com`, *"Scaling long-running autonomous coding"*):**
  - Khi để hàng chục agent ngang hàng tự điều phối qua file lock dùng chung, agent giữ khóa quá lâu hoặc chết giữa chừng, kéo thông lượng của **20 agent xuống còn tương đương 2–3 agent**.
  - Khi chuyển sang **Optimistic Concurrency Control**, xung đột ghi giảm nhưng agent trở nên **ngại rủi ro (risk-averse)**, tránh task khó.
  - Kiến trúc thắng cuộc là phân tầng **Planner -> Worker -> Judge**; đáng chú ý, Cursor đã **loại bỏ vai trò "integrator" tập trung** khi mở rộng quy mô lớn vì bản thân integrator trở thành nút thắt cổ chai, để worker tự giải quyết xung đột cục bộ hiệu quả hơn.
- **Thực hành của Anthropic (`anthropic.com`, *"Effective harnesses for long-running agents"* & *"How we built our multi-agent research system"*):**
  - Giải quyết "bài toán đổi ca" (shift-change) bằng cặp **Initializer Agent + Coding Agent** và bộ nhớ ngoài có cấu trúc (JSON tracker + git history) + kiểm chứng E2E khách quan.
  - Áp dụng **ngân sách nỗ lực tường minh (3–5 subagent song song)** và cho subagent ghi kết quả lớn ra file ngoài, chỉ trả tham chiếu nhẹ về coordinator để tránh hiệu ứng "tam sao thất bản" và phình context.
- **Contract-First / Interface-Freeze:** Khóa trước schema, ranh giới API và bộ test oracle giúp các worker viết song song dựa trên hợp đồng cố định mà không phải chờ hay đàm phán lại giữa chừng.

### 3.5. Bằng chứng suy giảm hiệu năng & ngưỡng cong `4 -> 6..8 -> 10+`
- Nghiên cứu định lượng **"Towards a Science of Scaling Agent Systems"** (`https://arxiv.org/abs/2512.08296`, Google Research / DeepMind / MIT) đo được các quy luật cốt lõi:
  1. **Phân cực theo cấu trúc bài toán:** Điều phối tập trung (centralized MAS) tăng hiệu năng tới **+80.8%** trên tác vụ phân rã song song được, nhưng **giảm -39% đến -70%** trên tác vụ tuần tự chặt chẽ do chi phí giao tiếp và đứt gãy ngữ cảnh.
  2. **Bão hòa năng lực (Capability Saturation):** Khi baseline đơn-agent vượt ngưỡng **~45%**, việc thêm nhiều agent mang lại lợi suất giảm dần hoặc âm.
  3. **Khuếch đại lỗi (Error Amplification):** Hệ nhiều agent chạy độc lập không điều phối/kiểm chứng tập trung khuếch đại lỗi lên **17.2x**, trong khi điều phối tập trung ghìm xuống **4.4x**.
  4. **Đánh đổi công cụ–điều phối (Tool-Coordination Trade-off):** Tác vụ lập trình dùng nhiều tool (terminal, test, linter) chịu thiệt hại nặng dưới ngân sách token cố định khi chia mảnh qua nhiều agent.
- **Ngưỡng thực hành cho coding swarm (`4 -> 6..8 -> 10+`) [Kết hợp bằng chứng + Suy luận kiến trúc]:**
  - **Mốc `~4` slot:** An toàn khi chia theo module tách biệt; ít va chạm file trung tâm (`index`, router, manifest) và chi phí review/merge còn thấp.
  - **Mốc `6..8` slot:** Bắt đầu chạm ngưỡng tranh chấp nếu thiếu **Contract-First** + **Ready-Queue** + **tách verify/merge khỏi coordinator**: các file dùng chung, lockfile dependency và chi phí nối tiếp của rào cản wave/serial-merge sẽ ăn mòn lợi ích song song.
  - **Mốc `10+` slot:** Suy giảm mạnh nếu giữ kho đơn khối không phân rã biên giới gói hoặc dùng điều phối ngang hàng có khóa; chỉ khả thi khi có phân tầng Planner-Worker-Judge, cô lập runtime theo slot và hàng đợi merge batch/bisect.
