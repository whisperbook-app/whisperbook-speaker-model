#!/bin/sh
# Cross-vendor GPU spike, LiteRT on the phone: v3's encoder (.tflite, bench/xgpu/litert.py export) with LiteRT 2.3.0's
# GPU accelerator (ML Drift, OpenCL or OpenGL), the 757 check scenes (bench/gpu/gpu.py inputs). PREPARED, NOT RUN:
# running it on the owner's phone needs the owner's go-ahead.
#
#   bench/xgpu/run_phone_litert.sh build                       # builds the runner app, offline (cached Gradle deps)
#   bench/xgpu/run_phone_litert.sh <serial> <file> <precision> [backend] [fallback] [T ...]
#       file:      fp32_lnsafe (default choice: the only file the Mac's Metal GPU ran whole) | fp32 | fp16w | fp16w_lnsafe
#                  | all_fp32_lnsafe (bench/xgpu/litert.py pack: one file, three signatures sharing the weights)
#       precision: fp16 | fp32 | fp16acc32 | cpu   (cpu: XNNPACK, 4 threads)
#       backend:   opencl (default) | opengl | auto
#       fallback:  none (default; any op the GPU refuses fails the run: the op-coverage check) | cpu
#   bench/xgpu/run_phone_litert.sh <serial> x --clean           # uninstalls the app (its files go with it)
#
# Always adb -s <serial>. The app (dev.chakib.wbxgpu, no activity, no INTERNET permission) reads and writes only its
# external files dir, /sdcard/Android/data/dev.chakib.wbxgpu/files. Per bucket it keeps the result line, LiteRT's
# placement lines from logcat ("N operations will run on the GPU", unsupported ops), the thermal status before and
# after, and pulls the outputs to work/xgpu/out/litert-<file>-<precision>-<backend>-phone/T<T>/ for
# bench/gpu/gpu.py collect. GPU programs are cached in files/cache/, so a second run shows the load without the build.
# NOPULL=1 pulls nothing but the log (speed runs).
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
APP=$ROOT/bench/xgpu/litert-app
if [ "${1:-}" = build ]; then
  GRADLE=${GRADLE:-$(ls -d "$HOME"/.gradle/wrapper/dists/gradle-9.3.1-bin/*/gradle-9.3.1/bin/gradle | head -1)}
  GH=${GRADLE_HOME_CACHE:-$HOME/Documents/code/ai/wb-worktrees/.gradle-homes/android}  # holds LiteRT 2.3.0, AGP 8.13.1
  [ -f "$APP/local.properties" ] || echo "sdk.dir=/opt/homebrew/share/android-commandlinetools" > "$APP/local.properties"
  (cd "$APP" && "$GRADLE" -g "$GH" --offline -q :app:assembleDebug :app:assembleDebugAndroidTest)
  ls -l "$APP"/app/build/outputs/apk/debug/app-debug.apk "$APP"/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
  exit 0
fi
[ $# -ge 2 ] || { echo "usage: $0 build | <serial> <file> <precision> [backend] [fallback] [T ...] | <serial> x --clean" >&2; exit 2; }
SERIAL=$1
FILE=$2
shift 2
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
PKG=dev.chakib.wbxgpu
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "${1:-}" = --clean ]; then a uninstall $PKG.test >/dev/null 2>&1 || true; a uninstall $PKG; exit 0; fi
case "$FILE" in fp32_lnsafe|fp32|fp16w|fp16w_lnsafe|all_fp32_lnsafe) ;; *) echo "file: fp32_lnsafe, fp32, fp16w, fp16w_lnsafe or all_fp32_lnsafe" >&2; exit 2 ;; esac
PREC=$1
shift
case "$PREC" in fp16|fp32|fp16acc32|cpu) ;; *) echo "precision: fp16, fp32, fp16acc32 or cpu" >&2; exit 2 ;; esac
BACKEND=opencl
case "${1:-}" in opencl|opengl|auto) BACKEND=$1; shift ;; esac
FALLBACK=none
case "${1:-}" in none|cpu) FALLBACK=$1; shift ;; esac
ACCEL=gpu
[ "$PREC" = cpu ] && { ACCEL=cpu; BACKEND=xnnpack; }
[ -f "$APP/app/build/outputs/apk/debug/app-debug.apk" ] || { echo "run '$0 build' first" >&2; exit 1; }
a install -r -t "$APP/app/build/outputs/apk/debug/app-debug.apk" >/dev/null
a install -r -t "$APP/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk" >/dev/null
FILES=/sdcard/Android/data/$PKG/files
IN=$ROOT/work/gpu/in
TAG=litert-$FILE-$PREC-$BACKEND$([ "$FALLBACK" = cpu ] && echo -cpufallback || true)-phone
OUT=$ROOT/work/xgpu/out/$TAG
mkdir -p "$OUT"
RUNNER=$PKG.test/androidx.test.runner.AndroidJUnitRunner
# the app creates its folders: native code cannot open files in folders that adb push creates (owned by shell)
a shell am instrument -w -e class $PKG.XgpuBench -e prepare tflite,in,out,cache $RUNNER >/dev/null
{
  echo "device: $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), gpu $(a shell getprop ro.hardware.egl), android $(a shell getprop ro.build.version.release)"
  echo "LiteRT 2.3.0, file $FILE, $ACCEL, precision $PREC, backend $BACKEND, fallback $FALLBACK"
} > "$OUT/log.txt"
for T in ${@:-1024 1536 2048}; do
  name=encoder_T${T}_$FILE.tflite
  SIG=""
  case "$FILE" in all_*) name=encoder_$FILE.tflite; SIG="-e signature T$T" ;; esac
  a push --sync "$ROOT/work/xgpu/litert/$name" "$FILES/tflite/" >/dev/null
  # the bucket's scenes packed in order.json's order (n x T int32 ids, n x T float32 bias): two pushes, not 2n
  python3 - "$IN" "$T" "$OUT" <<'PY'
import json, sys
from pathlib import Path
src, T, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
files = json.loads((src / "order.json").read_text())[T]
for name, part in (("input_ids", "ids"), ("key_bias", "bias")):
    (out / f"T{T}_{part}.raw").write_bytes(b"".join((src / f[:-4] / f"{name}.raw").read_bytes() for f in files))
print(len(files), "scenes packed")
PY
  a push "$OUT/T${T}_ids.raw" "$OUT/T${T}_bias.raw" "$FILES/in/" >/dev/null
  a shell "rm -rf $FILES/out/T$T"
  echo "== T$T: $(python3 -c "import json; print(len(json.load(open('$IN/order.json'))['$T']))") scenes; thermal before: $(a shell dumpsys thermalservice | grep -m1 'Thermal Status')" >> "$OUT/log.txt"
  a logcat -c
  a shell am instrument -w -r -e class $PKG.XgpuBench -e model tflite/$name -e T "$T" -e ids "in/T${T}_ids.raw" -e bias "in/T${T}_bias.raw" \
    -e out "out/T$T" -e accelerator $ACCEL -e precision "$([ $ACCEL = cpu ] && echo fp32 || echo "$PREC")" \
    -e backend "$([ $ACCEL = cpu ] && echo opencl || echo "$BACKEND")" -e fallback $FALLBACK -e cache cache $SIG \
    $RUNNER > "$OUT/T${T}_instrument.txt" 2>&1 || true
  echo "thermal after: $(a shell dumpsys thermalservice | grep -m1 'Thermal Status')" >> "$OUT/log.txt"
  grep -o "XGPU_RESULT.*" "$OUT/T${T}_instrument.txt" >> "$OUT/log.txt" \
    || { echo "T$T failed:" >&2; grep -i -E "exception|error|fail" "$OUT/T${T}_instrument.txt" | head -10 >&2; FAILED=1; }
  a logcat -d | grep -E "operations will run|not supported by GPU| (E|W) (litert|tflite) |delegate|ml_drift|OpenCL" | head -40 \
    > "$OUT/T${T}_placement.txt" || true
  cat "$OUT/T${T}_placement.txt" | head -8
  [ "${FAILED:-0}" = 1 ] && exit 1
  rm -rf "$OUT/T$T"
  [ "${NOPULL:-0}" = 1 ] || a pull "$FILES/out/T$T" "$OUT/" >/dev/null
  a shell "rm -rf $FILES/out/T$T"
  grep -E "^== T$T|XGPU_RESULT" "$OUT/log.txt" | tail -2
done
echo "wrote $OUT; next: .venv/bin/python bench/gpu/gpu.py collect --residual --src $OUT --mode $TAG --out runs/v3-xgpu-$TAG"
