use crate::index::{Damaged, Index, IndexError};
use crate::ngrams::retrieval_grams;
use crate::{ConceptStore, Measure};

/// Exact threshold retrieval over a vocabulary's normalized terms.
///
/// Every implementation is exact (decision D13): for the same index, query, measure and
/// threshold, all of them return the same term IDs.
pub trait CandidateRetriever {
    /// Return the ID of every term at or above the retrieval threshold, in ascending order
    /// without repeats. `query` is already normalized.
    ///
    /// # Errors
    ///
    /// [`Damaged`] if a read from the index fails a bounds check. Only an index opened
    /// without full validation can produce this.
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Result<Vec<u32>, Damaged>;

    /// Answer several queries at once, typically every candidate span of one document, so
    /// that an implementation can share work between them. Returns one answer per query, in
    /// order, each identical to what [`retrieve`](Self::retrieve) returns for that query.
    ///
    /// # Errors
    ///
    /// As for [`retrieve`](Self::retrieve).
    fn retrieve_all(
        &self,
        queries: &[&str],
        measure: Measure,
        threshold: f64,
    ) -> Result<Vec<Vec<u32>>, Damaged> {
        queries
            .iter()
            .map(|query| self.retrieve(query, measure, threshold))
            .collect()
    }
}

/// Which exact retrieval algorithm a [`Matcher`](crate::Matcher) uses. All return the same
/// candidates; they differ only in speed.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[non_exhaustive]
pub enum RetrievalAlgorithm {
    /// CPMerge (Okazaki and Tsujii 2010) over postings partitioned by term size, one
    /// candidate span at a time.
    #[default]
    CpMerge,
    /// Experimental: Faerie-style retrieval (Deng, Li and Feng 2011), one pass over the gram
    /// lists of all candidate spans of a document. It holds every span of a document and its
    /// candidates in memory at once.
    Faerie,
}

impl RetrievalAlgorithm {
    /// Whether the matcher should hand this algorithm a whole document's spans at once.
    pub(crate) fn per_document(self) -> bool {
        match self {
            Self::CpMerge => false,
            Self::Faerie => true,
        }
    }
}

impl RetrievalAlgorithm {
    /// This algorithm's retriever over one index, for one matching call.
    pub(crate) fn over(self, index: &Index) -> Box<dyn CandidateRetriever + '_> {
        match self {
            Self::CpMerge => Box::new(CpMerge(index)),
            Self::Faerie => Box::new(Faerie(index)),
        }
    }
}

/// CPMerge retrieval over one index, as the matcher uses it.
pub(crate) struct CpMerge<'a>(pub(crate) &'a Index);

/// Faerie-style retrieval over one index, as the matcher uses it.
pub(crate) struct Faerie<'a>(pub(crate) &'a Index);

impl CandidateRetriever for Faerie<'_> {
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Result<Vec<u32>, Damaged> {
        let mut found = crate::faerie::retrieve_document(self.0, &[query], measure, threshold)?;
        found.pop().ok_or(Damaged)
    }

    fn retrieve_all(
        &self,
        queries: &[&str],
        measure: Measure,
        threshold: f64,
    ) -> Result<Vec<Vec<u32>>, Damaged> {
        crate::faerie::retrieve_document(self.0, queries, measure, threshold)
    }
}

impl CandidateRetriever for CpMerge<'_> {
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Result<Vec<u32>, Damaged> {
        retrieve_ids(self.0, query, measure, threshold)
    }
}

/// The retrieval part of an index built in memory, with the store's term IDs.
///
/// Retrieval is exact CPMerge (Okazaki and Tsujii 2010) over postings partitioned by term
/// size. It reads the same byte layout as an index file (see `Matcher::open`).
pub struct InvertedIndex {
    index: Index,
}

impl InvertedIndex {
    /// Index the normalized terms of this store, preserving its term IDs.
    ///
    /// # Errors
    ///
    /// [`IndexError::Limit`] if the store exceeds a limit of the index format: more than
    /// [`crate::MAX_TERMS`] terms, [`crate::MAX_CONCEPTS`] concepts or
    /// [`crate::MAX_CATEGORIES`] categories.
    pub fn new(store: &ConceptStore) -> Result<Self, IndexError> {
        Ok(Self {
            index: Index::from_store(store)?,
        })
    }

    #[cfg(test)]
    fn from_terms<'a>(terms: impl Iterator<Item = &'a str>) -> Self {
        let parts = crate::index::Parts::from_terms(terms);
        let bytes = crate::index::write_index(
            &parts,
            &crate::BuildOptions::default(),
            None,
            crate::VERSION,
        )
        .unwrap();
        Self {
            index: Index::from_written(bytes).unwrap(),
        }
    }
}

/// Smallest overlap with which a term of `size` grams reaches the threshold
/// against a query of `query_size` grams, using the same score function and
/// comparison as the final check.
pub(crate) fn min_overlap(
    measure: Measure,
    threshold: f64,
    query_size: usize,
    size: usize,
) -> Option<usize> {
    let most = query_size.min(size);
    if measure.retrieval_from_counts(most, query_size, size) < threshold {
        return None;
    }
    (1..=most).find(|&c| measure.retrieval_from_counts(c, query_size, size) >= threshold)
}

/// Exact CPMerge retrieval over an index. Returns term IDs in ascending order.
///
/// Fails only if a read is out of bounds, which full validation rules out.
pub(crate) fn retrieve_ids(
    index: &Index,
    query: &str,
    measure: Measure,
    threshold: f64,
) -> Result<Vec<u32>, Damaged> {
    if threshold <= 0.0 {
        let terms = u32::try_from(index.term_count()).map_err(|_| Damaged)?;
        return Ok((0..terms).collect());
    }
    // Sort grams so the list order below never depends on hash order.
    let mut grams: Vec<_> = retrieval_grams(query).into_iter().collect();
    grams.sort_unstable();

    // A gram missing from the vocabulary has an empty list for every size, and empty lists
    // only count toward the query size, so only grams that occur are kept.
    let table = index.gram_table();
    let mut lists = Vec::with_capacity(grams.len());
    for gram in &grams {
        if let Some(gram) = table.find(gram)? {
            lists.push((index.runs(gram)?, 0));
        }
    }
    let query_size = grams.len();

    let mut found = Vec::new();
    let mut slices = Vec::with_capacity(lists.len());
    let mut merged: Vec<u32> = Vec::new();
    let mut candidates: Vec<(u32, usize)> = Vec::new();
    for size in index.sizes().iter() {
        let Some(tau) = min_overlap(measure, threshold, query_size, size as usize) else {
            continue;
        };
        // tau is at least 1, so a term needs hits in tau non-empty lists.
        if lists.len() < tau {
            continue;
        }
        slices.clear();
        // Sizes ascend, so each gram's cursor only moves forward through its runs.
        for (runs, cursor) in &mut lists {
            let slice = runs.next_of_size(cursor, size)?;
            if !slice.is_empty() {
                slices.push(slice);
            }
        }
        if slices.len() < tau {
            continue;
        }
        slices.sort_by_key(|s| s.len());
        // In the full ascending order of all query_size lists, the empty ones come first.
        let empty = query_size - slices.len();

        // Any term with tau hits among the query's lists appears in at least one of the
        // shortest query_size - tau + 1 lists. The empty ones among them add nothing, and
        // slices.len() >= tau keeps the split above them.
        let split = query_size - tau + 1 - empty;
        merged.clear();
        for slice in &slices[..split] {
            slice.append_to(&mut merged);
        }
        merged.sort_unstable();
        candidates.clear();
        for &id in &merged {
            match candidates.last_mut() {
                Some((last, count)) if *last == id => *count += 1,
                _ => candidates.push((id, 1)),
            }
        }

        // Check the longer lists, dropping candidates that can no longer reach tau.
        // Candidates are ascending, so each list is searched forward from the last hit.
        for (k, slice) in slices.iter().enumerate().skip(split) {
            let remaining = slices.len() - k - 1;
            let mut cursor = 0;
            candidates.retain_mut(|(id, count)| {
                cursor = slice.seek(cursor, *id);
                if slice.has_at(cursor, *id) {
                    *count += 1;
                }
                *count + remaining >= tau
            });
            if candidates.is_empty() {
                break;
            }
        }

        found.extend(candidates.drain(..).filter_map(|(id, common)| {
            let score = measure.retrieval_from_counts(common, query_size, size as usize);
            (score >= threshold).then_some(id)
        }));
    }
    found.sort_unstable();
    Ok(found)
}

impl CandidateRetriever for InvertedIndex {
    /// Returns candidates in term-ID order (lexical order for a ConceptStore). An index built
    /// in memory passes every check, so this never returns an error.
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Result<Vec<u32>, Damaged> {
        CpMerge(&self.index).retrieve(query, measure, threshold)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Measure::*;
    use std::collections::{BTreeMap, HashMap};

    /// The pre-M8a retriever, kept unchanged as the correctness oracle.
    struct OracleIndex {
        postings: HashMap<String, Vec<usize>>,
        sizes: Vec<usize>,
    }

    impl OracleIndex {
        fn from_terms<'a>(terms: impl Iterator<Item = &'a str>) -> Self {
            let mut postings = HashMap::<_, Vec<_>>::new();
            let mut sizes = Vec::new();
            for (id, term) in terms.enumerate() {
                let grams = retrieval_grams(term);
                sizes.push(grams.len());
                for gram in grams {
                    postings.entry(gram).or_default().push(id);
                }
            }
            Self { postings, sizes }
        }
    }

    impl CandidateRetriever for OracleIndex {
        fn retrieve(
            &self,
            query: &str,
            measure: Measure,
            threshold: f64,
        ) -> Result<Vec<u32>, Damaged> {
            if threshold <= 0.0 {
                return Ok((0..self.sizes.len() as u32).collect());
            }
            let grams = retrieval_grams(query);
            let mut counts = BTreeMap::new();
            for gram in &grams {
                if let Some(ids) = self.postings.get(gram) {
                    for &id in ids {
                        *counts.entry(id).or_insert(0usize) += 1;
                    }
                }
            }
            Ok(counts
                .into_iter()
                .filter_map(|(id, common)| {
                    let score = measure.retrieval_from_counts(common, grams.len(), self.sizes[id]);
                    (score >= threshold).then_some(id as u32)
                })
                .collect())
        }
    }

    #[test]
    fn postings_equal_exhaustive_search() {
        // Reference §2: include the boundary, even for repeat, padding and zero-overlap cases.
        let terms = ["", "x", "xy", "猫é", "aaaaa", "aaaab", "abc2abc", "xy\u{1}"];
        let index = InvertedIndex::from_terms(terms.iter().copied());
        for query in terms.into_iter().chain(["absent", "aaaaab"]) {
            for measure in [Jaccard, Dice, Cosine, Overlap] {
                for threshold in [0.0, 0.3, 0.5, 0.7, 1.0] {
                    let expected: Vec<_> = terms
                        .iter()
                        .enumerate()
                        .filter_map(|(id, term)| {
                            (measure.retrieval_similarity(query, term) >= threshold)
                                .then_some(id as u32)
                        })
                        .collect();
                    assert_eq!(
                        index.retrieve(query, measure, threshold),
                        Ok(expected.clone())
                    );
                    let faerie = Faerie(&index.index);
                    assert_eq!(faerie.retrieve(query, measure, threshold), Ok(expected));
                }
            }
        }
        // The whole vocabulary as one document, with a repeat and absent grams.
        let mut document: Vec<&str> = terms.to_vec();
        document.extend(["absent", "x", "", "aaaaab"]);
        for measure in [Jaccard, Dice, Cosine, Overlap] {
            for threshold in [0.0, 0.3, 0.5, 0.7, 1.0] {
                let expected = CpMerge(&index.index)
                    .retrieve_all(&document, measure, threshold)
                    .unwrap();
                let found = Faerie(&index.index).retrieve_all(&document, measure, threshold);
                assert_eq!(found.unwrap(), expected, "{measure:?} {threshold}");
            }
        }
    }

    /// SplitMix64: a small seeded generator so the tests need no dependencies.
    struct Rng(u64);

    impl Rng {
        fn next(&mut self) -> u64 {
            self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
            let mut z = self.0;
            z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
            z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
            z ^ (z >> 31)
        }

        fn below(&mut self, n: usize) -> usize {
            (self.next() % n as u64) as usize
        }

        fn pick<T: Copy>(&mut self, items: &[T]) -> T {
            items[self.below(items.len())]
        }
    }

    // A small alphabet makes shared and repeated trigrams common. It includes
    // combining, CJK and astral characters and the SimString pad mark.
    const ALPHABET: &[char] = &[
        'a', 'a', 'a', 'b', 'b', 'c', 'd', 'e', 'e', 'n', 'o', 's', 't', 'é', 'e', '\u{301}', '猫',
        '😀', '\u{1}', '2',
    ];

    fn random_word(rng: &mut Rng, max_len: usize) -> String {
        let len = rng.below(max_len + 1);
        (0..len).map(|_| rng.pick(ALPHABET)).collect()
    }

    fn random_term(rng: &mut Rng) -> String {
        match rng.below(6) {
            // Repeated letters exercise the multiset suffixes (reference §2).
            0 => {
                let c = rng.pick(&['a', 'b', 'é', '猫']);
                std::iter::repeat_n(c, 1 + rng.below(12)).collect()
            }
            // Multi-word terms.
            1 | 2 => (0..1 + rng.below(4))
                .map(|_| random_word(rng, 7))
                .collect::<Vec<_>>()
                .join(" "),
            // Short terms, including empty and shorter than three characters.
            3 => random_word(rng, 3),
            _ => random_word(rng, 14),
        }
    }

    fn edit(rng: &mut Rng, term: &str) -> String {
        let mut chars: Vec<char> = term.chars().collect();
        let at = rng.below(chars.len() + 1);
        match rng.below(3) {
            0 if at < chars.len() => chars[at] = rng.pick(ALPHABET),
            1 if at < chars.len() => {
                chars.remove(at);
            }
            _ => chars.insert(at, rng.pick(ALPHABET)),
        }
        chars.into_iter().collect()
    }

    #[test]
    fn cpmerge_equals_oracle_on_random_vocabularies() {
        let mut fixed = vec![
            0.0,
            0.1,
            0.5,
            0.7,
            0.9,
            1.0,
            2.0 / 3.0,
            0.75,
            1.0 / 3.0,
            0.8,
        ];
        fixed.extend([-1.0, 1.5, f64::NAN, f64::INFINITY]);
        let mut cases = 0usize;
        let mut nontrivial = 0usize;
        for (seed, vocab_size, query_count) in [(1, 200, 300), (2, 1000, 200), (3, 3000, 120)] {
            let mut rng = Rng(seed);
            let terms: Vec<String> = (0..vocab_size).map(|_| random_term(&mut rng)).collect();
            let new = InvertedIndex::from_terms(terms.iter().map(String::as_str));
            let old = OracleIndex::from_terms(terms.iter().map(String::as_str));
            for q in 0..query_count {
                let query = match q % 4 {
                    _ if q == 0 => String::new(),
                    0 => terms[rng.below(terms.len())].clone(),
                    1 => {
                        let source = rng.below(terms.len());
                        edit(&mut rng, &terms[source])
                    }
                    2 => random_word(&mut rng, 4),
                    _ => random_term(&mut rng),
                };
                let query_size = retrieval_grams(&query).len();
                for measure in [Jaccard, Dice, Cosine, Overlap] {
                    // Thresholds placed exactly at achievable scores for this query.
                    let mut thresholds = fixed.clone();
                    for _ in 0..4 {
                        let size = 1 + rng.below(20);
                        let common = 1 + rng.below(query_size.min(size));
                        thresholds.push(measure.retrieval_from_counts(common, query_size, size));
                    }
                    for threshold in thresholds {
                        let expected = old.retrieve(&query, measure, threshold).unwrap();
                        assert_eq!(
                            new.retrieve(&query, measure, threshold).unwrap(),
                            expected,
                            "seed {seed}, query {query:?}, {measure:?}, threshold {threshold}"
                        );
                        assert_eq!(
                            Faerie(&new.index)
                                .retrieve(&query, measure, threshold)
                                .unwrap(),
                            expected,
                            "Faerie: seed {seed}, query {query:?}, {measure:?}, {threshold}"
                        );
                        cases += 1;
                        // A case is nontrivial when it returns some, but not all, terms.
                        nontrivial +=
                            usize::from(!expected.is_empty() && expected.len() < terms.len());
                    }
                }
            }
        }
        assert_eq!(cases, 620 * 4 * 18);
        // Guard against a generator that only produces trivial cases.
        assert!(nontrivial > cases / 4, "{nontrivial} of {cases}");
    }

    /// Candidate spans of a random text, as the span rules would give them: every window of
    /// up to five words, so neighbouring spans share most of their grams.
    fn random_document(rng: &mut Rng, terms: &[String]) -> Vec<String> {
        let mut words: Vec<String> = Vec::new();
        for _ in 0..1 + rng.below(8) {
            let source = &terms[rng.below(terms.len())];
            let piece = match rng.below(4) {
                0 => edit(rng, source),
                1 => random_term(rng),
                _ => source.clone(),
            };
            words.extend(piece.split(' ').map(str::to_owned));
        }
        let mut spans = Vec::new();
        for start in 0..words.len() {
            for end in start + 1..=words.len().min(start + 5) {
                spans.push(words[start..end].join(" "));
            }
        }
        // A repeated span and edge cases: empty, padded short strings, absent grams.
        let again = spans[rng.below(spans.len())].clone();
        spans.push(again);
        spans.extend(["", "a", "\u{1}", "zzzzzzzz"].map(str::to_owned));
        spans
    }

    #[test]
    fn faerie_documents_equal_oracle() {
        // D13: per-document retrieval returns, for every span, exactly the per-span answer.
        let mut cases = 0usize;
        let mut nonempty = 0usize;
        for (seed, vocab_size, documents) in [(11, 200, 40), (12, 1000, 30), (13, 3000, 20)] {
            let mut rng = Rng(seed);
            let terms: Vec<String> = (0..vocab_size).map(|_| random_term(&mut rng)).collect();
            let index = InvertedIndex::from_terms(terms.iter().map(String::as_str));
            let oracle = OracleIndex::from_terms(terms.iter().map(String::as_str));
            let faerie = Faerie(&index.index);
            for _ in 0..documents {
                let document = random_document(&mut rng, &terms);
                let queries: Vec<&str> = document.iter().map(String::as_str).collect();
                for measure in [Jaccard, Dice, Cosine, Overlap] {
                    let mut thresholds = vec![0.0, 0.3, 0.5, 0.7, 0.8, 0.9, 1.0, 2.0 / 3.0, 0.75];
                    for _ in 0..3 {
                        let query_size = 1 + rng.below(12);
                        let size = 1 + rng.below(20);
                        let common = 1 + rng.below(query_size.min(size));
                        thresholds.push(measure.retrieval_from_counts(common, query_size, size));
                    }
                    for threshold in thresholds {
                        let found = faerie.retrieve_all(&queries, measure, threshold).unwrap();
                        assert_eq!(found.len(), queries.len());
                        for (query, found) in queries.iter().zip(found) {
                            let expected = oracle.retrieve(query, measure, threshold).unwrap();
                            assert_eq!(
                                found, expected,
                                "seed {seed}, query {query:?}, {measure:?}, {threshold}"
                            );
                            cases += 1;
                            nonempty += usize::from(!expected.is_empty());
                        }
                    }
                }
            }
        }
        println!("Faerie document cases: {cases}, nonempty {nonempty}");
        assert!(nonempty > cases / 4, "{nonempty} of {cases}");
    }

    // Syllables for word-like synthetic terms with realistic trigram sharing.
    const SYLLABLES: &[&str] = &[
        "ab", "ac", "al", "an", "ar", "ba", "be", "bi", "ca", "ce", "ci", "co", "da", "de", "di",
        "do", "el", "en", "er", "es", "fa", "fe", "ga", "ge", "ha", "he", "hy", "ia", "ic", "id",
        "in", "is", "it", "la", "le", "li", "lo", "ma", "me", "mi", "mo", "na", "ne", "ni", "no",
        "ol", "om", "on", "or", "os", "pa", "pe", "ph", "pi", "po", "ra", "re", "ri", "ro", "sa",
        "se", "si", "so", "ta", "te", "th", "ti", "to", "tr", "ul", "um", "ur", "us", "va", "ve",
        "xy", "zo",
    ];

    fn synthetic_term(rng: &mut Rng) -> String {
        (0..1 + rng.below(4))
            .map(|_| {
                (0..1 + rng.below(4))
                    .map(|_| rng.pick(SYLLABLES))
                    .collect::<String>()
            })
            .collect::<Vec<_>>()
            .join(" ")
    }

    fn percentile(sorted: &[f64], p: f64) -> f64 {
        let rank = ((sorted.len() as f64 * p).ceil() as usize).clamp(1, sorted.len());
        sorted[rank - 1]
    }

    /// Time per query in microseconds: (median, 99th percentile), plus the results.
    fn time_queries(
        index: &impl CandidateRetriever,
        queries: &[String],
        measure: Measure,
        threshold: f64,
    ) -> ((f64, f64), Vec<Vec<u32>>) {
        let mut times = Vec::with_capacity(queries.len());
        let mut results = Vec::with_capacity(queries.len());
        for query in queries {
            let start = std::time::Instant::now();
            let found = index.retrieve(query, measure, threshold).unwrap();
            times.push(start.elapsed().as_secs_f64() * 1e6);
            results.push(found);
        }
        times.sort_by(f64::total_cmp);
        ((percentile(&times, 0.5), percentile(&times, 0.99)), results)
    }

    /// Bytes held by each index: allocated capacities for the oracle (hash-table control bytes
    /// and allocator overhead not counted), and the layout's length for the index.
    fn memory(old: &OracleIndex, new: &InvertedIndex) -> (usize, usize) {
        use std::mem::size_of;
        let word = size_of::<usize>();
        let table = |entries: usize, value: usize| entries * (size_of::<String>() + value);
        let gram_bytes: usize = old.postings.keys().map(String::capacity).sum();
        let old_bytes = table(old.postings.capacity(), size_of::<Vec<usize>>())
            + gram_bytes
            + old
                .postings
                .values()
                .map(|v| v.capacity() * word)
                .sum::<usize>()
            + old.sizes.capacity() * word;
        (old_bytes, new.index.file_size())
    }

    /// Release timing for the M8a notes. Run with:
    /// `cargo test --release -p speed-metal-oxide --lib -- --ignored --nocapture timing`
    #[test]
    #[ignore = "slow; run in release for timing"]
    fn timing_cpmerge_against_oracle() {
        for vocab_size in [100_000, 1_000_000] {
            let mut rng = Rng(42);
            let terms: Vec<String> = (0..vocab_size).map(|_| synthetic_term(&mut rng)).collect();
            let started = std::time::Instant::now();
            let old = OracleIndex::from_terms(terms.iter().map(String::as_str));
            let old_build = started.elapsed().as_secs_f64();
            let started = std::time::Instant::now();
            let new = InvertedIndex::from_terms(terms.iter().map(String::as_str));
            let new_build = started.elapsed().as_secs_f64();

            // 40% vocabulary terms, 40% one-character edits, 20% unrelated strings.
            let queries: Vec<String> = (0..1000)
                .map(|q| match q % 5 {
                    0 | 1 => terms[rng.below(terms.len())].clone(),
                    2 | 3 => {
                        let source = rng.below(terms.len());
                        edit(&mut rng, &terms[source])
                    }
                    _ => synthetic_term(&mut rng),
                })
                .collect();

            let postings: usize = old.postings.values().map(Vec::len).sum();
            let (old_bytes, new_bytes) = memory(&old, &new);
            println!(
                "vocabulary {vocab_size}: {} grams, {postings} postings, {} distinct sizes; \
                 build old {old_build:.2} s, new {new_build:.2} s; \
                 memory old {:.1} MiB, new {:.1} MiB",
                old.postings.len(),
                new.index.sizes().len(),
                old_bytes as f64 / 1048576.0,
                new_bytes as f64 / 1048576.0,
            );
            println!(
                "| measure | threshold | old median µs | old p99 µs | new median µs | new p99 µs | median speed-up | mean hits |"
            );
            for (measure, threshold) in [
                (Jaccard, 0.7),
                (Jaccard, 0.9),
                (Dice, 0.7),
                (Cosine, 0.7),
                (Overlap, 0.7),
            ] {
                let ((om, op), expected) = time_queries(&old, &queries, measure, threshold);
                let ((nm, np), found) = time_queries(&new, &queries, measure, threshold);
                assert_eq!(found, expected);
                let hits = found.iter().map(Vec::len).sum::<usize>() as f64 / queries.len() as f64;
                println!(
                    "| {measure:?} | {threshold} | {om:.1} | {op:.1} | {nm:.1} | {np:.1} | {:.1}× | {hits:.1} |",
                    om / nm
                );
            }
        }
    }

    /// Release measurements for the M4 notes: index build, file size, open times, and query
    /// times in memory and from a mapped file. Run with:
    /// `cargo test --release -p speed-metal-oxide --lib -- --ignored --nocapture timing_index`
    #[test]
    #[ignore = "slow; run in release for timing"]
    fn timing_index_file() {
        use std::time::Instant;
        let dir = tempfile::tempdir().unwrap();
        for vocab_size in [100_000, 1_000_000] {
            let mut rng = Rng(42);
            let terms: Vec<String> = (0..vocab_size).map(|_| synthetic_term(&mut rng)).collect();
            let queries: Vec<String> = (0..1000)
                .map(|q| match q % 5 {
                    0 | 1 => terms[rng.below(terms.len())].clone(),
                    2 | 3 => {
                        let source = rng.below(terms.len());
                        edit(&mut rng, &terms[source])
                    }
                    _ => synthetic_term(&mut rng),
                })
                .collect();
            // Two synonyms per concept, a quarter preferred, one to three categories.
            let mut builder = crate::ConceptStoreBuilder::new(crate::BuildOptions::default());
            for (i, term) in terms.iter().enumerate() {
                let concept = format!("C9{:07}", i / 2);
                builder.add_term(term, &concept, i % 4 == 0);
                for k in 0..1 + i % 3 {
                    builder.add_category(&concept, &format!("T{:03}", (i + k * 7) % 127));
                }
            }
            let store = builder.build();

            let started = Instant::now();
            let memory = Index::from_store(&store).unwrap();
            let memory_build = started.elapsed().as_secs_f64();
            let pointer = dir.path().join(format!("synthetic{vocab_size}.smo"));
            let started = Instant::now();
            let info = crate::build_index(&store, &pointer, None).unwrap();
            let file_build = started.elapsed().as_secs_f64();

            let open_ms = |validate: bool| {
                let started = Instant::now();
                let opened = crate::index::open_index(&pointer, validate).unwrap();
                (started.elapsed().as_secs_f64() * 1e3, opened.index)
            };
            let (validated_ms, _) = open_ms(true);
            let (trusted_ms, file) = open_ms(false);
            let (trusted_again_ms, _) = open_ms(false);
            println!(
                "vocabulary {vocab_size}: {} distinct terms, {} concepts; \
                 in-memory build {memory_build:.2} s; file build (write, flush, validate, swap) \
                 {file_build:.2} s; file {:.1} MiB; open validated {validated_ms:.1} ms, \
                 trusted {trusted_ms:.3} ms and {trusted_again_ms:.3} ms",
                info.term_count,
                info.concept_count,
                info.file_size as f64 / 1048576.0,
            );
            println!(
                "| measure | threshold | memory median µs | memory p99 µs | file median µs | file p99 µs | mean hits |"
            );
            let (memory, file) = (CpMerge(&memory), CpMerge(&file));
            for (measure, threshold) in [
                (Jaccard, 0.7),
                (Jaccard, 0.9),
                (Dice, 0.7),
                (Cosine, 0.7),
                (Overlap, 0.7),
            ] {
                // Warm both once so neither pays first-touch page faults in the timed pass.
                let _ = time_queries(&memory, &queries, measure, threshold);
                let _ = time_queries(&file, &queries, measure, threshold);
                let ((mm, mp), expected) = time_queries(&memory, &queries, measure, threshold);
                let ((fm, fp), found) = time_queries(&file, &queries, measure, threshold);
                assert_eq!(found, expected);
                let hits = found.iter().map(Vec::len).sum::<usize>() as f64 / queries.len() as f64;
                println!(
                    "| {measure:?} | {threshold} | {mm:.1} | {mp:.1} | {fm:.1} | {fp:.1} | {hits:.1} |"
                );
            }
        }
    }
}
