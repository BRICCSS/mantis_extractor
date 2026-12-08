# Rebuild and swap while an index is open (windows x86_64)

Each format: a reader opens version 1, then a rebuild tries to put version 2 in place. "serves v1/v2" means the 60 check queries returned exactly that version's answers. File operations are `std::fs::rename` and `std::fs::remove_file`.

## custom-mmap

| Step | Result |
|---|---|
| 1. rename new file over the open file | ok |
| 1. open reader then serves | v1 |
| 1. fresh open of the path serves | v2 |
| 1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file | error: PermissionDenied (OS error 5) |
| 1L. open reader then serves | v1 |
| 1L. fresh open of the path serves | v1 |
| 1L. legacy replace after the reader closes | ok |
| 2. move the open file aside | ok |
| 2. move the new file into place | ok |
| 2. open reader then serves | v1 |
| 2. fresh open of the path serves | v2 |
| 2. delete the old file while still open | ok |
| 3. delete the open file | ok |
| 3. open reader then serves | v1 |
| 4. new reader on the new path serves | v2 |
| 4. old reader still serves | v1 |
| 4. delete the old file while the old reader is open | ok |
| 5. replace the pointer file by rename | ok |
| 5. open through the pointer serves | v2 |
| 5. old reader still serves | v1 |
| 5. delete v1 while the old reader is open | ok |

## fst-mmap

| Step | Result |
|---|---|
| 1. rename new file over the open file | ok |
| 1. open reader then serves | v1 |
| 1. fresh open of the path serves | v2 |
| 1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file | error: PermissionDenied (OS error 5) |
| 1L. open reader then serves | v1 |
| 1L. fresh open of the path serves | v1 |
| 1L. legacy replace after the reader closes | ok |
| 2. move the open file aside | ok |
| 2. move the new file into place | ok |
| 2. open reader then serves | v1 |
| 2. fresh open of the path serves | v2 |
| 2. delete the old file while still open | ok |
| 3. delete the open file | ok |
| 3. open reader then serves | v1 |
| 4. new reader on the new path serves | v2 |
| 4. old reader still serves | v1 |
| 4. delete the old file while the old reader is open | ok |
| 5. replace the pointer file by rename | ok |
| 5. open through the pointer serves | v2 |
| 5. old reader still serves | v1 |
| 5. delete v1 while the old reader is open | ok |

## rkyv64-mmap

| Step | Result |
|---|---|
| 1. rename new file over the open file | ok |
| 1. open reader then serves | v1 |
| 1. fresh open of the path serves | v2 |
| 1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file | error: PermissionDenied (OS error 5) |
| 1L. open reader then serves | v1 |
| 1L. fresh open of the path serves | v1 |
| 1L. legacy replace after the reader closes | ok |
| 2. move the open file aside | ok |
| 2. move the new file into place | ok |
| 2. open reader then serves | v1 |
| 2. fresh open of the path serves | v2 |
| 2. delete the old file while still open | ok |
| 3. delete the open file | ok |
| 3. open reader then serves | v1 |
| 4. new reader on the new path serves | v2 |
| 4. old reader still serves | v1 |
| 4. delete the old file while the old reader is open | ok |
| 5. replace the pointer file by rename | ok |
| 5. open through the pointer serves | v2 |
| 5. old reader still serves | v1 |
| 5. delete v1 while the old reader is open | ok |

## postcard

| Step | Result |
|---|---|
| 1. rename new file over the open file | ok |
| 1. open reader then serves | v1 |
| 1. fresh open of the path serves | v2 |
| 1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file | ok |
| 1L. open reader then serves | v1 |
| 1L. fresh open of the path serves | v2 |
| 1L. legacy replace after the reader closes | error: NotFound (OS error 2) |
| 2. move the open file aside | ok |
| 2. move the new file into place | ok |
| 2. open reader then serves | v1 |
| 2. fresh open of the path serves | v2 |
| 2. delete the old file while still open | ok |
| 3. delete the open file | ok |
| 3. open reader then serves | v1 |
| 4. new reader on the new path serves | v2 |
| 4. old reader still serves | v1 |
| 4. delete the old file while the old reader is open | ok |
| 5. replace the pointer file by rename | ok |
| 5. open through the pointer serves | v2 |
| 5. old reader still serves | v1 |
| 5. delete v1 while the old reader is open | ok |

## redb

| Step | Result |
|---|---|
| 1. rename new file over the open file | ok |
| 1. open reader then serves | v1 |
| 1. fresh open of the path serves | v2 |
| 1L. legacy MoveFileExW(REPLACE_EXISTING) over the open file | error: PermissionDenied (OS error 5) |
| 1L. open reader then serves | v1 |
| 1L. fresh open of the path serves | v1 |
| 1L. legacy replace after the reader closes | ok |
| 2. move the open file aside | ok |
| 2. move the new file into place | ok |
| 2. open reader then serves | v1 |
| 2. fresh open of the path serves | v2 |
| 2. delete the old file while still open | ok |
| 3. delete the open file | ok |
| 3. open reader then serves | v1 |
| 4. new reader on the new path serves | v2 |
| 4. old reader still serves | v1 |
| 4. delete the old file while the old reader is open | ok |
| 5. replace the pointer file by rename | ok |
| 5. open through the pointer serves | v2 |
| 5. old reader still serves | v1 |
| 5. delete v1 while the old reader is open | ok |

