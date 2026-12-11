//! M3.5 tokenizer evidence: tokenize a document sample with the built-in
//! tokenizer (B) and Hugging Face pre-tokenizers (A), time tokenization, and
//! run the core matcher on each tokenization with shared options.
//!
//! Reads `documents.json` (`{id: text}`) and the M3-style `options.json`.
//! Writes, per candidate, `tokens.<name>.json` (`{id: [[start, end], ...]}`,
//! non-space tokens, character offsets) and `matches.<name>.json` (the same
//! shape as the `match_tokens` example), plus `timing.rust.json`.

use std::collections::{BTreeMap, HashSet};
use std::error::Error;
use std::fs::File;
use std::hint::black_box;
use std::io::{BufReader, BufWriter, Write};
use std::path::{Path, PathBuf};
use std::time::Instant;

use clap::Parser;
use serde::{Deserialize, Serialize};
use speed_metal_oxide::{
    BuildOptions, CharOffsets, MatchOptions, Matcher, QUICKUMLS_DASHES, SimpleTokenizer, SpanRules,
    Token, Tokenizer, load_rrf_files,
};
use tokenizers::pre_tokenizers::bert::BertPreTokenizer;
use tokenizers::pre_tokenizers::whitespace::Whitespace;
use tokenizers::{OffsetReferential, OffsetType, PreTokenizedString, PreTokenizer};

type Result<T> = std::result::Result<T, Box<dyn Error + Send + Sync>>;

#[derive(Parser)]
struct Args {
    /// JSON object mapping document IDs to text.
    #[arg(long)]
    documents: PathBuf,
    /// Folder with MRCONSO.RRF and MRSTY.RRF.
    #[arg(long)]
    vocabulary: PathBuf,
    /// Shared options file (same format as the M3 `match_tokens` example).
    #[arg(long)]
    options: PathBuf,
    /// Output folder.
    #[arg(long)]
    output: PathBuf,
}

/// Tokenizers under test. B is the core's tokenizer; A variants are
/// Hugging Face pre-tokenizers whose output is mapped onto core tokens.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Candidate {
    /// `SimpleTokenizer` (UAX #29 word boundaries).
    B,
    /// `Whitespace` pre-tokenizer: `\w+|[^\w\s]+`.
    AWhitespace,
    /// `BertPreTokenizer`: split on whitespace, isolate each punctuation char.
    ABert,
}

impl Candidate {
    const ALL: [Self; 3] = [Self::B, Self::AWhitespace, Self::ABert];

    fn name(self) -> &'static str {
        match self {
            Self::B => "b",
            Self::AWhitespace => "a-whitespace",
            Self::ABert => "a-bert",
        }
    }

    fn tokenize<'a>(self, text: &'a str) -> Result<Vec<Token<'a>>> {
        match self {
            Self::B => Ok(SimpleTokenizer.tokenize(text)),
            Self::AWhitespace => hf_tokens(&Whitespace, text),
            Self::ABert => hf_tokens(&BertPreTokenizer, text),
        }
    }
}

/// Run a pre-tokenizer and convert its byte offsets into core tokens.
fn hf_tokens<'a>(pre: &impl PreTokenizer, text: &'a str) -> Result<Vec<Token<'a>>> {
    let mut pretokenized = PreTokenizedString::from(text);
    pre.pre_tokenize(&mut pretokenized)?;
    let spans = pretokenized
        .get_splits(OffsetReferential::Original, OffsetType::Byte)
        .into_iter()
        .map(|(_, offsets, _)| offsets);
    from_spans(text, spans)
}

/// Build core tokens from ordered, nonoverlapping byte spans. Gaps must be
/// whitespace: they become `whitespace_after`, or a space token at the start.
/// Flags follow the same rules as the core's `SimpleTokenizer`. No POS or lemma.
fn from_spans<'a>(
    text: &'a str,
    spans: impl IntoIterator<Item = (usize, usize)>,
) -> Result<Vec<Token<'a>>> {
    let mut tokens: Vec<Token<'a>> = Vec::new();
    let mut position = 0;
    let attach_gap = |tokens: &mut Vec<Token<'a>>, start: usize, end: usize| -> Result<()> {
        let gap = text.get(start..end).ok_or("span outside text")?;
        if gap.is_empty() {
            return Ok(());
        }
        if !gap.chars().all(char::is_whitespace) {
            return Err("pre-tokenizer dropped non-whitespace text".into());
        }
        match tokens.last_mut() {
            Some(last) => last.whitespace_after = gap,
            None => tokens.push(word_token(text, start, end, true)),
        }
        Ok(())
    };
    for (start, end) in spans {
        if start < position || end < start {
            return Err("pre-tokenizer spans overlap or go backwards".into());
        }
        if start == end {
            continue;
        }
        attach_gap(&mut tokens, position, start)?;
        if text.get(start..end).is_none() {
            return Err("span is not on a character boundary".into());
        }
        tokens.push(word_token(text, start, end, false));
        position = end;
    }
    attach_gap(&mut tokens, position, text.len())?;
    Ok(tokens)
}

fn word_token(text: &str, start: usize, end: usize, is_space: bool) -> Token<'_> {
    let word = &text[start..end];
    // Same flag rules as speed_metal_oxide::SimpleTokenizer.
    let is_bracket = matches!(
        word,
        "(" | ")" | "[" | "]" | "{" | "}" | "（" | "）" | "【" | "】"
    );
    let is_punct = !is_space
        && (is_bracket
            || QUICKUMLS_DASHES.contains(&word)
            || word.chars().all(|c| {
                c.is_ascii_punctuation()
                    || matches!(
                        c,
                        '\u{2010}'..='\u{2027}' | '«' | '»' | '。' | '、' | '，' | '！' | '？'
                    )
            }));
    let like_num = word
        .split(['.', ','])
        .all(|part| !part.is_empty() && part.chars().all(char::is_numeric));
    Token {
        start,
        end,
        text: word,
        whitespace_after: "",
        is_punct,
        is_space,
        is_bracket,
        like_num,
        is_stop: false,
        pos: None,
        lemma: None,
    }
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
    best_match: bool,
    ignore_syntax: bool,
    stop_at_invalid_middle: bool,
    /// Absent in option files written before M7a, which all ran with QuickUMLS's entry order,
    /// so it defaults to false here (D12 item 5).
    #[serde(default)]
    rank_by_similarity: bool,
}

impl Run {
    fn settings(&self, stopwords: &HashSet<String>) -> Result<MatchOptions> {
        Ok(MatchOptions {
            measure: self.similarity_name.parse()?,
            threshold: self.threshold,
            window: self.window,
            min_match_length: self.min_match_length,
            overlapping_criteria: self.overlapping_criteria.parse()?,
            accepted_categories: self.accepted_categories.clone(),
            keep_uppercase: self.keep_uppercase,
            rank_by_similarity: self.rank_by_similarity,
            best_match: self.best_match,
            ignore_syntax: self.ignore_syntax,
            span_rules: SpanRules {
                stopwords: stopwords.clone(),
                stop_at_invalid_middle: self.stop_at_invalid_middle,
                ..Default::default()
            },
        })
    }
}

/// One match entry, in the shape the `match_tokens` example writes.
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

#[derive(Serialize)]
struct Timing {
    documents: usize,
    characters: usize,
    tokens: usize,
    seconds: f64,
    documents_per_second: f64,
}

fn read_json<T: serde::de::DeserializeOwned>(path: &Path) -> Result<T> {
    Ok(serde_json::from_reader(BufReader::new(File::open(path)?))?)
}

fn write_json(path: &Path, value: &impl Serialize) -> Result<()> {
    let mut writer = BufWriter::new(File::create(path)?);
    serde_json::to_writer(&mut writer, value)?;
    writer.write_all(b"\n")?;
    writer.flush()?;
    Ok(())
}

/// One untimed warm-up pass, then one timed pass on a single thread.
fn time_tokenizer(candidate: Candidate, texts: &[&str]) -> Result<Timing> {
    for text in texts {
        black_box(candidate.tokenize(text)?);
    }
    let mut tokens = 0;
    let started = Instant::now();
    for text in texts {
        tokens += black_box(candidate.tokenize(text)?).len();
    }
    let seconds = started.elapsed().as_secs_f64();
    Ok(Timing {
        documents: texts.len(),
        characters: texts.iter().map(|t| t.chars().count()).sum(),
        tokens,
        seconds,
        documents_per_second: texts.len() as f64 / seconds,
    })
}

fn char_span(offsets: &CharOffsets, start: usize, end: usize) -> Result<(usize, usize)> {
    Ok((
        offsets.get(start).ok_or("unknown start offset")?,
        offsets.get(end).ok_or("unknown end offset")?,
    ))
}

fn main() -> Result<()> {
    let args = Args::parse();
    let documents: BTreeMap<String, String> = read_json(&args.documents)?;
    let options: Options = read_json(&args.options)?;
    std::fs::create_dir_all(&args.output)?;

    let texts: Vec<&str> = documents.values().map(String::as_str).collect();
    let mut timings = BTreeMap::new();
    for candidate in Candidate::ALL {
        timings.insert(candidate.name(), time_tokenizer(candidate, &texts)?);
    }
    write_json(&args.output.join("timing.rust.json"), &timings)?;

    let matcher = Matcher::new(load_rrf_files(
        &args.vocabulary.join("MRCONSO.RRF"),
        &args.vocabulary.join("MRSTY.RRF"),
        BuildOptions {
            language: options.build.language.clone(),
            lowercase: options.build.lowercase,
            normalize_unicode: options.build.normalize_unicode,
        },
    )?)?;
    let runs = options
        .runs
        .iter()
        .map(|(name, run)| Ok((name, run.settings(&options.stopwords)?)))
        .collect::<Result<Vec<_>>>()?;

    for candidate in Candidate::ALL {
        let mut spans = BTreeMap::new();
        let mut matches: BTreeMap<&str, BTreeMap<&str, Vec<Vec<Entry>>>> = BTreeMap::new();
        for (id, text) in &documents {
            let tokens = candidate.tokenize(text)?;
            let offsets =
                CharOffsets::for_offsets(text, tokens.iter().flat_map(|t| [t.start, t.end]));
            let words = tokens
                .iter()
                .filter(|t| !t.is_space)
                .map(|t| char_span(&offsets, t.start, t.end))
                .collect::<Result<Vec<_>>>()?;
            spans.insert(id.as_str(), words);
            for (run, settings) in &runs {
                let mut groups = Vec::new();
                for group in matcher.match_tokens(text, &tokens, settings)? {
                    let mut entries = Vec::with_capacity(group.len());
                    for e in group {
                        let (start, end) = char_span(&offsets, e.start, e.end)?;
                        entries.push(Entry {
                            start,
                            end,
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
                matches
                    .entry(run.as_str())
                    .or_default()
                    .insert(id.as_str(), groups);
            }
        }
        let name = candidate.name();
        write_json(&args.output.join(format!("tokens.{name}.json")), &spans)?;
        write_json(&args.output.join(format!("matches.{name}.json")), &matches)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn texts<'a>(tokens: &[Token<'a>]) -> Vec<&'a str> {
        tokens.iter().map(|t| t.text).collect()
    }

    #[test]
    fn saved_runs_keep_their_entry_order_unless_overridden() {
        // Reference §6 and D12 item 5: runs saved before M7a used QuickUMLS's order.
        let mut saved = serde_json::json!({
            "threshold": 0.7, "similarity_name": "jaccard", "window": 5,
            "min_match_length": 3, "overlapping_criteria": "score", "keep_uppercase": false,
            "best_match": true, "ignore_syntax": false, "stop_at_invalid_middle": true
        });
        for flag in [None, Some(true), Some(false)] {
            if let Some(value) = flag {
                saved["rank_by_similarity"] = value.into();
            }
            let run: Run = serde_json::from_value(saved.clone()).unwrap();
            let settings = run.settings(&HashSet::new()).unwrap();
            assert_eq!(settings.rank_by_similarity, flag.unwrap_or(false));
        }
    }

    #[test]
    fn from_spans_reproduces_simple_tokenizer_fields() {
        // Rebuilding B's own spans must give B's tokens, so A and B differ
        // only in where they cut, never in flags or whitespace handling.
        let text = "  IL-6 (3.5 mg/dL), e.g. Éon's 猫 — [x]\n";
        let simple = SimpleTokenizer.tokenize(text);
        let spans = simple
            .iter()
            .filter(|t| !t.is_space)
            .map(|t| (t.start, t.end));
        let rebuilt = from_spans(text, spans).unwrap();
        assert_eq!(simple.len(), rebuilt.len());
        for (a, b) in simple.iter().zip(&rebuilt) {
            assert_eq!(
                (a.start, a.end, a.text, a.whitespace_after),
                (b.start, b.end, b.text, b.whitespace_after)
            );
            assert_eq!(
                (a.is_punct, a.is_space, a.is_bracket, a.like_num),
                (b.is_punct, b.is_space, b.is_bracket, b.like_num)
            );
        }
    }

    #[test]
    fn hugging_face_candidates_cut_as_documented() {
        let text = "IL-6 (Pa) e.g. 3.5mg";
        let ws = Candidate::AWhitespace.tokenize(text).unwrap();
        assert_eq!(
            texts(&ws),
            [
                "IL", "-", "6", "(", "Pa", ")", "e", ".", "g", ".", "3", ".", "5mg"
            ]
        );
        let bert = Candidate::ABert.tokenize(text).unwrap();
        assert_eq!(
            texts(&bert),
            [
                "IL", "-", "6", "(", "Pa", ")", "e", ".", "g", ".", "3", ".", "5mg"
            ]
        );
        // Runs of punctuation stay together in Whitespace, split in Bert.
        assert_eq!(
            texts(&Candidate::AWhitespace.tokenize("a).").unwrap()),
            ["a", ")."]
        );
        assert_eq!(
            texts(&Candidate::ABert.tokenize("a).").unwrap()),
            ["a", ")", "."]
        );
        for tokens in [ws, bert] {
            for t in &tokens {
                assert_eq!(&text[t.start..t.end], t.text);
                assert_eq!((t.pos, t.lemma), (None, None));
            }
        }
    }

    #[test]
    fn gaps_become_whitespace_and_text_is_never_dropped() {
        let tokens = from_spans(" \ta  b\n", [(2, 3), (5, 6)]).unwrap();
        assert_eq!(texts(&tokens), [" \t", "a", "b"]);
        assert!(tokens[0].is_space && !tokens[0].is_punct);
        assert_eq!(tokens[1].whitespace_after, "  ");
        assert_eq!(tokens[2].whitespace_after, "\n");
        assert!(from_spans("ab c", [(0, 1), (3, 4)]).is_err());
        assert!(from_spans("ab", [(1, 2), (0, 1)]).is_err());
        assert!(from_spans("é", [(0, 1)]).is_err());
        assert!(from_spans("", []).unwrap().is_empty());
        let only_space = from_spans("  ", []).unwrap();
        assert_eq!(texts(&only_space), ["  "]);
    }
}
