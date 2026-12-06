//! Speed Metal Oxide: fast concept extraction from text.
//!
//! This crate holds all matching logic. It has no Python or spaCy
//! dependencies (requirements R2.2 and R3.2), so it can be used directly
//! from Rust and wrapped for other languages.

#![forbid(unsafe_code)]
#![warn(missing_docs)]

/// Version of this library. Indexes record the version that built them
/// (requirement R2.10).
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

#[cfg(test)]
mod tests {
    use super::VERSION;

    #[test]
    fn version_matches_cargo_package() {
        assert_eq!(VERSION, env!("CARGO_PKG_VERSION"));
        assert!(!VERSION.is_empty());
    }
}
