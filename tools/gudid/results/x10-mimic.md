# X10: GMDN device names on MIMIC-IV-Note

The GMDN worked example's index ([docs/examples/gmdn](../../../docs/examples/gmdn/README.md)) on every note of MIMIC-IV-Note 2.2, through `tools/mimic/run.py full`: medspaCy's tokenizer, Jaccard 0.9, window 5, minimum length 3, best match, QuickUMLS's stopwords. Task: [docs/tasks/X10-gmdn-example.md](../../../docs/tasks/X10-gmdn-example.md). Aggregate counts only: no note text, matched strings or MIMIC identifiers.

## Timing

| | |
|---|---|
| Index build | 6.4 s, peak private 31 MiB, index 8.9 MiB, 13,720 concepts, 13,719 terms |
| Full run, wall time | **8.5 minutes** (510.8 s), 24 workers on 24 logical CPUs |
| Throughput | 5,194 notes/s |
| Main process reading the CSV files | 99.3 s |
| First result | 4.6 s after launch |
| Peak memory, all workers together | 21,223 MiB private |

| File | Notes | Characters | Worker seconds | Tokenizer share |
|---|---:|---:|---:|---:|
| discharge | 331,794 | 3,500,748,463 | 7,580.0 | 75% |
| radiology | 2,321,355 | 2,690,159,435 | 4,125.4 | 53% |

## Totals

Every match counts here, including codes under the minimum.

| Scope | Notes | Notes with a match | Mentions | Distinct codes | Errors |
|---|---:|---:|---:|---:|---:|
| discharge | 331,794 | 17,467 (5.3%) | 26,202 | 172 | 0 |
| radiology | 2,321,355 | 32,919 (1.4%) | 57,326 | 113 | 0 |
| all | 2,653,149 | 50,386 (1.9%) | 83,528 | 208 | 0 |

## Devices matched in at least 10 notes

92 codes, sorted by notes and then by code. Left out by the minimum: 116 codes with 345 mentions. Notes are distinct notes with at least one match, over both files.

| GMDN code | Preferred term | Status | Implantable | Notes | Mentions | Discharge notes | Radiology notes |
|---:|---|---|---|---:|---:|---:|---:|
| 13910 | Silk suture | Active | yes | 7,480 | 7,771 | 149 | 7,331 |
| 35419 | Gastrostomy tube | Active | yes | 6,695 | 13,161 | 1,359 | 5,336 |
| 31266 | Incentive spirometer | Active |  | 6,656 | 7,446 | 6,654 | 2 |
| 10696 | Biliary drain | Active | yes | 6,432 | 13,981 | 1,764 | 4,668 |
| 37482 | Pleural catheter | Active |  | 3,387 | 4,335 | 631 | 2,756 |
| 16367 | Dental amalgam | Active |  | 2,958 | 4,362 | 449 | 2,509 |
| 47656 | Gastrojejunostomy tube | Active | yes | 2,448 | 5,539 | 342 | 2,106 |
| 45694 | Ventriculoperitoneal shunt | Active | yes | 2,152 | 2,854 | 472 | 1,680 |
| 38564 | Jejunostomy tube | Active | yes | 2,132 | 4,114 | 569 | 1,563 |
| 17649 | Gastric band | Active | yes | 1,877 | 3,329 | 748 | 1,129 |
| 10735 | Nephrostomy catheter | Active |  | 1,869 | 3,728 | 164 | 1,705 |
| 36340 | Intra-aortic balloon pump | Active |  | 1,864 | 2,364 | 414 | 1,450 |
| 34958 | Aneurysm clip | Active | yes | 1,073 | 1,469 | 170 | 903 |
| 35375 | Stopcock | Active |  | 620 | 708 | 124 | 496 |
| 47613 | Endobronchial valve | Active | yes | 388 | 691 | 77 | 311 |
| 34864 | Adhesive bandage | Active |  | 385 | 390 | 364 | 21 |
| 45564 | Nasal inhaler | Active |  | 364 | 637 | 364 | 0 |
| 33428 | ENT forceps | Obsolete |  | 343 | 344 | 5 | 338 |
| 14221 | Nasogastric feeding tube | Active |  | 318 | 336 | 70 | 248 |
| 45607 | Pulse oximeter | Active |  | 274 | 308 | 139 | 135 |
| 46332 | Skin stapler | Obsolete |  | 208 | 221 | 12 | 196 |
| 45577 | Mitral annuloplasty ring | Obsolete |  | 195 | 218 | 190 | 5 |
| 37521 | Razor blade | Active |  | 191 | 302 | 143 | 48 |
| 10667 | Cast boot | Active |  | 190 | 273 | 190 | 0 |
| 35307 | Wrist restraint | Obsolete |  | 168 | 188 | 166 | 2 |
| 34926 | Ureteral catheter | Active |  | 161 | 198 | 55 | 106 |
| 34867 | Bedpan | Active |  | 152 | 166 | 152 | 0 |
| 61520 | Peritoneal drainage catheter | Active |  | 147 | 200 | 26 | 121 |
| 36250 | Inflatable penile prosthesis | Active | yes | 145 | 156 | 142 | 3 |
| 32526 | Tuning fork | Active |  | 139 | 144 | 139 | 0 |
| 35039 | Epicardial pacing lead | Active | yes | 117 | 118 | 12 | 105 |
| 32556 | Depth electrode | Active |  | 110 | 223 | 47 | 63 |
| 11474 | Electromyograph | Active |  | 104 | 123 | 101 | 3 |
| 35321 | Bed scale | Active |  | 98 | 103 | 98 | 0 |
| 32885 | Wire cutter | Obsolete |  | 97 | 125 | 97 | 0 |
| 33843 | Polysomnograph | Active |  | 95 | 106 | 95 | 0 |
| 61257 | Antiperspirant | Active |  | 93 | 107 | 4 | 89 |
| 31965 | Rectal probe | Obsolete |  | 89 | 91 | 15 | 74 |
| 11028 | Cotton ball | Obsolete |  | 85 | 112 | 80 | 5 |
| 30075 | Headphones | Active |  | 84 | 90 | 78 | 6 |
| 33794 | Tympanostomy tube | Active | yes | 80 | 109 | 66 | 14 |
| 16763 | Intracranial pressure monitor | Active |  | 72 | 91 | 16 | 56 |
| 12082 | Ice bag | Active |  | 65 | 65 | 65 | 0 |
| 13586 | Arteriovenous shunt | Active,Obsolete | yes | 63 | 71 | 13 | 50 |
| 41550 | Hand sanitizer | Active |  | 61 | 83 | 60 | 1 |
| 44866 | Wound measure | Active |  | 60 | 65 | 55 | 5 |
| 17845 | Partial denture | Active |  | 59 | 68 | 50 | 9 |
| 34017 | Sternal fixation device | Active | yes | 58 | 59 | 8 | 50 |
| 11467 | Electroencephalograph | Active |  | 57 | 70 | 55 | 2 |
| 35260 | Cervical cerclage | Obsolete |  | 56 | 81 | 43 | 13 |
| 46372 | Scrotal support | Active |  | 56 | 67 | 55 | 1 |
| 36985 | Reclining chair | Active |  | 52 | 53 | 50 | 2 |
| 60477 | Bone biopsy needle | Active |  | 50 | 58 | 0 | 50 |
| 35670 | Total shoulder prosthesis | Active | yes | 48 | 51 | 2 | 46 |
| 47788 | Spiral blade | Active | yes | 45 | 55 | 35 | 10 |
| 37576 | Artificial saliva | Active |  | 42 | 54 | 42 | 0 |
| 31059 | Raised toilet seat | Active |  | 38 | 43 | 38 | 0 |
| 60501 | Tendon graft | Active | yes | 38 | 51 | 17 | 21 |
| 10741 | Pericardiocentesis catheter | Active |  | 36 | 40 | 6 | 30 |
| 44237 | Eye lubricant | Active |  | 36 | 47 | 36 | 0 |
| 47021 | Inflatable bone tamp | Active |  | 32 | 32 | 0 | 32 |
| 33187 | Femur intramedullary nail | Active | yes | 31 | 36 | 23 | 8 |
| 35374 | Stockinette | Active |  | 31 | 37 | 30 | 1 |
| 10535 | Medicine cabinet | Active |  | 30 | 31 | 30 | 0 |
| 10678 | Catheter introducer | Obsolete |  | 30 | 31 | 0 | 30 |
| 16759 | Room humidifier | Active |  | 30 | 34 | 30 | 0 |
| 38152 | Tibia intramedullary nail | Active | yes | 29 | 34 | 29 | 0 |
| 34868 | Bedrail | Active |  | 28 | 28 | 26 | 2 |
| 41435 | Foot orthosis | Active |  | 27 | 36 | 27 | 0 |
| 14094 | Tracheostomy tube cuff | Active |  | 26 | 29 | 6 | 20 |
| 35122 | Metered dose inhaler | Active |  | 24 | 29 | 24 | 0 |
| 47939 | Bone autograft | Active | yes | 23 | 24 | 21 | 2 |
| 48163 | Pectoral implant | Active | yes | 23 | 24 | 13 | 10 |
| 61523 | Lumboperitoneal shunt | Active | yes | 22 | 30 | 10 | 12 |
| 15270 | Sump drain | Active |  | 21 | 30 | 12 | 9 |
| 15839 | Hamper | Active |  | 21 | 22 | 17 | 4 |
| 35429 | Sharps container | Active |  | 20 | 25 | 20 | 0 |
| 46585 | Tibial insert | Active | yes | 20 | 23 | 19 | 1 |
| 36020 | Scale weight | Active |  | 19 | 20 | 19 | 0 |
| 35563 | Bariatric bed | Active |  | 18 | 22 | 18 | 0 |
| 47804 | Implantable cardiac monitor | Active | yes | 18 | 18 | 9 | 9 |
| 34919 | Intra-aortic balloon catheter | Active |  | 17 | 19 | 1 | 16 |
| 13836 | Needle stylet | Obsolete |  | 16 | 16 | 0 | 16 |
| 31328 | Endobronchial tube | Active |  | 16 | 18 | 2 | 14 |
| 35063 | Eye mask | Active |  | 16 | 16 | 16 | 0 |
| 58228 | Bicompartmental knee prosthesis | Active | yes | 16 | 17 | 1 | 15 |
| 16616 | Medicine bottle | Active |  | 15 | 15 | 15 | 0 |
| 35586 | Hand rail | Active |  | 14 | 15 | 14 | 0 |
| 16906 | Stair chair | Active |  | 13 | 17 | 13 | 0 |
| 12292 | Laryngectomy tube | Active |  | 11 | 22 | 10 | 1 |
| 13894 | Suture removal kit | Active |  | 11 | 11 | 2 | 9 |
| 35304 | Arm restraint | Obsolete |  | 10 | 10 | 10 | 0 |

## For the paper

- **Speed for research iteration.** A public, non-UMLS vocabulary went from a downloaded file to results on all 2,653,149 MIMIC-IV notes in under ten minutes: 6.4 s to build the index and 8.5 minutes to match every note with 24 workers. A researcher can change the vocabulary or its mapping and see the effect on a whole corpus the same afternoon.
- **Reproducible by others.** Every input is public or available under a data use agreement: GUDID's `gmdnTerms.txt` from AccessGUDID, and MIMIC-IV-Note 2.2 from PhysioNet. The mapping, the commands and this report are in the repository, so anyone with MIMIC access can repeat the run.
- **Variant forms were not handled.** The mapping uses GMDN preferred terms exactly as GUDID publishes them. About half of them carry comma qualifiers, such as "Dental appliance fabrication material, ceramic" or "Breast pump, electric", and clinical text rarely writes them that way. Abbreviations and shorthand ("PICC line", "G-tube", "Foley") and names longer than the matching window were not handled either. Writing such variants as more terms for the same code, in a step before the index is built, is future work, and would raise coverage beyond the 1.9% of notes matched here.
- **Next: Veterans Affairs data.** The authors plan to repeat this in Veterans Affairs clinical text with other GUDID files, such as the device identifiers, to see how prevalent they are. In MIMIC-IV, none of GUDID's device identifiers appears in any note ([X11](x11-mimic.md), all 2.65 million notes, exact matching), so de-identified public notes can't answer that question.

## Provenance

- Commit `e785eb019aed07fe722b042182738c746e100dc3`
- Wheel `mantis_extractor-0.0.3-cp311-abi3-win_amd64.whl`, SHA-256 `2187c7bc728bf2e5cb105eecd058784ea9df18f54d302cb24b60de81f6b22806`
- GUDID release `AccessGUDID_Delimited_Full_Release_20261201`, downloaded 2026-12-09; `gmdnTerms.txt` SHA-256 `a9b711193f34c5b0aa2b6d631874342bfc77416a2baa75866a39a45a753df321`
- MIMIC-IV-Note 2.2 `discharge.csv`: 331,794 notes, SHA-256 `680931c98008df884311d75310cdb86e2e51ec5226ceadf34405ff08131dba22`
- MIMIC-IV-Note 2.2 `radiology.csv`: 2,321,355 notes, SHA-256 `59567dd6db62ced04d9d7aa565accd21e0aa4a7c53d01064b6939d60d086fa55`
- python 3.12.16, mantis-extractor 0.0.3, spacy 3.8.18, medspacy 1.3.1, rustc rustc 1.100.1 (20ddd0171 2026-11-25)
- Intel i9-12900K, 128 GB RAM, Windows 11 Pro; run started 2026-12-22T23:18:26Z

Commands, with local paths as `$MIMIC`, `$GUDID` and `$WHEEL`:

```console
cargo build --release --bin mantis-extractor
uv run --no-sync maturin build --release --locked
python -m pip install --no-deps --force-reinstall $WHEEL  # in mantis-compare-p6
python tools/retrieval-eval/measure_command.py --label x10-gmdn-build --out target/gmdn/build.json --stdout target/gmdn/build.log -- target/release/mantis-extractor build --mapping docs/examples/gmdn/gmdn.toml --output target/gmdn/gmdn.mantis --source-name gmdn --lowercase
cp target/mimic/inputs.json target/gmdn-mimic/inputs.json  # X1's counts and hashes, rechecked
python tools/mimic/run.py full --mimic-dir $MIMIC --work target/gmdn-mimic --mantis-index target/gmdn/gmdn.mantis --threshold 0.9 --workers 24 --estimate 1200
python tools/gudid/gmdn_report.py write --work target/gmdn-mimic --gmdn-terms $GUDID/gmdnTerms.txt --build target/gmdn --wheel $WHEEL --release <release> --downloaded <date> --machine <machine> --commit <the run's commit>
python tools/gudid/gmdn_report.py check
```

GMDN® is a registered trademark of the GMDN Agency (https://www.gmdnagency.org), which owns the copyright and database rights in GMDN terms. They are published in GUDID, through AccessGUDID (https://accessgudid.nlm.nih.gov), by NLM and FDA, under licence from the GMDN Agency. These results use publicly available data from NLM; NLM is not responsible for them.
