# PLAN — Phân tích và nghiên cứu tích hợp thêm vào Rust cho TDQ-Workflow

Ngày: 2026-11-28 · Spec: ../spec/2026-11-28-1153-research-toi-uu-rust-tdq.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — simulate cho đội 12,3 phút so với main 14,3 phút (chênh 2,0 phút ở hệ số agent 1,5; 4 trục P1 chạy song song không trùng file) (ĐÃ CHỐT: subagent)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch chia việc nghiên cứu thành 3 đợt gọn gàng, không chỉnh sửa mã nguồn sản phẩm. Đợt đầu tách 4 mũi điều tra độc lập đo thực tế tầng hook, nội bộ Rust, 82 lệnh CLI Python và bài toán đóng gói đa nền tảng. Hai đợt sau tổng hợp bằng chứng thành báo cáo đề xuất xếp Giỏ 1, Giỏ 2, Giỏ 3 kèm sơ đồ Archify HTML và kiểm định đầy đủ mức full.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Khảo sát song song 4 trục & thu thập bằng chứng thô
- P2 — Hợp nhất bằng chứng, viết báo cáo đề xuất & sinh Archify HTML
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- P3 — Log & kiểm định bắt buộc (`QC-I1..I4` mức `full`)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1) | 4 mũi điều tra `no_worktree` (`tdq-explorer` / `research`) | `inherit` | `medium` | Chạy song song 4 shard rời nhau dưới `docs/tdq/artifacts/<slug>/`; được phép đổi lúc duyệt |
| `implement` (P2) | Tổng hợp `evidence.jsonl`, chấm điểm ROI, viết report & Archify HTML | `inherit` | `high` | Leader chạy trực tiếp để bảo toàn mạch tổng thể và kiểm chứng từng `[EV-xxx]` |
| `qc` (P3) | Kiểm định bằng chứng `QC-I1..I4`, `doc_lint`, `Auto Meta-Gate` (`full`) | `inherit` | `high` | Mức `full` đã chốt (không dùng `tdq-qc-tester`); leo thang nếu phát hiện sai lệch nguồn |
| `report` | Hoàn tất báo cáo cuối & nhật ký làm việc | `inherit` | `medium` | Trình bày 2 tầng Layer 1 + Layer 2 + Archify HTML |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → chạy kiểm tra trước khi xác nhận đạt → thu thập bằng chứng hoặc tạo tài liệu → chạy lệnh kiểm tra PASS → đổi sang `[x]` NGAY vào file này.
3. Chế độ chỉ đọc (`work_kind=investigate`, `worktree_required: false`): tuyệt đối không tạo hay chỉnh sửa tệp nào ngoài `docs/tdq/` và `docs/workinglog/`.
4. Mọi lệnh benchmark hoặc truy vấn state chạy trên bản sao đọc hoặc chỉ đọc; lệnh nào thử nghiệm ghi tạm phải dùng `TDQ_PROJECT_DIR=<thư mục tạm>` ngay trên chính lệnh đó.
5. QC FAIL → thêm task fix gọn `QCn.x` vào mục QC của file này (không cần duyệt lại), lặp cho đến khi toàn bộ Q1–Q6 PASS.
6. Không commit hoặc push cho đến khi người dùng yêu cầu.
7. Tuân thủ nghiêm 6 mã cấm cơ học (`ANTI-1` đến `ANTI-6`) và 4 cổng bằng chứng `QC-I1..I4`.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Sau khi hoàn tất kế hoạch (Sau) |
|---|---|---|
| Dữ liệu tối ưu Rust | Chỉ có quan sát rời rạc và 9 lệnh đo nhanh ở phase `analyze` | Có 4 shard bằng chứng kèm `bench-cli.json` và sổ `evidence.jsonl` phủ kín Hook + Rust nội bộ + 82 CLI + Đóng gói |
| Thành phần chạm | Đọc toàn bộ `hooks/`, `scripts/`, `plugins/tdq-workflow-agy/`, `.github/workflows/build-rust-hooks.yml` | Chỉ ghi mới các tệp tài liệu trong `docs/tdq/artifacts/`, `docs/tdq/reports/`, `docs/tdq/qc/` và `docs/workinglog/` |

*Đối chiếu sơ đồ kiến trúc:* Theo `investigate-mode.md`, spec không bắt buộc Archify preview trước duyệt; toàn bộ WBS bên dưới ánh xạ 1-1 tới 4 đầu ra ở spec §2, 4 giả thuyết H1–H4 ở brief/spec §1, và 6 hạng mục Q1–Q6 ở spec §6.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ngôn ngữ báo cáo/shard: tiếng Việt (`doc_lang=vi`), giữ nguyên tên tệp, hàm, lệnh CLI và thông báo lỗi gốc.
- Chuẩn benchmark: 1 lượt làm nóng (warmup) + trung vị tối thiểu 5 lượt đo (riêng lệnh chậm trên 10 giây đo tối thiểu 3 lượt + `cProfile`).
- Chuẩn bằng chứng: mọi phát hiện trong shard ghi dạng dòng JSONL có `id` (`EV-A1-01`, `EV-A2-01`, `EV-A3-01`, `EV-A4-01`), `claim`, `source_path`, `line_start`, `line_end`, `measurement`, `confidence`.
- Bất biến chỉ đọc: `GIỮ NGUYÊN` 100% nội dung trong `hooks/`, `scripts/`, `plugins/`, `tests/`, `.github/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| `axis1-hooks.ev.jsonl` (H1 hook/launcher data) | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis1-hooks.ev.jsonl` (`T1.1`) | `T2.1`, `T3.1` |
| `axis2-rust-internal.ev.jsonl` (H2 internal crate profile) | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis2-rust-internal.ev.jsonl` (`T1.2`) | `T2.1`, `T3.1` |
| `bench-cli.json` + `axis3-cli-bench.ev.jsonl` (H3 CLI profile) | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/bench-cli.json` (`T1.3`) | `T2.1`, `T3.1` |
| `axis4-packaging.ev.jsonl` (H4 packaging & Python boundary) | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis4-packaging.ev.jsonl` (`T1.4`) | `T2.1`, `T3.1` |
| `evidence.jsonl` (Sổ bằng chứng hợp nhất `[EV-xxx]`) | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/evidence.jsonl` (`T2.1`) | `T2.2`, `T3.1` |
| Báo cáo đề xuất MD & Archify HTML | `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.{md,html}` (`T2.1`, `T2.2`) | `T3.1` |

## P1 — Khảo sát song song 4 trục & thu thập bằng chứng thô

- [x] **T1.1** (e12m) Trục 1: Khảo sát đường khởi chạy hook AGY/Claude Code, lớp bọc Node.js và toàn bộ nhánh `RouteOutcome::DelegatePython` (kiểm chứng H1) — Test: `py -3 -X utf8 -c "import json, pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis1-hooks.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=6 and all(pathlib.Path(r['source_path']).exists() for r in rows)"`
  - Req: `Spec §1, §2 #1, §3c Bước 1, H1` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `hooks/` và `plugins/`
  - Chạm: `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis1-hooks.md`, `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis1-hooks.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `plugins/tdq-workflow-agy/hooks.json`, `hooks/hooks.json`, `scripts/tdq_hook_launcher.mjs`, `hooks/rust/tdq-dispatch/src/` | Produces: `axis1-hooks.md`, `axis1-hooks.ev.jsonl`
  - Neo & Công cụ: `read_file` + Rust LSP `find_references` + `run_command` đo trung vị 5 lượt; tạo mới bằng `write_file`
  - Trước → Sau: Chưa tách riêng phí Node launcher, nhánh hot/cold Rust và Claude Code Python hooks → Có bảng phân rã độ trễ từng tầng kèm danh mục 100% nhánh `DelegatePython`
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra `axis1-hooks.ev.jsonl`, HỆ THỐNG PHẢI trả >= 6 bản ghi hợp lệ có `source_path` tồn tại trên đĩa và số đo trung vị từ 5 lượt sau warmup cho 3 lớp (`node launcher -> Rust`, `tdq-dispatch.exe` hot/cold, Python `dispatch.py`/Claude hooks)
  - Logic cốt lõi:
    - Quét 100% điểm `RouteOutcome::DelegatePython` trong `main.rs`, `pre_invocation.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `stop_streak.rs` và phân loại nguyên nhân (luật động, đọc transcript, state, subagent).
    - Đo trung vị 5 lượt (+ 1 warmup) cho `node tdq_hook_launcher.mjs`, `tdq-dispatch.exe` trực tiếp (`hot` và `cold`), và Python hook của Claude Code (`hooks/hooks.json`).
  - Ca góc hiểm & Assert: Phân biệt cold-start tiến trình Node trên Windows với thời gian thực thi nội bộ `ms=` trong `TDQ_LOG`; assert đường dẫn tồn tại và `len(rows) >= 6`

- [x] **T1.2** (e10m) Trục 2: Hồ sơ nội bộ crate Rust `tdq-dispatch` và giải mã nguyên nhân chênh lệch 0,62 ms so với 7,88 ms (kiểm chứng H2) — Test: `py -3 -X utf8 -c "import json, pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis2-rust-internal.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=5 and all(pathlib.Path(r['source_path']).exists() for r in rows)"`
  - Req: `Spec §1, §2 #1, §3c Bước 2, H2` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `hooks/rust/tdq-dispatch/`
  - Chạm: `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis2-rust-internal.md`, `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis2-rust-internal.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/Cargo.toml`, `src/events/pre_tool_use.rs`, `src/command_parser.rs`, `src/storage.rs`, `src/protocol.rs`, `src/lock.rs` | Produces: `axis2-rust-internal.md`, `axis2-rust-internal.ev.jsonl`
  - Neo & Công cụ: `read_file` + `run_command` grep `Regex::new`/`OnceLock`/`fs::read` và đo thời gian nội bộ `ms=` của `tdq-dispatch.exe` qua nhiều loại tool; tạo mới bằng `write_file`
  - Trước → Sau: Mới thấy hiện tượng `run_command` chậm gấp 12,7 lần `read_file` → Xác định chính xác nguyên nhân gốc (biên dịch `Regex`, I/O lặp, `Cargo.toml` release profile) kèm `file:line`
  - Tiêu chí chấp nhận (EARS): KHI đọc `axis2-rust-internal.ev.jsonl`, HỆ THỐNG PHẢI có >= 5 bằng chứng đối chiếu `file:line` giải thích khoảng cách 0,62 ms so với 7,88 ms và liệt kê rõ các tối ưu không phá hành vi
  - Logic cốt lõi:
    - Kiểm kê mọi lệnh gọi `Regex::new` (có hay không có `OnceLock`), số lần đọc tệp state/session/quota trong một lượt `PreToolUse` (`read_file` vs `edit_file` vs `run_command` vs `grep_search`).
    - Soi `Cargo.toml` (`[profile.release]`: `lto`, `codegen-units`, `opt-level`, `strip`, `panic`) và đo `ms=` thực tế trên 5 mẫu payload `PreToolUse` khác nhau.
  - Ca góc hiểm & Assert: Không nhầm chi phí đọc tệp `state.json` với chi phí biên dịch regex; đối chiếu ít nhất 2 loại payload đều đọc `state.json` để cô lập nguyên nhân; assert `len(rows) >= 5`

- [x] **T1.3** (e15m) Trục 3: Phân loại 82 script CLI Python, đo tần suất gọi thực, chạy benchmark chuẩn hóa và `cProfile` giải mã `tdq_timing.py show` (kiểm chứng H3) — Test: `py -3 -X utf8 -c "import json, pathlib; b=json.loads(pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/bench-cli.json').read_text(encoding='utf-8')); ev=[json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis3-cli-bench.ev.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(b['benchmarks'])>=12 and len(ev)>=8"`
  - Req: `Spec §1, §2 #1, §3c Bước 3, §6 Q3, H3` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ `scripts/`
  - Chạm: `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis3-cli-bench.md`, `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis3-cli-bench.ev.jsonl`, `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/bench-cli.json`
  - Cần: `Không`
  - Giao tiếp: Consumes: `scripts/*.py` (82 tệp), `skills/`, `hooks/`, `docs/workinglog/` | Produces: `axis3-cli-bench.md`, `axis3-cli-bench.ev.jsonl`, `bench-cli.json`
  - Neo & Công cụ: `run_command` chạy bộ đo Python (`warmup + >= 5 runs`, `cProfile` cho `tdq_timing.py show`) + thống kê tần suất gọi; tạo mới bằng `write_file`
  - Trước → Sau: Chưa phân tách rõ CLI chậm do spawn Python, do thuật toán lỗi hay do quét file CPU-bound → Có `bench-cli.json` >= 12 lệnh đo thực tế kèm `cProfile` phân tách rõ
  - Tiêu chí chấp nhận (EARS): KHI kiểm tra `bench-cli.json` và `axis3-cli-bench.ev.jsonl`, HỆ THỐNG PHẢI có >= 12 mục benchmark với `median_ms`, `min_ms`, `max_ms`, `runs >= 5` (riêng lệnh > 10 giây có `runs >= 3` + top hàm từ `cProfile`) và bảng phân loại đủ 82 tệp `scripts/`
  - Logic cốt lõi:
    - Chạy benchmark chuẩn hóa cho tối thiểu 12 lệnh đại diện: `tdq_state.py get`, `tdq_state.py next`, `tdq_domains.py route`, `mcp_policy.py check`, `doc_lint.py` (1 file & toàn thư mục), `i18n_check.py` (toàn repo), `tdq_meta_gate.py --changed`, `tdq_ccr.py summarize`, `tdq_transcript.py`, `tdq_timing.py show` (kèm `cProfile`), `tdq_test.py vung-cham --dry-run`/impact, `archify_registry.py`/`search_rules.py`, `skill_router.py`.
    - Thống kê tần suất gọi thực của từng CLI trong `skills/`, `hooks/` và nhật ký request gần đây để tính tổng thời gian cộng dồn mỗi request.
  - Ca góc hiểm & Assert: Tách bạch lỗi thuật toán Python trong `tdq_timing.py` (nếu có) với lợi ích thật của Rust; mọi lệnh đọc không làm bẩn `docs/tdq/state.json`; assert `len(benchmarks) >= 12` và `len(ev) >= 8`

- [x] **T1.4** (e12m) Trục 4: So sánh mô hình đóng gói Binary (multi-call vs tách binary), CI 4 nền tảng, hệ sinh thái crate Rust và ranh giới giữ lại Python (kiểm chứng H4) — Test: `py -3 -X utf8 -c "import json, pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis4-packaging.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=6 and all(pathlib.Path(r['source_path']).exists() for r in rows)"`
  - Req: `Spec §1, §2 #1, §3c Bước 4, §5, H4` · Ngoài phạm vi: `GIỮ NGUYÊN` `.github/`, `scripts/build_portable.py`, `Cargo.toml`
  - Chạm: `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis4-packaging.md`, `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/axis4-packaging.ev.jsonl`
  - Cần: `Không`
  - Giao tiếp: Consumes: `.github/workflows/build-rust-hooks.yml`, `scripts/build_portable.py`, `tests/test_rust_dispatch_parity.py`, `docs/kien-truc.md`, `plugins/tdq-workflow-agy/bin/` | Produces: `axis4-packaging.md`, `axis4-packaging.ev.jsonl`
  - Neo & Công cụ: `read_file` + `run_command` kiểm tra kích thước binary và ngân sách `APPROVED_RUNTIME_MODULES`; tạo mới bằng `write_file`
  - Trước → Sau: Chưa có cơ sở định lượng chọn multi-call hay tách binary, chưa khoanh rõ script cấm chuyển → Có bảng so sánh 2 phương án trên 6 tiêu chí, đề xuất crate Rust cụ thể và danh sách >= 8 script giữ lại ở Python
  - Tiêu chí chấp nhận (EARS): KHI đọc `axis4-packaging.md` và `axis4-packaging.ev.jsonl`, HỆ THỐNG PHẢI cung cấp >= 6 bằng chứng trên đĩa về CI 4 OS, portable packaging, parity tests, bảng so sánh multi-call so với tách binary (không đặt trần 4 MB), và >= 8 script Python không nên chuyển kèm lý do
  - Logic cốt lõi:
    - Đối chiếu quy trình phát hành `build_portable.py`, `.github/workflows/build-rust-hooks.yml`, ngân sách `APPROVED_RUNTIME_MODULES <= 161` và 23 mã AGY.
    - So sánh Phương án A (1 multi-call binary `tdq-dispatch` dùng subcommand / `argv[0]`) vs Phương án B (tách `tdq-dispatch` hook + `tdq-cli` hoặc Cargo workspace chia chung crate `tdq-core`) về kích thước phân phối, thời gian compile CI, tốc độ nạp trang binary khi chạy hook, chia sẻ mã và bảo trì.
    - Chốt ranh giới Python-retention cho nhóm setup/git/template/eval/state-write phức tạp.
  - Ca góc hiểm & Assert: Xét rủi ro phình bộ nhớ/trang đĩa làm chậm cold-start hook nếu gộp crate nặng vào `tdq-dispatch` (lập luận có kiểm chứng kích thước và cấu trúc linking); assert `len(rows) >= 6`

**Xong P1 khi**: Cả 4 shard `axis1-hooks`, `axis2-rust-internal`, `axis3-cli-bench` (+ `bench-cli.json`) và `axis4-packaging` đều tồn tại và vượt qua 4 lệnh kiểm tra ở trên.

## P2 — Hợp nhất bằng chứng, viết báo cáo đề xuất & sinh Archify HTML

- [x] **T2.1** (e12m) Hợp nhất `evidence.jsonl`, tính ma trận ROI/Rủi ro xếp Giỏ 1/2/3 và viết báo cáo đề xuất hoàn chỉnh Markdown — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`
  - Req: `Spec §2 #1–#2, §3c Bước 5, §6 Q1–Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi mã nguồn ngoài `docs/`
  - Chạm: `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/evidence.jsonl`, `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`
  - Cần: `T1.1, T1.2, T1.3, T1.4`
  - Giao tiếp: Consumes: 4 shard `axis*.ev.jsonl`, `axis*.md`, `bench-cli.json` | Produces: `evidence.jsonl`, `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`
  - Neo & Công cụ: `run_command` hợp nhất & đối chiếu `[EV-xxx]` + tạo mới báo cáo chuẩn 2 tầng bằng `write_file` + `doc_lint.py`
  - Trước → Sau: 4 shard dữ liệu thô rời rạc → Một báo cáo đề xuất hoàn chỉnh đạt chuẩn `doc_lint` gồm 4 phần bắt buộc, kết luận H1–H4, ma trận ROI xếp Giỏ 1/2/3, khuyến nghị kiến trúc đóng gói và danh sách giữ lại Python
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint.py` trên báo cáo, HỆ THỐNG PHẢI trả exit 0 với 0 vi phạm, đồng thời 100% mã `[EV-xxx]` trích dẫn trong báo cáo đều tồn tại trong `evidence.jsonl` và mỗi phát hiện lớn có nhãn `Verified`/`Single-source`/`Inferred`/`Unverified`
  - Logic cốt lõi:
    - Hợp nhất 4 file `.ev.jsonl` thành `evidence.jsonl` có ID chuẩn `[EV-001]`..`[EV-xxx]` và xác minh 100% đường dẫn + phạm vi dòng tồn tại trên đĩa.
    - Lập bảng điểm ROI/Rủi ro (Tần suất × Tiết kiệm độ trễ − Chi phí parity/bảo trì) để xếp thành Giỏ 1 (Quick Wins), Giỏ 2 (Chiến lược trung hạn), Giỏ 3 (Dài hạn/có điều kiện), và Giữ lại ở Python.
    - Viết `> **Tóm tắt dễ hiểu:**` chuẩn Layer 1 (<= 120 từ) đầu file và đủ 4 mục chuẩn report (`Trước request`, `Sau request`, `Đã test gì`, `Kết quả test ra được cái gì`) cộng mục phản biện rủi ro (`QC-I3`).
  - Ca góc hiểm & Assert: Không để lọt trích dẫn `[EV-xxx]` mồ côi hoặc con số không xuất hiện trong `bench-cli.json`; `doc_lint.py` trả exit 0

- [x] **T2.2** (e8m) Sinh bản đồ trực quan Archify HTML (hiện trạng vs kiến trúc đề xuất Rust–Python 2 tầng) và xác thực — Test: `py -3 -X utf8 scripts/tdq_archify.py verify docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html --evidence-kind working-tree`
  - Req: `Spec §2 #3, §6 Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` các báo cáo Archify cũ
  - Chạm: `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html`
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`, `evidence.jsonl` | Produces: `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html`
  - Neo & Công cụ: dùng `scripts/tdq_archify.py`; tạo mới `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html` và verify theo chuẩn `archify-lifecycle.md`
  - Trước → Sau: Chưa có sơ đồ tương tác cho báo cáo đề xuất → Có tệp HTML Archify trực quan hóa luồng Hiện trạng vs Kiến trúc đề xuất Giỏ 1/2/3 bằng nhãn tiếng Việt rõ ràng
  - Tiêu chí chấp nhận (EARS): KHI chạy `tdq_archify.py verify --evidence-kind working-tree` trên tệp HTML, HỆ THỐNG PHẢI trả exit 0 và hiển thị đủ các nút chính của 2 tầng Hook và CLI
  - Logic cốt lõi:
    - Sinh bản đồ tương tác tiếng Việt (`doc_lang=vi`) với nhãn hành động đời thường trên node/edge và chi tiết số đo + nguồn ở ngăn kéo `detail`.
    - Chạy `tdq_archify.py verify` xác nhận 0 lỗi cấu trúc/chứng cứ.
  - Ca góc hiểm & Assert: Đảm bảo mọi đường dẫn tham chiếu trong node `sources` tồn tại thực trên đĩa; exit code `verify` == 0

**Xong P2 khi**: `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` vượt qua `doc_lint.py` (exit 0) và tệp `.html` vượt qua `tdq_archify.py verify` (exit 0).

## Cụm song song

Plan gồm 3 đợt rõ rệt theo phụ thuộc `Cần:`:
- **Đợt 1 (4 task song song hoàn toàn, `worktree_required: false`):** `T1.1`, `T1.2`, `T1.3`, `T1.4` — 4 tập `Chạm:` là 4 tệp shard rời nhau hoàn toàn trong `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/`, không tranh chấp ghi file.
- **Đợt 2 (barrier tổng hợp):** `T2.1` (cần `T1.1..T1.4`) → `T2.2` (cần `T2.1`).
- **Đợt 3 (kiểm định `full`):** `T3.1` (cần `T2.1, T2.2`).

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng (0 đường dẫn bị từ 2 task trở lên khai chung ở `Chạm:`). Sổ `evidence.jsonl` tuân theo mẫu **một chủ ghi duy nhất** (`T2.1` là task duy nhất hợp nhất 4 shard `.ev.jsonl` vào `evidence.jsonl`).

## P3 — Log & kiểm định bắt buộc (`QC-I1..I4` mức `full`)

Log: BỎ — Request chỉ đọc và xuất tài liệu nghiên cứu (`Work kind: investigate`), không tạo hay sửa mã nguồn runtime sản phẩm.

- [x] **T3.1** (e8m) Thực hiện kiểm định `QC-I1..I4` mức `full`, xác minh khóa chỉ đọc `git status`, chạy `doc_lint --pair` và `tdq_meta_gate.py`, xuất biên bản QC — Test: `py -3 -X utf8 scripts/tdq_meta_gate.py`
  - Req: `Spec §2 #4, §6 Q1–Q6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ tệp ngoài `docs/`
  - Chạm: `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md`
  - Cần: `T2.1, T2.2`
  - Giao tiếp: Consumes: `evidence.jsonl`, `bench-cli.json`, `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.{md,html}` | Produces: `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md`
  - Neo & Công cụ: Script xác minh tự động `QC-I1/I2` + đối chiếu đọc trực tiếp nguồn + `doc_lint.py` + `tdq_meta_gate.py --changed`; tạo mới biên bản bằng `write_file`
  - Trước → Sau: Báo cáo mới chỉ qua kiểm tra cục bộ từng bước → Toàn bộ 4 cổng `QC-I1..I4` và 6 hạng mục Q1–Q6 được đối chiếu chéo có bằng chứng lệnh chạy và kết quả PASS
  - Tiêu chí chấp nhận (EARS): KHI chạy kiểm tra `QC-I1..I4` và `tdq_meta_gate.py --changed`, HỆ THỐNG PHẢI trả exit 0, xác nhận 100% `[EV-xxx]` và `file:line` tồn tại trên đĩa, 0 tệp sửa ngoài `docs/`, và biên bản QC ghi đủ Q1–Q6 PASS
  - Logic cốt lõi:
    - Chạy kiểm tra tự động `QC-I1` (100% `[EV-xxx]` có trong `evidence.jsonl`, 0 placeholder) và `QC-I2` (kiểm tra tồn tại + nội dung đối chiếu trên đĩa cho mọi trích dẫn `file:line`).
    - Thực hiện rà soát phản biện `QC-I3` (kiểm tra đã có đối chứng phản ví dụ/rủi ro cho từng Giỏ) và kiểm nhãn tin cậy `QC-I4` cho mọi phát hiện lớn.
    - Chạy `git status --porcelain`, `doc_lint.py --pair` và `tdq_meta_gate.py --changed`, tổng hợp thành `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md`.
  - Ca góc hiểm & Assert: Nếu phát hiện dù 1 mã `[EV-xxx]` sai dòng hoặc con số lệch `bench-cli.json`, sửa trực tiếp báo cáo và chạy lại kiểm tra trước khi đánh PASS; assert `meta_gate` exit 0 và 0 tệp bẩn ngoài `docs/`

**Xong P3 khi**: Biên bản `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md` ghi PASS 6/6 hạng mục Q1–Q6 và `tdq_meta_gate.py --changed` trả exit 0.

## Definition of Done

Trỏ về §6 của spec (`muc_qc = full`). Mỗi dòng tương ứng 1 hạng mục Q1–Q6 kèm lệnh kiểm chứng thực tế:

- [x] Q1 Bằng chứng 4 giả thuyết H1–H4 có mã `[EV-xxx]` hợp lệ trong `evidence.jsonl` (`QC-I1`) — `py -3 -X utf8 -c "import json, re, pathlib; rep=pathlib.Path('docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md').read_text(encoding='utf-8'); ids={json.loads(l)['id'] for l in pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/evidence.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()}; cited=set(re.findall(r'EV-[A-Z0-9-]+', rep)); assert cited and cited.issubset(ids)"`
- [x] Q2 100% đường dẫn `file:line` trích dẫn trong sổ bằng chứng tồn tại và hợp lệ trên đĩa (`QC-I2`) — `py -3 -X utf8 -c "import json, pathlib; rows=[json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/evidence.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; assert rows and all(pathlib.Path(r['source_path']).exists() and r['line_end']<=len(pathlib.Path(r['source_path']).read_text(encoding='utf-8',errors='replace').splitlines()) for r in rows)"`
- [x] Q3 Số liệu benchmark chuẩn hóa (>= 12 lệnh, trung vị từ >= 5 lượt hoặc >= 3 lượt + `cProfile` cho lệnh > 10s), ma trận Giỏ 1/2/3, so sánh 2 hướng đóng gói và danh sách giữ lại Python đầy đủ — `py -3 -X utf8 -c "import json, pathlib; b=json.loads(pathlib.Path('docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/bench-cli.json').read_text(encoding='utf-8')); rep=pathlib.Path('docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md').read_text(encoding='utf-8'); assert len(b['benchmarks'])>=12 and all(k in rep for k in ['Giỏ 1','Giỏ 2','Giỏ 3','Giữ lại ở Python'])"`
- [x] Q4 Mỗi phát hiện lớn có phản biện rủi ro (`QC-I3`) và gắn nhãn tin cậy chuẩn (`QC-I4`) — `py -3 -X utf8 -c "import pathlib; rep=pathlib.Path('docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md').read_text(encoding='utf-8'); qc=pathlib.Path('docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md').read_text(encoding='utf-8'); assert any(t in rep for t in ['Verified','Single-source','Inferred']) and 'QC-I3' in qc and 'QC-I4' in qc"`
- [x] Q5 Bộ tài liệu spec/plan/report vượt qua `doc_lint` và 0 tệp mã nguồn ngoài `docs/` bị chỉnh sửa — `py -3 -X utf8 scripts/doc_lint.py --pair docs/tdq/spec/2026-11-28-1153-research-toi-uu-rust-tdq.md docs/tdq/plan/2026-11-28-1153-research-toi-uu-rust-tdq.md` và `git status --porcelain` chỉ gồm đường dẫn bắt đầu bằng `docs/`
- [x] Q6 Bản đồ Archify HTML hợp lệ và cổng chất lượng tự động PASS — `py -3 -X utf8 scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md --manifest docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.manifest.json` và `py -3 -X utf8 scripts/tdq_meta_gate.py`
