# M7a: Follow-ups from the MedMentions benchmark

**Status:** Complete (2026-12-11). Results are recorded in the notes for [Part A](../notes/M7a-A-exact-threshold.md), [Part B](../notes/M7a-B-similarity-ranking.md), [Part C](../notes/M7a-C-offset-fix.md) and [Part D](../notes/M7a-D-published-results.md).
**Machine:** Parts B and C run on the maintainer's UMLS machine, where `target/m7/` still holds M7's saved spaCy parse, indexes and runs. Part D can run anywhere with web access.
**Source:** [notes/M7-medmentions-benchmark.md](../notes/M7-medmentions-benchmark.md), questions 1–3, answered by the maintainer.

This milestone holds **four independent parts**. Each one is its own assignment for its own agent, gets its own notes file, and is committed on its own.

| Part | What | Changes library code | Needs UMLS |
|---|---|---|---|
| [A](#part-a-document-exact-threshold-candidates) | Document a QuickUMLS deviation: candidates exactly at the threshold | No | No |
| [B](#part-b-rank-entries-by-similarity-first) | New option: rank a group's entries by similarity first, on by default | Yes | Only for the last step |
| [C](#part-c-fix-start-offsets-after-invisible-formatting-characters) | Fix a start offset that is one character early after invisible formatting characters | Yes | No |
| [D](#part-d-published-medmentions-results-as-context) | Collect published MedMentions results as context for M7's numbers | No | No (needs web access) |

## Rules for every part

- **One part per agent, one part per commit.** Do only the part you're assigned. Don't edit files for another part, even when they're nearby. When your part is done, only your part's changes should be in the working tree, so the maintainer can commit it alone.
- **Branches.** The maintainer may run the parts one after another on one branch, committing between them, or on separate branches. Either way, never mix two parts in one set of changes. If you find work left over from another part in the working tree, stop and write the question. Don't build on it, and don't stage it.
- AGENTS.md applies in full: no commits, pushes or branch changes; no agent attribution anywhere.
- **Shared edits to D12.** Parts A and B both add an item to D12 in [decisions.md](../decisions.md). The maintainer asks for those edits here.
  - Part A adds **item 4** and Part B adds **item 5**, whichever lands first.
  - Both change D12's second paragraph in exactly the same way, so the two edits merge cleanly. Replace "The M3 comparison found three behaviors where Speed Metal Oxide deliberately differs." with "The M3 comparison found three behaviors where Speed Metal Oxide deliberately differs (items 1–3), and the M7 benchmark found two more (items 4 and 5)."
  - Change nothing else in D12 outside your own item.
- **No UMLS content** in anything committed (D5, R12): synthetic fixtures only, with made-up concept IDs `C9000001`–`C9999999` and types `T900`–`T999`. Numbers from the M7 notes may be quoted, since they are aggregate.
- **Before saying a part is done:** run the nine AGENTS.md commands from the repo root, and also `uv run pytest tools/accuracy`. All must pass.

---

## Part A: Document exact-threshold candidates

**Goal.** Record as a known deviation that QuickUMLS, through pysimstring, appears to drop candidates whose similarity is exactly the threshold, while Speed Metal Oxide keeps them. The maintainer decided: **document it; don't copy it.**

**Background** (M7 notes, "Differences between the engines"):
- At Jaccard 0.9 on MedMentions, QuickUMLS returned 1 group whose top entry was exactly 0.9; Speed Metal Oxide returned 953. On the 18-source index it was 1 against 1,419.
- At 0.7 and 0.8 the counts agreed closely, so the effect depends on the threshold value. The likely cause is floating-point rounding in SimString's overlap bound. M7 didn't confirm it.

**Steps**
1. **Confirm the cause** in the `smo-compare` environment with synthetic strings only:
   - Build a small pysimstring database holding strings whose Jaccard similarity to a query is exactly 0.7, 0.8, 0.9 and 1.0 under QuickUMLS's settings (character trigrams as QuickUMLS builds them).
   - Query each at exactly that threshold and record which are returned.
   - If it helps, read SimString's source for the overlap bound, but don't add dependencies.
   - Report which thresholds lose candidates and why. If the cause turns out to be something else, report that instead.
2. **Add a comparison-harness case** in `tools/compare/` that shows the difference on synthetic data, so the deviation is covered by a test (D12's rule). Use the harness's existing fixture format. If the harness can't express it without changes to its code, stop and write the question.
3. **Add D12 item 4** in about the length of items 1–3:
   - what QuickUMLS does and why;
   - what Speed Metal Oxide does: it keeps candidates at the threshold, which is what the threshold means;
   - that there is no option to copy QuickUMLS here;
   - the M7 figures, as aggregate numbers.
   - Make the shared second-paragraph edit described above.

**Out of scope:** any change to the core, bindings, CLI or spaCy component; an option to reproduce QuickUMLS's behavior; `docs/reference/` (maintainer only).

**Done when:** the cause is confirmed or the notes say what was found instead; the harness case passes; D12 has item 4; the checks pass.

**Notes file:** `docs/notes/M7a-A-exact-threshold.md`, with Summary, What was confirmed, Changes, Deviations, Questions.

---

## Part B: Rank entries by similarity first

**Goal.** Add an option that orders a match group's entries by similarity first, with the preferred flag only breaking ties. It is **on by default**. Turning it off gives QuickUMLS's order, similarity plus the preferred flag. Document it as D12 item 5, with the M7 finding.

**Background** (M7 notes, "Prediction rule"):
- Today, entries are sorted by similarity + preferred (reference §6), so a preferred term at similarity 0.75 (rank 1.75) comes before a non-preferred term at 1.0 (rank 1.0).
- In 7.8% of QuickUMLS's groups at Jaccard 0.7, the top entry had a lower similarity than another entry of the same group.
- Re-ranking M7's saved groups offline by similarity would raise exact F1 at Jaccard 0.7 from 17.8 to 21.6 (st21pv, all-source index), 21.9 to 28.0 (no filter) and 22.1 to 26.5 (18-source index), with smaller gains at 0.8 and none at 1.0.
- That estimate **didn't model best match**. Best match ranks overlapping groups by their first entry's similarity (reference §7; see the test `overlap_key_is_the_first_entry_similarity` in `crates/core/src/matcher.rs`). With the new order, the first entry's similarity is the group's highest, so overlap resolution changes too. The real effect has to be measured (step 6).

**Steps**
1. **Core.** Add the option next to `stop_at_invalid_middle`, with the same reach: per-source options in the extractor and the one-source matcher.
   - Name it `rank_by_similarity` (bool, default `true`).
   - With the option on, sort entries by similarity descending, then preferred, then the existing deterministic tie-breaks (concept ID, then term). With it off, keep today's order exactly.
   - The best-match key stays "the first entry's similarity", so it follows whichever order is in effect. Document this on the option.
2. **Python.** Expose it wherever `stop_at_invalid_middle` is exposed: `Matcher.match`, `Source`, the spaCy component's config, and `_core.pyi`. Defaults must match the core.
3. **CLI and config file.** `stop_at_invalid_middle` isn't exposed there today. Don't add either option there (maintainer, 2026-12-11). Exposing both deviation switches consistently can be its own small task later.
4. **QuickUMLS reproduction.** Wherever the repo deliberately reproduces QuickUMLS by turning `stop_at_invalid_middle` off, turn the new option off too: `tools/compare/` (`compare.py`, `compare_spacy.py`, `agreement_umls.py`) and `tools/accuracy/run.py --compat`. Existing agreement results must not change with the option off.
5. **Tests.**
   - Core: the order with the option on and off, including a preferred entry with lower similarity, and an all-equal tie.
   - Core: best match with the option on, where the change of first entry changes which overlapping span survives.
   - Core: the default is on.
   - Python and the spaCy component: the option is passed through and the default is on.
   - Existing tests that assert QuickUMLS's order must set the option off explicitly, or be updated with a comment that says why. Don't weaken any test to make it pass.
6. **Measure on the UMLS machine.** This step needs the maintainer's machine, UMLS 2026AB and M7's saved inputs under `target/m7/`; skip it elsewhere and say so in the notes.
   - Using M7's scripts as they are, run Speed Metal Oxide on the same spaCy tokens with the new default, on the all-source index with the st21pv filter and with none, at Jaccard 0.7, 0.8, 0.9 and 1.0. That is about 1 hour, pinned as in M7.
   - Score with `score.py`, and add a section to `tools/accuracy/results/medmentions-umls-2026AB.md` comparing the new default with M7's numbers. Aggregate only, and run `check_no_umls.py` on it.
7. **D12 item 5**:
   - what QuickUMLS does;
   - what Speed Metal Oxide does by default, and how to turn it off;
   - the effect on best match;
   - the measured MedMentions effect from step 6, or the M7 offline estimate, marked as an estimate, if step 6 was skipped.
   - Make the shared second-paragraph edit.
   - Don't edit the migration guide or its task (M6.5). An agent drafts that guide from D12 as it stands when M6.5 runs, so items 4 and 5 reach it from there.

**Out of scope:** changing the reported similarity or the overlap score (D3); other ranking schemes, such as weighting by source or term type; the CLI and config file; the other parts' changes.

**Done when:** the option works in the core, Python and the spaCy component with the default on; the QuickUMLS reproductions turn it off and their results are unchanged; the tests above pass; D12 has item 5; step 6 is done or the notes say why not; the checks pass.

**Notes file:** `docs/notes/M7a-B-similarity-ranking.md`, with Summary, Design (the option, its default, the best-match effect), Measurements, Deviations, Questions.

---

## Part C: Fix start offsets after invisible formatting characters

**Goal.** Fix the bug where a span that begins with an invisible formatting character after a space reports a start offset one character too early. After the fix, `text[start:end]` must always equal the entry's `text`.

**Background** (M7 notes, "Offset bug"):
- In 11.3 million entries from Speed Metal Oxide's built-in tokenizer on MedMentions, one entry failed this check. Its span began with U+200E after a space; `start` pointed at the space, while `text` and `end` were right.
- Synthetic reproduction:
  - Build `Matcher.from_rrf` with the single term `using` (`C9000001`, type `T900`).
  - Match `"a ‎using b"` with `threshold=0.7` and `best_match=False`.
  - The group at (1, 8) has text `"‎using"` and similarity 0.75, but `text[1:8]` is `" ‎using"`. The start should be 2.
  - The group at (3, 8), `"using"`, is correct.

**Steps**
1. **Turn the reproduction into failing tests** before fixing anything:
   - a Rust test at the level where the bug lives, with byte offsets;
   - a Python test with string indices.
2. **Find and fix the cause** in the built-in tokenizer path or span construction. Keep today's token boundaries: whether the mark belongs to a token is not to be changed, only the reported start.
3. **Check other invisible characters** in the same position: U+200B, U+200C, U+200D, U+200E, U+200F, U+2060, U+FEFF, U+00AD and U+061C.
   - Test each after a space, at the start of the text, and after other punctuation.
   - Test each in single-token and multi-token spans, and with best match on and off.
   - Assert `text[start:end] == entry.text` for every entry.
   - A property-style test over generated text is welcome if it stays fast and deterministic (R8.6).
4. **Optional, only on the UMLS machine:** rerun M7's whole-corpus offset check for the built-in tokenizer (8 worker processes, about 2 minutes) and report the mismatch count. It should be 0.

**Out of scope:** other tokenizer behavior changes (D2), the spaCy component (its offsets come from spaCy tokens and were correct in M7), and the other parts.

**Done when:** the new tests fail before the fix and pass after it; the other characters are covered; the checks pass.

**Notes file:** `docs/notes/M7a-C-offset-fix.md`, with Summary, Cause, Fix, Tests, Deviations, Questions.

---

## Part D: Published MedMentions results, as context

**Goal.** Collect accuracy results that others have published on MedMentions, so readers can see where Speed Metal Oxide's and QuickUMLS's M7 scores sit. Some published results may include QuickUMLS itself. This is context for the project's README and results, written honestly enough to stand up to a skeptical reader.

**Background.**
- M7 scored both engines on UMLS 2026AB with the gold CUIs mapped forward from 2017AA. M7 used no published numbers.
- Its best exact-match F1 on the st21pv test split was 27.8 with every English source and 33.1 with st21pv's 18 sources, both at Jaccard 1.0. Both engines are dictionary matchers with no training.
- The M7 results and notes say that the absolute scores aren't directly comparable with results reported on 2017AA.

This part needs web access for research, and no UMLS. It changes no code and can run on any machine and at any point in M7a.

**What to collect.** Results on MedMentions (`st21pv` or `full`) that report concept recognition or linking, with precision, recall or F1. Include in particular:
- the MedMentions paper's own baseline;
- any published result for QuickUMLS, or another dictionary matcher, on MedMentions;
- widely cited trained systems, for scale: biomedical NER-plus-linking pipelines and entity-linking models.

Leads to check, none confirmed: Mohan and Li (AKBC 2019), the MedMentions paper; scispaCy (Neumann et al., 2019); papers that evaluate joint biomedical entity detection and linking on MedMentions st21pv. Search for more; don't stop at these.

For each result, record:
- the citation, venue, year and a link (DOI, ACL Anthology or arXiv), and the table or section the number comes from;
- the annotation set (`st21pv` or `full`), the split, and the UMLS release if stated;
- **what was measured**: mention detection only, linking given gold mentions, or detection and linking together. Also record the matching rule (exact span and CUI, overlap, per document) and the averaging (micro or macro);
- the method family: dictionary or rule-based matching, a trained tagger plus a linker, or a neural model that detects and links in one step. Say whether it was trained on MedMentions' training split;
- the numbers exactly as the paper reports them.

**Rules**
1. **Every number must be checked against the paper itself**: the PDF, or the publisher's or arXiv's page. Secondary sources, summaries, leaderboards and search-result snippets are only leads. If you can't open the paper, list the result under "not verified" with what you found, or leave it out.
2. **Don't mix results that measure different things** in one ranking. Group them by what was measured. Where M7 has a matching score (exact span and CUI, detection and linking together, on the st21pv test split), put it next to them with the caveats; where it doesn't, say so.
3. **Be fair to both sides.**
   - Trained systems will score far higher than any dictionary matcher. Say so plainly, and don't present Speed Metal Oxide as competing with them on accuracy.
   - The case for this project is speed, no training, any vocabulary, and accuracy matching QuickUMLS's. Write the context to support that case only where the evidence does.
4. **Quote numbers, not tables.** Cite each number with its source; don't copy whole tables or long passages (copyright).
5. **No UMLS content**, as in every part: no CUIs, concept names or document text.

**Deliverables**
- `tools/accuracy/results/medmentions-published.md`:
  - a short introduction with the caveats: the UMLS release, the measurement differences, trained against untrained;
  - one table per kind of measurement, with the fields above and one row per result;
  - M7's comparable numbers next to them, with a link to `medmentions-umls-2026AB.md`;
  - a "not verified" list, if there is one.
  - Run `check_no_umls.py` on the file.
- A link to the new file from `tools/accuracy/README.md`, and from `medmentions-umls-2026AB.md` next to its UMLS-version caveat.
- In the notes file, a **draft paragraph** (3–5 sentences) the maintainer could put in the project README to place the M7 results in context. Don't edit the README itself.

**Out of scope:** running any other system; re-scoring M7 differently to match a paper's metric (propose it in Questions if it would help); changes to the README, the code or the other parts.

**Done when:** every listed number is checked against its paper, or is listed as not verified; the file passes `check_no_umls.py`; the links are added; the draft paragraph is in the notes; the checks pass.

**Notes file:** `docs/notes/M7a-D-published-results.md`, with Summary, Sources searched (with dates), What was included and excluded and why, Draft README paragraph, Deviations, Questions.

---

## Allowed dependencies

None new in any part. Part D uses web access for research only; nothing it writes fetches anything.

## Questions answered (maintainer, 2026-12-11)

1. **Part B's option name:** `rank_by_similarity` (bool, default `true`).
2. **Part B in the CLI and config file:** deferred to the separate [M7b CLI task](M7b-cli-match-options.md).
3. **The migration guide (M6.5):** an agent drafts it, the maintainer reviews it, and they iterate. Part B doesn't touch it; the M6.5 task has been updated to draft from every D12 item, including 4 and 5.
4. **Order:** C first, then A, then B. C is the smallest and touches nothing the others touch. A and B both touch D12, and B's measurement takes the longest. Part D is independent and can run whenever convenient, alongside the others.
