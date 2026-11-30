# QC — Xử lý 3 Đợt Audit v2.0.0, Cổng Duyệt Chat Turn và Tự Động Kích Hoạt Skill Antigravity

Ngày: 2026-11-30 · Plan: ../plan/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md (Vòng 2 — sau `QC1.1`, mức `ultra`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md

## Dev Behavior QC Card

- **Luồng đổi:** Hợp nhất và vá toàn bộ 29 Quality Issues + 11 Optimizations trên 3 lớp (Rust `tdq-dispatch 2.0.0` đa nền tảng, 52 script SSOT Python/Node.js + `install.py`, hệ thống prompts/rules/5 skills/4 agents AGY-Native v2.0.0 với Plain Chat Turn Approval UX và Antigravity 4-root Auto-Skill `--match`).
- **Chạy thử thật (Before -> After + Bằng chứng tươi):**
  - Trước: binary Linux/macOS kẹt bản cũ, `install.py` có fallback chết, RTK làm gãy `$env:`/`2>&1`, Approval UX hiện popup `ask_question` che mất summary, 4 refs `95–99%` trần, `tdq_timing.py status` `~2.1s` (lên tới `1379.59ms` trên transcript 86 MB), `tdq_state.py next` `~270.78ms`, `pytest` ở root có `20` collection errors, `hooks/scripts/` (14 file) & `skills/tdq-conventions/` còn dư thừa, `manifest.json` lệch 99 file.
  - Sau (`QC1.1` + rebuild 3 OS): `cargo clippy --all-targets -- -D warnings` (0 warnings ở Win + `ubuntu-100-95` + `mbair`), `cargo test --locked` (`76/76` PASS ở cả 3 OS), `tdq_simulate_verify.py` (`Windows 4.824s`, `Linux nuc 1.079s`, `macOS mbair 5.104s` — `core_gate=PASS`), `pytest -n auto --dist=loadgroup --tb=short -q` (`2773 passed, 6 skipped, 595 subtests passed` trên `2779` test thu thập với `0` lỗi), `agy plugin validate --strict` PASS trên cả repo & `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy` (`0` lỗi, `0 .pyc`), SHA-256 3 file nền của user nguyên vẹn, `tdq_timing.py status` = `118.12 ms`, `tdq_state.py next` = `115.15 ms`, RTK `10.25–11.12 ms`, `tdq-reviewer` Red-Team Vòng 2 đạt `VERDICT: PASS`.
- **Rủi ro còn lại:** Có 2 điểm P2 minor được `tdq-reviewer` ghi nhận sau `QC1.1` (`is_safe_tdq_cli_segment` check cờ `-c`/`-m` theo token rời; `check_shell_tier1_denies` 78 LOC và `handle_edit_guard_v2` 53 LOC vượt nhẹ ngưỡng 50 LOC nhưng cấu trúc phẳng chỉ gồm guard tuần tự). `0` lỗi P0/P1 còn mở.

| # | Hạng mục | Lệnh đã chạy | Kết quả | PASS/FAIL |
|---|---|---|---|---|
| Q1 | Rust `tdq-dispatch 2.0.0` (3 OS) | `cargo test/clippy` (Win, `ubuntu-100-95`, `mbair`), `--version` | Win `2.0.0 (a73c91a4)`, Linux/macOS `2.0.0 (dev)`; `76/76` pass, `0` warn | PASS |
| Q2 | RTK an toàn & nhanh | `cargo test` + live `pre-tool-use` bench (`py -3 -c`, `git diff`) | `$env:`/`2>&1` nguyên vẹn; median `11.12 ms` & `10.25 ms` (`<= 15 ms`) | PASS |
| Q3 | Runtime hooks parity + `QC1.1` | `pytest tests/test_rust_dispatch_parity.py` + `cargo test` | `5/5` parity PASS; `mcp-policy.json` khóa per-segment, bỏ workspace approve | PASS |
| Q4 | Plain Chat Turn Approval UX | `pytest tests/test_doc_lint_approval_ux.py tests/test_doc_lint.py` | `0` `AskUserQuestion` tại cổng duyệt, `0` broken link, `doc_lint` PASS | PASS |
| Q5 | Auto-Skill Detection & Activation | `pytest tests/test_skill_auto_detect.py` + `skill_inventory.py --json` | `36` skills (`>= 36`), Top-3 trúng `debug-optimize-lcp`, `memory-leak-debugging`, `tdq-deep` | PASS |
| Q6 | Prompt, Ref & Token Budget | `pytest tests/test_agy_v2_budget.py` + `token_budget.py --kiem` | `AGENTS.md` 2382 B, 4 refs `<= 2625` tok, cả 2 `--kiem` exit `0` | PASS |
| Q7 | Canonical Scripts & 0-Drift | `pytest tests/test_plugin_scripts_parity.py` + `sync_plugin_scripts.py --check` | `0` drift, `hooks/scripts/` & `skills/tdq-conventions/` đã xóa, `0 .pyc` | PASS |
| Q8 | Installer, Launcher & Caveman ESM | `pytest tests/test_install_caveman.py tests/test_agy_launcher_v2.py` | `install.py --skip-rtk --skip-caveman` cài `90` file, bảo toàn Caveman | PASS |
| Q9 | Hiệu năng CLI & Tooling | Warm bench 5 lần (`TDQ_LOG=0`) | `tdq_timing status` `118.12 ms` (`<= 150`), `tdq_state next` `115.15 ms` (`<= 210`), `sim` `4.81–4.824 s` | PASS |
| Q10 | Archify Manifest & Setup Probe | `tdq_archify.py sync-master` + `status --project .` | `status=current`, `reasons=[]`, `nodes=20`, `slices=15`, `0` missing file | PASS |
| Q11 | Full Suite, CI Parity & 3-OS | `pytest -n auto --dist=loadgroup`, `test_ci_matrix.py`, `agy plugin validate --strict`, 3-OS sim | `2773 passed, 6 skipped, 595 subtests` (`2779` thu thập); `VAL1=0 VAL2=0`; `nuc 1.079s`, `mbair 5.104s` | PASS |
| Q12 | QC Độc lập mức `ultra` & Log | `tdq-qc-tester` + Red-Team `tdq-reviewer` Vòng 2 + `test_tdq_log_v2.py` | `tdq-qc-tester`: `PASS`; `tdq-reviewer` Vòng 2: `PASS` (`0` P0/P1); `test_tdq_log_v2`: `30/30` PASS | PASS |

## Kiểm tra cố định `QC-F1..F4`

- **QC-F1 (Suite & Strict Validate):** `cargo test` (`76/76`), `cargo clippy --all-targets -- -D warnings` (`0` warn), `py -3 -B -X utf8 -m pytest -n auto --dist=loadgroup --tb=short -q` (`2773 passed, 6 skipped, 595 subtests passed` trên `2779` test), `agy plugin validate --strict` PASS trên cả repo & bản cài local, `REPO_PYC=0 LOCAL_PYC=0`.
- **QC-F2 (Hồi quy vùng chạm):** Mọi module trong `hooks/rust/tdq-dispatch/`, `plugins/tdq-workflow-agy/{scripts,rules,skills,agents}/`, `scripts/`, `install.py`, `.github/workflows/` đều có bài test đích tương ứng xanh sau lần sửa cuối (`QC1.1`).
- **QC-F3 (Ràng buộc kiến trúc Spec §5):** Không giữ popup ở cổng duyệt, giữ `tdq_state.py` là nguồn ghi state duy nhất, giữ `plugins/tdq-workflow-agy/scripts/` là SSOT (0-drift tới `scripts/`), không thêm `pip install` vào CI (`test_ci_matrix.py` PASS), không có AI branch prefix hay `Co-Authored-By:`, bảo toàn 3 SHA-256 baseline của người dùng.
- **QC-F4 (Clean Code & `TDQ_LOG=0`):** `tests/test_tdq_log_v2.py` (`30/30` PASS) bao phủ Rust `tdq-dispatch`, `mcp_policy.py`, `skill_inventory.py`, `sync_plugin_scripts.py`, `tdq_timing.py`, và `tdq_mcp_launcher.mjs` (bao gồm chế độ 1-process Caveman proxy).

## Bằng chứng

### Vòng 1 & Bản vá `QC1.1` (Red-Team `tdq-reviewer` + `tdq-qc-tester`)
- `tdq-qc-tester` kiểm toán độc lập toàn bộ `Q1`–`Q12` đạt `VERDICT: PASS`, đồng thời ghi nhận P2 khi gọi `tdq-dispatch PreToolUse` không truyền `--shell-guard` rơi vào nhánh legacy probe `hooks/scripts/dispatch.py` (`cold-err`).
- `tdq-reviewer` (chỉ đọc) thực hiện Red-Team Vòng 1 trên diff từ `dev`, phát hiện 3 lỗi P1 và 1 nhóm P2 (`pre_tool_use.rs`, `command_parser.rs`, `session_start.rs`, `main.rs`, `tdq_rust_cli.py`, `hooks-and-gates.json`).
- **Bản vá `QC1.1` đã thực thi và kiểm chứng:**
  1. `command_parser.rs` & `pre_tool_use.rs` (`is_state_or_runtime_text`, `mutates_protected_tdq_via_shell`): bổ sung `mcp-policy.json` vào danh sách bảo vệ; tách kiểm tra theo từng `ParsedCommand.segments` qua `is_safe_tdq_cli_segment` chặn `py -3 -c` và lệnh ghép `py -3 scripts/tdq_state.py next && rm -f docs/tdq/mcp-policy.json`.
  2. `pre_tool_use.rs` (`ProjectMcpPolicy`, `handle_mcp_guard_v2`): loại bỏ `approved_tools` / `is_tool_approved` ở cấp project untrusted (`docs/tdq/mcp-policy.json` chỉ được `denied_*`), chỉ tin baseline + `~/.tdq/mcp-policy.json`.
  3. `session_start.rs` (`resolve_plugin_root`, `filter_gon_law_body`), `main.rs`, `lib.rs`, `stop_streak.rs`: đổi path kiểm tra sang `skills/tdq-deep/references/soul.md`; gỡ toàn bộ `resolve_dispatch_script*`/`execute_python_fallback` trỏ vào `hooks/scripts/dispatch.py` đã xóa (`DelegatePython` trả JSON `{}` sạch qua nhánh `v2-noop`).
  4. Tách `handle_edit_guard_v2`, `handle_shell_guard_v2`, `handle_mcp_guard_v2` thành các hàm con; đảo ưu tiên `plugins/tdq-workflow-agy/bin/` trước `bin/` trong `tdq_rust_cli.py` (đã đồng bộ sang `scripts/` + test); đổi nhãn `hooks-and-gates.json:51` thành `stop_streak.rs`.
  5. Rebuild & re-verify 3 OS (`Windows 76/76`, `ubuntu-100-95` -> `nuc 1.079s`, `mbair 5.104s`), reinstall local (`SHA-256` 3 file nền khớp `DF2ADF57...`, `BB3C4BA4...`, `4CD55017...`), chạy lại full `pytest` (`2773 passed, 6 skipped`), gửi kiểm toán Vòng 2 -> `tdq-reviewer` trả `VERDICT: PASS` (`0` lỗi P0/P1 mở).

## Lệch spec chờ duyệt

không có

## Kết luận

PASS toàn bộ (`Q1`–`Q12` & `QC-F1..F4` PASS mức `ultra`, 0 lỗi P0/P1 còn mở).
