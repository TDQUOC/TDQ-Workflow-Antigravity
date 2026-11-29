# T1.1 — Kiểm toán định lượng Overhead, Độ trễ Hook và Bloat Đa-Host (`TDQ-Workflow-Antigravity`)

- **Shard ID:** `T1.1` (`axis=overhead-multihost`) · **Request:** `2026-11-29-1945-tai-thiet-ke-agy-nhanh` (`work_kind=investigate`)
- **Sổ bằng chứng:** `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t1-1-overhead-multihost.ev.jsonl` (`18` dòng `EV-O01..EV-O18`, 100% `Verified` trên đĩa)

> **Tóm tắt định lượng:** So với Antigravity thuần (`0` lệnh/hook/tài liệu TDQ), quy trình TDQ hiện hành áp thuế **18 lệnh CLI + 5 tệp doc + ~103 lượt hook** cho một bugfix `quick`, và **39–55 lệnh CLI + 8 tệp doc + 250–450 lượt hook** cho một tính năng `full`. Trên Windows AGY, chuỗi hook `node scripts/tdq_hook_launcher.mjs` → `tdq-dispatch.exe` → `dispatch.py` gây phụ trội **+53–60 ms/hook** khi chưa cài trực tiếp, trong khi `SessionStart` (`234–416 ms`), `PreInvocation` đầu lượt (`197 ms`), `Stop` lượt active (luôn fallback Python) và `tdq_timing.py show` (`2,029 ms`) tích lũy hàng giây mỗi phiên. Kiểm kê toàn bộ **527 tệp (21,868,810 B)** thuộc 10 vùng mục tiêu cho thấy **209 tệp (7,069,224 B = 32.3%)** có thể xóa 100% (52 tệp mã nguồn đa-host/legacy/Paperclip/portable `607,587 B` + 157 tệp `__pycache__/*.pyc` `6,461,637 B`), **196 tệp (3,320,222 B)** là hành chính/nghi lễ nên gộp hoặc chuyển opt-in, và chỉ **122 tệp (11,479,364 B, trong đó `8,614,056 B` là 3 binary Rust)** thuộc trục giá trị cốt lõi AGY — và con số mã nguồn cốt lõi giảm tiếp một nửa (`~1.4 MB`) nếu xóa hẳn kiến trúc gương 2 cây (`root` vs `plugins/tdq-workflow-agy/` + `tools/patches/` `296 KB` + `bin/` nhân đôi `8.61 MB`).

---

## 1. Thuế Quy Trình (Procedural Tax) trên 3 Kịch Bản Thực Tế

Đối chiếu trực tiếp các bước bắt buộc trong `plugins/tdq-workflow-agy/skills/` và `plugins/tdq-workflow-agy/hooks.json` so với **Antigravity thuần = 0**.

| Chỉ số thuế bắt buộc | Raw AGY | Kịch bản A: Hỏi đáp / Check 1 dòng (Tier `nhỏ`) | Kịch bản B: Bugfix 2–3 file (`quick`, 2 task, `muc_qc=full`) | Kịch bản C: Feature lớn (`full`, 6 task, `muc_qc=full`) |
|---|---:|---:|---:|---:|
| **Lệnh CLI TDQ bắt buộc** | `0` | `0` (đọc thuần) · `1` (`tdq_finish.py --log` nếu sửa 1 dòng) | **`18`** (+ `5` lệnh git branch/merge) | **`39`** (`main`) · **`55`** (`subagent`, gồm `22` lệnh `tdq_team.py`) |
| **Tệp tài liệu TDQ tạo/cập nhật** | `0` | `0` (đọc `2` skill `tdq-intake` + `tdq-conventions`) | **`5`** (`brief`, `plan`, `workinglog`, `report.md`, `report.html`+manifest) | **`8+`** (`brief`, `spec`+HTML BA, `plan`, `qc`, `workinglog`, `report.md`, `report.html`+manifest, `worktrees.json`) |
| **Cổng dừng chờ User (Stops)** | `0` | `0` | **`3`** (lane+loại, duyệt mini-plan+`muc_qc`, duyệt commit) | **`5–6`** (lane+loại, phỏng vấn+`muc_qc`, duyệt spec, duyệt plan, chọn `mode`, duyệt commit) |
| **Lượt chạy Hook AGY (ước lượng thực tế)** | `0` | **`8`** (1 SessionStart, 2 PreInv, 2 PreTool, 1 PostTool, 1 PostInv, 1 Stop) | **`~103`** (4 lượt, ~30 tool calls) | **`250–450+`** (6–8 lượt + subagents, 80–150 tool calls) |
| **Độ trễ Hook tích lũy (Direct Rust / Node Launcher)** | `0 ms` | **`~0.52s` / `~0.70s`** | **`~3.0s` / `~8.5s`** | **`~9–12s` / `~25–33s`** |
| **Độ trễ Bookkeeping CLI đo thực tế** | `0 ms` | `0–144 ms` | **`~4.0–5.0s`** (`tdq_timing` 2.03s, `archify` 0.8s+, `graphify` 0.92s, `tdq_finish` 0.14s) | **`~10–15s`** (chưa tính `tron-bo` pytest `494s` trên repo này) |

### Chi tiết nguồn thuế từng kịch bản (`Verified`)

1. **Kịch bản A — Hỏi đáp nhanh / Kiểm tra 1 dòng (`plugins/tdq-workflow-agy/skills/tdq-intake/SKILL.md:3,13,17-29`):**
   - `rules/AGENTS.md:6` và `tdq-intake/SKILL.md:3` buộc mọi yêu cầu mới đi qua `tdq-intake` (tải `tdq-intake/SKILL.md` `11.8 KB` + `tdq-conventions/SKILL.md` `16.0 KB`).
   - Dù Tier `nhỏ` miễn `init`/`plan`, mọi chỉnh sửa dù 1 hằng số vẫn phải chạy `tdq_finish.py --log` (`tdq-intake/SKILL.md:28`), nếu không hook `Stop` chặn `[TDQ:LOG]` (`hooks/rust/tdq-dispatch/src/events/stop_streak.rs:197-207`).
   - Ngay cả khi chỉ đọc 2 công cụ (`read_file` + `grep_search`), AGY vẫn kích hoạt đủ `SessionStart` (`234 ms` cold / `416 ms` fallback) + `PreInvocation` đầu lượt (`197 ms`) + `PreToolUse` (x2) + `PostToolUse` (x1) + `PostInvocation` (x2) + `Stop` (x1) = **`8` lần gọi tiến trình hook**.

2. **Kịch bản B — Bugfix 2–3 file, `quick` lane (`plugins/tdq-workflow-agy/skills/tdq-intake/SKILL.md:43-96`, `quick-lane.md:44-114`, `report-template.md:20-100` `[EV-O09]` `[EV-O10]`):**
   - **Trước cổng 1 (`4` CLI + `1` doc):** Tạo `brief/<slug>.md`, chạy `tdq_setup.py` (`SKILL.md:53`), `tdq_lsp.py check` (`:55`), `tdq_domains.py route` (`:63`), `skill_router.py` (`:64`), rồi **STOP** hỏi lane+loại (`:67-81`).
   - **Mở nhánh & `quick_analyze` (`6` CLI + `2` doc):** `tdq_state.py init <slug> quick` (`:84`), `git status`/`git switch -c`/`tdq_state.py set loai_request=...` (`:90-96`), `set phase=analyze` (`quick-lane.md:50`), ghi `brief` + `set brief_file=...` (`:57`), viết `plan/<slug>.md` ≤40 dòng kèm `Chạm:` (`:60-66`), chạy `tdq_archify.py` preview BA nếu sửa code cũ (`:67`), rồi **STOP** hỏi `muc_qc` + duyệt quick (`:71-83`).
   - **Implement & QC (`4` CLI + `1` doc):** `set muc_qc=...` (`:85`), `approve quick --by ...` (`:86`), ghi `docs/workinglog/` trước khi sửa code (`:88`), chạy `tdq_test.py vung-cham` mỗi task (x2), tick `[~]`→`[x]` bắt buộc từng task (`:97-99`), ghi `## QC`, `set phase=report` (`:113`).
   - **Report & Đóng sổ (`4` CLI + `2` doc + `3` git):** `tdq_timing.py show` (`report-template.md:29`, **`2,029 ms`**), xuất + verify `docs/tdq/reports/<slug>.html` (`:31-34`, bị gate cứng ở `set phase=idle`), `tdq_finish.py` (`:38`), **STOP** hỏi commit (`:46-70`), merge nhánh + xóa nhánh + `set loai_request=null...` (`:93`) + `set phase=idle` (`:99`). Tổng: **`18` lệnh CLI TDQ**.

3. **Kịch bản C — Feature lớn, `full` lane (`tdq-intake/SKILL.md`, `tdq-spec/SKILL.md`, `tdq-plan/SKILL.md`, `tdq-build/SKILL.md`, `report-template.md` `[EV-O11]` `[EV-O12]`):**
   - **Intake + Analyze (`7` CLI):** 4 lệnh mở đầu + `init <slug> full` + `set loai_request/nhanh_*` + `set phase=analyze` → phỏng vấn + `set muc_qc` → `set phase=spec`.
   - **Spec (`7` CLI):** viết `spec/<slug>.md` (đủ `§2b` LSP, `§2c` Mermaid, `§3b` bảng năng lực R8, `§3c` giải thuật, `§3d` Mental Model), render+verify Archify BA HTML (`2` CLI), `doc_lint.py` R1–R16 (`tdq-spec/SKILL.md:46`), `set spec_file=...` (`:53`), **STOP**, `approve spec --by ...` (`:90`), `set phase=plan` (`:96`).
   - **Plan (`9` CLI):** `tdq_state.py modes --json` (`tdq-plan/SKILL.md:20`), `tdq_plan_scaffold.py --from-spec ... --emit-cards` (`:45`), `tdq_bench.py simulate --plan ... --he-so-agent 1.5` (`:32`), `tdq_plan_scaffold.py --verify-plan` & `--check-wave` (`:70`), `doc_lint.py --pair <spec> <plan>` (`:70`), `set plan_file=...` (`:74`), **STOP**, `approve plan --by ...` (`:107`), **STOP** cổng `mode` (`:111`), `set phase=implement` (`:123`).
   - **Implement (`7` CLI chế độ `main` / `23` CLI chế độ `subagent` 6 task):** Ở `subagent`, `tdq-build/SKILL.md:83-88` buộc chạy `tdq_team.py assign`, `audit`, `wave` (x2), `open` (x6), `check` (x6), `merge` (x6) = `22` lệnh CLI + `tdq_finish.py --phase qc` (`:136`).
   - **QC (`3` CLI) + Report (`6` CLI):** `tdq_test.py tron-bo` (`494.01s` ở `v0.111.0`), `doc_lint.py`, `set phase=report`, `tdq_timing.py show`, `tdq_archify.py` render+verify (`2`), `tdq_meta_gate.py`, `tdq_finish.py`, `set loai_request=null...`, `set phase=idle`. Tổng: **`39` (`main`) đến `55` (`subagent`) lệnh CLI TDQ**. Ngoài ra `docs/tdq/reports/2026-11-29-1210-loi-duyet-ui-va-cham.md:120` chứng minh **65%–88%** tổng wall-clock lịch sử bị treo ở 5–6 cổng chờ duyệt này.

---

## 2. Chuỗi Độ Trễ Hook & Tiến Trình Con trên Windows Antigravity

### 2.1. Sơ đồ chuỗi thực thi 3 tầng (Worst-case 3 tiến trình / 1 sự kiện)

```text
Antigravity IDE
  └─[1] node scripts/tdq_hook_launcher.mjs --event <Event>   (+53.5–60.0 ms median; mặc định ở repo plugins/tdq-workflow-agy/hooks.json:7..116)
        └─[2] spawnSync(bin/tdq-dispatch.exe, args)          (17.9–24.6 ms hot path; tdq_hook_launcher.mjs:66)
              └─[3] RouteOutcome::DelegatePython             (+66–215 ms; main.rs:215,332 -> python.exe/py.exe -X utf8 hooks/scripts/dispatch.py)
                    └─[4] (nếu run_command khớp RTK) rtk.exe (+50–53 ms rewrite + +21–28 ms exec)
```

- **Phát hiện quan trọng về `hooks.json` (`[EV-O01]` `[EV-O08]`):**
  - Trong repo (`plugins/tdq-workflow-agy/hooks.json:1-120`, sinh bởi `tools/patches/agy_manifests.py:54-60`), toàn bộ **12 lệnh hook** (6 sự kiện, trong đó `PreToolUse` có **7 matcher** bao phủ gần như 100% tool: `edit/write`, `read_file/view_file`, `run_command`, `grep/find/list`, `mcp_*/call_mcp_tool`, `ask_question`, `invoke_subagent/swarm`) đều chạy qua **`node scripts/tdq_hook_launcher.mjs`**.
  - Chỉ khi cài qua `tools/install_agy_plugin.py:108,228-239`, bộ cài cục bộ mới ghi đè thành `bin\tdq-dispatch.exe --event <Event>`. Người dùng cài plugin trực tiếp từ nhánh/marketplace hoặc môi trường thiếu bản vá cài đặt phải trả thuế Node **+53.5 đến +60.0 ms ở MỌI hook**.

### 2.2. Bảng định lượng từng sự kiện & điểm rẽ `DelegatePython` (`Verified`)

Số liệu tổng hợp từ 2 bộ đo trên đĩa: `docs/tdq/artifacts/2026-11-29-1210-loi-duyet-ui-va-cham/t1-3-latency.json` (trước v0.111) và `docs/tdq/artifacts/2026-11-29-1339-fix-ui-gate-va-do-tre/bench-after.json` (v0.111.0, `--runs 5`, Windows) `[EV-O03]` `[EV-O04]`.

| Sự kiện / Khâu đo | Tần suất bắn | Đường chạy thực tế & Điều kiện `DelegatePython` | Pre-0.111 median (p95) | v0.111.0 median (p95) | Ghi chú nghẽn |
|---|---|---|---:|---:|---|
| `SessionStart` | 1x / phiên | `session_start.rs:310-356` (`[EV-O05]`): rẽ Python nếu thiếu `python3.exe` trên Windows PATH (`:324`), stamp cũ, `qc`/`report`, `compact`/`resume`, `test-ledger.json` | `220.68 ms` (`221.96`) | **`234.48 ms`** (`245.86`) · repo thật **`415.86 ms`** | Fast-path hiếm khi khớp trên Windows do check `python3.exe` & stamp |
| `PreInvocation` (đầu lượt mới) | 1x / mọi tin nhắn user | `pre_invocation.rs:235-269` (`[EV-O06]`): **LUÔN** `DelegatePython` khi `sig != meta.last_user_sig` (`:253`), `turn_closed` (`:241`), `state.json` mới hơn (`:259`) | `166.79 ms` (`182.98`) | **`197.12 ms`** (`202.69`) | Mọi tin nhắn user đều khởi động CPython `prompt_context.py` (62 KB) |
| `PreInvocation` (giữa lượt) | 1x / mỗi bước LLM | Rust hot path (`pre_invocation.rs:273`) | `18.33 ms` (`18.93`) | `17.88 ms` (`18.94`) | +`53–60 ms` nếu qua vỏ Node |
| `PreToolUse` (`read_file`, direct Rust) | Mọi lần đọc file | Rust hot path (`pre_tool_use.rs`) | `18.26 ms` (`18.60`) | `20.26 ms` (`25.07`) · warm `7.85 ms` | Chạy cả trên `read_file`/`view_file` vốn vô hại |
| `PreToolUse` (qua Node launcher) | Mọi matcher nếu dùng `hooks.json` repo | `node tdq_hook_launcher.mjs` → `tdq-dispatch.exe` | **`78.22 ms`** (`83.95`) | **`73.73 ms`** (`76.96`) | Phụ trội vỏ Node **`+53.5–60.0 ms` / tool call** |
| `PreToolUse` (fallback `dispatch.py`) | Khi binary lỗi / `TDQ_HOOK_ENGINE=python` / `approve` | `python.exe -X utf8 dispatch.py` | `84.28 ms` (`85.74`) | `90.22 ms` (`95.00`) | Python lạnh `188–198 ms` ở báo cáo `2026-11-19-0046` |
| `PreToolUse` (`run_command` + RTK) | Lệnh shell khớp RTK | `pre_tool_use.rs` spawn `rtk rewrite` | `72.46 ms` (`72.82`) | `22.37 ms` (`26.64`) *(git ngắn đã bỏ qua)* | Lệnh dài vẫn tốn `rtk rewrite` (`50.20 ms`) + `rtk exec` (`+21–28 ms`) |
| `PostToolUse` (`ask_question`/search/MCP) | Sau mỗi tool khớp matcher | Rust hot path (`post_tool_use.rs`) | `22.33 ms` (`22.48`) | `24.61 ms` (`25.17`) | Thêm seek `512 KB` `transcript_full.jsonl` khi có `pending_ui_call` |
| `PostInvocation` | Sau mỗi bước LLM | Rust hot path (`post_invocation.rs`) | `~18 ms` | `~18 ms` | Chỉ tồn tại để xả `pending-reminders` do AGY `PreToolUse` không hỗ trợ sync remind |
| `Stop` | Cuối mỗi lượt | `stop_streak.rs:199,234,251,266` (`[EV-O07]`): **LUÔN** `DelegatePython` khi có `turn_start`, subagent, worktree, hoặc `qc`/`report` | `~170–220 ms` (Python) | `~170–220 ms` (Python) | CPython `stop_gate.py` chạy cuối mọi lượt làm việc thật |
| **MCP Caveman Wrapper** | Khởi chạy MCP bị bọc | `node tdq_mcp_launcher.mjs` → `python tdq_mcp_shrink.py` | `221.77 ms` (`229.68`) | `203.11 ms` (`206.38`) | Phụ trội **`+142.42 ms`** so với `mcp_mock_direct` (`60.69 ms`) |
| **Bookkeeping CLI chậm nhất** | Mỗi pha/report | `tdq_timing.py show` / `graphify query` / `archify verify` | `958 ms` / `1,135 ms` / `833 ms` | **`2,029 ms`** / `916 ms` / `532 ms` | `tdq_timing` chậm **gấp 2.1x** ở `v0.111.0` do quét transcript AGY |

---

## 3. Kiểm Kê Bloat Đa-Host, Legacy & Nghi Lễ (Toàn Bộ 527 Tệp Mục Tiêu)

Toàn bộ tệp trên đĩa thuộc 10 vùng kiểm kê (`scripts/`, `hooks/scripts/`, `hooks/rust/tdq-dispatch/src/`, `plugins/tdq-workflow-agy/`, `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`) được phân loại **100% không bỏ sót, không đếm trùng** vào 3 nhóm (tách bạch mã nguồn vs bộ nhớ đệm `__pycache__/*.pyc`).

### 3.1. Bảng Tổng Hợp Chính Xác (Số Tệp & Byte Trên Đĩa)

| Thư mục / Tệp mục tiêu | **(A) Xóa 100% — Mã nguồn** | **(A) Xóa 100% — `.pyc` cache** | **(B) Gộp / Opt-in (Nghi lễ)** | **(C) Giữ & Tinh gọn (Lõi AGY)** | **Tổng cộng trên đĩa** |
|---|---:|---:|---:|---:|---:|
| `scripts/` | `19` (`307,997 B`) | `83` (`3,551,539 B`) | `63` (`1,373,269 B`) | `16` (`881,805 B`) | **`181`** (`6,114,610 B`) |
| `hooks/scripts/` | `7` (`47,139 B`) | `18` (`377,097 B`) | `10` (`139,538 B`) | `4` (`139,102 B`) | **`39`** (`702,876 B`) |
| `hooks/rust/tdq-dispatch/src/` | `2` (`8,295 B`) | `0` (`0 B`) | `4` (`55,634 B`) | `13` (`463,946 B`) | **`19`** (`527,875 B`) |
| `plugins/tdq-workflow-agy/` | `14` (`222,931 B`) | `56` (`2,533,001 B`) | `119` (`1,751,781 B`) | `89` (`9,994,511 B`*) | **`278`** (`14,502,224 B`) |
| `.claude-plugin/` | `2` (`1,650 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`2`** (`1,650 B`) |
| `.codex/` | `2` (`1,088 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`2`** (`1,088 B`) |
| `.codex-plugin/` | `1` (`1,067 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`1`** (`1,067 B`) |
| `.opencode/` | `2` (`9,344 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`2`** (`9,344 B`) |
| `.agents/` | `2` (`436 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`2`** (`436 B`) |
| `hooks/hooks.json` | `1` (`7,640 B`) | `0` (`0 B`) | `0` (`0 B`) | `0` (`0 B`) | **`1`** (`7,640 B`) |
| **TỔNG 10 VÙNG MỤC TIÊU** | **`52` (`607,587 B`)** | **`157` (`6,461,637 B`)** | **`196` (`3,320,222 B`)** | **`122` (`11,479,364 B`*)** | **`527`** (`21,868,810 B`) |

*\*Lưu ý `Bucket C` trong `plugins/tdq-workflow-agy/` bao gồm `3` file binary Rust biên dịch sẵn tại `plugins/tdq-workflow-agy/bin/` nặng **`8,614,056 B`** (`tdq-dispatch.exe` `2,818,560 B`, `tdq-dispatch-linux-x86_64` `3,275,864 B`, `tdq-dispatch-darwin-arm64` `2,519,632 B`). Trừ 3 binary đó, toàn bộ mã nguồn + skill + agent + rule cốt lõi (Bucket C) trên CẢ 2 CÂY chỉ còn **`119` tệp / `2,865,308 B` (`2.73 MB`)** — và nếu gộp 1 cây AGY duy nhất chỉ còn **`~1.4 MB`**.*

### 3.2. Phân Rã Chi Tiết 3 Nhóm (Buckets)

#### Nhóm (A) — Xóa 100%: Non-AGY / Đa-Host / Paperclip / Legacy / Portable (`209` tệp, `7,069,224 B` = `52` nguồn `607,587 B` + `157` `.pyc` `6,461,637 B`)
- **Cấu hình & hook đa-host (`10` tệp, `21,225 B` `[EV-O14]`):**
  - `.claude-plugin/{marketplace.json,plugin.json}` (`1,650 B`)
  - `.codex/{config.toml,hooks.json}` (`1,088 B`) + `.codex-plugin/plugin.json` (`1,067 B`)
  - `.opencode/{INSTALL.md,plugins/tdq-workflow.js}` (`9,344 B`)
  - `.agents/{plugins.json,plugins/marketplace.json}` (`436 B`)
  - `hooks/hooks.json` (`7,640 B`, cấu hình Claude Code dùng `${CLAUDE_PLUGIN_ROOT}` + `tdq_claude_hook_launcher.mjs`)
- **`scripts/` (`19` tệp nguồn `307,997 B` + `83` `.pyc` `3,551,539 B` `[EV-O15]`):**
  - *Claude Code / Export / Session audit (6):* `claude_export.py` (`27,779 B`), `tdq_claude_hook_launcher.mjs` (`6,542 B`), `plugin_tiers.py` (`7,196 B`), `step_audit.py` (`8,517 B`), `token_audit.py` (`39,189 B`), `samples/transcript-step-audit.jsonl` (`1,996 B`)
  - *Codex-only (3):* `tdq_codex.py` (`40,013 B`), `tdq_codex_mcp.py` (`15,074 B`), `tdq_vungfile.py` (`9,242 B`)
  - *Portable bundle legacy (2):* `build_portable.py` (`44,275 B`), `tdq_checkportable.py` (`33,599 B`)
  - *Paperclip bridge (2):* `tdq_paperclip_bridge.py` (`21,376 B`), `defaults/paperclip-bridge.default.json` (`349 B`)
  - *Excalidraw A4 Canvas legacy một lần (6):* `canvas_a4_ch4_ch7.py`, `canvas_a4_rebuild.py`, `canvas_draw.py`, `canvas_layout_apply.py`, `canvas_move_block.py`, `check_canvas_layout.py` (`52,850 B`)
- **`hooks/scripts/` (`7` tệp nguồn `47,139 B` + `18` `.pyc` `377,097 B` `[EV-O16]`):**
  - *Codex / Claude only (2):* `codex_edit_gate.py` (`9,714 B`), `subagent_start.py` (`2,674 B`)
  - *Dead / Unwired legacy (5, kiểm chứng `0` tham chiếu trong cả `hooks.json` lẫn `dispatch.py`):* `agy_pretooluse_gate.py` (`16,773 B`), `agy_stop_gate.py` (`9,162 B`), `doc_file_gate.py` (`2,320 B`), `stop_batch_checker.py` (`2,744 B`), `strategic_compact_gate.py` (`3,752 B`)
- **`hooks/rust/tdq-dispatch/src/` (`2` tệp, `8,295 B` `[EV-O17]`):**
  - `events/user_prompt_submit.rs` (`6,270 B`, chỉ dành cho Claude Code `UserPromptSubmit`), `events/notification.rs` (`2,025 B`, không gắn vào `hooks.json`).
  - *Baggage nội bộ trong file lõi:* `protocol.rs:221` (`to_claude_json`, `17` dòng đa-host), `tdq_state.py` (`44` dòng nhắc Claude/Codex/Paperclip), `tdq_setup.py` (`103` dòng nhắc Claude/Codex/OpenCode).
- **`plugins/tdq-workflow-agy/` (`14` tệp nguồn `222,931 B` + `56` `.pyc` `2,533,001 B` `[EV-O18]`):**
  - Bản thân plugin AGY vẫn đang đóng gói thừa `12` script non-AGY (`210,872 B`: `claude_export.py`, `tdq_claude_hook_launcher.mjs`, `tdq_codex.py`, `tdq_codex_mcp.py`, `tdq_vungfile.py`, `tdq_checkportable.py`, `tdq_paperclip_bridge.py`, `defaults/paperclip-bridge.default.json`, `plugin_tiers.py`, `step_audit.py`, `token_audit.py`, `samples/transcript-step-audit.jsonl`) và `2` skill non-AGY (`12,059 B`: `skills/tdq-checkportable/SKILL.md`, `skills/tdq-build/references/codex-mode.md`).
- **Bloat bổ sung ngoài 10 vùng mục tiêu (cũng xóa 100% khi thuần AGY 1 cây):**
  - `claude-export/` (`5` tệp, `17,316 B`), `portable_src/` (`1` tệp, `3,388 B`), `tools/patches/` (`11` tệp, `296,206 B` — riêng `agy_hooks.py` là `144,454 B` regex vá Claude→AGY!), thư mục `bin/` nhân đôi ở root (`3` binary, `8,614,056 B`), và kho fixture `evals/` (`470` tệp non-pyc, **`54,807,169 B` = 52.3 MB**).
  - Nếu bỏ kiến trúc nhân đôi gương `root` ↔ `plugins/tdq-workflow-agy/`, ta xóa thêm toàn bộ bản trùng của `80` script (`~2.47 MB`), `19` hook script (`~367 KB`), `80` skill (`~465 KB`) và `8` agent (`~20 KB`).

#### Nhóm (B) — Gộp hoặc Chuyển Opt-In: Hành Chính / Nghi Lễ / Wrapper (`196` tệp nguồn, `3,320,222 B`)
- **`scripts/` (`63` tệp, `1,373,269 B`):**
  - *Doc-lint R1–R16 & meta-gate (12 tệp, `224,845 B`):* `doc_lint.py` (`77,666 B`, 16 luật R1–R16), `doc_dup.py`, `doc_index.py`, `i18n_check.py`, `kiem_no_marker.py`, `luat_phan_loai.py`, `scan_block_symbols.py`, `token_budget.py`, `context_surface.py`, `skill_tokens.py`, `tdq_meta_gate.py`, `tdq_no.py`.
  - *Team worktree ledger & lease (3 tệp, `169,827 B`):* `tdq_team.py` (`141,371 B`), `tdq_worktree_registry.py`, `tdq_lease.py`.
  - *Bench / Eval / Telemetry (9 tệp, `340,052 B`):* `tdq_bench.py`, `tdq_runtime_bench.py`, `tdq_eval.py` (`82,393 B`), `tdq_eval_contract.py`, `tdq_eval_hosts.py`, `tdq_skill_eval.py`, `tdq_timing.py`, `tdq_transcript.py`, `tdq_transcript_cache.py`.
  - *Caveman / RTK / CCR wrappers (4 tệp, `100,221 B`):* `caveman_config.py`, `tdq_mcp_shrink.py`, `rtk_integration.py`, `tdq_ccr.py`.
  - *MCP Quarantine P0 & Domain Packs P1 (11 tệp, `66,105 B`):* `mcp_policy.py` + `defaults/mcp-policy.default.json`, `tdq_domains.py` + `8` domain JSON.
  - *Scaffolder, Search rules/replay, Skill router, Harvest/Knowledge, Setup/Test sub-helpers, Vision diff, Bootstrap (24 tệp, `472,219 B`):* `tdq_plan_scaffold.py` (`50,090 B`), `search_rules.py` (`53,815 B`), `search_replay.py`, `skill_inventory.py`, `skill_router.py`, `tdq_harvest.py`, `tdq_knowledge.py`, `tdq_readiness.py`, `tdq_simulate_verify.py` (`55,005 B`), `setup_status.py`, `setup_status_render.py`, `tdq_setup_probe.mjs`, `tdq_setup_state.py`, `tdq_test_{manifest,process,receipt,report,result}.py`, `tdq_vision_diff.py`, `tdq_rust_cli.py`, `tdq_ten_lenh.py`, `tdq_devtool_mcp.py`, `bootstrap.{ps1,sh}`.
- **`hooks/scripts/` (`10` tệp, `139,538 B`):** `ask_gate.py`, `read_gate.py`, `search_gate.py`, `search_observe.py`, `lsp_gate.py`, `luat_gon.py`, `subagent_stop.py`, `prompt_context.py` (`54,550 B`), `session_start.py` (`22,311 B`), `command_gate.py` (gộp vào Rust fast-path hoặc chuyển sang nhắc nhẹ).
- **`hooks/rust/tdq-dispatch/src/cli/` (`4` tệp, `55,634 B`):** `mod.rs`, `ccr_hash.rs`, `scanners.rs`, `state_cmd.rs` (riêng `archify-hash` giữ opt-in nếu cần tăng tốc Archify).
- **`plugins/tdq-workflow-agy/` (`119` tệp, `1,751,781 B`):** `65` bản gương script nhóm B (`1,385,857 B`, gồm `tdq_hook_launcher.mjs` và `tdq_mcp_launcher.mjs`), `14` hook script nhóm B (`207,381 B`), `28` tệp skill/reference opt-in (`136,520 B`: `team-mode*`, `skill-eval`, `ultracode`, `tdq-lean`, `tdq-browser-*`, `vision-test-loop`, `context-budget`, `cookbooks/*`…), `4` subagent chuyên sâu (`9,343 B`: `build-resolver`, `debugger`, `refactor-cleaner`, `security-reviewer`), `7` rule ngôn ngữ (`1,835 B`), `1` doc (`10,845 B`).

#### Nhóm (C) — Giữ & Tinh Gọn: Trục Giá Trị Cốt Lõi AGY (`122` tệp, `11,479,364 B` gồm `8,614,056 B` binary)
- **`scripts/` (`16` tệp, `881,805 B`):**
  - *State & Lifecycle (4):* `tdq_state.py` (`172,736 B` — cần cắt giảm mạnh từ 3,826 dòng xuống lõi state gọn), `tdq_config.py`, `tdq_finish.py`, `tdq_checkstatus.py`, `utf8_io.py` (`+1`).
  - *Test & Search Spine (5):* `tdq_test.py`, `tdq_setup.py`, `tdq_lsp.py`, `lsp_module.py`, `tdq_graphify.py`.
  - *Archify Visual Spine (6):* `tdq_archify.py`, `archify_{artifacts,delivery,model,portal,registry}.py`.
- **`hooks/scripts/` (`4` tệp, `139,102 B`):** `_common.py`, `edit_gate.py`, `bash_gate.py`, `stop_gate.py` (chỉ giữ fallback an toàn tối thiểu hoặc loại bỏ hoàn toàn khi Rust đạt 100% pure-AGY không cần `DelegatePython`).
- **`hooks/rust/tdq-dispatch/src/` (`13` tệp, `463,946 B`):** `lib.rs`, `main.rs`, `protocol.rs`, `storage.rs`, `lock.rs`, `command_parser.rs`, `events/{mod,session_start,pre_invocation,post_invocation,pre_tool_use,post_tool_use,stop_streak}.rs` — tinh gọn từ `31` điểm chặn cứng + dual-host xuống ~`8–10` chốt an toàn tối thiểu thuần AGY, bỏ 100% `DelegatePython` trên hot events (`SessionStart`, `PreInvocation`, `Stop`).
- **`plugins/tdq-workflow-agy/` (`89` tệp, `9,994,511 B` = `8,614,056 B` binary + `1,380,455 B` nguồn):**
  - `6` manifest gốc (`plugin.json`, `hooks.json`, `manifest.json`, `mcp_config.json`, `tdq-config.json`, `README.md`) + `assets/logo.svg` (`10,875 B`), `3` binary Rust (`8,614,056 B`), `16` script lõi (`878,179 B`), `5` hook lõi (`159,228 B`), `51` skill/reference lõi (`315,935 B`: `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-status`, `tdq-check-status`, `tdq-setup`, `tdq-conventions`), `4` subagent lõi (`10,992 B`: `explorer`, `implementer`, `qc-tester`, `reviewer`), `3` rule lõi (`5,246 B`: `AGENTS.md`, `domain-git-safety.md`, `domain-mcp-first.md`).

---

## 4. Các Mũi Tối Ưu Tác Động Cao Nhất Cho Thiết Kế Lại Thuần Antigravity

1. **Xóa kiến trúc gương 2 cây & toàn bộ Nhóm A:** Chuyển repo sang **1 nguồn sự thật thuần AGY** → xóa ngay `209` tệp trong 10 vùng mục tiêu (`7.07 MB`), `tools/patches/` (`296 KB`), `claude-export/` + `portable_src/` (`21 KB`), `bin/` nhân đôi (`8.61 MB`), và tách `evals/` (`54.8 MB`).
2. **Triệt tiêu chuỗi 3 tiến trình trong Hook AGY:**
   - Trỏ thẳng `bin\tdq-dispatch.exe` (Windows) / `./bin/tdq-dispatch` (POSIX) thay vì `node scripts/tdq_hook_launcher.mjs` (`-53..60 ms`/hook).
   - Loại bỏ hoàn toàn `DelegatePython` ở `SessionStart`, `PreInvocation` đầu lượt và `Stop` (`-180..400 ms`/lượt); gỡ matcher `read_file|view_file` khỏi `PreToolUse` để các thao tác đọc đạt `0 ms` hook latency.
   - Bỏ `PostInvocation` nếu không cần deferred reminder queue, và hạ từ `31` chốt chặn xuống ~`8` chốt an toàn tối thiểu (`force-push`, `Co-Authored-By`, RCE, state corruption, readonly subagent).
3. **Cắt mạnh Thuế Quy Trình (Procedural Tax):**
   - **Tier `nhỏ`:** `0` skill load bắt buộc, `0` CLI, `0` doc, `0` hook block.
   - **`quick` lane:** Rút từ `18` lệnh CLI + `5` doc + `3` stops xuống tối đa **`3–4` lệnh CLI** (`init`/`approve`/`finish`) + **`1` tệp plan+report gọn** + **`1` cổng duyệt**.
   - **`full` lane:** Biến `tdq_domains`, `skill_router`, `tdq_bench simulate`, `tdq_plan_scaffold`, `tdq_team` worktree ledger, `doc_lint` R1–R16, `tdq_timing` (`2.03s`!), Caveman/RTK thành **opt-in**, giữ đúng trục `Spec → Plan → Implement/QC → Archify` gọn nhẹ.
