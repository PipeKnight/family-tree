"""Построить таблицу кадров только для выборки Базарной Кеньши из ГАПО 158/3/2622."""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
CARD = "https://ais.arhivpnz.ru/Pages/ThemeCatalog/ThemeCatalog.aspx?NodeId={}&NodeType=9"

# Позиция тематического указателя и имя файла по прежним выпискам с изображений.
# Номер файла не означает номер архивного листа или номер крестьянского двора.
CHECKS = {
    # research/penza-two-villages-1917.ru.md, листы Лупашиных и Хохловых
    1792: 111, 1793: 113, 1794: 129, 1795: 128, 1796: 102, 1797: 120, 1798: 124,
    2037: 98, 2038: 99, 2039: 115, 2040: 122, 2041: 96, 2042: 109,
    # Там же, сверка с заёмщиками 1897 года, и SOURCES.ru.md, ПН-38
    1704: 22, 1790: 321, 1849: 530, 1850: 479,
    # research/penza-lupashin-efimov-households.ru.md
    1609: 269, 1861: 477, 1862: 483, 1863: 478, 1864: 484, 2070: 380, 2073: 320,
    # data/public.ged, источники трёх дворов Храбсковых
    2044: 236, 2045: 298, 2046: 237,
    # SOURCES.ru.md, Шабалкин
    2065: 293,
}


def rows(filename):
    for line in (HERE / filename).read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            yield line


def main():
    names = {}
    for line in rows("1917-index.txt"):
        surname, intervals = line.rsplit(" ", 1)
        for interval in intervals.split(","):
            ends = list(map(int, interval.split("-")))
            for pos in range(ends[0], ends[-1] + 1):
                if pos in names:
                    raise ValueError(f"Две фамилии в позиции {pos}")
                names[pos] = surname

    cards = {}
    for line in rows("1917-card-ids.tsv"):
        if not line[0].isdigit():
            continue
        pos, node = map(int, line.split())
        if pos in cards:
            raise ValueError(f"Повтор позиции {pos}")
        cards[pos] = node
    if names.keys() != cards.keys() or len(cards) != 542:
        raise ValueError("Исходные указатели расходятся или изменился охват")
    subset = {p: n for p, n in cards.items() if 1550 <= p <= 2092}
    if len(subset) != 516 or len(set(subset.values())) != 516:
        raise ValueError("Проверить состав выборки дела 2622")
    offsets = {subset[p] - frame for p, frame in CHECKS.items()}
    if len(offsets) != 1:
        raise ValueError("Разности в контрольных строках расходятся")
    offset = offsets.pop()

    with (HERE / "1917-2622-frames.csv").open("w", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["Позиция", "Фамилия в указателе", "NodeId", "Файл по выписке",
                         "Файл для проверки", "Карточка ГАПО"])
        for pos, node in sorted(subset.items(), key=lambda item: item[1]):
            filename = f"{node - offset:08}.JPG"
            writer.writerow([pos, names[pos], node, filename if pos in CHECKS else "",
                             "" if pos in CHECKS else filename, CARD.format(node)])


if __name__ == "__main__":
    main()
