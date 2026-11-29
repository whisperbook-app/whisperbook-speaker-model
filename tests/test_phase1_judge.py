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


if __name__ == "__main__":
    unittest.main()
