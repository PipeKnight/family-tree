"""The tabs must carry the selected public ID into the full-profile view."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


@unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH for a browser regression")
class ProfileNavigationBrowserTests(unittest.TestCase):
    def test_selected_person_survives_tab_navigation(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run([sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                            str(ROOT / "data/public.ged"), str(dist / "index.html")],
                           check=True, stdout=subprocess.DEVNULL)
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            origin = "https://tree.test/"

            def serve(route):
                path = urlsplit(route.request.url).path.strip("/")
                if path in ("", "tree", "ancestors", "list", "relationship"):
                    route.fulfill(path=dist / path / "index.html", content_type="text/html")
                else:
                    route.abort()

            page.route(origin+"**", serve)
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(origin+"tree/#p44")
            name = page.locator("#detail-content h3").inner_text()
            self.assertTrue(name)
            tab = page.locator("#list-mode")
            self.assertTrue(tab.get_attribute("href").endswith("list/#p44"))
            tab.click()
            self.assertTrue(page.url.endswith("/list/#p44"))
            profile = page.locator("#profile .full-profile")
            self.assertEqual(profile.count(), 1)
            self.assertEqual(profile.get_attribute("data-person"), "p44")
            self.assertEqual(profile.locator("h2").inner_text(), name)
            self.assertTrue(profile.locator(".kin-list").is_visible())
            page.locator("#tree-mode").click()
            self.assertTrue(page.url.endswith("/tree/#p44"))
            self.assertEqual(page.locator("#detail-content h3").inner_text(), name)
            # Selecting a different person after arriving must update the link.
            page.locator("#search-toggle").click()
            page.locator("#query").fill("Наталья Евдокимовна")
            page.locator("#results button").first.click()
            chosen = urlsplit(page.url).fragment
            self.assertNotEqual(chosen, "p44")
            tab.click()
            self.assertEqual(profile.get_attribute("data-person"), chosen)
            # The direct ancestor view is also a board with a selected person.
            page.goto(origin+"ancestors/#p44")
            page.locator('.anc-card[data-depth="0"]').click()
            tab.click()
            self.assertEqual(profile.get_attribute("data-person"), "p44")
            # Direct list URL and an explicit click on the active list tab
            # still open the directory rather than inferring a person.
            tab.click()
            self.assertTrue(page.url.endswith("/list/"))
            self.assertFalse(page.locator("#list-panel").is_visible())
            self.assertTrue(page.locator("#name-index").is_visible())
            self.assertFalse(errors, errors)
            browser.close()
