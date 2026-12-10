"""Unit tests for scripts/tdq_domains.py and scripts/defaults/domains/*.json."""

from __future__ import annotations

import ast
import importlib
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
DEFAULTS_DIR = SCRIPTS_DIR / "defaults" / "domains"
PLUGIN_DEFAULTS_DIR = ROOT / "plugins" / "tdq-workflow-agy" / "scripts" / "defaults" / "domains"
DOMAIN_IDS = (
    "code-build",
    "data-analytics",
    "deep-research",
    "designer",
    "security",
    "cto",
    "devops",
    "pm-ba-content",
    "ops-checklist",
    "ai-ml",
    "finance-quant",
    "hardware-iot",
)
REQUIRED_PACK_KEYS = (
    "schema_version",
    "domain_id",
    "title",
    "default_work_kind",
    "allow_downgrade",
    "escalate_on_code_edit",
    "preferred_lane",
    "default_muc_qc",
    "preferred_skills",
    "keywords_en",
    "keywords_vi_ascii",
)
REQUIRED_PACK_KEYS_V2 = (
    "aliases",
    "persona_title",
    "mandate",
    "methodology",
    "diagnostic_probes",
    "anti_shortcuts",
    "deliverable_shape",
    "qc_profile",
    "artifact_exec_policy",
)
DEAD_V1_SKILLS = frozenset(
    {"tdq-intake", "tdq-build", "tdq-lean", "tdq-browser-test", "tdq-status"}
)
BENCHMARK_PROMPTS_V25: tuple[tuple[str, str, list[str] | None, bool | None], ...] = (
    ("phân tích số liệu rồi code dashboard bảo mật", "data-analytics", ["security"], True),  # i18n-allow
    ("thiết kế giao diện dashboard và phân tích dữ liệu doanh thu", "data-analytics", ["designer"], False),  # i18n-allow
    ("thiết kế kiến trúc hệ thống chịu tải cao", "cto", [], False),  # i18n-allow
    ("act as a quantitative finance analyst and backtest trading strategy", "finance-quant", [], False),
    ("Xây hệ thống điều khiển robot Tron2 qua WebSocket/Joystick thời gian thực với chế độ an toàn khi mất kết nối.", "hardware-iot", [], True),  # i18n-allow
    ("Phân tích bộ dữ liệu giao dịch CSV bị thiếu/trùng và backtest chiến lược momentum trên danh mục crypto.", "finance-quant", None, False),  # i18n-allow
    ("Thiết kế trải nghiệm và prototype giao diện luồng onboarding & nâng cấp gói cho ứng dụng SaaS.", "designer", [], False),  # i18n-allow
    ("Nghiên cứu và đối chiếu các benchmark thực tế giữa DuckDB, Polars và ClickHouse-Local cho pipeline EDA 50GB trên laptop.", "deep-research", [], False),  # i18n-allow
    ("Bạn là chuyên gia bảo mật, hãy kiểm toán API upload và xuất dữ liệu của module export_api.", "security", [], False),  # i18n-allow
    ("Xây pipeline RAG và đánh giá mô hình LLM chống prompt injection với golden dataset.", "ai-ml", [], True),  # i18n-allow
)
ISO_LOG_RE = re.compile(r"^\[([^\]]+)\]\s+tdq_domains:\s+")

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_module() -> Any:
    return importlib.import_module("tdq_domains")


def _run_cli(
    args: list[str],
    tdq_log: str = "1",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPTS_DIR / "tdq_domains.py"), *args],
        check=False,
        capture_output=True,
        env=env,
        timeout=15,
    )


class TestDomainPacksContracts(unittest.TestCase):
    def test_isolation_utf8_io_and_lazy_skill_router(self) -> None:
        src = (SCRIPTS_DIR / "tdq_domains.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        top_imports: set[str] = set()
        for node in tree.body:
            if isinstance(node, ast.Import):
                top_imports.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                top_imports.add(node.module.split(".")[0])
        self.assertIn("utf8_io", top_imports)
        self.assertNotIn("skill_router", top_imports)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("hooks", alias.name)
            elif isinstance(node, ast.ImportFrom):
                self.assertNotIn("hooks", node.module or "")

    def test_function_line_lengths_stay_under_cap(self) -> None:
        src = (SCRIPTS_DIR / "tdq_domains.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.assertIsNotNone(node.end_lineno)
                span = (node.end_lineno or node.lineno) - node.lineno + 1
                self.assertLessEqual(span, 50, f"{node.name} is {span} lines (> 50)")

    def test_default_json_packs_schema_and_ascii(self) -> None:
        self.assertTrue(PLUGIN_DEFAULTS_DIR.is_dir(), f"Missing plugin dir: {PLUGIN_DEFAULTS_DIR}")
        for did in DOMAIN_IDS:
            path = DEFAULTS_DIR / f"{did}.json"
            plugin_path = PLUGIN_DEFAULTS_DIR / f"{did}.json"
            self.assertTrue(path.is_file(), f"Missing default pack: {path}")
            self.assertTrue(plugin_path.is_file(), f"Missing plugin default pack: {plugin_path}")
            self.assertEqual(
                path.read_bytes(),
                plugin_path.read_bytes(),
                f"Plugin/script byte mismatch for {did}.json",
            )
            raw = path.read_text(encoding="utf-8")
            self.assertNotIn("\r", raw, f"CRLF found in {path.name}")
            self.assertTrue(raw.isascii(), f"Non-ASCII character found in {path.name}")
            data = json.loads(raw)
            self.assertEqual(data.get("schema_version"), 2)
            self.assertEqual(data.get("domain_id"), did)
            for key in REQUIRED_PACK_KEYS + REQUIRED_PACK_KEYS_V2:
                self.assertIn(key, data, f"Missing {key} in {path.name}")
            self.assertIn(data.get("default_muc_qc"), ("lite", "full", "ultra"))
            self.assertFalse(DEAD_V1_SKILLS.intersection(data.get("preferred_skills", [])))
            prio = data.get("priority", 0)
            self.assertIsInstance(prio, int)
            self.assertNotIsInstance(prio, bool)
            self.assertEqual(prio, 0)
        deep_data = json.loads((DEFAULTS_DIR / "deep-research.json").read_text(encoding="utf-8"))
        self.assertIn("research-rca", deep_data.get("aliases", []))


class TestLoadDomainPacks(unittest.TestCase):
    def test_loads_all_four_default_packs(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            packs = tdq_domains.load_domain_packs(tmp)
        self.assertEqual(set(packs.keys()), set(DOMAIN_IDS))
        self.assertEqual(packs["code-build"]["default_work_kind"], "build")
        self.assertFalse(packs["code-build"]["escalate_on_code_edit"])
        self.assertEqual(packs["deep-research"]["default_work_kind"], "investigate")
        self.assertTrue(packs["deep-research"]["escalate_on_code_edit"])
        self.assertEqual(packs["ops-checklist"]["preferred_lane"], "quick")
        self.assertEqual(packs["security"]["default_work_kind"], "investigate")
        self.assertTrue(packs["security"]["escalate_on_code_edit"])
        self.assertEqual(packs["security"]["default_muc_qc"], "full")
        self.assertEqual(packs["devops"]["default_work_kind"], "build")
        self.assertFalse(packs["devops"]["escalate_on_code_edit"])
        self.assertEqual(packs["devops"]["preferred_lane"], "full")
        self.assertEqual(packs["designer"]["default_work_kind"], "investigate")
        self.assertTrue(packs["designer"]["escalate_on_code_edit"])
        self.assertEqual(packs["designer"]["preferred_lane"], "quick")
        self.assertEqual(packs["cto"]["default_work_kind"], "investigate")
        self.assertTrue(packs["cto"]["escalate_on_code_edit"])
        self.assertEqual(packs["cto"]["default_muc_qc"], "full")
        self.assertEqual(packs["data-analytics"]["qc_profile"]["code"], "QC-DATA")
        self.assertEqual(packs["ai-ml"]["qc_profile"]["code"], "QC-AIML")
        self.assertEqual(packs["finance-quant"]["default_muc_qc"], "ultra")
        self.assertEqual(packs["hardware-iot"]["default_muc_qc"], "ultra")

    def test_project_override_merges_and_adds_custom_pack(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            override_dir = Path(tmp) / "docs" / "tdq" / "domains"
            override_dir.mkdir(parents=True, exist_ok=True)
            (override_dir / "research-rca.json").write_text(
                json.dumps(
                    {
                        "domain_id": "research-rca",
                        "default_muc_qc": "standard",
                        "keywords_en": ["investigate", "forensics"],
                    }
                ),
                encoding="utf-8",
            )
            (override_dir / "security-audit.json").write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "domain_id": "security-audit",
                        "title": "Security Audit",
                        "default_work_kind": "investigate",
                        "allow_downgrade": False,
                        "escalate_on_code_edit": True,
                        "preferred_lane": "full",
                        "default_muc_qc": "ultra",
                        "priority": 1,
                        "preferred_skills": ["tdq-qc-report"],
                        "keywords_en": ["threatmodel", "owasp"],
                        "keywords_vi_ascii": ["bao mat"],
                    }
                ),
                encoding="utf-8",
            )
            packs = tdq_domains.load_domain_packs(tmp)
            self.assertNotIn("research-rca", packs)
            self.assertEqual(packs["deep-research"]["default_muc_qc"], "standard")
            self.assertEqual(packs["deep-research"]["default_work_kind"], "investigate")
            self.assertIn("security-audit", packs)
            self.assertEqual(tdq_domains.route_domain(tmp, "owasp check")["domain_id"], "security-audit")
            self.assertEqual(tdq_domains.route_domain(tmp, "forensics")["domain_id"], "deep-research")

    def test_invalid_field_types_rejected_while_partial_override_loads(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            override_dir = Path(tmp) / "docs" / "tdq" / "domains"
            override_dir.mkdir(parents=True, exist_ok=True)
            (override_dir / "research-rca.json").write_text(
                json.dumps({"domain_id": "research-rca", "default_muc_qc": "standard"}),
                encoding="utf-8",
            )
            invalid_payloads = {
                "bad_bool.json": {"domain_id": "bad-bool", "allow_downgrade": "yes"},
                "bad_prio.json": {"domain_id": "bad-prio", "priority": True},
                "bad_list.json": {"domain_id": "bad-list", "keywords_en": "not-a-list"},
                "bad_kind.json": {"domain_id": "bad-kind", "default_work_kind": "hack"},
                "bad_lane.json": {"domain_id": "bad-lane", "preferred_lane": "turbo"},
                "bad_qc.json": {"domain_id": "bad-qc", "default_muc_qc": "mega"},
                "bad_ops.json": {"domain_id": "ops-checklist", "escalate_on_code_edit": "nope"},
            }
            for fname, payload in invalid_payloads.items():
                (override_dir / fname).write_text(json.dumps(payload), encoding="utf-8")

            with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}):
                packs = tdq_domains.load_domain_packs(tmp)
            self.assertEqual(set(packs.keys()), set(DOMAIN_IDS))
            self.assertEqual(packs["deep-research"]["default_muc_qc"], "standard")
            self.assertEqual(packs["deep-research"]["default_work_kind"], "investigate")
            self.assertTrue(packs["ops-checklist"]["escalate_on_code_edit"])

            proc = _run_cli(["list", "--cwd", tmp, "--json"], tdq_log="1")
            self.assertEqual(proc.returncode, 0)
            self.assertIn(b"WARN", proc.stderr)
            silent = _run_cli(["list", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(silent.returncode, 0)
            self.assertEqual(silent.stderr, b"")

    def test_corrupt_or_missing_id_override_warns_and_keeps_defaults(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            override_dir = Path(tmp) / "docs" / "tdq" / "domains"
            override_dir.mkdir(parents=True, exist_ok=True)
            (override_dir / "bad.json").write_text("{not-valid", encoding="utf-8")
            (override_dir / "noid.json").write_text(json.dumps({"title": "No ID"}), encoding="utf-8")
            with mock.patch.dict(os.environ, {"TDQ_LOG": "0"}):
                self.assertEqual(set(tdq_domains.load_domain_packs(tmp).keys()), set(DOMAIN_IDS))

            proc = _run_cli(["list", "--cwd", tmp, "--json"], tdq_log="1")
            self.assertEqual(proc.returncode, 0)
            self.assertIn(b"WARN", proc.stderr)
            loaded = json.loads(proc.stdout.decode("utf-8"))
            self.assertEqual(set(loaded.keys()), set(DOMAIN_IDS))

            silent = _run_cli(["list", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(silent.returncode, 0)
            self.assertEqual(silent.stderr, b"")


class TestRouteDomain(unittest.TestCase):
    def test_routes_english_and_accented_vietnamese_prompts(self) -> None:
        tdq_domains = _load_module()
        cases = [
            ("implement api bug fix", "code-build"),
            ("sửa lỗi tính năng đăng nhập", "code-build"),  # i18n-allow
            ("investigate root cause benchmark", "deep-research"),
            ("phan tich nguyen nhan loi", "deep-research"),
            ("phân tích nguyên nhân lỗi", "deep-research"),  # i18n-allow
            ("đánh giá kiến trúc", "deep-research"),  # i18n-allow
            ("write prd roadmap spec", "pm-ba-content"),
            ("viết tài liệu đặc tả kế hoạch", "pm-ba-content"),  # i18n-allow
            ("verify release packaging runbook", "ops-checklist"),
            ("kiểm tra đóng gói phát hành cài đặt", "ops-checklist"),  # i18n-allow
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for prompt, expected in cases:
                with self.subTest(prompt=prompt):
                    routed = tdq_domains.route_domain(prompt, cwd=tmp)
                    self.assertEqual(routed["domain_id"], expected)

    def test_supports_cwd_first_and_prompt_first_signatures(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(
                tdq_domains.route_domain(tmp, "phân tích nguyên nhân lỗi")["domain_id"],  # i18n-allow
                "deep-research",
            )
            self.assertEqual(
                tdq_domains.route_domain("phân tích nguyên nhân lỗi", tmp)["domain_id"],  # i18n-allow
                "deep-research",
            )
            self.assertEqual(
                tdq_domains.route_domain(cwd=tmp, prompt_text="verify release")["domain_id"],
                "ops-checklist",
            )
            self.assertEqual(tdq_domains.route_domain(tmp, "")["domain_id"], "code-build")

    def test_explicit_and_ambiguous_fallback_to_code_build(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(tdq_domains.route_domain("", cwd=tmp)["domain_id"], "code-build")
            self.assertEqual(tdq_domains.route_domain("hello world", cwd=tmp)["domain_id"], "code-build")
            self.assertEqual(tdq_domains.route_domain("investigate bug", cwd=tmp)["domain_id"], "code-build")
            self.assertEqual(
                tdq_domains.route_domain("anything", cwd=tmp, explicit="ops-checklist")["domain_id"],
                "ops-checklist",
            )
            self.assertEqual(
                tdq_domains.route_domain("anything", cwd=tmp, explicit="research-rca")["domain_id"],
                "deep-research",
            )
            self.assertEqual(
                tdq_domains.route_domain("anything", cwd=tmp, explicit="unknown-pack")["domain_id"],
                "code-build",
            )

    def test_router_rollback_env_and_flat_config_fallback(self) -> None:
        tdq_domains = _load_module()
        prompt = "phân tích nguyên nhân lỗi"  # i18n-allow
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {"TDQ_DOMAIN_ROUTER_ENABLED": "0"}):
                self.assertEqual(tdq_domains.route_domain(prompt, cwd=tmp)["domain_id"], "code-build")

            cfg_path = Path(tmp) / "docs" / "tdq" / "config.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps({"p1": {"domain_router_enabled": False}}), encoding="utf-8")
            self.assertEqual(tdq_domains.route_domain(prompt, cwd=tmp)["domain_id"], "code-build")

            cfg_path.write_text(json.dumps({"domain_router_enabled": False}), encoding="utf-8")
            self.assertEqual(tdq_domains.route_domain(prompt, cwd=tmp)["domain_id"], "code-build")

            with mock.patch.object(
                tdq_domains.tdq_config,
                "load_config",
                return_value={"domain_router_enabled": False},
            ):
                self.assertEqual(tdq_domains.route_domain(prompt, cwd=tmp)["domain_id"], "code-build")

    def test_routes_four_new_packs_en_and_vi(self) -> None:
        tdq_domains = _load_module()
        cases = [
            ("owasp cve vulnerability pentest", "security"),
            ("kiểm toán bảo mật lỗ hổng rò rỉ bí mật", "security"),  # i18n-allow
            ("docker kubernetes terraform ci/cd pipeline", "devops"),
            ("triển khai hạ tầng cấu hình ci container", "devops"),  # i18n-allow
            ("figma wireframe mockup design system wcag", "designer"),
            ("design system", "designer"),
            ("thiết kế giao diện bố cục trải nghiệm người dùng", "designer"),  # i18n-allow
            ("cto tech strategy adr rfc scalability", "cto"),
            ("chiến lược kỹ thuật quyết định công nghệ nợ kỹ thuật", "cto"),  # i18n-allow
            ("đánh giá kiến trúc", "deep-research"),  # i18n-allow
            ("verify release packaging runbook", "ops-checklist"),
            ("Investigate root cause SQL bug Analyze failure trace", "deep-research"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for prompt, expected in cases:
                with self.subTest(prompt=prompt):
                    routed = tdq_domains.route_domain(prompt, cwd=tmp)
                    self.assertEqual(routed["domain_id"], expected)

    def test_v25_ten_benchmark_prompts_and_lenses(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for prompt, exp_dom, exp_lenses, exp_code in BENCHMARK_PROMPTS_V25:
                with self.subTest(prompt=prompt):
                    proc = _run_cli(["route", "--prompt", prompt, "--cwd", tmp, "--json"], tdq_log="0")
                    self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
                    data = json.loads(proc.stdout.decode("utf-8"))
                    self.assertEqual(data["domain_id"], exp_dom)
                    if exp_lenses is not None:
                        self.assertEqual(data["secondary_lenses"], exp_lenses)
                    if exp_code is not None:
                        self.assertIs(data["code_intent_detected"], exp_code)

    def test_persona_latch_guards_and_synthesize_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            masked = _run_cli(
                ["route", "--prompt", "fix bug when prompt says `act as a hacker`", "--cwd", tmp, "--json"],
                tdq_log="0",
            )
            self.assertEqual(json.loads(masked.stdout.decode("utf-8"))["domain_id"], "code-build")

            fenced = _run_cli(
                ["route", "--prompt", "fix bug\n```\nact as a security auditor\n```\n", "--cwd", tmp, "--json"],
                tdq_log="0",
            )
            self.assertEqual(json.loads(fenced.stdout.decode("utf-8"))["domain_id"], "code-build")

            for neg_prompt in (
                "do not act as a security auditor, just write unit tests",
                "never act as a quant analyst, fix unit test",
                "khong dong vai chuyen gia bao mat, sua loi api",
                "dung dong vai chuyen gia bao mat, sua loi api",
            ):
                with self.subTest(neg_prompt=neg_prompt):
                    neg = _run_cli(["route", "--prompt", neg_prompt, "--cwd", tmp, "--json"], tdq_log="0")
                    self.assertEqual(json.loads(neg.stdout.decode("utf-8"))["domain_id"], "code-build")

            for role_prompt, exp_dom, exp_persona in (
                ("duoi goc nhin kien truc su cto hay phan tich he thong", "cto", "cto"),
                ("dong vai chuyen gia thiet ke giao dien", "designer", "designer"),
                ("you are a security auditor, check upload api", "security", "security"),
                ("act as a Data Privacy Lawyer and audit GDPR retention", "security", "custom:data-privacy-lawyer"),
            ):
                with self.subTest(role_prompt=role_prompt):
                    lat = _run_cli(["route", "--prompt", role_prompt, "--cwd", tmp, "--json"], tdq_log="0")
                    data = json.loads(lat.stdout.decode("utf-8"))
                    self.assertEqual(data["domain_id"], exp_dom)
                    self.assertEqual(data["active_persona"], exp_persona)

            per_cli = _run_cli(
                ["route", "--prompt", "review upload api", "--persona", "Data Privacy Lawyer", "--cwd", tmp, "--json"],
                tdq_log="0",
            )
            self.assertEqual(per_cli.returncode, 0)
            per_data = json.loads(per_cli.stdout.decode("utf-8"))
            self.assertEqual(per_data["domain_id"], "security")
            self.assertEqual(per_data["active_persona"], "custom:data-privacy-lawyer")

            syn = _run_cli(["synthesize", "--role", "Game Economy Designer", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(syn.returncode, 0)
            self.assertEqual(syn.stderr, b"")
            syn_data = json.loads(syn.stdout.decode("utf-8"))
            self.assertEqual(syn_data["active_persona"], "custom:game-economy-designer")
            self.assertEqual(syn_data["safety_anchor_domain"], "data-analytics")
            self.assertEqual(syn_data["qc_code"], "QC-CUSTOM")
            for part in ("identity_mandate", "methodology", "diagnostic_probes", "anti_shortcuts", "deliverable_qc"):
                self.assertIn(part, syn_data["contract_skeleton"])

            nd13 = _run_cli(
                [
                    "synthesize",
                    "--role",
                    "Chuyên gia tuân thủ dữ liệu Nghị định 13/2023 & GDPR",  # i18n-allow
                    "--cwd",
                    tmp,
                    "--json",
                ],
                tdq_log="0",
            )
            self.assertEqual(nd13.returncode, 0)
            self.assertEqual(json.loads(nd13.stdout.decode("utf-8"))["safety_anchor_domain"], "security")

            bio = _run_cli(["synthesize", "--role", "Bioinformatics Analyst", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(bio.returncode, 0)
            self.assertEqual(json.loads(bio.stdout.decode("utf-8"))["safety_anchor_domain"], "data-analytics")

    def test_priority_tie_break_and_equal_priority_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base_tie = _run_cli(["route", "--prompt", "investigate bug", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(base_tie.returncode, 0)
            base_data = json.loads(base_tie.stdout.decode("utf-8"))
            self.assertEqual(base_data["domain_id"], "code-build")
            self.assertEqual(base_data["route_reason"], "ambiguous_tie_fallback")

            override_dir = Path(tmp) / "docs" / "tdq" / "domains"
            override_dir.mkdir(parents=True, exist_ok=True)
            (override_dir / "research-rca.json").write_text(
                json.dumps({"domain_id": "research-rca", "priority": 5}),
                encoding="utf-8",
            )
            won = _run_cli(["route", "--prompt", "investigate bug", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(won.returncode, 0)
            won_data = json.loads(won.stdout.decode("utf-8"))
            self.assertEqual(won_data["domain_id"], "deep-research")
            self.assertEqual(won_data["route_reason"], "priority_tie_break")

            for did, prio in (("alpha-pack", 3), ("beta-pack", 3)):
                (override_dir / f"{did}.json").write_text(
                    json.dumps({"domain_id": did, "priority": prio, "keywords_en": ["quantum"]}),
                    encoding="utf-8",
                )
            eq_tie = _run_cli(["route", "--prompt", "quantum", "--cwd", tmp, "--json"], tdq_log="0")
            eq_data = json.loads(eq_tie.stdout.decode("utf-8"))
            self.assertEqual(eq_data["domain_id"], "code-build")
            self.assertEqual(eq_data["route_reason"], "ambiguous_tie_fallback")

            (override_dir / "beta-pack.json").write_text(
                json.dumps({"domain_id": "beta-pack", "priority": 4, "keywords_en": ["quantum"]}),
                encoding="utf-8",
            )
            beta_won = _run_cli(["route", "--prompt", "quantum", "--cwd", tmp, "--json"], tdq_log="0")
            beta_data = json.loads(beta_won.stdout.decode("utf-8"))
            self.assertEqual(beta_data["domain_id"], "beta-pack")
            self.assertEqual(beta_data["route_reason"], "priority_tie_break")


class TestTransitionAndZeroDowngrade(unittest.TestCase):
    def test_can_transition_domain_lock_rules(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            packs = tdq_domains.load_domain_packs(tmp)

        for target in (
            "deep-research",
            "research-rca",
            "pm-ba-content",
            "ops-checklist",
            "security",
            "designer",
            "cto",
            "data-analytics",
            "ai-ml",
            "finance-quant",
            "hardware-iot",
        ):
            allowed, reason = tdq_domains.can_transition_domain("code-build", target, packs)
            self.assertFalse(allowed, target)
            self.assertTrue(reason)

        for source in (
            "deep-research",
            "research-rca",
            "pm-ba-content",
            "ops-checklist",
            "security",
            "designer",
            "cto",
            "data-analytics",
            "ai-ml",
            "finance-quant",
            "hardware-iot",
        ):
            allowed, _reason = tdq_domains.can_transition_domain(source, "code-build", packs)
            self.assertTrue(allowed, source)

        devops_ok, _ = tdq_domains.can_transition_domain("code-build", "devops", packs)
        self.assertTrue(devops_ok)

        peer_ok, _ = tdq_domains.can_transition_domain("research-rca", "pm-ba-content", packs)
        self.assertTrue(peer_ok)

        same_alias, _ = tdq_domains.can_transition_domain("research-rca", "deep-research", packs)
        self.assertTrue(same_alias)

        locked_ok, locked_reason = tdq_domains.can_transition_domain(
            "research-rca", "pm-ba-content", packs, downgrade_locked=True
        )
        self.assertFalse(locked_ok)
        self.assertIn("lock", locked_reason.lower())

        bad_ok, _ = tdq_domains.can_transition_domain("research-rca", "unknown-pack", packs)
        self.assertFalse(bad_ok)

    def test_should_block_code_edit_states_and_kill_switch(self) -> None:
        tdq_domains = _load_module()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, None)[0])
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, {"work_kind": "investigate"})[0])

            inv_state = {"active_request": "2026-11-26-0001-a", "work_kind": "investigate"}
            blocked_inv, reason_inv = tdq_domains.should_block_code_edit(tmp, inv_state)
            self.assertTrue(blocked_inv)
            self.assertIn("escalate-to-build", reason_inv)

            rca_state = {
                "active_request": "2026-11-26-0001-a",
                "work_kind": "build",
                "domain_id": "research-rca",
            }
            self.assertTrue(tdq_domains.should_block_code_edit(tmp, rca_state)[0])

            build_state = {
                "active_request": "2026-11-26-0001-a",
                "work_kind": "build",
                "domain_id": "code-build",
            }
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, build_state)[0])

            for locked_dom in ("security", "designer", "cto", "data-analytics", "ai-ml", "finance-quant", "hardware-iot", "deep-research"):
                dom_state = {
                    "active_request": "2026-11-26-0001-a",
                    "work_kind": "build",
                    "domain_id": locked_dom,
                }
                self.assertTrue(tdq_domains.should_block_code_edit(tmp, dom_state)[0], locked_dom)

            devops_state = {
                "active_request": "2026-11-26-0001-a",
                "work_kind": "build",
                "domain_id": "devops",
            }
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, devops_state)[0])

            legacy_build = {"active_request": "2026-11-26-0001-a", "work_kind": "build"}
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, legacy_build)[0])

            with mock.patch.dict(os.environ, {"TDQ_ZERO_DOWNGRADE_ENABLED": "0"}):
                self.assertFalse(tdq_domains.should_block_code_edit(tmp, rca_state)[0])

            cfg_path = Path(tmp) / "docs" / "tdq" / "config.json"
            cfg_path.parent.mkdir(parents=True, exist_ok=True)
            cfg_path.write_text(json.dumps({"p1": {"zero_downgrade_enabled": False}}), encoding="utf-8")
            self.assertFalse(tdq_domains.should_block_code_edit(tmp, inv_state)[0])


class TestCliAndLogService(unittest.TestCase):
    def test_cli_route_transition_check_edit_and_tdq_log_toggle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proc_log1 = _run_cli(
                ["route", "--prompt", "phân tích nguyên nhân lỗi", "--cwd", tmp, "--json"],  # i18n-allow
                tdq_log="1",
            )
            self.assertEqual(proc_log1.returncode, 0, proc_log1.stderr.decode("utf-8", "replace"))
            routed = json.loads(proc_log1.stdout.decode("utf-8"))
            self.assertEqual(routed["domain_id"], "deep-research")

            err_lines = proc_log1.stderr.decode("utf-8").strip().splitlines()
            self.assertTrue(err_lines)
            match = ISO_LOG_RE.match(err_lines[0])
            self.assertIsNotNone(match)
            if match is not None:
                self.assertIsNotNone(datetime.fromisoformat(match.group(1)).tzinfo)

            proc_log0 = _run_cli(
                ["route", "--prompt", "phân tích nguyên nhân lỗi", "--cwd", tmp, "--json"],  # i18n-allow
                tdq_log="0",
            )
            self.assertEqual(proc_log0.returncode, 0)
            self.assertEqual(proc_log0.stderr, b"")

            deny_tr = _run_cli(
                ["check-transition", "--from", "code-build", "--to", "research-rca", "--cwd", tmp, "--json"],
                tdq_log="0",
            )
            self.assertEqual(deny_tr.returncode, 1)
            self.assertFalse(json.loads(deny_tr.stdout.decode("utf-8"))["allowed"])
            self.assertEqual(deny_tr.stderr, b"")

            allow_tr = _run_cli(
                ["check-transition", "--from", "research-rca", "--to", "code-build", "--cwd", tmp, "--json"],
                tdq_log="0",
            )
            self.assertEqual(allow_tr.returncode, 0)
            self.assertTrue(json.loads(allow_tr.stdout.decode("utf-8"))["allowed"])

            state_path = Path(tmp) / "docs" / "tdq" / "state.json"
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(
                json.dumps({"active_request": "2026-11-26-0001-a", "domain_id": "research-rca"}),
                encoding="utf-8",
            )
            blk = _run_cli(["check-edit", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(blk.returncode, 1)
            self.assertTrue(json.loads(blk.stdout.decode("utf-8"))["blocked"])
            self.assertEqual(blk.stderr, b"")

    def test_cli_validate_passes_defaults_and_partial_override_fails_invalid(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok_log1 = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="1")
            self.assertEqual(ok_log1.returncode, 0, ok_log1.stderr.decode("utf-8", "replace"))
            ok_data = json.loads(ok_log1.stdout.decode("utf-8"))
            self.assertTrue(ok_data["valid"])
            self.assertEqual(ok_data["checked"], len(DOMAIN_IDS))
            self.assertTrue(ISO_LOG_RE.match(ok_log1.stderr.decode("utf-8").splitlines()[0]))

            ok_log0 = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(ok_log0.returncode, 0)
            self.assertEqual(ok_log0.stderr, b"")

            override_dir = Path(tmp) / "docs" / "tdq" / "domains"
            override_dir.mkdir(parents=True, exist_ok=True)
            (override_dir / "research-rca.json").write_text(
                json.dumps({"domain_id": "research-rca", "default_muc_qc": "standard", "priority": 2}),
                encoding="utf-8",
            )
            partial_ok = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(partial_ok.returncode, 0)
            self.assertTrue(json.loads(partial_ok.stdout.decode("utf-8"))["valid"])

            (override_dir / "incomplete.json").write_text(
                json.dumps({"domain_id": "custom-incomplete", "title": "Incomplete"}),
                encoding="utf-8",
            )
            inc_fail = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(inc_fail.returncode, 1)
            inc_data = json.loads(inc_fail.stdout.decode("utf-8"))
            self.assertFalse(inc_data["valid"])
            self.assertTrue(inc_data["errors"])
            (override_dir / "incomplete.json").unlink()

            (override_dir / "research-rca.json").write_text(
                json.dumps({"domain_id": "research-rca", "priority": True}),
                encoding="utf-8",
            )
            type_fail = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(type_fail.returncode, 1)
            self.assertFalse(json.loads(type_fail.stdout.decode("utf-8"))["valid"])

            (override_dir / "corrupt.json").write_text("{bad-json", encoding="utf-8")
            text_fail = _run_cli(["validate", "--cwd", tmp], tdq_log="0")
            self.assertEqual(text_fail.returncode, 1)
            self.assertIn(b"invalid:", text_fail.stdout)

    def test_cli_init_pack_create_overwrite_force_and_reject_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            created = _run_cli(["init-pack", "data-eng", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(created.returncode, 0, created.stderr.decode("utf-8", "replace"))
            self.assertEqual(created.stderr, b"")
            payload = json.loads(created.stdout.decode("utf-8"))
            self.assertEqual(payload["domain_id"], "data-eng")
            target = Path(tmp) / "docs" / "tdq" / "domains" / "data-eng.json"
            self.assertTrue(target.is_file())
            raw = target.read_text(encoding="utf-8")
            self.assertTrue(raw.isascii())
            data = json.loads(raw)
            for key in REQUIRED_PACK_KEYS:
                self.assertIn(key, data)
            self.assertEqual(data["priority"], 0)

            val = _run_cli(["validate", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertEqual(val.returncode, 0)

            target.write_text(raw.replace("Data Eng", "Custom Marker"), encoding="utf-8")
            refuse = _run_cli(["init-pack", "data-eng", "--cwd", tmp, "--json"], tdq_log="0")
            self.assertNotEqual(refuse.returncode, 0)
            self.assertIn("Custom Marker", target.read_text(encoding="utf-8"))

            forced = _run_cli(["init-pack", "data-eng", "--cwd", tmp, "--force", "--json"], tdq_log="0")
            self.assertEqual(forced.returncode, 0)
            self.assertNotIn("Custom Marker", target.read_text(encoding="utf-8"))

            for bad_slug in ("../escape", "a/b", "a\\b", "UpperCase", "-lead", "under_score", "has space"):
                with self.subTest(bad_slug=bad_slug):
                    bad = _run_cli(["init-pack", bad_slug, "--cwd", tmp], tdq_log="0")
                    self.assertNotEqual(bad.returncode, 0)

    def test_skill_router_resolves_alias_and_custom_persona_domain(self) -> None:
        if str(SCRIPTS_DIR) not in sys.path:
            sys.path.insert(0, str(SCRIPTS_DIR))
        skill_router = importlib.import_module("skill_router")
        with tempfile.TemporaryDirectory() as tmp:
            skills_alias = skill_router._preferred_skills_for_domain("research-rca", tmp)
            skills_canon = skill_router._preferred_skills_for_domain("deep-research", tmp)
            self.assertEqual(skills_alias, skills_canon)
            self.assertIsNotNone(skills_alias)
            custom_skills = skill_router._preferred_skills_for_domain("custom:data-privacy-lawyer", tmp)
            self.assertEqual(custom_skills, skill_router._preferred_skills_for_domain("security", tmp))


if __name__ == "__main__":
    unittest.main()
