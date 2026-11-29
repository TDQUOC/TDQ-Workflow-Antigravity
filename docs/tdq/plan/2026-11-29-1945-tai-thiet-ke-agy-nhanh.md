# PLAN — Phân tích TDQ Workflow và đề xuất tái thiết kế siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Spec: ../spec/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md (bản 1.0, ĐÃ DUYỆT)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Mode thực thi: subagent — ĐÃ CHỐT (tdq_bench đo Winner: đội 12.3 phút vs main 14.3 phút, nhanh hơn 2.0 phút ở hệ số 1.5×)
Trạng thái plan: HOÀN THÀNH

> **Tóm tắt dễ hiểu:** Kế hoạch gồm ba đợt rõ ràng: chạy song song bốn trục khảo sát nội bộ và nghiên cứu web, rồi tổng hợp hai phương án kèm bộ prompt mẫu. Sau đó một trợ lý Red-Team độc lập sẽ phản biện ở mức ultra, tuyệt đối không chỉnh sửa mã sản phẩm ngoài thư mục docs.

## Mục lục

- Phân bổ Model & Effort
- Quy tắc thi hành (áp cho mọi task)
- Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng
- P1 — Khảo sát song song 4 trục độc lập (Nội bộ + AGY Native + Research Web + Prompt Audit)
- P2 — Hợp nhất bằng chứng, so sánh 2 phương án và viết báo cáo + bộ prompt mẫu
- P3 — Kiểm chứng mức ultra (Red-Team độc lập QC-I3 + QC-I1..I4)
- Cụm song song
- Luật file nóng (một file, nhiều task chạm)
- Definition of Done

## Phân bổ Model & Effort

> User được quyền đổi `type model` hoặc `effort` lúc duyệt plan. Thang model: `skills/tdq-conventions/references/subagent-tuning.md`.

| Pha | Vai trò | Model | Effort | Ghi chú |
|---|---|---|---|---|
| `implement` (P1) | 4 subagent khảo sát (`tdq-explorer` / `self` research) | `inherit` | `medium` | 4 trục độc lập, `Worktree: none`, `scoped-write` vào `docs/tdq/artifacts/<slug>/` và `docs/tdq/research/<slug>.md` |
| `implement` (P2) | Leader tổng hợp kiến trúc & Prompt Master | `inherit` | `high` | Hợp nhất `evidence.jsonl`, so sánh 2 phương án, soạn bộ prompt/rule mẫu |
| `qc` (P3) | Red-Team độc lập (`tdq-reviewer`) + kiểm chứng `QC-I1..I4` | `inherit` | `high` | Mức `ultra`: phản biện độc lập >= 5 rủi ro chất lượng + kiểm cơ học `L1/L4` & `L2` |
| `report` | Hoàn thiện báo cáo & Archify HTML | `inherit` | `medium` | Render Archify HTML và trình bày gọn dễ hiểu trong chat |

## Quy tắc thi hành (áp cho mọi task)

1. Thứ tự phase là thứ tự phụ thuộc — không đảo.
2. Mỗi task: đánh `[~]` (hoặc `[>]` khi giao subagent) khi bắt đầu → chạy kiểm chứng → đổi sang `[x]` NGAY vào file này.
3. Tuyệt đối không sửa bất kỳ file nào ngoài `docs/` (`work_kind=investigate`).
4. Mọi phát hiện nội bộ phải gắn `[EV-xxx]` với `path:line` thực trên đĩa; mọi phát hiện bên ngoài phải có URL thật và ngày truy cập.
5. QC FAIL → thêm task fix vào mục QC của file này, lặp tới khi PASS.
6. Không commit/push cho đến khi user yêu cầu.
7. Tuân thủ 6 mã cấm cơ học (`ANTI-1..ANTI-6`).

## Ràng buộc toàn cục & Bản đồ Sở hữu Hợp đồng (Ownership Map)

- Toàn bộ file tạo/sửa chỉ nằm trong `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/`, `docs/tdq/research/`, `docs/tdq/reports/`, `docs/tdq/qc/`, `docs/tdq/plan/` và `docs/workinglog/`.
- `GIỮ NGUYÊN` toàn bộ `hooks/`, `scripts/`, `plugins/`, `tests/`, `skills/`.

| Hợp đồng / Ký hiệu (§3c) | File & Task sở hữu | Task / File tiêu thụ |
|---|---|---|
| Shard Trục 1 (`t1-1-overhead-multihost.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-1-overhead-multihost.md` (`T1.1`) | `T2.1`, `T2.2`, `T3.1` |
| Shard Trục 2 (`t1-2-agy-native.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.md` (`T1.2`) | `T2.1`, `T2.2`, `T3.1` |
| Hồ sơ Research Web (`docs/tdq/research/<slug>.md`, `t1-3.ev.jsonl`) | `docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (`T1.3`) | `T2.1`, `T2.2`, `T3.1` |
| Shard Trục 4 (`t1-4-prompt-audit-pa2.md`, `.ev.jsonl`) | `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-4-prompt-audit-pa2.md` (`T1.4`) | `T2.1`, `T2.2`, `T3.1` |
| Sổ bằng chứng hợp nhất (`evidence.jsonl`) | `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl` (`T2.1`) | `T2.2`, `T3.1` |
| Báo cáo đề xuất + bộ prompt mẫu (`<slug>.md`) | `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (`T2.2`) | `T3.1`, phase `report` |

## P1 — Khảo sát song song 4 trục độc lập (Nội bộ + AGY Native + Research Web + Prompt Audit)

- [x] **T1.1** (e8m) Đo định lượng toàn bộ nguồn gây chậm, thuế thủ tục (3 kịch bản: hỏi nhanh / sửa nhỏ / việc lớn) và kiểm kê 100% thành phần đa-host thừa (Claude Code, Codex, OpenCode, Aider, Paperclip) trong `scripts/`, `hooks/`, `plugins/tdq-workflow-agy/` — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-1-overhead-multihost.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=12 and all('path' in r and 'line' in r for r in rows)"`
  - Req: `§1, §2 #2, §3 Trục 1` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file mã nguồn
  - Chạm: `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-1-overhead-multihost.md` (tạo mới), `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-1-overhead-multihost.ev.jsonl` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `scripts/`, `hooks/`, `plugins/tdq-workflow-agy/`, `.claude-plugin/`, `.codex*`, `.opencode/` | Produces: `t1-1-overhead-multihost.md` + `.ev.jsonl`
  - Neo & Công cụ: `run_command` đo thống kê + `read_file` + `write_file` tạo mới shard trong `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/`
  - Trước → Sau: Mới có tổng dung lượng thô → Có bản phân rã chính xác từng nhóm tệp cắt bỏ được khi chỉ giữ Antigravity và chi phí tool call từng kịch bản
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.1`, HỆ THỐNG PHẢI liệt kê đủ danh mục tệp/script đa-host có thể xóa, số vòng hook/CLI ở 3 kịch bản và >= 12 bằng chứng khớp đĩa
  - Logic cốt lõi: Phân loại 181 script + 278 file plugin thành 3 nhóm (Lõi AGY giữ · Đa-host/Legacy xóa · Gộp gọn); đo thực số bước thủ tục ở 3 kịch bản
  - Ca góc hiểm & Assert: Tách rõ phần code đa-host nằm bên trong file dùng chung (`pre_tool_use.rs`, `tdq_setup.py`, `build_portable.py`) · `assert len(rows) >= 12`

- [x] **T1.2** (e7m) Kiểm kê toàn bộ cơ chế native của Antigravity 2.0 (rules `always_on`/`glob`, progressive skills, hooks lifecycle, `ask_question`, `update_steps`, `invoke_subagent`, `swarm`, `run_workflow`, plugin manifest) đối chiếu cái nào thay thế được cho TDQ hiện tại — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=10 and all('path' in r and 'line' in r for r in rows)"`
  - Dùng: `antigravity-guide`, `agy-customizations`
  - Để: Đọc trực tiếp tài liệu gốc Antigravity 2.0 (nạp 2 skill trước khi phân tích) để lập bản đồ chính xác cơ chế native có thật trên host
  - Ra: `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.md` và `t1-2-agy-native.ev.jsonl`
  - Kiểm: `py -3 -X utf8 -c "import pathlib; t=pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.md').read_text(encoding='utf-8'); assert 'antigravity-guide' in t and 'agy-customizations' in t"`
  - Không dùng cho: Không chỉnh sửa cấu hình thật của Antigravity hay tự tạo plugin mới
  - Req: `§1, §2 #2, §3 Trục 2, §3b` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file cấu hình/mã nguồn
  - Chạm: `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.md` (tạo mới), `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-2-agy-native.ev.jsonl` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: skill `antigravity-guide` + `agy-customizations` + `docs/tdq/artifacts/2026-11-29-1912-chuyen-chan-sang-nhac-nho/t1-1-rust-hosts.md` | Produces: `t1-2-agy-native.md` + `.ev.jsonl`
  - Neo & Công cụ: `read_file` đọc 2 `SKILL.md` built-in + tài liệu tham chiếu liên quan + `write_file` tạo mới shard
  - Trước → Sau: Thiết kế cũ tự làm lại nhiều thứ theo kiểu Claude Code → Có bản đồ đối chiếu 1-1 những tính năng Antigravity 2.0 đã hỗ trợ native để loại bỏ code trùng lặp
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.2`, HỆ THỐNG PHẢI liệt kê đủ cơ chế rules/skills/hooks/UI/subagents native của Antigravity kèm giới hạn thực tế
  - Logic cốt lõi: Đọc `antigravity-guide` & `agy-customizations`, lập bảng `Tính năng TDQ cũ | Primitive Native AGY 2.0 | Có thể bỏ/rút gọn gì`
  - Ca góc hiểm & Assert: Chỉ rõ giới hạn AGY 2.0 `PreToolUse` (không có sync `additionalContext`, có `ask`/`overwrite`) · `assert len(rows) >= 10`

- [x] **T1.3** (e8m) Nghiên cứu tổng hợp thực hành tốt nhất 2025–2026 về AI Agent Harness Engineering, Prompt/Context Engineering, KV-Cache Prefix Stability, Instruction Dilution và Progressive Disclosure cho Skills — Test: `py -3 -X utf8 -c "import json,pathlib; r=pathlib.Path('docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md').read_text(encoding='utf-8'); rows=[json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-3-ai-prompt-research.ev.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; assert r.count('http')>=4 and len(rows)>=6 and all('url' in x for x in rows)"`
  - Req: `§1, §2 #1, §3 Trục 3` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file mã nguồn
  - Chạm: `docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (tạo mới), `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-3-ai-prompt-research.ev.jsonl` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `search_web` truy vấn nguồn chính thống (Anthropic, Google/DeepMind, OpenAI, papers) | Produces: hồ sơ research + `.ev.jsonl`
  - Neo & Công cụ: `search_web` (4–5 góc độ) + `write_file` tạo mới hồ sơ research và shard
  - Trước → Sau: Chưa có cơ sở nghiên cứu ngoài cho tái thiết kế prompt/harness → Có >= 4 nguồn chính thống có URL chứng minh nguyên tắc tối ưu tốc độ, KV-cache và giảm nhiễu luật
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.3`, HỆ THỐNG PHẢI có >= 4 nguồn chính thống kèm URL thật, ngày xuất bản/truy cập và hàm ý thiết kế trực tiếp cho TDQ-AGY
  - Logic cốt lõi: Truy vấn 4 trục: Context Engineering & KV-cache stability · Instruction count degradation / Prompt bloat · Progressive Disclosure Skills · Minimal-Harness Coding Agents
  - Ca góc hiểm & Assert: Tuyệt đối không bịa URL hay số liệu nghiên cứu; phân biệt rõ nguồn chính thức vs blog phân tích · `assert r.count('http') >= 4`

- [x] **T1.4** (e7m) Kiểm toán định lượng Prompt & Token Bloat (`~/.gemini/GEMINI.md`, `AGENTS.md`, 81 tệp `plugins/tdq-workflow-agy/skills/`, 8 tệp `agents/`, `PreInvocation`/`SessionStart` injections) và tích hợp kết quả chuyển chặn → nhắc (`PA2`) từ báo cáo `1912` — Test: `py -3 -X utf8 -c "import json,pathlib; p=pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-4-prompt-audit-pa2.ev.jsonl'); rows=[json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.strip()]; assert len(rows)>=10 and all('path' in r and 'line' in r for r in rows)"`
  - Req: `§1, §2 #2, §3 Trục 4` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file prompt/skill hiện tại
  - Chạm: `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-4-prompt-audit-pa2.md` (tạo mới), `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-4-prompt-audit-pa2.ev.jsonl` (tạo mới)
  - Cần: Không
  - Giao tiếp: Consumes: `GEMINI.md`, `AGENTS.md`, `plugins/tdq-workflow-agy/skills/**`, `agents/**`, `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md` | Produces: `t1-4-prompt-audit-pa2.md` + `.ev.jsonl`
  - Neo & Công cụ: Python đo ký tự/token/trùng lặp chỉ dẫn + `read_file` + `write_file` tạo mới shard
  - Trước → Sau: Chưa rõ luật nào đang lặp lại 3–4 nơi và tốn bao nhiêu token đầu phiên → Có bảng phân tích chi tiết độ trùng lặp prompt, điểm phá KV-cache và điểm cắt nén cụ thể
  - Tiêu chí chấp nhận (EARS): KHI kết thúc `T1.4`, HỆ THỐNG PHẢI đo chính xác byte/token ước tính của từng lớp prompt, chỉ rõ các đoạn luật trùng lặp giữa `GEMINI.md` ↔ `AGENTS.md` ↔ `skills/` và cách tích hợp `PA2`
  - Logic cốt lõi: Đo kích thước từng file `SKILL.md`, đếm mức lặp lại các khối quy tắc (LSP, Soul, Git, UI gate, 7-rung), kiểm tra nội dung `SessionStart`/`PreInvocation` bơm động
  - Ca góc hiểm & Assert: Chỉ rõ chuỗi có timestamp hoặc state động làm hỏng KV-cache prefix · `assert len(rows) >= 10`

**Xong P1 khi**: Cả 4 shard `t1-1`..`t1-4`, hồ sơ `docs/tdq/research/<slug>.md` và 4 tệp `.ev.jsonl` tồn tại, hợp lệ JSON, mọi nguồn nội bộ khớp đĩa và mọi nguồn web có URL thật.

## P2 — Hợp nhất bằng chứng, so sánh 2 phương án và viết báo cáo + bộ prompt mẫu

- [x] **T2.1** (e4m) Hợp nhất sổ bằng chứng `evidence.jsonl` từ 4 shard (đánh số `[EV-001..]` duy nhất, kiểm 100% đường dẫn nội bộ tồn tại trong biên dòng và 100% nguồn web có URL) — Test: `py -3 -X utf8 -c "import json,pathlib; rows=[json.loads(l) for l in pathlib.Path('docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl').read_text(encoding='utf-8').splitlines() if l.strip()]; ids=[r['id'] for r in rows]; assert len(rows)>=35 and len(ids)==len(set(ids))"`
  - Req: `§2 #2, §3c Bước 1` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file ngoài `docs/`
  - Chạm: `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl` (tạo mới)
  - Cần: `T1.1`, `T1.2`, `T1.3`, `T1.4`
  - Giao tiếp: Consumes: 4 tệp `t1-*.ev.jsonl` | Produces: `evidence.jsonl` hợp nhất
  - Neo & Công cụ: Python hợp nhất & kiểm biên dòng/URL → `write_file` tạo mới `evidence.jsonl`
  - Trước → Sau: 4 shard rời → 1 sổ bằng chứng nguồn sự thật duy nhất `[EV-001..]`
  - Tiêu chí chấp nhận (EARS): KHI hợp nhất xong, HỆ THỐNG PHẢI đảm bảo 100% ID duy nhất, 0 đường dẫn lỗi và 0 nguồn ngoài thiếu URL
  - Logic cốt lõi: Gom 4 `.ev.jsonl`, chuẩn hóa ID tuần tự, kiểm `is_file()` & `1 <= line <= max_lines` cho nguồn đĩa, kiểm `url.startswith('http')` cho nguồn web
  - Ca góc hiểm & Assert: Không để lọt bản ghi thiếu `confidence` · `assert len(ids) == len(set(ids))`

- [x] **T2.2** (e14m) Viết bản thảo báo cáo phân tích & đề xuất tái thiết kế `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (4 phần chuẩn, phân rã ngân sách tốc độ & token, so sánh Phương án A cắt gọt `tdq-workflow-agy` vs Phương án B `AGY-Native v2`, chốt 1 khuyến nghị chính, bản vẽ kiến trúc + bộ prompt/rule mẫu copy-dùng-được + lộ trình triển khai) — Test: `py -3 -X utf8 "C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy\scripts\doc_lint.py" docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`
  - Req: `§2 #3, §3c Bước 2-3` · Ngoài phạm vi: `GIỮ NGUYÊN` mọi file mã nguồn sản phẩm
  - Chạm: `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (tạo mới)
  - Cần: `T2.1`
  - Giao tiếp: Consumes: `evidence.jsonl`, 4 shard `t1-*.md`, `docs/tdq/research/<slug>.md`, báo cáo `1912` | Produces: báo cáo tổng hợp + bộ prompt mẫu
  - Neo & Công cụ: `write_file` tạo mới `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`
  - Trước → Sau: Chưa có bản thiết kế AGY-only tối ưu tốc độ → Có báo cáo hoàn chỉnh góc nhìn Chuyên gia AI + Prompt Master + Kiến trúc sư, đủ số liệu, so sánh 2 phương án, khuyến nghị chính và prompt/rule mẫu sẵn dùng
  - Tiêu chí chấp nhận (EARS): KHI viết xong báo cáo, HỆ THỐNG PHẢI vượt qua `doc_lint.py` exit 0, giữ đủ `Spec → Plan → QC → Archify` cho việc lớn, gắn đủ `[EV-xxx]` và nhãn độ tin cậy `QC-I4`
  - Logic cốt lõi: Kết nối 4 trục: phân rã độ trễ thực (thuế vòng lặp + prompt/KV-cache + subprocess + hard-block) → bảng tận dụng AGY 2.0 native → 2 phương án + 1 khuyến nghị → bộ prompt/rule mẫu + lộ trình
  - Ca góc hiểm & Assert: Tách rõ cái gì chạy 0-overhead ở Fast Path vs cái gì bật đủ `Spec → Plan → QC → Archify` ở Deep Path · `doc_lint.py` exit 0

**Xong P2 khi**: `evidence.jsonl` hợp nhất không có bản ghi lỗi và báo cáo Markdown vượt qua `doc_lint.py` (exit 0).

## P3 — Kiểm chứng mức ultra (Red-Team độc lập QC-I3 + QC-I1..I4)

Log: BỎ — request loại `investigate` không tạo hay sửa mã nguồn chạy được.

- [x] **T3.1** (e8m) Cử subagent `tdq-reviewer` độc lập chạy vòng Red-Team (`QC-I3` mức `ultra`) phản biện >= 5 rủi ro tụt chất lượng khi cắt gọt → bổ sung biện pháp bù trừ vào báo cáo → chạy kiểm cơ học `QC-I1`, đối chiếu nguồn `QC-I2`, kiểm nhãn `QC-I4` + hợp đồng 2 skill `DÙNG`, và ghi biên bản `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` — Test: `py -3 -X utf8 -c "import pathlib,subprocess; diff=[l for l in subprocess.check_output(['git','diff','--name-only','dev'],text=True).splitlines() if l.strip()]; assert all(f.startswith('docs/') for f in diff) and pathlib.Path('docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md').is_file()"`
  - Req: `§2 #5, §3c Bước 4, §6 Q1-Q4` · Ngoài phạm vi: `GIỮ NGUYÊN` toàn bộ file ngoài `docs/`
  - Chạm: `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` (tạo mới), `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t3-1-redteam.md` (tạo mới)
  - Cần: `T2.2`
  - Giao tiếp: Consumes: báo cáo `T2.2`, `evidence.jsonl`, `docs/tdq/research/<slug>.md` | Produces: phản biện Red-Team `t3-1-redteam.md` + biên bản QC `ultra`
  - Neo & Công cụ: `invoke_subagent` (`tdq-reviewer`, `Worktree: none`, `scoped-write`) + Python script `QC-I1/I2` + `write_file` tạo mới biên bản QC
  - Trước → Sau: Bản đề xuất chưa qua phản biện độc lập → Đã qua Red-Team tấn công >= 5 rủi ro chất lượng, bổ sung đối trọng vào báo cáo và xác nhận PASS 4/4 DoD
  - Tiêu chí chấp nhận (EARS): KHI hoàn thành `T3.1`, HỆ THỐNG PHẢI có >= 5 phản biện Red-Team được xử lý, 100% `[EV-xxx]` hợp lệ, 0 file ngoài `docs/`, và `doc_lint.py` exit 0
  - Logic cốt lõi: Subagent Red-Team phản biện từng hạng mục cắt bỏ → leader cập nhật bảng giảm thiểu rủi ro trong báo cáo → chạy script `QC-I1`/`QC-I2` + kiểm hợp đồng skill `T1.2` → ghi biên bản QC
  - Ca góc hiểm & Assert: Không để bản báo cáo mâu thuẫn với `soul.md` hay làm mất chất lượng ở model yếu · `assert all(f.startswith('docs/') for f in diff)`

**Xong P3 khi**: Biên bản `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` ghi PASS cho đủ `Q1`–`Q4` (kèm kết quả Red-Team độc lập) và 0 file ngoài `docs/`.

## Cụm song song

- **Cụm 1 (song song, 4 task độc lập):** `T1.1` · `T1.2` · `T1.3` · `T1.4` — 4 trục khảo sát & nghiên cứu web hoàn toàn tách biệt, không trùng file ghi, `Worktree: none`, `scoped-write` vào `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/` và `docs/tdq/research/`.
- **Cụm 2 (tuần tự phụ thuộc):** `T2.1` → `T2.2` → `T3.1` — hợp nhất sổ bằng chứng, viết báo cáo + prompt mẫu, rồi chạy Red-Team độc lập & QC `ultra`.

## Luật file nóng (một file, nhiều task chạm)

Không có file nóng ở Cụm 1 vì 4 task sở hữu 4 cặp tệp hoàn toàn rời nhau. Các tệp tổng hợp (`evidence.jsonl`, báo cáo `.md`, biên bản QC `.md`) mỗi tệp chỉ có một chủ ghi theo thứ tự phụ thuộc (`T2.1` → `T2.2` → `T3.1`).

## Definition of Done

Trỏ về §6 của spec (`muc_qc=ultra`). Đánh `[x]` ngay khi đạt PASS kèm bằng chứng trong biên bản QC:

- [x] Q1 `QC-I1` — 100% `[EV-xxx]` tồn tại trong `evidence.jsonl`, 100% `path:line` nội bộ khớp đĩa, 100% nguồn web có URL thật, 0 placeholder, `git diff --name-only dev` chỉ trong `docs/` — kiểm bằng script xác minh `QC-I1` + `git diff --name-only dev`
- [x] Q2 `QC-I2` — 100% số đo định lượng và tính năng native Antigravity 2.0 khớp trực tiếp đĩa và tài liệu `antigravity-guide`/`agy-customizations` — kiểm bằng đối chiếu đĩa `L2` ghi trong `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`
- [x] Q3 `QC-I3` (Red-Team độc lập — `ultra`) — Subagent `tdq-reviewer` độc lập phản biện >= 5 rủi ro tụt chất lượng khi cắt gọt và toàn bộ điểm hợp lệ đã có biện pháp bù trừ trong báo cáo — kiểm theo `t3-1-redteam.md` và mục phản biện trong báo cáo
- [x] Q4 `QC-I4`, hợp đồng skill & `doc_lint` + Archify HTML — Đủ nhãn độ tin cậy, kiểm hợp đồng 2 skill `DÙNG` (`antigravity-guide`, `agy-customizations`), `doc_lint.py` exit 0 cho toàn bộ brief/spec/plan/report và xuất thành công Archify HTML > 0 byte ở phase `report` — kiểm bằng lệnh `Kiểm` của `T1.2` + `doc_lint.py` + kiểm tệp `.html`
