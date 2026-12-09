//! Evidence tool for the index format decision (D4). See README.md for commands.
//!
//! Each measurement that needs a clean process (build peak memory, open time, sharing) runs as a
//! child process of this same binary and prints one JSON line.

mod bench;
mod formats;
mod mem;
mod model;
mod robust;
mod swap;
mod synth;
#[cfg(test)]
mod tests;

use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::time::Instant;

use serde_json::{Value, json};
use speed_metal_oxide::{BuildOptions, ConceptStore, Measure, load_rrf_files};

use crate::formats::Format;
use crate::model::Model;
use crate::synth::Queries;

pub const THRESHOLDS: [f64; 2] = [0.7, 0.9];
pub const DEFAULT_SEED: u64 = 42;
pub const QUERIES_PER_KIND: usize = 300;

/// Minimal `--name value` argument access.
pub struct Args(Vec<String>);

impl Args {
    pub fn get(&self, name: &str) -> Option<&str> {
        self.0
            .iter()
            .position(|a| a == name)
            .and_then(|i| self.0.get(i + 1))
            .map(String::as_str)
    }
    pub fn req(&self, name: &str) -> Result<&str, String> {
        self.get(name).ok_or_else(|| format!("missing {name}"))
    }
    pub fn flag(&self, name: &str) -> bool {
        self.0.iter().any(|a| a == name)
    }
    pub fn path(&self, name: &str) -> Result<PathBuf, String> {
        self.req(name).map(PathBuf::from)
    }
    pub fn format(&self) -> Result<Format, String> {
        let name = self.req("--format")?;
        Format::parse(name).ok_or_else(|| format!("unknown format {name}"))
    }
    pub fn seed(&self) -> u64 {
        self.get("--seed")
            .and_then(|s| s.parse().ok())
            .unwrap_or(DEFAULT_SEED)
    }
}

/// A vocabulary source: `synthetic:N` or `rrf:MRCONSO_PATH,MRSTY_PATH`.
pub fn load_source(spec: &str, seed: u64) -> Result<(ConceptStore, String), String> {
    if let Some(n) = spec.strip_prefix("synthetic:") {
        let n: usize = n.parse().map_err(|_| "bad synthetic size".to_owned())?;
        Ok((synth::vocabulary(seed, n), format!("synthetic-{n}")))
    } else if let Some(paths) = spec.strip_prefix("rrf:") {
        let (conso, sty) = paths
            .split_once(',')
            .ok_or_else(|| "rrf source needs MRCONSO,MRSTY".to_owned())?;
        let options = BuildOptions {
            lowercase: true,
            ..Default::default()
        };
        let store = load_rrf_files(Path::new(conso), Path::new(sty), options)
            .map_err(|e| format!("RRF load failed: {e}"))?;
        Ok((store, "rrf".to_owned()))
    } else {
        Err("source must be synthetic:N or rrf:MRCONSO,MRSTY".to_owned())
    }
}

pub fn read_queries(path: &Path) -> Result<Queries, String> {
    let text = std::fs::read_to_string(path).map_err(|e| format!("queries: {:?}", e.kind()))?;
    serde_json::from_str(&text).map_err(|_| "queries: invalid JSON".to_owned())
}

fn mb(bytes: u64) -> f64 {
    (bytes as f64 / 1_048_576.0 * 10.0).round() / 10.0
}

pub fn memory_json() -> Value {
    let m = mem::memory();
    json!({"resident_mb": mb(m.resident), "peak_resident_mb": mb(m.peak_resident), "private_mb": mb(m.private)})
}

/// `build`: make the model from a source and write one format (or none, for the baseline).
fn cmd_build(args: &Args) -> Result<Value, String> {
    let start = Instant::now();
    let (store, name) = load_source(args.req("--source")?, args.seed())?;
    let model = Model::from_store(&store, &name);
    drop(store);
    let model_s = start.elapsed().as_secs_f64();
    let model_peak = mem::memory().peak_resident;
    let mut out = json!({
        "terms": model.terms.len(),
        "concepts": model.concept_ids.len(),
        "grams": model.grams.len(),
        "postings": model.postings.len(),
        "max_size": model.size_start.len().saturating_sub(2),
        "model_seconds": model_s,
        "model_peak_resident_mb": mb(model_peak),
    });
    if let Some(path) = args.get("--queries") {
        let q = synth::queries(args.seed(), &model.terms, QUERIES_PER_KIND);
        std::fs::write(path, serde_json::to_vec(&q).map_err(|e| e.to_string())?)
            .map_err(|e| format!("write queries: {:?}", e.kind()))?;
    }
    if args.get("--format") != Some("none") {
        let format = args.format()?;
        let path = args.path("--out")?;
        let t = Instant::now();
        format
            .write(&model, &path)
            .map_err(|e| format!("write {}: {e}", format.name()))?;
        out["write_seconds"] = json!(t.elapsed().as_secs_f64());
        out["file_mb"] = json!(mb(std::fs::metadata(&path)
            .map_err(|e| e.to_string())?
            .len()));
    }
    out["peak_resident_mb"] = json!(mb(mem::memory().peak_resident));
    Ok(out)
}

fn percentile(sorted: &[f64], p: f64) -> f64 {
    if sorted.is_empty() {
        return 0.0;
    }
    let i = ((sorted.len() - 1) as f64 * p).round() as usize;
    sorted[i]
}

/// Time every query once at each threshold. Returns timing stats and the total result count.
pub fn run_queries(opened: &formats::Opened, queries: &Queries) -> Result<Value, String> {
    let mut by_threshold = serde_json::Map::new();
    for threshold in THRESHOLDS {
        let mut times = Vec::new();
        let mut kinds = serde_json::Map::new();
        let mut results = 0usize;
        for (kind, list) in [
            ("exact", &queries.exact),
            ("typo", &queries.typo),
            ("two_word", &queries.two_word),
        ] {
            let mut kind_times = Vec::new();
            for q in list {
                let t = Instant::now();
                let found =
                    with_view!(opened, v => model::retrieve(v, q, Measure::Jaccard, threshold))
                        .map_err(|e| e.to_string())?;
                let us = t.elapsed().as_secs_f64() * 1e6;
                results += found.len();
                kind_times.push(us);
            }
            times.extend(&kind_times);
            kind_times.sort_by(f64::total_cmp);
            kinds.insert(kind.into(), json!(percentile(&kind_times, 0.5)));
        }
        let total: f64 = times.iter().sum();
        times.sort_by(f64::total_cmp);
        by_threshold.insert(
            threshold.to_string(),
            json!({
                "median_us": percentile(&times, 0.5),
                "p99_us": percentile(&times, 0.99),
                "qps": times.len() as f64 / (total / 1e6),
                "median_us_by_kind": kinds,
                "results": results,
            }),
        );
    }
    Ok(Value::Object(by_threshold))
}

/// `query`: open in a fresh process, then time two passes over the query set.
fn cmd_query(args: &Args) -> Result<Value, String> {
    let format = args.format()?;
    let queries = read_queries(&args.path("--queries")?)?;
    let before = mem::memory();
    let t = Instant::now();
    let opened = format
        .open(&args.path("--index")?, args.flag("--validate"))
        .map_err(|e| e.to_string())?;
    let open_ms = t.elapsed().as_secs_f64() * 1e3;
    let after_open = memory_json();
    let meta = with_view!(&opened, v => model::IndexView::meta(v)).map_err(|e| e.to_string())?;
    if meta.format_version != model::FORMAT_VERSION
        || meta.library_version != speed_metal_oxide::VERSION
    {
        return Err("index metadata does not match this build".into());
    }
    let first = run_queries(&opened, &queries)?;
    let second = run_queries(&opened, &queries)?;
    Ok(json!({
        "open_ms": open_ms,
        "resident_before_open_mb": mb(before.resident),
        "after_open": after_open,
        "first_pass": first,
        "warm_pass": second,
        "after_queries": memory_json(),
    }))
}

/// Work items for verification: (measure, threshold, query).
fn verify_checks(queries: &Queries) -> Vec<(Measure, f64, String)> {
    let mut checks = Vec::new();
    for t in THRESHOLDS {
        checks.extend(queries.all().map(|q| (Measure::Jaccard, t, q.to_owned())));
    }
    for m in [
        Measure::Dice,
        Measure::Cosine,
        Measure::Overlap,
        Measure::Jaccard,
    ] {
        for t in [0.5, 0.8] {
            checks.extend(queries.all().take(60).map(|q| (m, t, q.to_owned())));
        }
    }
    checks
}

/// Run `f` over the items on all cores, keeping order. Used only where nothing is timed.
fn parallel<T: Sync, R: Send>(items: &[T], f: impl Fn(&T) -> R + Sync) -> Vec<R> {
    let threads = std::thread::available_parallelism().map_or(4, |n| n.get());
    let chunk = items.len().div_ceil(threads).max(1);
    std::thread::scope(|scope| {
        let handles: Vec<_> = items
            .chunks(chunk)
            .map(|part| scope.spawn(|| part.iter().map(&f).collect::<Vec<_>>()))
            .collect();
        handles
            .into_iter()
            .flat_map(|h| h.join().expect("verification thread"))
            .collect()
    })
}

fn sorted_terms<V: model::IndexView>(
    v: &V,
    check: &(Measure, f64, String),
) -> Result<Vec<String>, String> {
    let (measure, threshold, q) = check;
    let mut terms = model::retrieve(v, q, *measure, *threshold)
        .map_err(|e| e.to_string())?
        .into_iter()
        .map(|id| v.term(id).map(|t| t.into_owned()))
        .collect::<model::Result<Vec<_>>>()
        .map_err(|e| e.to_string())?;
    terms.sort_unstable();
    Ok(terms)
}

/// Compare every format's retrieval with the core's in-memory `InvertedIndex`. The oracle's
/// answers are cached in the run folder; both stages run on all cores (nothing is timed here).
fn cmd_verify(args: &Args) -> Result<Value, String> {
    use speed_metal_oxide::{CandidateRetriever, InvertedIndex};
    let queries = read_queries(&args.path("--queries")?)?;
    let dir = args.path("--dir")?;
    let checks = verify_checks(&queries);
    let cache = dir.join("verify-expected.json");
    let expected: Vec<Vec<String>> = match std::fs::read(&cache) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|_| "bad verification cache")?,
        Err(_) => {
            let (store, _) = load_source(args.req("--source")?, args.seed())?;
            let oracle = InvertedIndex::new(&store).map_err(|e| e.to_string())?;
            let expected = parallel(&checks, |(measure, threshold, q)| {
                let mut terms: Vec<String> = oracle
                    .retrieve(q, *measure, *threshold)
                    .expect("an in-memory index is never damaged")
                    .into_iter()
                    .map(|id| store.term(id as usize).expect("oracle term").to_owned())
                    .collect();
                terms.sort_unstable();
                terms
            });
            std::fs::write(
                &cache,
                serde_json::to_vec(&expected).map_err(|e| e.to_string())?,
            )
            .map_err(|e| e.to_string())?;
            expected
        }
    };
    let mut report = serde_json::Map::new();
    for format in Format::ALL {
        let path = dir.join(format.extension());
        if !path.exists() {
            continue;
        }
        eprintln!("  verify {}", format.name());
        let result = match format.open(&path, true) {
            Err(e) => json!({"error": e.to_string()}),
            Ok(opened) => {
                let got = with_view!(&opened, v => parallel(&checks, |c| sorted_terms(v, c)));
                let errors = got.iter().filter(|r| r.is_err()).count();
                let mismatched = got
                    .iter()
                    .zip(&expected)
                    .filter(|(g, e)| g.as_ref().is_ok_and(|g| g != *e))
                    .count();
                json!({"compared": checks.len(), "mismatched": mismatched, "errors": errors})
            }
        };
        report.insert(format.name().into(), result);
    }
    Ok(Value::Object(report))
}

/// `hold`: open, query once, report readiness, then report memory on request (sharing test).
fn cmd_hold(args: &Args) -> Result<Value, String> {
    use std::io::BufRead;
    let format = args.format()?;
    let queries = read_queries(&args.path("--queries")?)?;
    let opened = format
        .open(&args.path("--index")?, true)
        .map_err(|e| e.to_string())?;
    run_queries(&opened, &queries)?;
    println!("{}", json!({"ready": true}));
    let mut line = String::new();
    std::io::stdin()
        .lock()
        .read_line(&mut line)
        .map_err(|e| e.to_string())?;
    let s = mem::sharing();
    let out = json!({
        "memory": memory_json(),
        "shareable_mb": mb(s.shareable),
        "shared_with_others_mb": mb(s.shared_with_others),
    });
    println!("{out}");
    line.clear();
    let _ = std::io::stdin().lock().read_line(&mut line);
    drop(opened);
    Ok(Value::Null)
}

/// `multi`: open several indexes of one format in one process (several sources, D1).
fn cmd_multi(args: &Args) -> Result<Value, String> {
    let format = args.format()?;
    let indexes: Vec<&str> = args.req("--index")?.split(',').collect();
    let queries: Vec<&str> = args.req("--queries")?.split(',').collect();
    let before = memory_json();
    let mut opened = Vec::new();
    for path in &indexes {
        opened.push(
            format
                .open(Path::new(path), true)
                .map_err(|e| e.to_string())?,
        );
    }
    let after_open = memory_json();
    for (o, q) in opened.iter().zip(&queries) {
        run_queries(o, &read_queries(Path::new(q))?)?;
    }
    Ok(json!({"before": before, "after_open": after_open, "after_queries": memory_json()}))
}

fn main() -> ExitCode {
    let raw: Vec<String> = std::env::args().skip(1).collect();
    let Some(command) = raw.first().cloned() else {
        eprintln!(
            "usage: index-eval <bench|build|query|verify|hold|multi|robust|robust-case|swap|sample> [options]"
        );
        return ExitCode::FAILURE;
    };
    let args = Args(raw);
    let result = match command.as_str() {
        "build" => cmd_build(&args),
        "query" => cmd_query(&args),
        "verify" => cmd_verify(&args),
        "hold" => cmd_hold(&args),
        "multi" => cmd_multi(&args),
        "bench" => bench::run(&args),
        "robust" => robust::run(&args),
        "robust-case" => robust::case(&args),
        "swap" => swap::run(&args),
        "sample" => robust::write_samples(&args),
        other => Err(format!("unknown command {other}")),
    };
    match result {
        Ok(Value::Null) => ExitCode::SUCCESS,
        Ok(value) => {
            println!("{value}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("{e}");
            ExitCode::FAILURE
        }
    }
}
