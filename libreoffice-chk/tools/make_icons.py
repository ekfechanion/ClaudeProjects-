# -*- coding: utf-8 -*-
"""Δημιουργεί τα εικονίδια του πρόσθετου (σελίδα εγγράφου με σημάδι ελέγχου)."""
import os
from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "extension", "icons")


def icon(size):
    S = 8  # υπερδειγματοληψία για ομαλές γραμμές
    W = size * S
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = W * 0.12
    fold = W * 0.22
    page = [(m, m * 0.6), (W - m - fold, m * 0.6), (W - m, m * 0.6 + fold), (W - m, W - m * 0.6),
            (m, W - m * 0.6)]
    d.polygon(page, fill=(255, 255, 255, 255), outline=(60, 90, 140, 255))
    d.line(page + [page[0]], fill=(60, 90, 140, 255), width=max(S, int(W * 0.045)))
    d.polygon([(W - m - fold, m * 0.6), (W - m - fold, m * 0.6 + fold), (W - m, m * 0.6 + fold)],
              fill=(200, 215, 235, 255))
    lw = max(S, int(W * 0.05))
    for i in range(3):
        y = W * (0.36 + i * 0.13)
        d.line([(m + W * 0.1, y), (W - m - W * 0.12, y)], fill=(150, 165, 190, 255), width=lw)
    c = (30, 150, 70, 255)
    tw = max(2 * S, int(W * 0.12))
    d.line([(W * 0.42, W * 0.70), (W * 0.56, W * 0.84), (W * 0.92, W * 0.46)], fill=c, width=tw,
           joint="curve")
    return im.resize((size, size), Image.LANCZOS)


for s in (16, 26, 42):
    icon(s).save(os.path.join(OUT, "doccheck_%d.png" % s))
print("ok")


def gear(size, color=(70, 80, 95, 255)):
    """Εικονίδιο γραναζιού (για τις ρυθμίσεις)."""
    import math
    S = 8
    W = size * S
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx = cy = W / 2.0
    r_out, r_in, teeth = W * 0.46, W * 0.34, 8
    pts = []
    for i in range(teeth * 4):
        ang = 2 * math.pi * i / (teeth * 4)
        r = r_out if (i % 4) in (1, 2) else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    d.polygon(pts, fill=color)
    d.ellipse([cx - W * 0.30, cy - W * 0.30, cx + W * 0.30, cy + W * 0.30], fill=color)
    d.ellipse([cx - W * 0.13, cy - W * 0.13, cx + W * 0.13, cy + W * 0.13], fill=(0, 0, 0, 0))
    return im.resize((size, size), Image.LANCZOS)


for s in (16, 26):
    gear(s).save(os.path.join(OUT, "gear_%d.png" % s))
print("gear ok")
