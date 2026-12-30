"""Real mobile touch events for the family-board camera."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


@unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH to run the mobile Chromium regression")
class BoardPinchBrowserTests(unittest.TestCase):
    def test_mobile_pinch_moves_with_its_midpoint_and_preserves_pan_and_tap(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                 str(ROOT / "data/public.ged"), str(dist / "index.html")],
                check=True, stdout=subprocess.DEVNULL,
            )
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            mobile = browser.new_context(viewport={"width": 412, "height": 840}, is_mobile=True, has_touch=True)
            page = mobile.new_page()
            cdp = mobile.new_cdp_session(page)

            def wait_for(predicate, arg=None, timeout=3000):
                # Poll from the driver. Re-evaluating a string in the page
                # with wait_for_function can violate the site's CSP.
                deadline = time.monotonic() + timeout / 1000
                while not page.evaluate(predicate, arg):
                    if time.monotonic() >= deadline:
                        self.fail(f"Timed out waiting for {predicate} with {arg}")
                    page.wait_for_timeout(16)

            def touch(event, *points, wait=True):
                event_type = "touch" + event
                sequence = page.evaluate("touchProbe.sequence") if wait else None
                cdp.send("Input.dispatchTouchEvent", {"type": event_type,
                         "touchPoints": [dict(id=i, x=x, y=y) for i, x, y in points]})
                if wait:
                    # Chromium can acknowledge the CDP command before dispatching
                    # the DOM event. Observe input delivery, not the zoom result,
                    # so a broken gesture still fails the camera assertions.
                    wait_for(
                        """({type, sequence, points}) => {
                          const e = touchProbe.events[type];
                          return e && e.sequence > sequence &&
                            (type !== "touchmove" || points.every(([id, x, y]) =>
                              e.points.some(([i, px, py]) => i === id && px === x && py === y)));
                        }""",
                        arg={"type": event_type.lower(), "sequence": sequence, "points": points},
                        timeout=3000,
                    )

            def camera():
                return page.locator("#stage").evaluate("""s => {
                  const w = document.getElementById("world"), r = w.getBoundingClientRect();
                  const z = new DOMMatrix(getComputedStyle(w).transform).a;
                  return {x:s.scrollLeft,y:s.scrollTop,l:r.left,t:r.top,z,
                          pageY:scrollY,pageZoom:visualViewport.scale};
                }""")

            def center(locator):
                box = locator.bounding_box()
                return round(box["x"] + box["width"] / 2), round(box["y"] + box["height"] / 2)

            page.goto((dist / "tree/index.html").as_uri() + "#p0")
            page.evaluate("""() => {
              window.touchProbe = {sequence: 0, events: {}};
              for (const type of ["touchstart", "touchmove", "touchend", "touchcancel"]) {
                document.addEventListener(type, e => {
                  if (!e.isTrusted) return;
                  touchProbe.events[type] = {
                    sequence: ++touchProbe.sequence,
                    points: Array.from(e.touches, p => [p.identifier, p.clientX, p.clientY]),
                  };
                }, {capture: true, passive: true});
              }
            }""")
            stage = page.locator("#stage")
            stage.evaluate('s=>s.scrollIntoView({block:"center"})')
            chip = page.locator('#people [data-person="p0"] .chip')
            details = page.locator("#graph-details")
            self.assertTrue(details.is_hidden())
            self.assertTrue(page.locator("#tree-panel .touch-hint").is_visible())
            self.assertTrue(page.locator("#tree-panel .mouse-hint").is_hidden())
            x, y = center(chip)
            start = camera()
            touch("Start", (1, x, y))
            self.assertEqual(camera(), start)
            x, y = x - 24, y - 22
            touch("Move", (1, x, y))
            after_pan = camera()
            self.assertAlmostEqual(after_pan["x"] - start["x"], 24, delta=1)
            self.assertAlmostEqual(after_pan["y"] - start["y"], 22, delta=1)
            self.assertEqual(after_pan["z"], start["z"])

            touch("Start", (1, x, y), (2, x + 52, y))
            self.assertEqual(camera(), after_pan)  # No jump when adding a finger.
            old_center = (x + 26, y)
            anchor = ((old_center[0] - after_pan["l"]) / after_pan["z"],
                      (old_center[1] - after_pan["t"]) / after_pan["z"])
            touch("Move", (1, x - 5, y - 11), (2, x + 73, y - 11))
            zoomed = camera()
            self.assertAlmostEqual(zoomed["z"], after_pan["z"] * 78 / 52, places=4)
            self.assertAlmostEqual((x + 34 - zoomed["l"]) / zoomed["z"], anchor[0], delta=1.5)
            self.assertAlmostEqual((y - 11 - zoomed["t"]) / zoomed["z"], anchor[1], delta=1.5)
            self.assertEqual(zoomed["pageY"], start["pageY"])
            self.assertEqual(zoomed["pageZoom"], 1)

            touch("End", (2, x + 73, y - 11))
            self.assertEqual(camera(), zoomed)  # No jump when returning to one finger.
            touch("Move", (1, x + 10, y - 23))
            carry = camera()
            self.assertEqual(carry["z"], zoomed["z"])
            self.assertAlmostEqual(carry["x"] - zoomed["x"], -15, delta=1)
            self.assertAlmostEqual(carry["y"] - zoomed["y"], 12, delta=1)
            touch("End")
            self.assertTrue(details.is_hidden())
            # Defend against platform click synthesis on the original card.
            chip.evaluate('n=>n.dispatchEvent(new MouseEvent("click",{bubbles:true,detail:1}))')
            self.assertTrue(details.is_hidden())

            # A canceled two-finger gesture must not leave stale pointers.
            cx, cy = center(stage)
            touch("Start", (3, cx - 25, cy), (4, cx + 25, cy))
            touch("Cancel")
            page.locator("#home").click()
            stage.evaluate('s=>s.scrollIntoView({block:"center"})')
            a, b = center(chip)
            touch("Start", (5, a, b))
            touch("End")
            details.wait_for(state="visible")
            self.assertEqual(page.locator('#people [aria-current="true"]').get_attribute("data-person"), "p0")

            # The browser can handle this gesture on the compositor. Wait for
            # actual page scrolling rather than expecting board touch events.
            page.evaluate("window.scrollTo(0,0)")
            header = page.locator("header").bounding_box()
            sx, sy = round(header["x"] + 30), round(header["y"] + header["height"] - 10)
            touch("Start", (6, sx, sy), wait=False)
            touch("Move", (6, sx, sy - 45), wait=False)
            touch("End", wait=False)
            wait_for("() => window.scrollY > 0", timeout=2500)
            browser.close()
