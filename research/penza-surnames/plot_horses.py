"""Доля крестьянских дворов без лошадей по таблицам II, V и IX за 1891 год."""
from pathlib import Path
import csv

import matplotlib.pyplot as plt

folder = Path(__file__).resolve().parent
with (folder / "horses-1891.tsv").open(encoding="utf-8") as f:
    rows = list(csv.reader(f, delimiter="\t"))[1:]
assert [r[0] for r in rows] == [str(i) for i in range(1, 11)] + ["Итого"]
for r in rows:
    assert int(r[2]) == int(r[3]) + int(r[4])
    assert r[7] == f"{100 * int(r[4]) / int(r[2]):.2f}"
    assert int(r[3]) == int(r[8]) == sum(map(int, r[9:12]))
    assert int(r[14]) + int(r[12]) == int(r[3])
    assert int(r[15]) + int(r[13]) == int(r[5])
for j in [2, 3, 4, 5, 6, *range(8, 16)]:
    assert sum(int(r[j]) for r in rows[:-1]) == int(rows[-1][j])


def number(x):
    return f"{int(x):,}".replace(",", " ")


def pct(x):
    return f"{x:.2f}".replace(".", ",") + "%"


ink, muted, teal, blue = "#152f3b", "#486373", "#086c61", "#55798e"
fig = plt.figure(figsize=(12, 8.3), dpi=165, facecolor="white")
fig.text(.05, .924, "Крестьянские дворы без лошадей", color=ink, size=26, weight="bold")
fig.text(.05, .868, "Пензенская губерния, 1891 год  ·  Доля среди всех дворов сельских обществ",
         color=muted, size=13.2)
fig.text(.05, .794, "Уезд", color=muted, size=11.2, weight="bold")
fig.text(.253, .794, "Доля безлошадных дворов", color=muted, size=11.2, weight="bold")
fig.text(.95, .794, "Без лошадей / Всего", color=muted, size=11.2, weight="bold", ha="right")
ax = fig.add_axes([.253, .231, .493, .545])
ax.set(xlim=(0, 40), ylim=(9.5, -.5))
ax.axis("off")
for i, r in enumerate(sorted(rows[:-1], key=lambda v: -float(v[7]))):
    focus = r[1] in ("Мокшанский", "Городищенский")
    color = teal if focus else blue
    style = dict(size=12, weight="bold" if focus else "normal",
                 color=teal if focus else ink, va="center")
    value = float(r[7])
    ax.barh(i, value, height=.54, color=color)
    ax.text(-16.46, i, r[1], **style)
    ax.text(value + .64, i, pct(value), **style)
    ax.text(56.56, i, f"{number(r[4])} / {number(r[2])}", ha="right", **style)
fig.text(.05, .174, "По губернии", color=ink, size=12, weight="bold")
fig.text(.253, .174, pct(float(rows[-1][7])), color=ink, size=12, weight="bold")
fig.text(.95, .174, f"{number(rows[-1][4])} / {number(rows[-1][2])}", ha="right",
         color=ink, size=12, weight="bold")
fig.text(.05, .104, "Выделены уезды Чернозерья и Базарной Кеньши. Доли по самим сёлам в таблице не приведены.",
         color=teal, size=11.2)
fig.text(.05, .053, "Источник · ЦСК МВД. Военно-конская перепись 1891 года. СПб., 1894. Таблица II, с. 6, графы 2–4.",
         size=10.5, color=muted)
fig.savefig(folder / "horses-1891.png")
plt.close(fig)

series = {1891: rows}
for year in (1893, 1899):
    with (folder / f"horses-{year}.tsv").open(encoding="utf-8") as f:
        current = list(csv.reader(f, delimiter="\t"))[1:]
    assert [r[:2] for r in current] == [r[:2] for r in rows]
    for r in current:
        assert int(r[2]) == int(r[3]) + int(r[4])
        assert r[7] == f"{100 * int(r[4]) / int(r[2]):.2f}"
    for j in range(2, 7):
        assert sum(int(r[j]) for r in current[:-1]) == int(current[-1][j])
    series[year] = current
for a, b in zip(series[1893], series[1899]):
    assert int(b[3]) - int(a[3]) == int(b[8])
    assert int(b[5]) - int(a[5]) == int(b[9])

fig = plt.figure(figsize=(12, 6.35), dpi=165, facecolor="white")
fig.text(.05, .894, "Как менялась доля дворов без лошадей", color=ink, size=24, weight="bold")
fig.text(.05, .823, "Крестьянские дворы сельских обществ  ·  Пензенская губерния",
         color=muted, size=14)
for i, (k, name, color) in enumerate([(5, "Мокшанский уезд", teal),
                                      (1, "Городищенский уезд", blue),
                                      (10, "Вся губерния", "#715878")]):
    left = .055 + .31 * i
    fig.text(left, .714, name, color=ink, weight="bold", size=14)
    ax = fig.add_axes([left, .282, .262, .392])
    ax.set(xlim=(-.48, 2.48), ylim=(0, 36))
    ax.axis("off")
    for j, (year, table) in enumerate(series.items()):
        r = table[k]
        v = 100 * int(r[4]) / int(r[2])
        ax.bar(j, v, width=.68, color=color)
        ax.text(j, v + 1.05, pct(v), color=ink, ha="center", size=11.6, weight="bold")
        ax.text(j, -3.4, str(year), ha="center", color=muted, size=12)
    ax.axhline(0, color=muted, lw=.9)
fig.text(.05, .139, "В 1893 году доли в двух уездах различались всего на 0,32 процентного пункта.",
         color=ink, size=13)
fig.text(.05, .063, "Источник · ЦСК МВД. Военно-конские переписи, таблица II. Вып. XXXI, с. 6  ·  XXXVII, с. 5–6  ·  LV, с. 5.",
         color=muted, size=11.1)
fig.savefig(folder / "horses-1891-1899.png")
plt.close(fig)
