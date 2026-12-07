//! Speed Metal Oxide: fast concept extraction from text.
//!
//! This crate holds all matching logic. It has no Python or spaCy
//! dependencies (requirements R2.2 and R3.2), so it can be used directly
//! from Rust and wrapped for other languages.

#![forbid(unsafe_code)]
#![warn(missing_docs)]

mod matcher;
mod ngrams;
mod normalize;
mod retrieve;
mod rrf;
mod similarity;
mod spans;
mod store;
mod tokens;

pub use matcher::{MatchEntry, MatchError, MatchGroup, MatchOptions, Matcher, OverlappingCriteria};
pub use normalize::{BuildOptions, IncompatibleCaseOptions};
pub use retrieve::{CandidateRetriever, InvertedIndex};
pub use rrf::{RrfError, RrfFileError, load_rrf, load_rrf_files};
pub use similarity::Measure;
pub use spans::{
    CandidateSpan, InvalidToken, QUICKUMLS_DASHES, QUICKUMLS_NEGATIONS, SpanRules,
    collect_stopwords,
};
pub use store::{ConceptStore, ConceptStoreBuilder};
pub use tokens::{CharOffsets, SimpleTokenizer, Token, Tokenizer, byte_to_char_offset};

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
