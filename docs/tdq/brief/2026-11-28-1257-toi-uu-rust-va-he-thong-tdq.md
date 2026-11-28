# BRIEF — Thực thi tối ưu hóa Rust và toàn hệ thống TDQ-Workflow (Nhóm 1 + 2 + 3)

Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

## Nguyên văn

> okay mở request thực thi cả 1+2+3

**Đọc hiểu ban đầu:**
- **Mục tiêu:** Triển khai toàn diện cả 3 nhóm đề xuất từ báo cáo nghiên cứu `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`:
  - **Nhóm 1 (Giỏ 0 — Tiền đề không cần Rust mới):** Gỡ lớp bọc `node tdq_hook_launcher.mjs` tại lúc cài đặt (`install.py`, `tools/install_agy_plugin.py`, `tdq_setup.py`), vá 4 lỗi thuật toán ở `tdq_timing.py`/`tdq_transcript.py`/`tdq_transcript_cache.py`, bỏ `find_shadow_states` ở nhánh đọc `tdq_state.py`, thêm pre-check ASCII cho `i18n_check.py`, thêm cache AST cho `tdq_test.py`, và vá lỗ hổng CI 4 nền tảng (`build-rust-hooks.yml` + `Swatinem/rust-cache` + `pytest` parity + khóa version/hash ở `build_agy_plugin.py` + `darwin-x64`).
  - **Nhóm 2 (Giỏ 1 + Giỏ 2 — Mở rộng Rust trên kiến trúc Cargo Workspace 1 multi-call binary `tdq-dispatch`):** Khử bẫy RTK ở `needs_python_command_gate`, tối ưu nội bộ `tdq-dispatch` (byte-prefix guards + `(?-u)` cho 34/39 regex ASCII, 1-pass `ParsedCommand`, `InvocationContext`, `reset_stop_streak`, `find_project_ancestor`), port 5 nhánh `DelegatePython` gọn (`read_gate` > 2 KB + vá overlap 70%, `PostToolUse` subagent, `subagent_dispatch_gate`, `lsp_gate`, `pre_tool_use.rs:1504`), bổ sung lệnh CLI nhanh `state-get`/`state-next`, `mcp-policy`, `domains-route`, nối Claude Code (`hooks/hooks.json`) qua `--host claude`, và port bộ quét tĩnh/băm (`i18n-check`, `token-budget`, `ccr`, `archify-hash`) cùng nhánh `Stop` active / `search_gate` fast-path.
  - **Nhóm 3 (Kiến trúc & vệ sinh hệ thống):** Dọn hoặc nối mã Rust chết (`session_start.rs`, `evaluate_open_plan_stop`), dọn `.lock`/`.tmp` và thu gọn `docs/tdq/timing.jsonl` (57 MB), tháo gỡ nút thắt trần ngân sách `161/161` trên nhánh `main` cho phân phối binary Claude Code, và gom 3 lệnh `git.exe` trong `tdq_meta_gate.py`.
- **Chưa rõ (sẽ chốt trong vòng phỏng vấn pha `analyze`):**
  1. Phạm vi triển khai trong 1 request hay tách biên an toàn (ví dụ: có bỏ qua kiến trúc Daemon Named Pipe/Unix Socket vốn là hạng mục dài hạn ở mục 3 hay đưa vào luôn?).
  2. Cách xử lý phân phối binary cho Claude Code trên nhánh `main` (tải theo OS từ GitHub Release lúc setup vs mở rộng ngân sách `bin/` trực tiếp trên `main`, và cách xử lý 3 binary non-Windows `linux`/`darwin-arm64`/`darwin-x64` do máy cục bộ chỉ biên dịch được Windows `.exe`).
  3. Mức độ dọn `docs/tdq/timing.jsonl` (nén/cắt trường `sources` bị loại giữ nguyên metrics lịch sử hay xoay lưu sang `docs/archive/`).
  4. Mức QC mong muốn (`muc_qc`: `lite`, `full`, hay `ultra`).
- **Định tuyến sơ bộ:** `domain_id=code-build` (`keyword_score=4`), `work_kind=build`, `loai_request=feature`.

## Hiểu & kiến thức

### Năng lực dùng được

Phân vân → DÙNG. Kiểm kê ngày 2026-11-28: 42 skill trên đĩa (23 bản ghi nhóm `tdq-*` thuộc `plugin:tdq-workflow` và `plugin:tdq-workflow-agy`, 19 skill ngoài nhóm), cộng 28 skill built-in/plugin khác trong context. Không xoá bảng này kể cả khi không có dòng DÙNG nào.

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| tdq-intake | plugin:tdq-workflow-agy | NỀN | mở request, kiểm kê công cụ, khảo sát 3 chiều và phỏng vấn chốt thiết kế |
| tdq-spec | plugin:tdq-workflow-agy | NỀN | lập đặc tả kiến trúc, ranh giới module §2b và Archify BA preview |
| tdq-plan | plugin:tdq-workflow-agy | NỀN | chia kế hoạch từng đợt theo vùng file và ngưỡng kiểm thử |
| tdq-build | plugin:tdq-workflow-agy | NỀN | triển khai Red → Green, QC và báo cáo cuối |
| tdq-conventions | plugin:tdq-workflow-agy | NỀN | chuẩn mã sạch, 6 ký hiệu, trình bày 2 tầng |
| tdq-setup | plugin:tdq-workflow-agy | NỀN | kiểm chứng 8 bậc công cụ và cập nhật luồng setup gỡ lớp bọc Node |
| tdq-status | plugin:tdq-workflow-agy | NỀN | theo dõi trạng thái pipeline |
| tdq-check-status | plugin:tdq-workflow-agy | NỀN | khôi phục phiên nếu gián đoạn |
| tdq-checkportable | plugin:tdq-workflow-agy | NỀN | kiểm chứng gói portable sau build |
| tdq-lean | plugin:tdq-workflow-agy | NỀN | soi mã chết (`session_start.rs`, `evaluate_open_plan_stop`) và chống phình to |
| tdq-browser-research | plugin:tdq-workflow-agy | NỀN | sẵn sàng tra cứu khi cần |
| tdq-browser-test | plugin:tdq-workflow-agy | NỀN | kiểm thử trực quan nếu cần |
| Đã xét 47 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

### Khảo sát 3 chiều & Bảng đối chiếu vùng chạm (Triangulation)

- **Nguồn dữ liệu thực nghiệm tiền nhiệm:** `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` (52 bằng chứng `[EV-A1-01]`..`[EV-A4-13]` và `bench-cli.json` 26 kịch bản Windows x64) kết hợp đọc trực tiếp `install.py:68-115`, `tools/install_agy_plugin.py:105-145`, `tools/build_agy_plugin.py:33-160`, `scripts/tdq_meta_gate.py:72-136`, `scripts/tdq_transcript.py:255-310`, `scripts/tdq_state.py:479-498`.
- **Hồ sơ kiến trúc (`docs/kien-truc.md`):** Đã đọc đầy đủ. Các bất biến bắt buộc giữ nguyên:
  1. `scripts/` không import `hooks/`; `skills/` chỉ nhắc tên lệnh CLI.
  2. Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json` và tái sinh `STATE.md`; nhánh Rust `cli state-get/next` chỉ đọc khi `schema_version == 6` và rơi về Python khi file lỗi/khác schema.
  3. Giữ 23/23 mã AGY (`all_agy_codes`), `schema_version=6`, `TDQ_LOG=1/0`, Python fallback 100% (`TDQ_HOOK_ENGINE=python`, `TDQ_RUST_CLI=0`), tương thích 2 host Antigravity + Claude Code, và vượt `tests/test_rust_latency_benchmark.py` (`hot_direct <= 25 ms`, `hot_shell <= 32 ms`, `weighted_ms <= 40 ms`).
- **Trạng thái LSP:** `rust:hooks/rust/tdq-dispatch` đã đạt Bậc 8 (`collect_git_policy_violations`: 5 tham chiếu LSP thực); `python:.` chưa có server cấu hình trong `tdq-workflow-agy_lsp` nên dùng Graphify + ripgrep song song.

| Vùng file chạm | Phát hiện qua lớp nào (Grep/LSP/Graphify) | Tác động & quan hệ |
|---|---|---|
| `scripts/tdq_transcript.py`, `scripts/tdq_transcript_cache.py`, `scripts/tdq_timing.py` | Grep + đọc trực tiếp + `cProfile` | Sửa 4 lỗi thuật toán (`23,68s → ~0,1–0,3s`), thu gọn `docs/tdq/timing.jsonl` (57 MB) |
| `scripts/tdq_state.py`, `scripts/i18n_check.py`, `scripts/tdq_test.py`, `scripts/tdq_meta_gate.py` | Graphify (`tdq_state` = 46 tệp phụ thuộc 2 bước) + Grep | Bỏ `find_shadow_states` khỏi đọc `get`/`next` (`-100 ms`), ASCII pre-check `i18n_check`, AST cache `tdq_test`, gom `git` trong `tdq_meta_gate` + shim gọi Rust khi có binary |
| `install.py`, `tools/install_agy_plugin.py`, `scripts/tdq_setup.py` | Grep + đọc trực tiếp | Smoke-test binary bản địa và viết lại `hooks.json` cục bộ bỏ `node tdq_hook_launcher.mjs` (`-62 ms` mọi hook AGY); hỗ trợ tải/kiểm binary cho Claude Code nếu chọn phương án GitHub Release |
| `.github/workflows/build-rust-hooks.yml`, `tools/build_agy_plugin.py`, `scripts/build_portable.py`, `tests/test_build_portable.py` | Grep + đọc trực tiếp | Khóa version/hash 4/4 OS + `darwin-x64`, `Swatinem/rust-cache`, `pytest` parity trên CI 3 OS, xử lý trần `161/161` của nhánh `main` |
| `hooks/rust/tdq-dispatch/` (`Cargo.toml`, `src/main.rs`, `src/protocol.rs`, `src/command_parser.rs`, `src/storage.rs`, `src/events/*.rs`, `src/cli/*.rs`) | Rust LSP (`find_references` `RouteOutcome`=33, `collect_git_policy_violations`=5, `get_runtime_dir`=21) + Grep | Tối ưu nội bộ (byte-prefix guards + `(?-u)`, 1-pass `ParsedCommand`, `InvocationContext`, `reset_stop_streak`), RTK fast-path, port 5 nhánh `DelegatePython` gọn + `Stop` active/dọn `session_start.rs`, thêm subcommands `cli state-get/next`, `mcp-policy`, `domains-route`, `i18n-check`, `token-budget`, `ccr`, `archify-hash`, và `--host claude` |
| `hooks/hooks.json`, `plugins/tdq-workflow-agy/` (`bin/tdq-dispatch.exe`, `hooks/`, `scripts/`) | Grep + `tools/build_agy_plugin.py` | Nối Claude Code sang `tdq-dispatch --host claude` (kèm fallback Python), dựng lại AGY plugin bundle Windows + bộ kiểm thử đối xứng |

- **Lý do gộp vòng scope + chi tiết vào 1 vòng phỏng vấn:** Toàn bộ số liệu khảo sát 4 trục đã có sẵn ở báo cáo `2026-11-28-1153-research-toi-uu-rust-tdq.md`; chỉ còn 5 quyết định thiết kế có tác động trực tiếp đến biên giới phạm vi, ngân sách nhánh `main`, tệp lịch sử `timing.jsonl`, cross-OS build và mức QC (`muc_qc`).

### Kết luận kiến thức đã chốt

- **Phạm vi triển khai:** Trọn bộ Nhóm 1 + Nhóm 2 + Nhóm 3 trong 1 request theo kiến trúc 1 multi-call binary `tdq-dispatch` (KHÔNG làm tiến trình nền Daemon Named Pipe/Unix Socket).
- **Phân phối binary cho Claude Code trên nhánh `main`:** Đóng gói thẳng binary Rust đa nền tảng vào thư mục `bin/` trên nhánh `main`, cập nhật minh bạch ngân sách `build_portable.py` và `tests/test_build_portable.py`, đồng thời giữ lớp fallback 100% Python trong `hooks/hooks.json` khi thiếu binary hoặc `TDQ_HOOK_ENGINE=python`.
- **Xử lý `docs/tdq/timing.jsonl` (57 MB):** Nén gọn trực tiếp tệp `docs/tdq/timing.jsonl` — bảo toàn 100% chỉ số thời gian lịch sử (wall clock, phase, quality), thay danh sách hàng nghìn nguồn bị loại bằng `rejected_counts` để kéo dung lượng từ 57 MB xuống dưới 1 MB.
- **Biên dịch & kiểm thử đa OS:** Build và kiểm thử thật `tdq-dispatch.exe` trên Windows cục bộ + nâng cấp CI `.github/workflows/build-rust-hooks.yml` (4 OS gồm `darwin-x64`, Cargo cache, `pytest` parity, kiểm khớp version nghiêm ngặt ở chế độ CI/release, cờ `--allow-host-only-skew` cho dev cục bộ 1 OS); hỗ trợ SSH sang máy macOS/Linux để build/test bổ sung nếu có sẵn host và được cần tới.
- **Mức QC đã chốt:** `full` (`DoD` + `tdq_test.py tron-bo` + `smoke-e2e --changed` + `cargo test --locked` + Golden Parity 23 mã AGY + kiểm ràng buộc kiến trúc + clean code + review bảo mật nhẹ cho diff Rust/hook).

### Lộ trình

| Bước/phase | CÓ-BỎ | Vì sao |
|---|---|---|
| analyze | CÓ | Đã đối chiếu 52 bằng chứng từ báo cáo nghiên cứu, xác minh LSP Rust và phỏng vấn chốt 5 quyết định thiết kế |
| spec + Archify BA preview | CÓ | Chốt ranh giới module §2b, hợp đồng §3c, ngưỡng R14 có đo trước và sơ đồ Trước/Sau Archify HTML |
| plan | CÓ | Chia rõ từng pha theo vùng file nóng (`tdq-dispatch`, Python core, installers/CI, `main` portable) để chạy song song an toàn |
| implement (Red → Green) | CÓ | Triển khai lần lượt Nhóm 1 (vá Python, dọn `timing.jsonl`, gỡ Node launcher, CI/packaging) → Nhóm 2 (mở rộng Rust `tdq-dispatch` multi-call + `--host claude` + CLI shims) → Nhóm 3 (dọn mã chết, gom `git` ở `tdq_meta_gate`, build & parity) |
| review bảo mật (`tdq-security-reviewer`) | CÓ | Kiểm tra độc lập diff bảo mật của byte-prefix guards, RTK fast-path, `read_gate`, `lsp_gate`, và `--host claude` |
| qc (`full`) | CÓ | Chạy `DoD`, `Auto Meta-Gate`, `cargo test --locked`, Golden Parity, `smoke-e2e --changed`, `tdq_test.py tron-bo` và đối chiếu `QC-F1..F4` |
| qc độc lập (`tdq-qc-tester` / runtime test) | BỎ | User chọn `muc_qc=full` (không chạy `ultra` runtime test treo phiên) |
| report | CÓ | Xuất báo cáo MD + Archify HTML kèm số đo Trước → Sau thực tế trên máy Windows, rồi hỏi commit |

## Hỏi đáp

- **Q1 (Phạm vi Nhóm 1+2+3):** Trọn bộ 1+2+3 không Daemon (A), tách 2 đợt (B), hay trọn bộ gồm cả Daemon (C)?
  **Trả lời:** `1a` — Trọn bộ Nhóm 1 + Nhóm 2 + Nhóm 3 trong 1 request, không làm tiến trình nền Daemon.
- **Q2 (Phân phối binary cho Claude Code trên nhánh `main`):** Tải GitHub Release (A), đóng gói thẳng 4 binary vào nhánh `main` và cập nhật ngân sách (B), hay chỉ nối `--host claude` cục bộ (C)?
  **Trả lời:** `2b` — Cập nhật ngân sách `main` để đóng gói thẳng binary Rust đa nền tảng vào nhánh `main` (kèm fallback 100% Python).
- **Q3 (Xử lý `docs/tdq/timing.jsonl` 57 MB):** Nén gọn trực tiếp giữ số liệu lịch sử (A), chuyển sang `docs/archive/` (B), hay giữ nguyên (C)?
  **Trả lời:** `3a` — Nén gọn trực tiếp `docs/tdq/timing.jsonl` xuống dưới 1 MB, bảo toàn 100% chỉ số thời gian lịch sử.
- **Q4 (Xử lý 3 binary Linux/macOS khi build trên Windows):** Build Windows + nâng cấp CI 4 OS + strict version lock + `--allow-host-only-skew` (A) hay cross-compile bằng zig/Docker trên Windows (B)?
  **Trả lời:** `4a có thể ssh qua máy mac và linux để test và build nếu cần` — Thực hiện phương án A đầy đủ, đồng thời sẵn sàng tận dụng SSH sang máy Mac/Linux của người dùng để build & test bản native nếu cần.
- **Q5 (Mức QC — `muc_qc`):** `full` (A), `lite` (B), hay `ultra` (C)?
  **Trả lời:** `5a` — `full`.


