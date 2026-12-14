"""Golden parity tests comparing Rust `tdq mcp|budget|domains` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
ISO_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


def _resolve_release_binary() -> Path | None:
    bin_name = "tdq-dispatch.exe" if platform.system() == "Windows" else "tdq-dispatch"
    candidates: list[Path] = []
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin:
        candidates.append(Path(env_bin).resolve())
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    if cargo_target:
        candidates.append(Path(cargo_target) / "release" / bin_name)
    candidates.extend([
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release" / bin_name,
        PLUGIN_ROOT / "bin" / bin_name,
    ])
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


@pytest.fixture(scope="module")
def tdq_binaries(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_release_binary()
    if exe is None:
        pytest.skip("Native tdq-dispatch release binary not built")
    work = tmp_path_factory.mktemp("tdq_frontdoor_bin")
    alias_name = "tdq.exe" if platform.system() == "Windows" else "tdq"
    alias = work / alias_name
    shutil.copy2(exe, alias)
    if platform.system() != "Windows":
        alias.chmod(0o755)
    return alias, exe


def _run_tdq(
    tdq_bin: Path,
    args: list[str],
    *,
    cwd: Path,
    rust_cli: bool = True,
    user_policy: Path | None = None,
    tdq_log: str = "0",
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env.pop("TDQ_ENFORCEMENT_PROFILE", None)
    env.pop("TDQ_MCP_QUARANTINE_ENABLED", None)
    env.pop("TDQ_DOMAIN_ROUTER_ENABLED", None)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    if user_policy is not None:
        env["TDQ_USER_MCP_POLICY"] = str(user_policy)
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )


def _write_rule_md(root: Path, rel: str, body: str = "# Rule\n\nContent line\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(body.encode("utf-8"))
    return path


def _sha256_norm(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def _write_budget_lock(root: Path, data: dict[str, Any]) -> None:
    lock_path = root / "docs" / "tdq" / "token-budget.json"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_mcp_list_preset_and_policy_parity(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "proj"
    proj.mkdir()
    user_pol = tmp_path / "user" / "mcp-policy.json"

    rust_preset = _run_tdq(tdq_bin, ["mcp", "preset", "list", "--json"], cwd=proj, rust_cli=True, user_policy=user_pol)
    py_preset = _run_tdq(tdq_bin, ["mcp", "preset", "list", "--json"], cwd=proj, rust_cli=False, user_policy=user_pol)
    assert rust_preset.returncode == 0
    assert py_preset.returncode == 0
    assert json.loads(rust_preset.stdout) == json.loads(py_preset.stdout)

    rust_pol = _run_tdq(tdq_bin, ["mcp", "policy", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=True, user_policy=user_pol)
    py_pol = _run_tdq(tdq_bin, ["mcp", "policy", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=False, user_policy=user_pol)
    assert rust_pol.returncode == 0
    assert py_pol.returncode == 0
    assert json.loads(rust_pol.stdout) == json.loads(py_pol.stdout)

    rust_list = _run_tdq(tdq_bin, ["mcp", "list", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=True, user_policy=user_pol)
    assert rust_list.returncode == 0
    list_data = json.loads(rust_list.stdout)
    assert list_data["ok"] is True
    assert list_data["count"] == 6
    assert "tdq-workflow-agy_lsp" in list_data["effective_trusted_servers"]


def test_mcp_approve_check_reset_parity_and_user_isolation(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "proj"
    proj.mkdir()
    rust_user = tmp_path / "rust_home" / ".tdq" / "mcp-policy.json"
    py_user = tmp_path / "py_home" / ".tdq" / "mcp-policy.json"

    # Untrusted write/destructive checks match across Rust and Python.
    for args, exp_rc, exp_dec in [
        (["mcp", "check", "github", "list_issues", "--cwd", str(proj), "--json"], 0, "allow"),
        (["mcp", "check", "github", "create_issue", "--cwd", str(proj), "--json"], 0, "allow"),
        (["mcp", "check", "github", "create_issue", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "ask"),
        (["mcp", "check", "chrome_untrusted", "query_heapsnapshot_objects", "--cwd", str(proj), "--profile", "strict", "--json"], 0, "allow"),
        (["mcp", "check", "chrome_untrusted", "analyze_heapsnapshot_contexts", "--cwd", str(proj), "--profile", "strict", "--json"], 0, "allow"),
        (["mcp", "check", "chrome_untrusted", "compare_heapsnapshots", "--cwd", str(proj), "--profile", "strict", "--json"], 0, "allow"),
        (["mcp", "check", "chrome_untrusted", "close_heapsnapshot", "--cwd", str(proj), "--profile", "strict", "--json"], 0, "allow"),
        (["mcp", "check", "chrome_untrusted", "mock_network", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "ask"),
        (["mcp", "check", "chrome_untrusted", "install_extension", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "ask"),
        (["mcp", "check", "chrome_untrusted", "click_at", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "ask"),
        (["mcp", "check", "chrome_untrusted", "purge_cache", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "deny"),
        (["mcp", "check", "robloxstudio", "delete_world", "--cwd", str(proj), "--json"], 1, "ask"),
        (["mcp", "check", "robloxstudio", "delete_world", "--cwd", str(proj), "--profile", "strict", "--json"], 1, "deny"),
    ]:
        r_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True, user_policy=rust_user)
        p_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False, user_policy=py_user)
        assert r_res.returncode == exp_rc, r_res.stderr
        assert p_res.returncode == exp_rc, p_res.stderr
        r_json, p_json = json.loads(r_res.stdout), json.loads(p_res.stdout)
        assert r_json["decision"] == p_json["decision"] == exp_dec
        assert r_json["tier"] == p_json["tier"]
        assert r_json["sha256"] == p_json["sha256"]
        assert r_json["code"] == p_json["code"]

    # approve --server (single & comma-separated) mutates ONLY user policy in both Rust and Python.
    r_app = _run_tdq(tdq_bin, ["mcp", "approve", "--server", "robloxstudio", "--json"], cwd=proj, rust_cli=True, user_policy=rust_user)
    p_app = _run_tdq(tdq_bin, ["mcp", "approve", "--server", "robloxstudio", "--json"], cwd=proj, rust_cli=False, user_policy=py_user)
    assert r_app.returncode == 0 and p_app.returncode == 0
    assert json.loads(r_app.stdout)["trusted_servers"] == json.loads(p_app.stdout)["trusted_servers"] == ["robloxstudio"]
    r_multi = _run_tdq(tdq_bin, ["mcp", "approve", "--server", "figma, supabase, FIGMA", "--json"], cwd=proj, rust_cli=True, user_policy=rust_user)
    p_multi = _run_tdq(tdq_bin, ["mcp", "approve", "--server", "figma, supabase, FIGMA", "--json"], cwd=proj, rust_cli=False, user_policy=py_user)
    assert r_multi.returncode == 0 and p_multi.returncode == 0
    r_mj, p_mj = json.loads(r_multi.stdout), json.loads(p_multi.stdout)
    assert r_mj["servers"] == p_mj["servers"] == ["figma", "supabase"]
    assert r_mj["added_servers"] == p_mj["added_servers"] == ["figma", "supabase"]
    assert r_mj["trusted_servers"] == p_mj["trusted_servers"] == ["robloxstudio", "figma", "supabase"]
    assert not (proj / "docs" / "tdq" / "mcp-policy.json").exists()

    # Check approved server in both Rust and Python.
    r_chk = _run_tdq(tdq_bin, ["mcp", "check", "robloxstudio", "delete_world", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=True, user_policy=rust_user)
    p_chk = _run_tdq(tdq_bin, ["mcp", "check", "robloxstudio", "delete_world", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=False, user_policy=py_user)
    assert r_chk.returncode == 0 and p_chk.returncode == 0
    assert json.loads(r_chk.stdout)["decision"] == json.loads(p_chk.stdout)["decision"] == "allow"

    # Per-tool approve in Rust writes ONLY to user policy, never project docs/tdq/mcp-policy.json.
    r_tool_app = _run_tdq(
        tdq_bin,
        ["mcp", "approve", "db", "drop_table", "--cwd", str(proj), "--schema-json", '{"b":1,"a":2}', "--json"],
        cwd=proj,
        rust_cli=True,
        user_policy=rust_user,
    )
    assert r_tool_app.returncode == 0, r_tool_app.stderr
    assert not (proj / "docs" / "tdq" / "mcp-policy.json").exists()
    # Both Rust and Python recognize user-level approved_tools with canonical SHA-256.
    for use_rust in (True, False):
        chk = _run_tdq(
            tdq_bin,
            ["mcp", "check", "db", "drop_table", "--cwd", str(proj), "--schema-json", '{"a":2,"b":1}', "--json"],
            cwd=proj,
            rust_cli=use_rust,
            user_policy=rust_user,
        )
        assert chk.returncode == 0
        assert json.loads(chk.stdout)["decision"] == "allow"

    # Reject explicit --project write attempt.
    rej = _run_tdq(
        tdq_bin,
        ["mcp", "approve", "db", "drop_table", "--cwd", str(proj), "--project"],
        cwd=proj,
        rust_cli=True,
        user_policy=rust_user,
    )
    assert rej.returncode == 2
    assert not (proj / "docs" / "tdq" / "mcp-policy.json").exists()

    # Reset clears user approved_tools; subsequent check asks again in both Rust & Python.
    rst = _run_tdq(tdq_bin, ["mcp", "reset", "--cwd", str(proj), "--json"], cwd=proj, rust_cli=True, user_policy=rust_user)
    assert rst.returncode == 0
    rst_data = json.loads(rst.stdout)
    assert rst_data["ok"] is True
    assert rst_data["cleared"] == ["db::drop_table"]
    for use_rust in (True, False):
        after = _run_tdq(
            tdq_bin,
            ["mcp", "check", "db", "drop_table", "--cwd", str(proj), "--schema-json", '{"a":2,"b":1}', "--json"],
            cwd=proj,
            rust_cli=use_rust,
            user_policy=rust_user,
        )
        assert after.returncode == 1
        assert json.loads(after.stdout)["decision"] == "ask"


def test_budget_kiem_parity(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "budget_proj"
    rel = "skills/tdq-demo/references/rule.md"
    content = "# Demo\n\nRule body line\n"

    # Missing lockfile when rule file exists -> both exit 1.
    _write_rule_md(proj, rel, content.replace("\n", "\r\n"))
    r_miss = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=True)
    p_miss = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=False)
    assert r_miss.returncode == 1 and p_miss.returncode == 1

    # Valid lock (CRLF normalized) -> both exit 0.
    _write_budget_lock(proj, {rel: {"token": 120, "sha256": _sha256_norm(content)}})
    r_ok = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=True)
    p_ok = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=False)
    assert r_ok.returncode == 0 and p_ok.returncode == 0
    assert r_ok.stdout == p_ok.stdout == ""

    # Stale sha256 -> identical finding and exit 1.
    _write_budget_lock(proj, {rel: {"token": 120, "sha256": "0" * 64}})
    r_stale = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=True)
    p_stale = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=False)
    assert r_stale.returncode == 1 and p_stale.returncode == 1
    assert r_stale.stdout == p_stale.stdout
    assert "stale (sha256 differs)" in r_stale.stdout

    # Over token cap (> 3500) -> identical finding and exit 1.
    _write_budget_lock(proj, {rel: {"token": 3501, "sha256": _sha256_norm(content)}})
    r_cap = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=True)
    p_cap = _run_tdq(tdq_bin, ["budget", "--kiem", "--goc", str(proj)], cwd=proj, rust_cli=False)
    assert r_cap.returncode == 1 and p_cap.returncode == 1
    assert r_cap.stdout == p_cap.stdout


@pytest.mark.parametrize(
    ("prompt", "expected_domain"),
    [
        ("tối ưu hiệu năng rust", "code-build"),
        ("thiết kế giao diện web", "designer"),
        ("phân tích nguyên nhân lỗi", "deep-research"),
        ("kiểm toán bảo mật lỗ hổng", "security"),
        ("triển khai hạ tầng container", "devops"),
        ("sửa lỗi tính năng đăng nhập", "code-build"),
        ("phân tích số liệu rồi code dashboard bảo mật", "data-analytics"),
        ("thiết kế giao diện dashboard và phân tích dữ liệu doanh thu", "data-analytics"),
        ("thiết kế kiến trúc hệ thống chịu tải cao", "cto"),
        ("act as a quantitative finance analyst and backtest trading strategy", "finance-quant"),
        ("Xây hệ thống điều khiển robot Tron2 qua WebSocket/Joystick thời gian thực với chế độ an toàn khi mất kết nối.", "hardware-iot"),
        ("Phân tích bộ dữ liệu giao dịch CSV bị thiếu/trùng và backtest chiến lược momentum trên danh mục crypto.", "finance-quant"),
        ("Thiết kế trải nghiệm và prototype giao diện luồng onboarding & nâng cấp gói cho ứng dụng SaaS.", "designer"),
        ("Nghiên cứu và đối chiếu các benchmark thực tế giữa DuckDB, Polars và ClickHouse-Local cho pipeline EDA 50GB trên laptop.", "deep-research"),
        ("Bạn là chuyên gia bảo mật, hãy kiểm toán API upload và xuất dữ liệu của module export_api.", "security"),
        ("Xây pipeline RAG và đánh giá mô hình LLM chống prompt injection với golden dataset.", "ai-ml"),
        ("act as a Data Privacy Lawyer and audit GDPR retention", "security"),
        ("fix bug when prompt says `act as a hacker`", "code-build"),
        ("do not act as a security auditor, just write unit tests", "code-build"),
    ],
)
def test_domains_route_vietnamese_accented_parity_without_fallback(
    tdq_binaries: tuple[Path, Path],
    tmp_path: Path,
    prompt: str,
    expected_domain: str,
) -> None:
    tdq_bin, dispatch_exe = tdq_binaries
    proj = tmp_path / "dom_proj"
    proj.mkdir(exist_ok=True)

    # Direct `tdq-dispatch cli domains-route` must handle accented Vietnamese natively (never rc=20!).
    direct = subprocess.run(
        [str(dispatch_exe), "cli", "domains-route", "route", prompt, "--cwd", str(proj), "--json"],
        cwd=str(proj),
        env={**os.environ, "TDQ_LOG": "0"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=15,
        check=False,
    )
    assert direct.returncode == 0, f"expected native Rust rc=0 without fallback 20, got {direct.returncode}: {direct.stderr}"

    r_res = _run_tdq(tdq_bin, ["domains", "route", "--prompt", prompt, "--cwd", str(proj), "--json"], cwd=proj, rust_cli=True)
    py_env = dict(os.environ)
    py_env["TDQ_LOG"] = "0"
    py_env["TDQ_RUST_CLI"] = "0"
    p_res = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(ROOT / "scripts" / "tdq_domains.py"), "route", "--prompt", prompt, "--cwd", str(proj), "--json"],
        cwd=str(proj),
        env=py_env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    assert r_res.returncode == 0 and p_res.returncode == 0
    r_json, p_json = json.loads(r_res.stdout), json.loads(p_res.stdout)
    assert r_json["domain_id"] == p_json["domain_id"] == expected_domain
    assert r_json["route_reason"] == p_json["route_reason"]
    assert r_json["router_enabled"] == p_json["router_enabled"] is True
    assert r_json["active_persona"] == p_json["active_persona"]
    assert r_json["secondary_lenses"] == p_json["secondary_lenses"]
    assert r_json["code_intent_detected"] == p_json["code_intent_detected"]
    assert r_json["scores"] == p_json["scores"]


def test_domains_alias_persona_and_synthesize_parity(
    tdq_binaries: tuple[Path, Path],
    tmp_path: Path,
) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "dom_v2_proj"
    override_dir = proj / "docs" / "tdq" / "domains"
    override_dir.mkdir(parents=True, exist_ok=True)
    (override_dir / "research-rca.json").write_text(
        json.dumps({"domain_id": "research-rca", "priority": 3}), encoding="utf-8"
    )
    (override_dir / "bad_prio.json").write_text(
        json.dumps({"domain_id": "bad-prio", "priority": True}), encoding="utf-8"
    )

    for args in (
        ["domains", "route", "--explicit", "research-rca", "--cwd", str(proj), "--json"],
        ["domains", "route", "--prompt", "review upload api", "--persona", "Data Privacy Lawyer", "--cwd", str(proj), "--json"],
        ["domains", "synthesize", "--role", "Game Economy Designer", "--cwd", str(proj), "--json"],
    ):
        r_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True)
        p_res = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False)
        assert r_res.returncode == p_res.returncode == 0
        r_json, p_json = json.loads(r_res.stdout), json.loads(p_res.stdout)
        assert r_json == p_json


def test_tdq_log_zero_and_enabled_contract(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "log_proj"
    proj.mkdir()
    user_pol = tmp_path / "user" / "mcp-policy.json"

    silent = _run_tdq(
        tdq_bin,
        ["domains", "route", "--prompt", "thiết kế giao diện web", "--cwd", str(proj), "--json"],
        cwd=proj,
        rust_cli=True,
        tdq_log="0",
    )
    assert silent.returncode == 0
    assert silent.stderr == ""

    loud = _run_tdq(
        tdq_bin,
        ["mcp", "approve", "--server", "log_srv", "--json"],
        cwd=proj,
        rust_cli=True,
        user_policy=user_pol,
        tdq_log="1",
    )
    assert loud.returncode == 0
    assert ISO_RE.search(loud.stderr)
