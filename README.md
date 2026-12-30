# Family Tree

[Русская версия](README.ru.md) · **[Open the latest interactive tree](https://pipeknight.github.io/family-tree/)** · [Download the public GEDCOM](data/public.ged) · [Searchable name index](PEOPLE.md)

This repository tracks a public, historical subset of the family tree in GEDCOM 5.5.1. GitHub Actions rebuilds and publishes the standalone HTML from the main branch. For an offline copy, download the `family-tree-html` artifact from the [latest successful build](https://github.com/PipeKnight/family-tree/actions/workflows/render-tree.yml) and open `index.html`.

## Reading the tree

Use **Древо** for the full interactive board, or **Список и карточки** for the list. Selecting a person opens their card and centers the camera without hiding other branches. Pan, zoom, use **Вместить** to fit the whole board, or search for a name in Cyrillic or Latin. The viewer works offline after download. It shows Russian-formatted dates; the source GEDCOM keeps standard GEDCOM date syntax.

A historical record may identify someone without establishing how they connect to the rest of the tree. A question mark flags a hypothesis. Confirmed family relationships within a historical record do not confirm a connection to another branch.

## Research records

- [Source index (Russian)](SOURCES.ru.md): documents, catalogue entries, search leads, and what each establishes.
- [Lukyanovo parish registers by year (Russian)](research/lukyanovo-metrical-book/README.ru.md).
- [Archive request queue (Russian)](requests/README.ru.md): one draft per request, with filing details and status.
- [Media index](media/README.md): maps and provenance, with room for portraits and grave photographs.

## Build locally

Requires Python 3; no third-party packages.

```sh
python3 scripts/render.py --public data/public.ged dist/index.html
python3 -m unittest discover -s tests -v
```

For a local copy of the complete Pages site (including the Kensha article), install Pandoc and run:

```sh
python3 scripts/render.py --public --site data/public.ged dist/index.html
python3 scripts/render_kensha_article.py dist
```

## Updating the public tree

Historical profiles show military events in chronological order. Mark each reviewed `1 EVEN` (with a `2 TYPE` title) or military rank in `1 OCCU` with `2 _MILITARY Y`. Cite the primary record first in `2 SOUR`. Its optional `3 _PUBLIC_URL` selects a specific folio. Otherwise the viewer uses a standalone record URL from that source. Only recognized archive URL formats are accepted. Use `2 _PUBLIC_DETAIL` for reviewed context such as conflicting dates. Ordinary note text stays out of profiles. A missing person report does not set a death date.

Keep the full working GEDCOM outside this public repository. Commit only the reviewed public export at `data/public.ged`. The owner has opted to publish his name and birth details recorded in the family tree. His parents and sister appear only under masked names in the tree, with no dates or other personal details; they are excluded from the public name indexes. Other published people use their recorded Russian names and GEDCOM `ROMN` transliteration; unknown patronymics are left blank. Never add private notes, photographs, addresses, or contact details. Use stable GEDCOM IDs and cite publishable archival sources. The public renderer requires an explicit `1 _PUBLIC Y` marker on every individual, but CI is not a substitute for review: a rejected commit is still visible in Git history.

After changing the public GEDCOM, regenerate the repository name index:

```sh
python3 scripts/name_index.py data/public.ged > PEOPLE.md
```

[Optional encrypted backup in the same repository](docs/private-backup.md).
