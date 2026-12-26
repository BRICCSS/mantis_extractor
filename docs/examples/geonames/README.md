# Worked example: GeoNames place names

This example builds a vocabulary of place names from [GeoNames](https://www.geonames.org) and matches it in text from the command line, from a config file and from Python. It shows the one way Mantis Extractor reads any vocabulary: you describe your delimited text files in a **mapping file**, and the same reader handles every source. Nothing here is specific to GeoNames, so use it as a template for your own files.

The files in this folder:

| File | What it is |
|---|---|
| `geonames.toml` | The mapping: which file to read and what its columns mean. |
| `extractor.toml` | A `match --config` file with one source built from the mapping. |
| `example.py` | The same in Python. |
| `keep_population.py` | A short script for a filter that a mapping can't express. |

## 1. Download the data

Download `cities500.zip` from <https://download.geonames.org/export/dump/> and unzip it into this folder. It holds `cities500.txt`: every place with a population of 500 or more, about 240,000 rows. The same mapping reads the larger tables, such as `allCountries.txt`, if you change `path`. Step 5 says what building each one costs.

Mantis Extractor never downloads anything itself.

## 2. Look at the columns

`cities500.txt` is UTF-8 text with one place per line, 19 fields separated by tabs and no header line. Columns count from 0:

| Column | Field | Example |
|---|---|---|
| 0 | geonameid | `2988507` |
| 1 | name | `Paris` |
| 2 | asciiname | `Paris` |
| 3 | alternatenames | `Baariis,Bahliz,...` |
| 4, 5 | latitude, longitude | `48.85341`, `2.3488` |
| 6 | feature class | `P` |
| 7 | feature code | `PPLC` |
| 8 | country code | `FR` |
| 9–13 | other country and admin codes | |
| 14 | population | `2138551` |
| 15–18 | elevation, dem, timezone, modification date | |

## 3. Write the mapping

`geonames.toml`:

```toml
# GeoNames main table (cities500.txt, allCountries.txt, ...), unzipped.
# Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.

[[file]]
path = "cities500.txt"
delimiter = "\t"
header = false
quoting = false             # names can contain a literal "
columns = 19
id = 0                      # geonameid
terms = [
  { column = 1, preferred = true },   # name
  { column = 2 },                     # asciiname
]
categories = [
  6,                                  # feature class: P, A, ...
  { column = 7, prefix = "code:" },   # feature code: code:PPLC, code:ADM1, ...
  8,                                  # country code: FR, US, ...
]
keep_if = [
  { column = 6, in = ["P", "A"] },    # populated places and administrative areas
]
```

What each part does:

- **`delimiter`, `header` and `quoting`** must always be given. They have no defaults, because guessing them wrong reads a file silently wrong.
- **Quoting is off** because GeoNames doesn't quote fields, and some names contain a literal `"`. With quoting on, that `"` would start a quoted field and swallow the tabs after it.
- **`columns = 19`** makes a row with any other number of fields an error, reported by file and line.
- **`id`** is the concept ID of each row. Rows with the same ID add to the same concept.
- **`terms`** are the names to match. `name` is the preferred term; `asciiname` is a second term, so "Zelbrook" in text finds "Zélbrook".
- **`categories`** are what `accepted_categories` filters on. The feature code gets a fixed prefix because codes and country codes share values: `MT` is a mountain and also Malta, and `CH` is a church and also Switzerland. With the prefix, `accepted_categories = ["code:PPLC"]` keeps capitals and `["MT"]` keeps places in Malta. A fixed prefix is the only change a mapping can make to a value.
- **`keep_if`** keeps only populated places (`P`) and administrative areas (`A`). Each test compares a column with fixed values: `equals`, `in`, `not_in` or `empty`.

To keep only those places in France and Canada, add `{ column = 8, in = ["FR", "CA"] },` as a second entry in the same `keep_if` array. A row must pass both filters.

Paths in a mapping are relative to the mapping file's folder.

## 4. Filter by population with your own script

A mapping uses values as they are. It can't compare numbers, so "places with at least 1,000 people" is not something it can express. When you need a filter like that, write a short script that writes a new file, and point the mapping at it. `keep_population.py` drops class `P` rows below a population and copies every other line unchanged:

```python
"""Drop GeoNames populated places (class P) below a population.

Usage: python keep_population.py INPUT OUTPUT MINIMUM

Class P rows whose population is below MINIMUM, or empty, are dropped. Every other line is
copied byte for byte. A mapping can only compare a column with fixed values, so a numeric
filter like this one is a short script of your own. Standard library only.
"""

import sys

FEATURE_CLASS = 6
POPULATION = 14


def keep(line: bytes, minimum: int) -> bool:
    fields = line.rstrip(b"\r\n").split(b"\t")
    if len(fields) <= POPULATION or fields[FEATURE_CLASS] != b"P":
        return True
    population = fields[POPULATION]
    return population.isdigit() and int(population) >= minimum


def main() -> None:
    source, target, minimum = sys.argv[1], sys.argv[2], int(sys.argv[3])
    with open(source, "rb") as rows, open(target, "wb") as out:
        for line in rows:
            if keep(line, minimum):
                out.write(line)


if __name__ == "__main__":
    main()
```

```
python keep_population.py cities500.txt cities1000.txt 1000
```

Then change `path` in `geonames.toml` to `"cities1000.txt"`. The rest of this walkthrough uses `cities500.txt`.

## 5. Build an index and match from the command line

Create a folder named `texts` and put a UTF-8 file named `trip.txt` in it with the sentence `The train arrived in Paris.`

```
mantis-extractor build --mapping geonames.toml --output geonames.mantis --source-name geonames
mantis-extractor match --index geonames.mantis --input texts --threshold 1.0
```

`match` writes one JSON line per match, with the GeoNames ID as `concept_id` and the categories, such as `["FR", "P", "code:PPLC"]`. For the output of `match --config` and of `example.py` on a few synthetic sentences, at thresholds 1.0 and 0.9, see [tools/geonames/results/examples/geonames.md](../../../tools/geonames/results/examples/geonames.md), recorded on `cities500.txt` downloaded on 2026-12-22 (SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`).

`match --mapping geonames.toml` builds the vocabulary in memory instead, for a quick try without an index file.

**What building costs:** `build --mapping` with this mapping, on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro (release build, GeoNames downloaded on 2026-12-22):

| File | `keep_if` | Places kept | Build | Peak memory | Index file |
|---|---|---:|---:|---:|---:|
| `cities500.txt` | this mapping's (P and A) | about 240,000 | 1.5 s | 0.2 GiB | 41 MiB |
| `allCountries.txt` | this mapping's (P and A) | 5.8 million | 56 s | 3.9 GiB | 696 MiB |
| `allCountries.txt` | none | 13.5 million | 3.5 minutes | 9.7 GiB | 1.9 GiB |

`cities500.txt` holds only classes P and A, so `keep_if` keeps every row of it and builds the same index as no filter. See the [full build results](../../../tools/geonames/results/benchmark.md#builds-r72).

**Matching throughput,** on the same machine. The `cities500.txt` index processed **1,552–1,828 documents per second** (1.89–2.91 MB/s of UTF-8 text) across three corpora at Jaccard 1.0. The documents averaged about 1,200–1,700 characters across those corpora. The Python benchmark used one thread and an already-open index after a warm-up pass on the machine above. For example, it matched 1,000 synthetic documents of 200 words each in 0.61 seconds. [GeoNames benchmark results](../../../tools/geonames/results/benchmark.md#matching-r54-r73)

**Settings for place names:** leave `--lowercase` and `--normalize-unicode` off. Place names are capitalized, and matching case keeps "Reading" the town apart from "reading" the word. Use threshold 1.0: exact matching suits place names, and the `asciiname` column already covers text written without accents. Threshold 0.8 also finds misspelled names, but it costs more. On `allCountries.txt`, matching at 0.8 is 1.5–2.2 times slower than at 1.0, and it matches ordinary words with place names that look like them: in clinical text, "spinal" matched the place "Espinal". Try 0.8 when your text misspells place names and you can check what it finds.

## 6. Match with a config file

`extractor.toml`:

```toml
# Match text against GeoNames places with `mantis-extractor match --config extractor.toml`.
# The vocabulary is built from the mapping each time the command runs.

[[source]]
name = "geonames"
type = "mapping"
mapping = "geonames.toml"   # relative to this file
threshold = 1.0
```

```
mantis-extractor match --config extractor.toml --input texts
```

Each JSON line also has `"source": "geonames"` and a `qualified_id` such as `geonames:2988507`. A config can list other sources next to this one, such as a UMLS index, and match them all in one pass.

**Keeping groups small:** a name matches every place that has it, and all of those places go into one group. A common name can put thousands of places in a group: with `allCountries.txt`, "San Jose" matched 3,173 places in one group. `accepted_categories` keeps only places that have at least one of the given categories. On the command line, this keeps only capitals:

```
mantis-extractor match --index geonames.mantis --input texts --threshold 1.0 --accepted-categories code:PPLC
```

In a config file, add the key to the source in `extractor.toml`:

```toml
accepted_categories = ["code:PPLC"]   # capitals; ["FR"] keeps places in France
```

To leave places out of the index itself, use a smaller file, such as `cities15000.txt` (places of more than 15,000 people, and capitals), or a `keep_if` in the mapping.

## 7. Match from Python

`example.py`:

```python
"""Build a GeoNames index from the mapping, open it and match one sentence.

Keep this script next to geonames.toml and cities500.txt.
"""

import sys
from pathlib import Path

from mantis_extractor import Extractor, Source, Vocabulary, build_index_from_mapping

here = Path(__file__).resolve().parent
build_index_from_mapping(here / "geonames.toml", here / "geonames.mantis", source_name="geonames")

places = Vocabulary.open(here / "geonames.mantis")
extractor = Extractor([Source(places, threshold=1.0)])
sentence = sys.argv[1] if len(sys.argv) > 1 else "The train arrived in Paris."
for group in extractor.match(sentence):
    for match in group:
        print(match.qualified_id, match.text, ", ".join(match.categories))
```

```
python example.py
```

The script matches the same Paris sentence. To try another, pass it as a quoted argument, for example `python example.py "We took the train to Lyon."`.

`Vocabulary.from_mapping("geonames.toml")` and `Matcher.from_mapping("geonames.toml")` build the vocabulary in memory instead.

## What a match means

A match means that the text contains a GeoNames name, and nothing more. Mantis Extractor doesn't decide whether the words refer to a place, or which of the places with that name is meant: every place with the name is matched.

Many GeoNames names are also common words, personal names or parts of eponyms. In clinical text, "The", "Most" and "Data" match places. So do "Lund", from the Lund and Browder burn chart, and "Kawasaki", mostly from Kawasaki disease.

Filtering and disambiguation are up to you: `accepted_categories`, a smaller file, a list of names to drop, or a later step in your own pipeline.

## Your own files

Any UTF-8 delimited text file can be read the same way: CSV, TSV, pipe-separated and others the Rust [`csv`](https://docs.rs/csv) crate reads, with or without a header line. With a header, columns can be named instead of numbered. A mapping can list several files, for example concepts in one and synonyms in another. Files in other encodings, compressed files and other formats need converting first, with a script of your own.

Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.
