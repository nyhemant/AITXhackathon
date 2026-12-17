"""2026-12-17 (search visibility): /printables/ hub JSON-LD lists its 4 sheet pages as an ItemList."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "static"


class PrintablesHubItemList(unittest.TestCase):
    def test_printables_hub_itemlist(self):
        s = (STATIC / "printables" / "index.html").read_text(encoding="utf-8")
        blocks = [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S)]
        page = [b for b in blocks if b.get("@type") == "CollectionPage"][0]
        self.assertEqual(page["url"], "https://kidzookit.com/printables/")
        self.assertEqual(page["mainEntity"]["@type"], "ItemList")
        items = page["mainEntity"]["itemListElement"]
        self.assertEqual([i["position"] for i in items], [1, 2, 3, 4])
        for i in items:
            path = i["url"].replace("https://kidzookit.com", "")
            self.assertTrue((STATIC / path.strip("/") / "index.html").exists(), path)
            self.assertIn(f'href="{path}"', s)
        self.assertNotIn("Free", json.dumps(page))


if __name__ == "__main__":
    unittest.main()
