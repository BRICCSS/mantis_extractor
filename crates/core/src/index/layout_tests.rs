//! Damaged and hostile files (D4 policy 2), ported from M4a's robustness cases. Every case runs
//! in this process: an open or read that panicked would fail the test.

use super::*;
use crate::matcher::Matcher;
use crate::retrieve::retrieve_ids;
use crate::{ConceptStoreBuilder, MatchGroup, MatchOptions, Measure};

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
}

const SYLLABLES: &[&str] = &[
    "ab", "ac", "al", "an", "ar", "ba", "be", "ca", "ce", "da", "de", "el", "en", "er", "fa", "ga",
    "ha", "ia", "in", "is", "la", "le", "ma", "me", "na", "ne", "ol", "on", "or", "pa", "ra", "re",
    "sa", "se", "ta", "te", "ul", "va", "xy", "zé",
];

fn word(rng: &mut Rng) -> String {
    (0..1 + rng.below(3))
        .map(|_| SYLLABLES[rng.below(SYLLABLES.len())])
        .collect()
}

fn term(rng: &mut Rng) -> String {
    (0..1 + rng.below(3))
        .map(|_| word(rng))
        .collect::<Vec<_>>()
        .join(" ")
}

/// A vocabulary with synonyms, preferred flags and categories, and texts that hit it.
fn vocabulary(seed: u64, terms: usize) -> (ConceptStore, Vec<String>) {
    let mut rng = Rng(seed);
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    let mut vocabulary = Vec::new();
    for i in 0..terms {
        let concept = format!("C9{:06}", rng.below(terms * 2 / 3 + 1));
        let text = term(&mut rng);
        builder.add_term(&text, &concept, i % 3 == 0);
        builder.add_category(&concept, &format!("T9{:02}", rng.below(12)));
        vocabulary.push(text);
    }
    let texts = (0..40)
        .map(|i| {
            let a = &vocabulary[rng.below(vocabulary.len())];
            let b = &vocabulary[rng.below(vocabulary.len())];
            match i % 3 {
                0 => a.clone(),
                1 => format!("{a}x and {b}"),
                _ => format!("the {a}, {b} or {}", word(&mut rng)),
            }
        })
        .collect();
    (builder.build(), texts)
}

fn options() -> Vec<MatchOptions> {
    let mut all = Vec::new();
    for (measure, threshold) in [
        (Measure::Jaccard, 0.7),
        (Measure::Dice, 0.5),
        (Measure::Cosine, 0.9),
        (Measure::Overlap, 0.6),
    ] {
        for best_match in [true, false] {
            all.push(MatchOptions {
                measure,
                threshold,
                best_match,
                ..Default::default()
            });
        }
    }
    all
}

/// Everything a reader can return for an index: match results and a walk over every term,
/// link, concept and category. An error from any read is a result too.
#[derive(Debug, PartialEq)]
enum Outcome {
    Read(Vec<Vec<MatchGroup>>, Vec<String>),
    Error,
}

fn read_all(index: Index, texts: &[String]) -> Outcome {
    let mut walk = Vec::new();
    let mut failed = false;
    for id in 0..index.term_count() + 2 {
        let mut entry = match index.term(id) {
            Ok(term) => term.to_owned(),
            Err(Damaged) => {
                failed |= id < index.term_count();
                continue;
            }
        };
        match index.links(id) {
            Ok(links) => {
                for link in links.iter() {
                    let Ok((concept, preferred)) = unpack_link(link) else {
                        failed = true;
                        continue;
                    };
                    let concept_id = index.concept(concept).unwrap_or("?");
                    entry.push_str(&format!("|{concept_id}:{preferred}"));
                    if let Ok(categories) = index.categories(concept) {
                        for category in categories.iter() {
                            entry.push_str(index.category_name(category).unwrap_or("?"));
                        }
                    }
                }
            }
            Err(Damaged) => failed = true,
        }
        walk.push(entry);
    }
    for query in texts.iter().take(10) {
        for measure in [
            Measure::Jaccard,
            Measure::Dice,
            Measure::Cosine,
            Measure::Overlap,
        ] {
            for threshold in [0.0, 0.5, 0.8, 1.0] {
                failed |= retrieve_ids(&index, query, measure, threshold).is_err();
            }
        }
    }
    let matcher = Matcher::from_index(index);
    let mut results = Vec::new();
    for options in options() {
        let mut per_text = Vec::new();
        for text in texts {
            match matcher.match_text(text, &options) {
                Ok(groups) => per_text.extend(groups),
                Err(_) => failed = true,
            }
        }
        results.push(per_text);
    }
    if failed {
        Outcome::Error
    } else {
        Outcome::Read(results, walk)
    }
}

/// Recompute both checksums after an edit, as a crafted file would.
fn reseal(file: &mut [u8]) {
    let Ok((header_len, _)) = header_lengths(file) else {
        return;
    };
    let body_crc = crc32fast::hash(&file[header_len..]);
    file[40..44].copy_from_slice(&body_crc.to_le_bytes());
    let crc = header_crc(&file[..header_len]);
    file[HEADER_CRC_AT..HEADER_CRC_AT + 4].copy_from_slice(&crc.to_le_bytes());
}

/// Absolute byte range of a section in a clean file.
fn section(file: &[u8], index: usize) -> Range<usize> {
    let (header_len, _) = header_lengths(file).unwrap();
    let body = &file[header_len..];
    let offset = le_u64(body, 1 + 2 * index).unwrap() as usize;
    let len = le_u64(body, 2 + 2 * index).unwrap() as usize;
    header_len + offset..header_len + offset + len
}

fn set_u32(file: &mut [u8], at: usize, value: u32) {
    file[at..at + 4].copy_from_slice(&value.to_le_bytes());
}

fn set_u64(file: &mut [u8], at: usize, value: u64) {
    file[at..at + 8].copy_from_slice(&value.to_le_bytes());
}

struct Case {
    name: String,
    bytes: Vec<u8>,
    /// Damaged without a valid checksum, or structurally invalid: full validation must fail.
    must_fail_validation: bool,
}

fn cases(clean: &[u8], store: &ConceptStore, floor: Option<f64>) -> Vec<Case> {
    let mut cases = Vec::new();
    let mut add = |name: String, bytes: Vec<u8>, must_fail_validation| {
        cases.push(Case {
            name,
            bytes,
            must_fail_validation,
        })
    };
    add("empty file".into(), Vec::new(), true);
    add(
        "truncated to half".into(),
        clean[..clean.len() / 2].to_vec(),
        true,
    );
    add("truncated to 64 bytes".into(), clean[..64].to_vec(), true);
    add(
        "truncated by one byte".into(),
        clean[..clean.len() - 1].to_vec(),
        true,
    );
    let mut longer = clean.to_vec();
    longer.push(0);
    add("one trailing byte".into(), longer, true);
    for at in [0, 8, 12, 20, 24, 28, 33, 40, 48, 56, 64] {
        let mut bytes = clean.to_vec();
        bytes[at] ^= 0x5A;
        add(format!("header byte {at} flipped"), bytes, true);
    }
    let other = write_index(
        &Parts::from_store(store).unwrap(),
        store.options(),
        Some("synthetic"),
        "9.9.9",
        floor,
    )
    .unwrap();
    add("wrong version".into(), other, true);

    let (header_len, _) = header_lengths(clean).unwrap();
    let mut rng = Rng(clean.len() as u64);
    let positions: Vec<usize> = (0..32)
        .map(|_| header_len + rng.below(clean.len() - header_len))
        .collect();
    for (k, &at) in positions.iter().enumerate() {
        let mut bytes = clean.to_vec();
        bytes[at] ^= 0x5A;
        add(format!("body flip #{}", k + 1), bytes.clone(), true);
        reseal(&mut bytes);
        add(
            format!("hostile: body flip #{} resealed", k + 1),
            bytes,
            false,
        );
    }

    // Crafted structural errors with valid checksums.
    let mut crafted = |name: &str, edit: &dyn Fn(&mut Vec<u8>)| {
        let mut bytes = clean.to_vec();
        edit(&mut bytes);
        reseal(&mut bytes);
        add(format!("hostile: {name}"), bytes, true);
    };
    crafted("section length past the end", &|b| {
        let at = header_len + 8 + POSTINGS * 16 + 8;
        set_u64(b, at, u64::MAX / 4);
    });
    crafted("section offset unaligned", &|b| {
        let at = header_len + 8 + TERM_BYTES * 16;
        let offset = le_u64(&b[header_len..], 1 + 2 * TERM_BYTES).unwrap();
        set_u64(b, at, offset + 1);
    });
    crafted("section count", &|b| set_u64(b, header_len, 17));
    crafted("posting offset past the end", &|b| {
        let end = section(b, POSTING_OFFSETS).end;
        set_u64(b, end - 8, 0xFFFF_FFF0);
    });
    crafted("posting offset decreasing", &|b| {
        let start = section(b, POSTING_OFFSETS).start;
        set_u64(b, start + 8, u64::MAX);
    });
    crafted("posting ID out of range", &|b| {
        let start = section(b, POSTINGS).start;
        set_u32(b, start, u32::MAX);
    });
    crafted("posting list out of order", &|b| {
        let range = section(b, POSTINGS);
        let first = le_u32(&b[range.clone()], 0).unwrap();
        set_u32(b, range.start + 4, first);
    });
    crafted("term offset past the end", &|b| {
        let start = section(b, TERM_OFFSETS).start;
        set_u64(b, start + 16, 0x7FFF_FFFF);
    });
    crafted("term text not UTF-8", &|b| {
        let start = section(b, TERM_BYTES).start;
        b[start] = 0xFF;
    });
    crafted("link to a missing concept", &|b| {
        let start = section(b, LINKS).start;
        set_u32(b, start, u32::MAX);
    });
    crafted("category ID out of range", &|b| {
        let start = section(b, CATEGORIES).start;
        set_u32(b, start, u32::MAX);
    });
    crafted("grams out of order", &|b| {
        // Swap the first two adjacent grams of equal length.
        let offsets = section(b, GRAM_OFFSETS);
        let blob = section(b, GRAM_BYTES).start;
        let at = |i| le_u64(&b[offsets.clone()], i).unwrap() as usize;
        let i = (0..)
            .find(|&i| at(i + 1) - at(i) == at(i + 2) - at(i + 1))
            .unwrap();
        let (x, y, z) = (blob + at(i), blob + at(i + 1), blob + at(i + 2));
        let first = b[x..y].to_vec();
        b.copy_within(y..z, x);
        b[x + (z - y)..z].copy_from_slice(&first);
    });
    crafted("run start past the postings", &|b| {
        let start = section(b, RUN_STARTS).start;
        set_u64(b, start + 8, u64::MAX);
    });
    crafted("run sizes out of order", &|b| {
        let start = section(b, RUN_SIZES).start;
        set_u32(b, start, u32::MAX);
    });
    crafted("size table out of order", &|b| {
        let start = section(b, SIZES).start;
        set_u32(b, start, u32::MAX);
    });
    crafted("term count in the header", &|b| set_u64(b, 48, 1 << 40));
    crafted("body length in the header", &|b| set_u64(b, 32, 8));
    crafted("filter flag without its sections, or the reverse", &|b| {
        b[24] ^= HAS_FILTER as u8;
    });
    if floor.is_none() {
        return cases;
    }
    // Filter data that can be read but disagrees with the index, or points out of bounds.
    let first = |b: &[u8], s: usize| section(b, s).start;
    crafted("filter section length", &|b| {
        let at = header_len + 8 + FILTER_POSITIONS * 16 + 8;
        let len = le_u64(&b[header_len..], 2 + 2 * FILTER_POSITIONS).unwrap();
        set_u64(b, at, len - 2);
    });
    for (name, s) in [
        ("rank", FILTER_RANKS),
        ("run size", FILTER_RUN_SIZES),
        ("posting", FILTER_POSTINGS),
        ("overlap", FILTER_OVERLAPS),
    ] {
        crafted(&format!("filter {name} too large"), &|b| {
            let at = first(b, s);
            set_u32(b, at, u32::MAX);
        });
        crafted(&format!("filter {name} off by one"), &|b| {
            let value = le_u32(&b[section(b, s)], 0).unwrap();
            let at = first(b, s);
            set_u32(b, at, value + 1);
        });
    }
    for (name, s) in [
        ("run offset", FILTER_RUN_OFFSETS),
        ("run start", FILTER_RUN_STARTS),
    ] {
        for value in [0, 2, u64::MAX / 8, u64::MAX] {
            crafted(&format!("filter {name} of {value}"), &|b| {
                let at = first(b, s) + 8;
                // The second run offset or start is 1 or more. Make sure this changes it.
                let old = le_u64(&b[section(b, s)], 1).unwrap();
                set_u64(b, at, if old == value { value + 1 } else { value });
            });
        }
        crafted(&format!("last filter {name}"), &|b| {
            let end = section(b, s).end;
            set_u64(b, end - 8, u64::MAX / 16);
        });
    }
    crafted("two filter ranks swapped", &|b| {
        let range = section(b, FILTER_RANKS);
        let (x, y) = (le_u32(&b[range.clone()], 0), le_u32(&b[range.clone()], 1));
        set_u32(b, range.start, y.unwrap());
        set_u32(b, range.start + 4, x.unwrap());
    });
    crafted("filter position", &|b| {
        let at = first(b, FILTER_POSITIONS);
        b[at] ^= 1;
    });
    crafted("filter signature bit", &|b| {
        let at = first(b, FILTER_SIGNATURES);
        b[at] ^= 1;
    });
    crafted("filter signature of zero", &|b| {
        let at = first(b, FILTER_SIGNATURES);
        set_u64(b, at, 0);
    });
    for floor in [0.0, -1.0, 0.69, 0.9, 1.5, f64::NAN, f64::INFINITY] {
        crafted(&format!("filter floor of {floor}"), &|b| {
            let at = first(b, FILTER_FLOOR);
            set_u64(b, at, floor.to_bits());
        });
    }
    cases
}

#[test]
fn damaged_and_hostile_files_never_panic() {
    check_damaged_files(None);
}

#[test]
fn damaged_and_hostile_files_with_filter_data_never_panic() {
    check_damaged_files(Some(filter::FLOOR));
}

fn check_damaged_files(floor: Option<f64>) {
    // D4 policy 2: errors for every damaged file under validation; no panic in either mode.
    let (store, texts) = vocabulary(7, 2000);
    let clean = write_index(
        &Parts::from_store(&store).unwrap(),
        store.options(),
        Some("synthetic"),
        VERSION,
        floor,
    )
    .unwrap();
    let expected = read_all(Index::from_written(clean.clone()).unwrap(), &texts);
    let Outcome::Read(results, _) = &expected else {
        panic!("the clean index failed to read");
    };
    assert!(results.iter().all(|r| !r.is_empty()));

    let mut tally = BTreeMap::<(&str, &str, &str), usize>::new();
    for case in cases(&clean, &store, floor) {
        let opened = Index::open(Bytes::Owned(case.bytes.clone()));
        let validated = opened
            .as_ref()
            .map_err(Clone::clone)
            .and_then(|index| index.validate());
        if case.must_fail_validation {
            assert!(validated.is_err(), "{} passed validation", case.name);
        }
        let kind = if case.name.starts_with("hostile") {
            "hostile"
        } else {
            "damaged"
        };
        let validate = match validated {
            Err(_) => "error",
            Ok(()) => match read_all(Index::open(Bytes::Owned(case.bytes)).unwrap(), &texts) {
                outcome if outcome == expected => "same",
                Outcome::Error => "read error",
                Outcome::Read(..) => "wrong",
            },
        };
        let trust = match opened {
            Err(_) => "error",
            Ok(index) => match read_all(index, &texts) {
                outcome if outcome == expected => "same",
                Outcome::Error => "read error",
                Outcome::Read(..) => "wrong",
            },
        };
        *tally.entry((kind, "validate", validate)).or_default() += 1;
        *tally.entry((kind, "trust", trust)).or_default() += 1;
    }
    println!("robustness outcomes: {tally:?}");
}

#[test]
fn an_unreadable_gram_is_an_error_when_matching() {
    // D4 policy 2: a trusted open reads the grams without validating them. A gram it can't read
    // makes every lookup an error, not a silent miss.
    let (store, texts) = vocabulary(5, 200);
    let parts = Parts::from_store(&store).unwrap();
    let clean = write_index(&parts, store.options(), None, VERSION, Some(filter::FLOOR)).unwrap();
    let last_offset = section(&clean, GRAM_OFFSETS).end - 8;
    type Edit<'a> = &'a dyn Fn(&mut [u8]);
    let edits: [Edit; 3] = [
        &|b| b[section(b, GRAM_BYTES).start] = 0xFF,
        &|b| set_u64(b, last_offset, u64::MAX),
        &|b| set_u64(b, section(b, GRAM_OFFSETS).start + 8, u64::MAX / 2),
    ];
    for edit in edits {
        let mut bytes = clean.clone();
        edit(&mut bytes);
        reseal(&mut bytes);
        let index = Index::open(Bytes::Owned(bytes)).unwrap();
        assert!(index.validate().is_err());
        assert_eq!(index.gram_lookup().find(0, 1), Err(Damaged));
        for text in &texts {
            let found = retrieve_ids(&index, text, Measure::Jaccard, 0.9);
            assert_eq!(found, Err(Damaged));
        }
    }
}

#[test]
fn wrong_version_names_both_versions() {
    // R2.10: a strict version rule until a compatibility rule is decided.
    let (store, _) = vocabulary(3, 50);
    let bytes = write_index(
        &Parts::from_store(&store).unwrap(),
        store.options(),
        None,
        "9.9.9-other",
        Some(filter::FLOOR),
    )
    .unwrap();
    assert_eq!(
        Index::open(Bytes::Owned(bytes.clone())).unwrap_err(),
        Problem::Version("9.9.9-other".into())
    );
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("old.mantisdata");
    std::fs::write(&path, &bytes).unwrap();
    let message = crate::index::open_index(&path, false)
        .err()
        .unwrap()
        .to_string();
    assert!(message.contains("9.9.9-other"), "{message}");
    assert!(
        message.contains(VERSION) && message.contains("rebuild"),
        "{message}"
    );
    let info = crate::read_index_info(&path).unwrap();
    assert_eq!(info.version, "9.9.9-other");
}

#[test]
fn layout_ignores_hash_order_and_input_order() {
    // R8.6: the same vocabulary gives the same bytes, whatever order its rows arrive in.
    let rows = [
        ("beta gamma", "C9000002", true, "T902"),
        ("alpha", "C9000001", false, "T901"),
        ("alpha", "C9000003", true, "T903"),
        ("gamma", "C9000002", false, "T901"),
    ];
    let build = |order: &[usize]| {
        let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
        for &i in order {
            let (term, concept, preferred, category) = rows[i];
            builder.add_term(term, concept, preferred);
            builder.add_category(concept, category);
        }
        let store = builder.build();
        write_index(
            &Parts::from_store(&store).unwrap(),
            store.options(),
            None,
            VERSION,
            Some(filter::FLOOR),
        )
        .unwrap()
    };
    let first = build(&[0, 1, 2, 3]);
    assert_eq!(build(&[3, 2, 1, 0]), first);
    assert_eq!(build(&[2, 0, 3, 1]), first);
    let index = Index::from_written(first).unwrap();
    index.validate().unwrap();
    assert_eq!(index.concept(0), Ok("C9000001"));
    assert_eq!(index.concept(2), Ok("C9000003"));
}

#[test]
fn filter_data_is_optional_and_leaves_the_rest_alone() {
    // D4: the base sections hold the same bytes with and without filter data, the same input
    // gives the same file (R8.6), and the data is checked against the postings it came from.
    let (store, _) = vocabulary(11, 800);
    let parts = Parts::from_store(&store).unwrap();
    let write = |floor| write_index(&parts, store.options(), None, VERSION, floor).unwrap();
    let (without, with) = (write(None), write(Some(filter::FLOOR)));
    assert_eq!(write(Some(filter::FLOOR)), with);
    for s in 0..BASE_SECTIONS {
        assert_eq!(
            without[section(&without, s)],
            with[section(&with, s)],
            "{s}"
        );
    }
    let (header_len, _) = header_lengths(&without).unwrap();
    assert_eq!(
        le_u64(&without[header_len..], 0),
        Some(BASE_SECTIONS as u64)
    );
    assert_eq!(le_u64(&with[header_len..], 0), Some(SECTIONS as u64));
    for (bytes, has_filter) in [(without, false), (with, true)] {
        let index = Index::from_written(bytes).unwrap();
        index.validate().unwrap();
        assert_eq!(index.header().has_filter, has_filter);
        assert_eq!(index.filter().is_some(), has_filter);
    }
}
