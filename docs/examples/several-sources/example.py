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
