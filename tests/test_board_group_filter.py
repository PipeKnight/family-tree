"""Detached group visibility is independent of the family graph."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHROMIUM = os.environ.get("CHROMIUM_PATH")


class BoardGroupFilterTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node required for surname matching checks")
    def test_components_use_recorded_surnames_only(self):
        template = (ROOT / "scripts/tree.html").read_text(encoding="utf-8")
        match = template[template.index("function boardGroupsWithMatchingSurnames"):
                         template.index("const matchingBoardGroups")]
        js = r"""
const assert=require("node:assert/strict");
MATCH
const people={
  home:{surnames:["Лупашин","Алёхин","Смоленский-Иванов"]},
  unnamed:{name:"Евдокия Тимофеева"},
  same:{surnames:["Родина","ЛУПАШИНА"]},
  partner:{surnames:["Родин"]},
  cascade:{surnames:["Родин"]},
  masked:{masked:true,surnames:["Лупашин"]},
  patronymic:{surnames:["Тимофеев"]},
  variant:{surnames:["Алехина"]},
  compound:{surnames:["Смоленская–Иванова"]}
};
const groups=[["home","unnamed"],["same","partner"],["cascade"],["masked"],
              ["patronymic"],["variant"],["compound"]];
assert.deepEqual([...boardGroupsWithMatchingSurnames(groups,people,0)],[0,1,5,6]);
assert.deepEqual([...boardGroupsWithMatchingSurnames(groups,people,4)],[4]);
"""
        subprocess.run(["node", "-"], input=js.replace("MATCH", match), text=True, check=True)

    @unittest.skipUnless(CHROMIUM, "Set CHROMIUM_PATH for a browser regression")
    def test_toggle_counts_and_preserves_direct_links(self):
        from playwright.sync_api import sync_playwright

        with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
            dist = Path(tmp)
            subprocess.run(
                [sys.executable, str(ROOT / "scripts/render.py"), "--public", "--site",
                 str(ROOT / "data/public.ged"), str(dist / "index.html")],
                check=True, stdout=subprocess.DEVNULL,
            )
            browser = pw.chromium.launch(executable_path=CHROMIUM, args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 390, "height": 844})
            url = (dist / "tree/index.html").as_uri()
            page.goto(url)
            toggle = page.get_by_role("checkbox", name="Показать все отдельные группы")
            counter = page.locator("#graph-count")
            nodes = page.locator("#people [data-person]")
            self.assertFalse(toggle.is_checked())
            shown = nodes.evaluate_all("(els)=>els.map(e=>e.dataset.person)")
            options = page.locator("#branch option").count()
            self.assertGreater(len(shown), 0)
            self.assertEqual(int(re.search(r": (\d+)", counter.inner_text())[1]), len(shown))
            original_home = page.locator('#people [data-person="p0"]').get_attribute("style")
            toggle.check()
            full = nodes.evaluate_all("(els)=>els.map(e=>e.dataset.person)")
            self.assertGreater(len(full), len(shown))
            self.assertEqual(counter.inner_text(), f"На схеме: {len(full)}")
            self.assertEqual(page.locator("#branch option").count(), options)
            self.assertEqual(page.locator('#people [data-person="p0"]').get_attribute("style"), original_home)
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
            hidden = next(p for p in full if p not in set(shown))
            toggle.uncheck()
            self.assertEqual(nodes.count(), len(shown))
            self.assertEqual(counter.inner_text(), f"На схеме: {len(shown)} из {len(full)}")
            page.goto(url + "#" + hidden)
            page.wait_for_function("(id)=>document.querySelector('#people [aria-current=true]')?.dataset.person===id", arg=hidden)
            self.assertTrue(toggle.is_checked())
            self.assertTrue(page.locator("#graph-details").is_visible())
            toggle.uncheck()
            self.assertEqual(nodes.count(), len(shown))
            self.assertFalse(page.locator("#graph-details").is_visible())
            self.assertTrue(page.url.endswith("#p0"))
            browser.close()
