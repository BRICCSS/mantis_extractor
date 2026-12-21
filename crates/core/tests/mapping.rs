//! Mappings on files: the GeoNames fixture through the worked example's mapping, file and line
//! errors, determinism, and round trips through an index file. Expected results come from
//! R9.5–R9.8, D14 and the M9a proposal (§8, the GeoNames example).

use std::fs;
use std::path::{Path, PathBuf};

use mantis_extractor::{
    ConceptStore, LoadError, Mapping, MatchOptions, Matcher, Measure, build_index, load_mapping,
};
use tempfile::{TempDir, tempdir};

const FIXTURE: &str = include_str!("fixtures/synthetic/geonames.txt");

/// The mapping of the GeoNames worked example (proposal §8).
const GEONAMES_TOML: &str = r#"
[[file]]
path = "cities500.txt"
delimiter = "\t"
header = false
quoting = false
columns = 19
id = 0
terms = [
  { column = 1, preferred = true },
  { column = 2 },
]
categories = [
  6,
  { column = 7, prefix = "code:" },
  8,
]
keep_if = [
  { column = 6, in = ["P", "A"] },
]
"#;

/// A folder holding the mapping as `geonames.toml` and `rows` as `cities500.txt`.
fn folder(rows: &str) -> (TempDir, PathBuf) {
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("cities500.txt"), rows).unwrap();
    let mapping = dir.path().join("geonames.toml");
    fs::write(&mapping, GEONAMES_TOML).unwrap();
    (dir, mapping)
}

fn load(mapping: &Path, lowercase: bool, normalize_unicode: bool) -> ConceptStore {
    let mapping = Mapping::from_file(mapping).unwrap();
    load_mapping(&mapping, lowercase, normalize_unicode).unwrap()
}

fn strings(items: &[&str]) -> Vec<String> {
    items.iter().map(|s| (*s).to_owned()).collect()
}

#[test]
fn the_example_mapping_reads_the_fixture() {
    // Proposal §8: ID = geonameid, name preferred, asciiname not; categories are the class,
    // the prefixed feature code and the country; only classes P and A are kept.
    let (_dir, mapping) = folder(FIXTURE);
    let matcher = Matcher::new(load(&mapping, false, false)).unwrap();
    let groups = matcher
        .match_text("A road to Zélbrook.", &MatchOptions::default())
        .unwrap();
    let entries: Vec<_> = groups[0]
        .iter()
        .map(|e| (e.concept_id.as_str(), e.preferred, e.categories.clone()))
        .collect();
    assert_eq!(
        entries,
        [
            ("9000001", true, strings(&["FR", "P", "code:PPLC"])),
            ("9000002", true, strings(&["CA", "P", "code:PPL"])),
        ]
    );
    // Rows of other classes (H, S, T, U and an empty class) are left out.
    let store = load(&mapping, false, false);
    let mut ids: Vec<&str> = (0..store.terms().len())
        .flat_map(|t| store.concepts(t).map(|(id, _, _)| id))
        .collect();
    ids.sort_unstable();
    ids.dedup();
    assert_eq!(
        ids,
        [
            "9000001", "9000002", "9000003", "9000004", "9000005", "9000007", "9000011", "9000013",
            "9000014"
        ]
    );
}

#[test]
fn file_errors_name_the_file_and_line_only() {
    // Task, Tests "Errors" and R12.2: the file and one-based line, never row text.
    let mut rows: String = FIXTURE.lines().take(2).map(|r| format!("{r}\n")).collect();
    rows.push_str("9000099\tprivateplace\tsecrettown\tP\n");
    let (dir, mapping) = folder(&rows);
    let error = load_mapping(&Mapping::from_file(&mapping).unwrap(), false, false).unwrap_err();
    assert_eq!(error, LoadError::Row(dir.path().join("cities500.txt"), 3));
    let message = error.to_string();
    assert!(
        message.contains("cities500.txt") && message.ends_with("at line 3"),
        "{message}"
    );
    // The planted cells, not single words: macOS temp paths start with /private.
    for word in ["privateplace", "secrettown", "9000099", "Zélbrook"] {
        assert!(!message.contains(word), "{message}");
    }
}

#[test]
fn a_missing_data_file_is_an_io_error() {
    // Task step 4: every file is opened before any is read.
    let (dir, mapping) = folder(FIXTURE);
    let data = dir.path().join("cities500.txt");
    fs::remove_file(&data).unwrap();
    let error = load_mapping(&Mapping::from_file(&mapping).unwrap(), false, false).unwrap_err();
    assert_eq!(error, LoadError::Io(data, std::io::ErrorKind::NotFound));
}

#[test]
fn from_file_resolves_paths_against_the_mapping_folder() {
    // D14 answer 4: paths in a mapping resolve against its folder.
    let (dir, mapping) = folder(FIXTURE);
    let parsed = Mapping::from_file(&mapping).unwrap();
    assert_eq!(
        parsed.paths().collect::<Vec<_>>(),
        [dir.path().join("cities500.txt")]
    );
    assert_eq!(parsed.language(), "");
    let missing = dir.path().join("none.toml");
    assert!(Mapping::from_file(&missing).is_err());
}

#[test]
fn builds_are_deterministic_in_any_row_order() {
    // R8.6: the same rows, built twice or in another order, give byte-identical files.
    let rows: Vec<&str> = FIXTURE.lines().collect();
    let mut reversed = rows.clone();
    reversed.reverse();
    let mut rotated = rows.clone();
    rotated.rotate_left(5);
    let out = tempdir().unwrap();
    let mut files = Vec::new();
    for (i, order) in [&rows, &rows, &reversed, &rotated].iter().enumerate() {
        let (_dir, mapping) = folder(&order.join("\n"));
        let store = load(&mapping, false, false);
        let info = build_index(&store, &out.path().join(format!("{i}.mantis")), None).unwrap();
        files.push(fs::read(&info.data_file).unwrap());
    }
    assert!(files.iter().all(|file| file == &files[0]));
}

fn texts() -> Vec<String> {
    let mut texts: Vec<String> = FIXTURE
        .lines()
        .flat_map(|row| row.split('\t').skip(1).take(2).map(str::to_owned))
        .collect();
    texts.extend(
        [
            "The ferry left Port Cinderwick for Zélbrook at dawn.",
            "We drove from Amber Havn to Quorvale Springs, then to Zelbrok.",
            "ZÉLBROOK and DUNMARROW in capitals; Østvarde, Ostvarde and Dûnmarrow.",
            "Mirthon Lake lies in Kessrin, near Saint Orvel and Tallow Reef.",
            "nothing to find here",
        ]
        .map(str::to_owned),
    );
    texts
}

fn option_grid() -> Vec<MatchOptions> {
    let mut grid = Vec::new();
    for threshold in [0.7, 0.8, 1.0] {
        for best_match in [true, false] {
            grid.push(MatchOptions {
                measure: Measure::Jaccard,
                threshold,
                best_match,
                ..Default::default()
            });
        }
    }
    grid.push(MatchOptions {
        accepted_categories: Some(["code:PPLC", "A", "US"].map(str::to_owned).into()),
        ..Default::default()
    });
    grid
}

#[test]
fn index_file_matches_in_memory_vocabulary() {
    // D4: an opened index gives the same groups as the in-memory path.
    let (_dir, mapping) = folder(FIXTURE);
    let out = tempdir().unwrap();
    let (mut cases, mut groups) = (0, 0);
    for (i, (lowercase, normalize)) in [(false, false), (true, false), (true, true)]
        .into_iter()
        .enumerate()
    {
        let pointer = out.path().join(format!("geo{i}.mantis"));
        let info = build_index(
            &load(&mapping, lowercase, normalize),
            &pointer,
            Some("geonames"),
        )
        .unwrap();
        assert_eq!(info.build_options.lowercase, lowercase);
        assert_eq!(info.build_options.normalize_unicode, normalize);
        assert_eq!(info.source_name.as_deref(), Some("geonames"));
        let memory = Matcher::new(load(&mapping, lowercase, normalize)).unwrap();
        let opened = Matcher::open(&pointer, false).unwrap();
        for options in option_grid() {
            for text in texts() {
                let expected = memory.match_text(&text, &options).unwrap();
                assert_eq!(opened.match_text(&text, &options).unwrap(), expected);
                cases += 1;
                groups += expected.len();
            }
        }
    }
    println!("round trip: {cases} (text, options) cases, {groups} groups compared");
    assert!(groups > 100, "{groups}");
}
