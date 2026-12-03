# Relationship finder: research and recommendation

Status: research only. No implementation or deployment.

## Recommendation

Keep the existing static viewer and its reviewed public JSON. Add a small, dependency-free graph query and an original Russian formatter if implementation is approved. The MIT-licensed genealogy-mcp formatter is the best small reference to adapt; use Gramps and GEDKeeper as broader behavioral references, not source to copy. Allow two selections from existing cards or search, reverse the direction explicitly, and show the actual chain under the label. An unnameable route is still a valid result; do not make up a Russian kinship term.

## Candidates

| Candidate | Verified capabilities | Fit for this site |
| --- | --- | --- |
| [genealogy-mcp, kinship.py](https://github.com/igormel81/genealogy-mcp/blob/main/src/genealogy_mcp/kinship.py) | Python with [MIT license](https://github.com/igormel81/genealogy-mcp/blob/main/LICENSE); maps ancestor distances and sex to Russian labels. Verified five sample cases, including `двоюродная сестра` and `единоутробный брат`. | Best small formatter candidate to adapt (preserve the MIT notice if ported). It does not derive evidence-aware paths from this site’s graph, its text-chain parser rejects a marriage in the middle, and masked people need our own neutral wording. Do not copy its DNA estimates into the site. |
| [Gramps Russian calculator](https://github.com/gramps-project/gramps/blob/maintenance/gramps61/gramps/plugins/rel/rel_ru.py) | Python; Russian designated and descriptive names, with full/half/step sibling distinctions. The file is GPL-2.0-or-later. | Best reference for phrasing and tests, not a standalone browser dependency. |
| [GEDKeeper](https://github.com/Serg-Norseman/GEDKeeper/blob/master/externals/kinships.yaml) | C# genealogy application; directional graph, shortest path, rule reduction, and composite descriptions; it resolves numbered labels through [its Russian localization](https://github.com/Serg-Norseman/GEDKeeper/blob/master/locales/Russian.lng#L349-L381). The project is [GPLv3](https://github.com/Serg-Norseman/GEDKeeper/blob/master/LICENSE). | A useful algorithm reference. Selecting only a shortest path would conceal separate, better evidenced paths. |
| [gene_archive: «Как мы связаны»](https://github.com/igormel81/gene_archive/blob/main/README.ru.md#L56-L69) | The closest browser-only Russian UX; [JavaScript](https://github.com/igormel81/gene_archive/blob/main/gene_archive/engine/web/app.js#L1040-L1130) searches paths and shows a chain. [AGPLv3 application](https://github.com/igormel81/gene_archive/blob/main/LICENSE), not a standalone npm calculator. | Good interface reference. Its nearest-ancestor choices can hide alternatives; do not copy its inference of half-siblings from unequal parent lists or spouses from co-parents. |
| [webtrees Russian tests](https://github.com/fisharebest/webtrees/blob/main/tests/Unit/I18N/Languages/RussianTest.php#L690-L740) | GPLv3 PHP application with Russian terms for adoption and in-laws, including inverse names. | Good semantic test reference, not a local browser library. |
| [Vesta Extended Relationships](https://github.com/vesta-webtrees-2-custom-modules/vesta_extended_relationships) | GPLv3 PHP module for webtrees; additional graph modes and common ancestors. Its README lists English, German, Slovak and Dutch for proper language-specific relationship names. | Good reference for showing common ancestors and alternatives; no documented Russian formatter in this module and not client-only. |
| [read-gedcom](https://github.com/arbre-app/read-gedcom), [relatives-tree](https://github.com/SanichKotikov/relatives-tree) | MIT-licensed TypeScript/JavaScript utilities for GEDCOM reading and tree layout, respectively. Neither is documented as a general Russian relationship-name engine. | We already have the parser, graph and layout. Neither removes the need to implement the query and labels. |

## Constraints visible in current data

Snapshot after the four-record archival update: 92 publicly rendered people, 45 family records (24 confirmed, 21 hypotheses), three explicit marriage records, two groups with children but no recorded parents, and no GEDCOM `PEDI` records. Source: repository [public GEDCOM](../data/public.ged) and [renderer](../scripts/render.py). The site has some records with no published sex, including masked people. Family status is not the same thing as a person's confirmed existence.

The browser should receive no new personal data. Reuse public IDs, existing masked names and already published links, with no server lookup, analytics payload, third-party CDN, private GEDCOM or newly exposed metadata. Never infer sex from a masked name, patronymic, or GEDCOM family role. Do not equate co-parentage with a marriage; the renderer explicitly separates these already.

## Proposed behavior

1. **Find the strongest supported path, not just the shortest.** Search confirmed parent links first; show a separate possible path if it needs unverified or hypothetical links. Use the best evidence available for each edge; with the current model, a hypothetical family record cannot yield a confirmed ancestry edge. Keep cycles from becoming evidence; do not use repeated people in a displayed chain.
2. **Find ancestry before mixing in marriage.** Build reverse ancestor maps for the selected pair, preserve equally relevant common ancestors, and use the number of parent steps on each side to distinguish direct ascent/descent, siblings, aunts/uncles and same-generation cousins. Group two shared grandparents for one displayed route where the rest of the chain is identical. If an equally short or better-supported route is genuinely distinct, show it separately. A separately labeled marriage route uses only a recorded marriage. Two children listed together without a named parent can be described as members of a documented or hypothetical sibling group; do not draw an invented parent.
3. **Name what the graph can support.** Use familiar labels where unambiguous: `бабушка`, `внук`, `двоюродная сестра`. When a word is ambiguous, generations differ, or sex is unavailable, prefer a plain Russian description plus the chain. For example, `дочь двоюродного брата` or `на одно поколение младше; общий предок …`. When only one shared parent is known, say so without calling the siblings half-siblings. Same rule for adoption, step relations and biological kinship: type a link only when the source explicitly supports it. An explicit adoptive relationship can be labeled in a later version when the data distinguishes it.
4. **Never conclude unrelatedness from an incomplete tree.** Show `Связь в этом древе не найдена` when no path exists. Display the selected direction in the result itself, with an explicit swap control. An example already supported by the graph: Galina Petrovna is Evgenii’s grandmother; reversed, Evgenii is her grandson. Keep the masked parent label in the chain.

## V1 acceptance checklist

- Works in the deployed static pages and in a downloaded copy; no API.
- Keyboard selection, direction swap and a copyable or shareable link containing only public IDs; existing tree and list navigation remain unchanged.
- Common Russian labels for direct relatives and familiar collateral cases; explain mixed or distant routes in words.
- Confirmed and possible routes are visibly different. No fabricated links, masked data or claim of no real kinship.
- Test direct and reverse directions, common-ancestor ties, a shorter hypothetical vs. longer confirmed path, missing sex, incomplete sibling parentage, a parentless group, co-parents with no marriage, disconnected people, cycles, and same-person selection.
- Do not use a generic graph library unless measurements later show a genuine need. For this snapshot, a local index plus two bounded graph walks is enough; there is no need to precompute all pairs or import another viewer.
