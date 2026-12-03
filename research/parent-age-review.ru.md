# Возраст родителей: проверка публичного древа

Диапазон для проверки: **16–42 полных года включительно**. Это порог для ручной проверки, не биологическое ограничение и не доказательство ошибки. Учтены 170 биологических связей, повторения сведены к одной связи с самым сильным статусом. Для 19 возраст можно проверить по датам или их календарным границам: все в диапазоне (13 подтверждённых, 6 гипотетических). Для оставшейся 151 связи строгого вывода нет. Ни одна гипотеза не вышла за порог даже в подсказках по разнице написанных годов.

## Десять подсказок: указанная разница годов, не точный возраст

| Родитель | Ребёнок | Лет по указанным годам |
| --- | --- | ---: |
| [Пелагея Фёдорова Меринова](https://pipeknight.github.io/family-tree/tree/#p67) | [Михаил Фёдоров Меринов](https://pipeknight.github.io/family-tree/tree/#p137) | 12 |
| [Ефим Матвеев Маслеников](https://pipeknight.github.io/family-tree/tree/#p59) | [Анна Ефимова Масленикова](https://pipeknight.github.io/family-tree/tree/#p117) | 43 |
| [Марина Тимофеева Масленикова](https://pipeknight.github.io/family-tree/tree/#p60) | [Анна Ефимова Масленикова](https://pipeknight.github.io/family-tree/tree/#p117) | 43 |
| [Арина Ларионовна Масленникова](https://pipeknight.github.io/family-tree/tree/#p26) | [Анна Павловна Масленникова](https://pipeknight.github.io/family-tree/tree/#p14) | 44 |
| [Матвей Савельев Маслеников](https://pipeknight.github.io/family-tree/tree/#p57) | [Васса Матвеева Масленикова](https://pipeknight.github.io/family-tree/tree/#p135) | 44 |
| [Павел Осипович Масленников](https://pipeknight.github.io/family-tree/tree/#p27) | [Валентин Павлович Масленников](https://pipeknight.github.io/family-tree/tree/#p35) | 44 |
| [Сава Иванов Маслеников](https://pipeknight.github.io/family-tree/tree/#p56) | [Матвей Савельев Маслеников](https://pipeknight.github.io/family-tree/tree/#p57) | 44 |
| [Фёдор Иванов Меринов](https://pipeknight.github.io/family-tree/tree/#p66) | [Филип Фёдоров Меринов](https://pipeknight.github.io/family-tree/tree/#p138) | 44 |
| [Павел Осипович Масленников](https://pipeknight.github.io/family-tree/tree/#p27) | [Мария Павловна Масленникова](https://pipeknight.github.io/family-tree/tree/#p13) | 46 |
| [Павел Осипович Масленников](https://pipeknight.github.io/family-tree/tree/#p27) | [Анна Павловна Масленникова](https://pipeknight.github.io/family-tree/tree/#p14) | 48 |

**В первую очередь:** Пелагея → Михаил. В [одной ревизии](https://metriki.gaso-ural.ru/show/images/1385696/) прежние возрасты записаны как 29 и 19½. Это самостоятельная причина перепроверить именно биологическое материнство старшего ребёнка: возможны мачеха, иной смысл семейной записи или ошибка возраста. Возможное имя ранней супруги Фёдора в OCR 1763 г. — лишь направление для проверки оригинала. Ни эту, ни другие связи по одному расчёту не меняли.

Команда: `python3 scripts/check_parent_ages.py --public data/public.ged`. Вариант `--json` для обработки результатов; без `--public` скрипт выводит только агрегаты. Приблизительные и оценочные даты не получают выдуманного интервала точности. Личного отчёта закрытого древа в репозитории нет.
