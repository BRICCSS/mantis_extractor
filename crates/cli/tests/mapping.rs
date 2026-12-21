//! End-to-end tests for `build --mapping`, `match --mapping` and config `type = "mapping"`
//! (M9a steps 11–13).

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;
use tempfile::tempdir;

fn fixture() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/synthetic/geonames.txt")
}

fn cli() -> Command {
    Command::new(env!("CARGO_BIN_EXE_mantis-extractor"))
}

fn stdout(output: Output) -> String {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    String::from_utf8(output.stdout).unwrap()
}

fn stderr(output: Output) -> String {
    assert!(!output.status.success());
    String::from_utf8(output.stderr).unwrap()
}

fn rows(jsonl: &str) -> Vec<Value> {
    jsonl
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect()
}

/// Recognizable words that must never appear in an error (R12.2).
const SECRET: &str = "quixotrel";

/// The mapping of the GeoNames worked example (M9a proposal §8).
const MAPPING: &str = r#"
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

/// A folder holding the mapping, the fixture as `cities500.txt` and the documents.
struct Setup {
    _dir: tempfile::TempDir,
    root: PathBuf,
    mapping: PathBuf,
    data: PathBuf,
    input: PathBuf,
}

fn setup() -> Setup {
    let dir = tempdir().unwrap();
    let root = dir.path().to_owned();
    let data = root.join("cities500.txt");
    fs::copy(fixture(), &data).unwrap();
    let mapping = root.join("geonames.toml");
    fs::write(&mapping, MAPPING).unwrap();
    let input = root.join("docs");
    fs::create_dir(&input).unwrap();
    for (name, text) in [
        (
            "a.txt",
            "The ferry left Port Cinderwick for Zélbrook at dawn, quixotrel.",
        ),
        (
            "b.txt",
            "We drove from Amber Havn to Quorvale Springs, then to Zelbrok.",
        ),
        (
            "c.txt",
            "ZÉLBROOK and Dunmarrow; Østvarde, Ostvarde and Dûnmarrow.",
        ),
        (
            "d.txt",
            "Mirthon Lake lies in Kessrin, near Saint Orvel, Brennoch and Tallow Reef.",
        ),
    ] {
        fs::write(input.join(name), text).unwrap();
    }
    Setup {
        _dir: dir,
        root,
        mapping,
        data,
        input,
    }
}

fn build(mapping: &Path, output: &Path, extra: &[&str]) -> Output {
    cli()
        .arg("build")
        .arg("--mapping")
        .arg(mapping)
        .arg("--output")
        .arg(output)
        .args(extra)
        .output()
        .unwrap()
}

fn match_with(setup: &Setup, vocabulary: &[&str], extra: &[&str]) -> Output {
    cli()
        .arg("match")
        .args(vocabulary)
        .arg("--input")
        .arg(&setup.input)
        .args(extra)
        .output()
        .unwrap()
}

fn run_config(setup: &Setup, config: &str) -> Output {
    let file = setup.root.join("extractor.toml");
    fs::write(&file, config).unwrap();
    cli()
        .arg("match")
        .arg("--config")
        .arg(&file)
        .arg("--input")
        .arg(&setup.input)
        .output()
        .unwrap()
}

#[test]
fn build_then_match_index_equals_match_mapping_and_config() {
    // Task, Tests "CLI and config": `build --mapping` then `match --index` equals
    // `match --mapping` and config `type = "mapping"`, apart from the config's source keys.
    let setup = setup();
    let mapping = setup.mapping.to_str().unwrap();
    let cases: &[(&[&str], &[&str], &str)] = &[
        (&[], &[], ""),
        (
            &[],
            &["--threshold", "0.8", "--no-best-match"],
            "threshold = 0.8\n",
        ),
        (
            &["--lowercase", "--normalize-unicode"],
            &["--threshold", "0.8"],
            "lowercase = true\nnormalize_unicode = true\nthreshold = 0.8\n",
        ),
        (
            &[],
            &["--accepted-categories", "code:PPLC,US"],
            "accepted_categories = [\"code:PPLC\", \"US\"]\n",
        ),
    ];
    for (i, (build_flags, match_flags, keys)) in cases.iter().enumerate() {
        let pointer = setup.root.join(format!("geo{i}.mantis"));
        let mut flags = build_flags.to_vec();
        flags.extend(["--source-name", "places"]);
        let info: Value =
            serde_json::from_str(&stdout(build(&setup.mapping, &pointer, &flags))).unwrap();
        assert_eq!(info["source_name"], "places");
        assert_eq!(info["language"], "");
        let from_index = rows(&stdout(match_with(
            &setup,
            &["--index", pointer.to_str().unwrap()],
            match_flags,
        )));
        let mut direct = build_flags.to_vec();
        direct.extend(*match_flags);
        let from_mapping = rows(&stdout(match_with(
            &setup,
            &["--mapping", mapping],
            &direct,
        )));
        let mut config = String::from(
            "[[source]]\nname = \"places\"\ntype = \"mapping\"\nmapping = \"geonames.toml\"\n",
        );
        config.push_str(keys);
        let file = setup.root.join(format!("extractor{i}.toml"));
        fs::write(&file, &config).unwrap();
        let best: Vec<&str> = match_flags
            .iter()
            .copied()
            .filter(|flag| *flag == "--no-best-match")
            .collect();
        let from_config: Vec<Value> = rows(&stdout(match_with(
            &setup,
            &["--config", file.to_str().unwrap()],
            &best,
        )))
        .into_iter()
        .map(|row| {
            let mut row = row.as_object().unwrap().clone();
            assert_eq!(row.remove("source").unwrap(), "places");
            let qualified = row.remove("qualified_id").unwrap();
            assert_eq!(
                qualified,
                format!("places:{}", row["concept_id"].as_str().unwrap())
            );
            Value::Object(row)
        })
        .collect();
        assert!(!from_index.is_empty(), "case {i}");
        assert_eq!(from_mapping, from_index, "case {i}");
        assert_eq!(from_config, from_index, "case {i}");
    }
}

#[test]
fn matches_report_ids_and_categories_from_the_mapping() {
    // Proposal §8: ID = geonameid; categories class, prefixed feature code and country;
    // classes other than P and A are left out.
    let setup = setup();
    let found = rows(&stdout(match_with(
        &setup,
        &["--mapping", setup.mapping.to_str().unwrap()],
        &["--threshold", "1.0"],
    )));
    let port = found
        .iter()
        .find(|row| row["text"] == "Port Cinderwick")
        .unwrap();
    assert_eq!(port["concept_id"], "9000005");
    assert_eq!(port["preferred"], true);
    assert_eq!(
        port["categories"],
        serde_json::json!(["GB", "P", "code:PPL"])
    );
    for left_out in ["Brennoch", "Mirthon Lake", "Saint Orvel", "Tallow Reef"] {
        assert!(
            found.iter().all(|row| row["text"] != left_out),
            "{left_out}"
        );
    }
}

#[test]
fn input_flags_conflict() {
    // Task steps 11–12: exactly one vocabulary input; --language conflicts with --mapping.
    let setup = setup();
    let pointer = setup.root.join("geo.mantis");
    for extra in [
        &["--mrconso", "MRCONSO.RRF"][..],
        &["--mrsty", "MRSTY.RRF"],
        &["--mrconso", "MRCONSO.RRF", "--mrsty", "MRSTY.RRF"],
        &["--language", "ENG"],
    ] {
        let message = stderr(build(&setup.mapping, &pointer, extra));
        assert!(
            message.contains("cannot be used with"),
            "{extra:?}: {message}"
        );
        let message = stderr(match_with(
            &setup,
            &["--mapping", setup.mapping.to_str().unwrap()],
            extra,
        ));
        assert!(
            message.contains("cannot be used with"),
            "{extra:?}: {message}"
        );
    }
    for other in [&["--index", "x.mantis"][..], &["--config", "x.toml"]] {
        let message = stderr(match_with(
            &setup,
            &["--mapping", setup.mapping.to_str().unwrap()],
            other,
        ));
        assert!(
            message.contains("cannot be used with"),
            "{other:?}: {message}"
        );
    }
    // With no input at all, build asks for one.
    let message = stderr(
        cli()
            .args(["build", "--output"])
            .arg(&pointer)
            .output()
            .unwrap(),
    );
    assert!(message.contains("--mrconso"), "{message}");
    // The source name is checked before the mapping is read.
    let message = stderr(build(
        &setup.root.join("missing.toml"),
        &pointer,
        &["--source-name", "bad name"],
    ));
    assert!(message.contains("--source-name"), "{message}");
    assert!(!message.contains("missing.toml"), "{message}");
    assert!(!pointer.exists());
}

#[test]
fn build_errors_name_the_file_and_line_only() {
    // Task, Tests "Errors" and R12.2: a bad row is reported by file and line, never by its
    // text; a bad mapping by its file and key.
    let setup = setup();
    let mut text = fs::read_to_string(fixture()).unwrap();
    text.push_str(&format!("9000099\t{SECRET}\n"));
    fs::write(&setup.data, text).unwrap();
    let pointer = setup.root.join("geo.mantis");
    let message = stderr(build(&setup.mapping, &pointer, &[]));
    assert!(
        message.contains("cities500.txt") && message.contains("line 15"),
        "{message}"
    );
    assert!(!message.contains(SECRET), "{message}");

    fs::write(
        &setup.mapping,
        MAPPING.replace("columns = 19", "colums = 19"),
    )
    .unwrap();
    let message = stderr(build(&setup.mapping, &pointer, &[]));
    assert!(
        message.contains("geonames.toml") && message.contains("colums"),
        "{message}"
    );
    let message = stderr(build(&setup.root.join("missing.toml"), &pointer, &[]));
    assert!(message.contains("missing.toml"), "{message}");
    assert!(!pointer.exists());
}

#[test]
fn output_cannot_replace_the_mapping_or_its_data() {
    // Task step 12: the mapping and every data file in it are inputs.
    let setup = setup();
    let config = setup.root.join("extractor.toml");
    fs::write(
        &config,
        "[[source]]\nname = \"places\"\ntype = \"mapping\"\nmapping = \"geonames.toml\"\n",
    )
    .unwrap();
    for target in [&setup.mapping, &setup.data] {
        let before = fs::read(target).unwrap();
        for vocabulary in [
            ["--mapping", setup.mapping.to_str().unwrap()],
            ["--config", config.to_str().unwrap()],
        ] {
            let message = stderr(match_with(
                &setup,
                &vocabulary,
                &["--output", target.to_str().unwrap()],
            ));
            assert!(
                message.contains("output is also an input file"),
                "{message}"
            );
        }
        assert_eq!(fs::read(target).unwrap(), before);
    }
}

#[test]
fn bad_mapping_config_keys_name_the_file_and_key() {
    // Task step 13: keys of one type are errors with another; `name` and `mapping` are
    // required; mapping and data errors name their file.
    let setup = setup();
    let mapping = "[[source]]\nname = \"p\"\ntype = \"mapping\"\nmapping = \"geonames.toml\"\n";
    let rrf = "[[source]]\nname = \"a\"\ntype = \"rrf\"\nmrconso = \"x.RRF\"\nmrsty = \"y.RRF\"\n";
    let index = "[[source]]\ntype = \"index\"\npath = \"x.mantis\"\n";
    let mut cases: Vec<(String, Vec<&str>)> = Vec::new();
    for key in [
        "mrconso = \"x.RRF\"",
        "mrsty = \"y.RRF\"",
        "language = \"ENG\"",
        "path = \"x.txt\"",
        "validate = true",
    ] {
        let name = key.split(' ').next().unwrap();
        cases.push((
            format!("{mapping}{key}\n"),
            vec!["source 1", name, "not allowed for type = \"mapping\""],
        ));
    }
    for (base, kind) in [(rrf, "rrf"), (index, "index")] {
        cases.push((
            format!("{base}mapping = \"geonames.toml\"\n"),
            vec![
                "source 1",
                "`mapping`",
                if kind == "rrf" {
                    "not allowed for type = \"rrf\""
                } else {
                    "not allowed for type = \"index\""
                },
            ],
        ));
    }
    cases.push((
        "[[source]]\ntype = \"mapping\"\nmapping = \"geonames.toml\"\n".into(),
        vec!["source 1", "`name` is required for type = \"mapping\""],
    ));
    cases.push((
        "[[source]]\nname = \"p\"\ntype = \"mapping\"\n".into(),
        vec!["source 1", "`mapping` is required for type = \"mapping\""],
    ));
    cases.push((
        "[[source]]\nname = \"p\"\ntype = \"mapping\"\nmapping = \"missing.toml\"\n".into(),
        vec!["source 1", "missing.toml"],
    ));
    cases.push((
        format!("{mapping}{mapping}"),
        vec!["source 2", "name p", "already used"],
    ));
    for (config, expected) in &cases {
        let message = stderr(run_config(&setup, config));
        assert!(message.contains("extractor.toml"), "{config:?}: {message}");
        for part in expected {
            assert!(message.contains(part), "{config:?}: {message}");
        }
    }
    // A bad row: the config, the source, the data file and line, no row text.
    let mut text = fs::read_to_string(fixture()).unwrap();
    text.push_str(&format!("9000099\t{SECRET}\n"));
    fs::write(&setup.data, text).unwrap();
    let message = stderr(run_config(&setup, mapping));
    for part in ["extractor.toml", "source 1", "cities500.txt", "line 15"] {
        assert!(message.contains(part), "{message}");
    }
    assert!(!message.contains(SECRET), "{message}");
}
