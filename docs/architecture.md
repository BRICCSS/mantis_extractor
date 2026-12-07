# Architecture

Speed Metal Oxide builds a matcher for one vocabulary in memory. The Rust CLI and Python package call the same Rust matcher. Solid arrows show the implemented paths. Dotted arrows show planned integrations.

```mermaid
flowchart TD
    subgraph sources["Vocabulary sources"]
        umls["UMLS RRF · MRCONSO and MRSTY"]
        geonames["GeoNames TSV · M9 target"]
        skos["SKOS / AGROVOC · later"]
    end

    subgraph clients["Entry points"]
        cli["Rust CLI · crates/cli"]
        api["Python API · python/speed_metal_oxide"]
        spacy["spaCy / medspaCy component · M6"]
        ext["PyO3 extension · crates/python"]
        api -->|"re-exports Matcher and ConceptMatch"| ext
        spacy -.->|"Doc tokens, offsets and annotations"| ext
    end

    subgraph core["Rust library · crates/core"]
        rrf["RRF loader"]
        builder["ConceptStoreBuilder"]
        store["ConceptStore"]
        index["InvertedIndex"]
        tokenizer["SimpleTokenizer"]
        matcher["Matcher · span generation, retrieval, rescoring and grouping"]
        rrf -->|"terms, IDs, preferred flags and categories"| builder
        builder --> store
        store -->|"normalized terms"| index
        store -->|"concepts and categories"| matcher
        index -->|"candidate term IDs"| matcher
        tokenizer -->|"tokens with UTF-8 byte offsets"| matcher
    end

    umls --> rrf
    geonames -.->|"planned loader"| builder
    skos -.->|"planned loader"| builder
    cli -->|"match_text"| tokenizer
    ext -->|"match_text"| tokenizer
    ext -.->|"match_tokens via planned binding"| matcher
    matcher -->|"match groups"| output["CLI JSONL or Python ConceptMatch groups · character offsets"]
```

`Matcher.from_rrf` and the CLI's `match` subcommand both call the Rust RRF loader. A Rust caller can also supply terms and categories to the builder directly. Each front end converts byte offsets to character offsets in the original document. The planned spaCy component will use the pipeline's token boundaries and return matched spans to the pipeline.

Index persistence is planned for M4. The index format (D4) and the design for using several sources together (D1, M5) remain open. See the [milestone plan](plan.md) and [design decisions](decisions.md).
