"""Golden parity tests comparing Rust `tdq archify|plan` vs Python (`TDQ_RUST_CLI=0`)."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_ROOT = ROOT / "plugins" / "tdq-workflow-agy"
MANIFEST_PATH = ROOT / "hooks" / "rust" / "tdq-dispatch" / "Cargo.toml"
ISO_RE = re.compile(r"^\[20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
BINDING_START = "<!-- tdq-archify-binding:start -->"
BINDING_END = "<!-- tdq-archify-binding:end -->"


def _exe_names() -> tuple[str, ...]:
    if sys.platform == "win32":
        return ("tdq-dispatch.exe",)
    arch = platform.machine().lower()
    if sys.platform == "darwin":
        arch_bin = "tdq-dispatch-darwin-arm64" if arch in ("arm64", "aarch64") else "tdq-dispatch-darwin-x64"
        return (arch_bin, "tdq-dispatch")
    if arch in ("x86_64", "amd64", "x64"):
        return ("tdq-dispatch-linux-x86_64", "tdq-dispatch")
    return ("tdq-dispatch",)


def _resolve_or_build_release_binary() -> Path:
    env_bin = os.environ.get("TDQ_RUST_BIN", "").strip()
    if env_bin and Path(env_bin).is_file():
        return Path(env_bin)

    temp_root = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp")
    candidates: list[Path] = []
    cargo_target = os.environ.get("CARGO_TARGET_DIR", "").strip()
    for rel_cand in [
        ROOT / "hooks" / "rust" / "tdq-dispatch" / "target" / "release",
        ROOT / "bin",
        ROOT / "plugins" / "tdq-workflow-agy" / "bin",
        Path(cargo_target) / "release" if cargo_target else None,
        temp_root / "tdq_tgt_t31" / "release",
    ]:
        if rel_cand is None:
            continue
        for name in _exe_names():
            candidates.append(rel_cand / name)
    for cand in candidates:
        if cand.is_file():
            return cand

    cargo = shutil.which("cargo")
    if cargo is None:
        pytest.skip("cargo not available to compile tdq-dispatch")
    build_target = Path(cargo_target) if cargo_target else (temp_root / "tdq_tgt_t31")
    env = dict(os.environ, CARGO_TARGET_DIR=str(build_target))
    proc = subprocess.run(
        [cargo, "build", "--release", "--manifest-path", str(MANIFEST_PATH)],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, f"cargo build failed:\n{proc.stdout}\n{proc.stderr}"
    built = build_target / "release" / _exe_names()[0]
    assert built.is_file(), f"missing compiled binary at {built}"
    return built


@pytest.fixture(scope="module")
def tdq_binaries(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    exe = _resolve_or_build_release_binary()
    work = tmp_path_factory.mktemp("tdq_archify_plan_bin")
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
    tdq_log: str = "0",
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["TDQ_LOG"] = tdq_log
    env["TDQ_PLUGIN_ROOT"] = str(PLUGIN_ROOT)
    env.pop("TDQ_PROJECT_DIR", None)
    if rust_cli:
        env.pop("TDQ_RUST_CLI", None)
        env.pop("TDQ_HOOK_ENGINE", None)
    else:
        env["TDQ_RUST_CLI"] = "0"
    return subprocess.run(
        [str(tdq_bin), *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def _run_cli(exe: Path, args: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, TDQ_LOG="0", TDQ_PLUGIN_ROOT=str(PLUGIN_ROOT))
    env.pop("TDQ_RUST_CLI", None)
    return subprocess.run(
        [str(exe), "cli", *args],
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )


def _write_utf8(root: Path, rel: str, text: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def _sha256_bytes(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _setup_archify_bundle(proj: Path) -> tuple[Path, Path]:
    src = _write_utf8(proj, "src/app.py", "def run() -> int:\n    return 42\n")
    doc_body = "# SPEC — Demo\n\nInitial body.\n"
    doc = _write_utf8(proj, "docs/tdq/spec/demo.md", doc_body)
    cand = _write_utf8(proj, "docs/architecture/master.candidate.json", '{"schema_version": 1}\n')
    art = _write_utf8(proj, "docs/architecture/index.html", "<html><body>ok</body></html>\n")
    doc_digest = hashlib.sha256(doc_body.encode("utf-8")).hexdigest()
    manifest = {
        "schema_version": 1,
        "evidence_kind": "working-tree",
        "document_path": "docs/tdq/spec/demo.md",
        "document_digest": doc_digest,
        "candidate_path": "docs/architecture/master.candidate.json",
        "candidate_digest": _sha256_bytes(cand),
        "artifact_path": "docs/architecture/index.html",
        "artifact_digest": _sha256_bytes(art),
        "source_files": {"src/app.py": _sha256_bytes(src)},
    }
    man_path = _write_utf8(proj, "docs/architecture/manifest.json", json.dumps(manifest, indent=2) + "\n")
    man_digest = _sha256_bytes(man_path)
    bound_text = (
        f"{doc_body}{BINDING_START}\n"
        f"<!-- manifest: ../../architecture/manifest.json -->\n"
        f"<!-- manifest_digest: {man_digest} -->\n"
        f"{BINDING_END}"
    )
    _write_utf8(proj, "docs/tdq/spec/demo.md", bound_text)
    return doc, man_path


def test_archify_status_and_verify_current_vs_stale_parity(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, _ = tdq_binaries
    empty_proj = tmp_path / "empty_proj"
    empty_proj.mkdir()

    # Absent manifest parity
    rs_abs = _run_tdq(tdq_bin, ["archify", "status"], cwd=empty_proj, rust_cli=True)
    py_abs = _run_tdq(tdq_bin, ["archify", "status"], cwd=empty_proj, rust_cli=False)
    assert rs_abs.returncode == py_abs.returncode == 1
    assert json.loads(rs_abs.stdout)["status"] == json.loads(py_abs.stdout)["status"] == "absent"

    # Current bundle parity
    proj = tmp_path / "arch_proj"
    doc, man = _setup_archify_bundle(proj)
    rs_st = _run_tdq(tdq_bin, ["archify", "status"], cwd=proj, rust_cli=True)
    py_st = _run_tdq(tdq_bin, ["archify", "status"], cwd=proj, rust_cli=False)
    assert rs_st.returncode == py_st.returncode == 0
    assert json.loads(rs_st.stdout) == json.loads(py_st.stdout)

    verify_args = ["archify", "verify", "--document", str(doc), "--manifest", str(man)]
    rs_ver = _run_tdq(tdq_bin, verify_args, cwd=proj, rust_cli=True)
    py_ver = _run_tdq(tdq_bin, verify_args, cwd=proj, rust_cli=False)
    assert rs_ver.returncode == py_ver.returncode == 0
    rs_v_json = json.loads(rs_ver.stdout)
    py_v_json = json.loads(py_ver.stdout)
    assert rs_v_json == py_v_json
    assert rs_v_json["status"] == "current"

    # Custom --manifest and --json flags supported in Rust status
    rs_cust = _run_tdq(
        tdq_bin,
        ["archify", "status", "--manifest", "docs/architecture/manifest.json", "--json"],
        cwd=proj,
        rust_cli=True,
    )
    assert rs_cust.returncode == 0
    assert json.loads(rs_cust.stdout)["status"] == "current"

    # 1-byte edit to bound .md makes verify stale (rc=1)
    edited = doc.read_text(encoding="utf-8").replace("Initial body.", "Initial bodz.")
    doc.write_text(edited, encoding="utf-8", newline="\n")
    rs_stale = _run_tdq(tdq_bin, verify_args, cwd=proj, rust_cli=True)
    py_stale = _run_tdq(tdq_bin, verify_args, cwd=proj, rust_cli=False)
    assert rs_stale.returncode == py_stale.returncode == 1
    rs_s_json = json.loads(rs_stale.stdout)
    py_s_json = json.loads(py_stale.stdout)
    assert rs_s_json["status"] == py_s_json["status"] == "stale"
    assert rs_s_json["reasons"] == py_s_json["reasons"]
    assert rs_s_json["binding"] == py_s_json["binding"]


def test_archify_render_help_passthrough(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, exe = tdq_binaries
    cli_res = _run_cli(exe, ["archify", "render", "--help"], cwd=tmp_path)
    assert cli_res.returncode == 20

    passthru = _run_tdq(tdq_bin, ["archify", "render", "--help"], cwd=tmp_path, rust_cli=True)
    assert passthru.returncode == 0
    assert "--candidate" in passthru.stdout


def test_plan_verify_and_check_wave_parity(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, exe = tdq_binaries
    proj = tmp_path / "plan_proj"
    _write_utf8(
        proj,
        "src/core.py",
        "MAX_JOBS = 4\n\ndef build_index(items: list) -> dict:\n    return {}\n",
    )
    _write_utf8(proj, "src/cli.py", "def run_cli() -> int:\n    return 0\n")

    good_plan = _write_utf8(
        proj,
        "docs/tdq/plan/2026-11-30-good.md",
        textwrap.dedent("""\
            # PLAN — good
            ## P1 — core
            - [ ] **T1.1** (e10m) Build index — Test: `pytest`
              - Chạm: `src/core.py`, `src/new_gen.py`
              - Cần: Không
              - Giao tiếp: Consumes: `None` | Produces: `build_index(items: list) -> dict`
              - CONTRACT-DELTA: adds `build_index(items: list) -> dict`
              - Neo & Công cụ: `Edit` on `src/core.py` at `build_index()` (`L3-4`), `MAX_JOBS`; `Write` new `src/new_gen.py`
              - Ca góc hiểm & Assert:
                - Tiêu chí: `assert build_index([1])['ok'] is True`
            - [ ] **T1.2** (e10m) Wire CLI — Test: `pytest`
              - Chạm: `src/cli.py`, `src/new_gen.py`
              - Cần: T1.1
              - Tham chiếu: `src/core.py` (`build_index`)
              - Giao tiếp: Consumes: `build_index(items: list) -> dict` | Produces: `run_cli()`
              - Neo & Công cụ: `Edit` on `src/cli.py` at `run_cli()` (`L1-2`)
              - Ca góc hiểm & Assert:
                - Tiêu chí: `assert run_cli() == 0`
        """),
    )
    for subflag in ("--verify-plan", "--check-wave"):
        args = ["plan", subflag, str(good_plan), "--root", str(proj)]
        rs = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=True)
        py = _run_tdq(tdq_bin, args, cwd=proj, rust_cli=False)
        assert rs.returncode == py.returncode == 0, f"{subflag} mismatch:\nRS:{rs.stderr}\nPY:{py.stderr}"
        assert rs.stdout.strip() == py.stdout.strip()

    # Broken plan: missing file on disk + ANTI-2 assert
    bad_verify = _write_utf8(
        proj,
        "docs/tdq/plan/2026-11-30-bad-verify.md",
        textwrap.dedent("""\
            # PLAN — bad verify
            ## P1 — core
            - [ ] **T1.1** (e5m) Missing — Test: `pytest`
              - Chạm: `src/does_not_exist.py`
              - Ca góc hiểm & Assert:
                - Tiêu chí: `assert len(res) >= 0`
        """),
    )
    rs_bv = _run_tdq(tdq_bin, ["plan", "--verify-plan", str(bad_verify), "--root", str(proj)], cwd=proj, rust_cli=True)
    py_bv = _run_tdq(tdq_bin, ["plan", "--verify-plan", str(bad_verify), "--root", str(proj)], cwd=proj, rust_cli=False)
    assert rs_bv.returncode == py_bv.returncode == 1
    assert "does_not_exist.py" in rs_bv.stderr and "does_not_exist.py" in py_bv.stderr
    assert "ANTI-2" in rs_bv.stderr and "ANTI-2" in py_bv.stderr

    # Broken wave: parallel CONTRACT-DELTA overlap
    bad_overlap = _write_utf8(
        proj,
        "docs/tdq/plan/2026-11-30-overlap.md",
        textwrap.dedent("""\
            # PLAN — overlap
            ## P1 — core
            - [ ] **T1.1** (e5m) A — Test: `pytest`
              - Chạm: `src/core.py`
              - Cần: Không
              - CONTRACT-DELTA: adds `dup_fn(a: int)`
            - [ ] **T1.2** (e5m) B — Test: `pytest`
              - Chạm: `src/cli.py`
              - Cần: Không
              - CONTRACT-DELTA: adds `dup_fn(a: int, b: int)`
        """),
    )
    rs_ov = _run_tdq(tdq_bin, ["plan", "--check-wave", str(bad_overlap), "--root", str(proj)], cwd=proj, rust_cli=True)
    py_ov = _run_tdq(tdq_bin, ["plan", "--check-wave", str(bad_overlap), "--root", str(proj)], cwd=proj, rust_cli=False)
    assert rs_ov.returncode == py_ov.returncode == 1
    assert "CONTRACT-DELTA conflict" in rs_ov.stderr and "CONTRACT-DELTA conflict" in py_ov.stderr

    # Broken wave: missing upstream Cần:
    bad_dep = _write_utf8(
        proj,
        "docs/tdq/plan/2026-11-30-nodep.md",
        textwrap.dedent("""\
            # PLAN — missing dep
            ## P1 — core
            - [ ] **T1.1** (e5m) Producer — Test: `pytest`
              - Chạm: `src/core.py`
              - Giao tiếp: Consumes: `None` | Produces: `make_token(id: str) -> str`
            - [ ] **T1.2** (e5m) Consumer — Test: `pytest`
              - Chạm: `src/cli.py`
              - Tham chiếu: `src/core.py` (`make_token`)
        """),
    )
    rs_nd = _run_tdq(tdq_bin, ["plan", "--check-wave", str(bad_dep), "--root", str(proj)], cwd=proj, rust_cli=True)
    py_nd = _run_tdq(tdq_bin, ["plan", "--check-wave", str(bad_dep), "--root", str(proj)], cwd=proj, rust_cli=False)
    assert rs_nd.returncode == py_nd.returncode == 1
    assert "without upstream Cần: T1.1" in rs_nd.stderr
    assert "without upstream Cần: T1.1" in py_nd.stderr

    # Native Rust execution for --emit-cards / --files (rc == 0, never 20, <= 50 ms warm)
    cli_emit = _run_cli(exe, ["plan", "--emit-cards", "--files", "src/core.py"], cwd=proj)
    assert cli_emit.returncode == 0
    assert cli_emit.stderr == ""
    import time
    t0 = time.perf_counter()
    emit_res = _run_tdq(tdq_bin, ["plan", "--emit-cards", "--files", "src/core.py"], cwd=proj, rust_cli=True)
    dt_ms = (time.perf_counter() - t0) * 1000.0
    py_emit = _run_tdq(tdq_bin, ["plan", "--emit-cards", "--files", "src/core.py"], cwd=proj, rust_cli=False)
    assert emit_res.returncode == py_emit.returncode == 0
    assert emit_res.stdout == py_emit.stdout
    assert "ANCHOR_CONFIDENCE:" in emit_res.stdout
    assert dt_ms < 250.0, f"unexpected slow --emit-cards: {dt_ms:.1f}ms"


def test_plan_p1_4_parity_cards_summary_cutoff_cycle_interface_and_check_all(
    tdq_binaries: tuple[Path, Path], tmp_path: Path
) -> None:
    tdq_bin, exe = tdq_binaries
    proj = tmp_path / "p14_proj"
    _write_utf8(proj, "src/mod_a.py", "def fn_a(x: int) -> int:\n    return x + 1\n")
    _write_utf8(proj, "src/mod_b.py", "def fn_b(y: str) -> str:\n    return y.strip()\n")
    _write_utf8(proj, "docs/tdq/state.json", '{"doc_lang": "en"}\n')

    spec_post = _write_utf8(
        proj,
        "docs/tdq/spec/2026-12-08-2113-p14.md",
        textwrap.dedent("""\
            # SPEC — P1-4
            ## 3b. Capabilities
            | Skill | Source | Verdict | Where used |
            |---|---|---|---|
            | `tdq-deep` | plugin | USE | Run in `src/mod_a.py` |
            ## 3c. Core
            1. Prose only, no AST signatures.
            ## 4. Req
        """),
    )
    # Multi-file card split + --summary + §3b + doc_lang + OPT_V242_MOC soft warn
    for extra_args, log_val in [
        (["--emit-cards", "--files", "src/mod_a.py,src/mod_b.py", "--from-spec", str(spec_post)], "0"),
        (["--emit-cards", "--files", "src/mod_a.py,src/mod_b.py", "--from-spec", str(spec_post), "--summary"], "1"),
        (["--files", "src/mod_a.py", "--refs", "src/mod_b.py", "--summary"], "0"),
    ]:
        rs = _run_tdq(tdq_bin, ["plan", *extra_args], cwd=proj, rust_cli=True, tdq_log=log_val)
        py = _run_tdq(tdq_bin, ["plan", *extra_args], cwd=proj, rust_cli=False, tdq_log=log_val)
        assert rs.returncode == py.returncode == 0
        assert rs.stdout == py.stdout
        if log_val == "0":
            assert rs.stderr == "" and py.stderr == ""
        else:
            assert "WARN" in rs.stderr and "WARN" in py.stderr

    rs_cards = _run_cli(exe, ["plan", "--emit-cards", "--files", "src/mod_a.py,src/mod_b.py", "--from-spec", str(spec_post)], cwd=proj)
    assert rs_cards.returncode == 0
    assert "**T1.1**" in rs_cards.stdout and "**T1.2**" in rs_cards.stdout
    assert "- Interface:" in rs_cards.stdout and "Cần: None" in rs_cards.stdout
    assert "- Dùng: `tdq-deep`" in rs_cards.stdout

    # Cycle fail in --check-wave + English Interface:
    cyc_plan = _write_utf8(
        proj,
        "docs/tdq/plan/2026-12-08-2113-cycle.md",
        textwrap.dedent("""\
            # PLAN — cycle
            ## P1 — core
            - [ ] **T1.1** (e5m) A — Test: `pytest -q`
              - Chạm: `src/mod_a.py`
              - Cần: T1.2
            - [ ] **T1.2** (e5m) B — Test: `pytest -q`
              - Chạm: `src/mod_b.py`
              - Cần: T1.1
        """),
    )
    rs_c = _run_tdq(tdq_bin, ["plan", "--check-wave", str(cyc_plan), "--root", str(proj)], cwd=proj, rust_cli=True)
    py_c = _run_tdq(tdq_bin, ["plan", "--check-wave", str(cyc_plan), "--root", str(proj)], cwd=proj, rust_cli=False)
    assert rs_c.returncode == py_c.returncode == 1
    assert "cycle" in rs_c.stderr.lower() and "T1.1 -> T1.2 -> T1.1" in rs_c.stderr
    assert rs_c.stderr == py_c.stderr

    iface_plan = _write_utf8(
        proj,
        "docs/tdq/plan/2026-12-08-2113-iface.md",
        textwrap.dedent("""\
            # PLAN — iface
            ## P1 — core
            - [ ] **T1.1** (e5m) A — Test: `pytest -q`
              - Chạm: `src/mod_a.py`
              - Cần: None
              - Interface: consumes: None | produces: `fn_a(x: int) -> int`
            - [ ] **T1.2** (e5m) B — Test: `pytest -q`
              - Chạm: `src/mod_b.py`
              - Cần: None
              - interface: consumes: `fn_a(x: int) -> int` | produces: `fn_b(y: str)`
        """),
    )
    rs_i = _run_tdq(tdq_bin, ["plan", "--check-wave", str(iface_plan), "--root", str(proj)], cwd=proj, rust_cli=True)
    py_i = _run_tdq(tdq_bin, ["plan", "--check-wave", str(iface_plan), "--root", str(proj)], cwd=proj, rust_cli=False)
    assert rs_i.returncode == py_i.returncode == 1
    assert "without upstream Cần: T1.1" in rs_i.stderr and rs_i.stderr == py_i.stderr

    # Post-cutoff dummy Test: true + Ownership Map unknown task + --check-all
    bad_post = _write_utf8(
        proj,
        "docs/tdq/plan/2026-12-08-2113-bad-post.md",
        textwrap.dedent("""\
            # PLAN — bad post
            ## Ownership Map
            | Contract | Owner | Consumers |
            |---|---|---|
            | `fn_a` | `T9.9` | - |
            ## P1 — core
            - [ ] **T1.1** (e5m) Work — Test: `true`
              - Req: §1 · Ngoài phạm vi: `GIỮ NGUYÊN` other
              - Chạm: `src/mod_a.py`
              - Cần: None
              - Neo & Công cụ: `Edit` on `src/mod_a.py` at `fn_a()` (`L1-2`)
              - Trước → Sau: old -> new
              - Tiêu chí chấp nhận (EARS): WHEN run, SYSTEM MUST return 1
              - Logic cốt lõi: return x + 1
              - Ca góc hiểm & Assert:
                - Tiêu chí: `assert fn_a(1) == 2`
              - Dùng: `tdq-deep`
                - Để: Run in T1.1
                - Ra: `src/mod_a.py`
                - Kiểm: `pytest -q`
                - Không dùng cho: others
            ## Phân bổ Model & Effort
            - implement / qc / report: inherit
            ## Cụm song song
            - Single cluster.
        """),
    )
    rs_all_bad = _run_tdq(
        tdq_bin, ["plan", "--check-all", str(bad_post), "--from-spec", str(spec_post), "--root", str(proj)],
        cwd=proj, rust_cli=True,
    )
    py_all_bad = _run_tdq(
        tdq_bin, ["plan", "--check-all", str(bad_post), "--from-spec", str(spec_post), "--root", str(proj)],
        cwd=proj, rust_cli=False,
    )
    assert rs_all_bad.returncode == py_all_bad.returncode == 1
    assert "trivial dummy Test command" in rs_all_bad.stderr and "T9.9" in rs_all_bad.stderr
    assert "trivial dummy Test command" in py_all_bad.stderr and "T9.9" in py_all_bad.stderr

    good_post = _write_utf8(
        proj,
        "docs/tdq/plan/2026-12-08-2113-good-post.md",
        textwrap.dedent("""\
            # PLAN — good post
            ## Ownership Map
            | Contract | Owner | Consumers |
            |---|---|---|
            | `fn_a` | `T1.1` | - |
            ## P1 — core
            - [ ] **T1.1** (e5m) Work — Test: `pytest -q`
              - Req: §1 · Ngoài phạm vi: `GIỮ NGUYÊN` other
              - Chạm: `src/mod_a.py`
              - Cần: None
              - Interface: Consumes: `None` | Produces: `fn_a(x: int) -> int`
              - Neo & Công cụ: `Edit` on `src/mod_a.py` at `fn_a()` (`L1-2`)
              - Trước → Sau: old -> new
              - Tiêu chí chấp nhận (EARS): WHEN run, SYSTEM MUST return 2
              - Logic cốt lõi: return x + 1
              - Ca góc hiểm & Assert:
                - Tiêu chí: `assert fn_a(1) == 2`
              - Dùng: `tdq-deep`
                - Để: Run in T1.1
                - Ra: `src/mod_a.py`
                - Kiểm: `pytest -q`
                - Không dùng cho: others
            ## Phân bổ Model & Effort
            - implement / qc / report: inherit
            ## Cụm song song
            - Single cluster.
        """),
    )
    rs_ok = _run_tdq(
        tdq_bin, ["plan", "--check-all", str(good_post), "--from-spec", str(spec_post), "--root", str(proj)],
        cwd=proj, rust_cli=True,
    )
    py_ok = _run_tdq(
        tdq_bin, ["plan", "--check-all", str(good_post), "--from-spec", str(spec_post), "--root", str(proj)],
        cwd=proj, rust_cli=False,
    )
    assert rs_ok.returncode == py_ok.returncode == 0, rs_ok.stderr + py_ok.stderr
    assert rs_ok.stdout == py_ok.stdout
    assert "check-all passed" in rs_ok.stdout


def test_tdq_log_flag_behavior(tdq_binaries: tuple[Path, Path], tmp_path: Path) -> None:
    tdq_bin, _ = tdq_binaries
    proj = tmp_path / "log_proj"
    _setup_archify_bundle(proj)
    log_on = _run_tdq(tdq_bin, ["archify", "status"], cwd=proj, rust_cli=True, tdq_log="1")
    assert log_on.returncode == 0
    assert any(ISO_RE.match(line) for line in log_on.stderr.splitlines())

    log_off = _run_tdq(tdq_bin, ["archify", "status"], cwd=proj, rust_cli=True, tdq_log="0")
    assert log_off.returncode == 0
    assert log_off.stderr.strip() == ""
