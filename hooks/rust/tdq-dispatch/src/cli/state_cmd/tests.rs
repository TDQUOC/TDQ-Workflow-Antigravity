use super::time_utils::*;
use super::*;
use crate::cli::DELEGATE_EXIT;
use serde_json::{json, Value};
use std::fs;
use std::path::PathBuf;

#[test]
fn test_state_get_and_schema_guard() {
    let tmp = std::env::temp_dir().join(format!("tdq_cli_state_test_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs").join("tdq")).unwrap();

    fs::write(
        tmp.join("docs").join("tdq").join("state.json"),
        json!({ "schema_version": 5, "phase": "idle" }).to_string(),
    )
    .unwrap();
    assert_eq!(run_state_get(&["phase".to_string()], &tmp), DELEGATE_EXIT);

    fs::write(
        tmp.join("docs").join("tdq").join("state.json"),
        json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "spec" }).to_string(),
    )
    .unwrap();
    assert_eq!(run_state_get(&["phase".to_string()], &tmp), 0);
    assert_eq!(run_state_get(&["missing_key".to_string()], &tmp), DELEGATE_EXIT);
    assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
    assert_eq!(run_state_next(&[], &tmp), DELEGATE_EXIT);

    // Idle phase with active_request must succeed on --brief (bug fix)
    fs::write(
        tmp.join("docs").join("tdq").join("state.json"),
        json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "idle" }).to_string(),
    )
    .unwrap();
    assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);

    // Legacy removed phase (`diagram`) must delegate to Python for auto-upgrade to `spec`
    fs::write(
        tmp.join("docs").join("tdq").join("state.json"),
        json!({ "schema_version": 6, "active_request": "req1", "lane": "full", "phase": "diagram" }).to_string(),
    )
    .unwrap();
    assert_eq!(run_state_get(&["phase".to_string()], &tmp), DELEGATE_EXIT);

    // Quick + investigate + implement phases avoid rc=20 roundtrip on --brief
    for (lane, wk, phase) in [
        ("quick", "build", "implement"),
        ("full", "investigate", "implement"),
        ("full", "build", "qc"),
    ] {
        fs::write(
            tmp.join("docs").join("tdq").join("state.json"),
            json!({
                "schema_version": 6,
                "active_request": "req-fast",
                "lane": lane,
                "work_kind": wk,
                "phase": phase
            })
            .to_string(),
        )
        .unwrap();
        assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
    }
    let long_path = tmp.join("very_long_folder_name_segment_alpha").join("nested_folder_beta");
    assert!(display_project_path(&long_path).chars().count() <= 32);

    // Full-suite overrun (> 2 tron-bo entries in implement/qc) must delegate to Python
    let row = json!({ "kind": "tron-bo", "request": "req-fast", "ok": true }).to_string();
    fs::write(tmp.join("docs").join("tdq").join(".tdq-test.jsonl"), format!("{0}\n{0}\n", row)).unwrap();
    assert_eq!(run_state_next(&["--brief".to_string()], &tmp), 0);
    fs::write(tmp.join("docs").join("tdq").join(".tdq-test.jsonl"), format!("{0}\n{0}\n{0}\n", row)).unwrap();
    assert_eq!(run_state_next(&["--brief".to_string()], &tmp), DELEGATE_EXIT);

    let _ = fs::remove_dir_all(&tmp);
}

fn s_args(items: &[&str]) -> Vec<String> {
    items.iter().map(|s| (*s).to_string()).collect()
}

fn read_json_file(root: &Path) -> Value {
    let raw = fs::read_to_string(root.join("docs").join("tdq").join("state.json")).unwrap();
    serde_json::from_str(&raw).unwrap()
}

fn setup_full_plan_dir(tag: &str, slug: &str, plan_body: &str) -> PathBuf {
    let tmp = std::env::temp_dir().join(format!("tdq_state_{}_{}", tag, std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs").join("tdq").join("spec")).unwrap();
    fs::create_dir_all(tmp.join("docs").join("tdq").join("plan")).unwrap();
    let spec_rel = format!("docs/tdq/spec/{}.md", slug);
    let plan_rel = format!("docs/tdq/plan/{}.md", slug);
    fs::write(tmp.join(&spec_rel), "# Spec\n\n## 1. Scope\nDemo.\n").unwrap();
    fs::write(tmp.join(&plan_rel), plan_body).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--bo-qua-lsp", "unit test"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("spec_file={}", spec_rel), "phase=spec"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["approve", "spec", "--by", "ok", "--bo-qua-archify", "test"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("plan_file={}", plan_rel), "phase=plan"]), &tmp), 0);
    tmp
}

#[test]
fn test_approve_parse_exclude_op_and_no_preapprove() {
    for bad in [
        &["plan", "--exclude-op"][..],
        &["plan", "--exclude-op", ""][..],
        &["plan", "--exclude-op", "   "][..],
        &["plan", "--exclude-op", ","][..],
        &["plan", "--exclude-op", " , "][..],
        &["plan", "--exclude-op", "git:*"][..],
        &["plan", "--exclude-op", "git:force-push"][..],
        &["plan", "--exclude-op", "mcp:all"][..],
        &["plan", "--exclude-op", "git:worktree-clean,bad:key"][..],
    ] {
        assert!(parse_approve_args(&s_args(bad)).is_err(), "expected err for {:?}", bad);
    }
    let ok = parse_approve_args(&s_args(&[
        "plan", "--exclude-op", " GIT:Push , mcp:GitHub::Create_Issue ",
        "--exclude-op", "git:push,git:repo-clean", "--no-preapprove",
    ])).expect("valid exclude-op args");
    assert_eq!(ok.exclude_ops, vec!["git:push", "mcp:github::create_issue", "git:repo-clean"]);
    assert!(ok.no_preapprove);
}

#[test]
fn test_approve_plan_preapproved_ops_exclude_no_preapprove_and_reapprove() {
    let slug = "2026-11-15-0900-ops-plan";
    let plan_body = "# Plan\n\n## Quyền lệnh bảo vệ\n- git:worktree-clean — Clean worktree\n- git:push — Push branch\n- mcp:github::create_issue — Create issue\n"; // i18n-allow
    let expected_sha = crate::cli::plan_cmd::parse_protected_ops_section(plan_body).unwrap().1.unwrap();
    let tmp = setup_full_plan_dir("preapprove_plan", slug, plan_body);

    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok", "--exclude-op", "git:push"]), &tmp), 0);
    let st1 = read_json_file(&tmp);
    assert_eq!(st1["schema_version"], json!(6));
    assert_eq!(st1["plan_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "mcp:github::create_issue"]));
    assert_eq!(st1["plan_descriptor"]["pre_approved_ops_excluded"], json!(["git:push"]));
    assert_eq!(st1["plan_descriptor"]["ops_section_sha256"], json!(expected_sha));
    assert_eq!(st1["plan_descriptor"]["pre_approved_scope"], json!("implement|qc"));
    assert_eq!(st1["plan_descriptor"]["version"], json!(1));

    // Identical --exclude-op on unchanged plan is redundant (version stays 1)
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "same", "--exclude-op", "git:push"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["plan_descriptor"]["version"], json!(1));

    // Changing --exclude-op updates descriptor (version -> 2)
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "swap", "--exclude-op", "mcp:github::create_issue"]), &tmp), 0);
    let st2 = read_json_file(&tmp);
    assert_eq!(st2["plan_descriptor"]["version"], json!(2));
    assert_eq!(st2["plan_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "git:push"]));
    assert_eq!(st2["plan_descriptor"]["pre_approved_ops_excluded"], json!(["mcp:github::create_issue"]));

    // Switching to --no-preapprove clears approved ops while keeping all excluded + ops_section_sha256
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "revoke", "--no-preapprove"]), &tmp), 0);
    let st3 = read_json_file(&tmp);
    assert_eq!(st3["plan_descriptor"]["version"], json!(3));
    assert_eq!(st3["plan_descriptor"]["pre_approved_ops"], json!([]));
    assert_eq!(st3["plan_descriptor"]["pre_approved_ops_excluded"], json!(["git:worktree-clean", "git:push", "mcp:github::create_issue"]));
    assert_eq!(st3["plan_descriptor"]["ops_section_sha256"], json!(expected_sha));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_approve_quick_and_invalid_ops_and_empty_backcompat() {
    // 1. Quick mini-plan without plan_file in state, re-approve --exclude-op, then reject tampered invalid ops
    let q_slug = "2026-11-01-0900-q-ops";
    let q_tmp = std::env::temp_dir().join(format!("tdq_state_q_ops_{}", std::process::id()));
    let _ = fs::remove_dir_all(&q_tmp);
    fs::create_dir_all(q_tmp.join("docs").join("tdq").join("plan")).unwrap();
    let q_plan = q_tmp.join("docs").join("tdq").join("plan").join(format!("{}.md", q_slug));
    fs::write(&q_plan, "# Quick\n\n## Protected Operations\n- git:worktree-clean — Clean worktree\n- git:push — Push branch\n").unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", q_slug, "quick"]), &q_tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &q_tmp), 0);
    assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean", "git:push"]));

    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "trim", "--exclude-op", "git:push"]), &q_tmp), 0);
    assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["version"], json!(2));
    assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["pre_approved_ops"], json!(["git:worktree-clean"]));

    fs::write(&q_plan, "# Quick\n\n## Protected Operations\n- git:* — illegal wildcard\n").unwrap();
    assert_ne!(run_state_cmd(&s_args(&["approve", "quick", "--by", "bad"]), &q_tmp), 0);
    assert_eq!(read_json_file(&q_tmp)["quick_descriptor"]["version"], json!(2));
    let _ = fs::remove_dir_all(&q_tmp);

    // 2. Full plan with invalid protected op must be refused (rc != 0)
    let bad_tmp = setup_full_plan_dir("bad_ops", "2026-11-15-0901-bad-ops", "# Plan\n\n## Protected Operations\n- mcp:all — bad\n");
    assert_ne!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok"]), &bad_tmp), 0);
    assert_eq!(read_json_file(&bad_tmp)["plan_approved"], json!(false));
    let _ = fs::remove_dir_all(&bad_tmp);

    // 3. Empty legacy plan keeps pre_approved_ops keys omitted; --no-preapprove still records fields
    let emp_tmp = setup_full_plan_dir("empty_ops", "2026-11-15-0902-empty-ops", "# Plan\n\n## Tasks\n- [ ] **T1** Work\n");
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--mode", "main", "--by", "ok"]), &emp_tmp), 0);
    let st_emp = read_json_file(&emp_tmp);
    assert!(st_emp["plan_descriptor"].get("pre_approved_ops").is_none());
    assert!(st_emp["plan_descriptor"].get("ops_section_sha256").is_none());
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "again"]), &emp_tmp), 0);
    assert_eq!(read_json_file(&emp_tmp)["plan_descriptor"]["version"], json!(1));
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "no-pre", "--no-preapprove"]), &emp_tmp), 0);
    let st_np = read_json_file(&emp_tmp);
    assert_eq!(st_np["plan_descriptor"]["version"], json!(2));
    assert_eq!(st_np["plan_descriptor"]["pre_approved_ops"], json!([]));
    assert_eq!(st_np["plan_descriptor"]["ops_section_sha256"], Value::Null);
    let _ = fs::remove_dir_all(&emp_tmp);
}

#[test]
fn test_p02_p03_p15_auto_mode_now_offset_and_direct_gates() {
    assert_eq!(civil_to_unix_secs(1970, 1, 1, 0, 0, 0), 0);
    let iso = now_iso_offset();
    assert_eq!(iso.len(), 25);
    assert!(matches!(iso.as_bytes()[19], b'+' | b'-'));

    assert_eq!(read_plan_declared_mode("# Plan\nMode thực thi: subagent — parallel"), Some("subagent")); // i18n-allow
    assert_eq!(read_plan_declared_mode("# Plan\nExecution mode: inline implement"), Some("main"));
    assert_eq!(read_plan_declared_mode("# Plan\nMode thực thi: <main|subagent> — tbd"), None); // i18n-allow

    let slug = "2026-12-08-2150-rust-gate";
    let tmp = setup_full_plan_dir(
        "auto_mode_direct",
        slug,
        "# Plan\nMode thực thi: subagent — 2 workers\n\n## Phân bổ Model & Effort\n- implement: m\n- qc: m\n- report: m\n\n## P1\n- [ ] **T1** (e5m) Work — Test: `cargo test`\n  - Req: §1 · Ngoài phạm vi: keep\n  - Chạm: `a.rs`\n  - Neo & Công cụ: `Edit` on `a.rs`\n  - Trước → Sau: a → b\n  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok\n  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert ok`\n", // i18n-allow
    );
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--by", "ok"]), &tmp), 0);
    let st = read_json_file(&tmp);
    assert_eq!(st["phase"], json!("implement"));
    assert_eq!(st["implement_mode"], json!("subagent"));
    let md = fs::read_to_string(tmp.join("docs").join("tdq").join("STATE.md")).unwrap();
    assert!(md.contains("schema 6") && md.contains("tdq state") && md.contains("tdq_state.py"));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_init_defaults_to_analyze_and_supports_phase_idle() {
    let tmp = std::env::temp_dir().join(format!("tdq_state_init_ph_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1700-init-ph", "full"]), &tmp), 0);
    let st = read_json_file(&tmp);
    assert_eq!(st["phase"], json!("analyze"));
    assert_eq!(st["phase_history"].as_array().unwrap()[0]["phase"], json!("analyze"));
    assert!(is_unfinished_state(&st));

    assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1701-init-idle", "full", "--phase", "idle"]), &tmp), 0);
    let st2 = read_json_file(&tmp);
    assert_eq!(st2["phase"], json!("idle"));
    assert_eq!(st2["phase_history"].as_array().unwrap()[0]["phase"], json!("idle"));
    assert_ne!(run_state_cmd(&s_args(&["init", "2026-12-13-1702-bad-ph", "full", "--phase", "spec"]), &tmp), 0);
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_set_brief_file_disk_check_and_phase_spec_r21_gate() {
    let slug = "2026-12-13-1710-gate-full";
    let tmp = std::env::temp_dir().join(format!("tdq_state_r21_full_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/.tdq-runtime")).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--bo-qua-lsp", "unit test"]), &tmp), 0);

    // Missing brief file on disk blocked for >= R21_MOC
    let brief_rel = format!("docs/tdq/brief/{}.md", slug);
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 1);

    // Old-Brief replay from another slug is blocked even if file exists
    let old_brief = "docs/tdq/brief/2026-11-01-0900-old-valid.md";
    fs::write(tmp.join(old_brief), "# Old Brief\n").unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", old_brief)]), &tmp), 1);

    // Shallow stub passes set brief_file (exists) but fails set phase=spec (R21)
    fs::write(tmp.join(&brief_rel), "# Brief\n## Nguyên văn\nShort.\n").unwrap(); // i18n-allow
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 1);

    // Valid R21 brief with 0 chat turns blocked until turn-meta has analyze_chat_turns >= 1
    let valid_brief = concat!(
        "# Brief\n## Nguyên văn\nUpgrade plain chat interview gate.\n", // i18n-allow
        "### Phạm vi đã chốt\n- Block ask_question UI globally via Rust PreToolUse hook.\n", // i18n-allow
        "### Giả định & Bẫy\n- Risk one: legacy slugs before R21_MOC must not fail.\n", // i18n-allow
        "## Hỏi đáp\n- Q1: Disable popup globally? -> Yes, hard deny with env override.\n" // i18n-allow
    );
    fs::write(tmp.join(&brief_rel), valid_brief).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 1);

    // Seed analyze_chat_turns=1 in turn-meta -> set phase=spec succeeds
    fs::write(
        tmp.join("docs/tdq/.tdq-runtime/turn-meta-s1.json"),
        format!(r#"{{"analyze_request_slug":"{}","analyze_chat_turns":1,"analyze_chat_wait_sec":12.5}}"#, slug),
    ).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=spec"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["phase"], json!("spec"));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_approve_quick_r21_gate_and_verified_exemption() {
    let slug = "2026-12-13-1720-gate-quick";
    let tmp = std::env::temp_dir().join(format!("tdq_state_r21_quick_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "quick"]), &tmp), 0);
    let quick_plan = "# Quick\n\n## Phân bổ Model & Effort\n- implement: m\n- qc: m\n- report: m\n\n## P1\n- [ ] **T1** (e5m) Work — Test: `cargo test`\n  - Req: §1 · Ngoài phạm vi: keep\n  - Chạm: `a.rs`\n  - Neo & Công cụ: `Edit` on `a.rs`\n  - Trước → Sau: a → b\n  - Tiêu chí chấp nhận (EARS): KHI run PHẢI ok\n  - Logic cốt lõi: ok\n  - Ca góc hiểm & Assert:\n    - Tiêu chí: `assert ok`\n"; // i18n-allow
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), quick_plan).unwrap();

    // Missing brief_file blocked
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &tmp), 1);

    // Valid verified exemption brief with >= 2 risks
    let brief_rel = format!("docs/tdq/brief/{}.md", slug);
    let skip_brief = concat!(
        "# Brief\n<!-- interview-skip: prd — User pasted complete 500-line specification with zero unknowns -->\n",
        "## Nguyên văn\nImplement documented PRD endpoints directly.\n", // i18n-allow
        "### Phạm vi đã chốt\n- Deliver exact API contract from user PRD.\n", // i18n-allow
        "### Giả định & Bẫy\n", // i18n-allow
        "- Risk 1: external webhook latency may exceed timeout budget.\n",
        "- Risk 2: schema migration requires backward compatible nullable column.\n"
    );
    fs::write(tmp.join(&brief_rel), skip_brief).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("brief_file={}", brief_rel)]), &tmp), 0);

    // Without --no-ask-reason or with mismatched reason -> blocked (exit 1)
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go"]), &tmp), 1);
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "followup"]), &tmp), 1);
    // Invalid reason value -> syntax error (exit 2)
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "bogus"]), &tmp), 2);
    // Matching --no-ask-reason prd -> passes (exit 0)
    assert_eq!(run_state_cmd(&s_args(&["approve", "quick", "--by", "go", "--no-ask-reason", "prd"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["quick_approved"], json!(true));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_render_next_includes_runtime_domain_probes_in_analyze() {
    let tmp = std::env::temp_dir().join(format!("tdq_state_probes_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("docs/tdq/.tdq-runtime")).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-13-1730-probes", "full"]), &tmp), 0);
    fs::write(
        tmp.join("docs/tdq/.tdq-runtime/domain-probes.json"),
        r#"{"domain_id":"code-build","probes":["Check blast radius","Confirm rollback plan"]}"#,
    ).unwrap();
    let st = read_json_file(&tmp);
    let out = render_next_output(&tmp, &tmp, &st, false);
    assert!(out.contains("Active domain probes: Check blast radius; Confirm rollback plan"));
    let _ = fs::remove_dir_all(&tmp);
}

fn git_in(dir: &std::path::Path, args: &[&str]) {
    let st = std::process::Command::new("git").args(args).current_dir(dir).status().unwrap();
    assert!(st.success(), "git {:?} failed", args);
}

#[test]
fn test_secondary_lenses_unlimited_and_domain_validated() {
    let tmp = std::env::temp_dir().join(format!("tdq_lenses_t_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    assert_eq!(run_state_cmd(&s_args(&["init", "2026-12-14-1600-lens", "full"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", "secondary_lenses=cto,code-build,security"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["secondary_lenses"], json!(["cto", "code-build", "security"]));
    assert_eq!(run_state_cmd(&s_args(&["set", "secondary_lenses=sec,architect,custom:gdpr,bogus-unknown"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["secondary_lenses"], json!(["security", "cto", "custom:gdpr"]));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_nhanh_goc_idle_and_invalid_refs_rejected() {
    let tmp = std::env::temp_dir().join(format!("tdq_nhanh_goc_t_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp).unwrap();
    git_in(&tmp, &["init"]);
    git_in(&tmp, &["config", "user.name", "t"]);
    git_in(&tmp, &["config", "user.email", "t@t.local"]);
    fs::write(tmp.join("a.txt"), "hi\n").unwrap();
    git_in(&tmp, &["add", "."]);
    git_in(&tmp, &["commit", "-m", "init"]);
    git_in(&tmp, &["branch", "-M", "main"]);

    assert_eq!(run_state_cmd(&s_args(&["init", "2026-11-01-1000-ng", "full"]), &tmp), 0);
    assert_ne!(run_state_cmd(&s_args(&["set", "nhanh_goc=HEAD~0"]), &tmp), 0);
    assert_ne!(run_state_cmd(&s_args(&["set", "nhanh_goc=@{0}"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["approve", "spec", "--legacy", "--by", "ok", "--bo-qua-archify", "t"]), &tmp), 0);
    // Blocked while non-idle after approval
    assert_ne!(run_state_cmd(&s_args(&["set", "nhanh_goc=main"]), &tmp), 0);
    // Allowed once phase == idle (approve plan, report, then enter idle)
    let slug = "2026-11-01-1000-ng";
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--legacy", "--mode", "main", "--by", "ok"]), &tmp), 0);
    fs::create_dir_all(tmp.join("docs/tdq/qc")).unwrap();
    fs::write(tmp.join(format!("docs/tdq/qc/{}.md", slug)), "# QC\nPASS\n").unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=report"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=idle"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", "nhanh_goc=main"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["nhanh_goc"], json!("main"));
    assert_eq!(run_state_cmd(&s_args(&["set", "nhanh_goc=null"]), &tmp), 0);
    assert!(read_json_file(&tmp)["nhanh_goc"].is_null());
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_worktree_diff_sha256_report_ledger_gate_catches_1byte_edit_and_ignores_docs() {
    let tmp = std::env::temp_dir().join(format!("tdq_wd_gate_t_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("src")).unwrap();
    fs::write(tmp.join("src/a.py"), "x = 1\n").unwrap();
    git_in(&tmp, &["init"]);
    git_in(&tmp, &["config", "user.name", "t"]);
    git_in(&tmp, &["config", "user.email", "t@t.local"]);
    git_in(&tmp, &["add", "."]);
    git_in(&tmp, &["commit", "-m", "init"]);

    let slug = "2026-12-14-1600-wd";
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--bo-qua-lsp", "unit"]), &tmp), 0);
    fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/spec")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), "# PLAN\nMode thực thi: main\n\n## P1\n- [x] **T1.1** Work — Test: `echo ok`\n  - Req: M1\n  - Chạm: `src/a.py`\n\n## DoD\n- [ ] Q1 Pass — `echo ok`\n").unwrap(); // i18n-allow
    assert_eq!(run_state_cmd(&s_args(&["set", "spec_approved=true"]), &tmp), 1); // sanity
    // Seed approved build state + ledger directly
    let sha = crate::storage::canonical_plan_sha256(&tmp.join(format!("docs/tdq/plan/{}.md", slug))).unwrap();
    let (_lp, core_sha) = crate::storage::mint_spec_ledger(&tmp, slug, &format!("docs/tdq/plan/{}.md", slug), &sha).unwrap();
    let st = json!({
        "schema_version": 6, "active_request": slug, "lane": "full", "work_kind": "build",
        "phase": "qc", "spec_approved": true, "plan_approved": true, "implement_mode": "main",
        "plan_file": format!("docs/tdq/plan/{}.md", slug), "plan_sha256": sha,
        "plan_descriptor": {"spec_ledger_sha256": core_sha}
    });
    fs::write(tmp.join("docs/tdq/state.json"), serde_json::to_string_pretty(&st).unwrap()).unwrap();

    let head = crate::storage::read_git_head(&tmp);
    let wd1 = compute_worktree_diff_sha256(&tmp).unwrap();
    let lpath = crate::storage::spec_ledger_path(&tmp, slug);
    let mut ledger: Value = serde_json::from_str(&fs::read_to_string(&lpath).unwrap()).unwrap();
    for entry in ledger["entries"].as_array_mut().unwrap() {
        entry["receipt"] = json!({"exit": 0, "output_sha256": "abc123", "git_head": head, "worktree_diff_sha256": wd1});
    }
    fs::write(&lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();

    // Writing docs/tdq/ and docs/workinglog/ uncommitted MUST keep gate green!
    fs::create_dir_all(tmp.join("docs/workinglog")).unwrap();
    fs::write(tmp.join("docs/workinglog/today.md"), "uncommitted log\n").unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/qc")).unwrap();
    fs::write(tmp.join(format!("docs/tdq/qc/{}.md", slug)), "# QC\nPASS\n").unwrap();
    assert_eq!(check_report_ledger_gate(&tmp, &read_json_file(&tmp)), 0);

    // 1-byte source edit post-verify MUST block report gate even without commit!
    fs::write(tmp.join("src/a.py"), "x = 2\n").unwrap();
    assert_ne!(check_report_ledger_gate(&tmp, &read_json_file(&tmp)), 0);

    // SPE-6 fail-closed: receipt lacking worktree_diff_sha256/cone_diff_sha256 in .git MUST be rejected,
    // and mismatched git_head with updated worktree_diff_sha256 also MUST fail.
    for entry in ledger["entries"].as_array_mut().unwrap() {
        entry["receipt"] = json!({"exit": 0, "output_sha256": "abc123", "git_head": head});
    }
    fs::write(&lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();
    assert_ne!(check_report_ledger_gate(&tmp, &read_json_file(&tmp)), 0);
    let wd2 = compute_worktree_diff_sha256(&tmp).unwrap();
    for entry in ledger["entries"].as_array_mut().unwrap() {
        entry["receipt"] = json!({"exit": 0, "output_sha256": "abc123", "git_head": head, "worktree_diff_sha256": wd2});
    }
    fs::write(&lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();
    assert_eq!(check_report_ledger_gate(&tmp, &read_json_file(&tmp)), 0);
    for entry in ledger["entries"].as_array_mut().unwrap() {
        entry["receipt"] = json!({"exit": 0, "output_sha256": "abc123", "git_head": "deadbeef", "worktree_diff_sha256": wd2});
    }
    fs::write(&lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();
    assert_ne!(check_report_ledger_gate(&tmp, &read_json_file(&tmp)), 0);
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_reopen_spec_pause_clear_back_edge_and_mode_bounce() {
    let tmp = std::env::temp_dir().join(format!("tdq_life_edge_t_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let slug = "2026-10-12-1000-life";
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--bo-qua-lsp", "unit test"]), &tmp), 0);
    fs::create_dir_all(tmp.join("docs/tdq/brief")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/spec")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/.tdq-runtime")).unwrap();
    fs::write(tmp.join(format!("docs/tdq/spec/{}.md", slug)), "# SPEC\n\n## 1. Scope\nDemo.\n").unwrap();
    fs::write(tmp.join(format!("docs/tdq/plan/{}.md", slug)), "# PLAN\nMode thực thi: main hoặc subagent\n\n## P1\n- [x] **T1** Work — Test: `echo ok`\n").unwrap(); // i18n-allow

    // Seed turn-meta and verify spec -> analyze back-edge resets analyze_chat_turns
    fs::write(
        tmp.join("docs/tdq/.tdq-runtime/turn-meta-s1.json"),
        format!(r#"{{"analyze_request_slug":"{}","analyze_chat_turns":3,"last_analyze_stop_ts":"2026-10-12T00:00:00Z"}}"#, slug),
    ).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("spec_file=docs/tdq/spec/{}.md", slug), "phase=spec"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=analyze"]), &tmp), 0);
    let tm: Value = serde_json::from_str(&fs::read_to_string(tmp.join("docs/tdq/.tdq-runtime/turn-meta-s1.json")).unwrap()).unwrap();
    assert_eq!(tm["analyze_chat_turns"], json!(0));
    assert!(tm.get("last_analyze_stop_ts").is_none());

    // Approve spec -> plan (ambiguous mode bounces cleanly to phase=mode, then --mode settles to implement)
    assert_eq!(run_state_cmd(&s_args(&["approve", "spec", "--legacy", "--by", "ok", "--bo-qua-archify", "t"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["set", &format!("plan_file=docs/tdq/plan/{}.md", slug), "phase=plan"]), &tmp), 0);
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--legacy", "--by", "ok"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["phase"], json!("mode"));
    assert_eq!(run_state_cmd(&s_args(&["approve", "plan", "--legacy", "--mode", "subagent", "--by", "pick"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["phase"], json!("implement"));
    assert_eq!(read_json_file(&tmp)["implement_mode"], json!("subagent"));

    // Pause clears cleanly when transitioning to qc
    assert_eq!(run_state_cmd(&s_args(&["pause", "--loai", "mat-truy-cap", "--ly-do", "blocked"]), &tmp), 0);
    assert!(read_json_file(&tmp)["implement_pause"].is_object());
    assert_eq!(run_state_cmd(&s_args(&["set", "phase=qc"]), &tmp), 0);
    assert!(read_json_file(&tmp)["implement_pause"].is_null());

    // reopen-spec requires --by and clears spec_approved + plan_approved + sets phase=spec
    assert_eq!(run_state_cmd(&s_args(&["reopen-spec"]), &tmp), 2);
    assert_eq!(run_state_cmd(&s_args(&["reopen-spec", "--by", "user revised scope"]), &tmp), 0);
    let reopened = read_json_file(&tmp);
    assert_eq!(reopened["spec_approved"], json!(false));
    assert_eq!(reopened["plan_approved"], json!(false));
    assert_eq!(reopened["phase"], json!("spec"));
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_escalate_inline_fix_mints_ledger_and_breaker_resets_telemetry() {
    let tmp = std::env::temp_dir().join(format!("tdq_esc_brk_t_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let slug = "2026-12-14-1600-esc";
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--kind", "investigate"]), &tmp), 0);
    fs::create_dir_all(tmp.join("docs/tdq/spec")).unwrap();
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    fs::write(tmp.join(format!("docs/tdq/spec/{}.md", slug)), "# SPEC\n\n## 1. Scope\nDemo.\n").unwrap();
    let plan_rel = format!("docs/tdq/plan/{}.md", slug);
    fs::write(tmp.join(&plan_rel), "# PLAN\n\n## P1\n- [x] **T1** Fix — Test: `echo ok`\n  - Req: M1\n  - Chạm: `src/a.rs`\n\n## DoD\n- [ ] Q1 Pass — `echo ok`\n").unwrap(); // i18n-allow
    let sha = crate::storage::canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
    let mut seeded = read_json_file(&tmp);
    seeded["spec_approved"] = json!(true);
    seeded["plan_approved"] = json!(true);
    seeded["implement_mode"] = json!("main");
    seeded["phase"] = json!("implement");
    seeded["spec_file"] = json!(format!("docs/tdq/spec/{}.md", slug));
    seeded["plan_file"] = json!(plan_rel);
    seeded["plan_sha256"] = json!(sha);
    seeded["plan_descriptor"] = json!({"target":"plan","version":1});
    fs::write(tmp.join("docs/tdq/state.json"), serde_json::to_string_pretty(&seeded).unwrap()).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["escalate-to-build", "--inline-fix", "--by", "need code fix"]), &tmp), 0);
    let st = read_json_file(&tmp);
    assert_eq!(st["work_kind"], json!("build"));
    assert!(st["plan_descriptor"]["spec_ledger_sha256"].as_str().is_some_and(|s| !s.is_empty()));

    // Breaker opens at 3 failures; reset-breaker closes + archives active telemetry
    for _ in 0..3 {
        let _ = record_p0_failure(&tmp, &tmp, "verify fail").unwrap();
    }
    assert_eq!(read_json_file(&tmp)["p0_runtime"]["breaker"]["open"], json!(true));
    fs::write(tmp.join("docs/tdq/.tdq-agent-telemetry.jsonl"), format!("{{\"slug\":\"{}\",\"tokens\":500}}\n", slug)).unwrap();
    assert_eq!(run_state_cmd(&s_args(&["reset-breaker"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["p0_runtime"]["breaker"]["open"], json!(false));
    assert!(!tmp.join("docs/tdq/.tdq-agent-telemetry.jsonl").exists());
    assert!(tmp.join("docs/tdq/.tdq-runtime/telemetry-reset-archive.jsonl").is_file());
    let _ = fs::remove_dir_all(&tmp);
}

#[test]
fn test_hub_backup_isolated_index_exec_mode_brand_new_and_1file_lech_bac_rollback() {
    use std::process::Command;

    let tmp = std::env::temp_dir().join(format!("tdq_hub_bkp_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(tmp.join("scripts")).unwrap();
    fs::create_dir_all(tmp.join("src")).unwrap();
    fs::write(tmp.join("Cargo.toml"), "[package]\nname=\"demo\"\nversion=\"0.1.0\"\n").unwrap();
    fs::write(tmp.join("scripts/tdq_verify.py"), "#!/usr/bin/env python3\nprint('orig')\n").unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(tmp.join("scripts/tdq_verify.py"), fs::Permissions::from_mode(0o755)).unwrap();
    }
    fs::write(tmp.join("src/a.py"), "x = 1\n").unwrap();
    for g in [
        ["init", "-b", "main"].as_slice(),
        ["config", "user.email", "t@t.com"].as_slice(),
        ["config", "user.name", "t"].as_slice(),
        ["add", "."].as_slice(),
        ["commit", "-m", "base"].as_slice(),
    ] {
        assert!(Command::new("git").args(g).current_dir(&tmp).output().unwrap().status.success());
    }
    let head0 = String::from_utf8_lossy(&Command::new("git").args(["rev-parse", "HEAD"]).current_dir(&tmp).output().unwrap().stdout).trim().to_string();

    let slug = "2026-12-15-1000-bkp";
    assert_eq!(run_state_cmd(&s_args(&["init", slug, "full", "--bo-qua-lsp", "unit test"]), &tmp), 0);
    fs::create_dir_all(tmp.join("docs/tdq/plan")).unwrap();
    let plan_rel = format!("docs/tdq/plan/{slug}.md");
    fs::write(
        tmp.join(&plan_rel),
        "- [x] **T1.1** A — Test: `echo ok`\n  - Req: M1\n  - Chạm: `src/a.py`\n  - Dự phòng: `echo fb`\n\n## DoD\n- [ ] Q1 Global — `echo q1`\n",
    ).unwrap();
    let psha = crate::storage::canonical_plan_sha256(&tmp.join(&plan_rel)).unwrap();
    let (lpath, _csha) = crate::storage::mint_spec_ledger(&tmp, slug, &plan_rel, &psha).unwrap();
    let mut ledger: crate::storage::SpecLedger = serde_json::from_str(&fs::read_to_string(&lpath).unwrap()).unwrap();
    for e in &mut ledger.entries {
        e.receipt = Some(json!({"exit": 0, "output_sha256": "abc"}));
    }
    fs::write(&lpath, serde_json::to_string_pretty(&ledger).unwrap()).unwrap();

    // Extended lech add (--ledger-id, --waiver-kind) + reject invalid secret/missing on hub-backup
    assert_eq!(run_state_cmd(&s_args(&["lech", "add", "--kind", "metric", "--q", "Q3", "--nguong", "1", "--do", "2", "--chon", "1.5", "--ly-do", "ok", "--ledger-id", "M1", "--waiver-kind", "threshold_delta"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["lech_spec"][0]["waiver_kind"], json!("threshold_delta"));
    assert_eq!(read_json_file(&tmp)["lech_spec"][0]["ledger_entry_id"], json!("M1"));
    assert_ne!(run_state_cmd(&s_args(&["lech", "hub-backup", "--file", ".env", "--reason", "bad"]), &tmp), 0);

    // Dirty unrelated file + staged index change stay 100% preserved across hub-backup & lech bac
    fs::write(tmp.join("src/a.py"), "x = 2 # keep me\n").unwrap();
    fs::write(tmp.join("src/staged.py"), "s = 1\n").unwrap();
    assert!(Command::new("git").args(["add", "src/staged.py"]).current_dir(&tmp).output().unwrap().status.success());

    // Backup tracked executable hub + idempotency
    assert_eq!(run_state_cmd(&s_args(&["lech", "hub-backup", "--file", "scripts/tdq_verify.py", "--reason", "qc fix"]), &tmp), 0);
    let st_after = read_json_file(&tmp);
    let hub_item = st_after["lech_spec"].as_array().unwrap().last().unwrap().clone();
    let hub_id = hub_item["id"].as_i64().unwrap();
    assert_eq!(hub_item["kind"], json!("hub_scope"));
    assert_eq!(hub_item["existed_at_backup"], json!(true));
    #[cfg(unix)]
    assert_eq!(hub_item["pre_edit_mode"], json!("100755"));
    #[cfg(not(unix))]
    assert_eq!(hub_item["pre_edit_mode"], json!("100644"));
    assert_eq!(run_state_cmd(&s_args(&["lech", "hub-backup", "--file", "scripts/tdq_verify.py", "--reason", "dup"]), &tmp), 0);
    assert_eq!(read_json_file(&tmp)["lech_spec"].as_array().unwrap().len(), 2);

    // Backup brand-new nonexistent Hub file
    assert_eq!(run_state_cmd(&s_args(&["lech", "hub-backup", "--file", "bin/tdq-dispatch-new", "--reason", "new hub"]), &tmp), 0);
    let st_new = read_json_file(&tmp);
    let new_item = st_new["lech_spec"].as_array().unwrap().last().unwrap().clone();
    let new_id = new_item["id"].as_i64().unwrap();
    assert_eq!(new_item["existed_at_backup"], json!(false));
    assert!(new_item["pre_edit_blob_sha"].is_null());

    // Simulate edits, shift phase=qc, run lech bac on both -> restores 1 file, wipes ALL receipts on Hub, demotes qc->implement, keeps dirty/staged/HEAD!
    fs::write(tmp.join("scripts/tdq_verify.py"), "tampered\n").unwrap();
    fs::create_dir_all(tmp.join("bin")).unwrap();
    fs::write(tmp.join("bin/tdq-dispatch-new"), "binary").unwrap();
    let mut s_qc = read_json_file(&tmp);
    s_qc["phase"] = json!("qc");
    fs::write(tmp.join("docs/tdq/state.json"), serde_json::to_string_pretty(&s_qc).unwrap()).unwrap();

    assert_eq!(run_state_cmd(&s_args(&["lech", "bac", &hub_id.to_string(), "--by", "revert hub"]), &tmp), 0);
    assert!(fs::read_to_string(tmp.join("scripts/tdq_verify.py")).unwrap().contains("print('orig')"));
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        assert_ne!(fs::metadata(tmp.join("scripts/tdq_verify.py")).unwrap().permissions().mode() & 0o111, 0);
    }
    let st_demoted = read_json_file(&tmp);
    assert_eq!(st_demoted["phase"], json!("implement"));
    assert_eq!(st_demoted["phase_history"].as_array().unwrap().last().unwrap()["phase"], json!("implement"));
    let lg_after: crate::storage::SpecLedger = serde_json::from_str(&fs::read_to_string(&lpath).unwrap()).unwrap();
    assert!(lg_after.entries.iter().all(|e| e.receipt.is_none() && e.fallback_receipt.is_none()));

    // Non-Hub glob invalidation wipes matching glob entries (src/**) while sparing unrelated (other/**)
    let mut lg_glob = lg_after;
    lg_glob.entries.push(crate::storage::SpecLedgerEntry {
        id: "M2".into(), kind: "M".into(), owner_task: "T1.2".into(),
        allowed_files: vec!["src/**".into()], test_cmd: "echo 2".into(), cmd_sha256: "b".into(),
        receipt: Some(json!({"exit": 0})), touches_hub: false, related_tests: vec![],
        fallback_cmd: None, fallback_cmd_sha256: None, fallback_receipt: Some(json!({"exit": 0})),
    });
    lg_glob.entries.push(crate::storage::SpecLedgerEntry {
        id: "M3".into(), kind: "M".into(), owner_task: "T1.3".into(),
        allowed_files: vec!["other/**".into()], test_cmd: "echo 3".into(), cmd_sha256: "c".into(),
        receipt: Some(json!({"exit": 0})), touches_hub: false, related_tests: vec![],
        fallback_cmd: None, fallback_cmd_sha256: None, fallback_receipt: None,
    });
    crate::storage::write_spec_ledger_atomic(&lpath, &lg_glob).unwrap();
    lifecycle::invalidate_ledger_on_lech_bac(&tmp, Some(slug), "src/sub/deep.py");
    let lg_glob_after: crate::storage::SpecLedger = serde_json::from_str(&fs::read_to_string(&lpath).unwrap()).unwrap();
    assert!(lg_glob_after.entries.iter().find(|e| e.id == "M2").unwrap().receipt.is_none());
    assert!(lg_glob_after.entries.iter().find(|e| e.id == "M2").unwrap().fallback_receipt.is_none());
    assert!(lg_glob_after.entries.iter().find(|e| e.id == "M3").unwrap().receipt.is_some());

    // Rollback brand-new Hub file removes file + is idempotent when called cleanly / already absent
    assert_eq!(run_state_cmd(&s_args(&["lech", "bac", &new_id.to_string(), "--by", "remove new"]), &tmp), 0);
    assert!(!tmp.join("bin/tdq-dispatch-new").exists());
    assert_eq!(run_state_cmd(&s_args(&["lech", "bac", &new_id.to_string(), "--by", "idempotent unlink"]), &tmp), 0);
    assert_eq!(fs::read_to_string(tmp.join("src/a.py")).unwrap(), "x = 2 # keep me\n");
    let head1 = String::from_utf8_lossy(&Command::new("git").args(["rev-parse", "HEAD"]).current_dir(&tmp).output().unwrap().stdout).trim().to_string();
    assert_eq!(head0, head1);
    let out_diff = Command::new("git").args(["diff", "--cached", "--name-only"]).current_dir(&tmp).output().unwrap();
    let staged = String::from_utf8_lossy(&out_diff.stdout);
    assert!(staged.contains("src/staged.py"));

    let _ = fs::remove_dir_all(&tmp);
}
