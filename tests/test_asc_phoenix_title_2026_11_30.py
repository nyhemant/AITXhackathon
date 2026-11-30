"""2026-11-30 top-10 pass (ChiefGrok item c): Arizona Science Center page says Phoenix.

Title and H1 read "<place> scavenger hunt", the printable sheet sits right under the H1, a
short plain answer says what the hunt is and how to use it, and stops match azscience.org
(Dorrance DOME, formerly the Dorrance Planetarium; no shuttle, rocket, dinosaur or makery cards).
"""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SLUG = "arizona-science-center"
PAGE = ROOT / f"static/field-pack/{SLUG}/index.html"
TITLE = "Phoenix Science Museum Scavenger Hunt: AZ Science Center"
H1 = "Phoenix Science Museum Scavenger Hunt: Arizona Science Center"


class AscPhoenixTitle(unittest.TestCase):
    def setUp(self):
        self.html = PAGE.read_text(encoding="utf-8")

    def test_title_og_twitter_and_h1_say_phoenix(self):
        self.assertLessEqual(len(TITLE), 60)
        self.assertIn(f"<title>{TITLE}</title>", self.html)
        self.assertIn(f'<meta property="og:title" content="{TITLE}" />', self.html)
        self.assertIn(f'<meta name="twitter:title" content="{TITLE}" />', self.html)
        self.assertIn(f"<h1>☀️ {H1}</h1>", self.html)

    def test_printable_sits_under_the_h1(self):
        h1 = self.html.index("<h1>")
        block = self.html.index('id="printable-hunt"')
        self.assertLess(h1, block)
        self.assertLess(block - h1, 200)

    def test_plain_answer_near_the_top(self):
        import generate_bdo_seo as g

        intro = g.PAGE_COPY[f"/field-pack/{SLUG}/"]["intro"]
        self.assertTrue(intro.startswith("Looking for a science museum scavenger hunt in Phoenix?"))
        self.assertIn("Print the hunt below", intro)
        self.assertIn(f'<p class="lead seo-intro">{intro}</p>', self.html)
        self.assertLess(self.html.index("seo-intro"), self.html.index('id="start-here"'))
        self.assertIsNone(re.search(r"\b(?:free|we|our|us)\b", intro, re.I))

    def test_generator_matches_page(self):
        import generate_bdo_seo as g

        self.assertEqual(g.SEO_TITLE_LABELS[SLUG], TITLE)
        self.assertIn(g.SEO_META_DESCRIPTIONS[SLUG], self.html)
        self.assertLessEqual(len(g.SEO_META_DESCRIPTIONS[SLUG]), 155)
        self.assertEqual(g.PAGE_COPY[f"/field-pack/{SLUG}/"]["h1"], H1)

    def test_stops_match_the_official_site(self):
        v = json.loads((ROOT / f"static/field-pack/data/venues/{SLUG}.json").read_text(encoding="utf-8"))
        items = {i["id"]: i for i in v["items"]}
        self.assertEqual(items["sci_planet"]["display_label"], "Dorrance DOME")
        self.assertEqual(items["sci_planet"]["presence_url"], "https://www.azscience.org/experience/dorrance-dome/")
        banned = {r["catalog_id"] for r in v["do_not_list"]}
        self.assertTrue({"sci-rocket", "sci-dinosaur", "sci-shuttle", "cm-makery"} <= banned)
        block = re.search(r'<section class="kz-scav-top.*?</section>', self.html, re.S).group(0)
        for gone in ("Space shuttle", "Rockets", "Dinosaur hall", "Creative Makery", "Dorrance Planetarium", "15 quiet seconds"):
            self.assertNotIn(gone, block)
        self.assertNotIn("Dorrance Planetarium</", self.html)


if __name__ == "__main__":
    unittest.main()
