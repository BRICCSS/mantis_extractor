//! Evidence for the retrieval decision (D13) and the M8 performance measurements. Not shipped.
//!
//! See README.md for every command and the tables they reproduce.

mod mem;
mod parallel;
mod synth;
mod texts;

use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions};
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};
use std::time::Instant;

use speed_metal_oxide::{
    MatchOptions, Matcher, Measure, RetrievalAlgorithm, build_index, read_index_info,
};

use mem::{delta, memory, mib};
use texts::{Counts, Length, TextSet};

pub const MEASURES: [Measure; 4] = [
    Measure::Jaccard,
    Measure::Dice,
    Measure::Cosine,
    Measure::Overlap,
];
pub const THRESHOLDS: [f64; 4] = [0.7, 0.8, 0.9, 1.0];
pub const RETRIEVERS: [(RetrievalAlgorithm, &str); 2] = [
    (RetrievalAlgorithm::CpMerge, "CPMerge"),
    (RetrievalAlgorithm::Faerie, "Faerie"),
];

/// `--name value` arguments.
pub struct Args(BTreeMap<String, String>);

impl Args {
    fn parse(args: &[String]) -> Result<Self, String> {
        let mut map = BTreeMap::new();
        let mut it = args.iter();
        while let Some(name) = it.next() {
            if !name.starts_with("--") {
                return Err(format!("unexpected argument {name}"));
            }
            let value = match name.as_str() {
                "--quick" | "--rebuild" | "--light-warmup" => "1".to_owned(),
                _ => it.next().ok_or(format!("{name} needs a value"))?.clone(),
            };
            map.insert(name.clone(), value);
        }
        Ok(Self(map))
    }
    pub fn get(&self, name: &str) -> Option<&str> {
        self.0.get(name).map(String::as_str)
    }
    pub fn req(&self, name: &str) -> Result<&str, String> {
        self.get(name).ok_or(format!("missing {name}"))
    }
    pub fn path(&self, name: &str) -> Result<PathBuf, String> {
        self.req(name).map(PathBuf::from)
    }
    pub fn flag(&self, name: &str) -> bool {
        self.0.contains_key(name)
    }
    pub fn usize(&self, name: &str, default: usize) -> Result<usize, String> {
        self.get(name)
            .map_or(Ok(default), |v| v.parse().map_err(|_| format!("bad {name}")))
    }
}

pub fn retrieval(name: &str) -> Result<RetrievalAlgorithm, String> {
    match name {
        "cpmerge" => Ok(RetrievalAlgorithm::CpMerge),
        "faerie" => Ok(RetrievalAlgorithm::Faerie),
        _ => Err("retrieval must be cpmerge or faerie".into()),
    }
}

pub fn options(measure: Measure, threshold: f64) -> MatchOptions {
    MatchOptions {
        measure,
        threshold,
        ..Default::default()
    }
}

fn percentile(sorted: &[f64], p: f64) -> f64 {
    let rank = ((sorted.len() as f64 * p).ceil() as usize).clamp(1, sorted.len());
    sorted[rank - 1]
}

/// Paths of a synthetic index of `size` terms in `dir`.
fn index_paths(dir: &Path, size: usize) -> (PathBuf, PathBuf) {
    (
        dir.join(format!("synthetic-{size}.smo")),
        dir.join(format!("synthetic-{size}.sample.txt")),
    )
}

/// Build a synthetic index and a sample of its terms (for synthetic text). Reports build time,
/// peak memory and index size.
fn cmd_build(args: &Args) -> Result<(), String> {
    let size = args.usize("--size", 1_000_000)?;
    let dir = args.path("--dir")?;
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let (pointer, sample_path) = index_paths(&dir, size);
    if pointer.exists() && sample_path.exists() && !args.flag("--rebuild") {
        eprintln!("exists: {}", pointer.display());
        return Ok(());
    }
    let started = Instant::now();
    let store = synth::vocabulary(1, size);
    let generate = started.elapsed().as_secs_f64();
    let started = Instant::now();
    let info = build_index(&store, &pointer, Some("synthetic")).map_err(|e| e.to_string())?;
    let build = started.elapsed().as_secs_f64();
    let terms: Vec<&str> = store.terms().collect();
    let mut rng = synth::Rng::new(7);
    let sample: Vec<&str> = (0..20_000).map(|_| terms[rng.below(terms.len())]).collect();
    fs::write(&sample_path, sample.join("\n")).map_err(|e| e.to_string())?;
    let m = memory();
    write_out(
        args,
        &format!(
            "| {size} | {} | {} | {generate:.1} | {build:.1} | {:.1} | {:.0} |",
            info.term_count,
            info.concept_count,
            mib(info.file_size),
            mib(m.peak_resident)
        ),
    )
}

/// Write the synthetic vocabulary of `--size` terms as MRCONSO.RRF and MRSTY.RRF, for engines
/// that load RRF (the QuickUMLS comparison). Concept IDs are `C9` plus six digits (inside the
/// repository's synthetic range) and categories are `T9` codes; nothing is a UMLS identifier.
fn cmd_rrf(args: &Args) -> Result<(), String> {
    let size = args.usize("--size", 100_000)?;
    let dir = args.path("--dir")?.join(format!("rrf-{size}"));
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let mut conso = io::BufWriter::new(
        File::create(dir.join("MRCONSO.RRF")).map_err(|e| e.to_string())?,
    );
    let mut sty =
        io::BufWriter::new(File::create(dir.join("MRSTY.RRF")).map_err(|e| e.to_string())?);
    let mut rows = 0usize;
    let mut failed = None;
    synth::generate(1, size, |row| {
        let result = match row {
            synth::Row::Term {
                term,
                concept,
                preferred,
            } => {
                rows += 1;
                writeln!(
                    conso,
                    "C9{concept:06}|ENG|P|L{rows}|PF|S{rows}|{}|A{rows}||||SYNTH|SY|local{rows}|{term}|0|N||",
                    if preferred { "Y" } else { "N" }
                )
            }
            synth::Row::Category { concept, category } => writeln!(
                sty,
                "C9{concept:06}|T9{:02}||Synthetic group {category}|||",
                category % 100
            ),
        };
        if let (Err(e), None) = (result, &failed) {
            failed = Some(e.to_string());
        }
        assert!(rows < 2_400_000, "C9 IDs allow at most 999,999 concepts");
    });
    if let Some(e) = failed {
        return Err(e);
    }
    conso.flush().map_err(|e| e.to_string())?;
    sty.flush().map_err(|e| e.to_string())?;
    println!("{}", dir.display());
    Ok(())
}

fn read_sample(path: &Path) -> Result<Vec<String>, String> {
    let text = fs::read_to_string(path).map_err(|e| format!("sample: {:?}", e.kind()))?;
    Ok(text.lines().map(str::to_owned).collect())
}

pub fn text_sets(args: &Args, counts: Counts) -> Result<Vec<TextSet>, String> {
    let mut sets = vec![texts::medmentions(&args.path("--medmentions")?, counts)?];
    if let Some(sample) = args.get("--sample") {
        sets.push(texts::synthetic(&read_sample(Path::new(sample))?, counts, 3));
    }
    Ok(sets)
}

fn counts(args: &Args) -> Result<Counts, String> {
    let quick = args.flag("--quick");
    Ok(Counts {
        title: args.usize("--titles", if quick { 50 } else { 200 })?,
        abstracts: args.usize("--abstracts", if quick { 10 } else { 50 })?,
        long: args.usize("--long", if quick { 2 } else { 8 })?,
    })
}

/// One timed pass of a matcher over documents: per-document milliseconds and the groups.
fn timed(
    matcher: &Matcher,
    docs: &[String],
    options: &MatchOptions,
) -> Result<(Vec<f64>, Vec<usize>, Vec<Vec<speed_metal_oxide::MatchGroup>>), String> {
    let mut times = Vec::with_capacity(docs.len());
    let mut groups = Vec::with_capacity(docs.len());
    let mut counts = Vec::with_capacity(docs.len());
    for doc in docs {
        let started = Instant::now();
        let found = matcher.match_text(doc, options).map_err(|e| e.to_string())?;
        times.push(started.elapsed().as_secs_f64() * 1e3);
        counts.push(found.len());
        groups.push(found);
    }
    Ok((times, counts, groups))
}

/// Like [`timed`], but stops once `budget_ms` is spent, after at least two documents.
fn timed_budget(
    matcher: &Matcher,
    docs: &[String],
    options: &MatchOptions,
    budget_ms: f64,
) -> Result<(Vec<f64>, Vec<usize>, Vec<Vec<speed_metal_oxide::MatchGroup>>), String> {
    let (mut times, mut counts, mut groups) = (Vec::new(), Vec::new(), Vec::new());
    let mut spent = 0.0;
    while times.len() < docs.len() && (times.len() < 2 || spent < budget_ms) {
        let (t, c, g) = timed(matcher, &docs[times.len()..=times.len()], options)?;
        spent += t[0];
        times.extend(t);
        counts.extend(c);
        groups.extend(g);
    }
    Ok((times, counts, groups))
}

/// The timing grid for one index: every text source and length, measure and threshold, for
/// both retrievers, which must return identical groups for every document.
fn cmd_bench(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let label = args.req("--label")?;
    let counts = counts(args)?;
    let sets = text_sets(args, counts)?;
    let budget = args.usize("--budget", 10)? as f64 * 1e3;
    let matchers: Vec<(Matcher, &str)> = RETRIEVERS
        .iter()
        .map(|&(algorithm, name)| {
            Matcher::open(&pointer, false)
                .map(|m| (m.with_retrieval(algorithm), name))
                .map_err(|e| e.to_string())
        })
        .collect::<Result<_, _>>()?;
    let measures: Vec<Measure> = match args.get("--measures") {
        Some(list) => list
            .split(',')
            .map(|m| m.parse().map_err(|e: &str| e.to_owned()))
            .collect::<Result<_, _>>()?,
        None => MEASURES.to_vec(),
    };

    // Optional filters, for a reduced grid on a large index.
    let wanted = |key: &str, name: &str| {
        args.get(key)
            .is_none_or(|list| list.split(',').any(|item| item.eq_ignore_ascii_case(name)))
    };
    let sets: Vec<&TextSet> = sets.iter().filter(|s| wanted("--sources", s.source)).collect();
    let lengths: Vec<Length> = Length::ALL
        .into_iter()
        .filter(|l| wanted("--lengths", l.name()))
        .collect();

    // Warm the page cache and both code paths, untimed: two documents of each length, or with
    // --light-warmup only the first title.
    for set in &sets {
        for &length in &lengths {
            let docs = set.get(length);
            let n = match (args.flag("--light-warmup"), length) {
                (false, _) => 2,
                (true, Length::Title) => 1,
                (true, _) => 0,
            };
            for (matcher, _) in &matchers {
                timed(matcher, &docs[..docs.len().min(n)], &options(Measure::Jaccard, 0.7))?;
            }
        }
    }

    let mut out = String::new();
    out.push_str(&format!(
        "### {label}\n\n| Text | Length | Docs | Words | Measure | Threshold | CPMerge p50 ms | CPMerge p99 ms | CPMerge kB/s | Faerie p50 ms | Faerie p99 ms | Faerie kB/s | Faerie ÷ CPMerge time | Groups per doc |\n|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n"
    ));
    let mut summary: BTreeMap<(String, &str), (f64, usize, usize)> = BTreeMap::new();
    let mut cell = 0usize;
    for set in &sets {
        for &length in &lengths {
            let docs = set.get(length);
            if docs.is_empty() {
                continue;
            }
            for &measure in &measures {
                for threshold in THRESHOLDS {
                    let options = options(measure, threshold);
                    // Alternate which retriever runs first, so drift affects both alike.
                    let order: [usize; 2] = if cell % 2 == 0 { [0, 1] } else { [1, 0] };
                    cell += 1;
                    // The first retriever runs until the budget is spent; the second gets the
                    // same documents, up to six times the budget. Both are then cut to the
                    // documents both finished, so they are always timed on the same text.
                    let mut used = docs.len();
                    let mut results: [Option<(Vec<f64>, Vec<usize>, Vec<_>)>; 2] = [None, None];
                    for (k, i) in order.into_iter().enumerate() {
                        let budget = if k == 0 { budget } else { 6.0 * budget };
                        let r = timed_budget(&matchers[i].0, &docs[..used], &options, budget)?;
                        used = r.0.len();
                        results[i] = Some(r);
                    }
                    for r in results.iter_mut().flatten() {
                        r.0.truncate(used);
                        r.1.truncate(used);
                        r.2.truncate(used);
                    }
                    let docs = &docs[..used];
                    let bytes: usize = docs.iter().map(String::len).sum();
                    let [Some(cp), Some(fa)] = results else {
                        unreachable!()
                    };
                    if cp.2 != fa.2 {
                        return Err(format!(
                            "retrievers disagree: {} {} {measure:?} {threshold}",
                            set.source,
                            length.name()
                        ));
                    }
                    let stats = |times: &[f64]| {
                        let mut sorted = times.to_vec();
                        sorted.sort_by(f64::total_cmp);
                        let total: f64 = times.iter().sum();
                        (
                            percentile(&sorted, 0.5),
                            percentile(&sorted, 0.99),
                            bytes as f64 / 1e3 / (total / 1e3),
                            total,
                        )
                    };
                    let (c50, c99, ckb, ctotal) = stats(&cp.0);
                    let (f50, f99, fkb, ftotal) = stats(&fa.0);
                    let ratio = ftotal / ctotal;
                    let groups = cp.1.iter().sum::<usize>() as f64 / docs.len() as f64;
                    out.push_str(&format!(
                        "| {} | {} | {} | {:.0} | {measure:?} | {threshold} | {c50:.2} | {c99:.2} | {ckb:.0} | {f50:.2} | {f99:.2} | {fkb:.0} | {ratio:.2} | {groups:.1} |\n",
                        set.source,
                        length.name(),
                        docs.len(),
                        texts::mean_words(docs),
                    ));
                    let entry = summary
                        .entry((set.source.to_owned(), length.name()))
                        .or_insert((0.0, 0, 0));
                    entry.0 += ratio.ln();
                    entry.1 += 1;
                    entry.2 += usize::from(ratio < 1.0);
                    eprintln!(
                        "[{label}] {} {} {measure:?} {threshold}: CPMerge {c50:.2} ms, Faerie {f50:.2} ms",
                        set.source,
                        length.name()
                    );
                }
            }
        }
    }
    out.push_str(&format!(
        "\nSummary for {label}: geometric mean of Faerie ÷ CPMerge total time over the measure and threshold cells.\n\n| Text | Length | Cells | Faerie ÷ CPMerge | Cells where Faerie is faster |\n|---|---|---:|---:|---:|\n"
    ));
    for ((source, length), (log_sum, cells, faster)) in &summary {
        out.push_str(&format!(
            "| {source} | {length} | {cells} | {:.2} | {faster} |\n",
            (log_sum / *cells as f64).exp()
        ));
    }
    write_out(args, &out)
}

pub fn write_out(args: &Args, text: &str) -> Result<(), String> {
    println!("{text}");
    if let Some(path) = args.get("--out") {
        let mut file = OpenOptions::new()
            .create(true)
            .append(true)
            .open(path)
            .map_err(|e| e.to_string())?;
        writeln!(file, "{text}").map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Child: memory added by one open and by matching, for one retriever. Prints one line.
fn cmd_memory(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let algorithm = retrieval(args.req("--retrieval")?)?;
    let sets = text_sets(args, counts(args)?)?;
    let before = memory();
    let matcher = Matcher::open(&pointer, false)
        .map_err(|e| e.to_string())?
        .with_retrieval(algorithm);
    let opened = memory();
    for set in &sets {
        for length in Length::ALL {
            timed(&matcher, set.get(length), &options(Measure::Jaccard, 0.7))?;
            if set.source == "MedMentions" {
                timed(&matcher, set.get(length), &options(Measure::Overlap, 0.7))?;
            }
        }
    }
    let after = memory();
    println!(
        "open_private={:.2} open_resident={:.2} match_private={:.2} match_resident={:.1} peak_over_open={:.1}",
        delta(opened.private, before.private),
        delta(opened.resident, before.resident),
        delta(after.private, opened.private),
        delta(after.resident, opened.resident),
        delta(after.peak_resident, opened.resident),
    );
    Ok(())
}

/// Child: open an index and match its first document, timing each step. Prints one line.
fn cmd_first(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let algorithm = retrieval(args.req("--retrieval")?)?;
    let doc = texts::medmentions(
        &args.path("--medmentions")?,
        Counts {
            title: 1,
            abstracts: 1,
            long: 0,
        },
    )?
    .abstracts
    .remove(0);
    let options = options(Measure::Jaccard, 0.7);
    let started = Instant::now();
    let matcher = Matcher::open(&pointer, false)
        .map_err(|e| e.to_string())?
        .with_retrieval(algorithm);
    let open = started.elapsed().as_secs_f64() * 1e3;
    let started = Instant::now();
    matcher.match_text(&doc, &options).map_err(|e| e.to_string())?;
    let first = started.elapsed().as_secs_f64() * 1e3;
    let started = Instant::now();
    matcher.match_text(&doc, &options).map_err(|e| e.to_string())?;
    let second = started.elapsed().as_secs_f64() * 1e3;
    println!(
        "open_ms={open:.2} first_ms={first:.2} second_ms={second:.2} resident_mib={:.1}",
        mib(memory().resident)
    );
    Ok(())
}

/// Run this executable with arguments and return its stdout's last line.
pub fn child(args: &[&str]) -> Result<String, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let out = Command::new(exe)
        .args(args)
        .output()
        .map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(format!(
            "child failed: {}",
            String::from_utf8_lossy(&out.stderr).trim()
        ));
    }
    Ok(String::from_utf8_lossy(&out.stdout)
        .lines()
        .last()
        .unwrap_or_default()
        .to_owned())
}

/// Values of a `key=value ...` line.
pub fn fields(line: &str) -> BTreeMap<String, f64> {
    line.split_whitespace()
        .filter_map(|kv| {
            let (k, v) = kv.split_once('=')?;
            Some((k.to_owned(), v.parse().ok()?))
        })
        .collect()
}

/// Copy a file so that none of the copy's pages are in the page cache: on Windows, write it
/// with `FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH`, which bypasses and purges the cache
/// for that file. Elsewhere this is a plain copy, and the "cold" run is not cold.
fn copy_uncached(from: &Path, to: &Path) -> io::Result<bool> {
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        const NO_BUFFERING: u32 = 0x2000_0000;
        const WRITE_THROUGH: u32 = 0x8000_0000;
        const SECTOR: usize = 4096;
        const CHUNK: usize = 1 << 20;
        let mut source = File::open(from)?;
        let len = source.metadata()?.len();
        let mut target = OpenOptions::new()
            .write(true)
            .create_new(true)
            .custom_flags(NO_BUFFERING | WRITE_THROUGH)
            .open(to)?;
        // Unbuffered writes need a sector-aligned buffer and sector-multiple lengths.
        let mut raw = vec![0u8; CHUNK + SECTOR];
        let offset = raw.as_ptr().align_offset(SECTOR);
        let buf = &mut raw[offset..offset + CHUNK];
        loop {
            let mut filled = 0;
            while filled < CHUNK {
                let n = source.read(&mut buf[filled..])?;
                if n == 0 {
                    break;
                }
                filled += n;
            }
            if filled == 0 {
                break;
            }
            let padded = filled.div_ceil(SECTOR) * SECTOR;
            buf[filled..padded].fill(0);
            target.write_all(&buf[..padded])?;
            if filled < CHUNK {
                break;
            }
        }
        drop(target);
        OpenOptions::new().write(true).open(to)?.set_len(len)?;
        Ok(true)
    }
    #[cfg(not(windows))]
    {
        fs::copy(from, to)?;
        Ok(false)
    }
}

/// Cold-cache first open and first match: copy the index (pointer and data file) without
/// caching, then time a new process's open and first match. A warm control runs on the
/// original files, which are in the page cache.
fn cmd_cold(args: &Args) -> Result<(), String> {
    let pointer = args.path("--index")?;
    let label = args.req("--label")?;
    let medmentions = args.req("--medmentions")?;
    let reps = args.usize("--reps", 3)?;
    let info = read_index_info(&pointer).map_err(|e| e.to_string())?;
    let work = pointer
        .parent()
        .unwrap_or(Path::new("."))
        .join(format!("cold-{}", std::process::id()));
    let mut out = format!(
        "### Cold cache, {label}\n\nMedian of {reps} runs; each run is a new process. Cold: a fresh copy of the index written without the page cache. Warm: the original files, already cached.\n\n| Retriever | Cache | Open ms | First match ms | Second match ms | Resident MiB after |\n|---|---|---:|---:|---:|---:|\n"
    );
    let mut really_cold = true;
    for (_, name) in RETRIEVERS {
        let retriever = name.to_lowercase();
        for cold in [true, false] {
            let mut runs: Vec<BTreeMap<String, f64>> = Vec::new();
            for rep in 0..reps {
                let target = if cold {
                    let dir = work.join(format!("{retriever}-{rep}"));
                    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
                    let data_name = info.data_file.file_name().ok_or("data file name")?;
                    really_cold &= copy_uncached(&info.data_file, &dir.join(data_name))
                        .map_err(|e| e.to_string())?;
                    let copied = dir.join(pointer.file_name().ok_or("pointer name")?);
                    fs::copy(&pointer, &copied).map_err(|e| e.to_string())?;
                    copied
                } else {
                    pointer.clone()
                };
                let line = child(&[
                    "first",
                    "--index",
                    target.to_str().ok_or("path")?,
                    "--retrieval",
                    &retriever,
                    "--medmentions",
                    medmentions,
                ])?;
                runs.push(fields(&line));
            }
            let median = |key: &str| {
                let mut v: Vec<f64> = runs.iter().filter_map(|r| r.get(key).copied()).collect();
                v.sort_by(f64::total_cmp);
                v.get(v.len() / 2).copied().unwrap_or(f64::NAN)
            };
            out.push_str(&format!(
                "| {name} | {} | {:.2} | {:.2} | {:.2} | {:.1} |\n",
                if cold { "cold" } else { "warm" },
                median("open_ms"),
                median("first_ms"),
                median("second_ms"),
                median("resident_mib"),
            ));
        }
    }
    let _ = fs::remove_dir_all(&work);
    if !really_cold {
        out.push_str("\nThis platform has no uncached copy here: the cold rows are warm.\n");
    }
    write_out(args, &out)
}

/// Memory added per open and by matching, each retriever in its own process.
fn cmd_memory_report(args: &Args) -> Result<(), String> {
    let label = args.req("--label")?;
    let mut out = format!(
        "### Memory, {label}\n\nEach retriever in a new process. Open: trusted open of the pointer. Matching: every text set and length at Jaccard 0.7, and MedMentions also at Overlap 0.7. Values in MiB.\n\n| Retriever | Private added by open | Resident added by open | Private added by matching | Resident added by matching | Peak resident over open |\n|---|---:|---:|---:|---:|---:|\n"
    );
    for (_, name) in RETRIEVERS {
        let retriever = name.to_lowercase();
        let mut child_args = vec!["memory", "--retrieval", retriever.as_str()];
        for key in [
            "--index",
            "--medmentions",
            "--sample",
            "--titles",
            "--abstracts",
            "--long",
        ] {
            if let Some(v) = args.get(key) {
                child_args.extend([key, v]);
            }
        }
        if args.flag("--quick") {
            child_args.push("--quick");
        }
        let f = fields(&child(&child_args)?);
        let g = |k: &str| f.get(k).copied().unwrap_or(f64::NAN);
        out.push_str(&format!(
            "| {name} | {:.2} | {:.2} | {:.2} | {:.1} | {:.1} |\n",
            g("open_private"),
            g("open_resident"),
            g("match_private"),
            g("match_resident"),
            g("peak_over_open"),
        ));
    }
    write_out(args, &out)
}

fn run() -> Result<(), String> {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    let Some((command, rest)) = argv.split_first() else {
        return Err("usage: retrieval-eval <command> [--name value ...]; see README.md".into());
    };
    let args = Args::parse(rest)?;
    match command.as_str() {
        "build" => cmd_build(&args),
        "rrf" => cmd_rrf(&args),
        "bench" => cmd_bench(&args),
        "memory" => cmd_memory(&args),
        "memory-report" => cmd_memory_report(&args),
        "first" => cmd_first(&args),
        "cold" => cmd_cold(&args),
        "threads" => parallel::cmd_threads(&args),
        "processes" => parallel::cmd_processes(&args),
        "process-worker" => parallel::cmd_process_worker(&args),
        "open-probe" => parallel::cmd_open_probe(&args),
        "large" => parallel::cmd_large(&args),
        _ => Err(format!("unknown command {command}")),
    }
}

fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("error: {e}");
            ExitCode::FAILURE
        }
    }
}
