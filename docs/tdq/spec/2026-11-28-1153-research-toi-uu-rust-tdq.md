# SPEC — Phân tích và nghiên cứu tích hợp thêm vào Rust cho TDQ-Workflow

Ngày: 2026-11-28 · Bản: 1.0 · Brief: ../brief/2026-11-28-1153-research-toi-uu-rust-tdq.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Trước đây, tầng hook của Antigravity vẫn đi qua lớp bọc Node.js, nhiều nhánh đẩy ngược về Python, Claude Code chạy hoàn toàn bằng Python và vài lệnh CLI mất tới hơn 21 giây. Sau nghiên cứu này, ta sẽ có số liệu đo thực tế cả hai tầng, so sánh rõ phương án một binary hay hai binary và xếp hạng hạng mục nên đưa sang Rust. Kết quả là bản báo cáo đề xuất có bằng chứng kiểm chứng kèm sơ đồ kiến trúc để chọn triển khai các Giỏ hiệu quả nhất.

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

- **Mục tiêu:** Khảo sát định lượng toàn bộ bề mặt thực thi của `TDQ-Workflow-Antigravity` (tầng hook Rust/Python/Node và tầng 82 script CLI Python), kiểm chứng 4 giả thuyết hiệu năng H1–H4 bằng đo đạc trực tiếp trên máy Windows hiện tại, so sánh kiến trúc đóng gói binary Rust (multi-call 1 binary so với tách thêm binary CLI riêng), và xuất báo cáo đề xuất phân Giỏ 1/2/3 kèm danh sách các thành phần nên giữ lại ở Python.
- **Trong phạm vi:**
  - Phân tích sâu đường khởi chạy hook của Google Antigravity (`plugins/tdq-workflow-agy/hooks.json`, `scripts/tdq_hook_launcher.mjs`) và Claude Code (`hooks/hooks.json`).
  - Lập bản đồ toàn bộ các nhánh `RouteOutcome::DelegatePython` trong `hooks/rust/tdq-dispatch/src/` và đo chi phí nhánh nóng so với nhánh lạnh.
  - Khảo sát nội bộ crate `tdq-dispatch` (biên dịch `Regex`, đọc/ghi tệp, khoá tập tin, cấp phát bộ nhớ) để giải mã độ chênh nội bộ 0,62 ms so với 7,88 ms.
  - Đo hiệu năng thực tế và tần suất sử dụng của các nhóm CLI Python chính trong `scripts/` (đặc biệt giải mã nguyên nhân `tdq_timing.py show` mất ~21,6 giây, cùng các lệnh `tdq_state`, `tdq_meta_gate`, `doc_lint`, `i18n_check`, `tdq_ccr`, `tdq_transcript`, `mcp_policy`, `tdq_domains`, `search_rules`, `archify_registry`, `tdq_test`).
  - So sánh định lượng 2 hướng đóng gói binary (gộp multi-call trong `tdq-dispatch` so với tách thêm binary CLI riêng), không áp trần cứng dung lượng binary 4 MB nhưng vẫn báo cáo dung lượng ước tính, tác động CI 4 nền tảng (`.github/workflows/build-rust-hooks.yml`) và hệ sinh thái crate Rust.
  - Đánh giá rủi ro đồng bộ hai bản Rust/Python (parity drift), tính tương thích 2 host (Antigravity + Claude Code), giữ Python fallback an toàn, và chốt ranh giới những phần nên giữ nguyên ở Python.
- **NGOÀI phạm vi:**
  - Không sửa bất kỳ tệp mã nguồn sản phẩm nào trong `hooks/`, `scripts/`, `plugins/`, `tests/` hoặc `.github/` (request khóa ở chế độ `work_kind=investigate`; muốn triển khai code phải mở request mới hoặc chạy `escalate-to-build` do người dùng duyệt).
  - Không cài mới phần mềm, không thêm crate thật vào `Cargo.toml`, không chạy biên dịch lại binary phát hành.
  - Không sử dụng hay tải thêm mô hình AI bên ngoài; toàn bộ nghiên cứu thực hiện trực tiếp bằng toolchain cục bộ hiện có trên máy.

## 1b. Lộ trình

Chép từ brief mục `### Lộ trình`. User duyệt spec là duyệt luôn lộ trình này.

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| analyze | CÓ | Khảo sát nông mã nguồn, đo baseline ban đầu và phỏng vấn chốt phạm vi với user |
| spec | CÓ | Chốt mục tiêu nghiên cứu, giả thuyết H1–H4, phương pháp đo, khung chấm điểm ROI và tiêu chí DoD |
| archify spec-preview | BỎ | Theo `investigate-mode.md`, request `work_kind=investigate` miễn pre-approval Archify preview và chỉ xuất Archify HTML 1 lần ở `report` |
| plan | CÓ | Chia 4 mũi điều tra độc lập (`no_worktree`, shard chứng cứ rời nhau) và bài kiểm chứng định lượng |
| implement (thu thập & đo đạc) | CÓ | Thực thi phân tích sâu 4 trục (Hook/Launcher, Rust nội bộ, CLI nóng/CPU, Đóng gói & CI), tổng hợp bản nháp báo cáo đề xuất |
| qc (`full`, `QC-I1..I4`) | CÓ | Đối chiếu 100% đường dẫn `file:line`, kiểm chứng lệnh benchmark thực, gán nhãn độ tin cậy, chạy `doc_lint` và `Auto Meta-Gate` |
| qc độc lập (`tdq-qc-tester`) | BỎ | User chọn `muc_qc=full` (không chạy vòng `ultra` độc lập) |
| report | CÓ | Hoàn thiện cặp `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` và Archify HTML |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Bộ shard bằng chứng 4 trục + số liệu benchmark thô + sổ tổng hợp | `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/` và `evidence.jsonl` | Đủ 4 shard độc lập, số liệu benchmark JSON đo thực tế và mã `[EV-xxx]` hợp lệ trong `evidence.jsonl` |
| 2 | Báo cáo đề xuất kiến trúc tích hợp Rust hoàn chỉnh (Markdown) | `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` | Đủ 4 phần chuẩn report + đánh giá H1–H4 + ma trận ROI/Rủi ro xếp Giỏ 1/2/3 + so sánh 2 hướng đóng gói binary + danh sách giữ lại Python |
| 3 | Sơ đồ trực quan Archify HTML hiện trạng và kiến trúc đề xuất | `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html` | Tệp HTML tồn tại và vượt qua bước xác thực hợp lệ của công cụ Archify |
| 4 | Biên bản kiểm định chất lượng `QC-I1..I4` | `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md` | Đạt 4 cổng `QC-I1`, `QC-I2`, `QC-I3`, `QC-I4` với 0 lỗi trích dẫn hoặc số liệu bịa |

## 2b. Ranh giới module

BỎ — Theo `investigate-mode.md`, request thuộc chế độ điều tra chỉ đọc (`Work kind: investigate`), không tạo hay chỉnh sửa module mã nguồn sản phẩm. Các mũi điều tra song song ở phase `implement` ghi vào các shard bằng chứng tách rời trong `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/` với `worktree_required: false` và được hợp nhất tại điểm barrier bằng sổ `evidence.jsonl`.

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Trực quan luồng thực thi hiện tại của TDQ-Workflow so với quy trình điều tra 4 trục để sinh báo cáo đề xuất (Archify HTML preview được miễn ở phase `spec` theo `investigate-mode.md` và chỉ xuất 1 lần ở phase `report`):

```mermaid
flowchart TD
    subgraph HienTrang["Hiện trạng thực thi TDQ-Workflow"]
        AGY["Host Antigravity"] --> NodeL["node tdq_hook_launcher.mjs"]
        NodeL --> RustD["bin/tdq-dispatch.exe"]
        RustD -->|"route=hot (0.6-7.9 ms)"| FastOut["Trả quyết định JSON"]
        RustD -->|"route=cold (DelegatePython)"| PyHook["python dispatch.py (~101 ms)"]
        CC["Host Claude Code"] -->|"100% Python"| PyCC["hooks/scripts/*.py"]
        Agent["Agent / Skill CLI calls"] --> PyCLI["82 scripts/*.py (74 ms - 21.6 s)"]
    end

    subgraph NghienCuu["Quy trình nghiên cứu 4 trục (implement)"]
        A1["Trục 1: Hook & Launcher + DelegatePython"] --> Merge["Hợp nhất evidence.jsonl + Chấm điểm ROI"]
        A2["Trục 2: Hồ sơ nội bộ Rust crate tdq-dispatch"] --> Merge
        A3["Trục 3: Benchmark & tần suất 82 CLI Python"] --> Merge
        A4["Trục 4: Đóng gói Binary, CI 4 OS & Ranh giới Python"] --> Merge
        Merge --> QC["Kiểm định QC-I1..I4 (full)"]
        QC --> Rep["Báo cáo đề xuất MD + Archify HTML"]
    end

    HienTrang -.->|"Đo đạc & truy vết chỉ đọc"| NghienCuu
```

Cơ chế hiện tại vs Sau khi hoàn tất nghiên cứu (chỉ đọc mã nguồn, Archify HTML xuất tại phase `report`):

| Khía cạnh | Hiện trạng (Trước) | Sau khi hoàn tất nghiên cứu (Sau) |
|---|---|---|
| Dữ liệu quyết định mở rộng Rust | Rải rác theo cảm tính; chưa rõ nhánh `DelegatePython` nào tốn thời gian nhất hay vì sao `tdq_timing` mất 21,6 giây | Có bộ số liệu benchmark đo lặp thực tế trên máy Windows cho mọi điểm nóng Hook + CLI kèm giải mã nguyên nhân gốc |
| Kiến trúc đóng gói binary | Mới chỉ có `tdq-dispatch` phục vụ hook AGY; chưa có đánh giá định lượng giữa multi-call và tách binary CLI riêng | Có bảng so sánh trực diện 2 phương án về tốc độ khởi chạy, dung lượng, độ phức tạp CI 4 nền tảng và khả năng chia sẻ mã |
| Lộ trình triển khai | Chưa có thứ tự ưu tiên theo lợi ích/rủi ro và ranh giới rõ giữa Rust với Python | Có ma trận ROI/Rủi ro xếp Giỏ 1/2/3 sẵn sàng mở request `build` và danh sách minh bạch những phần giữ nguyên ở Python |

## 3. Cách tiếp cận & lý do

- **Chọn:** Điều tra dựa trên bằng chứng đo đạc thực nghiệm chia làm 4 trục độc lập (Hook & Launcher, Nội bộ crate Rust, Tầng CLI Python nóng/nặng, Đóng gói & CI + Ranh giới Python), chạy benchmark trung vị thực tế trên máy Windows với kịch bản làm nóng, rồi tổng hợp bằng khung chấm điểm ROI/Rủi ro có trọng số.
- **Điểm mới so với hiện trạng:** Chưa từng có kiểm toán toàn diện kết hợp đo độ trễ thực tế của cả lớp bọc `tdq_hook_launcher.mjs`, độ chênh nội bộ trong `tdq-dispatch`, toàn bộ nhánh `DelegatePython`, tần suất gọi thực của 82 script CLI, và phân tích kiến trúc multi-call so với tách binary.
- **Vì:**
  - Phép đo sơ bộ đã chỉ ra những kết quả ngược trực giác (ví dụ: nhánh `cold` qua Rust chậm hơn gọi thẳng Python 18,6 ms; `run_command` nội bộ Rust chậm gấp 12,7 lần `read_file`; `tdq_timing.py show` mất ~21,6 giây). Chỉ có đo thực tế và đọc mã gốc từng nhánh mới tránh được việc viết lại nhầm chỗ ít hiệu quả.
  - Tách 4 trục thành 4 shard bằng chứng độc lập giúp giảm nhiễu ngữ cảnh, đảm bảo đối chiếu chéo `QC-I1..I4` chính xác tới từng `file:line`.
- **Đã loại:**
  - Đánh giá định tính chỉ dựa vào số dòng mã (LOC) — bị loại vì file lớn ít chạy (`tdq_setup.py` 3.230 dòng) có ROI chuyển sang Rust thấp hơn nhiều so với lệnh nhỏ chạy hàng chục lần mỗi phiên (`tdq_state.py get`, `tdq_hook_launcher.mjs`).
  - Đề xuất viết lại toàn bộ `scripts/` sang Rust — bị loại vì gây phình chi phí đồng bộ hai bản (parity drift) với các script giàu logic điều phối git/template và làm tăng rủi ro hỏng tương thích portable.

## 3b. Năng lực & công cụ

Chép từ brief mục `### Năng lực dùng được`. Ưu tiên MCP-First: dùng Rust LSP (`tdq-workflow-agy_lsp` đã khởi động trên `hooks/rust/tdq-dispatch`) kết hợp `graphify` và tìm kiếm cục bộ cho 3 chiều khảo sát mã; tra cứu hệ sinh thái crate Rust qua web search khi cần xác minh phiên bản/đặc tính crate.

Phán quyết chỉ nhận: DÙNG / KHÔNG (+ 1 trong 4 lý do đóng) / NỀN (skill khung đang chạy).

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

## 3c. Giải thuật & Xử lý cốt lõi

Quy trình thu thập dữ liệu, đo đạc và chấm điểm xếp hạng ứng viên Rust thực hiện theo 5 bước tuần tự:

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Bước 1 — Khảo sát Trục 1 (Hook, Launcher & Dual-Host):** Liệt kê toàn bộ sự kiện trong `plugins/tdq-workflow-agy/hooks.json`, `hooks/hooks.json`, `scripts/tdq_hook_launcher.mjs` và tất cả điểm trả về `RouteOutcome::DelegatePython` trong `hooks/rust/tdq-dispatch/src/`. Đo thời gian thực thi đầu cuối cho 3 lớp: `node launcher -> Rust`, gọi thẳng `tdq-dispatch.exe` (`route=hot` và `route=cold`), và gọi thẳng Python `dispatch.py` / hook Claude Code.
  2. **Bước 2 — Khảo sát Trục 2 (Hồ sơ nội bộ Rust `tdq-dispatch`):** Đọc mã nguồn `pre_tool_use.rs`, `command_parser.rs`, `storage.rs`, `protocol.rs`, `lock.rs`, `Cargo.toml` để kiểm tra khởi tạo `Regex` (có dùng `OnceLock` hay biên dịch lại mỗi lần chạy), số lần đọc đĩa/JSON trong một lần gọi, cấu hình release profile (`lto`, `codegen-units`, `strip`, `opt-level`) và truy nguyên nguyên nhân khoảng cách 0,62 ms so với 7,88 ms.
  3. **Bước 3 — Khảo sát Trục 3 (Benchmark & Tần suất 82 CLI Python):** Phân loại 82 tệp trong `scripts/` theo nhóm chức năng (State/Routing, Lint/Guard/Security, Timing/Transcript/Telemetry, Search/AST/Archify, Setup/Team/Build). Đo tần suất gọi thực từ `skills/`, `hooks/`, và nhật ký làm việc; chạy bộ benchmark chuẩn hóa (1 lần làm nóng + trung vị 5 lần đo) trên các đại diện nóng nhất, đồng thời bóc tách nguyên nhân gốc khiến `tdq_timing.py show` mất ~21,6 giây.
  4. **Bước 4 — Khảo sát Trục 4 (Đóng gói Binary, CI 4 OS & Ranh giới Python):** Phân tích `.github/workflows/build-rust-hooks.yml`, `scripts/build_portable.py`, bộ kiểm thử đối xứng Rust–Python, ngân sách `APPROVED_RUNTIME_MODULES`, và so sánh 2 mô hình kiến trúc (multi-call 1 binary `tdq-dispatch` với subcommand so với tách thêm binary CLI `tdq-cli`) cùng phân tích crate Rust cần thêm và ranh giới các script phải giữ nguyên ở Python.
  5. **Bước 5 — Chấm điểm ROI/Rủi ro & Xếp hạng Giỏ:** Tính điểm định lượng cho từng hạng mục ứng viên dựa trên 4 tiêu chí chuẩn hóa (1–5 điểm mỗi tiêu chí): `Tần suất thực thi`, `Thời gian tiết kiệm đo được mỗi lần gọi`, `Độ đơn giản của bề mặt dữ liệu/parity`, và `Rủi ro bảo trì/hồi quy` (điểm trừ). Từ đó phân thành 4 nhóm rành mạch: **Giỏ 1 (Quick Wins / ROI cao nhất)**, **Giỏ 2 (Mở rộng chiến lược trung hạn)**, **Giỏ 3 (Cân nhắc dài hạn / có điều kiện)**, và **Giữ lại ở Python (Không chuyển)**.
- **Độ phức tạp tính toán:**
  - Thời gian (Time Complexity): $O(F + E \cdot R)$ — trong đó $F$ là số tệp mã nguồn khảo sát trong `hooks/` và `scripts/` (118 tệp), $E$ là số kịch bản benchmark chạy thực tế (~20–25 lệnh), và $R = 6$ lượt mỗi kịch bản (1 lượt làm nóng + 5 lượt đo lấy trung vị).
  - Không gian (Space Complexity): $O(S)$ — tỷ lệ tuyến tính theo dung lượng 4 shard bằng chứng và tệp JSON kết quả benchmark lưu dưới `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/` (< 1 MB).
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - **Nhiễu cache ổ đĩa & Windows Defender khi đo latency:** Lần chạy đầu tiên của file `.exe` trên Windows thường bị chậm giả tạo do nạp trang đĩa hoặc quét bảo mật. Xử lý: luôn chạy 1 lượt làm nóng (warmup) bị loại khỏi mẫu và lấy giá trị **trung vị (median)** + min/max từ ít nhất 5 lượt chạy liên tiếp; ghi nhận rõ cả thời gian wall-clock lẫn thời gian nội bộ (`ms=` từ `TDQ_LOG`).
  - **Độ trễ `tdq_timing.py show` phụ thuộc kích thước dữ liệu lịch sử:** Con số 21,6 giây có thể do thuật toán $O(N^2)$, do gọi `subprocess`/`git` lặp trong vòng lặp, hoặc do dung lượng log/transcript lớn. Xử lý: chạy profiler chuẩn (`cProfile`) hoặc đo tách từng hàm trong `tdq_timing.py` để phân biệt rõ điểm nghẽn thuật toán Python (chỉ sửa thuật toán Python đã nhanh lên) với điểm nghẽn thuần CPU/JSON parsing (cần Rust).
  - **Ngộ nhận giữa tốc độ xử lý và phí khởi tạo tiến trình (process spawn overhead):** Trên Windows, phí tạo tiến trình mới (`CreateProcess`) cố định khoảng 5–10 ms cho binary Rust và 50–80 ms cho tiến trình Python/Node. Xử lý: tách bạch hai loại tiết kiệm (tiết kiệm phí khởi tạo tiến trình khi gọi lặp nhiều lần so với tiết kiệm thời gian tính toán thuần túy khi quét hàng trăm file).

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy tưởng tượng TDQ-Workflow như một trạm soát vé sân bay: chúng ta đã mua một cổng quét tự động bằng thép rất nhanh (binary Rust `tdq-dispatch`, quét vé trong chưa tới 1 mili-giây), nhưng trước cửa cổng lại vẫn để một nhân viên soát giấy cầm tay đứng gác (`node tdq_hook_launcher.mjs`, mất thêm hàng chục mili-giây mỗi lượt), một số loại vé đặc biệt vẫn bị dẫn vòng ra quầy thủ công (`DelegatePython`), còn sảnh bên cạnh (Claude Code) chưa lắp cổng tự động nào. Trong khi đó, ở khu kiểm kho phía sau (82 script CLI Python), vài công việc lặp đi lặp lại cả ngày vẫn đang được làm thủ công chậm chạp. Báo cáo này giống như bản khảo sát bấm giờ từng khâu để biết nên tháo nút thắt nào trước cho tốn ít công nhất mà cả hệ thống chạy nhanh rõ rệt.
- **Thuật ngữ dự án (Glossary):**
  - `Hot path`: Nhánh xử lý ngay bên trong binary Rust `tdq-dispatch`, không cần gọi thêm tiến trình Python.
  - `Cold path (DelegatePython)`: Nhánh mà Rust trả về `RouteOutcome::DelegatePython` rồi tự sinh tiến trình con chạy `hooks/scripts/dispatch.py` bằng Python.
  - `Multi-call binary`: Một tệp thực thi Rust duy nhất đảm nhận nhiều vai trò khác nhau dựa trên tham số lệnh phụ (ví dụ `tdq-dispatch hook ...` và `tdq-dispatch lint ...`), giúp giảm số binary phải phân phối qua 4 hệ điều hành.
  - `Parity drift`: Hiện tượng bản Rust và bản Python fallback dần lệch hành vi nhau sau nhiều lần sửa luật nghiệp vụ nếu thiếu bài kiểm thử đối xứng.
  - `Shard bằng chứng`: Tệp ghi chép độc lập cho từng trục nghiên cứu lưu tại `docs/tdq/artifacts/<slug>/` để kiểm chứng từng trích dẫn `file:line` và số đo thực.

## 4. Yêu cầu bắt buộc

- **Log service:** BỎ — Request chỉ đọc và xuất tài liệu nghiên cứu (`Work kind: investigate`), không tạo hay sửa mã nguồn runtime sản phẩm; các lệnh đo benchmark ghi kèm timestamp, số lượt đo và lệnh thực thi nguyên văn vào shard bằng chứng để tái lập hoàn toàn.
- Không placeholder, không số liệu ước đoán mập mờ hay trích dẫn dòng mã không tồn tại; eval chỉ chạy khi người dùng yêu cầu.
- Mỗi giả thuyết H1–H4 phải có ít nhất 1 phép đo thực nghiệm hoặc bằng chứng truy vết trực tiếp xác nhận hoặc bác bỏ.
- Tuân thủ đầy đủ quy tắc tài liệu, trình bày 2 tầng (`Layer 1` đọc trong 10–15 giây, `Layer 2` đầy đủ bằng chứng) và `investigate-mode.md`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md` — chỉ đối chiếu khi thiết kế đề xuất, không sửa mã nguồn):
- "`hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/` — hook chạy trong tiến trình của Claude Code, kéo ngược sẽ buộc CLI phụ thuộc môi trường hook." — áp dụng khi đánh giá tái sử dụng logic chung trong Rust.
- "Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI." — áp dụng khi phân tách lệnh đọc nhanh (`read-only`) với chuyển trạng thái ghi (`write transitions`) của `tdq_state`.
- "`skills/` chỉ được **nhắc tên lệnh** của `scripts/`, cấm chép nội dung script vào skill" — áp dụng khi đề xuất lời gọi CLI Rust hoặc wrapper Python.
- Giữ 100% tương thích 2 host (Google Antigravity và Claude Code), giữ Python fallback an toàn không ép người dùng cài Rust toolchain, giữ đủ 23 mã nhắc AGY (`all_agy_codes`), `schema_version=6`, `TDQ_LOG=1/0`, và ngân sách release `APPROVED_RUNTIME_MODULES <= 161`.
- **Không áp trần cứng dung lượng binary 4 MB** (theo quyết định của người dùng), nhưng vẫn đo và ghi rõ kích thước hiện tại (1,90–2,47 MB) và mức tăng dự kiến theo từng phương án.
- **Tải/cài đặt thêm:** Không cần tải mô hình AI hay cài đặt thêm gói/công cụ nào trên máy; toàn bộ benchmark sử dụng môi trường hiện hữu (Python 3, Node.js, Rust binary `tdq-dispatch.exe`, `cargo`, `git`).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Sai lệch số đo do nền Windows hoặc Windows Defender | Đánh giá sai mức độ cải thiện khi chuyển sang Rust | Chạy 1 lượt làm nóng + lấy trung vị tối thiểu 5 lượt đo liên tiếp, tách bạch thời gian nội bộ và wall-clock |
| Nhầm lỗi thuật toán Python thành lý do phải viết lại bằng Rust | Đề xuất chuyển sang Rust một script thực ra chỉ cần sửa thuật toán Python (ví dụ `tdq_timing.py`) | Bắt buộc dùng `cProfile` / phân tích mã nguồn xác định nguyên nhân gốc trước khi xếp hạng ROI |
| Đánh giá thấp chi phí bảo trì đồng bộ Rust–Python (parity drift) | Khuyến nghị chuyển các script đổi luật thường xuyên gây gánh nặng dài hạn | Chấm điểm trừ tường minh cho tần suất thay đổi luật và độ phức tạp đối xứng, lập danh sách riêng "Giữ lại ở Python" |
| Sót nhánh `DelegatePython` hoặc hook của host Claude Code | Báo cáo bỏ lỡ nút thắt thực sự người dùng đang gặp | Quét đủ cả 2 file cấu hình hook (`hooks/hooks.json` và `plugins/tdq-workflow-agy/hooks.json`) cùng 100% tham chiếu `RouteOutcome` từ LSP |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`full`** (`QC-I1..I4` theo `investigate-mode.md`, không gọi vòng `tdq-qc-tester` độc lập).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Bằng chứng 4 giả thuyết H1–H4 (`QC-I1`) | Toàn bộ 4 giả thuyết H1–H4 đều có bằng chứng thực đo hoặc trích dẫn mã nguồn gắn mã `[EV-xxx]` hợp lệ có mặt trong sổ `evidence.jsonl`, không có mã mồ côi | — | — |
| Q2 | Độ chính xác trích dẫn nguồn (`QC-I2`) | Toàn bộ đường dẫn tệp và phạm vi dòng được trích dẫn trong báo cáo đều tồn tại trên đĩa và nội dung khớp với nhận định nêu ra | — | — |
| Q3 | Độ tin cậy số liệu benchmark & nội dung đề xuất | Mỗi hạng mục benchmark chạy tối thiểu 5 lượt đo (sau 1 lượt làm nóng) lấy giá trị trung vị trên máy hiện tại; báo cáo có đủ ma trận xếp Giỏ 1/2/3, bảng so sánh 2 hướng đóng gói binary và danh sách các thành phần giữ lại ở Python | Đã chạy thử 9 lệnh baseline ở phase `analyze` (mỗi lệnh chạy 3–5 lượt hết tổng cộng dưới 30 giây trên máy Windows) | Nếu một lệnh đặc biệt chậm trên 10 giây mỗi lượt (như `tdq_timing.py show`), giảm xuống 3 lượt đo cộng thêm bản profile `cProfile` chi tiết và ghi rõ vào báo cáo |
| Q4 | Phản biện rủi ro & gắn nhãn tin cậy (`QC-I3`, `QC-I4`) | Mỗi phát hiện chính đều nêu rõ phản biện rủi ro hoặc điều kiện ngoại lệ và gắn đúng một nhãn tin cậy chuẩn (`Verified`, `Single-source`, `Inferred`, `Unverified`) | — | — |
| Q5 | Chuẩn tài liệu & khóa phạm vi chỉ đọc | Toàn bộ bộ tài liệu spec, plan, report vượt qua kiểm tra cấu trúc không lỗi, không còn placeholder, và không có tệp mã nguồn sản phẩm nào bị sửa ngoài thư mục `docs/` | — | — |
| Q6 | Trực quan Archify HTML & cổng chất lượng tự động | Tệp Archify HTML của báo cáo được sinh hợp lệ và bộ cổng chất lượng tự động cho toàn bộ thay đổi tài liệu đạt PASS | — | — |

**DoD:** Đủ 4 đầu ra trong §2 tồn tại hoàn chỉnh trên đĩa; toàn bộ 6 hạng mục kiểm Q1–Q6 ở mức `full` đều PASS; 0 tệp mã nguồn sản phẩm ngoài `docs/` bị chỉnh sửa; nhật ký làm việc trong ngày được cập nhật đầy đủ trước khi trình báo cáo cuối cùng.

## 7. Câu hỏi còn mở
