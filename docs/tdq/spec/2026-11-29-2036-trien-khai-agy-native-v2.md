# SPEC — Triển khai kiến trúc TDQ-AGY Native v2.0.0 siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Bản: 1.0 · Brief: ../brief/2026-11-29-2036-trien-khai-agy-native-v2.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md
Chế độ: full · Loại: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow v0.111.0 gánh nhiều tệp đa-host, nạp gần 20 KB luật lặp và chạy 12 mục hook qua vỏ Node gây chậm rõ rệt. Đợt nâng cấp v2.0.0 xóa sạch phần đa-host, tối ưu Rust tdq-dispatch theo cơ chế O(1) kết hợp native ask và overwrite. Luật luôn bật nén xuống dưới 2 KB cùng 5 skill và 4 agent, giúp việc hằng ngày nhanh như Antigravity gốc còn việc lớn vẫn giữ đủ Spec, Plan, QC và Archify HTML.

## Mục lục

- 1. Mục tiêu & phạm vi
- 1b. Lộ trình
- 2. Đầu ra cụ thể
- 2b. Ranh giới module
- 2c. Luồng hoạt động & Sơ đồ kiến trúc
- 3. Cách tiếp cận & lý do
- 3b. Năng lực & công cụ
- 3c. Giải thuật & Xử lý cốt lõi
- 3d. Mental Model cho Fresher Dev
- 4. Yêu cầu bắt buộc
- 5. Ràng buộc & rủi ro
- 6. QC & Definition of Done
- 7. Câu hỏi còn mở

## 1. Mục tiêu & phạm vi

- **Mục tiêu:** Triển khai trọn vẹn **Phương án B — Kiến trúc `AGY-Native v2.0.0`** đã được phản biện Red-Team (`AV-1..AV-8`) từ 2 báo cáo `1912` và `1945`: cắt bỏ 100% gánh nặng đa-host, giữ nguyên các script lõi Deep Path (`Spec → Plan → QC → Archify HTML`) đã kiểm chứng, viết mới hoàn toàn lớp AGY-Native v2 (rules/skills/agents/O(1) hooks/Rust `tdq-dispatch`/installer), biên dịch `tdq-dispatch.exe`, tinh gọn bộ test xanh 100%, và cài + kiểm chứng thực tế trên Antigravity local máy này.
- **Trong phạm vi:**
  - **Rust `tdq-dispatch` (`hooks/rust/tdq-dispatch/`):** Bổ sung `DecisionKind::Ask` & `ForceAsk` (`protocol.rs`), chế độ `--profile guided|strict` (mặc định `guided`), cờ `--silent-on-idle` (`SessionStart` trả `{}` 0 B khi `idle`), `--edit-guard` O(1) (kiểm `state.json` <1 ms; `idle` fast-allow; Deep gác `state.json`/`.tdq-runtime/`, `APPROVE`, `zero_downgrade` & `SCOPED-WRITE`), `--mcp-guard` regex hẹp (`overwrite` cho `start_lsp`/`blast_radius` + `ask` cho MCP `destructive` ngoài `~/.tdq/mcp-policy.json` cấp user, tách mã `[TDQ:MCP-POLICY]`), `Stop --deep-only` O(1), đọc cấu hình từ cả `tdq-config.json` plugin + `docs/tdq/config.json` + env override, sửa lọc slug cho `budget_caps`, và dùng `force_ask` cho `git push`/`reset --hard`/`clean -f` trong `guided`. Biên dịch release `tdq-dispatch.exe` v2.0.0.
  - **MCP Policy, Config & Launcher (`scripts/mcp_policy.py`, `scripts/tdq_config.py`, `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_setup.py`, `scripts/tdq_simulate_verify.py`):** Hỗ trợ tệp tin cậy cấp user `~/.tdq/mcp-policy.json`, lệnh `mcp_policy.py approve --server <name>`, tách mã `[TDQ:MCP-POLICY]`, gỡ việc bơm khối 8.4 KB `<!-- TDQ:TOOLS -->` vào `~/.gemini/GEMINI.md` (chỉ giữ sạch không chèn tường luật), đưa 2 bản vá Windows `Path`/`PATH` và `caveman` `.cmd` `EINVAL` vào `scripts/tdq_mcp_launcher.mjs`, và cập nhật `tdq_simulate_verify.py` theo kiến trúc v2.0.0.
  - **Lớp AGY-Native v2 (`plugins/tdq-workflow-agy/` & `skills/`):**
    - `rules/AGENTS.md` tĩnh 100% (~1.8 KB, 3 làn có ngưỡng số `<= 2` file & `<= 30` dòng + ví dụ `RIGHT/WRONG` + <= 6 bất biến) + `rules/domain-deep-workflow.md` (`model_decision`) + `rules/domain-git-safety.md` + `rules/domain-mcp-first.md` + `rules/lang-*.md` (`glob`).
    - 5 progressive skills gọn: `tdq-deep` (điểm vào Deep Path + `/tdq-deep`), `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup` (giữ đủ cột sống `Spec → Plan → QC → Archify HTML`).
    - 4 agents tinh gọn: `tdq-explorer`, `tdq-implementer`, `tdq-qc-tester`, `tdq-reviewer` (xóa hẳn `edit_file`/`write_file`/`run_command` khỏi `tools:` của `tdq-reviewer` để khóa đọc-only tại host AGY; dùng `Workspace: branch` thay `tdq_team.py` worktree).
    - `hooks.json` O(1) (chỉ 3 sự kiện `SessionStart`, `PreToolUse` với 3 matcher `run_command` / `--edit-guard` / `--mcp-guard` regex hẹp, và `Stop --deep-only`; xóa hoàn toàn `PostToolUse`, `PreInvocation`, `PostInvocation`, `read_file`/`grep_search`/`ask_question`/`invoke_subagent`).
  - **Bộ cài & Đóng gói AGY (`tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, `plugin.json`):** Bump phiên bản lên **`2.0.0`**, sinh đường dẫn `<INSTALLER_BIN>` theo OS (`bin\tdq-dispatch.exe` Win / `./bin/tdq-dispatch` Unix), xóa `.pyc` khi đóng gói, gỡ khối TDQ cũ trong `~/.gemini/GEMINI.md` khi cài lên Antigravity local máy này và chạy live verification.
  - **Dọn sạch 100% đa-host/legacy & Tinh gọn bộ test:** Xóa `.claude-plugin/`, `.codex/`, `.codex-plugin/`, `.opencode/`, `.agents/`, `hooks/hooks.json`, các script/hook chỉ phục vụ Claude/Codex/OpenCode/Aider/Paperclip/portable bundle, cùng các tệp test khóa hành vi đa-host/cũ; viết test mới cho toàn bộ tính năng `AGY-Native v2.0.0` và cập nhật `docs/kien-truc.md`, `CHANGELOG.md`.
- **NGOÀI phạm vi:**
  - Không chạm hay SSH cài lên máy `haolt` trong request này.
  - Không viết lại từ đầu các script lõi Deep Path đang chạy ổn (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_finish.py`, `doc_lint.py`).
  - Không push lên `origin` và không publish nhánh `main` cho tới khi người dùng duyệt riêng.

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Đã hoàn tất 11 nguồn nghiên cứu web chính thống ở request `2026-11-29-1945-tai-thiet-ke-agy-nhanh` |
| Interview | CÓ | Đã chốt đủ 4 quyết định: xóa sạch đa-host, giữ lõi Deep Path + viết mới lớp AGY-v2, nâng `v2.0.0` cài local (không đụng `haolt`), và `muc_qc=ultra` |
| Archify BA preview (`spec`) | CÓ | Bắt buộc theo `work_kind=build` (`_archify_gate`) — trực quan Trước → Sau của kiến trúc `AGY-Native v2` |
| Triển khai theo module (`implement`) | CÓ | 6 module rõ ràng: Rust `tdq-dispatch` → MCP/Config/Launcher → Lớp `AGY-Native v2` (rules/5 skills/4 agents/`hooks.json`) → Dọn đa-host & tinh gọn tests → Build `v2.0.0` + cài local → Benchmark & cập nhật docs |
| QC độc lập + Live runtime (`ultra`) | CÓ | Người dùng chốt `muc_qc=ultra` — `cargo test` + `pytest` trọn bộ AGY-v2 + `tdq_simulate_verify.py` + benchmark thực đo + 1 subagent `tdq-qc-tester` độc lập |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Rust `tdq-dispatch` v2.0.0 (`Ask`/`ForceAsk`, `--profile guided`, O(1) guards, biên dịch `tdq-dispatch.exe`) | `hooks/rust/tdq-dispatch/`, `plugins/tdq-workflow-agy/bin/tdq-dispatch.exe` | `cargo test` PASS 100% và `tdq-dispatch.exe --version` in `2.0.0` |
| 2 | Tầng MCP/Config/Launcher v2 (`~/.tdq/mcp-policy.json`, `approve --server`, `[TDQ:MCP-POLICY]`, vá Windows `Path`/`caveman`, gỡ pin `GEMINI.md`) | `scripts/mcp_policy.py`, `scripts/tdq_config.py`, `scripts/tdq_mcp_launcher.mjs`, `scripts/tdq_setup.py` | Unit test MCP policy + launcher Windows + `node --check` PASS 100% |
| 3 | Lớp `AGY-Native v2` mới (`AGENTS.md` <= 2 KB, `domain-deep-workflow.md`, 5 skills, 4 agents, `hooks.json` O(1), `plugin.json` v2.0.0) | `plugins/tdq-workflow-agy/`, `skills/` | Always-on prompt <= 5,000 B khi `idle`; `hooks.json` <= 5 entries (0 `PostToolUse`/`PreInvocation`/`PostInvocation`) |
| 4 | Dọn sạch đa-host/legacy + bộ test AGY-v2 xanh 100% | Xóa `.claude-plugin/`, `.codex*`, `.opencode/`, `.agents/`, `hooks/hooks.json`, non-AGY scripts & legacy tests; cập nhật `tests/` | `pytest` trọn bộ AGY-v2 PASS 100% (0 failed), 0 tệp `.pyc` trong `plugins/tdq-workflow-agy/` |
| 5 | Cài thực tế `v2.0.0` lên Antigravity local + live verification + benchmark tốc độ Trước → Sau | `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy`, `C:\Users\admin\.gemini\GEMINI.md`, `docs/tdq/reports/<slug>.md` + `.html` | `tdq_simulate_verify.py` `core_gate=PASS`, `PreToolUse` direct Rust <= 30 ms, `SessionStart` `idle` = 0 B, QC `ultra` PASS |

## 2b. Ranh giới module

Xác định theo quan hệ gọi thực tế (`main.rs` → `pre_tool_use.rs`/`session_start.rs`/`stop_streak.rs` → `protocol.rs`; `mcp_policy.py` → `tdq_config.py`; `install_agy_plugin.py` → `plugins/tdq-workflow-agy/`):

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào |
|---|---|---|---|
| M1 — Rust Hook Engine | `hooks/rust/tdq-dispatch/src/{protocol.rs,main.rs,events/pre_tool_use.rs,events/session_start.rs,events/stop_streak.rs,events/mod.rs}` | không | #1 |
| M2 — MCP Policy, Config & Launcher | `scripts/{mcp_policy.py,tdq_config.py,tdq_mcp_launcher.mjs,tdq_setup.py,tdq_simulate_verify.py}` | không | #2 |
| M3 — AGY-Native v2 Content Layer | `plugins/tdq-workflow-agy/{plugin.json,hooks.json,rules/*,skills/*,agents/*}`, `skills/*` | M1, M2 | #3 |
| M4 — Installer & Manifest Builder | `tools/install_agy_plugin.py`, `tools/patches/agy_manifests.py`, `tools/patches/gate_guidance.json` | M1, M2, M3 | #3, #5 |
| M5 — Multi-host Purge & Test Suite | `.claude-plugin/`, `.codex*`, `.opencode/`, `.agents/`, `hooks/hooks.json`, non-AGY `scripts/` & `hooks/scripts/`, `tests/` | M1, M2, M3, M4 | #4 |
| M6 — Local Install, Docs & Benchmark | `docs/kien-truc.md`, `CHANGELOG.md`, `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy` | M1–M5 | #5 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

Xem trực quan HTML Trước/Sau tại: `docs/tdq/spec/2026-11-29-2036-trien-khai-agy-native-v2-preview.html` (sẽ được render & bind ngay trước cổng duyệt).

```mermaid
flowchart LR
    Prompt["Prompt trên Antigravity"] --> Rules["AGENTS.md tĩnh 1.8 KB (KV-Cache Hit)"]
    Rules -->|"Fast Path (<=2 file, <=30 LOC)"| Direct["Chạy thẳng 0 CLI / 0 state"]
    Rules -->|"Express (3-5 file)"| Exp["update_steps + 1 ask_question + test"]
    Rules -->|"Deep (/tdq-deep / việc lớn)"| Deep["5 skills: Spec -> Plan -> QC -> Archify"]
    Direct --> Hook["O(1) Rust Hook (run_command / edit-guard / mcp-guard / stop-deep)"]
    Exp --> Hook
    Deep --> Hook
    Hook -->|"idle / Fast"| Pass["Fast-allow < 5 ms nội bộ"]
    Hook -->|"destructive / git push"| Ask["Native AGY ask / force_ask"]
    Hook -->|"start_lsp / blast_radius"| Ow["Native AGY overwrite"]
```

| Khía cạnh | Hiện trạng v0.111.0 (Trước) | Kiến trúc AGY-Native v2.0.0 (Sau) |
|---|---|---|
| Always-on prompt đầu phiên (`idle`) | `19,160 B` (`GEMINI.md` 8.4 KB + `AGENTS.md` 4.1 KB + 12 skills + 8 agents + `SessionStart` 706 B) | `<= 5,000 B` (xóa khối TDQ trong `GEMINI.md`, `AGENTS.md` ~1.8 KB tĩnh, 5 skills, 4 agents, `SessionStart` `idle` = `0 B`) |
| `hooks.json` & chuỗi chạy | 12 entries (6 events, 7 `PreToolUse`, `PostToolUse`, `PreInvocation`, `PostInvocation`) bọc `node.exe` (+53–60 ms) | 5 entries (3 events: `SessionStart --silent-on-idle`, 3 `PreToolUse` O(1)/regex hẹp, `Stop --deep-only`) gọi thẳng `<INSTALLER_BIN>` (~18 ms) |
| Xử lý MCP ngoài (Roblox, Unity…) | Chặn cứng lẻ từng tool (`[TDQ:READONLY]`), `baseline & trusted` khóa cứng 7 server | MCP đọc = 0 hook; MCP `write` = cho qua (chế độ `guided`); MCP `destructive` ngoài `~/.tdq/mcp-policy.json` = native `ask` (`[TDQ:MCP-POLICY]`) |
| Quy mô repo & đa-host | Gánh Claude Code, Codex, OpenCode, Aider, Paperclip, portable bundle (278 tệp plugin) | 100% Antigravity-only, xóa sạch đa-host/legacy và `.pyc` (<= 90 tệp plugin) |

## 3. Cách tiếp cận & lý do

- **Chọn:** Tái cấu trúc gọn sạch theo **Phương án B (`AGY-Native v2.0.0`)** trên nền các script Deep Path đã ổn định (`tdq_state.py`, `tdq_archify.py`, `tdq_lsp.py`, `tdq_finish.py`, `doc_lint.py`), tích hợp đủ 8 biện pháp gia cố Red-Team (`AV-1..AV-8`) và `PA2`:
  1. Xóa sạch nhánh đa-host/legacy ở repo và tinh gọn bộ test bám đúng hợp đồng AGY v2.0.0.
  2. Thiết kế `tdq-dispatch` thành 1 binary Rust O(1) duy nhất chạy cho `guided` (mặc định) và `strict` (opt-in), tận dụng triệt để `ask`/`force_ask`/`overwrite` của Antigravity 2.0.
  3. Gỡ hoàn toàn việc bơm 8.4 KB vào `~/.gemini/GEMINI.md` để `AGENTS.md` trong plugin là nguồn chân lý tĩnh duy nhất giữ 100% KV-cache.
- **Vì:** Giữ nguyên cột sống chất lượng `Spec → Plan → QC → Archify HTML` cho việc lớn mà không phải viết lại 3,700 dòng `tdq_state.py` + `tdq_archify.py` (giảm tối đa rủi ro hồi quy), đồng thời cắt bỏ ~75–80% chi phí prompt, ~80–90% lượt spawn hook và 100% ma sát đa-host/MCP quarantine.
- **Đã loại:**
  - *Viết lại toàn bộ `tdq_state.py`/`tdq_archify.py`/`doc_lint.py` từ con số 0* — loại theo lựa chọn của người dùng vì rủi ro hồi quy cao trên các module Deep Path đang chạy ổn.
  - *Bỏ sạch hook `edit_file`, `mcp_.*` và `Stop`* — loại theo phản biện Red-Team `AV-2..AV-8` vì làm hở `state.json`, `SCOPED-WRITE`, treo `blast_radius` 1,800 s và trôi DoD ở Deep Path; thay bằng cơ chế O(1) `idle` fast-allow + regex hẹp để vừa an toàn vừa 0 overhead ở Fast Path.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-intake`, `tdq-conventions`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-setup`, `tdq-lean` | `plugin:tdq-workflow-agy` | NỀN | Khung vận hành pipeline `full + build` cho đợt đại tu `AGY-Native v2` |
| Đã xét 35 skill khác (gồm 19 skill ẩn trên đĩa + các skill built-in khác lĩnh vực) | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Hook `SessionStart --silent-on-idle`:** Kiểm tra `stat(docs/tdq/state.json)` O(1). Nếu không tồn tại hoặc `phase == "idle"` → in `{}` (`0 B`) và thoát ngay. Nếu có request Deep đang mở → in đúng 1 dòng ngắn `[TDQ:NEXT]` tĩnh + đường dẫn plan hiện tại.
  2. **Hook `PreToolUse` 3 matcher chọn lọc:**
     - `run_command`: Luôn kiểm tra nhóm Tầng 1 bất biến (`--force` push, `Co-Authored-By`, nhánh AI cấm, `curl|sh`, `-ep bypass`, shell ghi `state.json`/`.tdq-runtime/`) → `deny`; với `git push`/`reset --hard`/`clean -f` ở `--profile guided` → trả **`force_ask`** thay vì kiểm `turn-meta`/`git_grants`.
     - `--edit-guard` (`edit_file|write_file|...`): Chặn ngay nếu target khớp `docs/tdq/state.json`, `STATE.md`, `.tdq-runtime/**` → `deny`; tiếp theo `stat(docs/tdq/state.json)` O(1) — nếu không có hoặc `phase == "idle"` → trả `allow` ngay; nếu đang có Deep request → kiểm `SCOPED-WRITE` cho subagent (`explorer`/`qc-tester`), `APPROVE` & `zero_downgrade` (`deny` ở `strict`, `force_ask` hoặc `deny` khi `work_kind=investigate`).
     - `--mcp-guard` (regex chỉ bắt verb phá hủy + `call_mcp_tool` + `start_lsp`/`blast_radius`): Với `start_lsp` đơn ngữ thiếu `language_id` hoặc `blast_radius` sai `scope`/`include_transitive` → trả `allow` kèm **`overwrite`**; với `call_mcp_tool` kiểm tên tool: nếu tier `read` hoặc `write` ở `guided` → `allow`; nếu verb `destructive` trên server không có trong `trusted_servers` gốc và không có trong `~/.tdq/mcp-policy.json` cấp user → trả **`ask`** kèm lý do `[TDQ:MCP-POLICY]`.
  3. **Hook `Stop --deep-only`:** `stat(docs/tdq/state.json)` O(1). Nếu `idle`/vắng → trả `{}` ngay. Chỉ khi có Deep request ở `implement`/`qc` còn task mở (`open_count > 0`, `dispatched_count == 0`, chưa `pause`) → nhắc tiếp tối đa 1 lần (`streak <= 1`) rồi thả `allow`.
- **Độ phức tạp tính toán:**
  - Thời gian: $O(1)$ cho mọi đường Fast Path (`stat` + regex nhẹ không quét cây thư mục, `<5 ms` nội bộ Rust, `~18–22 ms` gồm spawn tiến trình Windows).
  - Không gian: $O(1)$ bộ nhớ (đọc đúng 1 tệp `state.json` / `~/.tdq/mcp-policy.json` vài KB khi cần).
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - *`docs/tdq/state.json` vắng hoặc JSON hỏng:* Ở `SessionStart`/`Stop` fail-open sang `{}`; ở `--edit-guard` vẫn giữ chốt bảo vệ đường dẫn `state.json`/`.tdq-runtime/`.
  - *`~/.tdq/mcp-policy.json` chưa tồn tại:* Coi danh sách user-trusted rỗng, không báo lỗi; vẫn cho qua MCP đọc/ghi ở `guided`, chỉ `ask` với verb `destructive`.
  - *Đường dẫn binary đa hệ điều hành:* Installer ghi `bin\tdq-dispatch.exe` trên Windows và `./bin/tdq-dispatch` trên macOS/Linux (tuyệt đối không hardcode dấu `/` cho Windows `cmd /c`).
  - *Môi trường Windows `Path` viết thường hoặc `python3.cmd` shim:* `tdq_mcp_launcher.mjs` chuẩn hóa khóa `Path`/`PATH` và bọc `.cmd`/`.bat` qua `cmd.exe /d /s /c`.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Trước đây TDQ như một **tòa nhà văn phòng lắp 12 cổng quẹt thẻ nối tiếp nhau**, kể cả khi bạn chỉ đi lấy cốc nước cũng phải quẹt đủ thẻ và chờ nhân viên ghi sổ. Bản `AGY-Native v2.0.0` tháo bỏ toàn bộ cổng quẹt thừa ở hành lang: đi việc nhỏ bạn bước thẳng như không có rào cản (**Fast Path**), chỉ lắp đúng 3 cảm biến siêu nhanh ở cửa kho dữ liệu (`state.json`), cửa lệnh nguy hiểm (`run_command`), và cửa máy phá hủy (`MCP destructive`), còn khi vào phòng thiết kế công trình lớn (**Deep Path**) thì bộ bản vẽ `Spec → Plan → QC → Archify` vẫn đầy đủ nguyên vẹn.
- **Thuật ngữ dự án (Glossary):**
  - `DecisionKind::Ask / ForceAsk`: Phản hồi JSON native của Antigravity 2.0 bật hộp thoại xác nhận cho người dùng ngay trong IDE thay vì chặn cứng `deny`.
  - `O(1) Idle Fast-Pass`: Chiến lược kiểm `stat(docs/tdq/state.json)` ngay đầu hook Rust để trả kết quả rỗng trong vài mili-giây khi không có Deep request.
  - `User-level MCP Trust (~/.tdq/mcp-policy.json)`: Tệp lưu danh sách server MCP được chính người dùng tin cậy (như `robloxstudio`) nằm ngoài repo để chống repo lạ giả mạo mà không phải duyệt từng tool lẻ.

## 4. Yêu cầu bắt buộc

- **Log service bật mặc định:** Mọi binary Rust (`tdq-dispatch`) và script Python/JS sửa mới đều giữ log ISO-8601 có timestamp ra `stderr`, bật mặc định và tắt được qua `TDQ_LOG=0`.
- Không placeholder, không TODO stub; eval là opt-in (không kích hoạt trừ khi user yêu cầu).
- Mỗi module M1–M5 có unit test riêng chạy được bằng 1 lệnh (`cargo test` cho Rust, `pytest` cho Python, `node --test` / `node --check` cho JS).
- Tuân thủ 5 nguyên tắc SOLID, hàm `<= 50` dòng, clean code invariants và cấu trúc phân tầng `hooks/` → `scripts/` (không import ngược).

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- `hooks/` được gọi `scripts/`; `scripts/` không được import `hooks/` — giữ nguyên ở mọi script sửa trong M2/M4.
- `Chỉ scripts/tdq_state.py được ghi docs/tdq/state.json; mọi nơi khác chỉ đọc qua CLI` — giữ nguyên và được bảo vệ bởi `--edit-guard` của M1.
- `2026-08-14: skills/tdq-conventions/references/soul.md là luật gốc đứng trên mọi luật` — giữ nguyên `chất lượng > runtime > context cost`; phần cập nhật triết lý đa-host và cổng chặn vào `docs/kien-truc.md` (`## Đã chốt`) là theo yêu cầu trực tiếp của người dùng trong request này.
- `2026-10-14: mô hình 2 nhánh dev và main` — nhánh `feature/trien-khai-agy-native-v2` mở từ `dev`, không chạm `main`.

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Xóa tệp đa-host/legacy làm vỡ các bài test cũ trong `tests/` (251 module) | Trọn bộ `pytest` bị đỏ hàng loạt do import module đã xóa | Phân loại rõ test nào thuộc đa-host/legacy thì xóa đồng bộ, test nào thuộc lõi AGY thì cập nhật khớp hợp đồng v2.0.0, chạy trọn bộ `pytest` tới khi 0 failed |
| Biên dịch `tdq-dispatch.exe` trên Windows đổi hành vi với plugin đang cài ở Antigravity local | Có thể làm gián đoạn phiên IDE hiện tại nếu ghi đè file `.exe` đang chạy | Sao lưu bản `0.111.0` (`--backup`), dùng ghi nguyên tử hoặc đổi tên tạm khi cập nhật `tdq-dispatch.exe` ở local, kiểm smoke ngay sau khi cài |
| Nén 12 skills xuống 5 skills làm mất chỉ dẫn quan trọng cho `Spec → Plan → QC → Archify` | Chất lượng Deep Path giảm | Giữ nguyên toàn bộ biểu mẫu/chuẩn `doc_lint` và checklist `QC` trong 5 skill mới (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`) và kiểm định bằng subagent QC độc lập (`ultra`) |

## 6. QC & Definition of Done

Mức QC đã chốt với người dùng: **`ultra`** (`DoD` + `cargo test` + trọn bộ `pytest` AGY-v2 + smoke E2E + benchmark tốc độ Trước → Sau + live runtime test trên plugin cài thật + 1 subagent `tdq-qc-tester` độc lập).

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Rust `tdq-dispatch` v2.0.0 & `cargo test` | `cargo test` PASS 100% (0 failed), kiểm đủ `Ask`/`ForceAsk`, `--profile guided\|strict`, `--edit-guard`, `--mcp-guard`, `Stop --deep-only`, `SessionStart --silent-on-idle`; `tdq-dispatch.exe --version` in `2.0.0` | 62 `cargo test` pass ở `v0.111.0` | Sửa ngay trong vòng fix QC, không hạ tiêu chuẩn `Ask`/`ForceAsk` |
| Q2 | Ngân sách Prompt Always-On (`idle`) & `hooks.json` | Tổng kích thước always-on (`AGENTS.md` + 5 skill descriptions + 4 agent summaries + `SessionStart` `idle` = 0 B, `GEMINI.md` TDQ = 0 B) `<= 5,000 B`; `hooks.json` có `<= 5` entries (0 `PostToolUse`/`PreInvocation`/`PostInvocation`) | `19,160 B` always-on (`idle`) · `12` entries `hooks.json` (6 events, 7 `PreToolUse`) | Nén tiếp mô tả skill/agent hoặc tách chi tiết sang `rules/domain-*.md` (`model_decision`) |
| Q3 | Tốc độ hook thực đo trên Windows (Benchmark Trước → Sau) | `PreToolUse` direct Rust `<= 30 ms` median (0 Node wrapper); `SessionStart --silent-on-idle` khi `idle` trả `{}` (`0 B` injection) trong `<= 35 ms` median | `73.73 ms` (Node) / `20.26 ms` (Rust) · `SessionStart` `234.48–415.86 ms` (`706 B` `idle`) | Hồ sơ hóa điểm nóng I/O trong `tdq-dispatch` và ghi số đo thực tế nếu môi trường antivirus Windows cộng thêm độ trễ |
| Q4 | Dọn sạch đa-host, bộ test AGY-v2 & `tdq_mcp_launcher.mjs` | 0 adapter `.claude-plugin`/`.codex*`/`.opencode`/`.agents`/`hooks/hooks.json`; `plugins/tdq-workflow-agy/` có `<= 90` tệp và `0` tệp `.pyc`; trọn bộ `pytest` AGY-v2 PASS 100% (`0 failed`) + unit test Windows `Path`/`caveman` `.cmd` PASS | `278` tệp plugin (`222` src/bin + `56` `.pyc`) · `251` module test đa-host | Xóa nốt `.pyc`/file thừa, sửa test hồi quy tới khi `0 failed` |
| Q5 | Cài thực tế `v2.0.0` trên Antigravity local + Live Runtime + QC độc lập (`ultra`) | `install_agy_plugin.py` cài sạch `v2.0.0` vào `C:\Users\admin\.gemini\config\plugins\tdq-workflow-agy`, gỡ sạch khối `<!-- TDQ:TOOLS -->` trong `GEMINI.md`, `tdq_simulate_verify.py` đạt `core_gate=PASS` trong `< 120s`, và 1 subagent `tdq-qc-tester` độc lập xác nhận PASS | `v0.111.0` cục bộ (230 tệp, `GEMINI.md` có 8.4 KB TDQ) | Khôi phục từ `--backup` nếu cài lỗi, vá lỗi gốc rồi chạy lại live smoke và QC độc lập |

**DoD:** Hoàn thành đủ 5 đầu ra ở §2, toàn bộ Q1–Q5 + `QC-F1..F4` đạt PASS trong `docs/tdq/qc/<slug>.md`, plugin `v2.0.0` đã cài và kiểm chứng sống trên Antigravity local (không đụng `haolt`), có báo cáo 4 phần + Archify HTML.

## 7. Câu hỏi còn mở

_(Trống — mọi quyết định về xóa đa-host, giữ lõi Deep Path + viết mới lớp AGY-v2, nâng `v2.0.0` cài local và `muc_qc=ultra` đã được chốt với người dùng.)_
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-2036-trien-khai-agy-native-v2-preview.manifest.json -->
<!-- manifest_digest: 850e8aa0e2cfac6cf6b274c141c49bb7ab6f16e1a787deb7b2a2665524f664aa -->
<!-- tdq-archify-binding:end -->