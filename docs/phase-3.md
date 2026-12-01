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

## Step 4: the NPU bridge, design (2026-11-20, owner: "Design NPU bridge")

Nothing below is written yet. It is the design to approve before any code. Each point is marked **measured**, **proposed** or **unknown**.

### What the bridge must run (measured, phase 2)

- **Fix 1** (`work/htp/branches/ctx/w-percentile/`, QAIRT 2.44.0.260225, threshold **0.974**):
  - **On the HTP:** 22 attention and 22 MLP graphs per bucket (1,024, 1,536 and 2,048 tokens), W8A16, uint16 inputs and outputs.
  - **On the CPU, fp32:** the embedding lookup, the norms, the residual adds and the (de)quantising.
  - **Then** `heads.onnx` on ONNX Runtime.
- **Proven on the phone** by `bench/htp/wb_htp_ranker.c` (982 lines of C, in-process QNN). It measured:
  - 11.7 ms per line, 0.38 GB VmHWM;
  - 1.1 s to load buckets 1,024 and 1,536, and 0.95 s for 2,048.
- **The three buckets do not fit in the HTP at once.** The phase-2 check ran two processes: buckets 1,024 and 1,536 together, then 2,048 alone.
- **Scenes per bucket** (1,024 / 1,536 / 2,048):

  | Book | 1,024 | 1,536 | 2,048 |
  |---|---|---|---|
  | The Age of Innocence | 46 | 119 | 3 |
  | Pride and Prejudice | 78 | 93 | 6 |
  | Hard Times | 36 | 117 | 4 |
  | Oliver Twist | 44 | 179 | 3 |
  | The harness book | 15 | 14 | 0 |

- **The app has no QNN today.** Its ONNX Runtime 1.28.2 is a CPU-only build, from sherpa-onnx.
- **The app already pins native runtimes.** It pins Voice's libraries by SHA-256 from `nativeLibraryDir` and writes them to `store/profiles/<profile>.json` (`runtime_version`, `library`, `runtime_files[{path, sha256}]`). Voice re-hashes each file, loads it with `libloading` and checks the version string.
- **QNN's headers are proprietary.** They read "Confidential and Proprietary - Qualcomm Technologies, Inc.", so no binding written from them can go into Cast's MIT source.
  - *Clarification (2026-12-01):* what shipped follows this. Cast's C bridges (`src/ranker/htp/bridge.c`, `src/ranker/adreno/bridge.c`, from Cast 1.3.0 and 1.5.0) `#include` QNN's headers at build time from a QAIRT SDK named by `QNN_SDK_ROOT`. They copy no declarations from them, and no QNN header, library or context binary is in Cast's repository. Building them needs the proprietary SDK, and only the opt-in Cargo features `htp` and `gpu` do; the default build does not.
- **QAIRT 2.44 is no longer under `~/qairt` on the Mac.** Only 2.52.0.261104 is there (QNN API 2.41).
  - 2.44's four runtime libraries are still on the phone, in `/data/local/tmp/wb-ranker-htp`.
  - **Sizes:** `libQnnHtp.so` 2,778,176 bytes, `libQnnSystem.so` 2,983,560, `libQnnHtpV73Stub.so` 679,168, `libQnnHtpV73Skel.so` 10,761,464. The total is 17.2 MB.

### The choice: QNN called directly, from a C core inside Cast (proposed)

| Option | Verdict |
|---|---|
| **A C core in Cast, ported from `wb_htp_ranker.c`**, compiled against the SDK's headers at build time behind a Cargo feature `htp`, with a small Rust shell | **Proposed.** The arithmetic is already proven on the phone, so the bridge can be checked bit for bit against phase 2's logits. Nothing from QAIRT enters Cast's source. Cast already compiles C++ for llama.cpp, and `cc` is already in its `Cargo.lock` and offline cache. |
| Rust bindings written by hand from QNN's headers | Rejected. The headers are proprietary, so the bindings could not go into MIT source. The interface table and the versioned structs must also match byte for byte, with no compiler to check them. |
| `bindgen` at build time | No gain over C: it also needs the headers at build time, and the proven code would be rewritten in unsafe Rust. |
| ONNX Runtime's QNN execution provider | Rejected in phase 2. It needs a different ONNX Runtime in the app, replacing sherpa-onnx's CPU build. The residual stream would still cross to the CPU between the 44 calls. Spill-fill sharing across contexts is QNN's own feature. |

### Shape (proposed)

**Files in Cast:**
- `src/ranker/htp/bridge.c` and `bridge.h`: the C core.
- `src/ranker/htp.rs`: the Rust shell.
- `build.rs`: compiles the C core only when the `htp` feature is on, the target is `aarch64-linux-android`, and `QNN_SDK_ROOT` names the SDK. Otherwise it fails with a clear message.
- A default build (Mac, CI, the CPU path) is unchanged and needs no SDK.

**The C core:** the runner's code with its control flow kept and only its I/O changed.
- **What it does:**
  - `dlopen`s `libQnnHtp.so`, `libQnnSystem.so` and the system's `libcdsprpc.so`;
  - loads a bucket's contexts as one spill-fill group;
  - registers the rpcmem buffers;
  - runs one scene: CPU embedding and norms, 44 HTP calls, residual adds;
  - returns `h[:n]` as fp32, `[n, 768]`.
- **What changes from the runner:**
  - every `die()` becomes an error code with a message;
  - nothing is printed and nothing exits;
  - the QNN interface is accepted by its major version (2) and a minimum minor version, instead of the compiled headers' minor version;
  - the platform's HTP architecture is read and must be v73.
- **Its API, about eight functions:** `open`, `load_bucket`, `unload_bucket`, `encode`, `vote(burst | release)`, `close`, `build_id`, `last_error`.

**The Rust shell:**
- shares everything before the model with the CPU path: rules first, the roster, the scenes, the tokenizer and the facts;
- picks the smallest bucket that holds each scene;
- runs `heads.onnx` through `ort` (`PreferCPU`) on `h[:n]` with the pooling inputs the CPU path already builds;
- applies the softmax, then the threshold **0.974**.
- `ranker.rs`'s `score()` becomes a choice between two backends, CPU (the fp32 graph) and HTP (the bridge plus `heads.onnx`), each with its own threshold.

**The profile:**
- **Id:** `en-speaker-ranker-v1-htp`, a second entry in `describe`, listed on every build so the capability document does not change between builds. Without the `htp` feature, or on a device without a v73 HTP, it returns `unsupported`.
- **The attribution artifact** records which profile ran.
- **No fallback to the CPU inside Cast** (decided): the app chooses the path.

**Assets, granted and SHA-pinned like the CPU path's.** This is the NPU pack: 589,121,017 bytes, without the CPU path's 603 MB graph.

| Asset | Bytes |
|---|---|
| `branches_T1024.bin` | 127,102,976 |
| `branches_T1536.bin` | 147,107,840 |
| `branches_T2048_p0.bin` … `p3.bin` | 34,373,632 / 41,271,296 / 34,476,032 / 41,197,568 |
| `emb.f32` | 154,730,496 |
| `norms.f32` | 138,240 |
| `manifest.txt` | 257 |
| `heads.onnx` | 6,589,713 |
| `tokenizer.json` (shared with the CPU path) | 2,132,967 |

**The QAIRT runtime**, shipped in the APK (decided "bundle them"):
- **The app:**
  - pins the four 2.44 libraries in Kotlin;
  - writes `store/profiles/en-speaker-ranker-v1-htp.json` in the shape Voice already uses;
  - sets `ADSP_LIBRARY_PATH` to its `nativeLibraryDir` plus the vendor DSP folders, once, when the import process starts.
- **Cast:**
  - re-hashes the four libraries against its own pins, because the contexts only run with that exact runtime;
  - checks QNN's build id (`2.44.0.260225`);
  - checks that `ADSP_LIBRARY_PATH` lists the libraries' folder.
- `libcdsprpc.so` is the phone's own and is not shipped.

**Memory: bucket swapping.**
- **Resident set:** either {1,024, 1,536} or {2,048}.
- **Order within a call:** inside one `cast.attribute` call (a chapter), scenes run grouped by bucket, with the 2,048 scenes last. Decisions still come out in span order.
- **Swapping back:** lazily, when the next call needs 1,024 or 1,536. So each chapter that holds a 2,048 scene costs one round trip of about 2.05 s (0.95 s + 1.1 s, load times measured in phase 2; the unload time is unknown).
- **Worst case on the check books:** 6 round trips in Pride and Prejudice, about 12 s against about 51 s of scenes.
- **To measure as an alternative:** stream the 2,048 bucket's four parts one at a time next to the resident set. Unknown whether one part fits beside the other two buckets.

**Power:**
- The runner's burst vote (DCVS off, maximum voltage corners, maximum RPC polling) is held only during an attribute call, and released at its end so the DSP is not pinned between chapters.
- One CPU thread, as measured.
- Android's performance hints only if the in-app CPU part turns out slow.

**Errors** (Cast's existing codes):

| Cause | Code | Retryable |
|---|---|---|
| No runtime config, no `htp` feature, not v73, `ADSP_LIBRARY_PATH` missing the folder | `unsupported` | no |
| A runtime library or model asset off its pin, or a wrong build id | `integrity_failure` | no |
| The HTP refuses a context for memory | `resource_exhausted` | yes |
| Any other QNN or ONNX Runtime error | `model_inference` | no |

**Lifetime:**
- one bridge per process, behind the same `Mutex` as the CPU model;
- cancellation checked between scenes (about 0.3 s each);
- `unload_ranker_model` frees the contexts, the rpcmem buffers and the power vote.

### How the bridge is checked (proposed)

1. **Default build:** `cargo fmt --check`, clippy and `cargo test --locked` pass, with `describe` at five entries.
2. **Android build with `htp`:**
   - it links;
   - `readelf -d` shows no `libQnn*` among its needed libraries;
   - its segments keep the 16 KB alignment.
3. **On the phone,** with fix 1's contexts pushed again (the phone folder holds the g-split ones now), replaying the chain warm with `ranker_replay`:
   - every scene's logits equal `work/htp/phone/out/fix1-w-percentile/logits.bin`, bit for bit, or else within 1e-5 with the cause named;
   - the answers at 0.974 equal fix 1's phone answers on all 733 lines of the harness book and all 2,873 of The Age of Innocence;
   - The Age of Innocence exercises the 2,048 swap (3 scenes).
4. **Speed and memory:**
   - per line within 10% of 11.7 ms;
   - VmHWM and the fall in MemAvailable;
   - the number of swaps and their time.
5. **Errors:**
   - the runtime config removed gives `unsupported`;
   - a flipped byte in a context gives `integrity_failure`;
   - after `unload`, MemAvailable recovers.

### Unknown

- **Whether 2.52's headers drive 2.44's libraries.** Proposed: build against 2.52 with the version check relaxed, and let step 3's bit-for-bit check decide. If it fails, re-downloading 2.44 needs the owner's approval (file, source, size). *Measured in checkpoint 1 below: they do.*
- **Where the shipped bytes come from.** The 2.44 libraries to ship would be pulled back from the phone, where `adb push` wrote them byte for byte. They are not on the Mac any more.
- **Packaging the Hexagon skel:** whether Android's packaging extracts it from `jniLibs/arm64-v8a` and the app's strip step leaves it alone. If not, it ships as an asset copied to the app's files.
- **In the app:**
  - the speed without spinning threads;
  - energy and heat under the burst vote;
  - memory next to Voice or the Qwen profile.
- **Licence:** whether context binaries in a separately installed pack count as "incorporated in Your software application". Still not settled; the libraries themselves ship in the APK.
- **Other phones:** each HTP generation needs its own context binaries. Only v73 (this phone) is built.

### Proposed order of work

Each step is a checkpoint, reported with its tests.

1. The C core and `build.rs` in Cast's worktree, built for Android against 2.52's headers. Then the bit-for-bit check of the residual stream, through a small example run on the phone.
2. The Rust shell and the profile, then checks 3–5 on the phone with `ranker_replay`.
3. A Cast commit (version 1.3.0) when the owner asks.
4. The app: QAIRT libraries in `jniLibs`, the runtime config, `ADSP_LIBRARY_PATH`, the NPU pack and the path choice. That is a separate step in `whisperbook-android`, each commit bumping the app version.

## Step 4, checkpoint 1: the C core on the phone (measured 2026-11-20, owner: "Start the C core")

**What was built:** in Cast's worktree, uncommitted, on `46783c3`:
- `src/ranker/htp/bridge.c` and `bridge.h`: the C core.
- `src/ranker/htp.rs`: a safe Rust wrapper.
- `build.rs` and the Cargo feature `htp`: `cc` was already in `Cargo.lock`, which gains only that edge.
- `examples/htp_replay.rs`: replays phase 2's scene files through the bridge and `heads.onnx` (`ort`), and writes the logits in the runner's format.

**Configs:**
- the speaker-model repo's scripts: `HTP=1 bench/cast/build_android.sh`, `bench/cast/run_htp_phone.sh`, `bench/cast/ab_htp_phone.sh` and `bench/cast/compare_logits.py`;
- the results are in `eval/results/phase3-htp-bridge-phone.json`.

**Measured:**
- **Build:**
  - it compiles against QAIRT 2.52.0.261104's headers, with one fix: `<assert.h>`, since 2.52's `QnnHtpPerfInfrastructure.h` uses `static_assert` without including it;
  - no warnings under `-Wall -Wextra`;
  - `htp_replay` and `libwhisperbook_cast.so` need no `libQnn*`, and keep 16 KB alignment.
- **Runtime:** the code built against 2.52's headers drives QAIRT 2.44's libraries. QNN reports backend `v2.44.0.260225143659`, API 2.33.0, HTP v73.
- **Parity:**
  - all 757 scenes of the phase-2 check give logits **bit-identical** to fix 1's phone run (`work/htp/phone/out/fix1-w-percentile/`);
  - so do the 5 scenes run again after swapping buckets back: 762 of 762 records;
  - the binary rebuilt after rustfmt gives 20 of 20 identical against the runner.
- **Memory refusal:** asked to hold all three buckets, QNN refuses `branches_T2048_p3.bin` with error 1002 (`QNN_COMMON_ERROR_MEM_ALLOC`). The bridge reports its memory error (to become `resource_exhausted`) and unloads everything.
- **Swaps:**
  - loading {2,048} after {1,024, 1,536} takes 721 ms, and swapping back 997 ms, unload included;
  - that is about 1.7 s per round trip, against the 2.05 s estimated in the design.
- **Speed:**

  | Run | Time | Compared with |
  |---|---|---|
  | Full run | 13.0 ms per line | phase 2's 11.7 |
  | A/B, round 1 (same phone state, alternating, 100 scenes) | 295 ms per scene | runner 280 |
  | A/B, round 2 | 313 ms per scene | runner 311 |

  - Inside the A/B, the CPU part matches (36.7 vs 37.3 and 51.4 vs 49.8 ms per scene), and so do the HTP calls (232 vs 224 and 236 vs 239 ms).
  - The runner itself moved 11% between rounds.
  - So the full run's gap is the phone's state that day, not the port.
- **Memory:**
  - VmHWM is 323 MB against the runner's 315–318 MB, in the same A/B;
  - the full run's 528 MB includes the all-buckets attempt, which maps every context;
  - after `unload`, MemAvailable recovers 1.05–1.33 GB of the 2.0–2.3 GB the load took, at once. The rest returns when the process exits.
- **Library paths:** the phone runs needed `LD_LIBRARY_PATH` to include the libraries' folder: `libQnnHtp.so` loads its v73 stub by name. In the app, `nativeLibraryDir` is on the linker path.

**Unknown:**
- whether `wb_htp_close` (device and backend freed) returns the rest of the memory without the process exiting;
- speed, memory and energy inside the app;
- clippy on the `htp` code: it only compiles for Android, and the app's toolchain has no clippy.

**Next (proposed):** step 2 of the bridge.
- The Rust shell and the profile `en-speaker-ranker-v1-htp`: runtime config, pins, bucket scheduling, errors.
- Then `ranker_replay` on the harness chain and The Age of Innocence at 0.974.

## Step 4: the C core committed (2026-11-20, owner: "Commit C core first")

**Committed:** Cast `4e410a4` on `handoff/en-speaker-ranker`, version 1.3.0, not pushed. It holds checkpoint 1's ten files and a README release note. No profile uses the bridge yet, so `describe` and the default build's outputs are unchanged.

**Checked before the commit:**
- on the default build, `cargo fmt --check`, clippy with `-D warnings`, and `cargo test --locked` pass (90 passed, 1 ignored);
- `HTP=1 bench/cast/build_android.sh` builds the 1.3.0 binaries;
- the staged list held only source files: no QNN header, library, context binary or local path.

**Measured with the committed binary** (`run_htp_phone.sh <serial> bridge-130`):
- **Parity:** 762 of 762 records are bit-identical to fix 1's phone run again.
- **Speed:** 11.89 ms per line on that run, against 13.0 on checkpoint 1's run and phase 2's 11.7. This is the same code, so the gap was the phone's state.
- **Loads:** 0.6–0.75 s each, and 1.4 s for both swaps.

**Next (proposed):** step 2, the Rust shell and the profile.

## Step 4, step 2: the profile written, the phone run pending (2026-11-20, owner: "Yes start it")

**Written, in Cast's worktree, uncommitted on `4e410a4`:**
- `src/ranker/npu.rs`, always compiled:
  - the profile `en-speaker-ranker-v1-htp` and its threshold, 0.974;
  - its eleven pinned assets (589,121,017 bytes, the tokenizer shared with the CPU path);
  - the pins of QAIRT 2.44.0.260225's four libraries;
  - the runtime config check: `<store>/profiles/en-speaker-ranker-v1-htp.json`, read in Voice's shape; every library is hashed against Cast's own pin, and `ADSP_LIBRARY_PATH` must list the skel's folder.
- With the `htp` feature, the warm NPU path:
  - **load:** the runtime config, then the CPU weights; QNN must report build 2.44.0.260225 on a v73 HTP; then the heads, the tokenizer and the six context binaries. Every asset is hashed once per process.
  - **scheduling:** within a call, scenes run grouped by bucket, the 2,048 ones last; the resident set is swapped lazily.
  - **power:** the burst vote is held only while a call's scenes run.
  - **errors:** a memory refusal is `resource_exhausted` (retryable); "unsupported" is `unsupported`; anything else is `model_inference`.
  - **observation:** `ranker_npu` counts the scenes per bucket and the loads.
- **`src/ranker.rs`:**
  - both profiles share everything before the model;
  - one path is warm per process, behind the same mutex; asking for the other drops it first;
  - each path keeps its own threshold.
- **`src/lib.rs`:**
  - `describe` lists the fifth entry on every build;
  - the titled mentions and the whole-book rule apply to both profiles;
  - without `htp`, attribution under the NPU profile is `unsupported` before any work.
- **`examples/ranker_replay.rs`:** it unloads the ranker at the end, prints MemAvailable before and after, and ends with `_exit`.
- **Manifest:** `models/en-speaker-ranker-v1.json`'s `paths.htp` now lists the assets, the library pins and the runtime rules. A unit test keeps them equal to the code's pins.
- **README:** a paragraph on the profile.

**Measured on the Mac:**
- **Default build:** `cargo fmt --check`, clippy with `-D warnings` and `cargo test --locked` pass. That is 96 tests: four new runtime-config and pin tests, one new pipeline test (the NPU profile is pinned, and `unsupported` without the feature), and the `describe` test at five entries.
- **The CPU path after the refactor** (`eval/phase3_parity.py`, the debug CLI):
  - the same answers on all 733 lines of the harness book and all 2,873 of The Age of Innocence;
  - the same decision counts;
  - cast-eval on Cast's decisions still 50 right, 0 wrong.
- **The NPU chain on the Mac:** mentions and reconcile run under `-htp`, and give the same candidates artifact as under the CPU profile.
- **Android build with `htp`:**
  - it links;
  - `libwhisperbook_cast.so` and `ranker_replay` need only `libc`, `libdl` and `libm`, so no `libQnn*`;
  - 16 KB alignment is kept.

**The library pins come from local copies (measured):**
- The Mac has no QAIRT 2.44.
- The pins are the SHA-256 of four libraries in another project's build folder, `zimage-phone/bench/litert-app/app/build/qnnJniLibs/arm64-v8a`, read in place. Their byte sizes equal the phone's 2.44 libraries exactly.
- **Unknown:** whether their bytes equal the phone's. The phone run checks it: the script writes the runtime config with the phone's own hashes, and Cast compares them with its pins.

**Tooling in this repository:**
- **`eval/phase3_parity.py --path htp`:**
  - `--emit` runs mentions and reconcile on the Mac, and writes out the attribute calls without running them;
  - `--phone DIR` compares a pulled replay against fix 1's phone predictions (`runs/v3-htp-phone-w-percentile`) at 0.974.
- **`bench/cast/build_android.sh`:** `CHECK=1` builds a release with debug assertions, for the per-chapter dump.
- **`bench/cast/run_ranker_htp_phone.sh <serial> <emit dir> [--check|--errors|--clean]`:**
  - it hard-links the NPU pack on the phone from the copies already there, checking each by `sha256sum`;
  - it writes the runtime config;
  - it replays the chain warm and pulls the log, events, outputs and dump;
  - `--errors` runs check 5.
- **Emitted chains:** `work/phase3/phone-htp-harness-en12` (25 calls) and `work/phase3/phone-htp-pdnc-TheAgeOfInnocence` (75 calls).

**Blocked, then resolved:** the phone dropped off adb during this step (`device … not found`, three tries). Following the working rule, nothing was re-paired. It came back the same day (owner, "Yes"); checks 3–5 are below.

## Step 4, checkpoint 2: the NPU profile on the phone (measured 2026-11-20)

**Run:** `bench/cast/run_ranker_htp_phone.sh` on the Nothing Phone (3) (SM8735, HTP v73).
- Both books' chains are replayed warm in one process: mentions, reconcile, then attribute per chapter.
- First the check build (`--check`, with the dump), then the plain release build.
- The NPU pack is copied on the phone from the copies already there, each checked by `sha256sum`. The shell may not hard-link in `/data/local/tmp` ("Permission denied"), so the script copies.
- Results: `eval/results/phase3-ranker-htp-phone.json`.

**Measured: parity** (`eval/phase3_parity.py --path htp --phone`, against `runs/v3-htp-phone-w-percentile`, fix 1's phase-2 phone predictions):

| | Harness book | The Age of Innocence |
|---|---|---|
| Scenes; differences in roster, text, mentions, spans or facts | 29; none | 168; none |
| Answers equal to fix 1's at 0.974 (rules first) | **733 of 733** | **2,873 of 2,873** |
| Largest probability difference | 6.0e-7 | 6.0e-7 |
| Plain build's attribution outputs equal to the check build's | 12 of 12 | 37 of 37 |

- The probabilities differ only in the last bits. The softmax is computed in Rust here and in numpy for the predictions.
- **cast-eval on Cast's NPU decisions:** 58 right, 0 wrong on all lines, and 52 right, 0 wrong on chapters 6 and 9. The CPU path gives 56 and 50.
- **The library pins are right:** the profile re-hashed the phone's four 2.44 libraries against Cast's pins (taken from same-size local copies), and they matched.

**Measured: speed and memory, on the same phone and day, with the same binary** (plain release; the CPU path re-run with `run_phone.sh`):

| | NPU profile | CPU profile |
|---|---|---|
| Harness book, 12 attribute calls (733 lines) | **11.4 s, 15.6 ms per line** | 66.1 s, 90.1 ms per line |
| Its first call (hashing and loading) | 3.1 s | 5.2 s |
| Its peak memory (VmHWM) | **267 MB** | 1.02 GB |
| The Age of Innocence, 37 calls (2,873 lines) | **79.6 s, 27.7 ms per line** | 498.4 s, 173.5 ms per line |
| Its peak memory | **612 MB** | 1.33 GB |

- **Speedup:** 5.8 times on the harness book and 6.3 on The Age of Innocence, at 26% and 46% of the CPU path's peak memory.
- **Where The Age of Innocence's time goes:**
  - its 168 scenes take 46.5 s on the bridge alone (its scenes hold fewer lines than the other books', so 16.2 ms per line on the bridge);
  - 7 bucket loads take about 5 s: the first, then a round trip for each of the 3 chapters with a 2,048-token scene;
  - the rest is Cast's per-chapter work, which both paths share: a call with no open line takes about 0.6 s.
- **Not like for like with phase 2's 11.7 ms per line:** that figure was the bridge's scene time averaged over five books, not whole Cast calls.

**Measured: unload** (`unload_ranker_model`, with the process still running):
- In three of four runs, MemAvailable came back to its starting level within 0.1 GB. So freeing the bridge returns the NPU's memory without the process exiting.
- In the fourth (The Age of Innocence, plain build, run right after the harness book), it ended 1.8 GB below its start. **Unknown:** whether that was the phone or the process.

**Measured: refusals** (`--errors`, a fresh process for each, on the harness book's first three attribute calls):
- runtime config missing: `unsupported`, in about 0.1 s;
- `ADSP_LIBRARY_PATH` without the libraries' folder: `unsupported`;
- one flipped byte in a copy of `branches_T1024.bin`: `integrity_failure`, after about 1.3 s of hashing.
- **Not exercised end to end:** `resource_exhausted`. The profile loads only bucket sets that fit; QNN's memory refusal was measured at the bridge in checkpoint 1.

**Measured: the CPU path in the new build:**
- on the phone, its harness outputs are byte-identical to checkpoint 3's, 12 of 12;
- its The Age of Innocence outputs equal the Mac's, 37 of 37.

**NPU against CPU decisions:** 7 of 1,206 spans differ on the harness book and 56 of 6,406 on The Age of Innocence, about 1%, as phase 2 measured.

**Unknown:**
- speed, memory and energy inside the app;
- the fourth run's missing memory.

**Phone state:**
- `/data/local/tmp/wb-cast-ranker-htp` holds 606 MB (store, NPU pack copies, chains); `run_ranker_htp_phone.sh <serial> x --clean` deletes it.
- `/data/local/tmp/wb-cast-ranker` grew with The Age of Innocence's CPU chain.


## Step 4: the NPU profile committed (2026-11-20, owner: "Yes commit it")

**Committed:** Cast `fe559c9` on `handoff/en-speaker-ranker`, version 1.4.0, not pushed. It holds the profile's eleven files and a README release note.

**Checked before the commit:**
- `cargo fmt --check`, clippy with `-D warnings` and `cargo test --locked` pass (96 tests);
- `HTP=1 bench/cast/build_android.sh` builds the 1.4.0 binaries;
- the 1.4.0 `ranker_replay` replays the harness chain on the phone: 25 of 25 calls complete, with outputs identical to checkpoint 2's run;
- the staged list held only source files: no QNN header, library, context binary or local path.

**Working rule changed (owner, 2026-11-20):** "Always commit it will keep the history for later reviews." Every verified checkpoint is now committed, in the sibling worktrees too, and still never pushed.

**Next (proposed):** step 4 of the order of work, the app in `whisperbook-android`: the QAIRT libraries in `jniLibs`, the runtime config, `ADSP_LIBRARY_PATH`, the NPU pack and the path choice, each commit bumping the app version.

## Step 5: the app, design (2026-11-20, owner: "Yes start"; proposed, not written)

**Measured, from `whisperbook-android` main `404a56c` (read only; its main checkout has someone else's uncommitted launcher-icon work):**
- **No ranker in the app yet.** `scripts/build-native.sh` builds `../whisperbook-cast` main (`a54b1a0`, no ranker), with no Cargo features. The installed `libwhisperbook_cast.so` knows only the Qwen profile. The only Cast pack (`assets/models/cast.json`) is Qwen3 4B.
- **Calls:** Cast runs in the `:import` process through the C ABI (`wb_cast_call`), with the store `filesDir/library/store`.
  - One profile is chosen per import (`NativeComposition.kt:899`) and pinned for segment, mentions, reconcile and attribute.
  - A non-default profile attributes the first chapter at import and later chapters on demand. **Both are whole-book calls** (`reading_book` + `segmentation`), so the ranker's whole-book rule fits.
  - The grants are the inputs' verified transitive closure.
- **Native libraries:** `.so` files are gitignored and installed before Gradle runs, into `jniLibs/arm64-v8a`.
  - `useLegacyPackaging = true`, so they are extracted to `nativeLibraryDir`.
  - `keepDebugSymbols` lists the libraries whose bytes must not change. The `libQnn*` libraries must be added, or stripping would break their pins.
- **Runtime pins:** `ModelPacks.configureVoiceRuntime` already writes `store/profiles/<profile>.json` in the shape Cast's `-htp` profile reads.
- **Missing pieces:**
  - nothing sets `ADSP_LIBRARY_PATH`;
  - nothing checks the device's SoC.
- **Packs:**
  - one per module, each with an on/off switch in Settings → Offline models;
  - each is downloaded from a pinned URL, or imported from a ZIP or the debug `model-provision` folder.
- **On the phone:** the debug app 1.2.5 (code 16), with 2.9 GB of library data.

**Proposed:**
1. **Worktree:** `wb-worktrees/android-en-speaker-ranker`, branch `handoff/en-speaker-ranker` from `404a56c`. Every commit bumps the app version and adds a `VERIFICATION.md` section.
2. **Cast in the app:**
   - `build-native.sh` gains an override for Cast's source folder and features;
   - the app is built from Cast `fe559c9` (1.4.0) with `htp`, against QAIRT 2.52's headers;
   - the other three libraries are copied unchanged from the installed set.
3. **QAIRT 2.44's four libraries in the APK, never in git:**
   - `scripts/install-qairt.py --from DIR` copies them into `jniLibs`, refusing any file off its pin;
   - `keepDebugSymbols` gains `libQnn*`;
   - the source is the copies in `zimage-phone/.../qnnJniLibs/arm64-v8a`, whose hashes Cast's check matched against the phone's own.
4. **Two pack modules beside Qwen's, each with its own switch:**
   - `cast-ranker` (CPU: the graph and tokenizer, 605 MB);
   - `cast-ranker-npu` (the NPU pack, 589 MB).
   - **No download URL until a host is chosen.** They are imported from a ZIP (or provisioned through `model-provision` for tests).
5. **Path choice** in `profile("cast")`, for English books:
   - the NPU module, when it is on, installed, and the SoC is one measured (`Build.SOC_MODEL` SM8735 only, for now);
   - else the CPU module;
   - else Qwen when it is on;
   - else `default`.
   - Other languages keep today's choice. Cast never switches paths itself.
6. **Runtime:**
   - the app checks its four QNN libraries against pins written in Kotlin, then writes `store/profiles/en-speaker-ranker-v1-htp.json` when the NPU module is activated or an import starts;
   - `ImportService` sets `ADSP_LIBRARY_PATH` to `nativeLibraryDir` plus the vendor DSP folders, with `Os.setenv`, before the first Cast call.
7. **Checks:**
   - unit tests for the path choice and the runtime config;
   - `testDebugUnitTest`, `lintDebug` and the formatter;
   - then, **with the owner's go-ahead to update the app on the phone** (same debug key, data kept), import an English book under each path and compare Cast's outputs with the replays;
   - in-app speed, memory and the first energy reading.

**Open, for the owner:**
- **Where the packs are downloaded from:** hosting the model files is a publication.
- **Which QAIRT licence text ships with the app:** only 2.52's `LICENSE.pdf` is on the Mac.
- **Whether context binaries in a separately installed pack are allowed under that licence:** this was already open in the bridge design.

## Step 5, checkpoint 1: the ranker in the app (measured 2026-11-20)

**Decided (owner, 2026-11-20):**
- **The app may be wiped:** no data needs preserving on the phone.
- **The packs are hosted on Hugging Face,** which also gives visibility.
- **Commits:** first commit the uncommitted work on the app's main, then work on a feature branch committed as it goes.

**Committed in `whisperbook-android`, nothing pushed:**
- **`main` `1e5c739` (1.2.6):** the adaptive launcher icon left uncommitted on 2026-11-17, committed as found and not built at commit time.
- **`feature/en-speaker-ranker` `03b05c9` (1.3.0),** in `wb-worktrees/android-en-speaker-ranker`: the two ranker packs, the path choice (`CastRouting`), and the NPU runtime (QAIRT libraries in the APK via `scripts/install-qairt.py`, `keepDebugSymbols`, the runtime config, `ADSP_LIBRARY_PATH`, `uses-native-library libcdsprpc.so`).
  - **Fix:** a book's later chapters now check the pack its own profile needs. Before, they always required Qwen's.
  - **Settings:** the packs are listed there, and `RankerAcceptanceTest` is added.
  - Its `VERIFICATION.md` section has the details.

**Measured** (`eval/results/phase3-app-ranker-phone.json`):
- **Mac, offline:**
  - 159 unit tests pass, 9 of them new;
  - lint: 0 errors, 8 warnings (the eighth is from 1.2.6's icon);
  - both APKs build, and the APK carries the four QAIRT libraries with their pinned bytes.
- **On the phone, the harness book inside the app:**

| | NPU pack | CPU pack |
|---|---|---|
| Import, in the `:import` worker (every chapter's mentions, reconcile, chapter 1) | 4.7 s | 6.7 s |
| Chapters 2–12 | **10.7 s** | 65.7 s |
| Peak memory of the test process | 553 MB | 1.30 GB |
| Decisions equal to Cast's replay on the phone, by candidate label | **1,206 of 1,206** | **1,206 of 1,206** |

- **NPU against CPU:** 7 of 1,206 spans differ, as in the replays.
- **Candidate ids differ between imports:** they derive from the reading book's digest, which includes the import's file name. So decisions are compared by label.
- **Loading inside the app works:**
  - `libcdsprpc.so` loads in `:import` thanks to the manifest declaration;
  - the DSP opens the skel from the app's own library folder through `ADSP_LIBRARY_PATH`.
- **FastRPC noise:** it logged a permission error, a failed kernel optimisation and a dspqueue error at session start. None of them stopped the run.

**Prepared for Hugging Face, not uploaded:**
- `hf/en-speaker-ranker/README.md`: the model card;
- `hf/stage.sh`: stages `cpu/` (605 MB) and `npu-htp-v73/` (589 MB) under `work/hf/en-speaker-ranker/` as hard links, each checked against its pin.
- **The QAIRT licence** (2.52's `LICENSE.pdf`) allows distributing QAIRT "solely in object code format and as incorporated in Your software application", and not "on a standalone basis".
  - So **the four libraries never go to Hugging Face.**
  - The licence's "Software" is the SDK's software, tools and documentation. It says nothing of outputs produced with the tools, so **whether the six context binaries may be published is the owner's call**. `hf/stage.sh --no-context-binaries` leaves them out.
  - The 2.44 licence is not on the Mac.

**Not run:**
- the ZIP import through the picker;
- the UI flow;
- The Age of Innocence in the app;
- energy;
- the `:import` worker's own memory;
- another SoC.

**Open (owner):**
- the Hugging Face repo id;
- whether the context binaries are published.

## Step 5: published on Hugging Face (2026-11-20, owner: "Pick a representative name… make public with a permissive license, we can include the curated dataset as well")

**Published, public:**
- **Model `chakibmed/literary-speaker-attribution-ettin-150m`** (MIT), commit `12b88f90cf2f0d66618c09d291b0455181719b12`:
  - the card (`hf/model/README.md`);
  - `cpu/ranker-fp32.onnx` and `cpu/tokenizer.json`;
  - `npu-htp-v73/heads.onnx`, `tokenizer.json`, `manifest.txt`, `emb.f32` and `norms.f32`.
- **Dataset `chakibmed/literary-speaker-attribution-pdnc`** (CC BY 4.0, as PDNC), commit `b6eec32a0252b2219ecc3a2ddf6c46ce1a5f6990`:
  - the card (`hf/dataset/README.md`) and `data/{train,validation,test}.jsonl`, built by `hf/build_dataset.py` from `work/examples`;
  - 20 public-domain PDNC novels, 2,628 scenes and 63,008 spans, split by book as run v3 (16 / 1 / 3);
  - the harness book is left out (its labels are not PDNC's), and so are the 8 PDNC novels never downloaded.
- **Checked after upload:**
  - every LFS file's SHA-256, and every small file's git blob, equals the local file;
  - HEAD requests on the pinned URLs return the pinned length and SHA-256, through HTTPS redirects.
- **Not published:**
  - the six QNN context binaries (the QAIRT licence says nothing on outputs of its tools);
  - the QAIRT libraries (its licence forbids standalone distribution).
- **Public-domain status** of the 20 novels is judged from authors' and translators' death years, from general knowledge. It is not a legal review.

**The app, `feature/en-speaker-ranker` `d9d4b20` (1.3.1):**
- the catalogs carry URLs pinned to the model commit, so the CPU pack downloads;
- the NPU pack stays import-only;
- 160 unit tests pass.
- **Installing 1.3.1 on the phone stopped an import the owner was running by hand** (*The Chronicles of Amber*, at `cast.attribute`, under the NPU pack). The owner said to continue; importing again resumes it.

**Not run:** a download inside the app.

## Step 5: the NPU pack imported from a ZIP; the fallback fixed; licence precedents (2026-11-20)

**Owner:** "Build the zip and import it to the library and spawn a separate agent to check how others handled the Qualcomm license".

**The owner's manual test (measured):**
- after clearing the app's storage, the owner installed the CPU pack; the app's status reads "Installed and verified", so the Hugging Face path works;
- with both ranker switches on, an English import then stopped with "This story needs English speaker ranker · NPU first".
- The design (step 5) said "on, installed, and a measured SoC", but 1.3.0 checked the switch alone.

**Fixed:** `whisperbook-android` `e6840c2` (1.3.2).
- An NPU pack that is on but missing falls back to the CPU ranker when that one is on.
- With no CPU ranker on, the NPU pack is still named, so the import asks for it.
- 161 unit tests pass; lint is unchanged.

**The NPU pack's ZIP:** `work/hf/cast-ranker-npu.zip`, stored and not committed: 11 entries, 589,122,219 bytes, each file checked against its pin.
- On the phone, `RankerAcceptanceTest.provisionRankerPacks` imported it through `ModelPacks.import`, the code behind "Import pack", without the picker. It took 1.6 s and every file was verified.
- Both packs are installed and on, and the NPU runtime config is written.

**Licence precedents** (`docs/research/2026-11-20-qualcomm-licence-precedents.md`, a separate research agent, read-only web; not legal advice):
- **The runtime:** Qualcomm itself publishes the QAIRT runtime on Maven Central, as `com.qualcomm.qti:qnn-runtime`, 2.44.0 included.
  - It is licensed under the "Qualcomm AI Hub Model License", whose grant matches the AI Stack licence: object code, inside your app, never standalone.
  - *Spot-checked here:* the Maven metadata lists 2.44.0, and its POM names that licence.
  - Microsoft's and PyTorch's Android packages depend on that artifact instead of repackaging the `.so` files.
  - One app, Local Dream, copies the SDK's `.so` files into its APK and ships the SDK's `LICENSE.pdf` and notice files with them.
- **Context binaries:**
  - Qualcomm publishes per-chipset context binaries on Hugging Face. Since 2026-01-13 it labels them only with the upstream model's licence; before, it used a proprietary licence for "the compiled assets".
  - The AI Hub FAQ says compiled outputs of your own model usually carry its licence.
  - At least eight third-party repos publish QNN context binaries under the upstream licence (one MIT), without the QAIRT libraries. No takedown was found.
- **Unknown (for a lawyer):**
  - whether a context binary is "Software" or a "derivative of the Software" under the AI Stack licence;
  - whether it embeds Qualcomm code;
  - the 2.44 SDK's own `LICENSE.pdf`.
- **Gap in the app:** the APK ships the four QAIRT libraries **without Qualcomm's licence and notice files**. Local Dream ships them; Maven's `qnn-runtime` carries its licence in its POM.

**Open (owner):**
- whether to publish the six context binaries (MIT, beside the rest, without the QAIRT libraries), as Qualcomm and third parties do;
- whether to ship Qualcomm's licence and notice files in the APK, or take the runtime from `qnn-runtime:2.44.0` on Maven.

## Which phones can use the NPU path (2026-11-20, owner's question)

**Measured:** only the Nothing Phone (3), SM8735. QNN reports HTP v73 there.
- The context binaries were compiled for that chip: `compress/qnn/convert_branches.sh` sets `soc_model` 85, `dsp_arch` v73, and `vtcm_mb` 0, which means that chip's maximum VTCM.
- The app offers the NPU pack on SM8735 only (`CastRouting.NPU_SOCS`).
- Cast refuses any HTP but v73, and any QAIRT build but 2.44.0.260225.

**From QAIRT 2.52's own table** (`docs/QAIRT-Docs/QNN/general/overview.html`, "Supported Snapdragon devices"; SM8735 is not listed there):

| HTP | Phone SoCs |
|---|---|
| v73 | 8 Gen 2 (SM8550), 8s Gen 3 (SM8635), 7+ Gen 3 (SM7675), 6 Gen 1 (SM6450), and SM8735 (measured here) |
| v75 | 8 Gen 3 (SM8650) |
| v79 | 8 Elite (SM8750) |
| v81 | 8 Elite Gen 5 (SM8850) |
| v85 | 8 Elite Gen 6 and Gen 6 Pro (SM8950, SM8975) |
| v69 | 8 Gen 1, 8+ Gen 1, 7 Gen 1, 7+ Gen 2 |
| v68, v66 | older chips |

**What another phone would need (proposed):**
- **Another v73 chip:** the same QAIRT libraries, but context binaries compiled for its `soc_model`. Ours assume SM8735's VTCM. *Unknown* whether ours load there as they are.
- **v75, v79, v81, v85:**
  - context binaries compiled for that HTP;
  - that HTP's stub and skel in the APK;
  - possibly a newer QAIRT runtime than 2.44 for the newest chips (unknown which version supports which).
  - Cast then needs one asset set and runtime pin per HTP, not v73 only.
- **Every new build** needs its answers checked against the CPU path, and its own threshold, as fix 1 got 0.974. It also has to be measured on a phone with that chip, and only SM8735 is here.
- **Non-Qualcomm phones** (MediaTek, Exynos, Tensor) have no Hexagon. QNN cannot run there. They use the CPU pack, which works on every phone, about six times slower.

## The GPU route, first measurement (2026-11-20, owner: "Yes diffenetly"; paused for the owner, resumed: "Resume now")

**Setup:**
- The model is v3's static fp32 encoder per bucket (embedding, 22 layers, final norm; the phase-2 export).
- It was converted with QAIRT 2.52's `qairt-converter` (`bench/gpu/convert.sh`, in the local image `zimage-qairt:2.44`).
- It ran on the phone with QAIRT 2.52's `qnn-net-run` on the GPU backend, `perf_hint` high (`bench/gpu/run_phone.sh`).
- Inputs: phase 2's 757 check scenes, rebuilt exactly as the fp32 reference builds them (`bench/gpu/gpu.py inputs`).
- The heads ran in fp32 on the Mac on the GPU's hidden states (`bench/gpu/gpu.py collect`), and the results were scored with phase 2's own tools.
- Results: `eval/results/gpu-phone-fp16.json`.

**Measured: answers (fp16)** — the GPU keeps the CPU path's quality:
- **Agreement with the CPU path at 0.977:** 99.88% of the test novels' lines pooled, against 98.2–98.9% for the NPU build. The largest probability difference is 0.086, against the NPU's 0.17–0.36.
- **Threshold:** set on The Age of Innocence, it comes out at **0.977**, the CPU's own.
- **Precision and coverage on the test novels** (rules first, current judge), GPU fp16 / CPU fp32 / NPU fix 1:
  - Pride and Prejudice: 0.986 / 0.986 / 0.986;
  - Hard Times: 0.990 / 0.990 / 0.990;
  - Oliver Twist: 0.989 / 0.989 / 0.988.
  - Coverage is within one point of each other.
- **cast-eval, chapters 6 and 9:** 51 right, 0 wrong (CPU 50, NPU 52).

**Measured: speed per scene** (`QnnGraph_execute`, encoder only):

| Bucket | GPU fp16 | GPU hybrid | GPU fp32 | NPU bridge (same scenes) |
|---|---|---|---|---|
| 1,024 tokens (219 scenes) | 305 ms | 476 ms | 764 ms | 159 ms |
| 1,536 (522) | 554 ms | 1,636 ms | not finished | 287 ms |
| 2,048 (16) | 906 ms | 2,488 ms | not run | 570 ms |

- So the GPU encoder in fp16 takes 1.6–1.9 times the NPU's time; fp16 is the GPU's fastest mode on every bucket measured.
- **Hybrid** (fp16 storage, fp32 accumulation) and **fp32** were timing runs only: their answers were not collected, since fp16 already keeps the CPU path's answers.
- **Fp32** takes 2.5 times fp16's time at 1,024.
- **Hybrid's jump is unexplained.** It grows 3.4 times from 1,024 to 1,536 tokens, while fp16 grows 1.8 times. Thermal state and GPU clocks were not logged; the 1,536 run executed for 883 s without a pause.
- **The fp32 run at 1,536 did not finish:** the phone dropped off adb (Wi-Fi) during it, and was not re-paired.
- **Building the GPU kernels** costs 4.8–6.3 s per bucket and process in the first runs, and 2.6–2.9 s in the later ones the same day; the reason for the difference was not checked.
- **`qnn-net-run`'s Max RSS:** 1.27–1.34 GB in every mode. It loads the 600 MB fp32 model, and the figure may not count GPU buffers.

**Estimate, not measured:** a whole book in Cast on the GPU.
- The Age of Innocence's 168 scenes would take about 83 s of encoder time, against the NPU's 43 s.
- With Cast's per-chapter work (about 25 s) and the kernel builds, that is roughly 120–130 s, against 80 s on the NPU and 498 s on the CPU path.

**What the GPU route offers, from QAIRT's documentation:**
- one model file for every Adreno the GPU backend supports, with no per-chip compile;
- no quantisation, so the CPU path's answers and threshold.
- Which Adreno generations the backend supports is not checked yet.

**Not measured:**
- fp32 at 1,536 and 2,048 (the phone dropped off adb);
- answers under hybrid and fp32;
- thermal state and GPU clocks during the runs;
- the GPU inside Cast or the app;
- energy and heat;
- caching the built kernels between processes (QNN's GPU context cache);
- other GPUs.

## The GPU path in Cast (2026-11-20, owner: "Yes, build it")

**Built:** Cast 1.5.0, `06e8b0b` on `handoff/en-speaker-ranker`, not pushed. The new profile is `en-speaker-ranker-v1-gpu` (Cargo feature `gpu`, C core `src/ranker/adreno/bridge.c`).

**The pack** (`bench/gpu/gpu.py residual`, then `bench/gpu/pack.sh`; 325,311,928 bytes with the heads and the tokenizer):
- **The model:** v3's encoder without its final norm, so it outputs the residual stream that the NPU pack's `heads.onnx` takes.
- **One file:** three graphs (1,024, 1,536 and 2,048 tokens) converted with fp16 weights and merged into one DLC, whose graphs share the weights. The DLC is 317 MB; three separate files would be 917 MB.
- **Inputs and outputs:**
  - `input_ids` is int32; `key_bias` and the output are fp16, and the bridge converts them on the CPU.
  - `--preserve_io_datatype` is not usable: it adds a float32-to-float16 Convert on `key_bias`, and the GPU backend refuses it (`GPU_ERROR_OP_PACKAGE_FAILED`, measured on the phone).
- **The runtime:** QAIRT 2.52.0.261104's `libQnnGpu.so` and `libQnnSystem.so`. The NPU path's 2.44 System library cannot read a DLC written by 2.52 (QNN error 1002, measured).
- **Kernels:** QNN keeps the built kernels in the store (`cache/en-speaker-ranker-v1-gpu/kernels/`). A first load frees the graphs and loads them again, so the kernels are kept for later processes.

**Measured, the bridge alone** (`examples/gpu_probe.rs`, 757 check scenes, `eval/results/phase3-ranker-gpu-phone.json`):
- **Speed:** 302 / 548 / 898 ms per scene by bucket, as with qnn-net-run.
- **Load:** the three graphs load in 8.7–9.2 s when the kernels are built, and 6.5–6.8 s from the kept kernels.
- **Memory:** about 480 MB resident after loading; the peak is 1.3 GB, during the load.
- **Answers:**
  - **Agreement:** the same as the CPU path on 99.96% of the test novels' lines, against 99.88% in the first GPU measurement. The final norm now runs in fp32.
  - **Threshold:** set on *The Age of Innocence*, it comes out at 0.977, the CPU path's.
  - **Precision:** equal to the CPU path's on the three test novels.
  - **cast-eval:** 50 right, 0 wrong.

**Measured, through Cast on the phone** (`bench/cast/run_ranker_gpu_phone.sh`, `eval/phase3_parity.py --path gpu`):
- **Answers:** the same as the GPU build's predictions on every line: 733 of 733 in the harness book, 2,873 of 2,873 in *The Age of Innocence*. Every scene is identical to the training pipeline's.
- **Speed, *The Age of Innocence*:** 126.9 s, against 79.6 s on the NPU and 498.4 s on the CPU.
- **Speed, harness book:** 31.0 s, against 11.4 s and 66.1 s. Its first call took 17.1 s, building and keeping the kernels.
- **Peak memory:** 1.33–1.41 GB, against 0.27–0.61 GB on the NPU and 1.02–1.33 GB on the CPU.
- **Refusals:**
  - no runtime config: `unsupported`;
  - the 2.44 System library: `integrity_failure`, before any hashing;
  - a flipped byte in the DLC: `integrity_failure`.

**One System library for both paths** (the app can ship only one `libQnnSystem.so`):
- **Test:** the NPU bridge with 2.52's System library, on the 757 scenes plus 5 repeats.
- **Control:** with 2.44's library, 762 of 762 records were bit-identical to the 1.3.0 run.
- **Run 1 with 2.52:** 761 of 762 bit-identical. One scene differed by 0.12 in a logit, and no answer changed.
- **Run 2 with 2.52:** 762 of 762 bit-identical.
- **Reading:** run 1's difference did not repeat, so it is attributed to run-to-run variation on the NPU. That rests on one repeat only.

**Not measured:**
- a second process starting from the kept kernels, through Cast;
- energy and heat;
- other Adreno GPUs, and other vendors' GPUs (a LiteRT and MNN spike: LiteRT ran whole on this phone's OpenCL and kept the CPU path's threshold with fp32 accumulation; `docs/cross-vendor-gpu.md`);
- the path inside the app;
- loading from a GPU context binary instead of the DLC, which could cut the load time and its peak.

**Open (owner):**
- the app ships 2.52's `libQnnSystem.so` for both paths, which means Cast's NPU path accepting that pin;
- publish the DLC?
- which phones get the GPU path?

## One QNN System library: QAIRT 2.52's (2026-11-20, owner: "Yes, use 2.52")

**Done:**
- **Cast 1.5.1** (`2fb0422`, not pushed): the NPU path pins 2.52's `libQnnSystem.so`, the GPU path's. Its HTP backend, stub and skel stay QAIRT 2.44's, as does the config's `runtime_version`.
- **App 1.3.3** (`whisperbook-android` `1b95dfe`, not pushed): ships that System library, with the same pins and Cast 1.5.1.

**Measured:**
- **Through Cast** (`bench/cast/run_ranker_htp_phone.sh`, which now assembles 2.44's HTP files with 2.52's System library):
  - fix 1's answer on all 733 harness lines and all 2,873 of *The Age of Innocence*, probabilities within 6e-7;
  - cast-eval 52 right, 0 wrong;
  - the same peak memory.
- **Refusals:** a config naming 2.44's System library is now `integrity_failure`.
- **In the app** (NPU path, harness book):
  - 1,206 of 1,206 decisions equal to 1.3.0's;
  - chapters 2–12 in 11.0 s;
  - 553 MB peak.

**Next:** the GPU path in the app. It needs:
- a pack module for the GPU pack;
- routing for the phones it serves;
- 2.52's `libQnnGpu.so` in the APK;
- an owner decision on publishing the DLC, or ZIP import only.

## The GPU path in the app (2026-11-20, owner: "Yes, start it")

**Built:** `whisperbook-android` `636fb7e` (1.4.0), not pushed. It adds a third ranker pack, "English speaker ranker · GPU" (`cast-ranker-gpu`, 325 MB, imported from a ZIP since its DLC is not published).
- **Library:** the APK ships QAIRT 2.52's `libQnnGpu.so` and declares the vendor's `libOpenCL.so`.
- **Proposed default, the owner's to change:** the GPU pack is offered on Qualcomm SoCs.
- **Path order for English books:** the first installed ranker pack that is on and runs on the phone, NPU, then GPU, then CPU.

**Measured on the phone** (harness book, `RankerAcceptanceTest -e ranker_path gpu`):

| | App, GPU path | App, NPU path | App, CPU path |
|---|---|---|---|
| Decisions equal to Cast's replay | 1,206 of 1,206 | 1,206 of 1,206 | 1,206 of 1,206 |
| Import, in the import process | 16.6 s, with the first kernel build | 4.9 s | 6.7 s |
| Chapters 2–12 | 20.6 s, 7.0 s of it loading the GPU | 11.0 s | 65.7 s |
| Peak memory, test process | 1.58 GB | 0.55 GB | 1.30 GB |

- **Agreement between paths:** the GPU run differs from the CPU path on 1 span of 1,206, and from the NPU path on 6.
- **Kernels:** kept in the app's store (319 KB).

**Not measured:**
- a second import with the kept kernels;
- energy and heat;
- other phones.

**Open (owner):**
- publish the DLC?
- keep Qualcomm SoCs as the GPU pack's phones?
- the GPU's peak memory (1.6 GB) against the CPU path's 1.3 GB on phones with less RAM. Loading from a GPU context binary may lower it; not measured.

## A 2,390-page PDF in the app, on the NPU (2026-11-20, owner: "benchmark the book … it takes time then it breaks, use the NPU for this one")

**Setup:**
- **Phone and app:** the Nothing Phone (3) (SM8735), app 1.4.0 (code 22).
- **Why the owner's import ran on the CPU:** their library held only the CPU ranker pack, so that import routed there. It reached `cast.attribute` after about 4 min, with a 1.40 GB peak. It was then stopped.
- **The NPU pack:** imported again from its ZIP (`7356040d…`) through `RankerAcceptanceTest#provisionRankerPacks`.
- **The run:** the app's own **Try again** restarted the import on the NPU.
- **Watching:** `bench/android/watch_import.sh` sampled every 10 s. The raw files are in `work/phase3/app/amber-npu-1/`.
- **The book:** the owner's private PDF, a series omnibus: 10.1 MB, 2,390 pages, English. It is not in git.

**Measured, one run** (`:import` process start and exit from ActivityManager; phases ±10 s):

| | |
|---|---|
| Text ready (`document.prepare`) | within 15 s |
| Segmentation and mentions, 36 chapters | done at 3 min 44 s |
| First chapter's attribution (`cast.attribute`, one Cast call) | about 6 min |
| **Start to "Book ready"** | **9 min 44 s** (583.8 s) |
| Peak memory, `:import` | 1.89 GB (VmHWM 1,889,852 kB) |
| Phone `MemAvailable` | 9.2 GB at the start, 5.3 GB at the lowest |
| Thermal status | 1 at 4 min 46 s, 2 at 7 min 53 s, **3 ("severe") at 8 min 55 s** |
| Battery | 34.0 → 42.0 °C |

- **Profile:** the book was imported with `en-speaker-ranker-v1-htp`.
- **Chapters:** 36, of which the first is attributed and 35 wait for preparation.

**Found: the first chapter is three quarters of the book.**
- **Chapter 0:** chapter detection named it "Document". It has:
  - 30,815 of 39,923 blocks (77%);
  - 3.74 M of 4.73 M characters (79%).
- **The other 35:** scattered "Chapter N" headings, with numbers out of order and repeated. Most of the PDF's chapter headings were not recognised.
- **Artifact sizes:**
  - chapter 0's segmentation is 10.4 MB of the book's 13.7 MB, and its attribution 9.2 MB;
  - the median chapter's segmentation is 74 KB.
- **Consequence:** the import attributes that chapter in one Cast call.

**Why it breaks. Evidence, not reproduced in this run:**

1. **The CPU path would hit the import's 660 s limit (proposed, not measured).**
   - The import worker gives each Cast call 660 s (`NativeDeadline` in `ImportService.kt`), then stops with "cast preparation exceeded 660 seconds".
   - The NPU needed about 6 min of that for chapter 0.
   - Through Cast, the CPU ranker ran 6.3× slower than the NPU (The Age of Innocence: 498.4 s against 79.6 s).
   - If the ranker dominates this call, the CPU path would need well over 660 s. **Unknown:** the ranker's share of the 6 minutes, because the app's native timing log was off.
2. **Preparation after the import ran out of memory (crash records; the book is not identified).**
   - At 16:49–16:50 the app's `:preparation` process aborted 5 times with `Scudo ERROR: internal map failure (error desc=Out of memory)`.
   - Every backtrace runs `Conductor::command_bounded` → `authority::apply` → `VerificationSession::root` → nested `reference`/`value` → `Store::json_seeded` → `decode_verified_json`. It fails parsing an artifact into a `serde_json::Value` (`BTreeMap::insert`).
   - The conductor library is unchanged in 1.4.0: the same functions at the same offsets.
   - This session ran nothing on the phone at 16:49. The records don't name the book.
3. **Unknown cause:** at 23:05:47 `:preparation` died by SIGKILL with no crash record, 2 s before the app was swiped away.

**Also seen:** after a force-stop, the app kept showing "Understanding character speech" with a Stop button, although no import process was running. This came from the force-stop for provisioning. A worker killed by the system may show the same; not checked.

**Not run:**
- this book's preparation stage (opening it, the first take). The owner was using the phone, and that stage is the one that ran out of memory;
- the CPU path to its end.

**Next:**
- run the preparation stage on this book with the watcher, when the phone is free;
- first, put `files/verification/native-timing.enabled` in place so the stage timings are logged.

The chapter detection and the conductor's memory sit outside Cast. They belong with the long-book work.

### The preparation stage, reproduced (owner: "Yes phone is free")

**How:**
- In the app, **Begin the story**, then **Get the story ready to hear**, run twice.
- Native timings were on (`files/verification/native-timing.enabled`).
- Run 1 was watched by `watch_import.sh`, which now also samples the main process.
- Run 2 also ran the new `bench/android/prep_maps_sampler.sh` on the phone: memory and mapping counts about every 0.3 s, plus the last full `/proc/<pid>/maps`.
- Raw files: `work/phase3/app/amber-npu-prep-{1,2}/`.

**Measured:**

| | Run 1 (23:32) | Run 2 (23:35) |
|---|---|---|
| Preparation step when it stopped | "Checking character inputs and choosing voices" (`host.parallel.voice_suggest_and_candidates`) | same |
| Process start to crash (ActivityManager start, fatal signal) | 9.2 s | 10.2 s |
| How it ended | SIGABRT after `malloc(632) failed`; another thread's 44 MB `realloc` also failed | SIGABRT after `malloc(632) failed` on both worker threads at once |
| Peak memory, `:preparation` | at least 0.83 GB (5 s samples) | **3.72 GB** (VmHWM) |
| Phone `MemAvailable` at the last sample before the crash | 8.6 GB | 8.4 GB (with the process at 0.66 GB) |

- **Opening the app:** the main process peaked at 0.88 GB.
- **What you see:** after each crash the reader goes back to "Not ready yet" with the same button. No error is shown.
- **The crash path:** the same as the five crashes at 16:49:
  - `Conductor::command_bounded` → `authority::apply` → `VerificationSession::root`;
  - then nested `reference`/`value` → `Store::decode_verified_json`;
  - then `serde_json::Value` (`BTreeMap<String, Value>::insert`) → `handle_alloc_error`.
- **632 bytes** is the size of a `BTreeMap<String, serde_json::Value>` leaf node: 11 keys of 24 bytes, 11 values of 32, a parent pointer and two `u16`s.

**Run 2, second by second:**
- **0.3 GB to 3.6 GB in 3 s** (23:35:52.3 to 23:35:55.4).
- **Mappings then rose from 4,077 to 66,134 in 2 s.** Almost all of it was Scudo's secondary allocator: 85 mappings became 31,009.

**The last snapshot before the crash, 66,134 mappings:**
- **Small-object regions:** 18 of Scudo's 256 MB primary regions were full, with 255.8 MB read-write each.
- **One mapping per small allocation:** 30,917 secondary allocations were a single 4 KB read-write page, each followed by an 8 KB guard. Each costs two mappings.

**Reading (inference from Scudo's design and the numbers above):**
- **The chain:** once a size class's 256 MB region is full, Scudo places each further small allocation in its own mapping. About 31,000 of those reach the kernel's mapping limit (about 65,530). The next `malloc` then returns null and the process aborts.
- **The cause is the conductor's verification, not the phone's RAM.** It decodes this book's large artifacts into `serde_json::Value` trees. Each tree on the reference path stays alive while its children are checked, and the two preparation workers do it at the same time:
  - reading book 25.4 MB;
  - mentions 15.5 MB;
  - raw book 14.6 MB;
  - cast candidates 13.6 MB;
  - segmentation 10.4 MB;
  - attribution 9.2 MB.
- **Unknown:** the exact mapping limit on this kernel (`/proc/sys/vm/max_map_count` is not readable over adb).

**So, for this book:**
- **The NPU import succeeds:** 9 min 44 s.
- **The first take never starts:** preparation aborts in the conductor within about 10 s.
- **Two separate causes:**
  - the chapter detection that put 79% of the text in one chapter;
  - a conductor that holds whole artifacts as `serde_json::Value` while verifying.
- **Unknown:** whether a correct chapter split alone keeps preparation under the limit. The reading book (25.4 MB) is decoded whatever the chapters.

## The long-book fixes together: app 1.5.1 on the emulator and the phone (2026-11-21, owner: "Yes, combine them")

Four side sessions fixed what the omnibus exposed, each on its own branch, none pushed or merged:
- Conductor 1.4.2 `9e6c826`: a book's stored state no longer holds its reading.
- Document 1.5.0 `71a0c46`: short lines that come back far apart are not running headers; 674 lines of this book come back.
- Voice 1.1.1 `cbfbb7f`: times a sentence with a period inside a word (the front matter's web address); verifies without decoding whole trees.
- App 1.5.0 `8efd9f4`: a long book prepares about an hour of chapters by default, offers the next set (Prepare / Not now), and shows progress in the import and preparation notices.

App 1.5.1 (`17a572c`, branch `integrate/long-book-1.5.1`, worktree `wb-worktrees/android-long-book-combined`) puts them together:
- New imports pin Document 1.5.0.
- The three libraries were rebuilt here from those commits.
- Document and Voice match their sessions' bytes. Conductor differs only by the toolchain path compiled in: rebuilt from that session's path, it matches exactly.
- Unit tests: 190 pass. Lint: 0 errors.

**Measured, emulator** (`Wisper_API_36`, 8 GB, Cast off, same AVD as the 1.4.1 numbers):

| | 1.4.1 | 1.5.1 |
|---|---|---|
| Import | 735–840 s | **303 s**: chapters 1–4 chosen and attributed, 197 pending |
| First take ready | 28.3 s | **17.7 s**, heard to its end |
| `:preparation` peak | 2.28 GB | **1.17 GB**, 3,614 mappings |
| Web-address passage | refused | passes |

- **12 minutes of listening in the reader:**
  - 77 passages prepared, about 9.7 s each;
  - playback reached the first chapter's story, then waited for the next line;
  - no `revision_conflict`, `unsupported_timing`, crash or ANR;
  - preparation peak 1.43 GB.

**Measured, phone** (Nothing Phone (3), SM8735, NPU ranker `en-speaker-ranker-v1-htp`, screen off and dozing for most of the run, battery not charging):

| | 1.4.0 (2026-11-20) | 1.5.1 |
|---|---|---|
| Chapters | 36, the first with 77% of the blocks | 201; chapters 1–4 chosen, chapter 1 attributed at import |
| Import | 9 min 44 s | **32 min 14 s** |
| `:import` peak | 1.89 GB | 1.70 GB |
| Preparation | out of memory in 9–10 s | **first take ready in 58.0 s**, heard to its end |
| `:preparation` peak | 3.72 GB, 66,134 mappings | **1.16 GB**, 4,618 mappings |

- **Where the phone's import time went** (native timings):
  - `cast.segment`: 201 calls, 860 s, 4.3 s each;
  - `cast.mentions`: 201 calls, 945 s, 4.7 s each;
  - `document.extract` and `document.prepare`: 43 s each;
  - `cast.attribute` (chapter 1): 8.5 s.
- **The emulator ran the same stages 6–10 times faster:**
  - segment and mentions: 0.69 s per call;
  - extract: 4.2 s;
  - prepare: 6.6 s.
- **Thermal and CPU:** thermal status stayed at 0. The import process averaged about 25% of a core.
- **Errors:** no `revision_conflict`, `unsupported_timing` or crash on the phone.

**Proposed, not measured:** two causes for the slow phone import.
1. Most of the gap is the dozing phone's CPU limits on the worker, not the work itself: even Document's single-call stages ran 10 times slower than on the emulator.
2. Segment and mentions carry a fixed cost per call that 201 chapters multiply.

A rerun with the screen on (or charging) would separate the two.

**Unknown:**
- The prompt and the notices on the phone.
- Preparation past the first take on the phone. The test harness stops the app after the first take, and the reader was not driven on the owner's phone.
- The GPU and CPU ranker paths.

**State:**
- The phone runs app 1.5.1 with its data kept. The staged PDF copy was removed from the app's files.
- The emulator `emulator-5554` runs 1.5.1, and its books are now written by Conductor 1.4.2.

### The phone import again, screen on (owner: "Yes, phone is free")

The same test on the same phone and app, with the screen kept awake. It was already awake; the sampler woke it 0 times out of 66 checks. Battery 64% → 57%, not charging. A sampler recorded the import worker's cpuset and the CPU clocks every 15 s.

| Phone, NPU ranker, 1.5.1 | Screen off (dozing) | Screen on |
|---|---|---|
| Import | 32 min 14 s | **14 min 31 s** |
| `cast.segment`, 201 calls | 4.28 s each | **2.05 s** each |
| `cast.mentions`, 201 calls | 4.70 s each | **2.05 s** each |
| `document.extract` / `document.prepare` | 43.2 s / 43.3 s | **8.9 s / 10.7 s** |
| `cast.attribute`, chapter 1 | 8.5 s | 7.3 s |
| First take ready | 58.0 s | 57.8 s, heard |
| `:import` / `:preparation` peak | 1.70 / 1.16 GB | 1.16 / 1.16 GB |

- **With the screen on:**
  - the worker sat in the vendor's `nt_foreground` cpuset with all 8 CPUs allowed;
  - the prime core averaged 2.9 GHz across the samples;
  - thermal status stayed at 0, with the battery at 34 °C at most.
- **Errors:** no `revision_conflict` and no crash.
- **Screen off roughly doubles the import here.** The cpuset with the screen off was not recorded, so why it is slower is unknown.
- **What remains is a fixed Cast cost per chapter.** About 2 s per segment call and per mentions call, even for small chapters, adds up to 824 s of the 871 s across 201 chapters. The emulator runs the same calls in 0.69 s.
- **Proposed, not measured:** each call reloads or re-verifies whole-book inputs, the pattern Conductor 1.4.2 removed. Profiling one `cast.segment` call would confirm or refute it.

### Where a Cast chapter call's 2 s goes (owner: "Yes, profile Cast")

**Method:**
- The system `simpleperf` profiled the app's processes on the phone (app 1.5.1, NPU ranker, Cast 1.5.1 `2fb0422`). The library ships with its symbol table, so symbols resolved on the phone.
- The run imported the staged omnibus again. Two recordings were taken during the per-chapter Cast calls: 60 s flat at 1 kHz, and 30 s with frame-pointer call graphs at 500 Hz.
- The phone sat at the lock screen and was woken every 15–20 s.
- **Result:** import 15 min 57 s, including the profiler's overhead. `cast.segment` took 2.29 s per call and `cast.mentions` 2.22 s.

**Measured** (the import worker's Cast thread, 97% of the app's samples):

| Inclusive share of the worker thread, call graphs | |
|---|---|
| `InputSession::reading`: loading the whole reading book for the call | **97%** |
| └ `VerifiedInputs::json_recursive`: the book's closure (reading book 25 MB → raw book 14.6 MB → source PDF 10 MB) | 82% |
| └ canonical-JSON check: `serde_jcs::to_vec` re-serialising each parsed tree to compare with its bytes | 47% |
| └ parsing into `serde_json::Value` | 19% |
| └ dropping those trees (`forget_parsed`, `drop_glue<Value>`) | 16% |
| └ SHA-256 | 7% |
| └ deserialising into `ReadingBook` | 3% |
| The segmentation or mention rules themselves | under 1.5% (below the report's cut) |

- **By library, flat profile:**
  - `libc` 65%, almost all of it Scudo: allocate, deallocate and quarantine, and the atomics and mutex in them;
  - `libwhisperbook_cast.so` 31.5%.
- **The allocator is where the time goes.** Building, re-serialising and dropping trees of a 25 MB JSON book, on every call, is allocation-bound.
- **The code says why** (Cast `src/inputs.rs`): the typed-input cache is "an explicit, short-lived snapshot of this invocation's verified inputs", so nothing carries over from one call to the next.
- **What the app sends** (`NativeComposition`, import loop): each `cast.segment` and `cast.mentions` call gets the whole `reading_book` plus a `chapter_id`. Cast 1.5.1 also accepts a chapter slice (`cast.chapter_slice.v1`), which the import does not use.

**So each of the 402 calls re-verifies the whole book.** That is the conductor's 1.4.0 pattern, which Conductor 1.4.1 and 1.4.2 removed.

**Proposed, not measured:**
- **The fix in Cast:**
  - verify an artifact from its bytes (length, SHA-256, a byte-level canonical check), without building and re-serialising a tree, as Conductor 1.4.1's `canonical_refs.rs` does;
  - keep verified, immutable, content-addressed inputs for the life of the worker process, keyed by sha256.
- **The fix in the app:** pass chapter slices. This changes what each call reads, but every call would still pay the slice's own verification.
- **The expected gain:** if verification were near-free, the 905 s of segment and mentions would fall to the rules' own work. That is unmeasured, but under 1.5% of the profile.

The profile files are kept locally in `work/phase3/app/cast-profile-phone/`.

### Cast 1.5.2: a book's inputs verified once per process (owner: "Yes, fix Cast")

**What changed:**
- Cast `a08621c` (1.5.2, branch `fix/cast-input-cache`, worktree `wb-worktrees/cast-input-cache`, cut from `2fb0422`):
  - An artifact this process verified, with its whole closure, counts as verified for later invocations. Every member must still be granted to the invocation at hand, and its file must be unchanged: same device, inode, length, mtime and ctime, checked with one `stat` per member.
  - A changed or replaced file is read and verified in full.
  - The validated, indexed reading book is kept: two books per process, within 512 MiB.
  - Public reads still re-verify.
- Host tests: 106 pass (1 ignored). Three are new:
  - 36 chapter calls read the book once;
  - a reused book still needs every grant and an unchanged file;
  - the per-process bound.
- The library was built with `bench/cast/build_android.sh` (NPU and GPU paths), as 1.5.1 was: `cd2653ef…`, with the same exports.
- App 1.5.2 `7760d02` ships it.

**Measured:**

| Omnibus import | Emulator, Cast off, 1.5.1 → 1.5.2 | Phone, NPU ranker, 1.5.1 → 1.5.2 |
|---|---|---|
| Import (test wall time) | 303 s → **33 s** | 14 min 31 s (screen on) → **52 s** (lock screen, woken every 15 s) |
| `cast.segment`, 201 calls | 0.69 s → **0.014 s** each (first 1.20 s) | 2.05 s → **0.030 s** each (first 2.94 s) |
| `cast.mentions`, 201 calls | 0.69 s → **0.011 s** each | 2.05 s → **0.026 s** each |
| `cast.attribute` | 2.0 s → 0.96 s each (4 chapters) | 7.3 s → 3.1 s (chapter 1) |
| `:import` peak | 1.14 → **1.71 GB** | 1.16 → 1.42 GB |
| First take ready | 17.7 → 20.9 s | 57.8 → 49.3 s, heard |
| `:preparation` peak | 1.17 → 1.19 GB | 1.16 → 1.16 GB |

- **Same outputs:** artifact digests and the ids derived from them differ between two imports with different source names. Mapped through each book's mention sets, these are identical between Cast 1.5.1 and 1.5.2:
  - on the emulator: 201 segmentations, 130,307 mentions, 25,410 candidates and 1,218 attribution decisions;
  - on the phone: 201 segmentations, 130,289 mentions, 25,402 candidates and chapter 1's decisions.
- **Errors:** no `revision_conflict` and no crash on either device.

**Now the import is mostly Document:**
- `document.extract` and `document.prepare` take 9 + 11 s on the phone.
- The Cast stages take about 17 s together.

**Not explained:** the higher `:import` peak, +0.57 GB on the emulator at the attribution step. A likely candidate is the kept reading book, but that was not measured.

### How fast passages get ready on the phone (owner: "Yes, measure it")

**Method:** app 1.5.3 (`d09c510`) adds an opt-in test, `measurePreparationRateOfExplicitLargeBook`, that prepares the measured book for N minutes with nothing playing. It ran on the phone for 15 minutes:
- the omnibus imported with 1.5.2, NPU ranker;
- lock screen, woken every 15 s;
- battery at 48%, not charging.

**Measured:**
- **Ready:** 31 passages, 102.5 s of audio. The first was ready at 48 s.
- **Rate:** after the first, about **27 s of preparation per passage of about 3.3 s of audio**, roughly 8 times slower than listening.
- **Chapter 1** (8 passages, whole-script mode): about 7 Conductor `observe` calls per passage, at 2.1 s each.
- **Between chapters:** chapter 2 was attributed in `:import` (12.3 s on the NPU), then preparation restarted.
- **Chapter 2** (23 passages, windowed), the `:preparation` worker's time:

| | Calls | Each | Share |
|---|---|---|---|
| App `grants` (`operationGrants`) | 71 | 3.0 s | 34% |
| App `closure` | 47 | 3.0 s | 23% |
| `voice.synthesize` | 23 | 4.9 s | 18% |
| `voice.prepare` | 24 | 3.3 s | 12% |
| Conductor `command_bounded` | 48 | 1.3 s | 10% |
| `voice.timing` | 23 | 1.0 s | 4% |

- **The app's grant discovery hashes the whole file for every reference it resolves** (`NativeComposition.objectFile`, `GrantDiscovery.discover`). Child references are cached, digests are not, so each operation re-hashes about 65 MB: reading book, raw book, source and candidates. This is the Cast pattern again, one layer up.
- **Synthesis alone is slower than real time:** 4.9 s for about 3.3 s of audio.

**Proposed, not measured:**
- The app keeps verified digests per process, keyed by the file's identity, as Cast 1.5.2 does. That removes most of the 57%.
- The Voice and Conductor per-call costs (4.3 s and 1.3 s per passage) are the next layer.
- Even with no overhead, synthesis on this phone stays about 1.5 times slower than listening. A listening session therefore needs its chapters prepared ahead, which is what the 1.5.0 listening-session default is for.
- The lock screen and dozing likely slowed all of this, as they halved the import before. The screen-on rate is unknown.

### The app stops re-reading a book's files on every operation (owner: "Yes, fix the app")

**What changed:** app 1.5.4 `21cbab8` (branch `integrate/long-book-1.5.1`).
- **`VerifiedObjects`:** a store object the process hashed is trusted while it is the same file, checked with one `Os.stat`.
- **`GrantDiscovery`:** the adjacency cache holds 4,096 artifacts, up from 256, and 16,384 child references, up from 4,096. A 201-chapter book's candidates reach about 400 files.

**Measured on the phone** (15 min at the lock screen, hash cache only, before the bound changed):

| Windowed chapter 2 | Before | Hash cache only |
|---|---|---|
| Time per recording | 27 s | **22 s** |
| Grants and closures, per call | 3.0 s | 2.3 s |

- **Why the gain was small:** the hash was about a quarter of each walk. The rest was re-scanning evicted JSON, which the new bound targets.
- **Bound check:** a device test with a long book's closure shape fails at 256 entries (404 needed) and passes with the new bound. That bound was not yet measured on the phone: the phone was in use.

**Measured, the next blocker:** the contiguous ready passages stopped at 37. The 38th is a punctuation-only utterance (`?` and a closing quote, cut off by Cast after an ellipsis) that Voice refuses. Preparation went on past it, but playback cannot. `voice-timing` found 138 such utterances in this book. The proposed fix, not done: never send text without a letter or digit to Voice, and treat it as a silent gap.

**1.5.4 on the phone, both parts** (owner: "yes"):
- **Conditions:** unlocked, screen on and charging, battery 59% → 61%, prime core averaging 2.5 GHz. The earlier runs were at the lock screen, not charging.
- **Run:** 53 recordings in 8 min 35 s, **9.7 s per recording**, against 27 s (1.5.3) and 22 s (hash cache only).
- **App grants:** **0.027 s** per call, down from 3.0 s.
- **App closures:** **0.012 s** per call.
- **The rest of the time per recording:**
  - `voice.synthesize` 3.9 s (40%);
  - `voice.prepare` 2.8 s (29%);
  - two Conductor `command_bounded`, 1.2 s each (25%);
  - `voice.timing` 0.9 s (9%).
- **Not like for like:** the screen and charging differ from the earlier runs. The per-call grant and closure cost (100 times lower) is the comparison that does not depend on CPU state.
- **Then preparation stopped:** at 8 min 35 s it reached the punctuation-only utterance and ended in `limit_exceeded: Empty or oversized utterance`. The test failed on that error, so its `preparation-rate.json` was not rewritten.
- **Errors otherwise:** no `revision_conflict` and no crash.
- **What this means:** the punctuation-only utterance does not just stop playback; it stops preparation of the book.

### Merged with the punctuation fix: app 1.5.6 on the phone (owner: "Yes merge them")

**The merge:**
- `integrate/long-book-1.5.1` was fast-forwarded to `fix/unspeakable-passages` (`ac4a70f`, app 1.5.6, by `app-listening-sessions`).
- That branch was cut from this branch's 1.5.4. It adds:
  - 1.5.5: the bounded-command retry, renumbered from `70f5253`;
  - 1.5.6: a passage with no letter or digit is left out with the line menu's "leave out" correction instead of being sent to Voice.
- Native libraries: Cast 1.5.2, Conductor 1.4.2, Document 1.5.0, Voice 1.1.1.
- 199 unit tests pass. Lint: 0 errors.

**Measured on the phone** (15 min, unlocked, screen on, charging):
- **No errors:** no `limit_exceeded`, `revision_conflict` or crash.
- **Passages left out:** two letterless passages were left out (`Left out passage …: it has no letter or digit to read`).
- **Slow:** only 8 recordings were made in 15 minutes. Contiguous ready passages stayed at 37.
- **Cause, measured:** each "leave out" is one Conductor `correct` command, and those two took **381 s and 424 s**. Every other command took 1.1–1.3 s, and synthesis took 3.6–5.1 s, as before.
- **In between:** between the two corrections, the worker prepared a passage every 9–10 s.

**Proposed, not measured:**
- On a long book, the Conductor's handling of a correction does work in proportion to the whole book. Conductor 1.4.2 decodes the reading tree for corrections and their text projection, but decoding alone should take seconds, not minutes, so something else is involved.
- With 138 letterless passages in this book, leaving each out this way would cost hours.
- Profiling one `correct` on the phone would show where the time goes.

### Where a "leave out" correction's 7 minutes go (owner: "Yes, profile it")

**Method:**
- The system `simpleperf` recorded the app's processes on the phone (app 1.5.6, Conductor 1.4.2 `9e6c826`, which ships with its symbol table) for 14.5 min during the opt-in preparation test. Frame-pointer call graphs, 200 Hz, 196,890 samples.
- The run reached one letterless passage. Its `correct` command took **420 s** (18:10:26 → 18:17:27) on thread 24987, which logged `Left out passage`.
- Every other Conductor command in the run took 0.9–1.4 s.

**Measured** (thread 24987, 51% of the app's samples, inclusive):

| | |
|---|---|
| `Conductor::command_bounded` → `authority::apply` | 84.5% |
| └ `authority::place`: placing the correction's anchor in the reading | **74.9%** |
| └ `serde_json` `Index::index_into` (`m["block_id"]`, `b["block_id"]`) | 33.5% |
| └ `memcmp` (comparing those ids) | 32.8% |
| └ `Value::eq` | 7.8% |

The rest of the thread's time was Voice work (14%, including `Store::verify_tree`, 5.8%) and Conductor verification (4%).

**Why** (`whisperbook-conductor` `src/authority.rs`, `place`):
- For every reading block (39,561 here) without a single direct source range, `place` scans the reading's whole `source_map` for that block's entries.
- For each entry it searches the raw book's blocks linearly for its `raw_block_id`.
- Most PDF blocks join several lines, so most blocks take that path: quadratic in the book's blocks.

**Proposed, not measured:**
- Index `source_map` by `block_id` and the raw blocks by `block_id` once per call, or start from the blocks whose source ranges can contain the anchor.
- That should bring a correction on this book down to seconds, and would help any correction on a long book, the reader's own included.

### Conductor 1.4.3: corrections in seconds (owner: "Yes, fix it")

**What changed:** Conductor `2230487` and `1438d37` (1.4.3, branch `fix/place-indexed`, worktree `wb-worktrees/conductor-place-indexed`, cut from main `9e6c826`).
- `place` builds a source-map index by block id, and a raw-block index by id, once per call, on first need.
- It keeps the source map's order and the first raw block of a duplicated id.
- Errors are raised where they were.
- New tests (`src/place_tests.rs`):
  - equivalence with a frozen copy of 1.4.2's `place` over direct, mapped, cross-join, quote-fallback, ambiguous and unplaced anchors and the error cases;
  - a 3,000-block book: 2.37 s before, 72 ms after (debug build).
- 296 tests pass.
- App 1.5.7 (`d4acd9f`) ships it, built with the app's toolchain (`2ed3c28b…`).

**Measured on the phone** (opt-in test `measureLeaveOutCorrectionOfExplicitLargeBook`, through the reader's correction path):
- a "leave out" took **3.0 s** and "read it too" **1.8 s**, both `attached`;
- with 1.4.2, the "leave out" corrections during preparation took 381–424 s, on other passages of the same book.

**15 minutes of preparation with 1.5.7:**
- 94 recordings, about 9.4 s each, with no error;
- no letterless passage was reached in that run.
