# bench/htp: v3 on the phone's NPU (phase 2)

Runs v3 on the Hexagon HTP of the owner's phone, in-process through QNN, with the residual stream on the CPU in fp32: 22 attention and 22 MLP graphs per bucket on the HTP (W8A16), the norms, residual adds and heads on the CPU. The design and the same arithmetic in PyTorch are in [`compress/htp_branches.py`](../../compress/htp_branches.py); results are in [docs/phase-2.md](../../docs/phase-2.md).

```sh
.venv/bin/python compress/htp_branches.py export --run runs/v3            # branch ONNX, heads.onnx, CPU weights
.venv/bin/python compress/htp_branches.py calib  --run runs/v3 --bucket 1024   # training and validation scenes only
compress/qnn/convert_branches.sh 1024                                    # QAIRT 2.44 in Docker -> branches_T1024.bin
compress/qnn/convert_branches.sh 1536
PARTS=4 compress/qnn/convert_branches.sh 2048                            # four context binaries (see below)
.venv/bin/python compress/htp_branches.py scenes --run runs/v3            # the check's 757 scenes, work/htp/phone/
bench/android/build.sh && bench/htp/build.sh                             # NDK 27.1, API 26; no device needed
bench/htp/check.sh <serial> final                                        # needs the phone and the owner's go-ahead
.venv/bin/python compress/htp_branches.py collect --run runs/v3 --logits work/htp/phone/out/final/logits.bin \
    --out runs/v3-htp-phone
```

| File | What |
|---|---|
| `wb_htp_ranker.c` | The runner. It dlopens QAIRT's `libQnnHtp.so` and `libQnnSystem.so`, loads each bucket's context binary (or its parts) as one spill-fill group, registers shared (rpcmem) buffers for the graph inputs and outputs, and runs each scene: embedding and norms on the CPU, 44 HTP calls, then `heads.onnx` with the app's ONNX Runtime. It prints the time per scene split into HTP calls, CPU work and heads, with `--profile` the HTP's own time per call, and `VmHWM` and `MemAvailable`. |
| `build.sh` | Builds it with the NDK for `aarch64-linux-android26`, against QAIRT's headers (nothing from the SDK is linked) and the app's `libonnxruntime.so` (checked by `bench/android/build.sh`). |
| `check.sh` | The whole check: every scene in two runner processes (the 1,024 and 1,536 buckets together, then the 2,048 bucket alone), with the logits merged. |
| `run.sh` | Needs a serial and always uses `adb -s <serial>`. It syncs the runner, the libraries, the model and the scenes to `/data/local/tmp/wb-ranker-htp`, runs, and pulls the log and logits to `work/htp/phone/out/<tag>/`. `--clean` deletes the folder on the phone. No Gradle tasks, nothing installed. |

**Licences.** QAIRT is restricted (LICENCES.md): its libraries and the context binaries go to `/data/local/tmp` only and are never committed. Everything built here stays in the ignored `work/` and `runs/` folders.

**Limits found on the phone (2026-11-19).**
- **The three buckets do not fit in the HTP at once.** QNN maps a whole context into an HTP process and sizes it as if every graph had its own spill-fill buffer, even when the runner shares one. The 2,048 bucket in one binary was estimated at 4.04 GB and did not load. Split in four (`PARTS=4`), it loads alone, but not next to the other two buckets. `check.sh` therefore runs two processes.
- **The CPU's clock follows the HTP calls.** With the burst vote, QNN polls for up to 10 ms per call, which keeps the runner's core busy and fast. The 2,048 bucket's attention calls take about 22 ms, so the thread sleeps, the core slows down, and the CPU part of a scene rises from about 30 to 290 ms. Without the vote (`--perf none`), the same happens in every bucket. Spinning threads (`OMP_THREADS=4 OMP_WAIT=active`) keep the cores fast at the cost of four busy cores. An app would ask for this with Android's performance hints; a shell binary may not (`sched_setattr` utilisation clamp: "Operation not permitted").

**Settings.**
- **CPU threads:** `OMP_THREADS` (default 1), `OMP_WAIT` (default passive). Sleeping threads are slower than one thread (59 against 18 ms per 1,024-token scene) because they are woken 44 times per scene.
- **Spill-fill sharing:** on by default. All contexts join one QNN group, so the graphs share one spill-fill buffer, the largest any graph needs. Without it (`--no-shared-spill`), each graph gets its own, and the 1,536 context takes 2.6 GB instead of 1.3 GB.
- **Power:** `--perf burst` (default), zimage-phone's timing protocol; `--perf none` leaves the vote to the system.
- **Profiling:** `--profile` reads QNN's per-call events (the HTP's own time), for the per-call overhead.
- **Quantiser variants:** `VARIANT=<name>` picks `work/htp/branches/ctx/<name>/`, which `compress/qnn/convert_branches.sh` builds with `VARIANT` and `QARGS`.
