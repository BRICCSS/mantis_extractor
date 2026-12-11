"""Build a GeoNames index from the mapping, open it and match one sentence.

Keep this script next to geonames.toml and cities500.txt.
"""

from pathlib import Path

from speed_metal_oxide import Extractor, Source, Vocabulary, build_index_from_mapping

here = Path(__file__).resolve().parent
build_index_from_mapping(here / "geonames.toml", here / "geonames.smo", source_name="geonames")

places = Vocabulary.open(here / "geonames.smo")
extractor = Extractor([Source(places, threshold=0.8)])
for group in extractor.match("The ferry left Port Cinderwick for Zélbrook at dawn."):
    for match in group:
        print(match.qualified_id, match.text, ", ".join(match.categories))
