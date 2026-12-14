# BRIEF — Kiểm toán Chiều Sâu 7 Pha & Điều tra Treo Tác vụ / Swarm (`v2.7.0`)

Ngày: 2026-12-14 · Mã yêu cầu: `2026-12-14-1430-deep-phase-hang-audit` · Lane: `full` · Work kind: `investigate` · Domain: `deep-research` (+ `cto`, `code-build`, `security`) · Persona: Principal Systems & Reliability Research Lead · Chế độ: Đọc-chỉ (`invoke_subagent` song song khi triển khai)
Soul: chất lượng > runtime > context cost · luật gốc: `skills/tdq-deep/references/soul.md`

## Nguyên văn
- Lượt yêu cầu 1: `"okay note lại vào project và phân tích thêm từng pha như analysis, interview, spec, plan, implement, QC, report xem đi sâu vào phân tích từng cái thì có isssue gì tìm ra không và có chuẩn gì có thể áp vào không? và chec luôn việc chạy task đôi lúc bị treo rất lâu nhưng agent vẫn không biết, check swarm những cái đó và tạo ra một report full cho tôi đi"`
- Lượt trả lời phỏng vấn Vòng 1: `"1a 2a 3 đúng tôi muốn handle để gần như mọi lệnh sẽ không bị treo vô nghĩa như vậy (có quy chuẩn áp dụng rõ ràng) phân tích và report cho tôi đi, rồi turn sau chúng ta sẽ tìm đề xuất tổng"`

## Hiểu & kiến thức
- **Kế thừa từ nền `2026-12-14-1203-audit-tdq-phases` (đã ghi nhớ `mem-d1a7afe6` vào `project-memory.json`):** Đã xác thực `49` bằng chứng tổng thể (`dev@fef3b905`), `n=20` benchmark (`Rust < 4 ms`, `8/29` nhóm fallback Python `33–94 ms`), `235` `timing.jsonl`, `219` `docs/tdq/qc/*.md` (`68.04%` clean vòng 1) và `31` nguồn SOTA (`sources.jsonl`).
- **Phát hiện mồi (`analyze:recon`) cho trục Treo Tác vụ & Swarm Stall:**
  1. Truy vết trực tiếp `audit-exec-phases` (`993937c9`, step `158`–`162` + `task-160.log`) xác nhận nguyên nhân vụ treo `~85` phút: gọi trực tiếp `./tdq-dispatch-darwin-arm64 lint <file>` (thiếu tiền tố `tdq` hoặc `cli`) khiến `main.rs:90-94` hiểu nhầm `"lint"` là tên event hook và gọi `io::stdin().read_to_string()` chờ EOF vô thời hạn trên tiến trình nền; Worker rời lượt chờ reactive wakeup trên `task-160`, Board thấy Worker ở trạng thái `waiting`, còn Coordinator ngủ trên `swarm_wait` `78` phút (`12:42 -> 14:00`) vì `swarm-orchestration.md:125` cấm đọc `swarm_monitor` và không có cron/watchdog/lease cảnh báo chủ động.
  2. Rà soát nhanh cho thấy nhiều điểm chạy lệnh/kiểm tra (`verify_cmd.rs`, `tdq_test.py`, `passthrough.rs`, `run_command` không bắt `NotificationTimeoutSeconds`, `lease_ttl_sec = 300` thụ động) chưa có quy chuẩn chống treo đồng bộ (`timeouts`, `stdin EOF/TTY`, `wait_for`, `heartbeat`, `swarm_monitor`).
- **Khoảng trống cần đào sâu cho từng pha riêng lẻ (`Analysis → Interview → Spec → Plan → Implement → QC → Report`):** Khác với đợt 1 gộp cụm pha (`0-2`, `3-4`, `5-6`), đợt 2 mổ xẻ riêng từng pha về luồng dữ liệu nội bộ, kịch bản hỏng im lặng, ma sát tương tác và bộ chuẩn áp dụng chuyên sâu làm nền cho "Report Full" trước khi bước sang đề xuất tổng hợp giải pháp ở lượt sau.

### Năng lực dùng được (`B0`)
| Công cụ / Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do |
|---|---|---|---|
| `tdq-workflow-agy_tavily-primary` + `search_web` | MCP / host | DÙNG | Tra cứu chuẩn quốc tế SOTA 2025–2026 về Timeout/Watchdog/Sandbox/Hang Detection và chuẩn riêng cho 7 pha |
| `tdq-workflow-agy_lsp` (`find_references`, `get_diagnostics`) | MCP | DÙNG | Truy vết mọi lời gọi subprocess, stdin, lock, lease, hook và vòng đời từng pha trong Rust/Python |
| `tdq-qc-tester` + `tdq-reviewer` | agents | DÙNG | Kiểm định độc lập `QC-RES` + `QC-I1..I4` và Red-Team phản biện toàn bộ Full Report |
| `swarm`, `swarm_monitor` | host / builtin | KHÔNG | Không bật Swarm (user không gọi `/swarm` ở lượt này); đọc `swarm_monitor` như đối tượng kiểm toán tĩnh |
| `chrome-devtools`, `debug-optimize-lcp`, `automation`, `run-workflow` | plugin / builtin | KHÔNG | Khác lĩnh vực điều tra mã nguồn & tài liệu đọc-chỉ |

### Phạm vi đã chốt (`B3`)
- **Bucket 1 — Core Ask (`1A` + `2A` + Chống treo toàn diện):**
  1. **Phẫu thuật sâu 7 pha riêng biệt (`Analysis`, `Interview`, `Spec`, `Plan`, `Implement`, `QC`, `Report`):** Với mỗi pha, chỉ rõ luồng nội bộ, mọi lỗi ngầm/UX/parity/edge-case chưa nêu hoặc cần đào sâu thêm (dẫn `file:line`), cộng chuẩn SOTA cụ thể cho chính pha đó.
  2. **Kiểm toán toàn diện Cơ chế Treo Tác vụ & Swarm Stall:** Dựng bản đồ phân loại mọi kiểu treo (`stdin` block của Rust `tdq-dispatch`, subprocess treo không timeout ở `verify_cmd`/`tdq_test`/`passthrough`/shell hooks, background daemon bị server restart ngắt gây HTTP `502`, worker Swarm treo trong background task khiến `swarm_wait` ngủ quên, `lease_enabled` & `timing` mù thời gian treo), chạy mô phỏng tái hiện an toàn có chặn `2–5s` trên cô lập, và định nghĩa **Bộ Quy chuẩn Chống Treo & Giám sát (`Anti-Hang Normative Standards`)** cho mọi lớp (stdin, subprocess timeouts, dead-man/cron, Swarm watchdog, failure signals).
  3. **Báo cáo Toàn diện (`Full Master Report` + Archify HTML `2A`):** Hợp nhất nền tảng kết quả `2026-12-14-1203-audit-tdq-phases` với toàn bộ phát hiện đào sâu 7 pha + RCA Treo Tác vụ/Swarm + Chuẩn SOTA & Quy chuẩn Chống Treo + Lộ trình phân loại sẵn sàng cho lượt thảo luận *"đề xuất tổng"* tiếp theo.
- **Bucket 2 — MVP+ Recommended:** Kết xuất Interactive Archify Drilldown HTML (`--evidence-kind working-tree`) kiểm HTTP `200` trên Tailscale Serve kèm sổ bằng chứng hợp nhất không trùng lặp.
- **Bucket 3 — Ngoài phạm vi (`Mặt LOẠI`, theo `3 đúng` + câu cuối của user):**
  - Thuần điều tra chỉ đọc (`0` sửa mã nguồn trong `hooks/`, `scripts/`, `plugins/`, `skills/`, `agents/`, `tests/`).
  - Chưa lập kế hoạch sửa code cụ thể cho từng patch ("rồi turn sau chúng ta sẽ tìm đề xuất tổng"); các kịch bản thử nghiệm treo phải bị chặn tối đa `2–5` giây và tự dọn sạch.

## Hỏi đáp
- **Q1 (`1A` — Chiều sâu 7 pha riêng + toàn bộ luồng treo & Swarm):** User chốt **`1A`** → mổ sâu từng pha độc lập (`Analysis`, `Interview`, `Spec`, `Plan`, `Implement`, `QC`, `Report`) + giải phẫu mọi nguyên nhân treo tác vụ/lệnh không cảnh báo và Swarm stall, định hình quy chuẩn xử lý triệt để gần như mọi lệnh.
- **Q2 (`2A` — Một bộ Full Master Report hợp nhất):** User chốt **`2A`** → hợp nhất nền kiểm toán `v2.7.0` đã có + phần đào sâu 7 pha riêng + RCA & Quy chuẩn Chống treo + SOTA vào một Master Report và một Archify HTML duy nhất.
- **Q3 (`3 đúng` — Chỉ đọc & tái hiện an toàn giới hạn `2–5s`):** User chốt **`3 đúng`** → giữ `0` thay đổi ngoài `docs/tdq/`, khai thác dữ liệu nhật ký ca treo `85` phút + `timing.jsonl` và chỉ chạy probe giới hạn `2–5s` (`try/finally` dọn sạch), dừng ở báo cáo đầy đủ để turn sau bàn đề xuất tổng.

### Giả định & Bẫy
- **Bẫy 1 — Tái lặp nguyên văn báo cáo sáng nay thay vì đào sâu:** Phần hợp nhất kế thừa từ `1203` phải cô đọng thành nền chuẩn, còn trọng tâm mới phải đi sâu vào cơ chế nội tại từng pha (`Analysis -> Report`) và toàn bộ chuỗi treo lệnh/Swarm với `file:line` & đo đạc mới.
- **Bẫy 2 — Thử nghiệm lỗi treo gây treo thật tiến trình kiểm toán:** Mọi lệnh kiểm chứng lỗi treo (như gọi `tdq-dispatch lint` thiếu `tdq`, pipe stdin mở, subprocess ngủ) bắt buộc bọc `timeout=2..5s` trong Python/Rust và đóng stdin hoặc kill process group trong `finally`.
- **Bẫy 3 — Đề xuất quy chuẩn chống treo "bẻ gãy" lệnh chạy dài hợp lệ (như `cargo build`, `tdq test tron-bo`):** Quy chuẩn chống treo phải phân biệt **idle stall (`0` output / awaiting stdin)** với **legitimate progress** (heartbeat / output stream / tiered timeout + grace) thay vì đặt timeout cứng quá ngắn.
- **Giả định `muc_qc`:** L3 multi-module (`deep-research` + `cto`, `code-build`, `security`) → tự động chốt **`muc_qc = ultra`** (`QC-RES` + `QC-I1..I4` + `PRE-SPEC-UX-AUDIT` + `tdq-qc-tester` & `tdq-reviewer` Red-Team; người dùng có thể đổi khi duyệt Spec).

### Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Chuẩn SOTA 2025–2026 về từng pha riêng biệt + chuẩn công nghiệp cho Timeouts, Process Trees, Agent Loop Watchdogs, Distributed Heartbeats/Leases |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần (`1a 2a 3 đúng ...`) |
| PRE-SPEC-UX-AUDIT | CÓ | Bắt buộc mức `L3`/`ultra` — phản biện phạm vi 7 pha + thử nghiệm hang `2–5s` + chuẩn nguồn trước khi chốt Spec |
| QC độc lập (`ultra`) | CÓ | Kiểm định độc lập `tdq-qc-tester` & `tdq-reviewer` xác thực mọi `file:line`, probe tái hiện `2–5s`, URL sống và ranh giới chỉ đọc |
