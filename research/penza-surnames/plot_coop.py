"""Reproduce the six comparisons from M. Chernov, table 1 (printed page 29)."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parent
INK, MUTED, GREEN, RUST = "#162F3B", "#486370", "#146B62", "#B45527"


def draw():
    with (ROOT / "coop-1924.tsv").open(encoding="utf-8") as src:
        rows = list(csv.DictReader(src, delimiter="\t"))
    counts = [(int(r["Хозяйств"]), int(r["Из них в обществе"])) for r in rows]
    assert [int(r["Строка"]) for r in rows] == list(range(1, 7))
    assert tuple(map(sum, zip(*counts))) == (1641, 146)
    fig = plt.figure(figsize=(12, 6.7), facecolor="white")
    ax = fig.add_axes((0.231, 0.235, 0.537, 0.511))
    ax.set_xlim(0, 20)
    ax.set_ylim(5.5, -0.5)
    ax.set_xticks([0, 5, 10, 15, 20])
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g} %"))
    ax.set_yticks(range(6), [r["Подпись"] for r in rows])
    ax.tick_params(length=0, pad=12, colors=INK, labelsize=13)
    ax.tick_params(axis="x", colors=MUTED, labelsize=11, pad=8)
    ax.grid(axis="x", color="#dce6e9", lw=0.9)
    ax.spines[:].set_visible(False)
    fig.text(0.048, 0.909, "Чернозерское общество потребителей", color=INK,
             fontsize=25, weight="bold")
    fig.text(0.05, 0.844, "Мокшанский уезд  ·  Октябрь и ноябрь 1924 года",
             color=MUTED, fontsize=15)
    for x, label in [(0.23, "Доля хозяйств в обществе"), (0.823, "В обществе / всего")]:
        fig.text(x, 0.766, label, fontsize=11, color=MUTED, weight="bold")
    for i, (row, (total, members)) in enumerate(zip(rows, counts)):
        share = 100 * members / total
        stated = float(row["Доля печатная, %"].replace(",", "."))
        assert row["Доля расчётная, %"] == f"{share:.2f}".replace(".", ",")
        offset = 0.21 if 0.1 < abs(share - stated) < 2 else 0
        ax.plot([0, share], [i - offset, i - offset], lw=7, solid_capstyle="butt", color=GREEN)
        ax.scatter(share, i - offset, s=80, color=GREEN, zorder=4)
        ax.text(share + 0.45, i - offset, row["Доля расчётная, %"], color=GREEN,
                weight="bold", va="center", fontsize=12, clip_on=False)
        if abs(share - stated) > 0.1:
            ax.scatter(stated, i + offset, s=90, marker="D", color=RUST, zorder=5)
            ax.text(stated + 0.46, i + offset, row["Доля печатная, %"], color=RUST,
                    va="center", fontsize=12)
        ax.text(25.3, i, f"{members} / {total}", ha="right", va="center",
                color=INK, fontsize=13, clip_on=False)
    fig.text(0.05, 0.112, "Зелёным показан расчёт по числам хозяйств. Ромб отмечает расхождение с печатью свыше 0,1 п. п.",
             fontsize=11, color=MUTED)
    fig.text(0.05, 0.059, "М. Чернов, «Вестник» ПОЛЕ, № 1, 1925, с. 28–29, таблица 1. Селения даны в порядке источника.",
             fontsize=11, color=MUTED)
    fig.savefig(ROOT / "coop-1924.png", dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    draw()
