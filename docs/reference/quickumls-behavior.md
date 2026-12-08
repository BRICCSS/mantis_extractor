# How QuickUMLS and SimString behave

This is the reference for matching QuickUMLS closely (R8.8, R8.9). It was written from the source of `medspacy-quickumls` 3.2 (`quickumls/core.py`, `toolbox.py`, `install.py`, `constants.py`, `spacy_component.py`) and `medspacy-simstring` 2.1 (`simstring/ngram.h`, `measure.h`), checked in December 2026. The original Georgetown QuickUMLS 1.4 behaves the same in these parts except section 6: there, Georgetown merges a repeated CUI only when it directly follows the same CUI in the candidate list (a `prev_cui` check), so a group can hold the same CUI more than once. medspaCy keeps one entry per CUI, as section 6 describes. This project follows medspaCy.

SimString backend: the published medspacy-quickumls 3.2 package imports `pysimstring.simstring` (`toolbox.py`), not medspacy-simstring. The M3 comparison ran with pysimstring 1.3.0 installed alongside medspacy-simstring 2.1. Name the backend and its version when citing measurements against the 3.2 package.

When this document and the original code disagree, the code wins. Report the difference so this file can be fixed.

---

## 1. Building the index (`install.py`)

Inputs: `MRCONSO.RRF` and `MRSTY.RRF`, pipe-delimited, UTF-8.

- **MRCONSO columns** (0-based): 0 CUI, 1 LAT, 2 TS, 3 LUI, 4 STT, 5 SUI, 6 ISPREF, 7 AUI, 8 SAUI, 9 SCUI, 10 SDUI, 11 SAB, 12 TTY, 13 CODE, 14 STR, 15 SRL, 16 SUPPRESS, 17 CVF.
- **MRSTY columns:** 0 CUI, 1 TUI (for example `T047`), then others. QuickUMLS calls column 1 `sty` and stores it as the semantic type. Semantic types are TUIs, not names.
- **Language filter:** keep only rows where LAT equals the chosen language (default `ENG`).
- **No other filters:** QuickUMLS does not filter on SAB, TTY, SUPPRESS or TS.
- **Term text:** `STR.strip()`. Then, in order: lowercase if the lowercase option is on; then ASCII-fold with `unidecode` if the Unicode normalization option is on.
- **Preferred flag:** `1` if ISPREF is `Y`, else `0`.
- **Deduplication:** a (CUI, term text) pair is stored once (first row wins for the preferred flag).
- **Semantic types per CUI:** all TUIs from MRSTY for that CUI.
- **Storage:** each distinct term string goes into the SimString database once. A key-value store maps term → set of (CUI, preferred) and CUI → set of TUIs. Terms are Unicode NFKD-normalized before being stored or looked up (`safe_unicode`).
- **Flags stored with the index:** lowercase, Unicode normalization, language.

## 2. Character n-grams in SimString (candidate retrieval)

QuickUMLS creates the SimString database with `n = 3`, `be = False` (no begin/end marks) and Unicode mode on.

SimString's n-gram function (`ngram.h`), with `be = False`:
- If the string is shorter than `n`, pad it on the right with the mark character `U+0001` until it has length `n`.
- Take every substring of length `n`.
- N-grams are a **multiset**: when the same n-gram appears k times, SimString emits it once, then again with `2`, `3`, … `k` appended (for example `abc`, `abc2`).

SimString retrieves every stored term whose similarity to the query is at least the threshold, using these measures over the multiset sizes |X|, |Y| and overlap |X∩Y|:

| Measure | Similarity |
|---|---|
| Jaccard | \|X∩Y\| / (\|X\| + \|Y\| − \|X∩Y\|) |
| Dice | 2\|X∩Y\| / (\|X\| + \|Y\|) |
| Cosine | \|X∩Y\| / √(\|X\|·\|Y\|) |
| Overlap | \|X∩Y\| / min(\|X\|, \|Y\|) |

The retrieval algorithm is CPMerge (Okazaki & Tsujii 2010). Any exact algorithm that returns the same set is acceptable.

## 3. Rescoring in QuickUMLS (`toolbox.get_similarity`)

After SimString returns candidates, QuickUMLS computes its own similarity, which is the score users see:
- If either string is empty, similarity is 0.
- N-grams are a **set** (no duplicates) of substrings of length 3, **with no padding**. If the string is shorter than 3, the whole string is its only n-gram.
- Jaccard, dice and cosine use the formulas above on these sets.
- **Overlap returns the raw count |X∩Y|**, not a ratio. This looks like a QuickUMLS bug; see section 8.
- Candidates with rescored similarity 0 are dropped.

So the retrieval score (SimString, multiset, padded) and the reported score (QuickUMLS, set, unpadded) can differ.

## 4. Normalizing the query text

For each candidate span of text (section 5), in order:
1. If the index was built with Unicode normalization: ASCII-fold with `unidecode`.
2. If the index was built with lowercase: lowercase.
3. Otherwise, if the string is all uppercase (Python `str.isupper()`) and `keep_uppercase` is off: lowercase.
4. NFKD-normalize before lookup.

Step 4 happens inside the database wrappers (`safe_unicode` in `toolbox.py`), not in `_get_all_matches`. So the strings differ by operation:
- **SimString retrieval** and the **CUI lookup** both receive the NFKD form of the step 3 result.
- **Rescoring** (section 3) receives the step 3 result **without** NFKD, compared against the candidate term returned by SimString, which is stored in NFKD form.

When NFKD changes the query, the rescored similarity can be lower than the retrieval similarity, down to 0 (the candidate is then dropped). Minimal example: the indexed term `éé` is stored decomposed (`e` + U+0301, twice). The composed query `éé` retrieves it, but rescoring the composed query against the decomposed candidate gives Jaccard 0; rescoring the decomposed query gives 1. This happens only when the index was built without Unicode normalization, since `unidecode` in step 1 removes the accents otherwise. See section 8, item 6.

`keep_uppercase` together with a lowercase index is an error.

## 5. Candidate spans

QuickUMLS works on spaCy tokens. For each token it uses: `text`, `idx` (character offset), `is_punct`, `is_space`, `is_bracket`, `like_num`, `pos_`, `lemma_`, and `text_with_ws`.

### 5a. Default (`ignore_syntax = False`), `_make_ngrams`

Constants:
- **Stopwords:** NLTK's stopword list for the language, plus the domain stopword `time`. A token is a stopword if its exact `text` is in the set (case-sensitive).
- **Negations:** `none`, `non`, `neither`, `nor`, `no`, `not`.
- **Valid punctuation inside spans:** a set of Unicode dash characters (`UNICODE_DASHES` in `constants.py`: U+002D, U+007E, U+00AD, U+058A, U+05BE, U+1400, U+1806, U+2010–U+2015, U+2053, U+207B, U+208B, U+2212, U+2E17, U+2E3A, U+2E3B, U+301C, U+3030, U+30A0, U+FE31, U+FE32, U+FE58, U+FE63, U+FF0D).

Token tests:
- **valid token:** not punctuation, not space, and POS not `ADP`, `DET` or `CONJ`.
- **valid start token:** not `like_num`, not (stopword and lemma not a negation), and POS not `ADP`, `DET` or `CONJ`.
- **valid end token:** not punctuation, not space, not a stopword, and POS not `ADP`, `DET` or `CONJ`.
- **valid middle token:** not (punctuation or space), or a bracket, or text in the valid punctuation set.

Algorithm, per sentence (QuickUMLS treats the whole doc as one sequence when called directly):
1. `skip_in_span` = indexes of tokens with POS `DET`.
2. `invalid_mid` = indexes of tokens that are not valid middle tokens.
3. For each token i that is a valid token:
   - `compensate` = true if token i is **not** a valid start token.
   - `span_end` = min(sentence length, i + window) + 1.
   - Shortcut: if i is the last token, is a valid end token and has length ≥ `min_match_length`, emit (token start, token end, token text).
   - For j from i+1 to `span_end − 1`:
     - If `compensate` is true: set it to false and skip this j (so a span can't be only the invalid start token).
     - If token j−1 is in `invalid_mid`: stop this loop.
     - If token j−1 is not a valid end token: skip this j.
     - The span is tokens i..j−1. If its character length (end_char − start_char) is less than `min_match_length`: skip.
     - Emit (span start_char, span end_char, text), where text joins `text_with_ws` of the span's tokens **leaving out DET tokens**, then strips whitespace.

Note: in the source, the `invalid_mid` check compares a token object against a set of integer indexes (`sent[j - 1] in invalid_mid_tokens`), so it is always false and invalid middle tokens never stop a span. The M3 comparison confirmed this against real QuickUMLS output: with identical spaCy annotations and options, QuickUMLS matched `spindle, whorl` across the comma. See section 8, item 4.

### 5b. `ignore_syntax = True`, `_make_token_sequences`

Every run of 1 to `window` consecutive tokens whose character length is at least `min_match_length`, emitted as (start_char, end_char, span text). No stopword, POS or punctuation rules.

## 6. Matching each candidate span

For each candidate span (in the order generated):
1. Normalize the text (section 4) and retrieve SimString candidates (section 2).
2. For each candidate term: rescore (section 3); drop if 0. For each (CUI, semantic types, preferred) of that term: skip if `accepted_semtypes` is set and none of the CUI's types is in it. Keep one entry per CUI: the one with the highest similarity (ties keep the first seen).
3. If any entries remain, sort them by `similarity + preferred` descending and add the list as one match group.

Each entry has: `start`, `end` (character offsets), `ngram` (the original span text, before normalization), `term` (the matched vocabulary string), `cui`, `similarity`, `semtypes` (set of TUIs), `preferred` (0 or 1).

## 7. Choosing the best matches (`best_match = True`)

1. Sort match groups descending by a key from each group's first (top) entry:
   - `overlapping_criteria = "score"`: (similarity, end − start).
   - `overlapping_criteria = "length"`: (end − start, similarity).
   Python's sort is stable, so ties keep generation order.
2. Walk the sorted groups. Keep a group if its top entry's span doesn't overlap any span already kept. Overlap means the half-open intervals [start, end) intersect.
3. Return the kept groups. Each group still holds all its entries (all CUIs for that span).

With `best_match = False`, all groups are returned, overlapping or not.

### spaCy component

The medspaCy component converts every entry of every returned group into a spaCy `Span` labeled with the CUI, sets `span._.similarity` and `span._.semtypes`, and adds a match object to `span._.umls_matches`. With `result_type = "ents"`, it skips any span whose tokens overlap an entity already added, so the first entry in a group wins. With `result_type = "group"`, spans go into `doc.spans[span_group_name]` and may overlap.

## 8. Known QuickUMLS bugs

Speed Metal Oxide implements the intended behavior, not these bugs, and documents any effect on comparisons. The exception is item 3: by maintainer decision (2026-12-06, see D3 in [decisions.md](../decisions.md)), the reported overlap score keeps QuickUMLS's raw count.

1. `QuickUMLS.match(text, best_match, ignore_syntax)` ignores both arguments and always uses the defaults. The spaCy component passes them correctly.
2. The check on `similarity_name` is a no-op (`assert not(valid_similarities in valid_similarities)`), so invalid names aren't caught at construction.
3. Overlap rescoring returns a raw count instead of a ratio (section 3), so an overlap "threshold" means different things in retrieval and in the reported score.
4. The `invalid_mid` check in `_make_ngrams` never fires (section 5a), so spans cross commas and other disallowed middle tokens. Confirmed by the M3 comparison.
5. The MRSTY header list has a missing comma (`'hier' 'desc'`); harmless, since only columns 0 and 1 are used.
6. Rescoring compares the query before NFKD with a candidate stored after NFKD (section 4), so some matches that SimString retrieves are dropped, for example composed accented text against a non-ASCII-folded index.

[D12](../decisions.md) records where Speed Metal Oxide deliberately differs from items 4 and 6.
