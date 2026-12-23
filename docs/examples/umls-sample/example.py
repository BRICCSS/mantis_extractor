"""Build an index from the cleaned UMLS sample, open it and match one sentence.

Run prepare_sample.py first, so that sample/MRCONSO.RRF and sample/MRSTY.RRF exist next to
this script.
"""

import sys
from pathlib import Path

from mantis_extractor import Matcher, build_index

here = Path(__file__).resolve().parent
build_index(
    here / "sample/MRCONSO.RRF",
    here / "sample/MRSTY.RRF",
    here / "umls_sample.mantis",
    lowercase=True,
    source_name="umls_sample",
)

matcher = Matcher.open(here / "umls_sample.mantis")
default = "Decreased dipalmitoyllecithin content found in lung specimens"
sentence = sys.argv[1] if len(sys.argv) > 1 else default
for group in matcher.match(sentence):
    for match in group:
        print(match.concept_id, match.text, match.similarity, ", ".join(match.semtypes))
