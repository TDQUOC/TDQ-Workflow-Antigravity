# Shard 2 — Nghiên cứu Chuẩn Quốc tế, UX Writing & Điều khiển Giọng AI Đa nguồn

> Ngày: 2026-12-18 · Toàn bộ `24` nguồn trong `sources.jsonl` đều thuộc `Tier 1/2`, kiểm chứng sống `http_status == 200` (không có trang redirect rỗng) ngày 2026-12-18, bảo đảm **mỗi luận điểm ngoài kho có ít nhất `2` `origin` độc lập**.

## 1. Bốn trục chuẩn quốc tế đã đối chiếu (`>= 2` nguồn/luận điểm)

### Trục A — Plain Language & Cạm bẫy Đếm chữ Cơ học
- **`[Verified]` Luận điểm A1 (Bản chất Plain Language = Khả năng dùng được, không phải công thức đếm chữ):**
  - Nguồn 1 (`web:iplf-plainlanguage` `plainlanguage.com` & `web:dema-solutions` tổng quan kỹ thuật `ISO 24495-1:2023`): Chuẩn quốc tế định nghĩa rõ tài liệu dễ hiểu theo `4` nguyên tắc (**Relevant, Findable, Understandable, Usable**), bác bỏ việc đồng nhất "ngắn = dễ hiểu" và không dùng công thức đếm độ dài câu để đánh giá; đồng thời nêu rõ giới hạn chuẩn (`ISO 24495-1:2023` tập trung văn bản chữ, để WCAG/EN 301 549 lo phần truy cập kỹ thuật, còn `ISO 24495-2:2025` cho giao tiếp pháp lý).
  - Nguồn 2 (`web:us-digital-gov`, `Digital.gov`): Chia lộ trình chuẩn thành `4` bước: Nguyên tắc đối tượng -> Viết dễ hiểu -> Thiết kế bố cục dễ nhìn -> Kiểm thử thực tế với người đọc.
  - Nguồn 3 — **Chứng cứ bác bỏ công thức đếm chữ (`web:acl-anthology`, RANLP 2021 & `web:uk-gov-gds`)**: Nghiên cứu bình duyệt ACL RANLP 2021 chứng minh thước đo đếm từ/câu kiểu Flesch-Kincaid thất bại với người trưởng thành vì bỏ qua độ quen thuộc từ vựng và thiết kế thị giác; còn GOV.UK Clear Language cảnh báo danh từ hóa (`-ion/-ment`) là thủ phạm chính làm câu nặng nề dù ngắn chữ.
- **`[Verified]` Luận điểm A2 (Cả chuyên gia lẫn người mới đều chuộng ngôn ngữ rõ ràng, KHÔNG chuộng biệt ngữ rối):**
  - Nguồn 1 (`web:uk-gov-gds`, `clear-language/` + `right-tone/`): `80%` người đọc ưu tiên câu văn rõ ràng — và **người càng chuyên sâu, chủ đề càng phức tạp thì lại càng chuộng tiếng rõ ràng**; đồng thời đặt tông giọng *"brisk, but not terse; incisive, but remain human (not a faceless machine)"*, dùng ngôi thứ hai trực diện và tránh lời sáo *"please"*, *"please note"*.
  - Nguồn 2 (`web:google-dev`, Google Developer Style Guide): Viết rõ ràng, thân thiện giúp mọi độc giả toàn cầu tiếp thu nhanh không cần thuật ngữ rối rắm.

### Trục B — Đọc lướt, Kim tự tháp Ngược & Nghịch lý Newbie–Master
- **`[Verified]` Luận điểm B1 (79% người dùng quét mắt theo cấu trúc kết luận đi trước):**
  - Nguồn 1 (`web:nngroup`, How Users Read & Inverted Pyramid): `79%` người dùng quét mắt thay vì đọc từng chữ (`16%`); kết hợp viết **súc tích (`+58%`) + dễ quét (`+47%`) + khách quan (`+27%`)** tăng khả năng sử dụng **`+124%`**. Kim tự tháp ngược buộc câu đầu nêu ngay kết luận để người chỉ đọc 1 câu vẫn nắm trọn ý chính.
  - Nguồn 2 (`web:uk-ons`, UK ONS Service Manual): Chia kim tự tháp thành `3` tầng: (1) Thông tin bắt buộc, (2) Thông tin giúp hiểu sâu thêm, (3) Thông tin phụ trợ; đặt ý cốt lõi lên đầu mỗi đoạn (`frontloading`), giới hạn đoạn `<= 4` câu.
- **`[Verified]` Luận điểm B2 (Hiệu ứng Đảo ngược Chuyên môn `Expertise Reversal Effect`, ranh giới phản biện & lời giải Progressive Disclosure + Diátaxis):**
  - Nguồn 1 (`web:springer`, Kalyuga & Renkl 2010 `10.1007/s11251-009-9102-0` + tổng hợp lý thuyết trong `web:ncbi-pmc` `PMC12367772`): Chèn giải thích cầm tay chỉ việc và ví dụ dài ngay trong luồng chính giúp người mới, nhưng lại kích hoạt **Expertise Reversal Effect** làm tăng tải nhận thức ngoại lai và cản trở chuyên gia (Master).
  - Nguồn 2 (`web:arxiv`, ACM CHI '24 `2401.17163`, `n=30`): Chứng minh người mới cần khung dẫn dắt rõ để đánh giá đầu ra AI, trong khi chuyên gia tách việc nhỏ và thẩm định tốc độ cao.
  - **Chứng cứ phản biện có ranh giới (`web:ncbi-pmc`, Gorbunova et al. 2025 `PMC12367772`, `n=136`):** Thử nghiệm thực nghiệm phát hiện **khung định hướng ngắn + bảng thuật ngữ cốt lõi đặt TRƯỚC khi làm việc** (*concept map + brief glossary pre-training*) lại giúp **giảm tải nhận thức cho CẢ người mới lẫn nhóm có nền tảng cao (*"challenging the expected expertise reversal effect"*)**! Điều này phân tách sắc nét: **1 câu định khung súc tích ở đầu giúp cả hai phe; chỉ có lối giảng dài dòng xen giữa thân bài mới hại Master**.
  - **Cơ chế triển khai (`web:nngroup` Progressive Disclosure + `web:diataxis`):** Giữ bề mặt đầu tiên sạch sẽ tập trung ý chính cho cả Newbie lẫn Master, đẩy giải thích học thuật/chi tiết phụ sang lớp mở rộng.

### Trục C — Giọng nói Nhất quán nhưng Đổi Tông theo Bối cảnh (Voice vs Tone)
- **`[Verified]` Luận điểm C1 (Thân thiện là giọng "bạn đồng nghiệp am hiểu", KHÔNG phải từ sáo hay cộc lốc):**
  - Nguồn 1 (`web:microsoft-learn`, Microsoft Style Guide): `Warm and relaxed + Crisp and clear (scanning first, reading second) + Ready to lend a hand` — nhấn mạnh *nhiều ý hơn với ít từ hơn, giữ nhịp tự nhiên*.
  - Nguồn 2 (`web:google-dev`, Google Style Guide): Như *người bạn am hiểu*, nói tự nhiên nhưng súc tích (không viết dông dài như văn nói), **tránh từ gây tự ti cho người mới (`"đơn giản"`, `"rất dễ"`, `"nhanh thôi"`)**, tránh câu cộc lốc lẫn chấm than giả tạo.
  - Nguồn 3 (`web:mailchimp`, Mailchimp Style Guide + `web:uk-gov-gds` `right-tone`): Voice giữ ổn định *(nói thẳng, chân thành, biết dịch biệt ngữ)*, còn Tone đổi theo tâm trạng/tình huống người đọc; luôn đặt **sự rõ ràng lên trước hài hước**.

### Trục D — Điều khiển Giọng văn & Độ dài trên LLM Hiện đại (2025–2026)
- **`[Verified]` Luận điểm D1 (Định hình chi tiết theo bối cảnh thay lệnh `"be concise"` chung chung & bảo toàn an toàn khi có lỗi):**
  - Nguồn 1 (`web:anthropic-claude`, Output Styles live docs `v2.1.251..v2.1.269` + Opus 5 Guide `2026`): Chế độ `Concise` mở đầu bằng kết quả, trả lời câu hỏi đơn giản trong *một đến ba câu*, **nhưng tự động giữ nguyên toàn bộ nội dung khi có báo lỗi, test fail, cảnh báo bảo mật, thao tác phá hủy hoặc khi người dùng hỏi thêm**. Ngoài ra `Output styles` cảnh báo subagent chạy system prompt riêng nên không tự thừa hưởng style của cha.
  - Nguồn 2 (`web:openai`, OpenAI Voice Prompting Guide `2025-2026`): Thay cho lệnh `"hãy ngắn gọn"` chung chung, phải quy định rõ mức chi tiết cho từng tình huống *(trả lời thẳng, kết quả công cụ, xử lý sự cố, so sánh, hỏi leo thang)* và tách lời mở đầu thân thiện khỏi khối dữ liệu sâu.
  - **Nhận định riêng model (`[Inferred]`):** Tài liệu Anthropic ghi nhận riêng trên `Claude Opus 5` rằng tham số `effort` điều chỉnh độ nghĩ chứ không tự rút ngắn câu trả lời chat — cần kiểm chứng lại mỗi khi nâng cấp dòng model mới (mới có 1 `origin` `web:anthropic-claude`).
- **`[Verified]` Luận điểm D2 (Chống lây nhiễm văn phong & Giải thích lý do thắng lệnh cấm thô):**
  - Nguồn 1 (`web:nngroup`, ChatGPT and Tone + CARE `2024-05`): Chỉ dùng `1` tính từ (*"thân thiện"* / *"ngắn"*) tạo giọng giả hoặc gãy nhịp; kết hợp đa tín hiệu giọng và **mẫu ví dụ giao tiếp thật (`Examples`)** giúp AI bắt đúng giọng tự nhiên (dù `CARE` lưu ý viết prompt quá chi li cho việc đơn giản có thể tốn công hơn làm thẳng).
  - Nguồn 2 (`web:anthropic-claude`, Prompting Best Practices & `web:openai`, Voice Prompting + `web:arxiv` `2501.11613v2`): Giải thích *vì sao* giúp mô hình khái quát tốt hơn lệnh cấm khô (`NEVER ...`); đồng thời `2–3` ví dụ đa dạng giúp neo cấu trúc/giọng văn ổn định thay vì vô tình bắt chước giọng điện tín từ prompt hệ thống.

## 2. Mâu thuẫn Giữa các Nguồn Ngoài Kho (Tóm tắt cho Wave 2)

1. **Microcopy & trần độ dài cố định (`NNg CARE` giới hạn `<= 2` câu / `100` ký tự riêng cho *lỗi đăng nhập UI*; `UK ONS` `<= 4` câu/đoạn) vs Không cắt cụt an toàn (`Anthropic Output Styles`, `OpenAI Voice`, `ISO 24495-1`):** Áp trần đếm chữ của UI microcopy sang báo lỗi kỹ thuật/báo cáo hệ thống sẽ làm mất ngữ cảnh xử lý an toàn.
2. **Thân thiện, gần gũi (`Microsoft Warm`, `Mailchimp Empathy`) vs Tránh thừa & sắc nét (`NNg Concise +58%`, `Google` tránh nói dài, `GOV.UK right-tone` *"brisk, not terse; incisive, yet human"*):** Ấm áp quá đà thành rườm rà; súc tích quá tay lại biến thành lạnh như máy.
3. **Giảng giải giúp Newbie vs Đảo ngược Chuyên môn (`Kalyuga & Renkl 2010`) vs Khung định hướng giúp cả hai (`PMC12367772` 2025):** Hướng dẫn dài dòng xen ngang gây nhiễu cho Master, nhưng `1` câu mở đầu định khung rõ ngữ cảnh lại giảm tải cho cả hai nhóm.
