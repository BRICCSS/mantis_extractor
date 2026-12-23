# UMLS training sample

These files come from the small UMLS Metathesaurus sample that the US National Library of Medicine (NLM) publishes on its [Metathesaurus Data Files](https://www.nlm.nih.gov/research/umls/new_users/online_learning/Meta_006.html) training page. NLM distributes it publicly, without a UMLS license. It holds 5 concepts, all chemicals or enzymes: enough to see the software work, and no more.

| File | What it is |
|---|---|
| `MRCONSO.RRF` | The sample's 54 English rows, for concepts C0000005, C0000039, C0000052, C0000074 and C0000084. |
| `MRSTY.RRF` | The sample's 10 semantic type rows for those 5 concepts. |
| `umls_sample.mantis` | The index's pointer file: give this path to `Matcher.open` or a spaCy source. |
| `umls_sample.mantisdata` | The index's data file, built from the two RRF files: lowercased, default settings, source name `umls_sample`. |

`mantis_extractor.samples.umls_index()` and `umls_rrf()` return these paths.

## What was changed

NLM's two files were downloaded on 2026-12-22 from `https://www.nlm.nih.gov/research/umls/new_users/online_learning/data-files/` and cleaned with [`prepare_sample.py`](https://github.com/BRICCSS/mantis_extractor/blob/main/docs/examples/umls-sample/prepare_sample.py):

- the header line at the top of each file was removed;
- the 46 non-English rows of `MRCONSO.RRF` were removed, some of which aren't UTF-8;
- the `MRSTY.RRF` rows of the other 44 concepts were removed;
- CRLF line ends became LF.

The remaining rows are unchanged. The index is rebuilt from them by `tools/release/sample_index.py` when the index format changes.
