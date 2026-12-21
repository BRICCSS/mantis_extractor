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
//! lowercase = true                 # also language, normalize_unicode, prefix_filter
//! threshold = 0.9                  # also similarity, window, min_match_length,
//! accepted_categories = ["T047"]   # overlapping_criteria, keep_uppercase
//!
//! [[source]]
//! name = "places"                  # required for type = "mapping"
//! type = "mapping"
//! mapping = "geonames.toml"        # delimited text files and their columns (R9.4–R9.6)
//! threshold = 1.0                  # also lowercase, normalize_unicode, prefix_filter
//!                                  # and the matching keys
//!
//! [[source]]
//! type = "index"
//! path = "umls.mantis"
//! validate = false
//! ```
//!
//! Relative paths are resolved against the config file's folder; paths inside a mapping file
//! resolve against the mapping's own folder. Unknown keys are errors. A file with no
//! `[[source]]` is valid: it prints a warning and matches nothing.
//! Errors name the file, the source and the key; they never contain document text.

use std::path::{Path, PathBuf};
use std::sync::Arc;

use mantis_extractor::{
    BuildOptions, CrossSource, Extractor, IndexOptions, Mapping, Measure, OverlappingCriteria,
    Source, SourceOptions, SpanRules, Vocabulary, collect_stopwords, load_mapping, load_rrf_files,
};
use serde::Deserialize;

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
    Mapping,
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
    prefix_filter: Option<bool>,
    // type = "index"
    path: Option<PathBuf>,
    validate: Option<bool>,
    // type = "mapping"
    mapping: Option<PathBuf>,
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
    Rrf(PathBuf, PathBuf, BuildOptions, IndexOptions),
    Index(PathBuf, bool),
    /// The canonical mapping path, lowercase, normalize_unicode and the index options.
    Mapping(PathBuf, bool, bool, IndexOptions),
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
        // Keys that belong to one type only.
        let rrf_keys = [
            (entry.mrconso.is_some(), "mrconso"),
            (entry.mrsty.is_some(), "mrsty"),
            (entry.language.is_some(), "language"),
        ];
        let mapping_keys = [(entry.mapping.is_some(), "mapping")];
        let reject = |keys: &[(bool, &str)], kind: &str| {
            keys.iter()
                .try_for_each(|&(present, key)| only(present, key, kind))
        };
        let build = |language: String| BuildOptions {
            language,
            lowercase: entry.lowercase.unwrap_or(false),
            normalize_unicode: entry.normalize_unicode.unwrap_or(false),
        };
        let index_options = IndexOptions {
            prefix_filter: entry
                .prefix_filter
                .unwrap_or(IndexOptions::default().prefix_filter),
        };
        // The mapping file as the config names it, for loading and messages.
        let mut mapping_file = None;
        let key = match entry.kind {
            Kind::Rrf => {
                only(entry.path.is_some(), "path", "rrf")?;
                only(entry.validate.is_some(), "validate", "rrf")?;
                reject(&mapping_keys, "rrf")?;
                let required = |value: &Option<PathBuf>, key: &str| {
                    value
                        .as_deref()
                        .map(resolve)
                        .ok_or_else(|| fail(&format!("`{key}` is required for type = \"rrf\"")))
                };
                Key::Rrf(
                    required(&entry.mrconso, "mrconso")?,
                    required(&entry.mrsty, "mrsty")?,
                    build(entry.language.clone().unwrap_or_else(|| "ENG".into())),
                    index_options,
                )
            }
            Kind::Index => {
                reject(&rrf_keys, "index")?;
                reject(
                    &[
                        (entry.lowercase.is_some(), "lowercase"),
                        (entry.normalize_unicode.is_some(), "normalize_unicode"),
                        (entry.prefix_filter.is_some(), "prefix_filter"),
                    ],
                    "index",
                )?;
                reject(&mapping_keys, "index")?;
                let path = entry
                    .path
                    .as_deref()
                    .map(resolve)
                    .ok_or_else(|| fail("`path` is required for type = \"index\""))?;
                Key::Index(path, entry.validate.unwrap_or(false))
            }
            Kind::Mapping => {
                reject(&rrf_keys, "mapping")?;
                only(entry.path.is_some(), "path", "mapping")?;
                only(entry.validate.is_some(), "validate", "mapping")?;
                if entry.name.is_none() {
                    return Err(fail("`name` is required for type = \"mapping\"").into());
                }
                let path = entry
                    .mapping
                    .as_deref()
                    .map(resolve)
                    .ok_or_else(|| fail("`mapping` is required for type = \"mapping\""))?;
                let canonical = std::fs::canonicalize(&path)
                    .map_err(|e| fail(&format!("could not read {}: {e}", path.display())))?;
                mapping_file = Some(path);
                Key::Mapping(
                    canonical,
                    entry.lowercase.unwrap_or(false),
                    entry.normalize_unicode.unwrap_or(false),
                    index_options,
                )
            }
        };
        let vocabulary = match vocabularies.iter().find(|(k, _)| *k == key) {
            Some((_, shared)) => Arc::clone(shared),
            None => {
                let vocabulary = match &key {
                    Key::Rrf(mrconso, mrsty, build, index) => {
                        inputs.extend([mrconso.clone(), mrsty.clone()]);
                        let store = load_rrf_files(mrconso, mrsty, build.clone())
                            .map_err(|e| fail(&e.to_string()))?;
                        Vocabulary::new_with(store, index).map_err(|e| fail(&e.to_string()))?
                    }
                    Key::Mapping(_, lowercase, normalize_unicode, index) => {
                        let file = mapping_file
                            .ok_or_else(|| fail("`mapping` is required for type = \"mapping\""))?;
                        let mapping =
                            Mapping::from_file(&file).map_err(|e| fail(&e.to_string()))?;
                        inputs.push(file);
                        inputs.extend(mapping.paths().map(Path::to_owned));
                        let store = load_mapping(&mapping, *lowercase, *normalize_unicode)
                            .map_err(|e| fail(&e.to_string()))?;
                        Vocabulary::new_with(store, index).map_err(|e| fail(&e.to_string()))?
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
            // Not a config-file key yet (M7a): the core default.
            rank_by_similarity: defaults.rank_by_similarity,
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mapping_sources_with_the_same_file_and_settings_share_a_vocabulary() {
        // Task step 13: sources naming the same mapping (by canonical path) with the same
        // normalization share one loaded vocabulary; other normalization loads another.
        let dir = tempfile::tempdir().unwrap();
        let fixture = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../core/tests/fixtures/synthetic/geonames.txt");
        std::fs::copy(fixture, dir.path().join("places.txt")).unwrap();
        std::fs::create_dir(dir.path().join("sub")).unwrap();
        std::fs::write(
            dir.path().join("places.toml"),
            "[[file]]\npath = \"places.txt\"\ndelimiter = \"\\t\"\nheader = false\n\
             quoting = false\nid = 0\nterms = [{ column = 1, preferred = true }]\n",
        )
        .unwrap();
        let config = dir.path().join("extractor.toml");
        std::fs::write(
            &config,
            r#"
[[source]]
name = "places"
type = "mapping"
mapping = "places.toml"

[[source]]
name = "same"
type = "mapping"
mapping = "sub/../places.toml"
threshold = 1.0
prefix_filter = true

[[source]]
name = "folded"
type = "mapping"
mapping = "places.toml"
lowercase = true

[[source]]
name = "small"
type = "mapping"
mapping = "places.toml"
prefix_filter = false
"#,
        )
        .unwrap();
        let loaded = load(&config).unwrap();
        let extractor = &loaded.extractor;
        assert_eq!(
            extractor.source_names().collect::<Vec<_>>(),
            ["places", "same", "folded", "small"]
        );
        let vocabulary = |i| extractor.vocabulary(i).unwrap();
        assert!(Arc::ptr_eq(vocabulary(0), vocabulary(1)));
        assert!(!Arc::ptr_eq(vocabulary(0), vocabulary(2)));
        assert!(vocabulary(2).build_options().lowercase);
        // M11: prefix_filter is a build setting too, with the core's default.
        assert!(!Arc::ptr_eq(vocabulary(0), vocabulary(3)));
        let filters = [0, 1, 2, 3].map(|i| vocabulary(i).prefix_filter());
        let default = mantis_extractor::DEFAULT_PREFIX_FILTER;
        assert_eq!(filters, [default, true, default, false]);
        // The mapping and its data file are inputs, so `--output` can't replace them.
        assert!(loaded.inputs.contains(&dir.path().join("places.toml")));
        assert!(loaded.inputs.contains(&dir.path().join("places.txt")));
    }
}
