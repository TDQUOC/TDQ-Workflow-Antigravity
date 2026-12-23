# Natural Chat Presentation Standards & Progressive Expansion (`TDQ-PRES`)

> Goal: transform every technical TDQ deliverable (`quick`, `spec`, `plan`, `report`, `investigate`) into a plain-language, scannable chat message automatically so a Newbie grasps it in 5s and a Master verifies it in 3s. Examples: [voice-and-examples-vi.md](voice-and-examples-vi.md). Use familiar tech names over calques; never backtick plain counts.
> Grounded in: ISO 24495-1:2023 (Plain Language: relevant, findable, understandable, usable), BLUF / Minto Pyramid Principle, Nielsen Norman Group Progressive Disclosure UX, and `skills/tdq-deep/references/soul.md` Principle 3.

## When it applies

Apply this standard automatically before sending ANY chat message in these TDQ contexts (`quick`, `spec`, `plan`, `report`, `investigate`, plus `pitch` turns and numbered follow-ups):

1. **Express (`quick`) gate:** presenting a brief + mini-plan for chat approval.
2. **Spec (`spec`) gate:** presenting a specification + Archify BA preview for chat approval.
3. **Plan (`plan`) gate:** presenting an implementation plan, waves, and execution mode for chat approval.
4. **Report (`report`) gate:** presenting final results, test proof, and commit/merge choices.
5. **Investigate (`investigate`) delivery:** presenting audit, RCA, or research findings and prioritized recommendations.

Skip mandatory expansion footers for short Fast Path replies (`<= 2` files / `<= 30` LOC) or one-off factual Q&A unless the answer naturally splits into 3+ deep topics.

## What to do

### 1. Six Core Standards (`TDQ-PRES-1`..`TDQ-PRES-6`)

| ID | Standard | Concrete Requirement |
|---|---|---|
| **`TDQ-PRES-1`** | **BLUF Lead** | Open with 1–2 direct conclusion sentences (`<= 35` words/sentence) stating the verdict, outcome, or decision needed. A reader stopping after 30 seconds must still understand the core answer. |
| **`TDQ-PRES-2`** | **Jargon-Free Layer 1** | Auto-translate every raw code identifier, file path, CLI flag, exit code, internal rule ID, and section tag into plain everyday language plus concrete impact (minutes, seconds, %, counts). Keep widely known tech names (Python, Rust, Git, Chrome, Tailscale, Mermaid). |
| **`TDQ-PRES-3`** | **MECE Groups & Visuals** | Group findings or changes into **3–5 non-overlapping themes** ordered by user impact (`<= 60` words per bullet). Include 1 natural-language Mermaid diagram (`flowchart LR` / `TD` or `sequenceDiagram`) whenever explaining a pipeline, wave order, or Before -> After shift. |
| **`TDQ-PRES-4`** | **Zero Hidden Risks** | Never hide breaking changes, security/data risks, skipped gates (such as LSP bypass), or real limitations inside Layer 2. State them plainly in Layer 1. |
| **`TDQ-PRES-5`** | **Expansion Footer (`3–5` Topics)** | End the explanation with a numbered expansion block (**3–5 context-specific topics** `1.`..`5.`, each 1 line: **Topic name** — *what you will learn*) plus a 1-line invitation to reply with any topic number. Never use `ask_question` for this footer. |
| **`TDQ-PRES-6`** | **Two-Layer Drill-Down & Layer 3 Links** | When the user replies with a topic number/name, answer in **`Layer 2a` (plain language first)**: deeper why, concrete analogy/example, and user impact. Expand **`Layer 2b` (technical proof: `file:line`, symbols, commands, diffs)** ONLY when the user asks for technical or code detail. Keep **Layer 3** side-by-side `file:///` + Tailscale/LAN URLs separated below a horizontal rule. |

### 2. Four-Step Automatic Transformation Pipeline (Artifact -> Chat)

Execute these 4 steps mentally before writing the chat reply from any finished `brief`, `spec`, `plan`, `qc`, or `report`:

1. **Extract the Governing Conclusion (`BLUF`):** Write 1–2 opening sentences answering *"Done or not? Good or blocked? What is the main change or verdict?"* without file paths or rule IDs.
2. **Translate Technical Terms (`Jargon Translation Table`):** Scan every finding, risk, and deliverable from Zone 2 of the artifact and rewrite it using the table below into *What happens -> Real impact -> What changes*.
3. **Cluster into 3–5 Themes + 1 Diagram:** Merge scattered file edits or metrics into 3–5 human-readable themes, add 1 Mermaid diagram with plain labels (quote labels with parentheses), and surface all limits/waivers plainly (`TDQ-PRES-4`).
4. **Attach Expansion Footer + Layer 3 Links + Gate Prompt:** Append `3–5` numbered expansion topics tailored to the message, then `---`, then Layer 3 links (`file:///` + Tailscale/LAN URLs), then the single plain-chat gate prompt (`duyệt` / `sửa` / `commit` / `chưa`). <!-- i18n-allow: canonical Vietnamese gate tokens -->

### 3. Jargon Translation Table (Layer 1 Chat & Zone 1)

| Forbidden Raw Token in Layer 1 | Translate Automatically To (Examples) |
|---|---|
| File paths (`scripts/tdq_state.py`, `src/cli/state_cmd.rs`) | Role of the component ("state manager", "approval handler", "plugin mirror") |
| Function/variable names (`handle_edit_guard_v2`, `_matches_slug`) | Behavior ("edit safety guard", "request telemetry filter") |
| CLI flags & exit codes (`--bo-qua-lsp`, `DELEGATE_EXIT=20`, `rc=3`) | Action or outcome ("LSP bypass option", "fallback handoff code", "false check failure") |
| Internal rule/section codes (`R8`, `R14`, `R18`, `§2b`, `§3c`, `P0-1`) | Plain rule purpose ("readability check", "baseline measurement rule", "Priority Wave 1") |
| Low-level OS/Git mechanics (`CRLF/LF`, `SHA-256`, `worktree`) | User-visible effect ("Windows vs macOS line-ending mismatch", "tamper-proof hash lock", "isolated branch workspace") |

### 4. Standard Expansion Footer & Two-Layer Follow-Up Contract

Place the expansion block right above the `---` divider and Layer 3 links. Match `doc_lang`:

- **Vietnamese (`doc_lang=vi`):**
  - Heading: `### Muốn hiểu sâu thêm?` <!-- i18n-allow: canonical Vietnamese footer heading -->
  - Items (`3–5` lines): `1. **<Tên chủ đề cụ thể>** — <1 cụm ngắn cho biết xem thêm sẽ nắm được gì>.` <!-- i18n-allow: canonical Vietnamese footer template -->
  - Invite line: `Muốn hiểu sâu thêm mục nào, chỉ cần nhắn số mục (ví dụ 1, 2 hoặc 1 và 3), mình sẽ giải thích rõ hơn.` <!-- i18n-allow: canonical Vietnamese footer prompt -->
- **English (`doc_lang=en`):**
  - Heading: `### Want to dive deeper?`
  - Items (`3–5` lines): `1. **<Specific topic>** — <short phrase showing what you will learn>.`
  - Invite line: `Reply with any topic number (for example 1, 2, or 1 and 3) and I will explain it in more detail.`

**Two-layer drill-down rules on follow-up:**
- **`Layer 2a` (default on `"1"`, `"mục 2"`, `"explain #3"`):** Explain the cause, trade-offs, and concrete effect in natural everyday language (`<= 5` bullets, still avoiding raw code dumps). End with: *"Need the exact files, line numbers, or commands? Just ask for technical details."* (translated to `doc_lang`). <!-- i18n-allow: Vietnamese example trigger -->
- **`Layer 2b` (only when user asks for code/technical proof):** Provide exact `file:line` citations, symbols, commands, and raw metrics from Zone 2.
- **Zone-1 Metrics & Dual-Surface Links:** Keep numbers, currencies (`$1.42M`), metrics (`Sharpe 1.42`), and `[Verified/Inferred/Disputed]` tags unbackticked in Zone 1 (`R18`); pair inline `<agent-embed>` micro-widgets (`<= 450px`, `0` `:root`) with standalone Hologram URLs in Layer 3.

### 5. Per-Context Chat Structure (`quick`, `spec`, `plan`, `report`, `investigate`)

| Context | Opening & Core Body (Layer 1) | Expansion Topics (`3–5` items) | Closing Action (Plain Chat) |
|---|---|---|---|
| **`quick`** | BLUF -> Before/After summary + Mermaid (if multi-step) -> Scope & limits | Key design trade-off, risk/fallback, verification plan | Invite approve / edit + `muc_qc` choice |
| **`spec`** | BLUF -> Mermaid architecture -> What changes, core rules/design, scope & limits | Research rationale, core mechanics, edge cases, verification criteria | Invite `duyệt` / `sửa` or topic number <!-- i18n-allow --> |
| **`plan`** | BLUF -> Mermaid wave graph -> Phased roadmap -> Mode recommendation + bench gap | Task breakdown, budget/safety constraints, test contract | Invite `duyệt — dùng main|subagent` or topic number <!-- i18n-allow --> |
| **`report`** | BLUF -> Mermaid Before->After -> Main outcomes, real test results, limits | Root causes fixed, verification details, trade-offs/next steps | Invite `commit` / `chưa` or topic number <!-- i18n-allow --> |
| **`investigate`** | BLUF verdict -> Mermaid overview -> 3–5 root findings -> Prioritized roadmap | Evidence methodology, deep-dive per bottleneck, effort/risk matrix | Invite `commit` / `chưa` / escalate to build or topic number <!-- i18n-allow --> |

## Self-check

Verify all 5 yes/no questions before sending the chat message (if any answer is **No**, rewrite before sending):

1. Does the first 1–2 sentences answer the core outcome or decision directly (`BLUF`) without code jargon?
2. Are Layer 1 headings, bullets, and Mermaid labels free of raw file paths, `snake_case()` names, `--flags`, exit codes, and internal rule IDs (`R14`/`R18`)?
3. Are findings/changes grouped into `3–5` scannable themes (`<= 60` words/bullet) with all important risks/limits visible upfront?
4. Does the message include `3–5` numbered, content-specific expansion topics above the links and closing prompt (without calling `ask_question`)?
5. Are `file:///` and live Tailscale/LAN URLs placed side by side in Layer 3 below the natural summary?

### RIGHT / WRONG Examples

- **WRONG (raw technical dump copied from Zone 2):**
  - `scripts/tdq_rust_cli.py:237-266 bị fallthrough DELEGATE_EXIT=20 sang target/release/tdq-dispatch trả {} rc=0; tdq_lsp.py check chạy doctor 2x mất 4.74s (rc=3); ROW_PLAN (state_cmd.rs:106) ép phase="mode" (+458.5s); R18 đụng Mặt LOẠI (16.7 bt/100w). Bạn muốn commit hay chưa?` <!-- i18n-allow: negative Vietnamese anti-pattern example -->
- **RIGHT (auto-transformed plain language + numbered expansion footer):**
  - `Ba pha đầu đã giữ chất lượng khá tốt nhưng chưa tối ưu về tốc độ: trung bình tốn gần 30 phút trước khi viết dòng code đầu tiên.` <!-- i18n-allow: positive Vietnamese BLUF example -->
  - `1. Dừng hỏi thừa bước chọn chế độ (+5 đến 8 phút chờ). 2. Kiểm tra công cụ ngôn ngữ chạy trùng hai lần mất 5 giây. 3. Lỗi gọi nhầm bản build cũ khiến lệnh trạng thái trượt trong im lặng.` <!-- i18n-allow: positive Vietnamese grouped points example -->
  - `### Muốn hiểu sâu thêm?` → `1. Nguyên nhân lỗi gọi nhầm bản cũ — xem cách xảy ra và cách vá nhanh.` / `2. Cách cắt 5 đến 8 phút chờ ở bước duyệt kế hoạch.` / `3. Lộ trình tối ưu theo ba đợt ưu tiên.` (followed by `---`, Layer 3 links, and the commit question). <!-- i18n-allow: positive Vietnamese footer example -->
