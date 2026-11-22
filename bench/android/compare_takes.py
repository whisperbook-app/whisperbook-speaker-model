"""Compare the takes, speed and peak memory of prep_rate.sh runs made from the same starting state.

    python3 bench/android/compare_takes.py <run dir> <run dir> ...

For each run: audio seconds per second of preparation (preparation-rate.json), the highest VmHWM of the
:preparation process (samples.tsv), and the takes it recorded (takes.ndjson). Then, against the first run,
the logical utterances both recorded, and how many have byte-identical audio (the audio's SHA-256).
Reads only the files prep_rate.sh writes: no book text.
"""

import hashlib
import json
import sys
from pathlib import Path


def takes(run: Path) -> dict[str, str]:
    """logical_utterance_id -> audio sha256.

    A take record holds its audio's reference but no utterance; the command receipt that adopted it names the
    utterance and the take object's sha256, which is the sha256 of the record's stored bytes (one line here).
    """
    take_audio, adopted = {}, {}
    for line in (run / "takes.ndjson").read_text().splitlines():
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("schema_id") == "whisperbook.take":
            take_audio[hashlib.sha256(line.encode()).hexdigest()] = (record.get("audio") or {}).get("sha256")
        result = (record.get("receipt") or {}).get("result") or {}
        if result.get("logical_utterance_id") and result.get("take"):
            adopted[result["logical_utterance_id"]] = result["take"].get("sha256")
    return {u: take_audio[t] for u, t in adopted.items() if t in take_audio}


def rate(run: Path) -> str:
    """native_timing.py's own line: the takes' audio over the time it prepared."""
    report = run / "native-timing.txt"
    lines = [l for l in report.read_text().splitlines() if "of audio per second of preparation" in l] if report.exists() else []
    return lines[-1].strip() if lines else "no rate (native-timing.txt missing)"


def peak(run: Path) -> str:
    rows = (run / "samples.tsv").read_text().splitlines()
    header = rows[0].split("\t")
    column = header.index("hwm_kb")
    values = [int(r.split("\t")[column]) for r in rows[1:] if r.split("\t")[column].isdigit()]
    return f"{max(values) / 1024 / 1024:.2f} GB" if values else "-"


def main() -> None:
    runs = [Path(p) for p in sys.argv[1:]]
    found = {}
    for run in runs:
        found[run] = takes(run)
        print(f"{run.name}: {rate(run)}, peak {peak(run)}, {len(found[run])} takes")
    base = runs[0]
    for run in runs[1:]:
        shared = sorted(set(found[base]) & set(found[run]))
        same = sum(found[base][u] == found[run][u] for u in shared)
        print(f"{run.name} against {base.name}: {len(shared)} utterances in both, {same} with identical audio")


if __name__ == "__main__":
    main()
