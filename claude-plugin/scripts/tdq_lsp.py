#!/usr/bin/env python3
"""Diagnose the agent-lsp setup of the machine and of this project (stdlib only).

Sub-commands:
  check      — run the diagnostic ladder and print one line per rung (alias `kiem`)
  module     — print the LSP modules of the project and the status of each
  kich-ban   — write and print the MCP script of every module still blocking rung 8
  ghi-kiem   — record the reference count `find_references` returned for one module

The ladder (`kiem`):
  1. the `agent-lsp` binary is on PATH
  2. the `lsp` MCP server is registered for Claude Code
  3. a language server exists for every language this project actually uses, and really starts
     (`agent-lsp doctor` run in the project)
  4. the `mcp__lsp__*` tools are allowed without a prompt
  5. an outside plugin hook pushing a different search order (added at T1.2)
  6. the import-root config each language needs
  7. the graphify graph the third search layer reads (added 2026-09-28)
  8. every LSP module (language, root) of the project proven through the MCP path the agent uses
     (added 0.59.0, `lsp_module.py`) — `agent-lsp doctor` reported healthy in all three failures
     measured 2026-10-07, so only a real `start_lsp` → `find_references` round proves a module
Then the three-layer smoke test (grep, LSP, graphify each asked one real question), and
ONE total line: ĐẠT only when no rung blocks AND every layer answered. There is deliberately no
"ladder only" mode — having one is how a smoke failure went unseen on 2026-10-02.

Exit codes of `check`: 0 total ĐẠT · 3 an actionable rung is missing · 4 rungs fine but a smoke
layer could not answer.

Principles:
- **This script NEVER installs anything.** A missing rung prints the exact command; a human
  approves it and runs it.
- Rungs 1–4 and 8 are actionable → a gap makes the exit code 3. Rungs 5 and 7 only warn, and rung 6
  warns unless a config the language server silently needs is missing: search still works
  through agent-lsp and grep without them.
- lumen was rung 5 until 0.58.0; it was removed with the semantic layer (measured 2026-10-07:
  12 concept questions on two repos, no significant loss without it).
- The log service is on by default to stderr (ISO timestamp), off with `--khong-log` or TDQ_LOG=0.

Env: TDQ_PROJECT_DIR anchors the project; TDQ_LOG=0 silences the log.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from contextvars import ContextVar
import functools
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import caveman_config  # noqa: E402
import utf8_io  # noqa: E402,F401 — imported for its side effect: stdout/stderr become UTF-8
import tdq_ten_lenh  # noqa: E402
import tdq_readiness  # noqa: E402

CHECK_TIMEOUT = 20
MCP_SERVER_NAME = "lsp"
TOOL_PATTERN = "mcp__lsp__"
# Upstream ships `install.sh | sh`, which refuses Windows (`uname` only knows darwin/linux). The
# setup script installs from the GitHub release instead — every OS, SHA256-checked, no shell.
INSTALL_AGENT_LSP = "python3 scripts/tdq_setup.py  (tải bản phát hành agent-lsp, kiểm SHA256, đặt vào ~/.local/bin)"
EXIT_OK = 0
EXIT_THIEU = 3
EXIT_SMOKE = 4
# `agent-lsp doctor` starts every declared language server for real; measured 6.0 s for 14 servers
# (setup_status.py), so 90 s is generous without letting a hung server stall the ladder.
TIMEOUT_DOCTOR = 90
# How much of a failed server's `Error:` line rung 3 quotes — enough to name the cause.
DAI_LOI_DOCTOR = 100
# `agent-lsp doctor` prints one block per server: "● <lang> (<binary>)", then "Status:"/"Error:".
_RE_DOCTOR_DAU = re.compile(r"^\s*●\s+(?P<lang>\S+)\s+\(")
_RE_DOCTOR_TRUONG = re.compile(r"^\s+(?P<khoa>Status|Error):\s*(?P<gia_tri>.*)$")
PLUGIN_NHA = "tdq-workflow"          # our own plugin — its hooks are the reference, not a conflict
TOOL_TIM_KIEM = ("Grep", "Glob", "Bash")

# Directories never worth scanning when sniffing which languages a project uses.
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
             "graphify-out", ".pytest_cache", ".mypy_cache", "target", "vendor"}
SKIP_PREFIX = ("portable_",)
SKIP_REL_PREFIXES = (
    "plugins",
    "claude-plugin",
    "codex-plugin",
    "docs/architecture",
    "docs/tdq/artifacts",
    "docs/tdq/cache",
)
STDIO_SERVERS = (
    "typescript-language-server",
    "pyright-langserver",
    "vscode-html-language-server",
    "vscode-css-language-server",
    "vscode-json-language-server",
    "intelephense",
    "yaml-language-server",
    "prisma-language-server",
)
_DOCTOR_RUN_CACHE: ContextVar[dict | None] = ContextVar("tdq_lsp_doctor_run", default=None)
DOCTOR_CACHE_TTL_S = 60.0
_BINARY_VERSION_MEMO: dict[str, str] = {}

# extension → language key. Only languages agent-lsp actually supports appear here.
EXT_LANG = {
    ".py": "python", ".ts": "typescript", ".tsx": "typescript", ".mts": "typescript",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".go": "go", ".rs": "rust", ".java": "java", ".rb": "ruby", ".php": "php",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".hpp": "cpp",
    ".cs": "csharp", ".kt": "kotlin", ".kts": "kotlin", ".lua": "lua",
    ".swift": "swift", ".zig": "zig", ".css": "css", ".scss": "css",
    ".html": "html", ".tf": "terraform", ".scala": "scala", ".gleam": "gleam",
    ".ex": "elixir", ".exs": "elixir", ".prisma": "prisma", ".sql": "sql",
    ".clj": "clojure", ".cljs": "clojure", ".nix": "nix", ".dart": "dart",
}
# YAML and JSON are config formats present in nearly every repo; asking for their server on
# every project is noise, so they stay out of the sniff and only live in the reference table.

# language key → (display name, server binary on PATH, install command)
LANG_SERVER = {
    "typescript": ("TypeScript", "typescript-language-server", "npm i -g typescript-language-server typescript"),
    "javascript": ("JavaScript", "typescript-language-server", "npm i -g typescript-language-server typescript"),
    "python": ("Python", "pyright-langserver", "npm i -g pyright"),
    "go": ("Go", "gopls", "brew install go gopls  # gopls gọi lệnh `go` lúc chạy, thiếu Go là panic"),
    "rust": ("Rust", "rust-analyzer", "rustup component add rust-analyzer"),
    "java": ("Java", "jdtls", "tải từ https://download.eclipse.org/jdtls/snapshots/"),
    "c": ("C", "clangd", "brew install llvm"),
    "cpp": ("C++", "clangd", "brew install llvm"),
    "ruby": ("Ruby", "solargraph", "gem install solargraph"),
    "php": ("PHP", "intelephense", "npm i -g intelephense"),
    "csharp": ("C#", "omnisharp", "tải omnisharp-osx-arm64-net6.0.tar.gz từ github.com/OmniSharp/omnisharp-roslyn "
                                 "→ giải nén vào ~/.local/share/omnisharp → ln -sf .../OmniSharp ~/.local/bin/omnisharp "
                                 "# bản framework-dependent, phải có DOTNET_ROOT lúc chạy"),
    "dockerfile": ("Dockerfile", "docker-language-server", "brew install docker-language-server"),
    "kotlin": ("Kotlin", "kotlin-language-server", "tải từ https://github.com/fwcd/kotlin-language-server/releases"),
    "lua": ("Lua", "lua-language-server", "brew install lua-language-server"),
    "swift": ("Swift", "sourcekit-lsp", "cài Xcode hoặc Swift toolchain"),
    "zig": ("Zig", "zls", "tải từ https://github.com/zigtools/zls/releases"),
    "css": ("CSS", "vscode-css-language-server", "npm i -g vscode-langservers-extracted"),
    "html": ("HTML", "vscode-html-language-server", "npm i -g vscode-langservers-extracted"),
    "terraform": ("Terraform", "terraform-ls", "tải từ https://releases.hashicorp.com/terraform-ls/"),
    "scala": ("Scala", "metals", "cs install metals"),
    "gleam": ("Gleam", "gleam", "tải từ https://github.com/gleam-lang/gleam/releases"),
    "elixir": ("Elixir", "elixir-ls", "tải từ https://github.com/elixir-lsp/elixir-ls/releases"),
    "prisma": ("Prisma", "prisma-language-server", "npm i -g @prisma/language-server"),
    "sql": ("SQL", "sqls", "go install github.com/sqls-server/sqls@latest"),
    "clojure": ("Clojure", "clojure-lsp", "tải từ https://github.com/clojure-lsp/clojure-lsp/releases"),
    "nix": ("Nix", "nil", "tải từ https://github.com/oxalica/nil/releases"),
    "dart": ("Dart", "dart", "brew install dart"),
    "yaml": ("YAML", "yaml-language-server", "npm i -g yaml-language-server"),
    "json": ("JSON", "vscode-json-language-server", "npm i -g vscode-langservers-extracted"),
}

# language key → (root-marker files, group). The marker is what the language server walks up the
# tree to find; without it the server takes the open file's directory as the whole project and
# every cross-file answer comes back nearly empty.
#
# Group "B" — the config is OPTIONAL, so a missing marker fails SILENTLY: the project runs, the
# tests stay green, and only relationship queries quietly collapse. That is the trap this repo
# walked into (7 % file coverage while all six older rungs reported ĐẠT), so B blocks.
# Group "A" — the marker is a build manifest. Without it the project does not build at all, so
# the gap announces itself long before this rung; A only warns.
LANG_CONFIG = {
    "typescript": (["tsconfig.json", "jsconfig.json", "package.json"], "B"),
    "javascript": (["jsconfig.json", "tsconfig.json", "package.json"], "B"),
    "python": (["pyrightconfig.json", "pyproject.toml", "setup.py", "setup.cfg"], "B"),
    "lua": ([".luarc.json", ".luarc.jsonc"], "B"),
    "c": (["compile_commands.json", "compile_flags.txt"], "B"),
    "cpp": (["compile_commands.json", "compile_flags.txt"], "B"),
    "go": (["go.mod"], "A"),
    "rust": (["Cargo.toml"], "A"),
    "java": (["pom.xml", "build.gradle", "build.gradle.kts"], "A"),
    "ruby": (["Gemfile", "*.gemspec"], "A"),
    "php": (["composer.json"], "A"),
    "csharp": (["*.csproj", "*.sln"], "A"),
    "kotlin": (["build.gradle", "build.gradle.kts", "pom.xml"], "A"),
    "swift": (["Package.swift"], "A"),
    "zig": (["build.zig"], "A"),
    "scala": (["build.sbt", "build.sc"], "A"),
    "gleam": (["gleam.toml"], "A"),
    "elixir": (["mix.exs"], "A"),
    "dart": (["pubspec.yaml"], "A"),
    "clojure": (["deps.edn", "project.clj"], "A"),
    "nix": (["flake.nix", "default.nix"], "A"),
    "terraform": (["main.tf", ".terraform.lock.hcl"], "A"),
    "prisma": (["schema.prisma", "package.json"], "A"),
    "sql": ([".sqls.yml", "config.yml"], "A"),
    # Markup and data formats have no import graph, so there is no root to configure and nothing
    # for this rung to check. An empty marker list means "not applicable", never "missing".
    "css": ([], "A"),
    "html": ([], "A"),
    "yaml": ([], "A"),
    "json": ([], "A"),
    "dockerfile": ([], "A"),
}

# Content the rung offers to create when a group-B marker is missing. It only ever PRINTS this and
# asks — writing the file is the user's call, per the one hard rule of the skill.
GOI_Y_CAU_HINH = {
    "python": 'pyrightconfig.json: {"include": ["<thư mục mã>"], "extraPaths": ["<gốc import>"]}',
    "typescript": 'tsconfig.json: {"compilerOptions": {"baseUrl": "."}, "include": ["<thư mục mã>"]}',
    "javascript": 'jsconfig.json: {"compilerOptions": {"baseUrl": "."}, "include": ["<thư mục mã>"]}',
    "lua": '.luarc.json: {"workspace": {"library": ["<thư mục thư viện>"]}}',
    "c": "compile_commands.json — sinh bằng `bear -- make` hoặc `cmake -DCMAKE_EXPORT_COMPILE_COMMANDS=ON`",
    "cpp": "compile_commands.json — sinh bằng `bear -- make` hoặc `cmake -DCMAKE_EXPORT_COMPILE_COMMANDS=ON`",
}

# A language showing up in only one or two files is noise, not a stack worth a server.
NGUONG_FILE = 3

_LOG_TAT = False


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _log_enabled():
    return not _LOG_TAT and os.environ.get("TDQ_LOG", "1") != "0"


def _log(message):
    """Log service: one ISO-timestamped line to stderr. Silenced by --khong-log or TDQ_LOG=0."""
    if _log_enabled():
        print(f"[{_now()}] {message}", file=sys.stderr)


def _project_dir():
    """Anchor on the project: TDQ_PROJECT_DIR > git root > cwd."""
    env = os.environ.get("TDQ_PROJECT_DIR")
    if env:
        return env
    start = current = os.getcwd()
    while True:
        if os.path.exists(os.path.join(current, ".git")):
            return current
        parent = os.path.dirname(current)
        if parent == current:
            return start
        current = parent


def _run(cmd, cwd=None, timeout=CHECK_TIMEOUT):
    """Run a read-only probe, return (rc, output). Infrastructure errors become results, never raised.

    `cwd` matters for any tool that answers about the directory it runs in — `agent-lsp doctor`
    and `graphify god-nodes` both do. It lives here rather than in a second copy of this wrapper:
    `tdq_setup.py` had grown its own, identical but for that one argument.
    """
    try:
        p = tdq_ten_lenh.chay_subprocess(cmd, cwd=cwd, capture_output=True,
                                         encoding="utf-8", errors="replace", text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 1, f"quá {timeout}s"
    except OSError as exc:
        return 1, str(exc)


def _doc_json(path):
    """Read a JSON file, returning {} for anything unreadable — a missing config is a finding, not a crash."""
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as exc:
        _log(f"đọc {path} → bỏ qua ({exc.__class__.__name__})")
        return {}


class Bac:
    """One rung of the ladder: a verdict plus, when it fails, the exact command that fixes it."""

    def __init__(self, so, ten, dat, chi_tiet="", lenh_cai="", chi_canh_bao=False):
        self.so = so
        self.ten = ten
        self.dat = dat
        self.chi_tiet = chi_tiet
        self.lenh_cai = lenh_cai
        self.chi_canh_bao = chi_canh_bao

    def in_ra(self):
        nhan = "ĐẠT" if self.dat else ("CẢNH BÁO" if self.chi_canh_bao else "THIẾU")
        dong = f"Bậc {self.so} · {self.ten} → {nhan}"
        if self.chi_tiet:
            dong += f" ({self.chi_tiet})"
        print(dong)
        if not self.dat and self.lenh_cai:
            print(f"  {'Xử lý' if self.chi_canh_bao else 'Cài'}: {self.lenh_cai}")


def _lenh_cho(text, project):
    """`python3 scripts/X.py` -> the plugin's absolute path when the project has no `scripts/X.py`.

    The commands this ladder prints are copied and run inside the USER's project, which has no
    `scripts/` folder (code review 2026-10-08). The rewrite itself lives in `tdq_state`.
    """
    import tdq_state
    return tdq_state.lenh_cho_project(text, project)


def bac1_binary():
    """Rung 1 — the agent-lsp binary itself."""
    duong_dan = shutil.which("agent-lsp")
    if not duong_dan:
        return Bac(1, "binary agent-lsp", False,
                   "không thấy trên PATH", INSTALL_AGENT_LSP)
    cfg_inputs = [os.path.expanduser(c) for c in _all_mcp_configs()]
    rc, out = tdq_readiness.static_probe(
        "binary-version", lambda: _run(["agent-lsp", "--version"]),
        [duong_dan, __file__, *cfg_inputs],
        environment={"PATH": os.environ.get("PATH", "")})
    ban = out.splitlines()[0].strip() if rc == 0 and out else "không đọc được bản"
    if rc == 0 and out:
        _BINARY_VERSION_MEMO[os.path.abspath(duong_dan)] = ban
    return Bac(1, "binary agent-lsp", True, ban)


# JavaScript is served by the TypeScript server: an entry for either language covers it.
TUONG_DUONG_MCP = {"javascript": "typescript"}


def _runtime_host_is_agy(caller_file: str = "") -> bool:
    """Return True when file location or active PLUGIN_DATA signals Antigravity."""
    candidates = [os.path.abspath(p).replace("\\", "/").lower() for p in (caller_file, __file__) if p]
    markers = (
        "/.gemini/config/plugins/",
        "/plugins/tdq-workflow-agy/",
        "/plugins/tdq-workflow/",
        "/antigravity_portable/",
    )
    if any(marker in norm for norm in candidates for marker in markers):
        return True
    if os.environ.get("TDQ_KHONG_CHAM_MAY") == "1":
        return False
    return ".gemini" in os.environ.get("PLUGIN_DATA", "").replace("\\", "/").lower()


def _disk_layout_is_agy() -> bool:
    """Detect pure Antigravity home directory layout without Claude Code footprint."""
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE") or os.path.expanduser("~")
    gemini_dir = os.path.join(home, ".gemini")
    has_gemini = any(os.path.isdir(os.path.join(gemini_dir, sub)) for sub in ("config", "antigravity"))
    has_claude = os.path.exists(os.path.join(home, ".claude.json")) or os.path.isdir(
        os.path.join(home, ".claude")
    )
    return bool(has_gemini and not has_claude)


def _is_antigravity_host(caller_file: str = ""):
    """Return True when running inside Google Antigravity host/plugin context."""
    host_env = os.environ.get("TDQ_HOST", "").strip().lower()
    if host_env in ("antigravity", "agy"):
        return True
    if host_env in ("claude", "codex"):
        return False
    if os.environ.get("CODEX_HOME", "").strip() or os.environ.get("CODEX_PLUGIN_ROOT", "").strip():
        return False
    return _runtime_host_is_agy(caller_file) or _disk_layout_is_agy()


def _is_codex_host() -> bool:
    """Return True when TDQ_HOST or Codex runtime env targets Codex CLI."""
    host_env = os.environ.get("TDQ_HOST", "").strip().lower()
    if host_env == "codex":
        return True
    if host_env in ("claude", "antigravity", "agy"):
        return False
    return bool(os.environ.get("CODEX_HOME", "").strip() or os.environ.get("CODEX_PLUGIN_ROOT", "").strip())


def _codex_lsp_server(home: str | None = None) -> tuple[str, dict | None, str]:
    """Read `(server_name, entry_or_none, config_path)` from Codex config.toml."""
    cfg_path = caveman_config.codex_config_toml_path(home=home)
    if not cfg_path.is_file():
        return "", None, str(cfg_path)
    try:
        raw = cfg_path.read_text(encoding="utf-8")
        if not caveman_config.validate_toml_text(raw):
            return "", None, str(cfg_path)
        servers = caveman_config.parse_toml_mcp_servers(raw)
    except OSError:
        return "", None, str(cfg_path)
    for name in ("lsp", "tdq-lsp"):
        entry = servers.get(name)
        if isinstance(entry, dict):
            return name, entry, str(cfg_path)
    return "", None, str(cfg_path)


def _inspect_agy_lsp_registration() -> dict:
    """Inspect LSP MCP registration in Antigravity mcp_config.json candidates."""
    cands = _agy_mcp_configs()
    for cand in cands:
        entry = (_doc_json(cand).get("mcpServers") or {}).get(MCP_SERVER_NAME)
        if isinstance(entry, dict):
            return {
                "host": "antigravity",
                "registered": True,
                "server_name": MCP_SERVER_NAME,
                "config_path": cand,
                "args": [str(a) for a in entry.get("args", [])],
            }
    return {
        "host": "antigravity",
        "registered": False,
        "server_name": "",
        "config_path": cands[0],
        "args": [],
    }


def inspect_host_lsp_registration(host: str | None = None, home: str | None = None) -> dict:
    """Inspect LSP MCP registration status across Antigravity, Claude, or Codex."""
    norm = caveman_config.normalize_host(host, home=home)
    if norm == "codex":
        name, entry, cfg_path = _codex_lsp_server(home=home)
        args = [str(a) for a in (entry or {}).get("args", [])] if isinstance(entry, dict) else []
        return {"host": "codex", "registered": bool(entry), "server_name": name, "config_path": cfg_path, "args": args}
    if norm == "antigravity":
        return _inspect_agy_lsp_registration()
    claude_cfg = str(caveman_config._resolve_user_home(home) / ".claude.json")
    entry = (_doc_json(claude_cfg).get("mcpServers") or {}).get(MCP_SERVER_NAME)
    is_reg = isinstance(entry, dict)
    args = [str(a) for a in entry.get("args", [])] if is_reg else []
    return {"host": "claude", "registered": is_reg, "server_name": MCP_SERVER_NAME if is_reg else "", "config_path": claude_cfg, "args": args}


def _agy_mcp_configs():
    """Return ordered Antigravity mcp_config.json candidate paths."""
    plugin_cfg = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "mcp_config.json",
    )
    raw = [
        os.path.expanduser("~/.gemini/config/mcp_config.json"),
        os.path.expanduser("~/.gemini/config/plugins/tdq-workflow-agy/mcp_config.json"),
        plugin_cfg,
    ]
    seen, out = set(), []
    for item in raw:
        norm = os.path.normcase(os.path.abspath(item))
        if norm not in seen:
            seen.add(norm)
            out.append(item)
    return out


def _all_mcp_configs(duong="~/.claude.json"):
    """Return ordered MCP config candidates for active or coexisting AGY/Claude hosts."""
    if _is_antigravity_host():
        cands = _agy_mcp_configs()
        if duong != "~/.claude.json" and duong not in cands:
            return [duong] + cands
        return cands
    host_env = os.environ.get("TDQ_HOST", "").strip().lower()
    plugin_cfg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mcp_config.json")
    if host_env == "claude":
        return [duong] + _agy_mcp_configs() if os.path.isfile(plugin_cfg) else [duong]
    # Include AGY configs as fallback even when ~/.claude* coexists (matching bac4_quyen_tool).
    return [duong] + _agy_mcp_configs()


def _uses_node_lsp_launcher(args):
    """Return True when `lsp` delegates to tdq_mcp_launcher.mjs in lsp or caveman mode."""
    if not args:
        return False
    tokens = [str(a) for a in args]
    for idx, tok in enumerate(tokens):
        if "tdq_mcp_launcher.mjs" in tok and idx + 1 < len(tokens):
            if tokens[idx + 1] in ("lsp", "caveman"):
                return True
    return False


def _is_valid_doctor_lang_arg(token):
    """Return True if token is a `<lang>:<bin>[,flags]` declaration, not a path/launcher."""
    text = str(token).strip()
    if not text or ":" not in text:
        return False
    if "tdq_mcp_launcher.mjs" in text or "tdq_mcp_shrink.py" in text:
        return False
    lang, _, rest = text.partition(":")
    if not lang or not rest or rest.startswith("//"):
        return False
    if len(lang) == 1 and rest[:1] in ("\\", "/"):
        return False
    return bool(re.fullmatch(r"[A-Za-z][A-Za-z0-9_+-]*", lang))


def _filter_doctor_args(args):
    """Filter raw MCP `args` down to `<lang>:<bin>` declarations safe for `agent-lsp doctor`."""
    tokens = [str(a) for a in (args or []) if isinstance(a, str)]
    if _uses_node_lsp_launcher(tokens):
        return []
    return [tok for tok in tokens if _is_valid_doctor_lang_arg(tok)]


def mcp_args(duong="~/.claude.json"):
    """-> the `args` list of the `lsp` MCP server, or None when that server is not registered."""
    if _is_codex_host() and duong == "~/.claude.json":
        _, server, _ = _codex_lsp_server()
        if isinstance(server, dict):
            args = server.get("args")
            return [str(a) for a in args] if isinstance(args, list) else []
        return None
    server = None
    for cand in _all_mcp_configs(duong):
        s = (_doc_json(cand).get("mcpServers") or {}).get(MCP_SERVER_NAME)
        if isinstance(s, dict):
            server = s
            break
    if not isinstance(server, dict):
        return None
    args = server.get("args")
    return [str(a) for a in args] if isinstance(args, list) else []


def lang_mcp(args, lang):
    """-> the language id an `args` entry is declared under for `lang` ('' when none serves it)."""
    khai = {a.split(":", 1)[0] for a in args or () if ":" in a}
    if lang in khai:
        return lang
    tuong_duong = TUONG_DUONG_MCP.get(lang, "")
    return tuong_duong if tuong_duong in khai else ""


def bac2_mcp():
    """Rung 2 — the `lsp` MCP server registered for host."""
    if _is_codex_host():
        name, entry, cfg_path = _codex_lsp_server()
        if isinstance(entry, dict):
            return Bac(2, f"MCP `{name}`", True, f"Codex {cfg_path}")
        return Bac(2, f"MCP `{MCP_SERVER_NAME}`", False, f"chua dang ky trong {cfg_path}", "tdq-setup --host codex")
    for cand in _all_mcp_configs():
        servers = _doc_json(cand).get("mcpServers") or {}
        if MCP_SERVER_NAME in servers:
            return Bac(2, f"MCP `{MCP_SERVER_NAME}`", True, f"{len(servers)} server đã đăng ký")
    if _is_antigravity_host():
        return Bac(2, f"MCP `{MCP_SERVER_NAME}`", False,
                   "not registered in Antigravity mcp_config.json",
                   "agy plugin enable tdq-workflow-agy")
    return Bac(2, f"MCP `{MCP_SERVER_NAME}`", False,
               "chưa đăng ký trong ~/.claude.json", "agent-lsp init")


def do_ngon_ngu(project):
    """Count source files per language so rung 3 only asks for servers this project truly needs."""
    return tdq_readiness.static_probe(
        "language-inventory", lambda: _do_ngon_ngu(project),
        lambda: _readiness_inputs(project), environment={"threshold": NGUONG_FILE})


def _readiness_inputs(project):
    mcp_cfgs = [os.path.expanduser(c) for c in _all_mcp_configs()]
    if _is_antigravity_host():
        inputs = [__file__, *mcp_cfgs, os.path.join(project, "graphify-out", "graph.json")]
    else:
        inputs = [__file__, *mcp_cfgs, os.path.expanduser("~/.claude/settings.json"),
                  os.path.join(project, "graphify-out", "graph.json")]
    for goc, files in _language_files(project):
        inputs.extend(os.path.join(goc, name) for name in files
                      if os.path.splitext(name)[1] in EXT_LANG or os.path.abspath(goc) == os.path.abspath(project))
    return inputs


def _is_skipped_rel_path(rel_path: str) -> bool:
    """Return True when a relative POSIX path falls under an excluded plugin or artifact tree."""
    norm = rel_path.replace("\\", "/").strip("/")
    if not norm or norm == ".":
        return False
    return any(norm == pref or norm.startswith(pref + "/") for pref in SKIP_REL_PREFIXES)


def _language_files(project):
    """Yield `(dir_path, files)` for project sources, excluding skipped and artifact trees."""
    for goc, thu_muc, files in os.walk(project):
        rel_dir = os.path.relpath(goc, project).replace(os.sep, "/")
        if _is_skipped_rel_path(rel_dir):
            thu_muc[:] = []
            continue
        base = "" if rel_dir == "." else rel_dir
        kept = []
        for d in thu_muc:
            if d in SKIP_DIRS or d.startswith(SKIP_PREFIX) or d.startswith("."):
                continue
            sub_rel = f"{base}/{d}" if base else d
            if not _is_skipped_rel_path(sub_rel):
                kept.append(d)
        thu_muc[:] = kept
        yield goc, files


def _do_ngon_ngu(project):
    dem = {}
    for _goc, files in _language_files(project):
        for ten in files:
            lang = EXT_LANG.get(os.path.splitext(ten)[1])
            if lang:
                dem[lang] = dem.get(lang, 0) + 1
    return {lang: n for lang, n in dem.items() if n >= NGUONG_FILE}


def doc_doctor(text):
    """Parse `agent-lsp doctor` output into {lang: (status, error_or_empty)}; pure, never raises."""
    ket_qua = {}
    lang = None
    for dong in (text or "").splitlines():
        dau = _RE_DOCTOR_DAU.match(dong)
        if dau:
            lang = dau.group("lang").casefold()
            ket_qua[lang] = ("", "")
            continue
        truong = _RE_DOCTOR_TRUONG.match(dong)
        if truong and lang:
            status, loi = ket_qua[lang]
            gia_tri = truong.group("gia_tri").strip()
            if truong.group("khoa") == "Status":
                status = gia_tri.casefold()
            elif not loi:
                loi = gia_tri
            ket_qua[lang] = (status, loi)
    return {k: v for k, v in ket_qua.items() if v[0]}


def _doctor_args_for_project(project):
    """Map `do_ngon_ngu(project)` languages to `<lang>:<bin>[,--stdio]` args for `doctor`."""
    langs = do_ngon_ngu(project)
    if not langs:
        return []
    configured = _filter_doctor_args(mcp_args() or [])
    by_lang = {tok.split(":", 1)[0]: tok for tok in configured}
    out = []
    for lang in sorted(langs):
        if lang in by_lang:
            entry = by_lang[lang]
        elif TUONG_DUONG_MCP.get(lang) in by_lang:
            alias_spec = by_lang[TUONG_DUONG_MCP[lang]]
            entry = f"{lang}:{alias_spec.split(':', 1)[1]}"
        elif lang in LANG_SERVER:
            binary = LANG_SERVER[lang][1]
            entry = f"{lang}:{binary},--stdio" if binary in STDIO_SERVERS else f"{lang}:{binary}"
        else:
            continue
        if entry not in out:
            out.append(entry)
    return out


_DOCTOR_CONFIG_MARKERS = tuple(
    sorted({m for markers, _ in LANG_CONFIG.values() for m in markers if "*" not in m})
)


@contextmanager
def _doctor_run_scope():
    """Memoize `agent-lsp doctor` output within a single `kiem_mot_lenh` run."""
    token = _DOCTOR_RUN_CACHE.set({})
    try:
        yield
    finally:
        _DOCTOR_RUN_CACHE.reset(token)


def _is_fresh_requested(fresh=False):
    """Return True when caller or TDQ_LSP_FRESH requests live probe bypass."""
    env_flag = os.environ.get("TDQ_LSP_FRESH", "").strip().lower() in ("1", "true", "yes", "on")
    return bool(fresh) or env_flag


def _doctor_cache_path(project):
    """Return per-project disk cache path inside OS temp or TDQ_LSP_DOCTOR_CACHE_DIR."""
    base = os.environ.get("TDQ_LSP_DOCTOR_CACHE_DIR", "").strip() or tempfile.gettempdir()
    proj_norm = os.path.normcase(os.path.abspath(project)).encode("utf-8")
    digest = hashlib.sha256(proj_norm).hexdigest()[:16]
    return os.path.join(base, f"tdq-lsp-doctor-{digest}.json")


def _stat_tuple(path):
    """Return [abs_path, size, mtime_ns] for cache fingerprinting."""
    abs_p = os.path.abspath(os.path.expanduser(path))
    try:
        st = os.stat(abs_p)
        return [abs_p, st.st_size, st.st_mtime_ns]
    except OSError:
        return [abs_p, -1, -1]


def _collect_doctor_config_stats(project):
    """Collect (path, size, mtime_ns) for root/module language configs and MCP files."""
    seen = set()
    targets = []
    for name in _DOCTOR_CONFIG_MARKERS:
        cand = os.path.join(project, name)
        if os.path.isfile(cand):
            seen.add(cand)
            targets.append(cand)
    marker_set = set(_DOCTOR_CONFIG_MARKERS)
    for goc, files in _language_files(project):
        for fname in files:
            if fname in marker_set:
                full = os.path.join(goc, fname)
                if full not in seen:
                    seen.add(full)
                    targets.append(full)
    for cfg in _all_mcp_configs():
        exp = os.path.expanduser(cfg)
        if exp not in seen:
            seen.add(exp)
            targets.append(exp)
    return [_stat_tuple(p) for p in sorted(targets)]


def _doctor_fingerprint(project, binary, args):
    """Build SHA-256 fingerprint from project path, configs, args, and binary stats/version."""
    bin_raw = binary or shutil.which("agent-lsp") or "agent-lsp"
    bin_abs = os.path.abspath(bin_raw) if os.path.exists(bin_raw) else str(bin_raw)
    srv_stats = []
    for spec in args:
        lang = spec.split(":", 1)[0]
        srv_bin = LANG_SERVER.get(lang, ("", "", ""))[1]
        resolved_srv = shutil.which(srv_bin) if srv_bin else None
        srv_stats.append([lang, srv_bin, _stat_tuple(resolved_srv) if resolved_srv else None])
    payload = {
        "project": os.path.normcase(os.path.abspath(project)),
        "args": list(args),
        "agent_lsp": _stat_tuple(bin_raw),
        "agent_lsp_version": _BINARY_VERSION_MEMO.get(bin_abs, ""),
        "servers": srv_stats,
        "configs": _collect_doctor_config_stats(project),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _read_doctor_cache(project, fp):
    """Return cached `(rc, output)` when fingerprint matches and age < DOCTOR_CACHE_TTL_S."""
    path = _doctor_cache_path(project)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or data.get("fingerprint") != fp:
            return None
        ts = data.get("ts")
        if not isinstance(ts, (int, float)) or not (0.0 <= time.time() - float(ts) < DOCTOR_CACHE_TTL_S):
            return None
        rc = int(data["rc"])
        out = str(data.get("output") or "")
        return rc, out
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _write_doctor_cache(project, fp, res):
    """Atomically persist `(rc, output)` to the per-project TTL cache unless timed out."""
    rc, out = res
    if rc != 0 and str(out).startswith(("timed out", "quá ")):  # i18n-allow: matches localized agent-lsp timeout prefix
        return
    path = _doctor_cache_path(project)
    tmp_path = None
    try:
        parent = os.path.dirname(path)
        os.makedirs(parent, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".doctor-cache-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"ts": time.time(), "fingerprint": fp, "rc": rc, "output": out}, fh)
        os.replace(tmp_path, path)
    except OSError as exc:
        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)
        _log(f"doctor cache write skipped: {type(exc).__name__}")


def run_doctor_probe(project, binary=None, timeout=TIMEOUT_DOCTOR, fresh=False):
    """Run or reuse run-scoped / 60s-TTL `agent-lsp doctor` for `project` -> `(rc, output)`."""
    use_fresh = _is_fresh_requested(fresh)
    cache = _DOCTOR_RUN_CACHE.get()
    key = os.path.abspath(project)
    if not use_fresh and cache is not None and key in cache:
        return cache[key]
    args = _doctor_args_for_project(project)
    fp = _doctor_fingerprint(project, binary, args)
    if not use_fresh:
        hit = _read_doctor_cache(project, fp)
        if hit is not None:
            if cache is not None:
                cache[key] = hit
            return hit
    res = _run([binary or "agent-lsp", "doctor", *args], cwd=project, timeout=timeout)
    _write_doctor_cache(project, fp, res)
    if cache is not None:
        cache[key] = res
    return res


def _chay_doctor(project, fresh=False):
    """Start the project's language servers via `agent-lsp doctor` -> `(parsed, reason)`."""
    agent_lsp = shutil.which("agent-lsp")
    if not agent_lsp:
        return None, "agent-lsp not found on PATH"
    rc, out = (
        run_doctor_probe(project, binary=agent_lsp, timeout=TIMEOUT_DOCTOR, fresh=True)
        if fresh
        else run_doctor_probe(project, binary=agent_lsp, timeout=TIMEOUT_DOCTOR)
    )
    parsed = doc_doctor(out)
    if parsed:
        return parsed, ""
    reason = out.splitlines()[0].strip() if out else f"exit {rc}, empty output"
    return None, reason[:DAI_LOI_DOCTOR]


def bac3_language_server(project, fresh=False):
    """Rung 3 — one language server per language the project uses, and it really starts.

    Gate 1: the server binary is on PATH. Gate 3: the `lsp` MCP server declares it in its `args`
    (exempt when delegating to `tdq_mcp_launcher.mjs` in `lsp` or `caveman` mode).
    Gate 2: `agent-lsp doctor` actually starts it.
    """
    dung = do_ngon_ngu(project)
    if not dung:
        return Bac(3, "language server theo project", True, "project không có ngôn ngữ nào cần server")
    thieu = []
    for lang in sorted(dung, key=lambda k: -dung[k]):
        ten, binary, lenh = LANG_SERVER[lang]
        if not shutil.which(binary):
            thieu.append((ten, binary, lenh))
    if thieu:
        chi_tiet = "thiếu " + ", ".join(f"{ten} ({binary})" for ten, binary, _ in thieu)
        lenh = " ; ".join(sorted({lenh for _, _, lenh in thieu}))
        return Bac(3, "language server theo project", False, chi_tiet, lenh)
    du = f"đủ cho {len(dung)} ngôn ngữ: " + ", ".join(LANG_SERVER[l][0] for l in sorted(dung))
    args = mcp_args()
    if args is not None and not _uses_node_lsp_launcher(args):
        chua_khai = [l for l in sorted(dung) if not lang_mcp(args, l)]
        if chua_khai:
            return Bac(3, "language server theo project", False,
                       "MCP `lsp` chưa khai server cho " + ", ".join(LANG_SERVER[l][0] for l in chua_khai),
                       _lenh_cho("python3 scripts/tdq_setup.py  (tự thêm vào MCP `lsp`, rồi gõ /mcp để kết nối lại)",
                                 project))
    doctor, ly_do = _chay_doctor(project, fresh=True) if fresh else _chay_doctor(project)
    if doctor is None:
        return Bac(3, "language server theo project", True,
                   f"{du} (chưa khởi động thử được: {ly_do})")
    hong = []
    for lang in sorted(dung):
        status, loi = doctor.get(lang.casefold(), ("", ""))
        if status == "failed":
            hong.append((lang, loi, LANG_SERVER[lang][2]))
    if not hong:
        return Bac(3, "language server theo project", True, f"{du}, khởi động thử ok")
    chi_tiet = "không khởi động được: " + "; ".join(
        f"{lang} — {' '.join(loi.split())[:DAI_LOI_DOCTOR] or 'không rõ lỗi'}" for lang, loi, _ in hong)
    lenh = " ; ".join(sorted({lenh for _, _, lenh in hong}))
    return Bac(3, "language server theo project", False, chi_tiet, lenh)


def _bac4_claude_quyen_tool():
    """Check Claude Code permissions.allow for mcp__lsp__* entries."""
    cau_hinh = _doc_json("~/.claude/settings.json")
    allow = (cau_hinh.get("permissions") or {}).get("allow") or []
    khop = [m for m in allow if isinstance(m, str) and (TOOL_PATTERN in m or "mcp__plugin_tdq-workflow_lsp__" in m)]
    if khop:
        return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", True, f"{len(khop)} mục trong allow")
    return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", False,
               "chưa có mục nào trong allow của ~/.claude/settings.json",
               f'thêm "{TOOL_PATTERN}*" vào permissions.allow của ~/.claude/settings.json')


def bac4_quyen_tool():
    """Rung 4 — the mcp__lsp__* tools allowed without a prompt each time."""
    if _is_codex_host():
        name, entry, cfg_path = _codex_lsp_server()
        if isinstance(entry, dict):
            return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", True, f"Codex {name} ({cfg_path})")
        return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", False, f"missing `{MCP_SERVER_NAME}` in {cfg_path}", "tdq-setup --host codex")
    for cand in _agy_mcp_configs():
        if MCP_SERVER_NAME in (_doc_json(cand).get("mcpServers") or {}):
            return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", True, f"Antigravity mcp_config.json ({cand})")
    if _is_antigravity_host():
        return Bac(4, f"quyền tool `{TOOL_PATTERN}*`", False,
                   "lsp not registered in Antigravity mcp_config.json",
                   f"register `{MCP_SERVER_NAME}` in ~/.gemini/config/mcp_config.json ({TOOL_PATTERN}*)")
    return _bac4_claude_quyen_tool()


@functools.lru_cache(maxsize=8)
def _moc_code_moi_nhat(project):
    """Latest source file mtime in project (epoch), skipping plugin/artifact mirrors."""
    moi_nhat = None
    for goc, tep in _language_files(project):
        for ten in tep:
            if os.path.splitext(ten)[1] not in EXT_LANG:
                continue
            try:
                moc = os.path.getmtime(os.path.join(goc, ten))
            except OSError:
                continue
            if moi_nhat is None or moc > moi_nhat:
                moi_nhat = moc
    return moi_nhat


def bac7_graphify(project):
    """Rung 7 — the graph the third search layer reads. Warning only, like rung 5.

    Why it exists: graphify was the one search tool with no rung at all, and it failed the
    exact way an unwatched index fails. Measured 2026-09-28 on this repo: the graph was 8 days
    old and 34% of its nodes (845 of 2415) pointed into a directory deleted a week earlier, so
    `explain` answered about code that no longer existed. Nobody rebuilt it, and nothing ever
    said so.
    """
    ten = "đồ thị graphify"
    if not shutil.which("graphify"):
        return Bac(7, ten, False, "chưa cài graphify — mất tầng bản đồ quan hệ",
                   "uv tool install graphifyy", chi_canh_bao=True)
    do_thi = os.path.join(project, "graphify-out", "graph.json")
    lenh_dung = f"cd {project} && graphify extract . --code-only"
    if not os.path.isfile(do_thi):
        return Bac(7, ten, False, "chưa có đồ thị nào", lenh_dung, chi_canh_bao=True)
    moc_code = _moc_code_moi_nhat(project)
    if moc_code is None:
        return Bac(7, ten, True, "có đồ thị (không thấy file mã nguồn nào để so mốc)")
    tuoi = moc_code - os.path.getmtime(do_thi)
    if tuoi > 0:
        return Bac(7, ten, False,
                   f"đồ thị cũ hơn mã nguồn {int(tuoi // 60)} phút",
                   lenh_dung, chi_canh_bao=True)
    return Bac(7, ten, True, "đồ thị mới hơn mọi file mã nguồn")


def _agy_plugins_installed():
    """List Antigravity plugins under ~/.gemini/config/plugins/* plus user config hooks."""
    duong_dan = []
    plugins_dir = os.path.expanduser("~/.gemini/config/plugins")
    if os.path.isdir(plugins_dir):
        for entry in sorted(glob.glob(os.path.join(plugins_dir, "*"))):
            if os.path.isdir(entry):
                duong_dan.append((os.path.basename(entry), entry))
    user_hooks = os.path.expanduser("~/.gemini/config/hooks.json")
    if os.path.isfile(user_hooks):
        duong_dan.append(("gemini-config", os.path.expanduser("~/.gemini/config")))
    return duong_dan


def _codex_plugins_installed():
    """List Codex plugins under CODEX_HOME/plugins/* (or ~/.codex/plugins/*)."""
    codex_root = caveman_config.codex_config_toml_path().parent / "plugins"
    if not codex_root.is_dir():
        return []
    return [
        (os.path.basename(e), e)
        for e in sorted(glob.glob(os.path.join(str(codex_root), "*")))
        if os.path.isdir(e)
    ]


def _claude_plugins_installed():
    """List Claude Code plugins from installed_plugins.json and synced cache."""
    duong_dan = []
    data = _doc_json("~/.claude/plugins/installed_plugins.json")
    for ten, ban_ghi in (data.get("plugins") or {}).items():
        if not isinstance(ban_ghi, list):
            continue
        duong_dan.extend((ten, b["installPath"]) for b in ban_ghi if b.get("installPath"))
    da_co = {os.path.normpath(p) for _, p in duong_dan}
    goc_synced = os.path.expanduser("~/.claude/plugins/synced")
    synced_dirs = [
        d
        for uuid in sorted(glob.glob(os.path.join(goc_synced, "*")))
        for d in sorted(glob.glob(os.path.join(uuid, "*")))
        if os.path.isdir(d) and os.path.normpath(d) not in da_co
    ]
    duong_dan.extend((os.path.basename(d), d) for d in synced_dirs)
    return duong_dan


def _plugin_dang_bat():
    """The install paths host actually loads (Antigravity, Claude Code, or Codex)."""
    if _is_antigravity_host():
        return _agy_plugins_installed()
    if _is_codex_host():
        return _codex_plugins_installed()
    return _claude_plugins_installed()


def _extract_pretooluse_blocks(raw):
    """Extract PreToolUse matcher entries from both Claude and Antigravity hooks.json schemas."""
    if not isinstance(raw, dict):
        return []
    blocks = []
    hooks_section = raw.get("hooks")
    if isinstance(hooks_section, dict) and isinstance(hooks_section.get("PreToolUse"), list):
        blocks.extend(hooks_section["PreToolUse"])
    if isinstance(raw.get("PreToolUse"), list):
        blocks.extend(raw["PreToolUse"])
    for val in raw.values():
        if isinstance(val, dict) and val.get("enabled", True) is not False:
            if isinstance(val.get("PreToolUse"), list):
                blocks.extend(val["PreToolUse"])
    return blocks


def _is_tdq_hook_block(muc):
    """Return True if a PreToolUse block clearly invokes TDQ's own hook dispatcher."""
    serialized = json.dumps(muc, ensure_ascii=False)
    return "tdq_hook_launcher" in serialized or "tdq-dispatch" in serialized


def _find_plugin_hook_conflict(goc):
    """Return `(hooks_file, matcher)` for the first conflicting PreToolUse block, else None."""
    for cand in (os.path.join(goc, "hooks", "hooks.json"), os.path.join(goc, "hooks.json")):
        if not os.path.isfile(cand):
            continue
        for muc in _extract_pretooluse_blocks(_doc_json(cand)):
            if not isinstance(muc, dict) or _is_tdq_hook_block(muc):
                continue
            matcher = str(muc.get("matcher", ""))
            if any(t in matcher for t in TOOL_TIM_KIEM):
                return cand, matcher
        return None
    return None


def hook_xung_dot():
    """-> [(tên plugin, file hooks.json, matcher)] của mọi hook ngoài đang đè thứ tự tìm kiếm."""
    xung_dot = []
    for ten, goc in _plugin_dang_bat():
        if ten.startswith(PLUGIN_NHA):
            continue
        conflict = _find_plugin_hook_conflict(goc)
        if conflict is not None:
            xung_dot.append((ten, conflict[0], conflict[1]))
    return xung_dot


def bac5_hook_xung_dot(project):
    """Rung 5 — an outside plugin hook pushing a search order other than the TDQ one.

    Report only: THIS script never edits another plugin's file. The one command allowed to do
    that is `tdq_setup.py`, which the user types themselves.
    """
    xung_dot = hook_xung_dot()
    if not xung_dot:
        return Bac(5, "hook plugin ngoài xung đột", True, "không plugin nào chèn thứ tự tìm kiếm khác")
    chi_tiet = "; ".join(f"{ten} (matcher {m}) tại {f}" for ten, f, m in xung_dot)
    return Bac(5, "hook plugin ngoài xung đột", False, chi_tiet,
               "BÁO cho user và XIN PHÉP trước khi gỡ khối PreToolUse; script không tự sửa file plugin",
               chi_canh_bao=True)


def _co_moc_trong_dir(entries, moc):
    """Return True when directory entries satisfy any marker pattern in `moc`."""
    for m in moc:
        if m.startswith("*."):
            if any(f.endswith(m[1:]) for f in entries):
                return True
        elif m in entries:
            return True
    return False


def _module_roots_have_marker(project, khoa, moc, modules):
    """Return True when every detected module for `khoa`'s family has a valid marker."""
    import lsp_module
    family = lsp_module.HO.get(khoa, khoa)
    matched = [m for m in modules if lsp_module.HO.get(m["lang"], m["lang"]) == family]
    if not matched:
        return False
    for m in matched:
        mod_dir = project if m["goc"] == "." else os.path.join(project, m["goc"])
        if not os.path.isdir(mod_dir) or not _co_moc_trong_dir(set(os.listdir(mod_dir)), moc):
            return False
    return True


def bac6_cau_hinh_goc_import(project):
    """Rung 6 — the import-root config each language of THIS project needs.

    Checks repo root first, then falls back to detected module roots (`lsp_module.do_module`)
    so nested workspace manifests like `hooks/rust/tdq-dispatch/Cargo.toml` satisfy Rung 6.
    """
    ten_bac = "cấu hình gốc import theo ngôn ngữ"
    ngon_ngu = do_ngon_ngu(project)
    if not ngon_ngu:
        return Bac(6, ten_bac, True, "không ngôn ngữ nào vượt ngưỡng file")
    co_san = set(os.listdir(project)) if os.path.isdir(project) else set()
    modules = None
    thieu_b, thieu_a = [], []
    for khoa in ngon_ngu:
        cau_hinh = LANG_CONFIG.get(khoa)
        if not cau_hinh:
            continue
        moc, nhom = cau_hinh
        if not moc or _co_moc_trong_dir(co_san, moc):
            continue
        if modules is None:
            import lsp_module
            modules = lsp_module.do_module(project)
        if _module_roots_have_marker(project, khoa, moc, modules):
            continue
        ten = LANG_SERVER[khoa][0]
        (thieu_b if nhom == "B" else thieu_a).append((khoa, ten, moc))
    if not thieu_b and not thieu_a:
        return Bac(6, ten_bac, True, f"{len(ngon_ngu)} ngôn ngữ đều có file mốc ở gốc dự án")

    chi_tiet = "; ".join(f"{ten} thiếu {' hoặc '.join(moc)}" for _, ten, moc in thieu_b + thieu_a)
    if thieu_b:
        goi_y = " | ".join(GOI_Y_CAU_HINH[k] for k, _, _ in thieu_b if k in GOI_Y_CAU_HINH)
        return Bac(6, ten_bac, False, chi_tiet,
                   f"XIN PHÉP user rồi tạo tay — {goi_y}", chi_canh_bao=False)
    return Bac(6, ten_bac, False, chi_tiet,
               "dự án thiếu manifest build nên gần như chắc chắn đã hỏng sẵn — báo user, không tự tạo",
               chi_canh_bao=True)


LENH_KICH_BAN = ("python3 scripts/tdq_lsp.py kich-ban → gửi đúng các lời gọi MCP nó in → "
                 "python3 scripts/tdq_lsp.py ghi-kiem <module> <số tham chiếu>")


def bac8_module(project):
    """Rung 8 — every LSP module of the project proven through the MCP path, result still fresh.

    Blocks on a module never checked, stale (marker or MCP entry changed, older than 24 h) or
    failed. A module with nothing to prove (markup, no symbol used from a second file) only warns.
    The import is lazy: `lsp_module` imports this module at top level.
    """
    import lsp_module
    ten = "LSP theo module"
    hang = lsp_module.trang_thai(project)
    if not hang:
        return Bac(8, ten, True, "project không có module nào cần LSP")
    chan = [(m, tt) for m, tt, _ in hang if tt in lsp_module.CHAN]
    if chan:
        return Bac(8, ten, False, "; ".join(f"{m['id']} {tt}" for m, tt in chan),
                   _lenh_cho(LENH_KICH_BAN, project))
    dat = sum(1 for _, tt, _ in hang if tt == lsp_module.DAT)
    chi_tiet = f"{dat}/{len(hang)} module ĐẠT qua MCP"
    if dat < len(hang):
        chi_tiet += f", {len(hang) - dat} không có gì để kiểm (đánh dấu / không đủ mẫu)"
    return Bac(8, ten, True, chi_tiet)


def chay_kiem(project, *, cache_mode="off", request=None, handoff=None, stats=None, fresh=False):
    """Run the whole ladder and return the list of rungs, in order."""
    _log(f"kiem · project={project}")
    # Only binary-version and language inventory are static. Doctor, configuration,
    # graph/module freshness and the caller's real smoke never come from this cache.
    with tdq_readiness.probe_context(project, mode=cache_mode, request=request, handoff=handoff, stats=stats):
        _moc_code_moi_nhat.cache_clear()
        bac1 = bac1_binary()
        bac3 = bac3_language_server(project, fresh=True) if fresh else bac3_language_server(project)
        bac = [bac1, bac2_mcp(), bac3, bac4_quyen_tool(),
               bac5_hook_xung_dot(project), bac6_cau_hinh_goc_import(project), bac7_graphify(project),
               bac8_module(project)]
    for b in bac:
        _log(f"bậc {b.so} {b.ten} → {'ĐẠT' if b.dat else 'THIẾU'}")
    return bac


def chay_smoke(project):
    """Ask each of the three search layers one real question -> [(layer, passed?, detail)].

    The smoke functions stay in `tdq_setup.py` (their public names and the tests that patch them
    keep working); the import is lazy because `tdq_setup` imports this module at top level.
    Importing it installs nothing — every install there sits behind its own `main`.
    """
    import tdq_setup
    return tdq_setup.smoke_ba_tang(project)


def kiem_mot_lenh(project, *, cache_mode="off", request=None, handoff=None, stats=None, fresh=False):
    """THE one check: the 8 rungs, then the 3-layer smoke, then ONE total line.

    Observed 2026-10-02: with the smoke living only in `tdq_setup.py`, an agent ran just
    `check`, read "8/8 bậc ĐẠT" (the ladder had 8 rungs then) and skipped the smoke while two layers could not answer. So the
    total is ĐẠT only when no rung blocks (warnings do not) AND every smoke layer answered.
    `tdq_setup.py` calls this same function instead of keeping its own copy.

    -> (exit code, rungs, smoke rows). Exit: EXIT_THIEU when a rung blocks, else EXIT_SMOKE when
    a layer failed, else EXIT_OK.
    """
    options = {"cache_mode": cache_mode, "request": request, "handoff": handoff}
    if stats is not None:
        options["stats"] = stats
    if fresh:
        options["fresh"] = True
    with _doctor_run_scope():
        bac = (
            chay_kiem(project, **options)
            if cache_mode != "off" or stats is not None or fresh
            else chay_kiem(project)
        )
        for b in bac:
            b.in_ra()
        thieu = [b for b in bac if not b.dat and not b.chi_canh_bao]
        canh_bao = [b for b in bac if not b.dat and b.chi_canh_bao]

        print("\nSmoke test ba tầng:")
        smoke = chay_smoke(project)
    for ten, dat, chi_tiet in smoke:
        print(f"  {ten:<9} {'ĐẠT ' if dat else 'TRƯỢT'} · {chi_tiet}")
    truot = [ten for ten, dat, _ in smoke if not dat]

    phan = [f"{len(bac) - len(thieu) - len(canh_bao)}/{len(bac)} bậc ĐẠT",
            f"smoke {len(smoke) - len(truot)}/{len(smoke)} tầng trả lời được"]
    if thieu:
        phan.append(f"{len(thieu)} bậc cần bạn cho phép cài")
    if canh_bao:
        phan.append(f"{len(canh_bao)} cảnh báo không chặn")
    if truot:
        phan.append(f"{len(truot)} tầng trượt: {', '.join(truot)}")
    print(f"\nTổng: {'CHƯA ĐẠT' if thieu or truot else 'ĐẠT'} · " + " · ".join(phan))
    if thieu:
        print("Script này KHÔNG tự cài: `python3 scripts/tdq_setup.py` tự cài phần thiếu, "
              "rồi chạy kịch bản của bậc 8.")
    _in_cong_cu_bo_tro(project)
    _log(f"done · {len(thieu)} bậc thiếu · {len(canh_bao)} cảnh báo · {len(truot)} tầng trượt")
    rc = EXIT_THIEU if thieu else (EXIT_SMOKE if truot else EXIT_OK)
    return rc, bac, smoke


def kiem_tra_cong_cu_bo_tro(project=None):
    """Non-blocking diagnostic for optional RTK + ripgrep and Caveman status (outside 8 LSP rungs)."""
    import rtk_integration
    proj = project or _project_dir()
    rtk_info = rtk_integration.probe_rtk(cwd=proj)
    rg_path = rtk_integration.locate_rg_binary()
    caveman_info = None
    try:
        import caveman_config
        plugin_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        installed = os.path.expanduser(os.path.join("~", ".gemini", "config", "plugins", "tdq-workflow-agy"))
        probe_root = installed if os.path.isfile(os.path.join(installed, "mcp_config.json")) else plugin_root
        caveman_info = caveman_config.probe_caveman(plugin_root=probe_root)
    except Exception:  # noqa: BLE001 — optional diagnostic must never break tdq_lsp
        caveman_info = None
    return {"rtk": rtk_info, "rg_path": rg_path, "caveman": caveman_info}


def _in_cong_cu_bo_tro(project):
    """Print optional RTK + ripgrep and Caveman status lines without affecting 8-rung exit codes."""
    try:
        bo_tro = kiem_tra_cong_cu_bo_tro(project)
    except Exception:  # noqa: BLE001 — optional diagnostic must never break tdq_lsp
        return
    rtk = bo_tro["rtk"]
    if rtk.get("collision"):
        rtk_txt = "trùng tên Rust Type Kit (cần cài rtk thật)"
    elif rtk.get("valid"):
        rtk_txt = f"sẵn sàng ({rtk.get('version', '?')})"
    else:
        rtk_txt = "chưa cài"
    rg_txt = f"sẵn sàng ({bo_tro['rg_path']})" if bo_tro.get("rg_path") else "chưa cài"
    print(f"Công cụ bổ trợ (RTK): rtk={rtk_txt} · rg={rg_txt}")
    if not rtk.get("valid") or not bo_tro.get("rg_path"):
        print("→ Xin quyền user để cài RTK + rg: `py -3 scripts/tdq_setup.py --with-rtk`")
    caveman = bo_tro.get("caveman")
    if isinstance(caveman, dict):
        wrapped = caveman.get("mcp_wrapped_servers") or []
        if caveman.get("enabled"):
            cav_txt = f"đã bật (bọc {len(wrapped)} server MCP)"
        else:
            cav_txt = "chưa bật (opt-in)"
        print(f"Công cụ bổ trợ (Caveman): {cav_txt} · muted={bool(caveman.get('prompt_muted'))}")
        if not caveman.get("enabled"):
            print("→ Xin quyền user để bật Caveman MCP Proxy: `py -3 scripts/tdq_setup.py --with-caveman`")


def cmd_kiem(args):
    fresh = bool(getattr(args, "fresh", False) or getattr(args, "fresh_top", False))
    kw = {"fresh": True} if fresh else {}
    if getattr(args, "readiness_cache", "off") == "off":
        return kiem_mot_lenh(_project_dir(), **kw)[0]
    return kiem_mot_lenh(_project_dir(), cache_mode=args.readiness_cache,
                        request=getattr(args, "request", None), **kw)[0]


def cmd_module(args):
    import lsp_module
    hang = lsp_module.trang_thai(_project_dir())
    if not hang:
        print("Project không có module nào cần LSP.")
    for m, tt, chi_tiet in hang:
        moc = m["moc"] or "không có file mốc"
        print(f"{m['id']:<40} {m['so_file']:>5} file · {moc:<18} · {tt}" + (f" · {chi_tiet}" if chi_tiet else ""))
    return EXIT_THIEU if any(tt in lsp_module.CHAN for _, tt, _ in hang) else EXIT_OK


def cmd_kich_ban(args):
    import lsp_module
    project = _project_dir()
    hang = lsp_module.lap_kich_ban(project, chi_module=args.module)
    if not hang:
        print("Không module nào cần kiểm: mọi module đã ĐẠT và còn hạn.")
        return EXIT_OK
    for m, kb in hang:
        if kb is None:
            print(f"\n{m['id']} → KHONG_DU_MAU (không symbol nào được dùng từ file thứ hai) — không chặn.")
            continue
        print(f"\n{m['id']} — symbol `{kb['symbol']}` ({os.path.relpath(kb['file'], project)}:{kb['line']})")
        for i, goi in enumerate(lsp_module.loi_goi_mcp(m, kb), 1):
            print(f"  {i}. {goi}")
        print(_lenh_cho(f"  4. python3 scripts/tdq_lsp.py ghi-kiem {m['id']} <N>   "
                        f"(N = số `symbols=` của find_references; ĐẠT khi N > {kb['so_lan_file_dinh_nghia']})",
                        project))
    return EXIT_OK


def cmd_ghi_kiem(args):
    import lsp_module
    try:
        tt = lsp_module.ghi_ket_qua(_project_dir(), args.module, args.so_tham_chieu)
    except ValueError as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    muc = lsp_module.doc_bang(_project_dir())["module"][args.module]["ket_qua"]
    print(f"{args.module} → {tt} · {muc['chi_tiet']}")
    return EXIT_OK if tt == lsp_module.DAT else EXIT_THIEU


BANG_TEN = tdq_ten_lenh.BANG_DOI_TEN["tdq_lsp.py"]



def parse_args(argv):
    ap = argparse.ArgumentParser(
        description="Chẩn đoán bộ agent-lsp cho máy và cho project này. Script không tự cài gì.")
    ap.add_argument("--khong-log", action="store_true", help="tắt log service")
    ap.add_argument("--host", choices=("antigravity", "claude", "codex", "auto"), default=None)
    ap.add_argument("--fresh", dest="fresh_top", action="store_true",
                    help="Bypass the agent-lsp doctor TTL cache and probe live")
    sub = ap.add_subparsers(dest="lenh", required=True)
    check = sub.add_parser("check", help="chạy 8 bậc rồi smoke 3 tầng, in một dòng tổng")
    check.add_argument("--readiness-cache", choices=("off", "auto"), default="off")
    check.add_argument("--request", help="Request cache namespace (defaults to active state)")
    check.add_argument("--fresh", action="store_true",
                       help="Bypass the agent-lsp doctor TTL cache and probe live")
    sub.add_parser("module", help="in các module LSP (ngôn ngữ, gốc) và trạng thái từng module")
    kb = sub.add_parser("kich-ban", help="in kịch bản MCP cho mọi module chưa ĐẠT")
    kb.add_argument("--module", help="chỉ một module, dạng <ngôn ngữ>:<gốc>")
    gk = sub.add_parser("ghi-kiem", help="ghi số tham chiếu find_references trả cho một module")
    gk.add_argument("module", help="dạng <ngôn ngữ>:<gốc>, đúng như `kich-ban` in")
    gk.add_argument("so_tham_chieu", type=int, help="số `symbols=` find_references trả về")
    return ap.parse_args(argv)


def main(argv):
    global _LOG_TAT
    argv = list(argv)
    # Hidden alias (`kiem` → `check`), resolved before argparse sees it.
    if argv and not argv[0].startswith("-"):
        chinh_thuc = tdq_ten_lenh.giai_ten(argv[0], BANG_TEN)
        if chinh_thuc is not None:
            argv[0] = chinh_thuc
    args = parse_args(argv)
    if getattr(args, "host", None) and args.host != "auto":
        os.environ["TDQ_HOST"] = args.host
    _LOG_TAT = args.khong_log
    return {"check": cmd_kiem, "module": cmd_module, "kich-ban": cmd_kich_ban,
            "ghi-kiem": cmd_ghi_kiem}[args.lenh](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
