# Cross-vendor GPU spike: LiteRT and MNN (2026-11-25)

**The question.** Cast's GPU path (`docs/phase-3.md`, "The GPU path in Cast") runs v3's encoder on Qualcomm's Adreno through QNN. Phones with a Tensor, Exynos or MediaTek chip (Mali, Xclipse or PowerVR GPUs) get only the CPU path. Can one published model file cover those GPUs through LiteRT (GPU accelerator: OpenCL, OpenGL) or MNN (OpenCL, Vulkan)? A Benchmark feature (rune-whisperbook, `design/benchmark`) will collect "faster model" requests from such phones; this spike decides whether a cross-vendor pack is worth building.

**Scope.** The conversions and every MNN result ran on the Mac (Apple M5). LiteRT also ran on the owner's phone (Nothing Phone (3), SM8735, Adreno; owner: "Yes, run it", 2026-11-25), which shows Android's OpenCL accelerator but not a Mali, Xclipse or PowerVR GPU. MNN's phone run is prepared, not run. Each statement is marked **measured**, **proposed** or **unknown**.

**Inputs and scoring** are the GPU route's own (`docs/phase-3.md`, "The GPU route"):
- The graph is Cast's GPU pack graph: v3's static encoder per bucket (1,024 / 1,536 / 2,048 tokens), without its final norm, so it outputs the residual stream that the heads take (`bench/gpu/gpu.py residual`).
- The scenes are phase 2's 757 check scenes (`work/gpu/in/`).
- Hidden states go through v3's heads in fp32 (`bench/gpu/gpu.py collect --residual`).
- Answers are compared with the CPU path at 0.977 (`compress/onnx_ranker.py agree`; item 5 of phase 2's margin is the test novels pooled), then judged by `eval/phase1_check.py`.

## Verdict

| | **LiteRT 2.3.0** | **MNN 3.6.1** | **ONNX Runtime NNAPI** (the app's ORT 1.28.2) |
|---|---|---|---|
| Converts | **Yes** (measured). LiteRT Torch, from PyTorch, in seconds | **Yes** (measured). `MNNConvert -f ONNX` from Cast's ONNX, in seconds | Needs no conversion: it reads the same ONNX file |
| GPU op coverage | **Every op on the Mac's GPU** (LiteRT's Metal accelerator; Android uses its OpenCL/OpenGL one, `libLiteRtClGlAccelerator.so`), after two graph changes (measured). **On the phone's Adreno, OpenCL took 1,742 of 1,742 nodes in one partition** (measured). Mali, Xclipse: unknown | **Every op has an OpenCL creator**, and every op but one shape op has a Vulkan one (read from the source, not run). Its GPU on a phone: unknown | **No:** NNAPI has no LayerNormalization (44 nodes) and no Erf (22), so every layer splits between NNAPI and the CPU (ORT's docs) |
| Answers vs the CPU path | **Phone GPU, fp16 storage with fp32 accumulation: 99.89% pooled, threshold 0.977, cast-eval 49 right: items 2–5 pass.** Phone GPU, fp16: 99.46%, but the threshold moves to 0.981 and cast-eval gets 41 right (bar 45): item 4 fails. Mac GPU fp16: 99.51% pooled (bar 99%), threshold 0.979, cast-eval 45 right (bar 45). GPU fp32: 100%. CPU, fp16 weights: 99.97% | CPU, fp16 weights, fp32 compute: **99.96%**. CPU, fp16 compute (a stand-in for the GPU's fp16): **99.86%**. Both at threshold 0.977, cast-eval 51 right | not measured |
| Speed on the phone (encoder, per scene, 1,024 / 1,536 / 2,048) | fp16 with fp32 accumulation: 312 / 562 / 758 ms; fp16: 196 / 342 / 518 ms. QNN's GPU path: 302 / 548 / 898 ms; the NPU: 159 / 287 / 570 ms | not run | not run |
| Pack | one 630 MB file (fp32, three signatures sharing the weights) | three files of 301–308 MB (fp16 weights) | the CPU pack's ONNX |
| Runtime in the app | `libLiteRt.so` 5.6 MB, `libLiteRtClGlAccelerator.so` 3.3 MB, `liblitert_jni.so` 0.5 MB; Apache-2.0 (Maven POMs) | `libMNN.so` 6.3 MB with OpenCL and Vulkan; Apache-2.0 (source `LICENSE.txt`) | already shipped |

**Proposed reading:**
- **LiteRT works on an Android GPU.** Android's OpenCL accelerator took every node of the encoder on the owner's Adreno. With fp16 storage and fp32 accumulation it keeps the CPU path's answers and threshold, and items 2–5 of phase 2's margin pass, at about the QNN GPU path's speed. That is one published, permissive file and runtime, no Qualcomm library.
- **Plain fp16 is faster but not good enough:** 1.5–1.7 times faster than the QNN GPU path, but the threshold moves and item 4 fails, as on the NPU's first builds.
- **What is still open is the other vendors.** ML Drift compiles its own kernels per GPU, and fp16 numerics differ between GPU families. Whether a Mali or Xclipse GPU takes every node and keeps the answers is unknown until one is measured.
- **MNN is the fallback, if LiteRT fails on another vendor's GPU.** It converts and has the creators, but nothing shows its GPU behaviour yet: pymnn on macOS has no OpenCL, and its Metal backend failed to compile a shader. Only the phone run can show it. On the Mac's CPU its fp16 compute keeps the answers (99.86%) without the LayerNorm rewrite, because MNN fuses LayerNorm into one op; whether its OpenCL kernels do the same is unknown.
- **NNAPI is not a route:** our graph's LayerNorm and GELU are not NNAPI ops, and Android 15 deprecates NNAPI (Android's documentation; not checked here).
- **A non-Qualcomm phone settles the question** for both runtimes. The owner's phone is Adreno, so it shows that the graph runs whole on Android's OpenCL, but not Mali's or Xclipse's numbers.

## LiteRT

**Conversion (measured).** `bench/xgpu/litert.py`.
- LiteRT Torch 0.10.0 converts the encoder in 5–7 s per bucket. The fp32 files are 601–614 MB; with fp16 weights they are 303–316 MB.
- The LiteRT venv (zimage-phone's, reused: nothing was downloaded) has transformers 5, whose ModernBERT differs from the transformers 4 that v3 was trained with. So `dump` saves the reference StaticEncoder's tensors from this repository's venv, and `export` rebuilds the same arithmetic in plain torch.
- Against the fp32 ONNX reference on each bucket's first scene, the plain torch module differs by at most 0.45–1.98 where the hidden states reach 35,000–37,500; the `.tflite` on the CPU differs by 0.19–1.94.
- **One file:** `pack` writes the three buckets as signatures of one `.tflite` that share the weights: 630 MB at fp32, against 1.8 GB as three files. It runs whole on the Mac's GPU with the same speed and numbers.

**Two graph changes were needed for the GPU (measured, LiteRT 2.3.0's Metal accelerator).**
1. **Rank-5 SLICE.** Splitting q, k and v from a `[1, T, 3, 12, 64]` view gives SLICE on rank 5, which the accelerator refuses ("Slicing is unsupported for input with rank > 4"). It then ran 65 of 1,678 ops on the GPU. Splitting on the last axis of `[1, T, 2304]` instead is the same arithmetic, and every tensor is now rank 4 or less.
2. **fp16 overflow in LayerNorm.** With every op on the GPU, fp32 compute matched the fp32 ONNX (relative error per token at most 5.9e-5), but fp16 compute gave garbage: a median relative error per token of 0.997.
   - The converter decomposes LayerNorm into MEAN, SQUARED_DIFFERENCE and RSQRT. Ettin's residual stream reaches about 37,000 (phase 2's massive activations), and its square overflows fp16 (max 65,504).
   - **The fix, variant `lnsafe`:** each LayerNorm first divides the token by its own max |x| (at least 1). LayerNorm does not change under that scale, except that eps becomes eps / s², so the arithmetic is the same in real numbers.
   - With it, the median error per token falls to 0.024 (max 0.64). Per-layer taps show no further overflow: the residual stream carries 1–4% relative error, the usual cost of fp16.

**What the GPU accelerator refuses (measured, Metal):**
- **fp16 weights.** The fp16-weight file's 89 DEQUANTIZE ops and its EMBEDDING_LOOKUP (whose table is then a dequantized tensor) are not accelerated, so the GPU files are fp32 (the accelerator computes in fp16 anyway). Whether Android's OpenCL accelerator takes fp16 weights is unknown; the phone script can run `fp16w`.
- **The analyzer is not enough:** LiteRT's model analyzer, with its GPU compatibility check, passed every file, the rank-5 one included.

**Answers on the 757 check scenes (measured, Mac):**

| Run | Agreement with the CPU path (test novels pooled) | Largest probability difference | Threshold | Precision / coverage (P&P, Hard Times, Oliver Twist) | cast-eval 6 + 9 | Encoder time per scene (1,024 / 1,536 / 2,048) |
|---|---|---|---|---|---|---|
| GPU (Metal) fp16, `lnsafe` | **99.51%** | 0.27 | 0.979 | 0.985/0.306, 0.990/0.333, 0.988/0.279 | 45 right, 0 wrong | 103 / 198 / 300 ms |
| GPU (Metal) fp32 | 100.00% | 0.0001 | 0.977 | the CPU path's | 50 right, 0 wrong | 155 / 281 / 405 ms |
| CPU (XNNPACK, 4 threads), fp16 weights | 99.97% | 0.023 | 0.977 | the CPU path's | 50 right, 0 wrong | 331 / 600 / 882 ms |
| *For reference:* QNN on the Adreno GPU, fp16 (phase 3) | 99.96% | 0.11 | 0.977 | the CPU path's | 50 right, 0 wrong | 302 / 548 / 898 ms (phone) |

- Against phase 2's margin, the Metal fp16 run passes items 2 and 3 (coverage at most 1.1 points below the CPU path) and item 5 (99.51% against 99%). It meets item 4 exactly on its bar: 45 right of the 45 needed, against 50 for the CPU path.
- Metal's times are the Mac's, not a phone's. They are given only to show the GPU did the work.
- The result files are `eval/results/agree-v3-xgpu-litert-*.json` and `eval/results/phase1-v3-xgpu-litert-*.json`.

## LiteRT on the phone (measured, 2026-11-25)

**Setup:**
- The phone: Nothing Phone (3), SM8735, Adreno, Android 17, charging, thermal status 0 at the start.
- The file: the one-file pack (`all_fp32_lnsafe`, 630 MB, three signatures).
- The runner: LiteRT 2.3.0's OpenCL accelerator, GPU only (no CPU fallback), all 757 check scenes (`bench/xgpu/run_phone_litert.sh`).
- The heads ran on the Mac in fp32, as for every GPU run.

**Placement:**
- logcat: "Replacing 1742 out of 1742 node(s) with delegate (LITERT_CL) node, yielding 1 partitions", for each of the three signatures.
- No op fell back, in either precision.

| Precision | Agreement with the CPU path (pooled) | Largest probability difference | Threshold | Precision / coverage (P&P, Hard Times, Oliver Twist) | cast-eval 6 + 9 | Encoder per scene (1,024 / 1,536 / 2,048) | Load (create) |
|---|---|---|---|---|---|---|---|
| **fp16 storage, fp32 accumulation** (`FP16_WITH_FP32_ACCUM`) | **99.89%** | 0.072 | **0.977** | 0.986/0.317, 0.990/0.340, 0.988/0.284 | **49 right, 0 wrong** | 312 / 562 / 758 ms | 20.3 s, then 9.9 and 5.8 s |
| fp16 | 99.46% | 0.25 | 0.981 | 0.986/0.296, 0.990/0.326, 0.988/0.273 | 41 right, 0 wrong | 196 / 342 / 518 ms | 8.5 s, then 4.3 and 4.8 s |
| *QNN GPU path, fp16 (phase 3, same phone)* | 99.96% | 0.11 | 0.977 | the CPU path's | 50 right, 0 wrong | 302 / 548 / 898 ms | 6.5–9.2 s for the three graphs |

**Reading the table:**
- **Against phase 2's margin, fp32 accumulation passes items 2–5** at the CPU path's own threshold: coverage is within 0.1 point and cast-eval is 49 right.
- **Plain fp16 fails item 4:** 41 right where 45 are needed. It passes items 2, 3 (coverage 1.1–2.1 points below) and 5.
- **Time** is `run` plus reading the output back into Java (6 MB per scene at 2,048 tokens). Kernel builds are part of "create". LiteRT kept the compiled programs (`serializeProgramCache`): its log reads "Initializing OpenCL-based API from serialized data".
- **Memory:** the test process's VmHWM was 3.0–3.4 GB. It holds the bucket's inputs and outputs as Java arrays and LiteRT's copy of the model, so it is not what a Cast bridge would use. Not measured: a bridge's peak.
- **Heat:** thermal status went from 0 to 3 during fp32 accumulation's 1,536-token bucket (522 scenes back to back, about 5 minutes), right after the fp16 run. It went from 0 to 1 during fp16's. Nothing paced the runs.

**Unknown:**
- the OpenGL backend;
- fp16 weights on Android;
- energy;
- a cold first load with no kept programs, through a Cast bridge;
- any non-Adreno GPU.

## MNN

**Conversion (measured).** `bench/xgpu/mnn.py`.
- MNN 3.6.1 (zimage-phone's venv, reused) converts Cast's ONNX in 2–4 s per bucket. The files are 602–615 MB at fp32, and 301–308 MB with `--fp16` weights.
- **MNNConvert replaces erf GELU with its tanh approximation by default** (`useGeluApproximation = true` in `config.hpp`). With it, the fp32 file differed from the ONNX by up to 9.6% per token (median 0.23%). With `--useGeluApproximation 0` the error is 7.8e-6 (max 2.8e-4), so every file is converted that way.
- The `mnnconvert` console script's wrapper uploads usage data (zimage-phone's `convert_mnn.py`), so the converter runs through `_tools.mnnconvert`.

**Op placement (read from MNN 3.6.1's source, not run).**
- MNN's graph has 22 op kinds; MNN's geometry pass rewrites shape and layout ops (Reshape, Permute, slices, Concat, Gather) into Raster ops before a backend sees them.
- Every op that reaches a backend (Raster, MatMul, Convolution, LayerNorm, Softmax, BinaryOp, UnaryOp with GELU, Reduction) is registered by the OpenCL backend, in buffer and image modes, and by Vulkan's buffer mode. Vulkan's image mode lacks a MOD creator; MOD appears only in shape arithmetic, done on the host.
- **Unknown:** whether those creators accept our shapes on a phone. A creator can refuse at run time, and then MNN runs the op on the CPU. zimage-phone's `libMNN.so` is built with `OPENCL_FALLBACK_LOG` and `MNN_OP_SUPPORT_LOG`, so the phone run logs every such op.
- MNN fuses LayerNorm into one op, so the decomposition that overflowed LiteRT's fp16 does not arise. The `lnsafe` rewrite made MNN worse at fp16 (it splits the fused op into fp16 pieces), so MNN keeps the plain graph.

**Answers on the 757 check scenes (measured, Mac CPU):**

| Run | Agreement with the CPU path (test novels pooled) | Largest probability difference | Threshold | Precision / coverage (P&P, Hard Times, Oliver Twist) | cast-eval 6 + 9 | Time per scene (1,024 / 1,536 / 2,048) |
|---|---|---|---|---|---|---|
| CPU, fp16 weights, `high` (fp32 compute) | **99.96%** | 0.058 | 0.977 | 0.986/0.318, 0.990/0.340, 0.989/0.284 | 51 right, 0 wrong | 366 / 660 / 1,031 ms |
| CPU, fp16 weights, `low` (fp16 compute, ARMv8.2) | **99.86%** | 0.086 | 0.977 | 0.986/0.317, 0.990/0.340, 0.989/0.285 | 51 right, 0 wrong | 728 / 1,040 / 1,613 ms |

- Both pass items 2–5 of phase 2's margin at the CPU path's own threshold.
- The `low` run is a stand-in for fp16 numerics, not for a GPU: the Mac's CPU fp16 kernels are not MNN's OpenCL kernels. It is slower than `high` on the Mac.
- On the first 1,024-token scene, `low` errs by a median 0.8% per token (max 29%) and `high` by 0.28% (max 9.9%), against 7.8e-6 for the fp32 file: the fp16 weights alone cost most of `high`'s error.
- The result files are `eval/results/agree-v3-xgpu-mnn-*.json` and `eval/results/phase1-v3-xgpu-mnn-*.json`.

**MNN's GPU on the Mac (measured):** pymnn 3.6.1 on macOS has no OpenCL backend ("Can't Find type=3 backend, use 0 instead": it ran on the CPU), and its Metal backend failed to compile a shader at load (`W_QUANT_4 || W_QUANT_8`). Neither says anything about Android.

## ONNX Runtime with NNAPI (the owner's question, 2026-11-25)

**Measured, on the app's `libonnxruntime.so` 1.28.2** (`wb-worktrees/android-develop/app/src/main/jniLibs/arm64-v8a/`):
- the NNAPI execution provider is compiled in (`OrtSessionOptionsAppendExecutionProvider_Nnapi` is exported, and it loads `libneuralnetworks.so`);
- it has no WebGPU, OpenCL or Vulkan provider: the `WebGPU` strings are op-schema documentation, with no Dawn code;
- QNN comes in a separate package (`onnxruntime-android-qnn`) and covers Qualcomm only.

**Read from ORT's NNAPI documentation (2026-11-25):**
- LayerNormalization, Erf and Gelu are not supported. Our graph has 44 LayerNormalization and 22 Erf nodes, so each layer would cross between NNAPI and ORT's CPU kernels several times.
- `NNAPI_FLAG_USE_FP16` is a relaxation hint; the vendor driver decides which device runs each op.

**Proposed:** not a route for this model. Rewriting LayerNorm into basic ops and GELU into its tanh form would change the arithmetic and still leave the device choice to each phone maker's driver. Android 15 deprecates NNAPI (Android's documentation; not re-checked here).

## The phone benchmarks

LiteRT's ran on the owner's phone (above); MNN's is prepared, not run. Running on the owner's phone needs the owner's go-ahead. Both scripts use `adb -s <serial>` only, build offline from what is already on this Mac, and write outputs that `bench/gpu/gpu.py collect --residual` reads.

**LiteRT:** an app with no activity and no INTERNET permission (`bench/xgpu/litert-app`, after zimage-phone's), whose instrumentation test runs the `.tflite` with LiteRT 2.3.0's `CompiledModel`. It is an app because the GPU accelerator needs the vendor OpenCL library, which only an app can declare.
```bash
sh bench/xgpu/run_phone_litert.sh build
```
```bash
sh bench/xgpu/run_phone_litert.sh <serial> all_fp32_lnsafe fp16acc32 opencl none
```
- GPU only by default (`none`): any op the accelerator refuses fails the run, which is the op-coverage check. `cpu` lets refused ops run on XNNPACK, and logcat's "N operations will run on the GPU" line is kept.
- Precisions: `fp16`, `fp32`, and `fp16acc32` (`FP16_WITH_FP32_ACCUM`, which Android's API offers and the Mac's Python API does not). Backends: `opencl`, `opengl`, `auto`.
- `all_fp32_lnsafe` runs the one-file pack, signature by signature.
- Measured on the first try: native code cannot open files in folders that `adb push` creates under the app's external folder (they belong to `shell`; LiteRT logs "Could not open"). So the app creates its folders first, and each bucket's scenes go up as two packed files.

**MNN:** `mnn_runner` (`bench/xgpu/mnn_runner.cpp`), built with the NDK against zimage-phone's Android `libMNN.so` (OpenCL, Vulkan, fallback logging).
```bash
sh bench/xgpu/run_phone_mnn.sh build
```
```bash
sh bench/xgpu/run_phone_mnn.sh <serial> opencl normal fp16w
```
- MNN's `normal` precision is fp16 compute on OpenCL and `high` is fp32. OpenCL's built kernels are kept (`--cache`), so a second run shows the load without the build.

**Proposed next runs:**
1. LiteRT `fp16acc32` on a Mali, Xclipse or PowerVR phone, which the owner does not have. The Benchmark feature's requests could recruit one. This is the run that answers the cross-vendor question.
2. MNN `opencl normal fp16w` on the owner's phone, only if LiteRT fails on another vendor's GPU: LiteRT already covers the Adreno.

## What a Cast path would need (proposed)

- **A C bridge,** like the Adreno one (`src/ranker/adreno/bridge.c`). Cast uses `ort` for the heads and the CPU path, and neither runtime has a Rust crate in Cast's offline cache:
  - LiteRT has a C API in `libLiteRt.so` (measured: it exports `LiteRtCreateEnvironment`, `LiteRtCreateModelFromFile`, `LiteRtCreateCompiledModel` and `LiteRtRunCompiledModel`);
  - MNN's API is C++ (Module), so a C shim is needed.
- **The pack:**
  - LiteRT: one 630 MB `.tflite` (fp32 weights, `lnsafe`), run with fp16 storage and fp32 accumulation. On the Adreno that keeps the CPU path's threshold, 0.977 (measured). fp16 weights would halve the file, if Android's accelerator takes them (unknown).
  - MNN: three fp16-weight files (about 915 MB together). Whether MNN can share weights between buckets is unknown.
- **Libraries in the app:** about 9.4 MB for LiteRT or 6.3 MB for MNN, Apache-2.0 either way. That is permissive, unlike QAIRT.
- **A per-phone check:** the first load compiles GPU programs (LiteRT can serialise them; MNN keeps a cache file). A device the accelerator refuses must fall back to the CPU path with Cast's usual `unsupported` code.
- **Quality on each GPU family:** fp16 numerics differ between GPU families. On the Adreno, plain fp16 failed item 4 and fp32 accumulation passed, so a pack should use fp32 accumulation and be checked against phase 2's margin on at least one phone per family before it ships.
- **Pacing for heat:** a whole book back to back took the phone to thermal status 3 within minutes. Cast's GPU path would need the app's pacing (phase 4) or its own.

## Unknown

- LiteRT on any non-Adreno GPU; its OpenGL backend; fp16 weights on Android; a Cast bridge's memory; energy.
- MNN on any phone GPU, and whether its fused LayerNorm keeps fp16 finite there.
- Mali, Xclipse and PowerVR, which no one here has.

## Files

- `bench/xgpu/litert.py`, `bench/xgpu/mnn.py`: conversion, op placement and the Mac runs.
- `bench/xgpu/run_phone_litert.sh` with `bench/xgpu/litert-app/`, and `bench/xgpu/run_phone_mnn.sh` with `bench/xgpu/mnn_runner.cpp`: the phone runs, not run.
- `eval/results/agree-v3-xgpu-*.json`, `eval/results/phase1-v3-xgpu-*.json`: the Mac results.
- Converted files, outputs and logs: `work/xgpu/` (ignored).
- Toolchains reused from `zimage-phone` (LiteRT Torch 0.10.0 and ai-edge-litert 2.3.0; pymnn 3.6.1 and its MNN 3.6.1 Android build) and from the Gradle cache in `wb-worktrees/.gradle-homes/android` (LiteRT 2.3.0's AARs). Nothing was downloaded.
