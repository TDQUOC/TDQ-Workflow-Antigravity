# Shape of a block spoken to the user
<!-- muc-luc-dong:
  Two-Tier Presentation Standard (Layer 1 vs Layer 2)=18-30 · Table of contents=31-39 ·
  The seven places this shape is mandatory=40-44 · The six components (all six, in order)=45-73 ·
  The eight decoration rules=74-113 · Hard rules=114-141 · Plain-Language Narrative Rule=142-158 ·
  Bảng ký hiệu và ví dụ TRƯỚC/SAU=159 (i18n-allow)
-->

Applies to **every** place where TDQ asks a question or presents a result to the user. The reader
is an end user, not a colleague from the trade: they need to know what they are looking at, where
the details are, and how to answer.

Language: every word of the block is written in the language of state field `doc_lang` (default
`vi`). The rules below shape it; they never dictate the wording. Every Vietnamese string quoted
here is a SAMPLE of the shape in the default language, not a string to copy when `doc_lang`
is something else.

## Two-Tier Presentation Standard (Layer 1 vs Layer 2)

Every user output splits into **Layer 1 (Reader Front)** and **Layer 2 (Technical OBD Port)**:

| Surface | Layer 1 Hard Ceilings (Grasp in 10–15s) | Layer 2 Location (100% Audit) |
|---|---|---|
| Chat reply | 8–16 lines, <= 25 words/bullet, <= 6 backtick pairs/100 words, 0 wrapped plain numbers, <= 3 links | Behind `Xem đầy đủ tại:` <!-- i18n-allow --> |
| `.md` (`spec`/`plan`/`report`) | Strictly `> **Tóm tắt dễ hiểu:**` (<= 120 words, sentences <= 35 words, <= 6 backtick/100w, 0 raw `path:line`, <= 2 `·`/line) <!-- i18n-allow --> | Sections `§1`–`§4`, `qc.md`, timing tables |
| Archify HTML | Domain action labels in diagram nodes/edges and Vietnamese UI chrome when `doc_lang=vi` | Node `detail` drawer and sources |

Never copy Layer-2 file lists, CLI flags, SHAs, or timing tables verbatim into chat or top `.md` summaries.
See [user-facing-block-vi-du.md](user-facing-block-vi-du.md) for side-by-side Before/After contrast.

## Table of contents

- The seven places this shape is mandatory
- The six components (all six, in order)
- The eight decoration rules
- Hard rules
- The symbols allowed
- Examples

## The seven places this shape is mandatory

The pipeline question · every interview round · the spec approval gate · the plan approval gate ·
the mode gate · the express-lane approval gate · the commit question closing a request.

## The six components (all six, in order)

| # | Component | Presentation used |
|---|---|---|
| 1 | Opening line | plain prose, no bold, no bullet |
| 2 | Body | bold field label `**Label:**` + a `- ` bullet per item once there are 2 or more |
| 3 | File path | the lead-in `Xem đầy đủ tại: ` stays bare, the path goes in backticks | <!-- i18n-allow: sample string of the default language -->
| 4 | Separator rule | exactly one `---` line, one blank line above and below |
| 5 | Answer block | bold heading, one blank line, then the `➤` line as its last line |
| 6 | Closing rule of the turn | one `---` line under the `➤` line, the last line of the message |

1. **Opening line** — 1–2 sentences saying what was just finished and what the user is invited to
   do. Address the user directly, neutral tone. No internal jargon unless explained on the spot.
2. **Body** — a real summary, enough to decide without opening the file. Short sentences, bullets.
3. **Full file path** — a line of its own, shaped `Xem đầy đủ tại: <path>`. Drop this line when <!-- i18n-allow: sample string of the default language -->
   the block is not tied to a file.
4. **Separator rule** — one `---` line separating the answer block from everything above.
5. **Answer block** — a bold heading, then the `➤` line. Nothing is written below it except
   component 6, and no other text ever comes between the two.
6. **Closing rule of the turn** — one `---` line, one blank line above it, sitting under the `➤`
   line as the very last line of the message. It is what tells the reader the turn is over and
   the block rendered whole. The character is three hyphens `---`, the only form a terminal, the
   app and the extension all draw as a rule running the full width. Three em dashes `———`, three
   underscores, or any box-drawing character are NOT that line: they render as three letters of
   fixed length that do not reach the edge, so they are banned here.

**Component 6 closes EVERY turn, not only a turn holding a block.** An answer with no gate, no
options and no file path still ends on that rule. It is a property of the turn, not of the block.

## The eight decoration rules

Use only markdown that renders on all three surfaces (terminal, app, extension). Decoration means
**adding markup characters**, never rewriting words: the eight rules below allow no word of the
content to be changed, removed or added.

1. Bold field labels, **with the colon INSIDE the pair of stars**: `**Mục tiêu:** nội dung`. <!-- i18n-allow: sample string of the default language -->
   Putting the colon outside breaks every running string search for `Mục tiêu:`. <!-- i18n-allow: sample string of the default language -->
2. A field with 2 or more items → one item per line, opening with `- `. Below 2 items it stays on
   the label line; never break a single item out into a bullet.
3. Paths go in backticks, the lead-in `Xem đầy đủ tại: ` stays bare — that way the line still <!-- i18n-allow: sample string of the default language -->
   matches every old search.
4. Reserve backticks strictly for CLI commands, paths on `Xem đầy đủ tại:`, or Layer-2 technical symbols — never wrap plain numbers, counts, percentages, or everyday Layer-1 words in backticks. <!-- i18n-allow -->
5. Keep the `---` rule with exactly one blank line above and below. Never swap it for another
   drawing character.
6. An option list keeps the shape `- A (đề xuất): nội dung`, one option per line; bold is allowed <!-- i18n-allow: sample string of the default language -->
   only inside the content part, never on the `- A (đề xuất): ` part itself. <!-- i18n-allow: sample string of the default language -->
7. The `➤` line keeps every byte as it is and is always the last line of the block.
8. **Every question carrying an option list is numbered.** The question line opens with
   `<số>. ` — `1.`, `2.`, `3.` — counting continuously across the whole block, and the numbering <!-- i18n-allow -->
   applies even when the block holds exactly ONE question. No exception for the single-question
   case: the user answers by pairing the number with the letter (`1a`, `2b`), and a letter with
   no number in front of it is ambiguous the moment a second question appears. Sample shape,
   written in the default language:

   <!-- i18n-allow: sample of the shape in the default language -->
   ```
   1. <Câu hỏi thứ nhất>
   - A (đề xuất): <phương án> — <hệ quả>
   - B: <phương án> — <hệ quả>

   2. <Câu hỏi thứ hai>
   - A (đề xuất): <phương án> — <hệ quả>
   - B: <phương án> — <hệ quả>
   ```

   The number never restarts inside one block: two question lists in one message are `1.` and
   `2.`, never `1.` twice. Merging two questions into one numbered item is banned too — one
   number per question the user has to answer separately.

## Hard rules

- **Prefer the native question UI (`AskUserQuestion`) for EVERY question and approval gate.**
  Applies across pipeline, interview, QC level, mode, spec/plan/quick, deviation, and commit.
  - **Document gates (brief, spec, plan, report):** print the plain-language summary and
    `Xem đầy đủ tại:` link in chat first. Then open `AskUserQuestion` with concise choices. <!-- i18n-allow: canonical lead-in label -->
  - **CLI fallback:** hosts without a native UI tool (Gemini CLI, Copilot CLI, Codex CLI, Aider)
    automatically fall back to numbered chat options (`1.` + `- A (đề xuất): ...` + `➤`), <!-- i18n-allow: sample option template in the default language -->
    then **end the turn** and wait for reply in chat. Recording: [approval.md](approval.md).
- **No emoji** in any component. The `➤` character stays; it is not an emoji.
- Several options → **exactly one line per option**, shaped `- A (đề xuất): nội dung`. <!-- i18n-allow: sample string of the default language -->
  Merging options into a paragraph is banned.
- Terms only a professional understands (`mode`, `subagent`, `lane`, `phase`) → explain them on
  the spot in a short clause; never make the user go and look them up.
- The answer block comes last of the block. The only thing under it is the closing rule of
  component 6; anything else printed there breaks the shape.
- The turn keeps running after this block was printed → reprint it **word for word, 100%** in the
  last message (rule §1 item 5 of [SKILL.md](../SKILL.md)).
- **Layer-1 Check:** Before sending chat or saving `.md`, unwrap numbers and move `path:line` or variable names behind `Xem đầy đủ tại:` or §2+. <!-- i18n-allow -->
- **Self-check before sending — mandatory, never skipped.** The block holds at least one option
  list → read your own draft back and answer these three before the message goes out:
  1. Does every question line open with its number (`1.`, `2.`, …)? A single question counts too.
  2. Do the numbers run continuously across the whole block, with no repeat and no gap?
  3. Does every option sit on its own line, opening with `- ` and an UPPERCASE letter?
  Any answer is "no" → fix the draft, do not send it. This check exists because the numbering
  rule got broken in practice while the rule itself was already written down: it lived only in
  the skill files that ask questions, and nobody re-read the draft before sending.

## Plain-Language Narrative Rule

Applies to **every** `spec`, `plan`, `report`, and `quick` summary — both the chat block and
the top blockquote (`> **Tóm tắt dễ hiểu:**` only — never `Tóm tắt nhanh:`). <!-- i18n-allow: canonical top summary label in the default language -->

1. **10–15 seconds readability:** Write so any reader — developer or non-specialist — grasps
   what changed, why, and what works in 10–15 seconds without asking "tóm tắt lại dễ hiểu hơn". <!-- i18n-allow: sample user follow-up phrase -->
2. **Tell the story arc (`Trước` → `Sau` → `Kết quả`):** Start with plain cause-and-effect <!-- i18n-allow: canonical narrative arc markers -->
   prose: what pain existed before (`Trước đây:`), what changes now (`Sau khi làm xong:`), and <!-- i18n-allow: sample narrative lead-ins in the default language -->
   the outcome (`Kết quả`). Keep internal jargon explained inline when first named. <!-- i18n-allow -->
3. **Breathe, never pack middle-dot (`·`) walls:** Give each main point one clear bullet with
   a plain-language label (`**Nhãn ngắn:**`). Express key numbers naturally in prose instead of <!-- i18n-allow: sample label formatting -->
   compressing 4–5 facts onto one middle-dot (`·`) line. Keep long paths, CLI flags, and dense
   tables behind `Xem đầy đủ tại:`. <!-- i18n-allow: sample lead-in in the default language -->
4. **Two-tier `.md` structure:** Put the short plain summary immediately under the document `#`
   title, and keep all machine-checked tables and headings intact underneath.

## Bảng ký hiệu và ví dụ TRƯỚC/SAU <!-- i18n-allow -->

Tách sang file em tầng 1 [user-facing-block-vi-du.md](user-facing-block-vi-du.md) ngày 2026-10-02: <!-- i18n-allow -->
965 token. Cả hai phần đều là TRA CỨU. Bảng ký hiệu chỉ mở khi không chắc một dấu có được dùng; <!-- i18n-allow -->
ví dụ chỉ mở khi muốn so khối mình vừa viết với một khối đúng. <!-- i18n-allow -->

