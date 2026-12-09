//! Benchmark texts: MedMentions (already fetched by `tools/medmentions/fetch.py`) and
//! synthetic text over the vocabulary. Only aggregate numbers leave this tool.

use std::path::Path;

use crate::synth::{Rng, text};

/// The three text lengths of the benchmark.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Length {
    /// One title (MedMentions mean about 15 words).
    Title,
    /// One title and abstract (MedMentions mean about 210 words).
    Abstract,
    /// Clinical-note length: 15 consecutive abstracts, about 3,000 words.
    Long,
}

impl Length {
    pub const ALL: [Self; 3] = [Self::Title, Self::Abstract, Self::Long];

    pub fn name(self) -> &'static str {
        match self {
            Self::Title => "title",
            Self::Abstract => "abstract",
            Self::Long => "long",
        }
    }
}

/// Documents of each length.
pub struct TextSet {
    pub source: &'static str,
    pub title: Vec<String>,
    pub abstracts: Vec<String>,
    pub long: Vec<String>,
}

impl TextSet {
    pub fn get(&self, length: Length) -> &[String] {
        match length {
            Length::Title => &self.title,
            Length::Abstract => &self.abstracts,
            Length::Long => &self.long,
        }
    }
}

/// How many documents of each length a run uses.
#[derive(Clone, Copy, Debug)]
pub struct Counts {
    pub title: usize,
    pub abstracts: usize,
    pub long: usize,
}

/// Titles and abstracts from a MedMentions PubTator file, in file order. Errors never quote
/// the file's text.
pub fn medmentions(path: &Path, counts: Counts) -> Result<TextSet, String> {
    let text = std::fs::read_to_string(path)
        .map_err(|e| format!("MedMentions file: {:?}; run tools/medmentions/fetch.py", e.kind()))?;
    let mut docs: Vec<(String, String)> = Vec::new();
    for line in text.lines() {
        let mut parts = line.splitn(3, '|');
        let (Some(_), Some(kind), Some(body)) = (parts.next(), parts.next(), parts.next()) else {
            continue;
        };
        match kind {
            "t" => docs.push((body.to_owned(), String::new())),
            "a" => {
                if let Some(last) = docs.last_mut() {
                    last.1 = body.to_owned();
                }
            }
            _ => {}
        }
    }
    let needed = counts.title.max(counts.abstracts) + 15 * counts.long;
    if docs.len() < needed {
        return Err(format!("MedMentions file has {} documents, {needed} needed", docs.len()));
    }
    // MedMentions defines a document's text as the title and the abstract joined by a space.
    let full: Vec<String> = docs.iter().map(|(t, a)| format!("{t} {a}")).collect();
    let start = counts.title.max(counts.abstracts);
    Ok(TextSet {
        source: "MedMentions",
        title: docs.iter().take(counts.title).map(|(t, _)| t.clone()).collect(),
        abstracts: full.iter().take(counts.abstracts).cloned().collect(),
        long: (0..counts.long)
            .map(|i| full[start + 15 * i..start + 15 * (i + 1)].join("\n\n"))
            .collect(),
    })
}

/// Synthetic text over a vocabulary sample, with the MedMentions lengths.
pub fn synthetic(sample: &[String], counts: Counts, seed: u64) -> TextSet {
    let mut rng = Rng::new(seed ^ 0x5445_5854);
    TextSet {
        source: "synthetic",
        title: (0..counts.title)
            .map(|_| text(sample, 10 + rng.below(11), &mut rng))
            .collect(),
        abstracts: (0..counts.abstracts)
            .map(|_| text(sample, 150 + rng.below(121), &mut rng))
            .collect(),
        long: (0..counts.long)
            .map(|_| text(sample, 2700 + rng.below(601), &mut rng))
            .collect(),
    }
}

/// Mean word count, for the report.
pub fn mean_words(docs: &[String]) -> f64 {
    if docs.is_empty() {
        return 0.0;
    }
    docs.iter().map(|d| d.split_whitespace().count()).sum::<usize>() as f64 / docs.len() as f64
}
