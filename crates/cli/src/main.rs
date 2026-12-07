//! Match local text files against a single in-memory vocabulary.

use std::error::Error;
use std::fs::{self, File};
use std::io::{self, BufWriter, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;

use clap::{Args, Parser, Subcommand};
use serde::Serialize;
use speed_metal_oxide::{
    BuildOptions, CharOffsets, MatchOptions, Matcher, Measure, OverlappingCriteria, SpanRules,
    collect_stopwords, load_rrf_files,
};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// Fast concept extraction from text.
#[derive(Parser)]
#[command(name = "speed-metal-oxide", version = speed_metal_oxide::VERSION, about)]
struct Cli {
    #[command(subcommand)]
    command: Option<Command>,
}

#[derive(Subcommand)]
enum Command {
    /// Match UTF-8 .txt files in a directory and write one JSON line per concept.
    Match(MatchArgs),
}

#[derive(Args)]
struct MatchArgs {
    /// Path to the MRCONSO vocabulary table.
    #[arg(long)]
    mrconso: PathBuf,
    /// Path to the MRSTY category table.
    #[arg(long)]
    mrsty: PathBuf,
    /// Directory containing the input documents.
    #[arg(long, value_name = "DIR")]
    input: PathBuf,
    /// Write JSONL to stdout by default, or create or truncate FILE after reading all inputs.
    /// The CLI rejects canonical input paths, so avoid using another hard link to an input as FILE.
    #[arg(long, value_name = "FILE")]
    output: Option<PathBuf>,
    #[arg(long, default_value = "ENG")]
    language: String,
    #[arg(long)]
    lowercase: bool,
    #[arg(long)]
    normalize_unicode: bool,
    #[arg(long, default_value = "0.7", value_parser = threshold)]
    threshold: f64,
    #[arg(
        long,
        default_value = "jaccard",
        value_name = "jaccard|dice|cosine|overlap"
    )]
    similarity: Measure,
    #[arg(long, default_value_t = 5)]
    window: usize,
    #[arg(long, default_value_t = 3)]
    min_match_length: usize,
    #[arg(long, default_value = "score", value_name = "score|length")]
    overlapping_criteria: OverlappingCriteria,
    #[arg(
        long,
        visible_alias = "accepted-semtypes",
        value_delimiter = ',',
        value_name = "T1,T2"
    )]
    accepted_categories: Option<Vec<String>>,
    #[arg(long, conflicts_with = "lowercase")]
    keep_uppercase: bool,
    #[arg(long)]
    no_best_match: bool,
    #[arg(long)]
    ignore_syntax: bool,
    /// UTF-8 file with one stopword per line.
    #[arg(long, value_name = "FILE")]
    stopwords: Option<PathBuf>,
}

fn threshold(value: &str) -> std::result::Result<f64, &'static str> {
    value
        .parse::<f64>()
        .ok()
        .filter(|v| (0.0..=1.0).contains(v))
        .ok_or("threshold must be between zero and one")
}

fn file_error(path: &Path, e: io::Error) -> io::Error {
    io::Error::new(e.kind(), format!("{}: {e}", path.display()))
}

fn read_text(path: &Path) -> io::Result<String> {
    fs::read_to_string(path).map_err(|e| file_error(path, e))
}

fn documents(directory: &Path) -> io::Result<Vec<PathBuf>> {
    let mut paths = Vec::new();
    for entry in fs::read_dir(directory).map_err(|e| file_error(directory, e))? {
        let entry = entry.map_err(|e| file_error(directory, e))?;
        if entry.file_name().as_encoded_bytes().ends_with(b".txt") {
            let path = entry.path();
            if fs::metadata(&path)
                .map_err(|e| file_error(&path, e))?
                .is_file()
            {
                paths.push(path);
            }
        }
    }
    paths.sort_unstable();
    Ok(paths)
}

// Declaration order is the public JSONL key order.
#[derive(Serialize)]
struct Record<'a> {
    file: &'a str,
    group: usize,
    start: usize,
    end: usize,
    text: &'a str,
    term: &'a str,
    concept_id: &'a str,
    similarity: f64,
    preferred: bool,
    categories: &'a [String],
}

fn read_document(path: &Path) -> Result<(&str, String)> {
    let file = path
        .file_name()
        .and_then(|s| s.to_str())
        .ok_or_else(|| format!("invalid Unicode file name: {}", path.display()))?;
    Ok((file, read_text(path)?))
}

fn write_matches<'a>(
    out: impl Write,
    documents: impl IntoIterator<Item = Result<(&'a str, String)>>,
    matcher: &Matcher,
    options: &MatchOptions,
) -> Result<()> {
    let mut out = BufWriter::new(out);
    for document in documents {
        let (file, text) = document?;
        let groups = matcher.match_text(&text, options)?;
        let bytes = groups
            .iter()
            .flatten()
            .flat_map(|entry| [entry.start, entry.end]);
        let offsets = CharOffsets::for_offsets(&text, bytes);
        for (group, entries) in groups.into_iter().enumerate() {
            for entry in entries {
                let row = Record {
                    file,
                    group,
                    start: offsets.get(entry.start).ok_or("invalid match start")?,
                    end: offsets.get(entry.end).ok_or("invalid match end")?,
                    text: &entry.span_text,
                    term: &entry.term,
                    concept_id: &entry.concept_id,
                    similarity: entry.similarity,
                    preferred: entry.preferred,
                    categories: &entry.categories,
                };
                serde_json::to_writer(&mut out, &row)?;
                out.write_all(b"\n")?;
            }
        }
    }
    out.flush()?;
    Ok(())
}

impl MatchArgs {
    fn run(self) -> Result<()> {
        let build = BuildOptions {
            language: self.language,
            lowercase: self.lowercase,
            normalize_unicode: self.normalize_unicode,
        };
        let matcher = Matcher::new(load_rrf_files(&self.mrconso, &self.mrsty, build)?);
        let stopwords = self
            .stopwords
            .as_deref()
            .map(read_text)
            .transpose()?
            .unwrap_or_default();
        let options = MatchOptions {
            threshold: self.threshold,
            measure: self.similarity,
            window: self.window,
            min_match_length: self.min_match_length,
            overlapping_criteria: self.overlapping_criteria,
            accepted_categories: self
                .accepted_categories
                .map(|items| items.into_iter().collect()),
            keep_uppercase: self.keep_uppercase,
            best_match: !self.no_best_match,
            ignore_syntax: self.ignore_syntax,
            span_rules: SpanRules {
                stopwords: collect_stopwords(stopwords.lines().map(str::trim)),
                ..Default::default()
            },
        };
        let paths = documents(&self.input)?;
        let documents = paths.iter().map(|path| read_document(path));
        if let Some(path) = self.output {
            if path.try_exists().map_err(|e| file_error(&path, e))? {
                let target = fs::canonicalize(&path).map_err(|e| file_error(&path, e))?;
                for source in paths
                    .iter()
                    .chain([&self.mrconso, &self.mrsty])
                    .chain(&self.stopwords)
                {
                    if fs::canonicalize(source).map_err(|e| file_error(source, e))? == target {
                        return Err(
                            format!("output is also an input file: {}", path.display()).into()
                        );
                    }
                }
            }
            let documents = documents.collect::<Result<Vec<_>>>()?;
            let out = File::create(&path).map_err(|e| file_error(&path, e))?;
            write_matches(out, documents.into_iter().map(Ok), &matcher, &options)
        } else {
            write_matches(io::stdout().lock(), documents, &matcher, &options)
        }
    }
}

fn main() -> ExitCode {
    match Cli::parse().command {
        None => println!("speed-metal-oxide {}", speed_metal_oxide::VERSION),
        Some(Command::Match(args)) => {
            if let Err(error) = args.run() {
                eprintln!("{error}");
                return ExitCode::FAILURE;
            }
        }
    }
    ExitCode::SUCCESS
}
