# BÁO CÁO — Nâng cấp Quy trình Phân tích & Phỏng vấn Plain-Chat Interview 2.0 (v2.6.0)

Ngày: 2026-12-13 · Mã yêu cầu: 2026-12-13-1633-interview-2-0-plain-chat (11 task tick đủ, gồm vòng sửa QC1.1) · Domain: code-build · Confidence: High
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

> **Tóm tắt dễ hiểu:** Quy trình phỏng vấn cũ hay ép gọn vào một vòng cửa sổ trắc nghiệm và thiếu cổng chặn trước khi viết đặc tả. Đợt nâng cấp này tắt cứng cửa sổ hỏi đáp, chuyển toàn bộ trao đổi lên chat trực quan có thẻ bấm chọn nhanh. Bản hai chấm sáu đã vượt qua toàn bộ sáu tiêu chí kiểm định độc lập và cài sống ngay trên máy.

**Trước request (trạng thái/flow):** Phiên phân tích cũ phụ thuộc cửa sổ trắc nghiệm bật lên, hay dồn một vòng và trộn câu cấu hình. Bốn mươi bảy câu hỏi theo lĩnh vực chưa tự nạp, và hệ thống chưa kiểm bản tóm tắt trước khi lập đặc tả.

**Sau request (trạng thái/flow):** Toàn bộ tương tác người dùng hợp nhất vào một kênh chat trực quan duy nhất, bảo vệ bằng bộ gác Rust và bộ kiểm chuẩn đồng nhất với Python.

```mermaid
flowchart LR
  A["Yêu cầu mới"] --> B["Khảo sát mã nguồn thầm lặng và nạp câu hỏi theo lĩnh vực"]
  B --> C["Phỏng vấn trực quan trong chat (Thẻ tương tác + Bảng gọn có Ví dụ)"]
  C --> D["Dừng lượt và tự đếm lượt trao đổi chat cùng thời gian chờ"]
  D --> E{"Bản tóm tắt đủ chuẩn và đã trao đổi hoặc có miễn trừ?"}
  E -- "Chưa đủ" --> C
  E -- "Đạt chuẩn" --> F["Chuyển sang Đặc tả hoặc Duyệt luồng nhanh"]
```

- **Tắt cứng cửa sổ hỏi đáp toàn cục:** Bộ gác chặn mọi lời gọi mở cửa sổ hỏi đáp dưới một phần nghìn giây và chuyển lời nhắc duyệt sang chat thuần. Người dùng vẫn có thể bật lại cục bộ theo từng dự án khi cần.
- **Phỏng vấn trực quan trong chat:** Gỡ trần một vòng và tách sạch câu cấu hình khỏi vòng khám phá. Mỗi lượt hỏi kết hợp thẻ tương tác nhúng trực tiếp cùng bảng gọn có điểm mạnh, rủi ro và ví dụ ngắn.
- **Cổng chặn bản tóm tắt và trí nhớ:** Bộ đếm lượt chat chạy ngay trên sự kiện dừng sẵn có. Cổng đặc tả và luồng nhanh đều kiểm đúng bản tóm tắt theo mã yêu cầu, chặn lách qua miễn trừ giả hay phát lại tài liệu cũ.
- **Đóng gói và cài sống phiên bản hai chấm sáu:** Toàn bộ sáu bề mặt mã nguồn, bốn bản khóa ngân sách và tệp thực thi cho macOS cùng Windows đã biên dịch, ký số và cài sống lên thư mục plugin trên máy.

**Đã test gì:**
- Kiểm tĩnh & unit test lõi Rust: `cargo clippy --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked --all-targets -- -D warnings` và `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml --locked`.
- Probe sống trực tiếp trên binary user-level `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch`: chặn cứng `ask_question` / `AskUserQuestion` trên workspace trống (`0` tệp runtime rò), ghi đè bằng `TDQ_DISABLE_ASK_QUESTION_UI=0` và `docs/tdq/config.json`, kiểm thông điệp `[TDQ:APPROVE]` & `[TDQ:GIT]` (`0` `ask_question`), kiểm `SessionStart` trên `quick_analyze` (`channel:plain-chat`), kiểm `Stop --deep-only` tăng `analyze_chat_turns` và `PreToolUse` xả `analyze_chat_wait_sec`.
- Bộ 24 suite hồi quy, parity Rust/Python và Red-Team: `tests/test_doc_lint_r21_interview.py`, `tests/test_core_behavior_recovery.py`, `tests/test_build_patches_v25.py`, `tests/test_gate_guidance.py`, `tests/test_next.py`, `tests/test_doc_lint_approval_ux.py`, `tests/test_agy_v2_budget.py`, `tests/test_jarvis_e2e_s1_s6.py`, `tests/test_mcp_policy_v2.py`, `tests/test_state.py`, `tests/test_tdq_memory.py`, `tests/test_timing.py`, `tests/test_tdq_domains.py`, `tests/test_rust_dispatch_parity.py`, `tests/test_rust_parity_*.py` (trừ `test_rust_parity_team.py`), `tests/test_tdq_rust_cli.py`, cùng kiểm tra AST/LOC toàn bộ hàm bị sửa (`<= 50` LOC/hàm).
- Kiểm chuẩn tài liệu, đồng bộ & kiến trúc: `tdq lint` trên 302 tệp (`269` Briefs lịch sử + hiện tại, Spec, 5 skills, rules, `docs/kien-truc.md`, `CHANGELOG.md`), `scripts/i18n_check.py`, `scripts/tdq_meta_gate.py --files`, `scripts/sync_plugin_scripts.py --check`, `shasum` 4 bản `token-budget.json`, `diff -rq` 6 bề mặt & `~/.gemini/config/plugins/tdq-workflow-agy/`, `TDQ_LOG=0/1`, `tdq plan --check-all`, `tdq archify sync-master` và `tdq archify status --json`.
- Thẩm định độc lập `muc_qc=ultra` qua 2 vòng (`tdq-qc-tester` + `tdq-reviewer` Red-Team; vòng 1 phát hiện 4 defect từ QC Tester và 7 điểm Red-Team -> mở `QC1.1` vá triệt để -> vòng 2 tái kiểm độc lập).

**Kết quả test:**
- `cargo clippy --locked --all-targets -- -D warnings`: **0 lỗi, 0 cảnh báo**.
- `cargo test --locked`: **199/199 PASS** (`3` suites, `4.94s`).
- 24 suite Python/Rust parity & Red-Team: **448 passed, 109 subtests passed, 0 failed** (`54.26s`).
- Probe sống binary `~/.gemini/.../bin/tdq-dispatch`: `tdq-dispatch 2.6.0 (0672b3fd)`, `ask_question` deny trong `0.27ms` với `0` file runtime rò rỉ, `[TDQ:APPROVE]` & `[TDQ:GIT]` không còn nhắc `ask_question`, `TDQ_LOG=0` xuất `0 B` stderr.
- `tdq lint` trên 302 tệp (gồm toàn bộ 268 Brief cũ + Brief mới): **0 vi phạm, exit 0**; `AGENTS.md = 2,452 B` (`<= 2,500 B`); `skills/tdq-deep/SKILL.md = 54` dòng (`<= 100`); `hooks.json = 3 events / 5 entries / 0 PostToolUse`.
- Đồng bộ & đóng gói: `0 drift` giữa 6 bề mặt và `~/.gemini/config/plugins/tdq-workflow-agy/`, 4 bản `token-budget.json` khớp SHA-256 (`17b6cd3a...`), `0` tệp `.pyc`, `0` hàm vượt 50 LOC, `tdq plan --check-all` `tasks=11 errors=0`, Archify Master Registry `status=current` (`124/124 covered`, `0 coverage_gaps`, `0 spine_errors`).
- **Kết quả QC `ultra` Vòng 2:** `6/6` DoD (`Q1`–`Q6`) **PASS** · `tdq-qc-tester` **`VERDICT: PASS`** (`0` Critical/High/Medium/Low) · `tdq-reviewer` Red-Team **`CONCLUSION: PASS`** (`0` Critical/High/Medium).

**Đầu ra:**
- Lõi Rust & Guidance: `hooks/rust/tdq-dispatch/src/{storage.rs,events/pre_tool_use.rs,events/stop_streak.rs,events/session_start.rs,cli/config_cmd.rs,cli/doc_lint_cmd.rs,cli/state_cmd.rs,cli/timing_cmd.rs,cli/scanners.rs}`, `tools/patches/gate_guidance.{json,py}`, `bin/tdq-dispatch-darwin-arm64`, `bin/tdq-dispatch.exe`.
- Script Python & Skills/Rules (đồng bộ 0 drift sang `plugins/tdq-workflow-agy/` & `~/.gemini/config/plugins/tdq-workflow-agy/`): `scripts/{tdq_config.py,tdq_domains.py,doc_lint.py,tdq_state.py,tdq_memory.py,tdq_timing.py,tdq_setup.py,tdq_rust_cli.py}`, `plugins/tdq-workflow-agy/rules/{AGENTS.md,domain-deep-workflow.md}`, `skills/tdq-{deep,spec,plan,setup}/**`, `tdq-config.json`, `docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `evals/skill-quality/corpus.json`, `docs/kien-truc.md`, `CHANGELOG.md`.
- **Tạo tác:** `docs/tdq/artifacts/2026-12-13-1633-interview-2-0-plain-chat/` · **Bằng chứng QC:** `docs/tdq/qc/2026-12-13-1633-interview-2-0-plain-chat.md` · **Archify HTML:** `docs/tdq/reports/2026-12-13-1633-interview-2-0-plain-chat.html`.

**Giới hạn:**
- **Binary Linux `x86_64`:** Trên máy macOS `darwin-arm64` hiện tại đã biên dịch và cập nhật thành công cả macOS `darwin-arm64` lẫn Windows `x86_64` (`tdq-dispatch.exe`) lên `2.6.0 (0672b3fd)`, nhưng chưa cài toolchain biên dịch chéo sang Linux nên `tdq-dispatch-linux-x86_64` chưa build mới (đã ghi rõ ngoài phạm vi tại Spec §1 & §5).
- **Test nền phụ thuộc OS/môi trường ngoài phạm vi v2.6.0:** Không chạy `tests/test_install_caveman.py` để bảo vệ binary thật `/Users/tdq/.local/bin/tdq`; các test đòi Windows-only API (`os.startfile`, `icacls`), `tree-sitter-*` hay `pytest-xdist` trong môi trường `uv` tạm là giới hạn môi trường cũ, không thuộc phạm vi v2.6.0.
- **Ghi nhận mức LOW không chặn từ `tdq-reviewer`:** `_r21_extract_section` trong `doc_lint.py` / `doc_lint_cmd.rs` chưa bỏ qua dòng `#` nằm trong code fence khi tìm tiêu đề mục (bước trích phần tử `_r21_concrete_items` đã lọc code fence đầy đủ).

**Lệch spec chờ duyệt:** không có

**Git:** chưa commit — toàn bộ thay đổi đang nằm gọn trên nhánh `feat/interview-2-0-plain-chat` (chờ lệnh `"commit"` hoặc `"chưa"` từ người dùng).

## Thời gian

Request `2026-12-13-1633-interview-2-0-plain-chat` · lane full · opened at 2026-12-13T16:35:08+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 12 min | 3 min [partial] | 40s [partial] | — [unavailable] | 3 min [partial] | 9 min [partial] | 1 |
| spec | 12 min | 10 min [partial] | 1 min [partial] | — [unavailable] | 10 min [partial] | 2 min [partial] | 1 |
| plan | 5 min | 3 min [partial] | 1 min [partial] | — [unavailable] | 3 min [partial] | 3 min [partial] | 1 |
| implement | 38 min | 38 min [partial] | 12 min [partial] | — [unavailable] | 38 min [partial] | 0s [partial] | 1 |
| qc | 20 min | 20 min [partial] | 8 min [partial] | — [unavailable] | 20 min [partial] | 7s [partial] | 1 |
| report | 1s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 1h 26min | 1h 13min [partial] | 23 min [partial] | — [unavailable] | 1h 13min [partial] | 13 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Agent Role Telemetry

No agent role telemetry recorded yet.

## Thân PR

**Tóm tắt:** Nâng cấp quy trình phân tích & phỏng vấn lên Plain-Chat Interview 2.0 (`v2.6.0`), tắt cứng `ask_question` UI ở tầng Rust `PreToolUse`, chuẩn hóa thẻ phỏng vấn trong chat (`1B+2B`), dựng cổng kiểm chuẩn Brief `R21` / `R17` / `R19` và đồng bộ binary `2.6.0` (macOS arm64 + Windows x64) cùng 6 bề mặt plugin. · **Trước/Sau:** `docs/tdq/reports/2026-12-13-1633-interview-2-0-plain-chat.html` · **Đã kiểm:** `cargo clippy --locked --all-targets -- -D warnings` (`0`), `cargo test --locked` (`199/199` PASS), 24 suite Python/Rust parity & Red-Team (`448 passed, 109 subtests`), `tdq lint` 302 files (`0` vi phạm), `tdq archify status` (`124/124 current`), QC `ultra` Vòng 2 (`tdq-qc-tester` + `tdq-reviewer` PASS). · **Rủi ro hồi quy:** Khóa mốc `R21_MOC = 2026-12-13-0000` giữ `0` lỗi giả trên 268 Brief cũ; hỗ trợ rollback nhanh qua `TDQ_DISABLE_ASK_QUESTION_UI=0` hoặc `docs/tdq/config.json`; giữ nguyên `schema_version=6`, `VALID_PHASES` và ngân sách 3 events / 5 entries trong `hooks.json`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-12-13-1633-interview-2-0-plain-chat.manifest.json -->
<!-- manifest_digest: 0b5033b0a5d555e6dea7c962ed2f714caa7de7d4f88c9166f42d00ca78e845c0 -->
<!-- tdq-archify-binding:end -->