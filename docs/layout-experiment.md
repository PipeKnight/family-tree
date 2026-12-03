# Family board: a reproducible ELK experiment

**Decision:** keep the existing board layout as the default. ELK removes roughly three quarters of the geometric crossings on the current tree, but inserts other people's cards between seven pairs of co-parents. The current board keeps all 25 pairs together. Fewer crossed lines do not, on their own, make a pedigree easier to read.

## What was measured

`tools/layout-lab/bench.cjs` runs the **actual** `familyBoard()` function from `scripts/tree.html` and a prototype using [ELK Layered](https://eclipse.dev/elk/reference/algorithms/org-eclipse-elk-layered.html). The ELK model uses one vertex per person and one small, separate junction per family. Directed lines enter a family from each recorded parent and leave it at the **top** of each recorded child. This does not invent a marriage, parent or gender. It supports families with one or neither parent recorded and multiple families incident to a person. Explicit north/south ports and orthogonal routes allow tests to check the destination of every child edge. Layout does not change the GEDCOM.

Baseline: `c6b214a`, 97 public people, including the expanded family in Lukyanovo. The synthetic graph adds five branching generations, some people with two families, and several alternative parent links. It contains no personal data. Figures are geometric counts, not visual preference scores.

| Dataset | Layout | Proper crossings | Co-parent pairs separated by other cards | Child arrow targets |
| --- | --- | ---: | ---: | ---: |
| Public: 97 people, 46 families | Published board | 57 | 0 / 25 | 64 / 64 |
| Same public graph | ELK | 15 | 7 / 25 | 64 / 64 |
| Synthetic: 476 people, 125 families | Published board | 788 | 8 / 121 | 367 / 367 |
| Same synthetic graph | ELK | 272 | 18 / 121 | 367 / 367 |

- No person-card overlaps, unrelated family lines entering a card envelope, or co-parents on different rows were detected in any of these four runs. The test uses conservative **162×150 px** rectangular envelopes, not actual text bounds.
- A crossing is a strict, interior horizontal/vertical centerline intersection between distinct families, counted once per family pair and coordinate. Endpoint touches, collinear stretches, intended same-family junctions, corner rounding and the visual clearance stroke are not crossings in this metric. More detailed visual review still matters.
- Every model family/child pair must be present in the output, including when a child has several family records. The ELK check also verifies where each edge physically enters its child's card. `tests/test_wire_routing.py` separately guards the board's actual arrow port and regression involving adjacent maternal/paternal branches.
- ELK itself only computes geometry, not SVG, arrowheads, evidence styling, or a genealogy viewer. Disconnected placement and component titles in the production board are deliberate. ID-only SVGs below are debug diagrams, not a finished replacement for the site.

## Reproduce locally

With Node.js, npm and Python 3, from the repository root:

```sh
cd tools/layout-lab
npm ci --ignore-scripts --no-audit --no-fund
npm run bench
# Optional: write one anonymous (public IDs only) diagnostic SVG per dataset/layout.
mkdir -p previews
LAYOUT_SVG_DIR=previews npm run bench
```

Only the dependency install needs a network connection. The benchmark fixes the inputs to `data/public.ged` and its public ID mapping; it never opens private archives. It prints JSON lines and assertions fail for lost cards or child edges. The lockfile pins [elkjs](https://github.com/kieler/elkjs) 0.12.2 with an integrity hash. That release [declares](https://github.com/kieler/elkjs/blob/master/package.json) `EPL-2.0 OR GPL-3.0-or-later`; see the [upstream license](https://github.com/kieler/elkjs/blob/master/LICENSE.md). The package is a developer-only dependency. The site, browser and normal Pages build do not import it. The bundled build would otherwise be about 1.65 MB raw / 0.48 MB gzip.

## What to try before switching the site

Keep connected partner blocks contiguous, either by contracting them into a layout vertex with dedicated per-person ports, or by retaining the board's generation/partner ordering and optimizing only routing. Preserve distinct ports for alternative parentage, evidence/uncertainty strokes, the main/detached group separation, keyboard navigation and camera anchoring. Compare both options with the same metrics and inspect key families and a larger real graph visually. If a candidate reduces crossings **without** regressing adjacency or arrow fidelity, precompute public positions/routes during the Pages build rather than bundling ELK for every visitor. Keep the existing local layout as a fallback for the standalone viewer.
