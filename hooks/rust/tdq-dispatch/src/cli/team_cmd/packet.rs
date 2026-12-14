//! Submodule of `cli::team_cmd`.

use super::*;

#[allow(clippy::too_many_arguments)]
// ---------------------------------------------------------------------------
// Packet, Mini-Spec, Symbol-Spans, Escalation
// ---------------------------------------------------------------------------

#[derive(Debug, Clone)]
pub(crate) struct CodeNode {
    pub name: String,
    pub qual: String,
    pub start: usize,
    pub end: usize,
    pub sig: String,
    pub top: bool,
    pub is_cls: bool,
}

type PyScopeEntry = (usize, String, bool, Option<usize>);

#[derive(Default)]
pub(super) struct PyScanState {
    pub(super) nodes: Vec<CodeNode>,
    pub(super) assigns: HashSet<String>,
    pub(super) stack: Vec<PyScopeEntry>,
    pub(super) in_triple: Option<&'static str>,
    pub(super) deco_line: Option<(usize, usize)>,
    pub(super) deco_depth: isize,
    pub(super) expr_depth: isize,
    pub(super) expr_quote: Option<char>,
    pub(super) expr_esc: bool,
    pub(super) last_code: usize,
    pub(super) skip_until: usize,
}

pub(super) fn py_decl_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^(?:async\s+def|def|class)\s+([A-Za-z_][A-Za-z0-9_]*)\b")
}

pub(super) fn py_assign_re() -> &'static Regex {
    static RE: OnceLock<Regex> = OnceLock::new();
    re_slot(&RE, r"^([A-Za-z_][A-Za-z0-9_]*)\s*(?::[^=]+)?=(.*)$")
}

pub(crate) fn scan_py_triple_quote(line: &str, in_triple: &mut Option<&'static str>) -> bool {
    let (mut i, bytes) = (0usize, line.as_bytes());
    while i < bytes.len() {
        if let Some(tq) = *in_triple {
            if bytes[i..].starts_with(tq.as_bytes()) {
                *in_triple = None;
                i += 3;
            } else if bytes[i] == b'\\' && i + 1 < bytes.len() {
                i += 2;
            } else {
                i += 1;
            }
            continue;
        }
        if bytes[i] == b'#' { break; }
        if bytes[i..].starts_with(b"\"\"\"") { *in_triple = Some("\"\"\""); i += 3; continue; }
        if bytes[i..].starts_with(b"'''") { *in_triple = Some("'''"); i += 3; continue; }
        if matches!(bytes[i], b'\'' | b'"') {
            let q = bytes[i];
            i += 1;
            while i < bytes.len() {
                if bytes[i] == b'\\' && i + 1 < bytes.len() { i += 2; }
                else if bytes[i] == q { i += 1; break; }
                else { i += 1; }
            }
            continue;
        }
        i += 1;
    }
    in_triple.is_some()
}

pub(super) fn scan_py_bracket_delta(line: &str, quote: &mut Option<char>, esc: &mut bool) -> isize {
    let mut delta = 0isize;
    for ch in line.chars() {
        if *esc { *esc = false; continue; }
        if ch == '\\' && quote.is_some() { *esc = true; continue; }
        if let Some(q) = *quote { if ch == q { *quote = None; } continue; }
        if matches!(ch, '\'' | '"') { *quote = Some(ch); continue; }
        if ch == '#' { break; }
        if matches!(ch, '(' | '[' | '{') { delta += 1; }
        else if matches!(ch, ')' | ']' | '}') { delta -= 1; }
    }
    if !line.trim_end().ends_with('\\') { *quote = None; *esc = false; }
    delta
}

pub(super) fn parse_py_header(lines: &[&str], start_idx: usize) -> Option<(String, usize, bool)> {
    let (mut parts, mut depth, mut quote, mut esc) = (Vec::new(), 0isize, None::<char>, false);
    for (off, line) in lines[start_idx..].iter().enumerate() {
        let mut code_end = line.len();
        for (bidx, ch) in line.char_indices() {
            if esc { esc = false; continue; }
            if ch == '\\' && quote.is_some() { esc = true; continue; }
            if let Some(q) = quote { if ch == q { quote = None; } continue; }
            if matches!(ch, '\'' | '"') { quote = Some(ch); continue; }
            if ch == '#' { code_end = bidx; break; }
            match ch {
                '(' | '[' | '{' => depth += 1,
                ')' | ']' | '}' => { depth -= 1; if depth < 0 { return None; } }
                ':' if depth == 0 => {
                    parts.push(line[..=bidx].trim().to_string());
                    let tail = line[bidx + 1..].trim();
                    let inline_body = !tail.is_empty() && !tail.starts_with('#');
                    let sig = parts.join(" ").split_whitespace().collect::<Vec<_>>().join(" ");
                    return Some((sig.replace("( ", "(").replace(" )", ")"), start_idx + off, inline_body));
                }
                _ => {}
            }
        }
        parts.push(line[..code_end].trim().to_string());
    }
    None
}

pub(super) fn extract_py_assign_name(trimmed: &str) -> Option<String> {
    const KW: &[&str] = &["return", "assert", "raise", "if", "elif", "while", "for", "with", "import", "from", "yield", "del", "global", "nonlocal"];
    let cap = py_assign_re().captures(trimmed)?;
    let name = &cap[1];
    if cap[2].starts_with('=') || KW.contains(&name) {
        return None;
    }
    Some(name.to_string())
}

pub(super) fn close_py_stack(stack: &mut Vec<PyScopeEntry>, nodes: &mut [CodeNode], indent_limit: usize, end_line: usize) {
    while stack.last().is_some_and(|(ind, _, _, _)| *ind >= indent_limit) {
        if let Some((_, _, _, Some(n_idx))) = stack.pop() {
            nodes[n_idx].end = end_line.max(nodes[n_idx].start);
        }
    }
}

pub(super) fn handle_py_decl_line(lines: &[&str], idx: usize, raw: &str, trimmed: &str, st: &mut PyScanState) -> Result<bool, ()> {
    let Some(cap) = py_decl_re().captures(trimmed) else { return Ok(false); };
    let Some((sig, hdr_end, inline_body)) = parse_py_header(lines, idx) else { return Err(()); };
    let (indent, is_cls, name) = (line_indent(raw), trimmed.starts_with("class "), cap[1].to_string());
    close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code.max(1));
    let start = st.deco_line.filter(|(di, _)| *di == indent).map_or(idx + 1, |(_, l)| l);
    st.deco_line = None;
    st.deco_depth = 0;
    let qual = st.stack.last().map(|(_, q, _, _)| format!("{}.{}", q, name)).unwrap_or_else(|| name.clone());
    let in_fn = st.stack.iter().any(|(_, _, c, _)| !*c);
    let node_opt = if in_fn {
        None
    } else {
        let n_idx = st.nodes.len();
        st.nodes.push(CodeNode { name, qual: qual.clone(), start, end: hdr_end + 1, sig, top: st.stack.is_empty(), is_cls });
        Some(n_idx)
    };
    if !inline_body {
        st.stack.push((indent, qual, is_cls, node_opt));
    }
    st.last_code = hdr_end + 1;
    st.skip_until = hdr_end + 1;
    Ok(true)
}

pub(crate) fn parse_py_nodes_and_assigns(lines: &[&str]) -> (Vec<CodeNode>, HashSet<String>) {
    let mut st = PyScanState { last_code: 1, ..Default::default() };
    for (idx, raw) in lines.iter().enumerate() {
        let lineno = idx + 1;
        let was_triple = st.in_triple.is_some();
        let still_triple = scan_py_triple_quote(raw, &mut st.in_triple);
        if was_triple || still_triple {
            if lineno > st.skip_until { st.last_code = lineno; }
            continue;
        }
        if lineno <= st.skip_until { continue; }
        let trimmed = raw.trim();
        if trimmed.is_empty() || trimmed.starts_with('#') { continue; }
        let indent = line_indent(raw);
        if st.deco_depth > 0 {
            st.deco_depth = (st.deco_depth + scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc)).max(0);
            st.last_code = lineno;
            continue;
        }
        if st.expr_depth == 0 && trimmed.starts_with('@') {
            close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code);
            if st.deco_line.is_none_or(|(di, _)| di != indent) { st.deco_line = Some((indent, lineno)); }
            st.deco_depth = scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc).max(0);
            st.last_code = lineno;
            continue;
        }
        if st.expr_depth == 0 {
            match handle_py_decl_line(lines, idx, raw, trimmed, &mut st) {
                Ok(true) => continue,
                Err(()) => return (Vec::new(), HashSet::new()),
                Ok(false) => {}
            }
        }
        st.deco_line = None;
        if st.expr_depth == 0 { close_py_stack(&mut st.stack, &mut st.nodes, indent, st.last_code); }
        if indent == 0 && st.stack.is_empty() && st.expr_depth == 0 {
            if let Some(aname) = extract_py_assign_name(trimmed) { st.assigns.insert(aname); }
        }
        st.expr_depth = (st.expr_depth + scan_py_bracket_delta(trimmed, &mut st.expr_quote, &mut st.expr_esc)).max(0);
        st.last_code = lineno;
    }
    close_py_stack(&mut st.stack, &mut st.nodes, 0, st.last_code);
    (st.nodes, st.assigns)
}

pub(crate) fn parse_py_nodes(lines: &[&str]) -> Vec<CodeNode> {
    parse_py_nodes_and_assigns(lines).0
}

pub(super) fn find_brace_end(lines: &[&str], start_idx: usize) -> usize {
    let (mut depth, mut seen) = (0i32, false);
    let limit = lines.len().min(start_idx + MAX_PACKET_SPAN_LINES + 5);
    for (idx, text) in lines.iter().enumerate().take(limit).skip(start_idx) {
        let opens = text.matches('{').count() as i32;
        let closes = text.matches('}').count() as i32;
        if opens > 0 { seen = true; }
        depth += opens - closes;
        if seen && depth <= 0 { return idx + 1; }
        if !seen && (idx > start_idx || text.contains(';')) && idx - start_idx >= 3 {
            return idx + 1;
        }
    }
    lines.len().min(start_idx + 1)
}

pub(super) fn parse_non_py_nodes(lines: &[&str]) -> Vec<CodeNode> {
    let mut nodes = Vec::new();
    for (idx, raw) in lines.iter().enumerate() {
        let Some(cap) = non_py_decl_re().captures(raw) else { continue };
        let Some(name) = cap.get(1).or_else(|| cap.get(2)).map(|m| m.as_str().to_string()) else { continue };
        let start = idx + 1;
        let end = find_brace_end(lines, idx).max(start);
        let sig = raw.split_whitespace().collect::<Vec<_>>().join(" ");
        let top = !raw.starts_with([' ', '\t']);
        nodes.push(CodeNode { name: name.clone(), qual: name, start, end, sig, top, is_cls: false });
    }
    nodes
}

pub(super) fn select_spans(nodes: &[CodeNode], total: usize, cands: &[String], hints: &[(usize, usize)]) -> Vec<(Option<String>, usize, usize)> {
    let mut matched: Vec<&CodeNode> = nodes
        .iter()
        .filter(|n| cands.contains(&n.name) || cands.contains(&n.qual))
        .collect();
    if matched.is_empty() && !hints.is_empty() {
        let hits: Vec<&CodeNode> = nodes
            .iter()
            .filter(|n| hints.iter().any(|&(hs, he)| !(n.end < hs || n.start > he)))
            .collect();
        let non_cls: Vec<&CodeNode> = hits.iter().copied().filter(|n| !n.is_cls).collect();
        matched = if non_cls.is_empty() { hits } else { non_cls };
    }
    if matched.is_empty() {
        matched = nodes.iter().filter(|n| n.top).take(3).collect();
    }
    let mut spans = Vec::new();
    let mut seen = HashSet::new();
    for n in matched {
        if seen.insert((n.start, n.end)) {
            spans.push((Some(n.qual.clone()), n.start, n.end));
        }
    }
    if spans.is_empty() { vec![(None, 1, total.max(1))] } else { spans }
}

pub(super) fn build_span_entry(
    rel_norm: &str,
    lines: &[&str],
    total: usize,
    sym: Option<String>,
    start: usize,
    end: usize,
    force_rx: bool,
) -> Value {
    if force_rx || end.saturating_sub(start) + 1 > MAX_PACKET_SPAN_LINES {
        return json!({
            "path": rel_norm, "symbol": sym, "start_line": start, "end_line": end,
            "mode": "read-exact", "directive": format!("READ-EXACT: {}:{}-{}", rel_norm, start, end),
        });
    }
    let ctx_start = start.saturating_sub(PACKET_BOUNDARY_LINES).max(1);
    let ctx_end = (end + PACKET_BOUNDARY_LINES).min(total);
    let snippet: Vec<String> = (ctx_start..=ctx_end)
        .filter_map(|ln| lines.get(ln - 1).map(|txt| format!("{:4}: {}", ln, txt)))
        .collect();
    json!({
        "path": rel_norm, "symbol": sym, "start_line": start, "end_line": end,
        "ctx_start": ctx_start, "ctx_end": ctx_end, "mode": "inline", "content": snippet.join("\n"),
    })
}

pub(super) fn render_target_spans(project: &Path, task: &Task) -> Vec<Value> {
    let mut cands = Vec::new();
    let mut hints = Vec::new();
    for line in &task.text {
        for cap in backtick_ident_re().captures_iter(line) {
            let clean = cap[1].trim_end_matches("()");
            if !clean.is_empty() && !cands.contains(&clean.to_string()) { cands.push(clean.to_string()); }
            if let Some((_, tail)) = clean.rsplit_once('.') {
                if !tail.is_empty() && !cands.contains(&tail.to_string()) { cands.push(tail.to_string()); }
            }
        }
        for cap in line_hint_re().captures_iter(line) {
            if let Ok(s) = cap[1].parse::<usize>() {
                let e = cap.get(2).and_then(|m| m.as_str().parse::<usize>().ok()).unwrap_or(s);
                hints.push((s, e));
            }
        }
    }
    let mut entries = Vec::new();
    for (idx, rel_path) in task.vung_file.iter().enumerate() {
        let rel_norm = rel_path.replace('\\', "/");
        let abs = if Path::new(rel_path).is_absolute() { PathBuf::from(rel_path) } else { project.join(rel_path) };
        let Ok(raw) = fs::read(&abs) else {
            entries.push(json!({"path": rel_norm, "symbol": Value::Null, "start_line": 0, "end_line": 0, "mode": "new-file", "content": ""}));
            continue;
        };
        let txt = String::from_utf8_lossy(&raw);
        let lines: Vec<&str> = txt.lines().collect();
        let total = lines.len().max(1);
        let spans = if abs.extension().and_then(|e| e.to_str()) == Some("py") {
            select_spans(&parse_py_nodes(&lines), total, &cands, &hints)
        } else if matches!(abs.extension().and_then(|e| e.to_str()), Some("ts" | "tsx" | "js" | "jsx" | "rs" | "ps1")) {
            select_spans(&parse_non_py_nodes(&lines), total, &cands, &hints)
        } else {
            vec![(None, 1, total)]
        };
        for (sym, s, e) in spans {
            entries.push(build_span_entry(&rel_norm, &lines, total, sym, s, e, idx >= MAX_PACKET_INLINE_FILES));
        }
    }
    entries
}

pub(super) fn extract_ref_signatures(project: &Path, task: &Task) -> Vec<Value> {
    let mut results = Vec::new();
    for rel_path in &task.tham_chieu {
        let rel_norm = rel_path.replace('\\', "/");
        let abs = if Path::new(rel_path).is_absolute() { PathBuf::from(rel_path) } else { project.join(rel_path) };
        let wanted: HashSet<&str> = task.tham_chieu_syms.get(rel_path).into_iter().flatten().map(String::as_str).collect();
        let Ok(raw) = fs::read(&abs) else {
            results.push(json!({"path": rel_norm, "signatures": ["(file not found)"]}));
            continue;
        };
        let txt = String::from_utf8_lossy(&raw);
        let lines: Vec<&str> = txt.lines().collect();
        let nodes = if abs.extension().and_then(|e| e.to_str()) == Some("py") {
            parse_py_nodes(&lines)
        } else {
            parse_non_py_nodes(&lines)
        };
        let mut sigs: Vec<String> = if !wanted.is_empty() {
            nodes
                .iter()
                .filter(|n| wanted.contains(n.name.as_str()) || wanted.contains(n.qual.as_str()) || wanted.iter().any(|w| n.qual.ends_with(&format!(".{}", w))))
                .map(|n| n.sig.clone())
                .take(5)
                .collect()
        } else {
            Vec::new()
        };
        if sigs.is_empty() {
            sigs = nodes.iter().filter(|n| n.top).map(|n| n.sig.clone()).take(5).collect();
        }
        if sigs.is_empty() { sigs.push("(no signature found)".to_string()); }
        results.push(json!({"path": rel_norm, "signatures": sigs}));
    }
    results
}

pub(super) fn read_kien_truc_invariants(project: &Path, task: &Task) -> Vec<String> {
    let path = project.join("docs").join("kien-truc.md");
    let Ok(raw) = fs::read(&path) else { return Vec::new(); };
    let txt = String::from_utf8_lossy(&raw);
    let (mut in_sec, mut sec_b, mut all_b, mut cur) = (false, Vec::<String>::new(), Vec::<String>::new(), false);
    for raw_line in txt.lines() {
        let st = raw_line.trim();
        if st.starts_with("## ") {
            let low = st.to_lowercase();
            in_sec = low.starts_with("## luật gọi") || low.starts_with("## invariants");
            cur = false;
        } else if let Some(b) = st.strip_prefix("- ") {
            all_b.push(b.trim().to_string());
            if in_sec { sec_b.push(b.trim().to_string()); }
            cur = true;
        } else if cur && !st.is_empty() && raw_line.starts_with([' ', '\t']) {
            if let Some(last) = all_b.last_mut() { *last = format!("{} {}", last, st); }
            if in_sec { if let Some(last) = sec_b.last_mut() { *last = format!("{} {}", last, st); } }
        } else {
            cur = false;
        }
    }
    let bullets = if sec_b.is_empty() { all_b } else { sec_b };
    let mut tokens = HashSet::new();
    for rel in task.vung_file.iter().chain(&task.sinh_ra).chain(&task.tham_chieu) {
        let norm = rel.replace('\\', "/");
        if let Some((first, _)) = norm.split_once('/') { tokens.insert(format!("{}/", first)); }
        if let Some(last) = norm.rsplit('/').next() { tokens.insert(last.to_string()); }
    }
    let mut scored: Vec<(isize, usize, String)> = bullets
        .into_iter()
        .enumerate()
        .map(|(i, b)| (-(tokens.iter().filter(|t| !t.is_empty() && b.contains(t.as_str())).count() as isize), i, b))
        .collect();
    scored.sort_by_key(|a| (a.0, a.1));
    scored.into_iter().take(3).map(|x| x.2).collect()
}

pub(super) fn split_req_giu_nguyen(req_part: &str) -> (String, String) {
    let low = req_part.to_lowercase();
    for sep in ["ngoài phạm vi:", "giữ nguyên:"] {
        if let Some(byte_idx) = low.find(sep) {
            if let Some((left, right)) = req_part.split_at_checked(byte_idx) {
                let tail = right.split_once(':').map(|x| x.1.trim()).unwrap_or("");
                return (left.trim_end_matches([' ', '·']).trim().to_string(), tail.to_string());
            }
        }
    }
    (req_part.to_string(), String::new())
}

pub(super) fn extract_mini_spec(task: &Task) -> Value {
    let (mut req, mut giu, mut ears, mut ca_goc) = (String::new(), String::new(), String::new(), String::new());
    let (mut logic_lines, mut in_logic) = (Vec::new(), false);
    for line in task.text.iter().skip(1) {
        let raw_s = line.trim();
        let body = raw_s.strip_prefix("- ").map(str::trim).unwrap_or(raw_s);
        let low = body.to_lowercase();
        if low.starts_with("req:") {
            in_logic = false;
            let (r, g) = split_req_giu_nguyen(body[4..].trim());
            req = r;
            if !g.is_empty() { giu = g; }
        } else if low.starts_with("ngoài phạm vi:") || low.starts_with("giữ nguyên:") {
            in_logic = false;
            giu = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if low.starts_with("tiêu chí chấp nhận") || low.starts_with("ears:") {
            in_logic = false;
            ears = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if low.starts_with("logic cốt lõi:") {
            in_logic = true;
            let val = body.split_once(':').map(|x| x.1.trim()).unwrap_or("");
            if !val.is_empty() { logic_lines.push(val.to_string()); }
        } else if low.starts_with("ca góc hiểm") {
            in_logic = false;
            ca_goc = body.split_once(':').map(|x| x.1.trim()).unwrap_or("").to_string();
        } else if raw_s.starts_with("- ") || MINI_SPEC_OTHER_KEYS.iter().any(|k| low.starts_with(k)) {
            in_logic = false;
        } else if in_logic && !body.is_empty() {
            logic_lines.push(body.to_string());
        }
    }
    let vung = if task.vung_file.is_empty() { "(none declared)".to_string() } else { task.vung_file.join(", ") };
    let ranh_gioi = [giu.as_str(), &format!("Chỉ sửa {}", vung)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join("; ");
    let cmd = lay_lenh_test(task).unwrap_or_else(|| "(none declared)".to_string());
    let tu_kiem = [ca_goc.as_str(), &format!("Test: {}", cmd)].into_iter().filter(|s| !s.is_empty()).collect::<Vec<_>>().join("; ");
    json!({"req": req, "giu_nguyen": giu, "ears": ears, "logic": logic_lines.join(" "), "ca_goc": ca_goc, "ranh_gioi": ranh_gioi, "tu_kiem": tu_kiem})
}

pub(super) fn suggest_escalation(project: &Path, slug: &str, task_id: &str) -> Value {
    let board = blackboard_read_val(project, slug);
    let failures: Vec<&Value> = board
        .get("entries")
        .and_then(Value::as_array)
        .into_iter()
        .flatten()
        .filter(|e| {
            e.get("task_id").and_then(Value::as_str).is_some_and(|t| t.eq_ignore_ascii_case(task_id))
                && matches!(e.get("status").and_then(Value::as_str).map(str::to_lowercase).as_deref(), Some("failed" | "blocked"))
        })
        .collect();
    let cfg_path = project.join("docs").join("tdq").join("config.json");
    let cfg: Value = fs::read_to_string(cfg_path).ok().and_then(|s| serde_json::from_str(&s).ok()).unwrap_or_else(|| json!({}));
    let threshold = cfg.pointer("/agents/auto_escalate_retries").and_then(Value::as_u64).filter(|&v| v > 0).unwrap_or(2) as usize;
    if failures.len() < threshold {
        return Value::Null;
    }
    let last_err = failures.last().and_then(|e| {
        e.get("error").and_then(Value::as_str).filter(|s| !s.is_empty())
            .or_else(|| e.get("summary").and_then(Value::as_str))
    }).unwrap_or("");
    let bump = failures.len() + 1 - threshold;
    let tier = (2 + bump).min(4);
    let model = match tier {
        2 => "gemini-4-hydrogen-xhigh",
        3 => "gemini-4-neon-xhigh",
        _ => "gemini-4-carbon-high",
    };
    json!({
        "task_id": task_id, "failures": failures.len(), "threshold": threshold,
        "recommended_agent": "tdq-implementer", "recommended_tier": tier,
        "recommended_model": model, "last_error": last_err,
    })
}

pub(super) fn packet_wave_info(task: &Task, tasks: &[Task], ban_do: Option<&Value>) -> String {
    if let Some(tmap) = ban_do.and_then(|b| b.get("tasks")).and_then(Value::as_object) {
        if let Some(rec) = tmap.get(&task.ma) {
            let my_dot = rec.get("dot").and_then(Value::as_u64).unwrap_or(1);
            let max_dot = tmap.values().filter_map(|v| v.get("dot").and_then(Value::as_u64)).max().unwrap_or(1);
            let peers: Vec<&str> = tmap
                .iter()
                .filter(|(ma, v)| *ma != &task.ma && v.get("dot").and_then(Value::as_u64) == Some(my_dot) && v.get("quyet_dinh").and_then(Value::as_str) == Some("giao"))
                .map(|(ma, _)| ma.as_str())
                .take(4)
                .collect();
            let peer_txt = if peers.is_empty() { "sequential".to_string() } else { format!("parallel with {}", peers.join(", ")) };
            return format!("wave {}/{} · {}", my_dot, max_dot, peer_txt);
        }
    }
    let dots = chia_dot(tasks, Path::new("."), "symbol");
    let my_dot = dots.get(&task.ma).copied().unwrap_or(1);
    let max_dot = dots.values().copied().max().unwrap_or(1);
    let peers: Vec<&str> = tasks.iter().filter(|t| t.ma != task.ma && dots.get(&t.ma).copied() == Some(my_dot)).map(|t| t.ma.as_str()).take(4).collect();
    let peer_txt = if peers.is_empty() { "sequential".to_string() } else { format!("parallel with {}", peers.join(", ")) };
    format!("wave {}/{} · {}", my_dot, max_dot, peer_txt)
}

pub(super) fn ms_str(v: &Value) -> &str {
    v.as_str().filter(|x| !x.is_empty()).unwrap_or("(none)")
}

pub(super) fn format_packet_md(payload: &Value) -> String {
    let pf = &payload["prompt_fields"];
    let ms = &payload["mini_spec"];
    let mut lines = vec![
        format!("TASK: {}", pf["TASK"].as_str().unwrap_or("")),
        format!("CỤM: {}", pf["CỤM"].as_str().unwrap_or("")),
        format!("BASE: {}", pf["BASE"].as_str().unwrap_or("")),
        format!("WORKTREE: {}", pf["WORKTREE"].as_str().unwrap_or("")),
        format!("VÙNG FILE: {}", pf["VÙNG FILE"].as_str().unwrap_or("")),
        format!("TEST: {}", pf["TEST"].as_str().unwrap_or("")),
        format!("TRẢ VỀ: {}", pf["TRẢ VỀ"].as_str().unwrap_or("")),
        String::new(), "## Mini-Spec".to_string(),
        format!("- Req: {}", ms_str(&ms["req"])),
        format!("- GIỮ NGUYÊN: {}", ms_str(&ms["giu_nguyen"])),
        format!("- EARS: {}", ms_str(&ms["ears"])),
        format!("- Logic cốt lõi: {}", ms_str(&ms["logic"])),
        format!("- RANH GIỚI: {}", ms_str(&ms["ranh_gioi"])),
        format!("- TỰ KIỂM: {}", ms_str(&ms["tu_kiem"])),
        String::new(), "## Symbol-Spans".to_string(),
    ];
    append_packet_sections(&mut lines, payload);
    lines.join("\n")
}

pub(super) fn append_packet_sections(lines: &mut Vec<String>, payload: &Value) {
    for sp in payload["symbol_spans"].as_array().into_iter().flatten() {
        match sp["mode"].as_str().unwrap_or("") {
            "read-exact" => lines.push(format!("- {}", sp["directive"].as_str().unwrap_or(""))),
            "new-file" => lines.push(format!("- [NEW FILE] `{}`", sp["path"].as_str().unwrap_or(""))),
            _ => {
                let p = sp["path"].as_str().unwrap_or("");
                let lbl = match sp["symbol"].as_str() {
                    Some(sym) => format!("`{}` :: `{}`", p, sym),
                    None => format!("`{}`", p),
                };
                lines.push(format!("### {} (L{}-L{}, ctx L{}-L{})", lbl, sp["start_line"], sp["end_line"], sp["ctx_start"], sp["ctx_end"]));
                lines.extend(["```".to_string(), sp["content"].as_str().unwrap_or("").to_string(), "```".to_string()]);
            }
        }
    }
    if let Some(refs) = payload["reference_signatures"].as_array().filter(|a| !a.is_empty()) {
        lines.extend([String::new(), "## Reference Signatures".to_string()]);
        for r in refs {
            let p = r["path"].as_str().unwrap_or("");
            for sig in r["signatures"].as_array().into_iter().flatten().filter_map(Value::as_str) {
                lines.push(format!("- `{}`: `{}`", p, sig));
            }
        }
    }
    if let Some(invs) = payload["invariants"].as_array().filter(|a| !a.is_empty()) {
        lines.extend([String::new(), "## Architecture Invariants (docs/kien-truc.md)".to_string()]);
        for inv in invs.iter().filter_map(Value::as_str) {
            lines.push(format!("- {}", inv));
        }
    }
    let fails = payload["blackboard_failures"].as_array().map(Vec::as_slice).unwrap_or(&[]);
    let esc = &payload["escalation_hint"];
    if !fails.is_empty() || !esc.is_null() {
        lines.extend([String::new(), "## Blackboard".to_string()]);
        for f in fails {
            let msg = f["error"].as_str().filter(|s| !s.is_empty()).or_else(|| f["summary"].as_str()).unwrap_or("");
            lines.push(format!("- [{}] {}: {}", f["timestamp"].as_str().unwrap_or(""), f["role"].as_str().unwrap_or(""), msg));
        }
        if !esc.is_null() {
            lines.push(format!("- ESCALATE: {}/{} fails -> use {} ({})", esc["failures"], esc["threshold"], esc["recommended_agent"].as_str().unwrap_or(""), esc["recommended_model"].as_str().unwrap_or("")));
        }
    }
}

pub(super) fn cmd_packet(project: &Path, task_arg: &str, plan_opt: Option<&str>, format: &str) -> Result<i32, String> {
    let state = read_state_fail_open(project);
    let (slug, plan_path, ban_do) = if let Some(p_arg) = plan_opt {
        let p = if Path::new(p_arg).is_absolute() { PathBuf::from(p_arg) } else { project.join(p_arg) };
        if !p.is_file() { return Err(format!("Plan not found: {}", p.display())); }
        let plan_slug = p.file_stem().and_then(|s| s.to_str()).unwrap_or("default").to_string();
        let slug = match (state.get("plan_file").and_then(Value::as_str), state.get("active_request").and_then(Value::as_str)) {
            (Some(rs), Some(ar)) if !rs.is_empty() && !ar.is_empty() => {
                let abs_s = if Path::new(rs).is_absolute() { PathBuf::from(rs) } else { project.join(rs) };
                if canon_or_abs(&abs_s) == canon_or_abs(&p) { ar.to_string() } else { plan_slug }
            }
            _ => plan_slug,
        };
        let bd = fs::read_to_string(duong_ban_do(project, &slug)).ok().and_then(|s| serde_json::from_str(&s).ok());
        (slug, p, bd)
    } else {
        load_context(project, false)?
    };
    let tasks = doc_plan(&plan_path)?;
    if tasks.is_empty() { return Err(format!("The plan holds no readable task: {}", plan_path.display())); }
    let task = tasks.iter().find(|t| t.ma == task_arg).or_else(|| tasks.iter().find(|t| t.ma.eq_ignore_ascii_case(task_arg)))
        .ok_or_else(|| format!("Task {} not found in plan: {}", task_arg, plan_path.display()))?;
    let payload = build_packet_payload(project, &slug, task, &tasks, ban_do.as_ref())?;
    log_team(&format!("packet {} → files={} refs={} format={}", task.ma, task.vung_file.len(), task.tham_chieu.len(), format));
    if format == "json" {
        println!("{}", serde_json::to_string_pretty(&payload).map_err(|e| e.to_string())?);
    } else {
        println!("{}", format_packet_md(&payload));
    }
    Ok(0)
}

pub(super) fn build_packet_payload(
    project: &Path,
    slug: &str,
    task: &Task,
    tasks: &[Task],
    ban_do: Option<&Value>,
) -> Result<Value, String> {
    let wt_dir = if task.worktree_required {
        active_worktree_dir(project, slug, &task.ma)?.to_string_lossy().into_owned()
    } else {
        "(no_worktree — root cwd, write ONLY artifact shards)".to_string()
    };
    let base_branch = integration_branch(project, slug)?;
    let files_str = if task.vung_file.is_empty() { "(none declared)".to_string() } else { task.vung_file.join(", ") };
    let board = blackboard_read_val(project, slug);
    let mut fails: Vec<Value> = board["entries"]
        .as_array()
        .into_iter()
        .flatten()
        .filter(|e| {
            e["task_id"].as_str().is_some_and(|t| t.eq_ignore_ascii_case(&task.ma))
                && matches!(e["status"].as_str().map(str::to_lowercase).as_deref(), Some("failed" | "blocked"))
        })
        .cloned()
        .collect();
    if fails.len() > 3 { fails = fails.split_off(fails.len() - 3); }
    Ok(json!({
        "task_id": task.ma, "worktree_required": task.worktree_required,
        "prompt_fields": {
            "TASK": format!("{} — {}", task.ma, task.text.first().map(String::as_str).unwrap_or("")),
            "CỤM": packet_wave_info(task, tasks, ban_do),
            "BASE": base_branch, "WORKTREE": wt_dir,
            "VÙNG FILE": format!("{} — DO NOT edit files outside this list", files_str),
            "TEST": lay_lenh_test(task).unwrap_or_else(|| "(none declared)".to_string()),
            "TRẢ VỀ": "exact 7-line format (TASK/STATUS/FILES/TEST/BRANCH/MERGE-READY/TICK-READY/NOTES, <= 1,500 chars)",
        },
        "mini_spec": extract_mini_spec(task),
        "blackboard_failures": fails,
        "escalation_hint": suggest_escalation(project, slug, &task.ma),
        "vung_file": task.vung_file, "tham_chieu": task.tham_chieu, "sinh_ra": task.sinh_ra,
        "symbol_spans": render_target_spans(project, task),
        "reference_signatures": extract_ref_signatures(project, task),
        "invariants": read_kien_truc_invariants(project, task),
    }))
}

