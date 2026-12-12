#!/usr/bin/env python3
"""Erzeugt eine synthetische Liste im Layout der Fotoseiten (A4 quer, Kopf und Fuß je Seite).
Aufruf: python tests/make_synthetic_pdf.py out.pdf [--pages 120] [--extra 3] [--no-columns-page 5] [--csv out.csv]"""
import argparse, csv, random
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
WORDS = ("Love Night Road River Blue Heart Fire Rain Song Dream Light Moon Sun Train Home Wild Gold "
         "Stone Rose Sky Time Way Dance Soul Street City Ocean Summer Winter Angel Ghost Mercy").split()
ARTISTS = ["Hornsby,Bruce", "R.E.M.", "The Waterboys", "Diverse", "Müller,Jürgen", "Beyoncé", "Clark, Gary Jr.",
           "Thompson,Richard & Linda", "U2", "Åström,Kristofer", "Østergaard,Lars", "Nelson,Willie"]
ALBUMS = ["Live", "Greatest hits", "Filling the gaps - the best of what's left", "@#%&*! Smilers",
          "Rolling Stone Rare Trax 38 - Americana Vol. 1 (T", "Über den Wolken", "Café del Mar"]
MON = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]

def rows(n, seed=7):
    rnd = random.Random(seed)
    out = []
    for i in range(n):
        t = " ".join(rnd.choice(WORDS) for _ in range(rnd.randint(1, 4)))
        y = rnd.choice([0] + list(range(1955, 2026)))
        out.append([t, rnd.choice(ARTISTS), rnd.choice(ALBUMS), y])
    out.sort(key=lambda r: r[0].lower())
    return out

def fit(t, w):
    """Kürzt wie der echte Export: Text, der nicht in die Spalte passt, wird abgeschnitten."""
    while t and pdfmetrics.stringWidth(t, "DV", 9) > w:
        t = t[:-1]
    return t

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out"); ap.add_argument("--pages", type=int, default=120)
    ap.add_argument("--per-page", type=int, default=38); ap.add_argument("--extra", type=int, default=0)
    ap.add_argument("--no-columns-page", type=int, default=0); ap.add_argument("--csv")
    a = ap.parse_args()
    pdfmetrics.registerFont(TTFont("DV", FONT)); pdfmetrics.registerFont(TTFont("DVB", FONTB))
    global W, H
    W, H = landscape(A4)
    data = rows(a.pages * a.per_page)
    if a.extra:
        data += [[f"Zzz Neuer Song {k + 1}", "Neu,Interpret", "Neues Album", 2025] for k in range(a.extra)]
    c = canvas.Canvas(a.out, pagesize=(W, H))
    c.setTitle("Synthetische Musikliste")
    total = -(-len(data) // a.per_page)
    xs = [12, 0.52 * W, 0.68 * W, 0.93 * W]
    for p in range(total):
        chunk = data[p * a.per_page:(p + 1) * a.per_page]
        y = H - 26
        if p + 1 != a.no_columns_page:
            c.setFont("DVB", 9)
            for x, h in zip(xs, ["Songtitel", "Interpret", "Titel", "Jahr"]):
                c.drawString(x, y, h)
        y -= 15.6
        c.setFont("DV", 9)
        for k, r in enumerate(chunk):
            if k % 2:
                c.setFillColorRGB(0.92, 0.92, 0.92); c.rect(8, y - 3, W - 16, 13.6, stroke=0, fill=1); c.setFillColorRGB(0, 0, 0)
            if p + 1 == a.no_columns_page:
                c.drawString(12, y, f"{r[0]} {r[1]} {r[2]} {r[3] or ''}")
            else:
                c.drawString(xs[0], y, r[0]); c.drawString(xs[1], y, fit(r[1], xs[2] - xs[1] - 6)); c.drawString(xs[2], y, fit(r[2], xs[3] - xs[2] - 6))
                if r[3]:
                    c.drawRightString(W - 16, y, str(r[3]))
            y -= 13.6
        c.setFont("DV", 9)
        c.drawString(16, 18, f"Donnerstag, 23. {MON[9]} 2025")
        c.drawRightString(W - 16, 18, f"Seite {p + 1} von {total}")
        c.showPage()
    c.save()
    if a.csv:
        with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Songtitel", "Interpret", "Titel", "Jahr"])
            for r in data:
                w.writerow([r[0], fit(r[1], 0.16 * W - 6), fit(r[2], 0.25 * W - 6), r[3] or ""])
    print(f"{a.out}: {total} Seiten, {len(data)} Zeilen")

if __name__ == "__main__":
    main()
