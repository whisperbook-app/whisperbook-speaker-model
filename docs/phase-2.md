# Phase 2: small and fast (started 2026-11-19)

Phase 2 of [HANDOFF.md](../HANDOFF.md): make the phase-1 model (the 150M ranker, run `v3`) small and fast enough for the owner's phone, check that it gives the same answers, and measure it there. **Decided (owner, 2026-11-19): the target is the phone's NPU** ("use the npu instead of the cpu for the model"). The CPU ONNX model stays as the baseline, and as the fallback for phones without an HTP. The owner said "Yes, start phase 2" on 2026-11-19. Each statement is marked **decided**, **proposed**, **measured** or **read** (with its date). Per-version entries go in [journal.md](journal.md).

## The margin against v3: decided (owner, 2026-11-19)

HANDOFF's check reads "accuracy within an agreed margin of the 150M model". The owner accepted the margin as proposed ("Yes, accept it", 2026-11-19): **items 1–5 are decided; item 6 stays open** until the first phone measurement. Item 6 was decided on 2026-11-19 ("Acceptable"), from fix 1's phone measurement.

1. **Same protocol as phase 1.**
   - The judge decided on 2026-11-19.
   - The threshold is set again for each model, by the same rule, on the validation novel only.
   - The system is rules first, then the model.
2. **Precision:** still at least **0.95** on Pride and Prejudice and on Dickens.
3. **Coverage:** at most **3 points** below v3:
   - Pride and Prejudice at least 0.287 (v3: 0.317);
   - Dickens at least 0.276 (v3: 0.306).

   Three points keeps about 80% of what v3 gained over the rules alone (Pride and Prejudice 0.146 → 0.317, Dickens 0.163 → 0.306).
4. **Cast-eval, 97 clean spans:** at least **45 right**, at 95% precision or better (v3: 50 right, 0 wrong; the phase-1 bar is more than 30).
5. **ONNX 8-bit against the PyTorch model it came from:**
   - the same named answer, or both "unknown", on at least **99%** of the test-novel lines, at the PyTorch model's threshold;
   - **read as written (owner, 2026-11-19, "Pooled, as written"):** pooled over the lines of the three test novels (Pride and Prejudice, Hard Times, Oliver Twist). Per-book figures and the harness book are reported as diagnostics, not gated. `compress/onnx_ranker.py agree` reports the pooled figure as "test novels pooled (item 5)";
   - items 2–4 met on its own.
6. **Speed and memory on the phone:** no target was proposed before the first measurement; the owner judges "acceptable" from seconds per line and peak memory. **Accepted (owner, 2026-11-19, "Acceptable")** for fix 1 as measured: 11.7 ms per line, 279 ms per scene, 0.38 GB peak per process, 1.9–2.6 GB less free memory on the phone.

## What is on this Mac (searched 2026-11-19)

| Needed for | Found | Not found |
|---|---|---|
| ONNX export and 8-bit quantisation | onnx 1.23.2, onnxruntime 1.32.0, onnxscript 0.7.2, onnx-ir 1.1.0, ml-dtypes 0.6.0, protobuf 7.36.2, flatbuffers 25.12.19, all in the uv cache. An offline install resolves without network. | optimum. It is not needed: `torch.onnx` and `onnxruntime.quantization` cover export and quantisation. |
| Smaller Ettin encoders | Ettin 150M only (`models/`, phase 1) | **Ettin 68M and 32M**: not in the Hugging Face cache or anywhere on disk (Spotlight and `find`) |
| The phone's runtime | The app ships ONNX Runtime **1.28.2** (`whisperbook-android/app/src/main/jniLibs/arm64-v8a/libonnxruntime.so`, 22.2 MB, SHA-256 `33847ad4…`, version string `VERS_1.28.2`), built for sherpa-onnx 1.13.8 | – |
| A native phone benchmark | NDK 27.1.12297006 and adb under `/opt/homebrew/share/android-commandlinetools`. ONNX Runtime C headers: a local source checkout at 1.32.0 (`../onnxruntime-android`). The C API keeps old versions, so a benchmark built with it asks for API version 28 and runs on the app's 1.28.2. | – |

## Files that would need the owner's approval (read 2026-11-19, nothing downloaded)

| # | Source, pinned revision | Files | Size | Licence |
|---|---|---|---|---|
| 1 | `huggingface.co/jhu-clsp/ettin-encoder-68m`, revision `ac19ae4bc510…` | `pytorch_model.bin` (273.9 MB, SHA-256 `97ef650cbe35…`), `config.json` (1.2 KB), `README.md` (40.1 KB, the model card kept for the licence record) | **274 MB** | MIT |
| 2 | `huggingface.co/jhu-clsp/ettin-encoder-32m`, revision `1b8ba06455dd…` | `pytorch_model.bin` (128.3 MB, SHA-256 `f1e9d0b3bd5f…`), `config.json` (1.2 KB), `README.md` (40.3 KB) | **128 MB** | MIT |

The tokenizer files of both are the same size as the 150M model's (`tokenizer.json`, 2,132,967 bytes; same vocabulary of 50,368). **Proposed:** reuse the 150M copy after comparing SHA-256s, and download the tokenizer only if they differ.

## The phone (read 2026-11-19 from `zimage-phone/results/device-nothing3.json`)

The owner's phone is a Nothing Phone (3) (model A024), with:
- SoC SM8735 (Snapdragon 8s Gen 4), and an NPU with HTP arch **v73**;
- Android 17 and 15 GB of RAM;
- the vendor's QNN HTP libraries in `/vendor`.

The owner's `zimage-phone` project records that this SoC has FP16 disabled on the HTP, so the HTP works in fixed point only.

## The HTP route: built and run on the phone

**QNN direct, as `zimage-phone` runs a transformer on this phone.** Its notes and code were read on 2026-11-19, and nothing in that repository was written to.

| Step | Choice | Why |
|---|---|---|
| Runtime | QNN's HTP backend, dlopened in-process from the SDK's `libQnnHtp.so`, loading a context binary per shape | The app's ONNX Runtime 1.28.2 is a CPU-only build (sherpa-onnx's). ONNX Runtime's QNN execution provider would need a new ORT build or a downloaded AAR. QNN direct needs neither, and it is proven on this phone: zimage's in-process runner took 36 ms per `graphExecute`, against 103 ms through `qnn-net-run`, with bit-identical outputs. |
| SDK version | **QAIRT 2.44.0.260225** first; 2.52.0.261104 if 2.44 miscompiles | 2.44 is the version zimage proved end to end on this phone; the converter and the phone runtime must match. On v73, zimage found a 2.44 miscompile in a broadcast Mul followed by a residual Add: an input-independent 39.5% of outputs were stuck at 0. This encoder has residual adds, so the HTP's output is checked against the Mac before any timing counts. 2.52 is installed and untested. |
| Host tools | QAIRT's x86-64 Linux tools in Docker (`--platform linux/amd64`), with the SDK mounted read-only, using the local image `zimage-qairt:2.44` (ID `13a24b890006`) as it is | QAIRT ships no macOS tools. That image already exists here, and building a new one would download Python packages. |
| What runs on the HTP | **Revised after measuring (below):** each layer's attention branch and MLP branch, as separate graphs. The **residual stream stays on the CPU in fp32**, together with the layer norms' inputs, the embedding lookup, the final norm, the pooling and the heads. The first plan, the whole encoder in one graph, loses too many answers. | Ettin's massive activations (up to ±37,000 on 6 channels) make a 16-bit residual stream too coarse (see "HTP measurements"). zimage-phone also kept its residual stream on the CPU. |
| Shapes | Static buckets of **1,024, 1,536 and 2,048** tokens, padded with `[PAD]` | Measured over the scenes: median 1,094–1,145 tokens, 90th percentile 1,327–1,371. 10 of 2,657 scenes are over 2,048 and are truncated, as in training. |
| Padding mask | An input of additive bias per key: 0 for real tokens, **−40 for padding**. The local-window mask (±64 tokens on the local layers) is a constant per bucket. | A finite −40 instead of −∞ removes padding from the softmax (e^−40 ≈ 4e−18) while keeping the 16-bit range of the attention scores narrow. |
| Quantisation | **W8A16:** weights 8-bit per channel, activations 16-bit, bias 32-bit, with `qairt-quantizer` (`--weights_bitwidth 8 --act_bitwidth 16 --bias_bitwidth 32 --use_per_channel_quantization`). Calibrated on **training and validation scenes only**. | Dynamic int8 does not run on the HTP. 16-bit activations are what zimage shipped. |
| QuantSim on the Mac | ONNX Runtime's static QDQ model, calibrated the same way (int8 per-channel weights, uint16 activations), run through the agreement check and the phase-1 check | A Mac-side stand-in for the HTP's arithmetic. The HTP's own output is then compared with it on the phone. |
| Phone runs | `adb -s <serial>` only. QAIRT libraries and binaries go to `/data/local/tmp` only and are never committed. | The owner's rules |

**What was unknown, now measured (2026-11-19):**
- QAIRT 2.44 converts every op: the rotary embeddings, the exact-erf GELU, the bias-free LayerNorm and the embedding Gather.
- Full 2,048² attention takes 22 ms per layer on the HTP, but its spill-fill memory is too large for all three buckets to be loaded at once (see "v3 on the phone's HTP").
- W8A16 on the phone moves the answers as much as the simulation did: 98.6–99.2% the same answers as v3.

## HTP measurements on the Mac (2026-11-19)

**Measured on the Mac**, before the phone. Details are in the journal's entry "v3 on the HTP, W8A16".

- **The static encoder is exact in fp32.** The three buckets, with the −40 padding bias, give v3's answers on every line.
- **QAIRT 2.44 converts the 1,024-token encoder** for v73, with no unsupported op: a 198.5 MB W8A16 context binary.
- **The whole encoder at W8A16 loses answers** (ONNX Runtime QDQ simulation):
  - 97.2–98.4% the same answers as v3, against the 99% the margin requires;
  - cast-eval 43 right, against 45.
- **The cause is Ettin 150M's massive activations.**
  - Layers 7, 11 and 15 write up to ±37,000 into the residual stream, on channels 256, 289, 239, 108, 45 and 147, at tokens such as "." and "the".
  - At 16 bits that stream's step is 0.9. Rounding it alone costs 2.3 points of agreement.
- **The residual stream kept on the CPU** (torch simulation, W8A16 branches, massive channels split) gives:
  - Pride and Prejudice 0.984 / 0.315;
  - Dickens 0.985 / 0.306;
  - cast-eval 50 right, 0 wrong.

  That meets items 2–4 of the margin. Agreement is 98.9% on Pride and Prejudice, 98.7% on Hard Times, 99.2% on Oliver Twist and 98.9% on the harness book: **0.1–0.3 points short of item 5's 99%**.
- **The remaining gap is mostly the 8-bit weights.** Int8 weights alone, with fp32 activations, give 98.5–99.6%.

## v3 on the phone's HTP (measured 2026-11-19)

**Decided (owner, 2026-11-19):** "Yes, go to the phone", with the residual stream on the CPU. Details are in the journal's entry "v3 on the phone's HTP".

**What runs** (`compress/htp_branches.py`, `compress/qnn/convert_branches.sh`, `bench/htp/`):
- **On the HTP:** each layer's attention branch and MLP branch as separate graphs, 44 per bucket.
  - W8A16 by qairt-quantizer, each graph calibrated on its own fp32 inputs from 48 training and validation scenes per bucket.
  - Inputs and outputs are uint16.
  - Context binaries: 127 MB (1,024), 147 MB (1,536), and four parts of 34–41 MB (2,048).
- **On the CPU, fp32:** the embedding lookup, the norms and the residual adds (NEON, one thread), and `heads.onnx` on the app's ONNX Runtime 1.28.2.
- **The runner:** QNN called in-process (`libQnnHtp.so` from QAIRT 2.44), with shared rpcmem buffers and zimage-phone's burst power vote.
- **The phone:** Nothing Phone (3), SM8735, Android 17, over wireless adb with `-s <serial>`. Files go to `/data/local/tmp/wb-ranker-htp` only.
- **The scenes:** all 757 of the check (18,134 lines), run in two processes. The three buckets do not fit in the HTP at once (see "Limits").

**Accuracy, measured.** The phone matches the simulation, not v3:

| Same answers as v3 at 0.977 | Validation | Pride and Prejudice | Hard Times | Oliver Twist | Harness book |
|---|---|---|---|---|---|
| Phone (HTP) | 98.2% | 98.9% | 98.6% | **99.2%** | 98.9% |
| Simulation (torch, Mac) | 98.4% | 98.9% | 98.7% | 99.2% | 98.9% |
| Phone against the simulation | 98.6% | 98.8% | 98.9% | 99.3% | 99.2% |

**The margin, under the protocol.** The threshold is set again on The Age of Innocence, and it moves from 0.977 to **0.982**:

| Item | Phone | Bar | |
|---|---|---|---|
| 2. Precision | Pride and Prejudice 0.987, Dickens 0.985 | ≥ 0.95 | passes |
| 3. Coverage | Pride and Prejudice 0.294, Dickens 0.291 | ≥ 0.287 and ≥ 0.276 | passes |
| 4. Cast-eval, 97 spans | **41** right, 0 wrong | ≥ 45 | **fails** |
| 5. Same answers as v3 | 98.6–99.2% | ≥ 99% on each test set | **fails** on Pride and Prejudice, Hard Times and the harness book |

**Why item 4 fails (measured).**
- At 0.977, the phone's open-line precision on The Age of Innocence is **0.949**, just under 0.95, so the threshold steps up to 0.982.
- At 0.982, cast-eval drops to 41. v3 itself would get 42 at that threshold, and the simulation 43.
- At 0.977 (a diagnostic, not the protocol), the phone gives:
  - Pride and Prejudice 0.985 / 0.315;
  - Dickens 0.985 / 0.307;
  - cast-eval 49 right, 0 wrong.

**Speed, measured (item 6).** Milliseconds per scene, with one CPU thread and the burst vote:

| Bucket | Scenes | Per scene | HTP attention | HTP MLP | CPU norms and quantising | Heads |
|---|---|---|---|---|---|---|
| 1,024 | 219 | 173 | 114 | 21 | 20 | 17 |
| 1,536 | 522 | 324 | 233 | 28 | 32 | 30 |
| 2,048 | 16 | 888 | 485 | 42 | 310 | 49 |
| All | 757 | **292** (12.2 ms per line) | | | | |

- **Attention takes 70% of the time.** Calls take 5.2 ms at 1,024 tokens, 10.6 ms at 1,536 and 22 ms at 2,048. MLP calls take 1.0–1.9 ms.
- **The per-call overhead is 0.18 ms** (QNN profiling, 2,640 calls): 4.93 ms of wall time per call against 4.75 ms on the HTP. That is 8 ms per scene over 44 calls, about 3%.
- **The CPU part depends on the CPU's clock.** At 2,048 tokens, the attention calls outlast QNN's 10 ms polling window, so the thread sleeps and the core slows down. The CPU part goes from about 30 ms to 310 ms.
  - With four spinning threads, which keep the cores busy, the 2,048 bucket takes 609 ms per scene, and the whole check 11.8 ms per line.
  - An app could ask for a fast clock through Android's performance hints. A shell binary cannot set a utilisation clamp ("Operation not permitted").
- **Loading the contexts takes 1.1 s** for 1,024 and 1,536 together, and 0.95 s for 2,048.

**Memory, measured (item 6):**

| Process | VmHWM | Fall in MemAvailable after loading | At the end |
|---|---|---|---|
| Buckets 1,024 and 1,536 | 367 MB | 2.2 GB | 2.6 GB |
| Bucket 2,048 | 304 MB | 1.7 GB | 1.9 GB |

MemAvailable is system-wide, so it includes the HTP's mappings, and it is noisy. VmHWM covers the CPU side only.

**Limits found on the phone:**
- **The three buckets do not fit in the HTP at once.** QNN maps each context into an HTP process and reserves room for every graph's own spill-fill buffer, even when the runner shares one.
  - The 2,048 bucket in one binary was estimated at 4.04 GB and did not load.
  - Split in four parts, it loads alone but not next to the other two buckets.
  - The 2,048 bucket's spill-fill comes from its 12 × 2,048 × 2,048 attention scores: up to 121 MB per graph.
- **Sharing one spill-fill buffer across all graphs** (a QNN context group) halves the 1,536 bucket's memory, from 2.6 GB to 1.3 GB. The answers are identical.
- **The local layers compute full attention.** In 14 of the 22 layers, the T × T score matrix is computed although only ±64 tokens are used.
- **QAIRT 2.44's known miscompile** (a broadcast Mul then a residual Add) did not show. Layer by layer on one scene, the phone is 1–3% off fp32 in layers 0–6. The larger gaps from layer 7 on also appear when only the weights are rounded to 8 bits in torch. For example, at layer 15, channel 289: fp32 −19,335, torch with int8 weights −11,917, the phone −9,424.

**The three fixes for agreement, in cost order (proposed, none applied):**
1. **qairt-quantizer's options.**
   - What: other calibration methods (percentile, SQNR), calibrating each bucket on all three buckets' scenes as the simulation did, or more calibration scenes.
   - Cost: about 15 minutes of conversion per bucket on the Mac, then 4 minutes on the phone.
   - It may not help much: the phone already matches the simulation, so the loss comes mostly from the 8-bit weights, not from the activation encodings.
2. **16-bit weights on the most sensitive matmuls**, such as the MLPs of layers 7, 11 and 15, where int8 weights halve a massive value.
   - Unknown: whether the v73 HTP runs 16-bit-weight matmuls, and at what speed.
   - Cost: about a day.
3. **A W8A16-aware fine-tune of v3**: train with the 8-bit rounding simulated, with v3's own outputs as targets, then export, convert and check again.
   - Cost: the most, about days.

**Fix 1, tried (owner, 2026-11-19, "Yes, try fix 1"; measured).** Details are in the journal's entry "Fix 1".
- **On the Mac:** all five weight calibrations and all five activation calibrations, using the quantiser's own dumped encodings in torch.
  - The weight methods barely differ (relative weight error 6.99–7.02e-5); entropy is 18 times worse.
  - Every activation method that clips (percentile, mse, sqnr) loses 2–18 points, because it cuts the massive activations. Entropy gives min-max's ranges.
- **On the phone:** percentile weights with min-max activations, the only candidate not worse than min-max.
  - The threshold moves to 0.974.
  - Items 2–4 pass: Pride and Prejudice 0.986 / 0.324, Dickens 0.985 / 0.314, cast-eval 52 / 0.
  - **Item 5 still fails:** 98.95% (Pride and Prejudice), 98.96% (Hard Times), 98.77% (harness), against 99%.
- **Item 4 passes on a knife edge:** 781 right of 821 named at 0.974 on The Age of Innocence, two lines above failing.
- AIMET (`--use_aimet_quantizer`) was not tried: it is not in the local image, and installing it would be a download.

**Fix 2, its ceiling checked first (owner, 2026-11-19; measured).** Details are in the journal's entry "Fix 2, checked first".
- **The ceiling misses 99% on Pride and Prejudice.** With exact weights and 16-bit activations, the simulation gives 98.82 / 98.92 / 99.16 / 99.47 / 99.05% (validation, Pride and Prejudice, Hard Times, Oliver Twist, harness). So no choice of 16-bit layers passes item 5.
- **The simulation is confirmed on the phone:** with every graph's weights at 16 bits, the 1,024-token scenes agree on 99.24% of lines, the same as the simulation.
- **QAIRT 2.44 and the v73 HTP run 16-bit weights,** at 1.6 times the time (277 against 173 ms per 1,024-token scene) and twice the context size.
- **The remaining disagreement is in the 16-bit activations.** Fix 3 is the remaining fix.

**Activation diagnosis, on non-test novels (owner, 2026-11-19; measured on the Mac).** Details are in the journal's entry "Activation diagnosis on non-test novels".
- **Scenes:** The Age of Innocence and every ninth training scene, without the calibration scenes: 7,399 lines. An earlier run on two test novels (`diagnose-activations-kinds.json`) is superseded; its choice holds.
- **The GeGLU product `g` (Wo's input) costs the most:** alone at 16 bits it makes 64 of the 67 differences. Nearly all of it is in layers 7, 11 and 15, whose `g` has a few massive channels.
- **Giving those channels their own 16-bit range (the `g` split) recovers it:** with exact weights, 99.09% goes to 99.70%. With fix 1's percentile weights, 98.65% goes to 99.12%.
- **Fix 1's percentile weights stay ahead of min-max** on non-test novels in every setting (by 0.19–0.34 points).
- **Proposed (a design change, the owner's call):** the `g` split on the phone, with percentile weights. Unknown until measured on the phone.

**The g split on the phone (owner, 2026-11-19, "Yes, g split on phone"; measured).** Details are in the journal's entry "The g split on the phone".
- **The margin is not met:** the threshold lands at 0.981, and item 4 fails (40 right). Item 5 fails on Pride and Prejudice (98.69%) and the harness book (98.77%). Items 2–3 pass.
- **It is closer to v3 without a threshold:** the same top name on 97.8–98.8% of lines against 97.0–97.9% for fix 1. But it is not closer at 0.977.
- **Every remaining disagreement, in fix 1 and here, is a named-or-unknown crossing at the threshold.** The phone never names a different speaker from v3. In v3, 1.3% of Pride and Prejudice's lines sit within ±0.002 of 0.977.
- **Speed and memory are unchanged:** 11.6 ms per line.
- **Fix 1 stays the recipe.** The next step is the owner's.

**Item 5, revisited (owner, 2026-11-19; proposed, not decided).** Details are in the journal's entry "Item 5 of the margin, revisited"; the numbers are in `eval/results/item5-revisit.json`.
- **No build ever names a different speaker from v3**, CPU int8 included. Every disagreement is a named-or-unknown crossing at 0.977. The crossing rate still ranks the builds: int8 95.97%, fix 1 99.04%, exact-weights ceiling 99.23% (pooled over the three test novels).
- **Moving v3's own threshold** within the range the validation rule cannot tell apart (0.974–0.981) changes 0.9–1.3% of its answers: as many as the phone's crossings.
- **Item 5 as written** pools "the test-novel lines". I judged it per book and counted the harness book, whose 733 lines give a standard error of 0.37 points.
- **Decided (owner, 2026-11-19, "Pooled, as written"):** item 5 is read pooled over the three test novels. **Fix 1 meets items 1–5**, with items 4 and 5 both passing by less than their noise.

**Proposed for speed and memory (separate from agreement):** banded attention in the 14 local layers, scoring each query only against its ±64 neighbours. It would cut most of the attention time and spill-fill memory, and might let all three buckets fit at once. Unknown until measured.

**Unknown:**
- energy and battery use;
- heat over a whole book;
- speed inside the app, with performance hints;
- whether QAIRT 2.52 does better.

## CPU baseline: v3 as ONNX (measured 2026-11-19)

`compress/onnx_ranker.py` exports v3 as one ONNX graph, opset 18, readable by the app's ONNX Runtime 1.28.2.

| | Size | Same answers as PyTorch v3 (at 0.977) | Pride and Prejudice: precision / coverage | Dickens: precision / coverage | Cast-eval, 97 spans | Mac CPU, 4 threads |
|---|---|---|---|---|---|---|
| fp32 | 603 MB | **100%** on every book | 0.986 / 0.317 | 0.985 / 0.306 | 50 / 0 | 14–26 ms per line |
| int8, dynamic | 151 MB | 93.2–97.1% (top name 90–93%) | 0.980 / **0.266** | 0.988 / **0.270** | **42** / 0 | 13–24 ms per line |

- **The export is exact.** fp32 ONNX gives PyTorch's answers on every line.
- **Dynamic int8 fails the margin:**
  - 95.5% agreement on Pride and Prejudice and 94.9% on Hard Times, where 99% is needed;
  - coverage 2.1 and 0.6 points under the floors;
  - 42 right on cast-eval, where 45 are needed.

  It is barely faster than fp32 on the Mac. Per the owner's choice of the NPU, no more work goes into CPU speed.
- **The phone benchmark** (`bench/`) is built for arm64 Android with NDK 27.1, against the app's own `libonnxruntime.so`. It was checked on the Mac against ONNX Runtime 1.32 through the same C API 28: it gives the same logit sums as Python on 12 scenes. **Not run on the phone.**

## Routes for a smaller model: on hold

The Ettin 32M and 68M downloads are on hold. If v3 at 150M is fast enough on the HTP, they may not be needed. Read from the models' `config.json` files on 2026-11-19, cost per token scales roughly with layers × width²:

| Student | Layers × width | Cost per token vs 150M | Parameters | Needs a download |
|---|---|---|---|---|
| Ettin 150M (v3) | 22 × 768 | 1× | 150M | no |
| 150M cut to 11 layers, distilled from v3 | 11 × 768 | about 1/2 | about 94M (the embeddings alone are 38.7M) | no |
| Ettin 68M, fine-tuned and distilled from v3 | 19 × 512 | about 1/2.6 | 68M | yes, 274 MB |
| Ettin 32M, fine-tuned and distilled from v3 | 10 × 384 | about 1/8.8 | 32M | yes, 128 MB |

If they are needed, the proposed order is still 32M, then 68M, with the cut-down 150M as the fallback. Pretrained small encoders save far more compute than a 150M cut to half its layers.

## Status

- **Phase 2's check is met (2026-11-19)** by fix 1 on the HTP: items 1–5 at its own threshold (items 4 and 5 by less than their noise), and item 6 accepted by the owner.
- **Margin:** items 1–6 decided (owner, 2026-11-19).
- **Target:** the HTP (owner, 2026-11-19).
- **CPU int8:** measured; fails the margin. It is kept as the baseline.
- **HTP, branch design on the phone (measured 2026-11-19):**
  - items 2 and 3 pass;
  - **items 4 and 5 fail:** cast-eval 41 against 45 after the threshold moves to 0.982, and 98.6–99.2% agreement against 99%;
  - 292 ms per scene, 12.2 ms per line, about 2.2–2.6 GB per process;
  - **fix 1 tried (2026-11-19):** with percentile weights, items 2–4 pass at the phone's own threshold of 0.974, and item 5 still fails (98.77–98.96% on three test sets);
  - **fix 2 checked (2026-11-19):** its simulated ceiling, confirmed on the phone, is 98.92% on Pride and Prejudice, so it cannot pass item 5;
  - **activations diagnosed on non-test novels (2026-11-19):** `g` in layers 7, 11 and 15 costs the most; splitting its massive channels gives 99.12% in simulation with percentile weights. The owner approved putting it on the phone;
  - **g split on the phone (2026-11-19):** it fails items 4 (40 right at threshold 0.981) and 5 (Pride and Prejudice 98.69%, harness 98.77%). Every remaining disagreement is a named-or-unknown crossing at 0.977, never a different name. Fix 1 stays the recipe;
  - **item 5 read as written (owner, 2026-11-19):** pooled over the three test novels. **Fix 1 (percentile weights, no g split) meets items 1–5:** item 5 at 99.04% (6 lines of 14,528 above the bar) and item 4 at 52 right (two validation lines above failing). Both pass by less than their noise;
  - fix 3 is not needed for the margin;
  - item 6 (speed and memory: 11.7 ms per line, 279 ms per scene, 0.38 GB peak per process, 1.9–2.6 GB less free memory on the phone): **accepted by the owner** (2026-11-19).
- **Downloads 1–2:** on hold.
