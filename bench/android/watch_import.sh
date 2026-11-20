#!/bin/sh
# Watch an import in the real app on the phone, read-only. Every INTERVAL seconds (default 10) one line goes to
# <out dir>/samples.tsv: the time, the import attempt, the pid, VmRSS, VmHWM (kB) and %CPU of the :import,
# :preparation and main processes, the phone's MemAvailable (kB), its thermal status and the battery temperature
# (tenths of a degree), then the import's status and the preparation status. A logcat (threadtime; main, system and crash buffers)
# runs beside it into <out dir>/logcat.txt. Writes nothing on the phone but its sampler script in
# /data/local/tmp/wb-app-ranker. Stops after the import reaches ready, failed or cancelled and :preparation has
# exited for IDLE_STOP samples (default 2), or when neither has run for 6 samples, either only after an :import or
# :preparation process has been seen; or after MAX_MINUTES (default 240). A worker that crashes and restarts leaves
# gaps: raise IDLE_STOP to keep watching through them.
#
#   bench/android/watch_import.sh <serial> <out dir> [interval]
#
# Always adb -s <serial>. The app is the debug build (com.whisperbook.modular.debug). Per-stage native timings
# (WhisperbookNativeTiming in the logcat) need files/verification/native-timing.enabled in the app's files first.
set -eu
[ $# -ge 2 ] || { echo "usage: $0 <serial> <out dir> [interval]" >&2; exit 2; }
SERIAL=$1
OUT=$2
INTERVAL=${3:-10}
MAX_MINUTES=${MAX_MINUTES:-240}
IDLE_STOP=${IDLE_STOP:-2}
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
P=com.whisperbook.modular.debug
PHONE=/data/local/tmp/wb-app-ranker
a() { "$ADB" -s "$SERIAL" "$@"; }
mkdir -p "$OUT"
cat > "$OUT/sample.sh" <<EOF
P=$P
EOF
cat >> "$OUT/sample.sh" <<'EOF'
id=$(run-as $P cat files/library/requested-import.json 2>/dev/null | sed -n 's/.*"id":"\([^"]*\)".*/\1/p')
st=$(run-as $P cat files/library/imports/$id/status.json 2>/dev/null | tr -d '\n')
proc() {
  pid=$(pidof $P${1:+:$1})
  if [ -n "$pid" ]; then
    printf '%s\t%s\t%s\t%s' "$pid" "$(awk '/VmRSS/{print $2}' /proc/$pid/status)" \
      "$(awk '/VmHWM/{print $2}' /proc/$pid/status)" "$(ps -o %CPU= -p $pid | tr -d ' ')"
  else printf -- '-\t-\t-\t-'; fi
}
prep=$(run-as $P cat files/library/preparation.json 2>/dev/null | tr -d '\n' | cut -c1-300)
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date +%H:%M:%S)" "$id" "$(proc import)" "$(proc preparation)" "$(proc)" \
  "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" \
  "$(dumpsys thermalservice | sed -n 's/^Thermal Status: //p' | head -1)" \
  "$(dumpsys battery | sed -n 's/^ *temperature: //p')" "$st" "$prep"
EOF
a push "$OUT/sample.sh" "$PHONE/sample.sh" >/dev/null
printf 'time\tattempt\timport_pid\timport_rss_kb\timport_hwm_kb\timport_cpu\tprep_pid\tprep_rss_kb\tprep_hwm_kb\tprep_cpu\tmain_pid\tmain_rss_kb\tmain_hwm_kb\tmain_cpu\tmem_available_kb\tthermal\tbattery_tenths_c\timport_status\tpreparation\n' > "$OUT/samples.tsv"
# adb itself in the background, not the a() function: $! must be adb's pid for the trap to stop it.
"$ADB" -s "$SERIAL" logcat -v threadtime -b main,system,crash > "$OUT/logcat.txt" 2>&1 &
LOGCAT=$!
trap 'kill $LOGCAT 2>/dev/null || true' EXIT INT TERM
idle=0
seen=0
end=$(( $(date +%s) + MAX_MINUTES * 60 ))
while [ "$(date +%s)" -lt "$end" ]; do
  line=$(a shell sh "$PHONE/sample.sh" 2>&1 | tr -d '\r') || { echo "adb failed: $line" >> "$OUT/samples.tsv"; break; }
  echo "$line" >> "$OUT/samples.tsv"
  state=$(echo "$line" | cut -f18 | sed -n 's/.*"state":"\([^"]*\)".*/\1/p')
  import_pid=$(echo "$line" | cut -f3)
  prep_pid=$(echo "$line" | cut -f7)
  if [ "$import_pid" = - ] && [ "$prep_pid" = - ]; then idle=$((idle + 1)); else idle=0; seen=1; fi
  if [ "$seen" = 0 ]; then sleep "$INTERVAL"; continue; fi
  case $state in ready|failed|cancelled|error) [ "$prep_pid" = - ] && [ "$idle" -ge "$IDLE_STOP" ] && break ;; esac
  [ "$idle" -ge 6 ] && [ "$idle" -ge "$IDLE_STOP" ] && break
  sleep "$INTERVAL"
done
echo "stopped $(date +%H:%M:%S)" >> "$OUT/samples.tsv"
