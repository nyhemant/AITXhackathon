"""2026-12-04: Winter Break Pack notify-me demand signal (GA event only)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "static/field-pack/js/winter-pack-notify-v2.js"
FP = ROOT / "static/field-pack"
BATCH_NOV23 = (
    "amnh",
    "national-aquarium-baltimore",
    "st-louis-zoo",
    "lincoln-park-zoo",
)
# live_check still byte-matches these 24 pages against main.
FROZEN_24 = (
    "air-and-space", "amnh", "aquarium-of-the-pacific", "austin-zoo", "banff",
    "bronx-zoo", "calgary-zoo", "california-science-center", "dallas-zoo",
    "discovery-place", "fort-worth-zoo", "joshua-tree", "lincoln-park-zoo",
    "museum-of-science-industry-chi", "nashville-adventure-science",
    "national-aquarium-baltimore", "national-zoo", "redwood", "san-antonio-zoo",
    "seattle-aquarium", "sequoia", "shedd-aquarium", "st-louis-zoo", "toronto-zoo",
)
PAY = re.compile(r"checkout|pre-?order|stripe|payment|paypal|buy now|price-collection", re.I)
WE = re.compile(r"\b(we|our|us)\b", re.I)
SCRIPT = 'src="/field-pack/js/winter-pack-notify-v2.js?v=1"'


class WinterPackNotify(unittest.TestCase):
    def test_script_is_a_signal_only(self):
        text = JS.read_text(encoding="utf-8")
        self.assertIn("winter_pack_notify", text)
        self.assertIn("source_page", text)
        self.assertIn("venue", text)
        self.assertIn("@media print", text)
        self.assertIn("kz_wp_seen", text)
        self.assertIn("kz_wp_done", text)
        self.assertIn("sessionStorage", text)
        self.assertIn("afterprint", text)
        self.assertIn("Winter Break Pack, $5, coming Dec 15. Want it?", text)
        self.assertIn("Yes, I'd use this", text)
        self.assertIn("Thanks! Look for it here on KidZooKit by Dec 15. No payment now.", text)
        self.assertIn("6000", text)
        self.assertNotIn("Notify me", text)
        copy = "Winter Break Pack, $5, coming Dec 15. Want it? Yes, I'd use this Thanks! Look for it here on KidZooKit by Dec 15. No payment now."
        self.assertIsNone(WE.search(copy))
        self.assertIsNone(PAY.search(text.replace("No payment now.", "")))
        self.assertNotIn("winter_pack_email_submit", text)
        self.assertNotIn("/api/newsletter", text)
        for slug in BATCH_NOV23:
            self.assertIn(f'"{slug}"', text)

    def test_nov23_and_frozen_pages_do_not_load_the_script(self):
        for slug in FROZEN_24:
            html = (FP / slug / "index.html").read_text(encoding="utf-8")
            with self.subTest(slug=slug):
                self.assertNotIn("winter-pack-notify-v2.js", html)

    def test_a_live_place_page_and_print_paths_load_the_script(self):
        for path in (
            FP / "phoenix-zoo" / "index.html",
            FP / "omaha-henry-doorly" / "index.html",
            FP / "index.html",
            ROOT / "static/printables/index.html",
        ):
            with self.subTest(path=str(path)):
                html = path.read_text(encoding="utf-8")
                self.assertIn(SCRIPT, html)
                self.assertLessEqual(html.count("winter-pack-notify"), 1)

    def test_generator_skips_the_frozen_set(self):
        import sys
        sys.path.insert(0, str(ROOT / "scripts"))
        import generate_bdo_seo as g

        self.assertEqual(g.winter_pack_script_tag("dallas-zoo"), "")
        self.assertEqual(g.winter_pack_script_tag("amnh"), "")
        self.assertIn(SCRIPT, g.winter_pack_script_tag("phoenix-zoo"))


if __name__ == "__main__":
    unittest.main()
