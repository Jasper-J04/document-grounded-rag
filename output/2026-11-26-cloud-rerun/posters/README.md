# A3 classroom posters

Ten English tldraw designs for **AIMS 5701 LZ08, Document-Grounded Answer Generation with Evidence Checking**. Each includes the system architecture, the experiment design, measured retrieval and checking results, and a browser capture. All pages use light paper backgrounds.

[![Preview all ten A3 designs](gallery.png)](gallery.png)

| Design | A3 orientation | Layout | Title / body type | Print PDF | Editable board |
| --- | --- | --- | --- | --- | --- |
| 01 Conference Columns | Landscape | Warm-white conference layout with three reading columns and a full-width pipeline. | Manrope / Inter | [PDF](pdf/01-conference-columns.pdf) | [Board](tldraw/01-conference-columns.tldr) |
| 02 Field Notebook | Portrait | Light ruled paper, tldraw handwriting, and margin notes beside the evidence trail. | tldraw Shantell Sans Regular / Instrument Sans | [PDF](pdf/02-field-notebook.pdf) | [Board](tldraw/02-field-notebook.tldr) |
| 03 Journal Spread | Portrait | An ivory editorial masthead, a large chart, and a narrower index and methods column. | DM Serif Display / Source Sans 3 | [PDF](pdf/03-journal-spread.pdf) | [Board](tldraw/03-journal-spread.tldr) |
| 04 Figure Plate | Landscape | Pale-blue engineering plate with a large two-row architecture drawing. | Barlow Condensed / Barlow | [PDF](pdf/04-figure-plate.pdf) | [Board](tldraw/04-figure-plate.tldr) |
| 05 Evidence Ledger | Portrait | A cream ledger with aligned denominators, reference coverage, and a ruled methods column. | IBM Plex Mono / Work Sans | [PDF](pdf/05-evidence-ledger.pdf) | [Board](tldraw/05-evidence-ledger.tldr) |
| 06 Whiteboard Review | Landscape | A white classroom board with tldraw hand-lettering, pencil arrows, and a broad live comparison. | tldraw Shantell Sans Bold Italic / Atkinson Hyperlegible | [PDF](pdf/06-whiteboard-review.pdf) | [Board](tldraw/06-whiteboard-review.tldr) |
| 07 Case Folio | Portrait | A pale peach case study that starts with the live result and traces it back to the pipeline. | Instrument Serif / DM Sans | [PDF](pdf/07-case-folio.pdf) | [Board](tldraw/07-case-folio.tldr) |
| 08 Engineering Foldout | Landscape | A mint-tinted timing and evidence foldout with a dedicated budget replay. | Chivo / Geist | [PDF](pdf/08-engineering-foldout.pdf) | [Board](tldraw/08-engineering-foldout.tldr) |
| 09 Proceedings Page | Portrait | A light lilac proceedings page with a centered serif title and a wide case strip. | Cormorant Garamond / Public Sans | [PDF](pdf/09-proceedings-page.pdf) | [Board](tldraw/09-proceedings-page.tldr) |
| 10 Seminar Chartbook | Landscape | An off-white seminar chartbook with opposing title and results and a generous plot well. | Bricolage Grotesque / IBM Plex Sans | [PDF](pdf/10-seminar-chartbook.pdf) | [Board](tldraw/10-seminar-chartbook.tldr) |

## Print and edit

Each PDF is one A3 page with embedded fonts. Choose A3 paper and **Actual size**. Portrait pages are 297 × 420 mm. Landscape pages are 420 × 297 mm.

The studio loads the native tldraw boards with the fonts and palettes used in the PDFs. Text, diagrams and chart marks are editable. Browser captures are embedded in the boards.

From the repository root, use Node.js 22.12 or newer and Python 3.

```sh
cd output/2026-11-26-cloud-rerun/posters/studio
npm ci
npm run build
python -m http.server 4173 --bind 127.0.0.1 --directory .site
```

Open **http://127.0.0.1:4173** on that machine. Choose a design or use **Open .tldr**. **Download .tldr** saves your edits.

To regenerate the supplied PDFs and boards from the recorded run, leave the local studio running and run the exporter from the studio directory in a second terminal.

```sh
python -m pip install playwright pypdf
python -m playwright install chromium
python export.py
```

## Evidence archive

The posters all use the 26 November 2026 cloud run recorded at `9cd9378`. Retrieval coverage uses 69 reference spans from 60 single-framework questions. The checking comparison uses the same 96 draft pairs in both views. The corpus is the pinned Django 5.2.19 and Flask 3.1.3 documentation. [English report](../reports/rag-evidence-experiment-report-en.pdf) · [Chinese report](../reports/rag-evidence-experiment-report-zh.pdf) · [Metrics](../data/metrics/) · [Original browser captures](../data/browser/)
