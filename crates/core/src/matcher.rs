use std::cmp::Ordering;
use std::collections::{BTreeMap, HashSet};

use thiserror::Error;

use crate::{
    CandidateRetriever, CandidateSpan, ConceptStore, IncompatibleCaseOptions, InvalidToken,
    InvertedIndex, Measure, SimpleTokenizer, SpanRules, Token, Tokenizer,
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
    /// Require at least one of these semantic types. None accepts every concept.
    pub accepted_semtypes: Option<HashSet<String>>,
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
            accepted_semtypes: None,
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
    /// Sorted distinct semantic types of this concept.
    pub semantic_types: Vec<String>,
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
}

/// A single vocabulary and its in-memory candidate index.
pub struct Matcher {
    store: ConceptStore,
    index: InvertedIndex,
}

impl Matcher {
    /// Build the retrieval index for a loaded vocabulary.
    pub fn new(store: ConceptStore) -> Self {
        Self {
            index: InvertedIndex::new(&store),
            store,
        }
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
        let normalize = self
            .store
            .options()
            .query_normalizer(options.keep_uppercase)?;
        let mut groups = Vec::new();
        options.span_rules.visit_spans(
            text,
            tokens,
            options.window,
            options.min_match_length,
            options.ignore_syntax,
            |span| {
                let group = self.match_span(&span, &normalize(&span.text), options);
                if !group.is_empty() {
                    groups.push((span.char_length, group));
                }
            },
        )?;
        if options.best_match {
            select_best(&mut groups, options.overlapping_criteria);
        }
        Ok(groups.into_iter().map(|(_, entries)| entries).collect())
    }

    fn match_span(
        &self,
        span: &CandidateSpan<'_>,
        query: &str,
        options: &MatchOptions,
    ) -> MatchGroup {
        let mut best = BTreeMap::new();
        for term_id in self
            .index
            .retrieve(query, options.measure, options.threshold)
        {
            let Some(term) = self.store.term(term_id) else {
                continue;
            };
            let score = options.measure.reported_similarity(query, term);
            if score == 0.0 {
                continue;
            }
            for (id, preferred, types) in self.store.concepts(term_id) {
                if options
                    .accepted_semtypes
                    .as_ref()
                    .is_some_and(|filter| !types.iter().any(|ty| filter.contains(ty)))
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
                    semantic_types: types.to_vec(),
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
        entries
    }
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
        let matcher = Matcher::new(store);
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
}
