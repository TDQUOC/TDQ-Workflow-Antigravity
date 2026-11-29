# BÁO CÁO — Phân tích TDQ Workflow và đề xuất tái thiết kế siêu nhanh dành riêng cho Antigravity

Ngày: 2026-11-29 · Mã yêu cầu: 2026-11-29-1945-tai-thiet-ke-agy-nhanh (7/7 task)
Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-conventions/references/soul.md

> **Tóm tắt dễ hiểu:** Hiện tại TDQ Workflow chậm hơn nhiều so với Antigravity gốc vì bốn gánh nặng: thuế thủ tục, gần 20 KB luật lặp, chuỗi hook Node đồng bộ và phần dư đa-host. Báo cáo này chưa sửa mã nguồn mà kết hợp số đo thực tế, tài liệu Antigravity 2.0 và nghiên cứu AI/Prompt mới nhất để thiết kế lại riêng cho Antigravity. Đích đến giữ đủ Spec, Plan, QC và Archify HTML cho việc lớn nhưng đưa tốc độ việc hằng ngày về sát lúc chưa cài workflow.

**Trước request (trạng thái/flow):** Gói `plugins/tdq-workflow-agy` mang 278 tệp (14.5 MB) cùng 181 script, 80 tệp skill, 39 hook Python và 19 file Rust gánh thêm tương thích Claude Code, Codex, OpenCode, Aider. Ngay cả tác vụ sửa nhỏ 2–3 file ở chế độ `quick` phải đi qua 18 lệnh CLI, 5 lệnh git, 5 file tài liệu và ~103 lượt gọi hook đồng bộ; đầu phiên luôn nạp ~19.16 KB (~4,813 token) luật lặp ở trạng thái `idle` và ~24.61 KB (~6,178 token) ở `implement`, kèm 31 điểm chặn Rust và 33 điểm chặn Python.
**Sau request (trạng thái/flow):** Hoàn tất hồ sơ nghiên cứu và bản thiết kế tái cấu trúc `TDQ-AGY Ultra-Fast` mà không sửa bất kỳ tệp mã nguồn nào ngoài `docs/`:
- **Chẩn đoán 4 gốc rễ gây chậm:** Định lượng đầy đủ thuế vòng lặp thủ tục (3 kịch bản), độ trễ chuỗi `shell → node → rust` (+53.5–60 ms/lần), thuế prompt/KV-cache (9 khối luật trùng 3–9 lần, `PreInvocation systemMessage` bám vĩnh viễn vì `ephemeralMessage` đã bị deprecated) và 209/527 tệp đa-host/rác xóa được 100%.
- **Bản đồ thay thế 1-đổi-1 bằng Antigravity 2.0 native & Nghiên cứu AI 2025–2026:** Tận dụng 11 nguồn nghiên cứu web chính thống (KV-Cache Prefix Stability, Instruction Dilution, Progressive Disclosure, Minimal Harness) và 18 năng lực native của Antigravity (`glob`/`model_decision` rules, `disable-model-invocation: true`, `agent tools:` allowlist, `Workspace: branch|share`, `PreToolUse` `force_ask`/`ask`).
- **So sánh 2 phương án & Bộ Prompt/Rule mẫu:** Đối chiếu **Phương án A** (Cắt gọt trên `tdq-workflow-agy`) vs **Phương án B** (Kiến trúc `AGY-Native v2` — khuyến nghị đích) kèm bộ `AGENTS.md` mẫu (<2 KB), `hooks.json` tối giản (1–2 hook), lộ trình triển khai và kiểm định phản biện Red-Team độc lập (`ultra`).
**Đã test gì:** Xác minh cơ học `QC-I1` (65/65 mã `[EV-xxx]` và URL web hợp lệ, 0 placeholder, `git diff --name-only dev` 0 tệp ngoài `docs/`), đối chiếu đĩa `QC-I2`, vòng Red-Team độc lập `QC-I3` (`tdq-reviewer`, mức `ultra`), kiểm hợp đồng 2 skill `DÙNG` (`antigravity-guide`, `agy-customizations`) và `doc_lint.py` trên toàn bộ tài liệu.
**Kết quả test:** 65/65 bằng chứng khớp đĩa/URL (`BAD=0`), 0 tệp mã nguồn ngoài `docs/`, phản biện Red-Team đã tích hợp biện pháp bù trừ vào đề xuất, `doc_lint.py` exit 0, đạt 4/4 hạng mục DoD (`Q1`–`Q4`).
**Đầu ra:** `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`, `docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`, `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl`, `docs/tdq/qc/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md` · **Archify HTML:** `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.html`
**Giới hạn:** Request thuộc loại `investigate` theo đúng yêu cầu chưa chỉnh sửa mã nguồn; các ước lượng tốc độ cho phương án đích là tính toán suy diễn dựa trên số đo benchmark thực tế hiện có và cần đo lại sau khi triển khai. Eval: chưa kích hoạt (opt-in).
**Lệch spec chờ duyệt:** không có.
**Git:** chưa commit (đang trên nhánh `docs/tai-thiet-ke-agy-nhanh`, sẽ hỏi duyệt commit và gộp về `dev`).

---

## 1. Chẩn đoán định lượng: Vì sao TDQ Workflow chậm hơn nhiều so với Antigravity gốc?

Toàn bộ số liệu dưới đây được neo vào 65 bản ghi trong `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/evidence.jsonl` (`[EV-001]`–`[EV-065]`, mức tin cậy **`Verified`** trừ các dự báo tốc độ đích được gắn rõ **`Inferred`**).

### 1.1. Gốc rễ #1 — Thuế vòng lặp thủ tục (nguyên nhân làm người dùng cảm thấy chậm 3–10×)

Độ trễ khiến người dùng khó chịu nhất không nằm ở vài chục mili-giây của Rust, mà ở **hàng chục lượt tool call và lượt suy luận LLM thủ tục** bị ép chạy thêm so với Antigravity gốc (`[EV-009]`–`[EV-012]`, `Verified`):

| Kịch bản công việc | Antigravity gốc | TDQ Workflow hiện tại (đo & đếm thực tế) | Nguồn gây chậm lớn nhất |
|---|---:|---|---|
| **A. Hỏi nhanh / sửa 1 dòng** (`Tier nhỏ`) | 0 CLI · 0 hook · 1 lượt LLM | 0–1 CLI · đọc 2 `SKILL.md` (`tdq-intake`, `tdq-conventions`) · 8 hook (~0.52–0.70 s) + 1 lượt LLM đọc luật (`[EV-009]`) | Phải mở `tdq-intake` kiểm tra 4 điều kiện tier nhỏ trước khi trả lời |
| **B. Sửa lỗi / tính năng vừa 2–3 file** (`quick`) | 0 CLI · 0 hook · 1–2 lượt LLM | **18 lệnh TDQ CLI + 5 lệnh git** · tạo 5 tệp doc · 3 cổng dừng · **~103 lượt hook** (~3.0 s gọi thẳng Rust / **~8.5 s** qua Node + 4–5 s CLI) (`[EV-010]`) | Ép chạy `setup`/`lsp check`/`domains`/`init`/brief/mini-plan/Archify/`tdq_finish`/report |
| **C. Tính năng lớn 6 task** (`full`) | 0 CLI · 0 hook | **39–55 lệnh CLI** · 8+ tệp doc · 5–6 cổng dừng · **250–450 lượt hook** (~9–12 s gọi thẳng Rust / **~25–33 s** qua Node + 10–15 s CLI) (`[EV-011]`, `[EV-012]`) | Chuỗi `bench simulate`, `plan_scaffold`, `doc_lint`, `tdq_timing show` (`2,029 ms`), nhiều lần `tdq_finish` |

### 1.2. Gốc rễ #2 — Độ trễ chuỗi Hook đồng bộ trên Windows

- Trên Antigravity 2.0, mọi hook chỉ hỗ trợ `type: "command"` và **chạy đồng bộ chặn vòng lặp agent** (`[EV-025]`, `Verified`).
- Bản repo `plugins/tdq-workflow-agy/hooks.json` móc **12 mục hook** (7 matcher `PreToolUse`, `PostToolUse`, `SessionStart`, `PreInvocation`, `PostInvocation`, `Stop`) qua chuỗi **3 tiến trình `cmd → node tdq_hook_launcher.mjs → bin/tdq-dispatch.exe`** (`[EV-001]`, `[EV-002]`, `[EV-036]`, `Verified`).
- Benchmark Windows thực đo (`N=5`, `[EV-003]`, `[EV-004]`, `Verified`): bọc `node.exe` cộng thêm **`+53.5 đến +60 ms`** mỗi lần gọi (`73.7–78.2 ms` so với `18.3–20.3 ms` gọi thẳng binary Rust); trong khi `SessionStart` tốn `234–416 ms` (`[EV-004]`), `PreInvocation` lượt mới vẫn rơi về Python (`197 ms`, `[EV-006]`), `Stop` lượt có sửa file rơi về Python (`[EV-007]`), `PostToolUse` chạy đồng bộ sau mỗi tool dù trên AGY **bắt buộc trả `{}` và không có stdout** (`[EV-028]`), và wrapper `Caveman` cộng thêm `+142 ms` trên MCP.

### 1.3. Gốc rễ #3 — Phình Prompt đầu phiên, Trùng lặp 3–9× & Phá hủy KV-Cache

Kiểm toán trực tiếp bề mặt prompt đang nạp vào Antigravity (`[EV-048]`–`[EV-062]`, `Verified`):

| Bề mặt nạp vào ngữ cảnh | Kích thước hiện tại | Vấn đề cốt lõi phát hiện trên đĩa |
|---|---:|---|
| `~/.gemini/GEMINI.md` (`<!-- TDQ:TOOLS -->`) | **8,441 B (~2,132 tok)** | Chiếm 96.6% tệp toàn cục; viết tiếng Việt lặp lại phần lớn `AGENTS.md` và `tdq-conventions` (`[EV-048]`, `[EV-049]`, `[EV-057]`) |
| `plugins/tdq-workflow-agy/rules/AGENTS.md` | **4,066 B (~1,016 tok)** | Lặp cùng luật 3-tầng, Soul, 7-rung, 6-symbol với `GEMINI.md` nhưng lại viết bằng tiếng Anh (`[EV-050]`) |
| Danh sách 12 `<skills>` + 8 `agents` trong system prompt | **5,185 B (~1,296 tok)** | Chứa skill dư (`tdq-checkportable`, `tdq-conventions`, `tdq-status` + `tdq-check-status` trùng) và 7/8 agent cấp tool ghi giống hệt nhau (`[EV-052]`, `[EV-053]`) |
| `SessionStart` + `PreInvocation` | **706–6,159 B + 292 B/lượt** | Ở `implement`, `session_start.rs:366` đổ thẳng `5,497 B` file `chung.md` (`[EV-058]`); lượt 1 bị bơm trùng 2 lần (`[EV-059]`); **`PreInvocation systemMessage` bám vĩnh viễn trong trajectory** vì `ephemeralMessage` đã bị deprecated (`[EV-027]`, đối chiếu chéo với tài liệu cũ `ag_hooks.md:424` `[EV-062]`) |
| **Tổng Always-On đầu phiên** | **19,160 B (`idle`) · 24,613 B (`implement`)** | **9 khối luật lặp 3–9 lần** và **3 mâu thuẫn trực tiếp** (ví dụ quota grep 4 cách nói khác nhau giữa `GEMINI.md:5,:11` và `tdq-build:68`, `[EV-054]`–`[EV-056]`) |

### 1.4. Gốc rễ #4 — Gánh nặng đa-host, rác biên dịch và chặn cứng quá tay

- Kiểm kê 527 tệp thuộc `scripts/`, `hooks/`, `plugins/tdq-workflow-agy/` và các adapter (tổng `21.87 MB`, `[EV-014]`–`[EV-018]`, `Verified`):
  - **Nhóm A — Xóa 100% khi chỉ phục vụ Antigravity:** **209 tệp (`7.07 MB`)**, gồm 52 tệp mã nguồn Claude Code / Codex / OpenCode / Aider / Paperclip / portable bundle + 157 tệp `.pyc` lọt vào gói; cộng thêm `tools/patches` (`296 KB`), `bin/` trùng ở gốc (`8.61 MB`) và `evals/` (`54.8 MB`).
  - **Nhóm B — Gộp hoặc chuyển sang opt-in:** **196 tệp (`3.32 MB`)** gồm các script lint 16 luật, team worktree ledger, bench/telemetry nặng, wrapper caveman/rtk phức tạp.
  - **Nhóm C — Xương sống AGY giữ lại:** **122 tệp** (chỉ còn **`~1.4 MB`** mã nguồn thuần nếu bỏ 3 bản binary đa hệ điều hành và giữ cấu trúc single-tree).
- Cộng hưởng với kết quả báo cáo `1912` (`[EV-013]`, `[EV-063]`, `Verified`): 31 điểm chặn Rust + 33 điểm chặn Python + MCP Quarantine P0 khiến các tool ngoài như `robloxstudio` bị dừng lặp liên tục.

---

## 2. Cơ sở khoa học AI/Prompt 2025–2026 & Năng lực Native Antigravity 2.0

### 2.1. Bốn nguyên tắc vàng từ nghiên cứu ngành (`docs/tdq/research/2026-11-29-1945-tai-thiet-ke-agy-nhanh.md`)

1. **Ổn định KV-Cache Prefix là đòn bẩy tốc độ số 1 (`[EV-037]`, `[EV-038]`, `[EV-039]`, `Verified`):**
   - Manus công bố tỉ lệ input/output trong agent loop lệch ~100:1; giữ prefix khớp từng byte từ token 0 giúp giảm mạnh TTFT và chi phí. Google Gemini 2.5/3/4 bật **Implicit Caching tự động** giảm 75%–95% chi phí input từ ngưỡng 2,048–4,096 token khi prefix đầu phiên giữ cố định.
   - *Hàm ý cho TDQ-AGY:* Xóa sạch mọi chuỗi động/timestamp ở đầu phiên và cấm bơm `systemMessage` lặp ở `PreInvocation`!
2. **Định luật suy giảm tuân thủ theo số lượng luật — Instruction Dilution (`[EV-040]`, `[EV-041]`, `Verified`):**
   - Nghiên cứu *Curse of Instructions* (ICLR 2025) và *IFScale* (arXiv 2025, 20 model hàng đầu) chứng minh xác suất tuân thủ đồng thời $n$ luật suy giảm theo hàm mũ $(acc)^n$, kèm thiên vị vị trí đầu (*primacy bias*) làm các luật phía dưới bị phớt lờ.
   - *Hàm ý cho TDQ-AGY:* Luật always-on chỉ được giữ **tối đa 6–8 bất biến cốt lõi** (<2 KB); mọi hướng dẫn chi tiết phải tách ra nạp theo ngữ cảnh.
3. **Progressive Disclosure 3 tầng cho Skills & Tools (`[EV-042]`, `[EV-043]`, `Verified`):**
   - Chuẩn Agent Skills khuyến nghị đầu phiên chỉ nạp metadata ~100 token/skill, chỉ đọc thân `SKILL.md` khi kích hoạt; Anthropic Tool Search chỉ ra việc nạp sẵn hàng chục schema MCP lãng phí hàng chục nghìn token và làm model chọn nhầm tool.
4. **Minimal-Harness 2 tốc độ (`[EV-044]`, `[EV-045]`, `[EV-046]`, `[EV-047]`, `Verified`):**
   - Anthropic (*Building Effective Agents* & *Effective Harnesses*), Claude Code Best Practices và OpenAI đều đồng thuận: tách rõ **Fast Path không thủ tục** cho việc đơn giản khỏi **Deep Path có trạng thái gọn (JSON/checklist)** cho việc dài, và dùng **hook tất định im lặng khi đạt** thay cho tường văn bản cấm đoán.

### 2.2. Bản đồ thay thế 1-đổi-1 bằng Native Antigravity 2.0 (kiểm chứng từ `antigravity-guide` & `agy-customizations`)

| Cơ chế TDQ tự xây (đang gây chậm) | Primitive Native của Antigravity 2.0 | Hành động đề xuất | Bằng chứng |
|---|---|---|---|
| Nhồi ~12.5 KB luật luôn bật vào `GEMINI.md` + `AGENTS.md` + `rules/index.md` | **Plugin Rules 4 chế độ**: `always_on` + `glob` (chuỗi phẩy, 0 tok nền) + `model_decision` + `manual` (trần 24 KB/file, 20K tok) | Xóa khối TDQ trong `GEMINI.md`; thu `AGENTS.md` xuống <2 KB; đẩy luật từng ngôn ngữ/domain sang `glob`/`model_decision` | `[EV-021]`, `[EV-022]`, `[EV-033]` (`Verified`) |
| Bắt mọi prompt gọi `tdq-intake` đọc 2 `SKILL.md` để phân loại | **Progressive Skills + `disable-model-invocation: true`** (model không bị ép gọi cho hỏi đáp thường; user gọi `/tdq-deep` hoặc model chỉ mở khi gặp việc lớn) | Tạo **0-overhead Fast Path** thực sự cho hỏi đáp & sửa nhỏ | `[EV-023]` (`Verified`) |
| Chặn `TDQ:TICK` & `Stop` `UNFINISHED` để theo dõi tiến độ | **Native `update_steps` + `update_focus` + `/goal` + `ask_question`** | Xóa chặn `TICK` & `Stop` ở việc thường; dùng `update_steps` native làm tiến độ trực tiếp | `[EV-019]`, `[EV-034]` (`Verified`) |
| Tự viết `tdq_team.py` mở `.tdq-worktrees/` + hook `SUBAGENT` | **Native `invoke_subagent` (`Workspace: "branch" \| "share" \| "inherit"`), `/swarm`, `run_workflow`** | Xóa phần tự quản worktree cồng kềnh; dùng trực tiếp `Workspace: share/branch` & `run_workflow` | `[EV-030]`, `[EV-031]` (`Verified`) |
| Chặn subagent chỉ đọc bằng Rust `PreToolUse` `[TDQ:READONLY]` | **Native `agents/<name>.md` `tools:` allowlist** (bỏ tool ghi/shell khỏi `tools:` là host khóa đọc tuyệt đối ở tầng khai báo) | Khóa đọc-only ngay tại `tools:` cho `tdq-reviewer` / `tdq-security-reviewer` → **0 lần gọi hook** | `[EV-020]`, `[EV-053]` (`Verified`) |
| Máy trạng thái `turn-meta` + `git_grants` + 6 nhánh chặn `GIT` & MCP Quarantine SHA-256 | **Native `PreToolUse` `decision: "force_ask" \| "ask"`** + AGY Permission Presets + User-level `~/.tdq/mcp-policy.json` | Xóa `turn-meta`/`git_grants`; dùng `force_ask` cho `git push`/`reset --hard` và `ask` cho MCP `destructive` chưa tin cậy | `[EV-020]`, `[EV-026]`, `[EV-063]` (`Verified`) |
| Chuỗi 3 tiến trình `cmd → node → rust` trên 6 event / 7 matcher + `PostToolUse` + `PostInvocation` | **Gọi thẳng binary Rust** trong `hooks.json` trên đúng **1–2 event tối thiểu**; xóa `PostToolUse` (trả `{}` vô ích) & `PostInvocation` & `PreInvocation` động | Giảm **85–95% số lần spawn hook/phiên**; mỗi lần chạy giảm thêm `-53.5–60 ms` do bỏ `node.exe` | `[EV-003]`, `[EV-025]`, `[EV-027]`, `[EV-028]`, `[EV-036]` (`Verified`) |
| Tự viết `tdq_portable.py`, `build_portable.py`, đa-host adapter | **Native Antigravity Plugin System** (`plugin.json`, `agy plugin validate --strict`, `${PLUGIN_ROOT}`, `${PLUGIN_DATA}`) | Xóa 100% adapter Claude/Codex/OpenCode/Aider & `tdq_portable` | `[EV-024]`, `[EV-032]` (`Verified`) |
| Cột sống **`Spec → Plan → QC → Archify HTML`** cho việc lớn | **Không có bản thay thế đầy đủ 100% ở AGY gốc** (`/plan` chưa tách Spec/EARS, chưa có Evidence QC & Archify HTML 4 phần) | **GIỮ NGUYÊN làm tài sản cốt lõi** cho Deep Quality Path, chạy dưới dạng 3–4 progressive skills gọn | `[EV-019]`, `[EV-034]` (`Verified`) |

> **Phát hiện đối chiếu quan trọng (`EV-027` vs `EV-062`):** Tài liệu cũ `ag_hooks.md:424` từng ghi `ephemeralMessage` là nhắc tạm, nhưng tài liệu hiện hành `agy-customizations/docs/hooks.md:337-338` xác nhận **`ephemeralMessage` đã bị deprecated** và bị đổi thành hidden system message bám vĩnh viễn trong trajectory. Do đó kiến trúc mới **tuyệt đối không dựa vào `ephemeralMessage`**, mà triệt tiêu luôn việc bơm nhắc lặp trên `PreInvocation`/`PostInvocation` (chỉ dùng `SessionStart` 1 lần khi có request Deep đang mở + `metadata.user_markdown` ẩn khỏi model).

---

## 3. So sánh 2 phương án thiết kế lại AGY-Only & Khuyến nghị chính

| Tiêu chí so sánh | Phương án A — Cắt gọt tiến hóa trên `tdq-workflow-agy` hiện tại | Phương án B — Kiến trúc `AGY-Native v2` siêu nhẹ thiết kế từ đầu *(KHUYẾN NGHỊ ĐÍCH)* |
|---|---|---|
| **Tốc độ Fast Path (hỏi đáp & sửa nhỏ)** | Nhanh hơn ~3–4× so với hiện tại (còn ~2–4 hook/phiên, bỏ `tdq-intake` bắt buộc cho hỏi đáp, bỏ `node.exe` launcher) *(Inferred)* | **Nhanh ngang Antigravity gốc (gần 0 overhead)**: 0 file state, 0 CLI, 0–1 hook bảo mật siêu nhẹ (`~18 ms`) chỉ khi gọi `run_command` *(Inferred)* |
| **Tốc độ Deep Path (`Spec → Plan → QC → Archify`)** | Giảm ~50–60% số vòng CLI & hook (bỏ `PostToolUse`, `PostInvocation`, `MCP` quarantine chặn cứng, giảm `tdq_finish` chỉ còn ở mốc chuyển pha) *(Inferred)* | **Giảm ~70–80% thủ tục phụ**: giữ đủ 4 cột mốc `Spec → Plan → QC → Archify HTML`, thay toàn bộ quản trị thủ công bằng native `update_steps`, `ask_question`, `Workspace: share`, `run_workflow` *(Inferred)* |
| **Token Always-On đầu phiên (`idle`)** | `19.16 KB` → **`~5.5 KB` (~1,375 tok)** (−71%) — xóa `GEMINI.md` TDQ, rút `AGENTS.md` còn 2.5 KB | `19.16 KB` → **`~3.2–4.2 KB` (~800–1,050 tok)** (−78% đến −83%) — prefix 100% tĩnh, đạt chuẩn Gemini Implicit Caching |
| **Quy mô mã nguồn plugin AGY** | 278 tệp → **~95–120 tệp** (xóa 209 file đa-host/`.pyc`, giữ lại `tdq_state.py`, `doc_lint.py` rút gọn, `tdq-dispatch.exe` mỏng) | 278 tệp → **~22–30 tệp** (1 `plugin.json`, 1 `AGENTS.md` <2 KB, 4–5 skills gọn, 4 agents, 1 binary/script hook mỏng `run_command`, 4–5 script lõi: `state`, `archify`, `lsp_check`, `lint_core`, `setup`) |
| **Tích hợp `PA2` (Nhắc nhở thay chặn cứng)** | Áp dụng đầy đủ `PA2` (`enforcement_profile: guided \| strict`), tách `[TDQ:MCP-POLICY]`, dùng AGY `force_ask` cho Git/MCP `destructive` | Thiết kế sẵn `PA2` theo 3 kênh native không cần hàng đợi nhắc trễ: `overwrite` (tự sửa `start_lsp`/`blast_radius`/`Workspace`), `ask`/`force_ask` (`git push`, MCP `destructive`), và `deny` tối thiểu (~8 luật bảo mật + `state.json`/`scoped-write` O(1) `<5 ms` khi `idle`) |
| **Thời gian triển khai & Rủi ro di chuyển** | **Nhanh (3–5 ngày)**, rủi ro thấp vì kế thừa test và luồng quen thuộc; nhược điểm là vẫn còn nợ cấu trúc cũ (`tdq_state.py` 3,700 dòng, `doc_lint.py` 1,700 dòng) | **Trung bình (1.5–2.5 tuần)**, cần viết bộ test mới gọn (~150–250 ca tập trung hành vi thật thay vì 5,200 ca khóa luật cũ); bù lại sạch nợ kỹ thuật triệt để |

### Khuyến nghị chính (Chiến lược 2 nhịp thực chiến)

**Chọn Phương án B (`AGY-Native v2`) làm kiến trúc đích**, triển khai theo **2 nhịp** để bạn hưởng tốc độ ngay mà không gián đoạn công việc:
- **Nhịp 1 (Quick Win — 2–3 ngày, lấy từ Phương án A):** Gỡ ngay 4 nút thắt nặng nhất trên `tdq-workflow-agy` hiện tại (xóa khối `8.4 KB` trong `GEMINI.md`, xóa `PostToolUse`/`PostInvocation`/`PreInvocation` động + bỏ bọc `node.exe`, áp dụng `PA2` gỡ chặn `robloxstudio`, và mở Fast Path không bắt buộc `tdq-intake` cho hỏi đáp/sửa nhỏ). Chỉ riêng Nhịp 1 đã giải quyết **~70% cảm giác chậm và 100% bức xúc bị chặn** trên máy local & `haolt`.
- **Nhịp 2 (Kiến trúc sạch — 1–2 tuần, sang Phương án B):** Thu gọn repo thành **100% Antigravity-only** (`~25` tệp lõi), tách 3 làn thích ứng (`Fast 0-overhead` · `Express` · `Deep Spec→Plan→QC→Archify`), xóa toàn bộ code đa-host/legacy và đồng bộ bộ prompt mẫu dưới đây.

---

## 4. Bản thiết kế `TDQ-AGY v2` & Bộ Prompt/Rule Mẫu sẵn dùng

### 4.1. Kiến trúc 3 làn thích ứng (0-Overhead Fast Path + Deep Quality Spine)

| Làn (tự phân loại ngay trong suy nghĩ — 0 CLI) | Khi nào chạy | Thủ tục & Tệp tạo ra | Cổng duyệt | Hook chạy trong phiên |
|---|---|---|---|---|
| **Làn 0 — Fast Path** *(mặc định ~70% prompt)* | Hỏi đáp, đọc/kiểm tra, HOẶC sửa `<= 2` file và `<= 30` dòng không chạm auth/payment/migration/schema/API và không mang ý định điều tra/thiết kế/refactor | **0 tệp `docs/tdq/`**, **0 lệnh CLI**, **0 working log bắt buộc** | **0 cổng** — làm và trả lời ngay như Antigravity gốc | **0 hook** trên đọc/grep/MCP đọc; chỉ check O(1) `<5 ms` khi `edit_file`/`run_command` |
| **Làn 1 — Express** *(~20% prompt)* | Tính năng vừa 3–5 file hoặc sửa có rủi ro nhẹ (khi phân vân giữa Fast và Express → chọn Express) | Dùng `update_steps` native + mini-plan ngắn trong chat + chạy test thật | **1 cổng `ask_question`** duy nhất trước khi sửa | Như Làn 0 + `force_ask` cho lệnh phá hủy |
| **Làn 2 — Deep Quality** *(~10% prompt, hoặc khi user gọi `/tdq-deep`)* | Kiến trúc mới, refactor lớn, nhiều module, rủi ro bảo mật/dữ liệu, hoặc điều tra/kiến trúc | Đủ 4 trụ cột: **`Spec` → `Plan` → `QC` → `Report + Archify HTML`** + `docs/tdq/state.json` gọn; đa writer song song dùng `Workspace: branch` (cấm `share` cho nhiều writer) | 2 cổng rõ ràng qua `ask_question` (`Spec` & `Plan`) + hỏi commit | Bật đầy đủ chốt bảo vệ Deep (`APPROVE`/`SCOPED-WRITE`/`state.json`/`Stop --deep-only`) + `SessionStart` 1 dòng nhắc |

### 4.2. Bộ Prompt & Cấu hình Mẫu (Prompt Master Blueprint — đã gia cố sau Red-Team `QC-I3`)

#### Mẫu 1 — `rules/AGENTS.md` Always-On siêu gọn (~1.8 KB · ~450 token · 100% tĩnh giữ KV-Cache)

```markdown
# TDQ-AGY Core Rules (Always-On)
> Principle: **Quality > Runtime > Context Cost** · Prefix-stable (zero dynamic state here).

## 1. Adaptive 3-Lane Routing (Deterministic Thresholds — Zero Ceremony on Fast Path)
- **Fast Path (0 ceremony):** ONLY for Q&A, read/checks, OR edits touching `<= 2` files AND `<= 30` LOC diff, NOT touching auth/payment/schema/migration/public API, and NOT asking to investigate/design/refactor. Create zero `docs/tdq/` files; run relevant test if code changed.
  - RIGHT: "Fix typo in `utils.py` line 12" → Fast Path.
  - WRONG: "Add rate-limit to auth middleware" or "Investigate login bug, don't edit yet" → NEVER Fast Path (use Express or Deep).
- **Express (when unsure or 3–5 files):** Outline 5 steps via `update_steps`, confirm once via `ask_question`, edit with real tests, report Before → After → Test Result.
- **Deep (`Spec → Plan → QC → Archify HTML`):** Multi-module features, architecture/refactors, risky security/data work, or `/tdq-deep`. Load `skills/tdq-deep/SKILL.md` on demand.

## 2. Core Engineering Invariants (<= 6 Rules — High Signal)
1. **Read exact spans** (`StartLine`/`EndLine`); never invent signatures or claim unrun test passes.
2. **Search smart:** Exact known token → grep; symbol callers/types → LSP MCP (`start_lsp` with explicit `language_id` + `find_references`); blast radius → Graphify if present (never call `blast_radius` on >3 files or `include_transitive=true`).
3. **MCP-First:** Check connected MCP tools/skills before shell workarounds.
4. **Clean code:** Functions <= 50 lines, early returns, no swallowed errors, delete dead code, preserve architectural layers on refactors.
5. **Native UI & Safe Parallelism:** Use `ask_question` for approvals/choices, `update_steps` for progress, `Workspace: branch` (never `share`) for multiple concurrent code writers.
6. **Git & Output:** Never add AI trailers (`Co-Authored-By:` / `Generated with...`); never commit/push without approval; reply cleanly in the user's language with clickable `file:///` links.
```

#### Mẫu 2 — `rules/domain-deep-workflow.md` (`model_decision` — 0 token khi ở Fast Path)

```markdown
---
trigger: model_decision
description: Load when executing a Deep Quality request (Spec -> Plan -> QC -> Archify HTML) or working inside docs/tdq/.
---
# Deep Quality Spine (`Spec → Plan → QC → Archify HTML`)
1. Open branch `<type>/<slug>` from `dev` (auto-carry dirty `docs/**` only; stop on dirty source).
2. Write concise `docs/tdq/spec/<slug>.md` (Before -> After -> Result, measurable DoD) → approve via `ask_question`.
3. Write `docs/tdq/plan/<slug>.md` (checkbox tasks with exact test commands) → approve + pick `main|subagent` via `ask_question`.
4. Implement red -> green, tick `[x]` immediately; run real QC against every DoD item (`docs/tdq/qc/<slug>.md`).
5. Write `docs/tdq/reports/<slug>.md` (4 parts: Before, After, Tested, Result) + render `docs/tdq/reports/<slug>.html` via `tdq_archify.py`; ask before commit and merge back to `dev`.
```

#### Mẫu 3 — `plugins/tdq-workflow-agy/hooks.json` tối giản O(1) (đã vá đủ 8 lỗ hổng Red-Team)

```json
{
  "tdq-session-resume": {
    "enabled": true,
    "SessionStart": [
      {
        "type": "command",
        "command": "<INSTALLER_BIN> SessionStart --silent-on-idle"
      }
    ]
  },
  "tdq-safety-pretool": {
    "enabled": true,
    "PreToolUse": [
      {
        "matcher": "run_command",
        "hooks": [{ "type": "command", "command": "<INSTALLER_BIN> PreToolUse --profile guided" }]
      },
      {
        "matcher": "edit_file|write_file|write_to_file|replace_file_content|multi_replace_file_content",
        "hooks": [{ "type": "command", "command": "<INSTALLER_BIN> PreToolUse --profile guided --edit-guard" }]
      },
      {
        "matcher": "mcp_.*(delete|remove|drop|destroy|exec|execute|run|push|deploy|reset|start_lsp|blast_radius)|call_mcp_tool",
        "hooks": [{ "type": "command", "command": "<INSTALLER_BIN> PreToolUse --profile guided --mcp-guard" }]
      }
    ]
  },
  "tdq-deep-stop": {
    "enabled": true,
    "Stop": [
      {
        "type": "command",
        "command": "<INSTALLER_BIN> Stop --deep-only"
      }
    ]
  }
}
```
*(Ghi chú kỹ thuật sau Red-Team: `<INSTALLER_BIN>` được installer sinh đúng đường dẫn tuyệt đối theo hệ điều hành — `bin\tdq-dispatch.exe` trên Windows, `bin/tdq-dispatch` trên macOS/Linux — tuyệt đối không hardcode dấu `/` hay `.exe` để tránh `cmd /c` fail-open im lặng. Khi `idle`/Fast Path: 0 lần chạy hook trên `read_file`/`grep_search`/`ask_question`/MCP đọc/`PostToolUse`/`PreInvocation`/`PostInvocation`; `--edit-guard` và `Stop --deep-only` kiểm `stat(docs/tdq/state.json)` O(1) rồi thoát `allow` ngay; `--mcp-guard` dùng **`overwrite`** sửa `start_lsp`/`blast_radius` chống treo 1,800 s và trả **`ask`** chỉ cho MCP verb phá hủy chưa nằm trong `~/.tdq/mcp-policy.json` cấp user.)*

---

## 5. Phản biện Red-Team độc lập (`QC-I3` — mức `ultra`) & Biện pháp bù trừ

Trợ lý phản biện độc lập `tdq-reviewer` (tệp `docs/tdq/artifacts/2026-11-29-1945-tai-thiet-ke-agy-nhanh/t3-1-redteam.md`) đã tấn công toàn bộ bản thảo ban đầu và phát hiện **8 lỗ hổng (`5 Critical · 3 High`)**. Tất cả 8 phát hiện đều đã được tích hợp biện pháp bù trừ trực tiếp vào §3 và §4.2 ở trên mà vẫn giữ chi phí gần 0 trên Fast Path:

| Mã | Mức độ | Phản biện của Red-Team độc lập | Biện pháp bù trừ đã cập nhật vào thiết kế đích |
|---|---|---|---|
| **AV-1** | **Critical** | Xóa `PreInvocation`/`PostInvocation` làm mất luôn kênh gửi nhắc mềm `PA2` (vì AGY `PreToolUse` không có sync `additionalContext`) | Không dùng hàng đợi nhắc trễ trên AGY v2; tách rõ 3 kênh native: `overwrite` (tự sửa tham số + host gắn thông báo), `ask`/`force_ask` (xác nhận native), và `rules/domain-*.md` (`model_decision`) |
| **AV-2** | **Critical** | Model yếu (`flash`) dễ xếp nhầm tác vụ nhạy cảm vào Fast Path và tái diễn ca `play3clone` sửa code khi chưa duyệt (`soul.md:47`) | Đưa ngưỡng số khách quan (`<= 2` file, `<= 30` dòng, loại trừ auth/payment/schema/investigate) + ví dụ `RIGHT/WRONG` vào Mẫu 1 `AGENTS.md`, kèm `--edit-guard` O(1) chặn sửa code khi `state.json` đang mở cổng duyệt |
| **AV-3** | **Critical** | Xóa matcher `edit_file` làm sụp đổ `[TDQ:SCOPED-WRITE]` cho `tdq-explorer` và `tdq-qc-tester` (host `tools:` allowlist không lọc theo đường dẫn) | Agent đọc thuần (`tdq-reviewer`, `tdq-security-reviewer`) xóa hẳn tool ghi khỏi `tools:` (0 hook); agent cần ghi shard (`tdq-explorer`, `tdq-qc-tester`) được bảo vệ bằng `--edit-guard` O(1) |
| **AV-4** | **Critical** | Tuyên bố chặn sửa tay `state.json`/`.tdq-runtime/` nhưng bản thảo chỉ móc `run_command` | Gộp khóa bảo vệ `state.json` và `.tdq-runtime/**` vào chính matcher `--edit-guard` trong Mẫu 3 `hooks.json` |
| **AV-5** | **Critical** | Mâu thuẫn: hứa dùng `ask` cho MCP `destructive` nhưng lại xóa trắng matcher `mcp_.*` | Thêm matcher regex hẹp `--mcp-guard` chỉ bắt đúng MCP verb phá hủy + `call_mcp_tool` + `start_lsp`/`blast_radius` (95% MCP đọc vẫn 0 lần gọi hook) |
| **AV-6** | **High** | Mẫu 3 hardcode `bin/tdq-dispatch.exe` gây lỗi `cmd /c` fail-open trên Windows và hỏng trên macOS/Linux; `protocol.rs` chưa có `DecisionKind::Ask/ForceAsk` | Installer sinh đường dẫn `<INSTALLER_BIN>` theo từng OS và đưa nâng cấp `DecisionKind::Ask/ForceAsk` lên đầu Pha 1 |
| **AV-7** | **High** | Bỏ kiểm soát `start_lsp`/`blast_radius` dẫn lại nguy cơ crash `0xc0000409` và treo LSP 1,800 giây | Gộp `start_lsp`/`blast_radius` vào `--mcp-guard` dùng **`overwrite`** (tự điền `language_id` đơn ngữ & ép `scope="exported"`, `include_transitive=false`) |
| **AV-8** | **High** | Bỏ hoàn toàn `Stop` ở Deep Path dễ quên test/DoD/Archify HTML; dùng `Workspace: share` cho nhiều writer gây đua ghi git | Giữ `Stop --deep-only` Rust O(1) (0 ms khi `idle`) và bắt buộc dùng `Workspace: branch` (cấm `share`) khi nhiều subagent cùng ghi mã |

---

## 6. Lộ trình triển khai đề xuất (cho request code tiếp theo nếu bạn duyệt)

1. **Pha 1 — Quick Win (2–3 ngày, hạ độ trễ ngay ~70%):** Xóa khối TDQ `8.4 KB` trong `~/.gemini/GEMINI.md`, bổ sung `DecisionKind::Ask/ForceAsk` vào `protocol.rs`, rút `hooks.json` về cấu trúc O(1) gọi thẳng `<INSTALLER_BIN>` (bỏ `node.exe` launcher, bỏ `PostToolUse`/`PostInvocation`/`PreInvocation` động, giữ `--edit-guard` O(1) + `--mcp-guard` regex hẹp + `Stop --deep-only`), áp dụng `PA2` (`--profile guided`, tách `[TDQ:MCP-POLICY]`, user trust `~/.tdq/mcp-policy.json`), và mở Fast Path có ngưỡng số rõ ràng.
2. **Pha 2 — Tái cấu trúc `AGY-Native v2` (5–7 ngày):** Xóa toàn bộ 209 tệp đa-host/legacy/`.pyc`, hợp nhất 12 skills → 5 progressive skills (`tdq-deep`, `tdq-spec`, `tdq-plan`, `tdq-qc-report`, `tdq-setup`), thu gọn 8 agents → 4 agents (xóa hẳn tool ghi ở `tdq-reviewer` / `tdq-security-reviewer`), thay `tdq_team.py` worktree bằng native `Workspace: branch` + `run_workflow`.
3. **Pha 3 — Chuẩn hóa & Kiểm chứng thực đo (2–3 ngày):** Đo lại benchmark tốc độ Trước → Sau trên 3 kịch bản (A/B/C) và đối chứng với Antigravity gốc; cập nhật `docs/kien-truc.md`, build binary Rust mới và cài cập nhật cho Antigravity local + máy `haolt`.

---

## Thời gian

Request `2026-11-29-1945-tai-thiet-ke-agy-nhanh` · lane full · opened at 2026-11-29T19:47:39+07:00

| Phase | Wall clock | API request | Tool wait | Background job | Observed union | Unattributed | Times entered |
|---|---|---|---|---|---|---|---|
| idle | 0s | — [partial] | — [partial] | — [unavailable] | — [partial] | — [partial] | 1 |
| analyze | 6 min | — [partial] | 2 min [partial] | — [unavailable] | 2 min [partial] | 5 min [partial] | 1 |
| spec | 5 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 4 min [partial] | 1 |
| plan | 3 min | — [partial] | 1 min [partial] | — [unavailable] | 1 min [partial] | 1 min [partial] | 1 |
| implement | 20 min | — [partial] | 10 min [partial] | — [unavailable] | 10 min [partial] | 10 min [partial] | 1 |
| Total | 34 min | — [partial] | 14 min [partial] | — [unavailable] | 14 min [partial] | 20 min [partial] |  |

Model compute time is unavailable (`model_giay=null`). API includes network/provider latency; tool time is host wait. Observed metrics may overlap; unattributed time is not assumed user/model time.
Transcript attribution: project_window. Complete covers selected supported observations only.
- api_request_seconds: missing_pairs,unreadable_or_uncertain_source;no_confirmed_span_in_window
- tool_call_seconds: unreadable_or_uncertain_source
- background_job_seconds: schema_has_no_confirmed_lifecycle
- observed_union_seconds: missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source
- unattributed_seconds: wall_minus_observed_union;missing_pairs,unreadable_or_uncertain_source;unreadable_or_uncertain_source

## Thân PR (soạn sẵn)

**Tóm tắt:** Phân tích định lượng 4 gốc rễ gây chậm của TDQ Workflow (thuế thủ tục, độ trễ hook Windows, phình prompt/KV-cache, gánh nặng đa-host), tổng hợp 11 nguồn nghiên cứu AI/Prompt 2025–2026 và 18 năng lực native Antigravity 2.0 để đề xuất tái thiết kế `TDQ-AGY Ultra-Fast` (kèm bộ prompt/rule mẫu và phản biện Red-Team mức `ultra`), chưa sửa mã nguồn.
**Trước/Sau:** Chưa sửa mã nguồn; xem bản trực quan Archify HTML tại `docs/tdq/reports/2026-11-29-1945-tai-thiet-ke-agy-nhanh.html`.
**Đã kiểm:**
- `QC-I1` & `QC-I2`: 65/65 bằng chứng nội bộ/web xác minh khớp đĩa & URL thật, 0 tệp ngoài `docs/`
- `QC-I3`: vòng Red-Team độc lập (`tdq-reviewer`, mức `ultra`) phản biện rủi ro tụt chất lượng
- `QC-I4` & `doc_lint.py`: exit 0 trên brief, spec, plan, report và kiểm hợp đồng 2 skill `antigravity-guide`, `agy-customizations`
**Rủi ro hồi quy:** Không có (chỉ bổ sung tài liệu phân tích, nghiên cứu và đề xuất dưới `docs/`).
<!-- tdq-archify-binding:start -->
<!-- manifest: 2026-11-29-1945-tai-thiet-ke-agy-nhanh.manifest.json -->
<!-- manifest_digest: f5a6a0faec94f6133f8c27ba1e0dc50c23c3afb5316c7e43b83258b9c8eecdf1 -->
<!-- tdq-archify-binding:end -->