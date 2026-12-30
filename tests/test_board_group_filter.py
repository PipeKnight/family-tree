"""Detached group visibility is independent of the family graph."""
import os
from pathlib import Path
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
    def test_three_scopes_counts_search_and_direct_links(self):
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
            controls = {
                "main": page.get_by_role("button", name="Основное древо", exact=True),
                "surnames": page.get_by_role("button", name="+ однофамильцы", exact=True),
                "all": page.get_by_role("button", name="+ все остальные", exact=True),
            }
            counter = page.locator("#graph-count")
            nodes = page.locator("#people [data-person]")
            def visible():
                return set(nodes.evaluate_all("(els)=>els.map(e=>e.dataset.person)"))
            def active(scope):
                for key, control in controls.items():
                    self.assertEqual(control.get_attribute("aria-pressed"),
                                     str(key == scope).lower())
            def count(shown, total):
                self.assertEqual(counter.inner_text(), f"На схеме: {shown}" +
                                 (f" из {total}" if shown < total else ""))
            active("main")
            main = visible()
            expected = page.evaluate("""() => {
                const model = JSON.parse(document.getElementById("tree-data").textContent);
                const seen = new Set([model.home]), queue = [model.home];
                for (const id of queue) {
                    const p = model.people[id];
                    for (const fid of [...p.asChild, ...p.asParent]) {
                        const f = model.families[fid];
                        for (const relative of [...f.partners, ...f.children]) {
                            if (!seen.has(relative)) { seen.add(relative); queue.push(relative); }
                        }
                    }
                }
                return {main: [...seen], total: Object.keys(model.people).length};
            }""")
            self.assertEqual(main, set(expected["main"]))
            count(len(main), expected["total"])
            options = page.locator("#branch option").count()
            original_home = page.locator('#people [data-person="p0"]').get_attribute("style")
            controls["surnames"].click()
            active("surnames")
            surnames = visible()
            self.assertTrue(main < surnames)
            count(len(surnames), expected["total"])
            controls["all"].click()
            active("all")
            full = visible()
            self.assertTrue(surnames < full)
            self.assertEqual(len(full), expected["total"])
            count(len(full), len(full))
            self.assertEqual(page.locator("#branch option").count(), options)
            self.assertEqual(page.locator('#people [data-person="p0"]').get_attribute("style"), original_home)
            self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
            same = sorted(surnames - main)[0]
            other = sorted(full - surnames)[0]
            controls["main"].click()
            self.assertEqual(visible(), main)
            active("main")
            page.goto(url + "#" + same)
            page.wait_for_function("(id)=>document.querySelector('#people [aria-current=true]')?.dataset.person===id", arg=same)
            active("surnames")
            self.assertEqual(visible(), surnames)
            self.assertTrue(page.locator("#graph-details").is_visible())
            controls["all"].click()
            self.assertEqual(page.locator("#people [aria-current=true]").get_attribute("data-person"), same)
            controls["surnames"].click()
            self.assertEqual(page.locator("#people [aria-current=true]").get_attribute("data-person"), same)
            controls["main"].click()
            self.assertEqual(visible(), main)
            self.assertFalse(page.locator("#graph-details").is_visible())
            self.assertTrue(page.url.endswith("#p0"))
            page.goto(url + "#" + other)
            page.wait_for_function("(id)=>document.querySelector('#people [aria-current=true]')?.dataset.person===id", arg=other)
            active("all")
            self.assertTrue(page.locator("#graph-details").is_visible())
            controls["main"].click()
            # Searching spans all groups, even with the narrowest board scope.
            page.locator("#search-toggle").click()
            group = page.evaluate("(id)=>String(groupByPerson.get(id))", other)
            page.locator("#branch").select_option(group)
            first = page.evaluate("(group)=>ids.find(id=>String(groupByPerson.get(id))===group)", group)
            page.locator("#results button").first.click()
            active("all")
            self.assertEqual(page.locator("#people [aria-current=true]").get_attribute("data-person"), first)
            self.assertTrue(page.locator("#graph-details").is_visible())
            controls["main"].click()
            self.assertEqual(visible(), main)
            self.assertTrue(page.url.endswith("#p0"))
            browser.close()
