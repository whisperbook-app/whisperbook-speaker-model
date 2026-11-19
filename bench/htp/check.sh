#!/bin/sh
# The phone half of the phase-2 check: every scene of the check's books on the HTP, in two runner processes, because
# the three buckets do not fit in the HTP's address space at once (docs/phase-2.md): first the 1,024 and 1,536
# buckets together, then the 2,048 bucket alone. Needs the phone connected and the owner's go-ahead.
#
#   bench/htp/check.sh <serial> <tag> [runner options]
#
# Writes work/htp/phone/out/<tag>-a/ and <tag>-b/ (bench/htp/run.sh), and <tag>/logits.bin, both runs' logits
# together, for `compress/htp_branches.py collect --logits work/htp/phone/out/<tag>/logits.bin`. Environment settings
# (OMP_THREADS, OMP_WAIT, TASKSET, VARIANT) pass through to run.sh.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <tag> [runner options]" >&2; exit 2; }
SERIAL=$1
TAG=$2
shift 2
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
INDEX=$ROOT/work/htp/phone/index.json
small=$(python3 -c "import json,sys; print(' '.join(s['file'] for s in json.load(open(sys.argv[1])) if s['bucket'] < 2048))" "$INDEX")
large=$(python3 -c "import json,sys; print(' '.join(s['file'] for s in json.load(open(sys.argv[1])) if s['bucket'] == 2048))" "$INDEX")
"$ROOT/bench/htp/run.sh" "$SERIAL" "$TAG-a" --buckets 1024,1536 "$@" -- $small
"$ROOT/bench/htp/run.sh" "$SERIAL" "$TAG-b" --buckets 2048 "$@" -- $large
OUT=$ROOT/work/htp/phone/out
mkdir -p "$OUT/$TAG"
cat "$OUT/$TAG-a/logits.bin" "$OUT/$TAG-b/logits.bin" > "$OUT/$TAG/logits.bin"
echo "wrote $OUT/$TAG/logits.bin"
