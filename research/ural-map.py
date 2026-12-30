"""Перерисовать схему по измерениям из ural-map.tsv (numpy, matplotlib)."""
import csv
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).parent
with (HERE / 'ural-map.tsv').open(encoding='utf-8') as f:
    rows = list(csv.reader(f, delimiter='\t'))[1:]
locations = [r for r in rows if r[1] != 'знак']
marks = [r for r in rows if r[1] == 'знак']
anchors = [r for r in rows if r[1] == 'опора']
names = [r[0] for r in locations + marks]
assert locations[:5] == anchors and len(anchors) == 5
pixel = np.array([[*r[2:4], 1] for r in anchors + marks], dtype=float)
degrees = np.array([r[4:10] for r in locations], dtype=float)
degrees = degrees.reshape((-1, 2, 3)) @ [1, 1/60, 1/3600]
scale = 111.195 * np.array([1, np.cos(np.deg2rad(57.4))])
# Локальные километры от 57,35° с. ш., 60° в. д. Сначала север, затем восток.
km = (degrees - [57.35, 60]) * scale


def fit(indices):
    take = list(indices)
    matrix = np.linalg.lstsq(pixel[take], km[take], rcond=None)[0]
    projected = pixel @ matrix
    residuals = np.linalg.norm(projected[:5] - km[:5], axis=1)
    return projected[5:], np.sqrt(np.mean(residuals**2))


estimated, error = fit(range(5))
print('СКО на опорных точках, км', round(error, 2))
samples = np.stack([fit(subset)[0] for subset in combinations(range(5), 4)])
distance = np.linalg.norm(estimated[:, None] - km, axis=2)
tests = np.linalg.norm(samples[:, :, None] - km, axis=3)
for i, m in enumerate(marks):
    for j, place in enumerate(locations):
        ds = tests[:, i, j]
        print(m[0], place[0], *np.round([distance[i, j], ds.min(), ds.max()], 2))

ink, blue, rust, grid = '#16313d', '#166775', '#b74922', '#dee8e9'
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 11,
                     'text.color': ink, 'axes.labelcolor': ink})
fig = plt.figure(figsize=(12, 9.2))
fig.text(.045, .94, 'Какой знак на карте ближе к Тепловой?', size=23, weight='bold')
fig.text(.046, .898, 'Схема окрестностей Верхнего Тагила по карте спецпоселений В. М. Кириллова', size=13)
ax = fig.add_axes([.035, .126, .475, .72])
ax.set(xlim=(-17, 21), ylim=(-15, 30), aspect='equal')
ax.axis('off')
ax.add_patch(plt.Rectangle((-17, -15), 38, 45, color='#f4f8f8'))
for name, (y, x) in zip(names, np.vstack([km, estimated])):
    is_mark = name.isdigit()
    focus = name in ('148', '149')
    color = rust if is_mark else blue
    ax.scatter(x, y, marker='^' if is_mark else 'o', s=130 if focus else 68,
               color=color, edgecolor='white', linewidth=1.1)
    dx, dy = {'146':(-7, 0), '145':(-7, 0), '149':(-7, -3), '147':(7, 0),
              '150':(7, 0), '148':(-8, -2), 'Карпушиха':(7, 2),
              'Верхний Тагил':(-7, 2), 'Невьянск':(-7,-3)}.get(name, (7, 0))
    ax.annotate(name, (x, y), xytext=(dx, dy), textcoords='offset points',
                ha='left' if dx > 0 else 'right', va='center', color=color,
                weight='bold' if focus or name == 'Тепловая' else 'normal')
ax.plot([-14,-9],[-12,-12],color=ink,lw=2,marker='|')
ax.text(-11.5,-11,'5 км',ha='center')
ax.annotate('',(17,26),(17,22),arrowprops={'color':ink, 'arrowstyle':'-|>'})
ax.text(17,26.5,'С',ha='center')
fig.text(.54, .807, 'Расстояния по схеме, км', size=16, weight='bold')
for i, bottom in [(4,.555), (3,.31)]:
    fig.text(.54, bottom+.17, 'От знака № ' + marks[i][0], size=13, weight='bold', color=rust)
    chart = fig.add_axes([.685, bottom, .245, .145])
    selected = sorted([5, 6, 7, 0], key=lambda j: distance[i,j])
    for y, j in enumerate(selected):
        value = distance[i,j]
        chart.barh(y, value, height=.54, color=blue if j == 7 else '#91afb8')
        chart.text(-.7, y, names[j], ha='right', va='center', weight='bold' if j == 7 else 'normal')
        chart.text(value+.45, y, f'{value:.1f}'.replace('.', ','), va='center')
    chart.set(xlim=(0, 20), ylim=(3.5,-.5))
    chart.axis('off')
fig.text(.54,.235,'Треугольники обозначают спецпосёлки.\nКружки показывают современные центры\nнаселённых пунктов.', va='center',linespacing=1.45)
fig.text(.54,.142,'Близость к знаку не устанавливает название\nпосёлка и место высылки семьи.', weight='bold', linespacing=1.4)
fig.text(.045,.065,'Основа расчёта  ·  В. М. Кириллов, ч. 2, карта 1, кадр 64. Координаты и измерения приведены в ural-map.tsv.',size=10)
fig.savefig(HERE / 'ural-map.png', dpi=160)
