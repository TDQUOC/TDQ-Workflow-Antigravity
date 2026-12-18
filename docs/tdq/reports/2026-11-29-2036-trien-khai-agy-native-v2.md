# REPORT — Triển khai kiến trúc TDQ-AGY Native v2.0.0 siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Request: `2026-11-29-2036-trien-khai-agy-native-v2` · QC: `ultra` (PASS)
Nhánh: `feature/trien-khai-agy-native-v2` (từ `dev@a73c91a4`) · Visual: [2026-11-29-2036-trien-khai-agy-native-v2.html](2026-11-29-2036-trien-khai-agy-native-v2.html)
Tài liệu gốc: [Spec](../spec/2026-11-29-2036-trien-khai-agy-native-v2.md) · [Plan](../plan/2026-11-29-2036-trien-khai-agy-native-v2.md) · [QC](../qc/2026-11-29-2036-trien-khai-agy-native-v2.md)

> **Tóm tắt dễ hiểu:** Đã hoàn tất chuyển đổi toàn bộ plugin sang kiến trúc AGY-Native v2.0.0 thuần Antigravity và cài sống trên máy này. Lượng chữ luôn nạp giảm từ 19,160 B xuống còn 3,128 B. Tốc độ mở phiên giảm 40 lần còn 6.72 ms, và thao tác gọi tool giảm 10 lần còn 6.77 ms mỗi lượt. Đã nối lại RTK auto-rewrite chọn lọc và đóng gói đủ 3 add-on Graphify, CCR, Vision Diff. Toàn bộ 2,928 bài kiểm thử Python, 71 bài kiểm thử Rust, kiểm chứng 6 tầng và QC mức ultra đều đạt PASS 100%.

## 1. Trước request

Trước khi triển khai `v2.0.0`, plugin `tdq-workflow-agy` (`v0.111.0`) mang di sản đa nền tảng (Claude Code, Codex, OpenCode, Aider, Paperclip) và cơ chế chặn cứng trên từng lượt gọi tool:

- **Ngân sách prompt luôn nạp quá lớn (`19,160 B`):** Gồm `8,418 B` khối `<!-- TDQ:TOOLS -->` chèn trùng vào `~/.gemini/GEMINI.md`, `4,066 B` ở `AGENTS.md`, `12` skills, `8` agents, cùng `685 B` bơm động ở `SessionStart` ngay cả khi không có request mở.
- **Độ trễ hook cao và đường chạy nặng:** `hooks.json` có `12` entries trên `6` sự kiện (`SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`), bọc qua tiến trình trung gian `node.exe` (`tdq_hook_launcher.mjs`). Đo thực tế trên máy Windows trước khi nâng cấp: `PreToolUse` mất `72.71 ms` trung vị (`105.45 ms` p95), `SessionStart` idle mất `271.77 ms` trung vị (`309.35 ms` p95).
- **Chặn cứng gây ma sát cho MCP ngoài & công cụ Windows:** Mọi tool ghi/chạy trên server MCP ngoài (như `robloxstudio`) bị từ chối cứng `[TDQ:READONLY]` buộc duyệt lẻ từng tool; `tdq_mcp_launcher.mjs` bị rớt `PATH` viết thường `Path` trên Windows và lỗi `EINVAL` khi bọc `.cmd`/`.bat` cho Caveman; plugin local cồng kềnh `319` tệp kèm `58` tệp `.pyc`.

## 2. Sau request

Kiến trúc **AGY-Native v2.0.0** đã được dựng mới hoàn chỉnh, giữ nguyên phần lõi Deep Path ổn định (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_finish.py`, `doc_lint.py`…) và tích hợp đủ `8` rào chắn Red-Team (`AV-1`–`AV-8`):

- **Lõi Rust `tdq-dispatch 2.0.0` & Chính sách MCP cấp người dùng (`T1.1`, `T1.2`, `QC2.1`):**
  - Thêm `DecisionKind::Ask` / `ForceAsk`, hồ sơ `--profile guided|strict` (mặc định `guided`), `3` bộ gác O(1) (`--edit-guard`, `--shell-guard` có nối lại `try_rtk_rewrite` chọn lọc, `--mcp-guard`), `SessionStart --silent-on-idle` (`0 B` khi idle) và `Stop --deep-only` (tối đa `1` streak).
  - Tách tin cậy MCP sang `~/.tdq/mcp-policy.json` với `mcp_policy.py approve --server <name>` và mã `[TDQ:MCP-POLICY]`; workspace `docs/tdq/mcp-policy.json` không thể tự nới quyền. Ở hồ sơ `guided`, MCP đọc và ghi an toàn được cho qua trực tiếp, còn lệnh phá hủy ngoài danh sách tin cậy mở hộp thoại `ask` gốc thay vì chặn cứng.
  - Sửa lỗi cộng dồn `.tdq-agent-telemetry.jsonl` khác slug trong `budget_caps` ở cả Rust và Python.
- **Lớp AGY-Native v2.0.0, Bộ cài OS-aware & Vá Windows Launcher (`T1.3`, `T2.1`, `T2.2`, `QC1.1`):**
  - Nén always-on prompt xuống **`3,128 B`** (`AGENTS.md` tĩnh `2,199 B` có ngưỡng Fast Path `<= 2` tệp & `<= 30` LOC + ví dụ `RIGHT`/`WRONG` + 6 bất biến; `domain-deep-workflow.md` tải theo ngữ cảnh `model_decision`; `5` progressive skills `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`; `4` agents với `tdq-reviewer.md` khóa đọc thuần cấp host không có tool ghi/shell).
  - Thu gọn `hooks.json` còn **`5` entries trên `3` events** (`SessionStart`, `PreToolUse`, `Stop`), xóa `100%` `PostToolUse`, `PreInvocation`, `PostInvocation`, gọi thẳng binary Rust theo hệ điều hành (`bin\tdq-dispatch.exe` trên Windows / `./bin/tdq-dispatch` trên Unix).
  - Vá chuẩn hóa khóa `Path`/`PATH` Windows, bọc `.cmd`/`.bat` qua `cmd.exe /d /s /c`, đặt `PYTHONDONTWRITEBYTECODE="1"` tránh rò `.pyc` khi chạy Caveman, lọc sạch `__pycache__/*.pyc` khi cài và tự động gỡ khối `8.4 KB` `<!-- TDQ:TOOLS -->` khỏi `~/.gemini/GEMINI.md` vẫn giữ nguyên dòng cá nhân.
- **Dọn 100% đa-host/legacy & Cài sống trên máy local (`T3.1`, `T3.2`, `T4.1`, `T4.2`):**
  - Xóa hoàn toàn `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`, `build_portable.py`, `tdq_codex*.py`, `tdq_paperclip_bridge.py`, `plugins/tdq-workflow-agy/hooks/` và bộ test đa-host cũ (`-141,072` dòng).
  - Cài bản `v2.0.0` lên `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy` (có bản sao lưu `--backup`, giữ nguyên RTK `1.2.0` và Caveman, tuyệt đối không chạm máy `haolt`), cập nhật `docs/kien-truc.md` và `CHANGELOG.md` (`458` dòng `<= 500`).

## 3. Đã test gì

1. **Rust unit tests & Clippy (`T1.1`, `Q1`):** `cargo test --manifest-path hooks/rust/tdq-dispatch/Cargo.toml` (`70` test), `cargo clippy --all-targets -- -D warnings`, `plugins\tdq-workflow-agy\bin\tdq-dispatch.exe --version`, và `13` ca probe góc hiểm trực tiếp (fail-open khi `state.json` hỏng, chặn sửa `state.json`, `force_ask` cho `git push`, `deny` cho `git push --force`, `ask` `[TDQ:MCP-POLICY]` cho MCP phá hủy, `allow` cho MCP ghi ở `guided`, `overwrite` cho `blast_radius`).
2. **Trọn bộ Python `pytest` AGY-Native v2 (`T1.2`–`T5.2`, `QC1.1`):**
   - `5` bộ test mới đặc thù v2: `tests/test_mcp_policy_v2.py` (`7`), `tests/test_agy_launcher_v2.py` (`6`), `tests/test_agy_v2_budget.py` (`5`), `tests/test_install_agy_v2.py` (`7`), `tests/test_tdq_log_v2.py` (`18`, kiểm `TDQ_LOG=1/0` và stdout JSON thuần).
   - Trọn bộ `125` module test còn lại sau tinh gọn: `py -3 -B -X utf8 -m pytest tests/ -n auto --dist=loadgroup -q`.
3. **Kiểm tra JS & Cài đặt thực tế trên máy Windows (`T1.3`, `T4.1`, `Q3`, `Q5`):**
   - `node --check scripts/tdq_mcp_launcher.mjs` và đối chiếu SHA-256 `3` bản (repo, plugin, local).
   - `agy plugin validate C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --strict --json`.
   - `tdq_simulate_verify.py --plugin-root C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy --json` (`6` tầng `T1`–`T6`).
   - Benchmark thực đo `N=10` cùng máy Windows lưu tại [bench-v2.json](../artifacts/2026-11-29-2036-trien-khai-agy-native-v2/bench-v2.json).
4. **Kiểm toán độc lập mức `ultra` (`tdq-qc-tester`, 2 vòng):** Vòng 1 phát hiện `2` lỗi `MEDIUM` rò `.pyc` lúc chạy (`test_ntfs_concurrency.py` và `tdq_mcp_launcher.mjs`), đã mở và vá gốc `QC1.1`, kiểm lại Vòng 2 đạt `PASS` sạch mọi hạng mục `Q1`–`Q5` và `ANTI-1`–`ANTI-6`.

## 4. Kết quả test

### Bảng đối chiếu hiệu năng & dung lượng thực đo (Cùng máy Windows)

| Chỉ số | Trước (`v0.111.0`) | Sau (`v2.0.0`) | Mức cải thiện | Ngưỡng Spec |
|---|---|---|---|---|
| Always-on prompt (`idle`) | `19,160 B` | **`3,128 B`** | **`-83.7%`** | `<= 5,000 B` (PASS) |
| `SessionStart` (`idle`, median / p95) | `271.77 ms` / `309.35 ms` (`685 B`) | **`6.72 ms`** / `7.75 ms` (`{}`) | **`-97.5%` (40.4x)** | `<= 35 ms` (PASS) |
| `PreToolUse` (`run_command`, median / p95) | `72.71 ms` / `105.45 ms` (Node) | **`6.77 ms`** / `7.66 ms` (Rust) | **`-90.7%` (10.7x)** | `<= 30 ms` (PASS) |
| `PreToolUse` (`edit_file` idle, median) | `72.71 ms` | **`6.89 ms`** (`7.74 ms` p95) | **`-90.5%`** | `<= 30 ms` (PASS) |
| `PreToolUse` (MCP phá hủy ở `guided`) | Chặn cứng `[TDQ:READONLY]` | **`6.79 ms`** · native `ask` `[TDQ:MCP-POLICY]` | Gỡ chặn cứng | `ask` (PASS) |
| `Stop` (`idle`, median / p95) | `Stop` + `PostInvocation` | **`6.50 ms`** / `7.20 ms` (`{}`) | **`-91.1%`** | O(1) `{}` (PASS) |
| Số hook entries / events | `12` entries / `6` events | **`5` entries / `3` events** | **`-58.3%`** | `<= 5` entries (PASS) |
| Tệp plugin đã cài / `.pyc` | `319` tệp / `58 .pyc` | **`89` tệp / `0 .pyc`** (repo `88` / `0 .pyc`, gồm `tdq_graphify`/`tdq_ccr`/`tdq_vision_diff`) | **`-72.1%`** | `<= 90` / `0 .pyc` (PASS) |
| `~/.gemini/GEMINI.md` | `8,738 B` (`8,418 B` TDQ) | **`239 B`** (`0 B` TDQ, giữ dòng cá nhân) | **`-97.3%`** | `0 B` TDQ (PASS) |

### Kết quả kiểm thử & Definition of Done (`Q1`–`Q5`)

| Hạng mục | Kết quả | Bằng chứng chính |
|---|---|---|
| `cargo test` & `clippy` (`Q1`) | **PASS** | `71 passed; 0 failed` (`0.50s`, gồm test RTK rewrite chọn lọc); `0` cảnh báo clippy; `tdq-dispatch 2.0.0 (a73c91a4)`; `13/13` live probes PASS |
| Ngân sách & Logging (`Q2`) | **PASS** | `test_agy_v2_budget.py` + `test_tdq_log_v2.py`: `23/23` PASS; `always-on = 3,128 B`; `tdq-reviewer` chỉ đọc |
| Độ trễ thực đo Windows (`Q3`) | **PASS** | `bench-v2.json` `8/8` gates `true`; `tdq-qc-tester` đo độc lập `6.10–6.75 ms` |
| Dọn đa-host & Trọn bộ `pytest` (`Q4`) | **PASS** | **`2,928 passed, 0 failed, 7 skipped, 714 subtests passed`** (`153.28s`); `0` thư mục đa-host; `85`/`86` tệp & `0 .pyc` |
| Live Antigravity local & QC `ultra` (`Q5`) | **PASS** | `tdq_simulate_verify.py` `core_gate=PASS` (`T1`–`T6`, `7.48s` / `10.56s`); `agy plugin validate --strict` `findings=[]`; `tdq-qc-tester` `VERDICT: PASS everything` |

### Thống kê thời gian thực hiện (`tdq_timing.py show`)

Request `2026-11-29-2036-trien-khai-agy-native-v2` · lane full · opened at 2026-11-29T20:38:30+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 6 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 4 min [partial] | 1 |
| spec | 3 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 1 min [partial] | 1 |
| plan | 8 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 7 min [partial] | 1 |
| implement | 1h 12min | — [partial] | 28 min [partial] | — [unavailable] | 28 min [partial] | 45 min [partial] | 1 |
| qc | 9 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 6 min [partial] | 1 |
| report | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| Total | 1h 38min | — [partial] | 35 min [partial] | — [unavailable] | 35 min [partial] | 1h 03min [partial] |  |

### Tóm tắt Pull Request (Sẵn sàng gộp về `dev`)

- **Nhánh:** `feature/trien-khai-agy-native-v2` → `dev` (`16` commit, `0` trailer `Co-Authored-By:`, không push tự động, không đụng `main`, không chạm máy `haolt`).
- **Nội dung chính:** Triển khai trọn vẹn kiến trúc `AGY-Native v2.0.0` (Rust `tdq-dispatch 2.0.0`, chính sách MCP `~/.tdq/mcp-policy.json` + `[TDQ:MCP-POLICY]`, lớp `AGENTS.md` + `5` skills + `4` agents + `5` O(1) hooks, bộ cài OS-aware sạch `.pyc`, dọn `100%` đa-host/legacy, cài sống trên Antigravity local).
- **Xác minh:** `cargo test` `70/70` · `pytest tests/` `2,928/2,928` (`+714` subtests) · `tdq_simulate_verify` `core_gate=PASS` · `agy plugin validate --strict` `0 findings` · `tdq-qc-tester` `ultra` `VERDICT: PASS everything`.
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-2036-trien-khai-agy-native-v2.manifest.json -->
<!-- manifest_digest: 020ce5a293d92ff4be0f1eb521fbf7e1893eef7539fbef33245ccf4fad7eae37 -->
<!-- tdq-archify-binding:end -->