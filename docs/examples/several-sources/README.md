# Worked example: several sources in one pass

This example matches text against two vocabularies at once: GeoNames place names and a small list of terms that an organization keeps for itself. One extractor holds both sources, and every match says which source it came from. Most users who need several sources do exactly this: they add a list of their own to a public vocabulary.

It builds on the [GeoNames example](../geonames/README.md), which explains the GeoNames file and its mapping. This example reuses that mapping unchanged.

The files in this folder:

| File | What it is |
|---|---|
| `local_terms.csv` | The local term list: made-up event and facility names with synthetic IDs. |
| `local_terms.toml` | Its mapping. |
| `extractor.toml` | A `match --config` file with two sources: the local list and GeoNames. |
| `example.py` | The same in Python. |

The GeoNames mapping, `geonames.toml`, stays in the GeoNames example's folder, `../geonames/`. `extractor.toml` and `example.py` point at it there.

## 1. Download the data

Download `cities500.zip` from <https://download.geonames.org/export/dump/> and unzip it into the GeoNames example's folder, `../geonames/`, next to `geonames.toml`. If you've already followed the GeoNames example, it's there. See [its steps 1 and 2](../geonames/README.md#1-download-the-data) for what the file holds.

Mantis Extractor never downloads anything itself.

## 2. The local list and its mapping

`local_terms.csv`:

```csv
id,term,synonym,category
C9000001,Harbour Lantern Festival,Lantern Festival,event
C9000002,Northgate Research Annex,North Annex,facility
C9000003,Lyon River Lights Festival,River Lights,event
C9000004,Amber Haven Book Fair,,event
C9000005,"Riverside Hall, East Wing",East Wing,facility
C9000006,Spring Volunteer Day,,event
C9000007,Copper Lane Training Centre,,facility
C9000008,Midsummer Rowing Regatta,Rowing Regatta,event
C9000009,Autumn Lecture Series,,event
C9000010,Glasshouse Seminar Room,,facility
C9000011,Winter Light Market,Light Market,event
C9000012,Old Quarry Visitor Centre,Quarry Centre,facility
```

One row per concept: an ID, a preferred term, an optional synonym and a category. The terms and IDs are made up for this example.

`local_terms.toml`:

```toml
# A local term list: event and facility names one organization keeps for itself.
# Made-up terms with synthetic IDs (C9000001 onward).

[[file]]
path = "local_terms.csv"
delimiter = ","
header = true               # the first row names the columns
quoting = true              # "..." quotes a field, as in CSV, so a term can hold a comma
columns = 4
id = "id"
terms = [
  { column = "term", preferred = true },
  { column = "synonym" },               # may be empty
]
categories = ["category"]               # event or facility
required = ["term"]                     # a row with no term is an error
```

What differs from GeoNames' mapping, and why:

- **Commas and a header row.** This is the shape a spreadsheet exports. With `header = true`, the columns are named (`"id"`, `"term"`) instead of numbered, so the mapping still reads correctly if someone adds a column.
- **Quoting is on,** because CSV quotes a field that holds a comma, such as `"Riverside Hall, East Wing"`. GeoNames turns it off because its names can hold a literal `"`.
- **An empty synonym is skipped.** Rows without one add only the preferred term.
- **`required = ["term"]`** makes a row with no preferred term an error, reported by file and line, instead of a concept with nothing to match.
- **No `keep_if`:** every row is kept.

## 3. One config, two sources

`extractor.toml`:

```toml
# Match text against two sources in one pass with
# `mantis-extractor match --config extractor.toml`.
# Both vocabularies are built from their mappings each time the command runs.

[[source]]
name = "local"
type = "mapping"
mapping = "local_terms.toml"            # relative to this file
threshold = 0.8                         # also finds misspelled names

[[source]]
name = "geonames"
type = "mapping"
mapping = "../geonames/geonames.toml"   # the GeoNames example's mapping, unchanged
threshold = 1.0
```

- **Each `[[source]]` has a `name`,** which every match from it carries. A source built from a mapping must be named.
- **Each source has its own settings.** The local list uses threshold 0.8, so a misspelled or differently spelled name still matches. GeoNames uses 1.0, as its example recommends for place names. `window`, `min_match_length`, `overlapping_criteria` and `accepted_categories` are per source too.
- **`stopwords` and `cross_source` are settings of the extractor,** shared by every source. They go at the top of the file, before the first `[[source]]`. Section 6 uses `cross_source`.

## 4. Match from the command line

Create a folder named `texts` and put a UTF-8 file named `events.txt` in it with the sentence `The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon.`

```console
mantis-extractor match --config extractor.toml --input texts
```

The output on `cities500.txt` (downloaded on 2026-12-22, SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`), one JSON line per match, as recorded in [tools/geonames/results/examples/several-sources.md](../../../tools/geonames/results/examples/several-sources.md):

```json
{"file":"events.txt","group":0,"start":4,"end":30,"text":"Lyon River Lights Festival","term":"Lyon River Lights Festival","concept_id":"C9000003","source":"local","qualified_id":"local:C9000003","similarity":1.0,"preferred":true,"categories":["event"]}
{"file":"events.txt","group":1,"start":52,"end":79,"text":"Copper Lane Training Center","term":"Copper Lane Training Centre","concept_id":"C9000007","source":"local","qualified_id":"local:C9000007","similarity":0.8518518518518519,"preferred":true,"categories":["facility"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"4380695","source":"geonames","qualified_id":"geonames:4380695","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"4679987","source":"geonames","qualified_id":"geonames:4679987","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"4679988","source":"geonames","qualified_id":"geonames:4679988","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"5065392","source":"geonames","qualified_id":"geonames:5065392","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"5416565","source":"geonames","qualified_id":"geonames:5416565","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"events.txt","group":2,"start":73,"end":79,"text":"Center","term":"Center","concept_id":"5688397","source":"geonames","qualified_id":"geonames:5688397","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"events.txt","group":3,"start":4,"end":8,"text":"Lyon","term":"Lyon","concept_id":"2996944","source":"geonames","qualified_id":"geonames:2996944","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA"]}
{"file":"events.txt","group":4,"start":83,"end":87,"text":"Lyon","term":"Lyon","concept_id":"2996944","source":"geonames","qualified_id":"geonames:2996944","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA"]}
```

The local list found "Lyon River Lights Festival" exactly, and "Copper Lane Training Center" at similarity 0.85, although the list spells it "Centre". GeoNames found "Lyon" twice. It also found "Center", which is the name of six places in the United States: a match only means that the text contains a place name (see [what a match means](../geonames/README.md#what-a-match-means)).

The local list's matches come first, then GeoNames': each source's matches in that source's own order, the sources in the order the config lists them.

**Building the indexes once.** The config above builds both vocabularies in memory every time it runs. To build each one once into an index file:

```console
mantis-extractor build --mapping local_terms.toml --output local.mantis --source-name local
mantis-extractor build --mapping ../geonames/geonames.toml --output geonames.mantis --source-name geonames
```

Then, in `extractor.toml`, replace each source's `type = "mapping"` and `mapping = ...` with `type = "index"` and `path = "local.mantis"` (or `"geonames.mantis"`). The other keys stay as they are.

## 5. Match from Python

`example.py`:

```python
"""Build an index for each source, open both and match one sentence against them together.

Keep this script next to local_terms.toml and local_terms.csv, with the GeoNames example's
folder (geonames.toml and cities500.txt) beside this one, as in the repository.
"""

import sys
from pathlib import Path

from mantis_extractor import Extractor, Source, Vocabulary, build_index_from_mapping

here = Path(__file__).resolve().parent
geonames = here.parent / "geonames" / "geonames.toml"
build_index_from_mapping(here / "local_terms.toml", here / "local.mantis", source_name="local")
build_index_from_mapping(geonames, here / "geonames.mantis", source_name="geonames")

local = Vocabulary.open(here / "local.mantis")
places = Vocabulary.open(here / "geonames.mantis")
extractor = Extractor([Source(local, threshold=0.8), Source(places, threshold=1.0)])
default = "The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon."
sentence = sys.argv[1] if len(sys.argv) > 1 else default
for group in extractor.match(sentence):
    for match in group:
        print(match.source, match.qualified_id, match.text, ", ".join(match.categories))
```

```console
python example.py
```

It prints each match's source, `qualified_id`, text and categories. On `cities500.txt`:

```text
local local:C9000003 Lyon River Lights Festival event
local local:C9000007 Copper Lane Training Center facility
geonames geonames:4380695 Center P, US, code:PPL
geonames geonames:4679987 Center P, US, code:PPL
geonames geonames:4679988 Center P, US, code:PPLA2
geonames geonames:5065392 Center P, US, code:PPLA2
geonames geonames:5416565 Center P, US, code:PPL
geonames geonames:5688397 Center P, US, code:PPLA2
geonames geonames:2996944 Lyon FR, P, code:PPLA
geonames geonames:2996944 Lyon FR, P, code:PPLA
```

These are the same matches as the command line's. Each `Source` takes its vocabulary and its own settings, and its name comes from the index (`source_name=` when it was built), or from `Source(vocabulary, "name")`. To try another sentence, pass it as a quoted argument: `python example.py "We met at the Glasshouse Seminar Room in Lyon."`.

## 6. Telling the sources apart

- **`source`** names the source a match comes from: `local` or `geonames`.
- **`qualified_id`** is `source:concept_id`, such as `local:C9000003` or `geonames:2996944`. It stays unique even when two sources use the same concept ID, so use it as the key when you store matches from several sources.
- **Group numbers** run across all sources within one input file: the local list's groups are 0 and 1 above, and GeoNames' continue from 2.
- **Categories belong to their source.** The local list's are `event` and `facility`; GeoNames' are feature classes, feature codes and country codes. `accepted_categories` is set per source, so `accepted_categories = ["event"]` on the local source keeps only events and leaves GeoNames alone.

## 7. When sources overlap

By default, each source resolves its own overlapping matches, as if it were matched alone, and the results are put together. So when a local term contains a place name, both are reported: "Lyon River Lights Festival" from the local list, and "Lyon" at the same position from GeoNames (group 3 above).

`cross_source` resolves overlaps across sources instead. Add this line at the top of `extractor.toml`, before the first `[[source]]`:

```toml
cross_source = "source_order"
```

The same command then gives:

```json
{"file":"events.txt","group":0,"start":4,"end":30,"text":"Lyon River Lights Festival","term":"Lyon River Lights Festival","concept_id":"C9000003","source":"local","qualified_id":"local:C9000003","similarity":1.0,"preferred":true,"categories":["event"]}
{"file":"events.txt","group":1,"start":52,"end":79,"text":"Copper Lane Training Center","term":"Copper Lane Training Centre","concept_id":"C9000007","source":"local","qualified_id":"local:C9000007","similarity":0.8518518518518519,"preferred":true,"categories":["facility"]}
{"file":"events.txt","group":2,"start":83,"end":87,"text":"Lyon","term":"Lyon","concept_id":"2996944","source":"geonames","qualified_id":"geonames:2996944","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA"]}
```

`source_order` keeps the earlier source's match wherever two overlap, so the local list, listed first, wins: "Lyon" inside the festival's name and "Center" inside the training centre's name are dropped, and the "Lyon" at the end of the sentence, which overlaps nothing, stays. In Python, pass `cross_source="source_order"` to `Extractor`.

The other modes rank overlapping matches differently: `score` keeps the most similar (every source must then use the same similarity measure), and `length` keeps the longest.

## 8. One pass or several

The alternative to one extractor is a separate pass per source, each with its own `Matcher` or one-source config. One pass shares the work that doesn't depend on the vocabulary: the text is tokenized and its candidate spans are generated once, and there is one call per document. It doesn't share the rest: each source still looks up every span in its own index and scores its own candidates, so the work done per source dominates either way.

The saving is therefore small. Measured with four synthetic sources, one extractor took 4–5% less time than four separate matchers, in Rust and in Python ([M5's notes](../../notes/M5-several-sources.md)). That measurement used synthetic vocabularies, not these two sources. The main reasons to use one pass are simpler code and output, and the cross-source modes above.

Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.
