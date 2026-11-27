# PLAN — Nghiên cứu khả thi mở request tích hợp phần tương thích từ Paperclip vào TDQ Workflow

Ngày: 2026-11-28 · Spec: ../spec/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: main — đo bằng tdq_bench.py simulate (main 12.2 phút vs team 12.3 phút, winner: main; ĐÃ DUYỆT: 1a)
Trạng thái plan: HOÀN THÀNH · Work kind: investigate

> **Tóm tắt dễ hiểu:** Kế hoạch chia cuộc đánh giá khả thi thành ba đợt chỉ đọc mã nguồn kèm tra cứu cập nhật web mới. Đợt một kiểm tra sâu cụm Domain Pack, bộ lọc chống chèn lệnh với che khóa bí mật, watchdog với đánh giá kỹ năng và tin mới trên GitHub. Đợt hai chấm điểm toàn bộ ứng viên tích hợp để chốt xem nên mở một hay tách đợt build. Đợt ba kiểm chứng mức đầy đủ và dựng báo cáo trực quan.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Thiết kế Trước vs Sau
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)
- P1 — Khảo sát sâu 3 trục đọc-chỉ và research web (H1–H3)
- P2 — Hợp nhất chứng cứ, ma trận ứng viên tích hợp và báo cáo 2 tầng (H4)
- P3 — Log & kiểm chứng bắt buộc mức full (QC-I1..I4)
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: [subagent-tuning.md](../../plugins/tdq-workflow-agy/skills/tdq-conventions/references/subagent-tuning.md).

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (`T1.1`, `T1.2`) | `tdq-explorer` hoặc Leader (`Worktree: none`) | `inherit` | `high` | Điều tra đọc-chỉ trên 2 kho, ghi vào shard `s1.md`/`s2.md` |
| `implement` (`T1.3`, `T2.1`, `T2.2`) | Leader (tra `search_web` & `search_marketplace`, tổng hợp ma trận & báo cáo) | `inherit` | `xhigh` | Tổng hợp toàn cục, đánh giá tương thích `2a` và soạn báo cáo chuẩn `R16` |
| `qc` (`T3.1`) | Leader (`muc_qc=full`, `QC-I1..I4`) | `inherit` | `high` | Kiểm grounding `100%` `[EV]`/`path:line`, L2 và dựng Archify HTML; không dùng `tdq-qc-tester` vì user chọn `4a` |
| `report` | Leader (Archify verify + chốt MD) | `inherit` | `medium` | Hoàn tất kiểm chứng và hỏi commit |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo (`P1` → `P2` → `P3`).
2. Mỗi task: đánh `[~]` (hoặc `[>]` khi giao subagent) trước khi bắt đầu; đổi sang `[x]` ngay khi tiêu chí kiểm đạt, cấm gộp tick cuối lượt.
3. Mọi task chỉ đọc kho `C:/Users/admin/Documents/paperclip` và mã nguồn `TDQ-Workflow-Antigravity`; chỉ ghi vào file tài liệu khai tại `Chạm:`.
4. Mọi phát hiện kỹ thuật phải lưu bằng chứng vào `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/` qua `py -3 -X utf8 scripts/tdq_team.py evidence add --shard <id> ...`.
5. QC FAIL → thêm task fix `QCn.x` vào mục QC của file này, sửa xong kiểm lại đến khi PASS.
6. Không commit hoặc push cho đến khi user yêu cầu rõ.
7. Tuân thủ đủ 6 mã cấm cơ học (`ANTI-1` đến `ANTI-6`), `doc_lint.py` exit `0` và `Work kind: investigate`.

## Thiết kế Trước vs Sau

| Khía cạnh | Hiện trạng (Trước) | Đích phân tích & đề xuất (Sau) |
|---|---|---|
| Lộ trình tích hợp tiếp theo sau `v0.108.0` | Mới có `P0`–`P2` đã code và lộ trình mở rộng 12 vai trò từ request trước; chưa thẩm định các phân hệ còn lại và web mới | Có bảng chấm điểm toàn bộ ứng viên theo tiêu chí `2a` kèm cấu trúc mở request `feature` cụ thể |
| Ranh giới giữ/loại các cơ chế mới | Chưa rõ Prompt Injection Guard, Secret Redaction, Task Watchdog, Skill Eval trùng hoặc xung đột gì với hook/Rust/5049 test | Có danh sách file chạm dự kiến, phần stdlib giữ được, phần cần build Rust và phần loại bỏ |

*Đối chiếu sơ đồ kiến trúc:* Spec `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` miễn bản xem trước Archify trước duyệt theo `investigate-mode.md:13`; WBS ánh xạ 1–1 tới 4 nhóm đầu ra §2 và 5 cổng kiểm §6 của spec đã duyệt.

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Ràng buộc chung: `0` sửa đổi trong `C:/Users/admin/Documents/paperclip` và `0` sửa đổi ngoài `docs/` trong `TDQ-Workflow-Antigravity` · Mọi trích dẫn gắn `path:line` thật hoặc URL+ngày ở `docs/tdq/research/` · Báo cáo tiếng Việt (`doc_lang=vi`), giữ nguyên tên kỹ thuật.

| Hợp đồng / Ký hiệu (§2 & §3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Bằng chứng `S1` (cụm Domain Pack Pha A–C, Rust, portable, số test chạm) | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s1.md` (`T1.1`) | `T2.1`, `T2.2`, `T3.1` |
| Bằng chứng `S2` (Prompt Injection Guard local & Secret Redaction vs `hooks/`/`tdq_ccr`) | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s2.md` (`T1.2`) | `T2.1`, `T2.2`, `T3.1` |
| Bằng chứng `S3` + hồ sơ web (Watchdog, Skill Eval/Contract, cập nhật GitHub & Marketplace) | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s3.md`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (`T1.3`) | `T2.1`, `T2.2`, `T3.1` |
| Đối chiếu `S4` + Ma trận ứng viên & đề xuất mở request build | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s4.md`, `integration-candidate-matrix.md` (`T2.1`) | `T2.2`, `T3.1` |
| Báo cáo 2 tầng + Archify HTML + biên bản QC `full` | `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`, `.html`, `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (`T2.2`, `T3.1`) | User & cổng `Q1`–`Q5` |

## P1 — Khảo sát sâu 3 trục đọc-chỉ và research web (H1–H3)

- [x] **T1.1** (e10m) Shard `S1`: Thẩm định chi tiết khả năng triển khai cụm Domain Pack & `mcp_policy` mở rộng (Pha A–C) trên mã nguồn TDQ `v0.108.0` (`scripts/tdq_domains.py`, `scripts/mcp_policy.py`, `scripts/build_portable.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `tests/test_tdq_domains.py`, `tests/test_build_portable.py`, `tests/test_rust_dispatch_parity.py`) (`H1`) — Test: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s1.md').read_text(encoding='utf-8'); assert 'H1' in t and 'APPROVED_RUNTIME_MODULES' in t and 'tdq_domains.py' in t"`
  - Req: `§1#1, §2#1-2, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm và bộ test
  - Chạm: `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s1.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/tdq_domains.py`, `scripts/mcp_policy.py`, `scripts/build_portable.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `tests/test_tdq_domains.py`, `tests/test_build_portable.py` | Produces: `s1.md` + `s1.ev.jsonl`
  - Neo & Công cụ: `read_file`, `rg`, `write_file`, `tdq_team.py evidence add --shard s1`
  - Trước → Sau: Mới biết sơ bộ Pha A–C khả thi → Có danh sách file chạm chính xác, đánh giá việc thêm trường `priority`/validate có ảnh hưởng `Rust` hay `APPROVED_RUNTIME_MODULES` không, và số lượng test cần cập nhật
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `S1`, HỆ THỐNG PHẢI ghi tối thiểu 5 bằng chứng `path:line` vào `s1.ev.jsonl` làm rõ khả năng gom Pha A–B + cấu hình Pha C vào 1 request không vỡ Rust parity hay `5049` test
  - Logic cốt lõi: Kiểm `test_build_portable.py` (`APPROVED_RUNTIME_MODULES`), `build_portable.py` (`RELEASE_EXCLUDE_SCRIPTS`), `test_tdq_domains.py` (assertion khóa `4` pack) và `pre_tool_use.rs` xem thay đổi `tdq_domains.py` + pack mới có chạm Rust binary hay không
  - Ca góc hiểm & Assert: Tách rõ thay đổi thuần Python (`tdq_domains.py` + `docs/tdq/domains/`) không cần rebuild Rust 3 OS vs sửa `scripts/defaults/domains/` cần rebuild `EMBEDDED_DOMAIN_PACKS` · `assert len(s1_ev_rows) >= 5 and 'H1' in s1_text`

- [x] **T1.2** (e10m) Shard `S2`: Khảo sát sâu cơ chế chống Prompt Injection (`C:/Users/admin/Documents/paperclip/doc/prompt-injection-prevention.md` và mã `server/src/`) cùng cơ chế Secret Redaction/Sanitization, đối chiếu với `hooks/scripts/post_tool_use.py`, `hooks/scripts/bash_gate.py`, `hooks/rust/tdq-dispatch/src/events/post_tool_use.rs`, `scripts/tdq_ccr.py` và `scripts/tdq_finish.py` để xác định phương án stdlib không phụ thuộc OpenRouter (`H2`) — Test: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s2.md').read_text(encoding='utf-8'); assert 'H2' in t and 'input_redaction_mismatch' in t and 'tdq_ccr' in t"`
  - Req: `§1#2, §2#1-2, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn cả hai kho (chỉ đọc)
  - Chạm: `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s2.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `C:/Users/admin/Documents/paperclip/{doc/prompt-injection-prevention.md,server/src}`, `TDQ/{hooks/scripts/post_tool_use.py,hooks/rust/tdq-dispatch/src/events/post_tool_use.rs,scripts/tdq_ccr.py,scripts/tdq_finish.py}` | Produces: `s2.md` + `s2.ev.jsonl`
  - Neo & Công cụ: `read_file`, `rg`, `write_file`, `tdq_team.py evidence add --shard s2`
  - Trước → Sau: Chưa biết phần nào của Prompt Injection Guard và Secret Redaction mang sang TDQ không tốn token/API → Có thiết kế ranh giới rõ giữa bộ lọc regex local + `input_redaction_mismatch` trên đầu ra tool/ccr với phần classifier LLM trả phí cần loại
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `S2`, HỆ THỐNG PHẢI ghi tối thiểu 5 bằng chứng `path:line` vào `s2.ev.jsonl` chỉ rõ điểm móc nối hợp lệ trên Python/Rust hook và `tdq_ccr.py` mà giữ nguyên `23` AGY code
  - Logic cốt lõi: Đọc trọn `doc/prompt-injection-prevention.md` và tìm nơi redaction secret/scanner trong `paperclip/server/src/`; kiểm tra đường đi tool result qua `post_tool_use.py`, `post_tool_use.rs` và `tdq_ccr.py` ở TDQ; đối chiếu `test_rust_dispatch_parity.py` về giới hạn 23 mã
  - Ca góc hiểm & Assert: Kiểm tra kỹ hiệu năng regex và nguy cơ false-positive trên chính mã nguồn repo (ví dụ test file chứa mẫu attack!) giống lưu ý trong `prompt-injection-prevention.md:22-24` · `assert len(s2_ev_rows) >= 5 and 'H2' in s2_text`

- [x] **T1.3** (e12m) Shard `S3` + Hồ sơ Web Research: Khảo sát sâu `TASK-WATCHDOG.md`, `evals.md`, `agent-instruction-revisions.md` trong Paperclip so với `stop_gate.py`, `tdq_lease.py`, `tdq_skill_eval.py` của TDQ (`H3`), đồng thời tra cứu `search_web` về cập nhật mới của `paperclipai/paperclip` sau `2026-11-17` và kiểm tra `search_marketplace` cho các tích hợp mới (`3a`) — Test: `py -3 -c "import pathlib; s3=pathlib.Path('docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s3.md').read_text(encoding='utf-8'); rs=pathlib.Path('docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md').read_text(encoding='utf-8'); assert 'H3' in s3 and 'stop_gate' in s3 and 'http' in rs"`
  - Dùng: `search_web`
  - Để: tra cứu các cập nhật mới của kho `paperclipai/paperclip` sau mốc `2026-11-17` và hệ sinh thái chuẩn MCP/Antigravity hiện hành
  - Ra: `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
  - Kiểm: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md').read_text(encoding='utf-8'); assert 'http' in t and len(t.splitlines()) >= 10"`
  - Không dùng cho: thay thế đọc mã nguồn thật ở local hoặc chạy truy vấn quá `4` lượt
  - Dùng: `search_marketplace`
  - Để: đối chiếu tình trạng thực tế của các plugin/MCP mới nổi trong kết quả web nếu có hạng mục tích hợp liên quan
  - Ra: `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s3.md`
  - Kiểm: `py -3 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s3.md').read_text(encoding='utf-8'); assert 'H3' in t and 'Marketplace' in t"`
  - Không dùng cho: tự ý cài đặt plugin mới lên máy cá nhân
  - Req: `§1#2-3, §2#1-2, §3b` · Ngoài phạm vi: `GIỮ NGUYÊN` mã nguồn và cấu hình máy cá nhân
  - Chạm: `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s3.md` (tạo mới), `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `C:/Users/admin/Documents/paperclip/doc/{TASK-WATCHDOG.md,evals.md,agent-instruction-revisions.md}`, `TDQ/{hooks/scripts/stop_gate.py,scripts/tdq_skill_eval.py,scripts/tdq_eval.py}`, `search_web`, `search_marketplace` | Produces: `s3.md`, `s3.ev.jsonl`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
  - Neo & Công cụ: `read_file`, `search_web`, `search_marketplace`, `write_file`, `tdq_team.py evidence add --shard s3`
  - Trước → Sau: Chưa rõ mức trùng lặp với `stop_gate.py`/`tdq_skill_eval.py` và thiếu thông tin cập nhật Paperclip sau `2026-11-17` → Xác định rõ phần watchdog & skill regression nào đáng tích hợp, phần nào trùng sẵn và cập nhật mới nhất từ GitHub
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T1.3`, HỆ THỐNG PHẢI lưu hồ sơ tra cứu web có kèm URL+ngày vào `docs/tdq/research/` và ghi tối thiểu 5 bằng chứng vào `s3.ev.jsonl` phân tách rõ phần `TASK-WATCHDOG`/`evals` nên tích hợp vs nên loại
  - Logic cốt lõi: Đọc `TASK-WATCHDOG.md`, `evals.md` và đối chiếu `stop_gate.py`, `tdq_skill_eval.py`; chạy 2–4 truy vấn `search_web` về `github.com/paperclipai/paperclip` releases/commits mới và chuẩn MCP/Antigravity; ghi `research/<slug>.md` và `s3.md`
  - Ca góc hiểm & Assert: Nếu kết quả web mới hơn bản local `2026-11-17`, ghi chú tách bạch theo URL+ngày để không trộn lẫn với kiểm chứng đọc code local · `assert len(s3_ev_rows) >= 5 and 'H3' in s3_text`

**Xong P1 khi**: Đủ `s1.md`, `s2.md`, `s3.md`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` và tổng `>= 15` bằng chứng trong `s1..s3.ev.jsonl`.

## P2 — Hợp nhất chứng cứ, ma trận ứng viên tích hợp và báo cáo 2 tầng (H4)

- [x] **T2.1** (e10m) Hợp nhất `evidence.jsonl` (`tdq_team.py evidence merge`), soạn shard `S4` (`H4`) và xuất phụ lục `integration-candidate-matrix.md` chấm điểm từng ứng viên trên tiêu chí `2a` (Giá trị, Độ khó, Rủi ro, file dự kiến chạm, ảnh hưởng Rust/`5049` test, phân nhóm `Tích hợp ngay trong 1 request / Tách đợt hoặc opt-in / Loại bỏ`) kèm phương án cấu trúc request `build` kế tiếp — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/integration-candidate-matrix.md`
  - Req: `§1#4, §2#1-3, §3c` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s4.md` (tạo mới), `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/integration-candidate-matrix.md` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: `s1.md..s3.md`, `s1..s3.ev.jsonl`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` | Produces: `evidence.jsonl`, `evidence-log.md`, `s4.md`, `integration-candidate-matrix.md`
  - Neo & Công cụ: `tdq_team.py evidence merge`, `write_file`, `doc_lint.py`
  - Trước → Sau: Chứng cứ còn rời rạc ở 3 shard và research web → Có bảng quyết định rõ cái gì vào được `1` request `feature` kế tiếp (kèm danh sách file không trùng file nóng), cái gì tách đợt và cái gì loại
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T2.1`, HỆ THỐNG PHẢI hợp nhất sạch `evidence.jsonl`, phân loại mọi ứng viên từ `S1`–`S3` kèm đủ file chạm + độ tương thích `2a` + chứng cứ `[EV-xxx]` và đạt `doc_lint.py` exit `0`
  - Logic cốt lõi: Hợp nhất `s1..s3.ev.jsonl`; chấm điểm tương thích `2a` (0 DB, giữ `schema_version=6`, giữ 23 mã AGY, giữ Rust parity, 0 vỡ 5049 test); thiết kế sơ đồ wave đề xuất cho request `build` kế tiếp nếu chọn mở
  - Ca góc hiểm & Assert: Chỉ đề xuất gom vào `1` request khi các file chạm tách wave sạch; mọi mục cần sửa `Rust` 3 OS phải cảnh báo rõ chi phí build đa nền tảng · `assert rc == 0 and 'Tích hợp ngay' in matrix_text and 'Loại' in matrix_text`

- [x] **T2.2** (e8m) Soạn bản thảo báo cáo tổng hợp 2 tầng (`docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`) và tệp ứng viên Archify (`bao-cao.archify.md`) — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
  - Req: `§2#4, §4, §6` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (tạo mới), `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/bao-cao.archify.md` (tạo mới)
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `s1.md..s4.md`, `evidence.jsonl`, `integration-candidate-matrix.md`, `tdq_timing.py show` | Produces: báo cáo MD 2 tầng + candidate Archify MD
  - Neo & Công cụ: `write_file`, `doc_lint.py`
  - Trước → Sau: Chưa có tài liệu trả lời trực diện cho user → Có báo cáo 2 tầng dễ hiểu trả lời rõ có nên mở 1 request tích hợp hay không, gồm những gì, lợi ích/rủi ro và cấu trúc đề xuất
  - Tiêu chí chấp nhận (EARS): KHI chạy `doc_lint.py` trên báo cáo, HỆ THỐNG PHẢI trả `0` vi phạm (gồm `R16`, `R12`, `R6 <= 500` dòng) và `bao-cao.archify.md` sẵn sàng render sạch cảnh báo
  - Logic cốt lõi: Tầng 1 trả lời thẳng bằng ngôn ngữ đời thường + danh sách hạng mục chốt; Tầng 2 nêu đủ bằng chứng `[EV-xxx]`, cập nhật web mới và bảng thời gian; `bao-cao.archify.md` giữ `<= 4` node/hàng, nhãn ngắn `<= 30` ký tự
  - Ca góc hiểm & Assert: Bọc bảng `tdq_timing.py show` trong khối fenced code để giữ nguyên tiếng Anh và qua `R12` · `assert rc == 0 and line_count <= 500`

**Xong P2 khi**: Báo cáo MD và phụ lục ma trận đều qua `doc_lint.py` exit `0`, `evidence.jsonl` đầy đủ và `bao-cao.archify.md` sẵn sàng render.

## P3 — Log & kiểm chứng bắt buộc mức full (QC-I1..I4)

Log: BỎ — Request này thuộc `work_kind=investigate`, không tạo hoặc sửa mã nguồn chạy được.

- [x] **T3.1** (e6m) Chạy kiểm chứng toàn diện mức `full` (`QC-I1..I4`, `Q1`–`Q5`), xuất biên bản `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`, dựng và xác minh Archify HTML báo cáo — Test: `py -3 -X utf8 scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md --manifest docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.manifest.json`
  - Req: `§2#4, §6 Q1-Q5` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.html` (tạo mới), `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (tạo mới)
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `bao-cao.archify.md`, report MD, `integration-candidate-matrix.md`, `evidence.jsonl` | Produces: report HTML + manifest + biên bản `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
  - Neo & Công cụ: Script Python `QC-I1`, kiểm đối chiếu nguyên văn L2 trên file nguồn, `tdq_meta_gate.py`, `tdq_archify.py render --type explainer` + `verify`
  - Trước → Sau: Chưa có kiểm định máy toàn bộ trích dẫn và bản HTML trực quan → Xác nhận `100%` `[EV]` và `path:line` tồn tại thật, `0` file mã nguồn sửa, Archify `current`
  - Tiêu chí chấp nhận (EARS): KHI hoàn tất `T3.1`, HỆ THỐNG PHẢI ghi biên bản QC với `5/5` cổng `Q1`–`Q5` đạt `PASS` và `tdq_archify.py verify` trả `"status": "current"`
  - Logic cốt lõi: Chạy script `QC-I1` kiểm `100%` `[EV]`/biên dòng và `git diff` hai kho; đối chiếu L2 các nhận định cốt lõi; kiểm `doc_lint.py` + `tdq_meta_gate.py`; render và verify Archify HTML sau lần sửa MD cuối cùng
  - Ca góc hiểm & Assert: Luôn render lại Archify HTML nếu sửa dù 1 chữ trong báo cáo MD để digest khớp · `assert verify_json['status'] == 'current' and verify_json['binding']['valid'] is True`

**Xong P3 khi**: `5/5` hạng mục `Q1`–`Q5` đạt `PASS` trong biên bản QC và Archify HTML báo cáo đạt `current`.

## Cụm song song

- **Đợt 1 (3 trục đọc-chỉ độc lập, `Chạm:` tách rời):**
  - `T1.1` → `s1.md`
  - `T1.2` → `s2.md`
  - `T1.3` → `s3.md` + `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
- **Đợt 2 (hội tụ tuần tự sau Đợt 1):** `T2.1` → `T2.2`.
- **Đợt 3 (QC `full` & Archify HTML):** `T3.1`.

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng trong toàn bộ kế hoạch: cả 6 task `T1.1`–`T3.1` có đường dẫn `Chạm:` tách rời hoàn toàn. Sổ `evidence.jsonl` chỉ ghi qua `tdq_team.py evidence add --shard <id>` có khóa NTFS và hợp nhất một lần ở `T2.1`.

## Definition of Done

Trỏ về §6 của spec `2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` (`muc_qc=full`):

- [x] Q1 `QC-I1` Grounding tự động (`100%` `[EV]` ID trong `evidence.jsonl`, `100%` `path:line` tồn tại trên đĩa, `0` placeholder) — chạy script Python kiểm tra `evidence.jsonl` và biên dòng trên `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` và `integration-candidate-matrix.md`
- [x] Q2 `QC-I2` Đối chiếu nguyên văn (`L2` xác minh trực tiếp mã nguồn `TDQ-Workflow-Antigravity`, `C:/Users/admin/Documents/paperclip` và nguồn web) — ghi nhận đối chiếu trong `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`
- [x] Q3 `QC-I3` Kiểm chứng đủ `4` giả thuyết `H1`–`H4` kèm phản chứng & điểm trùng sẵn ở TDQ — kiểm tra đủ 4 kết luận rõ ràng trong báo cáo và `s1`–`s4`
- [x] Q4 `QC-I4` Bảng phân loại ứng viên 3 nhóm, đề xuất request build, nhãn độ tin cậy và tài liệu sạch lỗi — `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/integration-candidate-matrix.md`
- [x] Q5 Bảo toàn mã nguồn `0` file sửa & Archify HTML báo cáo đạt `current` — `git -C C:/Users/admin/Documents/paperclip status --porcelain` rỗng, `git diff --name-only dev -- scripts/ hooks/ plugins/ tools/ tests/` rỗng, và `py -3 -X utf8 scripts/tdq_archify.py verify --document docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md --manifest docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.manifest.json` trả `current`
