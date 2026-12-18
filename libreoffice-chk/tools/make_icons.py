# -*- coding: utf-8 -*-
"""Δημιουργεί τα εικονίδια του πρόσθετου σε πολλά μεγέθη.

Τα σχέδια γίνονται σε πολύ μεγάλη ανάλυση (1024 px) και μικραίνουν με φίλτρο Lanczos,
ώστε να είναι καθαρά και σε οθόνες υψηλής ανάλυσης (HiDPI, κλίμακα 125%-200%).
Στιλ: επίπεδο, όπως τα εικονίδια Colibre του LibreOffice.

Χρήση: python3 tools/make_icons.py
"""
import math
import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extension", "icons")
BIG = 1024

OUTLINE = (102, 102, 102, 255)     # γκρι περίγραμμα (Colibre)
PAGE = (255, 255, 255, 255)
FOLD = (221, 221, 221, 255)
LINES = (150, 150, 150, 255)
GREEN = (46, 160, 67, 255)
GEAR = (95, 99, 104, 255)


def _p(v):
    return v * BIG


def document():
    im = Image.new("RGBA", (BIG, BIG), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1, f = _p(0.14), _p(0.04), _p(0.76), _p(0.92), _p(0.20)
    lw = int(_p(0.055))
    page = [(x0, y0), (x1 - f, y0), (x1, y0 + f), (x1, y1), (x0, y1)]
    d.polygon(page, fill=OUTLINE)
    i = lw
    inner = [(x0 + i, y0 + i), (x1 - f - i * 0.4, y0 + i), (x1 - i, y0 + f + i * 0.4),
             (x1 - i, y1 - i), (x0 + i, y1 - i)]
    d.polygon(inner, fill=PAGE)
    d.polygon([(x1 - f, y0), (x1 - f, y0 + f), (x1, y0 + f)], fill=OUTLINE)
    d.polygon([(x1 - f + i * 0.9, y0 + i * 2.2), (x1 - f + i * 0.9, y0 + f - i * 0.9),
               (x1 - i * 2.2, y0 + f - i * 0.9)], fill=FOLD)
    th = _p(0.06)
    for k, (a, b) in enumerate([(0.25, 0.52), (0.25, 0.65), (0.25, 0.65), (0.25, 0.48)]):
        y = _p(0.30 + k * 0.13)
        d.rounded_rectangle([_p(a), y, _p(b), y + th], radius=th / 2, fill=LINES)
    # πράσινο σήμα ελέγχου με λευκό δαχτυλίδι που το ξεχωρίζει από τη σελίδα
    cx, cy, r = _p(0.70), _p(0.71), _p(0.28)
    ring = _p(0.05)
    d.ellipse([cx - r - ring, cy - r - ring, cx + r + ring, cy + r + ring], fill=(255, 255, 255, 255))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GREEN)
    w = int(_p(0.075))
    pts = [(cx - r * 0.50, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.40), (cx + r * 0.52, cy - r * 0.36)]
    d.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")
    for x, y in (pts[0], pts[2]):
        d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=(255, 255, 255, 255))
    return im


def gear():
    im = Image.new("RGBA", (BIG, BIG), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = _p(0.5)
    teeth, r_out, r_in = 8, _p(0.47), _p(0.36)
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        half_top, half_root = math.pi / teeth * 0.42, math.pi / teeth * 0.62
        for ang, rad in ((a - half_root, r_in), (a - half_top, r_out), (a + half_top, r_out),
                         (a + half_root, r_in)):
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    d.polygon(pts, fill=GEAR)
    d.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], fill=GEAR)
    h = _p(0.15)
    d.ellipse([cx - h, cy - h, cx + h, cy + h], fill=(0, 0, 0, 0))
    return im


def save(img, name, size):
    img.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, "%s_%d.png" % (name, size)))


def main():
    os.makedirs(OUT, exist_ok=True)
    doc, g = document(), gear()
    # 128 px για τη γραμμή εργαλείων: το LibreOffice τα μικραίνει μόνο του στο μέγεθος που
    # χρειάζεται (16/24/32 px… ανάλογα με την κλίμακα της οθόνης), άρα μένουν καθαρά
    save(doc, "doccheck", 128)
    save(g, "gear", 128)
    save(doc, "doccheck", 42)     # διαχείριση επεκτάσεων
    save(g, "gear", 16)           # κουμπί «Ρυθμίσεις» στο παράθυρο αποτελεσμάτων
    print("εικονίδια στο", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
