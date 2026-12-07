# MedMentions download and parser

[MedMentions](https://github.com/chanzuckerberg/MedMentions) (CC0) is the public evaluation corpus chosen in D6. This folder holds the pinned download step and a parser for its PubTator files. Nothing here is shipped, and only `fetch.py` touches the network (R12.1).

## Fetch

```console
python tools/medmentions/fetch.py
```

Standard library only, Python 3.11 or later. The script downloads nine files from commit `14578232bb6cdf290fea9dd7fee60a3e01ee6fd5` (the archived repository's last commit, 2021-11-09) into `tools/medmentions/data/`, which git ignores. It checks every file's size and SHA-256 against [sources.json](sources.json). Then it unpacks the two `corpus_pubtator.txt.gz` files and checks the unpacked hashes too. Files that are already present and correct are not downloaded again. `--verify-only` checks the files without using the network.

The hashes in `sources.json` were computed locally on 2026-12-07. Each downloaded file also matched the git blob SHA-1 that GitHub reports for that path at the pinned commit.

| File | What it is |
|---|---|
| `full/data/corpus_pubtator.txt.gz` | 4,392 titles and abstracts, 352,496 mentions |
| `st21pv/data/corpus_pubtator.txt.gz` | The same documents, 203,282 mentions in 21 semantic types |
| `full/data/corpus_pubtator_pmids_{all,trng,dev,test}.txt` | Document IDs of the official splits |
| `README.md`, `full/ReadMe.md`, `st21pv/ReadMe.md` | Upstream documentation and license |

## Parse

```python
from pubtator import read  # with tools/medmentions on sys.path

docs = read(Path("tools/medmentions/data/st21pv/data/corpus_pubtator.txt"))
docs[0].pmid, docs[0].text, docs[0].mentions[0]  # Mention(start, end, text, types, cui)
```

The document text is the title and the abstract joined by one space, as MedMentions defines it. Mention offsets are Python string indices into that text. The parser checks every mention's text against its offsets. Errors name the line number but never the line's text. Both files parse with no errors.

## Tests

```console
uv run pytest tools/medmentions
```

The tests use [tests/sample_pubtator.txt](tests/sample_pubtator.txt), a hand-written file with made-up text, made-up concept IDs (`C9000001`–`C9000004`) and made-up type codes.
