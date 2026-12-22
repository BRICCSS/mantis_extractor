//! Match local text files against one vocabulary or several (`match --config`), and build, check
//! and inspect index files.

mod config;

use std::error::Error;
use std::fs::{self, File};
use std::io::{self, BufWriter, Write};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::LazyLock;

use clap::{Args, Parser, Subcommand};
use mantis_extractor::{
    BuildOptions, CallOptions, CharOffsets, DEFAULT_PREFIX_FILTER, Extractor, IndexInfo,
    IndexOptions, Mapping, MatchGroup, MatchOptions, Matcher, Measure, OverlappingCriteria,
    SpanRules, build_index_with, check_source_name, collect_stopwords, load_mapping,
    load_rrf_files, read_index_info, validate_index,
};
use serde::Serialize;

type Result<T> = std::result::Result<T, Box<dyn Error>>;

/// What `--version` and the bare command print after the program name: the library version and
/// the index format it writes (M13).
static VERSION_LINE: LazyLock<String> = LazyLock::new(|| {
    format!(
        "{} (index format {})",
        mantis_extractor::VERSION,
        mantis_extractor::INDEX_FORMAT_VERSION
    )
});

/// Fast concept extraction from text.
#[derive(Parser)]
#[command(name = "mantis-extractor", version = VERSION_LINE.as_str(), about)]
struct Cli {
    #[command(subcommand)]
    command: Option<Command>,
}

#[derive(Subcommand)]
enum Command {
    /// Match UTF-8 .txt files in a directory and write one JSON line per concept. With
    /// --config, match several sources described in a TOML file.
    Match(MatchArgs),
    /// Build an index file from RRF tables or a mapping file and swap it in at PATH.
    Build(BuildArgs),
    /// Fully check an index (checksum and structure) and record the check.
    Validate(ValidateArgs),
    /// Print an index header as JSON.
    Info(InfoArgs),
}

/// Index build settings (R8.4).
#[derive(Args)]
struct BuildSettings {
    #[arg(long, default_value = "ENG")]
    language: String,
    #[arg(long)]
    lowercase: bool,
    #[arg(long)]
    normalize_unicode: bool,
    /// Leave out the prefix filter's data, which speeds up matching at high thresholds. The
    /// index is smaller and results don't change.
    #[arg(long)]
    no_prefix_filter: bool,
}

impl BuildSettings {
    fn options(&self) -> BuildOptions {
        BuildOptions {
            language: self.language.clone(),
            lowercase: self.lowercase,
            normalize_unicode: self.normalize_unicode,
        }
    }

    fn index_options(&self) -> IndexOptions {
        IndexOptions {
            prefix_filter: DEFAULT_PREFIX_FILTER && !self.no_prefix_filter,
        }
    }
}

#[derive(Args)]
struct BuildArgs {
    /// Path to the MRCONSO vocabulary table.
    #[arg(long, required_unless_present = "mapping", requires = "mrsty")]
    mrconso: Option<PathBuf>,
    /// Path to the MRSTY category table.
    #[arg(long, required_unless_present = "mapping", requires = "mrconso")]
    mrsty: Option<PathBuf>,
    /// Mapping file (TOML) that describes delimited text files and their columns, instead of
    /// RRF tables. Its optional `language` label replaces --language.
    #[arg(
        long,
        value_name = "FILE",
        conflicts_with_all = ["mrconso", "mrsty", "language"]
    )]
    mapping: Option<PathBuf>,
    /// Index pointer file to create or replace. The data file is written beside it.
    #[arg(long, value_name = "PATH")]
    output: PathBuf,
    #[command(flatten)]
    settings: BuildSettings,
    /// Optional name recorded in the index header, which `match --config` uses when a source
    /// has no name. Only A-Z, a-z, 0-9, '_', '-' and '.'.
    #[arg(long, value_parser = source_name)]
    source_name: Option<String>,
}

#[derive(Args)]
struct ValidateArgs {
    /// Index pointer file or data file.
    path: PathBuf,
    /// Also write a pointer file here that names the validated data file, so later opens of
    /// it are trusted (for a copied or downloaded data file).
    #[arg(long, value_name = "FILE")]
    pointer: Option<PathBuf>,
}

#[derive(Args)]
struct InfoArgs {
    /// Index pointer file or data file.
    path: PathBuf,
}

#[derive(Args)]
struct MatchArgs {
    /// Path to the MRCONSO vocabulary table.
    #[arg(
        long,
        required_unless_present_any = ["index", "config", "mapping"],
        requires = "mrsty"
    )]
    mrconso: Option<PathBuf>,
    /// Path to the MRSTY category table.
    #[arg(
        long,
        required_unless_present_any = ["index", "config", "mapping"],
        requires = "mrconso"
    )]
    mrsty: Option<PathBuf>,
    /// Mapping file (TOML) that describes delimited text files and their columns, instead of
    /// RRF tables. Its optional `language` label replaces --language.
    #[arg(
        long,
        value_name = "FILE",
        conflicts_with_all = ["mrconso", "mrsty", "language"]
    )]
    mapping: Option<PathBuf>,
    /// Index pointer file (or data file) from `build`, instead of RRF tables.
    #[arg(
        long,
        value_name = "PATH",
        conflicts_with_all = [
            "mrconso", "mrsty", "mapping", "language", "lowercase", "normalize_unicode",
            "no_prefix_filter",
        ]
    )]
    index: Option<PathBuf>,
    /// TOML file describing several sources, their settings, stopwords and cross_source.
    /// Replaces every vocabulary and per-source flag. Each JSON line gains source and
    /// qualified_id.
    #[arg(
        long,
        value_name = "FILE",
        conflicts_with_all = [
            "mrconso", "mrsty", "index", "mapping", "language", "lowercase", "normalize_unicode",
            "no_prefix_filter",
            "threshold", "similarity", "window", "min_match_length", "overlapping_criteria",
            "accepted_categories", "keep_uppercase", "stopwords",
        ]
    )]
    config: Option<PathBuf>,
    /// Directory containing the input documents.
    #[arg(long, value_name = "DIR")]
    input: PathBuf,
    /// Write JSONL to stdout by default, or create or truncate FILE after reading all inputs.
    /// The CLI rejects canonical input paths, so avoid using another hard link to an input as FILE.
    #[arg(long, value_name = "FILE")]
    output: Option<PathBuf>,
    #[command(flatten)]
    settings: BuildSettings,
    #[arg(long, default_value_t = mantis_extractor::DEFAULT_THRESHOLD, value_parser = threshold)]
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

/// Checked before any vocabulary is loaded.
fn source_name(value: &str) -> std::result::Result<String, String> {
    check_source_name(value)
        .map(|()| value.to_owned())
        .map_err(|e| e.to_string())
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
    #[serde(skip_serializing_if = "Option::is_none")]
    source: Option<&'a str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    qualified_id: Option<String>,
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

/// One vocabulary with options per call, or several sources from a config file.
enum Engine {
    Matcher(Matcher, MatchOptions),
    Extractor(Extractor, CallOptions),
}

impl Engine {
    /// Groups in output order, each with its source name in config mode.
    fn groups(&self, text: &str) -> Result<Vec<(Option<&str>, MatchGroup)>> {
        Ok(match self {
            Self::Matcher(matcher, options) => matcher
                .match_text(text, options)?
                .into_iter()
                .map(|group| (None, group))
                .collect(),
            Self::Extractor(extractor, call) => extractor
                .match_text(text, call)?
                .into_iter()
                .map(|group| (extractor.source_name(group.source), group.entries))
                .collect(),
        })
    }
}

fn write_matches<'a>(
    out: impl Write,
    documents: impl IntoIterator<Item = Result<(&'a str, String)>>,
    engine: &Engine,
) -> Result<()> {
    let mut out = BufWriter::new(out);
    for document in documents {
        let (file, text) = document?;
        let groups = engine.groups(&text)?;
        let bytes = groups
            .iter()
            .flat_map(|(_, entries)| entries)
            .flat_map(|entry| [entry.start, entry.end]);
        let offsets = CharOffsets::for_offsets(&text, bytes);
        for (group, (source, entries)) in groups.into_iter().enumerate() {
            for entry in entries {
                let row = Record {
                    file,
                    group,
                    start: offsets.get(entry.start).ok_or("invalid match start")?,
                    end: offsets.get(entry.end).ok_or("invalid match end")?,
                    text: &entry.span_text,
                    term: &entry.term,
                    concept_id: &entry.concept_id,
                    source,
                    qualified_id: source.map(|name| format!("{name}:{}", entry.concept_id)),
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

// Declaration order is the public JSON key order.
#[derive(Serialize)]
struct Info<'a> {
    format_version: u32,
    library_version: &'a str,
    language: &'a str,
    lowercase: bool,
    normalize_unicode: bool,
    source_name: Option<&'a str>,
    term_count: u64,
    concept_count: u64,
    prefix_filter: bool,
    file_size: u64,
    data_file: String,
}

fn print_info(info: &IndexInfo) -> Result<()> {
    let info = Info {
        format_version: info.format_version,
        library_version: &info.library_version,
        language: &info.build_options.language,
        lowercase: info.build_options.lowercase,
        normalize_unicode: info.build_options.normalize_unicode,
        source_name: info.source_name.as_deref(),
        term_count: info.term_count,
        concept_count: info.concept_count,
        prefix_filter: info.prefix_filter,
        file_size: info.file_size,
        data_file: info.data_file.display().to_string(),
    };
    let mut out = io::stdout().lock();
    serde_json::to_writer(&mut out, &info)?;
    out.write_all(b"\n")?;
    Ok(())
}

impl BuildArgs {
    fn run(self) -> Result<()> {
        let store = match (&self.mapping, &self.mrconso, &self.mrsty) {
            (Some(mapping), ..) => load_mapping(
                &Mapping::from_file(mapping)?,
                self.settings.lowercase,
                self.settings.normalize_unicode,
            )?,
            (None, Some(mrconso), Some(mrsty)) => {
                load_rrf_files(mrconso, mrsty, self.settings.options())?
            }
            _ => return Err("supply --mapping or both --mrconso and --mrsty".into()),
        };
        print_info(&build_index_with(
            &store,
            &self.output,
            self.source_name.as_deref(),
            &self.settings.index_options(),
        )?)
    }
}

impl MatchArgs {
    /// The engine and every file it read, so the output can't replace one of them.
    fn engine(&mut self) -> Result<(Engine, Vec<PathBuf>)> {
        let call = CallOptions {
            best_match: !self.no_best_match,
            ignore_syntax: self.ignore_syntax,
        };
        if let Some(config) = &self.config {
            let loaded = config::load(config)?;
            return Ok((Engine::Extractor(loaded.extractor, call), loaded.inputs));
        }
        let vocabulary = (
            self.index.take(),
            self.mapping.take(),
            self.mrconso.take(),
            self.mrsty.take(),
        );
        let (matcher, mut inputs) = match vocabulary {
            (Some(index), ..) => {
                let data_file = read_index_info(&index)?.data_file;
                (Matcher::open(&index, false)?, vec![index, data_file])
            }
            (None, Some(file), ..) => {
                let mapping = Mapping::from_file(&file)?;
                let store = load_mapping(
                    &mapping,
                    self.settings.lowercase,
                    self.settings.normalize_unicode,
                )?;
                // The mapping and its data files are inputs, so --output can't replace them.
                let mut inputs = vec![file];
                inputs.extend(mapping.paths().map(Path::to_owned));
                (
                    Matcher::new_with(store, &self.settings.index_options())?,
                    inputs,
                )
            }
            (None, None, Some(mrconso), Some(mrsty)) => {
                let store = load_rrf_files(&mrconso, &mrsty, self.settings.options())?;
                (
                    Matcher::new_with(store, &self.settings.index_options())?,
                    vec![mrconso, mrsty],
                )
            }
            _ => {
                return Err(
                    "supply --config, --index, --mapping or both --mrconso and --mrsty".into(),
                );
            }
        };
        let stopwords = self
            .stopwords
            .as_deref()
            .map(read_text)
            .transpose()?
            .unwrap_or_default();
        inputs.extend(self.stopwords.iter().cloned());
        let options = MatchOptions {
            threshold: self.threshold,
            measure: self.similarity,
            window: self.window,
            min_match_length: self.min_match_length,
            overlapping_criteria: self.overlapping_criteria,
            accepted_categories: self
                .accepted_categories
                .take()
                .map(|items| items.into_iter().collect()),
            keep_uppercase: self.keep_uppercase,
            // Not a CLI option yet (M7a): the core default.
            rank_by_similarity: MatchOptions::default().rank_by_similarity,
            best_match: call.best_match,
            ignore_syntax: call.ignore_syntax,
            span_rules: SpanRules {
                stopwords: collect_stopwords(stopwords.lines().map(str::trim)),
                ..Default::default()
            },
        };
        Ok((Engine::Matcher(matcher, options), inputs))
    }

    fn run(mut self) -> Result<()> {
        let (engine, inputs) = self.engine()?;
        let paths = documents(&self.input)?;
        let documents = paths.iter().map(|path| read_document(path));
        if let Some(path) = self.output {
            if path.try_exists().map_err(|e| file_error(&path, e))? {
                let target = fs::canonicalize(&path).map_err(|e| file_error(&path, e))?;
                for source in paths.iter().chain(&inputs) {
                    if fs::canonicalize(source).map_err(|e| file_error(source, e))? == target {
                        return Err(
                            format!("output is also an input file: {}", path.display()).into()
                        );
                    }
                }
            }
            let documents = documents.collect::<Result<Vec<_>>>()?;
            let out = File::create(&path).map_err(|e| file_error(&path, e))?;
            write_matches(out, documents.into_iter().map(Ok), &engine)
        } else {
            write_matches(io::stdout().lock(), documents, &engine)
        }
    }
}

fn main() -> ExitCode {
    let result = match Cli::parse().command {
        None => {
            println!("mantis-extractor {}", *VERSION_LINE);
            Ok(())
        }
        Some(Command::Match(args)) => args.run(),
        Some(Command::Build(args)) => args.run(),
        Some(Command::Validate(args)) => validate_index(&args.path, args.pointer.as_deref())
            .map_err(Into::into)
            .and_then(|info| print_info(&info)),
        Some(Command::Info(args)) => read_index_info(&args.path)
            .map_err(Into::into)
            .and_then(|info| print_info(&info)),
    };
    if let Err(error) = result {
        eprintln!("{error}");
        return ExitCode::FAILURE;
    }
    ExitCode::SUCCESS
}
