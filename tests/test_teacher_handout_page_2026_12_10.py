"""2026-12-10: /printables/teacher-handout/ page for the existing Teacher Handout PDFs (PDFs unchanged)."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
STATIC = ROOT / "static"
PAGE = STATIC / "printables" / "teacher-handout" / "index.html"


class TeacherHandoutPage(unittest.TestCase):
    def setUp(self):
        self.html = PAGE.read_text(encoding="utf-8")

    def test_links_existing_pdfs(self):
        for pdf in ("/printables/pdf/letter/teacher-handout.pdf", "/printables/pdf/a4/teacher-handout-a4.pdf"):
            self.assertIn(f'href="{pdf}" download', self.html)
            self.assertTrue((STATIC / pdf.lstrip("/")).is_file(), pdf)

    def test_canonical_and_scripts(self):
        self.assertIn('<link rel="canonical" href="https://kidzookit.com/printables/teacher-handout/" />', self.html)
        self.assertIn("/shell/qr-welcome.js?v=4", self.html)
        self.assertIn('data-placement="printable_sheet"', self.html)
        self.assertEqual(self.html.count("<h1>"), 1)

    def test_no_free_and_no_other_sheet_pdf(self):
        text = re.sub(r"<[^>]+>", " ", self.html)
        self.assertNotRegex(text, r"(?i)\bfree\b")
        self.assertNotIn("zoo-day-journal.pdf", self.html)

    def test_hub_links_page_and_keeps_row_text(self):
        hub = (STATIC / "printables" / "index.html").read_text(encoding="utf-8")
        self.assertIn('<a class="rowname" href="/printables/teacher-handout/">Teacher Handout</a>', hub)
        self.assertIn("Before, during, and after prompts.", hub)
        self.assertIn('href="pdf/letter/teacher-handout.pdf" download', hub)

    def test_sitemap_and_generator(self):
        sm = (STATIC / "sitemap.xml").read_text(encoding="utf-8")
        self.assertEqual(sm.count("<loc>https://kidzookit.com/printables/teacher-handout/</loc>"), 1)
        from generate_bdo_seo import collect_sitemap_extra_urls, PRINTABLE_NEWSLETTER_SLUGS
        self.assertIn("/printables/teacher-handout/", collect_sitemap_extra_urls())
        self.assertIn("teacher-handout", PRINTABLE_NEWSLETTER_SLUGS)


if __name__ == "__main__":
    unittest.main()
