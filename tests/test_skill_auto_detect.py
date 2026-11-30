"""Tests for Antigravity 4-root discovery and weighted --match auto-detection (T1.3)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "plugins" / "tdq-workflow-agy" / "scripts"
SCRIPT_PATH = SCRIPTS_DIR / "skill_inventory.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import importlib.util as _importlib_util

_spec = _importlib_util.spec_from_file_location("skill_inventory", SCRIPT_PATH)
assert _spec and _spec.loader
skill_inventory = _importlib_util.module_from_spec(_spec)
sys.modules["skill_inventory"] = skill_inventory
_prev_dont_write_bytecode = sys.dont_write_bytecode
sys.dont_write_bytecode = True
try:
    _spec.loader.exec_module(skill_inventory)
finally:
    sys.dont_write_bytecode = _prev_dont_write_bytecode

ISO_TS_RE = re.compile(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d")


def _write_skill(
    root: Path,
    skill_dir: str,
    frontmatter: str,
    body: str = "# Instructions\nFollow steps.\n",
) -> Path:
    path = root / skill_dir / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{frontmatter.strip()}\n---\n\n{body}", encoding="utf-8")
    return path


def _seed_builtin_skills(home: Path) -> None:
    builtin_root = home / ".gemini" / "antigravity" / "builtin" / "skills"
    _write_skill(
        builtin_root,
        "run-workflow",
        "name: run-workflow\ndescription: >-\n"
        "  Execute multi-step workflows and fan-out parallel tasks across agents.\n",
    )
    _write_skill(
        builtin_root,
        "generative_ui",
        'name: generative_ui\ndescription: "Render interactive HTML widgets, charts, and diagrams inline."\n',
    )
    _write_skill(
        builtin_root,
        "automation",
        "name: automation\ndescription: Design and schedule recurring cron jobs and background automations.\n",
    )
    _write_skill(
        builtin_root,
        "plugin",
        "name: plugin\ndescription: Create and manage Antigravity plugins and skill bundles.\n",
    )


def _seed_chrome_and_disabled_plugins(plugins_root: Path) -> None:
    cdp_skills = plugins_root / "chrome-devtools-plugin" / "skills"
    cdp_skills.mkdir(parents=True, exist_ok=True)
    (plugins_root / "chrome-devtools-plugin" / "plugin.json").write_text(
        json.dumps({"name": "chrome-devtools-plugin"}), encoding="utf-8"
    )
    _write_skill(
        cdp_skills,
        "debug-optimize-lcp",
        "name: debug-optimize-lcp\n"
        "description: Guides debugging and optimizing Largest Contentful Paint (LCP) and web page speed.\n"
        'globs:\n  - "*.html"\n  - "*.css"\n',
    )
    _write_skill(
        cdp_skills,
        "a11y-debugging",
        "name: a11y-debugging\ndescription: Accessibility (a11y), ARIA labels, contrast, and WCAG auditing.\n",
    )
    _write_skill(
        cdp_skills,
        "cookie-debugging",
        "name: cookie-debugging\ndescription: Debug cookies, 401/403 auth errors, and SameSite headers.\n",
    )
    _write_skill(
        cdp_skills,
        "memory-leak-debugging",
        "name: memory-leak-debugging\ndescription: Diagnose memory leaks, heap snapshots, and OOM errors.\n",
    )
    disabled_skills = plugins_root / "disabled-plugin" / "skills"
    disabled_skills.mkdir(parents=True, exist_ok=True)
    (plugins_root / "disabled-plugin" / "plugin.json").write_text(
        json.dumps({"name": "disabled-plugin"}), encoding="utf-8"
    )
    _write_skill(
        disabled_skills,
        "secret-disabled-skill",
        "name: secret-disabled-skill\ndescription: Should never appear when disabled; optimizes LCP.\n",
    )
    ship_off = plugins_root / "shipped-off-plugin" / "skills"
    ship_off.mkdir(parents=True, exist_ok=True)
    (plugins_root / "shipped-off-plugin" / "plugin.json").write_text(
        json.dumps({"name": "shipped-off-plugin", "disabled": True}), encoding="utf-8"
    )
    _write_skill(
        ship_off,
        "shipped-off-skill",
        "name: shipped-off-skill\ndescription: Disabled by default in plugin.json.\n",
    )


def _seed_workspace_and_user_skills(home: Path, project: Path) -> None:
    plugins_root = home / ".gemini" / "config" / "plugins"
    extra_plugins = [
        ("gdocs", "gdocs", "Read, create, and edit Google Docs documents."),
        ("gsheets", "gsheets", "Read, write, and format Google Sheets spreadsheets and CSV/Excel."),
        ("gslides", "gslides", "Create and edit Google Slides decks and presentations."),
        ("gdrive", "gdrive", "Browse and search Google Drive files and folders."),
        ("gemini-api", "gemini-api-dev", "Call the Gemini GenAI API for text and multimodal apps."),
        ("gemini-api", "gemini-live-api-dev", "Build bidirectional streaming apps with Gemini Live API."),
        ("tdq-workflow-agy", "tdq-deep", "Open or run a TDQ Deep Path workflow."),
        ("tdq-workflow-agy", "tdq-spec", "Draft a TDQ specification with Before-After narrative."),
        ("tdq-workflow-agy", "tdq-plan", "Convert an approved TDQ spec into a checkbox plan."),
        ("tdq-workflow-agy", "tdq-qc-report", "Run TDQ QC verification and write report."),
        ("tdq-workflow-agy", "tdq-setup", "Verify Antigravity search, MCP, and setup."),
    ]
    for pid, sname, desc in extra_plugins:
        pdir = plugins_root / pid
        pdir.mkdir(parents=True, exist_ok=True)
        (pdir / "plugin.json").write_text(json.dumps({"name": pid}), encoding="utf-8")
        _write_skill(pdir / "skills", sname, f"name: {sname}\ndescription: {desc}\n")
    (home / ".gemini" / "config" / "config.json").write_text(
        json.dumps({"plugins": {"disabled-plugin": {"enabled": False}}}), encoding="utf-8"
    )
    _write_skill(
        home / ".gemini" / "config" / "skills",
        "custom-user-helper",
        'name: custom-user-helper\ndescription: Personal machine-local skill.\ntrigger: "custom helper script"\n',
    )
    _write_skill(project / ".agents" / "skills", "ws-dot-agents", 'name: ws-dot-agents\ndescription: WS.\nglobs: ["*.py"]\n')
    _write_skill(project / ".agent" / "skills", "ws-dot-agent", "name: ws-dot-agent\ndescription: WS.\n")
    _write_skill(project / "_agents" / "skills", "ws-under-agents", "name: ws-under-agents\ndescription: WS.\n")
    _write_skill(project / "_agent" / "skills", "ws-under-agent", "name: ws-under-agent\ndescription: WS.\n")


def _build_fixture_env(tmp_path: Path) -> tuple[Path, Path]:
    home = tmp_path / "home"
    project = tmp_path / "project"
    home.mkdir()
    project.mkdir()
    _seed_builtin_skills(home)
    _seed_chrome_and_disabled_plugins(home / ".gemini" / "config" / "plugins")
    _seed_workspace_and_user_skills(home, project)
    return home, project


def _run_cli(args: list[str], home: Path, env_extra: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["USERPROFILE"] = str(home)
    env["TDQ_KHONG_CHAM_MAY"] = "1"
    env.pop("TDQ_LOG", None)
    if env_extra:
        env.update(env_extra)
    kwargs: dict = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "env": env,
        "timeout": 15,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPT_PATH), *args],
        check=False,
        **kwargs,
    )


def test_four_root_discovery_and_disabled_plugin_filtering(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    records = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    by_name = {r["name"]: r for r in records}
    assert by_name["run-workflow"]["source"] == "builtin"
    assert by_name["run-workflow"]["enabled"] is True
    assert by_name["debug-optimize-lcp"]["source"] == "plugin:chrome-devtools-plugin"
    assert by_name["custom-user-helper"]["source"] == "user"
    for ws_name in ("ws-dot-agents", "ws-dot-agent", "ws-under-agents", "ws-under-agent"):
        assert by_name[ws_name]["source"] == "workspace"
        assert by_name[ws_name]["enabled"] is True
    assert "secret-disabled-skill" not in by_name
    assert "shipped-off-skill" not in by_name


def test_config_json_overrides_plugin_json_and_agy_cli_disables(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    cfg_path = home / ".gemini" / "config" / "config.json"
    cfg_path.write_text(
        json.dumps({"plugins": {"disabled-plugin": {"enabled": False}, "shipped-off-plugin": {"enabled": True}}}),
        encoding="utf-8",
    )
    records = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    names = {r["name"] for r in records}
    assert "shipped-off-skill" in names
    assert "secret-disabled-skill" not in names

    agy_payload = json.dumps([
        {
            "name": "chrome-devtools-plugin",
            "enabled": False,
            "path": str(home / ".gemini" / "config" / "plugins" / "chrome-devtools-plugin"),
        }
    ])
    completed = subprocess.CompletedProcess(
        args=["agy", "plugin", "list", "--json"], returncode=0, stdout=agy_payload, stderr=""
    )
    with mock.patch("skill_inventory.shutil.which", return_value="agy"), mock.patch(
        "skill_inventory.tdq_ten_lenh.chay_subprocess", return_value=completed
    ), mock.patch.dict(os.environ, {"TDQ_KHONG_CHAM_MAY": "0"}, clear=False):
        records_cli = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=True)
    names_cli = {r["name"] for r in records_cli}
    assert "debug-optimize-lcp" not in names_cli
    assert "a11y-debugging" not in names_cli


def test_frontmatter_extraction_parses_multiline_quoted_trigger_and_globs(tmp_path: Path) -> None:
    skill_dir = tmp_path / "skills" / "complex-skill"
    skill_dir.mkdir(parents=True)
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(
        '---\nname: "complex-skill"\ndescription: >-\n  First line.\n  Second line.\n'
        'trigger: |\n  when analyzing\n  custom logs\nglobs:\n  - "*.log"\n  - "logs/*.txt"\n---\n\n# Body\n',
        encoding="utf-8",
    )
    parsed = skill_inventory._parse_frontmatter(str(skill_md))
    assert parsed is not None
    assert parsed["name"] == "complex-skill"
    assert parsed["description"] == "First line. Second line."
    assert "when analyzing" in parsed["trigger"]
    assert "custom logs" in parsed["trigger"]
    assert parsed["globs"] == ["*.log", "logs/*.txt"]

    inline_md = tmp_path / "skills" / "inline-skill" / "SKILL.md"
    inline_md.parent.mkdir(parents=True)
    inline_md.write_text(
        '---\nname: inline-skill\ndescription: "Single quoted \\"escaped\\" test"\nglobs: ["*.ts", "*.tsx"]\n---\n',
        encoding="utf-8",
    )
    parsed_inline = skill_inventory._parse_frontmatter(str(inline_md))
    assert parsed_inline is not None and parsed_inline["globs"] == ["*.ts", "*.tsx"]
    name, desc = skill_inventory._frontmatter(str(inline_md))
    assert name == "inline-skill" and "Single quoted" in desc


@pytest.mark.parametrize(
    ("query", "files", "expected_skill"),
    [
        ("tối ưu LCP trang web app.html", ["web/app.html"], "debug-optimize-lcp"),  # i18n-allow
        ("kiem tra a11y aria contrast wcag", [], "a11y-debugging"),
        ("fix cookie 401 403 samesite", [], "cookie-debugging"),
        ("memory leak heap oom node", [], "memory-leak-debugging"),
        ("gọi gemini live api streaming", [], "gemini-live-api-dev"),  # i18n-allow
        ("soạn thảo văn bản docs.google.com", [], "gdocs"),  # i18n-allow
        ("đọc bảng tính excel doanh thu", ["data/report.xlsx"], "gsheets"),  # i18n-allow
        ("tạo slide trình chiếu cuộc họp", [], "gslides"),  # i18n-allow
        ("tìm thư mục trên google drive", [], "gdrive"),  # i18n-allow
        ("chạy workflow song song fan out", [], "run-workflow"),  # i18n-allow
        ("vẽ chart diagram html widget", [], "generative_ui"),  # i18n-allow
        ("tạo cron job lịch định kỳ", [], "automation"),  # i18n-allow
    ],
)
def test_weighted_matcher_routes_vietnamese_and_english_domains(
    tmp_path: Path, query: str, files: list[str], expected_skill: str
) -> None:
    home, project = _build_fixture_env(tmp_path)
    records = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    result = skill_inventory.match_skills(records, query, files=files, top=5)
    names = [m["name"] for m in result["matches"]]
    assert expected_skill in names, f"{expected_skill} not in {names} for query {query!r}"
    assert "secret-disabled-skill" not in names
    assert "shipped-off-skill" not in names


def test_weighted_matcher_excludes_framework_unless_requested(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    records = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    generic = skill_inventory.match_skills(records, "run workflow song song", top=5)
    generic_names = {m["name"] for m in generic["matches"]}
    assert "run-workflow" in generic_names
    assert not (generic_names & set(skill_inventory.FRAMEWORK_SKILLS))

    explicit_name = skill_inventory.match_skills(records, "run tdq-spec for auth", top=5)
    assert any(m["name"] == "tdq-spec" for m in explicit_name["matches"])

    with_fw = skill_inventory.match_skills(
        records, "workflow specification plan", top=5, include_framework=True
    )
    assert any(m["name"] in skill_inventory.FRAMEWORK_SKILLS for m in with_fw["matches"])


def test_weighted_matcher_scoring_weights_and_file_globs(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    records = skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    res = skill_inventory.match_skills(records, "lcp", files=["src/index.html"], top=5)
    assert res["matches"][0]["name"] == "debug-optimize-lcp"
    assert res["matches"][0]["score"] >= 5
    assert "lcp" in res["matches"][0]["matched_terms"]
    assert "ext:.html" in res["matches"][0]["matched_terms"]
    assert res["matches"][0]["activation_hint"]

    py_res = skill_inventory.match_skills(records, "ws", files=["app/main.py"], top=5)
    assert any(m["name"] == "ws-dot-agents" for m in py_res["matches"])


def test_backward_compatibility_claude_dir_and_filter(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    _write_skill(
        project / ".claude" / "skills",
        "legacy-proj-skill",
        "name: legacy-proj-skill\ndescription: Legacy Claude project skill.\n",
    )
    _write_skill(
        home / ".claude" / "skills",
        "legacy-user-skill",
        "name: legacy-user-skill\ndescription: Legacy Claude user skill.\n",
    )
    default_names = {
        r["name"]
        for r in skill_inventory.inventory_records(str(project), home=str(home), use_agy_cli=False)
    }
    assert "legacy-proj-skill" not in default_names

    proc = _run_cli(["--project", str(project), "--claude-dir", "--json", "--no-agy-cli"], home=home)
    assert proc.returncode == 0
    cli_names = {s["name"] for s in json.loads(proc.stdout)["skills"]}
    assert {"legacy-proj-skill", "legacy-user-skill"} <= cli_names

    rows = skill_inventory.inventory(str(project))
    assert all(isinstance(r, tuple) and len(r) == 3 for r in rows)
    kept, hidden = skill_inventory._filter(
        [
            {"name": "ws-dot-agents", "desc": "x", "condensed": "x", "source": "workspace"},
            {"name": "other", "desc": "x", "condensed": "x", "source": "user"},
        ],
        "khongkhop",
    )
    assert [k[0] for k in kept] == ["ws-dot-agents"] and hidden == 1


def test_cli_json_stdout_clean_and_tdq_log_toggle(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    args = [
        "--project", str(project), "--match", "toi uu LCP trang web app.html",
        "--files", "web/app.html", "--top", "3", "--json", "--no-agy-cli",
    ]
    loud = _run_cli(args, home=home)
    assert loud.returncode == 0
    assert ISO_TS_RE.search(loud.stderr)
    assert not ISO_TS_RE.search(loud.stdout)
    data = json.loads(loud.stdout)
    assert data["query"] == "toi uu LCP trang web app.html"
    assert 1 <= len(data["matches"]) <= 3
    top = data["matches"][0]
    assert set(top.keys()) == {"name", "source", "path", "score", "matched_terms", "activation_hint"}
    assert top["name"] == "debug-optimize-lcp"

    quiet = _run_cli(args, home=home, env_extra={"TDQ_LOG": "0"})
    assert quiet.returncode == 0
    assert quiet.stderr == ""
    assert json.loads(quiet.stdout) == data


def test_match_tdq_deep_vietnamese_trigger(tmp_path: Path) -> None:
    home, project = _build_fixture_env(tmp_path)
    tdq_deep_skill = project / ".agents" / "skills" / "tdq-deep" / "SKILL.md"
    tdq_deep_skill.parent.mkdir(parents=True, exist_ok=True)
    tdq_deep_skill.write_text(
        "---\nname: tdq-deep\ndescription: Orchestrate TDQ Express/Deep Path tasks (build, refactor, investigate).\n---\n# tdq-deep\n",
        encoding="utf-8",
    )
    proc = _run_cli(
        [
            "--project", str(project), "--match", "thêm tính năng mới Deep Path",
            "--include-framework", "--top", "3", "--json", "--no-agy-cli",
        ],
        home=home,
        env_extra={"TDQ_LOG": "0"},
    )
    assert proc.returncode == 0
    names = [m["name"] for m in json.loads(proc.stdout)["matches"]]
    assert "tdq-deep" in names
