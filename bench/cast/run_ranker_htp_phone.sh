#!/bin/sh
# Phase 3, step 4, step 2: Cast's NPU profile (en-speaker-ranker-v1-htp) on the phone. A book's chain, written by
# `eval/phase3_parity.py --path htp --emit <emit dir>`, is replayed in one warm process (examples/ranker_replay.rs), as
# the app's import process would call Cast.
#
#   bench/cast/run_ranker_htp_phone.sh <serial> <emit dir> [--check]   # the chain; --check: the dump build
#   bench/cast/run_ranker_htp_phone.sh <serial> <emit dir> --errors    # check 5: the refusals (after a chain run)
#   bench/cast/run_ranker_htp_phone.sh <serial> x --clean              # deletes the phone folder
#
# --check runs work/bench/cast/check/ranker_replay (CHECK=1 HTP=1 bench/cast/build_android.sh), which writes the
# ranker's per-chapter dump for `eval/phase3_parity.py --path htp --phone <emit dir>/phone`; without it, the plain
# release build (HTP=1 bench/cast/build_android.sh), for speed and memory. Both pull the log, the events and the
# objects the events name to <emit dir>/phone/.
#
# Always adb -s <serial>. Writes only under /data/local/tmp/wb-cast-ranker-htp. The NPU pack's large assets are copied
# on the phone (the shell may not hard-link there) from the copies already there, each checked by sha256sum first:
# fix 1's contexts in /data/local/tmp/wb-cast-htp/ctx, the CPU weights and heads in /data/local/tmp/wb-ranker-htp/model,
# the tokenizer in /data/local/tmp/wb-cast-ranker/store/objects. The runtime (Cast 1.5.1 on): QAIRT 2.44's HTP
# backend, stub and skel from /data/local/tmp/wb-ranker-htp and 2.52's libQnnSystem.so (pushed from the SDK, GPU_SDK),
# copied together into /data/local/tmp/wb-cast-ranker-htp/qnn, named in the runtime config with the SHA-256 the phone
# computes; Cast checks them against its own pins. --errors also tries 2.44's System library.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <emit dir> [--check|--errors|--clean]" >&2; exit 2; }
SERIAL=$1
MODE=${3:-}
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-cast-ranker-htp
OLD=/data/local/tmp/wb-ranker-htp
QNN=$DIR/qnn
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "$MODE" = --clean ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
EMIT=$(cd "$2" && pwd)
BOOK=$(basename "$EMIT" | sed 's/^phone-htp-//')
STORE=$ROOT/work/phase3/store-$BOOK/objects

# The NPU pack (src/ranker/npu.rs's pins) and where the phone already holds each asset.
PACK="e2f5a8a104be6d653bba6e9c9cc629a8b9d6e5f39fccf8a629fe95ca85a0c3fd $OLD/model/heads.onnx
9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1 /data/local/tmp/wb-cast-ranker/store/objects/9fd55248d51d33976b324fc11592e28071da7d41e0e9401dfb7082e30574b7b1
a727af52b1d3405d5c86bb9edbc6e25ec2e6c368f6908e6b3d71d13283e8c2e3 $OLD/model/manifest.txt
2a3da5b03931c97120fe331c0d027f860a35a5a8538e3dc7b10d927931d96a20 $OLD/model/emb.f32
41d04d22d3c57cc246caa50bacefcef85c5d6867757531b5b2a5e68dd1084704 $OLD/model/norms.f32
3bc9fbe80b7d90e6b2a93deb7104e0ae523042179617a7579c4cf5c0bf47d8f7 /data/local/tmp/wb-cast-htp/ctx/branches_T1024.bin
984a3b3016ed5df62ce36f879f87553b0086ec736e4a064884230ef4a699bcdc /data/local/tmp/wb-cast-htp/ctx/branches_T1536.bin
1bb56258f409f541e04cfe68cd8b266e2ec00ac081a3d180131255f6ca3fc5d4 /data/local/tmp/wb-cast-htp/ctx/branches_T2048_p0.bin
796af37f695cc4bdf80cbe260c5a92b8c80808b7989bc2c86bc5920f5e697de9 /data/local/tmp/wb-cast-htp/ctx/branches_T2048_p1.bin
f77f2fc2fca131b5b6fed1a17262e0df7ba00aa6e4eaa243d7c6e2a36773a7f9 /data/local/tmp/wb-cast-htp/ctx/branches_T2048_p2.bin
baafbff528126e7593ed35ecdcedacef98dfecb95808d9b48b5b292d1351489e /data/local/tmp/wb-cast-htp/ctx/branches_T2048_p3.bin"
ENV="LD_LIBRARY_PATH=$DIR:$QNN ADSP_LIBRARY_PATH='$QNN;/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp;/system/lib/rfsa/adsp;/dsp' ORT_DYLIB_PATH=$DIR/libonnxruntime.so"

# The store: the chain's other objects pushed, the pack linked, the runtime config written.
STAGE=$EMIT/objects
rm -rf "$STAGE" && mkdir -p "$STAGE"
python3 -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1]))))" "$EMIT/objects.json" | while read -r sha; do
  echo "$PACK" | grep -q "^$sha " || ln "$STORE/$sha" "$STAGE/$sha"
done
a shell "mkdir -p $DIR/store/objects $DIR/store/profiles && rm -rf $QNN && mkdir -p $QNN \
  && cp $OLD/libQnnHtp.so $OLD/libQnnHtpV73Stub.so $OLD/libQnnHtpV73Skel.so $QNN/"
a push "$SDK/lib/aarch64-android/libQnnSystem.so" "$QNN/" >/dev/null
a push --sync "$STAGE/." "$DIR/store/objects/" >/dev/null
echo "$PACK" | while read -r sha src; do
  a shell "[ -f $DIR/store/objects/$sha ]" </dev/null && continue
  got=$(a shell "sha256sum $src" </dev/null | cut -d' ' -f1)
  [ "$got" = "$sha" ] || { echo "$src: sha256 $got, not $sha" >&2; exit 1; }
  a shell "cp $src $DIR/store/objects/$sha.part && mv $DIR/store/objects/$sha.part $DIR/store/objects/$sha" </dev/null
done
CONFIG=$EMIT/runtime-config.json
python3 - "$CONFIG" "$QNN" $(a shell "cd $QNN && sha256sum libQnnHtp.so libQnnSystem.so libQnnHtpV73Stub.so libQnnHtpV73Skel.so" | awk '{print $2"="$1}') <<'EOF'
import json, sys
out, qnn, pairs = sys.argv[1], sys.argv[2], dict(p.split("=") for p in sys.argv[3:])
files = [{"path": f"{qnn}/{n}", "sha256": pairs[n]} for n in ("libQnnHtp.so", "libQnnSystem.so", "libQnnHtpV73Stub.so", "libQnnHtpV73Skel.so")]
json.dump({"runtime_version": "2.44.0.260225", "library": f"{qnn}/libQnnHtp.so", "runtime_files": files}, open(out, "w"))
EOF
a push "$CONFIG" "$DIR/store/profiles/en-speaker-ranker-v1-htp.json" >/dev/null
a push --sync "$ROOT/work/bench/lib/libonnxruntime.so" "$DIR/" >/dev/null
a shell "rm -rf $DIR/inv && mkdir -p $DIR/inv"
for f in "$EMIT"/[0-9]*.json; do a push "$f" "$DIR/inv/" >/dev/null; done
device="device: $(a shell getprop ro.product.manufacturer) $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"

if [ "$MODE" = --errors ]; then
  # Check 5, each in a fresh process on the chain's first three attribute calls (the chain's earlier outputs are in the
  # store from a chain run): the runtime config missing, ADSP_LIBRARY_PATH without the libraries' folder, and a flipped
  # byte in a context binary (in a second store of copies, deleted afterwards).
  a push --sync "$ROOT/work/bench/cast/ranker_replay" "$DIR/" >/dev/null
  a shell "chmod 755 $DIR/ranker_replay"
  INV=$(cd "$EMIT" && ls [0-9]*-a*.json | head -3 | sed 's|^|inv/|' | tr '\n' ' ')
  OUT=$EMIT/phone-errors
  rm -rf "$OUT" && mkdir -p "$OUT"
  echo "$device" > "$OUT/log.txt"
  P=$DIR/store/profiles/en-speaker-ranker-v1-htp.json
  echo "== runtime config missing" >> "$OUT/log.txt"
  a shell "mv $P $P.off && cd $DIR && $ENV ./ranker_replay store $INV; mv $P.off $P" >> "$OUT/log.txt" 2>&1
  echo "== QAIRT 2.44's libQnnSystem.so" >> "$OUT/log.txt"
  S244=$(a shell "sha256sum $OLD/libQnnSystem.so" | cut -d' ' -f1)
  a shell "cp $P $P.keep && sed -i 's|$QNN/libQnnSystem.so\", \"sha256\": \"[0-9a-f]*\"|$OLD/libQnnSystem.so\", \"sha256\": \"$S244\"|' $P \
    && cd $DIR && $ENV ./ranker_replay store $INV; mv $P.keep $P" >> "$OUT/log.txt" 2>&1
  echo "== ADSP_LIBRARY_PATH without $QNN" >> "$OUT/log.txt"
  a shell "cd $DIR && $ENV ADSP_LIBRARY_PATH='/vendor/dsp/cdsp;/vendor/lib/rfsa/adsp' ./ranker_replay store $INV" >> "$OUT/log.txt" 2>&1
  echo "== a flipped byte in branches_T1024.bin" >> "$OUT/log.txt"
  T1024=3bc9fbe80b7d90e6b2a93deb7104e0ae523042179617a7579c4cf5c0bf47d8f7
  a shell "rm -rf $DIR/flip && mkdir -p $DIR/flip/objects $DIR/flip/profiles && cp $P $DIR/flip/profiles/ \
    && cp $DIR/store/objects/* $DIR/flip/objects/ \
    && printf 'X' | dd of=$DIR/flip/objects/$T1024 bs=1 seek=4096 conv=notrunc 2>/dev/null \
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
a shell "chmod 755 $DIR/ranker_replay && rm -rf $DIR/dump && mkdir -p $DIR/dump"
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
