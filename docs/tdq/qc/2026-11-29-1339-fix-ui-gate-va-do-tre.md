# QC — Kiểm định phát hành `0.111.0`: Cầu nối UI `ask_question`, tối ưu độ trễ và đóng gói đa nền tảng

- Request: `2026-11-29-1339-fix-ui-gate-va-do-tre` (`work_kind=build`, `lane=full`, `muc_qc=full`, phiên bản `0.111.0`)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
- Spec: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-1339-fix-ui-gate-va-do-tre.md)
- Plan: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/plan/2026-11-29-1339-fix-ui-gate-va-do-tre.md)
- Báo cáo hoàn tất: [2026-11-29-1339-fix-ui-gate-va-do-tre.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-1339-fix-ui-gate-va-do-tre.md)
- Nhánh: `feat/fix-ui-gate-va-do-tre` (từ `dev@3d8ea387`, hiện tại `8366e693`, `23` commit)

> **Tóm tắt dễ hiểu:** Đợt kiểm định độc lập xác nhận các nâng cấp UI `ask_question`, vá lỗi dây chuyền worktree, tối ưu tốc độ và đóng gói đa nền tảng bản 0.111.0 hoạt động ổn định. Kiểm định bảo mật đạt PASS với không lỗi nghiêm trọng hay cao, còn bộ kiểm thử toàn repo năm nghìn hai trăm mười hai ca vượt qua toàn bộ. Mục phát hành git từ xa giữ trạng thái chờ xác nhận cuối cùng ở bước kế tiếp.

---

## 1. Dev Behavior QC Card

| Kiểm tra | Tiêu chí | Kết quả đo thực tế | Trạng thái |
|---|---|---|---|
| Phạm vi & Kiến trúc sạch | `dev..HEAD` chỉ sửa vùng đã duyệt; `0` hàm mới quá `50` dòng (`over_50` mới = `0`) | `165` tệp thay đổi (gồm làm mới Graphify, Master Map và bản dựng `plugins/tdq-workflow-agy/`); `0` hàm mới dài hơn `50` dòng (5 hàm nền cũ có sẵn dài hơn `50`: `_common.normalize_payload` `64`, `edit_gate.main` `244`, `prompt_context.main` `152`, `search_observe.main` `91`, `agy_hooks._patch_prompt_context` `307`) | PASS |
| Chuẩn Log (`TDQ_LOG=0/1`) | Tắt sạch `0` byte khi `TDQ_LOG=0`; xuất log có timestamp ISO-8601 khi `TDQ_LOG=1` | Thử trực tiếp `~/.gemini/config/plugins/tdq-workflow-agy/bin/tdq-dispatch.exe`: `--event SessionStart` với `TDQ_LOG=0` trả `0` byte `stderr`; `TDQ_LOG=1` trả `362` byte (`[2026-11-29T10:08:31Z] ...`) và `--event PreToolUse` xuất log UTC ISO | PASS |
| Bộ kiểm thử thật & Chống flake | `cargo test --locked` + `smoke-e2e` + `tron-bo` dùng `--dist=loadgroup` | `cargo test --locked`: `62 passed`; `smoke-e2e --changed --workers auto`: `432 passed, 239 subtests passed` (`167.62s`); `tron-bo --workers auto --fresh --reuse off` (lần `2` sau `c43a397b`): `5,212 passed, 12 skipped, 3,161 subtests passed` trong `494.01s` (`details_complete=True`, `--dist=loadgroup`, `sha256: 5f67f430`) | PASS |
| Tính nhất quán 3 OS & AGY | `9/9` nguồn mang `0.111.0`; SHA-256 khớp `3` chiều; `agy plugin validate` `0` findings | `9/9` nguồn ở `0.111.0`; SHA-256 `bin/` = `plugins/tdq-workflow-agy/bin/` = `~/.gemini/config/plugins/tdq-workflow-agy/bin/` (`exe=a111a049`, `linux=c29ac70c`, `arm64=14e2073a`); `tools/run_full_verification.py`: `pytest=28/28`, `agy=0`, `staged=0`, `linters=6/6`, `upstream_code_clean=true` | PASS |
| Đánh giá Bảo mật độc lập (`tdq-security-reviewer`) | Kiểm tra 4 guard UI, `512 KB` tail seek, chống replay, `git push`, worktree & secrets | **VERDICT: PASS** (`Critical:0, High:0, Medium:0, Low:0, Info:2`); `0` `Co-Authored-By:`; `0` rò rỉ đường dẫn `Users/admin` hay secret trong `plugins/tdq-workflow-agy/`; ghi nhận 2 kiến nghị `Info` | PASS |
| Meta-Gate & Chính sách `i18n` | `doc_lint=0`, `token_budget=0`, `git_co_author=0`, `0` dòng tiếng Việt mới không đánh dấu | `tdq_meta_gate --files ... --check-cli`: **PASS**; `tdq_meta_gate --all --check-cli`: `3/4` kiểm tra xanh (`doc_lint=0`, `token_budget=0`, `git_co_author=0`) và `i18n_check=1,025` dòng nền cũ bất biến từ `dev` (`0` dòng mới phát sinh ngoài đặc lệ) | PASS (với nền cũ công khai) |

---

## 2. Kết quả từ hai Agent kiểm định độc lập

### 2.1. `tdq-security-reviewer` (`Model: pro`)
- **Kết luận:** `PASS · Critical:0 High:0 Medium:0 Low:0 Info:2 · status: CLEAN`.
- **Xác minh 3 trụ cột:**
  1. *Cầu nối UI `transcriptPath`:* Bảo toàn 4 chốt `mcp_wrapper`, `subagent`, `turn_closed`, `declared/Other/negation/cross-gate`; seek giới hạn đuôi `512 KB` trên `transcript_full.jsonl` hoặc `transcriptPath`, đối chiếu `step_index` + `GENERIC` + `status=DONE` + `PLANNER_RESPONSE.tool_calls` + `^A(\d+):`; chống replay (`1,800s` + xóa ticket khi xong/hủy/lỗi/đóng lượt/`USER_INPUT` mới); `transcript_allowed` ở [test_compliance_protocol.py](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/tests/test_compliance_protocol.py#L282-L304) chỉ giới hạn `_common.py` và `prompt_context.py`.
  2. *Khóa `git push` & Đường dẫn:* Vẫn bắt `[TDQ:GIT]` cùng lượt và cấm tuyệt đối `--force`, `-f`, `--force-with-lease`, `+refspec`, `Co-Authored-By:`; chuẩn hóa loại bỏ `..` và symlink; `strip_xdist_group` giữ nguyên hậu tố tham số `[param@x]`.
  3. *Vệ sinh & Ghi nhận `Info` (`2` điểm):* `0` secret hoặc `Users/admin` trong gói AGY; `0` trailer AI; lưu ý tương lai ở mức `Info`: (`1`) `is_ui_ticket_expired` trả `false` nếu `captured_at` rỗng/hỏng, (`2`) `_strip_worktree_rel_prefix` ánh xạ `.tdq-worktrees/<slug>/<task>/docs/*` không qua đối chiếu sổ `worktrees.json` (mã nguồn và `state.json` vẫn bị khóa bình thường).

### 2.2. `tdq-qc-tester` (`Model: inherit`)
- **Phạm vi:** Kiểm chứng độc lập toàn bộ `Q1`–`Q9`, chạy `tools/run_full_verification.py`, đối chiếu `9/9` nguồn phiên bản, SHA-256 `3` chiều, AST `>50`, `doc_lint.py`, `tdq_archify.py status`, và delta `i18n_check`.
- **Chi tiết `run_full_verification.py`:** `build.status=OK`, `pytest=28/28 passed (33.98s)`, `agy_validate findings=0`, `staged_validate findings=0`, `linters=6/6 rc=0`, `upstream_code_clean=True` (`upstream_clean=False` do repo gốc `ForAgentCode/TDQ-Workflow` đã có file `docs/` bẩn từ trước không thuộc phạm vi; `agent_lsp_mcp.tools_count=0` vì `plugins/tdq-workflow-agy/mcp_config.json` gọi qua `"command": "node"` thay vì đường dẫn trực tiếp trên máy cá nhân).
- **Xử lý ghi chú `Low` ở `Q9`:** `tdq-qc-tester` báo `FAIL: Q9` thuần túy do `tdq_meta_gate --all --check-cli` trả `3/4` khi `i18n_check` đếm `1,025` dòng tiếng Việt cũ sẵn có từ `dev` (`dev == HEAD`, `0` dòng mới). Áp dụng đúng quyết định đã duyệt của Planning Model: không sửa hàng loạt tệp cũ ngoài phạm vi, chạy `tdq_meta_gate --repo . --files ... --check-cli` đạt `PASS`, công khai nền `1,025` dòng cũ tại đây và trong `## Giới hạn` của báo cáo.

---

## 3. Đối chiếu Definition of Done (`Q1`–`Q10`)

| # | Hạng mục DoD (Spec §6) | Bằng chứng kiểm chứng trực tiếp | Trạng thái |
|---|---|---|---|
| `Q1` | Cầu nối UI 5 cổng (`spec`, `plan`, `quick`, `mode`, `git push`) + `step_index` + Lazy-Resolve | `test_rust_dispatch_parity.py` + `test_prompt_context.py`: `114 passed` (`128` subtests); log `empty_qa`/`pending_deferred` hoạt động | PASS |
| `Q2` | Giữ đủ 4 anti-spoofing guards & cấm `--force`/`-f`/`Co-Authored-By:`; vá `cid` + worktree `docs/` | `cargo test --locked`: `62 passed in 0.49s` (`tdq-dispatch`); `0` chặn nhầm `check_p1_zero_downgrade_guard` | PASS |
| `Q3` | Kênh hỏi `100%` UI-first trên IDE + giữ fallback CLI thuần chữ | `test_luat_gate_chat.py` + `test_gate_guidance.py`: `20 passed`; mọi skill gate dùng `AskUserQuestion` / `ask_question` | PASS |
| `Q4` | Tối ưu `ccr_hash.rs` (`filter_entry`) & `archify_artifacts.py` (`--paths-file`) | `test_archify_artifacts.py` + `test_tdq_archify.py`: `102 passed, 3 skipped`; `archify_rust_cli_hash` `3,006.05 → 247.08 ms`, `archify_verify_report` `833.01 → 532.06 ms` | PASS |
| `Q5` | Chọn lọc RTK, tối ưu `SessionStart` fast-path, gỡ bọc `lsp` khỏi Caveman | `test_caveman_setup.py` + `test_caveman_agy_launcher.py`: `19 passed`; `hook_rust_pretool_bash_rtk` `72.46 → 22.37 ms`; `~/.gemini/.../mcp_config.json` để `lsp` gọi trực tiếp `agent-lsp.exe`; `PreToolUse` hot median `7.85 ms` | PASS |
| `Q6` | Parser Antigravity cho `tdq_transcript.py` & `tdq_timing.py` | `test_transcript.py` + `test_timing.py`: `204 passed`; `tdq_timing.py show` xuất `tool_call_seconds` & `observed_union_seconds` thật (`1h 17min` / `3h 40min` wall ở request này) | PASS |
| `Q7` | `--dist=loadgroup`, `strip_xdist_group`, ổn định `T4`, gọn `graphify-out` | `test_tdq_runner_integration.py` + `test_tdq_test_manifest.py` + `test_tdq_test_result.py` + `test_tdq_simulate_verify.py`: xanh hoàn toàn; `graphify-out/graph.json` giảm `14.98 MB → 8.65 MB` (`7,026` node); `tron-bo` `5,212 passed, 12 skipped` | PASS |
| `Q8` | Phiên bản `0.111.0`, build/test `3` OS thật, SHA-256 `3` chiều & cài cục bộ `~/.gemini/` | `9/9` nguồn ở `0.111.0`; `tdq-dispatch.exe`, `-linux-x86_64`, `-darwin-arm64` khớp SHA-256 `3` chiều; `test_agy_plugin_validate` + `test_tdq_rust_cli` + `test_docs_consistency`: `43 passed`; `darwin-x64` bàn giao CI | PASS |
| `Q9` | Tài liệu release, `CHANGELOG <= 500`, Master Map `current`, QC/Report/Archify HTML & Meta-Gate | `CHANGELOG.md` `450` dòng; `tdq_archify.py status` & Report HTML `current`; `doc_lint` `0` lỗi; `tdq_meta_gate --files ... --check-cli` PASS (`--all`: `0` lỗi `doc_lint`/`token_budget`/`co_author`, `1,025` nền cũ `i18n` không tăng) | PASS |
| `Q10` | Merge `dev`, xuất `main` & `release/antigravity`, tag `v0.111.0`, `[TDQ:GIT]`, push & Release GitHub | Đang chờ thực hiện tại `T4.2` ngay sau khi commit hồ sơ `T4.1` | PENDING (`T4.2`) |

---

## 4. Kết luận QC (`T4.1`)

**PASS (cho toàn bộ phạm vi mã nguồn, kiểm thử, đóng gói `0.111.0` và `Q1`–`Q9`)** — sẵn sàng chuyển sang `T4.2` để gộp `dev`, xuất nhánh phát hành `main` và `release/antigravity`, gắn nhãn `v0.111.0`, xin duyệt `[TDQ:GIT]` qua `ask_question` trước khi đẩy lên `origin` và tạo GitHub Release.
