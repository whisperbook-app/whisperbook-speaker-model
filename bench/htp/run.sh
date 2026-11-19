#!/bin/sh
# Run wb_htp_ranker on one phone. Needs the phone connected and the owner's go-ahead.
#
#   bench/htp/run.sh <serial> <tag> [runner options] [-- scene ...]    # scenes: names in work/htp/phone/scenes
#   bench/htp/run.sh <serial> --clean                                  # delete the folder on the phone
#
# Always addresses the phone by serial (adb -s); never runs without one. Syncs (adb push --sync) the runner, the
# app's libonnxruntime.so, QAIRT 2.44's HTP libraries, the model (manifest, CPU weights, heads.onnx, the context
# binaries in work/htp/branches/ctx) and the scene files to /data/local/tmp/wb-ranker-htp, runs, and pulls the
# output to work/htp/phone/out/<tag>/ (log.txt, logits.bin, and dump/ with --dump). The folder stays on the phone
# between runs so the 0.5 GB is pushed once; --clean deletes it. Installs nothing and touches no app.
# QAIRT is restricted (LICENCES.md): its libraries go to /data/local/tmp only and are never committed.
set -eu
if [ $# -lt 2 ] || [ -z "$1" ]; then
  echo "usage: $0 <serial> <tag> [runner options] [-- scene ...] | $0 <serial> --clean" >&2
  exit 2
fi
SERIAL=$1
TAG=$2
shift 2
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
QNN_SDK_ROOT=${QNN_SDK_ROOT:-$HOME/qairt/2.44.0.260225}
RUN=${RUN:-runs/v3}
DIR=/data/local/tmp/wb-ranker-htp
a() { "$ADB" -s "$SERIAL" "$@"; }

a get-state >/dev/null
if [ "$TAG" = "--clean" ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi

OPTS="" SCENES=""
while [ $# -gt 0 ]; do
  if [ "$1" = "--" ]; then shift; SCENES="$*"; break; fi
  OPTS="$OPTS $1"; shift
done
[ -n "$SCENES" ] || SCENES=$(cd "$ROOT/work/htp/phone/scenes" && ls)

PH=$ROOT/work/htp/phone
MODEL=$ROOT/$RUN/htp/branches
CTX=$ROOT/work/htp/branches/ctx${VARIANT:+/$VARIANT}  # VARIANT: a quantiser variant (compress/qnn/convert_branches.sh)
for f in "$PH/wb_htp_ranker" "$ROOT/work/bench/lib/libonnxruntime.so" "$MODEL/heads.onnx" "$MODEL/cpu/manifest.txt"; do
  [ -f "$f" ] || { echo "missing $f (bench/htp/build.sh, compress/htp_branches.py export)" >&2; exit 1; }
done
ls "$CTX"/branches_T*.bin >/dev/null || { echo "no context binaries in $CTX (compress/qnn/convert_branches.sh)" >&2; exit 1; }

a shell mkdir -p "$DIR/model" "$DIR/scenes"
a push --sync "$PH/wb_htp_ranker" "$ROOT/work/bench/lib/libonnxruntime.so" \
  "$QNN_SDK_ROOT/lib/aarch64-android/libQnnHtp.so" "$QNN_SDK_ROOT/lib/aarch64-android/libQnnSystem.so" \
  "$QNN_SDK_ROOT/lib/aarch64-android/libQnnHtpV73Stub.so" "$QNN_SDK_ROOT/lib/hexagon-v73/unsigned/libQnnHtpV73Skel.so" \
  "$DIR/" >/dev/null
for f in $(a shell "ls $DIR/model/ 2>/dev/null" | tr -d '\r'); do  # context binaries no longer built here
  case "$f" in branches_T*.bin) [ -f "$CTX/$f" ] || a shell rm -f "$DIR/model/$f" ;; esac
done
a push --sync "$MODEL/cpu/manifest.txt" "$MODEL/cpu/emb.f32" "$MODEL/cpu/norms.f32" "$MODEL/heads.onnx" \
  "$CTX"/branches_T*.bin "$DIR/model/" >/dev/null
a push --sync "$PH/scenes/." "$DIR/scenes/" >/dev/null

OUT=$PH/out/$TAG
rm -rf "$OUT"
mkdir -p "$OUT"
case "$OPTS" in *--dump*) a shell "rm -rf $DIR/dump && mkdir -p $DIR/dump" ;; esac
list=""
for s in $SCENES; do list="$list scenes/$s"; done
{
  echo "device: $(a shell getprop ro.product.manufacturer) $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"
  echo "options:$OPTS${VARIANT:+, variant $VARIANT}"
} > "$OUT/log.txt"
a shell "cd $DIR && chmod 755 wb_htp_ranker && LD_LIBRARY_PATH=. ADSP_LIBRARY_PATH='$DIR;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp' \
  OMP_NUM_THREADS=${OMP_THREADS:-1} OMP_WAIT_POLICY=${OMP_WAIT:-passive} WB_PROF_DEBUG=${WB_PROF_DEBUG:-0} ${TASKSET:+taskset $TASKSET} ./wb_htp_ranker --model model --qnn . --out logits.bin$OPTS$list" \
  >> "$OUT/log.txt" 2>&1 || { echo "the runner failed:" >&2; tail -20 "$OUT/log.txt" >&2; exit 1; }
a pull "$DIR/logits.bin" "$OUT/" >/dev/null
case "$OPTS" in *--dump*) a pull "$DIR/dump" "$OUT/" >/dev/null ;; esac
echo "wrote $OUT"
grep '^summary' "$OUT/log.txt"
