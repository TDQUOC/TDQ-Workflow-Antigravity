# SPEC — Kiểm toán Toàn Pha TDQ Workflow v2.7.0 (Chất lượng · Hiệu năng · Chuẩn SOTA)

Ngày: 2026-12-14 · Bản: 1.1 · Brief: ../brief/2026-12-14-1203-audit-tdq-phases.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Domain: deep-research · Secondary lenses: cto, code-build, security · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Quy trình hiện tại đã có chuẩn đặc tả mới và khóa an toàn nhưng vẫn còn ma sát về hiệu năng, tải ngữ cảnh và chênh lệch khi dùng ngoài thực tế. Đợt kiểm toán dùng đội ngũ phân tích song song để rà soát đủ bảy pha cùng ba trục xuyên suốt bằng số đo thật. Kết quả là báo cáo chẩn đoán chi tiết kèm lộ trình cải tiến giúp hệ thống chạy nhanh và ổn định hơn.

## 1. Mục tiêu & phạm vi
- Mục tiêu: Xác định toàn bộ vấn đề ảnh hưởng tới chất lượng và hiệu năng trên 7 pha vòng đời của bản phát hành `v2.7.0`, đo đạc thực chứng trên dữ liệu thật và đề xuất bộ chuẩn áp dụng kèm lộ trình `P0 / P1 / P2`.
- Trong phạm vi: Toàn bộ 7 pha (`Phase 0` → `Phase 6`), 3 trục xuyên pha (Runtime/Hooks Rust↔Python, Context/Token Budget, Trải nghiệm cài & chạy trên dự án bên ngoài), khai phá 235 bản ghi thời gian + kho biên bản kiểm định, benchmark cô lập và nghiên cứu chuẩn SOTA 2025–2026.
- NGOÀI phạm vi: Chỉ nghiên cứu và kiểm toán đọc; không sửa mã nguồn sản phẩm, không mở đợt triển khai code khi người dùng chưa chọn hạng mục sau báo cáo.

## 1b. Lộ trình
| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đối chiếu chuẩn quốc tế & SOTA 2025–2026 (`>= 2` nguồn Tier-1/2 độc lập mỗi claim) |
| Interview | CÓ | Đã hoàn tất Vòng 1 bằng bảng Markdown thuần (`1a 2a 3 đúng 4 tự quét hết`) |
| PRE-SPEC-UX-AUDIT | CÓ | PASS (v1.1: đã tích hợp đủ 5 góp ý phản biện ở §1c, §3c, §5, §6) |
| QC độc lập (agent) | CÓ | Kiểm định độc lập `QC-RES` + `QC-I1..I4` và Red-Team phản biện toàn bộ bằng chứng |

## 1c. Hoàn chỉnh MVP
Archetype: non-code: deep-research-audit
| ID | Hạng mục | Trạng thái | Tiêu chí EARS (5 mẫu: Luôn/KHI/KHI ĐANG/NẾU LỖI/NƠI -> PHẢI) | Oracle (Example-GWT/Property/Metric) | Đối chiếu |
|---|---|---|---|---|---|
| M1 | Kiểm toán Pha 0 & Pha 1 (`L0`/Init/Routing/Memory/Analyze/Interview) | INCLUDED | KHI quét Pha 0 và Pha 1 trên `v2.7.0`, HỆ THỐNG PHẢI ghi nhận đầy đủ lỗi định tuyến, tải ngữ cảnh, đồng bộ repo với plugin user-level (`~/.gemini/config/plugins/`), lệch parity Rust↔Python và đếm lượt hỏi đáp kèm `file:line` thật | Example-GWT | §2#1, §2#2 |
| M2 | Kiểm toán Pha 2 & Pha 3 (`Spec`/Archify/`Plan`/Scaffold/`Mode`/`spec-ledger`) | INCLUDED | KHI quét Pha 2 và Pha 3 trên `v2.7.0`, HỆ THỐNG PHẢI đánh giá đủ nút thắt kiểm chuẩn, lệch parity Rust↔Python, độ trễ dựng kế hoạch, chuyển pha `mode` và ma sát cấp sổ cái | Example-GWT | §2#1, §2#2 |
| M3 | Kiểm toán Pha 4 (`Implement`/Hooks Rust `PreToolUse` & `Stop`/`tdq team`/Swarm) | INCLUDED | KHI ĐANG chạy ở Pha 4, HỆ THỐNG PHẢI đo và chỉ ra điểm nghẽn bộ gác (`Chạm:` vs ghi `artifacts/` ở `investigate`), khóa `WRITABLE_VIA_SET`/`nhanh_goc`, `team sweep`, xung đột `Stop` với `swarm_wait`, và tách khối mô-đun lớn | Example-GWT | §2#1, §2#2 |
| M4 | Kiểm toán Pha 5 & Pha 6 (`QC`/`tdq test`/`verify`/`Report`/`spec sync`/`idle`) | INCLUDED | KHI quét Pha 5 và Pha 6 trên `v2.7.0`, HỆ THỐNG PHẢI chứng minh mọi lỗi chạy bộ test trên máy thật (`uv` symlink, thiếu `pytest`), cổng đóng `idle`, `timing` và đồng bộ đặc tả sống | Example-GWT | §2#1, §2#2 |
| M5 | Benchmark thực nghiệm & Khai phá 235 bản ghi lịch sử | INCLUDED | KHI chạy bộ đo cô lập (`n >= 20`, tách rõ cold vs warm, tỷ lệ `DELEGATE_EXIT=20` fallback gồm nhóm `memory` thiếu trong `cli/mod.rs`) và khai phá 235 dòng `timing.jsonl` (tách schema `v1` vs `v2`, active time) + `docs/tdq/qc/`, HỆ THỐNG PHẢI xuất `min/med/p95/max`, tổng tải token gộp mỗi pha (`SessionStart+rules+skill+refs+MEM`) và tỷ lệ rớt vòng 1 | Metric | §2#3, §2#4 |
| M6 | Giả lập dự án bên ngoài & khả năng tương thích đa nền tảng | INCLUDED | NẾU chạy thử quy trình `init -> analyze -> spec/quick -> finish` của plugin `v2.7.0` trên 3 stack `/tmp` (`greenfield`, `non-Python`, `no-uv`) kèm kiểm tra tĩnh đa OS (Win/Linux vs macOS, không đánh đồng runtime Win/Linux), HỆ THỐNG PHẢI ghi lại trung thực mọi điểm gãy và dọn sạch `/tmp` | Example-GWT | §2#3 |
| M7 | Nghiên cứu chuẩn SOTA 2025–2026 cho từng pha & toàn workflow | INCLUDED | LUÔN bảo đảm `>= 1` chuẩn áp dụng cho mỗi pha và mỗi trục xuyên pha, mỗi khuyến nghị nguồn ngoài có `>= 2` nguồn Tier-1/2 độc lập trong `sources.jsonl` (`0` dead link), bảng mâu thuẫn và gắn nhãn `[Verified/Inferred/Disputed]` 100% | Example-GWT | §2#4, §2#5 |
| M8 | Lộ trình cải tiến `P0/P1/P2` & Báo cáo hai vùng + Archify HTML | INCLUDED | KHI tổng hợp phát hiện và chuẩn áp dụng, HỆ THỐNG PHẢI phân nhóm `P0/P1/P2` chấm `[Impact \| Effort \| Risk]` bảo toàn bất biến lõi và xuất báo cáo đạt kiểm định `ultra` | Metric | §2#5, §2#6 |

## 2. Đầu ra cụ thể
| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Các shard kiểm toán từng cụm pha & trục xuyên pha | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/shards/*.md` | Đủ `4` shard, `0` lỗi thiếu `file:line` |
| 2 | Dữ liệu bằng chứng hợp nhất | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/evidence.jsonl` | Hợp nhất đủ từ các shard, tái hiện được |
| 3 | Bộ script & kết quả benchmark cô lập + giả lập `/tmp` | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/` | JSON/summary chứa `n >= 20`, số liệu 235 lượt & log dự án ngoài |
| 4 | Sổ nguồn & tổng hợp nghiên cứu chuẩn SOTA 2025–2026 | `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/sources.jsonl` & `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md` | `>= 2` nguồn Tier-1/2 mỗi claim, có bảng mâu thuẫn |
| 5 | Biên bản kiểm định & phản biện Red-Team mức `ultra` | `docs/tdq/qc/2026-12-14-1203-audit-tdq-phases.md` | `QC-RES` + `QC-I1..I4` đạt `PASS` (`0 HIGH`, `0 MEDIUM`) |
| 6 | Báo cáo hai vùng & Sơ đồ tương tác Archify HTML | `docs/tdq/reports/2026-12-14-1203-audit-tdq-phases.{md,html}` | `tdq lint` exit `0`, `archify verify` `current`, Tailscale HTTP `200` |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc
```mermaid
flowchart LR
    Code["Quét mã nguồn 7 pha"] --> Bench["Đo đạc hiệu năng & Lịch sử"]
    Web["Nghiên cứu chuẩn SOTA"] --> Synth["Hợp nhất & Xếp hạng lộ trình"]
    Bench --> Synth
    Synth --> QC["Kiểm định độc lập & Phản biện"]
    QC --> Rep["Báo cáo & Sơ đồ tương tác"]
```

Quá trình kiểm toán kết hợp quét thực tế, đo đạc cô lập và đối chiếu chuẩn ngành trước khi xuất báo cáo cuối:

| Khía cạnh | Trước | Sau |
|---|---|---|
| Tầm nhìn toàn quy trình | Đánh giá rời rạc hoặc dựa trên bản cũ | Bản đồ lỗi đủ bảy pha trên bản mới nhất kèm bằng chứng thật |
| Cơ sở đề xuất chuẩn | Thiếu số đo tải ngữ cảnh và độ trễ công cụ | Mọi khuyến nghị gắn với số đo thực nghiệm và chuẩn kiểm chứng |

## 3. Cách tiếp cận & lý do
- **Delta:** `NEW tdq-workflow-phase-audit`
- **Drivers:** Hệ thống vừa nâng cấp lên SDD 2.0 (`v2.7.0`) với 32 mô-đun Rust và 76 kịch bản Python. Cần bức tranh toàn diện cả bên trong kho mã lẫn trải nghiệm dự án bên ngoài dựa trên đo đạc thật (`n >= 20`, 235 bản ghi `timing.jsonl`, ma sát thực tế) mà không sửa nhầm mã nguồn sản phẩm.
- **Options & Outcome (MADR-lite):** Chọn chia **4 worker Swarm đọc-chỉ (`gemini-4-hydrogen-xhigh`, `workspace: "inherit"`)** song song theo cụm pha + 1 trục đo đạc/SOTA, hợp nhất vào `evidence.jsonl`/`research/*.md` rồi qua vòng `QC-RES`/`QC-I4` độc lập; loại phương án kiểm toán đơn luồng (lâu, dễ bỏ sót chi tiết chéo pha) và loại phương án chỉ đọc tĩnh (thiếu số đo hiệu năng thật).
- **Consequences:** Bảo toàn `git diff` sạch 100% ngoài `docs/tdq/`; mọi đề xuất cải tiến đều phải đối chiếu ràng buộc Hiến chương `docs/kien-truc.md` (`K-1..K-5`) để không gây phình ngữ cảnh hay làm chậm bộ gác.

## 3b. Năng lực & công cụ
Phán quyết: `DÙNG` / `KHÔNG` (4 lý do đóng) / `NỀN`; ưu tiên MCP-First.
| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `swarm` (`gemini-4-hydrogen-xhigh`) | host | DÙNG | Chạy 4 shard kiểm toán đọc-chỉ + benchmark + nghiên cứu SOTA song song |
| `tdq-workflow-agy_tavily-primary` + `search_web` | MCP / host | DÙNG | Tìm và trích xuất chuẩn quốc tế / bài học SOTA 2025–2026 |
| `tdq-workflow-agy_lsp` | MCP | DÙNG | Tra cứu biểu tượng, điểm nóng tham chiếu và kiểm chéo Rust/Python |
| `tdq-qc-tester` + `tdq-reviewer` | agents | DÙNG | Kiểm định `PRE-SPEC-UX-AUDIT`, `QC-RES`, `QC-I1..I4` và Red-Team |
| Khác (5) | builtin/plugin | NỀN/KHÔNG | khác lĩnh vực (chi tiết trong Brief `../brief/2026-12-14-1203-audit-tdq-phases.md`) |

## 3c. Giải thuật & Xử lý cốt lõi
- **Bước:**
  1. Khởi tạo `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/{shards,benchmarks}/`; gắn `Tier-0/Tier-1` nguồn đọc ưu tiên qua `LSP -> Grep -> Graphify` và nguồn SOTA Tier-1 (chuẩn chính thức ISO/NIST/OWASP/OTel, tài liệu gốc Anthropic/GitHub/OpenSpec/Kiro) / Tier-2 (báo kỹ thuật/peer-reviewed, phân biệt rõ với blog/ý kiến Tier-3).
  2. Chạy song song 4 worker Swarm (`gemini-4-hydrogen-xhigh`): `audit-early-phases` (Pha 0–2 + tổng tải token gộp từng pha `SessionStart+rules+skill+refs+MEM` + parity repo/installed plugin), `audit-exec-phases` (Pha 3–4 + Rust hooks `PreToolUse`/`Stop`, khóa `Chạm:`/`WRITABLE_VIA_SET`/`nhanh_goc`, `tdq team sweep`, Swarm friction), `audit-close-phases` (Pha 5–6 + 3 stack `/tmp` dự án ngoài `greenfield`/`non-Python`/`no-uv` + kiểm tra tĩnh đa OS Win/Linux), và `sota-bench-architect` (Benchmark `cold/warm` `n >= 20`, đo `DELEGATE_EXIT=20` fallback gồm nhóm `memory`, khai phá `timing.jsonl` tách `v1`/`v2` active-time & `docs/tdq/qc/`, nghiên cứu chuẩn SOTA `>= 1` chuẩn/pha+trục).
  3. Chạy vòng phản biện chéo & hợp nhất vào `evidence.jsonl`, `sources.jsonl` (`0` dead link) và `docs/tdq/research/2026-12-14-1203-audit-tdq-phases.md`.
  4. Chuyển pha `qc` chạy kiểm định độc lập `QC-RES` + `QC-I1..I4`, sau đó tổng hợp Báo cáo hai vùng kèm Archify Drilldown HTML (WCAG 2.2 AA, `0` console error, Tailscale HTTP `200` hoặc fallback `127.0.0.1` Serve).
- **Hợp đồng:** Mỗi shard tạo `<= 1,500`-char digest; mọi phát hiện phải có `file:line` & snippet SHA/trích dẫn xác minh được; benchmark tách rõ `cold`/`warm` với `n >= 20` lượt cô lập. · **Ca góc hiểm:** Dự án thử nghiệm `/tmp` bị Hook `PreToolUse` chặn hoặc thiếu môi trường (`uv`, `cargo`) được đo ghi trung thực, không đánh đồng giả lập macOS với runtime Win/Linux, và dọn sạch `/tmp` sau khi đo.

| Trạng thái/Đầu vào | Điều kiện (Guard) | Kết quả | Xử lý an toàn |
|---|---|---|---|
| Lệch phạm vi ghi file ngoài `docs/tdq/` | Phát hiện diff ngoài `docs/tdq/` | Chặn tại `QC-I3` (`FAIL`) | Khôi phục sạch hoặc bắt buộc `escalate-to-build` nếu user đổi ý |
| Claim chuẩn từ web thiếu `>= 2` nguồn Tier-1/2 | Số nguồn độc lập `< 2` | Hạ nhãn `[Disputed]` / `[Inferred]` | Không đưa làm tiêu chí bắt buộc `P0` khi chưa kiểm chứng |
| Lệnh benchmark lỗi trên dự án ngoài cô lập | `rc != 0` / timeout | Ghi nhận trực tiếp làm Issue thật | Không tự sửa code hoặc tắt hook để làm đẹp số đo |

## 3d. Mental Model cho Fresher Dev
- **Ẩn dụ:** Kiểm toán giống đợt khám tổng quát toàn thân cho một vận động viên vừa thay bộ giáp mới, đo cả nhịp tim lúc chạy lẫn độ nặng bộ giáp trước khi kê bài tập chuẩn quốc tế.
- **Thuật ngữ:** Kiểm toán theo pha: đánh giá từng công đoạn từ lúc nhận việc tới lúc kết thúc dựa trên số đo thật thay vì phỏng đoán.

## 4. Yêu cầu bắt buộc
- Thuần điều tra chỉ đọc (`Work kind: investigate`): giữ `0` thay đổi ngoài `docs/tdq/`.
- Mọi script benchmark tự viết đặt gọn trong `docs/tdq/artifacts/2026-12-14-1203-audit-tdq-phases/benchmarks/`, chạy với `TDQ_LOG=0` khi parse JSON, không để lại `.pyc` hay rác `/tmp`.
- Tuân thủ nguyên tắc trích dẫn `QC-RES` (`>= 2` nguồn Tier-1/2 độc lập, bảng mâu thuẫn, nhãn `[Verified/Inferred/Disputed]` 100%) và bảo toàn bất biến `K-1..K-5` trong mọi đề xuất cải tiến.

## 5. Ràng buộc & rủi ro
Trích Hiến chương `docs/kien-truc.md`:
- Không chạm `K-1`, `K-2` (`schema_version = 6`, `hooks.json` `3/5`) — chỉ đọc và đánh giá tác động.
- Bám `K-4` & `K-5` khi soạn tài liệu báo cáo: giữ Zone 1 tự nhiên tách biệt Zone 2, cập nhật đầy đủ `research/`, `qc/` và `reports/`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| `K-1..K-5` bị gãy ở ranh giới parity hoặc khóa trạng thái | Phát hiện parity Rust↔Python lệch hoặc khóa `nhanh_goc`/cài plugin user-level cản trở vận hành | Ghi rõ hạng mục `P0` kèm tái hiện cô lập và hướng sửa giữ nguyên Hiến chương |
| Lẫn lộn lỗi cũ của `v2.6.1` với `v2.7.0` | Khuyến nghị sai mục tiêu | Bắt buộc kiểm lại trực tiếp từng `file:line` trên `dev@fef3b905` và tách cột Trạng thái `v2.7.0` |
| Báo cáo dài nhưng thiếu thứ tự ưu tiên hành động | Khó chuyển thành kế hoạch sửa | Chấm điểm `[Impact \| Effort \| Risk]` cho từng issue và gom thành lộ trình `P0 / P1 / P2` |
| Chuẩn SOTA mâu thuẫn với trần `AGENTS <= 2,500 B` | Đề xuất phá vỡ hiệu năng O(1) | Ghi bảng mâu thuẫn và kèm cách "lượng tử hóa/nén" cho từng chuẩn |

## 6. QC & Definition of Done
Miễn ngưỡng số `Đo trước` / `Dự phòng` cho kiểm toán nghiên cứu (`Work kind: investigate`); kiểm chuẩn theo `QC-I1..I4` + `QC-RES`:

| # | Hạng mục | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | `QC-I1` Độ phủ 7 pha & 3 trục | `100%` 7 pha + 3 trục có shard hoàn chỉnh, không placeholder | `INV (audit v2.7.0)` | Bổ sung shard còn thiếu trước khi hợp nhất |
| Q2 | `QC-I2` Đối chiếu mã nguồn, Benchmark & Giả lập `/tmp` | `100%` issue có `file:line` verified trên `fef3b905`; benchmark `cold`/`warm` `n >= 20`, `DELEGATE_EXIT=20` rate, `timing.jsonl` `v1`/`v2` và đủ 3 stack `/tmp` (`greenfield`, `non-Python`, `no-uv`) kèm audit tĩnh đa OS (`PASS` = ghi đủ lỗi & dọn sạch `/tmp`) | `INV (235 timing rows)` | Chạy lại script đo cô lập và cập nhật số chính xác |
| Q3 | `QC-I3` Ranh giới chỉ đọc | `git status` & `git diff` sạch `0` thay đổi ngoài `docs/tdq/`; `0 .pyc`; `/tmp` thử nghiệm đã dọn sạch | `INV (read-only)` | Dọn bỏ file rác hoặc `git checkout` ngay |
| Q4 | `QC-RES` Chuẩn SOTA & Sổ nguồn | `>= 1` chuẩn/pha+trục; `sources.jsonl` phân hạng Tier-1/2 (không dùng Tier-3 làm chuẩn), `>= 2` nguồn độc lập/claim, `0` dead link, có Bảng Mâu thuẫn & `100%` tag `[Verified/Inferred/Disputed]` | `INV (SOTA 2025-2026)` | Bổ sung nguồn Tier-1/2 hoặc hạ nhãn `[Disputed]` |
| Q5 | `QC-I4` QC độc lập & Red-Team (`ultra`) | `tdq-qc-tester` & `tdq-reviewer` xác nhận độc lập mọi số đo, parity, trích dẫn và phán quyết `PASS` | `INV (ultra)` | Sửa theo vòng fix QC cho tới khi `0 HIGH`, `0 MEDIUM` |
| Q6 | Báo cáo, HTML WCAG & HTTP `200` | `tdq lint reports/...md` exit `0`, `archify verify` `current`, HTML đạt WCAG 2.2 AA & `0` console error, Tailscale HTTP `200` (hoặc fallback `127.0.0.1` Serve) | `INV (Tailscale)` | Sửa lỗi Zone 1/Zone 2, UI HTML và render lại |

DoD: Toàn bộ `Q1..Q6` đạt `PASS`, biên bản QC `ultra` ký duyệt và trình bày báo cáo hai vùng + Archify HTML HTTP `200` cho người dùng.

## 7. Câu hỏi còn mở
(RỖNG — còn câu hỏi thì quay lại `analyze`.)
