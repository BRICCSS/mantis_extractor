# M7a part D notes: published MedMentions results, as context

**Status:** done (2026-12-11). Task: [tasks/M7a-m7-follow-ups.md](../tasks/M7a-m7-follow-ups.md), part D.

## Summary

- **New file:** [tools/accuracy/results/medmentions-published.md](../../tools/accuracy/results/medmentions-published.md). It has a short caveats section (trained against untrained, UMLS 2017AA against 2026AB, different measurements and settings), then one table per kind of measurement:
  1. detection and linking, exact span and CUI, st21pv test;
  2. the same at document level;
  3. detection and linking, exact span and CUI, `full`;
  4. MedCAT's comparison, whose rule is matching text and CUI;
  5. linking with gold spans given;
  6. mention detection only.

  Each table that has an M7 counterpart is followed by M7's numbers. For the others, the file says that M7 has no comparable score.
- **Coverage:** 12 papers, every number checked against the paper itself (arXiv or ACL Anthology PDF, or the open-access PubMed Central text for MedLinker). The "not verified" list is empty.
- **Two published QuickUMLS runs on MedMentions:**
  - Loureiro and Jorge 2020 (MedLinker), st21pv test, exact span and CUI: F1 21.30. M7's QuickUMLS at Jaccard 0.7, QuickUMLS's default, scores 22.4 on the matching setup (st21pv's sources). The paper gives no settings.
  - Vashishth et al. 2021 (MedType), `full`, exact span and CUI: F1 28.7, with "default hyperparameters".
  - Zhang et al. 2022 (KRISSBERT) also report QuickUMLS with gold spans given (accuracy 12.1 `full`, 20.0 st21pv), where M7 has no counterpart.
- **For scale:** the MedMentions paper's TaggerOne baseline is 0.453 mention-level F1 on st21pv test, and the best detection-and-linking result found is 0.570 (Mohan et al. 2021). Every trained system scores well above both engines in M7.
- **Links added:**
  - [tools/accuracy/README.md](../../tools/accuracy/README.md), after the pointer to the M7 results;
  - [medmentions-umls-2026AB.md](../../tools/accuracy/results/medmentions-umls-2026AB.md), appended to the sentence in its "UMLS versions" caveat that says the benchmark doesn't compare with published results.
- **`check_no_umls.py`** (against the 2026AB MRCONSO on this machine) passes on both results files: 0 hits. The nine AGENTS.md commands and `uv run pytest tools/accuracy` pass.

## Sources searched (all on 2026-12-11)

- **Web searches:**
  - "QuickUMLS MedMentions st21pv precision recall F1 evaluation"
  - "MedMentions st21pv end-to-end entity linking F1 dictionary matching baseline" (the query as typed)
  - "MedType semantic type prediction medical entity linking MedMentions QuickUMLS MetaMap scispaCy"
  - "MedLinker medical entity linking neural representations dictionary matching arXiv Loureiro Jorge"
  - "MedMentions QuickUMLS MetaMap evaluation comparison concept extraction tools F1 2022 OR 2023 OR 2024"
  - "comprehensive evaluation biomedical entity linking models MedMentions Kartchner EMNLP 2023"
- **Papers read** (PDF text extracted with `pdftotext`):
  - arXiv: 1902.09476, 2005.00460, 2101.10587, 2104.10493, 1902.07669, 2103.05028, 2010.11784, 2112.07887, 2308.11537, 2010.01165, 2010.11253, 1910.01274
  - ACL Anthology: 2023.emnlp-main.893
  - PubMed Central: PMC7148021 (MedLinker, HTML)
- **Metadata:** venues and DOIs from the arXiv API (`journal_ref`, `doi`, `comment`) and from the papers' own headers.
- **QuickUMLS's defaults** (threshold 0.7, Jaccard, built-in accepted semantic types): `quickumls/core.py` on the Georgetown-IR-Lab/QuickUMLS GitHub `master` branch.

## What was included and excluded, and why

**Included:** every result on MedMentions (`full` or st21pv) for concept recognition or linking that reports precision, recall, F1 or accuracy, from the papers read. The MedMentions paper's baseline and the published QuickUMLS and other dictionary-matcher runs (MetaMap, MetaMapLite, cTAKES, Bio-YODIE, SemEHR) were the priority. Trained systems were included for scale. Mention-detection-only results were kept in their own table, because readers often see them quoted as "MedMentions F1" (0.56 to 0.71 F1 in the papers read). Those numbers aren't linking scores.

**Excluded:**
- **Ujiie et al. 2021** (span-based dictionary matching, arXiv:2104.10493): no MedMentions results, only NCBI Disease and BC5CDR.
- **MedLinker's "Exact match" row** (Table 2, CUI F1 37.48): the paper doesn't describe the method, so it can't be labeled honestly.
- **MedLinker's STY linking columns, and the Nejadgholi et al. rows they cite:** semantic-type linking, not CUIs. M7 scores CUIs only.
- **Mohan et al. 2021, Table 3:** mention-level scores against their preprocessed documents. Table 2's derived lower bound against the raw corpus was used instead, because it's comparable with the others.
- **Bhowmik et al., Table 2:** accuracy with gold spans, where some rows add the gold entity to the candidates (LATTE's numbers are copied from its paper and "always incorporate gold entities"). Their detection-and-linking Table 7 was used.
- **MedType Table 7, KRISSBERT Tables 4–7, Kartchner Tables 5–8, BELB Tables 14–15, MedCAT Table 3, scispaCy Table 6:** subsets, ablations, per-type breakdowns or other datasets. They add detail without adding context for M7.
- **Leads not followed up:**
  - LATTE (Zhu et al., AAAI 2020): gold entities are always among its candidates, so it isn't comparable.
  - Murty et al. 2018: a pre-release subset of MedMentions.
  - the ArboEL paper (Agarwal et al. 2022), BioBART and GenBioEL papers: their MedMentions numbers are in Kartchner et al.'s unified evaluation, which was read.
  - MedJEx: a search snippet gave QuickUMLS numbers, but not clearly on MedMentions.

  None of their numbers is quoted.

## README section

The README's "Accuracy on MedMentions" section is the version the maintainer chose (2026-12-11). It replaces the draft paragraph below with a table and two short notes.

- **The table:** exact-match F1 on the st21pv test split, with columns for tokens, additional modeling, training on MedMentions, UMLS release, F1 and speed against QuickUMLS.
  - **Our rows** come from M7's index with every English source, at Jaccard 1.0. This is the only index the built-in-tokenizer run used, so all three rows share one setup: QuickUMLS 27.8, Speed Metal Oxide on spaCy's tokens 27.8 (5.3× faster), and Speed Metal Oxide with its built-in Rust tokenizer 23.0 (3.3×).
  - **Published rows:** QuickUMLS 21.30, TaggerOne 45.3 and the best published trained model (Mohan et al. 2021) 57.0.
  - **Tokens for the published rows:** spaCy inside QuickUMLS; not stated for TaggerOne (the MedMentions paper names CoreNLP only for its corpus statistics); CoreNLP for Mohan et al.
  - **Additional modeling:** "none" for QuickUMLS and Speed Metal Oxide, "semi-Markov model" for TaggerOne, and "BioBERT linker" for Mohan et al.
- **The two notes:**
  - Same tokens, same accuracy: within 0.1 F1 everywhere, and 3 to 5 times faster; the built-in tokenizer scores 2.5 to 4.8 points lower.
  - The published rows aren't directly comparable, because of the deliberate choice of UMLS release and settings.

The first draft, kept for reference, quoted 33.1 from M7's index limited to st21pv's sources:

> On MedMentions, Speed Metal Oxide matches QuickUMLS's accuracy when both match the same spaCy tokens. With the same vocabulary and settings, their exact-match F1 scores differ by at most 0.1 point across every threshold, index and annotation set we tried (33.1 for both on the st21pv test split at Jaccard 1.0), and Speed Metal Oxide was 3 to 5 times faster. With its own built-in tokenizer instead of spaCy's, Speed Metal Oxide's exact-match F1 is 2.5 to 4.8 points lower, because it makes more predictions at similar recall. For context, trained systems score far higher on the same task: 45.3 for the MedMentions paper's TaggerOne baseline, and up to 57.0 for later models. A published QuickUMLS run scored 21.30. Our benchmark deliberately uses a current UMLS release (2026AB, with the gold concepts mapped forward from 2017AA) and its own settings, so its numbers aren't directly comparable with published ones; [the published-results summary](tools/accuracy/results/medmentions-published.md) lists them with their caveats.

## Deviations

- **Two titles shortened** in the sources list ("… Biomedical …" for scispaCy, "Multi-domain Clinical … with MedCAT" for MedCAT): both contain a three-word phrase that `check_no_umls.py` flags as an MRCONSO term. The file says so, and the links give the full titles. Two phrases in my own text were reworded for the same reason.
- **Venues not confirmed** for Bhowmik et al., Zhang et al. (KRISSBERT), Kraljevic et al. (MedCAT) and Garda et al. (BELB): the arXiv metadata gives no venue, so the arXiv version read is cited. Their numbers come from those arXiv versions.
- **QuickUMLS's defaults** are quoted from its source code, not from a paper, to explain what "default" means in the MedType result. This is a code fact, not a published result.
- **Two sentences appended** in `medmentions-umls-2026AB.md`'s UMLS-version caveat: the link the task asks for, and, after the maintainer's answer to question 1, that using a current release is deliberate. Nothing else in that file changed.
- **README and plan edited at the maintainer's request** (2026-12-11), though the task kept the README out of scope. The README has a new "Accuracy on MedMentions" section with links to both results files. Its final form is described under [README section](#readme-section). The M7a row in `docs/plan.md` marks part D done.
- No other files changed. Parts A, B and C weren't touched.

## Questions

None open. The maintainer answered the three questions below on 2026-12-11.

1. **Re-scoring M7 on UMLS 2017AA to match a published setup.**
   - **Answer:** no. Users will match against a current UMLS, so M7 stays on a current release. The difference from the 2017AA results is deliberate and acknowledged.
   - **Done:** the results file's "Different UMLS releases" caveat and the 2026AB results file's UMLS-version caveat say that the choice is deliberate. So does the draft README paragraph.
2. **A `full` run with QuickUMLS's default semantic types, to match MedType's setup.**
   - **Answer:** no new run. Acknowledge instead that the benchmark's parameters differ from the published runs.
   - **Done:** the results file's "Settings matter" caveat now lists M7's settings (Jaccard 0.7 to 1.0, window 5, QuickUMLS's stopwords, st21pv types or no filter, not QuickUMLS's built-in type list) and says that M7 doesn't try to reproduce any paper's setup. The draft README paragraph says the benchmark uses its own settings.
3. **The tokenizer in the README paragraph.**
   - **Answer:** say that the engines score alike under the same tokens, acknowledge the difference with the other tokenizer, and name the tokenizer with the lower F1.
   - **Done:** the lower F1 comes from Speed Metal Oxide's own built-in Rust tokenizer (`Matcher.match` on plain text). With spaCy's tokens, the same ones QuickUMLS gets, the two engines are within 0.1 point. The gap is 2.5 to 4.8 exact-F1 points across M7's thresholds and annotation sets (test split, every English source), because the built-in tokenizer gives about 28% more predictions at similar recall (M7 notes). This is now in the results file, under section 1's M7 table, and in the draft README paragraph.
