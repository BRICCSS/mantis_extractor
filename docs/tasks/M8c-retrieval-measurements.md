# M8c: Measure long-list probing and repeated queries after CPMerge tuning

**Status:** Proposed, unscheduled. M6.5 can proceed independently.

Before tuning, probing the longer posting lists accounted for about 33% of matching time at Jaccard 0.7. Within an abstract, 15% of spans repeated an earlier normalized query. The first figure predates the merge changes. The second counts calls and says little about their cost. This task measures both on the tuned matcher to decide whether either opportunity warrants one implementation experiment. [M8b profile](../notes/M8b-umls-profiling.md) · [Tuning results](../notes/cpmerge-retrieval-tuning.md)

## Workload

Use the release build of the file-backed matcher on the existing English UMLS 2026AB index. Start with Jaccard 0.7 on the same first 50 MedMentions abstracts, with the M8b options and stopwords. Warm up first, pin one thread to the same performance core, and repeat runs to record the variation in milliseconds per abstract. Keep an uninstrumented baseline and check that the measurement runs produce the same ordered match-group digest. [Benchmark commands](../../tools/retrieval-eval/README.md#profiling-on-real-umls-m8b)

## Measurements

1. **How much time goes into probing, and when are candidates dense?** Profile the longer-list loop in `retrieve_ids_with_buffers` and report its share of end-to-end matching time. In a separate counting run, record each list's length, the number of candidates entering it and the distance the cursor advances per probe, in posting entries. Report the distribution of cursor advances across probes, including zero-distance probes. Short advances suggest where a linear scan might pay off. Long gaps show where the current galloping search skips work.
2. **How much retrieval time goes to repeats?** Within each document, classify each normalized query as a first occurrence or a repeat. Reset that classification at each document boundary, including between benchmark passes. Time the retrieval call separately from classification, rescoring and result construction. Report repeat calls as a fraction of calls, their combined retrieval time per abstract, and their share of both retrieval and end-to-end matching time. This is the upper bound on time a per-document candidate cache could save before lookup and storage costs.

## Deliverable and scope

Write `docs/notes/M8c-retrieval-measurements.md` with the revision, reproduction commands, baseline variation, instrumentation overhead and aggregate findings. Temporary benchmark counters and timers may be used on the file-backed path. Keep raw profiles and query data local under `target/` and check publishable results with `tools/compare/check_no_umls.py`.

Recommend **at most one** subsequent experiment. The choices are linear scanning for dense probes and per-document caching of repeated retrievals. Explain the opportunity in milliseconds per abstract and identify the overhead that could erase the gain. Deferring both is a valid result. Implementing optimizations, changing the index format or public APIs, and investigating trigram representation or gram-lookup caching are outside this task.
