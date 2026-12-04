"""Rebuild docs/robot-workflow.pdf from docs/robot-workflow.html (needs Playwright).

    python docs/build_pdf.py
"""
import os
import pathlib
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
FOOTER = ('<div style="font-family:sans-serif;font-size:7.5pt;color:#8a7f70;width:100%;padding:0 0.75in;'
          'display:flex;justify-content:space-between"><span>Pancake decorator robot: workflow and G-code</span>'
          '<span><span class="pageNumber"></span> / <span class="totalPages"></span></span></div>')

with sync_playwright() as p:
    b = p.chromium.launch(executable_path=os.environ.get("CHROMIUM_PATH"))
    pg = b.new_page()
    pg.goto((HERE / "robot-workflow.html").as_uri())
    pg.wait_for_timeout(300)
    pg.pdf(path=str(HERE / "robot-workflow.pdf"), format="Letter", print_background=True,
           display_header_footer=True, header_template="<span></span>", footer_template=FOOTER,
           margin={"top": "0.65in", "bottom": "0.7in", "left": "0.75in", "right": "0.75in"})
    b.close()
print("wrote", HERE / "robot-workflow.pdf")
