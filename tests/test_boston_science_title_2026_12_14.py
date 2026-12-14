"""2026-12-14 (ChiefGrok): Museum of Science Boston page says Boston in the title and H1.

Title, og/twitter title, JSON-LD names and the H1 read "Boston Science Museum Scavenger Hunt:
Museum of Science". Meta description, URL, canonical, robots and the rest of the page are unchanged.
"""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SLUG = "museum-of-science-boston"
PAGE = ROOT / f"static/field-pack/{SLUG}/index.html"
TITLE = "Boston Science Museum Scavenger Hunt: Museum of Science"
OLD = "Museum of Science Scavenger Hunt for Kids"


class BostonScienceTitle(unittest.TestCase):
    def setUp(self):
        self.html = PAGE.read_text(encoding="utf-8")

    def test_title_og_twitter_ld_and_h1(self):
        self.assertLessEqual(len(TITLE), 60)
        self.assertIn(f"<title>{TITLE}</title>", self.html)
        self.assertIn(f'<meta property="og:title" content="{TITLE}" />', self.html)
        self.assertIn(f'<meta name="twitter:title" content="{TITLE}" />', self.html)
        self.assertIn(f'"@type": "HowTo", "name": "{TITLE}"', self.html)
        self.assertIn(f'"@type": "Article", "headline": "{TITLE}"', self.html)
        self.assertIn(f"<h1>🔭 {TITLE}</h1>", self.html)
        self.assertNotIn(OLD, self.html)

    def test_url_canonical_robots_unchanged(self):
        self.assertIn(f'<link rel="canonical" href="https://kidzookit.com/field-pack/{SLUG}/" />', self.html)
        self.assertIn('<meta name="robots" content="index,follow" />', self.html)
        self.assertEqual(len(re.findall(r"<h1[ >]", self.html)), 1)

    def test_generator_matches_page(self):
        import generate_bdo_seo as g

        self.assertEqual(g.SEO_TITLE_LABELS[SLUG], TITLE)
        self.assertEqual(g.PAGE_COPY[f"/field-pack/{SLUG}/"]["h1"], TITLE)
        self.assertIsNone(re.search(r"\b(?:free|we|our|us)\b", TITLE, re.I))

    def test_amnh_is_not_touched(self):
        amnh = (ROOT / "static/field-pack/amnh/index.html").read_text(encoding="utf-8")
        self.assertIn("<title>AMNH Printable Scavenger Hunt: Museum of Natural History</title>", amnh)
        self.assertNotIn("Boston Science Museum Scavenger Hunt", amnh)


if __name__ == "__main__":
    unittest.main()
