use std::process::Command;

fn main() {
    println!("cargo:rerun-if-env-changed=TDQ_GIT_SHA");
    if let Ok(env_sha) = std::env::var("TDQ_GIT_SHA") {
        let trimmed = env_sha.trim();
        if !trimmed.is_empty() {
            println!("cargo:rustc-env=TDQ_GIT_SHA={}", trimmed);
            return;
        }
    }
    let sha = Command::new("git")
        .args(["rev-parse", "--short=8", "HEAD"])
        .output()
        .ok()
        .filter(|o| o.status.success())
        .and_then(|o| String::from_utf8(o.stdout).ok())
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| "dev".to_string());
    println!("cargo:rustc-env=TDQ_GIT_SHA={}", sha);
}
