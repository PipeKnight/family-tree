"""Reproduce the household-size comparison from volumes 9 and 10."""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent
BINS = ("1", "2–3", "4–5", "6–7", "8–10", "11+")


def bounds(people, bins):
    """Bounds for households of 5+ compatible with this row's population."""
    a, b, c, d, e, f = bins
    # Assume exactly four in every ambiguous household. Each fifth
    # resident raises both limits by one. The final group is open-ended.
    smallest = a + 2*b + 4*c + 6*d + 8*e + 11*f
    largest = a + 3*b + 4*c + 7*d + 10*e
    lo = 0 if f else max(0, people - largest)
    hi = min(c, people - smallest)
    assert 0 <= lo <= hi <= c
    return d + e + f + lo, d + e + f + hi


def combine(rows):
    return tuple(map(sum, zip(*rows, strict=True)))


def read_sizes():
    groups = defaultdict(list)
    totals = {}
    seen = set()
    with (ROOT / 'zemstvo-sizes.csv').open(encoding='utf-8') as src:
        reader = csv.reader(src)
        assert tuple(next(reader)[7:]) == BINS
        for village, year, community, line, kind, *nums in reader:
            assert (village, year, line) not in seen
            seen.add((village, year, line))
            values = tuple(map(int, nums))
            assert all(x >= 0 for x in values)
            n, people, *bins = values
            assert len(bins) == len(BINS) and sum(bins) == n, line
            limits = bounds(people, bins)
            k = (village, year, community)
            if kind == 'итог':
                assert k not in totals
                totals[k] = (line, values)
            else:
                groups[k].append(values + limits)
    assert groups.keys() <= totals.keys()
    with (ROOT / 'zemstvo-1910-1911.csv').open(encoding='utf-8') as src:
        for record in csv.reader(src):
            if record[0] == 'село':
                continue
            line, data = totals[record[0], record[1], record[4]]
            assert line == record[3] and data[:2] == tuple(map(int, record[5:7]))
    results = defaultdict(list)
    for k, (line, values) in totals.items():
        low, high = bounds(values[1], values[2:])
        if k in groups:
            *check, low, high = combine(groups[k])
            assert tuple(check) == values, line
        results[k[:2]].append(values + (low, high))
    combined = {k: combine(rows) for k, rows in results.items()}
    assert {k: row[:2] for k, row in combined.items()} == {
        ('Базарная Кеньша', '1911'): (425, 2389),
        ('Чернозерье', '1910'): (480, 2434),
        ('Ново-Никольское', '1910'): (152, 818),
    }
    return combined


def draw():
    sizes = read_sizes()
    colors = ('#146963', '#476E90', '#AA592D')
    ink, gray = '#142F3D', '#496676'
    fig = plt.figure(figsize=(13, 7.5), facecolor='white')
    fig.text(.073, .909, 'Сколько человек жило в одном дворе', fontsize=24,
             weight='bold', color=ink)
    fig.text(.074, .852, 'Доля хозяйств в каждом селе, %    ·    Над столбцами указано число хозяйств',
             fontsize=13, color=gray)
    ax = fig.add_axes([.076, .255, .89, .47])
    ax.set_ylim(0, 38)
    ax.set_xlim(-.53, 5.53)
    ax.set_yticks(range(0, 36, 10))
    ax.set_yticklabels([f'{v}%' for v in range(0, 36, 10)])
    ax.set_xticks(range(len(BINS)), BINS)
    ax.tick_params(length=0, pad=9, colors=ink, labelsize=12)
    ax.set_axisbelow(True)
    ax.grid(axis='y', color='#DEE7EC', linewidth=.85)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.axhline(0, color='#B2C4CD')
    for j, ((village, year), data) in enumerate(sizes.items()):
        n, population, *counts, low, high = data
        print(village, year, n, population, counts, '5+', low, high)
        x = .075 + .304*j
        fig.text(x, .782, '■', fontsize=15, color=colors[j])
        fig.text(x+.022, .783, f'{village}, {year}  ·  {n}', fontsize=11.4,
                 weight='bold', color=colors[j])
        for i, count in enumerate(counts):
            pos = i + .258*(j-1)
            height = 100*count/n
            ax.bar(pos, height, width=.219, color=colors[j])
            ax.text(pos, height+.7, str(count), color=ink, fontsize=11,
                    ha='center', va='bottom', weight='bold')
    fig.text(.52, .159, 'Человек в хозяйстве', fontsize=12, ha='center', color=ink)
    fig.text(.074, .095, 'Учтены присутствовавшие приписные и посторонние хозяйства. Группа 4–5 в источнике неделима.',
             fontsize=11, color=gray)
    fig.text(.074, .048, 'Пензенское земство  ·  Городищенский уезд, вып. 9, с. 22–23    /    Мокшанский уезд, вып. 10, с. 118–119',
             fontsize=10, color=gray)
    fig.savefig(ROOT / 'zemstvo-sizes.png', dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    draw()
