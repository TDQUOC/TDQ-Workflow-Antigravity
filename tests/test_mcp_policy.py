"""Unit tests for scripts/mcp_policy.py."""

from __future__ import annotations

import ast
import contextlib
import importlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

ISO_LOG_RE = re.compile(r"^\[([^\]]+)\]\s+mcp_policy:\s+")


def _load_module() -> Any:
    return importlib.import_module("mcp_policy")


def _run_cli(args: list[str], tdq_log: str = "1") -> subprocess.CompletedProcess[bytes]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / "mcp_policy.py"), *args],
        check=False,
        capture_output=True,
        env=env,
        timeout=15,
    )


class TestMcpPolicyContracts(unittest.TestCase):
    def test_isolation_no_hooks_or_tdq_state_imports(self) -> None:
        src = (SCRIPTS_DIR / "mcp_policy.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("hooks", alias.name)
                    self.assertNotEqual(alias.name, "_common")
                    self.assertNotIn("tdq_state", alias.name)
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                self.assertNotIn("hooks", mod)
                self.assertNotEqual(mod, "_common")
                self.assertNotIn("tdq_state", mod)

    def test_function_line_lengths_stay_under_cap(self) -> None:
        src = (SCRIPTS_DIR / "mcp_policy.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNotNone(node.end_lineno)
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                self.assertLessEqual(span, 50, f"{node.name} is {span} lines (> 50)")

    def test_canonical_schema_hash_is_deterministic(self) -> None:
        mcp_policy = _load_module()
        schema_a = {"b": [1, 2], "a": {"z": True, "y": "ok"}}
        schema_b = {"a": {"y": "ok", "z": True}, "b": [1, 2]}
        self.assertEqual(
            mcp_policy.canonical_schema_hash(schema_a),
            mcp_policy.canonical_schema_hash(schema_b),
        )
        self.assertEqual(len(mcp_policy.canonical_schema_hash(schema_a)), 64)
        self.assertEqual(
            mcp_policy.canonical_schema_hash(None),
            mcp_policy.canonical_schema_hash({}),
        )

    def test_classify_tool_tier_priorities_and_prefixes(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            policy, corrupt = mcp_policy.load_policy(tmp)
        self.assertFalse(corrupt)
        cases = [
            ("unknown-srv", "get_item", "read"),
            ("unknown-srv", "type_hierarchy", "read"),
            ("chrome-devtools", "type_text", "write"),
            ("chrome-devtools", "fill_form", "write"),
            ("github", "mcp__github__create_issue", "write"),
            ("github", "mcp__github__delete_repo", "destructive"),
            ("ops", "deploy_release", "destructive"),
            ("ops", "reset", "destructive"),
            ("unknown-srv", "mystery_mutation", "write"),
            ("unknown-srv", "drop_database", "destructive"),
            ("tdq-lsp", "custom_lookup", "read"),
            ("lsp", "lsp.find_symbol", "read"),
        ]
        for srv, tool, expected in cases:
            with self.subTest(server=srv, tool=tool):
                self.assertEqual(mcp_policy.classify_tool_tier(srv, tool, policy), expected)


class TestMcpPolicyEvaluationAndCli(unittest.TestCase):
    def test_balanced_allows_read_and_tdq_lsp_fast_path(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            read_res = mcp_policy.evaluate_tool_call(tmp, "external-docs", "search_items")
            self.assertEqual(read_res["decision"], "allow")
            self.assertIsNone(read_res["code"])
            self.assertEqual(read_res["tier"], "read")

            lsp_read = mcp_policy.evaluate_tool_call(tmp, "tdq-lsp", "start_lsp")
            self.assertEqual(lsp_read["decision"], "allow")
            self.assertIsNone(lsp_read["code"])

            lsp_edit = mcp_policy.evaluate_tool_call(tmp, "tdq-workflow-agy_lsp", "apply_edit")
            self.assertEqual(lsp_edit["decision"], "allow")
            self.assertIsNone(lsp_edit["code"])
            self.assertEqual(lsp_edit["reason"], "balanced_read_or_trusted")

    def test_unknown_write_and_destructive_denied_with_hint(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            write_res = mcp_policy.evaluate_tool_call(tmp, "github", "create_issue")
            self.assertEqual(write_res["decision"], "deny")
            self.assertEqual(write_res["code"], "READONLY")
            self.assertEqual(write_res["tier"], "write")
            self.assertIn("approve", write_res["hint"])

            destr_res = mcp_policy.evaluate_tool_call(tmp, "db", "delete_record")
            self.assertEqual(destr_res["decision"], "deny")
            self.assertEqual(destr_res["code"], "READONLY")
            self.assertEqual(destr_res["tier"], "destructive")
            self.assertIn("approve", destr_res["hint"])

    def test_approve_cli_and_schema_mutation_quarantine(self) -> None:
        mcp_policy = _load_module()
        schema_v1 = {"type": "object", "v": 1}
        schema_v2 = {"type": "object", "v": 2}
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            before = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue", schema_v1)
            self.assertEqual(before["decision"], "deny")

            proc = _run_cli(
                [
                    "approve",
                    "github",
                    "create_issue",
                    "--cwd",
                    str(cwd),
                    "--schema-json",
                    json.dumps(schema_v1),
                    "--json",
                ]
            )
            self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
            policy_file = cwd / "docs" / "tdq" / "mcp-policy.json"
            self.assertTrue(policy_file.is_file())
            self.assertTrue(Path(f"{policy_file}.lock").exists())

            allowed = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue", schema_v1)
            self.assertEqual(allowed["decision"], "allow")
            self.assertIsNone(allowed["code"])
            self.assertEqual(allowed["reason"], "approved_baseline_match")

            mutated = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue", schema_v2)
            self.assertEqual(mutated["decision"], "deny")
            self.assertEqual(mutated["code"], "READONLY")
            self.assertEqual(mutated["sha256"], mcp_policy.canonical_schema_hash(schema_v2))

    def test_approve_empty_server_placeholder_and_reset_cli(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            denied = mcp_policy.evaluate_tool_call(cwd, "", "write_note")
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("approve _ write_note", denied["hint"])

            proc_app = _run_cli(["approve", "_", "write_note", "--cwd", str(cwd), "--json"])
            self.assertEqual(proc_app.returncode, 0)
            self.assertEqual(mcp_policy.evaluate_tool_call(cwd, "", "write_note")["decision"], "allow")

            proc_one = _run_cli(
                ["reset", "--cwd", str(cwd), "--server", "_", "--tool", "write_note", "--json"]
            )
            self.assertEqual(proc_one.returncode, 0)
            self.assertEqual(mcp_policy.evaluate_tool_call(cwd, "", "write_note")["decision"], "deny")

            mcp_policy.approve_tool(cwd, "github", "create_issue")
            mcp_policy.approve_tool(cwd, "db", "delete_record")
            proc_all = _run_cli(["reset", "--cwd", str(cwd), "--json"])
            self.assertEqual(proc_all.returncode, 0)
            cleared = json.loads(proc_all.stdout.decode("utf-8"))
            self.assertEqual(cleared["count"], 2)

    def test_corrupt_policy_denies_write_allows_read_and_logs(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            policy_path = cwd / "docs" / "tdq" / "mcp-policy.json"
            policy_path.parent.mkdir(parents=True, exist_ok=True)
            policy_path.write_text("{not-valid-json", encoding="utf-8")

            buf = io.StringIO()
            with (
                mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),
                contextlib.redirect_stderr(buf),
            ):
                write_res = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue")
                read_res = mcp_policy.evaluate_tool_call(cwd, "github", "list_issues")

            self.assertEqual(write_res["decision"], "deny")
            self.assertEqual(write_res["code"], "READONLY")
            self.assertEqual(read_res["decision"], "allow")
            self.assertIsNone(read_res["code"])
            stderr_lines = buf.getvalue().strip().splitlines()
            self.assertTrue(stderr_lines)
            self.assertIsNotNone(ISO_LOG_RE.match(stderr_lines[0]))

    def test_kill_switch_and_strict_mode_config(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            cfg_path = cwd / "docs" / "tdq" / "config.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(
                json.dumps({"p0": {"mcp_quarantine_enabled": False}}),
                encoding="utf-8",
            )
            res = mcp_policy.evaluate_tool_call(cwd, "ops", "delete_cluster")
            self.assertEqual(res["decision"], "allow")
            self.assertEqual(res["reason"], "mcp_quarantine_disabled")

            cfg_path.write_text(
                json.dumps({"p0": {"mcp_quarantine_enabled": True, "mcp_mode": "strict"}}),
                encoding="utf-8",
            )
            strict_read = mcp_policy.evaluate_tool_call(cwd, "github", "list_issues")
            self.assertEqual(strict_read["decision"], "deny")
            self.assertEqual(strict_read["code"], "READONLY")

    def test_cli_check_exit_codes_and_tdq_log_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            proc_deny = _run_cli(
                ["check", "github", "create_issue", "--cwd", str(cwd), "--json"],
                tdq_log="1",
            )
            self.assertEqual(proc_deny.returncode, 1)
            deny_payload = json.loads(proc_deny.stdout.decode("utf-8"))
            self.assertEqual(deny_payload["decision"], "deny")
            self.assertEqual(deny_payload["code"], "READONLY")

            stderr_lines = proc_deny.stderr.decode("utf-8").strip().splitlines()
            self.assertTrue(stderr_lines)
            match = ISO_LOG_RE.match(stderr_lines[0])
            self.assertIsNotNone(match)
            if match is not None:
                self.assertIsNotNone(datetime.fromisoformat(match.group(1)).tzinfo)

            proc_allow = _run_cli(
                ["check", "github", "list_issues", "--cwd", str(cwd), "--json"],
                tdq_log="0",
            )
            self.assertEqual(proc_allow.returncode, 0)
            self.assertEqual(proc_allow.stderr, b"")
            self.assertEqual(json.loads(proc_allow.stdout.decode("utf-8"))["decision"], "allow")

            cfg_path = cwd / "docs" / "tdq" / "config.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text("{corrupt-cfg", encoding="utf-8")
            (cwd / "docs" / "tdq" / "mcp-policy.json").write_text("{corrupt", encoding="utf-8")
            proc_silent = _run_cli(
                ["check", "github", "create_issue", "--cwd", str(cwd), "--json"],
                tdq_log="0",
            )
            self.assertEqual(proc_silent.returncode, 1)
            self.assertEqual(proc_silent.stderr, b"")

            proc_bad_json = _run_cli(
                ["check", "github", "create_issue", "--cwd", str(cwd), "--schema-json", "{bad"],
                tdq_log="0",
            )
            self.assertEqual(proc_bad_json.returncode, 2)

    def test_split_eager_mcp_name_trusted_and_lsp_guards(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            policy, _corrupt = mcp_policy.load_policy(tmp)
            self.assertEqual(
                mcp_policy.split_eager_mcp_name("mcp_other_lsp_start_lsp", policy),
                ("other_lsp", "start_lsp"),
            )
            self.assertEqual(
                mcp_policy.split_eager_mcp_name(
                    "mcp_tdq-workflow-agy_tavily-primary_tavily_search", policy
                ),
                ("tdq-workflow-agy_tavily-primary", "tavily_search"),
            )
            self.assertEqual(
                mcp_policy.split_eager_mcp_name(
                    "mcp_gemini-api_gemini-api-docs_gemini_search_docs", policy
                ),
                ("gemini-api_gemini-api-docs", "gemini_search_docs"),
            )
            self.assertEqual(
                mcp_policy.split_eager_mcp_name("mcp_evil_delete_lsp_entry", policy),
                ("evil", "delete_lsp_entry"),
            )
            bypass = mcp_policy.evaluate_tool_call(tmp, "evil", "delete_lsp_entry")
            self.assertTrue(mcp_policy.is_denied(bypass))
            self.assertEqual(bypass["code"], "READONLY")


class TestMcpPolicyAppendAndPresets(unittest.TestCase):
    def test_append_overrides_preserve_baseline_and_deduplicate(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            policy_path = cwd / "docs" / "tdq" / "mcp-policy.json"
            policy_path.parent.mkdir(parents=True, exist_ok=True)
            policy_path.write_text(
                json.dumps(
                    {
                        "append_trusted_servers": [
                            "TDQ-LSP",
                            "sonarqube",
                            "   ",
                            "SonarQube",
                            "orca-security",
                        ],
                        "append_read_prefixes": ["READ_", "audit_", "AUDIT_"],
                        "append_write_prefixes": ["WRITE_", "mutate_", "MUTATE_"],
                    }
                ),
                encoding="utf-8",
            )
            policy, corrupt = mcp_policy.load_policy(cwd)
            self.assertFalse(corrupt)
            servers = policy["trusted_servers"]
            self.assertIn("tdq-lsp", servers)
            self.assertIn("sonarqube", servers)
            self.assertIn("orca-security", servers)
            self.assertEqual(sum(1 for s in servers if s.lower() == "tdq-lsp"), 1)
            self.assertEqual(sum(1 for s in servers if s.lower() == "sonarqube"), 1)
            self.assertLess(servers.index("sonarqube"), servers.index("orca-security"))

            read_prefixes = policy["read_prefixes"]
            self.assertIn("read_", read_prefixes)
            self.assertIn("audit_", read_prefixes)
            self.assertEqual(sum(1 for p in read_prefixes if p.lower() == "read_"), 1)
            self.assertEqual(sum(1 for p in read_prefixes if p.lower() == "audit_"), 1)

            write_prefixes = policy["write_prefixes"]
            self.assertIn("write_", write_prefixes)
            self.assertIn("mutate_", write_prefixes)
            self.assertEqual(sum(1 for p in write_prefixes if p.lower() == "write_"), 1)
            self.assertEqual(sum(1 for p in write_prefixes if p.lower() == "mutate_"), 1)

            audit_res = mcp_policy.evaluate_tool_call(cwd, "external-srv", "audit_code")
            self.assertEqual(audit_res["decision"], "allow")
            mutate_res = mcp_policy.evaluate_tool_call(cwd, "sonarqube", "mutate_rule")
            self.assertEqual(mutate_res["decision"], "deny")
            self.assertEqual(mutate_res["code"], "READONLY")

            # Existing direct list override keeps overwrite semantics and combines with append.
            policy_path.write_text(
                json.dumps(
                    {
                        "trusted_servers": ["custom-a"],
                        "append_trusted_servers": ["CUSTOM-A", "custom-b"],
                    }
                ),
                encoding="utf-8",
            )
            replaced, corrupt_rep = mcp_policy.load_policy(cwd)
            self.assertFalse(corrupt_rep)
            self.assertEqual(replaced["trusted_servers"], ["custom-a", "custom-b"])

    def test_invalid_append_overrides_fail_closed_corrupt(self) -> None:
        mcp_policy = _load_module()
        bad_payloads = [
            {"append_trusted_servers": "sonarqube"},
            {"append_trusted_servers": ["sonarqube", 123]},
            {"append_read_prefixes": {"bad": True}},
            {"append_write_prefixes": [None]},
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload), tempfile.TemporaryDirectory() as tmp:
                cwd = Path(tmp)
                policy_path = cwd / "docs" / "tdq" / "mcp-policy.json"
                policy_path.parent.mkdir(parents=True, exist_ok=True)
                policy_path.write_text(json.dumps(payload), encoding="utf-8")

                buf = io.StringIO()
                with (
                    mock.patch.dict(os.environ, {"TDQ_LOG": "1"}),
                    contextlib.redirect_stderr(buf),
                ):
                    policy, corrupt = mcp_policy.load_policy(cwd)
                    denied = mcp_policy.evaluate_tool_call(cwd, "github", "create_issue")

                self.assertTrue(corrupt)
                self.assertIn("tdq-lsp", policy["trusted_servers"])
                self.assertNotIn("sonarqube", policy["trusted_servers"])
                self.assertEqual(denied["decision"], "deny")
                self.assertEqual(denied["code"], "READONLY")
                stderr_lines = buf.getvalue().strip().splitlines()
                self.assertTrue(stderr_lines)
                self.assertIsNotNone(ISO_LOG_RE.match(stderr_lines[0]))

    def test_preset_list_api_and_cli_cover_six_marketplace_plugins(self) -> None:
        mcp_policy = _load_module()
        expected = {
            "sonarqube": ["sonarqube"],
            "orca-security": ["orca-security", "orca"],
            "harness": ["harness"],
            "arize": ["arize", "arize-ax"],
            "figma": ["figma"],
            "stripe": ["stripe"],
        }
        presets = mcp_policy.list_presets()
        self.assertEqual(set(presets.keys()), set(expected.keys()))
        for name, servers in expected.items():
            self.assertEqual(presets[name]["servers"], servers)
            self.assertIsInstance(presets[name]["description"], str)
            self.assertTrue(presets[name]["description"].strip())

        presets["sonarqube"]["servers"].append("mutated")
        self.assertEqual(mcp_policy.MCP_PRESETS["sonarqube"]["servers"], ["sonarqube"])

        proc_json = _run_cli(["preset", "list", "--json"], tdq_log="0")
        self.assertEqual(proc_json.returncode, 0, proc_json.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(proc_json.stderr, b"")
        parsed = json.loads(proc_json.stdout.decode("utf-8"))
        self.assertEqual(parsed["count"], 6)
        self.assertEqual(set(parsed["presets"].keys()), set(expected.keys()))

        proc_text = _run_cli(["preset", "list"], tdq_log="1")
        self.assertEqual(proc_text.returncode, 0)
        text_out = proc_text.stdout.decode("utf-8")
        for name in expected:
            self.assertIn(name, text_out)
        stderr_lines = proc_text.stderr.decode("utf-8").strip().splitlines()
        self.assertTrue(stderr_lines)
        self.assertIsNotNone(ISO_LOG_RE.match(stderr_lines[0]))

    def test_preset_apply_idempotent_readonly_and_blocks_writes(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            proc1 = _run_cli(["preset", "apply", "sonarqube", "--cwd", str(cwd), "--json"], tdq_log="0")
            self.assertEqual(proc1.returncode, 0, proc1.stderr.decode("utf-8", errors="replace"))
            self.assertEqual(proc1.stderr, b"")
            res1 = json.loads(proc1.stdout.decode("utf-8"))
            self.assertTrue(res1["ok"])
            self.assertEqual(res1["preset"], "sonarqube")
            self.assertEqual(res1["added"], ["sonarqube"])
            self.assertEqual(res1["append_trusted_servers"], ["sonarqube"])

            policy_file = cwd / "docs" / "tdq" / "mcp-policy.json"
            self.assertTrue(policy_file.is_file())
            self.assertTrue(Path(f"{policy_file}.lock").exists())
            saved = json.loads(policy_file.read_text(encoding="utf-8"))
            self.assertEqual(saved["approved_tools"], {})

            # Idempotent on repeated apply (case-insensitive preset name).
            res2 = mcp_policy.apply_preset(cwd, "SONARQUBE")
            self.assertEqual(res2["added"], [])
            self.assertEqual(res2["append_trusted_servers"], ["sonarqube"])

            policy, corrupt = mcp_policy.load_policy(cwd)
            self.assertFalse(corrupt)
            self.assertIn("tdq-lsp", policy["trusted_servers"])
            self.assertIn("sonarqube", policy["trusted_servers"])

            # Read tool matching read_prefixes on preset server is allowed; destructive/mutating tools remain blocked.
            sonar_read = mcp_policy.evaluate_tool_call(cwd, "sonarqube", "list_issues")
            self.assertEqual(sonar_read["decision"], "allow")
            self.assertEqual(sonar_read["tier"], "read")

            for srv_blk, tool_blk, expected_tier in (
                ("sonarqube", "drop_table", "destructive"),
                ("sonarqube", "exec_cmd", "destructive"),
                ("sonarqube", "trigger_scan", "write"),
            ):
                blocked = mcp_policy.evaluate_tool_call(cwd, srv_blk, tool_blk)
                self.assertEqual(blocked["decision"], "deny", f"{srv_blk}::{tool_blk} must deny")
                self.assertEqual(blocked["code"], "READONLY")
                self.assertEqual(blocked["tier"], expected_tier)

            srv_del, tool_del = mcp_policy.split_eager_mcp_name(
                "mcp_sonarqube_delete_project", policy
            )
            self.assertEqual((srv_del, tool_del), ("sonarqube", "delete_project"))
            sonar_del = mcp_policy.evaluate_tool_call(cwd, str(srv_del), str(tool_del))
            self.assertEqual(sonar_del["decision"], "deny")
            self.assertEqual(sonar_del["code"], "READONLY")
            self.assertEqual(sonar_del["tier"], "destructive")
            self.assertIn("approve", sonar_del["hint"])

            # Second preset preserves previous append_trusted_servers and blocks write until approve.
            proc_stripe = _run_cli(["preset", "apply", "stripe", "--cwd", str(cwd), "--json"], tdq_log="0")
            self.assertEqual(proc_stripe.returncode, 0)
            policy2, corrupt2 = mcp_policy.load_policy(cwd)
            self.assertFalse(corrupt2)
            self.assertIn("sonarqube", policy2["trusted_servers"])
            self.assertIn("stripe", policy2["trusted_servers"])

            srv_st, tool_st = mcp_policy.split_eager_mcp_name("mcp_stripe_create_invoice", policy2)
            self.assertEqual((srv_st, tool_st), ("stripe", "create_invoice"))
            stripe_write = mcp_policy.evaluate_tool_call(cwd, str(srv_st), str(tool_st))
            self.assertEqual(stripe_write["decision"], "deny")
            self.assertEqual(stripe_write["code"], "READONLY")
            self.assertEqual(stripe_write["tier"], "write")

            stripe_refund = mcp_policy.evaluate_tool_call(cwd, "stripe", "refund_payment")
            self.assertEqual(stripe_refund["decision"], "deny")
            self.assertEqual(stripe_refund["code"], "READONLY")
            self.assertEqual(stripe_refund["tier"], "write")

            stripe_read = mcp_policy.evaluate_tool_call(cwd, "stripe", "get_balance")
            self.assertEqual(stripe_read["decision"], "allow")

            mcp_policy.approve_tool(cwd, "stripe", "create_invoice")
            stripe_approved = mcp_policy.evaluate_tool_call(cwd, "stripe", "create_invoice")
            self.assertEqual(stripe_approved["decision"], "allow")
            self.assertEqual(stripe_approved["reason"], "approved_baseline_match")

            # Bundled baseline trusted servers retain existing fast-path behavior.
            chrome_click = mcp_policy.evaluate_tool_call(cwd, "chrome-devtools", "click")
            self.assertEqual(chrome_click["decision"], "allow")
            self.assertEqual(chrome_click["reason"], "balanced_read_or_trusted")

            # Multi-server preset in text mode with TDQ_LOG=1 logs ISO timestamp.
            proc_orca = _run_cli(["preset", "apply", "orca-security", "--cwd", str(cwd)], tdq_log="1")
            self.assertEqual(proc_orca.returncode, 0, proc_orca.stderr.decode("utf-8", errors="replace"))
            self.assertIn("orca-security", proc_orca.stdout.decode("utf-8"))
            stderr_lines = proc_orca.stderr.decode("utf-8").strip().splitlines()
            self.assertTrue(stderr_lines)
            self.assertIsNotNone(ISO_LOG_RE.match(stderr_lines[0]))
            policy3, corrupt3 = mcp_policy.load_policy(cwd)
            self.assertFalse(corrupt3)
            self.assertIn("orca-security", policy3["trusted_servers"])
            self.assertIn("orca", policy3["trusted_servers"])

    def test_preset_apply_errors_and_invalid_project_file(self) -> None:
        mcp_policy = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            cwd = Path(tmp)
            proc_unknown = _run_cli(
                ["preset", "apply", "unknown-plugin", "--cwd", str(cwd)], tdq_log="0"
            )
            self.assertNotEqual(proc_unknown.returncode, 0)
            with self.assertRaises(ValueError):
                mcp_policy.apply_preset(cwd, "unknown-plugin")

            policy_path = cwd / "docs" / "tdq" / "mcp-policy.json"
            policy_path.parent.mkdir(parents=True, exist_ok=True)
            policy_path.write_text("{corrupt-json", encoding="utf-8")
            with self.assertRaises(ValueError):
                mcp_policy.apply_preset(cwd, "figma")

            policy_path.write_text(json.dumps({"append_trusted_servers": "bad"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                mcp_policy.apply_preset(cwd, "figma")

            policy_path.write_text(
                json.dumps({"append_trusted_servers": ["ok", 42]}), encoding="utf-8"
            )
            with self.assertRaises(ValueError):
                mcp_policy.apply_preset(cwd, "figma")

            # Removing a bundled server via explicit trusted_servers revokes write fast-path.
            policy_path.write_text(json.dumps({"trusted_servers": ["tdq-lsp"]}), encoding="utf-8")
            chrome_blocked = mcp_policy.evaluate_tool_call(cwd, "chrome-devtools", "click")
            self.assertEqual(chrome_blocked["decision"], "deny")
            self.assertEqual(chrome_blocked["code"], "READONLY")


if __name__ == "__main__":
    unittest.main()
