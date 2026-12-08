"""Download MedMentions at a pinned commit, verify SHA-256 and unpack the corpora.

Standard library only. This is the only place in the repository that downloads
MedMentions (R12.1): library and CLI code never touch the network.
"""

import argparse
import gzip
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RAW = "https://raw.githubusercontent.com/chanzuckerberg/MedMentions/{commit}/{path}"
CHUNK = 1 << 20


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def verified(path: Path, size: int, expected: str) -> bool:
    return path.is_file() and path.stat().st_size == size and sha256(path) == expected


def download(url: str, target: Path, size: int, expected: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        partial = Path(tmp.name)
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                shutil.copyfileobj(response, tmp, CHUNK)
        except BaseException:
            tmp.close()
            partial.unlink(missing_ok=True)
            raise
    if not verified(partial, size, expected):
        actual = sha256(partial)
        partial.unlink()
        raise SystemExit(f"checksum mismatch for {target.name}: got {actual}, want {expected}")
    partial.replace(target)


def unpack(source: Path, target: Path, size: int, expected: str) -> None:
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        partial = Path(tmp.name)
        with gzip.open(source, "rb") as f:
            shutil.copyfileobj(f, tmp, CHUNK)
    if not verified(partial, size, expected):
        partial.unlink()
        raise SystemExit(f"unpacked checksum mismatch for {target.name}")
    partial.replace(target)


def fetch(manifest: dict[str, Any], data: Path, *, offline: bool) -> None:
    for entry in manifest["files"]:
        path = data / entry["path"]
        if verified(path, entry["size"], entry["sha256"]):
            print(f"ok       {entry['path']}")
        elif offline:
            raise SystemExit(f"missing or changed: {entry['path']} (run without --verify-only)")
        else:
            print(f"download {entry['path']}")
            url = RAW.format(commit=manifest["commit"], path=entry["path"])
            download(url, path, entry["size"], entry["sha256"])
        if "unpacked_sha256" in entry:
            plain = path.with_suffix("")
            size, digest = entry["unpacked_size"], entry["unpacked_sha256"]
            if verified(plain, size, digest):
                print(f"ok       {plain.relative_to(data).as_posix()}")
            else:
                print(f"unpack   {plain.relative_to(data).as_posix()}")
                unpack(path, plain, size, digest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=HERE / "data", help="output folder")
    parser.add_argument("--manifest", type=Path, default=HERE / "sources.json")
    parser.add_argument(
        "--verify-only", action="store_true", help="check existing files; no network"
    )
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text("utf-8"))
    fetch(manifest, args.data, offline=args.verify_only)
    print(f"MedMentions @ {manifest['commit'][:12]} ready in {args.data}", file=sys.stderr)


if __name__ == "__main__":
    main()
