# SPEC — Nghiên cứu khả thi mở request tích hợp phần tương thích từ Paperclip vào TDQ Workflow

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Sau ba pha nâng cấp trước, TDQ Workflow đã có khóa an toàn, chính sách MCP và bốn gói lĩnh vực. Đợt nghiên cứu này đánh giá xem có thể mở thêm một request để tích hợp các phần thiết thực còn lại từ Paperclip hay không. Phạm vi tập trung vào lọc chống chèn lệnh, che khóa bí mật, gia cố gói lĩnh vực và phát hiện dừng sai. Toàn bộ phương án vẫn phải giữ hệ thống gọn nhẹ và không làm vỡ năm nghìn bài kiểm thử.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Khảo sát khả năng mở `1` (hoặc chia cụm nếu cần) request `feature` kế tiếp để tích hợp các cơ chế thiết thực còn lại của Paperclip vào `TDQ-Workflow-Antigravity` trên nền `v0.108.0` mà vẫn giữ trọn `schema_version=6`, `23` mã cổng AGY, thuần Python stdlib / Rust `tdq-dispatch` và `0` hồi quy trên `5049` test. Đầu ra chốt rõ danh sách hạng mục **tích hợp thẳng vào code TDQ được**, phần nào chỉ đặt ở `docs/tdq/` hoặc tùy chọn `opt-in`, phần nào loại bỏ, cùng đề xuất cấu trúc request build kế tiếp.
- **Trong phạm vi (`1a 2a 3a 4a`):**
  - **Mảng 1 — Cụm Domain Pack + `mcp_policy` mở rộng:** Thẩm định khả thi kỹ thuật của Pha A (validate schema trong `tdq_domains.py`, thêm `priority`/giải hòa điểm thay cho rơi nhầm `code-build`, tách `devops` khỏi `ops-checklist`), Pha B (pack `security`/`devops`) và mẫu `docs/tdq/mcp-policy.json` cho Pha C (`designer`/`cmo`/`cfo`).
  - **Mảng 2 — Lớp an toàn & kiểm định còn thiếu từ Paperclip:** Đối chiếu trực tiếp mã nguồn hai kho trên 4 hướng trọng tâm: (a) lọc chống prompt injection cục bộ cho đầu ra tool/MCP (`prompt-injection-prevention.md`), (b) che khóa bí mật trong log/report/ccr (`secretAccessEvents` & redaction), (c) watchdog phát hiện dừng sai hoặc task kẹt (`TASK-WATCHDOG.md` vs `stop_gate.py`/`tdq_lease.py`), và (d) regression test inputs cho skill + `completionContracts` (`evals.md` vs `tdq_skill_eval.py`).
  - **Mảng 3 — Cập nhật web sau `2026-11-17` & hệ sinh thái MCP/Antigravity (`3a`):** Tra cứu các release/commit mới trên `paperclipai/paperclip` và hệ plugin Marketplace hiện tại để không bỏ sót pattern hoặc công cụ mới.
  - **Tổng hợp phương án gom request:** Chấm điểm Giá trị / Độ khó / Rủi ro / Độ tương thích `2a`, quyết định nên gom thành `1` request `feature` duy nhất hay tách phase để giữ `0` xung đột file nóng và `0` vỡ test.
- **NGOÀI phạm vi:**
  - Chỉnh sửa mã nguồn trong `TDQ-Workflow-Antigravity` (`scripts/`, `hooks/`, `plugins/`, `tools/`, `tests/`) hoặc `C:/Users/admin/Documents/paperclip`.
  - Đề xuất mang sang các phần vi phạm `2a` hoặc danh sách CẤM (`Postgres nhúng`, `same-origin JS dashboard`, `local_trusted` không xác thực, `darwin-arm64` native, heartbeat cron rỗng, nâng `schema_version` hoặc thêm phụ thuộc nặng).
  - Cài đặt plugin Marketplace hoặc bật tính năng mới trực tiếp trên máy cá nhân.

## 1b. Lộ trình

Chép nguyên từ brief mục `### Lộ trình`. Duyệt spec này là duyệt luôn lộ trình thực thi bên dưới.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| `analyze` (B0 + khảo sát nông + phỏng vấn 1 vòng) | CÓ | Khung bất biến — đã chốt đủ `1a 2a 3a 4a` |
| `spec` (Đặc tả điều tra `investigate`, miễn Archify preview) | CÓ | Khung bất biến — chốt 4 giả thuyết `H1`–`H4`, đầu ra và `Q1`–`Q5`; miễn preview trước duyệt theo `investigate-mode.md:13` |
| `plan` (Kế hoạch 4 shard điều tra + web research) | CÓ | Khung bất biến — tách rõ shard đọc-chỉ `S1`–`S4` + tìm kiếm web có kiểm soát |
| `implement` (Khảo sát sâu 2 kho + web sau 2026-11-17 + viết báo cáo/đề xuất mở request build) | CÓ | Khung bất biến — đối chiếu mã nguồn thật, cập nhật web, hợp nhất `evidence.jsonl` và đề xuất phạm vi request tích hợp |
| `qc` (`QC-I1..I4` mức `full`) | CÓ | Theo lựa chọn `4a` (`muc_qc=full`) — kiểm grounding `100%` `[EV]`/`path:line`, đối chiếu L2, phản biện giả thuyết và `0` sửa code |
| `qc` (`tdq-qc-tester` độc lập `ultra`) | BỎ | User chọn `full` (`4a`), không chọn `ultra` (`4c`) |
| `report` (Chốt MD + dựng Archify HTML + xác minh & hỏi commit) | CÓ | Khung bất biến — xuất cặp báo cáo 2 tầng và hỏi commit/merge |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Sổ bằng chứng điều tra hợp nhất (`evidence.jsonl` + bảng đọc) và hồ sơ tra cứu web | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/evidence.jsonl`, `evidence-log.md`, `docs/tdq/research/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` | `tdq_team.py evidence merge` thành công; `100%` mã `[EV]` và `path:line` / URL+ngày tồn tại thật |
| 2 | 4 shard phân tích sâu (`S1` cụm Domain Pack/MCP `Pha A-C`, `S2` Prompt Injection & Secret Redaction, `S3` Watchdog & Skill Eval/Contract + cập nhật web, `S4` thiết kế khung gộp request `build` kế tiếp) | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/s{1,2,3,4}.md` | Đủ 4 shard có kết luận rõ cho `H1`–`H4` kèm phản chứng và nhãn độ tin cậy |
| 3 | Phụ lục bảng tổng hợp các hạng mục tích hợp khả thi & lộ trình gom request | `docs/tdq/artifacts/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq/integration-candidate-matrix.md` | Mọi hạng mục đều có: điểm Giá trị/Độ khó/Rủi ro, file TDQ dự kiến chạm, độ tương thích `2a` (`Rust`/`5049` test), quyết định `Tích hợp ngay / Tách riêng / Loại` và chứng cứ `[EV-xxx]`; `doc_lint.py` exit `0` |
| 4 | Báo cáo tổng hợp 2 tầng (Markdown + Archify HTML) và biên bản QC `full` | `docs/tdq/reports/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`, `.html` và `docs/tdq/qc/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md` | `doc_lint.py` exit `0`, `QC-I1..I4` PASS, `tdq_archify.py verify` trả `current` |

## 2b. Ranh giới module

BỎ — Theo `investigate-mode.md:21`, request `Work kind: investigate` không thêm hay sửa mã nguồn sản phẩm (`git diff` mã nguồn bằng `0`). Công việc tách thành 4 shard điều tra đọc-chỉ (`S1`–`S4`) nêu tại §2.

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Miễn bản xem trước Archify HTML trước duyệt theo `investigate-mode.md:13` (`Work kind: investigate`); sơ đồ trực quan chính thức sẽ xuất bản bằng Archify HTML ở pha `report`. Sơ đồ Mermaid tổng hợp luồng thẩm định khả thi tích hợp:

```mermaid
flowchart LR
    U["Đầu vào: Paperclip còn lại + Lộ trình Domain Pack + Web mới"] --> S1["S1: Thẩm định Domain Pack + mcp_policy (H1)"]
    U --> S2["S2: Prompt Injection + Secret Redaction (H2)"]
    U --> S3["S3: Watchdog + Skill Eval + Web GitHub mới (H3)"]
    S1 --> S4["S4: Chấm điểm tương thích 2a (Rust, 5049 test, file nóng)"]
    S2 --> S4
    S3 --> S4
    S4 --> Out["Ma trận hạng mục tích hợp + Đề xuất mở Request Build + QC & Report"]
```

| Khía cạnh | Hiện trạng (Trước) | Đích phân tích & đề xuất (Sau) |
|---|---|---|
| Lộ trình sau `v0.108.0` | Mới có `P0`–`P2` đã code xong và bảng phân tầng 12 vai trò từ request trước; chưa khảo sát lớp chống injection, secret redaction, watchdog, eval và bản mới trên GitHub | Có bản đối chiếu đầy đủ mọi ứng viên còn lại của Paperclip + web mới trên tiêu chí `2a` (`schema_version=6`, `23` AGY code, Rust parity, `5049` test) |
| Khả năng gom `1` request build | Chưa rõ nên mở 1 request lớn hay tách pha để tránh đụng file nóng và hỏng `test_rust_dispatch_parity.py` / `test_build_portable.py` | Có đề xuất cấu trúc `1` request (hoặc lộ trình tách đợt có căn cứ) kèm danh sách file dự kiến chạm |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra đa trục (`S1`–`S4`, `Worktree: none`, `scoped-write` trong `docs/tdq/artifacts/<slug>/` và `docs/tdq/research/<slug>.md`) kết hợp đọc mã nguồn hai kho (`TDQ` `v0.108.0` và `paperclip` `9c776cdf39`), kiểm tra điểm va chạm với bộ kiểm thử parity Python–Rust, bộ kiểm thử đóng gói portable, kiểm thử domain và đánh giá skill cùng tra cứu web có kiểm soát qua `search_web` + `search_marketplace`.
- **Vì:** Những gì đụng `Rust` binary, `23` AGY code hoặc danh sách trắng runtime của bản portable rất dễ làm hỏng CI nếu chỉ đoán qua tài liệu; kiểm chứng trực tiếp từng file nguồn và kết hợp thông tin GitHub mới nhất cho câu trả lời chính xác trước khi mở request code thật.
- **Đã loại:** (1) Nhảy sang `escalate-to-build` viết code thử trước khi chốt danh mục — trái lựa chọn `2a`/`1a` (nghiên cứu đánh giá trước); (2) Quét dàn trải toàn bộ 130+ tài liệu Paperclip gồm cả phần UI dashboard / PG / chat gateway vốn bị loại bởi `2a`.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-status`, `tdq-setup`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành workflow TDQ (`full` + `investigate`) |
| `search_web` | `built-in` | DÙNG | Tra cứu cập nhật `paperclipai/paperclip` sau `2026-11-17` và chuẩn MCP/Antigravity hiện hành (ghi ra `docs/tdq/research/`) |
| `search_marketplace` | `built-in` | DÙNG | Kiểm chứng tính sẵn sàng của plugin/MCP ngoài liên quan đến hạng mục tích hợp |
| Đã xét 40+ skill khác (`tdq-browser-test`, `tdq-browser-research`, Google Workspace, Gemini API, `a11y-debugging`, `generative_ui`…) | `user/plugin/built-in` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình thẩm định khả thi qua 4 bước:

- **Từng bước xử lý (Step-by-step Execution Logic):**
  1. **Bước 1 — Khảo sát `S1`, `S2`, `S3`:**
     - `S1`: Đọc sâu `scripts/tdq_domains.py`, `scripts/mcp_policy.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `scripts/build_portable.py` cùng nhóm kiểm thử domain/đóng gói để xác định chính xác file chạm, rủi ro Rust/portable và số ca kiểm cần cập nhật cho Pha A–C (`H1`).
     - `S2`: Đọc sâu `C:/Users/admin/Documents/paperclip/doc/prompt-injection-prevention.md`, `server/src/` đoạn secret redaction / injection guard và đối chiếu với `scripts/tdq_ccr.py`, `hooks/scripts/post_tool_use.py` / `tdq_finish.py` để kiểm chứng tính khả thi thuần stdlib (`H2`).
     - `S3`: Đọc sâu `doc/TASK-WATCHDOG.md`, `doc/evals.md`, đối chiếu `hooks/scripts/stop_gate.py`, `scripts/tdq_lease.py`, `scripts/tdq_skill_eval.py` và chạy `search_web` (`2–4` truy vấn đa góc về `paperclipai/paperclip` sau `2026-11-17`) + `search_marketplace` bổ sung (`H3`).
  2. **Bước 2 — Tổng hợp `S4` & chấm điểm gom request (`H4`):** Hợp nhất `evidence.jsonl`, áp bộ lọc 5 tiêu chí `2a` (`0` DB, giữ `schema_version=6`, giữ `23` AGY gate code, giữ `p95 < 2 ms`, không vỡ `5049` test), phân loại mọi ứng viên vào 3 cột (`Tích hợp ngay trong 1 request feature` / `Tách đợt hoặc giữ opt-in` / `Loại bỏ`) và đề xuất cấu trúc wave cụ thể.
  3. **Bước 3 — Soạn báo cáo 2 tầng & Archify candidate:** Viết `integration-candidate-matrix.md`, `docs/tdq/reports/<slug>.md` và `bao-cao.archify.md`, chạy `doc_lint.py` đến khi exit `0`.
  4. **Bước 4 — Kiểm chứng `QC-I1..I4` mức `full`:** Kiểm tra tự động `100%` `[EV]`/`path:line`, đối chiếu nguyên văn `L2`, kiểm tra phản chứng cho `H1`–`H4`, kiểm `git diff` mã nguồn rỗng trên cả hai kho, rồi render và `verify` Archify HTML báo cáo.
- **Độ phức tạp & ngân sách tài nguyên:**
  - Số lượt gọi công cụ: $O(K \cdot B)$ với $K = 4$ shard theo Tier 2 (`investigate-mode.md:33`), $B \le 12$ lượt/shard và tối đa `4` truy vấn `search_web` để tránh loãng ngữ cảnh.
  - Ngữ cảnh chính: $O(K)$ bản tóm tắt gọn (`<= 1.500` ký tự/shard); bằng chứng thô lưu trên đĩa tại `docs/tdq/artifacts/<slug>/` và `docs/tdq/research/<slug>.md`.
- **Các ca góc hiểm cần xử lý phòng thủ:**
  - **Hạng mục trông nhẹ nhưng đụng hub nóng hoặc danh sách trắng runtime:** Mọi đề xuất thêm module `.py` mới dưới `scripts/` phải đối chiếu `scripts/build_portable.py` (`RELEASE_EXCLUDE_SCRIPTS`) và bộ kiểm thử đóng gói nhánh sạch (`APPROVED_RUNTIME_MODULES`), nếu thiếu sẽ làm gãy CI nhánh `main`.
  - **Phân biệt cái "chưa có" với cái "TDQ đã có bằng tên khác":** Kiểm tra kỹ xem `stop_gate.py` + `tdq_lease.py` + `tdq_skill_eval.py` đã giải quyết phần nào của `TASK-WATCHDOG.md` / `evals.md` rồi để không đề xuất làm trùng.
  - **Thông tin web không chắc chắn:** Mọi thông tin từ `search_web` phải ghi kèm URL + ngày xuất bản/commit và phân tách với bằng chứng kho local (`2026-11-17`).

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Sau khi đã lắp khung xe, phanh và hộp số ở `P0`–`P2`, đợt nghiên cứu này giống như **bước khám tổng quát xem có nên lắp thêm cảm biến chống va chạm (Prompt Injection Guard), che biển số tự động trong camera hành trình (Secret Redaction) và còi báo quên chốt cửa (Watchdog) trong một lần vào xưởng hay không**, hay nên tách món nào đụng đến khung gầm (`Rust`/`schema`) ra riêng.
- **Thuật ngữ dự án (Glossary):**
  - `Prompt Injection Guard`: Bộ lọc phát hiện đoạn văn bản lạ từ công cụ/web cố tình chèn chỉ thị điều khiển agent.
  - `Secret Redaction`: Cơ chế tìm và che các chuỗi token/API key nhạy cảm trước khi ghi xuống log hoặc báo cáo.
  - `Task Watchdog`: Cơ chế kiểm tra chéo khi tác nhân tự báo dừng hoặc hoàn thành để bắt lỗi dừng sớm thiếu bằng chứng.
  - `APPROVED_RUNTIME_MODULES`: Danh sách trắng các script Python được phép đóng gói lên nhánh phát hành sạch `main`.

## 4. Yêu cầu bắt buộc

- **Log service:** BỎ — Request này thuộc `work_kind=investigate`, không tạo hay sửa mã nguồn chạy được.
- **Không placeholder / không suy đoán không căn cứ:** Mọi nhận định kỹ thuật đều gắn mã `[EV-xxx]` trỏ về `path:line` trên đĩa hoặc URL+ngày tại `docs/tdq/research/<slug>.md`; các phần suy luận gắn nhãn `Inferred`.
- **Chuẩn trình bày 2 tầng & trực quan:** Báo cáo và phụ lục đạt `doc_lint.py` exit `0` (gồm `R16`), kèm Archify HTML báo cáo đã xác minh `current`.
- **Bảo toàn mã nguồn tuyệt đối:** `0` file sửa ngoài `docs/` trên `TDQ-Workflow-Antigravity` và `0` thay đổi trong `C:/Users/admin/Documents/paperclip`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- Không chạm bất kỳ tầng mã nguồn nào (`scripts/`, `hooks/`, `plugins/`, `tools/`, `tests/`) vì đây là request `work_kind=investigate`.
- Chỉ `scripts/tdq_state.py` được ghi trạng thái TDQ; tài liệu người dùng viết tiếng Việt (`doc_lang=vi`).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Đề xuất gom quá nhiều hạng mục khiến request `build` tương lai bị phình wave và đụng hub `tdq_state.py`/`tdq_finish.py` | Vượt ngưỡng phức tạp, dễ lỗi khi thi công hoặc xung đột merge | Chấm điểm tách file nóng trong `S4` và đề xuất cắt ranh giới rõ giữa cụm "tích hợp gọn 1 request" với cụm "tách đợt" |
| Tính năng hay của Paperclip âm thầm cần LLM API ngoài (`OpenRouter` cho Prompt Injection) hoặc daemon nền (`Watchdog`) | Vi phạm ràng buộc `2a` (chi phí token, ngoại lệ offline/Windows) | Bắt buộc phân tách lớp regex/hook local (không gọi LLM) với lớp classifier bên ngoài ở `S2`–`S3` |
| Dữ liệu web về bản mới của Paperclip sau `2026-11-17` ít hoặc chưa rõ chi tiết | Sai lệch so với thực tế nhánh `main` của upstream | Giới hạn `2–4` truy vấn chính thức (`github.com/paperclipai/paperclip`), ghi đúng ngày/URL và gắn nhãn `Single-source` nếu thiếu xác nhận mã nguồn |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`full`** (`muc_qc=full`, lựa chọn `4a`). Áp dụng bộ kiểm `QC-I1..I4` theo `investigate-mode.md:53-58`:

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | `QC-I1` Grounding tự động (`L1/L4`) | `100%` mã `[EV]` trong báo cáo và phụ lục tồn tại trong `evidence.jsonl`; `100%` `path:line` tồn tại thật trên đĩa; `0` placeholder | Chưa có (sinh ở `implement`) | Đối chiếu từng dòng lệch và cập nhật đúng nguồn thật |
| Q2 | `QC-I2` Đối chiếu nguyên văn (`L2`) | Các nhận định cốt lõi về `tdq_domains`, `mcp_policy`, `stop_gate`, `tdq_skill_eval`, `prompt-injection-prevention`, `TASK-WATCHDOG`, `evals` và nguồn web khớp nguyên văn | — | Đọc lại nguồn gốc, sửa nhận định hoặc hạ nhãn tin cậy |
| Q3 | `QC-I3` Kiểm chứng 4 giả thuyết `H1`–`H4` & phản chứng | Đủ 4 giả thuyết có kết luận rõ, nêu rõ ca trùng khớp sẵn có trong TDQ và phần vi phạm `2a` bị loại bỏ | — | Bổ sung điều tra hẹp phần thiếu phản chứng rồi cập nhật `S4` |
| Q4 | `QC-I4` Nhãn tin cậy, ma trận & `doc_lint` | Đủ bảng phân loại 3 nhóm (`Tích hợp ngay` / `Tách đợt hoặc opt-in` / `Loại`), đủ đề xuất cấu trúc request build, mọi phát hiện có nhãn tin cậy và `doc_lint.py` exit `0` | — | Bổ sung cột/nhãn thiếu và sửa lỗi lint đến khi exit `0` |
| Q5 | Bảo toàn mã nguồn & Archify HTML báo cáo | `git -C C:/Users/admin/Documents/paperclip status --porcelain` sạch; `git diff --name-only dev -- scripts/ hooks/ plugins/ tools/ tests/` rỗng; `tdq_archify.py verify` trả `current` | `0` file code sửa trước khi chạy | Hoàn tác mọi thay đổi ngoài `docs/` và dựng lại Archify HTML |

**DoD:** Đủ 4 nhóm đầu ra ở §2 (gồm hồ sơ web research), đạt `PASS` cả 5 cổng `Q1`–`Q5`, trình bày 2 tầng dễ hiểu kèm Archify HTML `current`, trả lời rạch ròi khả năng mở 1 request tích hợp kèm danh mục hạng mục khả thi và cấu trúc đề xuất.

## 7. Câu hỏi còn mở

(Rỗng — toàn bộ 4 lựa chọn `1a 2a 3a 4a` đã được người dùng chốt dứt điểm trong `docs/tdq/brief/2026-11-27-2337-kha-thi-tich-hop-paperclip-tdq.md`.)
