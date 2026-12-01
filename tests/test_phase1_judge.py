"""eval/phase1_check.py: the description-aware judge (--descriptions) and the unnamed-speaker set.

People are built the way prep/build_examples.py's `pdnc_labels` builds them (`names`, `unique`,
`descs`); prediction rows have train/ranker.py predict's fields. Everything here is synthetic.
"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import phase1_check as p1  # noqa: E402

be = p1.be


def person(*names):
    """A PDNC character with these listed names, as pdnc_labels gives it (without unique words)."""
    return {"names": {be.norm_name(n) for n in names}, "unique": set(), "descs": {be.desc_alias(n) for n in names}}


def row(name, speaker, p=0.99, is_desc=False, rules_name=None, rules_is_desc=False, gold=(0,)):
    return {"span_id": f"s-{name}-{speaker}", "name": name, "p_name": p, "p_null": 0.0, "speaker": speaker,
            "gold": list(gold), "rules_label": None, "rules_name": rules_name, "rules_is_desc": rules_is_desc,
            "gold_names": [], "is_desc": is_desc}


class DescriptionJudge(unittest.TestCase):
    def setUp(self):
        self.people = {"The Nurse": person("The Nurse"), "Mr. Brownlow": person("Mr. Brownlow"),
                       "Mrs. Bedwin": person("Mrs. Bedwin", "the old lady")}

    def test_key_equal_to_article_stripped_alias_is_right(self):
        self.assertEqual(p1.judge("nurse", "The Nurse", self.people, is_desc=True), "right")

    def test_key_not_an_alias_is_wrong(self):
        self.assertEqual(p1.judge("old gentleman", "Mr. Brownlow", self.people, is_desc=True), "wrong")

    def test_named_speaker_right_under_either_label(self):
        self.assertEqual(p1.judge("old lady", "Mrs. Bedwin", self.people, is_desc=True), "right")
        self.assertEqual(p1.judge("Mrs. Bedwin", "Mrs. Bedwin", self.people), "right")

    def test_tally_uses_the_flag_of_each_answer(self):
        rows = [row("nurse", "The Nurse", is_desc=True),                       # model, key: right
                row("old gentleman", "Mr. Brownlow", is_desc=True),            # model, key: wrong
                row("x", "The Nurse", rules_name="nurse", rules_is_desc=True)]  # rules, key: right
        try:
            p1.DESCRIPTIONS = True
            t = p1.tally(rows, 0.9, self.people)
        finally:
            p1.DESCRIPTIONS = False
        self.assertEqual((t["right"], t["wrong"], t["model_right"], t["model_wrong"]), (2, 1, 1, 1))

    def test_without_the_flag_answers_are_judged_as_names(self):
        rows = [row("nurse", "The Nurse", is_desc=True)]
        t = p1.tally(rows, 0.9, self.people)
        self.assertEqual((t["right"], t["wrong"]), (0, 1))  # "nurse" is not one of its names


class BareSurname(unittest.TestCase):
    """The decided judge (2026-11-19): unchanged by descriptions."""

    def people(self):
        return {"Josiah Bounderby": person("Josiah Bounderby", "Mr. Bounderby"), "Bounderby": person("Bounderby"),
                "Mr. Gradgrind": person("Mr. Gradgrind"), "Tom Gradgrind": person("Mr. Gradgrind", "Tom")}

    def test_bare_surname_goes_to_the_one_man_who_speaks(self):
        people = p1.add_bare_surnames(self.people(), {"Josiah Bounderby": 5, "Mr. Gradgrind": 3, "Tom Gradgrind": 2})
        for flag in (False, True):
            p1.DESCRIPTIONS = flag
            try:
                self.assertEqual(p1.judge("Bounderby", "Josiah Bounderby", people), "right")
                self.assertEqual(p1.judge("Gradgrind", "Mr. Gradgrind", people), "wrong")  # two men speak
            finally:
                p1.DESCRIPTIONS = False

    def test_strict_names_without_the_rule(self):
        self.assertEqual(p1.judge("Bounderby", "Josiah Bounderby", self.people()), "wrong")


class UnnamedSet(unittest.TestCase):
    def test_aliases_from_csv(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "character_info.csv"
            with path.open("w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["Character ID", "Main Name", "Aliases", "Gender", "Category"])
                w.writerow([0, "The Nurse", "{'The Nurse', 'the old woman'}", "F", "minor"])
                w.writerow([1, "Mr. Brownlow", "{'Mr. Brownlow', 'the old gentleman'}", "M", "major"])
                w.writerow([2, "Oliver", "{'Oliver', '_narr'}", "M", "major"])
            al = p1.pdnc_aliases(path)
        self.assertEqual(al["The Nurse"], {"The Nurse", "the old woman"})
        self.assertEqual(al["Oliver"], {"Oliver"})  # the storyteller tag is not a name

    def test_unnamed_lines_are_labelled_spans_of_speakers_with_only_article_aliases(self):
        aliases = {"The Nurse": {"The Nurse", "the old woman"}, "Mr. Brownlow": {"Mr. Brownlow", "the old gentleman"},
                   "A Man": {"a man"}, "Anny": {"Anny"}}
        rows = [row("a", "The Nurse"), row("b", "Mr. Brownlow"), row("c", "A Man", gold=()),
                row("d", "Anny"), row("e", "the turnkey"),  # unresolved speaker string: its own alias
                {**row("f", "The Nurse"), "gold": None}]  # unlabelled: not counted
        got = [r["span_id"] for r in p1.unnamed_lines(rows, aliases)]
        self.assertEqual(got, ["s-a-The Nurse", "s-c-A Man", "s-e-the turnkey"])


def desc_row(name, speaker, gold_is_desc, p=0.99):
    """A model answer that is a description key; `gold_is_desc` flags each gold index (True: a key)."""
    return {**row(name, speaker, p=p, is_desc=True, gold=range(len(gold_is_desc))), "gold_is_desc": list(gold_is_desc)}


class DescriptionAnswers(unittest.TestCase):
    """description_answers: right / wrong and split voice (the speaker is named and on the roster by a name)."""

    def setUp(self):
        self.people = {"The Nurse": person("The Nurse"), "Mr. Brownlow": person("Mr. Brownlow"),
                       "Mrs. Bedwin": person("Mrs. Bedwin", "the old lady"), "The Dodger": person("The Dodger")}
        self.aliases = {"The Nurse": {"The Nurse"}, "Mr. Brownlow": {"Mr. Brownlow"},
                        "Mrs. Bedwin": {"Mrs. Bedwin", "the old lady"}, "The Dodger": {"The Dodger"}}

    def count(self, rows):
        p1.DESCRIPTIONS = True
        try:
            return p1.description_answers(rows, 0.9, self.people, self.aliases)
        finally:
            p1.DESCRIPTIONS = False

    def test_split_voice_right_wrong_and_an_unnamed_speaker(self):
        rows = [desc_row("old lady", "Mrs. Bedwin", [False]),         # split voice, right
                desc_row("gentleman", "Mr. Brownlow", [False]),       # split voice, wrong
                desc_row("nurse", "The Nurse", [True]),               # unnamed speaker, key gold: not split
                desc_row("dodger", "The Dodger", [False]),            # unnamed, on the roster by a word: not split
                desc_row("old lady", "Mrs. Bedwin", [True]),          # named, but only her key on the roster
                desc_row("gentleman", "Mr. Brownlow", []),            # named, off the roster
                row("Mr. Brownlow", "Mr. Brownlow"),                  # a name answer: not counted
                desc_row("nurse", "The Nurse", [True], p=0.5)]        # below the threshold: not counted
        self.assertEqual(self.count(rows), {"right": 4, "wrong": 2, "split voice": 2,
                                            "split voice, right": 1, "split voice, wrong": 1})


class UnnamedSection(unittest.TestCase):
    def test_lines_without_a_name_of_the_speaker_on_the_roster(self):
        people = {"The Nurse": person("The Nurse"), "The Dodger": person("The Dodger")}
        aliases = {"The Nurse": {"The Nurse"}, "The Dodger": {"The Dodger"}}
        rows = [{**row("x", "The Nurse", gold=()), "gold_is_desc": []},               # off the roster
                desc_row("nurse", "The Nurse", [True]),                                # key gold only: no name
                {**row("Dodger", "The Dodger", gold=(0,)), "gold_is_desc": [False]}]   # named by a word
        p1.DESCRIPTIONS = True
        try:
            got = p1.unnamed_section(rows, 0.9, people, aliases)
        finally:
            p1.DESCRIPTIONS = False
        self.assertEqual((got["lines"], got["gold on the roster (name or key)"], got["gold on the roster by a key"]),
                         (3, 2, 1))
        off = got["of which no name of the speaker on the roster"]
        self.assertEqual(off["lines"], 2)
        self.assertEqual((off["rules first, then model at threshold"]["right"],
                          off["rules first, then model at threshold"]["wrong"]), (1, 1))


class BarBlock(unittest.TestCase):
    def report(self, pp_precision):
        system = lambda precision, coverage: {"rules first, then model at threshold":  # noqa: E731
                                              {"precision": precision, "coverage": coverage}}
        return {"pdnc-PrideAndPrejudice": system(pp_precision, 0.4), "Dickens (both)": system(0.96, 0.31),
                "cast-eval lines (PDNC labels)": {"rules first, then model at threshold":
                                                  {"chapters 6 + 9": {"right": 31, "wrong": 0}}}}

    def test_precision_flips_at_the_target(self):
        ot = {"right": 1, "wrong": 0, "precision": 1.0}
        at, under = p1.bar_block(self.report(0.950), ot), p1.bar_block(self.report(0.949), ot)
        self.assertTrue(at["criteria"][0]["pass"])
        self.assertTrue(at["pass"])
        self.assertFalse(under["criteria"][0]["pass"])
        self.assertFalse(under["pass"])

    def test_other_criteria(self):
        r = self.report(0.96)
        self.assertTrue(p1.bar_block(r, {"right": 1, "wrong": 0, "precision": 1.0})["pass"])
        self.assertFalse(p1.bar_block(r, {"right": 0, "wrong": 0, "precision": None})["pass"])  # none right
        self.assertFalse(p1.bar_block(r, {"right": 19, "wrong": 1, "precision": 0.949})["pass"])
        r["cast-eval lines (PDNC labels)"]["rules first, then model at threshold"]["chapters 6 + 9"]["right"] = 30
        self.assertFalse(p1.bar_block(r, {"right": 1, "wrong": 0, "precision": 1.0})["pass"])  # not more than 30
        r = self.report(0.96)
        r["Dickens (both)"]["rules first, then model at threshold"]["coverage"] = 0.305
        self.assertFalse(p1.bar_block(r, {"right": 1, "wrong": 0, "precision": 1.0})["pass"])  # below v3's 0.306


if __name__ == "__main__":
    unittest.main()
