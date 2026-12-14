# SPEC — Kiểm toán Chiều Sâu 7 Pha & Điều tra Treo Tác vụ / Swarm (`v2.7.0`)

Ngày: 2026-12-14 · Bản: 1.1 · Brief: ../brief/2026-12-14-1430-deep-phase-hang-audit.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Domain: deep-research · Secondary lenses: cto, code-build, security · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Đợt kiểm toán chiều sâu này đi thẳng vào nội tại từng pha từ phân tích tới báo cáo. Đồng thời nhóm sẽ giải phẫu toàn bộ nguyên nhân khiến lệnh hoặc Swarm bị treo im lặng bằng bằng chứng mã nguồn và mô phỏng an toàn. Kết quả tổng hợp vào một báo cáo đầy đủ kèm quy chuẩn chống treo để bàn giải pháp tổng ở lượt sau.

## 1. Mục tiêu & phạm vi
- Mục tiêu: Đánh giá sâu từng pha riêng lẻ (`Analysis`, `Interview`, `Spec`, `Plan`, `Implement`, `QC`, `Report`), lập hồ sơ nguyên nhân gốc và bộ quy chuẩn chống treo có căn cứ cho mọi lệnh/tác vụ/Swarm trên `v2.7.0`, rồi xuất một bản Full Master Report hợp nhất kèm sơ đồ tương tác.
- Trong phạm vi: Kiểm toán đọc-chỉ mã nguồn Rust/Python/skills/rules (`dev@fef3b905`), khai phá nhật ký vụ treo `85` phút (`task-160` / `audit-exec-phases` & `236` dòng `timing.jsonl`), chạy bộ probe tái hiện hang an toàn (`timeout 2–5s`), tra cứu chuẩn SOTA từng pha và chuẩn chống treo/giám sát, tích hợp nền từ đợt kiểm toán trước (`mem-d1a7afe6`).
- NGOÀI phạm vi: Giữ `0` chỉnh sửa mã nguồn sản phẩm ngoài `docs/tdq/`; không dựng hay thi công giải pháp sửa code chi tiết (chỉ đặt nền quy chuẩn và báo cáo đầy đủ cho phiên *"đề xuất tổng"* ở lượt sau); không bật Swarm mới và không chạy probe gây treo thật quá `5s`.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Chuẩn SOTA 2025–2026 riêng cho 7 pha + chuẩn công nghiệp về Timeouts, Process Trees, Agent Watchdogs, Leases & Swarm Liveness |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần (`1a 2a 3 đúng ...`) |
| PRE-SPEC-UX-AUDIT | CÓ | PASS (v1.1: đã tích hợp đủ 6 góp ý phản biện ở §1, §1c, §3b, §3c, §6) |
| QC độc lập (agent) | CÓ | Kiểm định độc lập `tdq-qc-tester` + `tdq-reviewer` (`QC-RES` + `QC-I1..I4`) mức `ultra` |

## 1c. Hoàn chỉnh MVP
Archetype: non-code: deep-research-audit
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Phẫu thuật chiều sâu `Analysis` & `Interview` | INCLUDED | KHI mổ xẻ riêng `Analysis` và `Interview`, HỆ THỐNG PHẢI chỉ ra đủ lỗi nội tại (phân loại `L0/L1/L2/L3`, tải ngữ cảnh, đồng bộ `secondary_lenses`, đếm lượt `analyze_chat_turns`, bẫy `PRE-MORTEM`, chất lượng đề xuất) cùng chuẩn SOTA áp dụng kèm `file:line` thật | Example-GWT | §2#1 |
| M2 | Phẫu thuật chiều sâu `Spec` & `Plan` | INCLUDED | KHI kiểm toán riêng `Spec` và `Plan`, HỆ THỐNG PHẢI bóc tách đủ kẽ hở kỹ thuật (`R14..R21`, Zone 1/2, `check-all` vs `approve plan`, `phase=mode`, `team assign`, `spec-ledger` trên `investigate`, `Archify BA`) và chuẩn SOTA từng pha kèm `file:line` | Example-GWT | §2#1 |
| M3 | Phẫu thuật chiều sâu `Implement`, `QC` & `Report` | INCLUDED | KHI kiểm toán riêng `Implement`, `QC` và `Report`, HỆ THỐNG PHẢI chỉ ra đủ điểm mù mới (`PreToolUse`, `Stop`, `vung-cham`, `tdq verify`, `QC` prompt-only, `finish` side-effect, `timing`, `tdq_memory` harvest, `archify` stale) và chuẩn SOTA từng pha | Example-GWT | §2#2 |
| M4 | Giải phẫu cơ chế Treo Tác vụ Lẻ (`Subprocess/Hook/Daemon`) & Ranh giới An toàn DoS | INCLUDED | NƠI nào phát sinh thực thi lệnh hoặc chờ I/O (`main.rs` hook argv fallback đọc stdin vô hạn, `passthrough.rs`, `verify_cmd.rs`, `tdq_test.py`, `tdq_test_process.py`, `tdq_lease.py`, `tdq_doc_server.py`, `lock.rs`, `run_command` background task thiếu `NotificationTimeoutSeconds`, daemon chết sau restart gây `502`), HỆ THỐNG PHẢI kiểm kê đủ `100%` điểm không có timeout/stdin guard/DoS lock contention và gắn nhãn rạch ròi `[TDQ]` vs `[Host]` kèm `file:line` | Example-GWT | §2#3 |
| M5 | Giải phẫu Treo Đa Luồng (`Swarm Stall` & Vụ `task-160` 85 phút) | INCLUDED | KHI tái dựng chuỗi sự kiện vụ `audit-exec-phases` (`task-160` treo 85 phút, Coordinator ngủ `swarm_wait` 78 phút), HỆ THỐNG PHẢI gắn nhãn `[TDQ]` vs `[Host]`, chứng minh cơ chế mù giữa background task với bảng tin, tác động lệnh cấm `swarm_monitor` (`swarm-orchestration.md:125`) và tính thụ động của `lease_ttl_sec = 300`; NẾU LỖI log `task-160` khuyết trường thời gian, PHẢI đối chiếu khớp `transcript.jsonl` và gắn `[Inferred]` cho phần ngoại suy | Example-GWT | §2#3 |
| M6 | Bộ Probe Tái hiện Hang Cô lập An toàn (`2–5s`) & Khai phá `236` dòng `timing` | INCLUDED | KHI chạy `hang_probes.py` trên `dev@fef3b905` với giới hạn cứng `2–5s` (`try/finally` kill process group & dọn `/tmp`), HỆ THỐNG PHẢI tái hiện các kiểu treo điển hình (gồm `tdq-dispatch lint` mở stdin) và thống kê các phiên `Unattributed` dài nhất trên `236` dòng `timing.jsonl`; NẾU LỖI probe quá hạn `5s` hoặc còn PID mồ côi (`pgid > 0`), PHẢI thu hồi ngay và đánh dấu probe thất bại an toàn | Metric | §2#4 |
| M7 | Chuẩn SOTA 2025–2026 & Bộ Quy chuẩn Chống Treo cho Mọi Lệnh | INCLUDED | LUÔN bảo đảm mỗi pha (`Analysis..Report`) và mỗi lớp chống treo + ranh giới an toàn (`Stdin/EOF`, `Tiered Timeout + Grace`, `Process Group Kill` không DoS PID/lock, `Heartbeat/Liveness`, `Swarm Watchdog`, `Daemon Restart Recovery`) HỆ THỐNG PHẢI có `>= 2` nguồn Tier-1/2 độc lập (`sources.jsonl`, `0` Tier-3, `0` dead link) kèm Bảng Mâu thuẫn giữ `K-1..K-5`; NẾU LỖI URL trả `http_status != 200` hoặc thiếu nguồn độc lập, PHẢI thay thế nguồn Tier-1/2 hoặc hạ `[Disputed]` | Example-GWT | §2#5 |
| M8 | Full Master Report Hợp nhất & Archify Drilldown HTML (`2A`) | INCLUDED | KHI xuất báo cáo cuối cùng, HỆ THỐNG PHẢI hợp nhất nền `mem-d1a7afe6` (`[KẾ THỪA]`) với `>= 70%` dung lượng phân tích mới (`[MỚI]`: đào sâu 7 pha + RCA Treo + Quy chuẩn Chống Treo + Bảng SOTA & phân nhóm cho lượt *"đề xuất tổng"* sau), đạt `tdq lint` exit `0`, `archify verify` `current`, Tailscale HTTP `200` | Metric | §2#6, §2#7 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Shard phẫu thuật Pha `Analysis`, `Interview`, `Spec`, `Plan` | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-1-phases-early.md` & `shard-1.ev.jsonl` | Đủ `4` pha riêng + `>= 10` `EV-P1-*` `file:line` |
| 2 | Shard phẫu thuật Pha `Implement`, `QC`, `Report` | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-2-phases-late.md` & `shard-2.ev.jsonl` | Đủ `3` pha riêng + `>= 10` `EV-P2-*` `file:line` |
| 3 | Shard giải phẫu Treo Lệnh, Hook Stdin, Daemon & Swarm Stall | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/shards/shard-3-hang-swarm.md` & `shard-3.ev.jsonl` | Phủ đủ vụ 85 phút + inventory subprocess/timeout + `>= 10` `EV-H-*` |
| 4 | Bộ script & kết quả probe tái hiện hang an toàn (`2–5s`) + `timing` outliers | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/probes/{hang_probes.py,probe_results.json}` | Chạy `< 25s` tổng, `0` tiến trình treo, `0` rác `/tmp` |
| 5 | Sổ nguồn & Tổng hợp Nghiên cứu Chuẩn SOTA + Quy chuẩn Chống Treo | `docs/tdq/artifacts/2026-12-14-1430-deep-phase-hang-audit/{evidence.jsonl,sources.jsonl}` & `docs/tdq/research/2026-12-14-1430-deep-phase-hang-audit.md` | `>= 2` nguồn Tier-1/2/claim (`0` dead link), Bảng Mâu thuẫn, `tdq lint` exit `0` |
| 6 | Biên bản kiểm định độc lập & Red-Team mức `ultra` | `docs/tdq/qc/2026-12-14-1430-deep-phase-hang-audit.md` | `QC-RES` + `QC-I1..I4` `PASS` (`0 HIGH`, `0 MEDIUM`) |
| 7 | Full Master Report Hợp nhất & Archify Drilldown HTML | `docs/tdq/reports/2026-12-14-1430-deep-phase-hang-audit.{md,html,manifest.json}` | `tdq lint` exit `0`, `archify verify` `current`, Tailscale HTTP `200` |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    S1["Mổ sâu Analysis -> Plan"] --> Merge["Hợp nhất Chứng cứ & Nền v1"]
    S2["Mổ sâu Implement -> Report"] --> Merge
    S3["Giải phẫu Treo Lệnh & Swarm"] --> Probe["Probe An toàn 2-5s"]
    Probe --> Merge
    Web["Chuẩn SOTA & Chống Treo"] --> Merge
    Merge --> QC["Kiểm định Ultra & Red-Team"] --> FullRep["Full Master Report + HTML"]
```

Quy trình đi từ kiểm toán chiều sâu song song theo hai nhánh lớn rồi hội tụ thành một báo cáo chuẩn duy nhất:

| Khía cạnh | Trước | Sau |
|---|---|---|
| Phẫu thuật từng pha | Gom nhóm cụm pha chung, chưa tách kịch bản hỏng ngầm từng pha | Đánh giá sâu độc lập từng pha trong bảy pha kèm chuẩn SOTA riêng |
| Xử lý sự cố treo im lặng | Bị treo 85 phút không hay biết khi lệnh chờ dữ liệu hoặc Swarm ngủ quên | Giải phẫu đủ nguyên nhân treo và chuẩn hóa quy tắc phòng chống cho mọi lệnh |

## 3. Cách tiếp cận & lý do
- **Delta:** `NEW tdq-deep-phase-and-anti-hang-audit`
- **Drivers:** Người dùng đã xem báo cáo 7 pha nền nhưng yêu cầu đi sâu hơn vào nội tại **từng pha riêng lẻ** (`Analysis..Report`), đặc biệt giải mã tận gốc hiện tượng **tác vụ/Swarm bị treo lâu mà agent không hề biết** (như vụ `task-160` 85 phút / `swarm_wait` 78 phút vừa xảy ra) và định chuẩn chống treo cho gần như mọi lệnh trước khi bàn *"đề xuất tổng"* ở lượt sau.
- **Options & Outcome (MADR-lite):** Chọn chia **3 nhánh nghiên cứu đọc-chỉ song song qua subagent (`shard-1` Pha 0–3, `shard-2` Pha 4–6, `shard-3` Anti-Hang + Swarm + Probes) + tra cứu chuẩn SOTA** rồi hợp nhất với nền `mem-d1a7afe6` vào `docs/tdq/research/` và Full Master Report; loại phương án chạy tuần tự một luồng (dễ nghẽn ngữ cảnh khi đọc 4 tầng Rust/Python/transcripts cùng lúc) và loại phương án mở Swarm mới (không có chỉ định `/swarm` của người dùng ở lượt này).
- **Consequences:** Bảo toàn `0` thay đổi mã nguồn sản phẩm (`investigate`), tránh xung đột với quy chuẩn chọn Model của Swarm, và chuẩn hóa rạch ròi đầu vào cho phiên thiết kế giải pháp tổng ở lượt tiếp theo.

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; ưu tiên MCP-First.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `research` (`invoke_subagent`) | host | DÙNG | Chạy 3 shard đọc-chỉ song song mổ sâu Pha `Analysis..Report` và Hang/Swarm |
| `tdq-workflow-agy_tavily-primary` + `search_web` | MCP / host | DÙNG | Nghiên cứu chuẩn SOTA từng pha và chuẩn công nghiệp Timeout/Watchdog/Liveness |
| `tdq-workflow-agy_lsp` | MCP | DÙNG | Truy vết lời gọi subprocess, stdin, lock, hook và state transitions |
| `tdq-qc-tester` + `tdq-reviewer` | agents | DÙNG | Kiểm định `PRE-SPEC-UX-AUDIT`, `QC-RES`, `QC-I1..I4` và Red-Team mức `ultra` |
| `swarm_monitor` | builtin | NỀN | đối tượng đọc tĩnh để kiểm toán cơ chế stall monitor trong Pha `Implement` / Swarm |
| Khác (4: `swarm`, `chrome-devtools`, `automation`, `run-workflow`) | builtin/plugin | KHÔNG | khác lĩnh vực hoặc không có yêu cầu mở Swarm mới từ người dùng |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước:**
  1. Thu thập và kiểm chứng chéo tại 3 shard đọc-chỉ (không chạm mã nguồn sản phẩm) toàn bộ 7 pha độc lập + bản đồ subprocess/stdin/timeout/watchdog/Swarm (`main.rs`, `passthrough.rs`, `verify_cmd.rs`, `state_cmd.rs`, `finish_cmd.rs`, `pre_tool_use.rs`, `stop_streak.rs`, `lock.rs`, `timing_cmd.rs`, `tdq_test.py`, `tdq_test_process.py`, `tdq_lease.py`, `tdq_doc_server.py`, `swarm-orchestration.md`, `swarm_monitor/SKILL.md`, log `task-160`).
  2. Chạy `hang_probes.py` với lớp bảo vệ bắt buộc (`subprocess.run(..., timeout=3.0)`, `start_new_session=True`, `os.killpg` trong `finally`, kiểm tra `pgid == 0` sau thu hồi, `stdin=PIPE` giữ mở chỉ trong `2.5s` để đo chính xác hành vi treo của `tdq-dispatch lint` và các mẫu treo tương tự).
  3. Tra cứu SOTA Tier-1 (ISO/NIST/OWASP/OTel/POSIX/Anthropic/GitHub/Kiro/OpenSpec/PEP) & Tier-2 (peer-reviewed / official cloud architecture docs cho timeouts/watchdogs/distributed heartbeats), xác thực HTTP `200`, gắn tag `[Verified/Inferred/Disputed]` và lập Bảng Mâu thuẫn giữ `AGENTS <= 2,500 B` & `K-1..K-5`.
  4. Kiểm định độc lập `ultra` (`tdq-qc-tester` + `tdq-reviewer`), sau đó hợp nhất nền `2026-12-14-1203-audit-tdq-phases` với kết quả đợt 2 thành Full Master Report (`reports/*.md` + Archify HTML HTTP `200`).
- **Hợp đồng:** Mọi probe trong `hang_probes.py` có trần thời gian cứng `<= 5s` mỗi probe và tổng thời gian `< 25s`; mọi bằng chứng gắn `file:line` trên `dev@fef3b905`. · **Ca góc hiểm:** Phân biệt rõ lệnh chạy hợp lệ kéo dài (`cargo test`, `pytest`, LLM turn) với **idle stall** (`0` output + blocking stdin + orphaned child PID) trong quy chuẩn chống treo để không gây ngắt nhầm.

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| Probe tái hiện treo vượt `3s` | `TimeoutExpired` | Ghi nhận bằng chứng `HUNG_CONFIRMED` | `os.killpg(..., SIGKILL)` ngay trong `finally`, `0` tiến trình mồ côi |
| Đọc log transcript lớn (`> 500 KB`) | Giới hạn đọc lát cắt | Trích đúng step `hang` / `tail` | Dùng `StartLine/EndLine` hoặc script lọc `-B`, không làm tràn ngữ cảnh |
| Chuẩn chống treo phá `K-2`/`K-4` | Vượt trần `AGENTS <= 2,500 B` hay `hooks.json 3/5` | Xung đột Hiến chương | Đưa vào Bảng Mâu thuẫn kèm giải pháp tách tầng runner / config |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Đợt kiểm toán thứ hai giống việc tháo từng bánh răng hộp số ra soi dưới kính lúp và lắp cảm biến đo nhịp tim: nếu một bánh răng đứng khựng không quay mà bảng điều khiển không báo đèn đỏ, cả dây chuyền phía sau sẽ ngủ quên hàng giờ.
- **Thuật ngữ:** Treo im lặng (*silent hang*): trạng thái một lệnh hoặc tiến trình phụ ngừng tiến triển (chờ nhập liệu, chờ khóa hoặc rớt kết nối) nhưng không tự thoát lỗi, khiến agent vẫn tưởng tác vụ đang chạy bình thường.

## 4. Yêu cầu bắt buộc
- Thuần điều tra chỉ đọc (`Work kind: investigate`): giữ `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, `0` tiến trình nền sót lại sau probe.
- Bộ Quy chuẩn Chống Treo đề xuất phải bao phủ ít nhất 5 lớp: (1) Non-TTY / Stdin EOF / CLI argv failsafe, (2) Subprocess tiered timeouts + process-group cleanup, (3) Active progress vs idle stall detection (heartbeat / stdout idle timeout), (4) Host / Background Daemon restart recovery, (5) Swarm / Multi-agent liveness watchdog (`swarm_monitor` / cron / `[done]` ack / stale worker timeout).
- Không lập kế hoạch sửa code chi tiết cho từng patch trong báo cáo này (chỉ chuẩn hóa issue, quy chuẩn và nhóm hạng mục để lượt sau thảo luận *"đề xuất tổng"*).

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md`:
- Giữ nguyên `K-1..K-5` (`schema_version = 6`, `hooks.json` 3/5, `PreToolUse <= 15 ms`, `AGENTS <= 2,500 B`, Zone 1 tự nhiên tách biệt Zone 2).
- Không lặp thô báo cáo trước: tóm lược nền cũ gọn và tập trung `>= 70%` dung lượng phân tích mới cho chiều sâu từng pha + chống treo.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Probe mô phỏng treo bị treo thật hoặc sót tiến trình con | Tốn thời gian hoặc rò PID nền | Bắt buộc `start_new_session=True`, `timeout=3.0` và `os.killpg` trong `finally` |
| Trùng lặp nội dung với báo cáo `1203` trước đó | Báo cáo dài nhưng thiếu giá trị mới | Dùng cấu trúc "Nền đã xác thực + Đào sâu mới mỗi pha + Chuyên đề Chống treo" |
| Quy chuẩn timeout cứng cắt nhầm `cargo build` / `pytest` chạy thật | Tăng tỷ lệ fail giả | Áp chuẩn **Idle-output timeout + Hard ceiling + Progress heartbeat** |
| Nhầm giới hạn của Antigravity Host với code TDQ | Đề xuất sửa sai tầng | Tách rạch ròi bảng **Tầng TDQ (`hooks`/`CLI`/`skills`)** vs **Tầng Host (`run_command`/`Swarm`/`Daemon`)** |

## 6. QC & Definition of Done
Miễn ngưỡng số `Đo trước` / `Dự phòng` cho kiểm toán nghiên cứu (`Work kind: investigate`); kiểm chuẩn theo `QC-I1..I4` + `QC-RES`:

| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Độ phủ 7 pha riêng lẻ (`Analysis..Report`) | Cả 7 pha (`Analysis`, `Interview`, `Spec`, `Plan`, `Implement`, `QC`, `Report`) đều có phân tích sâu độc lập với `>= 3` bằng chứng `[MỚI]` có `file:line` mỗi pha (`>= 21` mới tổng cộng) trên `fef3b905` | `INV (v2.7.0)` | Bổ sung bằng chứng cho pha còn `< 3` mục mới trước khi hợp nhất |
| Q2 | Giải phẫu Treo Lệnh & Swarm + Probe `2–5s` | Tái dựng đầy đủ vụ `task-160` 85 phút tách nhãn `[TDQ]` vs `[Host]`; kiểm kê đủ điểm thiếu timeout/stdin trên `236` dòng `timing.jsonl`; `hang_probes.py` chạy `< 25s` tái hiện thành công với `0` PID/`pgid` mồ côi | `INV (task-160 85m)` | Sửa probe và chạy kiểm tra tiến trình sạch |
| Q3 | Quy chuẩn Chống Treo & SOTA (`QC-RES`) | Đủ `>= 1` chuẩn/pha và `>= 5` lớp quy chuẩn chống treo (kèm ranh giới DoS); `>= 2` nguồn Tier-1/2/claim (`0` Tier-3, `0` dead link), Bảng Mâu thuẫn, `100%` tag `[Verified/Inferred/Disputed]` | `INV (SOTA)` | Bổ sung nguồn Tier-1/2 hoặc hạ nhãn `[Disputed]` |
| Q4 | Ranh giới chỉ đọc (`QC-I3`) | `git status` & `git diff` sạch `0` thay đổi ngoài `docs/tdq/`, `0 .pyc`, sạch `/tmp`, `0` PID mồ côi | `INV (read-only)` | Dọn sạch ngay nếu phát hiện rác |
| Q5 | QC độc lập & Red-Team (`ultra`, `QC-I4`) | `tdq-qc-tester` & `tdq-reviewer` xác thực `0 HIGH`, `0 MEDIUM` | `INV (ultra)` | Chạy vòng fix QC tối đa 3 vòng |
| Q6 | Full Master Report & Archify HTML (`2A`) | Gắn nhãn `[KẾ THỪA]` / `[MỚI]` rõ ràng, tỷ lệ phần phân tích mới đạt `>= 70%` số dòng phân tích trong `research/*.md` & `reports/*.md`; `tdq lint` exit `0`, `archify verify` `current`, Tailscale HTTP `200` | `INV (Tailscale)` | Sửa cấu trúc Zone 1/2, bổ sung chiều sâu hoặc render lại |

DoD: Toàn bộ `Q1..Q6` đạt `PASS`, biên bản QC `ultra` ký duyệt và trình bày Full Master Report + Archify HTML HTTP `200` chờ phản hồi của người dùng cho bước thảo luận đề xuất tổng.

## 7. Câu hỏi còn mở
(RỖNG — còn câu hỏi thì quay lại `analyze`.)
