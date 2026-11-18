# Phase 2: small and fast (started 2026-11-19)

Phase 2 of [HANDOFF.md](../HANDOFF.md): make the phase-1 model (the 150M ranker, run `v3`) small and fast enough for the owner's phone, check that it gives the same answers, and measure it there. **Decided (owner, 2026-11-19): the target is the phone's NPU** ("use the npu instead of the cpu for the model"). The CPU ONNX model stays as the baseline, and as the fallback for phones without an HTP. The owner said "Yes, start phase 2" on 2026-11-19. Each statement is marked **decided**, **proposed**, **measured** or **read** (with its date). Per-version entries go in [journal.md](journal.md).

## The margin against v3: decided (owner, 2026-11-19)

HANDOFF's check reads "accuracy within an agreed margin of the 150M model". The owner accepted the margin as proposed ("Yes, accept it", 2026-11-19): **items 1–5 are decided; item 6 stays open** until the first phone measurement.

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
   - items 2–4 met on its own.
6. **Speed and memory on the phone (open):** no target is proposed until the first measurement. The owner judges "acceptable" from seconds per line and peak memory.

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

## The HTP route: proposed

**QNN direct, as `zimage-phone` runs a transformer on this phone.** Its notes and code were read on 2026-11-19, and nothing in that repository was written to.

| Step | Choice | Why |
|---|---|---|
| Runtime | QNN's HTP backend, dlopened in-process from the SDK's `libQnnHtp.so`, loading a context binary per shape | The app's ONNX Runtime 1.28.2 is a CPU-only build (sherpa-onnx's). ONNX Runtime's QNN execution provider would need a new ORT build or a downloaded AAR. QNN direct needs neither, and it is proven on this phone: zimage's in-process runner took 36 ms per `graphExecute`, against 103 ms through `qnn-net-run`, with bit-identical outputs. |
| SDK version | **QAIRT 2.44.0.260225** first; 2.52.0.261104 if 2.44 miscompiles | 2.44 is the version zimage proved end to end on this phone; the converter and the phone runtime must match. On v73, zimage found a 2.44 miscompile in a broadcast Mul followed by a residual Add: an input-independent 39.5% of outputs were stuck at 0. This encoder has residual adds, so the HTP's output is checked against the Mac before any timing counts. 2.52 is installed and untested. |
| Host tools | QAIRT's x86-64 Linux tools in Docker (`--platform linux/amd64`), with the SDK mounted read-only, using the local image `zimage-qairt:2.44` (ID `13a24b890006`) as it is | QAIRT ships no macOS tools. That image already exists here, and building a new one would download Python packages. |
| What runs on the HTP | **The encoder only:** token embeddings, 22 layers, final norm. Out: the hidden states, as uint16. | The pooling and the pair and "no one" heads are small, and stay on the CPU in fp32. zimage likewise kept its sensitive parts on the CPU. |
| Shapes | Static buckets of **1,024, 1,536 and 2,048** tokens, padded with `[PAD]` | Measured over the scenes: median 1,094–1,145 tokens, 90th percentile 1,327–1,371. 10 of 2,657 scenes are over 2,048 and are truncated, as in training. |
| Padding mask | An input of additive bias per key: 0 for real tokens, **−40 for padding**. The local-window mask (±64 tokens on the local layers) is a constant per bucket. | A finite −40 instead of −∞ removes padding from the softmax (e^−40 ≈ 4e−18) while keeping the 16-bit range of the attention scores narrow. |
| Quantisation | **W8A16:** weights 8-bit per channel, activations 16-bit, bias 32-bit, with `qairt-quantizer` (`--weights_bitwidth 8 --act_bitwidth 16 --bias_bitwidth 32 --use_per_channel_quantization`). Calibrated on **training and validation scenes only**. | Dynamic int8 does not run on the HTP. 16-bit activations are what zimage shipped. |
| QuantSim on the Mac | ONNX Runtime's static QDQ model, calibrated the same way (int8 per-channel weights, uint16 activations), run through the agreement check and the phase-1 check | A Mac-side stand-in for the HTP's arithmetic. The HTP's own output is then compared with it on the phone. |
| Phone runs | `adb -s <serial>` only. QAIRT libraries and binaries go to `/data/local/tmp` only and are never committed. | The owner's rules |

**Unknown until tried:**
- whether QAIRT converts Ettin's rotary embeddings, its exact-erf GELU in the GeGLU, its bias-free LayerNorm and the embedding Gather;
- the HTP's time for full 2,048² attention per head on 22 layers;
- how far W8A16 moves the answers.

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

- **Margin:** items 1–5 decided (owner, 2026-11-19); item 6 open until the phone is measured.
- **Target:** the HTP (owner, 2026-11-19).
- **CPU int8:** measured; fails the margin. It is kept as the baseline.
- **Downloads 1–2:** on hold.
- **Next:**
  1. the encoder exported at static shapes with the bias mask, checked against PyTorch in fp32;
  2. W8A16 QuantSim on the Mac;
  3. conversion with QAIRT 2.44;
  4. the HTP runner for the phone, prepared but not run.
