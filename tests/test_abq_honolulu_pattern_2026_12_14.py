"""2026-12-14 (ChiefGrok item c): Honolulu-pattern page for ABQ BioPark Zoo.

The page keeps its title and H1, gets a "Starter list:" lead, and every find is sourced to the
official City of Albuquerque BioPark animals page (presence_url, checked 2026-12-14; all nine
animals are named on it). Flavor lines that implied things the official page does not say
(a hippo water window, a flamingo flock, a giraffe path view) are plain prompts now.
The committed HTML was patched in place, so the embedded venue-data must keep matching the JSON.
"""
import html
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

SLUG = "albuquerque-biopark"
SOURCE = "https://www.cabq.gov/artsculture/biopark/zoo/zoo-animals"
BANNED = re.compile(r"\b(?:free|we|our|us)\b|no-cost", re.I)
OLD_LINES = (
    "Gorillas and chimps first, then",
    "Chimp play and chatter",
    "Official reticulated giraffe",
    "watch the water window",
    "flock — long legs",
)
OFFICIAL_NAMES = (
    "Western Lowland Gorilla", "Chimpanzee", "Reticulated Giraffe", "Southeast African Cheetah",
    "Sumatran Orangutan", "Hartmann's Mountain Zebra", "Southern Warthog", "American Flamingo", "Hippo",
)


def _venue():
    return json.loads((ROOT / f"static/field-pack/data/venues/{SLUG}.json").read_text(encoding="utf-8"))


def _html():
    return (ROOT / f"static/field-pack/{SLUG}/index.html").read_text(encoding="utf-8")


class AbqHonoluluPattern(unittest.TestCase):
    def test_starter_list_lead_is_visible(self):
        import generate_bdo_seo as g

        v = _venue()
        self.assertTrue(v["tagline"].startswith("Starter list: "), v["tagline"])
        lead = g.quiet_hero_lead({}, v)
        self.assertIn(f'<p class="lead">{html.escape(lead, quote=False)}</p>', _html())
        self.assertEqual(len(v["route_90m"]), 3)

    def test_every_find_is_sourced_to_the_official_site(self):
        for item in _venue()["items"]:
            with self.subTest(item=item["id"]):
                self.assertEqual(item.get("presence_url"), SOURCE)
                self.assertEqual(item.get("presence_checked"), "2026-12-14")
                self.assertEqual(item.get("presence_source"), "official_site_page")
        self.assertEqual(len(_venue()["items"]), len(OFFICIAL_NAMES))

    def test_embedded_venue_data_matches_json(self):
        v = _venue()
        m = re.search(r'<script type="application/json" id="venue-data">(.*?)</script>', _html(), re.S)
        emb = json.loads(m.group(1))
        self.assertEqual(emb["tagline"], v["tagline"])
        self.assertEqual({i["id"]: i["one_liner"] for i in emb["items"]}, {i["id"]: i["one_liner"] for i in v["items"]})
        self.assertEqual({i["id"]: i["presence_url"] for i in emb["items"]}, {i["id"]: i["presence_url"] for i in v["items"]})
        for item in v["items"]:
            self.assertIn(html.escape(item["one_liner"], quote=False).replace("&#x27;", "'")[:30], _html())

    def test_copy_rules_and_old_lines_gone(self):
        v = _venue()
        for text in [v["tagline"]] + [i["one_liner"] for i in v["items"]]:
            with self.subTest(text=text):
                self.assertIsNone(BANNED.search(text), text)
        page = _html()
        for old in OLD_LINES:
            with self.subTest(old=old):
                self.assertNotIn(old, page)

    def test_title_h1_url_unchanged(self):
        page = _html()
        self.assertIn("<title>ABQ BioPark Zoo Scavenger Hunt for Kids · KidZooKit</title>", page)
        self.assertIn("<h1>🌵 ABQ BioPark Zoo</h1>", page)
        self.assertIn('<link rel="canonical" href="https://kidzookit.com/field-pack/albuquerque-biopark/" />', page)
        self.assertIn('<meta name="robots" content="index,follow" />', page)

    def test_do_not_list_still_guards_unlisted_animals(self):
        banned = {r["catalog_id"] for r in _venue()["do_not_list"]}
        self.assertTrue({"african-elephant", "sumatran-tiger", "african-penguin", "african-lion", "galapagos-tortoise"} <= banned)


if __name__ == "__main__":
    unittest.main()
