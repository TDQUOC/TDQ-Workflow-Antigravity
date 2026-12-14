#!/usr/bin/env python3
"""setup_status.py — collect how TDQ-Workflow is really set up on this machine.

The page this script feeds answers one question the config files alone cannot: what does
Claude Code ACTUALLY receive? So every number here comes from RUNNING the tool, never from
reading a declaration. Four blocks are collected:

  1. workflow   — skills on disk, hooks and their measured cost, the current request state,
                  and the seven rungs of the LSP ladder.
  2. dependency — graphify, agent-lsp: present or not, version, binary path.
  3. detail     — which language servers agent-lsp declares versus how many really start.
                  (lumen and ollama left the page with lumen in 0.58.0.)
  4. mcp        — the MCP servers Claude Code has registered, with their connection state.

Usage:
        python3 scripts/setup_status.py            # write setup_status.html at the repo root

Log service: one ISO-timestamped line per source on **stderr**, on by default, muted with
`TDQ_LOG=0` — the same contract as every other script in `scripts/`.
Exit: 0 always when the page could be written; a source that fails becomes a "không đọc được" (i18n-allow)
cell instead of an exception, because a half-known machine is still worth showing.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import context_surface  # noqa: E402 — the documentation surface and the hook timings
import skill_inventory  # noqa: E402 — the skills that really sit on disk
import tdq_lsp  # noqa: E402 — reuse its rung ladder
import setup_status_render  # noqa: E402 — the renderer, kept free of any machine access
import tdq_state  # noqa: E402 — the request state, read-only
import tdq_ten_lenh  # noqa: E402 — platform commands and subprocess wrapper

CAU_HINH_CLAUDE = os.path.expanduser("~/.claude.json")

# The MCP server that owns the language servers; its `args` are the DECLARED list and
# its `env` (DOTNET_ROOT for omnisharp) must be reproduced or the probe fails falsely.
MCP_LSP = "lsp"

# How many characters of an unparseable output are quoted back on the page. Enough to
# recognise a changed format, short enough not to paste a whole log into a table cell.
DAI_NGUYEN_VAN = 200

# One row per tool: (name, the argv that prints its version, the install hint).
CONG_CU = (
    ("graphify", ["--version"], "xem https://github.com/Graphify-Labs/graphify"),
    # Single source of truth: `tdq_lsp` is the module that owns the ladder, so the install
    # command lives there and is never re-typed here.
    ("agent-lsp", ["--version"], tdq_lsp.INSTALL_AGENT_LSP),
    ("rtk", ["--version"], "py -3 scripts/tdq_setup.py --with-rtk"),
    ("rg", ["--version"], "py -3 scripts/tdq_setup.py --with-rtk"),
)

# How long any single external command may take. `agent-lsp doctor` starts 14 real language
# servers and measured 6.0s on this machine, so 90s is generous without hanging a terminal.
TIMEOUT_MAC_DINH = 90

# How many times each hook is run before taking the median. `context_surface`
# defaults to 5; 3 keeps the page under a few seconds without losing the median.
LAN_DO_HOOK = 3

# Claude Code ships skills of its own, and no script can see them: they live inside
# the binary, not on disk. Saying so on the page is the honest alternative to a list
# that silently omits them.
GHI_CHU_SKILL_BUILTIN = (
    "Bảng này chỉ liệt kê skill có trên đĩa. Các skill built-in của Claude Code nằm trong "  # i18n-allow
    "chính binary nên script không đọc được — muốn xem đủ phải hỏi trong phiên chat.")  # i18n-allow

MASK = "***"

# The page lands at the repository root and is listed in .gitignore: it carries local paths,
# the declared language-server paths and the MCP inventory of this machine.
DUONG_DAN_RA = os.path.join(ROOT, "setup_status.html")

# Query parameters whose VALUE is a credential. Matched case-insensitively on the parameter
# name, so `tavilyApiKey` is caught by the `key` fragment without naming every vendor.
_TU_KHOA_BI_MAT = ("key", "token", "secret", "password", "passwd", "pwd", "credential", "auth")
_JSON_SECRET_KEYS = (
    r"api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|"
    r"secret[_-]?key|private[_-]?key|secret|token|password|passwd|authorization"
)
_JSON_KEY_PATTERN = rf"(?:[a-z0-9][a-z0-9_-]{{0,47}}[_-])?(?:{_JSON_SECRET_KEYS})"

_RE_PEM_PRIVATE_KEY = re.compile(
    r"-----BEGIN [A-Z0-9 ]{0,32}PRIVATE KEY-----[^\"']{0,16384}?-----END [A-Z0-9 ]{0,32}PRIVATE KEY-----"
)
_RE_ESCAPED_JSON_SECRET = re.compile(
    rf'(?i)(\\"{_JSON_KEY_PATTERN}\\"\s*:\s*\\")((?:[^"\\]|\\[^"])+)(\\")'
)
_RE_JSON_SECRET = re.compile(
    rf'(?i)((?<!\\)"{_JSON_KEY_PATTERN}"\s*:\s*")((?:[^"\\]|\\.)+)(")'
)
_RE_ASSIGN_SECRET = re.compile(
    rf'(?i)\b({_JSON_KEY_PATTERN}\s*=\s*")((?:[^"\\]|\\.)+)(")'
)
_RE_THAM_SO = re.compile(
    r"(?i)([?&][^?=&\s]{0,64}(?:" + "|".join(_TU_KHOA_BI_MAT) + r")[^?=&\s]{0,64}=)([^&\s\"'#]+)")
_RE_HEADER_DIGEST = re.compile(
    r'(?i)\b(authorization\s*:\s*digest\s+)'
    r'((?:[a-z0-9_-]+=(?:\\?"(?:[^"\\\r\n]|\\[^"\r\n])*\\?"|[^\s,"\'\\\r\n]+)'
    r'(?:\s*,\s*[a-z0-9_-]+=(?:\\?"(?:[^"\\\r\n]|\\[^"\r\n])*\\?"|[^\s,"\'\\\r\n]+))*)'
    r'|[^\s"\'&\r\n]+)')
_RE_HEADER = re.compile(
    r"(?i)\b(authorization\s*:\s*(?:(?:bearer|basic|token|api-?key|digest)\s+)?)([^\s\"'&]+)")
# A key does not only travel in a URL: a stdio MCP server takes it as a command-line flag
# (`--api-key=...`) and Claude Code passes others through the server's `env` block
# (`TAVILY_API_KEY=...`). Both shapes reach this page, so both are fenced here.
_RE_CO_LENH = re.compile(
    r"(?i)(?:^|(?<=[\s\"']))(--?[a-z0-9._-]{0,64}?(?:"
    + "|".join(_TU_KHOA_BI_MAT)
    + r")[a-z0-9._-]{0,64}[=\s])([^\s&\"']+)")
_RE_BIEN_MT = re.compile(
    r"\b([A-Z][A-Z0-9_]{0,64}(?:" + "|".join(k.upper() for k in _TU_KHOA_BI_MAT)
    + r")[A-Z0-9_]{0,64}=)([^\s&\"']+)")
_RE_JWT = re.compile(
    r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}(?![A-Za-z0-9_-])"
)
_RE_WIN_DRIVE = re.compile(r"^[A-Za-z]:")


# ----------------------------------------------------------------- log service

def _log_enabled():
    return os.environ.get("TDQ_LOG", "1") != "0"


def _log(message):
    """One ISO-timestamped line on stderr. Muted with TDQ_LOG=0 — the tdq_state contract."""
    if _log_enabled():
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        print(f"[{stamp}] setup_status: {message}", file=sys.stderr)


# ------------------------------------------------------------------- masking

def _mask_quoted_group(match: re.Match[str]) -> str:
    """Keep surrounding key/quotes while replacing the inner secret value with MASK."""
    return match.group(1) + MASK + match.group(3)


def _mask_prefix_group(match: re.Match[str]) -> str:
    """Keep key/flag/header prefix while replacing the secret value with MASK."""
    return match.group(1) + MASK


def mask_secrets(text: str | None) -> str:
    """Replace every credential value in `text` with `***`.

    This is the LAST fence before a string reaches the HTML file: `claude mcp list` prints the
    Tavily API key inline inside the server URL, and this repository is public. Masking keeps
    the parameter NAME so the page still shows that a key is configured.
    """
    if not text:
        return ""
    masked = _RE_PEM_PRIVATE_KEY.sub(MASK, str(text))
    for regex in (_RE_ESCAPED_JSON_SECRET, _RE_JSON_SECRET, _RE_ASSIGN_SECRET):
        masked = regex.sub(_mask_quoted_group, masked)
    for regex in (_RE_THAM_SO, _RE_CO_LENH, _RE_BIEN_MT, _RE_HEADER_DIGEST, _RE_HEADER):
        masked = regex.sub(_mask_prefix_group, masked)
    return _RE_JWT.sub(MASK, masked)


def _home_path_variants() -> list[str]:
    """Collect normalized user home directory path variants (len >= 4), longest first."""
    raw_dirs = (
        os.path.expanduser("~"),
        os.environ.get("HOME", ""),
        os.environ.get("USERPROFILE", ""),
    )
    variants: set[str] = set()
    for raw_dir in raw_dirs:
        cleaned = (raw_dir or "").strip().rstrip("/\\")
        if len(cleaned) < 4 or cleaned == "~":
            continue
        fwd = cleaned.replace("\\", "/")
        bwd = cleaned.replace("/", "\\")
        variants.add(fwd)
        variants.add(bwd)
        if "\\" in bwd:
            variants.add(bwd.replace("\\", "\\\\"))
    return sorted(variants, key=len, reverse=True)


def mask_home_paths(text: str | None) -> str:
    """Replace current user home directory paths (forward and backslash forms) with `~`."""
    if not text:
        return ""
    masked = str(text)
    for variant in _home_path_variants():
        flags = re.IGNORECASE if os.name == "nt" or _RE_WIN_DRIVE.match(variant) else 0
        pattern = re.compile(re.escape(variant) + r"(?![A-Za-z0-9._-])", flags)
        masked = pattern.sub("~", masked)
    return masked


# ------------------------------------------------------------ external commands

def _run_tool(binary, args, goi_y="", timeout=TIMEOUT_MAC_DINH, env=None):
    """Run one external command and describe the outcome instead of raising.

    A machine missing `graphify` is a normal state of the world, not a crash: the caller gets
    `co=False` plus the command that would install it, and the page shows a "chưa cài" cell. (i18n-allow)
    Every captured stream goes through `mask_secrets` before it leaves this function.
    """
    if binary in ("rtk", "rg"):
        import rtk_integration
        duong_dan = (rtk_integration.locate_rtk_binary()
                     if binary == "rtk" else rtk_integration.locate_rg_binary()) or ""
    else:
        duong_dan = shutil.which(binary)
    if not duong_dan:
        _log(f"{binary}: not installed")
        return {"co": False, "chay_duoc": False, "duong_dan": "", "ma": None,
                "ra": "", "loi": "", "chi_tiet": "chưa cài", "goi_y": goi_y}  # i18n-allow

    bat_dau = datetime.datetime.now()
    try:
        moi_truong = None if env is None else {**os.environ, **env}
        # `encoding=` rather than a bare `text=True`: on Windows text mode would otherwise
        # decode through the active code page — the cross-platform rule this repo tracks.
        ket_qua = tdq_ten_lenh.chay_subprocess([duong_dan] + list(args), capture_output=True,
                                               encoding="utf-8", errors="replace",
                                               timeout=timeout, env=moi_truong)
    except subprocess.TimeoutExpired:
        _log(f"{binary}: timed out after {timeout}s")
        return {"co": True, "chay_duoc": False, "duong_dan": duong_dan, "ma": None,
                "ra": "", "loi": "", "chi_tiet": f"quá hạn {timeout}s", "goi_y": goi_y}  # i18n-allow
    except OSError as err:
        _log(f"{binary}: failed to start — {err}")
        return {"co": True, "chay_duoc": False, "duong_dan": duong_dan, "ma": None,
                "ra": "", "loi": "", "chi_tiet": f"không chạy được: {err}", "goi_y": goi_y}  # i18n-allow

    giay = (datetime.datetime.now() - bat_dau).total_seconds()
    _log(f"{binary} {' '.join(args)}: rc={ket_qua.returncode} in {giay:.1f}s")
    return {"co": True, "chay_duoc": True, "duong_dan": duong_dan,
            "ma": ket_qua.returncode,
            "ra": mask_secrets(ket_qua.stdout or ""),
            "loi": mask_secrets(ket_qua.stderr or ""),
            "chi_tiet": "", "goi_y": goi_y}


# --------------------------------------------------------------- data skeleton

def khung_du_lieu():
    """The exact shape the renderer consumes — four blocks, always present, never partial.

    Fixing the shape here is what lets a failing source degrade into a "không đọc được" cell: (i18n-allow)
    the renderer never has to ask whether a key exists, only whether it was filled in.
    """
    return {
        "meta": {
            "sinh_luc": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "project": ROOT,
            "python": sys.version.split()[0],
        },
        "workflow": {"skill": [], "hook": [], "state": {}, "bac": [], "loi": {}},
        "dependency": [],
        "chi_tiet": {"lsp": {}},
        "mcp": {"server": [], "loi": ""},
    }


# ------------------------------------------------------------------ collectors

def _dong_dau(text):
    """First non-empty line of `text`, or "" — version banners often carry trailing noise."""
    for dong in (text or "").splitlines():
        if dong.strip():
            return dong.strip()
    return ""


def thu_dependency():
    """One row per external tool: present or not, version, binary path, install hint.

    Every tool gets a row even when it is absent, so the page can say "chưa cài" out loud (i18n-allow)
    instead of quietly leaving a gap the reader has to notice.
    """
    hang = []
    for ten, args, goi_y in CONG_CU:
        ket_qua = _run_tool(ten, args, goi_y=goi_y)
        if not ket_qua["co"]:
            ban = "chưa cài"  # i18n-allow
        else:
            ban = _dong_dau(ket_qua["ra"]) or _dong_dau(ket_qua["loi"]) or "không đọc được"  # i18n-allow
        co = ket_qua["co"]
        chi_tiet = ket_qua["chi_tiet"]
        if ten == "rtk" and co:
            gain_res = _run_tool("rtk", ["gain"], goi_y=goi_y)
            if not gain_res.get("chay_duoc") or gain_res.get("ma", 0) != 0:
                co = False
                chi_tiet = "trùng tên Rust Type Kit"  # i18n-allow
                ban = f"{ban} ({chi_tiet})" if ban != "không đọc được" else chi_tiet  # i18n-allow
        hang.append({
            "ten": ten,
            "co": co,
            "ban": ban,
            "duong_dan": ket_qua["duong_dan"],
            "chi_tiet": chi_tiet,
            "goi_y": goi_y,
        })
    return hang


# The five sources of the workflow block, each wrapped so a test can swap it for a fixture and
# so one broken source cannot take the other four down with it.

def _nguon_skill(project):
    return skill_inventory.inventory(project)


def _im_lang_module_muon():
    """Propagate TDQ_LOG=0 to the borrowed modules that read their OWN env variable.

    `context_surface` mutes on `TDQ_SURFACE_LOG`, not on `TDQ_LOG`. Without this, muting the
    page generator would still leave nine lines of somebody else's log on stderr — and a mute
    switch that only half works is worse than none.
    """
    if not _log_enabled():
        os.environ["TDQ_SURFACE_LOG"] = "0"


def _nguon_hook():
    _im_lang_module_muon()
    return context_surface.scan()


def _nguon_do_hook(runs=LAN_DO_HOOK):
    _im_lang_module_muon()
    return context_surface.measure_hooks(runs=runs)


def _nguon_state():
    return tdq_state.load(ROOT, heal=False)


def _nguon_bac(project):
    return tdq_lsp.chay_kiem(project)


def _thu_mot_nguon(loi, ten, ham, mac_dinh):
    """Call one source; on failure record why in `loi[ten]` and fall back to `mac_dinh`.

    Broad by design: this page must survive any machine it is pointed at, and a source that
    explodes is itself a fact worth displaying rather than a reason to produce nothing.
    """
    try:
        return ham()
    except Exception as err:  # noqa: BLE001 — the failure IS the datum, see the docstring
        loi[ten] = f"{type(err).__name__}: {err}"
        _log(f"source {ten} failed — {err}")
        return mac_dinh


def _hang_bac(bac):
    nhan = "ĐẠT" if bac.dat else ("CẢNH BÁO" if bac.chi_canh_bao else "THIẾU")  # i18n-allow
    return {"so": bac.so, "ten": bac.ten, "nhan": nhan,
            "chi_tiet": bac.chi_tiet, "lenh_cai": bac.lenh_cai}


def thu_workflow(project=ROOT):
    """Skills on disk, hooks and their measured cost, the request state, the seven rungs."""
    loi = {}
    skill = _thu_mot_nguon(loi, "skill", lambda: _nguon_skill(project), [])
    hook = _thu_mot_nguon(loi, "hook", _nguon_hook, [])
    do_hook = _thu_mot_nguon(loi, "do_hook", _nguon_do_hook, [])
    state = _thu_mot_nguon(loi, "state", _nguon_state, {})
    bac = _thu_mot_nguon(loi, "bac", lambda: _nguon_bac(project), [])
    _log(f"workflow: {len(skill)} skill · {len(hook)} doc row · {len(bac)} rung")
    return {
        "skill": [{"ten": t, "mo_ta": m, "nguon": n} for t, m, n in skill],
        "hook": [list(h) for h in hook],
        "do_hook": [list(h) for h in do_hook],
        "state": dict(state),
        "bac": [_hang_bac(b) for b in bac],
        "ghi_chu_builtin": GHI_CHU_SKILL_BUILTIN,
        "loi": loi,
    }


# ------------------------------------------------- what Claude Code really receives

# `claude mcp list` prints one server per line: "<name>: <url or command> - <mark> <state>".
_RE_MCP = re.compile(r"^(?P<ten>[^:]+):\s+(?P<dich>.*?)\s+-\s+(?P<trang_thai>[^-]+)$")

# `agent-lsp doctor` prints one block per server, opened by "● <lang> (<binary>)".
_RE_DOCTOR_DAU = re.compile(r"^●\s+(?P<lang>\S+)\s+\((?P<binary>[^)]+)\)")
_RE_DOCTOR_TRANG_THAI = re.compile(r"^\s+Status:\s+(?P<trang_thai>\S+)")
_RE_DOCTOR_TOM_TAT = re.compile(
    r"^\s*Summary:\s*(?P<ok>\d+)\s+ok,\s*(?P<hong>\d+)\s+failed", re.M)

DAU_NOI_DUOC = ("✔", "✓", "connected")


def _cau_hinh_lsp():
    """The `lsp` entry of active host MCP config — DECLARED language servers plus env."""
    if tdq_lsp._is_antigravity_host():
        for cand in tdq_lsp._agy_mcp_configs():
            entry = (tdq_lsp._doc_json(cand).get("mcpServers") or {}).get(MCP_LSP)
            if isinstance(entry, dict):
                return entry
        return {}
    with open(CAU_HINH_CLAUDE, encoding="utf-8") as f:
        return (json.load(f).get("mcpServers") or {}).get(MCP_LSP) or {}


def _trich_nguyen_van(text):
    goc = " ".join((text or "").split())
    return goc[:DAI_NGUYEN_VAN]


def _doc_mcp(ket_qua):
    """Parse `claude mcp list` into rows. Unrecognised output is reported, never guessed."""
    if not ket_qua["co"]:
        return [], f"claude {ket_qua['chi_tiet']}"
    server = []
    for dong in ket_qua["ra"].splitlines():
        khop = _RE_MCP.match(dong.rstrip())
        if not khop:
            continue
        trang_thai = khop.group("trang_thai").strip()
        server.append({
            "ten": khop.group("ten").strip(),
            "dich": khop.group("dich").strip(),
            "trang_thai": trang_thai,
            "noi_duoc": any(d in trang_thai.casefold() for d in DAU_NOI_DUOC),
        })
    if server:
        return server, ""
    return [], ("không phân tích được output của `claude mcp list` — nguyên văn: "  # i18n-allow
                + _trich_nguyen_van(ket_qua["ra"] or ket_qua["loi"]))


def _doc_khai_bao(args):
    """Split the declared `<lang>:<binary>,<flags>` arguments into (lang, binary) pairs."""
    khai = []
    for arg in tdq_lsp._filter_doctor_args(args):
        lang, dau, phan_con_lai = str(arg).partition(":")
        if dau:
            khai.append({"lang": lang, "binary": phan_con_lai.split(",")[0]})
    return khai


def _doc_doctor(ket_qua):
    """Parse `agent-lsp doctor` into {lang: status}. Unrecognised output is reported."""
    trang_thai = {}
    lang_hien_tai = None
    for dong in ket_qua["ra"].splitlines():
        dau = _RE_DOCTOR_DAU.match(dong)
        if dau:
            lang_hien_tai = dau.group("lang")
            continue
        khop = _RE_DOCTOR_TRANG_THAI.match(dong)
        if khop and lang_hien_tai:
            trang_thai[lang_hien_tai] = khop.group("trang_thai").strip()
            lang_hien_tai = None
    return trang_thai


def _doi_chieu_doctor(ket_qua, trang_thai):
    """Cross-check the probe against its own verdict; return a warning, "" when they agree.

    The per-server `Status:` lines and the final `Summary:` line are two independent claims by
    the same tool, and the exit code is a third. They agreeing is what makes the "received"
    column trustworthy; a silent disagreement is exactly the failure this page exists to catch.

    Deliberately NOT a signal: the `[error] LSP server ... exited with error after 0s` lines on
    stderr. Measured three runs in a row, they named a different set of servers each time
    (4 → 7 → 5 lines) while `Summary` and the exit code stayed put — shutdown noise, not a dead
    server. Counting them would report failures that are not real.
    """
    canh_bao = []
    ma = ket_qua.get("ma")
    if ma not in (0, None):
        canh_bao.append(f"`agent-lsp doctor` thoát mã {ma}")  # i18n-allow
    dem_ok = sum(1 for t in trang_thai.values() if t == "ok")
    khop = _RE_DOCTOR_TOM_TAT.search(ket_qua.get("ra") or "")
    if not khop:
        canh_bao.append("không thấy dòng Summary của `agent-lsp doctor` để đối chiếu")  # i18n-allow
    elif int(khop.group("ok")) != dem_ok:
        canh_bao.append(
            f"doctor tự tổng kết {khop.group('ok')} ok / {khop.group('hong')} failed nhưng "  # i18n-allow
            f"đếm theo từng server chỉ ra {dem_ok} ok")  # i18n-allow
    return " · ".join(canh_bao)


def _ghep_lsp(khai_bao, trang_thai, chi_tiet):
    """Pair each DECLARED server with what the live probe said about it."""
    may = []
    for muc in khai_bao:
        may.append({**muc, "trang_thai": trang_thai.get(muc["lang"], "không rõ")})  # i18n-allow
    chet = [m for m in may if m["trang_thai"] != "ok"]
    return {
        "may": may,
        "so_khai_bao": len(may),
        "so_song": len(may) - len(chet),
        "chet": chet,
        "chi_tiet": chi_tiet,
    }


def _agy_mcp_servers():
    """Collect configured MCP servers across Antigravity mcp_config.json files."""
    merged = {}
    for cand in reversed(tdq_lsp._agy_mcp_configs()):
        servers = tdq_lsp._doc_json(cand).get("mcpServers")
        if isinstance(servers, dict):
            for name, entry in servers.items():
                if isinstance(entry, dict):
                    merged[str(name)] = entry
    return merged


def _collect_agy_server_state(plugins: list) -> tuple[set, object]:
    """Collect enabled MCP server names and tdq-workflow-agy enabled state."""
    enabled_servers = set()
    plugin_enabled = None
    for item in plugins:
        if not isinstance(item, dict):
            continue
        if item.get("name") == "tdq-workflow-agy":
            plugin_enabled = bool(item.get("enabled"))
        if item.get("enabled"):
            enabled_servers.update(str(s) for s in (item.get("mcpServers") or []))
    return enabled_servers, plugin_enabled


def _parse_agy_enabled_servers(agy_res):
    """Extract enabled MCP server names and tdq-workflow-agy enabled state from agy JSON."""
    if not (agy_res["co"] and agy_res["chay_duoc"] and agy_res["ma"] == 0):
        return set(), None, ""
    try:
        plugins = json.loads(agy_res["ra"] or "[]")
    except ValueError:
        return set(), None, "unparseable `agy plugin list --json` output"
    if not isinstance(plugins, list):
        return set(), None, ""
    enabled_servers, plugin_enabled = _collect_agy_server_state(plugins)
    return enabled_servers, plugin_enabled, ""


def _format_agy_server_row(name, entry, enabled_servers, plugin_enabled):
    """Format one Antigravity MCP server status row with secret masking."""
    cmd = str(entry.get("command") or "")
    args_str = " ".join(str(a) for a in (entry.get("args") or []))
    connected = bool(cmd) and (
        name in enabled_servers or plugin_enabled is True or plugin_enabled is None
    )
    return {
        "ten": name,
        "dich": mask_secrets(f"{cmd} {args_str}".strip()),
        "trang_thai": "✔ Enabled" if connected else "disabled",
        "noi_duoc": connected,
    }


def _thu_mcp_agy():
    """Read Antigravity MCP servers from mcp_config.json and `agy plugin list --json`."""
    agy_res = _run_tool("agy", ["plugin", "list", "--json"],
                        goi_y="install Antigravity CLI (`agy`)")
    enabled_servers, plugin_enabled, chi_tiet = _parse_agy_enabled_servers(agy_res)
    servers_map = _agy_mcp_servers()
    rows = [
        _format_agy_server_row(name, entry, enabled_servers, plugin_enabled)
        for name, entry in servers_map.items()
    ]
    if not rows and not chi_tiet:
        chi_tiet = "no MCP servers found in Antigravity mcp_config.json"
    return rows, chi_tiet


def thu_thuc_nhan():
    """The "declared versus received" block: MCP servers and language servers, probed live."""
    if tdq_lsp._is_antigravity_host():
        server, mcp_chi_tiet = _thu_mcp_agy()
    else:
        mcp_ket_qua = _run_tool("claude", ["mcp", "list"],
                                goi_y="cài Claude Code CLI để đọc danh sách MCP")  # i18n-allow
        server, mcp_chi_tiet = _doc_mcp(mcp_ket_qua)

    try:
        cau_hinh = _cau_hinh_lsp()
        loi_cau_hinh = ""
    except (OSError, ValueError) as err:
        cau_hinh, loi_cau_hinh = {}, f"không đọc được {CAU_HINH_CLAUDE}: {err}"  # i18n-allow

    doctor_args = tdq_lsp._filter_doctor_args(cau_hinh.get("args"))
    khai_bao = _doc_khai_bao(doctor_args)
    doctor = _run_tool("agent-lsp", ["doctor"] + doctor_args,
                       goi_y="cài agent-lsp để dò sống language server",  # i18n-allow
                       env=cau_hinh.get("env") or None)
    if not doctor["co"]:
        trang_thai, lsp_chi_tiet = {}, f"agent-lsp {doctor['chi_tiet']}"
    else:
        trang_thai = _doc_doctor(doctor)
        lsp_chi_tiet = _doi_chieu_doctor(doctor, trang_thai) if trang_thai else (
            "không phân tích được output của `agent-lsp doctor` — nguyên văn: "  # i18n-allow
            + _trich_nguyen_van(doctor["ra"] or doctor["loi"]))
    lsp_chi_tiet = " · ".join(x for x in (loi_cau_hinh, lsp_chi_tiet) if x)

    _log(f"received: {len(server)} MCP server · {len(trang_thai)}/{len(khai_bao)} LSP answered")
    return {
        "mcp": {"server": server, "chi_tiet": mcp_chi_tiet},
        "lsp": _ghep_lsp(khai_bao, trang_thai, lsp_chi_tiet),
    }


def thu_tat_ca(project=ROOT):
    """Fill the skeleton of `khung_du_lieu()` from every source — the renderer's whole input."""
    _log("collecting all four blocks")
    du_lieu = khung_du_lieu()
    du_lieu["meta"]["project"] = project
    du_lieu["workflow"] = thu_workflow(project)
    du_lieu["dependency"] = thu_dependency()
    thuc_nhan = thu_thuc_nhan()
    du_lieu["chi_tiet"] = {"lsp": thuc_nhan["lsp"]}
    du_lieu["mcp"] = thuc_nhan["mcp"]
    return du_lieu


def main(argv=None):
    """Collect, render, write the page. Exit 0 whenever the file could be written."""
    del argv  # the command takes no option yet; the signature keeps main() testable
    bat_dau = datetime.datetime.now()
    du_lieu = thu_tat_ca()
    html = setup_status_render.render(du_lieu)
    with open(DUONG_DAN_RA, "w", encoding="utf-8") as f:
        f.write(html)
    giay = (datetime.datetime.now() - bat_dau).total_seconds()
    _log(f"wrote {DUONG_DAN_RA} in {giay:.1f}s")
    print(DUONG_DAN_RA)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
