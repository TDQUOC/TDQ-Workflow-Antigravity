"""Contract tests for TDQ Swarm documentation, strict opt-in gates, budget, and mirror parity."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / "plugins" / "tdq-workflow-agy"
PLUGIN_SKILLS = PLUGIN / "skills"
ROOT_SKILLS = ROOT / "skills"
I18N_CHECK = ROOT / "scripts" / "i18n_check.py"

FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n(.*)$", re.DOTALL)


def _read_utf8(path: Path) -> str:
    """Read a UTF-8 text file and normalize line endings to LF."""
    assert path.is_file(), f"Missing required file: {path}"
    return path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8")


def _sha256_lf(path: Path) -> str:
    """Return SHA-256 hex digest of LF-normalized file bytes."""
    normalized = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(normalized).hexdigest()


def _extract_frontmatter_field(path: Path, field: str) -> str:
    """Return single-line YAML frontmatter value for `field`."""
    match = FRONTMATTER_RE.match(_read_utf8(path))
    assert match, f"Missing YAML frontmatter in {path}"
    for line in match.group(1).splitlines():
        if line.startswith(f"{field}:"):
            return line.split(":", 1)[1].strip()
    return ""


def _assert_contains_all(text: str, markers: tuple[str, ...], context: str) -> None:
    """Assert every required behavioral marker appears in `text`."""
    missing = [marker for marker in markers if marker not in text]
    assert not missing, f"{context} missing required markers: {missing}"


def _relative_skill_files(base_dir: Path) -> dict[str, Path]:
    """Map POSIX relative paths to files under a `skills/` root."""
    assert base_dir.is_dir(), f"Missing skills directory: {base_dir}"
    files: dict[str, Path] = {}
    for path in sorted(base_dir.rglob("*")):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        files[path.relative_to(base_dir).as_posix()] = path
    return files


def test_swarm_orchestration_doc_exists_size_budget_and_i18n_clean() -> None:
    """`swarm-orchestration.md` exists in both trees, stays <24 KB, and passes i18n_check."""
    plugin_doc = PLUGIN_SKILLS / "tdq-deep" / "references" / "swarm-orchestration.md"
    root_doc = ROOT_SKILLS / "tdq-deep" / "references" / "swarm-orchestration.md"
    assert plugin_doc.is_file(), f"Missing {plugin_doc}"
    assert root_doc.is_file(), f"Missing {root_doc}"

    for doc in (plugin_doc, root_doc):
        lf_bytes = doc.read_bytes().replace(b"\r\n", b"\n")
        assert len(lf_bytes) < 24_000, f"{doc} exceeds 24,000 B: {len(lf_bytes)} B"

    env = dict(os.environ)
    env["TDQ_LOG"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    kwargs: dict[str, object] = {
        "cwd": str(ROOT),
        "env": env,
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "timeout": 20,
        "check": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

    proc = subprocess.run(
        [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(I18N_CHECK),
            "--json",
            str(plugin_doc),
            str(root_doc),
        ],
        **kwargs,
    )
    assert proc.returncode == 0, f"i18n_check failed: {proc.stdout}\n{proc.stderr}"
    payload = json.loads(proc.stdout)
    assert payload["scanned"] == 2
    assert payload["findings"] == [], f"Unexpected Vietnamese lines: {payload['findings']}"


def test_swarm_orchestration_documents_all_eight_patterns_and_strict_opt_in() -> None:
    """`swarm-orchestration.md` covers all 8 Swarm patterns and strict opt-in contract."""
    text = _read_utf8(PLUGIN_SKILLS / "tdq-deep" / "references" / "swarm-orchestration.md")

    # Strict opt-in + schema v6 compatibility
    _assert_contains_all(
        text,
        (
            "strictly opt-in",
            "Never call `swarm` tools",
            "ask_question",
            "swarm.ask_on_open == true",
            "Fast Path (`<= 2` files / `<= 30` LOC)",
            "## Hỏi đáp",  # i18n-allow: canonical TDQ Brief section heading
            'implement_mode = "subagent"',
            "VALID_MODES",
            'implement_mode == "subagent"',
        ),
        "swarm-orchestration.md strict opt-in contract",
    )

    # Pattern 1: coordinator delegates + zero-poll swarm_wait
    _assert_contains_all(
        text,
        ("Pattern 1", "swarm_wait{since}", "never poll `read_board`", "mentions_only: true"),
        "swarm-orchestration.md Pattern 1",
    )

    # Pattern 2: #seq board references
    _assert_contains_all(
        text,
        ("Pattern 2", "`#seq`", "read_board{seqs:"),
        "swarm-orchestration.md Pattern 2",
    )

    # Pattern 3: @name doorbell & author <-> verifier peer-to-peer handoffs
    _assert_contains_all(
        text,
        (
            "Pattern 3",
            "`@name`",
            "wakeup doorbell",
            "`author <-> verifier`",
            "0 file overlap",
            "Tag `@coordinator` only",
        ),
        "swarm-orchestration.md Pattern 3",
    )

    # Pattern 4: warm fork + tasks/n shards
    _assert_contains_all(
        text,
        ("Pattern 4", 'fork:"<member>"', 'fork:"coordinator"', "tasks:", "n: <count>"),
        "swarm-orchestration.md Pattern 4",
    )

    # Pattern 5: in-place model switch
    _assert_contains_all(
        text,
        (
            "Pattern 5",
            'swarm{action:"model", name:"<worker>", model:"<model-id>"}',
            "**Never** `kill` + `add`",
            "[quota]",
        ),
        "swarm-orchestration.md Pattern 5",
    )

    # Pattern 6: role-based model config (aligned with tdq-config.json)
    cfg = json.loads(_read_utf8(PLUGIN / "tdq-config.json"))
    role_models = cfg["swarm"]["role_models"]
    _assert_contains_all(
        text,
        (
            "Pattern 6",
            "`tdq-config.json` `swarm.role_models`",
            "tdq config show --json",
            role_models["worker"],
            role_models["worker_complex"],
            "`inherit`",
            "## Phân bổ Model & Effort",  # i18n-allow: canonical TDQ Plan section heading
        ),
        "swarm-orchestration.md Pattern 6",
    )
    for role_key in role_models:
        assert f"`{role_key}`" in text, f"Missing role_models key `{role_key}` in swarm-orchestration.md"

    # Pattern 7: workspace branch vs inherit + untracked docs/tdq/ caveat
    _assert_contains_all(
        text,
        (
            "Pattern 7",
            '`"branch"` (**never** `"share"`)',
            '`"inherit"`',
            "Untracked `docs/tdq/` caveat",
            "`docs/tdq/state.json`",
            "self-contained",
            "before calling `kill`",
        ),
        "swarm-orchestration.md Pattern 7",
    )

    # Pattern 8: plan.json + Screenshot + [TDQ:APPROVE] + [done] + Swarm UI link
    _assert_contains_all(
        text,
        (
            "Pattern 8",
            "swarm_pane",
            "plan.json",
            "[TDQ:APPROVE]",
            "Screenshot:",
            "swarm_monitor",
            "swarm_narrator",
            "[done] <summary>",
            "[Open the Swarm UI](sidecar://swarm/swarm_board/?auto_open=false)",
        ),
        "swarm-orchestration.md Pattern 8",
    )


def test_opt_in_swarm_rules_and_cross_references_across_docs() -> None:
    """Rules, skills, templates, and QC reference enforce consistent opt-in Swarm gates."""
    domain_rule = _read_utf8(PLUGIN / "rules" / "domain-deep-workflow.md")
    _assert_contains_all(
        domain_rule,
        (
            "Opt-In Antigravity Swarm Prompt",
            "`analyze` (`full`)",
            "excludes `quick`",
            "`swarm.ask_on_open` is `true`",
            "NEVER ask on Fast Path `<= 2` files / `<= 30` LOC",
            "skip if `/swarm` was already invoked",
            "if declined, NEVER call any `swarm` tool",
            "tdq-deep/references/swarm-orchestration.md",
        ),
        "domain-deep-workflow.md",
    )

    deep_skill = _read_utf8(PLUGIN_SKILLS / "tdq-deep" / "SKILL.md")
    _assert_contains_all(
        deep_skill,
        (
            "Opt-In Antigravity Swarm",
            "references/swarm-orchestration.md",
            "`full` lane only",
            "never Fast Path `<= 2` files / `<= 30` LOC",
            "swarm.ask_on_open",
            "/swarm",
            "ask_question",
            "otherwise never call `swarm` tools",
        ),
        "tdq-deep/SKILL.md",
    )

    cfg_swarm = json.loads(_read_utf8(PLUGIN / "tdq-config.json"))["swarm"]
    assert cfg_swarm["ask_lanes"] == ["full"], f"Unexpected swarm.ask_lanes: {cfg_swarm['ask_lanes']}"

    interview = _read_utf8(PLUGIN_SKILLS / "tdq-deep" / "references" / "interview.md")
    _assert_contains_all(
        interview,
        (
            "### Opt-In Antigravity Swarm Trigger",
            "tdq config show --json",
            "swarm.ask_on_open",
            "swarm.ask_lanes",
            "ZERO trigger on Fast Path (`<= 2` files / `<= 30` LOC)",
            "if `/swarm` was already invoked",
            "ask_question",
            "references/swarm-orchestration.md",
            "swarm.role_models",
            'implement_mode = "subagent"',
            "NEVER call any `swarm` action unprompted",
            "## Hỏi đáp",  # i18n-allow: canonical TDQ Brief section heading
        ),
        "interview.md",
    )

    build_quality = _read_utf8(PLUGIN_SKILLS / "tdq-deep" / "references" / "build-quality.md")
    _assert_contains_all(
        build_quality,
        (
            "Opted-in Antigravity Swarm Sessions",
            "references/swarm-orchestration.md",
            'implement_mode = "subagent"',
            'workspace:"branch"',
            "`#seq`",
            "`author <-> verifier`",
            'workspace:"inherit"',
            'swarm{action:"kill"}',
            "tdq team sweep --clean",
            "phase=qc",
        ),
        "build-quality.md",
    )

    governance = _read_utf8(PLUGIN_SKILLS / "tdq-deep" / "references" / "governance-addons.md")
    _assert_contains_all(
        governance,
        (
            "swarm.ask_on_open",
            "swarm.role_models",
            "`swarm` Model + Effort IDs",
            "gemini-3.8-flash-{low,medium,high}",
            "gemini-4-hydrogen-{low,medium,high,xhigh}",
            "gemini-4-neon-{low,medium,high,xhigh}",
            "gemini-4-carbon-{low,medium,high}",
            "Opted-in Swarm Defaults",
            "references/swarm-orchestration.md",
        ),
        "governance-addons.md",
    )

    plan_skill = _read_utf8(PLUGIN_SKILLS / "tdq-plan" / "SKILL.md")
    plan_lines = plan_skill.splitlines()
    assert len(plan_lines) <= 132, f"tdq-plan/SKILL.md exceeded 132 lines: {len(plan_lines)}"
    _assert_contains_all(
        plan_skill,
        (
            "Swarm opt-in",
            "## Phân bổ Model & Effort",  # i18n-allow: canonical TDQ Plan section heading
            "tdq config show --json",
            "swarm.role_models",
            "--mode subagent",
            "[swarm-orchestration.md](../tdq-deep/references/swarm-orchestration.md)",
        ),
        "tdq-plan/SKILL.md",
    )

    plan_template = _read_utf8(PLUGIN_SKILLS / "tdq-plan" / "references" / "plan-template.md")
    _assert_contains_all(
        plan_template,
        (
            "## Phân bổ Model & Effort",  # i18n-allow: canonical TDQ Plan section heading
            "Swarm",
            "swarm.role_models",
            "gemini-4-hydrogen-*",
        ),
        "plan-template.md",
    )

    qc_doc = _read_utf8(PLUGIN_SKILLS / "tdq-qc-report" / "references" / "qc.md")
    _assert_contains_all(
        qc_doc,
        (
            "Swarm QC",
            "swarm.role_models",
            "`inherit`",
            "tdq team sweep --clean",
            "phase=qc",
            "[done]",
        ),
        "qc.md",
    )


def test_plugin_and_root_skills_mirror_parity_lf_normalized() -> None:
    """All files under `plugins/tdq-workflow-agy/skills/` match `skills/` with LF-normalized SHA-256."""
    plugin_files = _relative_skill_files(PLUGIN_SKILLS)
    root_files = _relative_skill_files(ROOT_SKILLS)

    assert len(plugin_files) > 0
    assert set(plugin_files) == set(root_files), (
        f"Skill tree mismatch — only in plugin: {sorted(set(plugin_files) - set(root_files))}, "
        f"only in root: {sorted(set(root_files) - set(plugin_files))}"
    )

    drifted = [
        rel
        for rel in sorted(plugin_files)
        if _sha256_lf(plugin_files[rel]) != _sha256_lf(root_files[rel])
    ]
    assert not drifted, f"LF-normalized SHA-256 drift detected in skills mirror: {drifted}"


def test_agents_md_exact_bytes_and_always_on_prompt_budget() -> None:
    """`AGENTS.md` remains <= 2,500 B, Swarm-free, and total always-on prompt <= 5,000 B."""
    agents_md = PLUGIN / "rules" / "AGENTS.md"
    agents_bytes = agents_md.read_bytes().replace(b"\r\n", b"\n")
    assert len(agents_bytes) <= 2500, f"AGENTS.md exceeds 2,500 B: {len(agents_bytes)} B"
    assert "swarm" not in agents_bytes.decode("utf-8").lower()

    skill_dirs = sorted(p for p in PLUGIN_SKILLS.iterdir() if p.is_dir())
    skill_desc_bytes = sum(
        len(_extract_frontmatter_field(d / "SKILL.md", "description").encode("utf-8"))
        for d in skill_dirs
    )
    agent_files = sorted((PLUGIN / "agents").glob("*.md"))
    agent_desc_bytes = sum(
        len(_extract_frontmatter_field(f, "description").encode("utf-8"))
        for f in agent_files
    )
    total_bytes = len(agents_bytes) + skill_desc_bytes + agent_desc_bytes
    assert total_bytes <= 5000, (
        f"Always-on prompt budget exceeded: {total_bytes} B "
        f"(AGENTS={len(agents_bytes)}, skills={skill_desc_bytes}, agents={agent_desc_bytes})"
    )
