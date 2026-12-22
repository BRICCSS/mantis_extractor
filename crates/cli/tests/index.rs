//! End-to-end tests for `build`, `validate`, `info` and `match --index`.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use serde_json::Value;
use tempfile::tempdir;

fn fixtures() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/synthetic")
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

fn build(output: &Path, extra: &[&str]) -> Value {
    let text = stdout(
        cli()
            .arg("build")
            .arg("--mrconso")
            .arg(fixtures().join("MRCONSO.RRF"))
            .arg("--mrsty")
            .arg(fixtures().join("MRSTY.RRF"))
            .arg("--output")
            .arg(output)
            .args(extra)
            .output()
            .unwrap(),
    );
    serde_json::from_str(&text).unwrap()
}

fn documents(root: &Path) -> PathBuf {
    let input = root.join("docs");
    fs::create_dir(&input).unwrap();
    for (name, text) in [
        ("a.txt", "é猫😀 amber spindle, cinder whorl"),
        ("b.txt", "Unfurl amber spindlx. ZVK zzzzy drovex"),
        ("c.txt", "no spindle (whorl) the spindle of amber-spindle"),
        ("d.txt", "un voile nacré"),
    ] {
        fs::write(input.join(name), text).unwrap();
    }
    input
}

#[test]
fn build_info_and_validate_print_the_header() {
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    let built = build(&pointer, &["--lowercase", "--source-name", "synthetic"]);
    let raw = stdout(cli().arg("info").arg(&pointer).output().unwrap());
    let positions: Vec<usize> = [
        "format_version",
        "library_version",
        "language",
        "lowercase",
        "normalize_unicode",
        "source_name",
        "term_count",
        "concept_count",
        "prefix_filter",
        "file_size",
        "data_file",
    ]
    .iter()
    .map(|key| raw.find(&format!("\"{key}\":")).unwrap())
    .collect();
    assert!(positions.is_sorted(), "{raw}");
    assert_eq!(built.as_object().unwrap().len(), positions.len());
    assert_eq!(
        built["format_version"],
        mantis_extractor::INDEX_FORMAT_VERSION
    );
    assert_eq!(built["library_version"], mantis_extractor::VERSION);
    assert!(built.get("version").is_none());
    assert_eq!(built["language"], "ENG");
    assert_eq!(built["lowercase"], true);
    assert_eq!(built["normalize_unicode"], false);
    assert_eq!(built["source_name"], "synthetic");
    assert_eq!(
        built["prefix_filter"],
        mantis_extractor::DEFAULT_PREFIX_FILTER
    );
    assert!(built["term_count"].as_u64().unwrap() > 10);
    let data_file = PathBuf::from(built["data_file"].as_str().unwrap());
    assert_eq!(
        built["file_size"].as_u64().unwrap(),
        fs::metadata(&data_file).unwrap().len()
    );

    let info = stdout(cli().arg("info").arg(&pointer).output().unwrap());
    assert_eq!(serde_json::from_str::<Value>(&info).unwrap(), built);
    let validated = stdout(cli().arg("validate").arg(&pointer).output().unwrap());
    assert_eq!(serde_json::from_str::<Value>(&validated).unwrap(), built);

    // A copied data file gets a pointer of its own.
    let copy = dir.path().join("copy.mantisdata");
    fs::copy(&data_file, &copy).unwrap();
    let copy_pointer = dir.path().join("copy.mantis");
    stdout(
        cli()
            .arg("validate")
            .arg(&copy)
            .arg("--pointer")
            .arg(&copy_pointer)
            .output()
            .unwrap(),
    );
    assert!(
        fs::read_to_string(&copy_pointer)
            .unwrap()
            .contains("data copy.mantisdata")
    );

    let missing = dir.path().join("missing.mantis");
    let message = stderr(cli().arg("info").arg(&missing).output().unwrap());
    assert!(message.contains("missing.mantis"), "{message}");
}

#[test]
fn no_prefix_filter_makes_a_smaller_index_with_the_same_matches() {
    // M11: an index option, not a matching setting. `match` takes it when it builds in memory.
    let dir = tempdir().unwrap();
    let input = documents(dir.path());
    let (full, small) = (
        dir.path().join("full.mantis"),
        dir.path().join("small.mantis"),
    );
    let with = build(&full, &[]);
    let without = build(&small, &["--no-prefix-filter"]);
    assert_eq!(without["prefix_filter"], false);
    assert!(without["file_size"].as_u64() < with["file_size"].as_u64());
    for threshold in ["0.5", "0.7", "0.9", "1"] {
        let run = |from: &[&std::ffi::OsStr]| {
            let mut command = cli();
            command.arg("match").args(from).arg("--input").arg(&input);
            stdout(command.args(["--threshold", threshold]).output().unwrap())
        };
        let (conso, sty) = (fixtures().join("MRCONSO.RRF"), fixtures().join("MRSTY.RRF"));
        let rrf = [
            "--mrconso".as_ref(),
            conso.as_ref(),
            "--mrsty".as_ref(),
            sty.as_ref(),
        ];
        let expected = run(&["--index".as_ref(), full.as_ref()]);
        assert!(!expected.is_empty());
        assert_eq!(run(&["--index".as_ref(), small.as_ref()]), expected);
        assert_eq!(run(&rrf), expected);
        let mut plain = rrf.to_vec();
        plain.push("--no-prefix-filter".as_ref());
        assert_eq!(run(&plain), expected);
    }
}

#[test]
fn match_from_an_index_equals_match_from_rrf() {
    let dir = tempdir().unwrap();
    let input = documents(dir.path());
    for (build_flags, match_flags) in [
        (&[][..], &[][..]),
        (&[][..], &["--keep-uppercase", "--threshold", "1"][..]),
        (
            &[][..],
            &[
                "--similarity",
                "dice",
                "--threshold",
                "0.6",
                "--no-best-match",
                "--ignore-syntax",
            ][..],
        ),
        (
            &["--lowercase", "--normalize-unicode"][..],
            &[
                "--overlapping-criteria",
                "length",
                "--min-match-length",
                "2",
            ][..],
        ),
        (&["--language", "FRA"][..], &["--threshold", "0.5"][..]),
    ] {
        let pointer = dir.path().join("vocab.mantis");
        build(&pointer, build_flags);
        let from_rrf = stdout(
            cli()
                .arg("match")
                .arg("--mrconso")
                .arg(fixtures().join("MRCONSO.RRF"))
                .arg("--mrsty")
                .arg(fixtures().join("MRSTY.RRF"))
                .args(build_flags)
                .arg("--input")
                .arg(&input)
                .args(match_flags)
                .output()
                .unwrap(),
        );
        let from_index = stdout(
            cli()
                .arg("match")
                .arg("--index")
                .arg(&pointer)
                .arg("--input")
                .arg(&input)
                .args(match_flags)
                .output()
                .unwrap(),
        );
        assert!(!from_rrf.is_empty());
        assert_eq!(from_index, from_rrf, "{build_flags:?} {match_flags:?}");
    }
}

#[test]
fn index_conflicts_with_rrf_and_build_settings() {
    let dir = tempdir().unwrap();
    let input = documents(dir.path());
    let pointer = dir.path().join("vocab.mantis");
    build(&pointer, &[]);
    for extra in [
        &["--mrconso", "x"][..],
        &["--mrsty", "x"][..],
        &["--lowercase"][..],
        &["--normalize-unicode"][..],
        &["--no-prefix-filter"][..],
        &["--language", "ENG"][..],
    ] {
        let output = cli()
            .arg("match")
            .arg("--index")
            .arg(&pointer)
            .arg("--input")
            .arg(&input)
            .args(extra)
            .output()
            .unwrap();
        let message = stderr(output);
        assert!(message.contains("cannot be used with"), "{message}");
    }
    let message = stderr(
        cli()
            .arg("match")
            .arg("--input")
            .arg(&input)
            .output()
            .unwrap(),
    );
    assert!(
        message.contains("--mrconso") || message.contains("--index"),
        "{message}"
    );

    // The output may not overwrite the index.
    let info: Value =
        serde_json::from_str(&stdout(cli().arg("info").arg(&pointer).output().unwrap())).unwrap();
    for target in [
        pointer.clone(),
        PathBuf::from(info["data_file"].as_str().unwrap()),
    ] {
        let before = fs::read(&target).unwrap();
        let message = stderr(
            cli()
                .arg("match")
                .arg("--index")
                .arg(&pointer)
                .arg("--input")
                .arg(&input)
                .arg("--output")
                .arg(&target)
                .output()
                .unwrap(),
        );
        assert!(message.contains("output is also an input"), "{message}");
        assert_eq!(fs::read(&target).unwrap(), before);
    }
}

#[test]
fn build_refuses_to_replace_other_files() {
    let dir = tempdir().unwrap();
    let target = dir.path().join("notes.txt");
    fs::write(&target, "keep me").unwrap();
    let output = cli()
        .arg("build")
        .arg("--mrconso")
        .arg(fixtures().join("MRCONSO.RRF"))
        .arg("--mrsty")
        .arg(fixtures().join("MRSTY.RRF"))
        .arg("--output")
        .arg(&target)
        .output()
        .unwrap();
    let message = stderr(output);
    assert!(
        message.contains("notes.txt") && message.contains("not an index pointer file"),
        "{message}"
    );
    assert_eq!(fs::read_to_string(&target).unwrap(), "keep me");
}

#[test]
fn build_refuses_an_invalid_source_name_before_reading() {
    // Review of M5, finding 1: the name is checked by the argument parser, so a missing RRF
    // file is never reached and nothing is written.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    let message = stderr(
        cli()
            .args([
                "build",
                "--mrconso",
                "missing.RRF",
                "--mrsty",
                "missing.RRF",
            ])
            .arg("--output")
            .arg(&pointer)
            .args(["--source-name", "UMLS 2025AA"])
            .output()
            .unwrap(),
    );
    assert!(
        message.contains("UMLS 2025AA") && message.contains("A-Z"),
        "{message}"
    );
    assert!(!message.contains("missing.RRF"), "{message}");
    assert_eq!(fs::read_dir(dir.path()).unwrap().count(), 0);
}
