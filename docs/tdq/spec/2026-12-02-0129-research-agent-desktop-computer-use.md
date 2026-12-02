# SPEC — Nghiên cứu Chi tiết agent-desktop và So sánh Hệ sinh thái Computer Use Plugins

Ngày: 2026-12-02 · Bản: 1.0 · Brief: ../brief/2026-12-02-0129-research-agent-desktop-computer-use.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: investigate · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Cần đánh giá rõ kiến trúc, ưu nhược điểm và giới hạn của công cụ điều khiển máy tính bằng cây giao diện so với nhóm nhìn màn hình và trình duyệt. Nhiệm vụ này phân tích sâu mã nguồn cục bộ, đối chiếu ba mốc phiên bản, đo thử chỉ đọc trên Windows và so sánh bốn nhóm đối thủ chính. Kết quả giúp chọn đúng công cụ theo từng bài toán và vạch rõ hướng tích hợp an toàn.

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

- **Mục tiêu:** Phân tích trọn vẹn kiến trúc và luồng xử lý của công cụ điều khiển máy tính bằng cây giao diện, tổng hợp đầy đủ ưu nhược điểm và độ lệch ba phiên bản. Đối sánh bốn nhóm công cụ thay thế, đo thử chỉ đọc trên Windows và chốt phương án tích hợp.
- **Trong phạm vi:**
  - Phân tích kiến trúc thư viện lõi, lớp chuyển đổi từng hệ điều hành, giao diện nhúng cho ngôn ngữ khác và luồng thực thi từ đầu vào tới kết quả chuẩn hóa.
  - Tổng hợp toàn bộ ưu điểm, nhược điểm, điểm nghẽn hiệu năng, ranh giới bảo mật hệ điều hành và sai khác giữa bản cục bộ với bản phát hành mới nhất trên mạng.
  - So sánh tám tiêu chí qua bốn nhóm đối thủ gồm trợ năng thuần, tác nhân nhìn màn hình, mô hình lai và công cụ trình duyệt kèm đánh giá hướng tích hợp cho quy trình hiện tại.
  - Thực hiện đo thử nghiệm chỉ đọc không xâm lấn trên máy Windows hiện tại về phiên bản, trạng thái quyền, danh sách cửa sổ và tốc độ chụp cây giao diện có che thông tin nhạy cảm.
- **NGOÀI phạm vi:**
  - Không sửa đổi bất kỳ mã nguồn, cấu hình hay tệp tin nào bên trong kho lưu trữ công cụ điều khiển máy tính cục bộ trên máy.
  - Không sửa mã sản phẩm, móc sự kiện, kịch bản điều phối hay tài liệu kỹ năng của quy trình hiện tại; chỉ xuất bộ hồ sơ nghiên cứu theo chế độ điều tra.
  - Không thực hiện bất kỳ thao tác nhấn chuột, gõ phím, chiếm tiêu điểm hay nhập liệu thật làm thay đổi cửa sổ và dữ liệu trên máy người dùng khi đo thử nghiệm.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| analyze | CÓ | Đọc kho mã nguồn cục bộ và tài liệu nền để xác định cấu trúc, từ khóa và chốt phạm vi nghiên cứu |
| Research web | CÓ | Điều tra hệ sinh thái Computer Use 2025–2026, benchmark OSWorld và chênh lệch phiên bản công khai |
| Interview | CÓ | Đã chốt 4 quyết định A1–A4 với người dùng về hướng tích hợp, 4 nhóm đối thủ, đo Windows và mức QC |
| spec | CÓ | Chốt cấu trúc 4 shard điều tra, giao ước đo chỉ-đọc an toàn và tiêu chí QC trước khi triển khai |
| archify spec-preview | BỎ | `work_kind=investigate` miễn preview trước duyệt, xuất Archify Drill-Down HTML ở report |
| plan | CÓ | Chia 4 shard điều tra song song theo kiến trúc Hydrogen và lập kế hoạch đo kiểm, tổng hợp |
| implement | CÓ | Phân tích sâu đa mũi trên mã nguồn, web và đo kiểm chỉ-đọc không xâm lấn trên Windows |
| qc | CÓ | Mức full, QC-I1..I4 |
| QC độc lập (agent) | BỎ | Người dùng chọn `muc_qc=full` tại vòng phỏng vấn |
| report | CÓ | Xuất báo cáo hai vùng dễ hiểu kèm Archify Drill-Down HTML 4 tầng và trình bày tóm tắt ra chat |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Shard 1: Kiến trúc & Pipeline `agent-desktop` | `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/shard-1-arch-pipeline.md` | Bóc tách đủ 6 workspace member, trait `PlatformAdapter`, FFI ABI v6, 60 lệnh và pipeline 5 chặng kèm `path:line` đã đọc |
| 2 | Shard 2: Ưu/Nhược điểm, Giới hạn OS & Delta 3 phiên bản | `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/shard-2-pros-cons-os-limits.md` | Liệt kê đủ ưu/nhược điểm, bẫy Chromium/Wayland/UIPI/TCC, và đối chiếu chênh lệch giữa `1.0.2`, `1.1.0` và `v1.3.1` |
| 3 | Shard 3: Đo thực nghiệm chỉ-đọc trên Windows | `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/shard-3-windows-empirical-bench.md` | Ghi nhận lệnh thật (`version`, `status`, `permissions`, `list-apps`, `list-windows`, `snapshot`), `ms`/byte/token, 0 thao tác click/gõ, 100% che PII |
| 4 | Shard 4: So sánh 4 nhóm đối thủ & Tích hợp Antigravity | `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/shard-4-competitors-integration.md` | Bảng so sánh 8 trục qua đủ 4 nhóm đối thủ kèm URL kiểm chứng và đánh giá 3 hướng tích hợp (`CLI Skill` vs `C FFI` vs `MCP`) |
| 5 | Hợp nhất chứng cứ nghiên cứu | `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/evidence.jsonl` | Toàn bộ kết luận nối từ 4 shard đều có nguồn `path:line`, output lệnh hoặc URL hợp lệ; `0` bản ghi mồ côi |
| 6 | Tổng hợp nghiên cứu (`research` digest) | `docs/tdq/research/2026-12-02-0129-research-agent-desktop-computer-use.md` | Tổng hợp cô đọng, đầy đủ phát hiện 4 shard, bảng delta 3 phiên bản, bảng đối thủ 8 trục và khuyến nghị tích hợp |
| 7 | Hồ sơ kiểm định chất lượng (`qc`) | `docs/tdq/qc/2026-12-02-0129-research-agent-desktop-computer-use.md` | Đủ kết quả `Q1`–`Q6` và `QC-I1..I4`, chứng minh `git diff` chỉ nằm trong `docs/tdq/`, `tdq_meta_gate.py` `exit 0` |
| 8 | Báo cáo 2 vùng & Archify Drill-Down HTML | `docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.md`, `docs/tdq/reports/2026-12-02-0129-research-agent-desktop-computer-use.html` | Vùng 1 + Vùng 2 đạt `doc_lint` (`0` lỗi), Archify manifest `current` (từ `report-drilldown.json`) và đạt `Richness Gate` |

## 2b. Ranh giới module

Hạng mục ranh giới module được **miễn áp dụng (`waived`) cho `Work kind: investigate`** (`scripts/tdq_state.py:2637-2642`, `scripts/doc_lint.py:485-486`):

- **Thay đổi mã sản phẩm:** `0` tệp mã nguồn bị sửa trong cả `C:\Users\admin\Documents\agent-desktop` (chỉ đọc) lẫn `plugins/`, `hooks/`, `scripts/`, `skills/` của `TDQ-Workflow-Antigravity`.
- **Phạm vi ghi duy nhất:** Chỉ sinh và cập nhật tài liệu điều tra, bằng chứng JSONL, QC và báo cáo HTML dưới `docs/tdq/` (kèm cập nhật `docs/tdq/state.json` qua `scripts/tdq_state.py`).

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Sơ đồ dưới đây mô tả luồng điều tra bốn mũi song song tới khi hợp nhất và xuất báo cáo hoàn chỉnh.

```mermaid
flowchart LR
    B["Hồ sơ yêu cầu đã chốt"] --> S1["Mũi 1: Kiến trúc và luồng xử lý"]
    B --> S2["Mũi 2: Ưu nhược điểm và 3 phiên bản"]
    B --> S3["Mũi 3: Đo chỉ đọc trên Windows"]
    B --> S4["Mũi 4: So sánh 4 nhóm đối thủ"]
    S1 --> EV["Hợp nhất chứng cứ kiểm chứng chéo"]
    S2 --> EV
    S3 --> EV
    S4 --> EV
    EV --> QC["Kiểm định chất lượng toàn diện"]
    QC --> RP["Báo cáo hai vùng và sơ đồ 4 tầng"]
```

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Hiểu biết về công cụ lõi | Mới có khảo sát sơ bộ, chưa bóc tách chi tiết từng lớp và điểm nghẽn | Giải phẫu đủ sáu phần lõi, quy trình sáu bước và toàn bộ giới hạn ba hệ điều hành |
| Độ lệch phiên bản và đo thực tế | Chưa đối chiếu ba mốc phiên bản và chưa có số đo thật tại máy | Đối chiếu rõ ba mốc phiên bản và có số đo tốc độ, dung lượng chụp cây giao diện trên Windows |
| So sánh và hướng tích hợp | Các công cụ đối thủ mới gom rời rạc, chưa rõ tiêu chí chọn và cách gắn vào quy trình | Bảng so sánh tám trục qua bốn nhóm đối thủ kèm đánh giá ba hướng tích hợp cụ thể |

## 3. Cách tiếp cận & lý do

- **Chọn mô hình 4 shard Hydrogen song song:** Tách điều tra thành 4 luồng chuyên biệt (`shard-1` kiến trúc/pipeline, `shard-2` ưu/nhược điểm + 3 phiên bản, `shard-3` đo kiểm Windows, `shard-4` so sánh 4 nhóm đối thủ + tích hợp) hợp nhất qua `evidence.jsonl` — **Vì:** giữ ranh giới nguồn chứng cứ rạch ròi giữa mã nguồn đọc thật, số đo runtime và tài liệu Internet, tránh tràn ngữ cảnh và dễ kiểm chứng chéo ở pha QC.
- **Đối chiếu 3 mốc phiên bản tách bạch (`1.0.2` vs `1.1.0` vs `v1.3.1`):**
  - Kho mã nguồn cục bộ `C:\Users\admin\Documents\agent-desktop` ở bản **`v1.0.2`** (`Cargo.toml:10`, JSON envelope `"version": "2.5"`).
  - CLI cài toàn cục trên Windows (`C:\Users\admin\AppData\Roaming\npm\agent-desktop.ps1`) ở bản **`v1.1.0`** (JSON envelope `"version": "2.6"`, đã xác nhận qua `agent-desktop version`).
  - Bản phát hành công khai mới nhất trên npm / GitHub (`vercel-labs/agent-desktop`) là **`v1.3.1`**.
  - **Vì:** tránh gán nhầm thay đổi của bản mới (`1.1.0`/`1.3.1`) vào mã nguồn `1.0.2` đang nằm trên đĩa và làm rõ những gì người dùng thực sự có nếu chạy bản cài sẵn.
- **Đo thực nghiệm chỉ-đọc không xâm lấn trên Windows:** Chỉ thực thi các lệnh quan sát (`version`, `status`, `permissions`, `list-apps`, `list-windows`, và `snapshot` trên duy nhất 1 cửa sổ không nhạy cảm có che PII) — **Vì:** cung cấp dữ liệu độ trễ (`ms`), kích thước JSON và ước tính token thật tại môi trường Windows mà vẫn giữ nguyên 100% trạng thái desktop người dùng.
- **Đã loại chạy thử thao tác điều khiển (`click`, `type`, `focus`, `launch`, `--headed`) hoặc đo trên cửa sổ chứa dữ liệu cá nhân:** **Vì:** vi phạm `Mặt LOẠI` bảo toàn trạng thái cửa sổ/dữ liệu người dùng và có nguy cơ rò rỉ thông tin riêng tư vào artifact.
- **So sánh đa trục qua đủ 4 nhóm đối thủ (8 trục) & Đánh giá tích hợp Antigravity / `TDQ-Workflow`:** Đối chiếu `Native A11y MCP/CLI` (`Windows-MCP`, `terminator`, `Peekaboo`, `macos-ui-automation-mcp`, `Macuse`, `DesktopCommanderMCP`, `nut.js`/`PyAutoGUI`), `Vision Agents` (Anthropic `computer-use`, OpenAI `CUA`, ByteDance `UI-TARS-desktop` / `1.5` / `2.0`), `Hybrid UIA+Vision` (Microsoft `OmniParser v2` + `UFO2`), và `Browser-boundary` (`Playwright MCP`, `chrome-devtools-mcp`, `browser-use`, `agent-browser`) trên 8 trục (`Grounding`, `Tốc độ`, `Chi phí token`, `Headless vs Focus-steal`, `Canvas/Game`, `Độ phủ OS`, `Tính xác định/Stale-ref`, `Bảo mật/PII`). Từ đó chấm điểm 3 phương án tích hợp vào Antigravity & `TDQ-Workflow`: `CLI + Progressive Skill` (`0` MCP schema overhead), `C-ABI FFI` qua `tdq-dispatch`, và `MCP Wrapper` (đối chiếu với chính sách `mcp-policy.json`).

## 3b. Năng lực & công cụ

Kết quả đánh giá từ `tdq skill --match`: chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First (dùng `tdq-explorer` đọc song song và `search_web` đối chiếu Internet).

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | project/plugin | NỀN | Điều phối quy trình điều tra `investigate`, chia shard song song và kiểm tra cổng pha |
| `tdq-spec` | project/plugin | NỀN | Chuẩn hóa hồ sơ đặc tả 2 vùng đạt chuẩn `R8`/`R11`/`R14`/`R16`/`R18`/`R19` |
| `tdq-plan` | project/plugin | NỀN | Lập kế hoạch 4 shard song song sau khi người dùng duyệt đặc tả |
| `tdq-qc-report` | project/plugin | NỀN | Kiểm định `QC-I1..I4` mức `full`, xuất báo cáo 2 vùng và Archify Drill-Down HTML |
| Đã xét 32 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước (Step-by-step):**
  1. *Khóa phạm vi đọc:* Tạo không gian làm việc dưới `docs/tdq/artifacts/2026-12-02-0129-research-agent-desktop-computer-use/`, xác lập chính sách chỉ-đọc cho `C:\Users\admin\Documents\agent-desktop` và toàn bộ mã sản phẩm `TDQ-Workflow-Antigravity`.
  2. *Thực thi 4 shard song song:*
     - `Shard 1` phân tích `Cargo.toml`, `src/`, `crates/{core,macos,windows,linux,ffi}/` theo 5 chặng pipeline (`Ingress -> Observation -> Ref Lifecycle -> Actionability -> Dispatch & Verify -> JSON Envelope`) và FFI ABI v6.
     - `Shard 2` phân tích `probes/{windows,linux}/FINDINGS.md`, `docs/solutions/`, `skills/` để gom đầy đủ ưu/nhược điểm, giới hạn OS và bóc tách delta `1.0.2` (codebase) <-> `1.1.0` (CLI Windows) <-> `v1.3.1` (GitHub/npm releases).
     - `Shard 3` đo thời gian (`Measure-Command`), kích thước byte và ước lượng token trên Windows cho `version`, `status`, `permissions`, `list-apps`, `list-windows`, và `snapshot` một cửa sổ tiện ích sạch không nhạy cảm, áp lọc che PII ngay trước khi lưu file.
     - `Shard 4` kiểm chứng nguồn gốc & thông số Internet của đủ 4 nhóm đối thủ, hoàn thiện ma trận 8 trục và phân tích phương án tích hợp (`CLI Skill` vs `C FFI` vs `MCP Wrapper`) theo ràng buộc ngân sách always-on của Antigravity & `TDQ-Workflow`.
  3. *Hợp nhất, QC & Báo cáo:* Đổ toàn bộ bằng chứng vào `evidence.jsonl`, tổng hợp `research/<slug>.md`, chạy kiểm định `QC-I1..I4` mức `full` và sinh `report-drilldown.json` -> `reports/<slug>.{md,html}`.
- **Độ phức tạp:** Time $O(S + F + C)$ với $S = 4$ shard chạy song song, $F$ tệp nguồn/probe đọc trực tiếp, $C$ đối thủ/URL kiểm chứng; Space $O(M)$ giới hạn theo dung lượng bản ghi shard và RefMap tối đa `1 MiB` khi chụp `snapshot` Windows.
- **Ca góc hiểm:**
  - *Bất đồng bộ giữa 3 phiên bản (`1.0.2` / `1.1.0` / `v1.3.1`):* Bắt buộc gắn nhãn phiên bản bên cạnh mọi trường JSON, tên cờ và hành vi.
  - *Nguy cơ lộ PII từ `list-apps` / `list-windows` / `snapshot` Windows:* Che ngay tên người dùng hệ thống, email, tiêu đề tab cá nhân hoặc đường dẫn riêng tư thành `<REDACTED_PII>` trước khi ghi `shard-3`; chọn cửa sổ mẫu trung tính (ví dụ cửa sổ rỗng hoặc ứng dụng hệ thống không chứa dữ liệu cá nhân).
  - *Cửa sổ Windows bị UIPI hoặc lazy A11y chặn:* Ghi nhận thẳng mã lỗi hoặc số node thấp thu được làm dữ liệu thực nghiệm thay vì tắt bảo mật hay bật `--headed`.
  - *Nguồn web mâu thuẫn hoặc link chết:* Đối chiếu ưu tiên trang chính chủ (GitHub repo, npm, arXiv, docs chính thức), loại bỏ thông số không xác minh được nguồn.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Thay vì chụp ảnh màn hình rồi đoán tọa độ nút bấm rất tốn dữ liệu, công cụ này đọc thẳng bản danh sách nút mà hệ điều hành công bố sẵn. Cách này nhanh và nhẹ hơn nhiều, nhưng bị mù trước giao diện vẽ thuần bằng điểm ảnh như trò chơi điện tử.
- **Thuật ngữ:**
  - Cây trợ năng: Danh sách có cấu trúc do hệ điều hành dựng sẵn để mô tả từng nút, ô nhập chữ và trạng thái trên màn hình.
  - Mã tham chiếu theo lần chụp: Tên rút gọn gắn với đúng một lượt quét giao diện, giúp tránh bấm nhầm khi màn hình vừa thay đổi.
  - Chạy nền không chiếm chuột: Khả năng kích hoạt nút ở cửa sổ phía sau thông qua giao diện lập trình mà không cướp con trỏ của người dùng.
  - Hàng rào quyền hệ điều hành: Cơ chế bảo mật ngăn phần mềm thường đọc hoặc điều khiển cửa sổ quản trị cấp cao hay cửa sổ bị cô lập.

## 4. Yêu cầu bắt buộc

- **Tuyệt đối chỉ-đọc mã nguồn:** Không tạo, sửa hoặc xóa bất kỳ tệp nào bên trong `C:\Users\admin\Documents\agent-desktop` và không sửa mã sản phẩm trong `plugins/`, `hooks/`, `scripts/`, `skills/` của `TDQ-Workflow-Antigravity`.
- **An toàn & che PII khi đo thực nghiệm Windows:** Chỉ dùng các lệnh quan sát chỉ-đọc (`version`, `status`, `permissions`, `list-apps`, `list-windows`, `snapshot` 1 cửa sổ an toàn); cấm tuyệt đối `click`, `type`, `clear`, `focus`, `close-app`, `--headed`, hoặc lưu ảnh chụp màn hình riêng tư; che sạch thông tin cá nhân trước khi ghi artifact.
- **Xác minh 100% `path:line` & URL:** Mọi khẳng định kỹ thuật từ mã nguồn phải dẫn `path:line` đã đọc trực tiếp; mọi thông số đối thủ và phiên bản mới phải dẫn URL gốc đã kiểm chứng; cấm số liệu bịa đặt hay placeholder/`TODO`.
- **Tuân thủ cổng tài liệu TDQ:** Mọi lệnh Python chạy với `$env:PYTHONDONTWRITEBYTECODE="1"` và `py -3 -B -X utf8` để giữ `0 .pyc` / `0 __pycache__` trong `plugins/tdq-workflow-agy/`; mọi tệp `.md` đầu ra phải pass `doc_lint.py` (`0` vi phạm), báo cáo cuối xuất kèm Archify Drill-Down HTML đạt `Richness Gate`.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (trích từ `docs/kien-truc.md`):
- *"Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI."* — chạm ở các bước cập nhật trạng thái pha `spec`, `plan`, `implement`, `qc`, `report`.
- *"Tài liệu sinh cho user và lời thoại viết theo `doc_lang` khai một lần lúc `init`, mặc định `vi`, cố định suốt request."* — chạm ở toàn bộ `spec`, `plan`, `research`, `qc`, `reports`.
- *"Ngoại lệ dừng thu về 4 loại khai bằng `pause --loai` (`mat-truy-cap` · `pha-huy` · `dau-vao-user` · `tran-qc`)."* — áp dụng nếu gặp lỗi mất quyền truy cập hoặc rủi ro phá hủy khi đo Windows.
- *Ràng buộc riêng của chế độ `investigate`:* Không sửa mã sản phẩm trong `scripts/`, `hooks/`, `plugins/`, `skills/` (`0` dòng code đổi).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Trộn lẫn đặc tả bản local `1.0.2` với CLI `1.1.0` hoặc bản web `v1.3.1` | Sai lệch mô tả JSON envelope và tính năng thực tế | Gắn nhãn phiên bản cho từng mục đối chiếu và tách bảng delta 3 mốc riêng |
| Lệnh `list-apps` / `list-windows` / `snapshot` làm lộ PII lên báo cáo | Rò rỉ tên cửa sổ hoặc dữ liệu riêng tư của máy | Chỉ chọn 1 cửa sổ tiện ích sạch không nhạy cảm, rà lọc và thay bằng `<REDACTED_PII>` trước khi lưu |
| Số liệu benchmark web khác điều kiện phần cứng/model/bộ đề | Kết luận so sánh giữa A11y và Vision thiếu công bằng | Nêu rõ bộ đề (`OSWorld`, `ScreenSpot Pro`), số bước, model và URL nguồn cạnh từng con số |
| Vùng 1 dính raw path/flag hoặc thiếu bảng `§1b`/`§7` rỗng | `doc_lint` báo lỗi `R16`/`R18`/`R19` chặn bước duyệt | Kiểm tra kép bằng cả backend Rust lẫn Python (`TDQ_RUST_CLI=0`) ngay sau khi viết |

## 6. QC & Definition of Done

Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Hoàn thiện 4 shard & hợp nhất `evidence.jsonl` (`QC-I1`, `QC-I2`) | Đủ `4/4` tệp `shard-1..4` hoàn chỉnh; `100%` khẳng định kỹ thuật nối `path:line` hoặc URL kiểm chứng; `0` bản ghi mồ côi trong `evidence.jsonl` | Hiện có `2` tệp recon sơ bộ, `0/4` tệp shard và `0` dòng `evidence.jsonl` | Bổ sung ánh xạ `path:line`/URL còn thiếu trước khi đóng pha `implement`; loại bỏ nhận định không đủ nguồn |
| Q2 | Kiến trúc, Pipeline, Ưu/Nhược điểm & Delta 3 phiên bản | `shard-1` và `shard-2` bao phủ đủ `6` member workspace, `4` subtrait, `5` chặng pipeline, toàn bộ ưu/nhược điểm `3` OS và delta `1.0.2` vs `1.1.0` vs `v1.3.1` | Hiện có `1` tệp `recon-agent-desktop.md` (`130` dòng) ở `1.0.2` và `1` dòng ghi `v1.3.1`; `0` bảng delta `3` phiên bản | Nếu release notes phiên bản trung gian thiếu chi tiết trên web, ghi rõ giới hạn kiểm chứng vào mục `Giới hạn` của báo cáo |
| Q3 | Đo thực nghiệm chỉ-đọc không xâm lấn trên Windows | Có đủ số đo `ms`/byte/token cho `version`, `status`, `permissions`, `list-apps`, `list-windows`, `snapshot` trên `1` cửa sổ sạch; `0` thao tác click/gõ/`--headed`; `100%` che PII | Mới đo `1` lệnh `agent-desktop version` (`v1.1.0`, JSON `"2.6"`); `0` số đo `status`/`permissions`/`list-*`/`snapshot` | Nếu OS chặn quyền hoặc timeout ở một lệnh, ghi nguyên văn lỗi/mã thoát vào `shard-3` và không leo thang quyền |
| Q4 | So sánh 8 trục x 4 nhóm đối thủ & Đánh giá tích hợp | `shard-4` đối chiếu đủ `4` nhóm đối thủ trên đủ `8` trục với URL gốc kiểm chứng và bảng chấm điểm `3` hướng tích hợp Antigravity / `TDQ-Workflow` | Đã ghi nhận sơ bộ `14` công cụ qua `4` nhóm trong `recon-computer-use-web.md`; `0` bảng tích hợp hệ sinh thái | Gỡ mọi công cụ không truy cập được nguồn gốc và ghi rõ giới hạn số liệu tham chiếu |
| Q5 | Toàn vẹn chỉ-đọc & Phản biện chứng cứ (`QC-I3`, `QC-I4`) | `git diff` ngoài `docs/tdq/` sạch (`0` sửa đổi code trong `plugins/`, `hooks/`, `scripts/`, `skills/`); kho `agent-desktop` giữ `0` tệp đổi; hoàn tất rà soát `QC-I3`/`QC-I4` | `0` tệp code bị sửa ở `work_kind=investigate`; `0` tệp `docs/tdq/qc/` | Nếu phát hiện sửa nhầm tệp ngoài `docs/tdq/`, khôi phục tức thì hoặc xin xác nhận `escalate-to-build` |
| Q6 | Hồ sơ `research`, `qc`, Báo cáo 2 vùng, Archify HTML, `doc_lint` & `tdq_meta_gate` | Đủ `research`, `qc`, `reports/*.{md,html}`; `doc_lint.py` (Rust + Python) `0` vi phạm; `tdq archify verify` `current`; `tdq_meta_gate.py` PASS `exit 0` với `0 .pyc` | `0` tệp `research`/`qc`/`reports` hiện có; kiểm tra `doc_lint` và `tdq_meta_gate` ngay tại cổng pha `spec` | Sửa ngay vi phạm `R16`/`R18`/`R19` hoặc thiếu `Richness Gate` trước khi kết thúc pha `report` |

DoD: Hoàn tất đủ 8 nhóm đầu ra ở §2 (`4` shard, `evidence.jsonl`, `research`, `qc`, báo cáo 2 vùng + Archify Drill-Down HTML), toàn bộ `Q1`–`Q6` và `QC-I1..I4` đạt PASS ở mức `full`, giữ nguyên trạng 100% mã nguồn `C:\Users\admin\Documents\agent-desktop` và mã sản phẩm `TDQ-Workflow-Antigravity`, và vượt qua `doc_lint.py` (cả Rust lẫn Python) cùng `tdq_meta_gate.py` với `0` vi phạm và `0 .pyc`.

## 7. Câu hỏi còn mở

(Không có — toàn bộ 4 quyết định phạm vi, nhóm đối thủ, đo kiểm thực nghiệm Windows và mức QC đã chốt tại brief.)
