# PLAN — Kiểm kê cơ chế chặn cứng TDQ Workflow và đề xuất chuyển sang nhắc nhở & hướng dẫn

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — ĐÃ CHỐT (chạy song song 3 trục khảo sát P1 để cô lập ngữ cảnh; tdq_bench đo main 12.2 phút vs team 12.3 phút)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch gồm ba đợt rõ ràng: kiểm kê ba trục mã nguồn độc lập, đối chiếu so sánh ba phương án kèm đề xuất khuyến nghị, và kiểm chứng bằng chứng mức full. Toàn bộ lượt chạy chỉ đọc mã nguồn và ghi tài liệu dưới thư mục docs, tuyệt đối không chỉnh sửa tệp sản phẩm.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Kiểm kê toàn bộ điểm chặn theo 3 trục độc lập
- P2 — Đối chiếu chéo, so sánh 3 phương án và viết báo cáo đề xuất
- P3 — Kiểm chứng bằng chứng QC-I1..I4 và ranh giới không chạm code
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: `skills/tdq-conventions/references/subagent-tuning.md`.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1) | 3 subagent khảo sát (`tdq-explorer`) | `inherit` | `medium` | 3 trục độc lập, `Worktree: none`, `scoped-write` vào `docs/tdq/artifacts/<slug>/` |
| `implement` (P2) | Leader tổng hợp & viết báo cáo | `inherit` | `high` | Ghép `evidence.jsonl`, so sánh 3 phương án, chốt khuyến nghị |
| `qc` (P3) | Kiểm chứng bằng chứng `QC-I1..I4` | `inherit` | `high` | Chạy kiểm cơ học `L1/L4` + đối chiếu đĩa `L2` + phản biện rủi ro `QC-I3` |
| `report` | Hoàn thiện báo cáo & Archify HTML | `inherit` | `medium` | Render Archify HTML và kiểm `doc_lint` |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` khi bắt đầu → chạy kiểm tra/đối chiếu bằng chứng → đổi sang `[x]` NGAY vào file này.
3. Tuyệt đối không sửa bất kỳ file nào ngoài `docs/` (`work_kind=investigate`).
4. Mọi phát hiện phải gắn mã `[EV-xxx]` với `path:line` thực trên đĩa và lưu vào `evidence.jsonl`.
5. QC FAIL → thêm task fix vào mục QC của file này, lặp tới khi PASS.
6. Không commit/push cho đến khi user yêu cầu.
7. Tuân thủ 6 mã cấm cơ học (`ANTI-1..ANTI-6`).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Toàn bộ thay đổi chỉ nằm dưới `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/`, `docs/tdq/reports/`, `docs/tdq/qc/`, `docs/tdq/plan/` và `docs/workinglog/`.
- `GIỮ NGUYÊN` toàn bộ `hooks/`, `scripts/`, `plugins/`, `tests/`, `skills/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Shard Trục 1 (`rust-host-blocks.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-1-rust-hosts.md` (`T1.1`) | `T2.1`, `T2.2`, `T3.1` |
| Shard Trục 2 (`python-cli-blocks.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-2-python-cli.md` (`T1.2`) | `T2.1`, `T2.2`, `T3.1` |
| Shard Trục 3 (`mcp-policy-history.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-3-mcp-history.md` (`T1.3`) | `T2.1`, `T2.2`, `T3.1` |
| Sổ bằng chứng hợp nhất (`evidence.jsonl`) | `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl` (`T2.1`) | `T2.2`, `T3.1`, `T3.2` |
| Báo cáo kiểm kê & đề xuất (`<slug>.md`) | `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` (`T2.2`) | `T3.1`, `T3.2`, phase `report` |

## P1 — Kiểm kê toàn bộ điểm chặn theo 3 trục độc lập

- [x] **T1.1** (e8m) Kiểm kê 100% điểm chặn trong Rust `tdq-dispatch` và khả năng bơm `reminder`/`instruct` của 3 host (Antigravity, Claude Code, Codex) — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-1-rust-hosts.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=10 and all('path' in r and 'line' in r for r in rows)"`
  - Req: `§1, §2 #1, §3 Trục 1` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file trong `hooks/rust/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-1-rust-hosts.md`, `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-1-rust-hosts.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks/rust/tdq-dispatch/src/**`, adapter 3 host | Produces: `t1-1-rust-hosts.md` + `.ev.jsonl`
  - Neo & Công cụ: `read_file` + `write_file` (`scoped-write`) trong `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/`
  - Trước → Sau: Chưa có bảng kiểm kê điểm chặn Rust → Đủ danh mục mọi nhánh `deny`/`block` trong `pre_tool_use.rs`, `stop_streak.rs`, `protocol.rs` kèm giới hạn từng host
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.1`, HỆ THỐNG PHẢI ghi đủ mọi điểm `deny`/`block` trong Rust `tdq-dispatch` kèm `path:line`, mã `[TDQ:*]` và khả năng `allow+reminder` của 3 host
  - Logic cốt lõi: Quét toàn bộ `deny_with_block`, `HookDecision`, `block` trong `hooks/rust/tdq-dispatch/src/`; kiểm chứng JSON schema trả về cho AGY, Claude Code, Codex
  - Ca góc hiểm & Assert: Kiểm tra cả trường hợp host không hỗ trợ `additionalContext` khi `allow` · `assert len(rows) >= 10`

- [x] **T1.2** (e8m) Kiểm kê 100% điểm chặn trong Python fallback hooks (`hooks/scripts/*.py`) và cổng CLI (`scripts/tdq_state.py`, `scripts/doc_lint.py`) — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-2-python-cli.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=10 and all('path' in r and 'line' in r for r in rows)"`
  - Req: `§1, §2 #1, §3 Trục 2` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file trong `hooks/scripts/` và `scripts/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-2-python-cli.md`, `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-2-python-cli.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `hooks/scripts/*.py`, `scripts/tdq_state.py`, `scripts/doc_lint.py` | Produces: `t1-2-python-cli.md` + `.ev.jsonl`
  - Neo & Công cụ: `read_file` + `write_file` (`scoped-write`) trong `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/`
  - Trước → Sau: Chưa có bảng đối chiếu Python hooks & CLI gates → Đủ danh mục mọi nhánh `block()`/`deny()` và cổng từ chối ở CLI
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.2`, HỆ THỐNG PHẢI ghi đủ mọi điểm chặn trong `edit_gate`, `bash_gate`, `stop_gate`, `agy_*`, `codex_*`, `lsp_gate`, `search_gate`, `read_gate`, `subagent_stop`, `tdq_state.py`, `doc_lint.py`
  - Logic cốt lõi: Đọc có khoảng dòng từng hook Python + các điểm từ chối ở `tdq_state.py` (`init`, `approve`, `set`) và `doc_lint.py`
  - Ca góc hiểm & Assert: Ghi nhận cả các điểm chặn chỉ tồn tại ở Python mà không có ở Rust (hoặc ngược lại) · `assert len(rows) >= 10`

- [x] **T1.3** (e7m) Phân tích sâu MCP Quarantine P0 (`mcp_policy.py`, `mcp-policy.default.json`, `tdq_config.py`) và đối chiếu lịch sử thiết kế trong `docs/kien-truc.md` — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-3-mcp-history.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=6 and all('path' in r and 'line' in r for r in rows)"`
  - Req: `§1, §2 #1, §3 Trục 3` · Ngoài phạm vi: `GIỮ NGUYÊN` `scripts/mcp_policy.py`, `scripts/tdq_config.py`, `docs/kien-truc.md`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-3-mcp-history.md`, `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-3-mcp-history.ev.jsonl`
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/mcp_policy.py`, `scripts/defaults/mcp-policy.default.json`, `scripts/tdq_config.py`, `docs/kien-truc.md` | Produces: `t1-3-mcp-history.md` + `.ev.jsonl`
  - Neo & Công cụ: `read_file` + `write_file` (`scoped-write`) trong `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/`
  - Trước → Sau: Mới thấy hiện tượng chặn Roblox Studio → Đủ phân tích gốc rễ của `mcp_quarantine_enabled`, phép giao `baseline_trusted & trusted`, và độ lệch so với quyết định `2026-07-29`
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.3`, HỆ THỐNG PHẢI chứng minh được toàn bộ cơ chế phân loại tier, lối thoát hiện có, và mọi mốc lịch sử chặn trong `docs/kien-truc.md`
  - Logic cốt lõi: Đọc trọn luồng `evaluate_tool_call`, `approve`, `preset`, cấu hình `p0`, và các quyết định `Đã chốt` trong `docs/kien-truc.md`
  - Ca góc hiểm & Assert: Chỉ rõ trường hợp `trusted_servers` cấp project bị vô hiệu bởi phép giao với baseline · `assert len(rows) >= 6`

**Xong P1 khi**: Cả 3 shard `t1-1`, `t1-2`, `t1-3` và 3 tệp `.ev.jsonl` tồn tại, hợp lệ JSON, mọi bản ghi có `path` và `line` thực.

## P2 — Đối chiếu chéo, so sánh 3 phương án và viết báo cáo đề xuất

- [x] **T2.1** (e5m) Hợp nhất sổ bằng chứng `evidence.jsonl` (đánh số `[EV-001..]` duy nhất, khử trùng lặp và kiểm `path:line` tồn tại trên đĩa) — Test: `py -3 -X utf8 -c "import json,pathlib; rows=[json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; ids=[r['id'] for r in rows]; assert len(rows)>=25 and len(ids)==len(set(ids)) and all(pathlib.Path(r['path']).is_file() for r in rows)"`
  - Req: `§2 #1, §3c Bước 1-2` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file ngoài `docs/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/evidence.jsonl` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`
  - Giao tiếp: Consumes: 3 tệp `t1-*.ev.jsonl` | Produces: `evidence.jsonl` chuẩn hóa
  - Neo & Công cụ: `write_file` tạo `evidence.jsonl` hợp nhất
  - Trước → Sau: 3 shard rời → 1 sổ bằng chứng nguồn sự thật duy nhất với ID `[EV-xxx]` không trùng
  - Tiêu chí chấp nhận (EARS): KHI hợp nhất xong, HỆ THỐNG PHẢI đảm bảo 100% `id` duy nhất và 100% `path` tồn tại trên đĩa
  - Logic cốt lõi: Đọc 3 shard `.ev.jsonl`, chuẩn hóa schema (`id`, `axis`, `path`, `line`, `claim`, `confidence`), xác minh biên dòng thực
  - Ca góc hiểm & Assert: Loại bỏ đường dẫn không tồn tại hoặc số dòng vượt độ dài tệp · `assert len(ids) == len(set(ids))`

- [x] **T2.2** (e12m) Viết bản thảo báo cáo kiểm kê & đề xuất thiết kế `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` (đủ 4 phần chuẩn, bảng kiểm kê 100% điểm chặn Rust/Python/MCP/CLI/3 host, so sánh 3 phương án và 1 đề xuất khuyến nghị kèm lộ trình) — Test: `py -3 -X utf8 "C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\doc_lint.py" docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`
  - Req: `§2 #2, §3c Bước 3-4` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` (tạo mới)
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `evidence.jsonl` + 3 shard `t1-*.md` | Produces: báo cáo kiểm kê & đề xuất Markdown
  - Neo & Công cụ: `write_file` tạo `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`
  - Trước → Sau: Chưa có báo cáo tổng hợp → Có báo cáo dễ đọc (Trước → Sau → Kết quả) chứa đầy đủ ma trận điểm chặn, so sánh 3 phương án, 1 đề xuất khuyến nghị và lộ trình triển khai cho request sau
  - Tiêu chí chấp nhận (EARS): KHI viết xong báo cáo, HỆ THỐNG PHẢI vượt qua `doc_lint.py` (exit 0), gắn đủ mã `[EV-xxx]` và nhãn độ tin cậy `QC-I4` cho mọi phát hiện trọng yếu
  - Logic cốt lõi: Dựng ô `Tóm tắt dễ hiểu` + 4 phần chuẩn (Trước, Sau/Đề xuất, Đã kiểm gì, Kết quả) + bảng toàn bộ điểm chặn + bảng so sánh 3 phương án (`Mềm toàn phần`, `Cân bằng`, `Chặn có lối thoát nhanh`) + phương án khuyến nghị
  - Ca góc hiểm & Assert: Nêu rõ ngoại lệ của Codex `PreToolUse` và lệch giữa Rust vs Python · `doc_lint.py` exit 0

**Xong P2 khi**: `evidence.jsonl` hợp nhất hợp lệ và báo cáo Markdown vượt qua `doc_lint.py` (exit 0).

## P3 — Kiểm chứng bằng chứng QC-I1..I4 và ranh giới không chạm code

Log: BỎ — request loại `investigate` không tạo hay sửa mã nguồn chạy được.

- [x] **T3.1** (e6m) Chạy kiểm chứng cơ học `QC-I1` (100% `[EV-xxx]` tồn tại, 100% `path:line` trong biên dòng thực, 0 placeholder, `git diff --name-only dev` chỉ trong `docs/`) và đối chiếu đĩa `QC-I2` + phản biện rủi ro `QC-I3` + kiểm nhãn `QC-I4`, ghi biên bản `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` — Test: `py -3 -X utf8 -c "import pathlib,subprocess; diff=[l for l in subprocess.check_output(['git','diff','--name-only','dev'],text=True).splitlines() if l.strip()]; assert all(f.startswith('docs/') for f in diff) and pathlib.Path('docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md').is_file()"`
  - Req: `§2 #4, §6 Q1-Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ file ngoài `docs/`
  - Chạm: `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` (tạo mới)
  - Cần: `T2.2`
  - Giao tiếp: Consumes: `evidence.jsonl`, báo cáo Markdown | Produces: biên bản QC `QC-I1..I4`
  - Neo & Công cụ: Python script kiểm cơ học `L1/L4` + `read_file` đối chiếu trực tiếp `L2` + `write_file` ghi biên bản QC
  - Trước → Sau: Báo cáo mới viết chưa đối chiếu → Có biên bản `QC-I1..I4` xác nhận 0 sai lệch dòng mã, 0 file ngoài `docs/`
  - Tiêu chí chấp nhận (EARS): KHI chạy xong `T3.1`, HỆ THỐNG PHẢI xác nhận toàn bộ Q1–Q4 đạt PASS trong biên bản QC
  - Logic cốt lõi: Kiểm tự động mọi `[EV-xxx]` và `path:line` trên đĩa, đọc mẫu đối chiếu nguồn, kiểm đủ phản biện rủi ro đa host và nhãn `Verified`/`Single-source`/`Inferred`
  - Ca góc hiểm & Assert: Nếu phát hiện bất kỳ dòng nào lệch biên hoặc thiếu nhãn → sửa ngay báo cáo trước khi chốt PASS · `assert all(f.startswith('docs/') for f in diff)`

**Xong P3 khi**: Biên bản `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` ghi PASS cho đủ 4 hạng mục `QC-I1..I4` và không có thay đổi ngoài `docs/`.

## Cụm song song

- **Cụm 1 (song song, 3 task độc lập):** `T1.1` · `T1.2` · `T1.3` — 3 trục khảo sát rời nhau hoàn toàn (`t1-1`, `t1-2`, `t1-3`), không dùng chung tệp ghi, `Worktree: none`, `scoped-write` vào `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/`.
- **Cụm 2 (tuần tự phụ thuộc):** `T2.1` → `T2.2` → `T3.1` — hợp nhất bằng chứng, viết báo cáo, rồi chạy kiểm chứng `QC-I1..I4`.

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng ở Cụm 1 vì 3 task ghi 3 cặp file tách rời hoàn toàn. Các file tổng hợp (`evidence.jsonl`, báo cáo `.md`, biên bản QC `.md`) mỗi file chỉ có **một chủ ghi duy nhất** (`T2.1`, `T2.2`, `T3.1`).

## Definition of Done

Trỏ về §6 của spec (`muc_qc=full`). Đánh `[x]` ngay khi đạt PASS kèm bằng chứng trong biên bản QC:

- [x] Q1 `QC-I1` — 100% `[EV-xxx]` tồn tại trong `evidence.jsonl`, 100% `path:line` khớp đĩa, 0 placeholder, `git diff --name-only dev` chỉ trong `docs/` — kiểm bằng script xác minh `QC-I1` + `git diff --name-only dev`
- [x] Q2 `QC-I2` — 100% phát hiện trọng yếu (`Claim <-> path:line`) khớp đúng mã nguồn Rust, Python, MCP policy và CLI — kiểm bằng đối chiếu đĩa `L2` ghi trong `docs/tdq/qc/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md`
- [x] Q3 `QC-I3` — Đủ phản biện rủi ro cho từng điểm đề xuất hạ xuống `reminder`/`instruct` và đối chiếu khác biệt 3 host (Antigravity, Claude Code, Codex) — kiểm theo checklist mục phản biện trong báo cáo & biên bản QC
- [x] Q4 `QC-I4` & `doc_lint` — Đủ nhãn độ tin cậy `QC-I4`, `doc_lint.py` exit 0 cho brief/spec/plan/report và xuất thành công Archify HTML ở phase `report` — kiểm bằng `py -3 -X utf8 scripts/doc_lint.py` + kiểm tra tệp `.html` > 0 byte
