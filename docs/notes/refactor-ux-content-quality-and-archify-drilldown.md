# Ghi chú Kế hoạch Refactor: Nội dung Tự nhiên, Chất lượng Content & Archify Drill-Down 4 Tầng

- Ngày ghi chú: `2026-11-30`
- Trạng thái: Ghi chú phân tích và định hướng thiết kế (chưa triển khai code; dùng làm đầu vào mở Deep Path sau).
- Tài liệu chuẩn liên quan: [report-and-diagram-standard.md](report-and-diagram-standard.md)

> **Tóm tắt dễ hiểu:** Ghi chú này tổng hợp bốn vấn đề trải nghiệm gồm tài liệu quá kỹ thuật, nội dung thiếu chiều sâu và sơ đồ Archify chưa bấm xem chi tiết được. Bản phân tích chỉ rõ năm nguyên nhân trực tiếp trong mã nguồn. Từ đó đề xuất lộ trình refactor bốn trụ cột giúp cả người dùng lẫn dev dễ đọc, kiểm soát thuật toán và đi sâu từng luồng.

---

## 1. Bốn vấn đề thực tế cần giải quyết

1. **Spec và Plan quá nặng mã kỹ thuật:** Phần trình bày chứa dày đặc ký hiệu nội bộ, đường dẫn và mã lệnh khiến người dùng khó nắm bức tranh tổng thể khi duyệt.
2. **Report khó hiểu, phải nhắc viết lại tự nhiên:** Báo cáo hay gom dày thông số kỹ thuật khiến người dùng thường xuyên phải yêu cầu diễn đạt lại bằng ngôn từ đời thường.
3. **Sơ đồ Archify hiện tại ít tác dụng thực tế:**
   - Các node hiển thị sơ sài, chỉ có nhãn ngắn cụt.
   - Bấm vào node không hiển thị mô tả chi tiết (nó làm gì, dùng công nghệ gì, vào/ra ra sao).
   - Bấm vào node cấp cao không mở được luồng xử lý bên trong (ví dụ node *"Mã hóa dữ liệu"* cần bấm vào để xem từng bước chi tiết bên trong).
4. **Đúng pattern nhưng nội dung bên trong chưa chất lượng:** Tài liệu vượt qua bộ kiểm tra khuôn mẫu nhưng câu chữ bị nén cụt, chung chung, thiếu chiều sâu giải thích cho cả người dùng và dev.

---

## 2. Chẩn đoán `5` nguyên nhân gốc trong mã nguồn hiện tại

| # | Nguyên nhân gốc | Vị trí trong mã nguồn | Tác động thực tế |
|---|---|---|---|
| 1 | **Giới hạn dòng/từ ép nén sai chỗ** | `skills/tdq-qc-report/references/report-template.md:56` (`8–16` dòng chat), `skills/tdq-plan/references/plan-template.md:6`, `scripts/doc_lint.py:647` (`35` dòng cho `8` trường kỹ thuật) | Agent phải nén `5–10` ý vào một dòng kiểu điện báo thay vì diễn đạt rõ nghĩa; phần hướng dẫn chất lượng viết bị cắt ngắn do ép ngân sách token. |
| 2 | **Lỗ hổng tách câu bỏ lọt "tường chữ"** | `scripts/doc_lint.py:151` (`SENTENCE_SPLIT` tách theo cả dấu `;`) và phạm vi hẹp của `R16` (chỉ kiểm 1 đoạn callout đầu trang) | Gạch đầu dòng dài hơn `150` từ nối nhau bằng `;` và dày đặc backtick (ví dụ dòng `8` và `11` ở `docs/tdq/reports/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md`) vẫn qua `doc_lint` với `0` lỗi. |
| 3 | **Kiểm tra hình thức thay vì chất lượng ngữ nghĩa** | `scripts/doc_lint.py` (`R15`, `R16`) và `scripts/archify_portal.py:941` (`summary = ne.get("summary") or title`) | Chỉ kiểm tra có mặt nhãn/tiêu đề nên câu tóm tắt sáo rỗng vẫn đạt; node Archify thiếu mô tả tự lấy lại tiêu đề làm mô tả mà không báo lỗi. |
| 4 | **Trộn chung vùng đọc của Con người với vùng của Máy** | `skills/tdq-spec/references/spec-template.md`, `skills/tdq-plan/references/plan-template.md` | Các trường cho parser/agent (`§2b`, `e10m`, `Consumes/Produces`, `ANTI-2`) xen lẫn vào phần duyệt khiến người dùng bị ngộp kỹ thuật. |
| 5 | **Archify mặc định dùng `--type explainer` phẳng** | `skills/tdq-spec/SKILL.md:17`, `skills/tdq-qc-report/SKILL.md:26`, `report-template.md:10` vs hạ tầng sẵn có ở `scripts/archify_portal.py:435-562` | Động cơ drill-down 4 tầng (`render_drilldown_standalone`) đã tồn tại nhưng không được kích hoạt mặc định; đồng thời thiếu `tech_stack`, `algorithm`, tab `Người dùng/Dev`, tab `Trước/Sau` và cổng chặn node sơ sài. |

---

## 3. Kiến trúc Refactor `4` Trụ cột

### 3.1. Sơ đồ tổng quan trước và sau refactor

```mermaid
flowchart LR
    req["Yêu cầu người dùng\n[Đầu vào]"]

    subgraph chat["Trụ cột 1: Chat Thân thiện + Mermaid"]
        direction TB
        c1["Trình bày tự nhiên không ép trần 8–16 dòng\n[ISO 24495-1 · Trước -> Sau -> Giá trị]"]
        c2["Chèn Mermaid cho Flow / Logic / Pipeline\n[Mỗi khối gồm Tên dễ hiểu + Công nghệ / Thuật toán]"]
        c1 --> c2
    end

    subgraph docs["Trụ cột 2: Tài liệu 2 Vùng Rõ Ràng"]
        direction TB
        d1["Vùng 1: Người dùng & Dev kiến trúc\n[Bài toán, Bảng Trước/Sau, Sơ đồ, Quyết định]"]
        d2["Vùng 2: Chi tiết thực thi & Kiểm chứng\n[File chạm, EARS, Lệnh test, Timing]"]
        d1 --> d2
    end

    subgraph archify["Trụ cột 3: Archify --type drilldown Mặc định"]
        direction TB
        a1["Canvas Trước / Sau tương tác offline\n[Badge Công nghệ + Nút 'Xem bước bên trong']"]
        a2["Ngăn kéo 2 chế độ: Người dùng | Dev\n[Giải thích tự nhiên vs Thuật toán, I/O, Code]"]
        a3["Drill-Down đa tầng (tối đa 4 cấp)\n[VD: Mã hóa -> Tạo Salt -> Argon2id -> AES-256-GCM]"]
        a1 --> a2
        a1 --> a3
    end

    gate["Trụ cột 4: Semantic Quality & Richness Gate\n[Gỡ limit sai chỗ + Chặn tường chữ ';', câu sáo rỗng, node rỗng]"]

    req --> chat
    req --> docs
    docs --> archify
    docs -.->|"doc_lint nâng cấp"| gate
    archify -.->|"Richness Gate"| gate
```

### 3.2. Chi tiết `4` trụ cột cần triển khai

#### Trụ cột 1 — Trình bày trong Chat thân thiện nhất có thể + Mermaid cho Flow/Logic
- Cập nhật `AGENTS.md`, `domain-deep-workflow.md` và bộ `skills/` (`tdq-spec`, `tdq-plan`, `tdq-qc-report`) áp dụng trực tiếp chuẩn từ [report-and-diagram-standard.md](report-and-diagram-standard.md).
- Mọi lượt trình bày Spec, Plan, Report trong chat bắt buộc mở bằng ngôn ngữ tự nhiên theo mạch **Trước → Sau → Lợi ích/Kết quả**, không đổ nguyên tường ký hiệu kỹ thuật lên chat.
- Bất cứ phần nào liên quan đến **luồng xử lý, kiến trúc, thuật toán hoặc pipeline** đều chèn sẵn sơ đồ **Mermaid ngay trong chat**:
  - Người dùng nhìn luồng để hiểu ngay hệ thống chạy thế nào.
  - Dev nhìn nhãn khối và mũi tên để nắm ngay **tên công nghệ, thuật toán, pipeline và dữ liệu vào/ra**.

#### Trụ cột 2 — Tách rõ 2 vùng trong Spec / Plan / Report
- Thiết kế lại `spec-template.md`, `plan-template.md` và `report-template.md` theo đúng thứ tự đọc từ tổng quan đến chi tiết:
  - **Vùng 1 (Cho Người dùng & Dev kiến trúc):** Tóm tắt dễ hiểu 30 giây, bảng Trước vs Sau nêu rõ thay đổi cụ thể, sơ đồ luồng/công nghệ, và lý do chọn phương án.
  - **Vùng 2 (Cho Dev triển khai & Agent/CI):** Danh sách tệp chạm, hợp đồng hàm, thuật toán chi tiết, tiêu chí EARS, lệnh kiểm chứng và bảng thời gian.

#### Trụ cột 3 — Chuyển mặc định Archify sang `--type drilldown` (Tương tác thực sự)
- Đổi lệnh render mặc định ở `tdq-spec`, `tdq-qc-report` và `report-template.md` từ `--type explainer` sang **`--type drilldown`** (xuất file HTML tự chứa chạy hoàn toàn offline).
- Nâng cấp `scripts/archify_portal.py`, `scripts/archify_registry.py` và `scripts/tdq_archify.py`:
  - **Hiển thị node giàu ngữ cảnh:** Mỗi khối hiện tên dễ hiểu, phụ đề ngắn, badge công nghệ (`tech_stack`), và chỉ báo rõ ràng nếu có tầng con (`▶ N bước bên trong`).
  - **Ngăn kéo chi tiết 2 chế độ (`Người dùng` ↔ `Dev`):**
    - Tab *Người dùng:* Mô tả tự nhiên khối làm gì, dữ liệu đi đâu, vì sao cần nó và cách xử lý khi gặp lỗi.
    - Tab *Dev:* Công nghệ sử dụng (`tech_stack`), tóm tắt thuật toán / pipeline (`algorithm`), hợp đồng Vào/Ra (`io_contract`), tác động phụ (`side_effects`) và dòng mã nguồn (`file:line`).
  - **Đi sâu đa tầng (tối đa 4 cấp):** Bấm vào node cấp cao (ví dụ *"Mã hóa dữ liệu"*) sẽ mở luồng con bên trong kèm thanh breadcrumb quay lại từng tầng và cơ chế chống lặp chu trình.
  - **Hỗ trợ chuyển đổi `Trước` / `Sau` (Before / After):** Chuyển nhanh giữa luồng cũ và luồng mới ngay trong cùng một trang Drill-Down HTML.

#### Trụ cột 4 — Gỡ nút thắt Limit & Khóa chất lượng Nội dung (Semantic Quality)
- **Gỡ giới hạn ép nén phản tác dụng:**
  - Bỏ trần cứng `8–16` dòng đối với phần trình bày trong chat (cho phép viết thoáng, chia mục, kèm bảng và sơ đồ Mermaid; chỉ giới hạn độ dày mỗi gạch đầu dòng để tránh tường chữ).
  - Rà lại trần token/dòng của các tệp template và skill hướng dẫn viết để giữ lại đủ quy chuẩn và ví dụ chất lượng, không cắt cụt thành khung rỗng.
- **Nâng cấp `doc_lint.py` kiểm định độ dễ hiểu thực chất:**
  - Bắt lỗi gạch đầu dòng quá dài nối bằng dấu `;` (không để `SENTENCE_SPLIT` bỏ lọt tường chữ `100+` từ ở phần người đọc).
  - Mở rộng kiểm tra mật độ thuật ngữ/backtick sang phần trình bày chính cho người dùng, không chỉ giới hạn ở một dòng callout đầu trang.
  - Cảnh báo các câu viết sáo rỗng, chung chung hoặc điền đối phó ở mục tóm tắt và mục giải thích kiến trúc.
- **Bổ sung `Richness Gate` cho Archify Drill-Down:**
  - Loại bỏ cơ chế tự điền âm thầm `summary = title`.
  - Bắt buộc mỗi node có mô tả tự nhiên đủ ý (`summary`, `what_goes_where`, `why_it_exists`) và thông tin kỹ thuật cho dev (`tech_stack` / `algorithm` hoặc `io_contract`).
  - Từ chối render nếu node cấp cao đại diện cho một quy trình phức hợp mà thiếu `sub_flow` chi tiết bên trong.

---

## 4. Phạm vi tệp dự kiến chạm khi mở Deep Path

- **Lõi Archify:** `plugins/tdq-workflow-agy/scripts/archify_portal.py`, `archify_registry.py`, `tdq_archify.py` (đồng bộ sang `scripts/` qua `sync_plugin_scripts.py`).
- **Bộ kiểm định chất lượng:** `plugins/tdq-workflow-agy/scripts/doc_lint.py` (đồng bộ sang `scripts/`).
- **Quy tắc, Skill & Template:** `plugins/tdq-workflow-agy/rules/AGENTS.md`, `domain-deep-workflow.md`, `skills/tdq-spec/`, `skills/tdq-plan/`, `skills/tdq-qc-report/` (và bản tương ứng ở root `skills/`).
- **Kiểm thử:** Viết unit test cho `doc_lint.py`, `archify_portal.py` và `archify_registry.py`. Bổ sung kiểm thử bấm thật qua Chrome DevTools MCP để xác minh ngăn kéo 2 tab, mở sub-flow ở node cấp cao và quay lui bằng breadcrumb.

## 5. Hai điểm cần chốt khi khởi động Deep Path

1. **Phạm vi Archify Drill-Down:** Áp dụng đồng loạt làm mặc định cho cả **Spec Preview**, **Report HTML** và nâng cấp tương thích với **Master Architecture Portal** (`docs/architecture/index.html`).
2. **Mức QC:** Chọn `full` (chạy trọn `pytest` + kiểm thử tương tác HTML thật trên Chrome MCP) hay `ultra` (bổ sung `tdq-qc-tester` và `tdq-reviewer` kiểm toán độc lập).
