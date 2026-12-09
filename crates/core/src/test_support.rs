//! Seeded generators shared by unit tests. Test-only, no dependencies.

use crate::{BuildOptions, ConceptStore, ConceptStoreBuilder};

/// SplitMix64.
pub(crate) struct Rng(pub(crate) u64);

impl Rng {
    pub(crate) fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    pub(crate) fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }

    pub(crate) fn chance(&mut self, percent: usize) -> bool {
        self.below(100) < percent
    }

    pub(crate) fn pick<'a>(&mut self, items: &[&'a str]) -> &'a str {
        items[self.below(items.len())]
    }
}

const SYLLABLES: &[&str] = &[
    "ab", "ac", "al", "an", "ar", "ba", "be", "ca", "ce", "da", "de", "el", "en", "er", "fa", "ga",
    "ha", "ia", "in", "is", "la", "le", "ma", "me", "na", "ne", "ol", "on", "or", "pa", "ra", "re",
    "sa", "se", "ta", "te", "ul", "va", "xy", "zé", "Ab", "AB", "猫",
];

/// Words that exercise the span rules: stopwords, negations, punctuation, brackets, numbers.
pub(crate) const FILLER: &[&str] = &[
    "the", "of", "and", "no", ",", "(", ")", "-", "with", "2", ".", "a", "not", ";", "The",
];

/// Stopwords the generated texts use.
pub(crate) const STOPWORDS: &[&str] = &["the", "of", "and", "no", "with", "a", "The"];

fn word(rng: &mut Rng) -> String {
    (0..1 + rng.below(3)).map(|_| rng.pick(SYLLABLES)).collect()
}

fn term(rng: &mut Rng) -> String {
    (0..1 + rng.below(3))
        .map(|_| word(rng))
        .collect::<Vec<_>>()
        .join(" ")
}

fn edit(rng: &mut Rng, text: &str) -> String {
    let mut chars: Vec<char> = text.chars().collect();
    let at = rng.below(chars.len() + 1);
    match rng.below(4) {
        0 if at < chars.len() => chars[at] = 'x',
        1 if at < chars.len() => {
            chars.remove(at);
        }
        2 => return text.to_uppercase(),
        _ => chars.insert(at, 'e'),
    }
    chars.into_iter().collect()
}

/// A generated vocabulary (synonyms, preferred flags, zero to two categories `T900`–`T909`) and
/// the terms it was built from, before normalization.
pub(crate) fn vocabulary(
    rng: &mut Rng,
    size: usize,
    build: BuildOptions,
) -> (ConceptStore, Vec<String>) {
    let mut builder = ConceptStoreBuilder::new(build);
    let mut terms = Vec::new();
    for i in 0..size {
        let concept = format!("C9{:06}", rng.below(size * 2 / 3 + 1));
        let text = term(rng);
        builder.add_term(&text, &concept, i % 4 == 0);
        for _ in 0..rng.below(3) {
            builder.add_category(&concept, &format!("T90{}", rng.below(10)));
        }
        terms.push(text);
    }
    (builder.build(), terms)
}

/// A text mixing `terms`, edits of them and filler.
pub(crate) fn text(rng: &mut Rng, terms: &[String]) -> String {
    (0..1 + rng.below(8))
        .map(|_| match rng.below(4) {
            0 => rng.pick(FILLER).to_owned(),
            1 if !terms.is_empty() => {
                let source = rng.below(terms.len());
                edit(rng, &terms[source])
            }
            _ if !terms.is_empty() => terms[rng.below(terms.len())].clone(),
            _ => word(rng),
        })
        .collect::<Vec<_>>()
        .join(" ")
}
