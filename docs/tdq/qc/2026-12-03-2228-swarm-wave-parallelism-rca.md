# QC — Kiểm định Chất lượng Điều tra Song song Wave/Swarm trong `TDQ-Workflow`

- **Ngày kiểm định:** `2026-12-04`
- **Mã yêu cầu:** `2026-12-03-2228-swarm-wave-parallelism-rca` · **Lane:** `full` · **Work kind:** `investigate` · **Mức QC:** `full`
- **Kết luận cổng `T3.1` (`Q1`–`Q5`):** **PASS** (đủ 4 cổng `QC-I1..I4`, `0` lỗi `doc_lint`, `0` thay đổi mã sản phẩm, `0 .pyc`, `0` rò rỉ bí mật)

---

## 1. Bảng Kiểm Tra `QC-I1..I4`

| Cổng | Hạng mục kiểm chứng | Kết quả đo tươi | Trạng thái |
|---|---|---|---|
| **QC-I1** | Toàn vẹn chứng cứ `evidence.jsonl` & truy vết thẻ `[EV-S*]` | `60/60` bản ghi hợp nhất không trùng ID (`EV-S1-01..16`, `EV-S2-01..18`, `EV-S3-01..16`, `EV-S4-01..10`); đối chiếu `60/60` thẻ `[EV-S*]` trong `research/*.md` khớp `100%` (`0` thiếu, `0` mồ côi) | **PASS** |
| **QC-I2** | Kiểm chứng chéo độc lập (`path:line`, cache đa máy, mô phỏng tái chạy) | `6/6` điểm neo cốt lõi (`tdq_team.py:101,918`, `team_cmd.rs:29`, `pre_tool_use.rs:1720`, `tdq_bench.py:290`, `tdq_plan_scaffold.py:1041`) khớp trực tiếp trên đĩa; `mbair-history-cache.json` đủ `6/6` phiên `mbair` + `6/6` phiên Windows; `replay_sim.py` chạy lại trong `4.232s` cho đúng `280` plan (`3,253` task, `M4_cap6 = 1.447x`, `avg_conc = 0.910`) | **PASS** |
| **QC-I3** | Phản biện ngược, giới hạn phương pháp & đối chiếu chênh lệch | Đã bóc tách và ghi minh bạch `5` giới hạn thực nghiệm (mục `§3` bên dưới), gồm lệch khóa lồng `gap_constants` (`84.0s` vs `107.5s` làm kết quả `M3/M4` thiên về bảo thủ), chênh lệch biên `3` task phân loại (`1,409` vs `1,406` trên `3,253` task), mô hình phạt xung đột giả lập thay vì merge LLM thật, và ranh giới TCC `/Users/tdq/Documents` trên `mbair` | **PASS** |
| **QC-I4** | Phân loại `confidence`, phạm vi chỉ-đọc & bảo mật tài liệu | `59 Verified`, `1 Single-source` (`EV-S3-12`), `0` bịa nguồn; `git status --porcelain -- plugins hooks scripts skills tests .github` rỗng (`""`); `0` tệp `.pyc` & `0` `__pycache__` trong `plugins/tdq-workflow-agy/`; `0` rò rỉ chuỗi nhạy cảm/PIN qua toàn bộ tệp điều tra | **PASS** |

---

## 2. Kết Quả Từng Tiêu Chí DoD (`Q1`–`Q5`)

| # | Tiêu chí Spec `§6` | Lệnh / Bằng chứng chạy tươi | Kết quả |
|---|---|---|---|
| **Q1** | Phạm vi chỉ đọc (`0` chạm mã sản phẩm), `0 .pyc`, `0` bí mật/PIN | `dirty=""`, `pyc=0`, `pycache=0`, `secret_hits=[]` trên `brief`, `spec`, `plan`, `research`, và toàn bộ thư mục `artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/` | **PASS** |
| **Q2** | Độ phủ lịch sử đa máy (`Shard 1`) | `67/67` request `docs/tdq/team/*.json` (`779` task: `53.3% giao`, `46.7% tu_lam`, `64.1%` wave 1-task), `222` dòng `timing.jsonl`, `6/6` Swarm Windows (`104` mem, `79.6%` kill), `6/6` Swarm `mbair` (`245` mem, `96.7%` kill, đào sâu `4b098063` Burst 7 & `19c6f9c8`, đối chứng `7e4b3946` `avg_burst=1.835`) | **PASS** |
| **Q3** | Chứng minh `H1..H7` theo `path:line` (`Shard 2`) & đối sánh SOTA (`Shard 3`) | Đủ `H1..H7` xác minh trực tiếp trong Python & Rust (`TRAN_SONG_SONG=4`, `dispatch_ready_waves` 0 caller, `detect_tcas_collision`, `TIEN_TO_FILE_LUAT`, `pre_tool_use.rs:1720-1724`, `tdq_bench.py`), ma trận 8 trục `native_swarm` vs `run-workflow` vs `tdq team` và `>= 6` nguồn SOTA kèm URL (`arxiv:2512.08296`, `Graphite`, `Trunk`, `GitButler`, `Cursor`, `Anthropic`) | **PASS** |
| **Q4** | Mô phỏng tái lập `replay_sim.py` (`Shard 4`) | Chạy lại hoàn chỉnh `4.232s < 10s` (`exit 0`) qua `280` plan thật cho đủ `M0..M4` (`cap = 2..12`): `M0=1.000x`, `M1=1.076x`, `M2_cap6/8=1.074x`, `M3_cap6=1.231x`, `M4_cap6=1.447x` (`1.500x` trên `68` team-mapped, `1.68x–2.27x` trên `3` Swarm plan gần đây) | **PASS** |
| **Q5** | Hợp nhất `evidence.jsonl` & hồ sơ `research/*.md` | `60` dòng `evidence.jsonl` không trùng ID; `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` (`125 <= 500` dòng) đủ `H1..H7`, ma trận giải pháp và lộ trình `P0/P1/P2`, đạt `doc_lint.py` (`exit 0`) | **PASS** |

---

## 3. Phản Biện Ngược & Giới Hạn Cần Ghi Nhận Rõ (`QC-I3`)

1. **Hằng số `gap_constants` trong `replay_sim.py` mang tính bảo thủ hơn thực tế:** `replay_sim.py:80-83` tìm khóa phẳng trong `mbair-history-cache.json` nên rơi về `FALLBACK_CONSTANTS` (`blended_coord_gap_med_s = 84.0s`) thay vì đọc trường lồng `107.5s` của `Shard 1`. Nếu dùng đúng `107.5s`, mức cải thiện của `M3`/`M4` sẽ cao hơn nhẹ so với con số `1.231x` / `1.447x` đã công bố. Đã ghi rõ lưu ý này ở mục 1 & mục 8 của `research/*.md`.
2. **Sai khác ranh giới `3` task giữa `EV-S4-01` và `replay_results.json`:** Tổng vẫn khớp `3,253` task trên `280` plan (`1,406 giao / 1,137 vung-khoa` trong `replay_results.json` vs `1,409 / 1,134` khi mô tả ranh giới trong `EV-S4-01` — sai số `0.09%`, không làm thay đổi thứ hạng hay điểm gối `cap=6`).
3. **Ước lượng rủi ro xung đột trên đường cong `cap = 2..12` là hàm phạt rời rạc:** Tham số `dir_overlap` + xác suất rebase `8%..45%` * `55s` đo rủi ro cấu trúc từ thư mục cha trùng nhau rather than cho LLM sửa hợp nhất thật; tuy nhiên xu hướng bão hòa từ `cap=6` lên `8..12` (`<0.2%` thêm tốc độ nhưng `+45.3%` phạt xung đột) tương đồng chặt chẽ với nghiên cứu thực nghiệm của Cursor và `arXiv:2512.08296`.
4. **Ranh giới quyền đọc TCC trên `mbair`:** Theo đúng `Spec §1` và `Mặt LOẠI`, không truy cập `/Users/tdq/Documents` (`Operation not permitted`); do đó không đọc mã nguồn ứng dụng bên trong repo `Zed2CamDepth` mà phân tích trọn vẹn nhật ký điều phối/thành viên Swarm (`245` thành viên, `617` bài đăng) cùng cấu hình `~/.tdq/` trên `mbair`.
5. **Trạng thái `Q6` (Report & Archify HTML):** Được kiểm định ngay tại `T3.2` sau khi hoàn thiện Báo cáo 2 vùng và dựng Archify Drill-Down HTML 4 tầng (`tdq archify render` + `tdq archify verify` + `tdq_meta_gate.py`).
