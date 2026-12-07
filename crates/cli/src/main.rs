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
    load_rrf_files,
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
    /// JSONL destination. Defaults to standard output.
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

fn write_matches(
    out: impl Write,
    paths: &[PathBuf],
    matcher: &Matcher,
    options: &MatchOptions,
) -> Result<()> {
    let mut out = BufWriter::new(out);
    for path in paths {
        let file = path
            .file_name()
            .and_then(|s| s.to_str())
            .ok_or_else(|| format!("invalid Unicode file name: {}", path.display()))?;
        let text = read_text(path)?;
        let groups = matcher.match_text(&text, options)?;
        let offsets = CharOffsets::new(&text);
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
                    categories: &entry.semantic_types,
                };
                serde_json::to_writer(&mut out, &row)?;
                out.write_all(b"\n")?;
            }
        }
    }
    out.flush()?;
    Ok(())
}

// Build named output beside its destination so a failed run preserves any previous file.
fn write_output(path: &Path, write: impl FnOnce(File) -> Result<()>) -> Result<()> {
    let mut create = File::options();
    create.write(true).create_new(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        create.mode(0o600);
    }
    let mut attempt = 0_u64;
    let (temp, file) = loop {
        let temp = path.with_file_name(format!(
            ".speed-metal-oxide-{}-{attempt}.tmp",
            std::process::id()
        ));
        if temp != path {
            match create.open(&temp) {
                Ok(file) => break (temp, file),
                Err(e) if e.kind() == io::ErrorKind::AlreadyExists => (),
                Err(e) => return Err(file_error(path, e).into()),
            }
        }
        attempt += 1;
    };
    let result =
        write(file).and_then(|()| fs::rename(&temp, path).map_err(|e| file_error(path, e).into()));
    if result.is_err() {
        let _ = fs::remove_file(temp);
    }
    result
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
            accepted_semtypes: self
                .accepted_categories
                .map(|items| items.into_iter().collect()),
            keep_uppercase: self.keep_uppercase,
            best_match: !self.no_best_match,
            ignore_syntax: self.ignore_syntax,
            span_rules: SpanRules {
                stopwords: stopwords.lines().map(str::to_owned).collect(),
                ..Default::default()
            },
        };
        let paths = documents(&self.input)?;
        if let Some(mut path) = self.output {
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
                if !fs::metadata(&target)
                    .map_err(|e| file_error(&path, e))?
                    .is_file()
                {
                    let out = File::options()
                        .write(true)
                        .open(&target)
                        .map_err(|e| file_error(&path, e))?;
                    return write_matches(out, &paths, &matcher, &options);
                }
                path = target;
            }
            write_output(&path, |out| write_matches(out, &paths, &matcher, &options))
        } else {
            write_matches(io::stdout().lock(), &paths, &matcher, &options)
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
