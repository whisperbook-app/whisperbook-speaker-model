"""Cast 1.9.0's descriptions (src/descriptions.rs at 942e59f): each Rust unit test, case for case."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prep"))
import descriptions as d  # noqa: E402


class Descriptions(unittest.TestCase):
    def test_description_key_strips_determiner(self):
        self.assertEqual(d.key("A nurse"), "nurse")
        self.assertEqual(d.key("the nurse"), "nurse")
        self.assertEqual(d.key("the old woman"), "old woman")

    def test_drops_other_adjectives(self):
        self.assertEqual(d.key("the pretty nurse"), "nurse")
        text = "Then the old, wrinkled nurse sat down."
        found = d.find(text, [])
        self.assertEqual(len(found), 1)
        s, e, k = found[0]
        self.assertEqual(text[s:e], "nurse")
        self.assertEqual(k, "nurse")

    def test_no_description_inside_dialogue(self):
        text = '"Call the nurse," he said.'
        quote = (0, text.rindex('"') + 1)
        self.assertEqual(d.find(text, [quote]), [])

    def test_no_description_for_anaphora(self):
        self.assertEqual(d.find("the other said; a voice called; the one who", []), [])
        for word in ["other", "one", "voice", "figure", "person", "creature", "elder", "younger"]:
            self.assertNotIn(word, d.ROLE_NOUNS, word)

    def test_double_spaces_from_pdf(self):
        text = "Behind her stood a  beefy  guy."
        found = d.find(text, [])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][2], "guy")
        self.assertEqual(text[found[0][0]:found[0][1]], "guy")
        self.assertEqual(d.key("a  beefy  guy"), "guy")

    def test_no_description_from_a_capitalised_phrase(self):
        self.assertEqual(d.find("Then the Invisible Man came in.", []), [])
        self.assertEqual(d.find("At last the Doctor came in.", []), [])
        self.assertIsNone(d.key("the Invisible Man"))
        text = "Then the old nurse came in."
        found = d.find(text, [])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][2], "old nurse")
        self.assertEqual(text[found[0][0]:found[0][1]], "old nurse")
        self.assertEqual(d.key("The nurse"), "nurse")


if __name__ == "__main__":
    unittest.main()
