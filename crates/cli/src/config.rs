//! `match --config FILE`: several sources in one extractor, described in TOML (D1).
//!
//! ```toml
//! stopwords = "stopwords.txt"      # optional, one stopword per line
//! cross_source = "source_order"    # optional: score, length or source_order
//!
//! [[source]]
//! name = "umls"                    # optional for type = "index" when the index stores one
//! type = "rrf"
//! mrconso = "MRCONSO.RRF"
//! mrsty = "MRSTY.RRF"
//! lowercase = true                 # also language, normalize_unicode
//! threshold = 0.7                  # also similarity, window, min_match_length,
//! accepted_categories = ["T047"]   # overlapping_criteria, keep_uppercase
//!
//! [[source]]
//! type = "index"
//! path = "geo.smo"
//! validate = false
//! ```
//!
//! Relative paths are resolved against the config file's folder. Unknown keys are errors. A
//! file with no `[[source]]` is valid: it prints a warning and matches nothing.
//! Errors name the file, the source and the key; they never contain document text.

use std::path::{Path, PathBuf};
use std::sync::Arc;

use serde::Deserialize;
use speed_metal_oxide::{
    BuildOptions, CrossSource, Extractor, Measure, OverlappingCriteria, Source, SourceOptions,
    SpanRules, Vocabulary, collect_stopwords, load_rrf_files,
};

use crate::{Result, read_text};

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct ConfigFile {
    stopwords: Option<PathBuf>,
    cross_source: Option<String>,
    #[serde(default)]
    source: Vec<SourceEntry>,
}

#[derive(Deserialize, Clone, Copy, PartialEq, Eq)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Rrf,
    Index,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct SourceEntry {
    name: Option<String>,
    #[serde(rename = "type")]
    kind: Kind,
    // type = "rrf"
    mrconso: Option<PathBuf>,
    mrsty: Option<PathBuf>,
    language: Option<String>,
    lowercase: Option<bool>,
    normalize_unicode: Option<bool>,
    // type = "index"
    path: Option<PathBuf>,
    validate: Option<bool>,
    // Matching settings of this source.
    threshold: Option<f64>,
    similarity: Option<String>,
    window: Option<usize>,
    min_match_length: Option<usize>,
    overlapping_criteria: Option<String>,
    #[serde(alias = "accepted_semtypes")]
    accepted_categories: Option<Vec<String>>,
    keep_uppercase: Option<bool>,
}

/// An extractor loaded from a config file, and every file it read.
pub(crate) struct Loaded {
    pub(crate) extractor: Extractor,
    pub(crate) inputs: Vec<PathBuf>,
}

/// What identifies one vocabulary, so sources naming the same files share it.
#[derive(PartialEq)]
enum Key {
    Rrf(PathBuf, PathBuf, BuildOptions),
    Index(PathBuf, bool),
}

pub(crate) fn load(file: &Path) -> Result<Loaded> {
    let fail = |what: String| format!("{}: {what}", file.display());
    let text = read_text(file)?;
    let config: ConfigFile = toml::from_str(&text).map_err(|e| fail(e.to_string()))?;
    let folder = file.parent().unwrap_or(Path::new(""));
    let resolve = |path: &Path| folder.join(path);
    let mut inputs = vec![file.to_owned()];

    let mut span_rules = SpanRules::default();
    if let Some(path) = &config.stopwords {
        let path = resolve(path);
        let words = read_text(&path)?;
        span_rules.stopwords = collect_stopwords(words.lines().map(str::trim));
        inputs.push(path);
    }
    let cross_source = config
        .cross_source
        .as_deref()
        .map(str::parse::<CrossSource>)
        .transpose()
        .map_err(|e| fail(e.to_owned()))?;

    if config.source.is_empty() {
        eprintln!(
            "warning: {}: no [[source]] entries; nothing will match",
            file.display()
        );
    }
    let mut vocabularies: Vec<(Key, Arc<Vocabulary>)> = Vec::new();
    let mut builder = Extractor::builder()
        .span_rules(span_rules)
        .cross_source(cross_source);
    for (i, entry) in config.source.into_iter().enumerate() {
        let fail = |what: &str| fail(format!("source {}: {what}", i + 1));
        let only = |present: bool, key: &str, kind: &str| {
            if present {
                Err(fail(&format!(
                    "`{key}` is not allowed for type = \"{kind}\""
                )))
            } else {
                Ok(())
            }
        };
        let key = match entry.kind {
            Kind::Rrf => {
                only(entry.path.is_some(), "path", "rrf")?;
                only(entry.validate.is_some(), "validate", "rrf")?;
                let required = |value: &Option<PathBuf>, key: &str| {
                    value
                        .as_deref()
                        .map(resolve)
                        .ok_or_else(|| fail(&format!("`{key}` is required for type = \"rrf\"")))
                };
                let build = BuildOptions {
                    language: entry.language.clone().unwrap_or_else(|| "ENG".into()),
                    lowercase: entry.lowercase.unwrap_or(false),
                    normalize_unicode: entry.normalize_unicode.unwrap_or(false),
                };
                Key::Rrf(
                    required(&entry.mrconso, "mrconso")?,
                    required(&entry.mrsty, "mrsty")?,
                    build,
                )
            }
            Kind::Index => {
                for (present, key) in [
                    (entry.mrconso.is_some(), "mrconso"),
                    (entry.mrsty.is_some(), "mrsty"),
                    (entry.language.is_some(), "language"),
                    (entry.lowercase.is_some(), "lowercase"),
                    (entry.normalize_unicode.is_some(), "normalize_unicode"),
                ] {
                    only(present, key, "index")?;
                }
                let path = entry
                    .path
                    .as_deref()
                    .map(resolve)
                    .ok_or_else(|| fail("`path` is required for type = \"index\""))?;
                Key::Index(path, entry.validate.unwrap_or(false))
            }
        };
        let vocabulary = match vocabularies.iter().find(|(k, _)| *k == key) {
            Some((_, shared)) => Arc::clone(shared),
            None => {
                let vocabulary = match &key {
                    Key::Rrf(mrconso, mrsty, build) => {
                        inputs.extend([mrconso.clone(), mrsty.clone()]);
                        let store = load_rrf_files(mrconso, mrsty, build.clone())
                            .map_err(|e| fail(&e.to_string()))?;
                        Vocabulary::new(store).map_err(|e| fail(&e.to_string()))?
                    }
                    Key::Index(path, validate) => {
                        let vocabulary =
                            Vocabulary::open(path, *validate).map_err(|e| fail(&e.to_string()))?;
                        inputs.push(path.clone());
                        inputs.extend(vocabulary.info().map(|info| info.data_file));
                        vocabulary
                    }
                };
                let vocabulary = Arc::new(vocabulary);
                vocabularies.push((key, Arc::clone(&vocabulary)));
                vocabulary
            }
        };
        let defaults = SourceOptions::default();
        let options = SourceOptions {
            threshold: entry.threshold.unwrap_or(defaults.threshold),
            measure: match &entry.similarity {
                Some(name) => name.parse::<Measure>().map_err(fail)?,
                None => defaults.measure,
            },
            window: entry.window.unwrap_or(defaults.window),
            min_match_length: entry.min_match_length.unwrap_or(defaults.min_match_length),
            overlapping_criteria: match &entry.overlapping_criteria {
                Some(name) => name.parse::<OverlappingCriteria>().map_err(fail)?,
                None => defaults.overlapping_criteria,
            },
            accepted_categories: entry
                .accepted_categories
                .map(|items| items.into_iter().collect()),
            keep_uppercase: entry.keep_uppercase.unwrap_or(defaults.keep_uppercase),
        };
        builder = builder.source(Source {
            name: entry.name,
            vocabulary,
            options,
        });
    }
    let extractor = builder.build().map_err(|e| fail(e.to_string()))?;
    Ok(Loaded { extractor, inputs })
}
