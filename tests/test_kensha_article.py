"""Check the article and the links from each viewer route."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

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
