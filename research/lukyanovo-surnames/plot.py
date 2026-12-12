"""Render historical household and birth counts from the accompanying TSVs."""

import csv
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
INK = "#162e3a"
MUTED = "#3e565f"
BLUE = "#4c7287"
TEAL = "#006c60"
GRID = "#dce6e9"
MIN_OVERVIEW_BIRTHS = 3


def read_tsv(name):
    with (HERE / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def header(figure, title, subtitle):
    figure.text(0.06, 0.94, title, fontsize=22, weight="bold", color=INK)
    figure.text(0.06, 0.88, subtitle, fontsize=11, color=MUTED)


def finish(figure, name, source):
    figure.text(0.06, 0.04, source, va="bottom", fontsize=9, color=MUTED, linespacing=1.5)
    figure.savefig(HERE / name, dpi=190, facecolor="white")
    plt.close(figure)


def style(axis, maximum, xlabel):
    axis.set_xlim(0, maximum)
    axis.xaxis.set_major_locator(MaxNLocator(integer=True))
    axis.set_axisbelow(True)
    axis.grid(axis="x", color=GRID)
    axis.spines[["top", "left", "right"]].set_visible(False)
    axis.spines["bottom"].set_color(GRID)
    axis.tick_params(axis="both", length=0, labelcolor=INK, pad=5)
    axis.set_xlabel(xlabel, labelpad=8, color=MUTED, fontsize=10)
    axis.invert_yaxis()


def plot_births(rows, year, description, source):
    counts = Counter(row["фамилия"] for row in rows if row["год"] == str(year))
    ordered = sorted(counts, key=lambda surname: (-counts[surname], surname))
    figure, axis = plt.subplots(figsize=(8, 6.6 if year == 1907 else 5.2))
    figure.subplots_adjust(left=0.25, right=0.93, top=0.81, bottom=0.20)
    header(figure, f"Лукьяново, {year}", description)
    values = [counts[surname] for surname in ordered]
    colors = [TEAL if surname == "Ломанов" else BLUE for surname in ordered]
    bars = axis.barh(ordered, values, height=0.61, color=colors)
    axis.bar_label(bars, padding=5, color=INK, fontsize=10)
    for label in axis.get_yticklabels():
        if label.get_text() == "Ломанов":
            label.set_color(TEAL)
            label.set_weight("bold")
    style(axis, 3.2, "Число записанных детей")
    finish(figure, f"{year}-birth-surnames.png", source)


def plot_confession(rows, year, description, source):
    groups = [row["группа"] for row in rows]
    totals = [int(row["мужчины"]) + int(row["женщины"]) for row in rows]
    households = [int(row["дворы"]) for row in rows]
    figure, (people, homes) = plt.subplots(
        ncols=2, figsize=(10, 5), gridspec_kw={"width_ratios": [1.35, 1]}
    )
    figure.subplots_adjust(left=0.34, right=0.94, top=0.78, bottom=0.24, wspace=0.38)
    header(figure, f"Лукьяново, {year}", description)
    people.bar_label(people.barh(groups, totals, color=BLUE), padding=4, color=INK)
    homes.bar_label(homes.barh(groups, households, color=TEAL), padding=4, color=INK)
    style(people, max(totals) * 1.18, "Люди")
    style(homes, max(households) * 1.25, "Дворы")
    homes.tick_params(axis="y", labelleft=False)
    finish(
        figure,
        f"{year}-confession-households.png",
        source,
    )


def plot_household_sizes(rows, year, source):
    numbers = [int(row["двор"]) for row in rows]
    totals = [int(row["всего"]) for row in rows]
    highlighted = 21 if year == 1862 else None
    labels = ["№ 21 · двор Анны Лаврентьевой" if number == highlighted else str(number) for number in numbers]
    figure, axis = plt.subplots(figsize=(8, max(6, 2 + 0.30 * len(numbers))))
    figure.subplots_adjust(left=0.30 if highlighted else 0.13, right=0.93, top=0.83, bottom=0.15)
    header(figure, f"Лукьяново, {year}. Жители по дворам",
           f"Исповедная ведомость · {sum(totals)} человек, дворы № 1–{len(numbers)}")
    colors = [TEAL if number == highlighted else BLUE for number in numbers]
    bars = axis.barh(labels, totals, height=0.64, color=colors)
    axis.bar_label(bars, padding=4, color=INK, fontsize=9)
    style(axis, max(totals) * 1.15, "Число жителей в дворе")
    if highlighted:
        for boundary in (3, 6, 9, 17):
            axis.axhline(boundary - 0.5, color=GRID, linewidth=1)
        label = axis.get_yticklabels()[numbers.index(highlighted)]
        label.set_weight("bold")
        label.set_color(TEAL)
    finish(figure, f"{year}-household-sizes.png", source)


def plot_overview(rows):
    by_year = {}
    totals = Counter()
    for row in rows:
        year = int(row["год"])
        surname = row["фамилия"]
        by_year.setdefault(year, Counter())[surname] += 1
        totals[surname] += 1

    years = sorted(by_year)
    surnames = sorted(
        (surname for surname, count in totals.items() if count >= MIN_OVERVIEW_BIRTHS),
        key=lambda surname: (-totals[surname], surname),
    )
    figure = plt.figure(figsize=(10.5, max(6.6, 4.0 + 0.33 * len(surnames))))
    header(
        figure,
        "Рождения в Лукьянове, 1900–1945",
        f"Фамилии с {MIN_OVERVIEW_BIRTHS}+ рождениями · "
        f"{sum(totals.values())} записей в полной выписке за {len(years)} лет",
    )
    timeline = figure.add_axes((0.07, 0.785, 0.87, 0.042))
    span = range(1900, 1946)
    timeline.bar(
        span, [1] * len(span), width=0.82,
        color=[BLUE if year in by_year else GRID for year in span],
    )
    timeline.set_xlim(1899.1, 1945.9)
    timeline.set_xticks(range(1900, 1946, 5))
    timeline.set_yticks([])
    timeline.tick_params(axis="x", length=0, labelcolor=MUTED, pad=5)
    timeline.spines[:].set_visible(False)
    figure.text(
        0.07, 0.728, "Синим — годы с подсчётом, серым — годы без подсчёта",
        color=MUTED, fontsize=10,
    )

    axis = figure.add_axes((0.07, 0.13, 0.87, 0.58))
    entries = [
        [surname, *[str(by_year[year][surname] or "·") for year in years], str(totals[surname])]
        for surname in surnames
    ]
    table = axis.table(
        cellText=entries, colLabels=["Фамилия", *map(str, years), "Всего"],
        colWidths=[0.35, *([0.105] * len(years)), 0.125], cellLoc="center",
        bbox=(0, 0, 1, 1),
    )
    table.auto_set_font_size(False)
    table.set_fontsize(11)
    axis.axis("off")
    for (row, column), cell in table.get_celld().items():
        cell.set_edgecolor("white")
        label = cell.get_text()
        label.set_color(INK)
        if column == 0:
            label.set_ha("left")
        if row == 0:
            cell.set_facecolor(GRID)
            label.set_weight("bold")
        elif surnames[row - 1] == "Ломанов":
            cell.set_facecolor(TEAL)
            label.set_color("white")
            label.set_weight("bold")
        elif label.get_text() == "·":
            cell.set_facecolor("#f6f8f8")
            label.set_color(MUTED)
        elif column > 0:
            cell.set_facecolor("#e2eef2")
        else:
            cell.set_facecolor("#f6f8f8")

    finish(
        figure,
        "1900-1945-birth-surnames.png",
        "Точка означает, что фамилия не встретилась среди прочитанных записей этого года.\n"
        "ГАКО, Ф-33, оп. 6, д. 1359, 1360, 1373, и Р-1862, оп. 2, д. 147.\n"
        "Итоги относятся к вычитанным разделам.",
    )


def main():
    plt.rcParams["font.family"] = "DejaVu Sans"
    births = read_tsv("births.tsv")
    plot_births(
        births,
        1907,
        "14 детей в семьях, приписанных в метрике к селу",
        "ГАКО, ф. Ф-33, оп. 6, д. 1360, кадры 224–242.\n"
        "Фамилии взяты из графы родителей. Знак ? отмечает предварительное чтение.",
    )
    plot_births(
        births,
        1919,
        "8 детей, для которых в гражданской книге указано место рождения Лукьяново",
        "ГАКО, ф. Ф-33, оп. 6, д. 1373, кадры 187–255.\n"
        "Женские и мужские формы одной фамилии сведены в одну строку.",
    )
    plot_births(
        births,
        1921,
        "8 прочитанных актов о рождении в селе",
        "ГАКО, ф. Р-1862, оп. 2, д. 147, кадры 52–90.\n"
        "Вкладка и выцветшие строки ограничивают полноту подсчёта.",
    )
    plot_overview(births)
    plot_confession(
        read_tsv("confession-1778.tsv"),
        1778,
        "230 человек в 27 дворах по исповедной ведомости",
        "ГАКО, Ф-79, оп. 4, д. 1, л. 125–127, кадры 131–133.\n"
        "Порядковые номера по селу. Причт и владельческие группы с домашними.",
    )
    plot_confession(
        read_tsv("confession-1786.tsv"),
        1786,
        "122 человека в 13 дворах начального раздела исповедной ведомости",
        "ГАКО, Ф-79, оп. 4, д. 5, л. 134–135 об., кадры 144–146.\n"
        "Дворы № 1–13, до первого явно обозначенного соседнего селения.",
    )
    plot_confession(
        read_tsv("confession-1862.tsv"),
        1862,
        "В исповедной ведомости 243 человека в 32 дворах",
        "ГАКО, Ф-273, оп. 1, д. 226, л. 983–987, кадры 991–995.\n"
        "В пределах села, до заголовка сельца Стрелева.",
    )
    household_sources = {
        1778: "ГАКО, Ф-79, оп. 4, д. 1, л. 125–126 об., кадры 131–133.\n"
              "Принадлежность следующих двух дворов к селу уточняется.",
        1786: "ГАКО, Ф-79, оп. 4, д. 5, л. 134–135 об., кадры 144–146.",
        1862: "ГАКО, Ф-273, оп. 1, д. 226, л. 983–987, кадры 991–995.\n"
              "В дворе № 21 записаны Максим Димитриев и Тимофей Васильев.",
    }
    for year, source in household_sources.items():
        plot_household_sizes(read_tsv(f"confession-{year}-by-household.tsv"), year, source)


if __name__ == "__main__":
    main()
