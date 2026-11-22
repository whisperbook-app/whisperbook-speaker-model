#!/usr/bin/env python3
"""Where a passage's preparation time goes, from the app's native timing log.

Reads a logcat that holds the app's `WhisperbookNativeTiming` lines (written when
`files/verification/native-timing.enabled` exists in the app's files) and prints,
for one process:

- the time per recording, and per operation: calls, mean, total and share of the wall time;
- how many native calls were in flight at once, as shares of the wall time;
- the audio made per second of preparation: exactly with --takes (the take records written during the run,
  one JSON per line, as bench/android/prep_rate.sh collects them), or roughly with --rate-json (the test's
  playlist average times the number of recordings).

A line's timestamp is taken as the call's end, and `elapsed_ms` as its length.

    python3 bench/android/native_timing.py work/phase4/prep-rate-emu-1.5.9/logcat.txt \
        --takes work/phase4/prep-rate-emu-1.5.9/takes.ndjson
"""

from __future__ import annotations

import argparse
import collections
import datetime
import json
import re
import sys

LINE = re.compile(
    r"^\d\d-\d\d (\d\d:\d\d:\d\d\.\d+)\s+(\d+)\s+(\d+) \w WhisperbookNativeTiming: (.*)$"
)
# The outer measurement of each call. `stage_native` and `conductor_native` time the
# same calls from inside the JNI function, so counting them too would double the totals.
OUTER = {"stage", "conductor", "grants", "closure"}
RECORDING = "voice.synthesize"


def parse(path: str):
    calls = []
    day = datetime.timedelta(0)
    previous = None
    with open(path, errors="replace") as handle:
        for line in handle:
            match = LINE.match(line)
            if not match:
                continue
            fields = dict(part.split("=", 1) for part in match.group(4).split() if "=" in part)
            if fields.get("kind") not in OUTER or "elapsed_ms" not in fields:
                continue
            if fields["kind"] == "stage" and fields.get("operation", "").startswith("conductor."):
                continue  # logged again as kind=conductor
            stamp = datetime.datetime.strptime(match.group(1), "%H:%M:%S.%f")
            if previous is not None and stamp < previous - datetime.timedelta(hours=12):
                day += datetime.timedelta(days=1)  # the log ran past midnight
            previous = stamp
            end = (stamp + day - datetime.datetime(1900, 1, 1)).total_seconds()
            elapsed = int(fields["elapsed_ms"]) / 1000.0
            operation = fields.get("operation", "none")
            if operation == "none":
                operation = fields.get("action", "none")
            if operation == "none":
                operation = fields["kind"]
            if fields.get("collection", "none") != "none":
                operation += f" ({fields['collection']})"
            calls.append(
                {
                    "pid": int(match.group(2)),
                    "tid": int(match.group(3)),
                    "kind": fields["kind"],
                    "operation": operation,
                    "start": end - elapsed,
                    "end": end,
                    "elapsed": elapsed,
                }
            )
    return calls


def in_flight_shares(calls, start: float, end: float):
    """Share of [start, end] spent with 0, 1, 2 and 3 or more calls in flight."""
    edges = []
    for call in calls:
        edges.append((max(call["start"], start), 1))
        edges.append((min(call["end"], end), -1))
    edges.sort()
    spent = collections.Counter()
    depth, cursor = 0, start
    for moment, step in edges:
        spent[min(depth, 3)] += moment - cursor
        cursor = moment
        depth += step
    spent[min(depth, 3)] += end - cursor
    wall = end - start
    return {depth: spent[depth] / wall for depth in range(4)}


def takes_audio(path: str) -> tuple[int, float]:
    """The number of takes in a file of JSON lines, and their audio in seconds."""
    count, seconds = 0, 0.0
    with open(path, errors="replace") as handle:
        for line in handle:
            try:
                record = json.loads(line)
            except ValueError:
                continue
            # A timing record names its take, so the line matches a search for takes too.
            if isinstance(record, dict) and record.get("schema_id") == "whisperbook.take":
                count += 1
                seconds += record["sample_frames"] / record["sample_rate"]
    return count, seconds


def report(calls, pid: int, audio: tuple[str, float, float | None] | None) -> None:
    mine = [call for call in calls if call["pid"] == pid]
    # Only calls that take part in a recording cycle bound the window: the first
    # recording's first call to the last recording's end.
    recordings = [call for call in mine if call["operation"] == RECORDING]
    if not recordings:
        sys.exit(f"pid {pid}: no {RECORDING} call")
    start, end = min(call["start"] for call in mine), max(call["end"] for call in mine)
    wall = end - start
    count = len(recordings)
    print(f"process {pid}: {wall:.1f} s of calls, {count} recordings, {wall / count:.2f} s each")
    if audio:
        how, seconds, over = audio
        print(f"audio ({how}): {seconds:.1f} s, so {seconds / (over or wall):.2f} s of audio per second of preparation")

    by_operation = collections.defaultdict(lambda: [0, 0.0])
    for call in mine:
        entry = by_operation[call["operation"]]
        entry[0] += 1
        entry[1] += call["elapsed"]
    print()
    print(f"{'operation':34} {'calls':>6} {'per rec.':>8} {'mean s':>8} {'total s':>8} {'of wall':>8}")
    for operation, (number, total) in sorted(by_operation.items(), key=lambda item: -item[1][1]):
        if total / wall < 0.002:
            continue
        print(
            f"{operation:34} {number:6d} {number / count:8.2f} {total / number:8.3f} "
            f"{total:8.1f} {total / wall:8.1%}"
        )
    summed = sum(total for _, total in by_operation.values())
    print(f"{'all calls, summed':34} {'':6} {'':8} {'':8} {summed:8.1f} {summed / wall:8.1%}")

    shares = in_flight_shares(mine, start, end)
    print()
    print("calls in flight at once, share of the wall time:")
    for depth, label in ((0, "none (app code between calls)"), (1, "one"), (2, "two"), (3, "three or more")):
        print(f"  {label:30} {shares[depth]:6.1%}")
    threads = collections.Counter(call["tid"] for call in mine)
    print(f"threads that made calls: {len(threads)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("logcat")
    parser.add_argument("--pid", type=int, help="default: the process with the most recordings")
    parser.add_argument("--takes", help="the take records written during the run, one JSON per line")
    parser.add_argument("--rate-json", help="the test's preparation-rate.json, for a rough audio per recording")
    arguments = parser.parse_args()

    calls = parse(arguments.logcat)
    if not calls:
        sys.exit("no WhisperbookNativeTiming line found")
    pid = arguments.pid
    if pid is None:
        per_pid = collections.Counter(call["pid"] for call in calls if call["operation"] == RECORDING)
        if not per_pid:
            sys.exit(f"no {RECORDING} call found")
        pid = per_pid.most_common(1)[0][0]

    audio = None
    if arguments.takes:
        number, seconds = takes_audio(arguments.takes)
        if number:
            # The takes are every worker's, so they are set against the whole run: from the first
            # call of the first process that recorded to the last call of the last, gaps included.
            workers = {call["pid"] for call in calls if call["operation"] == RECORDING}
            mine = [call for call in calls if call["pid"] in workers]
            run = max(call["end"] for call in mine) - min(call["start"] for call in mine)
            how = f"{number} takes, {seconds / number:.2f} s each, over the run's {run:.1f} s"
            if len(workers) > 1:
                how += f" in {len(workers)} worker processes"
            audio = (how, seconds, run)
            planned, done = None, None
            if arguments.rate_json:
                with open(arguments.rate_json) as handle:
                    rate = json.load(handle)
                planned = rate.get("minutes")
                changes = rate.get("changes") or []
                if changes and changes[-1].get("state") == "ready":
                    done = changes[-1]  # preparation finished what was chosen, before the test's end
            if planned and run < 0.9 * planned * 60:
                if done is not None:
                    print(
                        f"note: preparation was done ({done.get('message')!r}) {done['ms'] / 1000:.0f} s into "
                        f"the test's {planned * 60:.0f} s; the audio per second is over the time it prepared"
                    )
                else:
                    # The log stopped early (a device that dropped off adb): the takes are the whole run's.
                    print(
                        f"warning: the log covers {run:.0f} s of the test's {planned * 60:.0f} s, "
                        "so the audio per second below is too high; set the takes against the test's time"
                    )
    if audio is None and arguments.rate_json:
        with open(arguments.rate_json) as handle:
            rate = json.load(handle)
        if rate.get("playlist_passages"):
            each = rate["playlist_audio_s"] / rate["playlist_passages"]
            recordings = sum(1 for call in calls if call["pid"] == pid and call["operation"] == RECORDING)
            audio = (f"rough: the playlist's {each:.2f} s for each recording", each * recordings, None)
    report(calls, pid, audio)


if __name__ == "__main__":
    main()
