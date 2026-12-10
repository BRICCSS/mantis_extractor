//! End-to-end tests for `build --geonames` and config `type = "geonames"` (M9 steps 5 and 6).

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;
use tempfile::tempdir;

fn fixture() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/synthetic/geonames.txt")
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

/// A folder holding a copy of the fixture (for relative config paths) and the documents.
struct Setup {
    _dir: tempfile::TempDir,
    root: PathBuf,
    input: PathBuf,
}

fn setup() -> Setup {
    let dir = tempdir().unwrap();
    let root = dir.path().to_owned();
    fs::copy(fixture(), root.join("places.txt")).unwrap();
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
        input,
    }
}

fn build(output: &Path, extra: &[&str]) -> Output {
    cli()
        .arg("build")
        .arg("--geonames")
        .arg(fixture())
        .arg("--output")
        .arg(output)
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
fn build_then_match_index_equals_config_geonames() {
    // Task, Tests "CLI": `build --geonames` then `match --index` equals config
    // `type = "geonames"` with the same settings, apart from the config's source keys.
    let setup = setup();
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
            &[
                "--feature-classes",
                "P,A.ADM1",
                "--countries",
                "US,FR,GB",
                "--min-population",
                "1000",
            ],
            &["--accepted-categories", "P.PPLC,US"],
            "feature_classes = [\"P\", \"A.ADM1\"]\ncountries = [\"US\", \"FR\", \"GB\"]\n\
             min_population = 1000\naccepted_categories = [\"P.PPLC\", \"US\"]\n",
        ),
    ];
    for (i, (build_flags, match_flags, keys)) in cases.iter().enumerate() {
        let pointer = setup.root.join(format!("geo{i}.smo"));
        let info: Value = serde_json::from_str(&stdout(build(&pointer, build_flags))).unwrap();
        assert_eq!(info["source_name"], "geonames");
        assert_eq!(info["language"], "");
        let from_index = rows(&stdout(
            cli()
                .arg("match")
                .arg("--index")
                .arg(&pointer)
                .arg("--input")
                .arg(&setup.input)
                .args(*match_flags)
                .output()
                .unwrap(),
        ));
        let mut config = String::from("[[source]]\ntype = \"geonames\"\npath = \"places.txt\"\n");
        config.push_str(keys);
        let output = cli()
            .arg("match")
            .arg("--config")
            .arg({
                let file = setup.root.join(format!("extractor{i}.toml"));
                fs::write(&file, &config).unwrap();
                file
            })
            .arg("--input")
            .arg(&setup.input)
            .args(
                match_flags
                    .iter()
                    .filter(|flag| **flag == "--no-best-match"),
            )
            .output()
            .unwrap();
        let from_config: Vec<Value> = rows(&stdout(output))
            .into_iter()
            .map(|row| {
                let mut row = row.as_object().unwrap().clone();
                assert_eq!(row.remove("source").unwrap(), "geonames");
                let qualified = row.remove("qualified_id").unwrap();
                assert_eq!(
                    qualified,
                    format!("geonames:{}", row["concept_id"].as_str().unwrap())
                );
                Value::Object(row)
            })
            .collect();
        assert!(!from_index.is_empty(), "case {i}");
        assert_eq!(from_config, from_index, "case {i}");
    }
}

#[test]
fn matches_report_geonames_ids_and_categories() {
    // Proposal §2: concept ID = geonameid; categories class, class.code and country.
    let setup = setup();
    let output = stdout(run_config(
        &setup,
        "[[source]]\ntype = \"geonames\"\npath = \"places.txt\"\nthreshold = 1.0\n",
    ));
    let found = rows(&output);
    let port = found
        .iter()
        .find(|row| row["text"] == "Port Cinderwick")
        .unwrap();
    assert_eq!(port["concept_id"], "9000005");
    assert_eq!(port["qualified_id"], "geonames:9000005");
    assert_eq!(port["preferred"], true);
    assert_eq!(port["categories"], serde_json::json!(["GB", "P", "P.PPL"]));
    // A row with no class has only its country.
    let brennoch = found.iter().find(|row| row["text"] == "Brennoch").unwrap();
    assert_eq!(brennoch["categories"], serde_json::json!(["GB"]));
}

#[test]
fn source_name_can_be_overridden() {
    // Task decision 7: `geonames` is only the default.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("geo.smo");
    let info: Value =
        serde_json::from_str(&stdout(build(&pointer, &["--source-name", "places"]))).unwrap();
    assert_eq!(info["source_name"], "places");
    let setup = setup();
    let output = stdout(run_config(
        &setup,
        "[[source]]\nname = \"towns\"\ntype = \"geonames\"\npath = \"places.txt\"\n",
    ));
    assert!(rows(&output).iter().all(|row| row["source"] == "towns"));
}

#[test]
fn build_flags_conflict_and_require_geonames() {
    // Task step 5: exactly one input; the GeoNames flags require --geonames; --language
    // conflicts with it.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("geo.smo");
    for extra in [
        &["--mrconso", "MRCONSO.RRF"][..],
        &["--mrsty", "MRSTY.RRF"],
        &["--mrconso", "MRCONSO.RRF", "--mrsty", "MRSTY.RRF"],
        &["--language", "ENG"],
    ] {
        let message = stderr(build(&pointer, extra));
        assert!(
            message.contains("cannot be used with"),
            "{extra:?}: {message}"
        );
    }
    for flag in [
        &["--feature-classes", "P"][..],
        &["--countries", "FR"],
        &["--min-population", "5"],
    ] {
        let message = stderr(
            cli()
                .args([
                    "build",
                    "--mrconso",
                    "a.RRF",
                    "--mrsty",
                    "b.RRF",
                    "--output",
                ])
                .arg(&pointer)
                .args(flag)
                .output()
                .unwrap(),
        );
        assert!(
            message.contains("cannot be used with") && !message.contains("could not read"),
            "{flag:?}: {message}"
        );
        // With no input at all, the flag asks for --geonames.
        let message = stderr(
            cli()
                .args(["build", "--output"])
                .arg(&pointer)
                .args(flag)
                .output()
                .unwrap(),
        );
        assert!(message.contains("--geonames"), "{flag:?}: {message}");
    }
    let message = stderr(
        cli()
            .args(["build", "--output"])
            .arg(&pointer)
            .output()
            .unwrap(),
    );
    assert!(message.contains("--mrconso"), "{message}");
    // A bad feature class is refused by the parser, before the missing file is read.
    let message = stderr(
        cli()
            .args(["build", "--geonames", "missing.txt", "--output"])
            .arg(&pointer)
            .args(["--feature-classes", "P,ppl"])
            .output()
            .unwrap(),
    );
    assert!(message.contains("ppl"), "{message}");
    assert!(!message.contains("missing.txt"), "{message}");
    let message = stderr(build(&pointer, &["--min-population=-1"]));
    assert!(message.contains("--min-population"), "{message}");
    assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 0);
}

#[test]
fn build_errors_name_the_file_and_line_only() {
    // Task step 2 and R12.2: a bad row is reported by file and line, never by its text.
    let dir = tempdir().unwrap();
    let places = dir.path().join("places.txt");
    let mut text = fs::read_to_string(fixture()).unwrap();
    text.push_str(&format!("9000099\t{SECRET}\n"));
    fs::write(&places, text).unwrap();
    let message = stderr(
        cli()
            .arg("build")
            .arg("--geonames")
            .arg(&places)
            .arg("--output")
            .arg(dir.path().join("geo.smo"))
            .output()
            .unwrap(),
    );
    assert!(
        message.contains("places.txt") && message.contains("line 15"),
        "{message}"
    );
    assert!(!message.contains(SECRET), "{message}");
}

#[test]
fn bad_geonames_config_keys_name_the_file_and_key() {
    // Task step 6: keys of one type are errors with another; `path` is required; bad
    // filter entries are refused before the file is read.
    let setup = setup();
    let geonames = "[[source]]\ntype = \"geonames\"\npath = \"places.txt\"\n";
    let rrf = "[[source]]\nname = \"a\"\ntype = \"rrf\"\nmrconso = \"x.RRF\"\nmrsty = \"y.RRF\"\n";
    let index = "[[source]]\ntype = \"index\"\npath = \"x.smo\"\n";
    let mut cases: Vec<(String, Vec<&str>)> = Vec::new();
    for key in [
        "mrconso = \"x.RRF\"",
        "mrsty = \"y.RRF\"",
        "language = \"ENG\"",
        "validate = true",
    ] {
        let name = key.split(' ').next().unwrap();
        cases.push((
            format!("{geonames}{key}\n"),
            vec!["source 1", name, "not allowed for type = \"geonames\""],
        ));
    }
    for key in [
        "feature_classes = [\"P\"]",
        "countries = [\"FR\"]",
        "min_population = 5",
    ] {
        let name = key.split(' ').next().unwrap();
        cases.push((
            format!("{rrf}{key}\n"),
            vec!["source 1", name, "not allowed for type = \"rrf\""],
        ));
        cases.push((
            format!("{index}{key}\n"),
            vec!["source 1", name, "not allowed for type = \"index\""],
        ));
    }
    cases.push((
        "[[source]]\ntype = \"geonames\"\n".into(),
        vec!["source 1", "`path` is required for type = \"geonames\""],
    ));
    cases.push((
        "[[source]]\ntype = \"geonames\"\npath = \"missing.txt\"\nfeature_classes = [\"P\", \"P.\"]\n"
            .into(),
        vec!["source 1", "feature_classes", "\"P.\""],
    ));
    cases.push((
        "[[source]]\ntype = \"geonames\"\npath = \"missing.txt\"\n".into(),
        vec!["source 1", "missing.txt"],
    ));
    cases.push((
        format!("{geonames}min_population = -1\n"),
        vec!["min_population"],
    ));
    cases.push((
        format!("{geonames}{geonames}"),
        vec!["source 2", "geonames", "already used"],
    ));
    for (config, expected) in &cases {
        let message = stderr(run_config(&setup, config));
        assert!(message.contains("extractor.toml"), "{config:?}: {message}");
        for part in expected {
            assert!(message.contains(part), "{config:?}: {message}");
        }
        assert!(!message.contains(SECRET), "{message}");
    }
    // The feature class check comes before the file is read.
    let message = stderr(run_config(&setup, &cases[cases.len() - 4].0));
    assert!(!message.contains("could not read"), "{message}");
}
