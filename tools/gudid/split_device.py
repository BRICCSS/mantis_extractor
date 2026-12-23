"""Write GUDID's model and catalog numbers as their own files, for their mappings (task X11).

    python tools/gudid/split_device.py tools/gudid/data/device.txt tools/gudid/data

reads device.txt and writes models.txt and catalog.txt beside each other in the output
folder: one row per device that has a value, as PrimaryDI|<value>|companyName, with a header.
Devices without a value are left out of that file.

Why: a mapping treats a row with an empty ID as malformed before its keep_if runs, so the
mappings, whose ID is the number itself, can't read device.txt directly (2.25 million devices
have no catalog number). No value is changed or dropped: every non-empty value is written as
it is, spaces included. Standard library only.
"""

from __future__ import annotations

import sys
from pathlib import Path

OUTPUTS = {"models.txt": "versionModelNumber", "catalog.txt": "catalogNumber"}
KEPT = ("PrimaryDI", "companyName")


def split(device: Path, folder: Path) -> dict[str, int]:
    """Write the files; return the rows written to each and the devices read."""
    counts = {name: 0 for name in OUTPUTS} | {"devices": 0}
    folder.mkdir(parents=True, exist_ok=True)
    with device.open(encoding="utf-8", newline="") as rows:
        header = rows.readline().rstrip("\r\n").split("|")
        at = {name: header.index(name) for name in (*KEPT, *OUTPUTS.values())}
        handles = {
            name: (folder / name).open("w", encoding="utf-8", newline="\n") for name in OUTPUTS
        }
        try:
            for name, column in OUTPUTS.items():
                handles[name].write(f"PrimaryDI|{column}|companyName\n")
            for line in rows:
                fields = line.rstrip("\r\n").split("|")
                if len(fields) != len(header):
                    raise SystemExit(
                        f"{device.name}: row {counts['devices'] + 2} has {len(fields)} fields"
                    )
                counts["devices"] += 1
                for name, column in OUTPUTS.items():
                    value = fields[at[column]]
                    if value:
                        handles[name].write(
                            f"{fields[at['PrimaryDI']]}|{value}|{fields[at['companyName']]}\n"
                        )
                        counts[name] += 1
        finally:
            for handle in handles.values():
                handle.close()
    return counts


def main() -> None:
    device, folder = Path(sys.argv[1]), Path(sys.argv[2])
    counts = split(device, folder)
    print(" ".join(f"{name}={count}" for name, count in counts.items()), file=sys.stderr)


if __name__ == "__main__":
    main()
