//! Index files: round trips against the in-memory path, determinism, swaps, validation.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use mantis_extractor::{
    BuildOptions, CallOptions, ConceptStore, ConceptStoreBuilder, Extractor, INDEX_FORMAT_VERSION,
    IndexError, IndexOptions, MatchOptions, Matcher, Measure, OverlappingCriteria,
    RetrievalAlgorithm, Source, SpanRules, Vocabulary, build_index, build_index_with,
    check_source_name, collect_stopwords, load_rrf, read_index_info, validate_index,
};
use tempfile::tempdir;

const CONSO: &[u8] = include_bytes!("fixtures/synthetic/MRCONSO.RRF");
const STY: &[u8] = include_bytes!("fixtures/synthetic/MRSTY.RRF");

/// The body CRC-32s of one golden vocabulary, built by one index format.
struct Golden {
    format: u32,
    vocabulary: &'static str,
    /// Without filter data.
    body: u32,
    /// With filter data, the default.
    filtered: u32,
}

/// Golden body checksums, one row per index format and golden vocabulary (M13).
///
/// Any change to the body bytes raises the index format, even one old readers would happen to
/// tolerate: add rows for the new format and leave the old rows alone, as a record. See
/// "Changing the index format" in docs/architecture.md. The synthetic row's `body` is the same as
/// before filter data existed (M11).
const GOLDEN: &[Golden] = &[
    Golden {
        format: 0,
        vocabulary: "synthetic",
        body: 0xFB3E_64C5,
        filtered: 0xB5FD_084F,
    },
    Golden {
        format: 0,
        vocabulary: "unicode",
        body: 0x3D98_1145,
        filtered: 0x6EB4_4FC5,
    },
    Golden {
        format: 0,
        vocabulary: "unicode, lowercase",
        body: 0xBBBD_5289,
        filtered: 0xB5C3_7950,
    },
    Golden {
        format: 0,
        vocabulary: "unicode, normalize_unicode",
        body: 0xB211_7F79,
        filtered: 0x6936_A4BB,
    },
    Golden {
        format: 0,
        vocabulary: "unicode, lowercase, normalize_unicode",
        body: 0x5286_0467,
        filtered: 0xB6B5_65F6,
    },
];

/// The fixed header (bytes 0 to 64) of the synthetic vocabulary built with the default settings,
/// one row per index format (M13). The header length, the length of the library version string
/// and the header CRC are zero here, because they change with the library version.
#[rustfmt::skip]
const GOLDEN_HEADER: &[(u32, [u8; 64])] = &[(
    0,
    [
        0x89, b'M', b'A', b'N', b'T', b'I', b'S', b'\n', // magic
        0, 0, 0, 0, // header length (left out)
        0, 0, 0, 0, // library version string length (left out)
        3, 0, 0, 0, // language code length
        0, 0, 0, 0, // source name length
        8, 0, 0, 0, // flags: filter sections present
        0, 0, 0, 0, // header CRC (left out)
        0xD4, 0x1A, 0, 0, 0, 0, 0, 0, // body length
        0x4F, 0x08, 0xFD, 0xB5, // body CRC
        0, 0, 0, 0, // index format
        18, 0, 0, 0, 0, 0, 0, 0, // terms
        17, 0, 0, 0, 0, 0, 0, 0, // concepts
    ],
)];

const WITHOUT_FILTER: IndexOptions = IndexOptions {
    prefix_filter: false,
};

fn fixture(build: BuildOptions) -> ConceptStore {
    load_rrf(CONSO, STY, build).unwrap()
}

/// SplitMix64, so the tests need no dependencies.
struct Rng(u64);

impl Rng {
    fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    fn below(&mut self, n: usize) -> usize {
        (self.next() % n as u64) as usize
    }

    fn pick<'a>(&mut self, items: &[&'a str]) -> &'a str {
        items[self.below(items.len())]
    }
}

const SYLLABLES: &[&str] = &[
    "ab", "ac", "al", "an", "ar", "ba", "be", "ca", "ce", "da", "de", "el", "en", "er", "fa", "ga",
    "ha", "ia", "in", "is", "la", "le", "ma", "me", "na", "ne", "ol", "on", "or", "pa", "ra", "re",
    "sa", "se", "ta", "te", "ul", "va", "xy", "zé", "Ab", "猫",
];
const FILLER: &[&str] = &[
    "the", "of", "and", "no", ",", "(", ")", "-", "with", "2", ".",
];

fn word(rng: &mut Rng) -> String {
    (0..1 + rng.below(3)).map(|_| rng.pick(SYLLABLES)).collect()
}

fn term(rng: &mut Rng) -> String {
    (0..1 + rng.below(3))
        .map(|_| word(rng))
        .collect::<Vec<_>>()
        .join(" ")
}

fn edit(rng: &mut Rng, text: &str) -> String {
    let mut chars: Vec<char> = text.chars().collect();
    let at = rng.below(chars.len() + 1);
    match rng.below(3) {
        0 if at < chars.len() => chars[at] = 'x',
        1 if at < chars.len() => {
            chars.remove(at);
        }
        _ => chars.insert(at, 'e'),
    }
    chars.into_iter().collect()
}

/// A generated vocabulary with synonyms, preferred flags and categories, and texts mixing its
/// terms, edits of them and filler.
fn generated(seed: u64, size: usize, build: BuildOptions) -> (ConceptStore, Vec<String>) {
    let mut rng = Rng(seed);
    let mut builder = ConceptStoreBuilder::new(build);
    let mut terms = Vec::new();
    for i in 0..size {
        let concept = format!("C9{:06}", rng.below(size * 2 / 3 + 1));
        let text = term(&mut rng);
        builder.add_term(&text, &concept, i % 4 == 0);
        for _ in 0..rng.below(3) {
            builder.add_category(&concept, &format!("T9{:02}", rng.below(10)));
        }
        terms.push(text);
    }
    let texts = (0..40)
        .map(|_| {
            (0..1 + rng.below(6))
                .map(|_| match rng.below(4) {
                    0 => rng.pick(FILLER).to_owned(),
                    1 => {
                        let source = rng.below(terms.len());
                        edit(&mut rng, &terms[source])
                    }
                    _ => terms[rng.below(terms.len())].clone(),
                })
                .collect::<Vec<_>>()
                .join(" ")
        })
        .collect();
    (builder.build(), texts)
}

fn fixture_texts() -> Vec<String> {
    let mut texts: Vec<String> = std::str::from_utf8(CONSO)
        .unwrap()
        .lines()
        .map(|row| row.split('|').nth(14).unwrap().to_owned())
        .collect();
    texts.extend(
        [
            "Unfurl amber spindle.",
            "amber spindlx and cinder whorl",
            "no spindle, the spindle of",
            "amber (whorl) spindle; amber-spindle",
            "é猫😀 éé ZVK zzzzy zzzzzx QQQQ",
            "drovex droveb drovea",
            "",
        ]
        .map(str::to_owned),
    );
    texts
}

/// Every option combination the round trip compares.
fn option_grid() -> Vec<MatchOptions> {
    let stopwords = collect_stopwords(["the", "of", "no", "and"]);
    let mut grid = Vec::new();
    for measure in [
        Measure::Jaccard,
        Measure::Dice,
        Measure::Cosine,
        Measure::Overlap,
    ] {
        for threshold in [0.5, 0.7, 1.0] {
            for best_match in [true, false] {
                for ignore_syntax in [false, true] {
                    grid.push(MatchOptions {
                        measure,
                        threshold,
                        best_match,
                        ignore_syntax,
                        overlapping_criteria: if threshold == 0.7 && ignore_syntax {
                            OverlappingCriteria::Length
                        } else {
                            OverlappingCriteria::Score
                        },
                        min_match_length: if ignore_syntax { 2 } else { 3 },
                        span_rules: SpanRules {
                            stopwords: stopwords.clone(),
                            ..Default::default()
                        },
                        ..Default::default()
                    });
                }
            }
        }
    }
    grid.push(MatchOptions {
        accepted_categories: Some(["T901", "T902", "T903"].map(str::to_owned).into()),
        ..Default::default()
    });
    grid
}

/// Compare a matcher with the in-memory path on every text and option set. Returns the number
/// of (text, options) cases and of groups compared.
fn assert_same(memory: &Matcher, opened: &Matcher, texts: &[String]) -> (usize, usize) {
    let (mut cases, mut groups) = (0, 0);
    for options in option_grid() {
        for text in texts {
            let expected = memory.match_text(text, &options).unwrap();
            assert_eq!(
                opened.match_text(text, &options).unwrap(),
                expected,
                "{options:?}"
            );
            cases += 1;
            groups += expected.len();
        }
    }
    (cases, groups)
}

fn data_files(dir: &Path) -> Vec<String> {
    let mut names: Vec<String> = fs::read_dir(dir)
        .unwrap()
        .map(|e| e.unwrap().file_name().into_string().unwrap())
        .filter(|name| name.ends_with(".mantisdata"))
        .collect();
    names.sort();
    names
}

fn body_crc(data_file: &Path) -> u32 {
    let bytes = fs::read(data_file).unwrap();
    let header_len = u32::from_le_bytes(bytes[8..12].try_into().unwrap()) as usize;
    let crc = crc32fast::hash(&bytes[header_len..]);
    assert_eq!(crc.to_le_bytes(), bytes[40..44]);
    crc
}

#[test]
fn opened_index_matches_in_memory_path() {
    // Matching behavior must not change (D4): identical groups, offsets included.
    let dir = tempdir().unwrap();
    let mut cases = 0;
    let mut groups = 0;
    let builds = [
        BuildOptions::default(),
        BuildOptions {
            lowercase: true,
            normalize_unicode: true,
            ..Default::default()
        },
        BuildOptions {
            language: "FRA".into(),
            ..Default::default()
        },
    ];
    for (i, build) in builds.iter().enumerate() {
        let pointer = dir.path().join(format!("fixture{i}.mantis"));
        let info = build_index(&fixture(build.clone()), &pointer, Some("synthetic")).unwrap();
        assert_eq!(&info.build_options, build);
        let memory = Matcher::new(fixture(build.clone())).unwrap();
        for validate in [false, true] {
            let opened = Matcher::open(&pointer, validate).unwrap();
            let (c, g) = assert_same(&memory, &opened, &fixture_texts());
            cases += c;
            groups += g;
        }
        let direct = Matcher::open(&info.data_file, false).unwrap();
        assert_same(&memory, &direct, &fixture_texts());
    }
    for (seed, size) in [(1, 300), (2, 3000), (3, 10_000)] {
        let build = BuildOptions {
            lowercase: seed == 2,
            ..Default::default()
        };
        let (store, texts) = generated(seed, size, build.clone());
        let pointer = dir.path().join(format!("generated{seed}.mantis"));
        build_index(&store, &pointer, None).unwrap();
        let memory = Matcher::new(generated(seed, size, build).0).unwrap();
        let (c, g) = assert_same(&memory, &Matcher::open(&pointer, false).unwrap(), &texts);
        cases += c;
        groups += g;
    }
    println!("round trip: {cases} (text, options) cases, {groups} groups compared");
    assert!(groups > 10_000, "{groups}");
}

#[test]
fn filter_data_changes_no_results() {
    // D13 and M11: the same ordered groups with filter data, without it, and with CPMerge chosen
    // by hand, in memory and from a file.
    let dir = tempdir().unwrap();
    let mut groups = 0;
    for (seed, size) in [(0, 0), (4, 300), (5, 5000)] {
        let vocabulary = || match size {
            0 => (fixture(BuildOptions::default()), fixture_texts()),
            _ => generated(seed, size, BuildOptions::default()),
        };
        let (store, texts) = vocabulary();
        let pointer = dir.path().join(format!("plain{seed}.mantis"));
        let plain = build_index_with(&store, &pointer, None, &WITHOUT_FILTER).unwrap();
        let filtered =
            build_index(&store, &dir.path().join(format!("{seed}.mantis")), None).unwrap();
        assert!(filtered.prefix_filter && !plain.prefix_filter);
        assert!(filtered.file_size > plain.file_size);
        assert_eq!(read_index_info(&pointer).unwrap(), plain);

        let without = Matcher::new_with(vocabulary().0, &WITHOUT_FILTER).unwrap();
        for other in [
            Matcher::new(vocabulary().0).unwrap(),
            Matcher::new(vocabulary().0)
                .unwrap()
                .with_retrieval(RetrievalAlgorithm::CpMerge),
            Matcher::open(&filtered.data_file, false).unwrap(),
            Matcher::open(&pointer, false).unwrap(),
        ] {
            groups += assert_same(&without, &other, &texts).1;
        }
    }
    assert!(groups > 10_000, "{groups}");
}

#[test]
fn filtered_and_plain_indexes_mix_and_reload() {
    // M11: the choice belongs to each index. Sources of both kinds work in one extractor, and a
    // reload can go from one kind to the other.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    let (store, texts) = generated(6, 2000, BuildOptions::default());
    let open = |options: &IndexOptions| {
        build_index_with(&store, &pointer, None, options).unwrap();
    };
    open(&WITHOUT_FILTER);
    let switching = Arc::new(Vocabulary::open(&pointer, false).unwrap());
    let fixed = |options: &IndexOptions| {
        Arc::new(
            Vocabulary::new_with(generated(7, 1000, BuildOptions::default()).0, options).unwrap(),
        )
    };
    let extractor = |second: Arc<Vocabulary>| {
        Extractor::builder()
            .source(Source::new(Arc::clone(&switching)).named("a"))
            .source(Source::new(second).named("b"))
            .build()
            .unwrap()
    };
    let extractors = [WITHOUT_FILTER, IndexOptions::default()].map(|o| extractor(fixed(&o)));
    let run = |extractor: &Extractor| -> Vec<_> {
        texts
            .iter()
            .flat_map(|text| extractor.match_text(text, &CallOptions::default()).unwrap())
            .map(|group| (group.source, group.entries))
            .collect()
    };
    let expected = run(&extractors[0]);
    assert!(expected.iter().any(|g| g.0 == 0) && expected.iter().any(|g| g.0 == 1));
    for options in [IndexOptions::default(), WITHOUT_FILTER] {
        assert_eq!(run(&extractors[1]), expected);
        open(&options);
        assert!(switching.reload().unwrap());
        assert_eq!(
            switching.info().unwrap().prefix_filter,
            options.prefix_filter
        );
        for extractor in &extractors {
            assert_eq!(run(extractor), expected);
        }
    }
}

/// Terms for the golden vocabulary that exercises what normalization and grams depend on
/// (M13): combining marks, precomposed and decomposed; non-Latin scripts; repeated trigrams; case
/// pairs; compatibility characters that NFKD changes; characters `deunicode` folds; titlecase;
/// and surrounding whitespace.
const UNICODE_TERMS: &[(&str, &str)] = &[
    ("Amber spindle", "C9100001"),
    ("amber spindle", "C9100001"),
    ("AMBER SPINDLE", "C9100002"),
    ("café crème", "C9100003"),
    ("cafe\u{301} cre\u{300}me", "C9100003"),
    ("naïve", "C9100004"),
    ("Ελληνικά", "C9100005"),
    ("ελληνικά", "C9100005"),
    ("ΣΟΦΟΣ", "C9100006"),
    ("Москва", "C9100007"),
    ("東京タワー", "C9100008"),
    ("ﬁnance", "C9100009"),
    ("ＡＢＣ", "C9100010"),
    ("Straße", "C9100011"),
    ("İstanbul", "C9100012"),
    ("ǅemal", "C9100013"),
    ("aaaaaaa", "C9100014"),
    ("banana banana", "C9100015"),
    ("  padded term\t", "C9100016"),
    ("🦄 unicorn", "C9100017"),
    ("x\u{0}y", "C9100018"),
];

fn unicode_vocabulary(lowercase: bool, normalize_unicode: bool) -> ConceptStore {
    let mut builder = ConceptStoreBuilder::new(BuildOptions {
        lowercase,
        normalize_unicode,
        ..Default::default()
    });
    for (i, &(term, concept)) in UNICODE_TERMS.iter().enumerate() {
        builder.add_term(term, concept, i % 2 == 0);
        builder.add_category(concept, &format!("T9{:02}", i % 5));
    }
    builder.build()
}

/// Every golden vocabulary, by the name its rows in [`GOLDEN`] use.
fn golden_vocabularies() -> Vec<(&'static str, ConceptStore)> {
    vec![
        ("synthetic", fixture(Default::default())),
        ("unicode", unicode_vocabulary(false, false)),
        ("unicode, lowercase", unicode_vocabulary(true, false)),
        (
            "unicode, normalize_unicode",
            unicode_vocabulary(false, true),
        ),
        (
            "unicode, lowercase, normalize_unicode",
            unicode_vocabulary(true, true),
        ),
    ]
}

#[test]
fn the_body_is_pinned_for_this_index_format() {
    // M13 decision 6: any change to the golden body bytes needs a new index format.
    let dir = tempdir().unwrap();
    let rows: Vec<&Golden> = GOLDEN
        .iter()
        .filter(|row| row.format == INDEX_FORMAT_VERSION)
        .collect();
    let vocabularies = golden_vocabularies();
    assert_eq!(
        rows.len(),
        vocabularies.len(),
        "index format {INDEX_FORMAT_VERSION} needs one GOLDEN row for each golden vocabulary"
    );
    let mut found = Vec::new();
    for (name, store) in &vocabularies {
        let row = rows
            .iter()
            .find(|row| row.vocabulary == *name)
            .unwrap_or_else(|| panic!("no GOLDEN row for {name}"));
        let crc = |options: &IndexOptions, file: &str| {
            body_crc(
                &build_index_with(store, &dir.path().join(file), None, options)
                    .unwrap()
                    .data_file,
            )
        };
        let file = name.replace([',', ' '], "_");
        let (body, filtered) = (
            crc(&WITHOUT_FILTER, &format!("{file}.plain.mantis")),
            crc(&IndexOptions::default(), &format!("{file}.mantis")),
        );
        let changed = (body, filtered) != (row.body, row.filtered);
        found.push((
            changed,
            format!("{name}: body {body:#010X}, filtered {filtered:#010X}"),
        ));
    }
    if found.iter().any(|(changed, _)| *changed) {
        let lines: Vec<String> = found
            .iter()
            .map(|(changed, line)| format!("{}{line}", if *changed { "changed: " } else { "" }))
            .collect();
        panic!(
            "the index body changed. Any change to the body bytes needs a new index format: \
             raise INDEX_FORMAT_VERSION and add GOLDEN rows for it, and don't edit the rows of \
             index format {INDEX_FORMAT_VERSION} (see \"Changing the index format\" in \
             docs/architecture.md). Found:\n{}",
            lines.join("\n")
        );
    }
}

#[test]
fn the_fixed_header_is_pinned_for_this_index_format() {
    // M13: a change to the header layout also needs a new index format. The fields that follow
    // the library version string are checked against it instead.
    let dir = tempdir().unwrap();
    let data_file = build_index(
        &fixture(Default::default()),
        &dir.path().join("vocab.mantis"),
        None,
    )
    .unwrap()
    .data_file;
    let bytes = fs::read(data_file).unwrap();
    let mut fixed: [u8; 64] = bytes[..64].try_into().unwrap();
    let field = |at: usize| u32::from_le_bytes(fixed[at..at + 4].try_into().unwrap());
    let strings = mantis_extractor::VERSION.len() + "ENG".len();
    assert_eq!(field(12) as usize, mantis_extractor::VERSION.len());
    assert_eq!(field(8) as usize, (64 + strings).next_multiple_of(8));
    assert_eq!(field(44), INDEX_FORMAT_VERSION);
    for at in [8, 12, 28] {
        fixed[at..at + 4].fill(0);
    }
    let golden = GOLDEN_HEADER
        .iter()
        .find(|(format, _)| *format == INDEX_FORMAT_VERSION)
        .map(|(_, header)| header)
        .expect("no GOLDEN_HEADER row for this index format");
    assert_eq!(
        &fixed, golden,
        "the fixed header changed: a header layout change needs a new index format; add a \
         GOLDEN_HEADER row for it (see \"Changing the index format\" in docs/architecture.md)"
    );
}

#[test]
fn builds_are_deterministic() {
    // R8.6 and D4: the same input gives the same bytes.
    let dir = tempdir().unwrap();
    let first = build_index(
        &fixture(Default::default()),
        &dir.path().join("a.mantis"),
        None,
    )
    .unwrap()
    .data_file;
    let second = build_index(
        &fixture(Default::default()),
        &dir.path().join("b.mantis"),
        None,
    )
    .unwrap()
    .data_file;
    assert_eq!(fs::read(&first).unwrap(), fs::read(&second).unwrap());
    let (store, _) = generated(5, 2000, Default::default());
    let third = build_index(&store, &dir.path().join("c.mantis"), Some("x")).unwrap();
    let fourth = build_index(&store, &dir.path().join("c.mantis"), Some("x")).unwrap();
    assert_ne!(third.data_file, fourth.data_file);
    assert_eq!(
        fs::read(&third.data_file).unwrap(),
        fs::read(&fourth.data_file).unwrap()
    );
    let plain = build_index_with(
        &fixture(Default::default()),
        &dir.path().join("d.mantis"),
        None,
        &WITHOUT_FILTER,
    )
    .unwrap();
    assert!(!plain.prefix_filter);
    assert_ne!(body_crc(&plain.data_file), body_crc(&first));
}

/// The committed index of index format 0, built once by mantis-extractor 0.0.3 before M13 and
/// never regenerated (its README says how).
fn format_0_fixture() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/index-format-0/index.mantis")
}

#[test]
fn the_committed_format_0_index_opens_and_matches() {
    // M13: an index a user already has, built by an earlier library, opens without a rebuild
    // and gives the same matches as the in-memory path. Its bytes come from the past, so this
    // checks the reader, as the golden rows check the writer.
    let pointer = format_0_fixture();
    let info = read_index_info(&pointer).unwrap();
    assert_eq!(info.format_version, 0);
    assert_eq!(info.library_version, "0.0.3");
    assert_eq!(info.source_name.as_deref(), Some("synthetic"));
    assert_eq!(info.build_options, BuildOptions::default());
    assert!(info.prefix_filter);
    assert_eq!(info.term_count, 18);
    assert_eq!(info.concept_count, 17);
    assert!(info.file_size < 8 * 1024, "{}", info.file_size);
    assert_eq!(info.checksum, body_crc(&info.data_file));

    let memory = Matcher::new(fixture(Default::default())).unwrap();
    for validate in [false, true] {
        let opened = Matcher::open(&pointer, validate).unwrap();
        // Reference §§1–3: exact synonyms of two concepts, then a near match at 0.7.
        let groups = opened
            .match_text("an amber spindle", &MatchOptions::default())
            .unwrap();
        let mut ids: Vec<&str> = groups[0].iter().map(|m| m.concept_id.as_str()).collect();
        ids.sort_unstable();
        assert_eq!(ids, ["C9000001", "C9000002"]);
        let near = MatchOptions {
            threshold: 0.7,
            ..Default::default()
        };
        let groups = opened.match_text("cinder whorls", &near).unwrap();
        assert_eq!(groups[0][0].concept_id, "C9000001");
        assert_same(&memory, &opened, &fixture_texts());
    }
    // A full check of the committed file passes too.
    let checked = validate_index(&info.data_file, None).unwrap();
    assert_eq!(checked, read_index_info(&info.data_file).unwrap());
}

#[test]
fn a_build_now_matches_the_committed_format_0_index() {
    // M13: a file built now differs from one built before M13 only in the library version
    // string, so the committed file's body equals a fresh build's.
    let committed = fs::read(read_index_info(&format_0_fixture()).unwrap().data_file).unwrap();
    let dir = tempdir().unwrap();
    let fresh = build_index(
        &fixture(Default::default()),
        &dir.path().join("vocab.mantis"),
        Some("synthetic"),
    )
    .unwrap();
    let fresh = fs::read(fresh.data_file).unwrap();
    let header_len = |bytes: &[u8]| u32::from_le_bytes(bytes[8..12].try_into().unwrap()) as usize;
    assert_eq!(
        committed[header_len(&committed)..],
        fresh[header_len(&fresh)..]
    );
    if mantis_extractor::VERSION == "0.0.3" {
        assert_eq!(committed, fresh);
    }
}

#[test]
fn info_reads_the_header() {
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    let build = BuildOptions {
        lowercase: true,
        ..Default::default()
    };
    let built = build_index(&fixture(build.clone()), &pointer, Some("synthetic")).unwrap();
    let info = read_index_info(&pointer).unwrap();
    assert_eq!(info, built);
    assert_eq!(info.library_version, mantis_extractor::VERSION);
    assert_eq!(info.format_version, INDEX_FORMAT_VERSION);
    assert_eq!(info.build_options, build);
    assert_eq!(info.source_name.as_deref(), Some("synthetic"));
    let store = fixture(build);
    assert_eq!(info.term_count, store.terms().len() as u64);
    assert!(info.concept_count > 10);
    assert_eq!(info.file_size, fs::metadata(&info.data_file).unwrap().len());
    assert_eq!(read_index_info(&info.data_file).unwrap(), info);
}

fn tiny(concept: &str) -> ConceptStore {
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    builder.add_term("amber spindle", concept, true);
    builder.add_category(concept, "T901");
    builder.build()
}

fn concept_found(matcher: &Matcher) -> String {
    let groups = matcher
        .match_text("an amber spindle", &MatchOptions::default())
        .unwrap();
    groups[0][0].concept_id.clone()
}

#[test]
fn rebuild_swaps_and_reload_picks_it_up() {
    // R2.11 and D4 policy 3: open readers keep the old build until they reload.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    fs::write(dir.path().join("vocab.mantis.notes.mantisdata"), "not ours").unwrap();
    fs::write(
        dir.path().join("other.mantis.0000000000000001.mantisdata"),
        "not ours",
    )
    .unwrap();
    let v1 = build_index(&tiny("C9000001"), &pointer, None).unwrap();
    let first = Matcher::open(&pointer, false).unwrap();
    assert_eq!(concept_found(&first), "C9000001");
    assert!(!first.reload().unwrap());

    let v2 = build_index(&tiny("C9000002"), &pointer, None).unwrap();
    assert_eq!(concept_found(&first), "C9000001");
    assert_eq!(
        concept_found(&Matcher::open(&pointer, false).unwrap()),
        "C9000002"
    );

    // Readers on other threads see one build or the other, never an error.
    std::thread::scope(|scope| {
        let workers: Vec<_> = (0..4)
            .map(|_| scope.spawn(|| (0..200).map(|_| concept_found(&first)).collect::<Vec<_>>()))
            .collect();
        assert!(first.reload().unwrap());
        for worker in workers {
            for id in worker.join().unwrap() {
                assert!(id == "C9000001" || id == "C9000002", "{id}");
            }
        }
    });
    assert_eq!(concept_found(&first), "C9000002");
    assert!(!first.reload().unwrap());

    // Both data files stay after the second build: v1 is the one v2 replaced.
    let name = |info: &mantis_extractor::IndexInfo| {
        info.data_file
            .file_name()
            .unwrap()
            .to_str()
            .unwrap()
            .to_owned()
    };
    let mut expected = vec![
        name(&v1),
        name(&v2),
        "other.mantis.0000000000000001.mantisdata".to_owned(),
        "vocab.mantis.notes.mantisdata".to_owned(),
    ];
    expected.sort();
    assert_eq!(data_files(dir.path()), expected);

    // The third build removes v1, keeps v2 (replaced) and files that aren't this pointer's.
    let v3 = build_index(&tiny("C9000003"), &pointer, None).unwrap();
    assert!(first.reload().unwrap());
    assert_eq!(concept_found(&first), "C9000003");
    let mut expected = vec![
        name(&v2),
        name(&v3),
        "other.mantis.0000000000000001.mantisdata".to_owned(),
        "vocab.mantis.notes.mantisdata".to_owned(),
    ];
    expected.sort();
    assert_eq!(data_files(dir.path()), expected);

    // In-memory matchers and matchers opened from a data file have nothing to reload.
    assert!(!Matcher::new(tiny("C9000004")).unwrap().reload().unwrap());
    let direct = Matcher::open(&v3.data_file, false).unwrap();
    build_index(&tiny("C9000005"), &pointer, None).unwrap();
    assert!(!direct.reload().unwrap());
    assert_eq!(concept_found(&direct), "C9000003");
}

#[test]
fn builds_never_replace_other_files() {
    let dir = tempdir().unwrap();
    let vocabulary = dir.path().join("MRCONSO.RRF");
    fs::write(&vocabulary, CONSO).unwrap();
    let error = build_index(&tiny("C9000001"), &vocabulary, None).unwrap_err();
    assert!(matches!(error, IndexError::NotPointer { .. }), "{error}");
    assert!(error.is_io());
    assert!(error.to_string().contains("MRCONSO.RRF"));
    assert_eq!(fs::read(&vocabulary).unwrap(), CONSO);

    let pointer = dir.path().join("vocab.mantis");
    let info = build_index(&tiny("C9000001"), &pointer, None).unwrap();
    let error = build_index(&tiny("C9000002"), &info.data_file, None).unwrap_err();
    assert!(matches!(error, IndexError::NotPointer { .. }), "{error}");
    let error = build_index(&tiny("C9000002"), dir.path(), None).unwrap_err();
    assert!(error.is_io(), "{error}");
    assert_eq!(data_files(dir.path()).len(), 1);

    // A malformed pointer file of ours may be replaced.
    fs::write(&pointer, "mantis-extractor index pointer 1\ngarbage\n").unwrap();
    build_index(&tiny("C9000002"), &pointer, None).unwrap();
    assert_eq!(
        concept_found(&Matcher::open(&pointer, false).unwrap()),
        "C9000002"
    );
}

fn flip_body_byte(path: &Path) {
    let mut bytes = fs::read(path).unwrap();
    let at = bytes.len() - 3;
    bytes[at] ^= 0x5A;
    fs::write(path, bytes).unwrap();
}

#[test]
fn validate_once_then_trust() {
    // D4 policy 1: a matching record means a trusted open; anything else is checked in full.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    let built = build_index(&fixture(Default::default()), &pointer, Some("s")).unwrap();
    let pointer_text = fs::read_to_string(&pointer).unwrap();
    assert!(pointer_text.contains("\nsize ") && pointer_text.contains("\ncrc32 "));
    assert_eq!(validate_index(&pointer, None).unwrap(), built);
    assert_eq!(fs::read_to_string(&pointer).unwrap(), pointer_text);

    // A copied or downloaded data file: validate it once, with a pointer to record it.
    let copies = dir.path().join("copies");
    fs::create_dir(&copies).unwrap();
    let copy = copies.join("downloaded.mantisdata");
    fs::copy(&built.data_file, &copy).unwrap();
    let copy_pointer = copies.join("downloaded.mantis");
    let info = validate_index(&copy, Some(&copy_pointer)).unwrap();
    assert_eq!(info.data_file, copy);
    assert!(
        fs::read_to_string(&copy_pointer)
            .unwrap()
            .contains("\ndata downloaded.mantisdata\n")
    );
    let memory = Matcher::new(fixture(Default::default())).unwrap();
    assert_same(
        &memory,
        &Matcher::open(&copy_pointer, false).unwrap(),
        &fixture_texts()[..5],
    );

    // A pointer in another folder names the data file by absolute path.
    let elsewhere = dir.path().join("elsewhere.mantis");
    validate_index(&copy, Some(&elsewhere)).unwrap();
    Matcher::open(&elsewhere, false).unwrap();

    // Damage the copy behind the record's back. Trusted opens still work (every read is
    // bounds-checked); anything that checks in full fails.
    flip_body_byte(&copy);
    Matcher::open(&copy_pointer, false).unwrap();
    for error in [
        Matcher::open(&copy_pointer, true).err().unwrap(),
        Matcher::open(&copy, false).err().unwrap(),
        validate_index(&copy_pointer, None).unwrap_err(),
    ] {
        assert!(matches!(error, IndexError::Damaged { .. }), "{error}");
        assert!(!error.is_io());
        assert!(
            error.to_string().contains("downloaded.mantisdata"),
            "{error}"
        );
    }

    // A pointer without a record is checked in full on every open, until validated.
    let hand_written = copies.join("hand.mantis");
    fs::write(
        &hand_written,
        "mantis-extractor index pointer 1\ndata downloaded.mantisdata\n",
    )
    .unwrap();
    assert!(Matcher::open(&hand_written, false).is_err());
    fs::copy(&built.data_file, &copy).unwrap();
    Matcher::open(&hand_written, false).unwrap();
    validate_index(&hand_written, None).unwrap();
    assert!(
        fs::read_to_string(&hand_written)
            .unwrap()
            .contains("\ncrc32 ")
    );
}

#[test]
fn errors_name_files_and_never_vocabulary() {
    let dir = tempdir().unwrap();
    let missing = dir.path().join("missing.mantis");
    let error = Matcher::open(&missing, false).err().unwrap();
    assert!(error.is_io() && error.to_string().contains("missing.mantis"));
    let text = dir.path().join("notes.txt");
    fs::write(&text, "private vocabulary term").unwrap();
    let error = Matcher::open(&text, false).err().unwrap();
    assert!(matches!(error, IndexError::NotIndex { .. }), "{error}");
    // The whole planted text, not one word: macOS temp paths start with /private.
    assert!(!error.to_string().contains("private vocabulary term"));
    let empty = dir.path().join("empty.mantisdata");
    fs::write(&empty, "").unwrap();
    assert!(Matcher::open(&empty, false).is_err());

    // A pointer whose data file is gone.
    let pointer = dir.path().join("vocab.mantis");
    let info = build_index(&fixture(Default::default()), &pointer, None).unwrap();
    let error = validate_index(&pointer, Some(&text)).unwrap_err();
    assert!(matches!(error, IndexError::NotPointer { .. }), "{error}");
    fs::remove_file(&info.data_file).unwrap();
    let error = Matcher::open(&pointer, false).err().unwrap();
    assert!(error.is_io(), "{error}");
    assert!(
        error
            .to_string()
            .contains(info.data_file.file_name().unwrap().to_str().unwrap())
    );
}

#[test]
fn sources_and_paths_can_be_anywhere() {
    // Relative pointer paths resolve against the pointer's folder.
    let dir = tempdir().unwrap();
    let nested: PathBuf = dir.path().join("a b").join("é");
    fs::create_dir_all(&nested).unwrap();
    let pointer = nested.join("index with spaces.mantis");
    build_index(&tiny("C9000001"), &pointer, None).unwrap();
    let opened = Matcher::open(&pointer, false).unwrap();
    assert_eq!(concept_found(&opened), "C9000001");
}

#[test]
fn builds_store_only_valid_source_names() {
    // Review of M5, finding 1: an index stores only a name an extractor accepts (A-Z, a-z,
    // 0-9, '_', '-', '.'), and a build with any other name writes nothing.
    let dir = tempfile::tempdir().unwrap();
    let pointer = dir.path().join("vocab.mantis");
    for bad in ["", "UMLS 2025AA", "umls:2025", "é", "a/b"] {
        let error =
            build_index(&fixture(BuildOptions::default()), &pointer, Some(bad)).unwrap_err();
        assert!(
            matches!(&error, IndexError::SourceName { name } if name == bad),
            "{error}"
        );
        assert!(!error.is_io());
        assert!(check_source_name(bad).is_err());
        assert_eq!(
            fs::read_dir(dir.path()).unwrap().count(),
            0,
            "{bad:?} wrote a file"
        );
    }
    for good in ["umls", "UMLS_2025AA", "geo-names.v1", "9"] {
        assert!(check_source_name(good).is_ok());
        let info = build_index(&fixture(BuildOptions::default()), &pointer, Some(good)).unwrap();
        assert_eq!(info.source_name.as_deref(), Some(good));
    }
}
