# BRIEF — Phân tích và nghiên cứu các cơ hội tích hợp thêm vào Rust để tối ưu TDQ-Workflow

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> okay bây giờ mở reqeust phân tích và resreach giúp tôi trong tdq-workflow có thể tích hợp gì thêm vào rustt để tối ưu hơn không và trả ra report đề xuất cho tôi

**Đọc hiểu ban đầu:**
- **Mục tiêu:** Khảo sát toàn bộ kiến trúc `TDQ-Workflow-Antigravity` hiện tại (tầng hooks Python/Rust `tdq-dispatch`, tầng `scripts/` CLI, tầng đóng gói/kiểm định/tìm kiếm) để tìm ra các điểm nóng hiệu năng, cold-path còn phải spawn Python, và các module/tính năng có giá trị cao nhất nếu chuyển hoặc tích hợp thêm vào Rust; sau đó xuất báo cáo đề xuất có thứ tự ưu tiên, lợi ích đo được và phân tích rủi ro/trade-off.
- **Phạm vi:** Nghiên cứu, đo đạc thực tế trên mã nguồn hiện hành (chỉ đọc, không sửa mã nguồn trừ khi người dùng chủ động nâng cấp sang `build`), kết xuất báo cáo đề xuất chi tiết (Markdown + Archify HTML).
- **Chưa rõ (sẽ chốt ở vòng phỏng vấn sau khi chọn pipeline):** Trọng tâm tối ưu ưu tiên (giảm độ trễ từng hook call / bỏ hẳn cold-path Python / tăng tốc CLI như `doc_lint`/`i18n_check`/`tdq_ccr`/`tdq_test` / giảm footprint binary đa nền tảng), phạm vi kiến trúc chấp nhận được (mở rộng crate `tdq-dispatch` duy nhất hay tách binary CLI Rust mới, giới hạn crate bên thứ 3 và giới hạn CI multi-OS), và mức độ chi tiết benchmark mong muốn trong báo cáo.
- **Định tuyến sơ bộ:** `domain_id=research-rca` (`keyword_score=2`), `work_kind=investigate`, `loai_request=docs`.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-28: 42 skill trên đĩa (23 bản ghi nhóm `tdq-*` thuộc `plugin:tdq-workflow` và `plugin:tdq-workflow-agy`, 19 skill ngoài nhóm), cộng 28 skill built-in/plugin khác trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | mở request, khảo sát sơ bộ, phỏng vấn chốt phạm vi |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | viết spec nghiên cứu và cổng duyệt |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | lập kế hoạch các mũi điều tra và đo đạc |
| tdq-build | plugin:tdq-workflow-agy | NỀN | thực thi thu thập bằng chứng, QC-I1..I4 và xuất report |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | luật chung, investigate-mode, định dạng trình bày |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | kiểm tra hiện trạng 8 bậc công cụ tìm kiếm |
| tdq-status | plugin:tdq-workflow-agy | NỀN | theo dõi trạng thái pipeline |
| tdq-check-status | plugin:tdq-workflow-agy | NỀN | khôi phục phiên nếu gián đoạn |
| tdq-checkportable | plugin:tdq-workflow-agy | NỀN | kiểm chứng cấu trúc gói portable |
| tdq-lean | plugin:tdq-workflow-agy | NỀN | soi phình to, đánh giá trade-off khi chuyển mã sang Rust |
| tdq-browser-research | plugin:tdq-workflow-agy | NỀN | sẵn sàng tra cứu web nâng cao nếu cần |
| tdq-browser-test | plugin:tdq-workflow-agy | NỀN | kiểm thử giao diện nếu mở rộng phạm vi |
| Đã xét 47 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Hiện trạng kiến trúc & Bảng đối chiếu vùng chạm (Tam giác 3 chiều)

- **Lý do bỏ qua `scope-round` riêng:** Request thuộc `work_kind=investigate` (chỉ đọc và nghiên cứu, không sửa mã nguồn sản phẩm), theo `investigate-mode.md` giữ `analyze` ở mức nông và gom câu hỏi phạm vi + trọng tâm + `muc_qc` vào 1 vòng phỏng vấn duy nhất.
- **Hồ sơ kiến trúc (`docs/kien-truc.md`):** Đã đọc toàn bộ. Các bất biến bắt buộc phải tôn trọng khi đề xuất mở rộng Rust:
  1. `scripts/` không import `hooks/`; chỉ `tdq_state.py` (hoặc thẩm quyền ghi trạng thái được phê duyệt) ghi `docs/tdq/state.json`.
  2. Duy trì tương thích đa host (Google Antigravity + Claude Code portable), giữ Python fallback an toàn, không ép người dùng cài Rust toolchain.
  3. 23 mã nhắc AGY (`all_agy_codes`), `schema_version=6`, `TDQ_LOG=1/0`, và ngân sách release `APPROVED_RUNTIME_MODULES <= 161`.
  4. CI `.github/workflows/build-rust-hooks.yml` hiện đã build 4 target (`win32:x64`, `linux:x64-musl`, `darwin:arm64`, `darwin:x64`) với `Cargo.toml` chỉ ghim 4 crate (`serde 1.0`, `serde_json 1.0`, `regex 1.10`, `sha2 0.10`), kích thước binary `1.90–2.47 MB`.

| Vùng file chạm (chỉ đọc) | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `hooks/rust/tdq-dispatch/src/*.rs` (15 file, 7,415 LOC) | LSP (`start_lsp`, `find_references` `RouteOutcome` = 32 tham chiếu) + Grep | Lõi hybrid router hiện tại; chứa các nhánh `RouteOutcome::DelegatePython` ở `main.rs`, `pre_invocation.rs`, `pre_tool_use.rs`, `post_tool_use.rs`, `stop_streak.rs` |
| `plugins/tdq-workflow-agy/hooks.json` & `scripts/tdq_hook_launcher.mjs` | Grep + đọc trực tiếp | Antigravity đang gọi `node scripts/tdq_hook_launcher.mjs` trước khi spawn `tdq-dispatch.exe` (tạo tầng trung gian Node.js trên mọi hook call) |
| `hooks/hooks.json` & `hooks/scripts/*.py` (21 file, 6,162 LOC) | Grep + Graphify (`_common.py`, `stop_gate.py`, `search_gate.py`) | Claude Code hiện chạy 100% Python hooks, chưa nối `tdq-dispatch`; đồng thời làm đích cold-path fallback cho AGY |
| `scripts/*.py` (82 file, 57,383 LOC) | Grep + Graphify (`tdq_state.py`, `tdq_team.py`, `i18n_check.py`, `archify_registry.py`) | Tầng CLI chạy lặp dày đặc mỗi turn/phase (`tdq_state`, `tdq_timing`, `tdq_meta_gate`, `doc_lint`, `i18n_check`, `tdq_ccr`, `mcp_policy`, `tdq_domains`, `tdq_transcript`, `tdq_test`) |
| `.github/workflows/build-rust-hooks.yml` & `plugins/tdq-workflow-agy/bin/` | Grep + đọc trực tiếp | Kênh biên dịch & đóng gói binary Rust 4 nền tảng (cần cân nhắc kích thước gói và độ trễ CI khi thêm tính năng) |

### Số liệu đo sơ bộ (baseline thực tế trên máy Windows)

- `tdq-dispatch.exe` (`PreToolUse`, `route=hot`, `read_file`): `7.4–8.9 ms` wall-clock (`0.62 ms` nội bộ Rust).
- `tdq-dispatch.exe` (`PreToolUse`, `route=hot`, `run_command echo`): `15.7–17.5 ms` wall-clock (`7.88 ms` nội bộ Rust — cao hơn 12.7 lần so với nhánh `read_file`).
- `tdq-dispatch.exe` (`PreToolUse`, `route=cold` đẩy sang Python): `101.0 ms` median — chậm hơn gọi thẳng `dispatch.py` (`82.4 ms`) đúng `18.6 ms` do phí hai lần spawn.
- Các CLI Python nóng đo sơ bộ: `tdq_timing.py show` `21,556.6 ms` (~21.6 giây), `tdq_meta_gate.py` `291.4 ms`, `tdq_state.py get phase` `186.9 ms`, `tdq_domains.py route` `95.4 ms`, `mcp_policy.py check` `80.5 ms`, `i18n_check.py` (4 file) `77.3 ms`, `doc_lint.py` (1 report) `74.6 ms`.

### 4 giả thuyết kiểm chứng cho phase implement

- **H1 (Nút thắt launcher & cold-path tầng Hook):** Chi phí thực tế của mỗi hook call trên Antigravity và Claude Code chủ yếu đến từ lớp bọc `node tdq_hook_launcher.mjs`, các nhánh `RouteOutcome::DelegatePython` còn sót trong `tdq-dispatch`, và việc Claude Code chưa đi qua `tdq-dispatch`.
- **H2 (Điểm nghẽn nội bộ trong `tdq-dispatch`):** Sự chênh lệch `0.62 ms` vs `7.88 ms` giữa nhánh `read_file` và `run_command` xuất phát từ khởi tạo `Regex` chưa cache hoặc I/O lặp trong `pre_tool_use.rs` / `command_parser.rs`.
- **H3 (Lợi ích lớn từ chuyển nhóm CLI nóng/CPU sang Rust multi-call):** Một nhóm nhỏ CLI đọc/quét văn bản hoặc JSON lặp nhiều (`tdq_timing`, `tdq_transcript`, `tdq_state` fast-read, `doc_lint`, `i18n_check`, `tdq_ccr`, `tdq_meta_gate`, `tdq_domains`, `mcp_policy`, `search_rules`, `archify_registry`) chiếm phần lớn thời gian chờ CLI cộng dồn và có tỷ suất ROI chuyển sang Rust rất cao.
- **H4 (Ranh giới không nên chuyển sang Rust):** Các script điều phối git/worktree/template/eval/setup ít chạy hoặc giàu ngữ nghĩa linh hoạt (`tdq_setup`, `tdq_eval`, `tdq_archify` HTML template, `tdq_team` git orchestration, `tdq_state` write transitions phức tạp) nếu đưa sang Rust sẽ làm tăng mạnh chi phí bảo trì song song (parity drift) và kích thước binary vượt mức lợi ích.

### Kết luận kiến thức đã chốt

- **Phạm vi nghiên cứu:** Toàn diện cả 2 tầng — tầng hook (`tdq_hook_launcher.mjs`, `tdq-dispatch` cold-path & nội bộ, chuẩn hoá sang Claude Code) và tầng CLI (`scripts/*.py` chạy lặp cao/nặng tính toán).
- **Hướng kiến trúc binary:** So sánh định lượng hai phương án (gộp multi-call trong `tdq-dispatch` vs tách thêm binary CLI phụ) theo chi phí bảo trì, CI 4 nền tảng, tốc độ khởi chạy và kích thước rồi đưa ra khuyến nghị rõ ràng.
- **Ràng buộc tương thích & kích thước:** Giữ 100% tương thích hai host Google Antigravity và Claude Code, giữ Python fallback an toàn và không ép cài Rust toolchain; **không đặt trần cứng kích thước binary 4 MB** (chỉ đo thực tế và đánh giá trade-off phân phối/CI minh bạch).
- **Đầu ra kỳ vọng:** Báo cáo đề xuất hoàn chỉnh kèm benchmark đo trực tiếp trên máy Windows này, ma trận lợi ích/rủi ro phân theo Giỏ ưu tiên (Giỏ 1 / Giỏ 2 / Giỏ 3) và danh sách rõ các module nên giữ nguyên ở Python.
- **Mức QC đã chốt:** `full` (`QC-I1..I4` với bảng bằng chứng trên đĩa, số liệu thực đo, `doc_lint` và `Auto Meta-Gate`; không gọi vòng `tdq-qc-tester` độc lập).

### Lộ trình

| Bước/phase | CÓ-BỎ | Vì sao |
|---|---|---|
| analyze | CÓ | Khảo sát nông mã nguồn, đo baseline ban đầu và phỏng vấn chốt phạm vi với user |
| spec | CÓ | Chốt mục tiêu nghiên cứu, giả thuyết H1–H4, phương pháp đo, khung chấm điểm ROI và tiêu chí DoD |
| archify spec-preview | BỎ | Theo `investigate-mode.md`, request `work_kind=investigate` miễn pre-approval Archify preview và chỉ xuất Archify HTML 1 lần ở `report` |
| plan | CÓ | Chia 4 mũi điều tra độc lập (`no_worktree`, shard chứng cứ rời nhau) và bài kiểm chứng định lượng |
| implement (thu thập & đo đạc) | CÓ | Thực thi phân tích sâu 4 trục (Hook/Launcher, Rust nội bộ, CLI nóng/CPU, Đóng gói & CI + so sánh hệ sinh thái Rust), tổng hợp bản nháp báo cáo đề xuất |
| qc (`full`, `QC-I1..I4`) | CÓ | Đối chiếu 100% đường dẫn `file:line`, kiểm chứng lệnh benchmark thực, gán nhãn độ tin cậy, chạy `doc_lint` và `Auto Meta-Gate` |
| qc độc lập (`tdq-qc-tester`) | BỎ | User chọn `muc_qc=full` (không chạy vòng `ultra` độc lập) |
| report | CÓ | Hoàn thiện cặp `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` và Archify HTML + báo cáo đề xuất đầy đủ |

## Hỏi đáp

- **Q1 (Trọng tâm nghiên cứu):** Toàn diện cả hai tầng (A), chỉ tầng hook (B), hay chỉ tầng CLI (C)?
  **Trả lời:** `1a` — Toàn diện cả hai tầng (hook + CLI chạy lặp nhiều).
- **Q2 (Hướng đóng gói binary Rust):** So sánh cả hai phương án multi-call vs tách binary rồi đề xuất (A), cố định 1 binary (B), hay cố định tách binary (C)?
  **Trả lời:** `2a` — Đánh giá và so sánh cả hai hướng theo số liệu thực tế rồi đề xuất phương án tối ưu nhất.
- **Q3 (Ràng buộc kích thước binary, crate & tương thích):** Giữ tương thích 2 host + fallback Python + trần 4 MB (A), mở rộng crate > 4 MB (B), hay 2 kịch bản (C)?
  **Trả lời:** `3a ko cần set limit binary` — Giữ nguyên tương thích 2 host (Antigravity + Claude Code) và cơ chế fallback Python an toàn, không áp trần cứng kích thước binary 4 MB.
- **Q4 (Độ chi tiết báo cáo):** Hoàn chỉnh kèm benchmark thực đo, ma trận lợi ích/rủi ro theo Giỏ và danh sách giữ lại Python (A) hay rút gọn (B)?
  **Trả lời:** `4a` — Báo cáo hoàn chỉnh kèm benchmark thực đo trên máy này, ma trận lợi ích/rủi ro theo Giỏ ưu tiên và danh sách giữ lại ở Python.
- **Q5 (Mức QC — `muc_qc`):** `full` (A), `lite` (B), hay `ultra` (C)?
  **Trả lời:** `5a` — `full`.


