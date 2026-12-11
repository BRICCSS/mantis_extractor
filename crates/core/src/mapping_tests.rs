//! Unit tests for `mapping.rs`. Expected results come from R9.5–R9.7, D14 and the M9a task file
//! (cited as "task") and proposal (cited as "proposal").

use std::io::Read;
use std::path::Path;

use super::*;

fn parse(toml: &str) -> Result<Mapping, MappingError> {
    Mapping::from_toml(toml, Path::new("maps/vocab.toml"))
}

fn readers<'a>(files: &[&'a [u8]]) -> Vec<Box<dyn Read + 'a>> {
    files
        .iter()
        .map(|f| Box::new(*f) as Box<dyn Read>)
        .collect()
}

fn load_with(
    toml: &str,
    files: &[&[u8]],
    lowercase: bool,
    normalize_unicode: bool,
) -> Result<ConceptStore, LoadError> {
    load_mapping_from(
        &parse(toml).unwrap(),
        readers(files),
        lowercase,
        normalize_unicode,
    )
}

fn load(toml: &str, files: &[&str]) -> Result<ConceptStore, LoadError> {
    let bytes: Vec<&[u8]> = files.iter().map(|f| f.as_bytes()).collect();
    load_with(toml, &bytes, false, false)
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

fn link(
    term: &str,
    id: &str,
    preferred: bool,
    categories: &[&str],
) -> (String, String, bool, Vec<String>) {
    (
        term.into(),
        id.into(),
        preferred,
        categories.iter().map(|c| (*c).to_owned()).collect(),
    )
}

/// A one-file mapping over `data.txt` with the given format and mapping keys.
fn one_file(keys: &str) -> String {
    format!("[[file]]\npath = \"data.txt\"\n{keys}\n")
}

const TSV: &str = "delimiter = \"\\t\"\nheader = false\nquoting = false\nid = 0\n";

#[test]
fn mapping_checks_name_the_file_and_key() {
    // Task step 3: every check happens before a data file is opened, and names the mapping
    // and the key.
    let cases: &[(&str, &str)] = &[
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\ncolour = 1\n",
            "colour",
        ),
        ("language = \"en\"\n", "at least one [[file]]"),
        (
            "[[file]]\npath = \"a\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\n",
            "delimiter",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nquoting = false\nid = 0\nterms = [{ column = 1 }]\n",
            "header",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nid = 0\nterms = [{ column = 1 }]\n",
            "quoting",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \"||\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\n",
            "`delimiter` must be exactly one byte",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \"é\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\n",
            "`delimiter` must be exactly one byte",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\ncomment = \"//\"\nid = 0\nterms = [{ column = 1 }]\n",
            "`comment` must be exactly one byte",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = \"code\"\nterms = [{ column = 1 }]\n",
            "\"code\" is named, but the file has `header = false`",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1, preferred = true, preferred_when = { column = 2, equals = \"Y\" } }]\n",
            "`preferred` or `preferred_when`, not both",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\nkeep_if = [{ column = 2 }]\n",
            "exactly one of `equals`, `in`, `not_in` and `empty`",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\nkeep_if = [{ column = 2, equals = \"x\", empty = true }]\n",
            "exactly one of",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\n",
            "a file needs `terms` or `categories`",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\ncolumns = 0\nid = 0\nterms = [{ column = 1 }]\n",
            "`columns` must be at least 1",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\nexisting_concepts_only = true\n",
            "needs an earlier file",
        ),
        (
            "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = -1\nterms = [{ column = 1 }]\n",
            "id",
        ),
    ];
    for (toml, expected) in cases {
        let error = parse(toml).unwrap_err();
        let message = error.to_string();
        assert!(
            message.starts_with(&format!("{}: ", Path::new("maps/vocab.toml").display())),
            "{message}"
        );
        assert!(message.contains(expected), "{toml:?}: {message}");
    }
    // Errors past the first file name the file's position.
    let second = "[[file]]\npath = \"a\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\nterms = [{ column = 1 }]\n\
                  [[file]]\npath = \"b\"\ndelimiter = \",\"\nheader = false\nquoting = false\nid = 0\n";
    assert!(parse(second).unwrap_err().to_string().contains("file 2: "));
}

#[test]
fn paths_resolve_against_the_mapping_folder_and_tab_parses() {
    // Proposal §2: paths are relative to the mapping file's folder; TOML "\t" is the tab byte.
    let mapping = parse(&one_file(&format!("{TSV}terms = [{{ column = 1 }}]"))).unwrap();
    assert_eq!(
        mapping.paths().collect::<Vec<_>>(),
        [Path::new("maps").join("data.txt")]
    );
    assert_eq!(mapping.files[0].delimiter, b'\t');
    assert_eq!(mapping.language(), "");
    let error = Mapping::from_file(Path::new("maps/missing.toml")).unwrap_err();
    assert!(
        matches!(error, MappingError::Io(_, io::ErrorKind::NotFound)),
        "{error}"
    );
}

#[test]
fn delimiters_and_quoting() {
    // R9.5: any one-byte delimiter; quoting on reads CSV quoting, quoting off keeps `"` as text.
    let keys = |delimiter: &str, quoting: bool| {
        one_file(&format!(
            "delimiter = \"{delimiter}\"\nheader = false\nquoting = {quoting}\nid = 0\nterms = [{{ column = 1 }}]"
        ))
    };
    for (delimiter, sep) in [("\\t", "\t"), (",", ","), ("|", "|"), (";", ";")] {
        let data = format!("9000001{sep}amber spindle\n9000002{sep}cinder\n");
        let store = load(&keys(delimiter, false), &[&data]).unwrap();
        assert_eq!(
            store.terms().collect::<Vec<_>>(),
            ["amber spindle", "cinder"]
        );
    }
    let csv = "9000001,\"Glucose, fasting\"\n9000002,\"say \"\"hi\"\"\"\n";
    let store = load(&keys(",", true), &[csv]).unwrap();
    assert_eq!(
        store.terms().collect::<Vec<_>>(),
        ["Glucose, fasting", "say \"hi\""]
    );
    // Quoting off: the quotes are part of the value, and a quoted comma splits.
    let tsv = "9000001\tFort \"Old\" Bay\n9000002\t\"Lone\n";
    let store = load(&keys("\\t", false), &[tsv]).unwrap();
    assert_eq!(
        store.terms().collect::<Vec<_>>(),
        ["\"Lone", "Fort \"Old\" Bay"]
    );
}

#[test]
fn headers_columns_by_name_and_number() {
    // R9.5 and task decision 4: columns are header names or numbers counted from 0.
    let data = "code\tname\tkind\n9000001\tamber\tT1\n9000002\tcinder\tT2\n";
    let by_name = one_file(
        "delimiter = \"\\t\"\nheader = true\nquoting = false\nid = \"code\"\nterms = [{ column = \"name\", preferred = true }]\ncategories = [\"kind\"]",
    );
    let by_number = one_file(
        "delimiter = \"\\t\"\nheader = true\nquoting = false\nid = 0\nterms = [{ column = 1, preferred = true }]\ncategories = [2]",
    );
    let expected = [
        link("amber", "9000001", true, &["T1"]),
        link("cinder", "9000002", true, &["T2"]),
    ];
    assert_eq!(links(&load(&by_name, &[data]).unwrap()), expected);
    assert_eq!(links(&load(&by_number, &[data]).unwrap()), expected);
    // A name that isn't in the header, or a number past the last column.
    let missing = by_name.replace("\"kind\"", "\"type\"");
    assert_eq!(
        load(&missing, &[data]).unwrap_err(),
        LoadError::Column(Path::new("maps").join("data.txt"), "\"type\"".into())
    );
    let past = by_number.replace("categories = [2]", "categories = [3]");
    assert_eq!(
        load(&past, &[data]).unwrap_err(),
        LoadError::Column(Path::new("maps").join("data.txt"), "3".into())
    );
    // A header-only file and an empty file load nothing.
    assert_eq!(
        load(&by_name, &["code\tname\tkind\n"])
            .unwrap()
            .terms()
            .len(),
        0
    );
    assert_eq!(load(&by_name, &[""]).unwrap().terms().len(), 0);
}

#[test]
fn column_counts_and_the_trailing_delimiter() {
    // Proposal §2: `columns`, else the header's or the first row's count; `trailing_delimiter`
    // drops one empty last field, so rows may end with the delimiter or not (RRF).
    let keys = |extra: &str| {
        one_file(&format!(
            "delimiter = \"|\"\nheader = false\nquoting = false\n{extra}\nid = 0\nterms = [{{ column = 1 }}]"
        ))
    };
    let mixed = "9000001|amber|\n9000002|cinder\n";
    let store = load(&keys("trailing_delimiter = true\ncolumns = 2"), &[mixed]).unwrap();
    assert_eq!(store.terms().collect::<Vec<_>>(), ["amber", "cinder"]);
    // Without the option, the trailing field is a column, so the second row is short.
    assert_eq!(
        load(&keys(""), &[mixed]).unwrap_err(),
        LoadError::Row(Path::new("maps").join("data.txt"), 2)
    );
    // The first row sets the width when nothing else does.
    assert_eq!(
        load(&keys(""), &["9000001|amber\n9000002|cinder|extra\n"]).unwrap_err(),
        LoadError::Row(Path::new("maps").join("data.txt"), 2)
    );
    assert_eq!(
        load(&keys("columns = 3"), &["9000001|amber\n"]).unwrap_err(),
        LoadError::Row(Path::new("maps").join("data.txt"), 1)
    );
    // A header with a different count than `columns`.
    let header = one_file(
        "delimiter = \"|\"\nheader = true\nquoting = false\ncolumns = 3\nid = 0\nterms = [{ column = 1 }]",
    );
    assert_eq!(
        load(&header, &["a|b\n9000001|amber\n"]).unwrap_err(),
        LoadError::Row(Path::new("maps").join("data.txt"), 1)
    );
}

#[test]
fn comments_blank_lines_crlf_and_the_byte_order_mark() {
    // R9.5: an optional comment byte; R9.7: a UTF-8 BOM at the start is ignored, with or
    // without a header. The csv crate skips empty lines and reads CRLF line ends.
    let commented = one_file(&format!("{TSV}comment = \"#\"\nterms = [{{ column = 1 }}]"));
    let data = "# a comment\n9000001\tamber\n\n#9000002\tskipped\n9000003\tcinder\r\n";
    let store = load(&commented, &[data]).unwrap();
    assert_eq!(store.terms().collect::<Vec<_>>(), ["amber", "cinder"]);
    // Line numbers count comment and blank lines, and CRLF line ends count once.
    let two_columns = one_file(&format!(
        "{TSV}comment = \"#\"\ncolumns = 2\nterms = [{{ column = 1 }}]"
    ));
    for (bad, line) in [
        ("# a comment\n\n9000001\tamber\textra\n", 3),
        ("9000001\tamber\r\n\r\n# c\r\n9000002\tcinder\textra\r\n", 4),
        ("9000001\tamber\n# c\n9000002\tcinder\textra", 3),
    ] {
        let error = load(&two_columns, &[bad]).unwrap_err();
        assert_eq!(
            error,
            LoadError::Row(Path::new("maps").join("data.txt"), line),
            "{bad:?}"
        );
    }

    let plain = one_file(&format!("{TSV}terms = [{{ column = 1 }}]"));
    let bom_data = "\u{feff}9000001\tamber\n";
    assert_eq!(
        links(&load(&plain, &[bom_data]).unwrap()),
        [link("amber", "9000001", false, &[])]
    );
    let with_header = one_file(
        "delimiter = \"\\t\"\nheader = true\nquoting = false\nid = \"code\"\nterms = [{ column = \"name\" }]",
    );
    let bom_header = "\u{feff}code\tname\n9000001\tamber\n";
    assert_eq!(
        links(&load(&with_header, &[bom_header]).unwrap()),
        [link("amber", "9000001", false, &[])]
    );
}

#[test]
fn invalid_utf8_and_empty_required_fields_give_only_the_line() {
    // R9.7 and R12.2: not UTF-8 is a row error; messages never contain row text.
    let plain = one_file(&format!("{TSV}terms = [{{ column = 1 }}]"));
    let error = load_with(
        &plain,
        &[b"9000001\tquixotrel\n9000002\tq\xFFuixotrel\n"],
        false,
        false,
    )
    .unwrap_err();
    assert_eq!(error, LoadError::Row(Path::new("maps").join("data.txt"), 2));
    let message = error.to_string();
    assert!(
        message.ends_with("invalid or unreadable row at line 2"),
        "{message}"
    );
    assert!(!message.contains("quixotrel"), "{message}");
    // An empty ID or required value.
    let required = one_file(&format!("{TSV}terms = [{{ column = 1 }}]\nrequired = [2]"));
    for data in ["\tquixotrel\tx\n", "9000001\tquixotrel\t\n"] {
        let error = load(&required, &[data]).unwrap_err();
        assert_eq!(error, LoadError::Row(Path::new("maps").join("data.txt"), 1));
        assert!(!error.to_string().contains("quixotrel"));
    }
}

#[test]
fn short_first_reads_preserve_bom_handling() {
    // R9.7 also applies to load_mapping_from: a reader may split the initial BOM.
    for (header, id, term, data) in [
        (false, "0", "1", "C9000001,amber"),
        (true, "\"id\"", "\"term\"", "id,term\nC9000001,amber"),
    ] {
        let mapping = parse(&one_file(&format!(
            "delimiter = \",\"\nheader = {header}\nquoting = true\nid = {id}\nterms = [{{ column = {term} }}]"
        )))
        .unwrap();
        let data = format!("\u{feff}{data}");
        for split in 1..=3 {
            let (first, rest) = data.as_bytes().split_at(split);
            let reader = Box::new(first.chain(rest));
            let store = load_mapping_from(&mapping, vec![reader], false, false).unwrap();
            assert_eq!(links(&store), [link("amber", "C9000001", false, &[])]);
        }
    }
}

#[test]
fn unclosed_quoted_fields_report_the_record_start() {
    // M9a step 6 and R12.2: an open quote at EOF is a row error, including in a header.
    let mapping = one_file(
        "delimiter = \",\"\nheader = false\nquoting = true\ncomment = \"#\"\nid = 0\nterms = [{ column = 1 }]",
    );
    for tail in [
        "\"",
        "\"quixotrel",
        "\"quixotrel\r\ncontinued\n",
        "\"quixotrel\"\"",
    ] {
        let data = format!("C9000001,\"valid\"\r\n\n# ignored \"\nC9000002,{tail}");
        let error = load(&mapping, &[&data]).unwrap_err();
        assert_eq!(error, LoadError::Row(Path::new("maps").join("data.txt"), 4));
    }
    let header = mapping.replace("header = false", "header = true");
    let error = load(&header, &["# ignored\nid,\"quixotrel"]).unwrap_err();
    assert_eq!(error, LoadError::Row(Path::new("maps").join("data.txt"), 2));
    // A literal quote within an unquoted field, an escaped quote and a properly closed
    // multiline field are valid, including when the final record has no terminator.
    for tail in [
        "literal\"quote",
        "\"escaped\"\"\"",
        "\"multi\nline\"",
        "\"\"",
    ] {
        let data = format!("C9000001,{tail}");
        assert!(load(&mapping, &[&data]).is_ok());
    }
}

#[test]
fn preferred_terms() {
    // R9.6: a preferred column, or a flag value in another column; the store keeps the first
    // preferred flag for each (term, concept), in file, row and column order.
    let toml = one_file(&format!(
        "{TSV}terms = [{{ column = 1, preferred = true }}, {{ column = 2 }}, {{ column = 3, preferred_when = {{ column = 4, equals = \"Y\" }} }}]"
    ));
    let data = "9000001\tZélbrook\tZelbrook\tZed\tY\n9000002\tQuorvale\tQuorvale\tQuor\tN\n";
    let store = load(&toml, &[data]).unwrap();
    assert_eq!(
        links(&store),
        [
            link("Quor", "9000002", false, &[]),
            link("Quorvale", "9000002", true, &[]),
            link("Zed", "9000001", true, &[]),
            link("Zelbrook", "9000001", false, &[]),
            link("Ze\u{301}lbrook", "9000001", true, &[]),
        ]
    );
    // Folding makes `Zelbrook` equal to the preferred `Zélbrook`, which came first.
    let data: &[u8] = "9000001\tZélbrook\tZelbrook\tZed\tY\n".as_bytes();
    let store = load_with(&toml, &[data], false, true).unwrap();
    assert_eq!(
        links(&store),
        [
            link("Zed", "9000001", true, &[]),
            link("Zelbrook", "9000001", true, &[])
        ]
    );
}

#[test]
fn empty_terms_and_terms_that_normalize_to_nothing_are_skipped() {
    // Task step 5: empty values and values whose indexed form is empty are skipped; a concept
    // with no terms is left out with its categories.
    let toml = one_file(&format!(
        "{TSV}terms = [{{ column = 1 }}, {{ column = 2 }}]\ncategories = [3]"
    ));
    let data = "9000001\t\u{10ffff}\tOstravel\tP\n9000002\t\u{10ffff}\t\tP\n9000003\t  \t \tP\n";
    let folded = load_with(&toml, &[data.as_bytes()], false, true).unwrap();
    assert_eq!(links(&folded), [link("Ostravel", "9000001", false, &["P"])]);
    let plain = load_with(&toml, &[data.as_bytes()], false, false).unwrap();
    assert_eq!(plain.terms().len(), 2);
}

#[test]
fn categories_with_and_without_a_prefix() {
    // R9.6: categories as they are, or with a fixed prefix (D14 answer 2); empty values are
    // skipped and get no prefix.
    let toml = one_file(&format!(
        "{TSV}terms = [{{ column = 1 }}]\ncategories = [2, {{ column = 3, prefix = \"code:\" }}, 4]"
    ));
    let data =
        "9000001\tSummit\tT\tMT\tMT\n9000002\tValletta\tP\tPPLC\tMT\n9000003\tNowhere\t\t\t\n";
    let store = load(&toml, &[data]).unwrap();
    assert_eq!(
        links(&store),
        [
            link("Nowhere", "9000003", false, &[]),
            link("Summit", "9000001", false, &["MT", "T", "code:MT"]),
            link("Valletta", "9000002", false, &["MT", "P", "code:PPLC"]),
        ]
    );
}

#[test]
fn keep_if_conditions() {
    // R9.6: equals, in, not_in, empty and not empty, compared exactly; all must hold.
    let data =
        "9000001\tArven\tP\tFR\n9000002\tBelq\tP\t\n9000003\tCorro\tA\tUS\n9000004\tDunm\tH\tfr\n";
    let ids = |conditions: &str| -> Vec<String> {
        let toml = one_file(&format!(
            "{TSV}terms = [{{ column = 1 }}]\nkeep_if = [{conditions}]"
        ));
        let mut ids: Vec<String> = links(&load(&toml, &[data]).unwrap())
            .into_iter()
            .map(|(_, id, _, _)| id)
            .collect();
        ids.sort();
        ids
    };
    assert_eq!(ids("{ column = 3, equals = \"FR\" }"), ["9000001"]);
    assert_eq!(
        ids("{ column = 2, in = [\"P\", \"A\"] }"),
        ["9000001", "9000002", "9000003"]
    );
    assert_eq!(
        ids("{ column = 2, not_in = [\"P\"] }"),
        ["9000003", "9000004"]
    );
    assert_eq!(ids("{ column = 3, empty = true }"), ["9000002"]);
    assert_eq!(
        ids("{ column = 3, empty = false }"),
        ["9000001", "9000003", "9000004"]
    );
    assert_eq!(
        ids("{ column = 2, equals = \"P\" }, { column = 3, empty = false }"),
        ["9000001"]
    );
    assert_eq!(ids("{ column = 2, in = [] }"), Vec::<String>::new());
}

#[test]
fn several_files_and_existing_concepts_only() {
    // R9.6: several files feed the same concepts; `existing_concepts_only` adds only to concepts
    // that earlier files gave a term (D14 answer 3, the OMOP synonyms case).
    let toml = "\
        [[file]]\npath = \"concept.tsv\"\ndelimiter = \"\\t\"\nheader = true\nquoting = false\n\
        id = \"concept_id\"\nterms = [{ column = \"concept_name\", preferred = true }]\n\
        categories = [\"domain_id\"]\nkeep_if = [{ column = \"standard_concept\", equals = \"S\" }]\n\
        [[file]]\npath = \"synonym.tsv\"\ndelimiter = \"\\t\"\nheader = true\nquoting = false\n\
        id = \"concept_id\"\nterms = [{ column = \"concept_synonym_name\" }]\nexisting_concepts_only = true\n\
        [[file]]\npath = \"extra.tsv\"\ndelimiter = \",\"\nheader = false\nquoting = true\n\
        id = 0\ncategories = [{ column = 1, prefix = \"x:\" }]\n";
    let concept = "concept_id\tconcept_name\tdomain_id\tstandard_concept\n\
                   9000001\tAmber fever\tCondition\tS\n9000002\tCinder rash\tCondition\t\n";
    let synonym =
        "concept_id\tconcept_synonym_name\n9000001\tAmber pyrexia\n9000002\tCinder eruption\n";
    let extra = "9000001,\"one, two\"\n9000003,orphan\n";
    let store = load(toml, &[concept, synonym, extra]).unwrap();
    assert_eq!(
        links(&store),
        [
            link("Amber fever", "9000001", true, &["Condition", "x:one, two"]),
            link(
                "Amber pyrexia",
                "9000001",
                false,
                &["Condition", "x:one, two"]
            ),
        ]
    );
    // The same synonyms without the flag create the non-standard concept.
    let without = toml.replace("existing_concepts_only = true\n", "");
    assert_eq!(
        load(&without, &[concept, synonym, extra])
            .unwrap()
            .terms()
            .len(),
        3
    );
    // One reader per file.
    let error =
        load_mapping_from(&parse(toml).unwrap(), readers(&[b""]), false, false).unwrap_err();
    assert_eq!(
        error,
        LoadError::Readers {
            expected: 3,
            found: 1
        }
    );
}

#[test]
fn language_is_a_label_only() {
    // Task decision 6: stored in the index header through BuildOptions, never used to filter.
    let toml = format!(
        "language = \"en\"\n{}",
        one_file(&format!("{TSV}terms = [{{ column = 1 }}]"))
    );
    let store = load(&toml, &["9000001\tamber\n"]).unwrap();
    assert_eq!(store.options().language, "en");
    assert_eq!(store.terms().len(), 1);
}

#[test]
fn rrf_mapping_paths_and_label() {
    // Task decision 1: the built-in RRF mapping, also used for RxNorm's RXNCONSO and RXNSTY.
    let mapping = Mapping::rrf(Path::new("RXNCONSO.RRF"), Path::new("RXNSTY.RRF"), "ENG");
    assert_eq!(
        mapping.paths().collect::<Vec<_>>(),
        [Path::new("RXNCONSO.RRF"), Path::new("RXNSTY.RRF")]
    );
    assert_eq!(mapping.language(), "ENG");
}

#[test]
fn a_record_after_a_quoted_line_break_starts_on_the_right_line() {
    // R9.5: with quoting on, a field may hold a line break; the next record's line counts it.
    let quoted = one_file(
        "delimiter = \",\"\nheader = false\nquoting = true\ncolumns = 2\nid = 0\nterms = [{ column = 1 }]",
    );
    let data = "9000001,\"amber\nstone\"\n9000002,cinder,extra\n";
    let error = load(&quoted, &[data]).unwrap_err();
    assert_eq!(error, LoadError::Row(Path::new("maps").join("data.txt"), 3));
}
