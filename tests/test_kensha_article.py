"""Check the article and the links from each viewer route."""
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render_kensha_article.py"


class Markup(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.tags = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class KenshaArticleTests(unittest.TestCase):
    def test_viewer_footer_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            cli = [sys.executable, str(ROOT / "scripts" / "render.py"), "--public"]
            ged = str(ROOT / "data" / "public.ged")
            subprocess.run(cli + ["--site", ged, str(out / "index.html")], check=True)
            subprocess.run(cli + [ged, str(out / "offline.html")], check=True)
            expected = {
                "index.html": "kensha/",
                "tree/index.html": "../kensha/",
                "list/index.html": "../kensha/",
                "relationship/index.html": "../kensha/",
                "offline.html": "https://pipeknight.github.io/family-tree/kensha/",
            }
            for route, href in expected.items():
                with self.subTest(route=route):
                    tags = Markup(out / route).tags
                    (footer,) = [i for i, (tag, _) in enumerate(tags) if tag == "footer"]
                    self.assertEqual(tags[footer + 1][1]["href"], "https://github.com/PipeKnight/family-tree")
                    self.assertEqual(tags[footer + 2], ("a", {"id": "kensha-research", "href": href}))
                    self.assertEqual(sum(a.get("id") == "kensha-research" for _, a in tags), 1)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc required to build the article")
    def test_markdown_and_reviewed_image_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(SCRIPT), tmp], check=True)
            route = Path(tmp) / "kensha"
            tags = Markup(route / "index.html").tags
            names = [name for name, a in tags]
            self.assertEqual(names.count("h1"), 1)
            self.assertNotIn("script", names)
            for tag in ("table", "strong", "ol", "nav"):
                self.assertIn(tag, names)
            map_name = "bazarnaya-kensha-mikhailovskie-vyselki.png"
            research = ROOT / "research"
            assets = {
                "1911-ethnography.png": research / "penza-kensha-data",
                "population.png": research / "penza-kensha-data",
                "revision-households.png": research / "penza-kensha-data",
                "kensha-1897-1900.png": research / "penza-surnames",
                "kensha-1917.png": research / "penza-surnames",
                "chernozerye-1917.png": research / "penza-surnames",
                map_name: ROOT / "media" / "maps",
            }
            images = [a for name, a in tags if name == "img"]
            self.assertEqual(sorted(a["src"] for a in images), [f"assets/{name}" for name in sorted(assets)])
            self.assertTrue(all(a.get("alt") for a in images))
            for name, source_dir in assets.items():
                self.assertEqual((route / "assets" / name).read_bytes(), (source_dir / name).read_bytes())
            links = {a["href"] for name, a in tags if name == "a"}
            self.assertIn("../tree/", links)
            self.assertIn("familii-1917/", links)
            self.assertIn("#почему-в-1897-году-получилось-1-574-жителя", links)
            self.assertNotIn("https://pipeknight.github.io/family-tree/kensha/", links)
            canonical = "https://pipeknight.github.io/family-tree/kensha/"
            self.assertEqual([a["href"] for name, a in tags if name == "link" and a.get("rel") == "canonical"],
                             [canonical])
            self.assertTrue(any(a.get("name") == "description" for name, a in tags if name == "meta"))
            self.assertIn(("meta", {"property": "og:url", "content": canonical}), tags)
            self.assertTrue(any(a.get("itemtype") == "https://schema.org/Article"
                                for name, a in tags if name == "article"))
            self.assertIn(f"assets/{map_name}", links)
            (bibliography,) = [i for i, (name, a) in enumerate(tags)
                               if name == "h2" and a.get("id") == "источники-и-материалы-подсчёта"]
            source_prefix = "источник-"
            source_ids = [a["id"] for name, a in tags[bibliography:]
                          if name == "h3" and a.get("id", "").startswith(source_prefix)]
            self.assertTrue(source_ids)
            # Keep citation numbers stable when a source moves to the research notes.
            numbers = [int(source_id.removeprefix(source_prefix)) for source_id in source_ids]
            self.assertEqual(numbers, sorted(set(numbers)))
            body_links = {a["href"] for name, a in tags[:bibliography] if name == "a"}
            citations = {href[1:] for href in body_links if href.startswith(f"#{source_prefix}")}
            self.assertEqual(citations, set(source_ids))
            headings = {a.get("id") for name, a in tags if name in ("h2", "h3")}
            self.assertIn("русские-мордва-эрзя-и-мокша-в-источниках", headings)
            self.assertNotIn("происхождение-лупашиных", headings)
            project_url = "https://github.com/PipeKnight/family-tree/"
            self.assertFalse([href for href in body_links if href.startswith(("http://", "https://"))
                              and not href.startswith(project_url)])
            self.assertIn("#выводы", links)
            self.assertIn("https://github.com/PipeKnight/family-tree/blob/main/requests/penza-1868-safron-baptism.md",
                          links)
            self.assertIn("https://github.com/PipeKnight/family-tree/blob/main/research/penza-kensha-data/population.txt",
                          links)
            for filename in ("1917-counts.txt", "chernozerye-1917-index.txt", "kensha-1897-1900.tsv"):
                self.assertIn(f"{project_url}blob/main/research/penza-surnames/{filename}", links)

    @unittest.skipUnless(shutil.which("pandoc"), "pandoc required to build the article")
    def test_surname_page_and_sitemap(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            subprocess.run([sys.executable, str(SCRIPT), tmp], check=True)
            index = out / "kensha" / "familii-1917" / "index.html"
            article_url = "https://pipeknight.github.io/family-tree/kensha/"
            index_url = f"{article_url}familii-1917/"
            tags = Markup(index).tags
            self.assertEqual(sum(name == "h1" for name, _ in tags), 1)
            self.assertFalse(any(name == "script" for name, _ in tags))
            self.assertIn(("link", {"rel": "canonical", "href": index_url}), tags)
            ids = [a["id"] for _, a in tags if "id" in a]
            self.assertEqual(len(ids), len(set(ids)))
            rows = {a["id"] for name, a in tags if name == "tr" and "id" in a}
            expected = {
                "фамилия-" + line.split()[0].casefold()
                for line in (ROOT / "research" / "penza-kensha-data" / "1917-index.txt")
                .read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.startswith(("#", "—"))
            }
            self.assertEqual(rows, expected)
            self.assertEqual(len(rows), 211)
            self.assertTrue({"фамилия-абрамов", "фамилия-юрихин",
                             "фамилия-лупашин", "фамилия-колчев", "фамилия-савенков"} <= rows)
            self.assertLessEqual({a["href"][1:] for name, a in tags
                                  if name == "a" and a["href"].startswith("#")}, set(ids))
            body = index.read_text(encoding="utf-8")
            self.assertIn("д. 2621 — 25, д. 2622 — 516, д. 2624 — 1", body)
            self.assertIn("211 групп фамилий", body)
            self.assertIn("в 541 именных карточках с фамилией, всего 542 карточки", body)
            self.assertIn("001792–001798", body)
            link_matches = re.findall(
                r'<a href="https://ais\.arhivpnz\.ru/Pages/ThemeCatalog/'
                r'ThemeCatalog\.aspx\?NodeId=([0-9]+)&amp;NodeType=9">([0-9]{6})</a>',
                body,
            )
            pairs = {(position, node) for node, position in link_matches}
            self.assertEqual(len(pairs), 542)
            self.assertEqual(len({position for position, _ in pairs}), 542)
            self.assertEqual(len({node for _, node in pairs}), 542)
            self.assertEqual(Counter(position for _, position in link_matches),
                             {position: 2 if 1792 <= int(position) <= 1798 else 1
                              for position, _ in pairs})
            self.assertTrue({("001550", "167082"), ("001603", "167078"),
                             ("001792", "166799"), ("001793", "166801"),
                             ("001794", "166817"), ("001795", "166816"),
                             ("001796", "166790"), ("001797", "166808"),
                             ("001798", "166812"), ("002216", "167532")} <= pairs)
            self.assertIn("Лупашин / Лупашина", body)
            self.assertIn("учтён в другом дворе", body)
            sitemap = ET.parse(out / "sitemap.xml").getroot()
            self.assertEqual(sitemap.tag, "{http://www.sitemaps.org/schemas/sitemap/0.9}urlset")
            self.assertEqual([node.text for node in sitemap.findall(".//{*}loc")],
                             [article_url, index_url,
                              "https://pipeknight.github.io/family-tree/chernozerye/familii-1917/"])

            cherno = out / "chernozerye" / "familii-1917" / "index.html"
            ctags = Markup(cherno).tags
            curl = "https://pipeknight.github.io/family-tree/chernozerye/familii-1917/"
            self.assertIn(("link", {"rel": "canonical", "href": curl}), ctags)
            self.assertFalse(any(name == "script" for name, _ in ctags))
            cids = [a["id"] for _, a in ctags if "id" in a]
            self.assertEqual(len(cids), len(set(cids)))
            self.assertEqual(sum(name == "tr" and "id" in a for name, a in ctags), 180)
            self.assertLessEqual({a["href"][1:] for name, a in ctags
                                  if name == "a" and a["href"].startswith("#")}, set(cids))
            article_tags = Markup(out / "kensha" / "index.html").tags
            self.assertTrue(any(a.get("href") == "../chernozerye/familii-1917/"
                                for _, a in article_tags))
            self.assertTrue(any(a.get("href") == "../../chernozerye/familii-1917/"
                                for _, a in tags))
            self.assertIn("чернозерье-поляны", {a.get("id") for _, a in article_tags})
            cards = [a["href"] for name, a in ctags if name == "a" and "ThemeCatalog.aspx" in a["href"]]
            self.assertEqual(len(cards), len(set(cards)))
            self.assertEqual(len(cards), 485)
            cherno_body = cherno.read_text(encoding="utf-8")
            self.assertIn("180 групп фамилий в 485 карточках", cherno_body)
            self.assertIn('д. 3689: <a href="https://ais.arhivpnz.ru/Pages/ThemeCatalog/'
                          'ThemeCatalog.aspx?NodeId=262564&amp;NodeType=9"' , cherno_body)
            self.assertIn("Бирюков / Бирюкова", cherno_body)
            self.assertIn("Фёдор Сергеевич Лупашин", cherno_body)
