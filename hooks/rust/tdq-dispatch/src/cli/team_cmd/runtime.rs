//! Submodule of `cli::team_cmd`.

use super::*;

// ---------------------------------------------------------------------------
// validate-handoff
// ---------------------------------------------------------------------------

pub(super) fn parse_bool_flag(raw: &str) -> Option<bool> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "yes" | "true" | "1" | "co" | "ready" => Some(true),
        "no" | "false" | "0" | "khong" | "none" => Some(false),
        _ => None,
    }
}

pub(super) fn normalize_handoff_map(mut data: Map<String, Value>) -> Map<String, Value> {
    if !data.contains_key("files") {
        if let Some(mf) = data.remove("modified_files") { data.insert("files".to_string(), mf); }
    }
    if !data.contains_key("notes") {
        if let Some(sm) = data.remove("summary") { data.insert("notes".to_string(), sm); }
    }
    if !data.contains_key("test_result") {
        let cmd = data.remove("test_command").and_then(|v| v.as_str().map(str::to_string)).unwrap_or_default();
        let verdict = data.get("test_verdict").and_then(Value::as_str).unwrap_or("").trim().to_string();
        if !cmd.trim().is_empty() || !verdict.is_empty() {
            let joined = format!("{} -> {}", cmd.trim(), verdict).trim_matches([' ', '-', '>']).to_string();
            data.insert("test_result".to_string(), Value::String(joined));
        }
    }
    if let Some(st) = data.get("status").and_then(Value::as_str).map(|s| s.trim().to_lowercase()) {
        data.insert("status".to_string(), Value::String(st));
    }
    data
}

pub(super) fn apply_handoff_kv(out: &mut Map<String, Value>, key: &str, val: &str) {
    let k = key.trim().to_ascii_uppercase().replace('_', "-");
    let v = val.trim();
    match k.as_str() {
        "TASK" | "TASK-ID" => { out.insert("task_id".to_string(), json!(v)); }
        "STATUS" => { out.insert("status".to_string(), json!(v.to_lowercase())); }
        "FILES" => {
            let items: Vec<&str> = v.split(',').map(str::trim).filter(|s| !s.is_empty()).collect();
            let arr = if items == ["(none)"] { Vec::new() } else { items.into_iter().map(|s| json!(s)).collect() };
            out.insert("files".to_string(), Value::Array(arr));
        }
        "TEST" | "TEST-RESULT" => { out.insert("test_result".to_string(), json!(v)); }
        "BRANCH" => {
            let mut segs = v.split('|').map(str::trim);
            if let Some(b) = segs.next() { out.insert("branch".to_string(), json!(b)); }
            for seg in segs {
                if let Some((sk, sv)) = seg.split_once(':') { apply_handoff_kv(out, sk, sv); }
            }
        }
        "MERGE-READY" => { out.insert("merge_ready".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "TICK-READY" => { out.insert("tick_ready".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "WORKTREE-REQUIRED" => { out.insert("worktree_required".to_string(), parse_bool_flag(v).map(Value::Bool).unwrap_or_else(|| json!(v))); }
        "NOTES" => { out.insert("notes".to_string(), json!(v)); }
        "BLOCKER" => { out.insert("blocker".to_string(), json!(v)); }
        "ROLE" | "MODEL" | "EFFORT" => { out.insert(k.to_lowercase(), json!(v)); }
        _ => {}
    }
}

pub(super) fn parse_handoff_from_text(raw: &str) -> Map<String, Value> {
    if raw.trim().is_empty() { return Map::new(); }
    static JSON_FENCE_RE: OnceLock<Regex> = OnceLock::new();
    let fence_re = re_slot(&JSON_FENCE_RE, r"(?s)```(?:json)?\s*(\{.*?\})\s*```");
    let mut cands = Vec::new();
    if let Some(cap) = fence_re.captures(raw) { cands.push(cap[1].to_string()); }
    cands.push(raw.trim().to_string());
    for blob in cands {
        if blob.starts_with('{') {
            if let Ok(Value::Object(obj)) = serde_json::from_str::<Value>(&blob) {
                return normalize_handoff_map(obj);
            }
        }
    }
    let mut out = Map::new();
    let mut last_key = String::new();
    for line in raw.lines() {
        if let Some((k_raw, val)) = line.split_once(':') {
            let k = k_raw.trim().to_ascii_uppercase().replace('_', "-");
            if matches!(k.as_str(), "TASK" | "TASK-ID" | "STATUS" | "FILES" | "TEST" | "TEST-RESULT" | "BRANCH" | "MERGE-READY" | "TICK-READY" | "WORKTREE-REQUIRED" | "NOTES" | "BLOCKER" | "ROLE" | "MODEL" | "EFFORT") {
                last_key = k.clone();
                apply_handoff_kv(&mut out, &k, val);
                continue;
            }
        }
        if last_key == "NOTES" && !line.trim().is_empty() {
            let prev = out.get("notes").and_then(Value::as_str).unwrap_or("");
            let merged = format!("{}\n{}", prev, line.trim()).trim().to_string();
            out.insert("notes".to_string(), Value::String(merged));
        }
    }
    out
}

pub(super) fn validate_handoff_map(payload: &Map<String, Value>) -> Vec<String> {
    let required = ["task_id", "status", "files", "test_result", "branch", "merge_ready", "tick_ready", "notes"];
    let allowed_props = ["task_id", "status", "files", "test_result", "branch", "merge_ready", "tick_ready", "notes", "test_verdict", "blocker", "role", "model", "effort", "elapsed_s", "worktree_required"];
    let mut errs: Vec<String> = required.iter().filter(|k| !payload.contains_key(**k)).map(|k| format!("missing required field: {}", k)).collect();
    for k in payload.keys() {
        if !allowed_props.contains(&k.as_str()) { errs.push(format!("unknown field: {}", k)); }
    }
    for (k, non_empty) in [("task_id", true), ("status", true), ("test_result", true), ("branch", false), ("notes", false), ("blocker", false), ("role", false), ("model", false), ("effort", false)] {
        if let Some(v) = payload.get(k) {
            let ok = v.as_str().is_some_and(|s| !non_empty || !s.trim().is_empty());
            if !ok { errs.push(if non_empty { format!("field '{}' must be a non-empty string", k) } else { format!("field '{}' must be a string", k) }); }
        }
    }
    if let Some(f) = payload.get("files") {
        if !f.as_array().is_some_and(|a| a.iter().all(Value::is_string)) { errs.push("field 'files' must be a list of strings".to_string()); }
    }
    for bk in ["merge_ready", "tick_ready", "worktree_required"] {
        if let Some(v) = payload.get(bk) { if !v.is_boolean() { errs.push(format!("field '{}' must be a boolean", bk)); } }
    }
    if let Some(ev) = payload.get("elapsed_s") {
        if !ev.as_f64().is_some_and(|n| n >= 0.0) { errs.push("field 'elapsed_s' must be a non-negative number".to_string()); }
    }
    if let Some(st) = payload.get("status").and_then(Value::as_str) {
        if !matches!(st, "done" | "completed" | "failed" | "blocked") { errs.push(format!("invalid status '{}'; allowed: blocked, completed, done, failed", st)); }
    }
    if let Some(n) = payload.get("notes").and_then(Value::as_str) { if n.chars().count() > HANDOFF_MAX_NOTES { errs.push(format!("notes length {} exceeds maxLength {}", n.chars().count(), HANDOFF_MAX_NOTES)); } }
    if let Some(b) = payload.get("blocker").and_then(Value::as_str) { if b.chars().count() > 500 { errs.push(format!("blocker length {} exceeds maxLength 500", b.chars().count())); } }
    errs
}

fn read_handoff_raw_source(file_opt: Option<&str>, text_opt: Option<&str>) -> Result<String, (i32, String)> {
    if let Some(fp) = file_opt {
        if !Path::new(fp).is_file() {
            return Err((1, format!("Handoff file not found: {}", fp)));
        }
        let bytes = fs::read(fp).map_err(|e| (1, format!("Cannot read handoff file {}: {}", fp, e)))?;
        return Ok(String::from_utf8_lossy(&bytes).into_owned());
    }
    if let Some(txt) = text_opt {
        return Ok(txt.to_string());
    }
    let bytes = read_stdin_bounded(MAX_STDIN_BYTES, DEFAULT_STDIN_TIMEOUT_MS, false)
        .map_err(|e| (EXIT_STDIN_TIMEOUT, format!("Handoff stdin read failed closed: {}", e)))?;
    Ok(String::from_utf8_lossy(&bytes).into_owned())
}

pub(super) fn cmd_validate_handoff(file_opt: Option<&str>, text_opt: Option<&str>, json_out: bool) -> Result<i32, String> {
    let raw = match read_handoff_raw_source(file_opt, text_opt) {
        Ok(s) => s,
        Err((1, msg)) => return Err(msg),
        Err((code, msg)) => {
            eprintln!("{}", msg);
            return Ok(code);
        }
    };
    let payload = parse_handoff_from_text(&raw);
    let errs = validate_handoff_map(&payload);
    let ok = errs.is_empty();
    if json_out {
        println!("{}", serde_json::to_string_pretty(&json!({"ok": ok, "errors": errs, "payload": Value::Object(payload)})).map_err(|e| e.to_string())?);
    } else if ok {
        println!("VALID handoff for {} ({})", payload.get("task_id").and_then(Value::as_str).unwrap_or(""), payload.get("status").and_then(Value::as_str).unwrap_or(""));
    } else {
        for e in &errs { eprintln!("INVALID handoff: {}", e); }
    }
    Ok(if ok { 0 } else { 1 })
}

// ---------------------------------------------------------------------------
// Blackboard & Evidence
// ---------------------------------------------------------------------------

pub(super) fn active_slug_or_default(project: &Path, slug: Option<&str>) -> String {
    if let Some(s) = slug.filter(|s| !s.is_empty()) {
        return s.to_string();
    }
    read_state_fail_open(project)
        .get("active_request")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .unwrap_or("default")
        .to_string()
}

pub(super) fn blackboard_path(project: &Path, slug: &str) -> PathBuf {
    project.join(".tdq-runtime").join("blackboard").join(format!("{}.json", slug))
}

pub(super) fn blackboard_read_val(project: &Path, slug: &str) -> Value {
    let path = blackboard_path(project, slug);
    if !path.is_file() {
        return json!({"slug": slug, "entries": [], "updated_at": ""});
    }
    match fs::read_to_string(&path).ok().and_then(|s| serde_json::from_str::<Value>(&s).ok()) {
        Some(v) if v.is_object() && v.get("entries").is_some_and(Value::is_array) => v,
        _ => {
            log_team(&format!("WARN invalid blackboard format in {}", path.display()));
            json!({"slug": slug, "entries": [], "updated_at": "", "corrupt": true})
        }
    }
}

fn blackboard_record(project: &Path, slug: &str, flags: &HashMap<String, String>) -> Result<i32, String> {
    let task = flags.get("task").filter(|s| !s.is_empty()).ok_or_else(|| "blackboard record requires --task and --status".to_string())?;
    let status = flags.get("status").filter(|s| !s.is_empty()).ok_or_else(|| "blackboard record requires --task and --status".to_string())?;
    let ts = worktree_registry::now_iso_naive();
    let entry = json!({
        "task_id": task, "role": flags.get("role").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("unknown"),
        "status": status,
        "summary": flags.get("summary").map(|s| s.chars().take(500).collect::<String>()).unwrap_or_default(),
        "error": flags.get("error").map(|s| s.chars().take(500).collect::<String>()).unwrap_or_default(),
        "root_cause": "", "files": [],
        "model": flags.get("model").cloned().unwrap_or_default(), "test_command": "", "timestamp": ts,
    });
    let path = blackboard_path(project, slug);
    let _guard = acquire_sidecar_lock(&path, Duration::from_millis(5000))?;
    let mut board = blackboard_read_val(project, slug);
    if let Some(obj) = board.as_object_mut() {
        obj.remove("corrupt");
        if let Some(a) = obj.entry("entries").or_insert_with(|| json!([])).as_array_mut() {
            a.push(entry.clone());
        }
        obj.insert("updated_at".to_string(), json!(ts));
    }
    let body = format!("{}\n", serde_json::to_string_pretty(&board).map_err(|e| e.to_string())?);
    atomic_write_file(&path, body.as_bytes()).map_err(|e| e.to_string())?;
    log_team(&format!("blackboard record slug={} task={} status={}", slug, task, status));
    println!("{}", serde_json::to_string_pretty(&entry).map_err(|e| e.to_string())?);
    Ok(0)
}

fn blackboard_read_out(project: &Path, slug: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let mut board = blackboard_read_val(project, slug);
    if let Some(t) = flags.get("task").filter(|s| !s.is_empty()) {
        if let Some(arr) = board.get_mut("entries").and_then(Value::as_array_mut) {
            arr.retain(|e| e.get("task_id").and_then(Value::as_str).is_some_and(|v| v.eq_ignore_ascii_case(t)));
        }
    }
    if json_out {
        println!("{}", serde_json::to_string_pretty(&board).map_err(|e| e.to_string())?);
    } else {
        let entries = board["entries"].as_array().map(Vec::as_slice).unwrap_or(&[]);
        println!("Blackboard {}: {} entry(ies)", slug, entries.len());
        for e in entries {
            let msg = e["error"].as_str().filter(|s| !s.is_empty()).or_else(|| e["summary"].as_str()).unwrap_or("");
            println!("- {} [{}] ({}): {}", e["task_id"].as_str().unwrap_or(""), e["status"].as_str().unwrap_or(""), e["role"].as_str().unwrap_or(""), msg);
        }
    }
    Ok(0)
}

pub(super) fn cmd_blackboard(project: &Path, action: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let slug = active_slug_or_default(project, flags.get("slug").map(String::as_str));
    if action == "record" {
        return blackboard_record(project, &slug, flags);
    }
    if action == "clear" {
        let path = blackboard_path(project, &slug);
        if path.is_file() { let _ = fs::remove_file(&path); }
        println!("Cleared blackboard: {}", path.display());
        return Ok(0);
    }
    blackboard_read_out(project, &slug, flags, json_out)
}

pub(super) fn evidence_dir(project: &Path, slug: &str) -> Result<PathBuf, String> {
    let clean = slug.trim();
    let ok = !clean.is_empty() && !clean.contains("..") && clean.chars().all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-'));
    if !ok { return Err(format!("Invalid request slug for evidence store: {:?}", slug)); }
    Ok(project.join("docs").join("tdq").join("artifacts").join(clean))
}

pub(super) fn read_text_arg(inline: Option<&str>, file_opt: Option<&str>, label: &str) -> Result<String, String> {
    if let Some(fp) = file_opt.filter(|s| !s.is_empty()) {
        if !Path::new(fp).is_file() { return Err(format!("{} file not found: {}", label, fp)); }
        return Ok(String::from_utf8_lossy(&fs::read(fp).map_err(|e| e.to_string())?).trim().to_string());
    }
    Ok(inline.unwrap_or("").trim().to_string())
}

pub(super) fn read_jsonl_rows(path: &Path) -> Result<Vec<Value>, String> {
    if !path.is_file() { return Ok(Vec::new()); }
    let txt = String::from_utf8_lossy(&fs::read(path).map_err(|e| e.to_string())?).into_owned();
    let mut rows = Vec::new();
    for line in txt.lines() {
        let s = line.trim();
        if !s.is_empty() { rows.push(serde_json::from_str::<Value>(s).map_err(|e| e.to_string())?); }
    }
    Ok(rows)
}

pub(super) fn md_cell(v: &Value) -> String {
    v.as_str().unwrap_or("").replace('|', "\\|").replace(['\r', '\n'], " ").trim().to_string()
}

pub(super) fn evidence_render_to(project: &Path, slug: &str, out_opt: Option<&str>, lock_first: bool) -> Result<PathBuf, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let ev_path = ev_dir.join("evidence.jsonl");
    let md_path = out_opt.map(PathBuf::from).unwrap_or_else(|| ev_dir.join("evidence-log.md"));
    let rows = if lock_first {
        let _g = acquire_sidecar_lock(&ev_path, Duration::from_millis(5000))?;
        read_jsonl_rows(&ev_path)?
    } else {
        read_jsonl_rows(&ev_path)?
    };
    let mut ordered = rows;
    ordered.sort_by(|a, b| {
        (a["shard"].as_str().unwrap_or(""), a["id"].as_str().unwrap_or(""))
            .cmp(&(b["shard"].as_str().unwrap_or(""), b["id"].as_str().unwrap_or("")))
    });
    let mut lines = vec![
        format!("# Evidence Log — {}", slug), String::new(),
        "| # | ID | Shard | Claim | Source | Confidence |".to_string(),
        "|---|---|---|---|---|---|".to_string(),
    ];
    for (i, r) in ordered.iter().enumerate() {
        let sh = md_cell(&r["shard"]);
        lines.push(format!(
            "| {} | `{}` | `{}` | {} | `{}` | `{}` |",
            i + 1, r["id"].as_str().unwrap_or(""), if sh.is_empty() { "-" } else { &sh },
            md_cell(&r["claim"]), md_cell(&r["source"]), md_cell(&r["confidence"])
        ));
    }
    let body = format!("{}\n", lines.join("\n"));
    atomic_write_file(&md_path, body.as_bytes()).map_err(|e| e.to_string())?;
    log_team(&format!("evidence render slug={} rows={}", slug, ordered.len()));
    Ok(md_path)
}

pub(super) fn evidence_add_action(project: &Path, slug: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let claim = read_text_arg(flags.get("claim").map(String::as_str), flags.get("claim-file").map(String::as_str), "--claim-file")?;
    let excerpt = read_text_arg(flags.get("excerpt").map(String::as_str), flags.get("excerpt-file").map(String::as_str), "--excerpt-file")?;
    let source = flags.get("source").map(|s| s.trim()).unwrap_or("");
    if claim.is_empty() || source.is_empty() {
        return Err("evidence add requires non-empty claim (--claim/--claim-file) and --source".to_string());
    }
    let shard: String = flags.get("shard").map(|s| s.trim()).unwrap_or("").chars().map(|c| if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '-') { c } else { '_' }).collect();
    let target = ev_dir.join(if shard.is_empty() { "evidence.jsonl".to_string() } else { format!("{}.ev.jsonl", shard) });
    fs::create_dir_all(&ev_dir).map_err(|e| e.to_string())?;
    let digest = format!("{:x}", Sha256::digest(format!("{}|{}|{}", shard, source, claim).as_bytes()))[..12].to_string();
    let row = json!({
        "id": digest, "ts": worktree_registry::now_iso_naive(), "shard": shard,
        "role": flags.get("role").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("unknown"),
        "claim": claim, "source": source, "excerpt": excerpt,
        "confidence": flags.get("confidence").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("medium"),
        "status": flags.get("status").filter(|s| !s.is_empty()).map(String::as_str).unwrap_or("confirmed"),
    });
    {
        let _g = acquire_sidecar_lock(&target, Duration::from_millis(5000))?;
        let mut f = OpenOptions::new().create(true).append(true).open(&target).map_err(|e| e.to_string())?;
        writeln!(f, "{}", serde_json::to_string(&row).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
        f.flush().map_err(|e| e.to_string())?;
    }
    log_team(&format!("evidence add slug={} shard={} id={}", slug, if shard.is_empty() { "main" } else { &shard }, digest));
    println!("{}", if json_out { serde_json::to_string(&row).unwrap_or_default() } else { format!("Evidence added: {}", digest) });
    Ok(0)
}

pub(super) fn evidence_merge_action(project: &Path, slug: &str, json_out: bool) -> Result<i32, String> {
    let ev_dir = evidence_dir(project, slug)?;
    let ev_path = ev_dir.join("evidence.jsonl");
    fs::create_dir_all(&ev_dir).map_err(|e| e.to_string())?;
    let (merged, shard_cnt) = {
        let _g = acquire_sidecar_lock(&ev_path, Duration::from_millis(5000))?;
        let mut shards: Vec<PathBuf> = fs::read_dir(&ev_dir).map_err(|e| e.to_string())?.flatten().map(|e| e.path())
            .filter(|p| p.file_name().and_then(|s| s.to_str()).is_some_and(|n| n.ends_with(".ev.jsonl"))).collect();
        shards.sort();
        let mut seen = HashSet::new();
        let mut merged = Vec::new();
        for src in std::iter::once(ev_path.clone()).chain(shards.iter().cloned()) {
            for row in read_jsonl_rows(&src)? {
                let key = row.get("id").and_then(Value::as_str).map(str::to_string)
                    .unwrap_or_else(|| format!("{}|{}", row["claim"].as_str().unwrap_or(""), row["source"].as_str().unwrap_or("")));
                if seen.insert(key) { merged.push(row); }
            }
        }
        let body: String = merged.iter().map(|r| format!("{}\n", serde_json::to_string(r).unwrap_or_default())).collect();
        atomic_write_file(&ev_path, body.as_bytes()).map_err(|e| e.to_string())?;
        (merged, shards.len())
    };
    let md_path = evidence_render_to(project, slug, None, true)?;
    log_team(&format!("evidence merge slug={} count={} shards={}", slug, merged.len(), shard_cnt));
    println!("{}", if json_out {
        serde_json::to_string(&json!({"slug": slug, "count": merged.len(), "md_path": md_path})).unwrap_or_default()
    } else {
        format!("Evidence merged: {} row(s) -> {}", merged.len(), md_path.display())
    });
    Ok(0)
}

pub(super) fn cmd_evidence(project: &Path, action: &str, flags: &HashMap<String, String>, json_out: bool) -> Result<i32, String> {
    let slug = active_slug_or_default(project, flags.get("slug").map(String::as_str));
    if action == "add" {
        return evidence_add_action(project, &slug, flags, json_out);
    }
    if action == "merge" {
        return evidence_merge_action(project, &slug, json_out);
    }
    let md_path = evidence_render_to(project, &slug, flags.get("out").map(String::as_str), true)?;
    println!("{}", if json_out {
        serde_json::to_string(&json!({"slug": slug, "md_path": md_path})).unwrap_or_default()
    } else {
        format!("Rendered: {}", md_path.display())
    });
    Ok(0)
}

