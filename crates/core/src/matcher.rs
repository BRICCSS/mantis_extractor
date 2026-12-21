use std::cmp::Ordering;
use std::collections::HashSet;
use std::path::Path;

use thiserror::Error;

use crate::extractor::{Run, Settings, run};
use crate::index::{Damaged, IndexError};
use crate::{
    CallOptions, ConceptStore, IncompatibleCaseOptions, IndexOptions, InvalidToken, Measure,
    RetrievalAlgorithm, SimpleTokenizer, SpanRules, Token, Tokenizer, Vocabulary,
};

/// Which property takes priority when two matching spans overlap.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum OverlappingCriteria {
    /// Higher similarity of the group's first entry, then longer original character interval.
    /// Which entry is first depends on `rank_by_similarity`: by default it has the highest
    /// similarity. With the option off it is the highest by similarity plus one for a preferred
    /// term, so it can be a preferred term with a lower similarity than another entry
    /// (reference §§6–7).
    #[default]
    Score,
    /// Longer original character interval, then higher similarity of the group's first entry.
    Length,
}

impl std::str::FromStr for OverlappingCriteria {
    type Err = &'static str;

    fn from_str(name: &str) -> Result<Self, Self::Err> {
        match name {
            "score" => Ok(Self::Score),
            "length" => Ok(Self::Length),
            _ => Err("overlapping_criteria must be score or length"),
        }
    }
}

/// The default retrieval threshold of [`MatchOptions`] and
/// [`SourceOptions`](crate::SourceOptions), and of every interface built on them.
///
/// QuickUMLS's default is 0.7. Mantis Extractor starts higher, because at 0.7 the most
/// frequent approximate matches in clinical notes are mostly false positives (D12 item 6).
/// Pass 0.7 explicitly to reproduce QuickUMLS.
pub const DEFAULT_THRESHOLD: f64 = 0.9;

/// Options for a single match call.
#[derive(Clone, Debug)]
pub struct MatchOptions {
    /// Inclusive retrieval threshold in [0, 1]. Defaults to [`DEFAULT_THRESHOLD`] (0.9).
    pub threshold: f64,
    /// Retrieval and reporting measure (default Jaccard).
    pub measure: Measure,
    /// Maximum number of tokens per span (default 5).
    pub window: usize,
    /// Minimum original span length in Unicode scalar values (default 3).
    pub min_match_length: usize,
    /// How to prioritize overlaps (default score).
    pub overlapping_criteria: OverlappingCriteria,
    /// Require at least one of these categories. None accepts every concept.
    pub accepted_categories: Option<HashSet<String>>,
    /// Preserve uppercase queries against a case-sensitive index.
    pub keep_uppercase: bool,
    /// Order a group's entries by similarity first (default true). See
    /// [`SourceOptions::rank_by_similarity`](crate::SourceOptions::rank_by_similarity).
    pub rank_by_similarity: bool,
    /// Greedily keep only nonoverlapping match groups (default true).
    pub best_match: bool,
    /// Enumerate all token windows, bypassing syntax rules (default false).
    pub ignore_syntax: bool,
    /// Lexical and punctuation inputs to syntax-aware window generation.
    pub span_rules: SpanRules,
}

impl Default for MatchOptions {
    fn default() -> Self {
        Self {
            threshold: DEFAULT_THRESHOLD,
            measure: Measure::Jaccard,
            window: 5,
            min_match_length: 3,
            overlapping_criteria: OverlappingCriteria::Score,
            accepted_categories: None,
            keep_uppercase: false,
            rank_by_similarity: true,
            best_match: true,
            ignore_syntax: false,
            span_rules: SpanRules::default(),
        }
    }
}

/// One reported concept for a candidate span.
#[derive(Debug, Clone, PartialEq)]
pub struct MatchEntry {
    /// Inclusive UTF-8 byte offset in the original input.
    pub start: usize,
    /// Exclusive UTF-8 byte offset in the original input.
    pub end: usize,
    /// Candidate text before normalization (syntax-aware windows omit determiners).
    pub span_text: String,
    /// Matched normalized vocabulary term.
    pub term: String,
    /// External concept identifier.
    pub concept_id: String,
    /// Reported set-based score.
    pub similarity: f64,
    /// Sorted distinct categories of this concept.
    pub categories: Vec<String>,
    /// Whether this term is preferred for this concept.
    pub preferred: bool,
}

impl MatchEntry {
    fn rank(&self) -> f64 {
        self.similarity + f64::from(self.preferred)
    }
}

/// QuickUMLS entry order within a group: (similarity + preferred) descending, then concept ID,
/// then term (reference §6).
pub(crate) fn entry_order(a: &MatchEntry, b: &MatchEntry) -> Ordering {
    b.rank()
        .total_cmp(&a.rank())
        .then_with(|| a.concept_id.cmp(&b.concept_id))
        .then_with(|| a.term.cmp(&b.term))
}

/// Similarity-first entry order within a group: similarity descending, then preferred before
/// not preferred, then concept ID, then term.
pub(crate) fn similarity_order(a: &MatchEntry, b: &MatchEntry) -> Ordering {
    b.similarity
        .total_cmp(&a.similarity)
        .then_with(|| b.preferred.cmp(&a.preferred))
        .then_with(|| a.concept_id.cmp(&b.concept_id))
        .then_with(|| a.term.cmp(&b.term))
}

/// All surviving concepts for one span. Groups returned by the matcher are nonempty.
pub type MatchGroup = Vec<MatchEntry>;

/// Invalid match settings or token annotations. Errors never contain query text.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum MatchError {
    /// Threshold was non-finite or outside [0, 1].
    #[error("threshold must be between zero and one")]
    InvalidThreshold,
    /// Uppercase preservation conflicts with the vocabulary build options.
    #[error(transparent)]
    Case(#[from] IncompatibleCaseOptions),
    /// A token did not describe a valid range of the supplied input.
    #[error(transparent)]
    Token(#[from] InvalidToken),
    /// A read from an index that was opened without full validation failed a bounds check.
    #[error("the index is damaged; validate it or rebuild it")]
    DamagedIndex,
}

impl From<Damaged> for MatchError {
    fn from(_: Damaged) -> Self {
        Self::DamagedIndex
    }
}

/// A single vocabulary and its candidate index, built in memory or opened from a file.
///
/// Both paths read the same byte layout through the same code. A matcher opened from a pointer
/// file can pick up a rebuilt index with [`Matcher::reload`]. Matching calls that are already
/// running finish on the index they started with.
///
/// Candidates are found with [`RetrievalAlgorithm::Auto`] unless
/// [`Matcher::with_retrieval`] chooses another. Every algorithm gives the same results.
///
/// A matcher is the one-source case of an [`Extractor`](crate::Extractor), with options passed
/// per call, and runs through the same code.
pub struct Matcher {
    vocabulary: Vocabulary,
}

impl Matcher {
    /// Build the retrieval index for a loaded vocabulary in memory.
    ///
    /// # Errors
    ///
    /// [`IndexError::Limit`] if the vocabulary exceeds a limit of the index format: more than
    /// [`crate::MAX_TERMS`] distinct normalized terms, [`crate::MAX_CONCEPTS`] concepts or
    /// [`crate::MAX_CATEGORIES`] categories.
    pub fn new(store: ConceptStore) -> Result<Self, IndexError> {
        Vocabulary::new(store).map(|vocabulary| Self { vocabulary })
    }

    /// [`Matcher::new`] with a choice of what the index stores. Results don't change.
    ///
    /// # Errors
    ///
    /// As for [`Matcher::new`].
    pub fn new_with(store: ConceptStore, options: &IndexOptions) -> Result<Self, IndexError> {
        Vocabulary::new_with(store, options).map(|vocabulary| Self { vocabulary })
    }

    /// Open an index file built by [`build_index`](crate::build_index).
    ///
    /// `path` is normally the pointer file. A pointer whose record of the last full check
    /// matches its data file is trusted: only the header and section table are checked, and
    /// every read stays bounds-checked. Otherwise, or with `validate`, the checksum and the
    /// whole structure are checked first. `path` may also be a data file, which has no record
    /// and is always fully checked; such a matcher can't [`reload`](Matcher::reload).
    ///
    /// The data file is memory-mapped and shared with every other process that opens it.
    /// **Never modify an index data file in place** (for example by copying over it) while any
    /// process has it open: that is undefined behavior. Rebuild with
    /// [`build_index`](crate::build_index), which writes a new data file and swaps the pointer.
    pub fn open(path: impl AsRef<Path>, validate: bool) -> Result<Self, IndexError> {
        Vocabulary::open(path, validate).map(|vocabulary| Self { vocabulary })
    }

    #[cfg(test)]
    pub(crate) fn from_index(index: crate::index::Index) -> Self {
        Self {
            vocabulary: Vocabulary::in_memory(index),
        }
    }

    /// Use this retrieval algorithm for every later match. Results don't change; only speed
    /// does.
    #[must_use]
    pub fn with_retrieval(self, retrieval: RetrievalAlgorithm) -> Self {
        Self {
            vocabulary: self.vocabulary.with_retrieval(retrieval),
        }
    }

    /// The retrieval algorithm this matcher uses.
    pub fn retrieval(&self) -> RetrievalAlgorithm {
        self.vocabulary.retrieval()
    }

    /// Re-read the pointer file and switch to the data file it names, if that changed.
    ///
    /// Returns whether the index changed. A matcher built in memory, or opened from a data file
    /// directly, has nothing to reload and returns `false`. Calls already matching finish on
    /// the old index, which is released when the last of them returns.
    pub fn reload(&self) -> Result<bool, IndexError> {
        self.vocabulary.reload()
    }

    /// Match with the built-in tokenizer, using the same rules as match_tokens.
    pub fn match_text(
        &self,
        text: &str,
        options: &MatchOptions,
    ) -> Result<Vec<MatchGroup>, MatchError> {
        self.match_tokens(text, &SimpleTokenizer.tokenize(text), options)
    }

    /// Match caller-supplied tokens. Within a span each concept keeps its highest
    /// reported score. Equal scores favor a preferred synonym, then the lexical
    /// first term. By default entries sort by similarity descending, preferred
    /// first, concept ID ascending, then term ascending. With
    /// `rank_by_similarity` off they sort by (similarity + preferred) descending,
    /// concept ID ascending, then term ascending, as QuickUMLS does. Best match
    /// uses the first entry's similarity under whichever order is in effect.
    /// Without best_match, groups follow span generation order. With best_match, equal priority keys retain that order.
    pub fn match_tokens(
        &self,
        text: &str,
        tokens: &[Token<'_>],
        options: &MatchOptions,
    ) -> Result<Vec<MatchGroup>, MatchError> {
        let snapshot = self.vocabulary.snapshot();
        let source = Run {
            index: &snapshot.index,
            retrieval: snapshot.retrieval,
            settings: Settings {
                threshold: options.threshold,
                measure: options.measure,
                window: options.window,
                min_match_length: options.min_match_length,
                overlapping_criteria: options.overlapping_criteria,
                accepted_categories: options.accepted_categories.as_ref(),
                keep_uppercase: options.keep_uppercase,
                rank_by_similarity: options.rank_by_similarity,
            },
        };
        let call = CallOptions {
            best_match: options.best_match,
            ignore_syntax: options.ignore_syntax,
        };
        let groups = run(text, tokens, &[source], &options.span_rules, call, None)?;
        Ok(groups.into_iter().map(|group| group.entries).collect())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{BuildOptions, load_rrf};

    #[test]
    fn empty_input_and_invalid_options() {
        // Reference §§2,4–6: validate options even when there are no candidate spans.
        let store = load_rrf(
            &b""[..],
            &b""[..],
            BuildOptions {
                lowercase: true,
                ..Default::default()
            },
        )
        .unwrap();
        let matcher = Matcher::new(store).unwrap();
        let mut options = MatchOptions::default();
        assert!(matcher.match_text("", &options).unwrap().is_empty());
        for threshold in [-0.1, 1.1, f64::NAN] {
            options.threshold = threshold;
            assert_eq!(
                matcher.match_text("", &options),
                Err(MatchError::InvalidThreshold)
            );
        }
        options.threshold = 1.0;
        options.keep_uppercase = true;
        assert_eq!(
            matcher.match_text("", &options),
            Err(MatchError::Case(IncompatibleCaseOptions))
        );
    }

    /// Three concepts: a synonym "amber spindle", a preferred "amber spindles" and a synonym
    /// "spindle". On "amber spindle" the long span finds the synonym at 1.0 and the preferred
    /// term below 1.0; the short span "spindle" finds its synonym at 1.0.
    fn preferred_below_synonym() -> Matcher {
        let conso = "C9000001|ENG|S|L1|PF|S1|N|A1||||SRC|SY|1|amber spindle|0|N||\n\
                     C9000002|ENG|P|L2|PF|S2|Y|A2||||SRC|PT|2|amber spindles|0|N||\n\
                     C9000003|ENG|S|L3|PF|S3|N|A3||||SRC|SY|3|spindle|0|N||\n";
        let sty = "C9000001|T901|A1|Test|AT1||\n\
                   C9000002|T902|A2|Test|AT2||\n\
                   C9000003|T903|A3|Test|AT3||\n";
        let store = load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default()).unwrap();
        Matcher::new(store).unwrap()
    }

    fn concept_ids(group: &MatchGroup) -> Vec<&str> {
        group.iter().map(|e| e.concept_id.as_str()).collect()
    }

    #[test]
    fn rank_by_similarity_is_on_by_default() {
        // D12 item 5: Mantis Extractor orders entries by similarity first unless the
        // caller opts out.
        assert!(MatchOptions::default().rank_by_similarity);
        assert!(crate::SourceOptions::default().rank_by_similarity);
    }

    #[test]
    fn overlap_key_is_the_first_entry_similarity() {
        // QuickUMLS order (rank_by_similarity off). Reference §6 orders a group's entries by
        // similarity + preferred, and §7 ranks groups by their first entry. A preferred term
        // with a lower similarity comes first, so its similarity, not the group's highest, is
        // the group's key.
        let matcher = preferred_below_synonym();
        let quickumls = MatchOptions {
            rank_by_similarity: false,
            ..Default::default()
        };
        let text = "amber spindle";
        let all = matcher
            .match_text(
                text,
                &MatchOptions {
                    best_match: false,
                    ..quickumls.clone()
                },
            )
            .unwrap();
        let long = all.iter().find(|g| g[0].end - g[0].start == 13).unwrap();
        let short = all.iter().find(|g| g[0].span_text == "spindle").unwrap();
        // The long span's first entry is the preferred, less similar term.
        assert_eq!(concept_ids(long), ["C9000002", "C9000001"]);
        assert!(long[0].preferred && long[0].similarity < 1.0);
        assert_eq!(long[1].similarity, 1.0);
        assert_eq!(short[0].similarity, 1.0);
        // Ranked by first entries, "spindle" (1.0) beats "amber spindle" (below 1.0). Ranked by
        // each group's highest similarity, the two would tie and the longer span would win.
        let best = matcher.match_text(text, &quickumls).unwrap();
        assert_eq!(best.len(), 1);
        assert_eq!(best[0][0].span_text, "spindle");
    }

    #[test]
    fn similarity_first_order_changes_the_surviving_span() {
        // D12 item 5, the default: the more similar synonym comes before the preferred term,
        // so the long span's key is 1.0. It ties with "spindle" and the longer span wins
        // (reference §7's tie-break by length), unlike the QuickUMLS order above.
        let matcher = preferred_below_synonym();
        let text = "amber spindle";
        let all = matcher
            .match_text(
                text,
                &MatchOptions {
                    best_match: false,
                    ..Default::default()
                },
            )
            .unwrap();
        let long = all.iter().find(|g| g[0].end - g[0].start == 13).unwrap();
        assert_eq!(concept_ids(long), ["C9000001", "C9000002"]);
        assert_eq!(long[0].similarity, 1.0);
        let best = matcher.match_text(text, &MatchOptions::default()).unwrap();
        assert_eq!(best.len(), 1);
        assert_eq!(best[0][0].span_text, "amber spindle");
        assert_eq!(best[0][0].concept_id, "C9000001");
    }

    #[test]
    fn similarity_first_order_breaks_ties_by_preferred_then_concept_then_term() {
        // D12 item 5: at equal similarity a preferred term comes first; then concept ID and
        // term ascending. With all four entries at 1.0, both orders agree (reference §6).
        let conso = "C9000014|ENG|S|L1|PF|S1|N|A1||||SRC|SY|1|amber spindle|0|N||\n\
                     C9000013|ENG|S|L2|PF|S2|N|A2||||SRC|SY|2|amber spindle|0|N||\n\
                     C9000012|ENG|P|L3|PF|S3|Y|A3||||SRC|PT|3|amber spindle|0|N||\n\
                     C9000011|ENG|S|L4|PF|S4|N|A4||||SRC|SY|4|amber spindle|0|N||\n";
        let sty = "C9000011|T901|A1|Test|AT1||\n\
                   C9000012|T902|A2|Test|AT2||\n\
                   C9000013|T903|A3|Test|AT3||\n\
                   C9000014|T904|A4|Test|AT4||\n";
        let store = load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default()).unwrap();
        let matcher = Matcher::new(store).unwrap();
        let expected = ["C9000012", "C9000011", "C9000013", "C9000014"];
        for rank_by_similarity in [true, false] {
            let options = MatchOptions {
                rank_by_similarity,
                ..Default::default()
            };
            let groups = matcher.match_text("amber spindle", &options).unwrap();
            assert_eq!(groups.len(), 1);
            assert!(groups[0].iter().all(|e| e.similarity == 1.0));
            assert_eq!(concept_ids(&groups[0]), expected, "{rank_by_similarity}");
        }
    }

    #[test]
    fn retrieval_algorithm_is_chosen_by_value() {
        // Reference §§2,5–6: the algorithm changes speed only, never match groups (D13).
        let conso = "C9000001|ENG|P|L1|PF|S1|Y|A1||||SRC|PT|1|amber spindle|0|N||\n\
                     C9000002|ENG|P|L2|PF|S2|Y|A2||||SRC|PT|2|amber spindles|0|N||\n";
        let sty = "C9000001|T901|A1|Test|AT1||\nC9000002|T902|A2|Test|AT2||\n";
        let store = || load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default());
        let default = Matcher::new(store().unwrap()).unwrap();
        assert_eq!(default.retrieval(), RetrievalAlgorithm::Auto);
        let chosen = Matcher::new(store().unwrap())
            .unwrap()
            .with_retrieval(RetrievalAlgorithm::CpMerge);
        assert_eq!(chosen.retrieval(), RetrievalAlgorithm::CpMerge);
        let text = "The amber spindle and amber spindels.";
        for threshold in [0.5, 0.7, 1.0] {
            let options = MatchOptions {
                threshold,
                best_match: false,
                ..Default::default()
            };
            let expected = default.match_text(text, &options).unwrap();
            assert!(!expected.is_empty());
            assert_eq!(chosen.match_text(text, &options).unwrap(), expected);
        }
    }
}
