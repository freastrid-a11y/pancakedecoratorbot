#!/usr/bin/env python3
"""Run the display's syrup detection on a folder of real pancake photos and write a report.

    python tests/real_photos.py                      # the photos in realphotos/
    python tests/real_photos.py my-photos/ --threshold 60 --diameter 150 --notes my-photos/notes.csv

Each photo goes through the same code the display uses (script.js, in a headless browser),
with the same settings for every photo, so the photos can be compared fairly. For each photo
the report shows the photo, what the camera detected (pink syrup, green pancake edge), the
topping circles, and numbers that help compare conditions:

  - pancake size in the frame (distance), how oval the pancake looks (tilt), brightness (light)
  - syrup coverage, and how far it is from the median of all photos. Same pancake, so it
    should be about the same in every photo: a big difference means that photo fooled it.
  - syrup coverage at several thresholds, to show how sensitive each photo is to the slider
  - the closest any topping circle gets to the syrup (should be at least the gap)

Optional notes file (CSV, one line per photo) describes the conditions in the report:

    heart-01.jpg, 30 cm away, straight down, daylight
    heart-02.jpg, 50 cm away, tilted ~10 degrees, lamp only

Output goes to test-output/real-photos/: report.html (one file, pictures included, to send as is),
report.pdf (the same, for printing or sharing), results.csv, results.json and images/.
"""
import argparse
import base64
import csv
import html
import json
import pathlib
import statistics
import sys

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _util import INDEX, OUT, launch, collect_errors, real_errors  # noqa: E402

EXTS = {".jpg", ".jpeg", ".png", ".webp"}

# Runs in the page after a photo is loaded. Everything it measures comes from S.A, the
# display's own analysis, except the oval-ness, which repeats its pancake-color test.
MEASURE_JS = r"""
({sweep}) => {
  const A = S.A, ppm = A.rad / (S.diam / 2), r1 = v => Math.round(v * 10) / 10;

  // separate syrup blobs (4-connected), like dropSmall
  const w = A.w, h = A.h, seen = new Uint8Array(w * h), st = new Int32Array(w * h);
  let blobs = 0;
  for (let i = 0; i < w * h; i++) {
    if (!A.mask[i] || seen[i]) continue;
    blobs++; let sp = 0; st[sp++] = i; seen[i] = 1;
    while (sp) { const j = st[--sp], x = j % w, y = (j / w) | 0;
      for (const [dx, dy] of [[1,0],[-1,0],[0,1],[0,-1]]) { const X = x + dx, Y = y + dy;
        if (X < 0 || Y < 0 || X >= w || Y >= h) continue; const k = Y * w + X;
        if (A.mask[k] && !seen[k]) { seen[k] = 1; st[sp++] = k; } } }
  }

  // how oval the pancake looks: axis ratio of the pancake-colored pixels near the circle
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  const cx2 = c.getContext('2d', {willReadFrequently: true}); cx2.drawImage(S.src, 0, 0, w, h);
  const d = cx2.getImageData(0, 0, w, h).data;
  let n = 0, mx = 0, my = 0, sxx = 0, syy = 0, sxy = 0;
  for (let i = 0; i < w * h; i++) {
    const x = i % w, y = (i / w) | 0;
    if (Math.hypot(x - A.cx, y - A.cy) > A.rad * 1.05) continue;
    const r = d[i*4], g = d[i*4+1], b = d[i*4+2];
    const M = Math.max(r, g, b), m = Math.min(r, g, b), dl = M - m, v = M / 255, s = M ? dl / M : 0;
    let hu = 0;
    if (dl) { if (M === r) hu = 60 * (((g - b) / dl) % 6); else if (M === g) hu = 60 * ((b - r) / dl + 2); else hu = 60 * ((r - g) / dl + 4); if (hu < 0) hu += 360; }
    const pancake = hu >= 12 && hu <= 55 && s >= .22 && v >= .40;
    if (!pancake && !A.mask[i]) continue;          // syrup counts too, so it doesn't leave holes
    n++; mx += x; my += y; sxx += x * x; syy += y * y; sxy += x * y;
  }
  let oval = null;
  if (n > 50) {
    mx /= n; my /= n;
    const a = sxx / n - mx * mx, bb = syy / n - my * my, cc = sxy / n - mx * my;
    const t = (a + bb) / 2, q = Math.sqrt(((a - bb) / 2) ** 2 + cc * cc);
    oval = Math.sqrt((t + q) / Math.max(1e-9, t - q));
  }

  // closest a topping circle gets to the syrup, in mm (negative = overlaps)
  let minClear = null;
  if (A.syrupPx) for (const s of S.spots) {
    const D = A.dist[Math.min(h - 1, s.y | 0) * w + Math.min(w - 1, s.x | 0)];
    const cl = (D - s.rr) / ppm;
    if (minClear === null || cl < minClear) minClear = cl;
  }

  // syrup coverage at other thresholds (pure: doesn't touch the display's state)
  const sw = sweep.map(T => { const B = analyze(S.src, S.srcW, S.srcH, T);
    return {threshold: T, coverage: Math.round(B.syrupFrac * 1000) / 10}; });

  const W = S.srcW, H = S.srcH, sc = A.scale;
  const lum = (0.2126 * A.pc[0] + 0.7152 * A.pc[1] + 0.0722 * A.pc[2]) / 255;
  return {
    found: A.found,
    width_px: W, height_px: H,
    pancake_frac: r1(100 * 2 * A.rad / Math.min(w, h)),      // pancake diameter / short side of photo, %
    center_off: r1(100 * Math.hypot(A.cx - w / 2, A.cy - h / 2) / Math.min(w, h)),
    oval: oval === null ? null : Math.round(oval * 100) / 100,
    pancake_rgb: A.pc, brightness: Math.round(lum * 100),
    syrup_pct: Math.round(A.syrupFrac * 1000) / 10,
    blobs,
    spots: S.spots.length,
    short: S.short.map(s => `${s.got}/${s.want} ${s.t.id}`),
    min_clear_mm: minClear === null ? null : r1(minClear),
    sweep: sw,
    json: JSON.parse($('#json').value),
  };
}
"""

# Renders one frame of the display canvas, with or without the detection overlay.
RENDER_JS = r"""
({debug}) => { S.debug = debug; S.mode = 'photo'; draw(0); return cv.toDataURL('image/jpeg', .88); }
"""
THUMB_JS = r"""
() => { const c = document.createElement('canvas'), k = Math.min(1, 700 / Math.max(S.srcW, S.srcH));
  c.width = Math.round(S.srcW * k); c.height = Math.round(S.srcH * k);
  c.getContext('2d').drawImage(S.src, 0, 0, c.width, c.height); return c.toDataURL('image/jpeg', .85); }
"""


def save_data_url(url, path):
    path.write_bytes(base64.b64decode(url.split(",", 1)[1]))


def read_notes(path):
    notes = {}
    if path:
        with open(path, newline="") as f:
            for row in csv.reader(f):
                if row and row[0].strip() and not row[0].startswith("#"):
                    notes[row[0].strip()] = ", ".join(x.strip() for x in row[1:])
    return notes


def parse_toppings(text):
    out = {}
    for part in text.split(","):
        k, _, v = part.partition("=")
        out[k.strip()] = int(v)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("folder", nargs="?", default=str(OUT.parent / "realphotos"),
                   help="folder of photos (.jpg, .png, .webp); default realphotos/")
    p.add_argument("--threshold", type=float, default=55, help="syrup detection threshold (default 55)")
    p.add_argument("--diameter", type=float, default=150, help="pancake diameter in mm (default 150)")
    p.add_argument("--gap", type=float, default=4, help="gap from syrup in mm (default 4)")
    p.add_argument("--layout", choices=["hug", "turns", "sprinkle"], default="hug")
    p.add_argument("--toppings", default="blueberry=10,strawberry=6",
                   help="which toppings and how many (default blueberry=10,strawberry=6)")
    p.add_argument("--seed", type=int, default=7, help="layout seed, the same for every photo")
    p.add_argument("--sweep", default="35,45,55,65,75,85", help="thresholds to try on every photo")
    p.add_argument("--notes", help="CSV: filename, description of the conditions")
    p.add_argument("--out", default=str(OUT / "real-photos"))
    p.add_argument("--no-pdf", action="store_true", help="skip report.pdf")
    a = p.parse_args(argv)

    folder = pathlib.Path(a.folder)
    photos = sorted(f for f in folder.iterdir() if f.suffix.lower() in EXTS)
    if not photos:
        sys.exit(f"no photos found in {folder}")
    notes = read_notes(a.notes or (folder / "notes.csv" if (folder / "notes.csv").exists() else None))
    toppings = parse_toppings(a.toppings)
    sweep = [float(x) for x in a.sweep.split(",") if x.strip()]
    out = pathlib.Path(a.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    for old in (out / "images").iterdir():          # pictures from an earlier run
        old.unlink()

    results = []
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page(viewport={"width": 1300, "height": 900}, device_scale_factor=1)
        errors = collect_errors(page)
        page.goto(INDEX + "?source=demo")
        page.wait_for_function("S.A !== null")
        bad = [k for k in toppings if not page.evaluate(f"!!TBY[{json.dumps(k)}]")]
        if bad:
            sys.exit(f"unknown topping(s): {bad}. Known: {page.evaluate('TOPPINGS.map(t=>t.id)')}")
        page.evaluate("""([T, D, G, L, seed, tops]) => {
            S.thresh = T; S.diam = D; S.gap = G; S.style = L; S.seed = seed;
            TOPPINGS.forEach(t => { S.enabled[t.id] = t.id in tops; if (t.id in tops) S.counts[t.id] = tops[t.id]; });
            buildToppings(); markSeg(); }""", [a.threshold, a.diameter, a.gap, a.layout, a.seed, toppings])

        for f in photos:
            page.evaluate("window.__prev = S.src")
            page.set_input_files("#file", str(f))
            try:
                page.wait_for_function("S.src !== window.__prev", timeout=15000)
            except Exception:
                print(f"{f.name:24} could not be loaded (not an image the browser can read?)")
                results.append({"file": f.name, "error": "could not load"})
                continue
            r = page.evaluate(MEASURE_JS, {"sweep": sweep})
            r["file"] = f.name
            r["notes"] = notes.get(f.name, "")
            stem = f.stem
            for key, debug in (("detect", True), ("guides", False)):
                img = out / "images" / f"{stem}-{key}.jpg"
                save_data_url(page.evaluate(RENDER_JS, {"debug": debug}), img)
                r[key + "_img"] = f"images/{img.name}"
            thumb = out / "images" / f"{stem}-photo.jpg"
            save_data_url(page.evaluate(THUMB_JS), thumb)
            r["photo_img"] = f"images/{thumb.name}"
            results.append(r)
            print(f"{f.name:24} pancake={'yes' if r['found'] else 'NO '} size={r['pancake_frac']:5.1f}%  "
                  f"oval={r['oval'] or 0:.2f}  bright={r['brightness']:3}%  syrup={r['syrup_pct']:5.1f}%  "
                  f"blobs={r['blobs']:3}  spots={r['spots']:3}  closest={r['min_clear_mm']} mm  short={r['short']}")
        errs = real_errors(errors)
        browser.close()

    ok = [r for r in results if "error" not in r]
    med = round(statistics.median([r["syrup_pct"] for r in ok]), 1) if ok else 0
    for r in ok:
        r["syrup_vs_median"] = round(100 * (r["syrup_pct"] - med) / med) if med else None
    settings = {"threshold": a.threshold, "diameter_mm": a.diameter, "gap_mm": a.gap, "layout": a.layout,
                "toppings": toppings, "seed": a.seed, "median_syrup_pct": med}

    (out / "results.json").write_text(json.dumps({"settings": settings, "photos": results}, indent=2))
    cols = ["file", "notes", "found", "width_px", "height_px", "pancake_frac", "center_off", "oval", "brightness",
            "syrup_pct", "syrup_vs_median", "blobs", "spots", "short", "min_clear_mm"]
    with open(out / "results.csv", "w", newline="") as fh:
        wr = csv.writer(fh)
        wr.writerow(cols + [f"syrup_pct_at_{t:g}" for t in sweep])
        for r in ok:
            wr.writerow([";".join(r[c]) if isinstance(r[c], list) else r[c] for c in cols]
                        + [s["coverage"] for s in r["sweep"]])
    write_report(out / "report.html", ok, results, settings, sweep, a)
    if not a.no_pdf:
        write_pdf(out / "report.html", out / "report.pdf")

    print(f"\nmedian syrup coverage: {med}%")
    print("ERRORS:", errs)
    print(f"report: {out / 'report.html'}" + ("" if a.no_pdf else f" and {out / 'report.pdf'}"))


# ---------------------------------------------------------------- report

def flags(r, a):
    f = []
    if not r["found"]:
        f.append("pancake not found")
    if r["syrup_pct"] == 0:
        f.append("no syrup found")
    if r["syrup_vs_median"] is not None and abs(r["syrup_vs_median"]) > 30:
        f.append(f"syrup {r['syrup_vs_median']:+d}% vs. the other photos")
    if r["oval"] and r["oval"] > 1.08:
        f.append("pancake looks oval: camera tilted? sizes in mm will be off")
    if r["pancake_frac"] > 95:
        f.append("pancake fills the frame: edge may be cut off")
    if r["min_clear_mm"] is not None and r["min_clear_mm"] < a.gap - 1:
        f.append(f"a topping is only {r['min_clear_mm']} mm from the syrup")
    if r["short"]:
        f.append("not every topping fit")
    return f


def write_pdf(html_path, pdf_path):
    """Print the report to PDF with the same browser, pictures included."""
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page()
        page.goto(html_path.resolve().as_uri())
        page.wait_for_load_state("load")
        page.pdf(path=str(pdf_path), format="A4", landscape=True, print_background=True,
                 margin={"top": "10mm", "bottom": "10mm", "left": "10mm", "right": "10mm"})
        browser.close()


def write_report(path, ok, results, settings, sweep, a):
    """One self-contained HTML file: the pictures are embedded, so it can be sent on its own."""
    e = html.escape
    cache = {}

    def embed(rel):
        if rel not in cache:
            data = base64.b64encode((path.parent / rel).read_bytes()).decode()
            cache[rel] = "data:image/jpeg;base64," + data
        return cache[rel]

    for r in ok:
        for k in ("photo_img", "detect_img", "guides_img"):
            r[k + "_src"] = embed(r[k])
    lo = min((s["coverage"] for r in ok for s in r["sweep"]), default=0)
    hi = max((s["coverage"] for r in ok for s in r["sweep"]), default=1) or 1

    def cell(v):  # shade the sweep table, light = little syrup, dark = lots
        k = (v - lo) / (hi - lo) if hi > lo else 0
        return f'<td style="background:rgba(214,51,132,{0.08 + 0.6 * k:.2f})">{v:g}%</td>'

    rows, cards = [], []
    for r in ok:
        fl = flags(r, a)
        status = ('<span class="good">looks fine</span>' if not fl
                  else "<br>".join(f'<span class="warn">{e(x)}</span>' for x in fl))
        rows.append(f"""<tr><td><a href="#{e(r['file'])}"><img src="{r['photo_img_src']}" class="thumb"></a></td>
          <td><b>{e(r['file'])}</b><br><small>{e(r['notes'])}</small></td>
          <td>{r['pancake_frac']:g}%</td><td>{'-' if r['oval'] is None else f"{r['oval']:.2f}"}</td><td>{r['brightness']}%</td>
          <td><b>{r['syrup_pct']:g}%</b></td><td>{'' if r['syrup_vs_median'] is None else f"{r['syrup_vs_median']:+d}%"}</td>
          <td>{r['blobs']}</td><td>{r['spots']}</td><td>{'-' if r['min_clear_mm'] is None else r['min_clear_mm']}</td>
          <td>{status}</td></tr>""")
        sw = "".join(f"<th>{s['threshold']:g}</th>" for s in r["sweep"])
        sv = "".join(cell(s["coverage"]) for s in r["sweep"])
        cards.append(f"""<section class="card" id="{e(r['file'])}">
          <h2>{e(r['file'])}</h2><p class="notes">{e(r['notes']) or '<i>no notes</i>'}</p>
          <div class="imgs">
            <figure><img src="{r['photo_img_src']}"><figcaption>Photo ({r['width_px']}×{r['height_px']} px as analyzed)</figcaption></figure>
            <figure><img src="{r['detect_img_src']}"><figcaption>What the camera saw: pink = syrup, green = pancake edge</figcaption></figure>
            <figure><img src="{r['guides_img_src']}"><figcaption>Topping circles ({r['spots']} spots)</figcaption></figure>
          </div>
          <p>{status}</p>
          <table class="small"><tr><th>Threshold</th>{sw}</tr><tr><th>Syrup coverage</th>{sv}</tr></table>
          <details><summary>Exported JSON (same as the display's Export)</summary><pre>{e(json.dumps(r['json'], indent=2))}</pre></details>
        </section>""")

    failed = [r for r in results if "error" in r]
    failed_html = ("<p class='warn'>Could not load: " + ", ".join(e(r["file"]) for r in failed) + "</p>") if failed else ""
    s = settings
    tops = ", ".join(f"{v} {k}" for k, v in s["toppings"].items())
    path.write_text(f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Real pancake photos: detection report</title>
<style>
 body{{font:15px/1.5 system-ui,sans-serif;margin:0;background:#faf6f0;color:#2b2118}}
 main{{max-width:1200px;margin:auto;padding:24px}}
 h1{{margin:0 0 4px}} h2{{margin:0}}
 table{{border-collapse:collapse;width:100%;background:#fff}}
 th,td{{border:1px solid #e6dccf;padding:6px 8px;text-align:left;vertical-align:middle}}
 th{{background:#f3ebe0;font-weight:600}}
 table.small{{width:auto}} table.small td{{text-align:center;min-width:52px}}
 .thumb{{width:90px;border-radius:6px;display:block}}
 .card{{background:#fff;border:1px solid #e6dccf;border-radius:12px;padding:16px;margin:20px 0}}
 .imgs{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}
 figure{{margin:0}} figure img{{width:100%;border-radius:8px;background:#1d1712}}
 figcaption{{font-size:13px;color:#6b5d4f}}
 .notes{{color:#6b5d4f;margin:2px 0 10px}}
 .good{{color:#2f8f5b;font-weight:600}} .warn{{color:#b5472b;font-weight:600}}
 pre{{background:#f6f1ea;padding:10px;overflow:auto;max-height:300px}}
 .legend td,.legend th{{font-size:14px}}
 @media (max-width:800px){{.imgs{{grid-template-columns:1fr}}}}
 @media print{{
  body{{background:#fff}} main{{max-width:none;padding:0}}
  .card{{break-inside:avoid;border-color:#ccc}} tr{{break-inside:avoid}}
  .imgs{{grid-template-columns:repeat(3,1fr)}} details{{display:none}}
  a{{color:inherit;text-decoration:none}}
 }}
</style></head><body><main>
<h1>Real pancake photos: detection report</h1>
<p>{len(ok)} photos, all analyzed with the same settings: threshold <b>{s['threshold']:g}</b>,
pancake diameter <b>{s['diameter_mm']:g} mm</b>, gap <b>{s['gap_mm']:g} mm</b>, layout <b>{e(s['layout'])}</b>, {e(tops)}.
Median syrup coverage: <b>{s['median_syrup_pct']:g}%</b>.</p>
{failed_html}
<table>
<tr><th></th><th>Photo</th><th>Pancake size in frame</th><th>Oval-ness</th><th>Brightness</th><th>Syrup</th>
<th>vs. median</th><th>Syrup blobs</th><th>Spots</th><th>Closest to syrup (mm)</th><th>Check</th></tr>
{''.join(rows)}
</table>
<table class="legend" style="margin-top:14px">
<tr><th>Column</th><th>What it means</th></tr>
<tr><td>Pancake size in frame</td><td>Pancake diameter as a % of the photo's short side. Bigger = camera closer. Roughly 60–75% leaves the pancake big but with a margin around it.</td></tr>
<tr><td>Oval-ness</td><td>Long axis ÷ short axis of the pancake as seen. 1.00 is a circle seen straight on. Above about 1.08 the camera is probably tilted (or the pancake isn't round), and the app's mm will be off along one direction.</td></tr>
<tr><td>Brightness</td><td>Brightness of the typical pancake color. A rough measure of the lighting.</td></tr>
<tr><td>Syrup / vs. median</td><td>Share of the pancake counted as syrup. It's the same pancake in every photo, so these should match. More than ±30% from the median is flagged: that photo picked up extra (glare, shadows, browned spots) or missed syrup.</td></tr>
<tr><td>Syrup blobs</td><td>Separate pieces of syrup found. If one design gives very different counts between photos, the lines are breaking up or specks are being picked up.</td></tr>
<tr><td>Closest to syrup</td><td>Smallest distance between any topping circle and the detected syrup. Should be at least the gap ({s['gap_mm']:g} mm).</td></tr>
<tr><td>Threshold table (per photo)</td><td>Syrup coverage at other threshold settings. A photo whose coverage stays flat around your threshold is robust; one where it jumps a lot is borderline.</td></tr>
</table>
{''.join(cards)}
</main></body></html>""")


if __name__ == "__main__":
    main()
