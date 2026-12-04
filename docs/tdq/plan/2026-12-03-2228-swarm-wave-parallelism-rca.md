# PLAN — Điều tra Nguyên nhân & Đề xuất Tăng độ Song song cho Wave/Swarm trong `TDQ-Workflow`

Ngày: 2026-12-04 · Spec: ../spec/2026-12-03-2228-swarm-wave-parallelism-rca.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — mô phỏng `tdq bench mo-phong` trên 7 task qua 4 wave với hệ số 1.5 (giao 7, giữ 0) đạt `T_team = 12.3 phút` vs `T_main = 14.3 phút`, đội thắng chênh lệch `2.0 phút` (~`14.0%`), cộng phiên `/swarm` đã bật (ĐÃ CHỐT: subagent)
Trạng thái plan: HOÀN THÀNH <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia ba pha để hoàn tất cuộc điều tra nguyên nhân nghẽn song song và chạy mô phỏng định lượng. Đợt đầu phát bốn tác tử Swarm ấm chạy cùng lúc nhằm khai thác lịch sử hai máy, giải phẫu mã nguồn, đối chiếu SOTA và lập kịch bản mô phỏng chỉ đọc. Hai đợt sau sẽ hợp nhất sổ chứng cứ, kiểm định chất lượng toàn diện và xuất báo cáo kèm sơ đồ bốn tầng.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Wave 1: Khai thác Lịch sử Đa máy, Mã nguồn, SOTA & Mô phỏng Re-play Song song
- P2 — Wave 2: Hợp nhất Sổ Chứng cứ & Tổng hợp Báo cáo Nghiên cứu Gốc
- Cụm song song
- Luật file nóng
- P3 — Log & Kiểm định Bắt buộc (QC mức full & Báo cáo 2 Vùng + Archify HTML)
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Bám sát `.agents/rules/swarm-model-policy.md` và `tdq config show` `swarm.role_models`: tái sử dụng trực tiếp 4 worker thám hiểm đang ở trạng thái ngủ chờ (`waiting`) từ pha `analyze` để chứng minh `0` churn `kill`-tạo-mới; worker và `integrator` ghim dòng **Gemini 4 Hydrogen**, còn `planner` / `qc-tester` / `Coordinator` kế thừa (`inherit`) model đang chạy. User có quyền đổi model hoặc effort ngay khi duyệt plan.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1: `T1.1`–`T1.4`) | `/swarm` workers ấm (`exp-history-mbair`, `exp-wave-code`, `exp-platform-sota`, `exp-history-local`) | `gemini-4-hydrogen-high` | `high` | 4 luồng chạy song song cùng lúc, `workspace: "inherit"`, đọc thuần mã nguồn, ghi 100% file artifact tách rời (`EV-S1..EV-S4`) |
| `implement` (Wave 2: `T2.1`) | `/swarm` `integrator` | `gemini-4-hydrogen-xhigh` | `xhigh` | Hợp nhất `shard-1..4.ev.jsonl` thành `evidence.jsonl`, kiểm chéo số liệu mô phỏng và viết hồ sơ `research` |
| `qc` (`P3` Wave 3: `T3.1`) | `Coordinator / qc-tester` | `inherit` | `high` | Kiểm định mức `full` (`QC-I1..I4` & `Q1..Q5`), tái chạy `replay_sim.py`, ghi riêng `docs/tdq/qc/*.md` |
| `report` (`P3` Wave 4: `T3.2`) | `/swarm` `integrator` + Coordinator rà soát | `gemini-4-hydrogen-xhigh` + `inherit` | `xhigh` / `high` | Xuất `reports/*.md` (2 vùng, 4 mục), `report-drilldown.json` và render/verify Archify Drill-Down HTML (`Q6`) |

## Quy tắc thi hành (áp cho mọi task)
1. Thứ tự phase là thứ tự phụ thuộc (`P1` 4 shard song song → `P2` hợp nhất → `P3` `T3.1` QC trước, `T3.2` Report + Archify sau) — không đảo.
2. Checkbox: `[ ]` chưa làm · `[~]` đang làm · `[>]` giao worker `/swarm` · `[x]` xong (chạy lệnh `Test:` tương thích PowerShell 5.1 xanh → tick `[x]` ngay).
3. Tuyệt đối giữ bất biến chỉ-đọc với toàn bộ mã sản phẩm (`plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`) và tôn trọng TCC macOS không chạm `/Users/tdq/Documents` trên `mbair`; mọi lệnh Python chạy với `PYTHONDONTWRITEBYTECODE=1` và `-B -X utf8` để giữ `0 .pyc`.
4. QC FAIL → thêm `- [ ] **QCn.1**` (tối đa 3 vòng); không bịa `path:line`/URL, che kín mọi chuỗi nhạy cảm/PIN (`0` rò rỉ), không tự commit/push.
5. `work_kind=investigate` miễn `sync-master`; tại `T3.2` bắt buộc có đủ 4 mục (`Trước request`, `Sau request`, `Đã test`, `Kết quả test`), bảng `tdq timing show`, `doc_lint.py` 0 lỗi và `tdq archify verify` trả `current`.

## Thiết kế Trước vs Sau
| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Nguồn bằng chứng | Mới có thống kê thô ở bước trinh sát ban đầu, chưa bóc tách hết cửa sổ hoạt động và số đo từng phiên trên hai máy | Tập chứng cứ hợp nhất từ lịch sử nội bộ, sáu phiên bảng tin từ xa, mã nguồn đối xứng và kiểm định chéo đầy đủ |
| Đánh giá giải pháp | Chưa đo độ nhạy của từng cơ chế mới như hàng đợi sẵn sàng, nới trần hay tái sử dụng tác tử trên kế hoạch thật | Chạy kịch bản mô phỏng tái lập đọc thuần trên toàn bộ kế hoạch lịch sử với tham số thực đo để chọn điểm cân bằng |
| Xuất báo cáo | Chưa có báo cáo phân rã bảy nguyên nhân gốc kèm ma trận lộ trình cải tiến cho quy trình | Báo cáo hai vùng mạch lạc kèm sơ đồ tương tác bốn tầng giúp quyết định bước mở rộng xây dựng kế tiếp |

*Đối chiếu sơ đồ kiến trúc:* Chế độ điều tra miễn trang xem trước lúc duyệt đặc tả và xuất đầy đủ Archify Drill-Down HTML bốn tầng ở bước báo cáo cuối.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Bất biến chỉ-đọc & lược đồ chứng cứ: `0` sửa đổi mã sản phẩm (`plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`) · `0` chuỗi nhạy cảm/PIN trong mọi file · mọi lệnh `Test:` chạy sạch trên PowerShell 5.1 (`0` toán tử `&&`) · mỗi dòng `.ev.jsonl` mang khóa `{id, shard, claim, source, confidence, verified}` theo prefix tách rời (`EV-S1-..` đến `EV-S4-..`) và `confidence` thuộc `{"Verified", "Single-source", "Inferred", "Unverified"}`.

| Hợp đồng / Đầu ra (`Spec §2 & §3c`) | File & Task sở hữu duy nhất | Task / File tiêu thụ |
|---|---|---|
| `shard1_history_evidence(md_path, cache_json, jsonl_path)`: Pháp y `67` request nội bộ + `222` `timing.jsonl` + `6` Swarm Windows + `6` Swarm `mbair` (`EV-S1-*`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1-history-forensics.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/mbair-history-cache.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1.ev.jsonl` (`T1.1`) | `T1.4`, `T2.1`, `T3.1`, `T3.2` |
| `shard2_code_evidence(md_path, jsonl_path)`: Giải phẫu `H1..H7` qua `tdq_team.py`, `team_cmd.rs`, `pre_tool_use.rs`, `tdq_bench.py`, `tdq_plan_scaffold.py`, Rules/Skills (`EV-S2-*`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2-code-bottlenecks.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `shard3_sota_evidence(md_path, jsonl_path)`: Ma trận 8 trục `native_swarm` vs `run-workflow` vs `tdq team` + SOTA web (`arxiv:2512.08296`, merge-queue, worktree pool, `EV-S3-*`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3-platform-sota.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3.ev.jsonl` (`T1.3`) | `T2.1`, `T3.1`, `T3.2` |
| `shard4_replay_sim(sim_py, results_json, md_path, jsonl_path)`: Kịch bản mô phỏng rời rạc `M0..M4` (`cap=4/6/8`) trên `>= 30` plan & thông số đo thật (`EV-S4-*`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_results.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4-replay-sim.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4.ev.jsonl` (`T1.4`) | `T2.1`, `T3.1`, `T3.2` |
| `merged_rca_dossier(evidence_jsonl, research_md)`: Sổ chứng cứ hợp nhất + xếp hạng `H1..H7` + ma trận giải pháp & lộ trình P0/P1/P2 | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/evidence.jsonl`, `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` (`T2.1`) | `T3.1`, `T3.2` |
| `verified_qc_audit(qc_md)`: Biên bản kiểm định `QC-I1..I4` mức `full` & đối chiếu `Q1..Q5` | `docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md` (`T3.1`) | `T3.2`, Cổng commit |
| `verified_final_report(report_md, report_html, manifest_json)`: Báo cáo 2 vùng + Archify Drill-Down HTML 4 tầng (`current`) | `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/report-drilldown.json`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.manifest.json` (`T3.2`) | Cổng commit người dùng |

## P1 — Wave 1: Khai thác Lịch sử Đa máy, Mã nguồn, SOTA & Mô phỏng Re-play Song song
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task, cap 35) -->
- [x] **T1.1** (e12m) Shard 1 (`exp-history-mbair`): Kiểm toán định lượng `67` request `docs/tdq/team/*.json`, `222` dòng `docs/tdq/timing.jsonl`, `6` phiên Swarm Windows và `6/6` phiên Swarm `mbair` (kèm đào sâu `4b098063` ZED2+TRON2A và `19c6f9c8`, tách `wall-clock` vs `active burst`) — Test: `py -3 -B -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); md=p.joinpath('shard-1-history-forensics.md').read_text('utf-8'); cache=json.loads(p.joinpath('mbair-history-cache.json').read_text('utf-8')); rows=[json.loads(x) for x in p.joinpath('shard-1.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(cache.get('mbair_sessions',[]))==6 and len(rows)>=12 and '4b098063' in md and '19c6f9c8' in md and all(r['id'].startswith('EV-S1-') and r.get('confidence') in ('Verified','Single-source','Inferred','Unverified') for r in rows)"`
  - Req: `§2#1, §3, §3c#1, §4, §6 Q2` · Ngoài phạm vi: `GIỮ NGUYÊN` hệ điều hành & TCC trên `mbair` (`0` chạm `/Users/tdq/Documents`), `0` lộ PIN/bí mật
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1-history-forensics.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/mbair-history-cache.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1-history-forensics.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/mbair-history-cache.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-1.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/{team/*.json,timing.jsonl}`, Windows/`mbair` Swarm logs | Produces: `shard1_history_evidence(md_path, cache_json, jsonl_path)`
  - Neo & Công cụ: `Write` tạo 3 tệp đích từ script đọc SSH `mbair` qua stdin + đọc JSONL cục bộ
  - Trước → Sau: Mới có ảnh chụp đơn lẻ và thống kê thô đầu phiên → Bộ số liệu kiểm toán đa máy hoàn chỉnh kèm cache JSON phục vụ mô phỏng và `>= 12` bản ghi `EV-S1-*`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.1`, HỆ THỐNG PHẢI thống kê đủ `67/67` request nội bộ, `222` bản ghi timing, `6` Swarm Windows, `6/6` Swarm `mbair` (`4b098063` & `19c6f9c8`), tách rõ `wall-clock` và `active burst` (`gap <= 30m`), ghi `shard-1.ev.jsonl` prefix `EV-S1-*`
  - Logic cốt lõi: Thu thập một lượt dữ liệu `mbair` qua `ssh -o "BatchMode=yes" -o "ConnectTimeout=5" mbair` vào `mbair-history-cache.json`, ghép bảng Windows & `docs/tdq/team/`, tính phân vị `straggler`, độ trễ `[done]->brief` và tỷ lệ `killed` churn
  - Ca góc hiểm & Assert: Tách riêng phiên có khoảng nghỉ `> 30m` để không làm méo trung bình độ song song · `assert len(cache["mbair_sessions"]) == 6 and len(rows) >= 12`
  - Dùng: `swarm` (`native_swarm`)
  - Để: Vận hành 4 mũi song song bằng worker ấm `waiting`, tham chiếu `#seq`, ngủ `swarm_wait` và đóng `[done]` sạch
  - Ra: Nhật ký phối hợp `#seq` gọn và dữ liệu lịch sử đã bóc tách churn/straggler qua `swarm`
  - Kiểm: Toàn bộ 4 worker `Wave 1` tái sử dụng trực tiếp không `kill` thừa và hoàn tất `EV-S1..S4`
  - Không dùng cho: Các kịch bản Python DAG chạy hoàn toàn tuyến tính không cần bảng tin tương tác P2P

- [x] **T1.2** (e12m) Shard 2 (`exp-wave-code`): Giải phẫu toàn bộ mã nguồn chia đợt, TCAS, `file-luat`, worktree lock, `pre_tool_use.rs`, `tdq_bench.py`, `tdq_plan_scaffold.py` và bộ luật `skills/` để chứng minh `H1..H7` theo `path:line` thực tế — Test: `py -3 -B -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); md=p.joinpath('shard-2-code-bottlenecks.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-2.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=14 and all(h in md for h in ('H1','H2','H3','H4','H5','H6','H7')) and all(k in md for k in ('TRAN_SONG_SONG','dispatch_ready_waves','detect_tcas_collision','pre_tool_use.rs')) and all(r['id'].startswith('EV-S2-') and ':' in r.get('source','') for r in rows)"`
  - Req: `§2#2, §3c#2, §4, §6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` `0` sửa đổi mọi tệp trong `scripts/`, `hooks/`, `plugins/`, `skills/`
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2-code-bottlenecks.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2-code-bottlenecks.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-2.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/tdq_*.py`, `hooks/rust/tdq-dispatch/src/**`, `plugins/tdq-workflow-agy/skills/**` | Produces: `shard2_code_evidence(md_path, jsonl_path)`
  - Neo & Công cụ: Đọc trực tiếp vùng dòng thực thi trên `scripts/tdq_team.py`, `scripts/tdq_bench.py`, `scripts/tdq_plan_scaffold.py`, `hooks/rust/tdq-dispatch/src/cli/team_cmd.rs`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`; `Write` xuất báo cáo phân tích
  - Trước → Sau: Mới có danh sách nghi vấn ban đầu → Bản đồ chứng cứ khớp từng dòng code cho `H1..H7` gồm cả phát hiện `dispatch_ready_waves` là mã chết và `pre_tool_use.rs:1720-1724` ép `inherit`
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra `shard-2-code-bottlenecks.md`, HỆ THỐNG PHẢI chứng minh đủ `H1..H7` bằng trích dẫn `path:line` đã đọc trực tiếp, đối chiếu parity Python ↔ Rust và nêu rõ độ ảnh hưởng tới `state schema v6`
  - Logic cốt lõi: Đo số caller thật của `dispatch_ready_waves`, bóc tách tác dụng phụ của `detect_tcas_collision`, `TIEN_TO_FILE_LUAT`, `CONTRACT-DELTA`, `tdq_bench.py` và cơ chế khóa `.lock`/worktree
  - Ca góc hiểm & Assert: Không chỉ dùng kết quả `rg` mà phải đọc tận mắt hàm liên quan trước khi trích · `assert len(rows) >= 14 and all(":" in r["source"] for r in rows)`

- [x] **T1.3** (e10m) Shard 3 (`exp-platform-sota`): Đối chiếu 8 trục giữa `native_swarm`, `run-workflow` và `tdq team`, đồng thời tổng hợp SOTA web kiểm chứng về DAG Ready-Queue, Merge Queue, Worktree Pooling, Contract-First và giới hạn mở rộng đa tác tử — Test: `py -3 -B -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); md=p.joinpath('shard-3-platform-sota.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-3.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=10 and all(k in md for k in ('native_swarm','run-workflow','Ready-Queue','arxiv')) and all(r['id'].startswith('EV-S3-') and r.get('confidence') in ('Verified','Single-source','Inferred','Unverified') for r in rows)"`
  - Req: `§2#3, §3b, §3c#3, §4, §6 Q3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ skill builtin và không chỉnh sửa cấu hình plugin
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3-platform-sota.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3-platform-sota.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-3.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `native_swarm/SKILL.md`, `run-workflow/SKILL.md`, Web SOTA | Produces: `shard3_sota_evidence(md_path, jsonl_path)`
  - Neo & Công cụ: Đọc skill gốc builtin và tra cứu web (`search_web`) kiểm chứng URL nguồn mở & bài báo khoa học; `Write` xuất báo cáo đối chiếu
  - Trước → Sau: Mới biết sơ bộ các tính năng Swarm → Bảng đối chiếu 8 trục phân rõ khi nào dùng `native_swarm` vs `run-workflow` vs `tdq team` và ngưỡng tối ưu an toàn theo SOTA
  - Tiêu chí chấp nhận (EARS): KHI nghiệm thu `T1.3`, HỆ THỐNG PHẢI có bảng so sánh `native_swarm` vs `run-workflow` vs `tdq team` trên đủ 8 trục, nêu các nguyên thủy đang bỏ phí (`tasks`, `n`, `fork`, `waiting`, `channels`, P2P pipeline) và `>= 4` nguồn SOTA có URL thật
  - Logic cốt lõi: Kết nối nguyên thủy Antigravity với mô hình Bors/Graphite/Trunk merge queue, Cursor/Anthropic contract-first và đường cong giới hạn `4 -> 6/8 -> 10+` (`arxiv:2512.08296`)
  - Ca góc hiểm & Assert: Chỉ trích dẫn URL đã truy xuất và nêu rõ điều kiện đo của từng nghiên cứu SOTA · `assert len(rows) >= 10 and "http" in "".join(r.get("source","") for r in rows)`
  - Dùng: `run-workflow`
  - Để: Đánh giá kịch bản DAG Python bất đồng bộ (`parallel`/`pipeline`/`flash_lite`) làm lựa chọn bổ trợ cho `native_swarm`
  - Ra: Bảng đối chiếu 8 trục trong `shard-3-platform-sota.md` chỉ rõ điểm mạnh/yếu của `run-workflow`
  - Kiểm: Ma trận nêu đủ cơ chế fail-fast của `parallel()`, schema `finish` và chi phí board bằng 0
  - Không dùng cho: Luồng cần giữ worker ấm đa lượt hoặc bàn giao P2P `author <-> verifier`

- [x] **T1.4** (e12m) Shard 4 (`exp-history-local`): Xây dựng & chạy `replay_sim.py` đọc thuần trên `>= 30` plan thật trong `docs/tdq/plan/*.md` dùng tham số đo thật (`timing.jsonl` + Windows/`mbair` gaps) để so sánh `M0` (Wave-Barrier cap 4 + serial merge/kill) vs `M1` (Ready-Queue cap 4) vs `M2` (Ready-Queue cap 6 & cap 8) vs `M3` (Ready-Queue cap 6 + Warm Reuse + `integrator`) vs `M4` (`M3` + tách `file-luat` doc-only + TCAS symbol-only + Contract-First) — Test: `py -3 -B -X utf8 docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py --out docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_results.json`
  - Req: `§2#4, §3, §3c#4, §4, §6 Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` `0` sửa đổi `scripts/tdq_team.py` và `scripts/tdq_bench.py` (chỉ import chỉ-đọc `doc_plan`, `chia_dot`, `doc_phu_thuoc` hoặc parse độc lập)
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_results.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4-replay-sim.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_results.json`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4-replay-sim.md`, `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/shard-4.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/tdq/plan/*.md`, `docs/tdq/team/*.json`, `docs/tdq/timing.jsonl`, `mbair` gap constants | Produces: `shard4_replay_sim(sim_py, results_json, md_path, jsonl_path)`
  - Neo & Công cụ: `Write` tạo `replay_sim.py` chạy discrete-event simulation ($O(V(V+E))$ mỗi plan) và ghi `replay_results.json` + `shard-4*`
  - Trước → Sau: Mới có công thức `tdq_bench.py` giả lập theo đợt tĩnh chưa tính trễ coordinator/churn → Bộ mô phỏng tái lập định lượng trên `>= 30` plan thật có đường cong đánh đổi tốc độ vs rủi ro xung đột
  - Tiêu chí chấp nhận (EARS): KHI chạy `replay_sim.py`, HỆ THỐNG PHẢI xử lý `>= 30` plan thật trong `< 10s`, nạp `100%` hằng số độ trễ từ số đo lịch sử thật (không bịa số), xuất bảng so sánh `M0..M4` qua trần `4`/`6`/`8` gồm wall-clock speedup, độ tận dụng worker, số đợt hiệu dụng và ước lượng rủi ro merge conflict, kèm `>= 8` bản ghi `EV-S4-*`
  - Logic cốt lõi: Nạp đồ thị `Cần:`, `eNm`, `vung_file` và phân tích độ nhạy khi mở `Ready-Queue` + giữ worker ấm + `integrator` + nới `file-luat` & `TCAS` dưới mô hình phạt xung đột theo cặp thư mục trùng
  - Ca góc hiểm & Assert: Tách rõ kết quả đo trên plan gốc (giữ nguyên `tu_lam` cũ) với kịch bản `M4` (sau khi mở một phần `file-luat`/Contract-First) · `assert results["plans_simulated"] >= 30 and all(m in results["scenarios"] for m in ("M0","M1","M2_cap6","M2_cap8","M3_cap6","M4_cap6"))`

**Xong P1 khi**: Cả 4 shard `T1.1`–`T1.4` hoàn tất 100% tệp đầu ra tách biệt với prefix `EV-S1..S4`, tái chạy `replay_sim.py` sạch `exit 0` trong `< 10s` và `0` thay đổi mã sản phẩm.

## P2 — Wave 2: Hợp nhất Sổ Chứng cứ & Tổng hợp Báo cáo Nghiên cứu Gốc

- [x] **T2.1** (e10m) Hội tụ `integrator`: Hợp nhất `shard-1..4.ev.jsonl` thành `evidence.jsonl` (`0` trùng ID, `0` kết luận mồ côi, đối chiếu lại `replay_sim.py` với `mbair-history-cache.json`) và biên soạn `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` kèm bảng xếp hạng `H1..H7`, ma trận giải pháp cân bằng tốc độ/an toàn và lộ trình P0/P1/P2 tương thích `state schema v6` — Test: `py -3 -B -X utf8 -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); rows=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; ids=[r['id'] for r in rows]; valid={'Verified','Single-source','Inferred','Unverified'}; res=pathlib.Path('docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md').read_text('utf-8'); assert len(rows)>=44 and len(ids)==len(set(ids)) and all(r.get('source') and r.get('confidence') in valid for r in rows) and len(res.splitlines())<=500 and all(k in res for k in ('H1','H7','M3','P0','P1','P2')); subprocess.run(['py','-3','-B','-X','utf8','scripts/doc_lint.py','docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md'],check=True)"`
  - Req: `§2#5 & #6, §3c, §4, §6 Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` nguyên văn số đo từ 4 shard và giữ `0` sửa code sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/evidence.jsonl`, `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md`
  - Sinh ra: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/evidence.jsonl`, `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md`
  - Cần: `T1.1, T1.2, T1.3, T1.4`
  - Giao tiếp: Consumes: `shard1_history_evidence(md_path, cache_json, jsonl_path)`, `shard2_code_evidence(md_path, jsonl_path)`, `shard3_sota_evidence(md_path, jsonl_path)`, `shard4_replay_sim(sim_py, results_json, md_path, jsonl_path)` | Produces: `merged_rca_dossier(evidence_jsonl, research_md)`
  - Neo & Công cụ: `Write` hợp nhất chứng cứ + tổng hợp `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` (`<= 500` dòng)
  - Trước → Sau: Bằng chứng và số đo mô phỏng nằm rời ở 4 shard → Một sổ `evidence.jsonl` thống nhất và bản nghiên cứu gốc có bảng tác động/rủi ro/lộ trình P0/P1/P2 sẵn sàng duyệt nâng cấp
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI bảo đảm `>= 44` bản ghi `evidence.jsonl` không trùng ID, mọi luận điểm trong `research/*.md` gắn thẻ `[EV-S*]` truy vết được, tổng dòng `<= 500` và `doc_lint.py` trả `exit 0`
  - Logic cốt lõi: Xếp hạng mức độ đóng góp thời gian chết của `H1..H7` dựa trên dữ liệu đa máy + `replay_results.json`; đề xuất kiến trúc lai (`DAG Ready-Queue` + `cap=6` an toàn + `Warm Pool` + `integrator` pipeline + nới `file-luat` doc-only + `TCAS` mức ký hiệu + phân luồng `run-workflow` vs `native_swarm`)
  - Ca góc hiểm & Assert: Giữ tương thích ngược `state schema v6` ở lộ trình P0/P1 và kiểm tra không vượt `500` dòng của luật `R6` · `assert len(ids) == len(set(ids)) and len(res.splitlines()) <= 500`

**Xong P2 khi**: `evidence.jsonl` đạt `0` trùng ID / `0` bản ghi mồ côi và `docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md` vượt qua `doc_lint.py` với `exit 0`.

## Cụm song song
- **Wave 1 (4 luồng song song đồng thời qua `/swarm`, tái sử dụng 4 explorer đang ngủ chờ `waiting` với `workspace: "inherit"`, không chạm file trùng nhau):** `T1.1` (`exp-history-mbair` -> `shard-1*`, `mbair-history-cache.json`) || `T1.2` (`exp-wave-code` -> `shard-2*`) || `T1.3` (`exp-platform-sota` -> `shard-3*`) || `T1.4` (`exp-history-local` -> `replay_sim.py`, `replay_results.json`, `shard-4*`) — `0` file chồng chéo, `0` trùng prefix `EV-S*`.
- **Wave 2 (1 luồng hội tụ `integrator`, `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`):** `T2.1` chờ `T1.1..T1.4` để hợp nhất `evidence.jsonl` và hoàn thiện `docs/tdq/research/*.md`.
- **Wave 3 -> Wave 4 (`P3` tuần tự `T3.1` -> `T3.2`, phân tách quyền ghi):** `T3.1` (`Coordinator / qc-tester` `inherit`, chỉ ghi `docs/tdq/qc/*.md`) kiểm định `QC-I1..I4` & `Q1..Q5` trước; sau đó `T3.2` (`integrator` + Coordinator) xuất `report-drilldown.json` + `reports/*.{md,html,manifest.json}` và khóa `Q6`.

## Luật file nóng
- `0` cặp task chồng file (`dem_cap_chong == 0`): tất cả 15 tệp đầu ra trong `docs/tdq/{artifacts,research,qc,reports}/` đều gán cho đúng một task chủ ghi duy nhất.
- Thư mục mã sản phẩm (`plugins/`, `hooks/`, `scripts/`, `skills/`, `tests/`, `.github/`) bị khóa chỉ-đọc hoàn toàn (`0` task ghi).

## P3 — Log & Kiểm định Bắt buộc (QC mức full & Báo cáo 2 Vùng + Archify HTML)

Log: BỎ — `work_kind=investigate` không chỉnh sửa hay sinh mã runtime sản phẩm.

- [x] **T3.1** (e6m) Kiểm định chất lượng `QC-I1..I4` mức `full` (`Coordinator / qc-tester`): Chạy lại `replay_sim.py`, đối chiếu ngẫu nhiên `path:line`/URL/`conv_id`, quét rò rỉ `.pyc`/bí mật, kiểm chứng `git diff` chỉ nằm trong `docs/tdq/`, kiểm `doc_lint.py` và ghi `docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md` — Test: `py -3 -B -X utf8 -c "import pathlib,subprocess; qc=pathlib.Path('docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md').read_text('utf-8'); assert all(k in qc for k in ('QC-I1','QC-I2','QC-I3','QC-I4','PASS')); dirty=subprocess.check_output(['git','status','--porcelain','--','plugins','hooks','scripts','skills','tests','.github'],text=True).strip(); assert dirty==''; subprocess.run(['py','-3','-B','-X','utf8','scripts/doc_lint.py','docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md','docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md'],check=True)"`
  - Req: `§2#7, §4, §5, §6 Q1..Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` phân tách ghi (`[TDQ:SCOPED-WRITE]` chỉ ghi `docs/tdq/qc/*.md`)
  - Chạm: `docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `merged_rca_dossier(evidence_jsonl, research_md)`, `shard4_replay_sim(sim_py, results_json, md_path, jsonl_path)` | Produces: `verified_qc_audit(qc_md)`
  - Neo & Công cụ: `Read` kiểm chứng trực tiếp + `run_command` chạy lại `replay_sim.py`, `git status` và `doc_lint.py`; `Write` xuất biên bản QC
  - Trước → Sau: Chưa có biên bản kiểm chứng độc lập cho tập chứng cứ & mô phỏng → Biên bản `qc/*.md` xác nhận `Q1..Q5` và `QC-I1..I4` đạt `PASS` với lệnh chạy tươi
  - Tiêu chí chấp nhận (EARS): KHI chạy `T3.1`, HỆ THỐNG PHẢI xác nhận `100%` thẻ `[EV-*]` khớp `evidence.jsonl` (`QC-I1`), tái chạy `replay_sim.py` ra kết quả khớp, có mục phản biện giới hạn mô phỏng (`QC-I3`), `0` tệp sản phẩm bị sửa, `0 .pyc`, `0` chuỗi nhạy cảm/PIN
  - Logic cốt lõi: Thực thi lại các lệnh kiểm `Q1..Q5`, đối chiếu mẫu `path:line` trong `tdq_team.py`/`team_cmd.rs`/`pre_tool_use.rs` và `mbair` session IDs, rồi ghi đủ bằng chứng ra `docs/tdq/qc/*.md`
  - Ca góc hiểm & Assert: Quét toàn bộ tệp mới sinh để chắc chắn không chứa bất kỳ chuỗi PIN hay đường dẫn bị cấm nào · `assert dirty == "" and all(k in qc for k in ("QC-I1","QC-I2","QC-I3","QC-I4","PASS"))`

- [x] **T3.2** (e8m) Xuất Báo cáo 2 vùng `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md` (đủ 4 mục bắt buộc + bảng `tdq timing show`) và dựng/xác minh Archify Drill-Down HTML 4 tầng `reports/*.{html,manifest.json}` (`status=current`, Richness Gate PASS) — Test: `py -3 -B -X utf8 -c "import pathlib,subprocess; rp=pathlib.Path('docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md').read_text('utf-8').lower(); assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test')); subprocess.run(['py','-3','-B','-X','utf8','scripts/doc_lint.py','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md'],check=True); subprocess.run([r'.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe','tdq','archify','verify','--document','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md','--manifest','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.manifest.json'],check=True); subprocess.run(['py','-3','-B','-X','utf8','scripts/tdq_meta_gate.py'],check=True)"`
  - Req: `§2#8, §4, §5, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ-đọc mã sản phẩm, không sửa `reports/*.md` sau khi đã `archify render`, không tự commit/push
  - Chạm: `docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/report-drilldown.json`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.html`, `docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.manifest.json`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `merged_rca_dossier(evidence_jsonl, research_md)`, `verified_qc_audit(qc_md)` | Produces: `verified_final_report(report_md, report_html, manifest_json)`
  - Neo & Công cụ: `Write` soạn `reports/*.md` + `report-drilldown.json`, rồi gọi `tdq archify render --type drilldown --evidence-kind working-tree` & `tdq archify verify`
  - Trước → Sau: Đã có kết quả nghiên cứu và QC nhưng chưa có báo cáo hoàn công dễ hiểu và sơ đồ 4 tầng → Báo cáo 2 vùng đạt `doc_lint` 0 lỗi, Archify HTML 4 tầng đạt `Richness Gate` và `manifest = current`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.2`, HỆ THỐNG PHẢI có đủ `Trước request`, `Sau request`, `Đã test`, `Kết quả test` trong Vùng 1/Vùng 2 `reports/*.md`, bảng `tdq timing show`, `doc_lint.py` `exit 0`, `tdq archify verify` trả `current`, `tdq_meta_gate.py` PASS với `0 .pyc`
  - Logic cốt lõi: Soạn trọn `reports/*.md` trước (Vùng 1 tự nhiên dễ hiểu theo `R18`, Vùng 2 chi tiết `H1..H7`, mô phỏng `M0..M4` & lộ trình P0/P1/P2), rồi dựng `report-drilldown.json` 4 tầng ánh xạ nguyên nhân → cơ chế → giải pháp, cuối cùng chạy `render` & `verify`
  - Ca góc hiểm & Assert: Tuyệt đối không sửa `reports/*.md` sau lệnh `archify render` để tránh `stale` hash manifest · `assert lint_rc == 0 and archify_status == "current"`
  - Dùng: `swarm_pane`
  - Để: Giữ bảng điều khiển Swarm UI cập nhật đúng tiến trình 4 shard và đóng phiên sạch khi hoàn tất
  - Ra: Cấu trúc `plan.json` (khi được quyền ghi) và đường dẫn `open_board` chuẩn ở tin nhắn cuối
  - Kiểm: Luồng báo cáo có link mở bảng tin `open_board` hợp lệ và đóng `monitor` yên bằng `[done]`
  - Không dùng cho: Thay thế dữ liệu bảng tin bằng file JSON hoặc dựng `narrator`

**Xong P3 khi**: `T3.1` hoàn tất biên bản QC `Q1..Q5` đạt `PASS` và `T3.2` hoàn tất `reports/*.{md,html,manifest.json}` đạt `doc_lint` 0 lỗi, `archify verify` trả `current` và `tdq_meta_gate.py` PASS.

## Definition of Done
- [x] Q1 Phạm vi chỉ đọc & bảo mật: `git status --porcelain` ngoài `docs/tdq/` sạch, `0 .pyc` trong `plugins/tdq-workflow-agy/`, `0` bí mật/PIN rò rỉ — `py -3 -B -X utf8 -c "import pathlib,subprocess; dirty=subprocess.check_output(['git','status','--porcelain','--','plugins','hooks','scripts','skills','tests','.github'],text=True).strip(); pyc=list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')); assert dirty=='' and len(pyc)==0"`
- [x] Q2 Độ phủ kiểm toán lịch sử đa máy (`Shard 1`): đủ `67/67` request `docs/tdq/team/*.json`, `222` dòng `timing.jsonl`, `6` phiên Swarm Windows và `6/6` phiên Swarm `mbair` kèm đào sâu `4b098063` & `19c6f9c8` — `py -3 -B -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); cache=json.loads(p.joinpath('mbair-history-cache.json').read_text('utf-8')); md=p.joinpath('shard-1-history-forensics.md').read_text('utf-8'); assert len(cache.get('mbair_sessions',[]))==6 and '4b098063' in md and '19c6f9c8' in md"`
- [x] Q3 Chứng minh nguyên nhân gốc trong mã nguồn (`Shard 2`) & SOTA (`Shard 3`): đủ `H1..H7` gắn `path:line` thật, bảng 8 trục `native_swarm` vs `run-workflow` vs `tdq team` và `>= 4` nguồn SOTA có URL kiểm chứng — `py -3 -B -X utf8 -c "import pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); s2=p.joinpath('shard-2-code-bottlenecks.md').read_text('utf-8'); s3=p.joinpath('shard-3-platform-sota.md').read_text('utf-8'); assert all(h in s2 for h in ('H1','H2','H3','H4','H5','H6','H7')) and all(k in s3 for k in ('native_swarm','run-workflow','Ready-Queue','http'))"`
- [x] Q4 Mô phỏng tái lập chỉ đọc trên dữ liệu thật (`Shard 4`): `replay_sim.py` chạy lại `exit 0` trong `< 10s` trên `>= 30` plan thật cho `M0..M4` qua trần `4`/`6`/`8` — `py -3 -B -X utf8 docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_sim.py --out docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca/replay_results.json`
- [x] Q5 Hợp nhất chứng cứ & Kiến trúc đề xuất (`research`): `evidence.jsonl` đạt `0` trùng ID / `0` bản ghi mồ côi và `research/*.md` có ma trận giải pháp kèm lộ trình P0/P1/P2 — `py -3 -B -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-03-2228-swarm-wave-parallelism-rca'); rows=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; res=pathlib.Path('docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md').read_text('utf-8'); assert len(rows)>=44 and len({r['id'] for r in rows})==len(rows) and all(k in res for k in ('H1','H7','P0','P1','P2'))"`
- [x] Q6 Chuẩn tài liệu & Archify Drill-Down HTML: `doc_lint.py` PASS trên `research`/`qc`/`report`, `tdq archify verify` trả `current`, `tdq_meta_gate.py` PASS — `py -3 -B -X utf8 -c "import subprocess; subprocess.run(['py','-3','-B','-X','utf8','scripts/doc_lint.py','docs/tdq/research/2026-12-03-2228-swarm-wave-parallelism-rca.md','docs/tdq/qc/2026-12-03-2228-swarm-wave-parallelism-rca.md','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md'],check=True); subprocess.run([r'.\plugins\tdq-workflow-agy\bin\tdq-dispatch.exe','tdq','archify','verify','--document','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.md','--manifest','docs/tdq/reports/2026-12-03-2228-swarm-wave-parallelism-rca.manifest.json'],check=True); subprocess.run(['py','-3','-B','-X','utf8','scripts/tdq_meta_gate.py'],check=True)"`
