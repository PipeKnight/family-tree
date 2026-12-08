from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from recent_people import first_public_appearances, recently_added


class RecentPeopleTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "requires Git")
    def test_records_are_ranked_by_first_publication_not_edits_or_xref_renames(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / "data"
            data.mkdir()
            source = data / "public.ged"
            bookmark_file = data / "public-ids.json"

            def git(*args):
                subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)

            def commit(entries, content):
                source.write_text(content, encoding="utf-8")
                bookmark_file.write_text(json.dumps({"people": entries, "redirects": {}}), encoding="utf-8")
                git("add", "data")
                git("-c", "user.name=Tests", "-c", "user.email=tests@example.invalid", "commit", "-m", "GEDCOM")

            git("init", "--quiet")
            commit({"@A@": "p1"}, "0 @A@ INDI\n1 NAME One\n")
            commit({"@A@": "p1", "@B@": "p2"}, "0 @A@ INDI\n1 NAME Edited\n0 @B@ INDI\n")
            ids = {"@RENAMED@": "p1", "@B@": "p2", "@C@": "p3", "@D@": "p4"}
            content = "0 @RENAMED@ INDI\n0 @B@ INDI\n0 @C@ INDI\n0 @D@ INDI\n"
            commit(ids, content)
            commit(ids, content.replace("0 @B@ INDI", "0 @B@ INDI\n1 NAME Latest edit"))
            self.assertEqual(first_public_appearances(source, ids), ["p4", "p3", "p2", "p1"])

    def test_only_main_group_unmasked_people_count_towards_twelve(self):
        people = {f"p{i}": {"asChild": [], "asParent": [], "masked": False} for i in range(17)}
        people["p0"]["asParent"] = ["main"]
        people["p14"].update(asChild=["main"], masked=True)
        people["p16"]["asParent"] = ["detached"]
        families = {"main": {"partners": ["p0"], "children": [f"p{i}" for i in range(1, 15)]},
                    "detached": {"partners": ["p16"], "children": ["p15"]}}
        tree = {"people": people, "families": families, "home": "p0"}
        latest = [f"p{i}" for i in reversed(range(17))]
        self.assertEqual(recently_added(tree, latest), [f"p{i}" for i in range(13, 1, -1)])
