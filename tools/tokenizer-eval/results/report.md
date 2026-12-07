# M3.5 tokenizer evidence: results

500 MedMentions documents, seed 35 (IDs in [sample.json](sample.json)). en_core_web_sm 3.8.0 on spaCy 3.8.7, Python 3.11.9. Character offsets throughout. Gold recall is a rough indicator of how tokenization affects matching, **not** a benchmark of the product: the vocabulary is built from the gold mention strings themselves.

## Token agreement with spaCy

Boundaries are token starts and ends. Internal boundaries have non-whitespace text on both sides, so they exclude the cuts every tokenizer makes at whitespace.

| Tokenizer | Tokens | spaCy tokens reproduced | Boundary P | Boundary R | Internal P | Internal R |
|---|---:|---:|---:|---:|---:|---:|
| spaCy en_core_web_sm | 136,638 | 100% |  |  |  |  |
| B: SimpleTokenizer (UAX #29) | 139,237 | 98.59% | 98.91% | 99.93% | 88.86% | 99.25% |
| A: HF Whitespace | 140,677 | 95.76% | 97.81% | 99.38% | 78.73% | 93.04% |
| A: HF BertPreTokenizer | 142,303 | 97.80% | 97.77% | 99.98% | 79.48% | 99.73% |

## Gold mentions that start and end on token boundaries

A mention can only be matched exactly if both its ends fall on token boundaries.

| Tokenizer | st21pv aligned (22,718) | start | end | full aligned (39,987) | start | end |
|---|---:|---:|---:|---:|---:|---:|
| spaCy en_core_web_sm | 99.85% | 100.00% | 99.85% | 99.89% | 100.00% | 99.89% |
| B: SimpleTokenizer (UAX #29) | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |
| A: HF Whitespace | 99.85% | 100.00% | 99.85% | 99.89% | 100.00% | 99.89% |
| A: HF BertPreTokenizer | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% | 100.00% |

## Tokenization speed

Rough single-run measure: one untimed warm-up pass, then one timed pass over the sample on one thread, same machine. spaCy is timed in Python; the full pipeline (tagger, parser and so on) is shown only for context.

| Tokenizer | Documents/s | Tokens | Seconds |
|---|---:|---:|---:|
| spaCy tokenizer only | 1,944 | 136,638 | 0.257 |
| spaCy full pipeline (context) | 34 | 136,638 | 14.848 |
| A: HF BertPreTokenizer | 5,314 | 142,303 | 0.094 |
| A: HF Whitespace | 11,982 | 140,677 | 0.042 |
| B: SimpleTokenizer (UAX #29) | 39,166 | 139,237 | 0.013 |

## Matching

Same vocabulary and options for every tokenizer; only the tokens differ. Groups are keyed by character span; equal groups have the same span and concept set.

### Run `syntax`: syntax rules on (B and A have no POS tags)

| Candidate vs reference | Ref groups | Cand groups | Equal | Same span, other concepts | Only ref | Only cand |
|---|---:|---:|---:|---:|---:|---:|
| spaCy tokens, no POS/lemma vs spacy | 44,499 | 44,913 | 44,248 | 0 | 251 | 665 |
| B: SimpleTokenizer (UAX #29) vs spacy | 44,499 | 45,176 | 43,730 | 0 | 769 | 1,446 |
| A: HF Whitespace vs spacy | 44,499 | 45,220 | 43,686 | 0 | 813 | 1,534 |
| A: HF BertPreTokenizer vs spacy | 44,499 | 45,221 | 43,687 | 0 | 812 | 1,534 |
| B: SimpleTokenizer (UAX #29) vs spacy-nopos | 44,913 | 45,176 | 44,392 | 0 | 521 | 784 |
| A: HF Whitespace vs spacy-nopos | 44,913 | 45,220 | 44,346 | 0 | 567 | 874 |
| A: HF BertPreTokenizer vs spacy-nopos | 44,913 | 45,221 | 44,347 | 0 | 566 | 874 |

Gold recall (st21pv, exact span and made-up ID):

| Tokens | Recalled | Recall |
|---|---:|---:|
| spaCy en_core_web_sm | 20,303 / 22,718 | 89.37% |
| spaCy tokens, no POS/lemma | 20,374 / 22,718 | 89.68% |
| B: SimpleTokenizer (UAX #29) | 20,161 / 22,718 | 88.74% |
| A: HF Whitespace | 20,080 / 22,718 | 88.39% |
| A: HF BertPreTokenizer | 20,080 / 22,718 | 88.39% |

- B: SimpleTokenizer (UAX #29): only spaCy: `insecticidal` [250, 262) in 26864880; `O. surinamensis` [835, 850) in 26864880; `T. confusum` [855, 866) in 26864880
  only candidate: `The insecticidal` [246, 262) in 26864880; `surinamensis` [838, 850) in 26864880; `before surgery` [1457, 1471) in 26883265
- A: HF Whitespace: only spaCy: `insecticidal` [250, 262) in 26864880; `O. surinamensis` [835, 850) in 26864880; `T. confusum` [855, 866) in 26864880
  only candidate: `The insecticidal` [246, 262) in 26864880; `surinamensis` [838, 850) in 26864880; `before surgery` [1457, 1471) in 26883265
- A: HF BertPreTokenizer: only spaCy: `insecticidal` [250, 262) in 26864880; `O. surinamensis` [835, 850) in 26864880; `T. confusum` [855, 866) in 26864880
  only candidate: `The insecticidal` [246, 262) in 26864880; `surinamensis` [838, 850) in 26864880; `before surgery` [1457, 1471) in 26883265

### Run `ignore-syntax`: ignore_syntax = true

| Candidate vs reference | Ref groups | Cand groups | Equal | Same span, other concepts | Only ref | Only cand |
|---|---:|---:|---:|---:|---:|---:|
| spaCy tokens, no POS/lemma vs spacy | 48,301 | 48,301 | 48,301 | 0 | 0 | 0 |
| B: SimpleTokenizer (UAX #29) vs spacy | 48,301 | 48,416 | 48,031 | 0 | 270 | 385 |
| A: HF Whitespace vs spacy | 48,301 | 48,429 | 48,042 | 0 | 259 | 387 |
| A: HF BertPreTokenizer vs spacy | 48,301 | 48,444 | 48,060 | 0 | 241 | 384 |

Gold recall (st21pv, exact span and made-up ID):

| Tokens | Recalled | Recall |
|---|---:|---:|
| spaCy en_core_web_sm | 20,529 / 22,718 | 90.36% |
| spaCy tokens, no POS/lemma | 20,529 / 22,718 | 90.36% |
| B: SimpleTokenizer (UAX #29) | 20,487 / 22,718 | 90.18% |
| A: HF Whitespace | 20,464 / 22,718 | 90.08% |
| A: HF BertPreTokenizer | 20,469 / 22,718 | 90.10% |

- B: SimpleTokenizer (UAX #29): only spaCy: `male` [1744, 1748) in 27235824; `-related` [1800, 1808) in 27242865; `TRPV1-,` [653, 660) in 27252474
  only candidate: `related` [1801, 1808) in 27242865; `TRPV1` [653, 658) in 27252474; `TRPV4` [661, 666) in 27252474
- A: HF Whitespace: only spaCy: `-related` [1800, 1808) in 27242865; `ClinicalTrial.gov` [1797, 1814) in 27246120; `Na+` [40, 43) in 27252474
  only candidate: `related` [1801, 1808) in 27242865; `ClinicalTrial` [1797, 1810) in 27246120; `Na(+))` [338, 344) in 27252474
- A: HF BertPreTokenizer: only spaCy: `-related` [1800, 1808) in 27242865; `ClinicalTrial.gov` [1797, 1814) in 27246120; `TRPV1-,` [653, 660) in 27252474
  only candidate: `related` [1801, 1808) in 27242865; `ClinicalTrial` [1797, 1810) in 27246120; `TRPV1` [653, 658) in 27252474

## Disagreement categories

Text is cut into whitespace-separated chunks. Each internal boundary that one side has and the other lacks is labeled by the characters on either side of it. Counts are boundaries. Top 20 per candidate, up to 3 examples each.

### B: SimpleTokenizer (UAX #29)

1,749 of 114,413 chunks differ; 2,931 boundaries differ.

| Category | Boundaries | Examples |
|---|---:|---|
| hyphen or dash, between letter and digit: candidate splits | 614 | `HC-067047,`: spaCy `HC-067047|,`, candidate `HC|-|067047|,`<br>`BR-23.`: spaCy `BR-23|.`, candidate `BR|-|23|.`<br>`PEPTIDASE-4`: spaCy `PEPTIDASE-4`, candidate `PEPTIDASE|-|4` |
| hyphen or dash, at chunk edge: candidate splits | 368 | `-making`: spaCy `-making`, candidate `-|making`<br>`-related`: spaCy `-related`, candidate `-|related`<br>`18-`: spaCy `18-`, candidate `18|-` |
| final period: candidate splits | 264 | `O.`: spaCy `O.`, candidate `O|.`<br>`T.`: spaCy `T.`, candidate `T|.`<br>`R.`: spaCy `R.`, candidate `R|.` |
| math or comparison symbol, between letter and digit: candidate splits | 218 | `(p<0.001).`: spaCy `(|p<0.001|)|.`, candidate `(|p|<|0.001|)|.`<br>`(P<0.0006)`: spaCy `(|P<0.0006|)`, candidate `(|P|<|0.0006|)`<br>`(n=20)`: spaCy `(|n=20|)`, candidate `(|n|=|20|)` |
| parenthesis or bracket, between letter and digit: candidate splits | 200 | `Ca(2+),`: spaCy `Ca(2|+|)|,`, candidate `Ca|(|2|+|)|,`<br>`Mg(2+),`: spaCy `Mg(2|+|)|,`, candidate `Mg|(|2|+|)|,`<br>`Cu(2+),`: spaCy `Cu(2|+|)|,`, candidate `Cu|(|2|+|)|,` |
| hyphen or dash, next to punctuation: candidate splits | 185 | `TRPV1-,`: spaCy `TRPV1-|,`, candidate `TRPV1|-|,`<br>`TRPV4-,`: spaCy `TRPV4-|,`, candidate `TRPV4|-|,`<br>`Nax-,`: spaCy `Nax-|,`, candidate `Nax|-|,` |
| parenthesis or bracket, next to punctuation: candidate splits | 182 | `(Na(+))`: spaCy `(|Na(+|)|)`, candidate `(|Na|(|+|)|)`<br>`Na(+)`: spaCy `Na(+|)`, candidate `Na|(|+|)`<br>`K(+)`: spaCy `K(+|)`, candidate `K|(|+|)` |
| apostrophe, between letters: spaCy splits | 117 | `male's`: spaCy `male|'s`, candidate `male's`<br>`women's`: spaCy `women|'s`, candidate `women's`<br>`people's`: spaCy `people|'s`, candidate `people's` |
| period, other: candidate splits | 117 | `(L.),`: spaCy `(|L.|)|,`, candidate `(|L|.|)|,`<br>`(F.)`: spaCy `(|F.|)`, candidate `(|F|.|)`<br>`.001).`: spaCy `.001|)|.`, candidate `.|001|)|.` |
| slash, between digits: candidate splits | 76 | `(17/24,`: spaCy `(|17/24|,`, candidate `(|17|/|24|,`<br>`(4/24,`: spaCy `(|4/24|,`, candidate `(|4|/|24|,`<br>`(3/24,`: spaCy `(|3/24|,`, candidate `(|3|/|24|,` |
| math or comparison symbol, between digits: candidate splits | 72 | `(1.2×10(-9)M),`: spaCy `(|1.2×10(-9)M|)|,`, candidate `(|1.2|×|10|(|-|9|)|M|)|,`<br>`(6.5×10(-8)M)`: spaCy `(|6.5×10(-8)M|)`, candidate `(|6.5|×|10|(|-|8|)|M|)`<br>`(3.8×10(-8)M),`: spaCy `(|3.8×10(-8)M|)|,`, candidate `(|3.8|×|10|(|-|8|)|M|)|,` |
| parenthesis or bracket, between letters: candidate splits | 66 | `(K(trans))`: spaCy `(|K(trans|)|)`, candidate `(|K|(|trans|)|)`<br>`K(trans)`: spaCy `K(trans|)`, candidate `K|(|trans|)`<br>`(in)equality`: spaCy `(|in)equality`, candidate `(|in|)|equality` |
| slash, between letters: candidate splits | 54 | `and/or`: spaCy `and/or`, candidate `and|/|or`<br>`http://bioinfo.eie.polyu.edu.hk/LNPChlo…`: spaCy `http://bioinfo.eie.polyu.edu.hk/LNPChlo…`, candidate `http|:|/|/|bioinfo.eie.polyu.edu.hk|/|L…` |
| slash, next to punctuation: candidate splits | 53 | `(ACPA(+)/RF(+)),`: spaCy `(|ACPA(+)/RF(+|)|)|,`, candidate `(|ACPA|(|+|)|/|RF|(|+|)|)|,`<br>`ACPA(-)/RF(-),`: spaCy `ACPA(-)/RF(-|)|,`, candidate `ACPA|(|-|)|/|RF|(|-|)|,`<br>`ACPA(+)/RF(-)`: spaCy `ACPA(+)/RF(-|)`, candidate `ACPA|(|+|)|/|RF|(|-|)` |
| math or comparison symbol, at chunk edge: candidate splits | 43 | `+0.42`: spaCy `+0.42`, candidate `+|0.42`<br>`+0.81`: spaCy `+0.81`, candidate `+|0.81`<br>`(592×`: spaCy `(|592×`, candidate `(|592|×` |
| math or comparison symbol, between letters: candidate splits | 40 | `JK*A/JK*B`: spaCy `JK*A|/|JK*B`, candidate `JK|*|A|/|JK|*|B`<br>`Jk(a+b-)`: spaCy `Jk(a+b-|)`, candidate `Jk|(|a|+|b|-|)`<br>`JK*B`: spaCy `JK*B`, candidate `JK|*|B` |
| math or comparison symbol, next to punctuation: candidate splits | 37 | `[Na+]`: spaCy `[|Na+|]`, candidate `[|Na|+|]`<br>`(B1R+)`: spaCy `(|B1R+|)`, candidate `(|B1R|+|)`<br>`(≥90%`: spaCy `(|≥90|%`, candidate `(|≥|90|%` |
| abbreviation with periods: candidate splits | 30 | `(i.e.`: spaCy `(|i.e.`, candidate `(|i.e|.`<br>`i.e.`: spaCy `i.e.`, candidate `i.e|.`<br>`(i.e.,`: spaCy `(|i.e.|,`, candidate `(|i.e|.|,` |
| parenthesis or bracket, between digits: candidate splits | 26 | `2016;67(3):375-384.`: spaCy `2016;67(3):375|-|384|.`, candidate `2016;67|(|3|)|:|375|-|384|.`<br>`Ru(bpy)3(2+)`: spaCy `Ru(bpy)3(2|+|)`, candidate `Ru|(|bpy|)|3|(|2|+|)`<br>`Ca18Mg2(HPO4)2(PO4)12)`: spaCy `Ca18Mg2(HPO4)2(PO4)12|)`, candidate `Ca18Mg2|(|HPO4|)|2|(|PO4|)|12|)` |
| slash, between letter and digit: candidate splits | 24 | `mL/100`: spaCy `mL/100`, candidate `mL|/|100`<br>`www.springer.com/00266.`: spaCy `www.springer.com/00266|.`, candidate `www.springer.com|/|00266|.`<br>`ml/min/1.73`: spaCy `ml|/|min/1.73`, candidate `ml|/|min|/|1.73` |

### A: HF Whitespace

3,632 of 114,413 chunks differ; 7,133 boundaries differ.

| Category | Boundaries | Examples |
|---|---:|---|
| decimal point: candidate splits | 2,650 | `(56.5`: spaCy `(|56.5`, candidate `(|56|.|5`<br>`0.05).`: spaCy `0.05|)|.`, candidate `0|.|05|).`<br>`0.001).`: spaCy `0.001|)|.`, candidate `0|.|001|).` |
| parenthesis or bracket, next to punctuation: spaCy splits | 1,100 | `(L.),`: spaCy `(|L.|)|,`, candidate `(|L|.),`<br>`(LBP),`: spaCy `(|LBP|)|,`, candidate `(|LBP|),`<br>`(OA),`: spaCy `(|OA|)|,`, candidate `(|OA|),` |
| hyphen or dash, between letter and digit: candidate splits | 614 | `HC-067047,`: spaCy `HC-067047|,`, candidate `HC|-|067047|,`<br>`BR-23.`: spaCy `BR-23|.`, candidate `BR|-|23|.`<br>`PEPTIDASE-4`: spaCy `PEPTIDASE-4`, candidate `PEPTIDASE|-|4` |
| hyphen or dash, at chunk edge: candidate splits | 347 | `-making`: spaCy `-making`, candidate `-|making`<br>`-related`: spaCy `-related`, candidate `-|related`<br>`18-`: spaCy `18-`, candidate `18|-` |
| final period: candidate splits | 263 | `O.`: spaCy `O.`, candidate `O|.`<br>`T.`: spaCy `T.`, candidate `T|.`<br>`R.`: spaCy `R.`, candidate `R|.` |
| math or comparison symbol, between letter and digit: candidate splits | 218 | `(p<0.001).`: spaCy `(|p<0.001|)|.`, candidate `(|p|<|0|.|001|).`<br>`(P<0.0006)`: spaCy `(|P<0.0006|)`, candidate `(|P|<|0|.|0006|)`<br>`(n=20)`: spaCy `(|n=20|)`, candidate `(|n|=|20|)` |
| parenthesis or bracket, at chunk edge: spaCy splits | 207 | `(F.)`: spaCy `(|F.|)`, candidate `(|F|.)`<br>`%)`: spaCy `%|)`, candidate `%)`<br>`"fit,")`: spaCy `"|fit|,|"|)`, candidate `"|fit|,")` |
| parenthesis or bracket, between letter and digit: candidate splits | 200 | `Ca(2+),`: spaCy `Ca(2|+|)|,`, candidate `Ca|(|2|+),`<br>`Mg(2+),`: spaCy `Mg(2|+|)|,`, candidate `Mg|(|2|+),`<br>`Cu(2+),`: spaCy `Cu(2|+|)|,`, candidate `Cu|(|2|+),` |
| abbreviation with periods: candidate splits | 159 | `(i.e.`: spaCy `(|i.e.`, candidate `(|i|.|e|.`<br>`ClinicalTrial.gov`: spaCy `ClinicalTrial.gov`, candidate `ClinicalTrial|.|gov`<br>`i.e.`: spaCy `i.e.`, candidate `i|.|e|.` |
| comma between digits: candidate splits | 142 | `5,6-EET`: spaCy `5,6|-|EET`, candidate `5|,|6|-|EET`<br>`3,4-methylenedioxypyrovalerone`: spaCy `3,4|-|methylenedioxypyrovalerone`, candidate `3|,|4|-|methylenedioxypyrovalerone`<br>`β-(4-hydroxy-3,5-di-tert-butylphenyl)`: spaCy `β-(4|-|hydroxy-3,5|-|di|-|tert|-|butylp…`, candidate `β|-(|4|-|hydroxy|-|3|,|5|-|di|-|tert|-|…` |
| parenthesis or bracket, next to punctuation: candidate splits | 128 | `(Na(+))`: spaCy `(|Na(+|)|)`, candidate `(|Na|(+))`<br>`Na(+)`: spaCy `Na(+|)`, candidate `Na|(+)`<br>`K(+)`: spaCy `K(+|)`, candidate `K|(+)` |
| apostrophe, between letters: candidate splits | 123 | `male's`: spaCy `male|'s`, candidate `male|'|s`<br>`women's`: spaCy `women|'s`, candidate `women|'|s`<br>`people's`: spaCy `people|'s`, candidate `people|'|s` |
| comma: spaCy splits | 95 | `%,`: spaCy `%|,`, candidate `%,`<br>`2.8%,`: spaCy `2.8|%|,`, candidate `2|.|8|%,`<br>`15.0%,`: spaCy `15.0|%|,`, candidate `15|.|0|%,` |
| period, other: candidate splits | 91 | `(L.),`: spaCy `(|L.|)|,`, candidate `(|L|.),`<br>`(F.)`: spaCy `(|F.|)`, candidate `(|F|.)`<br>`.001).`: spaCy `.001|)|.`, candidate `.|001|).` |
| hyphen or dash, next to punctuation: candidate splits | 87 | `TRPV1-,`: spaCy `TRPV1-|,`, candidate `TRPV1|-,`<br>`TRPV4-,`: spaCy `TRPV4-|,`, candidate `TRPV4|-,`<br>`Nax-,`: spaCy `Nax-|,`, candidate `Nax|-,` |
| slash, between digits: candidate splits | 76 | `(17/24,`: spaCy `(|17/24|,`, candidate `(|17|/|24|,`<br>`(4/24,`: spaCy `(|4/24|,`, candidate `(|4|/|24|,`<br>`(3/24,`: spaCy `(|3/24|,`, candidate `(|3|/|24|,` |
| math or comparison symbol, between digits: candidate splits | 72 | `(1.2×10(-9)M),`: spaCy `(|1.2×10(-9)M|)|,`, candidate `(|1|.|2|×|10|(-|9|)|M|),`<br>`(6.5×10(-8)M)`: spaCy `(|6.5×10(-8)M|)`, candidate `(|6|.|5|×|10|(-|8|)|M|)`<br>`(3.8×10(-8)M),`: spaCy `(|3.8×10(-8)M|)|,`, candidate `(|3|.|8|×|10|(-|8|)|M|),` |
| parenthesis or bracket, between letters: candidate splits | 66 | `(K(trans))`: spaCy `(|K(trans|)|)`, candidate `(|K|(|trans|))`<br>`K(trans)`: spaCy `K(trans|)`, candidate `K|(|trans|)`<br>`(in)equality`: spaCy `(|in)equality`, candidate `(|in|)|equality` |
| slash, between letters: candidate splits | 54 | `and/or`: spaCy `and/or`, candidate `and|/|or`<br>`http://bioinfo.eie.polyu.edu.hk/LNPChlo…`: spaCy `http://bioinfo.eie.polyu.edu.hk/LNPChlo…`, candidate `http|://|bioinfo|.|eie|.|polyu|.|edu|.|…` |
| math or comparison symbol, at chunk edge: candidate splits | 43 | `+0.42`: spaCy `+0.42`, candidate `+|0|.|42`<br>`+0.81`: spaCy `+0.81`, candidate `+|0|.|81`<br>`(592×`: spaCy `(|592×`, candidate `(|592|×` |

### A: HF BertPreTokenizer

2,839 of 114,413 chunks differ; 5,783 boundaries differ.

| Category | Boundaries | Examples |
|---|---:|---|
| decimal point: candidate splits | 2,650 | `(56.5`: spaCy `(|56.5`, candidate `(|56|.|5`<br>`0.05).`: spaCy `0.05|)|.`, candidate `0|.|05|)|.`<br>`0.001).`: spaCy `0.001|)|.`, candidate `0|.|001|)|.` |
| hyphen or dash, between letter and digit: candidate splits | 614 | `HC-067047,`: spaCy `HC-067047|,`, candidate `HC|-|067047|,`<br>`BR-23.`: spaCy `BR-23|.`, candidate `BR|-|23|.`<br>`PEPTIDASE-4`: spaCy `PEPTIDASE-4`, candidate `PEPTIDASE|-|4` |
| hyphen or dash, at chunk edge: candidate splits | 368 | `-making`: spaCy `-making`, candidate `-|making`<br>`-related`: spaCy `-related`, candidate `-|related`<br>`18-`: spaCy `18-`, candidate `18|-` |
| final period: candidate splits | 264 | `O.`: spaCy `O.`, candidate `O|.`<br>`T.`: spaCy `T.`, candidate `T|.`<br>`R.`: spaCy `R.`, candidate `R|.` |
| math or comparison symbol, between letter and digit: candidate splits | 218 | `(p<0.001).`: spaCy `(|p<0.001|)|.`, candidate `(|p|<|0|.|001|)|.`<br>`(P<0.0006)`: spaCy `(|P<0.0006|)`, candidate `(|P|<|0|.|0006|)`<br>`(n=20)`: spaCy `(|n=20|)`, candidate `(|n|=|20|)` |
| parenthesis or bracket, between letter and digit: candidate splits | 200 | `Ca(2+),`: spaCy `Ca(2|+|)|,`, candidate `Ca|(|2|+|)|,`<br>`Mg(2+),`: spaCy `Mg(2|+|)|,`, candidate `Mg|(|2|+|)|,`<br>`Cu(2+),`: spaCy `Cu(2|+|)|,`, candidate `Cu|(|2|+|)|,` |
| hyphen or dash, next to punctuation: candidate splits | 185 | `TRPV1-,`: spaCy `TRPV1-|,`, candidate `TRPV1|-|,`<br>`TRPV4-,`: spaCy `TRPV4-|,`, candidate `TRPV4|-|,`<br>`Nax-,`: spaCy `Nax-|,`, candidate `Nax|-|,` |
| parenthesis or bracket, next to punctuation: candidate splits | 182 | `(Na(+))`: spaCy `(|Na(+|)|)`, candidate `(|Na|(|+|)|)`<br>`Na(+)`: spaCy `Na(+|)`, candidate `Na|(|+|)`<br>`K(+)`: spaCy `K(+|)`, candidate `K|(|+|)` |
| abbreviation with periods: candidate splits | 159 | `(i.e.`: spaCy `(|i.e.`, candidate `(|i|.|e|.`<br>`ClinicalTrial.gov`: spaCy `ClinicalTrial.gov`, candidate `ClinicalTrial|.|gov`<br>`i.e.`: spaCy `i.e.`, candidate `i|.|e|.` |
| comma between digits: candidate splits | 142 | `5,6-EET`: spaCy `5,6|-|EET`, candidate `5|,|6|-|EET`<br>`3,4-methylenedioxypyrovalerone`: spaCy `3,4|-|methylenedioxypyrovalerone`, candidate `3|,|4|-|methylenedioxypyrovalerone`<br>`β-(4-hydroxy-3,5-di-tert-butylphenyl)`: spaCy `β-(4|-|hydroxy-3,5|-|di|-|tert|-|butylp…`, candidate `β|-|(|4|-|hydroxy|-|3|,|5|-|di|-|tert|-…` |
| apostrophe, between letters: candidate splits | 123 | `male's`: spaCy `male|'s`, candidate `male|'|s`<br>`women's`: spaCy `women|'s`, candidate `women|'|s`<br>`people's`: spaCy `people|'s`, candidate `people|'|s` |
| period, other: candidate splits | 117 | `(L.),`: spaCy `(|L.|)|,`, candidate `(|L|.|)|,`<br>`(F.)`: spaCy `(|F.|)`, candidate `(|F|.|)`<br>`.001).`: spaCy `.001|)|.`, candidate `.|001|)|.` |
| slash, between digits: candidate splits | 76 | `(17/24,`: spaCy `(|17/24|,`, candidate `(|17|/|24|,`<br>`(4/24,`: spaCy `(|4/24|,`, candidate `(|4|/|24|,`<br>`(3/24,`: spaCy `(|3/24|,`, candidate `(|3|/|24|,` |
| parenthesis or bracket, between letters: candidate splits | 66 | `(K(trans))`: spaCy `(|K(trans|)|)`, candidate `(|K|(|trans|)|)`<br>`K(trans)`: spaCy `K(trans|)`, candidate `K|(|trans|)`<br>`(in)equality`: spaCy `(|in)equality`, candidate `(|in|)|equality` |
| slash, between letters: candidate splits | 54 | `and/or`: spaCy `and/or`, candidate `and|/|or`<br>`http://bioinfo.eie.polyu.edu.hk/LNPChlo…`: spaCy `http://bioinfo.eie.polyu.edu.hk/LNPChlo…`, candidate `http|:|/|/|bioinfo|.|eie|.|polyu|.|edu|…` |
| slash, next to punctuation: candidate splits | 53 | `(ACPA(+)/RF(+)),`: spaCy `(|ACPA(+)/RF(+|)|)|,`, candidate `(|ACPA|(|+|)|/|RF|(|+|)|)|,`<br>`ACPA(-)/RF(-),`: spaCy `ACPA(-)/RF(-|)|,`, candidate `ACPA|(|-|)|/|RF|(|-|)|,`<br>`ACPA(+)/RF(-)`: spaCy `ACPA(+)/RF(-|)`, candidate `ACPA|(|+|)|/|RF|(|-|)` |
| math or comparison symbol, between letters: candidate splits | 40 | `JK*A/JK*B`: spaCy `JK*A|/|JK*B`, candidate `JK|*|A|/|JK|*|B`<br>`Jk(a+b-)`: spaCy `Jk(a+b-|)`, candidate `Jk|(|a|+|b|-|)`<br>`JK*B`: spaCy `JK*B`, candidate `JK|*|B` |
| math or comparison symbol, next to punctuation: candidate splits | 30 | `[Na+]`: spaCy `[|Na+|]`, candidate `[|Na|+|]`<br>`(B1R+)`: spaCy `(|B1R+|)`, candidate `(|B1R|+|)`<br>`(P=.002),`: spaCy `(|P=.002|)|,`, candidate `(|P|=|.|002|)|,` |
| colon or semicolon, between digits: candidate splits | 26 | `(1:1:1)`: spaCy `(|1:1:1|)`, candidate `(|1|:|1|:|1|)`<br>`2016;122:2654-2662.`: spaCy `2016;122:2654|-|2662|.`, candidate `2016|;|122|:|2654|-|2662|.`<br>`37:4099-4111,`: spaCy `37:4099|-|4111|,`, candidate `37|:|4099|-|4111|,` |
| parenthesis or bracket, between digits: candidate splits | 26 | `2016;67(3):375-384.`: spaCy `2016;67(3):375|-|384|.`, candidate `2016|;|67|(|3|)|:|375|-|384|.`<br>`Ru(bpy)3(2+)`: spaCy `Ru(bpy)3(2|+|)`, candidate `Ru|(|bpy|)|3|(|2|+|)`<br>`Ca18Mg2(HPO4)2(PO4)12)`: spaCy `Ca18Mg2(HPO4)2(PO4)12|)`, candidate `Ca18Mg2|(|HPO4|)|2|(|PO4|)|12|)` |
