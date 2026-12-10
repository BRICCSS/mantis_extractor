//! GeoNames main-table loader (`allCountries.txt`, `cities500.txt` and the other dump files with
//! the same 19 columns).
//!
//! Each kept row becomes one concept whose ID is its `geonameid`. Its terms are `name`
//! (preferred) and `asciiname` (not preferred); the `alternatenames` column is never used. Its
//! categories are the feature class (`P`), the class and code joined by a dot (`P.PPLC`) and the
//! country code (`FR`), each left out when its field is empty.

use std::collections::BTreeSet;
use std::fs::File;
use std::io::{self, BufRead, BufReader};
use std::path::{Path, PathBuf};

use thiserror::Error;

use crate::{BuildOptions, ConceptStore, ConceptStoreBuilder};

/// Columns in a GeoNames main-table row.
const COLUMNS: usize = 19;
const ID: usize = 0;
const NAME: usize = 1;
const ASCII_NAME: usize = 2;
const FEATURE_CLASS: usize = 6;
const FEATURE_CODE: usize = 7;
const COUNTRY: usize = 8;
const POPULATION: usize = 14;

/// Rows a GeoNames load keeps. The default keeps every row.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct GeoNamesOptions {
    /// Keep only rows whose feature class (`P`) or class and code (`P.PPLC`) is listed. Each
    /// entry must pass [`check_feature_class`]. `None` keeps every class.
    pub feature_classes: Option<BTreeSet<String>>,
    /// Keep only rows whose country code is listed, compared exactly. Rows with no country are
    /// dropped when this is set. `None` keeps every country.
    pub countries: Option<BTreeSet<String>>,
    /// Drop class `P` rows whose population is below this or empty. Rows of other classes are
    /// kept whatever their population. `0` turns the filter off.
    pub min_population: u64,
}

/// A malformed or unreadable row. Only the one-based line is reported, never row text (R12.2).
#[derive(Debug, Error, PartialEq, Eq)]
#[error("invalid or unreadable GeoNames row at line {line}")]
pub struct GeoNamesRowError {
    /// One-based line number.
    pub line: usize,
}

/// A `feature_classes` entry that is neither a class (`P`) nor a class and code (`P.PPLC`).
#[derive(Debug, Error, PartialEq, Eq)]
#[error(
    "invalid feature class {entry:?}: expected one uppercase letter such as P, or a class and \
     code such as P.PPLC"
)]
pub struct InvalidFeatureClass {
    /// The rejected entry.
    pub entry: String,
}

/// Failure loading GeoNames rows from a reader.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum GeoNamesError {
    /// A row is malformed, not UTF-8, or could not be read.
    #[error(transparent)]
    Row(#[from] GeoNamesRowError),
    /// A `feature_classes` entry is invalid. Checked before any row is read.
    #[error(transparent)]
    FeatureClass(#[from] InvalidFeatureClass),
}

/// Failure loading a GeoNames file from disk.
#[derive(Debug, Error)]
pub enum GeoNamesFileError {
    /// The file could not be opened or read.
    #[error("could not read {0}: {1}")]
    Io(PathBuf, io::ErrorKind),
    /// The file contains a malformed or non-UTF-8 row.
    #[error("{0}: {1}")]
    Row(PathBuf, GeoNamesRowError),
    /// A `feature_classes` entry is invalid. Checked before the file is opened.
    #[error(transparent)]
    FeatureClass(#[from] InvalidFeatureClass),
}

/// Check one `feature_classes` entry: one uppercase ASCII letter (`P`), or a letter, a dot and a
/// nonempty code of uppercase ASCII letters and digits (`P.PPLC`, `S.ADM1`).
///
/// [`load_geonames`] and [`load_geonames_files`] check every entry before reading; callers can
/// run this earlier, for example before opening a large file.
pub fn check_feature_class(entry: &str) -> Result<(), InvalidFeatureClass> {
    let bytes = entry.as_bytes();
    let valid = match bytes {
        [class] => class.is_ascii_uppercase(),
        [class, b'.', code @ ..] => {
            class.is_ascii_uppercase()
                && !code.is_empty()
                && code
                    .iter()
                    .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
        }
        _ => false,
    };
    if valid {
        Ok(())
    } else {
        Err(InvalidFeatureClass {
            entry: entry.to_owned(),
        })
    }
}

fn check_filter(filter: &GeoNamesOptions) -> Result<(), InvalidFeatureClass> {
    filter
        .feature_classes
        .iter()
        .flatten()
        .try_for_each(|entry| check_feature_class(entry))
}

/// Load a GeoNames main table from a UTF-8 reader.
///
/// `options.language` is stored with the vocabulary but not used to filter: the main table has
/// no language column. Names that normalize to nothing are skipped, and a place with no
/// remaining name is left out.
pub fn load_geonames(
    main: impl BufRead,
    options: BuildOptions,
    filter: &GeoNamesOptions,
) -> Result<ConceptStore, GeoNamesError> {
    check_filter(filter)?;
    load_rows(main, options, filter).map_err(|e| GeoNamesError::Row(e.row))
}

/// Load a GeoNames main-table file (plain text, not zipped), identifying the file in errors.
pub fn load_geonames_files(
    main: &Path,
    options: BuildOptions,
    filter: &GeoNamesOptions,
) -> Result<ConceptStore, GeoNamesFileError> {
    check_filter(filter)?;
    let file = File::open(main)
        .map(BufReader::new)
        .map_err(|e| GeoNamesFileError::Io(main.to_owned(), e.kind()))?;
    load_rows(file, options, filter).map_err(|error| match error.io {
        None | Some(io::ErrorKind::InvalidData) => {
            GeoNamesFileError::Row(main.to_owned(), error.row)
        }
        Some(kind) => GeoNamesFileError::Io(main.to_owned(), kind),
    })
}

struct RowFailure {
    row: GeoNamesRowError,
    io: Option<io::ErrorKind>,
}

fn is_digits(text: &str) -> bool {
    !text.is_empty() && text.bytes().all(|b| b.is_ascii_digit())
}

/// The population column: `None` when empty, an error when not a nonnegative integer.
fn population(text: &str) -> Result<Option<u64>, ()> {
    if text.is_empty() {
        Ok(None)
    } else if is_digits(text) {
        text.parse().map(Some).map_err(|_| ())
    } else {
        Err(())
    }
}

fn keep(fields: &[&str], population: Option<u64>, filter: &GeoNamesOptions) -> bool {
    let class = fields[FEATURE_CLASS];
    if let Some(classes) = &filter.feature_classes
        && !classes.contains(class)
        && !classes.contains(&format!("{class}.{}", fields[FEATURE_CODE]))
    {
        return false;
    }
    let country = fields[COUNTRY];
    if let Some(countries) = &filter.countries
        && (country.is_empty() || !countries.contains(country))
    {
        return false;
    }
    // Only class P rows are subject to the minimum population.
    filter.min_population == 0
        || class != "P"
        || population.is_some_and(|p| p >= filter.min_population)
}

/// Whether `text` leaves a nonempty indexed term. Trimming is the only step that can empty a
/// term unless Unicode folding is on.
fn has_term(options: &BuildOptions, text: &str) -> bool {
    !text.trim().is_empty() && (!options.normalize_unicode || !options.index_term(text).is_empty())
}

fn load_rows(
    reader: impl BufRead,
    options: BuildOptions,
    filter: &GeoNamesOptions,
) -> Result<ConceptStore, RowFailure> {
    let mut builder = ConceptStoreBuilder::new(options.clone());
    // `lines` drops a trailing "\n" or "\r\n" and fails on bytes that aren't UTF-8.
    for (index, row) in reader.lines().enumerate() {
        let error = |io| RowFailure {
            row: GeoNamesRowError { line: index + 1 },
            io,
        };
        let row = row.map_err(|e| error(Some(e.kind())))?;
        let fields: Vec<&str> = row.split('\t').collect();
        if fields.len() != COLUMNS || !is_digits(fields[ID]) {
            return Err(error(None));
        }
        let population = population(fields[POPULATION]).map_err(|()| error(None))?;
        if !keep(&fields, population, filter) {
            continue;
        }
        let id = fields[ID];
        let name = fields[NAME];
        let ascii_name = fields[ASCII_NAME];
        let mut added = false;
        // `name` first: the store keeps the first preferred flag for each (term, concept).
        if has_term(&options, name) {
            builder.add_term(name, id, true);
            added = true;
        }
        if ascii_name != name && has_term(&options, ascii_name) {
            builder.add_term(ascii_name, id, false);
            added = true;
        }
        if !added {
            continue;
        }
        let class = fields[FEATURE_CLASS];
        if !class.is_empty() {
            builder.add_category(id, class);
            builder.add_category(id, &format!("{class}.{}", fields[FEATURE_CODE]));
        }
        if !fields[COUNTRY].is_empty() {
            builder.add_category(id, fields[COUNTRY]);
        }
    }
    Ok(builder.build())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A synthetic row with the 19 GeoNames columns; unused columns hold placeholder values.
    fn row(
        id: &str,
        name: &str,
        ascii: &str,
        class: &str,
        code: &str,
        country: &str,
        pop: &str,
    ) -> String {
        [
            id,
            name,
            ascii,
            "Alt1,Alt2",
            "1.5",
            "2.5",
            class,
            code,
            country,
            "",
            "01",
            "",
            "",
            "",
            pop,
            "",
            "10",
            "Etc/UTC",
            "2026-01-01",
        ]
        .join("\t")
    }

    fn load(rows: &[String], options: BuildOptions, filter: &GeoNamesOptions) -> ConceptStore {
        load_geonames(rows.join("\n").as_bytes(), options, filter).unwrap()
    }

    /// (term, concept, preferred, categories) for every link, in store order.
    fn links(store: &ConceptStore) -> Vec<(String, String, bool, Vec<String>)> {
        (0..store.terms().len())
            .flat_map(|t| {
                store.concepts(t).map(move |(id, preferred, categories)| {
                    (
                        store.term(t).unwrap().to_owned(),
                        id.to_owned(),
                        preferred,
                        categories.to_vec(),
                    )
                })
            })
            .collect()
    }

    fn ids(store: &ConceptStore) -> BTreeSet<String> {
        links(store).into_iter().map(|(_, id, _, _)| id).collect()
    }

    fn strings(items: &[&str]) -> Vec<String> {
        items.iter().map(|s| (*s).to_owned()).collect()
    }

    fn set(items: &[&str]) -> Option<BTreeSet<String>> {
        Some(items.iter().map(|s| (*s).to_owned()).collect())
    }

    #[test]
    fn terms_preferred_flags_and_categories() {
        // Proposal §2: `name` preferred, `asciiname` not; categories P, P.PPLC and FR.
        // Task decision 3: an `asciiname` equal to `name` or empty adds nothing.
        let rows = [
            row("9000001", "Zélbrook", "Zelbrook", "P", "PPLC", "FR", "1200"),
            row("9000002", "Quorvale", "Quorvale", "A", "ADM1", "US", ""),
            row("9000003", "Mirthon", "", "H", "LK", "ZZ", "0"),
        ];
        let store = load(&rows, BuildOptions::default(), &GeoNamesOptions::default());
        assert_eq!(
            links(&store),
            [
                (
                    "Mirthon".into(),
                    "9000003".into(),
                    true,
                    strings(&["H", "H.LK", "ZZ"])
                ),
                (
                    "Quorvale".into(),
                    "9000002".into(),
                    true,
                    strings(&["A", "A.ADM1", "US"])
                ),
                (
                    "Zelbrook".into(),
                    "9000001".into(),
                    false,
                    strings(&["FR", "P", "P.PPLC"])
                ),
                (
                    "Ze\u{301}lbrook".into(),
                    "9000001".into(),
                    true,
                    strings(&["FR", "P", "P.PPLC"])
                ),
            ]
        );
    }

    #[test]
    fn name_keeps_its_preferred_flag_when_asciiname_normalizes_to_it() {
        // Proposal §2: the store keeps the first preferred flag, so `name` is added first.
        let rows = [row("9000001", "Zélbrook", "Zelbrook", "P", "PPL", "FR", "")];
        let options = BuildOptions {
            normalize_unicode: true,
            ..Default::default()
        };
        let store = load(&rows, options, &GeoNamesOptions::default());
        assert_eq!(
            links(&store),
            [(
                "Zelbrook".into(),
                "9000001".into(),
                true,
                strings(&["FR", "P", "P.PPL"])
            )]
        );
    }

    #[test]
    fn names_that_normalize_to_nothing_are_skipped() {
        // Proposal §2: folding can empty a name; the loader skips it, and a place with no
        // remaining name is left out with its categories.
        let rows = [
            row("9000001", "\u{10ffff}", "Ostravel", "P", "PPL", "FR", ""),
            row("9000002", "\u{10ffff}", "", "P", "PPL", "FR", ""),
            row("9000003", "  ", " ", "P", "PPL", "FR", ""),
        ];
        let options = BuildOptions {
            normalize_unicode: true,
            ..Default::default()
        };
        let store = load(&rows, options, &GeoNamesOptions::default());
        assert_eq!(
            links(&store),
            [(
                "Ostravel".into(),
                "9000001".into(),
                false,
                strings(&["FR", "P", "P.PPL"])
            )]
        );
        // Without folding the unassigned code point is a term of its own.
        let store = load(&rows, BuildOptions::default(), &GeoNamesOptions::default());
        assert_eq!(ids(&store), set(&["9000001", "9000002"]).unwrap());
    }

    #[test]
    fn empty_class_or_country_leaves_its_category_out() {
        // Task decision 4: no class gives only the country; no country gives no country category.
        let rows = [
            row("9000001", "Brennoch", "", "", "", "GB", ""),
            row("9000002", "Tallowmere", "", "T", "MT", "", ""),
            row("9000003", "Quillstead", "", "", "", "", ""),
        ];
        let store = load(&rows, BuildOptions::default(), &GeoNamesOptions::default());
        assert_eq!(
            links(&store),
            [
                ("Brennoch".into(), "9000001".into(), true, strings(&["GB"])),
                ("Quillstead".into(), "9000003".into(), true, vec![]),
                (
                    "Tallowmere".into(),
                    "9000002".into(),
                    true,
                    strings(&["T", "T.MT"])
                ),
            ]
        );
    }

    fn filter_rows() -> Vec<String> {
        vec![
            row("9000001", "Arvenholt", "", "P", "PPLC", "FR", "50000"),
            row("9000002", "Belquarry", "", "P", "PPL", "FR", "200"),
            row("9000003", "Corrowind", "", "P", "PPL", "US", ""),
            row("9000004", "Dunmarrow", "", "A", "ADM1", "US", ""),
            row("9000005", "Elsquith", "", "H", "LK", "", "0"),
            row("9000006", "Fenwarrow", "", "", "", "FR", ""),
        ]
    }

    #[test]
    fn feature_class_filter_accepts_classes_and_codes() {
        // Task decision 6: a row is kept if its class or its class and code is listed.
        let rows = filter_rows();
        let load_with = |classes: &[&str]| {
            let filter = GeoNamesOptions {
                feature_classes: set(classes),
                ..Default::default()
            };
            ids(&load(&rows, BuildOptions::default(), &filter))
        };
        assert_eq!(
            load_with(&["P"]),
            set(&["9000001", "9000002", "9000003"]).unwrap()
        );
        assert_eq!(
            load_with(&["P.PPLC", "A"]),
            set(&["9000001", "9000004"]).unwrap()
        );
        assert_eq!(load_with(&[]), BTreeSet::new());
    }

    #[test]
    fn country_filter_is_exact_and_drops_empty_countries() {
        // Task decision 6: countries compared exactly; an empty country is dropped.
        let rows = filter_rows();
        let filter = GeoNamesOptions {
            countries: set(&["US", "fr"]),
            ..Default::default()
        };
        let store = load(&rows, BuildOptions::default(), &filter);
        assert_eq!(ids(&store), set(&["9000003", "9000004"]).unwrap());
    }

    #[test]
    fn min_population_applies_to_class_p_only() {
        // Task decision 6 (proposal §3): P rows below the minimum or with no population are
        // dropped; other classes are kept whatever their population.
        let rows = filter_rows();
        let filter = GeoNamesOptions {
            min_population: 1000,
            ..Default::default()
        };
        let store = load(&rows, BuildOptions::default(), &filter);
        assert_eq!(
            ids(&store),
            set(&["9000001", "9000004", "9000005", "9000006"]).unwrap()
        );
        // The bound is inclusive.
        let filter = GeoNamesOptions {
            min_population: 50000,
            ..Default::default()
        };
        assert!(ids(&load(&rows, BuildOptions::default(), &filter)).contains("9000001"));
    }

    #[test]
    fn filters_combine() {
        // Task decision 6: every filter must keep a row.
        let rows = filter_rows();
        let filter = GeoNamesOptions {
            feature_classes: set(&["P", "A"]),
            countries: set(&["FR", "US"]),
            min_population: 100,
        };
        let store = load(&rows, BuildOptions::default(), &filter);
        assert_eq!(
            ids(&store),
            set(&["9000001", "9000002", "9000004"]).unwrap()
        );
    }

    #[test]
    fn feature_class_entries_are_checked_before_reading() {
        // Task decision 6: an invalid entry is an error raised before the file is read.
        for good in ["P", "A", "P.PPLC", "S.ADM1", "T.X"] {
            assert_eq!(check_feature_class(good), Ok(()), "{good}");
        }
        for bad in [
            "", "p", "PP", "P.", ".PPL", "P.ppl", "P.PP-L", "P PPL", "É", "P.PPL ",
        ] {
            assert!(check_feature_class(bad).is_err(), "{bad:?}");
        }
        let filter = GeoNamesOptions {
            feature_classes: set(&["P", "p.PPL"]),
            ..Default::default()
        };
        // The rows are malformed, so only an up-front check can give this error.
        let error = load_geonames(&b"bad row"[..], BuildOptions::default(), &filter).unwrap_err();
        assert_eq!(
            error,
            GeoNamesError::FeatureClass(InvalidFeatureClass {
                entry: "p.PPL".into()
            })
        );
        let missing = Path::new("this file does not exist.txt");
        let error = load_geonames_files(missing, BuildOptions::default(), &filter).unwrap_err();
        assert!(matches!(error, GeoNamesFileError::FeatureClass(_)));
    }

    #[test]
    fn crlf_lines_are_accepted() {
        // Task step 2: a trailing "\r" is removed before splitting.
        let text = format!(
            "{}\r\n{}\r\n",
            row("9000001", "Grisholm", "", "P", "PPL", "NO", "12"),
            row("9000002", "Hathercombe", "", "P", "PPL", "GB", "")
        );
        let store = load_geonames(
            text.as_bytes(),
            BuildOptions::default(),
            &GeoNamesOptions::default(),
        )
        .unwrap();
        assert_eq!(
            store.terms().collect::<Vec<_>>(),
            ["Grisholm", "Hathercombe"]
        );
        let (_, _, categories) = store.concepts(0).next().unwrap();
        assert_eq!(categories, ["NO", "P", "P.PPL"]);
    }

    #[test]
    fn malformed_rows_report_only_the_line() {
        // Task step 2 errors; R12.2: no row text in errors.
        let good = row("9000001", "Wyrmsdale", "", "P", "PPL", "FR", "1");
        let mut twenty = good.clone();
        twenty.push_str("\textra");
        let bad_rows: Vec<Vec<u8>> = vec![
            twenty.into_bytes(),
            good.replacen('\t', "", 1).into_bytes(),
            row("90000x1", "Wyrmsdale", "", "P", "PPL", "FR", "1").into_bytes(),
            row("", "Wyrmsdale", "", "P", "PPL", "FR", "1").into_bytes(),
            row("9000002", "Wyrmsdale", "", "P", "PPL", "FR", "-1").into_bytes(),
            row("9000002", "Wyrmsdale", "", "P", "PPL", "FR", "+1").into_bytes(),
            row("9000002", "Wyrmsdale", "", "P", "PPL", "FR", "1.5").into_bytes(),
            row(
                "9000002",
                "Wyrmsdale",
                "",
                "P",
                "PPL",
                "FR",
                "99999999999999999999",
            )
            .into_bytes(),
            b"9000002\tWyrms\xFFdale".to_vec(),
            // A blank line before a good one.
            format!("\n{good}").into_bytes(),
        ];
        for (case, bad) in bad_rows.into_iter().enumerate() {
            let mut text = format!("{good}\n").into_bytes();
            text.extend(bad);
            let error = load_geonames(
                &text[..],
                BuildOptions::default(),
                &GeoNamesOptions::default(),
            )
            .expect_err(&format!("case {case}"));
            assert_eq!(
                error.to_string(),
                "invalid or unreadable GeoNames row at line 2"
            );
        }
    }
}
