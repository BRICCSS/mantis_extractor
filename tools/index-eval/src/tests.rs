//! Correctness tests: CPMerge equals the core's `InvertedIndex`, every format round-trips, and
//! the committed sample files (built on one machine) read back the same everywhere.

use std::path::{Path, PathBuf};

use speed_metal_oxide::{CandidateRetriever, InvertedIndex, Measure};

use crate::formats::Format;
use crate::model::{self, IndexView, Model};
use crate::robust::{Expected, check_sample, results};
use crate::{synth, with_view};

const MEASURES: [Measure; 4] = [
    Measure::Jaccard,
    Measure::Dice,
    Measure::Cosine,
    Measure::Overlap,
];
const THRESHOLDS: [f64; 7] = [0.0, 0.1, 0.3, 0.5, 0.7, 0.9, 1.0];

fn temp_dir(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("index-eval-{}-{name}", std::process::id()));
    std::fs::create_dir_all(&dir).expect("temp dir");
    dir
}

fn query_mix(model: &Model) -> Vec<String> {
    let q = synth::queries(11, &model.terms, 25);
    let mut all: Vec<String> = q.all().map(str::to_owned).collect();
    // Edge cases from reference §2: empty and short strings, repeated trigrams, non-ASCII.
    all.extend(["", "a", "ab", "aaaaaa", "猫é", "zzzz zzzz", "absent"].map(str::to_owned));
    all
}

#[test]
fn cpmerge_equals_core_inverted_index() {
    let store = synth::vocabulary(5, 3000);
    let model = Model::from_store(&store, "test");
    let oracle = InvertedIndex::new(&store).unwrap();
    for q in query_mix(&model) {
        for measure in MEASURES {
            for threshold in THRESHOLDS {
                let mut expected: Vec<&str> = oracle
                    .retrieve(&q, measure, threshold)
                    .expect("retrieve")
                    .into_iter()
                    .map(|id| store.term(id as usize).expect("term"))
                    .collect();
                expected.sort_unstable();
                let got = model::retrieve(&model, &q, measure, threshold).expect("retrieve");
                let mut got: Vec<&str> = got
                    .iter()
                    .map(|&id| model.terms[id as usize].as_str())
                    .collect();
                got.sort_unstable();
                assert_eq!(got, expected, "{measure:?} {threshold}");
            }
        }
    }
}

#[test]
fn every_format_round_trips_in_both_modes() {
    let model = crate::robust::small_model(9, 2500);
    let queries = query_mix(&model);
    let expected = results(&model, &queries).expect("in memory");
    let dir = temp_dir("roundtrip");
    for format in Format::ALL {
        let path = dir.join(format.extension());
        format.write(&model, &path).expect("write");
        for validate in [true, false] {
            let opened = format.open(&path, validate).expect("open");
            let got = with_view!(&opened, v => {
                assert_eq!(v.num_terms(), model.terms.len());
                assert_eq!(v.meta().expect("meta"), model.meta);
                results(v, &queries)
            })
            .expect("results");
            assert_eq!(got.results, expected.results, "{}", format.name());
            assert_eq!(
                got.first_concepts,
                expected.first_concepts,
                "{}",
                format.name()
            );
        }
    }
    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn validating_open_rejects_damage() {
    let model = crate::robust::small_model(9, 500);
    let dir = temp_dir("damage");
    for format in [Format::Custom, Format::Fst, Format::Rkyv, Format::Postcard] {
        let path = dir.join(format.extension());
        format.write(&model, &path).expect("write");
        let mut bytes = std::fs::read(&path).expect("read");
        let mid = bytes.len() / 2;
        bytes[mid] ^= 0x5A;
        std::fs::write(&path, &bytes).expect("write");
        assert!(format.open(&path, true).is_err(), "{}", format.name());
    }
    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn committed_samples_read_back() {
    let dir = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures");
    let expected: Expected =
        serde_json::from_slice(&std::fs::read(dir.join("expected.json")).expect("expected.json"))
            .expect("json");
    for format in Format::ALL {
        if cfg!(feature = "rkyv64") && format == Format::Rkyv {
            // The committed rkyv sample uses rkyv's default 32-bit relative pointers. A reader
            // built with 64-bit pointers must reject it, not misread it.
            let path = dir.join("sample.rkyv.idx");
            assert!(format.open(&path, true).is_err());
            continue;
        }
        let path = dir.join(format!("sample.{}", format.extension()));
        check_sample(format, &path, &expected).expect("sample");
    }
}
