# Shard 1 Audit — Pha 0, Pha 1, Pha 2, Context Budget & Repo/Plugin Parity (`v2.7.0`, `dev@fef3b905`)

## Digest

Kiểm toán đọc-chỉ `dev@fef3b905` cho thấy lõi hook O(1) (`SessionStart --silent-on-idle` `2 B` idle / `223 B` active) và vá M2 (`stop_streak.rs`) đã ổn, nhưng còn **12 vấn đề** ở Pha 0–2, ngân sách token và parity:
1. **`tdq domains route` lệch tuyến (HIGH):** Từ đơn `"nhung"` (`hardware-iot.json:40`) đụng đồng âm bỏ dấu `"những"` trên prompt Brief gốc (`score=2`), còn `"research"` chỉ ở `aliases` nên `"resreach"` lẫn `"research"` rớt `code-build`.
2. **`doc_lint.py:1342` sập Python 3.9.6 macOS (HIGH):** Thiếu `from __future__ import annotations` với `str | None` (cùng 5 script khác) ném `TypeError` trên `/usr/bin/python3`.
3. **Phình ngữ cảnh Pha 1 `59.6 KB` / `17.8k` tok (HIGH):** `tdq-deep/SKILL.md` (`8,233 B` / `53` dòng) lọt khe `R13` (`token_budget.py` chỉ khóa `references/`); `ch/4` đếm hụt tới `2.19×` bảng tiếng Việt.
4. **`[TDQ:MEM]` & `DELEGATE_EXIT=20` (MEDIUM):** `cli/mod.rs` bỏ sót `"memory"`; `project-memory.json` bị mục `v2.6.1` (`<agent-embed>`) chiếm trọn `400` ký tự digest.
5. **Drift plugin & đa nền tảng (HIGH/MEDIUM):** `tdq-dispatch-linux-x86_64` kẹt `2.4.0` (`Dec 8`), plugin cài ở `~/.gemini/config/plugins/` dính rác `turns-*.jsonl` và `hooks.json` drift Win/POSIX; `tdq-deep/SKILL.md:6` ghi `v2.6.1`, `tdq-spec/SKILL.md:14` mâu thuẫn Zone 1 (`§1`).

---

## 1. Pha 0 — `L0` Fast Path, `init`, `tdq domains route`, `tdq memory`, `SessionStart`

### 1.1 `L0` Fast Path & `tdq state init`
- **`L0` Fast Path (`Verified`, `FIXED_IN_2.7`/`PARTIAL`):** Khi `state.json` rỗng hoặc `phase == "idle"`, `SessionStart --silent-on-idle` trả `{}` (`2 B` — `hooks/rust/tdq-dispatch/src/events/session_start.rs:422-434`) và `PreToolUse --edit-guard` cho phép sửa file trực tiếp (`hooks/rust/tdq-dispatch/src/events/pre_tool_use.rs:3578-3580`). Tuy nhiên `ask_question` bị chặn cứng toàn cục kể cả lúc `idle` (`pre_tool_use.rs:2673-2679`), và `AGENTS.md` (`2,120 B`) + danh mục 5 skill frontmatter (`824 B`) luôn tải ở tầng host.
- **`tdq state init` (`Verified`, `FIXED_IN_2.7`):** Rust `state_cmd.rs:2219-2503` đã xử lý `cong_lsp_init_rs` trực tiếp bằng `lsp_detect_modules` (không còn `DELEGATE_EXIT=20`), tự miễn LSP khi `work_kind == "investigate"` (`state_cmd.rs:2243-2246`) và in `[TDQ:MEM]` khi không có `--json` (`state_cmd.rs:2497-2501`), khớp logic Python `scripts/tdq_state.py:4304-4340`.

### 1.2 `tdq domains route` — Giải phẫu lỗi định tuyến tiếng Việt & typo `"resreach"`
Kiểm chứng song song Rust (`hooks/rust/tdq-dispatch/src/cli/scanners.rs`) và Python (`scripts/tdq_domains.py`) trên prompt gốc tại `docs/tdq/brief/2026-12-14-1203-audit-tdq-phases.md:7` cho thấy **3 nguyên nhân gốc**:
1. **Va chạm đồng âm sau bỏ dấu (`hardware-iot` cướp `deep-research`, `HIGH`, `ACTIVE`):** Trong toàn bộ 12 pack (`scripts/defaults/domains/*.json`), **`scripts/defaults/domains/hardware-iot.json:40` là pack DUY NHẤT chứa từ đơn trong `keywords_vi_ascii` (`"nhung"` = nhúng)**. Hàm `fold_vietnamese_ascii` (`scanners.rs:768-794`) và `bo_dau` (`tdq_domains.py:334-343`) bỏ toàn bộ dấu trước khi so khớp, biến từ định lượng phổ biến **"những"** (xuất hiện 2 lần trong prompt Brief: `"những tất cả issue"`, `"những chuẩn gì"`) thành `"nhung"`, chấm `hardware-iot` `score=2` trong khi 11 pack còn lại `score=0` — **bẻ lái một yêu cầu kiểm toán nghiên cứu sang `hardware-iot` (`Robotics, Embedded Firmware and IoT Safety Systems`)**.
2. **Bỏ sót `aliases` & thiếu fuzzy typo (`code-build` fallback, `HIGH`, `ACTIVE`):** Thực nghiệm chạy `tdq-dispatch-darwin-arm64 tdq domains route` trên prompt `"research chuan cho tung phase"` và `"resreach chuan cho tung phase"` đều trả `code-build (no_keyword_match_fallback)` với `deep-research = 0`. Nguyên nhân: `scripts/defaults/domains/deep-research.json:4,14-41` chỉ đặt `"research"` trong `aliases`, còn `keywords_en` chỉ có cụm 2 từ `"deep research"`, và `extract_pack_keywords` (`scanners.rs:1053-1071`, `tdq_domains.py:346-364`) chỉ đọc `keywords_en`/`keywords_vi_ascii` (bỏ qua `aliases`). Đồng thời `score_pack_spans` (`scanners.rs:1073-1098`, `tdq_domains.py:367-390`) so khớp token chính xác 100%, không có edit-distance cho lỗi đảo chữ `"resreach"` và thiếu từ khóa kiểm toán chung (`"scan"`, `"issue"`, `"performance"`, `"chat luong"`, `"chuan"`, `"report"`).
3. **Ghi đĩa ngoài ý muốn khi truy vấn đọc (`LOW`, `ACTIVE`):** Mỗi lần gọi `tdq domains route` đều gọi `write_runtime_probes` (`scanners.rs:1633-1663,1693`; `tdq_domains.py:919-940,951`) ghi đè `docs/tdq/.tdq-runtime/domain-probes.json` ngay cả khi chưa chạy `init`.

### 1.3 Cơ chế nạp `TDQ:MEM` & `DELEGATE_EXIT=20`
- **Omit `"memory"` trong `cli/mod.rs` (`MEDIUM`, `ACTIVE`):** `frontdoor_help_text` (`hooks/rust/tdq-dispatch/src/cli/mod.rs:70`) liệt kê `memory`, nhưng `dispatch_native_group` (`cli/mod.rs:88-115`) bỏ sót `"memory"` → trả `DELEGATE_EXIT=20`, buộc `dispatch_frontdoor` (`cli/mod.rs:163-165`, `cli/passthrough.rs:30`) spawn Python `scripts/tdq_memory.py` — dù `state_cmd.rs:815-986` đã cài đặt sẵn Rust `memory_digest_for_state` & `format_digest_items` (chỉ chạy trong `tdq state init` ở `L2498` và `tdq state next` non-brief pha `analyze|quick_analyze` ở `L1677`).
- **Nhiễm stale `v2.6.1` đầy trần `400` ký tự (`MEDIUM`, `ACTIVE`):** `tdq_memory.py:875-882` tự thu hoạch toàn bộ mục `## Đã chốt` từ `docs/kien-truc.md` vào `docs/tdq/memory/project-memory.json` (`2,084 B`). Hiện mục `mem-799a4e26` (`2026-12-13 v2.5.0 → v2.6.1`, 495 chars) đứng trước `mem-d818d4ec` (`v2.7.0`), khiến `tdq memory show --digest` (`<= 400` chars, đo thực tế `435 B`) in đúng dòng cũ **`1B+2B Widget <agent-embed>`** đã bị thay thế ở `v2.7.0` và cắt cụt toàn bộ quyết định `v2.7.0`.

### 1.4 `SessionStart` Injection (`session_start.rs` & `hooks.json`)
- `plugins/tdq-workflow-agy/hooks.json:7` gọi `--event SessionStart --silent-on-idle`, đi thẳng vào `handle_session_start_silent_on_idle` (`session_start.rs:422-457,466-468`): xuất `{}` (`2 B`) khi `idle`, hoặc đúng 1 dòng `[TDQ:NEXT] ... · hat:... · lens:...` (`223 B` đo trên `implement` hiện tại). Nhờ vậy không nạp thừa `TDQ:GON` hay `RULE_LINE`, nhưng đồng nghĩa `SessionStart` không tự nạp `[TDQ:MEM]` hay nhắc `TDQ:CONSULT`.
- Nếu gọi `SessionStart` không có `--silent-on-idle` trên trạng thái chưa sẵn sàng (`can_run_rust_session_start` false) hoặc pha `qc`/`report` (`session_start.rs:388-398`), Rust trả `RouteOutcome::DelegatePython` và `main.rs:280-296` mặc định âm thầm xuất `{}` (`v2-noop`) vì `hooks/scripts/*.py` đã bỏ từ `v2.0.0` (`docs/kien-truc.md:64`).

---

## 2. Bảng Tổng Tải Context / Token Gộp Từng Pha (`SessionStart + rules + skill + references + MEM`)

Đo trực tiếp trên `dev@fef3b905` bằng `wc -c` / Python UTF-8 byte-count, ước lượng `~chars/4` và đối chiếu bộ đếm thực (`docs/tdq/token-budget.json` / `scripts/defaults/token-budget.json`):

| Pha | `SessionStart` | `rules/*.md` (kích hoạt) | `SKILL.md` | `references/` + `agents/` liên quan | `[TDQ:MEM]` | Tổng Bytes | `~chars/4` (tok) | Thực đo kèm Lock `R13` (tok) |
|---|---|---|---|---|---|---|---|---|
| **Pha 0 (`L0` Idle)** | `2 B` (`{}`) | `2,120 B` (`AGENTS.md`) | `0 B` (+`824 B` 5-FM index) | `0 B` | `0 B` | **`2,122 B`** (`2,946 B` w/FM) | `529` (`735`) | **`529`** (`735`) |
| **Pha 0 (`Init/Route`)** | `223 B` | `4,262 B` (`AGENTS`+`deep-wf`) | `8,233 B` (`tdq-deep`) | `0 B` | `435 B` (`<=400ch`) | **`13,153 B`** | `3,256` | **`3,256`** |
| **Pha 1 (`Analyze + Interview`)** | `223 B` | `5,574 B` (`+mcp-first`) | `8,233 B` (`tdq-deep`) | `45,154 B` (`soul`, `analyze-res`, `interview`, `prod-disc`, `personas`) | `435 B` | **`59,619 B`** | `14,641` | **`17,754`** |
| **Pha 2 (`Spec + Archify BA`)** | `223 B` | `5,574 B` (`+mcp-first`) | `4,404 B` (`tdq-spec`) | `21,849 B` (`spec-tpl`, `archify-ba`, `pres-std`) | `0 B` | **`32,050 B`** | `7,768` | **`9,998`** |
| **Pha 3 (`Plan + Team/Swarm`)** | `223 B` | `5,574 B` (`+mcp-first`) | `4,152 B` (`tdq-plan`) | `27,344 B` (`plan-tpl`, `swarm-orch`, `pres-std`) | `0 B` | **`37,293 B`** | `9,079` | **`11,174`** |
| **Pha 4 (`Implement + Lang`)** | `223 B` | `5,717 B` (`+git`, `lang-py`, `lang-rs`) | `8,233 B` (`tdq-deep`) | `21,025 B` (`soul`, `build-quality`) | `0 B` | **`35,198 B`** | `8,673` | **`9,553`** |
| **Pha 5 (`QC Ultra`)** | `223 B` | `4,262 B` (`AGENTS`+`deep-wf`) | `4,224 B` (`tdq-qc-report`) | `12,325 B` (`qc`, `tdq-qc-tester`, `tdq-reviewer`) | `0 B` | **`21,034 B`** | `5,191` | **`6,217`** |
| **Pha 6 (`Report + Close`)** | `223 B` | `4,813 B` (`+git-safety`) | `4,224 B` (`tdq-qc-report`) | `18,224 B` (`report-tpl`, `pres-std`) | `0 B` | **`27,484 B`** | `6,701` | **`8,104`** |

*(Ghi chú nền host: `~/.gemini/GEMINI.md` tốn thêm `3,011 B` ngoài plugin; `lang-*.md` tổng 7 tệp là `2,650 B` nhưng tải theo glob từng đuôi file.)*

- **Hai lỗ hổng ngân sách token đã đo (`HIGH`, `ACTIVE`):**
  1. **Lọt khe trần `3,500` token ở `SKILL.md` (`scripts/token_budget.py:48-52`):** `R13` chỉ quét `skills/*/references/**/*.md`, miễn hoàn toàn `SKILL.md` vì dựa vào trần số dòng `SKILL_LINE_LIMITS` (`doc_lint.py:41-133`, `doc_lint_cmd.rs:190-207`). Do đó `skills/tdq-deep/SKILL.md` nén **8,233 B (~2,028 tok) vào chỉ 53 dòng (`155 B/dòng`)**, bằng `49%` tổng dung lượng `SKILL.md` của cả 5 skill — đồng thời `SKILL_LINE_LIMITS` vẫn giữ `9/13` khóa skill v1.x đã xóa (`tdq-intake`, `tdq-build`, `tdq-status`, `tdq-conventions`, `tdq-check-status`, `tdq-lean`, `tdq-browser-*`).
  2. **Sai số công thức `~chars/4` tới `2.19×` (`Verified`, `ACTIVE`):** Đối chiếu với `scripts/defaults/token-budget.json`, tỷ lệ thực đo dao động **`1.83–3.60 chars/token`**: `spec-template.md` (`4,320 ch` → `ch/4 = 1,080` vs **locked `2,364` tok**, `1.83 ch/tok`) và `plan-template.md` (`4,499 ch` → `ch/4 = 1,125` vs **locked `2,270` tok**, `1.98 ch/tok`) đều bị đếm thiếu hơn một nửa nếu ước lượng `chars/4`, khiến ngưỡng Pha 1 (`17,754` locked tok chưa tính `docs/kien-truc.md` `9,961 B` hay `tdq-explorer` `2,330 B`) cao hơn ~`3,100` tok so với ước tính `chars/4`.

---

## 3. Pha 1 — `analyze` & `interview`

- **Header `v2.6.1` & tham chiếu test chết (`LOW`, `ACTIVE`):** `skills/tdq-deep/SKILL.md:6` vẫn ghi `# TDQ Deep Path & Express Orchestrator (v2.6.1)` dù `tdq-config.json:2` là `"2.7.0"`. Ngoài ra `skills/tdq-deep/references/soul.md:188` trỏ lệnh tự kiểm tới `tests/test_soul_rules.py`, nhưng tệp test này **không tồn tại** trong `tests/`.
- **Two-Hat `TDQ:CONSULT`, `markdown_table`, & tải đọc Pha 1 (`MEDIUM`, `ACTIVE`):** Toàn bộ quy trình `analyze:recon` (`B0`/`B1` `LSP -> Grep -> Graphify` / `B3`) và `analyze:discovery` (`interview.md`, `product-discovery.md`, `markdown_table`, `disable_ask_question_ui=true`) đã nhất quán 0 `<agent-embed>` trên 4 bề mặt (`AGENTS.md:14`, `domain-deep-workflow.md:12`, `interview.md:9,30`, `tdq-deep/SKILL.md:35`). Tuy nhiên bắt buộc đọc 5 tệp tham chiếu ngay ở Pha 1 đẩy tải tĩnh lên `59.6 KB` (`17,754` tok) trước khi đọc bất kỳ dòng mã sản phẩm nào.
- **`Stop` `analyze_chat_turns` gating (`FIXED_IN_2.7` / `PARTIAL`):** M2 đã được vá trong `hooks/rust/tdq-dispatch/src/events/stop_streak.rs:289-308` (`has_interactive_stop_turn` không còn đếm `step_idx`/`transcript_path`/`trajectory_id`/`termination_reason` rỗng, yêu cầu `effective_prompt()` hoặc `MARKER_KEYS` như `last_assistant_message`). Thực tế phiên hiện tại trên `docs/tdq/.tdq-runtime/turn-meta-891102ae-e4b1-4d73-9fae-32ee6ab3c48d.json` ghi nhận `analyze_chat_turns: 1` (`193.0s`). Tuy nhiên khi chạy qua script/host không phát `MARKER_KEYS` trong `Stop`, `check_chat_turn_or_exemption` (`state_cmd.rs:2766-2799`, `tdq_state.py:2811-2836`) chặn cứng `set phase=spec` nếu thiếu `--no-ask-reason` + `<!-- interview-skip: ... -->`.
- **`doc_lint` R21 Brief & Crash Python 3.9.6 (`HIGH`, `ACTIVE`):**
  - **Crash `scripts/doc_lint.py:1342` trên macOS `/usr/bin/python3` (`3.9.6`):** `doc_lint.py` thiếu `from __future__ import annotations` và dùng `_SCRIPT_FLAGS_CACHE: dict[tuple[str, int, int, str | None], set[str]] = {}`, ném `TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'` ngay khi import trên `/usr/bin/python3` (`rc=1`, tương tự 5 script khác: `setup_status.py`, `tdq_lsp.py`, `tdq_setup.py`, `tdq_team.py`, `tdq_worktree_registry.py`). Bất kỳ fallback Python nào gọi `doc_lint` (kể cả `tdq_memory.py:834` và `tdq_state.py:2861`) trên môi trường bare macOS Python 3.9 sẽ sập.
  - **Cạnh biên R21 (`LOW`, `ACTIVE`):** `r21_extract_section` (`doc_lint_cmd.rs:3913-3936`, `doc_lint.py:3363-3383`) không bỏ qua fenced code block khi quét heading `#`, và `r21_concrete_items` (`doc_lint_cmd.rs:3966`, `doc_lint.py:3407`) lọc `|---` nhưng không lọc dòng dữ liệu/header bảng Markdown (`| ... |`), khác với định dạng bullet `r21_is_substantive_qa`.

---

## 4. Pha 2 — `spec`, `archify` & `doc_lint` Parity

- **Mâu thuẫn Zone 1 (`§1`) trong `tdq-spec/SKILL.md:14` (`MEDIUM`, `ACTIVE`):** `skills/tdq-spec/SKILL.md:14` vẫn yêu cầu giữ `§1` trong **Zone 1** (`> **Tóm tắt dễ hiểu:**, §1, §2c, §3d`), trái ngược trực tiếp với `skills/tdq-spec/SKILL.md:10`, `skills/tdq-spec/references/spec-template.md:3` (`Zone 2 (§1 scope boundaries, §2..§6)`) và code SDD 2.0 (`doc_lint_cmd.rs:2886-2889`, `doc_lint.py:2454-2457` đặt `R18_SPEC_SDD2_ZONE1_H2_RE = ^## (2c|3d)` khi có callout).
- **Lệch đếm từ `R16`/`R18` trên tiếng Việt (`MEDIUM`, `ACTIVE`):** Cả Rust (`doc_lint_cmd.rs:2286-2300,3121-3126`) và Python (`doc_lint.py:2173-2183,2635-2642`) đếm từ bằng `split_whitespace()`. Tiếng Việt đơn lập mỗi âm tiết cách nhau bởi khoảng trắng nên số "từ" phình `1.4×–1.7×` so với tiếng Anh: siết oan trần `<= 35` từ/câu (`R16`), `<= 120` từ callout (`R16`), `<= 60` từ/mục (`R18`), đồng thời làm loãng giả mật độ backtick `<= 3/100w`.
- **Khoảng trống kiểm chuẩn `EARS 5 mẫu` & `PRE-SPEC-UX-AUDIT` (`MEDIUM`, `ACTIVE`):**
  - `spec-template.md:30` nêu đủ 5 mẫu EARS (`Luôn / KHI / KHI ĐANG / NẾU LỖI / NƠI -> PHẢI`), nhưng `r20_check_sdd2_ears_oracle` (`doc_lint_cmd.rs:3764-3790`, `doc_lint.py:3223-3242`) chỉ áp `R20-7` cho **`A2` và `A4`** (bỏ qua `A1`, `A3`, `A5`), và regex chỉ kiểm `if|while|nếu|khi đang` (2/5 mẫu, không kiểm tra `PHẢI`/`SHALL` hay `->`).
  - `r19_requires_ux_audit` (`doc_lint_cmd.rs:3328-3341`, `doc_lint.py:2804-2813`) chỉ bắt buộc `PRE-SPEC-UX-AUDIT` ở `§1b` cho **`A2` và `A4`**, bỏ lọt `A1` (`stateful-crudl` — màn hình CRUDL UI) và `A3` nhiều giao diện dù `tdq-spec/SKILL.md:20` và `state_cmd.rs:86` yêu cầu cho mọi `L2` có `>= 2` UI/state surfaces.
- **Archify BA preview vs `investigate` & lệch Parity fail-open (`MEDIUM`, `ACTIVE`):**
  - Trên `work_kind == "investigate"`, cả Rust (`state_cmd.rs:3676`) và Python (`tdq_state.py:2911`) đều miễn Archify BA preview ở `approve spec` trong khi giữ cổng Archify report trước `set phase=idle` (`state_cmd.rs:2653-2689`).
  - **Lệch parity xử lý lỗi ở `approve spec`:** `tdq_state.py:2925-2927` bắt `Exception` và **fail-open** (`approving without it`), còn Rust `state_cmd.rs:3693` **fail-closed** (`Err(1)`). Ngoài ra thứ tự cổng ngược nhau (`state_cmd.rs:4094-4095` chạy Archify trước `doc_lint`; `tdq_state.py:3231-3232` chạy `doc_lint` trước Archify). Chạy thực nghiệm `tdq lint` và `--pair` với Python 3.12 khớp `rc=0`, `0` sai khác đầu ra trên 6 bộ tài liệu `skills/`, `audit-tdq-phases`, `tdq-sdd-2-0`.

---

## 5. Đối chiếu Drift: Repo (`plugins/tdq-workflow-agy/`) vs User-Installed (`~/.gemini/config/plugins/tdq-workflow-agy/`) & 6 Bề Mặt

| Bề mặt / Thành phần | Hiện trạng đo được (`SHA-256` / Phiên bản) | Sai lệch / Vấn đề (`ACTIVE`) |
|---|---|---|
| **6 bề mặt trong Repo** (`skills/`, `agents/`, `scripts/` ↔ `plugins/...`) | `skills`: `20/20` khớp; `agents`: `4/4` khớp; `scripts`: `71/71` plugin scripts khớp LF (`25` script dev giữ riêng ở `scripts/`). | `0` drift trong repo. |
| **Repo plugin (`116` file) vs User plugin (`119` file)** | `115/116` tệp giống nhau từng byte (`SHA-256` trùng khớp toàn bộ `skills`, `agents`, `rules`, `scripts`, `tdq-config.json`, `plugin.json`, `manifest.json`). | `1` tệp khác (`hooks.json`) + `3` tệp chỉ có ở user plugin. |
| **`hooks.json` (`1,291 B` vs `1,276 B`)** | Repo `plugins/.../hooks.json:7,19,28,37,48` dùng `bin\\tdq-dispatch.exe`; user `~/.gemini/.../hooks.json` được `install_agy_plugin.py` vá sang `./bin/tdq-dispatch`. | Bình thường theo cơ chế cài đặt, nhưng repo mặc định đường dẫn Windows. |
| **Rò rỉ file runtime vào User Plugin (`HIGH`, `ACTIVE`)** | User plugin có thêm `bin/tdq-dispatch` (`3.83 MB`), **`docs/tdq/.tdq-runtime/turns-2ebfc3bb-83a7-417a-b457-001c165c7d4b.jsonl` (`772 B`, 4 dòng `2026-12-14`)** + `.lock`. | Khi hook chạy không có `payload.cwd`, `find_project_ancestor` (`main.rs:117-165`) rơi về plugin root và ghi telemetry vào thư mục cài plugin. |
| **Binary Linux `2.4.0` quá cũ & thiếu `darwin-x64` (`HIGH`, `ACTIVE`)** | `darwin-arm64` & `.exe` ở `2.7.0` (`spec-ledger=True`); **`tdq-dispatch-linux-x86_64` (`Dec 8 00:45`, `4,298,312 B`) vẫn là `tdq-dispatch 2.4.0`** (`spec-ledger=False`); thiếu hẳn `tdq-dispatch-darwin-x64`. | Người dùng Linux (hoặc Intel Mac) sẽ chạy nhầm binary `2.4.0` thiếu toàn bộ SDD 2.0 (`spec-ledger`, `verify`, `PreToolUse` v2.7) hoặc không có binary! |
| **`manifest.json` `upstream_commit` lệch (`LOW`, `ACTIVE`)** | `plugins/tdq-workflow-agy/manifest.json:5` ghi `"upstream_commit": "9b3186d7"`, binary báo `2.7.0 (18b1cb7e)`, còn `HEAD` là `dev@fef3b905`. | Nhãn commit truy xuất trong `manifest.json` đã lỗi thời (`--allow-host-only-skew`). |
