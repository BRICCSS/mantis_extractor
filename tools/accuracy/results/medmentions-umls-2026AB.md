# MedMentions against UMLS 2026AB: Mantis Extractor and QuickUMLS

Accuracy and speed of Mantis Extractor and QuickUMLS on MedMentions (M7, D6). Both engines used the same vocabulary, settings and spaCy tokens. [README.md](../README.md) explains how to reproduce every number. This file holds aggregate numbers only.

## Setup

- **UMLS release:** 2026AB, English rows (`LAT = ENG`).
- **Corpus:** MedMentions, 4,392 PubMed titles and abstracts. Each document is its title and abstract joined by one space. Scores are given for the official test split (879 documents) and for all documents.
- **Commit:** `84c2416`. The Mantis Extractor wheel and release CLI were built from it. Between `84c2416` and the `main` that M9's merge produced, no file changed under `crates/` or `python/`, and none of `Cargo.toml`, `Cargo.lock`, `pyproject.toml` or `uv.lock` changed.
- **Versions:** Python 3.11.9, spaCy 3.8.7 with `en_core_web_sm` 3.8.0, medspacy_quickumls 3.2 (QuickUMLS), pysimstring 1.3.0, mantis_extractor 0.0.1.
- **Machine:** Intel Core i9-12900K, 128 GB, Windows 11 Pro. Every timed run was one process with one thread, pinned to logical CPU 2 (a performance core). Runs went one at a time with nothing else heavy running.
- **Indexes:**
  - **all:** M10a's builds with every English source, reused as built (`target/m10a/`).
  - **sources:** new builds limited to the 18 source vocabularies the st21pv set was built from. 17 of them are in 2026AB; NDFRT is not. The filtered input has 6,502,311 rows and 2,479,124 concepts.

    | Build | Time | Peak memory | Size | Terms | Concepts |
    |---|---:|---:|---:|---:|---:|
    | Mantis Extractor | 56 s | 5.3 GiB private | 1.14 GB | 5,431,548 | 2,479,124 |
    | QuickUMLS install | 585 s | 10.5 GiB private | 2.8 GB | | |
- **Settings, both engines:** Jaccard at 0.7, 0.8, 0.9 and 1.0; window 5; minimum match length 3; best match on; overlap criterion `score`; QuickUMLS's stopwords (NLTK English plus QuickUMLS's domain stopwords); lowercase as built (on); `keep_uppercase` off. All other settings are QuickUMLS's defaults.
- **Semantic-type filter:** st21pv runs accept the 21 st21pv types and their descendants, 91 types in 2026AB, computed from MRSTY's tree numbers. Runs scored against the `full` set use no filter.
- **Engines:**
  - **QuickUMLS:** `QuickUMLS` on spaCy tokens as a spaCy component, with best match. The whole document is one sentence, as QuickUMLS's component does it.
  - **Mantis Extractor, same tokens:** Mantis Extractor over the same spaCy tokens, with QuickUMLS's stopwords and its own default for invalid middle tokens (D12 item 2).
  - **Mantis Extractor, same tokens, QuickUMLS middle tokens:** the same, with `stop_at_invalid_middle = false` as QuickUMLS does it. This run isolates D12 item 2.
  - **Mantis Extractor, own tokenizer:** `Matcher.match` on plain text with its built-in tokenizer and defaults. This is what a user gets out of the box. It ran on the all-source index only.
- **Tokens:** one spaCy parse of all documents was saved and reloaded for every spaCy-token run. All 32 such runs have the same token digest.
- **Prediction:** the top entry of each match group (its first entry; both engines sort by similarity plus the preferred flag, descending). "Tied groups" counts groups whose second entry ranks the same as the top one.
- **UMLS versions:** MedMentions was annotated against UMLS 2017AA. These scores use 2026AB, with the gold CUIs mapped forward (see CUI mapping). The vocabulary changed in between: terms were added and removed, concepts were merged, and preferred names changed. Both engines use the same 2026AB vocabulary and the same mapped gold, so the comparison between them is fair. The absolute scores, though, aren't directly comparable with results others have reported on 2017AA. Using a current release is deliberate: users will match against a current UMLS, so this benchmark measures that setting. This benchmark doesn't reproduce or compare with any published MedMentions result. [medmentions-published.md](medmentions-published.md) collects published results as context, with these caveats.
- **Gold:** CUIs mapped forward from 2017AA through MRCUI (D6). Gold mentions set aside by the mapping are removed. Predictions at exactly the span of a set-aside mention aren't counted ("Dropped").
- **Scores:** micro-averaged precision, recall and F1, in percent:
  - **exact:** same start, end and CUI;
  - **overlap:** spans overlap by at least one character and the CUI is the same. Each gold mention and each prediction is matched at most once, greedily by start and then by end;
  - **document:** the set of distinct CUIs in each document against the gold set.
- **Offsets:** both engines' offsets are Python string indices, like the gold.
  - Every spaCy-token run's spans fall on token boundaries.
  - In the own-tokenizer runs, every entry's text equals the text at its offsets, with one exception. In 11.3 million checks across the eight runs, one entry in one run (2,383,007 checked) failed. Its start is one character early: the span begins with U+200E (a directional formatting mark) after a space. The notes give a synthetic reproduction.

## CUI mapping

| | full: CUIs | full: mentions | st21pv: CUIs | st21pv: mentions |
|---|---:|---:|---:|---:|
| Unchanged | 33,983 | 349,290 | 24,836 | 199,831 |
| Merged (one current CUI through `SY` rows) | 377 | 2,023 | 257 | 1,260 |
| Set aside: deleted | 64 | 154 | 50 | 126 |
| Set aside: split | 0 | 0 | 0 | 0 |
| Set aside: only broader, narrower or other relations | 300 | 1,029 | 162 | 529 |
| Set aside: cycle | 0 | 0 | 0 | 0 |
| Set aside: not found | 0 | 0 | 0 | 0 |
| Set aside: types no longer among the 21 or their descendants | | | 114 | 1,536 |
| **Total** | 34,724 | 352,496 | 25,419 | 203,282 |
| **Share of mentions set aside** | | 0.34% | | 1.08% |

## Accuracy

### full gold, all index, test documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 18.8 | 26.6 | 22.0 | 21.3 | 30.3 | 25.0 | 21.7 | 37.5 | 27.5 | 99,620 | 100 |
| QuickUMLS | 0.8 | 23.3 | 31.4 | 26.7 | 26.0 | 35.1 | 29.9 | 26.1 | 42.7 | 32.4 | 94,725 | 98 |
| QuickUMLS | 0.9 | 27.4 | 34.8 | 30.7 | 30.3 | 38.4 | 33.9 | 29.6 | 45.7 | 35.9 | 89,030 | 86 |
| QuickUMLS | 1 | 27.8 | 35.1 | 31.0 | 30.6 | 38.7 | 34.2 | 29.9 | 46.0 | 36.2 | 88,720 | 86 |
| Mantis Extractor, same tokens | 0.7 | 18.7 | 26.5 | 21.9 | 21.3 | 30.2 | 25.0 | 21.7 | 37.5 | 27.5 | 99,576 | 100 |
| Mantis Extractor, same tokens | 0.8 | 23.2 | 31.3 | 26.7 | 25.9 | 35.0 | 29.8 | 26.1 | 42.7 | 32.4 | 94,677 | 98 |
| Mantis Extractor, same tokens | 0.9 | 27.4 | 34.9 | 30.7 | 30.3 | 38.5 | 33.9 | 29.5 | 45.8 | 35.9 | 89,239 | 87 |
| Mantis Extractor, same tokens | 1 | 27.8 | 35.1 | 31.0 | 30.6 | 38.7 | 34.2 | 29.9 | 46.0 | 36.2 | 88,669 | 86 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.7 | 18.7 | 26.5 | 21.9 | 21.3 | 30.2 | 25.0 | 21.7 | 37.5 | 27.5 | 99,626 | 100 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.8 | 23.2 | 31.3 | 26.7 | 25.9 | 35.0 | 29.8 | 26.1 | 42.7 | 32.4 | 94,728 | 98 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.9 | 27.4 | 34.9 | 30.7 | 30.2 | 38.5 | 33.9 | 29.5 | 45.8 | 35.9 | 89,291 | 87 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 1 | 27.8 | 35.1 | 31.0 | 30.6 | 38.7 | 34.2 | 29.9 | 46.0 | 36.2 | 88,720 | 86 |
| Mantis Extractor, own tokenizer | 0.7 | 15.2 | 27.1 | 19.5 | 17.3 | 30.8 | 22.2 | 18.8 | 38.3 | 25.2 | 124,702 | 98 |
| Mantis Extractor, own tokenizer | 0.8 | 18.7 | 31.9 | 23.6 | 20.7 | 35.3 | 26.1 | 22.2 | 43.1 | 29.4 | 119,619 | 97 |
| Mantis Extractor, own tokenizer | 0.9 | 21.7 | 35.4 | 26.9 | 23.8 | 38.7 | 29.5 | 24.9 | 46.2 | 32.4 | 114,377 | 86 |
| Mantis Extractor, own tokenizer | 1 | 22.0 | 35.6 | 27.2 | 24.0 | 38.9 | 29.7 | 25.2 | 46.4 | 32.6 | 113,816 | 85 |

879 documents; 70,191 gold mentions after setting aside unmapped ones; 37,219 document-concept pairs.

### full gold, all index, all documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped | Tied groups |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 18.7 | 26.5 | 21.9 | 21.3 | 30.1 | 24.9 | 21.6 | 37.2 | 27.3 | 497,294 | 479 | 181,487 |
| QuickUMLS | 0.8 | 23.3 | 31.4 | 26.7 | 26.0 | 35.0 | 29.8 | 26.1 | 42.6 | 32.3 | 473,236 | 482 | 165,383 |
| QuickUMLS | 0.9 | 27.4 | 34.8 | 30.7 | 30.3 | 38.4 | 33.9 | 29.6 | 45.7 | 35.9 | 445,143 | 408 | 146,045 |
| QuickUMLS | 1 | 27.7 | 35.0 | 30.9 | 30.6 | 38.6 | 34.1 | 29.8 | 45.9 | 36.2 | 443,620 | 408 | 145,232 |
| Mantis Extractor, same tokens | 0.7 | 18.7 | 26.4 | 21.9 | 21.2 | 30.0 | 24.9 | 21.6 | 37.1 | 27.3 | 497,028 | 479 | 182,160 |
| Mantis Extractor, same tokens | 0.8 | 23.2 | 31.3 | 26.7 | 25.9 | 34.9 | 29.7 | 26.0 | 42.5 | 32.3 | 472,991 | 482 | 166,161 |
| Mantis Extractor, same tokens | 0.9 | 27.4 | 34.8 | 30.7 | 30.3 | 38.4 | 33.9 | 29.5 | 45.7 | 35.9 | 445,970 | 411 | 146,635 |
| Mantis Extractor, same tokens | 1 | 27.7 | 35.0 | 30.9 | 30.6 | 38.6 | 34.1 | 29.8 | 45.9 | 36.2 | 443,348 | 408 | 145,385 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.7 | 18.7 | 26.4 | 21.9 | 21.2 | 30.0 | 24.9 | 21.6 | 37.2 | 27.3 | 497,297 | 479 | 181,968 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.8 | 23.2 | 31.3 | 26.7 | 25.9 | 34.9 | 29.7 | 26.0 | 42.6 | 32.3 | 473,252 | 482 | 165,995 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.9 | 27.4 | 34.8 | 30.7 | 30.3 | 38.4 | 33.9 | 29.5 | 45.7 | 35.9 | 446,241 | 411 | 146,483 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 1 | 27.7 | 35.0 | 30.9 | 30.6 | 38.6 | 34.1 | 29.8 | 45.9 | 36.2 | 443,622 | 408 | 145,236 |
| Mantis Extractor, own tokenizer | 0.7 | 15.2 | 26.9 | 19.4 | 17.2 | 30.6 | 22.1 | 18.7 | 38.0 | 25.1 | 623,354 | 466 | 243,279 |
| Mantis Extractor, own tokenizer | 0.8 | 18.7 | 31.8 | 23.5 | 20.6 | 35.1 | 26.0 | 22.2 | 43.0 | 29.3 | 598,402 | 473 | 227,671 |
| Mantis Extractor, own tokenizer | 0.9 | 21.7 | 35.4 | 26.9 | 23.7 | 38.7 | 29.4 | 24.9 | 46.1 | 32.4 | 572,455 | 411 | 208,511 |
| Mantis Extractor, own tokenizer | 1 | 21.9 | 35.5 | 27.1 | 23.9 | 38.8 | 29.6 | 25.2 | 46.3 | 32.6 | 569,885 | 408 | 207,272 |

4,392 documents; 351,313 gold mentions after setting aside unmapped ones; 186,559 document-concept pairs.

### st21pv gold, all index, test documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 13.4 | 27.0 | 17.9 | 15.5 | 31.2 | 20.7 | 15.5 | 40.0 | 22.3 | 79,962 | 286 |
| QuickUMLS | 0.8 | 18.3 | 32.6 | 23.4 | 20.6 | 36.7 | 26.4 | 20.5 | 46.1 | 28.4 | 70,864 | 275 |
| QuickUMLS | 0.9 | 22.4 | 35.3 | 27.4 | 24.9 | 39.3 | 30.5 | 24.4 | 49.0 | 32.5 | 62,561 | 164 |
| QuickUMLS | 1 | 22.8 | 35.7 | 27.8 | 25.3 | 39.6 | 30.9 | 24.7 | 49.4 | 32.9 | 62,253 | 164 |
| Mantis Extractor, same tokens | 0.7 | 13.4 | 26.9 | 17.9 | 15.4 | 31.1 | 20.6 | 15.4 | 39.9 | 22.3 | 79,983 | 286 |
| Mantis Extractor, same tokens | 0.8 | 18.2 | 32.6 | 23.4 | 20.6 | 36.7 | 26.4 | 20.5 | 46.0 | 28.3 | 70,879 | 275 |
| Mantis Extractor, same tokens | 0.9 | 22.3 | 35.2 | 27.3 | 24.8 | 39.2 | 30.4 | 24.2 | 48.8 | 32.4 | 62,727 | 164 |
| Mantis Extractor, same tokens | 1 | 22.7 | 35.7 | 27.8 | 25.3 | 39.6 | 30.9 | 24.7 | 49.4 | 32.9 | 62,262 | 164 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.7 | 13.4 | 26.9 | 17.9 | 15.5 | 31.2 | 20.7 | 15.5 | 39.9 | 22.3 | 79,970 | 286 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.8 | 18.3 | 32.6 | 23.4 | 20.6 | 36.7 | 26.4 | 20.5 | 46.0 | 28.4 | 70,868 | 275 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.9 | 22.3 | 35.2 | 27.3 | 24.8 | 39.2 | 30.4 | 24.2 | 48.8 | 32.4 | 62,719 | 164 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 1 | 22.8 | 35.7 | 27.8 | 25.3 | 39.6 | 30.9 | 24.7 | 49.4 | 32.9 | 62,253 | 164 |
| Mantis Extractor, own tokenizer | 0.7 | 10.5 | 27.1 | 15.1 | 12.3 | 31.8 | 17.7 | 13.3 | 40.7 | 20.0 | 102,633 | 276 |
| Mantis Extractor, own tokenizer | 0.8 | 14.0 | 32.7 | 19.6 | 15.8 | 37.0 | 22.2 | 17.2 | 46.4 | 25.1 | 92,641 | 275 |
| Mantis Extractor, own tokenizer | 0.9 | 16.6 | 35.3 | 22.6 | 18.5 | 39.4 | 25.2 | 20.0 | 49.1 | 28.4 | 84,517 | 164 |
| Mantis Extractor, own tokenizer | 1 | 16.9 | 35.8 | 23.0 | 18.8 | 39.8 | 25.6 | 20.3 | 49.7 | 28.8 | 84,061 | 164 |

879 documents; 39,692 gold mentions after setting aside unmapped ones; 19,255 document-concept pairs.

### st21pv gold, all index, all documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped | Tied groups |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 13.4 | 26.6 | 17.8 | 15.5 | 30.8 | 20.6 | 15.3 | 39.1 | 22.0 | 400,236 | 1,203 | 117,564 |
| QuickUMLS | 0.8 | 18.2 | 32.2 | 23.3 | 20.6 | 36.3 | 26.3 | 20.3 | 45.2 | 28.0 | 354,816 | 1,131 | 100,317 |
| QuickUMLS | 0.9 | 22.3 | 34.8 | 27.2 | 24.9 | 38.8 | 30.3 | 24.2 | 48.2 | 32.2 | 313,341 | 778 | 86,847 |
| QuickUMLS | 1 | 22.6 | 35.1 | 27.5 | 25.2 | 39.0 | 30.6 | 24.5 | 48.5 | 32.6 | 311,869 | 775 | 86,598 |
| Mantis Extractor, same tokens | 0.7 | 13.3 | 26.6 | 17.8 | 15.4 | 30.7 | 20.5 | 15.2 | 38.9 | 21.9 | 400,326 | 1,204 | 118,008 |
| Mantis Extractor, same tokens | 0.8 | 18.2 | 32.2 | 23.3 | 20.6 | 36.3 | 26.3 | 20.3 | 45.2 | 28.0 | 354,910 | 1,131 | 100,585 |
| Mantis Extractor, same tokens | 0.9 | 22.2 | 34.7 | 27.1 | 24.8 | 38.7 | 30.2 | 24.1 | 48.0 | 32.1 | 314,206 | 779 | 86,965 |
| Mantis Extractor, same tokens | 1 | 22.6 | 35.1 | 27.5 | 25.2 | 39.0 | 30.6 | 24.5 | 48.5 | 32.5 | 311,927 | 775 | 86,649 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.7 | 13.4 | 26.6 | 17.8 | 15.4 | 30.7 | 20.6 | 15.3 | 39.0 | 21.9 | 400,230 | 1,203 | 117,915 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.8 | 18.3 | 32.2 | 23.3 | 20.6 | 36.3 | 26.3 | 20.3 | 45.2 | 28.0 | 354,830 | 1,131 | 100,523 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 0.9 | 22.2 | 34.7 | 27.1 | 24.8 | 38.7 | 30.2 | 24.1 | 48.1 | 32.1 | 314,147 | 779 | 86,915 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | 1 | 22.6 | 35.1 | 27.5 | 25.2 | 39.1 | 30.6 | 24.5 | 48.5 | 32.6 | 311,871 | 775 | 86,602 |
| Mantis Extractor, own tokenizer | 0.7 | 10.5 | 26.8 | 15.0 | 12.3 | 31.4 | 17.6 | 13.1 | 39.9 | 19.8 | 514,277 | 1,149 | 182,024 |
| Mantis Extractor, own tokenizer | 0.8 | 14.0 | 32.4 | 19.6 | 15.8 | 36.6 | 22.1 | 17.1 | 45.6 | 24.8 | 464,573 | 1,126 | 164,593 |
| Mantis Extractor, own tokenizer | 0.9 | 16.6 | 34.9 | 22.5 | 18.5 | 38.9 | 25.1 | 19.9 | 48.5 | 28.2 | 424,013 | 782 | 150,891 |
| Mantis Extractor, own tokenizer | 1 | 16.8 | 35.3 | 22.8 | 18.7 | 39.3 | 25.4 | 20.2 | 49.0 | 28.6 | 421,775 | 778 | 150,579 |

4,392 documents; 201,091 gold mentions after setting aside unmapped ones; 97,389 document-concept pairs.

### st21pv gold, sources index, test documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 17.5 | 31.0 | 22.4 | 19.9 | 35.2 | 25.4 | 19.7 | 43.8 | 27.2 | 70,333 | 199 |
| QuickUMLS | 0.8 | 24.0 | 37.1 | 29.1 | 26.6 | 41.3 | 32.4 | 26.3 | 50.3 | 34.5 | 61,491 | 192 |
| QuickUMLS | 0.9 | 28.7 | 38.5 | 32.9 | 31.7 | 42.5 | 36.3 | 31.2 | 51.6 | 38.9 | 53,230 | 141 |
| QuickUMLS | 1 | 29.0 | 38.5 | 33.1 | 32.0 | 42.5 | 36.5 | 31.5 | 51.6 | 39.1 | 52,670 | 141 |
| Mantis Extractor, same tokens | 0.7 | 17.5 | 31.0 | 22.4 | 19.8 | 35.2 | 25.4 | 19.7 | 43.8 | 27.2 | 70,345 | 199 |
| Mantis Extractor, same tokens | 0.8 | 23.9 | 37.1 | 29.1 | 26.6 | 41.2 | 32.3 | 26.2 | 50.2 | 34.5 | 61,521 | 192 |
| Mantis Extractor, same tokens | 0.9 | 28.8 | 38.8 | 33.0 | 31.8 | 42.8 | 36.5 | 31.2 | 51.9 | 39.0 | 53,530 | 141 |
| Mantis Extractor, same tokens | 1 | 29.0 | 38.5 | 33.1 | 32.0 | 42.5 | 36.5 | 31.5 | 51.6 | 39.1 | 52,678 | 141 |

879 documents; 39,692 gold mentions after setting aside unmapped ones; 19,255 document-concept pairs.

### st21pv gold, sources index, all documents

| Engine | Jaccard | Exact P | R | F1 | Overlap P | R | F1 | Document P | R | F1 | Predictions | Dropped | Tied groups |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | 0.7 | 17.4 | 30.5 | 22.1 | 19.7 | 34.6 | 25.1 | 19.5 | 43.0 | 26.8 | 353,033 | 964 | 80,887 |
| QuickUMLS | 0.8 | 23.6 | 36.2 | 28.5 | 26.3 | 40.3 | 31.8 | 25.9 | 49.2 | 33.9 | 308,704 | 883 | 66,413 |
| QuickUMLS | 0.9 | 28.2 | 37.6 | 32.2 | 31.3 | 41.6 | 35.7 | 30.9 | 50.7 | 38.4 | 267,605 | 659 | 58,356 |
| QuickUMLS | 1 | 28.5 | 37.5 | 32.4 | 31.5 | 41.5 | 35.8 | 31.1 | 50.7 | 38.6 | 264,970 | 658 | 58,160 |
| Mantis Extractor, same tokens | 0.7 | 17.4 | 30.5 | 22.1 | 19.7 | 34.6 | 25.1 | 19.5 | 43.0 | 26.8 | 353,080 | 964 | 80,998 |
| Mantis Extractor, same tokens | 0.8 | 23.5 | 36.2 | 28.5 | 26.2 | 40.3 | 31.8 | 25.8 | 49.2 | 33.9 | 308,825 | 883 | 66,487 |
| Mantis Extractor, same tokens | 0.9 | 28.3 | 37.8 | 32.3 | 31.3 | 41.8 | 35.8 | 30.9 | 51.0 | 38.4 | 268,959 | 660 | 58,644 |
| Mantis Extractor, same tokens | 1 | 28.5 | 37.6 | 32.4 | 31.5 | 41.5 | 35.8 | 31.1 | 50.7 | 38.6 | 265,001 | 658 | 58,203 |

4,392 documents; 201,091 gold mentions after setting aside unmapped ones; 97,389 document-concept pairs.

## Speed

Match time sums the timed match calls; documents per second uses it. Wall time also covers this script's own work between calls (converting groups, checking offsets).

| Engine | Index | Filter | Jaccard | Documents | Match time (s) | Wall time (s) | Documents/s | Median (ms) | p99 (ms) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| QuickUMLS | all | none | 0.7 | 4,392 | 1361.7 | 1393.7 | 3.23 | 296.6 | 678.5 |
| QuickUMLS | all | none | 0.8 | 4,392 | 534.0 | 564.1 | 8.22 | 116.8 | 261.8 |
| QuickUMLS | all | none | 0.9 | 4,392 | 183.3 | 211.0 | 23.96 | 40.4 | 90.3 |
| QuickUMLS | all | none | 1 | 4,392 | 98.9 | 126.4 | 44.39 | 22.1 | 46.9 |
| Mantis Extractor, same tokens | all | none | 0.7 | 4,392 | 421.5 | 452.1 | 10.42 | 91.9 | 211.4 |
| Mantis Extractor, same tokens | all | none | 0.8 | 4,392 | 151.3 | 180.6 | 29.02 | 32.8 | 75.8 |
| Mantis Extractor, same tokens | all | none | 0.9 | 4,392 | 43.9 | 71.6 | 100.15 | 9.5 | 22.1 |
| Mantis Extractor, same tokens | all | none | 1 | 4,392 | 19.4 | 46.8 | 226.03 | 4.2 | 9.4 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | none | 0.7 | 4,392 | 462.1 | 493.1 | 9.51 | 100.7 | 226.2 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | none | 0.8 | 4,392 | 164.5 | 194.0 | 26.69 | 35.8 | 81.6 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | none | 0.9 | 4,392 | 47.1 | 74.3 | 93.34 | 10.4 | 21.8 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | none | 1 | 4,392 | 21.2 | 48.0 | 207.42 | 4.6 | 10.3 |
| Mantis Extractor, own tokenizer | all | none | 0.7 | 4,392 | 744.9 | 748.1 | 5.90 | 162.9 | 357.9 |
| Mantis Extractor, own tokenizer | all | none | 0.8 | 4,392 | 264.6 | 267.2 | 16.60 | 58.1 | 124.4 |
| Mantis Extractor, own tokenizer | all | none | 0.9 | 4,392 | 74.2 | 75.7 | 59.22 | 16.1 | 36.8 |
| Mantis Extractor, own tokenizer | all | none | 1 | 4,392 | 30.8 | 32.3 | 142.43 | 6.5 | 16.7 |
| QuickUMLS | all | st21pv | 0.7 | 4,392 | 1462.9 | 1487.1 | 3.00 | 318.8 | 708.0 |
| QuickUMLS | all | st21pv | 0.8 | 4,392 | 524.0 | 545.6 | 8.38 | 114.7 | 249.5 |
| QuickUMLS | all | st21pv | 0.9 | 4,392 | 179.1 | 198.8 | 24.52 | 39.6 | 88.5 |
| QuickUMLS | all | st21pv | 1 | 4,392 | 96.3 | 115.8 | 45.61 | 21.5 | 48.4 |
| Mantis Extractor, same tokens | all | st21pv | 0.7 | 4,392 | 433.9 | 459.2 | 10.12 | 94.1 | 215.2 |
| Mantis Extractor, same tokens | all | st21pv | 0.8 | 4,392 | 149.2 | 171.2 | 29.44 | 32.5 | 74.0 |
| Mantis Extractor, same tokens | all | st21pv | 0.9 | 4,392 | 45.0 | 65.2 | 97.59 | 9.7 | 24.1 |
| Mantis Extractor, same tokens | all | st21pv | 1 | 4,392 | 18.3 | 37.4 | 239.85 | 4.1 | 7.8 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | st21pv | 0.7 | 4,392 | 462.7 | 487.8 | 9.49 | 100.6 | 227.5 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | st21pv | 0.8 | 4,392 | 162.4 | 184.4 | 27.04 | 35.4 | 79.2 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | st21pv | 0.9 | 4,392 | 47.5 | 67.1 | 92.42 | 10.3 | 23.8 |
| Mantis Extractor, same tokens, QuickUMLS middle tokens | all | st21pv | 1 | 4,392 | 21.0 | 40.4 | 208.95 | 4.6 | 10.3 |
| Mantis Extractor, own tokenizer | all | st21pv | 0.7 | 4,392 | 746.9 | 748.8 | 5.88 | 164.0 | 363.3 |
| Mantis Extractor, own tokenizer | all | st21pv | 0.8 | 4,392 | 266.3 | 267.7 | 16.49 | 58.4 | 129.6 |
| Mantis Extractor, own tokenizer | all | st21pv | 0.9 | 4,392 | 72.3 | 73.5 | 60.72 | 16.0 | 33.2 |
| Mantis Extractor, own tokenizer | all | st21pv | 1 | 4,392 | 29.2 | 30.3 | 150.41 | 6.4 | 14.7 |
| QuickUMLS | sources | st21pv | 0.7 | 4,392 | 945.2 | 967.3 | 4.65 | 205.9 | 469.6 |
| QuickUMLS | sources | st21pv | 0.8 | 4,392 | 382.3 | 400.9 | 11.49 | 83.7 | 188.0 |
| QuickUMLS | sources | st21pv | 0.9 | 4,392 | 148.9 | 165.0 | 29.49 | 33.0 | 72.3 |
| QuickUMLS | sources | st21pv | 1 | 4,392 | 88.9 | 104.6 | 49.43 | 19.9 | 42.3 |
| Mantis Extractor, same tokens | sources | st21pv | 0.7 | 4,392 | 289.0 | 311.3 | 15.20 | 63.0 | 143.2 |
| Mantis Extractor, same tokens | sources | st21pv | 0.8 | 4,392 | 106.3 | 126.1 | 41.30 | 23.2 | 52.9 |
| Mantis Extractor, same tokens | sources | st21pv | 0.9 | 4,392 | 34.5 | 51.4 | 127.40 | 7.5 | 17.0 |
| Mantis Extractor, same tokens | sources | st21pv | 1 | 4,392 | 16.6 | 33.0 | 263.82 | 3.7 | 7.4 |

### Speedup

QuickUMLS's match time divided by Mantis Extractor's: total match time over all 4,392 documents, and the median per document.

- QuickUMLS's time doesn't include its spaCy parse. That parse took 66 s for all documents, about 15 ms each, with the full `en_core_web_sm` pipeline.
- The own-tokenizer runs include Mantis Extractor's tokenizer.

| Index | Filter | Jaccard | Same tokens: total | Same tokens: median | Own tokenizer: total | Own tokenizer: median |
|---|---|---:|---:|---:|---:|---:|
| all | none | 0.7 | 3.23× | 3.23× | 1.83× | 1.82× |
| all | none | 0.8 | 3.53× | 3.56× | 2.02× | 2.01× |
| all | none | 0.9 | 4.18× | 4.24× | 2.47× | 2.50× |
| all | none | 1 | 5.09× | 5.21× | 3.21× | 3.39× |
| all | st21pv | 0.7 | 3.37× | 3.39× | 1.96× | 1.94× |
| all | st21pv | 0.8 | 3.51× | 3.52× | 1.97× | 1.96× |
| all | st21pv | 0.9 | 3.98× | 4.10× | 2.48× | 2.47× |
| all | st21pv | 1 | 5.26× | 5.28× | 3.30× | 3.35× |
| sources | st21pv | 0.7 | 3.27× | 3.27× | | |
| sources | st21pv | 0.8 | 3.60× | 3.62× | | |
| sources | st21pv | 0.9 | 4.32× | 4.40× | | |
| sources | st21pv | 1 | 5.34× | 5.35× | | |

## Similarity-first entry order (M7a)

M7a Part B added `rank_by_similarity`, on by default (D12 item 5). A group's entries now sort by similarity first, and the preferred flag only breaks ties. With the option off they sort by similarity plus the preferred flag, as in QuickUMLS and every run above. Best match ranks overlapping groups by their first entry's similarity, so the new order changes which spans survive as well as which concept is predicted.

**What was rerun.** The "Mantis Extractor, same tokens" runs on the all index (st21pv filter and none) and on the sources index (st21pv), and the "Mantis Extractor, own tokenizer" runs on the all index (both filters), at every threshold. Everything else was as above: the same saved spaCy parse (same token digest), indexes, settings, environment and pinned CPU. The wheel was built from `ee60e08` plus the Part B change, which also includes M7a Parts A and C. Every span fell on token boundaries.

**Option off reproduces M7.** One `--compat` run (all index, st21pv, 0.7) gave groups identical to M7's in all 4,392 documents.

**Exact, overlap and document F1, all documents** (QuickUMLS and "M7" are the runs above; predictions are counted as in the tables above):

| Index, filter | Jaccard | QuickUMLS exact | M7 Mantis Extractor exact | New Mantis Extractor exact | M7 overlap | New overlap | M7 document | New document | M7 predictions | New predictions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| all, none | 0.7 | 21.9 | 21.9 | 30.4 | 24.9 | 33.5 | 27.3 | 35.2 | 497,028 | 486,582 |
| all, none | 0.8 | 26.7 | 26.7 | 30.8 | 29.7 | 34.0 | 32.3 | 35.8 | 472,991 | 468,362 |
| all, none | 0.9 | 30.7 | 30.7 | 31.0 | 33.9 | 34.2 | 35.9 | 36.2 | 445,970 | 444,955 |
| all, none | 1 | 30.9 | 30.9 | 30.9 | 34.1 | 34.1 | 36.2 | 36.2 | 443,348 | 443,348 |
| all, st21pv | 0.7 | 17.8 | 17.8 | 24.5 | 20.5 | 27.3 | 21.9 | 28.5 | 400,326 | 391,875 |
| all, st21pv | 0.8 | 23.3 | 23.3 | 26.1 | 26.3 | 29.0 | 28.0 | 30.8 | 354,910 | 351,224 |
| all, st21pv | 0.9 | 27.2 | 27.1 | 27.5 | 30.2 | 30.6 | 32.1 | 32.5 | 314,206 | 313,506 |
| all, st21pv | 1 | 27.5 | 27.5 | 27.5 | 30.6 | 30.6 | 32.5 | 32.5 | 311,927 | 311,927 |
| sources, st21pv | 0.7 | 22.1 | 22.1 | 29.3 | 25.1 | 32.5 | 26.8 | 33.9 | 353,080 | 346,376 |
| sources, st21pv | 0.8 | 28.5 | 28.5 | 31.3 | 31.8 | 34.7 | 33.9 | 36.8 | 308,825 | 306,149 |
| sources, st21pv | 0.9 | 32.2 | 32.3 | 32.7 | 35.8 | 36.2 | 38.4 | 38.9 | 268,959 | 268,409 |
| sources, st21pv | 1 | 32.4 | 32.4 | 32.4 | 35.8 | 35.8 | 38.6 | 38.6 | 265,001 | 265,001 |

**Test documents, exact F1:**

| Index, filter | Jaccard | M7 Mantis Extractor | New Mantis Extractor |
|---|---:|---:|---:|
| all, none | 0.7 | 21.9 | 30.5 |
| all, none | 0.8 | 26.7 | 30.9 |
| all, none | 0.9 | 30.7 | 31.1 |
| all, none | 1 | 31.0 | 31.0 |
| all, st21pv | 0.7 | 17.9 | 24.7 |
| all, st21pv | 0.8 | 23.4 | 26.3 |
| all, st21pv | 0.9 | 27.3 | 27.8 |
| all, st21pv | 1 | 27.8 | 27.8 |
| sources, st21pv | 0.7 | 22.4 | 29.9 |
| sources, st21pv | 0.8 | 29.1 | 32.0 |
| sources, st21pv | 0.9 | 33.0 | 33.5 |
| sources, st21pv | 1 | 33.1 | 33.1 |

**Notes:**
- **More than the offline estimate.** M7 estimated exact F1 at 0.7 by re-ranking saved groups without rerunning best match: 17.8 → 21.6, 21.9 → 28.0 and 22.1 → 26.5. Measured with best match, it is 24.5, 30.4 and 29.3. Under QuickUMLS's order, a long span whose first entry is a weaker preferred term loses to a shorter overlapping span. Under the new order its key is its best similarity, so it more often survives, and the run makes fewer, longer predictions.
- **No change at 1.0.** Every entry then has similarity 1, so both orders agree.
- **Speed is unchanged.** Match time is within 5% of M7's in every run (for example 422 s → 419 s and 434 s → 418 s at 0.7 on the all index); sorting is a negligible part of the work.

**Mantis Extractor, own tokenizer** (`Matcher.match` with its defaults, all index; exact, overlap and document F1 over all documents, and predictions):

| Filter | Jaccard | M7 exact | New exact | M7 overlap | New overlap | M7 document | New document | M7 predictions | New predictions |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| none | 0.7 | 19.4 | 26.8 | 22.1 | 29.3 | 25.1 | 31.9 | 623,354 | 612,744 |
| none | 0.8 | 23.5 | 27.1 | 26.0 | 29.7 | 29.3 | 32.4 | 598,402 | 593,801 |
| none | 0.9 | 26.9 | 27.2 | 29.4 | 29.7 | 32.4 | 32.7 | 572,455 | 571,446 |
| none | 1 | 27.1 | 27.1 | 29.6 | 29.6 | 32.6 | 32.6 | 569,885 | 569,885 |
| st21pv | 0.7 | 15.0 | 20.6 | 17.6 | 23.0 | 19.8 | 25.3 | 514,277 | 505,819 |
| st21pv | 0.8 | 19.6 | 21.9 | 22.1 | 24.4 | 24.8 | 27.3 | 464,573 | 460,935 |
| st21pv | 0.9 | 22.5 | 22.8 | 25.1 | 25.4 | 28.2 | 28.6 | 424,013 | 423,308 |
| st21pv | 1 | 22.8 | 22.8 | 25.4 | 25.4 | 28.6 | 28.6 | 421,775 | 421,775 |

- The gain at 0.7 is 5.6–7.4 exact F1 points, like the same-token runs. Match time is within 9% of M7's (the largest gap is at 0.9, 72 s against 78 s, where noise is a larger share), and every entry's text matched its offsets in all eight runs.
- The own-tokenizer runs above this section (Setup, Accuracy, Speed) are M7's, with QuickUMLS's entry order.

## Speed with the prefix filter (M11)

All ten configurations, rerun on 2026-12-19 and 2026-12-20 with the filter in the library, both engines on the same night. Corpus, parse, indexes' contents, settings, environment and pinned CPU as above. Task: [M11](../../../docs/tasks/M11-prefix-filter.md).

Mantis Extractor 0.0.3: commit `dcd29df` plus M11 Part C's changes, which were not committed yet (SHA-256 of their diff: `4fcb56ebbf2e285e…`; they add the build option and don't touch matching). Release wheel, index built with the default settings, so with the prefix filter. QuickUMLS: medspacy_quickumls 3.2. Machine: Intel Core i9-12900K, 128 GB RAM, Windows 11 Pro.

**The results are unchanged.** For every configuration and threshold, the match groups equal the saved ones in all 4,392 documents: M7's for QuickUMLS and for the runs with QuickUMLS's middle-token rule and entry order, M7a's for the others. So every accuracy number above still holds.

**Match time for all 4,392 documents:**

| Index | Filter | Jaccard | QuickUMLS | Same tokens | Speedup | Own tokenizer | Speedup |
|---|---|---|---:|---:|---:|---:|---:|
| all | none | 0.7 | 1329.5 s | 30.6 s | 43.4× | 45.4 s | 29.3× |
| all | none | 0.8 | 512.0 s | 14.1 s | 36.3× | 20.3 s | 25.2× |
| all | none | 0.9 | 176.5 s | 7.9 s | 22.3× | 10.4 s | 17.0× |
| all | none | 1 | 95.1 s | 5.7 s | 16.7× | 7.6 s | 12.5× |
| all | st21pv | 0.7 | 1332.7 s | 34.9 s | 38.2× | 45.5 s | 29.3× |
| all | st21pv | 0.8 | 506.2 s | 13.6 s | 37.2× | 19.0 s | 26.6× |
| all | st21pv | 0.9 | 174.3 s | 7.4 s | 23.6× | 9.2 s | 18.9× |
| all | st21pv | 1 | 92.2 s | 5.3 s | 17.4× | 6.7 s | 13.8× |
| sources | st21pv | 0.7 | 989.3 s | 26.0 s | 38.0× | | |
| sources | st21pv | 0.8 | 369.3 s | 11.4 s | 32.4× | | |
| sources | st21pv | 0.9 | 143.0 s | 6.9 s | 20.7× | | |
| sources | st21pv | 1 | 86.5 s | 4.5 s | 19.2× | | |

- The "same tokens" runs use the default options. With QuickUMLS's middle-token rule and entry order they take 2–15% longer.
- QuickUMLS's time doesn't include its spaCy parse; the own-tokenizer runs include Mantis Extractor's tokenizer.
- The gain is largest at low thresholds, where QuickUMLS and CPMerge read the most candidates.
