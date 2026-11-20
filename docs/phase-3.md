# Phase 3: the English speaker profile in Cast

**Decided (owner, 2026-11-19):**
- "Yes, start phase 3".
- Cast first: the profile `en-speaker-ranker-v1` on branch `handoff/en-speaker-ranker`, in a worktree under `wb-worktrees/`. The Android pack, cast-eval and the ADR on the switch come after it.
- Also decided earlier: `ort` as the inference crate, and QAIRT's HTP libraries bundled in the app, with the fp32 CPU path as the permissive fallback.

Each statement below is marked **measured**, **proposed** or **unknown**. Measured facts come from the Cast source at `a54b1a0` and this repository's `work/cast` runs, dated 2026-11-19.

## What the profile receives and returns

**Measured, from Cast's source.**
- A profile is a string id handled in `src/lib.rs`. There is no profile trait; the neural profile is dispatched by `p.profile_id == neural::PROFILE`.
- `cast.attribute` receives the reading book, one chapter's segmentation (its spans, `dialogue` or `narration`) and the reconciled candidates. Before dispatch, Cast reads every mention set the candidates name, and scopes the candidates to the chapter.
- It returns one `Decision` per span: `speaker_kind` (`candidate`, `narrator` or `unknown`), an optional `candidate_id`, `confidence` (null unless calibrated), `alternatives` and `evidence`.
- **Errors** are one struct, `Error{code, message, retryable}`. Its codes map to the contract's enum (`unsupported`, `invalid_input`, `resource_exhausted`, `integrity_failure`, `cancelled`, …).
- **Model files** are granted artifacts. `ExecutionContext::verified_model_path` checks the grant, the byte length and the SHA-256 of `objects/<sha256>`.
- **In whole-book mode** (as `prep/cast_books.py` and cast-eval run Cast), `attribute`'s grants include:
  - the reading book;
  - the raw book and its source bytes. The source bytes are byte-identical to the text v3 was trained from (checked on four books);
  - every chapter's segmentation and mention set.

**Proposed: what `en-speaker-ranker-v1` does, per chapter.** It reproduces `prep/build_examples.py` and `train/ranker.py predict`, then decides rules first:
1. **Narration spans:** `narrator`, as the rules profile does.
2. **The roster:**
   - this chapter's names: Cast's name mentions through their candidates' labels, plus titled names found in the chapter text;
   - filtered by the book-wide count of words capitalised mid-sentence, read from the granted source bytes;
   - then the previous chapter's names, from its mention set and text;
   - at most 40 names, in `Counter.most_common` order.
3. **The scenes:** windows of at most 4,000 characters of the chapter's blocks, each with up to two earlier blocks as context; the mentions; the 12 facts per (span, candidate).
   - Rule answers come from Cast's own `rules::attribute_indexed`, the same function the `default` profile uses.
4. **The model, per scene:**
   - Ettin's tokenizer ported to Rust;
   - `"<name> | <name> | …\n\n<text>"`, truncated to 2,048 tokens;
   - the pooling matrices and facts, then one ONNX Runtime call;
   - a softmax over the roster names and "no one".
5. **The decision, rules first:**
   - the rules' candidate when the rules name one;
   - otherwise the model's best name when its probability reaches the path's threshold;
   - otherwise `unknown`.
   - Confidence stays null: the probability is not calibrated.
6. **From name to candidate:**
   - the candidate whose labels contain the name;
   - otherwise, for a titled name ("Mrs. Bennet"), its untitled form ("van der Luyden"), then its last word ("Bennet");
   - the chapter's candidates first, then the book's, unique matches only;
   - otherwise `unknown`.
7. **Errors:**
   - `unsupported` for a book not in English, and in slice mode (`chapter_slice`), which has neither the source bytes nor the previous chapter;
   - `integrity_failure` for a model file that fails its pin;
   - `model_inference` for an ONNX Runtime error.

**Measured, why steps 2 and 6 matter:**
- **Roster source:** reading the capitalisation count from Cast's blocks instead of the source bytes changes the roster in 263 of 642 chapters (all 21 books). Blocks join a paragraph's lines with spaces, so more words count as capitalised mid-sentence. The source bytes give the training roster exactly.
- **Titled names:** on the five check books, 1,111 of v3's 3,083 model answers name a titled roster entry ("Mrs. Bennet", "Mr. van der Luyden") with no candidate of that label. Cast's candidates use the surname ("Bennet").
  - On the PDNC books, 1,003 of those answers are right.
  - The surname maps to exactly one chapter candidate in all but one case.
  - So step 6 keeps them. "Mr. Bennet" and "Mrs. Bennet" become one Cast candidate, a limit of Cast's candidates that the rules profile shares.

**Unknown:** whether the phone path will run whole-book mode or chapter slices.

## The manifest

**Proposed:** `models/en-speaker-ranker-v1.json` in Cast, shaped like `neural-qwen3-4b-instruct-q4-v3.json`.
- As with the Qwen profile, the pins are also constants in the code; Cast parses no manifest.
- **`profile`:** `profile_id`, `adapter_id` `whisperbook-cast`, `adapter_version` `1.0.0`, `settings` `{}`.
- **`model_assets`:** the fp32 ONNX graph (603,161,133 bytes) and Ettin's `tokenizer.json`, each with SHA-256, media type and byte length.
- **`source`:**
  - this repository and commit, run `v3`;
  - base model `jhu-clsp/ettin-encoder-150m` (MIT);
  - training data PDNC (CC BY 4.0, attribution required).
- **`licence`:** name, `blocks_commercial_use`, `permissive_fallback` (ADR 0002's fields).
- **`runtime`:**
  - crate `ort` 2.0.0-rc.13 (`load-dynamic`, `api-28`) and ONNX Runtime 1.28.2, the app's own library;
  - threads;
  - 2,048 tokens per scene, 4,000-character windows, 2 context blocks, 40 roster names;
  - the tokenizer's id;
  - the rules-first order.
- **`paths`, each with its own threshold, never one shared value:**
  - `cpu`: the fp32 graph through ONNX Runtime, threshold **0.977** (v3's own). Licence MIT; it is the permissive fallback.
  - `htp`: fix 1's W8A16 build on the HTP, threshold **0.974**, as set on The Age of Innocence for that build. Its assets (six context binaries, `heads.onnx`, the CPU weights) and QAIRT's restricted licence get added when that path exists.
- **`install`:** exact bytes stored as `objects/<sha256>` and granted; no network at run time.

## Choosing the NPU or CPU path

**Proposed:**
- Two profile entries share this manifest:
  - `en-speaker-ranker-v1`, the CPU path;
  - `en-speaker-ranker-v1-htp`, the NPU path.
  The paths give different answers on about 1% of lines (`docs/phase-2.md`), so the attribution artifact must record which one ran.
- The app picks the NPU entry when the device has the Hexagon v73 HTP and the NPU pack is installed, otherwise the CPU entry.
- Cast does not switch paths on its own after an error; it returns the error.

**Unknown:** the design of the bridge from Cast to QNN's C API (step 4, after the CPU path).

## How the CPU path is checked

**Proposed:**
- **Tokenizer:** the Rust tokenizer gives the same token ids and offsets as Python's on every scene of the 21 books' examples (2,657 scenes).
- **Scenes:** the profile's roster, text, mentions, spans and facts equal `work/examples` for one PDNC book. This checks the port of `build()` without the model.
- **Answers:** on that book, the profile's answer equals `runs/v3/pred-*` (rules first, 0.977) on every line, and the name probability agrees within ONNX Runtime's rounding. The book is **The Age of Innocence** (validation), so no test novel is read for this.
- **cast-eval:** run the profile through the frozen-host harness on its lines and score with `score.py`.
- **Known gaps:**
  - **NFC:** Python normalises the text to NFC and the Rust port cannot, since Cast's offline cache has no Unicode normalisation crate. NFC changes none of the 2,657 scenes (their only non-ASCII characters are à ê ‘ ’ “ ”). Proposed: a conservative check that abstains on a window holding characters NFC could change. Fetching `unicode-normalization` would remove the gap, but needs the owner's approval.
  - **No regex lookarounds:** the patterns are written by hand.
  - **Character offsets:** counted in characters, not bytes, as Python does.

## Not in git

Model files, `tokenizer.json`, QAIRT libraries and context binaries stay out of every repository.

## Checkpoint 1: the CPU path (measured 2026-11-19)

**Where:**
- worktree `wb-worktrees/cast-en-speaker-ranker`, branch `handoff/en-speaker-ranker`, from Cast's `main` (`a54b1a0`);
- **uncommitted**, as the working rules require until the owner asks.

**Changed in Cast:**
- `Cargo.toml` and `Cargo.lock`: `ort` with the approved features, resolved offline;
- `src/ranker.rs`: the profile, model loading and the decision;
- `src/ranker/tokenizer.rs`, `scenes.rs`, `encode.rs`: the ports;
- `src/lib.rs`: gating, grants, dispatch and `describe`;
- `src/ffi.rs`: unloading the warm model;
- `tests/chapter_slices.rs`: four profile entries;
- `models/en-speaker-ranker-v1.json`: the manifest.

**Tests:**
- `cargo fmt --check` and `cargo clippy --all-targets -D warnings` are clean;
- `cargo test --offline` passes every suite (41 + 34 + 14 tests);
- the opt-in tokenizer check gives the same ids and offsets as Python on 2,657 of 2,657 scenes.

**Parity with v3**, measured by `eval/phase3_parity.py`: each chapter's recorded `cast.attribute` request replayed through Cast's own CLI under the new profile (`eval/results/phase3-parity-*.json`).

| Book | Scenes identical | Facts | Same answer (rules first, 0.977) | Same best name | Largest probability gap |
|---|---|---|---|---|---|
| The Age of Innocence | 168 of 168 | within 1.1e-16 | **2,873 of 2,873** | 2,808 of 2,808 | 5.1e-5 |
| Harness book (cast-eval) | 29 of 29 | within 1.1e-16 | **733 of 733** | all | 1.0e-5 |

- Every model answer on the two books mapped to one Cast candidate.

**cast-eval** (chapters 6 and 9, rules first at 0.977):

| Judged on | Right | Wrong | Vague | Silent |
|---|---|---|---|---|
| v3's roster name, as phase 1 judged | 50 | 0 | 0 | 47 |
| Cast's decision, the candidate's labels, as cast-eval judges | **36** | 0 | **14** | 47 |

- **The 14 are "Mr. Bennet" and "Mrs. Bennet":** Cast's candidates for them carry only "Bennet", which cast-eval's scorer counts as vague (seven people share it).
- **The cause is Cast's identity, not the profile:** the profile gives v3's answer, but Cast can only name a candidate. Judged on Cast's output, item 4 would fail (36 < 45).

**The CPU path on the phone** (`bench/android`: v3's fp32 graph through the app's ONNX Runtime 1.28.2, 4 threads, 12 scenes; `eval/results/phase3-cpu-phone.json`):

| | Per line | Per scene (median) | Peak memory |
|---|---|---|---|
| CPU path, fp32 | **77 ms** (86 ms after the warm-up scene) | 2.0 s | 1.0 GB (VmHWM) |
| HTP path, fix 1, for comparison | 12 ms | 0.29 s | 0.38 GB |

- Loading the graph takes 1.1 s.
- The phone's logit sums equal the Mac's within 0.003; the Mac takes 14 ms per line.

**Decided (owner, 2026-11-19, "Yes, keep apart"):** under this profile, titled names are their own candidates. Checkpoint 2 below does it.

**Unknown:**
- the Rust-side cost on the phone: the tokenizer, the scenes, and the 603 MB SHA-256 at first load;
- building Cast for Android with both `llama-cpp-2` and `ort` (not tried yet);
- the bridge to the HTP (step 4).

## Checkpoint 2: titled names kept apart (measured 2026-11-19)

**What Cast did:** its name rule stops at an abbreviated title's period. "Mr. Bennet" became a bare "Mr" mention and a separate "Bennet", and reconcile, which groups a chapter's name mentions by their text, joined every "Bennet".

**What this profile does now** (`src/ranker/titles.rs`):
- **`cast.mentions`** joins a bare "Mr", "Mrs", "Ms" or "Dr" mention, its period and the spaces after it to the name that follows: "Mr. Bennet" is one mention, so reconcile makes it its own candidate.
  - Only inside one segmentation span, as Cast requires of a mention. In the 21 books, 9,758 such pairs share a span; 301 are split by the segmenter and stay apart.
- **v3 still reads Cast's default view.** The ranker splits each joined mention back into the two it came from, with the same ranges, texts, ids and order. It then runs Cast's own reconcile and rules on that view. This is exact because Cast's default name mentions never begin with these four titles and their period (99,837 name mentions checked).
- **Decisions name the actual candidates:**
  - the model's name by label ("Mrs. Bennet");
  - a rule answer by the name mention in its evidence that reads the rule's label once untitled ("Mrs. Welland" for "Welland murmured").
- **Whole books only:** chapter slices are refused for both operations.

**Measured** (`eval/results/phase3-parity-*.json`; the replay now runs the profile's own `cast.mentions`, `cast.reconcile` and `cast.attribute`):

| Book | Scenes identical | Same answer as v3 | Titled candidates |
|---|---|---|---|
| The Age of Innocence | 168 of 168 | 2,873 of 2,873 | 267 of 3,516 |
| Harness book | 29 of 29 | 733 of 733 | 65 of 473 |

**cast-eval on Cast's own decisions, chapters 6 and 9:** **50 right, 0 wrong, 0 vague**, the same as v3's names (checkpoint 1: 36 right, 14 vague). Item 4 passes on Cast's output.

**Tests:**
- `cargo fmt`, `clippy -D warnings` and every suite pass (42 + 34 + 14).
- A unit test checks that joining and splitting give back the exact default mentions.
- The tokenizer check is unchanged.

**Also seen:** during the replay, the worktree's whole `target/` folder was deleted from outside this session, while the disk's free space went from 43 to 87 GB. The sources were intact, and the replay now runs a copy of the binary from `work/phase3/bin/`.

**Unknown:**
- the Rust-side cost on the phone;
- building Cast for Android with `ort`;
- the bridge to the HTP (step 4).

## Cast branch committed (owner, 2026-11-19, "Commit Cast branch")

- **Commit:** `9b5948b` on `handoff/en-speaker-ranker` in `wb-worktrees/cast-en-speaker-ranker`, from Cast's `main` (`a54b1a0`). Not pushed and not merged.
- **Version:** Cast goes from 1.1.0 to 1.2.0 (a feature, as Cast's past commits bumped it).
- **README:** documents the profile and the 1.2.0 release.
- **Checks before the commit:** `cargo fmt --check`, `cargo clippy --all-targets -D warnings` and `cargo test --locked` pass.
- **Staged list:** no model file, tokenizer or library, and no local path.

## Checkpoint 3: Cast on Android, the whole CPU path on the phone (measured 2026-11-20)

**Decided (owner, 2026-11-19, "Android build next").**

**Build** (`bench/cast/build_android.sh`):
- Cast's library and a replay example for `aarch64-linux-android`, API 26, 16 KB pages, as `whisperbook-android/scripts/build-native.sh` does;
- offline, with Cast's crate cache and the app's own Rust toolchain (1.100.0) called directly, so nothing is written in the app's checkout.

**Measured (build):**
- `libwhisperbook_cast.so` is 10.7 MB with both `llama-cpp-2` and `ort`.
- It needs only `libdl`, `libm` and `libc`: ONNX Runtime is loaded at run time, and the C++ runtime is static.
- Its segments are 16 KB-aligned.

**Run** (`bench/cast/run_phone.sh`, `examples/ranker_replay.rs`): the harness book's whole chain under the profile, 12 `cast.mentions`, `cast.reconcile` and 12 `cast.attribute` calls.
- All in one process, as the app's import process keeps the library loaded.
- With the app's `libonnxruntime.so` 1.28.2.
- The chain's invocations and objects come from `eval/phase3_parity.py --emit`.

**Measured on the phone** (`eval/results/phase3-cast-phone.json`):

| | Phone (Nothing Phone (3)) | Mac |
|---|---|---|
| The 12 attribute calls (733 lines) | **63.0 s, 86 ms per line** | 14.0 s, 19 ms per line |
| The first call, which hashes (SHA-256) and loads the 603 MB graph | 5.2 s | 1.9 s |
| Peak memory of the process (VmHWM) | **1.0 GB** | |
| Attribution outputs byte-identical to the Mac's | **12 of 12** | |

- The Rust side adds almost nothing: the graph alone measured 77 ms per line, or 86 ms after the warm-up scene, and 1.0 GB.

**Two bugs the warm replay found, fixed in Cast `46783c3` (1.2.1, see below):**
- **A warm call refused the model.** The profile re-checked its assets with `authorize`, which applies Cast's 32 MiB artifact limit. Every attribute call after the first failed in a warm process, which is how the app runs. The per-process CLI replays never saw it. The grant is already checked on every invocation, so the warm branch no longer reads anything.
- **`ort` chose the device itself.** It sets the policy MaxEfficiency ("currently the same as PreferNPU") on every session. On the Mac that sent parts of the graph to Core ML (Espresso in the profile samples), and scenes ran 5 times slower. The session now uses `PreferCPU`, full graph optimisation, 4 intra-op threads and 1 inter-op thread, as the phone benchmark did.
- **Parity re-measured with this:** The Age of Innocence 2,873 of 2,873 answers and the harness book 733 of 733 equal to v3's (probabilities within 5.2e-5). cast-eval on Cast's decisions is still 50 right, 0 wrong.

**Unknown:**
- the speed inside the app (`:import` process, Android scheduling);
- energy and heat;
- whether the app's ONNX Runtime build has any NPU provider the default policy could have chosen (now moot: the policy is PreferCPU).

## Cast fixes committed (owner, 2026-11-20, "Commit as 1.2.1")

- **Commit:** `46783c3` on `handoff/en-speaker-ranker`, on top of `9b5948b`. Not pushed and not merged.
- **Version:** Cast goes from 1.2.0 to 1.2.1 (a fix bumps the patch number).
- **Contents:** the warm-call fix and the `PreferCPU` session in `src/ranker.rs`, `examples/ranker_replay.rs` (used by `bench/cast/run_phone.sh`), and a README release note.
- **Checks before the commit:** `cargo fmt --check`, `cargo clippy --all-targets -D warnings` and `cargo test --locked` pass (90 tests, 1 opt-in tokenizer test ignored).
