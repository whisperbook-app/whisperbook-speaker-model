#!/bin/sh
# Cast's GPU profile (en-speaker-ranker-v1-gpu) on the phone, as run_ranker_htp_phone.sh does the NPU profile: a book's
# chain, written by `eval/phase3_parity.py --path gpu --emit <emit dir>`, replayed in one warm process
# (examples/ranker_replay.rs, built by HTP=1 GPU=1 bench/cast/build_android.sh; CHECK=1 for --check).
#
#   bench/cast/run_ranker_gpu_phone.sh <serial> <emit dir> [--check]   # the chain; --check: the dump build
#   bench/cast/run_ranker_gpu_phone.sh <serial> <emit dir> --errors    # the refusals (after a chain run)
#   bench/cast/run_ranker_gpu_phone.sh <serial> x --clean              # deletes the phone folder
#
# Always adb -s <serial>. Writes only under /data/local/tmp/wb-cast-ranker-gpu. The pack's assets are copied on the
# phone from the copies already there, each checked by sha256sum first: the DLC and QAIRT 2.52's two libraries in
# /data/local/tmp/wb-gpu-cast (bench/gpu/run_probe_phone.sh 252), heads.onnx in /data/local/tmp/wb-ranker-htp/model,
# the tokenizer in /data/local/tmp/wb-cast-ranker/store/objects. The runtime config names the two libraries with the
# SHA-256 the phone computes; Cast checks them against its own pins. The GPU's kernel folder is the store's
# (cache/en-speaker-ranker-v1-gpu/kernels), emptied before a chain run so the first load builds and keeps them.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <emit dir> [--check|--errors|--clean]" >&2; exit 2; }
SERIAL=$1
MODE=${3:-}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-cast-ranker-gpu
GPU=/data/local/tmp/wb-gpu-cast
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "$MODE" = --clean ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
EMIT=$(cd "$2" && pwd)
BOOK=$(basename "$EMIT" | sed 's/^phone-gpu-//')
STORE=$ROOT/work/phase3/store-$BOOK/objects

# The GPU pack (src/ranker/gpu.rs's pins) and where the phone already holds each asset.
PACK="e2f5a8a104be6d653bba6e9c9cc629a8b9d6e5f39fccf8a629fe95ca85a0c3fd /data/local/tmp/wb-ranker-htp/model/heads.onnx
9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1 /data/local/tmp/wb-cast-ranker/store/objects/9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1
831cfb87821c831357028453aa6cfc8930a03a951f1c8e507252fab34500879c $GPU/encoder.dlc"
ENV="LD_LIBRARY_PATH=$DIR ORT_DYLIB_PATH=$DIR/libonnxruntime.so"

STAGE=$EMIT/objects
rm -rf "$STAGE" && mkdir -p "$STAGE"
python3 -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1]))))" "$EMIT/objects.json" | while read -r sha; do
  echo "$PACK" | grep -q "^$sha " || ln "$STORE/$sha" "$STAGE/$sha"
done
a shell "mkdir -p $DIR/store/objects $DIR/store/profiles"
a push --sync "$STAGE/." "$DIR/store/objects/" >/dev/null
echo "$PACK" | while read -r sha src; do
  a shell "[ -f $DIR/store/objects/$sha ]" </dev/null && continue
  got=$(a shell "sha256sum $src" </dev/null | cut -d' ' -f1)
  [ "$got" = "$sha" ] || { echo "$src: sha256 $got, not $sha" >&2; exit 1; }
  a shell "cp $src $DIR/store/objects/$sha.part && mv $DIR/store/objects/$sha.part $DIR/store/objects/$sha" </dev/null
done
CONFIG=$EMIT/runtime-config.json
python3 - "$CONFIG" "$GPU" $(a shell "cd $GPU/lib && sha256sum libQnnGpu.so 252/libQnnSystem.so" | awk '{print $2"="$1}') <<'EOF'
import json, sys
out, gpu, pairs = sys.argv[1], sys.argv[2], dict(p.split("=") for p in sys.argv[3:])
files = [{"path": f"{gpu}/lib/libQnnGpu.so", "sha256": pairs["libQnnGpu.so"]},
         {"path": f"{gpu}/lib/252/libQnnSystem.so", "sha256": pairs["252/libQnnSystem.so"]}]
json.dump({"runtime_version": "2.52.0.261104", "library": f"{gpu}/lib/libQnnGpu.so", "runtime_files": files}, open(out, "w"))
EOF
a push "$CONFIG" "$DIR/store/profiles/en-speaker-ranker-v1-gpu.json" >/dev/null
a push --sync "$ROOT/work/bench/lib/libonnxruntime.so" "$DIR/" >/dev/null
a shell "rm -rf $DIR/inv && mkdir -p $DIR/inv"
for f in "$EMIT"/[0-9]*.json; do a push "$f" "$DIR/inv/" >/dev/null; done
device="device: $(a shell getprop ro.product.manufacturer) $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"

if [ "$MODE" = --errors ]; then
  # Each in a fresh process on the chain's first three attribute calls: the runtime config missing, the NPU path's
  # System library (QAIRT 2.44) configured, and a flipped byte in the DLC (in a second store of copies, deleted after).
  a push --sync "$ROOT/work/bench/cast/ranker_replay" "$DIR/" >/dev/null
  a shell "chmod 755 $DIR/ranker_replay"
  INV=$(cd "$EMIT" && ls [0-9]*-a*.json | head -3 | sed 's|^|inv/|' | tr '\n' ' ')
  OUT=$EMIT/phone-errors
  rm -rf "$OUT" && mkdir -p "$OUT"
  echo "$device" > "$OUT/log.txt"
  P=$DIR/store/profiles/en-speaker-ranker-v1-gpu.json
  echo "== runtime config missing" >> "$OUT/log.txt"
  a shell "mv $P $P.off && cd $DIR && $ENV ./ranker_replay store $INV; mv $P.off $P" >> "$OUT/log.txt" 2>&1
  echo "== the NPU path's libQnnSystem.so (QAIRT 2.44)" >> "$OUT/log.txt"
  S244=$(a shell "sha256sum $GPU/lib/244/libQnnSystem.so" | cut -d' ' -f1)
  a shell "cp $P $P.keep && sed -i 's|$GPU/lib/252/libQnnSystem.so\", \"sha256\": \"[0-9a-f]*\"|$GPU/lib/244/libQnnSystem.so\", \"sha256\": \"$S244\"|' $P \
    && cd $DIR && $ENV ./ranker_replay store $INV; mv $P.keep $P" >> "$OUT/log.txt" 2>&1
  echo "== a flipped byte in encoder.dlc" >> "$OUT/log.txt"
  DLC=831cfb87821c831357028453aa6cfc8930a03a951f1c8e507252fab34500879c
  a shell "rm -rf $DIR/flip && mkdir -p $DIR/flip/objects $DIR/flip/profiles && cp $P $DIR/flip/profiles/ \
    && cp $DIR/store/objects/* $DIR/flip/objects/ \
    && printf 'X' | dd of=$DIR/flip/objects/$DLC bs=1 seek=4096 conv=notrunc 2>/dev/null \
    && cd $DIR && $ENV ./ranker_replay flip $INV; rm -rf $DIR/flip" >> "$OUT/log.txt" 2>&1
  echo "wrote $OUT"
  grep -E '^==|failed|completed|unload' "$OUT/log.txt"
  exit 0
fi

if [ "$MODE" = --check ]; then
  BIN=$ROOT/work/bench/cast/check/ranker_replay
  OUT=$EMIT/phone-check
  DUMP="WB_RANKER_DEBUG_DUMP=$DIR/dump"
else
  BIN=$ROOT/work/bench/cast/ranker_replay
  OUT=$EMIT/phone
  DUMP=""
fi
a push --sync "$BIN" "$DIR/ranker_replay" >/dev/null
a shell "chmod 755 $DIR/ranker_replay && rm -rf $DIR/dump $DIR/store/cache && mkdir -p $DIR/dump"
rm -rf "$OUT" && mkdir -p "$OUT/objects"
{
  echo "$device"
  echo "binary: $(basename "$(dirname "$BIN")")/ranker_replay $(shasum -a 256 "$BIN" | cut -c1-16)"
  echo "MemAvailable before: $(a shell grep MemAvailable /proc/meminfo)"
} > "$OUT/log.txt"
a shell "cd $DIR && $ENV $DUMP ./ranker_replay store \$(ls inv/[0-9]*.json | sort)" >> "$OUT/log.txt" 2>&1
a pull "$DIR/inv/." "$OUT/" >/dev/null
[ -z "$DUMP" ] || a pull "$DIR/dump" "$OUT/" >/dev/null
for sha in $(cat "$OUT"/*.events.ndjson | python3 -c "
import json, sys
for line in sys.stdin:
    e = json.loads(line)
    for o in e.get('result', {}).get('output_refs', []):
        print(o['sha256'])"); do
  a pull "$DIR/store/objects/$sha" "$OUT/objects/" >/dev/null
done
echo "wrote $OUT"
tail -2 "$OUT/log.txt"
