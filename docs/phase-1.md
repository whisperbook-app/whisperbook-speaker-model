# Phase 1: train at 150M (started 2026-11-18)

Phase 1 of [HANDOFF.md](../HANDOFF.md), under the owner's five decisions of 2026-11-18 ([phase-0.md](phase-0.md#decisions-for-phase-1-owner-2026-11-18-accept-all-five)). Each statement is marked **decided** (by the owner), **proposed** or **read** (from a source, with its date).

**Status, 2026-11-18:**
- The owner approved the files listed below ("Approve all"), and `scripts/fetch_phase1.sh` downloaded them, pinned to the revisions given.
- Decision 3 is done: Claude's labels agree with PDNC's on all 150 spans PDNC labels (see "Decision 3" below).
- Data preparation, training and the check are done for ranker runs v1–v3; see "Phase-1 work" below. Each version's config, losses, check numbers and verdict are in [journal.md](journal.md).
- **The judge, decided (owner, 2026-11-19):** a bare surname such as "Bounderby" also counts for the one speaking man listed as "Mr. <surname>". **Under it, v3 passes the check** (see "The judge" below). Under the earlier judge, v3 failed on Dickens with a precision of 0.909.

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

## Phase-1 work (measured 2026-11-18)

**1. Data preparation, aligned to Cast** (`prep/`, commands in [prep/README.md](../prep/README.md)):
- **Docker, offline:** the 20 PDNC novels get "# " in front of each chapter marker.
- **Native:** the frozen r17 Document and Cast processors run on the novels and on the harness book. These are arm64 Mac binaries, so they cannot run in a Linux container.
- **Docker, offline:** scene examples are built. Each holds at most 4,000 characters plus 2 context paragraphs, a cleaned roster per chapter, 12 facts per (line, name) pair, and PDNC's speaker as the target.
- **Size:** 63,741 Cast dialogue spans. 1,898 training scenes from 16 novels, and 168 validation scenes from *The Age of Innocence*.
- **Speaker coverage:** the PDNC speaker is in the roster for 99% of Pride and Prejudice's labelled lines, 96% of Hard Times', 93% of Oliver Twist's and 98% of the validation novel's.
- **Not used:** LitBank. Its tokenized brat files would need their own alignment to Cast's spans.

**2. Training Ettin 150M natively on the Mac** (`train/ranker.py`):
- One encoder pass per scene, fp32 on MPS (Apple M5), about 21 minutes per epoch.
- The best epoch by validation loss is kept.
- Three versions were trained, v1 to v3; see the [journal](journal.md).

**3. The phase-1 check** (`eval/phase1_check.py`, against PDNC's labels):
- **The threshold** is set on the validation novel only.
- **The system** is rules first, then the model at the threshold, and "unknown" for the rest.
- **v3,** measured:

| | Precision, decided judge (2026-11-19) | Coverage | Rules alone, coverage | Precision, earlier strict judge |
|---|---|---|---|---|
| Pride and Prejudice | **0.986** | 0.317 | 0.146 | 0.986 |
| Dickens (Hard Times + Oliver Twist) | **0.985** | 0.306 | 0.163 | 0.909 (Hard Times 0.824) |
| Cast-eval, 97 clean spans | **50 right / 0 wrong** | 50 of 97 | 30 of 97 | the same |

**The bar, under the decided judge: v3 passes.**
- **Pride and Prejudice:** cleared, with a precision of 0.986 and more than twice the rules' coverage.
- **Dickens:** cleared, with a precision of 0.985 and coverage 0.306, against the rules' 0.163.
- **Cast-eval:** cleared, with 50 right where more than 30 were needed.

### The judge: decided (owner, 2026-11-19)

- **The rule:** a bare surname also counts as right for the one man who speaks in the novel and whom PDNC lists as "Mr. <surname>". The owner adopted it ("Yes, adopt it"). `eval/phase1_check.py` uses it by default; `--strict-names` reproduces the earlier judge.
- **Why:**
  - PDNC lists "Mr. Bounderby" for Josiah Bounderby, but not the bare "Bounderby" that the narration uses for him.
  - PDNC also keeps never-speaking entries under some bare surnames: "Bounderby" and "Harthouse" in Hard Times; "Mr. Archer", "Luyden" and "Luydens" in the validation novel.
  - Under the strict judge, the rules' and the model's "Bounderby" for him counted as wrong: 225 lines.
- **Found on a test novel.** The problem was found by reading v3's errors on Hard Times, a test novel. The rule is general, the same for every novel, but it was chosen after seeing test results, so the Dickens numbers are less independent than a check set in advance.
- **The training targets do not follow it yet.** v3 was trained with the strict names as targets. A v4 trained on the same rule is for the owner to ask for.

**Coverage:** still well below the scene pass on the cast-eval spans: 50 named here, against its 92 right and 5 wrong.

**Speed:** 5–9 ms per line on MPS. CPU and phone speeds are **not measured**.

**For the owner to decide:**
1. **The validation novel:** *The Age of Innocence* was proposed and never confirmed. With the model always answering, it is right on 76.6% there, against 70–81% on the test novels, so it now sits in the test novels' range.
2. **v4:** whether to retrain with training targets that follow the decided judge.
3. **What next:** go on to phase 2 with v3 (or v4), or first try to close the coverage gap with the scene pass. LitBank, more context or a larger encoder are untested options.
