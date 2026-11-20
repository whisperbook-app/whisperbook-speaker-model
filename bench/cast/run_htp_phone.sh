#!/bin/sh
# Phase 3, step 4, checkpoint 1: Cast's HTP bridge (work/bench/cast/htp_replay, built by HTP=1 build_android.sh) on
# the phone, on the phase-2 check's 757 scenes, against fix 1's phone logits (work/htp/phone/out/fix1-w-percentile/).
#
#   bench/cast/run_htp_phone.sh <serial> <tag> [--clean]
#   QNN_SYSTEM=<libQnnSystem.so> bench/cast/run_htp_phone.sh <serial> <tag>   # 2.44's HTP with another System library
#
# Always addresses the phone by serial (adb -s). Reuses what phase 2 left in /data/local/tmp/wb-ranker-htp (QAIRT
# 2.44's runtime libraries, the app's libonnxruntime.so, the CPU weights and heads, the scenes), after checking the CPU
# weights' and heads' SHA-256 against runs/v3/htp/branches; writes nothing there. Pushes htp_replay and fix 1's
# context binaries (VARIANT, default w-percentile) to /data/local/tmp/wb-cast-htp. Scenes run in the check's order
# (buckets 1,024 and 1,536, then 2,048), then the first five again, which makes the bridge swap back. Pulls the log
# and logits to work/htp/phone/out/cast-<tag>/. --clean deletes /data/local/tmp/wb-cast-htp. QAIRT is restricted
# (LICENCES.md): its files stay in /data/local/tmp. No Gradle tasks, nothing installed.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <tag> [--clean]" >&2; exit 2; }
SERIAL=$1
TAG=$2
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
a() { "$ADB" -s "$SERIAL" "$@"; }
OLD=/data/local/tmp/wb-ranker-htp
DIR=/data/local/tmp/wb-cast-htp
if [ "${3:-}" = --clean ]; then
  a shell "rm -rf $DIR"
  echo "deleted $DIR"
  exit 0
fi
VARIANT=${VARIANT:-w-percentile}
CTX=$ROOT/work/htp/branches/ctx/$VARIANT
BIN=$ROOT/work/bench/cast/htp_replay
CPU=$ROOT/runs/v3/htp/branches
INDEX=$ROOT/work/htp/phone/index.json
for f in "$BIN" "$CTX/branches_T1024.bin" "$CTX/branches_T1536.bin" "$CTX/branches_T2048_p0.bin" "$INDEX"; do
  [ -f "$f" ] || { echo "missing $f" >&2; exit 1; }
done

# The CPU weights and heads on the phone must be the ones fix 1 was measured with.
for f in cpu/manifest.txt cpu/emb.f32 cpu/norms.f32 heads.onnx; do
  want=$(shasum -a 256 "$CPU/$f" | cut -d' ' -f1)
  got=$(a shell "sha256sum $OLD/model/$(basename "$f")" | cut -d' ' -f1)
  [ "$want" = "$got" ] || { echo "$OLD/model/$(basename "$f") differs from $CPU/$f" >&2; exit 1; }
done
echo "CPU weights and heads on the phone: same SHA-256 as $CPU"

a shell "mkdir -p $DIR/ctx"
a push --sync "$BIN" "$DIR/" >/dev/null
a push --sync "$CTX/." "$DIR/ctx/" >/dev/null
a shell "chmod 755 $DIR/htp_replay"
QNNDIR=$OLD
if [ -n "${QNN_SYSTEM:-}" ]; then
  # The same QAIRT 2.44 HTP libraries, copied beside the System library given (the shell may not hard-link here).
  QNNDIR=$DIR/qnn
  a shell "rm -rf $QNNDIR && mkdir -p $QNNDIR && cp $OLD/libQnnHtp.so $OLD/libQnnHtpV73Stub.so $QNNDIR/"
  a push "$QNN_SYSTEM" "$QNNDIR/libQnnSystem.so" >/dev/null
fi

small=$(python3 -c "import json,sys; print(' '.join('scenes/'+s['file'] for s in json.load(open(sys.argv[1])) if s['bucket'] < 2048))" "$INDEX")
large=$(python3 -c "import json,sys; print(' '.join('scenes/'+s['file'] for s in json.load(open(sys.argv[1])) if s['bucket'] == 2048))" "$INDEX")
again=$(echo $small | tr ' ' '\n' | head -5 | tr '\n' ' ')

OUT=$ROOT/work/htp/phone/out/cast-$TAG
rm -rf "$OUT"
mkdir -p "$OUT"
{
  echo "device: $(a shell getprop ro.product.manufacturer) $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"
  echo "variant $VARIANT; Cast $(git -C "$ROOT/../wb-worktrees/cast-en-speaker-ranker" log --oneline -1)"
  echo "libQnnSystem.so: $(a shell "sha256sum $QNNDIR/libQnnSystem.so" | cut -c1-16)"
} > "$OUT/log.txt"
a shell "cd $OLD && LD_LIBRARY_PATH=$QNNDIR:$OLD ADSP_LIBRARY_PATH='$OLD;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp' \
  ORT_DYLIB_PATH=$OLD/libonnxruntime.so $DIR/htp_replay --qnn $QNNDIR --model $OLD/model --ctx $DIR/ctx \
  --out $DIR/logits.bin --all-buckets $small $large $again" >> "$OUT/log.txt" 2>&1 \
  || { echo "htp_replay failed:" >&2; tail -20 "$OUT/log.txt" >&2; exit 1; }
a pull "$DIR/logits.bin" "$OUT/" >/dev/null
echo "wrote $OUT"
grep -E '^(QNN|all buckets|loaded|summary)' "$OUT/log.txt"
