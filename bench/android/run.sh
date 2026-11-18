#!/bin/sh
# Run the ranker benchmark on one phone. Needs the phone connected and the owner's go-ahead.
#
#   bench/android/run.sh <serial> [threads] [model]
#
# Always addresses the phone by serial (adb -s); never runs without one. Copies the benchmark, the app's
# libonnxruntime.so, the model and the scenes to /data/local/tmp/wb-ranker-bench, runs it, pulls the
# output to work/bench/result-<serial>-<model>-<threads>t.txt, then deletes the folder on the phone.
# It installs nothing and touches no app.
set -eu
if [ $# -lt 1 ] || [ -z "$1" ]; then
  echo "usage: $0 <serial> [threads] [model]   (serial from 'adb devices')" >&2
  exit 2
fi
SERIAL=$1
THREADS=${2:-4}
MODEL=${3:-int8}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
OUT=$ROOT/work/bench
DIR=/data/local/tmp/wb-ranker-bench
MODEL_FILE=$ROOT/runs/v3/onnx/ranker-$MODEL.onnx

for f in "$OUT/ranker_bench" "$OUT/lib/libonnxruntime.so" "$MODEL_FILE" "$OUT/expected.json"; do
  [ -f "$f" ] || { echo "missing $f: run bench/android/build.sh and bench/export_scenes.py first" >&2; exit 1; }
done
"$ADB" -s "$SERIAL" get-state >/dev/null
RESULT=$OUT/result-$SERIAL-$MODEL-${THREADS}t.txt
{
  echo "device: $("$ADB" -s "$SERIAL" shell getprop ro.product.manufacturer) $("$ADB" -s "$SERIAL" shell getprop ro.product.model)"
  echo "soc: $("$ADB" -s "$SERIAL" shell getprop ro.soc.model), android $("$ADB" -s "$SERIAL" shell getprop ro.build.version.release)"
} > "$RESULT"
"$ADB" -s "$SERIAL" shell mkdir -p "$DIR/scenes"
"$ADB" -s "$SERIAL" push "$OUT/ranker_bench" "$OUT/lib/libonnxruntime.so" "$DIR/" >/dev/null
"$ADB" -s "$SERIAL" push "$MODEL_FILE" "$DIR/model.onnx" >/dev/null
"$ADB" -s "$SERIAL" push "$OUT/scenes/." "$DIR/scenes/" >/dev/null
"$ADB" -s "$SERIAL" shell "cd $DIR && chmod 755 ranker_bench && LD_LIBRARY_PATH=. ./ranker_bench model.onnx $THREADS scenes/*.bin" >> "$RESULT"
"$ADB" -s "$SERIAL" shell rm -rf "$DIR"
echo "wrote $RESULT"
tail -1 "$RESULT"
