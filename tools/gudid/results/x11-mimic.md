# X11: GUDID device identifiers, model and catalog numbers on MIMIC-IV-Note

Three exact-match vocabularies from one GUDID release, matched together in one `tools/mimic/run.py full` run over every note of MIMIC-IV-Note 2.2: medspaCy's tokenizer, Jaccard 1, window 5, minimum length 3, best match, QuickUMLS's stopwords, one span group with no cross-source mode. Task: [docs/tasks/X11-gudid-identifiers.md](../../../docs/tasks/X11-gudid-identifiers.md). Aggregate counts only: no note text, matched strings in context or MIMIC identifiers.

## Timing

| | |
|---|---|
| Full run, wall time | **23.4 minutes** (1405.8 s), 24 workers on 24 logical CPUs, three sources |
| X10, one source (GMDN) | 8.5 minutes, 24 workers |
| Throughput | 1,887 notes/s |
| Main process reading the CSV files | 239.5 s |
| First result | 5.1 s after launch |
| Peak memory, all workers together | 21,465 MiB private |
| The filters, over every match | 45.054 s |

| File | Notes | Characters | Worker seconds | Tokenizer share |
|---|---:|---:|---:|---:|
| discharge | 331,794 | 3,500,748,463 | 16,933.6 | 36% |
| radiology | 2,321,355 | 2,690,159,435 | 11,768.3 | 23% |

| Index | Build | Peak private | Index size | Concepts | Terms |
|---|---:|---:|---:|---:|---:|
| ids | 52.7 s | 5,253 MiB | 1,099.2 MiB | 5,295,312 | 6,841,725 |
| models | 31.8 s | 3,635 MiB | 617.2 MiB | 4,592,138 | 4,579,052 |
| catalog | 19.8 s | 2,071 MiB | 334.6 MiB | 2,697,252 | 2,696,539 |

## Totals

Raw counts every match. The model and catalog numbers are then filtered in two stages, each counted over every match: `after_number_filters` drops values made only of digits and punctuation with at most 4 digits (`1000`, `1.0`, `2-1`) and placeholders (`N/A`, `NA`); `filtered` also drops values with no digit at all (`AND`, `Left`, `WBC`), which some companies registered as model or catalog numbers.

| Source | Counted | Scope | Notes with a match | Mentions | Distinct concepts |
|---|---|---|---:|---:|---:|
| ids | raw | discharge | 0 (0.00%) | 0 | 0 |
| ids | raw | radiology | 0 (0.00%) | 0 | 0 |
| ids | raw | all | 0 (0.00%) | 0 | 0 |
| models | raw | discharge | 331,794 (100.00%) | 66,482,318 | 20,044 |
| models | raw | radiology | 2,314,870 (99.72%) | 53,143,737 | 9,950 |
| models | raw | all | 2,646,664 (99.76%) | 119,626,055 | 21,464 |
| models | after_number_filters | discharge | 331,794 (100.00%) | 53,961,985 | 9,943 |
| models | after_number_filters | radiology | 2,314,610 (99.71%) | 49,520,078 | 4,698 |
| models | after_number_filters | all | 2,646,404 (99.75%) | 103,482,063 | 11,139 |
| models | filtered | discharge | 284,114 (85.63%) | 1,083,735 | 6,832 |
| models | filtered | radiology | 397,481 (17.12%) | 830,331 | 2,558 |
| models | filtered | all | 681,595 (25.69%) | 1,914,066 | 7,861 |
| catalog | raw | discharge | 331,763 (99.99%) | 14,882,540 | 15,093 |
| catalog | raw | radiology | 1,606,136 (69.19%) | 5,246,980 | 6,342 |
| catalog | raw | all | 1,937,899 (73.04%) | 20,129,520 | 15,763 |
| catalog | after_number_filters | discharge | 331,658 (99.96%) | 8,262,069 | 6,125 |
| catalog | after_number_filters | radiology | 1,382,264 (59.55%) | 3,797,470 | 1,815 |
| catalog | after_number_filters | all | 1,713,922 (64.60%) | 12,059,539 | 6,662 |
| catalog | filtered | discharge | 230,517 (69.48%) | 489,507 | 5,324 |
| catalog | filtered | radiology | 68,767 (2.96%) | 117,004 | 1,282 |
| catalog | filtered | all | 299,284 (11.28%) | 606,511 | 5,829 |

Notes with an identifier match, by the device's issuing agency:

| Scope | Agency | Notes |
|---|---|---:|
| all | none | 0 |

What the filters dropped:

| Source | Filter | Concepts | Mentions |
|---|---|---:|---:|
| models | short_number | 10,321 | 15,321,556 |
| models | placeholder | 4 | 822,436 |
| models | no_digit | 3,278 | 101,567,997 |
| catalog | short_number | 9,097 | 7,247,176 |
| catalog | placeholder | 4 | 822,805 |
| catalog | no_digit | 833 | 11,453,028 |

## Device identifiers matched in at least 10 notes

No concepts, sorted by notes and then by value. Not listed: 0 more concepts at the minimum, with 0 mentions. Left out by the minimum: 0 concepts with 0 mentions.

None.

## Model numbers matched in at least 10 notes

The first 50 of 2,102 concepts, after the filters, sorted by notes and then by value. Not listed: 2,052 more concepts at the minimum, with 656,192 mentions. Left out by the minimum: 5,759 concepts with 13,477 mentions.

| Value | Companies | First companies | Notes | Mentions | Discharge notes | Radiology notes |
|---|---:|---|---:|---:|---:|---:|
| `CO2` | 3 | Darco (Europe) GmbH; HU-FRIEDY MFG. CO., LLC; MASIMO CORPORATION | 74,622 | 95,313 | 74,076 | 546 |
| `4 MM` | 1 | Heine Optotechnik GmbH & Co. KG | 64,397 | 82,269 | 6,970 | 57,427 |
| `8 mm` | 2 | 3M COMPANY; BERNARD CERVOS SOCIETE | 61,539 | 76,031 | 5,065 | 56,474 |
| `6 MM` | 1 | Heine Optotechnik GmbH & Co. KG | 52,826 | 67,193 | 5,707 | 47,119 |
| `9 mm` | 1 | BERNARD CERVOS SOCIETE | 36,945 | 45,276 | 3,605 | 33,340 |
| `T12` | 3 | COLTENE/WHALEDENT INC; CONVATEC, PURCHASING DEPARTMENT; HYCOR BIOMEDICAL LLC | 36,614 | 65,461 | 4,812 | 31,802 |
| `CL-102` | 1 | PLASDENT CORPORATION | 35,427 | 39,497 | 35,427 | 0 |
| `CL-101` | 1 | PLASDENT CORPORATION | 32,822 | 36,573 | 32,822 | 0 |
| `5 mL` | 3 | GOOD CLEAN LOVE, INC.; LEMER PAX; RITEDOSE PHARMACEUTICALS, LLC | 32,193 | 49,227 | 27,874 | 4,319 |
| `CL-100` | 2 | Care Living Diagnostics Inc.; PLASDENT CORPORATION | 29,088 | 32,269 | 29,088 | 0 |
| `10 mm` | 3 | 3M COMPANY; BERNARD CERVOS SOCIETE; Heine Optotechnik GmbH & Co. KG | 26,292 | 34,255 | 3,041 | 23,251 |
| `PO2` | 1 | Shenzhen Viatom Technology Co.,Ltd. | 26,158 | 41,127 | 26,118 | 40 |
| `T11` | 2 | A.B. DENTAL DEVICES LTD; COLTENE/WHALEDENT INC | 23,847 | 40,262 | 3,434 | 20,413 |
| `11 mm` | 1 | BERNARD CERVOS SOCIETE | 21,051 | 24,985 | 1,994 | 19,057 |
| `12 mm` | 1 | BERNARD CERVOS SOCIETE | 19,287 | 23,808 | 2,538 | 16,749 |
| `30 ML` | 1 | LANG DENTAL MANUFACTURING CO., INC. | 18,009 | 30,667 | 16,903 | 1,106 |
| `15 mL` | 3 | RITEDOSE PHARMACEUTICALS, LLC; Taub Products; Tyros Biopharma Inc | 17,494 | 25,264 | 13,545 | 3,949 |
| `A1C` | 1 | STRAUSS & CO - INDUSTRIAL DIAMONDS LTD | 16,703 | 21,060 | 16,650 | 53 |
| `10 mL` | 2 | AMS Denmark ApS; Biomedica Diagnostics Inc | 16,287 | 20,056 | 7,801 | 8,486 |
| `13 mm` | 1 | BERNARD CERVOS SOCIETE | 15,570 | 18,251 | 1,483 | 14,087 |
| `SpO2` | 1 | FORA CARE INC. | 15,461 | 20,574 | 15,364 | 97 |
| `2mm` | 5 | D.A.N.D METAL INDUSTRIES NORTH LTD; GLOBAL DENTAL TRANSFER LTD; MEDICAL SYSTEMS AND DEVICES INTERNATIONAL LTD | 15,159 | 18,462 | 13,713 | 1,446 |
| `T10` | 4 | A.B. DENTAL DEVICES LTD; COLTENE/WHALEDENT INC; CONVATEC, PURCHASING DEPARTMENT | 14,857 | 25,319 | 2,715 | 12,142 |
| `Series 4` | 1 | Tanda Beauty Canada, Inc | 13,174 | 23,832 | 376 | 12,798 |
| `A 1` | 1 | Alphadent NV | 12,413 | 13,340 | 4,901 | 7,512 |
| `15 mm` | 1 | BERNARD CERVOS SOCIETE | 12,386 | 14,423 | 1,854 | 10,532 |
| `14 mm` | 1 | BERNARD CERVOS SOCIETE | 11,949 | 14,123 | 1,210 | 10,739 |
| `2.5 mm` | 4 | BUNNELL, INCORPORATED; Eca Medical Instruments; Ovesco Endoscopy AG | 11,612 | 12,413 | 832 | 10,780 |
| `10 cm` | 1 | DEYMED Diagnostic s.r.o. | 11,119 | 12,779 | 3,341 | 7,778 |
| `100S` | 2 | PAC-DENT INTERNATIONAL INC; Shenzhen Kairuigeli Investment Consultant Co., Ltd. | 10,872 | 12,454 | 10,820 | 52 |
| `3 mL` | 4 | Chartwell Rx, LLC; LEMER PAX; Motilitycount ApS | 10,016 | 13,796 | 9,302 | 714 |
| `CM2` | 2 | HU-FRIEDY MFG. CO., LLC; SWEDEN & MARTINA SPA | 9,928 | 19,847 | 4,248 | 5,680 |
| `120S` | 2 | Beekley Corporation; KENTEC MEDICAL, INC. | 9,598 | 10,933 | 9,517 | 81 |
| `130S` | 1 | Beekley Corporation | 9,406 | 10,766 | 9,296 | 110 |
| `2 S` | 1 | A. TITAN INSTRUMENTS, INC. | 8,975 | 15,683 | 8,924 | 51 |
| `16 mm` | 1 | BERNARD CERVOS SOCIETE | 8,723 | 10,081 | 984 | 7,739 |
| `3mm` | 5 | D.A.N.D METAL INDUSTRIES NORTH LTD; GLOBAL DENTAL TRANSFER LTD; MEDICAL SYSTEMS AND DEVICES INTERNATIONAL LTD | 8,507 | 10,259 | 5,968 | 2,539 |
| `140S` | 2 | Premium Plus (Dongguan) Limited; Premium Plus International Limited | 8,400 | 9,626 | 8,329 | 71 |
| `1 cc` | 2 | Ossdsign AB; Stimlabs LLC | 8,384 | 8,976 | 266 | 8,118 |
| `1 mm` | 1 | Taub Products | 8,278 | 10,244 | 1,794 | 6,484 |
| `601B` | 1 | DEROYAL INDUSTRIES, INC. | 8,195 | 10,580 | 419 | 7,776 |
| `4mm` | 6 | D.A.N.D METAL INDUSTRIES NORTH LTD; GLOBAL DENTAL TRANSFER LTD; MEDICAL SYSTEMS AND DEVICES INTERNATIONAL LTD | 7,971 | 9,996 | 5,681 | 2,290 |
| `L1-2` | 1 | 3shape Trios A/S | 7,777 | 9,799 | 593 | 7,184 |
| `150S` | 1 | ZATTY INDUSTRIA COMERCIO IMPORTACAO E EXPORTACAO DE INSTRUMENTACAO CIRURGICA E ODONTOLOGICA LTDA | 7,559 | 8,672 | 7,465 | 94 |
| `600MG` | 1 | AMERICAN DIAGNOSTIC CORP | 7,526 | 9,123 | 7,515 | 11 |
| `10 cc` | 1 | Vivorte, Inc | 7,517 | 8,236 | 776 | 6,741 |
| `17 mm` | 1 | BERNARD CERVOS SOCIETE | 7,210 | 8,256 | 655 | 6,555 |
| `5 cc` | 1 | Vivorte, Inc | 7,037 | 7,745 | 492 | 6,545 |
| `18 mm` | 1 | BERNARD CERVOS SOCIETE | 6,782 | 7,753 | 1,022 | 5,760 |
| `500cc` | 1 | Suzhou Minhua Medical Apparatus Supplies Co., Ltd. | 6,683 | 7,463 | 6,639 | 44 |

## Catalog numbers matched in at least 10 notes

The first 50 of 1,228 concepts, after the filters, sorted by notes and then by value. Not listed: 1,178 more concepts at the minimum, with 111,300 mentions. Left out by the minimum: 4,601 concepts with 10,079 mentions.

| Value | Companies | First companies | Notes | Mentions | Discharge notes | Radiology notes |
|---|---:|---|---:|---:|---:|---:|
| `CO2` | 2 | Darco (Europe) GmbH; HU-FRIEDY MFG. CO., LLC | 74,669 | 95,405 | 74,119 | 550 |
| `CL-102` | 1 | PLASDENT CORPORATION | 35,427 | 39,497 | 35,427 | 0 |
| `CL-101` | 1 | PLASDENT CORPORATION | 32,822 | 36,573 | 32,822 | 0 |
| `CL-100` | 1 | PLASDENT CORPORATION | 29,088 | 32,269 | 29,088 | 0 |
| `T11` | 1 | A.B. DENTAL DEVICES LTD | 23,847 | 40,262 | 3,434 | 20,413 |
| `A1C` | 1 | STRAUSS & CO - INDUSTRIAL DIAMONDS LTD | 16,703 | 21,060 | 16,650 | 53 |
| `T10` | 1 | A.B. DENTAL DEVICES LTD | 14,857 | 25,319 | 2,715 | 12,142 |
| `A 1` | 1 | Alphadent NV | 13,148 | 14,182 | 4,972 | 8,176 |
| `325-650` | 1 | MELPEX BEAUTY INSTRUMENTS | 12,070 | 14,614 | 12,070 | 0 |
| `CM2` | 2 | HU-FRIEDY MFG. CO., LLC; SWEDEN & MARTINA SPA | 9,928 | 19,847 | 4,248 | 5,680 |
| `120S` | 1 | KENTEC MEDICAL, INC. | 9,598 | 10,933 | 9,517 | 81 |
| `130S` | 1 | Beekley Corporation | 9,406 | 10,766 | 9,296 | 110 |
| `601B` | 1 | DEROYAL INDUSTRIES, INC. | 8,195 | 10,580 | 419 | 7,776 |
| `600MG` | 1 | AMERICAN DIAGNOSTIC CORP | 7,570 | 9,175 | 7,559 | 11 |
| `000-100` | 1 | AMERICAN ORTHODONTICS CORPORATION | 5,933 | 7,541 | 5,933 | 0 |
| `EOS-1` | 1 | Fehling Instruments GmbH & Co. KG | 5,338 | 5,724 | 5,338 | 0 |
| `Q16` | 1 | HARDY DIAGNOSTICS | 4,684 | 4,685 | 46 | 4,638 |
| `602B` | 1 | DEROYAL INDUSTRIES, INC. | 4,475 | 5,301 | 191 | 4,284 |
| `D 50` | 1 | MEDENTiKA GmbH | 4,336 | 7,200 | 4,336 | 0 |
| `Q12` | 1 | HARDY DIAGNOSTICS | 4,270 | 5,155 | 4,266 | 4 |
| `180S` | 1 | MEDEGEN MEDICAL PRODUCTS, LLC | 3,824 | 4,413 | 3,793 | 31 |
| `OM2` | 1 | Edwards Lifesciences LLC | 2,844 | 4,950 | 2,702 | 142 |
| `TCO2` | 1 | Darco (Europe) GmbH | 2,784 | 2,910 | 2,784 | 0 |
| `10mL` | 1 | SHANDONG HUGE DENTAL MATERIAL CORPORATION | 2,586 | 2,926 | 2,502 | 84 |
| `800-160` | 1 | MARINA MEDICAL INSTRUMENTS, INC. | 2,481 | 2,746 | 2,481 | 0 |
| `R 20` | 1 | MEDENTiKA GmbH | 2,435 | 2,628 | 2,435 | 0 |
| `ALT-30` | 1 | TOOLS FOR SURGERY, LLC | 2,319 | 2,416 | 2,319 | 0 |
| `MCG-50` | 1 | GBUK GROUP LIMITED | 2,212 | 2,248 | 2,212 | 0 |
| `Q10` | 1 | HARDY DIAGNOSTICS | 2,161 | 3,798 | 2,158 | 3 |
| `E 400` | 1 | MEDENTiKA GmbH | 1,951 | 3,268 | 1,951 | 0 |
| `P 4` | 1 | Alphadent NV | 1,930 | 2,440 | 1,566 | 364 |
| `100CC` | 1 | MONARCH MOLDING, INC. | 1,876 | 2,013 | 1,595 | 281 |
| `50-100` | 1 | AMBLER SURGICAL CORP. | 1,816 | 2,587 | 1,809 | 7 |
| `200-200` | 2 | Hayden Medical, Inc.; INTEGRA LIFESCIENCES PRODUCTION CORPORATION | 1,725 | 2,037 | 1,725 | 0 |
| `500-50` | 1 | TELEFLEX INCORPORATED | 1,666 | 2,148 | 1,666 | 0 |
| `500-125` | 1 | INTEGRA LIFESCIENCES PRODUCTION CORPORATION | 1,607 | 1,884 | 1,607 | 0 |
| `98-100` | 1 | AMBLER SURGICAL CORP. | 1,549 | 1,590 | 1,544 | 5 |
| `N-25` | 1 | STRYKER SUSTAINABILITY SOLUTIONS, INC. | 1,523 | 1,558 | 1,523 | 0 |
| `MM2` | 1 | HU-FRIEDY MFG. CO., LLC | 1,508 | 4,477 | 239 | 1,269 |
| `AT 50` | 1 | MEDENTiKA GmbH | 1,467 | 1,637 | 1,257 | 210 |
| `5ml` | 1 | Rizhao HuGe Biomaterials Company, Ltd. | 1,433 | 1,739 | 1,386 | 47 |
| `NS1` | 1 | NFANT LABS LLC | 1,400 | 1,479 | 1,400 | 0 |
| `97-100` | 1 | AMBLER SURGICAL CORP. | 1,356 | 1,377 | 1,351 | 5 |
| `200-300` | 5 | APX OPHTHALMOLOGY LTD; Hayden Medical, Inc.; INTEGRA LIFESCIENCES PRODUCTION CORPORATION | 1,345 | 1,729 | 1,333 | 12 |
| `80-400` | 1 | AMBLER SURGICAL CORP. | 1,285 | 1,491 | 1,285 | 0 |
| `200CC` | 1 | MONARCH MOLDING, INC. | 1,267 | 1,359 | 1,216 | 51 |
| `N-6` | 1 | LASCHAL SURGICAL INSTRUMENTS, INC | 1,226 | 1,266 | 1,226 | 0 |
| `R18` | 2 | HARDY DIAGNOSTICS; HU-FRIEDY MFG. CO., LLC | 1,226 | 1,370 | 1,226 | 0 |
| `20U` | 1 | Palmero Healthcare LLC | 1,133 | 1,423 | 1,133 | 0 |
| `96-100` | 1 | AMBLER SURGICAL CORP. | 1,124 | 1,137 | 1,120 | 4 |

## What a match means

- Every window of up to 5 tokens is a candidate (`ignore_syntax`), so a value that is one number token, such as a 14-digit GS1 ID or `12345`, can match, and so can values with slashes (`AB/12`).
- Matching is exact and ignores case: the indexes are lowercased.
- A GS1 ID matches alone, after `(01)` and inside `(01)…(17)…` barcode text, because the tokenizer splits the brackets off. A 12-digit UPC form isn't in the index (decision 3).
- A HIBCC ID matches with or without the `+` a barcode prints, and when followed by `/` and more characters.
- Hyphens and dots inside a value are fine (`VX-5076-52`, `QX.4417`).
- A value of more than 5 tokens, such as `AA-1-BB-2-CC-3-DD` (13 tokens), can't match whole at window 5.

## For the paper

- **A worked example of several sources.** Three vocabularies from one GUDID release, 14,117,316 terms together, with different concept schemes (a device per `PrimaryDI` for the identifiers, a value per model or catalog number) and their own categories (ID type and agency, companies), matched in one pass over all 2,653,149 MIMIC-IV notes in 23.4 minutes with 24 workers: every note is tokenized once, for all three. X10 matched one vocabulary, GMDN's device names, in 8.5 minutes on the same machine. The output keeps the sources apart: each match carries its source's name, and its `qualified_id` is `source:concept_id`. Each source finds what it would find alone (a test in `tools/mimic/tests` checks this), and a value that two sources match on the same span, such as a number that is both a model and a catalog number, counts for both.
- **No MIMIC-IV note contains a GUDID device identifier.** None of the 6,841,725 identifiers in the release appears, as published, in any of the 2,653,149 notes, with the span rules off so that a 14-digit GS1 ID can match. De-identified public notes can't show how often device identifiers are written in clinical text, which is the question for the Veterans Affairs run. This replaces X10's scan of 2,000 notes.
- **A model or catalog number alone doesn't identify a device in clinical text.** Matched exactly, ignoring case, they are found in most notes: share of notes with a match, raw: models 99.8%, catalog 73.0%. Many are ordinary words that companies registered as numbers, such as `AND`, `Left` and `Normal`; after dropping short numbers and placeholders: models 99.7%, catalog 64.6%. Requiring a digit leaves models 25.7%, catalog 11.3%, and the most frequent remaining values are clinical shorthand rather than devices (models: `CO2`, `4 MM`, `8 mm`, `6 MM`, `9 mm`; catalog: `CO2`, `CL-102`, `CL-101`, `CL-100`, `T11`). A number would need context, such as a company or brand name nearby, to count as a device.
- **Cleaning up after matching is practical.** Every value was indexed, short numbers, placeholders and words included, and filtered after matching. The three filters removed these shares of the mentions: models 98.4% of 119,626,055, catalog 97.0% of 20,129,520. Applying them and recounting every stage over every match of the run took 45.054 s. The digit rule was added after the first tables were seen, without rebuilding an index or rerunning the match: a researcher can match everything once and try cleaning rules afterwards, rather than deciding before the build what to leave out.

## Provenance

- Commit `eff63a82968f78e195068d04486a421d2e165339`
- Wheel `mantis_extractor-0.0.3-cp311-abi3-win_amd64.whl`, SHA-256 `14d1e3fdd45cb6598ca55cfefc2b5e484a5268a300cbbb667a2cee7b09a6fa73`
- GUDID release `AccessGUDID_Delimited_Full_Release_20261201`, downloaded 2026-12-09; `identifiers.txt` SHA-256 `f3178aefa142ca7719b7dd683fcf952afd40095b247713e74fdd02ee7fe858a2`, `device.txt` SHA-256 `d517450c33b31976eb6cc46a8a87be9acd114e2517fdbc27709a30d4bf449b2a`
- MIMIC-IV-Note 2.2 `discharge.csv`: 331,794 notes, SHA-256 `680931c98008df884311d75310cdb86e2e51ec5226ceadf34405ff08131dba22`
- MIMIC-IV-Note 2.2 `radiology.csv`: 2,321,355 notes, SHA-256 `59567dd6db62ced04d9d7aa565accd21e0aa4a7c53d01064b6939d60d086fa55`
- python 3.12.16, mantis-extractor 0.0.3, spacy 3.8.18, medspacy 1.3.1, rustc rustc 1.100.1 (20ddd0171 2026-11-25)
- Intel i9-12900K, 128 GB RAM, Windows 11 Pro; run started 2026-12-23T00:52:31Z

Commands, with local paths as `$MIMIC`, `$GUDID`, `$WHEEL` and `$CLI` (the release CLI, given as an absolute path):

```console
cargo build --release --bin mantis-extractor
uv run --no-sync maturin build --release --locked
python -m pip install --no-deps --force-reinstall $WHEEL  # in mantis-compare-p6
cp $GUDID/identifiers.txt $GUDID/device.txt tools/gudid/data/
python tools/gudid/split_device.py tools/gudid/data/device.txt tools/gudid/data
python tools/retrieval-eval/measure_command.py --label x11-ids-build --out target/gudid/build-ids.json --stdout target/gudid/build-ids.log -- $CLI build --mapping tools/gudid/mappings/identifiers.toml --output target/gudid/identifiers.mantis --source-name ids --lowercase
python tools/retrieval-eval/measure_command.py --label x11-models-build --out target/gudid/build-models.json --stdout target/gudid/build-models.log -- $CLI build --mapping tools/gudid/mappings/models.toml --output target/gudid/models.mantis --source-name models --lowercase
python tools/retrieval-eval/measure_command.py --label x11-catalog-build --out target/gudid/build-catalog.json --stdout target/gudid/build-catalog.log -- $CLI build --mapping tools/gudid/mappings/catalog.toml --output target/gudid/catalog.mantis --source-name catalog --lowercase
cp target/mimic/inputs.json target/gudid-mimic/inputs.json  # X1's counts and hashes, rechecked
python tools/mimic/run.py full --mimic-dir $MIMIC --work target/gudid-mimic --mantis-index ids=target/gudid/identifiers.mantis --mantis-index models=target/gudid/models.mantis --mantis-index catalog=target/gudid/catalog.mantis --threshold 1.0 --ignore-syntax --workers 24 --estimate 1200
python tools/gudid/ids_report.py write --work target/gudid-mimic --build target/gudid --gudid tools/gudid/data --wheel $WHEEL --release <release> --downloaded <date> --machine <machine> --commit <the run's commit>
python tools/gudid/ids_report.py check
```

GUDID data from AccessGUDID (https://accessgudid.nlm.nih.gov), by NLM and FDA. These results use publicly available data from NLM; NLM is not responsible for them.
