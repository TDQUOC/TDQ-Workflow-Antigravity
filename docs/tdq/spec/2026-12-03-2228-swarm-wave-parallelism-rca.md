# SPEC — Điều tra Nguyên nhân & Đề xuất Tăng độ Song song cho Wave/Swarm trong `TDQ-Workflow`

Ngày: 2026-12-03 · Bản: 1.0 · Brief: ../brief/2026-12-03-2228-swarm-wave-parallelism-rca.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây dù đã bật đội tác tử và bảng tin chung, nhiều phiên vẫn phải tách thành bốn tới tám đợt nối đuôi nhau. Ở phần lớn thời gian đó, trung bình chỉ dưới hai tác tử thực sự chạy song song. Cuộc điều tra này đối chiếu dữ liệu lịch sử trên cả máy Windows lẫn MacBook Air, rà mã nguồn điều phối và chạy mô phỏng chỉ đọc. Kết quả chỉ ra từng nút thắt cổ chai kèm lộ trình cải tiến giúp chạy song song nhiều nhánh hơn, nhanh hơn mà vẫn giữ an toàn hợp nhất mã nguồn.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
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

- **Mục tiêu:** Giải thích bằng số liệu thực chứng vì sao quy trình hiện tại vẫn chia quá nhiều đợt và nghẽn độ song song khi bật đội tác tử hoặc bảng tin chung, rồi đề xuất kiến trúc cân bằng tốc độ và an toàn hợp nhất mã nguồn kèm kiểm chứng bằng mô phỏng chỉ đọc.
- **Trong phạm vi:**
  - Tổng hợp và kiểm toán định lượng toàn bộ lịch sử thực thi đa tác tử trên máy Windows hiện tại và sáu phiên bảng tin thực tế trên máy MacBook Air qua kết nối an toàn chỉ đọc, kết hợp phân tích dấu vết trong ảnh chụp người dùng gửi.
  - Bóc tách mọi nút thắt trong bộ lập lịch chia đợt, quy tắc giữ việc cho tác tử chính, bộ phát hiện xung đột, giới hạn số nhánh song song và vòng lặp hợp nhất tuần tự.
  - Đối chiếu năng lực gốc của nền tảng điều phối bảng tin, công cụ luồng tự động theo đồ thị phụ thuộc và các nghiên cứu tiên tiến trên mạng về lập lịch đa tác tử.
  - Chạy kịch bản mô phỏng chỉ đọc trên chính các bản kế hoạch và số đo lịch sử thật để lượng hóa mức cải thiện thời gian giữa cách chia đợt cũ và các phương án đề xuất, rồi trình bày ma trận giải pháp cùng lộ trình áp dụng trong báo cáo.
- **NGOÀI phạm vi:**
  - Không chỉnh sửa bất kỳ mã nguồn sản phẩm, bộ lọc sự kiện, kịch bản điều phối, cấu hình hay tài liệu kỹ năng nào của hệ thống hiện tại trong yêu cầu điều tra này.
  - Không vượt rào quyền bảo vệ thư mục của hệ điều hành trên máy từ xa; chỉ đọc dữ liệu lịch sử bảng tin và nhật ký nằm trong vùng cấu hình và bộ nhớ đệm được phép.
  - Không lưu trữ, in lại hay truyền tải mật khẩu hoặc mã PIN truy cập của người dùng trong mọi tài liệu, kịch bản mô phỏng hay bảng tin.
  - Không sửa tay các tệp trạng thái điều hành hoặc bỏ qua quy trình kiểm tra xung đột trước khi hợp nhất mã nguồn.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| analyze | CÓ | Đã kiểm toán nền trên 67 request nội bộ, 6 phiên bảng tin Windows, 6 phiên bảng tin MacBook Air và mã nguồn điều phối |
| Research web | CÓ | Người dùng chọn tìm hiểu phương pháp tiên tiến trên mạng về lập lịch đồ thị phụ thuộc, hàng đợi hợp nhất và tái sử dụng vùng làm việc |
| Interview | CÓ | Đã chốt 4 câu A1–A4 với người dùng về nguồn lịch sử đa máy, mục tiêu cân bằng tốc độ/an toàn, độ sâu báo cáo và mức QC |
| spec | CÓ | Chốt 7 giả thuyết nguyên nhân H1–H7, phương pháp mô phỏng tái lập chỉ đọc và 6 cổng DoD Q1–Q6 trước khi lập kế hoạch |
| archify spec-preview | BỎ | Miễn kiểm tra sơ đồ xem trước cho nhánh điều tra chỉ đọc; sơ đồ 4 tầng tương tác sẽ xuất đầy đủ tại báo cáo cuối |
| plan | CÓ | Chia các mũi điều tra và mô phỏng chạy song song trên bảng tin chung |
| implement | CÓ | Khai thác sâu đa nguồn, kiểm chứng chéo mã nguồn, chạy mô phỏng tái lập trên dữ liệu thật và hợp nhất tập chứng cứ |
| qc | CÓ | Kiểm định mức toàn diện đối chiếu số liệu, trích dẫn dòng lệnh và quy chuẩn tài liệu |
| QC độc lập (agent) | BỎ | Người dùng chọn mức kiểm định tiêu chuẩn thay vì mở thêm vòng phản biện độc lập |
| report | CÓ | Xuất báo cáo hai vùng dễ hiểu kèm sơ đồ kiến trúc 4 tầng và ma trận khuyến nghị triển khai |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Shard 1: Kiểm toán lịch sử đa máy (`Windows` + `mbair` 6 phiên Swarm + ảnh `Zed2CamDepth`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1-history-forensics.md` | Đủ bảng thống kê 67 request `docs/tdq/team/*.json`, 222 bản ghi `timing.jsonl`, 6 phiên Swarm Windows, 6 phiên Swarm `mbair` (tổng `230` thành viên, phân rã chi tiết `4b098063` & `19c6f9c8`, độ trễ `[done]->next`, straggler, churn) |
| 2 | Shard 2: Giải phẫu mã nguồn, luật chia đợt & giả thuyết `H1..H7` | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2-code-bottlenecks.md` | Định vị chính xác `path:line` mọi nút thắt trong `tdq_team.py`, `team_cmd.rs`, `pre_tool_use.rs`, `tdq_bench.py`, `tdq_plan_scaffold.py`, `build-quality.md`, `swarm-orchestration.md`, `tdq-plan` |
| 3 | Shard 3: Đối chiếu nền tảng Antigravity (`native_swarm` vs `run-workflow`) & Web SOTA | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3-platform-sota.md` | Ma trận năng lực chưa dùng hết (`tasks`, `n`, `fork`, `waiting` warm reuse, `@#channel`, P2P pipeline, `run-workflow` DAG) + tổng hợp nguồn SOTA kiểm chứng (`arxiv:2512.08296`, merge queue, worktree pool, lock/contract patterns) |
| 4 | Shard 4: Mô phỏng tái lập chỉ đọc trên plan & số đo thật | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py`, `replay_results.json` | Chạy đọc thuần trên tập plan `docs/tdq/plan/*.md` + thông số đo thật (`timing.jsonl` + `mbair`), so sánh `Wave-Barrier` vs `DAG Ready-Queue` vs `Warm Pool + Integrator` qua trần `4`/`6`/`8`, ra JSON tái lập được |
| 5 | Tập chứng cứ hợp nhất (`evidence.jsonl`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/evidence.jsonl` | Mọi nhận định định lượng đều gắn `claim`, `source` (`file:line` / `conv_id:seq` / URL), không có kết luận mồ côi |
| 6 | Tổng hợp nghiên cứu gốc (`research` digest) | `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` | Tổng hợp cô đọng `H1..H7`, kết quả mô phỏng, ma trận phương án cân bằng tốc độ/an toàn và lộ trình P0/P1/P2 |
| 7 | Hồ sơ kiểm định chất lượng (`qc`) | `docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md` | Đủ kiểm tra `Q1`–`Q6` & `QC-I1..I4`, chứng minh `git diff` chỉ chạm `docs/tdq/`, `0` tệp `.pyc` và `0` thông tin nhạy cảm rò rỉ |
| 8 | Báo cáo 2 vùng & Archify Drill-Down HTML 4 tầng | `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html` | Vùng 1 + Vùng 2 đạt `doc_lint.py` `0` vi phạm, Archify manifest `current` và qua `Richness Gate` |

## 2b. Ranh giới module

Hạng mục ranh giới module được **miễn áp dụng cho `Work kind: investigate`** (`scripts/tdq_state.py`, `scripts/doc_lint.py`):
- **Thay đổi mã sản phẩm:** `0` tệp bị sửa trong `plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, hoặc kho ngoại vi trên `mbair`.
- **Phạm vi ghi duy nhất:** Chỉ sinh tài liệu điều tra, kịch bản mô phỏng phân tích, bằng chứng JSONL, QC và báo cáo HTML bên trong `docs/tdq/` (kèm cập nhật trạng thái qua CLI `scripts/tdq_state.py`).

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Sơ đồ dưới đây mô tả luồng phân rã bốn mũi điều tra song song, hội tụ qua bước mô phỏng định lượng và xuất báo cáo khuyến nghị:

```mermaid
flowchart LR
    B["Hồ sơ phạm vi đã chốt"] --> S1["Mũi 1: Khai thác lịch sử Windows và MacBook Air"]
    B --> S2["Mũi 2: Rà mã nguồn chia đợt và rào chắn"]
    B --> S3["Mũi 3: Đối chiếu nền tảng và kỹ thuật mới"]
    S1 --> S4["Mũi 4: Mô phỏng tái lập trên số đo thật"]
    S2 --> S4
    S3 --> S4
    S4 --> EV["Hợp nhất chứng cứ kiểm chứng chéo"]
    EV --> QC["Kiểm định chất lượng toàn diện"]
    QC --> RP["Báo cáo hai vùng và sơ đồ 4 tầng"]
```

Bảng đối chiếu luồng điều phối hiện tại và mô hình mục tiêu dự kiến thẩm định trong nghiên cứu:

| Khía cạnh | Hiện trạng (Trước) | Mô hình đề xuất kiểm chứng (Sau) |
|---|---|---|
| Cơ chế phát việc | Gom cứng thành các đợt nối đuôi, chờ toàn bộ tác tử chậm nhất hoàn thành mới mở đợt sau | Hàng đợi sẵn sàng theo đồ thị phụ thuộc, xong việc nào mở khóa ngay việc tiếp theo |
| Khởi tạo và tái sử dụng tác tử | Đóng hẳn tác tử ngay sau một việc đơn lẻ rồi tạo mới lại từ đầu ở đợt sau | Giữ tác tử ở trạng thái ngủ chờ miễn phí để nhận việc kế tiếp hoặc nhân bản ngữ cảnh ấm |
| Hợp nhất mã nguồn | Người điều phối tự kiểm tra, tự hợp nhất tuần tự từng nhánh và tự sửa tệp kế hoạch | Tách vai trò kiểm định ngang hàng và tác tử tích hợp chạy gối đầu theo đường ống |
| Ngưỡng giữ việc và giới hạn nhánh | Nhiều việc bị giữ làm tuần tự do chạm vùng quy tắc hoặc chặn bắc cầu cứng theo lệnh nhập | Tách lớp kiểm soát riêng cho vùng an toàn, chỉ chặn xung đột ký hiệu thực và nới trần hợp lý |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra đa nguồn kết hợp **kiểm toán pháp y dữ liệu thật đa máy + rà mã nguồn đối xứng Python/Rust + phân tích nền tảng & SOTA + mô phỏng tái lập chỉ đọc (`replay_sim.py`)** hướng tới mục tiêu **cân bằng tốc độ và an toàn merge (`chất lượng > runtime > context`)** — Vì:
  1. Dữ liệu bước `analyze` chứng minh nghẽn không nằm ở một hằng số đơn lẻ mà là tương tác dây chuyền giữa cách lập kế hoạch, hàng rào wave, luật giữ việc `tu_lam` và vòng lặp `check -> merge -> kill -> edit plan` tại coordinator.
  2. Không suy đoán con số speedup: chạy mô phỏng ngay trên 67 cấu trúc plan lịch sử trong `docs/tdq/plan/*.md` + phân phối thời gian thật từ `timing.jsonl` và `mbair` cho phép đo độ nhạy từng đòn bẩy (`ready-queue`, `cap=4->6/8`, `warm reuse`, `integrator pipeline`, nới `file-luat`/`TCAS`) trước khi quyết định build.
- **Đã loại:**
  - *Chỉ đọc code và đưa nhận xét định tính không có số liệu lịch sử/mô phỏng*: không trả lời được đòn bẩy nào giảm thời gian nhiều nhất mà không làm bùng nổ xung đột merge hay tốn quota vô ích.
  - *Sửa thẳng `tdq_team.py`/`team_cmd.rs` ngay trong request này*: vi phạm `work_kind=investigate` và lựa chọn `A3` của người dùng; mọi thay đổi code chỉ mở sau khi người dùng duyệt báo cáo và chuyển sang build.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành quy trình `investigate`, lập kế hoạch shard và xuất QC + Archify HTML |
| `swarm` (`native_swarm`) | `builtin` | DÙNG | Chạy các mũi thám hiểm/nghiên cứu song song trên `gemini-4-hydrogen-*`, phân tích cơ chế `tasks`/`n`/`fork`/`channels`/P2P |
| `run-workflow` | `builtin` | DÙNG | Đọc và đánh giá so sánh kiến trúc DAG Python bất đồng bộ (`parallel`/`pipeline`/`flash_lite`) trong Đầu ra #3 |
| `swarm_pane` | `builtin` | DÙNG | Đối chiếu cấu trúc `plan.json` Overview qua các phiên lịch sử Windows/`mbair` và duy trì Overview cho phiên hiện tại |
| `swarm_monitor`, `swarm_narrator` | `builtin` | KHÔNG | khác lĩnh vực (quy tắc hệ thống cấm coordinator nạp hoặc dựng narrator thay Overview) |
| Đã xét `31` skill khác | `builtin` / `plugin` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Nghiên cứu kiểm chứng có hệ thống **7 giả thuyết nguyên nhân (`H1..H7`)** đã lộ diện ở pha trinh sát và chạy mô phỏng định lượng so sánh 5 cấu hình kiến trúc:

- **Bước 1 — Khai thác pháp y lịch sử (`Shard 1`):**
  1. Quét toàn bộ `docs/tdq/team/*.json` (`67` request), `docs/tdq/plan/*.md`, `docs/tdq/timing.jsonl` (`222` dòng) bằng script đọc thuần cục bộ; trích xuất phân phối `dot`, tỷ lệ wave 1 task (`284/443 = 64.1%`), `LY_DO_GIU` (`364/779 = 46.7%` `tu_lam`, `file-luat` `223`), và lý do task rớt sang `dot >= 2` (`Cần:` `86.7%`, QC-fix `8.0%`, hot-file `3.2%`).
  2. Quét toàn bộ `6` phiên Swarm trên Windows (`C:\Users\admin\.gemini\antigravity\brain\*\.system_generated\swarm\`) và `6` phiên Swarm trên `mbair` (`ssh -o "BatchMode=yes" -o "ConnectTimeout=5" mbair`) để dựng chuỗi sự kiện thời gian thực (`post_time`, `worker spawn -> [done]`, `last [done] -> merge/next brief`, churn `killed`). Tách rõ dữ liệu tổng phiên (gồm thời gian nghỉ qua đêm) khỏi dữ liệu trong **cửa sổ burst hoạt động** (`gap <= 30m`) để không làm sai lệch thống kê.
- **Bước 2 — Đối chiếu cơ chế mã nguồn & 7 giả thuyết nguyên nhân (`Shard 2`):**
  - **H1 (Hàng rào Wave & Head-of-Line Blocking):** Kế hoạch và coordinator thực thi theo barie wave (`Execute Wave 1 -> Wave 2 -> ...`), buộc mọi task sẵn sàng ở wave kế tiếp phải chờ tác tử chậm nhất wave trước (`mbair 4b098063` chờ straggler trung vị `162s`, tối đa `1,296s`); trong khi `dispatch_ready_waves` (`scripts/tdq_team.py:918`) là mã chết không có caller sản xuất.
  - **H2 (Ngũ giác kìm kẹp ở Coordinator — Serial Merge + Kill-Respawn Churn):** Coordinator ôm tuần tự từng nhánh `check -> rebase -> merge --no-ff -> rm worktree -> tick plan -> kill worker -> viết brief mới`. Thống kê thật trên `mbair` ghi nhận `96.0%` churn (`215/224` worker bị `kill`), tổng trễ `[done] -> brief kế` riêng ở `4b098063` mất `134.4 phút` (`53` lượt) và `19c6f9c8` mất `143.7 phút` (`53` lượt); trên Windows `last [done] -> coord` trung vị `67s`, trung bình `327s`.
  - **H3 (Tỷ lệ `tu_lam` quá cao `46.7%`):** `TIEN_TO_FILE_LUAT` (`scripts/tdq_team.py:93`) và `quyet_dinh_task` (`:579-596`) giữ mọi task chạm `skills/`, `hooks/`, `rules/`, `AGENTS.md`, `vung-khoa` (`29.7%`), `mcp` (`6.3%`) khiến `61.3%` task giữ là `file-luat`, cắt gãy mạch song song trên các dự án sửa quy trình/tài liệu luật.
  - **H4 (Trần cứng `TRAN_SONG_SONG = 4` & không refill slot):** Cả Python (`tdq_team.py:101,1164`) và Rust (`team_cmd.rs:29,1289`) khóa trần `4` nhánh và không tự điền bù ngay khi 1 slot vừa giải phóng trong lúc các slot khác vẫn chạy.
  - **H5 (TCAS AST Import & Hot-File khóa quá tay):** `detect_tcas_collision` (`tdq_team.py:659-688`, `team_cmd.rs:750-801`) phạt mọi cạnh `ast.Import`/`ImportFrom` sang wave sau kể cả khi hai task chỉ đọc cùng module hoặc không sửa hợp đồng công khai; đồng thời `_chia_dot_theo_phase` và rule `CONTRACT-DELTA` (`tdq_plan_scaffold.py:1041`) tạo thêm bậc nối tuần tự.
  - **H6 (Chi phí Worktree vòng đời ngắn & Xung đột `pre_tool_use.rs` vs `swarm-orchestration.md`):** Khi có `WORKTREE:`, `pre_tool_use.rs:1720-1724` ép Swarm worker về `Workspace: inherit` để dùng worktree git do `tdq team open` dựng/xóa từng cái một (`55` lần tạo-xóa worktree ở `4b098063`, `37` ở `19c6f9c8` + retry `.lock` 3 lần trong `_git`), vừa nặng I/O đĩa vừa làm lệch kỳ vọng `workspace:"branch"` trên các task nghiên cứu/đọc thuần hoặc file rời rạc.
  - **H7 (Phân rã Plan quá vụn & Chưa khai thác `native_swarm` / `run-workflow`):** Task plan chia thành nhiều P1..P5 nối `Cần:` dây chuyền (`86.7%` nguyên nhân lên đợt `>=2`), trong khi không tách bước đóng băng hợp đồng (`Interface Freeze`) trước rồi mở quạt rộng, và bỏ qua `tasks`/`n`, `fork` ấm, `channels`, P2P `author <-> verifier <-> integrator`, cũng như `run-workflow` DAG cho luồng đọc/kiểm định thuần.
- **Bước 3 — Phân tích nền tảng & SOTA (`Shard 3`):**
  - So sánh `native_swarm` vs `run-workflow` vs `tdq team` trên 8 trục (độ trễ khởi tạo, truyền ngữ cảnh, P2P, tái sử dụng ấm, chi phí bảng tin, xử lý lỗi/quota, khả năng kiểm soát git conflict, phù hợp với `build` vs `investigate`).
  - Đối chiếu bằng chứng SOTA: Critical-Path Ready-Queue scheduling, Merge Queue kiểu `Bors`/`Graphite`/`Trunk` (tách `integrator` + speculative batch check), Worktree Pool tái sử dụng, Contract-First decomposition, và đường cong giới hạn `4 -> 6/8 -> 10+` (`arxiv:2512.08296`, Anthropic, Cursor).
- **Bước 4 — Mô phỏng tái lập chỉ đọc (`Shard 4`):**
  - Đọc trực tiếp DAG (`Cần:`, `vung_file`, `quyet_dinh`, ước lượng `eNm`) của các plan lịch sử thật trong `docs/tdq/plan/*.md` kết hợp phân phối thời lượng đo thật (`t_task`, `[done]->coord` gap, `straggler`, `t_phat/kiem/hop`).
  - Mô phỏng discrete-event (`replay_sim.py`) 5 kịch bản: `M0` Baseline hiện tại (Wave-Barrier, `cap=4`, giữ `tu_lam` cũ, trễ merge/kill nối tuần tự); `M1` Ready-Queue Streaming (`cap=4`); `M2` Ready-Queue + nới trần `cap=6` & `cap=8`; `M3` Ready-Queue (`cap=6`) + Warm Worker Reuse + `integrator` pipeline (giảm churn & trễ coordinator); `M4` `M3` + Contract-First / tách `file-luat` doc-only + TCAS symbol-only. Xuất tỷ lệ tăng tốc, độ sử dụng worker đồng thời, số đợt hiệu dụng và ước lượng rủi ro xung đột merge.
- **Độ phức tạp:** Script mô phỏng chạy $O(V \cdot (V + E))$ theo số task mỗi plan ($V \le 30$), tổng thời gian chạy qua toàn bộ tập plan `< 2s`.
- **Ca góc hiểm:**
  - Nhật ký Swarm dài qua nhiều ngày có khoảng nghỉ qua đêm: tách riêng **active burst intervals** (ngưỡng nghỉ `> 30 phút` tính là phiên nghỉ giữa chừng) và báo cáo song song cả hai số đo `wall-clock` và `active-burst`.
  - Lệch schema giữa các phiên `docs/tdq/team/*.json` cũ và mới: chuẩn hóa bộ đọc chấp nhận cả hai khóa và kiểm chéo số lượng bản ghi khớp `100%`.
  - Truy vấn SSH `mbair` chậm hoặc đứt giữa chừng: chạy gom dữ liệu một lượt dạng script read-only lưu bộ nhớ tạm cục bộ dưới `artifacts/`, tôn trọng TCC không chạm `/Users/tdq/Documents`.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Quy trình hiện nay giống công trường bốn làn xe nhưng đặt barie thu phí sau từng chặng: một xe chậm khiến ba làn kia tắt máy chờ, xong chuyến lại thay tài xế mới, còn trưởng công trường tự tay đóng từng biên bản hợp nhất.
- **Thuật ngữ:**
  - `Hàng đợi sẵn sàng theo đồ thị phụ thuộc`: cơ chế giao ngay việc tiếp theo ngay khi các việc tiền đề của nó vừa hợp nhất xong, thay vì chờ cả đợt đóng lại.
  - `Tác tử ấm và tái sử dụng`: giữ tác tử ở trạng thái ngủ chờ miễn phí sau khi xong việc đầu để giao tiếp việc kế tiếp mà không phải tạo lại từ con số không.
  - `Tác tử tích hợp chạy gối đầu`: thành viên chuyên trách kiểm tra, tái căn chỉnh nhánh và hợp nhất liên tục để người điều phối rảnh tay phát việc mới.

## 4. Yêu cầu bắt buộc

- Không chỉnh sửa bất kỳ tệp mã sản phẩm nào; mọi tệp sinh ra chỉ nằm trong `docs/tdq/{brief,spec,plan,artifacts,research,qc,reports}/`.
- Giữ nguyên chuẩn ngôn ngữ `TDQ-Workflow`: mọi chuỗi/bảng số liệu phải truy vết được nguồn thật (`path:line`, `conv_id:seq`, lệnh đo hoặc URL công khai), không bịa số đo mô phỏng; hằng số đầu vào của `replay_sim.py` phải nạp trực tiếp từ số đo thật của `docs/tdq/timing.jsonl`, `docs/tdq/team/*.json` và log Swarm Windows/`mbair`.
- Che chắn tuyệt đối mọi thông tin nhạy cảm/mật khẩu/PIN (không để lọt bất kỳ chuỗi bí mật nào vào tài liệu, JSON hoặc board Swarm).
- Đảm bảo `0` tệp `.pyc` phát sinh trong `plugins/tdq-workflow-agy/` (luôn chạy Python với `PYTHONDONTWRITEBYTECODE=1` và `-B -X utf8`).

## 5. Ràng buộc & rủi ro

Các ràng buộc kiến trúc bắt buộc từ `docs/kien-truc.md`:
- Không chạm dòng luật nào trong `docs/kien-truc.md` — yêu cầu `work_kind=investigate` giữ nguyên toàn bộ mã nguồn `skills/`, `scripts/`, `hooks/`, `tests/` (`0` dòng thay đổi ngoài `docs/tdq/`).
- Chỉ `scripts/tdq_state.py` được cập nhật `docs/tdq/state.json` — mọi kịch bản phân tích và mô phỏng chỉ đọc `docs/tdq/`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Dữ liệu `mbair` có khoảng nghỉ người dùng chen giữa nhiều giờ làm méo độ song song trung bình | Đánh giá thấp quá mức độ song song lúc đang chạy thật | Tính đồng thời hai chỉ số: toàn thời gian tường (`wall-clock`) và cửa sổ hoạt động liên tục (`burst`, lọc khoảng lặng `> 30m`) |
| Mô phỏng `replay_sim.py` đơn giản hóa chi phí xung đột merge khi nới trần lên 6–8 | Kết quả speedup 8 luồng có thể quá lạc quan so với thực tế | Bổ sung hàm phạt xác suất rebase/xung đột theo mức trùng vùng thư mục và đường cong thực nghiệm từ dữ liệu SOTA, đề xuất mức tối ưu cân bằng thay vì chạy theo số luồng cực đại |
| Kết nối SSH `mbair` hoặc công cụ tìm web SOTA gặp gián đoạn tạm thời | Thiếu dữ liệu cho Shard 1 hoặc Shard 3 | Đã xác nhận `ssh mbair` thông suốt và thu thập được tóm tắt 6 phiên ở bước `analyze`; cache trích xuất đọc thuần vào `artifacts/` trước khi xử lý tiếp |
| Rò rỉ chuỗi nhạy cảm người dùng từng nhập trong khung chat | Vi phạm an toàn bảo mật tài liệu | Kiểm duyệt toàn bộ tệp markdown/JSON/HTML ở bước QC để chắc chắn `0` chuỗi nhạy cảm xuất hiện |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Phạm vi chỉ đọc & bảo mật | `git diff --name-only dev` chỉ chứa tệp dưới `docs/tdq/`; `0 .pyc` trong `plugins/tdq-workflow-agy/`; `0` bí mật/PIN rò rỉ | `0` tệp sản phẩm bị sửa, nhánh `research/2026-12-03-2228-swarm-wave-parallelism-rca` sạch | Hoàn nguyên ngay mọi tệp ngoài `docs/tdq/` nếu lỡ chạm trước khi QC PASS |
| Q2 | Độ phủ kiểm toán lịch sử đa máy (`Shard 1`) | Thống kê đủ `67/67` request `docs/tdq/team/*.json`, `222` dòng `timing.jsonl`, `6` phiên Swarm Windows và `6/6` phiên Swarm `mbair` kèm bóc tách sâu `4b098063` & `19c6f9c8` | Đã khớp sơ bộ `67` request (`46.7% tu_lam`, `64.1%` wave 1 task), `6` phiên `mbair` (`230` members, `96.0%` churn, `134.4m` + `143.7m` gap) | Bổ sung trích xuất cho bất kỳ phiên hoặc chỉ số bị thiếu trước bước tổng hợp |
| Q3 | Chứng minh nguyên nhân gốc trong mã nguồn (`Shard 2`) & SOTA (`Shard 3`) | Toàn bộ 7 giả thuyết `H1..H7` đều gắn `file:line` đã đọc trực tiếp trong Python/Rust/Rules + ma trận `native_swarm` vs `run-workflow` + tối thiểu 4 nguồn SOTA có URL | Đã định vị các neo lõi ở `tdq_team.py`, `team_cmd.rs`, `pre_tool_use.rs`, `tdq_bench.py`, `tdq_plan_scaffold.py` và 5 nguồn SOTA | Tự mở đọc lại vùng dòng còn thiếu hoặc chạy kiểm tra bổ sung nguồn web |
| Q4 | Mô phỏng tái lập chỉ đọc trên dữ liệu thật (`Shard 4`) | `replay_sim.py` chạy lại `exit 0` trong `< 10s`, so sánh đủ `M0..M4` qua trần `4`/`6`/`8` trên ít nhất 30 plan thật, mọi tham số đều trích từ dữ liệu đo thật | Hiện mới có `tdq_bench.py` mô phỏng công thức barie wave tĩnh theo 1 cấu hình cố định | Chuẩn hóa bộ nạp tham số từ `replay_results.json` và bổ sung test kiểm tra tính tái lập |
| Q5 | Hợp nhất chứng cứ & Kiến trúc đề xuất (`research`) | `evidence.jsonl` đạt `0` kết luận mồ côi; ma trận giải pháp cân bằng tốc độ/an toàn có tiêu chí tác động, rủi ro xung đột, khả năng giữ schema `v6` và lộ trình P0/P1/P2 | Chưa có tệp `evidence.jsonl` hay ma trận P0/P1/P2 | Bổ sung vòng ánh xạ lại từng khẳng định trong báo cáo về ID chứng cứ trong `evidence.jsonl` |
| Q6 | Chuẩn tài liệu & Archify Drill-Down HTML | `doc_lint.py` PASS (`0` lỗi R8/R10/R11/R14/R16/R18/R19) trên Spec & Report; `tdq_archify.py verify` trả `status=current` & qua `Richness Gate` cho Report HTML 4 tầng | Chưa tạo Report `.md`/`.html` cho yêu cầu hiện tại | Sửa tách Vùng 1/Vùng 2 và làm giàu sơ đồ `report-drilldown.json` tới khi đạt `0` vi phạm |

DoD: Hoàn tất đủ 8 đầu ra ở `§2`, đạt toàn bộ `Q1`–`Q6` (với `QC-I1..I4`), tái chạy được `replay_sim.py` cho ra cùng kết quả định lượng và xuất báo cáo 2 vùng kèm Archify Drill-Down HTML 4 tầng ở trạng thái `current`.

## 7. Câu hỏi còn mở

(Không có — toàn bộ phạm vi nguồn dữ liệu Windows/`mbair`, mục tiêu cân bằng tốc độ/an toàn, độ sâu báo cáo và mức QC `full` đã được chốt tại `docs/tdq/brief/2026-12-03-2228-swarm-wave-parallelism-rca.md` mục `## Hỏi đáp`.)
