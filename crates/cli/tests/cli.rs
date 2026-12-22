//! End-to-end tests for the command-line tool.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Output};

use tempfile::tempdir;

#[test]
fn version_flag_prints_core_version_and_index_format() {
    // M13: the library version and the index format it writes, so a user can find the format in
    // the README table without opening an index. The bare command prints the same line.
    let expected = format!(
        "mantis-extractor {} (index format {})",
        mantis_extractor::VERSION,
        mantis_extractor::INDEX_FORMAT_VERSION
    );
    for args in [&["--version"][..], &[]] {
        let output = Command::new(env!("CARGO_BIN_EXE_mantis-extractor"))
            .args(args)
            .output()
            .expect("the CLI binary should run");
        assert!(output.status.success());
        let stdout = String::from_utf8(output.stdout).expect("output should be UTF-8");
        assert_eq!(stdout.trim(), expected, "{args:?}");
    }
}

fn match_command(input: &Path) -> Command {
    let fixtures =
        PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../core/tests/fixtures/synthetic");
    let mut cmd = Command::new(env!("CARGO_BIN_EXE_mantis-extractor"));
    cmd.arg("match")
        .arg("--mrconso")
        .arg(fixtures.join("MRCONSO.RRF"))
        .arg("--mrsty")
        .arg(fixtures.join("MRSTY.RRF"))
        .arg("--input")
        .arg(input);
    cmd
}

fn stdout(output: Output) -> String {
    assert!(
        output.status.success(),
        "{}",
        String::from_utf8_lossy(&output.stderr)
    );
    assert!(output.stderr.is_empty());
    String::from_utf8(output.stdout).unwrap()
}

#[test]
fn jsonl_has_fixed_keys_file_order_groups_and_character_offsets() {
    // Reference §§5–7: offsets index the original text, with all concepts in core order.
    let dir = tempdir().unwrap();
    let root = dir.path();
    fs::write(root.join("z.txt"), "cinder whorl. amber").unwrap();
    fs::write(root.join("a.txt"), "é猫😀 amber spindle").unwrap();
    fs::write(root.join("skip.md"), "cinder whorl").unwrap();
    fs::create_dir(root.join("nested.txt")).unwrap();
    fs::write(root.join("nested.txt/skip.txt"), "cinder whorl").unwrap();
    let expected = concat!(
        r#"{"file":"a.txt","group":0,"start":4,"end":17,"text":"amber spindle","term":"amber spindle","concept_id":"C9000002","similarity":1.0,"preferred":true,"categories":["T902","T920"]}"#,
        "\n",
        r#"{"file":"a.txt","group":0,"start":4,"end":17,"text":"amber spindle","term":"amber spindle","concept_id":"C9000001","similarity":1.0,"preferred":false,"categories":["T901","T920"]}"#,
        "\n",
        r#"{"file":"z.txt","group":0,"start":0,"end":12,"text":"cinder whorl","term":"cinder whorl","concept_id":"C9000001","similarity":1.0,"preferred":true,"categories":["T901","T920"]}"#,
        "\n",
        r#"{"file":"z.txt","group":1,"start":14,"end":19,"text":"amber","term":"amber","concept_id":"C9000011","similarity":1.0,"preferred":true,"categories":["T911"]}"#,
        "\n",
    );
    assert_eq!(stdout(match_command(root).output().unwrap()), expected);
    let output = root.join("result.jsonl");
    fs::write(&output, "x".repeat(expected.len() + 1)).unwrap();
    assert!(
        stdout(
            match_command(root)
                .arg("--output")
                .arg(&output)
                .output()
                .unwrap()
        )
        .is_empty()
    );
    assert_eq!(fs::read_to_string(output).unwrap(), expected);
}

#[test]
fn aliases_stopwords_and_syntax_switch_reach_the_matcher() {
    // §§5–6: an end stopword excludes this term unless syntax is ignored.
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("a.txt"), "spindle of").unwrap();
    let stopwords = dir.path().join("stopwords");
    fs::write(&stopwords, "\r\n the \r\n\t\r\n\tof  \r\n").unwrap();
    for flag in ["--accepted-categories", "--accepted-semtypes"] {
        let mut cmd = match_command(dir.path());
        cmd.args([flag, "T904,T905", "--threshold", "1", "--stopwords"])
            .arg(&stopwords);
        assert!(stdout(cmd.output().unwrap()).is_empty());
        let line = stdout(cmd.arg("--ignore-syntax").output().unwrap());
        assert_eq!(
            serde_json::from_str::<serde_json::Value>(&line).unwrap()["concept_id"],
            "C9000005"
        );
    }
}

#[test]
fn normalization_window_and_overlap_count_reach_the_matcher() {
    // §§1–5: fold the term and query, enforce character length, and report raw overlap.
    let dir = tempdir().unwrap();
    let path = dir.path().join("a.txt");
    fs::write(&path, "ÉÉ").unwrap();
    let mut cmd = match_command(dir.path());
    cmd.args([
        "--lowercase",
        "--normalize-unicode",
        "--window",
        "1",
        "--threshold",
        "1",
    ]);
    assert!(stdout(cmd.output().unwrap()).is_empty());
    let line = stdout(cmd.args(["--min-match-length", "2"]).output().unwrap());
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&line).unwrap()["term"],
        "ee"
    );
    fs::write(path, "zzzzy").unwrap();
    let line = stdout(
        match_command(dir.path())
            .args([
                "--similarity",
                "overlap",
                "--threshold",
                "1",
                "--accepted-categories",
                "T909",
            ])
            .output()
            .unwrap(),
    );
    assert_eq!(
        serde_json::from_str::<serde_json::Value>(&line).unwrap()["similarity"],
        2.0
    );
}

#[test]
fn invalid_utf8_names_file_and_preserves_previous_output() {
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("a.txt"), "amber").unwrap();
    fs::write(dir.path().join("b.txt"), b"private document\xff").unwrap();
    let output = dir.path().join("result.jsonl");
    fs::write(&output, "previous result").unwrap();
    let result = match_command(dir.path())
        .arg("--output")
        .arg(&output)
        .output()
        .unwrap();
    assert!(!result.status.success());
    assert!(result.stdout.is_empty());
    let message = String::from_utf8(result.stderr).unwrap();
    assert!(message.contains("b.txt"));
    assert!(!message.contains("private document"));
    assert_eq!(fs::read_to_string(output).unwrap(), "previous result");

    let new_output = dir.path().join("new.jsonl");
    let result = match_command(dir.path())
        .arg("--output")
        .arg(&new_output)
        .output()
        .unwrap();
    assert!(!result.status.success());
    assert!(!new_output.exists());
}

#[test]
fn best_match_and_overlap_criterion_select_groups() {
    // §§6–7: best by score keeps the exact term, best by length the longer fuzzy span.
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("a.txt"), "amber spindlx").unwrap();
    let ids = |extras: &[&str]| {
        stdout(
            match_command(dir.path())
                .args(["--threshold", "0.8", "--accepted-categories", "T920,T911"])
                .args(extras)
                .output()
                .unwrap(),
        )
        .lines()
        .map(|line| {
            serde_json::from_str::<serde_json::Value>(line).unwrap()["concept_id"]
                .as_str()
                .unwrap()
                .to_owned()
        })
        .collect::<Vec<_>>()
    };
    assert_eq!(ids(&[]), ["C9000011"]);
    assert_eq!(
        ids(&["--overlapping-criteria", "length"]),
        ["C9000002", "C9000001"]
    );
    assert_eq!(
        ids(&["--no-best-match"]),
        ["C9000011", "C9000002", "C9000001"]
    );
}

#[test]
fn language_and_keep_uppercase_reach_the_matcher() {
    // §§1,4: the build language selects rows and uppercase handling is per match call.
    let dir = tempdir().unwrap();
    fs::write(dir.path().join("a.txt"), "voile nacré. ZVK").unwrap();
    for (flag, expected) in [
        (&["--language", "FRA"][..], "C9000010"),
        (&["--keep-uppercase"][..], "C9000008"),
    ] {
        let line = stdout(
            match_command(dir.path())
                .args(["--threshold", "1"])
                .args(flag)
                .output()
                .unwrap(),
        );
        assert_eq!(
            serde_json::from_str::<serde_json::Value>(&line).unwrap()["concept_id"],
            expected
        );
    }
}

#[test]
fn invalid_settings_fail_even_for_an_empty_directory() {
    let dir = tempdir().unwrap();
    for flags in [
        ["--threshold", "NaN"],
        ["--similarity", "unknown"],
        ["--overlapping-criteria", "unknown"],
        ["--window", "-1"],
        ["--lowercase", "--keep-uppercase"],
    ] {
        let output = match_command(dir.path()).args(flags).output().unwrap();
        assert!(!output.status.success());
        assert!(output.stdout.is_empty());
    }
}

#[test]
fn malformed_vocabulary_names_path_and_line() {
    // Reference §1 and R12.2: diagnostics give a row location without vocabulary text.
    let dir = tempdir().unwrap();
    let path = dir.path().join("broken.rrf");
    fs::write(&path, "C9000001|T901|||||\nprivate vocabulary").unwrap();
    let result = Command::new(env!("CARGO_BIN_EXE_mantis-extractor"))
        .args(["match", "--mrconso"])
        .arg(
            Path::new(env!("CARGO_MANIFEST_DIR"))
                .join("../core/tests/fixtures/synthetic/MRCONSO.RRF"),
        )
        .arg("--mrsty")
        .arg(path)
        .arg("--input")
        .arg(dir.path())
        .output()
        .unwrap();
    assert!(!result.status.success());
    let message = String::from_utf8(result.stderr).unwrap();
    assert!(message.contains("broken.rrf") && message.contains("line 2"));
    assert!(!message.contains("private vocabulary"));
}

#[test]
fn output_cannot_overwrite_an_input_document() {
    let dir = tempdir().unwrap();
    let path = dir.path().join("a.txt");
    fs::write(&path, "amber").unwrap();
    let result = match_command(dir.path())
        .arg("--output")
        .arg(&path)
        .output()
        .unwrap();
    assert!(!result.status.success());
    assert_eq!(fs::read_to_string(path).unwrap(), "amber");
}

#[test]
fn output_cannot_overwrite_vocabulary_or_stopwords() {
    let dir = tempdir().unwrap();
    let root = dir.path();
    fs::write(root.join("mrconso"), "C9000001|ENG|||||Y||||||||amber||||").unwrap();
    fs::write(root.join("mrsty"), "C9000001|T901|||||").unwrap();
    fs::write(root.join("stopwords"), "of").unwrap();
    for name in ["mrconso", "mrsty", "stopwords"] {
        let before = fs::read(root.join(name)).unwrap();
        let result = Command::new(env!("CARGO_BIN_EXE_mantis-extractor"))
            .current_dir(root)
            .args([
                "match",
                "--input",
                ".",
                "--mrconso",
                "mrconso",
                "--mrsty",
                "mrsty",
                "--stopwords",
                "stopwords",
                "--output",
            ])
            .arg(root.join(name))
            .output()
            .unwrap();
        assert!(!result.status.success());
        assert!(
            String::from_utf8(result.stderr)
                .unwrap()
                .contains("output is also an input")
        );
        assert_eq!(fs::read(root.join(name)).unwrap(), before);
    }
}

#[test]
fn threshold_default_is_the_cores() {
    // D12 item 6: the CLI flag takes its default from the core, not a literal.
    let output = Command::new(env!("CARGO_BIN_EXE_mantis-extractor"))
        .args(["match", "--help"])
        .output()
        .expect("the CLI binary should run");
    let help = stdout(output);
    let expected = format!("[default: {}]", mantis_extractor::DEFAULT_THRESHOLD);
    let line = help
        .lines()
        .skip_while(|line| !line.contains("--threshold"))
        .take(2)
        .collect::<String>();
    assert!(line.contains(&expected), "{line}");
}
