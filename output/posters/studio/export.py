"""Print the native tldraw SVGs to A3 PDFs and save editable tldraw boards."""

import argparse
import io
import json
import os
import re
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright
from pypdf import PdfReader, PdfWriter

ROOT = (Path(__file__).resolve().parent / "../../..").resolve()
A3 = {(297, 420), (420, 297)}
PROJECT = "Document-Grounded Answer Generation with Evidence Checking"
REQUIRED = [
    "System architecture", "Experiment design", "Retrieval results",
    "Evidence checking", "Live prototype", "73.8%", "80.1%",
    "54/96", "12/24", "15/24", "13/24", "14/24", "702", "318", "312",
]


def print_poster(page, poster):
    frame = poster["frame"]
    w, h = frame["w"] / 4, frame["h"] / 4
    if (w, h) not in A3:
        raise ValueError(f"Expected A3, received {w} by {h} mm")
    if f'font-family: "{poster["font"]} Poster Title"' not in poster["svg"] or "data:image/png" not in poster["svg"]:
        raise ValueError("The tldraw SVG must embed its fonts and screenshot.")
    page.set_content(f"""<!doctype html>
    <html lang="en"><meta charset="utf-8"><title>{PROJECT}</title>
    <style>
    @page {{ size: {w}mm {h}mm; margin: 0 }}
    html, body {{ margin: 0; padding: 0; width: {w}mm; height: {h}mm }}
    body > svg {{ display: block; width: {w}mm; height: {h}mm }}
    </style><body>{poster["svg"]}</body></html>""")
    page.evaluate("document.fonts.ready")
    dimensions = io.BytesIO(page.pdf(prefer_css_page_size=True, print_background=True))
    reader = PdfReader(dimensions)
    if len(reader.pages) != 1:
        raise ValueError("A poster must export as exactly one page.")
    printed = reader.pages[0]
    expected = (w * 72 / 25.4, h * 72 / 25.4)
    if any(abs(float(actual) - target) > 1.5
           for actual, target in zip((printed.mediabox.width, printed.mediabox.height), expected)):
        raise ValueError(f"Chromium did not use the requested A3 page size: {printed.mediabox}")
    text = " ".join(printed.extract_text().split())
    missing = [term for term in [PROJECT, *REQUIRED] if term not in text]
    if missing:
        raise ValueError(f"Printed text may be missing or clipped: {missing}")
    if re.search(r"[\u3400-\u9fff]", text):
        raise ValueError("Unexpected non-English poster text.")
    printed.scale_to(*expected)
    writer = PdfWriter()
    writer.add_page(printed)
    writer.add_metadata({
        "/Title": f"{poster['name']} | {PROJECT}",
        "/Subject": "AIMS 5701 LZ08 cloud experiment poster",
        "/Keywords": "retrieval-augmented generation, BM25, Hybrid RRF, citation support",
    })
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def export_all(options):
    pdf_dir = options.output / "pdf/posters"
    board_dir = options.output / "posters/tldraw"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    board_dir.mkdir(parents=True, exist_ok=True)
    with urlopen(f"{options.url}/designs.json", timeout=10) as response:
        designs = json.load(response)
    if options.design and set(options.design) - {design["id"] for design in designs}:
        raise ValueError("Unknown poster design.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=options.chromium)
        editor = browser.new_page(viewport={"width": 1700, "height": 1750})
        printer = browser.new_page()
        for design in designs:
            if options.design and design["id"] not in options.design:
                continue
            export_url = f"{options.url}/?id={design['id']}&export=1"
            editor.goto(export_url, wait_until="domcontentloaded")
            editor.wait_for_function("window.posterReady || window.posterError", timeout=30_000)
            if error := editor.evaluate("window.posterError"):
                raise RuntimeError(error)
            poster = editor.evaluate("window.poster")
            poster["name"] = design["name"]
            file = design["id"]
            pdf = print_poster(printer, poster)
            (pdf_dir / f"{file}.pdf").write_bytes(pdf)
            (board_dir / f"{file}.tldr").write_text(poster["tldr"] + "\n", encoding="utf-8")
            if options.audit:
                options.audit.mkdir(parents=True, exist_ok=True)
                (options.audit / f"{file}.json").write_text(
                    json.dumps({key: poster[key] for key in ("text", "shapes", "frame", "font")}),
                    encoding="utf-8",
                )
            print(f"{design['name']}: A3 {design['format']}, {poster['shapes']} editable shapes", flush=True)
        browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:4173")
    parser.add_argument("--chromium", default=os.environ.get("RAG_POSTER_CHROMIUM"))
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    parser.add_argument("--audit", type=Path)
    parser.add_argument("--design", action="append")
    export_all(parser.parse_args())
