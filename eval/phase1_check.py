"""The phase-1 check: the ranker against the rules on held-out novels, at 95% precision.

Reads a run's predictions (train/ranker.py predict). Standard library only, plus read-only imports of
prep/build_examples.py (PDNC aliases) and cast-eval's score.py (verdicts on the cast-eval lines).

    python3 eval/phase1_check.py --run runs/v3                  # the decided judge
    python3 eval/phase1_check.py --run runs/v3 --strict-names   # the judge used up to 2026-11-18
    python3 eval/phase1_check.py --run runs/v4 --descriptions --out eval/results/phase1-v4.json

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
  (work/pdnc/pdnc-gold-en.json). `--cast-eval` points at cast-eval's folder when this checkout is not
  beside rune-whisperbook (a worktree).
- **`--descriptions` (v4 on, rosters with description keys):** an answer that is a description key
  (`is_desc` / `rules_is_desc` in the predictions) is right when the key equals one of the speaker's
  PDNC names with its article removed, lowercased, whitespace collapsed (the training gold,
  prep/build_examples.py `desc_alias`). A name answer is judged as above. It also reports:
  - *Oliver Twist's unnamed-speaker lines:* labelled lines whose PDNC speaker has no name without an
    article ("The Nurse", "the old woman"; the storyteller tag "_narr" is not a name);
  - *split voice:* description answers whose speaker is a named person (has a name without an
    article) who is on the window's roster by a name;
  - the phase-1 bar against v3's decided-judge numbers.
  Without the flag the output is unchanged.
"""
from __future__ import annotations

import argparse
import ast
import csv
import importlib.util
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "prep"))
import build_examples as be  # noqa: E402

RUNE_WHISPERBOOK_DIR = Path(os.environ.get("RUNE_WHISPERBOOK_DIR") or ROOT.parent / "rune-whisperbook")
CAST_EVAL = RUNE_WHISPERBOOK_DIR / "integration/cast-eval"
TARGET = 0.95
ARTICLE = re.compile(r"(?i)^(the|a|an)\s+")
# v3 under the decided judge (eval/results/phase1-v3-bare-surnames.json; journal, 2026-11-19).
V3_COVERAGE = {"pdnc-PrideAndPrejudice": 0.317, "Dickens (both)": 0.306}


def score_module(cast_eval=None):
    spec = importlib.util.spec_from_file_location("cast_eval_score", Path(cast_eval or CAST_EVAL) / "score.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read(run, book):
    return [json.loads(l) for l in (run / f"pred-{book}.jsonl").read_text().splitlines()]


BARE_SURNAMES = True
DESCRIPTIONS = False


def add_bare_surnames(people, spoke):
    """The decided rule: a bare surname also names the one man who speaks and is listed as "Mr. <surname>"."""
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


def aliases_for(book):
    novel = book[len("pdnc-"):]
    meta = json.loads((ROOT / f"work/texts/{book}.json").read_text())
    people = be.pdnc_labels(ROOT / f"data/pdnc/data/{novel}", meta["inserted_at"])[1]
    if BARE_SURNAMES:
        with open(ROOT / f"data/pdnc/data/{novel}/quotation_info.csv", newline="") as f:
            spoke = Counter(r["speaker"] for r in csv.DictReader(f))
        people = add_bare_surnames(people, spoke)
    return people


def judge(name, speaker, people, is_desc=False):
    if name is None:
        return "silent"
    if is_desc:
        return "right" if " ".join(name.lower().split()) in people[speaker]["descs"] else "wrong"
    return "right" if be.is_speaker(name, people[speaker]) else "wrong"


def answer_is_desc(r, how):
    """Whether an answer of `answers()` is a description key (only with --descriptions)."""
    if not DESCRIPTIONS:
        return False
    return bool(r.get("rules_is_desc") if how == "rules" else r.get("is_desc") if how == "model" else False)


def pdnc_aliases(path):
    """character_info.csv -> main name -> its listed names (main name and aliases), without "_narr"."""
    out = {}
    with open(path, encoding="utf-8", newline="") as f:
        for c in csv.DictReader(f):
            names = {c["Main Name"], *ast.literal_eval(c["Aliases"])}
            out[c["Main Name"]] = {n for n in names if n.strip("_ ").lower() != "narr"}
    return out


def unnamed_lines(rows, aliases):
    """Labelled lines whose PDNC speaker has no name without an article. A speaker string PDNC's
    character list does not hold (prep/build_examples.py keeps it as its own person) is its own name."""
    def unnamed(speaker):
        names = aliases.get(speaker, {speaker})
        return bool(names) and all(ARTICLE.match(n) for n in names)
    return [r for r in rows if r["gold"] is not None and unnamed(r["speaker"])]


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
        v = "vague" if how == "vague" else judge(name, r["speaker"], aliases, answer_is_desc(r, how))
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
        right = sum(judge(r["name"], r["speaker"], aliases, answer_is_desc(r, "model")) == "right" for r in named)
        if named and right / len(named) >= TARGET:
            return tau, len(named), right
    return 1.01, 0, 0


def description_answers(rows, tau, people, aliases):
    """The system's description answers (rules first, then model at threshold) on labelled lines:
    right / wrong, and split voice (the speaker is named and on the window's roster by a name)."""
    c = Counter()
    for r, name, how in answers(rows, tau):
        if not answer_is_desc(r, how):
            continue
        v = judge(name, r["speaker"], people, True)
        names = aliases.get(r["speaker"], {r["speaker"]})
        named = any(not ARTICLE.match(n) for n in names)
        on = any(not d for d in r.get("gold_is_desc", [False] * len(r["gold"] or [])))
        c[v] += 1
        if named and on:
            c["split voice"] += 1
            c[f"split voice, {v}"] += 1
    return {k: c[k] for k in ("right", "wrong", "split voice", "split voice, right", "split voice, wrong")}


def description_report(run, tau, report):
    out = {}
    per_book, total = {}, Counter()
    for book in ("pdnc-TheAgeOfInnocence", "pdnc-PrideAndPrejudice", "pdnc-HardTimes", "pdnc-OliverTwist"):
        rows = [r for r in read(run, book) if r["gold"] is not None]
        al = pdnc_aliases(ROOT / f"data/pdnc/data/{book[len('pdnc-'):]}/character_info.csv")
        per_book[book] = description_answers(rows, tau, aliases_for(book), al)
        if book != "pdnc-TheAgeOfInnocence":
            total.update(per_book[book])
    per_book["held-out (three novels)"] = dict(total)
    out["description answers (rules first, then model at threshold)"] = per_book

    book = "pdnc-OliverTwist"
    rows = [r for r in read(run, book) if r["gold"] is not None]
    al = pdnc_aliases(ROOT / f"data/pdnc/data/{book[len('pdnc-'):]}/character_info.csv")
    out["Oliver Twist unnamed-speaker lines"] = unnamed_section(rows, tau, aliases_for(book), al)
    out["bar (PDNC parts; the Amber check is separate)"] = bar_block(
        report, out["Oliver Twist unnamed-speaker lines"]["rules first, then model at threshold"])
    return out


def unnamed_section(rows, tau, people, aliases):
    """The unnamed-speaker lines of one novel's labelled rows, tallied."""
    un = unnamed_lines(rows, aliases)
    # No name of the speaker on the roster: the spec's 250 off-roster lines (a few speakers, such as one
    # listed only as "The Dodger", are named on the roster by a single word PDNC lists for no one else).
    off = [r for r in un if all(r.get("gold_is_desc", [False] * len(r["gold"])))]
    return {
        "lines": len(un), "gold on the roster (name or key)": sum(1 for r in un if r["gold"]),
        "gold on the roster by a key": sum(1 for r in un if any(r.get("gold_is_desc", []))),
        "rules first, then model at threshold": tally(un, tau, people),
        "model alone, at threshold": tally(un, tau, people, use_rules=False),
        "rules first, then model always": tally(un, 0.0, people),
        "of which no name of the speaker on the roster": {
            "lines": len(off), "rules first, then model at threshold": tally(off, tau, people)},
    }


def bar_block(report, ot):
    """The phase-1 bar's PDNC parts: `report` holds the books' and cast-eval's sections, `ot` the tally of
    Oliver Twist's unnamed-speaker lines (rules first, then model at threshold)."""
    def system(key):
        return report[key]["rules first, then model at threshold"]
    ce = report["cast-eval lines (PDNC labels)"]["rules first, then model at threshold"]["chapters 6 + 9"]
    bar = []
    for key, label in (("pdnc-PrideAndPrejudice", "Pride and Prejudice"), ("Dickens (both)", "Dickens")):
        t = system(key)
        bar.append({"criterion": f"{label} precision >= {TARGET}", "value": t["precision"],
                    "pass": t["precision"] is not None and t["precision"] >= TARGET})
        bar.append({"criterion": f"{label} coverage >= v3's {V3_COVERAGE[key]}", "value": t["coverage"],
                    "pass": t["coverage"] is not None and t["coverage"] >= V3_COVERAGE[key]})
    bar.append({"criterion": "cast-eval, 97 clean spans: more than 30 right", "value": ce["right"],
                "wrong": ce["wrong"], "pass": ce["right"] > 30})
    bar.append({"criterion": f"Oliver Twist unnamed lines: at least one right, precision >= {TARGET}",
                "value": [ot["right"], ot["wrong"], ot["precision"]],
                "pass": ot["right"] >= 1 and ot["precision"] is not None and ot["precision"] >= TARGET})
    return {"criteria": bar, "pass": all(b["pass"] for b in bar)}


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--strict-names", action="store_true",
                    help="PDNC's listed names only, without the bare-surname rule (results up to v3)")
    ap.add_argument("--descriptions", action="store_true",
                    help="description keys on the roster (v4 on): judge key answers by article-stripped aliases")
    ap.add_argument("--cast-eval", type=Path, default=CAST_EVAL,
                    help="cast-eval's folder, holding score.py (default: beside this checkout)")
    ap.add_argument("--out", type=Path, help="results file (default: eval/results/phase1-<run>[-strict-names].json)")
    a = ap.parse_args()
    global BARE_SURNAMES, DESCRIPTIONS
    BARE_SURNAMES = not a.strict_names
    DESCRIPTIONS = a.descriptions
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
    score = score_module(a.cast_eval)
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
    if DESCRIPTIONS:
        report["judge"] += "; description keys by article-stripped PDNC names"
        report.update(description_report(a.run, tau, report))
    timing = json.loads((a.run / "timing.json").read_text()) if (a.run / "timing.json").exists() else {}
    report["timing"] = timing
    out = a.out or ROOT / "eval/results" / f"phase1-{a.run.name}{'-strict-names' if a.strict_names else ''}.json"
    out.write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
