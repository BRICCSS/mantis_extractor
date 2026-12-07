use std::collections::{BTreeMap, BTreeSet, HashMap};

use crate::BuildOptions;

/// A single normalized vocabulary with integer term and concept IDs internally.
#[derive(Debug)]
pub struct ConceptStore {
    /// Build settings used by the query pipeline.
    options: BuildOptions,
    terms: Vec<(String, Vec<(usize, bool)>)>,
    concepts: Vec<Concept>,
}

#[derive(Debug)]
struct Concept {
    id: String,
    types: Vec<String>,
}

impl ConceptStore {
    pub(crate) fn from_rows(
        options: BuildOptions,
        rows: BTreeMap<String, BTreeMap<usize, bool>>,
        ids: HashMap<String, usize>,
        mut types: HashMap<usize, BTreeSet<String>>,
    ) -> Self {
        let mut ids: Vec<_> = ids.into_iter().collect();
        ids.sort_unstable_by_key(|(_, index)| *index);
        let concepts = ids
            .into_iter()
            .map(|(id, index)| Concept {
                id,
                types: types.remove(&index).into_iter().flatten().collect(),
            })
            .collect();
        Self {
            options,
            terms: rows
                .into_iter()
                .map(|(term, links)| (term, links.into_iter().collect()))
                .collect(),
            concepts,
        }
    }

    /// Options used to normalize and filter the vocabulary.
    pub fn options(&self) -> &BuildOptions {
        &self.options
    }

    /// Distinct normalized terms in lexical order. Their positions are their term IDs.
    pub fn terms(&self) -> impl ExactSizeIterator<Item = &str> {
        self.terms.iter().map(|(term, _)| term.as_str())
    }

    /// Resolve a term ID from the candidate index.
    pub fn term(&self, term_id: usize) -> Option<&str> {
        self.terms.get(term_id).map(|(term, _)| term.as_str())
    }

    /// Concept IDs, preferred flags, and sorted unique semantic types for a term ID.
    pub fn concepts(&self, term_id: usize) -> impl Iterator<Item = (&str, bool, &[String])> {
        self.terms
            .get(term_id)
            .into_iter()
            .flat_map(|(_, links)| links.iter())
            .map(|&(id, preferred)| {
                let concept = &self.concepts[id];
                (concept.id.as_str(), preferred, concept.types.as_slice())
            })
    }
}
