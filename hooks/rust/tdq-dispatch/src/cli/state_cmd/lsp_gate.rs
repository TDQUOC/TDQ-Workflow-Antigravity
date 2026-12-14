use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use super::render::lenh_cho_project;
use super::schema::{fail_syntax, warn_log, BY_MAX};
use super::time_utils::now_iso_offset;

pub(super) const LSP_FILE_BANG: &str = "docs/tdq/.tdq-lsp-module.json";
pub(super) const LSP_HAN_GIAY: u64 = 24 * 3600;
pub(super) const LSP_NGUONG_FILE: usize = 3;

pub(super) fn lsp_sha1_hex16(data: &[u8]) -> String {
    let mut h: [u32; 5] = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0];
    let bit_len = (data.len() as u64).wrapping_mul(8);
    let mut buf = data.to_vec();
    buf.push(0x80);
    while buf.len() % 64 != 56 {
        buf.push(0);
    }
    buf.extend_from_slice(&bit_len.to_be_bytes());
    for chunk in buf.as_chunks::<64>().0 {
        let mut w = [0u32; 80];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([chunk[i * 4], chunk[i * 4 + 1], chunk[i * 4 + 2], chunk[i * 4 + 3]]);
        }
        for i in 16..80 {
            w[i] = (w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16]).rotate_left(1);
        }
        let (mut a, mut b, mut c, mut d, mut e) = (h[0], h[1], h[2], h[3], h[4]);
        for (i, &wi) in w.iter().enumerate() {
            let (f, k) = match i {
                0..=19 => ((b & c) | ((!b) & d), 0x5A827999u32),
                20..=39 => (b ^ c ^ d, 0x6ED9EBA1u32),
                40..=59 => ((b & c) | (b & d) | (c & d), 0x8F1BBCDCu32),
                _ => (b ^ c ^ d, 0xCA62C1D6u32),
            };
            let temp = a.rotate_left(5).wrapping_add(f).wrapping_add(e).wrapping_add(k).wrapping_add(wi);
            e = d;
            d = c;
            c = b.rotate_left(30);
            b = a;
            a = temp;
        }
        h[0] = h[0].wrapping_add(a);
        h[1] = h[1].wrapping_add(b);
        h[2] = h[2].wrapping_add(c);
        h[3] = h[3].wrapping_add(d);
        h[4] = h[4].wrapping_add(e);
    }
    format!("{:08x}{:08x}", h[0], h[1])
}

pub(super) fn lsp_read_mcp_args(default_root: &Path) -> Vec<String> {
    let home = std::env::var_os("HOME")
        .or_else(|| std::env::var_os("USERPROFILE"))
        .map(PathBuf::from);
    let force_claude = std::env::var("TDQ_HOST").is_ok_and(|h| h.trim().eq_ignore_ascii_case("claude"));
    let force_agy = std::env::var("TDQ_HOST").is_ok_and(|h| matches!(h.trim().to_ascii_lowercase().as_str(), "antigravity" | "agy"));
    let mut cands = Vec::new();
    if let Some(ref h) = home {
        let has_gem = h.join(".gemini/config").is_dir() || h.join(".gemini/antigravity").is_dir();
        if force_agy || (!force_claude && has_gem && !h.join(".claude.json").exists() && !h.join(".claude").is_dir()) {
            cands.push(h.join(".gemini/config/mcp_config.json"));
            cands.push(h.join(".gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
        } else {
            cands.push(h.join(".claude.json"));
            if !force_claude && has_gem {
                cands.push(h.join(".gemini/config/mcp_config.json"));
                cands.push(h.join(".gemini/config/plugins/tdq-workflow-agy/mcp_config.json"));
            }
        }
    }
    if let Ok(pr) = std::env::var("TDQ_PLUGIN_ROOT") {
        cands.push(PathBuf::from(pr).join("mcp_config.json"));
    }
    cands.push(default_root.join("plugins/tdq-workflow-agy/mcp_config.json"));
    for cand in cands {
        let Ok(raw) = fs::read_to_string(&cand) else { continue };
        let Ok(val) = serde_json::from_str::<Value>(&raw) else { continue };
        if let Some(arr) = val.pointer("/mcpServers/lsp/args").and_then(Value::as_array) {
            return arr.iter().filter_map(|v| v.as_str().map(str::to_string)).collect();
        }
    }
    Vec::new()
}

pub(super) fn lsp_ext_lang(name: &str) -> Option<&'static str> {
    let ext = Path::new(name).extension().and_then(|e| e.to_str())?;
    match format!(".{}", ext).as_str() {
        ".py" => Some("python"),
        ".ts" | ".tsx" | ".mts" => Some("typescript"),
        ".js" | ".jsx" | ".mjs" | ".cjs" => Some("javascript"),
        ".go" => Some("go"),
        ".rs" => Some("rust"),
        ".java" => Some("java"),
        ".rb" => Some("ruby"),
        ".php" => Some("php"),
        ".c" | ".h" => Some("c"),
        ".cpp" | ".cc" | ".hpp" => Some("cpp"),
        ".cs" => Some("csharp"),
        ".kt" | ".kts" => Some("kotlin"),
        ".lua" => Some("lua"),
        ".swift" => Some("swift"),
        ".zig" => Some("zig"),
        ".css" | ".scss" => Some("css"),
        ".html" => Some("html"),
        ".tf" => Some("terraform"),
        ".scala" => Some("scala"),
        ".gleam" => Some("gleam"),
        ".ex" | ".exs" => Some("elixir"),
        ".prisma" => Some("prisma"),
        ".sql" => Some("sql"),
        ".clj" | ".cljs" => Some("clojure"),
        ".nix" => Some("nix"),
        ".dart" => Some("dart"),
        _ => None,
    }
}

pub(super) fn lsp_markers_for_family(ho: &str) -> &'static [&'static str] {
    match ho {
        "typescript" => &["tsconfig.json", "jsconfig.json", "package.json"],
        "python" => &["pyrightconfig.json", "pyproject.toml", "setup.py", "setup.cfg"],
        "lua" => &[".luarc.json", ".luarc.jsonc"],
        "c" | "cpp" => &["compile_commands.json", "compile_flags.txt"],
        "go" => &["go.mod"],
        "rust" => &["Cargo.toml"],
        "java" | "kotlin" => &["pom.xml", "build.gradle", "build.gradle.kts"],
        "ruby" => &["Gemfile", "*.gemspec"],
        "php" => &["composer.json"],
        "csharp" => &["*.csproj", "*.sln"],
        "swift" => &["Package.swift"],
        "zig" => &["build.zig"],
        "scala" => &["build.sbt", "build.sc"],
        "gleam" => &["gleam.toml"],
        "elixir" => &["mix.exs"],
        "dart" => &["pubspec.yaml"],
        "clojure" => &["deps.edn", "project.clj"],
        "nix" => &["flake.nix", "default.nix"],
        "terraform" => &["main.tf", ".terraform.lock.hcl"],
        "prisma" => &["schema.prisma", "package.json"],
        "sql" => &[".sqls.yml", "config.yml"],
        _ => &[],
    }
}

pub(super) fn lsp_skip_dir(name: &str) -> bool {
    matches!(
        name,
        ".git" | "node_modules" | ".venv" | "venv" | "__pycache__" | "dist" | "build"
            | "graphify-out" | ".pytest_cache" | ".mypy_cache" | "target" | "vendor"
    ) || name.starts_with("portable_")
        || name.starts_with('.')
}

pub(super) fn lsp_skip_rel(rel: &str) -> bool {
    let t = rel.trim_matches('/');
    !t.is_empty()
        && t != "."
        && ["plugins", "docs/architecture", "docs/tdq/artifacts", "docs/tdq/cache"]
            .iter()
            .any(|p| t == *p || t.starts_with(&format!("{p}/")))
}

pub(super) fn lsp_collect_files(project: &Path) -> BTreeMap<String, Vec<String>> {
    let mut by_dir: BTreeMap<String, Vec<String>> = BTreeMap::new();
    if project.join(".git").exists() {
        let mut cmd = Command::new("git");
        cmd.args(["-C", &project.to_string_lossy(), "ls-files", "-co", "--exclude-standard", "-z"]);
        if let Ok(out) = crate::anti_hang::run_command_with_timeout_pgid(
            cmd,
            Duration::from_secs(10),
            Duration::from_millis(crate::anti_hang::DEFAULT_KILL_GRACE_MS),
        ) {
            if !out.timed_out && out.exit_code == 0 {
                for slice in out.stdout.split(|&b| b == 0) {
                    let s = String::from_utf8_lossy(slice).trim().replace('\\', "/");
                    if s.is_empty() { continue; }
                    let (dir, name) = s.rsplit_once('/').unwrap_or(("", s.as_str()));
                    if !dir.split('/').filter(|p| !p.is_empty()).any(lsp_skip_dir) && !lsp_skip_rel(dir) {
                        by_dir.entry(if dir.is_empty() { ".".into() } else { dir.into() }).or_default().push(name.into());
                    }
                }
                return by_dir;
            }
        }
    }
    let mut stack = vec![(project.to_path_buf(), ".".to_string())];
    while let Some((dir_path, rel)) = stack.pop() {
        let Ok(entries) = fs::read_dir(&dir_path) else { continue };
        let mut names = Vec::new();
        for entry in entries.flatten() {
            let p = entry.path();
            let name = entry.file_name().to_string_lossy().into_owned();
            if p.is_dir() {
                let sub = if rel == "." { name.clone() } else { format!("{rel}/{name}") };
                if !lsp_skip_dir(&name) && !lsp_skip_rel(&sub) {
                    stack.push((p, sub));
                }
            } else if p.is_file() {
                names.push(name);
            }
        }
        by_dir.insert(rel, names);
    }
    by_dir
}

pub(super) fn lsp_deepest_root(rel: &str, roots: &HashSet<String>) -> String {
    let mut cur = rel.to_string();
    while !cur.is_empty() && cur != "." {
        if roots.contains(&cur) {
            return cur;
        }
        cur = cur.rsplit_once('/').map(|(p, _)| p.to_string()).unwrap_or_else(|| ".".to_string());
    }
    ".".to_string()
}

pub(super) fn lsp_marker_present(ho: &str, files: &HashSet<String>) -> String {
    for &moc in lsp_markers_for_family(ho) {
        if let Some(suf) = moc.strip_prefix("*.") {
            let mut sorted: Vec<&String> = files.iter().collect();
            sorted.sort();
            if let Some(m) = sorted.into_iter().find(|f| f.ends_with(&format!(".{suf}"))) {
                return m.clone();
            }
        } else if files.contains(moc) {
            return moc.to_string();
        }
    }
    String::new()
}

pub(super) struct LspModLite {
    pub(super) id: String,
    pub(super) lang: String,
    pub(super) goc: String,
    pub(super) moc: String,
}

pub(super) fn lsp_detect_modules(project: &Path) -> Vec<LspModLite> {
    let by_dir = lsp_collect_files(project);
    let families = ["typescript", "python", "lua", "c", "cpp", "go", "rust", "java", "ruby", "php", "csharp", "kotlin", "swift", "zig", "scala", "gleam", "elixir", "dart", "clojure", "nix", "terraform", "prisma", "sql", "css", "html"];
    let mut goc_map: HashMap<&str, HashMap<String, String>> = HashMap::new();
    let mut nguon: HashMap<&str, Vec<(String, &'static str)>> = HashMap::new();
    for (rel, files) in &by_dir {
        let fset: HashSet<String> = files.iter().cloned().collect();
        for &ho in &families {
            let moc = lsp_marker_present(ho, &fset);
            if !moc.is_empty() {
                goc_map.entry(ho).or_default().insert(rel.clone(), moc);
            }
        }
        for name in files {
            if let Some(lang) = lsp_ext_lang(name) {
                nguon.entry(if lang == "javascript" { "typescript" } else { lang }).or_default().push((rel.clone(), lang));
            }
        }
    }
    let mut out = Vec::new();
    for (ho, list) in nguon {
        let goc_ho = goc_map.get(ho).cloned().unwrap_or_default();
        let ho_roots: HashSet<String> = goc_ho.keys().cloned().collect();
        let mut nhom: HashMap<String, Vec<&'static str>> = HashMap::new();
        for (rel, lang) in list {
            nhom.entry(lsp_deepest_root(&rel, &ho_roots)).or_default().push(lang);
        }
        while let Some(g) = nhom.iter().filter(|(k, v)| k.as_str() != "." && v.len() < LSP_NGUONG_FILE).map(|(k, _)| k.clone()).max_by_key(|r| r.matches('/').count()) {
            let parent_dir = g.rsplit_once('/').map(|(p, _)| p).unwrap_or(".");
            let combined: HashSet<String> = nhom.keys().cloned().chain(ho_roots.iter().cloned()).collect();
            let cha = lsp_deepest_root(parent_dir, &combined);
            let moved = nhom.remove(&g).unwrap_or_default();
            nhom.entry(cha).or_default().extend(moved);
        }
        for (g, langs) in nhom.into_iter().filter(|(_, v)| v.len() >= LSP_NGUONG_FILE) {
            let lang = if ho == "typescript" && !langs.contains(&"typescript") { "javascript" } else { ho };
            out.push(LspModLite { id: format!("{lang}:{g}"), lang: lang.into(), moc: goc_ho.get(&g).cloned().unwrap_or_default(), goc: g });
        }
    }
    out.sort_by(|a, b| a.id.cmp(&b.id));
    out
}

pub(super) fn lsp_dong_mcp(args: &[String], lang: &str) -> String {
    let khai: HashSet<&str> = args.iter().filter_map(|a| a.split_once(':').map(|(k, _)| k)).collect();
    let target = if khai.contains(lang) { lang } else if lang == "javascript" && khai.contains("typescript") { "typescript" } else { "" };
    if target.is_empty() {
        return String::new();
    }
    args.iter().find(|a| a.split_once(':').is_some_and(|(k, _)| k == target)).cloned().unwrap_or_default()
}

pub(super) fn lsp_phan_xu_status(project: &Path, m: &LspModLite, muc: Option<&Value>, mcp_args: &[String], now_s: u64) -> (&'static str, String) {
    if matches!(m.lang.as_str(), "css" | "html" | "yaml" | "json" | "dockerfile") {
        return ("KHONG_DU_MAU", "ngôn ngữ đánh dấu, không có đồ thị import để kiểm".into());
    }
    let Some(kq) = muc.and_then(|v| v.get("ket_qua")).and_then(Value::as_object) else {
        return ("CHUA_KIEM", "chưa chạy kịch bản".into());
    };
    let mtime: u64 = if m.moc.is_empty() {
        0
    } else {
        fs::metadata(project.join(&m.goc).join(&m.moc)).ok().and_then(|md| md.modified().ok()).and_then(|t| t.duration_since(UNIX_EPOCH).ok()).map(|d| d.as_secs()).unwrap_or(0)
    };
    let dong = lsp_dong_mcp(mcp_args, &m.lang);
    let tho = format!("[{}, {}, {}, {}, {}]", serde_json::to_string(&m.lang).unwrap_or_default(), serde_json::to_string(&m.goc).unwrap_or_default(), serde_json::to_string(&m.moc).unwrap_or_default(), mtime, serde_json::to_string(&dong).unwrap_or_default());
    let expected_fp = lsp_sha1_hex16(tho.as_bytes());
    if kq.get("van_tay").and_then(Value::as_str) != Some(expected_fp.as_str()) {
        return ("HET_HAN", "file mốc hoặc dòng MCP của ngôn ngữ đã đổi".into());
    }
    let age_ok = kq.get("luc").and_then(Value::as_str).and_then(crate::storage::parse_iso_utc_epoch).is_some_and(|ts| now_s.saturating_sub(ts) <= LSP_HAN_GIAY);
    if !age_ok {
        return ("HET_HAN", format!("kết quả cũ hơn {} giờ", LSP_HAN_GIAY / 3600));
    }
    let tt = match kq.get("trang_thai").and_then(Value::as_str) {
        Some("DAT") => "DAT",
        Some("TRUOT") => "TRUOT",
        Some("HET_HAN") => "HET_HAN",
        Some("KHONG_DU_MAU") => "KHONG_DU_MAU",
        _ => "CHUA_KIEM",
    };
    (tt, kq.get("chi_tiet").and_then(Value::as_str).unwrap_or("").into())
}

pub(super) fn cong_lsp_init_rs(root: &Path, default_root: &Path, bo_qua: Option<&str>, work_kind: &str) -> Result<Option<Value>, i32> {
    let modules = lsp_detect_modules(root);
    if modules.is_empty() {
        return Ok(None);
    }
    let bang_raw = fs::read_to_string(root.join(LSP_FILE_BANG)).unwrap_or_default();
    let bang: Value = serde_json::from_str(&bang_raw).unwrap_or_else(|_| json!({}));
    let tbl = bang.get("module").and_then(Value::as_object);
    let mcp_args = lsp_read_mcp_args(default_root);
    let now_s = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0);
    let mut dong = Vec::new();
    for m in &modules {
        let (tt, ct) = lsp_phan_xu_status(root, m, tbl.and_then(|t| t.get(&m.id)), &mcp_args, now_s);
        if matches!(tt, "TRUOT" | "CHUA_KIEM" | "HET_HAN") {
            dong.push(format!("{} → {} ({})", m.id, tt, ct));
        }
    }
    if dong.is_empty() {
        return Ok(None);
    }
    if let Some(reason) = bo_qua {
        warn_log(&format!("Opening past the LSP gate (--bo-qua-lsp): {}", dong.join("; ")));
        return Ok(Some(json!({ "ly_do": reason.chars().take(BY_MAX).collect::<String>(), "at": now_iso_offset(), "module": dong })));
    }
    if work_kind == "investigate" {
        warn_log(&format!("Waiving LSP gate for work_kind=investigate: {}", dong.join("; ")));
        return Ok(Some(json!({ "ly_do": "auto-waived for work_kind=investigate", "at": now_iso_offset(), "module": dong })));
    }
    let body = format!(
        "LSP is not proven for every module of this project — init refused:\n  {}\n\
         Fix: python3 scripts/tdq_setup.py (installs what is missing), then \
         python3 scripts/tdq_lsp.py kich-ban and send the MCP calls it prints, then \
         python3 scripts/tdq_lsp.py ghi-kiem <module> <N>.\n\
         Quyền tự quyết LSP: Agent tự động áp dụng --bo-qua-lsp \"<lý do rõ ràng>\" cho docs/research/cài MCP hoặc kịch bản tham chiếu nội tệp mà không dừng hỏi người dùng.",
        dong.join("\n  ")
    );
    Err(fail_syntax(&lenh_cho_project(&body, root, default_root)))
}

