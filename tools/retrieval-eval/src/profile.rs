//! M8b: measurements that explain where the matcher's time goes on a real vocabulary.
//!
//! - `profile-loop` matches the same documents over and over for a fixed time, so that a
//!   sampling profiler attached to the process sees only matching.
//! - `candidates` replays the matcher's per-span steps through the core's public API (span
//!   generation, query normalization, CPMerge retrieval on an in-memory index of the same
//!   vocabulary, rescoring, concept links) and counts what each step handles. The replay is
//!   checked against the real `Matcher` on the index file: both must find the same groups.
//!
//! Only aggregate numbers are printed: no text, terms, trigrams or concept IDs (R12).

use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::time::Instant;

use speed_metal_oxide::{
    BuildOptions, CandidateRetriever, InvertedIndex, MatchOptions, Matcher, Measure,
    SimpleTokenizer, SpanRules, Tokenizer, collect_stopwords, load_rrf_files,
};

use crate::texts::{self, Counts};
use crate::{Args, write_out};

/// A JSON array of strings, as `quickumls_timing.py` saves QuickUMLS's stopwords. Handles the
/// escapes `json.dumps` writes; anything else is an error.
fn json_strings(text: &str) -> Result<Vec<String>, String> {
    let bad = || "stopwords file is not a JSON array of strings".to_owned();
    let mut chars = text.trim().chars().peekable();
    if chars.next() != Some('[') {
        return Err(bad());
    }
    let mut out = Vec::new();
    loop {
        while chars.peek().is_some_and(|c| c.is_whitespace() || *c == ',') {
            chars.next();
        }
        match chars.next() {
            Some(']') => return Ok(out),
            Some('"') => {}
            _ => return Err(bad()),
        }
        let mut word = String::new();
        loop {
            match chars.next().ok_or_else(bad)? {
                '"' => break,
                '\\' => match chars.next().ok_or_else(bad)? {
                    'u' => {
                        let hex: String = chars.by_ref().take(4).collect();
                        let code = u32::from_str_radix(&hex, 16).map_err(|_| bad())?;
                        word.push(char::from_u32(code).ok_or_else(bad)?);
                    }
                    'n' => word.push('\n'),
                    't' => word.push('\t'),
                    c @ ('"' | '\\' | '/') => word.push(c),
                    _ => return Err(bad()),
                },
                c => word.push(c),
            }
        }
        out.push(word);
    }
}

/// Span rules as M10a's Python runs used them: QuickUMLS's stopwords, syntax rules on.
fn span_rules(args: &Args) -> Result<SpanRules, String> {
    let path = args.path("--stopwords")?;
    let text = std::fs::read_to_string(&path).map_err(|e| format!("stopwords: {:?}", e.kind()))?;
    Ok(SpanRules {
        stopwords: collect_stopwords(json_strings(&text)?),
        stop_at_invalid_middle: true,
        ..Default::default()
    })
}

fn abstracts(args: &Args) -> Result<Vec<String>, String> {
    let docs = args.usize("--docs", 50)?;
    let set = texts::medmentions(
        &args.path("--medmentions")?,
        Counts {
            title: 0,
            abstracts: docs,
            long: 0,
        },
    )?;
    Ok(set.abstracts)
}

fn measure(args: &Args) -> Result<Measure, String> {
    args.get("--measure")
        .unwrap_or("jaccard")
        .parse()
        .map_err(str::to_owned)
}

fn float(args: &Args, name: &str, default: f64) -> Result<f64, String> {
    args.get(name).map_or(Ok(default), |v| {
        v.parse().map_err(|_| format!("bad {name}"))
    })
}

/// Match the first `--docs` abstracts again and again for `--seconds`, then print the time per
/// pass. Progress goes to stderr every 10 passes.
pub fn cmd_profile_loop(args: &Args) -> Result<(), String> {
    let docs = abstracts(args)?;
    let options = MatchOptions {
        measure: measure(args)?,
        threshold: float(args, "--threshold", 0.7)?,
        span_rules: span_rules(args)?,
        ..Default::default()
    };
    let seconds = float(args, "--seconds", 60.0)?;
    let matcher = Matcher::open(args.path("--index")?, false).map_err(|e| e.to_string())?;
    // One untimed pass, so the profile isn't dominated by first-touch page faults.
    for doc in &docs {
        matcher
            .match_text(doc, &options)
            .map_err(|e| e.to_string())?;
    }
    let started = Instant::now();
    let mut passes = 0usize;
    let mut groups = 0usize;
    while started.elapsed().as_secs_f64() < seconds {
        for doc in &docs {
            groups += matcher
                .match_text(doc, &options)
                .map_err(|e| e.to_string())?
                .len();
        }
        passes += 1;
        if passes.is_multiple_of(10) {
            eprintln!("{passes} passes, {:.0} s", started.elapsed().as_secs_f64());
        }
    }
    let elapsed = started.elapsed().as_secs_f64();
    println!(
        "profile-loop: {:?} {}: {passes} passes of {} documents in {elapsed:.1} s; \
         {:.1} ms per document; {} groups per pass",
        options.measure,
        options.threshold,
        docs.len(),
        elapsed * 1e3 / (passes * docs.len()).max(1) as f64,
        groups / passes.max(1),
    );
    Ok(())
}

/// Padded character trigrams with SimString's occurrence suffixes: the core's
/// `retrieval_grams`, which isn't public, copied for counting posting-list lengths.
fn retrieval_grams(text: &str) -> HashSet<String> {
    let mut chars: Vec<_> = text.chars().collect();
    if chars.len() < 3 {
        chars.resize(3, '\u{1}');
    }
    let mut counts = HashMap::new();
    let mut grams = HashSet::new();
    for window in chars.windows(3) {
        let count = counts.entry(window).or_insert(0usize);
        *count += 1;
        let mut gram: String = window.iter().collect();
        if *count > 1 {
            gram.push_str(&count.to_string());
        }
        grams.insert(gram);
    }
    grams
}

/// Jaccard, Dice, Cosine and Overlap from counts, as the core computes them.
fn from_counts(measure: Measure, common: usize, left: usize, right: usize) -> f64 {
    let (n, x, y) = (common as f64, left as f64, right as f64);
    match measure {
        Measure::Jaccard => n / (x + y - n),
        Measure::Dice => 2.0 * n / (x + y),
        Measure::Cosine => n / (x * y).sqrt(),
        Measure::Overlap => n / x.min(y),
    }
}

/// The core's `min_overlap`: the smallest overlap with which a term of `size` grams can reach
/// the threshold.
fn min_overlap(measure: Measure, threshold: f64, query: usize, size: usize) -> Option<usize> {
    let most = query.min(size);
    if from_counts(measure, most, query, size) < threshold {
        return None;
    }
    (1..=most).find(|&c| from_counts(measure, c, query, size) >= threshold)
}

/// One candidate span, as the matcher queries it.
struct Span {
    doc: usize,
    start: usize,
    end: usize,
    query: String,
}

/// Values of one quantity, one per span or per document.
#[derive(Default)]
struct Dist(Vec<f64>);

impl Dist {
    fn push(&mut self, value: impl Into<f64>) {
        self.0.push(value.into());
    }

    /// Median, p90, p99, maximum and mean, formatted as table cells.
    fn cells(&mut self) -> String {
        self.0.sort_by(f64::total_cmp);
        let at = |p: f64| {
            if self.0.is_empty() {
                return 0.0;
            }
            let rank = ((self.0.len() as f64 * p).ceil() as usize).clamp(1, self.0.len());
            self.0[rank - 1]
        };
        let mean = self.sum() / self.0.len().max(1) as f64;
        [at(0.5), at(0.9), at(0.99), at(1.0), mean]
            .map(fmt)
            .join(" | ")
    }

    fn sum(&self) -> f64 {
        self.0.iter().sum()
    }
}

fn fmt(value: f64) -> String {
    if value == value.trunc() || value.abs() >= 100.0 {
        format!("{value:.0}")
    } else {
        format!("{value:.2}")
    }
}

/// Count, per span and threshold, what each step of matching handles. See the module docs.
pub fn cmd_candidates(args: &Args) -> Result<(), String> {
    let docs = abstracts(args)?;
    let rules = span_rules(args)?;
    let measure = measure(args)?;
    let thresholds: Vec<f64> = args
        .get("--thresholds")
        .unwrap_or("0.7,0.8,0.9,1.0")
        .split(',')
        .map(|t| t.parse().map_err(|_| "bad --thresholds".to_owned()))
        .collect::<Result<_, _>>()?;
    let options = BuildOptions {
        lowercase: true,
        ..Default::default()
    };

    // Spans, exactly as the matcher generates them with its default window and minimum length.
    let defaults = MatchOptions::default();
    let mut spans = Vec::new();
    for (doc, text) in docs.iter().enumerate() {
        let tokens = SimpleTokenizer.tokenize(text);
        rules
            .visit_spans(
                text,
                &tokens,
                defaults.window,
                defaults.min_match_length,
                false,
                |s| {
                    let query = options.normalize_query(&s.text, false).unwrap_or_default();
                    spans.push(Span {
                        doc,
                        start: s.start,
                        end: s.end,
                        query,
                    });
                },
            )
            .map_err(|e| e.to_string())?;
    }
    let distinct_queries = spans
        .iter()
        .map(|s| s.query.as_str())
        .collect::<HashSet<_>>()
        .len();
    let mut per_doc_distinct = 0usize;
    for doc in 0..docs.len() {
        per_doc_distinct += spans
            .iter()
            .filter(|s| s.doc == doc)
            .map(|s| s.query.as_str())
            .collect::<HashSet<_>>()
            .len();
    }
    eprintln!("{} spans; loading the vocabulary", spans.len());

    let started = Instant::now();
    let store = load_rrf_files(&args.path("--conso")?, &args.path("--sty")?, options)
        .map_err(|e| e.to_string())?;
    let load_s = started.elapsed().as_secs_f64();
    let started = Instant::now();
    let inverted = InvertedIndex::new(&store).map_err(|e| e.to_string())?;
    let index_s = started.elapsed().as_secs_f64();
    let terms = store.terms().len();
    eprintln!("{terms} terms loaded in {load_s:.0} s, indexed in {index_s:.0} s");

    // Posting-list lengths, by gram and term size, for every gram some query has.
    let query_grams: Vec<HashSet<String>> =
        spans.iter().map(|s| retrieval_grams(&s.query)).collect();
    let wanted: HashSet<&str> = query_grams.iter().flatten().map(String::as_str).collect();
    let mut postings: HashMap<&str, BTreeMap<usize, u64>> = HashMap::new();
    let mut by_size_terms: BTreeMap<usize, u64> = BTreeMap::new();
    for term in store.terms() {
        let grams = retrieval_grams(term);
        *by_size_terms.entry(grams.len()).or_default() += 1;
        for gram in &grams {
            if let Some(&key) = wanted.get(gram.as_str()) {
                *postings
                    .entry(key)
                    .or_default()
                    .entry(grams.len())
                    .or_default() += 1;
            }
        }
    }
    eprintln!("posting lengths counted for {} query grams", wanted.len());

    let mut report = format!(
        "## Candidate volume ({} first MedMentions abstracts, {measure:?})\n\n\
         - Vocabulary: {terms} distinct terms (lowercased), loaded in {load_s:.0} s and \
         indexed in memory in {index_s:.0} s.\n\
         - Term sizes (padded trigrams per term): {} distinct, from {} to {}; CPMerge's size \
         loop visits every one for every query.\n\
         - {} spans queried, {:.1} per document; {distinct_queries} distinct normalized \
         queries in all, and {:.1} distinct per document ({:.0}% of spans repeat a query \
         already made in the same document).\n",
        docs.len(),
        by_size_terms.len(),
        by_size_terms.keys().next().copied().unwrap_or(0),
        by_size_terms.keys().next_back().copied().unwrap_or(0),
        spans.len(),
        spans.len() as f64 / docs.len() as f64,
        per_doc_distinct as f64 / docs.len() as f64,
        100.0 * (1.0 - per_doc_distinct as f64 / spans.len().max(1) as f64),
    );

    // Lengths of the query grams' posting lists over every size, one value per gram occurrence.
    let mut gram_lengths = Dist::default();
    let mut missing = 0usize;
    for grams in &query_grams {
        for gram in grams {
            let total: u64 = postings.get(gram.as_str()).map_or(0, |m| m.values().sum());
            if total == 0 {
                missing += 1;
            }
            gram_lengths.push(total as f64);
        }
    }
    let occurrences = gram_lengths.0.len();
    report.push_str(&format!(
        "- Posting-list length of each query gram over all term sizes (one value per gram \
         in each span; {missing} of {occurrences} occur in no term):\n\n\
         | | median | p90 | p99 | max | mean |\n|---|---:|---:|---:|---:|---:|\n\
         | terms with the gram | {} |\n\n",
        gram_lengths.cells(),
    ));

    // With --dump, the normalized queries (one per span, in order) go to queries.txt in that
    // folder, for timing SimString on exactly the same queries. They hold input text: keep the
    // folder under target/, which git ignores, and never commit it.
    let dump = args.get("--dump").map(std::path::PathBuf::from);
    if let Some(dir) = &dump {
        if spans.iter().any(|s| s.query.contains(['\n', '\r'])) {
            return Err("a query holds a line break; can't dump one query per line".into());
        }
        let lines: Vec<&str> = spans.iter().map(|s| s.query.as_str()).collect();
        std::fs::write(dir.join("queries.txt"), lines.join("\n") + "\n")
            .map_err(|e| format!("dump: {:?}", e.kind()))?;
    }

    let matcher = Matcher::open(args.path("--index")?, false).map_err(|e| e.to_string())?;
    for &threshold in &thresholds {
        // Per span: retrieval microseconds and candidates, written with --dump.
        let mut timings = String::new();
        let mut d: BTreeMap<&str, Dist> = BTreeMap::new();
        let mut retrieve_s = 0.0;
        let mut rescore_s = 0.0;
        let mut links_s = 0.0;
        let mut replay: Vec<Vec<(usize, usize, usize)>> = vec![Vec::new(); docs.len()];
        let mut per_doc: Vec<[f64; 6]> = vec![[0.0; 6]; docs.len()];
        let budget = float(args, "--budget", 1800.0)?;
        let cell = Instant::now();
        for (i, span) in spans.iter().enumerate() {
            if cell.elapsed().as_secs_f64() > budget {
                return Err(format!(
                    "threshold {threshold}: stopped after {budget} s at span {i}"
                ));
            }
            let grams = &query_grams[i];
            let n = grams.len();
            // Lists CPMerge touches: per term size, each query gram's non-empty run.
            let mut touched = 0u64;
            let mut merged = 0u64;
            let mut sizes_read = 0u64;
            for &size in by_size_terms.keys() {
                let Some(tau) = min_overlap(measure, threshold, n, size) else {
                    continue;
                };
                let mut lens: Vec<u64> = grams
                    .iter()
                    .filter_map(|g| postings.get(g.as_str()).and_then(|m| m.get(&size)).copied())
                    .collect();
                if lens.len() < tau {
                    continue;
                }
                lens.sort_unstable();
                let split = n - tau + 1 - (n - lens.len());
                touched += lens.iter().sum::<u64>();
                merged += lens[..split].iter().sum::<u64>();
                sizes_read += 1;
            }

            let t = Instant::now();
            let ids = inverted
                .retrieve(&span.query, measure, threshold)
                .map_err(|e| e.to_string())?;
            let seconds = t.elapsed().as_secs_f64();
            retrieve_s += seconds;
            timings.push_str(&format!("{:.1}\t{}\n", seconds * 1e6, ids.len()));

            let t = Instant::now();
            let scored: Vec<(usize, f64)> = ids
                .iter()
                .map(|&id| {
                    let term = store.term(id as usize).unwrap_or_default();
                    (id as usize, measure.reported_similarity(&span.query, term))
                })
                .collect();
            rescore_s += t.elapsed().as_secs_f64();
            let nonzero = scored.iter().filter(|(_, s)| *s != 0.0).count();
            let above = scored.iter().filter(|(_, s)| *s >= threshold).count();

            let t = Instant::now();
            let mut links = 0usize;
            let mut concepts = BTreeSet::new();
            for &(id, score) in &scored {
                if score == 0.0 {
                    continue;
                }
                for (concept, _, _) in store.concepts(id) {
                    links += 1;
                    concepts.insert(concept);
                }
            }
            links_s += t.elapsed().as_secs_f64();
            if !concepts.is_empty() {
                replay[span.doc].push((span.start, span.end, concepts.len()));
            }

            d.entry("a. query grams").or_default().push(n as f64);
            d.entry("b. term sizes searched")
                .or_default()
                .push(sizes_read as f64);
            d.entry("c. postings in the lists touched")
                .or_default()
                .push(touched as f64);
            d.entry("d. postings merged (shortest lists)")
                .or_default()
                .push(merged as f64);
            d.entry("e. candidates retrieved")
                .or_default()
                .push(ids.len() as f64);
            d.entry("f. candidates with reported score > 0")
                .or_default()
                .push(nonzero as f64);
            d.entry("g. candidates with reported score ≥ threshold")
                .or_default()
                .push(above as f64);
            d.entry("h. concept links built")
                .or_default()
                .push(links as f64);
            d.entry("i. entries in the group (distinct concepts)")
                .or_default()
                .push(concepts.len() as f64);
            let row = &mut per_doc[span.doc];
            row[0] += touched as f64;
            row[1] += merged as f64;
            row[2] += ids.len() as f64;
            row[3] += nonzero as f64;
            row[4] += links as f64;
            row[5] += concepts.len() as f64;
        }

        // The replay must find what the matcher finds, with best match off.
        let options = MatchOptions {
            measure,
            threshold,
            best_match: false,
            span_rules: rules.clone(),
            ..Default::default()
        };
        let mut checked = 0usize;
        for (doc, text) in docs.iter().enumerate() {
            let groups = matcher
                .match_text(text, &options)
                .map_err(|e| e.to_string())?;
            let found: Vec<(usize, usize, usize)> = groups
                .iter()
                .map(|g| (g[0].start, g[0].end, g.len()))
                .collect();
            if found != replay[doc] {
                return Err(format!(
                    "threshold {threshold}: the replay differs from the matcher on document {doc}"
                ));
            }
            checked += found.len();
        }

        let spans_with_candidates = d["e. candidates retrieved"]
            .0
            .iter()
            .filter(|&&c| c > 0.0)
            .count();
        report.push_str(&format!(
            "### {measure:?} {threshold}\n\n\
             The replay found the matcher's {checked} groups (best match off) exactly. \
             {spans_with_candidates} of {} spans retrieve at least one candidate. \
             Replay time over all spans: retrieval {:.0} ms, rescoring {:.0} ms, \
             concept links {:.0} ms.\n\n\
             Per span (the last column is the mean total per document):\n\n\
             | quantity | median | p90 | p99 | max | mean | per document |\n\
             |---|---:|---:|---:|---:|---:|---:|\n",
            spans.len(),
            retrieve_s * 1e3,
            rescore_s * 1e3,
            links_s * 1e3,
        ));
        for (label, dist) in &mut d {
            let per_document = fmt(dist.sum() / docs.len() as f64);
            report.push_str(&format!(
                "| {label} | {} | {per_document} |\n",
                dist.cells()
            ));
        }
        let labels = [
            "postings in the lists touched",
            "postings merged",
            "candidates retrieved",
            "candidates with score > 0",
            "concept links built",
            "entries",
        ];
        report.push_str(
            "\nPer document (distribution over documents):\n\n\
             | quantity | median | p90 | p99 | max | mean |\n|---|---:|---:|---:|---:|---:|\n",
        );
        for (k, label) in labels.iter().enumerate() {
            let mut dist = Dist(per_doc.iter().map(|r| r[k]).collect());
            report.push_str(&format!("| {label} | {} |\n", dist.cells()));
        }
        report.push('\n');
        if let Some(dir) = &dump {
            std::fs::write(dir.join(format!("cpmerge-{threshold}.tsv")), &timings)
                .map_err(|e| format!("dump: {:?}", e.kind()))?;
        }
        eprintln!("threshold {threshold} done");
    }
    write_out(args, &report)
}
