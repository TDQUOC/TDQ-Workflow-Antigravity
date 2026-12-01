//! Rust CLI implementation for `tdq archify verify|status` (`tdq_archify.py` + `archify_artifacts.py`).

use crate::cli::{cli_log, DELEGATE_EXIT};
use crate::lock::atomic_write_file;
use ignore::WalkBuilder;
use regex::Regex;
use serde_json::{json, Map, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, HashMap};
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
    ".claude",
    "target",
    ".pytest_cache",
    ".ruff_cache",
];
const VALID_EVIDENCE_KINDS: &[&str] = &["planned", "working-tree", "committed", "partial"];

#[derive(Debug)]
enum ArchifyArgs {
    Status {
        project: Option<String>,
        manifest: Option<String>,
    },
    Verify {
        document: String,
        manifest: String,
        project: Option<String>,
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

fn hash_file(path: &Path) -> Result<String, String> {
    let bytes = fs::read(path).map_err(|e| format!("{}: {}", path.display(), e))?;
    Ok(sha256_hex(&bytes))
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
    if parts.iter().any(|p| EXCLUDED_DIRS.contains(p)) {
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
        .join(format!("archify-{}.json", &key[..16]))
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
        if EXCLUDED_DIRS.contains(&name) {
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

fn add_explicit_source(
    raw: &str,
    canon_root: &Path,
    root_cmp: &str,
    cache: &mut HashCache,
    out: &mut BTreeMap<String, String>,
) -> Result<(), String> {
    if !raw.starts_with('/') && !raw.contains('\\') && !raw.contains("..") && out.contains_key(raw) {
        return Ok(());
    }
    let pb = Path::new(raw);
    let candidate = if pb.is_absolute() {
        resolve_clean(pb)
    } else {
        lexical_abs(&canon_root.join(pb))
    };
    if !is_within(&candidate, canon_root) {
        return Err(format!("Invalid source_paths in manifest: Path escapes project root: {}", raw));
    }
    let is_sym = candidate
        .symlink_metadata()
        .is_ok_and(|m| m.file_type().is_symlink());
    let resolved = resolve_clean(&candidate);
    if is_sym && !is_within(&resolved, canon_root) {
        return Ok(());
    }
    if !resolved.exists() {
        return Ok(());
    }
    if resolved.is_file() {
        let Some(rel) = fast_rel_posix(&resolved, canon_root, root_cmp) else {
            return Err(format!("Invalid source_paths in manifest: {}", raw));
        };
        let digest = hash_file_cached(&resolved, &rel, None, cache)
            .map_err(|e| format!("Unreadable source file {}: {}", resolved.display(), e))?;
        out.insert(rel, digest);
    } else if resolved.is_dir() {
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
            for p in paths {
                add_explicit_source(p, canon_root, root_cmp, cache, &mut map)?;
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

fn check_single_child_file(
    art_parent: &Path,
    art_parent_cmp: &str,
    rel_child: &str,
    exp_val: &Value,
    canon_root: &Path,
    root_cmp: &str,
    cache: &mut HashCache,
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
    let child_abs = resolve_under(art_parent, rel_child);
    if !is_within_precomputed(&child_abs, art_parent_cmp) || !is_within_precomputed(&child_abs, root_cmp) {
        return (Some(format!("Child file {} escapes artifact directory", rel_child)), None);
    }
    if !child_abs.is_file() {
        return (None, Some(format!("Child file missing: {}", rel_child)));
    }
    let res = match fast_rel_posix(&child_abs, canon_root, root_cmp) {
        Some(rel) => hash_file_cached(&child_abs, &rel, None, cache),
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
    let (mut inv, mut stale) = (Vec::new(), Vec::new());
    for (rel_child, exp_val) in cf_map {
        let (i_err, s_err) = check_single_child_file(&art_parent, &art_parent_cmp, rel_child, exp_val, canon_root, root_cmp, cache);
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

fn collect_manifest_issues(
    project_root: &Path,
    data: &Map<String, Value>,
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
    let canon_root = resolve_clean(project_root);
    let root_cmp = norm_cmp_path(&canon_root);
    let mut cache = load_hash_cache(&canon_root);
    let (art_p, _) = extract_part_path_digest(data, "artifact");
    let (ic, sc) = check_child_files(&canon_root, &root_cmp, art_p, data, &mut cache);
    inv.extend(ic);
    stale.extend(sc);
    let (isrc, ssrc) = check_source_files(&canon_root, &root_cmp, data, &mut cache);
    inv.extend(isrc);
    stale.extend(ssrc);
    save_hash_cache(&cache);
    (inv, stale)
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
    let (inv, stale) = collect_manifest_issues(project_root, data);
    let status = if !inv.is_empty() { "invalid" } else if !stale.is_empty() { "stale" } else { "current" };
    let reasons: Vec<String> = if !inv.is_empty() {
        inv.into_iter().chain(stale).collect()
    } else {
        stale
    };
    cli_log("archify", &format!("checked manifest status={} reasons={}", status, reasons.len()));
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

fn check_bundle_child_tampering(man_path: &Path) -> Result<(Vec<String>, bool), String> {
    let raw = fs::read_to_string(man_path).map_err(|e| e.to_string())?;
    let val: Value = serde_json::from_str(&raw).map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    let mut had_err = false;
    let bundle_dir = man_path.parent().unwrap_or_else(|| Path::new("."));
    if let Some(cf) = val.get("child_files").and_then(Value::as_object) {
        for (child_name, exp_v) in cf {
            let Some(exp_hash) = exp_v.as_str() else {
                had_err = true;
                continue;
            };
            let child_file = bundle_dir.join(child_name);
            if !child_file.is_file() {
                out.push(format!("Child file missing: {}", child_name));
            } else if let Ok(curr) = hash_file(&child_file) {
                if !curr.eq_ignore_ascii_case(exp_hash) {
                    out.push(format!("Child file tampered: {}", child_name));
                }
            }
        }
    }
    Ok((out, had_err))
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
    let res = check_manifest(project_root, &manifest_path);
    let mut status_val = res.get("status").and_then(Value::as_str).unwrap_or("invalid").to_string();
    let mut reasons: Vec<String> = res
        .get("reasons")
        .and_then(Value::as_array)
        .map(|arr| arr.iter().filter_map(Value::as_str).map(String::from).collect())
        .unwrap_or_default();
    match check_bundle_child_tampering(&manifest_path) {
        Ok((tamper, _)) if !tamper.is_empty() => {
            reasons.extend(tamper);
            if status_val == "current" {
                status_val = "stale".to_string();
            }
        }
        Err(e) => {
            reasons.push(format!("Error reading manifest child files: {}", e));
            status_val = "invalid".to_string();
        }
        _ => {}
    }
    let man_rel = rel_posix(&manifest_path, project_root)
        .unwrap_or_else(|| manifest_path.to_string_lossy().replace('\\', "/"));
    json!({
        "status": status_val,
        "reasons": reasons,
        "manifest_path": man_rel,
    })
}

fn verify_document_and_manifest(doc_arg: &str, man_arg: &str, project_root: &Path) -> Value {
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
    if let Ok((tamper, _)) = check_bundle_child_tampering(&man_path) {
        reasons.extend(tamper);
    }
    let status_val = if b_status == "invalid" || m_status == "invalid" {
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

fn parse_archify_args(args: &[String]) -> Option<ArchifyArgs> {
    if args.is_empty() || args.iter().any(|a| a == "-h" || a == "--help") {
        return None;
    }
    let sub = args[0].as_str();
    if sub != "status" && sub != "verify" {
        return None;
    }
    let (mut project, mut manifest, mut document) = (None, None, None);
    let mut i = 1usize;
    while i < args.len() {
        if args[i] == "--json" {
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
        return Some(ArchifyArgs::Status { project, manifest });
    }
    Some(ArchifyArgs::Verify {
        document: document?,
        manifest: manifest?,
        project,
    })
}

/// Execute `tdq archify verify|status`, delegating HTML render/sync-master with exit `20`.
pub fn verify_archify_docs(default_root: &Path, args: &[String]) -> i32 {
    let Some(parsed) = parse_archify_args(args) else {
        return DELEGATE_EXIT;
    };
    let res = match parsed {
        ArchifyArgs::Status { project, manifest } => {
            let root = project
                .as_deref()
                .map(|p| resolve_clean(Path::new(p)))
                .unwrap_or_else(|| resolve_clean(default_root));
            check_master_status(&root, manifest.as_deref())
        }
        ArchifyArgs::Verify {
            document,
            manifest,
            project,
        } => {
            let root = project
                .as_deref()
                .map(|p| resolve_clean(Path::new(p)))
                .unwrap_or_else(|| resolve_clean(default_root));
            verify_document_and_manifest(&document, &manifest, &root)
        }
    };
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
}
