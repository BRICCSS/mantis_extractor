# Recorded output of the several sources worked example (X8)

What [docs/examples/several-sources/](../../../../docs/examples/several-sources/README.md) prints on `cities500.txt` as downloaded on 2026-12-22, through `match --config` and through `example.py`. Written by `examples.py --write`, and checked against a rerun by `examples.py`; don't edit by hand. The same content is in [several-sources.jsonl](several-sources.jsonl).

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

`several-sources/extractor.toml`:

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

SHA-256 of every example file the runs use, of its text with LF line endings (as in the repository, so the same on every checkout):

- `several-sources/extractor.toml`: `a131cc612b1fb297b2216ed2d1390107eddb364fec25546b7c2d926d9f7c85ee`
- `several-sources/example.py`: `0767517c46dc9b275939a73585bb09e960f2240d9511c467e02391d09a90143e`
- `several-sources/local_terms.csv`: `893ab1a1374d433657011514cad606fd5a326ef77c49de9ff51d394db44272f3`
- `several-sources/local_terms.toml`: `29915015286c8e52bc42713ee6ad7c48f95f40538011d62e872faa684126860d`
- `geonames/geonames.toml`: `bf645a9737020f96c054e47123f69a47354a302014b3a84d8164675e68092523`

The text, the one line of `texts/events.txt` for `match --config` and the default sentence of `example.py`:

```text
The Lyon River Lights Festival opens tonight at the Copper Lane Training Center in Lyon.
```

## What the output shows

- **Default:** the local list finds "Lyon River Lights Festival" exactly, and "Copper Lane Training Center" at its threshold of 0.8 although the list spells it "Centre". GeoNames finds "Lyon" twice, once inside the festival's name, and "Center", the name of six places in the United States. Each source resolves its own overlaps.
- **With `cross_source = "source_order"`:** the local list, listed first, wins wherever two matches overlap, so the "Lyon" and the "Center" inside the local terms are dropped and only the last "Lyon" stays from GeoNames.
- The CLI and example.py print the same matches in the same order.

GeoNames changes every day. A newer download of `cities500.txt` can give other IDs and other places, so a reader's output can differ from the output here.

## Runs

### `several-sources-default-cli`

```console
mantis-extractor match --config extractor.toml --input texts
```

The example's files as committed.

Output, 10 lines:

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

### `several-sources-source-order-cli`

```console
mantis-extractor match --config extractor.toml --input texts
```

In a copy of the example's folder, with one line changed:

```diff
--- a/extractor.toml
+++ b/extractor.toml
@@ -0,0 +1 @@
+cross_source = "source_order"
```

Output, 3 lines:

```json
{"file":"events.txt","group":0,"start":4,"end":30,"text":"Lyon River Lights Festival","term":"Lyon River Lights Festival","concept_id":"C9000003","source":"local","qualified_id":"local:C9000003","similarity":1.0,"preferred":true,"categories":["event"]}
{"file":"events.txt","group":1,"start":52,"end":79,"text":"Copper Lane Training Center","term":"Copper Lane Training Centre","concept_id":"C9000007","source":"local","qualified_id":"local:C9000007","similarity":0.8518518518518519,"preferred":true,"categories":["facility"]}
{"file":"events.txt","group":2,"start":83,"end":87,"text":"Lyon","term":"Lyon","concept_id":"2996944","source":"geonames","qualified_id":"geonames:2996944","similarity":1.0,"preferred":true,"categories":["FR","P","code:PPLA"]}
```

### `several-sources-default-python`

```console
python example.py
```

The example's files as committed.

Output, 10 lines:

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

### `several-sources-source-order-python`

```console
python example.py
```

In a copy of the example's folder, with one line changed:

```diff
--- a/example.py
+++ b/example.py
@@ -19 +19 @@
-extractor = Extractor([Source(local, threshold=0.8), Source(places, threshold=1.0)])
+extractor = Extractor([Source(local, threshold=0.8), Source(places, threshold=1.0)], cross_source="source_order")
```

Output, 3 lines:

```text
local local:C9000003 Lyon River Lights Festival event
local local:C9000007 Copper Lane Training Center facility
geonames geonames:2996944 Lyon FR, P, code:PPLA
```

Contains data from GeoNames (https://www.geonames.org), licensed under CC BY 4.0.
