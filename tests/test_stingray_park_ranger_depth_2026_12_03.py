"""2026-12-03: stingray Park Ranger goes from 5 to 10 sourced questions.

Slots 1-5 and the Learn-first lines stay as they were; slots 6-10 name their
source (CSULB Shark Lab, Smithsonian's National Zoo, Britannica Kids).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from study_cards import STUDY_SLOTS, study_deck_for, validate_deck  # noqa: E402

OLD_TEACH = [
    "Locomotion splits into undulatory (more than one wave) and oscillatory (fewer waves / wing-like).",
    "Most myliobatoids are marine, from coasts to deep water.",
    "Spiracles move less volume than the mouth path, but enough while waiting in ambush.",
    "We keep denser family lists for later.",
]
NEW_IDS = ["barb-is-a-scale", "two-stingers", "spine-like-fingernail", "batoid-cousins", "round-vs-whiptail"]
OLD_IDS = ["myliobatiformes-soft"]


class StingrayParkRangerDepth(unittest.TestCase):
    def setUp(self):
        self.deck = study_deck_for("stingray", "hard")

    def test_ten_questions_valid(self):
        self.assertEqual(len(self.deck["questions"]), STUDY_SLOTS)
        self.assertEqual(validate_deck(self.deck), [])

    def test_old_questions_and_teach_kept(self):
        ids = [q["id"] for q in self.deck["questions"]]
        self.assertEqual(ids[0], "myliobatiformes-soft")
        self.assertEqual(ids[5:], NEW_IDS)
        for line in OLD_TEACH:
            self.assertIn(line, self.deck["teach"])
        self.assertEqual(len(self.deck["teach"]), 5)

    def test_new_whys_name_a_source(self):
        for q in self.deck["questions"][5:]:
            self.assertRegex(q["why"], r"CSULB|California State University|Smithsonian|Britannica")

    def test_no_free_word(self):
        for q in self.deck["questions"][5:]:
            blob = " ".join([q["stem"], q["why"], *q["choices"]])
            self.assertNotRegex(blob, r"\bFree\b")


if __name__ == "__main__":
    unittest.main()
