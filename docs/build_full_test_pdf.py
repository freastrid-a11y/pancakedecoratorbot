"""Rebuild docs/full-test.pdf from FULL_TEST.md (needs markdown-it-py, mdit-py-plugins and Playwright).

    pip install markdown-it-py mdit-py-plugins playwright
    python docs/build_full_test_pdf.py

Set CHROMIUM_PATH to use a Chrome you already have instead of Playwright's.
"""
import os
import pathlib
import re

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.tasklists import tasklists_plugin
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
SRC = ROOT / "FULL_TEST.md"
OUT = HERE / "full-test.pdf"
REPO = "https://github.com/freastrid-a11y/pancakedecoratorbot/blob/main/"

CSS = """
@page { size: Letter; }
* { box-sizing: border-box; }
body { font-family: Inter, "DejaVu Sans", sans-serif; font-size: 10.5pt; line-height: 1.4; color: #22201c; margin: 0; }
h1 { font-size: 22pt; line-height: 1.15; margin: 0 0 8pt; letter-spacing: -0.01em; }
h2 { font-size: 14pt; margin: 16pt 0 6pt; padding-bottom: 3pt; border-bottom: 1.5pt solid #e8dccb; break-after: avoid; }
h2.stage { break-before: page; }
h3 { font-size: 11.5pt; margin: 12pt 0 4pt; break-after: avoid; }
p { margin: 4pt 0 6pt; }
ul, ol { margin: 4pt 0 8pt; padding-left: 18pt; }
li { margin: 2pt 0; }
li > p { margin: 2pt 0; }
a { color: #b4561c; text-decoration: none; }
code { font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 9pt; background: #f4efe7; padding: 0.5pt 3pt; border-radius: 3pt; }
pre { font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace; font-size: 9pt; background: #2b2620; color: #f7efe3; padding: 7pt 10pt; border-radius: 5pt; margin: 5pt 0 8pt; white-space: pre-wrap; break-inside: avoid; }
pre code { background: none; padding: 0; color: inherit; font-size: inherit; }
blockquote { background: #fff3e0; border-left: 3.5pt solid #e08a1e; border-radius: 6pt; padding: 8pt 11pt; margin: 8pt 0 10pt; break-inside: avoid; }
blockquote p:first-child { margin-top: 0; } blockquote ul:last-child { margin-bottom: 0; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; }
tr { break-inside: avoid; }
th, td { text-align: left; vertical-align: top; padding: 4.5pt 7pt; border-bottom: 0.75pt solid #e3d8c7; }
th { font-size: 9pt; text-transform: uppercase; letter-spacing: .04em; color: #6d6456; border-bottom: 1.25pt solid #cdbfa9; }
hr { display: none; }
.task-list-item { list-style: none; margin-left: -16pt; padding-left: 15pt; text-indent: -15pt; }
.task-list-item-checkbox { width: 10pt; height: 10pt; margin: 0 5pt 0 0; vertical-align: -1pt; }
"""

FOOTER = ('<div style="font-family:sans-serif;font-size:7.5pt;color:#8a7f70;width:100%;padding:0 0.75in;'
          'display:flex;justify-content:space-between"><span>Pancake decorator robot: full test guide</span>'
          '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')


def render(md_text):
    md = (MarkdownIt("commonmark", {"html": True}).enable("table")
          .use(anchors_plugin, max_level=3).use(tasklists_plugin))
    html = md.render(md_text)
    # Links to other files in the repo point at GitHub; links within this guide stay as they are.
    html = re.sub(r'href="(?!https?:|#)([^"]+)"', lambda m: f'href="{REPO}{m.group(1)}"', html)
    # Each numbered stage starts on a new page.
    html = re.sub(r'<h2 id="(\d+-[^"]*)"', r'<h2 class="stage" id="\1"', html)
    return f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Pancake decorator robot: full test guide</title><style>{CSS}</style></head><body>{html}</body></html>"


if __name__ == "__main__":
    page = render(SRC.read_text(encoding="utf-8"))
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
        pg = b.new_page()
        pg.set_content(page)
        pg.wait_for_timeout(300)
        pg.pdf(path=str(OUT), format="Letter", print_background=True,
               display_header_footer=True, header_template="<span></span>", footer_template=FOOTER,
               margin={"top": "0.65in", "bottom": "0.7in", "left": "0.75in", "right": "0.75in"})
        b.close()
    print("wrote", OUT)
