# SPEC — Phân tích khả năng mở rộng nhiều nhánh và full 12 vai trò từ Paperclip cho TDQ Workflow

Ngày: 2026-11-27 · Bản: 1.0 · Brief: ../brief/2026-11-27-1955-mo-rong-full-domain-paperclip.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow mới có bốn gói lĩnh vực xoay quanh phần mềm, còn Paperclip định nghĩa mười hai vai trò vận hành công ty. Đợt nghiên cứu này đối chiếu trực tiếp mã nguồn cả hai kho để đánh giá từng vai trò có thể mở rộng thành gói của TDQ hay không. Kết quả xuất báo cáo hai tầng kèm bảng phân tầng ba nhóm, danh sách công cụ ngoài đề xuất và lộ trình triển khai rõ ràng mà không sửa mã nguồn.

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

- **Mục tiêu:** Đánh giá tính khả thi kỹ thuật, giới hạn kiến trúc và năng lực công cụ khi mở rộng TDQ Workflow từ 4 Domain Pack hiện có lên đầy đủ 12 vai trò agent chuẩn của Paperclip (`ceo`, `cto`, `cmo`, `cfo`, `security`, `engineer`, `designer`, `pm`, `qa`, `devops`, `researcher`, `general`). Đầu ra là bộ báo cáo 2 tầng (dễ hiểu cho người ra quyết định, đầy đủ bằng chứng `path:line` và `[EV-xxx]` ở tầng kỹ thuật) kèm bảng phân tầng 3 nhóm, đề xuất skill/MCP ngoài theo từng ngành và lộ trình nâng cấp cụ thể.
- **Trong phạm vi:**
  - Khảo sát và kiểm chứng đủ 4 giả thuyết `H1`–`H4` trên mã nguồn thật của `TDQ-Workflow-Antigravity` và kho local `C:/Users/admin/Documents/paperclip` (`9c776cdf39`).
  - Đối chiếu từng vai trò trong 12 vai trò Paperclip (gồm định nghĩa role, đội mẫu trong `teams-catalog`, bộ skill trong `skills-catalog` và các phân hệ đặc thù trong `server/src/`) với 4 Domain Pack, 8 subagent và 12 skill hiện có của TDQ.
  - Kiểm tra kỹ giới hạn mở rộng của hạ tầng Domain Pack TDQ (`tdq_domains.py`, `skill_router.py`, `tdq_state.py`, `edit_gate.py`, `pre_tool_use.rs`, `build_portable.py`, `tdq_paperclip_bridge.py` và bộ test liên quan) khi tăng từ 4 lên 12+ pack.
  - Tra cứu và đề xuất cụ thể các skill/MCP ngoài phù hợp cho từng ngành (từ công cụ sẵn có trong phiên và Agent Marketplace catalog theo lựa chọn `3c`), kèm đánh giá rủi ro bảo mật dưới chính sách `mcp_policy.py`.
  - Lập bảng phân tầng 3 nhóm (`Mở sạch được trên lõi TDQ` / `Mở được khi ghép thêm Skill hoặc MCP ngoài` / `Không nên ôm vào lõi TDQ`), chấm điểm Giá trị / Độ khó / Rủi ro và đề xuất lộ trình nâng cấp phân pha.
- **NGOÀI phạm vi:**
  - Chỉnh sửa mã nguồn của `TDQ-Workflow-Antigravity` hoặc `C:/Users/admin/Documents/paperclip` (`git diff` mã nguồn trên cả hai repo phải bằng `0`).
  - Cài đặt plugin/MCP mới lên máy cá nhân hoặc viết sẵn file Domain Pack đưa vào `scripts/defaults/domains/`.
  - Khởi chạy server Paperclip hay thay đổi `schema_version=6` và `23` mã cổng AGY.

## 1b. Lộ trình

Chép nguyên từ brief mục `### Lộ trình`. Duyệt spec này là duyệt luôn lộ trình thực thi bên dưới.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| `analyze` (B0 + khảo sát nông + phỏng vấn 1 vòng) | CÓ | Khung bất biến — đã đo nguồn thật 2 kho và chốt đủ `1a 2a 3c 4c` |
| `spec` (Đặc tả điều tra `investigate`, miễn Archify preview) | CÓ | Khung bất biến — chốt 4 giả thuyết `H1`–`H4`, 4 đầu ra và cổng `Q1`–`Q5`; miễn preview trước duyệt theo `investigate-mode.md:13` |
| `plan` (Kế hoạch 4 shard điều tra đọc-chỉ `S1`–`S4`) | CÓ | Khung bất biến — chia 4 shard `Worktree: none` với ngân sách tool rõ ràng và ranh giới viết `scoped-write` |
| `implement` (Khảo sát sâu 2 kho + tra Marketplace + viết báo cáo & đề xuất) | CÓ | Khung bất biến — kiểm chứng sâu 12 vai trò, điểm gãy routing/Rust, hệ MCP/skill ngoài, hợp nhất `evidence.jsonl` và soạn báo cáo 2 tầng |
| `qc` (`QC-I1..I4` mức `ultra` + `tdq-qc-tester` độc lập) | CÓ | Theo lựa chọn `4c` (`muc_qc=ultra`) — tự động kiểm 100% `[EV]`/`path:line`, đối chiếu nguyên văn `L2` và chạy vòng Red-Team độc lập bằng `tdq-qc-tester` |
| `report` (Chốt MD + dựng Archify HTML + xác minh & hỏi commit) | CÓ | Khung bất biến — xuất cặp báo cáo trực quan và hỏi commit/merge |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Sổ bằng chứng điều tra hợp nhất (`evidence.jsonl` + bảng đọc) | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/evidence.jsonl` và `evidence-log.md` | `tdq_team.py evidence merge` thành công; 100% mã `[EV]` và dải `path:line` trích dẫn tồn tại thật trên đĩa |
| 2 | 4 shard điều tra độc lập (`S1` bản đồ 12 vai trò Paperclip vs TDQ, `S2` kiểm thử giới hạn hạ tầng pack/routing/Rust, `S3` bản đồ Skill/MCP ngoài và ranh giới `bridge`/`mcp_policy`, `S4` ma trận phân tầng 3 nhóm và lộ trình đề xuất) | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/s{1,2,3,4}.md` | Đủ 4 shard có kết luận rõ cho `H1`–`H4`, gắn nhãn độ tin cậy (`Verified`/`Single-source`/`Inferred`) và có phản ví dụ |
| 3 | Phụ lục ma trận 12 vai trò & lộ trình đề xuất | `docs/tdq/artifacts/2026-11-27-1955-mo-rong-full-domain-paperclip/role-domain-matrix-and-roadmap.md` | Phủ đủ 12/12 vai trò Paperclip, chấm điểm Giá trị/Độ khó/Rủi ro, chỉ rõ Skill/MCP đề xuất cho từng vai trò và lộ trình nâng cấp; `doc_lint.py` exit `0` |
| 4 | Báo cáo tổng hợp 2 tầng (Markdown + Archify HTML) và biên bản QC `ultra` | `docs/tdq/reports/2026-11-27-1955-mo-rong-full-domain-paperclip.md`, `.html` và `docs/tdq/qc/2026-11-27-1955-mo-rong-full-domain-paperclip.md` | `doc_lint.py` exit `0`, `QC-I1..I4` + `tdq-qc-tester` độc lập đạt `PASS`, `tdq_archify.py verify` trả `current` |

## 2b. Ranh giới module

BỎ — Theo `investigate-mode.md:21`, request `Work kind: investigate` không thêm hay sửa mã nguồn sản phẩm (`git diff` mã nguồn bằng `0`). Công việc tách thành 4 shard điều tra đọc-chỉ (`S1`–`S4`) độc lập nêu tại §2.

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Miễn bản xem trước Archify HTML trước duyệt theo `investigate-mode.md:13` (`Work kind: investigate`); sơ đồ trực quan chính thức sẽ được dựng và xác minh bằng Archify HTML ở pha `report`. Sơ đồ Mermaid khái quát luồng phân tích ánh xạ 12 vai trò Paperclip sang kiến trúc TDQ:

```mermaid
flowchart LR
    PC["12 vai trò Paperclip (constants.ts + catalogs)"] --> S1["S1: Đối chiếu lõi TDQ (4 pack, 8 agent, 12 skill)"]
    PC --> S3["S3: Tra Skill/MCP ngoài (Marketplace + mcp_policy)"]
    TDQ["Hạ tầng Pack TDQ (tdq_domains + skill_router + Rust)"] --> S2["S2: Đo điểm nghẽn 12+ pack (hòa điểm, schema, parity)"]
    S1 --> S4["S4: Phân tầng 3 nhóm & Lộ trình đề xuất"]
    S2 --> S4
    S3 --> S4
    S4 --> QC["QC Ultra: QC-I1..I4 + tdq-qc-tester Red-Team"]
    QC --> Rep["Báo cáo 2 tầng MD + Archify HTML"]
```

| Khía cạnh | Hiện trạng (Trước) | Đích phân tích & đề xuất (Sau) |
|---|---|---|
| Độ phủ lĩnh vực TDQ | Mới có 4 Domain Pack kỹ thuật/sản phẩm (`code-build`, `ops-checklist`, `pm-ba-content`, `research-rca`), chưa rõ khả năng mở rộng ra 12 vai trò Paperclip | Có ma trận đối chiếu đầy đủ 12/12 vai trò, phân rõ nhóm mở sạch ngay, nhóm ghép Skill/MCP ngoài và nhóm không nên ôm |
| Rủi ro kỹ thuật khi thêm pack | Mới biết sơ bộ có rủi ro hòa điểm từ khóa, thiếu schema kiểm pack và nhúng cứng trong Rust | Có chứng cứ chính xác điểm gãy ở `tdq_domains.py`, `skill_router.py`, `pre_tool_use.rs` và phương án khắc phục cụ thể |
| Phương án công cụ ngoài (`3c`) | Chưa có bản đồ ánh xạ vai trò phi kỹ thuật sang Marketplace plugin/MCP cụ thể và ranh giới bảo mật | Có đề xuất từng bộ Skill/MCP ngoài khớp vai trò cùng cách kiểm soát qua `mcp_policy.py` và `tdq_paperclip_bridge.py` |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra đọc-chỉ theo 4 trục độc lập (`S1`–`S4`, `Worktree: none`, `scoped-write` trong `docs/tdq/artifacts/<slug>/`), kết hợp đọc trực tiếp mã nguồn hai kho trên đĩa, chạy thử đối chiếu logic định tuyến bằng phép đo chỉ đọc (không sửa code) và tra cứu `search_marketplace` cho các ngành ngoài kỹ thuật theo lựa chọn `3c`, sau đó chạy `QC-I1..I4` mức `ultra` với `tdq-qc-tester` phản biện độc lập.
- **Vì:** Cả mã nguồn TDQ `v0.108.0` lẫn bản clone Paperclip (`9c776cdf39`) đều có sẵn trên máy nên kiểm chứng trực tiếp loại bỏ suy đoán; chia 4 shard giúp giữ ngữ cảnh gọn dưới trần `1.500` ký tự/shard và gắn truy vết `100%` `[EV-xxx]`.
- **Đã loại:** (1) Đánh giá cảm tính dựa trên tên 12 vai trò mà không kiểm chứng skill/logic thực trong Paperclip — dễ đánh giá quá cao độ chín các vai trò `cmo`/`cfo`/`ceo`; (2) Viết code sửa `tdq_domains.py` hay thêm pack mặc định ngay trong request này — trái lựa chọn `2a` (`work_kind=investigate`).

## 3b. Năng lực & công cụ

Chép nguyên từ brief mục `### Năng lực dùng được`. Ưu tiên MCP-First: với `search_marketplace`, kiểm kết quả thực trả về từ catalog thay vì bịa tên plugin hay MCP server không tồn tại.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-status`, `tdq-setup`, `tdq-check-status`, `tdq-lean`, `tdq-checkportable` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành workflow TDQ (`full` + `investigate` + `ultra`) |
| `search_marketplace` (tool tích hợp) | `built-in` | DÙNG | Tra cứu plugin/MCP/skill ngoài tương ứng cho từng vai trò theo lựa chọn `3c` |
| Đã xét 40+ skill khác (`tdq-browser-research`, `tdq-browser-test`, Google Workspace, Gemini API, `a11y-debugging`, `generative_ui`, `plugin`…) | `user/plugin/built-in` | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình kiểm chứng 4 giả thuyết và lập ma trận đề xuất đi qua 4 bước:

- **Từng bước xử lý (Step-by-step Execution Logic):**
  1. **Bước 1 — Khảo sát song song `S1` (12 vai trò Paperclip vs lõi TDQ) và `S2` (điểm gãy hạ tầng pack/routing/Rust):** `S1` trích xuất định nghĩa thật của 12 vai trò trong Paperclip (`constants.ts`, `teams-catalog`, `skills-catalog`, `server/src/`) và ánh xạ sang 4 pack + 8 agent + 12 skill TDQ. `S2` đọc sâu `tdq_domains.py`, `skill_router.py`, `edit_gate.py`, `pre_tool_use.rs`, `build_portable.py` và chạy mô phỏng chỉ đọc (trong bộ nhớ hoặc thư mục tạm ngoài repo) để đo tỷ lệ hòa điểm khi tăng từ 4 lên 12 pack.
  2. **Bước 2 — Khảo sát `S3` (hệ sinh thái Skill/MCP ngoài theo `3c` & ranh giới bảo mật):** Rà soát các công cụ đã cài sẵn trong môi trường + gọi `search_marketplace` theo từng nhóm ngành còn thiếu (`designer`, `cmo`, `cfo`, `pm`, `security`, `devops`, `ceo`), kiểm tra cơ chế `mcp_policy.py` và `tdq_paperclip_bridge.py` để xác định ranh giới tích hợp an toàn.
  3. **Bước 3 — Tổng hợp `S4`, hợp nhất `evidence.jsonl` và soạn báo cáo 2 tầng:** Chạy `tdq_team.py evidence merge`, dựng phụ lục `role-domain-matrix-and-roadmap.md` phân 12 vai trò vào đúng 3 tầng kèm bảng chấm điểm Giá trị/Độ khó/Rủi ro và lộ trình nâng cấp từng pha, sau đó viết bản thảo `docs/tdq/reports/<slug>.md`.
  4. **Bước 4 — Kiểm định `QC-I1..I4` mức `ultra` (`L1 → L4 → L2` + Red-Team độc lập):** Chạy script xác minh `100%` `[EV-xxx]` và `path:line`, giao `tdq-qc-tester` đọc đối chiếu nguyên văn mã nguồn và phản biện độc lập 4 giả thuyết `H1`–`H4`, chốt nhãn tin cậy rồi dựng và xác minh Archify HTML báo cáo.
- **Độ phức tạp & ngân sách tài nguyên:**
  - Số lượt công cụ: $O(K \cdot B)$ với $K = 4$ shard theo Tier 3 (`investigate-mode.md:34`), cảnh báo ở 12 lượt và trần cứng 20 lượt/shard; dừng sớm nếu 2 truy vấn liên tiếp rỗng.
  - Ngữ cảnh chính: $O(K)$ bản tóm tắt gọn (`<= 1.500` ký tự/shard); toàn bộ bảng chi tiết và trích đoạn nằm trên đĩa trong `docs/tdq/artifacts/<slug>/`.
- **Các ca góc hiểm cần xử lý phòng thủ:**
  - **Vai trò chỉ có tên enum mà chưa có logic thật trong Paperclip:** Không đánh đồng việc `AGENT_ROLES` có `"cmo"` hay `"cfo"` với việc Paperclip đã có sẵn workflow hoàn chỉnh cho ngành đó; phải kiểm chứng sự hiện diện của agent prompt/skill/tool thực tế.
  - **Mơ hồ giữa "Domain Pack định tuyến" và "Năng lực thực thi thật":** Tách bạch rõ phần Domain Pack chỉ điều phối lane/QC/khóa sửa code với phần thực thi cần skill hoặc MCP chuyên môn.
  - **Trùng từ khóa giữa 12 pack (`engineer` vs `cto` vs `devops` vs `qa`):** Phải kiểm chứng bằng kịch bản câu lệnh mẫu cụ thể trên thuật toán `_select_best_pack` hiện tại (`tdq_domains.py:224-242`), không suy đoán.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy xem một `Domain Pack` của TDQ giống như **bộ quy chế làm việc của một phòng ban** (quy định làm nhanh hay kỹ, ai được phép chạm vào mã nguồn, cần kiểm tra chất lượng mức nào), còn `Skill` và `MCP` giống như **dụng cụ chuyên môn trên bàn làm việc** (Figma cho thiết kế, công cụ kế toán cho tài chính, trình duyệt cho kiểm thử). Mở thêm phòng ban trên giấy rất nhanh, nhưng phòng ban đó chỉ làm được việc thật khi có cả quy chế đúng lẫn dụng cụ phù hợp.
- **Thuật ngữ dự án (Glossary):**
  - `Domain Pack`: File JSON mô tả cách TDQ điều phối một nhóm công việc (`work_kind`, `lane`, `muc_qc`, `escalate_on_code_edit`, từ khóa định tuyến và skill ưu tiên).
  - `Zero-Downgrade Lock`: Khóa một chiều trong cả Python và Rust ngăn một yêu cầu đang ở chế độ nghiên cứu/tài liệu tự ý sửa mã nguồn nếu chưa nâng cấp có kiểm soát.
  - `Tie Fallback`: Hành vi mặc định của bộ định tuyến từ khóa hiện tại — khi 2 pack cùng điểm cao nhất, hệ thống đẩy về `code-build`.
  - `Scoped-write`: Cơ chế giới hạn subagent nghiên cứu chỉ được ghi vào thư mục tài liệu của đúng request hiện tại.

## 4. Yêu cầu bắt buộc

- **Log service:** BỎ — Request này thuộc `work_kind=investigate`, không tạo hay sửa mã nguồn chạy được.
- **Không placeholder / không suy đoán không căn cứ:** Mọi khẳng định về 12 vai trò Paperclip, hạ tầng TDQ và plugin Marketplace đều phải có mã `[EV-xxx]` kèm nguồn thật (`path:line` hoặc kết quả công cụ ghi ra file bằng chứng); mọi nhận định suy luận phải gắn nhãn `Inferred`.
- **Chuẩn trình bày 2 tầng & trực quan:** Báo cáo chính và phụ lục đạt `doc_lint.py` exit `0` (gồm `R16`), kèm Archify HTML báo cáo đã xác minh `current`.
- **Bảo toàn mã nguồn tuyệt đối:** `0` file sửa ngoài `docs/` trên `TDQ-Workflow-Antigravity` và `0` thay đổi trên `C:/Users/admin/Documents/paperclip`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- Không chạm bất kỳ tầng mã nguồn nào (`scripts/`, `hooks/`, `plugins/`, `tools/`, `tests/`) vì request thuộc `work_kind=investigate`.
- Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi tài liệu sinh cho người dùng viết bằng tiếng Việt (`doc_lang=vi`).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Đồng nhất tên vai trò trong `AGENT_ROLES` với khả năng thực tế của Paperclip | Đề xuất mở rộng sai trọng tâm vào các vai trò ngay cả Paperclip cũng mới dựng khung rỗng | `S1` kiểm chứng tận gốc từng vai trò qua `teams-catalog`, `skills-catalog` và `server/src/` trước khi kết luận |
| Đề xuất plugin/MCP ngoài không tồn tại hoặc không có trên Marketplace | Lộ trình đề xuất không thực thi được trên Antigravity | `S3` chỉ liệt kê công cụ đã xác minh trong phiên hiện tại hoặc trả về trực tiếp từ `search_marketplace` |
| Bỏ sót điểm gãy ẩn ở bản Rust (`tdq-dispatch.exe`) khi đánh giá mở rộng pack | Khuyến nghị kiến trúc sai lệch giữa Python và Rust | `S2` kiểm chứng song song cả `scripts/tdq_domains.py` và `hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs` |
| Báo cáo nặng chi tiết kỹ thuật khiến người đọc khó nắm nhanh đề xuất | Trái mục tiêu báo cáo dễ hiểu và trực quan | Tách rạch ròi Tầng 1 (tóm tắt 10–15 giây + bảng phân tầng gọn + Archify HTML) và Tầng 2 (phụ lục + sổ `[EV]`) |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`ultra`** (`muc_qc=ultra`, lựa chọn `4c`). Áp dụng đầy đủ bộ kiểm `QC-I1..I4` kèm vòng kiểm chứng phản biện độc lập bởi `tdq-qc-tester` theo `investigate-mode.md:53-58`:

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | `QC-I1` Grounding tự động (`L1/L4`) | `100%` mã `[EV]` trong báo cáo và phụ lục tồn tại trong `evidence.jsonl`; `100%` dải `path:line` tồn tại thật trên đĩa; `0` placeholder | Chưa có (sinh ở `implement`) | Đối chiếu từng dòng lệch và cập nhật đúng nguồn thật |
| Q2 | `QC-I2` Đối chiếu nguyên văn (`L2`) | Các nhận định cốt lõi về 12 vai trò Paperclip, hạ tầng `tdq_domains`/`pre_tool_use.rs` và kết quả Marketplace khớp nguyên văn nguồn trên đĩa | — | Đọc lại nguồn gốc, sửa nhận định hoặc hạ nhãn tin cậy |
| Q3 | `QC-I3` Red-Team độc lập (`ultra` — `tdq-qc-tester`) | Subagent `tdq-qc-tester` độc lập phản biện đủ 4 giả thuyết `H1`–`H4`, kiểm tra phản ví dụ/ca hòa điểm và xác nhận không có nhận định bịa hoặc lệch phạm vi | — | Xử lý triệt để mọi phát hiện của `tdq-qc-tester` trong vòng sửa QC |
| Q4 | `QC-I4` Độ phủ 12 vai trò, nhãn tin cậy & `doc_lint` | Đủ 12/12 vai trò trong ma trận phân tầng 3 nhóm + đề xuất Skill/MCP + lộ trình; mọi phát hiện lớn có nhãn `Verified`/`Single-source`/`Inferred`; `doc_lint.py` exit `0` | — | Bổ sung vai trò/nhãn thiếu và sửa lỗi lint đến khi exit `0` |
| Q5 | Bảo toàn mã nguồn & Archify HTML báo cáo | `git -C C:/Users/admin/Documents/paperclip status --porcelain` sạch; `git diff --name-only dev -- scripts/ hooks/ plugins/ tools/ tests/` rỗng; `tdq_archify.py verify` trả `current` | `0` file code sửa trước khi chạy | Hoàn tác mọi thay đổi ngoài `docs/` và dựng lại Archify HTML |

**DoD:** Đủ 4 đầu ra tại §2, đạt `PASS` cả 5 cổng `Q1`–`Q5` (bao gồm biên bản xác nhận độc lập từ `tdq-qc-tester` ở mức `ultra`), trình bày 2 tầng dễ hiểu kèm Archify HTML `current`, trả lời rạch ròi khả năng mở rộng cho đủ 12/12 vai trò Paperclip kèm danh mục Skill/MCP ngoài đề xuất và lộ trình triển khai.

## 7. Câu hỏi còn mở

(Rỗng — toàn bộ 4 câu hỏi và tiêu chí đã được người dùng chốt dứt điểm ở vòng 1 trong `docs/tdq/brief/2026-11-27-1955-mo-rong-full-domain-paperclip.md`.)
