//! The GeoNames worked example in `docs/examples/geonames` (M9a step 16, R9.8): its mapping
//! and config run unchanged on the synthetic fixture, copied in as `cities500.txt`.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;
use tempfile::tempdir;

/// The sentence `example.py` matches. `tests/python/test_example.py` expects the same matches.
const SENTENCE: &str = "The ferry left Port Cinderwick for Zélbrook at dawn.";

/// (qualified_id, text, categories) for every match of SENTENCE, in output order.
const EXPECTED: [(&str, &str, &[&str]); 3] = [
    (
        "geonames:9000005",
        "Port Cinderwick",
        &["GB", "P", "code:PPL"],
    ),
    ("geonames:9000001", "Zélbrook", &["FR", "P", "code:PPLC"]),
    ("geonames:9000002", "Zélbrook", &["CA", "P", "code:PPL"]),
];

fn example() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../docs/examples/geonames")
}

fn cli() -> Command {
    Command::new(env!("CARGO_BIN_EXE_speed-metal-oxide"))
}

fn stdout(output: Output) -> String {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    String::from_utf8(output.stdout).unwrap()
}

fn rows(jsonl: &str) -> Vec<Value> {
    jsonl
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect()
}

/// A folder with the example's mapping and config, the fixture as `cities500.txt`, and one
/// document holding SENTENCE.
fn folder() -> (tempfile::TempDir, PathBuf) {
    let dir = tempdir().unwrap();
    for name in ["geonames.toml", "extractor.toml"] {
        fs::copy(example().join(name), dir.path().join(name)).unwrap();
    }
    fs::copy(
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/synthetic/geonames.txt"),
        dir.path().join("cities500.txt"),
    )
    .unwrap();
    let texts = dir.path().join("texts");
    fs::create_dir(&texts).unwrap();
    fs::write(texts.join("ferry.txt"), SENTENCE).unwrap();
    (dir, texts)
}

#[test]
fn the_readme_commands_agree() {
    // R9.8 and task step 16: `build --mapping` then `match --index` and `match --config
    // extractor.toml`, as the example's README runs them, give the same matches.
    let (dir, texts) = folder();
    let root = dir.path();
    let info: Value = serde_json::from_str(&stdout(
        cli()
            .current_dir(root)
            .args([
                "build",
                "--mapping",
                "geonames.toml",
                "--output",
                "geonames.smo",
            ])
            .args(["--source-name", "geonames"])
            .output()
            .unwrap(),
    ))
    .unwrap();
    assert_eq!(info["source_name"], "geonames");
    let from_index = rows(&stdout(
        cli()
            .current_dir(root)
            .args(["match", "--index", "geonames.smo", "--input"])
            .arg(&texts)
            .args(["--threshold", "0.8"])
            .output()
            .unwrap(),
    ));
    let from_config = rows(&stdout(
        cli()
            .current_dir(root)
            .args(["match", "--config", "extractor.toml", "--input"])
            .arg(&texts)
            .output()
            .unwrap(),
    ));
    let found: Vec<(String, String, Vec<String>)> = from_config
        .iter()
        .map(|row| {
            let categories = row["categories"].as_array().unwrap();
            (
                row["qualified_id"].as_str().unwrap().to_owned(),
                row["text"].as_str().unwrap().to_owned(),
                categories
                    .iter()
                    .map(|c| c.as_str().unwrap().to_owned())
                    .collect(),
            )
        })
        .collect();
    let expected: Vec<(String, String, Vec<String>)> = EXPECTED
        .iter()
        .map(|(id, text, categories)| {
            (
                (*id).to_owned(),
                (*text).to_owned(),
                categories.iter().map(|c| (*c).to_owned()).collect(),
            )
        })
        .collect();
    assert_eq!(found, expected);
    let without_source: Vec<Value> = from_config
        .into_iter()
        .map(|row| {
            let mut row = row.as_object().unwrap().clone();
            row.remove("source");
            row.remove("qualified_id");
            Value::Object(row)
        })
        .collect();
    assert_eq!(without_source, from_index);
}
