# Ranker journal

One entry per model version of the English speaker ranker (phase 1 of [HANDOFF.md](../HANDOFF.md)). Each entry is committed with that version's code and its results file, on the `phase-1` branch (the owner asked for this on 2026-11-18: "commit after each version so we can keep a journal"). Weights, examples and book text stay in ignored folders (`runs/`, `work/`).

Each statement is marked **measured**, **proposed** or **unknown**. Run folders are `runs/v1`, `runs/v2`, and so on. They are not the Cast profile versions ("v3 as shipped") in `docs/phase-1.md`'s decision-3 table.

**The bar** (HANDOFF, phase 1; `docs/phase-1.md`, decision 3):
- at least 95% precision on the lines it names in the held-out novels (Pride and Prejudice; Dickens: *Hard Times* and *Oliver Twist*), against PDNC's labels;
- more right lines than the rules;
- on the 97 clean cast-eval spans (chapters 6 + 9), more than 30 right at 95% precision or better. The rules get 30 right with no error. The titled scene pass gets 92 right and 5 wrong, a precision of 94.8%, which is under the target.

**Shared setup for every version:**

| | |
|---|---|
| Training novels | 16 PDNC novels: Alice, Anne of Green Gables, Daisy Miller, Emma, Mansfield Park, Night and Day, Northanger Abbey, Persuasion, Sense and Sensibility, The Awakening, The Gambler, The Invisible Man, The Man Who Was Thursday, The Picture of Dorian Gray, The Sign of the Four, The Sport of the Gods |
| Validation novel | *The Age of Innocence*, used for early stopping and the threshold. **Proposed, never confirmed by the owner.** |
| Held out | Pride and Prejudice, Hard Times, Oliver Twist, and the harness book `book_en_12` (cast-eval) |
| LitBank | Not used yet |
| Encoder | Ettin 150M, fp32 on MPS (Apple M5), max 2,048 tokens per scene |
| Optimiser | AdamW: encoder learning rate 3e-5, head learning rate 3e-4, 50 warm-up steps then linear decay, 4 scenes per step, seed 13 |
| Training scenes | 1,898 |
| Validation scenes | 168 |
| Threshold | the lowest `p_name` at which, on the validation novel's lines the rules leave open, the model is at least 95% right |
| System | rules first (when their answer is a roster name), then the model when `p_name` reaches the threshold, else "unknown" |

## v1: 2026-11-18

**What it is:**
- The first ranker: one pass of the encoder per scene, the input being the roster names joined by `|`, then the scene.
- Each line and each name is pooled into a vector.
- A small network scores each (line, name) pair, and another scores "no one".
- Five facts per pair: the name is inside the line; the name is right next to it (within 60 characters, same line); same line; log distance; and the rules chose this name.

**Config** (`runs/v1/config.json`): 2 epochs. Every other setting as in the shared setup.

**Validation loss, measured:**

| Epoch | Loss |
|---|---|
| 0 | 3.529 (best, kept) |
| 1 | 3.541 |

Each epoch took about 1,230 s.

**Phase-1 check, measured** (`eval/results/phase1-v1.json`):
- **Threshold:** none reached 95% precision on the validation novel, so the threshold is 1.01 and the model names nothing.
- **Pride and Prejudice:** rules first is right on 422 and wrong on 3, the same as the rules alone. Rules first with the model always answering is right on 52.8%.
- **Dickens:** the same as the rules alone: 1,366 right and 26 wrong, precision 0.981 and coverage 0.130.
- **Cast-eval, 97 clean spans:** rules first is right on 24 and wrong on 0. The model alone names none.
- **Training novels:** the model is right on about 57%. It mostly echoed the roster's frequency order.
- **Prediction speed:** 5–8 ms per line on MPS.

This file was scored with v1's PDNC name mapping. It lacked the fixes listed under v2, so the validation novel's rules show 12 right and 11 wrong; most of those 11 are mapping errors.

**Verdict, measured: fails.** The model names nothing at 95% precision.

## v2: 2026-11-18

**What changed from v1:**
- **Conversation structure, seven new facts per pair:**
  - the name tags this turn (named next to one of its lines, or chosen there by the rules);
  - it tags the turn one or two dialogue paragraphs before or after;
  - it was named inside a line of the previous turn (the person addressed often answers);
  - it is named inside another line of this turn (spoken to, so not the speaker).
- **A paragraph vector** pooled over all the quoted lines of the turn, alongside the line's own vector.
- **PDNC label fixes.** 931 quotations name a speaker spelled differently from the character list, such as "Dorian Gray" or "Ellen Olenska"; these are now matched by main name, alias or a word unique to one character. A titled roster name counts when its words are unique to that person, as with "Madame Olenska". The check's judge uses the same rule.

**Config** (`runs/v2/config.json`): 3 epochs, otherwise as in the shared setup.

**Validation loss, measured:**

| Epoch | Loss |
|---|---|
| 0 | 2.974 |
| 1 | 2.621 (best, kept) |
| 2 | 3.035 |

Training loss reached about 0.2 in the last epoch. Each epoch took 1,240–1,440 s.

**Phase-1 check, measured** (`eval/results/phase1-v2.json`). The threshold is `p_name` ≥ 0.992, set on the validation novel: 72 open lines named there, 70 right.

| Set | Rules alone, right / wrong (precision, coverage) | Rules first, then model at threshold | Rules first, model always |
|---|---|---|---|
| Pride and Prejudice (3,579 lines) | 422 / 3 (0.993, 0.118) | **749 / 4 (0.995, 0.209)** | 2,869 / 710 (0.802) |
| Hard Times (4,350) | 396 / 24 (0.943, 0.091) | 879 / 24 (0.973, 0.202) | 3,582 / 768 (0.823) |
| Oliver Twist (6,139) | 970 / 2 (0.998, 0.158) | 1,191 / 2 (0.998, 0.194) | 4,655 / 1,484 (0.758) |
| **Dickens, both** (10,489) | 1,366 / 26 (0.981, 0.130) | **2,070 / 26 (0.988, 0.197)** | – |
| The Age of Innocence, validation (2,477) | 20 / 3 (0.870, 0.008) | 90 / 5 (0.947, 0.036) | 1,357 / 1,120 (0.548) |
| **Cast-eval, 97 clean spans** | 30 / 0 (`docs/phase-1.md`) | **24 / 0** | 78 / 19 |

The model alone, at the threshold:
- Hard Times: 592 right, 0 wrong;
- Oliver Twist: 368 right, 0 wrong;
- the 97 clean cast-eval spans: none named.

**Prediction speed, measured:** 5–9 ms per line on MPS (`runs/v2/timing.json`). It was not measured on 4 CPU threads, the setting cast-eval used for BookNLP.

**Why rules first gets 24, not 30, on the cast-eval spans (measured, found after the check):**
- The 6 missing lines are the rules' bare "Bingley" (3 lines) and "Darcy" (3 lines) in chapter 9.
- `prep/build_examples.py` dropped any bare name that the book also uses with two or more titles: "Mr. Bingley" and "Miss Bingley", "Mr. Darcy" and "Miss Darcy". With the name out of the roster, the rules' answer had nowhere to go, so it went silent and the model got the line.
- v1 lost the same 6 lines.
- The same rule threw away rules answers across the non-test novels: "Emma" (242 lines), "Marilla" (231), "Kemp", "Willoughby" and "Archer".

**Why the threshold is so high (measured, diagnostic only):**
- The validation novel is much harder than the test novels. With the model always answering, it is right on 54.8% there, against 75.8–82.3% on the test novels.
- At `p_name` ≥ 0.95, it is right on 87.6% there, against 97–99.5% on the test novels.
- Of its 61 confident errors at 0.95:
  - 29 are "Luyden". Cast's bare surname for the van der Luydens stayed in the roster, while "Mr. van der Luyden" itself was missing, because the titled-name pattern did not accept "van der".
  - 8 are "Mr. Archer" for Newland Archer. PDNC lists "Mr. Archer" as a separate character, so this counts as wrong under decision 5.
  - The rest are real errors, such as "Janey" for May.
- The test-novel curves were computed only to explain this. They chose nothing, and no threshold, code or label was changed because of them.

**Verdict, measured: fails.**
- Precision: it clears 95% on Pride and Prejudice (0.995) and on Dickens (0.988).
- Against the rules: it beats them on the held-out novels, where coverage nearly doubles.
- On the cast-eval bar: it fails, with 24 right where it needs more than 30, because of the dropped bare names.

## Going into v3 (code in the v1 + v2 commit; results to follow in their own commit)

- **Roster fixes in `prep/build_examples.py`:**
  - Bare names are no longer dropped as ambiguous. On the non-test novels, measured: the rules gain 822 right answers and 64 wrong ones, and their precision goes from 0.989 to 0.979 under decision 5. Most of the new wrong ones are PDNC gaps, such as "Denham" not being listed for Ralph Denham.
  - Titled names accept particles: "Mr. van der Luyden", "Mr. De Griers".
- **After the rebuild, measured:**
  - the validation novel's lines whose speaker is not in the roster fall from 173 to 55;
  - on the 97 clean cast-eval spans, the rules mapped onto the roster give 30 right and 0 wrong, the same as the raw rules.
- **Training:** 2 epochs, since v2's best epoch was its second.
