"""Regression tests for the mobile navigation and shared person card."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


@unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH for a browser regression")
class MobileLayoutBrowserTests(unittest.TestCase):
    def test_mobile_controls_and_scrollable_person_card(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run([sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                            str(ROOT / "data/public.ged"), str(dist / "index.html")],
                           check=True, stdout=subprocess.DEVNULL)
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 390, "height": 844},
                                    is_mobile=True, has_touch=True)
            url = (dist / "tree/index.html").as_uri()
            page.goto(url)
            for width in (320, 360, 390, 430, 451, 480, 680):
                with self.subTest(width=width):
                    page.set_viewport_size({"width": width, "height": 844})
                    self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    for group in (".toolset", ".group-scope", "#tree-panel .graph-tools"):
                        layout = page.locator(group).evaluate("""g=>({
                            width:g.clientWidth, scroll:g.scrollWidth,
                            tops:[...g.children].map(c=>c.getBoundingClientRect().top),
                            clipped:[...g.children].some(c=>c.scrollWidth>c.clientWidth+1),
                            heights:[...g.querySelectorAll('button,a')].map(c=>c.clientHeight)
                        })""")
                        # Output (zoom percentage) is shorter than the buttons and centered.
                        if group.endswith(".graph-tools"):
                            layout["tops"] = page.locator(group+" button").evaluate_all(
                                "els=>els.map(c=>c.getBoundingClientRect().top)")
                        self.assertLessEqual(max(layout["tops"])-min(layout["tops"]), 1)
                        self.assertLessEqual(layout["scroll"], layout["width"]+1)
                        self.assertFalse(layout["clipped"])
                        self.assertTrue(all(h >= 42 for h in layout["heights"]))
            page.set_viewport_size({"width": 390, "height": 844})
            self.assertEqual(page.get_by_role("link", name="Прямые предки", exact=True).inner_text(), "Предки")
            self.assertEqual(page.get_by_role("button", name="Основное древо", exact=True).inner_text(), "Основное")
            # Select an actual historical card with substantial family information.
            page.goto(url + "#p181")
            detail = page.locator("#graph-details")
            self.assertTrue(detail.is_visible())
            page.locator("#stage").scroll_into_view_if_needed()
            card = detail.evaluate("""a=>({height:a.clientHeight,stage:a.parentElement.clientHeight,
                scroll:a.scrollHeight,font:parseFloat(getComputedStyle(a.querySelector('#detail-content p')).fontSize)})""")
            self.assertGreater(card["height"], card["stage"]*.8)
            self.assertGreater(card["scroll"], card["height"])
            self.assertGreaterEqual(card["font"], 16)
            detail.evaluate("a=>a.scrollTop=a.scrollHeight")
            self.assertGreater(detail.evaluate("a=>a.scrollTop"), 0)
            # Close button stays inside the visible card when scrolled to relatives.
            close = page.locator("#close-details")
            self.assertTrue(close.evaluate("""b=>{
                const r=b.getBoundingClientRect(),a=b.closest('aside').getBoundingClientRect();
                return r.top>=a.top && r.bottom<=a.bottom;
            }"""))
            close.click()
            self.assertFalse(detail.is_visible())
            # The same detail panel is reused in the ancestor view.
            page.goto((dist / "ancestors/index.html").as_uri() + "#p181")
            page.locator('.anc-card[data-depth="0"]').click()
            self.assertTrue(detail.is_visible())
            self.assertEqual(detail.evaluate("el=>el.parentElement.id"), "anc-shell")
            self.assertGreater(detail.evaluate("a=>a.clientHeight/a.parentElement.clientHeight"), .8)
            close.click()
            self.assertFalse(detail.is_visible())
            # Desktop retains full labels and its side panel.
            page.set_viewport_size({"width": 1280, "height": 900})
            page.goto(url + "#p181")
            self.assertEqual(page.get_by_role("link", name="Прямые предки", exact=True).inner_text(), "Прямые предки")
            self.assertEqual(page.get_by_role("button", name="Основное древо", exact=True).inner_text(), "Основное древо")
            self.assertLessEqual(detail.evaluate("a=>a.clientWidth/a.parentElement.clientWidth"), .45)
            browser.close()
