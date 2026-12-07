"""Publish the 1917 Chernozerye surname index from the reviewed public export."""
from collections import Counter
from html import escape
from pathlib import Path
import re
from string import Template

from render_kensha_surnames import CHERNOZERYE, ROOT, surname_styles

SOURCE = ROOT / "research" / "penza-surnames" / "chernozerye-1917-index.txt"
AIS_CARD = "https://ais.arhivpnz.ru/Pages/ThemeCatalog/ThemeCatalog.aspx?NodeId={}&amp;NodeType=9"
NAME = r"[А-ЯЁа-яё]+(?:-[А-ЯЁа-яё]+)*"


def load_cards(source):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Missing or linked public Chernozerye index")
    groups, used = {}, set()
    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        label, ids = map(str.strip, line.split("|"))
        forms = re.fullmatch(rf"({NAME})(?: → ({NAME}))?", label)
        if not forms:
            raise ValueError(f"Invalid surname label: {label}")
        original, grouped = forms.groups()
        cards = groups.setdefault(grouped or original, [])
        for token in ids.split(","):
            match = re.fullmatch(r"(\d{6})(?: \(д\. (3689)\))?", token.strip())
            if not match:
                raise ValueError(f"Invalid card identifier: {token}")
            node, file = match.groups()
            if node in used:
                raise ValueError(f"Duplicate archive card: {node}")
            used.add(node)
            cards.append((int(file or 3688), node, original))
    return groups


def render_chernozerye(site_dir):
    groups = load_cards(SOURCE)
    totals = Counter(file for cards in groups.values() for file, _, _ in cards)
    if totals != {3688: 484, 3689: 1} or len(groups) != 180 or len(groups.get("Лупашин", [])) != 6:
        raise ValueError("Recheck the article and notes if the reviewed export changes")
    rows, alphabet = [], []
    last_letter = None
    for name in sorted(groups, key=lambda value: (value.casefold().replace("ё", "е"), value)):
        cards = groups[name]
        letter = name[0].upper().replace("Ё", "Е")
        prefix = ""
        if letter != last_letter:
            alphabet.append(f'<a href="#буква-{letter}">{letter}</a>')
            prefix = f'<span id="буква-{letter}" tabindex="-1"></span>'
            last_letter = letter
        anchor = escape("фамилия-" + name.casefold(), quote=True)
        label = f'<a href="#лупашины">{escape(name)}</a>' if name == "Лупашин" else escape(name)
        variants = sorted({original for _, _, original in cards} - {name})
        if variants:
            label += " / " + " / ".join(map(escape, variants))
        locations = []
        for file in sorted({file for file, _, _ in cards}):
            links = ", ".join(
                f'<a href="{AIS_CARD.format(node)}" title="{escape(original, quote=True)}">{node}</a>'
                for card_file, node, original in sorted(cards) if card_file == file
            )
            locations.append(f"д. {file}: {links}")
        cells = "; ".join(locations)
        rows.append(f'<tr id="{anchor}"><th scope="row">{prefix}{label}</th>'
                    f'<td>{len(cards)}</td><td>{cells}</td></tr>')
    page = Template(Path(__file__).with_name("chernozerye-surnames.html").read_text(encoding="utf-8"))
    route = site_dir / "chernozerye" / "familii-1917"
    route.mkdir(parents=True, exist_ok=True)
    (route / "index.html").write_text(page.substitute(
        count=sum(totals.values()), groups=len(groups), canonical=CHERNOZERYE,
        alphabet=" ".join(alphabet), rows="\n".join(rows), styles=surname_styles(),
    ), encoding="utf-8")
