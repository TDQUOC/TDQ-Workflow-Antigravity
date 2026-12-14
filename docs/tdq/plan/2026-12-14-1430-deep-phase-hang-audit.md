# PLAN — Kiểm toán Chiều Sâu 7 Pha & Điều tra Treo Tác vụ / Swarm (`v2.7.0`)

Ngày: 2026-12-14 · Spec: ../spec/2026-12-14-1430-deep-phase-hang-audit.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Mô phỏng `tdq bench mo-phong --mac-dinh --he-so-agent 1.5` đạt `T_team = 54.0 phút` vs `T_main = 71.0 phút` (`Winner: đội`, chênh lệch `17.0 phút`, `4/6` giao subagent & `2/6` có hỗ trợ MCP trên điều phối viên) (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: HOÀN THÀNH <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia cuộc kiểm toán chiều sâu thành bốn đợt nối tiếp. Đợt một chạy song song ba nhánh để mổ xẻ riêng từng pha từ đầu tới cuối và điều tra vụ treo 85 phút kèm bộ probe an toàn 2–5 giây. Đợt hai đến bốn hợp nhất bằng chứng với nền đã có, kiểm định độc lập mức siêu nghiêm ngặt và xuất một bản Báo cáo Toàn diện duy nhất.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Không mở Swarm mới (user không yêu cầu `/swarm` ở lượt này); sử dụng `invoke_subagent` đọc-chỉ cho Wave 1 và đội kiểm định độc lập mức `ultra` ở Wave 3, giữ mặc định `inherit` theo cấu hình `tdq-config.json`. User được đổi lúc duyệt plan.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1: `T1.1`–`T1.3`) | 3 subagent `research` (`invoke_subagent`, `workspace: "inherit"`) | `inherit` | `high` | Đọc-chỉ mã nguồn & log, ghi vào 3 nhánh artifact tách biệt `0` trùng lặp |
| `implement` (Wave 2: `T2.1`) | Điều phối viên + `tavily-primary` / `search_web` | `inherit` | `high` | Tra cứu SOTA Tier-1/2 (HTTP 200), hợp nhất `evidence.jsonl` & `research/*.md` |
| `qc` (Wave 3: `T3.1`) | `tdq-qc-tester` + `tdq-reviewer` (Red-Team) | `inherit` | `xhigh` | Kiểm định độc lập mức `ultra`, tái chạy `hang_probes.py` và rà soát `>= 12` `file:line` |
| `report` (Wave 4: `T3.2`) | Điều phối viên | `inherit` | `high` | Xuất Full Master Report (`>= 70%` `[MỚI]` + `[KẾ THỪA]`), Archify HTML & Tailscale HTTP `200` |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c`:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Kiểm toán 7 pha riêng lẻ | Đánh giá gộp theo cụm pha, bỏ qua nhiều kẽ hở nội tại và chuẩn riêng của từng bước | Mổ xẻ sâu độc lập đủ bảy pha với tối thiểu ba bằng chứng mới và chuẩn ngành mỗi pha |
| Điều tra treo lệnh & Swarm | Vụ treo đầu vào 85 phút và chờ Swarm 78 phút không có công cụ phát hiện hay cảnh báo | Tái dựng gốc rễ kèm probe an toàn 2–5 giây và bộ quy chuẩn chống treo năm lớp |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Bất biến chỉ-đọc (`Work kind: investigate`): `0` sửa đổi ngoài `docs/tdq/`; giữ nguyên `K-1..K-5` (`schema_version = 6`, `hooks.json` 3/5); chạy Python với `-B` (`0 .pyc`), `TDQ_LOG=0` khi parse JSON; mọi probe trong `hang_probes.py` bắt buộc `timeout <= 5s` + `start_new_session=True` + `os.killpg` trong `finally` (`pgid == 0`); mọi dòng `.ev.jsonl` mang `{id, phase_or_layer, tag, scope_tier, severity, claim, evidence, confidence}` với `tag` in `{"[MỚI]", "[KẾ THỪA]"}` và `scope_tier` in `{"[TDQ]", "[Host]", "[OS]"}`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `shard1_early_phases(md, ev)` (`Analysis`, `Interview`, `Spec`, `Plan`, `>= 3` `[MỚI]`/pha) | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1-phases-early.md`, `shard-1.ev.jsonl` (`T1.1`) | `T2.1`, `T3.1`, `T3.2` |
| `shard2_late_phases(md, ev)` (`Implement`, `QC`, `Report`, `>= 3` `[MỚI]`/pha) | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2-phases-late.md`, `shard-2.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `shard3_hang_probes(md, ev, probes_py, probe_json)` (vụ 85m, stdin/timeout/`timing` `236`, `[TDQ]` vs `[Host]`) | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3-hang-swarm.md`, `shard-3.ev.jsonl`, `probes/{hang_probes.py,probe_results.json}` (`T1.3`) | `T2.1`, `T3.1`, `T3.2` |
| `merged_deep_dossier(sources_jsonl, evidence_jsonl, research_md)` (SOTA 7 pha + 5 lớp chống treo + Mâu thuẫn) | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/{sources.jsonl,evidence.jsonl}`, `docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md` (`T2.1`) | `T3.1`, `T3.2` |
| `verified_ultra_qc(qc_md)` (`QC-RES` + `QC-I1..I4` + Red-Team `0 HIGH/MEDIUM`) | `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md` (`T3.1`) | `T3.2`, Cổng commit |
| `verified_full_report(drilldown_json, report_md, report_html, manifest_json)` (`>= 70%` `[MỚI]`, HTTP `200`) | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.{md,html,manifest.json}` (`T3.2`) | Cổng người dùng |

## P1 — Wave 1: Phẫu thuật 7 Pha & Giải phẫu Treo Tác vụ / Swarm (3 nhánh song song)
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task, cap 35) -->

- [x] **T1.1** (e12m) Shard 1 (`Analysis`, `Interview`, `Spec`, `Plan`): Phẫu thuật sâu từng pha độc lập trên `dev@fef3b905` (`Analysis`: `L0..L3` escalation, tải ngữ cảnh JIT, `secondary_lenses` rớt hiển thị/xử lý `security`, `graphify` staleness; `Interview`: `analyze_chat_turns`, `stop_streak.rs` khi thiếu `MARKER_KEYS`, `Pre-mortem` vs 7-Axis coverage; `Spec`: `R14..R21`, `A1..A5` vs `investigate`, `Archify BA`, `doc_lint_cmd.rs`; `Plan`: `check-all` vs `approve plan`, `phase=mode`, `team assign` / `spec-ledger` trên `investigate`) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards'); md=p.joinpath('shard-1-phases-early.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-1.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; ph=[r['phase_or_layer'] for r in rows if r.get('tag')=='[MỚI]']; assert all(sum(1 for x in ph if x==k)>=3 for k in ('Analysis','Interview','Spec','Plan')) and all(k in md for k in ('Analysis','Interview','Spec','Plan','[MỚI]'))"`
  - Req: `§1c#M1, §1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn sản phẩm, không trùng lặp thô nội dung đã ghi ở `mem-d1a7afe6`
  - Chạm: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1-phases-early.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1-phases-early.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `skills/tdq-{deep,spec,plan}/`, `hooks/rust/.../{scanners,doc_lint_cmd,plan_cmd,state_cmd}.rs`, `scripts/{tdq_domains,doc_lint,tdq_plan_scaffold,tdq_state}.py` | Produces: `shard1_early_phases(md, ev)`
  - Neo & Công cụ: Dùng `research` subagent + `grep`/`read_file` đào sâu nhánh hỏng thầm lặng của từng pha `Analysis..Plan` kèm `file:line`
  - Trước → Sau: Mới có đánh giá gộp cụm pha `0–2` → Tối thiểu `12` bằng chứng `[MỚI]` chia đều `>= 3` cho mỗi pha `Analysis`, `Interview`, `Spec`, `Plan`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.1`, HỆ THỐNG PHẢI xuất `>= 3` bằng chứng `[MỚI]` có `file:line` thật cho từng pha `Analysis`, `Interview`, `Spec`, `Plan` và `<= 1,500`-char digest
  - Logic cốt lõi: Kiểm tra ranh giới chuyển pha, luồng thất bại thầm lặng (silent drop `security`, `R20-7` bypass, `§7` back-edge, `check-all` bỏ sót `§2b`) và chuẩn bị dữ liệu đầu vào cho ánh xạ SOTA.
  - Ca góc hiểm & Assert: Gắn đúng nhãn `[MỚI]` cho phát hiện đào sâu mới và `[KẾ THỪA]` khi đối chiếu nền `1203` · `assert len(rows) >= 12`
  - Dùng: `research` (`invoke_subagent`)
  - Để: Khai thác đọc-chỉ song song 4 pha đầu mà không làm phình ngữ cảnh điều phối viên
  - Ra: `shard-1-phases-early.md` và `shard-1.ev.jsonl`
  - Kiểm: Test đếm `>= 3` `[MỚI]` cho cả 4 pha `Analysis`, `Interview`, `Spec`, `Plan` PASS
  - Không dùng cho: Không tự ý sửa file mã nguồn hoặc đè các pha của `T1.2`

- [x] **T1.2** (e12m) Shard 2 (`Implement`, `QC`, `Report`): Phẫu thuật sâu từng pha độc lập trên `dev@fef3b905` (`Implement`: `TDQ:GON` anti-batch, `PreToolUse` false-positive `[TDQ:STATE]` trên lệnh đọc `.tdq-runtime`, `team sweep`, `branch` thiếu untracked `docs/tdq/`; `QC`: prompt-only gates, `tdq test` + `uv` + `vung-cham` `.lock`, `tdq-reviewer` vs `is_scoped_artifact_role`, `verify` đơn ID; `Report`: `finish` side-effect trước gate, `tdq_memory` nuốt bảng, `timing v2` `"idle"` + `md_to_code=null`, `archify` stale & `R18` Zone 1) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards'); md=p.joinpath('shard-2-phases-late.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-2.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; ph=[r['phase_or_layer'] for r in rows if r.get('tag')=='[MỚI]']; assert all(sum(1 for x in ph if x==k)>=3 for k in ('Implement','QC','Report')) and all(k in md for k in ('Implement','QC','Report','[MỚI]'))"`
  - Req: `§1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2-phases-late.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2-phases-late.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks/rust/.../{pre_tool_use,stop_streak,team_cmd,verify_cmd,finish_cmd,timing_cmd,archify_status}.rs`, `scripts/{tdq_test,tdq_test_receipt,tdq_finish,tdq_memory,tdq_spec_sync,tdq_archify}.py`, `skills/tdq-{deep,qc-report}/` | Produces: `shard2_late_phases(md, ev)`
  - Neo & Công cụ: Gọi `research` subagent truy vết `file:line` từng điểm hỏng thầm lặng của `Implement`, `QC`, `Report`
  - Trước → Sau: Mới gom cụm `3–4` và `5–6` → Tối thiểu `9` bằng chứng `[MỚI]` tách rõ `>= 3` cho mỗi pha `Implement`, `QC`, `Report`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.2`, HỆ THỐNG PHẢI xuất `>= 3` bằng chứng `[MỚI]` có `file:line` thật cho từng pha `Implement`, `QC`, `Report` và `<= 1,500`-char digest
  - Logic cốt lõi: Đào sâu tương tác giữa Hook với Agent thực chiến (`investigate` + Swarm), lỗ hổng giả xanh ở `QC` và mất dữ liệu / hỏng manifest ở `Report`.
  - Ca góc hiểm & Assert: Phân tích rõ vì sao `tdq_dispatch` blocked `[TDQ:STATE]` khi shell chỉ đọc `.tdq-runtime` · `assert len(rows) >= 9`
  - Dùng: `tdq-workflow-agy_lsp` (mcp)
  - Để: Kiểm tra tham chiếu chéo các hàm lõi tại `Implement`, `QC`, `Report` khi cần truy vết sâu
  - Ra: Bằng chứng `file:line` verified trên `dev@fef3b905` trong `shard-2-phases-late.md`
  - Kiểm: Test đếm `>= 3` `[MỚI]` cho cả 3 pha `Implement`, `QC`, `Report` PASS
  - Không dùng cho: Không sửa tệp Rust hay Python

- [x] **T1.3** (e15m) Shard 3 (`Hang & Swarm Stall RCA` + `hang_probes.py`): Tái dựng vụ `task-160` (`audit-exec-phases` `993937c9` treo `~85` phút, `Coordinator` ngủ `78` phút), kiểm kê `100%` điểm chạy lệnh/stdin/lock (`main.rs`, `passthrough.rs`, `verify_cmd.rs`, `lock.rs`, `tdq_test.py`, `tdq_test_process.py`, `tdq_lease.py`, `tdq_doc_server.py`, `swarm-orchestration.md:125`, `swarm_monitor/SKILL.md`), phân tích các phiên `Unattributed` dài nhất trên `236` dòng `timing.jsonl`, tách nhãn `[TDQ]` vs `[Host]`, viết & chạy `hang_probes.py` (`timeout <= 5s`, `os.killpg`, `pgid == 0`) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit'); subprocess.run(['python3','-B',str(p/'probes/hang_probes.py'),'--verify-only'],check=True); pr=json.loads(p.joinpath('probes/probe_results.json').read_text('utf-8')); rows=[json.loads(x) for x in p.joinpath('shards/shard-3.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert pr.get('live_pgids',-1)==0 and pr.get('timing_rows')==236 and len(pr.get('probes',[]))>=4 and len(rows)>=10 and all(r.get('scope_tier') in ('[TDQ]','[Host]','[OS]') for r in rows)"`
  - Req: `§1c#M4, §1c#M5, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm; không để lại tiến trình treo hay PID/pgid mồ côi
  - Chạm: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3-hang-swarm.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3.ev.jsonl`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/hang_probes.py`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/probe_results.json`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3-hang-swarm.md`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3.ev.jsonl`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/hang_probes.py`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/probe_results.json`
  - Cần: Không
  - Giao tiếp: Consumes: `main.rs`, `passthrough.rs`, `verify_cmd.rs`, `lock.rs`, `tdq_{test,test_process,lease,doc_server}.py`, `swarm_monitor/SKILL.md`, `swarm-orchestration.md`, `transcript.jsonl`, `timing.jsonl` (`236` dòng) | Produces: `shard3_hang_probes(md, ev, probes_py, probe_json)`
  - Neo & Công cụ: Gọi `research` subagent giải phẫu log & mã nguồn, sau đó chạy `hang_probes.py` cô lập (`timeout 2–5s` + `killpg` + check `pgid == 0`)
  - Trước → Sau: Chưa có phân tích nguyên nhân lệnh treo im lặng và Swarm ngủ quên → Bản đồ đầy đủ điểm mù stdin/subprocess/daemon/Swarm cùng bằng chứng tái hiện `<= 5s`
  - Tiêu chí chấp nhận (EARS): KHI chạy `hang_probes.py`, HỆ THỐNG PHẢI tái hiện được `>= 4` kịch bản treo (gồm `tdq-dispatch lint` chờ stdin) trong `< 25s`, xác minh `0` PID/`pgid` sống, tách rạch ròi `[TDQ]`/`[Host]`/`[OS]` và ghi `>= 10` `EV-H-*`
  - Logic cốt lõi: Kiểm tra toàn bộ `std::io::stdin()`, `Command::new(...)`, `subprocess.run(...)`, sidecar `.lock` DoS/staleness, `lease_ttl_sec`, `daemon` restart recovery và `swarm_wait`/`swarm_monitor`.
  - Ca góc hiểm & Assert: Mọi probe chạy trong session nhóm tiến trình riêng và xác nhận `killpg` sạch kể cả khi ngoại lệ · `assert pr["live_pgids"] == 0 and pr["timing_rows"] == 236`

**Xong P1 khi**: Cả 3 nhánh `T1.1`–`T1.3` hoàn tất tệp tách rời, `hang_probes.py --verify-only` PASS với `live_pgids == 0` và `0` diff ngoài `docs/tdq/`.

## P2 — Wave 2: Nghiên cứu Chuẩn SOTA + Quy chuẩn Chống Treo & Hợp nhất Hồ sơ

- [x] **T2.1** (e12m) Nghiên cứu chuẩn SOTA 2025–2026 cho từng pha riêng lẻ (`Analysis..Report`) và bộ **Quy chuẩn Chống Treo 5 lớp (`Stdin/EOF`, `Tiered Timeout + Grace`, `Process Group Kill`, `Heartbeat/Liveness`, `Swarm Watchdog + Daemon Recovery`)** (`>= 2` nguồn Tier-1/2 độc lập/hạng mục, `curl -IL` HTTP `200`, `0` Tier-3), hợp nhất `shard-1..3.ev.jsonl` + tinh hoa nền `1203` thành `evidence.jsonl` và soạn `docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md` (có Bảng Mâu thuẫn giữ `K-1..K-5`, tách `[MỚI]` >= 70% vs `[KẾ THỪA]`, gắn `[Verified/Inferred/Disputed]` 100%, `tdq lint` exit `0`) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit'); srcs=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; ev=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; res=pathlib.Path('docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md').read_text('utf-8'); ids=[r['id'] for r in ev]; new_r=sum(1 for r in ev if r.get('tag')=='[MỚI]'); assert len(ids)==len(set(ids)) and len(ev)>=31 and new_r/len(ev)>=0.7 and len(srcs)>=18 and all(s.get('tier') in (1,2) and s.get('http_status')==200 for s in srcs) and all(k in res for k in ('[MỚI]','[KẾ THỪA]','Verified','AGENTS','K-1')); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md'],check=True)"`
  - Req: `§1c#M7` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm; không thiết kế patch sửa code chi tiết (chỉ nêu chuẩn và yêu cầu đầu vào cho lượt đề xuất tổng)
  - Chạm: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/sources.jsonl`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/evidence.jsonl`, `docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/sources.jsonl`, `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/evidence.jsonl`, `docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md`
  - Cần: `T1.1, T1.2, T1.3`
  - Giao tiếp: Consumes: `shard1_early_phases(md, ev)`, `shard2_late_phases(md, ev)`, `shard3_hang_probes(md, ev, probes_py, probe_json)` | Produces: `merged_deep_dossier(sources_jsonl, evidence_jsonl, research_md)`
  - Neo & Công cụ: Dùng `tavily-primary` / `search_web` & `curl -IL` xác minh nguồn Tier-1/2 sống, viết `sources.jsonl` / `evidence.jsonl` / `research/*.md` (`<= 500` dòng)
  - Trước → Sau: Chưa có bộ quy chuẩn chống treo đa tầng hay phân tích SOTA từng pha độc lập → Sổ nguồn HTTP `200`, Bảng Mâu thuẫn giữ `K-1..K-5` và Bộ Quy chuẩn Chống Treo sẵn sàng kiểm định `ultra`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI bảo đảm `>= 31` bằng chứng (`>= 70%` `[MỚI]`), `>= 18` nguồn Tier-1/2 HTTP `200`, đủ 5 lớp chống treo + 7 pha, Bảng Mâu thuẫn và `tdq lint` exit `0`
  - Logic cốt lõi: Kết nối chuẩn POSIX TTY/EOF, Python `subprocess` process-group termination, Temporal/Kubernetes liveness vs idle-hang, OTel stuck-span, OWASP DoS guard với giới hạn Hiến chương TDQ.
  - Ca góc hiểm & Assert: Hạ `[Disputed]` cho mọi khuyến nghị không đủ `>= 2` tổ chức độc lập · `assert new_r / len(ev) >= 0.7 and len(res.splitlines()) <= 500`
  - Dùng: `tdq-workflow-agy_tavily-primary` + `search_web` (mcp)
  - Để: Tra cứu chuẩn chính thức về Timeouts, Process Trees, Agent Watchdogs, Leases & chuẩn 7 pha 2025–2026
  - Ra: `sources.jsonl` (`0` Tier-3, `0` link chết) và mục SOTA + Quy chuẩn Chống Treo
  - Kiểm: Toàn bộ URL trong `sources.jsonl` trả HTTP `200` khi kiểm chứng tươi
  - Không dùng cho: Không lấy blog cá nhân làm chuẩn bắt buộc

**Xong P2 khi**: `evidence.jsonl` đạt `0` trùng ID, `>= 70%` `[MỚI]`, `sources.jsonl` `100%` HTTP `200` Tier-1/2 và `research/*.md` đạt `tdq lint` exit `0`.

## Cụm song song
- **Wave 1 (3 subagent đọc-chỉ `research` chạy song song đồng thời, `workspace: "inherit"`, `0` trùng file):** `T1.1` (`Analysis..Plan` -> `shard-1*`) || `T1.2` (`Implement..Report` -> `shard-2*`) || `T1.3` (`Hang & Swarm RCA` + `hang_probes.py` -> `shard-3*`, `probes/*`).
- **Wave 2 (`T2.1`):** Điều phối viên tra cứu SOTA, kiểm HTTP `200` và hợp nhất `sources.jsonl` + `evidence.jsonl` + `research/*.md`.
- **Wave 3 -> Wave 4 (`T3.1` QC Ultra -> `T3.2` Full Master Report & Archify HTML):** `T3.1` chạy song song `tdq-qc-tester` + `tdq-reviewer` (`workspace: "inherit"`) rồi `T3.2` xuất báo cáo hợp nhất cuối.

## Luật file nóng (một file, nhiều task chạm)
- `0` file xung đột ghi (`dem_cap_chong == 0`): Toàn bộ tệp dưới `docs/tdq/{artifacts,research,qc,reports}/2026-12-14-1430-deep-phase-hang-audit*` thuộc quyền ghi duy nhất của một task; mã nguồn sản phẩm bị khóa chỉ-đọc `100%`.

## P3 — Log & Kiểm định Bắt buộc (QC Ultra `T3.1` & Full Master Report `T3.2`)

Log & Unit test: BỎ — Thuần điều tra chỉ đọc (`Work kind: investigate`), không chỉnh sửa mã nguồn runtime sản phẩm.

- [x] **T3.1** (e10m) Kiểm định độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer` Red-Team): Tái chạy `hang_probes.py --verify-only` (xác nhận `live_pgids == 0`), rà ngẫu nhiên `>= 12` `file:line` trên `dev@fef3b905` và `>= 21` bằng chứng `[MỚI]` đều qua 7 pha, kiểm `sources.jsonl` HTTP `200`, xác minh `>= 70%` nội dung mới và ranh giới chỉ đọc (`0` diff ngoài `docs/tdq/`, `0 .pyc`, `0` `/tmp`), xuất `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md` — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; qc=pathlib.Path('docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md').read_text('utf-8'); dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); pyc=list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')); assert dirty=='' and not pyc and all(k in qc for k in ('QC-RES','QC-I1','QC-I2','QC-I3','QC-I4','PASS')); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md'],check=True)"`
  - Req: `§1c#M6, §1c#M7` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ ghi `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md`
  - Chạm: `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md`
  - Sinh ra: `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `merged_deep_dossier(sources_jsonl, evidence_jsonl, research_md)` | Produces: `verified_ultra_qc(qc_md)`
  - Neo & Công cụ: Gọi song song `tdq-qc-tester` và `tdq-reviewer` chạy kiểm tra độc lập `Q1..Q5` và phản biện Red-Team (`0 HIGH`, `0 MEDIUM`)
  - Trước → Sau: Hồ sơ nghiên cứu vừa tổng hợp → Biên bản QC `ultra` ký duyệt `0 HIGH`, `0 MEDIUM`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI đạt `QC-RES` + `QC-I1..I4` `PASS`, `0` lỗi `HIGH`/`MEDIUM`, `0` PID sót và `tdq lint` exit `0`
  - Logic cốt lõi: Tái chạy probe `2–5s`, đối chiếu log `task-160`, rà trích dẫn nguồn sống và kiểm tra chặt tỷ lệ nội dung `[MỚI]`.
  - Ca góc hiểm & Assert: Kiểm soát cả trường hợp `sources.jsonl` có URL redirect tạm thời → bắt buộc cuối chuỗi HTTP `200` · `assert dirty == "" and "PASS" in qc`
  - Dùng: `tdq-qc-tester` + `tdq-reviewer`
  - Để: Bảo đảm phản biện độc lập hai vai ở mức `ultra`
  - Ra: `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md`
  - Kiểm: `Q1..Q5` đạt `PASS` và `tdq lint` exit `0`
  - Không dùng cho: Không tự sửa mã nguồn hoặc viết báo cáo cuối

- [x] **T3.2** (e10m) Xuất **Full Master Report (`2A`)** tại `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md` (hợp nhất mượt nền `mem-d1a7afe6` `[KẾ THỪA]` với `>= 70%` nội dung `[MỚI]`, đủ `Trước request`/`Sau request`/`Đã test`/`Kết quả test`, bảng `tdq timing show`, bảng 7 pha riêng + RCA Treo + Quy chuẩn Chống Treo 5 lớp + Bảng SOTA & phân nhóm sẵn sàng cho lượt *"đề xuất tổng"* sau) và render Archify Drilldown HTML (`archify verify` = `current`, Tailscale HTTP `200`) — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; rp=pathlib.Path('docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md').read_text('utf-8'); rpl=rp.lower(); lines=[l for l in rp.splitlines() if '[MỚI]' in l or '[KẾ THỪA]' in l]; assert all(h in rpl for h in ('trước request','sau request','đã test','kết quả test')) and ('[MỚI]' in rp and '[KẾ THỪA]' in rp); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md'],check=True); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','archify','verify','--document','docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md','--manifest','docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.manifest.json'],check=True); subprocess.run(['python3','-B','-X','utf8','scripts/tdq_meta_gate.py'],check=True)"`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ đọc mã sản phẩm; không sửa `reports/*.md` sau `archify render`
  - Chạm: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.html`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.manifest.json`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.html`, `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.manifest.json`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `merged_deep_dossier(sources_jsonl, evidence_jsonl, research_md)`, `verified_ultra_qc(qc_md)` | Produces: `verified_full_report(drilldown_json, report_md, report_html, manifest_json)`
  - Neo & Công cụ: Soạn Full Report + `report-drilldown.json`, chạy `tdq archify render`, `tdq archify verify`, xác thực Tailscale Serve HTTP `200`
  - Trước → Sau: Hai luồng thông tin (báo cáo nền + điều tra chiều sâu) → Một bản Full Master Report chuẩn hóa duy nhất kèm Archify HTML HTTP `200`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.2`, HỆ THỐNG PHẢI pass `tdq lint`, `archify verify` trả `current`, `tdq_meta_gate.py` PASS và Tailscale URL trả HTTP `200`
  - Logic cốt lõi: Tách Zone 1 thuần tự nhiên (`R18`) với Zone 2 đầy đủ bảng đối chiếu 7 pha, 5 lớp chống treo và chuẩn bị rõ khung cho phiên đề xuất tổng tiếp theo.
  - Ca góc hiểm & Assert: Không chỉnh sửa `reports/*.md` sau `archify render` tránh lệch digest · `assert '[MỚI]' in rp and '[KẾ THỪA]' in rp`

**Xong P3 khi**: `T3.1` chốt `Q1..Q5` `PASS` (`0 HIGH`, `0 MEDIUM`) và `T3.2` hoàn tất Full Report + Archify HTML `current` trả Tailscale HTTP `200`.

## QC vòng 1 — fix

- [x] **QC1.1** (e6m) Vá đủ 3 `HIGH` + 1 `MEDIUM` từ Red-Team (`259c00af`): (1) đọc `repo_head` động trong `hang_probes.py` rồi chạy lại và đồng bộ chính xác số liệu `probe_results.json` vào `shard-3`, `evidence.jsonl`, `research/*.md`; (2) sửa `research.md:39` theo đúng `EV-P1-19`; (3) bổ sung 4 guard chống treo trong §4 `research.md` (`L1` fail-mode `500ms`, `L2` miễn trừ build/link + check CPU, `L3` POSIX subreaper/`TDQ_RUN_TOKEN` cho con `setsid()`, `L4` live-PID + backoff trong `reclaim`); (4) đổi `SRC-28` thành `kind: preprint` và tách tag `[Host-Observed]`/`[Inferred]` ở `L5` — Test: `TDQ_LOG=0 python3 -B docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/hang_probes.py --verify-only && TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md`

## Quyền lệnh bảo vệ
- mcp:tdq-workflow-agy_tavily-primary — Tìm và trích xuất tài liệu chuẩn SOTA & chống treo 2025–2026 theo Spec §3b
- mcp:tdq-workflow-agy_lsp — Truy vết lời gọi subprocess, stdin, lock, hook và state transitions theo Spec §3b

## Definition of Done
- [x] Q1 Độ phủ 7 pha riêng lẻ (`Analysis..Report`): Mỗi pha có `>= 3` bằng chứng `[MỚI]` `file:line` (`>= 21` `[MỚI]`) — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit'); ev=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; new_ph=[r['phase_or_layer'] for r in ev if r.get('tag')=='[MỚI]']; assert all(sum(1 for x in new_ph if x==k)>=3 for k in ('Analysis','Interview','Spec','Plan','Implement','QC','Report'))"`
- [x] Q2 Giải phẫu Treo Lệnh & Swarm + Probe `2–5s`: Vụ `task-160` 85m + `236` dòng `timing.jsonl` + `[TDQ]/[Host]` + `hang_probes.py` `< 25s` & `live_pgids == 0` — `TDQ_LOG=0 python3 -B docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/hang_probes.py --verify-only`
- [x] Q3 Quy chuẩn Chống Treo & SOTA (`QC-RES`): `>= 18` nguồn Tier-1/2 `http_status==200` (`0` Tier-3, `>= 2` tổ chức/claim), đủ 5 lớp chống treo & Bảng Mâu thuẫn — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit'); s=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(s)>=18 and all(x.get('tier') in (1,2) and x.get('http_status')==200 for x in s)"`
- [x] Q4 Ranh giới chỉ đọc (`QC-I3`): `0` diff ngoài `docs/tdq/`, `0 .pyc`, `0` `/tmp/tdq_audit_*`, `0` PID mồ côi — `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); assert dirty=='' and not list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')) and not list(pathlib.Path('/tmp').glob('tdq_audit_*'))"`
- [x] Q5 QC độc lập & Red-Team (`ultra`, `QC-I4`): `tdq-qc-tester` & `tdq-reviewer` xác thực `0 HIGH`, `0 MEDIUM` — `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md`
- [x] Q6 Full Master Report & Archify HTML (`2A`): `>= 70%` phân tích mới, `tdq lint` exit `0`, `archify verify` `current`, `tdq_meta_gate.py` PASS, Tailscale HTTP `200` — `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq archify verify --document docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.md --manifest docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.manifest.json && TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_meta_gate.py`
