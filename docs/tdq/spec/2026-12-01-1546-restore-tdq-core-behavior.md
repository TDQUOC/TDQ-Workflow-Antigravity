# SPEC — Khôi phục Bộ lõi Hành vi TDQ Workflow (5 Trụ cột) Giữ Hiệu năng Cao

Ngày: 2026-12-01 · Bản: 1.0 · Brief: ../brief/2026-12-01-1546-restore-tdq-core-behavior.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Đợt tối ưu vừa qua giúp hệ thống gọn hơn nhưng làm rơi bước phân tích, tra cứu, phỏng vấn và kỷ luật thi công liên tục. Đề xuất gộp trọn năm trụ cột vào một đợt nâng cấp gọn nhẹ để kéo lại đầy đủ các hành vi lõi. Giải pháp kết hợp nạp tài liệu theo đúng từng pha và vá ba lỗi phanh tự động siêu nhẹ. Nhờ đó chất lượng và độ liền mạch được phục hồi trọn vẹn mà tốc độ xử lý nhanh vẫn giữ nguyên.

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

- **Mục tiêu:** Khôi phục quy trình phân tích tài nguyên, tra cứu mọi lúc, phỏng vấn hai tầng, thi công liền mạch và tiêu chuẩn mã sạch trên cả hướng dẫn lẫn phanh tự động đa nền tảng. Giữ nguyên trần nạp thường trực, năm kỹ năng, bốn tác nhân và tốc độ luồng xử lý nhanh.
- **Trong phạm vi:**
  - Chốt rào chắn nhận diện yêu cầu mơ hồ và tách rạch ròi giữa phỏng vấn làm rõ với các cổng duyệt tài liệu ngay trong bộ quy tắc cốt lõi.
  - Đóng gói phần hướng dẫn chuyên sâu vào bốn tài liệu tham chiếu gọn nhẹ chỉ nạp đúng pha cần thiết, không gây tốn bộ nhớ cho việc nhỏ.
  - Sửa lỗi nhảy cóc qua bước phân tích, bổ sung hướng dẫn cho trạng thái chờ chọn chế độ thực thi, sửa lỗi thụt dòng gộp nhánh ở mẫu báo cáo và lỗi thiếu công cụ ước lượng tiến độ trong gói phân phối.
  - Bổ sung kiểm tra cấu trúc đặc tả mới đồng nhất ở cả lớp kiểm duyệt thông thường lẫn công cụ nhị phân chạy nhanh trên ba hệ điều hành.
  - Vá ba lỗi mất phanh khi dừng sớm giữa lúc thi công và kích hoạt lại cảnh báo mềm khi gọi hộp thoại hỏi người dùng trái pha mà không tăng số lượng điểm móc sự kiện.
  - Đồng bộ khóa ngân sách, đồng bộ cây thư mục hai bản, cập nhật bản đồ kiến trúc tổng thể và kiểm chứng toàn diện ở mức cao nhất.
- **NGOÀI phạm vi:**
  - Không nâng số phiên bản gói tiện ích khỏi mức hai chấm một chấm không đã thống nhất.
  - Không tạo thêm kỹ năng thứ sáu hay tác nhân thứ năm, không bật lại sự kiện giám sát nặng sau mỗi lệnh như bản cũ.
  - Không khôi phục lớp tương thích đa nền tảng cũ, không ép hỏi chọn luồng cho thay đổi nhỏ rõ ràng, và không tự đẩy nhánh lên kho từ xa.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | CÓ | Đã kiểm toán đối chiếu lịch sử và hiện trạng mã nguồn bằng nhóm chuyên trách trước khi đặc tả |
| Interview | CÓ | Đã phỏng vấn và chốt đủ bốn quyết định thiết kế cùng người dùng, không còn điểm mơ hồ |
| QC độc lập (agent) | CÓ | Người dùng chốt kiểm chứng toàn diện cả hai phía kiểm thử và rà soát bảo mật độc lập |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Luật cốt lõi & miền nghiệp vụ chuẩn hóa | `plugins/tdq-workflow-agy/rules/{AGENTS,domain-deep-workflow,domain-mcp-first}.md` | `AGENTS.md <= 2,500 B` raw LF; tổng always-on `<= 5,000 B`; sạch lỗi R5/R17/i18n |
| 2 | 4 tệp tham chiếu chuyên sâu theo pha | `plugins/tdq-workflow-agy/skills/tdq-deep/references/{analyze-research,interview,build-quality,governance-addons}.md` (mirror LF `skills/...`) | Mỗi file `<= 3,500` token và `<= 500` dòng; khóa trong 3 bản `token-budget.json` với `0` findings |
| 3 | Chuỗi kỹ năng, template & tác nhân đồng bộ | `plugins/tdq-workflow-agy/{skills,agents}/` + `plugin.json` ↔ `tools/patches/agy_manifests.py` | Sửa Phase-Idle Hole, `phase=mode`, broken link, thụt dòng merge; mirror LF 1-1; đạt giới hạn dòng `SKILL_LINE_LIMITS` |
| 4 | Công cụ mô phỏng wave & passthrough `tdq bench` | `plugins/tdq-workflow-agy/scripts/tdq_bench.py`, `hooks/rust/tdq-dispatch/src/cli/{passthrough,mod}.rs`, `docs/tdq/models/registry/` | Gọi `tdq bench simulate` chạy trực tiếp từ plugin & CLI Rust; map đủ `124/124` tệp lõi không thiếu hụt |
| 5 | Luật kiểm tra cấu trúc đặc tả `R19` (Py + Rust) | `plugins/tdq-workflow-agy/scripts/doc_lint.py` (synced `scripts/`) + `hooks/rust/tdq-dispatch/src/cli/doc_lint_cmd.rs` | Spec từ mốc `2026-12-01-1546` thiếu bảng `§1b` (`Research`/`Interview`) hoặc còn câu hỏi mở ở `§7` bị báo `[R19]`; spec cũ không đỏ |
| 6 | Phanh cơ học Rust O(1) & `hooks.json` | `hooks/rust/tdq-dispatch/src/events/{stop_streak,pre_tool_use,session_start}.rs`, `storage.rs`, `plugins/tdq-workflow-agy/hooks.json`, `agy_manifests.py` | Giữ `<= 5` entries / `3` events; `reset_stop_streak()` được reset ở edit/session; `Stop --deep-only` giữ continuation/QC/`subagent`; `[TDQ:ASK]` nhắc mềm đúng pha |
| 7 | Bộ 3 tệp nhị phân Rust đa hệ điều hành | `bin/tdq-dispatch*` và `plugins/tdq-workflow-agy/bin/tdq-dispatch*` | Biên dịch thành công trên Win/Linux/macOS (`<= 4.5 MB`), khớp SHA-256 1-1 giữa 2 thư mục, giữ mode `100755` |
| 8 | Đồng bộ Master Portal & khóa ngân sách | `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `docs/architecture/{index.html,manifest.json}` | `token_budget.py --kiem` `0` findings; `index.html < 260,000 B`; `tdq archify status` trả `current` |
| 9 | Bộ kiểm thử đơn vị & tương đồng mới | Thư mục kiểm thử tự động Python (`unit` + `parity`) và bộ kiểm thử nội bộ Rust | `100%` pass trên Python và `cargo test --locked` 3 OS; `doc_lint` & `i18n_check` `0` vi phạm |
| 10 | Hồ sơ QC mức `ultra` & Báo cáo hoàn công | `docs/tdq/qc/2026-12-01-1546-*.md`, `docs/tdq/reports/2026-12-01-1546-*.{md,html}` | Cả hai tác nhân độc lập xác nhận đạt; manifest báo cáo `current`; plugin validator pass với `0 .pyc` |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| Rules & Always-on | `plugins/tdq-workflow-agy/rules/` | Không (lớp luật nạp vào mô hình) | #1 <!-- i18n-allow: canonical spec section names --> |
| Progressive Skills & Agents | `plugins/tdq-workflow-agy/{skills,agents}/`, `skills/`, `agents/`, `plugin.json`, `tools/patches/` | Rules, Token Budget, Registry | #2, #3 <!-- i18n-allow: canonical spec section names --> |
| Doc Lint R19 & Scripts Parity | `plugins/tdq-workflow-agy/scripts/{doc_lint,tdq_bench}.py`, `scripts/` | Registry (`tdq_bench` map) | #4, #5 <!-- i18n-allow: canonical spec section names --> |
| Rust O(1) Hooks & CLI | `hooks/rust/tdq-dispatch/src/{cli,events,storage}.rs`, `hooks.json`, `bin/` | Progressive Skills (`interview.md` ref), Scripts passthrough | #4, #5, #6, #7 <!-- i18n-allow: canonical spec section names --> |
| Token Lock & Master Portal | `*token-budget.json`, `docs/tdq/models/registry/`, `docs/architecture/` | Rules, Progressive Skills, `tdq_bench.py` | #8 <!-- i18n-allow: canonical spec section names --> |
| Regression & Ultra QC | `tests/`, `docs/tdq/{qc,reports}/` | Toàn bộ 5 module trên | #9, #10 <!-- i18n-allow: canonical spec section names --> |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
flowchart LR
    U["Yêu cầu đầu vào"] --> G{"Rõ ràng và nhỏ gọn?"}
    G -->|"Đủ rõ, không cần hỏi thêm"| FP["Luồng nhanh một lượt (tốn 0 bộ nhớ thêm)"]
    G -->|"Mơ hồ hoặc quy mô vừa và lớn"| AN["Pha Phân tích: đọc tài nguyên + tra cứu"]
    AN --> INT["Phỏng vấn hai tầng tới hết câu hỏi mở"]
    INT -->|"Chốt hồ sơ tóm tắt"| SP["Đặc tả (vẫn tra cứu được + kiểm tra ngược)"]
    SP -->|"Còn câu hỏi mở"| INT
    SP -->|"Duyệt đặc tả"| PL["Lập kế hoạch (đọc thật trước khi viết)"]
    PL -->|"Duyệt kế hoạch + chế độ"| IMP["Thi công liên tục một mạch tới Báo cáo"]
    IMP -.->|"Gọi hộp thoại hỏi giữa lúc thi công"| ASK["Cảnh báo mềm + giữ đường chạy liên tục"]
```

Chi tiết chuyển đổi kiến trúc được thể hiện trong trang xem trước tương tác 4 tầng kèm theo báo cáo đặc tả này.

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Pha tiếp nhận & phân tích | Dễ nhảy cóc qua bước phân tích trong trạng thái rỗng, bỏ qua rà tài nguyên | Chuyển vào trạng thái phân tích ngay sau khởi tạo, kiểm tài nguyên rồi mới viết tóm tắt |
| Quyền tra cứu & phỏng vấn | Chỉ có một dòng gợi ý ngắn, bị lấn át bởi nhiều câu cấm gọi hộp thoại hỏi | Tuyên ngôn tra cứu mọi lúc từ phân tích tới kế hoạch; phỏng vấn hai tầng trước khi chốt |
| Thi công liên tục & phanh tự động | Mất luật chạy một mạch; cảnh báo hỏi trái pha thành mã chết; bộ đếm dừng không reset | Khôi phục luật chạy một mạch bốn ngoại lệ; vá reset và giữ phanh ngay trong năm điểm móc nhẹ |
| Kiểm chuẩn đặc tả & công cụ | Thiếu tệp ước lượng trong gói; mẫu gộp nhánh bị thụt nhầm dòng; thiếu kiểm tra mục bảy | Đóng gói đủ công cụ ước lượng, sửa mẫu gộp nhánh và khóa cấu trúc bảng lộ trình lẫn mục bảy |

## 3. Cách tiếp cận & lý do

- **Chọn:** Kiến trúc phân tầng 5 trụ cột thực hiện gọn trong 1 đợt kết hợp Python parity + Rust O(1) hooks + build 3 OS — **Vì:** giữ `0` chi phí tăng thêm cho Fast Path (`AGENTS.md <= 2,500 B`, always-on `<= 5,000 B`), giữ nguyên `<= 5` hook entries và `5` skills nên không phá vỡ các bất biến tốc độ v2.1.0, đồng thời khắc phục tận gốc cả lỗi văn bản lẫn lỗi đường ray runtime.
- **Đã loại:** Tái sinh skill thứ 6 (`tdq-intake`) và bật lại hook `PostToolUse`/`UserPromptSubmit` trên mọi công cụ — **Vì:** vi phạm hợp đồng `skills == 5`, `events == {SessionStart, PreToolUse, Stop}`, tăng ma sát chọn lane cho tác vụ nhỏ và kéo chậm mọi lượt gọi tool đọc/tìm.

## 3b. Năng lực & công cụ

Kết quả đánh giá từ `tdq skill --match`: chỉ nhận `DÙNG` / `KHÔNG` (+ 1 trong 4 lý do đóng) / `NỀN`; ưu tiên MCP-First.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep` | project/plugin | DÙNG | Pha `analyze`, `implement` và sửa đồng bộ chính kỹ năng điều phối |
| `tdq-spec` | project/plugin | DÙNG | Soạn đặc tả chuẩn R14/R16/R18 kèm Archify BA preview và bổ sung `doc_lint` R19 |
| `tdq-plan` | project/plugin | DÙNG | Lập kế hoạch wave song song sau duyệt Spec và nối `tdq bench` + Pass-1 scaffolder |
| `tdq-qc-report` | project/plugin | DÙNG | QC `ultra`, sửa runbook `qc.md`/`report-template.md`, xuất báo cáo 2 vùng |
| `plugin`, `agy-customizations` | built-in | NỀN | Rà chuẩn cấu trúc plugin `tdq-workflow-agy`, `hooks.json` và `agy plugin validate --strict` |
| Đã xét 30 skill khác | user/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước (Step-by-step):**
  1. Chuẩn hóa luật `AGENTS.md` (LF, `<= 2,500 B`), tách lớp tri thức theo pha vào 4 tệp reference (`analyze-research`, `interview`, `build-quality`, `governance-addons`), cập nhật các `SKILL.md`, `agents/`, và đồng bộ `plugin.json`/`hooks.json` ↔ `agy_manifests.py`.
  2. Tại `pre_tool_use.rs` (`handle_pre_tool_use_with_options`), thêm nhánh khớp `ask_question` vào `handle_ask_tool` khi nhận lệnh qua matcher `PreToolUse` gộp chung; gọi `reset_stop_streak()` trong `handle_edit_guard_v2` (khi ghi file ngoài `idle`) và `session_start.rs` (khi mở/nối phiên khác `idle`).
  3. Tại `stop_streak.rs`, cập nhật `handle_stop_deep_only`: bỏ sớm `empty_json()` cho `continuation_active`, nâng trần lên `streak <= 2`, nhận diện checkbox `- [ ] **Q...**` hoặc `- [ ] Q...` khi `phase == "qc"`, và chỉ tính `has_in_flight` từ `dispatched_count > 0` (`[>]`).
  4. Tại `doc_lint.py` và `doc_lint_cmd.rs`, bổ sung `rule_r19` (chỉ áp cho `docs/tdq/spec/*.md` có slug `>= "2026-12-01-1546"` trừ `<!-- doc-lint: allow R19 -->` hoặc `<!-- spec-skip-r19 -->`): yêu cầu `## 1b. Lộ trình` có dòng `Research` và `Interview` ghi rõ `CÓ`/`BỎ` kèm lý do, và `## 7. Câu hỏi còn mở` không còn dòng hỏi chưa đóng (`- ...?` hoặc nội dung ngoài ghi chú rỗng).
  5. Ship `tdq_bench.py` vào plugin scripts, thêm `"bench" => Some("tdq_bench.py")` ở `passthrough.rs`, map node mới vào `registry/`, cập nhật 3 bản `token-budget.json`, sync LF dual-tree, rebuild 3-OS binary, và chạy QC `ultra`.
- **Độ phức tạp:** Time $O(1)$ cho mọi hook `SessionStart`/`PreToolUse`/`Stop` (đọc trực tiếp JSON state/streak không spawn subprocess); Time $O(N)$ theo số dòng tài liệu Spec cho `doc_lint` `R19` (Space $O(1)$ trạng thái mục).
- **Ca góc hiểm:**
  - *Bẫy `R17` (`doc_lint.py`):* Tránh dùng từ `confirm`, `approve*`, `commit`, `merge` trong cùng mệnh đề có `ask_question`; khi nhắc `quick`/`express`/`mini-plan` cùng `ask_question` phải có `clarify`/`interview`/`disambiguate`/`ambiguity`.
  - *Spec lịch sử trước mốc `2026-12-01-1546`:* Không áp dụng `R19` để không làm đỏ các bài test và tài liệu cũ của kho mã.
  - *Đếm byte `AGENTS.md` trên Windows:* Bắt buộc giữ xuống dòng `LF` vì chuyển sang `CRLF` làm tăng 22+ byte và dễ chạm trần `2,500 B`.
  - *Sửa bug nhánh `tdq_bench.py` khi `cli/mod.rs` passthrough:* Kiểm tra `tdq_bench.py` chạy ổn với `-B -X utf8` khi gọi qua `TDQ_PLUGIN_ROOT` ở dự án ngoài không có thư mục `scripts/` tại root.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ:** Quy trình hiện tại giống chiếc xe đua đã tháo bớt đồ cho nhẹ để chạy rất nhanh, nhưng lỡ tháo luôn bảng hỏi đường và làm tuột dây phanh tay khiến xe hay dừng giữa dốc. Đợt nâng cấp lắp lại bảng vào hộc cửa từng chặng và nối lại phanh tay gọn nhẹ.
- **Thuật ngữ:**
  - *Nạp phân tầng theo pha:* Chỉ mở đúng tờ hướng dẫn của chặng đang làm, giúp chặng làm việc nhỏ gọn không tốn công đọc thêm chữ thừa.
  - *Phanh cơ học hằng số thời gian:* Mảnh kiểm tra siêu nhỏ chạy ngay tức thì tại thời điểm ghi tệp hoặc dừng lượt, không làm chậm thao tác bình thường.
  - *Cổng kiểm tra cấu trúc đặc tả mới:* Hàng rào tự động bảo đảm từ mốc mới trở đi không bản đặc tả nào bỏ sót phần hỏi đáp hay còn câu hỏi treo trước khi lập kế hoạch.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định (ISO-8601 stderr), tắt qua `TDQ_LOG=0` (và không để rò biến `TDQ_LOG=0` khi chạy bộ test `pytest`).
- Không placeholder/`TODO` stub; mọi hàm mới không quá `50` dòng; giữ nguyên `version == "2.1.0"`, giữ `0 .pyc` và `0 __pycache__` trong `plugins/tdq-workflow-agy/`.
- Mọi luật trong `plugins/tdq-workflow-agy/{rules,skills,agents}/` phải viết bằng tiếng Anh; mọi ví dụ/tiêu đề mẫu tiếng Việt giữ nguyên phải gắn `<!-- i18n-allow -->`; mọi file trong `skills/` và `agents/` đồng bộ `LF` 1-1 giữa thư mục plugin và thư mục gốc.

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (trích từ `docs/kien-truc.md`):
- *"Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI."* — chạm ở các rule/skill gọi `tdq state` và Rust `storage.rs`.
- *"Luật trong `skills/`, `agents/` viết TIẾNG ANH cố định... cụm `i18n-allow` là cửa miễn cho chuỗi user thấy giữ nguyên từng chữ."* — chạm ở 4 tệp reference mới và các `SKILL.md` cập nhật.
- *"Mọi ngưỡng số ở §6 của spec mới phải có `Đo trước` và `Dự phòng nếu trượt`."* — chạm ở `spec-template.md` và `doc_lint` R14/R19.
- *"Kiến trúc thuần Antigravity `AGY-Native`: 5 entries trên 3 events (`SessionStart`, `PreToolUse`, `Stop`), `AGENTS.md <= 2,500 B` + 5 progressive skills + 4 agents."* — chạm ở `hooks.json`, `agy_manifests.py`, `AGENTS.md`, `tdq-deep/references/*`.
- *"Ưu tiên `dev` làm `nhanh_goc` mặc định; `vung-cham` lúc thi công và `tron-bo` sau vòng sửa QC cuối."* — chạm ở `build-quality.md`, `qc.md`, và quy trình kết thúc.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Thêm ký tự vào `AGENTS.md` làm vượt `2,500 B` hoặc đổi sang `CRLF` | Fail `test_agy_v2_budget.py` | Rút gọn văn bản cũ, ghi bắt buộc định dạng `LF`, kiểm `read_bytes()` ngay |
| Câu chữ phỏng vấn dính từ `confirm`/`approve` cùng `ask_question` | Fail `doc_lint` `[R17]` trên Python + Rust | Dùng `clarify`/`interview`/`disambiguate`; chạy `doc_lint` trên cả `rules/` lẫn `skills/` |
| Đổi `Stop --deep-only` hoặc `doc_lint` R19 làm vỡ test parity/unit sẵn có | Fail `cargo test` hoặc `pytest` parity | Giữ `R19_MOC = "2026-12-01-1546"`, kiểm tra toàn bộ `tests/test_rust_parity_*.py` & `test_install_agy_v2.py` |
| Thêm `tdq_bench.py` vào plugin nhưng quên map vào `registry/nodes/` | Master Archify báo `coverage_gaps` | Tạo node tương ứng trong `docs/tdq/models/registry/` và chạy `tdq archify sync-master` |

## 6. QC & Definition of Done

Mọi ngưỡng số BẮT BUỘC có `Đo trước` và `Dự phòng nếu trượt` (R14).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Ngân sách Always-on (`AGENTS.md` & tổng) | `AGENTS.md <= 2,500 B` raw LF; tổng always-on `<= 5,000 B`; `test_agy_v2_budget.py` 100% pass (`5` skills, `4` agents, `5` entries / `3` events) | `AGENTS.md` = `2,437 B`; tổng ~`3,503 B`; `5/5` pass (`0.06s`) | Chuyển diễn giải phụ sang `domain-deep-workflow.md` để giữ `AGENTS.md <= 2,480 B` |
| Q2 | Khóa token 4 tệp reference mới & mirror LF | 4 tệp ref mới đạt `<= 3,500` token/file & `<= 500` dòng; `token_budget.py --kiem` `0` findings trên 3 bản lock; mirror LF `100%` khớp giữa `plugins/` và gốc | `token_budget.py --kiem` `checked=6 findings=0` | Tách phần bảng ví dụ thừa hoặc nén lặp để mỗi tệp `<= 3,200` token |
| Q3 | Giới hạn dòng & Sạch linter toàn diện | `SKILL_LINE_LIMITS` giữ nguyên (`tdq-deep/spec/qc <= 100 L`, `tdq-plan/setup <= 132 L`); `doc_lint.py` `0` lỗi trên cả `plugins/.../rules/` (`domain-deep-workflow.md` sạch R5) & `skills/`; `i18n_check.py` `0` lỗi | `domain-deep-workflow.md` đang `1` lỗi R5 (48 từ tại L25); `tdq-deep=38L`, `tdq-spec=28L`, `tdq-plan=27L` | Dời chi tiết sâu xuống tệp `references/*.md` và giữ đường dẫn + bất biến ở `SKILL.md` |
| Q4 | Luật `doc_lint` `R19` tương đồng 1:1 Py ↔ Rust | Cả Python `doc_lint.py` và Rust `tdq lint` bắt đúng spec `>= R19_MOC` thiếu bảng `§1b` (`Research`/`Interview`) hoặc còn mục `§7` mở, nhưng bỏ qua spec cũ | `0` rule `R19` trên `doc_lint.py` và `doc_lint_cmd.rs` | Kiểm khớp regex/biểu thức đối chiếu từng test case parity trước khi build 3 OS |
| Q5 | Passthrough `tdq bench` & Node Registry | `tdq bench simulate` chạy trực tiếp từ plugin & Rust CLI trả `exit 0`; `124/124` tệp lõi không thiếu hụt | `plugins/.../scripts/tdq_bench.py` = `False` (`0` hit); registry hiện phủ `123/123` | Nhúng đầy đủ phụ thuộc nội bộ của `tdq_bench.py` (đã có `tdq_ten_lenh.py`) và kiểm chạy độc lập ở `tmp_path` |
| Q6 | Phanh Rust O(1): `reset_stop_streak`, `Stop`, `[TDQ:ASK]` | Unit tests chứng minh: `edit/session` reset streak; `Stop` chặn continuation/`subagent` `[~]`/`qc` Q-box tới `streak <= 2`; `ask_question` nhắc `[TDQ:ASK]` ở `implement/qc` & mở ở `analyze/spec/plan` | `handle_ask_tool` dead code ở v2 (`hooks.json` thiếu `\|ask_question`); `reset_stop_streak` không có caller hoạt động | Kiểm tra `hooks.json` vẫn đúng `5` entries / `3` events theo `test_install_agy_v2.py` |
| Q7 | Build & đồng bộ 3-OS binary + Parity Tests | `cargo clippy --all-targets -- -D warnings` `0` cảnh báo; `cargo test --locked` 100% pass trên Win/Linux/macOS (`<= 4.5 MB`, SHA-256 khớp 1-1, `100755`) | Windows Rust binary tests `5/5` pass (tổng `113` unit+bin); chưa chứa fix mới | Đóng băng diff trên Rust nếu lỗi nền tảng, sửa trực tiếp và build lại đồng thời 3 máy |
| Q8 | Master Architecture Portal & Tốc độ CLI | `docs/architecture/index.html < 260,000 B`; `tdq archify status` trả `current`, `coverage_gaps = []`, trung vị `<= 45 ms` trên Windows | `index.html = 246,969 B`; Rust `status` trước đó `42 ms` (`<= 45 ms`), `123/123` | Tối ưu lazy slice hoặc kiểm lại `manifest.json` sau `sync-master` |
| Q9 | Trọn bộ `pytest`, `sync-master` & `agy plugin validate` | Trọn bộ `pytest -n 8 --dist=loadgroup` `100%` pass (gồm `test_core_behavior_recovery.py`); `sync_plugin_scripts.py --check` `0 drift`; `agy plugin validate --strict` pass; `0 .pyc` | Bộ suite v2.1.0 đang xanh trên `dev`, `0 .pyc`, `validate` pass `2.1.0` | Không export `TDQ_LOG=0` khi chạy `pytest`; xử lý từng suite đỏ rồi chạy lại trọn bộ |
| Q10 | QC độc lập mức `ultra` (Tester + Red-Team) | Cả `tdq-qc-tester` và `tdq-reviewer` ký duyệt `PASS`, kiểm chứng `report-template.md:16-21` và hành vi thực tế các luồng lõi | Phiên trước `ultra` pass sau 2 vòng sửa harden | Giải quyết triệt để mọi phát hiện từ Red-Team rồi chạy lại vòng kiểm chứng cuối trước khi báo cáo |

DoD: Hoàn tất đủ 10 nhóm đầu ra §2, toàn bộ Q1–Q10 đạt ngưỡng PASS trên cả Python và Rust 3 OS, trọn bộ test & plugin strict validate pass với `0 .pyc`, Master Portal đạt `current` `124/124`, và cả hai tác nhân QC độc lập (`tdq-qc-tester` + `tdq-reviewer`) đều kết luận PASS.

## 7. Câu hỏi còn mở

(Không có — toàn bộ 4 quyết định thiết kế đã được chốt trong brief; đủ điều kiện chuyển thẳng sang lập kế hoạch sau khi người dùng duyệt đặc tả này.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-01-1546-restore-tdq-core-behavior-preview.manifest.json -->
<!-- manifest_digest: d9c9fa934ef63ad9bba54cd85258365e4259806dd9bfa9b940068cabdcc3ba5d -->
<!-- tdq-archify-binding:end -->