# PLAN — Kiểm toán Toàn Pha TDQ Workflow v2.7.0 (Chất lượng · Hiệu năng · Chuẩn SOTA)

Ngày: 2026-12-14 · Spec: ../spec/2026-12-14-1203-audit-tdq-phases.md (bản 1.1, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Mode thực thi: subagent — Phiên `/swarm` đã kích hoạt theo yêu cầu người dùng; `tdq bench mo-phong --mac-dinh --he-so-agent 1.5` đạt `T_team = 75.0 phút` vs `T_main = 83.0 phút` (`Winner: đội`, chênh lệch `8.0 phút`, 4 wave, giao 5/7 task cho subagent & giữ 2 task có hỗ trợ MCP trên điều phối viên) (MẶC ĐỊNH lúc duyệt nếu user không đổi)
Trạng thái plan: HOÀN THÀNH <!-- i18n-allow -->

> **Tóm tắt dễ hiểu:** Kế hoạch chia cuộc kiểm toán đọc-chỉ thành ba đợt nối tiếp nhau. Đợt đầu tung bốn luồng Swarm chạy song song để quét bảy pha quy trình, đo hiệu năng cô lập, thử ba dự án ngoài và tra cứu chuẩn quốc tế mới nhất. Hai đợt sau hợp nhất bằng chứng, kiểm định độc lập mức siêu nghiêm ngặt rồi xuất báo cáo hai vùng kèm sơ đồ tương tác.

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> Theo quy tắc Swarm đã cấu hình, toàn bộ worker Swarm thực thi nhiệm vụ chính dùng `gemini-4-hydrogen-xhigh` (chỉ đọc, không sửa mã sản phẩm); kiểm định viên và điều phối kế thừa model đang chạy. User có quyền đổi lúc duyệt plan.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (Wave 1: `T1.1`–`T1.4`) | 4 worker Swarm đọc-chỉ (`audit-early-phases`, `audit-exec-phases`, `audit-close-phases`, `sota-bench-architect`) | `gemini-4-hydrogen-xhigh` | `xhigh` | Chạy song song 4 shard trên `workspace: "inherit"`, chỉ ghi vào thư mục artifact tách biệt |
| `implement` (Wave 2: `T2.1`) | Worker Swarm tổng hợp (`integrator`) | `gemini-4-hydrogen-xhigh` | `xhigh` | Hợp nhất `evidence.jsonl`, lập bảng mâu thuẫn chuẩn SOTA và lộ trình `P0/P1/P2` |
| `qc` (Wave 3: `T3.1`) | `tdq-qc-tester` + `tdq-reviewer` (Red-Team) | `inherit` | `xhigh` | Kiểm định độc lập mức `ultra` (`QC-RES` + `QC-I1..I4`), chạy lại benchmark và rà soát 100% trích dẫn |
| `report` (Wave 4: `T3.2`) | Điều phối viên | `inherit` | `high` | Xuất Báo cáo hai vùng, dựng Archify Drilldown HTML WCAG 2.2 AA và kiểm HTTP `200` |

## Thiết kế Trước vs Sau
Đối chiếu `Spec §2c`:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Kiểm chứng theo pha | Nhận xét rời rạc, chưa tách lỗi bản cũ với bản mới và chưa đo tải ngữ cảnh gộp | Bốn luồng song song kiểm chứng từng pha, đo nóng lạnh cô lập và thử ba môi trường dự án ngoài |
| Đối chiếu chuẩn ngành | Đề xuất cải tiến chưa gắn đủ nguồn chuẩn độc lập hay bảng mâu thuẫn trần ngữ cảnh | Mỗi pha có chuẩn đối chiếu mới nhất, gắn nhãn độ tin cậy đầy đủ và xếp hạng lộ trình hành động rõ ràng |

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- Bất biến chỉ-đọc (`Work kind: investigate`): `0` sửa đổi ngoài `docs/tdq/`; giữ nguyên `K-1..K-5` (`schema_version = 6`, `hooks.json` 3/5); chạy Python với `-B` (`0 .pyc`), `TDQ_LOG=0` khi parse JSON; dọn sạch mọi thư mục `/tmp` thử nghiệm; mọi bản ghi `shard-*.ev.jsonl` dùng khóa `{id, phase_or_axis, severity, claim, evidence, status_v270, confidence}` với nhãn `confidence` thuộc `{"Verified", "Inferred", "Disputed"}`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `shard1_early_phases(md, ev)` (`Pha 0-2`, token budget gộp, parity repo/plugin) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-1-early-phases.md`, `shard-1.ev.jsonl` (`T1.1`) | `T2.1`, `T3.1`, `T3.2` |
| `shard2_exec_phases(md, ev)` (`Pha 2-4`, `PreToolUse`/`Stop`, khóa `Chạm:`/`nhanh_goc`, `team sweep`, Swarm) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-2-exec-phases.md`, `shard-2.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1`, `T3.2` |
| `shard3_close_phases(md, ev)` (`Pha 5-6`, `uv`/`pytest`, `idle`/`spec sync`, 3 stack `/tmp`, đa OS tĩnh) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-3-close-phases.md`, `shard-3.ev.jsonl` (`T1.3`) | `T2.1`, `T3.1`, `T3.2` |
| `shard4_sota_bench(bench_py, results_json, timing_json, sources_jsonl, md, ev)` (`n >= 20`, 235 timing, SOTA) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/{run_bench.py,bench_results.json,timing_qc_summary.json}`, `sources.jsonl`, `shards/shard-4-sota-bench.md`, `shard-4.ev.jsonl` (`T1.4`) | `T2.1`, `T3.1`, `T3.2` |
| `merged_audit_dossier(evidence_jsonl, research_md)` (Bảng mâu thuẫn, lộ trình `P0/P1/P2` Impact/Effort/Risk) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/evidence.jsonl`, `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md` (`T2.1`) | `T3.1`, `T3.2` |
| `verified_ultra_qc(qc_md)` (`QC-RES` + `QC-I1..I4` + Red-Team `0 HIGH/MEDIUM`) | `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` (`T3.1`) | `T3.2`, Cổng commit |
| `verified_final_report(drilldown_json, report_md, report_html, manifest_json)` (WCAG 2.2 AA, HTTP `200`) | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.{md,html,manifest.json}` (`T3.2`) | Cổng người dùng |

## P1 — Wave 1: Kiểm toán 7 Pha, Benchmark Cô lập, Giả lập Ngoài & Chuẩn SOTA (4 luồng Swarm)
<!-- i18n-allow: Per-Task Mini-Spec (<= 30 lines/task, cap 35) -->

- [x] **T1.1** (e12m) Shard 1 (`audit-early-phases`): Quét Pha 0 (`L0`, `init`, `domains route`, `memory`), Pha 1 (`analyze`, `interview`), Pha 2 (`spec`, `archify`), đo tổng tải token gộp từng pha (`SessionStart+rules+skill+refs+MEM`) và kiểm lệch parity giữa repo gốc với bản plugin `~/.gemini/config/plugins/tdq-workflow-agy/` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards'); md=p.joinpath('shard-1-early-phases.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-1.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=8 and all(r['id'].startswith('EV-S1-') and ':' in r.get('evidence','') for r in rows) and all(k in md for k in ('Pha 0','Pha 1','Pha 2','token','parity'))"`
  - Req: `§1c#M1, §1c#M2` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm và thư mục `~/.gemini/config/plugins/` (`0` chỉnh sửa)
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-1-early-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-1.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-1-early-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-1.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `docs/kien-truc.md`, `plugins/tdq-workflow-agy/`, `hooks/rust/tdq-dispatch/`, `scripts/`, `skills/tdq-{deep,spec}/`, `~/.gemini/config/plugins/tdq-workflow-agy/` | Produces: `shard1_early_phases(md, ev)`
  - Neo & Công cụ: Dùng `LSP` + `grep` kiểm tra `cli/mod.rs`, `domains`, `memory`, `interview.md`, `doc_lint_cmd.rs` trên `dev@fef3b905` và đối chiếu checksum bản cài user-level
  - Trước → Sau: Mới có quan sát rời rạc (routing `"resreach"` trượt, `SKILL.md` ghi `v2.6.1`, `memory` thiếu ở Rust) → Báo cáo shard đầy đủ với `file:line`, bảng tải token gộp theo pha và bảng drift repo/plugin
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.1`, HỆ THỐNG PHẢI ghi đủ mọi lỗi Pha 0–2, bảng tải token gộp (`SessionStart+rules+skill+refs+MEM`), đối chiếu parity repo↔user-plugin với `100%` `file:line` verified trên `fef3b905` và `>= 8` dòng `EV-S1-*`
  - Logic cốt lõi: Đo byte/token thực tế nạp vào context tại Pha 0→2; đối chiếu logic Rust vs Python ở `init`/`domains`/`state`/`doc_lint`; kiểm tra sai lệch phiên bản repo vs `~/.gemini/config/plugins/tdq-workflow-agy/`.
  - Ca góc hiểm & Assert: Tách rõ phiên bản `v2.6.1` đã sửa khỏi issue còn tồn tại trên `v2.7.0` (`status_v270`) · `assert all(r['confidence'] in ('Verified','Inferred','Disputed') for r in rows)`
  - Dùng: `swarm` (`gemini-4-hydrogen-xhigh`)
  - Để: Vận hành worker Swarm đọc-chỉ `gemini-4-hydrogen-xhigh` để quét Pha 0–2 và đối chiếu parity/token budget
  - Ra: `shard-1-early-phases.md` (`<= 1,500`-char digest ở đầu) và `shard-1.ev.jsonl`
  - Kiểm: Test đọc `shard-1.ev.jsonl` và kiểm `file:line` trực tiếp trên `dev@fef3b905` PASS
  - Không dùng cho: Không sửa tệp mã nguồn và không tạo worktree git

- [x] **T1.2** (e12m) Shard 2 (`audit-exec-phases`): Quét Pha 2/3 (`Plan`, `Scaffold`, `Mode`, `spec-ledger`, `tdq team`) và Pha 4 (`Implement`, Rust hooks `PreToolUse`/`Stop`, khóa `Chạm:` vs ghi `artifacts/` ở `investigate`, `WRITABLE_VIA_SET`/`nhanh_goc`, `team sweep`, xung đột `Stop` với `swarm_wait`, các mô-đun Rust phình `>= 4,000` dòng) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards'); md=p.joinpath('shard-2-exec-phases.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-2.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(rows)>=8 and all(r['id'].startswith('EV-S2-') and ':' in r.get('evidence','') for r in rows) and all(k in md for k in ('PreToolUse','Stop','nhanh_goc','spec-ledger'))"`
  - Req: `§1c#M2, §1c#M3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `hooks/rust/`, `scripts/`, `hooks.json`
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-2-exec-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-2.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-2-exec-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-2.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/src/**`, `scripts/tdq_{plan_scaffold,team,verify,state}.py`, `skills/tdq-{plan,deep}/` | Produces: `shard2_exec_phases(md, ev)`
  - Neo & Công cụ: Dùng `LSP` + `grep` kiểm tra `pre_tool_use.rs`, `stop_streak.rs`, `team_cmd.rs`, `state_cmd.rs`, `plan_cmd.rs`, `verify_cmd.rs`
  - Trước → Sau: Chưa kiểm toán đầy đủ các ma sát hậu-SDD 2.0 trên `pre_tool_use.rs` (7.9kL), `team_cmd.rs` (5.3kL), khóa `nhanh_goc`, `Stop` chặn `swarm_wait` → Bản đồ lỗi Pha 3–4 chi tiết kèm tái hiện và parity Rust↔Python
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.2`, HỆ THỐNG PHẢI chứng minh đủ ma sát lập kế hoạch, cấp sổ cái, bộ gác `Chạm:` ở `investigate`, `WRITABLE_VIA_SET`/`nhanh_goc`, `team sweep`, `Stop` vs `swarm_wait` và thống kê LOC các khối Rust lớn với `>= 8` `EV-S2-*`
  - Logic cốt lõi: Giải phẫu ranh giới ghi `docs/tdq/artifacts/` vs `~/.gemini/.../plan.json` khi `investigate`; đo chi phí và sai số `tdq plan --emit-cards`/`--check-all`; đối chiếu `pre_tool_use.rs`, `state_cmd.rs`, `team_cmd.rs`, `stop_streak.rs` với Python tương ứng.
  - Ca góc hiểm & Assert: Kiểm tra kỹ kịch bản `Q1..Qn` đang `- [ ]` trong pha `qc` khiến `Stop` chặn `swarm_wait` nếu thiếu `- [>]` · `assert all(r['id'].startswith('EV-S2-') for r in rows)`
  - Dùng: `tdq-workflow-agy_lsp` (mcp)
  - Để: Truy vết định nghĩa, tham chiếu chéo giữa `state_cmd.rs`, `pre_tool_use.rs`, `team_cmd.rs` và `scripts/*.py`
  - Ra: Bằng chứng `file:line` chính xác trên `dev@fef3b905` trong `shard-2-exec-phases.md`
  - Kiểm: Script assert `EV-S2-*` và đầy đủ từ khóa bắt buộc PASS
  - Không dùng cho: Không chỉnh sửa mã nguồn Rust hay Python

- [x] **T1.3** (e12m) Shard 3 (`audit-close-phases`): Quét Pha 5–6 (`QC`, `tdq test`/`tdq_test_receipt.py`, `tdq verify`, `Report`, `tdq spec sync`, cổng `idle`, `timing`), chạy giả lập `init -> analyze -> spec/quick -> finish` của plugin `v2.7.0` trên 3 stack `/tmp` cô lập (`greenfield`, `non-Python`, `no-uv` rồi dọn sạch `/tmp`) và kiểm tra tĩnh đa OS Win/Linux vs macOS — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards'); md=p.joinpath('shard-3-close-phases.md').read_text('utf-8'); rows=[json.loads(x) for x in p.joinpath('shard-3.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; leftovers=list(pathlib.Path('/tmp').glob('tdq_audit_*')); assert not leftovers and len(rows)>=8 and all(r['id'].startswith('EV-S3-') for r in rows) and all(k in md for k in ('greenfield','non-Python','no-uv','Win/Linux'))"`
  - Req: `§1c#M4, §1c#M6` · Ngoài phạm vi: `GIỮ NGUYÊN` repo làm việc và không để lại rác `/tmp/tdq_audit_*`; không đánh đồng thực nghiệm macOS thành runtime Windows/Linux
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-3-close-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-3.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-3-close-phases.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-3.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/tdq_{test_receipt,spec_sync,finish,archify}.py`, `hooks/rust/.../{finish_cmd,spec_cmd,verify_cmd}.rs`, `install.{py,sh,ps1}`, `~/.gemini/config/plugins/tdq-workflow-agy/` | Produces: `shard3_close_phases(md, ev)`
  - Neo & Công cụ: `run_command` tạo & chạy 3 project cô lập `/tmp/tdq_audit_{greenfield,nonpy,nouv}` với `try/finally` xóa sạch sau test, kèm quét tĩnh khác biệt Win/Linux/macOS (`Path`, `CRLF`, `pwsh`, binary `.exe`)
  - Trước → Sau: Mới phỏng đoán ma sát dự án ngoài (`uv` symlink ở `tdq_test_receipt.py:66`, thiếu `pytest`, lỗi `archify`/cài đặt) → Nhật ký tái hiện thật trên 3 stack độc lập và ma trận tương thích đa OS tách rõ Runtime macOS vs Static Win/Linux
  - Tiêu chí chấp nhận (EARS): KHI chạy `T1.3`, HỆ THỐNG PHẢI thực thi được vòng đời trên 3 stack `/tmp` (ghi đủ mọi mã lỗi/chặn hook trung thực), dọn sạch 100% `/tmp/tdq_audit_*`, phân tách rõ `macOS Runtime` vs `Static Win/Linux` và ghi `>= 8` dòng `EV-S3-*`
  - Logic cốt lõi: Kiểm tra Pha 5–6 (`tdq test`, `spec sync`, `finish`, `idle`); chạy giả lập 3 stack `/tmp` dùng binary/plugin user-level hoặc đường dẫn repo chỉ-đọc; đối chiếu `install.py` và đường dẫn OS.
  - Ca góc hiểm & Assert: Luôn dùng khối `try/finally` xóa thư mục `/tmp/tdq_audit_*` ngay cả khi lệnh con trả `rc != 0` · `assert not list(Path("/tmp").glob("tdq_audit_*"))`

- [x] **T1.4** (e15m) Shard 4 (`sota-bench-architect`): Viết và chạy `run_bench.py` đo cô lập (`n >= 20`, tách rõ `cold` vs `warm`, đo tỷ lệ `DELEGATE_EXIT=20` gồm `memory` thiếu trong `cli/mod.rs`), khai phá `235` dòng `timing.jsonl` (tách `v1` vs `v2` & active time) + `docs/tdq/qc/`, và nghiên cứu chuẩn SOTA 2025–2026 (`>= 1` chuẩn/pha+trục, `>= 2` nguồn Tier-1/2 độc lập/claim, `0` dead link) — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases'); b=json.loads(p.joinpath('benchmarks/bench_results.json').read_text('utf-8')); t=json.loads(p.joinpath('benchmarks/timing_qc_summary.json').read_text('utf-8')); s=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; ev=[json.loads(x) for x in p.joinpath('shards/shard-4.ev.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert b.get('n_runs',0)>=20 and 'cold' in b and 'warm' in b and 'delegate_exit_20' in b and t.get('total_rows')==235 and len(s)>=14 and all(x.get('tier') in (1,2) and x.get('http_status')==200 for x in s) and len(ev)>=8"`
  - Req: `§1c#M5, §1c#M7` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ file repo; không dùng nguồn Tier-3 làm chuẩn bắt buộc; không tự sửa code để làm đẹp số đo
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/run_bench.py`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/bench_results.json`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/timing_qc_summary.json`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/sources.jsonl`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-4-sota-bench.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-4.ev.jsonl`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/run_bench.py`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/bench_results.json`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/timing_qc_summary.json`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/sources.jsonl`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-4-sota-bench.md`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/shard-4.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64`, `scripts/*.py`, `docs/tdq/timing.jsonl`, `docs/tdq/qc/*.md`, chuẩn SOTA web | Produces: `shard4_sota_bench(bench_py, results_json, timing_json, sources_jsonl, md, ev)`
  - Neo & Công cụ: `Write` + chạy `run_bench.py` đo `min/med/p95/max` trên lệnh Rust native vs `DELEGATE_EXIT=20` Python; dùng `tavily-primary`/`search_web` & `curl` kiểm tra URL sống `http_status==200`
  - Trước → Sau: Chưa có phân bố lạnh/nóng thực đo cho bản `v2.7.0`, thiếu thống kê 235 lượt `timing.jsonl` và chưa gắn chuẩn SOTA 2025–2026 từng pha → Bộ benchmark tái lập `n >= 20`, phân tích `v1/v2` + QC pass rate và `sources.jsonl` verified
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.4`, HỆ THỐNG PHẢI xuất số liệu `min/med/p95/max` tách `cold/warm` (`n >= 20`), tỷ lệ fallback `DELEGATE_EXIT=20` (gồm `memory`), phân tích đủ 235 dòng `timing.jsonl` (`v1/v2`), tỷ lệ đạt vòng 1 trong `docs/tdq/qc/`, và `sources.jsonl` gồm `>= 14` nguồn Tier-1/2 HTTP `200` phủ đủ 7 pha + 3 trục
  - Logic cốt lõi: Đo trực tiếp binary `tdq-dispatch-darwin-arm64` và các lệnh fallback; parse an toàn cả hai schema `v1` (`model_giay`) và `v2` (`treo_tuong_giay`, `metrics`, `md_to_code`) trong `timing.jsonl`; truy xuất tài liệu gốc ISO/NIST/OWASP/OTel/Anthropic/GitHub/OpenSpec/Kiro.
  - Ca góc hiểm & Assert: Loại bỏ mẫu méo do OS cache bằng đo cold subprocess riêng hoặc lặp xen kẽ, kiểm tra mọi URL trong `sources.jsonl` trả HTTP `200` (không link chết) · `assert b["n_runs"] >= 20 and t["total_rows"] == 235`
  - Dùng: `tdq-workflow-agy_tavily-primary` + `search_web` (mcp)
  - Để: Tìm và trích xuất chuẩn quốc tế SOTA 2025–2026 cho từng pha (SDD, Agentic Eval, LLM-as-Judge, Context Engineering, Guardrails/Hooks, OTel GenAI)
  - Ra: `sources.jsonl` (`0` link chết, đủ Tier-1/2) và phần đối chiếu chuẩn trong `shard-4-sota-bench.md`
  - Kiểm: Mỗi claim có `>= 2` nguồn Tier-1/2 độc lập và `http_status == 200`
  - Không dùng cho: Không trích dẫn blog cá nhân/diễn đàn (Tier-3) làm tiêu chuẩn bắt buộc

**Xong P1 khi**: Cả 4 shard `T1.1`–`T1.4` hoàn tất 100% file đích không trùng chéo, dọn sạch `/tmp/tdq_audit_*`, chạy lại `run_bench.py` PASS và đạt `0` thay đổi ngoài `docs/tdq/`.

## P2 — Wave 2: Hợp nhất Bằng chứng, Bảng Mâu thuẫn & Tổng hợp Nghiên cứu (`integrator`)

- [x] **T2.1** (e12m) Hợp nhất `shard-1..4.ev.jsonl` thành `evidence.jsonl` (`0` trùng ID, `100%` gắn nhãn `[Verified/Inferred/Disputed]`), biên soạn `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md` gồm toàn cảnh Issue 7 pha + 3 trục trên `v2.7.0`, bộ chuẩn SOTA áp dụng từng pha, Bảng Mâu thuẫn (kèm cách nén/lượng tử hóa để giữ `AGENTS <= 2,500 B` & `K-1..K-5`) và Lộ trình cải tiến `P0 / P1 / P2` chấm `[Impact | Effort | Risk]` — Test: `TDQ_LOG=0 python3 -B -c "import json,pathlib,subprocess; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases'); rows=[json.loads(x) for x in p.joinpath('evidence.jsonl').read_text('utf-8').splitlines() if x.strip()]; ids=[r['id'] for r in rows]; res=pathlib.Path('docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md').read_text('utf-8'); assert len(rows)>=32 and len(ids)==len(set(ids)) and all(r.get('confidence') in ('Verified','Inferred','Disputed') for r in rows) and all(k in res for k in ('P0','P1','P2','Impact','Effort','Risk','Verified','AGENTS')); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md'],check=True)"`
  - Req: `§1c#M7, §1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` nguyên văn số đo từ 4 shard và giữ `0` sửa code sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/evidence.jsonl`, `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/evidence.jsonl`, `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md`
  - Tham chiếu: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/sources.jsonl`, `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/bench_results.json`
  - Cần: `T1.1, T1.2, T1.3, T1.4`
  - Giao tiếp: Consumes: `shard1_early_phases(md, ev)`, `shard2_exec_phases(md, ev)`, `shard3_close_phases(md, ev)`, `shard4_sota_bench(bench_py, results_json, timing_json, sources_jsonl, md, ev)` | Produces: `merged_audit_dossier(evidence_jsonl, research_md)`
  - Neo & Công cụ: `Write` hợp nhất sổ chứng cứ và viết hồ sơ nghiên cứu gốc dưới `<= 500` dòng; chạy `tdq lint` xác nhận `exit 0`
  - Trước → Sau: Bằng chứng nằm phân tán trên 4 shard → Sổ chứng cứ thống nhất `>= 32` dòng, bảng mâu thuẫn SOTA vs Hiến chương `K-1..K-5` và lộ trình `P0/P1/P2` sẵn sàng kiểm định `ultra`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI bảo đảm `>= 32` bằng chứng hợp nhất không trùng ID, đủ chuẩn SOTA cho `>= 7` pha + `3` trục (`>= 2` nguồn Tier-1/2/claim), có Bảng Mâu thuẫn, lộ trình `P0/P1/P2` chấm `[Impact|Effort|Risk]` và `tdq lint` trả `exit 0`
  - Logic cốt lõi: Kiểm chéo mọi issue giữa 4 shard (gỡ trùng lặp, hạ nhãn `[Disputed]` nếu thiếu `>= 2` nguồn độc lập), đối chiếu xung đột với trần `AGENTS <= 2,500 B`, xếp hạng lộ trình hành động cho vòng nâng cấp tiếp theo.
  - Ca góc hiểm & Assert: Tuyệt đối không đưa khuyến nghị chỉ dựa 1 nguồn hoặc nguồn Tier-3 vào nhóm `P0` bắt buộc · `assert len(ids) == len(set(ids)) and len(rows) >= 32`

**Xong P2 khi**: `evidence.jsonl` đạt `0` trùng ID, `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md` có đủ 7 pha + 3 trục + Bảng Mâu thuẫn + lộ trình `P0/P1/P2` và `tdq lint` trả `exit 0`.

## Cụm song song
- **Wave 1 (4 worker Swarm đọc-chỉ chạy song song đồng thời, `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`, `0` file chồng chéo):** `T1.1` (`audit-early-phases` -> `shard-1*`) || `T1.2` (`audit-exec-phases` -> `shard-2*`) || `T1.3` (`audit-close-phases` -> `shard-3*`) || `T1.4` (`sota-bench-architect` -> `benchmarks/*`, `sources.jsonl`, `shard-4*`).
- **Wave 2 (`integrator`, `gemini-4-hydrogen-xhigh`, `workspace: "inherit"`):** `T2.1` chờ `T1.1..T1.4` hoàn tất rồi hợp nhất `evidence.jsonl` & `docs/tdq/research/*.md`.
- **Wave 3 -> Wave 4 (`T3.1` kiểm định Ultra -> `T3.2` Report & Archify HTML):** `T3.1` chạy song song độc lập `tdq-qc-tester` + `tdq-reviewer` (`workspace: "inherit"`) xác thực `Q1..Q5`, sau đó `T3.2` xuất báo cáo cuối và Archify HTML `Q6`.

## Luật file nóng (một file, nhiều task chạm)
- `0` file xung đột ghi (`dem_cap_chong == 0`): Toàn bộ tệp đầu ra dưới `docs/tdq/{artifacts,research,qc,reports}/2026-12-14-1203-audit-tdq-phases*` được phân quyền ghi duy nhất cho đúng 1 task; toàn bộ mã nguồn sản phẩm (`hooks/`, `plugins/`, `scripts/`, `skills/`, `rules/`, `tests/`) khóa chỉ-đọc `100%`.

## P3 — Log & Kiểm định Bắt buộc (QC Ultra `T3.1` & Báo cáo Hai Vùng + Archify HTML `T3.2`)

Log & Unit test: BỎ — Yêu cầu thuần điều tra (`Work kind: investigate`), không chỉnh sửa hay bổ sung mã nguồn runtime sản phẩm.

- [x] **T3.1** (e10m) Kiểm định độc lập mức `ultra` (`tdq-qc-tester` + `tdq-reviewer` Red-Team): Chạy lại `run_bench.py`, kiểm tra ngẫu nhiên `file:line` trên `dev@fef3b905` và HTTP `200` của `sources.jsonl`, xác minh `QC-RES` (`>= 2` Tier-1/2 nguồn độc lập, Bảng Mâu thuẫn, 100% nhãn `[Verified/Inferred/Disputed]`) + `QC-I1..I4` (`0` diff ngoài `docs/tdq/`, `0 .pyc`, sạch `/tmp`), ghi `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; qc=pathlib.Path('docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md').read_text('utf-8'); dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); pyc=list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')); assert dirty=='' and not pyc and not list(pathlib.Path('/tmp').glob('tdq_audit_*')) and all(k in qc for k in ('QC-RES','QC-I1','QC-I2','QC-I3','QC-I4','PASS')); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md'],check=True)"`
  - Req: `§1c#M5, §1c#M6, §1c#M7, §1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ ghi `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md`
  - Chạm: `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md`
  - Sinh ra: `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `merged_audit_dossier(evidence_jsonl, research_md)`, 4 shards, `benchmarks/*`, `sources.jsonl` | Produces: `verified_ultra_qc(qc_md)`
  - Neo & Công cụ: Gọi song song `tdq-qc-tester` và `tdq-reviewer` chạy kiểm tra độc lập `Q1..Q5`, Red-Team phản biện sai lệch số liệu/nguồn và xuất biên bản `qc/*.md`
  - Trước → Sau: Hồ sơ nghiên cứu vừa tổng hợp xong → Biên bản QC `ultra` ký duyệt với `0 HIGH`, `0 MEDIUM`, toàn bộ số đo & `file:line` tái kiểm độc lập
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI xác nhận `QC-RES` và `QC-I1..I4` đạt `PASS`, `0` lỗi `HIGH`/`MEDIUM`, `0` diff ngoài `docs/tdq/`, `0 .pyc`, sạch `/tmp` và `tdq lint` exit `0`
  - Logic cốt lõi: Thực thi độc lập lại `run_bench.py`, rà ngẫu nhiên `>= 10` tham chiếu `file:line`, test sống các URL trong `sources.jsonl`, kiểm tra ranh giới tĩnh đa OS vs runtime macOS và hoàn tất bảng `Q1..Q5`.
  - Ca góc hiểm & Assert: Nếu phát hiện bất kỳ phát hiện chưa verified hoặc nguồn Tier-3 trà trộn, trả về `FAIL` và mở vòng `QC1.1` sửa ngay · `assert dirty == "" and "PASS" in qc`
  - Dùng: `tdq-qc-tester` + `tdq-reviewer`
  - Để: Bảo đảm kiểm định độc lập không thiên vị và phản biện Red-Team ở mức `ultra`
  - Ra: `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` đạt `0 HIGH`, `0 MEDIUM`
  - Kiểm: `tdq lint` trên biên bản QC trả `exit 0` và `Q1..Q5` đều `PASS`
  - Không dùng cho: Không tự sửa tệp sản phẩm hoặc tự tạo báo cáo cuối thay cho `T3.2`

- [x] **T3.2** (e10m) Xuất Báo cáo hai vùng `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md` (Zone 1 ngôn ngữ tự nhiên `0` path/flag thô, đủ `Trước request`/`Sau request`/`Đã test`/`Kết quả test`, bảng `tdq timing show`, bảng tổng hợp Issue 7 pha + chuẩn SOTA + lộ trình `P0/P1/P2`) và dựng/kiểm Archify Drilldown HTML WCAG 2.2 AA `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.{html,manifest.json}` (`archify verify` = `current`, `0` console error, Tailscale HTTP `200`) — Test: `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; rp=pathlib.Path('docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md').read_text('utf-8').lower(); assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test')); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','lint','docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md'],check=True); subprocess.run(['plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64','tdq','archify','verify','--document','docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md','--manifest','docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.manifest.json'],check=True); subprocess.run(['python3','-B','-X','utf8','scripts/tdq_meta_gate.py'],check=True)"`
  - Req: `§1c#M8` · Ngoài phạm vi: `GIỮ NGUYÊN` chỉ-đọc mã sản phẩm, không sửa `reports/*.md` sau khi đã chạy `archify render`, không tự commit/push
  - Chạm: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.html`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.manifest.json`
  - Sinh ra: `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/report-drilldown.json`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.html`, `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.manifest.json`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `merged_audit_dossier(evidence_jsonl, research_md)`, `verified_ultra_qc(qc_md)` | Produces: `verified_final_report(drilldown_json, report_md, report_html, manifest_json)`
  - Neo & Công cụ: `Write` soạn báo cáo + `report-drilldown.json`, chạy `tdq archify render --type drilldown --evidence-kind working-tree`, `tdq archify verify`, kiểm WCAG/console và xác thực Tailscale Serve HTTP `200`
  - Trước → Sau: Đã có hồ sơ nghiên cứu & QC xong → Báo cáo hai vùng sạch lỗi `tdq lint` và HTML tương tác WCAG 2.2 AA phục vụ qua Tailscale HTTPS HTTP `200`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.2`, HỆ THỐNG PHẢI xuất báo cáo hai vùng pass `tdq lint`, `archify verify` trả `current`, HTML đạt WCAG 2.2 AA & `0` console error, Tailscale URL trả HTTP `200` và `tdq_meta_gate.py` PASS
  - Logic cốt lõi: Hoàn thiện `reports/*.md` trước rồi render `report-drilldown.json` -> HTML tự chứa; kiểm tra tương phản & lỗi DOM/JS bằng headless browser hoặc kiểm tra HTML tĩnh và kiểm HTTP `200` qua Tailscale Serve.
  - Ca góc hiểm & Assert: Không sửa `reports/*.md` sau `archify render` tránh lệch hash manifest `stale` · `assert all(h in rp for h in ('trước request','sau request','đã test','kết quả test'))`

**Xong P3 khi**: `T3.1` chốt `Q1..Q5` `PASS` (`0 HIGH`, `0 MEDIUM`) và `T3.2` hoàn tất báo cáo + Archify HTML `current` trả Tailscale HTTP `200`.

## QC vòng 1 — fix

- [x] **QC1.1** (e8m) Vá đủ 3 `MEDIUM` + 2 `LOW` từ Red-Team (`a156ff6b`): (1) tách nhãn `iso_cold=True` vs `no-warmup` + `first_run_ms` + streak deny trong `run_bench.py`/`bench_results.json`; (2) lọc negations & `0\s*(?:HIGH|MEDIUM|CRITICAL|LOW)` ở `mine_qc_archive` rồi chạy lại `run_bench.py` cập nhật `timing_qc_summary.json` & `shard-4`; (3) đổi `SRC-26/27` arXiv sang `tier: 2` trong `sources.jsonl` và ghép nguồn độc lập `SRC-04/05/08` trong Bảng Mâu thuẫn `research/*.md`; (4) sửa `tdq state show` `rc=1 -> rc=2` và ghi chú mixed tokenizer ở bảng tải context `research/*.md` — Test: `TDQ_LOG=0 python3 -B docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/run_bench.py --verify-only && TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md`

## Quyền lệnh bảo vệ
- mcp:tdq-workflow-agy_tavily-primary — Tìm và trích xuất tài liệu chuẩn SOTA 2025–2026 theo Spec §3b
- mcp:tdq-workflow-agy_lsp — Tra cứu biểu tượng, tham chiếu và chẩn đoán chéo Rust/Python theo Spec §3b

## Definition of Done
- [x] Q1 Độ phủ 7 pha & 3 trục (`QC-I1`): Đủ `4` shard hoàn chỉnh (`shard-1..4`), không placeholder, `0` cặp task trùng file — `TDQ_LOG=0 python3 -B -c "import pathlib; s=list(pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards').glob('shard-*.md')); assert len(s)==4"`
- [x] Q2 Đối chiếu mã nguồn, Benchmark & Giả lập `/tmp` (`QC-I2`): `100%` issue có `file:line` trên `fef3b905`; `run_bench.py` `cold/warm` `n >= 20`, `DELEGATE_EXIT=20` rate, `235` dòng `timing.jsonl` `v1/v2`, đủ 3 stack `/tmp` (`greenfield`/`non-Python`/`no-uv`) & audit tĩnh Win/Linux — `TDQ_LOG=0 python3 -B docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/run_bench.py --verify-only`
- [x] Q3 Ranh giới chỉ đọc (`QC-I3`): `git status` & `git diff` sạch `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, `/tmp/tdq_audit_*` sạch — `TDQ_LOG=0 python3 -B -c "import pathlib,subprocess; dirty=subprocess.check_output(['git','status','--porcelain','--','hooks','plugins','scripts','skills','rules','tests','.github'],text=True).strip(); assert dirty=='' and not list(pathlib.Path('plugins/tdq-workflow-agy').rglob('*.pyc')) and not list(pathlib.Path('/tmp').glob('tdq_audit_*'))"`
- [x] Q4 Chuẩn SOTA & Sổ nguồn (`QC-RES`): `>= 1` chuẩn/pha+trục, `sources.jsonl` Tier-1/2 `>= 2` nguồn độc lập/claim, `http_status==200` (`0` dead link), Bảng Mâu thuẫn & `100%` tag `[Verified/Inferred/Disputed]` — `TDQ_LOG=0 python3 -B -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases'); s=[json.loads(x) for x in p.joinpath('sources.jsonl').read_text('utf-8').splitlines() if x.strip()]; assert len(s)>=14 and all(x.get('tier') in (1,2) and x.get('http_status')==200 for x in s)"`
- [x] Q5 QC độc lập & Red-Team mức `ultra` (`QC-I4`): `tdq-qc-tester` & `tdq-reviewer` xác nhận độc lập và phán quyết `PASS` (`0 HIGH`, `0 MEDIUM`) — `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq lint docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md`
- [x] Q6 Báo cáo, HTML WCAG & HTTP `200`: `tdq lint` trên `research`/`qc`/`report` exit `0`, `archify verify` `current`, `tdq_meta_gate.py` PASS, Tailscale HTTP `200` — `TDQ_LOG=0 plugins/tdq-workflow-agy/bin/tdq-dispatch-darwin-arm64 tdq archify verify --document docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.md --manifest docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.manifest.json && TDQ_LOG=0 python3 -B -X utf8 scripts/tdq_meta_gate.py`
