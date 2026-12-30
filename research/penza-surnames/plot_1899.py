"""Rebuild the working surname chart for RGIA 592/22/1069, ff. 2v–8."""
from collections import Counter
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from plot import read_chernozerye

ROOT = Path(__file__).resolve().parent
BLUE, OCHRE, INK = "#426880", "#A4601D", "#192F3B"


def read_rows():
    with (ROOT / "chernozerye-1899-index.tsv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file, delimiter="\t"))
    with (ROOT / "chernozerye-1899-count.csv").open(encoding="utf-8") as file:
        sheets = list(csv.reader(file))[1:]
    positions = {}
    for folio, _, _, first, last, gap, count, _ in sheets:
        ids = set(range(int(first), int(last) + 1)) - {int(gap or -1)}
        assert len(ids) == int(count) and not ids.intersection(positions)
        positions.update(dict.fromkeys(ids, folio))
    assert set(positions) == set(range(1, 325)) - {34}
    assert [int(r["номер"]) for r in rows] == sorted(positions)
    for r in rows:
        assert r["лист"] == positions[int(r["номер"])]
        raw = r["первое_чтение"]
        assert r["группа"] == {
            "Крюкова": "Крюков", "Абашкина": "Абашкин", "Щеглакова?": "Щеглаков?"
        }.get(raw, raw)
    return rows


def main():
    rows = read_rows()
    frequencies = Counter(r["группа"] for r in rows)
    recent = read_chernozerye()
    series = sorted(((s, k) for s, k in frequencies.items() if k >= 5),
                    key=lambda pair: (-pair[1], pair[0]))
    with (ROOT / "chernozerye-1899-5plus.csv").open("w", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["группа", "строки_1899", "номера_1899", "карточки_1917_точное_написание"])
        for name, count in series:
            numbers = " ".join(r["номер"] for r in rows if r["группа"] == name)
            writer.writerow([name, count, numbers, "" if "?" in name else recent[name]])
    print(len(rows), "rows,", sum("?" in r["группа"] for r in rows), "uncertain")
    print(len(series), "groups,", sum(k for _, k in series), "rows in chart")
    fig, ax = plt.subplots(figsize=(11.4, 11.5))
    fig.subplots_adjust(left=.244, right=.939, top=.827, bottom=.131)
    fig.text(.044, .941, "Чернозерье   /   1899", size=28, weight="bold", color=INK)
    fig.text(.046, .899, "Участники покупки земли у М. И. Пучкова  ·  от пяти записей",
             size=15, color=INK)
    ax.legend(handles=[Patch(color=BLUE, label="Уверенное чтение"),
                       Patch(color=OCHRE, label="Предварительная группировка")],
              bbox_to_anchor=(.034, .88), loc="upper left", bbox_transform=fig.transFigure,
              fontsize=11, ncol=2, frameon=False, handlelength=1, labelcolor=INK)
    for j, (name, value) in enumerate(series):
        color = OCHRE if "?" in name else BLUE
        ax.barh(j, value, height=.65, color=color)
        ax.text(value+.18, j, str(value), va="center", size=12, color=INK, weight="bold")
    ax.set_yticks(range(len(series)), [s for s, _ in series], fontsize=12)
    ax.set_ylim(len(series)-.48, -.72)
    ax.set_xlim(0, 15)
    ax.set_xticks(range(0, 15, 2))
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#DAE4E7", linewidth=.8)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=8, colors=INK)
    fig.text(.045, .066, "Учтено первое именование в каждой строке. № 34 пропущен, № 115 и 116 могут повторяться.",
             fontsize=10.6, color=INK)
    fig.text(.045, .039, "РГИА, ф. 592, оп. 22, д. 1069, л. 2 об. – 8. Всего 323 строки по одному товариществу.",
             fontsize=10.6, color=INK)
    fig.savefig(ROOT / "chernozerye-1899.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    main()
