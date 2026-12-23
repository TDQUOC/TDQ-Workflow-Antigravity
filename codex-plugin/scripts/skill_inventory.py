#!/usr/bin/env python3
"""Antigravity 4-root skill inventory and weighted auto-skill matcher.

Scans 4 Antigravity skill roots by default:
1. Built-in skills: `<home>/.gemini/antigravity/builtin/skills/*/SKILL.md` (`builtin`)
2. Active plugin skills: `<home>/.gemini/config/plugins/<id>/skills/*/SKILL.md` (`plugin:<id>`)
3. User global skills: `<home>/.gemini/config/skills/*/SKILL.md` (`user`)
4. Workspace skills: `<project>/{.agents,.agent,_agents,_agent}/skills/*/SKILL.md` (`workspace`)

Supports optional `--claude-dir` for legacy `.claude` backward compatibility and
`--match "<query>" [--files <f1,f2...>] [--top <N>] [--json]` for weighted auto-detection.
Logs ISO-8601 diagnostics to stderr when TDQ_LOG != "0" (never polluting stdout).
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import shutil
import sys
import unicodedata
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tdq_state
import tdq_ten_lenh

DESC_MAX = 60
TRIGGER_TAIL = 50
TRIGGER_LOOKBACK = 15
TRIGGER_RE = re.compile(
    r"use when|use this|whenever|when the user|trigger"
    r"|dùng khi|dùng cho|gọi khi|áp dụng khi|khi cần|khi user",  # i18n-allow
    re.IGNORECASE,
)
FRONTMATTER_MAX_LINES = 120
BLOCK_MARKERS = ("|", "|-", "|+", ">", ">-", ">+")
WORKSPACE_DIRS = (".agents", ".agent", "_agents", "_agent")
FRAMEWORK_SKILLS = frozenset(
    {"tdq-deep", "tdq-spec", "tdq-plan", "tdq-qc-report", "tdq-setup"}
)
SOURCE_PRIORITY = {"workspace": 0, "user": 1, "project": 2, "builtin": 4}
KEEP_SOURCES = ("workspace", "project")
KEEP_SOURCE_PREFIX = "plugin:tdq-workflow"
FULL_CMD = "python3 scripts/skill_inventory.py --tat-ca"
REMINDER = (
    "— The table above holds the active Antigravity skills on disk.",
    "— Use `--match \"<query>\" --json` for weighted auto-skill detection.",
)
USAGE = (
    "Usage: skill_inventory.py [--project <dir>] [--loc <keyword>] [--tat-ca] "
    "[--json] [--match <query>] [--files <f1,f2>] [--top <N>] "
    "[--include-framework] [--no-agy-cli] [--claude-dir [<dir>]]"
)
TOKEN_RE = re.compile(r"[a-z0-9]+")
DESCRIPTION_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "has", "have",
    "how", "i", "in", "is", "it", "its", "of", "on", "or", "that", "the", "this",
    "to", "use", "used", "using", "when", "whenever", "where", "which", "with",
    "user", "ban", "cho", "co", "cua", "de", "khi", "la", "mot", "nhu", "ta",
    "toi", "trong", "va", "voi",
})
DOMAIN_TRIGGERS: dict[str, tuple[set[str], tuple[str, ...]]] = {
    "debug-optimize-lcp": (
        {"lcp", "cwv", "speed", "perf", "performance", "web", "page", "load", "hero"},
        ("toi uu", "largest contentful paint", "page load", "toc do", "trang web"),
    ),
    "chrome-devtools": (
        {"chrome", "devtools", "browser", "dom", "network", "console", "web", "perf"},
        ("trang web", "kiem tra web"),
    ),
    "a11y-debugging": (
        {"a11y", "accessibility", "aria", "contrast", "wcag", "keyboard", "focus"},
        ("do tuong phan", "tro nang"),
    ),
    "cookie-debugging": (
        {"cookie", "cookies", "401", "403", "samesite", "auth", "session", "partitioned"},
        ("xac thuc", "phien dang nhap"),
    ),
    "memory-leak-debugging": (
        {"heap", "oom", "leak", "memory", "snapshot", "gc", "ram"},
        ("memory leak", "tran bo nho", "ro ri bo nho"),
    ),
    "troubleshooting": (
        {"troubleshoot", "troubleshooting", "connect", "connection", "target"},
        ("mat ket noi",),
    ),
    "gemini-api-dev": (
        {"gemini", "genai", "sdk", "multimodal", "tts", "speech", "image", "chat"},
        ("gemini api", "goi api"),
    ),
    "gemini-live-api-dev": (
        {"gemini", "live", "realtime", "websocket", "vad", "streaming", "bidirectional"},
        ("live api", "thoi gian thuc"),
    ),
    "gemini-omni-flash-api": (
        {"gemini", "omni", "video", "ffmpeg", "flash"},
        ("tao video", "chinh sua video"),
    ),
    "gemini-api-cli": (
        {"gemini", "cli", "shell", "tts", "music", "media", "video"},
        ("gemini cli", "dong lenh"),
    ),
    "gdocs": (
        {"gdocs", "doc", "docs", "docx", "document", "writer"},
        ("docs.google.com", "google docs", "van ban", "soan thao"),
    ),
    "gsheets": (
        {"gsheets", "sheet", "sheets", "spreadsheet", "excel", "xlsx", "csv", "pivot"},
        ("sheets.google.com", "google sheets", "bang tinh"),
    ),
    "gslides": (
        {"gslides", "slide", "slides", "deck", "presentation", "pptx"},
        ("slides.google.com", "google slides", "trinh chieu"),
    ),
    "gdrive": (
        {"gdrive", "drive", "folder", "folders", "sharing", "permissions"},
        ("drive.google.com", "google drive", "thu muc"),
    ),
    "run-workflow": (
        {"workflow", "workflows", "parallel", "fanout", "pipeline", "steps"},
        ("fan out", "song song", "quy trinh"),
    ),
    "plugin": (
        {"plugin", "plugins", "bundle", "marketplace"},
        ("tao plugin", "cai plugin"),
    ),
    "agy-customizations": (
        {"customization", "customizations", "skill", "skills", "rule", "rules", "hook"},
        ("tao skill", "tuy chinh"),
    ),
    "mcp-app-development": (
        {"mcp", "server", "app", "widget"},
        ("mcp app", "mcp server"),
    ),
    "generative_ui": (
        {"chart", "diagram", "widget", "html", "svg", "canvas", "dashboard"},
        ("bieu do", "so do", "giao dien"),
    ),
    "automation": (
        {"schedule", "scheduled", "cron", "automation", "timer", "recurring", "daemon"},
        ("dinh ky", "lich trinh", "tu dong"),
    ),
    "google-antigravity-sdk": (
        {"sdk", "agent", "agents", "multiagent", "orchestrate"},
        ("antigravity sdk", "tao agent"),
    ),
    "permissioned-github": (
        {"github", "gh", "pr", "pull", "issue", "repo"},
        ("tao pr", "push code"),
    ),
    "tdq-deep": (
        {"deep", "express", "feature", "refactor", "investigate", "request", "slug"},
        ("deep path", "express lane", "tinh nang moi", "mo request", "chuyen sau", "them tinh nang"),
    ),
    "tdq-spec": (
        {"spec", "specification", "archify", "ear", "architecture"},
        ("viet spec", "dac ta", "before after"),
    ),
    "tdq-plan": (
        {"plan", "milestone", "checkbox", "wave", "benchmark"},
        ("viet plan", "lap ke hoach", "ke hoach"),
    ),
    "tdq-qc-report": (
        {"qc", "report", "audit", "verify", "timing"},
        ("bao cao", "nghiem thu", "kiem thu"),
    ),
    "tdq-setup": (
        {"setup", "install", "caveman", "rtk", "mcp", "lsp", "graphify"},
        ("cai dat", "kiem tra moi truong", "cau hinh"),
    ),
}
EXTENSION_BONUSES: dict[str, tuple[set[str], int]] = {
    ".html": ({"debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui", "mcp-app-development"}, 2),
    ".htm": ({"debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui"}, 2),
    ".css": ({"debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "generative_ui"}, 2),
    ".scss": ({"debug-optimize-lcp", "a11y-debugging"}, 2),
    ".jsx": ({"debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "mcp-app-development"}, 2),
    ".tsx": ({"debug-optimize-lcp", "chrome-devtools", "a11y-debugging", "mcp-app-development"}, 2),
    ".js": ({"memory-leak-debugging", "chrome-devtools", "cookie-debugging"}, 2),
    ".ts": ({"memory-leak-debugging", "chrome-devtools", "cookie-debugging"}, 2),
    ".xlsx": ({"gsheets"}, 3),
    ".xls": ({"gsheets"}, 3),
    ".csv": ({"gsheets"}, 3),
    ".pptx": ({"gslides"}, 3),
    ".ppt": ({"gslides"}, 3),
    ".docx": ({"gdocs"}, 3),
    ".doc": ({"gdocs"}, 3),
    ".mp4": ({"gemini-omni-flash-api", "gemini-api-cli", "gemini-live-api-dev"}, 2),
    ".mp3": ({"gemini-api-cli", "gemini-live-api-dev"}, 2),
    ".wav": ({"gemini-api-cli", "gemini-live-api-dev"}, 2),
}


def _load_json(path, missing_ok=False):
    """Return parsed JSON dict/list from `path`, or None with optional warning."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        if not missing_ok:
            tdq_state._warn(f"skill_inventory: missing {path}")
        return None
    except (OSError, ValueError) as exc:
        tdq_state._warn(f"skill_inventory: cannot read {path} ({type(exc).__name__})")
        return None


def _clean(text):
    """Drop ASCII control characters from untrusted SKILL.md metadata."""
    return "".join(ch for ch in text if ch >= " " or ch == "\t")


def _unquote(text):
    """Strip matching surrounding YAML quotes and unescape basic sequences."""
    val = text.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
        inner = val[1:-1]
        if val[0] == '"':
            return inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner.replace("''", "'")
    return val


def _parse_inline_list(text):
    """Parse an inline YAML list like `["*.html", "*.css"]` or comma-separated values."""
    val = text.strip()
    if val.startswith("[") and val.endswith("]"):
        val = val[1:-1]
    items = [_unquote(part) for part in val.split(",")]
    return [_clean(item) for item in items if item]


def _read_frontmatter_lines(path):
    """Read lines inside the opening `---` frontmatter block, or None on error."""
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read(32768).lstrip("\ufeff")
    except OSError as exc:
        tdq_state._warn(f"skill_inventory: cannot read {path} ({type(exc).__name__})")
        return None
    lines = raw.splitlines()[:FRONTMATTER_MAX_LINES]
    if lines and lines[0].strip() == "---":
        lines = lines[1:]
    block = []
    for line in lines:
        if line.strip() == "---":
            break
        block.append(line)
    return block


def _collect_yaml_value(lines, start_idx, rest):
    """Collect a scalar or list value starting at `start_idx`, returning (value, next_idx)."""
    if rest.startswith("[") and rest.endswith("]"):
        return _parse_inline_list(rest), start_idx + 1
    parts = [] if rest in BLOCK_MARKERS or not rest else [rest]
    bullet_items = []
    idx = start_idx + 1
    while idx < len(lines):
        line = lines[idx]
        stripped = line.strip()
        if stripped and line[:1] not in (" ", "\t"):
            break
        if stripped.startswith("- "):
            bullet_items.append(_clean(_unquote(stripped[2:])))
        elif stripped:
            parts.append(stripped)
        idx += 1
    if bullet_items:
        return bullet_items, idx
    joined = _clean(_unquote(" ".join(parts).strip()))
    return joined, idx


def _parse_frontmatter(path):
    """Parse `name`, `description`, `trigger`, and `globs` from a SKILL.md file."""
    lines = _read_frontmatter_lines(path)
    if lines is None:
        return None
    meta = {"name": "", "description": "", "trigger": "", "globs": []}
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line[:1] in (" ", "\t") or ":" not in line:
            idx += 1
            continue
        key, rest = line.split(":", 1)
        key = key.strip().lower()
        val, idx = _collect_yaml_value(lines, idx, rest.strip())
        if key == "name":
            meta["name"] = val if isinstance(val, str) else " ".join(val)
        elif key == "description":
            meta["description"] = val if isinstance(val, str) else " ".join(val)
        elif key == "trigger":
            meta["trigger"] = " ".join(val) if isinstance(val, list) else val
        elif key == "globs":
            meta["globs"] = val if isinstance(val, list) else _parse_inline_list(val)
    if not meta["name"]:
        meta["name"] = _clean(os.path.basename(os.path.dirname(path)))
    return meta


def _frontmatter(path):
    """Legacy tuple wrapper returning `(name, description)` or `(None, None)`."""
    meta = _parse_frontmatter(path)
    if meta is None:
        return None, None
    return meta["name"], meta["description"]


def _condense(desc):
    """Shorten a description for table cells while retaining any trigger phrase."""
    text = " ".join((desc or "").split()).replace("|", "/")
    if len(text) <= DESC_MAX:
        return text
    found = TRIGGER_RE.search(text, DESC_MAX - TRIGGER_LOOKBACK)
    if not found:
        return text[:DESC_MAX]
    head = text[:min(DESC_MAX, found.start())].rstrip()
    return f"{head} … {text[found.start():found.start() + TRIGGER_TAIL]}"


def _scan_skill_dir_records(root):
    """Scan `<root>/*/SKILL.md` (and legacy `synced/*/*/SKILL.md`) into metadata dicts."""
    patterns = (
        os.path.join(root, "*", "SKILL.md"),
        os.path.join(root, "synced", "*", "*", "SKILL.md"),
    )
    rows, seen = [], set()
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            meta = _parse_frontmatter(path)
            if meta is None or meta["name"] in seen:
                continue
            seen.add(meta["name"])
            meta["path"] = path
            rows.append(meta)
    return rows


def _scan_skill_dir(root):
    """Legacy tuple wrapper returning `[(name, desc)]`."""
    return [(m["name"], m["description"]) for m in _scan_skill_dir_records(root)]


def _env_path_override(key):
    """Return stripped non-empty path override from environment, or None."""
    val = os.environ.get(key, "").strip()
    return val if val else None


def _mtime_ns(path):
    """Return modification timestamp in nanoseconds, or 0 when missing."""
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


def _plugin_config_signature(cfg_dir, plugins_root):
    """Compute plugin config mtime signature matching Rust `plugin_config_signature`."""
    parts = [
        f"pr:{_mtime_ns(plugins_root)}",
        f"st:{_mtime_ns(os.path.join(plugins_root, 'state.json'))}",
        f"pj:{_mtime_ns(os.path.join(cfg_dir, 'plugins.json'))}",
        f"cj:{_mtime_ns(os.path.join(cfg_dir, 'config.json'))}",
    ]
    try:
        names = sorted(os.listdir(plugins_root))
    except OSError:
        names = []
    for pid in names:
        pjson = os.path.join(plugins_root, pid, "plugin.json")
        parts.append(f"{pid}:{_mtime_ns(pjson)}")
    return "|".join(parts)


def _read_agy_cache(cache_path, home_real, agy_str, sig):
    """Read `.tdq-runtime/agy-plugins-cache.json` when home, binary, and sig match."""
    if not cache_path:
        return None
    try:
        with open(cache_path, encoding="utf-8") as fh:
            obj = json.load(fh)
    except (OSError, ValueError):
        return None
    if not isinstance(obj, dict):
        return None
    if obj.get("home") != home_real or obj.get("agy_bin") != agy_str or obj.get("sig") != sig:
        return None
    raw_status = obj.get("status")
    if not isinstance(raw_status, dict):
        return None
    return {str(k): bool(v) for k, v in raw_status.items() if isinstance(v, bool)}


def _write_agy_cache(cache_path, home_real, agy_str, sig, status):
    """Atomically write `.tdq-runtime/agy-plugins-cache.json`."""
    if not cache_path:
        return
    parent = os.path.dirname(cache_path)
    tmp = os.path.join(parent, f".agy-cache-{uuid.uuid4().hex}.tmp")
    payload = {"home": home_real, "agy_bin": agy_str, "sig": sig, "status": status}
    try:
        os.makedirs(parent, exist_ok=True)
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, cache_path)
    except OSError:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


def _run_agy_plugin_list(agy_bin):
    """Invoke `agy plugin list --json` and return parsed list, or None on error."""
    try:
        res = tdq_ten_lenh.chay_subprocess(
            [agy_bin, "plugin", "list", "--json"],
            capture_output=True, text=True, encoding="utf-8", timeout=5,
        )
    except (OSError, ValueError) as exc:
        tdq_state._warn(f"skill_inventory: agy plugin list failed ({type(exc).__name__})")
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        items = json.loads(res.stdout)
    except ValueError:
        return None
    return items if isinstance(items, list) else None


def _query_agy_plugins(home, use_agy_cli=True, *, cfg_dir=None, plugins_root=None, project=None):
    """Return `{plugin_id: enabled}` from cache or `agy plugin list --json`."""
    if not use_agy_cli or os.environ.get("TDQ_KHONG_CHAM_MAY") == "1" or os.environ.get("TDQ_NO_AGY_CLI") == "1":
        return {}
    agy_bin = shutil.which("agy")
    if not agy_bin:
        return {}
    cfg_root = cfg_dir or os.path.join(home, ".gemini", "config")
    plug_root = plugins_root or os.path.join(cfg_root, "plugins")
    home_real = os.path.realpath(home)
    sig = _plugin_config_signature(cfg_root, plug_root)
    cache_path = os.path.join(project, ".tdq-runtime", "agy-plugins-cache.json") if project else None
    cached = _read_agy_cache(cache_path, home_real, agy_bin, sig)
    if cached is not None:
        return cached
    items = _run_agy_plugin_list(agy_bin)
    if items is None:
        return {}
    status = _filter_agy_entries(items, home)
    _write_agy_cache(cache_path, home_real, agy_bin, sig, status)
    return status


def _filter_agy_entries(items, home):
    """Keep `agy plugin list` entries belonging to `home` (or pathless test mocks)."""
    if not isinstance(items, list):
        return {}
    home_real = os.path.realpath(home)
    status = {}
    for entry in items:
        if not isinstance(entry, dict) or not entry.get("name"):
            continue
        p_path = str(entry.get("path", "") or "")
        if p_path:
            p_real = os.path.realpath(p_path)
            if p_real != home_real and not p_real.startswith(home_real + os.sep):
                continue
        status[str(entry["name"])] = bool(entry.get("enabled", True))
    return status


def _extract_plugin_map(raw_map):
    """Normalize a `{plugin_id: bool | {'enabled': bool, 'disabled': bool}}` map."""
    out = {}
    if not isinstance(raw_map, dict):
        return out
    for pid, val in raw_map.items():
        if isinstance(val, bool):
            out[pid] = val
        elif isinstance(val, dict):
            if "enabled" in val:
                out[pid] = bool(val["enabled"])
            elif "disabled" in val:
                out[pid] = not bool(val["disabled"])
    return out


def _config_plugin_overrides(home, cfg_dir=None, plugins_root=None):
    """Read plugin enable/disable overrides from Antigravity config JSON files."""
    cfg_root = cfg_dir or os.path.join(home, ".gemini", "config")
    plug_root = plugins_root or os.path.join(cfg_root, "plugins")
    overrides = {}
    candidates = (
        os.path.join(plug_root, "state.json"),
        os.path.join(cfg_root, "plugins.json"),
        os.path.join(cfg_root, "config.json"),
    )
    for path in candidates:
        data = _load_json(path, missing_ok=True)
        if isinstance(data, dict):
            raw = data.get("plugins") if isinstance(data.get("plugins"), dict) else data
            overrides.update(_extract_plugin_map(raw))
    return overrides


def _plugin_manifest_enabled(plugin_dir):
    """Check `plugin.json` manifest defaults (`disabled: true` / `enabled: false`)."""
    manifests = (
        os.path.join(plugin_dir, "plugin.json"),
        os.path.join(plugin_dir, ".antigravity-plugin", "plugin.json"),
        os.path.join(plugin_dir, ".gemini-plugin", "plugin.json"),
    )
    for mpath in manifests:
        data = _load_json(mpath, missing_ok=True)
        if not isinstance(data, dict):
            continue
        if data.get("disabled") is True or data.get("enabled") is False:
            return False
        if data.get("enabled") is True:
            return True
    return True


def _agy_plugin_skill_dirs(home, use_agy_cli=True, plugin_state=None, *, cfg_dir=None, plugins_root=None, project=None):
    """Return `[(plugin_id, skills_dir)]` for enabled Antigravity plugins."""
    cfg_root = cfg_dir or os.path.join(home, ".gemini", "config")
    plug_root = plugins_root or os.path.join(cfg_root, "plugins")
    if not os.path.isdir(plug_root):
        return []
    overrides = _config_plugin_overrides(home, cfg_dir=cfg_root, plugins_root=plug_root)
    agy_status = _query_agy_plugins(home, use_agy_cli=use_agy_cli, cfg_dir=cfg_root, plugins_root=plug_root, project=project)
    dirs = []
    for pid in sorted(os.listdir(plug_root)):
        pdir = os.path.join(plug_root, pid)
        sdir = os.path.join(pdir, "skills")
        if not os.path.isdir(sdir):
            continue
        enabled = _plugin_manifest_enabled(pdir)
        if pid in overrides:
            enabled = overrides[pid]
        if pid in agy_status:
            enabled = agy_status[pid]
        if isinstance(plugin_state, dict) and pid in plugin_state:
            enabled = bool(plugin_state[pid])
        if enabled:
            dirs.append((pid, sdir))
    return dirs


def _legacy_enabled_plugins(home, project):
    """Merge legacy Claude Code `enabledPlugins` across user/project settings."""
    merged = {}
    layers = (
        (os.path.join(home, ".claude", "settings.json"), True),
        (os.path.join(project, ".claude", "settings.json"), True),
        (os.path.join(project, ".claude", "settings.local.json"), True),
    )
    for path, missing_ok in layers:
        data = _load_json(path, missing_ok=missing_ok)
        if isinstance(data, dict) and isinstance(data.get("enabledPlugins"), dict):
            merged.update(data["enabledPlugins"])
    return merged


def _legacy_claude_records(home, project, claude_dir, add_fn):
    """Append legacy `.claude` skills only when `--claude-dir` compatibility is requested."""
    for meta in _scan_skill_dir_records(os.path.join(project, ".claude", "skills")):
        add_fn(meta, "project")
    enabled = _legacy_enabled_plugins(home, project)
    data = _load_json(os.path.join(home, ".claude", "plugins", "installed_plugins.json"), True)
    entries = data.get("plugins", {}) if isinstance(data, dict) else {}
    proj_real = os.path.realpath(project)
    for key in sorted(k for k, on in enabled.items() if on):
        for entry in entries.get(key, []) or []:
            if not isinstance(entry, dict):
                continue
            if entry.get("scope") == "project" and \
                    os.path.realpath(str(entry.get("projectPath", ""))) != proj_real:
                continue
            root = str(entry.get("installPath", ""))
            for sub in (("skills",), (".claude", "skills")):
                sdir = os.path.join(root, *sub)
                if os.path.isdir(sdir):
                    for meta in _scan_skill_dir_records(sdir):
                        add_fn(meta, f"plugin:{key.split('@')[0]}")
                    break
    for meta in _scan_skill_dir_records(os.path.join(home, ".claude", "skills")):
        add_fn(meta, "user")
    if claude_dir and os.path.isdir(os.path.join(claude_dir, "skills")):
        for meta in _scan_skill_dir_records(os.path.join(claude_dir, "skills")):
            add_fn(meta, "user")


def bo_dau_chu(chu):
    """Normalize and strip Vietnamese diacritics with U+0111/U+0110 -> d."""
    tach = unicodedata.normalize("NFKD", unicodedata.normalize("NFC", chu))
    return (
        "".join(c for c in tach if unicodedata.category(c) != "Mn")
        .replace("\u0111", "d")
        .replace("\u0110", "d")
    )


def normalize_text(text):
    """Return lowercase ASCII-folded text with Vietnamese diacritics stripped."""
    folded = bo_dau_chu(text or "").casefold()
    return " ".join(folded.split())


def tokenize_text(text, *, drop_stopwords=False):
    """Tokenize text into normalized alphanumeric terms with camelCase splitting."""
    nfc = unicodedata.normalize("NFC", text or "")
    split1 = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", nfc)
    split2 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", split1)
    tokens = TOKEN_RE.findall(bo_dau_chu(split2.casefold()))
    if drop_stopwords:
        return [t for t in tokens if t not in DESCRIPTION_STOPWORDS]
    return tokens


def _append_skill_record(records, seen, meta, source):
    key = (meta["name"], source)
    if key in seen:
        return
    seen.add(key)
    desc = meta.get("description", "") or ""
    records.append({
        "name": meta["name"],
        "desc": desc,
        "condensed": _condense(desc),
        "source": source,
        "path": meta.get("path", ""),
        "enabled": True,
        "trigger": meta.get("trigger", ""),
        "globs": list(meta.get("globs", []) or []),
    })


def inventory_records(
    project,
    *,
    home=None,
    use_agy_cli=True,
    include_claude=False,
    claude_dir=None,
    plugin_state=None,
):
    """Discover active skills across the 4 Antigravity roots and return record dicts."""
    home_dir = home or os.path.expanduser("~")
    records, seen = [], set()
    cfg_dir = _env_path_override("TDQ_AGY_CONFIG_DIR") or os.path.join(home_dir, ".gemini", "config")
    user_skills = _env_path_override("TDQ_AGY_USER_SKILLS") or os.path.join(cfg_dir, "skills")
    plugins_root = _env_path_override("TDQ_AGY_PLUGINS_DIR") or os.path.join(cfg_dir, "plugins")
    builtin_root = _env_path_override("TDQ_AGY_BUILTIN_SKILLS") or os.path.join(
        home_dir, ".gemini", "antigravity", "builtin", "skills"
    )
    for ws_dir in WORKSPACE_DIRS:
        for meta in _scan_skill_dir_records(os.path.join(project, ws_dir, "skills")):
            _append_skill_record(records, seen, meta, "workspace")
    for meta in _scan_skill_dir_records(user_skills):
        _append_skill_record(records, seen, meta, "user")
    for pid, sdir in _agy_plugin_skill_dirs(
        home_dir, use_agy_cli=use_agy_cli, plugin_state=plugin_state,
        cfg_dir=cfg_dir, plugins_root=plugins_root, project=project,
    ):
        for meta in _scan_skill_dir_records(sdir):
            _append_skill_record(records, seen, meta, f"plugin:{pid}")
    for meta in _scan_skill_dir_records(builtin_root):
        _append_skill_record(records, seen, meta, "builtin")
    if include_claude or claude_dir:
        _legacy_claude_records(home_dir, project, claude_dir, lambda m, s: _append_skill_record(records, seen, m, s))
    return records


def inventory(project):
    """Return `[(name, condensed_desc, source)]` for active skills."""
    return [(r["name"], r["condensed"], r["source"]) for r in inventory_records(project)]


def _filter(records_or_rows, keyword):
    """Filter records/rows against `keyword` on full descriptions; protect workspace/TDQ."""
    needle = unicodedata.normalize("NFC", keyword).casefold()
    needle_kodau = bo_dau_chu(needle)
    kept, hidden = [], 0
    for item in records_or_rows:
        if isinstance(item, dict):
            name, full_desc = item["name"], item["desc"]
            condensed, source = item["condensed"], item["source"]
        else:
            name, full_desc, source = item[0], item[1], item[2]
            condensed = full_desc
        protected = source in KEEP_SOURCES or source.startswith(KEEP_SOURCE_PREFIX)
        haystack = unicodedata.normalize("NFC", f"{name} {full_desc}").casefold()
        hay_kodau = bo_dau_chu(haystack)
        if protected or (needle in haystack) or (needle_kodau and needle_kodau in hay_kodau):
            kept.append((name, condensed, source))
        else:
            hidden += 1
    return kept, hidden


def _exact_name_requested(name, norm_query):
    """Return True when the normalized query explicitly names `name`."""
    target = normalize_text(name)
    if not target or not norm_query:
        return False
    pattern = rf"(?<![a-z0-9_-]){re.escape(target)}(?![a-z0-9_-])"
    return bool(re.search(pattern, norm_query))


def _file_bonus(record, files):
    """Compute extension and glob bonus from `--files` and record `globs`."""
    if not files:
        return 0, []
    bonus = 0
    matched = []
    name = record["name"]
    globs = record.get("globs", [])
    seen_ext = set()
    for raw_path in files:
        norm_p = raw_path.replace("\\", "/")
        base = os.path.basename(norm_p)
        _, ext = os.path.splitext(base.lower())
        if ext and ext not in seen_ext:
            seen_ext.add(ext)
            skills_set, pts = EXTENSION_BONUSES.get(ext, (set(), 0))
            if name in skills_set:
                bonus += pts
                matched.append(f"ext:{ext}")
        for pat in globs:
            if fnmatch.fnmatch(norm_p, pat) or fnmatch.fnmatch(base, pat):
                bonus += 3
                matched.append(f"glob:{pat}")
                break
    return bonus, matched


def _score_record(record, q_tokens, norm_query, files):
    """Score one skill record using weighted name, trigger, description, and file terms."""
    name = record["name"]
    name_tokens = set(tokenize_text(name))
    name_hits = q_tokens & name_tokens

    dom_tokens, dom_phrases = DOMAIN_TRIGGERS.get(name, (set(), ()))
    trig_tokens = set(tokenize_text(record.get("trigger", ""))) | dom_tokens
    trig_hits = set(q_tokens & trig_tokens)
    for phrase in dom_phrases:
        if phrase in norm_query:
            trig_hits.add(phrase)

    desc_tokens = set(tokenize_text(record.get("desc", ""), drop_stopwords=True))
    desc_hits = q_tokens & desc_tokens

    ext_bonus, ext_terms = _file_bonus(record, files)
    score = 3 * len(name_hits) + 2 * len(trig_hits) + len(desc_hits) + ext_bonus
    terms = sorted(name_hits | trig_hits | desc_hits | set(ext_terms))
    return score, terms


def match_skills(records, query, *, files=None, top=5, include_framework=False):
    """Rank active skills for `query` and optional `files` using weighted scoring."""
    file_list = [f.strip() for f in (files or []) if f and f.strip()]
    norm_query = normalize_text(query)
    q_tokens = set(tokenize_text(query))
    matches = []
    for rec in records:
        if not rec.get("enabled", True):
            continue
        name = rec["name"]
        if name in FRAMEWORK_SKILLS and not include_framework and \
                not _exact_name_requested(name, norm_query):
            continue
        score, terms = _score_record(rec, q_tokens, norm_query, file_list)
        if score <= 0:
            continue
        path = rec.get("path", "")
        matches.append({
            "name": name,
            "source": rec["source"],
            "path": path,
            "score": score,
            "matched_terms": terms,
            "activation_hint": f"Read {path} before executing this skill" if path else f"Activate skill {name}",
        })
    matches.sort(key=lambda m: (-m["score"], SOURCE_PRIORITY.get(m["source"], 3), m["name"]))
    return {"query": query, "matches": matches[:max(1, top)]}


def _parse_args(argv):
    """Parse CLI arguments, returning `(opts_dict, error_msg)`."""
    opts = {
        "project": tdq_state.resolve_project_dir(),
        "keyword": "",
        "show_all": False,
        "as_json": False,
        "match_query": None,
        "files": [],
        "top": 5,
        "include_framework": False,
        "use_agy_cli": True,
        "include_claude": False,
        "claude_dir": None,
    }
    args = list(argv)
    while args:
        arg = args.pop(0)
        if arg == "--project" and args:
            opts["project"] = args.pop(0)
        elif arg == "--loc" and args:
            opts["keyword"] = args.pop(0)
        elif arg == "--tat-ca":
            opts["show_all"] = True
        elif arg == "--json":
            opts["as_json"] = True
        elif arg == "--match" and args:
            opts["match_query"] = args.pop(0)
        elif arg == "--files" and args:
            opts["files"].extend(p.strip() for p in args.pop(0).split(",") if p.strip())
        elif arg == "--top" and args:
            try:
                opts["top"] = int(args.pop(0))
            except ValueError:
                return None, "invalid integer for --top"
        elif arg == "--include-framework":
            opts["include_framework"] = True
        elif arg == "--no-agy-cli":
            opts["use_agy_cli"] = False
        elif arg == "--claude-dir":
            opts["include_claude"] = True
            if args and not args[0].startswith("-"):
                opts["claude_dir"] = args.pop(0)
        else:
            return None, f"unknown argument: {arg}"
    return opts, ""


def _render_match(result, as_json):
    """Print `--match` output as JSON or readable table."""
    if as_json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    matches = result["matches"]
    if not matches:
        print("(no matching skills)")
        return
    for item in matches:
        terms = ", ".join(item["matched_terms"])
        print(f"{item['name']} | {item['source']} | {item['score']} | {terms} | {item['path']}")


def _render_inventory(records, opts):
    """Print full or filtered inventory in JSON or table format."""
    hidden = 0
    if opts["keyword"] and not opts["show_all"]:
        rows, hidden = _filter(records, opts["keyword"])
        kept_keys = {(r[0], r[2]) for r in rows}
        filtered_recs = [r for r in records if (r["name"], r["source"]) in kept_keys]
        tdq_state._info(
            f"skill_inventory: filtered on {opts['keyword']!r} — kept {len(rows)}, hid {hidden}"
        )
    else:
        rows = [(r["name"], r["condensed"], r["source"]) for r in records]
        filtered_recs = records
    if opts["as_json"]:
        payload = {"count": len(filtered_recs), "skills": filtered_recs}
        if opts["keyword"] and not opts["show_all"]:
            payload["hidden"] = hidden
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    if rows:
        for name, desc, source in rows:
            print(f"{name} | {desc} | {source}")
    else:
        print("(no skill on disk)")
    for line in REMINDER:
        print(line)
    if opts["keyword"] and not opts["show_all"]:
        print(f'— Hid {hidden} skill(s) not matching "{opts["keyword"]}"; see them all: {FULL_CMD}')


def main(argv):
    """CLI entrypoint for skill discovery and weighted auto-detection."""
    import tdq_rust_cli
    rust_rc = tdq_rust_cli.try_forward_to_rust_cli("skill", argv)
    if rust_rc is not None:
        return rust_rc
    opts, err = _parse_args(argv)
    if err:
        print(err, file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return 2
    records = inventory_records(
        opts["project"],
        use_agy_cli=opts["use_agy_cli"],
        include_claude=opts["include_claude"],
        claude_dir=opts["claude_dir"],
    )
    tdq_state._info(f"skill_inventory: discovered {len(records)} active skill(s)")
    if opts["match_query"] is not None:
        result = match_skills(
            records,
            opts["match_query"],
            files=opts["files"],
            top=opts["top"],
            include_framework=opts["include_framework"],
        )
        tdq_state._info(
            f"skill_inventory: matched {len(result['matches'])}/{len(records)} skill(s)"
        )
        _render_match(result, opts["as_json"])
        return 0
    _render_inventory(records, opts)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
