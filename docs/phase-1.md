# Phase 1: train at 150M (started 2026-11-18)

Phase 1 of [HANDOFF.md](../HANDOFF.md), under the owner's five decisions of 2026-11-18 ([phase-0.md](phase-0.md#decisions-for-phase-1-owner-2026-11-18-accept-all-five)). Each statement is marked **decided** (by the owner), **proposed** or **read** (from a source, with its date).

**Status, 2026-11-18:**
- The owner approved the files listed below ("Approve all"), and `scripts/fetch_phase1.sh` downloaded them, pinned to the revisions given.
- Decision 3 is done: Claude's labels agree with PDNC's on all 150 spans PDNC labels (see "Decision 3" below).
- Data preparation is done (`prep/`). Ranker runs v1 and v2 are trained and both fail the check; v3, with roster fixes, is training. Each version's config, losses, check numbers and verdict are in [journal.md](journal.md).

## Test and training sets

- **Test A, decided:** Pride and Prejudice. PDNC `PRPR` is used for testing. LitBank's sample `1342_pride_and_prejudice` (chapters 1–2) is not used for training.
- **Test B, decided (owner, 2026-11-18): Charles Dickens**, the whole author. That is PDNC's *Hard Times* (`HARD`) and *Oliver Twist* (`OLIV`). LitBank's four Dickens samples are not used for training: *Bleak House* (1023), *Great Expectations* (1400), *Oliver Twist* (730) and *David Copperfield* (766).
- **Training, proposed:** the 17 other public-domain PDNC novels:
  - Austen: *Emma*, *Mansfield Park*, *Northanger Abbey*, *Persuasion*, *Sense and Sensibility*;
  - one novel each from 12 other authors: *Alice's Adventures in Wonderland*, *Anne of Green Gables*, *Daisy Miller*, *Night and Day*, *The Age of Innocence*, *The Awakening*, *The Gambler*, *The Invisible Man*, *The Man Who Was Thursday*, *The Picture of Dorian Gray*, *The Sign of the Four*, *The Sport of the Gods*.

  LitBank's samples come on top. Where a LitBank sample covers the same passage as a PDNC novel, the PDNC labels are kept (11 overlaps, for example *Emma* and *Persuasion*).
- **Validation, proposed:** one training novel set aside for early stopping and for the abstention threshold, so the threshold is never tuned on a test set. The candidate is *The Age of Innocence* (Wharton): third person and a mid-size cast. This was to be confirmed before training started. It was not: v1–v3 use it as proposed, and the journal's v2 entry shows that it is much harder than the test novels, which pushes the threshold up.

### Why Dickens

1. **He is the only non-Austen author with more than one usable novel.** Among the 20 public-domain PDNC novels, Austen has six, Dickens two, and every other author one. Forster has four, but they are among the 8 left out. So Dickens gives the largest unseen-author test: his PDNC files are 3.6 MB, against 1.6 MB for Pride and Prejudice. The number of quotations per novel is **unknown** until the files are read.
2. **His style is far from Austen's.** He uses dialect speech (*Oliver Twist*), large casts and many minor speakers, so this tests naming from Cast's roster where Austen's drawing rooms would not.
3. **He is public domain everywhere** (died 1870), and a likely book for Whisperbook.
4. **The cost is small:** 2 of 19 PDNC training novels, and 4 of LitBank's 100 samples.

### LitBank and the EU rule: decided (owner, 2026-11-18)

The owner extended the PDNC rule to LitBank when approving the downloads. LitBank has 8 samples whose authors died less than 70 years ago (death years from memory, not checked):
- Forster: *A Room with a View*, *Howards End*;
- Wodehouse: *Piccadilly Jim*;
- Christie: *The Secret Adversary*;
- Maugham: *Of Human Bondage*;
- Du Bois: *The Quest of the Silver Fleece*;
- Ferber: *Personality Plus*;
- Rinehart: *The Circular Staircase*.

These 8 are neither downloaded nor trained on, which leaves 87 LitBank samples.

## Files phase 1 needs (read and downloaded 2026-11-18)

| # | Source, pinned revision | Files | Size | Goes to (ignored) |
|---|---|---|---|---|
| 1 | PDNC, `raw.githubusercontent.com/Priya22/project-dialogism-novel-corpus/e507a27b89a8…` | `PDNC-Novel-Index.csv`, `PDNC-Author-Index.csv`, and for each of the 20 public-domain novels `data/<novel>/novel_text.txt`, `quotation_info.csv`, `character_info.csv`. That is 62 files; the 8 left-out novels are not downloaded. Pride and Prejudice alone is 1.6 MB. | **23.1 MB** | `data/pdnc/` |
| 2 | LitBank, `raw.githubusercontent.com/dbamman/litbank/3e50db0ffc03…/quotations/tsv/` | `<id>_brat.ann` (quotations and speakers) and `<id>_brat.txt` (tokenized text) for 87 samples: all but the 5 test samples and the 8 EU samples. With the 8 EU samples it would be 95 samples, 1.22 MB. | **1.10 MB** | `data/litbank/` |
| 3 | Ettin 150M, `huggingface.co/jhu-clsp/ettin-encoder-150m`, revision `45d08642849e…` | `pytorch_model.bin` (598.7 MB, SHA-256 `fd77a88e…`; there is no safetensors file), `tokenizer.json` (2.13 MB), `tokenizer_config.json` (20.8 KB), `special_tokens_map.json` (0.7 KB), `config.json` (1.2 KB), and `README.md` (40.2 KB), the model card kept for the licence record | **600.9 MB** | `models/ettin-encoder-150m/` |
| 4 | Python packages | **None.** torch 2.15.0, transformers 4.57.6 (which reads ModernBERT, Ettin's architecture), tokenizers, safetensors and numpy all install from the uv cache. This was checked with an offline dry run. | 0 | `.venv/` |

**Total: about 625 MB.** No other Ettin size is needed until phase 2. A copy of Ettin or ModernBERT was searched for on this Mac; none was found.

All of it was downloaded on 2026-11-18 by `scripts/fetch_phase1.sh`: 62 PDNC files, 174 LitBank files, and the Ettin 150M files, whose SHA-256 matches the Hub's. Checksums are in each folder's `SHA256SUMS`.

## Decision 3: the cast-eval lines scored against PDNC's human labels (measured 2026-11-18)

**In short:** Claude's labels agree with PDNC's on all 150 spans that PDNC labels, so the 2026-11-18 measurement stands. The scores against human labels differ only because 3 lines drop out.

**How** (`eval/pdnc_rescore.py`, counts in `eval/results/pdnc-rescore-en.json`):
- PDNC's Pride and Prejudice is another Gutenberg edition, so all 733 Cast dialogue spans were found in its text by their letters and digits, in book order. 730 were placed; 3 short lines outside the labelled set were not.
- Each labelled span takes the speaker of the PDNC sub-quotation it overlaps most. PDNC's speaker names map onto `score.py`'s people through its own `PEOPLE` and `TITLED` tables, with no extra entries needed.
- **150 of the 153 labelled spans have a PDNC label.** The 3 without are one reply of Bingley's in chapter 9 ("When I am in the country…"), which PDNC does not annotate: its quotations Q224 and Q225, both Mrs. Bennet's, sit either side of it. Those 3 are left out below.

**Against PDNC's labels.** Counts are right / wrong / vague / silent, and precision is right ÷ (right + wrong):

| Set-up | All 150 spans | Rules leave open (119): right / wrong | Precision when naming | Chapters 6 + 9 (97 clean spans) | Precision, chapters 6 + 9 |
|---|---|---|---|---|---|
| Rules | 30 / 0 / 1 / 119 | 0 / 0 | 100% | 30 / 0 / 1 / 66 | 100% |
| v3 as shipped | 0 / 0 / 0 / 150 | 0 / 0 | – | 0 / 0 / 0 / 97 | – |
| v3, cleaned candidates | 6 / 0 / 1 / 143 | 0 / 0 | 100% | 6 / 0 / 1 / 90 | 100% |
| Scene pass, cleaned candidates | 70 / 6 / 74 / 0 | 41 / 5 | 92% | 70 / 6 / 21 / 0 | 92% |
| Scene pass, titled names | 99 / 51 / 0 / 0 | 68 / 51 | 66% | 92 / 5 / 0 / 0 | 94.8% |
| BookNLP 1.0.8 big | 71 / 28 / 51 / 0 | 43 / 25 | 72% | 59 / 23 / 15 / 0 | 72% |
| Rules first, then scene pass, titled names | 98 / 51 / 1 / 0 | 68 / 51 | 66% | 91 / 5 / 1 / 0 | 94.8% |
| Rules first, then BookNLP | 73 / 25 / 52 / 0 | 43 / 25 | 74% | 61 / 20 / 16 / 0 | 75% |
| **Claude's labels (`gold.json`)** | **150 / 0 / 0 / 0** | 119 / 0 | **100%** | 97 / 0 / 0 / 0 | 100% |

**What this means for phase 1:**
- **Claude's 153 labels can be trusted for these chapters.** They agree with PDNC on all 150 it labels. From now on, the phase-1 check uses PDNC's labels (`work/pdnc/pdnc-gold-en.json`, span id → person, kept out of git).
- **The bar the ranker must clear, on the 97 clean spans:**
  - the titled scene pass is right on 92 and wrong on 5, a precision of 94.8%, just under the 95% target;
  - the rules are right on 30 with no error.
  So the ranker must name more than 30 lines at 95% precision or better, and "unknown" is what lets it do so.
- **The three Bingley lines** are the only change from the measurement against Claude's labels. BookNLP had them wrong ("Miss Bingley") and the scene pass had them right, so both lose them.

**Not measured:** a person did not re-read the 3 lines PDNC leaves unlabelled. Neither BookNLP nor any set-up has been run on Dickens yet.

## Order of the remaining work

1. Data preparation: PDNC and LitBank turned into Cast-aligned training examples (Cast's segmentation and candidates), in Docker.
2. Training at 150M on the Mac, natively, because Docker cannot use the Apple GPU.
3. The phase-1 check, on Pride and Prejudice (PDNC labels) and on Dickens.
