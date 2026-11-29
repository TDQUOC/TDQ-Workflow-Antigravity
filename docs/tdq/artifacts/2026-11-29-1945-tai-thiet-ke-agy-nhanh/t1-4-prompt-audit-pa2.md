# T1.4 — Kiểm toán Prompt Master, Token Bloat & Tích hợp PA2 (Antigravity-Only)

> **Tóm tắt điều hành:** Trước khi người dùng gõ một chữ nào, TDQ Workflow đang ghim sẵn **`19,160 B` (~`4,813` tokens)** trên phiên `idle` và tới **`24,613 B` (~`6,178` tokens)** trên phiên `implement` (chưa tính `~1,250 B` danh sách 65 tool lười của MCP `lsp` và **`27,772 B` / ~`6,941` tokens** khi nạp `tdq-conventions` + `tdq-intake` ở lượt 1). Nguyên nhân gốc là **trùng lặp chéo 3–7 lần** giữa `GEMINI.md` (`8.4 KB` tiếng Việt) ↔ `rules/AGENTS.md` (`4.1 KB` tiếng Anh) ↔ `SKILL.md` ↔ `agents/*.md`, kết hợp với lỗi **tiêm kép `SessionStart` + `PreInvocation`** và việc dùng `systemMessage` lưu vĩnh viễn thay cho `ephemeralMessage` gốc của Antigravity. Bằng cách bỏ ghim `GEMINI.md`, giữ một Hiến pháp `AGENTS.md` ~`2 KB` tiếng Anh, chuyển hook sang `ephemeralMessage` tĩnh đầu phiên và tích hợp gọn **`PA2` (`enforcement_profile: guided | strict`)**, tổng chi phí always-on giảm **75–79%** (xuống ~`4.7–5.1 KB` / ~`1,175–1,275` tokens) mà vẫn bảo toàn trọn vẹn khung `Spec → Plan → QC → Archify HTML` cho việc lớn.

---

## 1. Bảng Kiểm toán Byte & Token Các Bề Mặt Prompt Hiện Tại

*Phương pháp đo:* Đo trực tiếp byte UTF-8, ký tự, từ và dòng trên đĩa (`py -3 -X utf8`). Ước lượng token dùng công thức nhận biết UTF-8 (`ascii_chars / 4 + non_ascii_chars / 1.5`) để phản ánh đúng chi phí cao hơn của tiếng Việt có dấu trên tokenizer BPE so với ước lượng thô `chars / 4`.

### 1.1. Bề mặt luôn nạp đầu phiên (Always-On Surfaces)

| Bề mặt prompt | Nguồn xác minh trên đĩa | Bytes | Lines | Words | Est. Tokens | Trạng thái KV-Cache |
|---|---|---:|---:|---:|---:|---|
| Global `GEMINI.md` — khối `<!-- TDQ:TOOLS -->` | `C:/Users/admin/.gemini/GEMINI.md:1-51` (`EV-T01`, `EV-T02`) | **8,441** | 51 | 1,227 | **2,132** | Tĩnh (nhưng ghim 96.6% file ở MỌI repo, trùng `AGENTS.md`) |
| Global `GEMINI.md` — luật riêng của user | `C:/Users/admin/.gemini/GEMINI.md:53-56` (`EV-T01`) | 238 | 4 | 39 | 62 | Tĩnh (giữ nguyên của user) |
| Plugin `rules/AGENTS.md` (implicit `always_on`) | `plugins/tdq-workflow-agy/rules/AGENTS.md:1-34` (`EV-T03`) | **4,066** | 34 | 556 | **1,016** | Tĩnh (trùng 8 nhóm luật với `GEMINI.md`) |
| Chỉ mục 2 conditional rules (`model_decision`) | `rules/domain-git-safety.md`, `domain-mcp-first.md` (`EV-T04`) | **470** | 2 | 56 | **118** | Tĩnh (thân `1,180 B` chỉ nạp khi khớp) |
| 7 language rules (`trigger: glob`) | `plugins/tdq-workflow-agy/rules/lang-*.md` (`EV-T04`) | **0** *(body 1,835)* | 0 *(61)* | 0 | **0** *(459)* | Tĩnh & lười đúng chuẩn AGY |
| Danh sách `<skills>` (12 `SKILL.md` frontmatter + path) | `plugins/tdq-workflow-agy/skills/*/SKILL.md` (`EV-T05`) | **3,841** | 12 | 415 | **960** | Tĩnh (gồm cả `tdq-conventions` non-invocable & `tdq-checkportable`) |
| Danh sách 8 subagent (`name + description`) | `plugins/tdq-workflow-agy/agents/*.md` (`EV-T06`) | **1,344** | 8 | 178 | **336** | Tĩnh (3–4 role dư/trùng AGY built-in) |
| `SessionStart` injection (`idle` / `analyze` / `inv`) | `session_start.rs:231-258,360-372` (`EV-T11`) | **706–736** | 11–13 | 95 | **177–184** | **ĐỘNG** (đổi theo `active_request`/`phase`, phá prefix cross-session) |
| `SessionStart` injection (`implement` build, `muc_gat=full`) | `session_start.rs:366` + `chung.md:65-197` (`EV-T11`) | **6,159** | 95 | 980 | **1,542** | **ĐỘNG & PHÌNH MẠNH** (`5,497 B` luật gọn; `7,091 B` ở `ultra`) |
| `PreInvocation` Turn-1 double-injection (`[TDQ:NEXT]` + `[TDQ:GON]`) | `prompt_context.py:1093,1138,1358` (`EV-T12`) | **292** | 4 | 42 | **74** | **ĐỘNG + BƠM TRÙNG** ngay sau `SessionStart` & lặp giữa lượt |
| **TỔNG ALWAYS-ON TDQ (không tính user rule & 65 tool MCP `lsp`)** | **Phiên `idle` / Hỏi đáp nhanh** | **19,160** | **122** | **2,553** | **4,813** | Có `998 B` nội dung động/trùng ngay lượt 0 |
| **TỔNG ALWAYS-ON TDQ (không tính user rule & 65 tool MCP `lsp`)** | **Phiên `implement` (`muc_gat=full`)** | **24,613** | **206** | **3,438** | **6,178** | Có `6,451 B` nội dung động ở bước 0 |

### 1.2. Bề mặt nạp theo yêu cầu (On-Demand Skills, References & 8 Agents)

| Nhóm tệp | Số tệp | Bytes | Lines | Words | Est. Tokens | Chi tiết tệp nặng nhất |
|---|---:|---:|---:|---:|---:|---|
| `skills/*/SKILL.md` (toàn bộ 12 skill) | 12 | **85,952** | 1,178 | 12,342 | **21,506** | `tdq-conventions` (`15,967 B` / `3,991 tok`), `tdq-build` (`14,660 B` / `3,664 tok`), `tdq-intake` (`11,805 B` / `2,950 tok`), `tdq-plan` (`10,170 B` / `2,545 tok`), `tdq-spec` (`6,298 B` / `1,580 tok`) |
| `skills/*/references/**` (8 skill) | 69 | **378,562** | 6,156 | 57,660 | **94,818** | `tdq-build` (`125.8 KB`, 22 tệp), `tdq-conventions` (`90.3 KB`, 17 tệp), `tdq-intake` (`60.3 KB`, 12 tệp), `tdq-plan` (`36.0 KB`, 6 tệp), `tdq-setup` (`32.9 KB`, 6 tệp), `tdq-spec` (`21.1 KB`, 3 tệp) |
| `agents/*.md` (8 custom subagents) | 8 | **20,335** | 311 | 2,711 | **5,081** | `tdq-reviewer` (`3,672 B`), `tdq-security-reviewer` (`3,013 B`), `tdq-qc-tester` (`2,811 B`), `tdq-debugger` (`2,366 B`), `tdq-implementer` (`2,302 B`), `tdq-explorer` (`2,207 B`), `tdq-build-resolver` (`2,127 B`), `tdq-refactor-cleaner` (`1,837 B`) |

**Nhận xét về 8 Subagents & Chồng chéo với Antigravity Native (`EV-T06`, `EV-T17`):**
- Antigravity có sẵn các built-in subagent (`self`, `browser`, `research`, `image-generator`, `deepagent`, `review-agent` — `docs/research/10-rescan-agy-host-spec-and-validator.md:138`). `tdq-explorer` trùng phần lớn chức năng trinh sát đọc với `research`, trong khi `tdq-build-resolver` và `tdq-refactor-cleaner` chỉ là chế độ chạy hẹp của `tdq-implementer`.
- **7/8 agent** khai báo y hệt mảng 7 tool có quyền ghi `[read_file, edit_file, write_file, run_command, manage_task, search_web, send_message]` — kể cả 4 agent chỉ đọc (`tdq-explorer:4`, `tdq-debugger:4`, `tdq-reviewer:4`, `tdq-qc-tester:4`) — rồi lại phải lặp khối cảnh báo `Host Enforcement ([TDQ:SCOPED-WRITE])` ở cuối tệp và dùng hook chặn lại.
- Cả **8/8 agent** lặp lại nguyên văn luật `Digest threshold <= 1,500 characters` vốn đã có ở `AGENTS.md:20`.

---

## 2. Danh sách Trùng lặp, Mâu thuẫn Luật & Điểm Phá KV-Cache

### 2.1. Chín cụm luật lặp 2–9 lần (Instruction Dilution)

| Mã | Cụm luật bị lặp | Số tệp lặp | Vị trí đối chiếu trực tiếp trên đĩa | Tác hại |
|---|---|---:|---|---|
| **DUP-1** | Bộ tìm kiếm 3 tầng / LSP-first | **7 tệp** | `GEMINI.md:2-12`, `AGENTS.md:22-26`, `tdq-intake/SKILL.md:59-62`, `tdq-spec/SKILL.md:37-39`, `tdq-plan/SKILL.md:59-61`, `tdq-build/SKILL.md:64-69`, `tdq-explorer.md:18-22` (`EV-T07`) | Phình ngữ cảnh & sinh 4 quy tắc mâu thuẫn nhau (xem §2.2) |
| **DUP-2** | Ưu tiên UI `ask_question` / fallback `1a 2b 3c` | **6 tệp** | `GEMINI.md:22`, `AGENTS.md:9`, `tdq-conventions/SKILL.md:64`, `tdq-intake/SKILL.md:81`, `tdq-spec/SKILL.md:85`, `tdq-plan/SKILL.md:102,111` | Lặp đi lặp lại cùng 1 câu chỉ dẫn ở mọi phase |
| **DUP-3** | Bắt buộc mở `tdq-intake` & cấm `/plan` | **5 tệp** | `GEMINI.md:16` **và lặp lại ở** `GEMINI.md:21`, `AGENTS.md:6`, `tdq-intake/SKILL.md:38`, `prompt_context.py:1162` (`EV-T08`) | Bóp nghẹt Fast Path: mọi câu hỏi nhỏ bị ép qua `tdq-intake` |
| **DUP-4** | Trình bày dễ hiểu (Trước → Sau → Kết quả) + 4 phần Report + Archify HTML | **5 tệp** | `GEMINI.md:46-50`, `AGENTS.md:30-32`, `tdq-spec/SKILL.md:61-68`, `tdq-plan/SKILL.md:85-88`, `tdq-intake/SKILL.md:146` + `[TDQ:PLAIN]` (`prompt_context.py:1108`) | Lặp cả ở global, plugin rule, skill lẫn hook |
| **DUP-5** | Nguyên tắc MCP-First | **4 tệp** | `GEMINI.md:24-29`, `AGENTS.md:25`, `rules/domain-mcp-first.md:6-9`, `session_start.py:430` | `domain-mcp-first.md` (`model_decision`) trở nên thừa vì đã ghim ở `GEMINI.md` và `AGENTS.md` |
| **DUP-6** | Cấm `Co-Authored-By` & tự động mang theo dirty docs | **5 tệp** | `GEMINI.md:41-44`, `AGENTS.md:27`, `rules/domain-git-safety.md:8-10`, `tdq-conventions/SKILL.md:141-142`, `tdq-intake/SKILL.md:92-94` | `domain-git-safety.md` bị lặp hoàn toàn trong 2 file always-on |
| **DUP-7** | Tự chủ phối hợp công cụ (`upload_file`, `handle_dialog`, `Save As`) | **2 khối lớn** | `GEMINI.md:31-39` (`1,622 B` tiếng Việt) ↔ `tdq-conventions/SKILL.md:169-184` (`1,720 B` tiếng Anh) (`EV-T09`) | Dịch nguyên văn qua lại, đốt ~`450 tok` luật trình duyệt ở MỌI phiên không dùng browser |
| **DUP-8** | Thang 7 bậc `TDQ:GON`, ngoại lệ Refactor & Log service | **5 tệp** | `GEMINI.md:18`, `AGENTS.md:12-20`, `tdq-conventions/SKILL.md:208`, `tdq-build/SKILL.md:48-60`, `chung.md:67-134` (+ tiêm `5.5 KB` bởi `SessionStart`) | Tiêm nguyên thân `chung.md` chồng lên bản tóm tắt trong `AGENTS.md` |
| **DUP-9** | Trần báo cáo subagent `<= 1,500 chars` | **9 tệp** | `AGENTS.md:20` + tất cả 8 tệp `agents/*.md` (`EV-T06`) | Lặp 9 lần cùng 1 ràng buộc |

### 2.2. Ba mâu thuẫn nội tại trực tiếp (Direct Contradictions)

1. **Mâu thuẫn 4 mặt về Quota Grep/LSP (`EV-T07`):**
   - `GEMINI.md:5` & `AGENTS.md:23`: *"Gọi LSP mở khóa 10 lượt grep"* / *"unlock search quotas"*.
   - `GEMINI.md:11` & `tdq-intake/SKILL.md:62`: *"Quét rộng bằng Grep tự do không giới hạn quota"* trong `analyze`/`quick_analyze`.
   - `tdq-build/SKILL.md:68`: *"It is a soft rule: reaching for grep on a symbol without trying LSP first is a QC defect, not a blocked edit."*
   - Thực tế runtime (`EV-057` từ báo cáo `1912`): `search_gate` vẫn chặn cứng ở hook! Model nhận 4 tín hiệu đá nhau nên hay do dự hoặc gọi vòng vèo.
2. **Mâu thuẫn ngôn ngữ tầng luật (`EV-T10`):**
   - `tdq-conventions/SKILL.md:24` quy định luật hệ thống (`rules`, `skills`, `agents`) **luôn viết tiếng Anh**, nhưng `GEMINI.md:1-51` (`8.4 KB` always-on) lại viết 100% tiếng Việt (tốn ~20–25% token hơn tiếng Anh cho cùng ý nghĩa), còn `tdq-intake/SKILL.md:56-62,82,85` trộn câu tiếng Việt xen giữa tiếng Anh.
3. **Di sản đa-host gây lỗi hoặc nhiễu trên Antigravity (`EV-T10`, `EV-T17`):**
   - `tdq-plan/SKILL.md:25,66` (*"must be done by Claude"*, `codex`), `tdq-build/SKILL.md:86,96` (`Task calls`, `codex`), `tdq-conventions/SKILL.md:77,165` (Gemini CLI, Copilot CLI, Aider, `sonnet-low-research-doc`), và `subagent-tuning.md:27,50-53` (`haiku`/`sonnet`/`opus`, `Explore`/`Plan` — vốn bị `agy plugin validate` báo ERROR đỏ theo `10-rescan:146-150`).

### 2.3. Năm nguồn phá KV-Cache & phình lịch sử hội thoại từ Dynamic Hooks

1. **Bước 0 `SessionStart` động & phình `6.2 KB` (`session_start.rs:234-258, 366`, `EV-T11`):** Chứa `active_request`, `phase`, đường dẫn rút gọn và (ở pha `implement`) dán nguyên `5,497 B` nội dung `chung.md` vào đầu hội thoại — khiến các subagent song song và các phiên mới trên cùng repo khó chia sẻ KV-cache prefix và trả thêm ~`1,542 tok` ngay từ bước đầu.
2. **Lỗi tiêm kép Turn-1 (`session_start.rs:375` vs `prompt_context.py:1093,1138`, `EV-T12`):** `SessionStart` ghi dấu `TDQ:GON` vào `turns-<sid>.jsonl` chứ không ghi `turn-meta.phase_anchor`. Vài mili-giây sau, `PreInvocation` lượt 1 rơi về Python (vì chưa có `turn-meta`), chạy `turn_log_clear(cwd, sid)` xóa sạch sổ lượt rồi bơm lại `[TDQ:NEXT]` + `[TDQ:GON]` **lần thứ hai liên tiếp** (quan sát thực tế ngay trong phiên subagent này).
3. **Lặp `[TDQ:NEXT]` giữa lượt (`pre_invocation.rs:231, 253, 259`, `EV-T13`):** Khi `state.json` đổi mtime (`state_newer_than_meta`, rất hay xảy ra khi chạy subagent song song) hoặc subagent chưa kịp đăng ký trong `sessions.json`, `PreInvocation` rơi về Python và bơm lặp `[TDQ:NEXT]` vào lịch sử sau mỗi lượt gọi tool.
4. **Dùng `systemMessage` lưu vĩnh viễn thay cho `ephemeralMessage` của AGY (`protocol.rs:82-95,187-192` vs `ag_hooks.md:424,448`, `EV-T14`, `EV-T15`):** Antigravity 2.0 hỗ trợ sẵn `{"ephemeralMessage": "..."}` cho thông điệp tạm không tích tụ vào lịch sử, nhưng `protocol.rs` chỉ xuất `systemMessage` bền vững. Mọi dòng `[TDQ:NEXT]`, `[TDQ:PLAIN]`, `[TDQ:TICK]` vì thế cộng dồn mãi trong toàn bộ phiên, làm tăng chi phí prefill theo hàm bậc hai $O(N^2)$ theo số bước.
5. **Bắn hook trên 6 sự kiện / 7 matcher cả khi `idle` (`plugins/tdq-workflow-agy/hooks.json:22-119`, `EV-T18`):** Mọi thao tác đọc/tìm/sửa đều đi qua `node scripts/tdq_hook_launcher.mjs` và mở vòng `PreInvocation`/`PostInvocation`, kể cả lúc không có request nào đang mở.

---

## 3. Mục tiêu Nén Prompt Master & Tích hợp Sạch `PA2`

### 3.1. Bảng Ngân sách Nén Prompt (Trước → Sau)

| Bề mặt | Hiện tại (Trước) | Đích AGY-Only (Sau) | Giảm | Cách thực hiện không tụt chất lượng |
|---|---:|---:|---:|---|
| `GEMINI.md` (`<!-- TDQ:TOOLS -->`) | `8,441 B` (`2,132 tok`) | **`0 B`** *(tối đa `200 B` fallback)* | **-100%** | Xóa toàn bộ khối trùng; plugin AGY đã tự nạp `rules/AGENTS.md` (`ag_build_plugins.md:423`) |
| `rules/AGENTS.md` (Always-On) | `4,066 B` (`1,016 tok`) | **`2,000 B` (`500 tok`)** | **-51%** | Một nguồn chân lý duy nhất bằng tiếng Anh: Soul + 3-lane Adaptive Router (Fast Path mặc định cho Q&A/sửa nhỏ; Express; Deep `Spec→Plan→QC→Archify`) + 5 Clean-Code Invariants + `ask_question` UI + `PA2` Guided |
| Conditional rules index (`rules/domain-*.md` + `lang-*.md`) | `470 B` (`118 tok`) | **`550 B` (`138 tok`)** | +17% | Giữ 7 `lang-*.md` (`glob`, 0 tok nền); chuyển khối browser/tool-completion (`1.7 KB`) vào `rules/domain-browser-tools.md` (`model_decision`) |
| `<skills>` always-on list (`12` → `6` skills) | `3,841 B` (`960 tok`) | **`1,650 B` (`412 tok`)** | **-57%** | Bỏ `tdq-checkportable`, bỏ liệt kê `tdq-conventions` (gộp lõi vào `AGENTS.md` + refs), gộp `tdq-status`/`tdq-check-status`; giữ 6 skill cốt lõi: `tdq-intake`, `tdq-spec`, `tdq-plan`, `tdq-build`, `tdq-browser-test`, `tdq-lean` |
| `agents/*.md` registry (`8` → `4` roles) | `1,344 B` (`336 tok`) | **`650 B` (`162 tok`)** | **-52%** | Giữ 4 role tinh gọn: `tdq-explorer` (tùy chọn dùng `research` native cho việc nhẹ), `tdq-implementer` (gộp build-fix & refactor), `tdq-qc-tester`, `tdq-reviewer` (gộp security diff); bỏ lặp `1,500c` & bỏ tool ghi khỏi role chỉ đọc |
| `SessionStart` (`idle` / Fast Path) | `706 B` (`177 tok`) | **`0 B` (`0 tok`)** | **-100%** | Khi `phase == idle` trả `{}` tuyệt đối — 0 token động, 100% KV-cache hit |
| `SessionStart` (`implement` full) | `6,159 B` (`1,542 tok`) | **`250 B` (`62 tok`)** | **-96%** | Chỉ phát 1 dòng `[TDQ:NEXT]` gọn + đường dẫn `chung.md`; KHÔNG đổ `5.5 KB` luật gọn vào bước 0 |
| `PreInvocation` Turn-1 & giữa lượt | `292 B` + lặp `134 B/lượt` | **`0 B` bền vững** *(dùng `ephemeralMessage` khi đổi pha/gate)* | **-100% tích tụ** | Vá lỗi double-inject `SessionStart`↔`PreInvocation`; đổi toàn bộ nhắc nhở sang `ephemeralMessage` (`ag_hooks.md:424`) |
| **TỔNG ALWAYS-ON (`idle` / Fast Path)** | **`19,160 B` (`4,813 tok`)** | **`~4,850 B` (`~1,212 tok`)** | **-74.7% B / -74.8% tok** | Prefix hoàn toàn tĩnh, nhanh ngang Antigravity gốc |
| **TỔNG ALWAYS-ON (`implement` Deep)** | **`24,613 B` (`6,178 tok`)** | **`~5,100 B` (`~1,274 tok`)** | **-79.3% B / -79.4% tok** | Cộng thêm giảm ~65% thân `SKILL.md` (`86 KB` → `~25 KB`) |

### 3.2. Tích hợp Sạch `PA2` (`enforcement_profile: guided | strict`) vào Kiến trúc AGY-Only

Kế thừa trọn vẹn phương án khuyến nghị **`PA2`** từ `docs/tdq/reports/2026-11-29-1912-chuyen-chan-sang-nhac-nho.md:87-129` (`EV-T16`) và kết hợp trực tiếp với các primitive của Antigravity 2.0 (`EV-T15`):

1. **Một công tắc hồ sơ duy nhất (`enforcement_profile: "guided" | "strict"`, mặc định `"guided"`):**
   - Đọc thống nhất từ `tdq-config.json` → `docs/tdq/config.json` → env `TDQ_ENFORCEMENT_PROFILE` (vá lỗ hổng Rust bỏ qua plugin config từ `EV-081` của báo cáo `1912`).
   - Trên **`idle` / Fast Path**: `PreToolUse` bỏ qua toàn bộ kiểm tra quy trình (`SEARCH`, `TICK`, `APPROVE`, `TEAM`, `Stop`) trong `<1 ms`; chỉ giữ vòng bảo vệ Tầng 1 tối thiểu (`git push --force`, `Co-Authored-By`, shell RCE `curl|bash` / `-ep bypass`).
2. **Ma trận thực thi 3 tầng cho AGY-Only (`PA2` + `ephemeralMessage` + `ask`):**
   - **Tầng Đỏ — Hard `deny` (~8–10 quy tắc bất biến, 0 ma sát giả):** `git push --force`, `Co-Authored-By`, nhánh tiền tố AI cấm, shell RCE, sửa tay `state.json`/`.tdq-runtime/`, subagent `READONLY` ghi nguồn ngoài shard, khóa byte `tdq_lease`.
   - **Tầng Vàng — Native AGY `ask` / `force_ask` (`DecisionKind::Ask` trong `protocol.rs:59-65`):** MCP verb `destructive` trên server chưa có trong `~/.tdq/mcp-policy.json` cấp user, và `git push`/`reset --hard`/`clean -f` chưa có grant — hiện hộp thoại xác nhận native của Antigravity thay vì từ chối cứng bắt user copy-paste PowerShell.
   - **Tầng Xanh — `allow` + `overwrite` + `ephemeralMessage` (`guided` mặc định):**
     - `TDQ:SEARCH`, `TDQ:TICK`, `TDQ:LSP` (tự `overwrite` `language_id` đơn ngữ / `blast_radius` an toàn), `TDQ:SUBAGENT` (tự `overwrite` `Workspace`), `TDQ:MCP-POLICY` (tách khỏi `[TDQ:READONLY]`, nhắc mềm 1 lần với verb `write` trên MCP ngoài như `robloxstudio`), `Stop` (`LOG`/`TICK`/`UNFINISHED` tối đa 1 nhắc thay vì kẹt 3–4 vòng).
     - Nhờ chuyển sang `ephemeralMessage` ở `PostInvocation`/`PreInvocation`, lời nhắc hướng dẫn tới mô hình rõ ràng nhưng **tự tan sau bước xử lý**, không tích tụ token và không phá lịch sử ngữ cảnh.
     - Ở chế độ `strict` (opt-in cho repo rủi ro cao hoặc model nhẹ như Flash), riêng `TDQ:APPROVE` (sửa code trước khi duyệt spec/plan) và `zero_downgrade` có thể nâng lại thành chặn cứng mà không cần đụng tới bất kỳ quy tắc nào khác.
3. **Đồng bộ văn bản luật với thực thi:** Một khi `PA2` đi vào hoạt động, cập nhật `AGENTS.md` và `reminder-codes.md` để **chấm dứt hoàn toàn mâu thuẫn 4 mặt về `SEARCH`/`LSP`**, ghi rõ một sự thật duy nhất: *dùng LSP trước khi tra symbol chưa biết; `PreToolUse` chỉ nhắc mềm chứ không khóa cứng vòng lặp khảo sát*.
