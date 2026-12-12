#!/usr/bin/env python3
"""Erzeugt die App-Icons selbst (keine fremde Grafik): dunkelblaues Quadrat mit weisser Schallplatte und Note.
Aufruf: python tools/make_icons.py site/   (braucht Pillow)"""
import sys, os
from PIL import Image, ImageDraw

def icon(size):
    S = 4 * size  # Supersampling fuer glatte Kanten
    im = Image.new("RGB", (S, S), (27, 58, 99))
    d = ImageDraw.Draw(im)
    c = S / 2
    r = S * 0.36
    d.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255))
    for k, f in enumerate((0.92, 0.80, 0.68)):  # Rillen
        rr = r * f
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=(205, 214, 228), width=max(2, S // 160))
    rl = r * 0.36  # Etikett
    d.ellipse([c - rl, c - rl, c + rl, c + rl], fill=(27, 58, 99))
    # Achtelnote auf dem Etikett
    nx, ny, nr = c - rl * 0.18, c + rl * 0.35, rl * 0.28
    d.ellipse([nx - nr * 1.2, ny - nr, nx + nr * 1.2, ny + nr], fill=(255, 255, 255))
    sx = nx + nr * 1.05
    d.rectangle([sx - nr * 0.28, ny - rl * 0.95, sx, ny], fill=(255, 255, 255))
    d.polygon([(sx, ny - rl * 0.95), (sx + rl * 0.45, ny - rl * 0.6), (sx + rl * 0.45, ny - rl * 0.38), (sx, ny - rl * 0.7)], fill=(255, 255, 255))
    return im.resize((size, size), Image.LANCZOS)

out = sys.argv[1] if len(sys.argv) > 1 else "site"
for s in (180, 192, 512):
    icon(s).save(os.path.join(out, f"icon-{s}.png"), optimize=True)
    print("geschrieben:", os.path.join(out, f"icon-{s}.png"))
