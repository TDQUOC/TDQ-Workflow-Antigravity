# Shard 1 — Pháp y Lịch sử Đa máy (`docs/tdq/`, Swarm Windows & Swarm `mbair`)

Tài liệu này tổng hợp kiểm toán định lượng trên toàn bộ dấu vết thực thi lịch sử của `TDQ-Workflow`: `67` request trong `docs/tdq/team/*.json` (loại trừ tệp hiện hành `2026-12-03-2228-*`; tính cả tệp hiện hành là `68`), `222` bản ghi `docs/tdq/timing.jsonl`, `6` phiên Swarm cục bộ trên Windows và `6/6` phiên Swarm trên máy `mbair` (dữ liệu chuẩn hóa lưu tại [mbair-history-cache.json](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/mbair-history-cache.json)).

---

## 1. Phân rã Quyết định Giao/Giữ & Phân mảnh Đợt (`docs/tdq/team/*.json`)

Trên tập `67` request lịch sử đã hoàn tất trong `docs/tdq/team/*.json` (`779` task):

- **Tỷ lệ giao worker (`giao`) vs tự làm (`tu_lam`):** chỉ `415/779` task (`53.3%`) được `giao`; có tới `364/779` task (`46.7%`) bị giữ lại `tu_lam` `[EV-S1-01]`.
- **Nguyên nhân giữ `tu_lam` (`ly_do`, `n=364`):**
  - `file-luat`: `223` task (`61.3%`) — chi phối áp đảo do chạm các tệp luật/skill/hook/script.
  - `vung-khoa`: `108` task (`29.7%`) — vùng file trống hoặc khóa phạm vi ghi.
  - `mcp`: `23` task (`6.3%`).
  - `phu-thuoc`: `7` task (`1.9%`).
  - `hop-dong`: `3` task (`0.8%`).
- **Phân mảnh thành nhiều đợt (`wave` / `dot`):** tổng cộng `443` wave qua `67` request, trong đó `284/443` wave (`64.1%`) chỉ có **1 task duy nhất** (`avg = 1.76`, `median = 1`, `max = 15` task/wave). Tới `429/779` task (`55.1%`) bị đẩy sang `dot >= 3` (chỉ `350` task = `44.9%` nằm ở `dot 1–2`), và `64/67` request (`95.5%`) kéo dài từ `3` wave trở lên `[EV-S1-02]`.

---

## 2. Phân rã Thời gian Theo Pha (`docs/tdq/timing.jsonl`, `n=222`)

Trên `222` bản ghi ở `docs/tdq/timing.jsonl`:

| Pha | Số bản ghi (`n`) | Trung vị (`s`) | Trung bình (`s`) | `p95` (`s`) | Nhận xét |
|---|---:|---:|---:|---:|---|
| `analyze` | 199 | 565.0 | 1909.8 | 4304.0 | Trinh sát mã nguồn & bối cảnh |
| `spec` | 159 | 471.0 | 2330.7 | 4960.0 | Viết & duyệt đặc tả |
| `plan` | 155 | 513.0 | 4306.9 | 11201.0 | Chia wave & khóa hợp đồng |
| `implement` | 177 | 1321.0 | 5919.2 | 20340.0 | Pha thực thi nặng nhất |
| `qc` | 153 | 538.0 | 3265.5 | 5187.0 | Kiểm định nối tiếp sau `implement` |
| `report` | 165 | 973.0 | 6132.3 | 24939.0 | Báo cáo + Archify HTML |
| `idle` | 221 | 311.0 | 13234.9 | 75990.0 | Cổng duyệt người dùng / chờ giữa pha |
| **Tổng tường đồng hồ** | **222** | **7401.5** | **31334.4** | **163217.0** | Lệch phải rất mạnh ở các phiên dài |

Ba request gắn luồng `/swarm` ghi nhận đầy đủ trong `timing.jsonl` `[EV-S1-03]`:
- `2026-12-01-1546-restore-tdq-core-behavior`: tổng `35214.0s` (`implement=3588.0s`, `plan=18216.0s`, `qc=2401.0s`, `report=759.0s`).
- `2026-12-02-1329-tdq-desktop-multi-mcp`: tổng `103937.2s` (`idle=97751.2s`, `implement=1461.0s`, `qc=1566.0s`, `report=1855.0s`).
- `2026-12-03-1818-tdq-swarm-integration`: tổng `13356.7s` (`analyze=2057.0s`, `spec=760.0s`, `plan=1469.0s`, `implement=1460.0s`, `qc=2029.0s`, `report=5581.7s`).

---

## 3. Kiểm toán 6/6 Phiên Swarm trên `mbair` (Tách `wall-clock` vs `active burst`)

### 3.1 Phương pháp tách `wall-clock` vs `active burst`
Trong các phiên kéo dài nhiều request liên tiếp qua đêm (như `4b098063` và `19c6f9c8`), khoảng nghỉ chờ người dùng hoặc nghỉ đêm kéo dài nhiều giờ khiến trung bình song song trên toàn bộ `wall-clock` bị méo xuống giả tạo. Vì vậy, mọi phép đo độ song song được tách rõ thành hai thước đo:
1. **`wall-clock`**: toàn bộ khoảng từ bài đăng `#1` đến bài cuối cùng trên `board.jsonl`.
2. **`active burst` (`gap <= 30m`)**: cắt phiên thành các cụm hoạt động liên tục bất cứ khi nào khoảng cách giữa hai bài đăng liên tiếp `> 1800s`, đồng thời cắt gọn khoảng hoạt động worker vào đúng biên `[bt0, bt1]` của từng burst để tính `avg_active_burst` chính xác `[EV-S1-04]`.

### 3.2 Bảng tổng hợp 6 phiên Swarm trên `mbair` (múi giờ `+07:00`)

Tổng cộng trên `mbair`: `245` thành viên (`6` `coordinator`, `239` worker), `617` bài đăng, `231/239` worker bị `kill` (`96.7%` churn `kill`-rồi-tạo-mới), `14` thành viên còn `alive`. `245/245` thành viên có `workspace_mode="inherit"` trong `members.json`, nhưng `4b098063` (`56`) và `19c6f9c8` (`46`) đã tạo thủ công tổng cộng `102` nhánh git worktree `tdq/2026-*` được ghi nhận trong `board.jsonl` `[EV-S1-05]`.

| `conv_id` | Tiêu đề | Khoảng thời gian (`+07`) | `wall` / `burst` (`h`) | Bursts | Bài đăng | Thành viên (`kill`/`alive`) | Đỉnh (`peak`) | TB `wall` / `burst` |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `4b098063-9517-4d98-a2c9-c19e36a475c6` | ZED 2 + TRON 2A Full-Data Recording Feasibility | `12-02 15:41:56`..`12-03 23:10:40` | 31.48 / 12.62 | 7 | 248 | 104 (102 / 2) | 5 | 0.347 / 0.866 |
| `19c6f9c8-a060-4c3e-a628-25c865af1dcd` | LimX TRON 2 Web Control & 3D Sim | `12-02 15:51:38`..`12-03 23:50:11` | 31.97 / 14.48 | 8 | 273 | 105 (103 / 2) | 4 | 0.496 / 1.095 |
| `f01ec7cf-726a-4e80-917a-2fb520b86248` | FreeDisplay virtual display & security audit | `12-03 11:01:45`..`13:46:45` | 2.75 / 1.45 | 2 | 40 | 17 (15 / 2) | 3 | 0.615 / 1.169 |
| `19927e69-da1e-46a6-b7b6-42f311656dc6` | TRON 2 Camera, Depth & Head Protocol Research | `12-03 20:38:32`..`21:48:09` | 1.16 / 1.16 | 1 | 22 | 10 (8 / 2) | 3 | 0.722 / 0.722 |
| `7e4b3946-77ba-44b1-a020-0c30be874864` | OAK-D Lite Session Record & Replay | `12-03 11:34:40`..`12:35:42` | 1.02 / 1.02 | 1 | 26 | 4 (0 / 4) | 2 | 1.835 / 1.835 |
| `6569c8cd-2e21-4294-bd4c-a1148ebdab4e` | TRON 2 touch and weight sensing research | `12-03 13:39:48`..`13:54:20` | 0.24 / 0.24 | 1 | 8 | 5 (3 / 2) | 3 | 2.212 / 2.212 |

Phân bố model trên `245` thành viên `mbair`: `gemini-4-hydrogen-xhigh` (`133`), `gemini-4-hydrogen-high` (`71`), `gemini-4-neon-high` (`27`), `gemini-4-neon-xhigh` (`9`), `gemini-4-carbon-low` (`5`) — tức dòng `Hydrogen` chiếm `204/245` (`83.3%`).

### 3.3 Đào sâu `4b098063` (ZED 2 + TRON 2A) và Burst 7
Phiên `4b098063` phản ánh đúng kịch bản nghẽn đa tầng ở quy mô dài hơi `[EV-S1-06]`:
- **Tái tạo worker liên tục & cụm đơn lẻ:** `70` cụm giao việc (`spawn_clusters`, nhóm các `brief` cách nhau `<= 60s`), trong đó `53/70` cụm (`75.7%`) chỉ giao **1 worker**, chỉ `17` cụm có `>= 2` worker (tối đa `5`), `102/103` worker bị `kill` (chỉ còn `coordinator` và `monitor`).
- **7 active bursts:**
  - Burst 1 (`#1..#16`, `2993s`): `5` worker, `peak=2`, `avg=1.298`.
  - Burst 2 (`#17..#44`, `2967s`): `12` worker, `peak=4`, `avg=1.216`.
  - Burst 3 (`#45..#88`, `8645s`): `16` worker, `peak=4`, `avg=0.885` — xuất hiện straggler cực lớn ở `m2-w2-*` (`m2-w2-webui` xong sau `144s` lúc `00:34:30`, còn `m2-w2-l2ai` kéo dài `1442s` tới `00:56:06`, `straggler_spread = 1296s`).
  - Burst 4 (`#89..#137`, `8962s`): `20` worker, `peak=5`, `avg=0.979`.
  - Burst 5 (`#138..#182`, `8087s`): `21` worker, `peak=4`, `avg=0.868`.
  - Burst 6 (`#183..#207`, `4438s`): `10` worker, `peak=3`, `avg=0.689`.
  - Burst 7 (`#208..#248`, `20:34:49..23:10:40`, `9351s = 2.60h`): `18` worker, `peak=3`, `avg=0.571` (`[EV-S1-07]`):
    - Cụm nghiên cứu `#208..#210` (`20:34:49..52`): `rec-stereo-analyst` xong sau `110s` (`20:36:39`), `rec-storage-analyst` sau `154s` (`20:37:26`), nhưng `rec-pose-tron2-analyst` kéo dài tới `20:42:41` -> `straggler_spread = 362s`.
    - Chuỗi 4 cổng tuần tự đơn worker `#214..#224` (`rec-arch-critic`, `rec-spec-reviewer`, `rec-spec-reviewer-v11`, `rec-plan-auditor`) kẹp giữa các pha tổng hợp/duyệt của coordinator.
    - Cụm thực thi `w1` (`#226..#228`, `22:15:43..47`): `w1-t12` xong lúc `22:18:49` (`184s`), `w1-t11` xong lúc `22:19:39`, `w1-t13` xong lúc `22:21:24` (`straggler_spread = 155s`). Ở đợt này coordinator thử gối đầu: gọi `w2-t21` sau `w1-t11` `78s` (`22:20:57`), `w2-t22` sau `w1-t13` `53s` (`22:22:17`), `w4-t42` sau `w2-t22` `61s` (`22:25:58`), `w3-t31` & `w3-t32` sau `w4-t42` `5-6s` (`22:30:08..09`), `w4-t41` sau `w3-t31` `128s` (`22:37:36`), `w5-t51` sau `w4-t41` `66s` (`22:42:40`), rồi nghỉ `712s` trước `rec-qc-auditor` (`22:58:26`). Tuy vậy độ tận dụng trung bình toàn Burst 7 vẫn chỉ đạt `0.571` worker do các cổng phân tích/spec/QC chạy nối tiếp.
- **Độ trễ điều phối và straggler trên `4b098063`:** `straggler_spread` (`n=17`) trung vị `168.0s` (`mean=235.7s`, `p95=392.0s`, `max=1296.0s`); khoảng trống chuyển cụm `impl_wave_gaps_le30m` (`n=24`) tổng `3104.0s` (`51.7m`, trung vị `72.5s`, `mean=129.3s`); độ trễ `[done] -> brief` tiếp theo (`n=54`, `<=10m`) tổng `8132.0s` (`135.5m`, trung vị `84.0s`, `mean=150.6s`, `p95=435.0s`) `[EV-S1-08]`.

### 3.4 Đào sâu `19c6f9c8` (LimX TRON 2 Web Control & 3D Sim) và Đối chứng Tái sử dụng Ấm `7e4b3946`
- **`19c6f9c8`** (`31.97h` wall / `14.48h` burst qua `8` burst): `105` thành viên (`103` bị `kill`), `74` cụm (`50` cụm 1-worker = `67.6%`, `24` cụm đa worker, tối đa `4`), `peak=4`, `avg_active_burst=1.095`. Độ trễ `[done] -> brief` (`n=59`, `<=10m`) tổng `9548.0s` (`159.1m`, trung vị `130.0s`, `mean=161.8s`, `p95=429.0s`). `straggler_spread` (`n=24`) trung vị `113.0s`, `p95=901.0s` `[EV-S1-09]`.
- **Đối chứng tái sử dụng ấm `7e4b3946` (OAK-D Lite):** chỉ dùng `4` thành viên (`1` coordinator + `2` worker nghiên cứu/kiến trúc + `1` monitor), `0` bị `kill`, hai worker `code-analyst` và `format-architect` được giữ ấm (`waiting`) tái sử dụng `6` bài đăng/worker suốt `1.02h`, đưa `avg_active_burst` lên `1.835` trên đỉnh `peak=2` (`91.8%` hiệu suất lấp khe), không tốn chi phí hồi sinh ngữ cảnh `[EV-S1-10]`.

---

## 4. Kiểm toán 6 Phiên Swarm trên Windows (`C:/Users/admin/.gemini/antigravity/brain/*/.system_generated/swarm/`)

Tổng cộng trên Windows: `104` thành viên (`6` coordinator, `98` worker), `350` bài đăng, `78/98` worker bị `kill` (`79.6%` churn), `26` thành viên còn `alive`, `26` worker có dấu hiệu tái sử dụng (`>1` bài đăng hoặc `>1` `[done]`), phân bố `workspace_mode`: `77` `inherit` và `27` `branch` (`15` ở `abe6cf12`, `12` ở `cf30e819`) `[EV-S1-11]`.

| `conv_id` | Tiêu đề | `wall` / `burst` (`h`) | Bài đăng | Thành viên (`kill`/`alive`/reused) | `workspace` (`inh`/`br`) | Đỉnh (`peak`) | TB `wall` / `burst` |
|---|---|---:|---:|---:|---:|---:|---:|
| `04215513-57ad-4a5a-a81d-dbf1cb50df48` | Web AR Sa Bàn Tàu C235 | 29.84 / 5.44 | 107 | 31 (28 / 3 / 8) | 31 / 0 | 6 | 0.383 / 2.102 |
| `7ab83ebe-7de4-4ff0-b469-fcac7c6b292a` | Nghiên cứu chuẩn Recap cuộc họp | 0.53 / 0.53 | 13 | 7 (5 / 2 / 1) | 7 / 0 | 3 | 1.655 / 1.655 |
| `abe6cf12-94b6-46ba-83f6-eef084b8cc15` | TDQ Swarm Wave Parallelism & Speed RCA | 58.90 / 6.64 | 158 | 40 (31 / 9 / 10) | 25 / 15 | 7 | 0.290 / 2.576 |
| `cf30e819-3703-4e13-978a-a4fa27c94760` | DLSS 5 Neural Rendering 30fps | 1.72 / 1.72 | 40 | 16 (14 / 2 / 4) | 4 / 12 | 4 | 1.040 / 1.040 |
| `f98a7088-8fce-4281-8c0f-4aeea50f7ac1` | OAK-D Lite stable depth calibration & default preset | 0.91 / 0.91 | 26 | 6 (0 / 6 / 3) | 6 / 0 | 4 | 2.527 / 2.527 |
| `f9e21752-8c77-4294-bd4c-a1148ebdab4e` | Phân tích trục Web – QR – Onsite (Research & Họp) | 0.10 / 0.10 | 6 | 4 (0 / 4 / 0) | 4 / 0 | 2 | 1.285 / 1.285 |

Đáng chú ý trên Windows: hai phiên `04215513` (`peak=6`, `avg_burst=2.102`) và `abe6cf12` (`peak=7`, `avg_burst=2.576`) cùng `f98a7088` (`0` kill, `avg_burst=2.527`) đạt độ song song thực dụng gấp `2.3x–2.9x` so với `4b098063` (`0.866`) nhờ giữ lại được nhiều worker ấm và bắn các cụm nghiên cứu/thực thi rộng hơn, nhưng `abe6cf12` vẫn mất `79.6%` churn ở cấp toàn cụm Windows (`31/40` thành viên bị `kill`) ở các đợt implement trước `[EV-S1-12]`.

---

## 5. Bảng Hằng số Độ trễ Đo thật (`gap_constants`) cho Mô phỏng (`T1.4`)

Tổng hợp từ `mbair` + Windows (`12` phiên Swarm, `326` khoảng thời gian worker hợp lệ):

| Chỉ số (`giây`) | `mbair` (`n` / `med` / `mean` / `p95`) | Windows (`n` / `med` / `mean` / `p95`) | Hợp nhất (`n` / `med` / `mean` / `p95`) | Ghi chú |
|---|---|---|---|---|
| `worker_duration` (brief -> bài cuối) | `233` / `337.0` / `898.4` / `1315.0` | `93` / `408.0` / `3366.2` / `12204.0` | `326` / `354.5` / `1602.4` / `2508.0` | Trung vị ~`5.9` phút/task `[EV-S1-13]` |
| `straggler_spread` (đầu -> cuối cụm) | `52` / `155.0` / `574.5` / `901.0` | `25` / `164.0` / `1172.8` / `2786.0` | `77` / `159.0` / `768.8` / `1296.0` | Chênh ~`2.6` phút/cụm chờ rào chắn `[EV-S1-14]` |
| `inter_cluster_gap` (`<=30m`) | `114` / `188.0` / `318.0` / `1056.0` | `17` / `134.0` / `255.1` / `847.0` | `131` / `177.0` / `309.8` / `1138.0` | Tổng `40589s` (`11.27h`) chết giữa cụm |
| `done_to_brief` (`<=10m`) | `121` / `108.0` / `164.4` / `462.0` | `19` / `107.0` / `164.9` / `438.0` | `140` / `107.5` / `164.4` / `462.0` | Hai máy khớp gần như tuyệt đối (`108s` vs `107s`) `[EV-S1-15]` |
| `impl_wave_gap` (`w*->w*` trên `mbair`) | `24` / `72.5` / `129.3` / `224.0` | — | — | Chi phí check/merge/kill/spawn mỗi wave |

Ngoài ra, kiểm tra thư mục `~/.tdq` và `~/docs/tdq` trên `mbair` chỉ ghi nhận `caveman.json` (`enabled: true`) và `stop_streak.json` (`count: 0`), không có cấu hình định thời hoặc nhật ký `timing.jsonl` tách riêng `[EV-S1-16]`.
