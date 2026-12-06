"""Rebuild the two 1917 surname charts and their published counts."""
from collections import Counter
from pathlib import Path
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

DATA = Path(__file__).resolve().parent
INK = "#172f3a"
HIGHLIGHT = "#136d62"
MINIMUM = 5


def data_lines(path):
    return (
        line for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


def read_kensha():
    counts = Counter()
    positions = set()
    for line in data_lines(DATA.parent / "penza-kensha-data" / "1917-index.txt"):
        surname, intervals = line.split()
        for interval in intervals.split(","):
            first, _, last = interval.partition("-")
            for position in range(int(first), int(last or first) + 1):
                assert position not in positions, position
                positions.add(position)
                counts[surname] += 1
    assert len(positions) == 542 and counts.pop("—") == 1 and len(counts) == 211
    return counts


def read_chernozerye():
    counts = Counter()
    identifiers = set()
    for line in data_lines(DATA / "chernozerye-1917-index.txt"):
        spelling, entries = line.split(" | ")
        surname = spelling.split(" → ")[-1]
        for entry in entries.split(", "):
            identifier_text, case = re.fullmatch(r"(\d+)(?: \(д\. (\d+)\))?", entry).groups()
            identifier = int(identifier_text)
            assert identifier not in identifiers, identifier
            assert (case == "3689") == (identifier == 262564), entry
            identifiers.add(identifier)
            counts[surname] += 1
    assert identifiers == set(range(262071, 262555)) | {262564}
    assert len(counts) == 180
    return counts


def draw(counts, path, title, source, denominator):
    rows = sorted(
        ((name, count) for name, count in counts.items() if count >= MINIMUM),
        key=lambda row: (-row[1], row[0]),
    )
    names, values = zip(*rows)
    colors = [HIGHLIGHT if name == "Лупашин" else "#52778d" for name in names]
    fig, axis = plt.subplots(figsize=(8.6, 11.6), facecolor="white")
    fig.text(0.06, 0.965, title + ", 1917", fontsize=22, weight="bold", va="top")
    fig.text(0.06, 0.927, "Фамилии с пятью и более карточками", fontsize=11, va="top")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dbe5e8", linewidth=0.8)
    bars = axis.barh(names, values, height=0.70, color=colors)
    axis.bar_label(bars, padding=4, color=INK, fontsize=10)
    axis.set_xlim(0, 17.4)
    axis.set_ylim(len(rows) - 0.52, -0.52)
    axis.xaxis.set_major_locator(MultipleLocator(2))
    axis.set_xlabel("Число карточек в именном указателе", labelpad=9)
    axis.tick_params(axis="both", length=0, pad=5, labelsize=10)
    for label in axis.get_yticklabels():
        if label.get_text() == "Лупашин":
            label.set_color(HIGHLIGHT)
            label.set_fontweight("bold")
    fig.subplots_adjust(left=0.222, right=0.94, top=0.886, bottom=0.153)
    fig.text(
        0.06, 0.087,
        f"{source}\n{denominator}\nКарточка обычно составлена на главу хозяйства.",
        fontsize=9, va="top", linespacing=1.5,
    )
    fig.savefig(path, dpi=185, facecolor="white")
    plt.close(fig)
    return rows


def main():
    kensha, chernozerye = read_kensha(), read_chernozerye()
    assert kensha["Лупашин"] == 7 and chernozerye["Лупашин"] == 6
    assert chernozerye["Зыбин"] == 16 and chernozerye["Маркин"] == 1
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "axes.spines.left": False,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.edgecolor": "#aabfc5",
    })
    records = [
        ("Базарная Кеньша", draw(
            kensha, DATA / "kensha-1917.png", "Базарная Кеньша",
            "ГАПО, ф. 158, оп. 3, д. 2621, 2622, 2624.",
            "542 карточки с пометой села, из них 541 с фамилией.",
        )),
        ("Чернозерье (Поляны)", draw(
            chernozerye, DATA / "chernozerye-1917.png", "Чернозерье (Поляны)",
            "ГАПО, ф. 158, оп. 3, д. 3688 и одна карточка из д. 3689.",
            "485 карточек с фамилией по Чернозерской волости.",
        )),
    ]
    assert [len(rows) for _, rows in records] == [31, 29]
    lines = [
        "# Перепись 1917 года. Частота фамилий по именным карточкам, порог 5.",
        "# Ссылки на позиции и правила подсчёта приведены в README.ru.md.",
        "Село | Фамилия | Число карточек",
    ]
    for village, rows in records:
        lines.extend(f"{village} | {surname} | {count}" for surname, count in rows)
    (DATA / "1917-counts.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
