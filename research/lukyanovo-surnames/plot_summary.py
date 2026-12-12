#!/usr/bin/env python3
import re
from collections import Counter, defaultdict
from datetime import date
from math import nan
from statistics import median

from build_summary import TABLES, SECTIONS, first_present, read_tsv, surname_group, village_class, write_tsv
from plot import BLUE, GRID, INK, MUTED, TEAL, finish, header, plt, style


MONTHS = ('Янв', 'Фев', 'Мар', 'Апр', 'Май', 'Июн', 'Июл', 'Авг', 'Сен', 'Окт', 'Ноя', 'Дек')
AGE_GROUPS = ('До года', '1–4', '5–14', '15–24', '25–44', '45–64', '65–79', '80+', 'Возраст неизвестен')
NAME_PATTERN = re.compile(r'[А-ЯЁ][а-яё]+')
SUFFIX = {'groom': 'Женихи', 'bride': 'Невесты'}
YEAR_LOW = 1864
YEAR_HIGH = 1925
SOURCE = 'ГАКО · Метрики Феодоровской церкви и ранние гражданские акты.\nГраницы вычитки и ссылки на дела — в оглавлении и таблицах выписок.'


def village_rows(by_section):
    return {section: [r for r in rows if r['count_status'] == 'visible' and r['locality_class'] == 'village']
            for section, rows in by_section.items()}


def write_counts(filename, columns, rows):
    write_tsv(f'analysis-{filename}', columns, (dict(zip(columns, row, strict=True)) for row in rows))


def sorted_counts(counts):
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))


def horizontal(items, title, subtitle, filename, xlabel, source=SOURCE):
    if not items:
        return
    names, counts = zip(*items)
    height = max(4.9, 2.9 + len(names) * 0.29)
    figure, axis = plt.subplots(figsize=(8, height))
    figure.subplots_adjust(left=0.28, right=0.93, top=1 - 1.15 / height, bottom=1.42 / height)
    figure.text(0.06, 1 - 0.36 / height, title, fontsize=21, weight='bold', color=INK)
    figure.text(0.06, 1 - 0.69 / height, subtitle, fontsize=10, color=MUTED)
    colors = [TEAL if label == 'Ломанов' else BLUE for label in names]
    bars = axis.barh(names, counts, height=0.67, color=colors)
    axis.bar_label(bars, padding=4, color=INK, fontsize=9)
    style(axis, max(counts) * 1.15 + 0.8, xlabel)
    for tick in axis.get_yticklabels():
        if tick.get_text() == 'Ломанов':
            tick.set_weight('bold')
            tick.set_color(TEAL)
    finish(figure, filename, source)


def surnames(village):
    labels = {'births': 'Рождения', 'marriages': 'Браки', 'deaths': 'Смерти'}
    chart_rows = []
    surname_rows = []
    for section, rows in village.items():
        counts = Counter()
        for row in rows:
            if section == 'marriages':
                values = {row[f'{role}_surname'] for role in SUFFIX
                          if village_class(first_present(row, f'{role}_locality', f'{role}_residence')) == 'village'}
            else:
                values = {row['surname']}
            names = sorted({surname_group(value) for value in values if value})
            for name in names:
                counts[name] += 1
                surname_rows.append((section, row['record_id'], name, row['archive_reference']))
        ranked = sorted_counts(counts)
        named = len({record for kind, record, _, _ in surname_rows if kind == section})
        graph = [(name, count) for name, count in ranked if count >= 3]
        chart_rows.extend((section, name, count) for name, count in ranked)
        surname_caption = {
            'births': 'Число детей с фамилией ребёнка или прямо названной фамилией отца',
            'marriages': 'Число браков с этой фамилией у жителя села',
            'deaths': 'Число умерших с фамилией в собственной записи или семейной графе',
        }[section]
        horizontal(graph, f'{labels[section]} в Лукьянове по фамилиям',
                   f'1774–1925 · В доступных выписках фамилия читается у {named} из {len(rows)} событий · Порог 3',
                   f'1774-1925-{section}-surnames.png', 'Число записанных событий',
                   f'{surname_caption}.\n{SOURCE}')
    write_counts('surnames', ('section', 'surname', 'records'), chart_rows)
    write_counts('surname-records', ('section', 'record_id', 'surname', 'archive_reference'), surname_rows)


def annual(coverage):
    years = list(range(YEAR_LOW, YEAR_HIGH + 1))
    data = {(row['year'], row['section']): row for row in coverage}
    figure, axes = plt.subplots(2, 1, figsize=(11.5, 6.8))
    figure.subplots_adjust(left=0.11, right=0.95, top=0.78, bottom=0.19, hspace=0.60)
    header(figure, 'Рождения и смерти в Лукьянове', 'Из метрик выписано 55 лет. Гражданские акты 1919–1925 годов покрывают отдельные участки.')
    for axis, source, subtitle in zip(axes, ('church', 'civil'), ('Феодоровская церковь', 'Гражданские акты'), strict=True):
        for section, label, color, marker in (('births', 'Рождения', TEAL, 'o'), ('deaths', 'Смерти', BLUE, 's')):
            counts = [data[year, section][f'{source}_village_count'] for year in years]
            values = [value if value != '' else nan for value in counts]
            if source == 'church':
                axis.plot(years, values, color=color, linewidth=1.35, marker=marker, markersize=3.0, label=label)
            else:
                positive = [(year, value) for year, value in zip(years, counts, strict=True) if value != '' and value > 0]
                axis.scatter(*(zip(*positive)), color=color, marker=marker, s=22, label=label)
        axis.set_title(subtitle, loc='left', fontsize=12, color=INK)
        axis.set_axisbelow(True)
        axis.grid(axis='y', color=GRID)
        axis.spines[['top', 'right']].set_visible(False)
        axis.spines[['left', 'bottom']].set_color(GRID)
        axis.tick_params(length=0, labelcolor=INK)
    axes[0].axvspan(1918.6, 1919.4, color=GRID, zorder=-1)
    axes[0].legend(frameon=False, loc='upper left', ncol=2)
    axes[0].set_xlim(1863, 1920)
    axes[0].set_xticks([1864, *range(1870, 1920, 5), 1919])
    axes[1].set_xlim(1918.6, 1925.4)
    axes[1].set_ylim(bottom=0)
    axes[1].set_xticks(range(1919, 1926))
    figure.text(0.06, 0.096, 'Церковная книга 1919 года заканчивается в марте. За 1920 год известен только акт с хутора.',
                fontsize=9, color=MUTED)
    finish(figure, '1774-1925-births-and-deaths.png', SOURCE)


def age_number(row):
    value = row['age'].replace(',', '.').strip()
    if not re.fullmatch(r'\d+(?:\.\d+)?', value):
        return None
    years = float(value)
    unit = row['age_unit'].replace('ё', 'е').lower()
    if unit.startswith(('год', 'лет')):
        return years
    for units, divisor in ((('месяц',), 12), (('недел',), 52.1775), (('дней', 'день', 'дня'), 365.2425)):
        if unit.startswith(units):
            return years / divisor
    return None


def age_group(value):
    if value is None:
        return AGE_GROUPS[-1]
    for limit, label in zip((1, 5, 15, 25, 45, 65, 80), AGE_GROUPS):
        if value < limit:
            return label
    return AGE_GROUPS[-2]


def death_analysis(rows):
    entries = []
    groups = Counter()
    causes = Counter()
    cases = defaultdict(Counter)
    clusters = Counter()
    for row in rows:
        age = age_group(age_number(row))
        cause = row['cause_as_written'].strip()
        # Group only case/spacing and the introductory word. Original wording stays in the table.
        cause_key = re.sub(r'^от\s+', '', ' '.join(cause.lower().split()))
        recorded = row['date_as_written']
        month = int(recorded[5:7]) if re.match(r'^\d{4}-(0[1-9]|1[0-2])', recorded) else None
        entries.append((row['record_id'], row['year'], row['series'], row['date_calendar'], recorded,
                        month or '', row['age'], row['age_unit'], age, cause, row['archive_reference']))
        groups[age] += 1
        if cause_key and '?' not in cause_key and '[' not in cause_key:
            causes[cause_key] += 1
            if month:
                cases[cause_key][month] += 1
                clusters[row['year'], month, row['series'], cause_key] += 1
    write_counts('death-age-cause', ('record_id', 'year', 'series', 'calendar', 'date_as_written', 'month_as_written', 'age', 'age_unit',
                                   'age_group', 'cause_as_written', 'archive_reference'), entries)
    write_counts('death-causes-by-month', ('cause_group', *(str(month) for month in range(1, 13))),
                 ((key, *(values.get(month, 0) for month in range(1, 13))) for key, values in sorted(cases.items())))
    write_counts('death-causes-by-year-and-month', ('year', 'month_as_written', 'series', 'cause_group', 'records'),
                 ((*key, count) for key, count in sorted(clusters.items())))
    horizontal([(group, groups[group]) for group in AGE_GROUPS], 'Возраст умерших в Лукьянове',
               f'1774–1925 · {len(rows)} событий в выписках · Возраст округлён в самом источнике',
               '1774-1925-deaths-by-age.png', 'Число записей о смерти')
    ranked = sorted_counts(causes)[:10]
    if not ranked:
        return
    figure, axis = plt.subplots(figsize=(10.5, 6.9))
    figure.subplots_adjust(left=0.28, right=0.85, top=0.79, bottom=0.15)
    header(figure, 'Причины смерти по месяцам', 'Лукьяново · Десять частых читаемых формулировок · Месяцы в календаре записи')
    grid = [[cases[cause][month] for month in range(1, 13)] for cause, _ in ranked]
    image = axis.imshow(grid, cmap='Blues', aspect='auto')
    axis.set_xticks(range(12), MONTHS)
    axis.set_yticks(range(len(ranked)), [key for key, _ in ranked])
    for y, values in enumerate(grid):
        for x, count in enumerate(values):
            if count:
                axis.text(x, y, str(count), ha='center', va='center', fontsize=9,
                          color='white' if count > image.norm.vmax / 2 else INK)
    axis.tick_params(length=0, labelcolor=INK)
    axis.spines[:].set_visible(False)
    figure.colorbar(image, ax=axis, shrink=0.85, label='Число записей')
    finish(figure, '1774-1925-death-causes-by-month.png', SOURCE)
    chart_death_clusters(clusters)


def chart_death_clusters(clusters):
    groups = defaultdict(list)
    for (year, month, series, cause), count in clusters.items():
        if count >= 3 and series == 'church':
            groups[cause].append((year, month, count))
    if not groups:
        return
    figure, axis = plt.subplots(figsize=(11, 6.4))
    figure.subplots_adjust(left=0.11, right=0.92, top=0.78, bottom=0.23)
    header(figure, 'Группы смертей с одной причиной', 'Лукьяново · От трёх записей в одном месяце церковной книги')
    markers = ('o', 's', 'D', '^', 'P', 'X', 'v', '<', '>', '*', '+', '1')
    colors = (BLUE, TEAL, '#a45341', '#84704c', '#76538f', '#3c7f87', '#bd7038', '#9c4d71', '#5a793e', '#92975b', '#607481', '#3b69a1')
    if len(groups) > len(markers):
        raise ValueError('Добавьте символы для новых групп причин')
    for (cause, points), marker, color in zip(sorted(groups.items()), markers, colors):
        axis.scatter([year for year, _, _ in points], [month for _, month, _ in points],
                     s=[count * 15 for _, _, count in points], marker=marker, facecolors=color,
                     edgecolors='white', linewidths=0.55, alpha=0.86, label=cause)
    axis.set_xticks([1864, *range(1870, 1920, 5), 1919])
    axis.set_yticks(range(1, 13), MONTHS)
    axis.set_xlim(1863, 1920)
    axis.invert_yaxis()
    axis.set_axisbelow(True)
    axis.grid(color=GRID, linewidth=0.6)
    axis.spines[:].set_visible(False)
    axis.tick_params(length=0, labelcolor=INK, labelsize=9)
    axis.legend(loc='upper left', bbox_to_anchor=(-0.01, -0.13), ncol=6, frameon=False, fontsize=9)
    finish(figure, '1774-1925-death-cause-clusters.png', SOURCE)



def marriage_age(row, role):
    known = first_present(row, f'{role}_age', f'{role}_age_or_birth_as_written')
    match = re.fullmatch(r'(\d{1,2})(?:\s+год(?:а)?|\s+лет)?', known)
    return int(match[1]) if match else None


def marriage_analysis(rows):
    people = []
    ages = {role: [] for role in SUFFIX}
    orders = defaultdict(Counter)
    origins = defaultdict(Counter)
    for row in rows:
        for role in SUFFIX:
            age = marriage_age(row, role)
            locality = first_present(row, f'{role}_locality', f'{role}_residence')
            order = row[f'{role}_marriage_no']
            origins[role][locality] += 1
            orders[role][order] += 1
            if age is not None:
                ages[role].append(age)
            people.append((row['record_id'], row['year'], role, row[f'{role}_as_written'], locality,
                           first_present(row, f'{role}_age', f'{role}_age_or_birth_as_written'),
                           '' if age is None else age, order, row['archive_reference']))
    write_counts('marriage-participants', ('record_id', 'year', 'role', 'name_as_written', 'locality_as_written', 'age_as_written',
                                          'age_in_years', 'marriage_no', 'archive_reference'), people)
    write_counts('marriage-order', ('role', 'marriage_no', 'participants'),
                 ((role, order, count) for role, counts in orders.items() for order, count in sorted(counts.items())))
    write_counts('marriage-origins', ('role', 'locality_as_written', 'participants'),
                 ((role, locality, count) for role, counts in origins.items() for locality, count in sorted_counts(counts)))
    figure, (hist, bars) = plt.subplots(1, 2, figsize=(11.3, 5.8), gridspec_kw={'width_ratios': [1.4, 1]})
    figure.subplots_adjust(left=0.09, right=0.94, top=0.77, bottom=0.22, wspace=0.30)
    header(figure, 'Возраст и очередность браков', f'Лукьяново · Акты хотя бы с одним участником из села ({len(rows)})')
    for role, color in zip(SUFFIX, (BLUE, TEAL), strict=True):
        values = ages[role]
        if values:
            hist.hist(values, bins=list(range(15, 86, 5)), alpha=0.55, color=color,
                      label=f'{SUFFIX[role]} · медиана {median(values):g}')
    hist.set_xlabel('Возраст, лет')
    hist.set_ylabel('Число участников')
    hist.legend(frameon=False, fontsize=8)
    order_ticks = ['1', '2', '3', '']
    xpos = list(range(len(order_ticks)))
    for role, color, shift in zip(SUFFIX, (BLUE, TEAL), (-0.17, 0.17), strict=True):
        bars.bar([x + shift for x in xpos], [orders[role][order] for order in order_ticks],
                 width=0.32, color=color, label=SUFFIX[role])
    bars.set_xticks(xpos, ['Первый', 'Второй', 'Третий', 'Не указан'])
    bars.set_ylabel('Число участников')
    bars.legend(frameon=False, fontsize=8)
    for axis in (hist, bars):
        axis.set_axisbelow(True)
        axis.grid(axis='y', color=GRID)
        axis.spines[['top', 'right']].set_visible(False)
        axis.spines[['left', 'bottom']].set_color(GRID)
        axis.tick_params(length=0, labelcolor=INK, labelsize=9)
    finish(figure, '1774-1925-marriage-ages-and-order.png', SOURCE)
    chart_marriage_origins(origins)


def chart_marriage_origins(origins):
    checked = defaultdict(Counter)
    for role, counts in origins.items():
        for locality, count in counts.items():
            if not locality or '?' in locality or '[' in locality:
                continue
            place = locality.split(',', 1)[0].strip()
            if village_class(place) == 'village':
                place = 'Лукьяново'
            checked[role][place] += count
    places = [place for place, _ in sorted_counts(checked['groom'] + checked['bride'])[:10]]
    figure, axis = plt.subplots(figsize=(9, 6.6))
    figure.subplots_adjust(left=0.32, right=0.92, top=0.79, bottom=0.19)
    header(figure, 'Откуда были женихи и невесты', 'Лукьяново · Читаемые селения из актов хотя бы с одним участником из села')
    for role, color, shift in zip(SUFFIX, (BLUE, TEAL), (-0.17, 0.17), strict=True):
        axis.barh([index + shift for index in range(len(places))], [checked[role][place] for place in places],
                  height=0.32, color=color, label=SUFFIX[role])
    axis.set_yticks(range(len(places)), places)
    style(axis, max((checked['groom'] + checked['bride']).values()) * 1.06, 'Число участников')
    axis.legend(loc='lower right', frameon=False)
    finish(figure, '1774-1925-marriage-origins.png', SOURCE)



def infants(by_section):
    # The curated list cites examples verified from both original events.
    candidates = list(read_tsv(TABLES / 'infant-links.tsv'))
    records = {row['record_id']: row for section in ('births', 'deaths') for row in by_section[section]
               if row['count_status'] == 'visible'}
    result = []
    used_births, used_deaths = set(), set()
    for evidence in candidates:
        birth_id, death_id = evidence['birth_id'], evidence['death_id']
        try:
            first, second = records[birth_id], records[death_id]
        except KeyError as error:
            raise ValueError(f'В сведённой выписке отсутствует {error}') from error
        if birth_id in used_births or death_id in used_deaths:
            raise ValueError(f'Младенческая смерть учтена дважды: {death_id}')
        used_births.add(birth_id)
        used_deaths.add(death_id)
        birth = date.fromisoformat(first['date_gregorian'])
        death = date.fromisoformat(second['date_gregorian'])
        try:
            birthday = birth.replace(year=birth.year + 1)
        except ValueError:
            birthday = birth.replace(year=birth.year + 1, month=3, day=1)
        if not birth <= death < birthday:
            raise ValueError(f'Сопоставление {birth_id} и {death_id} выходит за границы первого года жизни')
        result.append((birth_id, death_id, first_present(first, 'child_as_written', 'child'), birth.isoformat(),
                       death.isoformat(), (death - birth).days, first['locality_class'], evidence['evidence'], first['archive_reference'], second['archive_reference']))
    write_counts('infant-links', ('birth_id', 'death_id', 'child_as_written', 'birth_gregorian', 'death_gregorian', 'age_days',
                                 'locality_class', 'evidence', 'birth_reference', 'death_reference'), result)
    return result


def name_analysis(rows):
    names = defaultdict(Counter)
    for row in rows:
        child = first_present(row, 'child_as_written', 'child')
        name = child.split(' ', 1)[0].strip()
        if NAME_PATTERN.fullmatch(name):
            decade = row['year'] // 10 * 10
            names[decade][name] += 1
    write_counts('birth-names', ('decade', 'given_name_as_written', 'children'),
                 ((decade, name, count) for decade, counts in sorted(names.items()) for name, count in sorted_counts(counts)))
    if not names:
        return
    labels = sorted({label for counts in names.values() for label, _ in sorted_counts(counts)[:3]})
    decades = sorted(names)
    figure, axis = plt.subplots(figsize=(9.5, max(5.5, 2.6 + len(labels) * 0.34)))
    figure.subplots_adjust(left=0.21, right=0.85, top=0.79, bottom=0.16)
    header(figure, 'Имена детей по десятилетиям', 'Лукьяново · Показаны имена из первых трёх по частоте хотя бы в одном десятилетии')
    grid = [[names[decade][name] for decade in decades] for name in labels]
    image = axis.imshow(grid, cmap='Blues', aspect='auto')
    axis.set_xticks(range(len(decades)), decades)
    axis.set_yticks(range(len(labels)), labels)
    for y, values in enumerate(grid):
        for x, count in enumerate(values):
            if count:
                axis.text(x, y, str(count), ha='center', va='center', fontsize=9,
                          color='white' if count > image.norm.vmax / 2 else INK)
    axis.tick_params(length=0, labelcolor=INK)
    axis.spines[:].set_visible(False)
    figure.colorbar(image, ax=axis, shrink=0.85, label='Число детей')
    finish(figure, '1774-1925-birth-names.png', SOURCE)


def participant_evidence(by_section):
    records = {row['record_id']: row for rows in by_section.values() for row in rows}
    occurrences = []
    for row in read_tsv(TABLES / 'participants-verified.tsv'):
        rec = records[row['record_id']]
        occurrences.append((*row.values(), rec['archive_reference']))
    write_counts('participants-verified', ('record_id', 'role', 'name_as_written', 'family_description', 'note', 'archive_reference'),
                 occurrences)
    labels = {'godparent': 'Восприемники', 'witness': 'Поручители'}
    by_role = defaultdict(Counter)
    for _, role, name, *_ in occurrences:
        by_role[role][name] += 1
    items = sorted_counts(by_role['godparent'] + by_role['witness'])
    names = [name for name, count in items if count >= 2]
    if not names:
        return
    figure, axis = plt.subplots(figsize=(9, 5.6))
    figure.subplots_adjust(left=0.33, right=0.94, top=0.77, bottom=0.21)
    header(figure, 'Восприемники и поручители', 'Лукьяново · Повторяющиеся имена в проверенных выписках')
    offsets = [0] * len(names)
    for role, color in zip(labels, (BLUE, TEAL), strict=True):
        values = [by_role[role][name] for name in names]
        axis.barh(names, values, height=0.58, left=offsets, color=color, label=labels[role])
        offsets = [old + value for old, value in zip(offsets, values, strict=True)]
    style(axis, max(offsets) * 1.15, 'Число проверенных записей')
    axis.legend(loc='lower right', frameon=False)
    finish(figure, '1774-1925-repeat-participants.png',
           'В выборке выделены Ломановы и семьи, с которыми они связаны крещениями и браками.\n' + SOURCE)


def main():
    by_section = {}
    for section in SECTIONS:
        by_section[section] = list(read_tsv(TABLES / f'all-{section}.tsv'))
        for row in by_section[section]:
            row['year'] = int(row['year'])
    coverage = list(read_tsv(TABLES / 'analysis-coverage.tsv'))
    for row in coverage:
        row['year'] = int(row['year'])
        for series in ('church', 'civil'):
            column = f'{series}_village_count'
            if row[column]:
                row[column] = int(row[column])
    village = village_rows(by_section)
    surnames(village)
    annual(coverage)
    death_analysis(village['deaths'])
    marriage_analysis(village['marriages'])
    infants(by_section)
    name_analysis(village['births'])
    participant_evidence(by_section)


if __name__ == '__main__':
    main()
