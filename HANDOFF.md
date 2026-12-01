# Hand-off: an English speaker ranker for Whisperbook

Written 2026-11-18. Paths are relative to `<workspace>/`, the folder that holds the Whisperbook repositories side by side. Each statement is marked as **measured**, **decided** (by the owner), **proposed**, or **unknown**.

## Goal

Whisperbook reads books aloud and gives each character a voice. Its character analysis (the `whisperbook-cast` processor) must decide who speaks each line of dialogue.

The goal here is a **small English model that names the speaker of the lines the rules cannot**, and that says "unknown" when it is not sure. It is shipped as a pinned model file that a new Cast profile runs on the phone, and it replaces the experimental Qwen profile for English books.

## Why: what was measured

**Measured**, 2026-11-18. Details are in `rune-whisperbook/docs/architecture/reviews/2026-11-18-cast-measurement.md`, and the tooling is in `rune-whisperbook/integration/cast-eval/`.

- **Data:** 303 dialogue lines from five chapter runs: Pride and Prejudice chapters 1, 6 and 9, and Le Comte de Monte-Cristo chapters 1 and 4. Claude labelled them; no person checked them.
- **The rules** (Cast `default` profile) named 61 lines: 30 English and 30 French correctly, plus one vague English "Bennet". None was wrong, and the other 242 were left open.
- **Qwen v3 as shipped** (Qwen3-4B, one call per line) named no one:
  - it refused 4 of 5 chapters for having more than 32 candidates, because the rules propose sentence openers such as "However" and "Indeed";
  - with candidates cleaned by hand, it hit the 600 s limit on 3 of 5 chapters, at about 6.8 s per line;
  - every line it did name, the rules had named too.
- **The same model asked once per scene** answered every line at 1.3–2.7 s per line. With the right people offered, it was right on 95 of 100 English lines.
- **It never said "unknown"**, so a missing person became a whole scene of wrong answers. Mrs. Bennet was absent from the list, so 46 of 53 lines went to Mrs. Long.
- **The candidate list is broken in two ways:** titles are cut from names ("Mrs. Bennet" becomes "Mrs" and "Bennet"), and aliases are never joined (Lizzy and Elizabeth stay apart).

## Decisions

- **Decided:** English only. French has no labelled training data; FRACAS is French but it is news.
- **Decided:** training lives in this repository. The Cast profile and the Android model pack each go on their own branch of their own repository. Repositories share only contracts (`rune-whisperbook/docs/adr/0007-independent-repositories-and-contracts.md`).
- **Decided:** licences follow `rune-whisperbook/docs/adr/0002-permissive-licences-restricted-allowed-for-now.md`. Permissive is preferred; a restricted licence is allowed while the project is non-commercial. Every model manifest records its licence, whether it blocks commercial use, and the permissive replacement.
- **Decided (owner, 2026-11-18), the five phase-0 recommendations** of `docs/phase-0.md`:
  1. PDNC and LitBank are accepted under CC BY 4.0, with attribution in the model card. The 8 PDNC novels whose texts may still be under copyright in the EU are left out of training.
  2. Pride and Prejudice is held out of PDNC and LitBank. One whole non-Austen author is held out as a second test set.
  3. Tests use PDNC's human labels, mapped onto Cast's spans, not Claude's.
  4. The model must reach at least 95% precision on the lines it names in held-out novels, and say "unknown" for the rest.
  5. A line counts as right only when the model picks the right candidate from Cast's roster. An unnamed cluster counts as "unknown".
- **Decided (owner, 2026-11-18), LitBank follows the same EU rule:** its 8 samples by authors who may still be under copyright in the EU are neither downloaded nor trained on.
- **Decided (owner, 2026-11-18), the held-out author:** Charles Dickens (*Hard Times*, *Oliver Twist*), for the reasons in `docs/phase-1.md`.
- **Decided (owner, 2026-11-19), the phase-1 judge:** a bare surname also counts for the one speaking man PDNC lists as "Mr. <surname>", such as "Bounderby" for Josiah Bounderby. It was found by reading errors in a test novel, Hard Times; see `docs/phase-1.md`, "The judge".
- **Decided (owner, 2026-11-19, "Yes, bundle them"), Qualcomm's NPU libraries in the app:**
  - QAIRT's HTP libraries ship inside the Android app for the English speaker ranker. They are under Qualcomm's restricted AI Stack License (`LICENCES.md`).
  - v3 in fp32 on the CPU (ONNX Runtime, MIT) stays the permissive fallback: it gives v3's answers on every line, and its speed on the phone is not measured.
  - The ADR is in `rune-whisperbook/docs/adr/` (0019, being drafted).
  - **Not settled:** whether a separately installed model pack counts as "incorporated in Your software application" under the licence; and which QAIRT files ship. Proposed: the runtime only (`libQnnHtp*`, the v73 skel and their stubs), never the converters or the quantiser.
- **Proposed, the model:** an **Ettin encoder**, MIT licensed and trained on open data, with sizes 17M, 32M, 68M, 150M, 400M and 1B. Train at **150M** first, to find the best accuracy we can get. Then ship the smallest size that keeps it, probably 68M or 32M. **ModernBERT-base** (149M, Apache-2.0, the recipe Ettin follows, closed training data) is the fallback.
- **Proposed, why an encoder with long context:** ModernBERT reads up to 8,192 tokens. **Measured** (read 2026-11-18): Ettin encoders read up to about 8K tokens too. The model cards say "Up to 8K tokens", and the `config.json` of every size, 17M to 1B, sets `max_position_embeddings` to 7,999, with ModernBERT's layout of local attention over 128 tokens and global attention every third layer. The measured scene windows were 1,500–2,500 tokens, so one pass reads a whole scene and scores all its lines. Older BERT models read 512 tokens and need sliding windows.

## The task, precisely

**Proposed.** The model never chooses what counts as dialogue. It takes Cast's segmentation and candidates as given.

- **Input:** Cast's segmentation of a scene (its dialogue spans), the scene text, and a list of candidate people with their mentions in the text.
- **Output, per dialogue span:** one candidate or "unknown", with a score.
- **Rules first:** a line the rules attribute through an explicit tag ("said Elizabeth") keeps the rules' answer. The model handles the rest.
- **Shape of the model:**
  - Encode the scene once, with the target line and the candidate mentions marked.
  - Pool a vector for each span, and score each (line, candidate) pair with a small head. The head also sees a few simple facts: distance, whether a speech verb is adjacent, and the speaker of the previous line, which is what untagged turn-taking needs.
  - Add one "no one" score. "Unknown" is returned when it wins, or when the best score is below a threshold set on held-out data.
- **Not part of this model at first:** building the candidate list. The first version uses rules that keep titles with names and drop sentence openers, so it can be measured without guessing. Joining aliases such as Lizzy and Elizabeth comes later, with its own measurement.

## Data

| Source | What | Licence | Status |
|---|---|---|---|
| PDNC, Project Dialogism Novel Corpus (`github.com/Priya22/project-dialogism-novel-corpus`) | full English novels, each quotation labelled by people with speaker, addressees, quote type and mentions: about 36,000 quotations in the paper's 22 novels; the repository now lists 28 (six added on 2023-06-29) | **CC BY 4.0** for the annotations, stated in the README (there is no LICENSE file). The texts keep their own copyright, and up to 8 novels may still be under copyright in the EU | Read 2026-11-18; see `LICENCES.md` |
| LitBank quotations (`github.com/dbamman/litbank`) | the first ~2,000 tokens of 100 novels, with quotes linked to speakers | **CC BY 4.0**, stated in the repository's README; the texts are public-domain Gutenberg texts | Confirmed 2026-11-18; see `LICENCES.md` |
| `rune-whisperbook/integration/cast-eval/gold.json` | 153 English and 150 French labelled lines from the measurement | the project's own | Labelled by Claude, not checked by a person |

**Keep these rules for the data:**
- **Hold out** every novel used for testing. **Measured** (read 2026-11-18): Pride and Prejudice is one of PDNC's novels (code `PRPR`, folder `PrideAndPrejudice`), and LitBank's sample of it covers chapters 1 and 2. Hold it out of training in both, and use PDNC's human labels for it instead of Claude's.
- **BookNLP has seen chapter 1.** Its speaker model is trained on LitBank's quotations, which include the opening of Pride and Prejudice. Its score on chapter 1 is therefore not a clean test; chapters 6 and 9 are.
- **No book text, dataset or weight enters git.** Some PDNC novels may still be under copyright. `data/`, `models/`, `runs/` and `work/` are ignored.
- **Align to Cast.** Training examples must use Cast's own segmentation (dialogue spans, sentence splits), so the model learns the spans it will see on the phone.

## Phases, each with a check before the next

**Phase 0: floor and licences.**
- Read the PDNC and LitBank licences, and record them in a licence ledger in this repository.
- Run off-the-shelf BookNLP (English, BERT-based) on the 153 labelled English lines, scored exactly as `cast-eval/score.py` scores the other set-ups.
- *Check:* the owner accepts the licences, and the floor is known. For reference, the literature reports BookNLP at about 0.61 accuracy on PDNC, and about 0.78 when trained on PDNC. These numbers come from different setups, so treat them as indicative.
- *Status, 2026-11-18:* done. The licences were accepted by the owner, with the five decisions under "Decisions". **Measured:** BookNLP big is right on 59 and wrong on 26 of the 100 clean lines (chapters 6 and 9), never silent, at 0.029 s per line. See `docs/phase-0.md` and `LICENCES.md`.

**Phase 1: train at 150M.** *Status, 2026-11-18:* the data and Ettin 150M are downloaded, and decision 3 is done: Claude's labels agree with PDNC's on all 150 cast-eval spans PDNC labels. Ranker runs v1–v3 are trained. **Measured:** v3 reaches 0.986 precision on Pride and Prejudice and 50 right with 0 wrong on the 97 clean cast-eval spans. On Dickens it gets 0.985 under the judge decided on 2026-11-19, which counts bare surnames such as "Bounderby", so **v3 passes the check**. Under the earlier strict judge it got 0.909. See `docs/phase-1.md` and the per-version `docs/journal.md`.
- Train on PDNC (and LitBank if its licence allows) with the test novels held out.
- *Check, on held-out novels and on the cast-eval lines, both scored against PDNC's human labels:* it must beat both "rules" and "rules plus one pass per scene". It must reach at least 95% precision on the lines it names, and say "unknown" otherwise. A line counts as right only when the right candidate from Cast's roster is picked.

**Phase 2: small and fast.** *Status, 2026-11-19:* **the check is met** on the phone's HTP by fix 1 (W8A16, percentile weights, residual stream on the CPU): items 1–5 of the margin, and speed and memory accepted by the owner. **Decided (owner):** the margin against v3 (items 1–5 of `docs/phase-2.md`), and the phone's NPU (Hexagon HTP v73) as the target. **Measured:** v3 as fp32 ONNX gives PyTorch's answers on every line. Dynamic int8 for the CPU fails the margin (93–97% the same answers) and is kept as the baseline. The HTP route is QNN direct, QAIRT 2.44, W8A16 (proposed).
  - **Measured on the Mac:** QAIRT converts the encoder for v73. Ettin's massive activations (up to ±37,000) make a 16-bit residual stream too coarse.
  - **With the residual stream on the CPU** (simulated), v3's accuracy holds, but agreement is 98.7–99.2%, against the 99% bar.
  - **Decided (owner, 2026-11-19):** go to the phone with that design.
  - **Measured on the phone (Nothing Phone (3), 2026-11-19),** all 757 scenes of the check, with 22 attention and 22 MLP graphs per bucket on the HTP and the residual stream on the CPU:
    - the phone gives the simulation's answers: 98.6–99.2% the same answers as v3;
    - under the protocol, the threshold moves from 0.977 to 0.982. Precision and coverage pass, but cast-eval is 41 right against the 45 needed, so **items 4 and 5 of the margin fail**;
    - 292 ms per scene, 12.2 ms per line; about 2.2–2.6 GB of memory per process. The three buckets do not fit in the HTP at once.
  - **Fix 1, the quantiser's calibration options (measured 2026-11-19):** with percentile weights, items 2–4 pass at the phone's own threshold, but **item 5 still fails** (98.8–99.0% on three test sets).
  - **Fix 2, 16-bit weights (measured 2026-11-19):** even exact weights leave Pride and Prejudice at 98.92%, confirmed on the phone, so it cannot pass item 5. The loss is in the 16-bit activations. Fix 3 is the owner's call.
  - **Activation diagnosis on non-test novels (measured on the Mac, 2026-11-19):** the GeGLU product in layers 7, 11 and 15 costs the most. Giving its massive channels their own range raises simulated agreement with percentile weights from 98.65% to 99.12%. **On the phone** (2026-11-19), it fails items 4 and 5 at its own threshold, 0.981. Every remaining disagreement is a named-or-unknown crossing at 0.977, never a different name. Fix 1 stays the recipe; the next step is the owner's.
  - **Item 5 read as written (owner, 2026-11-19):** pooled over the three test novels. No build ever names a different speaker from v3. **Fix 1 meets items 1–5** (item 5 at 99.04%, item 4 at 52 right), narrowly on both.
  - **Item 6 accepted (owner, 2026-11-19):** 11.7 ms per line, 279 ms per scene, 0.38 GB peak per process, 1.9–2.6 GB less free memory on the phone.
  - See `docs/phase-2.md`.
- Shrink to 68M or 32M (smaller Ettin, or distilling the 150M model), export to ONNX at 8-bit, and verify it gives the same answers as the original.
- Measure seconds per line and peak memory on a phone.
- *Check:* accuracy within an agreed margin of the 150M model; speed and memory acceptable on the owner's phone.

**Phase 3: ship.**
- *Status, 2026-11-19:* started (owner). **Checkpoint 1 measured:** Cast's `en-speaker-ranker-v1` CPU path, uncommitted on branch `handoff/en-speaker-ranker`, gives v3's answer on every line of The Age of Innocence and the harness book. cast-eval judges 36 right on Cast's candidates against 50 on v3's names, because Cast joins "Mr. Bennet" and "Mrs. Bennet" as "Bennet". On the phone the CPU path takes 77 ms per line and 1.0 GB. **Checkpoint 2 (owner, "Yes, keep apart"):** under this profile titled names are their own candidates, v3's answers stay identical, and cast-eval on Cast's decisions is 50 right, 0 wrong. **Committed (owner):** Cast `9b5948b` on `handoff/en-speaker-ranker` (1.2.0), not pushed. **Checkpoint 3, on the phone:** Cast built for Android runs the whole chain warm at 86 ms per line and 1.0 GB, byte-identical to the Mac. Its two fixes (warm calls, and the device policy pinned to the CPU) are committed as Cast `46783c3` (1.2.1, owner), not pushed. **Step 4, the NPU bridge, designed (2026-11-20), not written:** a C core in Cast ported from the phase-2 runner, behind a Cargo feature `htp`, and profile `en-speaker-ranker-v1-htp` at 0.974. Approved. **Checkpoint 1 (2026-11-20):** the C core gives fix 1's phase-2 phone logits bit for bit on all 757 scenes and after a bucket swap, at the runner's speed. **Committed (owner):** Cast `4e410a4` (1.3.0), not pushed, and bit-identical again on the phone. **Step 2 (owner, "Yes start it"):** the profile `en-speaker-ranker-v1-htp` is written in Cast. The CPU path is unchanged on both books, and the host tests pass. **Checkpoint 2, on the phone:** it gives fix 1's phone answers on every line of both books, 5.8–6.3 times faster than the CPU path, with under half its peak memory; the refusals give the designed codes. **Committed (owner):** Cast `fe559c9` (1.4.0), not pushed; its binary gives the same 25 outputs on the phone. **Step 5, the app (owner, 2026-11-20):** `whisperbook-android` `feature/en-speaker-ranker` `03b05c9` (1.3.0), not pushed: both packs, and the NPU runtime in the APK. On the phone, the harness book's 1,206 decisions equal the replays under both packs, and the NPU pack is 6 times faster for chapters 2–12. **Published (owner):** `chakibmed/literary-speaker-attribution-ettin-150m` (MIT) and the dataset `chakibmed/literary-speaker-attribution-pdnc` (CC BY 4.0). The NPU context binaries are not published. App `d9d4b20` (1.3.1) downloads the CPU pack from there. **Step 6, the GPU path (owner, "Yes, build it"):** Cast `06e8b0b` (1.5.0), not pushed, adds `en-speaker-ranker-v1-gpu`: v3 unquantised in fp16 on the Adreno GPU, a 325 MB pack (one DLC). **Measured:** the CPU path's answers on 99.96% of the test novels' lines at 0.977. *The Age of Innocence* takes 127 s, against 80 s on the NPU and 498 s on the CPU, with a 1.4 GB peak. It needs QAIRT 2.52's `libQnnSystem.so`, which also gives the NPU path's logits. **Decided (owner, "Yes, use 2.52"):** one System library, 2.52's. Cast `2fb0422` (1.5.1) pins it for the NPU path too, and app `1b95dfe` (1.3.3) ships it; both are verified on the phone and not pushed. **The GPU path in the app (owner, "Yes, start it"):** app `636fb7e` (1.4.0), not pushed, adds the GPU pack (import-only), `libQnnGpu.so` and the order NPU, GPU, CPU. **Measured:** the harness book's 1,206 decisions equal Cast's GPU replay; chapters 2–12 take 20.6 s, with a 1.58 GB peak. See `docs/phase-3.md`.
- `whisperbook-cast`, branch `handoff/en-speaker-ranker`: a profile `en-speaker-ranker-v1` that runs the model file pinned by SHA-256, with rules first and abstention, and Cast's usual typed errors and grants.
- `whisperbook-android`, its own branch: an "English speakers" model pack in place of Qwen for English books. **Decided (owner, 2026-11-19):** it runs on the phone's NPU with QAIRT's HTP libraries bundled in the app, with v3 in fp32 on the CPU as the permissive fallback. Not settled: whether a separate model pack counts as incorporated in the app under QAIRT's licence, and which QAIRT files ship (proposed: the runtime only).
- `rune-whisperbook`: an ADR recording the switch, and `cast-eval` running the new profile.

**Phase 4: passages ready faster than they are heard.**
- *Status, 2026-11-21:* planned, and steps 1 and 2 done (owner: "plan the next phase and start implementing it"). **Measured on the phone before any step:** a recording takes 9.6 s for 3.4 s of audio, 0.35 s of audio per second of preparation; the speech model is 12% of the preparation threads' cycles, and re-checking the book's files on every call is most of the rest. **Step 1:** Voice `2098948` checks a book's files once per process. **Step 2:** Conductor `f57c7d2` does the same. Neither is pushed or renumbered. **Measured on the emulator:** apps 1.5.8 `4ae2c36` and 1.5.9 `806ea16` make 1.66 and then 3.67 s of audio per second of preparation, against 0.43 for 1.5.7, with no error. **On the phone (2026-11-22, owner's go-ahead):** 1.5.9 stopped at chapter 3 on a speaker the ranker names without evidence; app 1.5.10 `36197c1` fixes it, not pushed. With the screen on, 1.5.10 makes 1.20–1.23 s of audio per second, against 0.35 for 1.5.7, with a 1.67 GB peak and thermal status 1. With the screen off it makes 0.14: the app holds no wake lock, and the CPU sleeps in Doze. The check is not met. **Step 2b (owner, "Yes, start 2b"):** app 1.5.11 `5bdc3d6`, not pushed, holds a partial wake lock while the workers prepare or import. **Measured on the phone (owner, "Yes, run it"):** with the screen off and not charging it makes 1.24 s of audio per second (1.23 in full Doze), against 0.14 for 1.5.10. The check's screen-off item is met, and its screen-on item (1.5) is not. **Step 3 (owner, "Yes, start step 3"):** app 1.5.12 `cf7756a`, not pushed, voices the next passage on its own thread while the last one's Conductor commands run. On the emulator it made the same 174 passages in 119.2 s instead of 175.4 s, with byte-identical audio. On the phone, with the screen on, it makes 1.36 s of audio per second (check: 1.5). A Conductor command is now the slower lane: 0.54 s beside a synthesis, 0.41 s alone, and growing with the book. **Step 3b, first part (owner, "Yes, start 3b"):** a profile showed that each passage's render registration rebuilt every line of the book, 54% of a command. Conductor `ad52c88` and app 1.5.13 `7856923`, not pushed, skip it. On the emulator a command takes half the time, with byte-identical audio. **On the phone,** with the screen on, 1.5.13 makes 1.79 s of audio per second, so the check's speed items are met. Its heat item is not: thermal status 2 in the last 3 minutes. **Step 3b, second part (owner, "Yes, start it"):** Conductor `f3d0bac` and app 1.5.14 `3bb1ff3`, not pushed, decode an unchanged book once instead of on every head, page and command. On the emulator, Conductor calls take 40% less time, with byte-identical audio. **On the phone,** with the screen on, 1.5.14 makes 1.93 s of audio per second, with thermal status at 1 while preparing (2 for half a minute after). With the screen off it makes 2.40 s of audio per second, but thermal status reached 2 after 9 minutes: nothing paces preparation for heat. Every speed item of the check is met; heat is not. **Step 3c (owner, "Yes, start 3c"):** app 1.5.15 `6f5a301`, not pushed, waits before a passage while Android's headroom forecast is within about 1 °C of thermal status 2. On the phone with the screen off it makes 1.78 s of audio per second with 190 s of pauses. The status still reaches 2 briefly as each pause begins, because the phone's skin reading jumps 2–3 °C when the CPU goes idle. Heat is still not met. **Second try (owner, "Yes, build it"):** app 1.5.16 `d331cf7`, not pushed, rests before each passage from about 40 °C of skin up to 6 s near status 2, so the load falls gradually. **Meanwhile (owner, "proceed with the steps that doesn't require [the phone]"):** Voice `91c9036` and Cast 1.5.3 `da20cb1`, on branches, not pushed and not in the app, take a file as verified only once it has settled, as the Conductor does. Step 5 is designed, and its first part done: app 1.5.17 `cd566b6`, not pushed, accepts a chapter's new characters from one `cast.reconcile` instead of one per character (about 30 s at chapter 6's start). A device test shows 1 reconciliation instead of 4, with the same cast. **Its second part:** app 1.5.18 `60b3b0b`, not pushed, keeps the preparation worker alive in its process while the import attributes the next chapter. An emulator test shows the same process go on after the import, and fails without the change. **On the phone (2026-11-22 evening, owner's "Charged, unplugged now"):** 15 minutes with the screen off and 1.5.16's pacing (app 1.5.18) kept thermal status at 1 or below in all 84 samples, at 1.37 s of audio per second, so every check item is now met. From the import's end to a chapter's first recording took 55.6 s, against about 102 s for 1.5.14; the gain is 1.5.17's, and the kept process shows none at a run's start. App 1.5.19 `a1e43a0` fixes the chapter-start test. The app branch and this repository's `phase-1` are on their private remotes. **Step 5, third part (owner, "Yes, start it"):** app 1.5.20 `7d0139a` checks the chapter's character files while the import runs (11.1 s cold on the phone, after it). On the emulator the check after the import took 6 ms instead of 1,604 ms. **On the phone,** at chapter 11, from the import's end to the first recording took 39.0 s, against 55.6 s at chapter 9 with 1.5.18; that check took 15 ms instead of 11.1 s. Cast's cold `cast.reconcile` (15.6 s; 4–5 s warm) is now the largest step. **Step 5, fourth part (owner, "Yes, build it"):** Cast 1.5.4 `aa1a384` adds `wb_cast_warm`, and app 1.5.21 `c2d7109` warms Cast during the import at background priority. On the 4-core emulator the reconciliation after the import took about 1.05 s instead of 3.6 s, but the import took about 3.4 s longer: even. **On the phone** (charging): with new characters (chapter 13), `cast.reconcile` took 3.2 s instead of 15.6 s, and the start 49.9 s instead of 53.7 s. With none (chapter 12), it took 36.6 s instead of 28.5 s: the worker waits about 20 s for the warm-ups, longer than the import. **Proposed:** don't wait for the warm-ups when the chapter has no character to accept, and stop verifying the files twice. Stopped here for the merge queue (`docs/merge-queue.md`). See `docs/phase-4.md`.
- Remove the repeated checking, then prepare passages side by side on the CPU, then let the NPU attribute the next chapter while speech goes on. Speech on the GPU or NPU only if the model is then most of a passage.
- *Check (proposed, the owner decides the numbers):* on the owner's phone, at least 1.5 s of audio per second of preparation with the screen on and 1.0 with it off; the same audio as the serial path; `:preparation` under 3 GB; thermal status at most 1.

## What this repository produces

- **One model file** (ONNX) and its tokenizer files, never committed.
- **A manifest** shaped like `whisperbook-cast/models/neural-qwen3-4b-instruct-q4-v3.json`: SHA-256, byte length, source, licence, commercial flag, permissive replacement, the expected input and output of the model, and the decision threshold.
- **A model card:** training data, held-out novels, scores, and known failures.
- **The evaluation:** reusing `rune-whisperbook/integration/cast-eval/`, extended to run the model.

## Working rules

- **Downloads need the owner's explicit approval,** with file, source and size given. Search this Mac first: the Qwen model, for example, was already here.
- **Never write in a main checkout of a sibling repository.** Work in worktrees under `wb-worktrees/`. Run the processors from frozen binaries (`wb-worktrees/.frozen-bins/r17` was used for the measurement). Build Rust offline with the per-module `CARGO_HOME` under `wb-worktrees/.cargo-homes/`.
- **Rust inference in Cast uses `ort` (decided, owner, 2026-11-19, "Yes, use ort").**
  - It loads the ONNX Runtime library the Android app already ships (1.28.2), for the CPU part (heads, norms) and for the fp32 CPU fallback.
  - The NPU calls need a thin bridge to QNN's C API whichever crate is used.
  - **Cached (owner approved the download, 2026-11-19, "Yes, download"):** `ort` and `ort-sys` 2.0.0-rc.13, `libloading` 0.9.0 and `smallvec` 1.15.2 are in Cast's offline cache, `wb-worktrees/.cargo-homes/cast`. Use them with `default-features = false` and the features `std`, `load-dynamic` and `api-28`. Build with `CARGO_HOME=<that path> cargo … --offline`, so that only the cached versions resolve. `cargo fetch` also cached ndarray 0.17.2 and its dependencies (about 458 KB), which are not in the build tree.
  - Phase-3 code waits for the owner's go-ahead.
- **Python with `uv`; Docker for data preparation and tests.** Training runs natively on the Mac, because Docker on macOS cannot use the Apple GPU.
- **Report what was measured, what is proposed and what is unknown,** each kept apart. Visually check any figure or document before calling it done.
- **Commit every verified checkpoint, in this repository and in the sibling worktrees (owner, 2026-11-20: "Always commit it will keep the history for later reviews"); never push.** Each commit follows its repository's conventions (Cast bumps its crate version; whisperbook-android bumps the app version). Nothing is merged into another repository's `main` without the owner's go-ahead.

## Open decisions for the owner

1. The inference crate in Cast: **decided (owner, 2026-11-19, "Yes, use ort"): `ort`**, over `candle` and `tract`. Its download waits for the owner (see "Working rules").
2. Whether to join aliases (Lizzy and Elizabeth) in the same project or the next one.
3. The validation novel that sets the threshold: *The Age of Innocence* was proposed and never confirmed.
4. Whether to train v4, with training targets that follow the decided judge.

The PDNC licence, the precision target and the LitBank EU rule were decided on 2026-11-18, and the phase-1 judge on 2026-11-19 (see "Decisions").

## References

- Measurement: `rune-whisperbook/docs/architecture/reviews/2026-11-18-cast-measurement.md`
- Scene-shard proposal, which the measurement re-ordered: `rune-whisperbook/docs/architecture/cast-scene-shards.md`
- Cast processor and its Qwen profile: `whisperbook-cast/README.md`, `whisperbook-cast/models/neural-qwen3-4b-instruct-q4-v3.json`
- [PDNC (arXiv 2204.05836)](https://arxiv.org/abs/2204.05836)
- [Improving Automatic Quotation Attribution in Literary Novels (arXiv 2307.03734)](https://arxiv.org/html/2307.03734v1)
- [Ettin (arXiv 2507.11412)](https://arxiv.org/abs/2507.11412) and its [32M encoder card](https://huggingface.co/jhu-clsp/ettin-encoder-32m)
- [ModernBERT-base](https://huggingface.co/answerdotai/ModernBERT-base)
- [FRACAS (arXiv 2309.10604)](https://arxiv.org/html/2309.10604v1)
