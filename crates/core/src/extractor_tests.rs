//! Extractor tests: the equivalence properties P1–P3 of the M5 design proposal (§2), the
//! cross-source modes (§4), source names (§3) and reloads.

use std::collections::HashSet;
use std::sync::Arc;

use super::*;
use crate::test_support::{Rng, STOPWORDS, text, vocabulary};
use crate::{
    BuildOptions, ConceptStore, ConceptStoreBuilder, MatchOptions, Matcher, RetrievalAlgorithm,
    build_index, collect_stopwords,
};

/// A copy of `Matcher`'s matching code before M5, kept as a test-only oracle for P1 and P2.
mod oracle {
    use std::cmp::Ordering;
    use std::collections::BTreeMap;

    use crate::index::{Damaged, Index, unpack_link};
    use crate::retrieve::retrieve_ids;
    use crate::{
        CandidateSpan, MatchEntry, MatchError, MatchGroup, MatchOptions, OverlappingCriteria, Token,
    };

    fn rank(entry: &MatchEntry) -> f64 {
        entry.similarity + f64::from(entry.preferred)
    }

    fn entry_order(a: &MatchEntry, b: &MatchEntry) -> Ordering {
        rank(b)
            .total_cmp(&rank(a))
            .then_with(|| a.concept_id.cmp(&b.concept_id))
            .then_with(|| a.term.cmp(&b.term))
    }

    pub(super) fn match_tokens(
        index: &Index,
        text: &str,
        tokens: &[Token<'_>],
        options: &MatchOptions,
    ) -> Result<Vec<MatchGroup>, MatchError> {
        if !(0.0..=1.0).contains(&options.threshold) {
            return Err(MatchError::InvalidThreshold);
        }
        let normalize = index.options().query_normalizer(options.keep_uppercase)?;
        let mut groups = Vec::new();
        let mut damaged = None;
        options.span_rules.visit_spans(
            text,
            tokens,
            options.window,
            options.min_match_length,
            options.ignore_syntax,
            |span| {
                if damaged.is_some() {
                    return;
                }
                match match_span(index, &span, &normalize(&span.text), options) {
                    Ok(group) if !group.is_empty() => groups.push((span.char_length, group)),
                    Ok(_) => {}
                    Err(e) => damaged = Some(e),
                }
            },
        )?;
        if let Some(damaged) = damaged {
            return Err(damaged.into());
        }
        if options.best_match {
            select_best(&mut groups, options.overlapping_criteria);
        }
        Ok(groups.into_iter().map(|(_, entries)| entries).collect())
    }

    fn match_span(
        index: &Index,
        span: &CandidateSpan<'_>,
        query: &str,
        options: &MatchOptions,
    ) -> Result<MatchGroup, Damaged> {
        let mut best = BTreeMap::new();
        for term_id in retrieve_ids(index, query, options.measure, options.threshold)? {
            let term_id = usize::try_from(term_id).map_err(|_| Damaged)?;
            let term = index.term(term_id)?;
            let score = options.measure.reported_similarity(query, term);
            if score == 0.0 {
                continue;
            }
            for link in index.links(term_id)?.iter() {
                let (concept, preferred) = unpack_link(link)?;
                let id = index.concept(concept)?;
                let categories = index
                    .categories(concept)?
                    .iter()
                    .map(|category| index.category_name(category))
                    .collect::<Result<Vec<_>, _>>()?;
                if options.accepted_categories.as_ref().is_some_and(|filter| {
                    !categories.iter().any(|category| filter.contains(*category))
                }) {
                    continue;
                }
                let entry = MatchEntry {
                    start: span.start,
                    end: span.end,
                    span_text: span.text.to_string(),
                    term: term.to_owned(),
                    concept_id: id.to_owned(),
                    similarity: score,
                    categories: categories.into_iter().map(str::to_owned).collect(),
                    preferred,
                };
                let wins = best.get(id).is_none_or(|old: &MatchEntry| {
                    entry.similarity > old.similarity
                        || (entry.similarity == old.similarity && entry_order(&entry, old).is_lt())
                });
                if wins {
                    best.insert(id, entry);
                }
            }
        }
        let mut entries: Vec<_> = best.into_values().collect();
        entries.sort_by(entry_order);
        Ok(entries)
    }

    fn select_best(groups: &mut Vec<(usize, MatchGroup)>, criteria: OverlappingCriteria) {
        groups.sort_by(|(a_len, a), (b_len, b)| {
            let by_score = b[0].similarity.total_cmp(&a[0].similarity);
            let by_length = b_len.cmp(a_len);
            match criteria {
                OverlappingCriteria::Score => by_score.then(by_length),
                OverlappingCriteria::Length => by_length.then(by_score),
            }
        });
        let mut intervals = BTreeMap::new();
        groups.retain(|(_, group)| {
            let top = &group[0];
            if intervals
                .range(..top.end)
                .next_back()
                .is_some_and(|(_, &end)| end > top.start)
            {
                return false;
            }
            intervals.insert(top.start, top.end);
            true
        });
    }
}

// ---------------------------------------------------------------------------------------------
// Generators.

const MEASURES: [Measure; 4] = [
    Measure::Jaccard,
    Measure::Dice,
    Measure::Cosine,
    Measure::Overlap,
];
const POS: [Option<&str>; 6] = [Some("DET"), Some("ADP"), Some("NOUN"), None, None, None];

fn random_build(rng: &mut Rng) -> BuildOptions {
    BuildOptions {
        lowercase: rng.chance(40),
        normalize_unicode: rng.chance(30),
        ..Default::default()
    }
}

/// A generated vocabulary, rebuilt identically from its seed when a test needs a second copy.
fn store(seed: u64, build: &BuildOptions) -> (ConceptStore, Vec<String>) {
    let mut rng = Rng(seed);
    let size = 10 + rng.below(70);
    vocabulary(&mut rng, size, build.clone())
}

fn random_categories(rng: &mut Rng) -> Option<HashSet<String>> {
    rng.chance(30).then(|| {
        (0..rng.below(4))
            .map(|_| format!("T90{}", rng.below(10)))
            .collect()
    })
}

fn random_source_options(rng: &mut Rng, lowercase: bool) -> SourceOptions {
    SourceOptions {
        threshold: [0.0, 0.3, 0.5, 0.6, 0.7, 0.85, 1.0][rng.below(7)],
        measure: MEASURES[rng.below(4)],
        window: rng.below(7),
        min_match_length: rng.below(9),
        overlapping_criteria: if rng.chance(50) {
            OverlappingCriteria::Score
        } else {
            OverlappingCriteria::Length
        },
        accepted_categories: random_categories(rng),
        keep_uppercase: !lowercase && rng.chance(30),
    }
}

fn random_rules(rng: &mut Rng) -> SpanRules {
    let mut rules = SpanRules {
        stop_at_invalid_middle: rng.chance(70),
        ..Default::default()
    };
    if rng.chance(60) {
        rules.stopwords = collect_stopwords(STOPWORDS.iter().copied());
    }
    rules
}

fn random_call(rng: &mut Rng) -> CallOptions {
    CallOptions {
        best_match: rng.chance(60),
        ignore_syntax: rng.chance(25),
    }
}

fn tokens<'a>(rng: &mut Rng, text: &'a str) -> Vec<Token<'a>> {
    let mut tokens = SimpleTokenizer.tokenize(text);
    for token in &mut tokens {
        token.pos = POS[rng.below(POS.len())];
    }
    tokens
}

fn match_options(options: &SourceOptions, call: CallOptions, rules: &SpanRules) -> MatchOptions {
    MatchOptions {
        threshold: options.threshold,
        measure: options.measure,
        window: options.window,
        min_match_length: options.min_match_length,
        overlapping_criteria: options.overlapping_criteria,
        accepted_categories: options.accepted_categories.clone(),
        keep_uppercase: options.keep_uppercase,
        best_match: call.best_match,
        ignore_syntax: call.ignore_syntax,
        span_rules: rules.clone(),
    }
}

/// What the oracle returns for each source alone, concatenated in source order and tagged.
fn each_alone(
    extractor: &Extractor,
    text: &str,
    tokens: &[Token<'_>],
    call: CallOptions,
) -> Vec<SourceGroup> {
    let mut expected = Vec::new();
    for source in 0..extractor.source_count() {
        let index = extractor.vocabulary(source).unwrap().snapshot().index;
        let options = match_options(
            extractor.source_options(source).unwrap(),
            call,
            extractor.span_rules(),
        );
        let groups = oracle::match_tokens(&index, text, tokens, &options).unwrap();
        expected.extend(
            groups
                .into_iter()
                .map(|entries| SourceGroup { source, entries }),
        );
    }
    expected
}

fn single(vocabulary: Arc<Vocabulary>, name: &str, options: SourceOptions) -> Source {
    Source::new(vocabulary).named(name).with_options(options)
}

// ---------------------------------------------------------------------------------------------
// P1: one source = Matcher.

#[test]
fn one_source_equals_the_matcher_oracle() {
    // Proposal §2, P1: the same groups, in the same order, for random vocabularies, texts,
    // tokens (with DET and ADP tags) and options, through Matcher and a one-source Extractor.
    let (mut calls, mut groups) = (0, 0);
    for seed in 0..60 {
        let mut rng = Rng(1000 + seed);
        let build = random_build(&mut rng);
        let (vocab_store, terms) = store(seed, &build);
        let vocabulary = Arc::new(Vocabulary::new(vocab_store).unwrap());
        let matcher = Matcher::new(store(seed, &build).0).unwrap();
        let index = vocabulary.snapshot().index;
        for _ in 0..25 {
            let text = text(&mut rng, &terms);
            let tokens = tokens(&mut rng, &text);
            let source_options = random_source_options(&mut rng, build.lowercase);
            let rules = random_rules(&mut rng);
            let call = random_call(&mut rng);
            let options = match_options(&source_options, call, &rules);
            let expected = oracle::match_tokens(&index, &text, &tokens, &options).unwrap();
            assert_eq!(
                matcher.match_tokens(&text, &tokens, &options).unwrap(),
                expected,
                "seed {seed}"
            );
            let extractor = Extractor::builder()
                .source(single(Arc::clone(&vocabulary), "only", source_options))
                .span_rules(rules)
                .build()
                .unwrap();
            let tagged: Vec<_> = expected
                .iter()
                .cloned()
                .map(|entries| SourceGroup { source: 0, entries })
                .collect();
            assert_eq!(
                extractor.match_tokens(&text, &tokens, &call).unwrap(),
                tagged,
                "seed {seed}"
            );
            calls += 1;
            groups += expected.len();
        }
    }
    assert_eq!(calls, 1500);
    assert!(groups > 2000, "only {groups} groups compared");
}

#[test]
fn matcher_errors_are_unchanged() {
    // Proposal §2: Matcher keeps reporting invalid options per call, in the same order.
    let (vocab_store, _) = store(
        3,
        &BuildOptions {
            lowercase: true,
            ..Default::default()
        },
    );
    let matcher = Matcher::new(vocab_store).unwrap();
    let options = MatchOptions {
        threshold: 2.0,
        keep_uppercase: true,
        ..Default::default()
    };
    let tokens = SimpleTokenizer.tokenize("ab");
    let mut bad = tokens.clone();
    bad[0].end = 1;
    assert_eq!(
        matcher.match_tokens("ab", &bad, &options),
        Err(MatchError::InvalidThreshold)
    );
    let options = MatchOptions {
        keep_uppercase: true,
        ..options.clone()
    };
    let options = MatchOptions {
        threshold: 0.5,
        ..options
    };
    assert!(matches!(
        matcher.match_tokens("ab", &bad, &options),
        Err(MatchError::Case(_))
    ));
    let options = MatchOptions {
        keep_uppercase: false,
        ..options
    };
    assert!(matches!(
        matcher.match_tokens("ab", &bad, &options),
        Err(MatchError::Token(_))
    ));
}

// ---------------------------------------------------------------------------------------------
// P2: isolation.

/// Two to four sources with their own vocabularies (sometimes shared), normalization and
/// options, and texts that mix all their terms.
fn random_extractor(rng: &mut Rng, seed: u64) -> (Extractor, Vec<String>) {
    random_extractor_with(rng, seed, false)
}

/// As `random_extractor`; with `faerie`, each new vocabulary uses Faerie half the time.
fn random_extractor_with(rng: &mut Rng, seed: u64, faerie: bool) -> (Extractor, Vec<String>) {
    let mut vocabularies: Vec<(Arc<Vocabulary>, bool)> = Vec::new();
    let mut builder = Extractor::builder().span_rules(random_rules(rng));
    let mut terms = Vec::new();
    for k in 0..2 + rng.below(3) {
        let (vocabulary, lowercase) = if !vocabularies.is_empty() && rng.chance(25) {
            vocabularies[rng.below(vocabularies.len())].clone()
        } else {
            let build = random_build(rng);
            let (vocab_store, vocab_terms) = store(seed * 10 + k as u64, &build);
            terms.extend(vocab_terms);
            let mut vocabulary = Vocabulary::new(vocab_store).unwrap();
            if faerie && rng.chance(50) {
                vocabulary = vocabulary.with_retrieval(RetrievalAlgorithm::Faerie);
            }
            let shared = Arc::new(vocabulary);
            vocabularies.push((Arc::clone(&shared), build.lowercase));
            (shared, build.lowercase)
        };
        let options = random_source_options(rng, lowercase);
        builder = builder.source(single(vocabulary, &format!("s{k}"), options));
    }
    (builder.build().unwrap(), terms)
}

#[test]
fn several_sources_equal_each_source_alone() {
    // Proposal §2, P2: with cross_source None, the output is each source's result alone,
    // concatenated in declaration order. Filtering it to one source gives that source alone.
    let (mut calls, mut groups, mut mixed) = (0, 0, 0);
    for seed in 0..60 {
        let mut rng = Rng(7000 + seed);
        let (extractor, terms) = random_extractor(&mut rng, seed);
        for _ in 0..20 {
            let text = text(&mut rng, &terms);
            let tokens = tokens(&mut rng, &text);
            let call = random_call(&mut rng);
            let found = extractor.match_tokens(&text, &tokens, &call).unwrap();
            let expected = each_alone(&extractor, &text, &tokens, call);
            assert_eq!(found, expected, "seed {seed}");
            for source in 0..extractor.source_count() {
                let only: Vec<_> = found.iter().filter(|g| g.source == source).collect();
                let alone: Vec<_> = expected.iter().filter(|g| g.source == source).collect();
                assert_eq!(only, alone);
            }
            let sources: HashSet<_> = found.iter().map(|g| g.source).collect();
            mixed += usize::from(sources.len() > 1);
            calls += 1;
            groups += found.len();
        }
    }
    assert_eq!(calls, 1200);
    assert!(groups > 3000, "only {groups} groups compared");
    assert!(mixed > 200, "only {mixed} calls matched several sources");
}

#[test]
fn several_sources_with_faerie_equal_each_source_alone() {
    // Proposal §2, P2, with D13: retrieval changes speed only. Sources that hand a whole
    // document's spans to Faerie, mixed with CPMerge sources, give the oracle's groups in the
    // oracle's order.
    let (mut calls, mut groups, mut faerie) = (0, 0, 0);
    for seed in 0..40 {
        let mut rng = Rng(9100 + seed);
        let (extractor, terms) = random_extractor_with(&mut rng, seed, true);
        faerie += (0..extractor.source_count())
            .filter(|&i| extractor.vocabulary(i).unwrap().retrieval() == RetrievalAlgorithm::Faerie)
            .count();
        for _ in 0..15 {
            let text = text(&mut rng, &terms);
            let tokens = tokens(&mut rng, &text);
            let call = random_call(&mut rng);
            let found = extractor.match_tokens(&text, &tokens, &call).unwrap();
            assert_eq!(
                found,
                each_alone(&extractor, &text, &tokens, call),
                "seed {seed}"
            );
            calls += 1;
            groups += found.len();
        }
    }
    assert_eq!(calls, 600);
    assert!(faerie > 20, "only {faerie} Faerie sources");
    assert!(groups > 1000, "only {groups} groups compared");
}

// ---------------------------------------------------------------------------------------------
// P3: determinism.

#[test]
fn threads_get_the_same_output() {
    // Proposal §2, P3 and R8.6: the same input from several threads gives the same output.
    let mut rng = Rng(99);
    let (extractor, terms) = random_extractor(&mut rng, 99);
    let inputs: Vec<(String, CallOptions)> = (0..40)
        .map(|_| (text(&mut rng, &terms), random_call(&mut rng)))
        .collect();
    let run_all = || {
        inputs
            .iter()
            .map(|(text, call)| extractor.match_text(text, call).unwrap())
            .collect::<Vec<_>>()
    };
    let expected = run_all();
    std::thread::scope(|scope| {
        let handles: Vec<_> = (0..8).map(|_| scope.spawn(run_all)).collect();
        for handle in handles {
            assert_eq!(handle.join().unwrap(), expected);
        }
    });
}

#[test]
fn output_never_depends_on_hash_order() {
    // R8.6: names, category filters and stopwords are only looked up, never iterated to make
    // output. Different names and different set insertion orders give the same groups.
    for seed in 0..20 {
        let mut rng = Rng(300 + seed);
        let build = random_build(&mut rng);
        let (first, terms) = store(seed, &build);
        let (second, more) = store(seed + 100, &build);
        let first = Arc::new(Vocabulary::new(first).unwrap());
        let second = Arc::new(Vocabulary::new(second).unwrap());
        let terms: Vec<String> = terms.into_iter().chain(more).collect();
        let categories: Vec<String> = (0..10).map(|i| format!("T90{i}")).collect();
        let make = |names: [&str; 2], reverse: bool| {
            let ordered = |items: &[String]| -> Vec<String> {
                let mut items = items.to_vec();
                if reverse {
                    items.reverse();
                }
                items
            };
            let filter: HashSet<String> = ordered(&categories[..6]).into_iter().collect();
            let stopwords: Vec<String> = STOPWORDS.iter().map(|w| (*w).to_owned()).collect();
            let options = SourceOptions {
                accepted_categories: Some(filter),
                threshold: 0.5,
                ..Default::default()
            };
            Extractor::builder()
                .span_rules(SpanRules {
                    stopwords: collect_stopwords(ordered(&stopwords)),
                    ..Default::default()
                })
                .source(single(Arc::clone(&first), names[0], options.clone()))
                .source(single(Arc::clone(&second), names[1], options))
                .build()
                .unwrap()
        };
        let a = make(["a", "b"], false);
        let b = make(["zeta.9", "Alpha-0"], true);
        for _ in 0..10 {
            let text = text(&mut rng, &terms);
            let call = random_call(&mut rng);
            assert_eq!(
                a.match_text(&text, &call).unwrap(),
                b.match_text(&text, &call).unwrap()
            );
        }
    }
}

// ---------------------------------------------------------------------------------------------
// Cross-source modes (proposal §4).

fn vocab(terms: &[(&str, &str)]) -> Arc<Vocabulary> {
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    for (term, concept) in terms {
        builder.add_term(term, concept, false);
    }
    Arc::new(Vocabulary::new(builder.build()).unwrap())
}

fn spans_of(extractor: &Extractor, text: &str) -> Vec<(usize, usize, usize)> {
    extractor
        .match_text(text, &CallOptions::default())
        .unwrap()
        .into_iter()
        .map(|g| (g.source, g.entries[0].start, g.entries[0].end))
        .collect()
}

/// Sources with two-token windows, so only the spans each test names can match.
fn with_mode(sources: &[(&Arc<Vocabulary>, &str)], mode: Option<CrossSource>) -> Extractor {
    let mut builder = Extractor::builder().cross_source(mode);
    for (vocabulary, name) in sources {
        let options = SourceOptions {
            threshold: 0.5,
            window: 2,
            ..Default::default()
        };
        builder = builder.source(single(Arc::clone(vocabulary), name, options));
    }
    builder.build().unwrap()
}

#[test]
fn cross_source_modes_rank_score_length_and_source_order() {
    // Proposal §4. "amber spindle" is an exact, shorter match in a; "spindle cindex" is a
    // fuzzier, longer match in b. They overlap on "spindle".
    let a = vocab(&[("amber spindle", "C9000001")]);
    let b = vocab(&[("spindle cindex", "C9000002")]);
    let text = "amber spindle cinder";
    let exact = (0, 13);
    let fuzzy = (6, 20);
    let tag = |source, (start, end)| (source, start, end);
    // Within each source only: both survive, in source order.
    assert_eq!(
        spans_of(&with_mode(&[(&a, "a"), (&b, "b")], None), text),
        [tag(0, exact), tag(1, fuzzy)]
    );
    for (mode, ab, ba) in [
        // Score: the exact match wins whichever source declares it.
        (CrossSource::Score, tag(0, exact), tag(1, exact)),
        // Length: the longer, fuzzier match wins.
        (CrossSource::Length, tag(1, fuzzy), tag(0, fuzzy)),
        // Source order: the first source wins.
        (CrossSource::SourceOrder, tag(0, exact), tag(0, fuzzy)),
    ] {
        assert_eq!(
            spans_of(&with_mode(&[(&a, "a"), (&b, "b")], Some(mode)), text),
            [ab],
            "{mode:?}"
        );
        assert_eq!(
            spans_of(&with_mode(&[(&b, "b"), (&a, "a")], Some(mode)), text),
            [ba],
            "{mode:?}"
        );
    }
}

#[test]
fn cross_source_ties_go_to_source_order_then_generation_order() {
    // Proposal §4: the sort is stable over sources in declaration order, each in generation
    // order. "ox ab" and "ab ox" are both exact and five characters long, so they tie.
    let both = vocab(&[("ox ab", "C9000001"), ("ab ox", "C9000002")]);
    let later = vocab(&[("ab ox", "C9000002")]);
    let earlier = vocab(&[("ox ab", "C9000001")]);
    let text = "ox ab ox";
    for mode in [CrossSource::Score, CrossSource::Length] {
        // One source: the span generated first wins.
        assert_eq!(
            spans_of(&with_mode(&[(&both, "x")], Some(mode)), text),
            [(0, 0, 5)]
        );
        // Two sources: source order comes before generation order.
        assert_eq!(
            spans_of(
                &with_mode(&[(&later, "l"), (&earlier, "e")], Some(mode)),
                text
            ),
            [(0, 3, 8)]
        );
        // The same vocabulary twice: every tie goes to the first source.
        assert_eq!(
            spans_of(&with_mode(&[(&both, "x"), (&both, "y")], Some(mode)), text),
            [(0, 0, 5)]
        );
    }
}

#[test]
fn cross_source_output_is_a_greedy_pass_over_all_groups() {
    // Proposal §4: a mode replaces the within-source pass. Its output equals sorting every
    // group from every source (best_match off) by the mode's key and keeping disjoint spans.
    let modes = [
        CrossSource::Score,
        CrossSource::Length,
        CrossSource::SourceOrder,
    ];
    let mut kept_total = 0;
    for seed in 0..40 {
        let mut rng = Rng(5000 + seed);
        let (base, terms) = random_extractor(&mut rng, seed);
        let mode = modes[rng.below(3)];
        let mut builder = Extractor::builder()
            .span_rules(base.span_rules().clone())
            .cross_source(Some(mode));
        for k in 0..base.source_count() {
            let mut options = base.source_options(k).unwrap().clone();
            if mode == CrossSource::Score {
                options.measure = Measure::Jaccard;
            }
            let vocabulary = Arc::clone(base.vocabulary(k).unwrap());
            builder = builder.source(single(vocabulary, base.source_name(k).unwrap(), options));
        }
        let extractor = builder.build().unwrap();
        for _ in 0..15 {
            let text = text(&mut rng, &terms);
            let ignore_syntax = rng.chance(25);
            let all = extractor
                .match_text(
                    &text,
                    &CallOptions {
                        best_match: false,
                        ignore_syntax,
                    },
                )
                .unwrap();
            let kept = extractor
                .match_text(
                    &text,
                    &CallOptions {
                        best_match: true,
                        ignore_syntax,
                    },
                )
                .unwrap();
            let key = |g: &SourceGroup| {
                let top = &g.entries[0];
                let length = text[top.start..top.end].chars().count();
                (g.source, top.similarity, length)
            };
            let mut expected = all.clone();
            expected.sort_by(|a, b| {
                let (a_source, a_score, a_length) = key(a);
                let (b_source, b_score, b_length) = key(b);
                let by_score = b_score.total_cmp(&a_score);
                let by_length = b_length.cmp(&a_length);
                let own = extractor
                    .source_options(a_source)
                    .unwrap()
                    .overlapping_criteria;
                match mode {
                    CrossSource::Score => by_score.then(by_length),
                    CrossSource::Length => by_length.then(by_score),
                    CrossSource::SourceOrder => a_source.cmp(&b_source).then(match own {
                        OverlappingCriteria::Score => by_score.then(by_length),
                        OverlappingCriteria::Length => by_length.then(by_score),
                    }),
                }
            });
            let mut taken: Vec<(usize, usize)> = Vec::new();
            expected.retain(|g| {
                let (start, end) = (g.entries[0].start, g.entries[0].end);
                if taken.iter().any(|&(s, e)| s < end && start < e) {
                    return false;
                }
                taken.push((start, end));
                true
            });
            assert_eq!(kept, expected, "seed {seed}, {mode:?}");
            kept_total += kept.len();
        }
    }
    assert!(kept_total > 500, "only {kept_total} groups kept");
}

#[test]
fn score_mode_needs_one_measure() {
    // Task decision 3: scores of different measures aren't comparable.
    let a = vocab(&[("amber", "C9000001")]);
    let make = |mode, measure| {
        Extractor::builder()
            .cross_source(mode)
            .source(Source::new(Arc::clone(&a)).named("a"))
            .source(
                Source::new(Arc::clone(&a))
                    .named("b")
                    .with_options(SourceOptions {
                        measure,
                        ..Default::default()
                    }),
            )
            .build()
    };
    assert_eq!(
        make(Some(CrossSource::Score), Measure::Dice).err(),
        Some(ExtractorError::MixedMeasures)
    );
    assert!(make(Some(CrossSource::Score), Measure::Jaccard).is_ok());
    assert!(make(Some(CrossSource::Length), Measure::Dice).is_ok());
    assert!(make(Some(CrossSource::SourceOrder), Measure::Dice).is_ok());
    assert!(make(None, Measure::Dice).is_ok());
    assert_eq!("source_order".parse(), Ok(CrossSource::SourceOrder));
    assert!("sources".parse::<CrossSource>().is_err());
}

// ---------------------------------------------------------------------------------------------
// Names and build checks (proposal §3, task decision 10).

#[test]
fn names_are_checked_when_the_extractor_is_built() {
    let a = vocab(&[("amber", "C9000001")]);
    let build = |names: &[&str]| {
        names
            .iter()
            .fold(Extractor::builder(), |builder, name| {
                builder.source(Source::new(Arc::clone(&a)).named(*name))
            })
            .build()
    };
    let extractor = build(&["umls", "UMLS2025", "geo-names_1.0", "_", "9"]).unwrap();
    assert_eq!(
        extractor.source_names().collect::<Vec<_>>(),
        ["umls", "UMLS2025", "geo-names_1.0", "_", "9"]
    );
    assert_eq!(extractor.source_name(1), Some("UMLS2025"));
    assert_eq!(extractor.source_name(5), None);
    for bad in ["", "umls:2025", "a b", "é", "a/b", "tab\t"] {
        assert_eq!(
            build(&["ok", bad]).err(),
            Some(ExtractorError::InvalidName {
                position: 2,
                name: bad.to_owned()
            }),
            "{bad:?}"
        );
    }
    assert_eq!(
        build(&["umls", "geo", "UMLS"]).err(),
        Some(ExtractorError::DuplicateName {
            position: 3,
            name: "UMLS".to_owned()
        })
    );
    // A vocabulary built in memory stores no name.
    assert_eq!(
        Extractor::builder().source(Source::new(a)).build().err(),
        Some(ExtractorError::MissingName { position: 1 })
    );
}

#[test]
fn a_source_takes_its_stored_name_unless_given_one() {
    // Task: a source with no name takes the name stored in its index (M4 header).
    let dir = tempfile::tempdir().unwrap();
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    builder.add_term("amber", "C9000001", true);
    let pointer = dir.path().join("vocab.smo");
    build_index(&builder.build(), &pointer, Some("stored")).unwrap();
    let vocabulary = Arc::new(Vocabulary::open(&pointer, false).unwrap());
    assert_eq!(vocabulary.source_name().as_deref(), Some("stored"));
    assert_eq!(
        vocabulary.info().unwrap().source_name.as_deref(),
        Some("stored")
    );
    let extractor = Extractor::builder()
        .source(Source::new(Arc::clone(&vocabulary)))
        .source(Source::new(vocabulary).named("given"))
        .build()
        .unwrap();
    assert_eq!(
        extractor.source_names().collect::<Vec<_>>(),
        ["stored", "given"]
    );
}

#[test]
fn an_invalid_stored_name_asks_for_a_name_of_its_own() {
    // Review of M5, finding 1: indexes built before M5 may store any name. Such an index can't
    // name its source, and the error says how to fix it. Builds now refuse such names
    // (index_file.rs), so the old index is written with the test-only writer.
    use crate::index::{Index, Parts, write_index};
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    builder.add_term("amber", "C9000001", true);
    let store = builder.build();
    let bytes = write_index(
        &Parts::from_store(&store).unwrap(),
        store.options(),
        Some("UMLS 2025AA"),
        crate::VERSION,
    )
    .unwrap();
    let vocabulary = Arc::new(Vocabulary::in_memory(Index::from_written(bytes).unwrap()));
    assert_eq!(vocabulary.source_name().as_deref(), Some("UMLS 2025AA"));
    let error = Extractor::builder()
        .source(Source::new(Arc::clone(&vocabulary)))
        .build()
        .err()
        .unwrap();
    assert_eq!(
        error,
        ExtractorError::InvalidStoredName {
            position: 1,
            name: "UMLS 2025AA".into()
        }
    );
    assert!(
        error.to_string().contains("give the source a name"),
        "{error}"
    );
    let named = Extractor::builder()
        .source(Source::new(vocabulary).named("umls2025aa"))
        .build()
        .unwrap();
    assert_eq!(named.source_names().collect::<Vec<_>>(), ["umls2025aa"]);
}

#[test]
fn options_are_checked_when_the_extractor_is_built() {
    let lower = {
        let mut builder = ConceptStoreBuilder::new(BuildOptions {
            lowercase: true,
            ..Default::default()
        });
        builder.add_term("amber", "C9000001", true);
        Arc::new(Vocabulary::new(builder.build()).unwrap())
    };
    let build = |options: SourceOptions| {
        Extractor::builder()
            .source(
                Source::new(Arc::clone(&lower))
                    .named("low")
                    .with_options(options),
            )
            .build()
    };
    for threshold in [-0.1, 1.1, f64::NAN] {
        assert_eq!(
            build(SourceOptions {
                threshold,
                ..Default::default()
            })
            .err(),
            Some(ExtractorError::InvalidThreshold {
                source_name: "low".into()
            })
        );
    }
    assert_eq!(
        build(SourceOptions {
            keep_uppercase: true,
            ..Default::default()
        })
        .err(),
        Some(ExtractorError::Case {
            source_name: "low".into()
        })
    );
    assert!(build(SourceOptions::default()).is_ok());
}

#[test]
fn an_extractor_without_sources_matches_nothing() {
    // Maintainer's answer to M5 question 1: no sources is not an error. Tokens are still
    // checked, as they are for any extractor.
    let extractor = Extractor::builder().build().unwrap();
    assert_eq!(extractor.source_count(), 0);
    assert_eq!(extractor.source_names().count(), 0);
    for call in [
        CallOptions::default(),
        CallOptions {
            best_match: false,
            ignore_syntax: true,
        },
    ] {
        assert!(
            extractor
                .match_text("amber spindle", &call)
                .unwrap()
                .is_empty()
        );
    }
    let text = "amber spindle";
    let mut tokens = SimpleTokenizer.tokenize(text);
    tokens[1].start += 1;
    assert!(matches!(
        extractor.match_tokens(text, &tokens, &CallOptions::default()),
        Err(MatchError::Token(_))
    ));
    let cross = Extractor::builder()
        .cross_source(Some(CrossSource::Score))
        .build()
        .unwrap();
    assert!(
        cross
            .match_text(text, &CallOptions::default())
            .unwrap()
            .is_empty()
    );
}

// ---------------------------------------------------------------------------------------------
// Reload.

#[test]
fn a_shared_vocabulary_reloads_for_every_extractor_and_never_mixes_versions() {
    // Task: one reload() updates every extractor using the vocabulary, and a call takes a
    // snapshot at its start. Two sources share one vocabulary, so a call that mixed two
    // versions would report both concept IDs.
    let dir = tempfile::tempdir().unwrap();
    let pointer = dir.path().join("vocab.smo");
    let build = |concept: &str| {
        let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
        builder.add_term("amber spindle", concept, true);
        build_index(&builder.build(), &pointer, Some("v")).unwrap();
    };
    build("C9000001");
    let vocabulary = Arc::new(Vocabulary::open(&pointer, false).unwrap());
    let make = || {
        Extractor::builder()
            .source(Source::new(Arc::clone(&vocabulary)).named("one"))
            .source(Source::new(Arc::clone(&vocabulary)).named("two"))
            .build()
            .unwrap()
    };
    let (first, second) = (make(), make());
    let concepts = |extractor: &Extractor, text: &str| -> HashSet<String> {
        extractor
            .match_text(text, &CallOptions::default())
            .unwrap()
            .into_iter()
            .flat_map(|g| g.entries)
            .map(|e| e.concept_id)
            .collect()
    };
    assert_eq!(
        concepts(&first, "amber spindle"),
        HashSet::from(["C9000001".into()])
    );
    let long = "amber spindle, ".repeat(2000);
    let stop = std::sync::atomic::AtomicBool::new(false);
    std::thread::scope(|scope| {
        let reader = scope.spawn(|| {
            let mut calls = 0;
            while !stop.load(std::sync::atomic::Ordering::Relaxed) || calls == 0 {
                assert_eq!(
                    concepts(&first, &long).len(),
                    1,
                    "a call mixed two versions"
                );
                calls += 1;
            }
            calls
        });
        for round in 0..6 {
            build(if round % 2 == 0 {
                "C9000002"
            } else {
                "C9000001"
            });
            assert!(vocabulary.reload().unwrap());
        }
        stop.store(true, std::sync::atomic::Ordering::Relaxed);
        assert!(reader.join().unwrap() > 0);
    });
    build("C9000003");
    assert!(vocabulary.reload().unwrap());
    assert!(!vocabulary.reload().unwrap());
    for extractor in [&first, &second] {
        assert_eq!(
            concepts(extractor, "amber spindle"),
            HashSet::from(["C9000003".into()])
        );
    }
}

// ---------------------------------------------------------------------------------------------
// Errors (R12.2).

#[test]
fn errors_contain_no_input_text() {
    // R12.2, with M4's approach: recognizable words in the vocabulary and the text must not
    // appear in any error message.
    const SECRET: &str = "zanzibarquux";
    let mut builder = ConceptStoreBuilder::new(BuildOptions {
        lowercase: true,
        ..Default::default()
    });
    builder.add_term(SECRET, "C9000001", true);
    let vocabulary = Arc::new(Vocabulary::new(builder.build()).unwrap());
    let text = format!("{SECRET} {SECRET}");
    let mut messages = Vec::new();
    let named = |name: &str, options: SourceOptions| {
        Extractor::builder()
            .source(
                Source::new(Arc::clone(&vocabulary))
                    .named(name)
                    .with_options(options),
            )
            .build()
    };
    for options in [
        SourceOptions {
            threshold: 3.0,
            ..Default::default()
        },
        SourceOptions {
            keep_uppercase: true,
            ..Default::default()
        },
    ] {
        messages.push(named("ok", options).err().unwrap().to_string());
    }
    messages.push(
        named("a:b", SourceOptions::default())
            .err()
            .unwrap()
            .to_string(),
    );
    messages.push(
        Extractor::builder()
            .source(Source::new(Arc::clone(&vocabulary)))
            .build()
            .err()
            .unwrap()
            .to_string(),
    );
    let extractor = named("ok", SourceOptions::default()).unwrap();
    let mut tokens = SimpleTokenizer.tokenize(&text);
    tokens[1].start += 1;
    messages.push(
        extractor
            .match_tokens(&text, &tokens, &CallOptions::default())
            .unwrap_err()
            .to_string(),
    );
    assert_eq!(messages.len(), 5);
    for message in messages {
        assert!(!message.to_lowercase().contains(SECRET), "{message}");
    }
}

// ---------------------------------------------------------------------------------------------
// Measurements for the M5 notes.

/// One extractor with 1, 2 and 4 sources against the same number of separate matchers, on
/// synthetic vocabularies. Run with:
/// `cargo test --release -p speed-metal-oxide --lib -- --ignored --nocapture timing_sources`
#[test]
#[ignore = "timing; run in release mode for the M5 notes"]
fn timing_sources() {
    use std::time::Instant;
    const TERMS: usize = 50_000;
    const DOCUMENTS: usize = 300;
    const ROUNDS: usize = 3;
    let build = BuildOptions {
        lowercase: true,
        ..Default::default()
    };
    let seeds = [11, 22, 33, 44];
    let mut terms = Vec::new();
    let mut vocabularies = Vec::new();
    for seed in seeds {
        let (vocab_store, vocab_terms) = vocabulary(&mut Rng(seed), TERMS, build.clone());
        terms.extend(vocab_terms);
        vocabularies.push(Arc::new(Vocabulary::new(vocab_store).unwrap()));
    }
    let mut rng = Rng(5);
    let documents: Vec<String> = (0..DOCUMENTS)
        .map(|_| {
            (0..25)
                .map(|_| text(&mut rng, &terms))
                .collect::<Vec<_>>()
                .join(" . ")
        })
        .collect();
    let tokens = documents
        .iter()
        .map(|d| SimpleTokenizer.tokenize(d).len())
        .sum::<usize>();
    println!(
        "{TERMS} terms per vocabulary, {DOCUMENTS} documents, {} tokens per document on average, \
         best of {ROUNDS} rounds",
        tokens / DOCUMENTS
    );
    println!("| sources | one extractor ms/doc | separate matchers ms/doc | ratio |");
    println!("|---:|---:|---:|---:|");
    let best = |work: &dyn Fn() -> usize| {
        (0..ROUNDS)
            .map(|_| {
                let start = Instant::now();
                let groups = work();
                (
                    start.elapsed().as_secs_f64() * 1e3 / DOCUMENTS as f64,
                    groups,
                )
            })
            .min_by(|a, b| a.0.total_cmp(&b.0))
            .unwrap()
    };
    for n in [1, 2, 4] {
        let extractor = (0..n)
            .fold(Extractor::builder(), |builder, k| {
                builder.source(Source::new(Arc::clone(&vocabularies[k])).named(format!("v{k}")))
            })
            .build()
            .unwrap();
        let matchers: Vec<Matcher> = seeds[..n]
            .iter()
            .map(|&seed| Matcher::new(vocabulary(&mut Rng(seed), TERMS, build.clone()).0).unwrap())
            .collect();
        let call = CallOptions::default();
        let options = MatchOptions::default();
        let (together, found) = best(&|| {
            documents
                .iter()
                .map(|d| extractor.match_text(d, &call).unwrap().len())
                .sum()
        });
        let (apart, expected) = best(&|| {
            documents
                .iter()
                .map(|d| {
                    matchers
                        .iter()
                        .map(|m| m.match_text(d, &options).unwrap().len())
                        .sum::<usize>()
                })
                .sum()
        });
        assert_eq!(found, expected);
        println!(
            "| {n} | {together:.3} | {apart:.3} | {:.3} |",
            together / apart
        );
    }
}
