#!/bin/sh
# Replay a book's en-speaker-ranker-v1 chain (eval/phase3_parity.py --emit) on the phone, in one warm
# process (examples/ranker_replay.rs), as the app's import process would call Cast.
#
#   bench/cast/run_phone.sh <serial> <emit dir> [--clean]
#
# Always adb -s <serial>. Pushes the replay binary, the app's own libonnxruntime.so, the store objects
# the chain needs (model assets included) and the invocations to /data/local/tmp/wb-cast-ranker, runs,
# and pulls the log and events to <emit dir>/phone/. The folder stays for re-runs; --clean deletes it.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <emit dir> [--clean]" >&2; exit 2; }
SERIAL=$1
EMIT=$(cd "$2" && pwd)
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-cast-ranker
BOOK=$(basename "$EMIT" | sed 's/^phone-//')
STORE=$ROOT/work/phase3/store-$BOOK/objects
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "${3:-}" = "--clean" ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
STAGE=$EMIT/objects
rm -rf "$STAGE" && mkdir -p "$STAGE"
python3 -c "import json,sys; print('\n'.join(json.load(open(sys.argv[1]))))" "$EMIT/objects.json" | while read -r sha; do
  ln "$STORE/$sha" "$STAGE/$sha"
done
a shell "rm -rf $DIR/store $DIR/inv && mkdir -p $DIR/store/objects $DIR/inv"
a push --sync "$ROOT/work/bench/cast/ranker_replay" "$ROOT/work/bench/lib/libonnxruntime.so" "$DIR/" >/dev/null
a push --sync "$STAGE/." "$DIR/store/objects/" >/dev/null
for f in "$EMIT"/[0-9]*.json; do case "$f" in *.events.ndjson) ;; *) a push "$f" "$DIR/inv/" >/dev/null ;; esac; done
OUT=$EMIT/phone
rm -rf "$OUT" && mkdir -p "$OUT"
{
  echo "device: $(a shell getprop ro.product.manufacturer) $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"
  echo "MemAvailable before: $(a shell grep MemAvailable /proc/meminfo)"
} > "$OUT/log.txt"
a shell "cd $DIR && chmod 755 ranker_replay && LD_LIBRARY_PATH=. ORT_DYLIB_PATH=./libonnxruntime.so ./ranker_replay store \$(ls inv/[0-9]*.json | sort)" >> "$OUT/log.txt" 2>&1
a pull "$DIR/inv/." "$OUT/" >/dev/null
echo "wrote $OUT"
tail -1 "$OUT/log.txt"
