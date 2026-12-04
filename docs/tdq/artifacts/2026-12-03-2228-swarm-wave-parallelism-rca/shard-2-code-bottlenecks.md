# Shard 2: Giải phẫu Mã nguồn Điều phối, Luật Chia đợt & Bằng chứng `H1..H7`

> Phạm vi: Kiểm toán đọc thuần các tệp điều phối Python, Rust hook/CLI, cấu hình và tài liệu kỹ năng của `TDQ-Workflow-Antigravity`. Toàn bộ trích dẫn `path:line` bên dưới đều được đọc trực tiếp từ mã nguồn hiện hành.

## 1. Tổng hợp Đối chiếu 7 Giả thuyết (`H1..H7`)

| Giả thuyết | Cơ chế gốc trong mã nguồn | Bằng chứng `path:line` | Tác động chính |
|---|---|---|---|
| **H1 — Hàng rào Wave & Mã chết Ready-Queue** | `chia_dot` khóa barie theo phase hoặc wave tĩnh; `lenh_cum`/`cmd_wave` suy ra barie `wave N < wave N+1` khi thiếu `Cần:`; `dispatch_ready_waves` có trong file nhưng **0 caller sản xuất**. | `scripts/tdq_team.py:599-615`, `711-741`, `918-940`, `1102-1184`; `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:834-900`, `1219-1314` | Phá vỡ luồng chạy liên tục; mọi task đợt sau bị kẹt chờ straggler chậm nhất đợt trước. |
| **H2 — Cổ chai Coordinator (Serial Merge + Kill-Respawn Churn)** | `lenh_hop`/`cmd_merge` bắt buộc clean tree, `rebase`, probe xung đột, chạy lại `Test:`, `merge --no-ff` tuần tự từng nhánh rồi `_thu_don`/`try_clean_worktree` xóa worktree + `branch -D`; rule ép `kill` sau khi land. | `scripts/tdq_team.py:1425-1444`, `1638-1756`; `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:1587-1610`, `1798-1944`; `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md:77,82` | Leader phải làm tuần tự mọi công đoạn kiểm tra/merge/dọn và xóa bỏ ngữ cảnh worker ấm. |
| **H3 — Tỷ lệ `tu_lam` cao do `TIEN_TO_FILE_LUAT` & `LY_DO_GIU`** | `quyet_dinh_task` ép mọi task chạm `skills/`, `hooks/`, `agents/`, `rules/`, `.claude/`, `.codex/`, `.agents/`, `CLAUDE.md`, `AGENTS.md` hoặc thiếu `Chạm:` / có `mcp` về `tu_lam`. | `scripts/tdq_team.py:81-94`, `579-596`; `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:44-47`, `709-732` | Các task sửa tài liệu skill/rule hoặc thiếu `Chạm:` bị gom hết về leader chạy tuần tự. |
| **H4 — Trần cứng `TRAN_SONG_SONG = 4` & Thiếu Streaming Refill** | Cả Python lẫn Rust khóa cứng trần 4 nhánh đồng thời (`dang_bay + phat >= 4`) và không tự điền slot khi 1 tác tử vừa hoàn tất trong lúc nhánh khác còn chạy. | `scripts/tdq_team.py:101,1164-1168`; `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:29,1289-1292`; `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md:72` | Độ song song tối đa bị chặn ở mức 4 và suy giảm mạnh về 1–2 ở đuôi mỗi wave. |
| **H5 — TCAS AST Import & Ràng buộc `CONTRACT-DELTA` / Hot File** | `detect_tcas_collision` đẩy task sang wave kế tiếp chỉ vì một file `import`/`from` file kia (kể cả đọc thuần, không đổi public signature); `check_wave` và `HOT FILE` serialization tạo thêm bậc nối. | `scripts/tdq_team.py:619-708`, `1037-1058`; `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:750-826`; `scripts/tdq_plan_scaffold.py:1041-1097`; `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md:83-84` | Nhiều task hoàn toàn độc lập về chữ ký vẫn bị tách wave giả tạo, làm phình tổng số đợt. |
| **H6 — Chi phí Worktree ngắn hạn, Lock Poll & Xung đột `pre_tool_use.rs`** | `open` tạo mới branch+worktree+NTFS junction mỗi task, không có pool; `lock.rs` poll 5ms và `_git`/`run_git_raw` retry `.lock` 3 lần; đặc biệt `pre_tool_use.rs:1720-1724` ép `Workspace: inherit` khi prompt có `WORKTREE:`. | `scripts/tdq_team.py:1194-1201`, `1454-1525`; `hooks/rust/tdq-dispatch/src/lock.rs:32-87`; `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1707-1725`, `1956-1958`; `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:1520-1548`, `1637-1641` | I/O tạo-xóa worktree lặp lại nhiều lần, phát sinh cạnh tranh `.lock` và trễ hook Python delegation. |
| **H7 — Phân rã Plan nối đuôi & Mô hình `tdq_bench.py` phạt chia wave** | Công thức `tdq_bench.py` cộng cố định `t_phat + t_kiem + t_hop` vào mỗi wave nhân với `he_so_agent = 1.5`, trong khi `plan-template.md` ràng buộc thứ tự phase là thứ tự phụ thuộc. | `scripts/tdq_bench.py:16-18`, `257-313`, `716-747`; `plugins/tdq-workflow-agy/skills/tdq-plan/SKILL.md:17-21`; `plugins/tdq-workflow-agy/skills/tdq-plan/references/plan-template.md:40-41` | Plan chia nhiều wave nhỏ chịu chi phí cố định lặp lại lớn hơn lợi ích song song, khiến `main` thắng trên benchmark. |

---

## 2. Phân tích Chi tiết Từng Cơ chế trong Mã nguồn

### 2.1. H1 — Hàng rào Wave & Chứng minh `dispatch_ready_waves` là Mã chết

1. **Phân đợt tĩnh (`chia_dot`)**:
   - Tại `scripts/tdq_team.py:599-615`, `chia_dot()` kiểm tra `doc_phu_thuoc(tasks)`:
     - Nếu không có task nào khai báo `Cần:`, hàm rơi về `_chia_dot_theo_phase()` (`scripts/tdq_team.py:730-741`), xếp nối tiếp từng Phase (`nen += max(tasks_theo_dot.keys(), default=0)`), tạo barie cứng giữa các Phase.
     - Nếu có `Cần:`, `_chia_dot_theo_phu_thuoc()` (`scripts/tdq_team.py:711-727`) gán số đợt tĩnh qua `_dot_som_nhat()` (`scripts/tdq_team.py:692-708`).
2. **Rào chắn lúc phát việc (`lenh_cum` / `wave`)**:
   - `_tien_quyet()` (`scripts/tdq_team.py:1102-1112`) quy định: khi plan thiếu `Cần:`, mọi task có `dot` lớn hơn bị khóa sau toàn bộ task có `dot` nhỏ hơn (`dot_theo_task.get(khac, 0) < dot_theo_task.get(ma, 0)`).
   - `lenh_cum()` (`scripts/tdq_team.py:1127-1184`, ánh xạ lệnh `wave` tại `:3201`) sắp xếp các task chưa xong theo critical-path `b_level()` (`:547-572`), nhưng chỉ xuất một danh sách `Ready:` tĩnh cho lượt gọi hiện tại; khi 1 nhánh chạy xong sớm, không có cơ chế tự động đẩy tiếp task kế tiếp nếu leader chưa hợp nhất và gọi lại `wave`.
3. **Chứng minh `dispatch_ready_waves` có 0 caller sản xuất**:
   - `scripts/tdq_team.py:845-940` định nghĩa `prioritize_tasks()` (`:845-866`), `_pack_ready_waves()` (`:899-915`) và `dispatch_ready_waves()` (`:918-940`) với `OLDEST_DISPATCH_SHARE = 4` (`:103`) để lọc `blocked_by` đã thỏa mãn và chống starvation theo 3 tier FIFO.
   - Quét toàn bộ `scripts/`, `hooks/`, `plugins/` và `tests/` cho thấy **không có bất kỳ caller sản xuất nào** gọi `dispatch_ready_waves` hoặc `prioritize_tasks`: mọi tham chiếu ngoài chính định nghĩa tại `scripts/tdq_team.py:845,918,934` (và bản sao `plugins/tdq-workflow-agy/scripts/tdq_team.py`) chỉ nằm trong bộ kiểm thử đơn vị `tests/test_tdq_queue.py:41-242`.

### 2.2. H2 — Cổ chai Hợp nhất Tuần tự & Vòng đời `kill` Worker

1. **Trùng lặp kiểm tra và hợp nhất tuần tự**:
   - `lenh_kiem()` (`scripts/tdq_team.py:1638-1663`) chạy `git merge-tree` (`_do_xung_dot` tại `:1535-1541`) và chạy lệnh `Test:` trong worktree (`_kiem_test_cua_task` tại `:1613-1635`).
   - Sau đó khi leader gọi `lenh_hop()` (`scripts/tdq_team.py:1688-1756`), hàm lại:
     1. Chặn nếu working tree chính có file tracked bị sửa (`_thay_doi_da_theo_doi` tại `:1699-1704`).
     2. Chạy `_rebase_len_tich_hop()` (`:1666-1685`, gọi ở `:1708`) trong worktree của task.
     3. **Chạy lại** `_do_xung_dot()` (`:1718`) và **chạy lại toàn bộ** `_kiem_test_cua_task()` (`:1730`), nhân đôi chi phí kiểm thử mỗi nhánh nếu leader đã chạy `check` trước theo đúng `build-quality.md:76`.
     4. Thực thi tuần tự `git merge --no-ff` vào nhánh tích hợp (`:1740-1741`).
     5. Gọi ngay `_thu_don()` (`:1425-1444`, gọi ở `:1750`) để xóa thư mục worktree (`git worktree remove`) và xóa nhánh (`git branch -D`).
2. **Quy tắc ép `kill` worker thay vì tái sử dụng ấm**:
   - `plugins/tdq-workflow-agy/skills/tdq-deep/references/swarm-orchestration.md:77,82` và `.agents/rules/swarm-model-policy.md:19` yêu cầu concurrent writers dùng `workspace: "branch"`, coordinator land commit trước rồi gọi `swarm{action:"kill"}` (xóa luôn worktree). Chuỗi này biến mọi task thành chu kỳ `spawn -> code -> check -> merge -> kill`, làm mất toàn bộ ngữ cảnh ấm và tạo độ trễ điều phối ở mỗi lần phát việc mới.

### 2.3. H3 — Ngưỡng giữ việc `tu_lam` & `TIEN_TO_FILE_LUAT`

- `LY_DO_GIU` (`scripts/tdq_team.py:81-90`) chỉ cho phép 5 lý do đóng để giữ task cho leader: `phu-thuoc`, `vung-khoa`, `mcp`, `file-luat`, `hop-dong`.
- `TIEN_TO_FILE_LUAT` (`scripts/tdq_team.py:93-94`) liệt kê cứng 9 tiền tố/tệp: `("skills/", "hooks/", "agents/", "rules/", ".claude/", ".codex/", ".agents/", "CLAUDE.md", "AGENTS.md")`.
- Trong `quyet_dinh_task()` (`scripts/tdq_team.py:579-596`):
  - `task.can_mcp` -> `("tu_lam", "mcp")` (`:581-582`).
  - `not task.vung_file` -> `("tu_lam", "vung-khoa")` (`:583-584`).
  - `any(_la_file_luat(d) for d in task.vung_file)` -> `("tu_lam", "file-luat")` (`:585-586`). Luật này không phân biệt giữa sửa mã hook thực thi (`hooks/rust/...`) với sửa tài liệu markdown thuần (`skills/.../*.md` hay `rules/...`), nên mọi task chạm tài liệu quy trình đều bị đẩy về leader làm tuần tự.
  - Nếu plan không khai `Cần:`, mọi task có tham chiếu tới mã task chưa xong trong nội dung văn bản bị giữ là `("tu_lam", "phu-thuoc")` (`:591-595`).

### 2.4. H4 — Trần `TRAN_SONG_SONG = 4`

- `TRAN_SONG_SONG = 4` được hardcode ở cả Python (`scripts/tdq_team.py:101`) và Rust (`hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:29`), đồng thời ghi cứng trong `plugins/tdq-workflow-agy/skills/tdq-deep/references/build-quality.md:72` (`cap 4 concurrent branches`).
- Tại `scripts/tdq_team.py:1164-1168` (`lenh_cum`) và `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs:1289-1292` (`cmd_wave`), mọi task sẵn sàng vượt ngưỡng `len(dang_bay) + len(phat) >= 4` bị đưa vào danh sách `WAITING FOR A SLOT`. Ngay cả các task chỉ đọc/nghiên cứu (`worktree_required: false`) vẫn bị tính chung vào `dang_bay + phat` nếu mang `[>]` (`da_giao`).

### 2.5. H5 — Dương tính giả từ TCAS AST Import, `CONTRACT-DELTA` & Hot File

1. **TCAS AST Import (`detect_tcas_collision`)**:
   - `extract_ast_imports()` (`scripts/tdq_team.py:619-641`) duyệt toàn bộ `ast.Import` và `ast.ImportFrom` trong file `.py`, trích xuất tên top-level và dotted module.
   - `detect_tcas_collision()` (`scripts/tdq_team.py:659-689`) kiểm tra giao giữa tập import của `task_b` với tên module của `task_a` và ngược lại (`675-688`). Bất kỳ khớp tên module nào — kể cả **chỉ import để đọc hằng số/kiểu dữ liệu không đổi** hay các task không hề thay đổi public signature — đều bị coi là `TCAS AST collision`, khiến `_dot_som_nhat()` (`:699-706`) đẩy `dot += 1` sang wave sau.
   - Trong Rust (`team_cmd.rs:750-801`), `extract_py_imports()` dùng bộ quét prefix dòng `import ` / `from ` nên tạo hành vi chặn tương tự.
2. **Ràng buộc Plan Checker & Hot File**:
   - `scripts/tdq_plan_scaffold.py:1041-1097` (`check_wave`) chặn cứng mọi cặp task cùng wave có giao `CONTRACT-DELTA` (`_check_parallel_deltas` `:1041-1056`) và chặn mọi cặp `Produces`/`Consumes` nếu không có `Cần:` bắc cầu (`_check_producer_consumer_pair` `:1059-1074`).
   - `_file_nong()` (`scripts/tdq_team.py:1046-1058`), `build-quality.md:74` và `plan-template.md:83-84` yêu cầu mọi file được `>= 2` task khai báo trong `Chạm:` phải tách lên đợt sớm hoặc gán một chủ ghi duy nhất.

### 2.6. H6 — Worktree Churn, Lock Overhead & Luật `pre_tool_use.rs`

1. **Không có Worktree Pool & NTFS Junction Overhead**:
   - Mỗi lần gọi `lenh_mo`/`cmd_open` (`scripts/tdq_team.py:1485-1525`, `team_cmd.rs:1651-1697`) đều chạy `git branch`, `git worktree add`, ghi `docs/tdq/worktrees.json` + `worktrees.md` và tạo NTFS junction cho `.venv`/`node_modules` (`_tao_ntfs_junction_sharing` `:1454-1482`, `create_ntfs_junctions` `team_cmd.rs:1625-1644`). Ngay sau `merge`, worktree bị xóa sạch.
2. **Chi phí `.lock` & Sidecar Lock Polling**:
   - `_git()` (`scripts/tdq_team.py:1194-1201`) và `run_git_raw()` (`team_cmd.rs:1328-1346`) phải bọc vòng retry 3 lần (`150ms * (attempt + 1)`) để né xung đột `.git/index.lock` và `worktree` khi nhiều lệnh git chạy sát nhau.
   - `hooks/rust/tdq-dispatch/src/lock.rs:32-87` (`acquire_sidecar_lock`) dùng vòng lặp `poll_interval = 5ms` cho `cmd_assign` (2000ms tại `team_cmd.rs:1074`), `cmd_blackboard` và `cmd_evidence` (5000ms tại `team_cmd.rs:2938,3013,3062,3077`).
3. **Cưỡng chế `Workspace: inherit` & Hook Delegation trong `pre_tool_use.rs`**:
   - `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:1707-1718` chặn `swarm{action:"add"}` trong `phase == "implement"` nếu `implement_mode != "subagent"`.
   - `pre_tool_use.rs:1719-1725`: khi prompt chứa `WORKTREE:` mà tham số `Workspace` là `"branch"` hoặc `"share"`, trên host `HostKind::Agy` (`:1721-1722`) hook **tự động ghi đè `Workspace` thành `"inherit"`** (trên host khác trả `deny_with_block` tại `:1724`). Điều này buộc Swarm worker chạy trên worktree do `tdq team open` dựng thủ công (thay vì clone cô lập native của `swarm`), nhưng lại xung đột nhận thức với tài liệu `swarm-orchestration.md:77,80-81` vốn yêu cầu concurrent writers dùng `workspace: "branch"` và cảnh báo mất `docs/tdq/` chưa track.
   - Ngoài ra, tại `pre_tool_use.rs:1956-1958`, mọi thao tác sửa tệp của subagent hoặc sửa code ngoài `docs/` khi `implement_mode == "subagent"` đều bị đẩy về `RouteOutcome::DelegatePython` ở luồng legacy.

### 2.7. H7 — Mô hình Toán học `tdq_bench.py`, Parity & Giới hạn `state schema v6`

1. **Công thức Wave-Barrier của `tdq_bench.py` (`:16-18`, `257-313`, `716-747`)**:
   - `T_main = n * t_task + n * t_tick` (`:285`).
   - `T_team = phi_dot + tong_max + t_don + chen` (`:296`), trong đó:
     - `tong_max = sum(t_task * he_so_agent for _ in dot)` (`:288-289`).
     - `phi_dot = sum(t_phat + t_kiem + _wave_t_hop(wave_tasks, hs) for wave_tasks in dot.values())` (`:290-293`), với `_wave_t_hop` (`:257-261`) chỉ bằng `0.0` khi **toàn bộ** task trong wave có `worktree_required is False`.
     - `chen = max(0.0, len(tu_lam) * t_task - tong_max)` (`:295`).
   - Hệ quả: cứ tách thêm 1 wave là toàn bộ hệ thống trả thêm 1 lần `t_phat + t_kiem + t_hop` cộng thêm `t_task * he_so_agent` (mặc định `he_so_agent = 1.5` tại `tdq-plan/SKILL.md:21`), đẩy điểm hòa vốn (`lenh_quet`, `:716-747`) lên cao mỗi khi plan bị phân mảnh thành nhiều wave nhỏ.
2. **Đối xứng Python ↔ Rust (`Parity`)**:
   - `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs` sao chép 1:1 gần như toàn bộ cơ chế nghẽn của `scripts/tdq_team.py`: `TRAN_SONG_SONG=4` (`:29`), `TIEN_TO_FILE_LUAT` (`:44-47`), `quyet_dinh_task` (`:709-732`), `detect_tcas_collision` (`:780-801`), `chia_dot` (`:834-900`), `cmd_wave` (`:1219-1314`), `cmd_open` (`:1651-1697`), `cmd_check` (`:1798-1828`), `cmd_merge` (`:1845-1944`), `cmd_clean` (`:2137-2186`) và 3x `.lock` retry (`:1328-1346`). Do đó mọi cải tiến lập lịch/merge sau này bắt buộc phải đồng bộ cả hai phía Python và Rust CLI.
3. **Giới hạn của `state schema v6` & Cổng chuyển pha**:
   - `scripts/tdq_state.py:41,314` và `hooks/rust/tdq-dispatch/src/cli/state_cmd.rs:1,506,679-692` khóa `schema_version == 6` và `VALID_MODES = ("main", "subagent", "codex")`. `swarm-orchestration.md:19` và `pre_tool_use.rs:1707-1718` bắt buộc dùng `implement_mode = "subagent"` để chạy `/swarm` mà không phá schema v6.
   - `state_cmd.rs:218-231` (`ROW_IMPL_SUBAGENT`) quy định rõ vòng lặp wave-by-wave ("merging one wave before releasing the next"), còn `check_worktree_open()` (`state_cmd.rs:1520-1548`, `1637-1641`) và `_chan_worktree_con_mo()` (`tdq_state.py:3760-3761`) chặn chuyển sang `phase=qc` chừng nào `docs/tdq/worktrees.json` còn dòng `"mo"`.
