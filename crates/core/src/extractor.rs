//! Several sources over one tokenization (D1).
//!
//! An [`Extractor`] holds an ordered list of named [`Source`]s. Each source is a shared
//! [`Vocabulary`] plus its own [`SourceOptions`]. The text is tokenized and its candidate spans
//! are generated once, with the largest `window` and the smallest `min_match_length` among the
//! sources; each source then matches only the spans its own limits accept. That gives every
//! source exactly the spans it would get alone (see `docs/notes/M5-design-proposal.md`, §1).
//!
//! [`Matcher`](crate::Matcher) runs through the same code as a one-source extractor.

use std::cmp::Ordering;
use std::collections::{BTreeMap, HashSet};
use std::sync::Arc;

use thiserror::Error;

use crate::index::{Damaged, Index, unpack_link};
use crate::matcher::{entry_order, similarity_order};
use crate::vocabulary::Snapshot;
use crate::{
    CandidateRetriever, CandidateSpan, MatchEntry, MatchError, MatchGroup, Measure,
    OverlappingCriteria, RetrievalAlgorithm, SimpleTokenizer, SpanRules, Token, Tokenizer,
    Vocabulary,
};

/// Matching settings of one source, fixed when the extractor is built.
///
/// These are [`MatchOptions`](crate::MatchOptions) without the per-call `best_match` and
/// `ignore_syntax` and without the extractor's span rules. Normalization is not here: it is
/// fixed in each index (R8.4).
#[derive(Clone, Debug)]
pub struct SourceOptions {
    /// Inclusive retrieval threshold in [0, 1]. Defaults to
    /// [`DEFAULT_THRESHOLD`](crate::DEFAULT_THRESHOLD) (0.9).
    pub threshold: f64,
    /// Retrieval and reporting measure (default Jaccard).
    pub measure: Measure,
    /// Maximum number of tokens per span (default 5).
    pub window: usize,
    /// Minimum original span length in Unicode scalar values (default 3).
    pub min_match_length: usize,
    /// How to prioritize overlaps within this source (default score).
    pub overlapping_criteria: OverlappingCriteria,
    /// Require at least one of these categories. None accepts every concept.
    pub accepted_categories: Option<HashSet<String>>,
    /// Preserve uppercase queries against a case-sensitive index.
    pub keep_uppercase: bool,
    /// Order a group's entries by similarity first (default true): similarity descending, then
    /// preferred before not preferred, then concept ID, then term.
    ///
    /// With this off, entries follow QuickUMLS: (similarity + one for a preferred term)
    /// descending, then concept ID, then term (reference §6), so a preferred term can come
    /// before an entry with a higher similarity. Best match ranks a group by its first entry's
    /// similarity under whichever order is in effect (reference §7), so this option can change
    /// which overlapping span survives. Turn it off to reproduce QuickUMLS output (D12).
    pub rank_by_similarity: bool,
}

impl Default for SourceOptions {
    fn default() -> Self {
        Self {
            threshold: crate::DEFAULT_THRESHOLD,
            measure: Measure::Jaccard,
            window: 5,
            min_match_length: 3,
            overlapping_criteria: OverlappingCriteria::Score,
            accepted_categories: None,
            keep_uppercase: false,
            rank_by_similarity: true,
        }
    }
}

/// Options for one extractor call. QuickUMLS passes these per match call (R8.8).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct CallOptions {
    /// Greedily keep only nonoverlapping match groups (default true).
    pub best_match: bool,
    /// Enumerate all token windows, bypassing syntax rules (default false).
    pub ignore_syntax: bool,
}

impl Default for CallOptions {
    fn default() -> Self {
        Self {
            best_match: true,
            ignore_syntax: false,
        }
    }
}

/// How overlaps are resolved across sources when `best_match` is on.
///
/// A mode replaces the within-source pass with one greedy pass over every group from every
/// source. Groups are ranked by the mode's key with a stable sort over the input order (sources
/// in declaration order, each in span-generation order), so ties go to the earlier source and
/// then to the earlier span.
///
/// A group's similarity, here and in [`OverlappingCriteria`](crate::OverlappingCriteria), is
/// that of its first entry. By default entries are ordered by similarity first, so the first
/// entry has the group's highest similarity. With
/// [`rank_by_similarity`](SourceOptions::rank_by_similarity) off, entries are ordered by
/// similarity plus one for a preferred term, so the first entry can be a preferred term with a
/// lower similarity than another entry in the group (reference §§6–7).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CrossSource {
    /// Higher similarity of the group's first entry, then longer character interval. Every
    /// source must use the same measure, so that scores are comparable.
    Score,
    /// Longer character interval, then higher similarity of the group's first entry.
    Length,
    /// Earlier source, then that source's own `overlapping_criteria`.
    SourceOrder,
}

impl std::str::FromStr for CrossSource {
    type Err = &'static str;

    fn from_str(name: &str) -> Result<Self, Self::Err> {
        match name {
            "score" => Ok(Self::Score),
            "length" => Ok(Self::Length),
            "source_order" => Ok(Self::SourceOrder),
            _ => Err("cross_source must be score, length or source_order"),
        }
    }
}

/// A named vocabulary with its own matching settings, before it is added to an extractor.
#[derive(Clone)]
pub struct Source {
    /// The name results report. `None` takes the name stored in the vocabulary's index.
    pub name: Option<String>,
    /// The vocabulary, which other sources and extractors may share.
    pub vocabulary: Arc<Vocabulary>,
    /// This source's matching settings.
    pub options: SourceOptions,
}

impl Source {
    /// A source with default options, named after the vocabulary's stored source name.
    pub fn new(vocabulary: Arc<Vocabulary>) -> Self {
        Self {
            name: None,
            vocabulary,
            options: SourceOptions::default(),
        }
    }

    /// Give the source a name, overriding the one stored in its index.
    #[must_use]
    pub fn named(mut self, name: impl Into<String>) -> Self {
        self.name = Some(name.into());
        self
    }

    /// Replace the source's matching settings.
    #[must_use]
    pub fn with_options(mut self, options: SourceOptions) -> Self {
        self.options = options;
        self
    }
}

/// The match groups of one source for one span.
#[derive(Clone, Debug, PartialEq)]
pub struct SourceGroup {
    /// Position of the source in the extractor; see [`Extractor::source_name`].
    pub source: usize,
    /// The group, exactly as the source alone would report it.
    pub entries: MatchGroup,
}

/// Invalid extractor settings. Sources are named, or numbered from 1 in declaration order when
/// they have no valid name. Errors never contain input text (R12.2).
#[derive(Debug, Error, PartialEq, Eq)]
pub enum ExtractorError {
    /// The source has no name and its index stores none.
    #[error("source {position} has no name; give one, or build its index with a source name")]
    MissingName {
        /// Position of the source, from 1.
        position: usize,
    },
    /// The name is empty or has a character other than `A-Z a-z 0-9 _ - .`.
    #[error(
        "source {position}: the name {name:?} is invalid; use only A-Z, a-z, 0-9, '_', '-' and '.'"
    )]
    InvalidName {
        /// Position of the source, from 1.
        position: usize,
        /// The rejected name.
        name: String,
    },
    /// The source has no name of its own, and the name stored in its index is invalid. Indexes
    /// built since M5 can't store such a name; older ones can.
    #[error(
        "source {position}: the name {name:?} stored in its index is invalid; give the source a name of its own (A-Z, a-z, 0-9, '_', '-' and '.')"
    )]
    InvalidStoredName {
        /// Position of the source, from 1.
        position: usize,
        /// The name stored in the index.
        name: String,
    },
    /// Two names are equal ignoring ASCII case.
    #[error("source {position}: the name {name} is already used (names ignore case)")]
    DuplicateName {
        /// Position of the second source, from 1.
        position: usize,
        /// Its name.
        name: String,
    },
    /// A threshold was non-finite or outside [0, 1].
    #[error("source {source_name}: threshold must be between zero and one")]
    InvalidThreshold {
        /// The source.
        source_name: String,
    },
    /// `keep_uppercase` was set for a source whose index is lowercased.
    #[error("source {source_name}: keep_uppercase requires a case-sensitive index")]
    Case {
        /// The source.
        source_name: String,
    },
    /// Cross-source resolution by score needs every source to use the same measure.
    #[error("cross_source score requires every source to use the same similarity measure")]
    MixedMeasures,
}

/// Collects sources and extractor settings; see [`Extractor::builder`].
#[derive(Clone, Default)]
pub struct ExtractorBuilder {
    sources: Vec<Source>,
    span_rules: SpanRules,
    cross_source: Option<CrossSource>,
}

impl ExtractorBuilder {
    /// Add a source after those already added. Declaration order is output and tie order.
    #[must_use]
    pub fn source(mut self, source: Source) -> Self {
        self.sources.push(source);
        self
    }

    /// Span rules (stopwords, negations, punctuation) for every source.
    #[must_use]
    pub fn span_rules(mut self, span_rules: SpanRules) -> Self {
        self.span_rules = span_rules;
        self
    }

    /// Resolve overlaps across sources (`Some`) or only within each source (`None`, default).
    #[must_use]
    pub fn cross_source(mut self, cross_source: Option<CrossSource>) -> Self {
        self.cross_source = cross_source;
        self
    }

    /// Check names and options and build the extractor.
    ///
    /// A source without a name takes the name stored in its vocabulary's index. Names must be
    /// nonempty and use only `A-Z a-z 0-9 _ - .`; two names equal ignoring ASCII case are
    /// duplicates. Each threshold must be in [0, 1], and `keep_uppercase` needs a
    /// case-sensitive index.
    ///
    /// An extractor with no sources is valid: it still checks tokens, and matches nothing.
    pub fn build(self) -> Result<Extractor, ExtractorError> {
        let mut built: Vec<Built> = Vec::with_capacity(self.sources.len());
        for (i, source) in self.sources.into_iter().enumerate() {
            let position = i + 1;
            let given = source.name.is_some();
            let name = source
                .name
                .or_else(|| source.vocabulary.source_name())
                .ok_or(ExtractorError::MissingName { position })?;
            if !valid_source_name(&name) {
                return Err(if given {
                    ExtractorError::InvalidName { position, name }
                } else {
                    ExtractorError::InvalidStoredName { position, name }
                });
            }
            if built.iter().any(|b| b.name.eq_ignore_ascii_case(&name)) {
                return Err(ExtractorError::DuplicateName { position, name });
            }
            if !(0.0..=1.0).contains(&source.options.threshold) {
                return Err(ExtractorError::InvalidThreshold { source_name: name });
            }
            if source.options.keep_uppercase && source.vocabulary.build_options().lowercase {
                return Err(ExtractorError::Case { source_name: name });
            }
            built.push(Built {
                name,
                vocabulary: source.vocabulary,
                options: source.options,
            });
        }
        if self.cross_source == Some(CrossSource::Score)
            && built
                .iter()
                .any(|b| b.options.measure != built[0].options.measure)
        {
            return Err(ExtractorError::MixedMeasures);
        }
        Ok(Extractor {
            sources: built,
            span_rules: self.span_rules,
            cross_source: self.cross_source,
        })
    }
}

/// Nonempty, and only `A-Z a-z 0-9 _ - .` (task decision 10). Index builds use the same rule.
pub(crate) fn valid_source_name(name: &str) -> bool {
    !name.is_empty()
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.'))
}

struct Built {
    name: String,
    vocabulary: Arc<Vocabulary>,
    options: SourceOptions,
}

/// Several named sources matched over one tokenization of each text.
///
/// Immutable and safe to share across threads. Each call takes a snapshot of every source's
/// current index at its start, so a [`Vocabulary::reload`] during a call never mixes two
/// versions of one source.
///
/// Output: with `best_match` off, every group, by source in declaration order and within a
/// source in span-generation order. With `best_match` on and no cross-source mode, each
/// source's groups after that source's own overlap resolution, exactly as
/// [`Matcher`](crate::Matcher) orders them, concatenated in declaration order. With a
/// [`CrossSource`] mode, the kept groups in the mode's priority order.
pub struct Extractor {
    sources: Vec<Built>,
    span_rules: SpanRules,
    cross_source: Option<CrossSource>,
}

impl Extractor {
    /// Start building an extractor.
    pub fn builder() -> ExtractorBuilder {
        ExtractorBuilder::default()
    }

    /// The number of sources.
    pub fn source_count(&self) -> usize {
        self.sources.len()
    }

    /// The name of the source at `position` (from 0), as [`SourceGroup::source`] reports it.
    pub fn source_name(&self, position: usize) -> Option<&str> {
        self.sources.get(position).map(|s| s.name.as_str())
    }

    /// Source names in declaration order.
    pub fn source_names(&self) -> impl ExactSizeIterator<Item = &str> {
        self.sources.iter().map(|s| s.name.as_str())
    }

    /// The vocabulary of the source at `position` (from 0).
    pub fn vocabulary(&self, position: usize) -> Option<&Arc<Vocabulary>> {
        self.sources.get(position).map(|s| &s.vocabulary)
    }

    /// The options of the source at `position` (from 0).
    pub fn source_options(&self, position: usize) -> Option<&SourceOptions> {
        self.sources.get(position).map(|s| &s.options)
    }

    /// The span rules every source uses.
    pub fn span_rules(&self) -> &SpanRules {
        &self.span_rules
    }

    /// The cross-source mode, if any.
    pub fn cross_source(&self) -> Option<CrossSource> {
        self.cross_source
    }

    /// Match with the built-in tokenizer, using the same rules as match_tokens.
    pub fn match_text(
        &self,
        text: &str,
        call: &CallOptions,
    ) -> Result<Vec<SourceGroup>, MatchError> {
        self.match_tokens(text, &SimpleTokenizer.tokenize(text), call)
    }

    /// Match caller-supplied tokens with every source. See [`Extractor`] for the output order.
    ///
    /// # Errors
    ///
    /// [`MatchError::Token`] for tokens that don't describe the text,
    /// [`MatchError::DamagedIndex`] for a damaged index, and [`MatchError::Case`] if a reload
    /// made a source's index lowercased while the source keeps uppercase.
    pub fn match_tokens(
        &self,
        text: &str,
        tokens: &[Token<'_>],
        call: &CallOptions,
    ) -> Result<Vec<SourceGroup>, MatchError> {
        // One snapshot per distinct vocabulary, so sources sharing one see the same version.
        let mut snapshots: Vec<(&Arc<Vocabulary>, Snapshot)> = Vec::new();
        let mut slots = Vec::with_capacity(self.sources.len());
        for source in &self.sources {
            let slot = match snapshots
                .iter()
                .position(|(v, _)| Arc::ptr_eq(v, &source.vocabulary))
            {
                Some(slot) => slot,
                None => {
                    snapshots.push((&source.vocabulary, source.vocabulary.snapshot()));
                    snapshots.len() - 1
                }
            };
            slots.push(slot);
        }
        let runs: Vec<Run<'_>> = self
            .sources
            .iter()
            .zip(slots)
            .map(|(source, slot)| Run {
                index: &snapshots[slot].1.index,
                retrieval: snapshots[slot].1.retrieval,
                settings: source.options.settings(),
            })
            .collect();
        run(
            text,
            tokens,
            &runs,
            &self.span_rules,
            *call,
            self.cross_source,
        )
    }
}

impl SourceOptions {
    fn settings(&self) -> Settings<'_> {
        Settings {
            threshold: self.threshold,
            measure: self.measure,
            window: self.window,
            min_match_length: self.min_match_length,
            overlapping_criteria: self.overlapping_criteria,
            accepted_categories: self.accepted_categories.as_ref(),
            keep_uppercase: self.keep_uppercase,
            rank_by_similarity: self.rank_by_similarity,
        }
    }
}

// ---------------------------------------------------------------------------------------------
// The engine shared by `Extractor` and `Matcher`.

/// One source's settings, borrowed from `SourceOptions` or `MatchOptions`.
#[derive(Clone, Copy)]
pub(crate) struct Settings<'a> {
    pub(crate) threshold: f64,
    pub(crate) measure: Measure,
    pub(crate) window: usize,
    pub(crate) min_match_length: usize,
    pub(crate) overlapping_criteria: OverlappingCriteria,
    pub(crate) accepted_categories: Option<&'a HashSet<String>>,
    pub(crate) keep_uppercase: bool,
    pub(crate) rank_by_similarity: bool,
}

/// One source in one call: the index snapshot and its settings.
pub(crate) struct Run<'a> {
    pub(crate) index: &'a Index,
    pub(crate) retrieval: RetrievalAlgorithm,
    pub(crate) settings: Settings<'a>,
}

/// A group before resolution: its source, its span's character length and its entries.
struct Found {
    source: usize,
    char_length: usize,
    entries: MatchGroup,
}

/// Match every source over one pass of span generation, then resolve overlaps.
///
/// Checks run in `Matcher`'s order: thresholds, then case options, then tokens.
pub(crate) fn run(
    text: &str,
    tokens: &[Token<'_>],
    runs: &[Run<'_>],
    span_rules: &SpanRules,
    call: CallOptions,
    cross_source: Option<CrossSource>,
) -> Result<Vec<SourceGroup>, MatchError> {
    if runs
        .iter()
        .any(|r| !(0.0..=1.0).contains(&r.settings.threshold))
    {
        return Err(MatchError::InvalidThreshold);
    }
    let normalizers = runs
        .iter()
        .map(|r| {
            r.index
                .options()
                .query_normalizer(r.settings.keep_uppercase)
        })
        .collect::<Result<Vec<_>, _>>()?;
    // Sources whose queries normalize the same way share one normalized query per span. The
    // query depends only on these three settings (normalize.rs).
    let key = |r: &Run<'_>| {
        let options = r.index.options();
        (
            options.lowercase,
            options.normalize_unicode,
            r.settings.keep_uppercase,
        )
    };
    let shared: Vec<usize> = runs
        .iter()
        .map(|r| runs.iter().position(|o| key(o) == key(r)).unwrap_or(0))
        .collect();
    let retrievers: Vec<Box<dyn CandidateRetriever + '_>> =
        runs.iter().map(|r| r.retrieval.over(r.index)).collect();
    let window = runs.iter().map(|r| r.settings.window).max().unwrap_or(0);
    let min_match_length = runs
        .iter()
        .map(|r| r.settings.min_match_length)
        .min()
        .unwrap_or(0);

    let mut found = Vec::new();
    let mut queries: Vec<Option<String>> = vec![None; runs.len()];
    let mut damaged = None;
    span_rules.visit_spans(
        text,
        tokens,
        window,
        min_match_length,
        call.ignore_syntax,
        |span| {
            if damaged.is_some() {
                return;
            }
            queries.iter_mut().for_each(|q| *q = None);
            for (source, r) in runs.iter().enumerate() {
                // Proposal §1: this source alone would have generated exactly these spans.
                if span.token_count > r.settings.window
                    || span.char_length < r.settings.min_match_length
                {
                    continue;
                }
                let slot = shared[source];
                let query = queries[slot].get_or_insert_with(|| normalizers[slot](&span.text));
                match match_span(
                    r.index,
                    retrievers[source].as_ref(),
                    &span,
                    query,
                    &r.settings,
                ) {
                    Ok(entries) if !entries.is_empty() => found.push(Found {
                        source,
                        char_length: span.char_length,
                        entries,
                    }),
                    Ok(_) => {}
                    Err(e) => {
                        damaged = Some(e);
                        return;
                    }
                }
            }
        },
    )?;
    if let Some(damaged) = damaged {
        return Err(damaged.into());
    }
    // Spans were visited in generation order, sources in order within each span. A stable sort
    // by source gives source-major order with each source in generation order.
    found.sort_by_key(|f| f.source);
    if call.best_match {
        resolve(&mut found, runs, cross_source);
    }
    Ok(found
        .into_iter()
        .map(|f| SourceGroup {
            source: f.source,
            entries: f.entries,
        })
        .collect())
}

/// Within one span, each concept keeps its highest reported score; equal scores favor a
/// preferred synonym, then the lexical first term. Entries sort by `similarity_order`, or by
/// `entry_order` when `rank_by_similarity` is off. For equal scores both orders agree.
fn match_span(
    index: &Index,
    retriever: &dyn CandidateRetriever,
    span: &CandidateSpan<'_>,
    query: &str,
    settings: &Settings<'_>,
) -> Result<MatchGroup, Damaged> {
    let mut best = BTreeMap::new();
    for term_id in retriever.retrieve(query, settings.measure, settings.threshold)? {
        let term_id = usize::try_from(term_id).map_err(|_| Damaged)?;
        let term = index.term(term_id)?;
        let score = settings.measure.reported_similarity(query, term);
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
            if settings
                .accepted_categories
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
                    || (entry.similarity == old.similarity && entry_order(&entry, old).is_lt())
            });
            if wins {
                best.insert(id, entry);
            }
        }
    }
    let mut entries: Vec<_> = best.into_values().collect();
    if settings.rank_by_similarity {
        entries.sort_by(similarity_order);
    } else {
        entries.sort_by(entry_order);
    }
    Ok(entries)
}

fn by_criteria(a: &Found, b: &Found, criteria: OverlappingCriteria) -> Ordering {
    let by_score = b.entries[0].similarity.total_cmp(&a.entries[0].similarity);
    let by_length = b.char_length.cmp(&a.char_length);
    match criteria {
        OverlappingCriteria::Score => by_score.then(by_length),
        OverlappingCriteria::Length => by_length.then(by_score),
    }
}

/// Greedy overlap resolution. `found` is in source-major, generation order. Every sort is
/// stable, so equal keys keep that order (D12, R8.6).
fn resolve(found: &mut Vec<Found>, runs: &[Run<'_>], cross_source: Option<CrossSource>) {
    let criteria = |f: &Found| runs[f.source].settings.overlapping_criteria;
    match cross_source {
        None => {
            // Each source alone, as Matcher does; then sources in declaration order.
            found.sort_by(|a, b| {
                a.source
                    .cmp(&b.source)
                    .then_with(|| by_criteria(a, b, criteria(a)))
            });
            let mut intervals: Vec<BTreeMap<usize, usize>> = vec![BTreeMap::new(); runs.len()];
            found.retain(|f| keep_disjoint(&mut intervals[f.source], f));
        }
        Some(mode) => {
            found.sort_by(|a, b| match mode {
                CrossSource::Score => by_criteria(a, b, OverlappingCriteria::Score),
                CrossSource::Length => by_criteria(a, b, OverlappingCriteria::Length),
                CrossSource::SourceOrder => a
                    .source
                    .cmp(&b.source)
                    .then_with(|| by_criteria(a, b, criteria(a))),
            });
            let mut intervals = BTreeMap::new();
            found.retain(|f| keep_disjoint(&mut intervals, f));
        }
    }
}

/// Keep `f` if its span overlaps no kept span, and record it.
fn keep_disjoint(intervals: &mut BTreeMap<usize, usize>, f: &Found) -> bool {
    let top = &f.entries[0];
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
}

#[cfg(test)]
#[path = "extractor_tests.rs"]
mod tests;
