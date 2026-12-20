use speed_metal_oxide::{
    BuildOptions, CandidateRetriever, DEFAULT_PREFIX_FILTER, DEFAULT_THRESHOLD, IndexOptions,
    InvertedIndex, MatchGroup, MatchOptions, Matcher, Measure, OverlappingCriteria,
    SimpleTokenizer, SourceOptions, Token, Tokenizer, Vocabulary, byte_to_char_offset, load_rrf,
};

const CONSO: &[u8] = include_bytes!("fixtures/synthetic/MRCONSO.RRF");
const STY: &[u8] = include_bytes!("fixtures/synthetic/MRSTY.RRF");

fn matcher(build: BuildOptions) -> Matcher {
    Matcher::new(load_rrf(CONSO, STY, build).unwrap()).unwrap()
}

fn exact() -> MatchOptions {
    MatchOptions {
        threshold: 1.0,
        ..Default::default()
    }
}

fn accept(categories: &[&str]) -> MatchOptions {
    MatchOptions {
        accepted_categories: Some(categories.iter().map(|s| s.to_string()).collect()),
        ..exact()
    }
}

fn ids(group: &MatchGroup) -> Vec<&str> {
    group.iter().map(|e| e.concept_id.as_str()).collect()
}

#[test]
fn index_matches_brute_force_on_vocabulary() {
    // §2: every term passing the inclusive multiset threshold must be returned.
    let store = load_rrf(CONSO, STY, BuildOptions::default()).unwrap();
    let index = InvertedIndex::new(&store).unwrap();
    for query in store
        .terms()
        .chain(["", "zzzzy", "mismatch", "amber spindlx"])
    {
        for measure in [
            Measure::Jaccard,
            Measure::Dice,
            Measure::Cosine,
            Measure::Overlap,
        ] {
            for threshold in [0.0, 0.3, 0.5, 0.7, 1.0] {
                let expected: Vec<_> = store
                    .terms()
                    .enumerate()
                    .filter_map(|(id, term)| {
                        (measure.retrieval_similarity(query, term) >= threshold)
                            .then_some(id as u32)
                    })
                    .collect();
                assert_eq!(index.retrieve(query, measure, threshold), Ok(expected));
            }
        }
    }
}

#[test]
fn retrieval_cutoff_and_reported_scores() {
    // §§2–3,6: multiset intersection 3, sizes 3 and 4; reported sets both {zzz,zzy}.
    let matcher = matcher(Default::default());
    for (measure, threshold, score) in [
        (Measure::Jaccard, 0.75, 1.0),
        (Measure::Dice, 6.0 / 7.0, 1.0),
        (Measure::Cosine, 3.0 / 12.0_f64.sqrt(), 1.0),
        (Measure::Overlap, 1.0, 2.0),
    ] {
        let mut options = MatchOptions {
            measure,
            threshold,
            ..accept(&["T909"])
        };
        let groups = matcher.match_text("zzzzy", &options).unwrap();
        assert_eq!(groups.len(), 1);
        assert_eq!(ids(&groups[0]), ["C9000009"]);
        assert_eq!(
            (groups[0][0].term.as_str(), groups[0][0].similarity),
            ("zzzzzy", score)
        );
        if threshold < 1.0 {
            options.threshold += 1e-8;
            assert!(matcher.match_text("zzzzy", &options).unwrap().is_empty());
        }
    }
    // §§2–3,6: three shared zzz occurrences pass 3/5 in retrieval. Only one
    // of three distinct grams is shared, and the reported 1/3 is still kept.
    let options = MatchOptions {
        threshold: 0.6,
        ..accept(&["T909"])
    };
    let groups = matcher.match_text("zzzzzx", &options).unwrap();
    assert_eq!(groups[0][0].similarity, 1.0 / 3.0);
    // §6: a permissive retrieval threshold still drops candidates with zero reported similarity.
    assert!(
        matcher
            .match_text(
                "QQQQ",
                &MatchOptions {
                    threshold: 0.0,
                    ..exact()
                }
            )
            .unwrap()
            .is_empty()
    );
}

#[test]
fn candidates_exactly_at_the_threshold_are_kept() {
    // D12 item 4: "amber (whorl) spindlx" shares 18 of 19 trigrams with "amber (whorl) spindle"
    // (union 20), Jaccard exactly 0.9. SimString's floating-point overlap bound drops such
    // candidates in QuickUMLS; Speed Metal Oxide keeps them, as the threshold says.
    let m = matcher(Default::default());
    let text = "amber (whorl) spindlx";
    let found = |threshold: f64| {
        let options = MatchOptions {
            threshold,
            best_match: false,
            ..accept(&["T918"])
        };
        m.match_text(text, &options)
            .unwrap()
            .iter()
            .flat_map(|g| {
                g.iter()
                    .map(|e| (e.start, e.end, e.concept_id.clone(), e.similarity))
            })
            .collect::<Vec<_>>()
    };
    assert_eq!(found(0.9), [(0, 21, "C9000018".to_owned(), 0.9)]);
    assert!(found(0.9 + 1e-9).is_empty());
}

#[test]
fn joint_concepts_synonyms_language_and_categories() {
    // §§1,6–7: first preference wins, and one exact term yields both concepts.
    let m = matcher(Default::default());
    let text = "Unfurl amber spindle.";
    let groups = m.match_text(text, &Default::default()).unwrap();
    assert_eq!(groups.len(), 1);
    assert_eq!(ids(&groups[0]), ["C9000002", "C9000001"]);
    for entry in &groups[0] {
        assert_eq!((entry.start, entry.end), (7, 20));
        assert_eq!(entry.span_text, "amber spindle");
        assert_eq!(entry.term, entry.span_text);
        assert_eq!(entry.similarity, 1.0);
    }
    assert!(groups[0][0].preferred);
    assert!(!groups[0][1].preferred);
    assert_eq!(groups[0][0].categories, ["T902", "T920"]);
    assert_eq!(groups[0][1].categories, ["T901", "T920"]);
    assert_eq!(
        ids(&m.match_text(text, &accept(&["T901"])).unwrap()[0]),
        ["C9000001"]
    );
    assert_eq!(
        ids(&m.match_text("cinder whorl", &exact()).unwrap()[0]),
        ["C9000001"]
    );
    assert!(m.match_text(text, &accept(&[])).unwrap().is_empty());
    assert!(m.match_text("voile nacré", &exact()).unwrap().is_empty());
    let french = matcher(BuildOptions {
        language: "FRA".into(),
        ..Default::default()
    });
    assert_eq!(
        ids(&french.match_text("voile nacré", &exact()).unwrap()[0]),
        ["C9000010"]
    );
}

#[test]
fn window_and_minimum_count_original_tokens_and_characters() {
    // §§4–5: a two-token exact term needs window >= 2. "éé" is 2 characters / 4 bytes.
    let m = matcher(Default::default());
    let mut options = accept(&["T920", "T907"]);
    assert!(m.match_text("éé", &options).unwrap().is_empty());
    options.window = 1;
    assert!(m.match_text("amber spindle", &options).unwrap().is_empty());
    options.min_match_length = 2;
    let text = "猫 éé";
    let groups = m.match_text(text, &options).unwrap();
    let e = &groups[0][0];
    assert_eq!((e.start, e.end, &text[e.start..e.end]), (4, 8, "éé"));
    assert_eq!(
        (
            byte_to_char_offset(text, e.start),
            byte_to_char_offset(text, e.end)
        ),
        (Some(2), Some(4))
    );
    assert_eq!(e.term, "e\u{301}e\u{301}");
    options.window = usize::MAX;
    assert_eq!(m.match_text("amber spindle", &options).unwrap()[0].len(), 2);
}

#[test]
fn rescoring_compares_nfkd_forms_on_both_sides() {
    // §4 and §8 item 6: QuickUMLS rescores the composed query against the
    // decomposed stored term (Jaccard 0) and drops it. D12 item 3: we rescore
    // the NFKD query, so composed "éé" keeps C9000007 with similarity 1.
    let m = matcher(Default::default());
    let composed = "\u{e9}\u{e9}";
    let options = MatchOptions {
        min_match_length: 2,
        ..accept(&["T907"])
    };
    let groups = m.match_text(composed, &options).unwrap();
    assert_eq!(groups.len(), 1);
    assert_eq!(ids(&groups[0]), ["C9000007"]);
    let e = &groups[0][0];
    assert_eq!(e.term, "e\u{301}e\u{301}");
    assert_eq!(e.span_text, composed);
    assert_eq!(e.similarity, 1.0);
}

#[test]
fn uppercase_and_folding_use_build_settings() {
    // §§1,4: ZVK is stored uppercase; keeping query case finds it. Fold indexed accents too.
    let m = matcher(Default::default());
    assert!(m.match_text("ZVK", &exact()).unwrap().is_empty());
    let preserve = MatchOptions {
        keep_uppercase: true,
        ..exact()
    };
    assert_eq!(
        ids(&m.match_text("ZVK", &preserve).unwrap()[0]),
        ["C9000008"]
    );
    let folded = matcher(BuildOptions {
        lowercase: true,
        normalize_unicode: true,
        ..Default::default()
    });
    let options = MatchOptions {
        min_match_length: 2,
        ..exact()
    };
    let groups = folded.match_text("ÉÉ ZVK", &options).unwrap();
    assert_eq!(groups.len(), 2);
    assert_eq!((&*groups[0][0].term, &*groups[1][0].term), ("zvk", "ee"));
    assert_eq!(groups[1][0].span_text, "ÉÉ");
}

#[test]
fn stopwords_compensation_and_syntax_bypass() {
    // §5a: a stopword cannot end a span. An ordinary stopword start skips its
    // one-token window but can start a longer span; negation can also start one.
    let m = matcher(Default::default());
    let mut options = accept(&["T904", "T905", "T915"]);
    options.span_rules.stopwords = ["no", "the", "of"].map(String::from).into();
    assert_eq!(
        ids(&m.match_text("no spindle", &options).unwrap()[0]),
        ["C9000004"]
    );
    assert_eq!(
        ids(&m.match_text("the spindle", &options).unwrap()[0]),
        ["C9000015"]
    );
    assert!(m.match_text("spindle of", &options).unwrap().is_empty());
    // §5b: ignoring syntax bypasses the end-stopword restriction.
    options.ignore_syntax = true;
    assert_eq!(
        ids(&m.match_text("spindle of", &options).unwrap()[0]),
        ["C9000005"]
    );
}

#[test]
fn supplied_determiner_changes_query_but_preserves_original_interval() {
    // §5a: omit the DET and its whitespace; length and offsets cover the full interval.
    let m = matcher(Default::default());
    let text = "amber the spindle";
    let mut tokens = SimpleTokenizer.tokenize(text);
    tokens[1].pos = Some("DET");
    let mut options = MatchOptions {
        min_match_length: 17,
        ..accept(&["T920"])
    };
    let groups = m.match_tokens(text, &tokens, &options).unwrap();
    assert_eq!(groups.len(), 1);
    assert_eq!(ids(&groups[0]), ["C9000002", "C9000001"]);
    assert_eq!(
        (
            groups[0][0].start,
            groups[0][0].end,
            groups[0][0].span_text.as_str()
        ),
        (0, 17, "amber spindle")
    );
    options.ignore_syntax = true;
    assert!(m.match_tokens(text, &tokens, &options).unwrap().is_empty());
}

#[test]
fn punctuation_and_brackets_in_windows() {
    // §5a: dash and brackets can be middle tokens, and ordinary commas stop growth.
    let m = matcher(Default::default());
    let mut options = accept(&["T906", "T916", "T917", "T918"]);
    assert_eq!(
        ids(&m.match_text("amber-spindle", &options).unwrap()[0]),
        ["C9000006"]
    );
    options.span_rules.valid_punctuation.clear();
    assert!(m.match_text("amber-spindle", &options).unwrap().is_empty());
    assert_eq!(
        ids(&m.match_text("amber (whorl) spindle", &options).unwrap()[0]),
        ["C9000018"]
    );
    assert!(m.match_text("spindle, whorl", &options).unwrap().is_empty());
    options.span_rules.stop_at_invalid_middle = false;
    assert_eq!(
        ids(&m.match_text("spindle, whorl", &options).unwrap()[0]),
        ["C9000016"]
    );
    // §5b admits punctuation at both ends.
    assert!(m.match_text("(whorl)", &options).unwrap().is_empty());
    options.ignore_syntax = true;
    assert_eq!(
        ids(&m.match_text("(whorl)", &options).unwrap()[0]),
        ["C9000017"]
    );
}

#[test]
fn synonym_selection_and_group_ranking_have_distinct_priorities() {
    // §6: drovex and each near synonym share dro, rov, ove; Jaccard = 3/5.
    // Equal-scoring synonyms use preference then lexical order. In QuickUMLS order
    // (rank_by_similarity off), across concepts the preferred near synonym (1.6)
    // ranks above the nonpreferred exact term (1).
    let m = matcher(Default::default());
    let options = MatchOptions {
        threshold: 0.6,
        rank_by_similarity: false,
        ..exact()
    };
    let groups = m.match_text("drovex", &options).unwrap();
    assert_eq!(ids(&groups[0]), ["C9000012", "C9000014", "C9000013"]);
    let terms: Vec<_> = groups[0].iter().map(|e| e.term.as_str()).collect();
    assert_eq!(terms, ["drovec", "drovex", "drovea"]);
    // D12 item 5, the default order: the exact term (1) comes first, then the
    // preferred near synonym before the nonpreferred one at the same 3/5.
    let similarity_first = MatchOptions {
        rank_by_similarity: true,
        ..options.clone()
    };
    let groups = m.match_text("drovex", &similarity_first).unwrap();
    assert_eq!(ids(&groups[0]), ["C9000014", "C9000012", "C9000013"]);
    let terms: Vec<_> = groups[0].iter().map(|e| e.term.as_str()).collect();
    assert_eq!(terms, ["drovex", "drovec", "drovea"]);
    // The exact nonpreferred synonym still beats a preferred approximate synonym for the same concept.
    let groups = m.match_text("droveb", &options).unwrap();
    assert_eq!(ids(&groups[0]), ["C9000012", "C9000013", "C9000014"]);
    assert_eq!(groups[0][0].term, "droveb");
    assert!(!groups[0][0].preferred);
}

#[test]
fn group_selection_by_score_or_original_length() {
    // §§2,6–7: "amber" scores 1. The 13-character window shares 10 of 12 union
    // trigrams with "amber spindle". Length prefers that window; score prefers "amber".
    let m = matcher(Default::default());
    let text = "amber spindlx";
    let mut options = MatchOptions {
        threshold: 0.8,
        best_match: false,
        ..accept(&["T920", "T911"])
    };
    let all = m.match_text(text, &options).unwrap();
    assert_eq!(all.len(), 2);
    assert_eq!(ids(&all[0]), ["C9000011"]);
    assert_eq!(ids(&all[1]), ["C9000002", "C9000001"]);
    assert_eq!(all[1][0].similarity, 10.0 / 12.0);
    options.best_match = true;
    assert_eq!(m.match_text(text, &options).unwrap(), all[0..1]);
    options.overlapping_criteria = OverlappingCriteria::Length;
    assert_eq!(m.match_text(text, &options).unwrap(), all[1..2]);
}

#[test]
fn touching_intervals_survive_and_ties_keep_generation_order() {
    // §7: half-open intervals meet at byte 5. Score and character length tie,
    // so the first generated window stays first.
    let m = matcher(Default::default());
    let text = "amberamber";
    let token = |start| Token {
        start,
        end: start + 5,
        text: "amber",
        whitespace_after: "",
        is_punct: false,
        is_space: false,
        is_bracket: false,
        like_num: false,
        is_stop: false,
        pos: None,
        lemma: None,
    };
    let groups = m
        .match_tokens(text, &[token(0), token(5)], &exact())
        .unwrap();
    let spans: Vec<_> = groups.iter().map(|g| (g[0].start, g[0].end)).collect();
    assert_eq!(spans, [(0, 5), (5, 10)]);
}

/// Invisible format and joiner characters, including the U+200E found in MedMentions (M7).
const INVISIBLE: [char; 9] = [
    '\u{200B}', '\u{200C}', '\u{200D}', '\u{200E}', '\u{200F}', '\u{2060}', '\u{FEFF}', '\u{00AD}',
    '\u{061C}',
];

#[test]
fn offsets_cover_the_reported_text_after_invisible_characters() {
    // Reported offsets must slice to the reported span text. UAX #29 (WB4) attaches format
    // characters to the preceding whitespace, so the built-in tokenizer can produce a token that
    // starts with a space; a span starting there once reported its start at the space.
    let m = matcher(Default::default());
    for c in INVISIBLE {
        for text in [
            format!("a {c}spindle b"),
            format!("a  {c}spindle b"),
            format!("{c}spindle b"),
            format!("a,{c}spindle b"),
            format!("a ({c}spindle) b"),
            format!("a {c}amber spindle b"),
            format!("a amber {c}spindle b"),
            format!("a spindle{c} b"),
        ] {
            for best_match in [true, false] {
                let options = MatchOptions {
                    threshold: 0.7,
                    best_match,
                    ..Default::default()
                };
                for group in m.match_text(&text, &options).unwrap() {
                    for entry in &group {
                        assert_eq!(
                            text.get(entry.start..entry.end),
                            Some(entry.span_text.as_str()),
                            "{:?} in {text:?}, best_match {best_match}",
                            (entry.start, entry.end)
                        );
                    }
                }
            }
        }
    }
}

#[test]
fn span_after_space_and_mark_starts_at_the_mark() {
    // The M7 case: "a " then U+200E then a word. The span holding the mark starts at the mark
    // (byte 2), not at the space before it (byte 1).
    let m = matcher(Default::default());
    let text = "a \u{200E}spindle b";
    let options = MatchOptions {
        threshold: 0.7,
        best_match: false,
        ..accept(&["T903"])
    };
    let mut spans: Vec<_> = m
        .match_text(text, &options)
        .unwrap()
        .iter()
        .map(|g| (g[0].start, g[0].end, g[0].span_text.clone()))
        .collect();
    spans.sort();
    assert_eq!(
        spans,
        [
            (2, 12, "\u{200E}spindle".to_owned()),
            (5, 12, "spindle".to_owned()),
            (5, 14, "spindle b".to_owned())
        ]
    );
}

#[test]
fn prefix_filter_is_on_by_default() {
    // M11, decision 2. The other interfaces' tests compare their defaults with this constant.
    const { assert!(DEFAULT_PREFIX_FILTER) };
    assert_eq!(IndexOptions::default().prefix_filter, DEFAULT_PREFIX_FILTER);
    let vocabulary = |options: Option<bool>| {
        let store = load_rrf(CONSO, STY, BuildOptions::default()).unwrap();
        match options {
            None => Vocabulary::new(store).unwrap().prefix_filter(),
            Some(prefix_filter) => Vocabulary::new_with(store, &IndexOptions { prefix_filter })
                .unwrap()
                .prefix_filter(),
        }
    };
    assert_eq!(vocabulary(None), DEFAULT_PREFIX_FILTER);
    assert!(vocabulary(Some(true)));
    assert!(!vocabulary(Some(false)));
}

#[test]
fn default_threshold_is_0_9_in_both_option_sets() {
    // D12 item 6: QuickUMLS's default is 0.7; ours is 0.9.
    assert_eq!(DEFAULT_THRESHOLD, 0.9);
    assert_eq!(MatchOptions::default().threshold, DEFAULT_THRESHOLD);
    assert_eq!(SourceOptions::default().threshold, DEFAULT_THRESHOLD);
}
