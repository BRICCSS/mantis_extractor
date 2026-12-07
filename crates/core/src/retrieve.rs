use std::collections::{BTreeMap, HashMap};

use crate::ngrams::retrieval_grams;
use crate::{ConceptStore, Measure};

/// Exact threshold retrieval over a vocabulary's normalized terms.
pub trait CandidateRetriever {
    /// Return IDs of every term at or above the retrieval threshold.
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Vec<usize>;
}

/// Postings for each occurrence-numbered trigram and the multiset size of each term.
pub struct InvertedIndex {
    postings: HashMap<String, Vec<usize>>,
    sizes: Vec<usize>,
}

impl InvertedIndex {
    /// Index the normalized terms of this store, preserving its term IDs.
    pub fn new(store: &ConceptStore) -> Self {
        Self::from_terms(store.terms())
    }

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

impl CandidateRetriever for InvertedIndex {
    /// Returns candidates in term-ID order (lexical order for a ConceptStore).
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Vec<usize> {
        if threshold <= 0.0 {
            return (0..self.sizes.len()).collect();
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
        counts
            .into_iter()
            .filter_map(|(id, common)| {
                let score = measure.retrieval_from_counts(common, grams.len(), self.sizes[id]);
                (score >= threshold).then_some(id)
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Measure::*;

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
                            (measure.retrieval_similarity(query, term) >= threshold).then_some(id)
                        })
                        .collect();
                    assert_eq!(index.retrieve(query, measure, threshold), expected);
                }
            }
        }
    }
}
