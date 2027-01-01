from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render.py"
FIXTURE = ROOT / "data" / "example.ged"
sys.path.insert(0, str(SCRIPT.parent))
spec = importlib.util.spec_from_file_location("tree_renderer", SCRIPT)
renderer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = renderer
spec.loader.exec_module(renderer)


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.example = FIXTURE.read_text(encoding="utf-8")

    def build(self, source=None, public=True):
        return renderer.build_data(renderer.parse(source or self.example), public)

    def test_military_events_only_publish_reviewed_fields(self):
        events = """1 EVEN
2 TYPE Пропал без вести
2 _MILITARY Y
2 _PUBLIC_DETAIL Даты расходятся.
2 SOUR @DOC@
3 PAGE PRIVATE_PAGE
2 NOTE PRIVATE_NOTE
1 EVEN
2 TYPE Медаль
2 DATE 20 FEB 1916
2 _MILITARY Y
2 _STATUS HYPOTHESIS
2 SOUR @DOC@
1 EVEN
2 TYPE Призыв
2 DATE 3 JAN 1916
2 PLAC Баку
2 _MILITARY Y
2 SOUR @DOC@
1 OCCU Рядовой
2 _MILITARY Y
2 SOUR @DOC@
1 EVEN
2 TYPE PRIVATE_CIVIL
2 SOUR @DOC@
1 EVEN
2 TYPE PRIVATE_EVENT
2 _MILITARY Y
2 RESN privacy
2 SOUR @DOC@
"""
        url = "https://obd-memorial.ru/html/info.htm?id=1234"
        src = self.example.replace("1 _PUBLIC Y", events + "1 _PUBLIC Y", 1)
        src = src.replace("0 TRLR", f"0 @DOC@ SOUR\n1 TITL PRIVATE_TITLE\n1 NOTE {url}\n0 TRLR")
        p = self.build(src)["people"]["p1"]
        rows = p.pop("militaryEvents")
        self.assertEqual(p, self.build()["people"]["p1"])
        self.assertEqual([r["title"] for r in rows], ["Призыв", "Медаль", "Пропал без вести", "Рядовой"])
        self.assertEqual(rows[0], {"title": "Призыв", "date": "3 JAN 1916", "place": "Баку", "source": url})
        self.assertEqual(rows[1]["status"], "hypothesis")
        self.assertEqual(rows[2]["detail"], "Даты расходятся.")
        self.assertNotIn("PRIVATE", json.dumps(rows))
        mpvo = "https://vov.mos.ru/collections/moscow-defense/local-air-defense-soldiers/ломанов-сергей-ефимович_c0470"
        self.assertEqual(self.build(src.replace(url, mpvo))["people"]["p1"]["militaryEvents"][0]["source"], mpvo)
        for unsafe in (mpvo + "?PRIVATE", mpvo + "#PRIVATE", mpvo.replace("ru/", "ru.example/"),
                       mpvo.replace("ломанов", "../ломанов"), "https://vov.mos.ru/media/filer_public/file.jpg"):
            self.assertNotIn("source", self.build(src.replace(url, unsafe))["people"]["p1"]["militaryEvents"][0])
        memory_book = "https://yakovlbibl.ru/vspomnim-vsex-poimenno/"
        self.assertEqual(self.build(src.replace(url, memory_book))["people"]["p1"]["militaryEvents"][0]["source"],
                         memory_book)
        for unsafe in (memory_book+"?q=PRIVATE", memory_book+"PRIVATE", "https://poisk.re/person/nominal/123?name=PRIVATE",
                       "https://elib.tomsk.ru/elib/data/2026/2026-4141-web/PRIVATE.jpg"):
            self.assertNotIn("source", self.build(src.replace(url, unsafe))["people"]["p1"]["militaryEvents"][0])
        for unsafe in ("javascript:alert(1)", url+"#PRIVATE", url+" PRIVATE", url+"\n2 RESN privacy"):
            self.assertNotIn("source", self.build(src.replace(url, unsafe))["people"]["p1"]["militaryEvents"][0])
        for bad in (src.replace("1 TITL", "1 RESN privacy\n1 TITL"),
                    src.replace("2 SOUR @DOC@", "2 SOUR @MISSING@"),
                    src.replace("2 DATE 3 JAN", "2 DATE 1915\n2 DATE 3 JAN"),
                    src.replace("2 PLAC Баку", "2 PLAC Баку\n3 NOTE PRIVATE")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_nemykin_repression_records_do_not_identify_lyudmilas_father(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        tree = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)
        people = tree["people"]
        for pid in ("p3399", "p3400", "p3401"):
            self.assertEqual(people[pid]["status"], "confirmed")
            self.assertEqual(people[pid]["death"]["date"], "18 NOV 1937")
        self.assertEqual(people["p3401"]["birth"]["date"], "1902")
        self.assertEqual(people["p32"]["death"]["date"], "")
        group = {f"p{i}" for i in range(3399, 3409)}
        families = [f for f in tree["families"].values()
                    if group.intersection(f["partners"] + f["children"])]
        self.assertCountEqual(
            [(f["partners"], f["children"], f["status"]) for f in families],
            [([], ["p3399", "p3400"], "hypothesis"),
             (["p3400"], ["p3401"], "hypothesis"),
             ([], ["p3402", "p3403", "p3404"], "hypothesis"),
             (["p3405", "p3406"], ["p3407"], "hypothesis")])
        self.assertEqual(people["p3407"]["name"], "Параскева")
        self.assertEqual(people["p3407"]["birth"]["place"], "")

    def test_upper_tagil_1924_births_and_namesakes(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        tree = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)
        people = tree["people"]
        veteran = people["p3015"]
        self.assertEqual(veteran["birth"]["date"], "3 NOV 1924")
        self.assertEqual(veteran["death"]["date"], "17 DEC 1998")
        self.assertEqual(veteran["militaryEvents"][0]["source"],
                         "https://poisk.re/awards/anniversaries/1513115078")
        self.assertIn({"id": "p1916", "kind": "IDENTITY"}, people["p3013"]["researchLinks"])
        family = next(f for f in tree["families"].values() if "p3015" in f["children"])
        self.assertEqual(set(family["partners"]), {"p3013", "p3014"})
        self.assertEqual(family["status"], "confirmed")
        for i in range(3018, 3034, 3):
            self.assertEqual(people[f"p{i}"]["birth"], {"date": "1924", "place": ""})
        self.assertEqual(people["p3043"]["name"], "Имя неизвестно")
        self.assertEqual(people["p3045"]["name"], "Александр")
        self.assertEqual(people["p3027"]["name"], people["p3033"]["name"])
        self.assertEqual(people["p3033"]["nameEvidence"], "hypothesis")
        self.assertFalse(any({"p3027", "p3033"} <= set(f["children"]) for f in tree["families"].values()))
        for i in range(3065, 3129, 3):
            self.assertEqual(people[f"p{i}"]["birth"], {"date": "1924", "place": ""})
        self.assertEqual(people["p3047"]["birth"]["date"], "3 MAR 1890")
        brothers = next(f for f in tree["families"].values() if "p3047" in f["children"])
        self.assertIn(bookmarks["people"]["@I6749@"], brothers["children"])
        self.assertEqual(people["p3077"]["name"], "Геннадий Иванович Глинских")
        self.assertNotIn("p3077", family["children"])
        self.assertEqual(people["p3077"]["nameEvidence"], "hypothesis")
        for i in (3138, 3141, 3144, 3148, 3152):
            self.assertEqual(people[f"p{i}"]["birth"], {"date": "1924", "place": ""})
        self.assertEqual(people["p3138"]["name"], people["p3141"]["name"])
        polyakov = next(f for f in tree["families"].values() if "p3141" in f["children"])
        self.assertEqual(set(polyakov["partners"]), {"p3139", "p3140"})
        self.assertFalse(any("p3138" in f["children"] for f in tree["families"].values()))
        polevskoy = next(f for f in tree["families"].values() if "p3131" in f["children"])
        self.assertEqual(polevskoy["partners"], ["p3130"])
        self.assertEqual(polevskoy["status"], "confirmed")
        twin = next(f for f in tree["families"].values() if "p3172" in f["children"])
        self.assertEqual(set(twin["children"]), {"p3172", "p3173"})
        self.assertEqual(people["p3172"]["death"]["date"], "18 JUL 1889")
        self.assertEqual(people[bookmarks["people"]["@I7028@"]]["death"]["date"], "8 APR 1889")
        self.assertEqual(people["p3154"]["birth"]["date"], "11 JAN 1889")
        siblings = next(f for f in tree["families"].values() if "p3154" in f["children"])
        self.assertIn("p2101", siblings["children"])
        self.assertNotIn("p1916", siblings["children"])
        self.assertIn({"id": "p1916", "kind": "IDENTITY"}, people["p3154"]["researchLinks"])
        by_id = bookmarks["people"]
        merinov = next(f for f in tree["families"].values() if by_id["@I7737@"] in f["children"])
        self.assertTrue(merinov["marriageRecorded"])
        self.assertEqual(set(merinov["children"]), {by_id["@I7737@"], by_id["@I6749@"]})
        for child, parent in [("@I6747@", "p3183"), ("@I6748@", "p3184")]:
            origin = next(f for f in tree["families"].values() if by_id[child] in f["children"])
            self.assertEqual(origin["partners"], [parent])
            self.assertEqual(origin["status"], "confirmed")
        self.assertNotEqual(by_id["@I113@"], "p3183")
        self.assertEqual(people["p3225"]["death"]["date"], "15 JAN 1891")
        self.assertIn({"id": by_id["@I7015@"], "kind": "IDENTITY"}, people["p3186"]["researchLinks"])
        self.assertIn({"id": by_id["@I6788@"], "kind": "IDENTITY"}, people["p3191"]["researchLinks"])
        for invalid in ("1923", "4 JAN 1924"):
            head, rest = raw.split("0 @I7708@ INDI", 1)
            changed = head + "0 @I7708@ INDI" + rest.replace("2 DATE 1924", "2 DATE " + invalid, 1)
            with self.assertRaisesRegex(ValueError, "individually approved facts"):
                renderer.build_data(renderer.parse(changed), public=True, bookmarks=bookmarks)

    def test_military_cards_preserve_disagreements_and_masking(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        people = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)["people"]
        for person in people.values():
            if person["masked"]:
                self.assertNotIn("militaryEvents", person)
        reserve, = people["p4500"]["militaryEvents"]
        self.assertEqual(reserve["date"], "15 JUL 1900")
        self.assertIn("Запасный рядовой", reserve["title"])
        scan = "https://ya.ru/archive/catalog/f45f9f4d-fc24-4f93-973f-92a651e69355/129"
        self.assertEqual(reserve["source"], scan)
        self.assertIsNone(renderer.MILITARY_RECORD.fullmatch(scan + "?extra=1"))
        self.assertEqual(people["p4501"]["maidenNames"], ["Параскева Дмитриева Пронина"])
        nikita = people["p3393"]
        self.assertIn("Никита Павлович Неустроев", nikita["name"])
        capture, camp = nikita["militaryEvents"]
        self.assertEqual((capture["date"], capture["place"]), ("14 MAY 1916", "Луцк"))
        self.assertEqual(camp["date"], "26 JUN 1916")
        self.assertIn("Визельбург", camp["place"])
        self.assertTrue(capture["source"].endswith("/chelovek_plen30196431/"))
        self.assertIn({"id": "p3370", "kind": "KINSHIP"}, nikita["researchLinks"])
        prisoner = people["p3398"]
        self.assertEqual(prisoner["militaryEvents"][0]["date"], "MAY 1915")
        self.assertEqual(people["p2032"]["militaryEvents"][0]["date"], "1916")
        grigoriy = people["p2040"]
        self.assertEqual([e["date"] for e in grigoriy["militaryEvents"]], ["27 SEP 1942", "19 DEC 1942", "MAY 1943"])
        self.assertEqual(grigoriy["militaryEvents"][0]["source"], "https://poisk.re/person/nominal/8776100")
        self.assertEqual(grigoriy["militaryEvents"][2]["source"], "https://elib.tomsk.ru/elib/data/2026/2026-4141-web/10168.jpg")
        self.assertFalse(grigoriy.get("deathRecorded", False))
        self.assertEqual(people["p2041"]["militaryEvents"][0]["source"], "https://obd-memorial.ru/html/info.htm?id=51985756")
        for left, right in (("p3848", "p2032"), ("p2033", "p2034")):
            for x, y in ((left, right), (right, left)):
                self.assertIn({"id": y, "kind": "IDENTITY"}, people[x]["researchLinks"])
        self.assertIn({"id": "p3397", "kind": "IDENTITY"}, prisoner["researchLinks"])
        for pid in ("p3393", "p3397", "p3398"):
            self.assertFalse(people[pid].get("deathRecorded", False))
        gavriil = people["p1222"]
        entries = gavriil["militaryEvents"]
        self.assertEqual([e["date"] for e in entries], ["1 JUL 1943", "16 OCT 1943", "24 JAN 1944", ""])
        self.assertIn("345-й", entries[2]["title"])
        self.assertIn("апрель", entries[-1]["detail"])
        self.assertEqual(gavriil["death"]["date"], "")
        self.assertEqual(people["p40"]["militaryEvents"][0]["date"], "29 AUG 1941")
        sergey = people["p8"]["militaryEvents"]
        self.assertEqual([e["date"] for e in sergey], [
            "8 JUL 1941", "12 JAN 1942", "16 MAR 1942", "19 MAR 1942",
            "1 NOV 1942", "2 NOV 1942", "4 NOV 1942", "",
        ])
        self.assertIn("322", sergey[0]["title"])
        self.assertTrue(sergey[0]["source"].endswith("ломанов-сергей-ефимович_c0470"))
        self.assertEqual(sergey[1]["source"], sergey[0]["source"])
        for event, destination, record in ((sergey[3], "Сталиногорскую ГРЭС", "19861096"),
                                           (sergey[6], "20-ю отдельную стрелковую бригаду", "19671936")):
            self.assertIn(destination, event["title"])
            self.assertIn("Направление", event["title"])
            self.assertTrue(event["source"].endswith("vpp" + record + "/"))
        self.assertIn("пропал", sergey[-1]["detail"].lower())
        self.assertEqual(people["p8"]["death"]["date"], "")
        egor = people[bookmarks["people"]["@H06@"]]
        self.assertEqual([e["date"] for e in egor["militaryEvents"]], ["4 DEC 1943", "FEB 1944"])
        self.assertEqual(egor["death"]["date"], "")
        self.assertIn("205 зенад", people["p992"]["militaryEvents"][-1]["title"])
        self.assertIn("1385719", people[bookmarks["people"]["@I152@"]]["militaryEvents"][0]["source"])

        self.assertIn("Молчанов", people["p1225"]["name"])
        for pid in ("p1225", "p1226", "p1227", "p1228"):
            self.assertFalse(people[pid].get("militaryEvents"))
        self.assertIn("Алексей Филиппович Немыкин", people["p3354"]["name"])
        self.assertIn("Борис Иванович Немыкин", people["p3356"]["name"])
        for pid, date, card, missing, source in [
            ("p3354", "23 JUN 1940", "nemykin_AL_FIL-4351", "8 AUG 1941", "1135958"),
            ("p3356", "2 JUL 1941", "nemykin_BOR_IV-4352", "26 OCT 1941", "50903772"),
            ("p2373", "1941", "nemykin_IV_EG-4354", "SEP 1941", None),
        ]:
            draft, loss = people[pid]["militaryEvents"]
            url = f"https://suzun-spr.ru/residents/{card}/"
            self.assertEqual((draft["date"], draft["source"]), (date, url))
            self.assertEqual(loss["date"], missing)
            self.assertEqual(loss["source"], f"https://obd-memorial.ru/html/info.htm?id={source}" if source else url)
            self.assertEqual(people[pid]["birth"]["place"], "Мышланка")
        for pid in ("p3354", "p3356", "p2373", "p3228"):
            self.assertFalse(people[pid].get("deathRecorded"))
            self.assertEqual(people[pid]["death"]["date"], "")
        for event in people["p3228"]["militaryEvents"]:
            self.assertEqual(event["source"], "https://obd-memorial.ru/html/info.htm?id=72030750")
        draft, service = people["p3228"]["militaryEvents"]
        self.assertEqual(draft["date"], "4 SEP 1939")
        self.assertEqual((service["place"], service["date"]), ("Владивосток", ""))
        self.assertIn("отделения связи", service["title"])
        self.assertIn("с дороги", service["detail"])
        capture = people["p3898"]["militaryEvents"][1]
        self.assertEqual((capture["place"], capture["date"]), ("Житомир", "15 NOV 1943"))
        self.assertIn("300571623", capture["source"])
        boris = people["p3356"]["militaryEvents"][1]
        self.assertEqual(boris["date"], "26 OCT 1941")
        self.assertIn("12 января 1942", boris["detail"])
        self.assertIn("Жихарево", boris["place"])
        self.assertFalse(people["p3356"].get("deathRecorded", False))
        mikhail = people["p3363"]
        self.assertEqual(mikhail["name"], "Михаил Филиппович Немыкин")
        events = {e["date"]: e for e in mikhail["militaryEvents"]}
        for day, record, tab in (
            ("1936", 1274507234, "Card"),
            ("25 JUN 1941", 29637764, "Award"),
            ("29 AUG 1943", 21136092, "Award"),
            ("20 MAY 1945", 29637764, "Award"),
            ("6 APR 1985", 1512830741, "Ubil"),
        ):
            url = f"https://podvignaroda.ru/?#id={record}&tab=navDetailMan{tab}"
            self.assertEqual(events[day]["source"], url)
            for bad in (url + "&extra=1", url + "Other", url.replace(".ru/", ".ru.example/")):
                self.assertIsNone(renderer.MILITARY_RECORD.fullmatch(bad))
        self.assertIn("22856050", events["4 AUG 1944"]["source"])
        self.assertIn("Раменского", events["4 AUG 1944"]["title"])
        self.assertNotIn("29 AUG 1943", [e["date"] for e in people["p3354"]["militaryEvents"]])
        ivan = people["p2042"]
        self.assertEqual(ivan["birth"], {"date": "1917", "place": "Авдеевка"})
        self.assertEqual([e["source"] for e in ivan["militaryEvents"]], [
            "https://poisk.re/awards/cards/1274506905",
            "https://poisk.re/awards/anniversaries/1512830657",
        ])
        self.assertEqual(people["p3247"]["militaryEvents"][0]["date"], "29 MAR 1944")
        self.assertEqual(people["p3264"]["militaryEvents"][0]["date"], "SEP 1940")
        fyodor = people["p3254"]
        self.assertEqual(fyodor["birth"]["date"], "AUG 1910")
        self.assertEqual(fyodor["death"]["date"], "4 JAN 1942")
        self.assertEqual(fyodor["death"]["place"], "")
        self.assertEqual([e["date"] for e in fyodor["militaryEvents"]], ["15 AUG 1941", "3 OCT 1941"])
        self.assertIn("91661972", fyodor["militaryEvents"][1]["source"])
        self.assertEqual(people["p3237"]["militaryEvents"][1]["date"], "SEP 1945")
        nosyrev, = people["p3268"]["militaryEvents"]
        self.assertEqual((nosyrev["title"], nosyrev["date"]), ("Призыв", "14 SEP 1941"))
        url = "https://suzun-spr.ru/residents/nosyrev_AL_IV-4438/"
        self.assertEqual(nosyrev["source"], url)
        self.assertEqual(fyodor["militaryEvents"][0]["source"],
                         "https://suzun-spr.ru/residents/neustroev_F_IVAN-4385/")
        for bad in (url + "?a=1", url + "extra/", url.replace(".ru/", ".ru.example/")):
            self.assertIsNone(renderer.MILITARY_RECORD.fullmatch(bad))
        self.assertIn("54-й", nosyrev["detail"])
        self.assertEqual(people["p3268"]["death"]["date"], "27 JUN 1942")
        ivan = people["p3272"]["militaryEvents"]
        self.assertEqual([e["date"] for e in ivan], ["SEP 1941", "15 MAR 1943", "19 MAR 1948"])
        self.assertIn("52975426", ivan[1]["source"])
        self.assertIn("Коровьего Ручья", ivan[1]["detail"])
        self.assertIn("66821271", ivan[2]["source"])
        self.assertIn("39 лет", people["p3237"]["militaryEvents"][0]["detail"])
        departure, award = people["p3234"]["militaryEvents"]
        self.assertEqual(departure["date"], "18 JUL 1941")
        self.assertEqual(award["status"], "hypothesis")
        self.assertIn("41874683", award["source"])
        self.assertTrue(people["p3271"]["deathRecorded"])
        self.assertEqual(people["p3271"]["death"]["date"], "")
        self.assertEqual(people["p3228"]["birth"]["place"], "Мышланка")
        self.assertEqual(people["p3237"]["birth"]["date"], "1 FEB 1925")
        self.assertEqual(
            people["p3237"]["birth"]["place"],
            "село Битки, Битковский район, Черепановский уезд, "
            "Новониколаевская губерния, РСФСР, СССР",
        )
        self.assertCountEqual(
            [(e["title"], e["date"]) for e in people["p3264"]["militaryEvents"][1:3]],
            [("Демобилизация", "SEP 1945"), ("Медаль «За боевые заслуги»", "12 SEP 1945")],
        )
        for pid, count in (("p3237", 3), ("p3247", 3), ("p3264", 4)):
            self.assertEqual(len(people[pid]["militaryEvents"]), count)
            self.assertEqual(people[pid]["militaryEvents"][-1]["date"], "6 APR 1985")

    def test_vladimir_branch_publication_follows_generation(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        tree = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)
        people, families = tree["people"], tree["families"]
        public_ids = bookmarks["people"]
        # Irina is the pre-existing grandparent-level anchor for this branch.
        levels = {public_ids["@H09@"]: 2}
        queue = list(levels)
        for key in queue:
            def add(other, level):
                if other in levels:
                    self.assertEqual(levels[other], level)
                else:
                    levels[other] = level
                    queue.append(other)
            for family_id in people[key]["asParent"]:
                family = families[family_id]
                for partner in family["partners"]:
                    add(partner, levels[key])
                for child in family["children"]:
                    add(child, levels[key] - 1)
            for family_id in people[key]["asChild"]:
                for parent in families[family_id]["partners"]:
                    add(parent, levels[key] + 1)
        imported = [public_ids[f"@I{n}@"] for n in range(5701, 5747)]
        self.assertEqual(len(imported), 46)
        for key in imported:
            self.assertEqual(people[key]["masked"], levels[key] <= 1, key)
            if levels[key] <= 1:
                self.assertFalse(people[key]["birth"]["date"], key)
                self.assertFalse(people[key]["birth"]["place"], key)

    def test_reviewed_lukyanovo_histories_are_scoped_to_six_public_cards(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        def snapshot(ged, public=True):
            return renderer.build_data(renderer.parse(ged), public, bookmarks=bookmarks)

        people = snapshot(raw)["people"]
        expected = {"p7": "Степан Барышников стал отчимом", "p182": "Степан Барышников стал отчимом",
                    "p181": "отчимом", "p331": "обвенчались 22 января 1897 года",
                    "p339": "падчерицами", "p343": "уже после смерти Евдокии"}
        self.assertEqual({key for key, p in people.items() if "familyHistory" in p}, set(expected) | {"p33", "p44", "p45"})
        for citation in ("@S5531@", "@S7130@"):
            without = raw.replace(f"1 SOUR {citation}\n", "")
            self.assertNotIn("familyHistory", snapshot(without)["people"]["p33"])
        engineer = people["p44"]["familyHistory"]
        self.assertIn("электромонтёром СДТУ", engineer["paragraphs"][0])
        self.assertIn("Заслуженный энергетик Российской Федерации", engineer["paragraphs"][1])
        self.assertIn("125/293", engineer["paragraphs"][2])
        self.assertTrue(engineer["paragraphs"][3].startswith("Гипотеза."))
        self.assertIn("председателем цехкома", engineer["paragraphs"][3])
        self.assertEqual([link["source"].rsplit("/", 1)[1] for link in [engineer, *engineer["additionalSources"]]],
                         ["?p=22244", "up-1996_0428.pdf#page=21", "6-89.pdf#page=2",
                          "51-88.pdf#page=1", "27-89.pdf#page=1", "40-89.pdf#page=1",
                          "31-89.pdf#page=1", "47-89.pdf#page=2"])
        self.assertIn("сентябрь–октябрь 1989", engineer["paragraphs"][3])
        self.assertIn("Ю. Сухарева", engineer["paragraphs"][3])
        for citation in ("@S8928@", "@S8929@", "@S8930@", "@S8931@"):
            without = raw.replace(f"1 SOUR {citation}\n", "")
            self.assertNotIn("familyHistory", snapshot(without)["people"]["p44"])
        reft = people["p45"]["familyHistory"]
        self.assertIn("Энергостроитель", reft["sourceLabel"])
        self.assertEqual(len(reft["additionalSources"]), 2)
        self.assertIn("Семья подтвердила", reft["paragraphs"][1])
        self.assertIn("Валерий Валентинович", reft["paragraphs"][2])
        for i, (word, page) in enumerate([("Маленький скрипач", "№1-80"), ("чёрно-белые", "53-82"),
                                          ("Вьетнам сегодня", "10-86")]):
            self.assertIn(word, reft["paragraphs"][i])
            link = [reft, *reft["additionalSources"]][i]
            self.assertTrue(link["source"].endswith(f"/{page}.pdf#page=2"))
        for ref, lead in (("@S8912@", "@S8918@"), ("@S8916@", "@S8921@")):
            without = raw.replace(f"1 SOUR {ref}\n", "").replace(f"1 SOUR {lead}\n", "")
            remaining = snapshot(without)["people"]
            for key in ("p44", "p45"):
                self.assertNotIn("familyHistory", remaining[key])
        for key, wording in expected.items():
            history = people[key]["familyHistory"]
            self.assertIn(wording, " ".join(history["paragraphs"]))
            self.assertTrue(history["source"].endswith("#горшковы-и-барышниковы"))

        graph = snapshot(raw)["families"]
        for key in ("p7", "p182"):
            self.assertIn("Родной отец — Григорий Горшков", people[key]["familyHistory"]["paragraphs"][0])
            self.assertEqual({parent for fid in people[key]["asChild"]
                              for parent in graph[fid]["partners"]}, {"p331", "p181"})

        private_render = snapshot(raw, public=False)["people"]
        self.assertEqual(private_render["p181"]["familyHistory"], people["p181"]["familyHistory"])
        restricted = raw.replace("0 @I411@ INDI\n", "0 @I411@ INDI\n1 RESN PRIVACY\n")
        self.assertNotIn("familyHistory", snapshot(restricted, public=False)["people"]["p331"])

    def test_opt_in_associations_are_bidirectional_not_kinship(self):
        for kind, text in renderer.ASSOCIATION_KINDS.items():
            link = lambda person: f"1 ASSO @{person}@\n2 RELA {text}\n2 _HYPOTHESIS {kind}\n"
            src = self.example.replace("0 @DEMO1@ INDI\n", "0 @DEMO1@ INDI\n"+link("DEMO6")+"2 NOTE TEST_SECRET\n")
            src = src.replace("0 @DEMO6@ INDI\n", "0 @DEMO6@ INDI\n"+link("DEMO1"))
            data, original = self.build(src), self.build()
            self.assertEqual(data["people"]["p1"].pop("researchLinks"), [{"id":"p6", "kind":kind}])
            self.assertEqual(data["people"]["p6"].pop("researchLinks"), [{"id":"p1", "kind":kind}])
            self.assertEqual(data, original)

    def test_reviewed_cousin_hypothesis_on_both_cards_only(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        build = lambda text: renderer.build_data(renderer.parse(text), True, bookmarks=bookmarks)
        tree = build(raw)
        for src, dst in (("p30", "p126"), ("p126", "p30")):
            links = [link for link in tree["people"][src]["researchLinks"] if link["id"] == dst]
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0]["kind"], "KINSHIP")
            self.assertIn("двоюродными братьями", links[0]["details"]["summary"])
            self.assertIn("penza-two-villages-1917.ru.md#", links[0]["details"]["source"])
        self.assertEqual({p for p, row in tree["people"].items()
                          if any("details" in link for link in row.get("researchLinks", []))},
                         {"p30", "p126"})
        start = raw.index("1 ASSO @I135@\n", raw.index("0 @I24@ INDI\n"))
        end = raw.index("\n1 ", start+1) + 1
        without_link = build(raw[:start]+raw[end:])
        self.assertEqual(tree["families"], without_link["families"])
        for p in tree["people"]:
            for key in ("asChild", "asParent"):
                self.assertEqual(tree["people"][p][key], without_link["people"][p][key])
        html = (ROOT / "scripts/tree.html").read_text(encoding="utf-8")
        self.assertIn('create("p",rel.details.summary)', html)
        self.assertIn("Обоснование и что проверить", html)

    def test_opt_in_associations_fail_closed(self):
        link = "1 ASSO @DEMO6@\n2 RELA Possible identity match\n2 _HYPOTHESIS IDENTITY\n"
        for path in (link.replace("DEMO6","DEMO1"), link.replace("DEMO6","ABSENT"),
                     link.replace("Possible identity match","private note"),
                     link+"2 _HYPOTHESIS IDENTITY\n", link+"2 RELA Possible kinship\n"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.build(self.example.replace("0 @DEMO1@ INDI\n", "0 @DEMO1@ INDI\n"+path))
        src = self.example.replace("0 @DEMO1@ INDI\n", "0 @DEMO1@ INDI\n"+link)
        end = src.index("0 @DEMO6@ INDI")
        for fld in ("1 RESN PRIVACY\n","1 _PUBLIC_MODE MASKED\n"):
            with self.subTest(fld=fld), self.assertRaises(ValueError):
                self.build(src[:end]+src[end:].replace("1 _PUBLIC Y\n","1 _PUBLIC Y\n"+fld))
        plain = self.example.replace("0 @DEMO1@ INDI\n", "0 @DEMO1@ INDI\n1 ASSO @DEMO6@\n2 RELA Private sourcing\n")
        self.assertEqual(self.build(plain), self.build())
        # A minimized NAMEONLY person can publish only the audited schema.
        a = src.index("1 BIRT"); b = src.index("1 _PUBLIC Y",a)
        minimized = src[:a]+"1 _PUBLIC_MODE NAMEONLY\n"+src[b:]
        self.assertTrue(self.build(minimized)["people"]["p1"]["researchLinks"])
        with self.assertRaises(ValueError):
            self.build(minimized.replace(link,link+"2 NOTE TEST_SECRET\n"))

    def test_graph_from_demo_is_ordered_and_keeps_disconnected_people(self):
        tree = self.build()
        self.assertEqual(len(tree["people"]), 6)
        self.assertEqual(tree["families"]["f1"]["partners"], ["p2", "p1"])
        self.assertEqual(tree["families"]["f2"]["status"], "hypothesis")
        self.assertEqual(tree["people"]["p3"]["asChild"], ["f1"])
        self.assertEqual(tree["people"]["p3"]["asParent"], ["f2"])
        self.assertEqual(tree["people"]["p5"]["status"], "hypothesis")
        self.assertEqual(tree["people"]["p6"]["asChild"], [])
        self.assertEqual(tree["people"]["p6"]["asParent"], [])

    def test_partner_label_requires_recorded_marriage_event(self):
        for event, expected in (("", False), ("1 MARR N\n", False), ("1 MARR Y\n", True),
                                ("1 MARR\n2 DATE 1871\n", True)):
            with self.subTest(event=event):
                source = self.example.replace("0 @DF1@ FAM\n", "0 @DF1@ FAM\n" + event)
                self.assertIs(self.build(source)["families"]["f1"]["marriageRecorded"], expected)

    def test_womens_display_names_keep_recorded_and_missing_surnames_distinct(self):
        woman = "1 NAME Варвара /Вымышленная/\n"
        maiden = "1 NAME Варвара /Девичья/\n2 TYPE maiden\n"
        recorded_union = "0 @DF1@ FAM\n1 MARR Y\n"
        source = self.example.replace(woman, woman + "1 SEX F\n")
        source = source.replace("1 NAME Мирон /Вымышленный/\n", "1 NAME Мирон /Вымышленный/\n1 SEX M\n")
        wed = source.replace("0 @DF1@ FAM\n", recorded_union)
        for src, expected in (
                (source, None),
                (source.replace(woman, woman + maiden), "Варвара Вымышленная (Девичья)"),
                (wed, "Варвара Вымышленная (н/д)"),
                (wed.replace(woman, maiden).replace("/Вымышленный/", "/Иванов/"), "Варвара Иванова ? (Девичья)"),
                (source.replace(woman, maiden), None),
                (source.replace(woman, "1 NAME Варвара\n" + maiden), "Варвара Девичья"),
                (wed.replace(woman, maiden + "1 NAME Варвара /Засвидетельствованная/\n2 TYPE married\n"),
                 "Варвара Засвидетельствованная (Девичья)"),
                (wed.replace(woman, "1 NAME Варвара\n").replace("/Вымышленный/", "/Иванов/"), "Варвара Иванова ? (н/д)")):
            with self.subTest(expected=expected):
                public = self.build(src)["people"]["p1"]
                private = self.build(src, public=False)["people"]["p1"]
                self.assertEqual(public.get("displayName"), expected)
                self.assertEqual(private.get("displayName"), expected)
        self.assertEqual(self.build(wed)["people"]["p1"]["name"], "Варвара Вымышленная")

    def test_probable_married_name_requires_single_historical_confirmed_marriage(self):
        woman = "1 NAME Варвара /Девичья/\n2 TYPE maiden\n1 SEX F\n"
        husband = "1 NAME Мирон /Иванов/\n1 SEX M\n"
        event = "0 @DF1@ FAM\n1 MARR\n2 DATE 1871\n"
        source = self.example.replace("1 NAME Варвара /Вымышленная/\n", woman)
        source = source.replace("1 NAME Мирон /Вымышленный/\n", husband)
        wed = source.replace("0 @DF1@ FAM\n", event)
        for public in (True, False):
            p = self.build(wed, public)["people"]["p1"]
            self.assertEqual(p["displayName"], "Варвара Иванова ? (Девичья)")
            self.assertEqual(p["name"], "Варвара Девичья")
            self.assertEqual(p["surnames"], ["Девичья"])
            self.assertEqual(p["surnameEvidence"], "hypothesis")
        spouse2 = ("0 @SECOND@ INDI\n1 NAME Алексей /Петров/\n1 SEX M\n1 BIRT\n2 DATE 1846\n"
                   "1 _PUBLIC Y\n1 _STATUS CONFIRMED\n0 @SECONDWED@ FAM\n1 _STATUS CONFIRMED\n"
                   "1 HUSB @SECOND@\n1 WIFE @DEMO1@\n1 MARR\n2 DATE 1880\n")
        for blocked in (
                wed.replace("2 DATE 1871\n1 HUSB", "2 DATE 1950\n1 HUSB"),
                wed.replace("2 DATE 1871\n1 HUSB", "2 DATE 1871\n2 _STATUS HYPOTHESIS\n1 HUSB"),
                wed.replace(husband, husband + "1 NAME Мирон /Петров/\n"),
                wed.replace(husband, husband.replace("\n1 SEX", "\n2 _NAME_EVIDENCE HYPOTHESIS\n1 SEX")),
                wed.replace("/Иванов/", "/Коваль/"),
                wed.replace("0 TRLR", spouse2 + "0 TRLR")):
            with self.subTest():
                self.assertEqual(self.build(blocked)["people"]["p1"]["displayName"], "Варвара н/д (Девичья)")
        masked = wed.replace(woman, "1 NAME В***а /Д***я/\n1 SEX F\n1 _PUBLIC_MODE MASKED\n")
        masked = re.sub(r"1 BIRT\n(?:2 [^\n]+\n)+", "", masked, count=1)
        self.assertNotIn("displayName", self.build(masked)["people"]["p1"])

    def test_minimized_documented_married_alternative_preserves_primary(self):
        woman = "1 NAME Варвара /Вымышленная/\n"
        extra = ("1 NAME Варвара /Девичья/\n2 TYPE maiden\n"
                 "1 NAME Варвара /Первая/\n2 TYPE married\n2 SOUR @PUBLIC@\n")
        src = self.example.replace(woman, woman + extra + "1 SEX F\n1 _PUBLIC_MODE NAMEONLY\n")
        src = re.sub(r"1 BIRT\n(?:2 [^\n]+\n)+", "", src, count=1)
        src = src.replace("0 TRLR", "0 @PUBLIC@ SOUR\n1 TITL Архивная выписка\n0 TRLR")
        p = self.build(src)["people"]["p1"]
        self.assertEqual(p["displayName"], "Варвара Вымышленная (Девичья)")
        self.assertIn("Варвара Первая", p["aliases"])
        self.assertIn("Первая", p["surnames"])
        self.assertNotIn("surnameEvidence", p)
        for bad in (src.replace("2 SOUR @PUBLIC@\n", ""),
                    src.replace("2 SOUR @PUBLIC@", "2 SOUR @MISSING@"),
                    src.replace("2 SOUR @PUBLIC@\n", "2 SOUR @PUBLIC@\n3 NOTE Скрытое\n"),
                    src.replace("2 TYPE married\n", "2 TYPE married\n2 _NAME_EVIDENCE HYPOTHESIS\n")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_inferred_surname_marker_is_scoped_and_never_added_to_masked_name(self):
        woman = "1 NAME Варвара /Вымышленная/\n"
        inferred = "1 NAME Варвара /Девичья/\n2 TYPE maiden\n2 _NAME_EVIDENCE HYPOTHESIS\n"
        source = self.example.replace(woman, woman + inferred + "1 SEX F\n")
        source = source.replace("1 NAME Мирон /Вымышленный/\n", "1 NAME Мирон /Вымышленный/\n1 SEX M\n")
        person_start = source.index("0 @DEMO1@ INDI")
        person_end = source.index("0 @DEMO2@ INDI")
        restricted = source[person_start:person_end]
        restricted = re.sub(r"1 BIRT\n(?:2 [^\n]+\n)+", "", restricted)
        minimized = source[:person_start] + restricted.replace("1 _PUBLIC Y\n", "1 _PUBLIC Y\n1 _PUBLIC_MODE NAMEONLY\n") + source[person_end:]
        person = self.build(minimized)["people"]["p1"]
        self.assertEqual(person["surnameEvidence"], "hypothesis")
        self.assertEqual(person["displayName"], "Варвара Вымышленная (Девичья ?)")
        with self.assertRaises(ValueError):
            self.build(minimized.replace("2 _NAME_EVIDENCE HYPOTHESIS", "2 _NAME_EVIDENCE OTHER"))
        masked = minimized.replace(woman + inferred, "1 NAME В***а /В***я/\n").replace(
            "1 _PUBLIC_MODE NAMEONLY", "1 _PUBLIC_MODE MASKED")
        person = self.build(masked)["people"]["p1"]
        self.assertNotIn("surnameEvidence", person)
        self.assertNotIn("displayName", person)
        self.assertEqual(person["maidenNames"], [])

    def test_maria_has_combined_display_name_in_live_data(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        tree = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)
        maria = tree["people"][bookmarks["people"]["@H11@"]]
        self.assertEqual(maria["displayName"], "Мария Григорьевна Ломанова (Горшкова)")
        self.assertEqual(maria["name"], "Мария Григорьевна Ломанова")
        self.assertFalse(any("displayName" in p for p in tree["people"].values() if p["masked"]))

    def test_public_gate_rejects_unreviewed_or_recent_records(self):
        for changed in (
            self.example.replace("1 _PUBLIC Y\n", "", 1),
            self.example.replace("1848", "2008", 1),
            self.example.replace("12 MAR 1848", "AFT 1850", 1),
            self.example.replace("1 _PUBLIC Y\n", "1 RESN PRIVACY\n1 _PUBLIC Y\n", 1),
            self.example.replace("1 _PUBLIC Y\n", "1 _PUBLIC Y\n1 _PUBLIC Y\n", 1),
            self.example.replace("2 DATE 12 MAR 1848\n", "2 DATE 12 MAR 1848\n2 DATE 12 MAR 2018\n", 1),
            self.example.replace("1 _STATUS HYPOTHESIS\n0 TRLR", "1 RESN PRIVACY\n0 TRLR"),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    self.build(changed)

    def test_historical_birth_cutoffs(self):
        for value in ("1921", "ABT 1918"):
            with self.subTest(value=value):
                self.build(self.example.replace("12 MAR 1848", value, 1))
        for value in ("1922", "ABT 1919", "AFT 1890"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build(self.example.replace("12 MAR 1848", value, 1))

    def test_local_render_does_not_require_public_marker(self):
        edited = self.example.replace("1 _PUBLIC Y\n", "", 1)
        self.assertEqual(len(self.build(edited, public=False)["people"]), 6)

    def test_public_name_index_matches_checked_in_file_across_hash_seeds(self):
        import os
        root = SCRIPT.parent.parent
        for seed in ("0", "1", "25", "338"):
            with self.subTest(hash_seed=seed):
                output = subprocess.run(
                    [sys.executable, root / "scripts" / "name_index.py", root / "data" / "public.ged"],
                    check=True, capture_output=True, env={**os.environ, "PYTHONHASHSEED": seed},
                ).stdout
                self.assertEqual(output, (root / "PEOPLE.md").read_bytes())

    def test_bad_family_link_and_malformed_file_rejected(self):
        for changed in (
            self.example.replace("1 CHIL @DEMO3@", "1 CHIL @UNKNOWN@"),
            self.example.replace("1 FAMC @DF1@\n", "1 FAMC @DF2@\n"),
            self.example.replace("2 DATE 1846", "5 DATE 1846"),
            self.example.removesuffix("0 TRLR\n"),
            self.example.replace("0 @DEMO6@ INDI", "0 @DEMO1@ INDI"),
        ):
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    self.build(changed)

    def test_confirmed_birth_parents_block_only_extra_active_candidates(self):
        def fixture(status, person_membership="", family="@DEMO6@", child="@DEMO3@"):
            extra_family = f"0 @DF3@ FAM\n1 HUSB {family}\n1 CHIL {child}\n1 _STATUS {status}\n"
            source = self.example.replace("0 TRLR", extra_family + "0 TRLR")
            header = f"0 {child} INDI\n"
            return source.replace(header, header + person_membership)

        with self.assertRaisesRegex(ValueError, "p3: more than two confirmed biological parents"):
            self.build(fixture("CONFIRMED"))
        for status in ("HYPOTHESIS", "UNVERIFIED"):
            with self.subTest(status=status):
                with self.assertRaisesRegex(ValueError, "another possible biological parent"):
                    self.build(fixture(status))

        for membership in ("1 FAMC @DF3@\n2 PEDI adopted\n",
                           "1 FAMC @DF3@\n2 PEDI foster\n",
                           "1 ADOP\n2 FAMC @DF3@\n3 ADOP HUSB\n"):
            with self.subTest(membership=membership):
                tree = self.build(fixture("CONFIRMED", membership))
                self.assertEqual(tree["people"]["p3"]["asChild"], ["f1", "f3"])
                self.assertTrue(tree["families"]["f3"]["distinctParentage"])
        # Duplicate assertions are not second visual routes. Two complementary
        # records, each with a different parent, do represent separate evidence.
        with self.assertRaisesRegex(ValueError, "redundant one-parent link"):
            self.build(fixture("CONFIRMED", family="@DEMO1@"))
        duplicate_pair = fixture("CONFIRMED", family="@DEMO1@").replace(
            "0 @DF3@ FAM\n", "0 @DF3@ FAM\n1 WIFE @DEMO2@\n")
        self.assertEqual(len(self.build(duplicate_pair)["families"]), 3)
        missing = fixture("HYPOTHESIS").replace("1 WIFE @DEMO1@\n", "").replace("1 FAMS @DF1@\n", "", 1)
        self.assertEqual(self.build(missing)["people"]["p3"]["asChild"], ["f1", "f3"])
        # Ordinary identity/kinship associations are not FAM parent links.
        link = "1 ASSO @DEMO6@\n2 RELA Possible kinship\n2 _HYPOTHESIS KINSHIP\n"
        note = self.example.replace("0 @DEMO3@ INDI\n", "0 @DEMO3@ INDI\n" + link)
        self.assertEqual(self.build(note)["people"]["p3"]["asChild"], ["f1"])

    def test_solo_children_beside_a_coparent_pair_require_explicit_scope(self):
        def fixture(scope):
            fam = "0 @DF3@ FAM\n1 HUSB @DEMO2@\n1 CHIL @DEMO6@\n1 _STATUS HYPOTHESIS\n"
            return self.example.replace("0 TRLR", fam + scope + "0 TRLR")

        with self.assertRaisesRegex(ValueError, "@DF3@: one-parent family beside"):
            self.build(fixture(""))
        for scope in ("UNKNOWN", "DISTINCT_UNION"):
            with self.subTest(scope=scope):
                tree = self.build(fixture(f"1 _OTHER_PARENT {scope}\n"))
                f = tree["families"]["f3"]
                self.assertEqual(f["otherParentScope"], scope)
                self.assertEqual(f["partners"], ["p2"])
                self.assertEqual(tree["people"]["p6"]["asChild"], ["f3"])
        for bad in ("1 _OTHER_PARENT FILL_WITH_PARTNER\n",
                    "1 _OTHER_PARENT UNKNOWN\n1 _OTHER_PARENT DISTINCT_UNION\n"):
            with self.assertRaisesRegex(ValueError, "_OTHER_PARENT must be"):
                self.build(fixture(bad))
        abused = fixture("1 _OTHER_PARENT UNKNOWN\n").replace("1 CHIL @DEMO6@", "1 CHIL @DEMO3@")
        with self.assertRaisesRegex(ValueError, "redundant one-parent link"):
            self.build(abused)

    def test_escape_and_do_not_embed_arbitrary_gedcom_notes(self):
        malicious = "</script><img src=x onerror=alert(1)>"
        source = self.example.replace("Деревня Примерная", malicious, 1)
        source = source.replace("1 _PUBLIC Y", "1 NOTE SECRET-PRIVATE-DO-NOT-EMBED\n1 _PUBLIC Y", 1)
        with tempfile.TemporaryDirectory() as tmp:
            input_path = Path(tmp, "input.ged")
            output = Path(tmp, "index.html")
            input_path.write_text(source, encoding="utf-8")
            renderer.render(input_path, output, public=True)
            result = output.read_text(encoding="utf-8")
        self.assertNotIn(malicious, result)
        self.assertNotIn("SECRET-PRIVATE-DO-NOT-EMBED", result)
        embedded = re.search(r'<script type="application/json" id="tree-data">(.*?)</script>', result)
        self.assertEqual(json.loads(embedded[1])["people"]["p1"]["birth"]["place"], malicious)

    def test_masks_and_nameonly_reject_extra_information(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        mask = "1 NAME З***я /П***а/\n1 _PUBLIC_MODE MASKED"
        name_only = "1 NAME Зоя /Примерова/\n2 ROMN Zoya /Primerova/\n3 TYPE Cyrillic transliteration\n3 GIVN Zoya\n3 SURN Primerova\n1 _PUBLIC_MODE NAMEONLY"
        self.assertTrue(self.build(self.example.replace(old, mask))["people"]["p6"]["masked"])
        self.assertEqual(self.build(self.example.replace(old, mask))["people"]["p6"]["sex"], "")
        self.assertEqual(self.build(self.example.replace(old, mask + "\n1 SEX F"))["people"]["p6"]["sex"], "F")
        self.assertEqual(self.build(self.example.replace(old, name_only))["people"]["p6"]["romanized"], ["Zoya Primerova"])
        for value in (
            mask.replace("З***я", "Зоя"),
            mask.replace("П***а", "Примерова"),
            mask.replace("З***я", "З***"),
            mask.replace("П***а", "П***"),
            mask.replace("З***я", "З***яя"),
            mask.replace("П***а", "Пр***а"),
            mask + "\n1 SEX private text",
            mask + "\n1 SEX F\n1 SEX M",
            mask + "\n1 RESI Лукьяново",
            mask + "\n1 SOUR @S1@",
            mask + "\n1 _STATUS unrelated personal data",
            mask.replace("1 _PUBLIC_MODE", "2 ROMN Zoya /Primerova/\n1 _PUBLIC_MODE"),
            name_only + "\n1 DEAT\n2 DATE 1920",
            name_only + "\n1 NOTE free-form text",
            name_only + "\n1 NOTE",
            name_only + "\n1 _PUBLIC_MODE MASKED",
            name_only.replace("Zoya /Primerova/", "Zoya /<script>/"),
            name_only.replace("Zoya /Primerova/", "Zoya /Primerova/\n3 NOTE extra"),
            name_only.replace("3 TYPE Cyrillic transliteration\n", ""),
            name_only.replace("3 TYPE Cyrillic transliteration", "3 TYPE private extra"),
            name_only.replace("3 GIVN Zoya", "3 GIVN Zoya Other"),
            name_only.replace("3 SURN Primerova", "3 SURN Primerova\n4 NOTE extra"),
            name_only.replace("3 SURN Primerova", "3 SURN Primerova\n3 SURN Primerova"),
            name_only.replace("2 ROMN", "2 GIVN Different\n2 ROMN"),
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build(self.example.replace(old, value))

    def test_household_membership_is_not_birth_or_free_text(self):
        data = self.example.replace("1 BIRT\n2 DATE 2 OCT 1871", "1 _PUBLIC_MODE NAMEONLY")
        data = data.replace("1 FAMC @DF1@", "1 FAMC @DF1@\n2 PEDI other")
        f = self.build(data)["families"]["f1"]
        self.assertEqual(f["householdChildren"], ["p3"])
        self.assertTrue(f["distinctParentage"])
        for bad in ["2 NOTE private", "2 PEDI other\n3 NOTE private", "2 PEDI other\n2 PEDI birth", "2 PEDI private"]:
            with self.assertRaises(ValueError):
                self.build(data.replace("2 PEDI other", bad))

    def test_foster_and_adopted_memberships_keep_their_roles(self):
        for kind in ("foster", "adopted"):
            data = self.example.replace("1 FAMC @DF1@", f"1 FAMC @DF1@\n2 PEDI {kind}")
            for sample in (data, data.replace("1 BIRT\n2 DATE 2 OCT 1871", "1 _PUBLIC_MODE NAMEONLY")):
                with self.subTest(kind=kind, minimized="NAMEONLY" in sample):
                    family = self.build(sample)["families"]["f1"]
                    self.assertEqual(family["householdRoles"], {"p3": kind})
                    self.assertEqual(family["householdChildren"], ["p3"])
                    self.assertTrue(family["distinctParentage"])

    def test_bitki_confirmed_mother_possible_father_and_tentative_household(self):
        raw = (ROOT / "data/public.ged").read_text()
        ids = json.loads((ROOT / "data/public-ids.json").read_text())
        data = renderer.build_data(renderer.parse(raw), public=True, bookmarks=ids, include_ancestors=True)
        mother = data["people"]["p33"]
        self.assertEqual([k for k, p in data["people"].items()
                          if p["name"] == "Евдокия Минеевна Неустроева"], ["p33"])
        for old in ("p3410", "p3429", "p2580"):
            self.assertEqual(data["redirects"][old], "p33")
            self.assertNotIn(old, data["people"])
        self.assertFalse(mother.get("researchLinks"))
        history = mother["familyHistory"]
        self.assertEqual(len(history["paragraphs"]), 2)
        self.assertTrue(all(t.startswith("Гипотеза.") for t in history["paragraphs"]))
        self.assertTrue(history["source"].endswith("?tbd=437629"))
        self.assertTrue(history["additionalSources"][-1]["source"].endswith("/2012/051/17/"))
        self.assertEqual(data["redirects"]["p3411"], "p44")
        self.assertNotIn("p3411", data["people"])
        person = data["people"]["p44"]
        self.assertIn("Люда", person["aliases"])
        self.assertIn("Людмила Фёдоровна Немыкина", person["maidenNames"])
        self.assertEqual(person["status"], "confirmed")
        self.assertEqual({(p["id"], p["status"]) for p in data["ancestorLinks"]["p44"]},
                         {("p32", "hypothesis"), ("p33", "confirmed")})
        families = [data["families"][fid] for fid in person["asChild"]]
        self.assertEqual(len(families), 3)
        biological = [f for f in families if "p44" not in f.get("householdChildren", [])]
        self.assertCountEqual([(f["partners"], f["status"]) for f in biological],
                              [(["p33"], "confirmed"), (["p32"], "hypothesis")])
        self.assertIn("по свидетельству семьи", person["identityHint"])
        household, = [f for f in families if "p44" in f.get("householdChildren", [])]
        self.assertTrue(household["marriageRecorded"])
        self.assertEqual(household["status"], "confirmed")
        self.assertEqual(household["hypotheticalHouseholdChildren"], ["p44"])

    def test_hypothetical_household_requires_source_and_nonbirth_link(self):
        fixture = self.example.replace("0 TRLR", "0 @S1@ SOUR\n1 TITL Test\n0 TRLR")
        fixture = fixture.replace("1 CHIL @DEMO3@", "1 CHIL @DEMO3@\n2 _STATUS HYPOTHESIS\n2 NOTE Basis\n2 SOUR @S1@")
        with self.assertRaises(ValueError):
            self.build(fixture)
        fixture = fixture.replace("1 FAMC @DF1@", "1 FAMC @DF1@\n2 PEDI other")
        self.assertEqual(self.build(fixture)["families"]["f1"]["hypotheticalHouseholdChildren"], ["p3"])
        for bad in ["2 NOTE Basis", "2 SOUR @S1@"]:
            with self.assertRaises(ValueError):
                self.build(fixture.replace(bad, ""))

    def test_unnamed_household_child_has_only_fixed_membership(self):
        data = self.example.replace("1 NAME Аглая /Вымышленная/\n1 BIRT\n2 DATE 2 OCT 1871",
                                    "1 NAME Имя неизвестно\n1 _PUBLIC_MODE MASKED")
        data = data.replace("1 FAMC @DF1@", "1 FAMC @DF1@\n2 PEDI other")
        tree = self.build(data)
        self.assertEqual(tree["families"]["f1"]["householdChildren"], ["p3"])
        for bad in ["2 NOTE private", "2 PEDI other\n3 NOTE private", "2 PEDI birth", "2 PEDI other\n2 PEDI other",
                    "2 PEDI foster", "2 PEDI adopted"]:
            with self.assertRaises(ValueError):
                self.build(data.replace("2 PEDI other", bad))

    def test_nameonly_can_have_no_known_surname(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("1 NAME Зоя\n2 GIVN Зоя\n2 ROMN Zoya\n"
               "3 TYPE Cyrillic transliteration\n3 GIVN Zoya\n1 _PUBLIC_MODE NAMEONLY")
        person = self.build(self.example.replace(old, new))["people"]["p6"]
        self.assertEqual(person["name"], "Зоя")
        self.assertEqual(person["romanized"], ["Zoya"])
        with self.assertRaises(ValueError):
            self.build(self.example.replace(old, new + "\n2 SURN invented"))

    def test_nameonly_can_have_only_a_recorded_surname(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("1 NAME /Примерова/\n2 SURN Примерова\n2 ROMN /Primerova/\n"
               "3 TYPE Cyrillic transliteration\n3 SURN Primerova\n1 _PUBLIC_MODE NAMEONLY")
        person = self.build(self.example.replace(old, new))["people"]["p6"]
        self.assertEqual(person["name"], "Примерова")
        self.assertEqual(person["romanized"], ["Primerova"])
        for bad in ("", "2 SURN Другая\n", "2 SURN Примерова\n2 GIVN Зоя\n",
                    "2 SURN Примерова\n3 NOTE private\n", "2 SURN Примерова\n2 TYPE maiden\n"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build(self.example.replace(old, new.replace("2 SURN Примерова\n", bad)))
        with self.assertRaises(ValueError):
            self.build(self.example.replace(old, new.replace("/Primerova/", "Zoya /Primerova/")))

    def test_surname_only_nameonly_requires_matching_components(self):
        old = "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        surname = ("1 NAME /Примерова/\n2 SURN Примерова\n2 ROMN /Primerova/\n"
                   "3 TYPE Cyrillic transliteration\n3 SURN Primerova\n1 _PUBLIC_MODE NAMEONLY")
        person = self.build(self.example.replace(old, surname))["people"]["p6"]
        self.assertEqual(person["name"], "Примерова")
        self.assertEqual(person["romanized"], ["Primerova"])
        for bad in (
            surname.replace("2 SURN Примерова\n", ""),
            surname.replace("2 SURN Примерова", "2 SURN Другая"),
            surname.replace("2 SURN", "2 GIVN Зоя\n2 SURN"),
            surname.replace("3 SURN", "3 GIVN Zoya\n3 SURN"),
            surname.replace("3 SURN Primerova", "3 SURN Other"),
            surname.replace("2 ROMN /", "2 ROMN Zoya /"),
            surname.replace("NAMEONLY", "MASKED"),
            surname + "\n1 NOTE extra",
            surname + "\n1 BIRT\n2 DATE 1875",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build(self.example.replace(old, bad))

    def grandparent_fixture(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("0 @I44@ INDI\n1 NAME Зоя /Примерова/\n"
               "2 ROMN Zoya /Primerova/\n3 TYPE Cyrillic transliteration\n"
               "3 GIVN Zoya\n3 SURN Primerova\n"
               "1 NAME Зоя /Девичья/\n2 TYPE maiden\n"
               "1 BIRT\n2 DATE 29 FEB 1948\n2 PLAC Лукьяново, Калужская область\n"
               "1 DEAT\n2 DATE 2 NOV 2020\n2 PLAC Малоярославец\n"
               "1 _PUBLIC_MODE GRANDPARENT")
        return self.example.replace(old, new)

    def test_grandparent_event_fields_are_rendered_and_missing_date_is_fine(self):
        fixture = self.grandparent_fixture()
        person = self.build(fixture)["people"]["p6"]
        self.assertEqual(person["aliases"], ["Зоя Девичья"])
        self.assertEqual(person["romanized"], ["Zoya Primerova"])
        self.assertEqual(person["birth"], {"date": "29 FEB 1948", "place": "Лукьяново, Калужская область"})
        self.assertEqual(person["death"], {"date": "2 NOV 2020", "place": "Малоярославец"})
        no_date = fixture.replace("2 DATE 29 FEB 1948\n", "").replace("2 DATE 2 NOV 2020\n", "")
        self.assertEqual(self.build(no_date)["people"]["p6"]["birth"]["date"], "")
        self.assertEqual(self.build(no_date)["people"]["p6"]["death"]["place"], "Малоярославец")
        no_event = fixture.replace("1 BIRT\n2 DATE 29 FEB 1948\n2 PLAC Лукьяново, Калужская область\n", "").replace(
            "1 DEAT\n2 DATE 2 NOV 2020\n2 PLAC Малоярославец\n", ""
        )
        self.assertEqual(self.build(no_event)["people"]["p6"]["birth"], {"date": "", "place": ""})

    def test_grandparent_exceptions_do_not_expose_extra_personal_data(self):
        fixture = self.grandparent_fixture()
        for changed in (
            fixture.replace("@I44@", "@I48@"),
            fixture.replace("GRANDPARENT", "NAMEONLY"),
            fixture.replace("29 FEB 1948", "1 MAR 1951"),
            fixture.replace("29 FEB 1948", "30 FEB 1948"),
            fixture.replace("29 FEB 1948", "AFT 1948"),
            fixture.replace("2 NOV 2020", "2 NOV 2999"),
            fixture.replace("2 NOV 2020", "2 NOV 1947"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n2 DATE 3 NOV 2020"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n3 NOTE private"),
            fixture.replace("2 NOV 2020", "2 NOV 2020\n2 ADDR street"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC Малоярославец, ул. Садовая"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC Малоярославец, Садовая 12"),
            fixture.replace("2 PLAC Малоярославец", "2 PLAC https://example.com"),
            fixture.replace("1 _PUBLIC_MODE GRANDPARENT", "1 _PUBLIC_MODE GRANDPARENT\n1 NOTE private"),
            fixture.replace("2 TYPE maiden\n", ""),
            fixture.replace("2 TYPE maiden", "2 TYPE married"),
            fixture.replace("2 TYPE maiden", "2 TYPE maiden\n1 NAME Зоя /Ещёодна/\n2 TYPE maiden"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(changed)

    def test_published_headstone_dates_allow_only_the_public_pair(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("0 @I29@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 20 JUL 1915"
               "\n1 DEAT\n2 DATE 27 NOV 1987")
        fixture = self.example.replace(old, new)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "27 NOV 1987")
        for changed in (
            fixture.replace("@I29@", "@DEMO6@"),
            fixture.replace("27 NOV 1987", "28 NOV 1987"),
            fixture.replace("20 JUL 1915", "21 JUL 1915"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(changed)

    def test_sharchino_approved_dates_alias_and_death_are_scoped(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        sources = ("0 @S6761@ SOUR\n1 TITL Выписка 1946–1948\n"
                   "0 @S6762@ SOUR\n1 TITL Выписка 1949–1960\n0 TRLR")
        base = self.example.replace("0 TRLR", sources)
        veteran = base.replace(old, "0 @I6916@ INDI\n1 NAME Александр Максимович /Мальков/\n"
                                "1 BIRT\n2 DATE 1923\n1 DEAT\n2 DATE 19 SEP 1979")
        wife = base.replace(old, "0 @I6924@ INDI\n1 NAME Таисья Никитична /Малькова/\n"
                             "1 _PUBLIC_MODE NAMEONLY\n1 NAME Таисия Никитична /Малькова/\n"
                             "2 TYPE aka\n2 SOUR @S6762@")
        notice = base.replace(old, "0 @I6922@ INDI\n1 NAME Нина Гуреевна /Белоусова/\n"
                               "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S6761@")
        self.assertEqual(self.build(veteran)["people"]["p6"]["death"]["date"], "19 SEP 1979")
        self.assertIn("Таисия Никитична Малькова", self.build(wife)["people"]["p6"]["aliases"])
        self.assertTrue(self.build(notice)["people"]["p6"]["deathRecorded"])
        for bad in (veteran.replace("@I6916@", "@DEMO6@"), veteran.replace("1923", "1924"),
                    veteran.replace("19 SEP", "20 SEP"), wife.replace("@I6924@", "@DEMO6@"),
                    wife.replace("2 SOUR @S6762@", "2 SOUR @S6761@"),
                    wife.replace("Таисия Никитична", "Таисия Николаевна"),
                    notice.replace("@I6922@", "@DEMO6@"),
                    notice.replace("2 SOUR @S6761@", "2 SOUR @S6762@")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.build(bad)

    def test_myshlanka_patronymic_variant_is_bound_to_the_second_list(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        lists = "0 @S6216@ SOUR\n1 TITL Дело 823\n0 @S6217@ SOUR\n1 TITL Дело 825\n0 TRLR"
        fixture = self.example.replace("0 TRLR", lists).replace(
            old, "0 @I8476@ INDI\n1 NAME Никита Филипов /Немыкин/\n1 _PUBLIC_MODE NAMEONLY\n"
                 "1 NAME Никита Филлипов /Немыкин/\n2 TYPE aka\n2 SOUR @S6217@")
        card = self.build(fixture)["people"]["p6"]
        self.assertIn("Никита Филлипов Немыкин", card["aliases"])
        self.assertFalse(card["maidenNames"])
        for bad in (fixture.replace("@I8476@", "@DEMO6@"),
                    fixture.replace("2 SOUR @S6217@", "2 SOUR @S6216@"),
                    fixture.replace("Филлипов", "Филиппов")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_suzun_notice_only_allows_the_reviewed_facts(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        notice = "0 @S6329@ SOUR\n1 TITL Извещение\n0 @OTHER@ SOUR\n1 TITL Документ\n0 TRLR"
        fixture = self.example.replace("0 TRLR", notice)
        mother = fixture.replace(old, "0 @I8112@ INDI\n1 NAME Валентина /Немыкина/\n"
                                 "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S6329@")
        self.assertTrue(self.build(mother)["people"]["p6"]["deathRecorded"])
        daughter = fixture.replace(old, "0 @I8352@ INDI\n1 NAME Ольга Александровна /Немыкина/\n"
                                   "1 _PUBLIC_MODE NAMEONLY\n1 NAME Ольга Александровна /Утешева/\n"
                                   "2 TYPE aka\n2 SOUR @S6329@")
        card = self.build(daughter)["people"]["p6"]
        self.assertIn("Ольга Александровна Утешева", card["aliases"])
        self.assertFalse(card["maidenNames"])
        for src in (mother, daughter):
            for bad in (src.replace("2 SOUR @S6329@", "2 SOUR @OTHER@"),
                        src.replace("2 SOUR @S6329@", ""),
                        src.replace("2 SOUR @S6329@", "2 SOUR @S6329@\n3 NOTE Текст"),
                        src.replace("2 SOUR @S6329@", "2 SOUR @S6329@\n2 DATE 26 MAY 2001"),
                        re.sub(r"@I(?:8112|8352)@", "@DEMO6@", src)):
                with self.assertRaises(ValueError):
                    self.build(bad)
        with self.assertRaises(ValueError):
            self.build(daughter.replace("/Утешева/", "/Другая/"))

    def test_bitki_sisters_notice_records_only_valentinas_death(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        notice = "0 @S7176@ SOUR\n1 TITL Извещение школы\n0 TRLR"
        fixture = self.example.replace("0 TRLR", notice).replace(
            old, "0 @I8490@ INDI\n1 NAME Валентина Ивановна /Литаврина/\n"
                 "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S7176@")
        card = self.build(fixture)["people"]["p6"]
        self.assertTrue(card["deathRecorded"])
        self.assertFalse(card["death"]["date"])
        for bad in (fixture.replace("@I8490@", "@I8424@"),
                    fixture.replace("@S7176@", "@S6248@"),
                    fixture.replace("1 DEAT Y", "1 DEAT Y\n2 DATE 1 FEB 2018")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_bitki_death_notice_is_bound_to_the_person_and_source(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        notice = ("0 @S6352@ SOUR\n1 TITL Извещение\n"
                  "0 @S6329@ SOUR\n1 TITL Другое извещение\n0 TRLR")
        fixture = self.example.replace("0 TRLR", notice).replace(
            old, "0 @I8488@ INDI\n1 NAME Иван Гаврилович /Мурунов/\n"
                 "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S6352@")
        card = self.build(fixture)["people"]["p6"]
        self.assertTrue(card["deathRecorded"])
        self.assertFalse(card["death"]["date"])
        for bad in (fixture.replace("@I8488@", "@I8112@"),
                    fixture.replace("2 SOUR @S6352@", "2 SOUR @S6329@"),
                    fixture.replace("1 DEAT Y", "1 DEAT Y\n2 DATE 8 SEP 1983")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_weddings_identify_only_the_deceased_fathers(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        sources = "".join(f"0 @S{i}@ SOUR\n1 TITL Венчание\n" for i in (*range(6684, 6688), 7467))
        for ref, name, source in (
            ("@I7640@", "Трофим /Неустроев/", "@S7467@"),
            ("@I6815@", "Сидор Харитонов /Киселев/", "@S6684@"),
            ("@I6821@", "Авдий /Глинских/", "@S6685@"),
            ("@I6823@", "Алексий Григорьев /Глинских/", "@S6686@"),
        ):
            fixture = self.example.replace("0 TRLR", sources + "0 TRLR").replace(
                old, f"0 {ref} INDI\n1 NAME {name}\n"
                     f"1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR {source}")
            card = self.build(fixture)["people"]["p6"]
            self.assertTrue(card["deathRecorded"])
            self.assertFalse(card["death"]["date"])
            for bad in (fixture.replace(ref, "@I6824@"),
                        fixture.replace(f"2 SOUR {source}", "2 SOUR @S6687@"),
                        fixture.replace("1 DEAT Y", "1 DEAT Y\n2 DATE 1878")):
                with self.assertRaises(ValueError):
                    self.build(bad)

    def test_tagil_cross_presentation_is_not_a_death_date(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        notice = ("0 @S6680@ SOUR\n1 TITL Вручение крестов\n"
                  "0 @S6670@ SOUR\n1 TITL Присоединение\n0 TRLR")
        for ref, name in (("@I6803@", "Василий Дмитриевич /Глинских/"),
                          ("@I6805@", "Иоанн Лазаревич /Драчев/")):
            fixture = self.example.replace("0 TRLR", notice).replace(
                old, f"0 {ref} INDI\n1 NAME {name}\n"
                     "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S6680@")
            card = self.build(fixture)["people"]["p6"]
            self.assertTrue(card["deathRecorded"])
            self.assertFalse(card["death"]["date"])
            for bad in (fixture.replace(ref, "@I6781@"),
                        fixture.replace("2 SOUR @S6680@", "2 SOUR @S6670@"),
                        fixture.replace("1 DEAT Y", "1 DEAT Y\n2 DATE 20 DEC 1915")):
                with self.assertRaises(ValueError):
                    self.build(bad)

    def test_sharchino_notice_allows_only_the_cited_undated_death(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        notice = ("0 @S6406@ SOUR\n1 TITL Извещение\n"
                  "0 @S6352@ SOUR\n1 TITL Другой источник\n0 TRLR")
        fixture = self.example.replace("0 TRLR", notice).replace(
            old, "0 @I8562@ INDI\n1 NAME Надежда Леонидовна\n"
                 "1 _PUBLIC_MODE NAMEONLY\n1 DEAT Y\n2 SOUR @S6406@")
        card = self.build(fixture)["people"]["p6"]
        self.assertTrue(card["deathRecorded"])
        self.assertFalse(card["death"]["date"])
        for bad in (fixture.replace("@I8562@", "@I8488@"),
                    fixture.replace("2 SOUR @S6406@", "2 SOUR @S6352@"),
                    fixture.replace("1 DEAT Y", "1 DEAT Y\n2 DATE 23 JUL 1987")):
            with self.assertRaises(ValueError):
                self.build(bad)

    def test_suzun_public_dates_are_record_specific(self):
        old = "0 @DEMO6@ INDI\n1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875"
        new = ("0 @I7931@ INDI\n1 NAME Зоя /Примерова/\n1 _PUBLIC_MODE GRANDPARENT"
               "\n1 BIRT\n2 DATE 1941")
        fixture = self.example.replace(old, new)
        self.assertEqual(self.build(fixture)["people"]["p6"]["birth"]["date"], "1941")
        for changed in ("1942", "1 FEB 1941", "1941\n2 PLAC Битки", "1941\n1 DEAT Y"):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(fixture.replace("1941", changed))
        shigaevo = self.example.replace(old, new.replace("I7931", "I7967").replace("1941", "1927"))
        self.assertEqual(self.build(shigaevo)["people"]["p6"]["birth"]["date"], "1927")
        for changed in ("1928", "1 JAN 1927", "1927\n2 PLAC Шигаево", "1927\n1 DEAT Y"):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(shigaevo.replace("1927", changed))
        for ref, year in (("I7971", "1923"), ("I7972", "1925"), ("I7973", "1928"),
                          ("I7974", "1930"), ("I7975", "1934"),
                          ("I8028", "1924"), ("I8031", "1922"), ("I8032", "1923"),
                          ("I8033", "1927"), ("I8036", "1925"), ("I8037", "1929"),
                          ("I8039", "1933"), ("I8062", "1930"), ("I8063", "1935"),
                          ("I8065", "1922"), ("I8066", "1931"), ("I8069", "1930"),
                          ("I8070", "1935"), ("I8078", "1937"), ("I8079", "1940")):
            record = new.replace("I7931", ref).replace("1941", year)
            fixture = self.example.replace(old, record)
            with self.subTest(ref=ref):
                self.assertEqual(self.build(fixture)["people"]["p6"]["birth"]["date"], year)
            for changed in (str(int(year) + 1), f"1 JAN {year}", f"{year}\n2 PLAC Первомайский", f"{year}\n1 DEAT Y"):
                with self.subTest(ref=ref, changed=changed), self.assertRaises(ValueError):
                    self.build(self.example.replace(old, record.replace(year, changed)))
        pair = ("0 @I7927@ INDI\n1 NAME Пример /Примеров/\n1 BIRT\n2 DATE 1 FEB 1925"
                "\n1 DEAT\n2 DATE 25 AUG 2012")
        fixture = self.example.replace(old, pair)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "25 AUG 2012")
        with self.assertRaises(ValueError):
            self.build(fixture.replace("25 AUG 2012", "25 AUG 2011"))

        dmitriy = pair.replace("I7927", "I7966").replace("1 FEB 1925", "1921").replace("25 AUG 2012", "30 OCT 1995")
        fixture = self.example.replace(old, dmitriy)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "30 OCT 1995")
        for changed in (dmitriy.replace("1921", "1920"), dmitriy.replace("30 OCT", "31 OCT"),
                        dmitriy.replace("I7966", "I7927")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(self.example.replace(old, changed))

        serafim = pair.replace("I7927", "I8518").replace("1 FEB 1925", "4 JAN 1923").replace("25 AUG 2012", "19 JUN 2011")
        fixture = self.example.replace(old, serafim)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "19 JUN 2011")
        for changed in (serafim.replace("1923", "1924"), serafim.replace("2011", "2012"), serafim.replace("I8518", "I7927")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(self.example.replace(old, changed))

        anatoliy = pair.replace("I7927", "I8628").replace("1 FEB 1925", "1927").replace("25 AUG 2012", "21 NOV 2014")
        fixture = self.example.replace(old, anatoliy)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "21 NOV 2014")
        for changed in (anatoliy.replace("1927", "1928"), anatoliy.replace("21 NOV", "20 NOV"),
                        anatoliy.replace("I8628", "I6630")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(self.example.replace(old, changed))

        fedor = pair.replace("I7927", "I8535").replace("1 FEB 1925", "1927").replace("25 AUG 2012", "BET 1944 AND 1945")
        fixture = self.example.replace(old, fedor)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "BET 1944 AND 1945")
        for changed in (fedor.replace("1927", "1928"), fedor.replace("1945", "1946"), fedor.replace("I8535", "I7927")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(self.example.replace(old, changed))

        petr = pair.replace("I7927", "I7954").replace("1 FEB 1925", "26 AUG 1920").replace("25 AUG 2012", "22 APR 2005")
        fixture = self.example.replace(old, petr)
        self.assertEqual(self.build(fixture)["people"]["p6"]["death"]["date"], "22 APR 2005")
        for changed in (petr.replace("1920", "1921"), petr.replace("2005", "2006"), petr.replace("I7954", "I7927")):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(self.example.replace(old, changed))

    def test_public_bookmarks_preserve_existing_ids_and_validate_redirects(self):
        records = renderer.parse(self.owner_fixture())
        ids = {person.xref: "p0" if person.xref == renderer.OWNER_XREF else f"p{i + 60}"
               for i, person in enumerate(records) if person.tag == "INDI"}
        survivor = next(value for value in ids.values() if value != "p0")
        bookmarks = {"people": ids, "redirects": {"p10": survivor}}
        tree = renderer.build_data(records, public=True, bookmarks=bookmarks)
        self.assertEqual(tree["home"], "p0")
        self.assertIn(survivor, tree["people"])
        self.assertNotIn("p10", tree["people"])
        self.assertEqual(tree["redirects"], {"p10": survivor})
        for invalid in (
            {"people": {}, "redirects": {}},
            {"people": ids, "redirects": {"p10": "p0"}},
            {"people": ids, "redirects": {"p54": survivor}},
            {"people": ids, "redirects": {survivor: survivor}},
            {"people": ids, "redirects": {"p10": "p1024"}},
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                renderer.build_data(records, public=True, bookmarks=invalid)

    def owner_fixture(self):
        registration = ("0 @I52@ INDI\n1 NAME Лев /Вымышленный/\n2 GIVN Лев\n2 SURN Вымышленный\n"
                        "2 ROMN Lev /Vymyshlenny/\n3 TYPE Cyrillic transliteration\n"
                        "3 GIVN Lev\n3 SURN Vymyshlenny\n1 SEX M\n1 BIRT\n"
                        "2 DATE 7 JUL 1999\n2 PLAC Москва\n1 FAMC @FD@\n"
                        "1 _STATUS CONFIRMED\n1 _PUBLIC Y\n1 _PUBLIC_MODE OWNER\n"
                        "0 @DM@ INDI\n1 NAME А***а /П***а/\n1 _PUBLIC Y\n1 _PUBLIC_MODE MASKED\n1 FAMS @FD@\n"
                        "0 @DF@ INDI\n1 NAME Я***в /П***в/\n1 _PUBLIC Y\n1 _PUBLIC_MODE MASKED\n1 FAMS @FD@\n"
                        "0 @FD@ FAM\n1 HUSB @DF@\n1 WIFE @DM@\n1 CHIL @I52@\n")
        return self.example.replace("0 TRLR\n", registration + "0 TRLR\n")

    def test_owner_is_public_home_and_only_explicitly_vetted_fields_are_allowed(self):
        fixture = self.owner_fixture()
        tree = self.build(fixture)
        self.assertEqual(tree["home"], "p0")
        self.assertNotIn("legacyAnchors", tree)
        owner = tree["people"][tree["home"]]
        self.assertEqual(owner["name"], "Лев Вымышленный")
        self.assertEqual(owner["birth"], {"date": "7 JUL 1999", "place": "Москва"})
        self.assertFalse(owner["masked"])
        self.assertEqual(owner["asChild"], ["f3"])
        self.assertEqual(tree["families"]["f3"]["children"], [tree["home"]])
        self.assertTrue(all(tree["people"][p]["masked"] for p in tree["families"]["f3"]["partners"]))
        for changed in (
            fixture.replace("@I52@", "@DEMO_UNAPPROVED@"),
            fixture.replace("7 JUL 1999", "6 JUL 1999"),
            fixture.replace("2 PLAC Москва", "2 PLAC Московская область"),
            fixture.replace("2 PLAC Москва", "2 PLAC Москва\n3 NOTE private"),
            fixture.replace("2 PLAC Москва", "2 PLAC Москва\n2 DATE 7 JUL 1999"),
            fixture.replace("1 SEX M\n1 BIRT\n2 DATE 7", "1 SEX M\n1 NOTE private\n1 BIRT\n2 DATE 7"),
            fixture.replace("1 FAMC @FD@", "1 FAMC @FD@\n1 SOUR @S1@"),
            fixture.replace("1 _PUBLIC_MODE OWNER", "1 _PUBLIC_MODE OWNER\n1 FAMS @DF1@"),
            fixture.replace("1 NAME Лев /Вымышленный/", "1 NAME Лев /Дубль/\n1 NAME Лев /Вымышленный/"),
            fixture.replace("1 CHIL @I52@", "1 CHIL @DEMO6@"),
            fixture.replace("1 WIFE @DM@", "1 WIFE @DEMO6@\n1 WIFE @DM@"),
            fixture.replace("0 @DF1@ FAM\n", "0 @DF1@ FAM\n1 CHIL @I52@\n"),
        ):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.build(changed)

    def test_patronymic_keeps_each_component_masked(self):
        self.assertIsNotNone(renderer.MASKED_NAME.fullmatch("В***р В***ч /Л***н/"))
        self.assertIsNone(renderer.MASKED_NAME.fullmatch("В***р Владимирович /Л***н/"))
        self.assertIsNone(renderer.MASKED_NAME.fullmatch("В***р В***ч /Лупашин/"))

    def test_masked_only_known_given_name_or_unknown_label(self):
        # Validate the accepted labels separately; the public rejection of
        # extra fields is covered by test_masks_and_nameonly_reject_extra_information.
        for label in ("Ф***н", "М***я Н***а", "Имя неизвестно"):
            self.assertIsNotNone(renderer.MASKED_NAME.fullmatch(label))
        for label in ("Феофан", "Ф***н Фамилия", "Имя неизвестно /Фамилия/"):
            self.assertIsNone(renderer.MASKED_NAME.fullmatch(label))

    def test_owner_immediate_family_stays_masked_and_out_of_name_indexes(self):
        source = ROOT / "data/public.ged"
        raw = source.read_text(encoding="utf-8")
        records = {node.xref: node for node in renderer.parse(raw) if node.tag == "INDI"}
        data = renderer.build_data(renderer.parse(raw), public=True, bookmarks=json.loads(
            (ROOT / "data/public-ids.json").read_text(encoding="utf-8")))
        for key in ("p52", "p53", "p89"):
            person = data["people"][key]
            self.assertTrue(person["masked"])
            self.assertEqual(person["status"], "confirmed")
            self.assertFalse(person["aliases"] or person["romanized"])
            self.assertEqual(person["birth"], {"date": "", "place": ""})
        masks = []
        for ref in ("@I49@", "@I50@", "@I51@", "@I53@", "@I54@", "@I57@", "@I94@"):
            record = records[ref]
            self.assertEqual(record.get("_PUBLIC_MODE"), "MASKED")
            self.assertFalse(record.first("NAME").children)
            self.assertTrue({c.tag for c in record.children} <= {"NAME", "_PUBLIC", "_PUBLIC_MODE", "FAMC", "FAMS", "_STATUS", "SEX"})
            masks.append(renderer.display_name(record.get("NAME")))
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, "must stay masked"):
                self.build(self.example.replace("@DEMO6@",ref).replace(
                    "1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875",
                    "1 NAME Зоя /Примерова/\n1 _PUBLIC_MODE NAMEONLY",
                ))
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "index.html")
            renderer.render(source, output, public=True)
            result = output.read_text(encoding="utf-8")
        directory = re.search(r'<nav [^>]+id="name-index"[^>]*>.*?</nav>', result)
        self.assertIsNotNone(directory)
        persistent_index = (ROOT / "PEOPLE.md").read_text(encoding="utf-8")
        for mask in masks:
            self.assertIn(mask, result)
            self.assertNotIn(mask, directory[0])
            self.assertNotIn(mask, persistent_index)

    def test_plain_public_index_excludes_masks_and_escapes_legacy_names(self):
        source_text = self.example.replace("1 NAME Варвара /Вымышленная/",
                                           "1 NAME Варвара & <пример> /Вымышленная/\n2 ROMN Varvara /Vymyshlennaya/")
        source_text = source_text.replace("1 NAME Зоя /Примерова/\n1 BIRT\n2 DATE 1875",
                                          "1 NAME З***я /П***а/\n1 _PUBLIC_MODE MASKED")
        with tempfile.TemporaryDirectory() as tmp:
            source, output = Path(tmp, "input.ged"), Path(tmp, "index.html")
            source.write_text(source_text, encoding="utf-8")
            renderer.render(source, output, public=True)
            result = output.read_text(encoding="utf-8")
            renderer.render(source, output, public=True, demo=True)
            demo = output.read_text(encoding="utf-8")
        directory = re.search(r'<nav [^>]+id="name-index"[^>]*>.*?</nav>', result)
        self.assertIsNotNone(directory)
        self.assertIn('href="#p1"', directory[0])
        self.assertIn("Варвара &amp; &lt;пример&gt; Вымышленная", directory[0])
        self.assertIn("Varvara Vymyshlennaya", directory[0])
        self.assertNotIn("З***", directory[0])
        self.assertNotIn('href="#p6"', directory[0])
        self.assertIn("З***", result)
        self.assertIn('name="robots" content="index,follow"', result)
        self.assertIn('name="robots" content="noindex,nofollow"', demo)
        self.assertNotIn('id="name-index"', demo)

    def test_recent_and_name_indexes_hide_uncertainty_markers_only(self):
        tree = self.build()
        tree["mode"] = "public"
        tree["people"]["p1"].update(displayName="Варвара Иванова ? (Девичья ?)",
                                    identityHint="Полезное уточнение", nameEvidence="hypothesis",
                                    surnameEvidence="hypothesis")
        tree["people"]["p2"].update(nameEvidence="hypothesis", surnameEvidence="hypothesis")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "index.html")
            renderer.render_page(tree, out, "landing", recent=["p1"])
            result = out.read_text(encoding="utf-8")
        recent = re.search(r'<nav [^>]+id="recently-added"[^>]*>.*?</nav>', result)
        directory = re.search(r'<nav [^>]+id="name-index"[^>]*>.*?</nav>', result)
        self.assertIsNotNone(recent)
        self.assertIsNotNone(directory)
        self.assertLess(recent.start(), directory.start())
        self.assertEqual(re.findall(r'href="([^"]+)"', recent[0]), ["#p1"])
        for nav in (recent[0], directory[0]):
            self.assertIn("Варвара Иванова (Девичья)", nav)
            self.assertNotIn("?", nav)
            self.assertNotIn("гипотеза", nav)
        self.assertIn("Полезное уточнение", directory[0])
        self.assertIn('"displayName":"Варвара Иванова ? (Девичья ?)"', result)
        self.assertIn('"surnameEvidence":"hypothesis"', result)

    def test_cli_build_is_deterministic_with_no_external_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = [Path(tmp, name, "index.html") for name in ("first", "second")]
            for output in (first, second):
                run = subprocess.run([sys.executable, SCRIPT, "--demo", FIXTURE, output],
                                     check=True, capture_output=True, text=True)
                self.assertIn("6 individuals and 2 family records", run.stdout)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertNotRegex(first.read_text(encoding="utf-8"), r'<(?:script|link) [^>]*(?:src|href)=')
            generated = first.read_text(encoding="utf-8")
            self.assertRegex(generated,
                             r'<footer[^>]*><a href="https://github\.com/PipeKnight/family-tree">')
            self.assertRegex(generated,
                             r'<footer[^>]*>.*<a href="https://pipeknight\.github\.io/contacts/">Связаться со мной</a></footer>')

    def test_historical_anna_is_public_without_invented_dates(self):
        raw = (ROOT / "data/public.ged").read_text(encoding="utf-8")
        bookmarks = json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8"))
        data = renderer.build_data(renderer.parse(raw), public=True, bookmarks=bookmarks)
        person = data["people"]["p162"]
        self.assertFalse(person["masked"])
        self.assertEqual(person["name"], "Анна Ивановна Лупашина")
        for field in ("birth", "death"):
            self.assertEqual(person[field], {"date": "", "place": ""})

    def test_graph_uses_recorded_sex_in_masked_and_public_records(self):
        tree = self.build((ROOT / "data/public.ged").read_text())
        self.assertTrue(any(p["sex"] == "F" for p in tree["people"].values()))
        self.assertTrue(any(p["sex"] == "M" for p in tree["people"].values()))
        self.assertTrue(any(p["masked"] and p["sex"] == "F" for p in tree["people"].values()))
        self.assertTrue(any(p["masked"] and p["sex"] == "M" for p in tree["people"].values()))


    @unittest.skipUnless(shutil.which("node"), "Node optional for JavaScript layout checks")
    def test_fixed_board_has_all_records_and_keeps_cyclic_links_distinct(self):
        template = renderer.TEMPLATE.read_text()
        layout = template[template.index("function familyBoard("):template.index("const svgNS=")]
        public = self.build((ROOT / "data/public.ged").read_text())
        js = r"""
const assert = require("node:assert/strict"); let {people,families} = MODEL;
let groups, homePerson;
LAYOUT
function regroup(){
  const todo=new Set(Object.keys(people)); groups=[];
  while(todo.size){
    const stack=[todo.values().next().value], members=[];
    for(const id of stack){
      if(!todo.delete(id))continue;
      members.push(id);
      for(const f of [...people[id].asChild,...people[id].asParent])
        stack.push(...families[f].partners,...families[f].children);
    }
    groups.push(members);
  }
}
function checkedBoard(){
  const d=familyBoard(), all=Object.keys(people);
  assert.equal(d.nodes.length,all.length);
  assert.deepEqual(new Set(d.nodes.map(p=>p.id)),new Set(all));
  for (const [i,a] of d.nodes.entries()){
    const region=d.regions[a.region];
    assert(a.x>region.x&&a.x<region.x+region.w&&a.y>region.y&&a.y<region.y+region.h);
    assert(d.nodes.slice(i+1).every(b=>a.region!==b.region||a.row!==b.row||Math.abs(a.x-b.x)>=162));
  }
  assert.equal(d.regions.length,groups.length);
  const additional=d.edges.filter(e=>!Object.hasOwn(families,e.fid));
  assert.equal(new Set(additional.map(e=>e.sourceFamily)).size,additional.length);
  assert(d.edges.length<=Object.keys(families).length+additional.length);
  for(const e of d.edges){
    assert(e.paths.every(p=>!p.includes("NaN")));
    if(e.siblingsOnly)assert.equal(e.arrows.length,0);
    const family=families[e.fid]??families[e.sourceFamily];
    assert(family);
    if(!families[e.fid]){
      const direct=d.edges.find(link=>link.fid===e.sourceFamily);
      assert(direct && e.sharedParent===family.partners[0] && e.scopeChildren.length);
      assert(e.scopeChildren.every(c=>family.children.includes(c)&&!direct.arrows.some(a=>a.child===c)));
    }
    const members=[...family.partners,...family.children,...e.arrows.map(a=>a.child)];
    assert.equal(new Set(members.map(p=>d.position.get(p).region)).size,1);
    assert(new Set(family.partners.map(p=>d.position.get(p).row)).size<=1);
  }
  return d;
}
regroup();
homePerson=MODEL.home??Object.keys(people).find(i=>people[i].masked&&people[i].asChild.length&&!people[i].asParent.length);
const d=checkedBoard();
const parents=id=>people[id].asChild.flatMap(f=>families[f].partners);
const pp=parents(homePerson), gp=pp.flatMap(parents);
assert.equal(pp.length,2);assert.equal(gp.length,4);
const row=d.position.get(homePerson).row;
for(const i of pp)assert.equal(d.position.get(i).row,row-1);
for(const i of gp)assert.equal(d.position.get(i).row,row-2);
assert(d.regions.some(r=>!r.isMain));
assert.deepEqual(d.nodes,familyBoard().nodes);
people=Object.fromEntries(["s","a","b","k","l","c","n","x","y"].map(p=>[p,{asParent:[],asChild:[]}]));
families={};homePerson="s";
function fam(id,ps,cs){families[id]={partners:ps,children:cs};ps.forEach(p=>people[p].asParent.push(id));cs.forEach(c=>people[c].asChild.push(id));}
fam("first",["s","a"],["k","l"]);fam("second",["s","b"],["c"]);
fam("cycle",["k"],["s"]);fam("p",["c"],["n"]);fam("other",["x"],["y"]);
regroup();
const cyc=checkedBoard();assert.equal(cyc.regions.length,2);
assert(cyc.position.get("n").row>cyc.position.get("c").row);
assert.equal(cyc.position.get("k").row,cyc.position.get("s").row);
"""
        subprocess.run(["node", "-"], input=js.replace("MODEL", json.dumps(public)).replace("LAYOUT", layout),
                       text=True, check=True)

    @unittest.skipUnless(shutil.which("node"), "Node optional for mixed household relationship checks")
    def test_siblings_across_two_households_do_not_imply_marriage_or_full_siblings(self):
        template = renderer.TEMPLATE.read_text()
        kin = template[template.index("function kinFor("):template.index("function kinList(")]
        script = """
const assert=require("node:assert/strict");
const families={
  f1:{partners:["p","q"],children:["a","b"],status:"confirmed",marriageRecorded:false},
  f2:{partners:["p","r"],children:["c"],status:"hypothesis",marriageRecorded:true},
  f3:{partners:[],children:["a","d"],status:"unverified",marriageRecorded:false},
  f4:{partners:["q"],children:["a"],status:"confirmed",marriageRecorded:false}
};
const people=Object.fromEntries(["p","q","r","a","b","c","d"].map(k=>[k,{asParent:[],asChild:[],sex:""}]));
people.r.sex="F";
for(const [fid,f] of Object.entries(families)){for(const p of f.partners)people[p].asParent.push(fid);for(const c of f.children)people[c].asChild.push(fid);}
FUNCTION
const {siblings,parents}=kinFor("a");
assert.deepEqual([...parents.keys()].sort(),["p","q"]);assert.deepEqual([...siblings.keys()].sort(),["b","c","d"]);
assert.deepEqual([...siblings.get("b").statuses],["confirmed"]);
assert.deepEqual([...siblings.get("d").statuses],["unverified"]);
assert.deepEqual([...siblings.get("c").statuses],["hypothesis"]);
assert.deepEqual([...siblings.get("c").qualifiers],["Возможно, через общего родителя"]);
assert.deepEqual([...kinFor("p").partners.get("q").qualifiers],["Партнёр по семейной записи"]);
assert.deepEqual([...kinFor("p").partners.get("r").qualifiers],["Жена"]);
"""
        subprocess.run(["node", "-e", script.replace("FUNCTION", 'const labelName=p=>p.displayName||p.name; const name=id=>labelName(people[id]);\n'+kin)], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node optional for co-parent card checks")
    def test_confirmed_parent_is_not_a_candidate_on_either_card(self):
        template = renderer.TEMPLATE.read_text()
        kin = template[template.index("function kinFor("):template.index("function kinList(")]
        script = """
const assert=require("node:assert/strict");
const families={
  solo:{partners:["m"],children:["c"],status:"confirmed",otherParentScope:"UNKNOWN"},
  pair:{partners:["f","m"],children:["c","d"],status:"hypothesis"},
  known:{partners:["f","m"],children:["s"],status:"confirmed",marriageRecorded:true}
};
const people=Object.fromEntries(["m","f","c","d","s"].map(id=>[id,{asParent:[],asChild:[]}]));
const name=id=>id, labelName=p=>p.name;
for(const [fid,f] of Object.entries(families)){
  for(const p of f.partners)people[p].asParent.push(fid);
  for(const c of f.children)people[c].asChild.push(fid);
}
FUNCTION
function check(child,parent,expected){
  const up=kinFor(child).parents.get(parent);
  const down=kinFor(parent).children.get(child);
  for(const link of [up,down])assert.deepEqual([...link.statuses],expected);
}
for(const order of [0,1]){
  check("c","m",["confirmed"]);
  check("c","f",["hypothesis"]);
  check("d","m",["hypothesis"]);
  check("s","f",["confirmed"]);
  assert.deepEqual([...kinFor("c").parents.get("m").qualifiers],["Второй родитель в этой записи не указан"]);
  for(const [a,b] of [["m","f"],["f","m"]]){
    const spouse=kinFor(a).partners.get(b);
    assert.deepEqual([...spouse.statuses],["confirmed"]);
    assert.deepEqual([...spouse.qualifiers],["Супруг или супруга"]);
  }
  people.c.asChild.reverse();people.m.asParent.reverse();people.f.asParent.reverse();
}
// No suppression of a separate marriage claim or of an unsupported union.
families.pair.marriageRecorded=true;
assert.equal(kinFor("m").partners.get("f").statuses.size,2);
families.pair.marriageRecorded=false;
families.known.marriageRecorded=false;
assert.equal(kinFor("m").partners.get("f").statuses.size,2);
families.known.householdChildren=["s"];
assert.equal(kinFor("s").parents.size,0);
assert.equal(kinFor("c").siblings.has("s"),false);
assert.equal(kinFor("s").household.has("m"),true);
assert.equal(kinFor("m").household.has("s"),true);
assert.equal(kinFor("m").children.has("s"),false);
for(const [kind,label] of [["adopted","Усыновление"],["foster","Воспитание"]]){
  families.known.householdRoles={s:kind};
  assert.deepEqual([...kinFor("s").household.get("m").qualifiers],[label]);
  assert.deepEqual([...kinFor("m").household.get("s").qualifiers],[label]);
  assert.equal(kinFor("s").parents.size,0);
  assert.equal(kinFor("c").siblings.has("s"),false);
}
delete families.known.householdRoles;
families.known.hypotheticalHouseholdChildren=["s"];
assert.deepEqual([...kinFor("s").household.get("m").statuses],["hypothesis"]);
assert.deepEqual([...kinFor("m").household.get("s").statuses],["hypothesis"]);
assert(kinFor("m").partners.get("f").statuses.has("confirmed"));
families.known.householdRoles={s:"foster"};
for(const [a,b] of [["m","s"],["s","m"]]){
  const member=kinFor(a).household.get(b);
  assert.deepEqual([...member.statuses],["hypothesis"]);
  assert.deepEqual([...member.qualifiers],["Воспитание"]);
}
delete families.known.householdRoles;
delete families.known.hypotheticalHouseholdChildren;
delete families.known.householdChildren;
families.pair.distinctParentage=true;
check("c","m",["confirmed","hypothesis"]);
"""
        subprocess.run(["node", "-e", script.replace("FUNCTION", kin)], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node optional for sibling card checks")
    def test_sibling_card_explains_tentative_shared_father(self):
        template = renderer.TEMPLATE.read_text()
        kin = template[template.index("function kinFor("):template.index("function kinList(")]
        script = """
const assert=require("node:assert/strict");
const families={
  f1:{partners:["p"],children:["a","b"],status:"hypothesis"},
};
const people={
  p:{asParent:["f1"],asChild:[],name:"Сафрон",sex:"M"},
  a:{asParent:[],asChild:["f1"]},
  b:{asParent:[],asChild:["f1"]},
};
FUNCTION
for(const [a,b] of [["a","b"],["b","a"]]){
  const kin=kinFor(a);
  assert.deepEqual([...kin.siblings.keys()],[b]);
  assert.deepEqual([...kin.siblings.get(b).statuses],["hypothesis"]);
  assert.deepEqual([...kin.siblings.get(b).qualifiers],["Возможный общий отец: Сафрон"]);
  assert.deepEqual([...kin.parents.keys()],["p"]);
}
"""
        subprocess.run(["node", "-e", script.replace("FUNCTION", 'const labelName=p=>p.displayName||p.name; const name=id=>labelName(people[id]);\n'+kin)], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node optional for Russian date formatting")
    def test_russian_dates_keep_gedcom_precision_and_uncertainty(self):
        template = renderer.TEMPLATE.read_text()
        localized = template[template.index("const russianMonths"):template.index("const ids =")]
        js = r"""
const assert = require("node:assert/strict");
FUNCTIONS
for(const [raw,expected] of [
  ["23 DEC 1935","23 декабря 1935"],["07 JUL 1999","7 июля 1999"],
  ["NOV 1841","ноябрь 1841"],["1898","1898"],["ABT 1874","около 1874"],
  ["CAL OCT 1874","расчётная дата: октябрь 1874"],["EST 1874","ориентировочно 1874"],
  ["BEF 1851","до 1851"],["AFT JAN 1851","после января 1851"],
  ["BET MAR 1851 AND 1860","между мартом 1851 и 1860"],
  ["FROM 1851 TO 3 AUG 1860","с 1851 по 3 августа 1860"],
  ["FROM 1851","с 1851"],["TO 1860","по 1860"],
  ["@#DJULIAN@ 1 DEC 1699/00","1 декабря 1699/00 (ст. ст.)"],
  ["BET @#DJULIAN@ 3 NOV 1851 AND 1860","между 3 ноября 1851 (ст. ст.) и 1860"],
  ["JULIAN 1200","1200 (ст. ст.)"],["@#DGREGORIAN@ 10 MAR 1850","10 марта 1850"],
  ["27 MAY 0200 BCE","27 мая 0200 до н. э."],
  ["@#DGREGORIAN@ 80B.C.","80 до н. э."],
  ["INT 1900 (косвенные данные)","предположительно 1900 (косвенные данные)"],
  ["@#DHEBREW@ 3 CSH 5660","@#DHEBREW@ 3 CSH 5660"],
  ["(после пожара)","(после пожара)"],["",""]
]) assert.equal(readableDate(raw),expected,raw);
for(const [birth,death,expected] of [
  ["1706","1785","1706 - 1785"],
  ["ABT 1874","1930","ок. 1874 - 1930"],
  ["","1785","н/д - 1785"],
  ["1742","","1742 - н/д"],
  ["","","н/д - н/д"],
  ["7 JUL 1999","2 DEC 2037","07.07.1999 - 02.12.2037"],
  ["NOV 1841","ABT 1875","11.1841 - ок. 1875"],
  ["ABT 20 JAN 1805","","ок. 20.01.1805 - н/д"],
  ["BEF 1851","BET 1852 AND 1860","до 1851 - 1852…1860"]
]){
  const person={masked:false,birth:{date:birth},death:{date:death}};
  assert.equal(boardLifeSpan(person),expected);
  assert.equal(boardLifeSpan({...person,masked:true}),"");
}
assert.equal(boardLifeSpan({masked:false,omitDeathPlaceholder:true,
  birth:{date:"10 OCT 1939"},death:{date:""}}),"10.10.1939");
assert.equal(boardLifeSpan({masked:false,omitDeathPlaceholder:true,
  birth:{date:""},death:{date:""}}),"");
assert.equal(boardLifeSpan({masked:false,omitDeathPlaceholder:true,
  birth:{date:"1939"},death:{date:"2020"}}),"1939 - 2020");
"""
        subprocess.run(["node", "-e", js.replace("FUNCTIONS", localized)], check=True)

    @unittest.skipUnless(shutil.which("node"), "Node optional for HTML navigation checks")
    def test_board_person_click_search_back_and_list_never_replace_board(self):
        # Run the built public page script and its event handlers unchanged.
        # This small DOM harness checks invariants, not CSS/browser rendering.
        js = r"""
const fs=require("node:fs"), vm=require("node:vm"), assert=require("node:assert/strict");
const html=fs.readFileSync(process.argv[1],"utf-8");
const scripts=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)];
const data=JSON.parse(scripts[0][1]), route=process.argv[2]||"/family-tree/";
const shown=id=>data.people[id].displayName||data.people[id].name;
const datedId=Object.keys(data.people).find(i=>!data.people[i].masked&&data.people[i].name!=="Галина Петровна Ломанова"&&data.people[i].birth.date&&data.people[i].death.date);
const hintExample="Архивная запись <проверить>", maidenExample="Тестовая Девичья";
assert(!/Не проверен[ао]/i.test(html));
let legacyFamily;
if(data.page==="standalone" && datedId){
  // Exercise optional metadata before or without the archival supplement.
  const demoPeer=Object.keys(data.people).find(i=>i!==datedId&&!data.people[i].masked&&data.people[i].birth.date);
  data.people[datedId].researchLinks=[{id:demoPeer,kind:"IDENTITY"}];
  data.people[demoPeer].researchLinks=[{id:datedId,kind:"IDENTITY"}];
  data.people[datedId].identityHint=hintExample;
  data.people[datedId].status="unverified";
  legacyFamily=Object.keys(data.families).find(fid=>data.families[fid].partners.length&&data.families[fid].children.length===1
    && !data.families[fid].children.includes(data.home) && !data.families[fid].partners.includes(data.home));
  assert(legacyFamily);
  data.families[legacyFamily].status="unverified";
  data.people[datedId].nameEvidence="hypothesis";
  data.people[datedId].maidenNames=[maidenExample,maidenExample.toLowerCase(),""];
  data.people[datedId].aliases.push(maidenExample);
}
for (const cw of [390,1280]){
  const byid=new Map(), listeners={};
  class N {
    constructor(tag){this.tagName=tag;this.children=[];this.style={};this.dataset={};this.events={};this.attr={};this.value="";this.classList={add(){},remove(){}};this.scrollTo(0,0);}
    setAttribute(k,v){this.attr[k]=v}getAttribute(k){return this.attr[k]}removeAttribute(k){delete this.attr[k]}
    append(...ns){for(const n of ns){if(n.tagName==="frag")this.children.push(...n.children);else this.children.push(n)}}
    replaceChildren(...ns){this.children=[];this.append(...ns)}addEventListener(k,f){(this.events[k]??=[]).push(f)}
    emit(k,e={}){this["on"+k]?.(e);for(const f of this.events[k]??[])f(e)}
    querySelector(tag){for(const c of this.children){if(c.tagName===tag)return c;const d=c.querySelector(tag);if(d)return d;}return null;}
    focus(){}scrollTo(x,y){this.scrollLeft=x;this.scrollTop=y}
  }
  for(const m of html.matchAll(/\bid="([^"]+)"/g))byid.set(m[1],new N("x"));
  const get=id=>byid.get(id), click=id=>get(id).emit("click",{preventDefault(){}});
  get("tree-data").textContent=JSON.stringify(data);get("stage").clientWidth=cw;get("stage").clientHeight=510;
  const location=new URL(route,"https://demo.invalid");
  const change=v=>{location.href=new URL(v,location)};
  const history={pushState(a,b,v){change(v)},replaceState(a,b,v){change(v)}};
  const document={getElementById:get,createElement:n=>new N(n),createElementNS:(ns,n)=>new N(n),createDocumentFragment:()=>new N("frag")};
  const window={addEventListener(k,f){listeners[k]=f}};
  const context=vm.createContext({document,window,history,location,console,URLSearchParams});
  vm.runInContext(scripts[1][1],context);
  const home=data.home??Object.keys(data.people).find(i=>data.people[i].masked&&data.people[i].asChild.length&&!data.people[i].asParent.length);
  const profile=get("profile"), active=()=>profile.children.map(c=>c.dataset.person);
  const oldURL=new URL(route,"https://demo.invalid");
  const redirect=data.redirects?.[oldURL.hash.slice(1)];
  if(redirect){
    assert.equal(location.hash,"#"+redirect);
    assert.equal(location.pathname,oldURL.pathname);
    assert.equal(location.search,oldURL.search);
    if(data.page==="list"){
      assert(active().includes(redirect));
      assert.equal(profile.children[0].querySelector("h2").textContent,shown(redirect));
    }else{
      assert.equal(get("detail-content").querySelector("h3").textContent,shown(redirect));
    }
    continue;
  }
  if(data.page==="list"){
    const original=new URL(route,"https://demo.invalid");
    const q=original.searchParams.get("q");
    assert(get("tree-panel").hidden&&!get("finder").hidden);
    assert.equal(get("results").children.length,0);
    assert.equal(get("tree-mode").getAttribute("href"),"../tree/#p0");
    if(q){
      assert.equal(get("query").value,q);
      assert(active().length>0&&!active().includes(home));
      assert(profile.children.every(c=>c.tagName==="article"&&c.querySelector("h2")&&c.children.some(k=>k.className==="kin-list")));
      // The Cyrillic query also finds patronymics recorded only as search aliases.
      const matchesName=name=>name.toLowerCase().includes(q.toLowerCase());
      const expected=Object.keys(data.people).filter(id=>{
        const p=data.people[id];
        return [p.name,...p.aliases,...p.maidenNames].some(matchesName);
      });
      assert.deepEqual(active().sort(),expected.sort());
      for(const card of profile.children){
        assert.equal(card.querySelector("h2").textContent,shown(card.dataset.person));
        assert(card.children[0].children.some(row=>matchesName(row.textContent||"")));
      }
      assert(get("name-index").hidden);
      get("query").value="zz-no-results-zz";get("query").emit("input");
      assert.deepEqual(active(),[]);assert(get("list-panel").hidden);assert(get("name-index").hidden);
      assert.equal(location.searchParams.get("q"),"zz-no-results-zz");
    }else{
      assert.deepEqual(active(),[]);assert(get("list-panel").hidden);assert(!get("name-index").hidden);
      assert.equal(location.hash,original.hash);
    }
    get("query").value="";get("query").emit("input");
    assert.deepEqual(active(),[]);assert(!get("name-index").hidden);assert(!location.search);
    continue;
  }
  const relatives=id=>data.people[id].asChild.flatMap(f=>data.families[f].partners);
  const [mum,dad]=relatives(home), grandparents=relatives(dad);
  const grandmother=grandparents.find(id=>data.people[id].sex==="F");
  // The full-board interaction checks deliberately opt into all detached records.
  const mainScope=get("scope-main"), surnameScope=get("scope-surnames"), allScope=get("scope-all");
  assert.equal(mainScope.getAttribute("aria-pressed"),"true");
  assert.equal(allScope.getAttribute("aria-pressed"),"false");
  const nodeIDs=()=>get("people").children.map(n=>n.dataset.person);
  const initiallyVisible=nodeIDs();
  const mainGroup=vm.runInContext("groups[groupByPerson.get(homePerson)]",context);
  assert.deepEqual(initiallyVisible.slice().sort(),Array.from(mainGroup).sort());
  assert(initiallyVisible.length>0&&initiallyVisible.length<Object.keys(data.people).length);
  assert.equal(get("graph-count").textContent,"На схеме: "+initiallyVisible.length+" из "+Object.keys(data.people).length);
  surnameScope.emit("click");
  assert.equal(mainScope.getAttribute("aria-pressed"),"false");
  assert.equal(surnameScope.getAttribute("aria-pressed"),"true");
  const surnameIDs=nodeIDs(), surnameSet=new Set(surnameIDs);
  assert(initiallyVisible.every(id=>surnameSet.has(id)));
  const expectedSurnames=vm.runInContext("groups.flatMap((g,i)=>matchingBoardGroups.has(i)?g:[])",context);
  assert.deepEqual(surnameIDs.slice().sort(),Array.from(expectedSurnames).sort());
  allScope.emit("click");
  assert.equal(surnameScope.getAttribute("aria-pressed"),"false");
  assert.equal(allScope.getAttribute("aria-pressed"),"true");
  const allIDs=nodeIDs();
  assert(surnameIDs.every(id=>allIDs.includes(id)));
  const cards=get("people").children, edges=get("wires").children;
  const coords=()=>cards.map(n=>[n.dataset.person,n.style.left,n.style.top]);
  const snapshot=coords(), byPerson=id=>cards.find(n=>n.dataset.person===id);
  function fixed(){
    assert.equal(get("people").children,cards);assert.equal(get("wires").children,edges);
    assert.deepEqual(coords(),snapshot);assert(relatives(mum).every(p=>byPerson(p)));
  }
  assert.equal(cards.length,Object.keys(data.people).length);
  const oldBookmark=new URL(route,"https://demo.invalid").hash==="#p54";
  assert.equal(location.hash,oldBookmark?"#p54":"#"+home);
  if(oldBookmark){
    assert(!cards.some(card=>card.getAttribute("aria-current")==="true"));
    assert(get("graph-details").hidden);
    click("home");assert.equal(location.hash,"#p0");
    assert.equal(byPerson(home).getAttribute("aria-current"),"true");fixed();
  }
  assert(get("list-panel").hidden&&!get("tree-panel").hidden&&get("graph-details").hidden);
  assert(byPerson(grandmother));
  if(data.page!=="standalone"){
    const path=(data.page==="landing"?"":"../");
    assert.equal(get("tree-mode").getAttribute("href"),path+"tree/#p0");
    assert.equal(get("list-mode").getAttribute("href"),path+"list/#"+home);
    byPerson(grandmother).emit("click");
    assert.equal(get("list-mode").getAttribute("href"),path+"list/#"+grandmother);
    continue;
  }
  if(data.home){
    const maria=Object.keys(data.people).find(id=>data.people[id].name==="Мария Григорьевна Ломанова");
    assert(maria);
    assert.equal(byPerson(maria).children.find(n=>n.className==="n-name").textContent,
      "Мария Григорьевна Ломанова (Горшкова)");
    const owner=data.people[data.home];
    assert(!owner.masked);
    assert(relatives(home).every(id=>data.people[id].masked));
    const siblings=owner.asChild.flatMap(f=>data.families[f].children).filter(id=>id!==home);
    assert.equal(siblings.length,1);
    const [sibling]=siblings;
    for (const id of [...relatives(home),sibling]){
      const p=data.people[id];
      assert(p.masked);assert(["","F","M"].includes(p.sex));assert.deepEqual(p.aliases,[]);assert.deepEqual(p.romanized,[]);
      assert.deepEqual(p.birth,{date:"",place:""});assert.deepEqual(p.death,{date:"",place:""});
    }
    assert.deepEqual(byPerson(home).children.filter(n=>n.className==="node-date")
      .map(n=>n.textContent),["07.07.1999"]);
    for(const id of [...relatives(home),sibling])
      assert(!byPerson(id).children.some(n=>n.className==="node-date"));
    byPerson(home).emit("click");
    assert(get("detail-content").children.some(n=>n.textContent==="Рождение: 7 июля 1999 · Москва"));
    const grandma=Object.keys(data.people).find(id=>data.people[id].name==="Галина Петровна Ломанова");
    const livingGrandma=Object.keys(data.people).find(id=>data.people[id].name==="Валентина Ивановна Лупашина");
    assert(grandma && livingGrandma);
    assert.equal(data.people[grandma].deathRecorded,true);
    assert.equal(data.people[grandma].death.date,"2 NOV 2013");
    assert.deepEqual(byPerson(grandma).children.filter(n=>n.className==="node-date")
      .map(n=>n.textContent),["23.12.1935 - 02.11.2013"]);
    assert.deepEqual(byPerson(livingGrandma).children.filter(n=>n.className==="node-date")
      .map(n=>n.textContent),["10.10.1939"]);
    byPerson(grandma).emit("click");
    assert(get("detail-content").children.some(n=>n.textContent==="Смерть: 2 ноября 2013"));
    byPerson(home).emit("click");
    const siblingLink=findKin(get("detail-content"),"siblings",sibling);
    assert(siblingLink);siblingLink.emit("click",{preventDefault(){}});
    assert.equal(location.hash,"#"+sibling);
    assert.equal(get("detail-content").querySelector("h3").textContent,shown(sibling));
    assert(!get("detail-content").children.some(n=>/^(Рождение|Смерть):/.test(n.textContent||"")));
    byPerson(home).emit("click");
    click("show-profile");
    assert(profile.children[0].children[0].children.some(n=>n.textContent==="Рождение: 7 июля 1999 · Москва"));
    get("query").value="июля 1999";get("query").emit("input");
    assert(profile.children.some(c=>c.querySelector("h2").textContent===owner.name));
    get("query").value="";get("query").emit("input");
    click("tree-mode");click("home");
  }
  assert(datedId,"public data should have at least one recorded birth and death date");
  const dated=data.people[datedId], dNode=byPerson(datedId);
  assert(dNode.getAttribute("aria-label").includes("гипотеза"));
  assert(dNode.children.some(n=>n.className==="chip"&&n.children.some(q=>q.className==="question")));
  assert(edges.find(e=>e.getAttribute("data-family")===legacyFamily).children
    .some(n=>n.getAttribute("class")==="wire hypothesis"));
  assert(edges.some(e=>e.children.some(n=>n.getAttribute("class")==="wire confirmed")));
  const f=data.families[legacyFamily], child=f.children[0];
  byPerson(child).emit("click");
  const tentativeParent=findKin(get("detail-content"),"parents",f.partners[0]).querySelector("small");
  assert(tentativeParent.textContent.includes("? Гипотеза"));
  click("home");
  const localDate=value=>vm.runInContext("readableDate("+JSON.stringify(value)+")",context);
  const birthLabel="Рождение: "+localDate(dated.birth.date), deathLabel="Смерть: "+localDate(dated.death.date);
  const dateLabels=n=>n.children.filter(c=>c.className==="node-date"||c.className==="summary-date").map(c=>c.textContent);
  const lifespan=vm.runInContext("boardLifeSpan("+JSON.stringify(dated)+")",context);
  assert.deepEqual(dateLabels(dNode),[lifespan]);
  assert(!dateLabels(dNode)[0].includes("Рождение:"));
  assert(!dateLabels(dNode)[0].includes("Смерть:"));
  const bothUnknown=Object.keys(data.people).find(id=>!data.people[id].masked
    && !data.people[id].birth.date && !data.people[id].death.date);
  assert(bothUnknown);
  assert.deepEqual(dateLabels(byPerson(bothUnknown)),["н/д - н/д"]);
  assert(dNode.getAttribute("aria-label").includes(deathLabel));
  click("search-toggle");
  get("query").value=localDate(dated.death.date);get("query").emit("input");
  const summary=get("results").children.map(li=>li.children[0]).find(b=>b.children[0].textContent===shown(datedId)&&dateLabels(b).includes(deathLabel));
  assert(summary);assert.deepEqual(dateLabels(summary),[birthLabel,deathLabel]);
  assert(summary.children.some(n=>n.className==="sr-only"&&n.textContent==="Гипотеза"));
  const maidenLabel="Девичье имя: "+maidenExample;
  assert(summary.children.some(n=>n.className==="maiden-name"&&n.textContent===maidenLabel));
  get("query").value=maidenExample;get("query").emit("input");
  const maidenHit=get("results").children.map(li=>li.children[0]).find(b=>b.children[0].textContent===shown(datedId));
  assert(maidenHit);
  const hint=hintExample+" · Отчество указано предположительно";
  assert(maidenHit.children.some(n=>n.className==="identity-hint"&&n.textContent===hint));
  maidenHit.emit("click");
  assert(get("detail-content").children.some(n=>n.className==="badge hypothesis"&&n.textContent==="? Гипотеза"));
  assert(get("detail-content").children.some(n=>n.textContent?.startsWith(deathLabel)));
  assert(get("detail-content").children.some(n=>n.className==="identity-hint"&&n.textContent===hint));
  click("show-profile");
  const details=profile.children[0].children[0].children;
  assert(details.some(n=>n.className==="badge hypothesis"&&n.textContent==="? Гипотеза"));
  assert(details.some(n=>n.textContent?.startsWith(deathLabel)));
  assert(details.some(n=>n.className==="identity-hint"&&n.textContent===hint));
  assert(details.some(n=>n.className==="maiden-name"&&n.textContent===maidenLabel));
  assert(!details.some(n=>n.textContent?.startsWith("Другие имена:")&&n.textContent.includes(maidenExample)));
  click("tree-mode");click("home");fixed();
  click("larger");const scale=get("scale").textContent;
  byPerson(grandmother).emit("click");
  assert.equal(location.hash,"#"+grandmother);assert.equal(get("scale").textContent,scale);
  assert(!get("graph-details").hidden);fixed();
  function findKin(host,key,id){
    const secs=host.children.find(n=>n.className==="kin-list").children;
    assert.deepEqual(secs.map(n=>n.dataset.kin).filter(k=>k!=="research").sort(),["children","parents","partners","siblings"]);
    const sec=secs.find(n=>n.dataset.kin===key), ul=sec.querySelector("ul");
    return ul?.children.map(n=>n.querySelector("a")).find(n=>n.getAttribute("href").endsWith("#"+id));
  }
  const go=a=>{assert(a);a.emit("click",{preventDefault(){}});};
  const h3=()=>get("detail-content").querySelector("h3").textContent;
  const peer=data.people[datedId].researchLinks[0].id;
  byPerson(datedId).emit("click");
  const hintLink=findKin(get("detail-content"),"research",peer);
  assert.equal(hintLink.querySelector("small").textContent,"Возможное совпадение записей · ? Гипотеза");
  go(hintLink);assert.equal(h3(),shown(peer));fixed();
  click("show-profile");go(findKin(profile.children[0],"research",datedId));
  assert.equal(profile.querySelector("h2").textContent,shown(datedId));
  click("tree-mode");byPerson(grandmother).emit("click");
  go(findKin(get("detail-content"),"children",dad));
  assert.equal(h3(),shown(dad));assert.equal(location.hash,"#"+dad);
  assert(!get("graph-details").hidden&&get("list-panel").hidden);assert.equal(get("scale").textContent,scale);fixed();
  go(findKin(get("detail-content"),"parents",grandmother));
  assert.equal(h3(),shown(grandmother));fixed();
  const otherGp=grandparents.find(g=>g!==grandmother);
  go(findKin(get("detail-content"),"partners",otherGp));
  assert.equal(h3(),shown(otherGp));fixed();
  click("show-profile");go(findKin(profile.children[0],"children",dad));
  assert.equal(get("profile").querySelector("h2").textContent,shown(dad));
  assert(!get("list-panel").hidden&&get("tree-panel").hidden);click("tree-mode");
  assert.equal(h3(),shown(dad));assert.equal(get("scale").textContent,scale);fixed();
  // Both click directions use the actual published sibling group, independent of order.
  const sample=Object.values(data.families).find(f=>f.children.length>=2);
  const [a,b]=sample.children;byPerson(a).emit("click");go(findKin(get("detail-content"),"siblings",b));
  assert.equal(h3(),shown(b));go(findKin(get("detail-content"),"siblings",a));fixed();
  location.hash="#"+home;listeners.popstate();assert.equal(byPerson(home).getAttribute("aria-current"),"true");fixed();
  const island=Object.keys(data.people).find(id=>!data.people[id].asChild.length&&!data.people[id].asParent.length);
  click("search-toggle");get("query").value=data.people[island].name;get("query").emit("input");
  assert(get("results").children.length);
  const result=get("results").children.map(li=>li.children[0]).find(b=>b.children[0].textContent===shown(island));
  assert(result);result.emit("click");
  assert.equal(location.hash,"#"+island);assert.equal(get("scale").textContent,scale);fixed();
  click("fit");assert.notEqual(scale,get("scale").textContent);fixed();
  click("home");assert.equal(location.hash,"#"+home);assert(get("graph-details").hidden);fixed();
  byPerson(grandmother).emit("click");
  click("list-mode");assert(!get("list-panel").hidden&&get("tree-panel").hidden);assert.deepEqual(active(),[grandmother]);
  assert.equal(profile.querySelector("h2").textContent,shown(grandmother));
  click("tree-mode");assert(get("list-panel").hidden&&!get("tree-panel").hidden);assert.equal(location.hash,"#"+grandmother);fixed();
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp, "index.html")
            renderer.render(ROOT / "data/public.ged", out, public=True)
            subprocess.run(["node", "-e", js, str(out)], check=True)
            renderer.render(ROOT / "data/public.ged", out, public=True, site=True)
            redirects = renderer.build_data(
                renderer.parse((ROOT / "data/public.ged").read_text(encoding="utf-8")),
                public=True,
                bookmarks=json.loads((ROOT / "data/public-ids.json").read_text(encoding="utf-8")),
            ).get("redirects", ())
            cases = [
                (out.parent / route / "index.html", f"/family-tree/{route}#{legacy}")
                for legacy in redirects for route in ("", "tree/", "list/")
            ]
            cases.extend([
                (out, "/family-tree/#p54"),
                (out.parent / "tree/index.html", "/family-tree/tree/#p0"),
                (out.parent / "tree/index.html", "/family-tree/tree/#p54"),
                (out.parent / "list/index.html", "/family-tree/list/"),
                (out.parent / "list/index.html", "/family-tree/list/?q=Антон"),
                (out.parent / "list/index.html", "/family-tree/list/#p54"),
            ])
            # Independent read-only renders. Keep each Node process isolated and
            # report failures from the unittest thread, including the original URL.
            with ThreadPoolExecutor(max_workers=2) as pool:
                checks = [
                    pool.submit(subprocess.run, ["node", "-e", js, str(path), route], check=True)
                    for path, route in cases
                ]
                for (path, route), check in zip(cases, checks):
                    with self.subTest(path=path, route=route):
                        check.result()


if __name__ == "__main__":
    unittest.main()
