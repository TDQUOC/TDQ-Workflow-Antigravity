# QUICK — Điều tra lỗi hook chặn duyệt trên giao diện câu hỏi và đề xuất hướng sửa

**Ngày:** 2026-11-29 · Brief: ../brief/2026-11-29-0018-loi-hook-chan-duyet-ui.md · Lane: quick
Work kind: investigate · **Trạng thái:** HOÀN THÀNH
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
**Ước tính sẽ dùng skill:** `tdq-conventions`, `tdq-build` (phần điều tra & báo cáo đề xuất)

> **Tóm tắt dễ hiểu:** Người dùng chọn duyệt qua hộp thoại câu hỏi của giao diện nhưng vẫn bị hook chặn khi agent ghi nhận trạng thái duyệt. Đợt điều tra này lần theo toàn bộ đường đi sự kiện ở cả bản Python và bản Rust trên Antigravity lẫn Claude Code. Kết quả sẽ chốt đúng điểm gãy, thử tái hiện thực tế trong sandbox tạm và đề xuất phương án sửa triệt để an toàn để bạn chọn trước khi đụng mã nguồn.

## Phạm vi
- **Trong:** Truy vết luồng `ask_question` / `AskUserQuestion` qua `PostToolUse`, `PreInvocation`, `UserPromptSubmit`, `bash_gate`, `edit_gate`, `ask_gate`, Rust `tdq-dispatch` và `tdq_state.py`; tái hiện phản chứng trên thư mục tạm; đối chiếu rủi ro giả mạo; xuất báo cáo đề xuất Markdown và Archify HTML.
- **NGOÀI:** Chưa sửa mã nguồn vận hành (`hooks/`, `scripts/`) hay cài đặt lại plugin cục bộ cho tới khi bạn duyệt phương án sửa từ báo cáo.
- Bỏ vòng phạm vi: Yêu cầu chỉ tập trung đúng một cụm cơ chế là cầu nối duyệt qua giao diện câu hỏi và các cổng hook TDQ.
- Bỏ B0: Toàn bộ thư mục `hooks/`, `scripts/`, `tools/` đều đã có tiền lệ và kiểm thử sẵn trong repo.
- Bỏ B2: Toàn bộ hành vi hook nằm gọn trong mã nguồn nội bộ TDQ-Workflow, không phụ thuộc dịch vụ ngoài.

## Task

- [x] **T1** (e6m) Truy vết luồng sự kiện và thực nghiệm phản chứng giữa `ask_question` / `AskUserQuestion` với các cổng duyệt (`[TDQ:APPROVE]`, `mode`, `[TDQ:GIT]`, `mcp_policy`, `escalate-to-build`) trên Rust và Python, ghi sổ bằng chứng `[EV-xxx]` — Test: `py -3 -X utf8 -c "from pathlib import Path; p=Path('docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/evidence.jsonl'); assert p.is_file() and len(p.read_text(encoding='utf-8').splitlines())>=4"`
  - Chạm: `docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/evidence.jsonl`, `docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/rca-matrix.md`
  - Gồm 2 trục độc lập: (A) Python/Rust hook lifecycle (`PreInvocation`, `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, `bash_gate`, `edit_gate`) + thử nghiệm sandbox tái hiện `[TDQ:APPROVE]` / `[TDQ:GIT]`; (B) hợp đồng host Antigravity vs Claude Code payload của `ask_question` / `AskUserQuestion` và các cổng liên quan.
- [x] **T2** (e8m) Phân tích bảo mật chống giả mạo (`MCP quarantine`, spoofing tool output, replay), thiết kế các phương án sửa triệt để đa host kèm bảng trade-off, viết báo cáo đề xuất + Archify HTML và kiểm chứng `QC-I1..I4` — Test: `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.md`
  - Chạm: `docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.md`, `docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/bao-cao.archify.md`

## Definition of Done
- Tệp `docs/tdq/artifacts/2026-11-29-0018-loi-hook-chan-duyet-ui/evidence.jsonl` tồn tại với tối thiểu `4` bản ghi `[EV-xxx]` đã kiểm chứng thực tế trên đĩa và sandbox tạm.
- Mọi kết luận chính và phương án sửa trong `docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.md` gắn đúng nhãn tin cậy và dẫn `path:line` thực (`QC-I1..I4` đạt `100%`).
- `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-29-0018-loi-hook-chan-duyet-ui.md` thoát `0` và bản Archify HTML báo cáo xác minh `current`.
- `git diff --name-only dev` chỉ chứa các tệp tài liệu/báo cáo dưới `docs/`, không thay đổi tệp mã nguồn nào.

## QC

- **Tổng hợp kết quả:** `PASS` (`QC-I1..I4` đạt `100%`, không sửa tệp mã nguồn nào).
- **QC-I1 (Sổ bằng chứng `[EV-xxx]`):** `evidence.jsonl` chứa `6/6` bản ghi `EV-001..EV-006` gắn `verified: true` kèm tệp thô `raw/EV-001.txt`..`raw/EV-006.txt` được sinh bởi `repro_rca.py`.
- **QC-I2 (Dẫn chiếu `path:line` & Nhãn tin cậy):** Đối chiếu tự động xác nhận `22` liên kết `file:///` và `5` cụm `path:line` trong báo cáo đều tồn tại và đúng biên dòng (`0` lỗi).
- **QC-I3 (`doc_lint` & Archify HTML):** `doc_lint.py` trên báo cáo đạt `0` vi phạm (`R16 → 0 finding(s)`); `tdq_archify.py verify` trả `status=current` (`valid: true`).
- **QC-I4 (Chốt không sửa mã nguồn):** `git diff --name-only dev` và danh sách tệp mới chỉ nằm trong `docs/` (`0` tệp code bị thay đổi).
