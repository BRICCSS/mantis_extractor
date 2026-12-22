//! Mantis Extractor: fast concept extraction from text.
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
//!
//! # Index formats
//!
//! An index records its index format, [`INDEX_FORMAT_VERSION`], which is a whole number separate
//! from the library's [`VERSION`]. A library opens the formats from [`OLDEST_READABLE_FORMAT`] to
//! [`INDEX_FORMAT_VERSION`], so a new library version doesn't by itself require a rebuild. The
//! format goes up only when an index built before a change would fail to open or would give
//! different results (R2.10).
//!
//! Term normalization uses the Rust toolchain's Unicode tables (for lowercasing and trimming) and
//! the versions of `deunicode` and `unicode-normalization` that the program was built with. Each
//! release of this library pins those in its lock file and tests them. A program that depends on
//! this crate resolves them itself, so its tables can differ. An index shared between programs
//! should be opened by a build of the same release that built it, or rebuilt by the program that
//! opens it.

// The only unsafe code maps an index file; see `index::storage::map_file`.
#![deny(unsafe_code)]
#![warn(missing_docs)]

mod extractor;
mod index;
mod mapping;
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
pub use index::{
    DEFAULT_PREFIX_FILTER, Damaged, IndexError, IndexInfo, IndexOptions, MAX_CATEGORIES,
    MAX_CONCEPTS, MAX_TERMS, build_index, build_index_with, check_source_name, read_index_info,
    validate_index,
};
pub use mapping::{LoadError, Mapping, MappingError, load_mapping, load_mapping_from};
pub use matcher::{
    DEFAULT_THRESHOLD, MatchEntry, MatchError, MatchGroup, MatchOptions, Matcher,
    OverlappingCriteria,
};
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

/// Version of this library. Indexes record the version that built them, as information only:
/// opening an index never compares it (R2.10).
pub const VERSION: &str = env!("CARGO_PKG_VERSION");

/// The index format this library writes (R2.10). It is a whole number, separate from
/// [`VERSION`], and goes up only when an index built before a change would fail to open or would
/// give different results. Index format 0 is the format of the first release, 0.1.0, and of
/// the pre-release builds from 0.0.3 on.
pub const INDEX_FORMAT_VERSION: u32 = 0;

/// The oldest index format this library opens. It opens the formats from this one to
/// [`INDEX_FORMAT_VERSION`], and no others.
pub const OLDEST_READABLE_FORMAT: u32 = 0;

#[cfg(test)]
mod tests {
    use super::{INDEX_FORMAT_VERSION, OLDEST_READABLE_FORMAT, VERSION};

    #[test]
    fn version_matches_cargo_package() {
        assert_eq!(VERSION, env!("CARGO_PKG_VERSION"));
        assert!(!VERSION.is_empty());
    }

    #[test]
    fn index_format_is_0() {
        // M13: index format 0, which the first release keeps (maintainer, 2026-12-22).
        assert_eq!((OLDEST_READABLE_FORMAT, INDEX_FORMAT_VERSION), (0, 0));
    }
}
