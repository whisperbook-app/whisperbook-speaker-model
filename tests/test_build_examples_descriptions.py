"""prep/build_examples.py --descriptions: chapter description keys on the roster (v4's examples).

Every chapter here is synthetic, built by `make_cast` the way prep/cast_books.py records a book:
blocks, per-chapter segmentation spans (byte ranges), name mentions with candidates, and a raw text
the blocks align with. tests/fixtures/build_examples_v3.jsonl is the output of build_examples.py at
1348d02 (v3's code, before --descriptions) on `v3_cast()`.
"""
import csv
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "prep"))
import build_examples as bx  # noqa: E402

V3_FIXTURE = ROOT / "tests/fixtures/build_examples_v3.jsonl"
QUOTE = re.compile(r'"[^"]*"')


def make_cast(chapters, names, rules=None):
    """A Cast record of `chapters` (each a list of paragraphs) and the raw text its blocks come from.

    Quotes are dialogue spans, the text between them narration spans. Each occurrence of a label in
    `names` is a name mention of that label's candidate. `rules` maps a quote's text to the label the
    rules chose for it."""
    rules = rules or {}
    cands = {f"candidate-{i:04d}": [n] for i, n in enumerate(names)}
    cand_of = {n: c for c, (n,) in cands.items()}
    blocks, out_chapters, raw, k = [], [], b"", 0
    for c_index, paragraphs in enumerate(chapters):
        ch = {"chapter_id": f"chapter-{c_index}", "block_ids": [], "spans": [], "mentions": [], "rules": {}}
        for text in paragraphs:
            if raw:
                raw += b"\n\n"
            bid = f"reading-raw-{len(raw)}-{k:012x}"
            raw += text.encode()
            k += 1
            blocks.append({"block_id": bid, "role": "narration", "text": text})
            ch["block_ids"].append(bid)
            b = text.encode()
            at = lambda c: len(text[:c].encode())  # noqa: E731
            pos = 0
            for m in list(QUOTE.finditer(text)) + [None]:
                start = m.start() if m else len(text)
                if text[pos:start].strip():
                    ch["spans"].append({"block_id": bid, "kind": "narration", "span_id": f"span-{k}-{pos}",
                                        "range": {"start": at(pos), "end": at(start)}})
                if m:
                    sid = f"span-{k}-{m.start()}"
                    ch["spans"].append({"block_id": bid, "kind": "dialogue", "span_id": sid,
                                        "range": {"start": at(m.start()), "end": at(m.end())}})
                    who = rules.get(m.group(0))
                    ch["rules"][sid] = ({"speaker_kind": "candidate", "candidate_id": cand_of[who]} if who
                                        else {"speaker_kind": "unknown", "candidate_id": None})
                    pos = m.end()
            for n in names:
                for m in re.finditer(rf"(?<![A-Za-z]){re.escape(n)}(?![a-z])", text):
                    ch["mentions"].append({"block_id": bid, "kind": "name", "candidate_id": cand_of[n],
                                           "range": {"start": at(m.start()), "end": at(m.end())},
                                           "text": n})
            assert len(b) == len(text.encode())
        out_chapters.append(ch)
    return {"name": "pdnc-Synthetic", "blocks": blocks, "chapters": out_chapters, "candidates": cands}, raw


def make_labels(tmp, raw, people, speakers):
    """PDNC files for `raw`: `people` is [(main name, aliases)], `speakers` the speaker of each quote in order."""
    d = Path(tmp)
    with (d / "character_info.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Main Name", "Aliases"])
        for main, aliases in people:
            w.writerow([main, repr(sorted(aliases))])
    quotes = list(re.finditer(rb'"[^"]*"', raw))
    assert len(quotes) == len(speakers), (len(quotes), len(speakers))
    with (d / "quotation_info.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["speaker", "quoteByteSpans"])
        for m, who in zip(quotes, speakers):
            w.writerow([who, repr([[m.start(), m.end()]])])
    return bx.pdnc_labels(d, [])


def lines(examples):
    return [json.dumps(e, ensure_ascii=False) + "\n" for e in examples]


def v3_cast():
    """Two chapters: the first has descriptions in its narration, the second none."""
    return make_cast(
        [[
            "Snow fell on the Café, and the nurse came in with Mrs. Bedwin.",
            '"Is he awake?" asked the nurse, looking at Oliver.',
            '"Not yet," said Mrs. Bedwin, and the old lady smiled at the nurse.',
            'Then the old gentleman spoke to Oliver. "Rest," said he.',
        ], [
            "Next morning Oliver woke early, and so did Mrs. Bedwin.",
            '"Good morning," said Oliver.',
            '"Good morning, child," said Mrs. Bedwin.',
        ]],
        ["Oliver", "Mrs. Bedwin"],
        rules={'"Good morning,"': "Oliver"},
    )


V3_PEOPLE = [("The Nurse", set()), ("Mrs. Bedwin", {"the old lady"}), ("Oliver Twist", {"Oliver"}),
             ("Mr. Brownlow", {"the old gentleman"})]
V3_SPEAKERS = ["The Nurse", "Mrs. Bedwin", "Mr. Brownlow", "Oliver Twist", "Mrs. Bedwin"]


class V3Identity(unittest.TestCase):
    def test_no_descriptions_is_v3(self):
        cast, raw = v3_cast()
        with tempfile.TemporaryDirectory() as tmp:
            labels = make_labels(tmp, raw, V3_PEOPLE, V3_SPEAKERS)
            off, _ = bx.build(cast, raw, labels)
            on, _ = bx.build(cast, raw, labels, descriptions=True)
        expected = V3_FIXTURE.read_text(encoding="utf-8").splitlines(keepends=True)
        self.assertEqual(lines(off), expected)
        # The second chapter has no description: with the flag it is v3's, keys never carry over.
        self.assertEqual([e["chapter"] for e in on], ["chapter-0", "chapter-1"])
        self.assertEqual(lines(on)[1:], expected[1:])
        self.assertNotEqual(lines(on)[0], expected[0])


class Roster(unittest.TestCase):
    def roster(self, chapters, names):
        cast, raw = make_cast(chapters, names)
        (ex, *_), _ = bx.build(cast, raw, None, descriptions=True)
        (v3, *_), _ = bx.build(cast, raw, None)
        return ex, v3

    def test_keys_after_names_by_count(self):
        ex, v3 = self.roster([[
            "The old gentleman sat down beside Oliver.",
            '"Water," said the nurse to Oliver, and the nurse left.',
            '"Thank you," said Oliver when the nurse came back.',
        ]], ["Oliver"])
        self.assertEqual(ex["roster"][-2:], ["nurse", "old gentleman"])
        self.assertEqual(ex["roster"][:-2], v3["roster"])
        self.assertEqual(ex["desc"], [len(ex["roster"]) - 2, len(ex["roster"]) - 1])

    def test_ties_by_first_occurrence(self):
        ex, _ = self.roster([[
            '"Here," said the porter to Oliver.',
            '"There," said the cook to Oliver, and the porter laughed with the cook.',
        ]], ["Oliver"])
        self.assertEqual(ex["roster"][-2:], ["porter", "cook"])

    def test_key_whitespace_collapsed(self):
        ex, _ = self.roster([[
            '"Who?" asked the old  woman, and Oliver looked at the old woman.',
        ]], ["Oliver"])
        self.assertEqual(ex["roster"][-1:], ["old woman"])
        self.assertEqual(ex["desc"], [len(ex["roster"]) - 1])
        self.assertEqual(sum(1 for i, _, _ in ex["mentions"] if i in ex["desc"]), 2)

    def test_reserve_truncates_names(self):
        names = [f"Q{a}{b}" for a in "abcdefgh" for b in "abcde"][:39]
        paragraphs = [f"Then came {n}, and {n} sat." for n in names]
        paragraphs.append('"Hush," said the nurse to the old gentleman, and the nurse went.')
        ex, v3 = self.roster([paragraphs], names)
        self.assertEqual(len(v3["roster"]), 39)
        self.assertEqual(len(ex["roster"]), 40)
        self.assertEqual(ex["roster"][:38], v3["roster"][:38])
        self.assertEqual(ex["roster"][38:], ["nurse", "old gentleman"])
        self.assertEqual(ex["desc"], [38, 39])

    def test_name_equal_to_key_dropped(self):
        ex, v3 = self.roster([[
            "Then came Doctor, and the doctor sat down by the nurse.",
            '"Well," said Doctor to Oliver.',
        ]], ["Doctor", "Oliver"])
        self.assertIn("Doctor", v3["roster"])
        self.assertNotIn("doctor", ex["roster"])
        self.assertEqual([n for n in ex["roster"] if bx.norm_name(n) == "doctor"], ["Doctor"])
        self.assertEqual([ex["roster"][i] for i in ex["desc"]], ["nurse"])


class Gold(unittest.TestCase):
    def test_gold_by_stripped_alias(self):
        cast, raw = v3_cast()
        with tempfile.TemporaryDirectory() as tmp:
            labels = make_labels(tmp, raw, V3_PEOPLE, V3_SPEAKERS)
            (on, _), _ = bx.build(cast, raw, labels, descriptions=True)
            (off, _), _ = bx.build(cast, raw, labels)
        roster, spans = on["roster"], on["spans"]
        self.assertEqual(roster[-3:], ["nurse", "old lady", "old gentleman"])
        by_speaker = {s["speaker"]: s["gold"] for s in spans}
        self.assertEqual(by_speaker["The Nurse"], [roster.index("nurse")])
        self.assertEqual(by_speaker["Mrs. Bedwin"], [roster.index("Mrs. Bedwin"), roster.index("old lady")])
        self.assertEqual(by_speaker["Mr. Brownlow"], [roster.index("old gentleman")])
        v3_gold = {s["speaker"]: s["gold"] for s in off["spans"]}
        self.assertEqual(v3_gold["The Nurse"], [])
        self.assertEqual(v3_gold["Mrs. Bedwin"], [off["roster"].index("Mrs. Bedwin")])


class NamesFirst(unittest.TestCase):
    def build(self, rule):
        cast, raw = v3_cast()
        with tempfile.TemporaryDirectory() as tmp:
            labels = make_labels(tmp, raw, V3_PEOPLE, V3_SPEAKERS)
            return bx.build(cast, raw, labels, descriptions=True, desc_gold=rule)

    def test_names_first_drops_key_when_name_on_roster(self):
        (any_, _), _ = self.build("any")
        (nf, _), stats = self.build("names-first")
        roster = nf["roster"]
        gold = {s["speaker"]: s["gold"] for s in nf["spans"]}
        self.assertEqual(gold["Mrs. Bedwin"], [roster.index("Mrs. Bedwin")])
        any_gold = {s["speaker"]: s["gold"] for s in any_["spans"]}
        self.assertEqual(any_gold["Mrs. Bedwin"], [roster.index("Mrs. Bedwin"), roster.index("old lady")])
        self.assertEqual(stats["gold_key_dropped"], 1)

    def test_names_first_keeps_key_alone(self):
        for rule in ("any", "names-first"):
            (ex, _), stats = self.build(rule)
            roster = ex["roster"]
            gold = {s["speaker"]: s["gold"] for s in ex["spans"]}
            self.assertEqual(gold["The Nurse"], [roster.index("nurse")], rule)
            self.assertEqual(gold["Mr. Brownlow"], [roster.index("old gentleman")], rule)
        self.assertEqual(stats["gold_key_only"], 2)

    def test_names_first_changes_only_gold(self):
        (a, _), _ = self.build("any")
        (b, _), _ = self.build("names-first")
        strip = lambda e: {**e, "spans": [{k: v for k, v in s.items() if k != "gold"} for s in e["spans"]]}  # noqa: E731
        self.assertEqual(strip(a), strip(b))
        self.assertNotEqual(a["spans"], b["spans"])


class Mentions(unittest.TestCase):
    def test_description_mentions_mapped(self):
        cast, raw = v3_cast()
        (ex, _), _ = bx.build(cast, raw, None, descriptions=True)
        text, roster = ex["text"], ex["roster"]
        names = bx.find_mentions(roster[:min(ex["desc"])], text)
        self.assertEqual(ex["mentions"][:len(names)], names)
        nurse = roster.index("nurse")
        expected, at = [], 0
        while (at := text.find("the nurse", at)) >= 0:
            expected.append((nurse, at + 4, at + 9))
            at += 1
        self.assertEqual(len(expected), 3)
        self.assertEqual([tuple(m) for m in ex["mentions"] if m[0] == nurse], expected)
        lady = roster.index("old lady")
        s = text.index("the old lady") + 4
        self.assertEqual([tuple(m) for m in ex["mentions"] if m[0] == lady], [(lady, s, s + len("old lady"))])
        desc_mentions = ex["mentions"][len(names):]
        self.assertEqual(desc_mentions, sorted(desc_mentions, key=lambda m: (m[1], m[0])))
        self.assertTrue(all(m[0] in ex["desc"] for m in desc_mentions))


if __name__ == "__main__":
    unittest.main()
