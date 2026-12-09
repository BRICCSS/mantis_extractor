//! Long-running parallel tests (R7.1, R2.7). Ignored by default; run with
//! `cargo test -p speed-metal-oxide --release --test parallel -- --ignored --nocapture`.
//! See tools/retrieval-eval/README.md for the scaling measurements.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Barrier};
use std::thread;
use std::time::{Duration, Instant};

use speed_metal_oxide::{
    BuildOptions, ConceptStore, ConceptStoreBuilder, MatchGroup, MatchOptions, Matcher, Measure,
    RetrievalAlgorithm, build_index,
};
use tempfile::tempdir;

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

/// A synthetic vocabulary of about `terms` terms, and texts that mention its terms with typos.
fn vocabulary(seed: u64, terms: usize, concept_prefix: &str) -> (ConceptStore, Vec<String>) {
    let mut rng = Rng(seed);
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    let mut all = Vec::new();
    for i in 0..terms {
        let text = (0..1 + rng.below(3))
            .map(|_| word(&mut rng))
            .collect::<Vec<_>>()
            .join(" ");
        // Always C plus seven digits, inside the synthetic range C9000001-C9999999.
        let width = 8 - concept_prefix.len();
        let concept = format!("{concept_prefix}{:0width$}", 1 + rng.below(terms / 2));
        builder.add_term(&text, &concept, i % 3 == 0);
        builder.add_category(&concept, &format!("T9{:02}", rng.below(20)));
        all.push(text);
    }
    let texts = (0..60)
        .map(|_| {
            (0..40)
                .map(|_| {
                    let mut w = if rng.below(3) == 0 {
                        all[rng.below(all.len())].clone()
                    } else {
                        word(&mut rng)
                    };
                    if rng.below(5) == 0 {
                        w.push('x');
                    }
                    w
                })
                .collect::<Vec<_>>()
                .join(" ")
        })
        .collect();
    (builder.build(), texts)
}

fn option_grid() -> Vec<MatchOptions> {
    [
        (Measure::Jaccard, 0.7),
        (Measure::Dice, 0.8),
        (Measure::Cosine, 0.9),
        (Measure::Overlap, 1.0),
    ]
    .into_iter()
    .map(|(measure, threshold)| MatchOptions {
        measure,
        threshold,
        ..Default::default()
    })
    .collect()
}

/// Every (options, text) result, in a fixed order.
fn match_all(matcher: &Matcher, texts: &[String]) -> Vec<Vec<MatchGroup>> {
    let mut out = Vec::new();
    for options in option_grid() {
        for text in texts {
            out.push(matcher.match_text(text, &options).unwrap());
        }
    }
    out
}

fn built(dir: &Path, seed: u64, terms: usize) -> (PathBuf, Vec<String>) {
    let (store, texts) = vocabulary(seed, terms, "C9");
    let pointer = dir.join("shared.smo");
    build_index(&store, &pointer, None).unwrap();
    (pointer, texts)
}

#[test]
#[ignore = "long-running; see tools/retrieval-eval/README.md"]
fn threads_share_one_matcher() {
    // R7.1, R2.7: many threads matching through one Matcher get single-thread results.
    let dir = tempdir().unwrap();
    let (pointer, texts) = built(dir.path(), 1, 30_000);
    let threads = thread::available_parallelism()
        .map_or(8, |n| n.get())
        .max(8);
    for algorithm in [RetrievalAlgorithm::CpMerge, RetrievalAlgorithm::Faerie] {
        let matcher = Arc::new(
            Matcher::open(&pointer, false)
                .unwrap()
                .with_retrieval(algorithm),
        );
        let expected = Arc::new(match_all(&matcher, &texts));
        let texts = Arc::new(texts.clone());
        let start = Arc::new(Barrier::new(threads));
        let started = Instant::now();
        let workers: Vec<_> = (0..threads)
            .map(|t| {
                let (matcher, expected, texts, start) = (
                    Arc::clone(&matcher),
                    Arc::clone(&expected),
                    Arc::clone(&texts),
                    Arc::clone(&start),
                );
                thread::spawn(move || {
                    start.wait();
                    // Each thread walks the cases in its own rotated order, three times.
                    let options = option_grid();
                    let n = options.len() * texts.len();
                    for round in 0..3 {
                        for k in 0..n {
                            let case = (k + t * 7 + round * 13) % n;
                            let (o, x) = (case / texts.len(), case % texts.len());
                            let found = matcher.match_text(&texts[x], &options[o]).unwrap();
                            assert_eq!(found, expected[case], "thread {t}, case {case}");
                        }
                    }
                })
            })
            .collect();
        for worker in workers {
            worker.join().unwrap();
        }
        println!(
            "{algorithm:?}: {threads} threads x 3 rounds x {} cases in {:.1} s",
            expected.len(),
            started.elapsed().as_secs_f64()
        );
    }
}

/// Child side of `processes_share_one_index_file`. Does nothing unless the parent set the
/// environment.
#[test]
#[ignore = "child process of processes_share_one_index_file"]
fn child_matches_shared_index() {
    let (Ok(pointer), Ok(out)) = (
        std::env::var("SMO_PARALLEL_POINTER"),
        std::env::var("SMO_PARALLEL_OUT"),
    ) else {
        return;
    };
    let texts: Vec<String> = std::fs::read_to_string(std::env::var("SMO_PARALLEL_TEXTS").unwrap())
        .unwrap()
        .lines()
        .map(str::to_owned)
        .collect();
    let matcher = Matcher::open(&pointer, false).unwrap();
    let mut results = String::new();
    for _ in 0..3 {
        results = format!("{:?}", match_all(&matcher, &texts));
    }
    std::fs::write(out, results).unwrap();
}

#[test]
#[ignore = "long-running; see tools/retrieval-eval/README.md"]
fn processes_share_one_index_file() {
    // R7.1: several processes opening one index file at once get single-process results.
    let dir = tempdir().unwrap();
    let (pointer, texts) = built(dir.path(), 2, 30_000);
    let texts_file = dir.path().join("texts.txt");
    std::fs::write(&texts_file, texts.join("\n")).unwrap();
    let expected = format!(
        "{:?}",
        match_all(&Matcher::open(&pointer, false).unwrap(), &texts)
    );
    let exe = std::env::current_exe().unwrap();
    let processes = 8;
    let children: Vec<_> = (0..processes)
        .map(|i| {
            let out = dir.path().join(format!("out{i}.txt"));
            let child = Command::new(&exe)
                .args([
                    "--ignored",
                    "--exact",
                    "child_matches_shared_index",
                    "--test-threads",
                    "1",
                ])
                .env("SMO_PARALLEL_POINTER", &pointer)
                .env("SMO_PARALLEL_TEXTS", &texts_file)
                .env("SMO_PARALLEL_OUT", &out)
                .spawn()
                .unwrap();
            (child, out)
        })
        .collect();
    for (mut child, out) in children {
        assert!(child.wait().unwrap().success());
        let found = std::fs::read_to_string(&out).unwrap();
        assert!(
            found == expected,
            "process output differs: {}",
            out.display()
        );
    }
    println!("{processes} processes agree with the single-process results");
}

#[test]
#[ignore = "long-running; see tools/retrieval-eval/README.md"]
fn reload_while_matching() {
    // R7.1, R2.10: in-flight matches finish on the old index, later ones use the new one, and
    // nothing fails while the pointer is swapped.
    let dir = tempdir().unwrap();
    let pointer = dir.path().join("reload.smo");
    let (old_store, texts) = vocabulary(3, 20_000, "C91");
    build_index(&old_store, &pointer, None).unwrap();
    let probe = texts[0].clone();
    let options = MatchOptions::default();
    let old = Matcher::new(old_store)
        .unwrap()
        .match_text(&probe, &options)
        .unwrap();
    let new_store = || vocabulary(3, 20_000, "C92").0;
    let new = Matcher::new(new_store())
        .unwrap()
        .match_text(&probe, &options)
        .unwrap();
    assert!(!old.is_empty() && old != new);

    for algorithm in [RetrievalAlgorithm::CpMerge, RetrievalAlgorithm::Faerie] {
        build_index(&vocabulary(3, 20_000, "C91").0, &pointer, None).unwrap();
        let matcher = Arc::new(
            Matcher::open(&pointer, false)
                .unwrap()
                .with_retrieval(algorithm),
        );
        let stop = Arc::new(AtomicBool::new(false));
        let threads = 8;
        let workers: Vec<_> = (0..threads)
            .map(|_| {
                let (matcher, stop, probe, options) = (
                    Arc::clone(&matcher),
                    Arc::clone(&stop),
                    probe.clone(),
                    options.clone(),
                );
                thread::spawn(move || {
                    let mut seen = Vec::new();
                    while !stop.load(Ordering::Relaxed) {
                        let begun = Instant::now();
                        let found = matcher.match_text(&probe, &options).unwrap();
                        seen.push((begun, Instant::now(), found));
                    }
                    seen
                })
            })
            .collect();
        thread::sleep(Duration::from_millis(300));
        build_index(&new_store(), &pointer, None).unwrap();
        let before = Instant::now();
        assert!(matcher.reload().unwrap());
        let after = Instant::now();
        thread::sleep(Duration::from_millis(300));
        stop.store(true, Ordering::Relaxed);

        let mut tally = BTreeMap::<&str, usize>::new();
        for worker in workers {
            for (begun, ended, found) in worker.join().unwrap() {
                let which = if found == old {
                    "old"
                } else if found == new {
                    "new"
                } else {
                    panic!("a match during reload returned neither index's result");
                };
                if ended < before {
                    assert_eq!(which, "old", "a match that ended before reload");
                }
                if begun > after {
                    assert_eq!(which, "new", "a match that began after reload returned");
                }
                *tally.entry(which).or_default() += 1;
            }
        }
        println!("{algorithm:?}: matches during reload test: {tally:?}");
        assert!(tally.get("old").is_some_and(|&n| n > 0));
        assert!(tally.get("new").is_some_and(|&n| n > 0));
    }
}
