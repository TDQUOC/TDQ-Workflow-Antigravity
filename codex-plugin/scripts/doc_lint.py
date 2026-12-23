#!/usr/bin/env python3
"""Lint the instruction docs of the TDQ workflow (spec §2.6).

Purpose: keep every skill in a shape a small model still reads and follows —
unbroken step numbering, copy-pasteable commands, an exit condition, no vague words.

Usage:
    python3 scripts/doc_lint.py skills
    python3 scripts/doc_lint.py skills/tdq-spec/SKILL.md

Prints `file:line: [RULE] description`; exit 1 on violations, 0 when clean, 2 on bad syntax.
Silence one rule for one line: put `<!-- doc-lint: allow R4 -->` on the line RIGHT ABOVE it.
Env: TDQ_LOG=0 turns the log service off (on by default, one ISO-timestamped line to stderr).
"""
from __future__ import annotations

import ast
import json
import os
import posixpath
import re
import shlex
import subprocess
import sys
from datetime import datetime

import utf8_io  # noqa: F401 — imported for its side effect: stdout/stderr become UTF-8

EXIT_SYNTAX = 2


def _log(message):
    """Log service: one ISO-timestamped line to stderr. Silenced by TDQ_LOG=0.

    To stderr and not stdout: stdout is this linter's machine-read channel
    (`file:line: [RULE]`), and mixing the log into it breaks the contract with callers.
    """
    if os.environ.get("TDQ_LOG", "1") != "0":
        print(f"[{datetime.now().isoformat(timespec='seconds')}] doc_lint: {message}",
              file=sys.stderr)

# The line cap of a SKILL.md by skill name (spec §2.4). The tests share this constant.
SKILL_LINE_LIMITS = {
    # 2026-10-02: five caps raised, each by its own measured amount. Two things were added to
    # every one of these bodies: the line-index block `doc_index.py` writes, and the pointer
    # sentences to the new sibling files. Measured, file lines HEAD -> now, and cap old -> new:
    #   tdq-conventions 184 -> 191 (block 7)   cap 183 -> 192
    #   tdq-intake      138 -> 148 (block 5)   cap 140 -> 148
    #   tdq-plan        111 -> 120 (block 3)   cap 110 -> 121
    #   tdq-setup       121 -> 130 (block 6)   cap 120 -> 130
    #   tdq-build       165 -> 169 (block 4)   cap 165 -> 174
    # The new cap is the new line count plus at most 5 lines of head-room, so the next edit
    # does not have to move a number again. The block buys back more than it costs: it is what
    # lets a reader take ONE section with `offset/limit` instead of the whole file. A line cap
    # is a tier-3 constraint in soul.md — hitting it means raising the cap, never compressing
    # a law to fit.
    # 2026-09-05: 120 → 135. Step 3b (open the request branch) and the type proposal folded
    # into the lane question are runtime-tier rules — they run on EVERY request, so they sit
    # in the body. The long form (commands, the five types, the naming rule) already lives in
    # references/nhanh-request.md; what stays here is the short form that must be read anyway.
    # 2026-09-23: 135 → 140. Step 5c (ask QC level) runs on EVERY request and must stay in
    # the skill body, as it determines how much of phase `qc` runs. The long form (three
    # choices, never offering `off`, state command) lives in references/analyze-full.md; only
    # the shortest line stays here. A cap is a tier-3 constraint in soul.md — raise it, never compress rules.
    "tdq-intake": 148,
    "tdq-spec": 100,
    # 2026-08-18: 100 → 110. The mode proposal moved from eyeballing the task count to
    # running `tdq_bench.py simulate` — the command block plus the reason for factor 1.5
    # must sit in the skill body to be read every time a plan is written.
    # 2026-11-20: 121 -> 132. Two-Pass Plan V2+ steps plus Tier-1 sibling pointers
    # (planner-rules.md, plan-examples.md) and scaffolder/verifier CLI references.
    "tdq-plan": 132,
    # 2026-09-17: 150 → 165. The build-less-than-asked law landed 2 rules in the body (climb
    # the ladder before creating anything; make it run first and refactor after). Both are
    # tier 1–2 by soul.md:99, so they may not be pushed into a reference file, and soul.md:101
    # settles the collision in advance: a line cap is a tier 3 constraint, so hitting it means
    # raising the cap, never compressing the law to fit. The 7 rungs, the intensity table and
    # the examples DID go to references/rules/chung.md — only the rule sentences stayed here.
    "tdq-build": 174,
    "tdq-status": 60,
    # 2026-08-23: new skill. The setup ladder plus the runbook for re-configuring a machine
    # are read whole when the ladder reports a missing rung, so they stay in the body.
    # 2026-11-03: 130 → 132. Tool-composition routing is tier 1 in soul.md;
    # keep it in the body and raise the tier-3 line cap rather than compress the rule.
    "tdq-setup": 132,
    # 2026-08-15: 120 → 130. The one-sweep rule (§10) is a runtime-tier rule, so it has to
    # sit in the skill body to be loaded every turn. Soul ranks runtime above context cost,
    # hence 10 more lines to keep the rule readable instead of squeezing it to fit.
    # 2026-08-16: 130 → 133. Clean code dropped its question gate and its scan script, so the
    # SOLID rule only survives if §11 loads it every turn — 3 loading lines in the body, the
    # detail in references.
    # 2026-08-17: 133 → 143. Team mode added 2 runtime-tier rules to §1 (closing the books
    # several times inside one long turn; never ending a turn while the plan still has tasks,
    # plus its 3 exceptions). Both must be readable every turn; pushing them down into
    # references would neuter them.
    # 2026-08-19: 143 → 145. Direction C lifted `plugin-routing.md` and `measure-scenario.md`
    # to tier 1: no SKILL.md pointed at those two files before, so they were reachable only
    # through another reference — exactly where a model reads half of it. The price is 2
    # pointer lines in the skill body.
    # 2026-08-22: 145 → 165. The three-layer language rule (rules · machine strings · documents
    # and dialogue following `doc_lang`) is tier 1: a model that never reads it writes the
    # user's documents in the language of the rule files. Its table plus the fallback rule cost
    # 20 lines in the body.
    # 2026-09-02: 165 → 168. Four rules moved OUT of `~/.claude/CLAUDE.md` and into this body
    # (§7 the git-init allowance and the sole commit exception; §8 the mem0 search-then-store
    # rule). They cost 4 lines here but leave a file loaded on EVERY turn of EVERY project —
    # a net cut. Plan: docs/tdq/plan/2026-09-01-2355-thi-hanh-cat-instruction.md
    # 2026-09-03: 168 → 177. The `Next step:` rule (every such line names the phase that comes
    # next) is the fallback layer for hosts with no hooks — Gemini CLI, Copilot CLI, Aider see
    # the skill text and nothing else. A rule about what every skill body must say cannot live
    # in a reference the host may never open.
    # Plan: docs/tdq/plan/2026-09-03-1220-gate-chat-va-next-pha.md
    # 2026-09-05: 177 → 183. Section 7 gained the request-branch naming rule (five types,
    # forward slash, which lane opens one). It is read on every request, so the short form
    # stays in the body; the commands and the full table live in
    # skills/tdq-intake/references/nhanh-request.md.
    # 2026-11-03: 192 → 209. Tool-composition rules are tier 1 in soul.md;
    # runtime rules outrank the tier-3 line cap and must remain readable in the body.
    "tdq-conventions": 209,
    # The recovery skill: its 7 steps plus the hard "lose no data" rule block must sit in the
    # skill body, because a weak model that skips the reference runs the very command that
    # destroys the whole request.
    "tdq-check-status": 80,
    # 2026-09-17: new skill, T4.1 of plan 2026-09-16-2234-cong-sinh-ponytail-tdq. Three modes
    # (`review`, `audit`, `debt`) in the body and nothing in references: each mode is 3 steps
    # plus its `Done when:`/`Next step:` pair, and a mode read by halves reports a finding with
    # no tag — the one thing the skill forbids. Measured 73 lines; the cap leaves 7.
    "tdq-lean": 80,
    # 2026-10-25: two browser MCP skills added in 0.74.0 (measured 51 and 77 lines; caps leave 9 and 8).
    "tdq-browser-research": 60,
    "tdq-browser-test": 85,
    # 2026-11-29: v2.0.0 skills capped explicitly alongside tdq-spec/tdq-plan/tdq-setup (ISS-20).
    "tdq-deep": 100,
    "tdq-qc-report": 100,
}
MAX_LINES_ANY = 500
MAX_SENTENCE_WORDS = 40
# a skill must point at at least one output-template file
NEEDS_TEMPLATE = ("tdq-spec", "tdq-plan", "tdq-qc-report")
OPT_V242_MOC = "2026-12-08-2113"
SDD2_MOC = "2026-12-14-0000"


def _slug_at_least_sdd2(path):
    """Return True when basename starts with YYYY-MM-DD-HHMM >= SDD2_MOC."""
    ten = posixpath.basename(str(path).replace("\\", "/"))
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", ten)) and ten[:15] >= SDD2_MOC

HEADING = re.compile(r"^(#+)\s+(.*)$")
STEP = re.compile(r"^(\d+)\.\s+\S")
FENCE = re.compile(r"^\s*```")
_FENCE_START_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def _fence_step(line, active_fence):
    """Track fenced code blocks supporting both backtick and tilde fences."""
    stripped = line.strip()
    if active_fence is None:
        m = _FENCE_START_RE.match(line)
        if m:
            seq = m.group(1)
            return (seq[0], len(seq)), True
        return None, False
    ch, length = active_fence
    if stripped.startswith(ch * length) and stripped.lstrip(ch).strip() == "":
        return None, True
    return active_fence, True


_VI_WORD_SPLIT_RE = re.compile(r"[\s\u2014\u2013\u00b7]+")
_VI_WORD_STRIP = ".,;:!?()[]{}\"'`~*/\\|<>«»“”‘’…=+^—–·-"
_VI_ABBREV_RE = re.compile(
    r"(?:^|[\s(])(?:vd|v\.d|tp|tr|e\.g|i\.e|vs|dr|mr|mrs|ms|no|st|fig|eq|ref)\.$",
    re.IGNORECASE,
)


def _vi_split_words(text):
    """Split Unicode/Vietnamese prose into lexical tokens, dropping bare punctuation/arrows."""
    words = []
    for raw in _VI_WORD_SPLIT_RE.split(text or ""):
        tok = raw.strip(_VI_WORD_STRIP)
        if tok and any(ch.isalnum() for ch in tok):
            words.append(tok)
    return words


def _vi_word_count(text):
    """Count meaningful Unicode/Vietnamese words without inflating on standalone symbols."""
    return len(_vi_split_words(text))


def _vi_split_sentences(text, split_semi_dot=False):
    """Split prose on sentence boundaries without breaking abbreviations like `vd.` or `e.g.`."""
    out = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if split_semi_dot and ch in ("\u00b7", ";"):
            out.append(text[start:i])
            i += 1
            while i < n and text[i].isspace():
                i += 1
            start = i
            continue
        if ch in ".!?…" and i + 1 < n and text[i + 1].isspace():
            seg = text[start : i + 1]
            if ch == "." and _VI_ABBREV_RE.search(seg):
                i += 1
                continue
            out.append(seg)
            i += 1
            while i < n and text[i].isspace():
                i += 1
            start = i
            continue
        i += 1
    if start <= n:
        out.append(text[start:])
    return out
# 2026-08-18: `(R\d)` → `(R\d+)` because rule codes reached two digits (R10), and a reason
# may follow the code — a bare allow leaves no trace of why the exemption exists.
ALLOW = re.compile(r"<!--\s*doc-lint:\s*allow\s+(R\d+)[^>]*-->")
INLINE_CODE = re.compile(r"`[^`]*`")
# An HTML comment is not prose: it is a note for whoever edits the file, and no reader
# parses it as a sentence. Counting it under R5 would add ~8 words per i18n-allow label.
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
TEMPLATE_LINK = re.compile(r"references/[^)\s]*template[^)\s]*\.md")
# `·` and `;` separate items in these docs — each item reads on its own
SENTENCE_SPLIT = re.compile(r"(?<=[.!?…])\s+|\s*[·;]\s*")
BULLET = re.compile(r"^\s*[-*]\s+\S")
VAGUE = ["nếu cần", "tùy ý", "tuỳ ý", "nên cân nhắc", "linh hoạt", "tự quyết"]  # i18n-allow
# headings of the "mandatory" sections — R1 scans step sections only, R4 scans rule sections too
STEP_HEADINGS = ("các bước", "steps")  # i18n-allow
STRICT_HEADINGS = STEP_HEADINGS + ("phần ", "luật", "giao thức")  # i18n-allow


class Doc:
    """One markdown file, pre-split: lines, fenced regions, headings."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.lines = f.read().splitlines()
        except OSError as exc:
            # A20: a vanished/unreadable file → a message, not a raw traceback
            sys.exit(f"⚠️ cannot read {path}: {exc}")
        self.in_fence = []
        active_fence = None
        for line in self.lines:
            active_fence, in_blk = _fence_step(line, active_fence)
            self.in_fence.append(in_blk)

    def allowed(self, index, rule):
        """Does the line right above carry `<!-- doc-lint: allow Rn -->` for this very rule?"""
        if index == 0:
            return False
        found = ALLOW.search(self.lines[index - 1])
        return bool(found) and found.group(1) == rule

    def sections(self):
        """Yield (normalised title, first line index, last line index) for every heading."""
        heads = []
        for i, line in enumerate(self.lines):
            if self.in_fence[i]:
                continue
            m = HEADING.match(line)
            if m:
                heads.append((len(m.group(1)), m.group(2).strip().lower(), i))
        for pos, (level, title, start) in enumerate(heads):
            end = len(self.lines)
            for next_level, _, next_start in heads[pos + 1:]:
                if next_level <= level:
                    end = next_start
                    break
            yield title, start, end


def _report(out, doc, index, rule, msg):
    if not doc.allowed(index, rule):
        out.append(f"{doc.path}:{index + 1}: [{rule}] {msg}")


def rule_r1(doc, out):
    """Steps in the 'steps' section must run 1, 2, 3… with no jump and no repeat."""
    for title, start, end in doc.sections():
        if not any(k in title for k in STEP_HEADINGS):
            continue
        expected = 1
        for i in range(start, end):
            if doc.in_fence[i]:
                continue
            m = STEP.match(doc.lines[i])
            if not m:
                continue
            got = int(m.group(1))
            if got != expected:
                _report(out, doc, i, "R1",
                        f"step numbered {got}, expected {expected}")
                expected = got
            expected += 1


def rule_r2(doc, out):
    """A command must be copy-pasteable: inside a ``` block, inline code, or a table cell."""
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        stripped = INLINE_CODE.sub("", line)
        if "python3" not in stripped and "py -3" not in stripped and "tdq_state.py" not in stripped:
            continue
        if line.lstrip().startswith("|"):
            continue
        _report(out, doc, i, "R2",
                "command outside a ``` block / inline code / table → cannot be copied")


# Each pair is one marker with the wordings accepted for it: the English one the rules are
# written in today, and the Vietnamese one every skill carried before the rules were converted.
# Either wording satisfies the rule — a bundle built from an older skill must not turn red.
R3_MARKERS = (("Done when:", "Xong khi:"),          # i18n-allow
              ("Next step:", "Bước kế tiếp:"))      # i18n-allow


def rule_r3(doc, out):
    """A SKILL.md must state when it is done and where to go next."""
    if os.path.basename(doc.path) != "SKILL.md":
        return
    text = "\n".join(doc.lines)
    for wordings in R3_MARKERS:
        if not any(needle in text for needle in wordings):
            out.append(f"{doc.path}:1: [R3] missing the marker `{wordings[0]}`")


def rule_r4(doc, out):
    """A vague word in a step/rule section — unless the next 3 lines pin it down with a table or `→`."""
    strict = set()
    for title, start, end in doc.sections():
        if any(k in title for k in STRICT_HEADINGS):
            strict.update(range(start, end))
    for i, line in enumerate(doc.lines):
        if i not in strict or doc.in_fence[i]:
            continue
        low = line.lower()
        hit = next((w for w in VAGUE if w in low), None)
        if not hit:
            continue
        after = doc.lines[i:i + 4]
        if any(x.lstrip().startswith("|") or "→" in x for x in after):
            continue
        _report(out, doc, i, "R4", f"vague word \"{hit}\" — state the concrete condition")


def rule_r5(doc, out):
    """An over-long sentence makes a small model read the wrong emphasis."""
    state = {"buf": [], "start": None}

    def flush():
        if state["buf"]:
            for sentence in SENTENCE_SPLIT.split(" ".join(state["buf"])):
                words = sentence.split()
                if len(words) > MAX_SENTENCE_WORDS:
                    _report(out, doc, state["start"], "R5",
                            f"sentence of {len(words)} words (> {MAX_SENTENCE_WORDS}) — split it")
        state["buf"], state["start"] = [], None

    for i, line in enumerate(doc.lines):
        text = line.strip()
        if doc.in_fence[i] or not text or text.startswith(("|", "#", "```")):
            flush()
            continue
        # An `allow` line belongs to NO paragraph. Swallowing it into the buffer points
        # state["start"] at the comment itself, so allowed() looks one line higher and the
        # escape hatch stops working.
        if ALLOW.search(line):
            flush()
            continue
        # every bullet / numbered step is its own reading unit
        if BULLET.match(line) or STEP.match(line):
            flush()
        if state["start"] is None:
            state["start"] = i
        state["buf"].append(INLINE_CODE.sub("", HTML_COMMENT.sub("", text)))
    flush()


def rule_r6(doc, out):
    """Length: a SKILL.md has its own cap; every file stays <= 500 lines."""
    count = len(doc.lines)
    if count > MAX_LINES_ANY:
        out.append(f"{doc.path}:1: [R6] {count} lines > {MAX_LINES_ANY}")
    if os.path.basename(doc.path) != "SKILL.md":
        return
    skill = os.path.basename(os.path.dirname(doc.path))
    limit = SKILL_LINE_LIMITS.get(skill)
    if limit and count > limit:
        out.append(f"{doc.path}:1: [R6] {skill}: {count} lines > the cap of {limit}")


def rule_r7(doc, out):
    """A skill that produces a file for the user must ship an output template, not leave the shape to invention."""
    if os.path.basename(doc.path) != "SKILL.md":
        return
    skill = os.path.basename(os.path.dirname(doc.path))
    if skill not in NEEDS_TEMPLATE:
        return
    if not TEMPLATE_LINK.search("\n".join(doc.lines)):
        out.append(f"{doc.path}:1: [R7] missing a link to references/*template*.md")


# --------------------------------------------- R8: a spec must inventory its capabilities

# The verdicts allowed in the §3b table — a closed set, no invented values.
DECISIONS = ("DÙNG", "KHÔNG", "NỀN", "USE", "NO", "BACKGROUND")  # i18n-allow
_R8_COMBO_VERDICTS = ("NỀN/KHÔNG", "KHÔNG/NỀN", "BACKGROUND/NO", "NO/BACKGROUND")  # i18n-allow
_R8_BRIEF_RE = re.compile(r"\bbrief\b", re.IGNORECASE)
# The 4 closed rejection reasons (matched as a PREFIX — detail may follow the reason).
CLOSED_REASONS = (
    "khác lĩnh vực",  # i18n-allow
    "spec §3 đã chọn cách khác tốt hơn",  # i18n-allow
    "thiếu quyền/công cụ",  # i18n-allow
    "user đã cấm",  # i18n-allow
    "different domain",
    "duplicate capability",
    "too heavy",
    "not installed",
)
# The 4 mandatory fields of a contract block in the plan (the 5th is the `Dùng:` line itself).  # i18n-allow
# `Nạp` was dropped on 2026-08-09: the path sentence for sub-agents moved into `Để`.  # i18n-allow
CONTRACT_FIELDS = ("Để", "Ra", "Kiểm", "Không dùng cho")  # i18n-allow
CONTRACT_SCAN = 8   # the fields must sit within the 8 lines below the `Dùng:` line  # i18n-allow


def _spec3b_rows(doc):
    """[(line index, cells)] of the §3b table; None when the spec has no 3b section."""
    section = None
    for title, start, end in doc.sections():
        if title.replace(" ", "").startswith("3b"):
            section = (start, end)
            break
    if section is None:
        return None
    rows = []
    for i in range(*section):
        line = doc.lines[i].strip()
        if doc.in_fence[i] or not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        verdict_hdr = cells[2].replace("*", "").strip().lower() if len(cells) >= 3 else ""
        if len(cells) < 4 or set(cells[0]) <= set("-: ") or verdict_hdr in ("phán quyết", "verdict"):  # i18n-allow
            continue
        rows.append((i, cells))
    return rows


def _r8_is_brief_summary(decision, cells):
    """Return True when a §3b row summarizes NỀN/KHÔNG or BACKGROUND/NO by referencing Brief."""  # i18n-allow
    if not _R8_BRIEF_RE.search(" ".join(cells)):
        return False
    compact = re.sub(r"\s+", "", decision).upper()
    return compact in _R8_COMBO_VERDICTS or compact in ("KHÔNG", "NO")  # i18n-allow


def rule_r8(doc, out):
    """A file under `spec/` must carry a valid §3b table (the capability inventory)."""
    if os.path.basename(os.path.dirname(os.path.abspath(doc.path))) != "spec":
        return
    for line in doc.lines:
        found = ALLOW.search(line)
        if found and found.group(1) == "R8":
            return          # FILE-level exemption — for specs written before 0.3.3
    rows = _spec3b_rows(doc)
    if rows is None:
        out.append(f"{doc.path}:1: [R8] spec missing the section `## 3b. Năng lực & công cụ`")  # i18n-allow
        return
    if not rows:
        out.append(f"{doc.path}:1: [R8] the §3b table holds no data row")
        return
    summary_used = False
    for i, cells in rows:
        decision = cells[2].replace("*", "").strip()
        compact = re.sub(r"\s+", "", decision).upper()
        if compact in _R8_COMBO_VERDICTS:
            if _r8_is_brief_summary(decision, cells) and not summary_used:
                summary_used = True
            else:
                _report(out, doc, i, "R8",
                        f"verdict \"{decision}\" — only DÙNG / KHÔNG / NỀN / USE / NO / BACKGROUND are accepted")  # i18n-allow
        elif decision not in DECISIONS:
            _report(out, doc, i, "R8",
                    f"verdict \"{decision}\" — only DÙNG / KHÔNG / NỀN / USE / NO / BACKGROUND are accepted")  # i18n-allow
        elif decision in ("KHÔNG", "NO"):  # i18n-allow
            reason = cells[3].strip().strip("`").lower()
            if not reason.startswith(CLOSED_REASONS):
                if _r8_is_brief_summary(decision, cells) and not summary_used:
                    summary_used = True
                else:
                    _report(out, doc, i, "R8", "the rejection reason is not one of the 4 closed reasons")


# ------------------------------------- R9: a rule file must carry the full 3-section shape (soul §3)

# The 3 mandatory sections of a rule file — level-2 headings, compared case-insensitively.
# Each entry lists the wordings of ONE section. Rule bodies are English from 2026-08-22,
# while older rule files still carry the Vietnamese headings — either wording satisfies R9.
RULE_SECTIONS = (("when it applies", "khi nào áp dụng"),  # i18n-allow
                 ("what to do", "làm gì"),  # i18n-allow
                 ("self-check", "tự kiểm"))  # i18n-allow
# R9 is nailed to soul.md + the rule library; a wider scope would wrongly redden old files
# written to another shape (spec 2026-08-14-set-soul-workflow §3).
RULES_DIR_MARK = f"{os.sep}references{os.sep}rules{os.sep}"
# Add EXACTLY the file name, never open all of `references/`: clean-code.md lost its
# command-shaped self-check when the old scan script was deleted, so R9 carries that check.
RULE_FILE_NAMES = ("soul.md", "clean-code.md")


def _r9_in_scope(path):
    abs_path = os.path.abspath(path)
    return os.path.basename(abs_path) in RULE_FILE_NAMES or RULES_DIR_MARK in abs_path


def rule_r9(doc, out):
    """soul.md + references/rules/*: all 3 mandatory `##` sections present."""
    if not _r9_in_scope(doc.path):
        return
    have = set()
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2:
            have.add(m.group(2).strip().lower())
    for wordings in RULE_SECTIONS:
        if not any(need in have for need in wordings):
            out.append(f"{doc.path}:1: [R9] rule file missing the section `## {wordings[0]}` "
                       "— the 3-section shape is mandatory (soul principle 3)")


# ------------------------- R10: a lane-full spec must declare its module boundaries

# Reads the lane off the header line `... · Lane: full`. Only lane full is bound by this rule —
# lane quick drops the module-boundary section on purpose, so checking it there is a false alarm.
LANE_RE = re.compile(r"Lane:\s*(full|quick)", re.IGNORECASE)
WORK_KIND_RE = re.compile(
    r"\bWork\s+kind\*{0,2}\s*:\s*\*{0,2}`?(build|investigate)\b", re.IGNORECASE
)
_DOMAIN_HEADER_RE = re.compile(
    r"(?:^|[\s\u00b7|*])Domain\*{0,2}\s*:\s*\*{0,2}`?([A-Za-z0-9][A-Za-z0-9_:-]*)`?",
    re.IGNORECASE,
)
_SOFTWARE_R20_DOMAINS = frozenset({"code-build", "devops", "ai-ml", "hardware-iot"})
_NON_CODE_STAT_DOMAINS = frozenset({
    "data-analytics", "finance-quant", "ai-ml", "deep-research", "security",
})
_R14_EXEMPT_STAT_DOMAINS = frozenset({
    "data-analytics", "finance-quant", "designer", "deep-research",
})
_PRODUCT_UI_R19_DOMAINS = frozenset({"code-build", "designer", "hardware-iot", "ai-ml"})
_R10_DOMAIN_2B_KEYS = (
    "pipeline", "dataset", "strategy", "ui states", "components", "outline", "data model",
)
R10_HEADING = "2b. ranh giới module"  # i18n-allow
R10_HEADINGS = (R10_HEADING, "2b. module boundaries")  # i18n-allow


def _first_15_with_fences(doc_or_lines):
    """Yield (line, is_fenced) pairs for the first 15 lines of a Doc, string, or sequence."""
    if hasattr(doc_or_lines, "lines") and hasattr(doc_or_lines, "in_fence"):
        return list(zip(doc_or_lines.lines[:15], doc_or_lines.in_fence[:15]))
    raw = doc_or_lines.splitlines() if isinstance(doc_or_lines, str) else list(doc_or_lines)
    fenced = False
    out = []
    for line in raw[:15]:
        if FENCE.match(line):
            fenced = not fenced
            out.append((line, True))
        else:
            out.append((line, fenced))
    return out


def _doc_domain(doc_or_lines):
    """Return normalized lowercase `Domain:` value from first 15 non-fenced lines, or None."""
    for line, is_fenced in _first_15_with_fences(doc_or_lines):
        if is_fenced:
            continue
        m = _DOMAIN_HEADER_RE.search(line)
        if m:
            val = m.group(1).strip().lower()
            return "deep-research" if val == "research-rca" else val
    return None


def _is_investigate_doc(doc_or_lines):
    """Return True when the first 15 non-fenced lines declare `Work kind: investigate`."""
    for line, is_fenced in _first_15_with_fences(doc_or_lines):
        if is_fenced:
            continue
        m = WORK_KIND_RE.search(line)
        if m:
            return m.group(1).lower() == "investigate"
    return False


def _lane_cua_spec(doc):
    """Returns 'full' | 'quick' | None. None means the spec declares no lane."""
    for line in doc.lines[:15]:
        m = LANE_RE.search(line)
        if m:
            return m.group(1).lower()
    return None


def _r10_non_software_2b_ok(doc, start_idx, title):
    """Return True when a non-software spec §2b heading or table matches domain equivalents."""
    if not (title.startswith("2b.") or title.startswith("2b ")):
        return False
    if any(k in title for k in _R10_DOMAIN_2B_KEYS):
        return True
    for i in range(start_idx + 1, len(doc.lines)):
        if doc.in_fence[i]:
            continue
        if HEADING.match(doc.lines[i]):
            break
        s = doc.lines[i].strip()
        if s.startswith("|") and any(k in s.lower() for k in _R10_DOMAIN_2B_KEYS):
            return True
    return False


def rule_r10(doc, out):
    """A lane-full spec needs `## 2b. Ranh giới module` — the plan cuts tasks along it."""  # i18n-allow
    if os.path.basename(os.path.dirname(os.path.abspath(doc.path))) != "spec":
        return
    if _lane_cua_spec(doc) != "full" or _is_investigate_doc(doc):
        return
    if any((f := ALLOW.search(l)) and f.group(1) == "R10" for l in doc.lines):
        return
    dom = _doc_domain(doc)
    non_sw = dom is not None and dom not in _SOFTWARE_R20_DOMAINS
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        m = HEADING.match(line)
        if not m:
            continue
        title = m.group(2).strip().lower()
        if title.startswith(R10_HEADINGS) or (non_sw and _r10_non_software_2b_ok(doc, i, title)):
            return
    out.append(f"{doc.path}:1: [R10] lane-full spec is missing the section "
               "`## 2b. Ranh giới module` — the plan has no cut line to split tasks")  # i18n-allow


# --------------------- R11: a spec holds no check command, only the PASS condition

# The day the rule landed. A spec whose slug predates it is NOT bound by R11: 42 old specs
# follow the old rule, and editing them or sprinkling exemption lines into them would touch
# files outside the request.
R11_MOC = "2026-08-19"
# The signs of "this is a concrete check command" rather than a PASS condition: a test file
# path, and pytest's selection flag. Both are only correct AFTER the code exists — put them in
# the spec (sealed with a sha at approval) and a wrong name found at QC forces a re-approval.
# Measured: 2 of 7 cases in docs/tdq/reports/2026-08-18-2050-spec-doi-sau-khi-duyet.md.
R11_DAU_HIEU = (
    (re.compile(r"tests?/[\w./-]*test_[\w.-]+\.py"), "a test file path"),
    (re.compile(r"(?<![\w-])-k\s+\S"), "the test selection flag `-k`"),
)


def _slug_truoc_moc(path):
    """True when the spec file name starts with a date earlier than the rule landing day."""
    ten = os.path.basename(path)
    return ten[:10] < R11_MOC if re.match(r"\d{4}-\d{2}-\d{2}", ten[:10]) else False


def rule_r11(doc, out):
    """A spec states the PASS CONDITION only; the concrete check command belongs to the plan."""
    if os.path.basename(os.path.dirname(os.path.abspath(doc.path))) != "spec":
        return
    if _slug_truoc_moc(doc.path):
        return
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i] or doc.allowed(i, "R11"):
            continue
        for mau, ten in R11_DAU_HIEU:
            if mau.search(line):
                _report(out, doc, i, "R11",
                        f"the spec carries {ten} — move it to the plan, a spec holds PASS conditions only")
                break


# --------------------- R13: the token cap of a rule file, enforced through the lock file
def kiem_tran_token(paths):
    """-> the R13 findings for the `skills/` area, read from `docs/tdq/token-budget.json`.

    Why it goes through a lock file instead of counting here: `doc_lint` runs in CI, where this
    repo deliberately installs no outside tool, so there is NO tokenizer. And no substitute
    quantity is trustworthy — measured 2026-10-02 over 43 files: tokens per line spread 4.1×,
    bytes per token 1.81×. So `token_budget.py` measures on a machine that has a tokenizer and
    locks the number with a `sha256`; here only the hash is compared. A match means the number
    still holds, a mismatch says the measurement is stale — it never guesses.

    This is a REPO-level check, not a per-file one, so it runs once for the whole lint pass, and
    only when that pass touched a file under `skills/`.
    """
    moc = f"{os.sep}skills{os.sep}"
    trong_vung = [os.path.abspath(p) for p in paths if moc in os.path.abspath(p)]
    if not trong_vung:
        return []
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import token_budget
    # The root comes from the linted path itself, not from `token_budget.ROOT`: when this plugin
    # lints ANOTHER project, `ROOT` is the install directory, so the check would talk about TDQ's
    # own rule files while the lock that needs checking lives in that other project — the two
    # halves would never meet.
    goc = trong_vung[0][:trong_vung[0].index(moc)] or token_budget.ROOT
    return [f"{token_budget.FILE_KHOA}:1: [R13] {d}" for d in token_budget.kiem_khoa(goc)]


# --------------------- R15: Plan V2+ task completeness, placeholders, and ANTI-2 guard
R15_MOC = "2026-11-20"
EXT_MA_NGUON = (
    ".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs",
    ".c", ".cpp", ".cs", ".rb", ".php", ".java",
    ".sh", ".sql", ".html", ".css", ".svelte", ".vue", ".kt", ".swift",
)
EXT_CAU_HINH = (".json", ".yaml", ".yml", ".toml", ".ini", ".cfg")
_DIAGNOSTIC_PREFIXES = ("docs/tdq/artifacts/", "docs/tdq/bench/")


def _normalize_posix_rel(rel: str) -> str:
    norm = posixpath.normpath(rel.strip().replace("\\", "/"))
    while norm.startswith("./"):
        norm = norm[2:]
    return norm


def _is_diagnostic_artifact_path(rel: str) -> bool:
    if not rel:
        return False
    low = _normalize_posix_rel(rel).lower()
    if low.startswith(_DIAGNOSTIC_PREFIXES):
        return True
    is_abs = low.startswith("/") or (len(low) >= 2 and low[1] == ":")
    return is_abs and any(f"/{prefix}" in low for prefix in _DIAGNOSTIC_PREFIXES)


def _is_tdq_workflow_path(rel: str) -> bool:
    """Return True when `rel` resides inside TDQ workflow storage `docs/tdq/`."""
    low = _normalize_posix_rel(rel).lower()
    if low.startswith("docs/tdq/"):
        return True
    is_abs = low.startswith("/") or (len(low) >= 2 and low[1] == ":")
    return is_abs and "/docs/tdq/" in low


def is_product_source_path(rel: str) -> bool:
    """Return True when `rel` is a product source file outside `docs/tdq/`."""
    if not rel or _is_diagnostic_artifact_path(rel) or _is_tdq_workflow_path(rel):
        return False
    return _normalize_posix_rel(rel).lower().endswith(EXT_MA_NGUON)
TU_KHOA_LOGIC = ("đặc tả", "logic", "giải thuật", "thuật toán", "pseudo-code")  # i18n-allow
BANNED_PLACEHOLDERS = (
    "tbd",
    "todo",
    "handle edge cases",
    "appropriate validation",
    "xử lý các edge case",  # i18n-allow
    "thêm validation phù hợp",  # i18n-allow
    "cập nhật các file liên quan",  # i18n-allow
    "viết test cho các hàm trên",  # i18n-allow
    "tối ưu nếu cần",  # i18n-allow
)
_BANNED_PH_RES = tuple(
    (phrase, re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", re.IGNORECASE))
    for phrase in BANNED_PLACEHOLDERS
)
_BANNED_ELLIPSIS_RE = re.compile(r"^\s*(?:\d+\.|[-*])\s+.*\.\.\.\s*$")
_FIELD_VALUE_RE = re.compile(r"^\s*[-*]\s*[^:]+:\s*`([^`]*)`\s*$")

ANTI2_PATTERNS = (
    ("assert True", re.compile(r"\bassert\s*\(?\s*True\s*\)?(?=$|[\s,;)\"'`])")),
    ("assert 1 == 1", re.compile(r"\bassert\s*\(?\s*(\d+)\s*==\s*\1\s*\)?")),
    ("assert len(...) >= 0", re.compile(r"\bassert\s+len\([^)]*\)\s*>=\s*0\b")),
    ("assert len(...) > -1", re.compile(r"\blen\([^)]*\)\s*>\s*-1\b")),
    ("assert bool(", re.compile(r"\bassert\s*\(?\s*bool\s*\(")),
    ("bare os.path.exists", re.compile(r"\bos\.path\.exists\s*\(")),
    ("bare Test-Path", re.compile(r"\bTest-Path\b", re.IGNORECASE)),
)
_CONTENT_OR_EXIT_RE = re.compile(
    r"(?:['\")\]]\s+in\s+[A-Za-z_]|open\(|read_text|\.read\(|json\.load|"
    r"get-content|select-string|-match|\bgrep\b|\brg\b|\bdiff\b|"
    r"returncode|lastexitcode|\bexit\s+\d|==|!=|&&|\|\|)",
    re.IGNORECASE,
)

_R15_TASK_RE = re.compile(r"^-\s*\[[ ~x>]\]\s*\*\*((?:T|QC)\d+(?:[A-Za-z0-9.]*))\*\*")
_R15_LEGACY_PREFIXES = ("- [ ] **T", "- [x] **T", "- [~] **T", "- [>] **T")
_R15_PATH_RE = re.compile(r"[A-Za-z0-9_./\\-]+\.[A-Za-z][A-Za-z0-9]*")
_R15_SWEEP_RE = re.compile(
    r"(?:uniform\s+mechanical\s+sweep|[\(\[]\s*sweep\s*[\)\]]|"
    r"(?:loại|type|nhãn|nhan_loai)\s*:\s*[^.\n]*\bsweep\b)",  # i18n-allow
    re.IGNORECASE,
)
_R15_SYNC_SIG_RE = re.compile(r"(?:dong-bo-chu-ky|đồng\s+bộ\s+chữ\s+ký)", re.IGNORECASE)  # i18n-allow
_R15_LOGIC_LABEL_RE = re.compile(r"^\s*[-*]\s*(?:\*\*)?logic\b", re.IGNORECASE | re.MULTILINE)
_R15_REQ_RE = re.compile(r"(?:^|\s|[-*])(?:\*\*)?req(?:\*\*)?\s*:", re.IGNORECASE)
_R15_ORACLE_HEAD_PREFIXES = (
    "tiêu chí:", "assert:", "test oracle:", "kiểm:", "ca hiểm:", "ca góc hiểm",  # i18n-allow
)
_R15_CONTRACT_RE = re.compile(r"\b(?:giao tiếp|consumes|produces)\s*:", re.IGNORECASE)  # i18n-allow
_R15_MAX_FULL_LINES = 35
_R15_MAX_SWEEP_FILES = 6
_R15_MAX_SYNC_SIG_FILES = 5

def _is_cham_label(clean_lower):
    """Return True when a lowered bullet starts with `chạm:` or `chạm / sinh ra:`."""  # i18n-allow
    for prefix in ("chạm", "cham"):  # i18n-allow
        if not clean_lower.startswith(prefix):
            continue
        rest = clean_lower[len(prefix):].lstrip()
        if rest.startswith(":"):
            return True
        if rest.startswith("/"):
            sub = rest[1:].lstrip()
            if sub.startswith("sinh ra") and sub[len("sinh ra"):].lstrip().startswith(":"):
                return True
    return False


def _has_cham_marker(body_norm):
    """Return True when a normalized task body declares any `Chạm` label."""  # i18n-allow
    if "chạm:" in body_norm or "cham:" in body_norm:  # i18n-allow
        return True
    return any(_is_cham_label(re.sub(r"^\s*[-*]\s*", "", ln).strip()) for ln in body_norm.splitlines())


_R15_COMPACT_RULES = (
    ("Chạm/Sinh ra", lambda s: _has_cham_marker(s) or "sinh ra:"),  # i18n-allow
    ("Vị trí neo/Quy luật", lambda s: any(k in s for k in ("vị trí neo:", "vi tri neo:", "neo & công cụ:", "quy luật:", "quy luat:"))),  # i18n-allow
    ("Trước → Sau", lambda s: any(k in s for k in ("trước → sau:", "trước -> sau:", "truoc -> sau:"))),  # i18n-allow
    ("Logic", lambda s: bool(_R15_LOGIC_LABEL_RE.search(s))),
    ("Tiêu chí", lambda s: any(k in s for k in ("tiêu chí:", "tiêu chí chấp nhận", "ca góc hiểm", "test oracle", "assert:"))),  # i18n-allow
)
_R15_FULL_RULES = (
    ("Req", lambda s: bool(_R15_REQ_RE.search(s))),
    ("Ngoài phạm vi/GIỮ NGUYÊN", lambda s: any(k in s for k in ("ngoài phạm vi:", "ngoai pham vi:", "giữ nguyên"))),  # i18n-allow
    ("Chạm", _has_cham_marker),  # i18n-allow
    ("Neo & Công cụ/Vị trí neo", lambda s: any(k in s for k in ("neo & công cụ:", "vị trí neo:", "vi tri neo:"))),  # i18n-allow
    ("Trước → Sau", lambda s: any(k in s for k in ("trước → sau:", "trước -> sau:", "truoc -> sau:"))),  # i18n-allow
    ("Tiêu chí chấp nhận/EARS", lambda s: "tiêu chí chấp nhận" in s or bool(re.search(r"\bears\b", s))),  # i18n-allow
    ("Logic", lambda s: bool(_R15_LOGIC_LABEL_RE.search(s))),
    ("Ca góc hiểm/Assert/Tiêu chí", lambda s: any(k in s for k in ("ca góc hiểm", "tiêu chí:", "test oracle", "assert:"))),  # i18n-allow
)
_R15_CONFIG_RULES = (
    ("schema/key", lambda s: any(k in s for k in ("schema", "key", "khóa", "trường", "trước → sau", "trước -> sau", "logic", "đặc tả"))),  # i18n-allow
    ("verification", lambda s: any(k in s for k in ("tiêu chí", "assert", "kiểm", "test oracle", "ca góc hiểm", "ears"))),  # i18n-allow
)


def _plan_sau_moc(path):
    """Return True only when filename begins with YYYY-MM-DD >= R15_MOC."""
    name = os.path.basename(path)
    return name[:10] >= R15_MOC if re.match(r"^\d{4}-\d{2}-\d{2}", name) else False


def _line_indent(line):
    prefix = line[:len(line) - len(line.lstrip(" \t"))]
    return len(prefix.expandtabs(4))


def _extract_legacy_tasks(doc):
    tasks = []
    curr_idx = None
    curr_lines = []
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        if line.startswith(_R15_LEGACY_PREFIXES):
            if curr_idx is not None:
                tasks.append((curr_idx, curr_lines))
            curr_idx, curr_lines = i, []
        elif curr_idx is not None:
            if line.startswith((" ", "\t")):
                curr_lines.append(line)
            elif line.strip():
                tasks.append((curr_idx, curr_lines))
                curr_idx, curr_lines = None, []
    if curr_idx is not None:
        tasks.append((curr_idx, curr_lines))
    return tasks


def _legacy_has_code(indented):
    for line in indented:
        clean = re.sub(r"^\s*[-*]\s*", "", line).replace("**", "").strip().lower()
        if (_is_cham_label(clean) or "chạm:" in clean or "cham:" in clean) and any(  # i18n-allow
            is_product_source_path(p) for p in _R15_PATH_RE.findall(line)
        ):
            return True
    return False


def _legacy_r15(doc):
    out = []
    for task_idx, indented in _extract_legacy_tasks(doc):
        if _legacy_has_code(indented) and not any(any(kw in l.lower() for kw in TU_KHOA_LOGIC) for l in indented):
            _report(out, doc, task_idx, "R15",
                    "task can thiệp mã nguồn nhưng thiếu khối đặc tả kỹ thuật/pseudo-code (Rule R15: Self-Contained Task Block)")  # i18n-allow
    return out


def _append_task(tasks, curr):
    if curr is not None:
        tasks.append((curr["idx"], curr["id"], curr["head"], curr["body"], curr["end"]))


def _extract_plan_tasks(doc):
    tasks, curr = [], None
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            if curr is not None:
                curr["end"] = i
            continue
        m = _R15_TASK_RE.match(line)
        if m:
            _append_task(tasks, curr)
            curr = {"idx": i, "id": m.group(1), "head": line, "body": [], "end": i}
        elif curr is not None and line.startswith((" ", "\t")):
            curr["body"].append((i, line))
            if line.strip():
                curr["end"] = i
        elif line.strip():
            _append_task(tasks, curr)
            curr = None
    _append_task(tasks, curr)
    return tasks


def _cham_paths(body_items):
    """Extract unique declared paths from single-line or multiline `Chạm:` sections."""  # i18n-allow
    in_cham = False
    cham_indent = 0
    paths = []
    for _, line in body_items:
        if not line.strip():
            continue
        indent = _line_indent(line)
        clean = re.sub(r"^\s*[-*]\s*", "", line).replace("**", "").strip().lower()
        if _is_cham_label(clean):  # i18n-allow
            in_cham, cham_indent = True, indent
            for p in _R15_PATH_RE.findall(line.partition(":")[2]):
                if p not in paths:
                    paths.append(p)
            continue
        if not in_cham:
            continue
        if indent <= cham_indent:
            in_cham = False
            continue
        for p in _R15_PATH_RE.findall(line):
            if p not in paths:
                paths.append(p)
    return paths


def _find_banned_placeholder(line):
    outside = INLINE_CODE.sub(" ", line)
    for phrase, regex in _BANNED_PH_RES:
        if regex.search(outside):
            return phrase
    if _BANNED_ELLIPSIS_RE.match(outside):
        return "..."
    m = _FIELD_VALUE_RE.match(line)
    if m:
        val = m.group(1).strip()
        if val == "..." or val.lower() in BANNED_PLACEHOLDERS:
            return val.lower()
    return None


def _match_anti2(text):
    for label, regex in ANTI2_PATTERNS:
        if not regex.search(text):
            continue
        if label.startswith("bare ") and _CONTENT_OR_EXIT_RE.search(text):
            continue
        return label
    return None


def _oracle_lines(body_items):
    """Yield (idx, line) belonging to oracle/check sub-sections inside a task block."""
    in_oracle, oracle_indent = False, 0
    for idx, line in body_items:
        if not line.strip():
            continue
        indent = _line_indent(line)
        clean = re.sub(r"^\s*[-*]\s*", "", line).replace("**", "").strip().lower()
        if clean.startswith(_R15_ORACLE_HEAD_PREFIXES):
            in_oracle, oracle_indent = True, indent
            if clean.startswith("ca hiểm:") and ("anti-2" in clean or "anti2" in clean):  # i18n-allow
                continue
            yield idx, line
        elif in_oracle and indent > oracle_indent:
            yield idx, line
        else:
            in_oracle = False


_SHELL_ENV_PREFIX_RE = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|\"[^\"]*\"|\S*)\s+)+")
_SHELL_C_RE = re.compile(r"^(?:(?:ba|z)?sh)\s+-c\s+(['\"])(.*)\1$", re.DOTALL)
_PY_NOOP_RE = re.compile(r"^(?:python3?|py\s+-3)\s+-c\s+(['\"])\s*(?:pass|exit\(0\))?\s*\1$")
_OWN_TASK_ID_RE = re.compile(r"(?:T|QC)\d+(?:\.\d+[A-Za-z]?|[A-Za-z])?")


def _split_shell_segments(cmd):
    """Split shell text on top-level &&, ||, ;, | outside single/double quotes."""
    parts, start, quote, esc, i, n = [], 0, None, False, 0, len(cmd)
    while i < n:
        ch = cmd[i]
        if esc:
            esc = False
        elif ch == "\\" and quote != "'":
            esc = True
        elif quote is not None:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == ";" or (ch in ("&", "|") and i + 1 < n and cmd[i + 1] == ch) or ch == "|":
            seg = cmd[start:i].strip()
            if seg:
                parts.append(seg)
            step = 2 if ch in ("&", "|") and i + 1 < n and cmd[i + 1] == ch else 1
            i += step
            start = i
            continue
        i += 1
    tail = cmd[start:].strip()
    if tail:
        parts.append(tail)
    return parts


def _slug_at_least_v242(path):
    """Return True when the document basename starts with YYYY-MM-DD-HHMM >= OPT_V242_MOC."""
    ten = os.path.basename(path)
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}", ten)) and ten[:15] >= OPT_V242_MOC


def _unwrap_outer_backticks(text):
    s = text.strip()
    if len(s) >= 2 and s.startswith("`") and s.endswith("`") and "`" not in s[1:-1]:
        return s[1:-1].strip()
    return s


def _classify_trivial_segment(seg):
    """Return a dummy label when `seg` is a no-op shell check, else None."""
    cur = _unwrap_outer_backticks(seg)
    for _ in range(2):
        if len(cur) >= 2 and cur.startswith("(") and cur.endswith(")"):
            cur = cur[1:-1].strip()
        cur = _unwrap_outer_backticks(cur)
    cur = _SHELL_ENV_PREFIX_RE.sub("", cur).strip()
    if not cur:
        return "empty command"
    if cur == ":" or cur.startswith(": "):
        return ":"
    if re.fullmatch(r"(?:/usr/bin/|/bin/)?true", cur):
        return "true"
    if re.fullmatch(r"exit\s+0", cur, re.IGNORECASE):
        return "exit 0"
    if re.match(r"^(?:echo|printf)(?:\s|$)", cur, re.IGNORECASE):
        return "bare echo"
    if _PY_NOOP_RE.fullmatch(cur):
        return "no-op python"
    return None


def _dummy_test_clause(raw_clause):
    """Return a dummy label if all shell segments in `raw_clause` are trivial no-ops."""
    cmd = _unwrap_outer_backticks(raw_clause)
    sh_m = _SHELL_C_RE.match(cmd)
    if sh_m:
        cmd = sh_m.group(2).strip()
    parts = _split_shell_segments(cmd)
    if not parts:
        return "empty command"
    labels = [_classify_trivial_segment(p) for p in parts]
    if all(lbl is not None for lbl in labels):
        return labels[0]
    return None


def _check_anti2_task(doc, task_idx, header_line, body_items, out):
    m = re.search(r"\bTest:\s*(.+)$", header_line)
    if m:
        hit = _match_anti2(m.group(1))
        if hit:
            _report(out, doc, task_idx, "R15", f"ANTI-2 blind assertion/check ({hit}) in Test clause")
        elif _slug_at_least_v242(doc.path):
            dummy = _dummy_test_clause(m.group(1))
            if dummy:
                _report(out, doc, task_idx, "R15",
                        f"trivial dummy Test command ({dummy}) — replace with a real test runner or assertion")
    for idx, line in _oracle_lines(body_items):
        hit = _match_anti2(line)
        if hit:
            _report(out, doc, idx, "R15", f"ANTI-2 blind assertion/check ({hit}) in test oracle")


def _is_quick_plan(doc):
    for i, line in enumerate(doc.lines[:15]):
        if doc.in_fence[i]:
            continue
        if line.lstrip().startswith("# QUICK") or _lane_cua_spec(doc) == "quick":
            return True
    return False


def _missing_fields(body_norm, rules):
    return [name for name, predicate in rules if not predicate(body_norm)]


def _check_sweep_and_sync_caps(doc, task_idx, full_norm, cham_paths, out):
    is_sweep = bool(_R15_SWEEP_RE.search(full_norm))
    is_sync_sig = bool(_R15_SYNC_SIG_RE.search(full_norm))
    if is_sweep and len(cham_paths) > _R15_MAX_SWEEP_FILES:
        _report(out, doc, task_idx, "R15",
                f"Uniform Mechanical Sweep touches {len(cham_paths)} files (> {_R15_MAX_SWEEP_FILES})")
    if is_sync_sig and len(cham_paths) > _R15_MAX_SYNC_SIG_FILES:
        _report(out, doc, task_idx, "R15",
                f"dong-bo-chu-ky touches {len(cham_paths)} files (> {_R15_MAX_SYNC_SIG_FILES})")
    return is_sweep or is_sync_sig


def _check_code_or_config(doc, task_idx, task_id, body_norm, flags, line_count, out):
    has_code, has_config, is_compact = flags
    if has_code and (is_compact or task_id.upper().startswith("QC")):
        miss = _missing_fields(body_norm, _R15_COMPACT_RULES)
        if miss:
            _report(out, doc, task_idx, "R15", f"R15-Compact task missing field(s): {', '.join(miss)}")
        return
    if has_code:
        miss = _missing_fields(body_norm, _R15_FULL_RULES)
        if miss:
            _report(out, doc, task_idx, "R15",
                    f"R15-Full task missing Per-Task Mini-Spec field(s): {', '.join(miss)}")
        if line_count > _R15_MAX_FULL_LINES:
            _report(out, doc, task_idx, "R15",
                    f"R15-Full task block has {line_count} lines (> {_R15_MAX_FULL_LINES})")
        return
    if has_config:
        miss = _missing_fields(body_norm, _R15_CONFIG_RULES)
        if miss:
            _report(out, doc, task_idx, "R15", f"config task missing required detail(s): {', '.join(miss)}")


def _check_task_v2(doc, task, is_quick, out):
    task_idx, task_id, header_line, body_items, end_idx = task
    for idx, line in [(task_idx, header_line)] + body_items:
        ph = _find_banned_placeholder(line)
        if ph:
            _report(out, doc, idx, "R15", f"banned placeholder \"{ph}\" — replace with concrete spec")
    _check_anti2_task(doc, task_idx, header_line, body_items, out)

    cham_paths = _cham_paths(body_items)
    has_code = any(is_product_source_path(p) for p in cham_paths)
    has_config = any(
        not _is_diagnostic_artifact_path(p) and p.lower().endswith(EXT_CAU_HINH)
        for p in cham_paths
    )
    body_norm = "\n".join(l.replace("**", "") for _, l in body_items).lower()
    full_norm = header_line.replace("**", "").lower() + "\n" + body_norm
    compact_flag = _check_sweep_and_sync_caps(doc, task_idx, full_norm, cham_paths, out) or is_quick
    _check_code_or_config(doc, task_idx, task_id, body_norm,
                          (has_code, has_config, compact_flag), end_idx - task_idx + 1, out)
    return (has_code or has_config) and bool(_R15_CONTRACT_RE.search(body_norm))


def _check_dod_v2(doc, out):
    in_dod = False
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        m = HEADING.match(line)
        if m:
            in_dod = "definition of done" in m.group(2).strip().lower()
            continue
        if not in_dod or not re.match(r"^\s*[-*]\s+", line):
            continue
        ph = _find_banned_placeholder(line)
        if ph:
            _report(out, doc, i, "R15", f"banned placeholder \"{ph}\" in Definition of Done")
        hit = _match_anti2(line)
        if hit:
            _report(out, doc, i, "R15", f"ANTI-2 blind assertion/check ({hit}) in Definition of Done")


def _has_ownership_map(doc):
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        s = line.strip()
        if not (HEADING.match(s) or s.startswith(("|", "**"))):
            continue
        low = s.lower()
        if "sở hữu hợp đồng" in low or "ownership map" in low:  # i18n-allow
            return True
    return False


def _plan_yeu_cau_model_effort(path):
    """Enforce Model & Effort table starting from request 2026-11-20-1230 or date >= 2026-11-21."""
    name = os.path.basename(path)
    if re.match(r"^\d{4}-\d{2}-\d{2}-\d{4}\b", name):
        return name[:15] >= "2026-11-20-1230"
    if re.match(r"^\d{4}-\d{2}-\d{2}\b", name):
        return name[:10] >= "2026-11-21"
    return False


def _check_model_effort_section(doc, out):
    heading_idx = None
    section_lines = []
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        m = HEADING.match(line)
        if m:
            title = m.group(2).strip().lower()
            if heading_idx is not None:
                break
            if "phân bổ model" in title or "model & effort" in title:  # i18n-allow
                heading_idx = i
            continue
        if heading_idx is not None:
            section_lines.append(line.lower())
    if heading_idx is None:
        _report(out, doc, 0, "R15", "plan missing required '## Phân bổ Model & Effort' section")  # i18n-allow
        return
    body = "\n".join(section_lines)
    missing = [phase for phase in ("implement", "qc", "report") if phase not in body]
    if missing:
        _report(out, doc, heading_idx, "R15",
                f"'## Phân bổ Model & Effort' missing phase allocation(s): {', '.join(missing)}")  # i18n-allow


def _extract_owner_task_ids(cell):
    """Extract task IDs (T1.1, QC1.1, ...) from an Ownership Map owner cell."""
    ids = []
    for m in _OWN_TASK_ID_RE.finditer(cell):
        st, en = m.start(), m.end()
        if st > 0 and (cell[st - 1].isalnum() or cell[st - 1] == "_"):
            continue
        if en < len(cell) and (cell[en].isalnum() or cell[en] in ("_", "/")):
            continue
        if en + 1 < len(cell) and cell[en] == "." and cell[en + 1].isalpha():
            continue
        ids.append(m.group(0))
    return ids


def _ownership_map_slice(doc):
    """Return (anchor_idx, table_rows) for the Ownership Map section, or None when absent."""
    start_idx, h_level = None, None
    for i, line in enumerate(doc.lines):
        if doc.in_fence[i]:
            continue
        s = line.strip()
        m = HEADING.match(s)
        low = s.lower()
        if m and ("sở hữu hợp đồng" in low or "ownership map" in low):  # i18n-allow
            start_idx, h_level = i, len(m.group(1))
            break
    if start_idx is None:
        for i, line in enumerate(doc.lines):
            if doc.in_fence[i]:
                continue
            s = line.strip()
            low = s.lower()
            if s.startswith(("|", "**")) and ("sở hữu hợp đồng" in low or "ownership map" in low):  # i18n-allow
                start_idx = i
                break
    if start_idx is None:
        return None
    end_idx = len(doc.lines)
    for i in range(start_idx + 1, len(doc.lines)):
        if doc.in_fence[i]:
            continue
        m = HEADING.match(doc.lines[i].strip())
        if m and (h_level is None or len(m.group(1)) <= h_level):
            end_idx = i
            break
    raw_rows = [
        (i, doc.lines[i])
        for i in range(start_idx, end_idx)
        if not doc.in_fence[i] and doc.lines[i].strip().startswith("|")
    ]
    return start_idx, raw_rows


def _check_ownership_map_v242(doc, tasks, out):
    """Validate Ownership Map table rows and owner task IDs for plans >= OPT_V242_MOC."""
    found = _ownership_map_slice(doc)
    if found is None:
        return
    anchor_idx, raw_rows = found
    sep_idx = next(
        (pos for pos, (_, line) in enumerate(raw_rows) if re.match(r"^\s*\|?\s*:?-{3,}", line)),
        None,
    )
    data_start = sep_idx + 1 if sep_idx is not None else 0
    data_rows = [(idx, _r14_o(line)) for idx, line in raw_rows[data_start:]]
    if sep_idx is None and data_rows:
        hdr = " ".join(data_rows[0][1]).lower()
        if any(k in hdr for k in ("hợp đồng", "contract", "sở hữu", "owner")):  # i18n-allow
            data_rows = data_rows[1:]
    if not data_rows:
        _report(out, doc, anchor_idx, "R15", "Ownership Map section has no table data rows")
        return
    actual_ids = {t[1] for t in tasks}
    empty_vals = {"", "tbd", "todo", "n/a", "..."}
    for row_idx, cells in data_rows:
        c0 = cells[0].strip("`* -—–").strip() if len(cells) >= 1 else ""
        c1 = cells[1].strip("`* -—–").strip() if len(cells) >= 2 else ""
        if c0.lower() in empty_vals or c1.lower() in empty_vals:
            _report(out, doc, row_idx, "R15", "Ownership Map row has empty contract or owner cell")
            continue
        owner_ids = _extract_owner_task_ids(cells[1])
        if not owner_ids:
            _report(out, doc, row_idx, "R15", "Ownership Map row is missing an owner task ID")
            continue
        for tid in owner_ids:
            if tid not in actual_ids:
                _report(out, doc, row_idx, "R15",
                        f"Ownership Map references unknown owner task `{tid}` not in plan")


def r15_loi(doc: Doc, check_dir: bool = True) -> list[str]:
    """Validate plan task blocks for R15 (legacy before R15_MOC, full V2+ from R15_MOC onward)."""
    if check_dir and os.path.basename(os.path.dirname(os.path.abspath(doc.path))) != "plan":
        return []
    if not _plan_sau_moc(doc.path):
        return _legacy_r15(doc)
    out = []
    is_quick = _is_quick_plan(doc)
    tasks = _extract_plan_tasks(doc)
    contract_tasks = 0
    for task in tasks:
        if _check_task_v2(doc, task, is_quick, out):
            contract_tasks += 1
    _check_dod_v2(doc, out)
    if contract_tasks >= 2:
        if not _has_ownership_map(doc):
            _report(out, doc, 0, "R15",
                    "plan has >= 2 contract code tasks without an Ownership Map section")
        elif _slug_at_least_v242(doc.path):
            _check_ownership_map_v242(doc, tasks, out)
    if not is_quick and _plan_yeu_cau_model_effort(doc.path):
        _check_model_effort_section(doc, out)
    return out


def rule_r15(doc, out):
    """Enforce R15 plan task specifications and ANTI-2 / placeholder guards."""
    out.extend(r15_loi(doc, check_dir=True))


# --------------------- R16: scenario & Bug Board CLI flag / length checks

CLI_DOC_SCENARIO_MAX_LINES = 40
_CLI_SCRIPT_RE = re.compile(
    r"(?:^|[\s`\"'(|])(?:\./)?scripts/([A-Za-z0-9_.-]+\.py)\b(.*)"
)
_CLI_TDQ_RE = re.compile(
    r"(?:^|[\s`\"'(|\$])tdq\s+([A-Za-z][A-Za-z0-9_-]*)\b(.*)$"
)
_TDQ_GROUP_SCRIPTS = {
    "state": "tdq_state.py", "state-get": "tdq_state.py", "state-next": "tdq_state.py",
    "finish": "tdq_finish.py", "lint": "doc_lint.py", "doc-lint": "doc_lint.py",
    "mcp": "mcp_policy.py", "mcp-policy": "mcp_policy.py",
    "budget": "token_budget.py", "token-budget": "token_budget.py",
    "domains": "tdq_domains.py", "domains-route": "tdq_domains.py",
    "ccr": "tdq_ccr.py", "archify": "tdq_archify.py", "archify-hash": "tdq_archify.py",
    "plan": "tdq_plan_scaffold.py", "skill": "skill_inventory.py",
    "doc": "tdq_doc_server.py", "url": "tdq_doc_server.py", "timing": "tdq_timing.py",
    "config": "tdq_config.py", "lease": "tdq_lease.py", "readiness": "tdq_readiness.py",
    "lsp": "tdq_lsp.py", "team": "tdq_team.py", "test": "tdq_test.py",
    "setup": "tdq_setup.py", "vision-diff": "tdq_vision_diff.py",
    "simulate": "tdq_simulate_verify.py", "graphify": "tdq_graphify.py",
    "i18n-check": "i18n_check.py", "devtool-mcp": "tdq_devtool_mcp.py",
    "bench": "tdq_bench.py",
}
_TDQ_EXTRA_FLAGS = {
    "lint": {"--pair", "--help", "--version"},
    "doc-lint": {"--pair", "--help", "--version"},
    "state": {"--cwd", "--json", "--expect-version", "--help", "--version"},
    "mcp": {"--cwd", "--json", "--schema-json", "--profile", "--help", "--version"},
    "budget": {"--kiem", "--goc", "--help", "--version"},
    "domains": {"--prompt", "--explicit", "--json", "--persona", "--cwd", "--role", "--help", "--version"},
    "domains-route": {"--prompt", "--explicit", "--json", "--persona", "--cwd", "--role", "--help", "--version"},
}
_CLI_FLAG_RE = re.compile(r"^(--[A-Za-z0-9][A-Za-z0-9-]*)(?:=.*)?$")
_CLI_FLAG_SCAN_RE = re.compile(r"--[A-Za-z0-9][A-Za-z0-9-]*")
_CLI_SHELL_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||[;|#])\s*")
_SCRIPT_FLAGS_CACHE: dict[tuple[str, int, int, str | None], set[str]] = {}


def _cli_doc_scope(path: str) -> tuple[str | None, str | None]:
    """Return ('scenarios'|'bugs', repo_root) when path sits under docs/tdq/{scenarios,bugs}/."""
    norm = os.path.abspath(path).replace("\\", "/")
    for kind in ("scenarios", "bugs"):
        marker = f"/docs/tdq/{kind}/"
        if marker in norm:
            root = norm[:norm.index(marker)] or os.path.sep
            return kind, root
    return None, None


def _resolve_cli_script(script_name: str, repo_root: str | None) -> str | None:
    """Locate `scripts/<script_name>` in `repo_root` (fallback to TDQ scripts when absent)."""
    if ".." in script_name or "/" in script_name or "\\" in script_name:
        return None
    if repo_root is not None:
        scripts_dir = os.path.join(repo_root, "scripts")
        if os.path.isdir(scripts_dir):
            cand = os.path.join(scripts_dir, script_name)
            return cand if os.path.isfile(cand) else None
    fallback = os.path.join(os.path.dirname(os.path.abspath(__file__)), script_name)
    return fallback if os.path.isfile(fallback) else None


def _docstring_node_ids(tree: ast.AST) -> set[int]:
    """Return object ids of leading docstring Constant nodes across module/class/function bodies."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            continue
        first = body[0]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            ids.add(id(first.value))
    return ids


def _add_argument_flags(call: ast.Call) -> set[str]:
    """Extract `--flag` strings (plus `--no-...` for BooleanOptionalAction) from one Call node."""
    found: set[str] = set()
    for arg in call.args:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("--"):
            found.add(arg.value)
    has_bool_opt = any(
        kw.arg == "action" and "BooleanOptionalAction" in ast.dump(kw.value)
        for kw in call.keywords
    )
    if has_bool_opt:
        found.update(f"--no-{flag[2:]}" for flag in list(found))
    return found


def _parse_script_flags(source: str) -> tuple[set[str], set[str], bool]:
    """Return (argparse_flags, string_literal_flags, supports_help) from Python source."""
    supports_help = any(tok in source for tok in ("argparse", "ArgumentParser", "--help"))
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set(), set(_CLI_FLAG_SCAN_RE.findall(source)), supports_help
    doc_ids = _docstring_node_ids(tree)
    ap_flags: set[str] = set()
    str_flags: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name == "add_argument":
                ap_flags.update(_add_argument_flags(node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
            str_flags.update(_CLI_FLAG_SCAN_RE.findall(node.value))
    return ap_flags, str_flags, supports_help


def _help_cli_flags(script_path: str, subcommand: str | None) -> set[str]:
    """Probe `<script> [subcommand] --help` safely to catch dynamic argparse options."""
    cmd = [sys.executable, "-B", script_path]
    if subcommand:
        cmd.append(subcommand)
    cmd.append("--help")
    env = dict(os.environ, TDQ_LOG="0")
    try:
        proc = subprocess.run(cmd, check=False, capture_output=True, encoding="utf-8",
                              errors="replace", text=True, timeout=3, env=env)
    except (OSError, subprocess.SubprocessError):
        return set()
    return set(_CLI_FLAG_SCAN_RE.findall(proc.stdout + "\n" + proc.stderr))


def _valid_script_flags(script_path: str, subcommand: str | None) -> tuple[set[str], bool]:
    """Return (declared_flags, has_argparse) for `script_path`, caching by file stat."""
    try:
        st = os.stat(script_path)
    except OSError:
        return set(), False
    key = (os.path.abspath(script_path), st.st_mtime_ns, st.st_size, subcommand)
    cached = _SCRIPT_FLAGS_CACHE.get(key)
    if cached is not None:
        return cached
    try:
        with open(script_path, encoding="utf-8", errors="ignore") as fh:
            source = fh.read()
    except OSError:
        return set(), False
    ap_flags, str_flags, supports_help = _parse_script_flags(source)
    flags = (ap_flags | {"--help"}) if ap_flags else (str_flags | ({"--help"} if supports_help else set()))
    result = (flags, "argparse" in source)
    _SCRIPT_FLAGS_CACHE[key] = result
    return result


def _tokenize_cli_tail(raw_tail: str) -> tuple[str | None, list[str]]:
    """Return (optional_subcommand, [--flags]) from the argument tail of one command."""
    cmd_part = _CLI_SHELL_SPLIT_RE.split(raw_tail, maxsplit=1)[0]
    try:
        tokens = shlex.split(cmd_part)
    except ValueError:
        tokens = cmd_part.split()
    subcommand = None
    flags: list[str] = []
    for tok in tokens:
        if "scripts/" in tok and tok.endswith(".py"):
            break
        m = _CLI_FLAG_RE.match(tok)
        if m:
            flags.append(m.group(1))
        elif subcommand is None and not flags and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", tok):
            subcommand = tok
    return subcommand, flags


def _extract_cli_invocations(line: str, is_fenced: bool) -> list[tuple[str, str | None, list[str], str | None]]:
    """Extract (script_name, subcommand, [--flags], tdq_group) invocations from one markdown line."""
    segments = [line] if is_fenced else [
        *[m.group(0)[1:-1] for m in INLINE_CODE.finditer(line)],
        INLINE_CODE.sub(" ", line),
    ]
    found: list[tuple[str, str | None, list[str], str | None]] = []
    for seg in segments:
        match = _CLI_SCRIPT_RE.search(seg)
        if match:
            subcommand, flags = _tokenize_cli_tail(match.group(2))
            found.append((match.group(1), subcommand, flags, None))
            continue
        tdq_m = _CLI_TDQ_RE.search(seg)
        if tdq_m:
            group = tdq_m.group(1).lower()
            script_name = _TDQ_GROUP_SCRIPTS.get(group)
            if script_name:
                subcommand, flags = _tokenize_cli_tail(tdq_m.group(2))
                found.append((script_name, subcommand, flags, group))
    return found


def _check_cli_invocation(doc: Doc, idx: int, invocation: tuple[str, str | None, list[str], str | None],
                          effective_root: str | None, out: list[str]) -> None:
    """Validate one extracted `scripts/<name>.py` or `tdq <group>` invocation against `effective_root`."""
    script_name, subcommand, flags, tdq_group = invocation
    script_path = _resolve_cli_script(script_name, effective_root)
    if not script_path:
        _report(out, doc, idx, "R16", f"referenced script `scripts/{script_name}` does not exist")
        return
    valid, has_argparse = _valid_script_flags(script_path, subcommand)
    if tdq_group is not None:
        valid = valid | _TDQ_EXTRA_FLAGS.get(tdq_group, {"--cwd", "--json", "--expect-version", "--help", "--version"})
    help_probed = False
    label = f"tdq {tdq_group}" if tdq_group else f"scripts/{script_name}"
    for flag in flags:
        if flag in valid:
            continue
        if has_argparse and not help_probed:
            valid = valid | _help_cli_flags(script_path, subcommand)
            help_probed = True
        if flag not in valid:
            _report(out, doc, idx, "R16", f"unknown CLI flag `{flag}` for `{label}`")


def validate_cli_flags(doc: Doc, repo_root: str | None = None) -> list[str]:
    """Validate `scripts/<name>.py` existence and `--flag` tokens in a scenario or Bug Board Doc."""
    _, inferred_root = _cli_doc_scope(doc.path)
    effective_root = repo_root if repo_root is not None else inferred_root
    out: list[str] = []
    for idx, line in enumerate(doc.lines):
        for invocation in _extract_cli_invocations(line, doc.in_fence[idx]):
            _check_cli_invocation(doc, idx, invocation, effective_root, out)
    return out


def _scenario_exempt_first_line(doc: Doc) -> bool:
    """Return True when line 1 explicitly exempts the doc from R16."""
    if not doc.lines:
        return False
    found = ALLOW.search(doc.lines[0])
    return bool(found) and found.group(1) == "R16"


def rule_cli_docs(doc, out):
    """Validate scenario line cap (<= 40) and script/flag names under docs/tdq/{scenarios,bugs}/."""
    kind, repo_root = _cli_doc_scope(doc.path)
    if kind is None or not any(line.strip() for line in doc.lines):
        return
    if kind == "scenarios" and not _scenario_exempt_first_line(doc):
        base = os.path.basename(doc.path).lower()
        has_markers = any(k in "\n".join(doc.lines).lower() for k in ("goal", "act", "assert"))
        if (base not in ("readme.md", "index.md") or has_markers) and len(doc.lines) > CLI_DOC_SCENARIO_MAX_LINES:
            out.append(
                f"{doc.path}:1: [R16] scenario has {len(doc.lines)} lines "
                f"(> {CLI_DOC_SCENARIO_MAX_LINES}) — keep E2E scenarios concise"
            )
    out.extend(validate_cli_flags(doc, repo_root=repo_root))


# --------------------- R17: Plain Chat Turn Approval UX (no legacy AskUserQuestion or gate popups)

_R17_SKILL_RE = re.compile(r"(?:^|/)skills/([^/]+)/SKILL\.md$")
_R17_REF_RE = re.compile(r"(?:^|/)skills/([^/]+)/(?:.+/)?references/.+\.md$")
_R17_RULE_RE = re.compile(r"(?:^|/)rules/[^/]+\.md$")
_R17_LEGACY_TOOL_RE = re.compile(r"\bAskUserQuestion\b")
_R17_ASK_Q_RE = re.compile(r"\bask_question\b")
_R17_CLAUSE_SPLIT_RE = re.compile(r";\s*|[.!?](?:\s+|$)")
_R17_NEGATED_ASK_RE = re.compile(
    r"(?:\b(?:never|do\s+not|don't|cannot|can't|ban(?:ned)?|forbid(?:s|den)?|prohibit(?:s|ed)?"
    r"|avoid|without|zero|0|no|disabl(?:e|es|ed)|den(?:y|ies|ied)|block(?:s|ed)?)\b"
    r"|instead\s+of|rather\s+than)[^;\n]{0,55}\bask_question\b",
    re.IGNORECASE,
)
_R17_POST_NEGATED_ASK_RE = re.compile(
    r"\bask_question\b[^;\n]{0,45}\b(?:disabled|banned|blocked|denied|forbidden|hard-blocked|hard-denied)\b",
    re.IGNORECASE,
)
_R17_APPROVAL_GATE_RE = re.compile(r"\b(?:approv\w*|commit|merge|confirm)\b", re.IGNORECASE)
_R17_QUICK_GATE_RE = re.compile(r"\b(?:quick|mini-plan|express)\b", re.IGNORECASE)
_R17_DISAMBIG_RE = re.compile(r"\b(?:ambiguit\w*|disambiguat\w*|clarif\w*|interview)\b", re.IGNORECASE)
_R17_PRESENT_RE = re.compile(
    r"\b(?:present|post|show|print|output)\b[^\n]{0,80}\b(?:summary|links?|clickable)\b",
    re.IGNORECASE,
)
_R17_CHAT_TURN_RE = re.compile(
    r"\b(?:plain\s+chat(?:\s+turn)?|in\s+chat|chat\s+turn|chat\s+reply|reply\s+in\s+chat|user(?:'s)?\s+reply)\b",
    re.IGNORECASE,
)
_R17_GATE_SKILLS = ("tdq-spec", "tdq-plan", "tdq-qc-report")
_R17_CHECK2_SKILLS = _R17_GATE_SKILLS + ("tdq-deep",)


def _r17_scope(path: str) -> tuple[str | None, str | None]:
    """Return ('skill'|'reference'|'rule', skill_name) when `path` is under skills/ or rules/."""
    norm = os.path.abspath(path).replace("\\", "/")
    m_skill = _R17_SKILL_RE.search(norm)
    if m_skill:
        return "skill", m_skill.group(1)
    m_ref = _R17_REF_RE.search(norm)
    if m_ref:
        return "reference", m_ref.group(1)
    if _R17_RULE_RE.search(norm) and "/references/rules/" not in norm:
        return "rule", None
    return None, None


def _r17_has_positive_ask_question(line: str) -> bool:
    """Return True when a prose line positively instructs calling `ask_question`."""
    if not _R17_ASK_Q_RE.search(line):
        return False
    for clause in _R17_CLAUSE_SPLIT_RE.split(line):
        if not _R17_ASK_Q_RE.search(clause):
            continue
        if _R17_NEGATED_ASK_RE.search(clause) or _R17_POST_NEGATED_ASK_RE.search(clause):
            continue
        return True
    return False


def _r17_has_gate_ask_question(line: str) -> bool:
    """Compatibility alias kept for callers testing R17 positive `ask_question` detection."""
    return _r17_has_positive_ask_question(line)


def _r17_line_allowed_first(doc: Doc) -> bool:
    """Return True when line 1 carries a file-level R17 exemption comment."""
    if not doc.lines:
        return False
    found = ALLOW.search(doc.lines[0])
    return bool(found) and found.group(1) == "R17"


def r17_loi(doc: Doc) -> list[str]:
    """Check R17 Plain-Chat Everywhere UX on scoped skills, references, and rules."""
    kind, skill_name = _r17_scope(doc.path)
    if kind is None:
        return []
    out: list[str] = []
    for idx, line in enumerate(doc.lines):
        if doc.in_fence[idx]:
            continue
        if _R17_LEGACY_TOOL_RE.search(line):
            _report(out, doc, idx, "R17",
                    "legacy `AskUserQuestion` is banned — use plain chat turn only")
        elif _r17_has_positive_ask_question(line):
            _report(out, doc, idx, "R17",
                    "`ask_question` UI is disabled — use plain chat turn (never instruct calling `ask_question`)")
    if kind == "skill" and skill_name in _R17_GATE_SKILLS and not _r17_line_allowed_first(doc):
        prose = "\n".join(line for i, line in enumerate(doc.lines) if not doc.in_fence[i])
        if not (_R17_PRESENT_RE.search(prose) and _R17_CHAT_TURN_RE.search(prose)):
            out.append(
                f"{doc.path}:1: [R17] {skill_name}/SKILL.md must instruct presenting "
                "summary/clickable links in a plain chat turn for approval"
            )
    return out


def rule_r17(doc, out):
    """Enforce R17 Plain Chat Approval UX across skills, references, and rules."""
    kind, _ = _r17_scope(doc.path)
    if kind is None:
        return
    findings = r17_loi(doc)
    _log(f"R17 {os.path.basename(doc.path)} → {len(findings)} finding(s)")
    out.extend(findings)


RULES = [rule_r1, rule_r2, rule_r3, rule_r4, rule_r5, rule_r6, rule_r7, rule_r8,
         rule_r9, rule_r10, rule_r11, rule_r15, rule_cli_docs, rule_r17]

# Directories holding records / machine-generated files — bound by R8 only, see lint_file().
OUTPUT_DIRS = (os.path.join("docs", "tdq"), os.path.join("docs", "workinglog"),
               "graphify-out")


_CONTRACT_FIELD_RE = re.compile(
    r"(?:^|[|])\s*(?:[-*]\s*)?(Để|Ra|Kiểm|Không dùng cho)\s*:"  # i18n-allow
)
_DUNG_INLINE_SPLIT_RE = re.compile(
    r"(?:\s*[—–]\s*|\s+)(?=(?:Để|Ra|Kiểm|Không dùng cho)\s*:)"  # i18n-allow
)


def _mask_inline_code_keep_len(text):
    """Replace inline backtick spans with equal-length spaces so pipe splits skip code."""
    return INLINE_CODE.sub(lambda m: " " * len(m.group(0)), text)


def _extract_contract_fields(text, fields):
    """Collect non-empty CONTRACT_FIELDS from single-line or pipe-separated contract text."""
    masked = _mask_inline_code_keep_len(text)
    matches = list(_CONTRACT_FIELD_RE.finditer(masked))
    for pos, match in enumerate(matches):
        val_start = match.end()
        next_pipe = masked.find("|", val_start)
        val_end = len(text)
        if pos + 1 < len(matches):
            val_end = min(val_end, matches[pos + 1].start())
        if next_pipe != -1:
            val_end = min(val_end, next_pipe)
        if text[val_start:val_end].strip():
            fields.add(match.group(1))


def _parse_dung_header(rest):
    """Return `(skill_name, inline_fields_tail)` parsed from `- Dùng: <rest>`."""  # i18n-allow
    split_m = _DUNG_INLINE_SPLIT_RE.search(rest)
    if split_m:
        head = rest[:split_m.start()].strip()
        tail = rest[split_m.end():].strip()
    else:
        head = rest.strip()
        tail = ""
    if head.endswith("(mcp)"):
        head = head[:-len("(mcp)")].strip()
    return head.strip("`*"), tail


def _plan_contracts(lines):
    """{skill name: (line index, set of fields present)} from the `- Dùng:` blocks of a plan."""  # i18n-allow
    blocks = {}
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("- Dùng:"):  # i18n-allow
            continue
        name, inline_tail = _parse_dung_header(stripped[len("- Dùng:"):].strip())  # i18n-allow
        fields = set()
        if inline_tail:
            _extract_contract_fields(inline_tail, fields)
        for j in range(i + 1, min(i + 1 + CONTRACT_SCAN, len(lines))):
            body = lines[j].strip()
            if body.startswith("- Dùng:") or HEADING.match(body) or _R15_TASK_RE.match(body):  # i18n-allow
                break
            _extract_contract_fields(body, fields)
        if name and name not in blocks:
            blocks[name] = (i, fields)
    return blocks


def pair(spec_path, plan_path):
    """Every DÙNG row of spec §3b needs a contract block and §1c M<k> needs Plan Req mapping."""  # i18n-allow
    _log(f"pairing {os.path.basename(spec_path)} ↔ {os.path.basename(plan_path)}")
    try:
        spec = Doc(spec_path)
        plan_doc = Doc(plan_path)
    except OSError as exc:
        print(f"--pair: cannot read the file ({exc})", file=sys.stderr)
        return 1
    rows = _spec3b_rows(spec)
    sec_1c = _parse_spec_1c_slices(spec.lines)
    has_1c_inc = bool(sec_1c and any(s["status"] == "included" for s in sec_1c["slices"]))
    if not rows and not has_1c_inc:
        print(f"{spec_path}:1: [R8] the spec has no §3b table to pair against")
        return 1
    blocks = _plan_contracts(plan_doc.lines)
    problems = _check_pair_3b_problems(plan_doc.lines, plan_path, rows or [], blocks)
    problems.extend(r15_loi(plan_doc, check_dir=False))
    problems.extend(_check_spec_1c_traceability(spec.lines, plan_doc, plan_path))
    for problem in problems:
        print(problem)
    return 1 if problems else 0


def _check_pair_3b_problems(plan_lines, plan_path, rows, blocks):
    """Validate `## Cụm song song` and §3b DÙNG/USE contract blocks in plan."""  # i18n-allow
    problems = []
    if not any(l.strip().lower().startswith("## c\u1ee5m song song") for l in plan_lines):
        problems.append(f"{plan_path}:1: [R8] plan missing the section `## C\u1ee5m song song` "
                        "\u2014 mandatory in every plan; \"m\u1ed9t c\u1ee5m v\u00ec <l\u00fd do>\" is still valid")
    for _, cells in rows:
        if cells[2].replace("*", "").strip() not in ("D\u00d9NG", "USE"):
            continue
        skill = cells[0].replace("*", "").strip().strip("`")
        if skill not in blocks:
            problems.append(f"{plan_path}:1: [R8] skill {skill} has no contract block in the plan")
            continue
        line_no, fields = blocks[skill]
        for field in CONTRACT_FIELDS:
            if field not in fields:
                problems.append(f"{plan_path}:{line_no + 1}: [R8] skill {skill} missing the field {field}")
    return problems



# --------------------- R12: a file produced for the user must be written in Vietnamese

# The output-language gate. It is the precondition of direction A (rules written in English):
# that move is only safe while something MEASURES that the output for the user does not drift
# into English along with the rules. It inspects the produced FILE, not what the model prints to
# chat — the hook deliberately never reads the transcript (hooks/scripts/stop_gate.py:5); version
# 0.1.8 did read it and blocked valid turns by mistake.
# The only language this rule can measure: its detector is the Vietnamese diacritic alphabet.
R12_LANG = "vi"
R12_DAU_TV = re.compile(
    "[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]",  # i18n-allow
    re.IGNORECASE)
# Stripped before counting: backticked identifiers, URLs, markdown link targets. Those are almost
# always English and legitimately present in every Vietnamese report.
R12_INLINE = re.compile(r"`[^`]*`|https?://\S+|\[[^\]]*\]\([^)]*\)")
R12_TU = re.compile(r"[A-Za-zÀ-ỹ][A-Za-zÀ-ỹ'’-]*")  # i18n-allow
# Below the word threshold sit labels, table cells, constant names — too few words to judge a language.
R12_TOI_THIEU_TU = 6
# One stray sentence is not evidence; three prose lines in a row make a paragraph.
R12_TOI_THIEU_DONG = 3


def _r12_van_xuoi(line):
    """None = does not qualify as prose (breaks the run). True/False = carries Vietnamese marks or not."""
    text = R12_INLINE.sub(" ", line)
    stripped = text.strip()
    if stripped.startswith(("|", ">", "#", "-", "*", "<!--")) or re.match(r"^\d+\.\s", stripped):
        return None
    if len(R12_TU.findall(text)) < R12_TOI_THIEU_TU:
        return None
    return bool(R12_DAU_TV.search(text))


def _doc_lang(path):
    """The `doc_lang` of the request owning this file, or the default when there is no state.

    Read from `docs/tdq/state.json` of the nearest enclosing project. Only the state
    knows which language the user reads; the file itself cannot say.
    """
    goc = os.path.abspath(os.environ.get("TDQ_PROJECT_DIR") or os.path.dirname(path) or ".")
    while True:
        state = os.path.join(goc, "docs", "tdq", "state.json")
        if os.path.isfile(state):
            try:
                with open(state, encoding="utf-8") as f:
                    return (json.load(f).get("doc_lang") or R12_LANG).strip().lower()
            except (OSError, ValueError, AttributeError):
                return R12_LANG
        cha = os.path.dirname(goc)
        if cha == goc:
            return R12_LANG
        goc = cha


def rule_r12(doc, out):
    """A long prose paragraph in the wrong language → reported once, on its first line.

    The detector reads Vietnamese diacritics, so it can only judge Vietnamese: the rule runs
    when `doc_lang` is `vi` and stands down for every other language, where a wrong-language
    paragraph is not measurable by a machine and QC reads it instead.
    """
    if _doc_lang(doc.path) != R12_LANG:
        return
    dau = None
    dai = 0
    for i, line in enumerate(doc.lines + [""]):
        co_dau = None if i >= len(doc.lines) or doc.in_fence[i] else _r12_van_xuoi(line)
        if co_dau is False:
            if dau is None:
                dau = i
            dai += 1
            continue
        if dau is not None and dai >= R12_TOI_THIEU_DONG and not doc.allowed(dau, "R12"):
            out.append(f"{doc.path}:{dau + 1}: [R12] paragraph with no Vietnamese diacritic "
                       f"({dai} lines) — a file produced for the user must be written in Vietnamese")
        dau = None
        dai = 0


# --------------------- R14: a numeric threshold in spec §6 must carry a measurement and a fallback

# The slug the rule landed with. Specs before it are not bound: they were written without the
# two columns, and back-filling them would touch files outside the request.
R14_MOC = "2026-10-03-0732"
R14_SLUG = re.compile(r"\d{4}-\d{2}-\d{2}-\d{4}")
# Header aliases per document language (`doc_lang`): a spec written in English names the same
# columns in English, and matching the Vietnamese headers only made every English spec fail R14.
R14_COT_PASS = ("điều kiện pass", "pass condition", "pass criteria")  # i18n-allow
R14_COT_DO = ("đo trước", "measured before", "prior measurement", "measurement")  # i18n-allow
R14_COT_DU_PHONG = ("dự phòng nếu trượt", "fallback")  # i18n-allow
# A number not glued to a word, a decimal or a section sign: `Q12`, `R14`, `v0.3.3` and
# `§2 dòng 1` (a pointer to section 2, not "2 lines") never read as a threshold.  # i18n-allow
R14_SO = r"(?<![\w.,§])(\d+(?:[.,]\d+)*)(?![\w.,]*\d)"
R14_DON_VI = r"(?:MB|GB|KB|%|ms|giây|phút|token|ký tự|dòng|s|(?i:qps|rps|fps|mbps))(?!\w)"  # i18n-allow
# A comparator followed by a number. `->` / `=>` are arrows, not "greater than".
R14_SO_SANH = re.compile(
    r"(?:≤|≥|<=|>=|<|(?<![-=])>|(?<!\w)(?:tối đa|tối thiểu|không quá|ít nhất)(?!\w))"  # i18n-allow
    r"\s*~?\s*" + R14_SO, re.IGNORECASE)
# The words for "above"/"below" are also plain prepositions ("over 103 specs"), so they only
# count as a comparator when the number carries a unit.
R14_GIOI_TU = re.compile(r"(?<!\w)(?:trên|dưới)\s*~?\s*" + R14_SO + r"\s*" + R14_DON_VI,  # i18n-allow
                         re.IGNORECASE)
R14_SO_DON_VI = re.compile(R14_SO + r"\s*" + R14_DON_VI)
R14_METRIC_DON_VI = (
    r"(?:MB|mb|GB|gb|KB|kb|B|(?i:bytes?|%|ms|giây|phút|min|hours?|giờ|s|sec|"  # i18n-allow
    r"qps|rps|fps|mbps|tok|tokens?|ký\s*tự|chars?|dòng|lines?))(?!\w)"  # i18n-allow
)
R14_GIOI_TU_METRIC = re.compile(
    r"(?<!\w)(?i:trên|dưới)\s*~?\s*" + R14_SO + r"\s*" + R14_METRIC_DON_VI  # i18n-allow
)
R14_SO_METRIC = re.compile(R14_SO + r"\s*" + R14_METRIC_DON_VI)
_R14_INV_RE = re.compile(r"\[INV\]|\bINV(?:-\d+|\d+)?\b")
_R14_BARE_ZERO_ONE_RE = re.compile(r"^[~≈=<>]*\s*[01]\s*\??$")
_R14_WEAK_MEASUREMENT_RE = re.compile(
    r"(?i)(?:\b(?:tbd|todo|chưa\s+đo|chưa\s+rõ|pending|unknown)\b(?:\s*(?:#|v|lần)?\s*\d+(?:\.\d+)*)?"  # i18n-allow
    r"|\bp(?:50|90|95|99)\b|\b[QMR]\d+\b|^v\d+(?:\.\d+)*$)"
)
_R14_BAD_FALLBACK_RE = re.compile(
    r"^(?:tbd|todo|n/a|none|unknown|chưa\s+có|chưa\s+rõ|\.\.\.|\?+|-|—|–|<[^>]+>)$",  # i18n-allow
    re.IGNORECASE,
)
R14_RONG = {"", "—", "-", "–"}


_R14_EXEMPT_PVAL_RE = re.compile(
    r"\bp(?:[-_]?val(?:ue)?|[-_]?adj)?\s*(?:<=|\u2264|<)\s*0?\.\d+\b",
    re.IGNORECASE,
)
_R14_EXEMPT_RATIO_RE = re.compile(
    r"(?:(?:>=|\u2265|<=|\u2264|<|>)\s*)?(?:4\.5|3\.0)\s*:\s*1\b",
)


def _r14_mask_stat_ratios(cell):
    """Mask statistical p-values and WCAG contrast ratios on non-code domains."""
    masked = _R14_EXEMPT_PVAL_RE.sub(" ", cell)
    return _R14_EXEMPT_RATIO_RE.sub(" ", masked)


def _r14_has_metric_threshold(cell, allow_stat_exempt=False):
    """True when PASS cell holds a numeric threshold carrying a physical/budget unit."""
    target = _r14_mask_stat_ratios(cell) if allow_stat_exempt else cell
    for mau in (R14_GIOI_TU_METRIC, R14_SO_METRIC):
        for m in mau.finditer(target):
            if m.group(1) not in ("0", "1"):
                return True
    return False


def _r14_nguong(cell, allow_stat_exempt=False):
    """True when a PASS cell states a numeric threshold, not a presence/absence check.

    A bare 0 or 1 is a presence check (`≥ 1 test`, `0 failure`), never a threshold. Inline code
    counts like any other text: exempting it let a threshold dodge R14 just by being wrapped
    in backticks (`≤ 200 MB`).
    """
    target = _r14_mask_stat_ratios(cell) if allow_stat_exempt else cell
    for mau in (R14_SO_SANH, R14_GIOI_TU, R14_SO_DON_VI):
        for m in mau.finditer(target):
            if m.group(1) not in ("0", "1"):
                return True
    return False


def _r14_o(line):
    """Split a table row into stripped cells; `\\|` is a literal pipe, not a separator."""
    body = line.strip().removeprefix("|")
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", body)]


def _r14_cot(header, ten):
    """Index of the first header cell holding one of the aliases in `ten`, else None."""
    if header is None:
        return None
    for idx, cell in enumerate(header):
        if any(bi_danh in cell.lower() for bi_danh in ten):
            return idx
    return None


def _r14_has_valid_measurement(do_text):
    """Return True when `Đo trước` holds a real numeric measurement rather than bare 0/1/TBD/p95."""
    probe = do_text.strip().strip("`*_ ").strip()
    if _R14_BARE_ZERO_ONE_RE.match(probe):
        return False
    masked = _R14_WEAK_MEASUREMENT_RE.sub(" ", probe)
    return bool(re.search(r"\d", masked))


def _check_r14_row(line_no, cells, cols, allow_stat_exempt=False, is_sdd2=False):
    """Validate one `| Qn |` row of spec §6; return error message or None."""
    c_pass, c_do, c_du = cols
    if not cells or not re.fullmatch(r"Q\d+", cells[0]):
        return None
    if c_pass >= len(cells):
        return None
    item_text = cells[1] if len(cells) > 1 else ""
    is_inv = bool(_R14_INV_RE.search(f"{cells[0]} {item_text} {cells[c_pass]}"))
    has_threshold = (
        _r14_has_metric_threshold(cells[c_pass], allow_stat_exempt)
        if (is_sdd2 or is_inv)
        else _r14_nguong(cells[c_pass], allow_stat_exempt)
    )
    if not has_threshold:
        return None
    if c_do is None or c_du is None:
        return (f"{cells[0]} states a numeric threshold but the §6 table lacks "
                "the `Đo trước` / `Dự phòng nếu trượt` columns")  # i18n-allow
    do = cells[c_do] if c_do < len(cells) else ""
    du = cells[c_du] if c_du < len(cells) else ""
    if do in R14_RONG or du in R14_RONG or _R14_BAD_FALLBACK_RE.match(du.strip("`*_ ")):
        return (f"{cells[0]} states a numeric threshold but "
                "`Đo trước` or `Dự phòng nếu trượt` is empty")  # i18n-allow
    if not _r14_has_valid_measurement(do):
        return (f"{cells[0]}: `Đo trước` holds no number — "  # i18n-allow
                "a measurement or a sourced estimate is required")
    return None


def _r14_section6_lines(lines):
    """Yield (1-based line_no, line) inside non-fenced `## 6` sections."""
    trong_6 = False
    active_fence = None
    for i, line in enumerate(lines):
        active_fence, in_blk = _fence_step(line, active_fence)
        if in_blk:
            continue
        if re.match(r"^##\s", line):
            trong_6 = bool(re.match(r"^##\s+6(?:\.|\s|$)", line))
        elif trong_6:
            yield i + 1, line


def _r14_header_cols(line):
    header = _r14_o(line)
    c_pass = _r14_cot(header, R14_COT_PASS)
    return (
        2 if c_pass is None else c_pass,
        _r14_cot(header, R14_COT_DO),
        _r14_cot(header, R14_COT_DU_PHONG),
    )


def r14_loi(text, ten_file):
    """-> [(line_number, message)] for R14. Pure: no I/O, so tdq_state can call it at approval.

    Scans the `| Qn |` rows of the `## 6.` section. A row whose PASS condition holds a numeric
    threshold needs a measurement cell with a number in it and a non-empty fallback cell.
    Only specs whose slug sorts at or after R14_MOC (and not `Work kind: investigate`) are bound.
    """
    ten = os.path.basename(ten_file)
    if not R14_SLUG.match(ten) or ten[:15] < R14_MOC:
        return []
    lines = text.splitlines()
    if _is_investigate_doc(lines):
        return []
    allow_stat_exempt = _doc_domain(lines) in _R14_EXEMPT_STAT_DOMAINS
    is_sdd2 = _slug_at_least_sdd2(ten)
    loi = []
    cols = (2, None, None)
    for line_no, line in _r14_section6_lines(lines):
        stripped = line.strip()
        if not stripped.startswith("|"):
            if not stripped:
                cols = (2, None, None)
            continue
        nxt = lines[line_no] if line_no < len(lines) else ""
        if re.match(r"^\s*\|?\s*:?-{3,}", nxt):
            cols = _r14_header_cols(line)
            continue
        msg = _check_r14_row(line_no, _r14_o(line), cols, allow_stat_exempt, is_sdd2)
        if msg:
            loi.append((line_no, msg))
    return loi


def rule_r14(doc, out):
    """A numeric threshold in spec §6 carries a prior measurement and a fallback."""
    if os.path.basename(os.path.dirname(os.path.abspath(doc.path))) != "spec":
        return
    loi = r14_loi("\n".join(doc.lines), doc.path)  # the slug cutoff lives in r14_loi alone
    _log(f"R14 {os.path.basename(doc.path)} → {len(loi)} finding(s)")
    for so_dong, msg in loi:
        _report(out, doc, so_dong - 1, "R14", msg)


# --------------------- R16: Layer-1 readability gate on spec, plan, and reports

R16_MOC = "2026-11-21-1819"
R16_TARGET_DIRS = ("spec", "plan", "reports")
R16_MAX_CALLOUT_WORDS = 120
R16_MAX_SENTENCE_WORDS = 35
R16_MAX_BACKTICKS_PER_100 = 6
R16_MAX_BACKTICKS_PER_100_SDD2 = 3
R16_MAX_MIDDLE_DOTS = 2
R16_MAX_META_MIDDLE_DOTS = 5
_R16_SCOPE_RE = re.compile(r"(?:^|/)docs/tdq/(?:spec|plan|reports)/[^/]+$")
_R16_LAYER2_RE = re.compile(
    r"^##\s+(?:1(?:\.|\s|$)|mục\s+lục\b|table\s+of\s+contents\b|p1\b|phân\s+bổ\b|thời\s+gian\b)",  # i18n-allow
    re.IGNORECASE,
)
_R16_CALLOUT_RE = re.compile(
    r"^\s*>\s*\*\*(?:Tóm tắt dễ hiểu|Plain summary):\*\*\s*(.*)$",  # i18n-allow
    re.IGNORECASE,
)
_R16_BOLD_LABEL_RE = re.compile(r"^\*\*[^*]+:\*\*")
_R16_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_:/.-])[A-Za-z0-9_.-]+(?:[/\\][A-Za-z0-9_.-]+)+\.[A-Za-z][A-Za-z0-9]{0,7}(?![A-Za-z0-9_/.-])"
)
_R16_EXT_LREF_RE = re.compile(
    r"[\w./-]+\.(?:rs|py|ts|tsx|js|jsx|go|java|kt|sql|md|json|ya?ml|toml|sh|html|css|c|cpp|h|hpp|cs|swift|lua):\d+\b",
    re.IGNORECASE,
)
_R16_URL_RE = re.compile(r"(?:https?|file)://\S+", re.IGNORECASE)
_R16_SLASH_LREF_RE = re.compile(r"(?<![:/\w])[\w.-]+/[\w./-]+:\d+\b")
_R16_BARE_LREF_RE = re.compile(r":\d+\b")
_R16_META_DOT_RE = re.compile(
    r"^(?:\*\*)?(?:domain|persona|secondary\s+lenses|work\s+kind|lane|ng\u00e0y|date|soul)(?:\*\*)?\s*:",
    re.IGNORECASE,
)


def _r16_has_line_ref(text, is_sdd2=False):
    """Return True for file:line references; from SDD2_MOC avoid bare `:port` false positives."""
    if _R16_EXT_LREF_RE.search(text):
        return True
    if is_sdd2:
        no_urls = _R16_URL_RE.sub(" ", text)
        return bool(_R16_SLASH_LREF_RE.search(no_urls))
    for m in _R16_BARE_LREF_RE.finditer(text):
        idx = m.start()
        if idx == 0 or text[idx - 1].isspace() or text[idx - 1] in "([`'\"":
            return True
    return False


def _r16_in_scope(ten_file):
    """Return True when `ten_file` is a .md slug >= R16_MOC in spec/, plan/, or reports/."""
    norm = ten_file.replace("\\", "/")
    ten = posixpath.basename(norm)
    if not ten.endswith(".md") or not R14_SLUG.match(ten) or ten[:15] < R16_MOC:
        return False
    parent_dir = posixpath.dirname(norm)
    if not parent_dir:
        return True
    if "docs/tdq/" in norm:
        return bool(_R16_SCOPE_RE.search(norm))
    return posixpath.basename(parent_dir) in R16_TARGET_DIRS


def _r16_line_allowed(lines, idx):
    """Return True when `allow R16` sits above `idx` (or on line 0 for line-1 checks)."""
    if idx == 0:
        found = ALLOW.search(lines[0]) if lines else None
        return bool(found) and found.group(1) == "R16"
    found = ALLOW.search(lines[idx - 1])
    return bool(found) and found.group(1) == "R16"


def _r16_opening_lines(lines):
    """Return [(0-based idx, line, in_fence)] before Layer-2 headings."""
    opening = []
    active_fence = None
    for idx, line in enumerate(lines):
        active_fence, in_blk = _fence_step(line, active_fence)
        if in_blk:
            opening.append((idx, line, True))
            continue
        if _R16_LAYER2_RE.match(line):
            break
        opening.append((idx, line, False))
    return opening


def _r16_collect_continuation(opening, start_pos):
    """Collect continuation blockquote lines immediately following the callout header."""
    parts = []
    for _, nxt_line, nxt_fenced in opening[start_pos:]:
        if nxt_fenced or not nxt_line.lstrip().startswith(">"):
            break
        inner = nxt_line.lstrip()[1:].strip()
        if _R16_BOLD_LABEL_RE.match(inner):
            break
        if inner:
            parts.append(inner)
    return parts


def _r16_extract_callout(opening):
    """Return (start_idx, body_text) for `> **Tóm tắt dễ hiểu:**` in opening, else None."""  # i18n-allow
    for pos, (idx, line, in_fence) in enumerate(opening):
        if in_fence:
            continue
        match = _R16_CALLOUT_RE.match(line)
        if match:
            parts = [match.group(1).strip()] + _r16_collect_continuation(opening, pos + 1)
            return idx, " ".join(p for p in parts if p)
    return None


def _r16_check_callout(lines, start_idx, body, loi, is_sdd2=False):
    """Validate summary callout length, sentence cap, backtick density, and raw tech refs."""
    if _r16_line_allowed(lines, start_idx):
        return
    line_no = start_idx + 1
    clean_body = HTML_COMMENT.sub(" ", body).strip()
    plain_body = clean_body.replace("`", "")
    word_count = _vi_word_count(plain_body)
    if word_count == 0:
        loi.append((line_no, "summary callout `> **Tóm tắt dễ hiểu:**` is empty"))  # i18n-allow
        return
    if word_count > R16_MAX_CALLOUT_WORDS:
        loi.append((line_no, f"summary callout has {word_count} words (> {R16_MAX_CALLOUT_WORDS}) — keep Layer 1 concise"))
    for sentence in _vi_split_sentences(plain_body, split_semi_dot=True):
        s_count = _vi_word_count(sentence)
        if s_count > R16_MAX_SENTENCE_WORDS:
            loi.append((line_no, f"summary callout sentence has {s_count} words (> {R16_MAX_SENTENCE_WORDS}) — split it"))
    max_bt = R16_MAX_BACKTICKS_PER_100_SDD2 if is_sdd2 else R16_MAX_BACKTICKS_PER_100
    bt_pairs = _count_non_exempt_backticks(clean_body)
    if bt_pairs * 100 > max_bt * word_count:
        rate = bt_pairs * 100.0 / word_count
        loi.append((
            line_no,
            (
                f"summary callout backtick density {bt_pairs}/{word_count}w "
                f"({rate:.1f}/100w > {max_bt}/100w)"
            ),
        ))
    if _R16_PATH_RE.search(clean_body):
        loi.append((line_no, "summary callout contains raw file path — move paths to Layer 2"))
    if _r16_has_line_ref(clean_body, is_sdd2=is_sdd2):
        loi.append((line_no, "summary callout contains raw `:line` reference — move references to Layer 2"))


def _r16_check_middle_dots(lines, opening, loi):
    """Flag opening lines exceeding middle-dot caps (<= 5 on header metadata, <= 2 otherwise)."""
    for idx, line, in_fence in opening:
        if in_fence:
            continue
        stripped = line.strip()
        if not stripped or stripped.startswith(("|", ">", "<!--")):
            continue
        max_dots = R16_MAX_META_MIDDLE_DOTS if _R16_META_DOT_RE.match(stripped) else R16_MAX_MIDDLE_DOTS
        dots = line.count("\u00b7")
        if dots > max_dots and not _r16_line_allowed(lines, idx):
            loi.append((
                idx + 1,
                f"Layer-1 opening line packs {dots} middle-dots (`\u00b7`) \u2014 keep <= {max_dots}",
            ))


def r16_loi(text, ten_file):
    """-> [(line_number, message)] for R16 Layer-1 readability on spec, plan, and reports."""
    if not _r16_in_scope(ten_file):
        return []
    lines = text.splitlines()
    opening = _r16_opening_lines(lines)
    loi = []
    callout = _r16_extract_callout(opening)
    if callout is None:
        if not _r16_line_allowed(lines, 0):
            loi.append((1, "missing Layer-1 summary callout `> **Tóm tắt dễ hiểu:**`"))  # i18n-allow
    else:
        _r16_check_callout(lines, callout[0], callout[1], loi, is_sdd2=_slug_at_least_sdd2(ten_file))
    _r16_check_middle_dots(lines, opening, loi)
    return loi


def rule_r16(doc, out):
    """Enforce Layer-1 readability on spec/, plan/, and reports/ from R16_MOC onward."""
    abs_norm = os.path.abspath(doc.path).replace("\\", "/")
    if not _R16_SCOPE_RE.search(abs_norm):
        return
    loi = r16_loi("\n".join(doc.lines), doc.path)
    _log(f"R16 {os.path.basename(doc.path)} → {len(loi)} finding(s)")
    for so_dong, msg in loi:
        _report(out, doc, so_dong - 1, "R16", msg)


# --------------------- R18: Zone-1 content quality gate on spec, plan, and reports

R18_MOC = "2026-11-30-1607"
R18_MAX_ITEM_WORDS = 60
R18_MAX_BACKTICKS_PER_100 = 3
R18_MIN_WORDS_FOR_DENSITY = 20
R18_VAGUE_PHRASES = (
    "còn vài lỗi",  # i18n-allow
    "được cải thiện tốt hơn",  # i18n-allow
    "nhiều vấn đề liên quan",  # i18n-allow
    "đã xử lý xong các lỗi",  # i18n-allow
    "cải thiện hiệu năng chung",  # i18n-allow
    "fixed some issues",
    "improved various things",
    "several related issues",
)
_R18_SCOPE_RE = re.compile(r"(?:^|/)docs/tdq/(spec|plan|reports)/[^/]+$")
_R18_ALLOW_RE = re.compile(r"<!--\s*(?:doc-lint:\s*)?allow\s+(R\d+)(?![0-9])[^>]*-->")
_R18_CALLOUT_RE = re.compile(
    r"^\s*>\s*\*\*(?:Tóm tắt dễ hiểu|Plain summary):\*\*\s*(.*)$",  # i18n-allow
    re.IGNORECASE,
)
_R18_REPORT_L2_RE = re.compile(
    r"^(?:#{2,3}\s+(?:[34]\.(?:\s|$)|(?:\d+\.\s+)?"
    r"(?:\u0111\u00e3\s+test\s+g\u00ec|what\s+was\s+tested|"
    r"chi\s+ti\u1ebft(?:\s+k\u1ef9\s+thu\u1eadt)?|technical\s+details|th\u1eddi\s+gian|timing|"
    r"ph\u01b0\u01a1ng\s+ph\u00e1p\s+ki\u1ec3m\s+ch\u1ee9ng|verification\s+method|"
    r"k\u1ebft\s+qu\u1ea3(?:\s+ki\u1ec3m\s+ch\u1ee9ng)?|verification\s+result|"
    r"ph\u00e1t\s+hi\u1ec7n\s+chi\s+ti\u1ebft|detailed\s+findings|ph\u1ee5\s+l\u1ee5c|appendix)\b)"
    r"|\*\*(?:\u0111\u00e3\s+test\s+g\u00ec|what\s+was\s+tested|"
    r"ph\u01b0\u01a1ng\s+ph\u00e1p\s+ki\u1ec3m\s+ch\u1ee9ng|verification\s+method|"
    r"k\u1ebft\s+qu\u1ea3\s+ki\u1ec3m\s+ch\u1ee9ng|verification\s+result|"
    r"ph\u00e1t\s+hi\u1ec7n\s+chi\s+ti\u1ebft|detailed\s+findings)\b)",
    re.IGNORECASE,
)
_R18_SPEC_ZONE1_H2_RE = re.compile(
    r"^##\s+(?:1(?:\.|\s|$)|2c(?:\.|\s|$)|3d(?:\.|\s|$))",
    re.IGNORECASE,
)
_R18_SPEC_SDD2_ZONE1_H2_RE = re.compile(
    r"^##\s+(?:2c(?:\.|\s|$)|3d(?:\.|\s|$))",
    re.IGNORECASE,
)
_R18_PLAN_ZONE1_H2_RE = re.compile(
    r"^##\s+(?:thi\u1ebft\s+k\u1ebf\s+tr\u01b0\u1edbc\s+vs\s+sau|tr\u01b0\u1edbc\s+vs\s+sau|before\s+(?:vs\.?|&)\s+after)\b",
    re.IGNORECASE,
)
_R18_META_LINE_RE = re.compile(
    r"^(?:[-*]\s+)?(?:\*\*)?"
    r"(?:ng\u00e0y|date|soul|lane|work\s+kind|domain|persona|secondary\s+lenses|dataset|confidence|"
    r"mode\s+th\u1ef1c\s+thi|execution\s+mode|"
    r"tr\u1ea1ng\s+th\u00e1i(?:\s+plan|\s+spec)?|status|req|request|m\u00e3\s+y\u00eau\s+c\u1ea7u|"
    r"nh\u00e1nh|branch|g\u00f3i\s+c\u00e0i\s+\u0111\u1eb7t(?:\s+c\u1ee5c\s+b\u1ed9)?|t\u1ec7p\s+li\u00ean\s+quan|related\s+files|"
    r"\u0111\u1ea7u\s+ra|outputs?|t\u1ea1o\s+t\u00e1c|artifacts?|gi\u1edbi\s+h\u1ea1n|limitations?|limits?|"
    r"l\u1ec7ch\s+spec(?:\s+ch\u1edd\s+duy\u1ec7t)?|spec\s+deviations?|git|archify\s+html)"  # i18n-allow
    r"(?:\*\*)?\s*:",
    re.IGNORECASE,
)
_R18_STAT_CALL_NAMES = frozenset({
    "p_value", "p_adj", "sharpe_ratio", "sortino_ratio",
    "max_drawdown", "cagr", "var_95", "ci_95",
})
_R18_MD_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_R18_LIST_PREFIX_RE = re.compile(r"^(?:[-*]|\d+\.)\s+")
_R18_RAW_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_:/.-])(?:"
    r"(?:[A-Za-z0-9_.-]+[/\\])+[A-Za-z0-9_.-]*[A-Za-z0-9_-]\.[A-Za-z][A-Za-z0-9]{0,7}"
    r"|[a-z_][a-z0-9_-]*(?:/[a-z0-9_.-]+)+/"
    r")(?![A-Za-z0-9_/-]|\.[A-Za-z0-9])"
)
_R18_FUNC_CALL_RE = re.compile(r"(?<![A-Za-z0-9_])_?[a-z][a-z0-9]*(?:_[a-z0-9]+)+\([^)\n]*\)")
_R18_CLI_FLAG_RE = re.compile(r"(?<![A-Za-z0-9_-])--[a-z][a-z0-9-]+(?![A-Za-z0-9_-])")
_R18_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?…])\s+")
_R18_CONCRETE_METRIC_RE = re.compile(
    r"(?<![A-Za-z_.])\d+(?:[.,]\d+)?\s*(?:[a-z]+\s+)?"
    r"(?:MB|GB|KB|B|(?i:ms|s|sec|giây|phút|min|hours?|giờ|%|bytes?|tok(?:ens?)?|"  # i18n-allow
    r"lines?|dòng|ký\s+tự|chars?|lỗi|bugs?|errors?|tests?|files?|tệp|"  # i18n-allow
    r"pha|bằng\s+chứng|cổng|mục|lượt|bài|vòng|nhánh|luồng|nguồn|tầng|hạng\s+mục|"  # i18n-allow
    r"tasks?|rows?|hàng|cases?|ca|lần|rps|qps|fps|mbps))(?!\w)"  # i18n-allow
)
_R18_CONCRETE_CHANGE_RE = re.compile(
    r"(?:(?<![A-Za-z_.])\d+(?:[.,]\d+)?\s*(?:/|->|→|\bto\b|\bđến\b|\bxuống\b|\blên\b)\s*\d+"  # i18n-allow
    r"|(?:<=|>=|≤|≥)\s*\d+)",
    re.IGNORECASE,
)
_R18_VAGUE_RES = tuple(
    (phrase, re.compile(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", re.IGNORECASE))
    for phrase in R18_VAGUE_PHRASES
)


def _r18_infer_bare_kind(lines):
    """Infer spec/plan/reports when `r18_loi` receives a bare slug filename."""
    for line in lines[:10]:
        s = line.lstrip()
        if s.startswith("# "):
            head = s[2:].strip().upper()
            if head.startswith("SPEC"):
                return "spec"
            if head.startswith(("PLAN", "QUICK")):
                return "plan"
            break
    return "reports"


def _r18_doc_kind(ten_file, lines):
    """Return 'spec'|'plan'|'reports' when `ten_file` is in R18 scope (>= R18_MOC), else None."""
    norm = ten_file.replace("\\", "/")
    ten = posixpath.basename(norm)
    if not ten.endswith(".md") or not R14_SLUG.match(ten) or ten[:15] < R18_MOC:
        return None
    parent_dir = posixpath.dirname(norm)
    if not parent_dir:
        return _r18_infer_bare_kind(lines)
    if "docs/tdq/" in norm:
        match = _R18_SCOPE_RE.search(norm)
        return match.group(1) if match else None
    folder = posixpath.basename(parent_dir)
    return folder if folder in R16_TARGET_DIRS else None


def _r18_has_allow(line):
    """Return True when `line` contains an R18 allow comment."""
    found = ALLOW.search(line)
    if found and found.group(1) == "R18":
        return True
    return any(m.group(1) == "R18" for m in _R18_ALLOW_RE.finditer(line))


def _r18_line_allowed(lines, idx):
    """Return True when `allow R18` sits on line 0 or immediately above `idx`."""
    if not lines:
        return False
    if _r18_has_allow(lines[0]):
        return True
    return idx > 0 and _r18_has_allow(lines[idx - 1])


def _r18_fenced_and_clean(lines):
    """Return (fenced_flags, comment_masked_lines) preserving exact 0-based line indices."""
    fenced_flags = []
    clean_lines = []
    active_fence = None
    in_comment = False
    for line in lines:
        active_fence, in_blk = _fence_step(line, active_fence)
        fenced_flags.append(in_blk)
        if in_blk:
            clean_lines.append("")
            continue
        text = line
        if in_comment:
            end = text.find("-->")
            if end == -1:
                clean_lines.append("")
                continue
            text, in_comment = text[end + 3:], False
        text = HTML_COMMENT.sub(" ", text)
        start = text.find("<!--")
        if start != -1:
            text, in_comment = text[:start], True
        clean_lines.append(text)
    return fenced_flags, clean_lines


def _r18_report_indices(clean_lines, fenced):
    """Return (callout_stop_idx, zone1_indices) after H1 and before Layer-2 markers."""
    start = 0
    for idx, line in enumerate(clean_lines):
        if not fenced[idx] and line.startswith("# "):
            start = idx + 1
            break
    indices = []
    stop = len(clean_lines)
    for idx in range(start, len(clean_lines)):
        if fenced[idx]:
            continue
        if _R18_REPORT_L2_RE.match(clean_lines[idx].strip()):
            stop = idx
            break
        indices.append(idx)
    return stop, indices


def _r18_section_indices(clean_lines, fenced, h2_re):
    """Return (first_h2_idx, zone1_indices) inside H2 sections matching `h2_re`."""
    callout_stop = len(clean_lines)
    in_zone = False
    indices = []
    for idx, line in enumerate(clean_lines):
        if fenced[idx]:
            continue
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2:
            if callout_stop == len(clean_lines):
                callout_stop = idx
            in_zone = bool(h2_re.match(line))
            continue
        if in_zone and not m:
            indices.append(idx)
    return callout_stop, indices


def _r18_zone1_indices(clean_lines, fenced, kind, allow_s1_zone2=False):
    """Return (callout_stop_idx, zone1_candidate_indices) for report, spec, or plan."""
    if kind == "reports":
        return _r18_report_indices(clean_lines, fenced)
    if kind == "spec":
        h2_re = _R18_SPEC_SDD2_ZONE1_H2_RE if allow_s1_zone2 else _R18_SPEC_ZONE1_H2_RE
    else:
        h2_re = _R18_PLAN_ZONE1_H2_RE
    return _r18_section_indices(clean_lines, fenced, h2_re)


def _r18_extract_callout(clean_lines, fenced, stop_idx):
    """Return (start_idx, body_text, line_indices) for the summary callout, else None."""
    for idx in range(stop_idx):
        if fenced[idx]:
            continue
        match = _R18_CALLOUT_RE.match(clean_lines[idx])
        if not match:
            continue
        parts = [match.group(1).strip()]
        used = {idx}
        for nxt in range(idx + 1, stop_idx):
            if fenced[nxt] or not clean_lines[nxt].lstrip().startswith(">"):
                break
            inner = clean_lines[nxt].lstrip()[1:].strip()
            if _R16_BOLD_LABEL_RE.match(inner):
                break
            used.add(nxt)
            if inner:
                parts.append(inner)
        return idx, " ".join(p for p in parts if p), used
    return None


def _r18_sanitize_line(line):
    """Return prose text with Markdown link targets stripped, or None for skipped lines."""
    stripped = line.strip()
    if not stripped or stripped.startswith(("|", ">")) or HEADING.match(stripped):
        return None
    if re.fullmatch(r"[-*_]{3,}", stripped):
        return None
    if _R15_TASK_RE.match(stripped) or _R18_META_LINE_RE.match(stripped):
        return None
    sanitized = _R18_MD_LINK_RE.sub(r"\1", stripped)
    prose = _R18_LIST_PREFIX_RE.sub("", sanitized).strip()
    return prose or None


def _r18_has_concrete_metric(sentence):
    """Return True when sentence cites a concrete measured metric or transition, not bare digits."""
    return bool(_R18_CONCRETE_METRIC_RE.search(sentence) or _R18_CONCRETE_CHANGE_RE.search(sentence))


def _r18_check_callout_vague(lines, callout, loi):
    """Check (d): flag hollow boilerplate phrases in summary callout unless concrete or waived."""
    if callout is None:
        return
    start_idx, raw_body, _ = callout
    if _r18_line_allowed(lines, start_idx):
        return
    sanitized = _R18_MD_LINK_RE.sub(r"\1", raw_body)
    plain = sanitized.replace("`", "")
    seen = set()
    for sentence in _vi_split_sentences(plain, split_semi_dot=False):
        if _r18_has_concrete_metric(sentence):
            continue
        for phrase, rx in _R18_VAGUE_RES:
            if phrase not in seen and rx.search(sentence):
                seen.add(phrase)
                loi.append((
                    start_idx + 1,
                    (
                        f"summary callout uses vague boilerplate phrase \"{phrase}\" "
                        "— state concrete changes or measured numbers"
                    ),
                ))


def _r18_find_raw_func(text, allow_stat_calls):
    """Return first non-exempt snake_case() function call string in `text`, else None."""
    bt_spans = [(m.start(), m.end()) for m in INLINE_CODE.finditer(text)] if allow_stat_calls else ()
    for m in _R18_FUNC_CALL_RE.finditer(text):
        if allow_stat_calls:
            fname = m.group(0).split("(", 1)[0]
            in_bt = any(bs <= m.start() and m.end() <= be for bs, be in bt_spans)
            if fname in _R18_STAT_CALL_NAMES and not in_bt:
                continue
        return m.group(0)
    return None


def _r18_check_raw_tech(text, line_no, loi, allow_stat_calls=False):
    """Check (c): flag raw multi-segment paths, snake_case() calls, and --cli-flags."""
    m_path = _R18_RAW_PATH_RE.search(text)
    if m_path:
        loi.append((
            line_no,
            f"Zone-1 prose contains raw file path `{m_path.group(0)}` — move paths to Zone 2",
        ))
    raw_func = _r18_find_raw_func(text, allow_stat_calls)
    if raw_func:
        loi.append((
            line_no,
            f"Zone-1 prose contains raw function call `{raw_func}` — describe behavior in plain prose",
        ))
    m_flag = _R18_CLI_FLAG_RE.search(text)
    if m_flag:
        loi.append((
            line_no,
            f"Zone-1 prose contains raw CLI flag `{m_flag.group(0)}` — move CLI flags to Zone 2",
        ))


def _r18_check_density(lines, first_idx, total_words, total_bt, loi):
    """Check (b): flag Zone-1 backtick density exceeding R18_MAX_BACKTICKS_PER_100."""
    if first_idx is None or total_words < R18_MIN_WORDS_FOR_DENSITY:
        return
    if total_bt * 100 <= R18_MAX_BACKTICKS_PER_100 * total_words:
        return
    if _r18_line_allowed(lines, first_idx):
        return
    rate = total_bt * 100.0 / total_words
    loi.append((
        first_idx + 1,
        (
            f"Zone-1 backtick density {total_bt}/{total_words}w "
            f"({rate:.1f}/100w > {R18_MAX_BACKTICKS_PER_100}/100w) — reduce inline code in Zone 1"
        ),
    ))


_R18_BULLET_START_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")


def _r18_group_zone1_items(lines, clean_lines, callout_used, indices):
    """Group consecutive wrapped Zone-1 lines into logical bullet or paragraph items."""
    groups = []
    cur_start = None
    cur_parts = []
    prev_idx = None
    for idx in indices:
        if idx in callout_used or _r18_line_allowed(lines, idx):
            if cur_parts:
                groups.append((cur_start, " ".join(cur_parts)))
                cur_start, cur_parts = None, []
            prev_idx = None
            continue
        prose = _r18_sanitize_line(clean_lines[idx])
        if prose is None:
            if cur_parts:
                groups.append((cur_start, " ".join(cur_parts)))
                cur_start, cur_parts = None, []
            prev_idx = None
            continue
        is_new_bullet = bool(_R18_BULLET_START_RE.match(clean_lines[idx]))
        if cur_parts and prev_idx is not None and idx == prev_idx + 1 and not is_new_bullet:
            cur_parts.append(prose)
        else:
            if cur_parts:
                groups.append((cur_start, " ".join(cur_parts)))
            cur_start = idx
            cur_parts = [prose]
        prev_idx = idx
    if cur_parts:
        groups.append((cur_start, " ".join(cur_parts)))
    return groups


def _r18_check_zone1_items(lines, clean_lines, callout, indices, loi):
    """Run Checks (a) wall-of-text, (b) backtick density, and (c) raw identifiers on Zone 1."""
    total_words = total_bt = 0
    first_idx = None
    callout_used = callout[2] if callout else set()
    allow_stat = _is_investigate_doc(lines) or (_doc_domain(lines) in _NON_CODE_STAT_DOMAINS)

    if callout is not None and not _r18_line_allowed(lines, callout[0]):
        first_idx = callout[0]
        c_sanitized = _R18_MD_LINK_RE.sub(r"\1", callout[1]).strip()
        total_words += _vi_word_count(c_sanitized.replace("`", ""))
        total_bt += _count_non_exempt_backticks(c_sanitized)
        _r18_check_raw_tech(c_sanitized, callout[0] + 1, loi, allow_stat)

    for start_idx, block in _r18_group_zone1_items(lines, clean_lines, callout_used, indices):
        if first_idx is None:
            first_idx = start_idx
        words = _vi_word_count(block.replace("`", ""))
        total_words += words
        total_bt += _count_non_exempt_backticks(block)
        if words > R18_MAX_ITEM_WORDS:
            loi.append((
                start_idx + 1,
                f"Zone-1 item has {words} words (> {R18_MAX_ITEM_WORDS}) — split wall-of-text into shorter points",
            ))
        _r18_check_raw_tech(block, start_idx + 1, loi, allow_stat)

    _r18_check_density(lines, first_idx, total_words, total_bt, loi)


COMMON_TECH_NOUNS = frozenset({
    "chrome", "chromium", "firefox", "safari", "git", "github", "gitlab", "rust", "cargo",
    "python", "pytest", "node", "nodejs", "npm", "bun", "typescript", "javascript", "go",
    "java", "kotlin", "swift", "sql", "sqlite", "postgres", "postgresql", "redis", "docker",
    "kubernetes", "linux", "macos", "windows", "ubuntu", "debian", "ssh", "tls", "ssl",
    "http", "https", "html", "css", "json", "jsonl", "yaml", "toml", "xml", "csv", "svg",
    "pdf", "png", "api", "rest", "graphql", "grpc", "mcp", "lsp", "cli", "gui", "sdk",
    "ide", "ui", "ux", "ci", "cd", "url", "uri", "dns", "lan", "wan", "vpn", "hook",
    "hooks", "keychain", "mock keychain", "tailscale", "archify", "mermaid", "markdown",
    "playwright", "devtools", "tavily", "graphify", "caveman", "rtk", "utf-8", "lf", "crlf",
    "sha256", "sha-256", "oauth", "passkey", "jwt", "cors", "wcag", "ears", "tdd", "bluf",
})

CALQUE_WARNINGS = (
    ("cặp cờ kho khóa giả lập", "tùy chọn bỏ qua hỏi mật khẩu (mock keychain)"),  # i18n-allow
    ("kho khóa giả lập", "tùy chọn mock keychain"),  # i18n-allow
    ("bộ cô lập tiến trình", "môi trường chạy thử cô lập"),  # i18n-allow
    ("kênh truyền lệnh ngầm", "kênh kết nối chạy ngầm"),  # i18n-allow
    ("bản chạy gốc nhanh", "bản chạy Rust nhanh"),  # i18n-allow
    ("móc kiểm tra", "hook kiểm tra tự động"),  # i18n-allow
    ("lớp bọc tạm có quyền thực thi", "tệp chạy trung gian tạm"),  # i18n-allow
    ("chuỗi khóa mặc định", "kho mật khẩu mặc định (keychain)"),  # i18n-allow
)


def _is_common_tech_noun(token):
    """Return True when token is a safe, plain common tech noun exempt from density penalty."""
    t = token.strip().strip("`").strip()
    if not t or t.startswith("-"):
        return False
    if any(ch in t for ch in ("/", "\\", "(", ")", ":", "=")) or "--" in t:
        return False
    return t.lower() in COMMON_TECH_NOUNS


def _count_non_exempt_backticks(text):
    """Count inline backtick spans excluding allowlisted common tech nouns."""
    return sum(1 for m in INLINE_CODE.finditer(text) if not _is_common_tech_noun(m.group(0)))


def r18_calque_warnings(text, ten_file):
    """Return non-blocking [WARN] strings for literal calque phrases in Zone 1."""
    lines = text.splitlines()
    kind = _r18_doc_kind(ten_file, lines)
    if kind is None:
        return []
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    callout_stop, indices = _r18_zone1_indices(clean_lines, fenced, kind, allow_s1_zone2=False)
    callout = _r18_extract_callout(clean_lines, fenced, callout_stop)
    if kind == "spec" and _slug_at_least_sdd2(ten_file):
        if callout is not None and bool(callout[1].replace("`", "").strip()):
            _, indices = _r18_zone1_indices(clean_lines, fenced, kind, allow_s1_zone2=True)
    scan_idxs = sorted(set(callout[2] if callout else ()) | set(indices))
    out = []
    for idx in scan_idxs:
        if (idx < len(fenced) and fenced[idx]) or _r18_line_allowed(lines, idx):
            continue
        low = clean_lines[idx].lower() if idx < len(clean_lines) else ""
        for phrase, suggestion in CALQUE_WARNINGS:
            if phrase in low:
                out.append(
                    f'{ten_file}:{idx + 1}: [WARN] Zone-1 literal calque "{phrase}" '
                    f'— prefer natural phrasing: {suggestion}'
                )
    return out


def r18_loi(text, ten_file):
    """-> [(line_number, message)] for R18 Zone-1 content quality on spec, plan, and reports."""
    lines = text.splitlines()
    kind = _r18_doc_kind(ten_file, lines)
    if kind is None:
        return []
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    callout_stop, indices = _r18_zone1_indices(clean_lines, fenced, kind, allow_s1_zone2=False)
    callout = _r18_extract_callout(clean_lines, fenced, callout_stop)
    if kind == "spec" and _slug_at_least_sdd2(ten_file):
        has_clean_callout = callout is not None and bool(callout[1].replace("`", "").strip())
        if has_clean_callout:
            _, indices = _r18_zone1_indices(clean_lines, fenced, kind, allow_s1_zone2=True)
    loi = []
    _r18_check_callout_vague(lines, callout, loi)
    _r18_check_zone1_items(lines, clean_lines, callout, indices, loi)
    return loi


def rule_r18(doc, out):
    """Enforce Zone-1 content quality on spec/, plan/, and reports/ from R18_MOC onward."""
    abs_norm = os.path.abspath(doc.path).replace("\\", "/")
    if not _R16_SCOPE_RE.search(abs_norm):
        return
    loi = r18_loi("\n".join(doc.lines), doc.path)
    _log(f"R18 {os.path.basename(doc.path)} → {len(loi)} finding(s)")
    for so_dong, msg in loi:
        _report(out, doc, so_dong - 1, "R18", msg)


# --------------------- R19: Spec §1b roadmap & empty §7 open-questions gate

R19_MOC = "2026-12-01-1546"
_R19_SCOPE_RE = re.compile(r"(?:^|/)docs/tdq/spec/[^/]+$")
_R19_ALLOW_RE = re.compile(
    r"<!--\s*(?:(?:doc-lint:\s*)?allow\s+R19(?![0-9])|spec-skip-r19(?:(?=-->)|(?![A-Za-z0-9_-])))[^>]*-->"
)
_R19_SKIP_RE = re.compile(r"<!--\s*spec-skip-r19(?:(?=-->)|(?![A-Za-z0-9_-]))[^>]*-->")
_R19_H2_1B_RE = re.compile(r"^##\s+1b(?:\.|\s|$)", re.IGNORECASE)
_R19_H2_7_RE = re.compile(r"^##\s+7(?:\.|\s|$)")
_R19_RESEARCH_RE = re.compile(r"^research(?:\s+web)?$", re.IGNORECASE)
_R19_INTERVIEW_RE = re.compile(r"^interview$", re.IGNORECASE)
_R19_UX_AUDIT_RE = re.compile(r"^pre[-\s]?spec[-\s]?ux[-\s]?audit$", re.IGNORECASE)
_R19_GROUNDING_RE = re.compile(
    r"^(?:dataset\s+audit|source\s+triangulation|threat\s+(?:scope|model)|baseline\s+run)$",
    re.IGNORECASE,
)
_R19_VALID_STATUSES = frozenset({"c\u00f3", "b\u1ecf", "yes", "skip"})
_R19_BACKTICK_RE = re.compile(r"``(?:[^`]|`[^`])*``|`[^`]*`")
_R19_PLACEHOLDER_REASONS = frozenset({
    "", "-", "\u2014", "\u2013", "...", "\u2026", "tbd", "todo", "n/a", "none",
})
_R19_ANGLE_PLACEHOLDER_RE = re.compile(r"^<[^>]+>$")
_R19_EMPTY_7_MARKERS = frozenset({
    "", "-", "\u2014", "\u2013",
    "kh\u00f4ng", "kh\u00f4ng c\u00f3",
    "kh\u00f4ng c\u00f3 c\u00e2u h\u1ecfi c\u00f2n m\u1edf",
    "kh\u00f4ng c\u00f2n c\u00e2u h\u1ecfi m\u1edf",
    "r\u1ed7ng", "none", "n/a", "empty", "no open questions",
})


def _r19_bare_is_spec(lines):
    """Return True when the first Markdown H1 in `lines[:10]` starts with `# SPEC`."""
    for line in lines[:10]:
        s = line.lstrip()
        if s.startswith("# "):
            return s[2:].strip().upper().startswith("SPEC")
    return False


def _r19_in_scope(ten_file, lines):
    """Return True when `ten_file` is a spec >= R19_MOC (under docs/tdq/spec/, spec/, or bare `# SPEC`)."""
    norm = ten_file.replace("\\", "/")
    ten = posixpath.basename(norm)
    if not ten.endswith(".md") or not R14_SLUG.match(ten) or ten[:15] < R19_MOC:
        return False
    parent_dir = posixpath.dirname(norm)
    if not parent_dir:
        return _r19_bare_is_spec(lines)
    if "docs/tdq/" in norm:
        return bool(_R19_SCOPE_RE.search(norm))
    return posixpath.basename(parent_dir) == "spec"


def _r19_has_file_waiver(lines, fenced):
    """Return True when a non-fenced file-level R19 escape hatch is active."""
    before_h2 = True
    for idx, line in enumerate(lines):
        if fenced[idx]:
            continue
        clean = _R19_BACKTICK_RE.sub(" ", line)
        if _R19_SKIP_RE.search(clean):
            return True
        m = HEADING.match(line)
        if m and len(m.group(1)) == 2:
            before_h2 = False
        if before_h2 and _R19_ALLOW_RE.search(clean):
            nxt = lines[idx + 1].strip() if idx + 1 < len(lines) else ""
            if idx == 0 or not (_R19_H2_1B_RE.match(nxt) or _R19_H2_7_RE.match(nxt)):
                return True
    return False


def _r19_line_allowed(lines, fenced, idx):
    """Return True when line `idx - 1` (non-fenced) carries an R19 allow comment."""
    if idx == 0 or fenced[idx - 1]:
        return False
    return bool(_R19_ALLOW_RE.search(_R19_BACKTICK_RE.sub(" ", lines[idx - 1])))


def _r19_find_h2_section(clean_lines, fenced, h2_re):
    """Return (heading_idx, end_idx) for the first level-2 heading matching `h2_re`, else None."""
    start = None
    for idx, line in enumerate(clean_lines):
        if fenced[idx]:
            continue
        m = HEADING.match(line)
        if not m:
            continue
        level = len(m.group(1))
        if start is None:
            if level == 2 and h2_re.match(line.strip()):
                start = idx
        elif level <= 2:
            return start, idx
    return (start, len(clean_lines)) if start is not None else None


def _r19_validate_1b_row(label, row_idx, cells, lines, fenced, loi):
    """Validate status (`C\u00d3`/`B\u1ece`) and non-placeholder reason for one \u00a71b row."""
    if _r19_line_allowed(lines, fenced, row_idx):
        return
    status = cells[1].replace("*", "").strip("` ").strip() if len(cells) >= 2 else ""
    if status.lower() not in _R19_VALID_STATUSES:
        loi.append((
            row_idx + 1,
            f"\u00a71b row `{label}` has status {status!r} \u2014 expected C\u00d3/B\u1ece or YES/SKIP",
        ))
    reason = cells[2].strip() if len(cells) >= 3 else ""
    clean = reason.strip("`* ").strip()
    if clean.lower() in _R19_PLACEHOLDER_REASONS or _R19_ANGLE_PLACEHOLDER_RE.match(clean):
        loi.append((
            row_idx + 1,
            f"\u00a71b row `{label}` is missing a concrete reason in column 3",
        ))


def _r19_allows_domain_grounding(lines):
    """Return True when §1b accepts domain grounding rows alongside/in place of Interview."""
    if _is_investigate_doc(lines):
        return True
    dom = _doc_domain(lines)
    return dom is not None and dom not in _PRODUCT_UI_R19_DOMAINS


_R19_PAREN_EMPTY_PREFIX_RE = re.compile(
    r"^(?:r\u1ed7ng|rong|tr\u1ed1ng|trong|kh\u00f4ng\s+c\u00f3|khong\s+co|kh\u00f4ng\s+c\u00f2n|khong\s+con|"
    r"none|empty|n/a|\u0111\u00e3\s+ch\u1ed1t|da\s+chot|settled|finalized|no\s+open|no\s+remaining)"
    r"(?:$|[\s\u2014\u2013\-:,.])",
    re.IGNORECASE,
)
_R19_UX_L3_RE = re.compile(
    r"(?:\bL3\b|\bmuc_qc\s*[=:]\s*ultra\b|\bmulti-?surface\b)",
    re.IGNORECASE,
)


def _r19_requires_ux_audit(lines, file_path):
    """Return True for build software Specs >= SDD2_MOC with A2/A4 or L3/multi-surface A1/A3."""
    if not file_path or not _slug_at_least_sdd2(file_path) or _is_investigate_doc(lines):
        return False
    dom = _doc_domain(lines)
    if dom is not None and dom not in _SOFTWARE_R20_DOMAINS:
        return False
    summary = _parse_spec_1c_slices(lines)
    if not summary:
        return False
    arch = summary["archetype"]
    if arch in ("A2", "A4"):
        return True
    if arch not in ("A1", "A3"):
        return False
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    sec7 = _r19_find_h2_section(clean_lines, fenced, _R19_H2_7_RE)
    sigs = _r20_detect_surface_signals(clean_lines, fenced, (summary["sec_start"], summary["sec_end"]), sec7)
    is_l3 = any(_R19_UX_L3_RE.search(clean_lines[i]) for i in range(min(len(clean_lines), 45)) if not fenced[i])
    return len(sigs) >= 2 or ("UI" in sigs) or is_l3


def _r19_check_1b(lines, clean_lines, fenced, loi, file_path=""):
    """Check §1b section exists and contains valid Research/Interview or domain grounding rows."""
    sec = _r19_find_h2_section(clean_lines, fenced, _R19_H2_1B_RE)
    if sec is None:
        loi.append((1, "spec missing required `\u00a71b` (`## 1b.`) roadmap section"))
        return
    sec_start, sec_end = sec
    if _r19_line_allowed(lines, fenced, sec_start):
        return
    allow_grounding = _r19_allows_domain_grounding(lines)
    seen_research = seen_interview = seen_ux_audit = False
    grounding_count = 0
    for idx in range(sec_start + 1, sec_end):
        stripped = clean_lines[idx].strip()
        if fenced[idx] or not stripped.startswith("|"):
            continue
        cells = _r14_o(stripped)
        if not cells or set(cells[0]) <= set("-: "):
            continue
        col0 = cells[0].replace("*", "").strip("` ").strip()
        if _R19_RESEARCH_RE.match(col0):
            seen_research = True
            _r19_validate_1b_row("Research", idx, cells, lines, fenced, loi)
        elif _R19_INTERVIEW_RE.match(col0):
            seen_interview = True
            _r19_validate_1b_row("Interview", idx, cells, lines, fenced, loi)
            _r19_crosscheck_brief_interview(idx, cells, lines, file_path, loi)
        elif _R19_UX_AUDIT_RE.match(col0):
            seen_ux_audit = True
            _r19_validate_1b_row("PRE-SPEC-UX-AUDIT", idx, cells, lines, fenced, loi)
        elif allow_grounding and _R19_GROUNDING_RE.match(col0):
            grounding_count += 1
            _r19_validate_1b_row(col0, idx, cells, lines, fenced, loi)
    if not allow_grounding:
        if not seen_research:
            loi.append((sec_start + 1, "\u00a71b roadmap table missing `Research` row"))
        if not seen_interview:
            loi.append((sec_start + 1, "\u00a71b roadmap table missing `Interview` row"))
    elif grounding_count < 2:
        if not seen_research:
            loi.append((sec_start + 1, "\u00a71b roadmap table missing `Research` row"))
        if not seen_interview and grounding_count == 0:
            loi.append((sec_start + 1, "\u00a71b roadmap table missing `Interview` row"))
    if _r19_requires_ux_audit(lines, file_path) and not seen_ux_audit:
        loi.append((sec_start + 1, "\u00a71b roadmap table missing `PRE-SPEC-UX-AUDIT` row"))


def _r19_is_empty_7_line(clean_line):
    """Return True when a §7 line is blank, divider, settled `(...)`, or empty marker."""
    s = clean_line.strip()
    if not s or re.fullmatch(r"[-*_]{3,}", s):
        return True
    if s.startswith("(") and s.endswith(")") and "?" not in s:
        inner = s[1:-1].strip().strip("`*_ ").rstrip(".").strip()
        return bool(_R19_PAREN_EMPTY_PREFIX_RE.match(inner))
    marker = re.sub(r"^\s*[-*]\s+", "", s).strip("`*_ ").rstrip(".").strip().lower()
    return marker in _R19_EMPTY_7_MARKERS


def _r19_check_7(lines, clean_lines, fenced, loi):
    """Check \u00a77 section exists and contains no unresolved open questions or prose."""
    sec = _r19_find_h2_section(clean_lines, fenced, _R19_H2_7_RE)
    if sec is None:
        loi.append((1, "spec missing required `\u00a77` (`## 7.`) open-questions section"))
        return
    sec_start, sec_end = sec
    if _r19_line_allowed(lines, fenced, sec_start):
        return
    for idx in range(sec_start + 1, sec_end):
        if _r19_line_allowed(lines, fenced, idx):
            continue
        if not _r19_is_empty_7_line(clean_lines[idx]):
            loi.append((
                idx + 1,
                "\u00a77 must have no unresolved open questions \u2014 resolve in interview before approving spec",
            ))


def r19_loi(lines_or_text, ten_file):
    """-> [(line_number, message)] for R19 spec \u00a71b roadmap & empty \u00a77 open-questions gate."""
    lines = lines_or_text.splitlines() if isinstance(lines_or_text, str) else list(lines_or_text)
    if not _r19_in_scope(ten_file, lines):
        return []
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    if _r19_has_file_waiver(lines, fenced):
        return []
    loi = []
    _r19_check_1b(lines, clean_lines, fenced, loi, file_path=ten_file)
    _r19_check_7(lines, clean_lines, fenced, loi)
    return loi


def rule_r19(doc, out):
    """Enforce \u00a71b roadmap table and empty \u00a77 open questions on spec/ from R19_MOC onward."""
    abs_norm = os.path.abspath(doc.path).replace("\\", "/")
    if not _R19_SCOPE_RE.search(abs_norm):
        return
    loi = r19_loi(doc.lines, doc.path)
    _log(f"R19 {os.path.basename(doc.path)} -> {len(loi)} finding(s)")
    for so_dong, msg in loi:
        _report(out, doc, so_dong - 1, "R19", msg)


# --------------------- R20: Archetype-aware MVP completeness & §1c <-> Plan 1-1 traceability

R20_JARVIS_MOC = "2026-12-12"
_R20_H2_1C_RE = re.compile(r"^##\s+1c(?:\.|\s|$)", re.IGNORECASE)
_R20_H2_3C_RE = re.compile(r"^##\s+3c(?:\.|\s|$)", re.IGNORECASE)
_R20_ARCH_RE = re.compile(r"^(?:[-*]\s+)?(?:\*\*)?archetype(?:\*\*)?\s*:\s*(.+)$", re.IGNORECASE)
_R20_MID_RE = re.compile(r"^M\d+$")
_R20_ALLOW_RE = re.compile(
    r"<!--\s*(?:(?:doc-lint:\s*)?allow\s+R20|spec-skip-r20)\s*:\s*([^>]+?)-->",
    re.IGNORECASE,
)
_R20_ALLOW_A5_RE = re.compile(r"<!--\s*r20-allow-a5\s*:\s*([^>]+?)-->", re.IGNORECASE)
_R20_INC_STATUSES = frozenset({"b\u1eaft bu\u1ed9c", "c\u00f3", "\u0111\u00e3 \u0111\u1ee7", "included", "mvp", "yes"})
_R20_DEF_STATUSES = frozenset({"tr\u00ec ho\u00e3n", "ho\u00e3n", "deferred", "no-go", "kh\u00f4ng c\u1ea7n", "p1", "p2"})
_R20_NA_STATUSES = frozenset({"kh\u00f4ng \u00e1p d\u1ee5ng", "n/a", "not applicable"})
_R20_BANNED_NA_REASONS = _R19_PLACEHOLDER_REASONS | frozenset({
    "skip", "not needed", "kh\u00f4ng c\u1ea7n", "kh\u00f4ng d\u00f9ng", "kh\u00f4ng c\u00f3",
})
_R20_SURFACE_RES = (
    ("UI", re.compile(
        r"(?:\b(?:ui|ux|frontend|screen|modal|button|form|dashboard|toast|joystick|canvas|viewport|dialog|sidebar)\b"
        r"|\.(?:tsx|jsx|vue|svelte|html)\b|giao\s+di\u1ec7n|m\u00e0n\s+h\u00ecnh|n\u00fat\s+b\u1ea5m|bi\u1ec3u\s+m\u1eabu"
        r"|(?:^|[\s`'(])(?:src/)?(?:app|pages|components|views|ui|frontend|web)/)",
        re.IGNORECASE,
    )),
    ("API", re.compile(
        r"(?:(?:^|[\s`'(])/api/|\b(?:endpoint|rest\s+api|graphql|websocket|ws://|wss://|webhook|http\s+route|grpc)\b"
        r"|c\u1ed5ng\s+api|\u0111i\u1ec3m\s+cu\u1ed1i)",
        re.IGNORECASE,
    )),
    ("AUTH", re.compile(
        r"(?:\b(?:auth|authentication|authorization|login|signup|oauth|jwt|rbac|permission|stripe|billing|checkout|payment|subscription|invoice|audit\s+log)\b"
        r"|\u0111\u0103ng\s+nh\u1eadp|ph\u00e2n\s+quy\u1ec1n|thanh\s+to\u00e1n|g\u00f3i\s+pro|h\u00f3a\s+\u0111\u01a1n)",
        re.IGNORECASE,
    )),
    ("REALTIME", re.compile(
        r"(?:\b(?:webrtc|realtime|real-time|telemetry|heartbeat|watchdog|e-?stop|emergency\s+stop|dead-?man|streaming|mediarecorder|joystick|actuator|motor|robot)\b"
        r"|\u0111i\u1ec1u\s+khi\u1ec3n\s+robot|th\u1eddi\u0020gian\s+th\u1ef1c|m\u1ea5t\s+k\u1ebft\s+n\u1ed1i|d\u1eebng\s+kh\u1ea9n\s+c\u1ea5p)",
        re.IGNORECASE,
    )),
)
_R20_SAFETY_RES = {
    "A1": re.compile(
        r"(?:manage|list|edit|update|delete|cascade|recover|recovery|restore|empty|error|quota|playback|retention|lifecycle|crud"
        r"|qu\u1ea3n\s+l\u00fd|danh\s+s\u00e1ch|ch\u1ec9nh\s+s\u1eeda|c\u1eadp\s+nh\u1eadt|x\u00f3a|xo\u00e1|kh\u00f4i\s+ph\u1ee5c|tr\u1ea1ng\s+th\u00e1i|h\u1ea1n\s+m\u1ee9c|l\u01b0u\s+tr\u1eef)",
        re.IGNORECASE,
    ),
    "A2": re.compile(
        r"(?:watchdog|heartbeat|e-?stop|emergency\s*stop|safe[-_\s]?zero|zero[-_\s]?torque|dead[-_\s]?man|deadman|lease|disconnect|reconnect|fail[-_\s]?safe|clamp|safety|recover|recovery|wal"
        r"|an\s+to\u00e0n|v\u1ec1\s+0|d\u1eebng\s+kh\u1ea9n|m\u1ea5t\s+k\u1ebft\s+n\u1ed1i|k\u1ebft\s+n\u1ed1i\s+l\u1ea1i|nh\u1ecbp\s+tim|kh\u00f4i\s+ph\u1ee5c)",
        re.IGNORECASE,
    ),
    "A3": re.compile(
        r"(?:idempoten|retry|backoff|eval|dry[-_\s]?run|budget|timeout|cost|exit\s*code|rollback|checkpoint|dedup|leakage|conservation|guardrail"
        r"|t\u00e1i\s+l\u1eadp|th\u1eed\s+l\u1ea1i|\u0111\u00e1nh\s+gi\u00e1|ch\u1ea1y\s+th\u1eed|ng\u00e2n\s+s\u00e1ch|chi\s+ph\u00ed|m\u00e3\s+tho\u00e1t|ho\u00e0n\s+t\u00e1c)",
        re.IGNORECASE,
    ),
    "A4": re.compile(
        r"(?:webhook|idempoten|auth|rbac|permission|tenant|audit|signature|signed|hmac|state\s*machine|rollback|reconcil|ledger|lock|rate[-_\s]?limit|2fa|3ds"
        r"|x\u00e1c\s+th\u1ef1c|ph\u00e2n\s+quy\u1ec1n|ki\u1ec3m\s+to\u00e1n|nh\u1eadt\s+k\u00fd|ch\u1eef\s+k\u00fd|thanh\s+to\u00e1n|\u0111\u1ed1i\s+so\u00e1t|ch\u1ed1ng\s+tr\u00f9ng)",
        re.IGNORECASE,
    ),
}
_R20_REQ_LINE_RE = re.compile(r"^\s*[-*]\s*(?:\*\*)?req(?:\*\*)?\s*:\s*(.+)$", re.IGNORECASE)
_R20_REQ_OOS_SPLIT_RE = re.compile(
    r"\u00b7\s*(?:\*\*)?(?:ngo\u00e0i\s+ph\u1ea1m\s+vi|ngoai\s+pham\s+vi|out\s+of\s+scope|gi\u1eef\s+nguy\u00ean)\b",
    re.IGNORECASE,
)
_R20_EXPLICIT_1C_M_RE = re.compile(r"\u00a7\s*1c\s*[#:]\s*(M\d+)\b", re.IGNORECASE)
_R20_BARE_M_RE = re.compile(r"\b(M\d+)\b", re.IGNORECASE)
_R20_OTHER_SEC_PFX_RE = re.compile(r"\u00a7\s*[2-9][A-Za-z]?\s*[#:]\s*$")
_R20_SDD2_EARS_RE = re.compile(
    r"(?i)(?:\b(?:if|while)\b|\bn\u1ebfu(?:\s+l\u1ed7i)?\b|\bkhi\s+\u0111ang\b)"  # i18n-allow
)
_R20_EARS_COND_RE = re.compile(
    r"(?i)(?:\b(?:when|while|if|where)\b|\bkhi(?:\s+\u0111ang)?\b|\bn\u1ebfu(?:\s+l\u1ed7i)?\b|\bn\u01a1i\b)"  # i18n-allow
)
_R20_EARS_MODAL_RE = re.compile(r"(?i)(?:->|\u2192|\b(?:ph\u1ea3i|shall|must)\b)")  # i18n-allow
_R20_EARS_UBIQ_RE = re.compile(r"(?i)\b(?:lu\u00f4n|always)\b")  # i18n-allow
_R20_EARS_GUARD_RE = re.compile(r"(?:\d|<=|>=|<|>|\u2264|\u2265)")
_R20_SDD2_ORACLE_RE = re.compile(r"(?i)\b(?:example[-_\s]?gwt|property|metric)\b")


def _r20_1c_col_map(cells):
    """Return `(oracle_idx, ref_idx)` inferred from a §1c header row."""
    lows = [c.strip().lower() for c in cells]
    oracle_idx = next((k for k, c in enumerate(lows) if "oracle" in c), None)
    ref_idx = next(
        (k for k, c in enumerate(lows) if any(w in c for w in ("\u0111\u1ed1i chi\u1ebfu", "doi chieu", "ref", "\u00a72"))),  # i18n-allow
        None,
    )
    return oracle_idx, ref_idx


def _r20_build_slice(idx, cells, oracle_idx, ref_idx):
    """Build normalized §1c slice dict supporting 4-, 5-, and 6-column tables."""
    sid = cells[0].replace("*", "").strip("` ").strip().upper()
    title = cells[1].strip() if len(cells) >= 2 else ""
    raw_st = cells[2].replace("*", "").strip("` ").strip() if len(cells) >= 3 else ""
    reason = cells[3].strip() if len(cells) >= 4 else ""
    if oracle_idx is not None:
        oracle = cells[oracle_idx].strip() if oracle_idx < len(cells) else ""
    elif len(cells) >= 6:
        oracle = cells[4].strip()
    else:
        oracle = ""
    if ref_idx is not None:
        ref_col = cells[ref_idx].strip() if ref_idx < len(cells) else ""
    elif len(cells) >= 6:
        ref_col = cells[5].strip()
    elif oracle_idx is None and len(cells) >= 5:
        ref_col = cells[4].strip()
    else:
        ref_col = ""
    return {
        "idx": idx, "id": sid, "title": title, "raw_status": raw_st,
        "status": _r20_status_kind(raw_st), "reason": reason,
        "oracle": oracle, "ref": ref_col,
    }


def _r20_normalize_archetype(raw):
    """Map Archetype header value to canonical A1..A5, or None if invalid."""
    s = raw.replace("*", "").strip("` ").strip().lower()
    for code, aliases in (
        ("A1", ("stateful-crudl", "crudl", "crudl+")),
        ("A2", ("realtime-control", "rt-fsm", "realtime")),
        ("A3", ("pipeline-cli", "pipe-cli")),
        ("A4", ("transactional-auth", "txn-sec")),
        ("A5", ("internal-refactor", "int-maint")),
    ):
        if re.match(rf"^{code.lower()}(?:$|[\s:(-])", s) or s in aliases:
            return code
    return None


def _r20_status_kind(raw):
    """Normalize §1c status cell to 'included' | 'deferred' | 'na' | 'unknown'."""
    low = raw.replace("*", "").strip("` ").strip().lower()
    if low in _R20_INC_STATUSES:
        return "included"
    if low in _R20_DEF_STATUSES:
        return "deferred"
    if low in _R20_NA_STATUSES:
        return "na"
    return "unknown"


def _parse_spec_1c_slices(lines):
    """Parse Spec `## 1c.` Archetype and `M<k>` rows, or return None if `## 1c.` is absent."""
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    sec = _r19_find_h2_section(clean_lines, fenced, _R20_H2_1C_RE)
    if sec is None:
        return None
    sec_start, sec_end = sec
    arch = None
    oracle_idx = ref_idx = None
    slices = []
    for idx in range(sec_start + 1, sec_end):
        if fenced[idx]:
            continue
        stripped = clean_lines[idx].strip()
        if not stripped:
            continue
        m_arch = _R20_ARCH_RE.match(stripped)
        if m_arch and arch is None:
            arch = _r20_normalize_archetype(m_arch.group(1))
            continue
        if not stripped.startswith("|"):
            continue
        cells = _r14_o(stripped)
        if not cells or set(cells[0]) <= set("-: "):
            continue
        nxt = clean_lines[idx + 1] if idx + 1 < sec_end else ""
        if re.match(r"^\s*\|?\s*:?-{3,}", nxt) or cells[0].strip("`* ").lower() in ("id", "#", "m\u00e3"):
            oracle_idx, ref_idx = _r20_1c_col_map(cells)
            continue
        slices.append(_r20_build_slice(idx, cells, oracle_idx, ref_idx))
    return {"sec_start": sec_start, "sec_end": sec_end, "archetype": arch, "slices": slices}


def spec_1c_included_hints(lines):
    """Return [(id, title, ref_col)] for included rows in Spec §1c."""
    summary = _parse_spec_1c_slices(lines)
    if not summary:
        return []
    return [
        (s["id"], s["title"], s["ref"])
        for s in summary["slices"]
        if s["status"] == "included" and _R20_MID_RE.match(s["id"])
    ]


def _r20_in_scope(file_path, lines, clean_lines, fenced):
    """Trigger R20 on build software Specs (>= R20_JARVIS_MOC or w/ `## 1c.`) and investigate Specs w/ `## 1c.`."""
    norm = file_path.replace("\\", "/")
    ten = posixpath.basename(norm)
    if not ten.endswith(".md"):
        return False
    parent_dir = posixpath.dirname(norm)
    if not parent_dir:
        if not _r19_bare_is_spec(lines):
            return False
    elif "docs/tdq/" in norm:
        if not _R19_SCOPE_RE.search(norm):
            return False
    elif posixpath.basename(parent_dir) != "spec":
        return False
    has_1c = _r19_find_h2_section(clean_lines, fenced, _R20_H2_1C_RE) is not None
    if _is_investigate_doc(lines):
        return has_1c
    dom = _doc_domain(lines)
    if dom is not None and dom not in _SOFTWARE_R20_DOMAINS:
        return False
    slug_ok = bool(re.match(r"^\d{4}-\d{2}-\d{2}", ten)) and ten[:10] >= R20_JARVIS_MOC
    return slug_ok or has_1c


def _r20_has_file_waiver(lines, fenced):
    """Return True when a non-fenced reasoned R20 waiver comment is present."""
    for idx, line in enumerate(lines):
        if fenced[idx]:
            continue
        clean = _R19_BACKTICK_RE.sub(" ", line)
        m = _R20_ALLOW_RE.search(clean)
        if m and len(m.group(1).strip()) >= 8:
            return True
    return False


def _r20_has_allow_a5(lines, fenced):
    """Return True when a non-fenced `<!-- r20-allow-a5: <reason> -->` waiver is present."""
    for idx, line in enumerate(lines):
        if fenced[idx]:
            continue
        clean = _R19_BACKTICK_RE.sub(" ", line)
        m = _R20_ALLOW_A5_RE.search(clean)
        if m and len(m.group(1).strip()) >= 5:
            return True
    return False


def _r20_detect_surface_signals(clean_lines, fenced, sec1c_range, sec7_range):
    """Detect UI, API, AUTH, and REALTIME surface signals outside §1c and §7."""
    found = []
    for label, rx in _R20_SURFACE_RES:
        for idx, line in enumerate(clean_lines):
            if fenced[idx]:
                continue
            if sec1c_range[0] <= idx < sec1c_range[1]:
                continue
            if sec7_range and sec7_range[0] <= idx < sec7_range[1]:
                continue
            if rx.search(line):
                found.append(label)
                break
    return found


def _r20_check_rows(summary, loi):
    """Validate R20-1 IDs/statuses and R20-4 non-placeholder reasons in §1c rows."""
    seen = set()
    for row in summary["slices"]:
        ln = row["idx"] + 1
        sid = row["id"]
        if not _R20_MID_RE.match(sid) or sid in seen:
            loi.append((ln, f"R20-1: invalid or duplicate `\u00a71c` ID `{sid}` (expected unique `M<k>`)"))
        seen.add(sid)
        if not row["title"]:
            loi.append((ln, f"R20-1: `\u00a71c` row `{sid}` is missing slice description"))
        if row["status"] == "unknown":
            loi.append((
                ln,
                f"R20-1: `\u00a71c` row `{sid}` has invalid status {row['raw_status']!r} "
                "(expected INCLUDED/C\u00d3, DEFERRED/TR\u00cc HO\u00c3N, or N/A/KH\u00d4NG \u00c1P D\u1ee4NG)",
            ))
        clean_reason = row["reason"].strip("`* ").strip().lower()
        banned = _R20_BANNED_NA_REASONS if row["status"] == "na" else _R19_PLACEHOLDER_REASONS
        if clean_reason in banned or _R19_ANGLE_PLACEHOLDER_RE.match(clean_reason):
            loi.append((ln, f"R20-4: `\u00a71c` row `{sid}` needs a concrete reason in column 4"))


def _r20_has_3c_table(clean_lines, fenced):
    """Return True when `## 3c` exists and holds a markdown table with >= 1 data row."""
    sec3c = _r19_find_h2_section(clean_lines, fenced, _R20_H2_3C_RE)
    if sec3c is None:
        return False
    saw_sep = False
    for idx in range(sec3c[0] + 1, sec3c[1]):
        if fenced[idx]:
            continue
        s = clean_lines[idx].strip()
        if not s.startswith("|"):
            continue
        if re.match(r"^\s*\|?\s*:?-{3,}", s):
            saw_sep = True
            continue
        if saw_sep and any(c.strip("`*-: ") for c in _r14_o(s)):
            return True
    return False


def _r20_row_has_ears(text):
    """Return True when a §1c row satisfies one of the 5 EARS sentence forms."""
    if _R20_EARS_COND_RE.search(text) and _R20_EARS_MODAL_RE.search(text):
        return True
    return bool(
        _R20_EARS_UBIQ_RE.search(text)
        and (_R20_EARS_MODAL_RE.search(text) or _R20_EARS_GUARD_RE.search(text))
    )


def _r20_check_investigate_1c(summary, loi):
    """Light §1c validation for investigate Specs: >= 1 INCLUDED row and not 100% N/A, no CRUDL."""
    slices = summary["slices"]
    ln = summary["sec_start"] + 1
    inc_rows = [s for s in slices if s["status"] == "included"]
    na_count = sum(1 for s in slices if s["status"] == "na")
    if not slices or na_count == len(slices) or not inc_rows:
        loi.append((ln, "R20-3: investigate `\u00a71c` cannot be empty, 100% N/A, or have 0 INCLUDED/C\u00d3 rows"))


def _r20_check_counts_and_safety(summary, lines, clean_lines, fenced, ten_file, loi):
    """Enforce R20-2 row floor, R20-3/4 N/A caps, R20-5 A5 spoofing, and R20-6 archetype + §3c."""
    if _is_investigate_doc(lines):
        _r20_check_investigate_1c(summary, loi)
        return
    arch = summary["archetype"]
    slices = summary["slices"]
    ln = summary["sec_start"] + 1
    if arch is None:
        loi.append((ln, "R20-1: `\u00a71c` missing valid `Archetype:` (`A1`..`A5`)"))
        return
    if not slices or (arch != "A5" and len(slices) < 3):
        loi.append((ln, f"R20-2: `\u00a71c` for Archetype {arch} requires >= 3 `M<k>` rows (found {len(slices)})"))
    inc_rows = [s for s in slices if s["status"] == "included"]
    na_count = sum(1 for s in slices if s["status"] == "na")
    if slices and (na_count == len(slices) or not inc_rows):
        loi.append((ln, "R20-3: `\u00a71c` cannot mark 100% N/A or have 0 INCLUDED/C\u00d3 rows"))
    elif arch != "A5" and slices and na_count * 100 > len(slices) * 40:
        loi.append((ln, f"R20-4: `\u00a71c` N/A ratio {na_count}/{len(slices)} exceeds 40% cap for Archetype {arch}"))
    if arch == "A5" and not _r20_has_allow_a5(lines, fenced):
        sec7 = _r19_find_h2_section(clean_lines, fenced, _R19_H2_7_RE)
        sigs = _r20_detect_surface_signals(clean_lines, fenced, (summary["sec_start"], summary["sec_end"]), sec7)
        if len(sigs) >= 2:
            loi.append((
                ln,
                f"R20-5: spec shows {len(sigs)} surface signals ({', '.join(sigs)}) "
                "\u2014 cannot claim `A5` internal-refactor without `<!-- r20-allow-a5: <reason> -->`",
            ))
    safety_rx = _R20_SAFETY_RES.get(arch)
    if safety_rx and inc_rows and not any(safety_rx.search(f"{r['title']} {r['reason']}") for r in inc_rows):
        loi.append((ln, f"R20-6: Archetype {arch} requires >= 1 INCLUDED/C\u00d3 row covering core safety/recovery dimension"))
    if _slug_at_least_sdd2(ten_file) and arch in ("A1", "A2", "A3", "A4") and not _r20_has_3c_table(clean_lines, fenced):
        loi.append((ln, f"R20-6: Archetype {arch} (>= {SDD2_MOC}) requires `\u00a73c` state/guard contract table (>= 1 row)"))


def _r20_check_sdd2_ears_oracle(summary, lines, ten_file, loi):
    """From SDD2_MOC onward, build Specs A1..A5 require EARS + Oracle on ALL INCLUDED rows."""
    if _is_investigate_doc(lines) or not _slug_at_least_sdd2(ten_file):
        return
    arch = summary["archetype"]
    if arch not in ("A1", "A2", "A3", "A4", "A5"):
        return
    inc_rows = [s for s in summary["slices"] if s["status"] == "included"]
    if not inc_rows:
        return
    all_ok = all(
        _r20_row_has_ears(f"{r['title']} {r['reason']}")
        and _R20_SDD2_ORACLE_RE.search(f"{r.get('oracle', '')} {r['reason']}")
        for r in inc_rows
    )
    need_guard = arch in ("A1", "A2", "A3", "A4")
    has_guard = not need_guard or any(_R20_SDD2_EARS_RE.search(f"{r['title']} {r['reason']}") for r in inc_rows)
    if not (all_ok and has_guard):
        loi.append((
            summary["sec_start"] + 1,
            f"R20-7: Archetype {arch} (>= {SDD2_MOC}) requires ALL INCLUDED rows to have EARS + "
            "Oracle tag (Example-GWT/Property/Metric)" + (" and >= 1 IF/N\u1ebeU or WHILE/KHI \u0110ANG row" if need_guard else ""),  # i18n-allow
        ))


def r20_loi(lines_or_text, ten_file):
    """-> [(line_number, message)] for R20-1..7 MVP completeness gate."""
    lines = lines_or_text.splitlines() if isinstance(lines_or_text, str) else list(lines_or_text)
    fenced, clean_lines = _r18_fenced_and_clean(lines)
    if not _r20_in_scope(ten_file, lines, clean_lines, fenced):
        return []
    if _r20_has_file_waiver(lines, fenced):
        return []
    summary = _parse_spec_1c_slices(lines)
    if summary is None:
        return [(1, "R20-1: build spec is missing required `## 1c.` MVP completeness section")]
    loi = []
    _r20_check_rows(summary, loi)
    _r20_check_counts_and_safety(summary, lines, clean_lines, fenced, ten_file, loi)
    _r20_check_sdd2_ears_oracle(summary, lines, ten_file, loi)
    return loi


def rule_r20(doc, out):
    """Enforce Archetype-aware R20-1..6 completeness gate on docs/tdq/spec/."""
    abs_norm = os.path.abspath(doc.path).replace("\\", "/")
    if not _R19_SCOPE_RE.search(abs_norm):
        return
    loi = r20_loi(doc.lines, doc.path)
    _log(f"R20 {os.path.basename(doc.path)} -> {len(loi)} finding(s)")
    for so_dong, msg in loi:
        _report(out, doc, so_dong - 1, "R20", msg)


def _extract_req_m_ids(req_body):
    """Return (explicit_1c_ids, all_req_m_ids) parsed from a Plan task `Req:` segment."""
    req_part = _R20_REQ_OOS_SPLIT_RE.split(req_body, maxsplit=1)[0]
    explicit_1c = [m.group(1).upper() for m in _R20_EXPLICIT_1C_M_RE.finditer(req_part)]
    all_ids = list(explicit_1c)
    for m in _R20_BARE_M_RE.finditer(req_part):
        if _R20_OTHER_SEC_PFX_RE.search(req_part[:m.start()]):
            continue
        mid = m.group(1).upper()
        if mid not in all_ids:
            all_ids.append(mid)
    return explicit_1c, all_ids


def _check_spec_1c_traceability(spec_lines, plan_doc, plan_path):
    """Verify 1-1 traceability between Spec §1c INCLUDED M<k> rows and Plan `Req:` lines."""
    if _is_investigate_doc(spec_lines):
        return []
    summary = _parse_spec_1c_slices(spec_lines)
    if summary is None:
        return []
    included = [(s["id"], s["title"]) for s in summary["slices"] if s["status"] == "included" and _R20_MID_RE.match(s["id"])]
    if not included:
        return []
    all_ids = {s["id"] for s in summary["slices"] if _R20_MID_RE.match(s["id"])}
    bad_status = {s["id"]: s["raw_status"] for s in summary["slices"] if s["status"] in ("deferred", "na")}
    mapped = set()
    errs = []
    for _, task_id, _, body, _ in _extract_plan_tasks(plan_doc):
        for ln_idx, ln in body:
            m_req = _R20_REQ_LINE_RE.match(ln)
            if not m_req:
                continue
            exp_ids, req_ids = _extract_req_m_ids(m_req.group(1))
            for mid in exp_ids:
                if mid not in all_ids:
                    errs.append(f"{plan_path}:{ln_idx + 1}: [R20] task {task_id} `Req:` references unknown Spec `\u00a71c` slice `{mid}`")
            for mid in req_ids:
                mapped.add(mid)
                if mid in bad_status:
                    errs.append(f"{plan_path}:{ln_idx + 1}: [R20] task {task_id} `Req:` references {bad_status[mid]} Spec `\u00a71c` slice `{mid}`")
    for mid, title in included:
        if mid not in mapped:
            errs.append(f"{plan_path}:1: [R20] Spec `\u00a71c` INCLUDED slice `{mid}` ({title}) is unmapped in Plan task `Req:` lines")
    return errs


# --------------------- R21: Brief Semantic & Plain-Chat Interview Gate (slug >= 2026-12-13-0000)

R21_MOC = "2026-12-13-0000"
_R21_BRIEF_SLUG_RE = re.compile(r"(?:^|/)docs/tdq/brief/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$")
_R21_SPEC_SLUG_RE = re.compile(r"(?:^|/)docs/tdq/spec/(\d{4}-\d{2}-\d{2}-\d{4})-[^/]+\.md$")
_R21_SKIP_TAG_RE = re.compile(
    r"<!--\s*interview-skip:\s*(prd|deterministic|followup)\s*(?:—|–|-)\s*(.+?)\s*-->",
    re.IGNORECASE,
)
_R21_ORIG_H_RE = re.compile(r"^#{2,3}\s+(?:nguyên\s+văn|original\s+request)\b", re.IGNORECASE)  # i18n-allow
_R21_SCOPE_H_RE = re.compile(r"^#{2,3}\s+(?:b3\b|phạm\s+vi\s+đã\s+chốt|hiểu\s+bài|hiểu\s*&\s*kiến\s+thức|settled\s+scope)", re.IGNORECASE)  # i18n-allow
_R21_RISK_H_RE = re.compile(r"^#{2,3}\s+(?:giả\s+định\s*&\s*bẫy|assumptions?\s*&\s*traps?|pre-mortem)", re.IGNORECASE)  # i18n-allow
_R21_QA_H_RE = re.compile(r"^#{2,3}\s+(?:hỏi\s+đáp|q&a)\b", re.IGNORECASE)  # i18n-allow
_R21_PLACEHOLDER_RE = re.compile(r"^(?:tbd|todo|\.\.\.|n/a|-|—|<[^>]+>|\(trống\)|\(rỗng\))$", re.IGNORECASE)  # i18n-allow
_R21_META_ONLY_RE = re.compile(
    r"\b(?:muc_qc|mức\s+qc|swarm|opt-in|output\s+format|định\s+dạng\s+đầu\s+ra|lane\s+chọn"  # i18n-allow
    r"|workflow|mode\s+thực\s+thi|execution\s+mode|branch|commit)\b",  # i18n-allow
    re.IGNORECASE,
)
_R21_SUBSTANTIVE_HINT_RE = re.compile(
    r"\b(?:api|auth|rủi\s+ro|risk|edge|lỗi|error|fallback|rollback|schema|contract|gate|hook|lint"  # i18n-allow
    r"|cache|scale|latency|security|bảo\s+mật|phạm\s+vi|scope|widget|markdown|ui|ux|version|build"  # i18n-allow
    r"|binary|cài\s+đặt|chặn|miễn\s+trừ|giả\s+định|đánh\s+đổi|trade-?off|kiến\s+trúc)\b",  # i18n-allow
    re.IGNORECASE,
)
_R21_QA_MARKER_RE = re.compile(
    r"(?:\?|->|→|\bQ\d+\b|\bA\d*\s*(?:\([^)]*\))?\s*:|\b(?:user|hỏi|đáp|trả\s+lời|chốt|chọn|quyết\s+định|answer|decided|confirmed|rejected|loại\s+bỏ)\b)",  # i18n-allow
    re.IGNORECASE,
)


_R21_SKIP_FILLER_WORDS = frozenset({
    "tbd", "todo", "n/a", "na", "none", "skip", "done", "ok", "yes", "no",
    "test", "dummy", "xxx", "placeholder", "abc",
})
_R21_QA_ACK_WORDS = frozenset({
    "user", "agent", "ok", "yes", "no", "đúng", "dung",
    "có", "co", "done", "agree", "agreed", "confirmed",
})  # i18n-allow
_R21_REASON_ALLOW_RE = re.compile(r"<!--\s*doc-lint:\s*allow\s+R21\s*:\s*([^>]+?)\s*-->")


def brief_has_interview_skip(text: str) -> tuple[str, str] | None:
    """Return `(kind, reason)` when Brief text carries a valid non-filler exemption tag."""
    m = _R21_SKIP_TAG_RE.search(text or "")
    if not m:
        return None
    kind = m.group(1).strip().lower()
    reason = m.group(2).strip()
    if len(reason) < 20 or _R21_PLACEHOLDER_RE.match(reason):
        return None
    words = [w.lower() for w in _vi_split_words(reason)]
    if len(words) < 4 or len(set(words)) < 3:
        return None
    if len(set(reason.lower().replace(" ", ""))) < 6:
        return None
    filler = sum(1 for w in words if w in _R21_SKIP_FILLER_WORDS)
    return None if filler * 2 > len(words) else (kind, reason)


def _r21_extract_section(lines: list[str], heading_re: re.Pattern) -> list[str] | None:
    """Return non-heading body lines under the first non-fenced matching H2/H3 section."""
    start = None
    start_level = 0
    active_fence = None
    for idx, line in enumerate(lines):
        active_fence, in_blk = _fence_step(line, active_fence)
        if in_blk:
            continue
        s = line.strip()
        if heading_re.match(s):
            start = idx + 1
            start_level = len(s) - len(s.lstrip("#"))
            break
    if start is None:
        return None
    body: list[str] = []
    active_fence = None
    for line in lines[start:]:
        active_fence, in_blk = _fence_step(line, active_fence)
        if not in_blk:
            s = line.strip()
            if s.startswith("#") and len(s) - len(s.lstrip("#")) <= start_level:
                break
        body.append(line)
    return body


def _r21_concrete_items(section_lines: list[str] | None) -> list[str]:
    """Return concrete non-placeholder content lines inside a Brief section."""
    if not section_lines:
        return []
    items: list[str] = []
    active_fence = None
    for idx, raw in enumerate(section_lines):
        active_fence, in_blk = _fence_step(raw, active_fence)
        if in_blk:
            continue
        trimmed = raw.strip()
        if trimmed.startswith("|"):
            nxt = section_lines[idx + 1].strip() if idx + 1 < len(section_lines) else ""
            if re.fullmatch(r"\|?[\s:|-]+", trimmed) or re.match(r"^\|?\s*:?-{3,}", nxt):
                continue
        s = re.sub(r"^\s*(?:[-*]|\d+\.)\s*", "", raw).strip()
        if not s or s.startswith(("<!--", "#")):
            continue
        clean = s.strip("`*_ |").strip()
        if len(clean) < 10 or _R21_PLACEHOLDER_RE.match(clean):
            continue
        items.append(clean)
    return items


def _r21_is_substantive_qa_line(line: str) -> bool:
    """Return True when a Q&A line captures a substantive non-boilerplate decision."""
    if len(line.strip()) < 32 or not _R21_QA_MARKER_RE.search(line):
        return False
    stripped_labels = re.sub(r"(?i)\b[qa]\d*\b", " ", line)
    words = [w.lower() for w in _vi_split_words(stripped_labels)]
    semantic = [w for w in words if w not in _R21_QA_ACK_WORDS]
    if len(words) < 6 or len(semantic) < 5:
        return False
    if _R21_META_ONLY_RE.search(line) and not _R21_SUBSTANTIVE_HINT_RE.search(line):
        return False
    return True


def _r21_allows_legacy_waiver(lines: list[str], slug: str) -> bool:
    """Reject arbitrary allow-R21 waivers on >= SDD2_MOC or bare waivers without reason."""
    if not lines or slug >= SDD2_MOC:
        return False
    m = _R21_REASON_ALLOW_RE.search(lines[0])
    if not m:
        return False
    reason = m.group(1).strip()
    return len(reason) >= 8 and not _R21_PLACEHOLDER_RE.match(reason)


def r21_loi(lines: list[str], path: str, enforce_always: bool = False) -> list[tuple[int, str]]:
    """Validate Brief structure, assumptions/traps, and substantive Q&A (or verified exemption)."""
    norm = os.path.abspath(path).replace("\\", "/")
    m = _R21_BRIEF_SLUG_RE.search(norm)
    if not enforce_always:
        if not m or m.group(1) < R21_MOC:
            return []
        if _r21_allows_legacy_waiver(lines, m.group(1)):
            return []
    text = "\n".join(lines)
    skip = brief_has_interview_skip(text)
    loi: list[tuple[int, str]] = []
    if not _r21_concrete_items(_r21_extract_section(lines, _R21_ORIG_H_RE)):
        loi.append((1, "brief missing concrete `## Nguyên văn` section"))  # i18n-allow
    if not _r21_concrete_items(_r21_extract_section(lines, _R21_SCOPE_H_RE)):
        loi.append((1, "brief missing concrete `### B3` or `### Phạm vi đã chốt` section"))  # i18n-allow
    risks = _r21_concrete_items(_r21_extract_section(lines, _R21_RISK_H_RE))
    min_risks = 2 if skip else 1
    if len(risks) < min_risks:
        loi.append((1, f"brief requires `### Giả định & Bẫy` with >= {min_risks} concrete entry/entries"))  # i18n-allow
    if not skip:
        qa_lines = _r21_concrete_items(_r21_extract_section(lines, _R21_QA_H_RE))
        substantive = [ln for ln in qa_lines if _r21_is_substantive_qa_line(ln)]
        if not substantive:
            loi.append((1, "brief `## Hỏi đáp` must record >= 1 substantive Q&A decision (or a verified `<!-- interview-skip: ... -->` tag)"))  # i18n-allow
    return loi


def rule_r21(doc: Doc, out: list[str]) -> None:
    """Enforce R21 Brief Semantic Lint on Briefs with slug >= R21_MOC."""
    findings = r21_loi(doc.lines, doc.path, enforce_always=False)
    if findings or _R21_BRIEF_SLUG_RE.search(os.path.abspath(doc.path).replace("\\", "/")):
        _log(f"R21 {os.path.basename(doc.path)} -> {len(findings)} finding(s)")
    for line_no, msg in findings:
        out.append(f"{doc.path}:{line_no}: [R21] {msg}")


def _r19_crosscheck_brief_interview(row_idx, cells, spec_lines, file_path, loi):
    """For Specs >= R21_MOC declaring `Interview | CÓ`, verify linked Brief passes R21."""  # i18n-allow
    if not file_path or len(cells) < 2:
        return
    norm = os.path.abspath(file_path).replace("\\", "/")
    m = _R21_SPEC_SLUG_RE.search(norm)
    if not m or m.group(1) < R21_MOC:
        return
    status = cells[1].strip("`* ").upper()
    if status not in ("CÓ", "YES"):  # i18n-allow
        return
    brief_path = None
    spec_dir = os.path.dirname(os.path.abspath(file_path))
    proj_root = os.path.normpath(os.path.join(spec_dir, "..", "..", ".."))
    for ln in spec_lines[:15]:
        bm = re.search(r"Brief:\s*([^\s·|]+)", ln)
        if bm:
            raw_ref = bm.group(1).strip("`*_")
            cand = os.path.normpath(os.path.join(spec_dir, raw_ref))
            if not os.path.isfile(cand):
                alt = os.path.normpath(os.path.join(proj_root, raw_ref))
                if os.path.isfile(alt):
                    cand = alt
            brief_path = cand
            break
    if brief_path is None:
        brief_path = os.path.normpath(os.path.join(spec_dir, "..", "brief", os.path.basename(file_path)))
    if not os.path.isfile(brief_path):
        loi.append((row_idx + 1, f"§1b claims `Interview | CÓ` but linked Brief not found: {brief_path}"))  # i18n-allow
        return
    try:
        with open(brief_path, encoding="utf-8", errors="replace") as fh:
            blines = fh.read().splitlines()
    except OSError:
        loi.append((row_idx + 1, f"§1b claims `Interview | CÓ` but linked Brief unreadable: {brief_path}"))  # i18n-allow
        return
    if brief_has_interview_skip("\n".join(blines)):
        loi.append((row_idx + 1, "§1b claims `Interview | CÓ` but linked Brief carries `interview-skip`"))  # i18n-allow
        return
    if r21_loi(blines, brief_path, enforce_always=True):
        loi.append((row_idx + 1, "§1b claims `Interview | CÓ` but linked Brief fails R21 substantive Q&A checks"))  # i18n-allow


def lint_file(path):
    doc = Doc(path)
    out = []
# R1–R7 are written for INSTRUCTION DOCS (skills/). The directories in OUTPUT_DIRS hold
# records and machine-generated files — the user's verbatim words, test output, graphify
# reports — which must not be reshaped to please a style rule. They are bound by R8 only,
# and R8 limits itself to the spec/ directory.
    abs_path = os.path.abspath(path)
    is_output = any(f"{os.sep}{d}{os.sep}" in abs_path for d in OUTPUT_DIRS)
    if is_output:
        for rule in (rule_r8, rule_r10, rule_r11, rule_r12, rule_r14, rule_r15, rule_r16, rule_r18, rule_r19, rule_r20, rule_r21, rule_cli_docs):
            rule(doc, out)
    else:
        for rule in RULES:
            rule(doc, out)
    return out


def collect(paths):
    files = []
    for path in paths:
        if os.path.isdir(path):
            for dirpath, _, names in os.walk(path):
                files += [os.path.join(dirpath, n) for n in sorted(names)
                          if n.endswith(".md")]
        elif path.endswith(".md"):
            files.append(path)
    return sorted(set(files))


def _help_text():
    return (
        "Usage: doc_lint.py [--warn] <file.md or directory> | --pair <spec.md> <plan.md>\n\n"
        "Options:\n"
        "  --warn                      Print non-blocking Zone-1 style warnings to stdout (exit 0)\n"
        "  --pair <spec.md> <plan.md>  Check capability contracts and R15 across a spec/plan pair\n"
        "  -h, --help                  Show this help message and exit"
    )


def main(argv):
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("lint", argv)
    if rust_rc is not None:
        return rust_rc
    if any(a in ("-h", "--help") for a in argv):
        print(_help_text())
        return 0
    show_warn = "--warn" in argv
    rest = [a for a in argv if a != "--warn"]
    if rest and rest[0] == "--pair":
        if len(rest) != 3:
            print("Usage: doc_lint.py --pair <spec.md> <plan.md>", file=sys.stderr)
            return EXIT_SYNTAX
        return pair(rest[1], rest[2])
    if not rest:
        print("Usage: doc_lint.py [--warn] <file.md or directory> | --pair <spec> <plan>",
              file=sys.stderr)
        return EXIT_SYNTAX
    # A19: a ghost path used to be dropped silently by collect() → a fake clean exit 0. Stopped up front.
    missing = [p for p in rest if not os.path.exists(p)]
    if missing:
        for p in missing:
            print(f"⚠️ not found: {p}", file=sys.stderr)
        return EXIT_SYNTAX
    paths = collect(rest)
    _log(f"lint {len(paths)} file: {', '.join(os.path.basename(p) for p in paths)}")
    problems = []
    warnings = []
    for path in paths:
        loi = lint_file(path)
        if loi:
            _log(f"{os.path.basename(path)} → {len(loi)} violation(s)")
        problems += loi
        with open(path, encoding="utf-8", errors="replace") as fh:
            warnings += r18_calque_warnings(fh.read(), path)
    problems += kiem_tran_token(paths)
    for w in warnings:
        _log(w)
    for line in problems:
        print(line)
    if show_warn:
        for w in warnings:
            print(w)
    _log(f"done — {len(problems)} violation(s) total, exit {1 if problems else 0}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
