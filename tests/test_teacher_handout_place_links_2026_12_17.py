"""2026-12-17 (search visibility): every zoo/aquarium/museum place page links the
Teacher Handout page from its "Print for the trip" column; parks keep their single link."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "static" / "field-pack"
LI = '<li><a href="/printables/teacher-handout/" data-related-link="teacher-handout">Field trip teacher handout printable</a></li>'


def explore(slug):
    s = (FIELD / slug / "index.html").read_text(encoding="utf-8")
    m = re.search(r"<!-- kz-mesh:explore -->.*?<!-- /kz-mesh:explore -->", s, re.S)
    return m.group(0) if m else ""


class TeacherHandoutPlaceLinks(unittest.TestCase):
    def test_strong_place_pages_link_teacher_handout_after_existing_printable(self):
        for slug, first in [("amnh", "/printables/zoo-day-journal/"), ("st-louis-zoo", "/printables/scavenger-hunt/"),
                            ("aquarium-of-the-pacific", "/printables/animal-bingo/"),
                            ("national-aquarium-baltimore", "/printables/animal-bingo/"),
                            ("museum-of-science-industry-chi", "/printables/zoo-day-journal/")]:
            b = explore(slug)
            self.assertIn(LI, b, slug)
            self.assertLess(b.index(f'href="{first}"'), b.index(LI), slug)
            self.assertEqual(b.count('href="/printables/teacher-handout/"'), 1, slug)

    def test_parks_unchanged(self):
        b = explore("yellowstone")
        self.assertNotIn("teacher-handout", b)
        self.assertIn('href="/printables/" data-related-link="printable"', b)

    def test_many_places_link_it(self):
        n = sum(1 for f in FIELD.glob("*/index.html") if LI in f.read_text(encoding="utf-8"))
        self.assertGreaterEqual(n, 130)

    def test_mesh_script_keeps_it(self):
        s = (ROOT / "scripts" / "add_link_mesh.py").read_text(encoding="utf-8")
        self.assertIn('"/printables/teacher-handout/"', s)
        self.assertIn("Field trip teacher handout printable", s)

    def test_target_page_exists(self):
        self.assertTrue((ROOT / "static" / "printables" / "teacher-handout" / "index.html").exists())


if __name__ == "__main__":
    unittest.main()
