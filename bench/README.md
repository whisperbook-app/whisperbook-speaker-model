# bench: the ranker on the owner's phone (phase 2)

Measures seconds per line and peak memory of the ONNX ranker on an Android phone, with the app's own ONNX Runtime (`libonnxruntime.so` 1.28.2 from `whisperbook-android`, copied, never modified). It installs nothing and touches no app code. Results and reading: [docs/phase-2.md](../docs/phase-2.md).

```sh
.venv/bin/python compress/onnx_ranker.py export   --run runs/v3     # once per model
.venv/bin/python compress/onnx_ranker.py quantize --run runs/v3
.venv/bin/python bench/export_scenes.py --run runs/v3 --model int8 --count 40   # work/bench/scenes, expected.json
bench/android/build.sh                                               # NDK 27.1, API 26; no device needed
bench/android/run.sh <serial> 4 int8                                 # needs the phone and the owner's go-ahead
```

| File | What |
|---|---|
| `export_scenes.py` | Writes the first 40 dialogue scenes of Pride and Prejudice as input tensors, and the logit sums ONNX Runtime gives on the Mac, for comparison. Token ids come from book text, so the output stays in the ignored `work/bench/`. |
| `android/ranker_bench.c` | Loads the model with the C API (version 28), runs each scene once, and prints milliseconds and the logit sum per scene. The summary gives milliseconds per line (with and without the first, warm-up, scene) and `VmHWM`, the peak resident memory. |
| `android/build.sh` | Checks the app library's SHA-256, then builds with the NDK's clang for `aarch64-linux-android26`. |
| `android/run.sh` | Needs a serial and always uses `adb -s <serial>`. It pushes everything to `/data/local/tmp/wb-ranker-bench`, runs, pulls the output to `work/bench/`, and deletes the folder on the phone. No Gradle tasks. |

**Not measured here:** tokenising and building Cast's inputs. Phase 3 does those in Rust.

**The NPU route** (v3 on the phone's HTP, measured 2026-11-19) is in [`htp/`](htp/README.md). This CPU benchmark was prepared but never run on the phone; the owner chose the HTP instead.
