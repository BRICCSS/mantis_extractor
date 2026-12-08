//! Robustness: open damaged and hostile files in child processes and classify what happens.
//! Also writes the small sample files used by the portability test.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use serde_json::{Value, json};
use speed_metal_oxide::Measure;

use crate::formats::{Format, db, header};
use crate::model::{self, IndexView, Model};
use crate::{Args, synth, with_view};

/// Queries and the expected sorted result terms (Jaccard 0.7), plus concepts of each first hit.
#[derive(Serialize, Deserialize)]
pub struct Expected {
    pub queries: Vec<String>,
    pub results: Vec<Vec<String>>,
    pub first_concepts: Vec<Vec<(String, bool, Vec<String>)>>,
    /// CRC-32 over every term and its concepts, to catch silent damage the queries miss.
    pub digest: u32,
}

fn digest<V: IndexView>(v: &V) -> model::Result<u32> {
    let mut h = crc32fast::Hasher::new();
    for id in 0..v.num_terms() as u32 {
        h.update(v.term(id)?.as_bytes());
        for (concept, preferred, cats) in v.concepts(id)? {
            h.update(concept.as_bytes());
            h.update(&[u8::from(preferred)]);
            for c in cats {
                h.update(c.as_bytes());
            }
        }
    }
    Ok(h.finalize())
}

pub fn results<V: IndexView>(v: &V, queries: &[String]) -> model::Result<Expected> {
    let mut results = Vec::new();
    let mut first_concepts = Vec::new();
    for q in queries {
        let ids = model::retrieve(v, q, Measure::Jaccard, 0.7)?;
        let mut terms = ids
            .iter()
            .map(|&id| v.term(id).map(|t| t.into_owned()))
            .collect::<model::Result<Vec<_>>>()?;
        terms.sort_unstable();
        first_concepts.push(match ids.first() {
            Some(&id) => v.concepts(id)?,
            None => Vec::new(),
        });
        results.push(terms);
    }
    Ok(Expected {
        queries: queries.to_vec(),
        results,
        first_concepts,
        digest: digest(v)?,
    })
}

pub fn expected_for(model: &Model, seed: u64) -> Expected {
    let q = synth::queries(seed, &model.terms, 20);
    let queries: Vec<String> = q.all().map(str::to_owned).collect();
    results(model, &queries).expect("results from an in-memory model")
}

pub fn small_model(seed: u64, terms: usize) -> Model {
    Model::from_store(
        &synth::vocabulary(seed, terms),
        &format!("synthetic-{terms}"),
    )
}

/// `robust-case`: open one file and compare with the expected results. Prints one JSON line.
pub fn case(args: &Args) -> Result<Value, String> {
    let format = args.format()?;
    let file = args.path("--file")?;
    let validate = args.flag("--validate");
    let expected: Expected = serde_json::from_slice(
        &std::fs::read(args.path("--expected")?).map_err(|e| e.to_string())?,
    )
    .map_err(|_| "bad expected file")?;
    std::panic::set_hook(Box::new(|_| {}));
    let outcome = std::panic::catch_unwind(|| -> (String, String) {
        let opened = match format.open(&file, validate) {
            Ok(o) => o,
            Err(e) => return ("error at open".into(), e.to_string()),
        };
        let got = with_view!(&opened, v => results(v, &expected.queries));
        match got {
            Err(e) => ("error at read".into(), e.to_string()),
            Ok(got)
                if got.results == expected.results
                    && got.first_concepts == expected.first_concepts
                    && got.digest == expected.digest =>
            {
                ("same results".into(), String::new())
            }
            Ok(_) => ("wrong results".into(), String::new()),
        }
    });
    let (outcome, detail) = outcome.unwrap_or_else(|_| ("panic".into(), String::new()));
    Ok(json!({"outcome": outcome, "detail": detail}))
}

fn flip(bytes: &mut [u8], at: usize) {
    if let Some(b) = bytes.get_mut(at) {
        *b ^= 0x5A;
    }
}

fn set_u32(bytes: &mut [u8], at: usize, value: u32) {
    if bytes.len() >= at + 4 {
        bytes[at..at + 4].copy_from_slice(&value.to_le_bytes());
    }
}

/// Section byte range (absolute) in a custom or fst file, from its section table.
fn section(bytes: &[u8], index: usize) -> (usize, usize) {
    let at = header::LEN + 8 + index * 16;
    let off = u64::from_le_bytes(bytes[at..at + 8].try_into().expect("8")) as usize;
    let len = u64::from_le_bytes(bytes[at + 8..at + 16].try_into().expect("8")) as usize;
    (header::LEN + off, header::LEN + off + len)
}

const FLIPS: usize = 32;

/// All damaged variants of one clean file: (name, bytes, description).
fn variants(format: Format, clean: &[u8]) -> Vec<(String, Vec<u8>)> {
    let mut v: Vec<(String, Vec<u8>)> = vec![
        ("empty file".into(), Vec::new()),
        (
            "truncated to half".into(),
            clean[..clean.len() / 2].to_vec(),
        ),
        (
            "truncated to 64 bytes".into(),
            clean[..64.min(clean.len())].to_vec(),
        ),
    ];
    let mut b = clean.to_vec();
    flip(&mut b, 20);
    v.push(("byte flipped in header".into(), b));
    // Seeded positions spread over the body (after the first 64 bytes).
    let mut rng = synth::Rng::new(clean.len() as u64);
    let positions: Vec<usize> = (0..FLIPS)
        .map(|_| 64 + rng.below(clean.len() - 64))
        .collect();
    for (k, &at) in positions.iter().enumerate() {
        let mut b = clean.to_vec();
        flip(&mut b, at);
        v.push((format!("byte flipped in body #{}", k + 1), b));
    }
    if format != Format::Redb {
        let mut b = clean.to_vec();
        set_u32(&mut b, header::VERSION_OFFSET, 999);
        v.push(("wrong format version".into(), b));
        for (k, &at) in positions.iter().enumerate() {
            let mut b = clean.to_vec();
            flip(&mut b, at);
            header::reseal(&mut b);
            v.push((
                format!("hostile: body flip #{} with valid checksum", k + 1),
                b,
            ));
        }
    }
    if matches!(format, Format::Custom | Format::Fst) {
        // Section table entry for the postings section: length far past the end.
        let mut b = clean.to_vec();
        let at = header::LEN + 8 + 15 * 16 + 8;
        b[at..at + 8].copy_from_slice(&(u64::MAX / 4).to_le_bytes());
        header::reseal(&mut b);
        v.push(("hostile: section length past end".into(), b));
        let (_, pb) = section(clean, 14);
        let mut b = clean.to_vec();
        set_u32(&mut b, pb - 4, 0xFFFF_FFF0);
        header::reseal(&mut b);
        v.push(("hostile: posting offset past end".into(), b));
        let (sa, _) = section(clean, 15);
        let mut b = clean.to_vec();
        set_u32(&mut b, sa, 0xFFFF_FFFF);
        header::reseal(&mut b);
        v.push(("hostile: posting ID out of range".into(), b));
        let (ta, _) = section(clean, 2);
        let mut b = clean.to_vec();
        set_u32(&mut b, ta + 8, 0x7FFF_FFFF);
        header::reseal(&mut b);
        v.push(("hostile: term offset past end".into(), b));
        let (sa, sb) = section(clean, 15);
        let mut b = clean.to_vec();
        let mid = sa + ((sb - sa) / 8) * 4;
        set_u32(&mut b, mid, 0);
        header::reseal(&mut b);
        v.push(("hostile: posting list out of order".into(), b));
    }
    v
}

fn run_case(format: Format, file: &Path, expected: &Path, validate: bool) -> Value {
    let exe = std::env::current_exe().expect("current exe");
    let mut cmd = Command::new(exe);
    cmd.args([
        "robust-case",
        "--format",
        format.name(),
        "--file",
        &file.display().to_string(),
        "--expected",
        &expected.display().to_string(),
    ]);
    if validate {
        cmd.arg("--validate");
    }
    let mut child = match cmd.stdout(Stdio::piped()).stderr(Stdio::null()).spawn() {
        Ok(c) => c,
        Err(e) => return json!({"outcome": "harness error", "detail": e.to_string()}),
    };
    let start = Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(status)) => {
                let out = child
                    .wait_with_output()
                    .map(|o| o.stdout)
                    .unwrap_or_default();
                let text = String::from_utf8_lossy(&out);
                return match text
                    .lines()
                    .last()
                    .and_then(|l| serde_json::from_str::<Value>(l).ok())
                {
                    Some(v) if status.success() => v,
                    _ => json!({"outcome": "process crashed", "detail": format!("{status}")}),
                };
            }
            Ok(None) if start.elapsed() > Duration::from_secs(30) => {
                let _ = child.kill();
                return json!({"outcome": "hung (killed after 30 s)", "detail": ""});
            }
            Ok(None) => std::thread::sleep(Duration::from_millis(20)),
            Err(e) => return json!({"outcome": "harness error", "detail": e.to_string()}),
        }
    }
}

pub fn run(args: &Args) -> Result<Value, String> {
    let work = args.path("--work")?.join("robust");
    let out = args.path("--out")?;
    std::fs::create_dir_all(&work).map_err(|e| e.to_string())?;
    let model = small_model(7, 2000);
    let expected = expected_for(&model, 7);
    let expected_path = work.join("expected.json");
    std::fs::write(&expected_path, serde_json::to_vec(&expected).expect("json"))
        .map_err(|e| e.to_string())?;
    let mut table: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    for format in Format::ALL {
        let clean_path = work.join(format!("clean.{}", format.extension()));
        format
            .write(&model, &clean_path)
            .map_err(|e| e.to_string())?;
        let clean = std::fs::read(&clean_path).map_err(|e| e.to_string())?;
        let mut cases: Vec<(String, PathBuf)> = vec![("clean file".into(), clean_path.clone())];
        for (i, (name, bytes)) in variants(format, &clean).into_iter().enumerate() {
            let path = work.join(format!("case{i}.{}", format.extension()));
            std::fs::write(&path, bytes).map_err(|e| e.to_string())?;
            cases.push((name, path));
        }
        if format == Format::Redb {
            let path = work.join("wrong-version.redb");
            db::write(&model, &path, 999).map_err(|e| e.to_string())?;
            cases.push(("wrong format version".into(), path));
        }
        for (name, path) in cases {
            eprintln!("[robust] {} {name}", format.name());
            let validate = run_case(format, &path, &expected_path, true);
            let trust = run_case(format, &path, &expected_path, false);
            table.entry(format.name().into()).or_default().push(json!({
                "case": name, "validate": validate, "trust": trust,
            }));
        }
    }
    let result = json!(table);
    std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
    std::fs::write(
        out.join("robust.json"),
        serde_json::to_string_pretty(&result).expect("json"),
    )
    .map_err(|e| e.to_string())?;
    std::fs::write(out.join("robust.md"), robust_report(&table)).map_err(|e| e.to_string())?;
    Ok(json!({"written": out.join("robust.md").display().to_string()}))
}

fn robust_report(table: &BTreeMap<String, Vec<Value>>) -> String {
    let mut md = String::from(
        "# Robustness of each format against damaged and hostile files\n\nEach case runs in its own process (debug build) on a 2,000-term synthetic index. \"Hostile\" cases edit the body and then recompute the CRC-32, so they model a file crafted to pass the checksum. Outcomes: an error (good), `same results` (the damage missed anything read), `wrong results` (silent), `panic` (caught, process survives), `process crashed` (for example an access violation), or `hung`.\n\n",
    );
    for format in Format::ALL {
        let (v, t) = format.modes();
        md.push_str(&format!(
            "## {}\n\nValidate = {v}. Trust = {t}.\n\n| Case | Validate | Trust |\n|---|---|---|\n",
            format.name()
        ));
        for row in table.get(format.name()).into_iter().flatten() {
            let cell = |v: &Value| {
                let o = v["outcome"].as_str().unwrap_or("");
                match v["detail"].as_str() {
                    Some(d) if !d.is_empty() => format!("{o} ({d})"),
                    _ => o.to_owned(),
                }
            };
            md.push_str(&format!(
                "| {} | {} | {} |\n",
                row["case"].as_str().unwrap_or(""),
                cell(&row["validate"]),
                cell(&row["trust"])
            ));
        }
        md.push('\n');
    }
    md
}

/// `sample`: write the small committed sample files and their expected results.
pub fn write_samples(args: &Args) -> Result<Value, String> {
    let out = args.path("--out")?;
    std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
    let model = small_model(1, 120);
    for format in Format::ALL {
        format
            .write(&model, &out.join(format!("sample.{}", format.extension())))
            .map_err(|e| e.to_string())?;
    }
    let expected = expected_for(&model, 1);
    std::fs::write(
        out.join("expected.json"),
        serde_json::to_string_pretty(&expected).expect("json"),
    )
    .map_err(|e| e.to_string())?;
    Ok(json!({"written": out.display().to_string()}))
}

/// Open a sample and compare with its expected results (used by the portability test).
#[cfg(test)]
pub fn check_sample(format: Format, path: &Path, expected: &Expected) -> Result<(), String> {
    let opened = format.open(path, true).map_err(|e| e.to_string())?;
    let got = with_view!(&opened, v => results(v, &expected.queries)).map_err(|e| e.to_string())?;
    if got.results != expected.results
        || got.first_concepts != expected.first_concepts
        || got.digest != expected.digest
    {
        return Err(format!("{} sample gives different results", format.name()));
    }
    Ok(())
}
