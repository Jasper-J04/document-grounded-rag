# A3 poster collection

Ten English designs for **AIMS 5701 LZ08, Document-Grounded Answer Generation with Evidence Checking**. Each shows the system architecture, the controlled retrieval and checking experiments, the measured results and a real browser capture.

[![Ten A3 poster designs](gallery.png)](gallery.png)

| Design | A3 orientation | Layout | Title / body type | Print PDF | tldraw board |
| --- | --- | --- | --- | --- | --- |
| 01 Research Grid | Portrait | Sage palette with a full-width pipeline over a two-column study grid | Space Grotesk / Inter | [PDF](../pdf/posters/01-research-grid.pdf) | [Board](tldraw/01-research-grid.tldr) |
| 02 Proof Lab | Landscape | Dark terminal theme with a vertical architecture rail and a recall matrix | IBM Plex Mono / IBM Plex Sans | [PDF](../pdf/posters/02-proof-lab.pdf) | [Board](tldraw/02-proof-lab.tldr) |
| 03 Editorial Brief | Portrait | Cream and crimson editorial layout with grouped recall bars | DM Serif Display / Source Sans 3 | [PDF](../pdf/posters/03-editorial-brief.pdf) | [Board](tldraw/03-editorial-brief.tldr) |
| 04 Systems Blueprint | Landscape | Blueprint grid with an expanded pipeline and three experiment panels | Barlow Condensed / Barlow | [PDF](../pdf/posters/04-systems-blueprint.pdf) | [Board](tldraw/04-systems-blueprint.tldr) |
| 05 Swiss Evidence | Portrait | Black, white and red with the paired citation results at the top | Archivo Black / Work Sans | [PDF](../pdf/posters/05-swiss-evidence.pdf) | [Board](tldraw/05-swiss-evidence.tldr) |
| 06 Citation Studio | Landscape | Lavender palette with a large checking panel and the pipeline along the right | Manrope / DM Sans | [PDF](../pdf/posters/06-citation-studio.pdf) | [Board](tldraw/06-citation-studio.tldr) |
| 07 Source Atlas | Portrait | Olive palette with a vertical pipeline and a wide top-k chart | Instrument Serif / Instrument Sans | [PDF](../pdf/posters/07-source-atlas.pdf) | [Board](tldraw/07-source-atlas.tldr) |
| 08 Signal Path | Landscape | Charcoal and amber with the pipeline between methods and results | Chivo / Atkinson Hyperlegible | [PDF](../pdf/posters/08-signal-path.pdf) | [Board](tldraw/08-signal-path.tldr) |
| 09 Review Journal | Portrait | Centered serif headline and a full-width live case study above the analysis | Cormorant Garamond / Public Sans | [PDF](../pdf/posters/09-review-journal.pdf) | [Board](tldraw/09-review-journal.tldr) |
| 10 Classroom Spotlight | Landscape | Large headline and paired citation figures above a dedicated evidence-retention panel | Bricolage Grotesque / Geist | [PDF](../pdf/posters/10-classroom-spotlight.pdf) | [Board](tldraw/10-classroom-spotlight.tldr) |

## Print and edit

Each PDF is one A3 page with embedded fonts. Select A3 paper and **Actual size** in the print dialog. Portrait pages measure 297 × 420 mm and landscape pages measure 420 × 297 mm.

The native tldraw boards contain editable text, charts and diagrams, plus an embedded screenshot. Open them in the supplied local studio to retain the fonts and colors. Other tldraw editors can load the standard shapes with their own theme.

From the repository root, use Node.js 22.12 or newer and Python 3.

```sh
cd output/posters/studio
npm ci
npm run build
python -m http.server 4173 --bind 127.0.0.1 --directory .site
```

Open **http://127.0.0.1:4173** in a browser on the same machine. Pick a design from the menu or use **Open .tldr**. Use **Download .tldr** to save edits.

The print exporter uses Playwright and pypdf. With the studio running, execute the commands below from the studio directory in a second terminal to regenerate the supplied print PDFs and boards from the experiment data. The command writes to the poster filenames in the repository's `output` directory.

```sh
python -m pip install playwright pypdf
python -m playwright install chromium
python export.py
```

## Evidence

The posters use the completed cloud rerun in commit `9cd9378`. The retrieval study measures full-span recall on 69 gold ranges from 60 single-framework questions. The main checking comparison uses 96 paired drafts across four retrieval settings, scored by one blinded Codex reviewer. [Experiment report](../REPORT.md) · [Retrieval metrics](../metrics/overview.json) · [Review counts](../review/review-configs.json) · [Original browser captures](../browser/)
