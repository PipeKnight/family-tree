"""Reproduce the figures in the Bazarnaya Kensha article with Matplotlib."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import linear_regression

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MultipleLocator

DATA = Path(__file__).resolve().parent
RUSSIAN = "#146962"
MORDVIN = "#ad5921"
NEUTRAL = "#54778e"
INK = "#162d36"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 11,
    "text.color": INK,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "axes.spines.left": False,
    "axes.spines.right": False,
    "axes.spines.top": False,
    "savefig.facecolor": "white",
})


def data_lines(name):
    for line in (DATA / name).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            yield line


def figure(title, subtitle, figsize):
    fig, axis = plt.subplots(figsize=figsize)
    fig.text(0.055, 0.96, title, size=17, weight="bold", va="top")
    fig.text(0.055, 0.905, subtitle, size=10, va="top")
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dce5e8", lw=0.8)
    axis.tick_params(axis="both", length=0)
    axis.spines["bottom"].set_color("#bac8cc")
    return fig, axis


def ethnography():
    settlements = defaultdict(Counter)
    village_households = 0
    for _, settlement, _, _, label, homes, people in (
        line.split("|") for line in data_lines("1911-communities.txt")
    ):
        settlements[settlement][label] += int(people)
        if settlement == "Базарная Кеньша":
            village_households += int(homes)

    assert village_households == 425
    assert settlements["Базарная Кеньша"] == {"рус.": 2389}
    assert sum(sum(row.values()) for row in settlements.values()) == 7875
    order = ("Базарная Кеньша", "Серман", "Карамалы", "Чепурлейка",
             "Ивановский выселок", "Михайловка")
    fig, ax = figure(
        "Как земство классифицировало общины волости",
        "Базарно-Кеньшинская волость, обследование 1911 г. · наличное население",
        (10, 5.2),
    )
    left = [0] * len(order)
    for label, colour in (("рус.", RUSSIAN), ("мрд.", MORDVIN)):
        values = [settlements[place][label] for place in order]
        bars = ax.barh(order, values, left=left, color=colour, label=label, height=0.62)
        labels = [f"{value:,}".replace(",", " ") if value and len(settlements[place]) > 1 else ""
                  for place, value in zip(order, values)]
        ax.bar_label(bars, labels=labels, label_type="center", color="white", fontsize=10)
        left = [start + value for start, value in zip(left, values)]
    for y, total in enumerate(left):
        ax.text(total + 48, y, f"{total:,}".replace(",", " "), va="center", size=10)
    ax.set_xlim(0, 3310)
    ax.set_xlabel("Учтённые жители")
    ax.invert_yaxis()
    ax.legend(loc="lower right", frameon=False, ncol=2, title="Графа «Национальность»")
    fig.subplots_adjust(left=0.23, right=0.96, top=0.85, bottom=0.16)
    fig.text(0.055, 0.035, "Источник · Земское обследование Городищенского уезда, вып. 9, с. 22–23 и 30–31.", size=9)
    fig.savefig(DATA / "1911-ethnography.png", dpi=180)
    plt.close(fig)


def surnames():
    cards = {}
    frequency = Counter()
    for line in data_lines("1917-index.txt"):
        surname, intervals = line.split()
        for interval in intervals.split(","):
            start, _, stop = interval.partition("-")
            for number in range(int(start), int(stop or start) + 1):
                assert number not in cards, number
                cards[number] = surname
                frequency[surname] += 1
    assert len(cards) == 542 and frequency.pop("—") == 1 and len(frequency) == 211
    assert sum(940 <= number <= 1549 for number in cards) == 25
    assert sum(1550 <= number <= 2092 for number in cards) == 516
    assert {number for number in cards if number > 2092} == {2216}
    assert frequency["Лупашин"] == 7
    top = sorted(((s, n) for s, n in frequency.items() if n >= 6), key=lambda row: (-row[1], row[0]))
    assert len(top) == 19
    assert sum(n >= 5 for n in frequency.values()) == 31
    fig, ax = figure(
        "Частые фамилии в подворном указателе",
        "Базарная Кеньша, 1917 г. · все фамилии с шестью и более карточками",
        (9, 8),
    )
    labels, counts = zip(*top)
    bars = ax.barh(labels, counts, height=0.68,
                   color=[RUSSIAN if surname == "Лупашин" else NEUTRAL for surname in labels])
    ax.bar_label(bars, padding=4, color=INK)
    ax.set_xlim(0, 11)
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.set_xlabel("Число карточек")
    ax.invert_yaxis()
    fig.subplots_adjust(left=0.22, right=0.94, top=0.86, bottom=0.115)
    fig.text(0.055, 0.03, "Источник · Именной указатель ГАПО, ф. 158, оп. 3, д. 2621, 2622, 2624.", size=9)
    fig.savefig(DATA / "1917-surnames.png", dpi=180)
    plt.close(fig)


def population():
    rows = [line.split("|") for line in data_lines("population.txt")]
    rows = [row for row in rows if int(row[0]) <= 1930]
    years = [int(year) for year, *_ in rows]
    people = [int(row[5]) for row in rows]
    homes = [int(row[4]) if row[4] else None for row in rows]
    for row in rows:
        if row[2] and row[3]:
            assert int(row[2]) + int(row[3]) == int(row[5])
    assert years == sorted(set(years))

    fig, axes = plt.subplots(2, 1, figsize=(9.5, 6), sharex=True)
    fig.text(0.055, 0.965, "Базарная Кеньша в опубликованных учётах", size=17, weight="bold", va="top")
    fig.text(0.055, 0.91, "Точки — опубликованные данные; прямые — линейный тренд (МНК).", size=10, va="top")
    for ax, values, label, colour in zip(
        axes, (people, homes), ("Жители", "Дворы или хозяйства"), (RUSSIAN, NEUTRAL)
    ):
        points = [(year, value) for year, value in zip(years, values) if value is not None]
        x, y = zip(*points)
        slope, intercept = linear_regression(x, y)
        ends = (min(x), max(x))
        ax.plot(ends, [slope * year + intercept for year in ends],
                color=colour, linewidth=1.8, alpha=0.76, zorder=2)
        ax.scatter(x, y, s=66, c=colour, zorder=3, edgecolors="white", linewidths=0.6)
        for year, value in points:
            special = year == 1897 and values is people
            if special:
                ax.scatter([year], [value], s=130, facecolor="white", edgecolor=MORDVIN,
                           linewidth=2, zorder=4)
                ax.scatter([year], [value], s=28, c=MORDVIN, zorder=5)
            caption = f"{value:,}".replace(",", " ")
            if special:
                caption += " · 1897"
            ax.annotate(caption, (year, value), xytext=(0, 10),
                        textcoords="offset points", ha="center", zorder=6,
                        color=MORDVIN if special else INK, weight="bold" if special else "normal",
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.2, "alpha": .90})
        ax.set_ylim(0, max(value for _, value in points) * 1.2)
        ax.set_ylabel(label)
        ax.tick_params(length=0)
        ax.grid(axis="y", color="#dce5e8", lw=0.8)
        ax.spines["bottom"].set_color("#bac8cc")
    axes[-1].set_xticks(years)
    axes[-1].set_xlim(min(years) - 6, max(years) + 6)
    fig.subplots_adjust(left=0.14, right=0.96, top=0.83, bottom=0.16, hspace=0.22)
    fig.text(0.055, 0.071, "1897: 1 574 человека наличного населения; причина низкого итога не установлена.", size=9)
    fig.text(0.055, 0.044, "Методы учёта различались. В тренды не включены карточки 1917 г.; в 1897 г. нет числа дворов.", size=9)
    fig.savefig(DATA / "population.png", dpi=180)
    plt.close(fig)


def revision_households():
    households = defaultdict(dict)
    for line in data_lines("revision-households.txt"):
        household, year, owner, _, _ = line.split("|")
        assert year not in households[household], (household, year)
        households[household][year] = owner

    years = sorted({year for records in households.values() for year in records})
    assert len(households) == 8 and sum(map(len, households.values())) == 22
    colours = {
        "Волков": "#e9e2f4",
        "Войнов": "#f8e4ba",
        "Шпанов": "#d9ece7",
        "Ознобишин": "#e1eaf8",
        "Козловск": "#d7edf0",
        "Ивашев": "#f7e3db",
        "Фокин": "#ebead8",
    }
    fig, axis = plt.subplots(figsize=(12, 5.5))
    fig.text(0.055, 0.96, "У каких владельцев записаны семьи Кеньши", size=19, weight="bold", va="top")
    fig.text(0.055, 0.899, "Восемь семейных групп. Столбцы показывают годы ревизий.", size=11, va="top")
    axis.set_axis_off()
    rows = []
    backgrounds = []
    for household, records in households.items():
        rows.append([household])
        backgrounds.append(["#f3f6f7"])
        for year in years:
            owner = records.get(year, "—")
            rows[-1].append(owner.replace(" и ", "\nи "))
            backgrounds[-1].append(next(
                (colour for surname, colour in colours.items() if surname in owner), "#f6f8f9"
            ))
    table = axis.table(
        cellText=rows, cellColours=backgrounds,
        colLabels=["Семейная группа", *years], colWidths=[0.35, *([0.13] * len(years))],
        cellLoc="center", bbox=[0, 0, 1, 1],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    for (row, column), cell in table.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_linewidth(1.6)
        if row == 0:
            cell.set_facecolor("#23414d")
            cell.set_text_props(color="white", weight="bold")
        if column == 0:
            cell.set_text_props(ha="left")
            cell.PAD = 0.045
    fig.subplots_adjust(left=0.055, right=0.96, bottom=0.16, top=0.84)
    fig.text(0.055, 0.094, "Тире — запись для этой группы и года в выборке отсутствует.", size=10)
    fig.text(0.055, 0.047, "Источник · ГАПО, ф. 60, оп. 4. Шифры и номера листов приведены в таблице исходных данных.", size=9)
    fig.savefig(DATA / "revision-households.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    ethnography()
    surnames()
    population()
    revision_households()
