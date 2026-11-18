"""The phase-1 check: the ranker against the rules on held-out novels, at 95% precision.

Reads a run's predictions (train/ranker.py predict). Standard library only, plus read-only imports of
prep/build_examples.py (PDNC aliases) and cast-eval's score.py (verdicts on the cast-eval lines).

    python3 eval/phase1_check.py --run runs/v3                  # the decided judge
    python3 eval/phase1_check.py --run runs/v3 --strict-names   # the judge used up to 2026-11-18

- **Threshold:** set on the validation novel only (The Age of Innocence). It is the lowest `p_name`
  at which the model's answers, on the lines the rules leave open, are at least 95% right. Test novels
  never tune it.
- **System:** rules first, then the model. The rules' answer is kept when it is a name in the cleaned
  roster. A bare "Mrs" names no one, so the model decides those lines. Otherwise the
  model answers when `p_name` reaches the threshold, and says "unknown" below it.
- **Right** means the answer is one of the PDNC speaker's names (decision 5); there is no partial credit.
  A bare surname also counts for the one man who speaks in the novel and is listed as
  "Mr. <surname>": "Bounderby" for Josiah Bounderby (decided by the owner, 2026-11-19). PDNC does not
  list those bare surnames for the man, and some novels keep a separate, never-speaking entry under
  the bare surname ("Bounderby", "Harthouse", "Mr. Archer"). The problem was found by reading errors
  in a test novel, Hard Times. `--strict-names` drops this rule, to reproduce results up to v3.
- **On PDNC novels** every line PDNC labels counts, including lines whose speaker is missing from
  the roster: those can only be "unknown" or wrong.
- **On the 150 cast-eval lines,** `score.py`'s `verdict()` judges, against PDNC's labels
  (work/pdnc/pdnc-gold-en.json).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "prep"))
import build_examples as be  # noqa: E402

CAST_EVAL = ROOT.parent / "rune-whisperbook/integration/cast-eval"
TARGET = 0.95


def score_module():
    spec = importlib.util.spec_from_file_location("cast_eval_score", CAST_EVAL / "score.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read(run, book):
    return [json.loads(l) for l in (run / f"pred-{book}.jsonl").read_text().splitlines()]


BARE_SURNAMES = True


def aliases_for(book):
    novel = book[len("pdnc-"):]
    meta = json.loads((ROOT / f"work/texts/{book}.json").read_text())
    people = be.pdnc_labels(ROOT / f"data/pdnc/data/{novel}", meta["inserted_at"])[1]
    if BARE_SURNAMES:
        with open(ROOT / f"data/pdnc/data/{novel}/quotation_info.csv", newline="") as f:
            spoke = Counter(r["speaker"] for r in csv.DictReader(f))
        mr = {}
        for k, p in people.items():
            for n in p["names"]:
                if n.startswith("mr ") and len(n.split()) >= 2:
                    mr.setdefault(n.split()[-1], set()).add(k)
        for surname, ks in mr.items():
            ks = {k for k in ks if spoke[k] > 0} or ks
            if len(ks) == 1:
                k = next(iter(ks))
                people[k] = {**people[k], "names": people[k]["names"] | {surname}}
    return people


def judge(name, speaker, people):
    if name is None:
        return "silent"
    return "right" if be.is_speaker(name, people[speaker]) else "wrong"


def answers(rows, tau, use_rules=True, use_model=True):
    out = []
    for r in rows:
        if use_rules and r["rules_name"]:
            out.append((r, r["rules_name"], "rules"))
        elif use_model and r["name"] is not None and r["p_name"] >= tau:
            out.append((r, r["name"], "model"))
        elif use_rules and not use_model and r["rules_label"]:
            out.append((r, None, "vague"))
        else:
            out.append((r, None, "silent"))
    return out


def tally(rows, tau, aliases, **kw):
    c = Counter()
    for r, name, how in answers(rows, tau, **kw):
        v = "vague" if how == "vague" else judge(name, r["speaker"], aliases)
        c[v] += 1
        if how == "model":
            c[f"model_{v}"] += 1
    named = c["right"] + c["wrong"]
    return {"lines": len(rows), "right": c["right"], "wrong": c["wrong"], "vague": c["vague"], "silent": c["silent"],
            "precision": round(c["right"] / named, 3) if named else None,
            "coverage": round(c["right"] / len(rows), 3) if rows else None,
            "model_right": c["model_right"], "model_wrong": c["model_wrong"]}


def choose_threshold(rows, aliases):
    open_rows = [r for r in rows if not r["rules_name"] and r["name"] is not None]
    grid = sorted({round(r["p_name"], 3) for r in open_rows})
    for tau in grid:
        named = [r for r in open_rows if r["p_name"] >= tau]
        right = sum(judge(r["name"], r["speaker"], aliases) == "right" for r in named)
        if named and right / len(named) >= TARGET:
            return tau, len(named), right
    return 1.01, 0, 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--strict-names", action="store_true",
                    help="PDNC's listed names only, without the bare-surname rule (results up to v3)")
    ap.add_argument("--out", type=Path, help="results file (default: eval/results/phase1-<run>[-strict-names].json)")
    a = ap.parse_args()
    global BARE_SURNAMES
    BARE_SURNAMES = not a.strict_names
    report = {"judge": "PDNC names only (strict, used up to 2026-11-18)" if a.strict_names
              else "PDNC names plus bare surnames (decided 2026-11-19)"}

    valid = [r for r in read(a.run, "pdnc-TheAgeOfInnocence") if r["gold"] is not None]
    v_alias = aliases_for("pdnc-TheAgeOfInnocence")
    tau, n, right = choose_threshold(valid, v_alias)
    report["threshold"] = {"p_name": tau, "set_on": "pdnc-TheAgeOfInnocence (validation)",
                           "open_lines_named": n, "open_lines_right": right}

    for book in ("pdnc-TheAgeOfInnocence", "pdnc-PrideAndPrejudice", "pdnc-HardTimes", "pdnc-OliverTwist"):
        rows = [r for r in read(a.run, book) if r["gold"] is not None]
        al = aliases_for(book)
        report[book] = {
            "rules": tally(rows, tau, al, use_model=False),
            "model alone, at threshold": tally(rows, tau, al, use_rules=False),
            "rules first, then model at threshold": tally(rows, tau, al),
            "rules first, then model always": tally(rows, 0.0, al),
            "speaker in roster": sum(1 for r in rows if r["gold"]),
        }
    dickens = [r for b in ("pdnc-HardTimes", "pdnc-OliverTwist") for r in read(a.run, b) if r["gold"] is not None]
    d_alias = {**aliases_for("pdnc-HardTimes"), **aliases_for("pdnc-OliverTwist")}
    report["Dickens (both)"] = {"rules": tally(dickens, tau, d_alias, use_model=False),
                                "rules first, then model at threshold": tally(dickens, tau, d_alias)}

    # The 150 cast-eval lines, judged by score.py against PDNC's labels.
    score = score_module()
    gold = json.loads((ROOT / "work/pdnc/pdnc-gold-en.json").read_text())["speakers"]["en"]
    chapter_of = {s: ch for ch, ids in gold.items() for s in ids}
    gold = {s: w for ch in gold.values() for s, w in ch.items()}
    rows = {r["span_id"]: r for r in read(a.run, "harness-en12") if r["span_id"] in gold}
    cast_eval = {}
    for label, t, use_rules in (("model alone, at threshold", tau, False), ("rules first, then model at threshold", tau, True),
                                ("rules first, then model always", 0.0, True)):
        per = {"all": Counter(), "chapters 6 + 9": Counter()}
        for r, name, how in answers(list(rows.values()), t, use_rules=use_rules):
            v = score.verdict("en", gold[r["span_id"]], name)
            per["all"][v] += 1
            if chapter_of[r["span_id"]] != "chapter-1":
                per["chapters 6 + 9"][v] += 1
        cast_eval[label] = {k: {x: c[x] for x in ("right", "wrong", "vague", "silent")} for k, c in per.items()}
    cast_eval["lines"] = len(rows)
    report["cast-eval lines (PDNC labels)"] = cast_eval
    timing = json.loads((a.run / "timing.json").read_text()) if (a.run / "timing.json").exists() else {}
    report["timing"] = timing
    out = a.out or ROOT / "eval/results" / f"phase1-{a.run.name}{'-strict-names' if a.strict_names else ''}.json"
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
