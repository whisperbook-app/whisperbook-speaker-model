"""Offline unit tests for pure logic in prep/build_examples.py and eval/phase1_check.py.

Uses synthetic fixtures only — no gitignored weights, models, or sibling repos required.
"""
from __future__ import annotations

import csv
import importlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
for subdir in ("prep", "eval"):
    path = str(ROOT / subdir)
    if path not in sys.path:
        sys.path.insert(0, path)

import build_examples as be  # noqa: E402
import phase1_check as p1  # noqa: E402


class TestBuildExamplesHelpers(unittest.TestCase):
    def test_norm_name(self):
        self.assertEqual(be.norm_name("Mr. Darcy"), "mr darcy")
        self.assertEqual(be.norm_name("  Mrs.  Bennet  "), "mrs bennet")
        self.assertEqual(be.norm_name("Lady Catherine"), "lady catherine")

    def test_align_block_exact_and_collapsed_whitespace(self):
        raw = b'Hello\nworld  "Hi there!"\tend'
        # Exact length match with \n -> space
        self.assertEqual(be.align_block(raw, 0, b"Hello world"), list(range(0, 12)))
        # Collapsed multi-space and tab
        pos = be.align_block(raw, 0, b'Hello world "Hi there!" end')
        self.assertEqual(pos[0], 0)
        self.assertEqual(pos[-1], len(raw))
        # Mismatch raises ValueError
        with self.assertRaises(ValueError):
            be.align_block(raw, 0, b"Goodbye")

    def test_titled_extraction_and_particles(self):
        text = (
            "Mr Darcy met Mrs. Bennet and Lady Catherine. "
            "Mr. van der Luyden spoke with Mr. De Griers, not Mr. Darcy's cousin."
        )
        counts = be.titled(text)
        self.assertEqual(counts["Mr. Darcy"], 1)
        self.assertEqual(counts["Mrs. Bennet"], 1)
        self.assertEqual(counts["Lady Catherine"], 1)
        self.assertEqual(counts["Mr. van der Luyden"], 1)
        self.assertEqual(counts["Mr. De Griers"], 1)

    def test_roster_rules_and_keep_label(self):
        book_text = (
            "However, Elizabeth answered quickly. "
            "However, she spoke to Mary and Bennet. "
            "While Mary waited, Elizabeth smiled."
        )
        mid = be.roster_rules(book_text)
        self.assertGreater(mid["Elizabeth"], 0)
        self.assertGreater(mid["Mary"], 0)
        self.assertEqual(mid["However"], 0)
        self.assertEqual(mid["While"], 0)

        self.assertTrue(be.keep_label("Elizabeth", mid))
        self.assertTrue(be.keep_label("Mrs. Bennet", mid))
        self.assertFalse(be.keep_label("However", mid))
        self.assertFalse(be.keep_label("While Mary", mid))
        self.assertFalse(be.keep_label("Mr", mid))
        self.assertFalse(be.keep_label("I", mid))
        self.assertFalse(be.keep_label("Archer's", mid))
        self.assertFalse(be.keep_label("I\u2019m", mid))

    def test_find_mentions(self):
        text = "Mr Bennet asked Elizabeth, while Mr. Bennet watched Elizabeth."
        mentions = be.find_mentions(["Mr. Bennet", "Elizabeth"], text)
        extracted = [(i, text[s:e]) for i, s, e in mentions]
        self.assertEqual(
            extracted,
            [(0, "Mr Bennet"), (1, "Elizabeth"), (0, "Mr. Bennet"), (1, "Elizabeth")],
        )

    def test_is_speaker(self):
        person = {
            "names": {"elizabeth bennet", "lizzy", "elizabeth"},
            "unique": {"elizabeth", "lizzy"},
        }
        self.assertTrue(be.is_speaker("Elizabeth", person))
        self.assertTrue(be.is_speaker("Miss Elizabeth", person))
        self.assertTrue(be.is_speaker("Lizzy", person))
        self.assertFalse(be.is_speaker("Mr. Bennet", person))
        self.assertFalse(be.is_speaker("Jane", person))

    def test_pdnc_labels_with_inserted_offsets(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with (d / "character_info.csv").open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["Main Name", "Aliases"])
                w.writeheader()
                w.writerow({"Main Name": "Elizabeth Bennet", "Aliases": "['Lizzy', 'Miss Bennet']"})
                w.writerow({"Main Name": "Jane Bennet", "Aliases": "['Jane']"})
            with (d / "quotation_info.csv").open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=["speaker", "quoteByteSpans"])
                w.writeheader()
                w.writerow({"speaker": "Lizzy", "quoteByteSpans": "[(10, 20)]"})
                w.writerow({"speaker": "Mr. Darcy", "quoteByteSpans": "[(40, 55)]"})

            subs, people = be.pdnc_labels(d, inserted=[5, 30])
            # Offset 10 has 1 insertion before it (+2), offset 40 has 2 insertions (+4).
            self.assertEqual(subs, [(12, 22, "Elizabeth Bennet"), (44, 59, "Mr. Darcy")])
            self.assertIn("elizabeth", people["Elizabeth Bennet"]["unique"])
            self.assertNotIn("bennet", people["Elizabeth Bennet"]["unique"])
            self.assertIn("Mr. Darcy", people)

    def test_add_turn_facts(self):
        # 3 paragraphs:
        # para 0: cand 0 tags paragraph (in reporting clause), cand 1 named inside quote
        # para 1: two spans; span 1b names cand 2 inside quote; no explicit tag
        # para 2: cand 1 chosen by rules
        rows = [
            {"para": 0, "facts": {"0": [0, 1, 1, 0.1, 0], "1": [1, 0, 0, 1.0, 0]}},
            {"para": 1, "facts": {}},
            {"para": 1, "facts": {"2": [1, 0, 0, 1.0, 0]}},
            {"para": 2, "facts": {"1": [0, 0, 0, 1.0, 1]}},
        ]
        be.add_turn_facts(rows)
        for r in rows:
            for vals in r["facts"].values():
                self.assertEqual(len(vals), 12)
        # In para 1, span 0 (rows[1]):
        # prev1 is cand 0 (from para 0), next1 is cand 1 (from para 2),
        # addressed_before is cand 1 (named inside para 0), addressed_in_turn is cand 2 (sibling in para 1)
        f1 = rows[1]["facts"]
        self.assertEqual(f1["0"][5:], [0, 1, 0, 0, 0, 0, 0])  # prev1
        self.assertEqual(f1["1"][5:], [0, 0, 0, 1, 0, 1, 0])  # next1 + addressed_before
        self.assertEqual(f1["2"][5:], [0, 0, 0, 0, 0, 0, 1])  # addressed_in_turn
        # In para 0: own=cand 0, next2=cand 1
        self.assertEqual(rows[0]["facts"]["0"][5:], [1, 0, 0, 0, 0, 0, 0])
        self.assertEqual(rows[0]["facts"]["1"][5:], [0, 0, 0, 0, 1, 0, 0])

    def test_build_synthetic_chapter(self):
        p0 = 'Then Elizabeth said, "Hello, Darcy!"'
        p1 = '"Good day, Elizabeth," replied Mr. Darcy.'
        p2 = '"Who is there?" asked a stranger.'
        raw_text = f"{p0}\n\n{p1}\n\n{p2}"
        raw = raw_text.encode("utf-8")
        o0 = 0
        o1 = raw.index(p1.encode("utf-8"))
        o2 = raw.index(p2.encode("utf-8"))

        q0_start = p0.index('"Hello, Darcy!"')
        q0_end = q0_start + len('"Hello, Darcy!"')
        q1_start = p1.index('"Good day, Elizabeth,"')
        q1_end = q1_start + len('"Good day, Elizabeth,"')
        q2_start = p2.index('"Who is there?"')
        q2_end = q2_start + len('"Who is there?"')

        cast = {
            "name": "synthetic-book",
            "blocks": [
                {"block_id": f"reading-raw-{o0}-0", "role": "body", "text": p0},
                {"block_id": f"reading-raw-{o1}-1", "role": "body", "text": p1},
                {"block_id": f"reading-raw-{o2}-2", "role": "body", "text": p2},
            ],
            "candidates": {"c1": ["Elizabeth"], "c2": ["Mr. Darcy"]},
            "chapters": [
                {
                    "chapter_id": "ch1",
                    "block_ids": [
                        f"reading-raw-{o0}-0",
                        f"reading-raw-{o1}-1",
                        f"reading-raw-{o2}-2",
                    ],
                    "mentions": [
                        {"kind": "name", "candidate_id": "c1"},
                        {"kind": "name", "candidate_id": "c2"},
                    ],
                    "spans": [
                        {
                            "span_id": "s0",
                            "kind": "dialogue",
                            "block_id": f"reading-raw-{o0}-0",
                            "range": {"start": q0_start, "end": q0_end},
                        },
                        {
                            "span_id": "s1",
                            "kind": "dialogue",
                            "block_id": f"reading-raw-{o1}-1",
                            "range": {"start": q1_start, "end": q1_end},
                        },
                        {
                            "span_id": "s2",
                            "kind": "dialogue",
                            "block_id": f"reading-raw-{o2}-2",
                            "range": {"start": q2_start, "end": q2_end},
                        },
                    ],
                    "rules": {
                        "s0": {"speaker_kind": "candidate", "candidate_id": "c1"},
                    },
                }
            ],
        }
        people = {
            "Elizabeth Bennet": {"names": {"elizabeth", "elizabeth bennet"}, "unique": {"elizabeth"}},
            "Fitzwilliam Darcy": {"names": {"mr darcy", "darcy"}, "unique": {"darcy"}},
            "Stranger": {"names": {"stranger"}, "unique": {"stranger"}},
        }
        subs = [
            (o0 + q0_start, o0 + q0_end, "Elizabeth Bennet"),
            (o1 + q1_start, o1 + q1_end, "Fitzwilliam Darcy"),
            (o2 + q2_start, o2 + q2_end, "Stranger"),
        ]

        examples, stats = be.build(cast, raw, (subs, people))
        self.assertEqual(len(examples), 1)
        ex = examples[0]
        self.assertIn("Elizabeth", ex["roster"])
        self.assertIn("Mr. Darcy", ex["roster"])
        self.assertEqual(len(ex["spans"]), 3)

        s0, s1, s2 = ex["spans"]
        liz_idx = ex["roster"].index("Elizabeth")
        darcy_idx = ex["roster"].index("Mr. Darcy")
        self.assertEqual(s0["rules"], liz_idx)
        self.assertEqual(s0["gold"], [liz_idx])
        self.assertEqual(s1["gold"], [darcy_idx])
        self.assertEqual(s2["gold"], [])  # Stranger not in roster
        for s in ex["spans"]:
            for fv in s["facts"].values():
                self.assertEqual(len(fv), 12)
        self.assertEqual(stats["spans_speaker_in_roster"], 2)
        self.assertEqual(stats["spans_speaker_not_in_roster"], 1)


class TestPhase1Check(unittest.TestCase):
    def setUp(self):
        self.aliases = {
            "Elizabeth Bennet": {"names": {"elizabeth", "lizzy", "elizabeth bennet"}, "unique": {"elizabeth", "lizzy"}},
            "Fitzwilliam Darcy": {"names": {"mr darcy", "darcy"}, "unique": {"darcy"}},
        }

    def test_judge(self):
        self.assertEqual(p1.judge(None, "Elizabeth Bennet", self.aliases), "silent")
        self.assertEqual(p1.judge("Lizzy", "Elizabeth Bennet", self.aliases), "right")
        self.assertEqual(p1.judge("Mr. Darcy", "Elizabeth Bennet", self.aliases), "wrong")

    def test_answers_precedence_and_modes(self):
        rows = [
            {"span_id": "1", "rules_name": "Elizabeth", "rules_label": "Elizabeth", "name": "Mr. Darcy", "p_name": 0.99, "speaker": "Elizabeth Bennet"},
            {"span_id": "2", "rules_name": None, "rules_label": "Mrs", "name": "Mr. Darcy", "p_name": 0.96, "speaker": "Fitzwilliam Darcy"},
            {"span_id": "3", "rules_name": None, "rules_label": None, "name": "Elizabeth", "p_name": 0.50, "speaker": "Elizabeth Bennet"},
        ]
        # Rules first, then model at tau=0.95
        res = [(r["span_id"], name, how) for r, name, how in p1.answers(rows, tau=0.95)]
        self.assertEqual(res, [("1", "Elizabeth", "rules"), ("2", "Mr. Darcy", "model"), ("3", None, "silent")])

        # Rules only: row 2 has rules_label without rules_name -> vague
        res_rules = [(r["span_id"], name, how) for r, name, how in p1.answers(rows, tau=0.95, use_model=False)]
        self.assertEqual(res_rules, [("1", "Elizabeth", "rules"), ("2", None, "vague"), ("3", None, "silent")])

        # Model only
        res_model = [(r["span_id"], name, how) for r, name, how in p1.answers(rows, tau=0.95, use_rules=False)]
        self.assertEqual(res_model, [("1", "Mr. Darcy", "model"), ("2", "Mr. Darcy", "model"), ("3", None, "silent")])

    def test_tally_and_empty(self):
        rows = [
            {"span_id": "1", "rules_name": "Elizabeth", "rules_label": "Elizabeth", "name": "Elizabeth", "p_name": 0.99, "speaker": "Elizabeth Bennet"},
            {"span_id": "2", "rules_name": None, "rules_label": None, "name": "Mr. Darcy", "p_name": 0.96, "speaker": "Fitzwilliam Darcy"},
            {"span_id": "3", "rules_name": None, "rules_label": None, "name": "Elizabeth", "p_name": 0.95, "speaker": "Fitzwilliam Darcy"},
            {"span_id": "4", "rules_name": None, "rules_label": None, "name": "Elizabeth", "p_name": 0.40, "speaker": "Elizabeth Bennet"},
        ]
        t = p1.tally(rows, 0.95, self.aliases)
        self.assertEqual(t["lines"], 4)
        self.assertEqual(t["right"], 2)
        self.assertEqual(t["wrong"], 1)
        self.assertEqual(t["silent"], 1)
        self.assertEqual(t["model_right"], 1)
        self.assertEqual(t["model_wrong"], 1)
        self.assertEqual(t["precision"], round(2 / 3, 3))
        self.assertEqual(t["coverage"], 0.5)

        empty = p1.tally([], 0.95, self.aliases)
        self.assertIsNone(empty["precision"])
        self.assertIsNone(empty["coverage"])

    def test_choose_threshold(self):
        # 19 right at >= 0.90, 1 wrong at 0.85 -> tau=0.85 gives 19/20 = 0.95 exactly;
        # add another wrong at 0.80 -> tau=0.80 gives 19/21 < 0.95, so chosen tau must be 0.85.
        rows = [
            {"rules_name": None, "name": "Elizabeth", "p_name": 0.90 + 0.001 * i, "speaker": "Elizabeth Bennet"}
            for i in range(19)
        ]
        rows.append({"rules_name": None, "name": "Mr. Darcy", "p_name": 0.85, "speaker": "Elizabeth Bennet"})
        rows.append({"rules_name": None, "name": "Mr. Darcy", "p_name": 0.80, "speaker": "Elizabeth Bennet"})
        # Rules-answered row should be ignored when choosing threshold
        rows.append({"rules_name": "Elizabeth", "name": "Mr. Darcy", "p_name": 0.99, "speaker": "Elizabeth Bennet"})

        tau, n, right = p1.choose_threshold(rows, self.aliases)
        self.assertEqual(tau, 0.85)
        self.assertEqual(n, 20)
        self.assertEqual(right, 19)

        # When no threshold reaches 95% precision, returns 1.01
        all_wrong = [{"rules_name": None, "name": "Mr. Darcy", "p_name": 0.99, "speaker": "Elizabeth Bennet"}]
        self.assertEqual(p1.choose_threshold(all_wrong, self.aliases), (1.01, 0, 0))

    def test_rune_whisperbook_dir_env_override(self):
        with mock.patch.dict(os.environ, {"RUNE_WHISPERBOOK_DIR": "/tmp/custom-rune"}):
            reloaded = importlib.reload(p1)
            self.assertEqual(reloaded.CAST_EVAL, Path("/tmp/custom-rune/integration/cast-eval"))
        importlib.reload(p1)


if __name__ == "__main__":
    unittest.main()
