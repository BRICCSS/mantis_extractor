"""Drop GeoNames populated places (class P) below a population.

Usage: python keep_population.py INPUT OUTPUT MINIMUM

Class P rows whose population is below MINIMUM, or empty, are dropped. Every other line is
copied byte for byte. A mapping can only compare a column with fixed values, so a numeric
filter like this one is a short script of your own. Standard library only.
"""

import sys

FEATURE_CLASS = 6
POPULATION = 14


def keep(line: bytes, minimum: int) -> bool:
    fields = line.rstrip(b"\r\n").split(b"\t")
    if len(fields) <= POPULATION or fields[FEATURE_CLASS] != b"P":
        return True
    population = fields[POPULATION]
    return population.isdigit() and int(population) >= minimum


def main() -> None:
    source, target, minimum = sys.argv[1], sys.argv[2], int(sys.argv[3])
    with open(source, "rb") as rows, open(target, "wb") as out:
        for line in rows:
            if keep(line, minimum):
                out.write(line)


if __name__ == "__main__":
    main()
