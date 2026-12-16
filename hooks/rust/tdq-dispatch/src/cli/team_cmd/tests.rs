use super::*;

#[test]
fn test_forbidden_branch_names_rejected_before_git() {
    assert!(reject_forbidden_name("gemini/bad").is_err());
    assert!(reject_forbidden_name("Gemini/feature").is_err());
    assert!(reject_forbidden_name("claude-test").is_err());
    assert!(reject_forbidden_name("antigravity_wt").is_err());
    assert!(reject_forbidden_name("codex/x").is_err());
    assert!(reject_forbidden_name("tdq/slug/t1.1").is_ok());
}

#[test]
fn test_help_omits_vietnamese_aliases_and_unknown_exits_2() {
    let tmp = env::temp_dir();
    assert_eq!(run_team_cmd(&["--help".to_string()], &tmp), 0);
    assert_eq!(run_team_cmd(&[], &tmp), 2);
    assert_eq!(run_team_cmd(&["unknown-cmd".to_string()], &tmp), 2);
    assert_eq!(run_team_cmd(&["hop".to_string(), "--help".to_string()], &tmp), 0);
    assert_eq!(run_team_cmd(&["check".to_string(), "gemini/bad".to_string()], &tmp), 1);
}

#[test]
fn test_p0_doc_only_filter_cap6_and_symbol_tcas() {
    assert!(is_doc_only_luat_path("skills/tdq-deep/SKILL.md"));
    assert!(is_doc_only_luat_path("plugins\\tdq-workflow-agy\\skills\\note.txt"));
    assert!(!is_doc_only_luat_path("hooks/notes.md"));
    assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/hooks/notes.md"));
    assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/hooks/a.txt"));
    assert!(!is_doc_only_luat_path("plugins/tdq-workflow-agy/rules/AGENTS.md"));
    assert!(!is_doc_only_luat_path("docs/../hooks/foo.md"));
    assert!(!is_doc_only_luat_path("../escape.md"));
    assert!(!is_doc_only_luat_path(" hooks/foo.md"));
    assert!(!is_doc_only_luat_path("AGENTS.md"));
    assert!(!is_doc_only_luat_path("agents.md"));
    assert!(!is_doc_only_luat_path("claude.md"));
    assert!(!is_doc_only_luat_path("hooks.json"));
    assert!(!is_doc_only_luat_path("rules/CLAUDE.md"));
    assert!(!is_doc_only_luat_path("skills/tdq-deep/script.py"));

    for bypass in [
        "plugins/tdq-workflow-agy/hooks/a.txt",
        "plugins/tdq-workflow-agy/hooks/evil.py",
        "plugins/tdq-workflow-agy/rules/AGENTS.md",
        "plugins/tdq-workflow-agy/skills/s.py",
        "docs/../hooks/foo.md",
        "docs/../AGENTS.md",
        "../escape.md",
        "Hooks/foo.md",
        "agents.md",
        "claude.md",
        "hooks.json",
        "./hooks/foo.md",
        "hooks\\foo.md",
        " hooks/foo.md",
        "skills\\s.py",
    ] {
        let mut bad_t = Task::new("T1.9".into(), ' ', "P1".into(), "bypass".into());
        bad_t.vung_file = vec![bypass.into()];
        assert_eq!(quyet_dinh_task_with(&bad_t, &[], false, true), ("tu_lam", "file-luat"), "bypass: {}", bypass);
    }

    let mut doc_task = Task::new("T1.1".into(), ' ', "P1".into(), "edit docs".into());
    doc_task.vung_file = vec!["skills/a.md".into(), "rules/b.txt".into()];
    assert_eq!(quyet_dinh_task_with(&doc_task, &[], false, true), ("giao", ""));
    assert_eq!(quyet_dinh_task_with(&doc_task, &[], false, false), ("tu_lam", "file-luat"));

    let mut mixed_task = doc_task.clone();
    mixed_task.vung_file.push("hooks/guard.md".into());
    assert_eq!(quyet_dinh_task_with(&mixed_task, &[], false, true), ("tu_lam", "file-luat"));

    let tmp = env::temp_dir().join(format!("tdq_team_p0_rs_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp).unwrap();
    fs::write(tmp.join("producer.py"), "def value():\n    return 1\ndef helper():\n    return 2\n").unwrap();
    fs::write(tmp.join("consumer.py"), "from producer import value\n\ndef read():\n    return value()\n").unwrap();
    let mut t_prod = Task::new("T1.1".into(), ' ', "P1".into(), "change helper".into());
    t_prod.vung_file = vec!["producer.py".into()];
    t_prod.text.push("  - CONTRACT-DELTA: `helper()` internal change".into());
    let mut t_cons = Task::new("T1.2".into(), ' ', "P1".into(), "read value".into());
    t_cons.vung_file = vec!["consumer.py".into()];

    assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "symbol").is_none());
    assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "import").is_some());

    t_prod.text.push("  - CONTRACT-DELTA: `value()` signature".into());
    assert!(detect_tcas_collision_tasks(&t_prod, &t_cons, &tmp, "symbol").is_some());

    let mut t_undeclared = Task::new("T1.3".into(), ' ', "P1".into(), "edit producer".into());
    t_undeclared.vung_file = vec!["producer.py".into()];
    assert!(detect_tcas_collision_tasks(&t_undeclared, &t_cons, &tmp, "symbol").is_some());

    t_undeclared.text.push("  - CONTRACT-DELTA: None".into());
    assert!(detect_tcas_collision_tasks(&t_undeclared, &t_cons, &tmp, "symbol").is_none());
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_cmd_wave_defaults_cap6_and_honors_env_override() {
    let prev = env::var_os("TDQ_MAX_PARALLEL_BRANCHES");
    env::remove_var("TDQ_MAX_PARALLEL_BRANCHES");
    let tmp = env::temp_dir().join(format!("tdq_wave_cap6_rs_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    let slug = "2026-12-04-wave-rs";
    let state_val = json!({
        "active_request": slug,
        "lane": "full",
        "phase": "implement",
        "plan_file": format!("docs/tdq/plan/{}.md", slug)
    });
    fs::write(tmp.join("docs/tdq/state.json"), state_val.to_string()).unwrap();
    let mut plan = String::from("# PLAN — wave cap6\n\n## P1 — par\n");
    for i in 1..=8 {
        plan.push_str(&format!(
            "- [ ] **T1.{}** (e5m) task {} — Test: `echo ok`\n  - Chạm: `src/f{}.py`\n",
            i, i, i
        ));
    }
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), plan).unwrap();
    assert_eq!(cmd_assign(&tmp).unwrap(), 0);
    assert_eq!(cmd_wave(&tmp).unwrap(), 0);
    let cfg_def = load_team_config(&tmp, &tmp);
    assert_eq!(cfg_def.max_parallel_branches, 6);
    env::set_var("TDQ_MAX_PARALLEL_BRANCHES", "4");
    let cfg_ov = load_team_config(&tmp, &tmp);
    assert_eq!(cfg_ov.max_parallel_branches, 4);

    // Regression QC1.4: cmd_wave must filter TCAS collisions against in-flight & ready peers
    let slug_tcas = "2026-12-04-wave-tcas-rs";
    fs::write(tmp.join("docs/tdq/state.json"), json!({
        "active_request": slug_tcas, "lane": "full", "phase": "implement",
        "plan_file": format!("docs/tdq/plan/{}.md", slug_tcas)
    }).to_string()).unwrap();
    fs::create_dir_all(tmp.join("src")).unwrap();
    fs::write(tmp.join("src/prod_a.py"), "def shared_sig():\n    return 1\n").unwrap();
    fs::write(tmp.join("src/cons_b.py"), "def f():\n    return 0\n").unwrap();
    fs::write(tmp.join("src/indep_c.py"), "def ok():\n    return 2\n").unwrap();
    let tcas_plan = "\
# PLAN — wave tcas\n\n## P1 — par\n\
- [>] **T1.1** (e5m) Inflight A — Test: `echo ok`\n  - Chạm: `src/prod_a.py`\n  - CONTRACT-DELTA: change `shared_sig()`\n\
- [ ] **T1.2** (e5m) Ready B — Test: `echo ok`\n  - Chạm: `src/cons_b.py`\n  - Cần: Không\n\
- [ ] **T1.3** (e5m) Independent C — Test: `echo ok`\n  - Chạm: `src/indep_c.py`\n  - Cần: Không\n";
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug_tcas)), tcas_plan).unwrap();
    assert_eq!(cmd_assign(&tmp).unwrap(), 0);
    // Simulate source import introduced before wave runs (same dot=1 in map)
    fs::write(tmp.join("src/cons_b.py"), "from src.prod_a import shared_sig\n\ndef f():\n    return shared_sig()\n").unwrap();
    let plan_res = compute_wave_result(&tmp).unwrap().unwrap();
    assert_eq!(plan_res.phat.iter().map(|(m, _)| m.as_str()).collect::<Vec<_>>(), vec!["T1.3"]);
    assert!(plan_res.hoan.iter().any(|(m, r)| m == "T1.2" && r.contains("TCAS collision with T1.1")));

    // Same-wave TCAS collision (T2.1 and T2.2 both ready, T2.2 reads shared_sig changed by T2.1)
    let slug_sw = "2026-12-04-wave-same-rs";
    fs::write(tmp.join("docs/tdq/state.json"), json!({
        "active_request": slug_sw, "lane": "full", "phase": "implement",
        "plan_file": format!("docs/tdq/plan/{}.md", slug_sw)
    }).to_string()).unwrap();
    fs::write(tmp.join("src/cons_b.py"), "def f():\n    return 0\n").unwrap();
    let sw_plan = "\
# PLAN — wave same\n\n## P1 — par\n\
- [ ] **T2.1** (e5m) Ready A — Test: `echo ok`\n  - Chạm: `src/prod_a.py`\n  - CONTRACT-DELTA: change `shared_sig()`\n\
- [ ] **T2.2** (e5m) Ready B — Test: `echo ok`\n  - Chạm: `src/cons_b.py`\n  - Cần: Không\n\
- [ ] **T2.3** (e5m) Ready C — Test: `echo ok`\n  - Chạm: `src/indep_c.py`\n  - Cần: Không\n";
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug_sw)), sw_plan).unwrap();
    assert_eq!(cmd_assign(&tmp).unwrap(), 0);
    fs::write(tmp.join("src/cons_b.py"), "from src.prod_a import shared_sig\n\ndef f():\n    return shared_sig()\n").unwrap();
    let sw_res = compute_wave_result(&tmp).unwrap().unwrap();
    let launched: Vec<&str> = sw_res.phat.iter().map(|(m, _)| m.as_str()).collect();
    assert_eq!(launched, vec!["T2.1", "T2.3"]);
    assert!(sw_res.hoan.iter().any(|(m, r)| m == "T2.2" && r.contains("TCAS collision with T2.1")));

    match prev {
        Some(v) => env::set_var("TDQ_MAX_PARALLEL_BRANCHES", v),
        None => env::remove_var("TDQ_MAX_PARALLEL_BRANCHES"),
    }
    let _ = fs::remove_dir_all(&tmp);
}

fn git_ok(dir: &Path, args: &[&str]) {
    let out = run_git_raw(dir, args, true).unwrap();
    assert_eq!(out.code, 0, "git {:?} failed: {}", args, out.stderr);
}

fn setup_pool_cache_repo(name: &str, slug: &str, tasks_md: &str, counter_path: &Path) -> PathBuf {
    let root = env::temp_dir().join(format!("{}_{}", name, std::process::id()));
    let _ = fs::remove_dir_all(&root);
    let repo = root.join("repo");
    fs::create_dir_all(repo.join("docs/tdq/plan")).unwrap();
    fs::create_dir_all(repo.join("docs/tdq/team")).unwrap();
    git_ok(&repo, &["init"]);
    git_ok(&repo, &["config", "user.name", "Test User"]);
    git_ok(&repo, &["config", "user.email", "test@example.com"]);
    git_ok(&repo, &["checkout", "-b", "dev"]);
    let _ = counter_path;
    fs::create_dir_all(repo.join("src")).unwrap();
    fs::write(
        repo.join("bump.py"),
        "import pathlib, sys\np = pathlib.Path(sys.argv[1])\np.write_text((p.read_text() if p.exists() else '') + 'hit\\n', encoding='utf-8')\n",
    )
    .unwrap();
    fs::write(repo.join(".gitignore"), ".env\n.tdq-worktrees/\n.tdq-runtime/\n").unwrap();
    fs::write(repo.join("README.md"), "init\n").unwrap();
    fs::write(repo.join("src/.keep"), "").unwrap();
    git_ok(&repo, &["add", "bump.py", ".gitignore", "README.md", "src/.keep"]);
    git_ok(&repo, &["commit", "-m", "init"]);

    let plan_rel = format!("docs/tdq/plan/{}.md", slug);
    fs::write(repo.join(&plan_rel), tasks_md).unwrap();
    let st = json!({
        "schema_version": 6,
        "active_request": slug,
        "lane": "full",
        "phase": "implement",
        "spec_approved": true,
        "plan_approved": true,
        "implement_mode": "subagent",
        "plan_file": plan_rel
    });
    fs::write(repo.join("docs/tdq/state.json"), st.to_string()).unwrap();
    assert_eq!(cmd_assign(&repo).unwrap(), 0);
    repo
}

#[test]
fn test_p1_reuse_flag_parsing_and_allowed_commands() {
    let parsed = parse_flags_and_pos(&["T1.1".to_string(), "--reuse".to_string()]).unwrap();
    assert_eq!(parsed.pos, vec!["T1.1"]);
    assert!(parsed.bools.contains("--reuse"));
    assert!(validate_allowed_flags("open", &parsed.vals, &parsed.bools).is_ok());
    assert!(validate_allowed_flags("merge", &parsed.vals, &parsed.bools).is_ok());
    assert!(validate_allowed_flags("clean", &parsed.vals, &parsed.bools).is_ok());
    assert!(validate_allowed_flags("check", &parsed.vals, &parsed.bools).is_err());
}

#[test]
fn test_p1_check_cache_hit_and_miss_conditions() {
    let base = env::temp_dir().join(format!("tdq_cache_rs_{}", std::process::id()));
    let _ = fs::remove_dir_all(&base);
    fs::create_dir_all(&base).unwrap();
    let counter = base.join("hits.log");
    let c_fwd = counter.to_string_lossy().replace('\\', "/");
    let slug = "2026-12-04-cache-rs";
    let plan = format!(
        "# PLAN — cache\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f1.txt`\n\
        - [ ] **T1.2** (e5m) task 2 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f2.txt`\n\
        - [ ] **T1.3** (e5m) task 3 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f3.txt`\n\
        - [ ] **T1.4** (e5m) task 4 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f4.txt`\n\
        - [ ] **T1.5** (e5m) task 5 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f5.txt`\n\
        - [ ] **T1.6** (e5m) task 6 — Test: `python3 bump.py {c}`\n  - Chạm: `src/f6.txt`\n",
        c = c_fwd
    );
    let repo = setup_pool_cache_repo("tdq_cache_repo_rs", slug, &plan, &counter);

    // 1. Clean check + merge -> HIT skips duplicate Test:
    assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
    let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    fs::write(wt1.join("src/f1.txt"), "v1\n").unwrap();
    git_ok(&wt1, &["add", "src/f1.txt"]);
    git_ok(&wt1, &["commit", "-m", "t1.1"]);
    assert_eq!(cmd_check(&repo, "T1.1").unwrap(), 0);
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), 1);
    assert_eq!(cmd_merge_with(&repo, "T1.1", false).unwrap(), 0);
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), 1);

    // 2. Dirty check skips cache write; after committing, merge runs Test:
    assert_eq!(cmd_open_with(&repo, "T1.2", false).unwrap(), 0);
    let wt2 = active_worktree_dir(&repo, slug, "T1.2").unwrap();
    fs::write(wt2.join("src/f2.txt"), "v2\n").unwrap();
    git_ok(&wt2, &["add", "src/f2.txt"]);
    git_ok(&wt2, &["commit", "-m", "t1.2"]);
    fs::write(wt2.join("scratch.tmp"), "dirty\n").unwrap();
    assert_eq!(cmd_check(&repo, "T1.2").unwrap(), 0);
    let count_before = fs::read_to_string(&counter).unwrap().lines().count();
    fs::remove_file(wt2.join("scratch.tmp")).unwrap();
    assert_eq!(cmd_merge_with(&repo, "T1.2", false).unwrap(), 0);
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), count_before + 1);

    // 3. Rebase integration tip invalidation -> MISS
    assert_eq!(cmd_open_with(&repo, "T1.3", false).unwrap(), 0);
    assert_eq!(cmd_open_with(&repo, "T1.4", false).unwrap(), 0);
    let wt3 = active_worktree_dir(&repo, slug, "T1.3").unwrap();
    let wt4 = active_worktree_dir(&repo, slug, "T1.4").unwrap();
    fs::write(wt3.join("src/f3.txt"), "v3\n").unwrap();
    git_ok(&wt3, &["add", "src/f3.txt"]);
    git_ok(&wt3, &["commit", "-m", "t1.3"]);
    fs::write(wt4.join("src/f4.txt"), "v4\n").unwrap();
    git_ok(&wt4, &["add", "src/f4.txt"]);
    git_ok(&wt4, &["commit", "-m", "t1.4"]);
    assert_eq!(cmd_check(&repo, "T1.3").unwrap(), 0);
    assert_eq!(cmd_check(&repo, "T1.4").unwrap(), 0);
    assert_eq!(cmd_merge_with(&repo, "T1.3", false).unwrap(), 0); // cached hit
    let c_after_3 = fs::read_to_string(&counter).unwrap().lines().count();
    assert_eq!(cmd_merge_with(&repo, "T1.4", false).unwrap(), 0); // tip changed -> must rerun
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_after_3 + 1);

    // 4. Corrupt JSON fails closed -> reruns Test:
    assert_eq!(cmd_open_with(&repo, "T1.5", false).unwrap(), 0);
    let wt5 = active_worktree_dir(&repo, slug, "T1.5").unwrap();
    fs::write(wt5.join("src/f5.txt"), "v5\n").unwrap();
    git_ok(&wt5, &["add", "src/f5.txt"]);
    git_ok(&wt5, &["commit", "-m", "t1.5"]);
    assert_eq!(cmd_check(&repo, "T1.5").unwrap(), 0);
    let cache_file = repo.join(format!(".tdq-runtime/team-check-cache/{}.json", slug));
    assert!(cache_file.is_file());
    fs::write(&cache_file, "{bad json").unwrap();
    let c_before_5 = fs::read_to_string(&counter).unwrap().lines().count();
    assert_eq!(cmd_merge_with(&repo, "T1.5", false).unwrap(), 0);
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_before_5 + 1);

    // 5. Expired TTL fails closed -> reruns Test:
    assert_eq!(cmd_open_with(&repo, "T1.6", false).unwrap(), 0);
    let wt6 = active_worktree_dir(&repo, slug, "T1.6").unwrap();
    fs::write(wt6.join("src/f6.txt"), "v6\n").unwrap();
    git_ok(&wt6, &["add", "src/f6.txt"]);
    git_ok(&wt6, &["commit", "-m", "t1.6"]);
    assert_eq!(cmd_check(&repo, "T1.6").unwrap(), 0);
    let mut parsed: Value = serde_json::from_str(&fs::read_to_string(&cache_file).unwrap()).unwrap();
    parsed["entries"]["T1.6"]["verified_at"] = json!(1);
    fs::write(&cache_file, parsed.to_string()).unwrap();
    let c_before_6 = fs::read_to_string(&counter).unwrap().lines().count();
    assert_eq!(cmd_merge_with(&repo, "T1.6", false).unwrap(), 0);
    assert_eq!(fs::read_to_string(&counter).unwrap().lines().count(), c_before_6 + 1);

    let _ = fs::remove_dir_all(&base);
    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_p1_worktree_pool_reuse_quarantine_and_clean() {
    let slug = "2026-12-04-pool-rs";
    let plan = "# PLAN — pool\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
        - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n\
        - [ ] **T1.3** (e5m) task 3 — Test: `echo ok`\n  - Chạm: `src/f3.txt`\n";
    let dummy = env::temp_dir();
    let repo = setup_pool_cache_repo("tdq_pool_repo_rs", slug, plan, &dummy);

    assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
    let slot1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    assert!(slot1.to_string_lossy().contains("_pool"));
    assert!(slot1.to_string_lossy().contains("slot-1"));
    fs::write(slot1.join("src/f1.txt"), "one\n").unwrap();
    git_ok(&slot1, &["add", "src/f1.txt"]);
    git_ok(&slot1, &["commit", "-m", "t1.1"]);
    assert_eq!(cmd_check(&repo, "T1.1").unwrap(), 0);
    assert_eq!(cmd_merge_with(&repo, "T1.1", true).unwrap(), 0);
    assert!(slot1.is_dir());

    // Reuse slot-1 for T1.2, then leave ignored .env -> must quarantine on merge --reuse
    assert_eq!(cmd_open_with(&repo, "T1.2", true).unwrap(), 0);
    assert_eq!(active_worktree_dir(&repo, slug, "T1.2").unwrap(), slot1);
    fs::write(slot1.join("src/f2.txt"), "two\n").unwrap();
    git_ok(&slot1, &["add", "src/f2.txt"]);
    git_ok(&slot1, &["commit", "-m", "t1.2"]);
    assert_eq!(cmd_check(&repo, "T1.2").unwrap(), 0);
    fs::write(slot1.join(".env"), "API_KEY=secret\n").unwrap();
    assert_eq!(cmd_merge_with(&repo, "T1.2", true).unwrap(), 0);
    assert!(slot1.join(".env").is_file(), ".env must never be wiped");

    // Opening T1.3 --reuse allocates slot-2 instead of reusing quarantined slot-1
    assert_eq!(cmd_open_with(&repo, "T1.3", true).unwrap(), 0);
    let slot2 = active_worktree_dir(&repo, slug, "T1.3").unwrap();
    assert_ne!(slot2, slot1);
    assert!(slot2.to_string_lossy().contains("slot-2"));

    // Schema check on docs/tdq/worktrees.json: exact 7 fields per row
    let wt_raw = fs::read_to_string(repo.join("docs/tdq/worktrees.json")).unwrap();
    let wt_json: Value = serde_json::from_str(&wt_raw).unwrap();
    for row in wt_json["dong"].as_array().unwrap() {
        let obj = row.as_object().unwrap();
        assert_eq!(obj.len(), 7, "worktrees.json row must remain 7 fields: {:?}", obj);
    }

    // Merging T1.3 with reuse=true returns slot-2 as free, then sweep --clean keeps slot-1 (.env) & removes slot-2
    fs::write(slot2.join("src/f3.txt"), "three\n").unwrap();
    git_ok(&slot2, &["add", "src/f3.txt"]);
    git_ok(&slot2, &["commit", "-m", "t1.3"]);
    assert_eq!(cmd_merge_with(&repo, "T1.3", true).unwrap(), 0);
    assert!(slot2.is_dir());
    assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1); // quarantined slot-1 blocks clean exit
    assert!(slot1.join(".env").is_file());
    assert!(!slot2.exists());
    fs::remove_file(slot1.join(".env")).unwrap();
    assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 0);
    assert!(!slot1.exists());

    // Regression QC1.2: (a) sweep --clean marks blocked pooled slot quarantined in worktree-pool.json
    assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
    let qslot = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    fs::write(qslot.join(".env"), "KEEP=1\n").unwrap();
    assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1);
    let qpool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
    assert_eq!(qpool["slots"][0]["status"], "quarantined");
    fs::remove_file(qslot.join(".env")).unwrap();

    // Regression QC1.2: (b) free slot outside _pool must never be checked out/reset; instead quarantined
    let victim = repo.parent().unwrap().join("victim_wt");
    git_ok(&repo, &["branch", "victim-branch", "dev"]);
    git_ok(&repo, &["worktree", "add", &victim.to_string_lossy(), "victim-branch"]);
    let bad_pool = json!({
        "schema_version": 1,
        "slots": [{
            "slot_id": "slot-victim",
            "path": victim.to_string_lossy().to_string(),
            "status": "free",
            "slug": "",
            "ma_task": "",
            "nhanh": "",
            "updated_at": "2026-12-04T00:00:00"
        }]
    });
    fs::write(repo.join(".tdq-runtime/worktree-pool.json"), bad_pool.to_string()).unwrap();
    assert_eq!(cmd_open_with(&repo, "T1.2", true).unwrap(), 0);
    let v_branch = run_git_raw(&victim, &["rev-parse", "--abbrev-ref", "HEAD"], true).unwrap().stdout.trim().to_string();
    assert_eq!(v_branch, "victim-branch");
    let after_pool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
    assert_eq!(after_pool["slots"][0]["status"], "quarantined");

    // Regression QC1.2: (c) corrupt worktree-pool.json fails closed & is never overwritten
    fs::write(repo.join(".tdq-runtime/worktree-pool.json"), "{corrupt-json").unwrap();
    assert!(cmd_open_with(&repo, "T1.3", true).is_err());
    assert_eq!(fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap(), "{corrupt-json");

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_is_secret_blocked_path_denylist_parity() {
    for blocked in [
        ".env",
        "config/.ENV",
        ".env.local",
        "sub/.env.production",
        "server.pem",
        "certs/KEY.PEM",
        "private.key",
        "bundle.p12",
        "cert.PFX",
        "my_secret.txt",
        "secrets/",
        "credentials.json",
        "api_credential.yaml",
        "id_rsa",
        "id_rsa.pub",
        ".ssh/id_ed25519",
        "id_ed25519_work",
    ] {
        assert!(is_secret_blocked_path(blocked), "expected secret block: {}", blocked);
    }
    for safe in [
        ".venv/",
        "target/",
        "node_modules/",
        "build/out.o",
        ".envrc",
        "src/main.rs",
        "\"target/\"",
        "",
    ] {
        assert!(!is_secret_blocked_path(safe), "unexpected secret block: {}", safe);
    }
}

#[test]
fn test_sweep_force_clean_flag_validation_and_requires_clean() {
    for flag in ["--force-clean", "--don-manh"] {
        let parsed = parse_flags_and_pos(&[flag.to_string()]).unwrap();
        assert!(parsed.bools.contains(flag));
        assert!(validate_allowed_flags("sweep", &parsed.vals, &parsed.bools).is_ok());
        assert!(validate_allowed_flags("open", &parsed.vals, &parsed.bools).is_err());
    }
    let tmp = env::temp_dir().join(format!("tdq_fc_req_clean_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp).unwrap();
    let err = cmd_sweep(&tmp, false, true).unwrap_err();
    assert_eq!(err, "--force-clean requires --clean.");
    assert_eq!(run_team_cmd(&["sweep".into(), "--force-clean".into()], &tmp), 1);
    assert_eq!(run_team_cmd(&["soat".into(), "--don-manh".into()], &tmp), 1);
    let _ = fs::remove_dir_all(&tmp);
}

fn setup_force_clean_repo(name: &str, slug: &str, tasks_md: &str) -> PathBuf {
    let dummy = env::temp_dir();
    let repo = setup_pool_cache_repo(name, slug, tasks_md, &dummy);
    fs::write(repo.join(".gitignore"), ".env\n.env.*\n*.pem\n*.key\n.venv/\ntarget/\n.tdq-worktrees/\n.tdq-runtime/\n").unwrap();
    git_ok(&repo, &["add", ".gitignore"]);
    git_ok(&repo, &["commit", "-m", "ignore caches and secrets"]);
    repo
}

#[test]
fn test_sweep_force_clean_removes_merged_caches_and_keeps_7_fields() {
    let slug = "2026-12-05-fc-clean";
    let plan = "# PLAN — fc clean\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
        - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n";
    let repo = setup_force_clean_repo("tdq_fc_clean_rs", slug, plan);

    assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
    let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    fs::write(wt1.join("src/f1.txt"), "done\n").unwrap();
    git_ok(&wt1, &["add", "src/f1.txt"]);
    git_ok(&wt1, &["commit", "-m", "t1.1"]);
    let tich_hop = worktree_dir_for(&repo, slug, "tich-hop").unwrap();
    git_ok(&tich_hop, &["merge", "--no-ff", "-m", "merge t1.1", &format!("tdq/{}/t1.1", slug)]);

    fs::create_dir_all(wt1.join(".venv/lib")).unwrap();
    fs::write(wt1.join(".venv/lib/cacert.pem"), "bundled\n").unwrap();
    fs::create_dir_all(wt1.join("target/debug")).unwrap();
    fs::write(wt1.join("target/debug/app.bin"), "bin\n").unwrap();
    fs::write(wt1.join("scratch.tmp"), "untracked-ok\n").unwrap();

    // Without --force-clean, target/ blocks sweep --clean with exit 1
    assert_eq!(cmd_sweep(&repo, true, false).unwrap(), 1);
    assert!(wt1.is_dir());

    // With --force-clean, merged worktree with .venv/ + target/ is removed cleanly
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
    assert!(!wt1.exists());
    assert!(!tich_hop.exists());

    let wt_json: Value = serde_json::from_str(&fs::read_to_string(repo.join("docs/tdq/worktrees.json")).unwrap()).unwrap();
    let rows = wt_json["dong"].as_array().unwrap();
    assert_eq!(rows.len(), 1);
    assert_eq!(rows[0].as_object().unwrap().len(), 7);
    assert_eq!(rows[0]["trang_thai"], "dong");

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_sweep_force_clean_blocks_secrets_and_unmerged() {
    let slug = "2026-12-05-fc-sec";
    let plan = "# PLAN — fc sec\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n\
        - [ ] **T1.2** (e5m) task 2 — Test: `echo ok`\n  - Chạm: `src/f2.txt`\n";
    let repo = setup_force_clean_repo("tdq_fc_sec_rs", slug, plan);

    assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
    let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    fs::write(wt1.join("src/f1.txt"), "one\n").unwrap();
    git_ok(&wt1, &["add", "src/f1.txt"]);
    git_ok(&wt1, &["commit", "-m", "t1.1"]);
    let tich_hop = worktree_dir_for(&repo, slug, "tich-hop").unwrap();
    git_ok(&tich_hop, &["merge", "--no-ff", "-m", "merge t1.1", &format!("tdq/{}/t1.1", slug)]);
    fs::create_dir_all(wt1.join("nested")).unwrap();
    fs::write(wt1.join("nested/.env"), "TOKEN=keep\n").unwrap();
    fs::create_dir_all(wt1.join("untracked_keys")).unwrap();
    fs::write(wt1.join("untracked_keys/id_ed25519"), "ED25519_KEEP\n").unwrap();
    fs::write(wt1.join("cert.pem"), "CERT\n").unwrap();

    assert_eq!(cmd_open_with(&repo, "T1.2", false).unwrap(), 0);
    let wt2 = active_worktree_dir(&repo, slug, "T1.2").unwrap();
    fs::write(wt2.join("src/f2.txt"), "unmerged\n").unwrap();
    git_ok(&wt2, &["add", "src/f2.txt"]);
    git_ok(&wt2, &["commit", "-m", "t1.2"]);
    fs::create_dir_all(wt2.join("target")).unwrap();
    fs::write(wt2.join("target/keep.o"), "obj\n").unwrap();

    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
    assert!(wt1.join("nested/.env").is_file());
    assert!(wt1.join("untracked_keys/id_ed25519").is_file());
    assert!(wt1.join("cert.pem").is_file());
    assert!(wt2.join("target/keep.o").is_file());
    let pool: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
    assert_eq!(pool["slots"][0]["status"], "quarantined");

    fs::remove_file(wt1.join("nested/.env")).unwrap();
    fs::remove_dir_all(wt1.join("untracked_keys")).unwrap();
    fs::remove_file(wt1.join("cert.pem")).unwrap();
    let parsed = parse_flags_and_pos(&["--don".into(), "--don-manh".into()]).unwrap();
    assert_eq!(dispatch_parsed_cmd(&repo, "sweep", &parsed.pos, &parsed.vals, &parsed.bools).unwrap(), 0);
    assert!(!wt1.exists());
    assert!(wt2.is_dir());

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_sweep_force_clean_blocks_tracked_dirty_and_locked() {
    let slug = "2026-12-05-fc-dirty-lock";
    let plan = "# PLAN — fc dirty lock\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
    let repo = setup_force_clean_repo("tdq_fc_dirty_lock_rs", slug, plan);

    assert_eq!(cmd_open_with(&repo, "T1.1", false).unwrap(), 0);
    let wt1 = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    fs::write(wt1.join("README.md"), "tracked dirty\n").unwrap();
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
    assert!(wt1.is_dir());

    git_ok(&wt1, &["checkout", "--", "README.md"]);
    git_ok(&repo, &["worktree", "lock", &wt1.to_string_lossy()]);
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
    assert!(wt1.is_dir());

    git_ok(&repo, &["worktree", "unlock", &wt1.to_string_lossy()]);
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
    assert!(!wt1.exists());

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_sweep_force_clean_untracked_dir_caches_and_secret_block() {
    let slug = "2026-12-05-fc-untracked";
    let plan = "# PLAN — fc untracked\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
    let repo = setup_force_clean_repo("tdq_fc_untracked_rs", slug, plan);

    let extra_wt = worktree_dir_for(&repo, slug, "extra-untracked").unwrap();
    git_ok(&repo, &["branch", "tdq/extra-br", "dev"]);
    git_ok(&repo, &["worktree", "add", &extra_wt.to_string_lossy(), "tdq/extra-br"]);
    fs::create_dir_all(extra_wt.join("target")).unwrap();
    fs::write(extra_wt.join("target/cache.o"), "x\n").unwrap();
    fs::write(extra_wt.join("id_rsa"), "PRIVATE\n").unwrap();

    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
    assert!(extra_wt.join("id_rsa").is_file());
    fs::remove_file(extra_wt.join("id_rsa")).unwrap();
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 0);
    assert!(!extra_wt.exists());

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_sweep_force_clean_fails_closed_on_bad_git_and_out_of_scope() {
    let slug = "2026-12-05-fc-failclosed";
    let plan = "# PLAN — fc failclosed\n\n## P1 — par\n\
        - [ ] **T1.1** (e5m) task 1 — Test: `echo ok`\n  - Chạm: `src/f1.txt`\n";
    let repo = setup_force_clean_repo("tdq_fc_failclosed_rs", slug, plan);

    let outside = repo.parent().unwrap().join("outside_wt");
    git_ok(&repo, &["branch", "outside-br", "dev"]);
    git_ok(&repo, &["worktree", "add", &outside.to_string_lossy(), "outside-br"]);
    fs::create_dir_all(outside.join("target")).unwrap();
    fs::write(outside.join("target/keep.txt"), "keep\n").unwrap();
    open_row(&repo, slug, "T1.1", "outside-br", &outside.to_string_lossy(), None).unwrap();

    let _ = cmd_sweep(&repo, true, true).unwrap();
    assert!(outside.join("target/keep.txt").is_file(), "outside scope must never be cleaned");

    // Corrupt .git pointer inside an in-scope worktree -> git status fails closed -> kept & rc=1
    let in_scope = worktree_dir_for(&repo, slug, "bad-git").unwrap();
    fs::create_dir_all(&in_scope).unwrap();
    fs::write(in_scope.join(".git"), "gitdir: /nonexistent/path\n").unwrap();
    fs::write(in_scope.join("payload.txt"), "must stay\n").unwrap();
    open_row(&repo, slug, "T1.2", "tdq/s/t1.2", &in_scope.to_string_lossy(), None).unwrap();
    assert_eq!(cmd_sweep(&repo, true, true).unwrap(), 1);
    assert!(in_scope.join("payload.txt").is_file());

    let _ = fs::remove_dir_all(repo.parent().unwrap());
}

#[test]
fn test_unified_parse_py_nodes_and_assigns_multiline_deco_doc() {
    let src = [
        "\"\"\"Doc",
        "def fake(): pass",
        "\"\"\"",
        "CONST = 10",
        "TYPED: str = 'ok'",
        "CMP = CONST == 10",
        "class Svc:",
        "    @dec(",
        "        x=1",
        "    )",
        "    async def run(self, a: int = 1) -> int:",
        "        def inner(): return a",
        "        return inner()",
    ];
    let (nodes, assigns) = parse_py_nodes_and_assigns(&src);
    assert_eq!(assigns, HashSet::from(["CONST".to_string(), "TYPED".to_string(), "CMP".to_string()]));
    let quals: Vec<&str> = nodes.iter().map(|n| n.qual.as_str()).collect();
    assert_eq!(quals, vec!["Svc", "Svc.run"]);
    assert_eq!((nodes[1].start, nodes[1].end), (8, 13));
    assert!(nodes[1].sig.starts_with("async def run(self, a: int = 1) -> int:"));
}

#[test]
fn test_assign_plan_swarm_multilang_tcas_sweep_all_roots_and_bounded_stdin() {
    let base = env::temp_dir().join(format!("tdq_team_req3_rs_{}", std::process::id()));
    let _ = fs::remove_dir_all(&base);
    let repo = base.join("repo");
    fs::create_dir_all(repo.join("docs/tdq/plan")).unwrap();
    fs::create_dir_all(repo.join("hooks")).unwrap();
    let plan = repo.join("docs/tdq/plan/2026-12-15-0900-sw.md");
    fs::write(
        &plan,
        "# PLAN — Swarm\n\n## P1 — Core\n\
         - [ ] **T1.1** (e5m) Hook work — Test: `cargo test`\n  - Chạm: `hooks/guard.rs`\n\
         - [ ] **T1.2** (e5m) API work — Test: `cargo test`\n  - Chạm: `src/api.rs`\n",
    ).unwrap();
    // 1) assign --plan <path> --swarm works without state.json and keeps cap=6 + workspace=branch
    assert_eq!(cmd_assign_with(&repo, Some(&plan.to_string_lossy()), true).unwrap(), 0);
    let map_val: Value = serde_json::from_str(&fs::read_to_string(duong_ban_do(&repo, "2026-12-15-0900-sw")).unwrap()).unwrap();
    assert_eq!(map_val["swarm"], json!(true));
    assert_eq!(map_val["workspace_policy"], json!("branch"));
    assert_eq!(map_val["max_parallel_branches"], json!(6));
    assert_eq!(map_val["tasks"]["T1.1"]["quyet_dinh"], json!("giao"));
    assert_eq!(map_val["tasks"]["T1.1"]["workspace"], json!("branch"));

    // 2) Multi-lang symbol TCAS (Rust / TS / Go)
    fs::create_dir_all(repo.join("src/auth")).unwrap();
    fs::create_dir_all(repo.join("internal/auth")).unwrap();
    fs::create_dir_all(repo.join("cmd/app")).unwrap();
    fs::write(repo.join("src/auth.rs"), "pub fn verify() -> bool { true }\npub fn helper() -> bool { true }\n").unwrap();
    fs::write(repo.join("src/api.rs"), "use crate::auth::verify;\npub fn call() -> bool { verify() }\n").unwrap();
    let sym_v = Some(HashSet::from(["verify".to_string()]));
    let sym_h = Some(HashSet::from(["helper".to_string()]));
    assert!(symbol_tcas_collision(&["src/auth.rs".into()], &["src/api.rs".into()], sym_v.as_ref(), None, &repo, "symbol").is_some());
    assert!(symbol_tcas_collision(&["src/auth.rs".into()], &["src/api.rs".into()], sym_h.as_ref(), None, &repo, "symbol").is_none());

    fs::write(repo.join("src/auth/jwt.ts"), "export function parseJwt() { return 1; }\nexport function util() { return 2; }\n").unwrap();
    fs::write(repo.join("src/routes.ts"), "import { parseJwt } from './auth/jwt';\nexport const ok = parseJwt();\n").unwrap();
    let sym_p = Some(HashSet::from(["parseJwt".to_string()]));
    let sym_u = Some(HashSet::from(["util".to_string()]));
    assert!(symbol_tcas_collision(&["src/auth/jwt.ts".into()], &["src/routes.ts".into()], sym_p.as_ref(), None, &repo, "symbol").is_some());
    assert!(symbol_tcas_collision(&["src/auth/jwt.ts".into()], &["src/routes.ts".into()], sym_u.as_ref(), None, &repo, "symbol").is_none());

    fs::write(repo.join("internal/auth/token.go"), "package auth\nfunc VerifyToken() bool { return true }\n").unwrap();
    fs::write(repo.join("cmd/app/main.go"), "package main\nimport \"ex/internal/auth\"\nfunc main() { _ = auth.VerifyToken() }\n").unwrap();
    let sym_go = Some(HashSet::from(["VerifyToken".to_string()]));
    assert!(symbol_tcas_collision(&["internal/auth/token.go".into()], &["cmd/app/main.go".into()], sym_go.as_ref(), None, &repo, "symbol").is_some());

    // 3) Bounded stdin timeout maps cleanly to EXIT_STDIN_TIMEOUT (124)
    struct SlowReader;
    impl std::io::Read for SlowReader {
        fn read(&mut self, _buf: &mut [u8]) -> std::io::Result<usize> {
            thread::sleep(Duration::from_millis(150));
            Ok(0)
        }
    }
    let err = crate::anti_hang::read_bounded_from_reader(SlowReader, 1024, 25, false, "test_handoff").unwrap_err();
    assert_eq!(err, crate::anti_hang::StdinReadError::Timeout);
    assert_eq!(crate::anti_hang::EXIT_STDIN_TIMEOUT, 124);

    // 4) sweep --all-roots cleans merged extra root and protects secrets/dirty files without --force-clean
    git_ok(&repo, &["init", "-b", "main"]);
    git_ok(&repo, &["config", "user.email", "t@e.st"]);
    git_ok(&repo, &["config", "user.name", "t"]);
    fs::write(repo.join("README.md"), "hi\n").unwrap();
    git_ok(&repo, &["add", "README.md"]);
    git_ok(&repo, &["commit", "-m", "init"]);
    let alt_root = base.join("alt_wt");
    let wt_clean = alt_root.join("slug/t1.1");
    let wt_dirty = alt_root.join("slug/t1.2");
    fs::create_dir_all(alt_root.join("slug")).unwrap();
    git_ok(&repo, &["branch", "br-clean", "main"]);
    git_ok(&repo, &["branch", "br-dirty", "main"]);
    git_ok(&repo, &["worktree", "add", &wt_clean.to_string_lossy(), "br-clean"]);
    git_ok(&repo, &["worktree", "add", &wt_dirty.to_string_lossy(), "br-dirty"]);
    fs::write(wt_dirty.join("user_notes.txt"), "keep dirty\n").unwrap();
    env::set_var("TDQ_ALL_WORKTREE_ROOTS", alt_root.to_string_lossy().as_ref());
    let rc_sw = cmd_sweep_with(&repo, true, false, true).unwrap();
    env::remove_var("TDQ_ALL_WORKTREE_ROOTS");
    assert_eq!(rc_sw, 1);
    assert!(!wt_clean.exists(), "clean merged wt in alt_root must be removed");
    assert!(wt_dirty.join("user_notes.txt").is_file(), "dirty user file must NOT be deleted without --force-clean");
    let _ = fs::remove_dir_all(&base);
}

#[test]
fn test_qc1_clean_reuse_reclaims_idle_pool_slots() {
    let dummy = env::temp_dir();
    let slug = "2026-12-15-0330-qc1reuse";
    let plan = concat!(
        "# PLAN - clean reuse\n\n## P1\n",
        "- [ ] **T1.1** Task 1 — Test: `echo ok`\n  - Chạm: `src/a.txt`\n",
        "- [ ] **T1.2** Task 2 — Test: `echo ok`\n  - Chạm: `src/b.txt`\n",
    );
    let repo = setup_pool_cache_repo("tdq_qc1_clean_reuse", slug, plan, &dummy);
    assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
    assert_eq!(cmd_open_with(&repo, "T1.2", true).unwrap(), 0);
    let slot2 = active_worktree_dir(&repo, slug, "T1.2").unwrap();
    fs::write(slot2.join("src/b.txt"), "done\n").unwrap();
    git_ok(&slot2, &["add", "src/b.txt"]);
    git_ok(&slot2, &["commit", "-m", "t1.2"]);
    assert_eq!(cmd_check(&repo, "T1.2").unwrap(), 0);
    assert_eq!(cmd_merge_with(&repo, "T1.2", true).unwrap(), 0);
    assert!(slot2.is_dir(), "slot-2 stays pooled until clean --reuse");

    assert_eq!(cmd_clean_with(&repo, Some("T1.1"), true).unwrap(), 0);
    assert!(!slot2.exists(), "clean <task> --reuse must reclaim idle pool slot");
    let pool_val: Value = serde_json::from_str(&fs::read_to_string(repo.join(".tdq-runtime/worktree-pool.json")).unwrap()).unwrap();
    assert_eq!(pool_val["slots"].as_array().unwrap().len(), 0);

    // Protected in_use slot must never be removed by clean_idle_pool_slots even if open_rows has no record.
    assert_eq!(cmd_open_with(&repo, "T1.1", true).unwrap(), 0);
    let slot_in_use = active_worktree_dir(&repo, slug, "T1.1").unwrap();
    close_row(&repo, slug, "T1.1", "pooled").unwrap();
    let (mut rem, mut kept) = (0usize, Vec::new());
    clean_idle_pool_slots(&repo, slug, &mut rem, &mut kept).unwrap();
    assert_eq!(rem, 0);
    assert!(slot_in_use.is_dir(), "in_use pool slot must stay intact even when open_rows is empty");
    let _ = fs::remove_dir_all(repo.parent().unwrap());
}
