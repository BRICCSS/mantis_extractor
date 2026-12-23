"""Regenerate or check the bundled UMLS sample index (task M12 part B).

Usage, from the repository root:

    uv run python tools/release/sample_index.py           # rebuild the committed index
    uv run python tools/release/sample_index.py --check   # change nothing; fail if it is stale

The index is built from the committed RRF files in python/mantis_extractor/samples, lowercased,
with the default settings and the source name "umls_sample". `build` names its data file after
the build time, so the build goes to a temporary folder and the data file is copied to the fixed
name umls_sample.mantisdata. The pointer umls_sample.mantis is then written by validate_index.

--check builds the same index in a temporary folder and compares the committed data file with it.
The header records the library version that built the index, which changes from one release to
the next, so the check leaves out the version string and the three fields that follow from it:
the header length, the version string's length and the header CRC. Everything else must be
equal: the body, the index format, the settings, the counts, the language and the source name.
The pointer must be the one validate_index writes for the committed data file. A stale index,
including one in an older index format, fails. Run it again and commit the result when the
index format (INDEX_FORMAT_VERSION) changes.

--samples FOLDER checks or rebuilds another copy of the folder, such as an installed package's.
"""

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from mantis_extractor import INDEX_FORMAT_VERSION, build_index, validate_index

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "python/mantis_extractor/samples"
POINTER = "umls_sample.mantis"
DATA = "umls_sample.mantisdata"
SOURCE_NAME = "umls_sample"

# Index format 0's header (crates/core/src/index/layout.rs): little-endian fields at fixed
# offsets, then the library version, the language code and the source name.
MAGIC = b"\x89MANTIS\n"
HEADER_LENGTH = slice(8, 12)
VERSION_LENGTH = slice(12, 16)
LANGUAGE_LENGTH = slice(16, 20)
SOURCE_LENGTH = slice(20, 24)
FORMAT = slice(44, 48)
FIXED_HEADER = 64
# The fixed fields that don't depend on the library version: the lengths of the language and
# source name, the flags, the body length and CRC, the index format and the two counts.
STABLE_FIELDS = (slice(16, 28), slice(32, 64))


def number(data: bytes, field: slice) -> int:
    return int.from_bytes(data[field], "little")


def stable_parts(data: bytes) -> tuple[bytes, ...]:
    """The fixed fields above, the language and source name, and the body."""
    header_length = number(data, HEADER_LENGTH)
    strings = FIXED_HEADER + number(data, VERSION_LENGTH)
    strings_end = strings + number(data, LANGUAGE_LENGTH) + number(data, SOURCE_LENGTH)
    return (
        *(data[field] for field in STABLE_FIELDS),
        data[strings:strings_end],
        data[header_length:],
    )


def build(samples: Path, folder: Path) -> tuple[Path, Path]:
    """Build the index from the RRF files in samples into folder, with its fixed file names.

    folder must not exist yet, or be empty. Returns the pointer and the data file.
    """
    building = folder / "build"
    building.mkdir(parents=True)
    build_index(
        samples / "MRCONSO.RRF",
        samples / "MRSTY.RRF",
        building / POINTER,
        lowercase=True,
        source_name=SOURCE_NAME,
    )
    (built,) = building.glob("*.mantisdata")
    data = folder / DATA
    shutil.copyfile(built, data)
    validate_index(data, pointer=folder / POINTER)
    return folder / POINTER, data


def problems(samples: Path) -> list[str]:
    """Why the committed index in samples differs from a fresh build, or [] if it doesn't."""
    committed_pointer, committed_data = samples / POINTER, samples / DATA
    missing = [str(path) for path in (committed_pointer, committed_data) if not path.is_file()]
    if missing:
        return [f"missing {path}" for path in missing]
    found: list[str] = []
    committed = committed_data.read_bytes()
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        fresh = build(samples, folder / "fresh")[1].read_bytes()
        if not committed.startswith(MAGIC) or len(committed) < FIXED_HEADER:
            return [f"{committed_data} isn't an index data file"]
        index_format = number(committed, FORMAT)
        if index_format != INDEX_FORMAT_VERSION:
            found.append(
                f"{committed_data} has index format {index_format}, but this library writes "
                f"{INDEX_FORMAT_VERSION}"
            )
        elif stable_parts(committed) != stable_parts(fresh):
            found.append(f"{committed_data} differs from a fresh build in more than the header")
        copy = folder / "committed"
        copy.mkdir()
        shutil.copyfile(committed_data, copy / DATA)
        try:
            validate_index(copy / DATA, pointer=copy / POINTER)
        except ValueError as error:
            found.append(f"{committed_data} doesn't validate: {error}")
        else:
            if committed_pointer.read_bytes() != (copy / POINTER).read_bytes():
                found.append(
                    f"{committed_pointer} isn't the pointer validate_index writes for {DATA}"
                )
    return found


def regenerate(samples: Path) -> None:
    """Rebuild the index in samples from its RRF files."""
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        data = build(samples, folder)[1]
        shutil.copyfile(data, samples / DATA)
        validate_index(samples / DATA, pointer=samples / POINTER)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="change nothing; fail if stale")
    parser.add_argument("--samples", type=Path, default=SAMPLES, help="the samples folder")
    args = parser.parse_args(argv)
    samples: Path = args.samples
    if args.check:
        found = problems(samples)
        for problem in found:
            print(problem, file=sys.stderr)
        if found:
            print("Run tools/release/sample_index.py and commit the result.", file=sys.stderr)
            return 1
        print(f"{samples / POINTER}: up to date")
        return 0
    regenerate(samples)
    print(f"rebuilt {samples / POINTER} and {samples / DATA}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
