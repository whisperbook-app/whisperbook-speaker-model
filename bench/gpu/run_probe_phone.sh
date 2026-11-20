#!/bin/sh
# Cast's GPU path on the phone through its bridge alone: Cast's examples/gpu_probe.rs (HTP=1 GPU=1
# bench/cast/build_android.sh) loads the GPU pack's DLC (bench/gpu/pack.sh) with QAIRT 2.52's libQnnGpu.so and the
# System library chosen, twice (the first load builds the kernels into an emptied kernel folder, the second reads
# them back), then, with --scenes, runs phase 2's 757 check scenes (work/gpu/in, pushed by run_phone.sh) and pulls
# their hidden states, for `gpu.py collect --residual`.
#
#   bench/gpu/run_probe_phone.sh <serial> 244|252 [--scenes]   # -> work/gpu/out/cast-<precision>-<244|252>/
#   PRECISION=stored DLC=work/gpu/pack/encoder.dlc ...          # the precision mode (default fp16) and the DLC
#   bench/gpu/run_probe_phone.sh <serial> x --clean            # deletes the phone folder
#
# 244: the NPU path's System library (QAIRT 2.44.0.260225, from the app worktree's jniLibs, as the app ships it);
# 252: QAIRT 2.52's own. Always adb -s <serial>. Writes only under /data/local/tmp/wb-gpu-cast (QAIRT files go to
# /data/local/tmp only and are never committed).
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> 244|252 [--scenes] | <serial> x --clean" >&2; exit 2; }
SERIAL=$1
SYS=$2
shift 2
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
AI=$(cd "$ROOT/.." && pwd)
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-gpu-cast
IN=/data/local/tmp/wb-gpu/in
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "${1:-}" = --clean ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
case "$SYS" in
  244) SYSLIB=$AI/wb-worktrees/android-en-speaker-ranker/app/src/main/jniLibs/arm64-v8a/libQnnSystem.so
       PIN=7e69258e1278cc9b2bb62dbc6e2a52c227a100d6505a13fd6324a87993d0bba8 ;;
  252) SYSLIB=$SDK/lib/aarch64-android/libQnnSystem.so
       PIN=a727710c45e3c8d92e555475c2476a7d68c5470a06103a2a32971632c2b88dff ;;
  *) echo "System library: 244 or 252" >&2; exit 2 ;;
esac
[ "$(shasum -a 256 "$SYSLIB" | cut -d' ' -f1)" = "$PIN" ] || { echo "$SYSLIB is not the pinned $SYS System library" >&2; exit 1; }
W=$ROOT/work/gpu
PREC=${PRECISION:-fp16}
DLCFILE=${DLC:-$W/pack/encoder.dlc}
OUT=$W/out/cast-$PREC-$SYS
mkdir -p "$OUT"
a shell "mkdir -p $DIR/lib/$SYS && rm -rf $DIR/kernels-$SYS $DIR/out && mkdir -p $DIR/kernels-$SYS"
a push --sync "$SDK/lib/aarch64-android/libQnnGpu.so" "$DIR/lib/" >/dev/null
a push --sync "$SYSLIB" "$DIR/lib/$SYS/" >/dev/null
a push --sync "$DLCFILE" "$DIR/encoder.dlc" >/dev/null
a push "$ROOT/work/bench/cast/gpu_probe" "$DIR/" >/dev/null
a shell "chmod 755 $DIR/gpu_probe"
SCENES=""
if [ "${1:-}" = --scenes ]; then
  a push --sync "$W/in/." "$IN/" >/dev/null
  SCENES="$IN $DIR/out"
fi
{
  echo "device: $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"
  echo "Cast $(git -C "$AI/wb-worktrees/cast-en-speaker-ranker" log --oneline -1 | cut -c1-12)+, libQnnGpu.so QAIRT 2.52, libQnnSystem.so $SYS, $PREC, $(basename "$DLCFILE")"
  a shell "cd $DIR && t0=\$EPOCHREALTIME && ./gpu_probe $DIR/lib/libQnnGpu.so $DIR/lib/$SYS/libQnnSystem.so $DIR/encoder.dlc $DIR/kernels-$SYS $PREC $SCENES; t1=\$EPOCHREALTIME; echo wall_s \$t0 \$t1"
  a shell "ls -l $DIR/kernels-$SYS"
} > "$OUT/probe.txt" 2>&1
cat "$OUT/probe.txt"
if [ -n "$SCENES" ]; then
  rm -rf "$OUT/T1024" "$OUT/T1536" "$OUT/T2048"
  a pull "$DIR/out/." "$OUT/" >/dev/null
  a shell "rm -rf $DIR/out"
  echo "pulled $(find "$OUT" -name hidden.raw | wc -l | tr -d ' ') scenes into $OUT"
fi
