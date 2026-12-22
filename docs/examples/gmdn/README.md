# Worked example: GMDN medical device names

This example builds a vocabulary of generic medical device names and matches it in text from the command line, from a config file and from Python. The names come from the Global Medical Device Nomenclature (GMDN), as FDA's Global Unique Device Identification Database (GUDID) publishes them. Like the [GeoNames example](../geonames/README.md), it walks from a downloaded file to a mapping, a built index and a match. Nothing here is specific to GMDN beyond the mapping.

The files in this folder:

| File | What it is |
|---|---|
| `gmdn.toml` | The mapping: which file to read and what its columns mean. |
| `extractor.toml` | A `match --config` file with one source built from the mapping. |
| `example.py` | The same in Python. |

## 1. Download the data

Open the AccessGUDID download page, <https://accessgudid.nlm.nih.gov/download>, and under **Supplemental Downloads** follow **Delimited .TXT Files** (<https://accessgudid.nlm.nih.gov/download/delimited>). Download the latest full release, such as `AccessGUDID_Delimited_Full_Release_20261201.zip` (about 409 MB). It is a zip of pipe-delimited text files, published about monthly. Unzip it, and put `gmdnTerms.txt` in this folder. Read AccessGUDID's terms of use, <https://accessgudid.nlm.nih.gov/terms>, before you use the data. Mantis Extractor doesn't read compressed files, so the file must be unzipped first. This walkthrough's output comes from the release of 2026-12-01 (`AccessGUDID_Delimited_Full_Release_20261201`).

`gmdnTerms.txt` is large: 3.2 GB, with 5.4 million rows in that release. Mantis Extractor never downloads anything itself.

## 2. Look at the columns

`gmdnTerms.txt` is UTF-8 text with one row per device: 6 fields separated by `|`, and a header line naming them.

| Column | Field | Use in the mapping |
|---:|---|---|
| 0 | `PrimaryDI` | not used: the device's own identifier |
| 1 | `gmdnPTName` | the preferred term |
| 2 | `gmdnPTDefinition` | not used: a long definition |
| 3 | `gmdnCode` | the concept ID |
| 4 | `gmdnCodeStatus` | a category: `Active` or `Obsolete` |
| 5 | `implantable` | a category: `true`, or empty |

The first rows, with the definitions left out:

```text
PrimaryDI|gmdnPTName|gmdnPTDefinition|gmdnCode|gmdnCodeStatus|implantable
07630031760326|Dental appliance fabrication material, ceramic|...|16187|Active|
07630031760319|Dental appliance fabrication material, ceramic|...|16187|Active|
```

Every device of the same kind repeats its GMDN term, so one code can appear on hundreds of thousands of rows. The 2026-12-01 release has 13,720 distinct codes, each with exactly one name.

## 3. Write the mapping

`gmdn.toml`:

```toml
# GMDN preferred terms from GUDID: gmdnTerms.txt from AccessGUDID's Delimited Full Release,
# unzipped. One row per device; rows with the same gmdnCode add to one concept.
# GMDN terms are the property of the GMDN Agency (https://www.gmdnagency.org). GUDID publishes
# them through AccessGUDID (https://accessgudid.nlm.nih.gov), from NLM and FDA.

[[file]]
path = "gmdnTerms.txt"
delimiter = "|"
header = true               # PrimaryDI|gmdnPTName|gmdnPTDefinition|gmdnCode|gmdnCodeStatus|implantable
quoting = false             # definitions can contain a literal "
columns = 6
id = "gmdnCode"
terms = [
  { column = "gmdnPTName", preferred = true },
]
categories = [
  { column = "gmdnCodeStatus", prefix = "status:" },     # status:Active, status:Obsolete
  { column = "implantable", prefix = "implantable:" },   # implantable:true, or none if empty
]
required = ["gmdnPTName", "gmdnCode"]
```

What each part does:

- **`header = true`** lets the mapping name its columns, such as `"gmdnCode"`, instead of numbering them.
- **Quoting is off** because GUDID doesn't quote fields, and about 95,000 definitions contain a literal `"`. With quoting on, that `"` would start a quoted field and swallow the `|` after it.
- **`columns = 6`** makes a row with any other number of fields an error, reported by file and line.
- **`id = "gmdnCode"`**: rows with the same ID add to the same concept. So 5.4 million device rows become 13,720 concepts, one per GMDN code, each with its one name.
- **`categories`** get fixed prefixes, so the values say what they are: `status:Active`, `status:Obsolete` and `implantable:true`. An empty value adds no category, so a device that isn't marked implantable has no `implantable:` category. Obsolete codes are kept. To match only active codes, use `accepted_categories = ["status:Active"]`, or add `keep_if = [{ column = "gmdnCodeStatus", equals = "Active" }]` to the mapping.
- **`required`** makes a row with an empty name or code an error, instead of skipping it silently.

Paths in a mapping are relative to the mapping file's folder.

## 4. Build an index and match from the command line

Create a folder named `texts` and put a UTF-8 file named `discharge.txt` in it with the sentence `The patient went home with an incentive spirometer, a pulse oximeter, two gastrostomy tubes, an electric breast pump and a PICC line.` The sentence was written for this example.

```console
mantis-extractor build --mapping gmdn.toml --output gmdn.mantis --source-name gmdn --lowercase
mantis-extractor match --index gmdn.mantis --input texts
```

`--lowercase` matters here. GMDN names are capitalized ("Incentive spirometer"), and clinical text mostly isn't. `match` uses the library's default threshold, Jaccard 0.9, because no `--threshold` is given. It writes one JSON line per match, with the GMDN code as `concept_id`:

```json
{"file":"discharge.txt","group":0,"start":30,"end":50,"text":"incentive spirometer","term":"incentive spirometer","concept_id":"31266","similarity":1.0,"preferred":true,"categories":["status:Active"]}
{"file":"discharge.txt","group":1,"start":54,"end":68,"text":"pulse oximeter","term":"pulse oximeter","concept_id":"45607","similarity":1.0,"preferred":true,"categories":["status:Active"]}
{"file":"discharge.txt","group":2,"start":74,"end":91,"text":"gastrostomy tubes","term":"gastrostomy tube","concept_id":"35419","similarity":0.9333333333333333,"preferred":true,"categories":["implantable:true","status:Active"]}
```

"gastrostomy tubes" matches "Gastrostomy tube" at 0.93, an approximate match that exact matching would miss. "electric breast pump" and "PICC line" find nothing; section 7 says why.

**What building costs:** `build --mapping` with this mapping on the whole 2026-12-01 file took **6.5 seconds**, with a peak of about **31 MiB** of private memory, and wrote an index of **8.9 MiB**. That is a release build, on a desktop with an Intel i9-12900K and 128 GB of RAM, running Windows 11 Pro. The file is read one row at a time, so memory stays small however many rows it has.

## 5. Match with a config file

`extractor.toml`:

```toml
# Match text against GMDN device names with `mantis-extractor match --config extractor.toml`.
# The vocabulary is built from the mapping each time the command runs. No threshold is set,
# so the library's default applies.

[[source]]
name = "gmdn"
type = "mapping"
mapping = "gmdn.toml"       # relative to this file
lowercase = true            # GMDN names are capitalized; text often isn't
```

```console
mantis-extractor match --config extractor.toml --input texts
```

Each JSON line also has `"source": "gmdn"` and a `qualified_id` such as `gmdn:31266`. A config can list other sources next to this one, and match them all in one pass; see the [several-sources example](../several-sources/README.md).

## 6. Match from Python

`example.py`:

```python
"""Build a GMDN index from the mapping, open it and match one sentence.

Keep this script next to gmdn.toml and gmdnTerms.txt.
"""

import sys
from pathlib import Path

from mantis_extractor import Extractor, Source, Vocabulary, build_index_from_mapping

here = Path(__file__).resolve().parent
build_index_from_mapping(
    here / "gmdn.toml", here / "gmdn.mantis", lowercase=True, source_name="gmdn"
)

devices = Vocabulary.open(here / "gmdn.mantis")
extractor = Extractor([Source(devices)])  # the library's default threshold
default = (
    "The patient went home with an incentive spirometer, a pulse oximeter, "
    "two gastrostomy tubes, an electric breast pump and a PICC line."
)
sentence = sys.argv[1] if len(sys.argv) > 1 else default
for group in extractor.match(sentence):
    for match in group:
        print(
            match.qualified_id,
            f"{match.text!r} -> {match.term!r}",
            f"{match.similarity:.2f}",
            ", ".join(match.categories),
        )
```

```console
python example.py
```

It prints each match's ID, the text, the GMDN name it matched (lowercased, as the index stores it), the similarity and the categories:

```text
gmdn:31266 'incentive spirometer' -> 'incentive spirometer' 1.00 status:Active
gmdn:45607 'pulse oximeter' -> 'pulse oximeter' 1.00 status:Active
gmdn:35419 'gastrostomy tubes' -> 'gastrostomy tube' 0.93 implantable:true, status:Active
```

To try another sentence, pass it as a quoted argument, for example `python example.py "An aneurysm clip was seen."`.

## 7. What a match means, and what the mapping can't do

A match means that the text holds something close to a GMDN preferred name. GMDN names are catalog names, not the words clinicians write, so much of what a note says about devices doesn't match:

- **Shorthand and synonyms:** "PICC line", "G-tube", "Foley", "VP shunt", and a plain "pacemaker". The GMDN names closest to the last are "Single-chamber implantable pacemaker, rate-responsive" and the like, which are too long for a short mention to come near.
- **Names with commas,** which are about half of all GMDN names: "Breast pump, electric", "Polymeric ureteral stent, short-term". By default a candidate span stops at a comma (the `stop_at_invalid_middle` rule), so text never matches a name that has one, even when written the same way. "electric breast pump", with the words in another order, is too far from the name at 0.9 anyway.
- **Long names:** a candidate span is at most `window` tokens long, 5 by default, and about 4 in 10 GMDN names have more than 5 words ("Cardiac resynchronization therapy implantable pacemaker"). Such a name can't be matched whole unless you raise `window`, which makes matching slower.
- **Small spelling differences** can be enough: "peripherally inserted central venous catheter" scores 0.87 against GMDN's "Peripherally-inserted central venous catheter", just under 0.9.

What the default threshold does find are plurals and other small differences, such as "gastrostomy tubes" and "aneurysm clips".

To match more, add the forms you need before you build. A mapping uses values as they are, so the way to do this is a short script of your own that writes a new file: one with the comma qualifiers dropped ("Breast pump"), or moved to the front ("electric breast pump"), or with abbreviations added as more terms for the same code. Then point the mapping at that file.

Mantis Extractor doesn't decide what a match refers to. Some GMDN names are also everyday phrases, so check what it finds in your own text.

## Attribution

GMDN® is a registered trademark of the GMDN Agency (https://www.gmdnagency.org), which owns the copyright and database rights in GMDN terms. They are published in GUDID, through AccessGUDID (https://accessgudid.nlm.nih.gov), by the U.S. National Library of Medicine (NLM) and the U.S. Food and Drug Administration, under licence from the GMDN Agency. This example uses publicly available data from NLM; NLM is not responsible for it. See AccessGUDID's terms of use (https://accessgudid.nlm.nih.gov/terms) and the GMDN Agency's copyright notice (https://www.gmdnagency.org/copyright/).
