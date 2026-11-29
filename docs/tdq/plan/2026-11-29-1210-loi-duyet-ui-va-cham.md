# PLAN — Điều tra lỗi duyệt UI ở gate, lệch kênh UI/chat và xử lý chậm gần đây

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-1210-loi-duyet-ui-va-cham.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — đo thực tế tdq_bench (he-so-agent 1.5) đạt Winner: đội (nhanh hơn 3.0 phút: 9.2 phút vs 12.2 phút với 6 task / 3 wave Chạm rời nhau, không nhãn mcp) (ĐỀ XUẤT, user chốt lúc duyệt)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch gồm bốn đợt để điều tra ba vấn đề chính. Ba trục chạy song song kiểm chứng lỗi nút duyệt UI bị chặn, sự lệch kênh hỏi-duyệt và các nguyên nhân làm chậm gần đây. Kết quả được tổng hợp vào sổ bằng chứng, kiểm định chéo và đóng gói sẵn để chuyển sang sửa mã.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Điều tra song song 3 trục & Nghiên cứu triệt để
- P2 — Hội tụ bằng chứng & Nháp Báo cáo + Gói nâng build
- P3 — Log & Test bắt buộc cho công cụ benchmark
- P4 — Kiểm định QC-I1..I4 & Xuất Archify HTML
- Cụm song song
- Luật file nóng
- Definition of Done

## Phân bổ Model & Effort
<!-- i18n-allow: canonical model/effort plan allocation table -->
> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T1.1`) | `tdq-debugger` | `inherit` | `high` | Phân tích luồng Rust/hooks payload `ask_question` và kiểm chứng đối chứng `H1` |
| `implement` (`T1.2`) | `tdq-explorer` | `flash` | `high` | Quét toàn bộ điểm hỏi UI/chat trong `skills/` + `rules/` và tra cứu tài liệu Antigravity (`H2`) |
| `implement` (`T1.3`) | `tdq-implementer` | `inherit` | `high` | Tác giả `bench_latency.py` và phân rã `timing.jsonl` đa tầng (`H3`) |
| `implement` (`T2.1`, `T3.1`) | `self` (leader) / `tdq-implementer` | `inherit` | `high` | Hội tụ `evidence.jsonl`, nháp báo cáo RCA và test `bench_latency.py` |
| `qc` & `report` (`T4.1`) | `self` (leader) | `inherit` | `high` | Đối chiếu `QC-I1..I4`, tái chạy test benchmark, render/verify Archify HTML & `tdq_meta_gate` |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → tạo kiểm chứng trước (đỏ) → chạy phân tích/script → đạt xanh → đổi sang `[x]` NGAY vào file này.
3. Không sửa mã nguồn sản phẩm ngoài `docs/`; script benchmark chỉ đặt trong `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/`.
4. Mọi khẳng định gốc rễ gắn ID `[EV-xxx]` trỏ `path:line` thật; không bịa số liệu hay bỏ sót giả thuyết trái chiều.
5. Không commit/push cho đến khi user yêu cầu.
6. Tuân thủ 6 mã cấm cơ học (`ANTI-1`..`ANTI-6`).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ: English comments/CLI/logs (`utf8_io`, `TDQ_LOG=0` tắt log) · hàm `<= 50` dòng (`cyc <= 10`, `cog <= 15`) · `GIỮ NGUYÊN` mã sản phẩm (`Work kind: investigate`) · mọi đường dẫn ghi từ gốc repo.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `t1-1-ui-gate.ev.jsonl` (`EV-101..199`) | `T1.1` (`docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.ev.jsonl`) | `T2.1` (`evidence.jsonl`), `T4.1` (`QC-I1`) |
| `t1-2-ui-vs-chat.ev.jsonl` + `research.md` (`EV-201..299`) | `T1.2` (`docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md`) | `T2.1` (`evidence.jsonl`), `T4.1` (`QC-I1`) |
| `bench_latency.py` & `t1-3-latency.ev.jsonl` (`EV-301..399`) | `T1.3` (`docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py`) | `T2.1` (`report`), `T3.1` (`test_bench_latency.py`), `T4.1` |
| `evidence.jsonl` & `reports/2026-11-29-1210-loi-duyet-ui-va-cham.md` | `T2.1` | `T4.1` (`QC-I1..I4`, Archify HTML) |

## P1 — Điều tra song song 3 trục & Nghiên cứu triệt để

- [x] **T1.1** (e10m) Trục 1 RCA nút duyệt `ask_question` bị hook chặn tại `[TDQ:GIT]` & `[TDQ:APPROVE]` — Test: `py -3 -X utf8 -c "import json, pathlib; p = pathlib.Path('docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.ev.jsonl'); rows = [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows) >= 3 and all({'id','claim','file','line','confidence'} <= r.keys() for r in rows)"`
  - Dùng: `agy-customizations`
  - Để: kiểm tra cơ chế tải plugin, `hooks.json` reload lifecycle và routing sự kiện của Antigravity trước bước kết luận `H1`
  - Ra: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.md`
  - Kiểm: `py -3 -X utf8 -c "import pathlib; t = pathlib.Path('docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.md').read_text(encoding='utf-8'); assert 'Point-of-Commitment' in t and 'PostToolUse' in t"`
  - Không dùng cho: không đọc hay sửa file cấu hình hệ thống ngoài `~/.gemini/config/plugins/tdq-workflow-agy/`
  - Req: `§1 mục tiêu 1, §3c Bước 1` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `hooks/` và `~/.gemini/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-1-ui-gate.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/src/events/{post_tool_use,pre_tool_use,pre_invocation}.rs`, `docs/tdq/.tdq-runtime/turns-abe6cf12-*.jsonl`, `~/.gemini/config/plugins/tdq-workflow-agy/hooks.json` | Produces: `t1-1-ui-gate.{md,ev.jsonl}` (`EV-101..`)
  - Neo & Công cụ: `Write` file mới `t1-1-ui-gate.md` và `t1-1-ui-gate.ev.jsonl` (cơ sở: §3c Bước 1)
  - Trước → Sau: Chưa tách được IDE host drop `PostToolUse` hay reload `hooks.json` hay schema payload → Kết luận rõ `Point-of-Commitment` kèm `EV-101..`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất đối chiếu, HỆ THỐNG PHẢI ghi tối thiểu `3` bằng chứng có `file:line` thật và phép thử loại trừ giả thuyết
  - Logic cốt lõi: So sánh dấu vết thực tế lúc `ask_question` chọn lane (`12:12`), lúc `[TDQ:GIT]` (`11:58`) và `[TDQ:APPROVE]` (`12:25`), kiểm tra vòng đời nạp plugin của Antigravity vs cấu trúc JSON `PostToolUse`.
  - Ca góc hiểm & Assert: Phân biệt ca chọn option preset vs gõ `Other` (`duyệt spec`); `assert len(rows) >= 3` với đủ 5 khóa schema.

- [x] **T1.2** (e10m) Trục 2 Kiểm toán lệch UI vs Chat trong `skills/` + Research phương án triệt để (`>= 2` kiến trúc) — Test: `py -3 -X utf8 -c "import json, pathlib; t = pathlib.Path('docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md').read_text(encoding='utf-8'); ev = [json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-2-ui-vs-chat.ev.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; assert 'Phương án 1' in t and 'Phương án 2' in t and len(ev) >= 3"`
  - Dùng: `antigravity-guide`
  - Để: đối chiếu đặc tả Antigravity 2.0 về `ask_question`, sidecar/transcript hook và tìm phương án `100%` UI giữ chặt 4 chốt an toàn
  - Ra: `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md`
  - Kiểm: `py -3 -X utf8 -c "import pathlib; t = pathlib.Path('docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md').read_text(encoding='utf-8'); assert 'Phương án 1' in t and 'Phương án 2' in t"`
  - Không dùng cho: không đánh giá hiệu năng runtime hoặc sửa file skill/rule nguồn
  - Req: `§1 mục tiêu 2, §2 #1, §3c Bước 2` · Ngoài phạm vi: `GIỮ NGUYÊN` tất cả tệp trong `skills/` và `rules/`
  - Chạm: `docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-2-ui-vs-chat.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `skills/tdq-{intake,spec,plan,build,conventions}/`, `plugins/tdq-workflow-agy/rules/`, `search_web` Antigravity hooks docs | Produces: `research/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `t1-2-ui-vs-chat.ev.jsonl`
  - Neo & Công cụ: `Write` file mới `research/2026-11-29-1210-loi-duyet-ui-va-cham.md` và `t1-2-ui-vs-chat.ev.jsonl`
  - Trước → Sau: Chưa kiểm kê đủ chỗ lệch câu lệnh giữa skills và chưa có thiết kế thay thế cho `PostToolUse` → Bản đồ `100%` điểm hỏi và >= 2 phương án triệt để
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất research, HỆ THỐNG PHẢI liệt kê đủ vị trí lệch kênh ở `skills/` và tối thiểu 2 phương án đánh đổi rõ bảo mật/UX
  - Logic cốt lõi: Quét toàn bộ mẫu câu hỏi-duyệt ở `skills/` + `rules/` + `tools/patches/`, dùng `search_web` và `antigravity-guide` khảo sát giải pháp đọc transcript/PreInvocation thay `PostToolUse`.
  - Ca góc hiểm & Assert: Tách rõ nhánh CLI thuần không có popup UI; `assert 'Phương án 1' in t and 'Phương án 2' in t`.

- [x] **T1.3** (e12m) Trục 3 Viết `bench_latency.py` & đo định lượng nguyên nhân chậm gần đây (`N >= 5` mẫu/khâu) — Test: `py -3 -X utf8 docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py --runs 5 --out docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.json`
  - Req: `§1 mục tiêu 3, §2 #2, §3c Bước 3` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm `scripts/` & `hooks/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bench_latency.py`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `docs/tdq/timing.jsonl`, `docs/workinglog/`, `tdq-dispatch.exe`, `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_archify.py`, `scripts/rtk_integration.py` | Produces: `bench_latency.py`, `t1-3-latency.{md,json,ev.jsonl}`
  - Neo & Công cụ: `Write` script benchmark mới (`summarize_samples`, `measure_subprocess`) + ghi `t1-3-latency.{md,ev.jsonl}`
  - Trước → Sau: Mới thấy cảm giác tổng thời gian dài (`timing.jsonl`) → Tách rõ ms/giây cho từng thành phần từ `SessionStart`, `caveman`, `rtk`, `Archify` tới `xdist`
  - Tiêu chí chấp nhận (EARS): KHI chạy `--runs 5`, HỆ THỐNG PHẢI xuất JSON hợp lệ với `samples == 5` ở mọi khâu đo và bật/tắt chuẩn `TDQ_LOG=0/1`
  - Logic cốt lõi: Phân rã ~30 dòng cuối `timing.jsonl` tách chờ user với thi hành máy, đo lặp 5 lần từng khâu trên thư mục tạm cô lập (`tempfile`), kết xuất bảng ms median/p95.
  - Ca góc hiểm & Assert: Input rỗng trong `summarize_samples([])` ném `ValueError`; `assert all(row['samples'] == 5 and row['median_ms'] >= 0 for row in data['benchmarks'])`.

**Xong P1 khi**: Cả 3 trục hoàn thành và sinh đủ 3 tập bằng chứng `.ev.jsonl`, `research.md`, `t1-1-ui-gate.md`, `t1-3-latency.{md,json}`.

## P2 — Hội tụ bằng chứng & Nháp Báo cáo + Gói nâng build

- [x] **T2.1** (e8m) Hợp nhất `evidence.jsonl`, chốt bảng nguyên nhân gốc rễ, phương án & gói `escalate-to-build` — Test: `py -3 -X utf8 -c "import json, pathlib; p = pathlib.Path('docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md'); r = pathlib.Path('docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/evidence.jsonl'); rows = [json.loads(l) for l in r.read_text(encoding='utf-8').splitlines() if l.strip()]; assert p.is_file() and 'Point-of-Commitment' in p.read_text(encoding='utf-8') and 'escalate-to-build' in p.read_text(encoding='utf-8') and len(rows) >= 9"`
  - Req: `§2 #2-#3, §3c Bước 4` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm và không tự chạy `escalate-to-build`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/evidence.jsonl`, `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`
  - Cần: `T1.1, T1.2, T1.3`
  - Giao tiếp: Consumes: `t1-1-ui-gate.{md,ev.jsonl}`, `research.md`, `t1-2-ui-vs-chat.ev.jsonl`, `t1-3-latency.{md,json,ev.jsonl}` | Produces: `evidence.jsonl`, `reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`
  - Neo & Công cụ: `Write` `evidence.jsonl` và `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md` (kèm `Tóm tắt dễ hiểu` + 4 mục chuẩn)
  - Trước → Sau: Bằng chứng nằm rời 3 shard → Hội tụ 1 báo cáo mạch lạc Trước → Sau → Đã kiểm chứng kèm bảng file nâng `escalate-to-build`
  - Tiêu chí chấp nhận (EARS): KHI hợp nhất xong, HỆ THỐNG PHẢI giữ `0` ID `[EV-xxx]` trùng nhau và trình bày đủ 3 vấn đề kèm phương án triệt để
  - Logic cốt lõi: Gộp tuần tự `t1-1`, `t1-2`, `t1-3` `.ev.jsonl`, tổng hợp bảng nguyên nhân gốc rễ, ma trận xếp hạng phương án và danh sách file/hàm tác động dự kiến cho `build`.
  - Ca góc hiểm & Assert: Chỉ chèn trích dẫn có thật từ 3 shard; `assert len({r['id'] for r in rows}) == len(rows) >= 9`.

**Xong P2 khi**: `evidence.jsonl` hội tụ đủ bằng chứng và báo cáo RCA có đủ 4 phần theo `AGENTS.md` + bảng gói `escalate-to-build`.

## P3 — Log & Test bắt buộc cho công cụ benchmark

- [x] **T3.1** (e4m) Kiểm chứng `bench_latency.py` có `TDQ_LOG=1/0` chuẩn và viết unit test thực `test_bench_latency.py` — Test: `py -3 -X utf8 -m pytest docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py -v`
  - Req: `§4 (log service + unit check script artifact)` · Ngoài phạm vi: `GIỮ NGUYÊN` `tests/` của repo sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py`
  - Cần: `T1.3`
  - Giao tiếp: Consumes: `bench_latency.py` (`summarize_samples`) | Produces: `test_bench_latency.py`
  - Neo & Công cụ: `Write` `test_bench_latency.py` dùng `unittest`/`pytest` chạy thật subprocess và helper
  - Trước → Sau: Chưa có unit test tự động khóa thống kê và cờ log cho script đo → Suite kiểm chứng `TDQ_LOG=0/1` và tính median/p95 chính xác
  - Tiêu chí chấp nhận (EARS): KHI chạy `pytest`, HỆ THỐNG PHẢI pass 100% ca test gồm kiểm tra `TDQ_LOG=0` trả 0 byte stderr và lỗi khi rỗng
  - Logic cốt lõi: Gọi thật `bench_latency.py` qua subprocess với `TDQ_LOG=1` và `TDQ_LOG=0`, kiểm hàm `summarize_samples([10.0, 20.0, 30.0])` và ngoại lệ `ValueError` khi đầu vào rỗng.
  - Ca góc hiểm & Assert: Rỗng input gây `ValueError`; `assert res['median_ms'] == 20.0 and proc0.stderr == b''`.

**Xong P3 khi**: `pytest` chạy `test_bench_latency.py` đạt xanh `100%`.

## P4 — Kiểm định QC-I1..I4 & Xuất Archify HTML

- [x] **T4.1** (e6m) Kiểm định `QC-I1..I4` mức `full`, tái chạy benchmark, vẽ + verify Archify HTML và chạy `tdq_meta_gate` — Test: `py -3 -X utf8 scripts/tdq_meta_gate.py --files docs/tdq/spec/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/plan/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`
  - Req: `§2 #4, §6 Q1..Q4, invest-mode QC-I1..I4` · Ngoài phạm vi: `GIỮ NGUYÊN` mã sản phẩm ngoài `docs/`
  - Chạm: `docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/bao-cao.archify.md`, `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.html`
  - Cần: `T2.1, T3.1`
  - Giao tiếp: Consumes: `evidence.jsonl`, `reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`, `bench_latency.py` | Produces: `qc/...md`, `bao-cao.archify.md`, `reports/...html` (`current`)
  - Neo & Công cụ: `Write` biên bản QC + `bao-cao.archify.md`, chạy `tdq_archify.py render/verify` và `tdq_meta_gate.py`
  - Trước → Sau: Bản nháp báo cáo chưa kiểm chứng chéo và chưa có sơ đồ HTML → Biên bản QC đầy đủ `QC-I1..I4` kèm HTML `current`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `QC`, HỆ THỐNG PHẢI xác nhận `100%` `[EV-xxx]` và `path:line` tồn tại, `tdq_archify verify` đạt `current` và `meta_gate` PASS
  - Logic cốt lõi: Kiểm tra tồn tại toàn bộ `file:line` của `evidence.jsonl` (`QC-I1`/`I2`), bổ sung phản biện Red-Team (`QC-I3`) và nhãn tin cậy `QC-I4`, tái chạy `pytest` `test_bench_latency.py`, render/verify HTML rồi mở cổng hỏi đóng nhánh hay `escalate-to-build`.
  - Ca góc hiểm & Assert: Chặn mọi citation không tồn tại; `assert status == 'current'` và `git diff --name-only` chỉ gồm `docs/`.

**Xong P4 khi**: `Q1`–`Q4` đạt PASS 100%, `tdq_archify verify` đạt `current`, `tdq_meta_gate` PASS và sẵn sàng trình kết quả.

## Cụm song song

- **Đợt 1 (3 trục song song):** `T1.1` (Trục 1 UI gate + `agy-customizations`), `T1.2` (Trục 2 UI/chat + `antigravity-guide` + research), `T1.3` (Trục 3 profiling + `bench_latency.py`). Cả 3 dùng `Chạm:` rời nhau hoàn toàn.
- **Đợt 2:** `T2.1` (hội tụ `evidence.jsonl` & nháp báo cáo sau `T1.1, T1.2, T1.3`) song song `T3.1` (unit test + `TDQ_LOG` cho `bench_latency.py` sau `T1.3`).
- **Đợt 3:** `T4.1` (QC `QC-I1..I4`, Archify HTML và `tdq_meta_gate` sau `T2.1, T3.1`).

## Luật file nóng

Không có tệp nào bị từ `2` task trở lên khai trùng trong `Chạm:` nhờ tách mỗi trục điều tra vào file shard riêng (`t1-1`, `t1-2`, `t1-3`) rồi gộp một lần duy nhất ở `T2.1` (`evidence.jsonl`).

## Definition of Done

- [x] Q1 Hoàn tất bảng RCA kèm chuỗi bằng chứng `[EV-xxx]` trỏ `path:line` thật cho `H1` (`ask_question` bị chặn ở gate) và `H2` (lệch UI/chat ở `skills/` + `hooks/`) — `py -3 -X utf8 -c "import json, pathlib; rows = [json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/evidence.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; assert any(r['id'].startswith('EV-1') for r in rows) and any(r['id'].startswith('EV-2') for r in rows)"`
- [x] Q2 Tài liệu nghiên cứu có `>= 2` phương án xử lý triệt để đạt mục tiêu `100%` UI `ask_question` trên Antigravity (bảo toàn 4 chốt chống giả mạo) kèm bảng vùng file/hàm sẵn sàng `escalate-to-build` — `py -3 -X utf8 -c "import pathlib; t = pathlib.Path('docs/tdq/research/2026-11-29-1210-loi-duyet-ui-va-cham.md').read_text(encoding='utf-8'); r = pathlib.Path('docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md').read_text(encoding='utf-8'); assert 'Phương án 1' in t and 'Phương án 2' in t and 'escalate-to-build' in r"`
- [x] Q3 Đo đạc định lượng `H3` tách được thời gian chờ user vs độ trễ máy từ `timing.jsonl`, kèm kết quả `bench_latency.py` lặp `>= 5` lần và unit check `test_bench_latency.py` PASS — `py -3 -X utf8 -m pytest docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/test_bench_latency.py -q`
- [x] Q4 Kiểm chứng `QC-I1..I4` đạt `100%` đường dẫn thật, `doc_lint`, `tdq_meta_gate`, `tdq_archify verify` đạt `current`, và `git diff` chỉ chạm `docs/` — `py -3 -X utf8 scripts/tdq_meta_gate.py --files docs/tdq/spec/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/plan/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/qc/2026-11-29-1210-loi-duyet-ui-va-cham.md docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md`
