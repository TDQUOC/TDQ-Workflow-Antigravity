# Chuẩn Report Ngôn từ Tự nhiên & Chuẩn Sơ đồ Hệ thống / Quy trình

- Ngày ghi chú: `2026-11-30`
- Phạm vi áp dụng: Báo cáo kỹ thuật, đặc tả, tài liệu tổng kết và sơ đồ kiến trúc / quy trình trong dự án `TDQ-Workflow-Antigravity`.

> **Tóm tắt dễ hiểu:** Một báo cáo hiệu quả giúp người mới đọc lướt trong 30 giây vẫn hiểu rõ mục đích và kết quả, đồng thời cho phép kỹ sư tra cứu đủ bằng chứng. Văn bản cần đi theo chuẩn ISO 24495-1 và kim tự tháp ngược ba tầng. Sơ đồ cần tách bạch cấu trúc hệ thống với quy trình chạy, tuân theo quy tắc thị giác sạch để nhìn 5 giây là hiểu.

---

## 1. Nền tảng thực nghiệm: Vì sao báo cáo & sơ đồ hay bị khó đọc?

1. **Hành vi đọc lướt chữ F (Nielsen Norman Group — NN/g):** Nghiên cứu theo dõi mắt trên hơn `500` người dùng chỉ ra người đọc tài liệu số hiếm khi đọc từng chữ. Mắt họ quét ngang ở đầu trang, quét ngắn hơn ở đoạn dưới, rồi trượt dọc sát lề trái để săn từ khóa ("F for Fast"). Mọi ý chính bị chôn cuối đoạn đều dễ bị bỏ qua.
2. **Lời nguyền tri thức (Curse of Knowledge — GDS / GOV.UK):** Chuyên gia thường mặc định người đọc đã biết sẵn bối cảnh và từ viết tắt nội bộ. Nghiên cứu Trudeau & GOV.UK cho thấy `80%` người đọc ưu tiên ngôn ngữ tự nhiên. Chủ đề càng phức tạp, ngay cả chuyên gia càng cần văn phong giản dị vì họ ít thời gian nhất.
3. **Quá tải trí nhớ làm việc (Cognitive Load Theory):** Trí nhớ ngắn hạn chỉ xử lý hiệu quả khoảng `5–9` cụm thông tin cùng lúc. Một câu nhồi quá nhiều thuật ngữ hoặc sơ đồ có `40` khối cắt chéo sẽ làm người đọc kiệt sức khi giải mã hình thức thay vì hiểu nội dung.

---

## 2. Chuẩn Report hiệu quả, ngắn gọn & thân thiện người mới

### 2.1. Bốn trụ cột quốc tế ISO 24495-1:2023 (Plain Language)

Chuẩn quốc tế **ISO 24495-1** đánh giá văn bản dựa trên kết quả thực tế ở người đọc thay vì đếm âm tiết máy móc:

| Trụ cột | Câu hỏi kiểm chứng | Cách áp dụng trong Report |
|---|---|---|
| **1. Relevant (Đúng nhu cầu)** | Người đọc có thực sự cần thông tin này để hiểu hoặc quyết định không? | Bỏ mở bài rào đón và nhật ký thử-sai lan man; chỉ giữ kết luận cùng bằng chứng cốt lõi. |
| **2. Findable (Dễ tìm thấy)** | Nhìn lướt 5 giây có tìm ngay được mục mình cần không? | Dùng tiêu đề mô tả rõ ý, đặt từ khóa ở đầu dòng (front-loading), tách bảng ngắn và đề mục rõ. |
| **3. Understandable (Dễ hiểu ngay)** | Người mới không biết code có hiểu mục đích và kết quả ở lần đọc đầu không? | Viết câu ngắn `<= 20–25` từ, dùng thể chủ động, giải nghĩa từ chuyên môn ngay lần đầu xuất hiện. |
| **4. Usable (Dùng được ngay)** | Đọc xong có biết việc gì đã xong, giới hạn gì và bước kế tiếp là gì không? | Chốt rõ trạng thái hoàn thành, các giới hạn còn lại và hành động đề xuất nếu cần duyệt. |

### 2.2. Cấu trúc Minto Pyramid + SCQA + Mở dần 3 tầng (Progressive Disclosure)

Khi phân tích hãy đi từ dưới lên, nhưng khi viết báo cáo hãy trình bày **từ trên xuống** (kết luận trước, bằng chứng sau):

- **Nhịp mở đầu SCQA (3–4 câu):**
  - **S (Situation — Tình huống):** Hệ thống hiện tại đang làm gì?
  - **C (Complication — Vấn đề):** Nút thắt, lỗi hoặc nhu cầu phát sinh là gì?
  - **Q (Question — Câu hỏi):** Cần giải quyết bài toán nào?
  - **A (Answer — BLUF):** Đã làm gì và kết quả thực tế ra sao? *(Đặt ngay đầu tài liệu)*
- **Ba tầng đọc cho nhiều nhóm đối tượng:**
  - **Tầng 1 (15–30 giây — Người mới / Quản lý):** Tóm tắt ngắn theo mạch **Trước → Sau → Giá trị mang lại**. Tránh nhồi tên hàm, đường dẫn hay cờ lệnh.
  - **Tầng 2 (1–2 phút — Team / Reviewer):** Bảng so sánh Trước vs Sau, sơ đồ tổng quan và tóm tắt phạm vi đã kiểm chứng.
  - **Tầng 3 (Tra cứu sâu — Kỹ sư / Audit):** Số liệu đo kiểm, lệnh thực thi, mã SHA, danh sách tệp chạm và giới hạn kỹ thuật.

### 2.3. Chống 6 lỗi văn phong máy móc (GOV.UK & Google Developer Docs Style)

| Lỗi thường gặp | Ví dụ viết kiểu máy móc (Tránh) | Cách viết tự nhiên, thân thiện (Chuẩn) |
|---|---|---|
| **1. Danh từ hóa động từ** | *"Việc thực thi kiểm định cấu hình cần có sự xác nhận của người dùng."* | *"Hệ thống cần bạn xác nhận trước khi áp dụng cấu hình mới."* |
| **2. Lạm dụng thể bị động** | *"Lỗi timeout đã được phát hiện và cấu hình socket đã được điều chỉnh."* | *"Mình phát hiện lỗi timeout trên macOS và chuyển socket tạm về `/tmp` để sửa."* |
| **3. Chôn ý chính cuối câu** | *"Sau khi chạy 3 đợt kiểm toán trên 4 nhánh, độ trễ giảm từ 1,3 giây còn 118 ms."* | *"Độ trễ giảm hơn 10 lần (1,3 giây → 118 ms) sau khi hoàn tất 3 đợt tối ưu."* |
| **4. Nhồi nhiều mệnh đề** | Câu 50+ từ gộp điều kiện chính cùng hàng loạt ngoại lệ `trừ khi...`. | Tách `1` câu quy tắc chính, liệt kê từng ngoại lệ bằng gạch đầu dòng ngắn. |
| **5. Quăng ký hiệu không giải thích** | *"Đã vá `shell_guard_v2` tránh bypass `mcp-policy.json` qua pipe."* | *"Đã khóa lỗ hổng ở cổng kiểm tra lệnh (`shell_guard_v2`), ngăn tự ý sửa tệp quyền MCP."* |
| **6. Dấu gạch chéo / tường dấu `·`** | *"Đã fix/update/verify các module A · B · C · D · E."* | Chia nhóm rõ ràng, mỗi ý một gạch đầu dòng có từ khóa in đậm ở đầu. |

### 2.4. Khuôn mẫu Report 4 phần sẵn dùng

```markdown
# Báo cáo: [Tên việc bằng ngôn ngữ đời thường, nói rõ kết quả]

> **Tóm tắt dễ hiểu:** [Câu 1: Vấn đề trước đây]. [Câu 2: Thay đổi chính đã làm]. [Câu 3: Kết quả đo được và trạng thái sẵn sàng].

## 1. Trước khi làm — Vấn đề là gì?
- [3–4 gạch đầu dòng nêu hạn chế ở góc nhìn người dùng hoặc vận hành]

## 2. Sau khi làm — Hệ thống hoạt động mới ra sao?
[Chèn 1 sơ đồ Trước → Sau hoặc sơ đồ tổng quan <= 7 khối]

| Hạng mục | Trước đây | Hiện tại | Giá trị mang lại |
|---|---|---|---|
| ... | ... | ... | ... |

## 3. Đã kiểm tra gì & Kết quả thực tế?
- **Phạm vi kiểm tra:** [Các tầng test / môi trường thật đã chạy]
- **Kết quả:** [Đạt / Chưa đạt kèm số liệu trung thực]

## 4. Giới hạn còn lại & Bước tiếp theo
- [Nêu thẳng phần ngoài phạm vi, rủi ro đã biết hoặc bước cần xác nhận]

<details>
<summary>Chi tiết kỹ thuật cho người review (tệp chạm, lệnh kiểm chứng, mã commit)</summary>
...
</details>
```

---

## 3. Chuẩn Report Graph (Sơ đồ Hệ thống & Quy trình)

### 3.1. Ma trận chọn đúng loại sơ đồ

Quy tắc quan trọng nhất là **không trộn kiến trúc hệ thống (tĩnh) với quy trình theo thời gian (động) trên cùng một hình**:

| Mục tiêu trình bày | Chuẩn sơ đồ nên dùng | Đối tượng đọc chính | Công cụ Diagrams-as-Code |
|---|---|---|---|
| **Hệ thống là gì, ai dùng, nối với bên ngoài nào?** | **C4 Level 1 — System Context** | Người mới, Quản lý, Khách hàng, Dev | Mermaid, D2, Structurizr, Archify |
| **Bên trong gồm các khối chạy độc lập nào?** | **C4 Level 2 — Container** | Tech Lead, Dev, DevOps | Mermaid (`C4Container`), D2, Archify |
| **Bên trong 1 khối chia thành module nào?** | **C4 Level 3 — Component** | Dev làm trực tiếp trên khối đó | Mermaid, PlantUML, Archify drill-down |
| **Luồng công việc có rẽ nhánh điều kiện / bàn giao vai trò?** | **Flowchart (`LR`/`TD`)** hoặc **Swimlane** | Mọi đối tượng, BA, Vận hành | Mermaid (`flowchart`), Archify `@workflow` |
| **Ai gọi ai theo đúng thứ tự thời gian?** | **UML Sequence Diagram** | Dev, QA, Architect | Mermaid (`sequenceDiagram`), PlantUML, D2 |
| **Vòng đời chuyển trạng thái của đối tượng/request?** | **UML State Diagram** | BA, Dev, QA | Mermaid (`stateDiagram-v2`), PlantUML |
| **Quy trình nghiệp vụ đa phòng ban / tự động hóa?** | **BPMN 2.0** | BA, Quản lý quy trình | bpmn.io, Camunda Modeler |

### 3.2. Quy tắc "Tự giải thích trong 5 giây" (Simon Brown — C4 Notation)

Một sơ đồ tốt phải giúp người đọc tự hiểu mà không cần tác giả giải thích miệng:

1. **Cấu trúc nhãn hộp 4 thành phần:**
   - **Tên rõ ràng:** Dùng tên nghiệp vụ/khối dễ hiểu (không dùng tên thư mục chung chung như `utils` hay `helpers`).
   - **Loại khối:** Ghi trong ngoặc như `[Người dùng]`, `[Ứng dụng Web]`, `[Dịch vụ API]`, `[Cơ sở dữ liệu]`, `[Hệ thống ngoài]`.
   - **Công nghệ (từ mức Container trở xuống):** Ví dụ `[Rust CLI]`, `[PostgreSQL]`, `[React]`.
   - **Mô tả 1 câu ngắn:** Tóm gọn đúng trách nhiệm chính của khối.
2. **Luật đường nối và mũi tên:**
   - **Không bao giờ vẽ mũi tên trơn.** Luôn gắn nhãn động từ + giao thức nếu cần (ví dụ: *"Gửi yêu cầu tìm kiếm (JSON-RPC)"*).
   - **Nét liền (`-->`)** cho gọi đồng bộ / luồng chính; **nét đứt (`-.->`)** cho sự kiện bất đồng bộ / hàng đợi / nhánh tùy chọn.
   - **Một chiều chảy duy nhất:** Trái → Phải (`LR`) hoặc Trên → Dưới (`TD`). Tác nhân đặt ở đầu; lưu trữ/đầu ra đặt ở cuối.
3. **Ranh giới & Chú giải (Legend):**
   - Đóng khung nét đứt nhạt để tách rõ **"Hệ thống của mình"** với **"Dịch vụ bên ngoài"**.
   - Kèm chú giải `2–4` dòng khi sử dụng màu sắc hoặc hình dạng mang ý nghĩa riêng.

### 3.3. Bốn nguyên tắc thị giác (Gestalt + Tufte + WCAG 2.2)

- **4 định luật Gestalt:**
  - *Proximity (Gần nhau):* Đặt sát các khối thuộc cùng tầng hoặc chạy chung cụm.
  - *Similarity (Đồng dạng):* Khối cùng loại dùng chung hình dạng và màu sắc.
  - *Enclosure (Bao đóng):* Dùng khung nền nhạt gom nhóm các thành phần chung ranh giới.
  - *Continuity (Liên tục):* Căn thẳng hàng theo chiều đọc để giảm đường nối cắt chéo.
- **Tỷ lệ Data-Ink (Edward Tufte):** Bỏ bóng đổ 3D, viền quá dày và icon lặp thừa. Giữ viền/đường nối ở màu xám dịu để tên khối và luồng chính nổi bật nhất.
- **Giới hạn mật độ (`5–9` khối / màn hình):** Quá `10–12` khối thì tách thành 1 sơ đồ Tổng quan và các sơ đồ con drill-down.
- **Màu chức năng & An toàn người mù màu (WCAG 2.2):**
  - Giới hạn `3–4` màu mang nghĩa chức năng, không tô màu cầu vồng trang trí.
  - Tương phản chữ trên nền tối thiểu `4.5:1` (chữ thường) và `3:1` (chữ lớn / viền khối).
  - Không chỉ dựa vào cặp **Đỏ / Xanh lá** (`~8%` nam giới khó phân biệt); ưu tiên **Xanh dương / Cam** hoặc kết hợp thêm nhãn chữ (`[PASS]`, `[FAIL]`) và kiểu nét.

### 3.4. Năm sai lầm cần tránh khi vẽ sơ đồ hệ thống

1. Nhầm **Container** trong C4 với Docker Container (C4 Container là mọi khối chạy/lưu trữ độc lập như Web App, API, DB, CLI).
2. Trộn nhiều mức trừu tượng (đặt Người dùng cạnh tên hàm hoặc cột SQL trên cùng một sơ đồ).
3. Vẽ cấu trúc thư mục (`src/`, `utils/`, `helpers/`) thay cho kiến trúc thành phần có trách nhiệm rõ.
4. Vẽ tay sơ đồ cấp Code (C4 Level 4) vì sẽ lỗi thời rất nhanh; chỉ nên sinh tự động khi thật cần.
5. Xuất ảnh tĩnh rời rạc không lưu nguồn văn bản (**Diagrams-as-Code** như Mermaid, D2, Archify giúp quản lý cùng Git và kiểm tra độ tươi `stale`).

---

## 4. Ví dụ mẫu sơ đồ đạt chuẩn

### Mẫu A — Sơ đồ Cấu trúc (C4 thu gọn, rõ ranh giới hệ thống)

```mermaid
flowchart LR
    user["Người dùng\n[Tác nhân]\nGửi yêu cầu và duyệt kết quả"]

    subgraph system["Hệ thống Báo cáo Tự động (Bên trong hệ thống)"]
        direction LR
        collector["Bộ thu thập\n[CLI Service]\nĐọc trạng thái và số liệu kiểm thử"]
        writer["Bộ tổng hợp 3 tầng\n[Report Engine]\nSinh văn bản tự nhiên và bảng đối chiếu"]
        grapher["Bộ vẽ sơ đồ\n[Diagrams-as-Code]\nKết xuất HTML/SVG từ nguồn văn bản"]
    end

    repo[("Kho mã nguồn & Tài liệu\n[Git Repository]\nLưu báo cáo và lịch sử phiên bản")]

    user -->|"1. Khởi chạy yêu cầu"| collector
    collector -->|"2. Truyền dữ liệu đã đo (JSON)"| writer
    collector -.->|"2b. Quét cấu trúc AST (Tùy chọn)"| grapher
    writer -->|"3. Lưu báo cáo Markdown"| repo
    grapher -->|"4. Gắn sơ đồ tương tác"| repo
    repo -->|"5. Hiển thị bản tóm tắt dễ đọc"| user
```

### Mẫu B — Sơ đồ Quy trình theo thứ tự thời gian (Sequence Diagram)

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Agent as Trợ lý Kỹ thuật
    participant Lint as Bộ kiểm tra Chuẩn
    participant Repo as Kho Git

    User->>Agent: Yêu cầu tạo báo cáo tổng kết
    Agent->>Agent: Tổng hợp 3 tầng (BLUF + Trước/Sau + Chi tiết)
    Agent->>Lint: Kiểm tra câu ngắn, ngôn ngữ tự nhiên, độ tươi sơ đồ
    alt Đạt chuẩn (0 vi phạm)
        Lint-->>Agent: Hợp lệ (PASS)
        Agent->>Repo: Lưu báo cáo và sơ đồ HTML
        Agent-->>User: Trình bày tóm tắt 30 giây kèm liên kết
    else Còn lỗi khó đọc / sơ đồ cũ
        Lint-->>Agent: Trả về danh sách lỗi cần tách câu hoặc làm mới
        Agent->>Agent: Tự chỉnh sửa lại cho tới khi đạt chuẩn
    end
```

---

## 5. Checklist kiểm định 10 điểm trước khi xuất bản

**Văn bản (Report):**
1. Đọc riêng `3` câu đầu tiên, người mới có hiểu ngay *đây là gì và kết quả ra sao* không?
2. Kết luận và thay đổi chính có nằm trên cùng, còn chi tiết kỹ thuật đã đẩy xuống phần phụ chưa?
3. Câu tóm tắt có giữ mức `<= 25` từ, viết chủ động và mỗi đoạn mang đúng `1` ý chính không?
4. Đã giải nghĩa từ viết tắt nội bộ và tránh rải dày ký hiệu code ở phần tóm tắt chưa?
5. Mọi con số, kết quả kiểm thử và giới hạn còn lại có đúng thực tế đo được không?

**Sơ đồ (Report Graph):**
6. Sơ đồ chỉ tập trung **Cấu trúc (C4)** hoặc **Quy trình (Flow/Sequence/State)**, không trộn cấp trừu tượng?
7. Số khối `<= 9` mỗi màn hình (hoặc đã tách drill-down) và luồng chảy gọn theo `1` chiều duy nhất?
8. Mọi hộp đều nói rõ vai trò, mọi mũi tên đều có nhãn động từ, phân biệt nét liền vs nét đứt?
9. Chỉ dùng `3–4` màu có chức năng, không rác 3D/icon thừa, tương phản `>= 4.5:1` và an toàn người mù màu?
10. Nguồn sơ đồ được lưu dạng text (**Diagrams-as-Code**) cùng Git để tránh lệch so với mã nguồn?

---

## 6. Liên hệ áp dụng trong `TDQ-Workflow-Antigravity`

- **Lớp văn bản:** Áp dụng trực tiếp cùng khối `> **Tóm tắt dễ hiểu:**` và luật `R16` trong `scripts/doc_lint.py` (giới hạn câu tóm tắt `<= 35` từ, mật độ backtick `<= 6/100` từ, không tường dấu `·`).
- **Lớp sơ đồ:** Kết hợp với động cơ `Archify` (`docs/tdq/reports/<slug>.html` cho góc nhìn Trước/Sau và `docs/architecture/index.html` cho Master Map drill-down kèm kiểm tra độ tươi `status=current|stale`).
