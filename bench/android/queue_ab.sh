#!/bin/sh
# One build's turn in an A/B of app builds on the phone, from the same starting state (docs/merge-queue.md, P2/P3).
#
#   bench/android/queue_ab.sh <serial> <apk dir> <minutes> <out dir>
#
# <apk dir> holds app-debug.apk and app-debug-androidTest.apk. In order, it:
#   1. installs both APKs over the installed app (adb install -r: the app's data stays);
#   2. stops the app and puts its data back from the on-phone backup made before the A/B
#      (/data/data/<app>/bak-ab/<dir> for each of files, databases, shared_prefs, no_backup that the backup holds);
#   3. waits for the skin to be at most COOL_C (default 34.0) °C, for up to 20 minutes, waking the screen when it
#      goes off so that wireless adb stays up;
#   4. runs SCREEN=on bench/android/prep_rate.sh <serial> <minutes> <out dir>.
# Every build in one A/B therefore prepares the same passages from the same state, so its takes can be compared
# byte for byte with bench/android/compare_takes.py.
#
# Make the backup once, before the first build's turn, with the app stopped:
#   adb -s <serial> shell "run-as com.whisperbook.modular.debug sh -c \
#     'rm -rf bak-ab && mkdir bak-ab && for d in files databases shared_prefs no_backup; do [ -d \$d ] && cp -a \$d bak-ab/; done'"
# adb shell joins its arguments into one remote command line, so the run-as part is quoted as one string:
# otherwise the remote shell splits it at ';' and runs the rest as the shell user, outside the app's directory.
# Install in increasing versionCode order, or set DOWNGRADE=1 (adb install -d, allowed for this debuggable app) to
# run an A/B in the reverse order: run both orders when the phone's temperature drifts between turns.
# COOL_C (default 34.0) and COOL_MAX_S (default 1200) set the starting skin temperature and how long to wait for it.
# CONTINUE=1 installs and restores nothing: the run goes on from the state the last one left (<apk dir> is only
# recorded). TEST=<class#method> is passed on to prep_rate.sh, e.g. com.whisperbook.modular.ChapterHandoverAcceptanceTest.
set -eu
[ $# -eq 4 ] || { echo "usage: $0 <serial> <apk dir> <minutes> <out dir>" >&2; exit 2; }
S=$1 APKS=$2 MINUTES=$3 OUT=$4
P=com.whisperbook.modular.debug
ADB=${ADB:-/opt/homebrew/share/android-commandlinetools/platform-tools/adb}
COOL_C=${COOL_C:-34.0}
COOL_MAX_S=${COOL_MAX_S:-1200}
DOWNGRADE=${DOWNGRADE:-}
CONTINUE=${CONTINUE:-}
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
a() { "$ADB" -s "$S" "$@"; }
mkdir -p "$OUT"

if [ -z "$CONTINUE" ]; then
  a shell run-as $P test -d bak-ab/files || { echo "no backup at bak-ab/files" >&2; exit 1; }
  a install -r ${DOWNGRADE:+-d} "$APKS/app-debug.apk" > /dev/null
  a install -r ${DOWNGRADE:+-d} "$APKS/app-debug-androidTest.apk" > /dev/null
  a shell am force-stop $P
  a shell "run-as $P sh -c 'for d in files databases shared_prefs no_backup; do if [ -d bak-ab/\$d ]; then rm -rf \$d && cp -a bak-ab/\$d \$d; fi; done'"
  a shell "run-as $P sh -c 'du -sk files bak-ab/files'" > "$OUT/restore-du.txt"
fi
{
  echo "apk_dir=$APKS"
  echo "app_sha256=$(shasum -a 256 "$APKS/app-debug.apk" | cut -c1-16)"
  echo "voice_sha256=$(unzip -p "$APKS/app-debug.apk" lib/arm64-v8a/libwhisperbook_voice.so | shasum -a 256 | cut -c1-16)"
  echo "installed=$(a shell dumpsys package $P | sed -n 's/^ *versionName=//p' | head -1 | tr -d '\r')"
  if [ -z "$CONTINUE" ]; then echo "restored=$(date +%H:%M:%S)"; else echo "continued=$(date +%H:%M:%S)"; fi
  echo "test=${TEST:-preparation rate}"
} > "$OUT/ab.txt"

skin() {
  a shell dumpsys thermalservice | awk '/^Current temperatures from HAL/ { f = 1 }
    f && /mName=skin,/ { match($0, /mValue=[0-9.]+/); print substr($0, RSTART + 7, RLENGTH - 7); exit }'
}
t0=$(date +%s)
while :; do
  wake=$(a shell dumpsys power | awk -F= '/^ *mWakefulness=/ { print $2; exit }' | tr -d '\r')
  [ "$wake" = Awake ] || a shell input keyevent KEYCODE_WAKEUP
  v=$(skin)
  if [ -n "$v" ] && awk -v v="$v" -v c="$COOL_C" 'BEGIN { exit !(v <= c) }'; then break; fi
  [ $(( $(date +%s) - t0 )) -gt "$COOL_MAX_S" ] && { echo "skin still $v after $COOL_MAX_S s; running anyway" >> "$OUT/ab.txt"; break; }
  sleep 30
done
echo "cool_c=$COOL_C start=$(date +%H:%M:%S) skin=$(skin) battery=$(a shell dumpsys battery | sed -n 's/^ *level: //p' | tr -d '\r')%" >> "$OUT/ab.txt"

SCREEN=on "$HERE/prep_rate.sh" "$S" "$MINUTES" "$OUT"
