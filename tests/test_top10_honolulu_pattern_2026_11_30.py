"""2026-11-30 top-10 pass (ChiefGrok item b): Honolulu-pattern pages for five top-10 zoos.

Each venue keeps its title and H1, gets a "Starter list:" lead, and every find is sourced to
an official page (presence_url, checked 2026-11-30). The committed HTML was patched in
place, so the embedded venue-data must keep matching the venue JSON.
"""
import html
import json
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

# slug -> official domains a sourced find may point at
VENUES = {
    # Omaha Zoo Foundation adopt list names the Kingdoms of the Night sloths.
    "omaha-henry-doorly": ("www.omahazoo.com", "foundation.omahazoo.com"),
    # bannerghattabiologicalpark.org no longer answers; the park's own site is bannerughattabiopark.org.
    "bangalore-bannerghatta": ("bannerughattabiopark.org",),
    "tampa-zoo": ("zootampa.org",),
    "phoenix-zoo": ("www.phoenixzoo.org",),
    "north-carolina-zoo": ("www.nczoo.org",),
}
TITLES = {
    "omaha-henry-doorly": "Omaha's Henry Doorly Zoo &amp; Aquarium Scavenger Hunt for Kids",
    "bangalore-bannerghatta": "Bannerghatta Biological Park Scavenger Hunt for Kids",
    "tampa-zoo": "ZooTampa at Lowry Park Scavenger Hunt for Kids · KidZooKit",
    "phoenix-zoo": "Phoenix Zoo Scavenger Hunt for Kids · KidZooKit",
    "north-carolina-zoo": "North Carolina Zoo Scavenger Hunt for Kids · KidZooKit",
}
BANNED = re.compile(r"\b(?:free|we|our|us)\b|no-cost", re.I)


def _venue(slug):
    return json.loads((ROOT / f"static/field-pack/data/venues/{slug}.json").read_text(encoding="utf-8"))


def _html(slug):
    return (ROOT / f"static/field-pack/{slug}/index.html").read_text(encoding="utf-8")


class Top10HonoluluPattern(unittest.TestCase):
    def test_starter_list_lead_is_visible(self):
        import generate_bdo_seo as g

        for slug in VENUES:
            with self.subTest(slug=slug):
                v = _venue(slug)
                self.assertTrue(v["tagline"].startswith("Starter list: "), v["tagline"])
                lead = g.quiet_hero_lead({}, v)
                self.assertIn(f'<p class="lead">{html.escape(lead, quote=False)}</p>', _html(slug))
                self.assertEqual(len(v["route_90m"]), 3)

    def test_every_find_is_sourced_to_the_official_site(self):
        for slug, domains in VENUES.items():
            for item in _venue(slug)["items"]:
                with self.subTest(slug=slug, item=item["id"]):
                    url = item.get("presence_url", "")
                    self.assertTrue(any(url.startswith(f"https://{d}/") for d in domains), url)
                    self.assertEqual(item.get("presence_checked"), "2026-11-30")

    def test_embedded_venue_data_matches_json(self):
        for slug in VENUES:
            with self.subTest(slug=slug):
                v = _venue(slug)
                m = re.search(r'<script type="application/json" id="venue-data">(.*?)</script>', _html(slug), re.S)
                emb = json.loads(m.group(1))
                self.assertEqual(emb["tagline"], v["tagline"])
                self.assertEqual(
                    {i["id"]: (i["one_liner"], i.get("presence_url")) for i in emb["items"]},
                    {i["id"]: (i["one_liner"], i.get("presence_url")) for i in v["items"]},
                )

    def test_titles_kept(self):
        for slug, title in TITLES.items():
            with self.subTest(slug=slug):
                page = _html(slug)
                m = re.search(r"<title>(.*?)</title>", page)
                self.assertIn(html.unescape(m.group(1)), (html.unescape(title),))

    def test_copy_rules(self):
        for slug in VENUES:
            v = _venue(slug)
            for text in [v["tagline"]] + [i["one_liner"] for i in v["items"]]:
                with self.subTest(slug=slug, text=text):
                    self.assertIsNone(BANNED.search(text))

    def test_caveats_kept(self):
        self.assertIn("pygmy hippos, not Nile", _venue("tampa-zoo")["tagline"])
        self.assertIn("Asian elephants, not African", _venue("phoenix-zoo")["tagline"])
        self.assertIn("Asian elephants and Bengal tigers", _venue("bangalore-bannerghatta")["tagline"])
        self.assertIn("no aquarium cards", _venue("omaha-henry-doorly")["tagline"])
        # nczoo.org/visit/asia: Asia opens to the public March 1, 2027.
        self.assertIn("Asia opens March 1, 2027", _venue("north-carolina-zoo")["tagline"])


if __name__ == "__main__":
    unittest.main()
