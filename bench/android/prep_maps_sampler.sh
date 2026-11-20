#!/bin/sh
# Runs ON the phone, read-only: waits for the app's :preparation process (up to 2 min), then about every 0.3 s until
# it exits writes one line to /data/local/tmp/wb-app-ranker/maps.tsv: the time, pid, VmRSS and VmHWM (kB), threads,
# and the number of memory mappings and of Scudo's primary, primary_reserve and secondary mappings. It keeps the last
# two full /proc/<pid>/maps snapshots (maps-last.txt, maps-prev.txt) so mapping sizes can be computed off the phone.
# run-as reads the debuggable app's own maps.
#
#   adb -s <serial> push bench/android/prep_maps_sampler.sh /data/local/tmp/wb-app-ranker/
#   adb -s <serial> shell sh /data/local/tmp/wb-app-ranker/prep_maps_sampler.sh     # then start preparation in the app
P=com.whisperbook.modular.debug
D=/data/local/tmp/wb-app-ranker
OUT=$D/maps.tsv
echo "time	pid	rss_kb	hwm_kb	threads	maps	primary	primary_reserve	secondary" > $OUT
rm -f $D/maps-last.txt $D/maps-prev.txt
i=0
while [ -z "$(pidof $P:preparation)" ] && [ $i -lt 1200 ]; do sleep 0.1; i=$((i+1)); done
pid=$(pidof $P:preparation)
while [ -n "$pid" ] && [ -d /proc/$pid ]; do
  st=$(awk '/VmRSS/{r=$2} /VmHWM/{h=$2} /Threads/{t=$2} END{print r"\t"h"\t"t}' /proc/$pid/status 2>/dev/null)
  run-as $P cat /proc/$pid/maps > $D/maps-new.txt 2>/dev/null
  [ -s $D/maps-new.txt ] && { [ -f $D/maps-last.txt ] && mv $D/maps-last.txt $D/maps-prev.txt; mv $D/maps-new.txt $D/maps-last.txt; }
  m=$(awk '{n++} /scudo:primary\]/{p++} /scudo:primary_reserve/{r++} /scudo:secondary/{s++} END{printf "%d\t%d\t%d\t%d", n, p, r, s}' $D/maps-last.txt)
  echo "$(date +%H:%M:%S.%N | cut -c1-12)	$pid	$st	$m" >> $OUT
  sleep 0.2
done
echo "exited $(date +%H:%M:%S.%N | cut -c1-12)" >> $OUT
