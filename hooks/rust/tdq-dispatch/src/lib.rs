//! tdq-dispatch: native hook router and Hot-path dispatcher for Antigravity 2.0.

pub mod anti_hang;
pub mod cli;
pub mod command_parser;
pub mod events;
pub mod lock;
pub mod protocol;
pub mod sandbox;
pub mod storage;

/// Hybrid routing decision returned by Rust event handlers.
#[derive(Debug, Clone, PartialEq)]
pub enum RouteOutcome {
    /// Event was resolved synchronously in Rust Hot-path.
    Decided(protocol::HookDecision),
    /// Complex/unconfigured route falls back to clean no-op allow in v2.0.0.
    DelegatePython,
}

/// Return crate version embedded at compile time.
pub fn version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

/// Return full binary version string with build git SHA for `--version` checks.
pub fn full_version() -> String {
    format!(
        "tdq-dispatch {} ({})",
        env!("CARGO_PKG_VERSION"),
        option_env!("TDQ_GIT_SHA").unwrap_or("dev")
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_version() {
        assert_eq!(version(), env!("CARGO_PKG_VERSION"));
        assert!(!version().is_empty());
        let fv = full_version();
        assert!(fv.starts_with("tdq-dispatch "));
        assert!(fv.contains(version()));
    }
}
