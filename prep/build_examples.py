"""Turn Cast's segmentation of each book, and PDNC's labels, into scene examples for the ranker.

Standard library only; runs in Docker (see prep/README.md). One JSON line per scene window in
work/examples/<book>.jsonl, holding:
- `text`: up to two earlier paragraphs as context, then the window's paragraphs (Cast's blocks),
  one per line;
- `roster`: the candidate names (below) and `mentions`: where each occurs in `text`;
- `spans`: each of Cast's dialogue spans in the window, with its character range in `text`, the rules'
  answer, a few per-candidate facts, and the target. The target is the indices of the roster names
  that are the PDNC speaker, `[]` when the speaker is not in the roster (the answer should be "no one"),
  or `null` when PDNC has no quotation there.

The roster, for v1, follows HANDOFF's "rules that keep titles with names and drop sentence openers":
- titled names found by one pattern in the chapter ("Mrs. Bennet", "Sir William");
- Cast's own name candidates mentioned in the chapter, minus:
  - bare titles ("Mr", "Mrs");
  - sentence openers: words never capitalised mid-sentence anywhere in the book, such as "However";
- a bare name is kept even when the book uses it with two or more titles ("Willoughby" beside
  "Mr. Willoughby" and "Mrs. Willoughby"). v1 and v2 dropped those as ambiguous, which also dropped
  "Emma", "Marilla" and "Kemp" and threw away rules answers; PDNC's names decide whether it is right;
- titled names may carry particles: "Mr. van der Luyden", "Mr. De Griers";
- the previous chapter's roster, so people carry over; at most 40 names, the chapter's own first.
Aliases are not joined: "Lizzy" and "Elizabeth" are two names, and both count as right for her.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLE_WORDS = ("Mr|Mrs|Miss|Ms|Dr|Sir|Lady|Lord|Colonel|Captain|Major|General|Uncle|Aunt|Madame|"
               "Mademoiselle|Monsieur|Professor|Inspector|Master|Mister|Father|Mother|Cousin")
PARTICLES = r"(?:(?:[Vv]an|[Vv]on|[Dd]er|[Dd]en|[Dd]e|[Dd]u|[Ll]a|[Ll]e|[Dd]i|[Dd]a|[Dd]el)\s+)*"  # "van der", "De Griers"
TITLED = re.compile(rf"\b({TITLE_WORDS})\.?\s+({PARTICLES}[A-Z][a-zA-Z]+)\b(?!')")
ABBREVIATED = {"Mr", "Mrs", "Ms", "Dr"}
BARE = set(TITLE_WORDS.split("|")) | {"M", "Mme", "Mlle", "St"}
WINDOW_CHARS, CONTEXT_BLOCKS, MAX_ROSTER = 4000, 2, 40


def norm_name(name: str) -> str:
    return " ".join(name.replace(".", " ").lower().split())


def align_block(raw: bytes, offset: int, text: bytes) -> list[int]:
    """Byte position in `raw` of each byte of a Cast block's text, plus its end (as eval/score_booknlp.py)."""
    if raw[offset:offset + len(text)].replace(b"\n", b" ") == text:
        return list(range(offset, offset + len(text) + 1))
    pos, j, ws = [], offset, b" \n\t\r"
    for k, b in enumerate(text):
        if b == 0x20 and raw[j] in ws:  # one space matches one whitespace; extra raw whitespace collapses
            pos.append(j)
            j += 1
            if k + 1 < len(text) and text[k + 1] != 0x20:
                while j < len(raw) and raw[j] in ws:
                    j += 1
            continue
        while raw[j] != b and raw[j] in ws:
            j += 1
        if raw[j] != b:
            raise ValueError(f"block at byte {offset} does not align with the book")
        pos.append(j)
        j += 1
    pos.append(j)
    return pos


def titled(text: str) -> Counter:
    out = Counter()
    for t, name in TITLED.findall(text):
        out[f"{t}. {name}" if t in ABBREVIATED else f"{t} {name}"] += 1
    return out


def roster_rules(book_text: str) -> Counter:
    """The book-wide fact the roster rules need: how often each word is capitalised mid-sentence."""
    return Counter(m.group(1) for m in re.finditer(r"(?<=[a-z,;] )([A-Z][a-zA-Z]+)\b(?!')", book_text))


def keep_label(label: str, mid: Counter) -> bool:
    if "'" in label or "\u2019" in label or label == "I":  # contractions and possessives: "I'm", "Archer's"
        return False
    if " " in label:
        if TITLED.fullmatch(label):
            return True
        return all(w not in BARE and mid[w] > 0 for w in label.split())  # drops "While Mary"
    return label not in BARE and mid[label] > 0


TURN_FACTS = ("own", "prev1", "prev2", "next1", "next2", "addressed_before", "addressed_in_turn")
BASE_FACTS = 5


def add_turn_facts(rows):
    """Conversation structure, from the clean signals only (a name in the reporting clause, the rules' choice).

    A paragraph's "tag" is every candidate named next to one of its spans or chosen by the rules for one.
    For each span, the facts are:
    - `own`: the candidate tags this span's paragraph;
    - `prev1`, `prev2`, `next1`, `next2`: it tags the paragraph one or two dialogue paragraphs before or
      after (replies alternate);
    - `addressed_before`: it is named inside a span of the previous dialogue paragraph (the addressee
      often answers);
    - `addressed_in_turn`: it is named inside another span of this paragraph (spoken to, so not
      the speaker).
    """
    paras = sorted({r["para"] for r in rows})
    at = {p: i for i, p in enumerate(paras)}
    tags = {p: set() for p in paras}
    named_in = {p: set() for p in paras}
    for r in rows:
        for k, v in r["facts"].items():
            if v[1] or v[4]:
                tags[r["para"]].add(k)
            if v[0]:
                named_in[r["para"]].add(k)

    def tag(i, off):
        j = i + off
        return tags[paras[j]] if 0 <= j < len(paras) else set()

    for r in rows:
        i = at[r["para"]]
        siblings = set()
        for o in rows:
            if o is not r and o["para"] == r["para"]:
                siblings |= {k for k, v in o["facts"].items() if v[0]}
        sets = [tag(i, 0), tag(i, -1), tag(i, -2), tag(i, 1), tag(i, 2),
                named_in[paras[i - 1]] if i > 0 else set(), siblings]
        for slot, cands in enumerate(sets):
            for k in cands:
                r["facts"].setdefault(k, [0, 0, 0, 1.0, 0])
        for k, f in r["facts"].items():
            f.extend(1 if k in cands else 0 for cands in sets)


def find_mentions(names: list[str], text: str) -> list[tuple[int, int, int]]:
    out = []
    for i, name in enumerate(names):
        pattern = re.escape(name).replace(r"\.", r"\.?")
        for m in re.finditer(rf"(?<![A-Za-z]){pattern}(?![a-z])", text):
            out.append((i, m.start(), m.end()))
    return sorted(out, key=lambda x: (x[1], x[0]))


def pdnc_labels(novel_dir: Path, inserted: list[int]):
    """Sub-quotations as (start, end, character) in the chapterized text, and character -> its names.

    Each character's names are:
    - its main name and aliases;
    - every single name word no other character uses ("May" for May Welland, whose alias list has only
      "Miss Welland" and a misspelt "May Wellend").
    `unique` keeps those words apart, for titled roster names such as "Miss Sophy". A quotation's
    speaker is resolved to a character even when PDNC spells it differently from the character list
    (931 of its 22,081 quotations, for example "Dorian Gray" for the character "Dorian").
    """
    shift = lambda o: o + 2 * sum(1 for at in inserted if at <= o)  # noqa: E731
    listed, words = {}, {}
    with (novel_dir / "character_info.csv").open(encoding="utf-8", newline="") as f:
        for c in csv.DictReader(f):
            names = {c["Main Name"], *ast.literal_eval(c["Aliases"])}
            listed[c["Main Name"]] = {norm_name(n) for n in names}
            words[c["Main Name"]] = {w for n in names for w in re.findall(r"[A-Z][a-z]+", n) if w not in BARE}
    owners = Counter(w for ws in words.values() for w in ws)
    people = {k: {"names": v | {norm_name(w) for w in words[k] if owners[w] == 1},
                  "unique": {norm_name(w) for w in words[k] if owners[w] == 1}} for k, v in listed.items()}

    def resolve(speaker: str) -> str:
        if speaker in people:
            return speaker
        n = norm_name(speaker)
        hits = [k for k, p in people.items() if n in p["names"] or norm_name(k) == n]
        if len(hits) == 1:
            return hits[0]
        ws = {norm_name(w) for w in re.findall(r"[A-Z][a-z]+", speaker) if w not in BARE}
        hits = [k for k, p in people.items() if ws and ws <= p["unique"]]
        if len(hits) == 1:
            return hits[0]
        people[speaker] = {"names": {n} | ws, "unique": ws}
        return speaker

    subs = []
    with (novel_dir / "quotation_info.csv").open(encoding="utf-8", newline="") as f:
        for q in csv.DictReader(f):
            who = resolve(q["speaker"].strip())
            for s, e in ast.literal_eval(q["quoteByteSpans"]):
                subs.append((shift(s), shift(e), who))
    subs.sort()
    return subs, people


def is_speaker(name: str, person: dict) -> bool:
    """Whether a roster name names this person (decision 5: one of their names, nothing partial)."""
    n = norm_name(name)
    if n in person["names"]:
        return True
    first, _, rest = name.partition(" ")
    return first.rstrip(".") in BARE and bool(rest) and set(norm_name(rest).split()) <= person["unique"]


def build(cast: dict, raw: bytes, labels=None):
    blocks = {b["block_id"]: b for b in cast["blocks"]}
    book_text = raw.decode("utf-8")
    mid = roster_rules(book_text)
    labels_of = cast["candidates"]
    subs, people = labels if labels else ([], {})
    starts = [s for s, _, _ in subs]
    examples, stats, previous_roster = [], Counter(), []
    for ch in cast["chapters"]:
        chapter_text = " ".join(blocks[b]["text"] for b in ch["block_ids"])
        own = Counter()
        for m in ch["mentions"]:
            if m["kind"] == "name" and m.get("candidate_id"):
                for lab in labels_of.get(m["candidate_id"], []):
                    if keep_label(lab, mid):
                        own[lab] += 1
        for name, n in titled(chapter_text).items():
            own[name] += n
        roster = [n for n, _ in own.most_common()]
        roster += [n for n in previous_roster if n not in own]
        roster = roster[:MAX_ROSTER]
        previous_roster = [n for n, _ in own.most_common()]
        index_of = {norm_name(n): i for i, n in enumerate(roster)}

        spans_by_block = {}
        for s in ch["spans"]:
            if s["kind"] == "dialogue":
                spans_by_block.setdefault(s["block_id"], []).append(s)
        order = ch["block_ids"]
        windows, current, size = [], [], 0
        for bid in order:
            n = len(blocks[bid]["text"])
            if current and size + n > WINDOW_CHARS:
                windows.append(current)
                current, size = [], 0
            current.append(bid)
            size += n
        if current:
            windows.append(current)

        for w_index, window in enumerate(windows):
            if not any(b in spans_by_block for b in window):
                continue
            first = order.index(window[0])
            context = order[max(0, first - CONTEXT_BLOCKS):first]
            pieces, block_at, pos = [], {}, 0
            for bid in context + window:
                block_at[bid] = pos
                pieces.append(blocks[bid]["text"])
                pos += len(blocks[bid]["text"]) + 1
            text = "\n".join(pieces)
            mentions = find_mentions(roster, text)
            span_rows = []
            for bid in window:
                btext = blocks[bid]["text"]
                bbytes = btext.encode()
                offset = int(re.match(r"reading-raw-(\d+)-", bid).group(1))
                pos_map = align_block(raw, offset, bbytes) if labels else None
                for s in sorted(spans_by_block.get(bid, []), key=lambda x: x["range"]["start"]):
                    bs, be = s["range"]["start"], s["range"]["end"]
                    cs = block_at[bid] + len(bbytes[:bs].decode("utf-8", "ignore"))
                    ce = block_at[bid] + len(bbytes[:be].decode("utf-8", "ignore"))
                    row = {"span_id": s["span_id"], "start": cs, "end": ce, "para": window.index(bid)}
                    rule = ch["rules"].get(s["span_id"], {})
                    rule_labels = labels_of.get(rule.get("candidate_id") or "", [])
                    row["rules_label"] = " / ".join(rule_labels) if rule.get("speaker_kind") == "candidate" else None
                    row["rules"] = next((index_of[norm_name(l)] for l in rule_labels if norm_name(l) in index_of), None) \
                        if row["rules_label"] else None
                    if labels:
                        rs, re_ = pos_map[bs], pos_map[be - 1] + 1
                        best, speaker = 0, None
                        k = bisect.bisect_left(starts, rs - 5000)
                        while k < len(subs) and subs[k][0] < re_:
                            over = min(re_, subs[k][1]) - max(rs, subs[k][0])
                            if over > best:
                                best, speaker = over, subs[k][2]
                            k += 1
                        row["speaker"] = speaker
                        if speaker is None:
                            row["gold"] = None
                            stats["spans_unlabelled"] += 1
                        else:
                            person = people[speaker]
                            row["gold"] = [i for i, n in enumerate(roster) if is_speaker(n, person)]
                            stats["spans_speaker_in_roster" if row["gold"] else "spans_speaker_not_in_roster"] += 1
                    span_rows.append(row)
            # per-candidate facts for each span
            dialogue_ranges = [(r["start"], r["end"]) for r in span_rows]
            for r in span_rows:
                facts = {}
                for i, ms, me in mentions:
                    inside = r["start"] <= ms < r["end"]
                    in_any = inside or any(a <= ms < b for a, b in dialogue_ranges)
                    f = facts.setdefault(i, [0, 0, 0, 1.0, 0])
                    if inside:
                        f[0] = 1
                    if not in_any:
                        gap = r["start"] - me if me <= r["start"] else ms - r["end"]
                        same_line = "\n" not in text[min(me, r["start"]):max(ms, r["end"])]
                        if same_line and 0 <= gap <= 60:
                            f[1] = 1
                        if same_line:
                            f[2] = 1
                        f[3] = min(f[3], math.log2(1 + max(0, gap)) / 16)
                if r["rules"] is not None:
                    facts.setdefault(r["rules"], [0, 0, 0, 1.0, 0])[4] = 1
                r["facts"] = {str(k): v for k, v in facts.items()}
            add_turn_facts(span_rows)
            stats["windows"] += 1
            stats["spans"] += len(span_rows)
            stats["roster_names"] += len(roster)
            examples.append({"book": cast["name"], "chapter": ch["chapter_id"], "window": w_index,
                             "text": text, "roster": roster, "mentions": mentions, "spans": span_rows})
    return examples, stats


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--cast", type=Path, default=ROOT / "work/cast")
    ap.add_argument("--out", type=Path, default=ROOT / "work/examples")
    ap.add_argument("--books", default="", help="comma-separated book names (default: every work/cast/*.json)")
    ap.add_argument("--books-dir", type=Path, default=None,
                    help="where a book outside this repository is mounted (Docker: the harness books at /books)")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    names = a.books.split(",") if a.books else sorted(p.stem for p in a.cast.glob("*.json"))
    summary = {}
    for name in names:
        cast = json.loads((a.cast / f"{name}.json").read_text())
        if name.startswith("pdnc-"):
            novel = name[len("pdnc-"):]
            meta = json.loads((ROOT / f"work/texts/{name}.json").read_text())
            raw = (ROOT / f"work/texts/{name}.txt").read_bytes()
            labels = pdnc_labels(ROOT / f"data/pdnc/data/{novel}", meta["inserted_at"])
        else:
            src = Path(cast["source"])
            src = src if src.is_absolute() else ROOT / src
            if not src.exists() and a.books_dir:
                src = a.books_dir / src.name
            raw = src.read_bytes()
            labels = None
        examples, stats = build(cast, raw, labels)
        with (a.out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for e in examples:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        stats["mean_roster"] = round(stats.pop("roster_names") / max(1, stats["windows"]), 1)
        summary[name] = dict(stats)
        print(name, dict(stats), flush=True)
    (a.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")


if __name__ == "__main__":
    main()
