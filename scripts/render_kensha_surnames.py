"""Render the published 1917 index as HTML; keep census cards distinct from households."""
from collections import Counter
from html import escape
from pathlib import Path
import re
from string import Template
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
POSITIONS = ROOT / "research" / "penza-kensha-data" / "1917-index.txt"
CARD_IDS = POSITIONS.with_name("1917-card-ids.tsv")
CARD_URL = "https://ais.arhivpnz.ru/Pages/ThemeCatalog/ThemeCatalog.aspx?NodeId={}&amp;NodeType=9"
ARTICLE = "https://pipeknight.github.io/family-tree/kensha/"
ROUTE = "familii-1917"
INDEX = f"{ARTICLE}{ROUTE}/"
CHERNOZERYE = "https://pipeknight.github.io/family-tree/chernozerye/familii-1917/"
FILES = ((940, 1549, 2621), (1550, 2092, 2622), (2216, 2216, 2624))


def file_for(position):
    for low, high, file in FILES:
        if low <= position <= high:
            return file
    raise ValueError(f"Unknown archival range at index position {position}")


def load_positions(source):
    groups, used = {}, set()
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        name, ranges = line.split()
        if not re.fullmatch(r"—|[А-ЯЁа-яё]+(?:-[А-ЯЁа-яё]+)*", name) or name in groups:
            raise ValueError(f"Invalid or duplicate surname label: {name}")
        positions = []
        for number_range in ranges.split(","):
            start, end = map(int, number_range.split("-", maxsplit=1)) if "-" in number_range else (
                int(number_range), int(number_range)
            )
            if start > end:
                raise ValueError(f"Invalid range: {number_range}")
            for position in range(start, end + 1):
                file_for(position)
                if position in used:
                    raise ValueError(f"Duplicate index position {position}")
                used.add(position)
                positions.append(position)
        groups[name] = sorted(positions)
    return groups


def load_card_ids(source, expected_positions):
    cards, used = {}, set()
    if source.is_symlink() or not source.is_file():
        raise ValueError("Missing or linked AIS card map")
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not re.fullmatch(r"[0-9]{6}\t[1-9][0-9]*", line):
            raise ValueError(f"Invalid AIS card mapping: {line!r}")
        position, card = map(int, line.split("\t"))
        if position in cards or card in used:
            raise ValueError(f"Duplicate AIS position or card: {line!r}")
        cards[position] = card
        used.add(card)
    if cards.keys() != set(expected_positions):
        raise ValueError("AIS card map does not cover exactly the published positions")
    return cards


def position_link(position, cards):
    return f'<a href="{CARD_URL.format(cards[position])}">{position:06}</a>'


def number(value):
    return f"{value:,}".replace(",", " ")


def surname_styles():
    return Path(__file__).with_name("surname-index.css").read_text(encoding="utf-8")


def render_surnames(site_dir):
    if POSITIONS.is_symlink() or not POSITIONS.is_file():
        raise ValueError("Missing or linked public source for the Kensha surname index")
    groups = load_positions(POSITIONS)
    unnamed = groups.pop("—", [])
    all_positions = [position for xs in groups.values() for position in xs] + unnamed
    cards = load_card_ids(CARD_IDS, all_positions)
    totals = Counter(map(file_for, all_positions))
    rows = []
    last_letter = None
    alphabet = []
    for name in sorted(groups, key=lambda text: (text.casefold().replace("ё", "е"), text)):
        positions = groups[name]
        letter = name[0].upper().replace("Ё", "Е")
        anchor = "фамилия-" + name.casefold()
        prefix = ""
        if letter != last_letter:
            alphabet.append(f'<a href="#буква-{letter}">{letter}</a>')
            prefix = f'<span id="буква-{letter}" tabindex="-1"></span>'
            last_letter = letter
        rendered_name = escape(name)
        if name == "Лупашин":
            rendered_name = '<a href="#лупашины">Лупашин / Лупашина</a>'
        by_file = {}
        for position in positions:
            by_file.setdefault(file_for(position), []).append(position)
        locations = "; ".join(
            f"д. {file}: {", ".join(position_link(value, cards) for value in values)}" for file, values in sorted(by_file.items())
        )
        rows.append(
            f'<tr id="{escape(anchor, quote=True)}"><th scope="row">{prefix}{rendered_name}</th>'
            f'<td>{len(positions)}</td><td>{locations}</td></tr>'
        )
    figures = ", ".join(f"д. {file} — {total}" for file, total in sorted(totals.items()))
    if len(unnamed) != 1 or groups.get("Лупашин") != list(range(1792, 1799)):
        raise ValueError("Update the text and the reviewed Lupashin examples if their positions change")
    page = Template(Path(__file__).with_name("kensha-surnames.html").read_text(encoding="utf-8"))
    route = site_dir / "kensha" / ROUTE
    route.mkdir(parents=True, exist_ok=True)
    (route / "index.html").write_text(page.substitute(
        count=number(len(all_positions)),
        named=number(len(all_positions) - len(unnamed)),
        groups=number(len(groups)),
        archive_totals=figures,
        missing=position_link(unnamed[0], cards),
        **{f"card_{position}": position_link(position, cards) for position in groups["Лупашин"]},
        alphabet=" ".join(alphabet),
        rows="\n".join(rows),
        canonical=INDEX,
        styles=surname_styles(),
    ), encoding="utf-8")


def render_sitemap(site_dir):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for canonical in (ARTICLE, INDEX, CHERNOZERYE):
        ET.SubElement(ET.SubElement(root, "url"), "loc").text = canonical
    ET.indent(root)
    ET.ElementTree(root).write(site_dir / "sitemap.xml", encoding="utf-8", xml_declaration=True)
