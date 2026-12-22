//! Parallel scaling (M8 step 6) and large-index measurements (step 7). Correctness under
//! threads, processes and reload is tested by the ignored tests in
//! `crates/core/tests/parallel.rs`; these commands measure throughput and check that every
//! thread and process returns the single-thread results.

use std::hash::{DefaultHasher, Hash, Hasher};
use std::sync::{Arc, Barrier};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

use mantis_extractor::{Matcher, Measure, RetrievalAlgorithm};

use crate::mem::{delta, memory, mib};
use crate::texts::{self, Counts};
use crate::{Args, RETRIEVERS, child, fields, options, retrieval, write_out};

fn abstracts(args: &Args) -> Result<Vec<String>, String> {
    let n = args.usize("--abstracts", 50)?;
    Ok(texts::medmentions(
        &args.path("--medmentions")?,
        Counts {
            title: 0,
            abstracts: n,
            long: 0,
        },
    )?
    .abstracts)
}

/// A digest of every result, to compare threads and processes with one thread.
fn digest(matcher: &Matcher, docs: &[String], threshold: f64) -> Result<u64, String> {
    let options = options(Measure::Jaccard, threshold);
    let mut hasher = DefaultHasher::new();
    for doc in docs {
        let groups = matcher
            .match_text(doc, &options)
            .map_err(|e| e.to_string())?;
        format!("{groups:?}").hash(&mut hasher);
    }
    Ok(hasher.finish())
}

fn thread_counts(args: &Args) -> Vec<usize> {
    let cores = std::thread::available_parallelism().map_or(8, |n| n.get());
    let max = args.usize("--max", cores).unwrap_or(cores);
    [1, 2, 4, 8, 16, 24, 32]
        .into_iter()
        .filter(|&n| n <= max)
        .collect()
}

/// The retrievers `threads` runs: the one `--retrieval` names, or all of them.
fn chosen_retrievers(args: &Args) -> Result<Vec<(RetrievalAlgorithm, &'static str)>, String> {
    match args.get("--retrieval") {
        None => Ok(RETRIEVERS.to_vec()),
        Some(name) => {
            let algorithm = retrieval(name)?;
            Ok(RETRIEVERS
                .into_iter()
                .filter(|&(a, _)| a == algorithm)
                .collect())
        }
    }
}

/// The key of a retriever in the machine-readable lines, as `--retrieval` spells it.
fn retriever_key(algorithm: RetrievalAlgorithm) -> &'static str {
    match algorithm {
        RetrievalAlgorithm::CpMerge => "cpmerge",
        _ => "automatic",
    }
}

/// Fail if the retrievers' digests differ: every retrieval algorithm gives the same results
/// (the `RetrievalAlgorithm` docs), so a difference is a bug. Names the retrievers only.
fn check_same_results(digests: &[(&str, u64)]) -> Result<(), String> {
    if let Some(&(first, expected)) = digests.first()
        && let Some(&(other, _)) = digests.iter().find(|&&(_, d)| d != expected)
    {
        return Err(format!("{first} and {other} give different results"));
    }
    Ok(())
}

/// Throughput of one shared Matcher at 1, 2, 4, ... threads, for each retriever
/// (`--retrieval` for one). Prints one machine-readable `x9` line per row, with the digest of
/// every result, and checks that the retrievers' digests are equal when more than one runs.
pub fn cmd_threads(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let label = args.req("--label")?;
    let threshold = args.threshold()?;
    let retrievers = chosen_retrievers(args)?;
    let docs = Arc::new(abstracts(args)?);
    let mut out = format!(
        "### Threads, {label}\n\nOne Matcher shared by every thread; each thread matches all {} abstracts once (Jaccard {threshold}). Every thread's results equal the single-thread results.\n\n| Retriever | Threads | Documents/s | Speed-up | Efficiency |\n|---|---:|---:|---:|---:|\n",
        docs.len()
    );
    let mut lines = Vec::new();
    let mut digests = Vec::new();
    for (algorithm, name) in retrievers {
        let matcher = Arc::new(
            Matcher::open(&pointer, false)
                .map_err(|e| e.to_string())?
                .with_retrieval(algorithm),
        );
        let expected = digest(&matcher, &docs, threshold)?;
        let mut base = 0.0;
        for threads in thread_counts(args) {
            let start = Arc::new(Barrier::new(threads + 1));
            let workers: Vec<_> = (0..threads)
                .map(|_| {
                    let (matcher, docs, start) =
                        (Arc::clone(&matcher), Arc::clone(&docs), Arc::clone(&start));
                    std::thread::spawn(move || {
                        start.wait();
                        digest(&matcher, &docs, threshold)
                    })
                })
                .collect();
            start.wait();
            let began = Instant::now();
            for worker in workers {
                if worker.join().map_err(|_| "thread panicked")?? != expected {
                    return Err(format!("{name}: a thread's results differ"));
                }
            }
            let seconds = began.elapsed().as_secs_f64();
            let rate = (threads * docs.len()) as f64 / seconds;
            if base == 0.0 {
                base = rate;
            }
            out.push_str(&format!(
                "| {name} | {threads} | {rate:.1} | {:.2} | {:.0}% |\n",
                rate / base,
                100.0 * rate / base / threads as f64
            ));
            lines.push(format!(
                "x9 retriever={} threads={threads} documents={} seconds={seconds:.6} docs_per_second={rate:.3} digest={expected}",
                retriever_key(algorithm),
                docs.len(),
            ));
            eprintln!("[{label}] {name} {threads} threads: {rate:.1} documents/s");
        }
        digests.push((name, expected));
    }
    check_same_results(&digests)?;
    out.push('\n');
    out.push_str(&lines.join("\n"));
    out.push('\n');
    write_out(args, &out)
}

fn now_ms() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0.0, |d| d.as_secs_f64() * 1e3)
}

/// Child: open the index, warm up, wait for the common start time, match every abstract once.
pub fn cmd_process_worker(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let start_at: f64 = args
        .req("--start-at")?
        .parse()
        .map_err(|_| "bad --start-at")?;
    let docs = abstracts(args)?;
    let threshold = args.threshold()?;
    let matcher = Matcher::open(&pointer, false).map_err(|e| e.to_string())?;
    digest(&matcher, &docs[..docs.len().min(5)], threshold)?;
    while now_ms() < start_at {
        std::thread::yield_now();
    }
    let result = digest(&matcher, &docs, threshold)?;
    let m = memory();
    println!(
        "end={:.1} digest={result} resident={:.1} private={:.1}",
        now_ms(),
        mib(m.resident),
        mib(m.private)
    );
    Ok(())
}

/// Throughput of 1, 2, 4, ... processes sharing one index file (default retriever).
pub fn cmd_processes(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let label = args.req("--label")?;
    let docs = abstracts(args)?;
    let threshold = args.threshold()?;
    let threshold_arg = threshold.to_string();
    let expected = digest(
        &Matcher::open(&pointer, false).map_err(|e| e.to_string())?,
        &docs,
        threshold,
    )?;
    let mut out = format!(
        "### Processes, {label}\n\nEach process opens the same index file (trusted), warms up, then all start together and match all {} abstracts once (Jaccard {threshold}, default retriever). Every process's results equal the single-process results. Memory is per process, in MiB.\n\n| Processes | Documents/s | Speed-up | Efficiency | Resident per process | Private per process |\n|---:|---:|---:|---:|---:|---:|\n",
        docs.len()
    );
    let mut base = 0.0;
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let medmentions = args.req("--medmentions")?;
    let count = docs.len().to_string();
    let index = pointer.to_str().ok_or("index path")?;
    for processes in thread_counts(args) {
        // Leave time for every process to open and warm up before the common start.
        let start_at = now_ms() + 3000.0 + 100.0 * processes as f64;
        let start_arg = format!("{start_at:.0}");
        let children = (0..processes)
            .map(|_| {
                std::process::Command::new(&exe)
                    .args([
                        "process-worker",
                        "--index",
                        index,
                        "--medmentions",
                        medmentions,
                        "--abstracts",
                        &count,
                        "--start-at",
                        &start_arg,
                        "--threshold",
                        &threshold_arg,
                    ])
                    .stdout(std::process::Stdio::piped())
                    .spawn()
                    .map_err(|e| e.to_string())
            })
            .collect::<Result<Vec<_>, _>>()?;
        let mut last_end = start_at;
        let (mut resident, mut private) = (0.0, 0.0);
        for child in children {
            let output = child.wait_with_output().map_err(|e| e.to_string())?;
            if !output.status.success() {
                return Err("a worker process failed".into());
            }
            let line = String::from_utf8_lossy(&output.stdout);
            let f = fields(line.lines().last().unwrap_or_default());
            // The digest is a u64; compare it as text so no precision is lost.
            let same = line
                .split_whitespace()
                .any(|kv| kv == format!("digest={expected}"));
            if !same {
                return Err(format!("{processes} processes: a process's results differ"));
            }
            last_end = last_end.max(f.get("end").copied().unwrap_or(f64::NAN));
            resident += f.get("resident").copied().unwrap_or(f64::NAN);
            private += f.get("private").copied().unwrap_or(f64::NAN);
        }
        let rate = (processes * docs.len()) as f64 / ((last_end - start_at) / 1e3);
        if base == 0.0 {
            base = rate;
        }
        out.push_str(&format!(
            "| {processes} | {rate:.1} | {:.2} | {:.0}% | {:.1} | {:.1} |\n",
            rate / base,
            100.0 * rate / base / processes as f64,
            resident / processes as f64,
            private / processes as f64,
        ));
        eprintln!("[{label}] {processes} processes: {rate:.1} documents/s");
    }
    write_out(args, &out)
}

/// Child: open (validated or trusted), then match abstracts. Prints one line.
pub fn cmd_open_probe(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let validate = args.req("--validate")? == "1";
    let algorithm = retrieval(args.get("--retrieval").unwrap_or("cpmerge"))?;
    let threshold = args.threshold()?;
    let docs = abstracts(args)?;
    let before = memory();
    let started = Instant::now();
    let matcher = Matcher::open(&pointer, validate)
        .map_err(|e| e.to_string())?
        .with_retrieval(algorithm);
    let open_ms = started.elapsed().as_secs_f64() * 1e3;
    let opened = memory();
    let started = Instant::now();
    digest(&matcher, &docs, threshold)?;
    let rate = docs.len() as f64 / started.elapsed().as_secs_f64();
    let after = memory();
    println!(
        "open_ms={open_ms:.1} open_private={:.2} open_resident={:.1} rate={rate:.2} private={:.1} resident={:.1}",
        delta(opened.private, before.private),
        delta(opened.resident, before.resident),
        mib(after.private),
        mib(after.resident),
    );
    Ok(())
}

/// Open time and memory of a large index, validated and trusted, each in new processes.
pub fn cmd_large(args: &Args) -> Result<(), String> {
    let pointer = args.req("--index")?;
    let label = args.req("--label")?;
    let medmentions = args.req("--medmentions")?;
    let count = args.usize("--abstracts", 50)?.to_string();
    let reps = args.usize("--reps", 3)?;
    let threshold = args.threshold()?;
    let threshold_arg = threshold.to_string();
    let mut out = format!(
        "### Open and memory, {label}\n\nMedian of {reps} new processes each. The page cache holds the file (warm). Matching: {count} MedMentions abstracts, Jaccard {threshold}. Memory in MiB: private is heap, resident includes mapped index pages.\n\n| Retriever | Open | Open ms | Private added by open | Resident added by open | Documents/s | Private after matching | Resident after matching |\n|---|---|---:|---:|---:|---:|---:|---:|\n"
    );
    for (_, name) in RETRIEVERS {
        let retriever = name.to_lowercase();
        for validate in ["1", "0"] {
            let mut runs = Vec::new();
            for _ in 0..reps {
                runs.push(fields(&child(&[
                    "open-probe",
                    "--index",
                    pointer,
                    "--validate",
                    validate,
                    "--retrieval",
                    &retriever,
                    "--medmentions",
                    medmentions,
                    "--abstracts",
                    &count,
                    "--threshold",
                    &threshold_arg,
                ])?));
            }
            let median = |key: &str| {
                let mut v: Vec<f64> = runs.iter().filter_map(|r| r.get(key).copied()).collect();
                v.sort_by(f64::total_cmp);
                v.get(v.len() / 2).copied().unwrap_or(f64::NAN)
            };
            out.push_str(&format!(
                "| {name} | {} | {:.1} | {:.2} | {:.1} | {:.2} | {:.1} | {:.1} |\n",
                if validate == "1" {
                    "validated"
                } else {
                    "trusted"
                },
                median("open_ms"),
                median("open_private"),
                median("open_resident"),
                median("rate"),
                median("private"),
                median("resident"),
            ));
        }
    }
    write_out(args, &out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mantis_extractor::{BuildOptions, IndexOptions, load_rrf_files};
    use std::path::Path;

    fn fixture_matcher() -> Matcher {
        let dir = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../../crates/core/tests/fixtures/synthetic");
        let store = load_rrf_files(
            &dir.join("MRCONSO.RRF"),
            &dir.join("MRSTY.RRF"),
            BuildOptions::default(),
        )
        .unwrap();
        // The prefix filter is on, so `Auto` uses it at these thresholds.
        Matcher::new_with(
            store,
            &IndexOptions {
                prefix_filter: true,
            },
        )
        .unwrap()
    }

    #[test]
    fn retrievers_give_the_same_digest() {
        // Every retrieval algorithm gives the same results (the `RetrievalAlgorithm` docs,
        // M11), so CPMerge alone and the prefix filter must hash to the same digest (X9 A3/A4).
        let auto = fixture_matcher();
        let cpmerge = fixture_matcher().with_retrieval(RetrievalAlgorithm::CpMerge);
        let docs = vec![
            "An amber spindle sat next to a cinder whorl.".to_owned(),
            "The amber spindel and the cinder whorls.".to_owned(),
            "No spindle here, only the spindle of amber.".to_owned(),
        ];
        for threshold in [0.9, 0.7] {
            let options = options(Measure::Jaccard, threshold);
            assert!(
                docs.iter()
                    .any(|d| !auto.match_text(d, &options).unwrap().is_empty())
            );
            assert_eq!(
                digest(&auto, &docs, threshold).unwrap(),
                digest(&cpmerge, &docs, threshold).unwrap()
            );
        }
    }

    #[test]
    fn different_digests_are_reported_by_name() {
        // X9 A3: a difference names both retrievers and nothing else.
        assert!(check_same_results(&[("CPMerge", 1), ("Automatic", 1)]).is_ok());
        assert!(check_same_results(&[("CPMerge", 1)]).is_ok());
        let error = check_same_results(&[("CPMerge", 1), ("Automatic", 2)]).unwrap_err();
        assert_eq!(error, "CPMerge and Automatic give different results");
    }
}
