# Robustness of each format against damaged and hostile files

Each case runs in its own process (debug build) on a 2,000-term synthetic index. "Hostile" cases edit the body and then recompute the CRC-32, so they model a file crafted to pass the checksum. Outcomes: an error (good), `same results` (the damage missed anything read), `wrong results` (silent), `panic` (caught, process survives), `process crashed` (for example an access violation), or `hung`.

## custom-mmap

Validate = checksum and full structural check. Trust = header and section bounds only; every read bounds-checked.

| Case | Validate | Trust |
|---|---|---|
| clean file | same results | same results |
| empty file | error at open (invalid index: file shorter than header) | error at open (invalid index: file shorter than header) |
| truncated to half | error at open (invalid index: body length) | error at open (invalid index: body length) |
| truncated to 64 bytes | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in header | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in body #1 | error at open (invalid index: checksum) | same results |
| byte flipped in body #2 | error at open (invalid index: checksum) | same results |
| byte flipped in body #3 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #4 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #5 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #6 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #7 | error at open (invalid index: checksum) | same results |
| byte flipped in body #8 | error at open (invalid index: checksum) | same results |
| byte flipped in body #9 | error at open (invalid index: checksum) | same results |
| byte flipped in body #10 | error at open (invalid index: checksum) | same results |
| byte flipped in body #11 | error at open (invalid index: checksum) | same results |
| byte flipped in body #12 | error at open (invalid index: checksum) | same results |
| byte flipped in body #13 | error at open (invalid index: checksum) | same results |
| byte flipped in body #14 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #15 | error at open (invalid index: checksum) | same results |
| byte flipped in body #16 | error at open (invalid index: checksum) | same results |
| byte flipped in body #17 | error at open (invalid index: checksum) | same results |
| byte flipped in body #18 | error at open (invalid index: checksum) | error at read (invalid index: string past end) |
| byte flipped in body #19 | error at open (invalid index: checksum) | same results |
| byte flipped in body #20 | error at open (invalid index: checksum) | same results |
| byte flipped in body #21 | error at open (invalid index: checksum) | same results |
| byte flipped in body #22 | error at open (invalid index: checksum) | same results |
| byte flipped in body #23 | error at open (invalid index: checksum) | same results |
| byte flipped in body #24 | error at open (invalid index: checksum) | error at read (invalid index: offset past end) |
| byte flipped in body #25 | error at open (invalid index: checksum) | same results |
| byte flipped in body #26 | error at open (invalid index: checksum) | same results |
| byte flipped in body #27 | error at open (invalid index: checksum) | same results |
| byte flipped in body #28 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #29 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #30 | error at open (invalid index: checksum) | same results |
| byte flipped in body #31 | error at open (invalid index: checksum) | same results |
| byte flipped in body #32 | error at open (invalid index: checksum) | same results |
| wrong format version | error at open (invalid index: format version) | error at open (invalid index: format version) |
| hostile: body flip #1 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #2 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #3 with valid checksum | wrong results | wrong results |
| hostile: body flip #4 with valid checksum | wrong results | wrong results |
| hostile: body flip #5 with valid checksum | wrong results | wrong results |
| hostile: body flip #6 with valid checksum | wrong results | wrong results |
| hostile: body flip #7 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #8 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #9 with valid checksum | same results | same results |
| hostile: body flip #10 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #11 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #12 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #13 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #14 with valid checksum | wrong results | wrong results |
| hostile: body flip #15 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #16 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #17 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #18 with valid checksum | error at open (invalid index: offsets decrease) | error at read (invalid index: string past end) |
| hostile: body flip #19 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #20 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #21 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #22 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #23 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #24 with valid checksum | error at open (invalid index: offsets decrease) | error at read (invalid index: offset past end) |
| hostile: body flip #25 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #26 with valid checksum | error at open (invalid index: strings not sorted) | same results |
| hostile: body flip #27 with valid checksum | error at open (invalid index: offsets decrease) | same results |
| hostile: body flip #28 with valid checksum | wrong results | wrong results |
| hostile: body flip #29 with valid checksum | wrong results | wrong results |
| hostile: body flip #30 with valid checksum | same results | same results |
| hostile: body flip #31 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #32 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: section length past end | error at open (invalid index: section past end) | error at open (invalid index: section past end) |
| hostile: posting offset past end | error at open (invalid index: offsets do not cover section) | error at read (invalid index: postings past end) |
| hostile: posting ID out of range | error at open (invalid index: posting list) | same results |
| hostile: term offset past end | error at open (invalid index: offsets decrease) | error at read (invalid index: string past end) |
| hostile: posting list out of order | error at open (invalid index: posting list) | same results |

## fst-mmap

Validate = checksum and full structural check. Trust = header and section bounds only; every read bounds-checked.

| Case | Validate | Trust |
|---|---|---|
| clean file | same results | same results |
| empty file | error at open (invalid index: file shorter than header) | error at open (invalid index: file shorter than header) |
| truncated to half | error at open (invalid index: body length) | error at open (invalid index: body length) |
| truncated to 64 bytes | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in header | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in body #1 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #2 | error at open (invalid index: checksum) | same results |
| byte flipped in body #3 | error at open (invalid index: checksum) | same results |
| byte flipped in body #4 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #5 | error at open (invalid index: checksum) | same results |
| byte flipped in body #6 | error at open (invalid index: checksum) | same results |
| byte flipped in body #7 | error at open (invalid index: checksum) | same results |
| byte flipped in body #8 | error at open (invalid index: checksum) | same results |
| byte flipped in body #9 | error at open (invalid index: checksum) | same results |
| byte flipped in body #10 | error at open (invalid index: checksum) | error at read (invalid index: offset past end) |
| byte flipped in body #11 | error at open (invalid index: checksum) | same results |
| byte flipped in body #12 | error at open (invalid index: checksum) | same results |
| byte flipped in body #13 | error at open (invalid index: checksum) | same results |
| byte flipped in body #14 | error at open (invalid index: checksum) | same results |
| byte flipped in body #15 | error at open (invalid index: checksum) | same results |
| byte flipped in body #16 | error at open (invalid index: checksum) | same results |
| byte flipped in body #17 | error at open (invalid index: checksum) | error at read (invalid index: offset past end) |
| byte flipped in body #18 | error at open (invalid index: checksum) | same results |
| byte flipped in body #19 | error at open (invalid index: checksum) | same results |
| byte flipped in body #20 | error at open (invalid index: checksum) | same results |
| byte flipped in body #21 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #22 | error at open (invalid index: checksum) | same results |
| byte flipped in body #23 | error at open (invalid index: checksum) | same results |
| byte flipped in body #24 | error at open (invalid index: checksum) | same results |
| byte flipped in body #25 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #26 | error at open (invalid index: checksum) | same results |
| byte flipped in body #27 | error at open (invalid index: checksum) | same results |
| byte flipped in body #28 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #29 | error at open (invalid index: checksum) | same results |
| byte flipped in body #30 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #31 | error at open (invalid index: checksum) | same results |
| byte flipped in body #32 | error at open (invalid index: checksum) | same results |
| wrong format version | error at open (invalid index: format version) | error at open (invalid index: format version) |
| hostile: body flip #1 with valid checksum | wrong results | wrong results |
| hostile: body flip #2 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #3 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #4 with valid checksum | wrong results | wrong results |
| hostile: body flip #5 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #6 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #7 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #8 with valid checksum | error at open (library error: fst: checksum mismatch) | same results |
| hostile: body flip #9 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #10 with valid checksum | error at open (invalid index: category target) | error at read (invalid index: offset past end) |
| hostile: body flip #11 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #12 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #13 with valid checksum | error at open (invalid index: offsets decrease) | same results |
| hostile: body flip #14 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #15 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #16 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #17 with valid checksum | error at open (invalid index: link target) | error at read (invalid index: offset past end) |
| hostile: body flip #18 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #19 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #20 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #21 with valid checksum | wrong results | wrong results |
| hostile: body flip #22 with valid checksum | error at open (library error: fst: checksum mismatch) | same results |
| hostile: body flip #23 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #24 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #25 with valid checksum | wrong results | wrong results |
| hostile: body flip #26 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #27 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #28 with valid checksum | wrong results | wrong results |
| hostile: body flip #29 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #30 with valid checksum | wrong results | wrong results |
| hostile: body flip #31 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: body flip #32 with valid checksum | error at open (invalid index: posting list) | same results |
| hostile: section length past end | error at open (invalid index: section past end) | error at open (invalid index: section past end) |
| hostile: posting offset past end | error at open (invalid index: offsets do not cover section) | error at read (invalid index: postings past end) |
| hostile: posting ID out of range | error at open (invalid index: posting list) | same results |
| hostile: term offset past end | error at open (invalid index: offsets decrease) | error at read (invalid index: string past end) |
| hostile: posting list out of order | error at open (invalid index: posting list) | same results |

## rkyv-mmap

Validate = checksum and rkyv bytecheck. Trust = header only; access_unchecked (unsound on a damaged file).

| Case | Validate | Trust |
|---|---|---|
| clean file | same results | same results |
| empty file | error at open (invalid index: file shorter than header) | error at open (invalid index: file shorter than header) |
| truncated to half | error at open (invalid index: body length) | error at open (invalid index: body length) |
| truncated to 64 bytes | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in header | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in body #1 | error at open (invalid index: checksum) | same results |
| byte flipped in body #2 | error at open (invalid index: checksum) | same results |
| byte flipped in body #3 | error at open (invalid index: checksum) | same results |
| byte flipped in body #4 | error at open (invalid index: checksum) | same results |
| byte flipped in body #5 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #6 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #7 | error at open (invalid index: checksum) | same results |
| byte flipped in body #8 | error at open (invalid index: checksum) | same results |
| byte flipped in body #9 | error at open (invalid index: checksum) | same results |
| byte flipped in body #10 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #11 | error at open (invalid index: checksum) | same results |
| byte flipped in body #12 | error at open (invalid index: checksum) | same results |
| byte flipped in body #13 | error at open (invalid index: checksum) | same results |
| byte flipped in body #14 | error at open (invalid index: checksum) | same results |
| byte flipped in body #15 | error at open (invalid index: checksum) | same results |
| byte flipped in body #16 | error at open (invalid index: checksum) | process crashed (exit code: 0xc0000005) |
| byte flipped in body #17 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #18 | error at open (invalid index: checksum) | same results |
| byte flipped in body #19 | error at open (invalid index: checksum) | same results |
| byte flipped in body #20 | error at open (invalid index: checksum) | same results |
| byte flipped in body #21 | error at open (invalid index: checksum) | same results |
| byte flipped in body #22 | error at open (invalid index: checksum) | same results |
| byte flipped in body #23 | error at open (invalid index: checksum) | same results |
| byte flipped in body #24 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #25 | error at open (invalid index: checksum) | same results |
| byte flipped in body #26 | error at open (invalid index: checksum) | same results |
| byte flipped in body #27 | error at open (invalid index: checksum) | same results |
| byte flipped in body #28 | error at open (invalid index: checksum) | same results |
| byte flipped in body #29 | error at open (invalid index: checksum) | same results |
| byte flipped in body #30 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #31 | error at open (invalid index: checksum) | same results |
| byte flipped in body #32 | error at open (invalid index: checksum) | wrong results |
| wrong format version | error at open (invalid index: format version) | error at open (invalid index: format version) |
| hostile: body flip #1 with valid checksum | same results | same results |
| hostile: body flip #2 with valid checksum | same results | same results |
| hostile: body flip #3 with valid checksum | same results | same results |
| hostile: body flip #4 with valid checksum | same results | same results |
| hostile: body flip #5 with valid checksum | wrong results | wrong results |
| hostile: body flip #6 with valid checksum | wrong results | wrong results |
| hostile: body flip #7 with valid checksum | same results | same results |
| hostile: body flip #8 with valid checksum | same results | same results |
| hostile: body flip #9 with valid checksum | same results | same results |
| hostile: body flip #10 with valid checksum | wrong results | wrong results |
| hostile: body flip #11 with valid checksum | same results | same results |
| hostile: body flip #12 with valid checksum | same results | same results |
| hostile: body flip #13 with valid checksum | same results | same results |
| hostile: body flip #14 with valid checksum | same results | same results |
| hostile: body flip #15 with valid checksum | same results | same results |
| hostile: body flip #16 with valid checksum | error at open (invalid index: rkyv validation) | process crashed (exit code: 0xc0000005) |
| hostile: body flip #17 with valid checksum | wrong results | wrong results |
| hostile: body flip #18 with valid checksum | same results | same results |
| hostile: body flip #19 with valid checksum | same results | same results |
| hostile: body flip #20 with valid checksum | same results | same results |
| hostile: body flip #21 with valid checksum | same results | same results |
| hostile: body flip #22 with valid checksum | same results | same results |
| hostile: body flip #23 with valid checksum | same results | same results |
| hostile: body flip #24 with valid checksum | wrong results | wrong results |
| hostile: body flip #25 with valid checksum | same results | same results |
| hostile: body flip #26 with valid checksum | same results | same results |
| hostile: body flip #27 with valid checksum | same results | same results |
| hostile: body flip #28 with valid checksum | same results | same results |
| hostile: body flip #29 with valid checksum | same results | same results |
| hostile: body flip #30 with valid checksum | wrong results | wrong results |
| hostile: body flip #31 with valid checksum | same results | same results |
| hostile: body flip #32 with valid checksum | wrong results | wrong results |

## postcard

Validate = checksum, then deserialize. Trust = deserialize without checksum.

| Case | Validate | Trust |
|---|---|---|
| clean file | same results | same results |
| empty file | error at open (invalid index: file shorter than header) | error at open (invalid index: file shorter than header) |
| truncated to half | error at open (invalid index: body length) | error at open (invalid index: body length) |
| truncated to 64 bytes | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in header | error at open (invalid index: body length) | error at open (invalid index: body length) |
| byte flipped in body #1 | error at open (invalid index: checksum) | same results |
| byte flipped in body #2 | error at open (invalid index: checksum) | same results |
| byte flipped in body #3 | error at open (invalid index: checksum) | same results |
| byte flipped in body #4 | error at open (invalid index: checksum) | same results |
| byte flipped in body #5 | error at open (invalid index: checksum) | same results |
| byte flipped in body #6 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #7 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #8 | error at open (invalid index: checksum) | same results |
| byte flipped in body #9 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #10 | error at open (invalid index: checksum) | same results |
| byte flipped in body #11 | error at open (invalid index: checksum) | same results |
| byte flipped in body #12 | error at open (invalid index: checksum) | error at open (invalid index: postcard) |
| byte flipped in body #13 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #14 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #15 | error at open (invalid index: checksum) | same results |
| byte flipped in body #16 | error at open (invalid index: checksum) | same results |
| byte flipped in body #17 | error at open (invalid index: checksum) | same results |
| byte flipped in body #18 | error at open (invalid index: checksum) | same results |
| byte flipped in body #19 | error at open (invalid index: checksum) | same results |
| byte flipped in body #20 | error at open (invalid index: checksum) | same results |
| byte flipped in body #21 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #22 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #23 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #24 | error at open (invalid index: checksum) | same results |
| byte flipped in body #25 | error at open (invalid index: checksum) | same results |
| byte flipped in body #26 | error at open (invalid index: checksum) | same results |
| byte flipped in body #27 | error at open (invalid index: checksum) | same results |
| byte flipped in body #28 | error at open (invalid index: checksum) | same results |
| byte flipped in body #29 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #30 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #31 | error at open (invalid index: checksum) | wrong results |
| byte flipped in body #32 | error at open (invalid index: checksum) | same results |
| wrong format version | error at open (invalid index: format version) | error at open (invalid index: format version) |
| hostile: body flip #1 with valid checksum | same results | same results |
| hostile: body flip #2 with valid checksum | same results | same results |
| hostile: body flip #3 with valid checksum | same results | same results |
| hostile: body flip #4 with valid checksum | same results | same results |
| hostile: body flip #5 with valid checksum | same results | same results |
| hostile: body flip #6 with valid checksum | wrong results | wrong results |
| hostile: body flip #7 with valid checksum | wrong results | wrong results |
| hostile: body flip #8 with valid checksum | same results | same results |
| hostile: body flip #9 with valid checksum | wrong results | wrong results |
| hostile: body flip #10 with valid checksum | same results | same results |
| hostile: body flip #11 with valid checksum | same results | same results |
| hostile: body flip #12 with valid checksum | error at open (invalid index: postcard) | error at open (invalid index: postcard) |
| hostile: body flip #13 with valid checksum | wrong results | wrong results |
| hostile: body flip #14 with valid checksum | wrong results | wrong results |
| hostile: body flip #15 with valid checksum | same results | same results |
| hostile: body flip #16 with valid checksum | same results | same results |
| hostile: body flip #17 with valid checksum | same results | same results |
| hostile: body flip #18 with valid checksum | same results | same results |
| hostile: body flip #19 with valid checksum | same results | same results |
| hostile: body flip #20 with valid checksum | same results | same results |
| hostile: body flip #21 with valid checksum | wrong results | wrong results |
| hostile: body flip #22 with valid checksum | wrong results | wrong results |
| hostile: body flip #23 with valid checksum | wrong results | wrong results |
| hostile: body flip #24 with valid checksum | same results | same results |
| hostile: body flip #25 with valid checksum | same results | same results |
| hostile: body flip #26 with valid checksum | same results | same results |
| hostile: body flip #27 with valid checksum | same results | same results |
| hostile: body flip #28 with valid checksum | same results | same results |
| hostile: body flip #29 with valid checksum | wrong results | wrong results |
| hostile: body flip #30 with valid checksum | wrong results | wrong results |
| hostile: body flip #31 with valid checksum | wrong results | wrong results |
| hostile: body flip #32 with valid checksum | same results | same results |

## redb

Validate = redb integrity check on open. Trust = redb default open.

| Case | Validate | Trust |
|---|---|---|
| clean file | same results | same results |
| empty file | error at open (library error: I/O error: Database file is empty and creating a new database was not requested) | error at open (library error: I/O error: Database file is empty and creating a new database was not requested) |
| truncated to half | error at open (library error: Database repair aborted.) | error at open (library error: Database repair aborted.) |
| truncated to 64 bytes | error at open (library error: I/O error: failed to fill whole buffer) | error at open (library error: I/O error: failed to fill whole buffer) |
| byte flipped in header | error at open (library error: DB corrupted: Invalid region data page count: 1048666) | error at open (library error: DB corrupted: Invalid region data page count: 1048666) |
| byte flipped in body #1 | error at open (library error: DB corrupted: Committed trees are corrupted) | wrong results |
| byte flipped in body #2 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #3 | same results | same results |
| byte flipped in body #4 | same results | same results |
| byte flipped in body #5 | error at open (library error: DB corrupted: Committed trees are corrupted) | error at read (invalid index: concept ID) |
| byte flipped in body #6 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #7 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #8 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #9 | error at open (library error: DB corrupted: Committed trees are corrupted) | panic |
| byte flipped in body #10 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #11 | same results | same results |
| byte flipped in body #12 | same results | same results |
| byte flipped in body #13 | error at open (library error: DB corrupted: Committed trees are corrupted) | wrong results |
| byte flipped in body #14 | same results | same results |
| byte flipped in body #15 | same results | same results |
| byte flipped in body #16 | error at open (library error: DB corrupted: Committed trees are corrupted) | wrong results |
| byte flipped in body #17 | same results | same results |
| byte flipped in body #18 | same results | same results |
| byte flipped in body #19 | same results | same results |
| byte flipped in body #20 | same results | same results |
| byte flipped in body #21 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #22 | error at open (library error: DB corrupted: Committed trees are corrupted) | wrong results |
| byte flipped in body #23 | same results | same results |
| byte flipped in body #24 | same results | same results |
| byte flipped in body #25 | same results | same results |
| byte flipped in body #26 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #27 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #28 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #29 | same results | same results |
| byte flipped in body #30 | same results | same results |
| byte flipped in body #31 | error at open (library error: DB corrupted: Committed trees are corrupted) | same results |
| byte flipped in body #32 | same results | same results |
| wrong format version | error at open (invalid index: metadata version) | error at open (invalid index: metadata version) |

