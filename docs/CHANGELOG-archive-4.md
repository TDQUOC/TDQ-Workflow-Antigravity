# Changelog — bản lưu trữ 4

Bản 0.78.0 đến 0.62.0, tách khỏi `CHANGELOG.md` để giữ file chính dưới trần R6 500 dòng. Mới nhất trên cùng, chữ nghĩa copy nguyên văn.

## 0.78.0 — 2026-10-20

Quyền Tự Quyết Cổng LSP, Tự Cài Dependency & Bảo Toàn Quy Tắc Qua Compaction.
Kế hoạch: `docs/tdq/plan/2026-10-20-1200-tu-quyet-lsp-gate.md`.

- **Toàn quyền tự quyết cổng LSP (`tdq-intake`, `tdq_state.py`).** Tự động áp dụng `--bo-qua-lsp` cho tài liệu, nghiên cứu, dọn dẹp và cài đặt MCP. Với dự án lập trình, Agent tự phân tích kịch bản và tự quyết định bỏ qua an toàn nếu tham chiếu nội tệp.
- **Tự động tìm kiếm & cài đặt dependency LSP (`uu-tien-tim-kiem.md`).** Khi thiếu Language Server, Agent có quyền tự động tìm kiếm và cài đặt (`npm`, `uv`, `pipx`, `brew`). Hoàn tất môi trường cho task mà không cần hỏi người dùng.
- **Cơ chế bảo toàn qua Compaction (`session_start.py`).** Tiêm nguyên tắc `LSP-Autonomy` vào khối neo phục hồi `[TDQ:ANCHOR]`. Đảm bảo Agent không bị mất ngữ cảnh tự quyết sau khi nén phiên.

## 0.77.0 — 2026-10-20

Tự Động Mang Theo & Hợp Nhất File Docs và Graphify Khi Đổi Nhánh (Auto-Carry Zone).
Kế hoạch: `docs/tdq/plan/2026-10-20-1145-auto-carry-docs-graphify.md`.

- **Mở rộng Vùng Tự Động Mang Theo (`tdq-intake`, `nhanh-request.md`).** Cho phép tự động chuyển nhánh khi working tree dirty thuộc `docs/**`, `*.md`, `logs/**`, `*.log`, `graphify-out/**`. Không dừng lại hỏi người dùng nếu không có dirty ở mã nguồn.
- **Tự động Commit & Merge khi Kết thúc Request (`report-template.md`).** Các thay đổi dirty ở tài liệu và đồ thị graphify được tự động add/commit hoặc merge về nhánh gốc. Tránh việc git switch bị chặn và triệt tiêu các hộp thoại xác nhận lặp lại.
- **Đồng bộ Quy Tắc Toàn Cục (`scripts/tdq_setup.py`, `CLAUDE.md`).** Bổ sung điều luật auto-carry zone vào `KHOI_HUONG_DAN` ghim tự động vào `CLAUDE.md` giúp toàn bộ phiên làm việc tuân thủ nhất quán.

## 0.76.0 — 2026-10-20

Ưu tiên MCP & Kỹ năng MCP Toàn Cục, Pre-flight Check, Auto-Setup Incremental & Auto-Update Plugin.
Kế hoạch: `docs/tdq/plan/2026-10-20-1115-uu-tien-mcp-auto-setup.md`.

- **Nguyên tắc Toàn cục MCP-First (`scripts/tdq_setup.py`, `CLAUDE.md`).** Bổ sung điều luật bắt buộc trong `KHOI_HUONG_DAN`. Luôn ưu tiên dùng MCP và bộ kỹ năng MCP trong spec, plan và thực thi cho môi trường chuyên biệt (Roblox, Unity, Chrome DevTools, DB, Docker).
- **Khối Neo Phục Hồi sau Nén (`session_start.py`).** Tiêm nguyên tắc `MCP-First` vào khối `[TDQ:ANCHOR]` khi phiên làm việc bị nén (`compact`) hoặc phục hồi (`resume`), chống tình trạng Agent quên công cụ.
- **Cẩm nang Pre-flight Connection Check (`mcp-first-guide.md`).** Chuẩn hóa kịch bản kiểm tra kết nối (cổng 9222 Chrome CDP, socket Unity, bridge Roblox Studio). Bổ sung câu thông báo hướng dẫn người dùng bật server khi chưa mở.
- **Tự động Setup Bù khi Đổi Version (`tdq_setup.py`).** Nâng cấp `tu_dong_cap_nhat_khi_doi_phien_ban` và `thuc_hien_setup_bu`: Tự động so sánh phiên bản cũ/mới, cài bù shim, ghim instruction, đồng bộ cấu hình Codex và kiểm thử hook dry-run.
- **Hook SessionStart Tự động Cập nhật Plugin (`session_start.py`).** Tự động phát hiện bản cài plugin scope user cũ hơn mã nguồn repository. Kích hoạt cập nhật CLI hoặc đồng bộ cache trực tiếp không cần thao tác thủ công.

## 0.75.0 — 2026-10-20

Nâng cấp Graphify Full Extraction, Wiki Provenance & Cấu hình Custom Provider An toàn.
Kế hoạch: `docs/tdq/plan/2026-10-20-0032-graphify-full-wiki-search.md`.

- **Cấu hình Custom Provider an toàn & Degraded Runner (`tdq_graphify.py`, `docs/tdq/config.json`).** Bổ sung cấu hình `GRAPHIFY_CUSTOM_PROVIDER` (`enabled`, `endpoint`, `model`, `api_key_env`). API key chỉ đọc từ biến môi trường, tuyệt đối không lưu secret trong repo/config/manifest/log. Tự động kích hoạt chế độ `code-only degraded` kèm hướng dẫn chi tiết khi chưa cấu hình hoặc thiếu API key, đảm bảo không ngắt quãng workflow. Khi cấu hình hợp lệ nhưng lệnh extraction/wiki thất bại, hệ thống fail-closed và cảnh báo sử dụng LSP + grep.
- **Quy trình Full Extraction Transaction & Wiki Provenance.** Hợp nhất toàn bộ luồng full extract và export wiki vào một transaction kiểm soát tính tươi mới (freshness). Xác thực tính toàn vẹn dựa trên mã băm nội dung mã nguồn, tài liệu, ignore file, provider endpoint/model và sự hiện diện của wiki (`graphify-out/wiki/index.md`). Loại trừ output wiki khỏi đầu vào để triệt tiêu nguy cơ self-ingest.
- **Tích hợp Tự khởi tạo & Bậc 7 Kiểm tra Tìm kiếm.** Đồng bộ `tdq_setup.py` và `tdq_lsp.py` nhận diện trạng thái full fresh vs degraded, bảo vệ bộ tìm kiếm 3 tầng không dùng đồ thị/wiki cũ khi chưa đồng bộ.
- **Benchmark A/B 3 Biến thể & Phán quyết Giữ nguyên Selector 3 Tầng.** Khảo sát thực nghiệm đo lường 3 cấu hình (code-only, full, full+wiki) trên TDQ-Workflow và Photoboth360. Dữ liệu chứng minh Graphify hỗ trợ tốt bản đồ cấu trúc macro và community wiki nhưng ngữ cảnh BFS từ CLI chưa vượt trội so với LSP/grep, quyết định giữ vững thứ tự tìm kiếm 3 tầng chuẩn.

## 0.74.0 — 2026-10-19

Tích hợp Chrome DevTools MCP tự động hóa & Bộ đôi kỹ năng Trình duyệt Chuyên sâu.
Kế hoạch: `docs/tdq/plan/2026-10-18-1630-feasibility-enable-devtoolmcp.md`.

- **Cấu hình & Tự động hóa Chrome DevTools MCP (`tdq_devtool_mcp.py`).** Bổ sung cờ cấu hình `ENABLE_DEVTOOL_MCP` trong `.claude-plugin/plugin.json`. Hỗ trợ kiểm tra phi chặn (< 30ms) tại `session_start.py` và auto-setup zero-prompt `~/.claude.json`. Cấp quyền wildcard `mcp__chrome-devtools__*` trong `settings.json` và tạo profile cách ly `~/ChromeDevProfile`. Tự động khởi chạy Chrome ở chế độ nền khi CDP port 9222 chưa mở.
- **Kỹ năng Kiểm thử Trình duyệt Phân vùng 5 lớp (`tdq-browser-test`).** Ra mắt skill kiểm thử E2E UI/UX theo quy trình 5 lớp. Bao gồm: Visual Layout, Interactive Elements, Responsive Breakpoints, Console/Network Errors, Accessibility/Contrast. Chống kiểm thử sơ sài, đảm bảo web mượt mà và không lỗi ẩn.
- **Kỹ năng Cào Dữ liệu & Nghiên cứu Web Phòng thủ (`tdq-browser-research`).** Ra mắt skill trích xuất dữ liệu và Deep Research web chuyên sâu. Trang bị cơ chế Adaptive Polling và Exponential Backoff Timeout. Tự động phục hồi khi trang tải chậm hoặc SPA rendering phức tạp.
- **Tài liệu Hướng dẫn & Tích hợp Setup.** Bổ sung cẩm nang `chrome-devtools-mcp-guide.md` tại `skills/tdq-setup/references/`. Tích hợp kiểm tra tự động vào quy trình `tdq_setup.py`.

## 0.73.1 — 2026-10-18

Bảo tồn tinh túy kiến trúc TDQ Workflow & Xác thực Đa nền tảng Cross-Platform.
Kế hoạch: `docs/tdq/plan/2026-10-18-0056-kiem-thu-cross-platform.md`.

- **Xác thực Đa nền tảng Thực tế (Cross-Platform Verification).** Kiểm thử trực tiếp qua SSH trên cả 3 môi trường phân tán: Windows 11 Host, macOS Sequoia Apple Silicon (ARM64) và Linux Ubuntu (x86_64). Đồng bộ mã nguồn, cache plugin, chạy 100% xanh bộ test suite cốt lõi (0.07s trên macOS, 0.18s trên Linux) và khởi tạo dự án mẫu thành công.
- **Bản thiết kế Bất biến & 6 Trụ cột Tinh túy (`tinh-tuy-tdq-workflow.md`).** Chuẩn hóa văn bản kiến trúc bảo tồn vĩnh viễn các giá trị cốt lõi. Tài liệu bao gồm: Hiệu năng thực thi (Stop-Batching, NTFS Junctions), Kỷ luật ngữ cảnh (Strategic Compaction, Digest <= 1.500 chars), An toàn song song (TCAS AST Collision). Đồng thời quy định: Học tập có kiểm duyệt (Governed Harvest), Clean Code Invariants & Soul, và Đội ngũ 6 Subagents phân nhiệm theo Least Privilege.

## 0.73.0 — 2026-10-18

Nâng cấp toàn diện TDQ Workflow từ Master Blueprint chắt lọc tinh hoa Everything Claude Code (ECC).
Kế hoạch: `docs/tdq/plan/2026-10-18-0009-nang-cap-toan-dien-tdq-workflow.md`.

- **Stop-Batching Architecture (Tầng 2 Hook).** Chuyển đổi kiểm tra cú pháp và doc_lint sang ghi đệm buffer tạm (`stop_batch_checker.py`). Cơ chế chỉ chạy gộp một lần tại sự kiện `Stop`, giảm 99.6% độ trễ trên Windows 11 (0.26 ms vs 70.6 ms).
- **Strategic Compaction Gate (Tầng 2 Hook).** Tích hợp bộ đếm trọng số tiêu thụ ngữ cảnh (`strategic_compact_gate.py`). Cảnh báo nén phát ra tại ranh giới tự nhiên (`spec_approved`, `plan_approved`, `wave_transition`), không đứt gãy mạch TDD.
- **Document Placement Gate (Tầng 2 Hook).** Cưỡng chế kỷ luật không gian lưu trữ (`doc_file_gate.py`), chặn đứng tình trạng agent tự ý xả các tệp Markdown rác ngoài các thư mục quy định (`docs/tdq/`, `docs/workinglog/`, `skills/`, `agents/`, `tests/`).
- **TCAS AST Import Collision Avoidance (Tầng 3 CLI).** Nâng cấp `tdq_team.py` bóc tách quan hệ import tĩnh bằng `ast.parse` (`detect_tcas_collision`). Tự động phân tách wave cho các task phụ thuộc ngầm nhằm triệt tiêu xung đột ngữ nghĩa.
- **NTFS Directory Junction Sharing (Tầng 3 CLI).** Tự động chia sẻ `node_modules` và `.venv` từ repo gốc vào worktree qua `mklink /J` trên Windows 11, rút ngắn thời gian cấp phát worktree từ 120s xuống dưới 10 mili-giây.
- **Governed Continuous Learning CLI (Tầng 3 CLI).** Ra mắt `scripts/tdq_harvest.py` với vùng cách ly `docs/tdq/knowledge/candidates/` và quy trình kiểm duyệt CLI thủ công ngăn ngừa 100% rủi ro Memory Poisoning.
- **Đội Ngũ 6 Subagents Tinh Hoa & Clean Code Invariants (Tầng 1 Luật).** Chuẩn hóa JSON Schema `TDQ_HANDOFF_PAYLOAD` (< 200 tokens). Bổ sung 3 subagent mới (`tdq-security-reviewer`, `tdq-build-resolver`, `tdq-refactor-cleaner`). Tích hợp luật đối kháng `Adversarial Skeptic` (Fail-Closed >= 0.80) và Clean Code Invariants vào `soul.md`.

## 0.72.0 — 2026-10-17

Nâng cấp toàn diện hệ thống TDQ Workflow từ nghiên cứu kiến trúc và giải thuật ECC v2.2.3.
Kế hoạch: `docs/tdq/plan/2026-10-17-1741-nang-cap-tdq-toan-dien.md`.

- **Windows Parity & UTF-8 Stdio.** Mở rộng matcher `Bash|PowerShell` trong `hooks/hooks.json` cho `PreToolUse` (bash_gate) và `PostToolUse` (search_observe). Nâng cấp `utf8_io.py` ép UTF-8 cho cả `sys.stdin` an toàn trên Windows locale cp1252. Bao bọc quote-path chống lỗi khoảng trắng thư mục trên launcher Antigravity. Tách lọc wrapper `<TDQ_WORKFLOW>` từ OpenCode ngăn kích hoạt nhầm duyệt.
- **Protocol đo lường Dispatcher (O08) & Phán quyết NO-GO.** Thiết lập protocol đo lường paired runs baseline vs candidate trên Windows host. Thực nghiệm 10 runs đạt speedup 48.67% nhưng vi phạm tương đương ngữ nghĩa (equivalence FAIL); đưa ra phán quyết NO-GO chính xác, bảo toàn trọn vẹn kiến trúc hook riêng rẽ hiện hành (`bash_gate.py` và `search_gate.py`).
- **Hợp đồng kiểm duyệt nghiêm ngặt (Strict Provenance).** Chuẩn hóa cơ chế phê duyệt: cấm suy luận approval từ text phi nhân tạo, notification hay trích dẫn; kích hoạt re-approval khi scope hoặc plan bị thay đổi ngữ nghĩa.
- **Phân định kết quả QC (Anti-False Clean PASS).** Bổ sung `ANTI-6` trong `qc.md` và `test_plan_tick.py`, nghiêm cấm coi timeout, crash, missing hay unknown/unverified là clean PASS.
- **Bộ phân tích ngân sách 4 chiều.** Nâng cấp `search_rules.py` với ngân sách 4 chiều (`input_chars`, `work_units`, `nesting`, `output_items`), chặn an toàn lệnh malformed/unknown không cấp credit khái niệm.
- **Tối thiểu hóa dữ liệu & Logging ISO chuẩn hóa.** Chuẩn hóa ISO timestamp trên stderr, hỗ trợ tắt sạch qua `TDQ_LOG=0`. Giảm thiểu dữ liệu mang vác trong turn ledger và context hook.
- **Khung đánh giá Offline & Knowledge Contract.** Xây dựng bộ công cụ eval hoàn toàn offline (`tdq_eval.py`, `evals/tdq-upgrade-offline.json`) và hợp đồng quản lý tri thức (`tdq_knowledge.py`).

## 0.71.0 — 2026-10-16

Áp dụng nâng cấp triết lý và kiến trúc Andrej Karpathy vào TDQ Workflow.
Kế hoạch: `docs/tdq/plan/2026-10-16-1410-nang-cap-triet-ly-karpathy.md`.

- **Kỷ luật phẫu thuật cấp dòng (Surgical Changes).** Bổ sung quy tắc vào `chung.md` cấm drive-by refactor, cấm sửa comment hay quote style lân cận. Mọi dòng thêm mới hoặc chỉnh sửa trong git diff phải truy vết trực tiếp về yêu cầu.
- **Quy tắc dọn rác của chính mình.** Tinh chỉnh Intentionality trong `chung.md`: chỉ dọn dẹp biến, hàm và import mồ côi do chính thay đổi của mình tạo ra. Dead code có sẵn từ trước chỉ nêu trong báo cáo, cấm tự ý xóa.
- **Luật YAGNI đứng trên SOLID.** Bổ sung vào `clean-code.md`: cấm tạo Interface, Abstract Class hay Strategy Pattern cho code chỉ dùng 1 lần. Một use case chỉ viết một hàm phẳng duy nhất; chỉ trừu tượng hóa khi có ca thứ hai.
- **Tư duy phản biện (Think Before Coding).** Bổ sung vào `interview.md`: chủ động phản biện giải pháp quá phức tạp và đề xuất phương án đơn giản hơn kèm ước lượng công sức thay vì thụ động làm theo.
- **Tâm thức Karpathy cho Subagents.** Bổ sung vào `agents/tdq-implementer.md` 4 nguyên lý Karpathy và vòng lặp hướng mục tiêu `[Step] -> verify: [Test]`.
- **Tối ưu hóa bộ lọc thân luật.** Cập nhật `hooks/scripts/luat_gon.py`: ở mức `full` lọc bỏ 56 dòng ví dụ dài, giảm ~500 tokens mang vác cho mỗi lượt gọi tool trong phase `implement` và mỗi khi gọi `SubagentStart`.
- **JIT Micro-rules phẫu thuật.** Cập nhật `hooks/scripts/edit_gate.py` nhắc nhở `surgical edits only, no single-use abstraction` dưới trần 200 ký tự khi sửa code lần đầu.

## 0.70.0 — 2026-10-15

Tối ưu hóa toàn diện instruction và kiến trúc Lazy Loading ngữ cảnh cho model tier thấp.
Kế hoạch: `docs/tdq/plan/2026-10-15-1425-cap-nhat-full-de-xuat-instruction.md`.

- **Bộ mã cấm tường minh (`ANTI-1` .. `ANTI-6`).** Tích hợp chuẩn hóa bộ 6 mã cấm cơ học (Fake Red, Blind Assertion, Dirty State Git, Late Tick, Raw Dump, Broad Area) vào các tài liệu hướng dẫn và agent. Giúp các mô hình nhỏ tránh lỗi cú pháp, assertion rỗng và vi phạm checklist.
- **Thư viện Cookbooks thực chiến (Tầng 3).** Xây dựng thư viện Cookbooks tại `skills/tdq-build/references/rules/cookbooks/` với các giải pháp thực chiến cho Python và TypeScript/JS (async concurrency, database transaction context manager, domain error handling, clean architecture dependency injection, structured ISO logging).
- **JIT Micro-injection & Neo Phục Hồi sau Compaction.** Hook `edit_gate.py` tự động mớm 3 dòng quy tắc vàng khi sửa code lần đầu; hook `session_start.py` trang bị Khối Neo Phục Hồi `[TDQ:ANCHOR]` ngắn gọn (< 200 tokens) trỏ lại state, plan và mã cấm khi phiên bị nén (compaction); hook `prompt_context.py` tự mớm DoD checklist khi vào phase `qc`.
- **Chế độ Silent CLI trong `tdq_test.py`.** Hỗ trợ cờ `--silent` ghi log chi tiết ra `docs/tdq/.tdq-test.log`, terminal chỉ in `≤ 2` dòng tóm tắt và lỗi chính, bảo vệ context window khỏi rác log kiểm thử.
- **Bảo toàn hàng rào Codex.** Tinh chỉnh `_la_repo_plugin` trong `scripts/tdq_codex_mcp.py` bảo đảm `.codex/hooks.json` của repo TDQ Workflow luôn giữ đúng hàng rào 2 cổng viết tay.

## 0.69.0 — 2026-10-15

Khắc phục lỗi CLI `tdq_team clean <task>`, tự động phát hiện ngôn ngữ dự án trong search gate và ghim hướng dẫn 3 bước LSP.
Kế hoạch: `docs/tdq/plan/2026-10-15-0958-dieu-tra-loi-lsp-search-team-clean.md`.

- **Hỗ trợ tham số cho lệnh clean.** `scripts/tdq_team.py clean [task]` hỗ trợ tham số task tùy chọn; báo `already cleaned` và thoát `0` nếu task đã được dọn bởi `merge`, tránh văng lỗi CLI cú pháp `exit 2`.
- **Phát hiện ngôn ngữ tự động trong search gate.** `hooks/scripts/search_gate.py` và `scripts/search_rules.py` tự động phát hiện ngôn ngữ dự án (`typescript`, `python`, `go`, `rust`...). Câu thông báo in đúng `language_id` thực tế thay vì gán cứng `e.g. python`, đồng thời tự gợi ý `mcp__lsp__list_symbols` khi grep trong file cụ thể.
- **Hướng dẫn cơ học 3 bước khởi tạo LSP.** `KHOI_HUONG_DAN` trong `scripts/tdq_setup.py`, `CLAUDE.md` và tài liệu tìm kiếm nêu rõ quy trình: gọi `start_lsp` đầu phiên kèm `language_id`. Đối với TypeScript/JS cần mở file bằng `open_document` để tránh bẫy "No Project" trước khi tra cứu symbol.

## 0.68.0 — 2026-10-15

Tách 2 nhánh `dev` (phát triển) và `main` (release sạch), tích hợp khung mindset kiểm thử thực tế và Vision Test Loop.
Kế hoạch: `docs/tdq/plan/2026-10-14-1713-tach-nhanh-dev-main-release.md`.

- **Mô hình 2 nhánh `dev` và `main`.** Nhánh `dev` là nhánh phát triển chính lưu giữ đầy đủ mã nguồn, tài liệu, test và công cụ nội bộ; nhánh `main` là nhánh phát hành gọn sạch (~135 files, giảm 90.8% số file và 93.5% dung lượng).
- **Lệnh phát hành Git plumbing.** Mở rộng `scripts/build_portable.py` với cờ `--sinh-main [--nguon] [--nhanh-dich] [--dry-run]` tự động tạo commit snapshot release độc lập trên `main` qua Git plumbing (`commit-tree` trên `GIT_INDEX_FILE` tạm), tránh xung đột merge `modify/delete` và không làm bẩn working tree hiện tại.
- **Tự động nhận diện nhánh gốc.** `scripts/tdq_test.py` tự động nhận diện nhánh `dev` làm `nhanh_goc` mặc định khi tồn tại trong repo để tính vùng chạm chính xác.
- **Vision Test Loop & Mindset kiểm thử thực tế.** Công cụ `scripts/tdq_vision_diff.py` và hướng dẫn `skills/tdq-build/references/vision-test-loop.md` hỗ trợ đối chiếu giao diện hình ảnh, Canvas Padding, Masking, Bounding Box đánh số, xuất báo cáo `.md`/`.html` và tích hợp Figma.

## 0.67.0 — 2026-10-14

Bổ sung chế độ kích hoạt nhanh `_tdq_direct` tự động phân tích mã nguồn và chỉ có 1 cổng duyệt mini-plan.
Kế hoạch: `docs/tdq/plan/2026-10-14-1022-che-do-tdq-direct.md`.

- **Nhận diện `_tdq_direct` trong prompt.** Hook `prompt_context.py` nhận diện từ khóa `_tdq_direct` (không phân biệt hoa thường) khi chưa có request mở hoặc phase idle, phát tín hiệu `[TDQ:INTAKE]` chạy thẳng chế độ direct.
- **Tự động hóa luồng tiếp nhận.** Skill `tdq-intake` và `quick-lane.md` bỏ qua hỏi chọn pipeline & phỏng vấn, tự động `init <slug> quick`, mở git branch và chuyển thẳng Part C; chạy tìm kiếm 3 tầng (LSP, graphify, grep), lập mini-plan ≤ 40 dòng trong `docs/tdq/plan/<slug>.md`, chỉ dừng đúng 1 cổng duyệt `quick_approved` rồi implement.
- **Đồng bộ khối ghim instruction.** Bổ sung nguyên tắc `_tdq_direct` vào `KHOI_HUONG_DAN` của `tdq_setup.py` và mẫu `docs/claude-md-mau.md`.

## 0.66.0 — 2026-10-11

Khắc phục lỗi Unknown skill tdq-intake do thiếu namespace plugin `tdq-workflow:`.
Kế hoạch: `docs/tdq/plan/2026-10-11-1539-fix-plugin-skill-namespace.md`.

- **Namespace đầy đủ cho skill.** Hướng dẫn trong `KHOI_HUONG_DAN`, `~/.claude/CLAUDE.md` và tài liệu ghi rõ `tdq-workflow:tdq-intake`. Giữ dự phòng `(hoặc tdq-intake nếu cài cục bộ)`.
- **Chuẩn hóa hook prompt_context.** Dòng nhắc `[TDQ:INTAKE]` dùng `tdq-workflow:tdq-intake`, đảm bảo độ dài không vượt trần test.

## 0.65.0 — 2026-10-11

Cấm attribution trailer `Co-Authored-By`, chuẩn hóa đường dẫn script plugin trong toàn bộ skills.
Kế hoạch: `docs/tdq/plan/2026-10-11-1346-cam-co-author-fix-path-script.md`.

- **Cấm Co-Authored-By.** Thêm điều luật vào `KHOI_HUONG_DAN` của `tdq_setup.py`; đồng bộ `~/.claude/CLAUDE.md`, conventions và mẫu report.
- **Chuẩn hóa đường dẫn script.** Các lệnh nội bộ trong `skills/` dùng `${CLAUDE_PLUGIN_ROOT}` để chạy đúng khi working directory là project khác.

## 0.64.0 — 2026-10-11

Siết chặt cổng duyệt: yêu cầu lệnh chính thức hoặc đủ động từ + tân ngữ, gỡ bỏ duyệt tự nhiên trần.
Kế hoạch: `docs/tdq/plan/2026-10-11-1327-siet-chat-cong-duyet-lenh.md`.

- **Siết cổng duyệt.** Xóa `ACTION_APPROVAL` và gỡ mục "Natural action phrases" trong `approval.md`. Các câu mệnh lệnh trần ("làm đi", "tiến hành đi", "go ahead") không còn được chấp nhận nếu thiếu đối tượng hoặc đại từ (`spec`, `plan`, `quick`, `cái này`).

## 0.63.0 — 2026-10-11

Tự động mang theo các file docs/log khi mở request branch.
Kế hoạch: `docs/tdq/plan/2026-10-11-1300-tu-dong-mo-nhanh-doc-log.md`.

- **Mở branch không ngắt quãng cho docs/log.** Ở bước 3b của `tdq-intake`, nếu working tree chỉ có tài liệu, log hoặc cache (`docs/**`, `*.md`, `logs/**`, `*.log`), hệ thống tự động tạo branch và mang file theo. Có file code thì dừng hỏi người dùng.

## 0.62.0 — 2026-10-11

Tự động cập nhật setup, dependencies và instruction user-level (`CLAUDE.md`) khi phát hiện version mới
qua hook `SessionStart`, không đòi hỏi chạy thủ công lại lệnh setup, áp dụng cho cả Claude Code và Codex.
Kèm bộ rào chắn cấm đổi mode harness (`EnterPlanMode`) và ép bắt buộc mở request bằng `tdq-intake`.
Kế hoạch: `docs/tdq/plan/2026-10-11-0932-auto-update-setup-version.md`.

- **Tự động đồng bộ khi đổi version.** `hooks/scripts/session_start.py` và `scripts/tdq_setup.py` kiểm tra
  phiên bản plugin hiện tại; nếu chưa có mốc hoặc có version mới hơn, tự động đồng bộ instruction vào
  `~/.claude/CLAUDE.md`, khai báo MCP/hook cho Codex và dọn tiến trình broker thừa, sau đó ghi mốc
  `docs/tdq/.tdq-phat-hanh.json`.
- **Rào chắn mode và intake.** Cấm tự ý đổi mode làm việc, cấm gọi `EnterPlanMode` hoặc popup UI `AskUserQuestion`,
  bắt buộc mọi yêu cầu mới mở qua `tdq-intake` và trao đổi trong chat.
- **Áp dụng đa nền tảng.** Hoạt động đồng bộ êm dịu trên cả Claude Code và Codex.
