"""Match one sentence in a spaCy pipeline, with the index that example.py built.

Needs the spaCy extra: pip install "mantis-extractor[spacy]".
"""

import sys
from pathlib import Path

import spacy

here = Path(__file__).resolve().parent
nlp = spacy.blank("en")
nlp.add_pipe(
    "mantis_extractor",
    config={
        "sources": {"umls_sample": {"index": str(here / "umls_sample.mantis")}},
        "result_type": "ents",
    },
)

default = "Decreased dipalmitoyllecithin content found in lung specimens"
doc = nlp(sys.argv[1] if len(sys.argv) > 1 else default)
for ent in doc.ents:
    print(ent.label_, ent.text, ent._.similarity, ", ".join(ent._.semtypes))
