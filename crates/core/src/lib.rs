//! Speed Metal Oxide: fast concept extraction from text.
//!
//! This crate holds all matching logic. It has no Python or spaCy
//! dependencies (requirements R2.2 and R3.2), so it can be used directly
//! from Rust and wrapped for other languages.
//!
//! A vocabulary can be matched in memory ([`Matcher::new`]) or built once into an index file
//! ([`build_index`]) and opened by any number of processes ([`Matcher::open`]). Index data
//! files are memory-mapped: never modify one in place while it is open.
//!
//! Several vocabularies are matched together by an [`Extractor`]: each [`Source`] is a shared
//! [`Vocabulary`] with its own settings, and the text is tokenized and windowed once (D1).

// The only unsafe code maps an index file; see `index::storage::map_file`.
#![deny(unsafe_code)]
#![warn(missing_docs)]

mod extractor;
mod geonames;
mod index;
mod matcher;
mod ngrams;
mod normalize;
mod retrieve;
mod rrf;
mod similarity;
mod spans;
mod store;
#[cfg(test)]
mod test_support;
mod tokens;
mod vocabulary;

pub use extractor::{
    CallOptions, CrossSource, Extractor, ExtractorBuilder, ExtractorError, Source, SourceGroup,
    SourceOptions,
};
pub use geonames::{
    GeoNamesError, GeoNamesFileError, GeoNamesOptions, GeoNamesRowError, InvalidFeatureClass,
    check_feature_class, load_geonames, load_geonames_files,
};
pub use index::{
    Damaged, IndexError, IndexInfo, MAX_CATEGORIES, MAX_CONCEPTS, MAX_TERMS, build_index,
    check_source_name, read_index_info, validate_index,
};
pub use matcher::{MatchEntry, MatchError, MatchGroup, MatchOptions, Matcher, OverlappingCriteria};
pub use normalize::{BuildOptions, IncompatibleCaseOptions};
pub use retrieve::{CandidateRetriever, InvertedIndex, RetrievalAlgorithm};
pub use rrf::{RrfError, RrfFileError, load_rrf, load_rrf_files};
pub use similarity::Measure;
pub use spans::{
    CandidateSpan, InvalidToken, QUICKUMLS_DASHES, QUICKUMLS_NEGATIONS, SpanRules,
    collect_stopwords,
};
pub use store::{ConceptStore, ConceptStoreBuilder};
pub use tokens::{CharOffsets, SimpleTokenizer, Token, Tokenizer, byte_to_char_offset};
pub use vocabulary::Vocabulary;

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
