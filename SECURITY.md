# Security policy

## Reporting a vulnerability

Please report security problems privately, not in a public issue. On GitHub, open the repository's **Security** tab and choose **Report a vulnerability**:

<https://github.com/BRICCSS/mantis_extractor/security/advisories/new>

Only the maintainers can see the report. We'll reply in the report itself, work out a fix with you there, and publish an advisory when a fixed version is out. Tell us if you'd like to be credited.

Please include:

- the version (`pip show mantis-extractor`, or `mantis-extractor --version`) and your platform;
- what goes wrong, and what you expected;
- the smallest input or index file that shows it.

**Don't send real patient text, UMLS files or other licensed data.** Make up a small example that shows the problem instead. Synthetic concept IDs like `C9000001` are fine.

## Supported versions

Mantis Extractor is in early development. Fixes go into the newest release only, on [PyPI](https://pypi.org/project/mantis-extractor/) and [crates.io](https://crates.io/crates/mantis-extractor).

## What counts

For example:

- a crafted index file that crashes the library, reads out of bounds or corrupts memory, instead of giving an error;
- input text that ends up in logs, error messages or panics;
- any network access from the library or the command-line tool;
- a problem in how releases are built, signed or published.

Index files are memory-mapped. Changing a data file in place while a process has it open is unsupported and documented as such. Rebuild with `build_index`, which writes a new file and swaps the pointer.

Vulnerabilities in a dependency belong with that project. Tell us too if Mantis Extractor is affected.
