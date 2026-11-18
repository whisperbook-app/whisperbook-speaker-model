"""Re-score every cast-eval set-up, BookNLP, and Claude's labels against PDNC's human labels (decision 3).

Standard library only. Needs data/pdnc/ (scripts/fetch_phase1.sh) and, for the BookNLP rows,
work/booknlp/out/ (eval/run_booknlp.py):

    python3 eval/pdnc_rescore.py

1. PDNC's Pride and Prejudice is another Gutenberg edition than the harness text. It is ASCII, with
   straight quotes and "--" for dashes, and its punctuation and word breaks differ ("Oh! single" /
   "Oh, single", "any thing" / "anything"). So each Cast dialogue span is found in PDNC's text by its
   letters and digits alone, lower-cased. Spans are searched in book order, within a bounded window
   after the previous match. If a span's whole text is not found, its first and last 20 letters are
   searched instead. A short span is matched at the closest place instead (ratio of at least 0.85),
   for old spellings such as "teazed" and "mama".
2. The span takes the speaker of the PDNC sub-quotation it overlaps most. A span that no PDNC quotation
   overlaps has no human label and is left out of the scores (reported).
3. PDNC's speaker names are mapped to score.py's people through score.py's own PEOPLE and TITLED tables:
   the main name first, then its aliases. A speaker found in neither keeps "pdnc:<name>", which no set-up
   can name, so any answer for that span is wrong.
4. Every set-up is scored with score.py's verdict(), as in cast-eval; Claude's labels (gold.json) are
   people already and are compared directly.
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_booknlp as sb  # noqa: E402

ROOT = sb.ROOT
PDNC = ROOT / "data/pdnc/data/PrideAndPrejudice"
def normalise(text: str) -> tuple[str, list[int]]:
    """Letters and digits only, lower-cased; the index in `text` of each kept character."""
    kept = [(i, ch.lower()) for i, ch in enumerate(text) if ch.isalnum()]
    return "".join(ch for _, ch in kept), [i for i, _ in kept]


def align(cast_rows, pdnc_norm: str, pdnc_where: list[int], window: int = 30000, short_window: int = 3000):
    """span_id -> (start, end) in PDNC's text, and span_id -> how it was found.

    A key is searched only within `window` characters after the previous match (`short_window` for
    keys under 12 letters), so a common phrase cannot pull the cursor far ahead.
    """
    placed, how, cursor = {}, {}, 0

    def find(key, start, span):
        at = pdnc_norm.find(key, start, start + span + len(key))
        return at if at >= 0 else None

    for sid, text in cast_rows:
        key = normalise(text)[0]
        if not key:
            how[sid] = "empty"
            continue
        reach = short_window if len(key) < 12 else window
        at = find(key, cursor, reach)
        if at is not None:
            s, e, nxt, how[sid] = at, at + len(key), at + len(key), "whole"
        elif len(key) >= 40:
            head, tail = key[:20], key[-20:]
            h = find(head, cursor, reach)
            t = find(tail, h if h is not None else cursor, len(key) + 200 if h is not None else reach)
            if h is not None and t is not None:
                s, e, nxt, how[sid] = h, t + len(tail), t + len(tail), "ends"
            elif h is not None:
                s, e, nxt, how[sid] = h, min(len(pdnc_norm), h + len(key)), h + len(head), "head"
            elif t is not None:
                s, e, nxt, how[sid] = max(0, t + len(tail) - len(key)), t + len(tail), t + len(tail), "tail"
            else:
                how[sid] = "not found"
                continue
        else:  # short span with an old spelling ("teazed", "mama"): best near match in the short window
            best = max(((SequenceMatcher(None, key, pdnc_norm[j:j + len(key)]).ratio(), j)
                        for j in range(cursor, min(len(pdnc_norm), cursor + short_window))), default=(0, 0))
            if best[0] < 0.85:
                how[sid] = "not found"
                continue
            s, e, nxt, how[sid] = best[1], best[1] + len(key), best[1] + len(key), "fuzzy"
        placed[sid] = (pdnc_where[s], pdnc_where[e - 1] + 1)
        cursor = nxt
    return placed, how


def pdnc_quotes():
    subs = []
    with (PDNC / "quotation_info.csv").open(encoding="utf-8", newline="") as f:
        for q in csv.DictReader(f):
            for s, e in ast.literal_eval(q["quoteByteSpans"]):
                subs.append((s, e, q["speaker"], q["quoteID"], q["quoteType"]))
    return subs


def person_map(score):
    tables = {**score.TITLED, **score.PEOPLE["en"]}
    people = {}
    with (PDNC / "character_info.csv").open(encoding="utf-8", newline="") as f:
        for c in csv.DictReader(f):
            names = [c["Main Name"]] + sorted(ast.literal_eval(c["Aliases"]))
            hit = next((tables[n] for n in names if n in tables), None)
            people[c["Main Name"]] = hit or f"pdnc:{c['Main Name']}"
    return people


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--result", type=Path, default=ROOT / "eval/results/pdnc-rescore-en.json")
    ap.add_argument("--detail", type=Path, default=ROOT / "work/pdnc/rescore-detail.tsv")
    ap.add_argument("--labels", type=Path, default=ROOT / "work/pdnc/pdnc-gold-en.json")
    args = ap.parse_args()

    score = sb.load_score_module()
    raw = sb.BOOK.read_bytes()
    rules_doc = json.loads((sb.CAST_EVAL / "out/en-rules.json").read_text())
    claude_by_ch = json.loads((sb.CAST_EVAL / "gold.json").read_text())["speakers"]["en"]
    claude = {sid: who for ch in claude_by_ch.values() for sid, who in ch.items()}
    chapter_of = {sid: ch for ch, ids in claude_by_ch.items() for sid in ids}

    # 1. Place every Cast dialogue span (all 733, in book order) in PDNC's text.
    spans = sb.cast_spans(rules_doc, raw)
    text_of = {r["span_id"]: r["text"] for c in rules_doc["chapters"] for r in c["dialogue"]}
    order = sorted(spans, key=lambda sid: spans[sid][0])
    pdnc_text = (PDNC / "novel_text.txt").read_text(encoding="utf-8")
    placed, how = align([(sid, text_of[sid]) for sid in order], *normalise(pdnc_text))

    # 2. Take the speaker of the most-overlapping PDNC sub-quotation.
    subs = pdnc_quotes()
    people = person_map(score)
    pdnc_gold, rows, diag = {}, [], Counter()
    for sid in order:
        diag[f"align_{how[sid]}"] += 1
        if sid not in claude:
            continue
        diag[f"labelled_align_{how[sid]}"] += 1
        speaker, qid, qtype, cover = "", "", "", 0.0
        if sid in placed:
            s, e = placed[sid]
            over = [(min(e, q[1]) - max(s, q[0]), q) for q in subs if min(e, q[1]) > max(s, q[0])]
            if len({q[2] for _, q in over}) > 1:
                diag["labelled_over_two_speakers"] += 1
            if over:
                n, q = max(over)
                speaker, qid, qtype, cover = q[2], q[3], q[4], n / max(1, e - s)
                pdnc_gold[sid] = people.get(speaker, f"pdnc:{speaker}")
        if sid not in pdnc_gold:
            diag["labelled_without_pdnc_quote"] += 1
        rows.append((sid, chapter_of[sid], claude[sid], speaker, pdnc_gold.get(sid, ""), qid, qtype, f"{cover:.2f}", how[sid]))

    # 3. The set-ups, as score.py builds them, plus BookNLP.
    setups = {
        "rules": score.from_measure("out/en-rules.json", "en"),
        "v3 as shipped": score.from_measure("out/en-neural.json", "en"),
        "v3, cleaned candidates": score.from_measure("out/en-neural-kept.json", "en"),
        "scene pass, cleaned candidates": score.from_scene("out/en-scene.json"),
        "scene pass, titled names": score.from_scene("out/en-scene-titled.json"),
    }
    rules_labels = setups["rules"][0]
    quotes, names, _ = sb.booknlp_quotes(sb.OUT, "book_en_12", raw.decode("utf-8"))
    setups["BookNLP 1.0.8 big"] = (sb.booknlp_labels(list(claude), spans, quotes, names)[0], None, 0)
    for name in ("v3, cleaned candidates", "scene pass, cleaned candidates", "scene pass, titled names", "BookNLP 1.0.8 big"):
        base = setups[name][0]
        setups[f"rules first, then {name}"] = ({s: rules_labels.get(s) or base.get(s) for s in claude}, None, 0)

    scored = [s for s in claude if s in pdnc_gold]
    rules_named = {s for s in scored if rules_labels.get(s)}

    def verdict(gold_person, label):
        return "vague" if label == sb.UNNAMED else score.verdict("en", gold_person, label)

    def tally(labels, ids, judge):
        c = Counter({"right": 0, "wrong": 0, "vague": 0, "silent": 0})
        opened = Counter()
        for s in ids:
            v = judge(pdnc_gold[s], labels.get(s))
            c[v] += 1
            if s not in rules_named:
                opened[v] += 1
        named = c["right"] + c["wrong"]
        return {"spans": len(ids), **c, "rules_left_open": sum(s not in rules_named for s in ids),
                "open_right": opened["right"], "open_wrong": opened["wrong"],
                "precision_when_naming": round(c["right"] / named, 3) if named else None}

    def per_chapter(labels, judge):
        out = {ch: tally(labels, [s for s in scored if chapter_of[s] == ch], judge) for ch in claude_by_ch}
        out["chapters 6 + 9"] = tally(labels, [s for s in scored if chapter_of[s] != "chapter-1"], judge)
        return out

    report = {}
    for name, got in setups.items():
        labels = got[0]
        report[name] = {**tally(labels, scored, verdict), "per_chapter": per_chapter(labels, verdict)}
    agree = lambda gold_person, label: "right" if label == gold_person else "wrong"  # noqa: E731
    report["Claude's labels (gold.json)"] = {**tally(claude, scored, agree), "per_chapter": per_chapter(claude, agree)}
    disagreements = Counter((claude[s], pdnc_gold[s]) for s in scored if claude[s] != pdnc_gold[s])
    report["notes"] = {
        "pdnc_source": "data/pdnc/data/PrideAndPrejudice (PDNC commit e507a27), CC BY 4.0",
        "labelled_spans": len(claude),
        "scored_spans": len(scored),
        "alignment": dict(sorted(diag.items())),
        "pdnc_speaker_to_person": {k: v for k, v in sorted(people.items()) if k in {r[3] for r in rows}},
        "claude_vs_pdnc_disagreements": {f"{a} -> {b}": n for (a, b), n in disagreements.most_common()},
    }
    args.result.parent.mkdir(parents=True, exist_ok=True)
    args.result.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")
    args.detail.parent.mkdir(parents=True, exist_ok=True)
    with args.detail.open("w", encoding="utf-8") as f:
        f.write("span_id\tchapter\tclaude\tpdnc_speaker\tpdnc_person\tpdnc_quote\tquote_type\tcover\taligned\n")
        for r in rows:
            f.write("\t".join(r) + "\n")
    by_ch = {}
    for sid, who in pdnc_gold.items():
        by_ch.setdefault(chapter_of[sid], {})[sid] = who
    args.labels.write_text(json.dumps({"labelled_by": "PDNC (people), mapped onto Cast spans by eval/pdnc_rescore.py",
                                       "speakers": {"en": by_ch}}, indent=1) + "\n")
    print(json.dumps({k: {kk: v[kk] for kk in ("spans", "right", "wrong", "vague", "silent", "open_right",
                                               "open_wrong", "precision_when_naming")} if k != "notes" else v
                      for k, v in report.items()}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
