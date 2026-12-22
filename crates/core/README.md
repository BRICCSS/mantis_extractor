# mantis-extractor

Fast concept extraction from text: find mentions of vocabulary terms, such as UMLS concepts, in unstructured text, including approximate matches. Inspired by [QuickUMLS](https://github.com/Georgetown-IR-Lab/QuickUMLS) and [SimString](https://github.com/chokkan/simstring), with prefix filtering from the research on similarity joins.

This crate holds all the matching logic. It is pure Rust, with no Python or spaCy dependencies. The same engine powers the `mantis-extractor` Python package and command-line tool, which live in the [GitHub repository](https://github.com/BRICCSS/mantis_extractor).

**Status: pre-alpha.** The API and the index file format can still change between 0.0.x releases.

## Example

```rust
use mantis_extractor::{BuildOptions, ConceptStoreBuilder, MatchOptions, Matcher};

fn main() -> Result<(), Box<dyn std::error::Error>> {
    // A tiny vocabulary: terms, the concept each one names, and each concept's categories.
    let mut builder = ConceptStoreBuilder::new(BuildOptions::default());
    builder.add_term("heart attack", "C9000001", true);
    builder.add_term("myocardial infarction", "C9000001", false);
    builder.add_category("C9000001", "T900");
    builder.add_term("aspirin", "C9000002", true);
    builder.add_category("C9000002", "T901");

    let matcher = Matcher::new(builder.build())?;
    let text = "History of myocardial infarctions, takes aspirin daily.";
    for group in matcher.match_text(text, &MatchOptions::default())? {
        let best = &group[0];
        println!("{:?} -> {} ({:.2})", best.span_text, best.concept_id, best.similarity);
    }
    Ok(())
}
```

```text
"aspirin" -> C9000002 (1.00)
"myocardial infarctions" -> C9000001 (0.95)
```

Each group is one span of the text with its candidate concepts, best first. Offsets are UTF-8 byte offsets into the input.

## Loading a vocabulary

- **UMLS or RxNorm RRF files:** `load_rrf_files` reads `MRCONSO.RRF` and `MRSTY.RRF`.
- **Any delimited table** (CSV, TSV, pipe-separated and others): describe its columns in a TOML mapping file, then call `load_mapping`.
- **From code:** add terms with `ConceptStoreBuilder`, as above.

## Index files

`build_index` writes a vocabulary to an index file once; `Matcher::open` opens it. Index files are memory-mapped, so any number of processes can share one index without each loading a private copy. A rebuild writes a new data file and swaps a small pointer file, and `Matcher::reload` picks it up. Never modify an index data file in place while a process has it open.

To match several vocabularies with one pass over the text, use an `Extractor`.

## Learn more

- [API documentation](https://docs.rs/mantis-extractor)
- [Architecture](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/architecture.md)
- [Choosing a threshold](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/guides/choosing-a-threshold.md)
- [Similarity measures](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/guides/similarity-measures.md)
- [Index lifecycle](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/guides/index-lifecycle.md)

## License

MIT. See [LICENSE](LICENSE).
