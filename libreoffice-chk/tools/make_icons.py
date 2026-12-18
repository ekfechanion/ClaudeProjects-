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
