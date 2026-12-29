"""Reconcile the Chernozerye index with previously identified 1917 images."""

import csv
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "https://ais.arhivpnz.ru/Pages/ThemeCatalog/ThemeCatalog.aspx"
# Из прочитанных листов в penza-two-villages-1917.ru.md.
# Позиция, фамилия, файл, номер хозяйства. Порядок однофамильцев
# сверяется по всей группе, без подбора порядка под отдельные строки.
CHECKS = [
    (159857, "Куршев", 301, 107),
    (159858, "Куршева", 116, 433),
    (159859, "Курышев", 378, 104),
    (159864, "Лупашин", 359, 340),
    (159865, "Лупашин", 228, 325),
    (159866, "Лупашин", 298, 268),
    (159867, "Лупашин", 31, 224),
    (159868, "Лупашин", 297, 269),
    (159869, "Лупашин", 138, 320),
]


def read_index():
    seen = set()
    for line in (HERE / "chernozerye-1917-index.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        name, entries = line.split(" | ")
        for entry in entries.split(", "):
            match = re.fullmatch(r"(\d+)(?: \(д\. (\d+)\))?", entry)
            if not match:
                raise ValueError(entry)
            node = int(match[1])
            if node in seen:
                raise ValueError(f"Дубль NodeId {node}")
            seen.add(node)
            yield node, name.split(" → ")[0], int(match[2] or 3688)


def build():
    index = list(read_index())
    outside = [(k, d) for k, _, d in index if d != 3688]
    cards = [(k, s) for k, s, d in index if d == 3688]
    if outside != [(262564, 3689)] or sorted(k for k, _ in cards) != list(range(262071, 262555)):
        raise ValueError("Изменился состав дел 3688 и 3689")
    offset = min(k for k, _ in cards) - 1
    # Отсчёт внутри отрезка ограничен двумя прочитанными позициями.
    start = cards.index((262371, "Куршев"))
    block = cards[start:start + 13]
    checked = {}
    for pos, expected, frame, household in CHECKS:
        node, surname = block[pos - 159857]
        if surname != expected or node - offset != frame:
            raise ValueError(f"Расхождение с выпиской в позиции {pos}")
        checked[node] = (pos, household)
    if len(checked) != len(CHECKS):
        raise ValueError("Повтор проверенного кадра")
    result = []
    for node, surname in sorted(cards):
        pos, household = checked.get(node, ("", ""))
        result.append((node, surname, f"{node-offset:08d}.jpg",
                       "по выписке" if pos else "расчёт", pos, household,
                       f"{BASE}?NodeId={node}&NodeType=9"))
    return result


if __name__ == "__main__":
    rows = build()
    with (HERE / "chernozerye-1917-frames.tsv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(("NodeId", "фамилия_указателя", "файл", "основание_номера_файла",
                         "позиция_по_выписке", "хозяйство_по_выписке", "карточка_АИС"))
        writer.writerows(rows)
