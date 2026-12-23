#!/usr/bin/env python3
"""Compile TDQ-Workflow v2.5.0 source into plugins/tdq-workflow-agy/."""
import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from patches import (
    agy_dispatch,
    agy_hooks,
    agy_launchers,
    agy_manifests,
    cli_fixes_a,
    cli_fixes_b,
    common_utils,
    skills_and_agents,
)

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
_EXTERNAL_UPSTREAM_ENV = os.environ.get("TDQ_EXTERNAL_UPSTREAM", "").strip()
DEFAULT_UPSTREAM = (
    WORKSPACE_ROOT
    if (WORKSPACE_ROOT / "portable_src").is_dir() and (WORKSPACE_ROOT / "hooks" / "scripts").is_dir()
    else (Path(_EXTERNAL_UPSTREAM_ENV) if _EXTERNAL_UPSTREAM_ENV else WORKSPACE_ROOT)
)
PLUGIN_OUT = WORKSPACE_ROOT / "plugins" / "tdq-workflow-agy"
_BINARY_TARGETS: tuple[tuple[str, str], ...] = (
    ("windows", "tdq-dispatch.exe"),
    ("linux", "tdq-dispatch-linux-x86_64"),
    ("darwin", "tdq-dispatch-darwin-arm64"),
    ("darwin", "tdq-dispatch-darwin-x64"),
)
_OPTIONAL_BINARY_TARGETS: tuple[tuple[str, str], ...] = ()
_TARGET_TRIPLE_MAP: dict[str, str] = {
    "tdq-dispatch.exe": "x86_64-pc-windows-msvc",
    "tdq-dispatch-linux-x86_64": "x86_64-unknown-linux-musl",
    "tdq-dispatch-darwin-arm64": "aarch64-apple-darwin",
    "tdq-dispatch-darwin-x64": "x86_64-apple-darwin",
}
_VERSION_RE = re.compile(r"\b(\d+\.\d+(?:\.\d+)*)\b")
_LEAKED_PATH_NEEDLES: tuple[str, ...] = (
    "Users\\admin",
    "Users/admin",
    "Add_on_for_claude",
)
_MAGIC_PREFIXES: dict[str, tuple[bytes, ...]] = {
    "windows": (b"MZ",),
    "linux": (b"\x7fELF",),
    "darwin": (
        b"\xcf\xfa\xed\xfe",
        b"\xfe\xed\xfa\xcf",
        b"\xce\xfa\xed\xfe",
        b"\xca\xfe\xba\xbe",
    ),
}


def _log(message: str) -> None:
    """Emit an ISO-timestamped diagnostic line to stderr unless TDQ_LOG=0."""
    if os.environ.get("TDQ_LOG", "1") != "0":
        stamp = datetime.now().isoformat(timespec="seconds")
        print(f"[{stamp}] build_agy_plugin: {message}", file=sys.stderr)


def verify_binary_magic(path: Path, target: str) -> bool:
    """Validate binary header bytes against expected target OS magic prefixes."""
    prefixes = _MAGIC_PREFIXES.get(target)
    if prefixes is None:
        return False
    candidate = Path(path)
    if not candidate.is_file():
        return False
    try:
        with candidate.open("rb") as fh:
            header = fh.read(4)
    except OSError:
        return False
    if not header:
        return False
    return any(header.startswith(prefix) for prefix in prefixes)


def _current_host_os() -> str:
    """Return normalized target OS key for the currently executing host."""
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "darwin"
    if sys.platform.startswith("linux"):
        return "linux"
    return sys.platform


def _is_host_target(target_os: str, bin_name: str) -> bool:
    """Return True when (target_os, bin_name) matches the current host OS and arch."""
    host_os = _current_host_os()
    if target_os != host_os:
        return False
    if host_os != "darwin":
        return True
    is_arm = platform.machine().lower() in ("arm64", "aarch64")
    if bin_name == "tdq-dispatch-darwin-arm64":
        return is_arm
    if bin_name == "tdq-dispatch-darwin-x64":
        return not is_arm
    return True


def _is_host_binary_path(bin_path: Path) -> bool:
    """Return True when bin_path targets the currently executing host OS and arch."""
    name = bin_path.name
    for target_os, target_name in _BINARY_TARGETS:
        if target_name == name:
            return _is_host_target(target_os, name)
    return name == "tdq-dispatch" and _current_host_os() != "windows"


def _extract_version_str(raw_text: str) -> str | None:
    """Extract semantic version from non-JSON first line of `--version` or metadata."""
    lines = raw_text.strip().splitlines()
    first_line = lines[0].strip() if lines else ""
    if not first_line or first_line.startswith("{"):
        return None
    match = _VERSION_RE.search(first_line)
    return match.group(1) if match else None


def _versions_match(actual: str, expected: str) -> bool:
    """Return True when actual version matches expected version on segment boundaries."""
    exp = expected.strip().lstrip("v")
    act = actual.strip().lstrip("v")
    if not exp:
        return False
    return act == exp or act.startswith((f"{exp}.", f"{exp}-", f"{exp}+"))


def _probe_host_binary_version(bin_path: Path, expected_version: str) -> tuple[bool, str]:
    """Run `<bin> --version` on the host binary and validate against expected_version."""
    kw: dict[str, object] = {
        "input": "",
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 5,
    }
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        proc = subprocess.run([str(bin_path), "--version"], check=False, **kw)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, f"--version failed: {exc}"
    if proc.returncode != 0:
        return False, f"--version exited {proc.returncode}"
    actual = _extract_version_str(proc.stdout or "")
    if actual is None:
        return False, "legacy or unparseable --version output"
    if not _versions_match(actual, expected_version):
        return False, f"version skew: got {actual}, expected {expected_version}"
    return True, actual


def _verify_cross_binary_version(
    bin_path: Path, expected_version: str, bin_versions_map: dict[str, object] | None
) -> tuple[bool, str]:
    """Validate a cross-OS binary against its bin-versions.json metadata entry."""
    if not isinstance(bin_versions_map, dict):
        return False, f"missing bin-versions.json metadata for {bin_path.name}"
    nested = bin_versions_map.get("binaries")
    table = nested if isinstance(nested, dict) else bin_versions_map
    entry = table.get(bin_path.name)
    if entry is None:
        return False, f"missing {bin_path.name} entry in bin-versions.json"
    if isinstance(entry, str):
        raw_ver, expected_sha = entry, None
    elif isinstance(entry, dict):
        raw_ver = str(entry.get("version") or entry.get("version_output") or "")
        expected_sha = entry.get("sha256")
    else:
        return False, f"invalid bin-versions.json entry for {bin_path.name}"
    actual = _extract_version_str(raw_ver)
    if actual is None or not _versions_match(actual, expected_version):
        return False, f"version skew: got {actual or raw_ver!r}, expected {expected_version!r}"
    if isinstance(expected_sha, str) and expected_sha.strip():
        actual_sha = hashlib.sha256(bin_path.read_bytes()).hexdigest()
        if actual_sha.lower() != expected_sha.strip().lower():
            return False, f"sha256 mismatch for {bin_path.name}"
    return True, actual


def verify_binary_version(
    bin_path: Path,
    expected_version: str,
    bin_versions_map: dict[str, object] | None = None,
) -> bool:
    """Verify host binary via `--version` or cross-OS binary via bin-versions.json."""
    candidate = Path(bin_path)
    if not candidate.is_file():
        _log(f"version check failed for {candidate.name}: file missing")
        return False
    if _is_host_binary_path(candidate):
        ok, detail = _probe_host_binary_version(candidate, expected_version)
    else:
        ok, detail = _verify_cross_binary_version(candidate, expected_version, bin_versions_map)
    if not ok:
        _log(f"version check failed for {candidate.name}: {detail}")
    return ok


def _load_bin_versions_map(*dirs: Path | None) -> dict[str, object] | None:
    """Load merged bin-versions.json metadata from candidate binary directories."""
    merged: dict[str, object] = {}
    for folder in reversed(dirs):
        if folder is None:
            continue
        meta_path = folder / "bin-versions.json"
        if not meta_path.is_file():
            continue
        try:
            data = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            nested = data.get("binaries")
            merged.update(nested if isinstance(nested, dict) else data)
    return merged or None


def _expected_plugin_version(upstream: Path, stage_bin: Path) -> str:
    """Read expected plugin version from staged plugin.json, upstream manifest, or default."""
    for manifest in (
        stage_bin.parent / "plugin.json",
        upstream / ".claude-plugin" / "plugin.json",
    ):
        if not manifest.is_file():
            continue
        try:
            ver = json.loads(manifest.read_text(encoding="utf-8")).get("version")
            if isinstance(ver, str) and ver.strip():
                return ver.strip()
        except (OSError, ValueError):
            continue
    return agy_manifests.PLUGIN_VERSION


def _rust_binary_stale(rust_crate_dir: Path, rust_exe: Path) -> bool:
    """Return True when rust_exe is missing or older than Cargo.toml / src/*.rs."""
    if not rust_exe.is_file():
        return True
    exe_mtime = rust_exe.stat().st_mtime
    sources = [rust_crate_dir / "Cargo.toml", *list((rust_crate_dir / "src").rglob("*.rs"))]
    return any(src.is_file() and src.stat().st_mtime > exe_mtime for src in sources)


def _build_host_rust_binary(rust_crate_dir: Path, host_os: str) -> Path:
    """Build release Rust dispatcher for current host OS when missing or stale."""
    exe_name = "tdq-dispatch.exe" if host_os == "windows" else "tdq-dispatch"
    env_dir = os.environ.get("CARGO_TARGET_DIR", "").strip()
    base_target = Path(env_dir) if env_dir else (rust_crate_dir / "target")
    rust_exe = base_target / "release" / exe_name
    manifest = rust_crate_dir / "Cargo.toml"
    if manifest.is_file() and _rust_binary_stale(rust_crate_dir, rust_exe):
        _log(f"building native {host_os} binary via cargo build --release")
        kw: dict[str, object] = {}
        if os.name == "nt":
            kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.run(
            ["cargo", "build", "--manifest-path", str(manifest), "--release"],
            check=True,
            **kw,
        )
    return rust_exe


def _resolve_binary_source(
    target_os: str,
    bin_name: str,
    host_os: str,
    rust_exe: Path | None,
    prebuilt_dir: Path,
    existing_output_bin: Path,
    upstream_plugin_bin: Path | None = None,
    upstream_root_bin: Path | None = None,
) -> Path | None:
    """Resolve a magic-verified binary path for target_os without cross-OS copying."""
    candidates: list[Path] = [prebuilt_dir / bin_name]
    if upstream_root_bin is not None:
        candidates.append(upstream_root_bin / bin_name)
    if target_os == host_os and rust_exe is not None:
        candidates.append(rust_exe)
    candidates.append(existing_output_bin / bin_name)
    if upstream_plugin_bin is not None:
        candidates.append(upstream_plugin_bin / bin_name)
    for cand in candidates:
        if not cand.is_file():
            continue
        if verify_binary_magic(cand, target_os):
            return cand
        _log(f"rejected {bin_name} at {cand}: invalid magic bytes for {target_os}")
        return None
    return None


def _has_valid_host_binary(
    search_dirs: tuple[Path, ...],
    target_version: str,
    bin_versions_map: dict[str, object] | None,
) -> bool:
    """Return True when a host binary in search_dirs passes magic and version checks."""
    for target_os, bin_name in _BINARY_TARGETS:
        if not _is_host_target(target_os, bin_name):
            continue
        for folder in search_dirs:
            cand = folder / bin_name
            if (
                cand.is_file()
                and verify_binary_magic(cand, target_os)
                and verify_binary_version(cand, target_version, bin_versions_map=bin_versions_map)
            ):
                return True
    return False


def _stage_optional_binaries(
    staged: dict[str, Path],
    stage_bin: Path,
    host_os: str,
    rust_exe: Path | None,
    prebuilt_dir: Path,
    existing_output_bin: Path,
    upstream_plugin_bin: Path,
    upstream_root_bin: Path | None = None,
) -> None:
    """Stage optional cross-architecture Rust binaries when available."""
    for target_os, bin_name in _OPTIONAL_BINARY_TARGETS:
        source = _resolve_binary_source(
            target_os,
            bin_name,
            host_os,
            rust_exe,
            prebuilt_dir,
            existing_output_bin,
            upstream_plugin_bin=upstream_plugin_bin,
            upstream_root_bin=upstream_root_bin,
        )
        if source is None:
            continue
        dest = stage_bin / bin_name
        shutil.copy2(source, dest)
        if os.name != "nt":
            os.chmod(dest, 0o755)
        staged[f"{target_os}_optional_{bin_name}"] = dest


def _stage_single_binary(
    target_os: str, bin_name: str, host_os: str, rust_exe: Path | None,
    prebuilt_dir: Path, existing_output_bin: Path, upstream_plugin_bin: Path,
    stage_bin: Path, expected_version: str, allow_host_only_skew: bool,
    bin_versions_map: dict[str, object] | None, failures: list[str],
    upstream_root_bin: Path | None = None,
) -> Path | None:
    """Resolve, copy, magic-verify, and version-verify one target Rust binary."""
    is_host = _is_host_target(target_os, bin_name)
    source = _resolve_binary_source(
        target_os, bin_name, host_os, rust_exe, prebuilt_dir, existing_output_bin,
        upstream_plugin_bin=upstream_plugin_bin, upstream_root_bin=upstream_root_bin,
    )
    if source is None:
        if allow_host_only_skew and not is_host:
            _log(f"WARNING: skipping missing cross-OS binary {bin_name} (--allow-host-only-skew)")
            return None
        failures.append(
            f"{bin_name} (expected OS: {target_os}; checked "
            f"{prebuilt_dir / bin_name} and {existing_output_bin / bin_name})"
        )
        return None
    dest = stage_bin / bin_name
    if source.resolve() != dest.resolve():
        shutil.copy2(source, dest)
    if os.name != "nt":
        os.chmod(dest, 0o755)
    if not verify_binary_magic(dest, target_os):
        failures.append(f"{bin_name} (expected OS: {target_os}; staged {dest} failed magic check)")
        return None
    meta_map = bin_versions_map
    if meta_map is None:
        meta_map = _load_bin_versions_map(
            source.parent, prebuilt_dir, upstream_root_bin, existing_output_bin, upstream_plugin_bin
        )
    if not verify_binary_version(dest, expected_version, bin_versions_map=meta_map):
        if is_host or not allow_host_only_skew:
            failures.append(
                f"{bin_name} (expected OS: {target_os}; failed bin-versions/version check for {expected_version})"
            )
            return None
        _log(f"WARNING: cross-OS binary {bin_name} version check bypassed (--allow-host-only-skew)")
    _log(f"staged {target_os} binary {bin_name} from {source}")
    return dest


def _stage_rust_binaries(
    upstream: Path,
    stage_bin: Path,
    existing_output_bin: Path,
    *,
    expected_version: str | None = None,
    allow_host_only_skew: bool = False,
    bin_versions_map: dict[str, object] | None = None,
) -> dict[str, Path]:
    """Stage, magic-verify, and version-verify native binaries for all 4 target OS/arches."""
    stage_bin.mkdir(parents=True, exist_ok=True)
    host_os = _current_host_os()
    rust_crate_dir = upstream / "hooks" / "rust" / "tdq-dispatch"
    prebuilt_dir = rust_crate_dir / "prebuilt"
    upstream_root_bin = upstream / "bin"
    upstream_plugin_bin = upstream / "plugins" / "tdq-workflow-agy" / "bin"
    target_version = expected_version or _expected_plugin_version(upstream, stage_bin)
    rust_exe = (
        None
        if _has_valid_host_binary((prebuilt_dir, upstream_root_bin), target_version, bin_versions_map)
        else _build_host_rust_binary(rust_crate_dir, host_os)
    )

    staged: dict[str, Path] = {}
    failures: list[str] = []
    for target_os, bin_name in _BINARY_TARGETS:
        dest = _stage_single_binary(
            target_os, bin_name, host_os, rust_exe, prebuilt_dir, existing_output_bin,
            upstream_plugin_bin, stage_bin, target_version, allow_host_only_skew,
            bin_versions_map, failures, upstream_root_bin=upstream_root_bin,
        )
        if dest is not None:
            staged[bin_name] = dest
    if failures:
        detail = "; ".join(failures)
        raise RuntimeError(
            f"Missing/skewed multi-OS Rust binaries (populate prebuilt/ or --allow-host-only-skew): {detail}"
        )
    if staged:
        merged = bin_versions_map or _load_bin_versions_map(
            prebuilt_dir, upstream_root_bin, existing_output_bin, upstream_plugin_bin
        )
        write_bin_metadata_files(stage_bin, target_version, existing_meta=merged)
    return staged


def _entry_for_bin_meta(
    bin_path: Path, target_os: str, expected_version: str, existing_meta: dict[str, object] | None
) -> tuple[str, dict[str, str]]:
    """Compute SHA-256 and version metadata entry for one binary in bin_dir."""
    digest = hashlib.sha256(bin_path.read_bytes()).hexdigest()
    triple = _TARGET_TRIPLE_MAP[bin_path.name]
    prior = (existing_meta or {}).get(bin_path.name) if isinstance(existing_meta, dict) else None
    if _is_host_target(target_os, bin_path.name):
        ok, detail = _probe_host_binary_version(bin_path, expected_version)
        if not ok:
            raise RuntimeError(f"Host binary {bin_path.name} version error: {detail}")
        return digest, {"version": detail, "version_output": f"tdq-dispatch {detail}", "sha256": digest, "target": triple}
    ver_str = str(prior.get("version") or "") if isinstance(prior, dict) else (prior if isinstance(prior, str) else "")
    ver = _extract_version_str(ver_str) or expected_version
    ver_out = str(prior.get("version_output") or f"tdq-dispatch {ver}") if isinstance(prior, dict) else f"tdq-dispatch {ver}"
    return digest, {"version": ver, "version_output": ver_out, "sha256": digest, "target": triple}


def write_bin_metadata_files(
    bin_dir: Path, expected_version: str, existing_meta: dict[str, object] | None = None
) -> tuple[Path, Path]:
    """Write merged bin-versions.json and SHA256SUMS for present _BINARY_TARGETS binaries."""
    meta_out: dict[str, dict[str, str]] = {}
    sum_lines: list[str] = []
    for target_os, bin_name in _BINARY_TARGETS:
        cand = bin_dir / bin_name
        if not cand.is_file():
            continue
        if not verify_binary_magic(cand, target_os):
            raise RuntimeError(f"Invalid magic bytes for {cand.name} ({target_os})")
        digest, entry = _entry_for_bin_meta(cand, target_os, expected_version, existing_meta)
        meta_out[bin_name] = entry
        sum_lines.append(f"{digest}  {bin_name}")
    ver_path = bin_dir / "bin-versions.json"
    sums_path = bin_dir / "SHA256SUMS"
    common_utils.write_utf8(ver_path, json.dumps(meta_out, indent=2, ensure_ascii=False) + "\n")
    common_utils.write_utf8(sums_path, "\n".join(sum_lines) + ("\n" if sum_lines else ""))
    return ver_path, sums_path


def _upstream_sha(upstream: Path) -> str:
    """Read upstream HEAD commit hash cleanly without mutating upstream."""
    kw = {"capture_output": True, "text": True, "encoding": "utf-8", "timeout": 15}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    res = subprocess.run(
        ["git", "-C", str(upstream), "rev-parse", "--short", "HEAD"], check=False, **kw
    )
    return res.stdout.strip() if res.returncode == 0 else "unknown"


def check_reference_md_budgets(root: Path, limit_bytes: int = 24000) -> tuple[int, list[str]]:
    """Verify every skills/*/references/**/*.md file stays strictly below limit_bytes."""
    checked = 0
    violations: list[str] = []
    for path in sorted(root.glob("skills/*/references/**/*.md")):
        checked += 1
        size = len(path.read_bytes())
        if size >= limit_bytes:
            rel = path.relative_to(root).as_posix()
            violations.append(f"{rel}: {size} bytes >= {limit_bytes}")
    return checked, violations


def _scan_text_leaks(path: Path, root: Path, needles: tuple[str, ...]) -> list[str]:
    """Return portability violation messages for any forbidden substring found in path."""
    text = path.read_text(encoding="utf-8", errors="replace")
    rel = path.relative_to(root).as_posix()
    return [f"{rel}: leaked {needle!r}" for needle in needles if needle in text]


def _check_unwrapped_mcp_servers(mcp_file: Path) -> list[str]:
    """Ensure staged mcp_config.json entries do not pre-bake Caveman wrappers."""
    if not mcp_file.is_file():
        return []
    mcp_data = json.loads(mcp_file.read_text(encoding="utf-8"))
    violations: list[str] = []
    for srv_name, entry in (mcp_data.get("mcpServers") or {}).items():
        raw_args = entry.get("args") if isinstance(entry, dict) else []
        if "caveman" in [str(item) for item in (raw_args or [])]:
            violations.append(f"mcp_config.json: server {srv_name} must remain unwrapped")
    return violations


def check_bundle_portability(root: Path) -> list[str]:
    """Check runtime manifests, Node launchers, and skills for leaked paths or pre-baked wrappers."""
    violations: list[str] = []
    runtime_files = [
        p for p in (root / "mcp_config.json", root / "hooks.json") if p.is_file()
    ] + sorted((root / "scripts").glob("*.mjs"))
    for path in runtime_files:
        violations.extend(_scan_text_leaks(path, root, (*_LEAKED_PATH_NEEDLES, "sys.executable")))
    for path in sorted((root / "skills").rglob("*")):
        if path.is_file():
            violations.extend(_scan_text_leaks(path, root, _LEAKED_PATH_NEEDLES))
    violations.extend(_check_unwrapped_mcp_servers(root / "mcp_config.json"))
    return violations


def _check_node_scripts(stage: Path) -> int:
    """Validate Node ESM syntax of every staged scripts/*.mjs file when Node is present."""
    mjs_files = sorted((stage / "scripts").glob("*.mjs"))
    if not shutil.which("node"):
        return 0
    kw_node: dict[str, object] = {"capture_output": True, "text": True}
    if os.name == "nt":
        kw_node["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    for mjs in mjs_files:
        chk = subprocess.run(["node", "--check", str(mjs)], check=False, **kw_node)
        if chk.returncode != 0:
            raise RuntimeError(f"Node syntax error in {mjs.name}: {chk.stderr}")
    return len(mjs_files)


def check_domain_pack_defaults(root: Path) -> tuple[int, list[str]]:
    """Validate staged scripts/defaults/domains/*.json files are pure-ASCII LF JSON objects."""
    domains_dir = root / "scripts" / "defaults" / "domains"
    if not domains_dir.is_dir():
        return 0, []
    packs = sorted(domains_dir.glob("*.json"))
    if not packs:
        return 0, ["scripts/defaults/domains: no domain pack JSON files found"]
    violations: list[str] = []
    for path in packs:
        rel = path.relative_to(root).as_posix()
        raw = path.read_bytes()
        if b"\r" in raw:
            violations.append(f"{rel}: CRLF or CR line endings detected (expected LF)")
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            violations.append(f"{rel}: invalid UTF-8 ({exc})")
            continue
        if not text.isascii():
            violations.append(f"{rel}: non-ASCII character detected")
            continue
        try:
            data = json.loads(text)
        except ValueError as exc:
            violations.append(f"{rel}: invalid JSON ({exc})")
            continue
        if not isinstance(data, dict):
            violations.append(f"{rel}: root JSON value must be an object")
    return len(packs), violations


def _check_readonly_reviewer(stage: Path) -> list[str]:
    """Ensure staged tdq-reviewer.md declares zero write or command tools."""
    reviewer = stage / "agents" / "tdq-reviewer.md"
    if not reviewer.is_file():
        return []
    text = reviewer.read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("tools:"):
            for banned in ("edit_file", "write_file", "run_command", "Edit", "Write", "Bash"):
                if banned in line:
                    return [f"agents/tdq-reviewer.md: forbidden write/command tool {banned!r}"]
            break
    return []


def _copy_upstream_assets(upstream: Path, stage: Path) -> dict[str, int]:
    """Copy runtime scripts, domain defaults, hooks, skills, agents, and config into stage."""
    n_scripts = common_utils.copy_clean_tree(
        upstream / "scripts", stage / "scripts", exclude_names=common_utils.EXCLUDED_SCRIPTS
    )
    domains_src = upstream / "scripts" / "defaults" / "domains"
    if not domains_src.is_dir():
        alt = upstream / "plugins" / "tdq-workflow-agy" / "scripts" / "defaults" / "domains"
        if alt.is_dir():
            domains_src = alt
    domains_dst = stage / "scripts" / "defaults" / "domains"
    n_domains = common_utils.copy_clean_tree(domains_src, domains_dst) if domains_src.is_dir() else 0
    hooks_src = upstream / "hooks" / "scripts"
    n_hooks = (
        common_utils.copy_clean_tree(
            hooks_src, stage / "hooks" / "scripts", exclude_names=common_utils.EXCLUDED_AGY_HOOKS
        )
        if hooks_src.is_dir()
        else 0
    )
    n_skills = common_utils.copy_clean_tree(upstream / "skills", stage / "skills")
    n_agents = common_utils.copy_clean_tree(upstream / "agents", stage / "agents")
    config_src = upstream / "tdq-config.json"
    if config_src.is_file():
        shutil.copy2(config_src, stage / "tdq-config.json")
    return {
        "scripts": n_scripts,
        "domain_packs": n_domains,
        "hooks": n_hooks,
        "skills_files": n_skills,
        "agents": n_agents,
    }


def _verify_staged_bundle(stage: Path) -> tuple[int, int, int, int, int]:
    """Run compile/AST, Node ESM syntax, markdown budget, domain, and portability checks."""
    py_count, ast_errors = common_utils.verify_all_py_ast(stage)
    if ast_errors:
        raise RuntimeError("Python AST errors:\n" + "\n".join(ast_errors))
    mjs_count = _check_node_scripts(stage)
    md_count, md_violations = common_utils.check_md_byte_budgets(stage)
    if md_violations:
        raise RuntimeError("Markdown byte budget exceeded:\n" + "\n".join(md_violations))
    ref_count, ref_violations = check_reference_md_budgets(stage)
    if ref_violations:
        raise RuntimeError("Reference markdown byte budget exceeded:\n" + "\n".join(ref_violations))
    dom_count, dom_violations = check_domain_pack_defaults(stage)
    if dom_violations:
        raise RuntimeError("Domain pack defaults validation failed:\n" + "\n".join(dom_violations))
    reviewer_errors = _check_readonly_reviewer(stage)
    if reviewer_errors:
        raise RuntimeError("Reviewer permission errors:\n" + "\n".join(reviewer_errors))
    portability_errors = check_bundle_portability(stage)
    if portability_errors:
        raise RuntimeError("Bundle portability errors:\n" + "\n".join(portability_errors))
    return py_count, mjs_count, md_count, ref_count, dom_count


def _apply_stage_transforms(
    upstream: Path, stage: Path, legacy_upstream: bool = False
) -> None:
    """Apply manifests, optional legacy CLI/M01-M20 transforms, launchers, and token lock."""
    if legacy_upstream:
        cli_fixes_a.apply_all(stage / "scripts")
        cli_fixes_b.apply_all(stage / "scripts")
    agy_manifests.generate_plugin_json(stage)
    agy_manifests.generate_logo_svg(stage)
    agy_manifests.generate_hooks_json(stage)
    agy_manifests.generate_mcp_config(stage)
    agy_manifests.generate_two_tier_rules(stage)
    is_legacy_upstream = (
        (upstream / "hooks" / "scripts").is_dir()
        or (upstream / ".claude-plugin").is_dir()
    )
    if is_legacy_upstream:
        skills_and_agents.transform_skills(stage)
        skills_and_agents.transform_agents(stage)
    hooks_stage = stage / "hooks" / "scripts"
    if hooks_stage.is_dir():
        agy_hooks.apply_all(hooks_stage)
        agy_dispatch.apply_dispatch(hooks_stage)
    skills_and_agents.relock_token_budget(stage, repo_root=upstream)
    agy_launchers.generate_launchers(stage)


def build(
    upstream: Path = DEFAULT_UPSTREAM,
    output: Path = PLUGIN_OUT,
    allow_host_only_skew: bool = False,
    legacy_upstream: bool = False,
) -> dict:
    """Compile the full standalone Antigravity native plugin and return verification stats."""
    if not (upstream / "scripts").is_dir() or not (upstream / "skills").is_dir():
        raise FileNotFoundError(f"Upstream TDQ-Workflow repo not found at {upstream}")

    sha = _upstream_sha(upstream)
    _log(f"compiling bundle upstream={upstream} sha={sha} -> {output}")
    with tempfile.TemporaryDirectory() as tmpdir:
        stage = Path(tmpdir)
        copied = _copy_upstream_assets(upstream, stage)
        _apply_stage_transforms(upstream, stage, legacy_upstream=legacy_upstream)
        _stage_rust_binaries(
            upstream, stage / "bin", output / "bin", allow_host_only_skew=allow_host_only_skew
        )
        agy_manifests.generate_manifest_and_readme(stage, sha)
        py_count, mjs_count, md_count, ref_count, dom_count = _verify_staged_bundle(stage)
        common_utils.sync_tree_inplace(stage, output)

    _log(
        f"build ok sha={sha} py={py_count} mjs={mjs_count} "
        f"md={md_count} ref_md={ref_count} domains={dom_count}"
    )
    return {
        "upstream": str(upstream),
        "upstream_sha": sha,
        "output": str(output),
        "copied": copied,
        "ast_checked_py": py_count,
        "mjs_checked": mjs_count,
        "md_checked_budget": md_count,
        "ref_md_checked_budget": ref_count,
        "domain_packs_verified": dom_count,
        "status": "OK",
    }


def _parse_sha256sums(sums_path: Path) -> dict[str, str]:
    """Parse `<hex>  <filename>` entries from SHA256SUMS file."""
    if not sums_path.is_file():
        return {}
    parsed: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            parsed[parts[1].lstrip("*")] = parts[0].lower()
    return parsed


def _verify_bin_dir_strict(
    bin_dir: Path, expected_version: str, meta_map: dict[str, object] | None, ref_hashes: dict[str, str]
) -> None:
    """Strictly verify all 4 target binaries in `bin_dir` (no skew permitted)."""
    sums = _parse_sha256sums(bin_dir / "SHA256SUMS")
    local_meta = _load_bin_versions_map(bin_dir) or meta_map
    for target_os, bin_name in _BINARY_TARGETS:
        cand = bin_dir / bin_name
        if not verify_binary_magic(cand, target_os):
            raise RuntimeError(f"Missing or invalid magic binary: {cand}")
        if not verify_binary_version(cand, expected_version, bin_versions_map=local_meta):
            raise RuntimeError(f"Version/metadata mismatch for {cand} (expected {expected_version})")
        digest = hashlib.sha256(cand.read_bytes()).hexdigest().lower()
        if sums and sums.get(bin_name) != digest:
            raise RuntimeError(f"SHA256SUMS mismatch for {cand}")
        prev = ref_hashes.setdefault(bin_name, digest)
        if prev != digest:
            raise RuntimeError(f"Binary parity mismatch across dirs for {cand}")


def verify_release_bundle(upstream: Path = DEFAULT_UPSTREAM, output: Path = PLUGIN_OUT) -> dict:
    """Strictly verify 4/4 Rust binaries, metadata, bundle integrity, and 0 .pyc without skew."""
    if not (output / "plugin.json").is_file():
        raise FileNotFoundError(f"Compiled plugin missing at {output}")
    expected_version = _expected_plugin_version(upstream, output / "bin")
    prebuilt = upstream / "hooks" / "rust" / "tdq-dispatch" / "prebuilt"
    meta_map = _load_bin_versions_map(output / "bin", prebuilt, upstream / "bin")
    if not meta_map:
        raise RuntimeError("Missing bin-versions.json metadata across bin/ and prebuilt/")
    ref_hashes: dict[str, str] = {}
    for bin_dir in (output / "bin", prebuilt, upstream / "bin"):
        _verify_bin_dir_strict(bin_dir, expected_version, meta_map, ref_hashes)
    _verify_staged_bundle(output)
    pyc_left = [str(p) for p in output.rglob("*.pyc")]
    if pyc_left:
        raise RuntimeError(f"Found forbidden .pyc artifacts in output: {pyc_left[:5]}")
    return {"status": "OK", "version": expected_version, "targets_verified": len(ref_hashes), "output": str(output)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compile TDQ-Workflow v2.5.0 into Antigravity plugin.")
    ap.add_argument("--upstream", type=Path, default=DEFAULT_UPSTREAM, help="Source TDQ-Workflow directory.")
    ap.add_argument("--output", type=Path, default=PLUGIN_OUT, help="Destination compiled plugin directory.")
    ap.add_argument("--verify", action="store_true", help="Strictly verify 4/4 Rust binaries and bundle parity.")
    ap.add_argument(
        "--allow-host-only-skew",
        action="store_true",
        help="Warn and allow missing/unprobed cross-OS binaries in local dev builds while still verifying host binary --version.",
    )
    ap.add_argument(
        "--legacy-upstream",
        action="store_true",
        help="Run legacy cli_fixes_a/b upstream script transforms (disabled by default on modern SSOT builds).",
    )
    args = ap.parse_args(argv)
    try:
        stats = (
            verify_release_bundle(upstream=args.upstream, output=args.output)
            if args.verify
            else build(
                upstream=args.upstream,
                output=args.output,
                allow_host_only_skew=args.allow_host_only_skew,
                legacy_upstream=args.legacy_upstream,
            )
        )
    except (OSError, RuntimeError, FileNotFoundError) as exc:
        _log(f"ERROR: {exc}")
        return 1
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
