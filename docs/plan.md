# Plan

Work is split into milestones. Each milestone has a task file in [tasks/](tasks/) that says exactly what to build, what is out of scope, and how to know it's done. Agents work only on the milestone the maintainer assigns.

After each milestone:
1. The agent that did the work writes a short report in `docs/notes/` (the task file says which file).
2. Claude reviews the result against [requirements.md](requirements.md), [decisions.md](decisions.md) and the task file. This is an architecture and requirements review, not a line-by-line code review.
3. The maintainer reviews, commits and pushes.

| Milestone | What | Status |
|---|---|---|
| M0 | Repo scaffolding: Cargo workspace, Python package, CI, agent instructions, docs | Done |
| M1 | Core matcher in Rust, in memory, reproducing QuickUMLS behavior on synthetic data | Done: [tasks/M1-core-matcher.md](tasks/M1-core-matcher.md), notes in [notes/M1-core-matcher.md](notes/M1-core-matcher.md) |
| M2 | Python bindings and basic CLI over the M1 core | Done: [tasks/M2-bindings-and-cli.md](tasks/M2-bindings-and-cli.md), notes in [notes/M2-bindings-and-cli.md](notes/M2-bindings-and-cli.md) |
| M2.5 | Hardening after M2 review: CLI output simplification, stopword parsing, vocabulary-neutral core naming (D9); Step 1 moved to M2.6 | Done: [tasks/M2.5-hardening.md](tasks/M2.5-hardening.md), notes in [notes/M2.5-hardening.md](notes/M2.5-hardening.md) |
| M2.6 | Offset converter memory: O(matches) instead of O(text bytes) | Done: [tasks/M2.6-offset-memory.md](tasks/M2.6-offset-memory.md), notes in [notes/M2.6-offset-memory.md](notes/M2.6-offset-memory.md) |
| M3 | Comparison harness against real QuickUMLS on shared fixtures (R8.9) | Done: [tasks/M3-comparison-harness.md](tasks/M3-comparison-harness.md), notes in [notes/M3-comparison-harness.md](notes/M3-comparison-harness.md). Deviations decided in D12 |
| M3.5 | Evidence for D2: MedMentions fetch tool, tokenizer comparison against spaCy (no decision made by the agent) | Done: [tasks/M3.5-tokenizer-evidence.md](tasks/M3.5-tokenizer-evidence.md), notes in [notes/M3.5-tokenizer-evidence.md](notes/M3.5-tokenizer-evidence.md). D2 decided 2026-12-08: B |
| M4a | Evidence for D4: index format and crate benchmarks in an isolated tool crate | Done: [notes/M4a-index-format-evidence.md](notes/M4a-index-format-evidence.md). D4 decided 2026-12-08 |
| M8a | Exact CPMerge retrieval for the in-memory index, pulled forward from M8; same results as before | Done: [tasks/M8a-core-cpmerge.md](tasks/M8a-core-cpmerge.md), notes in [notes/M8a-core-cpmerge.md](notes/M8a-core-cpmerge.md) |
| M4 | Index file format, build, validate and info commands, reload (D4; R2.4, R2.6, R2.11) | Done: [tasks/M4-index-format.md](tasks/M4-index-format.md), notes in [notes/M4-index-format.md](notes/M4-index-format.md) |
| M5 | Several sources in one extractor (D1) | Done: [tasks/M5-several-sources.md](tasks/M5-several-sources.md), notes in [notes/M5-several-sources.md](notes/M5-several-sources.md). Design: [notes/M5-design-proposal.md](notes/M5-design-proposal.md) |
| M6 | spaCy/medspaCy component (R3.4) | Done: [tasks/M6-spacy-component.md](tasks/M6-spacy-component.md), notes in [notes/M6-spacy-component.md](notes/M6-spacy-component.md). Design and decisions (2026-12-09): [notes/M6-design-proposal.md](notes/M6-design-proposal.md); Q21 and Q22 decided during M6 (spaCy floor raised to 3.8.13) |
| M6.5 | Migration guide: upgrading a spaCy pipeline from medspaCy's QuickUMLS component to Speed Metal Oxide (R0.5). Three parts: settings and attributes that replace 1:1, breaking changes, and deviations and non-breaking changes to be aware of. spaCy pipelines only. Agent-drafted from M6's deviations list as built, D12 and reference §8; the maintainer reviews and edits. Code examples run in CI on synthetic data. Ships with M10 | Draft task file, not scheduled: [tasks/M6.5-migration-guide.md](tasks/M6.5-migration-guide.md). Four questions to settle before assigning |
| M7 | MedMentions benchmark: download step, CUI mapping, speed and accuracy in GitHub Actions (D6) | Not started |
| M8 | Performance: Faerie-style retriever against CPMerge, GIL release, long-running parallel tests (R5.2, R2.7, R7; D13) | Done: [tasks/M8-retrieval-and-performance.md](tasks/M8-retrieval-and-performance.md), notes in [notes/M8-retrieval-and-performance.md](notes/M8-retrieval-and-performance.md). D13 decided 2026-12-09: CPMerge only; Faerie benchmarked and removed. Measured on synthetic vocabularies only; real UMLS moved to M10 |
| M10a | Benchmarks on the current UMLS release (English), pulled forward from M10 ahead of M9 by the maintainer's priority: full-scale build and open (R7.2, R7.3), the matcher against QuickUMLS (R5.1), agreement with QuickUMLS (R8.9), spaCy pipelines P6, P7 and P9 on real text, and the `pipe()` batch cap. Measurement only; UMLS stays on the maintainer's machine and results are aggregate (D5, R12). Accuracy stays in M7 | Ready to assign: [tasks/M10a-umls-benchmarks.md](tasks/M10a-umls-benchmarks.md). Decisions 2026-12-09: UMLS 2026AB, every English row, lowercase indexes, MedMentions text |
| M9 | GeoNames loader and speed benchmark (D7), smallest version: main table only. Alternate names, flashgeotext comparison (R5.5) and CI benchmark (R5.6) are follow-ups. May be cut from the first release. | Ready to assign: [tasks/M9-geonames.md](tasks/M9-geonames.md). Design and decisions (2026-12-09): [notes/M9-design-proposal.md](notes/M9-design-proposal.md) |
| M10 | Release: wheels for all platforms, trusted publishing, attestations, docs (R1, D11). **Before release:** the benchmarks on the current UMLS release, deferred from M8, now in M10a | Not started. PyPI pending publisher and crates.io status: [notes/release-setup.md](notes/release-setup.md) |

Order may change as decisions are made. Milestones that depend on an open decision don't start until the maintainer decides it.
