# M13: Rebuild indexes only when necessary

**Status:** Required before the release; not ready to assign (added 2026-12-20). The maintainer will settle the design the week after. Until then, agents don't start it.
**Design proposal:** [notes/M13-design-proposal.md](../notes/M13-design-proposal.md) (2026-12-22), with nine questions for the maintainer.
**Read first:**
- [requirements.md](../requirements.md): R2.6, R2.9, R2.10
- [decisions.md](../decisions.md): D4
- [notes/M4-index-format.md](../notes/M4-index-format.md): the header layout, and question 4 on version strictness
- [layout.rs](../../crates/core/src/index/layout.rs): where the version is written and checked

## Goal

Let the library's version go up without making users rebuild their indexes. A rebuild is needed only when a change to the library really requires one, and the error then says so clearly.

This revisits R2.10, which gives the library and the index format one shared version number.

## Today

- The index header records the library version that built the file. Opening it requires an exact match, so every release, patch releases included, makes every existing index unopenable.
- The header has no separate format version.
- The version is stored only in the header. The body stays the same from one version to the next unless the layout or the data in it changes, and a test pins the body's checksum.
- Rebuilding takes about two minutes or more for full UMLS, and users may have many indexes or share them between machines.

## Why before the release

Once people have indexes built by a public release, changing the header or the rule affects their files. Before the release, only our own indexes need rebuilding.

## To work out later

Notes for the design discussion, not decisions:

- How an index says which libraries can read it, for example with a format version of its own.
- What counts as a change that needs a rebuild. The file layout is one kind. Changes to normalization, n-grams or the Unicode data are another: the layout stays the same, but an old index could silently give different matches.
- Whether a newer library reads older formats, and what an older library does with a newer index.
- How tests catch a change that needs a rebuild when nobody marked it as one.
- Whether the library version stays in the header as information only.

## Affects

- **M12:** its bundled index is regenerated at every release because of today's rule. M12 can go ahead as written. If this task changes the rule, update M12's release step and stale-index test to match.
- **M10:** the release waits for this task.
- **Docs** that state the same-version rule: the README, the index lifecycle guide and the migration guide.

## Decisions

(For the maintainer, later.)
