# SPEC — Rà soát chất lượng và tối ưu TDQ-Workflow-Antigravity v2.0.0

Ngày: 2026-11-29 · Bản: 1.1 · Brief: ../brief/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Phiên bản mới của quy trình đã chuyển sang kiến trúc riêng cho Antigravity. Tuy nhiên, hệ thống vẫn có thể tồn tại độ lệch đồng bộ, tham chiếu cũ, điểm nghẽn thực thi và dư địa tối ưu. Đợt kiểm tra này rà soát toàn diện cả mã nguồn, gói đóng gói lẫn bản cài cục bộ mà không sửa code, rồi xuất báo cáo xếp hạng ưu tiên.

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

- **Mục tiêu:** Đứng ở vai trò Chuyên gia Công nghệ & AI thực hiện 1 vòng kiểm toán kỹ thuật và tối ưu hóa đối với `TDQ-Workflow-Antigravity v2.0.0` (mã nguồn repo + gói đóng gói `plugins/tdq-workflow-agy` + bản cài local tại `~/.gemini/config/plugins/tdq-workflow-agy`), xuất danh sách Issue chất lượng và cơ hội Tối ưu có bằng chứng `path:line` và số đo thực tế.
- **Trong phạm vi:**
  - **Trục 1 — Runtime, Hook Rust, MCP & Installer:** Kiểm toán `hooks/rust/tdq-dispatch`, `tdq_mcp_launcher.mjs`, `mcp_policy.py`, `tdq_setup.py`, `tdq_setup_probe.mjs`, `tdq_archify.py`, `tdq_state.py`, `install.py`.
  - **Trục 2 — Đồng bộ 3 lớp, Tham chiếu chết & Mã dư đa-host:** So sánh `repo root` (`bin/`, `scripts/`, `skills/`, `tdq-config.json`) ↔ `plugins/tdq-workflow-agy/` ↔ `~/.gemini/config/plugins/tdq-workflow-agy`; quét tham chiếu gãy sau đợt cắt `-141k LOC`.
  - **Trục 3 — AI Harness, Prompt Engineering & Ngữ cảnh:** Đánh giá `AGENTS.md`, `domain-*.md`, 7 `lang-*.md`, 5 `SKILL.md`, 6 `references/*.md`, 4 `agents/*.md`, trần `3,500` token và thực hành Antigravity 2.0 native; rà soát việc thiếu **Approval UX Contract** trong các skill/rule (`tdq-spec`, `tdq-plan`, `tdq-qc-report`, `domain-deep-workflow.md`, `AGENTS.md`).
  - **Trục 4 — Kiểm thử, Hiệu năng & Trải nghiệm vận hành:** Rà soát bộ `tests/`, thời gian chạy, độ tin cậy `tdq_simulate_verify.py`, cảnh báo sai lệch phiên bản, quy trình đóng mở request, và lỗi UX cổng duyệt `ask_question` (agent bật giao diện duyệt kèm câu dẫn trống thay vì in nội dung Spec/Plan ra chat trước, ghi nhận từ ảnh chụp thực tế của người dùng) để đề xuất luật cứng luôn show nội dung Spec/Plan/Báo cáo đầy đủ kèm link ra chat trước khi bật giao diện duyệt.
- **NGOÀI phạm vi:**
  - Tuyệt đối không chỉnh sửa tệp mã nguồn, skill, hook, script, config hay binary nào ngoài thư mục `docs/tdq/`.
  - Không biên dịch lại binary Rust, không cài đè `install.py`, không chạm máy `haolt`, và không push lên `origin`.

## 1b. Lộ trình

Chép từ brief mục `### Lộ trình`. User duyệt spec là duyệt luôn lộ trình này.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Chỉ kiểm toán hệ thống nội bộ; đối chiếu kiến thức AGY 2.0 từ skill `antigravity-guide` và `agy-customizations` cài sẵn |
| Interview | BỎ | Yêu cầu rà soát chất lượng & tối ưu đã rõ; hỏi xác nhận mức QC ở cổng Spec |
| QC độc lập (`tdq-reviewer`) | CÓ | Mức `ultra`: phản biện Red-Team các phát hiện `P0`/`P1` và tối ưu chính để loại bỏ suy đoán sai |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Nhật ký bằng chứng gốc & snapshot thô | `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/evidence.jsonl` | Đủ `[EV-*]` gắn `path:line` / lệnh thật, `0` placeholder |
| 2 | Hồ sơ kiểm chứng Red-Team QC-I1..I4 | `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` | Mọi `P0`/`P1` được đối chiếu snapshot thô và gán nhãn tin cậy |
| 3 | Báo cáo tổng hợp Issue & Tối ưu | `docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` | `doc_lint.py` exit `0`, đủ 4 mục + danh sách xếp hạng |
| 4 | Báo cáo trực quan Archify HTML | `docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.html` | `tdq_archify.py verify` đạt `status=current` |

## 2b. Ranh giới module

BỎ — `Work kind: investigate` không sửa mã nguồn nên không chia ranh giới module sửa code; công việc chia thành 4 luồng đọc độc lập (Shard) ghi bằng chứng riêng vào `docs/tdq/artifacts/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2/`.

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Lưu ý: Theo luật `Work kind: investigate`, **bỏ qua Archify BA preview ở pha Spec**; HTML trực quan chỉ render cho báo cáo kết quả ở pha `report`.

```mermaid
flowchart LR
    P["Plan Shard+Merge"] --> S1["Shard 1: Rust Hooks MCP Setup"]
    P --> S2["Shard 2: Sync 3 lop & Dead Refs"]
    P --> S3["Shard 3: AI Harness & Prompts"]
    P --> S4["Shard 4: Tests Perf & DX"]
    S1 --> M["tdq_team.py evidence merge"]
    S2 --> M
    S3 --> M
    S4 --> M
    M --> R["Red-Team tdq-reviewer QC-I1..I4"]
    R --> Out["Bao cao + Archify HTML"]
```

| Khía cạnh | Hiện trạng (Trước rà soát) | Đầu ra kỳ vọng (Sau rà soát) |
|---|---|---|
| Đồng bộ & Tham chiếu | Đã thấy sơ bộ `bin/tdq-dispatch.exe` là `0.111.0` và nghi ngờ còn tham chiếu cũ sau `-141k LOC` | Kiểm kê đầy đủ 100% độ lệch 3 lớp và danh sách tham chiếu gãy kèm `path:line` |
| Chất lượng Runtime & Probe | Có dấu hiệu lệch giữa `tdq_setup_probe.mjs` (`archify: not_found`) và T5 | Xác định nguyên nhân gốc mọi lỗi runtime, lỗ hổng bảo mật hoặc fallback ngầm |
| Tối ưu AI & Hiệu năng | Nhiều tệp reference sát trần `3,500` token; chưa chấm điểm tổng thể prompt/harness | Bảng xếp hạng Issue (`P0`/`P1`/`P2`) + Tối ưu (`OPT-High`/`Med`/`Low`) rõ Effort & Impact |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra song song theo mô hình **4 Shard chuyên gia + Barrier Merge (`tdq_team.py evidence`) + Red-Team (`tdq-reviewer`)**, hoàn toàn không dùng worktree vì chỉ đọc code và xuất tài liệu.
- **Vì:** Mỗi trục (Rust/MCP, Sync/Dead-Code, AI Harness, Test/Perf) đòi hỏi lăng kính chuyên sâu khác nhau; tách shard giữ ngữ cảnh sạch, buộc ghi snapshot `raw/<ev_id>.txt` giúp QC-I2 đối chiếu không bỏ sót.
- **Đã loại:** Rà soát tuần tự trong 1 phiên đơn — vì đọc 50+ tệp Python/Rust/Markdown dễ tràn ngữ cảnh và dễ bỏ sót chéo giữa repo root, plugin và bản cài local.

## 3b. Năng lực & công cụ

Ưu tiên MCP-First: dùng công cụ LSP / `rg` / `tdq_setup.py` / `tdq_simulate_verify.py` ở chế độ chỉ-đọc (`TDQ_LOG=0`) trước khi đánh giá suy diễn.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | plugin:tdq-workflow-agy | NỀN | Khung điều phối pha `investigate` |
| `tdq-spec` | plugin:tdq-workflow-agy | NỀN | Chuẩn hóa Spec điều tra |
| `tdq-plan` | plugin:tdq-workflow-agy | NỀN | Lập kế hoạch shard không worktree |
| `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | QC-I1..I4 và xuất báo cáo |
| `tdq-explorer` | plugin:tdq-workflow-agy | DÙNG | Thực thi 4 shard đọc mã nguồn & thu bằng chứng |
| `tdq-reviewer` | plugin:tdq-workflow-agy | DÙNG | Phản biện Red-Team độc lập tại pha QC (`ultra`) |
| `antigravity-guide` | built-in | DÙNG | Đối chiếu thực hành chuẩn Antigravity 2.0 ở Shard 3 |
| `agy-customizations` | built-in | DÙNG | Kiểm chuẩn rules/skills/agents/plugins AGY 2.0 ở Shard 3 |
| Các skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình chấm điểm, gán nhãn và tổng hợp báo cáo:

- **Từng bước xử lý (Step-by-step Execution Logic)**:
  1. Bước 1 (Shard Fan-out): 4 shard chạy độc lập trên phạm vi được giao, trích nguyên văn đoạn mã hoặc output lệnh vào snapshot thô `raw/<ev_id>.txt` và ghi `.ev.jsonl`.
  2. Bước 2 (Evidence Merge): Gộp bằng chứng bằng `tdq_team.py evidence` thành `evidence.jsonl`, loại bỏ trùng lặp và chuẩn hóa mã `[EV-xxx]`.
  3. Bước 3 (Phân loại & Xếp hạng):
     - Nhóm **Quality Issues**: `P0 (Critical — sai lệch dữ liệu/an toàn/gãy luồng)`, `P1 (High — lỗi hành vi/fallback sai/độ trễ lớn)`, `P2 (Medium — mã dư/tài liệu lệch/tech debt)`.
     - Nhóm **Optimization Opportunities**: `OPT-High` (tác động lớn vào tốc độ/chất lượng AI, chi phí thấp-vừa), `OPT-Med`, `OPT-Low`.
  4. Bước 4 (Red-Team Counterfactual): `tdq-reviewer` kiểm lại mọi mục `P0`/`P1` và `OPT-High` trực tiếp trên snapshot thô; đánh dấu `Verified` | `Single-source` | `Inferred`, hạ mức hoặc loại bỏ các nhận định yếu chứng cứ.
- **Độ phức tạp & Ngân sách**:
  - Thời gian (Time Complexity): $O(F)$ quét theo số tệp mục tiêu (`88` tệp plugin + `scripts/` + `hooks/rust/` + `tests/`), chia 4 shard song song.
  - Không gian (Space Complexity): $O(E)$ bản ghi bằng chứng trong `docs/tdq/artifacts/<slug>/`.
- **Các ca góc hiểm (Edge Cases & Defensive Handling)**:
  - Nhầm giữa bản `repo root` và bản `local ~/.gemini/config/plugins/tdq-workflow-agy`: Bắt buộc ghi rõ đường dẫn tuyệt đối hoặc nhãn lớp trong mọi bằng chứng.
  - Ngộ nhận tham chiếu trong test/fixture là dead code: Chạy kiểm tra cross-reference trước khi kết luận tham chiếu gãy.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Giống một đợt "tổng kiểm định kỹ thuật (Technical Due Diligence)" gồm 4 thanh tra viên kiểm 4 khu vực độc lập và 1 kiểm toán viên phản biện lại toàn bộ biên bản trước khi trình lên giám đốc.
- **Thuật ngữ dự án (Glossary)**:
  - `3-Layer Drift`: Hiện tượng lệch phiên bản hoặc nội dung giữa 3 bản tồn tại song song (`repo root` · `plugins/tdq-workflow-agy/` · `~/.gemini/config/plugins/tdq-workflow-agy`).
  - `Shard+Merge`: Mô hình chia nhỏ điều tra ra nhiều luồng đọc rồi hợp nhất bằng chứng qua `tdq_team.py evidence`.
  - `QC-I1..I4`: Bộ 4 cổng kiểm định riêng cho request điều tra (đủ bằng chứng · khớp snapshot · phản biện ngược · nhãn tin cậy).

## 4. Yêu cầu bắt buộc

- Log service runtime: **BỎ** — request `investigate` không tạo hay chỉnh sửa mã chạy được ngoài `docs/tdq/`.
- Bảo toàn tuyệt đối working tree ngoài `docs/tdq/` (`git diff --name-only dev` chỉ chứa `docs/tdq/**` và tệp trạng thái do `tdq_state.py` quản lý).
- **Quy tắc hiển thị cổng duyệt ngay trong request này:** Tại mọi cổng duyệt (`spec`, `plan`, `commit`), bắt buộc in rõ nội dung Spec/Plan/Báo cáo kèm clickable link trực tiếp ra khung chat **trước** khi bật giao diện duyệt `ask_question` (tuyệt đối không để câu dẫn trống hay lời rào `"Let me present..."`).
- Mọi kết luận về lỗi hoặc cơ hội tối ưu phải gắn ít nhất 1 mã `[EV-*]` truy ngược được tới dòng code hoặc output lệnh đo thật.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ: không chạm dòng code sản phẩm nào — toàn bộ thao tác chỉ đọc và xuất tài liệu nghiên cứu/kiểm toán.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Đánh đồng bản cũ trong `git history` hoặc `tests/` là lỗi hiện tại | Báo cáo sai sự thật (false positive) | Chỉ tính các tệp đang active trên `dev` + bản cài local; qua vòng Red-Team lọc lại |
| Chạy lệnh kiểm tra làm sinh `.pyc` hoặc sửa `state.json` ở bản local | Gây nhiễu kết quả kiểm toán & bẩn cây thư mục | Luôn truyền `py -3 -B` và đọc bản local bằng chế độ chỉ-đọc |
| Số lượng issue/tối ưu dàn trải khó ra quyết định | Người dùng khó chọn việc cần làm trước | Nhóm theo Impact × Effort (`Quick Wins` vs `Strategic Refactors`) và chỉ giữ mục có bằng chứng |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | QC-I1: Toàn vẹn bằng chứng `[EV-*]` | 100% mã `[EV-*]` trong báo cáo có mặt trong `evidence.jsonl` với `path:line` hoặc lệnh thật, `0` placeholder | — | Bổ sung trích xuất hoặc rút bỏ nhận định thiếu bằng chứng |
| Q2 | QC-I2 & QC-I4: Đối chiếu snapshot thô & nhãn tin cậy | 100% phát hiện `P0`/`P1` và `OPT-High` khớp `raw/<ev_id>.txt` và gắn nhãn `Verified` \| `Single-source` \| `Inferred` | — | Hạ mức hoặc gắn nhãn `Unverified` nếu không tái hiện được |
| Q3 | QC-I3: Phản biện Red-Team độc lập (`ultra`) | `tdq-reviewer` kiểm chéo xong toàn bộ nhóm `P0`/`P1` & `OPT-High`, ghi biên bản vào `docs/tdq/qc/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md` | — | Giữ lại ghi chú phản biện ở mục giới hạn của báo cáo |
| Q4 | Phạm vi sạch & chuẩn tài liệu | `git diff --name-only dev` không có file ngoài `docs/`; `doc_lint.py` exit `0`; Archify HTML báo cáo đạt `status=current` | — | Hoàn tác mọi thay đổi ngoài `docs/` nếu phát hiện trước khi chốt |

DoD: Đạt trọn `Q1`–`Q4` (`QC-I1..I4 PASS`), không sửa tệp mã nguồn nào ngoài `docs/tdq/`, và bàn giao danh sách Issue + Tối ưu xếp hạng ưu tiên cho người dùng.

## 7. Câu hỏi còn mở

(Rỗng — không còn câu hỏi mở.)
