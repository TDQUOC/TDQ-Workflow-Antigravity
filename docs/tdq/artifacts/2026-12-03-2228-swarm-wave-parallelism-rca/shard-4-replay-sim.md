# Shard 4 — Mô Phỏng Tái Hiện Sự Kiện Rời Rạc (Discrete-Event Replay Simulation)

## 1. Phương pháp & Nguồn Hằng Số Thực Đo

Bộ mô phỏng `replay_sim.py` đọc trực tiếp (chỉ-đọc, không sửa mã nguồn hay tạo `.pyc`) **toàn bộ 280 bản kế hoạch hợp lệ** trong `docs/tdq/plan/*.md` (tổng `3.253` task, trong đó `68` kế hoạch có đối chiếu `docs/tdq/team/*.json`) thông qua các hàm phân tích có sẵn của `scripts/tdq_team.py` (`doc_plan`, `doc_phu_thuoc`, `quyet_dinh_task`, `_phut_uoc_luong`, `extract_ast_imports`, `file_to_module_names`).

Hằng số thực nghiệm nạp trực tiếp từ:
- `docs/tdq/bench/2026-08-17-2001-smoke-test-main-vs-doi-thuc-do.json`: sàn thời gian một lượt task thật `t_task_floor_s = 122.16s`. Khi kế hoạch khai báo ước lượng `eNm > 1`, thời lượng task được hiệu chuẩn theo dữ liệu worker thực tế trên bảng Swarm (`abe6cf12`: `e8m–e30m` chạy thật `85s–651s`, trung vị `303s`): `max(122.16s, eNm * 22.0s)`.
- `docs/tdq/timing.jsonl` (`222` bản ghi lịch sử): trung vị pha `implement` toàn cục `1.461s` (`swarm`) / `3.558s` (`subagent`) / `958s` (`main`).
- Bảng Swarm Windows cục bộ (`#155`, `6` hội thoại, `344` bài đăng) & `mbair` (`#154`, `6` hội thoại, `230` thành viên):
  - Chi phí spawn lạnh (`branch` worktree + `swarm add`): `t_spawn_cold_s = 14.0s` (đo thực tế khoảng cách các `brief` trong `abe6cf12`: `13–17s`).
  - Chi phí tái sử dụng worker ấm (`@mention` đánh thức worker `waiting`): `t_dispatch_warm_s = 4.5s` (đo từ `#11–#13`, `#154`).
  - Chi phí xóa/dọn worker (`kill`): `t_kill_s = 3.0s` (tỷ lệ kill thực tế `78/98 = 79.6%` trên Windows, `215/224 = 96.0%` trên `mbair`).
  - Khoảng trống tuần tự Coordinator sau `[done]` cuối đợt (`last-[done] -> coord`): trung vị Windows `67.0s` (`n=73`), `mbair` `105.0s` (`84–126s`), trung vị gộp hiệu chuẩn `blended_coord_gap_med_s = 84.0s`; định tuyến nhanh khi ấm `t_route_warm_s = 15.0s`.
  - Chi phí kiểm thử & hợp nhất nhánh: tuần tự trên Coordinator `t_merge_serial_s = 45.0s/task`, tách làn `integrator` bất đồng bộ `t_merge_pipelined_s = 25.0s/task`.
  - Xác suất xung đột / rebase theo trùng thư mục cha (`dir_overlap`): mỗi láng giềng chạy song song chung thư mục cha tăng xác suất xung đột `8%` (trần `45%`) nhân chi phí thử lại `t_rebase_retry_s = 55.0s`; thuế tranh chấp I/O worktree chỉ kích hoạt khi số worker hoạt động đồng thời `>= 6` ở trần `cap > 6` (`+6.0s` mỗi slot vượt ngưỡng).

## 2. Phân Loại Cấu Trúc Task Trên 280 Kế Hoạch

Phân tích tĩnh toàn kho (`3.253` task trên `280` plan; `1.732` cạnh `Cần:`):
- **Phân công `quyet_dinh_task`:** `giao = 1.409` (`43.3%`), `vung-khoa = 1.134` (`34.9%`, chủ yếu plan đời đầu chưa tách `Chạm:`), `file-luat = 642` (`19.7%`), `mcp = 68` (`2.1%`).
- **Tỷ lệ `file-luat` thuần tài liệu:** trong `642` task `file-luat`, có **`308` task (`48.0%`) chỉ chạm file tài liệu/Markdown** (không chứa `.py`, `.rs`, `.sh`, `.ps1`, `.ts`, `.js`, `.exe`) — đây là nhóm bị giữ lại Coordinator một cách không cần thiết.
- **Độ rộng xung đột TCAS & `Cần:`:** kiểm tra toàn bộ cặp task cho thấy có **`1.587` cặp trùng file trực tiếp** và **`615` cặp khóa giả chỉ vì AST `import` đọc-only (`27.9%` tổng số va chạm TCAS)**. Ngoài ra, **`708 / 1.732` cạnh `Cần:` (`40.9%`) nằm nội bộ trong cùng một phase**.

## 3. So Sánh 6 Mô Hình Kịch Bản (`M0` → `M4_cap6`)

### 3.1. Trên toàn bộ 280 kế hoạch (`3.253` task)

| Kịch bản | Tổng wall (s) | Trung vị wall (s) | Speedup vs M0 | Trung vị Speedup/plan | Đồng thời TB (`avg_conc`) | Đợt hiệu dụng (med) | Cold spawns / Kills | Trùng thư mục | Phạt xung đột (s) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `M0` (Wave-Barrier cap=4) | 853.873,3 | 2.249,0 | **1.000x** | 1.000x | 0.390 | 8.0 | 1.406 / 1.406 | 610 | 2.684,0 |
| `M1` (Ready-Queue cap=4) | 793.392,5 | 2.082,5 | **1.076x** | 1.070x | 0.429 | 8.0 | 1.406 / 1.406 | 312 | 1.372,8 |
| `M2_cap6` (Ready-Queue cap=6) | 794.675,6 | 2.082,5 | **1.074x** | 1.070x | 0.429 | 8.0 | 1.406 / 1.406 | 312 | 1.372,8 |
| `M2_cap8` (Ready-Queue cap=8) | 794.675,6 | 2.082,5 | **1.074x** | 1.070x | 0.429 | 8.0 | 1.406 / 1.406 | 312 | 1.378,8 |
| `M3_cap6` (+Warm Reuse + Integrator) | 693.882,5 | 1.862,0 | **1.231x** | 1.259x | 0.567 | 8.0 | 515 / 0 | 398 | 1.225,8 |
| `M4_cap6` (+Doc-only + SymTCAS + Contract) | 590.019,5 | 1.522,2 | **1.447x** | 1.410x | **0.910** | 7.0 | 770 / 0 | 809 | 1.245,9 |

### 3.2. Trên tập 68 kế hoạch hiện đại (có `docs/tdq/team/*.json`)

| Kịch bản | Tổng wall (s) | Trung vị wall (s) | Speedup vs M0 | Trung vị Speedup/plan | Đồng thời TB (`avg_conc`) | Đợt hiệu dụng (med) | Cold spawns / Kills | Phạt xung đột (s) |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `M0` | 247.933,8 | 2.964,3 | **1.000x** | 1.000x | 0.495 | 10.0 | 447 / 447 | 1.337,6 |
| `M1` | 227.645,5 | 2.670,0 | **1.089x** | 1.080x | 0.546 | 10.0 | 447 / 447 | 699,6 |
| `M2_cap6` | 227.579,7 | 2.670,0 | **1.089x** | 1.080x | 0.546 | 10.0 | 447 / 447 | 704,0 |
| `M2_cap8` | 227.579,7 | 2.670,0 | **1.089x** | 1.080x | 0.546 | 10.0 | 447 / 447 | 704,0 |
| `M3_cap6` | 195.636,7 | 2.124,9 | **1.267x** | 1.295x | 0.733 | 10.0 | 160 / 0 | 656,0 |
| `M4_cap6` | 165.255,0 | 1.705,8 | **1.500x** | **1.569x** | **1.051** | 8.0 | 226 / 0 | 532,8 |

### 3.3. Đối chiếu 3 kế hoạch Swarm thực tế gần đây (`spot_checks`)

- `2026-12-03-1818-tdq-swarm-integration`: `2.534,3s (M0)` → `2.250,5s (M1/M2)` → `1.872,0s (M3_cap6)` → **`1.268,4s (M4_cap6)` (`2.00x`, `avg_conc` tăng `0.361 → 1.407`)**.
- `2026-12-02-1329-tdq-desktop-multi-mcp`: `2.169,2s (M0)` → `1.782,0s (M1/M2)` → `1.188,7s (M3_cap6)` → **`956,7s (M4_cap6)` (`2.27x`, `avg_conc` tăng `0.801 → 3.035`)**.
- `2026-12-01-1546-restore-tdq-core-behavior`: `5.767,0s (M0)` → `5.472,0s (M1/M2)` → `5.019,0s (M3_cap6)` → **`3.426,0s (M4_cap6)` (`1.68x`, `avg_conc` tăng `0.458 → 0.931`)**.

## 4. Đường Cong Trần Song Song (`cap = 2..12`) & Phạt Trùng Thư Mục

| Trần (`cap`) | Cold Ready-Queue Speedup | Cold Phạt Xung Đột (s) | M4 Contract-First Speedup | M4 `avg_conc` | M4 Trùng Thư Mục | M4 Phạt Xung Đột (s) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `2` | 1.056x | 906,4 | 1.327x | 0.730 | 360 | 554,4 |
| `4` | **1.076x** | 1.372,8 | 1.428x | 0.889 | 728 | 1.121,1 |
| `6` | 1.074x | 1.372,8 | **1.447x** | **0.910** | 809 | 1.245,9 |
| `8` | 1.074x | 1.378,8 | 1.449x | 0.909 | 831 | 1.567,7 |
| `10` | 1.074x | 1.378,8 | 1.450x | 0.908 | 823 | 1.693,4 |
| `12` | 1.074x | 1.378,8 | 1.449x | 0.910 | 829 | 1.810,7 |

**Kết luận định lượng:**
1. **Chỉ nâng `TRAN_SONG_SONG` (`4 → 6 → 8`) mà không giải phóng nguồn cung song song là vô hiệu (`+0.0%`, bão hòa tại `1.074x` trên 280 plan và `1.089x` trên 68 plan hiện đại)** vì hệ thống bị **đói nguồn cung** (`46.7%` task bị giữ làm `tu_lam` ở tập 67 team-map, `64.1%` wave chỉ có 1 task, cộng với khóa giả AST TCAS và `Cần:` nội bộ phase).
2. **Đòn bẩy lớn nhất đến từ bộ cộng hưởng `M3 + M4`:** Warm Reuse + `integrator` pipelined giảm `-63.4%` cold spawn (`1.406 → 515`) và đẩy speedup lên `1.231x` (`1.267x` hiện đại); khi mở thêm Doc-only delegation (`308` task `file-luat`), Symbol-level TCAS (bỏ `615` cặp khóa giả AST), và Contract-First, speedup đạt **`1.447x` toàn kho (`1.500x` kế hoạch hiện đại, `2.0x–2.27x` ở các Swarm plan gần nhất)** và nâng độ song song trung bình lên gấp **`2.33x` (`0.390 → 0.910`)**.
3. **Điểm gãy tối ưu là `cap = 6`:** từ `cap = 4 → 6`, speedup của `M4` tăng rõ (`1.428x → 1.447x`) và `avg_conc` đạt đỉnh `0.910`; từ `cap = 6 → 8..12`, speedup tăng thêm dưới `0.2%` (`1.447x → 1.450x`) trong khi chi phí phạt xung đột thư mục & tranh chấp worktree vọt **`+45.3%` (`1.245,9s → 1.810,7s`)**.
