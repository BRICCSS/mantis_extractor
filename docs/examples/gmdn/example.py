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
