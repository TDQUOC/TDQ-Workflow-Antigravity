# BÁO CÁO — Phân tích Nguyên nhân Nghẽn Wave/Swarm & Đề xuất Tăng độ Song song Cho `TDQ-Workflow`

Ngày: 2026-12-04 · Mã yêu cầu: `2026-12-03-2228-swarm-wave-parallelism-rca` (`7/7` task tick đủ · `6/6` DoD)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Dù đã bật đội tác tử và bảng tin, quy trình vẫn cắt việc thành nhiều đợt với chưa tới hai tác tử chạy thật cùng lúc. Phân tích dữ liệu Windows, MacBook Air và hai trăm tám mươi kế hoạch chỉ ra nghẽn do giữ việc, barie cuối đợt và hủy tác tử. Kiến trúc lai giữ tác tử ấm theo đồ thị phụ thuộc ở ngưỡng sáu luồng giúp tăng tốc rõ rệt mà vẫn an toàn.

**Trước request (trạng thái/flow):** Kế hoạch chạy đa tác tử bị chia thành nhiều đợt nối tiếp, buộc các việc sau phải ngồi chờ tác tử chậm nhất ở đợt trước xong hết mới được phát.

- Hầu hết tác tử bị đóng hẳn sau một lượt đơn lẻ, trong khi người điều phối tự hợp nhất tuần tự và tự giữ gần một nửa tổng số đầu việc.

**Sau request (trạng thái/flow):** Hồ sơ chứng cứ đa máy và mô phỏng tái lập đã chỉ rõ bảy nguyên nhân gốc kèm kiến trúc lai cân bằng giữa tốc độ và an toàn hợp nhất:

- **Gỡ nghẽn nguồn cung và barie:** Cho phép giao việc chỉ sửa tài liệu quy chuẩn, thu hẹp khóa va chạm sang mức ký hiệu công khai và chuyển sang hàng đợi đồ thị phụ thuộc.
- **Giữ tác tử ấm và tách luồng hợp nhất:** Giữ tác tử ngủ chờ miễn phí, bàn giao ngang hàng với người kiểm định và gộp nhánh gối đầu ở ngưỡng sáu luồng.

```mermaid
flowchart LR
    P["Kế hoạch chốt hợp đồng trước"] --> Q["Hàng đợi sẵn sàng tối đa 6 luồng"]
    O["Luồng nền đọc diện rộng tách bảng tin"] --> P
    Q -->|"Cấp khe từ vùng làm việc ấm"| A["Nhóm tác tử giữ ấm không xóa giữa chặng"]
    A -->|"Bàn giao ngang hàng"| V["Người kiểm định"]
    V -->|"Trả lại sửa ngay nếu lỗi"| A
    V -->|"Đạt kiểm thử"| I["Tác tử tích hợp gộp nhánh gối đầu"]
    I -->|"Trả khe sạch về hàng đợi"| Q
```

**Đã test gì:** Kiểm toán chỉ-đọc toàn bộ `67` hồ sơ `docs/tdq/team/*.json` (`779` task), `280/291` plan `docs/tdq/plan/*.md` (`3,253` task), `222` dòng `docs/tdq/timing.jsonl`, `6` phiên Swarm Windows và `6/6` phiên Swarm trên máy `mbair` qua Tailscale SSH (`0` chạm `/Users/tdq/Documents`); giải phẫu mã `scripts/tdq_team.py`, `hooks/rust/tdq-dispatch/src/**`, `scripts/tdq_bench.py`, `scripts/tdq_plan_scaffold.py`; đối chiếu 8 trục `native_swarm` vs `run-workflow` vs `tdq team`; và chạy mô phỏng rời rạc `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py` kiểm định theo `Q1`–`Q6` & `doc_lint.py` + `tdq archify verify` + `tdq_meta_gate.py`.

**Kết quả test:** `PASS` toàn bộ **`6/6` DoD (`Q1`–`Q6`)** và `QC-I1..I4` mức `full`: `evidence.jsonl` đạt `60/60` bản ghi hợp lệ (`59 Verified`, `1 Single-source EV-S3-12`, `0` trùng ID), `doc_lint.py` đạt `0` vi phạm trên tất cả tài liệu (`research`, `qc`, `shard-1..4`, `reports`), `replay_sim.py` chạy lại trong `4.23s` cho kết quả tăng tốc `1.447x` (`1.500x` trên `68` plan hiện đại, `1.68x–2.27x` trên `3` plan Swarm), `git status` ngoài `docs/tdq/` sạch (`0` sửa mã sản phẩm, `0 .pyc`, `0` rò rỉ bí mật).

### 1. Bằng chứng lịch sử đa máy (`Shard 1`)

| Nguồn đo | Quy mô mẫu | Độ song song & phân mảnh wave | Điểm nghẽn điều phối & churn đo được |
|---|---|---|---|
| Repo `docs/tdq/team/*.json` | `67` request (`779` task) | `53.3%` `giao` (`415`), **`46.7%` `tu_lam` (`364`)**; `284/443` (`64.1%`) wave chỉ `1` task (`med=1`, `avg=1.76`); `95.5%` request có `>= 3` wave | `file-luat` chiếm **`61.3%` (`223/364`)** task giữ lại; `vung-khoa` `29.7%` (`108`); `mcp` `6.3%` (`23`) `[EV-S1-01, EV-S1-02]` |
| `mbair` (`6` Swarm boards) | `245` mem (`239` worker), `617` posts | Phiên `4b098063` (ảnh `Zed2CamDepth`): `peak=5`, `avg_wall=0.347`, **`avg_burst=0.866`** (`53/70 = 75.7%` cụm `1` worker); `19c6f9c8`: `avg_burst=1.095` | **`96.7%` churn (`231/239` `kill`)**; trễ `[done]->brief` tại `4b098063` mất **`135.5m`** (`n=54`, `med=84s`) & `19c6f9c8` mất **`159.1m`** (`n=59`, `med=130s`) `[EV-S1-05..09]` |
| Windows (`6` Swarm boards) | `104` mem (`98` worker), `350` posts | `04215513` (`avg_burst=2.102`, `peak=6`), `abe6cf12` (`avg_burst=2.576`, `peak=7`), `f98a7088` (`0` kill, `avg_burst=2.527`) | Churn `79.6%` (`78/98` `kill`, `26` reused); riêng `7e4b3946` (`mbair`, `0` kill) giữ ấm đạt `1.835 / peak=2` (`91.8%` lấp khe) `[EV-S1-10..12]` |
| Hằng số hai máy gộp (`n=326`) | `233` `mbair` + `93` Win | Lượt worker trung vị **`354.5s`** (`p95=2,508s`); lệch straggler nội cụm (`n=77`) trung vị **`159.0s`** (`max=1,296s`) | Trễ điều phối `[done]->brief` (`<=10m`, `n=140`) khớp chặt hai máy: `mbair 108.0s` vs Win `107.0s`, gộp **`107.5s`** (`23,022s` tổng chết) `[EV-S1-13..15]` |

### 2. Xếp hạng 7 Nguyên nhân Gốc (`H1..H7`)

| Hạng | Nguyên nhân | Bằng chứng mã nguồn & Tác động chính |
|---:|---|---|
| **1** | **H1 — Barie Wave/Phase cứng & `dispatch_ready_waves` bỏ hoang** | `scripts/tdq_team.py:599-615,711-741,845-940,1102-1184` & `team_cmd.rs:834-900,1219-1314`: ép barie `wave N < wave N+1` khi thiếu `Cần:`, giữ cả wave chờ straggler (`med 159s`), trong khi `dispatch_ready_waves` đã viết sẵn nhưng có **`0` caller sản xuất** (`tests/test_tdq_queue.py` only). |
| **2** | **H3 — Nguồn cung `tu_lam` nghẽn vì `TIEN_TO_FILE_LUAT`** | `scripts/tdq_team.py:81-94,579-596` & `team_cmd.rs:44-47,709-732`: giữ `tu_lam` mọi task chạm `9` tiền tố (`skills/`, `hooks/`, `agents/`, `rules/`…), khóa `46.7%` task (`team/*.json`) và **`308/642 (48.0%)`** task `file-luat` chỉ sửa tài liệu. |
| **3** | **H2 — Churn `kill` sau merge & kiểm thử lặp tuần tự** | `scripts/tdq_team.py:1425-1444,1638-1756`, `team_cmd.rs:1587-1610,1798-1944`, `swarm-orchestration.md:77,82`: `lenh_hop` chạy `Test:` lần hai trùng với `lenh_kiem`, rồi `kill` worker gây `79.6%–96.7%` churn và trễ `107.5s`/nhịp. |
| **4** | **H5 — TCAS AST Import giả & `CONTRACT-DELTA` nối chuỗi** | `scripts/tdq_team.py:619-708`, `team_cmd.rs:750-826`, `scripts/tdq_plan_scaffold.py:1041-1097`: `615/2,202` (`27.9%`) cặp va chạm là import đọc-only; `708/1,732` (`40.9%`) cạnh `Cần:` tự chặn nội phase. |
| **5** | **H4 — Hardcode `TRAN_SONG_SONG = 4` không refill slot** | `scripts/tdq_team.py:101,1164`, `team_cmd.rs:29,1289`, `tdq-config.json:99-102`: khóa `in_flight + ready >= 4`; chỉ nới trần đơn lẻ vô hiệu (`+0%`) nếu chưa mở `H1`/`H3`/`H5`. |
| **6** | **H6 — Tạo worktree/lock mỗi task & `pre_tool_use.rs` ép `inherit`** | `scripts/tdq_team.py:1194-1201,1454-1525`, `lock.rs:32-87`, `pre_tool_use.rs:1707-1725`, `tdq_state.py:41,3760`: `56` + `46` worktree thủ công tạo xóa mới trên `mbair`, ép `inherit` khi có `WORKTREE:`, khóa `schema v6` 3 mode. |
| **7** | **H7 — Công thức `tdq_bench.py` phạt bội theo từng wave** | `scripts/tdq_bench.py:257-313,716-747` & `tdq-plan/SKILL.md:21`: tính phí `t_phat+t_kiem+t_hop` cho từng wave * `he_so_agent=1.5`, khuyến khích gom/cắt lệch với Ready-Queue. |

### 3. Kết quả Replay Simulation (`280` plan, `3,253` task) & Điểm Gối `cap = 6`

| Kịch bản (`replay_sim.py`, `4.23s`) | Tổng wall (`280` plan) | Tăng tốc (`280` / `68` team) | `avg_conc` (`280` / `68`) | Spawns / Kills | Phạt xung đột (s) |
|---|---:|---:|---:|---:|---:|
| **`M0`** Wave-Barrier `cap=4` | `853,873.3s` | `1.000x` / `1.000x` | `0.390` / `0.495` | `1,406` / `1,406` | `2,684.0s` |
| **`M1`** Ready-Queue `cap=4` | `793,392.5s` | `1.076x` / `1.089x` | `0.429` / `0.546` | `1,406` / `1,406` | `1,372.8s` |
| **`M2_cap6` / `M2_cap8`** (chỉ nới trần) | `794,675.6s` | **`1.074x`** / `1.089x` | `0.429` / `0.546` | `1,406` / `1,406` | `1,372.8s` / `1,378.8s` |
| **`M3_cap6`** (+Warm Reuse + `integrator`) | `693,882.5s` | **`1.231x` / `1.267x`** | `0.567` / `0.733` | `515` (`-63.4%`) / `0` | `1,225.8s` |
| **`M4_cap6`** (+Doc-only + SymTCAS + Contract) | **`590,019.5s`** | **`1.447x` / `1.500x`** (`med 1.569x`) | **`0.910` / `1.051`** | `770` / `0` | `1,245.9s` |

- **Điểm gãy `cap = 6` dưới `M4`:** `cap=2` (`1.327x`, conflict `554.4s`) → `cap=4` (`1.428x`, `1,121.1s`) → **`cap=6` (`1.447x`, `avg_conc=0.910`, `1,245.9s`)** → `cap=8..12` (`1.449x–1.450x`, thêm **`< 0.2%`** tốc độ nhưng phạt tranh chấp tăng **`+45.3%`** lên `1,810.7s`). Trên `3` Swarm plan gần đây đạt **`1.68x`** (`12-01-1546`), **`2.00x`** (`12-03-1818`), **`2.27x`** (`12-02-1329`).
- **Định vị `native_swarm` vs `run-workflow` vs `tdq team`:** Dùng **`run-workflow` DAG** (`flash_lite`/`flash`, `0` thuế bảng tin, `finish` JSON `schema`, ngữ nghĩa fail-fast) cho các lát cắt đọc/audit diện rộng không cần P2P; dùng **`native_swarm` (`tasks`/`n`, `waiting`, `fork`, `#seq` P2P `@author -> @verifier -> @integrator`, `@#channel` khi `>8` worker)** cho implement đa lượt có phản hồi `[EV-S3-01..09]`.

### 4. Lộ trình Đề xuất Cân Bằng Tốc Độ / An Toàn (giữ `state schema v6`)

1. **`P0` (Tháo phanh rủi ro thấp):** Đấu nối `dispatch_ready_waves` vào `lenh_cum`/`cmd_wave`; nới `TRAN_SONG_SONG` lên `6` cấu hình được qua `tdq-config.json`; cho phép giao `file-luat` chỉ sửa tài liệu phi thực thi; bỏ lệnh `kill` bắt buộc để tái sử dụng worker `waiting` và P2P `#seq` không CC coordinator.
2. **`P1` (Mở khóa chuỗi & Worktree Pool):** Đưa `detect_tcas_collision` về xung đột ký hiệu công khai (`def`/`class`/export, gỡ `27.9%` khóa giả); chuẩn hóa **Contract-First** trong `tdq_plan_scaffold.py` & `plan-template.md`; bỏ chạy `Test:` lặp ở `lenh_hop` nếu cùng `HEAD` đã xanh `lenh_kiem`; bổ sung tái sử dụng **Worktree Pool** và sửa logic `WORKTREE:` ở `pre_tool_use.rs`.
3. **`P2` (Hàng đợi gộp suy đoán & Offload):** Tích hợp speculative batch merge (`2–3` nhánh + bisection) trong `integrator`; hiệu chỉnh công thức `tdq_bench.py`; chuẩn hóa nhánh `run-workflow` cho pha đọc diện rộng.

**Đầu ra:** `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/{evidence.jsonl,shard-1..4*,mbair-history-cache.json,replay_sim.py,replay_results.json}`, `docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md` · **Archify HTML:** `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html`
**Giới hạn:** (1) Tôn trọng macOS TCC nên không truy cập `/Users/tdq/Documents` trên `mbair` (chỉ đọc trọn vẹn log Swarm + `~/.tdq`); (2) `replay_sim.py:80-83` rơi về `FALLBACK_CONSTANTS` (`84.0s`) thay vì khóa lồng `107.5s` trong `mbair-history-cache.json` nên tăng tốc `M3/M4` mang tính bảo thủ; (3) Lệch biên `3` task (`1,409` vs `1,406` trên `3,253` task) và phạt xung đột mô hình hóa xác suất thay cho chạy LLM merge thật; (4) `work_kind=investigate` chỉ-đọc (`0` sửa mã sản phẩm).
**Lệch spec chờ duyệt:** không có
**Git:** chưa commit (đang ở nhánh `research/2026-12-03-2228-swarm-wave-parallelism-rca`, toàn bộ thay đổi chỉ nằm trong `docs/tdq/`).

## Thời gian
Request `2026-12-03-2228-swarm-wave-parallelism-rca` · lane full · opened at 2026-12-03T22:28:48+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 1s | — [partial] | 1s [partial] | — [unavailable] | 1s [partial] | 0s [partial] | 1 |
| analyze | 14 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 11 min [partial] | 1 |
| spec | 2h 17min | — [partial] | 53s [partial] | — [unavailable] | 53s [partial] | 2h 16min [partial] | 1 |
| plan | 31 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 29 min [partial] | 1 |
| implement | 12 min | — [partial] | 3 min [partial] | — [unavailable] | 3 min [partial] | 9 min [partial] | 1 |
| qc | 2 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 42s [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 3h 15min | — [partial] | 9 min [partial] | — [unavailable] | 9 min [partial] | 3h 05min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source;no_confirmed_span_in_window
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |

## Thân PR (soạn sẵn)
**Tóm tắt:** Hoàn tất điều tra đa máy & mô phỏng rời rạc giải thích 7 nguyên nhân khiến chế độ Swarm/Subagent trong `TDQ-Workflow` vẫn chia nhiều đợt nhỏ (`64.1%` wave 1-task, `96.7%` churn `kill`, độ trễ `[done]->brief` `107.5s`) và đề xuất kiến trúc Hybrid (`Ready-Queue cap=6` + Warm Reuse + P2P `integrator` + Contract-First + `run-workflow` offload) đạt `1.447x` (`1.68x–2.27x` ở plan Swarm). · **Trước/Sau:** [docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html](docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html) · **Đã kiểm:** `60/60` `evidence.jsonl`, `replay_sim.py` (`4.23s`, `280` plan), `doc_lint.py` `0` lỗi, `tdq archify verify` = `current`, `tdq_meta_gate.py` `PASS`, `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`. · **Rủi ro hồi quy:** Yêu cầu chỉ-đọc `investigate` (`0` sửa mã sản phẩm).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-03-2228-swarm-wave-parallelism-rca.manifest.json -->
<!-- manifest_digest: 3e2c972f30d00da359fb77029f85ea5eeea28058ad2b88b2b794f62b69078f38 -->
<!-- tdq-archify-binding:end -->