### Builds

One row per synthetic vocabulary, on the M8 machine. Build covers writing, flushing, fully validating and swapping in the file. The 100k index was kept from the D13 benchmark and not rebuilt.

| Requested terms | Distinct terms | Concepts | Generate s | Build s | File MiB | Peak resident MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1000000 | 876105 | 400241 | 3.3 | 8.9 | 269.3 | 1109 |
| 10000000 | 8320195 | 4000790 | 38.8 | 105.5 | 2449.0 | 9642 |
