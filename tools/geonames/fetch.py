"""Download the GeoNames main tables and GeoVirus for the M9 benchmark.

Standard library only. This is the only script in tools/geonames that touches the network
(R12.1): library and CLI code never do.

    python tools/geonames/fetch.py               # cities15000, cities500, GeoVirus
    python tools/geonames/fetch.py --all         # also allCountries (about 400 MB zipped)
    python tools/geonames/fetch.py --verify-only # check the files; no network

GeoNames changes every day, so its files have no pinned hashes. Instead the script records the
download date, size and SHA-256 of every file it downloads or unpacks in data/manifest.json, and
--verify-only checks the files against that manifest. Files already listed there and unchanged
are not downloaded again unless --refresh is given.

GeoVirus is pinned to one commit, size and SHA-256. A download that differs is deleted before it
gets its final name, so no unchecked file is ever parsed.
"""

import argparse
import datetime
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
MANIFEST = "manifest.json"
GEONAMES = "https://download.geonames.org/export/dump/"
PLAIN_FILES = ("readme.txt", "featureCodes_en.txt")
TABLES = ("cities15000", "cities500")
ALL_COUNTRIES = "allCountries"
CHUNK = 1 << 20
# A generic client name: no personal or project details are sent (AGENTS.md, R12).
USER_AGENT = "geonames-benchmark-fetch/1"


@dataclass(frozen=True)
class Pinned:
    """A file fixed by URL, size and SHA-256."""

    url: str
    name: str
    size: int
    sha256: str


GEOVIRUS = Pinned(
    url=(
        "https://raw.githubusercontent.com/milangritta/Pragmatic-Guide-to-Geoparsing-Evaluation/"
        "6947d464da1904e5ce68e90ea906997eb02ea73f/data/Corpora/GeoVirus.xml"
    ),
    name="GeoVirus.xml",
    size=1_066_418,
    sha256="2f8a928b9af4a44232493b37c5324bcb14a06873a4d97315cf3b2c7653ea06b1",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def describe(path: Path, date: str) -> dict[str, Any]:
    """A manifest entry: the file's size and SHA-256, and when it was downloaded."""
    return {"size": path.stat().st_size, "sha256": sha256(path), "downloaded": date}


def matches(path: Path, size: int, digest: str) -> bool:
    return path.is_file() and path.stat().st_size == size and sha256(path) == digest


def _download_to_temp(url: str, folder: Path) -> Path:
    """Download url into a new temporary file in folder and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with tempfile.NamedTemporaryFile(dir=folder, delete=False, suffix=".part") as tmp:
        partial = Path(tmp.name)
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                shutil.copyfileobj(response, tmp, CHUNK)
        except BaseException:
            tmp.close()
            partial.unlink(missing_ok=True)
            raise
    return partial


def download(url: str, target: Path) -> None:
    """Download url to target, which only appears once the download is complete."""
    _download_to_temp(url, target.parent).replace(target)


def download_pinned(pinned: Pinned, folder: Path, url: str | None = None) -> Path:
    """Download a pinned file into folder and check it before giving it its final name.

    On a size or hash mismatch the download is deleted and the script exits with an error.
    url overrides the pinned URL (for tests).
    """
    partial = _download_to_temp(url or pinned.url, folder)
    size = partial.stat().st_size
    digest = sha256(partial)
    if size != pinned.size or digest != pinned.sha256:
        partial.unlink()
        raise SystemExit(
            f"{pinned.name}: got {size} bytes with SHA-256 {digest}, want {pinned.size} bytes "
            f"with SHA-256 {pinned.sha256}. The download was deleted."
        )
    target = folder / pinned.name
    partial.replace(target)
    return target


def unpack(archive: Path, member: str, target: Path) -> None:
    """Extract one named member of a zip file to target. Other members are ignored."""
    with zipfile.ZipFile(archive) as z:
        if member not in z.namelist():
            raise SystemExit(f"{archive.name} has no member {member}")
        with (
            z.open(member) as source,
            tempfile.NamedTemporaryFile(dir=target.parent, delete=False, suffix=".part") as tmp,
        ):
            partial = Path(tmp.name)
            try:
                shutil.copyfileobj(source, tmp, CHUNK)
            except BaseException:
                tmp.close()
                partial.unlink(missing_ok=True)
                raise
    partial.replace(target)


def load_manifest(data: Path) -> dict[str, Any]:
    path = data / MANIFEST
    if not path.is_file():
        return {"source": GEONAMES, "files": {}}
    manifest: dict[str, Any] = json.loads(path.read_text("utf-8"))
    return manifest


def write_manifest(data: Path, manifest: dict[str, Any]) -> None:
    data.mkdir(parents=True, exist_ok=True)
    text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (data / MANIFEST).write_text(text, encoding="utf-8", newline="\n")


def check(data: Path, manifest: dict[str, Any]) -> list[str]:
    """Problems with the files: every manifest entry and GeoVirus. Empty when all are good."""
    problems: list[str] = []
    for name, entry in sorted(manifest["files"].items()):
        if not matches(data / name, entry["size"], entry["sha256"]):
            problems.append(f"missing or changed since the manifest: {name}")
    if not matches(data / GEOVIRUS.name, GEOVIRUS.size, GEOVIRUS.sha256):
        problems.append(f"missing or not the pinned file: {GEOVIRUS.name}")
    return problems


def _current(data: Path, manifest: dict[str, Any], name: str) -> bool:
    entry = manifest["files"].get(name)
    return entry is not None and matches(data / name, entry["size"], entry["sha256"])


def fetch(data: Path, tables: list[str], *, refresh: bool, today: str) -> dict[str, Any]:
    """Download the plain files, the tables' zips (and unpack them), and GeoVirus."""
    manifest = load_manifest(data)
    files: dict[str, Any] = manifest["files"]
    for name in [*PLAIN_FILES, *(f"{t}.zip" for t in tables)]:
        if not refresh and _current(data, manifest, name):
            print(f"ok       {name}")
        else:
            print(f"download {name}")
            download(GEONAMES + name, data / name)
            files[name] = describe(data / name, today)
            write_manifest(data, manifest)
        if not name.endswith(".zip"):
            continue
        # The unpacked table is current if it is unchanged and came from this very zip.
        text = name.removesuffix(".zip") + ".txt"
        archive = files[name]
        entry = files.get(text)
        if (
            entry is not None
            and entry.get("from_sha256") == archive["sha256"]
            and _current(data, manifest, text)
        ):
            print(f"ok       {text}")
            continue
        print(f"unpack   {text}")
        unpack(data / name, text, data / text)
        files[text] = describe(data / text, archive["downloaded"])
        files[text]["from_sha256"] = archive["sha256"]
        write_manifest(data, manifest)
    if matches(data / GEOVIRUS.name, GEOVIRUS.size, GEOVIRUS.sha256):
        print(f"ok       {GEOVIRUS.name}")
    else:
        print(f"download {GEOVIRUS.name}")
        download_pinned(GEOVIRUS, data)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data", type=Path, default=DATA, help="output folder")
    parser.add_argument("--all", action="store_true", help="also download allCountries.zip")
    parser.add_argument(
        "--refresh", action="store_true", help="download GeoNames files again even if present"
    )
    parser.add_argument(
        "--verify-only", action="store_true", help="check existing files; no network"
    )
    args = parser.parse_args()
    if args.verify_only:
        problems = check(args.data, load_manifest(args.data))
        for problem in problems:
            print(problem, file=sys.stderr)
        if problems:
            raise SystemExit(1)
        print(f"all files match {args.data / MANIFEST} and the pinned GeoVirus hash")
        return
    tables = [*TABLES, ALL_COUNTRIES] if args.all else list(TABLES)
    today = datetime.datetime.now(datetime.UTC).date().isoformat()
    fetch(args.data, tables, refresh=args.refresh, today=today)
    print(f"GeoNames and GeoVirus ready in {args.data}", file=sys.stderr)


if __name__ == "__main__":
    main()
