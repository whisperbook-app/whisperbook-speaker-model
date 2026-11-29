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

## v3: 2026-11-18

**What changed from v2:**
- **Roster fixes in `prep/build_examples.py`:**
  - Bare names are no longer dropped as ambiguous. On the non-test novels, measured: the rules gain 822 right answers and 64 wrong ones, and their precision goes from 0.989 to 0.979 under decision 5.
  - Titled names accept particles: "Mr. van der Luyden", "Mr. De Griers".
- **After the rebuild, measured:**
  - the validation novel's lines whose speaker is missing from the roster fall from 173 to 55;
  - on the 97 clean cast-eval spans, the rules mapped onto the roster give 30 right and 0 wrong, the same as the raw rules.
- **The check:** `eval/phase1_check.py` gains `--bare-surnames`, a proposed judge described below. The default judge is unchanged.
- The model and training code are unchanged.

**Config** (`runs/v3/config.json`): 2 epochs, since v2's best epoch was its second. Otherwise as in the shared setup.

**Validation loss, measured:**

| Epoch | Loss |
|---|---|
| 0 | 1.390 |
| 1 | 1.103 (best, kept) |

Each epoch took 1,260–1,340 s. This loss cannot be compared with v2's 2.62: the targets changed, because bare names are now in the roster and count when PDNC lists them.

**Phase-1 check, measured** (`eval/results/phase1-v3.json`, decided judge). The threshold is `p_name` ≥ 0.977, set on the validation novel: 784 open lines named there, 745 right.

| Set | Rules alone, right / wrong (precision, coverage) | Rules first, then model at threshold | Rules first, model always |
|---|---|---|---|
| Pride and Prejudice (3,579 lines) | 522 / 3 (0.994, 0.146) | **1,136 / 16 (0.986, 0.317)** | 2,886 / 693 (0.806) |
| Hard Times (4,350) | 400 / 223 (0.642, 0.092) | 1,230 / 263 (0.824, 0.283) | 3,049 / 1,301 (0.701) |
| Oliver Twist (6,139) | 1,090 / 4 (0.996, 0.178) | 1,743 / 20 (0.989, 0.284) | 4,605 / 1,534 (0.750) |
| **Dickens, both** (10,489) | 1,490 / 227 (0.868, 0.142) | **2,960 / 296 (0.909, 0.282)** | – |
| The Age of Innocence, validation (2,477) | 55 / 7 (0.887, 0.022) | 800 / 46 (0.946, 0.323) | 1,898 / 579 (0.766) |
| **Cast-eval, 97 clean spans** | 30 / 0 | **50 / 0** | 83 / 14 |

On the 97 clean spans, for comparison:
- the model alone at the threshold names 25, all right;
- the titled scene pass is right on 92 and wrong on 5 (94.8%);
- BookNLP is right on 59 and wrong on 23.

**Prediction speed, measured:** 5–9 ms per line on MPS. It was not measured on CPU.

**Why Hard Times falls (measured):**
- Rules first's 263 wrong lines on Hard Times are almost all bare surnames of men:
  - "Bounderby" for Josiah Bounderby: 196 rules lines and 29 model lines;
  - "Harthouse" for James Harthouse: 14;
  - "Childers" for Mr. Childers: 9.
- PDNC lists "Mr. Bounderby" for Josiah Bounderby, but not the bare "Bounderby".
- PDNC also keeps separate character entries named "Bounderby" and "Harthouse" that are credited with **no** quotation. The validation novel's "Mr. Archer", "Luyden" and "Luydens" are entries of the same kind.
- So under decision 5 as implemented ("one of the PDNC speaker's names"), "Bounderby" is wrong for Bounderby. v2 never answered it, because the roster dropped bare surnames.

**Proposed judge, measured with `--bare-surnames`** (`eval/results/phase1-v3-bare-surnames.json`):
- **The rule:** a bare surname also counts for the one man who speaks in the novel and whom PDNC lists as "Mr. <surname>".
- **Results:**
  - Hard Times: rules 619 right / 4 wrong (0.994); rules first 1,478 / 15 (0.990, coverage 0.340);
  - **Dickens:** 3,208 / 48 (**0.985**, coverage 0.306);
  - Pride and Prejudice, the cast-eval spans and the threshold (0.977): unchanged.
- **Disclosure:** this rule was found by looking at errors in a test novel, Hard Times. Adopting it is the owner's decision, and if adopted, the training targets should use it too (v4).
- **How it compares with cast-eval:** cast-eval's `score.py` hand-lists "Darcy" and "Bingley" as the men. It calls "Bennet" and "Hurst" vague, and this rule would not do that.

**Verdict:**
- **Under the decided judge, measured: fails.** Precision on Dickens is 0.909, below 0.95; Hard Times alone is 0.824.
  - Pride and Prejudice passes: 0.986, with coverage up from 0.146 for the rules to 0.317.
  - Oliver Twist passes: 0.989.
  - The cast-eval bar is cleared: 50 right and 0 wrong, against more than 30 needed.
- **Under the proposed judge, measured: passes.** Every bar is met: Pride and Prejudice 0.986, Dickens 0.985, cast-eval 50 / 0.
- **Coverage is still far below the scene pass:** 50 of 97 named, against 92 of 97 at 94.8%.

## Decision: 2026-11-19, the judge (not a new version)

**Decided (owner, 2026-11-19):** the phase-1 check adopts the bare-surname judge. The owner was asked "Adopt the bare-surname scoring rule for the phase-1 check?" and answered "Yes, adopt it".

- **The rule:** a bare surname also counts as right for the one man who speaks in the novel and whom PDNC lists as "Mr. <surname>", such as "Bounderby" for Josiah Bounderby.
- **In the code:** it is the default in `eval/phase1_check.py`. `--strict-names` gives the earlier judge, and reproduces `phase1-v2.json` and `phase1-v3.json` exactly (checked 2026-11-19).
- **Found on a test novel:** the problem was found by reading v3's errors on Hard Times, a test novel. The rule is the same for every novel, but it was chosen after seeing test results.
- **v3 under the adopted judge, measured** (`eval/results/phase1-v3-bare-surnames.json`; the threshold is unchanged at 0.977):

  | Set | Precision | Coverage | Rules alone, coverage |
  |---|---|---|---|
  | Pride and Prejudice | 0.986 | 0.317 | 0.146 |
  | Dickens | 0.985 | 0.306 | 0.163 |
  | Cast-eval, 97 clean spans | 50 right, 0 wrong | 50 of 97 | 30 of 97 |

  **v3 passes the phase-1 check.** Its coverage is still well below the scene pass, which is right on 92 of the 97 spans and wrong on 5.
- **Unchanged:**
  - The v1 to v3 entries above record the judge of their day.
  - Results files keep their committed names: `phase1-v1/v2/v3.json` use the strict judge.
  - From v4 on, `phase1-vN.json` will use the decided judge, and `phase1-vN-strict-names.json` the strict one.
- **Still open:**
  - v3's training targets use the strict names. A v4 trained on the same rule is for the owner to ask for.
  - *The Age of Innocence* as the threshold novel was proposed and is still unconfirmed.

## v3 as ONNX for the CPU (phase 2): 2026-11-19

**What it is:**
- v3's weights, unchanged, exported by `compress/onnx_ranker.py` as one ONNX graph at opset 18: scene in, a score per (line, candidate) and "no one" out.
- Two files: fp32 (603 MB), and int8 with ONNX Runtime's dynamic quantisation (151 MB). The int8 file has int8 weights for every MatMul and for the token embedding, and activations quantised per call.
- Run with ONNX Runtime 1.32.0 on the Mac's CPU, 4 threads.
- There is no training, so there is no validation loss.

**The margin** (decided by the owner, 2026-11-19; `docs/phase-2.md`):
- at least 99% the same answers as PyTorch v3 at its threshold;
- precision at least 0.95;
- coverage at least 0.287 on Pride and Prejudice and 0.276 on Dickens;
- at least 45 right on the 97 cast-eval spans.

The judge is the one decided on 2026-11-19.

**Measured** (`eval/results/phase1-v3-onnx-{fp32,int8}.json`, `agree-v3-onnx-{fp32,int8}.json`):

| | Same answers | Threshold | Pride and Prejudice | Dickens | Cast-eval, 97 spans | Mac CPU |
|---|---|---|---|---|---|---|
| fp32 | 100% on every book | 0.977 | 1,136 / 16 (0.986, 0.317) | 3,208 / 48 (0.985, 0.306) | 50 / 0 | 14–26 ms per line |
| int8, dynamic | 93.2% (validation), 95.5% (Pride and Prejudice), 94.9% (Hard Times), 97.1% (Oliver Twist), 96.3% (harness) | 0.984 | 951 / 19 (0.980, **0.266**) | 2,829 / 33 (0.988, **0.270**) | **42** / 0 | 13–24 ms per line |

**Verdict:**
- **fp32, measured: passes.** It is identical to v3, so the export is exact.
- **int8 dynamic, measured: fails the margin** on agreement, on coverage (2.1 and 0.6 points under the floors) and on cast-eval (42 against 45). Precision holds.
- It is kept as the CPU baseline. Following the owner's choice of the NPU (2026-11-19), no more work goes into CPU speed.
- **Phone speed and memory: not measured.** The benchmark (`bench/`) is built and checked on the Mac, but not run on the phone.

## v3 on the HTP, W8A16: first conversion and QuantSim (phase 2): 2026-11-19

**What it is:**
- v3's weights, unchanged, prepared for the phone's NPU (Hexagon HTP v73), the target the owner chose on 2026-11-19.
- `compress/htp_encoder.py` writes the encoder out as plain ops at three static lengths: 1,024, 1,536 and 2,048 tokens. Padding is masked by an additive bias of −40, and the local window is a constant.
- The pooling and the heads stay on the CPU in fp32.
- `compress/qnn/convert.sh` turns it into HTP context binaries with QAIRT 2.44.0, in the owner's local `zimage-qairt:2.44` Docker image (linux/amd64, run as it is).
- Calibration uses 48 training and validation scenes per bucket, never the test novels.
- There is no training, so there is no validation loss.

**Measured:**

| Set-up (simulated on the Mac) | Same answers as v3 at 0.977 | Pride and Prejudice | Dickens | Cast-eval, 97 spans | Margin |
|---|---|---|---|---|---|
| Static encoder, fp32 (ONNX Runtime) | **100%** on every book | 0.986 / 0.317 | 0.985 / 0.306 | 50 / 0 | passes |
| Everything on the HTP, W8A16 (ONNX Runtime QDQ, min-max) | 95.8% validation, 97.2% Pride and Prejudice, 97.2% Hard Times, 98.1% Oliver Twist, 98.4% harness | 0.979 / 0.296 | 0.985 / 0.293 | **43** / 0 | fails items 4 and 5 |
| Int8 weights only, fp32 activations (torch) | 98.5% / 99.1% / 99.0% / 99.3% / 99.6% | – | – | – | diagnostic |
| **Residual stream on the CPU in fp32**, layers' attention and MLP branches W8A16, massive channels split (torch) | 98.4% / **98.9%** / **98.7%** / 99.2% / **98.9%** | **0.984 / 0.315** | **0.985 / 0.306** | **50 / 0** | items 2–4 pass; item 5 fails narrowly |

Results files: `eval/results/phase1-v3-htp-{fp32,w8a16sim,branches-sim}.json`, `agree-v3-htp-{fp32,w8a16sim,branches-sim}.json` and `agree-v3-diag-w8only.json`.

**Why the all-on-HTP version loses answers (measured):**
- **Ettin 150M has massive activations.** The MLPs of layers 7, 11 and 15 write values up to ±37,000 into the residual stream. They sit on 6 channels (256, 289, 239, 108, 45, 147), at frequent tokens: ".", "the", "[SEP]", ",".
- **One 16-bit range over that stream has a step of 0.9,** where the ordinary values are about 1–10.
- **The residual stream is the larger share.** On Pride and Prejudice and Hard Times, rounding only the residual stream to 16 bits gives 97.7% the same answers. Rounding every other activation gives 98.8–99.0%.
- **The fix simulated in the last row** keeps the residual stream, the layer norms' inputs, the embedding lookup and the final norm on the CPU in fp32. It sends each layer's attention and MLP branches to the HTP, and gives the 6 massive channels of those three MLP outputs their own 16-bit range. zimage-phone also kept its residual stream on the CPU, for another reason (a QAIRT miscompile).

**QAIRT 2.44, measured:**
- The 1,024-token all-on-HTP encoder converts, quantises (W8A16, per channel) and compiles for v73 (SM8735) with no unsupported op: a 198.5 MB context binary.
- Under amd64 emulation, quantising took about 5 minutes.
- Not converted yet: the 1,536 and 2,048 buckets, and the per-layer branch graphs.

**Verdict:**
- **The all-on-HTP W8A16 QuantSim, measured: fails** (agreement 97.2–98.4%; cast-eval 43).
- **The CPU-residual W8A16 QuantSim, measured: meets the precision, coverage and cast-eval bars at v3's level.** It falls short of the 99% agreement by 0.1–0.3 points on three of the four test sets.
- **Unknown:**
  - whether qairt-quantizer's own encodings behave like these simulations;
  - the HTP's real outputs;
  - speed and memory on the phone. Nothing has run on the phone.

## v3 on the phone's HTP: branch graphs and the in-process runner (phase 2): 2026-11-19

**What it is:**
- The owner's decision on 2026-11-19: "Yes, go to the phone", with the residual stream on the CPU.
- v3's weights, unchanged, run on the Nothing Phone (3) (SM8735, HTP v73, Android 17).
- Each layer's attention and MLP branch is its own HTP graph, 44 per bucket (1,024, 1,536 and 2,048 tokens), W8A16 by qairt-quantizer 2.44.
- Each graph is calibrated on its own fp32 inputs from 48 training and validation scenes per bucket, never the test novels.
- The layer-7, 11 and 15 MLPs output the 6 massive channels separately, each output with its own 16-bit range.
- On the CPU in fp32: the embedding lookup, the norms, the residual adds, and `heads.onnx`, which is the final norm, the pooling and the heads, on the app's ONNX Runtime 1.28.2.
- The runner (`bench/htp/wb_htp_ranker.c`) calls QNN in-process with shared rpcmem buffers and the burst power vote.
- There is no training, so there is no validation loss.

**Config:**
- `compress/htp_branches.py export` / `calib`;
- `compress/qnn/convert_branches.sh 1024`, `1536`, and `PARTS=4 … 2048`;
- `bench/htp/check.sh <serial> final`;
- `compress/htp_branches.py collect`.

**Measured.** All 757 scenes of the check, 18,134 lines.

| | Same answers as v3 at 0.977 | Threshold set on validation | Pride and Prejudice | Dickens | Cast-eval, 97 spans | Margin |
|---|---|---|---|---|---|---|
| Simulation (torch, previous entry) | 98.4% / 98.9% / 98.7% / 99.2% / 98.9% | 0.977 | 0.984 / 0.315 | 0.985 / 0.306 | 50 / 0 | items 2–4 pass; item 5 fails |
| **Phone, HTP** | 98.2% / **98.9%** / **98.6%** / 99.2% / **98.9%** | **0.982** | 0.987 / 0.294 | 0.985 / 0.291 | **41** / 0 | items 2–3 pass; **items 4–5 fail** |

The agreement figures are validation, Pride and Prejudice, Hard Times, Oliver Twist and the harness book, in that order. Results files: `eval/results/agree-v3-htp-phone.json`, `phase1-v3-htp-phone.json` and `phone-v3-htp.json` (time and memory).

- **The phone matches the simulation.** It agrees with the simulation on 98.6–99.3% of answers. Its own agreement with v3 is within 0.2 points of the simulation's.
- **Item 4 fails because the threshold moved.**
  - At 0.977, the phone's open-line precision on The Age of Innocence is 0.949, so the protocol picks 0.982, where cast-eval is 41.
  - v3 at 0.982 would get 42, and the simulation 43.
  - At 0.977 (a diagnostic only), the phone gives cast-eval 49 / 0, Pride and Prejudice 0.985 / 0.315 and Dickens 0.985 / 0.307.
- **Time (item 6):**
  - 173 ms per scene at 1,024 tokens, 324 ms at 1,536 and 888 ms at 2,048: 292 ms per scene and **12.2 ms per line** overall;
  - with four spinning CPU threads, 11.8 ms per line;
  - attention is 70% of the time;
  - the per-call overhead is **0.18 ms** (4.93 ms of wall time against 4.75 ms on the HTP), about 8 ms per scene, 3%.
- **Memory (item 6):**
  - VmHWM 367 MB and 304 MB in the two processes;
  - MemAvailable falls by 2.2–2.6 GB (1,024 and 1,536 loaded) and 1.7–1.9 GB (2,048).
- **Found on the way:**
  - **The three buckets do not fit in the HTP at once.** The 2,048 bucket in one binary was estimated at 4.04 GB; in four parts it loads only alone.
  - **Sharing one spill-fill buffer halves the 1,536 bucket's memory**, from 2.6 GB to 1.3 GB.
  - **The CPU part depends on the CPU's clock.** At 2,048, attention calls outlast QNN's 10 ms polling window, the core slows down, and the CPU part goes from about 30 ms to 310 ms.
  - **Sleeping OpenMP threads are slower than one thread.**

**Verdict:**
- **Measured: the branch design runs on the phone and gives the simulation's answers. It fails margin items 4 and 5,** as the simulation predicted for item 5. Item 4 is lost to a one-step move of the threshold.
- **Proposed** (the three fixes, in cost order, none applied; they wait for the owner):
  1. qairt-quantizer's calibration options;
  2. 16-bit weights on the most sensitive matmuls;
  3. a W8A16-aware fine-tune of v3.
- **Proposed for speed and memory:** banded attention in the 14 local layers.
- **Unknown:**
  - energy and heat over a whole book;
  - speed inside the app;
  - whether the fixes recover item 5;
  - whether QAIRT 2.52 does better.

## Fix 1: qairt-quantizer's calibration options (phase 2): 2026-11-19

**What it is:**
- The owner's decision on 55ea70a: "Yes, try fix 1". The scope is qairt-quantizer's calibration options only. No 16-bit weights, no fine-tune.
- The protocol is unchanged: the threshold is set again on The Age of Innocence, and items 2–5 are judged at the phone's own threshold.
- Calibration stays on training and validation scenes (48 per bucket).
- v3's weights are unchanged. There is no training, so there is no validation loss.

**Tried:**
- every weight calibration (`--param_quantizer_calibration` min-max, sqnr, mse, percentile, entropy);
- every activation calibration (`--act_quantizer_calibration` min-max, sqnr, mse, percentile, entropy).

Not tried:
- `--use_aimet_quantizer`: AIMET is not in the local image, and installing it would be a download.
- Cross-layer equalisation (`cle`), on reasoning, not a test: it rescales consecutive layers joined by ReLU-like ops, and every linear layer here sits next to a LayerNorm, the attention or the GeGLU.

**Config:**
- `VARIANT=<name> QARGS="<options>" compress/qnn/convert_branches.sh <T>`, which dumps the encodings (`--dump_encoding_json`);
- on the Mac, `compress/htp_encoder.py predict --model torch-w8a16-branches --weights <variant> [--acts <variant>]`, which applies the quantiser's own weights and activation ranges in torch;
- the finalist on the phone: `VARIANT=w-percentile bench/htp/check.sh`.

**Measured on the Mac** (same answers as v3 at 0.977; `eval/results/fix1-quantizer-options.json`):

| Weights | Validation / P&P / Hard Times / Oliver Twist / harness | Own threshold | P&P | Dickens | Cast-eval |
|---|---|---|---|---|---|
| min-max (55ea70a) | 98.40 / 98.90 / 98.69 / 99.24 / 98.91 | 0.977 | 0.984 / 0.315 | 0.985 / 0.306 | 50 / 0 |
| percentile | 98.50 / 98.90 / 98.80 / 99.16 / 98.91 | 0.982 | 0.987 / 0.291 | 0.986 / 0.288 | 43 / 0 |
| sqnr | 97.84 / 98.69 / 98.67 / 99.10 / 98.64 | 0.985 | 0.986 / 0.276 | 0.987 / 0.281 | 39 / 0 |
| mse | 97.91 / 98.46 / 98.87 / 99.06 / 98.23 | 0.986 | 0.990 / 0.267 | 0.988 / 0.274 | 36 / 0 |
| entropy | not simulated: its weights are 18 times further from v3's than min-max's | | | | |

| Activations (min-max weights) | P&P / Hard Times / harness |
|---|---|
| min-max (55ea70a) | 98.90 / 98.64 / 99.18 |
| entropy | 98.90 / 98.64 / 99.18 (the same ranges) |
| sqnr | 96.67 / 97.06 / 97.68 |
| mse | 90.76 / 89.77 / 93.45 |
| percentile (99.99%) | 84.64 / 80.89 / 89.77 |

- **The weight methods barely differ.** The relative weight error is 6.99–7.02e-5 for min-max, percentile, sqnr and mse.
  - The int8 error comes from rows with a few large weights. Layer 15's Wo row 289, for example, has a largest weight of 5.7 against a median of 0.076. No choice of range helps much there.
- **Every activation method that clips loses answers,** because it cuts the massive activations. Percentile cuts layer 7's GeGLU output from 4,943 to 13.
- **The simulation, with the quantiser's own encodings, reproduces the phone:** Pride and Prejudice 98.90 against 98.90, Hard Times 98.64 against 98.60.

**Measured on the phone,** with percentile weights and min-max activations, the only candidate not worse than min-max on the Mac. All 757 scenes; `eval/results/agree-v3-htp-phone-w-percentile.json` and `phase1-v3-htp-phone-w-percentile.json`:

| Item, at the phone's own threshold | 55ea70a (min-max) | Percentile weights | Bar |
|---|---|---|---|
| Threshold set on validation | 0.982 | **0.974** | |
| 2. Precision, Pride and Prejudice / Dickens | 0.987 / 0.985 | 0.986 / 0.985 | ≥ 0.95: both pass |
| 3. Coverage, Pride and Prejudice / Dickens | 0.294 / 0.291 | **0.324 / 0.314** | ≥ 0.287 / 0.276: both pass |
| 4. Cast-eval, 97 spans | 41 / 0: fails | **52 / 0: passes** | ≥ 45 |
| 5. Same answers as v3 at 0.977 (validation / P&P / HT / OT / harness) | 98.19 / 98.90 / 98.60 / 99.21 / 98.91 | 98.26 / **98.95 / 98.96** / 99.16 / **98.77** | ≥ 99: both fail |

- **Item 4 passes on a knife edge.** In v3, the phone and this run alike, open-line precision on The Age of Innocence is 0.945–0.955 between 0.972 and 0.982. The rule takes the first threshold at 95% or more:
  - here 0.974, with 781 right of 821, two lines above failing;
  - in 55ea70a 0.982, with 655 right of 689.
- **Item 5 still fails**, by 0.04 (Pride and Prejudice), 0.04 (Hard Times) and 0.23 points (harness book).
- **Time:** 11.7 ms per line over the check, the same as 55ea70a.

**Verdict:**
- **Measured: fix 1 does not pass the margin.** With percentile weights, items 2–4 pass at the phone's own threshold, but item 5 fails on three of the four test sets. No other quantiser option is better on the Mac.
- **Proposed:** keep percentile weights as the HTP recipe, since they are never worse than min-max. The next lever is fix 2 or fix 3, for the owner to choose.
- **Unknown:**
  - whether 16-bit weights (fix 2) run on v73;
  - whether a W8A16-aware fine-tune (fix 3) recovers item 5;
  - how stable item 4 is across runs.

## Fix 2, checked first: the ceiling of 16-bit weights (phase 2): 2026-11-19

**What it is:**
- The owner chose fix 2, with its ceiling checked first ("okey lets go with that", 2026-11-19).
- The check: if every weight were exact and only the activations stayed at 16 bits, would agreement reach 99%? If not, no choice of 16-bit layers can pass item 5, and the layer sweep is skipped.
- v3's weights are unchanged. There is no training, so there is no validation loss.

**Config:**
- the Mac: `compress/htp_encoder.py predict --model torch-a16-branches --acts w-minmax` (QAIRT's own activation ranges, unrounded weights);
- the phone: `VARIANT=w16-all QARGS="--weights_bitwidth 16" compress/qnn/convert_branches.sh 1024`, then `bench/htp/run.sh` on the 219 scenes of 1,024 tokens.

**Measured** (`eval/results/fix2-w16-probe.json`, `agree-` and `phase1-v3-sim-ceiling-w16.json`):

| | Validation / P&P / Hard Times / Oliver Twist / harness | Own threshold | P&P | Dickens | Cast-eval |
|---|---|---|---|---|---|
| Ceiling, simulated: 16-bit activations, exact weights | 98.82 / **98.92** / 99.16 / 99.47 / 99.05 | 0.975 | 0.986 / 0.320 | 0.985 / 0.311 | 50 / 0 |
| Phone with 8-bit percentile weights (fix 1) | 98.26 / 98.95 / 98.96 / 99.16 / 98.77 | 0.974 | 0.986 / 0.324 | 0.985 / 0.314 | 52 / 0 |

- **The ceiling misses 99% on Pride and Prejudice** (98.92%). Even exact weights do not pass item 5, so **fix 2 cannot pass it.** The remaining disagreement comes from the 16-bit activations.
- **The simulation is confirmed on the phone.** On the 3,147 lines of the 1,024-token scenes:
  - the phone with 16-bit weights in every graph: 99.24%;
  - the simulation with exact weights: 99.24%, the same;
  - 8-bit min-max weights: 99.14% on the phone and 98.92% in simulation.
- **QAIRT 2.44 and the v73 HTP accept 16-bit weights** (symmetric, per channel), at a cost:
  - 277 ms per scene against 173;
  - attention calls 8.5 ms against 5.2, MLP calls 2.1 ms against 1.0;
  - per-call overhead 1.81 ms against 0.18;
  - the 1,024 context is 237 MB against 127.

**Verdict:**
- **Measured: fix 2 cannot pass item 5.** Its simulated ceiling is 98.92% on Pride and Prejudice, and the simulation reproduces the phone. The layer sweep was not run.
- **Proposed, for the owner:**
  - fix 3 (a fine-tune with the 16-bit activation rounding and the 8-bit weights simulated, and v3's outputs as targets) is the remaining fix of the three;
  - a cheap Mac diagnosis would show which activation tensors cost the agreement before choosing. Keeping those tensors off the HTP, or splitting their massive channels as already done for three MLP outputs, would be a change of design, not one of the three fixes.
- **Unknown:**
  - which activations cost the most;
  - whether a fine-tune recovers item 5.

## Activation diagnosis on non-test novels (phase 2): 2026-11-19

**What it is:**
- The owner chose to diagnose the activations before fix 3 ("Diagnose activations first", 2026-11-19). The owner then ruled that no design choice may rest on the test novels ("Yes, send it", 2026-11-19).
- **The earlier `kinds` diagnosis used two test novels.** `eval/results/diagnose-activations-kinds.json` holds 112 scenes (2,771 lines) of Pride and Prejudice and Hard Times. It pointed at the GeGLU product `g` (Wo's input).
  - Its per-layer follow-up was stopped before it produced anything.
  - The massive channels of `g` (`G_MASSIVE`: layer 7 [1029], layer 11 [1079], layer 15 [401, 15, 305]) were found on 6 validation scenes, not on test novels.
- **Fix 1's percentile choice was also screened on all five books, the test novels included** (entry "Fix 1"). It is re-checked here.
- No training and no change to v3's weights. Agreement with v3 at 0.977 needs no labels.

**Config:**
- **Command:** `.venv/bin/python compress/htp_diagnose.py --run runs/v3`, 2.6 hours on the Mac (MPS).
- **Scenes:** all of The Age of Innocence and every ninth scene of the 16 training novels, leaving out the 144 calibration scenes. That is 368 scenes and 7,399 lines, 2,655 of them from The Age of Innocence.
- **The simulation:** torch QuantSim with the residual stream in fp32, as in the branch design. The 1,024 and 1,536 buckets use QAIRT's own activation ranges (variant w-minmax); the 2,048 bucket uses the simulation's own min-max ranges.
- **Precision:** on 7,399 lines, a rate near 1% has a standard error of about 0.12 points. Every set-up runs on the same lines.
- **A bug, found and fixed:** the first run rounded no activation, because the simulated group (`other`) was never set, so every activation set-up gave 100%. Only its 8-bit weight rows were valid, and they are repeated in the second run. The script now stops if "all at 16 bits" matches fp32.

**Measured** (`eval/results/diagnose-activations-nontest.json`): same answers as v3 at 0.977, lines that differ out of 7,399, and the mean KL divergence. All rows use exact weights.

| Set-up | Non-test novels | Differ | KL | Test novels (earlier run, 2,771 lines) |
|---|---|---|---|---|
| Activations in fp32 (check) | 100% | 0 | 0 | 100% |
| All activations at 16 bits | 99.09% | 67 | 0.00155 | 99.28% |
| All but `g` | **99.59%** | 30 | 0.00020 | 99.86% |
| Only `g` | **99.14%** | 64 | 0.00141 | 99.42% |
| All but `mo` (MLP output) | 99.22% | 58 | 0.00145 | 99.35% |
| Only `mo` | 99.58% | 31 | 0.00020 | 99.89% |
| Any other kind alone | 99.96–100% | 0–3 | ≤ 0.000001 | 99.89–100% |
| Any other kind left in fp32 | 98.95–99.15% | 63–78 | 0.00152–0.00175 | 99.10–99.39% |

**`g` alone, one layer at a time:** layer 7 makes 50 differences, layer 11 makes 43 and layer 15 makes 19. Every other layer makes at most 2.

**The `g` split and 8-bit weights:** same answers, with lines that differ in brackets.

| Weights | Activations fp32 | All at 16 bits | All at 16 bits, `g` split at 7, 11, 15 |
|---|---|---|---|
| Exact | 100% (0) | 99.09% (67) | **99.70% (22)** |
| 8-bit min-max | 98.91% (81) | 98.46% (114) | 98.84% (86) |
| 8-bit percentile (fix 1) | 99.24% (56) | 98.65% (100) | **99.12% (65)** |

Mean KL in the same order:
- exact weights: 0, 0.00155, 0.00023;
- min-max: 0.00134, 0.00325, 0.00158;
- percentile: 0.00132, 0.00353, 0.00165.

**Verdict:**
- **Measured:**
  - **The `kinds` choice holds on non-test novels.** `g` is the costliest activation on both scene sets:
    - alone, it makes 64 of the 67 differences;
    - left in fp32, it takes them from 67 to 30.
  - `mo` is second on both sets, although its massive channels are already split. Every other kind is within noise on both.
  - **`g`'s cost is in layers 7, 11 and 15**, the three layers whose `g` has massive channels.
  - **The split recovers what `g` costs.** With exact weights, differences go from 67 to 22. Leaving `g` in fp32 gives 30, which is the same within noise (KL 0.00023 against 0.00020).
  - **With 8-bit weights, the split adds 0.4–0.5 points:** min-max goes from 98.46% to 98.84%, percentile from 98.65% to 99.12%. After the split, the weights carry most of what remains: percentile weights make 56 differences on their own, the split activations 22.
  - **Fix 1's percentile choice holds on the item-5 measure.** Percentile weights give fewer differences than min-max in all three settings (56 against 81, 100 against 114, 65 against 86), gaps of 0.19–0.34 points. KL does not separate them: within 10%, and min-max is slightly lower once activations are rounded.
- **Caveat:** most of these scenes come from novels v3 was trained on, so the levels here run higher than on unseen text. With exact weights and 16-bit activations, The Age of Innocence alone gave 98.82% in the fix-2 ceiling. This run ranks causes; it is not the verdict.
- **Proposed, for the owner** (a design change, not one of the three fixes):
  - split `g` on the HTP in layers 7, 11 and 15, with percentile weights. Wo becomes two matmuls in those three MLP graphs, one on the main channels and one on the massive ones, so that each input has its own 16-bit range, as the MLP outputs already do;
  - then rebuild the three buckets and run the check on the phone. The verdict would use Pride and Prejudice, Dickens and the harness book at the phone's own threshold.
- **Unknown:**
  - whether the split passes item 5 on the phone. The only estimate is the simulation's cut in differences, from 100 to 65 with percentile weights;
  - whether item 4 still passes at the new threshold;
  - the cost of the extra matmul in three MLP graphs per bucket (MLP calls take 1.0–1.9 ms).
- Fix 3 still waits for the owner.

## The g split on the phone (phase 2): 2026-11-19

**What it is:**
- The owner approved putting the g split on the phone ("Yes, g split on phone", 2026-11-19). It is a change of design, not one of the three fixes.
- **The change:** in the MLP graphs of layers 7, 11 and 15, the GeGLU product's massive channels (`htp_encoder.G_MASSIVE`) are computed apart from the others.
  - Wi's rows (input and gate) and Wo's columns are split the same way: two Wi matmuls, and four Wo matmuls (two output parts times two `g` parts).
  - Each part is its own tensor with its own 16-bit range. There is no gather.
  - The graph's inputs and outputs are unchanged, so the runner, the calibration inputs and the CPU side are the same.
- **Weights:** fix 1's percentile weights. The other 41 graphs per bucket are fix 1's quantised DLCs, cloned: the same fp32 DLC, the same calibration and the same options give the same file.
- **Calibration:** training and validation scenes only, as before.
- **Test novels:** used only for this verdict, at the phone's own threshold.
- v3's weights are unchanged. There is no training, so there is no validation loss.

**Config:**
- `compress/htp_branches.py check --g-split`: fp32 against v3. On 20 validation scenes the logits differ by at most 4.8e-4 (3.1e-4 without the split); the arithmetic is regrouped, not changed.
- `compress/htp_branches.py export --g-split` writes `runs/v3/htp/branches-g/`: the 3 new graphs per bucket, and links to the other 41.
- `compress/htp_branches.py calib --graphs mlp07,mlp11,mlp15` writes the 1,536 and 2,048 buckets' inputs for those three graphs only.
- `VARIANT=g-split MODEL=branches-g QARGS="--param_quantizer_calibration percentile" compress/qnn/convert_branches.sh <T>` builds the contexts. `MODEL` keeps the new graphs' fp32 DLCs apart from the old ones.
- `VARIANT=g-split bench/htp/check.sh <serial> g-split` runs all 757 scenes in two processes, as before.

**Measured** (`eval/results/g-split-phone.json`, `agree-` and `phase1-v3-htp-phone-g-split.json`):

| Item, at the phone's own threshold | Fix 1 (e0e37a2) | g split | Bar |
|---|---|---|---|
| Threshold set on validation | 0.974 | 0.981 | |
| 2. Precision, Pride and Prejudice / Dickens | 0.986 / 0.985 | 0.987 / 0.985 | ≥ 0.95: both pass |
| 3. Coverage, Pride and Prejudice / Dickens | 0.324 / 0.314 | 0.292 / 0.294 | ≥ 0.287 / 0.276: both pass |
| 4. Cast-eval, 97 spans | 52 / 0: passes | **40 / 0: fails** | ≥ 45 |
| 5. Same answers as v3 at 0.977 (validation / P&P / HT / OT / harness) | 98.26 / 98.95 / 98.96 / 99.16 / 98.77 | 98.54 / **98.69** / 99.14 / 99.45 / **98.77** | ≥ 99: both fail |

- **Without a threshold, the g split brings the phone closer to v3.**
  - Same top name: 98.78 / 98.49 / 98.60 / 97.79 / 97.95%, against 97.88 / 97.67 / 97.83 / 97.26 / 97.00% for fix 1.
  - Largest gap in the name probability: 0.18 / 0.18 / 0.21 / 0.25 / 0.11, against 0.25 / 0.26 / 0.24 / 0.23 / 0.15. It is smaller on four of the five books.
- **Every remaining disagreement crosses the threshold.** In both runs, on all five books, every line that differs is one where one side names a speaker and the other says "unknown". The phone never names a different speaker from v3.
  - Pride and Prejudice: 40 of 51 differences are lines v3 names and the phone leaves unknown. Over all open lines where both name the same top speaker, the phone's name probability is 0.003 lower on average (0.0009 at the median).
- **Item 5's bar is tight near the threshold.** In v3, 1.3% of Pride and Prejudice's lines have a name probability within ±0.002 of 0.977, and 4.0% within ±0.005. On the harness book the share within ±0.002 is 2.2%. To pass, the phone must match v3's probability to about ±0.002 on those lines.
- **Item 4 flips with the threshold.** The rule takes the first threshold with 95% open-line precision on The Age of Innocence, and that precision hovers around 0.95 between 0.972 and 0.982. Fix 1 landed at 0.974, two lines above failing; the g split lands at 0.981, which names fewer lines.
- **Simulation and phone:** the diagnosis predicted 98.65% → 99.12% on non-test scenes. On the phone, The Age of Innocence (the check's only non-test book) went from 98.26% to 98.54%.
  - The phone graph differs from the simulation in two ways. Its split Wi and Wo matrices get their own per-channel 8-bit scales, and it rounds the six partial products at 16 bits. The simulation kept fix 1's unsplit weight encodings and rounded only the two parts of `g`.
  - Which of these explains the smaller gain is not measured.
- **Speed and memory (item 6), unchanged:**
  - 11.56 ms per line against 11.66 ms (18,134 lines);
  - per scene: 176.2 / 301.5 / 848.2 ms (1,024 / 1,536 / 2,048 tokens) against 171.2 / 306.7 / 871.7;
  - context binaries +0.1%, spill-fill +1 MB;
  - peak memory per process (VmHWM) 378 and 310 MB, against 380 and 313 MB.
  - The phone's free memory after loading fell 0.45 GB more in the first process (2.83 against 2.38 GB). Neither the context binaries nor the process explain it; the cause is unknown.

**Verdict:**
- **Measured: the g split does not pass the margin.** Under the protocol it does worse than fix 1:
  - its threshold lands at 0.981, so item 4 fails (40 right);
  - item 5 still fails, on Pride and Prejudice (98.69%) and the harness book (98.77%).
  - It brings the phone's distributions closer to v3, but not its answers at 0.977.
- **Measured:** the remaining item-5 failures are near-threshold crossings, not different names.
- **Proposed:**
  - fix 1 stays the HTP recipe, as the only one that passes items 2–4;
  - the g split is kept as an option (`--g-split`, `MODEL=branches-g`);
  - the next step is the owner's choice. Fix 3 would have to match v3's probabilities to about ±0.002 near 0.977. Or the owner could look again at item 5, whose remaining failures never change a named speaker.
- **Unknown:**
  - why the phone gains less than the simulation;
  - whether fix 3 can reach the ±0.002 match.

## Item 5 of the margin, revisited (phase 2): 2026-11-19

**What it is:**
- The owner chose to revisit item 5 before fix 3 ("Revisit item 5", 2026-11-19). This entry measures; the owner decides. The margin is unchanged until then.
- **Item 5 as decided** (`docs/phase-2.md`): "the same named answer, or both 'unknown', on at least 99% of the test-novel lines, at the PyTorch model's threshold". Since 55ea70a, I judged it per book, and I counted the harness book, which is not a novel.
- **Caveat:** every result below was known before this revisit, so any change to item 5 is made with those results in view. To limit that, nothing here tunes a number on the test novels. The facts are the kinds of disagreement, v3's own threshold sensitivity, and line counts.
- No model runs: `python3 eval/item5_revisit.py` reads the existing predictions.

**Measured** (`eval/results/item5-revisit.json`):
- **No build ever names a different speaker from v3.** That includes CPU int8, which failed the margin clearly. Every disagreement in every build is a crossing: one side names someone, the other says "unknown". An item that counted only different names would test nothing.
- **The crossing rate does rank the builds by faithfulness.** Same answers at 0.977, pooled over the three test novels (14,528 lines):

| Build | Three test novels | Items 2–4 at its own threshold |
|---|---|---|
| CPU int8 | 95.97% | fail (coverage, cast-eval) |
| HTP simulation, 16-bit residual | 97.60% | fail (cast-eval 43) |
| Phone, min-max weights (55ea70a) | 98.94% | fail (cast-eval 41) |
| **Phone, percentile weights (fix 1)** | **99.04%** | **pass** |
| Phone, g split | 99.15% | fail (cast-eval 40) |
| Exact weights, 16-bit activations (simulation) | 99.23% | pass |

- **v3 against itself.** When only v3's threshold moves, from 0.977 to:
  - 0.974 (where the rule put fix 1), 0.87% of the test-novel answers change;
  - 0.981 (the g split's threshold), 1.31% change;
  - 0.982 (55ea70a's threshold), 1.71% change.
  The validation novel cannot tell these thresholds apart: v3's open-line precision there stays within one standard error of 0.95 from 0.963 up to beyond 0.995. So the phone's 0.85–1.06% of crossings are as large as the protocol's own threshold uncertainty.
- **Line counts.** A 1% rate has a standard error of 0.37 points on the harness book's 733 lines, 0.16 on Pride and Prejudice's 3,906, and 0.08 on the three novels pooled. A per-book bar of one point on the harness book is mostly noise.

**Proposed, for the owner:**
- **Read item 5 as written:** pooled over the three test novels' lines, at 99%. Per-book figures and the harness book become diagnostics, reported but not gated.
- **Its consequence:** fix 1 would meet items 1–5 at its own threshold. Both of its narrowest items pass by less than their noise:
  - item 5 at 99.04%, 6 lines of 14,528 above the bar, within one standard error (0.08 points);
  - item 4 at 52 right, but its threshold of 0.974 is two validation lines above failing.
  So the pass is real on paper, and a rebuild could flip it. The g split is the more faithful build (99.15%), but it fails item 4 because the rule puts its threshold at 0.981.
- **The alternative:** keep the per-book reading. Then no 16-bit-activation build passes (the exact-weights ceiling gives 98.92% on Pride and Prejudice), and fix 3 is the only remaining fix.

**Unknown:** how much the pooled figure moves between rebuilds of the same recipe; no build has been repeated.

## Item 5 decided: pooled, as written (phase 2): 2026-11-19

**Decided (owner, 2026-11-19, "Pooled, as written"):**
- Item 5 is read as its text says: the same named answer, or both "unknown", on at least 99% of the lines of the three test novels pooled (Pride and Prejudice, Hard Times, Oliver Twist), at v3's threshold, 0.977.
- Per-book figures and the harness book are diagnostics, not gated.
- Before this decision, I judged item 5 per book and counted the harness book (entries "v3 on the phone's HTP", "Fix 1", "The g split on the phone"). Those per-book numbers stand as diagnostics.

**Changed:** `compress/onnx_ranker.py agree` also reports "test novels pooled (item 5)". `eval/results/agree-v3-htp-phone-w-percentile.json` was rewritten with it; the per-book values are unchanged.

**The verdict under the decided margin** (`eval/results/item5-revisit.json`, `agree-` and `phase1-v3-htp-phone-w-percentile.json`):

| Build (all at its own threshold) | Item 2–3 | Item 4 | Item 5, three test novels pooled | Margin |
|---|---|---|---|---|
| Phone, percentile weights (fix 1, e0e37a2) | pass | 52 / 0, pass | **99.04%**, pass | **met** |
| Phone, g split (b7fb6b1) | pass | 40 / 0, fails | 99.15%, pass | not met |
| Phone, min-max weights (55ea70a) | pass | 41 / 0, fails | 98.94%, fails | not met |

- **Measured: fix 1 meets items 1–5.**
- **Both of its narrowest items pass by less than their noise:**
  - item 5 by 6 lines of 14,528, within one standard error (0.08 points);
  - item 4 because the rule puts the threshold at 0.974, two validation lines above failing.
- **Proposed:**
  - fix 1 is the HTP recipe: percentile weights, min-max activations, no g split;
  - fix 3 is not needed for the margin;
  - item 6, speed and memory on the phone, is the owner's call: 11.7 ms per line and 279 ms per scene over the check, 0.38 GB peak per process (VmHWM), and 1.9–2.6 GB less free memory on the phone by the end of a process. These were measured in the fix-1 run (entry "Fix 1").
- **Unknown:** how far the pooled figure and item 4 move between rebuilds of the same recipe; no build has been repeated.

## Item 6 accepted; phase 2's check is met (phase 2): 2026-11-19

**Decided (owner, 2026-11-19, "Acceptable"):** item 6, speed and memory on the phone, for fix 1 as measured (entry "Fix 1"):
- 11.7 ms per line and 279 ms per scene over the check's 757 scenes;
- 0.38 GB peak per process (VmHWM);
- 1.9–2.6 GB less free memory on the phone by the end of a process.

**Verdict:**
- **Phase 2's check is met** on the phone's HTP by fix 1. The recipe:
  - v3's encoder as 22 attention and 22 MLP graphs per bucket on the HTP, W8A16;
  - percentile weights, min-max activations, no g split;
  - the residual stream, norms and heads on the CPU.
- It meets items 1–5 at its own threshold (0.974); items 4 and 5 pass by less than their noise. Item 6 is accepted.
- **Not done or unknown:**
  - no build has been repeated, so how far items 4 and 5 move between rebuilds is unknown;
  - energy, heat over a whole book, and speed inside the app are not measured;
  - the runner is a shell binary in `/data/local/tmp`, not part of the app;
  - QAIRT's libraries remain restricted (LICENCES.md).

## Qualcomm's NPU libraries in the app (phase 3 decision): 2026-11-19

- **Decided (owner, 2026-11-19, "Yes, bundle them",** relayed by the session "Long book UX and semantic sharding"): QAIRT's HTP libraries ship inside the Android app for the English speaker ranker. v3 in fp32 on the CPU (ONNX Runtime, MIT) stays the permissive fallback. The ADR is drafted in rune-whisperbook (0019).
- **Not settled:** whether a separately installed model pack counts as "incorporated in Your software application" under the licence; which QAIRT files ship (proposed: the runtime only, never the converters or the quantiser).
- **Recorded** in `LICENCES.md` (the QAIRT row) and `HANDOFF.md` (Decisions, Phase 3). No phase-3 code was started.

## Cast's inference crate: ort (phase 3 decision): 2026-11-19

- **Decided (owner, 2026-11-19, "Yes, use ort",** relayed by the session "Long book UX and semantic sharding"): Cast runs the model through `ort`. It loads the app's own ONNX Runtime 1.28.2 for the CPU part and for the fp32 CPU fallback. The NPU calls need a thin bridge to QNN's C API in any case.
- **Not done:** nothing downloaded. The download (proposed: `ort` and `ort-sys` 2.0.0-rc.13, `load-dynamic` and `api-28`) waits for the owner's approval, and no phase-3 code starts before it.
- **Recorded** in `HANDOFF.md` (working rules, open decision 1).
- **Update, 2026-11-19:** the owner approved the download ("Yes, download"). `ort` and `ort-sys` 2.0.0-rc.13, `libloading` 0.9.0 and `smallvec` 1.15.2 are in Cast's offline cache (checked here: the four `.crate` files are present). Recorded in `HANDOFF.md`'s working rule. Phase-3 code waits for the owner.

## Phase 3 started: the design of the Cast profile (phase 3): 2026-11-19

- **Decided (owner, 2026-11-19, "Yes, start phase 3",** relayed by the session "Long book UX and semantic sharding"): Cast's profile `en-speaker-ranker-v1` comes first.
- **Written:** `docs/phase-3.md`, covering the profile's interface, the manifest and how the NPU or CPU path is chosen, each part marked measured, proposed or unknown.
- **Measured while designing:**
  - Reading the capitalisation count from Cast's blocks instead of the source text would change the roster in 263 of 642 chapters. In whole-book mode `attribute` is granted the source bytes, which equal the training text, so the profile can use them.
  - 1,111 of v3's 3,083 model answers on the five check books name a titled roster entry with no Cast candidate of that label; the surname maps to one chapter candidate in all but one case.
- **Next:** the Cast worktree, the tokenizer port and its token-by-token check.

## Phase 3, checkpoint 1: the CPU path in Cast (phase 3): 2026-11-19

**What it is:** Cast's profile `en-speaker-ranker-v1`, rules first, then v3's fp32 graph through `ort` at 0.977. It is in the worktree `wb-worktrees/cast-en-speaker-ranker` (branch `handoff/en-speaker-ranker`), uncommitted. v3's weights are unchanged; there is no training, so there is no validation loss.

**Config:**
- `eval/phase3_parity.py` replays each chapter's recorded `cast.attribute` request through Cast's debug CLI under the profile. It compares the scenes with `work/examples`, the probabilities with `runs/v3/pred-*` and the answers with `eval/phase1_check.py`'s rule.
- `bench/android/run.sh <serial> 4 fp32` measures the graph on the phone.

**Measured** (`eval/results/phase3-parity-*.json`, `phase3-cpu-phone.json`; details in `docs/phase-3.md`, "Checkpoint 1"):
- **Tokenizer:** the port gives the same ids and offsets as Python on 2,657 of 2,657 scenes.
- **The Age of Innocence:** 168 of 168 scenes identical (facts within 1.1e-16); 2,873 of 2,873 answers equal to v3's; probabilities within 5.1e-5.
- **Harness book:** 29 of 29 scenes and 733 of 733 answers equal.
- **cast-eval, chapters 6 and 9:**
  - on v3's names: 50 right, 0 wrong;
  - on Cast's decisions: 36 right, 0 wrong, 14 vague. Cast's candidate for "Mr. Bennet" and "Mrs. Bennet" is "Bennet".
- **CPU path on the phone:** 77 ms per line, 2.0 s per scene, 1.0 GB peak (the HTP path: 12 ms and 0.38 GB).

**Verdict:**
- **Measured:** the CPU path gives v3's answers exactly.
- **Proposed, for the owner:** keep titled names as their own candidates under this profile, or accept 36 on cast-eval.
- **Unknown:**
  - the Rust-side cost on the phone;
  - the Android build of Cast with `ort`.

## Phase 3, checkpoint 2: titled names kept apart (phase 3): 2026-11-19

**Decided (owner, 2026-11-19, "Yes, keep apart"):** under `en-speaker-ranker-v1`, "Mr. Bennet" and "Mrs. Bennet" are their own Cast candidates.

**What changed in Cast** (uncommitted, branch `handoff/en-speaker-ranker`):
- the profile's `cast.mentions` joins a bare "Mr", "Mrs", "Ms" or "Dr" mention to the name after it, within one span;
- the ranker splits those back exactly to read Cast's default view, as v3 was trained on;
- decisions name the titled candidates (model answers by label, rule answers by the mention in their evidence).

**Measured** (`eval/results/phase3-parity-*.json`):
- **The Age of Innocence:** 168 of 168 scenes and 2,873 of 2,873 answers equal to v3's; 267 titled candidates.
- **Harness book:** 29 of 29 scenes and 733 of 733 answers equal; 65 titled candidates.
- **cast-eval on Cast's decisions, chapters 6 and 9:** 50 right, 0 wrong, 0 vague (checkpoint 1: 36 right, 14 vague).

**Verdict:**
- **Measured:** the profile gives v3's answers, and Cast's output now scores what v3 scores.
- **Unknown:**
  - the Rust-side cost on the phone;
  - the Android build;
  - the HTP bridge.
- **Update, 2026-11-19 (owner, "Commit Cast branch"):** committed as Cast `9b5948b` on `handoff/en-speaker-ranker`: version 1.2.0, README updated, fmt, clippy and `cargo test --locked` passing. Not pushed.

## Phase 3, checkpoint 3: Cast on Android (phase 3): 2026-11-20

**What it is:** Cast with `en-speaker-ranker-v1`, built for the phone (owner, "Android build next"). The harness book's whole chain was replayed in one warm process with the app's ONNX Runtime.

**Config:**
- `bench/cast/build_android.sh`: offline, the app's toolchain called directly;
- `eval/phase3_parity.py --emit`;
- `bench/cast/run_phone.sh <serial> work/phase3/phone-harness-en12`.

**Measured** (`eval/results/phase3-cast-phone.json`, `phase3-parity-*.json`):
- **Build:** `libwhisperbook_cast.so` is 10.7 MB, needs only `libdl`, `libm` and `libc`, and has 16 KB-aligned segments.
- **Phone:** 25 of 25 calls complete; the 12 attribute calls take 63.0 s for 733 lines (86 ms per line, the graph's own speed) at 1.0 GB peak; all 12 attribution outputs are byte-identical to the Mac's.
- **Bugs found and fixed:**
  - warm calls failed on Cast's 32 MiB limit;
  - `ort`'s default device policy (MaxEfficiency) put parts of the graph on Core ML on the Mac, 5 times slower. It is now `PreferCPU`, and the Mac runs at 19 ms per line.
- **Parity after the fixes:** 2,873 of 2,873 and 733 of 733 answers equal to v3's; cast-eval 50 right, 0 wrong.

**Verdict:**
- **Measured:** the CPU path runs on the phone in Cast's own code at the graph's speed and memory, with the same answers as the Mac.
- **Unknown:**
  - the speed inside the app;
  - energy;
  - the HTP bridge.

- **Update, 2026-11-20 (owner, "Commit as 1.2.1"):** the two fixes and `examples/ranker_replay.rs` committed as Cast `46783c3` on `handoff/en-speaker-ranker`: version 1.2.1, README note, fmt, clippy and `cargo test --locked` passing. Not pushed.

## Phase 3, step 4: the NPU bridge, designed (phase 3): 2026-11-20

**What it is:** the design of the bridge from Cast to QNN for fix 1 (owner, "Design NPU bridge"), in `docs/phase-3.md` under "Step 4". No code is written yet.

**Proposed:**
- **What runs it:** a C core in Cast, ported from `bench/htp/wb_htp_ranker.c` and compiled against QAIRT's headers behind a Cargo feature `htp` (Android only).
- **The Rust shell:** it shares the CPU path's rules, scenes and tokenizer, and runs `heads.onnx` through `ort`.
- **The profile:** `en-speaker-ranker-v1-htp`, at threshold 0.974.
- **The QAIRT runtime:** pinned in a runtime config, in the shape Voice already uses.
- **Memory:** the buckets are swapped, {1,024, 1,536} or {2,048}.
- **Power:** the burst vote is held only during a call.
- **The check:** logits bit for bit equal to phase 2's fix-1 phone run.

**Measured while designing:**
- QNN's headers are proprietary, so no bindings can go into Cast's source.
- The app already pins native runtimes by SHA-256.
- The check books have 3–6 scenes each at 2,048 tokens; the harness book has none.
- The NPU pack is 589,121,017 bytes.
- The QAIRT 2.44 runtime is 17,202,368 bytes in four libraries.
- QAIRT 2.44 is no longer under `~/qairt` on the Mac; its runtime libraries remain on the phone.
- The phone holds the g-split contexts, not fix 1's.

**Unknown:**
- whether 2.52's headers drive 2.44's libraries;
- packaging the Hexagon skel;
- the speed, energy and memory inside the app;
- the pack-licence question.

**Next:** the owner's approval of the design, then the C core (step 1 of its order).

## Phase 3, step 4, checkpoint 1: the HTP bridge's C core on the phone: 2026-11-20

**What it is:**
- the C core of `en-speaker-ranker-v1-htp` in Cast's worktree (owner, "Start the C core"), uncommitted on `46783c3`: `src/ranker/htp/bridge.c`, `src/ranker/htp.rs`, `build.rs`, the Cargo feature `htp` and `examples/htp_replay.rs`;
- ported from `bench/htp/wb_htp_ranker.c`, with errors returned instead of exits, unload and swap support, and QNN 2.x taken by pointer.

**Config:**
- `HTP=1 bench/cast/build_android.sh`, built against QAIRT 2.52's headers;
- `bench/cast/run_htp_phone.sh <serial> bridge-1`;
- `bench/cast/ab_htp_phone.sh <serial> 1 100 2`.

**Measured** (`eval/results/phase3-htp-bridge-phone.json`):
- **Parity:** 762 of 762 logits records are bit-identical to fix 1's phase-2 phone run: all 757 scenes, plus 5 after a bucket swap back.
- **Runtime:** 2.52's headers drive 2.44's libraries (API 2.33.0, HTP v73).
- **All three buckets at once:** refused with QNN error 1002, the memory error.
- **Swaps:** 0.7–1.0 s per load.
- **Speed:** the runner's, in the same phone state (A/B within the phone's 11% drift).
- **Memory:** VmHWM 323 MB.
- **Unload:** frees about half of the loaded memory at once; the rest returns when the process exits.

**Unknown:**
- the remaining memory after close;
- clippy on the `htp` code (Android only; no clippy in the app's toolchain);
- in-app speed and energy.

**Build note:** `~/.zshrc` exports `QNN_SDK_ROOT=~/qairt/2.44.0.260225`, a folder that no longer exists. The build script uses its own `HTP_SDK` (default 2.52); the shell config was not changed.

**Next:** step 2, the Rust shell and the profile.

## Phase 3, step 4: the C core committed in Cast as 1.3.0: 2026-11-20

**What:** Cast `4e410a4` on `handoff/en-speaker-ranker` (owner, "Commit C core first"), version 1.3.0, not pushed. It holds the checkpoint-1 files and a README release note. No profile uses the bridge yet.

**Checks:** on the default build, fmt, clippy (`-D warnings`) and the tests pass (90 passed, 1 ignored). The Android build with `htp` works. The staged list was source files only.

**Measured** (`eval/results/phase3-htp-bridge-phone.json`, key `committed`): the committed binary on the phone gives 762 of 762 records bit-identical to fix 1, at 11.89 ms per line, with loads of 0.6–0.75 s.

**Next:** step 2, the Rust shell and the `en-speaker-ranker-v1-htp` profile.

## Phase 3, step 4, step 2: the NPU profile written; the phone run pending: 2026-11-20

**What:** in Cast's worktree, uncommitted (owner, "Yes start it"):
- `en-speaker-ranker-v1-htp`: eleven pinned assets, threshold 0.974, the runtime config with QAIRT 2.44's four library pins, and the warm NPU path behind the `htp` feature;
- in this repository: `phase3_parity.py --path htp`, `build_android.sh CHECK=1`, and `run_ranker_htp_phone.sh`.

**Measured on the Mac:**
- the default build passes fmt, clippy and 96 tests;
- the CPU path's answers are unchanged on both books (733 of 733 and 2,873 of 2,873), and cast-eval is still 50 right, 0 wrong;
- the Android `htp` build links no `libQnn*` and keeps 16 KB alignment.

**Unknown:** whether the library pins, hashed from same-size local copies, match the phone's libraries.

**Blocked:** the phone dropped off adb; it was not re-paired. See `docs/phase-3.md`.

**Next:** the phone checks 3–5 when it is back.

## Phase 3, step 4, checkpoint 2: the NPU profile on the phone: 2026-11-20

**What:** Cast's `en-speaker-ranker-v1-htp`, still uncommitted, replayed warm on the phone (owner, "Yes") with `bench/cast/run_ranker_htp_phone.sh`.

**Measured** (`eval/results/phase3-ranker-htp-phone.json`):
- **Parity:** answers equal to fix 1's phone predictions at 0.974 on 733 of 733 harness lines and 2,873 of 2,873 lines of The Age of Innocence, with probabilities within 6e-7.
- **cast-eval:** 58 right, 0 wrong.
- **Pins:** the library pins match the phone's libraries.
- **Against the CPU path, same day, same binary:** 11.4 s against 66.1 s on the harness book, and 79.6 s against 498.4 s on The Age of Innocence (5.8 and 6.3 times faster). Peak memory 267 against 1,016 MB, and 612 against 1,331 MB.
- **Refusals:** a missing runtime config and a wrong `ADSP_LIBRARY_PATH` give `unsupported`; a flipped context byte gives `integrity_failure`.
- **Unload:** it returned the memory in three of four runs.
- **The CPU path in the new build:** its phone outputs are unchanged.

**Unknown:**
- in-app speed, memory and energy;
- `resource_exhausted` end to end;
- the memory missing after one run's unload.

**Next:** the Cast commit when the owner asks.

## Phase 3, step 4: the NPU profile committed in Cast as 1.4.0: 2026-11-20

**What:** Cast `fe559c9` on `handoff/en-speaker-ranker` (owner, "Yes commit it"), version 1.4.0, not pushed.

**Checks:**
- fmt, clippy and 96 tests pass;
- the Android build works;
- the 1.4.0 binary gives the same 25 outputs on the phone for the harness chain;
- the staged list held source files only.

**Rule:** every verified checkpoint is now committed, in the sibling worktrees too, and never pushed (owner, "Always commit it will keep the history for later reviews").

**Next:** the app step in `whisperbook-android`.

## Phase 3, step 5, checkpoint 1: the ranker inside the app: 2026-11-20

**What:** `whisperbook-android` `feature/en-speaker-ranker` `03b05c9` (1.3.0), after main's uncommitted icon work was committed as `1e5c739` (1.2.6) (owner). The app gets two ranker packs, the NPU runtime in the APK, and English books routed to the NPU pack, then the CPU pack, then Qwen.

**Measured on the phone, harness book, inside the app:**
- 1,206 of 1,206 decisions equal Cast's replays, by label, for both packs;
- chapters 2–12 take 10.7 s on the NPU against 65.7 s on the CPU;
- peak memory 553 MB against 1.30 GB.

**Also:**
- **Bug fixed:** later chapters always required Qwen's pack.
- **Hugging Face:** a model card and a staging script, `hf/`. Nothing is uploaded: the repo id, and whether the QAIRT-compiled context binaries may be published, are the owner's.

**Next:** the Hugging Face upload, with the owner's repo id.

## Phase 3, step 5: the ranker and its dataset on Hugging Face: 2026-11-20

**Published, public (owner):**
- `chakibmed/literary-speaker-attribution-ettin-150m` (MIT, `12b88f9`): the CPU pack, and the NPU pack without its six QNN context binaries;
- `chakibmed/literary-speaker-attribution-pdnc` (CC BY 4.0, `b6eec32`): 20 public-domain PDNC novels, 63,008 labelled spans, split by book as v3.
- Every file was checked against the local copy after upload.

**App:** `d9d4b20` (1.3.1) pins the download URLs to that commit.

**Note:** its install on the phone stopped the owner's manual import (owner: continue).

**Open:**
- publishing the context binaries (licence);
- an in-app download check.

## Phase 3, step 5: NPU pack by ZIP, the fallback fixed, licence precedents: 2026-11-20

**What (owner):**
- the NPU pack's ZIP (589 MB, stored) was built and imported into the app on the phone through `ModelPacks.import`, and verified in 1.6 s;
- `whisperbook-android` `e6840c2` (1.3.2) fixes a design gap found in the owner's manual test: a missing NPU pack now falls back to the CPU ranker when that one is on.
- The owner's test also showed that the CPU pack installs from Hugging Face.

**Licence research** (`docs/research/2026-11-20-qualcomm-licence-precedents.md`):
- Qualcomm publishes the 2.44.0 runtime on Maven under a grant matching ours.
- Qualcomm and at least eight third parties publish QNN context binaries under the upstream model's licence, without the runtime libraries.
- Open, for a lawyer: whether a context binary is "Software" under the AI Stack licence.

**Gap:** the APK ships QAIRT's libraries without Qualcomm's licence and notice files.

**Next (owner):**
- publish the context binaries?
- ship the licence files, or take `qnn-runtime` from Maven?

## The GPU route, first measurement: 2026-11-20

**What:** v3's static encoder on the phone's GPU through QNN's GPU backend (QAIRT 2.52, `bench/gpu/`), fp16, on phase 2's 757 scenes, with the heads on the Mac. Paused before the fp32 and the rest of the hybrid runs, because the owner needed the phone.

**Measured** (`eval/results/gpu-phone-fp16.json`):
- **Answers:** fp16 keeps the CPU path's answers on 99.88% of the test novels' lines, at the CPU's own threshold, 0.977. Precision equals the CPU's; cast-eval is 51 right, 0 wrong.
- **Speed:** 305 / 554 / 906 ms per scene by bucket, 1.6–1.9 times the NPU's.
- **Setup and memory:** building the kernels takes about 5 s per bucket and process; `qnn-net-run` peaks at 1.3 GB.

**Estimate:** a whole book takes about 1.5 times the NPU path's time, and about 4 times less than the CPU's.

**Next:** fp32 and the rest of hybrid; caching the kernels; then deciding whether the GPU belongs in Cast, as the route for other Snapdragon phones.

## The GPU route, the other precision modes: 2026-11-20

**What:** the paused timing runs, resumed on the owner's "Resume now": hybrid at 1,536 and 2,048 tokens, then fp32 on every bucket. They ran with `NOPULL=1`, so speed only; the answers weren't collected.

**Measured** (`eval/results/gpu-phone-fp16.json`, per scene, encoder only):
- **Hybrid:** 1,636 ms at 1,536 and 2,488 ms at 2,048, against fp16's 554 and 906.
- **Fp32:** 764 ms at 1,024, 2.5 times fp16's 305.
- **So fp16 is the GPU's fastest mode** on every bucket measured, and the only one worth carrying forward.
- **Kernel builds:** 2.6–2.9 s per bucket in these runs, against 4.8–6.3 s in the first ones; the reason wasn't checked.
- **Peak memory:** `qnn-net-run` peaked at 1.3 GB, as before.

**Unexplained:** hybrid grows 3.4 times from 1,024 to 1,536 tokens, against fp16's 1.8 times. Thermal state and GPU clocks weren't logged.

**Stopped:** the phone dropped off adb (Wi-Fi) during fp32 at 1,536. Per the standing rule, it wasn't re-paired. Fp32 at 1,536 and 2,048 is not run.

**Next:** the GPU in Cast is the owner's call. Fp16 is the mode to use, and fp32 doesn't need finishing for that choice.

## The GPU path in Cast: 2026-11-20

**What:** the owner's "Yes, build it". Cast 1.5.0 (`06e8b0b`, not pushed) adds `en-speaker-ranker-v1-gpu`: v3's encoder unquantised on the Adreno GPU in fp16, then the NPU pack's heads. The pack is one DLC of 317 MB whose three bucket graphs share fp16 weights (`bench/gpu/pack.sh`), 325 MB with the heads and the tokenizer.

**Measured** (`eval/results/phase3-ranker-gpu-phone.json`):
- **Answers:** the same as the CPU path on 99.96% of the test novels' lines, at threshold 0.977 and equal precision. cast-eval is 50 right, 0 wrong.
- **Through Cast:** the GPU build's answer on all 733 harness lines and all 2,873 of *The Age of Innocence*.
- ***The Age of Innocence*, speed:** 127 s, against 80 s on the NPU and 498 s on the CPU.
- **Peak memory:** 1.4 GB, the highest of the three paths, reached while the graphs load. After loading, the process holds about 480 MB.
- **Load:** 8.7–9.2 s when the kernels are built, 6.5–6.8 s from the kept kernels.

**Found on the way:**
- **Input conversion:** the GPU refuses the float32-to-float16 Convert that `--preserve_io_datatype` adds, so the bridge converts fp16 inputs and outputs itself.
- **System library:** QAIRT 2.44's cannot read a DLC written by 2.52.
- **One System library for both paths:** the NPU bridge on 2.52's System library gave bit-identical logits in one run of 762 records. Another run had one scene off by 0.12 in a logit, with no answer changed; the 2.44 control was bit-identical.

**Next (owner):**
- ship 2.52's `libQnnSystem.so` for both paths?
- which phones get the GPU path?
- then the app.

## One QNN System library, QAIRT 2.52's: 2026-11-20

**What:** the owner's "Yes, use 2.52".
- **Cast 1.5.1** (`2fb0422`): the NPU path pins 2.52's `libQnnSystem.so`; its HTP files stay at 2.44.
- **App 1.3.3** (`1b95dfe`): ships that System library. Nothing is pushed.

**Measured:**
- **Through Cast:** fix 1's answer on every line of both parity books, probabilities within 6e-7.
- **In the app:** the harness book's 1,206 decisions equal 1.3.0's, at the same speed and memory.
- **Refusals:** a config naming 2.44's System library is refused (`integrity_failure`).

**Caught:** the app commit at first included the worktree's `.toolchain` symlink. `git add -A` staged it, because `.gitignore`'s `.toolchain/` does not match a symlink. It was amended out before anything left the machine.

**Next:** the GPU path in the app.

## The GPU path in the app: 2026-11-20

**What:** the owner's "Yes, start it". App 1.4.0 (`636fb7e`, not pushed):
- adds the GPU ranker pack, imported from a ZIP;
- ships `libQnnGpu.so` and declares `libOpenCL.so`;
- tries the ranker packs in the order NPU, GPU, CPU, using the first one installed.

**Measured** (harness book, on the phone):
- **Decisions:** all 1,206 equal Cast's GPU replay.
- **Speed:** chapters 2–12 in 20.6 s, against the NPU's 11.0 s and the CPU's 65.7 s. The first chapter carries a 7 s GPU load; the import's 16.6 s includes the one-time kernel build.
- **Memory:** a 1.58 GB peak.

**Next (owner):**
- publish the DLC?
- which phones get the GPU pack?
- the GPU's peak memory.

## A 2,390-page PDF on the NPU, in the app: 2026-11-20

**What:** the owner's "benchmark the book … it takes time then it breaks, use the NPU for this one".
- The NPU pack was imported again from its ZIP.
- The app's Try again re-ran the owner's import of their private 2,390-page omnibus PDF.
- New script: `bench/android/watch_import.sh`.

**Measured:**
- **Result:** "Book ready" in 9 min 44 s, with no break.
- **Time split:**
  - about 3 min 44 s for segmentation and mentions over 36 chapters;
  - about 6 min for the first chapter's attribution.
- **Peak:** 1.89 GB.
- **Heat:** the phone reached thermal status 3 ("severe") at 8 min 55 s, with the battery at 42 °C.

**Found:**
- **Chapter detection:** the first chapter holds 77% of the book's blocks (3.74 M characters). The import attributes it in one Cast call.
- **Crash records:** `:preparation` ran out of memory 5 times at 16:49. Each time it was in the conductor's artifact verification (`decode_verified_json` into `serde_json::Value`), and the same library ships in 1.4.0.

**Proposed, not measured:** on the CPU path, that one call would pass the import worker's 660 s limit. The owner's import ran there, because their library held only the CPU pack.

**Next:** this book's preparation stage, with the native timings on, when the phone is free.

## The preparation stage on that book: reproduced, 2026-11-20

**What:** the owner's "Yes phone is free". Get the story ready, run twice on the imported omnibus. New on-phone sampler: `bench/android/prep_maps_sampler.sh`.

**Measured:**
- **Both runs aborted** within 9.2 and 10.2 s, at "Checking character inputs and choosing voices", after `malloc(632) failed`. The stack is the same conductor verification as the 16:49 crashes.
- **Run 2, the process:** grew to 3.72 GB on a phone with 15.6 GB of RAM. 8.4 GB was available 4 s before the crash, with the process at 0.66 GB. It filled 18 of Scudo's 256 MB small-object regions.
- **Run 2, the mappings:** 31,009 secondary mappings, mostly 4 KB plus an 8 KB guard, for 66,134 in all.
- **What you see:** the reader silently returns to "Not ready yet".

**Reading:** the conductor decodes the book's 9–25 MB artifacts into `serde_json::Value` trees, in two workers at once. It exhausts the allocator's per-size regions, then the kernel's mapping limit. The phone's RAM is not what runs out.

**Next:** this belongs with the long-book work: the chapter split, and the conductor's verification memory.

## The long-book fixes together, 2026-11-21

**What:** the owner's "Yes, combine them". App 1.5.1 (`17a572c`, branch `integrate/long-book-1.5.1`) combines:
- the listening-session feature (app 1.5.0);
- Conductor 1.4.2;
- Document 1.5.0;
- Voice 1.1.1.

The three libraries were rebuilt from their commits.

**Measured, emulator** (Cast off):

| | 1.4.1 | 1.5.1 |
|---|---|---|
| Import | 735–840 s | 303 s |
| First take | 28.3 s | 17.7 s |
| Preparation peak | 2.28 GB | 1.17 GB |

The web-address passage passes. 12 minutes of listening ran with no revision conflict and no crash.

**Measured, phone** (NPU ranker):
- **Import:** 32 min 14 s. Almost all of it was 201 × 2 Cast calls of about 4.5 s each.
- **First take:** ready in 58.0 s and heard. On 1.4.0, preparation ran out of memory.
- **Preparation peak:** 1.16 GB.
- **Errors:** none.

**Proposed, not measured:** the slow phone import is mostly screen-off CPU limits, since Document's single-call stages also ran 10 times slower than on the emulator.

**Rerun with the screen on** (owner: "Yes, phone is free"):
- **Import:** 14 min 31 s instead of 32 min 14 s.
- **Cast segment and mentions:** 2.05 s per call instead of 4.3–4.7 s.
- **Document's steps:** about 4 times faster.
- **First take:** unchanged at 57.8 s.

Screen-off throttling explains about half the import time. Most of the rest is a fixed Cast cost of about 2 s per call, which 201 chapters multiply.

**Cast profiled on the phone** (owner: "Yes, profile Cast"; simpleperf, call graphs):
- 97% of a chapter call's time goes into loading and re-verifying the whole reading-book closure (25 + 14.6 + 10 MB). The canonical-JSON re-serialisation alone takes 47%.
- The segmentation and mention rules themselves take under 1.5%.
- Two-thirds of the cycles are in Scudo's allocator.
- Nothing is cached between calls. The app sends the whole book on each of the 402 calls.

**Cast 1.5.2** (`a08621c`; app 1.5.2 `7760d02`; owner: "Yes, fix Cast"): a process now verifies a book's inputs once, and keeps them while the files are unchanged and granted.

| | Before | After |
|---|---|---|
| Emulator import | 303 s | **33 s** |
| Phone import, NPU | 14 min 31 s | **52 s** |
| Segment / mentions per call, phone | 2.05 s | 26–30 ms |

- **Outputs:** identical on both devices, with ids mapped.
- **Memory:** the `:import` peak rose to 1.71 GB on the emulator and 1.42 GB on the phone. The cause is not measured.

**The import is now mostly Document's extract and prepare.**

**Passages on the phone** (owner: "Yes, measure it"; app 1.5.3 `d09c510`, 15 min at the lock screen):
- **Ready:** 31 passages, 102.5 s of audio.
- **Rate:** about 27 s to prepare each passage of about 3.3 s of audio.
- **Where the time goes:** in the windowed chapter, 57% is the app re-hashing the book's large files for each operation's grants and closures (3.0 s a call). Synthesis takes 18% (4.9 s a passage, slower than real time by itself), Voice prepare and timing 16%, and Conductor commands 10%.

**App 1.5.4** (`21cbab8`; owner: "Yes, fix the app"): verified digests are kept per file identity, and the grant cache's bound is raised from 256 to 4,096 artifacts.
- **On the phone, hash cache only:** 22 s per recording instead of 27 s, grants 2.3 s a call instead of 3.0 s.
- **The bound:** shown by a device test, not yet on the phone, which was in use.
- **Contiguous playback stops at a punctuation-only utterance** that Voice refuses: 138 of them in this book.

**1.5.4 on the phone, both parts** (owner: "yes"; screen on and charging this time):
- **App grants:** 0.027 s per call instead of 3.0 s.
- **Per recording:** 9.7 s, of which synthesis is 3.9 s, `voice.prepare` 2.8 s, Conductor 2.4 s and timing 0.9 s.
- **Then preparation stopped** on the punctuation-only utterance (`limit_exceeded`). It stops preparation, not just playback.

**Merged with the punctuation fix** (app 1.5.6 `ac4a70f`; owner: "Yes merge them"):
- On the phone, letterless passages are left out with no error.
- Each "leave out" is a Conductor `correct` command that took 381 s and 424 s on the phone.
- Preparation made only 8 recordings in 15 minutes.

**The Conductor's `correct`, profiled on the phone** (owner: "Yes, profile it"):
- **Duration:** one "leave out" correction took 420 s.
- **Where:** 75% in `authority::place`, which for each of about 40,000 reading blocks scans the whole source map, and the raw blocks, by comparing `block_id` strings. JSON indexing took 33% and `memcmp` 33%.
- **Fix, proposed:** index both maps by `block_id` once per call.

**Conductor 1.4.3** (`1438d37`; app 1.5.7 `d4acd9f`; owner: "Yes, fix it"):
- `place` now indexes the source map and the raw blocks once per call.
- On the phone a "leave out" correction takes 3.0 s and "read it too" 1.8 s, against 381–424 s before. Outputs match the frozen 1.4.2 form.
- Preparation in 15 minutes: 94 passages, about 9.4 s each.

## Phase 4 planned; steps 1 and 2: files checked once per process, 2026-11-21

**What:** the owner's "plan the next phase and start implementing it and look for what we can do in parallel if we have room for it in memory, another option would be pipelining where we split the work over the cpu gpu and npu". The plan and everything below are in [phase-4.md](phase-4.md).

**Measured first** (the phone's 1.5.7 run and a profile already on disk):
- A recording takes 9.6 s for 3.4 s of audio: 0.35 s of audio per second of preparation.
- One native call is in flight 90% of the time, on about one core of eight, with 5.8 GB of memory free.
- The speech model is 12% of the preparation threads' cycles. Software SHA-256 is 33.5%. The rest is mostly re-reading and re-checking the book's JSON on every call.

**So the plan is (proposed):**
1. Voice checks a book's files once per process.
2. The Conductor does the same.
3. The app prepares the next passage while the last one's commands run.
4. Two or three synthesis lanes.
5. The next chapter is attributed on the NPU while speech goes on.
6. Speech on the GPU only if the model is then more than half of a passage and the check is not met.

**Done:**
- **Voice `2098948`** (step 1) and **Conductor `f57c7d2`** (step 2, written by a parallel worker, read and re-tested here). Neither is pushed, and neither has a new version number.
- **Apps 1.5.8 `4ae2c36` and 1.5.9 `806ea16`** swap in the two libraries, one at a time.
- **Two tools here:** `bench/android/prep_rate.sh` runs the app's preparation test, and `bench/android/native_timing.py` reports where the time went and counts the audio from the takes.

**Measured on the emulator** (the omnibus, 5 minutes of preparation):

| | 1.5.7 | 1.5.8, Voice | 1.5.9, Voice and Conductor |
|---|---|---|---|
| One recording | 7.79 s | 2.01 s | **0.94 s** |
| Audio per second of preparation | 0.43 s | 1.66 s | **3.67 s** |
| The three Voice calls | 5.97 s | 0.56 s | 0.59 s |
| A Conductor command | 1.05 s | 0.62 s | 0.069 s |

No error in any run. Each library gives the outputs of the one it replaces, checked on the Mac.

**Not measured:** the phone, where the model is slower than on the emulator. The runs wait for the owner's go-ahead.

## Phase 4 on the phone: 1.2 s of audio per second with the screen on, nearly nothing with it off, 2026-11-22

**What:** phase 4's phone runs, on the owner's "Yes, phone is free" and "You have the hand on the phone". Each is 15 minutes of preparation on the omnibus, with `bench/android/prep_rate.sh`. Details in [phase-4.md](phase-4.md#the-phone-runs-2026-11-21-and-22).

**Found (measured):**
- **App 1.5.9 stopped after 9 min 52 s,** at chapter 3, with `unaccepted_character`. Cast's ranker names a speaker with an empty evidence list. The app accepted only candidates with evidence, and the Conductor's planner refuses a fragment whose candidate was not accepted.
- **App 1.5.10 `36197c1` fixes it** (`whisperbook-android`, not pushed). A new device test fails with 1.5.9's code and passes with 1.5.10's.
- **With the screen off, preparation nearly stops.** The phone was in full Doze 2 min 40 s after the screen went off, and from then on its CPU ran 0–7 s a minute. The app holds no wake lock.

| App 1.5.10, phone | Audio per second of preparation |
|---|---|
| Locked, woken every 10 s, not charging | 1.20 |
| Unlocked, app in front, charging from minute 10 | 1.23 |
| Screen off, not charging | 0.14 |
| For comparison: 1.5.7, unlocked, charging | 0.35 |

- **Speech synthesis is now half of a recording:** 1.3–1.9 s a passage. A command takes 0.22–0.31 s, and `voice.prepare` 0.15 s.
- **Memory and heat are within the check:** a 1.67 GB peak, at least 7.1 GB available, and thermal status at most 1.
- **The check is not met:** 1.20–1.23 against 1.5 with the screen on, and 0.14 against 1.0 with it off.

**Also, the tools:**
- `bench/android/prep_rate.sh` reconnects a phone that drops off wireless debugging. It keeps capturing the log across drops, and waits for the test's result file.
- `COLLECT=only` collects a run that ended while the phone was off adb.
- The script now also keeps each take's file time and the phone's battery history from the run's start.
- `native_timing.py` warns when the log covers less of the test than the takes do.

**Next (proposed):** step 2b, a partial wake lock while the workers prepare or import; then step 3.

## Step 2b: the workers keep the CPU running with the screen off, 2026-11-22

**What:** the owner's "Yes, start 2b". App 1.5.10 made 0.14 s of audio per second on the phone with the screen off, because nothing kept the CPU running. Details in [phase-4.md](phase-4.md#step-2b-preparation-and-import-keep-the-cpu-running-2026-11-22).

**Done:** app 1.5.11 `5bdc3d6` (`whisperbook-android`, not pushed).
- The preparation and import workers hold a partial wake lock while they work.
- The lock renews on progress, and lapses 30 minutes after the last progress.

**Checked:**
- 6 unit tests, and a device test that fails when the lock is never taken.
- On the emulator, the lock is held in every sample of a 3-minute screen-off run, and gone after it.

**Measured on the phone** (the owner's "Yes, run it", screen off, not charging):
- **1.24 s of audio per second of preparation,** and 1.23 in full Doze, against 0.14 with 1.5.10.
- **The CPU ran every second of Doze** while the lock was held, and the lock was gone when the worker stopped.
- **The preparation finished every chosen chapter** after 583 s ("Ready to listen").
- **The check now:** screen off is met (1.24 against 1.0). Screen on is not (1.20–1.23 against 1.5). Memory and heat are within it.

**Next (proposed):** step 3. The next phone rate run needs more chapters chosen, or a fresh copy of the book: the chosen ones are all prepared.

## Step 3: the next passage is voiced while the last one's commands run, 2026-11-22

**What:** the owner's "Yes, start step 3". Details in [phase-4.md](phase-4.md#step-3-the-next-passage-is-voiced-while-the-last-ones-commands-run-2026-11-22).

**Done:** app 1.5.12 `cf7756a` (`whisperbook-android`, not pushed; it was `92d195d` before its phone result was added).
- Each passage's Voice work runs on one lane thread.
- The next passage is voiced there while the loop runs the last one's Conductor commands.
- Work done ahead is used only for the very same work item.

**Measured on the emulator,** from one snapshot, on the same 174 passages:
- 1.5.11 took 175.4 s, and 1.5.12 took 119.2 s: 4.96 s of audio per second, against 3.37.
- Both made byte-identical audio.
- Two native calls were in flight 46% of the time, against 2.7%.
- The peak memory was the same.

**Measured on the phone** (the owner's "Yes, run it", screen on, not charging, chapter 5):
- **1.36 s of audio per second,** against 1.20–1.23 for 1.5.10. Two calls were in flight 59.5% of the time.
- **The check's screen-on item (1.5) is still not met.**
- **The Conductor is now the slower lane.** A command took 0.54 s beside a synthesis and 0.41 s alone, against 0.22–0.30 s earlier in the book.
- **Heat:** synthesis slowed after 6 minutes, at thermal status 1.

**Next (proposed):** step 3b. Find why a Conductor command grows with the book, and cut the heads per recording.

## Step 3b, first part: a passage's render request no longer rebuilds the whole book, 2026-11-22

**What:** the owner's "Yes, start 3b". Details in [phase-4.md](phase-4.md#step-3b-why-a-conductor-command-grows-with-the-book-2026-11-22).

**Found (measured, `simpleperf` on the emulator):**
- 54% of a Conductor command was `rebuild_overlays`, which recomputes every line of the book.
- It ran on each passage's render registration, which reads none of it.
- Heads and pages are mostly decoding the whole state row.

**Done:**
- Conductor `ad52c88` skips that rebuild for render requests alone.
- `refresh_wanted` computes one key instead of three for an unchanged line.
- The rebuild's quadratic search is now an index.
- App 1.5.13 `7856923` ships it (it was `503f361` before its phone result was added). Neither is pushed.

**Checked:** 310 Conductor tests pass, including an equivalence test over 13 steps.

**Measured on the emulator:**
- A command took 0.060 s instead of 0.118 s, with byte-identical audio.
- The rate barely moves there, because synthesis is the slower lane.

**Measured on the phone** (the owner's "Yes, run it", screen on, not charging, chapter 5):
- **1.79 s of audio per second,** against 1.36 for 1.5.12. A command took 0.22 s instead of 0.52.
- **The check's speed items are met.** Screen off was met earlier, with 1.5.11.
- **Heat is not:** thermal status 2 in the last 3 minutes, with the battery at 41 °C.

**Next (proposed):** step 3b, second part. Stop decoding the same state about nine times per recording, to save work and heat.

## Step 3b, second part: an unchanged book is decoded once, 2026-11-22

**What:** the owner's "Yes, start it". Details in [phase-4.md](phase-4.md#step-3b-second-part-an-unchanged-book-is-decoded-once-2026-11-22).

**Done:**
- Conductor `f3d0bac` keeps the last states it decoded or stored, with their exact rows, and reuses one while the row is the same.
- App 1.5.14 `3bb1ff3` ships it (it was `e7c2beb`, then `1980030`, before its phone results were added). Neither is pushed.

**Checked:** 312 Conductor tests pass. In tests, every reuse is checked against a fresh decode.

**Measured on the emulator:**
- A head took 0.005 s instead of 0.016 s.
- All Conductor calls took 40% less time.
- The audio is byte-identical, and the rate moves little because synthesis is the slower lane there.

**Next (proposed):** 1.5.14's phone run with the screen on.

**Measured on the phone** (the owner's "Yes, unplugged now", screen on, not charging, chapter 5):
- **1.93 s of audio per second** with 1.5.14 `3bb1ff3` (it was `e7c2beb`, then `1980030`, before its phone results were added), against 1.79 for 1.5.13.
- **The Conductor's calls** took a head 0.022 s instead of 0.102 s, and about 0.8 s per recording instead of 1.6 s.
- **Heat:** thermal status stayed at 1 while preparing, and reached 2 for half a minute just after.
- **The check is met with the screen on,** heat at the limit.

**Next (proposed):** a 1.5.14 run with the screen off.

## 1.5.14 with the screen off: 2.40 s of audio per second, and too hot, 2026-11-22

**What:** the owner's "Yes, run it". 15 minutes with the screen off, after the phone cooled to 31 °C, on chapter 6, chosen in the app just before. Details in [phase-4.md](phase-4.md#step-3b-second-part-an-unchanged-book-is-decoded-once-2026-11-22).

**Measured:**
- **2.40 s of audio per second with the screen off,** in full Doze, until the phone was picked up 9 minutes in. With the phone in use after that, 1.76.
- **The import's wake lock worked with the screen off** while it attributed the chapter.
- **Heat:** thermal status reached 2 after 9 minutes with the screen off, and 3 later with the phone in use.

**The check:** every speed item is met with room to spare. Heat is not, because nothing in the app paces preparation for heat. The Conductor would stop only at "critical", and the app never reports the thermal state to it.

**Next (proposed, the owner decides):** step 3c, pacing by heat.

## Step 3c: preparation waits while the phone is hot, 2026-11-22

**What:** the owner's "Yes, start 3c". Details in [phase-4.md](phase-4.md#step-3c-preparation-waits-while-the-phone-is-hot-2026-11-22).

**Read on the phone:**
- The thermal status follows the skin temperature: 2 at 43 °C.
- The phone publishes the headroom of each status.

**Done:** app 1.5.15 `6f5a301`, not pushed.
- Before voicing a passage, it waits while Android's headroom forecast is within about 1 °C of status 2.
- It resumes about 2 °C below, checking every 10 s, with at most 5 minutes per pause.

**Checked:**
- 8 unit tests and 2 device tests.
- On the emulator, which reports no heat, it never waited, and the audio is byte-identical with 1.5.14.
- `prep_rate.sh` records the skin temperature.

**Next (proposed):** 1.5.15's phone run with the screen off.

**Measured on the phone** (the owner's "Yes, run it", screen off, not charging, 1.5.15 `6f5a301`, which was `b717875` before its phone result was added):
- **1.78 s of audio per second,** with 190 s of pauses in 15 minutes.
- **The status still reached 2 in 11 of 96 samples,** and 3 in 2. Each time was just as a pause began: the phone's skin reading jumps 2–3 °C when the CPU goes idle (+1.34 °C on average for busy-to-idle samples, +0.17 °C for busy-to-busy).
- **The check:** heat is still not met.

**Next (proposed):** rests between passages that grow gradually, starting near 40 °C, so the load never drops all at once. It needs the phone charged first.

## Step 3c, second try: rests that grow as the phone warms, 2026-11-22

**What:** the owner's "Yes, build it". App 1.5.16 `d331cf7`, not pushed.
- It rests before each passage, from nothing at about 40 °C of skin to 6 s about 0.6 °C under status 2.
- 1.5.15's long stop is kept only at status 2.

**Checked:**
- 10 unit tests, and 20 device tests on the emulator.
- On the emulator, whose fake thermal HAL reads warm, it rested 2.75 s before every passage as called for, with byte-identical audio.

**Next:** its phone run with the screen off, once the phone is charged, cooled and unplugged.

## While the phone charged: the two-second rule in Voice and Cast, and step 5's design, 2026-11-22

**What:** the owner's "we can proceed with the steps that doesn't require this one while the phone is charging".

**Done (on branches, not in the app, not pushed):**
- **Voice `91c9036`:** a file is taken as verified only once its last change is two seconds old, as in the Conductor. A new test fails without it, and 61 tests pass.
- **Cast 1.5.3 `da20cb1`:** the same rule. A new test fails without it, and 107 tests pass.
- **The three libraries now agree.** Shipping the two is held back so that 1.5.16's phone run measures only the pacing.

**Designed (proposed):** step 5, the gap at a chapter boundary. Details in [phase-4.md](phase-4.md#step-5-the-gap-at-a-chapter-boundary-design-proposed).
- At each chapter start, preparation runs `cast.reconcile` over the whole book's mentions once per new character: 4–11 s each, about 30 s for chapter 6's five.
- Proposed, in order:
  1. one reconciliation per chapter;
  2. preparation stays alive across the boundary;
  3. the next chapter attributed while the current one is voiced.

## Step 5, first part: one reconciliation per chapter, 2026-11-22

**What:** the owner's "Yes, start it". App 1.5.17 `cd566b6`, not pushed.

**Read:** Cast's `cast.reconcile` builds its candidates from the mention sets alone, and the accepted cast only becomes the proposal's base. So one reconciliation gives what one per character gave.

**Done:** a chapter's new characters are accepted from one reconciliation and one `accept_cast`.

**Checked:**
- A new device test imports a four-speaker book twice. One by one, it took 4 reconciliations and 4 cast revisions; together, 1 and 1, with the same bindings and aliases.
- The test fails against a placeholder that loops over the old call.

**Not measured:** the phone at a chapter start. 1.5.16's phone run is still pending, with its APKs kept apart.

## Step 5, second part: preparation stays alive across the boundary, 2026-11-22

**What:** the owner's "Yes, start it". App 1.5.18 `60b3b0b`, not pushed.
- At a chapter with no attribution, the preparation worker waits in its process while the import worker attributes it, then goes on there.
- It no longer exits and restarts with its voices reloaded and its caches empty.

**Checked:**
- 5 unit tests.
- An opt-in device test on the measured book: on the emulator, preparation stayed alive while the import attributed chapter 5 in 4 s, then went on in the same process.
- With the new path turned off, the process died and the test failed.

**Not measured:** the phone.


## The phone runs of 1.5.16 and 1.5.18, and app 1.5.19, 2026-11-22

**What:** the owner's "Charged, unplugged now". Details in [phase-4.md](phase-4.md#the-phone-runs-of-1516-and-1518-2026-11-22-evening).

**Measured on the phone, screen off, unplugged:**
- **1.5.16 alone:** chapter 6 ran out after 9.4 minutes, and the power button was pressed at 8.1. Thermal status 1 at most; too short to judge the heat.
- **1.5.18, 15 minutes with 1.5.16's pacing:** thermal status 1 at most in all 84 samples, at 1.37 s of audio per second. There were 238 s of rests and stops, 28% of the time. 1.5.15 gave 1.78 s, with status 2 in 11 of 96 samples.
- **1.5.18 at a chapter start:** 55.6 s from the import's end to the first recording (chapter 9), against about 102 s for 1.5.14 (chapter 6).
  - The gain comes from 1.5.17's single reconciliation.
  - The kept process (1.5.18) went on after the import every time, but shows no gain at a run's start: it had loaded nothing before the handover.

**Fixed:** the chapter-start device test read the book while the worker wrote it, and ended before any recording. App 1.5.19 `a1e43a0` is a test-only change.

**The check:** every item is now met on the phone, heat included, from one 15-minute run sampled every 10 s.

**Tool:** `bench/android/prep_rate.sh` takes `TEST=` to run another opt-in test of the measured book under the same capture.

## Step 5, third part: the chapter's character files checked during the import, 2026-11-22

**What:** the owner's "Yes, start it". App 1.5.20 `7d0139a`, pushed to its private remote.
- While the import attributes the next chapter, the waiting worker checks the files the chapter's first acceptance reads.
- On the phone, that check took 11.1 s cold, after the import.

**Measured on the emulator** (one snapshot, the same chapter): the check after the import took 6 ms instead of 1,604 ms, with the same first take.

**Not measured:** the phone.
- **On the phone (owner, "Yes, run it"), chapter 10:**
  - The check ran beside the import and finished 0.6 s before it.
  - The chapter brought no new character, so the case it targets was not measured.
  - From the import's end to the first recording: 13.7 s.
- **On the phone (owner, "Yes, run them"), chapter 11, which brought new characters:**
  - From the import's end to the first recording: 39.0 s, against 55.6 s at chapter 9 with 1.5.18.
  - The closure check after the import took 15 ms instead of 11.1 s.
  - Cast's cold `cast.reconcile`, 15.6 s, is now the largest step.

## Step 5, fourth part: Cast warmed during the import (design), 2026-11-22

**What:** the owner's "Yes, design it". Details in [phase-4.md](phase-4.md#step-5-fourth-part-cast-warmed-during-the-import-design-proposed).
- **The problem:** Cast's cold `cast.reconcile` (15–16 s, against 4–5 s warm) is now the largest step of a chapter start.
- **Proposed:** `wb_cast_warm`, a process hint outside the wire protocol, started at the beginning of the import. It fills Cast's two per-process caches (verified files, and the decoded 25.4 MB reading book) and writes nothing.
- **Rejected:**
  - a throwaway reconciliation, which writes a 15 MB unused artifact per chapter;
  - a new wire operation, which changes Cast's contract.
- **Expected:** a chapter start with new characters in about 28–31 s instead of 39.0 s. Unknown until measured.
- **Needs the owner:** a Cast version (1.5.4 on 1.5.3, which would ship the two-second rule as well), and whether a no-output warm-up may read what named roots lead to without a grant list.

## Step 5, fourth part, built: Cast warmed during the import, 2026-11-22

**What:** the owner's "Yes, build it". Cast 1.5.4 `aa1a384` (`wb_cast_warm`) and app 1.5.21 `c2d7109`, both pushed to their private remotes.

**Checked:**
- 112 Cast tests and 231 app unit tests pass.
- 25 device tests pass on the emulator. The new one fails with the old Cast library.

**Measured on the emulator** (4 cores, one snapshot, two runs each):
- The reconciliation after the import took about 1.05 s instead of 3.6 s, but the import took about 3.4 s longer, even at background priority.
- From the import's start to the first recording: even, 44.6 s against 45.0 s.

**Not measured:** the phone, which decides it.
- **On the phone (owner, "Yes, run them"),** charging, two chapter starts:
  - **Chapter 13, with new characters:** `cast.reconcile` took 3.2 s instead of 15.6 s. From the import's start to the first recording: 49.9 s, against 53.7 s (chapter 11, 1.5.20).
  - **Chapter 12, with no new character:** 36.6 s against 28.5 s (chapter 10). The worker waited 7.2 s for warm-ups, which take about 20 s each at background priority, longer than the import.
  - **Net: small, and negative without new characters.**
- **Stopped** at the merge queue's request: no further phone runs from this session.

## Probes for the app's quick estimate, 2026-11-28

**What:** Task 1 of the benchmark part 2 plan (rune `docs/plan/2026-11-27-quick-estimate-plan.md`, design approved by the owner on 2026-11-27). `compress/probe.py` cuts v3's static encoder (`htp_encoder.StaticEncoder`, bucket 1,024) to layer 0, a global-attention layer, and the first 256 rows of the embedding table. Inputs and output are the GPU bridge's (`input_ids` int32, `key_bias` fp32, `hidden` [1, 1024, 768]).
- **`probe-cpu.onnx`:** 26.6 kB. Every float initializer of 4,096 values or more is a graph input (7 inputs, 5.34 M values: the four matrices, the 256-row embedding, the global rotary cos and sin). Cast will fill them with random numbers.
- **`probe-gpu-T1024.onnx`:** v3's real weights, 21.4 MB in fp32, for `qairt-converter`. Built as the GPU pack's graphs are (`bench/gpu/gpu.py residual`, `bench/gpu/pack.sh`): no final norm, so `hidden` is the residual stream.
- **Changed from the plan:** 256 embedding rows instead of 1,024. A lookup costs the same, and it saves about 1.2 MB of the fp16 DLC, which at 1,024 rows would have been about 11.9 MB, close to the 12 MB stop line.

**Checked:** `tests/test_probe.py`, 5 of 5 (`.venv/bin/python -m unittest tests/test_probe.py`): no weight left in the CPU file and under 200 kB; inputs and output match the bridge; with the real weights fed in, the CPU probe equals the static encoder stopped after layer 0 and normed, max difference under 1e-4 on 700 real tokens of 1,024; the GPU graph's `hidden` is layer 0's residual stream, not a norm's output; layer 0 is global.

**Measured on the Mac** (Apple M5, ONNX Runtime 1.32, Cast's session options, median of 10–20 runs after 3 warm-ups; `bench/probe_time.py`):

| Threads | Probe | Static encoder, 22 layers | Ratio | CPU pack, n = 700 | Ratio |
| --- | --- | --- | --- | --- | --- |
| 1 | 28.6 ms | 570 ms | 19.9 | 331 ms | 11.6 |
| 2 | 27.2 ms | 558 ms | 20.6 | 325 ms | 12.0 |
| 4 | 18.0 ms | 375 ms | 20.8 | 226 ms | 12.6 |

- **Verdict:** on this CPU the probe scales with the full graph almost exactly by its layer count (20.7 for 22 layers), and the ratio moves under 5% across thread counts. That is what the estimate needs. Whether the ratio is the same on the phones is what calibration (Task 8) measures.
- **Side observation:** two threads were no faster than one on the M5, for all three graphs. Not looked into.

**The DLC, converted:** the owner said "Yes, rebuild it", and `zimage-qairt:2.44` was rebuilt from `zimage-phone/convert/qnn/Dockerfile` (174 MB). `bench/gpu/convert_probe.sh` gives `work/gpu/probe/encoder_T1024.dlc`:
- **10,725,768 bytes**, SHA-256 `795de494349fc497b2a1f0060f977b4641c8512e5fc2b654799d88cd1a4925da`; 5.01 M parameters, fp16. Under the 12 MB stop line.
- **The graph is `encoder_T1024`.** Cast's bridge accepts only `encoder_T<T>` names (`src/ranker/adreno/bridge.c`), and the converter names the graph after the output file. The first conversion, named `probe_T1024`, would have been refused.
- **Its inputs and output are the pack's:** `input_ids` int32, `key_bias` and `hidden` fp16. The first conversion used `--preserve_io_datatype`, which `pack.sh` records the GPU backend refusing on the phone; it is not used.
- **147 M multiply-adds**, against 3,236 M for the pack's `encoder_T1024` graph: a ratio of 22.0, as one layer in 22 should be.

**Not checked:** the DLC on a phone's GPU. That is Task 2 (Cast's `wb_cast_probe`) and the owner's phones.

## v4: description keys on the roster, 2026-11-29

**What changed from v3** (Part B of the unnamed-speakers plan; the owner said "Start Part B" after the Part A gate):
- **The examples** (`prep/build_examples.py --descriptions`, `work/examples-v4`): each chapter's roster is v3's names cut to 40 − d, then d = min(8, distinct keys) of the chapter's description keys ("nurse", "old gentleman"), found by the Python port of Cast 1.9.0's description finder (parity on all 21 books, 5,639 mentions). A key's mentions in the scene are pooled as a name's are.
- **The gold:** a key is the speaker's when it equals one of the speaker's PDNC names with its article removed, lowercased, whitespace collapsed. In the training split, measured: 445 lines whose speaker was off the roster gain gold; 2,282 v3 gold names on 2,257 lines are cut by the reserve, and 32 lines lose all their gold.
- **The check:** `eval/phase1_check.py --descriptions` judges an answer that is a key by the same rule as the gold; a name answer is judged as before (bare-surname rule). It adds Oliver Twist's unnamed-speaker lines, the split-voice count and the bar. Without the flag the output is unchanged: on v3 it equals the committed results byte for byte, apart from the `judge` label, which the 2026-11-19 change already rewords.
- **The predictions** (`train/ranker.py`): `is_desc`, `rules_is_desc` and `gold_is_desc` say which answers are keys. `--examples` picks the examples folder; it is stored in the run's config, and `predict` and `compress/onnx_ranker.py` read it from there.
- The model and the loss are unchanged.

**Config** (`runs/v4/config.json`): v3's recipe, unchanged: 2 epochs, encoder learning rate 3e-5, head 3e-4, 4 scenes per step, 50 warm-up steps, 2,048 tokens, seed 13, fp32 on MPS, the same split. Added: `--empty-cache`, which releases MPS's cached memory after each optimizer step. It changes memory only, not the arithmetic.
- **Why, measured:** the first two starts stalled at step 100 of 950. The process grew to 24–27 GB on the 32 GB Mac while other jobs held about 14 GB, and swap filled (22 of 23.5 GB). With `--empty-cache` the process stayed at 8–13 GB and ran at v3's speed.
- **Not bitwise reproducible, measured:** the three starts logged different step-25 losses with the same seed (2.795, 2.815, 2.792). MPS training is not deterministic. Whether v3's run was is unknown.

**Validation loss, measured:**

| Epoch | Loss |
|---|---|
| 0 | 1.561 |
| 1 | 1.188 (best, kept) |

The epochs took 1,280 s and 1,388 s. The loss cannot be compared with v3's 1.103, because the targets changed.

**Phase-1 check, measured** (`eval/results/phase1-v4.json`, decided judge with description keys). The threshold is `p_name` ≥ 0.911, set on the validation novel: 711 open lines named there, 676 right. v3's was 0.977.

| Set | Rules alone, right / wrong (precision, coverage) | Rules first, then model at threshold | Rules first, model always |
|---|---|---|---|
| Pride and Prejudice (3,579 lines) | 522 / 3 (0.994, 0.146) | **1,387 / 46 (0.968, 0.388)** | 2,761 / 818 (0.771) |
| Hard Times (4,350) | 619 / 4 (0.994, 0.142) | 1,614 / 81 (0.952, 0.371) | 3,666 / 684 (0.843) |
| Oliver Twist (6,139) | 1,090 / 4 (0.996, 0.178) | 1,887 / 143 (0.930, 0.307) | 4,324 / 1,815 (0.704) |
| **Dickens, both** (10,489) | 1,709 / 8 (0.995, 0.163) | **3,494 / 231 (0.938, 0.333)** | – |
| The Age of Innocence, validation (2,477) | 56 / 6 (0.903, 0.023) | 732 / 41 (0.947, 0.296) | 1,787 / 690 (0.721) |
| **Cast-eval, 97 clean spans** | – | **38 / 0** | 78 / 19 |

On the 97 clean spans, the model alone at the threshold names 17, all right (v3: 25).

**Against the bar, measured** (v3 under the decided judge):

| Criterion | v3 | v4 | |
|---|---|---|---|
| Pride and Prejudice precision ≥ 0.95 | 0.986 | 0.968 | pass |
| Pride and Prejudice coverage ≥ 0.317 | 0.317 | 0.388 | pass |
| Dickens precision ≥ 0.95 | 0.985 | **0.938** | **fail** |
| Dickens coverage ≥ 0.306 | 0.306 | 0.333 | pass |
| Cast-eval, 97 clean spans: more than 30 right | 50 / 0 | 38 / 0 | pass |
| Oliver Twist unnamed-speaker lines: at least one right, precision ≥ 0.95 | 0 / 0 | **9 / 9 (0.50)** | **fail** |

The Amber check belongs to the Cast task, which does not run after a fail.

**Oliver Twist's unnamed-speaker lines, measured:**
- 269 labelled lines have a speaker with no PDNC name lacking an article. For 250 of them, no name of the speaker is on the roster; these are the plan's 250. A key gives gold on 56.
- Rules first, then model at the threshold: 9 right, 9 wrong, 251 unknown. The 9 right are all the key "doctor". The 9 wrong are 5 answers of the key "landlord" and 4 name answers.
- On the 250: 9 right and 4 wrong (0.69).
- With the model always answering: 39 right of 269.

**Description answers and split voice, measured** (rules first, then model at the threshold, labelled lines of the three held-out novels):
- 153 description answers: 56 right, 97 wrong.
  - Hard Times: 43, all right ("stranger").
  - Oliver Twist: 13 right, 97 wrong. The wrong keys are "gentleman" 37, "stranger" 23, "doctor" 18, "girl" 10, "landlord" 5 and "surgeon" 4.
  - Pride and Prejudice: none.
- **Split voice:** 96 answers, all in Oliver Twist, where the speaker is a named person whose name is on the roster: 4 right, 92 wrong.
- **Diagnostic only:** without the description answers, the name answers on Oliver Twist are 1,874 right and 46 wrong (0.976), and on Hard Times 1,571 and 81 (0.951). This was computed to explain the fail. It changed no threshold, code or label.

**Strict names** (`eval/results/phase1-v4-strict-names.json`): Dickens 3,227 / 498 (0.866), Pride and Prejudice 1,386 / 47 (0.967).

**Verdict, measured: fails the phase-1 bar.**
- Dickens precision is 0.938, below 0.95. Oliver Twist alone is 0.930, and most of its errors are description keys given to named people on the roster (split voice, 92 lines).
- The unnamed-speaker check fails: 9 right and 9 wrong.
- Pride and Prejudice passes (0.968, coverage 0.388), and so does the cast-eval bar (38 / 0).
- Not exported to ONNX. Cast stays as shipped (Part A, 1.9.0). What to try next is the owner's decision.

## v5: names-first description gold, 2026-11-29

**What changed from v4** (Task 4 of the v4-descriptions plan; hypothesis: v4's split voice, 92 wrong description answers for speakers whose name is on the roster, comes from gold that lets a key win over a name):
- **The gold** (`prep/build_examples.py --desc-gold`, `work/examples-v5`): names-first. A key is gold only when the speaker has no name on the chapter's roster. The roster, the keys and the model are v4's.
- **The check** is unchanged (`eval/phase1_check.py --descriptions`, as of e113cee). Same judge, same bar.
- Command: `train/ranker.py train --run runs/v5 --examples work/examples-v5 --empty-cache`, v3's recipe (2 epochs, 3e-5 / 3e-4, 4 scenes per step, 50 warm-up steps, 2,048 tokens, seed 13, fp32 on MPS), then `predict` on the default books.

**Validation loss, measured:**

| Epoch | Loss | Time |
|---|---|---|
| 0 | 1.5127 | 1,863 s |
| 1 | 1.0413 (best, kept) | 2,039 s |

The loss cannot be compared with v4's 1.188 or v3's 1.103, because the targets changed. The epochs ran slower than v4's (1,280 s and 1,388 s): the shared Mac's swap was 15 to 30 GB used for the whole run, and speed stayed between 0.73 and 1.35 s per scene. No stall, no restart.

**Phase-1 check, measured** (`eval/results/phase1-v5.json`, decided judge with description keys). The threshold is `p_name` ≥ 0.952, set on the validation novel: 965 open lines named there, 918 right (v4: 0.911; v3: 0.977).

| Set | Rules alone, right / wrong (precision, coverage) | Rules first, then model at threshold | Rules first, model always |
|---|---|---|---|
| Pride and Prejudice (3,579 lines) | 522 / 3 (0.994, 0.146) | **1,417 / 36 (0.975, 0.396)** | 2,895 / 684 (0.809) |
| Hard Times (4,350) | 619 / 4 (0.994, 0.142) | 1,760 / 28 (0.984, 0.405) | 3,805 / 545 (0.875) |
| Oliver Twist (6,139) | 1,090 / 4 (0.996, 0.178) | 2,105 / 141 (0.937, 0.343) | 4,691 / 1,448 (0.764) |
| **Dickens, both** (10,489) | 1,709 / 8 (0.995, 0.163) | **3,865 / 169 (0.958, 0.368)** | – |
| The Age of Innocence, validation (2,477) | 56 / 6 (0.903, 0.023) | 974 / 53 (0.948, 0.393) | 1,956 / 521 (0.790) |
| **Cast-eval, 97 clean spans** | – | **41 / 0** | 90 / 7 |

On the 97 clean spans, the model alone at the threshold names 15, all right (v4: 17, v3: 25).

**Against the bar, measured:**

| Criterion | v3 | v4 | v5 | |
|---|---|---|---|---|
| Pride and Prejudice precision ≥ 0.95 | 0.986 | 0.968 | 0.975 | pass |
| Pride and Prejudice coverage ≥ 0.317 | 0.317 | 0.388 | 0.396 | pass |
| Dickens precision ≥ 0.95 | 0.985 | 0.938 | 0.958 | pass |
| Dickens coverage ≥ 0.306 | 0.306 | 0.333 | 0.368 | pass |
| Cast-eval, 97 clean spans: more than 30 right | 50 / 0 | 38 / 0 | 41 / 0 | pass |
| Oliver Twist unnamed-speaker lines: at least one right, precision ≥ 0.95 | 0 / 0 | 9 / 9 (0.50) | **12 / 19 (0.387)** | **fail** |

**Oliver Twist's unnamed-speaker lines, measured** (269 lines; rules first, then model at the threshold; split by the type of each answer with the judge's own functions, not part of phase1-v5.json):

| Answer type | Right | Wrong |
|---|---|---|
| Key answers | 12 | 7 |
| Name answers | 0 | 12 |
| Total | 12 | 19 |

- 238 lines are unanswered. On the 250 lines with no name of the speaker on the roster: 12 right, 12 wrong (0.50).
- v4's 9 wrong were 5 key answers and 4 name answers. The name answers rose from 4 to 12, as the plan's known risk said they might: the names-first gold does not touch them.
- With the model always answering: 36 right of 269.

**Description answers and split voice, measured** (rules first, then model at the threshold):
- Over the three held-out novels: 152 description answers, 39 right, 113 wrong (v4: 56 right, 97 wrong). Hard Times: 15, all right. Oliver Twist: 24 right, 113 wrong. Pride and Prejudice: none.
- **Split voice: 118 answers, all in Oliver Twist: 12 right, 106 wrong** (v4: 96, 4 right, 92 wrong).
- The wrong keys in Oliver Twist are "gentleman" 48, "stranger" 31, "doctor" 11, "guard" 9, "old lady" 7 and "landlord" 7.

**Strict names** (`eval/results/phase1-v5-strict-names.json`): Dickens 3,596 / 438 (0.891), Pride and Prejudice 1,417 / 36 (0.975).

**Did the hypothesis hold? No, not as stated.** Split voice did not fall: 96 became 118, and the wrong ones rose from 92 to 106. The names-first gold did raise the threshold and the precision (Dickens 0.938 to 0.958, Pride and Prejudice 0.968 to 0.975), and every other part of the bar passes. But the model still gives "gentleman" and "stranger" to people whose names are on the roster, so the cause is not only the gold rule. Whether those answers are errors or gaps in PDNC's alias lists was not read by hand.

**Verdict, measured: fails the phase-1 bar.** Only the Oliver Twist unnamed-speaker check fails: 12 right and 19 wrong (0.387). Not exported to ONNX. Cast stays as shipped (Part A, 1.9.0). What to try next is the owner's decision.
