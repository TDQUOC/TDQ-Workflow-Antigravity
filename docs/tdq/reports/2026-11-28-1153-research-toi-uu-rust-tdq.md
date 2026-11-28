# BÁO CÁO — Phân tích và đề xuất tích hợp thêm vào Rust cho TDQ-Workflow

Ngày: 2026-11-28 · Mã yêu cầu: 2026-11-28-1153-research-toi-uu-rust-tdq (7 task)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Trước đây, quyết định chuyển mã sang Rust chưa có số đo đầy đủ nên dễ đánh nhầm chỗ. Kiểm toán 4 trục trên máy Windows cho thấy lớp bọc Node cộng thêm 62 mili-giây vào mọi hook và bẫy RTK làm lệnh shell chậm gấp 13 lần. Đặc biệt, độ trễ 23,7 giây của lệnh thống kê thời gian thực chất đến từ 4 lỗi thuật toán Python. Kết quả là lộ trình rõ từ vá nhanh Python và gỡ lớp bọc Node đến 3 Giỏ mở rộng Rust theo mô hình một binary đa lệnh.

**Trước request (trạng thái/flow):** Đã có crate Rust `tdq-dispatch` (7.415 LOC, 4 crate lõi) xử lý một phần hook cho Antigravity, nhưng chưa có bức tranh đo đạc thực tế trên cả tầng hook lẫn 82 script CLI Python (57.383 LOC), chưa rõ vì sao nhánh lệnh shell chậm gấp 13 lần nhánh đọc file hay vì sao `tdq_timing.py show` mất hơn 21 giây, và chưa chốt phương án đóng gói binary (1 binary hay 2 binary).

**Sau request (trạng thái/flow):** Đã hoàn tất khảo sát định lượng chỉ đọc trên 4 trục độc lập với 52 bằng chứng `[EV-A1-01]` đến `[EV-A4-13]` và 26 kịch bản benchmark chuẩn hóa trên Windows x64:
- **Gỡ nút thắt trước khi viết thêm Rust (Giỏ 0 — Tiền đề):** Phát hiện 4 lỗi thuật toán Python gây ra >99% độ trễ 23,68 giây của `tdq_timing.py show` (quét 6.429 tệp AGY / 1,06 GB rồi loại 100%), lỗi lệch 9 commit bảo mật ở 2 binary Linux/macOS và thiếu hẳn `darwin-x64`, cùng thuế cố định +61–64 ms do lớp bọc `node tdq_hook_launcher.mjs` áp lên 100% hook Antigravity.
- **Lộ trình tích hợp Rust theo Giỏ 1 / Giỏ 2 / Giỏ 3:** Xếp hạng định lượng toàn bộ ứng viên Hook và CLI theo công thức ROI/Rủi ro — nổi bật là port RTK `command_gate`, khử biên dịch lạnh 14–15 Unicode Regex nội bộ `tdq-dispatch`, port 5 nhánh `DelegatePython` gọn, bổ sung nhánh đọc `tdq_state` (`get`/`next`), nối Claude Code (`hooks/hooks.json`) qua `--host claude`, và đưa nhóm linter/SHA-256 ít churn (`i18n_check`, `token_budget`, `tdq_ccr`, `mcp_policy`, `tdq_domains`, `archify_artifacts`) sang Rust.
- **Kiến trúc đóng gói & Ranh giới Python:** Chọn mô hình Cargo Workspace (`tdq-core` + `tdq-dispatch`) xuất **1 multi-call binary duy nhất mỗi OS** cho Giỏ 1–2 (không đặt trần 4 MB, tiết kiệm ~8–10 MB so với tách 2 binary), chỉ tách `tdq-cli` ở Giỏ 3 nếu nhúng `tree-sitter`; giữ vĩnh viễn 13 script lõi (23.038 LOC = 40,15% `scripts/`, 240 commits) và 8 nhánh hook lạnh ở Python.

**Đã test gì:** Chạy 4 trục điều tra song song (`T1.1`–`T1.4`), đo benchmark trung vị (1 warmup + 5–15 lượt; 3 lượt + `cProfile` cho `tdq_timing.py show`) trên 26 kịch bản CLI, 24+ kịch bản nội bộ `tdq-dispatch`, 20+ kịch bản đa tầng Hook (AGY + Claude Code), kiểm chứng 52 bản ghi `evidence.jsonl` tồn tại thực trên đĩa (`QC-I1`/`QC-I2`), phản biện rủi ro (`QC-I3`), gán nhãn tin cậy (`QC-I4`), kiểm `doc_lint`, xác thực Archify HTML và `tdq_meta_gate.py`.

**Kết quả test:** 52/52 bản ghi bằng chứng trong `evidence.jsonl` hợp lệ 100% đường dẫn và phạm vi dòng trên đĩa; 26/26 benchmark CLI trong `bench-cli.json` đầy đủ `median_ms`/`min_ms`/`max_ms`; 6/6 hạng mục DoD (Q1–Q6) mức `full` PASS; 0 tệp mã nguồn ngoài `docs/` bị chỉnh sửa.

**Đầu ra:** Báo cáo đề xuất `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md`, sổ bằng chứng `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/evidence.jsonl`, số liệu benchmark `docs/tdq/artifacts/2026-11-28-1153-research-toi-uu-rust-tdq/bench-cli.json`, biên bản QC `docs/tdq/qc/2026-11-28-1153-research-toi-uu-rust-tdq.md` · **Archify HTML:** `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html`

**Giới hạn:** (1) Số đo latency thực nghiệm thực hiện trên 1 máy Windows x64 (`Python 3.13`, `rustc 1.99.0`, kho log AGY 6.429 tệp / 1,06 GB); các hệ số tăng tốc trên macOS/Linux và ước tính số lượt gọi/request mang nhãn `Inferred`. (2) Request mở qua cổng `--bo-qua-lsp` với lý do: *"Yêu cầu research/docs phân tích tối ưu Rust trên TDQ-Workflow (chỉ đọc mã nguồn, xuất báo cáo đề xuất); dùng Rust LSP (hooks/rust/tdq-dispatch), Graphify và ripgrep"* (các module bậc 8 chưa đạt tại thời điểm mở: `javascript:. → HET_HAN`, `python:. → CHUA_KIEM`, `rust:hooks/rust/tdq-dispatch → HET_HAN`; trong phiên đã bật sống Rust LSP `tdq-workflow-agy_lsp` trên `hooks/rust/tdq-dispatch` và chạy `find_references` xác minh 100% tham chiếu `RouteOutcome` và `get_runtime_dir`). (3) Eval: chưa kích hoạt (opt-in).

**Lệch spec chờ duyệt:** không có

**Git:** chưa commit (nhánh `docs/research-toi-uu-rust-tdq`, chỉ tạo/cập nhật tài liệu trong `docs/`)

---

## 1. Kết luận 4 giả thuyết nghiên cứu (H1–H4) & Bảng độ tin cậy (`QC-I4`)

| Giả thuyết | Phán quyết | Tóm tắt bằng chứng cốt lõi (số liệu thực đo trên đĩa) | Bằng chứng `[EV]` | Độ tin cậy (`QC-I4`) |
|---|---|---|---|---|
| **H1:** Nút thắt launcher Node.js, cold-path `DelegatePython` và Claude Code chưa nối `tdq-dispatch` | **Verified** | Lớp bọc `node tdq_hook_launcher.mjs` cộng cố định **+61–64 ms** vào 100% hook AGY (`read_file` hot: `69,00 ms` vs `7,35 ms`, chậm **9,39×**). Có đúng **19 điểm sản phẩm** trả `RouteOutcome::DelegatePython`; bẫy RTK ở `needs_python_command_gate` đẩy `git status` thành **`198,77 ms`** (chậm **13,2×** so với Rust hot `15,03 ms` khi `TDQ_RTK=0`). Claude Code chạy 17 lệnh Python qua shell `||` (`121–135 ms`/hook; mỗi `Bash`/`LSP` sinh 3 tiến trình = **`276–374 ms`**). | `[EV-A1-01]` `[EV-A1-02]` `[EV-A1-04]` `[EV-A1-05]` `[EV-A1-12]` | `Verified` |
| **H2:** Chênh lệch nội bộ Rust `0,62 ms` vs `7,88 ms` do biên dịch `Regex` hoặc I/O lặp | **Verified (hiệu chỉnh cơ chế)** | **39/39** `Regex::new` ĐÃ bọc `OnceLock`, nhưng vì `tdq-dispatch.exe` là tiến trình **one-shot**, `OnceLock` trống trở lại sau mỗi lần thoát → mỗi `run_command` biên dịch lạnh **14–15 Unicode Regex** (`7,22–8,04 ms`, chiếm **85–90%** thời gian nội bộ; 34/39 mẫu thuần ASCII). Đối chứng 15 lượt chứng minh I/O lặp `state.json` (2×) + `config.json` (2×) chỉ tốn **`+0,41 ms`** (`5,9%`). Phát hiện thêm `strip_powershell_herestrings` chạy lặp 9–10× và `collect_git_policy_violations` chạy 2× rồi vứt bỏ kết quả. | `[EV-A2-01]` `[EV-A2-02]` `[EV-A2-03]` `[EV-A2-04]` `[EV-A2-05]` | `Verified` |
| **H3:** Nhóm CLI Python nóng/nặng chiếm phần lớn độ trễ cộng dồn và có ROI cao khi chuyển sang Rust | **Xác nhận có điều kiện (Partially Confirmed)** | **Phát hiện đảo chiều:** `cProfile` (`76,44M` calls, `48,58s`) chứng minh **>99%** của `23.678,68 ms` ở `tdq_timing.py show` là **4 lỗi thuật toán Python** quét 6.429 tệp AGY (`1,06 GB`) rồi bác bỏ 100% (`--host claude` chạy chỉ **`110,23 ms`**, nhanh hơn **214,8×**). Tương tự, `tdq_state.py get` (`205,73 ms`) phí `100,09 ms` duyệt 940 thư mục trong `find_shadow_states`; `tdq_meta_gate` (`301,08 ms`) tốn `204 ms` cho 3 lệnh `git.exe`. **Phần đúng của H3:** Sau khi vá lỗi Python, 6–8 CLI gọi lặp dày/quét tệp thuần (`tdq_state` read-only, `i18n_check`, `token_budget`, `mcp_policy`, `tdq_domains`, `tdq_ccr`, `archify_artifacts` SHA-256, `doc_lint` cốt lõi) cứu **`~5–10 giây/request`** khi chuyển Rust. | `[EV-A3-02]` `[EV-A3-04]` `[EV-A3-05]` `[EV-A3-06]` `[EV-A3-07]` `[EV-A3-08]` `[EV-A3-10]` `[EV-A3-14]` | `Verified` (số đo) · `Inferred` (số lần gọi/req) |
| **H4:** Phần lớn script điều phối/git/setup/template phải giữ lại ở Python để tránh parity drift | **Verified** | **13 script lõi** chiếm **23.038 / 57.383 LOC (40,15%)** và **240 lượt thay đổi lịch sử** (`tdq_state` ghi 78, `tdq_setup` 44, `tdq_team` 25, `build_portable` 23, `tdq_lsp` 19, `tdq_test` 15...) gắn chặt vào tiến trình ngoài (`git`/`pytest`/`agent-lsp`), Python `ast`, template HTML hoặc bất biến đơn chủ ghi `state.json`. Đồng thời phát hiện lỗ hổng CI nghiêm trọng: `bin/` chỉ có 3/4 nền tảng (thiếu `darwin-x64`), bản Linux/macOS cũ hơn Windows **9 commit bảo mật**, và 32 commit `bin/` đã phình `.git` thêm `87,16 MiB` blob. | `[EV-A4-01]` `[EV-A4-03]` `[EV-A4-06]` `[EV-A4-11]` `[EV-A4-12]` `[EV-A4-13]` | `Verified` |

---

## 2. Đòn bẩy "0 dòng Rust mới" phải làm TRƯỚC (Giỏ 0 — Tiền đề bắt buộc)

Trước khi viết thêm bất kỳ dòng Rust nào, nghiên cứu phát hiện **4 hạng mục tiền đề** mang lại mức tăng tốc lớn nhất toàn hệ thống và vá lỗ hổng vận hành nghiêm trọng hiện hữu:

| Mã | Hạng mục tiền đề (Giỏ 0) | Hiện trạng thực đo | Kết quả kỳ vọng sau xử lý | Bằng chứng & Vị trí gốc |
|---|---|---|---|---|
| **P0.1** | **Vá 4 lỗi thuật toán `tdq_timing` / `tdq_transcript`** | `tdq_timing.py show` mất **`23.678,68 ms`** (quét 6.429 tệp AGY = `1,06 GB`, nhận 0 nguồn, in 12.848 dòng spam log, phình `docs/tdq/timing.jsonl` lên **`57,02 MB`** khiến `da_dong_so` mất `479,19 ms`). | Lọc `mtime >= started_at` (giảm `6.436 → 50` tệp, `-99,2%`), bổ sung trích `_projects` cho AGY, bỏ double-delta & SHA-256 khi `cache=off`, không đổ 6.390 nguồn bị loại vào `timing.jsonl` → **`~110–300 ms`** (nhanh **~80–200×**). | `[EV-A3-04]` `[EV-A3-05]` `[EV-A3-06]` `[EV-A3-07]` `[EV-A3-08]` `[EV-A3-09]` |
| **P0.2** | **Gỡ lớp bọc `node tdq_hook_launcher.mjs` tại lúc install/setup** | `install.py` và `tools/install_agy_plugin.py` đã xác định đúng OS và chuẩn bị sẵn binary bản địa nhưng vẫn giữ `node tdq_hook_launcher.mjs` trong `hooks.json` → cộng cố định **`+61–64 ms`** vào 100% hook AGY. | Giữ Node launcher trong gói phân phối `release/antigravity` để zero-config, nhưng tại `install.py` / `install_agy_plugin.py` / `tdq_setup.py` chạy smoke-test binary rồi chuyên biệt hóa `hooks.json` cục bộ thành `bin\tdq-dispatch.exe` hoặc `./bin/tdq-dispatch` → cắt ngay **`-62 ms` trên MỌI hook AGY** (`69,00 → 7,35 ms`, nhanh **9,4×**). | `[EV-A1-01]` `[EV-A1-02]` `[EV-A1-03]` |
| **P0.3** | **Khóa đồng bộ 4/4 binary & sửa đứt gãy CI đa nền tảng** | `plugins/tdq-workflow-agy/bin/` thiếu hẳn `tdq-dispatch-darwin-x64`; bản Linux & macOS ARM64 đang cũ hơn Windows **9 commit bảo mật** (`49ab7f21` vs `a60bf9d0`) do `build_agy_plugin.py` chỉ soát 4 byte magic; `build-rust-hooks.yml` không có Cargo cache và không chạy `pytest` parity trên CI Linux/macOS. | Nhúng `git_sha`/version vào `tdq-dispatch --version`, buộc `build_agy_plugin.py` kiểm khớp version cả **4/4 OS** (thêm `darwin-x64`), bật `Swatinem/rust-cache@v2`, chạy `pytest tests/test_rust_dispatch_parity.py` trên artifact 3 OS, và chuyển hướng lưu trữ binary sang GitHub Release + `SHA256SUMS` (chặn phình `87,16 MiB` blob trong `.git`). | `[EV-A4-01]` `[EV-A4-02]` `[EV-A4-03]` `[EV-A4-04]` `[EV-A4-07]` |
| **P0.4** | **Vá 3 điểm nghẽn thuật toán Python ở `tdq_state`, `i18n_check`, `tdq_test`** | `tdq_state.py get` tốn `100,09 ms` (48,7%) cho `find_shadow_states()` duyệt 940 thư mục thừa; `i18n_check.py` phí `157,46 ms` chạy `tokenize` trên 54 tệp thuần ASCII; `tdq_test.py` radius tốn `2.688,25 ms` vì `ast.parse` lại 249 tệp test không cache. | Bỏ `find_shadow_states` khỏi nhánh đọc `get`/`next` (`205 → ~105 ms` ngay cả khi fallback Python); pre-check byte > 127 trước `tokenize` trong `i18n_check`; thêm cache chỉ mục AST theo `(path, mtime, size)` ở `tdq_test` (`2,69s → ~80 ms`). | `[EV-A3-02]` `[EV-A3-10]` `[EV-A3-13]` |

---

## 3. Ma trận chấm điểm ROI / Rủi ro & Lộ trình tích hợp Rust (Giỏ 1 / Giỏ 2 / Giỏ 3)

### 3.1. Công thức chấm điểm minh bạch

Mỗi ứng viên Rust được chấm trên 4 tiêu chí thang `1–5`:
$$\text{Điểm ROI} = (\text{Tần suất} \times \text{Độ tiết kiệm}) + \text{Độ sạch Parity} - \text{Rủi ro bảo trì}$$
*(Tối đa 29 điểm; **Giỏ 1:** >= 19 điểm · **Giỏ 2:** 12–18 điểm · **Giỏ 3:** 6–11 điểm hoặc phụ thuộc ngưỡng điều kiện).*

### 3.2. Bảng xếp hạng đầy đủ các hạng mục tích hợp Rust

| Giỏ | Mã | Hạng mục tích hợp Rust | Hiện trạng đo được | Mục tiêu sau khi làm | Tần suất | Tiết kiệm | Parity sạch | Rủi ro (-) | **Điểm ROI** | Bằng chứng `[EV]` & Tin cậy |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| **Giỏ 1** | **G1.1** | **Khử bẫy RTK trong `needs_python_command_gate`** (chuyển RTK `rewrite` + `STATE_CLI`/`TDQ:OUTPUT` fast-path sang Rust, chỉ đẩy `grep`/`rg` sang Python) | `git status`: **`198,77 ms`** (Node+cold) / `138,83 ms` (Rust+cold) / lên tới `2.257 ms` | **`~15 ms`** (nhanh **~9–13×**; cắt >80% `DelegatePython`) | 5 | 5 | 4 | 2 | **27** | `[EV-A1-05]` `[EV-A1-06]` `[EV-A2-03]` (`Verified`) |
| **Giỏ 1** | **G1.2** | **CLI đọc nhanh `tdq-dispatch cli state-get` & `state-next`** (chỉ đọc `schema_version == 6`, tái dùng `storage.rs`, tự fallback Python nếu file hỏng/khác schema) | `get`: **`205,73 ms`** · `next`: **`287,23 ms`** (16–32 lần/req = `3,8–7,5s`) | **`~8–12 ms`** (nhanh **~20–25×**, cứu **`3,5–7,0s/req`**) | 5 | 5 | 4 | 2 | **27** | `[EV-A3-01]` `[EV-A3-02]` `[EV-A3-03]` `[EV-A4-12]` (`Verified` đo · `Inferred` tần suất) |
| **Giỏ 1** | **G1.3** | **Tối ưu nội bộ `tdq-dispatch` (Zero-Regex-Waste + `InvocationContext`)**: byte-prefix guards + `(?-u)` cho 34/39 regex ASCII, 1-pass `ParsedCommand`, bỏ lặp `strip_powershell_herestrings` (9–10×) & `collect_git_policy_violations` (2×), 1× đọc `state`/`config`, bỏ 2× `canonicalize`, bỏ `reset_stop_streak` khi `count==0`, `break` sớm `find_project_ancestor` | `run_command`: `14,9–16,6 ms` (nội bộ `7,2–8,0 ms`); `edit_file` nội bộ `1,6–1,8 ms`; `UserPromptSubmit` nội bộ `7,2 ms` | `run_command`: **`~8,0–8,5 ms`** (nội bộ **`~0,5 ms`**, **-45%** khi gọi thẳng binary); giảm lock NTFS khi chạy đa subagent | 5 | 4 | 5 | 1 | **24** | `[EV-A2-01]` `[EV-A2-02]` `[EV-A2-04]` `[EV-A2-05]` `[EV-A2-06]` `[EV-A2-07]` `[EV-A2-09]` (`Verified`) |
| **Giỏ 1** | **G1.4** | **Port 5 nhánh `DelegatePython` gọn trong `PreToolUse`/`PostToolUse`**: `read_gate` > 2 KB (vá luôn lỗi thiếu overlap 70%), `PostToolUse` subagent (`_handle_spawn_event` 10 dòng), `subagent_dispatch_gate` (107 dòng), `lsp_gate` (`blast_radius` + `start_lsp` kiểm `.tdq-lsp-module.json`), `pre_tool_use.rs:1504` (10 dòng `[TDQ:TEAM]`) | `read_file` >2KB: `95,84 ms` (152,3 Node); `PostToolUse` subagent: `106,10 ms` (175,3 Node) | **`~8–10 ms`** mỗi nhánh (nhanh **~10–18×**, rủi ro parity rất thấp) | 4 | 5 | 5 | 1 | **24** | `[EV-A1-07]` `[EV-A1-08]` `[EV-A1-10]` `[EV-A1-11]` (`Verified`) |
| **Giỏ 1** | **G1.5** | **CLI `mcp-policy` & `domains-route` dùng chung lõi Rust** (cả 2 đã nhúng sẵn dữ liệu trong `tdq-dispatch`; churn cực thấp 2–4 commits) | `mcp_policy`: **`91,09 ms`** · `tdq_domains`: **`108,09 ms`** | **`~8–10 ms`** (nhanh **~10×**, thống nhất 1 nguồn sự thật với hook) | 4 | 4 | 5 | 1 | **20** | `[EV-A3-01]` `[EV-A4-09]` (`Verified`) |
| **Giỏ 2** | **G2.1** | **Nối Claude Code (`hooks/hooks.json`) sang `tdq-dispatch --host claude`**: thêm serializer `hookSpecificOutput` trong `protocol.rs`, gộp 17 lệnh Python, thiết lập kênh phân phối binary ngoài `main` (hoặc mở ngân sách `bin/` khỏi trần `161/161`) | `edit_gate`: `121,13 ms`; `Bash`/`LSP`: **3 tiến trình Python = `276–374 ms`** | **1 tiến trình Rust = `~10–15 ms`** trên nhánh nóng (nhanh **~18–25×** cho người dùng Claude Code) | 5 | 5 | 2 | 4 | **23*** *(xếp Giỏ 2 do phụ thuộc quyết định ngân sách `main` & kênh phân phối)* | `[EV-A1-12]` `[EV-A1-13]` `[EV-A4-05]` `[EV-A4-06]` (`Verified`) |
| **Giỏ 2** | **G2.2** | **Bộ kiểm định tĩnh & nén dữ liệu Rust (`i18n-check`, `token-budget`, `ccr`)**: quét UTF-8 bằng `ignore` + `memchr` (đã có trong `Cargo.lock`) và nén/xác minh SHA-256 bằng `sha2` (đã có sẵn); churn cực thấp (3–4 commits) | `i18n_check`: **`634,76 ms`** · `tdq_ccr` 55 KB: **`156,96 / 119,16 ms`** · `token_budget`: **`85,65 ms`** | `i18n_check`: **`< 25 ms`** (>25×); `ccr`: **`< 15 ms`** (>10×); `token_budget`: **`< 10 ms`** | 3 | 5 | 4 | 1 | **18** | `[EV-A3-10]` `[EV-A3-15]` `[EV-A4-09]` (`Verified` đo · `Inferred` tốc độ Rust) |
| **Giỏ 2** | **G2.3** | **Tăng tốc `Stop` active, `search_gate` fast-path & bypass `in_docs` cho leader**: nối lại `evaluate_open_plan_stop` đang có sẵn trong `stop_streak.rs`, đọc nhanh `.tdq-search.jsonl` cho `grep_search` đã mở tầng khái niệm, bỏ delegate `edit_file` trong `docs/` cho leader ở `subagent` mode | `Stop` active: `94,94 ms` (`155,94 ms` Node); `grep_search`: `96,69 ms` (`162,27 ms` Node) | **`~10–25 ms`** cho >75% lượt `Stop` và `grep_search` | 4 | 4 | 3 | 3 | **16** | `[EV-A1-09]` `[EV-A1-10]` `[EV-A1-11]` (`Verified`) |
| **Giỏ 2** | **G2.4** | **Lệnh băm `archify-hash` cho `archify_artifacts.check_manifest`** (tái dùng `sha2` + `ignore` băm 1.076 tệp nguồn) | `tdq_archify verify`: **`841,69 ms`** (trong đó `check_manifest` SHA-256 = **`650,03 ms`**) | **`< 40 ms`** cho phần băm SHA-256 (~16×), rút `verify` xuống ~200 ms | 2 | 5 | 5 | 1 | **14** | `[EV-A3-14]` `[EV-A4-09]` (`Verified` đo · `Inferred` tốc độ Rust) |
| **Giỏ 3** | **G3.1** | **Streaming JSONL transcript scanner (`tdq-dispatch cli transcript-scan`)** cho cửa sổ 50 tệp / 143 MB của phiên AGY hiện tại (dùng `serde_json` + `memchr` không dựng DOM toàn dòng) | Sau khi vá Giỏ 0 vẫn còn 50 tệp / 143 MB của request hiện hành (~1–3s nếu đọc bằng Python) | **`< 100 ms`** cho 150 MB JSONL | 2 | 4 | 3 | 3 | **8** | `[EV-A3-05]` `[EV-A3-07]` (`Verified` dung lượng · `Inferred` tốc độ) |
| **Giỏ 3** | **G3.2** | **Port lõi ổn định của `doc_lint`** (1.735 LOC, 43 commits — chỉ làm khi tách rule ra cấu hình dữ liệu hóa + giữ bộ parity test 1-1) | `doc_lint`: `90,26 ms` (1 tệp) / `160,32 ms` (79 tệp) / `214,77 ms` (199 tệp) | **`< 15–30 ms`** | 3 | 3 | 2 | 4 | **7** | `[EV-A3-11]` (`Verified`) |
| **Giỏ 3** | **G3.3** | **Tách binary thứ 2 `tdq-cli` (Phương án B)** — chỉ kích hoạt theo ngưỡng cứng ở §4.2 | Không cần ở Giỏ 1–2 | Cô lập hoàn toàn dependency nặng (ví dụ `tree-sitter`) khỏi `tdq-dispatch` | 1 | 3 | 4 | 3 | **4** *(có điều kiện)* | `[EV-A4-08]` (`Inferred`) |

---

## 4. So sánh Kiến trúc đóng gói Binary (Phương án A vs Phương án B) & Chiến lược Crate Rust

Theo quyết định người dùng ở vòng phỏng vấn, báo cáo **không đặt trần cứng 4 MB/binary**, nhưng đánh giá trung thực mọi tác động về dung lượng nhân 4 hệ điều hành, thời gian nạp trang (`mmap` / Windows Defender / `.rela.dyn`), độ phức tạp CI và khóa ngân sách `hot_direct <= 25,0 ms` tại `tests/test_rust_latency_benchmark.py` `[EV-A4-08]`.

### 4.1. So sánh trực diện 2 phương án trên 6 tiêu chí

| # | Tiêu chí | Phương án A: 1 Multi-call Binary (`tdq-dispatch` + subcommands) | Phương án B: Cargo Workspace (`tdq-core`) + 2 Binary (`tdq-dispatch` + `tdq-cli`) | Nhãn tin cậy |
|---|---|---|---|---|
| **1** | **Cold-start & Page-fault tầng Hook** | OS nạp trang theo yêu cầu (`mmap`). Với Giỏ 1–2 dùng chung `serde`/`serde_json`/`regex`/`sha2` + `lexopt`/`ignore`, binary tăng nhẹ `2,1 → 2,4–3,2 MB` → page-fault `< 0,3 ms`, giữ an toàn dưới trần `hot_direct <= 25 ms`. **Cảnh báo:** nếu nhét `tree-sitter` (+4–12 MB), `.rela.dyn` (hiện 200 KB trên Linux musl) và thời gian Defender/AMFI băm tệp sẽ đe dọa tầng hook. | `tdq-dispatch` bị cô lập hoàn toàn (~2,0–2,5 MB cố định) dù `tdq-cli` phình lên 8–15 MB. | Hiện trạng PE/ELF: `Verified` (`[EV-A4-03]`, `[EV-A4-08]`); dự phóng: `Inferred` |
| **2** | **Tổng dung lượng phân phối (× 4 OS)** | **4 tệp** → ước **~9,6–12,8 MB** tổng (chỉ tăng ~1,1–4,3 MB so với 4 OS hiện tại ~8,5 MB), không nhân đôi phần lõi `std + serde_json + regex` (~1,5–1,9 MB/tệp). | **8 tệp** → ước **~18–23 MB** (nặng gấp **~1,8–2,0×** Phương án A cho cùng tính năng Giỏ 1–2; lên tới **32–56 MB** nếu thêm `tree-sitter`). | Hiện trạng 3 OS = `6,50 MB`: `Verified`; ước tính: `Inferred` |
| **3** | **CI 4 OS & Nguy cơ Cross-OS Skew** | 1 bước link/OS, **4 artifact**, giảm một nửa bề mặt lỗi lệch phiên bản chéo OS. | 2 bước link/LTO (+35–60% thời gian CI), **8 artifact** phải đồng bộ version/hash và kiểm magic header. | CI workflow: `Verified` (`[EV-A4-01]`); biên độ link: `Inferred` |
| **4** | **Chia sẻ mã (`storage`, `lock`, `protocol`, `domains`, `mcp_policy`)** | Tự nhiên 100% trong cùng workspace, 0 ranh giới FFI/IPC. | Cần tách `crates/tdq-core` trước khi sinh binary thứ 2. | `Verified` (`[EV-A4-09]`, `[EV-A4-10]`) |
| **5** | **Đóng gói Portable (AGY + Claude Code)** | 1 bảng tra cứu target trong `tdq_hook_launcher.mjs`, `build_agy_plugin.py`, `install_agy_plugin.py` và Python shim; chỉ tốn **4 slot** nếu ship vào `main`. | Nhân đôi bảng ánh xạ target, `chmod`, verify và tốn **8 slot** trên nhánh `main` (vốn đang 0 slot dự phòng ở `161/161`). | `Verified` (`[EV-A4-04]` `[EV-A4-05]` `[EV-A4-06]`) |
| **6** | **Trải nghiệm gọi lệnh & Tương thích `skills/`** | Giữ nguyên cú pháp hook `--event <E>` và thêm `cli <subcmd>` (không dùng symlink `argv[0]` vì Windows mặc định `core.symlinks=false`). Bọc sau **Python shim minh bạch** (`scripts/*.py` tự ủy quyền sang Rust khi khớp version, rơi về Python 100% khi `TDQ_RUST_CLI=0` hoặc thiếu binary) → **0 dòng sửa trong `skills/`**. | Tương tự nếu dùng Python shim minh bạch; tên `tdq-cli` trực quan hơn nếu gọi trực tiếp nhưng không tạo lợi thế đáng kể khi đã có shim. | `Verified` (`[EV-A4-11]`) |

### 4.2. Khuyến nghị chốt: "Cargo Workspace Multi-call theo giai đoạn"

- **Giai đoạn Giỏ 1 & Giỏ 2 → Chọn Phương án A xây trên cấu trúc Cargo Workspace (`crates/tdq-core` + `crates/tdq-dispatch` → xuất 1 multi-call binary duy nhất/OS):** vừa tránh lặp 4× dung lượng runtime (~8–10 MB tiết kiệm) và giảm nửa rủi ro CI skew, vừa có sẵn ranh giới thư viện `tdq-core` sạch để tách binary thứ 2 trong 1 buổi nếu sau này cần.
- **Ngưỡng kích hoạt tách sang Phương án B (`crates/tdq-cli` ở Giỏ 3):** chỉ tách khi phát sinh ít nhất 1 trong 3 điều kiện: (a) đưa grammar C nặng như `tree-sitter` (+4–12 MB), (b) binary `tdq-dispatch` vượt ~6 MB làm độ trễ cold-start hook tiến sát trần `hot_direct <= 25 ms`, hoặc (c) thêm thư viện C không an toàn với cross-compile `x86_64-unknown-linux-musl`.

### 4.3. Chiến lược Crate Rust (tối giản nhưng đúng chỗ)

| Crate / API | Hiện trạng (`Cargo.lock` = 25 crate) | Khuyến nghị | Lý do kỹ thuật (đã đối chiếu đa trục) |
|---|---|---|---|
| `std::sync::OnceLock` & `std::fs::File::try_lock()` | Có sẵn trong `std` (0 dep) | **Giữ & khai thác triệt để** | Đã chứng minh an toàn khóa NTFS với Python `msvcrt.locking()` qua 20 tiến trình (`[EV-A4-10]`); KHÔNG cần `once_cell`, `fs2` hay `fs4`. |
| `serde` + `serde_json` + `sha2` | Đang dùng (`Cargo.toml`) | **Giữ nguyên** | Tái sử dụng trực tiếp cho `state-get`, `ccr`, `archify-hash`, `mcp-policy` (`[EV-A4-09]`). |
| `regex` (+ `(?-u)` cho mẫu ASCII) vs `regex-lite` | `regex 1.13.2` đang dùng | **Giữ `regex` + dùng byte-prefix guard & `(?-u)` trên 34 mẫu ASCII** *(không vội hạ xuống `regex-lite`)* | Trục 2 chứng minh byte-prefix guard đã cắt ~85–90% chi phí biên dịch lạnh; Trục 4 chỉ ra `i18n_check`/`doc_lint`/Vietnamese UTF-8 vẫn hưởng lợi từ DFA/Unicode của `regex` trong khi người dùng đã gỡ trần 4 MB. **Cấm dùng `RegexSet`** cho các mẫu có điều kiện ở tiến trình one-shot vì biên dịch cả nhánh không chạy (`[EV-A2-02]`, `[EV-A2-08]`). |
| `memchr` + `aho-corasick` | **Đã có sẵn** (`Cargo.lock:5-12,80-85`) | **Khai thác trực tiếp (0 crate mới)** | Rất nhanh cho lọc từ khóa đa mẫu trong `doc_lint`, `tdq_ccr` secret redaction và quét non-ASCII trong `i18n_check` (`[EV-A4-09]`). |
| `lexopt` (hoặc parser tay mở rộng) vs `clap` | Chưa có | **Chọn `lexopt`** (0 dep, ~5–15 KB) | Tránh proc-macro build chậm và +1–3 MB của `clap` cho CLI nội bộ gọn nhẹ. |
| `ignore` (Giỏ 2) | Chưa có | **Thêm cho Giỏ 2** (~100–180 KB) | Tôn trọng `.gitignore`, tái dùng `regex`/`memchr`, có sẵn `WalkParallel` cho `i18n_check`/`archify-hash`. |
| `rayon` | Chưa có | **Trì hoãn — chỉ thêm khi đơn luồng > 50 ms** | Repo TDQ hiện cỡ 200–1.076 tệp; đo đơn luồng Rust trước để tránh kéo thêm ~10 crate không cần thiết. |
| `tree-sitter` | Chưa có | **Loại khỏi Giỏ 1–2** | +4–12 MB, đòi hỏi C toolchain trên `linux-musl`, trùng công việc với `agent-lsp`, `graphify` và cache AST Python (`[EV-A3-13]`). |

---

## 5. Danh sách Giữ lại ở Python (Ranh giới không chuyển sang Rust — Giả thuyết H4)

### 5.1. 13 Script / Subsystem CLI PHẢI giữ nguyên ở Python (23.038 LOC = 40,15% `scripts/`, 240 commits) `[EV-A4-12]` `[EV-A4-13]`

| # | Script / Subsystem | LOC | Commits | Lý do bắt buộc giữ lại ở Python |
|---|---|---:|---:|---|
| 1 | `scripts/tdq_state.py` **(toàn bộ nhánh ghi: `init`, `set`, `approve`, `pause`, `resume`, `lech`, `escalate-to-build`, `hotfix`, `reset`)** | 3.800 | **78** | Hạng #1 LOC & #1 churn; bất biến `docs/kien-truc.md:25` khóa đơn chủ ghi `state.json` và tái sinh `STATE.md` `[EV-A4-11]` `[EV-A4-12]`. |
| 2 | `scripts/tdq_setup.py` | 3.230 | **44** | 99% là cài đặt công cụ ngoài (`winget`/`uv`/`npm`/`agent-lsp`), khóa `TDQ_KHONG_CHAM_MAY=1`, churn hạng #2. |
| 3 | `scripts/tdq_team.py` | 3.316 | **25** | Bị nghẽn bởi `git worktree` / `git merge-tree`, luật chia đợt thay đổi thường xuyên. |
| 4 | `scripts/tdq_archify.py` (+ 4 module portal/model/delivery = 6.118 LOC) | 2.100 | 8 | Sinh template HTML/CSS/JS phức tạp, chạy 1–2 lần/request (chỉ tách phần băm SHA-256 `archify_artifacts` sang Rust ở Giỏ 2). |
| 5 | `scripts/tdq_eval.py` | 1.922 | 7 | Dev-only (bị loại khỏi bản release), thời gian 100% phụ thuộc LLM API. |
| 6 | `scripts/tdq_test.py` | 1.836 | **15** | Dựa sâu vào `ast.walk` chuẩn của Python; điểm chậm `2,69s` giải quyết bằng cache AST Python; phần lớn thời gian nằm ở `pytest` con `[EV-A3-13]`. |
| 7 | `scripts/tdq_simulate_verify.py` | 1.372 | 3 | Điều phối kiểm thử tích hợp `agy`/`node`/`rtk`/JSON-RPC, chỉ chạy khi verify cài đặt. |
| 8 | `scripts/tdq_plan_scaffold.py` | 1.175 | 2 | Kết hợp Python `ast` + sinh template Markdown tiếng Việt, chỉ chạy 1 lần ở phase `plan`. |
| 9 | `scripts/rtk_integration.py` | 1.049 | 3 | Tải GitHub API + vá TOML đặc thù OS, chạy hiếm lúc setup. |
| 10 | `scripts/tdq_lsp.py` | 1.021 | **19** | 100% nghẽn ở `agent-lsp doctor` và language server bên ngoài, churn cao. |
| 11 | `scripts/build_portable.py` | 930 | **23** | Chuỗi Git plumbing + `ast` kiểm bao đóng import, chỉ chạy lúc release. |
| 12 | `scripts/tdq_checkportable.py` | 747 | **12** | Chạy 1 lần khi cài bundle trên máy đích, chia sẻ hằng số với `build_portable.py`. |
| 13 | `scripts/tdq_paperclip_bridge.py` | 540 | 1 | HTTP `urllib` opt-in (`enabled=false`); chuyển Rust sẽ phải kéo stack TLS/HTTP +2–4 MB vô ích. |

*(Gộp thêm vỏ điều phối `tdq_meta_gate.py` vốn tốn 67,8% vào 3 lệnh `git.exe` `[EV-A3-12]`, `tdq_checkstatus.py`, `skill_router.py`, `skill_inventory.py` và nhóm `canvas_*`, **hơn 55% khối lượng mã `scripts/` nên giữ lại ở Python vĩnh viễn**.)*

### 5.2. 8 nhánh `RouteOutcome::DelegatePython` tần suất thấp nên giữ lại ở Python `[EV-A1-09]` `[EV-A1-14]`

- `SessionStart` (`main.rs:194`, 1 lần/phiên, kéo `tdq_setup`/`rtk`/`caveman`/`luat_gon` — đồng thời dọn bỏ mã chết `src/events/session_start.rs`).
- `SubagentStop` (`main.rs:199`) và `Stop` của subagent (`stop_streak.rs:71`, gắn chặt `tdq_team` blackboard/handoff/worktree).
- 5 nhánh `PreInvocation` (`pre_invocation.rs:216,219,222,232,236` cho `setup_pending`, lượt đầu phiên, user prompt mới, `compact`/`resume` vì phụ thuộc phân tích ngữ nghĩa duyệt tiếng Việt/Anh và `turn_snapshot` gọi `git`).

---

## 6. Phản biện rủi ro & Ngoại lệ (`QC-I3`)

1. **Chống ảo tưởng "Rust xóa sạch độ trễ trên Windows" (`Verified`, `[EV-A2-10]`):** Sàn tạo tiến trình Windows (`CreateProcess`) cố định ở **`7,23–7,87 ms`**. Do đó tối ưu nội bộ `tdq-dispatch` (G1.3) chỉ hạ `run_command` xuống mức sàn `~8,0–8,5 ms` và chỉ thực sự thấy rõ trên trải nghiệm người dùng **sau khi** đã gỡ lớp bọc Node (`-62 ms`, P0.2) và cắt bẫy RTK (`-183 ms`, G1.1).
2. **Chống bẫy "viết lại Rust để che lỗi thuật toán" (`Verified`, `[EV-A3-04]`..`[EV-A3-08]`):** Nếu chuyển thẳng `tdq_timing.py` / `tdq_transcript.py` sang Rust mà giữ nguyên lỗi quét 6.429 tệp AGY không lọc `mtime` và thiếu `_projects`, công cụ vẫn tốn hàng trăm ms đọc `1,06 GB` vô ích và vẫn in `no_usable_source`. Bắt buộc hoàn tất Giỏ 0 (Python) trước.
3. **Chống rủi ro parity drift & cross-OS security skew (`Verified`, `[EV-A4-03]` `[EV-A4-07]`):** Sự cố 2 binary Linux/macOS cũ hơn Windows 9 commit bảo mật cho thấy mở rộng Rust mà không khóa version-check 4/4 OS và chạy `pytest` parity trên CI đa nền tảng sẽ biến Rust thành điểm mù bảo mật. Mọi nhánh Rust mới bắt buộc giữ cờ thoát `TDQ_RUST_CLI=0` / `TDQ_HOOK_ENGINE=python` và test đối xứng 1-1.
4. **Chống phá vỡ trần ngân sách nhánh `main` (`Verified`, `[EV-A4-06]`):** Nhánh `main` đang ở đúng **`161/161` tệp (0 slot trống)**. Đưa Claude Code sang `tdq-dispatch` (G2.1) bắt buộc thiết kế cơ chế tải binary từ GitHub Release ở `tdq_setup.py` hoặc cập nhật minh bạch danh sách phê duyệt `tests/test_build_portable.py` kèm giải pháp tránh lặp 87 MiB binary blob trong Git.
5. **Chống âm tính giả bảo mật khi thêm byte-prefix guard trong Rust (`Inferred`, `[EV-A2-02]`):** Các bộ lọc chuỗi nhanh trước regex (`@'`, `>`, `graphify`, `git`) phải xét đủ biến thể hoa/thường và lệnh vỏ bọc (`pwsh -EncodedCommand`, `cmd /c`) và phải vượt toàn bộ suite bảo mật `command_parser::tests`, `pre_tool_use::tests` cùng `tests/test_rust_dispatch_parity.py`.

---

## Thời gian

*(Output nguyên văn của `py -3 -X utf8 scripts/tdq_timing.py show` — đồng thời là bằng chứng thực tế trực tiếp cho phát hiện P0.1 về 1,35 MB log thừa và `no_usable_source` của `tdq_timing.py`.)*

```text
Request `2026-11-28-1153-research-toi-uu-rust-tdq` · lane full · opened at 2026-11-28T11:54:51+07:00

| Phase | Wall clock | Times entered |
|---|---|---|
| idle | 0s | 1 |
| analyze | 5 min | 1 |
| spec | 3 min | 1 |
| plan | 7 min | 1 |
| mode | 1 min | 1 |
| implement | 18 min | 1 |
| Total | 34 min |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
Host metrics unavailable (5 hidden: api_request_seconds, tool_call_seconds, background_job_seconds, observed_union_seconds, unattributed_seconds): no_usable_source, no_usable_observations, wall_minus_observed_union;no_usable_observations

## Agent Role Telemetry

| Role | Runs | First pass | Rate | Retries | Avg elapsed | Models |
|---|---|---|---|---|---|---|
| self | 7 | 7 | 100% | 0 | — | — |
| tdq-qc-tester | 6 | 6 | 100% | 0 | — | — |
| tdq-implementer | 2 | 2 | 100% | 0 | — | — |
```

---

## Thân PR (soạn sẵn)

**Tóm tắt:** Hoàn tất nghiên cứu định lượng 4 trục trên toàn bộ tầng hook và 82 script CLI Python của TDQ-Workflow, đề xuất lộ trình tích hợp mở rộng Rust theo Giỏ 0 (tiền đề sửa lỗi Python/CI/gỡ Node launcher) → Giỏ 1 → Giỏ 2 → Giỏ 3 trên kiến trúc Cargo Workspace 1 multi-call binary/OS cùng ranh giới giữ lại 13 script lõi ở Python.
**Trước/Sau:** `docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.html` (sơ đồ Archify HTML đối chiếu hiện trạng 3 tiến trình và kiến trúc đề xuất Rust–Python 2 tầng).
**Đã kiểm:**
- `QC-I1` / `QC-I2`: 52/52 bản ghi `[EV-A1-01]`..`[EV-A4-13]` trong `evidence.jsonl` xác minh 100% đường dẫn và phạm vi dòng trên đĩa.
- `bench-cli.json`: 26 kịch bản CLI benchmark chuẩn hóa trên Windows x64 + `cProfile` (`76,44M` calls) cho `tdq_timing.py show`.
- `py -3 -X utf8 scripts/doc_lint.py --pair docs/tdq/spec/2026-11-28-1153-research-toi-uu-rust-tdq.md docs/tdq/plan/2026-11-28-1153-research-toi-uu-rust-tdq.md` — PASS (exit 0).
- `py -3 -X utf8 scripts/doc_lint.py docs/tdq/reports/2026-11-28-1153-research-toi-uu-rust-tdq.md` — PASS (exit 0).
- `py -3 -X utf8 scripts/tdq_archify.py verify ...` — PASS (exit 0).
- `py -3 -X utf8 scripts/tdq_meta_gate.py` — PASS (2/2 checks, 0,21s, exit 0); `git status --porcelain` xác nhận 0 tệp sửa ngoài `docs/`.
**Rủi ro hồi quy:** Không có — request chỉ đọc mã nguồn (`work_kind=investigate`), 0 tệp mã nguồn sản phẩm bị chỉnh sửa.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-28-1153-research-toi-uu-rust-tdq.manifest.json -->
<!-- manifest_digest: 86916fe137a1d8d1c1e046de8ec5b4e62067e7b49a04946b9df981b9e950b974 -->
<!-- tdq-archify-binding:end -->