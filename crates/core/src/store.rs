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
    categories: Vec<String>,
}

/// Builds a single normalized vocabulary from terms and concept categories.
pub struct ConceptStoreBuilder {
    options: BuildOptions,
    rows: BTreeMap<String, BTreeMap<usize, bool>>,
    ids: HashMap<String, usize>,
    categories: HashMap<String, BTreeSet<String>>,
}

impl ConceptStoreBuilder {
    /// Start an empty vocabulary with the supplied normalization settings.
    pub fn new(options: BuildOptions) -> Self {
        Self {
            options,
            rows: BTreeMap::new(),
            ids: HashMap::new(),
            categories: HashMap::new(),
        }
    }

    /// Add a term. The first preferred flag for each normalized term and concept wins.
    pub fn add_term(&mut self, term: &str, concept_id: &str, preferred: bool) {
        let next = self.ids.len();
        let id = *self.ids.entry(concept_id.to_owned()).or_insert(next);
        self.rows
            .entry(self.options.index_term(term))
            .or_default()
            .entry(id)
            .or_insert(preferred);
    }

    /// Whether a term has been added for this concept ID.
    pub fn has_concept(&self, concept_id: &str) -> bool {
        self.ids.contains_key(concept_id)
    }

    /// Add a category before or after its terms. Concepts without terms are omitted.
    pub fn add_category(&mut self, concept_id: &str, category: &str) {
        self.categories
            .entry(concept_id.to_owned())
            .or_default()
            .insert(category.to_owned());
    }

    /// Finish the store, assigning term IDs in lexical order.
    pub fn build(mut self) -> ConceptStore {
        let mut ids: Vec<_> = self.ids.into_iter().collect();
        ids.sort_unstable_by_key(|(_, index)| *index);
        let concepts = ids
            .into_iter()
            .map(|(id, _)| Concept {
                categories: self.categories.remove(&id).into_iter().flatten().collect(),
                id,
            })
            .collect();
        ConceptStore {
            options: self.options,
            terms: self
                .rows
                .into_iter()
                .map(|(term, links)| (term, links.into_iter().collect()))
                .collect(),
            concepts,
        }
    }
}

impl ConceptStore {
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

    /// Concept IDs, preferred flags, and sorted unique categories for a term ID.
    pub fn concepts(&self, term_id: usize) -> impl Iterator<Item = (&str, bool, &[String])> {
        self.terms
            .get(term_id)
            .into_iter()
            .flat_map(|(_, links)| links.iter())
            .map(|&(id, preferred)| {
                let concept = &self.concepts[id];
                (
                    concept.id.as_str(),
                    preferred,
                    concept.categories.as_slice(),
                )
            })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn builds_normalized_terms_and_categories_in_any_order() {
        // Reference §1: normalize before de-duplication and retain the first preference.
        let mut builder = ConceptStoreBuilder::new(BuildOptions {
            lowercase: true,
            normalize_unicode: true,
            ..Default::default()
        });
        builder.add_category("C9000001", "type-b");
        builder.add_category("C9000002", "unused");
        builder.add_term("  ÉON ", "C9000001", false);
        builder.add_term("eon", "C9000001", true);
        builder.add_term("eon", "C9000003", true);
        builder.add_category("C9000001", "type-a");
        builder.add_category("C9000001", "type-b");
        let store = builder.build();
        assert_eq!(store.terms().collect::<Vec<_>>(), ["eon"]);
        assert_eq!(store.concepts.len(), 2);
        let links: Vec<_> = store.concepts(0).collect();
        assert_eq!((links[0].0, links[0].1), ("C9000001", false));
        assert_eq!(links[0].2, ["type-a", "type-b"]);
        assert_eq!(links[1], ("C9000003", true, &[][..]));
    }
}
