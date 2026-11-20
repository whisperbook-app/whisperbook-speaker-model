#!/bin/sh
# Speed A/B on the phone: phase 2's runner (wb_htp_ranker, still in /data/local/tmp/wb-ranker-htp) against Cast's HTP
# bridge (htp_replay, pushed by run_htp_phone.sh), alternating, on the same scenes and fix 1's contexts, so the phone's
# state (clock, heat) is the same for both. Buckets 1,024 and 1,536 only, as one resident set, without --all-buckets.
#
#   bench/cast/ab_htp_phone.sh <serial> <tag> [scenes, default 100] [rounds, default 2]
#
# Writes work/htp/phone/out/ab-<tag>/{runner,bridge}-<round>.txt and both programs' logits. adb -s only; writes only
# under /data/local/tmp/wb-cast-htp (links to the old folder's model files, never into it).
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <tag> [scenes] [rounds]" >&2; exit 2; }
SERIAL=$1
TAG=$2
N=${3:-100}
ROUNDS=${4:-2}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
a() { adb -s "$SERIAL" "$@"; }
OLD=/data/local/tmp/wb-ranker-htp
DIR=/data/local/tmp/wb-cast-htp
a shell "[ -x $DIR/htp_replay ] && [ -f $DIR/ctx/branches_T1536.bin ]" || { echo "run run_htp_phone.sh first" >&2; exit 1; }
# The runner reads one model folder: fix 1's contexts and the old folder's CPU weights, as links.
a shell "mkdir -p $DIR/abmodel && cd $DIR/abmodel && for f in manifest.txt emb.f32 norms.f32 heads.onnx; do ln -sf $OLD/model/\$f \$f; done \
  && ln -sf $DIR/ctx/branches_T1024.bin branches_T1024.bin && ln -sf $DIR/ctx/branches_T1536.bin branches_T1536.bin"
list=$(python3 -c "import json,sys; s=[x for x in json.load(open(sys.argv[1])) if x['bucket'] < 2048][:int(sys.argv[2])]; print(' '.join('scenes/'+x['file'] for x in s))" "$ROOT/work/htp/phone/index.json" "$N")
OUT=$ROOT/work/htp/phone/out/ab-$TAG
rm -rf "$OUT"
mkdir -p "$OUT"
ENV="LD_LIBRARY_PATH=$OLD ADSP_LIBRARY_PATH='$OLD;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp' OMP_NUM_THREADS=1 OMP_WAIT_POLICY=passive"
r=1
while [ $r -le "$ROUNDS" ]; do
  a shell "cd $OLD && $ENV ./wb_htp_ranker --model $DIR/abmodel --qnn $OLD --out $DIR/ab-runner.bin --buckets 1024,1536 $list" > "$OUT/runner-$r.txt" 2>&1
  a shell "cd $OLD && $ENV ORT_DYLIB_PATH=$OLD/libonnxruntime.so $DIR/htp_replay --qnn $OLD --model $OLD/model --ctx $DIR/ctx --out $DIR/ab-bridge.bin $list" > "$OUT/bridge-$r.txt" 2>&1
  grep '^summary' "$OUT/runner-$r.txt" | head -1 | sed "s/^/round $r runner: /"
  grep '^summary' "$OUT/bridge-$r.txt" | head -1 | sed "s/^/round $r bridge: /"
  r=$((r + 1))
done
a pull "$DIR/ab-runner.bin" "$DIR/ab-bridge.bin" "$OUT/" >/dev/null
echo "wrote $OUT"
