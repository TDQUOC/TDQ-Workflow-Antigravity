# SPEC — Xử lý 3 Đợt Audit v2.0.0, Cổng Duyệt Chat Turn và Tự Động Kích Hoạt Skill Antigravity

Ngày: 2026-11-30 · Bản: 1.0 · Brief: ../brief/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2.md
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md
Lane: full · Work kind: build · Trạng thái: CHỜ DUYỆT

> **Tóm tắt dễ hiểu:** Phiên bản mới của quy trình vẫn còn vài lỗi runtime trên hệ điều hành khác và chưa hiển thị đủ nội dung trước khi hỏi duyệt. Bản cập nhật này đồng bộ mã nguồn đa nền tảng và bỏ hộp thoại ở mọi cổng duyệt để người dùng đọc trực tiếp trên chat. Đồng thời, hệ thống tự động phát hiện và kích hoạt các kỹ năng phù hợp. Kết quả là toàn bộ vấn đề kiểm toán được vá triệt để, thao tác nhanh hơn và trải nghiệm duyệt rõ ràng hơn.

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

- Mục tiêu: Khắc phục hoàn toàn `29` vấn đề chất lượng (`3` P0, `15` P1, `11` P2) và triển khai `11` tối ưu hóa (`OPT-01`..`OPT-11`) từ báo cáo kiểm toán [2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/reports/2026-11-29-2312-kiem-tra-chat-luong-va-toi-uu-v2.md), chuẩn hóa **cổng duyệt Chat Turn (không popup)** cho Spec/Plan/Quick/Report và nâng cấp cơ chế **tự động phát hiện, đề xuất và kích hoạt skill** cho Antigravity 2.0.
- Trong phạm vi (5 Khối công việc):
  - **Khối A — Đợt 1 (Vá nóng P0 & Stop Hook):**
    - `ISS-01`: Biên dịch và đồng bộ nhị phân `tdq-dispatch 2.0.0` cho Linux `x86_64` (build trên `ubuntu-100-95`, simulate trên `nuc`) và macOS `darwin-arm64` (build và simulate trên `mbair`), bổ sung kiểm `--version` và cargo source fallback trong `install.py`, thêm `--version` gate trong `.github/workflows/build-rust-hooks.yml`.
    - `ISS-02`: Xóa nhánh fallback chết (`scripts/tdq_hook_launcher.mjs`, `hooks/scripts/dispatch.py`) khỏi `install.py` và trả thông báo hướng dẫn biên dịch rõ ràng khi thiếu binary hợp lệ.
    - `ISS-03`: Sửa `try_rtk_rewrite` (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs`, `command_parser.rs`) để không tách `&` trong redirect (`2>&1`, `>&2`, `&>`) và bỏ qua khi có `$env:` hoặc pipeline PowerShell phức tạp.
    - `ISS-06`: Sửa `Stop --deep-only` (`stop_streak.rs`, `storage.rs`) để miễn chặn khi subagent dừng (`detect_subagent_role`), coi trạng thái async `[~]` / `[>]` là hợp lệ và tài liệu hóa `[>]` trong `SKILL.md` / `plan-template.md`.
  - **Khối B — Plain Chat Turn Approval UX (`ISS-04` nâng cấp theo A1 chốt lại):**
    - Áp dụng **Plain Chat Turn Approval Contract**: ở mọi cổng duyệt (`spec`, `plan`, `quick`, `commit`/Report), agent in đầy đủ tóm tắt có cấu trúc + link `file:///` + các lựa chọn duyệt ngay trong tin nhắn chat cuối turn rồi DỪNG — tuyệt đối KHÔNG gọi `ask_question` ở các cổng duyệt. `ask_question` chỉ dành riêng cho câu hỏi interview / làm rõ ngắn ở `analyze`.
    - Cập nhật đồng bộ trên `AGENTS.md`, `domain-deep-workflow.md`, 4 `SKILL.md` (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`), `report-template.md` (`AskUserQuestion` → duyệt bằng chat turn), và thêm luật kiểm cơ học vào `doc_lint.py` (cấm `AskUserQuestion`, cấm dùng `ask_question` tại bước duyệt Spec/Plan/Quick/Report, bắt buộc hướng dẫn in nội dung + link ra chat).
  - **Khối C — Auto-Skill Detection & Activation:**
    - Nâng cấp `skill_inventory.py` quét đủ 4 gốc Antigravity (`~/.gemini/antigravity/builtin/skills`, `~/.gemini/config/plugins/*/skills` lọc `enabled` qua `agy plugin list --json` / `config.json`, `~/.gemini/config/skills`, workspace `.agents|.agent|_agents|_agent/skills`), giữ tương thích test cũ, thêm chế độ `--match "<task>" [--files ...] [--top N] [--json]` chấm điểm có trọng số (hỗ trợ tiếng Việt không dấu, phần mở rộng tệp, từ khóa miền).
    - Tinh chỉnh YAML `description:` của 5 `SKILL.md` và 3 `domain-*.md` theo chuẩn progressive disclosure AGY 2.0 (nêu rõ chức năng + điều kiện kích hoạt), đồng thời nối quy tắc tự kiểm và kích hoạt skill liên quan vào `AGENTS.md`, `domain-deep-workflow.md`, `tdq-deep/SKILL.md` mà vẫn giữ `AGENTS.md <= 2,500 B` và `always-on <= 5,000 B`.
  - **Khối D — Đợt 2 (Đồng bộ 3 lớp, Policy & CI Parity):**
    - `ISS-05`: Đồng bộ `bin/tdq-dispatch.exe` lên `2.0.0` và ưu tiên `plugins/tdq-workflow-agy/bin` trước với vòng fallback ứng viên ở `tdq_rust_cli.py`.
    - `ISS-07`: Bỏ `--profile guided` hardcode khỏi `plugins/tdq-workflow-agy/hooks.json` để `EnforcementProfile::resolve` đọc env/config; mở rộng matcher MCP sang `mcp_.*|call_mcp_tool` phủ đủ Write-tier.
    - `ISS-08`: Sửa split-brain `handle_mcp_guard_v2` đọc cả `docs/tdq/mcp-policy.json` + `~/.tdq/mcp-policy.json`; bỏ `"type"` đơn khỏi `V2_READ_WORDS` (chỉ giữ `"type_hierarchy"`, map `type_text` thành `Write`); đóng gói `plugins/tdq-workflow-agy/scripts/defaults/mcp-policy.default.json`; dọn field chết `quarantined_tools`.
    - `ISS-09`: Gọi `check_p1_zero_downgrade_guard` và `cong_dang_cho` trong `handle_shell_guard_v2`; kiểm tra token lệnh đầu tiên trong `mutates_protected_tdq_via_shell` thay vì `!low.contains("tdq_state.py")` dễ bị bypass bằng comment.
    - `ISS-10`: Cho phép `.txt` và chuẩn hóa prefix `\\?\` trong `edit_guard_v2` dưới `docs/tdq/artifacts/<slug>/`; dùng `phase_key_str` trong `SessionStart --silent-on-idle` để không bỏ sót `quick`.
    - `ISS-11`: Sửa rủi ro injection `cmd.exe /d /s /c` ở `tdq_mcp_launcher.mjs` bằng cách gọi trực tiếp `npx-cli.js` qua `process.execPath` khi khả dụng, dùng `process.env.ComSpec` và kiểm chặt metacharacter `& | < > ^ %`.
    - `ISS-12`: Sửa default `--model` ở `tdq_archify.py` sang `docs/tdq/models/master.model.json`, tỉa 99 đường dẫn cũ ở `docs/architecture/manifest.json` và chạy `sync-master` + `verify`.
    - `ISS-13`, `ISS-14`, `ISS-15`: Sửa 17 link Markdown gãy và dead refs v0.111.0 trong `skills/` và Python scripts (`${CLAUDE_PLUGIN_ROOT}` → `${PLUGIN_ROOT}`, bỏ nhánh `codex`/`tdq-intake`/`tdq-build`/`tdq-build-resolver`/`tdq_vungfile`/`tdq_skill_eval`/`tdq_checkportable`), thống nhất thứ tự `LSP -> Grep -> Graphify`, tiêu đề báo cáo theo `doc_lang` và tên 7-Rung Lean Ladder.
    - `ISS-17`, `ISS-18`: Thêm `testpaths = tests` và `norecursedirs` vào `pytest.ini`; thêm `cargo test` và `cargo clippy` vào `.github/workflows/test.yml`; sửa `install.py` smoke-test sang `--event SessionStart --silent-on-idle`; thêm unit test bảo toàn Caveman và `rules/lang-*.md`.
  - **Khối E — Đợt 3 (Hiệu năng, Context Budget & Tech Debt):**
    - `OPT-01`, `OPT-02`: Loại `py -c`/`python -c` khỏi `is_rtk_candidate_command` và rewrite trực tiếp các lệnh `git`/`cargo` phổ biến trong Rust; port Caveman JSON-RPC shrink vào 1 tiến trình Node ESM trong `tdq_mcp_launcher.mjs`.
    - `OPT-03` (theo A3): Xóa 14 tệp `hooks/scripts/*.py` và `skills/tdq-conventions/references/soul.md`; giữ `plugins/tdq-workflow-agy/scripts/` là nguồn chuẩn duy nhất kèm script đồng bộ (`sync_plugin_scripts.py`) và kiểm thử parity 0-drift sang `scripts/`.
    - `OPT-04`, `ISS-16`: Tỉa `domain-deep-workflow.md` và 4 tệp `references/*.md` (`plan-template.md`, `report-template.md`, `spec-template.md`, `qc.md`) xuống `< 75%` trần `3,500` token (`<= 2,625` token/file), cập nhật `docs/tdq/token-budget.json`, sửa `token_budget.py --kiem` báo lỗi rõ hoặc đọc khóa đóng gói trong plugin.
    - `OPT-05`, `ISS-22`: Đặt `model: flash` cho `tdq-explorer.md`, thêm `mainAgent: false` và `subagent: true` cho cả 4 `agents/*.md`, thu hẹp quyền ghi của `tdq-explorer`.
    - `OPT-06`..`OPT-11`: Cache tăng dần theo byte-offset ở `tdq_transcript.py` cho `tdq_timing.py`, bỏ phạt `rc=20` ở `state_cmd.rs`/`tdq_state.py next`, thêm `--expect-version` vào `tdq-dispatch cli`, song song hóa `T3/T4/T5` ở `tdq_simulate_verify.py`, khóa LF trong `.gitattributes` & dời `mcp_config.json.bak` ra `~/.tdq/` (`ISS-23`), cache `config.json` qua `InvocationContext` & miễn đọc `.tdq-runtime`.
    - `ISS-19`, `ISS-20`, `ISS-21`, `ISS-24`..`ISS-29`: Đồng bộ dò `archify` ở `tdq_setup_probe.mjs`, cập nhật `manifest.json`/`README.md`/`doc_lint.py` (`SKILL_LINE_LIMITS` cho 5 skill v2.0.0, bỏ `[TDQ:DOD]`), ghi rõ quy ước `${PLUGIN_ROOT}` fallback, đồng nhất `state_cmd.rs` cap `32` & `phase_history` lúc `init`, tự miễn gate LSP (chỉ cảnh báo) cho `investigate` & sửa path MCP ở `lsp_module.py`, gỡ path Claude/Codex/OpenCode khỏi script plugin, bổ sung `description:` cho 7 `lang-*.md`, sửa các ca test cũ lỗi thời (`ISS-28`, `ISS-29`) & thêm unit test Rust cho `tdq-reviewer`.
- NGOÀI phạm vi:
  - Không thực hiện `git push` lên `origin`; không chỉnh sửa nhánh `main`.
  - Không kết nối bất kỳ máy SSH nào ngoài danh sách đã chốt (`haolt`, `tunglt`, `q507`, `ollama`, `vps`, `superserver` bị cấm tuyệt đối).
  - Không xóa hoặc ghi đè luật ngôn ngữ tiếng Việt cá nhân trong `C:\Users\admin\.gemini\GEMINI.md` và không sửa nội dung gốc của `soul.md`.
  - Không chạy bộ eval opt-in (`eval_enabled` vẫn giữ nguyên chưa bật).

## 1b. Lộ trình

| Bước/phase | Chạy? | Vì sao |
|---|---|---|
| Research web | BỎ | Kiến thức Antigravity 2.0 đã có sẵn qua built-in `antigravity-guide` & `agy-customizations` |
| Interview | CÓ | Chốt 4 quyết định kiến trúc (UX cổng duyệt chat turn không popup, build binary qua SSH, xử lý 52 script trùng, mức QC `ultra`) |
| QC độc lập (agent) | CÓ | Chạy mức `ultra` với `tdq-qc-tester` + `tdq-reviewer` sau khi hoàn tất 3 đợt |

## 2. Đầu ra cụ thể

| # | Đầu ra | Đường dẫn/vị trí | Đo "xong" bằng |
|---|---|---|---|
| 1 | Rust `tdq-dispatch 2.0.0` (Windows, Linux `x86_64`, macOS `darwin-arm64`) + RTK/Guards/Timing CLI | `hooks/rust/tdq-dispatch/src/*.rs`, `plugins/tdq-workflow-agy/bin/*`, `bin/*` | `cargo test` + `cargo clippy --all-targets -- -D warnings` + `--version` trả `2.0.0` trên 3 OS |
| 2 | Node Launcher & Probe + Installer an toàn (`install.py`, 1-process Caveman ESM) | `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs`, `install.py` | Unit tests pass; `smoke_test_rust_binary` dùng `SessionStart`; zero fallback chết |
| 3 | Python CLI nâng cấp + Auto-Skill `--match` + Incremental `tdq_transcript.py` + Đồng bộ canonical | `plugins/tdq-workflow-agy/scripts/*.py`, `scripts/*.py` | `skill_inventory.py --match --json` nhận đủ `>= 36` skill AGY; `tdq_timing.py status <= 150 ms`; 0-drift parity |
| 4 | Prompts, Rules, Skills, Agents & Templates (Chat Turn Approval, Auto-Skill triggers, Budget `<75%`) | `plugins/tdq-workflow-agy/{rules,skills,agents}/`, `rules/`, `skills/`, `agents/` | `doc_lint.py` exit `0`; kiểm tra ngân sách `always-on <= 5,000 B` PASS; 4 refs `< 75%` trần |
| 5 | Dọn di sản theo A3 (`hooks/scripts/`, `skills/tdq-conventions/`) + `.gitattributes` LF | Repo root & `.gitattributes` | `hooks/scripts/` và `skills/tdq-conventions/` không còn tồn tại; `0 .pyc` |
| 6 | Kiến trúc `manifest.json`, `token-budget.json`, `docs/architecture/` & CI Parity | `docs/architecture/manifest.json`, `docs/tdq/token-budget.json`, `.github/workflows/*.yml`, `pytest.ini` | `tdq_archify.py verify` & `token_budget.py --kiem` exit `0`; `pytest` ở root `0` collection errors |
| 7 | Bộ kiểm thử hành vi (`red -> green`) & Parity/Cross-platform Simulate | Bộ kiểm thử tự động & `plugins/tdq-workflow-agy/scripts/tdq_simulate_verify.py` | Toàn bộ `pytest` + `agy plugin validate --strict` + `tdq_simulate_verify.py` (Win + `nuc` + `mbair`) PASS |
| 8 | Bản cài local & QC độc lập mức `ultra` | `~/.gemini/config/plugins/tdq-workflow-agy`, `docs/tdq/qc/<slug>.md`, `docs/tdq/reports/<slug>.md` | Cài local bảo toàn Caveman `mcp_config.json`; `tdq-qc-tester` + `tdq-reviewer` PASS `0` lỗi P0/P1 |

## 2b. Ranh giới module

| Module | Vùng file | Phụ thuộc module | Đầu ra §2 nào <!-- i18n-allow: canonical spec section names --> |
|---|---|---|---|
| M1: Rust Hook & CLI Core | `hooks/rust/tdq-dispatch/**`, `plugins/tdq-workflow-agy/bin/**`, `bin/**`, `plugins/tdq-workflow-agy/hooks.json` | không | 1 |
| M2: Node Launcher, Probe & Installer | `plugins/tdq-workflow-agy/scripts/tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs`, `caveman_config.py`, `install.py` | M1 | 2 |
| M3: Python CLI, Policy & Auto-Skill | `plugins/tdq-workflow-agy/scripts/*.py` (chỉ Python), `plugins/tdq-workflow-agy/scripts/defaults/**`, `scripts/` | M1 | 3 |
| M4: AGY Prompts, Skills, Rules & Agents | `plugins/tdq-workflow-agy/{rules,skills,agents,manifest.json,README.md}`, `rules/`, `skills/`, `agents/`, `README.md` | M3 | 4 |
| M5: Repo Hygiene, Budget & Archify | `.gitattributes`, `docs/architecture/**`, `docs/tdq/token-budget.json`, gỡ `hooks/scripts/` & `skills/tdq-conventions/` | M3, M4 | 5, 6 |
| M6: Tests, Parity & CI | `tests/**`, `pytest.ini`, `.github/workflows/{test,build-rust-hooks}.yml` | M1, M2, M3, M4, M5 | 7, 8 |

## 2c. Luồng hoạt động & Sơ đồ kiến trúc

```mermaid
sequenceDiagram
    autonumber
    actor User as Người dùng
    participant Agent as Antigravity Agent
    participant AutoSkill as skill_inventory --match
    participant Rust as tdq-dispatch 2.0.0
    participant Chat as Chat Turn Duyệt (0 Popup)

    User->>Agent: Gửi yêu cầu công việc
    Agent->>AutoSkill: Quét 4 gốc AGY & chấm điểm skill liên quan
    AutoSkill-->>Agent: Trả top skill + gợi ý nạp SKILL.md
    Agent->>Rust: Chạy PreToolUse / Stop / cli (0.01s, RTK & Guard thống nhất)
    Rust-->>Agent: Allow / Deny chính xác (miễn subagent, giữ nguyên $env & 2>&1)
    Agent->>Chat: In đủ Spec/Plan/Report + link file:/// + lựa chọn duyệt rồi DỪNG
    User->>Agent: Nhắn duyệt hoặc yêu cầu chỉnh sửa thẳng trên chat
    Agent->>Rust: Ghi tdq_state.py approve và chuyển bước tiếp theo
```

Cơ chế hiện tại vs Sau update — bản trực quan chính nằm tại [Archify BA preview](file:///c:/Users/admin/Documents/Projects/TDQ-Workflow-Antigravity/docs/tdq/spec/2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2-preview.html), bảng dưới chỉ tóm tắt đối chiếu nhanh:

| Khía cạnh | Hiện trạng (Trước) | Thiết kế mới (Sau) |
|---|---|---|
| Luồng duyệt Spec/Plan/Report | In sơ hoặc gọi `ask_question` làm popup che mất nội dung trên khung chat | Chat Turn Duyệt (0 popup): luôn in đủ nội dung + link + lựa chọn thẳng ra chat và dừng chờ user trả lời |
| Phát hiện & kích hoạt Skill | `skill_inventory.py` quét `~/.claude/*`, thiếu 16 built-in skills và không có `--match` | Quét đủ 4 gốc AGY (lọc enabled plugins), `--match` xếp hạng tự động + `description:` chuẩn AGY 2.0 |
| Độ an toàn & tốc độ Hook/CLI | Binary Linux/macOS kẹt `0.111.0`, RTK gãy `$env:`/`2>&1`, `Stop` chặn nhầm subagent, `tdq_timing` `2.1s` | 3-OS `2.0.0` (test qua SSH `ubuntu-100-95`/`nuc`/`mbair`), Rust direct rewrite + `tdq_timing <= 150 ms` |
| Kiến trúc mã nguồn & Tài liệu | 52 script nhân bản thủ công, 14 file chết `hooks/scripts/`, 17 link gãy, 4 refs `95–99%` trần | `plugins/.../scripts/` là Single Source of Truth + test parity 0-drift, refs `<75%` trần, 0 link gãy |

## 3. Cách tiếp cận & lý do

- Chọn:
  1. **Plain Chat Turn Approval UX (A1 chốt lại):** Loại bỏ hoàn toàn popup `ask_question` tại các cổng duyệt tài liệu dài (`spec`, `plan`, `quick`, `commit`/Report). Agent luôn in đầy đủ tóm tắt + link `file:///` + các lựa chọn duyệt ngay trong tin nhắn chat cuối turn để người dùng đọc trọn vẹn và phản hồi trực tiếp; `ask_question` chỉ giữ lại cho câu hỏi interview / làm rõ ngắn.
  2. **Build & Simulate chéo qua SSH (A2):** Build `linux-x86_64` trên `ubuntu-100-95` (GLIBC `2.39` tương thích rộng, có `cargo 1.100.0`) và simulate-test trên `nuc` (có `node v22.22.1`); build + simulate `darwin-arm64` trực tiếp trên `mbair`; kèm `--version` gate trong `install.py` và CI.
  3. **Canonical Plugin Scripts + Parity Sync (A3):** Lấy `plugins/tdq-workflow-agy/scripts/` làm nguồn chuẩn duy nhất (Single Source of Truth), xóa 14 `hooks/scripts/*.py` và `skills/tdq-conventions/`, giữ `scripts/` được đồng bộ tự động và khóa 0-drift bằng kiểm thử parity tự động để bảo toàn 100% tương thích 2,935 ca kiểm thử và đường dẫn lệnh quen thuộc.
  4. **Auto-Skill Engine đa gốc & Trọng số:** Kết hợp discovery theo đặc tả AGY 2.0 (`builtin` + `enabled plugins` + `user config` + `workspace`) với `--match` đa tín hiệu (tên skill, YAML `description`, từ khóa hành động không dấu, đuôi file chạm) và không vượt quá `always-on <= 5,000 B`.
  5. **Hợp nhất Runtime Rust & Node 1 tiến trình:** Rewrite trực tiếp các lệnh `git`/`cargo` đơn thuần ngay trong Rust (tránh spawn `rtk.exe`), hợp nhất Caveman JSON-RPC shrink vào Node ESM trong `tdq_mcp_launcher.mjs`, và cache tăng dần JSONL ở `tdq_transcript.py`.
- Đã loại:
  - Dùng popup `ask_question` hoặc tách 2 lượt thủ công (`Lượt 1 show -> User nhắn lại -> Lượt 2 popup`) cho các cổng duyệt — vì làm tăng thao tác thừa và dễ khiến giao diện che khuất tài liệu; người dùng đã chốt đổi hẳn sang **Chat Turn Duyệt** ngay một lượt.
  - Sửa `pytest.ini` để bỏ hẳn `scripts/` ngay lập tức — vì A3 giữ parity `plugins/.../scripts/` ↔ `scripts/` nhằm tránh phá vỡ đường dẫn tham chiếu trong hàng loạt test và `STATE.md`/`workinglog` cũ.
  - Tự sửa lỗi Linux/macOS bằng cách chỉ trông chờ GitHub Actions — vì có sẵn máy SSH Linux/macOS online theo quyết định A2 của người dùng.

## 3b. Năng lực & công cụ

| Skill | Nguồn | Phán quyết | Dùng ở đâu / Lý do loại |
|---|---|---|---|
| `tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report` | plugin:tdq-workflow-agy | NỀN | Khung quy trình Deep Path và chuẩn tài liệu/kiểm toán |
| `agy-customizations` | built-in | DÙNG | Chuẩn cấu trúc YAML frontmatter skills/rules/agents Antigravity 2.0 |
| `antigravity-guide` | built-in | DÙNG | Chuẩn hooks, CLI `agy`, progressive disclosure và plugin validation |
| `tdq-explorer` | plugin:tdq-workflow-agy | DÙNG | Khảo sát song song các vùng chạm sâu trước khi lập Plan |
| `tdq-implementer` | plugin:tdq-workflow-agy | DÙNG | Thực thi các module độc lập (`M1`–`M6`) qua `Workspace: branch` |
| `tdq-qc-tester`, `tdq-reviewer` | plugin:tdq-workflow-agy | DÙNG | Kiểm thử độc lập và phản biện Red-Team ở phase QC (`ultra`) |
| Đã xét 29 skill khác | user/plugin/built-in | KHÔNG | khác lĩnh vực |

## 3c. Giải thuật & Xử lý cốt lõi

- **Từng bước giải thuật (Step-by-step Execution Logic):**
  1. **Plain Chat Turn Approval Gate & `doc_lint.py` Check:**
     - Ở mọi cổng duyệt (`spec`, `plan`, `quick`, `commit`/Report): chuẩn hóa khối tóm tắt có cấu trúc (`Trước → Sau → Kết quả`, bảng mục tiêu/task/QC, link `[basename](file:///...)` và danh sách lựa chọn duyệt), in thẳng thành tin nhắn chat cuối turn và **dừng hoàn toàn** (`0` lời gọi `ask_question`).
     - Khi người dùng nhắn duyệt trong chat (hoặc góp ý chỉnh sửa), agent gọi `tdq_state.py approve <target> --by "<user_msg>"` (hoặc chỉnh theo góp ý rồi in lại) và đi tiếp; `ask_question` chỉ được phép gọi ở các bước interview / phân giải mơ hồ ngắn khi chưa trình bày Spec/Plan/Report.
     - Trong `doc_lint.py`, thêm rule cơ học quét `skills/**/SKILL.md` và `rules/*.md`: từ chối `AskUserQuestion`, từ chối chỉ thị dùng `ask_question` tại các bước duyệt Spec/Plan/Quick/Report, và kiểm tra mọi cổng duyệt đều bắt buộc in tóm tắt + clickable link ra chat.
  2. **Auto-Skill Discovery & Weighted `--match` (`skill_inventory.py`):**
     - Pha 1 (Discovery): Đọc đồng thời (a) `~/.gemini/antigravity/builtin/skills/*/SKILL.md` (`source=builtin`), (b) `~/.gemini/config/plugins/<id>/skills/*/SKILL.md` lọc theo danh sách `enabled` từ `agy plugin list --json` hoặc `~/.gemini/config/plugins/*.json` fallback (`source=plugin:<id>`), (c) `~/.gemini/config/skills/*/SKILL.md` (`source=user`), (d) `<project>/{.agents,.agent,_agents,_agent}/skills/*/SKILL.md` (`source=workspace`). Giữ chế độ fallback đọc `--claude-dir` khi test truyền tường minh tham số cũ.
     - Pha 2 (Weighted Match): Chuẩn hóa văn bản truy vấn + danh sách `--files` (bỏ dấu tiếng Việt qua Unicode NFD, tách token, trích phần mở rộng tệp như `.html`, `.css`, `.py`, `.rs`, `.sql`). Mỗi skill được chấm điểm theo công thức $Score = 3 \cdot |Q \cap Name| + 2 \cdot |Q \cap Triggers| + 1 \cdot |Q \cap DescTokens| + FileBonus$; loại skill đã `NỀN` trừ khi được gọi đích danh; trả Top-$N$ kèm lý do khớp (`matched_terms`, `activation_hint`) ở dạng JSON hoặc bảng gọn.
  3. **Rust Hook & CLI Pipeline (`tdq-dispatch 2.0.0`):**
     - `try_rtk_rewrite`: Trước khi tách chuỗi lệnh tại `;`/`&&`/`&`, bảo toàn nguyên vẹn token trong nháy đơn/đôi và không cắt `&` khi đứng cạnh redirect file descriptor (`2>&1`, `1>&2`, `&>`, `&>>`). Bỏ qua sớm nếu chuỗi chứa `$env:`, `[Environment]::`, `Set-Variable`, hoặc `py -c`/`python -c`. Các mẫu phổ biến (`git status/diff/log/branch`, `cargo test/check/clippy/build`) được rewrite trực tiếp trong Rust bằng lookup/prefix builder $O(L)$ thay vì spawn `rtk.exe rewrite`.
     - `Stop --deep-only`: Đọc JSON input kiểm tra `detect_subagent_role(&input)` — nếu là subagent (`tdq-reviewer`, `tdq-explorer`, `tdq-qc-tester`, `tdq-implementer`, v.v.) thì miễn chặn ngay. Ở turn cha, chấp nhận cả marker `[>]` lẫn `[~]` gắn với subagent/background task đang chạy thay vì trả `[TDQ:UNFINISHED]`.
     - `mcp_guard_v2` & `shell_guard_v2` & `edit_guard_v2` & `SessionStart`: Đọc gộp `~/.tdq/mcp-policy.json` và `<project>/docs/tdq/mcp-policy.json` (ưu tiên `deny` > `allow` cục bộ > `default` bundled), tách `"type"` ra khỏi `V2_READ_WORDS` (chỉ giữ `"type_hierarchy"`), gọi `cong_dang_cho` + `p1_zero_downgrade` cho shell mutator và phân tích token đầu lệnh thay vì `!low.contains("tdq_state.py")`, strip prefix `\\?\` và mở `.txt` dưới `docs/tdq/artifacts/<slug>/`, đọc `phase_key_str` ở `SessionStart` để không sót `quick`, thêm `--expect-version <v>` ở `cli` và dùng `InvocationContext` cache `config.json`.
  4. **Incremental Transcript Cache (`tdq_transcript.py`) & 1-Process Caveman Node ESM (`tdq_mcp_launcher.mjs`):**
     - Lưu state cache theo `(path, inode/dev, size, mtime_ns, last_offset, partial_stats)`: lần chạy sau chỉ `seek(last_offset)` và parse các dòng mới thêm thay vì đọc lại `~84 MB` JSONL từ đầu; nếu file bị cắt ngắn (`size < last_offset`) thì tự reset về `0`.
     - Khi chạy dưới chế độ `caveman-npx`, `tdq_mcp_launcher.mjs` thực thi shrink prompt/response JSON-RPC trực tiếp trong stream `stdout`/`stdin` của child server (và chạy thẳng `npx-cli.js` bằng `process.execPath` sau khi kiểm chặt metacharacter) — bỏ hoàn toàn chuỗi trung gian `python3.cmd -> python -> cmd.exe`.
- **Độ phức tạp tính toán:**
  - Thời gian (Time Complexity): Auto-Skill `--match` đạt $O(S \cdot (|Q| + |D|))$ với $S \approx 36\text{–}60$ skill (`< 25 ms`); Incremental `tdq_transcript.py` đạt $O(\Delta B)$ theo số byte phát sinh mới thay vì $O(N)$ toàn bộ `~84 MB` (`< 150 ms` warm); `try_rtk_rewrite` trực tiếp trong Rust đạt $O(L)$ (`< 10 ms`).
  - Không gian (Space Complexity): Auto-Skill và Transcript Cache chỉ giữ metadata tóm tắt trong RAM $O(S + K)$ (`< 5 MB`), không nạp toàn bộ transcript `84 MB` vào bộ nhớ.
- **Các ca góc hiểm (Edge Cases & Defensive Handling):**
  - **SSH offline hoặc `agy plugin list` hỏng:** Nếu `agy CLI` không chạy trong sandbox test, `skill_inventory.py` fallback đọc `~/.gemini/config/plugins/*.json` / trạng thái bật-tắt an toàn; nếu SSH tạm mất kết nối lúc chạy lại QC, dùng `tdq_state.py lech add` ghi nhận và đối chiếu artifact từ `.github/workflows/build-rust-hooks.yml`.
  - **Truncate / Rotate transcript hoặc đổi máy Windows/Unix:** Nếu `file.stat().st_size < cached_offset` hoặc `inode` đổi, `tdq_transcript.py` bỏ cache cũ đọc lại từ byte `0`; bỏ dòng JSON nửa chừng ở cuối file đang ghi dở.
  - **PowerShell quoting & `cmd.exe` metacharacter:** Reject sớm mọi đối số chứa ký tự điều hướng shell không hợp lệ ở `tdq_mcp_launcher.mjs` và ưu tiên spawn trực tiếp `node` binary không qua shell.
  - **Mất backup `mcp_config.json.bak` khi cập nhật plugin:** `_copy_tree` trong `install.py` bảo vệ cấu hình user và dời bản sao lưu sang `~/.tdq/caveman-mcp-config.bak.json` nên cài đè `--skip-caveman` hay nâng cấp version không làm mất trạng thái gốc.

## 3d. Mental Model cho Fresher Dev

- **Ẩn dụ trực quan (Analogy):** Hãy hình dung hệ thống như **một trạm kiểm soát sân bay nâng cấp**: trước đây có hai nhân viên giữ hai cuốn sổ khác nhau (`mcp_policy.py` vs Rust v2), loa thông báo tự động bật câu hỏi trước khi đưa tờ thông tin cho khách (`ask_question` che Spec), và nhân viên check-in chỉ tìm thẻ trong ví cũ (`~/.claude`) thay vì giá thẻ mới (`~/.gemini`). Đợt sửa này hợp nhất về 1 cuốn sổ duy nhất, đặt tờ thông tin lên bàn trước rồi lượt sau mới hỏi khách ký duyệt, lắp máy quét vân tay tăng tốc ở cổng (`tdq-dispatch` & incremental cache), và gắn bảng chỉ dẫn thông minh tự tìm đúng bộ đồ nghề (`Auto-Skill`).
- **Thuật ngữ dự án (Glossary):**
  - `Single Source of Truth (SSOT)`: `plugins/tdq-workflow-agy/scripts/` là bản gốc duy nhất để chỉnh sửa script; thư mục `scripts/` ở root được đồng bộ tự động và khóa parity 0-drift.
  - `Plain Chat Turn Approval`: Quy tắc trình bày đầy đủ tài liệu (`spec`, `plan`, `quick`, `commit`/Report) kèm link `file:///` và lựa chọn duyệt ngay trong tin nhắn chat thường (tuyệt đối không mở popup `ask_question`), tránh bị giao diện che khuất nội dung.
  - `Auto-Skill Detection`: Cơ chế quét đủ 4 gốc Antigravity và chấm điểm độ khớp (`--match`) để Agent tự phát hiện, kích hoạt đúng skill chuyên môn trước khi bắt đầu công việc.
  - `Incremental Byte-Offset Cache`: Kỹ thuật chỉ đọc phần dữ liệu mới ghi thêm từ vị trí byte cuối cùng của file nhật ký JSONL thay vì đọc lại từ đầu.

## 4. Yêu cầu bắt buộc

- Log service bật mặc định (`TDQ_LOG=0` để tắt): mọi thay đổi runtime trong Rust (`tdq-dispatch`), Python (`plugins/tdq-workflow-agy/scripts/*.py`) và Node (`tdq_mcp_launcher.mjs`, `tdq_setup_probe.mjs`, `install.py`) phải in log có timestamp ISO-8601 ra `stderr` (không làm bẩn `stdout` JSON/hook output).
- Không placeholder, không TODO stub; eval opt-in chỉ chạy khi người dùng yêu cầu và đồng ý (`eval_enabled` giữ nguyên chưa kích hoạt).
- Mỗi thành phần (`M1`–`M6`) đều có unit test / integration test theo quy trình `red -> green`, chạy được bằng lệnh tái lập rõ ràng.
- Tuân thủ 5 nguyên tắc SOLID, giữ hàm `<= 50` LOC, bảo toàn lớp kiến trúc sạch và bám các rule ngôn ngữ trong `rules/lang-*.md` (Rust, Python, JS/TS).

## 5. Ràng buộc & rủi ro

Ràng buộc kiến trúc phải giữ (chép từ `docs/kien-truc.md`):
- "`hooks/` được gọi `scripts/`; `scripts/` **không** được import `hooks/`" — gỡ bỏ `hooks/scripts/*.py` theo quyết định A3, đồng thời tiếp tục giữ `scripts/` và `plugins/tdq-workflow-agy/scripts/` độc lập, không import chéo từ `hooks/`.
- "Chỉ `scripts/tdq_state.py` được ghi `docs/tdq/state.json`; mọi nơi khác chỉ đọc qua CLI." — chạm ở mọi caller mới trong Rust/Python (`tdq_state.py`, `state_cmd.rs`).
- "trình bày ngôn ngữ 3 tầng (`skills/`, `agents/`, docstring + log chuỗi máy viết TIẾNG ANH; tài liệu & lời thoại theo `doc_lang=vi`)" — chạm ở `skill_inventory.py`, `doc_lint.py`, 4 `SKILL.md` và `rules/domain-*.md`.
- "người dùng quyết `muc_qc` (`ultra`) ở analyze và bản `AGY-Native v2.0.0`: `AGENTS.md <= 2,500 B`, `always-on <= 5,000 B`, `hooks.json <= 5` entries trên 3 events `{SessionStart, PreToolUse, Stop}`, `5` skills, `4` agents với `tdq-reviewer.md` chỉ đọc" — chạm ở `M4` và `M6` (khóa ngân sách v2.0.0, `tdq-deep/SKILL.md` giữ cụm `tdq_timing.py status`, `tdq-qc-report/SKILL.md` giữ cụm `tdq-qc-tester`).

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| Thêm hướng dẫn Chat Turn Approval & Auto-Skill làm phình `AGENTS.md` > `2,500 B` hoặc `always-on` > `5,000 B` | Đỏ cổng kiểm ngân sách `always-on`, tăng tải mỗi turn | Đo byte tự động sau mọi lần sửa prompt; cô đọng câu từ, giữ khoảng trống `>= 500 B` dưới trần |
| Máy SSH Linux/macOS tạm offline hoặc GLIBC lệch khi chạy build/simulate | Không hoàn tất `ISS-01` trên đủ 3 OS | Đã đo trước SSH live (`ubuntu-100-95` GLIBC `2.39` → `nuc` `2.43`, `mbair` Darwin `arm64`); nếu sự cố đột xuất thì `lech add` + chạy workflow `.github/workflows/build-rust-hooks.yml` |
| Xóa `hooks/scripts/` & `skills/tdq-conventions/` làm gãy các test cũ còn import trực tiếp | Đỏ hàng loạt bài kiểm ở `tests/` | Kiểm tra grep toàn bộ `tests/` trước khi xóa, cập nhật import qua `plugins/tdq-workflow-agy/scripts/` hoặc `scripts/` đã đồng bộ theo A3 |
| Git Windows tự đổi CRLF làm lệch hash giữa `scripts/`, `plugins/.../scripts/` và local install | Sai SHA-256, `archify` hoặc test parity báo lệch giả | Khóa `text eol=lf` trong `.gitattributes` (trừ binary `.exe`/non-Win) và chuẩn hóa LF trong `sync_plugin_scripts.py` |
| Thay đổi `install.py` ghi đè mất `mcp_config.json` đang bọc Caveman của người dùng | Hỏng MCP cục bộ sau khi cài lại plugin | Sao lưu ra `~/.tdq/caveman-mcp-config.bak.json`, ngoại trừ `.bak` khỏi `_copy_tree` và viết test regression riêng cho `install.py` |

## 6. QC & Definition of Done

| # | Hạng mục kiểm | Điều kiện PASS | Đo trước | Dự phòng nếu trượt |
|---|---|---|---|---|
| Q1 | Rust `tdq-dispatch 2.0.0` đa nền tảng (`ISS-01`) | Build sạch & `cargo test` + `cargo clippy --all-targets -- -D warnings` pass ở Win, Linux (`ubuntu-100-95`), macOS (`mbair`); cả 3 binary trong `plugins/tdq-workflow-agy/bin/` và `bin/` in `2.0.0` | Windows `.exe` = `2.0.0`; `darwin-arm64` & `linux-x86_64` & `bin/tdq-dispatch.exe` = `0.111.0` | `lech add` + phát hành qua `.github/workflows/build-rust-hooks.yml` CI artifacts nếu 1 máy SSH mất mạng |
| Q2 | An toàn & tốc độ RTK (`ISS-03`, `OPT-01`) | `$env:FOO="a b"; git diff` giữ nguyên ngoặc kép; `ls -Force 2>&1` không đổi; `py -3 -c` `<= 15 ms`; `git diff`/`cargo` đơn giản `<= 15 ms` | `py -3 -c` `42.79 ms`; `git diff` `55.46 ms`; `echo` thuần Rust `7.81 ms`; `2>&1` bị rewrite sai | Nếu một mẫu shell hiếm còn lệ thuộc `rtk.exe`, fallback an toàn sang bỏ rewrite lệnh đó và log lý do |
| Q3 | Runtime Hooks Parity (`ISS-06..ISS-10`, `OPT-11`) | `Stop` miễn subagent (`detect_subagent_role`) & `[~]`/`[>]`; `hooks.json` bỏ `--profile guided` & khớp MCP write-tier; `mcp_guard_v2` đọc `docs/tdq/mcp-policy.json` & map `type_text` = `Write`; `shell_guard_v2` chặn `# tdq_state.py` bypass; `edit_guard_v2` mở `.txt` + `\\?\`; `SessionStart` nhận `quick` | `Stop` chặn sống `tdq-reviewer` & turn chờ; `hooks.json` ép `guided`; `type_text` xếp `Read`; `# tdq_state.py` lọt qua guard | Nếu biểu thức regex matcher của host hạn chế ký tự, liệt kê rõ từng tiền tố write tool được hỗ trợ |
| Q4 | Plain Chat Turn Approval UX (`ISS-04`, A1) | `AGENTS.md`, `domain-deep-workflow.md`, 4 `SKILL.md`, `report-template.md` quy định duyệt bằng chat turn (in đủ tóm tắt + link + lựa chọn, `0` popup `ask_question` ở cổng duyệt); `0` chữ `AskUserQuestion`; `doc_lint.py` exit `0` + bắt lỗi cơ học | `tdq-deep:22` bỏ in tóm tắt; `report-template:48` còn `AskUserQuestion`; cổng duyệt gọi `ask_question` che nội dung | Nếu câu chữ làm `tdq-spec`/`tdq-plan` vượt line cap, nâng `SKILL_LINE_LIMITS` trong `doc_lint.py` thay vì nén luật |
| Q5 | Auto-Skill Detection & Activation | `skill_inventory.py --json` liệt kê `>= 36` skill AGY (16 built-in + 20 plugin enabled); `--match` trả đúng Top-3 trên tập test ngữ cảnh tiếng Việt/Anh & file extensions; 5 `SKILL.md` + 3 `domain-*.md` có YAML `description:` tối ưu | `skill_inventory.py` trả `0` built-in AGY (chỉ quét `~/.claude/*`), chưa có cờ `--match` | Nếu môi trường CI không cài `agy` CLI, fallback đọc JSON plugin manifest trong `~/.gemini/config/plugins/` |
| Q6 | Prompt, Reference & Token Budget (`OPT-04`, `ISS-16`, `ISS-13`, `ISS-20`) | `AGENTS.md <= 2,500 B`; `always-on <= 5,000 B`; 4 `references/*.md` đạt `<= 2,625` token (`< 75%` trần `3,500`); `token_budget.py --kiem` exit `0` ở cả repo & plugin; `0` link Markdown gãy | `AGENTS.md` `2,238 B`; `always-on` `3,167 B`; 4 refs `3,344–3,465` token (`95.5–99%`); `17` link gãy | Nếu 1 mẫu reference vượt nhẹ `75%` (`2,625`), tách ví dụ phụ sang section tóm tắt ở `SKILL.md` hoặc tỉa trùng lặp |
| Q7 | Canonical Scripts & 0-Drift (`OPT-03`, A3, `ISS-05`, `OPT-10`) | `0` tệp còn trong `hooks/scripts/` và `skills/tdq-conventions/`; kiểm thử parity báo PASS (`0` drift giữa `plugins/tdq-workflow-agy/scripts/` và `scripts/`); LF khóa trên text files; `0 .pyc` trong plugin & local | `14` tệp thừa ở `hooks/scripts/`; `skills/tdq-conventions/` còn tồn tại; `11` file CRLF lệch hash | Nếu phát hiện script dev thuần không cần trong plugin, loại khỏi whitelist của parity check và ghi rõ danh sách |
| Q8 | Installer, Node Launcher & Caveman ESM (`ISS-02`, `ISS-11`, `ISS-18`, `ISS-23`, `OPT-02`) | `install.py` sạch fallback chết & smoke-test `SessionStart` PASS; backup Caveman an toàn qua `~/.tdq/`; `tdq_mcp_launcher.mjs` lọc metacharacter & shrink Caveman JSON-RPC bằng Node ESM không qua `python`/`cmd.exe` | `install.py` trỏ 2 tệp đã xóa & test `PostInvocation`; Caveman qua chuỗi 5–6 tiến trình | Nếu `npx` thiếu `npx-cli.js` trên một bản Node hiếm, fallback gọi `ComSpec` đã escape + strict reject metacharacter |
| Q9 | Hiệu năng CLI & Tooling (`OPT-06`..`OPT-09`) | Warm `tdq_timing.py status` `<= 150 ms` trên transcript sống `~84 MB`; `tdq_state.py next` `<= 210 ms` (không `rc=20`); `tdq-dispatch cli --expect-version 2.0.0` chạy 1 lần; `tdq_simulate_verify.py <= 5.0 s` | `tdq_timing.py status` `2,118 ms` (`3,513 ms` cache); `tdq_state.py next` `284 ms`; `simulate_verify` `7.86 s` | Nếu transcript sống phình > `200 MB` làm delta vượt `150 ms`, ghi `lech add` nhưng vẫn đảm bảo delta `< 150 ms` khi ổn định |
| Q10 | Archify Manifest & Setup Probe (`ISS-12`, `ISS-19`) | `docs/architecture/manifest.json` có `0` file mất & `tdq_archify.py verify` PASS `current`; `tdq_setup_probe.mjs` khớp kết quả `archify_delivery.py` | `manifest.json` giữ `262` file `v0.111.0` (`99` tệp đã xóa); `probe` báo `archify: not_found` ở T1 | Nếu cấu trúc folder thay đổi cuối sóng implement, chạy lại `tdq_archify.py sync-master` sau commit-prep |
| Q11 | Full Suite, CI Parity & 3-OS Simulate (`ISS-17`, `ISS-28`, `ISS-29`, A2) | Chạy `pytest` ở repo root đạt `0` collection error và 100% pass; `agy plugin validate --strict` `0` findings; `tdq_simulate_verify.py` PASS trên Windows + `nuc` (Linux) + `mbair` (macOS); CI `test.yml` chạy `cargo test` + `clippy` | `pytest` ở root lỗi `20` collection errors; `test.yml` thiếu Rust gate; simulate chỉ chạy trên Windows | Nếu 1 test lệ thuộc tool hệ thống đặc thù vắng trên SSH Linux, dùng `skip` có lý do rõ cho case OS-specific đó |
| Q12 | QC Độc lập mức `ultra` (A4) | `tdq-qc-tester` xác nhận toàn bộ kết quả test + bản cài local; `tdq-reviewer` Red-Team PASS với `0` lỗi P0/P1 còn mở | Trạng thái tiền nhiệm còn `3` P0, `15` P1, `11` P2 trong báo cáo `2026-11-29-2312` | Mọi phát hiện P0/P1 từ Red-Team quay lại vòng sửa và chạy lại QC trước khi lập Report |

Mỗi dòng truy về hành vi nghiệp vụ hoặc luồng cũ phải giữ; test đỏ trước.

DoD: Toàn bộ `Q1`–`Q12` đạt `PASS`, `29` Issues và `11` OPT cùng Plain Chat Turn Approval UX và Auto-Skill Detection được khóa bằng test `red -> green`, bản cài local hoạt động sạch `0 .pyc`, `git status` không có rác ngoài phạm vi và đạt phê duyệt QC `ultra`.

## 7. Câu hỏi còn mở

(Trống — toàn bộ quyết định đã chốt ở phase analyze.)
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-2353-xu-ly-3-dot-va-auto-skill-v2-preview.manifest.json -->
<!-- manifest_digest: 90618686925079d2c5e8165e6a3233cbbad9d69f0753332c38467cd327b0a4a5 -->
<!-- tdq-archify-binding:end -->