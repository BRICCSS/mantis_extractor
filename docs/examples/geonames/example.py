"""Build a GeoNames index from the mapping, open it and match one sentence.

Keep this script next to geonames.toml and cities500.txt.
"""

import sys
from pathlib import Path

from speed_metal_oxide import Extractor, Source, Vocabulary, build_index_from_mapping

here = Path(__file__).resolve().parent
build_index_from_mapping(here / "geonames.toml", here / "geonames.smo", source_name="geonames")

places = Vocabulary.open(here / "geonames.smo")
extractor = Extractor([Source(places, threshold=0.8)])
sentence = sys.argv[1] if len(sys.argv) > 1 else "The train arrived in Paris."
for group in extractor.match(sentence):
    for match in group:
        print(match.qualified_id, match.text, ", ".join(match.categories))
