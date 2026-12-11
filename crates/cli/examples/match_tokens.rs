//! Replay saved spaCy documents through the core for the M3 comparison.

use std::collections::{BTreeMap, HashSet};
use std::error::Error;
use std::fs::File;
use std::io::{BufReader, BufWriter, Write};
use std::path::{Path, PathBuf};

use clap::Parser;
use serde::{Deserialize, Serialize};
use speed_metal_oxide::{
    BuildOptions, CharOffsets, MatchOptions, Matcher, SpanRules, Token, load_rrf_files,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

#[derive(Parser)]
struct Args {
    #[arg(long)]
    vocabulary: PathBuf,
    #[arg(long)]
    options: PathBuf,
    #[arg(long)]
    tokens: PathBuf,
    #[arg(long)]
    output: PathBuf,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Options {
    build: Build,
    stopwords: HashSet<String>,
    runs: BTreeMap<String, Run>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Build {
    language: String,
    lowercase: bool,
    normalize_unicode: bool,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Run {
    threshold: f64,
    similarity_name: String,
    window: usize,
    min_match_length: usize,
    overlapping_criteria: String,
    accepted_categories: Option<HashSet<String>>,
    keep_uppercase: bool,
    /// Similarity-first entry order (D12 item 5). Absent means off: this example reproduces
    /// QuickUMLS, and the saved M3 option files predate the option.
    #[serde(default)]
    rank_by_similarity: bool,
    best_match: bool,
    ignore_syntax: bool,
    stop_at_invalid_middle: bool,
}

#[derive(Deserialize)]
struct Document {
    text: String,
    tokens: Vec<SavedToken>,
}

#[derive(Deserialize)]
struct SavedToken {
    text: String,
    start: usize,
    end: usize,
    whitespace_after: String,
    is_punct: bool,
    is_space: bool,
    is_bracket: bool,
    like_num: bool,
    /// Missing in M3's files; set by the spaCy component's equivalence test (M6).
    #[serde(default)]
    is_stop: bool,
    /// `null` for a token without a tag.
    pos: Option<String>,
    lemma: String,
}

impl Document {
    fn decode(&self) -> Result<(Vec<Token<'_>>, CharOffsets)> {
        let byte_at: Vec<_> = self
            .text
            .char_indices()
            .map(|(byte, _)| byte)
            .chain([self.text.len()])
            .collect();
        let mut tokens = Vec::with_capacity(self.tokens.len());
        for t in &self.tokens {
            let start = *byte_at
                .get(t.start)
                .ok_or("invalid start character offset")?;
            let end = *byte_at.get(t.end).ok_or("invalid end character offset")?;
            if self.text.get(start..end) != Some(t.text.as_str()) {
                return Err("token text differs from its document slice".into());
            }
            tokens.push(Token {
                start,
                end,
                text: &t.text,
                whitespace_after: &t.whitespace_after,
                is_punct: t.is_punct,
                is_space: t.is_space,
                is_bracket: t.is_bracket,
                like_num: t.like_num,
                is_stop: t.is_stop,
                pos: t.pos.as_deref(),
                lemma: Some(&t.lemma),
            });
        }
        let offsets =
            CharOffsets::for_offsets(&self.text, tokens.iter().flat_map(|t| [t.start, t.end]));
        for (decoded, original) in tokens.iter().zip(&self.tokens) {
            if offsets.get(decoded.start) != Some(original.start)
                || offsets.get(decoded.end) != Some(original.end)
            {
                return Err("token offset round-trip failed".into());
            }
        }
        Ok((tokens, offsets))
    }
}

#[derive(Serialize)]
struct Entry {
    start: usize,
    end: usize,
    ngram: String,
    term: String,
    cui: String,
    similarity: f64,
    semtypes: Vec<String>,
    preferred: u8,
}

fn read_json<T: serde::de::DeserializeOwned>(path: &Path) -> Result<T> {
    Ok(serde_json::from_reader(BufReader::new(File::open(path)?))?)
}

fn main() -> Result<()> {
    let args = Args::parse();
    let options: Options = read_json(&args.options)?;
    let docs: BTreeMap<String, Document> = read_json(&args.tokens)?;
    let matcher = Matcher::new(load_rrf_files(
        &args.vocabulary.join("MRCONSO.RRF"),
        &args.vocabulary.join("MRSTY.RRF"),
        BuildOptions {
            language: options.build.language,
            lowercase: options.build.lowercase,
            normalize_unicode: options.build.normalize_unicode,
        },
    )?)?;
    let mut decoded = Vec::new();
    for (name, doc) in &docs {
        let (tokens, offsets) = doc.decode()?;
        decoded.push((name, &doc.text, tokens, offsets));
    }
    let mut results = BTreeMap::new();
    for (name, run) in options.runs {
        let settings = MatchOptions {
            measure: run.similarity_name.parse()?,
            threshold: run.threshold,
            window: run.window,
            min_match_length: run.min_match_length,
            overlapping_criteria: run.overlapping_criteria.parse()?,
            accepted_categories: run.accepted_categories,
            keep_uppercase: run.keep_uppercase,
            rank_by_similarity: run.rank_by_similarity,
            best_match: run.best_match,
            ignore_syntax: run.ignore_syntax,
            span_rules: SpanRules {
                stopwords: options.stopwords.clone(),
                stop_at_invalid_middle: run.stop_at_invalid_middle,
                ..Default::default()
            },
        };
        let mut documents = BTreeMap::new();
        for (id, text, tokens, offsets) in &decoded {
            let mut groups = Vec::new();
            for group in matcher.match_tokens(text, tokens, &settings)? {
                let mut entries = Vec::new();
                for e in group {
                    entries.push(Entry {
                        start: offsets.get(e.start).ok_or("unknown match start")?,
                        end: offsets.get(e.end).ok_or("unknown match end")?,
                        ngram: e.span_text,
                        term: e.term,
                        cui: e.concept_id,
                        similarity: e.similarity,
                        semtypes: e.categories,
                        preferred: u8::from(e.preferred),
                    });
                }
                groups.push(entries);
            }
            documents.insert(id, groups);
        }
        results.insert(name, documents);
    }
    let mut writer = BufWriter::new(File::create(&args.output)?);
    serde_json::to_writer(&mut writer, &results)?;
    writer.flush()?;
    Ok(())
}
