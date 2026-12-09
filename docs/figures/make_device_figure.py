"""Draws docs/figures/device.svg: an isometric overview of the pancake decorator robot.

Run:  python3 docs/figures/make_device_figure.py
Then (optional) render a PNG with any browser, or:
      python3 docs/figures/make_device_figure.py --png   (needs Python Playwright)
All sizes are in millimetres, roughly matching the real frame.
"""
import math, os, sys

AZ, EL = math.radians(float(os.environ.get("AZ", 45))), math.radians(float(os.environ.get("EL", 58)))
CA, SA, SE, CE = math.cos(AZ), math.sin(AZ), math.sin(EL), math.cos(EL)
SCALE = float(os.environ.get("SC", 0.95))
OX, OY = float(os.environ.get("OX", 700)), float(os.environ.get("OY", 545))
W, H = 1500, 1130
out = []
LABELS = []
SPLIT = float(os.environ.get("SPLIT", 0))


def P(x, y, z):
    """World (mm) -> screen. x along the X rails, y across the frame, z up."""
    return (OX + SCALE * (x * CA - y * SA), OY + SCALE * ((x * SA + y * CA) * SE - z * CE))


def pts(*p):
    return " ".join(f"{a:.1f},{b:.1f}" for a, b in p)


def poly(points, fill, stroke="#3a3f47", sw=1.0, extra=""):
    out.append(f'<polygon points="{pts(*points)}" fill="{fill}" stroke="{stroke}" '
               f'stroke-width="{sw}" stroke-linejoin="round" {extra}/>')


def box(x0, x1, y0, y1, z0, z1, top, side_x, side_y, stroke="#3a3f47", sw=1.0):
    """Axis-aligned box; draws the three faces a viewer at +x,+y,+z sees."""
    poly([P(x1, y0, z0), P(x1, y1, z0), P(x1, y1, z1), P(x1, y0, z1)], side_x, stroke, sw)
    poly([P(x0, y1, z0), P(x1, y1, z0), P(x1, y1, z1), P(x0, y1, z1)], side_y, stroke, sw)
    poly([P(x0, y0, z1), P(x1, y0, z1), P(x1, y1, z1), P(x0, y1, z1)], top, stroke, sw)


def extrusion_x(x0, x1, yc, zc, s=20, slot=True):
    box(x0, x1, yc - s / 2, yc + s / 2, zc - s / 2, zc + s / 2, "#d7dbe1", "#b3b9c2", "#a3aab4")
    if slot:  # T-slot grooves
        for f, (a, b) in (("top", (P(x0, yc, zc + s / 2), P(x1, yc, zc + s / 2))),
                          ("side", (P(x0, yc + s / 2, zc), P(x1, yc + s / 2, zc)))):
            out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                       f'stroke="#7f8690" stroke-width="2.2" stroke-linecap="round"/>')


def extrusion_y(y0, y1, xc, zc, s=20):
    box(xc - s / 2, xc + s / 2, y0, y1, zc - s / 2, zc + s / 2, "#d7dbe1", "#a3aab4", "#b3b9c2")
    for a, b in ((P(xc, y0, zc + s / 2), P(xc, y1, zc + s / 2)),
                 (P(xc + s / 2, y0, zc), P(xc + s / 2, y1, zc))):
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                   f'stroke="#7f8690" stroke-width="2.2" stroke-linecap="round"/>')


def extrusion_z(xc, yc, z0, z1, s=20):
    box(xc - s / 2, xc + s / 2, yc - s / 2, yc + s / 2, z0, z1, "#d7dbe1", "#a9b0ba", "#bcc2ca")
    for a, b in ((P(xc + s / 2, yc, z0), P(xc + s / 2, yc, z1)),
                 (P(xc, yc + s / 2, z0), P(xc, yc + s / 2, z1))):
        out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                   f'stroke="#7f8690" stroke-width="2.2" stroke-linecap="round"/>')


def ellipse(x, y, z, r, fill, stroke="#3a3f47", sw=1.0, extra=""):
    cx, cy = P(x, y, z)
    out.append(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{r*SCALE:.1f}" '
               f'ry="{r*SCALE*SE:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>')


def cylinder(x, y, z0, z1, r, top, side, stroke="#3a3f47", sw=1.0):
    rx, ry = r * SCALE, r * SCALE * SE
    bx, by = P(x, y, z0)
    tx, ty = P(x, y, z1)
    out.append(f'<path d="M{bx-rx:.1f},{by:.1f} A{rx:.1f},{ry:.1f} 0 0 0 {bx+rx:.1f},{by:.1f} '
               f'L{tx+rx:.1f},{ty:.1f} L{tx-rx:.1f},{ty:.1f} Z" fill="{side}" stroke="{stroke}" stroke-width="{sw}"/>')
    ellipse(x, y, z1, r, top, stroke, sw)


def path3(points, stroke, sw, extra=""):
    d = "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in (P(*p) for p in points))
    out.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw}" '
               f'stroke-linecap="round" stroke-linejoin="round" {extra}/>')


def stepper(x0, y0, z0, along="x"):
    """NEMA 17 (42 mm cube-ish) with a blue printed mount."""
    s = 42
    box(x0, x0 + s, y0, y0 + s, z0, z0 + 8, "#c4c8ce", "#9ea4ac", "#aeb3ba")
    box(x0, x0 + s, y0, y0 + s, z0 + 8, z0 + 32, "#2c2e33", "#1d1f23", "#26282c")
    box(x0, x0 + s, y0, y0 + s, z0 + 32, z0 + 40, "#c4c8ce", "#9ea4ac", "#aeb3ba")


def pulley(x, y, z, r=8, h=10):
    cylinder(x, y, z, z + h, r, "#e3e6ea", "#b8bec6")
    ellipse(x, y, z + h, 2.5, "#555")


def label(anchor, side, title, sub=""):
    LABELS.append((anchor, side, title, sub))


def draw_label(anchor, tx, ty, title, sub="", side="L", dot=True):
    ax, ay = anchor
    uy = ty + 24 + 15 * sub.count("\n")          # underline below the text block
    ex, far = (335, 40) if side == "L" else (1125, 1450)
    out.append(f'<polyline points="{ax:.1f},{ay:.1f} {ex:.1f},{uy:.1f} {far:.1f},{uy:.1f}" '
               f'fill="none" stroke="#9aa1ac" stroke-width="1.1"/>')
    if dot:
        out.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="3.2" fill="#fff" stroke="#22262d" stroke-width="1.4"/>')
    out.append(f'<text x="{tx}" y="{ty}" text-anchor="{align}" class="lt">{title}</text>')
    if sub:
        for i, line in enumerate(sub.split("\n")):
            out.append(f'<text x="{tx}" y="{ty + 17 + 15*i}" text-anchor="{align}" class="ls">{line}</text>')


# ---------------------------------------------------------------- geometry
XL, YL = 400, 300          # rail length (x), frame width (y)
ZR = 160                   # rail centre height
GX = 175                   # gantry (cross beam) position along x
YC = 150                   # nozzle carriage position along y
PCX, PCY = 205, 150        # pancake centre on the bed
PR = 80                    # pancake radius

# heart-shaped syrup path, being drawn; the nozzle sits over its last point
def heart(t, k=2.6):
    hx = 16 * math.sin(t) ** 3
    hy = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
    return (-hy * k, hx * k)      # heart points toward -x (the back of the bed)

T_END = 1.62 * math.pi
hx0, hy0 = heart(0)
HC = (PCX - 0 + 0, PCY)            # heart centre on the pancake
tip = heart(T_END)
GX = HC[0] + tip[0] - 40
YC = HC[1] + tip[1]

out.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="Helvetica, Arial, sans-serif">')
out.append("""<style>
 .lt{font-size:17px;font-weight:700;fill:#1d2128}
 .ls{font-size:13.5px;fill:#4c5361}
 .h1{font-size:28px;font-weight:700;fill:#1d2128}
 .h2{font-size:15px;fill:#5a6170}
 .cap{font-size:13px;fill:#4c5361}
 .bt{font-size:14px;font-weight:700;fill:#1d2128}
</style>
<defs>
 <linearGradient id="table" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#f3e3c6"/><stop offset="1" stop-color="#e8d2ab"/></linearGradient>
 <radialGradient id="pk" cx="0.45" cy="0.4" r="0.7">
  <stop offset="0" stop-color="#f0c27a"/><stop offset="0.75" stop-color="#d99b4c"/><stop offset="1" stop-color="#b9772f"/></radialGradient>
 <linearGradient id="bottle" x1="0" x2="1"><stop offset="0" stop-color="#5a2a10"/><stop offset="0.35" stop-color="#8a4a22"/><stop offset="1" stop-color="#3e1c0a"/></linearGradient>
 <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
  <path d="M0,0 L10,5 L0,10 z" fill="#5b6270"/></marker>
 <marker id="arrS" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
  <path d="M0,0 L10,5 L0,10 z" fill="#7a3b14"/></marker>
</defs>
<rect width="100%" height="100%" fill="#ffffff"/>""")

out.append('<text x="40" y="52" class="h1">Pancake decorator robot</text>')
out.append('<text x="40" y="78" class="h2">Hardware overview: a belt-driven X–Y gantry pumps syrup through a nozzle '
           'onto the pancake while an overhead camera watches.</text>')

# table / bed surface
poly([P(-90, -70, 0), P(560, -70, 0), P(560, 395, 0), P(-90, 395, 0)], "url(#table)", "#d6bf97", 1)

# ---------------------------------------------------------------- camera post (behind everything)
POSTX, POSTY = -45, YC
extrusion_z(POSTX, POSTY, 0, 600)
box(POSTX - 22, POSTX + 22, POSTY - 22, POSTY + 22, 0, 18, "#f4f4f1", "#dcdcd6", "#e8e8e3")

# ---------------------------------------------------------------- back half of the frame
legs = [(10, 10), (XL - 10, 10), (10, YL - 10), (XL - 10, YL - 10)]
def leg(x, y):
    extrusion_z(x, y, 25, ZR - 10)
    box(x - 22, x + 22, y - 22, y + 22, 0, 30, "#f6f6f3", "#dcdcd6", "#e9e9e4")
leg(*legs[0]); leg(*legs[1])

# back X rail (y = 10) with its stepper + idler and belt
extrusion_x(-10, XL + 10, 10, ZR)
box(-30, -10, -2, 22, ZR - 14, ZR + 24, "#8a5a3c", "#6b4329", "#7a4c31")          # idler block
stepper(XL + 10, -11, ZR - 22)
box(XL + 6, XL + 54, -15, 35, ZR + 18, ZR + 26, "#3d68df", "#2a4fb8", "#3158c8")  # blue mount
pulley(-20, 10, ZR + 24)
pulley(XL + 31, 10, ZR + 26)
path3([(-20, 2, ZR + 30), (XL + 31, 2, ZR + 32)], "#1b1b1b", 2.4)
path3([(-20, 18, ZR + 30), (XL + 31, 18, ZR + 32)], "#1b1b1b", 2.4)

# left (idler-end) cross member
extrusion_y(20, YL - 20, 10, 70, s=20)

# ---------------------------------------------------------------- pancake on a plate
cylinder(PCX, PCY, 0, 6, PR + 28, "#fbfbfa", "#e2e2df", "#a9adb3")
ellipse(PCX, PCY, 6.2, PR + 14, "none", "#d7d9dc", 1)
cylinder(PCX, PCY, 6, 18, PR, "url(#pk)", "#b77836", "#8d5a26")
# browned spots
for (dx, dy, r) in ((-30, 30, 5), (25, -35, 4), (40, 30, 6), (-45, -20, 3.5), (5, 55, 4)):
    ellipse(PCX + dx, PCY + dy, 18.1, r, "#c98a3e", "none", 0, 'opacity="0.55"')
# syrup heart, partly drawn
N = 120
hp = [(HC[0] + heart(T_END * i / N)[0], HC[1] + heart(T_END * i / N)[1], 18.5) for i in range(N + 1)]
path3(hp, "#4a210c", 7.5)
path3(hp, "#7a3b14", 3.2, 'opacity="0.85"')
# ghost of the rest of the design
rest = [(HC[0] + heart(T_END + (2 * math.pi - T_END) * i / 30)[0],
         HC[1] + heart(T_END + (2 * math.pi - T_END) * i / 30)[1], 18.5) for i in range(31)]
path3(rest, "#4a210c", 2, 'stroke-dasharray="3 5" opacity="0.6"')

# camera field of view (drawn faintly, under the gantry)
CAMX, CAMY, CAMZ = POSTX + 255, POSTY, 430
CAMX = PCX
fov = 105
corners = [(PCX - fov, PCY - fov, 18), (PCX + fov, PCY - fov, 18), (PCX + fov, PCY + fov, 18), (PCX - fov, PCY + fov, 18)]
poly([P(*c) for c in corners], "#5aa9e6", "#3d8fd1", 1.2, 'fill-opacity="0.08" stroke-dasharray="6 5"')

# ---------------------------------------------------------------- front half of the frame
leg(*legs[2])
extrusion_y(20, YL - 20, XL - 10, 70, s=20)   # right (motor-end) cross member
leg(*legs[3])
extrusion_x(-10, XL + 10, YL - 10, ZR)
box(-30, -10, YL - 22, YL + 2, ZR - 14, ZR + 24, "#8a5a3c", "#6b4329", "#7a4c31")
pulley(-20, YL - 10, ZR + 24)

# ---------------------------------------------------------------- gantry (Y axis)
# carriages on each X rail
box(GX - 24, GX + 24, -8, 28, ZR - 14, ZR + 22, "#f2f2ee", "#d6d6d0", "#e5e5df")
box(GX - 24, GX + 24, YL - 28, YL + 8, ZR - 14, ZR + 22, "#f2f2ee", "#d6d6d0", "#e5e5df")
extrusion_y(-6, YL + 6, GX, ZR + 32)
# Y stepper at the back end of the beam
box(GX - 21, GX + 21, -58, -16, ZR + 8, ZR + 50, "#2c2e33", "#1d1f23", "#26282c")
box(GX - 24, GX + 24, -16, -6, ZR + 6, ZR + 52, "#3d68df", "#2a4fb8", "#3158c8")
pulley(GX, -10, ZR + 52, r=7, h=8)
pulley(GX, YL + 2, ZR + 42, r=7, h=8)
path3([(GX - 7, -10, ZR + 58), (GX - 7, YL + 2, ZR + 48)], "#1b1b1b", 2.2)
path3([(GX + 7, -10, ZR + 58), (GX + 7, YL + 2, ZR + 48)], "#1b1b1b", 2.2)

# nozzle carriage (black printed head) on the beam
box(GX - 30, GX + 30, YC - 26, YC + 26, ZR + 6, ZR + 64, "#2a2b2e", "#17181a", "#202124")
# nozzle: holder ring + tapering tip
cylinder(GX + 40, YC, ZR - 10, ZR + 40, 9, "#eceef1", "#c9ced5")
box(GX + 28, GX + 40, YC - 9, YC + 9, ZR + 20, ZR + 36, "#2a2b2e", "#17181a", "#202124")
cylinder(GX + 40, YC, 62, ZR - 10, 4.5, "#d8dce2", "#aeb5bf")
tipx, tipy = P(GX + 40, YC, 62)
ex, ey = P(GX + 40, YC, 52)
out.append(f'<path d="M{tipx-6:.1f},{tipy:.1f} L{ex-1.5:.1f},{ey:.1f} L{ex+1.5:.1f},{ey:.1f} L{tipx+6:.1f},{tipy:.1f} Z" fill="#8c939d" stroke="#3a3f47"/>')
# syrup stream from nozzle tip to the pancake (the end of the heart)
end = hp[-1]
sx2, sy2 = P(*end)
out.append(f'<path d="M{ex:.1f},{ey:.1f} C{ex:.1f},{ey+40:.1f} {sx2:.1f},{sy2-40:.1f} {sx2:.1f},{sy2:.1f}" '
           f'fill="none" stroke="#5a280e" stroke-width="3.2" stroke-linecap="round"/>')

# front X rail stepper + belt (after the gantry so it sits in front)
stepper(XL + 10, YL - 31, ZR - 22)
box(XL + 6, XL + 54, YL - 35, YL + 15, ZR + 18, ZR + 26, "#3d68df", "#2a4fb8", "#3158c8")
pulley(XL + 31, YL - 10, ZR + 26)
path3([(-20, YL - 18, ZR + 30), (GX - 24, YL - 18, ZR + 30)], "#1b1b1b", 2.4)
path3([(GX + 24, YL - 18, ZR + 31), (XL + 31, YL - 18, ZR + 32)], "#1b1b1b", 2.4)
path3([(-20, YL - 2, ZR + 30), (XL + 31, YL - 2, ZR + 32)], "#1b1b1b", 2.4)

# ---------------------------------------------------------------- syrup bottle + peristaltic pump (right)
BX, BY = 520, 40
cylinder(BX, BY, 0, 150, 28, "#6b3415", "url(#bottle)", "#2c1406")
cylinder(BX, BY, 150, 172, 14, "#e9eaec", "#c9ccd1")
bx_, by_ = P(BX, BY, 95)
out.append(f'<rect x="{bx_-26:.1f}" y="{by_-18:.1f}" width="52" height="30" rx="3" fill="#f3e9d8" stroke="#8a6a44"/>')
out.append(f'<text x="{bx_:.1f}" y="{by_+2:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="#5a280e">SYRUP</text>')

PX, PY = 505, 175
box(PX - 32, PX + 32, PY - 40, PY + 40, 0, 70, "#2f3136", "#1d1f23", "#26282c")
# pump head (round window on the +y face)
for r_, col in ((22, "#43464c"), (8, "#f2c230")):
    poly([P(PX + r_ * math.cos(t / 24 * 2 * math.pi), PY + 40.5, 36 + r_ * math.sin(t / 24 * 2 * math.pi)) for t in range(24)], col, "#111")

# silicone tube: bottle -> pump -> up and over to the nozzle
def tube(d):
    out.append(f'<path d="{d}" fill="none" stroke="#9fb4c2" stroke-width="7" stroke-linecap="round" opacity="0.9"/>')
    out.append(f'<path d="{d}" fill="none" stroke="#e6f3fa" stroke-width="4" stroke-linecap="round"/>')
    out.append(f'<path d="{d}" fill="none" stroke="#7a3b14" stroke-width="1.6" stroke-linecap="round" stroke-dasharray="7 6" opacity="0.8"/>')
a = P(BX, BY, 172); b = P(PX - 10, PY - 40, 60)
tube(f"M{a[0]:.1f},{a[1]:.1f} C{a[0]:.1f},{a[1]-60:.1f} {b[0]+40:.1f},{b[1]-90:.1f} {b[0]:.1f},{b[1]:.1f}")
c = P(PX - 32, PY, 55); n = P(GX + 40, YC, ZR + 40)
tube(f"M{c[0]:.1f},{c[1]:.1f} C{c[0]-80:.1f},{c[1]-190:.1f} {n[0]+40:.1f},{n[1]-160:.1f} {n[0]:.1f},{n[1]:.1f}")

# ---------------------------------------------------------------- camera arm + camera (on top)
extrusion_x(POSTX - 10, CAMX + 25, POSTY, 600)
box(CAMX - 22, CAMX + 22, POSTY - 22, POSTY + 22, 558, 590, "#2b2d31", "#1b1c1f", "#232428")
cylinder(CAMX, POSTY, 542, 558, 10, "#111", "#2b2d31")
ellipse(CAMX, POSTY, 542.2, 6, "#3a6ea5", "#0d0d0d", 1)
# view cone lines
for c in corners:
    a, b = P(CAMX, POSTY, 542), P(*c)
    out.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" stroke="#3d8fd1" '
               f'stroke-width="1.3" stroke-dasharray="6 5" opacity="0.9"/>')

# ---------------------------------------------------------------- electronics (front-left on the table)
EX, EY = 60, 345
box(EX - 70, EX + 70, EY - 30, EY + 40, 0, 10, "#2b7a4b", "#1f5d39", "#246a42")   # Pi
box(EX - 55, EX - 10, EY - 15, EY + 25, 10, 22, "#c9ced5", "#a3aab4", "#b3b9c2")  # USB/ports
box(EX + 110, EX + 210, EY - 30, EY + 40, 0, 12, "#1f6fb2", "#175587", "#1b629e") # Uno
box(EX + 115, EX + 205, EY - 25, EY + 35, 12, 24, "#c23a32", "#962b25", "#ab3029") # CNC shield
for i in range(3):
    box(EX + 125 + i * 27, EX + 145 + i * 27, EY - 10, EY + 15, 24, 34, "#7b1fa2", "#5a167a", "#68198c")
box(EX + 250, EX + 310, EY - 25, EY + 35, 0, 10, "#c62828", "#8e1c1c", "#a52222")  # L298N
box(EX + 268, EX + 300, EY - 10, EY + 20, 10, 34, "#202124", "#111", "#18191b")    # heatsink

# cables: Pi -> Uno (USB), shield -> L298N (pump signal), L298N -> pump
def cable(p0, p1, color, sag=40, w=2.2):
    a, b = P(*p0), P(*p1)
    out.append(f'<path d="M{a[0]:.1f},{a[1]:.1f} C{a[0]:.1f},{a[1]+sag:.1f} {b[0]:.1f},{b[1]+sag:.1f} {b[0]:.1f},{b[1]:.1f}" '
               f'fill="none" stroke="{color}" stroke-width="{w}" stroke-linecap="round"/>')
cable((EX + 70, EY + 5, 5), (EX + 110, EY + 5, 6), "#6d737d", 30, 3)
cable((EX + 205, EY + 10, 20), (EX + 250, EY + 10, 8), "#e0a100", 25)
cable((EX + 310, EY + 0, 6), (PX - 10, PY + 40, 10), "#c62828", 60)
cable((EX + 310, EY + 8, 6), (PX - 4, PY + 40, 8), "#222", 66)

# ---------------------------------------------------------------- labels
label(P(CAMX - 22, POSTY + 10, 575), "L", "Overhead camera",
      "Pi Camera / USB webcam, looks straight\ndown; photographs the finished syrup")
label(P(POSTX + 10, POSTY + 10, 420), "L", "Camera mast",
      "20 mm aluminium extrusion")
label(P(-20, YL - 10, ZR + 20), "L", "Frame",
      "20 mm T-slot extrusion on\nprinted feet, ~400 × 300 mm")
label(P(-20, 18, ZR + 30), "L", "GT2 timing belts",
      "one per axis, around idler pulleys")
label(P(EX - 20, EY + 40, 8), "L", "Raspberry Pi",
      "camera server, designs, learning (ILC),\nsends G-code over USB")
label(P(EX + 160, EY + 40, 18), "L", "Arduino Uno + CNC Shield V3",
      "GRBL 1.1, DRV8825 stepper drivers (X, A, Y)")
label(P(EX + 284, EY + 35, 20), "L", "L298N motor driver",
      "PWM speed control for the pump")
label(P(PCX + 20, PCY + PR, 12), "R", "Pancake",
      "on a plate on the bed")
label(P(HC[0] + 26, HC[1] + 34, 19), "R", "Syrup design",
      "drawn as a continuous line;\ndashed = still to draw")
label(P(GX + 44, YC + 4, 54), "R", "Nozzle",
      "fed by the tube, ~4 cm\nabove the pancake")
label(P(XL + 50, YL + 11, ZR), "R", "X motors (2 × NEMA 17)",
      "one on each rail, driven together;\nmove the gantry front/back")
label(P(PX + 20, PY + 40, 45), "R", "Peristaltic pump",
      "12 V DC; speed sets how much syrup flows")
label(P(BX + 15, BY + 25, 120), "R", "Syrup reservoir",
      "chocolate syrup, silicone tube to pump")
label(P(GX + 30, YC + 10, ZR + 50), "R", "Nozzle carriage",
      "black printed head, rides the Y beam")
label(P(GX, -37, ZR + 50), "R", "Y motor (NEMA 17)",
      "moves the carriage along the beam")
label(P(GX, YL - 60, ZR + 42), "R", "Y gantry beam",
      "spans both X rails on printed carriages")

# lay out labels: left and right columns, sorted by anchor height, evenly spaced
for side, tx, align in (("L", 40, "start"), ("R", 1140, "start")):
    items = sorted([l for l in LABELS if l[1] == side], key=lambda l: l[0][1])  # noqa
    top, bot = 150, 1000
    gap = (bot - top) / max(1, len(items) - 1)
    for i, (anc, _, t, sub) in enumerate(items):
        ty = top + i * gap
        draw_label(anc, tx, ty, t, sub, side)

# axis triad
ax0 = (470, 215)
for (dx, dy, dz, name) in ((60, 0, 0, "X"), (0, 60, 0, "Y"), (0, 0, 60, "Z")):
    vx = (dx * CA - dy * SA); vy = ((dx * SA + dy * CA) * SE - dz * CE)
    out.append(f'<line x1="{ax0[0]}" y1="{ax0[1]}" x2="{ax0[0]+vx*0.8:.1f}" y2="{ax0[1]+vy*0.8:.1f}" '
               f'stroke="#5b6270" stroke-width="1.6" marker-end="url(#arr)"/>')
    out.append(f'<text x="{ax0[0]+vx*0.95:.1f}" y="{ax0[1]+vy*0.95+5:.1f}" text-anchor="middle" class="bt">{name}</text>')

# flow strip
fy = 1095
out.append(f'<line x1="40" y1="{fy-28}" x2="{W-40}" y2="{fy-28}" stroke="#e2e4e8"/>')
steps = ["Design (Pi)", "G-code → Arduino/GRBL", "Steppers move nozzle", "Pump pushes syrup",
         "Camera photo", "Topping guide on screen"]
x = 40
for i, s in enumerate(steps):
    w = 9.2 * len(s) + 24
    out.append(f'<rect x="{x}" y="{fy-18}" width="{w:.0f}" height="28" rx="14" fill="#f2f4f7" stroke="#cfd4db"/>')
    out.append(f'<text x="{x + w/2:.1f}" y="{fy+1}" text-anchor="middle" class="cap" font-weight="700">{s}</text>')
    x += w
    if i < len(steps) - 1:
        out.append(f'<line x1="{x+6}" y1="{fy-4}" x2="{x+30}" y2="{fy-4}" stroke="#5b6270" stroke-width="1.6" marker-end="url(#arr)"/>')
        x += 38

out.append("</svg>")

here = os.path.dirname(os.path.abspath(__file__))
svg_path = os.path.join(here, "device.svg")
with open(svg_path, "w") as f:
    f.write("\n".join(out))
print("wrote", svg_path)

if "--png" in sys.argv:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.launch()
        pg = br.new_page(viewport={"width": W, "height": H}, device_scale_factor=2)
        pg.goto("file://" + svg_path)
        pg.screenshot(path=os.path.join(here, "device.png"))
        br.close()
    print("wrote", os.path.join(here, "device.png"))
