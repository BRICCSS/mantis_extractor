//! `bench`: run every measurement in child processes and write `bench.json` and `bench.md`.

use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};

use serde_json::{Value, json};

use crate::Args;
use crate::formats::Format;

/// Run this binary with arguments and parse the last JSON line it prints.
pub fn child(args: &[&str]) -> Result<Value, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let out = Command::new(exe)
        .args(args)
        .stderr(Stdio::inherit())
        .output()
        .map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(format!("child {:?} failed: {}", args.first(), out.status));
    }
    let text = String::from_utf8_lossy(&out.stdout);
    let line = text.lines().last().ok_or("child printed nothing")?;
    serde_json::from_str(line).map_err(|_| "child printed invalid JSON".to_owned())
}

fn s(path: &Path) -> String {
    path.display().to_string()
}

struct SizeRun {
    label: String,
    source: String,
    dir: PathBuf,
}

/// A child's result, or its error recorded in place so one failure doesn't stop the run.
fn record(r: Result<Value, String>) -> Value {
    r.unwrap_or_else(|e| json!({"error": e}))
}

/// Build (or with `reuse`, reuse) an index; build statistics are cached beside the file.
fn build(run: &SizeRun, seed: &str, format: &str, out: &Path, reuse: bool) -> Value {
    let stats = run.dir.join(format!("build-{format}.json"));
    if reuse
        && (format == "none" || out.exists())
        && let Some(v) = std::fs::read(&stats)
            .ok()
            .and_then(|b| serde_json::from_slice::<Value>(&b).ok())
    {
        eprintln!("[{}] reuse build {format}", run.label);
        return v;
    }
    eprintln!("[{}] build {format}", run.label);
    let mut a = vec![
        "build",
        "--source",
        &run.source,
        "--seed",
        seed,
        "--format",
        format,
    ];
    let out_s = s(out);
    a.extend(if format == "none" {
        ["--queries", &out_s]
    } else {
        ["--out", &out_s]
    });
    let v = record(child(&a));
    if v.get("error").is_none() {
        let _ = std::fs::write(&stats, v.to_string());
    }
    v
}

/// Measure one source: baseline build, one build per format, verification, and queries.
fn measure_size(
    run: &SizeRun,
    seed: &str,
    formats: &[Format],
    reuse: bool,
) -> Result<Value, String> {
    std::fs::create_dir_all(&run.dir).map_err(|e| e.to_string())?;
    let queries = run.dir.join("queries.json");
    let baseline = build(run, seed, "none", &queries, reuse);
    let mut builds = serde_json::Map::new();
    for &format in formats {
        let path = run.dir.join(format.extension());
        builds.insert(
            format.name().into(),
            build(run, seed, format.name(), &path, reuse),
        );
    }
    eprintln!("[{}] verify against the core InvertedIndex", run.label);
    let verify = record(child(&[
        "verify",
        "--source",
        &run.source,
        "--seed",
        seed,
        "--queries",
        &s(&queries),
        "--dir",
        &s(&run.dir),
    ]));
    let mut queries_out = serde_json::Map::new();
    for &format in formats {
        let (index, query_file) = (s(&run.dir.join(format.extension())), s(&queries));
        let mut modes = serde_json::Map::new();
        for (mode, flag) in [("validate", Some("--validate")), ("trust", None)] {
            eprintln!("[{}] query {} ({mode})", run.label, format.name());
            let mut a = vec![
                "query",
                "--format",
                format.name(),
                "--index",
                &index,
                "--queries",
                &query_file,
            ];
            a.extend(flag);
            modes.insert(mode.into(), record(child(&a)));
        }
        queries_out.insert(format.name().into(), Value::Object(modes));
    }
    Ok(json!({
        "source": run.label,
        "baseline": baseline,
        "builds": builds,
        "verify": verify,
        "queries": queries_out,
    }))
}

/// Start `count` processes holding the same index, then collect their memory at once.
fn sharing(format: Format, index: &Path, queries: &Path, count: usize) -> Result<Value, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let mut children = Vec::new();
    for _ in 0..count {
        let child = Command::new(&exe)
            .args([
                "hold",
                "--format",
                format.name(),
                "--index",
                &s(index),
                "--queries",
                &s(queries),
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(Stdio::inherit())
            .spawn()
            .map_err(|e| e.to_string())?;
        children.push(child);
    }
    let mut readers = Vec::new();
    for c in &mut children {
        let mut reader = BufReader::new(c.stdout.take().expect("piped"));
        let mut line = String::new();
        reader.read_line(&mut line).map_err(|e| e.to_string())?;
        if !line.contains("ready") {
            return Err(format!("{} holder failed to open", format.name()));
        }
        readers.push(reader);
    }
    let mut reports = Vec::new();
    for (c, reader) in children.iter_mut().zip(&mut readers) {
        let stdin = c.stdin.as_mut().expect("piped");
        writeln!(stdin, "measure").map_err(|e| e.to_string())?;
        let mut line = String::new();
        reader.read_line(&mut line).map_err(|e| e.to_string())?;
        reports.push(serde_json::from_str::<Value>(&line).map_err(|_| "bad holder JSON")?);
    }
    for mut c in children {
        drop(c.stdin.take());
        let _ = c.wait();
    }
    Ok(Value::Array(reports))
}

pub fn run(args: &Args) -> Result<Value, String> {
    let work = args.path("--work")?;
    let out = args.path("--out")?;
    let seed = args.seed().to_string();
    let mut runs: Vec<SizeRun> = Vec::new();
    if let Some(rrf) = args.get("--rrf") {
        runs.push(SizeRun {
            label: "rrf".into(),
            source: format!("rrf:{rrf}"),
            dir: work.join("rrf"),
        });
    } else {
        let sizes = args.get("--sizes").unwrap_or("100000,1000000,10000000");
        for n in sizes.split(',') {
            runs.push(SizeRun {
                label: format!("synthetic-{n}"),
                source: format!("synthetic:{n}"),
                dir: work.join(format!("synthetic-{n}")),
            });
        }
    }
    let formats: Vec<Format> = match args.get("--formats") {
        Some(list) => list
            .split(',')
            .map(|n| Format::parse(n).ok_or_else(|| format!("unknown format {n}")))
            .collect::<Result<_, _>>()?,
        None => Format::ALL.to_vec(),
    };
    let reuse = args.flag("--reuse");
    let name = args
        .get("--name")
        .unwrap_or(if args.get("--rrf").is_some() {
            "bench-rrf"
        } else {
            "bench"
        })
        .to_owned();
    std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
    let save = |result: &Value| -> Result<(), String> {
        std::fs::write(
            out.join(format!("{name}.json")),
            serde_json::to_string_pretty(result).expect("json"),
        )
        .map_err(|e| e.to_string())?;
        std::fs::write(out.join(format!("{name}.md")), report(result, &formats))
            .map_err(|e| e.to_string())
    };
    let mut sizes = Vec::new();
    for run in &runs {
        sizes.push(measure_size(run, &seed, &formats, reuse)?);
        save(&json!({"machine": machine(), "seed": args.seed(), "sizes": sizes, "partial": true}))?;
    }
    let mut share = serde_json::Map::new();
    let mut multi = serde_json::Map::new();
    if let Some(largest) = runs.last() {
        for &format in &formats {
            eprintln!("[sharing] {} x3 on {}", format.name(), largest.label);
            let r = sharing(
                format,
                &largest.dir.join(format.extension()),
                &largest.dir.join("queries.json"),
                3,
            );
            share.insert(
                format.name().into(),
                r.unwrap_or_else(|e| json!({"error": e})),
            );
        }
    }
    if runs.len() > 1 {
        for &format in &formats {
            eprintln!("[several sources] {}", format.name());
            let index: Vec<String> = runs
                .iter()
                .map(|r| s(&r.dir.join(format.extension())))
                .collect();
            let queries: Vec<String> = runs
                .iter()
                .map(|r| s(&r.dir.join("queries.json")))
                .collect();
            let r = child(&[
                "multi",
                "--format",
                format.name(),
                "--index",
                &index.join(","),
                "--queries",
                &queries.join(","),
            ]);
            multi.insert(
                format.name().into(),
                r.unwrap_or_else(|e| json!({"error": e})),
            );
        }
    }
    let result = json!({
        "machine": machine(),
        "seed": args.seed(),
        "sizes": sizes,
        "sharing": share,
        "several_sources": multi,
    });
    save(&result)?;
    Ok(json!({"written": s(&out.join(format!("{name}.md")))}))
}

fn machine() -> Value {
    json!({
        "os": std::env::consts::OS,
        "arch": std::env::consts::ARCH,
        "cpus": std::thread::available_parallelism().map(|n| n.get()).unwrap_or(0),
        "profile": if cfg!(debug_assertions) { "debug" } else { "release" },
    })
}

fn f(v: &Value) -> String {
    match v {
        Value::Number(n) => {
            let x = n.as_f64().unwrap_or(0.0);
            if x >= 100.0 || x.fract() == 0.0 {
                format!("{x:.0}")
            } else if x >= 1.0 {
                format!("{x:.1}")
            } else {
                format!("{x:.2}")
            }
        }
        Value::Null => "-".into(),
        other => other.to_string(),
    }
}

fn report(r: &Value, formats: &[Format]) -> String {
    let mut md = String::new();
    md.push_str("# Index format measurements\n\n");
    md.push_str(&format!(
        "Machine: {} {}, {} logical CPUs, {} build. Seed {}. Generated by `index-eval bench`.\n\n",
        r["machine"]["os"].as_str().unwrap_or(""),
        r["machine"]["arch"].as_str().unwrap_or(""),
        r["machine"]["cpus"],
        r["machine"]["profile"].as_str().unwrap_or(""),
        r["seed"]
    ));
    md.push_str("Query timings are CPMerge-style retrieval with Jaccard, 900 queries (300 exact terms, 300 one-character typos, 300 two-word strings), warm pass unless noted. The OS file cache was not evicted, so \"open\" is the first open in a fresh process with the file likely cached.\n\n");
    let mut errors: Vec<String> = Vec::new();
    for size in r["sizes"].as_array().into_iter().flatten() {
        let b = &size["baseline"];
        md.push_str(&format!(
            "## {}\n\n{} terms, {} concepts, {} distinct grams, {} postings. Building the model (generation, core store, arrays) took {} s with peak resident {} MB.\n\n",
            size["source"].as_str().unwrap_or(""),
            b["terms"], b["concepts"], b["grams"], b["postings"],
            f(&b["model_seconds"]), f(&b["peak_resident_mb"])
        ));
        md.push_str("| Format | File MB | Write s | Build peak MB | Open ms (validate / trust) | Resident after open MB (validate / trust) | Private after open MB (validate) | p50 / p99 µs @0.7 | QPS @0.7 | p50 / p99 µs @0.9 | First-pass p50 µs @0.7 | Verified |\n|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|\n");
        for &format in formats {
            let n = format.name();
            let build = &size["builds"][n];
            let v = &size["queries"][n]["validate"];
            let t = &size["queries"][n]["trust"];
            let w7 = &v["warm_pass"]["0.7"];
            let w9 = &v["warm_pass"]["0.9"];
            let ver = &size["verify"][n];
            let verified = match (ver["error"].as_str(), size["verify"]["error"].as_str()) {
                (Some(e), _) | (_, Some(e)) => format!("error: {e}"),
                _ => {
                    let c = ver["compared"].as_u64().unwrap_or(0);
                    let m = ver["mismatched"].as_u64().unwrap_or(0);
                    let e = ver["errors"].as_u64().unwrap_or(0);
                    let extra = if e > 0 {
                        format!(", {e} errors")
                    } else {
                        String::new()
                    };
                    format!("{}/{c} equal{extra}", c.saturating_sub(m + e))
                }
            };
            for (what, v) in [
                ("build", build),
                ("validating open", v),
                ("trusting open", t),
            ] {
                if let Some(e) = v["error"].as_str() {
                    let source = size["source"].as_str().unwrap_or("");
                    errors.push(format!("{source} {n} {what}: {e}"));
                }
            }
            md.push_str(&format!(
                "| {n} | {} | {} | {} | {} / {} | {} / {} | {} | {} / {} | {} | {} / {} | {} | {verified} |\n",
                f(&build["file_mb"]), f(&build["write_seconds"]), f(&build["peak_resident_mb"]),
                f(&v["open_ms"]), f(&t["open_ms"]),
                f(&v["after_open"]["resident_mb"]), f(&t["after_open"]["resident_mb"]),
                f(&v["after_open"]["private_mb"]),
                f(&w7["median_us"]), f(&w7["p99_us"]), f(&w7["qps"]),
                f(&w9["median_us"]), f(&w9["p99_us"]),
                f(&v["first_pass"]["0.7"]["median_us"]),
            ));
        }
        md.push('\n');
        md.push_str("Median µs by query kind (warm, validate, 0.7): ");
        let kinds: Vec<String> = formats
            .iter()
            .map(|fmt| {
                let k = &size["queries"][fmt.name()]["validate"]["warm_pass"]["0.7"]["median_us_by_kind"];
                format!("{} exact {} / typo {} / two-word {}", fmt.name(), f(&k["exact"]), f(&k["typo"]), f(&k["two_word"]))
            })
            .collect();
        md.push_str(&kinds.join("; "));
        md.push_str(".\n\n");
    }
    md.push_str("## Several processes sharing one index (largest size, 3 processes, after one query pass)\n\n| Format | Resident MB per process | Private MB per process | Shareable resident MB | Resident MB also mapped by another process |\n|---|---:|---:|---:|---:|\n");
    for &format in formats {
        let v = &r["sharing"][format.name()];
        match v.as_array() {
            Some(list) => {
                let col = |k: &dyn Fn(&Value) -> &Value| {
                    list.iter().map(|x| f(k(x))).collect::<Vec<_>>().join(" / ")
                };
                md.push_str(&format!(
                    "| {} | {} | {} | {} | {} |\n",
                    format.name(),
                    col(&|x| &x["memory"]["resident_mb"]),
                    col(&|x| &x["memory"]["private_mb"]),
                    col(&|x| &x["shareable_mb"]),
                    col(&|x| &x["shared_with_others_mb"]),
                ));
            }
            None => md.push_str(&format!("| {} | {} | | | |\n", format.name(), v)),
        }
    }
    md.push_str("\n## Several sources in one process (all sizes open at once, then one query pass each)\n\n| Format | Resident MB after open | Private MB after open | Resident MB after queries | Private MB after queries |\n|---|---:|---:|---:|---:|\n");
    for &format in formats {
        let v = &r["several_sources"][format.name()];
        md.push_str(&format!(
            "| {} | {} | {} | {} | {} |\n",
            format.name(),
            f(&v["after_open"]["resident_mb"]),
            f(&v["after_open"]["private_mb"]),
            f(&v["after_queries"]["resident_mb"]),
            f(&v["after_queries"]["private_mb"]),
        ));
    }
    if !errors.is_empty() {
        md.push_str(
            "
## Errors

",
        );
        for e in &errors {
            md.push_str(&format!(
                "- {e}
"
            ));
        }
    }
    md
}
