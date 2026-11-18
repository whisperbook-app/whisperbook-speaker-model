# Phase 0: the BookNLP floor, and the dataset licences

Done 2026-11-18, on this Mac (10 cores, CPU only). Phase 0 of [HANDOFF.md](../HANDOFF.md). The tooling is in [eval/](../eval/README.md), the counts in `eval/results/booknlp-en.json`, and the licence ledger in [LICENCES.md](../LICENCES.md). Each statement is marked **measured**, **read** (from a source, with its date) or **unknown**.

## In short

- **Both datasets are CC BY 4.0, which allows commercial use with attribution** (read 2026-11-18, in each repository's README; neither has a LICENSE file). PDNC's CC BY covers its annotations. The texts of up to 8 of its 28 novels may still be under copyright in the EU.
- **Pride and Prejudice is in PDNC**, and LitBank's sample of it covers chapters 1 and 2. BookNLP's speaker model is trained on LitBank, so **its chapter 1 score is not a clean test**; chapters 6 and 9 are.
- **Off-the-shelf BookNLP is a weak floor.** On the 100 clean lines (chapters 6 and 9) it is right on 59 and wrong on 26, against 95 right and 5 wrong for one pass per scene with titled names. It never says "unknown". When it does name someone, it is right 7 times in 10.
- **It is fast:** 0.029 s per dialogue line on 4 CPU threads, about 50 times faster than the scene pass (1.4 to 2.2 s).
- **Ettin encoders read up to about 8K tokens** (`max_position_embeddings` 7,999 at every size), so one pass reads a whole scene.

## Licences (read 2026-11-18)

| Source | Licence | Blocks commercial use? | Note |
|---|---|---|---|
| PDNC annotations | CC BY 4.0 (README: "PDNC is free to use under the CC-BY 4.0 License.") | No; cite the LREC 2022 paper | 28 novels now (22 in the paper). Pride and Prejudice is `PRPR`. |
| PDNC novel texts | Not stated; each text keeps its own copyright | Depends on the novel | 8 novels by authors who died less than 70 years ago (Forster ×4, Waugh, Christie, Hemingway, Milne). Death years not checked against a source. |
| LitBank | CC BY 4.0 (README and badge) | No; attribution | Texts are public-domain Gutenberg. Includes Pride and Prejudice, chapters 1–2. |
| Ettin encoders | MIT | No | Trained on open data |
| BookNLP 1.0.8 | MIT (code); the weights have no separate licence | Not relevant: evaluation only, not shipped | |

Details, URLs and the evaluation tools' licences are in [LICENCES.md](../LICENCES.md).

## What was run

- **Text:** `rune-whisperbook/integration/handoff-e2e/books/book_en_12.txt`, the harness's 12-chapter extract of Pride and Prejudice, unchanged. It is the whole input, so coreference sees all 12 chapters.
- **BookNLP 1.0.8, "big" English models:**
  - entities on BERT L-6, coreference and speaker on BERT L-12, SHA-256 in `models/booknlp/SHA256SUMS`;
  - the `entity,quote,coref` pipeline, which quote attribution needs;
  - CPU, 4 torch threads as in the cast-eval runs, Python 3.13, torch 2.15.0, transformers 4.57.6, spaCy 3.8.18 with `en_core_web_sm` 3.8.0;
  - three shims in `eval/run_booknlp.py`, which let BookNLP's unchanged code and weights run on current libraries. A strict state-dict load checks that every weight comes from BookNLP's own files.
- **Mapping to Cast:**
  - Each of Cast's 733 dialogue spans was placed in the book by byte position, and each placement was checked against the span's text.
  - Each span takes the speaker of the BookNLP quotation that overlaps it most. A span with no overlapping quotation counts as silent; none of the 153 was.
  - BookNLP finds 434 quotations in the book. Cast splits a quotation into sentence spans, so several spans can share one quotation.
- **Naming:**
  - A BookNLP character is named by its most frequent proper-name mention.
  - Every name it gave on the 153 lines is already in `score.py`'s `PEOPLE` or `TITLED` tables, so no mapping was added.
  - A character with no proper-name mention at all ("his wife", "I", "she") names no one person. It is counted as **vague**, and reported apart.
- **Scoring:** `score.py`'s own `verdict()`, imported read-only, against `gold.json`.

## Results (measured)

**All 153 English spans, and the 122 the rules leave open:**

| Set-up | right / wrong / vague / silent (153) | Lines the rules leave open (122): right / wrong | Seconds per dialogue line |
|---|---|---|---|
| Rules (`default`) | 30 / 0 / 1 / 122 | 0 / 0 | under 0.01 |
| Scene pass, cleaned candidates (oracle list) | 73 / 6 / 74 / 0 | 44 / 5, plus 73 vague | 1.3 to 2.2 |
| Scene pass, titled names | 102 / 51 / 0 / 0 | 71 / 51 | 1.4 to 2.2 |
| **BookNLP 1.0.8 big** | **71 / 31 / 51 / 0** | **43 / 28**, plus 51 vague | **0.029** |
| **Rules first, then BookNLP** | **73 / 28 / 52 / 0** | **43 / 28** | **0.029** |

All rows except the two BookNLP rows come from `rune-whisperbook/docs/architecture/reviews/2026-11-18-cast-measurement.md` and `cast-eval/out/score.json`.

**Per chapter.** Chapter 1 is in BookNLP's training data (LitBank); chapters 6 and 9 are not.

| Set-up | Chapter 1 (53) | Chapter 6 (50) | Chapter 9 (50) | **Chapters 6 + 9 (100)** |
|---|---|---|---|---|
| Rules | 0 / 0 / 0 / 53 | 21 / 0 / 0 / 29 | 9 / 0 / 1 / 40 | 30 / 0 / 1 / 69 |
| Scene pass, titled names | 7 / 46 / 0 / 0 | 49 / 1 / 0 / 0 | 46 / 4 / 0 / 0 | **95 / 5 / 0 / 0** |
| BookNLP 1.0.8 big | 12 / 5 / 36 / 0 | 36 / 14 / 0 / 0 | 23 / 12 / 15 / 0 | **59 / 26 / 15 / 0** |
| Rules first, then BookNLP | 12 / 5 / 36 / 0 | 36 / 14 / 0 / 0 | 25 / 9 / 16 / 0 | 61 / 23 / 16 / 0 |

Cells are right / wrong / vague / silent.

**Where BookNLP went wrong or vague** (from `work/booknlp/score-detail.tsv`):

- **Unnamed speakers, 51 lines.** In chapter 1, 28 of Mrs. Bennet's lines and 8 of Mr. Bennet's go to characters BookNLP never names: "his wife", "his lady", or a bare "I". In chapter 9, 15 lines go to pronoun-only characters. This is the same gap as the scene pass's missing Mrs. Bennet. BookNLP leaves these lines unnamed instead of giving them to Mrs. Long.
- **Confused people in the same scene, 26 wrong lines on chapters 6 and 9.** In chapter 6: Elizabeth's lines to "Miss Lucas" (6), to Jane (3) and to Mr. Darcy (2), plus three single errors (Charlotte's to Elizabeth, and Darcy's to Miss Lucas and to Sir William). In chapter 9: Mrs. Bennet's lines to Miss Bingley (6), and Bingley's lines to Miss Bingley (3) and to Mr. Darcy (3).
- **No abstention.** BookNLP has a quotation and a speaker for every labelled span, so it is never silent.
- **Against the rules:** on the 31 lines the rules name, BookNLP is wrong on 3 that the rules get right: three of Bingley's lines in chapter 9, given to Miss Bingley. It is right on the one line where the rules only say "Mrs". Taking the rules first turns those 3 wrong lines right, and that 1 right line vague.

**Speed and memory (measured, this Mac, CPU, 4 threads):**
- 21.3 s to process the whole 12-chapter book (21,834 tokens, 733 Cast dialogue spans), so **0.029 s per dialogue line**;
- 3.1 s to load the models;
- 4.0 GB peak memory footprint for the process (`/usr/bin/time -l`).

A per-line number is the right comparison here: BookNLP reads the whole book once, so it does not get cheaper when the rules have already named a line.

**Repeat run:** a second run gave byte-identical `.quotes` and `.entities` files, in 21.1 s of processing.

## What this means for phase 1

- **The floor is clear, and it is low on precision.** On the clean chapters, BookNLP names a person on 85 of 100 lines and is right on 59 of them (69%). One pass per scene with titled names was right on 95 of 100 (95%). The ranker must clear the scene pass, not just BookNLP, as HANDOFF's phase-1 check already says.
- **Speed is not the problem for an encoder.** BookNLP's two BERT-base models over the whole book cost 0.03 s per line on 4 CPU threads. A 150M Ettin reading each scene once should be in the same range on the Mac; phone speed is still unknown.
- **The roster gap shows in both systems.** Without the name "Mrs. Bennet" in chapter 1, BookNLP leaves her lines unnamed and the scene pass gives them to Mrs. Long. A ranker that only chooses from Cast's candidates needs either an "unknown" output or a roster that includes "his wife". This supports HANDOFF's "no one" score.

## Measured, and not measured

**Measured:**
- BookNLP's verdicts on the 153 spans, by chapter and on the lines the rules leave open;
- its processing time and peak memory on this Mac;
- the licences, from the repositories' READMEs on 2026-11-18;
- the placement of all 733 Cast spans in the book.

**Not measured, or not clean:**
- **The labels are Claude's,** not checked by a person, as in the cast-eval measurement. PDNC has human labels for all of Pride and Prejudice, but they were not used here.
- **Chapter 1 is in BookNLP's training data** (LitBank's Pride and Prejudice sample), so its chapter 1 score is not a test.
- **Counting unnamed characters as vague is a choice.** Counted as wrong instead, BookNLP would be 71 / 82 / 0 / 0. The scene-pass rows had no such category.
- **The original environment was not reproduced.** BookNLP ran on Python 3.13 with current torch and transformers and three shims, not its original Python 3.7 environment. Weights are loaded strictly, but numeric differences from the library versions were not checked.
- **Coverage beyond the labels:** BookNLP's quotations were checked only against the 153 labelled spans, not the other 580 Cast dialogue spans.
- **No phone:** BookNLP's 1.2 GB of models are not a candidate for the phone, and nothing ran on one.
- **Not checked against a source:** the death years behind "may still be under copyright in the EU".

## Decisions for the owner before phase 1

1. **Licences.** Accept PDNC and LitBank as CC BY 4.0, with attribution in the model card. *Recommendation:* accept, and leave the 8 PDNC novels whose texts may still be under copyright in the EU out of phase 1 training. That leaves 20 public-domain novels.
2. **Held-out novels.** Pride and Prejudice must be held out of both PDNC and LitBank. PDNC has five other Austen novels, which would make a Pride and Prejudice test easier than a new author. *Recommendation:* also hold out one whole non-Austen author as a second test set, so the phase-1 check sees an unseen style.
3. **Which labels to test on.** *Recommendation:* map PDNC's human labels onto Cast's spans for chapters 1, 6 and 9, and score rules, the scene pass and BookNLP against them too. Then the phase-1 check rests on human labels, not Claude's.
4. **Precision target and abstention.** Reference points measured so far: the rules have 100% precision on 20% of lines, and the scene pass with titled names has 95% on clean chapters. BookNLP has 69%. *Recommendation:* require at least 95% precision on the lines the model names in held-out novels, and "unknown" for the rest.
5. **Unnamed speakers.** *Recommendation:* in phase 1, score a line as right only when the model names the right candidate from Cast's roster. Treat a correct-but-unnamed cluster, as BookNLP produced, as "unknown", not as a success.
