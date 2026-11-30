"""2026-11-30: the National Aquarium page title says Baltimore and keeps "Near DC" (H1/meta unchanged)."""
import re
import unittest
from pathlib import Path

PAGE = Path(__file__).resolve().parents[1] / "static/field-pack/national-aquarium-baltimore/index.html"
TITLE = "National Aquarium Baltimore Scavenger Hunt, Near DC"


class NabBaltimoreTitle(unittest.TestCase):
    def test_title_og_twitter(self):
        t = PAGE.read_text(encoding="utf-8")
        self.assertLessEqual(len(TITLE), 60)
        self.assertIn(f"<title>{TITLE}</title>", t)
        self.assertIn(f'<meta property="og:title" content="{TITLE}" />', t)
        self.assertIn(f'<meta name="twitter:title" content="{TITLE}" />', t)
        self.assertNotIn("Washington DC Aquarium Printable", t)
        self.assertIn("in Baltimore", re.search(r'<meta name="description" content="([^"]*)"', t).group(1))


if __name__ == "__main__":
    unittest.main()
