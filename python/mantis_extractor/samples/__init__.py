"""Sample data shipped with the package: NLM's UMLS training sample (see README.md here).

The sample holds 5 concepts, all chemicals or enzymes. It shows that the software works and
nothing more: ordinary clinical text matches almost nothing in it. Nothing loads it unless one
of these functions is called and its path passed on, so a missing index setting stays an error.

    from mantis_extractor import Matcher, samples

    matcher = Matcher.open(samples.umls_index())
"""

from pathlib import Path

__all__ = ["umls_index", "umls_rrf"]

_HERE = Path(__file__).resolve().parent


def umls_index() -> Path:
    """Return the path of the bundled index built from NLM's UMLS training sample.

    The path is the index's pointer file, for Matcher.open, Vocabulary.open or a spaCy source's
    "index" setting. The index is lowercased, with the default settings and the source name
    "umls_sample".
    """
    return _HERE / "umls_sample.mantis"


def umls_rrf() -> tuple[Path, Path]:
    """Return the paths of the sample's MRCONSO.RRF and MRSTY.RRF files, in that order.

    They are NLM's English rows as UTF-8 RRF, the files the bundled index was built from. Pass
    them to build_index, Matcher.from_rrf or `mantis-extractor build` to practice building.
    """
    return _HERE / "MRCONSO.RRF", _HERE / "MRSTY.RRF"
