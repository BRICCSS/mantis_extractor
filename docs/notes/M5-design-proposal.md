# M5 design proposal: one extractor, several sources

**Status:** proposal for the maintainer, written from [tasks/M5-design-brief.md](../tasks/M5-design-brief.md). Nothing here is decided. Code references are to the core as of `a7fd7ec`.

## Summary

- **Shape.** A new core `Extractor` holds an ordered list of named **sources**. A source is a shared, immutable `Vocabulary` (concept store plus retrieval index, in memory today and file-backed after M4) plus that source's `SourceOptions`. Python gets `Vocabulary`, `Source` and `Extractor`. `Matcher` stays exactly as it is, as the one-source API with options passed per call.
- **Settings.** Anything that touches the vocabulary or the score belongs to the source. The tokenizer, sentence handling and the cross-source policy belong to the extractor. `best_match` and `ignore_syntax` stay per call (R8.8). Span rules (stopwords and the like) are set on the extractor, and a source can override them.
- **Windows.** Spans are generated once with the largest `window` and the smallest `min_match_length` among the sources, then filtered per source by token count and character length. This is exact: every source sees exactly the spans it would see alone (§1). The one new piece of data needed is a token count on `CandidateSpan`.
- **Results.** One group per (span, source). By default, overlaps are resolved within each source exactly as today, and the per-source result lists are concatenated in source order. An optional cross-source mode makes one global pass instead. `concept_id` stays the bare ID, and new fields `source` and `qualified_id` (`umls:C9000001`) are added.
- **Performance.** Tokenizing and windowing the text is about 1% of matching time or less, so sharing that work saves little CPU. The real savings are one call, one release of the GIL, one offset conversion and, under spaCy, one read of the `Doc` instead of N. Merging indexes is the only large performance lever left, and it conflicts with keeping licenses independent. Measure it later; don't design for it.

---

## 1. Settings split

| Option | Level | Reason |
|---|---|---|
| `threshold`, `similarity_name` (measure) | source | Scoring is per vocabulary (D1). |
| `lowercase`, `normalize_unicode`, `language` | source (fixed in the index) | Build options of the vocabulary (R8.4). |
| `keep_uppercase` | source | Only valid against a case-sensitive index. |
| `accepted_categories` / `accepted_semtypes` | source | Categories are vocabulary-specific (TUIs mean nothing to GeoNames). |
| `window`, `min_match_length` | source | Exact via the filtering rule below. |
| `overlapping_criteria` | source | Used by resolution within the source. |
| stopwords, negations, valid punctuation, `stop_at_invalid_middle` (`SpanRules`) | extractor default, optional source override | They change span generation itself, so they can't be filtered (see below). |
| tokenizer, sentence handling | extractor | Text is tokenized once (D1). |
| cross-source resolution | extractor | Needs one policy across all sources. |
| `best_match`, `ignore_syntax` | per call | QuickUMLS passes these per match call (R8.8). |

**Per-source options are fixed when the extractor is built.** This follows QuickUMLS, whose matching options are constructor arguments, and lets `threshold` and the case options be validated once, with errors that name the source. Changing options means building a new `Extractor`. That is cheap, because vocabularies are shared (`Arc`) rather than reloaded.

**Rule for `window` and `min_match_length`.** In `SpanRules::visit_spans` ([spans.rs](../../crates/core/src/spans.rs)), for start token *i* the inner loop visits *j* = 0, 1, … and stops at `window`. Each decision for (*i*, *j*) depends only on tokens *i*..=*i*+*j*, the span rules and `ignore_syntax`: the `break` at an invalid middle token, the `continue` from the end-token rule, and the `continue` when `char_length < min_match_length`. `window` only caps *j*, and `min_match_length` only appears in a `continue`. Therefore, for any *w* ≤ *W* and *m′* ≥ *m*:

> the spans from `visit_spans(W, m)` that have `token_count ≤ w` and `char_length ≥ m′`, in the order visited, are exactly `visit_spans(w, m′)` in the same order.

Here `token_count` is *j* + 1, counting DET and stopword tokens, as QuickUMLS's window does (reference §5a). The extractor sets *W* = max(`window`) and *m* = min(`min_match_length`) over the sources and, for each span, runs only the sources whose own limits accept it. `window = 0` gives no spans, as it does today.

**What can't be filtered.** Stopwords, negations, valid punctuation and `stop_at_invalid_middle` change the `break` and `continue` decisions, so different values give different span sets. Sources are grouped by equal `SpanRules` into **span profiles**, with one pass over the tokens per profile. Usually there is one profile. Token validation runs once, whatever the number of profiles. D1 lists stopwords among the per-source settings, so they are overridable. If you want the simpler rule (span rules on the extractor only), that's open question 2.

**Normalization.** The normalized query depends on `(lowercase, normalize_unicode, keep_uppercase)`. Each span is normalized once per distinct combination and the result is shared by the sources that use it.

## 2. Equivalence

These three properties are the compatibility promise and the core of M5's tests:

- **P1, one source = `Matcher`.** For any vocabulary *V*, valid options *O*, text and tokens: an extractor with a single source (*V*, the source part of *O*), called with *O*'s `best_match` and `ignore_syntax`, returns exactly `Matcher::match_tokens(text, tokens, O)`. The groups are the same, in the same order, with the same entries, and each group is tagged with its source.
- **P2, isolation.** With cross-source resolution off, an extractor with sources *S1*…*Sn* returns the concatenation of each *Sk*'s result when *Sk* is the only source. So filtering the output to one source gives exactly that source's result alone.
- **P3, determinism (R8.6).** The output is the same across runs, platforms and thread counts. Source order is declaration order, held in a `Vec`. Sets of categories and stopwords are only used for lookups, never iterated to produce output.

Why they hold: §1 gives each source its own spans, in its own order and with its own normalized query. Matching a span (`match_span`) and choosing the best matches (`select_best`) run per source on the same input lists that `Matcher` builds. `select_best` uses a stable sort, so the order of tied groups comes from the input order, which filtering preserves.

**Recommendation:** reimplement `Matcher::match_tokens` internally as a one-source extractor, so there is one code path. The unchanged M1–M3 tests then guard P1. Also add explicit tests for P1 (randomized: vocabularies, texts, options), for P2 (randomized windows, minimum lengths, thresholds, measures, category filters and normalization settings across two to four sources) and for P3 (the same input from several threads).

**One difference:** an invalid `threshold` or `keep_uppercase` fails when the extractor is built, not when it's called. `Matcher`'s behavior doesn't change.

## 3. Concept IDs and source names

- **Who names a source.** The user, when adding it to an extractor. After M4, an index header may record a suggested name (M4a lists "source name" in the header), and that becomes the default. The user can always override it, for example `umls2025` next to `umls2026`.
- **Allowed names.** Nonempty ASCII made of `a-z`, `0-9`, `_`, `-` and `.`. No colon. A duplicate name within one extractor is an error when it's built.
- **Format.** `qualified_id = f"{source}:{concept_id}"`. To split one, cut at the first colon. This works even when the bare ID contains colons, as SKOS URIs do.
- **Collisions.** Because names are unique within an extractor, two qualified IDs never collide. The same bare ID in two sources (for example two UMLS subsets) is two separate matches, not one.
- **Bare ID.** It stays available. **Recommendation:** `concept_id` remains the bare ID, and `qualified_id` is new. This keeps P1 exact, keeps `to_dict()["cui"]` a real CUI for QuickUMLS migration, and satisfies D1's "carries a namespaced concept ID". The alternative, a namespaced `concept_id` plus a `local_id`, makes multi-source output tidier but changes the meaning of an existing field (open question 1).
- The prefix lives only in results. It is never written into an index file, so renaming a source never forces a rebuild.

## 4. Results

**Grouping: one group per (span, source)**, not one group per span holding entries from several sources. Reasons:
- A group's entries are ranked by `similarity + preferred`. Scores from different sources aren't comparable: the measures can differ, and the reported overlap score is a raw count that can exceed 1 (D3). Mixing them in one ranked list would make the top entry meaningless.
- P2 needs each group to be exactly what the source alone would produce.
- Users who want one group per span can regroup by `(start, end)`.

Rust: `MatchEntry` doesn't change. The extractor returns `SourceGroup { source: usize, entries: MatchGroup }`, and `Extractor::source_name(i)` resolves the name. Python and the CLI copy the name onto each entry.

**Overlap resolution within sources (default, `best_match = True`):** each source runs today's `select_best` with its own `overlapping_criteria`. Output: the source lists concatenated in declaration order, each in `Matcher`'s order. With `best_match = False`: all groups, concatenated in source order, each in span-generation order.

**Cross-source resolution (optional, extractor setting `cross_source`, used only when `best_match = True`):** one global greedy pass over every group from every source. It **replaces** the within-source pass rather than running after it. Run after it, a group that lost to a group of its own source, which then lost to another source, would leave a gap where neither survives. The sort keys are below. In every case, the sort is stable over the input order (sources in declaration order, each in generation order), so the final tie-breaks are source order and then generation order:

| `cross_source` | Sort key (descending unless noted) |
|---|---|
| `None` (default) | within-source only, as above |
| `"score"` | top similarity, then character length |
| `"length"` | character length, then top similarity |
| `"source_order"` | source index (ascending), then that source's own `overlapping_criteria` key |

Within one source, groups are unique per span, so (source index, span) is a total order and P3 holds. `"source_order"` covers the common case where one vocabulary should take precedence over another (for example, prefer UMLS over GeoNames). **Recommendation:** with `"score"`, building the extractor fails unless every source uses the same measure (open question 3). Output in this mode is the kept groups in global priority order, matching `Matcher`'s ordering convention.

Example (Python, made-up IDs per D5):

```python
>>> [[(m.source, m.qualified_id, m.text, m.similarity) for m in g] for g in ex.match(text)]
[[("umls", "umls:C9000001", "spindle cell", 1.0), ("umls", "umls:C9000007", "spindle cell", 0.75)],
 [("geo", "geo:9000042", "Oakridge", 0.83)]]
```

## 5. Building and loading

The core distinguishes a **vocabulary** (what can be opened and queried) from a **source** (a vocabulary plus a name and options). Source types such as RRF, GeoNames and SKOS differ only in their loaders, and every loader ends in a `ConceptStoreBuilder` (R3.1). Mixing source types later therefore needs no change to the extractor.

```rust
/// Opened, immutable vocabulary: in memory now, file-backed after M4 (D4).
pub trait Vocabulary: Send + Sync {
    fn build_options(&self) -> &BuildOptions;
    fn suggested_name(&self) -> Option<&str> { None }   // from the M4 header
    fn retrieve(&self, query: &str, measure: Measure, threshold: f64) -> Vec<usize>; // D13 retriever inside
    fn term(&self, term_id: usize) -> Option<&str>;
    fn for_each_concept(&self, term_id: usize, f: &mut dyn FnMut(&str, bool, &[String]));
}
pub struct MemoryVocabulary { /* ConceptStore + InvertedIndex: what Matcher holds today */ }

let umls: Arc<dyn Vocabulary> = Arc::new(MemoryVocabulary::new(load_rrf_files(&conso, &sty, build)?));
let extractor = Extractor::builder()
    .span_rules(SpanRules { stopwords, ..Default::default() })  // extractor default
    .source("umls", umls.clone(), SourceOptions {
        threshold: 0.7,
        accepted_categories: Some(["T047".into()].into()),
        ..Default::default()
    })
    .source("geo", geo, SourceOptions { threshold: 0.9, window: 3, ..Default::default() })
    .cross_source(None)
    .build()?;                       // validates names, thresholds, case options; errors name the source
let groups: Vec<SourceGroup> = extractor.match_text(text, &CallOptions { best_match: true, ignore_syntax: false })?;
```

`SourceOptions` is `MatchOptions` without `best_match` and `ignore_syntax`, and with `span_rules` as an `Option` for the override. A trait object costs one virtual call per span per source, which is negligible next to retrieval. `Matcher` making the retriever generic (M8, D13) happens inside `MemoryVocabulary` and doesn't touch the extractor. Picking up a rebuilt index (R2.11) means opening the new vocabulary, building a new extractor and swapping it in. Old readers keep their `Arc` until they finish.

## 6. Python and CLI surface

**Recommendation:** `Matcher` stays unchanged, as the one-source API with options per call and the QuickUMLS migration path. A new `Extractor` handles several sources. Growing `Matcher` doesn't fit: its options are per call, while sources need per-source options.

```python
@final
class Vocabulary:
    """An immutable, loaded vocabulary that several extractors can share."""

    @staticmethod
    def from_rrf(
        mrconso: str | PathLike[str],
        mrsty: str | PathLike[str],
        *,
        language: str = "ENG",
        lowercase: bool = False,
        normalize_unicode: bool = False,
    ) -> Vocabulary: ...

    # after M4: @staticmethod def open(path: str | PathLike[str]) -> Vocabulary: ...


@final
class Source:
    """A named vocabulary with its own matching settings."""

    def __init__(
        self,
        name: str,
        vocabulary: Vocabulary,
        *,
        threshold: float = 0.7,
        similarity_name: Literal["jaccard", "dice", "cosine", "overlap"] = "jaccard",
        window: int = 5,
        min_match_length: int = 3,
        overlapping_criteria: Literal["score", "length"] = "score",
        accepted_categories: Iterable[str] | None = None,
        accepted_semtypes: Iterable[str] | None = None,
        keep_uppercase: bool = False,
        stopwords: Iterable[str] | None = None,
    ) -> None: ...  # None = extractor's stopwords
    @property
    def name(self) -> str: ...


@final
class Extractor:
    """Several sources over one tokenization. Immutable and safe to share across threads."""

    def __init__(
        self,
        sources: Sequence[Source],
        *,
        stopwords: Iterable[str] | None = None,
        cross_source: Literal["score", "length", "source_order"] | None = None,
    ) -> None: ...
    @property
    def source_names(self) -> tuple[str, ...]: ...
    def match(
        self, text: str, *, best_match: bool = True, ignore_syntax: bool = False
    ) -> list[list[ConceptMatch]]: ...


class ConceptMatch:  # existing class, two new read-only properties
    @property
    def source(self) -> str | None: ...  # None for Matcher results
    @property
    def qualified_id(self) -> str: ...  # "source:concept_id"; equals concept_id when source is None
```

`to_dict()` keeps exactly the QuickUMLS keys (open question 9). The GIL is released once per `match` call, for all sources.

**CLI.** Flags can't describe several sources with separate options, so use a small config file. The current flags stay as the one-source shorthand, and their output doesn't change.

```toml
# speed-metal-oxide match --config extractor.toml --input DIR [--output FILE]
stopwords = "stopwords.txt"
cross_source = "source_order"          # optional

[[source]]
name = "umls"
type = "rrf"                           # later: "index" (M4), "geonames" (M9), "skos"
mrconso = "MRCONSO.RRF"
mrsty = "MRSTY.RRF"
lowercase = true
threshold = 0.7
accepted_categories = ["T047", "T184"]

[[source]]
name = "geo"
type = "rrf"
mrconso = "geo_conso.RRF"
mrsty = "geo_sty.RRF"
threshold = 0.9
window = 3
```

Relative paths are resolved against the config file's directory. In config mode, each JSONL line gains `source` and `qualified_id` after `concept_id`, and `group` numbers groups across all sources within a file. TOML needs the `toml` crate (pure Rust). JSON would need no new dependency (open question 7).

## 7. spaCy (M6) implications

This isn't a design for M6. It lists what M6 inherits:

- **Tokens.** With spaCy, the tokens come from spaCy. One extractor component reads the `Doc` once and generates windows once for all sources. N separate components read the `Doc` N times, at a few ms each for a 500-token note (prediction P9). This is the clearest saving from D1.
- **Labels.** medspaCy labels a span with its CUI (reference §7). With several sources, a bare ID as label can collide across sources. M6 should choose between a label setting (`concept_id`, `qualified_id`, `source` or a category) and always using `qualified_id` when there's more than one source.
- **Attributes.** `span._.source` and `span._.qualified_id` are added next to `similarity`, `categories` / `semtypes` and `concept_id`.
- **Span groups.** In group mode, one span group per source, named after the source, keeps each vocabulary's matches apart and doesn't depend on overlap policy.
- **`doc.ents`.** medspaCy's ents mode skips any span that overlaps one already added, so the first span in output order wins. With the default concatenated output, the first source declared would silently win every conflict. M6 should either default to `cross_source="source_order"` in ents mode or say clearly that source order is the priority order.

## 8. Performance

**What the shared front end saves per extra source:** tokenizing, validating tokens, generating spans and building their text (joining around DET tokens), plus converting byte offsets to characters, one crossing into Python and one release of the GIL. With identical normalization settings, the normalized query is computed once too.

**How much that is.** M3.5 timed the Rust tokenizers at about 5,000–39,000 documents/s, or 25–200 µs per document. After M8a, matching MedMentions documents takes tens of ms each. So the shared front end is roughly 1% of the work or less. Under spaCy, the saving on the `Doc` handoff (P9) matters much more.

**What each source still costs:** computing query trigrams, retrieval (the dominant cost), rescoring, concept lookup and overlap resolution, all once per span the source accepts.

**What to measure** (M8 or a short M5 benchmark, synthetic vocabularies, R5.6 rules):
1. Time per document, split into tokenization, spans, normalization, trigram extraction, retrieval, rescoring and resolution, for 1, 2 and 4 sources.
2. One extractor with N sources against N `Matcher`s, in Rust, in Python and (in M6) as spaCy components. This is the practical gap between D1's option B and option A.
3. Computing query trigrams once for all sources that share normalization. This needs a retriever entry point that accepts precomputed grams.
4. **Merged index:** one index over the union of the vocabularies, with a source tag per term, against N indexes. Test the same measure and threshold first, then mixed thresholds (retrieve at the lowest and filter). Report time per span, memory and index size. Prediction: a modest gain for a few large sources, a larger gain for many small ones.
5. Matching sources in parallel within one call, against parallel documents. Document-level parallelism is the likely winner. No dependency is needed now.

## 9. Licensing and rebuilds

The design keeps each source independent:
- Each source is its own `Vocabulary`, its own file after M4. Nothing global is built across sources: no shared term-ID space, no cross-vocabulary statistics, no merged postings.
- Concept IDs get their prefix only in results, so renaming or rebuilding one source never touches another.
- Caches are kept per call and in memory only, and are never written to disk.

These would break it, and must never be the default:
- A **merged index** (§8, item 4) would mix licenses in one file and force rebuilds together. If the measurement justifies it, it must be an explicit opt-in that writes a separate file.
- **Statistics across sources.** If D3 later adds term weighting (for example IDF), it must be computed per source.
- **Cross-source resolution depending on another source's content.** It doesn't: it depends only on each source's results for the current text.

---

## Open questions for the maintainer

1. **ID fields:** should `concept_id` stay bare, with a new `qualified_id` (recommended), or should `concept_id` be the namespaced ID, with a new `local_id`?
2. **Span rules:** should stopwords and the other span rules be set on the extractor with an optional per-source override (recommended, follows D1), or on the extractor only?
3. **Cross-source modes:** are `score`, `length` and `source_order` the right set? And with `score`, should mixed measures be an error (recommended) or allowed?
4. **Output order:** should results be concatenated by source in declaration order (recommended; keeps P2 simple), or merged into text order?
5. **Python names:** are `Vocabulary`, `Source` and `Extractor` acceptable?
6. **`Matcher`:** keep it unchanged as the one-source API (recommended), or eventually deprecate it in favor of `Extractor`?
7. **CLI config format:** TOML (new `toml` dependency, pure Rust, allows comments), or JSON (no new dependency)?
8. **CLI output:** keep the current flags' JSONL output exactly as in M2, adding `source` and `qualified_id` only in config mode (recommended)?
9. **`to_dict()`:** keep exactly QuickUMLS's keys (recommended), or add `source`?
10. **Source names:** is the character set `a-z 0-9 _ - .` acceptable, or should uppercase be allowed?
11. **Timing:** start M5 now on in-memory vocabularies (recommended; the `Vocabulary` trait isolates D4), or wait for M4?

## What M5's task file should contain

- **Goal:** the extractor from this proposal, in the core, in Python and in the CLI, with P1–P3 proven by tests.
- **Decided items:** the answers to the open questions above.
- **Core steps:**
  1. Add `token_count` to `CandidateSpan`.
  2. Add the `Vocabulary` trait and `MemoryVocabulary`.
  3. Add `SourceOptions`, `CallOptions`, the `Extractor` builder and errors, with build-time validation and errors that name the source and never the text.
  4. Implement span profiles, the window and length filtering, the normalization cache, `SourceGroup`, and within-source and cross-source resolution.
  5. Reimplement `Matcher` as a one-source extractor.
- **Tests:**
  - P1: the existing M1–M3 tests unchanged, plus a seeded randomized comparison against a copy of today's `Matcher`, kept as a test oracle.
  - P2: randomized sets of two to four sources.
  - P3: the same input from several threads.
  - A test of the window and minimum-length rule itself.
  - Each cross-source mode's tie rules.
  - Duplicate and invalid source names.
  - Errors that contain no input text.
- **Python steps:** `Vocabulary`, `Source`, `Extractor`, the new `ConceptMatch` fields, stubs that pass stubtest, and pytest coverage of P1 and P2 through the bindings, character offsets and the GIL released across threads.
- **CLI steps:** `--config` and its format, path resolution, JSONL keys, and an error test for a bad config.
- **Out of scope:** the M4 file format and `Vocabulary.open`; the spaCy component (M6); GeoNames and SKOS loaders; merged indexes; parallelism within a call; any change to single-source matching behavior or to `Matcher`'s API; changes to CI, `pyproject.toml`, the workspace `Cargo.toml` or the documents listed in AGENTS.md.
- **Allowed dependencies:** `toml` in `crates/cli` only, if question 7 picks TOML. Nothing new in the core or Python.
- **Done when:** the nine commands in AGENTS.md pass, and the notes file `docs/notes/M5-several-sources.md` is written with Summary, Public API, Deviations, Dependencies, Questions and Suggested next steps.
