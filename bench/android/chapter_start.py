"""Where a chapter start went, from a prep_rate.sh run of ChapterHandoverAcceptanceTest.

    python3 bench/android/chapter_start.py <run dir> ...

For each run: the chapter, whether it brought new characters (a cast.reconcile ran), the import's start and end
(the :import process's start and death in the logcat), when each warm-up ended, when the worker went on, how
long it waited for the warm-ups before accepting characters (app 1.5.26 and later), the reconciliation, and the
first take after the import (take-times.txt). Times are in seconds from the import's start. Reads only the files
prep_rate.sh writes: no book text.
"""

import re
import sys
from datetime import datetime
from pathlib import Path

LINE = re.compile(r"^(\d\d-\d\d \d\d:\d\d:\d\d\.\d{3})\s+\d+\s+\d+\s+\w\s+([^:]+):\s(.*)$")


def first_take(run: Path) -> tuple[datetime | None, int]:
    """The first take's file time, and the year (the logcat's times have none)."""
    for line in (run / "take-times.txt").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2:
            stamp = datetime.strptime(f"{parts[0]} {parts[1][:15]}", "%Y-%m-%d %H:%M:%S.%f")
            return stamp, stamp.year
    return None, datetime.now().year


def report(run: Path) -> str:
    take, year = first_take(run)
    events: dict[str, float | str] = {}
    import_start = None

    def at(stamp: str) -> datetime:
        return datetime.strptime(f"{year}-{stamp}", "%Y-%m-%d %H:%M:%S.%f")

    for raw in (run / "logcat.txt").read_text(errors="replace").splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        when, tag, message = at(m.group(1)), m.group(2).strip(), m.group(3)
        if tag == "ActivityManager" and re.search(r"Start proc \d+:\S+:import/", message) and import_start is None:
            import_start = when
        if import_start is None:
            continue
        t = (when - import_start).total_seconds()
        if tag == "ActivityManager" and re.search(r"Process \S+:import \(pid \d+\) has died", message):
            events.setdefault("import ended", t)
        elif message.startswith("Checked ") and "chapter's characters" in message:
            events["closure warm-up ended"] = t
        elif message.startswith("Warmed Cast") or message.startswith("Could not warm Cast"):
            events["Cast warm-up ended"] = t
        elif re.match(r"Chapter \S+ attributed; preparation goes on", message):
            events["worker went on"] = t
            events["chapter"] = message.split()[1]
        elif message.startswith("Waited ") and "warm-ups" in message:
            events["waited before accepting (s)"] = int(message.split()[1]) / 1000
        elif "operation=cast.reconcile" in message and "kind=stage " in message + " ":
            events["cast.reconcile (s)"] = int(re.search(r"elapsed_ms=(\d+)", message).group(1)) / 1000
    if import_start is None:
        return f"{run.name}: no import in the logcat"
    if take is not None:
        events["first take"] = (take - import_start).total_seconds()
    new = "new characters" if "cast.reconcile (s)" in events else "no new character"
    out = [f"{run.name}: {events.get('chapter', '?')}, {new}"]
    for key in ("import ended", "closure warm-up ended", "Cast warm-up ended", "worker went on",
                "waited before accepting (s)", "cast.reconcile (s)", "first take"):
        if key in events:
            out.append(f"  {key}: {events[key]:.1f}")
    if "first take" in events and "import ended" in events:
        out.append(f"  import end to first take: {events['first take'] - events['import ended']:.1f} s")
    return "\n".join(out)


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(report(Path(arg)))
