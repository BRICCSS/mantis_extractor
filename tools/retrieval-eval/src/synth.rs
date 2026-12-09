//! Deterministic synthetic vocabularies and texts. No real vocabulary content.
//!
//! The vocabulary generator is the one `tools/index-eval` uses (see its README for the
//! distributions), copied because both tools are standalone crates. Concept IDs are `SYN` plus
//! a number, never UMLS identifiers.

use speed_metal_oxide::{BuildOptions, ConceptStore, ConceptStoreBuilder};

/// SplitMix64: small, fast, deterministic on every platform.
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Self {
        Self(seed ^ 0x9E37_79B9_7F4A_7C15)
    }
    pub fn next_u64(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }
    /// Uniform in `0..n` (n > 0).
    pub fn below(&mut self, n: usize) -> usize {
        (((self.next_u64() >> 11) as u128 * n as u128) >> 53) as usize
    }
    /// True with probability `percent / 100`.
    pub fn chance(&mut self, percent: usize) -> bool {
        self.below(100) < percent
    }
}

const ONSETS: &[&str] = &[
    "", "b", "c", "d", "f", "g", "h", "j", "k", "l", "m", "n", "p", "q", "r", "s", "t", "v", "w",
    "z", "bl", "br", "cl", "cr", "dr", "fl", "gl", "gr", "kn", "ph", "pl", "pr", "sc", "sh", "sk",
    "sp", "st", "th", "tr", "wh", "x",
];
const VOWELS: &[&str] = &[
    "a", "e", "i", "o", "u", "y", "ae", "ai", "au", "ee", "ei", "ia", "io", "oo", "ou",
];
const CODAS: &[&str] = &[
    "", "", "", "n", "s", "r", "l", "t", "x", "m", "c", "ck", "ld", "nd", "ng", "rt", "sh", "st",
];
const ACCENTED: &[&str] = &["é", "ö", "ß", "μ", "α", "ç", "猫", "ñ"];
const UNITS: &[&str] = &["mg", "ml", "mcg", "%", "kg", "units"];

/// A lexicon of pseudo-words with a Zipf sampler.
pub struct Lexicon {
    words: Vec<String>,
    cdf: Vec<f64>,
}

impl Lexicon {
    pub fn new(rng: &mut Rng, size: usize) -> Self {
        let mut words = Vec::with_capacity(size);
        let mut seen = std::collections::HashSet::new();
        while words.len() < size {
            let syllables = match rng.below(100) {
                0..15 => 1,
                15..55 => 2,
                55..85 => 3,
                _ => 4,
            };
            let mut word = String::new();
            for _ in 0..syllables {
                word.push_str(ONSETS[rng.below(ONSETS.len())]);
                word.push_str(VOWELS[rng.below(VOWELS.len())]);
                word.push_str(CODAS[rng.below(CODAS.len())]);
            }
            if rng.chance(1) {
                let at = word
                    .char_indices()
                    .nth(rng.below(word.chars().count()))
                    .map_or(0, |(i, _)| i);
                word.insert_str(at, ACCENTED[rng.below(ACCENTED.len())]);
            }
            if seen.insert(word.clone()) {
                words.push(word);
            }
        }
        let mut total = 0.0;
        let cdf = (1..=size)
            .map(|rank| {
                total += 1.0 / rank as f64;
                total
            })
            .collect::<Vec<_>>();
        let cdf = cdf.into_iter().map(|c| c / total).collect();
        Self { words, cdf }
    }

    pub fn sample(&self, rng: &mut Rng) -> &str {
        let u = (rng.next_u64() >> 11) as f64 / (1u64 << 53) as f64;
        let i = self
            .cdf
            .partition_point(|&c| c < u)
            .min(self.words.len() - 1);
        &self.words[i]
    }
}

fn word_count(rng: &mut Rng) -> usize {
    match rng.below(100) {
        0..12 => 1,
        12..34 => 2,
        34..54 => 3,
        54..69 => 4,
        69..79 => 5,
        79..86 => 6,
        86..91 => 7,
        91..94 => 8,
        94..98 => 9 + rng.below(4),
        _ => 13 + rng.below(13),
    }
}

fn token(lexicon: &Lexicon, rng: &mut Rng) -> String {
    match rng.below(100) {
        0..2 => rng.below(500).to_string(),
        2..4 => format!("{} {}", 1 + rng.below(1000), UNITS[rng.below(UNITS.len())]),
        4..7 => format!("{}-{}", lexicon.sample(rng), lexicon.sample(rng)),
        7..9 => format!("({})", lexicon.sample(rng)),
        _ => lexicon.sample(rng).to_owned(),
    }
}

fn fresh_term(lexicon: &Lexicon, rng: &mut Rng) -> String {
    let n = word_count(rng);
    let mut words: Vec<String> = (0..n).map(|_| token(lexicon, rng)).collect();
    if n > 1 && rng.chance(3) {
        let i = rng.below(n - 1);
        words[i].push(',');
    }
    words.join(" ")
}

fn variant(first: &str, lexicon: &Lexicon, rng: &mut Rng) -> String {
    let mut words: Vec<String> = first.split(' ').map(str::to_owned).collect();
    match rng.below(5) {
        0 if words.len() > 1 => {
            let w = words.remove(0);
            words.push(w);
        }
        1 => words.insert(rng.below(words.len() + 1), lexicon.sample(rng).to_owned()),
        2 if words.len() > 1 => {
            words.remove(rng.below(words.len()));
        }
        3 => words.last_mut().expect("non-empty").push('s'),
        _ => words.push(", nos".to_owned()),
    }
    words.join(" ").replace(" , ", ", ")
}

/// One generated vocabulary row: a term of a concept, or a category of a concept. Concepts
/// are numbered from 1.
pub enum Row<'a> {
    Term {
        term: &'a str,
        concept: usize,
        preferred: bool,
    },
    Category {
        concept: usize,
        category: usize,
    },
}

/// About `terms` term rows (before de-duplication), as `tools/index-eval` generates them.
pub fn generate(seed: u64, terms: usize, mut row: impl FnMut(Row<'_>)) {
    let mut rng = Rng::new(seed);
    let lexicon = Lexicon::new(&mut rng, 300_000.min(terms.max(1000)));
    let mut added = 0;
    let mut concept = 0usize;
    while added < terms {
        concept += 1;
        let mut synonyms = 1;
        while synonyms < 30 && !rng.chance(40) {
            synonyms += 1;
        }
        let first = fresh_term(&lexicon, &mut rng);
        row(Row::Term {
            term: &first,
            concept,
            preferred: true,
        });
        added += 1;
        for _ in 1..synonyms {
            if added >= terms {
                break;
            }
            let term = if rng.chance(40) {
                variant(&first, &lexicon, &mut rng)
            } else {
                fresh_term(&lexicon, &mut rng)
            };
            row(Row::Term {
                term: &term,
                concept,
                preferred: false,
            });
            added += 1;
        }
        row(Row::Category {
            concept,
            category: 1 + rng.below(127),
        });
        if rng.chance(10) {
            row(Row::Category {
                concept,
                category: 1 + rng.below(127),
            });
        }
    }
}

/// The generated vocabulary as a store, with `tools/index-eval`'s IDs (`SYN` and `K` codes).
pub fn vocabulary(seed: u64, terms: usize) -> ConceptStore {
    let mut builder = ConceptStoreBuilder::new(BuildOptions {
        lowercase: true,
        ..Default::default()
    });
    generate(seed, terms, |row| match row {
        Row::Term {
            term,
            concept,
            preferred,
        } => builder.add_term(term, &format!("SYN{concept:08}"), preferred),
        Row::Category { concept, category } => {
            builder.add_category(&format!("SYN{concept:08}"), &format!("K{category:03}"))
        }
    });
    builder.build()
}

const LETTERS: &[char] = &['a', 'e', 'i', 'o', 'u', 'n', 'r', 's', 't', 'l', 'c', 'm'];

/// One character substituted, deleted, swapped or inserted.
pub fn typo(term: &str, rng: &mut Rng) -> String {
    let mut chars: Vec<char> = term.chars().collect();
    let at = rng.below(chars.len().max(1));
    match rng.below(4) {
        0 if !chars.is_empty() => chars[at] = LETTERS[rng.below(LETTERS.len())],
        1 if chars.len() > 1 => {
            chars.remove(at);
        }
        2 if at + 1 < chars.len() => chars.swap(at, at + 1),
        _ => chars.insert(at, LETTERS[rng.below(LETTERS.len())]),
    }
    chars.into_iter().collect()
}

/// Text of about `words` words over a vocabulary sample: about one word in five starts a
/// vocabulary term (70% exact, 30% with a one-character typo); the rest are words taken from
/// random sample terms. Sentences end every 8 to 24 words.
pub fn text(sample: &[String], words: usize, rng: &mut Rng) -> String {
    let mut out = String::new();
    let mut count = 0;
    let mut sentence = 8 + rng.below(17);
    while count < words {
        let piece = if rng.chance(20) {
            let term = &sample[rng.below(sample.len())];
            if rng.chance(30) {
                typo(term, rng)
            } else {
                term.clone()
            }
        } else {
            let term = &sample[rng.below(sample.len())];
            let parts: Vec<&str> = term.split(' ').collect();
            parts[rng.below(parts.len())].to_owned()
        };
        if !out.is_empty() {
            out.push(' ');
        }
        count += piece.split(' ').count();
        out.push_str(&piece);
        if count >= sentence {
            out.push('.');
            sentence = count + 8 + rng.below(17);
        }
    }
    out.push('.');
    out
}
