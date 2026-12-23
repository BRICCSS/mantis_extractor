# Migrating a medspaCy QuickUMLS pipeline to Mantis Extractor

Mantis Extractor matches vocabulary terms in a spaCy pipeline. The plain-spaCy example below uses place names. If you already use QuickUMLS, the rest of the guide shows how to rebuild your UMLS index, switch components and interpret changes in the matches.

If your next pipeline component reads `doc.ents`, set `result_type="ents"` when you switch. Mantis Extractor defaults to `"group"` and writes to `doc.spans["medspacy_spans"]`. A second choice determines which concept appears first: Mantis Extractor favors the highest similarity. Set `rank_by_similarity=False` on the vocabulary to retain QuickUMLS's preference-based ordering.

The default threshold also differs: Mantis Extractor uses Jaccard **0.9**, QuickUMLS 0.7. If your pipeline never set `threshold`, it ran at 0.7. Set `"threshold": 0.7` on the source to keep that, or keep the new default and expect fewer, mostly more precise matches. [Why the default is 0.9](choosing-a-threshold.md)

## Before you start

The old configuration and examples below use the `medspacy_quickumls` factory from `medspacy-quickumls` 3.2.

Use Python 3.11 or later and spaCy 3.8.13 or later within the 3.x series. Install the spaCy extra from PyPI (`pip install "mantis-extractor[spacy]"`, or `pip install ".[spacy]"` from the source tree). If you keep medspaCy 1.3.1 components such as PyRuSH or ConText, use Python 3.12 for the tested combination. On Python 3.11, that version's PyRuSH dependency requires spaCy below 3.8.

Keep the tokenizer and upstream tagger in their current positions. The new component reads the tokens, offsets, POS tags and lemmas already on each `Doc`. To compare old and new output, run the two pipelines in separate processes. Both components register span extensions named `similarity` and `semtypes`, and the new component installs read-only getters for them.

## Try it in plain spaCy

With the spaCy extra installed, run this example in an empty directory. It creates a two-place vocabulary and processes one sentence. The CSV gives each place an ID and a name. The mapping tells the index builder which column holds each.

```python
from pathlib import Path

import spacy
from mantis_extractor import build_index_from_mapping

Path("places.csv").write_text("C9000001,Copperwick\nC9000002,Fernhaven\n", encoding="utf-8")
Path("places.toml").write_text(
    """[[file]]
path = "places.csv"
delimiter = ","
header = false
quoting = true
columns = 2
id = 0
terms = [{ column = 1, preferred = true }]
""",
    encoding="utf-8",
)
build_index_from_mapping("places.toml", "places.mantis", lowercase=True)

nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={
        "sources": {"places": {"index": "places.mantis", "threshold": 1.0}},
        "span_group_name": "places",
    },
)
doc = nlp("The train stops in Copperwick.")
for span in doc.spans["places"]:
    print(span.text, span.label_)
```

```text
Copperwick C9000001
```

`span.text` is the mention in the sentence. `span.label_` is its ID from the CSV. To adapt the mapping to your own CSV or TSV, see the [GeoNames walkthrough](../examples/geonames/README.md).

## Rebuild a UMLS index

If your QuickUMLS vocabulary comes from UMLS, rebuild it once from your own `MRCONSO.RRF` and `MRSTY.RRF` files. The first supplies terms and concept IDs (CUIs), and the second assigns semantic types, the UMLS categories used for filtering. The QuickUMLS index directory uses a different format. Match the original index's language, lowercasing and Unicode normalization choices. The example uses a lowercased English index. To reproduce the sample output at the end, copy the two RRF files from the [synthetic fixture](../../crates/core/tests/fixtures/synthetic) into your working directory. To try real UMLS data before you have a UMLS license, follow the [UMLS sample example](../examples/umls-sample/README.md), which builds a 5-concept index from the sample that NLM publishes for training. The package includes the same index and RRF files: `mantis_extractor.samples.umls_index()` and `umls_rrf()` return their paths.

```python
from mantis_extractor import build_index

build_index(
    "MRCONSO.RRF",
    "MRSTY.RRF",
    "terms.mantis",
    language="ENG",
    lowercase=True,
    normalize_unicode=False,
)
```

Give the component the `terms.mantis` pointer file and keep its generated data file beside it. Relative paths resolve from the process's working directory, including when reloading a saved pipeline. For deployment, ship the index separately and use a path available to every worker. Set `validate=True` on the source to check the index checksum when opening it. Each source needs an index or its own pair of RRF files. Supplying the RRF files builds the vocabulary in memory at pipeline load.

By default the index includes data that speeds up matching at high thresholds. To get a smaller file with the same matches, pass `prefix_filter=False` to `build_index`, or set it on a source given as RRF files. [What it costs and saves](index-lifecycle.md#choose-between-speed-and-size)

### Use one index on Windows, Linux and macOS

You don't need a separate index for each operating system. The format is designed so that an index built on Windows, Linux or macOS opens on the others, as long as both libraries read the index's format. Two guarantees in the Rust documentation support this:

- **Text:** terms and concept IDs are stored as UTF-8, the encoding Rust's [`str`](https://doc.rust-lang.org/std/primitive.str.html) always uses. The size of a character doesn't depend on the operating system.
- **Numbers:** integers have fixed widths and are stored in little-endian byte order. They are read with [`from_le_bytes`](https://doc.rust-lang.org/std/primitive.u32.html#method.from_le_bytes), which gives the same value on every platform.

QuickUMLS indexes can differ between systems because SimString's Unicode mode [writes C++ wide characters](https://raw.githubusercontent.com/chokkan/simstring/master/include/simstring/simstring.h) (`wchar_t`) to disk. These are typically 2 bytes on Windows and 4 bytes on Linux and macOS.

To move an index, copy both the `.mantis` pointer file and the `.mantisdata` data file it names into the same folder. Then run `mantis-extractor validate terms.mantis` to check the copy.

## Change the pipeline

The examples use a blank English pipeline so you can try the component in isolation. In your application, place the new factory where the old factory ran, before any component that consumes its entities. Here is a one-source migration that keeps writing to `doc.ents`. The compatibility recipe below also carries over the old matching rules.

**Before**, in the medspaCy environment:

```python
# Before (medspaCy)
import spacy
import quickumls.spacy_component

nlp = spacy.blank("en")
nlp.add_pipe("medspacy_quickumls", config={"quickumls_fp": "quickumls-index", "threshold": 0.8})
```

**After**, in the Mantis Extractor environment:

```python
import spacy

nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={
        "sources": {"terms": {"index": "terms.mantis", "threshold": 0.8}},
        "result_type": "ents",
    },
)
```

For a pipeline defined in `config.cfg`, make the equivalent edit to the pipeline list and component sections. Retain the other components and their order. The minimal versions below show where each key belongs.

```ini
# Before (medspaCy)
[nlp]
lang = "en"
pipeline = ["medspacy_quickumls"]

[components]
[components.medspacy_quickumls]
factory = "medspacy_quickumls"
quickumls_fp = "quickumls-index"
threshold = 0.8
```

```ini
[nlp]
lang = "en"
pipeline = ["mantis_extractor"]

[components]
[components.mantis_extractor]
factory = "mantis_extractor"
result_type = "ents"

[components.mantis_extractor.sources]
[components.mantis_extractor.sources.terms]
index = "terms.mantis"
threshold = 0.8
```

## Replaces 1:1

| What you already use | Where it goes |
|---|---|
| `threshold`, `similarity_name`, `window`, `min_match_length`, `keep_uppercase`, `overlapping_criteria` | Copy the values into `sources.<name>`. If you relied on QuickUMLS's default threshold, write 0.7: an omitted `threshold` now means 0.9. With Jaccard at 1.0, a typo that changes the trigram set still fails the threshold. |
| `accepted_semtypes` | Copy your explicit list into the source. Its vocabulary-neutral alias is `accepted_categories`. Supply one of the two keys. Check the default if you previously omitted it. |
| `best_match`, `ignore_syntax` | Keep them at component level. With syntax rules enabled, sentence boundaries alone do not stop a span. A final `CONJ` tag blocks a span ending there. A `CCONJ` tag does not trigger that rule. |
| `result_type`, `span_group_name` | Both modes, `"ents"` and `"group"`, retain their names. The default group name is `"medspacy_spans"`. |
| Concept ID and similarity | Continue reading `span.label_` and `span._.similarity`. The `overlap` measure still reports a raw count. In ents mode the first entry of each group wins. Later spans that overlap a selected entity are skipped, and existing entities are kept by default. |

## Breaking changes

- **Pipeline construction.** Replace the `medspacy_quickumls` factory with `mantis_extractor` using `nlp.add_pipe`, including in pipelines previously assembled with `medspacy.load`. Move the vocabulary settings under a named source, replace `quickumls_fp` with the rebuilt index path, and remove `verbose`. For a smoke test before your own index is ready, `mantis_extractor.samples.umls_index()` returns the path of a small bundled index, built from NLM's UMLS training sample like the one medspaCy ships for QuickUMLS. It holds only 5 concepts, so ordinary clinical text matches almost nothing. Nothing loads it unless you pass its path: a source without an index is still an error.
- **Downstream readers.** Choose `"ents"` to preserve entity consumers. Choose `"group"` to keep multiple concepts for a span. To get every overlapping candidate span as well, set `best_match=False`. In ents mode spaCy still requires nonoverlapping entities.
- **Match metadata.** Remove reads of `span._.umls_matches`. In group mode, collect spans with the same start and end to retrieve the concepts at that location. Each span exposes its own match attributes. `span._.semtypes` is now a tuple and aliases `span._.categories`. For set operations use, for example, `set(span._.semtypes) & allowed_types` on a matched span.
- **Writing annotations.** Assignments such as `span._.similarity = adjusted_score` now raise `AttributeError`. Keep your own score separately, for example in a dictionary keyed by `(span.start, span.end, span.id_, span.label_)`. The source and concept ID distinguish matches sharing offsets.

## Results that differ

| What you may see | Cause and available setting |
|---|---|
| Fewer matches, especially inflected words, misspellings and near-homographs | The default threshold is 0.9, not QuickUMLS's 0.7. At 0.7 the most frequent approximate matches in clinical notes are mostly false positives. Set `"threshold": 0.7` per source for QuickUMLS's default. [Choosing a threshold](choosing-a-threshold.md) |
| A stronger match leads a group, or a different overlapping span survives | The default sorts by similarity descending, then preferred status, concept ID and term. QuickUMLS adds one to the score used for ordering a preferred entry. Set `rank_by_similarity=False` per source for that order. Best match uses the first entry's similarity to prioritize overlapping groups, so reordering can also change the winning span. Reported similarity on an entry is independent of this setting. |
| Fewer spans across commas or other disallowed middle tokens | The default stops a candidate at that token when syntax rules are active. Set `stop_at_invalid_middle=False` at component level to allow the QuickUMLS behavior. |
| Different boundaries near common words | The component uses spaCy's `Token.is_stop` by default. To use QuickUMLS's English rules, disable `use_spacy_stopwords` and supply the NLTK English list from the old environment plus `time`. |
| More concepts pass the semantic-type filter | Mantis Extractor accepts every category by default. Carry over your effective `accepted_semtypes` list, including QuickUMLS's built-in list if you relied on it. |
| A different synonym for a tied concept | At equal similarity Mantis Extractor prefers a preferred synonym, then the lexically first term. QuickUMLS keeps the first synonym retrieved. Neither ranking mode reproduces its unspecified tie order. |
| Additional matches on accented text | Mantis Extractor rescores normalized forms on both sides. QuickUMLS can drop a match when only one side is normalized. This difference applies in both ranking modes. |
| Additional candidates exactly at some thresholds | Mantis Extractor includes a candidate at the threshold. Rounding in QuickUMLS's SimString retrieval can exclude it, particularly at Jaccard 0.9. There is no compatibility switch for that rounding. |
| Same-offset spans show different scores or types | In the old component, extension values could be shared by distinct concepts with the same offsets, even in different groups. The new getters read the match for that source, label and location. |

The fixture comparison records observed differences on identical tokens. The matching decisions and QuickUMLS behavior reference explain individual cases. [Component comparison](../../tools/compare/results/spacy-component.md) · [Matching decisions](../decisions.md#d12-intentional-deviations-from-quickumls) · [QuickUMLS behavior](../reference/quickumls-behavior.md#8-known-quickumls-bugs)

## Reproducing QuickUMLS as closely as possible

Export the effective type filter and English stopwords once in the old environment, where the NLTK English stopword corpus is already installed. Use your configured pipeline here. This also preserves an explicitly unrestricted filter as JSON `null`.

```python
# Before (medspaCy)
import json
from pathlib import Path
from nltk.corpus import stopwords

matcher = nlp.get_pipe("medspacy_quickumls").quickumls
types = matcher.get_accepted_semtypes()
settings = {
    "accepted_semtypes": sorted(types) if types is not None else None,
    "stopwords": sorted(set(stopwords.words("english")) | {"time"}),
}
Path("quickumls-settings.json").write_text(json.dumps(settings), encoding="utf-8")
```

Load that file in the new environment. This example reproduces the standard one-source, English, ents-mode settings. Carry over any explicit threshold, window, syntax or other overrides from your own pipeline, and use the same upstream annotations and index-build choices.

```python
import json
from pathlib import Path
import spacy

old = json.loads(Path("quickumls-settings.json").read_text(encoding="utf-8"))
nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={
        "sources": {
            "terms": {
                "index": "terms.mantis",
                "accepted_semtypes": old["accepted_semtypes"],
                "threshold": 0.7,  # QuickUMLS's default; Mantis Extractor's is 0.9
                "similarity_name": "jaccard",
                "window": 5,
                "min_match_length": 3,
                "keep_uppercase": False,
                "overlapping_criteria": "score",
                "rank_by_similarity": False,
            }
        },
        "result_type": "ents",
        "best_match": True,
        "ignore_syntax": False,
        "use_spacy_stopwords": False,
        "stopwords": old["stopwords"],
        "stop_at_invalid_middle": False,
    },
)
```

Even with this configuration, tied synonyms, normalized rescoring and candidates exactly at the threshold can differ as described above.

## New in this component

- **Several vocabularies.** Add a named table per source, each with its own index and matching settings. The label remains the bare concept ID. Read `span._.source` (also `span.id_`) or `span._.qualified_id` for a source-qualified identifier. In ents mode, competing sources default to declaration order. Group mode keeps each source's results by default. A group name such as `"concepts_{source}"` organizes the spans by vocabulary.
- **Existing entities.** Set `overwrite_ents=True` in ents mode if new matches should replace the existing entities they overlap. Other existing entities stay in place.
- **Pipeline operation.** `nlp.pipe(..., n_process=2)` supports multiple workers, including on Windows, where the old component's matcher could not be pickled. Calling `nlp.get_pipe("mantis_extractor").reload()` after an index rebuild returns the affected source names in that process. Restart active workers to pick up the new index. If you construct an `Extractor` through a spaCy registry function, supply its registry config under `extractor` in place of `sources` and reload its `Vocabulary` objects directly.
- **Performance.** For a pipeline with PyRuSH and context, see the matching workload in the [spaCy pipeline benchmark](../../tools/compare/results/umls-2026AB-spacy.md#p6-blank-pipeline-with-pyrush-and-context-python-312-spacy-3818-mantis-compare-p6-environment).

## Working with the output

In group mode each matching concept gets its own span. To inspect an ambiguous phrase, select its offsets from `doc.spans`. Filtering by the string alone would combine repeated mentions at different locations. The example below uses the repository's synthetic RRF fixture built as `terms.mantis` above.

```python
import spacy

nlp = spacy.blank("en")
nlp.add_pipe("mantis_extractor", config={"sources": {"terms": {"index": "terms.mantis"}}})
doc = nlp("amber spindle")
spans = doc.spans["medspacy_spans"]
for span in spans:
    if (span.start_char, span.end_char) == (0, len(doc.text)):
        print(span._.qualified_id, span._.similarity, span._.categories, span._.preferred)
```

```text
terms:C9000002 1.0 ('T902', 'T920') True
terms:C9000001 1.0 ('T901', 'T920') False
```

`span._.concept_id` repeats the label and `span._.term` gives the matched vocabulary term. Source-specific group names are optional. Each span retains its own values even in a single shared group.

To save these attributes with the document, include user data in the `DocBin`. In a fresh process, first load or create the Mantis Extractor component so its span getters are registered. This example continues with the `nlp` and `doc` above.

```python
from spacy.tokens import DocBin

data = DocBin(docs=[doc], store_user_data=True).to_bytes()
(restored,) = DocBin().from_bytes(data).get_docs(nlp.vocab)
for span in restored.spans["medspacy_spans"]:
    print(span.label_, span._.source, span._.semtypes)
```

```text
C9000002 terms ('T902', 'T920')
C9000001 terms ('T901', 'T920')
```

`Doc.to_bytes()` also preserves these match values by default. When extracting a subdocument with `Span.as_doc()`, pass `copy_user_data=True` to carry the stored values to their new offsets.
