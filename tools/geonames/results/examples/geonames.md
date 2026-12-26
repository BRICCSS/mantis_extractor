# Recorded output of the GeoNames worked example (X8)

What [docs/examples/geonames/](../../../../docs/examples/geonames/README.md) prints on `cities500.txt` as downloaded on 2026-12-22, through `match --config` and through `example.py`. Written by `examples.py --write`, and checked against a rerun by `examples.py`; don't edit by hand. The same content is in [geonames.jsonl](geonames.jsonl).

## Provenance

- **Date:** 2026-12-26
- **Commit:** `64987e47b70ceb6b086dd70d11bfa9683d8ed96d`. Uncommitted changes: `crates/` no, `python/` no, `docs/examples/` yes, `tools/geonames/` yes.
- **Library code since `v0.1.0`:** files added or changed: `crates/core/tests/fixtures/synthetic/gmdnTerms.txt`, `python/mantis_extractor/samples/MRCONSO.RRF`, `python/mantis_extractor/samples/MRSTY.RRF`, `python/mantis_extractor/samples/README.md`, `python/mantis_extractor/samples/__init__.py`, `python/mantis_extractor/samples/umls_sample.mantis`, `python/mantis_extractor/samples/umls_sample.mantisdata`.
- **CLI:** `target/release/mantis-extractor.exe`, `mantis-extractor 0.1.0 (index format 0)`, SHA-256 `45ee914d89af72e225cf7caf95173077e3399391fb5570d658e557c48c99f35a` (`cargo build --release -p mantis-extractor-cli`)
- **Python extension:** `python/mantis_extractor/_core.pyd`, version 0.1.0, SHA-256 `ca92e71fbc8d3abb9c29e88522fe67b8202fe8e055311e34b8e8f5f376b6e472` (uv sync (maturin PEP 517 backend, release profile)); Python 3.13.5
- **Data:** `cities500.txt`, downloaded 2026-12-22, 41,898,511 bytes, SHA-256 `36b83a4ee85fd6d40bbdfeb2cd8d8ab7a31a615abd7f3e9d819869c925d23d16`, from `cities500.zip` with SHA-256 `455541efa7c0eeb829a28f44a4068288f1e4aa67786aaf1091ca798a1f4efd10`
- **Machine:** 12th Gen Intel(R) Core(TM) i9-12900K, 127.8 GiB RAM, Windows-11-10.0.26300-SP0
- **Written by:** `uv run python tools/geonames/examples.py --write` (`examples.py` SHA-256 `bc74b6e159e34e078014cd5c9977c842421907735cd13f76212b518341986359`)

## Inputs

`geonames/geonames.toml`:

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

`geonames/extractor.toml`:

```toml
# Match text against GeoNames places with `mantis-extractor match --config extractor.toml`.
# The vocabulary is built from the mapping each time the command runs.

[[source]]
name = "geonames"
type = "mapping"
mapping = "geonames.toml"   # relative to this file
threshold = 1.0
```

SHA-256 of every example file the runs use, of its text with LF line endings (as in the repository, so the same on every checkout):

- `geonames/geonames.toml`: `bf645a9737020f96c054e47123f69a47354a302014b3a84d8164675e68092523`
- `geonames/extractor.toml`: `47e63c3394f023451670e010762aee6ae8a261fd8aed5e09b8d03e2e236ce3c4`
- `geonames/example.py`: `0697de80c26d16b021e377c4b01db574d8796c57e59c67933076eb4b8e3fe0d8`

The text, the one line of `texts/places.txt` for `match --config` and the one argument of `python example.py`:

```text
Nice weather greeted us in Reykjavik. The next flight went to Philadelphia. A postcard came from Thiruvananthapuramm.
```

## What the output shows

- **An exact match:** "Reykjavik" matches one place, the capital of Iceland. GeoNames spells its name "Reykjavík"; the text matches the mapping's second term, the ASCII form, so the CLI line has `"preferred":false`.
- **A name shared by several places:** "Philadelphia" is the name of five places, in the United States and South Africa, and all five are in one group.
- **A common word that is also a place name:** "Nice", the first word of "Nice weather", matches the city in France and a place in the United States. A match only means that the text contains a place name; nothing decides whether it refers to a place (see the example's "What a match means").
- **A near match below 1.0:** "Thiruvananthapuramm", misspelled with a doubled last letter, matches Thiruvananthapuram only at 0.9; the CLI line gives its similarity. It is the one line the runs at 0.9 add.
- The CLI and example.py print the same matches in the same order.

GeoNames changes every day. A newer download of `cities500.txt` can give other IDs and other places, so a reader's output can differ from the output here.

## Runs

### `geonames-1.0-cli`

```console
mantis-extractor match --config extractor.toml --input texts
```

The example's files as committed.

Output, 8 lines:

```json
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"3362900","source":"geonames","qualified_id":"geonames:3362900","similarity":1.0,"preferred":true,"categories":["P","ZA","code:PPL"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4440906","source":"geonames","qualified_id":"geonames:4440906","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4560349","source":"geonames","qualified_id":"geonames:4560349","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4649014","source":"geonames","qualified_id":"geonames:4649014","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"5131095","source":"geonames","qualified_id":"geonames:5131095","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"places.txt","group":1,"start":27,"end":36,"text":"Reykjavik","term":"Reykjavik","concept_id":"3413829","source":"geonames","qualified_id":"geonames:3413829","similarity":1.0,"preferred":false,"categories":["IS","P","code:PPLC"]}
{"file":"places.txt","group":2,"start":0,"end":4,"text":"Nice","term":"Nice","concept_id":"2990440","source":"geonames","qualified_id":"geonames:2990440","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA2"]}
{"file":"places.txt","group":2,"start":0,"end":4,"text":"Nice","term":"Nice","concept_id":"5376959","source":"geonames","qualified_id":"geonames:5376959","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
```

### `geonames-0.9-cli`

```console
mantis-extractor match --config extractor.toml --input texts
```

In a copy of the example's folder, with one line changed:

```diff
--- a/extractor.toml
+++ b/extractor.toml
@@ -8 +8 @@
-threshold = 1.0
+threshold = 0.9
```

Output, 9 lines:

```json
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"3362900","source":"geonames","qualified_id":"geonames:3362900","similarity":1.0,"preferred":true,"categories":["P","ZA","code:PPL"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4440906","source":"geonames","qualified_id":"geonames:4440906","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4560349","source":"geonames","qualified_id":"geonames:4560349","similarity":1.0,"preferred":true,"categories":["P","US","code:PPLA2"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"4649014","source":"geonames","qualified_id":"geonames:4649014","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"places.txt","group":0,"start":62,"end":74,"text":"Philadelphia","term":"Philadelphia","concept_id":"5131095","source":"geonames","qualified_id":"geonames:5131095","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"places.txt","group":1,"start":27,"end":36,"text":"Reykjavik","term":"Reykjavik","concept_id":"3413829","source":"geonames","qualified_id":"geonames:3413829","similarity":1.0,"preferred":false,"categories":["IS","P","code:PPLC"]}
{"file":"places.txt","group":2,"start":0,"end":4,"text":"Nice","term":"Nice","concept_id":"2990440","source":"geonames","qualified_id":"geonames:2990440","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA2"]}
{"file":"places.txt","group":2,"start":0,"end":4,"text":"Nice","term":"Nice","concept_id":"5376959","source":"geonames","qualified_id":"geonames:5376959","similarity":1.0,"preferred":true,"categories":["P","US","code:PPL"]}
{"file":"places.txt","group":3,"start":97,"end":116,"text":"Thiruvananthapuramm","term":"Thiruvananthapuram","concept_id":"1254163","source":"geonames","qualified_id":"geonames:1254163","similarity":0.9411764705882353,"preferred":true,"categories":["IN","P","code:PPLA"]}
```

### `geonames-1.0-python`

```console
python example.py "Nice weather greeted us in Reykjavik. The next flight went to Philadelphia. A postcard came from Thiruvananthapuramm."
```

The example's files as committed.

Output, 8 lines:

```text
geonames:3362900 Philadelphia P, ZA, code:PPL
geonames:4440906 Philadelphia P, US, code:PPLA2
geonames:4560349 Philadelphia P, US, code:PPLA2
geonames:4649014 Philadelphia P, US, code:PPL
geonames:5131095 Philadelphia P, US, code:PPL
geonames:3413829 Reykjavik IS, P, code:PPLC
geonames:2990440 Nice FR, P, code:PPLA2
geonames:5376959 Nice P, US, code:PPL
```

### `geonames-0.9-python`

```console
python example.py "Nice weather greeted us in Reykjavik. The next flight went to Philadelphia. A postcard came from Thiruvananthapuramm."
```

In a copy of the example's folder, with one line changed:

```diff
--- a/example.py
+++ b/example.py
@@ -15 +15 @@
-extractor = Extractor([Source(places, threshold=1.0)])
+extractor = Extractor([Source(places, threshold=0.9)])
```

Output, 9 lines:

```text
geonames:3362900 Philadelphia P, ZA, code:PPL
geonames:4440906 Philadelphia P, US, code:PPLA2
geonames:4560349 Philadelphia P, US, code:PPLA2
geonames:4649014 Philadelphia P, US, code:PPL
geonames:5131095 Philadelphia P, US, code:PPL
geonames:3413829 Reykjavik IS, P, code:PPLC
geonames:2990440 Nice FR, P, code:PPLA2
geonames:5376959 Nice P, US, code:PPL
geonames:1254163 Thiruvananthapuramm IN, P, code:PPLA
```

Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.
