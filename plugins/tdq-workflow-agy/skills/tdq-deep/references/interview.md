# Plain-Chat Interview 2.0 & Gate Boundaries

> Goal: resolve outcome-changing ambiguities in plain chat via 100% Pure Markdown Tables, zero meta noise, and deterministic gate checks before Spec or Plan drafting.

## 1. Plain-Chat Everywhere Contract (`ask_question` UI Disabled)

- **Hard-Disabled UI (`disable_ask_question_ui = true`, `question_ui_mode = "markdown_table"`):** Rust `PreToolUse` denies `ask_question` globally (override via `docs/tdq/config.json` or `TDQ_DISABLE_ASK_QUESTION_UI=0`).
- **Unified Channel:** Run discovery rounds, back-edges (`spec §7`, `plan` unknowns), `/tdq-setup` consent, pauses, and approval gates (`quick`, `spec`, `plan`, `commit`) in **Plain Chat** and STOP.
- **Interview UI vs Report Hologram:** Interviews use **100% Pure Markdown Tables (`0` `<agent-embed>` or HTML widgets)**. Dual-surface `<agent-embed>` + standalone Hologram HTML applies ONLY to Data/Arch reports (`tdq archify render`) with self-contained inline CSS (`0` CDN Tailwind `cdn.tailwindcss.com`).

## 2. Three Sub-Stages Inside `phase=analyze`

Keep `phase = "analyze"` in `state.json` (schema v6):

1. **`analyze:recon` (Codebase-First):** Run `B0` (`tdq skill --match`), `B1` (`LSP -> Grep -> Graphify`), `tdq domains route` (`<= 3` `diagnostic_probes` in `.tdq-runtime/domain-probes.json`), and `B3` ([product-discovery.md](product-discovery.md)). Never ask repo-readable facts; summarize them in 1 line.
2. **`analyze:discovery` (Substantive · 0% Meta):** Exclude `muc_qc`, Swarm opt-in, and config (`swarm.ask_on_open` defaults to `false`; invoke Swarm only when user asks `/swarm`). Walk open branches by EVPI (affecting Spec `§1c`, `§3`, `§4`, or `§6`), pulling active `diagnostic_probes` and Pre-mortem traps into rounds.
3. **`analyze:settle` (Smart `muc_qc` & `R21` Gate):** Derive `muc_qc` (`A2`/`A4`/security/core -> `ultra`, `L2 build` -> `full`, `L1 quick` -> `lite|full`; never `off`), print 1 overrideable line, and set `muc_qc`. Save settled choices and `### Giả định & Bẫy` <!-- i18n-allow --> in `docs/tdq/brief/<slug>.md`, then set `brief_file`.

## 3. Adaptive Depth Budget

| Depth Tier | Trigger | Budget | Escalation / Exit |
|---|---|---|---|
| **L0 Fast Path** | `<= 2` files / `<= 30` LOC, `0` choices/exclusions | `0` rounds | Direct execution |
| **L1 Express (`quick`)** | Bounded change, clear core behavior | `<= 1` round (`1–3` probes) | Upgrade `full` if `>= 2` open branches |
| **L2 Standard (`full`)** | Multi-module `A1`/`A3` feature/refactor | `1–3` rounds (`<= 4`/round, cap `10`) | Stop when `open_branches == 0` |
| **L3 High-Risk (`full`)** | `A2`, `A4` auth/billing/PII, security, core | `2–4` rounds (`<= 4`/round, cap `14`) | `chốt mặc định` from Round 2+ <!-- i18n-allow --> |

## 4. Pure Visual Markdown Table Standard (`2B` Only · `0` Widgets)

Render every round as **100% Pure Markdown** (`0` `<agent-embed>`, `0` `interview-r<k>-widget.html`):

1. **Header & Context Framing:** Start with `### Phỏng vấn khám phá — Vòng <k> (chưa khóa Spec)` <!-- i18n-allow --> (`### Discovery Interview — Round <k> (Spec not locked)`), plus a warm 2–3 line summary of confirmed repo facts. Never leak internal `B3 Mirror`, `Bucket`, `Mặt CHỌN`, or `A1..A5` labels into user-facing chat. <!-- i18n-allow -->
2. **Three Question Types (`<= 4` Qs/round):**
   - **Contrastive Trade-off (`A / B` + Grounded Recommendation):** Natural 3-column table (`Lựa chọn | Điểm được | Điểm cần cân nhắc`) written in clear everyday phrasing without telegraphic truncation; mark technical winners **`Đề xuất`** with a warm **`Góc nhìn đề xuất`** blockquote (`Vì sao đề xuất [X]:` + `Chỉ chọn [Y] nếu:`; NEVER a bare badge), or add **`Mặc định an toàn`** on neutral choices. <!-- i18n-allow -->
   - **Assumption Challenge (`Giả định`):** Blockquote stating riskiest assumption for confirm/reject. <!-- i18n-allow -->
   - **Open Pre-mortem Probe (`Kịch bản hỏng`):** Direct failure/edge question without fake options. <!-- i18n-allow -->
3. **Footer & Echo Lock:** Invite shorthand (`1A 2A ...`) plus `chốt mặc định` <!-- i18n-allow --> from Round 2+. On brief replies (*"pick safest"*), lock the safest default and log the risk in Brief `### Giả định & Bẫy` <!-- i18n-allow -->.

<!-- i18n-allow: compact Vietnamese 2B discovery round Markdown table example -->
```markdown
### Phỏng vấn khám phá — Vòng 1 (chưa khóa Spec)
Mình đã kiểm tra mã nguồn và thấy <1–2 dòng sự thật thực tế>. Trước khi lên đặc tả, mình cần bạn chốt nhanh <N> điểm sau:

#### 1. <Câu hỏi ngắn gọn, dễ hiểu>?
| Lựa chọn | Điểm được | Điểm cần cân nhắc |
|---|---|---|
| **1A — <A> (`Đề xuất`)** | <lợi ích thực tế> | <chi phí hoặc rủi ro chính> |
| **1B — <B>** | <lợi ích thực tế> | <chi phí hoặc rủi ro chính> |
> **Vì sao đề xuất 1A:** <lý do ngắn gọn, tự nhiên> · **Chỉ chọn 1B nếu:** <điều kiện cụ thể>.
> *(Hoặc ngang ưu tiên: **Mặc định an toàn:** `2A` vì dễ đổi lại sau.)*

Bạn chỉ cần nhắn nhanh (`1A 2A`) hoặc diễn đạt tự do theo ý mình nhé.
```

## 5. 7-Axis Radar & Exit Gates (`slug >= 2026-12-13-0000`)

- **7 Axes & ISO/IEC 25010:** Ask unresolved numeric/milestone probes (`Scope`, `Output`, `Data`, `Errors`, `Scale`, `Compat`, `Ops`); never abstract labels (*"minimal vs pro"*).
- **Gate (`R21` + `analyze_chat_turns >= 1`):** `Stop` increments `analyze_chat_turns` on `analyze` chat turns. `set phase=spec` and `approve quick` require `R21` Brief (`## Nguyên văn`, `### B3`/`### Phạm vi đã chốt`, `### Giả định & Bẫy`, `## Hỏi đáp` <!-- i18n-allow -->) AND `analyze_chat_turns >= 1`, unless `--no-ask-reason <prd|deterministic|followup>` matches `<!-- interview-skip: <type> — <reason >= 20 chars> -->` and `>= 2` risks.
- **Back-edge & `phase="mode"`:** `§7`/Plan unknowns reopen Section 4 in plain chat. `approve plan` sets `implement_mode` from `--mode`, state, or `Mode thực thi:` (`phase="mode"` -> `tdq state modes --json`, STOP, only if unset everywhere). Run `escalate-to-build` before `src/` edits on `investigate`, and `reset-breaker` after fixes. <!-- i18n-allow -->

### RIGHT / WRONG
- **RIGHT:** `recon` -> plain 2–3 line framing (no leaked internal labels) + `2B` Pure Markdown Tables (`Lựa chọn | Điểm được | Điểm cần cân nhắc` <!-- i18n-allow -->, `0` `<agent-embed>`, `0` Meta Qs) -> STOP -> `muc_qc` -> `R21` Brief -> `spec`.
- **WRONG:** Never emit `<agent-embed>` / `interview-r<k>-widget.html` or CDN Tailwind in interviews; never call `ask_question` (blocked by `PreToolUse`); never mix Meta config into Round 1 or skip `analyze` without verified exemption.
