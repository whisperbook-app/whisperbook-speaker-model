#!/bin/sh
# Cross-vendor GPU spike, MNN on the phone: v3's encoder (.mnn, bench/xgpu/mnn.py convert) on MNN's OpenCL or Vulkan
# backend, the 757 check scenes (bench/gpu/gpu.py inputs), one backend and precision per run. PREPARED, NOT RUN:
# running it on the owner's phone needs the owner's go-ahead.
#
#   bench/xgpu/run_phone_mnn.sh build                                     # builds work/xgpu/phone/mnn/mnn_runner
#   bench/xgpu/run_phone_mnn.sh <serial> opencl|vulkan|cpu high|normal|low [fp16w|fp32] [T ...]
#   bench/xgpu/run_phone_mnn.sh <serial> x --clean                       # deletes the phone folder
#
# The runner links zimage-phone's MNN 3.6.1 Android build (CPU + ARMv8.2 fp16, OpenCL, Vulkan; built with
# OPENCL_FALLBACK_LOG and MNN_OP_SUPPORT_LOG, so every op the GPU hands to the CPU is logged to logcat and stderr).
# Always adb -s <serial>. Writes only under /data/local/tmp/wb-xgpu. Per bucket it keeps the runner's JSON line
# (load, first scene, median, VmHWM, backend reported), the fallback lines, the thermal status before and after, and
# pulls the outputs to work/xgpu/out/mnn-<precision>-<backend>-<mode>-phone/T<T>/ for bench/gpu/gpu.py collect.
# OpenCL keeps its built kernels in $DIR/cache/<file>.cache, so the second run of a bucket shows the load without the
# build. NOPULL=1 pulls nothing but the log (speed runs).
set -eu
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
Z=${ZIMAGE:-$HOME/Documents/code/ai/zimage-phone}
MNN_SRC=$Z/artifacts/src/MNN
MNN_LIB=$Z/artifacts/src/MNN/build-android-arm64
NDK=${ANDROID_NDK:-/opt/homebrew/share/android-commandlinetools/ndk/27.1.12297006}
P=$ROOT/work/xgpu/phone/mnn
if [ "${1:-}" = build ]; then
  mkdir -p "$P"
  "$NDK/toolchains/llvm/prebuilt/darwin-x86_64/bin/aarch64-linux-android26-clang++" -std=c++17 -O2 -I"$MNN_SRC/include" \
    "$ROOT/bench/xgpu/mnn_runner.cpp" -L"$MNN_LIB" -lMNN -o "$P/mnn_runner" -Wl,-z,max-page-size=16384
  cp "$MNN_LIB/libMNN.so" "$Z/artifacts/phase1/bin/lib/libc++_shared.so" "$P/"
  ls -l "$P"
  exit 0
fi
[ $# -ge 2 ] || { echo "usage: $0 build | <serial> <backend> <mode> [precision] [T ...] | <serial> x --clean" >&2; exit 2; }
SERIAL=$1
BACKEND=$2
shift 2
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-xgpu
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "${1:-}" = --clean ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
case "$BACKEND" in opencl|vulkan|cpu) ;; *) echo "backend: opencl, vulkan or cpu" >&2; exit 2 ;; esac
MODE=$1
shift
case "$MODE" in high|normal|low) ;; *) echo "mode: high, normal or low" >&2; exit 2 ;; esac
PREC=fp16w
case "${1:-}" in fp16w|fp32) PREC=$1; shift ;; esac
[ -x "$P/mnn_runner" ] || { echo "run '$0 build' first" >&2; exit 1; }
IN=$ROOT/work/gpu/in
TAG=mnn-$PREC-$BACKEND-$MODE-phone
OUT=$ROOT/work/xgpu/out/$TAG
mkdir -p "$OUT"
a shell "mkdir -p $DIR/bin $DIR/mnn $DIR/in $DIR/cache"
for f in mnn_runner libMNN.so libc++_shared.so; do a push --sync "$P/$f" "$DIR/bin/" >/dev/null; done
a shell "chmod 755 $DIR/bin/mnn_runner"
# the scenes' raw inputs (the same files bench/gpu/run_phone.sh pushes; the QNN input lists are not used)
for d in "$IN"/s*; do [ -d "$d" ] && a push --sync "$d" "$DIR/in/" >/dev/null; done
{
  echo "device: $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), gpu $(a shell getprop ro.hardware.egl), android $(a shell getprop ro.build.version.release)"
  echo "MNN 3.6.1 (zimage-phone build), backend $BACKEND, precision $MODE, weights $PREC"
} > "$OUT/log.txt"
for T in ${@:-1024 1536 2048}; do
  name=encoder_T${T}_$PREC.mnn
  a push --sync "$ROOT/work/xgpu/mnn/$name" "$DIR/mnn/" >/dev/null
  python3 -c "import json,sys; print('\n'.join('$DIR/in/' + f[:-4] for f in json.load(open(sys.argv[1]))['$T']))" \
    "$IN/order.json" > "$OUT/list_T$T.txt"
  a push "$OUT/list_T$T.txt" "$DIR/list_T$T.txt" >/dev/null
  a shell "rm -rf $DIR/out/T$T && mkdir -p $DIR/out/T$T"
  echo "== T$T: $(wc -l < "$OUT/list_T$T.txt" | tr -d ' ') scenes; thermal before: $(a shell dumpsys thermalservice | grep -m1 'Thermal Status')" >> "$OUT/log.txt"
  a logcat -c
  a shell "cd $DIR && LD_LIBRARY_PATH=$DIR/bin ./bin/mnn_runner --model mnn/$name --T $T --list list_T$T.txt \
    --out out/T$T --backend $BACKEND --precision $MODE --cache cache/$name.cache" >> "$OUT/log.txt" 2>&1 \
    || { echo "T$T failed:" >&2; tail -15 "$OUT/log.txt" >&2; exit 1; }
  echo "thermal after: $(a shell dumpsys thermalservice | grep -m1 'Thermal Status')" >> "$OUT/log.txt"
  a logcat -d | grep -i -E "fallback|not support|don't support|MNNJNI|OpenCL|Vulkan" | sort | uniq -c | sort -rn | head -40 \
    > "$OUT/T${T}_fallback.txt" || true
  rm -rf "$OUT/T$T"
  [ "${NOPULL:-0}" = 1 ] || a pull "$DIR/out/T$T" "$OUT/" >/dev/null
  a shell "rm -rf $DIR/out/T$T"
  grep -E "^== T$T|load_ms" "$OUT/log.txt" | tail -2
  echo "fallback lines: $(wc -l < "$OUT/T${T}_fallback.txt" | tr -d ' ') (see $OUT/T${T}_fallback.txt)"
done
echo "wrote $OUT; next: .venv/bin/python bench/gpu/gpu.py collect --residual --src $OUT --mode $TAG --out runs/v3-xgpu-$TAG"
