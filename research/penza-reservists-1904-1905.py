"""Проверка печатных итогов и график двух уездов. Требуется matplotlib."""
import csv
from pathlib import Path

from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter


def read_table():
    with Path(__file__).with_suffix(".tsv").open(encoding="utf-8") as src:
        table = {}
        for row in csv.DictReader(src, delimiter="\t"):
            key = row["кадр"], row["период"]
            group = table.setdefault(key, {})
            district = row["уезд"]
            if district in group:
                raise ValueError(f"Дубль {key} {district}")
            group[district] = {field: int(row[field]) for field in
                               ("призвано", "семьи", "едоки") if row[field]}
    return table


def audit(table):
    districts = set(table["254", "1904"]) - {"Всего"}
    assert len(districts) == 10 and len(table) == 16
    months = sorted(key for key in table if key[0] == "780" and key[1].startswith("19"))
    assert len(months) == 12
    for (frame, period), group in table.items():
        assert set(group) == districts | {"Всего"}
        for field, printed in group["Всего"].items():
            diff = sum(group[d][field] for d in districts) - printed
            if diff:
                print("Уезды минус итог", frame, period, field, diff)
    for district, totals in table["780", "Итого за 12 месяцев"].items():
        for field, printed in totals.items():
            diff = sum(table[k][district][field] for k in months) - printed
            if diff:
                print("Месяцы минус итог", district, field, diff)
    return months


def number(n):
    return f"{n:,}".replace(",", " ")


def draw(table, months):
    fig = Figure(figsize=(12, 6), dpi=150, facecolor="white")
    ink, muted = "#172F3A", "#45616F"
    fig.text(.055, .902, "Пособия семьям запасных", size=23, weight="bold", color=ink)
    fig.text(.055, .835, "Число семей, получивших помощь за месяц   ·   Июнь 1904 — май 1905",
             size=13, color=muted)
    ax = fig.add_axes([.09, .234, .675, .54])
    ax.set(xlim=(-.28, 11.36), ylim=(0, 2780), yticks=range(0, 2501, 500))
    ax.set_xticks(range(12), "июн июл авг сен окт ноя дек янв фев мар апр май".split())
    ax.yaxis.set_major_formatter(FuncFormatter(lambda n, pos: number(int(n))))
    ax.tick_params(length=0, pad=9, labelsize=10, colors=muted)
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#DFE8ED", lw=.85)
    ax.axvline(6.5, color="#AFBEC6", linestyle="--", lw=.9)
    for x, year, align in [(6.33, "1904", "right"), (6.67, "1905", "left")]:
        ax.text(x, 2540, year, color=muted, ha=align, size=10)
    for district, color in [("Городищенский", "#006D62"), ("Мокшанский", "#9C4B13")]:
        values = [table[key][district]["семьи"] for key in months]
        ax.plot(values, color=color, marker="o", ms=5.5, lw=2.5)
        ax.text(11.45, values[-1], district + " уезд\n" + number(values[-1]),
                color=color, weight="bold", size=11.5, va="center", linespacing=1.55)
        for i in [0, values.index(min(values))]:
            above = not i or district == "Мокшанский"
            ax.annotate(number(values[i]), (i, values[i]), xytext=(0, 14 if i and above else (9 if above else -9)),
                        textcoords="offset points", color=color, size=11, weight="bold",
                        va="bottom" if above else "top", ha="center",
                        bbox=dict(boxstyle="round,pad=.12", fc="white", ec="none"))
    fig.text(.055, .094, "Одна семья могла получать помощь несколько месяцев. Ведомость охватывает уезды целиком.",
             size=10.6, color=ink)
    fig.text(.055, .044, "Журналы Пензенского губернского земского собрания, 1905, с. 726–729   ·   РГБ, кадр 780",
             size=10, color=muted)
    fig.savefig(Path(__file__).with_suffix(".png"))


if __name__ == "__main__":
    data = read_table()
    draw(data, audit(data))
