# Bộ Reference Templates & Ví dụ Trước → Sau Tiếng Việt (`5/5` Bối cảnh `1A`)

> Ngày: 2026-12-18 · Thuộc yêu cầu `2026-12-18-0500-research-friendly-concise-ai-presentation` · Đối tượng kép: **Newbie hiểu trong 5 giây**, **Master quét trong 3 giây mà không bị giảng giải dài dòng**.
> Quy ước bằng chứng: Mọi đoạn **Trước** trích trực tiếp từ tệp thật trong kho gắn `[Verified]`; các đoạn **Trước** minh họa hội thoại trực tiếp (`L0`, chuỗi tiến độ ghép ngữ cảnh, cổng duyệt tổng hợp) gắn `[Inferred]`. Mọi mẫu **Sau** là đề xuất thiết kế `[Inferred]` tuân thủ `<= 3` backtick/`100` từ ở Tầng 1 và không bọc backtick quanh số đếm thường.

---

## Bối cảnh 1 — `L0` Hỏi đáp Nhanh & Thao tác Nhỏ (`[Inferred]`)

### Khung mẫu tái sử dụng
- **Độ dài:** `1–3` câu trực tiếp (không cần tiêu đề lớn, không gắn chân trang `Muốn hiểu sâu thêm?` nếu câu trả lời đã trọn vẹn).
- **Cấu trúc:** `[Câu 1: Đáp án thẳng bằng tiếng thường] + [Câu 2 (nếu cần): Lý do ngắn] + [Câu 3 (nếu có bước tiếp): Đề xuất nhẹ nhàng].`

### Ví dụ Trước → Sau (`[Inferred]` từ văn phong nền `AGENTS.md` + dữ kiện `docs/tdq/reports/2026-12-16-0456...md`)
- **Tình huống:** Người dùng hỏi nhanh *"Sao vừa chạy kiểm thử thì macOS lại hiện popup hỏi mật khẩu Chrome vậy?"*
- **Trước (`[Inferred]` — ngắn nhưng cứng & đầy mã kỹ thuật):**
  > `IsolatedJob._private_environment()` cô lập `HOME` sang `<TDQ_TEST_JOB_ROOT>/workers/<worker>/home` không chứa `login.keychain-db`, trong khi `chromeVisualBrowserArgs()` chạy `--headless=new` thiếu `--use-mock-keychain` và `--password-store=basic` nên `SecurityAgent` dính `errSecNoDefaultKeychain (-25307)`. Chọn Hủy để đóng. Có muốn vá cờ vào `visual-check.mjs` không (`L0` <=2f)?
- **Sau (`[Inferred]` — thân thiện, tự nhiên, `3` câu ngắn gọn):**
  > Bạn cứ bấm **Hủy** để đóng hộp thoại đó — đây không phải lỗi máy bạn bị rò mật khẩu đâu. Lúc chạy kiểm thử tự động trong thư mục tạm trống, trình duyệt ngầm của Chrome không thấy kho lưu mật khẩu mặc định trên Mac nên hệ điều hành hỏi xin cấp mới. Nếu bạn muốn, mình có thể thêm ngay cờ bỏ qua hỏi mật khẩu tạm (mock keychain) để các lần chạy kiểm thử sau không còn bật thông báo này nữa.
- **Kiểm tra 2 đối tượng:**
  - *Newbie:* Trấn an ngay ở câu đầu, hiểu nguyên nhân bằng hình ảnh thư mục tạm trống và biết nút cần bấm (**Hủy**).
  - *Master:* Quét 2 giây thấy ngay 3 điểm mấu chốt (không phải lỗi bảo mật · thiếu cờ mock keychain trong thư mục tạm · sẵn sàng vá), không mất công đọc đường dẫn dài nếu chưa muốn sửa. *(Khi Master hỏi *"cho xem file và mã lỗi"*, mở ngay Layer 2b `visual-check.mjs`, `-25307`.)*

---

## Bối cảnh 2 — Cập nhật Tiến độ & Báo lỗi Kỹ thuật

### Khung mẫu tái sử dụng
- **Cập nhật tiến độ (`1–2` dòng):** Nói thẳng `[Đã xong X/Y việc chính] -> [Đang làm gì] -> [Còn lại gì]`, đổi mã task nội bộ thành tên việc có nghĩa.
- **Báo lỗi / Chặn quyền:** `[Chuyện gì vừa kẹt + tên tệp/lỗi cụ thể] + [Ảnh hưởng thật hoặc an toàn dữ liệu] + [1–2 cách xử lý rõ ràng]`. **Không giấu tên tệp lỗi và không cắt cụt chi tiết an toàn.**

### Ví dụ Trước → Sau (`[Verified]` mẫu thô từ `storage.rs:2754-2759` + `gate_guidance.json:111-114`; `[Inferred]` kịch bản ghép chat)
- **Trước (`[Verified]` trích nguyên văn khuôn mẫu trong mã nguồn):**
  - Nhịp tiến độ (`storage.rs:2754-2759`):
    > `[TDQ:PROGRESS] Tiến độ plan: đã xong {done}/{total} task, vừa xong ..., đang làm ..., đợt này phân/mở thêm {len} task (...), còn lại {rem} task.`
  - Thẻ chặn đường dẫn (`gate_guidance.json:111-114`, kết xuất qua `protocol.rs:843-844`):
    > `**[TDQ:VUNG]**`
    > `- **Chuyện gì:** Đường dẫn ghi nằm ngoài VÙNG FILE được cấp hoặc vào vùng khóa.`
    > `- **Vì sao:** Ranh giới vùng bảo vệ các nhánh song song không đè nhau và khóa file test.`
    > `- **Làm gì:** Chỉ sửa file trong VÙNG FILE; nếu cần thêm file hãy báo leader nới vùng.`
- **Sau (`[Inferred]` — gần gũi như đồng nghiệp báo lại, nêu rõ tên tệp & lỗi cho Master):**
  > Mình đã xong **2/5 bước** (thu thập đủ chuẩn quốc tế và đối chiếu mã nguồn), hiện đang tổng hợp bộ mẫu tiếng Việt và còn lại 3 bước kiểm định, xuất báo cáo.
  > *(Trường hợp chạm giới hạn sửa file):* Bước này cần sửa thêm `1` tệp kiểm thử hộp thoại Chrome (`tests/test_macos_chrome_keychain_guard.py`) vì thiếu ca kiểm tra biến môi trường rỗng, nhưng tệp này chưa nằm trong danh sách cho phép ban đầu. Mình chưa tự ý sửa để giữ an toàn phạm vi — bạn muốn mình ghi nhận ngoại lệ để vá tiếp ngay hay giữ nguyên phạm vi cũ để mình đổi hướng kiểm tra?
- **Kiểm tra 2 đối tượng:**
  - *Newbie:* Không thấy mã `[TDQ:PROGRESS]`, `[TDQ:VUNG]` hay cụm `"VÙNG FILE được cấp"`; hiểu ngay tiến độ và lý do dừng hỏi rất hợp lý.
  - *Master:* Thấy ngay tỷ lệ 2/5, đúng tên tệp phát sinh (`tests/test_macos_chrome_keychain_guard.py`) cùng nguyên nhân thiếu ca biến môi trường, và hai lựa chọn quyết định ngay.

---

## Bối cảnh 3 — Phỏng vấn Khám phá (`analyze`)

### Khung mẫu tái sử dụng
- **Mở đầu (`2–3` dòng):** Xác nhận gọn những gì trợ lý đã tự kiểm tra được (không xả thuật ngữ nội bộ `B3 Mirror`, `Bucket`, `A1..A5`).
- **Mỗi câu hỏi:** Câu hỏi ngắn -> Bảng 3 cột tự nhiên (`Lựa chọn | Điểm được | Điểm cần cân nhắc`) thay cho chữ cắt cụt `<= 15` từ/ô -> `1` dòng giải thích rõ **vì sao đề xuất** (nhất là với câu kỹ thuật/an toàn).
- **Chân câu hỏi:** Mời trả lời ngắn khớp đúng số câu (`1A 2A`) hoặc tự do theo ý mình.

### Ví dụ Trước → Sau (`[Verified]` mẫu khung `interview.md:41-53` & dữ kiện thật `docs/tdq/brief/2026-12-15-2334-sdd2-2lane-lech-governance.md:45,48,74`)
- **Trước (`[Verified]` trích thật từ 2 tệp nguồn):**
  - Khung bắt buộc trong `interview.md:41-53`:
    > `### Phỏng vấn khám phá — Vòng 1 (chưa khóa Spec)`
    > `- **Repo:** <1 dòng sự thật> · **B3 Mirror:** Lõi <mục tiêu>, bẫy <rủi ro 1, 2>.`
    > `| Lựa chọn | Được | Vỡ nếu | Ví dụ cụ thể |`
    > `> **Góc nhìn đề xuất:** **Vì sao đề xuất 1A:** <1 dòng> · **Chỉ chọn 1B nếu:** <1 điều kiện>.`
    > `Trả lời nhanh (1A 2 đúng 3 ...) hoặc tự do (từ Vòng 2 có thể gõ chốt mặc định).`
  - Mật độ thuật ngữ thực tế khi áp vào `brief/2026-12-15-2334...md:45,48,74`:
    > `Bucket 1 — Core Ask (Now): Phân tách rạch ròi 2 làn (scope_audit_warnings phi-chặn vào scope-warnings.jsonl... vs lech_spec chặn duyệt...) · Mặt CHỌN: Triển khai trọn gói cả 3 đợt (1A) · Q1 Phạm vi thực thi (1A trọn gói 3 đợt vs 1B chỉ đợt 1–2)`
- **Sau (`[Inferred]` — sáng rõ, giữ đủ 2 câu hỏi khớp `1A 2A`, không thuật ngữ nội bộ):**
  > Mình đã kiểm tra lịch sử các đợt chạy gần đây và thấy 18/20 cảnh báo chờ duyệt cuối pha chỉ là tệp phụ sinh ra lúc kiểm định, không phải lỗi thiết kế. Trước khi lên phương án sửa, mình cần bạn chốt giúp **2 điểm sau** để đi đúng ý bạn:
  >
  > **1. Đợt này bạn muốn xử lý gọn phần lọc cảnh báo hay làm đồng bộ luôn cả khâu sao lưu tệp lõi và kiểm tra lệnh?**
  > | Phương án | Điểm được | Điểm cần cân nhắc |
  > |---|---|---|
  > | **1A — Làm đồng bộ trọn gói (`Đề xuất`)** | Hết hẳn cảnh báo giả từ 18/20 xuống vài mục thật, đồng thời tự sao lưu nếu cần sửa tệp lõi | Khối lượng kiểm thử lớn hơn vì chạm cả hai bộ xử lý Rust và Python |
  > | **1B — Chỉ tách lọc cảnh báo trước** | Hoàn thành nhanh, ít thay đổi hệ thống | Khâu sao lưu tự động và rà lỗi lệnh từ lúc lập kế hoạch vẫn phải đợi đợt sau |
  > > **Vì sao đề xuất 1A:** Cả ba điểm nghẽn này đang gắn chặt với nhau ở cổng chốt cuối; làm một lần sẽ dứt điểm tình trạng phải rà tay lặp lại. Chọn **1B** nếu bạn chỉ muốn vá nhanh trong tuần này.
  >
  > **2. Sau khi sửa xong, bạn muốn kiểm thử trên máy nào?**
  > | Phương án | Điểm được | Điểm cần cân nhắc |
  > |---|---|---|
  > | **2A — Kiểm thử đủ trên Mac, Windows và Linux (`Đề xuất`)** | Đảm bảo không phát sinh lỗi phân biệt hoa thường hay đường dẫn khác hệ điều hành | Thêm vài phút chạy thử qua mạng nội bộ (nếu máy kia tắt sẽ tự lùi về chạy trên Mac) |
  > | **2B — Chỉ kiểm thử trên máy Mac hiện tại** | Chạy rất nhanh tại chỗ | Khó phát hiện sớm lỗi đường dẫn riêng trên Windows hoặc Linux |
  >
  > Bạn chỉ cần nhắn ngắn gọn kiểu **`1A 2A`** hoặc nói tự do theo ý bạn nhé.
- **Kiểm tra 2 đối tượng:**
  - *Newbie:* Không phải đoán `B3 Mirror`, `Bucket`, `scope_audit_warnings` hay `Mặt CHỌN`; thấy ngay con số 18/20 và lý do thực tế nên chọn `1A` và `2A`.
  - *Master:* Quét 3 giây nắm đủ 2 trục quyết định (`trọn gói Rust+Python vs lọc trước`, `3 HĐH vs Mac-only`) mà không mất công lọc chữ thừa.

---

## Bối cảnh 4 — Cổng Duyệt Spec / Plan

### Khung mẫu tái sử dụng
1. `1–2` câu BLUF: Chốt rõ kế hoạch sẽ tạo ra gì và mức độ an toàn/ảnh hưởng (ví dụ *"giữ nguyên mã nguồn"* hay *"chỉnh phần nào"*).
2. `1` sơ đồ Mermaid gọn bằng tiếng Việt tự nhiên (`0` mã ký hiệu nội bộ).
3. `3–4` đầu mục tóm tắt + chế độ chạy đề xuất (nói thẳng lý do) + quyền công cụ ngoài (nêu rõ tùy chọn `--no-preapprove` / `--exclude-op`).
4. `3–4` chủ đề mở rộng ngắn -> `---` -> Link đọc đầy đủ -> Câu hỏi chốt tự nhiên.

### Ví dụ Trước → Sau (`[Verified]` mẫu nhắc ở `gate_guidance.json:231-235` & `[Inferred]` dòng cổng thô tổng hợp từ CLI `plan`)
- **Trước (`[Verified]` nhắc chữ của `gate_guidance.json:231-235` + `[Inferred]` câu cổng duyệt nén lệnh CLI):**
  - `gate_guidance.json:231-235` (`PLAIN`):
    > `Vùng 1 và chat dùng ngôn ngữ đời thường (<=60 từ/ý, <=3 backtick/100 từ, 0 mã thô), chèn Mermaid cho luồng và đặt URL Tailscale/LAN kế bên mọi tệp .html/.md.`
  - Câu cổng duyệt thô (`[Inferred]`):
    > `Plan docs/tdq/plan/2026-12-18...md đã check-all errors=0, R16/R18 0 violations, team assign: 3 subagent 2 leader, tdq bench mo-phong T_team=58.0m vs T_main=60.0m, Mode thực thi: subagent, protected op: mcp:tdq-workflow-agy_tavily-primary. Mời duyệt hoặc --mode main / --exclude-op / --no-preapprove.`
- **Sau (`[Inferred]` — gọn, ấm, mạch lạc, giữ đủ tùy chọn kiểm soát cho Master):**
  > Bản kế hoạch nghiên cứu ba chặng đã kiểm tra xong không còn lỗi, hoàn toàn chỉ đọc và giữ nguyên toàn bộ mã nguồn hiện tại của hệ thống.
  >
  > ```mermaid
  > flowchart LR
  >   C1["Chặng 1: Soi nguyên nhân nội bộ song song tìm chuẩn quốc tế"] --> C2["Chặng 2: Bộ luật kép và 5 mẫu tiếng Việt"]
  >   C2 --> C3["Chặng 3: Kiểm định độc lập và báo cáo trong chat"]
  > ```
  > - **Chia việc hợp lý:** Tách kiểm toán mã nguồn và tìm chuẩn quốc tế chạy song song, sau đó kiểm định độc lập mức cao nhất trước khi báo cáo.
  > - **Chế độ chạy đề xuất (`subagent`):** Chạy phối hợp song song nhanh hơn nhẹ (58 phút mô phỏng so với 60 phút chạy một luồng) và giữ ngữ cảnh chính gọn hơn.
  > - **Quyền mở sẵn:** Chỉ xin phép trước quyền tìm tài liệu qua Tavily; bạn có thể giữ mặc định hoặc nhắn kèm `--no-preapprove` / `--exclude-op` nếu muốn tự duyệt từng lần.
  >
  > ### Muốn hiểu sâu thêm?
  > 1. **Cách chia 5 đầu việc qua 3 chặng** — xem rõ việc nào chạy song song và việc nào phải đợi nhau.
  > 2. **Tiêu chí kiểm định độc lập** — các chốt kiểm tra chống bịa nguồn và giữ sạch mã nguồn.
  > 3. **Danh sách 5 tài liệu sẽ xuất ra** — vị trí lưu và mục đích từng tài liệu.
  >
  > ---
  > - Kế hoạch chi tiết: `[link tệp] · [link trình duyệt]`
  >
  > Bạn nhắn **`duyệt`** để mình bắt đầu chạy theo chế độ nhóm đề xuất (hoặc nhắn **`duyệt --mode main`** nếu muốn chạy một luồng tuần tự).
- **Kiểm tra 2 đối tượng:**
  - *Newbie:* Thấy ngay luồng 3 chặng qua sơ đồ, hiểu ý nghĩa chênh 58 vs 60 phút và biết chính xác cần gõ chữ gì để tiếp tục.
  - *Master:* Nắm ngay cam kết 0 sửa code, cấu trúc song song, chế độ `subagent` + đầy đủ cờ kiểm soát (`--mode main`, `--no-preapprove`, `--exclude-op`) trong một lần quét mắt.

---

## Bối cảnh 5 — Báo cáo Tổng kết Cuối đợt (`report` & `investigate`)

### Khung mẫu tái sử dụng
1. **BLUF (`1–2` câu):** Kết quả cuối cùng đạt hay chưa, giải quyết được vấn đề gì cho người dùng (không bọc backtick quanh số đếm thường).
2. **Tóm tắt `3–4` điểm chính:** Dùng tiếng Việt chủ động, giữ tên công nghệ phổ biến, giữ mật độ backtick `<= 3/100` từ ở Tầng 1, và **tách cảnh báo phụ không chặn khỏi việc thật sự cần người dùng duyệt**.
3. **Giới hạn / Rủi ro còn lại (`TDQ-PRES-4`):** Nêu thẳng ngay trong phần chính, không giấu.
4. **`3–4` mục mở rộng + Link `file:///` song song URL Tailscale/nội bộ + Câu hỏi chốt nhẹ nhàng (`commit` hay `chưa`).**

### Ví dụ Trước → Sau (`[Verified]` trích nguyên văn từ `presentation-standards.md:91` và `docs/tdq/reports/2026-12-16-0456-fix-macos-chrome-keychain-popup.md:6,11`)
- **Trước (`[Verified]` — hai dạng lỗi thực tế trong kho):**
  - *Dạng 1 (`presentation-standards.md:91` — dội mã thô):*
    > `scripts/tdq_rust_cli.py:237-266 bị fallthrough DELEGATE_EXIT=20 sang target/release/tdq-dispatch trả {} rc=0; tdq_lsp.py check chạy doctor 2x mất 4.74s (rc=3); ROW_PLAN (state_cmd.rs:106) ép phase="mode" (+458.5s); R18 đụng Mặt LOẠI (16.7 bt/100w). Bạn muốn commit hay chưa?`
  - *Dạng 2 (`reports/2026-12-16-0456...md:6,11` — né backtick bằng cụm danh từ dịch chữ):*
    > `Đợt sửa này tự động gắn cặp cờ kho khóa giả lập trên hai đường thực thi trong kho mã... Bộ xuất báo cáo và bộ cô lập tiến trình kiểm thử tự tạo lớp bọc tạm có quyền thực thi riêng trên máy Mac để nạp cờ kho khóa giả lập, giữ nguyên kênh truyền lệnh ngầm và tự dọn sạch sau khi chạy xong.`
- **Sau (`[Inferred]` — sáng rõ cho Newbie, đậm đặc số liệu cho Master, đạt `0` backtick trên 100 từ ở phần chữ Tầng 1):**
  > Đã xử lý xong lỗi bật hộp thoại hỏi mật khẩu Chrome trên macOS khi chạy kiểm thử trong thư mục cô lập; toàn bộ bài chạy thật đều xanh sạch và không còn cảnh báo nào trong nhật ký hệ thống.
  >
  > - **Bịt hai điểm mở Chrome còn thiếu cờ miễn hỏi mật khẩu:** Bộ chạy kiểm thử và bộ xuất báo cáo HTML tự chèn tùy chọn bỏ qua hỏi mật khẩu hệ thống (mock keychain) trên máy Mac rồi dọn sạch tệp tạm ngay sau khi chạy xong, nên hộp thoại chặn màn hình không còn bật lên nữa.
  > - **Đồng bộ cho công cụ trình duyệt và bản cài tại máy:** Cả bộ gỡ lỗi Chrome (trên Mac và Linux) lẫn bản cài Archify trên máy đều được cập nhật cùng cơ chế, giữ nguyên hành vi Windows.
  > - **Kiểm chứng thực địa:** 140 bài kiểm thử Python (7 bài riêng Windows bỏ qua hợp lệ), 103 bài Node, 186 bài smoke E2E và 267 bài Rust đều đạt sạch; nhật ký macOS ghi nhận 0 lỗi chuỗi khóa -25307.
  > - **Lưu ý rõ (Giới hạn):** Sau khi đồng bộ, bạn có thể cần đăng nhập lại 1 lần ở profile trình duyệt gỡ lỗi; riêng kho Archify ngoài dự án vẫn giữ bản vá cục bộ trên máy này thay vì đẩy lên bản gốc.
  >
  > ### Muốn hiểu sâu thêm?
  > 1. **Chi tiết cơ chế chèn cờ tạm trên Mac** — xem đường đi chính xác giúp vừa qua được kiểm tra hệ thống mà không phá môi trường thật.
  > 2. **4 lỗi tích hợp đã phát hiện và vá ở vòng QC** — xem đội kiểm định độc lập bắt được điểm nào trước khi chốt xanh.
  > 3. **Toàn bộ bảng số liệu và nhật ký kiểm thử** — xem danh sách file đã sửa và kết quả từng bộ test.
  >
  > ---
  > - Báo cáo đầy đủ: `[link báo cáo .md] · [link xem HTML qua Tailscale]`
  >
  > Mọi thay đổi đang nằm gọn trên nhánh làm việc chờ bạn xem; bạn muốn mình **`commit`** luôn hay **`chưa`** (tạm giữ để soát thêm)?
- **Kiểm tra 2 đối tượng:**
  - *Newbie:* Hiểu ngay *"hết popup Chrome vì hệ thống tự dùng tùy chọn mock keychain và dọn sạch tệp tạm"*, biết cần đăng nhập lại 1 lần ở profile gỡ lỗi mà không phải đọc cụm *"cặp cờ kho khóa giả lập"* hay *"kênh truyền lệnh ngầm"*.
  - *Master:* Quét 3 giây thấy ngay con số kiểm chứng (140 Py / 103 Node / 186 E2E / 267 Rust), bằng chứng log macOS 0 lỗi -25307, giới hạn phạm vi, và đạt chuẩn `<= 3` backtick/100 từ (`0` cặp backtick trong toàn bộ văn xuôi Tầng 1 của phần Sau).
