#!/bin/sh
# The GPU route on the phone: QAIRT 2.52's qnn-net-run on the GPU backend (libQnnGpu.so), v3's static encoder per
# bucket (bench/gpu/convert.sh), the 757 check scenes (bench/gpu/gpu.py inputs), one precision mode per run.
#
#   bench/gpu/run_phone.sh <serial> fp16|hybrid|fp32 [T ...]     # default buckets: 1024 1536 2048
#   bench/gpu/run_phone.sh <serial> x --clean                    # deletes the phone folder
#
# Always adb -s <serial>. Writes only under /data/local/tmp/wb-gpu (QAIRT files go to /data/local/tmp only and are
# never committed). Per bucket it times the whole run (wall clock, the phone shell's EPOCHREALTIME) and keeps QNN's basic
# profile (qnn-profiling-data_0.log; `toybox time -v` adds the process's Max RSS, which may not count GPU buffers; the .log beside it is a symlink adb cannot pull), read with qnn-profile-viewer (in Docker, as bench/gpu/convert.sh), then pulls the outputs to
# work/gpu/out/<mode>/ and the log to work/gpu/out/<mode>/log.txt. NOPULL=1 pulls only the profile (speed runs).
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <mode> [T ...] | <serial> x --clean" >&2; exit 2; }
SERIAL=$1
MODE=$2
shift 2
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
SDK=${GPU_SDK:-$HOME/qairt/2.52.0.261104}
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
DIR=/data/local/tmp/wb-gpu
a() { "$ADB" -s "$SERIAL" "$@"; }
a get-state >/dev/null
if [ "${1:-}" = --clean ]; then a shell rm -rf "$DIR"; echo "deleted $DIR"; exit 0; fi
case "$MODE" in fp16|hybrid|fp32) ;; *) echo "mode: fp16, hybrid or fp32" >&2; exit 2 ;; esac
W=$ROOT/work/gpu
a shell "mkdir -p $DIR/qnn $DIR/dlc $DIR/in $DIR/cfg"
for f in libQnnGpu.so libQnnModelDlc.so libQnnSystem.so libQnnGpuNetRunExtensions.so; do
  a push --sync "$SDK/lib/aarch64-android/$f" "$DIR/qnn/" >/dev/null
done
a push --sync "$SDK/bin/aarch64-android/qnn-net-run" "$DIR/qnn/" >/dev/null
a shell "chmod 755 $DIR/qnn/qnn-net-run"
a push --sync "$W/in/." "$DIR/in/" >/dev/null
OUT=$W/out/$MODE
mkdir -p "$OUT"
{
  echo "device: $(a shell getprop ro.product.model), soc $(a shell getprop ro.soc.model), android $(a shell getprop ro.build.version.release)"
  echo "QAIRT $(awk '/^version:/ {print $2}' "$SDK/sdk.yaml"), GPU backend, precision $MODE, perf_hint high"
} > "$OUT/log.txt"
for T in ${@:-1024 1536 2048}; do
  name=encoder_T${T}_fp32
  a push --sync "$W/dlc/$name.dlc" "$DIR/dlc/" >/dev/null
  graph=$(cat "$W/dlc/$name.graph")
  printf '{"graph_names": ["%s"], "precision_mode": "%s", "perf_hint": "high"}\n' "$graph" "$MODE" > "$W/cfg-gpu.json"
  printf '{"backend_extensions": {"shared_library_path": "%s/qnn/libQnnGpuNetRunExtensions.so", "config_file_path": "%s/cfg/%s_T%s_gpu.json"}}\n' \
    "$DIR" "$DIR" "$MODE" "$T" > "$W/cfg-ext.json"
  a push "$W/cfg-gpu.json" "$DIR/cfg/${MODE}_T${T}_gpu.json" >/dev/null
  a push "$W/cfg-ext.json" "$DIR/cfg/${MODE}_T${T}.json" >/dev/null
  scenes=$(wc -l < "$W/in/list_T$T.txt" | tr -d ' ')
  a shell "rm -rf $DIR/out/$MODE/T$T && mkdir -p $DIR/out/$MODE/T$T"
  echo "== T$T: $scenes scenes" >> "$OUT/log.txt"
  a shell "cd $DIR && t0=\$EPOCHREALTIME && LD_LIBRARY_PATH=$DIR/qnn toybox time -v ./qnn/qnn-net-run --backend $DIR/qnn/libQnnGpu.so \
    --model $DIR/qnn/libQnnModelDlc.so --dlc_path $DIR/dlc/$name.dlc --input_list $DIR/in/list_T$T.txt \
    --use_native_input_files --output_dir $DIR/out/$MODE/T$T --config_file $DIR/cfg/${MODE}_T$T.json \
    --profiling_level basic --log_level warn && t1=\$EPOCHREALTIME && echo wall_s \$t0 \$t1" \
    >> "$OUT/log.txt" 2>&1 || { echo "T$T failed:" >&2; tail -15 "$OUT/log.txt" >&2; exit 1; }
  rm -rf "$OUT/T$T"
  if [ "${NOPULL:-0}" = 1 ]; then
    mkdir -p "$OUT/T$T" && a pull "$DIR/out/$MODE/T$T/qnn-profiling-data_0.log" "$OUT/T$T/" >/dev/null
  else
    a pull "$DIR/out/$MODE/T$T" "$OUT/" >/dev/null
  fi
  a shell "rm -rf $DIR/out/$MODE/T$T"
  docker run --rm --platform linux/amd64 -v "$SDK:/qairt:ro" -v "$OUT/T$T:/p" -e LD_LIBRARY_PATH=/qairt/lib/x86_64-linux-clang \
    "${QAIRT_IMAGE:-zimage-qairt:2.44}" /qairt/bin/x86_64-linux-clang/qnn-profile-viewer --input_log /p/qnn-profiling-data_0.log \
    > "$OUT/T$T/profile.txt" 2>&1 || true
  grep -E "^== T$T|wall_s|Max RSS" "$OUT/log.txt" | tail -3
  grep -i -E "init|execute|avg|average|count" "$OUT/T$T/profile.txt" | head -12
done
rm -f "$W/cfg-gpu.json" "$W/cfg-ext.json"
echo "wrote $OUT"
