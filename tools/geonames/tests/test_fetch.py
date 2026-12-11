"""Tests for fetch.py, offline: downloads are file:// URLs or replaced by local copies.

Expected behavior comes from step 2 of docs/tasks/M9-geonames.md.
"""

import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fetch
from fetch import Pinned

DATE = "2026-01-02"
# Step 2: the pinned GeoVirus file.
GEOVIRUS_SIZE = 1_066_418
GEOVIRUS_SHA256 = "2f8a928b9af4a44232493b37c5324bcb14a06873a4d97315cf3b2c7653ea06b1"


def _pinned_for(path: Path, name: str = "GeoVirus.xml") -> Pinned:
    data = path.read_bytes()
    return Pinned(path.as_uri(), name, len(data), hashlib.sha256(data).hexdigest())


def test_manifest_round_trip_and_check(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Step 2: the manifest records each file's size and SHA-256 with the download date, and
    # --verify-only checks the files against it.
    data = tmp_path / "data"
    data.mkdir()
    (data / "readme.txt").write_bytes(b"made-up readme\n")
    (data / "GeoVirus.xml").write_bytes(b"<articles/>")
    monkeypatch.setattr(fetch, "GEOVIRUS", _pinned_for(data / "GeoVirus.xml"))
    manifest = fetch.load_manifest(data)
    assert manifest["files"] == {}
    manifest["files"]["readme.txt"] = fetch.describe(data / "readme.txt", DATE)
    fetch.write_manifest(data, manifest)

    loaded = fetch.load_manifest(data)
    assert loaded["files"]["readme.txt"] == {
        "size": 15,
        "sha256": hashlib.sha256(b"made-up readme\n").hexdigest(),
        "downloaded": DATE,
    }
    assert fetch.check(data, loaded) == []

    (data / "readme.txt").write_bytes(b"changed readme\n")  # same size, other hash
    assert fetch.check(data, loaded) == ["missing or changed since the manifest: readme.txt"]
    (data / "readme.txt").unlink()
    (data / "GeoVirus.xml").write_bytes(b"<articles></articles>")
    assert fetch.check(data, loaded) == [
        "missing or changed since the manifest: readme.txt",
        "missing or not the pinned file: GeoVirus.xml",
    ]


@pytest.mark.parametrize(
    ("size_change", "hash_change"), [(1, False), (0, True)], ids=["size", "hash"]
)
def test_pinned_download_mismatch_is_deleted(
    tmp_path: Path, size_change: int, hash_change: bool
) -> None:
    # Step 2: check the size and hash before the final name; on a mismatch, delete the download
    # and exit with an error.
    source = tmp_path / "source.xml"
    source.write_bytes(b"<articles><article/></articles>")
    good = _pinned_for(source)
    pinned = Pinned(
        good.url,
        good.name,
        good.size + size_change,
        "0" * 64 if hash_change else good.sha256,
    )
    out = tmp_path / "out"
    with pytest.raises(SystemExit, match="The download was deleted"):
        fetch.download_pinned(pinned, out)
    assert list(out.iterdir()) == []


def test_pinned_download_match_is_saved(tmp_path: Path) -> None:
    # Step 2: a download with the pinned size and hash gets its final name.
    source = tmp_path / "source.xml"
    source.write_bytes(b"<articles><article/></articles>")
    out = tmp_path / "out"
    target = fetch.download_pinned(_pinned_for(source), out)
    assert target == out / "GeoVirus.xml"
    assert target.read_bytes() == source.read_bytes()
    assert sorted(p.name for p in out.iterdir()) == ["GeoVirus.xml"]


def test_geovirus_pin_is_the_task_value() -> None:
    # Step 2: the pinned commit, size and SHA-256.
    assert "/6947d464da1904e5ce68e90ea906997eb02ea73f/data/Corpora/GeoVirus.xml" in (
        fetch.GEOVIRUS.url
    )
    assert (fetch.GEOVIRUS.size, fetch.GEOVIRUS.sha256) == (GEOVIRUS_SIZE, GEOVIRUS_SHA256)


def test_fetch_unpacks_records_and_skips_current_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Step 2: download the plain files and the zips, unpack each table with zipfile, record
    # everything in the manifest; a second run downloads nothing that is already current.
    server = tmp_path / "server"
    server.mkdir()
    (server / "readme.txt").write_bytes(b"made-up readme\n")
    (server / "featureCodes_en.txt").write_bytes(b"P.PPL\tmade-up\n")
    table = b"9000001\tZelbrook\tZelbrook\n"
    with zipfile.ZipFile(server / "cities500.zip", "w") as z:
        z.writestr("cities500.txt", table)
    (server / "GeoVirus.xml").write_bytes(b"<articles/>")
    monkeypatch.setattr(fetch, "GEOVIRUS", _pinned_for(server / "GeoVirus.xml"))
    downloads: list[str] = []

    def local_download(url: str, target: Path) -> None:
        name = url.removeprefix(fetch.GEONAMES)
        downloads.append(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(server / name, target)

    monkeypatch.setattr(fetch, "download", local_download)
    data = tmp_path / "data"
    manifest = fetch.fetch(data, ["cities500"], refresh=False, today=DATE)
    assert downloads == ["readme.txt", "featureCodes_en.txt", "cities500.zip"]
    assert (data / "cities500.txt").read_bytes() == table
    assert (data / "GeoVirus.xml").is_file()
    files = manifest["files"]
    assert sorted(files) == ["cities500.txt", "cities500.zip", "featureCodes_en.txt", "readme.txt"]
    assert files["cities500.txt"]["sha256"] == hashlib.sha256(table).hexdigest()
    assert files["cities500.txt"]["from_sha256"] == files["cities500.zip"]["sha256"]
    assert all(entry["downloaded"] == DATE for entry in files.values())
    assert fetch.check(data, fetch.load_manifest(data)) == []

    downloads.clear()
    fetch.fetch(data, ["cities500"], refresh=False, today="2026-01-03")
    assert downloads == []
    assert fetch.load_manifest(data)["files"]["readme.txt"]["downloaded"] == DATE

    fetch.fetch(data, ["cities500"], refresh=True, today="2026-01-03")
    assert downloads == ["readme.txt", "featureCodes_en.txt", "cities500.zip"]


def test_unpack_needs_the_named_member(tmp_path: Path) -> None:
    # Step 2: only the expected table is extracted; a zip without it is an error.
    archive = tmp_path / "cities500.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("other.txt", b"x")
    with pytest.raises(SystemExit, match=r"has no member cities500\.txt"):
        fetch.unpack(archive, "cities500.txt", tmp_path / "cities500.txt")
    assert not (tmp_path / "cities500.txt").exists()
