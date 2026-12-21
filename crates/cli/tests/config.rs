//! End-to-end tests for `match --config`: several sources in one extractor (M5).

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

/// Recognizable words in the documents that must never appear in an error (R12.2).
const SECRET: &str = "quixotrel";

fn documents(root: &Path) -> PathBuf {
    let input = root.join("docs");
    fs::create_dir(&input).unwrap();
    for (name, text) in [
        ("a.txt", "é猫😀 amber spindle, cinder whorl near Oakridge"),
        (
            "b.txt",
            "Unfurl amber spindlx. the ferrous bramble of Oakridg",
        ),
        (
            "c.txt",
            "no spindle (whorl) the spindle of amber-spindle quixotrel",
        ),
        ("d.txt", "nothing here"),
    ] {
        fs::write(input.join(name), text).unwrap();
    }
    input
}

/// A second vocabulary with made-up IDs (D5), written as RRF.
fn write_geo(folder: &Path) -> (PathBuf, PathBuf) {
    fs::create_dir_all(folder).unwrap();
    let rows = [
        ("C9100001", "oakridge"),
        ("C9100002", "ferrous bramble"),
        ("C9100003", "spindle"),
    ];
    let conso: String = rows
        .iter()
        .map(|(cui, text)| format!("{cui}|ENG|||||Y||||||||{text}||||\n"))
        .collect();
    let sty: String = rows
        .iter()
        .map(|(cui, _)| format!("{cui}|T951|||||\n"))
        .collect();
    let (c, s) = (folder.join("MRCONSO.RRF"), folder.join("MRSTY.RRF"));
    fs::write(&c, conso).unwrap();
    fs::write(&s, sty).unwrap();
    (c, s)
}

/// A folder with the synthetic fixture copied in (for relative paths), a geo index built with
/// the CLI and stored name "geo", a stopword file and the documents.
struct Setup {
    _dir: tempfile::TempDir,
    root: PathBuf,
    input: PathBuf,
    geo_rrf: (PathBuf, PathBuf),
}

fn setup() -> Setup {
    let dir = tempdir().unwrap();
    let root = dir.path().to_owned();
    let vocab = root.join("vocab");
    fs::create_dir(&vocab).unwrap();
    for name in ["MRCONSO.RRF", "MRSTY.RRF"] {
        fs::copy(fixtures().join(name), vocab.join(name)).unwrap();
    }
    let geo_rrf = write_geo(&root.join("geo-rrf"));
    stdout(
        cli()
            .args(["build", "--lowercase", "--source-name", "geo", "--output"])
            .arg(root.join("geo.mantis"))
            .arg("--mrconso")
            .arg(&geo_rrf.0)
            .arg("--mrsty")
            .arg(&geo_rrf.1)
            .output()
            .unwrap(),
    );
    fs::write(root.join("stop.txt"), "the\nof\n").unwrap();
    let input = documents(&root);
    Setup {
        _dir: dir,
        root,
        input,
        geo_rrf,
    }
}

const TWO_SOURCES: &str = r#"
stopwords = "stop.txt"

[[source]]
name = "umls"
type = "rrf"
mrconso = "vocab/MRCONSO.RRF"
mrsty = "vocab/MRSTY.RRF"
threshold = 0.6
accepted_semtypes = ["T920", "T903", "T915"]

[[source]]
type = "index"
path = "geo.mantis"
threshold = 0.6
similarity = "dice"
window = 2
"#;

fn run_config(setup: &Setup, config: &str, extra: &[&str]) -> Output {
    let file = setup.root.join("extractor.toml");
    fs::write(&file, config).unwrap();
    cli()
        .arg("match")
        .arg("--config")
        .arg(&file)
        .arg("--input")
        .arg(&setup.input)
        .args(extra)
        .output()
        .unwrap()
}

fn rows(jsonl: &str) -> Vec<Value> {
    jsonl
        .lines()
        .map(|line| serde_json::from_str(line).unwrap())
        .collect()
}

#[test]
fn two_sources_equal_each_source_alone_with_source_keys() {
    // Proposal §2 (P2) and task step 12: each file's lines are each source's lines alone,
    // in source order; group numbers run across sources; source and qualified_id follow
    // concept_id.
    let setup = setup();
    for flags in [&[][..], &["--no-best-match"], &["--ignore-syntax"]] {
        let config = rows(&stdout(run_config(&setup, TWO_SOURCES, flags)));
        let umls = rows(&stdout(
            cli()
                .arg("match")
                .arg("--mrconso")
                .arg(fixtures().join("MRCONSO.RRF"))
                .arg("--mrsty")
                .arg(fixtures().join("MRSTY.RRF"))
                .args([
                    "--threshold",
                    "0.6",
                    "--accepted-semtypes",
                    "T920,T903,T915",
                ])
                .arg("--stopwords")
                .arg(setup.root.join("stop.txt"))
                .arg("--input")
                .arg(&setup.input)
                .args(flags)
                .output()
                .unwrap(),
        ));
        let geo = rows(&stdout(
            cli()
                .arg("match")
                .arg("--index")
                .arg(setup.root.join("geo.mantis"))
                .args([
                    "--threshold",
                    "0.6",
                    "--similarity",
                    "dice",
                    "--window",
                    "2",
                ])
                .arg("--stopwords")
                .arg(setup.root.join("stop.txt"))
                .arg("--input")
                .arg(&setup.input)
                .args(flags)
                .output()
                .unwrap(),
        ));
        let mut expected = Vec::new();
        for file in ["a.txt", "b.txt", "c.txt", "d.txt"] {
            let mut offset = 0;
            for (name, alone) in [("umls", &umls), ("geo", &geo)] {
                let mut groups = 0;
                for row in alone.iter().filter(|r| r["file"] == file) {
                    let mut row = row.as_object().unwrap().clone();
                    let group = row["group"].as_u64().unwrap();
                    groups = groups.max(group + 1);
                    row.insert("group".into(), (group + offset).into());
                    let id = format!("{name}:{}", row["concept_id"].as_str().unwrap());
                    row.insert("source".into(), name.into());
                    row.insert("qualified_id".into(), id.into());
                    expected.push(Value::Object(row));
                }
                offset += groups;
            }
        }
        assert_eq!(config, expected, "{flags:?}");
        let sources: Vec<&str> = config
            .iter()
            .map(|r| r["source"].as_str().unwrap())
            .collect();
        assert!(sources.contains(&"umls") && sources.contains(&"geo"));
    }
    // Key order: source and qualified_id right after concept_id.
    let line = stdout(run_config(&setup, TWO_SOURCES, &[]));
    let first = line.lines().next().unwrap();
    let keys = [
        "\"file\"",
        "\"group\"",
        "\"start\"",
        "\"end\"",
        "\"text\"",
        "\"term\"",
        "\"concept_id\"",
        "\"source\"",
        "\"qualified_id\"",
        "\"similarity\"",
        "\"preferred\"",
        "\"categories\"",
    ];
    let positions: Vec<usize> = keys.iter().map(|k| first.find(k).unwrap()).collect();
    assert!(positions.is_sorted(), "{first}");
}

#[test]
fn old_flags_have_no_source_keys() {
    // Task decision 8: the existing flags keep exactly their M2 output.
    let setup = setup();
    let output = stdout(
        cli()
            .arg("match")
            .arg("--mrconso")
            .arg(&setup.geo_rrf.0)
            .arg("--mrsty")
            .arg(&setup.geo_rrf.1)
            .arg("--input")
            .arg(&setup.input)
            .output()
            .unwrap(),
    );
    assert!(!output.is_empty());
    assert!(!output.contains("\"source\"") && !output.contains("qualified_id"));
}

#[test]
fn cross_source_and_shared_vocabularies() {
    // Proposal §4: geo declared first wins every overlap in source_order mode. Two sources
    // naming the same files share one vocabulary and still report separately.
    let setup = setup();
    let config = r#"
cross_source = "source_order"

[[source]]
type = "index"
path = "geo.mantis"

[[source]]
name = "umls"
type = "rrf"
mrconso = "vocab/MRCONSO.RRF"
mrsty = "vocab/MRSTY.RRF"

[[source]]
name = "umls-again"
type = "rrf"
mrconso = "vocab/MRCONSO.RRF"
mrsty = "vocab/MRSTY.RRF"
"#;
    let found = rows(&stdout(run_config(&setup, config, &[])));
    let mut kept: Vec<(String, u64, u64)> = Vec::new();
    for row in &found {
        let span = (
            row["file"].as_str().unwrap().to_owned(),
            row["start"].as_u64().unwrap(),
            row["end"].as_u64().unwrap(),
        );
        if kept.last() != Some(&span) {
            kept.push(span);
        }
    }
    for (i, a) in kept.iter().enumerate() {
        for b in &kept[i + 1..] {
            assert!(
                a.0 != b.0 || a.2 <= b.1 || b.2 <= a.1,
                "{a:?} overlaps {b:?}"
            );
        }
    }
    let sources: Vec<&str> = found
        .iter()
        .map(|r| r["source"].as_str().unwrap())
        .collect();
    assert!(sources.contains(&"geo") && sources.contains(&"umls"));
    // umls-again ties with umls everywhere, so it never survives.
    assert!(!sources.contains(&"umls-again"));
}

#[test]
fn bad_configs_name_the_file_and_key() {
    // Task step 11: unknown keys, missing or duplicate names and conflicting flags are errors
    // that name the file and the key, never document text (R12.2).
    let setup = setup();
    let cases: &[(&str, &[&str])] = &[
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\nthresold = 0.5\n",
            &["extractor.toml", "thresold"],
        ),
        ("colour = 1\n", &["extractor.toml", "colour"]),
        (
            "[[source]]\ntype = \"rrf\"\nmrconso = \"vocab/MRCONSO.RRF\"\nmrsty = \"vocab/MRSTY.RRF\"\n",
            &["extractor.toml", "source 1 has no name"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\n[[source]]\nname = \"GEO\"\ntype = \"index\"\npath = \"geo.mantis\"\n",
            &["extractor.toml", "source 2", "GEO", "already used"],
        ),
        (
            "[[source]]\nname = \"a\"\ntype = \"rrf\"\nmrsty = \"vocab/MRSTY.RRF\"\n",
            &["extractor.toml", "source 1", "`mrconso` is required"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\nlowercase = true\n",
            &["extractor.toml", "source 1", "`lowercase` is not allowed"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\nprefix_filter = false\n",
            &[
                "extractor.toml",
                "source 1",
                "`prefix_filter` is not allowed",
            ],
        ),
        (
            "[[source]]\nname = \"a:b\"\ntype = \"index\"\npath = \"geo.mantis\"\n",
            &["extractor.toml", "invalid"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\nsimilarity = \"levenshtein\"\n",
            &["extractor.toml", "source 1", "similarity"],
        ),
        (
            "cross_source = \"sources\"\n[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\n",
            &["extractor.toml", "cross_source"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\nthreshold = 2.0\n",
            &["extractor.toml", "source geo", "threshold"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"missing.mantis\"\n",
            &["extractor.toml", "source 1", "missing.mantis"],
        ),
        (
            "[[source]]\ntype = \"index\"\npath = \"geo.mantis\"\n[[source]]\nname = \"b\"\ntype = \"rrf\"\nmrconso = \"vocab/NONE.RRF\"\nmrsty = \"vocab/MRSTY.RRF\"\n",
            &["extractor.toml", "source 2", "NONE.RRF"],
        ),
    ];
    for (config, expected) in cases {
        let message = stderr(run_config(&setup, config, &[]));
        for part in *expected {
            assert!(message.contains(part), "{config:?}: {message}");
        }
        assert!(!message.contains(SECRET), "{message}");
    }
    for flag in [
        &["--threshold", "0.5"][..],
        &["--index", "geo.mantis"],
        &["--stopwords", "stop.txt"],
        &["--lowercase"],
        &["--no-prefix-filter"],
        &["--accepted-categories", "T1"],
    ] {
        let message = stderr(run_config(&setup, TWO_SOURCES, flag));
        assert!(message.contains("--config"), "{flag:?}: {message}");
    }
}

#[test]
fn a_config_without_sources_warns_and_matches_nothing() {
    // Maintainer's answer to M5 question 1: not an error, a warning on stderr.
    let setup = setup();
    for config in [
        "",
        "stopwords = \"stop.txt\"
cross_source = \"score\"
",
    ] {
        let output = run_config(&setup, config, &[]);
        assert!(output.status.success());
        assert!(output.stdout.is_empty());
        let message = String::from_utf8(output.stderr).unwrap();
        assert!(message.starts_with("warning: "), "{message}");
        assert!(message.contains("extractor.toml") && message.contains("[[source]]"));
    }
}

#[test]
fn output_may_not_replace_a_config_input() {
    // The M2 rule that output can't be an input also covers the config and its files.
    let setup = setup();
    for target in [
        "extractor.toml",
        "stop.txt",
        "vocab/MRSTY.RRF",
        "geo.mantis",
    ] {
        let file = setup.root.join("extractor.toml");
        fs::write(&file, TWO_SOURCES).unwrap();
        let before = fs::read(setup.root.join(target)).unwrap();
        let message = stderr(
            cli()
                .arg("match")
                .arg("--config")
                .arg(&file)
                .arg("--input")
                .arg(&setup.input)
                .arg("--output")
                .arg(setup.root.join(target))
                .output()
                .unwrap(),
        );
        assert!(
            message.contains("output is also an input"),
            "{target}: {message}"
        );
        assert_eq!(fs::read(setup.root.join(target)).unwrap(), before);
    }
}
