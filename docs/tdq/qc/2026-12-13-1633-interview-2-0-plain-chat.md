# QC REPORT — Plain-Chat Interview 2.0 (v2.6.0)

- **Request:** `2026-12-13-1633-interview-2-0-plain-chat`
- **Spec:** `docs/tdq/spec/2026-12-13-1633-interview-2-0-plain-chat.md`
- **Plan:** `docs/tdq/plan/2026-12-13-1633-interview-2-0-plain-chat.md`
- **Mức QC & Hồ sơ:** `muc_qc=ultra` · `QC-CODE` · Kiểm định độc lập (`tdq-qc-tester`)
- **Ngày kiểm:** 2026-12-13 · **Môi trường:** macOS `darwin-arm64` (`tdq-dispatch 2.6.0 (0672b3fd)`)
- **Lịch sử vòng QC:**
  - **Vòng 1:** `VERDICT: FAIL` (phát hiện 2 HIGH, 1 MEDIUM, 1 LOW -> mở và hoàn tất task sửa lỗi `QC1.1` cùng 7 điểm tăng cường Red-Team từ `tdq-reviewer`)
  - **Vòng 2 (Sau `QC1.1`):** **`VERDICT: PASS`** (`0` Critical, `0` High, `0` Medium, `0` Low tồn đọng; toàn bộ `Q1`–`Q6` & `QC-F1..F5` đạt chuẩn với bằng chứng chạy tươi)

---

## 1. Bảng tổng hợp Definition of Done — Vòng 2 (`Q1`–`Q6`)

| DoD | Hạng mục | Lệnh kiểm độc lập (chạy tươi sau `QC1.1`) | Trích xuất thực tế | Kết quả |
|---|---|---|---|---|
| **Q1** | Rust Hook Hard-Deny `ask_question`, `Stop` Counter, `gate_guidance` & Clippy | `cargo clippy --locked --all-targets -- -D warnings` · `cargo test --locked` · live probes `~/.gemini/.../bin/tdq-dispatch` | `clippy: No issues found`; `cargo test: 199 passed (3 suites, 4.94s)`; live `ask_question` -> `deny` (`0.27ms`, `0` file runtime), `TDQ_DISABLE_ASK_QUESTION_UI=0` -> `allow`; `[TDQ:APPROVE]` & `[TDQ:GIT]` -> `0` `ask_question` (thuần Plain Chat); `SessionStart` quick -> `channel:plain-chat`; `Stop --deep-only` -> `analyze_chat_turns=1`, `PreToolUse` xả `analyze_chat_wait_sec=1.0` | **PASS** |
| **Q2** | Ngân sách Always-On & Hooks O(1) | `pytest tests/test_agy_v2_budget.py -q` · `wc -c plugins/.../AGENTS.md` · kiểm `hooks.json` | `PASS` (trong 24-suite `448 passed`); `AGENTS.md = 2,452 B` (`<= 2,500 B`); `hooks.json`: `3` events (`SessionStart`, `PreToolUse`, `Stop`), `5` entries, `PostToolUse=False` | **PASS** |
| **Q3** | Trần dòng Skill & Luật `R17` Plain-Chat Everywhere | `wc -l skills/tdq-deep/SKILL.md` · `pytest tests/test_doc_lint_approval_ux.py` · `tdq lint` 302 files | `tdq-deep/SKILL.md = 54` dòng (`<= 100`, giữ đủ `set phase=analyze` fallback); `doc_lint` 302 files (269 briefs + spec + skills/rules + `kien-truc.md` + `CHANGELOG.md`) -> `0 violation(s) total, exit 0`; `i18n_check.py`: `0 Vietnamese line(s) in 10 file(s)` | **PASS** |
| **Q4** | Luật Brief `R21`, `R19` Cross-Check, Cổng State, Memory Guard & Red-Team Hardening | `pytest` R21/state/memory/timing/domains + `tdq lint` + 5 probe đối kháng Rust/Python | Toàn bộ suite xanh (`448 passed, 109 subtests`); `doc_lint` `269` Briefs + Spec -> `0` lỗi; 100% parity Rust/Python trên chặn `allow R21` bypass, chặn fenced/meta Q&A, chặn old-Brief replay, chặn boolean `analyze_chat_turns: true`, và lan truyền `active_persona` vào `domain-probes.json` | **PASS** |
| **Q5** | Parity, Meta-Gate, `i18n`, `TDQ_LOG=0/1`, 6 bề mặt, `token-budget.json` & User-Level Sync | `tdq --version` · `shasum` 4 bản `token-budget.json` · `sync_plugin_scripts --check` · `diff -rq` · `TDQ_LOG=0/1` · `tdq_meta_gate --files` · `find *.pyc` | `tdq-dispatch 2.6.0 (0672b3fd)`; 4 bản `token-budget.json` khớp SHA-256 (`17b6cd3a...`); `0 drift` 6 bề mặt & `~/.gemini/...`; `TDQ_LOG=0` = `0 B` stderr, `TDQ_LOG=1` = ISO-8601; `tdq_meta_gate --files`: `PASS (4/4)`; `REPO_PYC=0`, `PLUGIN_PYC=0`, `USER_PYC=0` | **PASS** |
| **Q6** | 24 Suite Regression/Red-Team/Parity, Plan 1-1 Trace & Master Registry | `PYTHONDONTWRITEBYTECODE=1 uv run --with pytest pytest <24 suites> -q` · `tdq plan --check-all` · `tdq archify status --json` | **`448 passed, 109 subtests passed in 54.26s`** (`0` fail, bao gồm `test_core_behavior_recovery`, `test_build_patches_v25`, `test_gate_guidance`, `test_next`, toàn bộ parity & Red-Team); `plan --check-all`: `tasks=11 errors=0`; `archify status`: `status=current`, `124/124`, `gaps=0`, `spine_errors=0` | **PASS** |

---

## 2. Xác minh đóng toàn bộ lỗi Vòng 1 & 7 điểm Red-Team (`QC1.1`)

### 2.1. Bốn lỗi từ Vòng 1 — Đã xác minh ĐÓNG 100%
1. **Defect #1 (`HIGH`) — Lệch `token-budget.json`:** Đã kiểm SHA-256 trên cả 4 tệp (`docs/tdq/token-budget.json`, `scripts/defaults/token-budget.json`, `plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`, `~/.gemini/config/plugins/tdq-workflow-agy/scripts/defaults/token-budget.json`) — tất cả khớp tuyệt đối `17b6cd3a666c156175b0fbdd268370d97f6a37559e39e1337833548cf8c29229`. Cả `tests/test_core_behavior_recovery.py::test_four_new_refs_lf_mirror_and_token_budget_locked` và `tests/test_build_patches_v25.py::test_build_real_worktree_end_to_end` đều **PASS**.
2. **Defect #2 (`HIGH`) — Mâu thuẫn `gate_guidance` nhúng trong binary Rust:** Probe sống trên binary `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch` (v2.6.0):
   - `[TDQ:APPROVE]` trả: `"Trình bày tóm tắt cùng đường dẫn tài liệu trong chat rồi dừng chờ người dùng duyệt, sau đó chạy tdq_state.py approve."` -> `APR_HAS_ASK_Q=0`.
   - `[TDQ:GIT]` trả: `{"decision":"force_ask","reason":"[TDQ:GIT] Confirm protected git operation (git push / reset --hard / clean -f)."}` -> `GIT_HAS_ASK_Q=0`.
   - `tests/test_gate_guidance.py` **PASS 100%**.
3. **Defect #3 (`MEDIUM`) — 3 bài test hồi quy v2.6.0:**
   - `tests/test_core_behavior_recovery.py` **PASS** (xác nhận mặc định hard-deny `ask_question` trước, sau đó mới kiểm override `docs/tdq/config.json`, và `tdq-deep/SKILL.md` giữ `54` dòng có đủ `set phase=analyze` fallback).
   - `tests/test_next.py` **PASS** (từ `scope` đã có trong `PHASE_TABLE["analyze"]` ở cả Python & Rust).
4. **Defect #4 (`LOW`) — 14 tệp `.pyc` sót:** Kiểm cuối cùng sau toàn bộ lượt chạy test: `REPO_PYC=0`, `PLUGIN_PYC=0`, `USER_PYC=0`.

### 2.2. Bảy điểm tăng cường Red-Team (`tdq-reviewer`) — Probe độc lập Rust & Python
1. **Chặn `<!-- doc-lint: allow R21 -->` ở cổng state & memory:** `RT3_4[RUST]: allow_r21_refused=1`, `RT3_4[PY]: allow_r21_refused=1`, `RT3_memory_allow_r21_harvested: 0`.
2. **Chặn Q&A giả trong code fence & Q&A thuần meta `workflow`/`prd`/`spec`:** `RT1_fenced_qa_blocked: 1/1 ([R21])`, `RT2_meta_workflow_blocked: 1/1 ([R21])`.
3. **Chặn tấn công replay Brief cũ (`brief_file` trỏ sang slug khác khi `slug >= R21_MOC`):** `old_brief_replay_refused=1` trên cả Rust & Python.
4. **Chặn giá trị boolean `analyze_chat_turns: true`:** `RUST_BOOL_TURNS_REFUSED: 1` và `test_r21_red_team_*` (Python) **PASS**.
5. **Lan truyền `active_persona` vào `domain-probes.json` & ghi nguyên tử:** `RT5_domains[RUST]` & `RT5_domains[PY]` đều xuất `domain=security persona=security n_probes=3` (và custom persona `custom:appsec-lead` PASS trong suite).
6. **`SessionStart` trên `quick_analyze`:** Live probe xuất `channel:plain-chat` (`SS_HAS_PLAIN_CHAT=1`).
7. **Clean Code `<= 50` LOC/hàm:** Quét AST toàn bộ hàm bị sửa/thêm trong 7 file Python (`CLEAN_CODE_PY_OVER_50: []`) và quét toàn bộ hàm non-test trong 9 file Rust (`CLEAN_CODE_RS_OVER_50: []`) -> **`0` hàm vượt 50 LOC**.

---

## 3. Ghi nhận trung thực phạm vi & giới hạn nền

- **Nhị phân đa nền tảng:** macOS `darwin-arm64` và Windows `x86_64` (`tdq-dispatch.exe`) đã biên dịch và cập nhật lên `2.6.0 (0672b3fd)`; macOS đã cài & ký ad-hoc đồng bộ đầy đủ tại `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch` và `~/.local/bin/tdq`. **Giới hạn OS:** Linux `x86_64` (`tdq-dispatch-linux-x86_64`) không có toolchain cross-compile trên máy macOS hiện tại (đã ghi rõ ngoài phạm vi tại Spec §1 & §5).
- **Anti-Shortcut Audit (`QC-F1..F5`):** Đã rà trực tiếp diff của `tests/test_doc_lint_r21_interview.py`, `tests/test_core_behavior_recovery.py`, và `tests/test_gate_guidance.py` — `0` test giả (`assert True`), `0` mock che lõi logic, kiểm chứng hành vi thực trên binary thật và Python fallback.
- **Các test nền ngoài phạm vi (đã ghi nhận từ Vòng 1):** Không chạy `tests/test_install_caveman.py` (ghi `~/.local/bin/tdq`) hay các nhóm test cần `pytest-xdist` / `tree-sitter-*` / Windows-only mocks (`os.startfile`, `icacls`) trong env `uv` tạm; toàn bộ **24 suite mục tiêu & hồi quy liên quan đạt `448/448` PASS (`0` fail)** và **`199/199` Rust tests PASS (`0` clippy warning)**.

---

## 4. Phán quyết cuối cùng

**`VERDICT: PASS`** — Đạt đầy đủ `Q1`–`Q6`, `QC-F1..F5`, đóng 100% 4 lỗi Vòng 1 và 7 điểm Red-Team với 0 lỗi tồn đọng, đủ điều kiện chuyển sang pha `report`.
