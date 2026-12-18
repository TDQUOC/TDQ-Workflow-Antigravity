# BÁO CÁO — Nghiên cứu Chuẩn Trình Bày Súc Tích, Thân Thiện cho Antigravity trong TDQ-Workflow

Ngày: 2026-12-18 · Mã yêu cầu: `2026-12-18-0500-research-friendly-concise-ai-presentation` (9 mục Plan & DoD tick đủ: T1.1..T3.2, Q1..Q4) · Domain: deep-research · Persona: Technical Communication & UX Writing Researcher · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Cảm giác khó hiểu và khô cứng không đến từ công cụ nén lệnh hay bộ thu gọn công cụ mở rộng. Nguyên nhân nằm ngay trong quy trình hiện tại do luật nền viết kiểu điện tín, tiêm mã máy từ hook và áp lực đếm chữ khiến câu văn bị dịch gượng. Đợt nghiên cứu hoàn toàn chỉ đọc, tổng hợp sáu quy tắc đối tượng kép cùng năm cặp mẫu tiếng Việt giúp người mới hiểu ngay mà chuyên gia vẫn quét nhanh.

**Trước request (trạng thái/flow):** Người dùng gặp tình trạng phản hồi của trợ lý vừa khó nắm ý vừa thiếu tự nhiên ngay cả khi yêu cầu viết ngắn gọn, đồng thời chưa phân định được vấn đề xuất phát từ bộ nén lệnh dòng lệnh, công cụ thu gọn mở rộng hay quy tắc nội bộ.

**Sau request (trạng thái/flow):** Hoàn tất bản đồ nguyên nhân gốc gắn từng dòng mã nguồn và bộ chuẩn trình bày đối tượng kép (giữ nguyên toàn bộ mã nguồn sản phẩm):
- **Minh oan công cụ hiệu năng:** Công cụ nén lệnh shell chỉ rút gọn đầu ra dòng lệnh và bộ thu gọn công cụ mở rộng chỉ cắt bớt siêu dữ liệu khi liệt kê công cụ, hoàn toàn không chạm câu chữ trả lời trong chat.
- **Định vị bốn nút thắt thật sự:** Văn phong điện tín trong quy tắc nền, thẻ mã máy từ hook đầu lượt, tài liệu giao tiếp bị bỏ sót ở bước mở đầu và bẫy dịch danh từ từ cổng đếm từ là thủ phạm trực tiếp.
- **Chuẩn hóa từ 24 nguồn quốc tế sống:** Kết hợp tiêu chuẩn ngôn ngữ rõ ràng, thói quen đọc lướt, phong cách bạn đồng nghiệp am hiểu và kỹ thuật điều khiển giọng trợ lý AI năm 2025–2026 thành sáu quy tắc cân bằng cho người mới lẫn chuyên gia.
- **Năm cặp mẫu Trước và Sau tiếng Việt:** Phủ đủ năm tình huống hội thoại thực tế kèm ma trận sáu hạng mục ưu tiên để làm cơ sở quyết định ở đợt nâng cấp riêng nếu cần.

```mermaid
flowchart LR
    RCA["Kiểm toán 17+ tệp nội bộ và 4 báo cáo"] --> Clean["Minh oan công cụ nén lệnh và mở rộng"]
    RCA --> Culprits["Định vị 4 nút thắt luật nền, hook, tiết lộ muộn và đếm chữ"]
    SOTA["24 nguồn quốc tế HTTP 200"] --> Rules["Bảng mâu thuẫn 2 chiều và 6 quy tắc kép"]
    Culprits --> Rules
    Rules --> Samples["5 cặp mẫu Trước và Sau tiếng Việt cùng Ma trận Tác động"]
```

**Đã test gì / Phương pháp kiểm chứng:**
- Kiểm toán chỉ đọc trên đĩa đối với `scripts/rtk_integration.py`, `hooks/rust/tdq-dispatch/src/events/pre_tool_use/rtk.rs`, `guards.rs`, `scripts/caveman_config.py`, `scripts/tdq_mcp_shrink.py`, `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}`, `skills/tdq-deep/{SKILL.md,references/{soul,interview,product-discovery,build-quality}.md}`, `skills/tdq-qc-report/references/presentation-standards.md`, `hooks/rust/tdq-dispatch/src/events/{session_start.rs,pre_tool_use/mod.rs}`, `storage.rs`, `protocol.rs`, `vi_prose.rs`, `tools/patches/gate_guidance.json`, `docs/tdq/brief/2026-12-15-2334-sdd2-2lane-lech-governance.md` và `4` báo cáo gần đây dưới `docs/tdq/reports/`.
- Truy vấn trực tiếp qua `tavily-primary` và kiểm tra sống `HTTP 200` (kèm kiểm tra loại trang `<meta http-equiv="refresh">`) bằng Python cho toàn bộ `24` URL thuộc `Tier 1/2` trong `sources.jsonl` trên `16` `origin` độc lập, đối chiếu tối thiểu `2` nguồn độc lập cho từng luận điểm ngoài kho.
- Kiểm định độc lập `2` vòng mức `ultra` (`QC-RES`) với `tdq-qc-tester` và `tdq-reviewer` Red-Team; xử lý trọn vẹn `3 MED / 4 LOW` (Vòng 1 tester) và `2 CRIT / 3 HIGH / 1 MED` (Vòng 1 reviewer) trước khi tái kiểm đạt `0 CRIT/HIGH/MED`.
- Chạy `tdq lint` cho `spec`, `plan`, `research`, `qc` và `reports`; chạy `tdq archify render --type drilldown`, `tdq archify verify`, `scripts/tdq_meta_gate.py --files`, `tdq verify --all --serial --no-cache`, `git status --porcelain -- hooks plugins scripts skills rules tests .github tools` và rà `0 .pyc`.

**Kết quả test / Kết quả kiểm chứng:**
- **Kiểm định độc lập Vòng 2 (`QC-RES` `ultra`):** Cả `tdq-qc-tester` (`e9099541`) và `tdq-reviewer` (`475756fa`) cùng trả **`VERDICT: PASS`** (`0 CRIT / 0 HIGH / 0 MED`); hoàn tất `4/4` tiêu chí DoD (`Q1..Q4`) và `5/5` yêu cầu Spec (`M1..M5`).
- **Sổ nguồn & Chứng cứ:** `24/24` URL trả sống `HTTP 200` (`0` link chết, `0` trang chuyển hướng rỗng, `16` `origin` độc lập gồm ISO/IPLF, DEMA, Digital.gov, GOV.UK GDS, UK ONS, NN/g, Google Developers, Microsoft Learn, Mailchimp, Diátaxis, Anthropic Claude, OpenAI Developers, ACL Anthology, Springer, NCBI PMC, ACM CHI '24/arXiv); `22/22` bản ghi `evidence.jsonl` không trùng ID gắn `100%` thẻ nhận thức (`19 [Verified]`, `3 [Inferred]`).
- **Khuôn mẫu & Văn phong (`tdq lint`):** Đạt `0 violation(s), exit 0` trên toàn bộ tài liệu Spec, Plan, Research, QC và Report (`reference-templates-vi.md` phủ `5/5` bối cảnh `1A`, mật độ backtick phần Sau ở Báo cáo là `1.26/100w <= 3/100w`).
- **Ranh giới chỉ đọc & Archify:** `0` tệp chỉnh sửa hoặc tạo mới ngoài `docs/tdq/` và `docs/workinglog/`, `0 .pyc`, `tdq archify verify` xác nhận `current`, `tdq_meta_gate.py --files` PASS và `tdq verify --all` PASS toàn bộ `spec-ledger`.

**Đầu ra:** `docs/tdq/research/2026-12-18-0500-research-friendly-concise-ai-presentation.md`, `docs/tdq/qc/2026-12-18-0500-research-friendly-concise-ai-presentation.md` · **Tạo tác:** `docs/tdq/artifacts/2026-12-18-0500-research-friendly-concise-ai-presentation/` (`sources.jsonl`, `evidence.jsonl`, `reference-templates-vi.md`, `report-drilldown.json`, `shards/`) · **Archify / Hologram HTML:** `docs/tdq/reports/2026-12-18-0500-research-friendly-concise-ai-presentation.html`

**Giới hạn:**
- Đợt này tuân thủ đúng cam kết `0` chỉnh sửa đối với mã nguồn, `rules/`, `skills/`, `hooks/`, `scripts/` hoặc template vận hành của TDQ-Workflow; mọi đề xuất ở Ma trận Tác động và Bộ `6` quy tắc mang nhãn `[Inferred]` để người dùng quyết định có mở request áp dụng riêng hay không.
- Ghi nhận riêng về việc tham số `effort` trên `Claude Opus 5` không tự rút ngắn độ dài câu trả lời hiện mới có `1` nguồn gốc (`web:anthropic-claude`), do đó giữ nhãn `[Inferred]` khi khái quát sang các dòng model khác.
- Tác động giảm thời gian đọc hiểu của bộ mẫu tiếng Việt trên nhóm lập trình viên Việt Nam hiện mới suy luận hợp lý từ chuẩn quốc tế và đối chiếu báo cáo thực tế (`[Inferred]`), chưa đo thử nghiệm A/B trực tiếp trên người dùng thật.

**Lệch spec chờ duyệt:** `0` (`tdq state lech list`: `no spec deviation recorded`).

**Git:** chưa commit (đang dừng trên nhánh `docs/research-friendly-concise-ai-presentation` gốc `b6ba8ac0`, chờ bạn xác nhận `"commit"` hoặc `"chưa"`).

## Thời gian
```text
Request `2026-12-18-0500-research-friendly-concise-ai-presentation` · lane full · opened at 2026-12-18T05:02:34+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| analyze | 6 min | 2 min [partial] | 16s [partial] | — [unavailable] | 2 min [partial] | 4 min [partial] | 1 |
| spec | 6h 23min | 9 min [partial] | 36s [partial] | — [unavailable] | 9 min [partial] | 6h 15min [partial] | 1 |
| plan | 21 min | 3 min [partial] | 43s [partial] | — [unavailable] | 3 min [partial] | 18 min [partial] | 1 |
| implement | 6 min | 6 min [partial] | 3 min [partial] | — [unavailable] | 6 min [partial] | 0s [partial] | 1 |
| qc | 10 min | 10 min [partial] | 4 min [partial] | — [unavailable] | 10 min [partial] | 5s [partial] | 1 |
| Total | 7h 07min | 29 min [partial] | 9 min [partial] | — [unavailable] | 29 min [partial] | 6h 37min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
Chat interview wait: 5 min (1 turn(s))

## Agent Role Telemetry

No agent role telemetry recorded yet.
```

## Thân PR
KHÔNG ÁP DỤNG (thuần nghiên cứu chỉ đọc, `0` sửa đổi mã nguồn sản phẩm)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-18-0500-research-friendly-concise-ai-presentation.manifest.json -->
<!-- manifest_digest: 7a8aeadebc38a5a9ee1d128968c13baf70849a1783fb296c4115bd607f1ea9e0 -->
<!-- tdq-archify-binding:end -->