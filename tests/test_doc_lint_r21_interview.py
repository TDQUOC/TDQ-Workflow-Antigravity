"""Unit and integration tests for Plain-Chat Interview 2.0: R21, R19 cross-check, state gates, memory guard, config, and probes."""

from __future__ import annotations

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

doc_lint = importlib.import_module("doc_lint")
tdq_config = importlib.import_module("tdq_config")
tdq_domains = importlib.import_module("tdq_domains")
tdq_memory = importlib.import_module("tdq_memory")


def _run_py(script: str, args: list[str], cwd: Path, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_RUST_CLI"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["TDQ_PROJECT_DIR"] = str(cwd)
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPTS / script), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=25,
        check=False,
    )


def _valid_brief_text(with_skip: str | None = None, risks: int = 2, meta_only_qa: bool = False) -> str:
    lines = ["# BRIEF — Interview 2.0 Test"]
    if with_skip:
        lines.append(with_skip)
    lines.extend([
        "",
        "## Nguyên văn",  # i18n-allow
        "Redesign checkout webhooks with idempotent retries and plain-chat discovery.",
        "",
        "### Phạm vi đã chốt",  # i18n-allow
        "- Enforce idempotency key table on webhook ingestion with exponential backoff.",
        "",
        "### Giả định & Bẫy",  # i18n-allow
    ])
    for i in range(1, risks + 1):
        lines.append(f"- Risk {i}: duplicate webhook payload can double-charge without unique index.")
    if not with_skip:
        lines.extend(["", "## Hỏi đáp"])  # i18n-allow
        if meta_only_qa:
            lines.append("- Q1: What muc_qc level and swarm mode do you prefer? -> full, no swarm.")
        else:
            lines.append("- Q1: Retain webhook events for 30 days or 90 days? -> 90 days with TTL archival.")
    lines.append("")
    return "\n".join(lines)


def _spec_with_interview(slug: str, brief_rel: str, interview_val: str = "CÓ") -> str:  # i18n-allow
    return "\n".join([
        f"# SPEC — {slug}",
        "",
        f"Ngày: 2026-12-13 · Brief: {brief_rel} · Lane: full",  # i18n-allow
        "Work kind: build",
        "Soul: chất lượng > runtime > context cost · luật gốc: skills/tdq-deep/references/soul.md",  # i18n-allow
        "",
        "> **Tóm tắt dễ hiểu:** Đặc tả kiểm thử cổng kiểm chéo giữa đặc tả và bản tóm tắt phỏng vấn.",  # i18n-allow
        "",
        "## 1. Mục tiêu & phạm vi",  # i18n-allow
        "- Đảm bảo phỏng vấn xác thực trước khi viết đặc tả.",  # i18n-allow
        "",
        "## 1b. Lộ trình",  # i18n-allow
        "| Bước | Chạy? | Vì sao |",  # i18n-allow
        "|---|---|---|",
        f"| Research | CÓ | Checked webhook code |",  # i18n-allow
        f"| Interview | {interview_val} | Settled retention window and retry bounds |",
        "",
        "## 7. Câu hỏi còn mở",  # i18n-allow
        "Không có.",  # i18n-allow
        "",
    ])


def test_r21_fails_5_line_stub_and_meta_only_qa_for_new_slugs(tmp_path: Path) -> None:
    brief_dir = tmp_path / "docs" / "tdq" / "brief"
    brief_dir.mkdir(parents=True)
    stub = brief_dir / "2026-12-13-1000-stub.md"
    stub.write_text("# Brief\n## Nguyên văn\nShort.\n", encoding="utf-8")  # i18n-allow
    res = _run_py("doc_lint.py", [str(stub)], tmp_path)
    assert res.returncode == 1 and "[R21]" in res.stdout

    meta_brief = brief_dir / "2026-12-13-1001-meta-only.md"
    meta_brief.write_text(_valid_brief_text(risks=2, meta_only_qa=True), encoding="utf-8")
    res_meta = _run_py("doc_lint.py", [str(meta_brief)], tmp_path)
    assert res_meta.returncode == 1 and "[R21]" in res_meta.stdout

    good_brief = brief_dir / "2026-12-13-1002-good.md"
    good_brief.write_text(_valid_brief_text(risks=1, meta_only_qa=False), encoding="utf-8")
    res_ok = _run_py("doc_lint.py", [str(good_brief)], tmp_path)
    assert res_ok.returncode == 0, res_ok.stdout


def test_r21_verified_exemption_requires_two_risks_and_20_char_reason(tmp_path: Path) -> None:
    brief_dir = tmp_path / "docs" / "tdq" / "brief"
    brief_dir.mkdir(parents=True)
    ok_tag = "<!-- interview-skip: prd — User provided complete 500-line specification with zero unknowns -->"
    short_tag = "<!-- interview-skip: prd — too short -->"

    one_risk = brief_dir / "2026-12-13-1010-skip-1risk.md"
    one_risk.write_text(_valid_brief_text(with_skip=ok_tag, risks=1), encoding="utf-8")
    assert _run_py("doc_lint.py", [str(one_risk)], tmp_path).returncode == 1

    short_reason = brief_dir / "2026-12-13-1011-skip-short.md"
    short_reason.write_text(_valid_brief_text(with_skip=short_tag, risks=2), encoding="utf-8")
    assert _run_py("doc_lint.py", [str(short_reason)], tmp_path).returncode == 1

    valid_skip = brief_dir / "2026-12-13-1012-skip-valid.md"
    valid_skip.write_text(_valid_brief_text(with_skip=ok_tag, risks=2), encoding="utf-8")
    res = _run_py("doc_lint.py", [str(valid_skip)], tmp_path)
    assert res.returncode == 0, res.stdout


def test_r21_zero_false_positives_on_all_historical_repo_briefs() -> None:
    brief_dir = ROOT / "docs" / "tdq" / "brief"
    briefs = sorted(brief_dir.glob("*.md"))
    assert len(briefs) >= 268
    violations: list[str] = []
    for bp in briefs:
        lines = bp.read_text(encoding="utf-8", errors="replace").splitlines()
        errs = doc_lint.r21_loi(lines, str(bp), enforce_always=False)
        for ln, msg in errs:
            violations.append(f"{bp.name}:{ln}: {msg}")
    assert violations == [], f"Unexpected R21 violations on repo briefs: {violations[:10]}"


def test_r19_spec_crosscheck_validates_linked_brief_for_new_slugs(tmp_path: Path) -> None:
    slug = "2026-12-13-1020-spec-xcheck"
    brief_rel = f"docs/tdq/brief/{slug}.md"
    spec_path = tmp_path / "docs" / "tdq" / "spec" / f"{slug}.md"
    brief_path = tmp_path / brief_rel
    spec_path.parent.mkdir(parents=True)
    brief_path.parent.mkdir(parents=True)

    spec_path.write_text(_spec_with_interview(slug, brief_rel, "CÓ"), encoding="utf-8")  # i18n-allow
    # Missing brief -> R19 fails
    assert doc_lint.r19_loi(spec_path.read_text(encoding="utf-8").splitlines(), str(spec_path))

    # Skip brief contradicts Interview | CÓ -> R19 fails
    skip_tag = "<!-- interview-skip: prd — User provided complete 500-line specification with zero unknowns -->"
    brief_path.write_text(_valid_brief_text(with_skip=skip_tag, risks=2), encoding="utf-8")
    errs_skip = doc_lint.r19_loi(spec_path.read_text(encoding="utf-8").splitlines(), str(spec_path))
    assert any("interview-skip" in msg for _, msg in errs_skip), errs_skip

    # Substantive R21 brief matches Interview | CÓ -> R19 passes
    brief_path.write_text(_valid_brief_text(risks=2), encoding="utf-8")
    errs_ok = doc_lint.r19_loi(spec_path.read_text(encoding="utf-8").splitlines(), str(spec_path))
    assert errs_ok == [], errs_ok


def test_state_init_brief_gate_full_and_quick_and_legacy_preservation(tmp_path: Path) -> None:
    # 1. Legacy slug (< R21_MOC) bypasses R21 & disk check cleanly
    old_slug = "2026-12-01-0900-legacy-ok"
    assert _run_py("tdq_state.py", ["init", old_slug, "full"], tmp_path).returncode == 0
    assert _run_py("tdq_state.py", ["set", "brief_file=docs/tdq/brief/missing.md", "phase=spec"], tmp_path).returncode == 0

    # 2. New full slug (>= R21_MOC): init opens analyze, brief_file checks disk, set phase=spec requires R21 + chat turns
    slug = "2026-12-13-1100-full-gate"
    init_res = _run_py("tdq_state.py", ["init", slug, "full", "--json"], tmp_path)
    assert init_res.returncode == 0 and json.loads(init_res.stdout)["phase"] == "analyze"

    brief_rel = f"docs/tdq/brief/{slug}.md"
    assert _run_py("tdq_state.py", ["set", f"brief_file={brief_rel}"], tmp_path).returncode == 1

    brief_path = tmp_path / brief_rel
    brief_path.parent.mkdir(parents=True, exist_ok=True)
    brief_path.write_text(_valid_brief_text(risks=2), encoding="utf-8")
    assert _run_py("tdq_state.py", ["set", f"brief_file={brief_rel}"], tmp_path).returncode == 0
    # 0 chat turns -> blocked
    assert _run_py("tdq_state.py", ["set", "phase=spec"], tmp_path).returncode == 1

    # Seed analyze_chat_turns=1 -> passes
    rt_dir = tmp_path / "docs" / "tdq" / ".tdq-runtime"
    rt_dir.mkdir(parents=True, exist_ok=True)
    (rt_dir / "turn-meta-s1.json").write_text(
        json.dumps({"analyze_request_slug": slug, "analyze_chat_turns": 1, "analyze_chat_wait_sec": 9.0}),
        encoding="utf-8",
    )
    assert _run_py("tdq_state.py", ["set", "phase=spec"], tmp_path).returncode == 0

    # 3. Quick lane verified exemption via --no-ask-reason
    q_slug = "2026-12-13-1110-quick-skip"
    assert _run_py("tdq_state.py", ["init", q_slug, "quick"], tmp_path).returncode == 0
    q_brief_rel = f"docs/tdq/brief/{q_slug}.md"
    q_plan_path = tmp_path / "docs" / "tdq" / "plan" / f"{q_slug}.md"
    q_plan_path.parent.mkdir(parents=True, exist_ok=True)
    q_plan_path.write_text(
        "# Quick\n\n## Phân bổ Model & Effort\n- implement: m\n- qc: m\n- report: m\n\n"  # i18n-allow
        "## P1\n- [ ] **T1** (e5m) Work — Test: `pytest`\n"
        "  - Req: §1 · Ngoài phạm vi: keep\n  - Chạm: `a.py`\n  - Neo & Công cụ: Edit `a.py`\n"  # i18n-allow
        "  - Trước → Sau: a → b\n  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok\n"  # i18n-allow
        "  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert ok`\n",  # i18n-allow
        encoding="utf-8",
    )
    skip_tag = "<!-- interview-skip: deterministic — Spec is fixed by external RFC schema with zero open choices -->"
    (tmp_path / q_brief_rel).write_text(_valid_brief_text(with_skip=skip_tag, risks=2), encoding="utf-8")
    assert _run_py("tdq_state.py", ["set", f"brief_file={q_brief_rel}"], tmp_path).returncode == 0
    assert _run_py("tdq_state.py", ["approve", "quick", "--by", "go"], tmp_path).returncode == 1
    assert _run_py("tdq_state.py", ["approve", "quick", "--by", "go", "--no-ask-reason", "prd"], tmp_path).returncode == 1
    assert _run_py("tdq_state.py", ["approve", "quick", "--by", "go", "--no-ask-reason", "deterministic"], tmp_path).returncode == 0


def test_memory_harvest_skips_exempt_or_stub_briefs_and_keeps_valid_briefs(tmp_path: Path) -> None:
    brief_dir = tmp_path / "docs" / "tdq" / "brief"
    brief_dir.mkdir(parents=True)
    skip_slug = "2026-12-13-1200-skip-mem"
    skip_tag = "<!-- interview-skip: prd — User pasted complete PRD document without discovery questions -->"
    (brief_dir / f"{skip_slug}.md").write_text(_valid_brief_text(with_skip=skip_tag, risks=2), encoding="utf-8")
    res_skip = tdq_memory.harvest_settled_request(tmp_path, skip_slug)
    assert res_skip["harvested"] == 0

    good_slug = "2026-12-13-1201-good-mem"
    (brief_dir / f"{good_slug}.md").write_text(_valid_brief_text(risks=2), encoding="utf-8")
    res_good = tdq_memory.harvest_settled_request(tmp_path, good_slug)
    assert res_good["harvested"] >= 1


def test_interview_config_precedence_and_domain_probes_runtime_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TDQ_DISABLE_ASK_QUESTION_UI", raising=False)
    default_iv = tdq_config.resolve_interview_config(cwd=tmp_path)
    assert default_iv["disable_ask_question_ui"] is True
    assert default_iv["channel"] == "plain_chat"
    assert default_iv["question_ui_mode"] == "widget_plus_markdown"
    assert default_iv["option_include_example"] is True

    cfg_path = tmp_path / "docs" / "tdq" / "config.json"
    cfg_path.parent.mkdir(parents=True)
    cfg_path.write_text(json.dumps({"interview": {"disable_ask_question_ui": False}}), encoding="utf-8")
    assert tdq_config.resolve_interview_config(cwd=tmp_path)["disable_ask_question_ui"] is False

    monkeypatch.setenv("TDQ_DISABLE_ASK_QUESTION_UI", "1")
    assert tdq_config.resolve_interview_config(cwd=tmp_path)["disable_ask_question_ui"] is True
    monkeypatch.setenv("TDQ_DISABLE_ASK_QUESTION_UI", "0")
    assert tdq_config.resolve_interview_config(cwd=tmp_path)["disable_ask_question_ui"] is False

    # Domain routing writes <= 3 probes into .tdq-runtime/domain-probes.json without touching state.json
    res = _run_py("tdq_domains.py", ["route", "--prompt", "Audit OWASP auth security"], tmp_path)
    assert res.returncode == 0 and "Probes:" in res.stdout
    probes_path = tmp_path / "docs" / "tdq" / ".tdq-runtime" / "domain-probes.json"
    assert probes_path.is_file()
    payload: dict[str, Any] = json.loads(probes_path.read_text(encoding="utf-8"))
    assert payload["domain_id"] == "security"
    assert 1 <= len(payload["probes"]) <= 3
    assert not (tmp_path / "docs" / "tdq" / "state.json").exists()

    # Custom persona propagates routed active_persona into domain-probes.json (Python/Rust parity)
    res_p = _run_py("tdq_domains.py", ["route", "--prompt", "Audit OWASP auth security", "--persona", "AppSec Lead"], tmp_path)
    assert res_p.returncode == 0
    payload_p: dict[str, Any] = json.loads(probes_path.read_text(encoding="utf-8"))
    assert payload_p["active_persona"] == "custom:appsec-lead", payload_p


def test_r21_red_team_allow_bypass_fence_narrative_replay_and_bool_turns(tmp_path: Path) -> None:
    """Red-team hardening: block allow-R21 waiver at gates/memory, fenced/prose/meta Q&A, old-brief replay, and bool turns."""
    slug = "2026-12-13-1950-redteam"
    brief_dir = tmp_path / "docs" / "tdq" / "brief"
    brief_dir.mkdir(parents=True)
    rt_dir = tmp_path / "docs" / "tdq" / ".tdq-runtime"
    rt_dir.mkdir(parents=True)

    # 1. Line-1 `<!-- doc-lint: allow R21 -->` stub cannot bypass enforce_always, state gate, R19, or memory harvest
    allow_stub = "<!-- doc-lint: allow R21: attempted bypass -->\n# Brief\n## Nguyên văn\nShort.\n"  # i18n-allow
    stub_path = brief_dir / f"{slug}.md"
    stub_path.write_text(allow_stub, encoding="utf-8")
    assert doc_lint.r21_loi(allow_stub.splitlines(), str(stub_path), enforce_always=False) == []
    assert doc_lint.r21_loi(allow_stub.splitlines(), str(stub_path), enforce_always=True) != []
    assert tdq_memory.harvest_settled_request(tmp_path, slug)["harvested"] == 0

    # 2. Fenced code block, narrative-only prose, and workflow/spec meta Q&A all fail R21
    base = "# Brief\n## Nguyên văn\nRedesign plain chat discovery workflow.\n### Phạm vi đã chốt\n- Block ask_question UI globally via Rust hook.\n### Giả định & Bẫy\n- Risk one: legacy slugs must stay green.\n## Hỏi đáp\n"  # i18n-allow
    for bad_qa in (
        "```markdown\n- Q1: Fake fenced question? -> Fake answer\n```\n",
        "- Plain narrative background note with no question or settled decision.\n",
        "- Q1: Which workflow mode and swarm branch for this spec? -> main\n",
    ):
        assert doc_lint.r21_loi((base + bad_qa).splitlines(), str(stub_path), enforce_always=True) != [], bad_qa

    # 3. Old-Brief replay from another slug is blocked at both set brief_file and set phase=spec
    assert _run_py("tdq_state.py", ["init", slug, "full"], tmp_path).returncode == 0
    old_brief_rel = "docs/tdq/brief/2026-11-01-0900-old-valid.md"
    (tmp_path / old_brief_rel).write_text(_valid_brief_text(risks=2), encoding="utf-8")
    assert _run_py("tdq_state.py", ["set", f"brief_file={old_brief_rel}"], tmp_path).returncode == 1

    # 4. allow-R21 stub registered for own slug still blocked at set phase=spec even with turns=1
    (rt_dir / "turn-meta-rt.json").write_text(
        json.dumps({"analyze_request_slug": slug, "analyze_chat_turns": 1}),
        encoding="utf-8",
    )
    assert _run_py("tdq_state.py", ["set", f"brief_file=docs/tdq/brief/{slug}.md"], tmp_path).returncode == 0
    assert _run_py("tdq_state.py", ["set", "phase=spec"], tmp_path).returncode == 1

    # 5. Boolean `analyze_chat_turns: true` is ignored (does not count as 1 turn)
    stub_path.write_text(_valid_brief_text(risks=2), encoding="utf-8")
    (rt_dir / "turn-meta-rt.json").write_text(
        json.dumps({"analyze_request_slug": slug, "analyze_chat_turns": True}),
        encoding="utf-8",
    )
    assert _run_py("tdq_state.py", ["set", "phase=spec"], tmp_path).returncode == 1


def test_grounded_recommendation_contract_in_skills_and_eval_corpus() -> None:
    """Plain-Chat Interview 2.0 requires Grounded Recommendation (badge + why + switch-if + safe default)."""
    skill_md = (ROOT / "skills" / "tdq-deep" / "SKILL.md").read_text(encoding="utf-8")
    interview_md = (ROOT / "skills" / "tdq-deep" / "references" / "interview.md").read_text(encoding="utf-8")
    assert len(skill_md.splitlines()) <= 100
    assert "Grounded Recommendation" in skill_md
    assert "NO automatic `(Recommended)` bias" not in skill_md
    assert "Grounded Recommendation" in interview_md
    assert "Do NOT attach automatic `(Recommended)` bias" not in interview_md
    assert "Vì sao đề xuất" in interview_md  # i18n-allow
    assert "Chỉ chọn" in interview_md  # i18n-allow
    assert "Mặc định an toàn" in interview_md  # i18n-allow

    corpus = json.loads((ROOT / "evals" / "skill-quality" / "corpus.json").read_text(encoding="utf-8"))
    eval_cases = [
        c
        for split_cases in corpus["splits"].values()
        for c in split_cases
        if c.get("target_skill") == "tdq-deep"
    ]
    assert eval_cases
    oracles = [c.get("oracle", {}) for c in eval_cases]
    assert any("grounded_recommendation_with_rationale" in o.get("required_checks", []) for o in oracles)
    assert any("unjustified_recommend_without_why" in o.get("forbidden_actions", []) for o in oracles)
    assert not any("auto_recommend_hard_tradeoff" in o.get("forbidden_actions", []) for o in oracles)


