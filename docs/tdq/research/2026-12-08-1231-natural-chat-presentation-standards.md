# Research — Chuẩn Trình bày Tự nhiên & Progressive Disclosure cho TDQ-Workflow (`2026-12-08-1231-natural-chat-presentation-standards`)

Ngày: 2026-12-08 · Slug: `2026-12-08-1231-natural-chat-presentation-standards`
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## 1. Phân tích nguyên nhân gốc trong TDQ-Workflow v2.4.0 (B1 Codebase)
1. **Khoảng trống giữa tài liệu trên đĩa và tin nhắn chat:** `R16` và `R18` (`scripts/doc_lint.py:1650-2191`, `doc_lint_cmd.rs:1706-2548`) chỉ kiểm tra tệp `.md` ở Zone 1 (`> **Tóm tắt dễ hiểu:**` và phần đầu), không kiểm tra hay chuẩn hóa cách **chuyển đổi từ Report/Spec/Plan kỹ thuật sang lời trình bày trong chat**.
2. **Chỉ dẫn hiện tại chỉ nêu lệnh cấm chung chung, thiếu quy trình chuyển đổi cho model yếu (`soul.md` Principle 3):**
   - `skills/tdq-qc-report/SKILL.md:28`, `skills/tdq-spec/SKILL.md:27`, `skills/tdq-plan/SKILL.md:26`, `skills/tdq-deep/SKILL.md:28` và `rules/domain-deep-workflow.md:28` chỉ yêu cầu *"User-First natural Before -> After summary, `0` raw paths/flags"* mà **không có**:
     - Bảng ánh xạ dịch thuật ngữ kỹ thuật -> ngôn ngữ tác động thực tế (VD: `DELEGATE_EXIT=20` -> "lỗi gọi nhầm bản build cũ"; `R18` -> "quy tắc giữ tóm tắt dễ đọc"; `CRLF/LF` -> "khác biệt ký tự xuống dòng giữa Windows và Mac").
     - Khuôn trình bày 3 tầng (Tóm tắt kết luận -> 3–5 nhóm vấn đề dễ hiểu -> Gợi ý mở rộng từng mục).
     - Ví dụ **RIGHT / WRONG** đối chiếu trực tiếp giữa 1 bản nháp "đậm thuật ngữ" và 1 bản "tự nhiên dễ hiểu".
3. **Thiếu cơ chế "Gợi ý mở rộng theo mục" (Expansion Menu):** Vì không có danh mục mục mở rộng chuẩn ở cuối tin nhắn, Agent thường cố nhồi toàn bộ chi tiết kỹ thuật (tên file, số dòng, mã lỗi, tên hàm) vào lượt trả lời đầu tiên để "không thiếu thông tin", khiến người dùng phải nhắn lại *"giải thích lại cho tự nhiên hơn dễ hiểu hơn"*.
4. **Cơ chế tự động hóa & kiểm chứng hiện có:**
   - `Stop` hook (`hooks/rust/tdq-dispatch/src/events/stop_streak.rs`) trên Antigravity v2.4.0 dùng `--deep-only` cho `implement`/`qc` và không nhận nguyên văn tin nhắn chat để sửa trực tiếp sau khi phát.
   - Tuy nhiên, ta có thể kiểm soát chất lượng **trước khi phát** ở 3 tầng bổ trợ:
     1. **Tầng Luật & Skill (`rules/` + `skills/` + 1 reference chuẩn mới `presentation-standards.md`):** Quy trình chuyển đổi tự động Report/Spec/Plan -> Chat tự nhiên 3 tầng + Bảng dịch thuật ngữ + Khuôn mục mở rộng ở cuối + ví dụ RIGHT/WRONG.
     2. **Tầng Template & Linter (`doc_lint.py` / `doc_lint_cmd.rs` + `report-template.md`):** Hỗ trợ kiểm tra Zone 1 chặt hơn (chặn mã nội bộ kiểu `R14`/`R18`, tên cột kỹ thuật, `snake_case` không có `()`, mã lối tắt chưa dịch) và tùy chọn lệnh kiểm tra bản nháp chat (`tdq lint --chat` hoặc mục `## Chủ đề mở rộng` trong Report/Spec/Plan).
     3. **Tầng Cổng kết pha (`tdq finish` / `ROW_REPORT` / `ROW_SPEC` / `ROW_PLAN`):** Nhắc khung trình bày tự nhiên + gợi ý mục mở rộng ngay tại bước trình bày cuối pha (`quick`, `spec`, `plan`, `report`, `investigate`).

## 2. Nguồn nghiên cứu chuẩn quốc tế (B2 External Research)

### Truy vấn 1 — ISO 24495-1:2023 (Plain Language Standard)
- Nguồn:
  - https://dema-solutions.com/en/iso-24495-1-plain-language-standard
  - https://narratology.co.uk/plain-language-iso-24495-narratology
  - https://translationcert.com/iso-24495
- Kết luận hành động cho TDQ:
  - Ngôn ngữ tự nhiên không chỉ là "câu ngắn", mà phải đạt đủ **4 trụ cột ISO 24495-1**:
    1. **Relevant (Đúng nhu cầu ra quyết định):** Bắt đầu bằng điều người dùng cần biết để quyết định ngay (xong chưa, ổn chưa, vướng gì lớn nhất).
    2. **Findable (Dễ quét mắt):** Chia tối đa 3–5 nhóm ý lớn với tiêu đề rõ ràng và 1 sơ đồ luồng tự nhiên.
    3. **Understandable (Hiểu ngay không cần tra từ điển code):** Định nghĩa/dịch mọi thuật ngữ kỹ thuật sang *hệ quả thực tế*; không bỏ sót điều kiện rủi ro quan trọng.
    4. **Usable (Dùng được ngay):** Chốt bằng hành động rõ ràng (duyệt / chọn hướng / nhắn số mục để xem sâu).

### Truy vấn 2 — BLUF & Barbara Minto Pyramid Principle & Inverted Pyramid
- Nguồn:
  - https://whatisbluf.com
  - https://mortaljobs.com/skills/minto-pyramid-principle
  - https://github.com/viktorbezdek/skillstack/blob/main/communication/skills/structured-writing/SKILL.md
- Kết luận hành động cho TDQ:
  - **BLUF (Bottom Line Up Front):** Mở đầu tin nhắn bằng 1–2 câu kết luận tự đủ nghĩa (`<= 35` từ/câu) — đọc xong 30 giây là nắm được câu trả lời.
  - **Minto Pyramid (MECE):** Gom toàn bộ phát hiện kỹ thuật thành **3–5 nhóm chủ đề không chồng chéo**, sắp xếp theo mức độ tác động giảm dần (từ vấn đề lớn nhất / nên làm trước nhất).
  - **Technical-to-Impact Translation:** Mỗi ý đi theo cấu trúc *Chuyện gì đang xảy ra (đời thường) → Tác động thật (con số cụ thể như phút/lần/%) → Hướng xử lý*.

### Truy vấn 3 — Progressive Disclosure trong UX & Conversational AI
- Nguồn:
  - https://www.orbix.studio/blogs/progressive-disclosure-in-ux (Nielsen Norman Group — Jakob Nielsen)
  - https://bytebridge.medium.com/progressive-disclosure-for-mcps-12b327844be7 (Springer & Whittaker — *Occasioned Explanation*)
  - https://callsphere.ai/blog/progressive-disclosure-agent-interactions-right-information-right-time (3-Layer Response Model)
  - https://aiuxplayground.com/glossary/progressive-disclosure
  - https://www.lazarev.agency/articles/chatbot-design-best-practices
- Kết luận hành động cho TDQ:
  - **Mô hình 3 Tầng (Three-Layer Progressive Disclosure):**
    - **Tầng 1 — Tóm tắt tự nhiên mặc định trong Chat:** Kết luận thẳng (BLUF) + Sơ đồ luồng trực quan + 3–5 nhóm ý chính bằng lời đời thường (không nhồi code/đường dẫn/cờ lệnh) + không giấu cảnh báo rủi ro/hạn chế quan trọng (*never hide high-stakes warnings*).
    - **Tầng 2 — Khối "Muốn hiểu sâu thêm" ở cuối tin nhắn (Information Scent & Occasioned Explanation):** Liệt kê **3–5 mục đánh số rõ ràng** (`1`, `2`, `3`…) với nhãn gợi mở cụ thể (mỗi mục ghi rõ *xem thêm sẽ biết gì*), kết thúc bằng lời mời ngắn gọn để user chỉ cần nhắn số/tên mục là Agent giải thích sâu ngay.
    - **Tầng 3 — Hồ sơ kỹ thuật đầy đủ:** Liên kết `file:///` + URL Tailscale/LAN tới Report Zone 2, Archify HTML 4 tầng, QC, Spec/Plan cho lúc cần đối chiếu mã nguồn/số dòng.
  - **Luật chặn phản tác dụng:** Tối đa 4–5 mục mở rộng (tránh menu quá dài), không ẩn rủi ro bảo mật/dữ liệu/phạm vi loại trừ vào tầng 2.

## 3. Đề xuất Bộ Chuẩn Trình Bày TDQ (6 Tiêu chuẩn Cốt lõi — `TDQ-PRES`)
1. **Chuẩn 1 — BLUF mở đầu (`<= 2` câu kết luận thẳng):** Trả lời ngay câu hỏi/kết quả chính trước khi đi vào giải thích.
2. **Chuẩn 2 — Dịch Thuật Ngữ Sang Tác Động (Zero-Jargon Layer 1):** Trong lời giải thích chính ở chat và Zone 1, cấm thả trần đường dẫn file, tên hàm/biến (`snake_case`/`camelCase`), mã cờ (`--flag`), mã lỗi/mã luật nội bộ (`DELEGATE_EXIT=20`, `R14`/`R18`, `§3b`) — phải dịch sang ngôn ngữ đời thường kèm con số tác động thật (phút, giây, tỷ lệ %, số lần). Giữ tên công nghệ quen thuộc (Python, Rust, Git, Chrome, Tailscale, Mermaid).
3. **Chuẩn 3 — Gom nhóm MECE + Trực quan hóa:** Tối đa 3–5 nhóm ý lớn, mỗi ý 1–3 câu ngắn (`<= 35` từ/câu), có 1 sơ đồ Mermaid bằng lời Việt tự nhiên khi trình bày luồng/so sánh Trước → Sau.
4. **Chuẩn 4 — Không giấu rủi ro & giới hạn:** Các giới hạn, bước bỏ qua (như bỏ qua LSP) hoặc rủi ro ảnh hưởng quyết định luôn hiện rõ bằng lời dễ hiểu ngay ở Tầng 1.
5. **Chuẩn 5 — Khối Mở Rộng Theo Mục (Progressive Expansion Footer):** Cuối mọi lượt trình bày dài (`quick`, `spec`, `plan`, `report`, `investigate`, hoặc giải thích kiến trúc phức tạp), luôn có khối **"Muốn hiểu sâu thêm?"** gồm **3–5 mục đánh số** cụ thể (gắn với nội dung vừa trình bày) để user chỉ cần nhắn số mục (VD: *"mục 2"*, *"1 và 3"*) là Agent bung chi tiết theo đúng tầng sâu user muốn (dễ hiểu hơn nữa, hoặc đi thẳng vào mã nguồn/bằng chứng).
6. **Chuẩn 6 — Tầng Hồ Sơ Kỹ Thuật Song Song:** Kèm đường dẫn `file:///` và URL Tailscale/LAN cho tệp chi tiết + Archify HTML ngay bên dưới, tách biệt khỏi mạch đọc tự nhiên ở trên.
