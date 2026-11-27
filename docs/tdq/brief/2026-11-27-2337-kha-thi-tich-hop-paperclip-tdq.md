# BRIEF — Nghiên cứu và phân tích khả năng mở request tích hợp các phần tương thích từ Paperclip vào TDQ Workflow

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> Vậy phân tích và resresch xem có thể mở 1 request tích hợp những cái có thể vào tdq workflow không
> *(Bối cảnh chốt thêm `2a` ở lượt trước: mở request phân tích và research chuyên sâu để chốt danh sách hạng mục tích hợp thẳng vào code TDQ được, kiểm tra tương thích Rust, bộ 5049 test và đối chiếu web/MCP mới trước khi quyết định chuyển sang code).*

- **Mục tiêu:** Khảo sát sâu toàn bộ phần còn lại chưa tích hợp của Paperclip (`C:/Users/admin/Documents/paperclip`), đối chiếu với kiến trúc `TDQ-Workflow-Antigravity v0.108.0` (cả lớp Python, Rust `tdq-dispatch.exe`, bộ 5049 test và chính sách `mcp_policy.py`) cùng nghiên cứu web/MCP cập nhật mới nhất để chốt danh sách cụ thể những gì **tích hợp thẳng vào code TDQ được** trong một request build kế tiếp (bao gồm lộ trình mở rộng Domain Pack Pha A–B, các cơ chế điều phối/công cụ bổ trợ còn lại như Inline Annotations, Skill Test Inputs/Versions, Prompt Injection Guard, Secret Redaction, Work Queues/Decision Models… và các plugin/MCP ngoài khả thi).
- **Phạm vi bước đầu:** Điều tra, đối chiếu mã nguồn hai kho và tìm kiếm web/tài liệu chuẩn cho các pattern kỹ thuật + hệ sinh thái MCP mới; không sửa mã nguồn trong request nghiên cứu này (`work_kind=investigate`, `domain_id=research-rca`).
- **Điểm chưa rõ cần làm rõ ở pha phân tích:**
  - Mục tiêu tích hợp muốn tập trung chính vào **nhóm nào**: (a) chỉ cụm nâng cấp Domain Pack & Skill/MCP mở rộng từ báo cáo trước (Pha A + Pha B + cấu hình Pha C), hay (b) gom thêm các cơ chế mới từ kho Paperclip (chống prompt injection, che secret trong log, skill regression test inputs, inline annotation trên Archify, atomic task queue…) thành một đợt nâng cấp lớn `v0.109.0`?
  - Tiêu chí đánh đổi: ưu tiên gói gọn ít đụng Rust/chữ ký lõi để an toàn tuyệt đối cho 5049 bài test, hay chấp nhận sửa cả Rust dispatcher + nâng schema nếu giá trị cao?
  - Có cần kết nối với bản cập nhật trực tuyến mới nhất của `paperclipai/paperclip` và Antigravity plugin/MCP ngoài máy hiện tại hay giữ đối chiếu theo hệ sinh thái đang dùng?

## Hiểu & kiến thức

### Năng lực dùng được

| Skill / Tool | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-status`, `tdq-setup`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành workflow TDQ (`full` + `investigate`) |
| `search_web` | `built-in` | DÙNG | Tra cứu cập nhật `paperclipai/paperclip` sau `2026-11-17` và chuẩn MCP/Antigravity hiện hành (do `tavily-primary` chưa kết nối trong tool inventory hiện tại) |
| `search_marketplace` | `built-in` | DÙNG | Đối chiếu plugin/MCP mới khả thi để ghép cấu hình mở rộng thực tế |
| Đã xét 40+ skill khác (`tdq-browser-test`, `tdq-browser-research`, Google Workspace, Gemini API, `a11y-debugging`, `generative_ui`…) | `user/plugin/built-in` | KHÔNG | khác lĩnh vực |

### Điểm chạm & Hiện trạng nông đã xác nhận

- **Đã có sẵn ở TDQ `v0.108.0` (`P0`–`P2`):** Sidecar lock/lease (`scripts/tdq_lease.py`), 3-tier queue + `blocked_by`, Circuit Breaker + Budget soft/hard cap (`scripts/tdq_timing.py`), `mcp_policy.py` (`balanced`), 4 Domain Pack + `KhoBM25` + Zero-Downgrade (`scripts/tdq_domains.py`, `scripts/skill_router.py`), cầu nối 1 chiều `tdq_paperclip_bridge.py` (`enabled: false`), và danh mục `6` hạng mục `CẤM` copy (`master-roadmap.md:75-86` — PG nhúng, Plugin UI same-origin, `local_trusted` Windows, binary `darwin-arm64`, heartbeat rỗng, gỡ TCAS/Verify-by-Effect).
- **Kho Paperclip (`C:/Users/admin/Documents/paperclip` `9c776cdf39`, >130 file `doc/*.md`) còn nhiều phân hệ chưa chắt lọc vào TDQ:**
  - `doc/prompt-injection-prevention.md` (136 dòng): quét tool-result + regex local + redaction mismatch guard.
  - `doc/TASK-WATCHDOG.md` (252 dòng) + `task-recovery.md` + `dependency-wake-recovery.md`: kiểm chứng subtree dừng sai (`false done` / `stalled`) và hồi phục phụ thuộc.
  - `doc/memory-landscape.md` (176 dòng) + `agent-instruction-revisions.md` + `evals.md` + `html-artifact-previews.md` + `AGENT-ARTIFACTS.md` + `SECRETS-AWS-PROVIDER.md` / redaction.
- **Lộ trình từ request trước (`2026-11-27-1955`) còn chờ triển khai:** Pha A (schema validate + priority/tie-breaker cho `tdq_domains.py`, tách `devops` khỏi `ops-checklist`), Pha B (`security`/`devops` dynamic packs), Pha C (bộ mẫu `mcp-policy` + pack cho `designer`/`cmo`/`cfo`).

### Phạm vi & Quyết định đã chốt (`1a 2a 3a 4a`)

- **Phạm vi tích hợp mục tiêu (`1a`):** Gom hai mảng gọn nhẹ & thực dụng cao — (1) cụm nâng cấp Domain Pack + `mcp_policy` mở rộng (Pha A–C từ báo cáo trước) và (2) lớp bảo mật/kiểm định còn thiếu từ Paperclip (chống prompt injection local, che secret trong log, watchdog chống stop giả, skill eval/contract).
- **Giới hạn kỹ thuật (`2a`):** Giữ nguyên `schema_version=6` ở `state.json`, tròn `23` mã cổng AGY, chạy thuần Python stdlib + Rust `tdq-dispatch`, `0` database ngoài và không làm vỡ bộ `5049` test hiện tại.
- **Đối chiếu bên ngoài (`3a`):** Có kiểm tra cập nhật mới nhất của `paperclipai/paperclip` sau `2026-11-17` và hệ sinh thái MCP/Antigravity hiện hành qua `search_web` + `search_marketplace`, lưu thành `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`.
- **Mức QC (`4a`):** `full` (`QC-I1..I4`: grounding tự động `100%` `[EV]`/`path:line`, đối chiếu nguyên văn L2, kiểm chứng 4 giả thuyết kèm phản ví dụ, `doc_lint` `0` lỗi và `0` sửa code; không gọi `tdq-qc-tester`).
- **Ràng buộc kiến trúc (`docs/kien-truc.md`):** Chỉ ghi trạng thái qua `scripts/tdq_state.py`; không sửa bất kỳ file nào ngoài `docs/` trên `TDQ-Workflow-Antigravity` và `0` thay đổi trong `C:/Users/admin/Documents/paperclip`.

### 4 giả thuyết kiểm chứng (`H1`–`H4`)

- **H1 (Nâng cấp Domain Pack Pha A–B + cấu hình Pha C):** Có thể gom trọn gia cố `tdq_domains.py` (schema validation, `priority`/tie-breaker, tách `devops`) cùng pack động `security`/`devops` và bộ mẫu `docs/tdq/mcp-policy.json` vào `1` request `feature` tiếp theo mà giữ nguyên `5049` test, `schema_version=6` và `23` AGY gate code (chỉ build lại Rust nếu muốn nhúng thêm pack vào `defaults/`).
- **H2 (Chống Prompt Injection & Secret Redaction kiểu `P3`):** Lớp phát hiện prompt injection bằng regex thuần + `input_redaction_mismatch` (`prompt-injection-prevention.md`) và lọc secret trong log/report/ccr có thể cài đặt bằng Python stdlib (`< 2 ms`, `0` gọi API ngoài) ở `scripts/` + `hooks/` (tái dùng mã `READONLY`/`BLOCKED`), còn phần gửi nội dung ra model classifier bên ngoài (OpenRouter) nên loại bỏ hoặc giữ `opt-in` tắt mặc định.
- **H3 (Watchdog chống dừng sai & Skill Eval/Contract):** Có thể rút gọn cơ chế xác minh cây task dừng bất thường (`TASK-WATCHDOG.md`) thành bộ kiểm nhẹ trong `stop_gate.py` / `tdq_team.py` và bổ sung regression test inputs/snapshot vào `tdq_skill_eval.py`, nhưng toàn bộ phần daemon nền chạy lịch và DB revision của Paperclip vi phạm ràng buộc `2a` nên phải loại.
- **H4 (Cập nhật web sau `2026-11-17` & Phương án gom Request Build):** Kiểm tra lịch sử/release web mới nhất giúp lọc thêm pattern an toàn nếu có; toàn bộ các hạng mục đạt chuẩn `2a` có thể tách sạch thành tối đa `1–2` request `feature` kế tiếp (`WBS` rõ từng file `scripts/`, `hooks/`, `tests/`, không đụng file nóng).

### Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| `analyze` (B0 + khảo sát nông + phỏng vấn 1 vòng) | CÓ | Khung bất biến — đã chốt đủ `1a 2a 3a 4a` |
| `spec` (Đặc tả điều tra `investigate`, miễn Archify preview) | CÓ | Khung bất biến — chốt 4 giả thuyết `H1`–`H4`, đầu ra và `Q1`–`Q5`; miễn preview trước duyệt theo `investigate-mode.md:13` |
| `plan` (Kế hoạch 4 shard điều tra + web research) | CÓ | Khung bất biến — tách rõ shard đọc-chỉ `S1`–`S4` + tìm kiếm web có kiểm soát |
| `implement` (Khảo sát sâu 2 kho + web sau 2026-11-17 + viết báo cáo/đề xuất mở request build) | CÓ | Khung bất biến — đối chiếu mã nguồn thật, cập nhật web, hợp nhất `evidence.jsonl` và đề xuất phạm vi request tích hợp |
| `qc` (`QC-I1..I4` mức `full`) | CÓ | Theo lựa chọn `4a` (`muc_qc=full`) — kiểm grounding `100%` `[EV]`/`path:line`, đối chiếu L2, phản biện giả thuyết và `0` sửa code |
| `qc` (`tdq-qc-tester` độc lập `ultra`) | BỎ | User chọn `full` (`4a`), không chọn `ultra` (`4c`) |
| `report` (Chốt MD + dựng Archify HTML + xác minh & hỏi commit) | CÓ | Khung bất biến — xuất cặp báo cáo 2 tầng và hỏi commit/merge |

### Ghi chú pha phân tích

- Bước nghiên cứu web (`3a`) đưa vào kế hoạch triển khai ở pha `implement` theo lựa chọn của user để tránh kéo dữ liệu web thô vào pha trước duyệt.

## Hỏi đáp

### Vòng 1 (đã chốt)

1. **Phạm vi nghiên cứu lần này?** → `1a`: Gom hai mảng gọn & thực tế cao — nâng cấp hạ tầng Domain Pack + `mcp_policy` ngoài (Pha A–C) cùng lớp bảo mật/kiểm định còn thiếu từ Paperclip (chống prompt injection local, che secret trong log, watchdog chống stop giả, skill eval/contract).
2. **Tiêu chí giới hạn kỹ thuật cho request tích hợp sau này?** → `2a`: Giữ nguyên `schema_version=6`, 23 mã cổng AGY, thuần Python stdlib / Rust `tdq-dispatch`, không thêm DB ngoài và không vỡ 5049 test hiện tại.
3. **Research web ngoài hai kho trên máy?** → `3a`: Có — kiểm tra cập nhật mới nhất của `paperclipai/paperclip` sau `2026-11-17` và chuẩn MCP/Antigravity hiện hành.
4. **Mức QC cho request hiện tại?** → `4a`: `full`.
