"""Browser regression for the tree's selected-person marker at tiny zoom."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


@unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH to run the Chromium UI regression")
class BoardSelectionBrowserTests(unittest.TestCase):
    def test_selected_ring_survives_minimum_zoom(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                 str(ROOT / "data/public.ged"), str(dist / "index.html")],
                check=True, stdout=subprocess.DEVNULL,
            )
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1400, "height": 850})
            page.goto((dist / "tree/index.html").as_uri() + "#p67")
            selected = page.locator('#people [aria-current="true"]')
            self.assertEqual(selected.count(), 1)
            self.assertEqual(selected.get_attribute("data-person"), "p67")
            marker = """(button)=> {
              const chip=button.querySelector(".chip"), ring=getComputedStyle(chip,"::before");
              const z=new DOMMatrix(getComputedStyle(document.getElementById("world")).transform).a;
              return {z, width:parseFloat(ring.borderTopWidth)*z, halo:parseFloat(ring.outlineWidth)*z,
                      color:ring.borderTopColor, haloColor:ring.outlineColor, pointer:ring.pointerEvents,
                      x:button.style.left,y:button.style.top};
            }"""
            baseline = selected.evaluate(marker)
            # Use the real zoom-out button to reach the lower clamped scale.
            page.locator("#smaller").evaluate("(b)=>{for(let i=0;i<40;i++)b.click();}")
            overview = selected.evaluate(marker)
            self.assertAlmostEqual(overview["z"], .025, places=5)
            self.assertGreaterEqual(overview["width"], 1.2)
            self.assertGreaterEqual(overview["halo"], .45)
            self.assertNotEqual(overview["color"], overview["haloColor"])
            self.assertEqual(overview["pointer"], "none")
            self.assertEqual((overview["x"], overview["y"]), (baseline["x"], baseline["y"]))
            page.locator("#home").click()
            self.assertEqual(selected.count(), 1)
            self.assertEqual(selected.get_attribute("data-person"), "p0")
            self.assertEqual(page.locator('#people [data-person="p67"] .chip')
                             .evaluate('(chip)=>getComputedStyle(chip,"::before").content'), "none")
            browser.close()
