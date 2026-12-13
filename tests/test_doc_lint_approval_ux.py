"""Tests for doc_lint R17 (Plain Chat Approval UX) and v2.0.0 SKILL_LINE_LIMITS."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from helper import ROOT

PLUGIN_SCRIPTS = os.path.join(ROOT, "plugins", "tdq-workflow-agy", "scripts")
PLUGIN_LINT = os.path.join(PLUGIN_SCRIPTS, "doc_lint.py")


def _load_plugin_doc_lint():
    if PLUGIN_SCRIPTS not in sys.path:
        sys.path.insert(0, PLUGIN_SCRIPTS)
    spec = importlib.util.spec_from_file_location("plugin_doc_lint", PLUGIN_LINT)
    module = importlib.util.module_from_spec(spec)
    prev = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = prev
    return module


doc_lint = _load_plugin_doc_lint()


class _ApprovalUxBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def write(self, rel_path, content):
        full = os.path.join(self.tmp, rel_path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(content)
        return full

    def lint_cli(self, *paths, env_extra=None):
        env = dict(os.environ)
        if env_extra:
            env.update(env_extra)
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", PLUGIN_LINT, *paths],
            check=False,
            capture_output=True,
            encoding="utf-8",
            text=True,
            env=env,
        )
        return proc.returncode, proc.stdout, proc.stderr

    def assert_hits(self, path, rule):
        code, out, _ = self.lint_cli(path)
        self.assertEqual(code, 1, f"Expected violation [{rule}], got exit {code}:\n{out}")
        self.assertIn(f"[{rule}]", out, out)

    def assert_clean(self, path):
        code, out, _ = self.lint_cli(path)
        self.assertEqual(code, 0, f"Expected clean file, got exit {code}:\n{out}")


def _clean_skill_doc(name, extra_body="", template_link=None):
    lines = [
        "---",
        f"name: {name}",
        "description: Clean test skill.",
        "---",
        "",
        f"# {name}",
        "",
        "## Steps",
        "1. Run the first step cleanly.",
    ]
    if extra_body:
        lines.append(extra_body)
    if template_link:
        lines.append(f"Use [{template_link}]({template_link}).")
    lines.extend([
        "",
        "Done when: checks pass.",
        "Next step: proceed cleanly.",
        "",
    ])
    return "\n".join(lines)


class SkillLineLimitsV2Test(_ApprovalUxBase):
    """ISS-20: v2.0.0 skills must be capped in SKILL_LINE_LIMITS while preserving legacy caps."""

    def test_v2_and_legacy_caps_present(self):
        expected = {
            "tdq-deep": 100,
            "tdq-qc-report": 100,
            "tdq-spec": 100,
            "tdq-plan": 132,
            "tdq-setup": 132,
            "tdq-status": 60,
        }
        for name, limit in expected.items():
            self.assertEqual(doc_lint.SKILL_LINE_LIMITS.get(name), limit, name)

    def test_r6_enforces_tdq_deep_and_qc_report_100_line_cap(self):
        filler = "\n".join(f"- Line {i}." for i in range(95))
        deep_over = self.write(
            os.path.join("skills", "tdq-deep", "SKILL.md"),
            _clean_skill_doc("tdq-deep", extra_body=filler),
        )
        self.assert_hits(deep_over, "R6")

        qc_over = self.write(
            os.path.join("skills", "tdq-qc-report", "SKILL.md"),
            _clean_skill_doc(
                "tdq-qc-report",
                extra_body="2. Present a concise summary + clickable links in a plain chat turn.\n" + filler,
            ),
        )
        self.assert_hits(qc_over, "R6")


class R17ApprovalUxTest(_ApprovalUxBase):
    """R17: ban AskUserQuestion, ban ask_question at approval gates, require plain chat turn."""

    def test_check1_bans_legacy_ask_user_question_in_skills_refs_and_rules(self):
        ref_path = self.write(
            os.path.join("skills", "tdq-qc-report", "references", "report-template.md"),
            "# Template\n\nOpen `AskUserQuestion` after step 9 summary.\n",
        )
        self.assert_hits(ref_path, "R17")

        rule_path = self.write(
            os.path.join("rules", "AGENTS.md"),
            "# Rules\n\n- Use AskUserQuestion for confirmation.\n",
        )
        self.assert_hits(rule_path, "R17")

    def test_check1_respects_allow_r17_and_rejects_wrong_rule_code(self):
        allowed = self.write(
            os.path.join("skills", "tdq-qc-report", "references", "report-template.md"),
            "# Template\n\n<!-- doc-lint: allow R17 -->\nOpen `AskUserQuestion` after step 9.\n",
        )
        self.assert_clean(allowed)

        wrong = self.write(
            os.path.join("skills", "tdq-qc-report", "references", "report-template.md"),
            "# Template\n\n<!-- doc-lint: allow R1 -->\nOpen `AskUserQuestion` after step 9.\n",
        )
        self.assert_hits(wrong, "R17")

    def test_check2_bans_ask_question_at_document_approval_gates(self):
        spec_bad = self.write(
            os.path.join("skills", "tdq-spec", "SKILL.md"),
            _clean_skill_doc(
                "tdq-spec",
                extra_body="2. Present a concise summary + clickable links in chat, then open `ask_question` for approval.",
                template_link="references/spec-template.md",
            ),
        )
        self.assert_hits(spec_bad, "R17")

        plan_bad = self.write(
            os.path.join("skills", "tdq-plan", "SKILL.md"),
            _clean_skill_doc(
                "tdq-plan",
                extra_body="2. Present a concise summary + clickable links in chat, then open `ask_question` to approve the plan.",
                template_link="references/plan-template.md",
            ),
        )
        self.assert_hits(plan_bad, "R17")

        qc_bad = self.write(
            os.path.join("skills", "tdq-qc-report", "SKILL.md"),
            _clean_skill_doc(
                "tdq-qc-report",
                extra_body="2. Present summary + clickable links in chat, then open `ask_question` for commit/merge approval.",
            ),
        )
        self.assert_hits(qc_bad, "R17")

        deep_bad = self.write(
            os.path.join("skills", "tdq-deep", "SKILL.md"),
            _clean_skill_doc(
                "tdq-deep",
                extra_body="- **Express (`quick`):** Write brief + mini-plan -> open `ask_question` -> `tdq_state.py approve quick`.",
            ),
        )
        self.assert_hits(deep_bad, "R17")

        wf_rule_bad = self.write(
            os.path.join("rules", "domain-deep-workflow.md"),
            "# Workflow\n\n- Pipeline: `analyze -> spec -> [ask_question approve spec] -> plan`.\n",
        )
        self.assert_hits(wf_rule_bad, "R17")

        agents_bad = self.write(
            os.path.join("rules", "AGENTS.md"),
            "# Rules\n\n1. Never switch into `/plan` mode; use `ask_question` for approvals and user choices.\n",
        )
        self.assert_hits(agents_bad, "R17")

    def test_check2_bans_ask_question_everywhere_and_allows_negations_and_fences(self):
        deep_bad = self.write(
            os.path.join("skills", "tdq-deep", "SKILL.md"),
            _clean_skill_doc(
                "tdq-deep",
                extra_body="- Resolve real ambiguities via `ask_question` (recommended option first).\n"
                           "- **Express (`quick`):** Present summary + clickable brief link in a plain chat turn for approval.",
            ),
        )
        self.assert_hits(deep_bad, "R17")

        setup_bad = self.write(
            os.path.join("skills", "tdq-setup", "SKILL.md"),
            _clean_skill_doc(
                "tdq-setup",
                extra_body="- Ask ONCE via `ask_question`, then run `tdq_setup.py`.",
            ),
        )
        self.assert_hits(setup_bad, "R17")

        negated_rule = self.write(
            os.path.join("rules", "domain-deep-workflow.md"),
            "# Workflow\n\n"
            "- Never open `ask_question` to approve spec, plan, quick, or commit/merge.\n"
            "- Use plain chat turn instead of `ask_question` for document approval.\n"
            "- Hard-denied `ask_question` UI is forbidden everywhere.\n",
        )
        self.assert_clean(negated_rule)

        fenced_example = self.write(
            os.path.join("skills", "tdq-deep", "references", "example.md"),
            "# Example\n\n```json\n{\"tool_name\": \"ask_question\"}\n```\n",
        )
        self.assert_clean(fenced_example)

    def test_check3_requires_plain_chat_turn_presentation_in_gate_skills(self):
        spec_missing_chat = self.write(
            os.path.join("skills", "tdq-spec", "SKILL.md"),
            _clean_skill_doc(
                "tdq-spec",
                extra_body="2. Present a concise summary + clickable links, then pause for approval.",
                template_link="references/spec-template.md",
            ),
        )
        self.assert_hits(spec_missing_chat, "R17")

        plan_missing_summary = self.write(
            os.path.join("skills", "tdq-plan", "SKILL.md"),
            _clean_skill_doc(
                "tdq-plan",
                extra_body="2. Wait in a plain chat turn.",
                template_link="references/plan-template.md",
            ),
        )
        self.assert_hits(plan_missing_summary, "R17")

        for skill_name, tmpl in (
            ("tdq-spec", "references/spec-template.md"),
            ("tdq-plan", "references/plan-template.md"),
            ("tdq-qc-report", "references/report-template.md"),
        ):
            clean = self.write(
                os.path.join("skills", skill_name, "SKILL.md"),
                _clean_skill_doc(
                    skill_name,
                    extra_body="2. Present a concise summary + clickable links in a plain chat turn and wait for user reply.",
                    template_link=tmpl,
                ),
            )
            self.assert_clean(clean)

    def test_scope_ignores_non_skills_non_rules_and_preserves_direct_skill_tmp(self):
        # Synthetic fixtures without /skills/ parent (like test_doc_lint.py test_r3/test_r7) remain untouched.
        legacy_fixture = self.write(
            os.path.join("tdq-spec", "SKILL.md"),
            _clean_skill_doc("tdq-spec", template_link="references/spec-template.md"),
        )
        self.assert_clean(legacy_fixture)

    def test_r17_logs_iso_timestamp_and_respects_tdq_log_zero(self):
        path = self.write(
            os.path.join("skills", "tdq-spec", "SKILL.md"),
            _clean_skill_doc(
                "tdq-spec",
                extra_body="2. Present summary + clickable links in a plain chat turn.",
                template_link="references/spec-template.md",
            ),
        )
        code, _, err_on = self.lint_cli(path, env_extra={"TDQ_LOG": "1"})
        self.assertEqual(code, 0)
        self.assertRegex(err_on, r"\[\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\].*R17")

        code_off, _, err_off = self.lint_cli(path, env_extra={"TDQ_LOG": "0"})
        self.assertEqual(code_off, 0)
        self.assertEqual(err_off, "")


if __name__ == "__main__":
    unittest.main()
