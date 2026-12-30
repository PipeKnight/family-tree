"""Profile events must be readable in each view, including the mobile drawer."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


@unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH to run the profile regression")
class MilitaryBrowserTests(unittest.TestCase):
    def test_timeline_in_person_cards(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                 str(ROOT / "data/public.ged"), str(dist / "index.html")],
                check=True, stdout=subprocess.DEVNULL,
            )
            browser = pw.chromium.launch(executable_path=CHROMIUM)
            page = browser.new_page(viewport={"width": 375, "height": 812})
            for view in ("tree", "list", "ancestors"):
                with self.subTest(view=view):
                    page.goto((dist / view / "index.html").as_uri() + "#p1222")
                    if view == "ancestors":
                        page.locator('.anc-card[data-person="p1222"]').first.press("Enter")
                    section = page.locator(".military:visible")
                    section.wait_for()
                    self.assertEqual(section.locator("li").count(), 4)
                    self.assertIn("1 июля 1943", section.inner_text())
                    self.assertIn("апрель", section.locator("li").last.inner_text())
                    self.assertTrue(section.evaluate("e => e.scrollWidth <= e.clientWidth + 1"))
                    link = section.locator("a").last
                    self.assertIn("61687050", link.get_attribute("href"))
                    link.click(trial=True)
                    section.locator("summary").click()
                    self.assertFalse(section.locator("ol").is_visible())
            browser.close()
