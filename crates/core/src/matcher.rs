use std::cmp::Ordering;
use std::collections::{BTreeMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError, RwLock};

use thiserror::Error;

use crate::index::{Damaged, Index, IndexError, open_index, reopen_index, unpack_link};
use crate::retrieve::{CpMerge, Faerie};
use crate::{
    CandidateRetriever, CandidateSpan, ConceptStore, IncompatibleCaseOptions, InvalidToken,
    Measure, RetrievalAlgorithm, SimpleTokenizer, SpanRules, Token, Tokenizer,
};

/// Which property takes priority when two matching spans overlap.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum OverlappingCriteria {
    /// Higher reported score, then longer original character interval.
    #[default]
    Score,
    /// Longer original character interval, then higher reported score.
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

/// Options for a single match call.
#[derive(Clone, Debug)]
pub struct MatchOptions {
    /// Inclusive retrieval threshold in [0, 1]. Defaults to 0.7.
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
            threshold: 0.7,
            measure: Measure::Jaccard,
            window: 5,
            min_match_length: 3,
            overlapping_criteria: OverlappingCriteria::Score,
            accepted_categories: None,
            keep_uppercase: false,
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

    fn entry_order(&self, other: &Self) -> Ordering {
        other
            .rank()
            .total_cmp(&self.rank())
            .then_with(|| self.concept_id.cmp(&other.concept_id))
            .then_with(|| self.term.cmp(&other.term))
    }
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
/// Candidates are found with [`RetrievalAlgorithm::CpMerge`] unless
/// [`Matcher::with_retrieval`] chooses another. Every algorithm gives the same results.
pub struct Matcher {
    index: RwLock<Arc<Index>>,
    source: Option<PointerSource>,
    retrieval: RetrievalAlgorithm,
}

/// Where a matcher opened through a pointer file reloads from.
pub(crate) struct PointerSource {
    pointer: PathBuf,
    validate: bool,
    /// The data file in use. The lock also serializes reloads.
    data_file: Mutex<PathBuf>,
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
        Ok(Self::from_index(Index::from_store(&store)?, None))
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
        let opened = open_index(path.as_ref(), validate)?;
        let source = opened.pointer.map(|pointer| PointerSource {
            pointer,
            validate,
            data_file: Mutex::new(opened.data_file),
        });
        Ok(Self::from_index(opened.index, source))
    }

    pub(crate) fn from_index(index: Index, source: Option<PointerSource>) -> Self {
        Self {
            index: RwLock::new(Arc::new(index)),
            source,
            retrieval: RetrievalAlgorithm::default(),
        }
    }

    /// Use this retrieval algorithm for every later match. Results don't change; only speed
    /// does.
    #[must_use]
    pub fn with_retrieval(mut self, retrieval: RetrievalAlgorithm) -> Self {
        self.retrieval = retrieval;
        self
    }

    /// The retrieval algorithm this matcher uses.
    pub fn retrieval(&self) -> RetrievalAlgorithm {
        self.retrieval
    }

    /// Re-read the pointer file and switch to the data file it names, if that changed.
    ///
    /// Returns whether the index changed. A matcher built in memory, or opened from a data file
    /// directly, has nothing to reload and returns `false`. Calls already matching finish on
    /// the old index, which is released when the last of them returns.
    pub fn reload(&self) -> Result<bool, IndexError> {
        let Some(source) = &self.source else {
            return Ok(false);
        };
        let mut data_file = source
            .data_file
            .lock()
            .unwrap_or_else(PoisonError::into_inner);
        let Some((index, new_file)) = reopen_index(&source.pointer, &data_file, source.validate)?
        else {
            return Ok(false);
        };
        *self.index.write().unwrap_or_else(PoisonError::into_inner) = Arc::new(index);
        *data_file = new_file;
        Ok(true)
    }

    fn current(&self) -> Arc<Index> {
        Arc::clone(&self.index.read().unwrap_or_else(PoisonError::into_inner))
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
    /// first term. Entries sort by (similarity + preferred) descending, concept
    /// ID ascending, then term ascending. Without best_match, groups follow span
    /// generation order. With best_match, equal priority keys retain that order.
    pub fn match_tokens(
        &self,
        text: &str,
        tokens: &[Token<'_>],
        options: &MatchOptions,
    ) -> Result<Vec<MatchGroup>, MatchError> {
        if !(0.0..=1.0).contains(&options.threshold) {
            return Err(MatchError::InvalidThreshold);
        }
        let index = self.current();
        let retriever: &dyn CandidateRetriever = match self.retrieval {
            RetrievalAlgorithm::CpMerge => &CpMerge(&index),
            RetrievalAlgorithm::Faerie => &Faerie(&index),
        };
        let (measure, threshold) = (options.measure, options.threshold);
        let per_document = self.retrieval.per_document();
        let normalize = index.options().query_normalizer(options.keep_uppercase)?;
        let mut groups = Vec::new();
        let mut damaged = None;
        // A per-document retriever sees every span first; the others match span by span.
        let mut pending = Vec::new();
        options.span_rules.visit_spans(
            text,
            tokens,
            options.window,
            options.min_match_length,
            options.ignore_syntax,
            |span| {
                if damaged.is_some() {
                    return;
                }
                let query = normalize(&span.text);
                if per_document {
                    pending.push((span, query));
                    return;
                }
                let group = retriever
                    .retrieve(&query, measure, threshold)
                    .and_then(|ids| match_span(&index, &span, &query, ids, options));
                match group {
                    Ok(group) if !group.is_empty() => groups.push((span.char_length, group)),
                    Ok(_) => {}
                    Err(e) => damaged = Some(e),
                }
            },
        )?;
        if let Some(damaged) = damaged {
            return Err(damaged.into());
        }
        if !pending.is_empty() {
            let queries: Vec<&str> = pending.iter().map(|(_, query)| query.as_str()).collect();
            let found = retriever.retrieve_all(&queries, measure, threshold)?;
            for ((span, query), ids) in pending.iter().zip(found) {
                let group = match_span(&index, span, query, ids, options)?;
                if !group.is_empty() {
                    groups.push((span.char_length, group));
                }
            }
        }
        if options.best_match {
            select_best(&mut groups, options.overlapping_criteria);
        }
        Ok(groups.into_iter().map(|(_, entries)| entries).collect())
    }
}

/// Score and group one span's retrieved terms.
fn match_span(
    index: &Index,
    span: &CandidateSpan<'_>,
    query: &str,
    term_ids: Vec<u32>,
    options: &MatchOptions,
) -> Result<MatchGroup, Damaged> {
    let mut best = BTreeMap::new();
    for term_id in term_ids {
        let term_id = usize::try_from(term_id).map_err(|_| Damaged)?;
        let term = index.term(term_id)?;
        let score = options.measure.reported_similarity(query, term);
        if score == 0.0 {
            continue;
        }
        for link in index.links(term_id)?.iter() {
            let (concept, preferred) = unpack_link(link)?;
            let id = index.concept(concept)?;
            let categories = index
                .categories(concept)?
                .iter()
                .map(|category| index.category_name(category))
                .collect::<Result<Vec<_>, _>>()?;
            if options
                .accepted_categories
                .as_ref()
                .is_some_and(|filter| !categories.iter().any(|category| filter.contains(*category)))
            {
                continue;
            }
            let entry = MatchEntry {
                start: span.start,
                end: span.end,
                span_text: span.text.to_string(),
                term: term.to_owned(),
                concept_id: id.to_owned(),
                similarity: score,
                categories: categories.into_iter().map(str::to_owned).collect(),
                preferred,
            };
            let wins = best.get(id).is_none_or(|old: &MatchEntry| {
                entry.similarity > old.similarity
                    || (entry.similarity == old.similarity && entry.entry_order(old).is_lt())
            });
            if wins {
                best.insert(id, entry);
            }
        }
    }
    let mut entries: Vec<_> = best.into_values().collect();
    entries.sort_by(MatchEntry::entry_order);
    Ok(entries)
}

fn select_best(groups: &mut Vec<(usize, MatchGroup)>, criteria: OverlappingCriteria) {
    groups.sort_by(|(a_len, a), (b_len, b)| {
        let by_score = b[0].similarity.total_cmp(&a[0].similarity);
        let by_length = b_len.cmp(a_len);
        match criteria {
            OverlappingCriteria::Score => by_score.then(by_length),
            OverlappingCriteria::Length => by_length.then(by_score),
        }
    });
    let mut intervals = BTreeMap::new();
    groups.retain(|(_, group)| {
        let top = &group[0];
        // Kept intervals are disjoint. Only the last start before our end can conflict.
        if intervals
            .range(..top.end)
            .next_back()
            .is_some_and(|(_, &end)| end > top.start)
        {
            return false;
        }
        intervals.insert(top.start, top.end);
        true
    });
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

    #[test]
    fn retrieval_algorithm_is_chosen_by_value() {
        // Reference §§2,5–6: the algorithm changes speed only, never match groups (D13).
        let conso = "C9000001|ENG|P|L1|PF|S1|Y|A1||||SRC|PT|1|amber spindle|0|N||\n\
                     C9000002|ENG|P|L2|PF|S2|Y|A2||||SRC|PT|2|amber spindles|0|N||\n";
        let sty = "C9000001|T901|A1|Test|AT1||\nC9000002|T902|A2|Test|AT2||\n";
        let store = || load_rrf(conso.as_bytes(), sty.as_bytes(), BuildOptions::default());
        let default = Matcher::new(store().unwrap()).unwrap();
        assert_eq!(default.retrieval(), RetrievalAlgorithm::CpMerge);
        let chosen = Matcher::new(store().unwrap())
            .unwrap()
            .with_retrieval(RetrievalAlgorithm::Faerie);
        assert_eq!(chosen.retrieval(), RetrievalAlgorithm::Faerie);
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
