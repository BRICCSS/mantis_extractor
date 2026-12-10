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
//! type = "geonames"                # name defaults to "geonames"
//! path = "cities500.txt"           # GeoNames main table, unzipped
//! feature_classes = ["P", "A.ADM1"]  # optional: classes or class.code
//! countries = ["FR", "US"]         # optional: ISO codes, compared exactly
//! min_population = 1000            # optional: class P rows only
//! threshold = 1.0                  # also lowercase, normalize_unicode and the matching keys
//!
//! [[source]]
//! type = "index"
//! path = "umls.smo"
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
    BuildOptions, CrossSource, Extractor, GeoNamesOptions, Measure, OverlappingCriteria, Source,
    SourceOptions, SpanRules, Vocabulary, check_feature_class, collect_stopwords,
    load_geonames_files, load_rrf_files,
};

use crate::{GEONAMES_SOURCE, Result, read_text};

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
    Geonames,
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
    // type = "index" and type = "geonames"
    path: Option<PathBuf>,
    // type = "index"
    validate: Option<bool>,
    // type = "geonames"
    feature_classes: Option<Vec<String>>,
    countries: Option<Vec<String>>,
    min_population: Option<u64>,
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
    Geonames(PathBuf, BuildOptions, GeoNamesOptions),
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
        let geonames_keys = [
            (entry.feature_classes.is_some(), "feature_classes"),
            (entry.countries.is_some(), "countries"),
            (entry.min_population.is_some(), "min_population"),
        ];
        let reject = |keys: &[(bool, &str)], kind: &str| {
            keys.iter()
                .try_for_each(|&(present, key)| only(present, key, kind))
        };
        let build = |language: String| BuildOptions {
            language,
            lowercase: entry.lowercase.unwrap_or(false),
            normalize_unicode: entry.normalize_unicode.unwrap_or(false),
        };
        let key = match entry.kind {
            Kind::Rrf => {
                only(entry.path.is_some(), "path", "rrf")?;
                only(entry.validate.is_some(), "validate", "rrf")?;
                reject(&geonames_keys, "rrf")?;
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
                )
            }
            Kind::Index => {
                reject(&rrf_keys, "index")?;
                reject(
                    &[
                        (entry.lowercase.is_some(), "lowercase"),
                        (entry.normalize_unicode.is_some(), "normalize_unicode"),
                    ],
                    "index",
                )?;
                reject(&geonames_keys, "index")?;
                let path = entry
                    .path
                    .as_deref()
                    .map(resolve)
                    .ok_or_else(|| fail("`path` is required for type = \"index\""))?;
                Key::Index(path, entry.validate.unwrap_or(false))
            }
            Kind::Geonames => {
                reject(&rrf_keys, "geonames")?;
                only(entry.validate.is_some(), "validate", "geonames")?;
                let path = entry
                    .path
                    .as_deref()
                    .map(resolve)
                    .ok_or_else(|| fail("`path` is required for type = \"geonames\""))?;
                // Checked before the file is read.
                for class in entry.feature_classes.iter().flatten() {
                    check_feature_class(class)
                        .map_err(|e| fail(&format!("`feature_classes`: {e}")))?;
                }
                let filter = GeoNamesOptions {
                    feature_classes: entry
                        .feature_classes
                        .clone()
                        .map(|items| items.into_iter().collect()),
                    countries: entry
                        .countries
                        .clone()
                        .map(|items| items.into_iter().collect()),
                    min_population: entry.min_population.unwrap_or(0),
                };
                // The main table has no language column; the vocabulary records none.
                Key::Geonames(path, build(String::new()), filter)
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
                    Key::Geonames(path, build, filter) => {
                        inputs.push(path.clone());
                        let store = load_geonames_files(path, build.clone(), filter)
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
        let name = match entry.kind {
            Kind::Geonames => Some(entry.name.unwrap_or_else(|| GEONAMES_SOURCE.to_owned())),
            Kind::Rrf | Kind::Index => entry.name,
        };
        builder = builder.source(Source {
            name,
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
    fn geonames_sources_with_the_same_file_and_settings_share_a_vocabulary() {
        // Task step 6: sources naming the same file with the same settings share one loaded
        // vocabulary, as RRF sources do. Country order doesn't matter; another filter does.
        let dir = tempfile::tempdir().unwrap();
        let fixture = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../core/tests/fixtures/synthetic/geonames.txt");
        std::fs::copy(fixture, dir.path().join("places.txt")).unwrap();
        let config = dir.path().join("extractor.toml");
        std::fs::write(
            &config,
            r#"
[[source]]
type = "geonames"
path = "places.txt"
countries = ["FR", "US"]

[[source]]
name = "same"
type = "geonames"
path = "places.txt"
countries = ["US", "FR"]
threshold = 1.0

[[source]]
name = "filtered"
type = "geonames"
path = "places.txt"
countries = ["US", "FR"]
min_population = 1000
"#,
        )
        .unwrap();
        let loaded = load(&config).unwrap();
        let extractor = &loaded.extractor;
        assert_eq!(
            extractor.source_names().collect::<Vec<_>>(),
            ["geonames", "same", "filtered"]
        );
        let vocabulary = |i| extractor.vocabulary(i).unwrap();
        assert!(Arc::ptr_eq(vocabulary(0), vocabulary(1)));
        assert!(!Arc::ptr_eq(vocabulary(0), vocabulary(2)));
        assert_eq!(vocabulary(0).build_options().language, "");
        // The file is an input, so `--output` can't replace it.
        assert!(loaded.inputs.contains(&dir.path().join("places.txt")));
    }
}
