#!/usr/bin/env python3
import csv
from calendar import monthrange
import re
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path


TABLES = Path(__file__).resolve().parent
BOOK = TABLES.parent / 'lukyanovo-metrical-book'
ARCHIVE = 'https://archive.admoblkaluga.ru/gako/object/'
SECTIONS = ('births', 'marriages', 'deaths')
VILLAGE = re.compile(r'\bлукьянов[оае]\b', re.IGNORECASE)
FARM = re.compile(r'\bхутор\w*\b', re.IGNORECASE)
WORD = re.compile('[А-ЯЁІѢ][а-яёіѣ-]+')
DUPLICATES = {
    'church-1884-deaths-M16b': 'duplicate',
    'church-1885-deaths-F45': 'possible_duplicate',
    'church-1887-deaths-M49x': 'duplicate',
    'church-1889-deaths-F66': 'possible_duplicate',
}
LOMANOV_FORMS = {'ломанов', 'ломонов', 'ламанов'}
YEARLY_PARTIAL = {1888: {'deaths'}, 1919: set(SECTIONS)}


def read_tsv(path):
    with path.open(encoding='utf-8', newline='') as stream:
        reader = csv.DictReader(stream, delimiter='\t')
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f'{path.name}:{reader.line_num}: число полей расходится с заголовком')
            yield row


def write_tsv(name, columns, rows):
    with (TABLES / f'{name}.tsv').open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, columns, delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def first_present(row, *fields):
    return next((row[field] for field in fields if row.get(field)), '')


def village_class(locality):
    if FARM.search(locality):
        return 'farm'
    if VILLAGE.search(locality):
        return 'uncertain' if '?' in locality or 'рощинск' in locality.lower() else 'village'
    if locality and locality != 'место не указано':
        return 'other'
    return 'unknown'


def record_locality(row, series, section):
    if section == 'marriages':
        values = {row['groom_locality'], row['bride_locality']} if series == 'church' else {row['groom_residence'], row['bride_residence']}
    else:
        values = {row.get(key, '') for key in ('locality_as_written', 'birth_place', 'death_place', 'residence')}
    classes = {village_class(value) for value in values}
    for scope in ('village', 'uncertain', 'farm', 'other'):
        if scope in classes:
            return scope
    if 'лукьяновск' in row.get('burial_place', '').lower():
        return 'burial_only'
    return 'unknown'


def date_iso(value, calendar):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
        return ''
    if calendar == 'julian':
        year, month, day = map(int, value.split('-'))
        # Gregorian difference in the nineteenth century was 12 days. In 1900
        # the Julian leap day is 13 March Gregorian, then the gap is 13 days.
        days = 29 if month == 2 and year % 4 == 0 else monthrange(year, month)[1]
        if not 1 <= day <= days:
            return ''
        offset = 12 if (year, month) < (1900, 3) else 13
        return (date(year, month, 1) + timedelta(days=day - 1 + offset)).isoformat()
    if calendar == 'gregorian':
        return date.fromisoformat(value).isoformat()
    return ''


def name_tokens(value):
    name = value.split(',', 1)[0].strip()
    parts = name.split()
    return parts if all(WORD.fullmatch(part) for part in parts) else []


def last_name(value, minimum_words):
    parts = name_tokens(value)
    if len(parts) < minimum_words:
        return ''
    word = parts[-1]
    if word.lower().endswith(('вич', 'вна', 'евна', 'ична', 'лоет')):
        return ''
    return word


def surname_group(surname):
    for ending, replacement in (('ская', 'ский'), ('цкая', 'цкий'), ('овая', 'овый'), ('ова', 'ов'), ('ева', 'ев'), ('ёва', 'ёв'), ('ина', 'ин')):
        if surname.lower().endswith(ending):
            surname = surname[:-len(ending)] + replacement
            break
    return 'Ломанов' if surname.lower() in LOMANOV_FORMS else surname


def surname_indexes(section, row, series, record_id):
    if section == 'marriages':
        return {f'{role}_surname': last_name(row[f'{role}_as_written'], 3) for role in ('groom', 'bride')}
    if section == 'births':
        if series == 'civil' and (surname := last_name(row['child'], 2)):
            return {'surname': surname, 'surname_from': 'child'}
        if record_id == 'church-1906-births-F9':
            return {'surname': 'Ломонов', 'surname_from': 'father_parish_correction'}
        father = first_present(row, 'father_as_written', 'father')
        if father:
            surname = last_name(father, 3)
            return {'surname': surname, 'surname_from': 'father' if surname else ''}
        surname = last_name(first_present(row, 'mother_as_written', 'mother'), 3)
        return {'surname': surname, 'surname_from': 'mother' if surname else ''}
    surname = last_name(first_present(row, 'deceased_as_written', 'deceased'), 2 if series == 'civil' else 3)
    if surname:
        return {'surname': surname, 'surname_from': 'deceased'}
    relative = re.fullmatch(r'(?:сын|дочь) (.+)', row.get('relative_as_written', ''), re.IGNORECASE)
    surname = last_name(relative[1], 3) if relative else ''
    return {'surname': surname, 'surname_from': 'parent_as_written' if surname else ''}


def refs_for_church(row, cases):
    refs = []
    for kind in ('parish', 'consistory'):
        code, oid = cases.get(f'{kind}_code', ''), cases.get(f'{kind}_id', '')
        fallback = 'frame_' + code.replace('Ф-', 'f', 1).replace('/', '_')
        frame = first_present(row, f'{kind}_frame', fallback)
        if frame:
            if not oid:
                raise ValueError(f'Нет шифра {kind} для {row["act_no"]}')
            refs.append(f'{code}, кадр {frame} {ARCHIVE}{oid}')
    if cause_frame := row.get('cause_frame'):
        refs.append(f'{cases["parish_code"]}, кадр {cause_frame} (причина) {ARCHIVE}{cases["parish_id"]}')
    if not refs:
        raise ValueError(f'Нет кадра для {row["act_no"]}')
    return ' · '.join(refs)


def ref_for_civil(year, section, row):
    if year in (1919, 1920):
        code, oid = 'Ф-33/6/1373', '7772993'
    elif year == 1921 or (year, section) == (1923, 'marriages') and int(row['act_no']) <= 27:
        code, oid = 'Р-1862/2/147', '234827689'
    elif year == 1922:
        code, oid = 'Р-1862/2/148', '234833613'
    elif year == 1923:
        code, oid = 'Р-1862/3/89', '680771837'
    elif year == 1924 and ('Абрамовская' in row['act_no'] or 'д. 197' in row['notes']):
        code, oid = 'Р-1862/3/197', '682606746'
    elif year == 1924:
        code, oid = 'Р-1862/3/90', '680773060'
    elif year == 1925 and 'д. 385' in row['notes']:
        code, oid = 'Р-1862/2/385', '237505955'
    elif year == 1925 and 'д. 386' in row['notes']:
        code, oid = 'Р-1862/2/386', '237506148'
    else:
        raise ValueError(f'Укажите шифр для {year}-{section}, акт {row["act_no"]}')
    folio = f'л. {row["folio"]}, ' if row['folio'] else ''
    return f'{code}, {folio}кадр {row["frame"]} {ARCHIVE}{oid}'


def records():
    cases = {int(row['year']): row for row in read_tsv(BOOK / 'cases.tsv')}
    files = sorted(TABLES.glob('*.tsv'))
    seen = Counter()
    for path in files:
        match = re.fullmatch(r'(civil-)?(\d{4})-(births|marriages|deaths)', path.stem)
        if not match:
            continue
        civil, year_text, section = match.groups()
        series = 'civil' if civil else 'church'
        year = int(year_text)
        for line, row in enumerate(read_tsv(path), 2):
            raw_id = f'{series}-{year}-{section}-{row.get("sex", "")}{row["act_no"]}'.replace(' ', '_')
            seen[raw_id] += 1
            record_id = raw_id if seen[raw_id] == 1 else f'{raw_id}.{seen[raw_id]}'
            raw_date = first_present(row, 'birth_os', 'death_os', 'date_os', 'birth_date', 'death_date', 'date')
            calendar = 'gregorian' if civil else ('julian' if year < 1918 else 'uncertain')
            reference = ref_for_civil(year, section, row) if civil else refs_for_church(row, cases[year])
            yield section, {
                'record_id': record_id, 'year': year, 'series': series, 'locality_class': record_locality(row, series, section),
                'count_status': DUPLICATES.get(record_id, 'visible'), 'date_as_written': raw_date, 'date_calendar': calendar,
                'date_gregorian': date_iso(raw_date, calendar), **surname_indexes(section, row, series, record_id),
                'archive_reference': reference, 'source_file': path.name, 'source_line': line, **row,
            }


def build_lists(by_section):
    for section, rows in by_section.items():
        columns = list(dict.fromkeys(key for row in rows for key in row))
        write_tsv(f'all-{section}', columns, rows)


def build_coverage(by_section):
    early = {int(row['year']): row['cases'] for row in read_tsv(BOOK / 'early-coverage.tsv')}
    counts = Counter((row['year'], row['series'], section) for section, rows in by_section.items() for row in rows)
    village_counts = Counter((row['year'], row['series'], section) for section, rows in by_section.items() for row in rows
                             if row['locality_class'] == 'village' and row['count_status'] == 'visible')
    known_years = {year for year, series, section in counts if series == 'church'}
    result = []
    for year in range(1774, 1926):
        for section in SECTIONS:
            church = counts.get((year, 'church', section))
            civil = counts.get((year, 'civil', section))
            if church:
                state = 'partial' if section in YEARLY_PARTIAL.get(year, set()) else 'transcribed_first_pass'
            elif (year, section) == (1915, 'marriages'):
                state, church = 'zero_recorded', 0
            elif year in early:
                state = 'catalogue_only'
            elif year in known_years or year < 1920:
                state = 'source_not_located'
            else:
                state = 'outside_corpus'
            result.append({'year': year, 'section': section, 'church_status': state,
                           'church_rows': '' if church is None else church,
                           'church_village_count': '' if church is None else village_counts[year, 'church', section],
                           'civil_status': 'partial' if civil else 'no_transcription',
                           'civil_rows': '' if civil is None else civil,
                           'civil_village_count': '' if civil is None else village_counts[year, 'civil', section],
                           'early_cases': early.get(year, '')})
    write_tsv('analysis-coverage', list(result[0]), result)
    return result


def main():
    by_section = defaultdict(list)
    for section, row in records():
        by_section[section].append(row)
    build_lists(by_section)
    build_coverage(by_section)


if __name__ == '__main__':
    main()
