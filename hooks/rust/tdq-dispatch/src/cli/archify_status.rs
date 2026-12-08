//! Rust CLI implementation for `tdq archify verify|status` (`tdq_archify.py` + `archify_artifacts.py`).

use crate::cli::{cli_log, DELEGATE_EXIT};
use crate::lock::atomic_write_file;
use ignore::WalkBuilder;
use regex::Regex;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet, VecDeque};
use std::env;
use std::fs;
use std::path::{Component, Path, PathBuf};
use std::process::Command;
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

const BINDING_START: &str = "<!-- tdq-archify-binding:start -->";
const BINDING_END: &str = "<!-- tdq-archify-binding:end -->";
const EXCLUDED_DIRS: &[&str] = &[
    ".git",
    "node_modules",
    ".venv",
    "__pycache__",
    "graphify-out",
    "logs",
    ".tdq-worktrees",
    ".tdq-runtime",
    ".claude",
    "target",
    ".pytest_cache",
    ".ruff_cache",
];
const VALID_EVIDENCE_KINDS: &[&str] = &["planned", "working-tree", "committed", "partial"];
const MAX_STDOUT_REASONS: usize = 20;

fn is_excluded_dir_name(name: &str) -> bool {
    EXCLUDED_DIRS.contains(&name) || name.starts_with(".venv")
}

#[derive(Debug)]
enum ArchifyArgs {
    Status {
        project: Option<String>,
        manifest: Option<String>,
        full: bool,
    },
    Verify {
        document: String,
        manifest: String,
        project: Option<String>,
        full: bool,
    },
}

fn hex64_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[0-9a-fA-F]{64}$").expect("valid hex64 regex"))
}

fn hex40_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| Regex::new(r"^[0-9a-fA-F]{40}$").expect("valid hex40 regex"))
}

fn binding_digest_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    RE.get_or_init(|| {
        Regex::new(r"(?:manifest_digest|digest):\s*([a-fA-F0-9]{64})")
            .expect("valid binding digest regex")
    })
}

fn strip_unc(path: &Path) -> PathBuf {
    let raw = path.to_string_lossy();
    if let Some(stripped) = raw.strip_prefix(r"\\?\") {
        PathBuf::from(stripped)
    } else {
        path.to_path_buf()
    }
}

fn lexical_abs(path: &Path) -> PathBuf {
    let joined = if path.is_absolute() {
        path.to_path_buf()
    } else {
        env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join(path)
    };
    let mut out = PathBuf::new();
    for comp in joined.components() {
        match comp {
            Component::CurDir => {}
            Component::ParentDir => {
                out.pop();
            }
            other => out.push(other),
        }
    }
    strip_unc(&out)
}

fn resolve_clean(path: &Path) -> PathBuf {
    if let Ok(canon) = fs::canonicalize(path) {
        return strip_unc(&canon);
    }
    lexical_abs(path)
}

fn resolve_under(base: &Path, raw: &str) -> PathBuf {
    let p = Path::new(raw);
    if p.is_absolute() {
        resolve_clean(p)
    } else {
        resolve_clean(&base.join(p))
    }
}

fn norm_cmp_path(path: &Path) -> String {
    let s = strip_unc(path).to_string_lossy().replace('\\', "/");
    let trimmed = s.trim_end_matches('/');
    if cfg!(windows) {
        trimmed.to_ascii_lowercase()
    } else {
        trimmed.to_string()
    }
}

fn is_within_precomputed(path_canon: &Path, root_cmp: &str) -> bool {
    let child = norm_cmp_path(path_canon);
    child == root_cmp || child.starts_with(&format!("{}/", root_cmp))
}

fn is_within(path: &Path, parent: &Path) -> bool {
    is_within_precomputed(&resolve_clean(path), &norm_cmp_path(&resolve_clean(parent)))
}

fn rel_posix(path: &Path, base: &Path) -> Option<String> {
    let c = resolve_clean(path);
    let b = resolve_clean(base);
    if let Ok(rel) = c.strip_prefix(&b) {
        return Some(rel.to_string_lossy().replace('\\', "/"));
    }
    if cfg!(windows) {
        let cs = norm_cmp_path(&c);
        let bs = norm_cmp_path(&b);
        if let Some(rest) = cs.strip_prefix(&format!("{}/", bs)) {
            let raw_c = c.to_string_lossy().replace('\\', "/");
            let offset = raw_c.len().saturating_sub(rest.len());
            return Some(raw_c[offset..].to_string());
        }
        if cs == bs {
            return Some(String::new());
        }
    }
    None
}

fn sha256_hex(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn sha256_normalized_hex(bytes: &[u8]) -> String {
    if !bytes.contains(&b'\r') || bytes.contains(&0) {
        return sha256_hex(bytes);
    }
    match std::str::from_utf8(bytes) {
        Ok(text) => sha256_hex(text.replace("\r\n", "\n").replace('\r', "\n").as_bytes()),
        Err(_) => sha256_hex(bytes),
    }
}

fn hash_file(path: &Path) -> Result<String, String> {
    let bytes = fs::read(path).map_err(|e| format!("{}: {}", path.display(), e))?;
    Ok(sha256_normalized_hex(&bytes))
}

fn document_digest(path: &Path) -> Result<String, String> {
    let raw = fs::read_to_string(path).map_err(|e| format!("Error reading {}: {}", path.display(), e))?;
    // Match Python Path.read_text(encoding="utf-8") universal newline normalization.
    let content = raw.replace("\r\n", "\n").replace('\r', "\n");
    let start_count = content.matches(BINDING_START).count();
    let end_count = content.matches(BINDING_END).count();
    if start_count > 1 || end_count > 1 {
        return Err(format!(
            "Multiple binding markers found in {}: start={}, end={}",
            path.display(),
            start_count,
            end_count
        ));
    }
    if start_count != end_count {
        return Err(format!(
            "Unmatched binding markers in {}: start={}, end={}",
            path.display(),
            start_count,
            end_count
        ));
    }
    let stripped = if start_count == 1 {
        let s_idx = content.find(BINDING_START).unwrap_or(0);
        let e_idx = content.find(BINDING_END).unwrap_or(0);
        if e_idx < s_idx {
            return Err(format!("End marker appears before start marker in {}", path.display()));
        }
        let end_pos = e_idx + BINDING_END.len();
        format!("{}{}", &content[..s_idx], &content[end_pos..])
    } else {
        content
    };
    Ok(sha256_hex(stripped.as_bytes()))
}

fn is_excluded_rel(rel_posix_str: &str) -> bool {
    const EX_SUFFIXES: &[&str] = &[
        ".pem",
        ".key",
        ".candidate.json",
        ".receipt.json",
        "-candidate.json",
        "-receipt.json",
    ];
    const EX_PATTERNS: &[&str] = &[".env", "id_rsa", "id_ed25519"];
    if rel_posix_str == "docs/architecture"
        || rel_posix_str.starts_with("docs/architecture/")
        || rel_posix_str == "docs/tdq"
        || rel_posix_str.starts_with("docs/tdq/")
        || rel_posix_str == "docs/workinglog"
        || rel_posix_str.starts_with("docs/workinglog/")
    {
        return true;
    }
    let parts: Vec<&str> = rel_posix_str.split('/').collect();
    if parts.iter().any(|p| is_excluded_dir_name(p)) {
        return true;
    }
    let fname = parts.last().copied().unwrap_or("");
    let low = fname.to_ascii_lowercase();
    matches!(fname, "candidate.json" | "receipt.json")
        || low.starts_with(".env")
        || low.contains("credential")
        || EX_PATTERNS.iter().any(|pat| fname.contains(pat))
        || EX_SUFFIXES.iter().any(|suf| low.ends_with(suf))
}

const RACY_CLEAN_NS: u128 = 2_000_000_000;

struct HashCache {
    path: PathBuf,
    entries: HashMap<String, (u64, u128, String)>,
    dirty: bool,
    now_ns: u128,
}

fn archify_cache_path(canon_root: &Path) -> PathBuf {
    let key = sha256_hex(norm_cmp_path(canon_root).as_bytes());
    env::temp_dir()
        .join("tdq-rust-cache")
        .join(format!("archify-v2-{}.json", &key[..16]))
}

fn load_hash_cache(canon_root: &Path) -> HashCache {
    let path = archify_cache_path(canon_root);
    let now_ns = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    let mut entries = HashMap::new();
    if let Ok(raw) = fs::read_to_string(&path) {
        if let Ok(Value::Object(map)) = serde_json::from_str::<Value>(&raw) {
            for (k, v) in map {
                let Some(arr) = v.as_array() else { continue };
                if arr.len() != 3 { continue; }
                let (Some(sz), Some(mt_s), Some(dig)) = (arr[0].as_u64(), arr[1].as_str(), arr[2].as_str()) else { continue };
                if let Ok(mt) = mt_s.parse::<u128>() {
                    entries.insert(k, (sz, mt, dig.to_string()));
                }
            }
        }
    }
    HashCache { path, entries, dirty: false, now_ns }
}

fn save_hash_cache(cache: &HashCache) {
    if !cache.dirty {
        return;
    }
    let Some(parent) = cache.path.parent() else { return };
    if fs::create_dir_all(parent).is_err() {
        return;
    }
    let mut map = Map::with_capacity(cache.entries.len());
    for (k, (sz, mt, dig)) in &cache.entries {
        map.insert(k.clone(), json!([sz, mt.to_string(), dig]));
    }
    if let Ok(raw) = serde_json::to_string(&Value::Object(map)) {
        let _ = atomic_write_file(&cache.path, raw.as_bytes());
    }
}

fn hash_file_cached(path: &Path, rel: &str, meta_opt: Option<&fs::Metadata>, cache: &mut HashCache) -> Result<String, String> {
    let stat = match meta_opt {
        Some(m) => Some((m.len(), m.modified().ok())),
        None => fs::metadata(path).ok().map(|m| (m.len(), m.modified().ok())),
    };
    if let Some((sz, Some(mod_t))) = stat {
        let mt = mod_t.duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
        if let Some((csz, cmt, cdig)) = cache.entries.get(rel) {
            if *csz == sz && *cmt == mt && cache.now_ns.saturating_sub(mt) >= RACY_CLEAN_NS {
                return Ok(cdig.clone());
            }
        }
        let digest = hash_file(path)?;
        if cache.now_ns.saturating_sub(mt) >= RACY_CLEAN_NS {
            cache.entries.insert(rel.to_string(), (sz, mt, digest.clone()));
            cache.dirty = true;
        }
        return Ok(digest);
    }
    hash_file(path)
}

fn fast_rel_posix(path: &Path, canon_root: &Path, root_cmp: &str) -> Option<String> {
    if let Ok(rel) = path.strip_prefix(canon_root) {
        return Some(rel.to_string_lossy().replace('\\', "/"));
    }
    if cfg!(windows) {
        let s = strip_unc(path).to_string_lossy().replace('\\', "/");
        let sl = s.to_ascii_lowercase();
        if let Some(rest) = sl.strip_prefix(&format!("{}/", root_cmp)) {
            let offset = s.len().saturating_sub(rest.len());
            return Some(s[offset..].to_string());
        }
    }
    rel_posix(path, canon_root)
}

fn should_walk_dir_entry(entry: &ignore::DirEntry, canon_root: &Path, root_cmp: &str) -> bool {
    if entry.depth() == 0 {
        return true;
    }
    if entry.path_is_symlink() || entry.file_type().is_some_and(|ft| ft.is_symlink()) {
        return false;
    }
    if let Some(name) = entry.file_name().to_str() {
        if is_excluded_dir_name(name) {
            return false;
        }
    }
    if entry.file_type().is_some_and(|ft| ft.is_dir()) {
        if let Some(rel) = fast_rel_posix(entry.path(), canon_root, root_cmp) {
            if matches!(rel.as_str(), "docs/architecture" | "docs/tdq" | "docs/workinglog") {
                return false;
            }
        }
    }
    true
}

fn walk_dir_fingerprints(
    scan_root: &Path,
    canon_root: &Path,
    root_cmp: &str,
    cache: &mut HashCache,
    out: &mut BTreeMap<String, String>,
) -> Result<(), String> {
    let canon_scan = resolve_clean(scan_root);
    if !is_within(&canon_scan, canon_root) {
        return Ok(());
    }
    let root_clone = canon_root.to_path_buf();
    let cmp_clone = root_cmp.to_string();
    let mut wb = WalkBuilder::new(&canon_scan);
    wb.hidden(false)
        .git_ignore(false)
        .git_global(false)
        .git_exclude(false)
        .follow_links(false)
        .filter_entry(move |e| should_walk_dir_entry(e, &root_clone, &cmp_clone));
    for dent in wb.build().flatten() {
        if dent.path_is_symlink() || !dent.file_type().is_some_and(|ft| ft.is_file()) {
            continue;
        }
        let p = dent.path();
        let Some(rel) = fast_rel_posix(p, canon_root, root_cmp) else {
            continue;
        };
        if is_excluded_rel(&rel) {
            continue;
        }
        let meta = dent.metadata().ok();
        let digest = hash_file_cached(p, &rel, meta.as_ref(), cache)
            .map_err(|e| format!("Unreadable source file {}: {}", p.display(), e))?;
        out.insert(rel, digest);
    }
    Ok(())
}

fn resolve_clean_or_ancestor(path: &Path) -> PathBuf {
    if let Ok(canon) = fs::canonicalize(path) {
        return strip_unc(&canon);
    }
    let mut rem = Vec::new();
    let mut cur = path;
    while let Some(name) = cur.file_name() {
        if let Ok(canon) = fs::canonicalize(cur) {
            let mut out = strip_unc(&canon);
            for seg in rem.iter().rev() {
                out.push(seg);
            }
            return out;
        }
        rem.push(name.to_os_string());
        match cur.parent() {
            Some(p) => cur = p,
            None => break,
        }
    }
    lexical_abs(path)
}

fn resolve_parent_cached(parent: &Path, dir_cache: &mut HashMap<PathBuf, PathBuf>) -> PathBuf {
    if let Some(cached) = dir_cache.get(parent) {
        return cached.clone();
    }
    let resolved = resolve_clean_or_ancestor(parent);
    dir_cache.insert(parent.to_path_buf(), resolved.clone());
    resolved
}

fn confine_leaf_and_parent(
    joined: &Path,
    base_dir: &Path,
    base_cmp: &str,
    root_cmp: &str,
    dir_cache: &mut HashMap<PathBuf, PathBuf>,
    escape_msg: &str,
) -> Result<Option<(PathBuf, fs::Metadata)>, String> {
    let parent = joined.parent().unwrap_or(base_dir);
    let canon_parent = resolve_parent_cached(parent, dir_cache);
    if !is_within_precomputed(&canon_parent, base_cmp) || !is_within_precomputed(&canon_parent, root_cmp) {
        return Err(escape_msg.to_string());
    }
    let safe_path = match joined.file_name() {
        Some(fname) if joined != base_dir => canon_parent.join(fname),
        _ => resolve_clean_or_ancestor(joined),
    };
    if !is_within_precomputed(&safe_path, base_cmp) || !is_within_precomputed(&safe_path, root_cmp) {
        return Err(escape_msg.to_string());
    }
    let Ok(meta) = safe_path.symlink_metadata() else {
        return Ok(None);
    };
    if meta.file_type().is_symlink() {
        let r = resolve_clean(&safe_path);
        if !is_within_precomputed(&r, base_cmp) || !is_within_precomputed(&r, root_cmp) {
            return Err(escape_msg.to_string());
        }
        let Ok(rm) = fs::metadata(&r) else { return Ok(None) };
        return Ok(Some((r, rm)));
    }
    Ok(Some((safe_path, meta)))
}

fn add_explicit_source(
    raw: &str,
    canon_root: &Path,
    root_cmp: &str,
    cache: &mut HashCache,
    dir_cache: &mut HashMap<PathBuf, PathBuf>,
    out: &mut BTreeMap<String, String>,
) -> Result<(), String> {
    if !raw.starts_with('/') && !raw.contains('\\') && !raw.contains("..") && out.contains_key(raw) {
        return Ok(());
    }
    let pb = Path::new(raw);
    let candidate = if pb.is_absolute() { resolve_clean(pb) } else { lexical_abs(&canon_root.join(pb)) };
    let esc_err = format!("Invalid source_paths in manifest: Path escapes project root: {}", raw);
    if !is_within_precomputed(&candidate, root_cmp) {
        return Err(esc_err);
    }
    let (resolved, file_meta) = if candidate == canon_root {
        let Ok(rm) = fs::metadata(&candidate) else { return Ok(()) };
        (candidate, rm)
    } else {
        let Some(pair) = confine_leaf_and_parent(&candidate, canon_root, root_cmp, root_cmp, dir_cache, &esc_err)? else {
            return Ok(());
        };
        pair
    };
    if file_meta.is_file() {
        let Some(rel) = fast_rel_posix(&resolved, canon_root, root_cmp) else {
            return Err(format!("Invalid source_paths in manifest: {}", raw));
        };
        let digest = hash_file_cached(&resolved, &rel, Some(&file_meta), cache)
            .map_err(|e| format!("Unreadable source file {}: {}", resolved.display(), e))?;
        out.insert(rel, digest);
    } else if file_meta.is_dir() {
        walk_dir_fingerprints(&resolved, canon_root, root_cmp, cache, out)?;
    }
    Ok(())
}

fn source_fingerprint_with_cache(
    canon_root: &Path,
    root_cmp: &str,
    explicit_paths: Option<&[String]>,
    cache: &mut HashCache,
) -> Result<BTreeMap<String, String>, String> {
    let mut map = BTreeMap::new();
    match explicit_paths {
        None => walk_dir_fingerprints(canon_root, canon_root, root_cmp, cache, &mut map)?,
        Some(paths) => {
            let mut dir_cache = HashMap::new();
            for p in paths {
                add_explicit_source(p, canon_root, root_cmp, cache, &mut dir_cache, &mut map)?;
            }
        }
    }
    Ok(map)
}

#[cfg(test)]
fn source_fingerprint(
    project_root: &Path,
    explicit_paths: Option<&[String]>,
) -> Result<BTreeMap<String, String>, String> {
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let mut cache = load_hash_cache(&canon_root);
    let map = source_fingerprint_with_cache(&canon_root, &root_cmp, explicit_paths, &mut cache)?;
    save_hash_cache(&cache);
    Ok(map)
}

fn check_committed_revision(project_root: &Path, data: &Map<String, Value>) -> (Vec<String>, Vec<String>) {
    let Some(rev) = data.get("revision").and_then(Value::as_str) else {
        return (vec!["Committed evidence requires a valid 40-hex revision".to_string()], vec![]);
    };
    if !hex40_re().is_match(rev) {
        return (vec!["Committed evidence requires a valid 40-hex revision".to_string()], vec![]);
    }
    match Command::new("git").args(["rev-parse", "HEAD"]).current_dir(project_root).output() {
        Ok(out) if out.status.success() => {
            let head = String::from_utf8_lossy(&out.stdout).trim().to_string();
            if !head.eq_ignore_ascii_case(rev) {
                return (
                    vec![],
                    vec![format!("Git revision mismatch: manifest committed {} != HEAD {}", rev, head)],
                );
            }
            (vec![], vec![])
        }
        Ok(out) => {
            let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
            (
                vec![],
                vec![format!("Git revision check failed (exit {}): {}", out.status.code().unwrap_or(1), err)],
            )
        }
        Err(e) => (vec![], vec![format!("Git execution error: {}", e)]),
    }
}

fn extract_part_path_digest<'a>(data: &'a Map<String, Value>, name: &str) -> (Option<&'a Value>, Option<&'a Value>) {
    let mut path_val = data.get(&format!("{}_path", name)).filter(|v| !v.is_null());
    let mut digest_val = data.get(&format!("{}_digest", name)).filter(|v| !v.is_null());
    if (path_val.is_none() || digest_val.is_none()) && data.get(name).is_some_and(Value::is_object) {
        if let Some(sub) = data.get(name).and_then(Value::as_object) {
            if path_val.is_none() {
                path_val = sub.get("path");
            }
            if digest_val.is_none() {
                digest_val = sub.get("digest");
            }
        }
    }
    (path_val, digest_val)
}

fn capitalize(s: &str) -> String {
    let mut chars = s.chars();
    match chars.next() {
        None => String::new(),
        Some(first) => first.to_uppercase().collect::<String>() + chars.as_str(),
    }
}

fn check_artifact_part(
    project_root: &Path,
    name: &str,
    path_val: Option<&Value>,
    digest_val: Option<&Value>,
    is_doc: bool,
) -> (Vec<String>, Vec<String>) {
    let (Some(p_str), Some(d_str)) = (path_val.and_then(Value::as_str), digest_val.and_then(Value::as_str)) else {
        return (vec![format!("{} path and digest must be strings in manifest", name)], vec![]);
    };
    if p_str.trim().is_empty() || d_str.trim().is_empty() {
        return (vec![format!("{} path and digest cannot be empty", name)], vec![]);
    }
    if !hex64_re().is_match(d_str) {
        return (vec![format!("{} digest must be 64-hex SHA-256", name)], vec![]);
    }
    let abs_path = resolve_under(project_root, p_str);
    if !is_within(&abs_path, project_root) {
        return (vec![format!("{} path {} escapes project root", name, p_str)], vec![]);
    }
    if !abs_path.is_file() {
        return (vec![], vec![format!("{} file missing: {}", name, p_str)]);
    }
    if is_doc {
        return match document_digest(&abs_path) {
            Ok(curr) if curr.eq_ignore_ascii_case(d_str) => (vec![], vec![]),
            Ok(curr) => (vec![], vec![format!("Document digest mismatch: manifest {} != current {}", d_str, curr)]),
            Err(e) => (vec![format!("Document binding markers corrupted: {}", e)], vec![]),
        };
    }
    match hash_file(&abs_path) {
        Ok(curr) if curr.eq_ignore_ascii_case(d_str) => (vec![], vec![]),
        Ok(curr) => (vec![], vec![format!("{} digest mismatch: manifest {} != current {}", capitalize(name), d_str, curr)]),
        Err(e) => (vec![format!("Error reading {} file {}: {}", name, abs_path.display(), e)], vec![]),
    }
}

fn validate_child_rel_path(rel_child: &str) -> Option<String> {
    if rel_child.is_empty() || rel_child != rel_child.trim() || rel_child.contains('\0') {
        return Some(format!("Child file {:?} has empty or invalid path (escapes allowed bundle)", rel_child));
    }
    if rel_child.contains('\\') {
        return Some(format!("Child file {} must use POSIX '/' separators (escapes bundle)", rel_child));
    }
    let bytes = rel_child.as_bytes();
    if rel_child.starts_with('/') || (bytes.len() >= 2 && bytes[1] == b':') {
        return Some(format!("Child file {} is an absolute path and escapes artifact directory", rel_child));
    }
    if rel_child.split('/').any(|seg| matches!(seg, "" | "." | "..")) {
        return Some(format!("Child file {} has non-canonical segment or escapes artifact directory", rel_child));
    }
    None
}

struct BundleCheckCtx<'a> {
    base_dir: &'a Path,
    base_cmp: &'a str,
    canon_root: &'a Path,
    root_cmp: &'a str,
}

fn check_single_child_file(
    ctx: &BundleCheckCtx<'_>,
    rel_child: &str,
    exp_val: &Value,
    cache: &mut HashCache,
    dir_cache: &mut HashMap<PathBuf, PathBuf>,
) -> (Option<String>, Option<String>) {
    let Some(exp_hash) = exp_val.as_str() else {
        return (Some("Child file path and hash must be strings".to_string()), None);
    };
    if let Some(err) = validate_child_rel_path(rel_child) {
        return (Some(err), None);
    }
    if !hex64_re().is_match(exp_hash) {
        return (Some(format!("Child file {} digest must be 64-hex SHA-256", rel_child)), None);
    }
    let joined = lexical_abs(&ctx.base_dir.join(rel_child));
    let esc_msg = format!("Child file {} escapes artifact directory", rel_child);
    let (child_abs, file_meta) = match confine_leaf_and_parent(&joined, ctx.base_dir, ctx.base_cmp, ctx.root_cmp, dir_cache, &esc_msg) {
        Err(e) => return (Some(e), None),
        Ok(Some((p, m))) if m.is_file() => (p, m),
        Ok(_) => return (None, Some(format!("Child file missing: {}", rel_child))),
    };
    let res = match fast_rel_posix(&child_abs, ctx.canon_root, ctx.root_cmp) {
        Some(rel) => hash_file_cached(&child_abs, &rel, Some(&file_meta), cache),
        None => hash_file(&child_abs),
    };
    match res {
        Ok(curr) if curr.eq_ignore_ascii_case(exp_hash) => (None, None),
        Ok(curr) => (None, Some(format!("Child file digest mismatch for {}: manifest {} != current {}", rel_child, exp_hash, curr))),
        Err(e) => (None, Some(format!("Error reading child file {}: {}", rel_child, e))),
    }
}

fn check_child_files(
    canon_root: &Path,
    root_cmp: &str,
    art_path_val: Option<&Value>,
    data: &Map<String, Value>,
    cache: &mut HashCache,
) -> (Vec<String>, Vec<String>) {
    let Some(cf_val) = data.get("child_files") else {
        return (vec![], vec![]);
    };
    if cf_val.is_null() {
        return (vec![], vec![]);
    }
    let Some(cf_map) = cf_val.as_object() else {
        return (vec!["child_files must be a dictionary in manifest".to_string()], vec![]);
    };
    let Some(art_str) = art_path_val.and_then(Value::as_str).filter(|s| !s.trim().is_empty()) else {
        return (vec![], vec![]);
    };
    let art_abs = resolve_under(canon_root, art_str);
    let art_parent = resolve_clean(art_abs.parent().unwrap_or(canon_root));
    let art_parent_cmp = norm_cmp_path(&art_parent);
    let ctx = BundleCheckCtx { base_dir: &art_parent, base_cmp: &art_parent_cmp, canon_root, root_cmp };
    let (mut inv, mut stale, mut dir_cache) = (Vec::new(), Vec::new(), HashMap::new());
    for (rel_child, exp_val) in cf_map {
        let (i_err, s_err) = check_single_child_file(&ctx, rel_child, exp_val, cache, &mut dir_cache);
        if let Some(e) = i_err {
            inv.push(e);
        }
        if let Some(e) = s_err {
            stale.push(e);
        }
    }
    (inv, stale)
}

fn check_source_files(
    canon_root: &Path,
    root_cmp: &str,
    data: &Map<String, Value>,
    cache: &mut HashCache,
) -> (Vec<String>, Vec<String>) {
    let Some(sf_map) = data.get("source_files").and_then(Value::as_object) else {
        return (vec!["Missing or invalid source_files map in manifest".to_string()], vec![]);
    };
    let explicit_paths: Option<Vec<String>> = match data.get("source_paths") {
        None | Some(Value::Null) => None,
        Some(Value::Array(arr)) => {
            let mut out = Vec::with_capacity(arr.len());
            for item in arr {
                let Some(s) = item.as_str() else {
                    return (vec!["All items in source_paths must be strings".to_string()], vec![]);
                };
                out.push(s.to_string());
            }
            Some(out)
        }
        Some(_) => return (vec!["source_paths must be a list/tuple if present in manifest".to_string()], vec![]),
    };
    let current = match source_fingerprint_with_cache(canon_root, root_cmp, explicit_paths.as_deref(), cache) {
        Ok(m) => m,
        Err(e) => return (vec![e], vec![]),
    };
    let mut stale = Vec::new();
    for (rel_p, exp_val) in sf_map {
        let exp = exp_val.as_str().unwrap_or("");
        match current.get(rel_p) {
            None => stale.push(format!("Source file deleted: {}", rel_p)),
            Some(curr) if !curr.eq_ignore_ascii_case(exp) => stale.push(format!("Source file modified: {}", rel_p)),
            _ => {}
        }
    }
    for rel_p in current.keys() {
        if !sf_map.contains_key(rel_p) {
            stale.push(format!("Source file added: {}", rel_p));
        }
    }
    (vec![], stale)
}

fn collect_manifest_issues_with_cache(
    project_root: &Path,
    canon_root: &Path,
    root_cmp: &str,
    data: &Map<String, Value>,
    cache: &mut HashCache,
) -> (Vec<String>, Vec<String>) {
    let mut inv = Vec::new();
    let mut stale = Vec::new();
    if data.get("schema_version").and_then(Value::as_i64) != Some(1) {
        inv.push(format!("Unsupported schema_version: {}", data.get("schema_version").unwrap_or(&Value::Null)));
    }
    let ev_kind = match data.get("evidence_kind") {
        None => Some("planned"),
        Some(Value::String(s)) => Some(s.as_str()),
        Some(_) => None,
    };
    if !ev_kind.is_some_and(|k| VALID_EVIDENCE_KINDS.contains(&k)) {
        inv.push(format!("Invalid evidence_kind: {}", data.get("evidence_kind").unwrap_or(&Value::Null)));
    }
    if ev_kind == Some("committed") {
        let (ir, sr) = check_committed_revision(project_root, data);
        inv.extend(ir);
        stale.extend(sr);
    }
    for (name, is_doc) in [("document", true), ("candidate", false), ("artifact", false)] {
        let (pv, dv) = extract_part_path_digest(data, name);
        let (ip, sp) = check_artifact_part(project_root, name, pv, dv, is_doc);
        inv.extend(ip);
        stale.extend(sp);
    }
    let (art_p, _) = extract_part_path_digest(data, "artifact");
    let (ic, sc) = check_child_files(canon_root, root_cmp, art_p, data, cache);
    inv.extend(ic);
    stale.extend(sc);
    let (isrc, ssrc) = check_source_files(canon_root, root_cmp, data, cache);
    inv.extend(isrc);
    stale.extend(ssrc);
    (inv, stale)
}

fn manifest_status_from_issues(inv: Vec<String>, stale: Vec<String>) -> (&'static str, Vec<String>) {
    let status = if !inv.is_empty() { "invalid" } else if !stale.is_empty() { "stale" } else { "current" };
    let reasons = if !inv.is_empty() {
        inv.into_iter().chain(stale).collect()
    } else {
        stale
    };
    cli_log("archify", &format!("checked manifest status={} reasons={}", status, reasons.len()));
    (status, reasons)
}

fn check_manifest(project_root: &Path, manifest_path: &Path) -> Value {
    if !project_root.is_dir() {
        return json!({ "status": "invalid", "reasons": [format!("Project directory not found: {}", project_root.display())] });
    }
    if !manifest_path.is_file() {
        return json!({ "status": "invalid", "reasons": [format!("Manifest file not found: {}", manifest_path.display())] });
    }
    let raw = match fs::read_to_string(manifest_path) {
        Ok(s) => s,
        Err(e) => return json!({ "status": "invalid", "reasons": [format!("Manifest JSON parsing failed: {}", e)] }),
    };
    let val: Value = match serde_json::from_str(&raw) {
        Ok(v) => v,
        Err(e) => return json!({ "status": "invalid", "reasons": [format!("Manifest JSON parsing failed: {}", e)] }),
    };
    let Some(data) = val.as_object() else {
        return json!({ "status": "invalid", "reasons": ["Manifest root must be a JSON object"] });
    };
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let mut cache = load_hash_cache(&canon_root);
    let (inv, stale) = collect_manifest_issues_with_cache(project_root, &canon_root, &root_cmp, data, &mut cache);
    save_hash_cache(&cache);
    let (status, reasons) = manifest_status_from_issues(inv, stale);
    json!({ "status": status, "reasons": reasons })
}

fn parse_binding_digest(content: &str) -> Result<String, (bool, String)> {
    if !content.contains(BINDING_START) {
        return Err((true, "Document has no binding block".to_string()));
    }
    let s_idx = content.find(BINDING_START).unwrap_or(0);
    let Some(e_idx) = content.find(BINDING_END) else {
        return Err((false, "Unmatched binding marker in document".to_string()));
    };
    if e_idx < s_idx {
        return Err((false, "Unmatched binding marker in document".to_string()));
    }
    let body = &content[s_idx + BINDING_START.len()..e_idx];
    let Some(caps) = binding_digest_re().captures(body) else {
        return Err((false, "Binding block missing valid 64-hex manifest digest".to_string()));
    };
    Ok(caps[1].to_ascii_lowercase())
}

fn doc_path_matches_manifest(doc_path: &Path, man_path: &Path, expected_str: &str) -> bool {
    if expected_str.trim().is_empty() {
        return false;
    }
    let exp_p = Path::new(expected_str);
    let resolved_doc = resolve_clean(doc_path);
    let mut cur = man_path.parent();
    while let Some(dir) = cur {
        if resolve_clean(&dir.join(exp_p)) == resolved_doc {
            return true;
        }
        cur = dir.parent();
    }
    doc_path.file_name().is_some() && doc_path.file_name() == exp_p.file_name()
}

fn check_binding_against_manifest(
    man_path: &Path,
    doc_path: &Path,
    actual_doc_digest: &str,
) -> Result<Vec<String>, String> {
    let raw = fs::read_to_string(man_path).map_err(|e| format!("Manifest JSON reading error: {}", e))?;
    let val: Value = serde_json::from_str(&raw).map_err(|e| format!("Manifest JSON reading error: {}", e))?;
    let Some(man_data) = val.as_object() else {
        return Err("Manifest JSON root must be an object".to_string());
    };
    let (exp_doc_path_v, exp_doc_dig_v) = extract_part_path_digest(man_data, "document");
    let exp_doc_path = exp_doc_path_v.and_then(Value::as_str);
    let doc_name = doc_path.file_name().and_then(|s| s.to_str()).unwrap_or("");
    if !exp_doc_path.is_some_and(|p| doc_path_matches_manifest(doc_path, man_path, p)) {
        return Ok(vec![format!(
            "Document path mismatch: bound document {} does not match manifest document_path {:?}",
            doc_name, exp_doc_path
        )]);
    }
    let Some(exp_doc) = exp_doc_dig_v.and_then(Value::as_str).filter(|s| hex64_re().is_match(s)) else {
        return Err("Manifest missing valid 64-hex document_digest".to_string());
    };
    if !exp_doc.eq_ignore_ascii_case(actual_doc_digest) {
        return Ok(vec![format!(
            "Document digest mismatch: manifest recorded {} != actual {}",
            exp_doc, actual_doc_digest
        )]);
    }
    Ok(vec![])
}

fn check_binding(doc_path: &Path, man_path: &Path) -> Value {
    if !doc_path.is_file() {
        return json!({ "status": "invalid", "valid": false, "reasons": [format!("Document not found: {}", doc_path.display())] });
    }
    if !man_path.is_file() {
        return json!({ "status": "invalid", "valid": false, "reasons": [format!("Manifest not found: {}", man_path.display())] });
    }
    let actual_man = match hash_file(man_path) {
        Ok(h) => h,
        Err(e) => return json!({ "status": "invalid", "valid": false, "reasons": [e] }),
    };
    let actual_doc = match document_digest(doc_path) {
        Ok(h) => h,
        Err(e) => return json!({ "status": "invalid", "valid": false, "reasons": [format!("Document binding markers corrupted: {}", e)] }),
    };
    let doc_text = fs::read_to_string(doc_path)
        .unwrap_or_default()
        .replace("\r\n", "\n")
        .replace('\r', "\n");
    let bound_digest = match parse_binding_digest(&doc_text) {
        Ok(d) => d,
        Err((is_absent, err)) => {
            let st = if is_absent { "stale" } else { "invalid" };
            return json!({
                "status": st,
                "valid": false,
                "reasons": [err],
                "document_digest": actual_doc,
                "manifest_digest": actual_man,
            });
        }
    };
    let mut reasons = Vec::new();
    if bound_digest != actual_man.to_ascii_lowercase() {
        reasons.push(format!("Manifest digest mismatch: bound {} != actual {}", bound_digest, actual_man));
    }
    match check_binding_against_manifest(man_path, doc_path, &actual_doc) {
        Ok(extra) => reasons.extend(extra),
        Err(json_err) => return json!({ "status": "invalid", "valid": false, "reasons": [json_err] }),
    }
    let status = if reasons.is_empty() { "current" } else { "stale" };
    json!({
        "status": status,
        "valid": reasons.is_empty(),
        "reasons": reasons,
        "document_digest": actual_doc,
        "manifest_digest": actual_man,
    })
}

fn check_bundle_child_tampering_data(
    ctx: &BundleCheckCtx<'_>,
    val: &Value,
    cache: Option<&mut HashCache>,
) -> (Vec<String>, bool) {
    let mut out = Vec::new();
    let mut had_err = false;
    let mut local_cache = cache;
    let mut dir_cache = HashMap::new();
    if let Some(cf) = val.get("child_files").and_then(Value::as_object) {
        for (child_name, exp_v) in cf {
            let Some(exp_hash) = exp_v.as_str() else {
                out.push("Child file path and hash must be strings".to_string());
                had_err = true;
                continue;
            };
            if let Some(err) = validate_child_rel_path(child_name) {
                out.push(err);
                had_err = true;
                continue;
            }
            let joined = lexical_abs(&ctx.base_dir.join(child_name));
            let esc_msg = format!("Child file {} escapes artifact directory", child_name);
            let (child_file, meta) = match confine_leaf_and_parent(&joined, ctx.base_dir, ctx.base_cmp, ctx.root_cmp, &mut dir_cache, &esc_msg) {
                Err(e) => { out.push(e); had_err = true; continue; }
                Ok(Some((p, m))) if m.is_file() => (p, m),
                Ok(_) => { out.push(format!("Child file missing: {}", child_name)); continue; }
            };
            let curr = match (local_cache.as_deref_mut(), fast_rel_posix(&child_file, ctx.canon_root, ctx.root_cmp)) {
                (Some(c), Some(rel)) => hash_file_cached(&child_file, &rel, Some(&meta), c),
                _ => hash_file(&child_file),
            };
            match curr {
                Ok(dig) if !dig.eq_ignore_ascii_case(exp_hash) => out.push(format!("Child file tampered: {}", child_name)),
                Err(e) => { out.push(format!("Error reading child file {}: {}", child_name, e)); had_err = true; }
                _ => {}
            }
        }
    }
    (out, had_err)
}

fn check_bundle_child_tampering(man_path: &Path, project_root: &Path) -> Result<(Vec<String>, bool), String> {
    let raw = fs::read_to_string(man_path).map_err(|e| e.to_string())?;
    let val: Value = serde_json::from_str(&raw).map_err(|e| e.to_string())?;
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let bundle_dir = resolve_clean(man_path.parent().unwrap_or(&canon_root));
    let bundle_cmp = norm_cmp_path(&bundle_dir);
    let ctx = BundleCheckCtx { base_dir: &bundle_dir, base_cmp: &bundle_cmp, canon_root: &canon_root, root_cmp: &root_cmp };
    Ok(check_bundle_child_tampering_data(&ctx, &val, None))
}

struct RegistryNodeInfo {
    depth: Option<i64>,
    has_subflow_steps: bool,
    step_targets: Vec<String>,
    bound_paths: Vec<String>,
}

struct ParsedContract {
    spine: String,
    subsystems: Vec<String>,
    required_globs: Vec<Regex>,
    excluded_globs: Vec<Regex>,
    raw_patterns: Vec<String>,
    excluded_errors: Vec<String>,
}

struct CoverageEval {
    enabled: bool,
    coverage_gaps: Vec<String>,
    spine_errors: Vec<String>,
    reasons: Vec<String>,
}

fn is_safe_relative_path(raw: &str) -> bool {
    let clean = raw.trim();
    if clean.is_empty() || clean.contains('\0') || clean.contains(':') {
        return false;
    }
    let norm = clean.replace('\\', "/");
    !norm.starts_with('/') && norm.split('/').all(|seg| seg != "..")
}

fn compile_coverage_glob(pattern: &str) -> Result<Regex, String> {
    let chars: Vec<char> = pattern.trim().replace('\\', "/").chars().collect();
    let mut out = String::from("^");
    let mut i = 0usize;
    while i < chars.len() {
        if i + 2 < chars.len() && chars[i] == '*' && chars[i + 1] == '*' && chars[i + 2] == '/' {
            out.push_str("(?:.*/)?");
            i += 3;
        } else if i + 1 < chars.len() && chars[i] == '*' && chars[i + 1] == '*' {
            out.push_str(".*");
            i += 2;
        } else if chars[i] == '*' {
            out.push_str("[^/]*");
            i += 1;
        } else if chars[i] == '?' {
            out.push_str("[^/]");
            i += 1;
        } else {
            let mut buf = [0u8; 4];
            out.push_str(&regex::escape(chars[i].encode_utf8(&mut buf)));
            i += 1;
        }
    }
    out.push('$');
    Regex::new(&out).map_err(|e| format!("Invalid coverage glob '{}': {}", pattern, e))
}

fn parse_nonempty_str(val: Option<&Value>, label: &str) -> Result<String, String> {
    let Some(raw) = val.and_then(Value::as_str) else {
        return Err(format!("{} must be a non-empty string", label));
    };
    let clean = raw.trim();
    if clean.is_empty() || clean.contains('\n') || clean.contains('\r') {
        return Err(format!("{} must be a non-empty string", label));
    }
    Ok(clean.to_string())
}

fn parse_nonempty_str_list(val: Option<&Value>, label: &str) -> Result<Vec<String>, String> {
    let Some(arr) = val.and_then(Value::as_array) else {
        return Err(format!("{} must be an array of non-empty strings", label));
    };
    let mut out = Vec::with_capacity(arr.len());
    for (idx, item) in arr.iter().enumerate() {
        out.push(parse_nonempty_str(Some(item), &format!("{}[{}]", label, idx))?);
    }
    Ok(out)
}

struct ParsedExcluded {
    globs: Vec<Regex>,
    raw_patterns: Vec<String>,
    errors: Vec<String>,
}

fn parse_excluded_entries(val: Option<&Value>) -> Result<ParsedExcluded, String> {
    let Some(raw) = val.filter(|v| !v.is_null()) else {
        return Ok(ParsedExcluded { globs: Vec::new(), raw_patterns: Vec::new(), errors: Vec::new() });
    };
    let Some(arr) = raw.as_array() else {
        return Err("coverage_contract.excluded must be an array".to_string());
    };
    let (mut globs, mut raw_patterns, mut errors) = (Vec::new(), Vec::new(), Vec::new());
    for item in arr {
        let Some(obj) = item.as_object() else {
            errors.push("Excluded entry missing valid reason: ''".to_string());
            continue;
        };
        let pat = obj.get("path").and_then(Value::as_str).unwrap_or("").trim().replace('\\', "/");
        let reason = obj.get("reason").and_then(Value::as_str).unwrap_or("").trim();
        if pat.is_empty() || !is_safe_relative_path(&pat) || reason.chars().count() < 8 {
            errors.push(format!("Excluded entry missing valid reason: '{}'", pat));
            continue;
        }
        globs.push(compile_coverage_glob(&pat)?);
        raw_patterns.push(pat);
    }
    Ok(ParsedExcluded { globs, raw_patterns, errors })
}

fn has_symlink_segment(base: &Path, norm_rel: &str) -> bool {
    let mut cur = base.to_path_buf();
    for seg in norm_rel.split('/') {
        if seg.is_empty() || seg == "." {
            continue;
        }
        cur.push(seg);
        if cur.symlink_metadata().is_ok_and(|m| m.file_type().is_symlink()) {
            return true;
        }
    }
    false
}

fn parse_coverage_contract(contract: &Map<String, Value>) -> Result<ParsedContract, String> {
    let spine = parse_nonempty_str(
        contract.get("master_pipeline_flow"),
        "coverage_contract.master_pipeline_flow",
    )?;
    let subsystems = parse_nonempty_str_list(
        contract.get("subsystem_flows"),
        "coverage_contract.subsystem_flows",
    )?;
    if subsystems.is_empty() {
        return Err("coverage_contract.subsystem_flows must be a non-empty array".to_string());
    }
    let mut seen_subs = HashSet::new();
    for fid in &subsystems {
        if fid == &spine || !seen_subs.insert(fid.as_str()) {
            return Err(format!("coverage_contract.subsystem_flows invalid/duplicate entry: '{}'", fid));
        }
    }
    let raw_globs = parse_nonempty_str_list(
        contract.get("required_globs"),
        "coverage_contract.required_globs",
    )?;
    if raw_globs.is_empty() {
        return Err("coverage_contract.required_globs must be a non-empty array".to_string());
    }
    let mut required_globs = Vec::with_capacity(raw_globs.len());
    for (idx, pat) in raw_globs.iter().enumerate() {
        if !is_safe_relative_path(pat) {
            return Err(format!("coverage_contract.required_globs[{}] must be safe relative: {}", idx, pat));
        }
        required_globs.push(compile_coverage_glob(pat)?);
    }
    let excl = parse_excluded_entries(contract.get("excluded"))?;
    let mut raw_patterns = raw_globs;
    raw_patterns.extend(excl.raw_patterns);
    Ok(ParsedContract {
        spine,
        subsystems,
        required_globs,
        excluded_globs: excl.globs,
        raw_patterns,
        excluded_errors: excl.errors,
    })
}

fn resolve_registry_dir(project_root: &Path, reg_cfg: &Map<String, Value>) -> Result<PathBuf, String> {
    let reg_raw = match reg_cfg.get("path") {
        None | Some(Value::Null) => "docs/tdq/models/registry".to_string(),
        Some(Value::String(s)) => s.clone(),
        Some(_) => return Err("master.registry.path must be a string".to_string()),
    };
    if reg_raw.contains('\n') || reg_raw.contains('\r') || !is_safe_relative_path(&reg_raw) {
        return Err(format!("master.registry.path must be a safe relative path: {}", reg_raw));
    }
    let norm_rel = reg_raw.trim().replace('\\', "/");
    let canon_root = resolve_clean(project_root);
    let raw_dir = canon_root.join(&norm_rel);
    if has_symlink_segment(&canon_root, &norm_rel) {
        return Err(format!("Registry path cannot contain a symlink: {}", norm_rel));
    }
    let reg_dir = resolve_clean(&raw_dir);
    if !is_within(&reg_dir, &canon_root) || reg_dir == canon_root {
        return Err(format!("Registry path escapes project root: {}", norm_rel));
    }
    if !reg_dir.is_dir() {
        return Err(format!("Registry directory not found: {}", reg_dir.display()));
    }
    Ok(reg_dir)
}

fn extract_step_targets_and_flag(val: &Value) -> (bool, Vec<String>) {
    let Some(steps) = val.get("sub_flow").and_then(|sf| sf.get("steps")).and_then(Value::as_array) else {
        return (false, Vec::new());
    };
    let targets = steps
        .iter()
        .filter_map(|st| st.get("target_node_id").and_then(Value::as_str))
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(String::from)
        .collect();
    (!steps.is_empty(), targets)
}

fn extract_node_bound_paths(val: &Value) -> Vec<String> {
    let mut paths = Vec::new();
    if let Some(sb) = val
        .get("fingerprint")
        .and_then(|fp| fp.get("span_binding"))
        .and_then(|sb| sb.get("path"))
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        paths.push(sb.replace('\\', "/"));
    }
    if let Some(sources) = val.get("sources").and_then(Value::as_array) {
        for src in sources {
            if let Some(sp) = src.get("path").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
                paths.push(sp.replace('\\', "/"));
            }
        }
    }
    paths
}

fn parse_registry_node_file(path: &Path) -> Result<(String, RegistryNodeInfo), String> {
    let raw = fs::read_to_string(path).map_err(|e| format!("Error reading node {}: {}", path.display(), e))?;
    let val: Value = serde_json::from_str(&raw).map_err(|e| format!("Invalid node JSON {}: {}", path.display(), e))?;
    let nid = parse_nonempty_str(val.get("node_id"), &format!("{}:node_id", path.display()))?;
    let depth = val.get("depth").and_then(Value::as_i64);
    let (has_subflow_steps, step_targets) = extract_step_targets_and_flag(&val);
    let bound_paths = extract_node_bound_paths(&val);
    Ok((nid, RegistryNodeInfo { depth, has_subflow_steps, step_targets, bound_paths }))
}

fn extract_str_array(val: Option<&Value>) -> Vec<String> {
    val.and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(String::from)
                .collect()
        })
        .unwrap_or_default()
}

fn collect_index_node_files(
    reg_dir: &Path,
    reg_cmp: &str,
    files: &mut BTreeSet<PathBuf>,
) -> Result<Vec<String>, String> {
    let index_path = reg_dir.join("index.json");
    if !index_path.is_file() {
        return Ok(Vec::new());
    }
    let raw = fs::read_to_string(&index_path).map_err(|e| format!("Error reading index.json: {}", e))?;
    let idx: Value = serde_json::from_str(&raw).map_err(|e| format!("Invalid index.json: {}", e))?;
    let index_roots = extract_str_array(idx.get("root_flows"));
    let mut dir_cache = HashMap::new();
    if let Some(entries) = idx.get("nodes").and_then(Value::as_array) {
        for ent in entries {
            let Some(rel) = ent.get("file_path").and_then(Value::as_str) else { continue; };
            if !is_safe_relative_path(rel) {
                return Err(format!("Unsafe node file_path in index.json: {}", rel));
            }
            let joined = lexical_abs(&reg_dir.join(rel));
            let esc_msg = format!("Node file_path escapes registry_dir: {}", rel);
            match confine_leaf_and_parent(&joined, reg_dir, reg_cmp, reg_cmp, &mut dir_cache, &esc_msg)? {
                Some((resolved, _)) => { files.insert(resolved); }
                None => {
                    let safe_parent = resolve_parent_cached(joined.parent().unwrap_or(reg_dir), &mut dir_cache);
                    if let Some(fname) = joined.file_name() {
                        files.insert(safe_parent.join(fname));
                    }
                }
            }
        }
    }
    Ok(index_roots)
}

fn collect_registry_node_files(reg_dir: &Path) -> Result<(BTreeSet<PathBuf>, Vec<String>), String> {
    let mut files = BTreeSet::new();
    let reg_cmp = norm_cmp_path(reg_dir);
    let index_roots = collect_index_node_files(reg_dir, &reg_cmp, &mut files)?;
    let nodes_dir = reg_dir.join("nodes");
    if let Ok(nd_meta) = nodes_dir.symlink_metadata() {
        if nd_meta.file_type().is_symlink() {
            return Err("Registry nodes dir cannot be a symlink".to_string());
        }
        let canon_nodes = resolve_clean(&nodes_dir);
        if !is_within_precomputed(&canon_nodes, &reg_cmp) {
            return Err("Registry nodes dir escapes registry_dir".to_string());
        }
        for entry in fs::read_dir(&canon_nodes).map_err(|e| e.to_string())?.flatten() {
            let p = entry.path();
            if p.extension().and_then(|s| s.to_str()) != Some("json") {
                continue;
            }
            let is_sym = entry.file_type().is_ok_and(|ft| ft.is_symlink());
            if !is_sym && files.contains(&p) {
                continue;
            }
            let rp = if is_sym { resolve_clean(&p) } else { lexical_abs(&p) };
            if !is_within_precomputed(&rp, &reg_cmp) {
                return Err(format!("Node file_path escapes registry_dir: {}", rp.display()));
            }
            if rp.is_file() {
                files.insert(rp);
            }
        }
    }
    Ok((files, index_roots))
}

fn load_registry_state(reg_dir: &Path) -> Result<(HashMap<String, RegistryNodeInfo>, Vec<String>), String> {
    let (files, index_roots) = collect_registry_node_files(reg_dir)?;
    let mut nodes = HashMap::new();
    for fp in files {
        let (nid, info) = parse_registry_node_file(&fp)?;
        if nodes.insert(nid.clone(), info).is_some() {
            return Err(format!("Duplicate node_id '{}' in registry: {}", nid, fp.display()));
        }
    }
    Ok((nodes, index_roots))
}

fn bfs_reachable(nodes: &HashMap<String, RegistryNodeInfo>, start: &str) -> HashSet<String> {
    let mut visited = HashSet::new();
    let mut queue = VecDeque::new();
    if nodes.contains_key(start) && visited.insert(start.to_string()) {
        queue.push_back(start.to_string());
    }
    while let Some(curr) = queue.pop_front() {
        if let Some(info) = nodes.get(&curr) {
            for target in &info.step_targets {
                if nodes.contains_key(target) && visited.insert(target.clone()) {
                    queue.push_back(target.clone());
                }
            }
        }
    }
    visited
}

fn evaluate_spine_layer(
    contract: &ParsedContract,
    nodes: &HashMap<String, RegistryNodeInfo>,
    root_flows: &[String],
) -> Vec<String> {
    let spine = &contract.spine;
    if !nodes.contains_key(spine) {
        return vec![format!("Spine flow missing from registry: {}", spine)];
    }
    let mut errors = Vec::new();
    if root_flows.first().map(String::as_str) != Some(spine.as_str()) {
        let got = root_flows
            .first()
            .map(|s| format!("['{}']", s))
            .unwrap_or_else(|| "[]".to_string());
        errors.push(format!("Spine flow '{}' must be root_flows[0] (got {})", spine, got));
    }
    let spine_node = &nodes[spine];
    if spine_node.depth != Some(1) || !spine_node.has_subflow_steps {
        errors.push(format!(
            "Spine flow '{}' must have depth=1 and non-empty sub_flow.steps",
            spine
        ));
    }
    let reachable = bfs_reachable(nodes, spine);
    for fid in &contract.subsystems {
        if !nodes.contains_key(fid) || !root_flows.iter().any(|r| r == fid) || !reachable.contains(fid) {
            errors.push(format!("Spine orphan flow: {} is not reachable from {}", fid, spine));
        }
    }
    errors
}

fn is_coverage_walk_entry(entry: &ignore::DirEntry) -> bool {
    if entry.depth() == 0 {
        return true;
    }
    if entry.path_is_symlink() || entry.file_type().is_some_and(|ft| ft.is_symlink()) {
        return false;
    }
    if entry.file_type().is_some_and(|ft| ft.is_dir()) {
        if let Some(name) = entry.file_name().to_str() {
            return !is_excluded_dir_name(name);
        }
    }
    true
}

fn has_glob_meta(seg: &str) -> bool {
    seg.contains('*') || seg.contains('?') || seg.contains('[')
}

fn extract_coverage_scan_roots(patterns: &[String]) -> Option<Vec<String>> {
    let mut prefixes = Vec::with_capacity(patterns.len());
    for raw in patterns {
        let norm = raw.trim().replace('\\', "/");
        let mut static_segs = Vec::new();
        for seg in norm.split('/') {
            if seg.is_empty() || seg == "." {
                continue;
            }
            if has_glob_meta(seg) {
                break;
            }
            static_segs.push(seg);
        }
        if static_segs.is_empty() {
            return None;
        }
        prefixes.push(static_segs.join("/"));
    }
    prefixes.sort();
    prefixes.dedup();
    let mut kept: Vec<String> = Vec::with_capacity(prefixes.len());
    for cand in prefixes {
        if !kept.iter().any(|k| cand == *k || cand.starts_with(&format!("{}/", k))) {
            kept.push(cand);
        }
    }
    Some(kept)
}

fn collect_target_rel_files(
    scan_dir: &Path,
    canon_root: &Path,
    root_cmp: &str,
    rels: &mut Vec<String>,
) {
    let mut wb = WalkBuilder::new(scan_dir);
    wb.hidden(false)
        .git_ignore(false)
        .git_global(false)
        .git_exclude(false)
        .follow_links(false)
        .filter_entry(is_coverage_walk_entry);
    for dent in wb.build().flatten() {
        if dent.path_is_symlink() || !dent.file_type().is_some_and(|ft| ft.is_file()) {
            continue;
        }
        if let Some(rel) = fast_rel_posix(dent.path(), canon_root, root_cmp) {
            rels.push(rel);
        }
    }
}

fn collect_scoped_target(
    rel_target: &str,
    canon_root: &Path,
    root_cmp: &str,
    rels: &mut Vec<String>,
) {
    if rel_target.split('/').any(is_excluded_dir_name) || has_symlink_segment(canon_root, rel_target) {
        return;
    }
    let joined = canon_root.join(rel_target);
    let canon_target = resolve_clean(&joined);
    if !is_within_precomputed(&canon_target, root_cmp) {
        return;
    }
    if canon_target.is_file() {
        if let Some(rel) = fast_rel_posix(&canon_target, canon_root, root_cmp) {
            rels.push(rel);
        }
    } else if canon_target.is_dir() {
        collect_target_rel_files(&canon_target, canon_root, root_cmp, rels);
    }
}

fn walk_coverage_rel_files(project_root: &Path, raw_patterns: &[String]) -> Vec<String> {
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let mut rels = Vec::new();
    match extract_coverage_scan_roots(raw_patterns) {
        None => collect_target_rel_files(&canon_root, &canon_root, &root_cmp, &mut rels),
        Some(targets) => {
            for rel_target in targets {
                collect_scoped_target(&rel_target, &canon_root, &root_cmp, &mut rels);
            }
        }
    }
    rels.sort();
    rels.dedup();
    rels
}

fn evaluate_file_coverage_layer(
    contract: &ParsedContract,
    nodes: &HashMap<String, RegistryNodeInfo>,
    project_root: &Path,
) -> (Vec<String>, usize, usize) {
    let all_files = walk_coverage_rel_files(project_root, &contract.raw_patterns);
    let covered: HashSet<String> = nodes.values().flat_map(|n| n.bound_paths.iter().cloned()).collect();
    let required: BTreeSet<String> = all_files
        .iter()
        .filter(|f| contract.required_globs.iter().any(|rx| rx.is_match(f)))
        .cloned()
        .collect();
    let excluded: HashSet<&str> = all_files
        .iter()
        .filter(|f| contract.excluded_globs.iter().any(|rx| rx.is_match(f)))
        .map(String::as_str)
        .collect();
    let gaps: Vec<String> = required
        .iter()
        .filter(|f| !covered.contains(f.as_str()) && !excluded.contains(f.as_str()))
        .cloned()
        .collect();
    let covered_req = required.iter().filter(|f| covered.contains(f.as_str())).count();
    (gaps, required.len(), covered_req)
}

fn evaluate_master_coverage(model_data: &Value, project_root: &Path) -> Result<CoverageEval, String> {
    let Some(reg_obj) = model_data.get("master").and_then(|m| m.get("registry")).and_then(Value::as_object) else {
        return Ok(CoverageEval {
            enabled: false,
            coverage_gaps: Vec::new(),
            spine_errors: Vec::new(),
            reasons: Vec::new(),
        });
    };
    let Some(contract_obj) = reg_obj.get("coverage_contract").and_then(Value::as_object) else {
        return Ok(CoverageEval {
            enabled: false,
            coverage_gaps: Vec::new(),
            spine_errors: Vec::new(),
            reasons: Vec::new(),
        });
    };
    let contract = parse_coverage_contract(contract_obj)?;
    let reg_dir = resolve_registry_dir(project_root, reg_obj)?;
    let (nodes, index_roots) = load_registry_state(&reg_dir)?;
    let model_roots = extract_str_array(reg_obj.get("root_flows"));
    let root_flows = if model_roots.is_empty() { index_roots } else { model_roots };
    let mut spine_errors = evaluate_spine_layer(&contract, &nodes, &root_flows);
    spine_errors.extend(contract.excluded_errors.iter().cloned());
    let (coverage_gaps, req_cnt, cov_cnt) = evaluate_file_coverage_layer(&contract, &nodes, project_root);
    let mut reasons = spine_errors.clone();
    reasons.extend(coverage_gaps.iter().map(|p| format!("Coverage gap: {} not mapped in master registry", p)));
    cli_log(
        "archify",
        &format!(
            "evaluated master coverage ok={} required={} covered={} gaps={} spine_errors={}",
            reasons.is_empty(),
            req_cnt,
            cov_cnt,
            coverage_gaps.len(),
            spine_errors.len()
        ),
    );
    Ok(CoverageEval { enabled: true, coverage_gaps, spine_errors, reasons })
}

fn apply_master_coverage_check(
    project_root: &Path,
    status_val: &mut String,
    reasons: &mut Vec<String>,
) -> Option<(Vec<String>, Vec<String>)> {
    let model_path = project_root.join("docs").join("tdq").join("models").join("master.model.json");
    if !model_path.is_file() {
        return None;
    }
    let res = fs::read_to_string(&model_path)
        .map_err(|e| e.to_string())
        .and_then(|raw| serde_json::from_str::<Value>(&raw).map_err(|e| e.to_string()))
        .and_then(|model_val| evaluate_master_coverage(&model_val, project_root));
    match res {
        Ok(ev) if !ev.enabled => None,
        Ok(ev) => {
            if !ev.reasons.is_empty() {
                reasons.extend(ev.reasons);
                if status_val == "current" {
                    *status_val = "stale".to_string();
                }
            }
            Some((ev.coverage_gaps, ev.spine_errors))
        }
        Err(err) => {
            reasons.push(format!("Error evaluating master coverage contract: {}", err));
            if status_val != "absent" {
                *status_val = "invalid".to_string();
            }
            Some((Vec::new(), vec![err]))
        }
    }
}

fn art_parent_is_bundle_dir(canon_root: &Path, data: &Map<String, Value>, manifest_path: &Path) -> bool {
    let (art_p, _) = extract_part_path_digest(data, "artifact");
    let Some(art_str) = art_p.and_then(Value::as_str).filter(|s| !s.trim().is_empty()) else {
        return false;
    };
    let art_abs = resolve_under(canon_root, art_str);
    let art_parent = resolve_clean(art_abs.parent().unwrap_or(canon_root));
    let man_dir = resolve_clean(manifest_path.parent().unwrap_or(canon_root));
    art_parent == man_dir
}

fn check_master_manifest_bundle(
    project_root: &Path,
    canon_root: &Path,
    root_cmp: &str,
    manifest_path: &Path,
) -> (String, Vec<String>) {
    if !project_root.is_dir() {
        return ("invalid".to_string(), vec![format!("Project directory not found: {}", project_root.display())]);
    }
    let parsed = fs::read_to_string(manifest_path)
        .map_err(|e| format!("Manifest JSON parsing failed: {}", e))
        .and_then(|raw| serde_json::from_str::<Value>(&raw).map_err(|e| format!("Manifest JSON parsing failed: {}", e)));
    let val = match parsed {
        Ok(v) => v,
        Err(e) => return ("invalid".to_string(), vec![e]),
    };
    let Some(data) = val.as_object() else {
        return ("invalid".to_string(), vec!["Manifest root must be a JSON object".to_string()]);
    };
    let mut cache = load_hash_cache(canon_root);
    let (inv, stale) = collect_manifest_issues_with_cache(project_root, canon_root, root_cmp, data, &mut cache);
    let (st, mut reasons) = manifest_status_from_issues(inv, stale);
    let mut status_val = st.to_string();
    if status_val != "current" || !art_parent_is_bundle_dir(canon_root, data, manifest_path) {
        let man_dir = resolve_clean(manifest_path.parent().unwrap_or(canon_root));
        let man_cmp = norm_cmp_path(&man_dir);
        let ctx = BundleCheckCtx { base_dir: &man_dir, base_cmp: &man_cmp, canon_root, root_cmp };
        let (tamper, had_err) = check_bundle_child_tampering_data(&ctx, &val, Some(&mut cache));
        reasons.extend(tamper);
        if had_err {
            status_val = "invalid".to_string();
        } else if !reasons.is_empty() && status_val == "current" {
            status_val = "stale".to_string();
        }
    }
    save_hash_cache(&cache);
    (status_val, reasons)
}

fn check_master_status(project_root: &Path, manifest_override: Option<&str>) -> Value {
    let manifest_path = match manifest_override {
        Some(m) => resolve_under(project_root, m),
        None => resolve_clean(&project_root.join("docs").join("architecture").join("manifest.json")),
    };
    if !manifest_path.is_file() {
        return json!({
            "status": "absent",
            "reasons": [format!("Master manifest not found: {}", manifest_path.display())],
        });
    }
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let (mut status_val, mut reasons) = check_master_manifest_bundle(project_root, &canon_root, &root_cmp, &manifest_path);
    let cov_opt = apply_master_coverage_check(project_root, &mut status_val, &mut reasons);
    let man_rel = fast_rel_posix(&manifest_path, &canon_root, &root_cmp)
        .unwrap_or_else(|| manifest_path.to_string_lossy().replace('\\', "/"));
    let mut out = json!({
        "status": status_val,
        "reasons": reasons,
        "manifest_path": man_rel,
    });
    if let Some((coverage_gaps, spine_errors)) = cov_opt {
        if let Some(obj) = out.as_object_mut() {
            obj.insert("coverage_gaps".to_string(), json!(coverage_gaps));
            obj.insert("spine_errors".to_string(), json!(spine_errors));
        }
    }
    out
}

pub(crate) fn verify_document_and_manifest(doc_arg: &str, man_arg: &str, project_root: &Path) -> Value {
    let doc_path = resolve_under(project_root, doc_arg);
    let man_path = resolve_under(project_root, man_arg);
    if !doc_path.is_file() {
        return json!({ "status": "invalid", "reasons": [format!("Document not found: {}", doc_path.display())] });
    }
    if !man_path.is_file() {
        return json!({ "status": "invalid", "reasons": [format!("Manifest not found: {}", man_path.display())] });
    }
    let b_res = check_binding(&doc_path, &man_path);
    let m_res = check_manifest(project_root, &man_path);
    let mut reasons: Vec<String> = Vec::new();
    let b_valid = b_res.get("valid").and_then(Value::as_bool).unwrap_or(false);
    let b_status = b_res.get("status").and_then(Value::as_str).unwrap_or("invalid");
    let m_status = m_res.get("status").and_then(Value::as_str).unwrap_or("invalid");
    if !b_valid || b_status != "current" {
        if let Some(arr) = b_res.get("reasons").and_then(Value::as_array) {
            reasons.extend(arr.iter().filter_map(Value::as_str).map(String::from));
        }
    }
    if m_status != "current" {
        if let Some(arr) = m_res.get("reasons").and_then(Value::as_array) {
            reasons.extend(arr.iter().filter_map(Value::as_str).map(String::from));
        }
    }
    let tamper_invalid = match check_bundle_child_tampering(&man_path, project_root) {
        Ok((tamper, had_err)) => { reasons.extend(tamper); had_err }
        Err(e) => { reasons.push(format!("Error reading manifest child files: {}", e)); true }
    };
    let status_val = if b_status == "invalid" || m_status == "invalid" || tamper_invalid {
        "invalid"
    } else if !reasons.is_empty() {
        "stale"
    } else {
        "current"
    };
    json!({
        "status": status_val,
        "reasons": reasons,
        "binding": b_res,
        "manifest": m_res,
    })
}

fn take_flag_val<'a>(args: &'a [String], idx: &mut usize, flag: &str) -> Option<&'a str> {
    let cur = args.get(*idx)?;
    if cur == flag {
        let val = args.get(*idx + 1).map(String::as_str)?;
        *idx += 2;
        return Some(val);
    }
    let prefix = format!("{}=", flag);
    if let Some(rest) = cur.strip_prefix(&prefix) {
        *idx += 1;
        return Some(rest);
    }
    None
}

fn cap_reasons_obj(obj: &mut Map<String, Value>, limit: usize) {
    let Some(arr) = obj.get("reasons").and_then(Value::as_array) else {
        return;
    };
    let total = arr.len();
    if total <= limit {
        return;
    }
    let capped: Vec<Value> = arr.iter().take(limit).cloned().collect();
    obj.insert("reasons".to_string(), Value::Array(capped));
    obj.insert("reasons_truncated".to_string(), Value::Bool(true));
    obj.insert("total_reasons".to_string(), json!(total));
}

fn cap_reasons_value(val: &mut Value, full: bool) {
    if full {
        return;
    }
    let Some(obj) = val.as_object_mut() else {
        return;
    };
    cap_reasons_obj(obj, MAX_STDOUT_REASONS);
    for nested_key in ["binding", "manifest"] {
        if let Some(nested) = obj.get_mut(nested_key).and_then(Value::as_object_mut) {
            cap_reasons_obj(nested, MAX_STDOUT_REASONS);
        }
    }
}

fn parse_archify_args(args: &[String]) -> Option<ArchifyArgs> {
    if args.is_empty() || args.iter().any(|a| a == "-h" || a == "--help") {
        return None;
    }
    let sub = args[0].as_str();
    if sub != "status" && sub != "verify" {
        return None;
    }
    let (mut project, mut manifest, mut document, mut full) = (None, None, None, false);
    let mut i = 1usize;
    while i < args.len() {
        if args[i] == "--json" {
            i += 1;
        } else if args[i] == "--full" {
            full = true;
            i += 1;
        } else if let Some(v) = take_flag_val(args, &mut i, "--project") {
            project = Some(v.to_string());
        } else if let Some(v) = take_flag_val(args, &mut i, "--manifest") {
            manifest = Some(v.to_string());
        } else if sub == "verify" {
            let v = take_flag_val(args, &mut i, "--document")?;
            document = Some(v.to_string());
        } else {
            return None;
        }
    }
    if sub == "status" {
        return Some(ArchifyArgs::Status { project, manifest, full });
    }
    Some(ArchifyArgs::Verify {
        document: document?,
        manifest: manifest?,
        project,
        full,
    })
}

/// Execute `tdq archify verify|status`, delegating scaffold/render/sync-master with exit `20`.
pub fn verify_archify_docs(default_root: &Path, args: &[String]) -> i32 {
    let Some(parsed) = parse_archify_args(args) else {
        return DELEGATE_EXIT;
    };
    let (mut res, full) = match parsed {
        ArchifyArgs::Status { project, manifest, full } => {
            let root = project
                .as_deref()
                .map(|p| resolve_clean(Path::new(p)))
                .unwrap_or_else(|| resolve_clean(default_root));
            (check_master_status(&root, manifest.as_deref()), full)
        }
        ArchifyArgs::Verify {
            document,
            manifest,
            project,
            full,
        } => {
            let root = project
                .as_deref()
                .map(|p| resolve_clean(Path::new(p)))
                .unwrap_or_else(|| resolve_clean(default_root));
            (verify_document_and_manifest(&document, &manifest, &root), full)
        }
    };
    cap_reasons_value(&mut res, full);
    println!(
        "{}",
        serde_json::to_string_pretty(&res).unwrap_or_else(|_| "{}".to_string())
    );
    if res.get("status").and_then(Value::as_str) == Some("current") {
        0
    } else {
        1
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn write_file(p: &Path, text: &str) {
        if let Some(parent) = p.parent() {
            fs::create_dir_all(parent).unwrap();
        }
        fs::write(p, text).unwrap();
    }

    #[test]
    fn test_archify_status_and_verify_current_then_stale_and_delegate() {
        let tmp = env::temp_dir().join(format!("tdq_archify_status_test_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        let src_py = tmp.join("src").join("app.py");
        let doc_md = tmp.join("docs").join("tdq").join("spec").join("demo.md");
        let cand_json = tmp.join("docs").join("architecture").join("master.candidate.json");
        let art_html = tmp.join("docs").join("architecture").join("index.html");
        let man_json = tmp.join("docs").join("architecture").join("manifest.json");

        write_file(&src_py, "def main():\n    return 1\n");
        write_file(&doc_md, "# Spec\n\nBody\n");
        write_file(&cand_json, "{\"schema_version\":1}\n");
        write_file(&art_html, "<html>ok</html>\n");

        let src_h = hash_file(&src_py).unwrap();
        let doc_h = document_digest(&doc_md).unwrap();
        let cand_h = hash_file(&cand_json).unwrap();
        let art_h = hash_file(&art_html).unwrap();

        let manifest = json!({
            "schema_version": 1,
            "evidence_kind": "working-tree",
            "document_path": "docs/tdq/spec/demo.md",
            "document_digest": doc_h,
            "candidate_path": "docs/architecture/master.candidate.json",
            "candidate_digest": cand_h,
            "artifact_path": "docs/architecture/index.html",
            "artifact_digest": art_h,
            "source_files": { "src/app.py": src_h }
        });
        write_file(&man_json, &(serde_json::to_string_pretty(&manifest).unwrap() + "\n"));
        let man_h = hash_file(&man_json).unwrap();
        let bound_doc = format!(
            "# Spec\n\nBody\n{}\n<!-- manifest: ../../architecture/manifest.json -->\n<!-- manifest_digest: {} -->\n{}",
            BINDING_START, man_h, BINDING_END
        );
        write_file(&doc_md, &bound_doc);

        assert_eq!(verify_archify_docs(&tmp, &["status".into()]), 0);
        assert_eq!(
            verify_archify_docs(
                &tmp,
                &[
                    "verify".into(),
                    "--document".into(),
                    "docs/tdq/spec/demo.md".into(),
                    "--manifest".into(),
                    "docs/architecture/manifest.json".into(),
                ]
            ),
            0
        );
        assert_eq!(verify_archify_docs(&tmp, &["render".into(), "--help".into()]), DELEGATE_EXIT);

        // 1-byte edit to bound doc makes verify stale (rc=1)
        write_file(&doc_md, &bound_doc.replace("Body", "Bodz"));
        let vr = verify_document_and_manifest("docs/tdq/spec/demo.md", "docs/architecture/manifest.json", &tmp);
        assert_eq!(vr["status"], "stale");
        assert_eq!(
            verify_archify_docs(
                &tmp,
                &[
                    "verify".into(),
                    "--document".into(),
                    "docs/tdq/spec/demo.md".into(),
                    "--manifest".into(),
                    "docs/architecture/manifest.json".into(),
                ]
            ),
            1
        );
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_racy_clean_hash_cache_never_serves_stale_recent_edit() {
        let tmp = env::temp_dir().join(format!("tdq_archify_racy_{}", std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        let f = tmp.join("a.py");
        write_file(&f, "x = 1\n");
        let h1 = source_fingerprint(&tmp, None).unwrap()["a.py"].clone();
        write_file(&f, "x = 2\n");
        let h2 = source_fingerprint(&tmp, None).unwrap()["a.py"].clone();
        assert_ne!(h1, h2);
        let _ = fs::remove_dir_all(&tmp);
    }

    fn fresh_temp_dir(tag: &str) -> PathBuf {
        let tmp = env::temp_dir().join(format!("tdq_archify_{}_{}", tag, std::process::id()));
        let _ = fs::remove_dir_all(&tmp);
        fs::create_dir_all(&tmp).unwrap();
        tmp
    }

    fn write_test_node(reg_dir: &Path, nid: &str, depth: i64, src: &str, targets: &[&str]) {
        let steps: Vec<Value> = if targets.is_empty() {
            vec![json!({"step_id": "s1", "label": "Leaf", "col": 0, "lane": "main"})]
        } else {
            targets
                .iter()
                .enumerate()
                .map(|(i, t)| json!({"step_id": format!("s{}", i + 1), "label": t, "col": i, "lane": "main", "target_node_id": t}))
                .collect()
        };
        let node = json!({
            "node_id": nid,
            "title": nid,
            "depth": depth,
            "fingerprint": { "symbol_ref": format!("{}::main", src), "span_binding": { "path": src, "line": 1, "end_line": 2 } },
            "sources": [{ "path": src, "line": 1, "end_line": 2 }],
            "sub_flow": { "slice_id": format!("slice-{}", nid), "max_cols": 6, "steps": steps, "edges": [] }
        });
        write_file(&reg_dir.join("nodes").join(format!("{}.json", nid)), &serde_json::to_string_pretty(&node).unwrap());
    }

    fn setup_master_bundle(root: &Path, extra_sources: &[&str]) {
        let doc_md = root.join("docs").join("tdq").join("spec").join("demo.md");
        let cand_json = root.join("docs").join("architecture").join("master.candidate.json");
        let art_html = root.join("docs").join("architecture").join("index.html");
        let man_json = root.join("docs").join("architecture").join("manifest.json");
        write_file(&doc_md, "# Spec\n\nBody\n");
        write_file(&cand_json, "{\"schema_version\":1}\n");
        write_file(&art_html, "<html>ok</html>\n");
        let mut src_map = Map::new();
        let mut src_paths = Vec::new();
        for rel in extra_sources {
            let p = root.join(rel);
            write_file(&p, "def main():\n    return 1\n");
            src_map.insert((*rel).to_string(), json!(hash_file(&p).unwrap()));
            src_paths.push((*rel).to_string());
        }
        let manifest = json!({
            "schema_version": 1,
            "evidence_kind": "working-tree",
            "document_path": "docs/tdq/spec/demo.md",
            "document_digest": document_digest(&doc_md).unwrap(),
            "candidate_path": "docs/architecture/master.candidate.json",
            "candidate_digest": hash_file(&cand_json).unwrap(),
            "artifact_path": "docs/architecture/index.html",
            "artifact_digest": hash_file(&art_html).unwrap(),
            "source_paths": src_paths,
            "source_files": Value::Object(src_map),
        });
        write_file(&man_json, &(serde_json::to_string_pretty(&manifest).unwrap() + "\n"));
    }

    fn write_master_model(root: &Path, registry: Value) {
        let model = json!({
            "schema_version": 1,
            "title": "Master",
            "evidence_kind": "working-tree",
            "views": [{ "id": "ov", "type": "architecture", "candidate": "overview.json" }],
            "master": { "overview": "ov", "flows": [], "registry": registry }
        });
        let p = root.join("docs").join("tdq").join("models").join("master.model.json");
        write_file(&p, &serde_json::to_string_pretty(&model).unwrap());
    }

    #[test]
    fn test_master_coverage_legacy_without_contract_preserves_shape() {
        let tmp = fresh_temp_dir("legacy");
        setup_master_bundle(&tmp, &["scripts/a.py"]);
        let st_no_model = check_master_status(&tmp, None);
        assert_eq!(st_no_model["status"], "current");
        assert!(st_no_model.get("coverage_gaps").is_none());
        assert!(st_no_model.get("spine_errors").is_none());

        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry" }));
        let st_no_cc = check_master_status(&tmp, None);
        assert_eq!(st_no_cc["status"], "current");
        assert!(st_no_cc.get("coverage_gaps").is_none());
        assert!(st_no_cc.get("spine_errors").is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_master_coverage_missing_spine_and_spine_constraints() {
        let tmp = fresh_temp_dir("missing_spine");
        setup_master_bundle(&tmp, &["scripts/a.py"]);
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        write_test_node(&reg, "flow_sub", 1, "scripts/a.py", &[]);
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": []
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc }));
        let st_miss = check_master_status(&tmp, None);
        assert_eq!(st_miss["status"], "stale");
        assert!(st_miss["spine_errors"].as_array().unwrap().iter().any(|v| v.as_str().unwrap().contains("Spine flow missing from registry: flow_master_pipeline")));

        write_test_node(&reg, "flow_master_pipeline", 2, "scripts/a.py", &[]);
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_sub", "flow_master_pipeline"], "coverage_contract": cc }));
        let st_bad = check_master_status(&tmp, None);
        assert_eq!(st_bad["status"], "stale");
        let errs: Vec<&str> = st_bad["spine_errors"].as_array().unwrap().iter().filter_map(Value::as_str).collect();
        assert!(errs.iter().any(|e| e.contains("must be root_flows[0]")), "{:?}", errs);
        assert!(errs.iter().any(|e| e.contains("must have depth=1 and non-empty sub_flow.steps")), "{:?}", errs);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_master_coverage_orphan_subsystem_flow_and_index_fallback() {
        let tmp = fresh_temp_dir("orphan");
        setup_master_bundle(&tmp, &["scripts/a.py", "scripts/b.py"]);
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        write_test_node(&reg, "flow_master_pipeline", 1, "scripts/a.py", &["flow_sub"]);
        write_test_node(&reg, "flow_sub", 1, "scripts/b.py", &[]);
        write_test_node(&reg, "flow_orphan", 1, "scripts/a.py", &[]);
        write_file(&reg.join("index.json"), &json!({ "root_flows": ["flow_master_pipeline", "flow_sub", "flow_orphan"] }).to_string());
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub", "flow_orphan"],
            "required_globs": ["scripts/*.py"]
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "coverage_contract": cc }));
        let st = check_master_status(&tmp, None);
        assert_eq!(st["status"], "stale");
        let errs: Vec<&str> = st["spine_errors"].as_array().unwrap().iter().filter_map(Value::as_str).collect();
        assert!(errs.iter().any(|e| e.contains("Spine orphan flow: flow_orphan is not reachable from flow_master_pipeline")), "{:?}", errs);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_master_coverage_unmapped_gap_glob_separator_and_excluded_reason() {
        let tmp = fresh_temp_dir("gap_excl");
        setup_master_bundle(&tmp, &["scripts/a.py", "scripts/b.py"]);
        write_file(&tmp.join("scripts").join("sub").join("deep.py"), "x = 1\n");
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        write_test_node(&reg, "flow_master_pipeline", 1, "scripts/a.py", &["flow_sub"]);
        write_test_node(&reg, "flow_sub", 1, "scripts/b.py", &[]);
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": []
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc }));
        let st_ok = check_master_status(&tmp, None);
        assert_eq!(st_ok["status"], "current", "{}", st_ok);
        assert_eq!(st_ok["coverage_gaps"], json!([]));
        assert_eq!(st_ok["spine_errors"], json!([]));

        write_file(&tmp.join("scripts").join("new_unmapped.py"), "y = 2\n");
        let st_gap = check_master_status(&tmp, None);
        assert_eq!(st_gap["status"], "stale");
        assert_eq!(st_gap["coverage_gaps"], json!(["scripts/new_unmapped.py"]));

        let cc_bad_excl = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": [{ "path": "scripts/new_unmapped.py", "reason": "short" }]
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc_bad_excl }));
        let st_bad_excl = check_master_status(&tmp, None);
        assert_eq!(st_bad_excl["status"], "stale");
        assert!(st_bad_excl["spine_errors"].as_array().unwrap().iter().any(|v| v.as_str().unwrap().contains("Excluded entry missing valid reason:")));

        let cc_good_excl = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"],
            "excluded": [{ "path": "scripts/new_unmapped.py", "reason": "helper excluded deliberately" }]
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc_good_excl }));
        let st_excl_ok = check_master_status(&tmp, None);
        assert_eq!(st_excl_ok["status"], "current", "{}", st_excl_ok);
        assert_eq!(st_excl_ok["coverage_gaps"], json!([]));
        assert_eq!(st_excl_ok["spine_errors"], json!([]));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_master_coverage_rejects_escaping_registry_path() {
        let tmp = fresh_temp_dir("escape_reg");
        setup_master_bundle(&tmp, &["scripts/a.py"]);
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"]
        });
        write_master_model(&tmp, json!({ "path": "../outside_registry", "coverage_contract": cc }));
        let st = check_master_status(&tmp, None);
        assert_eq!(st["status"], "invalid", "{}", st);
        assert!(!st["spine_errors"].as_array().unwrap().is_empty());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_archify_status_tdq_log_0_and_1() {
        if let Some(child_dir) = env::var_os("TDQ_ARCHIFY_LOG_CHILD_PROJECT") {
            let _ = check_master_status(Path::new(&child_dir), None);
            return;
        }
        let tmp = fresh_temp_dir("tdq_log");
        setup_master_bundle(&tmp, &["scripts/a.py"]);
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        write_test_node(&reg, "flow_master_pipeline", 1, "scripts/a.py", &["flow_sub"]);
        write_test_node(&reg, "flow_sub", 1, "scripts/a.py", &[]);
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"]
        });
        write_master_model(&tmp, json!({ "path": "docs/tdq/models/registry", "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc }));

        let exe = env::current_exe().unwrap();
        let out_on = Command::new(&exe)
            .args(["--exact", "cli::archify_status::tests::test_archify_status_tdq_log_0_and_1", "--nocapture"])
            .env("TDQ_ARCHIFY_LOG_CHILD_PROJECT", &tmp)
            .env("TDQ_LOG", "1")
            .output()
            .unwrap();
        assert!(out_on.status.success());
        let err_on = String::from_utf8_lossy(&out_on.stderr);
        assert!(err_on.contains("tdq-dispatch cli archify: evaluated master coverage"), "stderr={}", err_on);

        let out_off = Command::new(&exe)
            .args(["--exact", "cli::archify_status::tests::test_archify_status_tdq_log_0_and_1", "--nocapture"])
            .env("TDQ_ARCHIFY_LOG_CHILD_PROJECT", &tmp)
            .env("TDQ_LOG", "0")
            .output()
            .unwrap();
        assert!(out_off.status.success());
        assert_eq!(String::from_utf8_lossy(&out_off.stderr), "");
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_master_coverage_sources_path_default_reg_and_excluded_dirs() {
        let tmp = fresh_temp_dir("sources_default_dir");
        setup_master_bundle(&tmp, &["scripts/a.py", "scripts/extra_src.py"]);
        write_file(&tmp.join("target").join("ignored.py"), "x = 1\n");
        write_file(&tmp.join("__pycache__").join("ignored.py"), "x = 1\n");
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        let node = json!({
            "node_id": "flow_master_pipeline",
            "title": "Spine",
            "depth": 1,
            "fingerprint": { "symbol_ref": "scripts/a.py::main", "span_binding": { "path": "scripts/a.py", "line": 1, "end_line": 2 } },
            "sources": [{ "path": "scripts/a.py", "line": 1, "end_line": 2 }, { "path": "scripts/extra_src.py", "line": 1, "end_line": 2 }],
            "sub_flow": { "slice_id": "slice-spine", "max_cols": 6, "steps": [{ "step_id": "s1", "label": "S1", "col": 0, "lane": "main", "target_node_id": "flow_sub" }], "edges": [] }
        });
        write_file(&reg.join("nodes").join("flow_master_pipeline.json"), &serde_json::to_string_pretty(&node).unwrap());
        write_test_node(&reg, "flow_sub", 1, "scripts/a.py", &[]);
        let cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["**/*.py"]
        });
        write_master_model(&tmp, json!({ "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cc }));
        let st = check_master_status(&tmp, None);
        assert_eq!(st["status"], "current", "{}", st);
        assert_eq!(st["coverage_gaps"], json!([]));
        assert_eq!(st["spine_errors"], json!([]));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_extract_coverage_scan_roots_and_prefix_walk() {
        assert_eq!(
            extract_coverage_scan_roots(&[
                "hooks/rust/tdq-dispatch/src/*.rs".into(),
                "hooks/rust/tdq-dispatch/src/cli/*.rs".into(),
                "hooks/rust/tdq-dispatch/src-extra/a.rs".into(),
                "scripts/archify_model.py".into(),
                "scripts/*.py".into(),
                "plugins/tdq-workflow-agy/skills/*/SKILL.md".into(),
            ]),
            Some(vec![
                "hooks/rust/tdq-dispatch/src".to_string(),
                "hooks/rust/tdq-dispatch/src-extra/a.rs".to_string(),
                "plugins/tdq-workflow-agy/skills".to_string(),
                "scripts".to_string(),
            ])
        );
        assert_eq!(extract_coverage_scan_roots(&["*.py".into()]), None);
        assert_eq!(extract_coverage_scan_roots(&["**/*.rs".into()]), None);
        assert_eq!(extract_coverage_scan_roots(&["./*.py".into()]), None);

        let tmp = fresh_temp_dir("prefix_walk");
        write_file(&tmp.join("scripts").join("a.py"), "x = 1\n");
        write_file(&tmp.join("scripts").join("__pycache__").join("b.py"), "x = 2\n");
        write_file(&tmp.join("docs").join("ignored.py"), "x = 3\n");
        let rels = walk_coverage_rel_files(&tmp, &["scripts/*.py".into(), "scripts/a.py".into()]);
        assert_eq!(rels, vec!["scripts/a.py".to_string()]);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_contract_rejects_empty_lists_and_cycle_and_child_escape_invalid() {
        let tmp = fresh_temp_dir("empty_cycle_escape");
        setup_master_bundle(&tmp, &["scripts/a.py"]);
        let reg = tmp.join("docs").join("tdq").join("models").join("registry");
        write_test_node(&reg, "flow_master_pipeline", 1, "scripts/a.py", &["flow_sub"]);
        write_test_node(&reg, "flow_sub", 1, "scripts/a.py", &["flow_master_pipeline"]);
        let cycle_cc = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": ["scripts/*.py"]
        });
        write_master_model(&tmp, json!({ "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": cycle_cc }));
        assert_eq!(check_master_status(&tmp, None)["status"], "current");

        let empty_sub = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": [],
            "required_globs": ["scripts/*.py"]
        });
        write_master_model(&tmp, json!({ "root_flows": ["flow_master_pipeline"], "coverage_contract": empty_sub }));
        assert_eq!(check_master_status(&tmp, None)["status"], "invalid");

        let empty_glob = json!({
            "master_pipeline_flow": "flow_master_pipeline",
            "subsystem_flows": ["flow_sub"],
            "required_globs": []
        });
        write_master_model(&tmp, json!({ "root_flows": ["flow_master_pipeline", "flow_sub"], "coverage_contract": empty_glob }));
        assert_eq!(check_master_status(&tmp, None)["status"], "invalid");

        let man_path = tmp.join("docs").join("architecture").join("manifest.json");
        let mut man: Value = serde_json::from_str(&fs::read_to_string(&man_path).unwrap()).unwrap();
        man["child_files"] = json!({ "../outside.json": "a".repeat(64) });
        write_file(&man_path, &serde_json::to_string_pretty(&man).unwrap());
        let (tamper, had_err) = check_bundle_child_tampering(&man_path, &tmp).unwrap();
        assert!(had_err);
        assert!(tamper.iter().any(|r| r.contains("non-canonical segment")), "{:?}", tamper);
        assert_eq!(check_master_status(&tmp, None)["status"], "invalid");
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_excludes_tdq_runtime_venv_prefix_and_normalizes_crlf_text_vs_binary() {
        let tmp = fresh_temp_dir("excl_crlf");
        write_file(&tmp.join("src").join("lf.py"), "a = 1\nb = 2\n");
        fs::write(tmp.join("src").join("crlf.py"), b"a = 1\r\nb = 2\r\n").unwrap();
        write_file(&tmp.join(".tdq-runtime").join("cache.py"), "x = 1\n");
        write_file(&tmp.join(".venv-312").join("lib.py"), "x = 2\n");
        write_file(&tmp.join("sub").join(".venv_win").join("k.py"), "x = 3\n");
        fs::write(tmp.join("src").join("bin_nul.bin"), b"a\r\n\x00b\n").unwrap();
        fs::write(tmp.join("src").join("bin_bad_utf8.bin"), b"\xff\xfe\r\n").unwrap();

        let fp = source_fingerprint(&tmp, None).unwrap();
        assert_eq!(fp["src/crlf.py"], fp["src/lf.py"]);
        assert!(!fp.contains_key(".tdq-runtime/cache.py"));
        assert!(!fp.contains_key(".venv-312/lib.py"));
        assert!(!fp.contains_key("sub/.venv_win/k.py"));
        assert_eq!(hash_file(&tmp.join("src").join("bin_nul.bin")).unwrap(), sha256_hex(b"a\r\n\x00b\n"));
        assert_eq!(hash_file(&tmp.join("src").join("bin_bad_utf8.bin")).unwrap(), sha256_hex(b"\xff\xfe\r\n"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_cap_reasons_20_full_flag_and_scaffold_delegates() {
        let tmp = fresh_temp_dir("cap_scaffold");
        let mut raw_reasons = Vec::new();
        for i in 0..25 {
            raw_reasons.push(json!(format!("Source file added: src/f_{:02}.py", i)));
        }
        let mut val = json!({
            "status": "stale",
            "reasons": raw_reasons.clone(),
            "manifest": { "status": "stale", "reasons": raw_reasons }
        });
        let mut full_val = val.clone();
        cap_reasons_value(&mut val, false);
        assert_eq!(val["reasons"].as_array().unwrap().len(), 20);
        assert_eq!(val["reasons_truncated"], json!(true));
        assert_eq!(val["total_reasons"], json!(25));
        assert_eq!(val["manifest"]["reasons"].as_array().unwrap().len(), 20);
        assert_eq!(val["manifest"]["reasons_truncated"], json!(true));
        assert_eq!(val["manifest"]["total_reasons"], json!(25));

        cap_reasons_value(&mut full_val, true);
        assert_eq!(full_val["reasons"].as_array().unwrap().len(), 25);
        assert!(full_val.get("reasons_truncated").is_none());

        assert!(matches!(
            parse_archify_args(&["status".into(), "--full".into(), "--json".into()]),
            Some(ArchifyArgs::Status { full: true, .. })
        ));
        assert!(matches!(
            parse_archify_args(&["verify".into(), "--document".into(), "d.md".into(), "--manifest".into(), "m.json".into(), "--full".into()]),
            Some(ArchifyArgs::Verify { full: true, .. })
        ));
        assert_eq!(
            verify_archify_docs(&tmp, &["scaffold".into(), "--from-spec".into(), "spec.md".into(), "--out".into(), "out.json".into()]),
            DELEGATE_EXIT
        );
        let _ = fs::remove_dir_all(&tmp);
    }
}
