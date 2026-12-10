//! GeoNames loader: file errors, determinism, round trips through an index file, real data.

use std::collections::BTreeSet;
use std::fs;
use std::path::PathBuf;

use speed_metal_oxide::{
    BuildOptions, ConceptStore, GeoNamesFileError, GeoNamesOptions, MatchOptions, Matcher, Measure,
    build_index, load_geonames, load_geonames_files,
};
use tempfile::tempdir;

const FIXTURE: &str = include_str!("fixtures/synthetic/geonames.txt");

fn fixture_path() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/synthetic/geonames.txt")
}

fn load(text: &str, build: BuildOptions, filter: &GeoNamesOptions) -> ConceptStore {
    load_geonames(text.as_bytes(), build, filter).unwrap()
}

fn set(items: &[&str]) -> Option<BTreeSet<String>> {
    Some(items.iter().map(|s| (*s).to_owned()).collect())
}

/// Every concept ID linked to a term.
fn concept_ids(store: &ConceptStore) -> BTreeSet<String> {
    (0..store.terms().len())
        .flat_map(|t| store.concepts(t).map(|(id, _, _)| id.to_owned()))
        .collect()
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
        accepted_categories: Some(["P.PPLC", "A", "US"].map(str::to_owned).into()),
        ..Default::default()
    });
    grid
}

#[test]
fn index_file_matches_in_memory_vocabulary() {
    // D4: an opened index gives the same groups as the in-memory path. Task step 3: Python and
    // the CLI pass an empty language, which the header must carry.
    let dir = tempdir().unwrap();
    let builds = [
        BuildOptions {
            language: String::new(),
            ..Default::default()
        },
        BuildOptions {
            language: String::new(),
            lowercase: true,
            normalize_unicode: true,
        },
    ];
    let filters = [
        GeoNamesOptions::default(),
        GeoNamesOptions {
            feature_classes: set(&["P", "A.ADM1"]),
            countries: set(&["US", "FR", "GB"]),
            min_population: 1000,
        },
    ];
    let (mut cases, mut groups) = (0, 0);
    for (i, build) in builds.iter().enumerate() {
        for (j, filter) in filters.iter().enumerate() {
            let pointer = dir.path().join(format!("geo{i}{j}.smo"));
            let info = build_index(
                &load(FIXTURE, build.clone(), filter),
                &pointer,
                Some("geonames"),
            )
            .unwrap();
            assert_eq!(&info.build_options, build);
            assert_eq!(info.source_name.as_deref(), Some("geonames"));
            let memory = Matcher::new(load(FIXTURE, build.clone(), filter)).unwrap();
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
    }
    println!("round trip: {cases} (text, options) cases, {groups} groups compared");
    assert!(groups > 200, "{groups}");
}

#[test]
fn matches_carry_geonames_ids_and_categories() {
    // Proposal §2: concept ID = geonameid; categories P, P.PPLC and the country.
    let matcher = Matcher::new(load(
        FIXTURE,
        BuildOptions::default(),
        &GeoNamesOptions::default(),
    ))
    .unwrap();
    let groups = matcher
        .match_text("A road to Zélbrook.", &MatchOptions::default())
        .unwrap();
    let entries: Vec<_> = groups[0]
        .iter()
        .map(|e| (e.concept_id.as_str(), e.preferred, e.categories.clone()))
        .collect();
    let strings = |items: &[&str]| items.iter().map(|s| (*s).to_owned()).collect::<Vec<_>>();
    assert_eq!(
        entries,
        [
            ("9000001", true, strings(&["FR", "P", "P.PPLC"])),
            ("9000002", true, strings(&["CA", "P", "P.PPL"])),
        ]
    );
}

#[test]
fn builds_are_deterministic_in_any_row_order() {
    // R8.6: the same rows, built twice or in another order, give byte-identical files.
    let dir = tempdir().unwrap();
    let rows: Vec<&str> = FIXTURE.lines().collect();
    let mut reversed = rows.clone();
    reversed.reverse();
    let mut rotated = rows.clone();
    rotated.rotate_left(5);
    let mut files = Vec::new();
    for (i, order) in [&rows, &rows, &reversed, &rotated].iter().enumerate() {
        let store = load(
            &order.join("\n"),
            BuildOptions::default(),
            &GeoNamesOptions::default(),
        );
        let info = build_index(&store, &dir.path().join(format!("{i}.smo")), None).unwrap();
        files.push(fs::read(&info.data_file).unwrap());
    }
    assert!(files.iter().all(|file| file == &files[0]));
}

#[test]
fn file_errors_name_the_file_and_line_only() {
    // Task step 2 and R12.2: errors give the file and one-based line, never row text.
    let dir = tempdir().unwrap();
    let path = dir.path().join("places.txt");
    let mut text: String = FIXTURE
        .lines()
        .take(2)
        .map(|row| format!("{row}\n"))
        .collect();
    text.push_str("9000099\tprivateplace\tsecrettown\tP\n");
    fs::write(&path, text).unwrap();
    let error = load_geonames_files(&path, BuildOptions::default(), &GeoNamesOptions::default())
        .unwrap_err();
    assert!(matches!(error, GeoNamesFileError::Row(_, ref row) if row.line == 3));
    let message = error.to_string();
    assert!(
        message.contains("places.txt") && message.ends_with("at line 3"),
        "{message}"
    );
    for word in ["private", "secret", "9000099", "Zélbrook"] {
        assert!(!message.contains(word), "{message}");
    }

    let missing = dir.path().join("missing.txt");
    let error = load_geonames_files(
        &missing,
        BuildOptions::default(),
        &GeoNamesOptions::default(),
    )
    .unwrap_err();
    assert!(
        matches!(error, GeoNamesFileError::Io(ref p, std::io::ErrorKind::NotFound) if p == &missing),
        "{error}"
    );
}

#[test]
fn file_and_reader_loads_agree() {
    let from_file = load_geonames_files(
        &fixture_path(),
        BuildOptions::default(),
        &GeoNamesOptions::default(),
    )
    .unwrap();
    let from_text = load(
        FIXTURE,
        BuildOptions::default(),
        &GeoNamesOptions::default(),
    );
    assert_eq!(
        from_file.terms().collect::<Vec<_>>(),
        from_text.terms().collect::<Vec<_>>()
    );
    assert_eq!(concept_ids(&from_file).len(), 14);
}

#[test]
#[ignore = "needs SMO_GEONAMES_DIR with cities15000.txt from tools/geonames"]
fn real_cities15000_loads() {
    // Task, Tests "Real data": every row with a usable name becomes a concept.
    let dir = std::env::var_os("SMO_GEONAMES_DIR").expect("set SMO_GEONAMES_DIR");
    let path = PathBuf::from(dir).join("cities15000.txt");
    let store =
        load_geonames_files(&path, BuildOptions::default(), &GeoNamesOptions::default()).unwrap();
    let usable = fs::read_to_string(&path)
        .unwrap()
        .lines()
        .filter(|row| {
            let fields: Vec<&str> = row.split('\t').collect();
            !fields[1].trim().is_empty() || !fields[2].trim().is_empty()
        })
        .count();
    let concepts = concept_ids(&store).len();
    println!("cities15000: {usable} usable rows, {concepts} concepts");
    assert_eq!(concepts, usable);
}
