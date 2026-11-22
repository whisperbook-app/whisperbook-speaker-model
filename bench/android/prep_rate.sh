#!/bin/sh
# Prepares the measured long book for MINUTES with nothing playing, on one device, and reports where the time
# went. It runs the app's opt-in test ImportAcceptanceTest#measurePreparationRateOfExplicitLargeBook, keeps the
# app's native timing lines and its worker's start and end from the logcat, samples the :preparation process
# and the device every 10 s, and ends with bench/android/native_timing.py's report.
#
#   bench/android/prep_rate.sh <serial> <minutes> <out dir>
#   SCREEN=on  bench/android/prep_rate.sh ...   wakes the device whenever its screen goes off
#   SCREEN=off bench/android/prep_rate.sh ...   turns the screen off first and never wakes it
#   COLLECT=only bench/android/prep_rate.sh ... collects a run that already ended on the device
#   TEST=<class#method> bench/android/prep_rate.sh ... runs another opt-in test of the measured book under the
#     same capture, e.g. com.whisperbook.modular.ChapterHandoverAcceptanceTest (app 1.5.18 and later), which ends
#     once the next unattributed chapter has its first take; it writes no preparation-rate.json
#
# A phone on wireless debugging drops off adb when it dozes: with the screen off, after about 2.5 minutes on the
# owner's phone. The test goes on in the app; this script waits for its result until MINUTES + 5 minutes, then
# stops. Wake the screen and run it again with COLLECT=only and the same out dir (the serial may have changed:
# adb mdns services).
#
# Always adb -s <serial>. Needs, on the device: the debug app (com.whisperbook.modular.debug) and its test APK,
# the measured book imported (files/verification/large-import-result.json), and
# files/verification/native-timing.enabled. It installs nothing; it leaves one empty marker file in the app's
# files (verification/prep-rate-start), and its sampler in /data/local/tmp/wb-prep-rate while it runs. It takes
# the device for MINUTES + 2 minutes: on the owner's phone, only with the owner's go-ahead.
#
# Writes <out dir>/: app-version.txt, logcat.txt (filtered), instrument.txt, preparation-rate.json,
# samples.tsv (every 10 s: time, the :preparation process's VmRSS and VmHWM in kB, MemAvailable kB, thermal
# status, then wakefulness, whether the sampler woke the screen, the worker's cpuset, the clocks of cpu 2 and
# cpu 7 in kHz, battery temperature in tenths of a degree, whether it is charging, and the workers' wake locks
# held now (app 1.5.11 and later: "preparation", "import", each with ":disabled" when the system ignores it,
# or "-"), and the skin temperature in degrees as the thermal service reads it (the one that sets the thermal
# status on the owner's phone); "-" where there is no worker or no such file), takes.ndjson (the take records written during the run: no book text, only frame
# counts and references), take-times.txt (each take's file time, frames and sample rate), battery-history.txt
# (the device's battery history from the run's start: CPU running, screen, Doze, Wi-Fi), native-timing.txt.
set -eu
[ $# -eq 3 ] || { echo "usage: $0 <serial> <minutes> <out dir>" >&2; exit 2; }
SERIAL=$1
MINUTES=$2
OUT=$3
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
P=com.whisperbook.modular.debug
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SCREEN=${SCREEN:-as-is}
COLLECT=${COLLECT:-}
RATE_TEST=com.whisperbook.modular.ImportAcceptanceTest#measurePreparationRateOfExplicitLargeBook
TEST=${TEST:-$RATE_TEST}
DEVICE=/data/local/tmp/wb-prep-rate
a() { "$ADB" -s "$SERIAL" "$@"; }
# A device on wireless debugging (host:port) can drop off adb, above all with its screen off: reconnect it.
reconnect() { case $SERIAL in *:*) "$ADB" connect "$SERIAL" > /dev/null 2>&1 || true ;; esac; }
case $SCREEN in on|off|as-is) ;; *) echo "SCREEN must be on, off or as-is" >&2; exit 2 ;; esac
case $COLLECT in only|'') ;; *) echo "COLLECT must be only or unset" >&2; exit 2 ;; esac
mkdir -p "$OUT"
LOGCAT=
SAMPLER=
stop_capture() {
  [ -z "$LOGCAT$SAMPLER" ] || kill $LOGCAT $SAMPLER 2>/dev/null || true
  [ -z "$LOGCAT$SAMPLER" ] || wait $LOGCAT $SAMPLER 2>/dev/null || true
  pkill -f "adb -s $SERIAL logcat" 2> /dev/null || true
}

if [ "$COLLECT" != only ]; then

a shell run-as $P test -f files/verification/native-timing.enabled ||
  { echo "files/verification/native-timing.enabled is missing: no timing lines would be logged" >&2; exit 1; }
a shell run-as $P test -f files/verification/large-import-result.json ||
  { echo "files/verification/large-import-result.json is missing: import the measured book first" >&2; exit 1; }
a shell dumpsys package $P | sed -n 's/^ *versionName=//p' | head -1 | tr -d '\r' > "$OUT/app-version.txt"

# The device-side sampler: one line per call.
cat > "$OUT/sample.sh" <<SAMPLER_HEAD
P=$P
SCREEN=$SCREEN
SAMPLER_HEAD
cat >> "$OUT/sample.sh" <<'SAMPLER_BODY'
wake=$(dumpsys power | awk -F= '/^ *mWakefulness=/ && w == "" { w = $2 } END { print w }')
woke=0
if [ "$SCREEN" = on ] && [ "$wake" != Awake ]; then input keyevent KEYCODE_WAKEUP; woke=1; fi
pid=$(pidof $P:preparation)
if [ -n "$pid" ]; then
  rss=$(awk '/VmRSS/{print $2}' /proc/$pid/status)
  hwm=$(awk '/VmHWM/{print $2}' /proc/$pid/status)
  cpuset=$(cat /proc/$pid/cpuset 2>/dev/null || echo -)
else
  rss=-; hwm=-; cpuset=-
fi
clock() { cat /sys/devices/system/cpu/cpu$1/cpufreq/scaling_cur_freq 2>/dev/null || echo -; }
# The workers' partial wake locks as the system lists them now, not its log of past locks.
lock=$(dumpsys power | awk '/^ *PARTIAL_WAKE_LOCK +.whisperbook:/ {
  match($0, /whisperbook:[a-z-]+/); n = substr($0, RSTART + 12, RLENGTH - 12)
  if ($0 ~ /DISABLED/) n = n ":disabled"; l = l (l == "" ? "" : ",") n }
  END { print (l == "" ? "-" : l) }')
skin=$(dumpsys thermalservice | awk '/^Current temperatures from HAL/ { f = 1 } f && /mName=skin,/ {
  match($0, /mValue=[0-9.]+/); print substr($0, RSTART + 7, RLENGTH - 7); exit }')
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date +%H:%M:%S)" "$rss" "$hwm" \
  "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" \
  "$(dumpsys thermalservice | awk -F': ' '/^Thermal Status: / && t == "" { t = $2 } END { print t }')" \
  "$wake" "$woke" "$cpuset" "$(clock 2)" "$(clock 7)" \
  "$(dumpsys battery | sed -n 's/^ *temperature: //p')" \
  "$(dumpsys battery | grep -cE '(AC|USB|Wireless) powered: true')" "$lock" "${skin:--}"
SAMPLER_BODY
a shell mkdir -p $DEVICE
a push "$OUT/sample.sh" $DEVICE/sample.sh > /dev/null
if [ "$SCREEN" = off ]; then a shell input keyevent KEYCODE_SLEEP; fi

# The takes made from here on are the store's small files newer than this marker.
a shell run-as $P touch files/verification/prep-rate-start
a logcat -c
# The log is captured again whenever adb drops; each capture starts with what the device still holds,
# so lines repeat, and the parts are merged into logcat.txt at the end.
(
  part=0
  while :; do
    part=$((part + 1))
    "$ADB" -s "$SERIAL" logcat -v threadtime WhisperbookNativeTiming:D WhisperbookPreparation:I \
      WhisperbookCommandRetry:I ActivityManager:I AndroidRuntime:E DEBUG:F libc:F '*:S' \
      > "$OUT/logcat-part-$part.txt" 2> /dev/null < /dev/null || true
    sleep 2
    reconnect
  done
) > /dev/null 2>&1 < /dev/null &
LOGCAT=$!
printf 'time\trss_kb\thwm_kb\tmem_available_kb\tthermal\twake\twoke\tcpuset\tcpu2_khz\tcpu7_khz\tbattery_tenths_c\tcharging\twake_lock\tskin_c\n' \
  > "$OUT/samples.tsv"
(
  while :; do
    a shell sh $DEVICE/sample.sh | tr -d '\r' >> "$OUT/samples.tsv" || reconnect
    sleep 10
  done
) > /dev/null 2>&1 < /dev/null &
SAMPLER=$!
trap 'stop_capture; a shell rm -rf $DEVICE || true' EXIT

start=$(date +%s)
a shell am instrument -w \
  -e class "$TEST" \
  -e run_private_large_pdf true -e prep_minutes "$MINUTES" \
  $P.test/androidx.test.runner.AndroidJUnitRunner > "$OUT/instrument.txt" 2>&1 || true
# If adb dropped, the test goes on in the app: wait for it to write its result.
deadline=$((start + MINUTES * 60 + 300))
until [ "$TEST" != "$RATE_TEST" ] ||
    a shell "run-as $P sh -c 'test files/verification/preparation-rate.json -nt files/verification/prep-rate-start'" \
    2> /dev/null || [ "$(date +%s)" -gt $deadline ]; do
  reconnect
  sleep 15
done
echo "wall_s $(($(date +%s) - start))" > "$OUT/summary.txt"
grep -E '^(OK|FAILURES|Tests run|Time:)' "$OUT/instrument.txt" >> "$OUT/summary.txt" || true
fi

if [ "$COLLECT" = only ]; then
  # What the device's log still holds, as one more part.
  part=$(($(ls "$OUT"/logcat-part-*.txt 2> /dev/null | wc -l) + 1))
  a logcat -d -v threadtime WhisperbookNativeTiming:D WhisperbookPreparation:I WhisperbookCommandRetry:I \
    ActivityManager:I AndroidRuntime:E DEBUG:F libc:F '*:S' > "$OUT/logcat-part-$part.txt"
  echo "collected $(date +%H:%M:%S) with COLLECT=only" >> "$OUT/summary.txt"
fi
echo "$TEST" > "$OUT/test.txt"
# Only the rate test writes preparation-rate.json: after another test the device holds an older run's.
if [ "$TEST" = "$RATE_TEST" ]; then
  a shell run-as $P cat files/verification/preparation-rate.json > "$OUT/preparation-rate.json"
else
  rm -f "$OUT/preparation-rate.json"
fi
# A timing record names its take and so matches too; native_timing.py keeps the takes.
a shell "run-as $P sh -c 'cd files/library/store/objects && find . -type f -newer ../../../verification/prep-rate-start -size -4k -exec grep -h whisperbook.take {} +'" |
  tr -d '\r' > "$OUT/takes.ndjson" || true
# When each take was written: what is left of a run whose log stopped when the device dropped off adb.
a shell "run-as $P sh -c 'cd files/library/store/objects && for f in \$(find . -type f -newer ../../../verification/prep-rate-start -size -4k); do if grep -q \"\\\"schema_id\\\":\\\"whisperbook.take\\\"\" \$f; then echo \$(stat -c %y \$f) \$(grep -o \"\\\"sample_frames\\\":[0-9]*\" \$f) \$(grep -o \"\\\"sample_rate\\\":[0-9]*\" \$f); fi; done'" |
  tr -d '\r' | sort > "$OUT/take-times.txt" || true
# The device's battery history from the run's start (its lines start with the device's month-day and time).
since=$(a shell run-as $P stat -c %y files/verification/prep-rate-start | cut -c6-19)
a shell dumpsys batterystats --history | tr -d '\r' |
  awk -v s="$since" '$1 ~ /^[0-9][0-9]-[0-9][0-9]$/ && ($1 " " $2) >= s' > "$OUT/battery-history.txt" || true
sleep 2
stop_capture
cat "$OUT"/logcat-part-*.txt | grep -v '^--------- beginning' | sort -u > "$OUT/logcat.txt"
echo "log captured in $(ls "$OUT"/logcat-part-*.txt | wc -l | tr -d ' ') part(s)" >> "$OUT/summary.txt"
a shell rm -rf $DEVICE || true
trap - EXIT

cat "$OUT/summary.txt"
echo "app $(cat "$OUT/app-version.txt"), screen $SCREEN"
awk -F'\t' 'NR > 1 && $3 != "-" && $3 + 0 > hwm { hwm = $3 + 0 }
  NR > 1 && (low == "" || $4 + 0 < low) { low = $4 + 0 }
  NR > 1 && $5 + 0 > heat { heat = $5 + 0 }
  NR > 1 && $14 != "-" && $14 + 0 > skin { skin = $14 + 0 }
  NR > 1 { samples++; if ($6 == "Awake") awake++; woke += $7; if ($13 ~ /preparation/) locked++; if ($13 ~ /import/) importing++; if ($13 ~ /disabled/) off++ }
  END { printf "preparation peak %.2f GB; lowest available memory %.2f GB; thermal status at most %d\n",
          hwm / 1048576, low / 1048576, heat
        printf "screen awake in %d of %d samples; woken %d times\n", awake, samples, woke
        printf "wake locks: preparation in %d samples, import in %d, disabled in %d\n", locked, importing, off
        printf "skin temperature at most %.1f C\n", skin }' "$OUT/samples.tsv"
if [ -f "$OUT/preparation-rate.json" ]; then
  python3 "$HERE/native_timing.py" "$OUT/logcat.txt" --takes "$OUT/takes.ndjson" \
    --rate-json "$OUT/preparation-rate.json" | tee "$OUT/native-timing.txt"
else
  python3 "$HERE/native_timing.py" "$OUT/logcat.txt" --takes "$OUT/takes.ndjson" | tee "$OUT/native-timing.txt"
fi
