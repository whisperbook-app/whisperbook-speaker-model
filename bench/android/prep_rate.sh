#!/bin/sh
# Prepares the measured long book for MINUTES with nothing playing, on one device, and reports where the time
# went. It runs the app's opt-in test ImportAcceptanceTest#measurePreparationRateOfExplicitLargeBook, keeps the
# app's native timing lines and its worker's start and end from the logcat, samples the :preparation process's
# memory every 10 s, and ends with bench/android/native_timing.py's report.
#
#   bench/android/prep_rate.sh <serial> <minutes> <out dir>
#
# Always adb -s <serial>. Needs, on the device: the debug app (com.whisperbook.modular.debug) and its test APK,
# the measured book imported (files/verification/large-import-result.json), and
# files/verification/native-timing.enabled. It installs nothing; it leaves one empty marker file in the app's
# files (verification/prep-rate-start). It takes the device for MINUTES + 2 minutes: on the owner's phone, only
# with the owner's go-ahead.
#
# Writes <out dir>/: app-version.txt, logcat.txt (filtered), instrument.txt, preparation-rate.json,
# samples.tsv (time, VmRSS kB, VmHWM kB, MemAvailable kB, thermal status), takes.ndjson (the take records
# written during the run: no book text, only frame counts and references), native-timing.txt.
set -eu
[ $# -eq 3 ] || { echo "usage: $0 <serial> <minutes> <out dir>" >&2; exit 2; }
SERIAL=$1
MINUTES=$2
OUT=$3
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
P=com.whisperbook.modular.debug
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
a() { "$ADB" -s "$SERIAL" "$@"; }
mkdir -p "$OUT"

a shell run-as $P test -f files/verification/native-timing.enabled ||
  { echo "files/verification/native-timing.enabled is missing: no timing lines would be logged" >&2; exit 1; }
a shell run-as $P test -f files/verification/large-import-result.json ||
  { echo "files/verification/large-import-result.json is missing: import the measured book first" >&2; exit 1; }
a shell dumpsys package $P | sed -n 's/^ *versionName=//p' | head -1 | tr -d '\r' > "$OUT/app-version.txt"

# The takes made from here on are the store's small files newer than this marker.
a shell run-as $P touch files/verification/prep-rate-start
a logcat -c
# adb itself is the background job, so that stopping it leaves nothing behind holding this script's output.
"$ADB" -s "$SERIAL" logcat -v threadtime WhisperbookNativeTiming:D WhisperbookPreparation:I \
  WhisperbookCommandRetry:I ActivityManager:I AndroidRuntime:E DEBUG:F libc:F '*:S' \
  > "$OUT/logcat.txt" 2> /dev/null < /dev/null &
LOGCAT=$!
printf 'time\trss_kb\thwm_kb\tmem_available_kb\tthermal\n' > "$OUT/samples.tsv"
(
  while :; do
    a shell "pid=\$(pidof $P:preparation); [ -n \"\$pid\" ] && printf '%s\t%s\t%s\t%s\t%s\n' \"\$(date +%H:%M:%S)\" \
      \"\$(awk '/VmRSS/{print \$2}' /proc/\$pid/status)\" \"\$(awk '/VmHWM/{print \$2}' /proc/\$pid/status)\" \
      \"\$(awk '/MemAvailable/{print \$2}' /proc/meminfo)\" \
      \"\$(dumpsys thermalservice | sed -n 's/^Thermal Status: //p' | head -1)\"" | tr -d '\r' >> "$OUT/samples.tsv" || true
    sleep 10
  done
) > /dev/null 2>&1 < /dev/null &
SAMPLER=$!
trap 'kill $LOGCAT $SAMPLER 2>/dev/null || true' EXIT

start=$(date +%s)
a shell am instrument -w \
  -e class com.whisperbook.modular.ImportAcceptanceTest#measurePreparationRateOfExplicitLargeBook \
  -e run_private_large_pdf true -e prep_minutes "$MINUTES" \
  $P.test/androidx.test.runner.AndroidJUnitRunner > "$OUT/instrument.txt" 2>&1 || true
echo "wall_s $(($(date +%s) - start))" > "$OUT/summary.txt"
grep -E '^(OK|FAILURES|Tests run|Time:)' "$OUT/instrument.txt" >> "$OUT/summary.txt" || true
a shell run-as $P cat files/verification/preparation-rate.json > "$OUT/preparation-rate.json"
# A timing record names its take and so matches too; native_timing.py keeps the takes.
a shell "run-as $P sh -c 'cd files/library/store/objects && find . -type f -newer ../../../verification/prep-rate-start -size -4k -exec grep -h whisperbook.take {} +'" |
  tr -d '\r' > "$OUT/takes.ndjson" || true
sleep 2
kill $LOGCAT $SAMPLER 2>/dev/null || true
wait $LOGCAT $SAMPLER 2>/dev/null || true
trap - EXIT

cat "$OUT/summary.txt"
echo "app $(cat "$OUT/app-version.txt")"
awk -F'\t' 'NR > 1 && $3 > hwm { hwm = $3 } NR > 1 && (low == "" || $4 < low) { low = $4 }
  END { printf "preparation peak %.2f GB; lowest available memory %.2f GB\n", hwm / 1048576, low / 1048576 }' "$OUT/samples.tsv"
python3 "$HERE/native_timing.py" "$OUT/logcat.txt" --takes "$OUT/takes.ndjson" \
  --rate-json "$OUT/preparation-rate.json" | tee "$OUT/native-timing.txt"
