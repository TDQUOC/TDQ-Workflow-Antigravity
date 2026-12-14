//! Submodule of `cli::team_cmd`.

use super::*;

fn collect_decl_keyword_idents(text: &str, out: &mut HashSet<String>) {
    static DECL_RE: OnceLock<Regex> = OnceLock::new();
    let re = re_slot(
        &DECL_RE,
        r"\b(?:fn|struct|impl|enum|trait|mod|type|function|class|interface|func)\s+([A-Za-z_$][A-Za-z0-9_$]*)",
    );
    for cap in re.captures_iter(text) {
        if let Some(m) = cap.get(1) {
            let s = m.as_str();
            if !matches!(s, "for" | "crate" | "super" | "self") {
                out.insert(s.to_string());
            }
        }
    }
}

pub(super) fn collect_contract_idents(text: &str, out: &mut HashSet<String>) {
    static CALL_RE: OnceLock<Regex> = OnceLock::new();
    let call_re = re_slot(&CALL_RE, r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(");
    for m in call_re.captures_iter(text) {
        if let Some(sym) = m.get(1) {
            out.insert(sym.as_str().to_string());
        }
    }
    collect_decl_keyword_idents(text, out);
    for cap in backtick_re().captures_iter(text) {
        let tok = cap[1].trim();
        let before_paren = tok.split('(').next().unwrap_or(tok).trim();
        let head = before_paren.split_whitespace().last().unwrap_or("");
        if !head.is_empty()
            && !head.contains('/')
            && !head.contains('\\')
            && head.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '.')
        {
            if let Some(leaf) = head.rsplit('.').next().filter(|s| !s.is_empty()) {
                out.insert(leaf.to_string());
            }
        }
    }
}

pub(crate) fn extract_task_mutated_symbols_from_lines(lines: &[String]) -> Option<HashSet<String>> {
    let mut has_decl = false;
    let mut out = HashSet::new();
    for line in lines.iter().skip(1) {
        let trim = line.trim().trim_start_matches('-').trim();
        let low = trim.to_ascii_lowercase();
        if low.starts_with("contract-delta:") {
            has_decl = true;
            let body = trim.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if !matches!(body.to_ascii_lowercase().as_str(), "" | "none" | "n/a" | "na" | "-" | "empty" | "không") {
                collect_contract_idents(body, &mut out);
            }
        } else if (low.starts_with("giao tiếp:") || low.starts_with("giao tiep:")) && low.contains("produces:") {
            if let Some(p_idx) = low.find("produces:") {
                let prod_slice = trim[p_idx + "produces:".len()..].split('|').next().unwrap_or("");
                has_decl = true;
                collect_contract_idents(prod_slice, &mut out);
            }
        }
    }
    if has_decl { Some(out) } else { None }
}

fn is_ts_js_ext(ext: &str) -> bool {
    matches!(ext, "ts" | "tsx" | "js" | "jsx" | "mjs" | "cjs" | "mts" | "cts")
}

fn path_ext_lower(path: &Path) -> String {
    path.extension()
        .and_then(|s| s.to_str())
        .map(|s| s.to_ascii_lowercase())
        .unwrap_or_default()
}

fn strip_slash_comments(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    let bytes = raw.as_bytes();
    let (mut i, mut in_blk) = (0usize, false);
    while i < bytes.len() {
        if in_blk {
            if bytes[i] == b'*' && bytes.get(i + 1) == Some(&b'/') {
                in_blk = false;
                i += 2;
            } else {
                if bytes[i] == b'\n' { out.push('\n'); }
                i += 1;
            }
            continue;
        }
        if bytes[i] == b'/' && bytes.get(i + 1) == Some(&b'/') {
            while i < bytes.len() && bytes[i] != b'\n' { i += 1; }
            continue;
        }
        if bytes[i] == b'/' && bytes.get(i + 1) == Some(&b'*') {
            in_blk = true;
            i += 2;
            continue;
        }
        let ch = raw[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn scan_alias_member_calls(raw: &str, aliases: &[String], sep: &str, out: &mut HashSet<String>) {
    for alias in aliases {
        let pat = format!(r"\b{}{}([A-Za-z_$][A-Za-z0-9_$]*)\b", regex::escape(alias), sep);
        if let Ok(re) = Regex::new(&pat) {
            for cap in re.captures_iter(raw) {
                if let Some(m) = cap.get(1) {
                    out.insert(m.as_str().to_string());
                }
            }
        }
    }
}

fn collect_py_import_lines(raw: &str, mod_names: &HashSet<String>, syms: &mut HashSet<String>) -> Vec<String> {
    let mut aliases = Vec::new();
    for line in raw.lines() {
        let code = line.split('#').next().unwrap_or("").trim();
        if let Some(rest) = code.strip_prefix("from ") {
            let Some((mod_part, imp_part)) = rest.split_once(" import ") else { continue };
            let mod_name = mod_part.trim();
            let top = mod_name.split('.').next().unwrap_or("");
            if mod_names.contains(mod_name) || mod_names.contains(top) {
                for item in imp_part.trim_matches(&['(', ')'][..]).split(',') {
                    let clean = item.split(" as ").next().unwrap_or("").trim();
                    if !clean.is_empty() { syms.insert(clean.to_string()); }
                }
            }
        } else if let Some(rest) = code.strip_prefix("import ") {
            for item in rest.split(',') {
                let mut parts = item.trim().split(" as ");
                let mod_name = parts.next().unwrap_or("").trim();
                let alias = parts.next().map(str::trim).filter(|s| !s.is_empty()).unwrap_or(mod_name);
                let top = mod_name.split('.').next().unwrap_or("");
                if !mod_name.is_empty() && (mod_names.contains(mod_name) || mod_names.contains(top)) {
                    aliases.push(alias.to_string());
                }
            }
        }
    }
    aliases
}

pub(crate) fn extract_py_imported_symbols_for_modules(file_path: &Path, mod_names: &HashSet<String>) -> HashSet<String> {
    let mut syms = HashSet::new();
    if mod_names.is_empty() || !file_path.is_file() || path_ext_lower(file_path) != "py" {
        return syms;
    }
    let Ok(raw) = fs::read_to_string(file_path) else {
        return syms;
    };
    let aliases = collect_py_import_lines(&raw, mod_names, &mut syms);
    scan_alias_member_calls(&raw, &aliases, r"\.", &mut syms);
    syms
}

fn collect_rust_use_items(prefix: &str, items_str: &str, aliases: &mut Vec<String>, syms: &mut HashSet<String>) {
    for raw_item in items_str.split(',') {
        let item = raw_item.trim();
        if item.is_empty() {
            continue;
        }
        if item == "*" {
            syms.insert("*".to_string());
            continue;
        }
        let (base, alias_opt) = item.split_once(" as ").map_or((item, None), |(b, a)| (b.trim(), Some(a.trim())));
        if base == "self" {
            let mod_leaf = prefix.rsplit("::").next().unwrap_or("");
            let use_name = alias_opt.filter(|s| !s.is_empty()).unwrap_or(mod_leaf);
            if !use_name.is_empty() { aliases.push(use_name.to_string()); }
        } else if let Some(head) = base.split("::").next().filter(|s| !s.is_empty()) {
            syms.insert(head.to_string());
        }
    }
}

fn rust_use_prefix_matches(prefix: &str, mod_names: &HashSet<String>) -> bool {
    let stripped = prefix.trim_start_matches("crate::").trim_start_matches("super::").trim_start_matches("self::");
    let leaf = stripped.rsplit("::").next().unwrap_or("");
    mod_names.contains(prefix) || mod_names.contains(stripped) || mod_names.contains(leaf)
}

fn collect_rust_use_stmt(stmt: &str, mod_names: &HashSet<String>, aliases: &mut Vec<String>, syms: &mut HashSet<String>) {
    let clean = stmt.strip_prefix("pub ").unwrap_or(stmt).trim();
    if let Some(mod_name) = clean.strip_prefix("mod ").map(str::trim).filter(|s| !s.is_empty()) {
        if mod_names.contains(mod_name) { aliases.push(mod_name.to_string()); }
        return;
    }
    let Some(rest) = clean.strip_prefix("use ").map(str::trim) else { return };
    if let Some((pre, grp)) = rest.split_once("::{") {
        if rust_use_prefix_matches(pre.trim(), mod_names) {
            collect_rust_use_items(pre.trim(), grp.trim_end_matches('}'), aliases, syms);
        }
        return;
    }
    let (path_only, alias_opt) = rest.split_once(" as ").map_or((rest, None), |(p, a)| (p.trim(), Some(a.trim())));
    if rust_use_prefix_matches(path_only, mod_names) {
        let leaf = path_only.rsplit("::").next().unwrap_or("");
        let al = alias_opt.filter(|s| !s.is_empty()).unwrap_or(leaf);
        if !al.is_empty() { aliases.push(al.to_string()); }
    } else if let Some((pre, leaf)) = path_only.rsplit_once("::") {
        if rust_use_prefix_matches(pre.trim(), mod_names) {
            syms.insert(if leaf == "*" { "*" } else { leaf.trim() }.to_string());
        }
    }
}

pub(super) fn extract_rust_imported_symbols(file_path: &Path, mod_names: &HashSet<String>) -> HashSet<String> {
    let mut syms = HashSet::new();
    let Ok(raw) = fs::read_to_string(file_path) else { return syms };
    let code = strip_slash_comments(&raw);
    let mut aliases = Vec::new();
    for stmt in code.split(';') {
        let joined: String = stmt.split_whitespace().collect::<Vec<_>>().join(" ");
        if joined.contains("use ") || joined.starts_with("mod ") || joined.starts_with("pub mod ") {
            collect_rust_use_stmt(&joined, mod_names, &mut aliases, &mut syms);
        }
    }
    scan_alias_member_calls(&code, &aliases, "::", &mut syms);
    let mods_vec: Vec<String> = mod_names.iter().filter(|m| !m.contains("::")).cloned().collect();
    scan_alias_member_calls(&code, &mods_vec, "::", &mut syms);
    syms
}

fn normalize_rel_import(importer_rel: &str, spec: &str) -> String {
    let base_dir = Path::new(importer_rel).parent().unwrap_or_else(|| Path::new(""));
    let joined = base_dir.join(spec.trim());
    let mut stack: Vec<String> = Vec::new();
    for comp in joined.components() {
        match comp {
            std::path::Component::CurDir => {}
            std::path::Component::ParentDir => { stack.pop(); }
            std::path::Component::Normal(s) => stack.push(s.to_string_lossy().into_owned()),
            _ => {}
        }
    }
    let out = stack.join("/");
    for ext in [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"] {
        if let Some(stem) = out.strip_suffix(ext) {
            return stem.strip_suffix("/index").unwrap_or(stem).to_string();
        }
    }
    out.strip_suffix("/index").unwrap_or(&out).to_string()
}

fn ts_spec_matches_peer(importer_rel: &str, spec: &str, peer_files: &[String], mod_names: &HashSet<String>) -> bool {
    let s = spec.trim();
    if s.starts_with('.') {
        let norm = normalize_rel_import(importer_rel, s);
        return peer_files.iter().any(|pf| file_to_module_names(pf).contains(&norm)) || mod_names.contains(&norm);
    }
    let stem = s.strip_suffix("/index").unwrap_or(s);
    mod_names.contains(s) || mod_names.contains(stem)
}

fn record_ts_named_specifiers(clause: &str, syms: &mut HashSet<String>, aliases: &mut Vec<String>) {
    static NS_RE: OnceLock<Regex> = OnceLock::new();
    static DEF_RE: OnceLock<Regex> = OnceLock::new();
    if let Some((_, inner)) = clause.split_once('{').and_then(|(_, r)| r.split_once('}')).map(|(i, _)| ("", i)) {
        for raw_item in inner.split(',') {
            let item = raw_item.trim().strip_prefix("type ").unwrap_or(raw_item.trim()).trim();
            let orig = item.split(" as ").next().and_then(|x| x.split(':').next()).unwrap_or("").trim();
            if !orig.is_empty() { syms.insert(orig.to_string()); }
        }
    }
    if let Some(cap) = re_slot(&NS_RE, r"\*\s+as\s+([A-Za-z_$][A-Za-z0-9_$]*)").captures(clause) {
        aliases.push(cap[1].to_string());
    }
    let head = clause.split('{').next().unwrap_or("").trim();
    if let Some(cap) = re_slot(&DEF_RE, r"^import\s+(?:type\s+)?([A-Za-z_$][A-Za-z0-9_$]*)$").captures(head.trim_end_matches(',').trim()) {
        syms.insert(cap[1].to_string());
        aliases.push(cap[1].to_string());
    }
}

fn collect_ts_imports(code: &str, importer_rel: &str, peer_files: &[String], mod_names: &HashSet<String>, syms: &mut HashSet<String>) -> Vec<String> {
    static ESM_RE: OnceLock<Regex> = OnceLock::new();
    static SIDE_RE: OnceLock<Regex> = OnceLock::new();
    static REQ_RE: OnceLock<Regex> = OnceLock::new();
    let mut aliases = Vec::new();
    for cap in re_slot(&ESM_RE, r#"(?s)\bimport\s+(.+?)\s+from\s+['"]([^'"]+)['"]"#).captures_iter(code) {
        if ts_spec_matches_peer(importer_rel, &cap[2], peer_files, mod_names) {
            record_ts_named_specifiers(&cap[1], syms, &mut aliases);
        }
    }
    for cap in re_slot(&SIDE_RE, r#"\bimport\s+['"]([^'"]+)['"]"#).captures_iter(code) {
        if ts_spec_matches_peer(importer_rel, &cap[1], peer_files, mod_names) { syms.insert("*".to_string()); }
    }
    for cap in re_slot(&REQ_RE, r#"(?:(?:const|let|var)\s+(\{[^}]+\}|[A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*)?\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)"#).captures_iter(code) {
        if !ts_spec_matches_peer(importer_rel, &cap[2], peer_files, mod_names) { continue; }
        match cap.get(1).map(|m| m.as_str().trim()) {
            Some(lhs) if lhs.starts_with('{') => record_ts_named_specifiers(lhs, syms, &mut aliases),
            Some(lhs) if !lhs.is_empty() => aliases.push(lhs.to_string()),
            _ => { syms.insert("*".to_string()); }
        }
    }
    aliases
}

pub(super) fn extract_ts_imported_symbols(project_root: &Path, importer_rel: &str, peer_files: &[String], mod_names: &HashSet<String>) -> HashSet<String> {
    let mut syms = HashSet::new();
    let Ok(raw) = fs::read_to_string(project_root.join(importer_rel)) else { return syms };
    let code = strip_slash_comments(&raw);
    let aliases = collect_ts_imports(&code, importer_rel, peer_files, mod_names, &mut syms);
    scan_alias_member_calls(&code, &aliases, r"\.", &mut syms);
    syms
}

fn go_pkg_dir_and_name(file_path: &Path, rel_path: &str) -> (String, String) {
    let dir = rel_path.replace('\\', "/").rsplit_once('/').map_or(String::new(), |(d, _)| d.to_string());
    let mut pkg = dir.rsplit('/').next().unwrap_or("").to_string();
    if let Ok(raw) = fs::read_to_string(file_path) {
        static PKG_RE: OnceLock<Regex> = OnceLock::new();
        if let Some(cap) = re_slot(&PKG_RE, r"(?m)^\s*package\s+([A-Za-z_][A-Za-z0-9_]*)\b").captures(&raw) {
            pkg = cap[1].to_string();
        }
    }
    (dir, pkg)
}

#[allow(dead_code)]
pub(super) fn extract_lang_declared_symbols(file_path: &Path) -> HashSet<String> {
    let Ok(raw) = fs::read_to_string(file_path) else { return HashSet::new() };
    let code = strip_slash_comments(&raw);
    let ext = path_ext_lower(file_path);
    let mut out = HashSet::new();
    if ext == "go" {
        static GO_FN: OnceLock<Regex> = OnceLock::new();
        static GO_TY: OnceLock<Regex> = OnceLock::new();
        for cap in re_slot(&GO_FN, r"(?m)^\s*func\s+(?:\([^)]*\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(").captures_iter(&code) {
            out.insert(cap[1].to_string());
        }
        for cap in re_slot(&GO_TY, r"(?m)^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\b").captures_iter(&code) {
            out.insert(cap[1].to_string());
        }
    } else if ext == "rs" {
        static RS_D: OnceLock<Regex> = OnceLock::new();
        for cap in re_slot(&RS_D, r#"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:extern\s+"[^"]*"\s+)?(?:fn|struct|enum|trait|type|mod)\s+([A-Za-z_][A-Za-z0-9_]*)"#).captures_iter(&code) {
            out.insert(cap[1].to_string());
        }
    } else if is_ts_js_ext(&ext) {
        static TS_D: OnceLock<Regex> = OnceLock::new();
        for cap in re_slot(&TS_D, r"(?m)^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:function\*?|class|interface|type|enum|const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)").captures_iter(&code) {
            out.insert(cap[1].to_string());
        }
    }
    out
}

fn go_import_matches_peer(imp_path: &str, peer_dirs: &HashSet<String>, mod_names: &HashSet<String>) -> bool {
    let tail = imp_path.rsplit('/').next().unwrap_or(imp_path);
    peer_dirs.iter().any(|d| !d.is_empty() && (imp_path == d || imp_path.ends_with(&format!("/{}", d))))
        || mod_names.contains(tail)
}

fn parse_go_imports(code: &str, peer_dirs: &HashSet<String>, mod_names: &HashSet<String>, syms: &mut HashSet<String>) -> Vec<String> {
    static GRP_RE: OnceLock<Regex> = OnceLock::new();
    static LINE_RE: OnceLock<Regex> = OnceLock::new();
    let mut aliases = Vec::new();
    let mut scan_block = |block: &str| {
        for cap in re_slot(&LINE_RE, r#"(?:([A-Za-z_.][A-Za-z0-9_]*)\s+)?"([^"]+)""#).captures_iter(block) {
            let imp_path = &cap[2];
            if !go_import_matches_peer(imp_path, peer_dirs, mod_names) { continue; }
            let al = cap.get(1).map(|m| m.as_str()).unwrap_or_else(|| imp_path.rsplit('/').next().unwrap_or(""));
            if al == "." { syms.insert("*".to_string()); } else if al != "_" && !al.is_empty() { aliases.push(al.to_string()); }
        }
    };
    for cap in re_slot(&GRP_RE, r"(?s)\bimport\s*\(([^)]*)\)").captures_iter(code) { scan_block(&cap[1]); }
    static SINGLE_RE: OnceLock<Regex> = OnceLock::new();
    for cap in re_slot(&SINGLE_RE, r#"(?m)^\s*import\s+([^\n(]+)"#).captures_iter(code) { scan_block(&cap[1]); }
    aliases
}

pub(super) fn extract_go_imported_symbols(project_root: &Path, importer_rel: &str, peer_files: &[String], mod_names: &HashSet<String>) -> HashSet<String> {
    let mut syms = HashSet::new();
    let importer_abs = project_root.join(importer_rel);
    let Ok(raw) = fs::read_to_string(&importer_abs) else { return syms };
    let code = strip_slash_comments(&raw);
    let (imp_dir, _) = go_pkg_dir_and_name(&importer_abs, importer_rel);
    let mut peer_dirs = HashSet::new();
    let mut ext_mods = mod_names.clone();
    for pf in peer_files {
        let (pdir, ppkg) = go_pkg_dir_and_name(&project_root.join(pf), pf);
        if pdir == imp_dir && !pdir.is_empty() {
            for decl in extract_lang_declared_symbols(&project_root.join(pf)) {
                if let Ok(re) = Regex::new(&format!(r"\b{}\b", regex::escape(&decl))) {
                    if re.is_match(&code) { syms.insert(decl); }
                }
            }
        }
        if !pdir.is_empty() { peer_dirs.insert(pdir); }
        if !ppkg.is_empty() { ext_mods.insert(ppkg); }
    }
    let aliases = parse_go_imports(&code, &peer_dirs, &ext_mods, &mut syms);
    scan_alias_member_calls(&code, &aliases, r"\.", &mut syms);
    syms
}

fn extract_any_imported_symbols(
    project_root: &Path,
    importer_rel: &str,
    peer_files: &[String],
    peer_mod_names: &HashSet<String>,
) -> HashSet<String> {
    let full = project_root.join(importer_rel);
    if !full.is_file() {
        return HashSet::new();
    }
    let ext = path_ext_lower(&full);
    if ext == "py" { return extract_py_imported_symbols_for_modules(&full, peer_mod_names); }
    if ext == "rs" { return extract_rust_imported_symbols(&full, peer_mod_names); }
    if is_ts_js_ext(&ext) { return extract_ts_imported_symbols(project_root, importer_rel, peer_files, peer_mod_names); }
    if ext == "go" { return extract_go_imported_symbols(project_root, importer_rel, peer_files, peer_mod_names); }
    HashSet::new()
}

pub(super) fn fmt_py_sorted_list<'a>(items: impl Iterator<Item = &'a str>) -> String {
    let mut sorted: Vec<&str> = items.collect();
    sorted.sort_unstable();
    sorted.dedup();
    let quoted: Vec<String> = sorted.into_iter().map(|s| format!("'{}'", s)).collect();
    format!("[{}]", quoted.join(", "))
}

pub(super) fn check_symbol_import_hit(
    importer_files: &[String],
    peer_files: &[String],
    peer_mod_names: &HashSet<String>,
    peer_syms: Option<&HashSet<String>>,
    project_root: &Path,
) -> Option<String> {
    if peer_mod_names.is_empty() {
        return None;
    }
    for f in importer_files {
        let imp = extract_any_imported_symbols(project_root, f, peer_files, peer_mod_names);
        if imp.is_empty() {
            continue;
        }
        if imp.contains("*") {
            return Some(format!("TCAS symbol collision: {} wildcard-imports peer module", f));
        }
        match peer_syms {
            None => {
                let list = fmt_py_sorted_list(imp.iter().map(String::as_str));
                return Some(format!("TCAS AST collision: {} imports {}", f, list));
            }
            Some(syms) => {
                let overlap: Vec<&str> = imp.intersection(syms).map(String::as_str).collect();
                if !overlap.is_empty() {
                    let list = fmt_py_sorted_list(overlap.into_iter());
                    return Some(format!("TCAS symbol collision: {} imports mutated symbol {}", f, list));
                }
            }
        }
    }
    None
}

pub(crate) fn symbol_tcas_collision(
    a_files: &[String],
    b_files: &[String],
    syms_a: Option<&HashSet<String>>,
    syms_b: Option<&HashSet<String>>,
    project_root: &Path,
    tcas_mode: &str,
) -> Option<String> {
    if tcas_mode.eq_ignore_ascii_case("import") {
        return detect_tcas_collision(a_files, b_files, project_root);
    }
    let a_set: HashSet<&str> = a_files.iter().map(String::as_str).collect();
    let direct: Vec<&str> = b_files.iter().map(String::as_str).filter(|f| a_set.contains(f)).collect();
    if !direct.is_empty() {
        return Some(format!("Direct file collision: {:?}", direct));
    }
    let mod_a: HashSet<String> = a_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    let mod_b: HashSet<String> = b_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    if let Some(hit) = check_symbol_import_hit(b_files, a_files, &mod_a, syms_a, project_root) {
        return Some(hit);
    }
    check_symbol_import_hit(a_files, b_files, &mod_b, syms_b, project_root)
}

pub(super) fn detect_tcas_collision_tasks(a: &Task, b: &Task, project_root: &Path, tcas_mode: &str) -> Option<String> {
    let syms_a = extract_task_mutated_symbols_from_lines(&a.text);
    let syms_b = extract_task_mutated_symbols_from_lines(&b.text);
    symbol_tcas_collision(&a.vung_file, &b.vung_file, syms_a.as_ref(), syms_b.as_ref(), project_root, tcas_mode)
}

pub(super) fn file_to_module_names(rel_path: &str) -> HashSet<String> {
    let p = rel_path.replace('\\', "/");
    let mut names = HashSet::new();
    let ext = p.rsplit_once('.').map(|(_, e)| e.to_ascii_lowercase()).unwrap_or_default();
    let no_ext = p.rsplit_once('.').map(|(s, _)| s).unwrap_or(&p);
    let parts: Vec<&str> = no_ext.split('/').filter(|s| !s.is_empty()).collect();
    if parts.is_empty() { return names; }
    if ext == "py" {
        if let Some(last) = parts.last() { names.insert((*last).to_string()); }
        for i in 0..parts.len() { names.insert(parts[i..].join(".")); }
    } else if ext == "rs" {
        let trim_end = if parts.len() > 1 && matches!(*parts.last().unwrap(), "mod" | "lib" | "main") { parts.len() - 1 } else { parts.len() };
        let sub = &parts[..trim_end];
        if let Some(last) = sub.last() { names.insert((*last).to_string()); }
        for i in 0..sub.len() {
            let joined = sub[i..].join("::");
            names.insert(joined.clone());
            names.insert(format!("crate::{}", joined));
        }
    } else if is_ts_js_ext(&ext) {
        let trim_end = if parts.len() > 1 && *parts.last().unwrap() == "index" { parts.len() - 1 } else { parts.len() };
        let sub = &parts[..trim_end];
        if let Some(last) = sub.last() { names.insert((*last).to_string()); }
        for i in 0..sub.len() { names.insert(sub[i..].join("/")); }
    } else if ext == "go" && parts.len() >= 2 {
        let dir = &parts[..parts.len() - 1];
        if let Some(last) = dir.last() { names.insert((*last).to_string()); }
        for i in 0..dir.len() { names.insert(dir[i..].join("/")); }
    }
    names
}

pub(super) fn extract_py_imports(file_path: &Path) -> HashSet<String> {
    if !file_path.is_file() || path_ext_lower(file_path) != "py" {
        return HashSet::new();
    }
    let Ok(raw) = fs::read_to_string(file_path) else {
        return HashSet::new();
    };
    let mut imports = HashSet::new();
    for line in raw.lines() {
        let code = line.split('#').next().unwrap_or("").trim();
        if let Some(rest) = code.strip_prefix("import ") {
            for item in rest.split(',') {
                let mod_name = item.split_whitespace().next().unwrap_or("");
                if let Some(top) = mod_name.split('.').next().filter(|s| !s.is_empty()) {
                    imports.insert(top.to_string());
                    imports.insert(mod_name.to_string());
                }
            }
        } else if let Some(rest) = code.strip_prefix("from ") {
            if let Some(mod_name) = rest.split_whitespace().next().filter(|s| !s.is_empty() && !s.starts_with('.')) {
                if let Some(top) = mod_name.split('.').next() {
                    imports.insert(top.to_string());
                    imports.insert(mod_name.to_string());
                }
            }
        }
    }
    imports
}

pub(super) fn detect_tcas_collision(a_files: &[String], b_files: &[String], project_root: &Path) -> Option<String> {
    let a_set: HashSet<&str> = a_files.iter().map(String::as_str).collect();
    let direct: Vec<&str> = b_files.iter().map(String::as_str).filter(|f| a_set.contains(f)).collect();
    if !direct.is_empty() {
        return Some(format!("Direct file collision: {:?}", direct));
    }
    let mod_a: HashSet<String> = a_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    let mod_b: HashSet<String> = b_files.iter().flat_map(|f| file_to_module_names(f)).collect();
    for fb in b_files {
        let imp = extract_py_imports(&project_root.join(fb));
        if imp.intersection(&mod_a).next().is_some()
            || !extract_any_imported_symbols(project_root, fb, a_files, &mod_a).is_empty()
        {
            return Some(format!("TCAS AST collision: {}", fb));
        }
    }
    for fa in a_files {
        let imp = extract_py_imports(&project_root.join(fa));
        if imp.intersection(&mod_b).next().is_some()
            || !extract_any_imported_symbols(project_root, fa, b_files, &mod_b).is_empty()
        {
            return Some(format!("TCAS AST collision: {}", fa));
        }
    }
    None
}

