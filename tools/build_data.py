#!/usr/bin/env python3
"""build_data.py: Erzeugt data.json und version.json fuer die Musikliste.

Quellen:  PDF (spaltenbasiert, PyMuPDF, Fallback pdfplumber), CSV, XLSX.
Ausgabe:  <out>/data.json, <out>/version.json, parse_report.md
          (data.json wird NUR geschrieben, wenn das Qualitaetstor bestanden ist).

Beispiele:
  python tools/build_data.py --pdf liste.pdf --out site/
  python tools/build_data.py --csv liste.csv --stand 2025-10-23 --out site/
  python tools/build_data.py --input datei.xlsx --out site/ --report parse_report.md

Exit-Codes: 0 = ok, 2 = Qualitaetstor verfehlt, 3 = Datei unlesbar / falsches Format.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import random
import re
import sys
import tempfile
import unicodedata
from collections import Counter

HEADERS = ["songtitel", "interpret", "titel", "jahr"]
COL_TOL = 2.0   # pt, Toleranz Spaltenanfang
ROW_TOL = 2.0   # pt, Toleranz gleiche Zeile
MIN_ROWS_PAGE, MAX_ROWS_PAGE = 25, 50
YEAR_MIN, YEAR_MAX = 1900, dt.date.today().year + 1   # nächstes Jahr erlaubt (Vorab-Erscheinungen)

WOCHENTAGE = "Montag|Dienstag|Mittwoch|Donnerstag|Freitag|Samstag|Sonntag"
MONATE = ["januar", "februar", "märz", "april", "mai", "juni", "juli",
          "august", "september", "oktober", "november", "dezember"]
RE_FOOT_DATE = re.compile(
    r"(?:%s),?\s*(\d{1,2})\.\s*([A-Za-zäÄ]+)\s+(\d{4})" % WOCHENTAGE)
RE_FOOT_PAGE = re.compile(r"Seite\s+(\d+)\s+von\s+(\d+)")


def log(msg: str) -> None:
    print(f"[build_data] {msg}", flush=True)


# ---------------------------------------------------------------- Bereinigung
REMOVED = Counter()


def _is_bad_char(c: str) -> bool:
    o = ord(c)
    if c in "\t\n\r":
        return False
    if o == 0xFFFD or 0x25A0 <= o <= 0x25FF:   # Ersatzzeichen, Kaestchen
        return True
    if 0xE000 <= o <= 0xF8FF or o >= 0xF0000:  # Private Use
        return True
    cat = unicodedata.category(c)
    if cat in ("Cc", "Cs", "Co", "Cn"):
        return True
    if cat == "Cf" and o not in (0x200D,):     # Formatzeichen (z. B. Soft Hyphen, BOM)
        return True
    return False


def clean(s: str) -> str:
    if s is None:
        return ""
    s = unicodedata.normalize("NFC", str(s))
    out = []
    for c in s:
        if _is_bad_char(c):
            REMOVED["U+%04X" % ord(c)] += 1
            continue
        out.append(" " if c in "\t\n\r " else c)
    return re.sub(r"\s+", " ", "".join(out)).strip()


def parse_year(s: str):
    """Gibt (jahr:int, ok:bool) zurueck. Leer -> (0, True)."""
    s = clean(s)
    if not s:
        return 0, True
    m = re.fullmatch(r"(\d{4})(?:\.0)?", s)
    if m:
        y = int(m.group(1))
        return y, YEAR_MIN <= y <= YEAR_MAX
    return 0, False


# ---------------------------------------------------------------- PDF
def _pdf_words(path):
    """Liefert Liste von Seiten, je (breite, [(x0, y0, x1, y1, text)])."""
    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        try:
            import fitz  # type: ignore
        except ImportError:
            fitz = None
    pages = []
    if fitz is not None:
        doc = fitz.open(path)
        for p in doc:
            pages.append((p.rect.width, [(w[0], w[1], w[2], w[3], w[4]) for w in p.get_text("words")]))
        return pages, "PyMuPDF"
    import pdfplumber  # type: ignore
    with pdfplumber.open(path) as pdf:
        for p in pdf.pages:
            ws = p.extract_words(keep_blank_chars=False, use_text_flow=False)
            pages.append((p.width, [(w["x0"], w["top"], w["x1"], w["bottom"], w["text"]) for w in ws]))
    return pages, "pdfplumber"


def _group_lines(words):
    words = sorted(words, key=lambda w: (round(w[1], 1), w[0]))
    lines = []
    for w in words:
        if lines and abs(lines[-1][0] - w[1]) <= ROW_TOL:
            lines[-1][1].append(w)
        else:
            lines.append([w[1], [w]])
    for ln in lines:
        ln[1].sort(key=lambda w: w[0])
    return lines


def _find_header(lines):
    for i, (y, ws) in enumerate(lines):
        names = [clean(w[4]).lower() for w in ws]
        if all(h in names for h in HEADERS):
            starts = {}
            for w in ws:
                n = clean(w[4]).lower()
                if n in HEADERS and n not in starts:
                    starts[n] = w[0]
            if starts["songtitel"] < starts["interpret"] < starts["titel"] < starts["jahr"]:
                return i, starts
    return None, None


def parse_pdf(path):
    pages, engine = _pdf_words(path)
    log(f"PDF geöffnet mit {engine}: {len(pages)} Seiten")
    total_words = sum(len(w) for _, w in pages)
    if total_words == 0:
        raise SystemExit_(3, "Die PDF hat keine Textebene (eingescannt?). OCR nötig: tesseract -l deu+eng, 300 dpi.")
    rows, raw, problems, per_page = [], [], [], []
    stand = None
    stand_iso = None
    page_nums = []
    last_starts = None
    pages_without_header = []
    for pno, (width, words) in enumerate(pages, start=1):
        lines = _group_lines(words)
        hidx, starts = _find_header(lines)
        if starts is None:
            pages_without_header.append(pno)
            if last_starts is None:
                # Naeherung laut Konzept
                starts = {"songtitel": 0.0, "interpret": 0.52 * width,
                          "titel": 0.68 * width, "jahr": 0.93 * width}
            else:
                starts = last_starts
            hidx = -1
        last_starts = starts
        col_order = sorted(HEADERS, key=lambda h: starts[h])
        count = 0
        for li, (y, ws) in enumerate(lines):
            if li <= hidx:
                continue  # Seitenkopf und alles darueber
            ws = [(w[0], w[1], w[2], w[3], clean(w[4])) for w in ws]  # jedes Wort genau einmal bereinigen
            text = " ".join(w[4] for w in ws)
            # Seitenfuss erkennen
            if RE_FOOT_PAGE.search(text) or RE_FOOT_DATE.search(text):
                m = RE_FOOT_DATE.search(text)
                if m:
                    mon = m.group(2).lower()
                    if mon in MONATE:
                        d = dt.date(int(m.group(3)), MONATE.index(mon) + 1, int(m.group(1)))
                        stand_iso = stand_iso or d.isoformat()
                mp = RE_FOOT_PAGE.search(text)
                if mp:
                    page_nums.append((int(mp.group(1)), int(mp.group(2))))
                continue
            if not text.strip():
                continue
            cols = {h: [] for h in HEADERS}
            for w in ws:
                col = col_order[0]
                for h in col_order:
                    if starts[h] - COL_TOL <= w[0]:
                        col = h
                cols[col].append(w[4])
            # Jahr-Spalte: nur eine vierstellige Zahl ist das Jahr. Andere Woerter dort sind
            # ueberlaufender Albumtext und gehoeren zur Spalte davor.
            jw = cols["jahr"]
            if jw and not (len(jw) == 1 and re.fullmatch(r"\d{4}", jw[0])):
                yr = [w for w in jw if re.fullmatch(r"\d{4}", w)]
                keep = yr[-1:] if yr and jw[-1] == yr[-1] else []
                spill = jw[:-1] if keep else jw
                prev_col = col_order[col_order.index("jahr") - 1]
                cols[prev_col].extend(spill)
                cols["jahr"] = keep
            rec = [clean(" ".join(cols[h])) for h in HEADERS]
            if not rec[0]:
                if rows and rows[-1][4] == pno:
                    prev = rows[-1]
                    for k in range(4):
                        if rec[k]:
                            prev[k] = clean(prev[k] + " " + rec[k])
                    problems.append(f"Seite {pno}: Folgezeile an vorherige angehängt: {text!r}")
                    raw[-1] = raw[-1] + " ⏎ " + text
                    continue
                problems.append(f"Seite {pno}: Zeile ohne Songtitel, Rohtext als Songtitel übernommen: {text!r}")
                rec = [clean(text), "", "", ""]
            rows.append(rec + [pno])
            raw.append(text)
            count += 1
        per_page.append(count)
    if stand_iso:
        d = dt.date.fromisoformat(stand_iso)
        stand = d.strftime("%d.%m.%Y")
    meta = {"engine": engine, "pages": len(pages), "per_page": per_page,
            "pages_without_header": pages_without_header, "page_nums": page_nums}
    return rows, raw, problems, meta, stand_iso, stand


# ---------------------------------------------------------------- CSV / XLSX
def _decode(data: bytes):
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8"), "UTF-8 mit BOM"
    try:
        return data.decode("utf-8"), "UTF-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "Windows-1252"


def _map_header(header):
    idx = {}
    for i, h in enumerate(header):
        n = clean(h).lower()
        if n in HEADERS and n not in idx:
            idx[n] = i
    missing = [h for h in HEADERS if h not in idx]
    if missing:
        raise SystemExit_(3, f"Kopfzeile unvollständig, es fehlen die Spalten: {', '.join(missing)} "
                             f"(gefunden: {[clean(h) for h in header]})")
    return idx


def _table_rows(table):
    rows, raw, problems = [], [], []
    hdr_i = None
    for i, r in enumerate(table[:20]):
        names = [clean(c).lower() for c in r]
        if all(h in names for h in HEADERS):
            hdr_i = i
            break
    if hdr_i is None:
        raise SystemExit_(3, "Keine Kopfzeile mit Songtitel, Interpret, Titel, Jahr gefunden.")
    idx = _map_header(table[hdr_i])
    for n, r in enumerate(table[hdr_i + 1:], start=hdr_i + 2):
        if not any(clean(c) for c in r):
            continue
        get = lambda h: clean(r[idx[h]]) if idx[h] < len(r) else ""
        rec = [get("songtitel"), get("interpret"), get("titel"), get("jahr")]
        if not rec[0]:
            problems.append(f"Zeile {n}: Songtitel leer: {r!r}")
        rows.append(rec + [n])
        raw.append(" | ".join(clean(c) for c in r))
    return rows, raw, problems


def parse_csv(path):
    data = open(path, "rb").read()
    text, enc = _decode(data)
    sample = text[:20000]
    first = sample.splitlines()[0] if sample else ""
    delim = max([";", ",", "\t"], key=lambda d: first.count(d))
    log(f"CSV erkannt: Kodierung {enc}, Trennzeichen {'TAB' if delim == chr(9) else delim!r}")
    table = list(csv.reader(io.StringIO(text), delimiter=delim))
    rows, raw, problems = _table_rows(table)
    return rows, raw, problems, {"engine": f"csv ({enc}, Trennzeichen {'TAB' if delim == chr(9) else delim})"}


def parse_xlsx(path):
    import openpyxl  # type: ignore
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    table = [["" if c is None else (str(int(c)) if isinstance(c, float) and c.is_integer() else str(c)) for c in r]
             for r in ws.iter_rows(values_only=True)]
    rows, raw, problems = _table_rows(table)
    return rows, raw, problems, {"engine": f"xlsx (Tabelle {ws.title!r})"}


# ---------------------------------------------------------------- Fehler
class SystemExit_(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code
        self.msg = msg


# ---------------------------------------------------------------- Referenz
def reference_check(rows, ref_path):
    """Vergleicht Seiten Zeile fuer Zeile mit einer Referenz (JSON: {"seite": [[s,i,a,j],..]})."""
    ref = json.load(open(ref_path, encoding="utf-8"))
    out, ok = [], True
    offset = int(ref.get("_seiten_offset", 0))
    for key, exp in ref.items():
        if key.startswith("_"):
            continue
        pno = int(key) - offset
        got = [[r[0], r[1], r[2], parse_year(r[3])[0]] for r in rows if r[4] == pno]
        exp = [[clean(e[0]), clean(e[1]), clean(e[2]), int(e[3] or 0)] for e in exp]
        same = got == exp
        ok &= same
        out.append(f"- Referenzseite {key} (Datei-Seite {pno}): {len(got)} Zeilen, erwartet {len(exp)}: "
                   f"{'OK' if same else 'ABWEICHUNG'}")
        if not same:
            for k in range(max(len(got), len(exp))):
                g = got[k] if k < len(got) else None
                e = exp[k] if k < len(exp) else None
                if g != e:
                    out.append(f"  - Zeile {k + 1}: erwartet {e} · gelesen {g}")
    return ok, out


# ---------------------------------------------------------------- Hauptteil
def build(args):
    src = args.pdf or args.csv or args.xlsx or args.input
    if not src or not os.path.isfile(src):
        raise SystemExit_(3, f"Eingabedatei nicht gefunden: {src}")
    data = open(src, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    kind = "pdf" if args.pdf else "csv" if args.csv else "xlsx" if args.xlsx else None
    if kind is None:
        ext = os.path.splitext(src)[1].lower()
        kind = {".pdf": "pdf", ".csv": "csv", ".txt": "csv", ".xlsx": "xlsx"}.get(ext)
        if data[:4] == b"%PDF":
            kind = "pdf"
        elif data[:2] == b"PK" and kind != "xlsx":
            kind = "xlsx"
    log(f"Eingabe: {os.path.basename(src)} ({len(data):,} Bytes; Typ {kind}; SHA-256 {sha[:12]}…)".replace(",", "."))
    REMOVED.clear()
    stand_iso = stand = None
    if kind == "pdf":
        if not data.startswith(b"%PDF"):
            raise SystemExit_(3, "Datei beginnt nicht mit %PDF, ist also keine PDF.")
        try:
            rows, raw, problems, meta, stand_iso, stand = parse_pdf(src)
        except SystemExit_:
            raise
        except Exception as e:  # kaputte PDF
            raise SystemExit_(3, f"PDF nicht lesbar ({type(e).__name__}: {e}). Abgeschnitten oder beschädigt?")
    elif kind == "csv":
        rows, raw, problems, meta = parse_csv(src)
    elif kind == "xlsx":
        rows, raw, problems, meta = parse_xlsx(src)
    else:
        raise SystemExit_(3, f"Unbekannter Dateityp: {src}")
    if args.stand:  # z. B. Aenderungsdatum aus OneDrive (CSV/XLSX)
        stand_iso = args.stand[:10]
    if not stand_iso and kind != "pdf":
        stand_iso = dt.datetime.fromtimestamp(os.path.getmtime(src)).date().isoformat()
    if stand_iso:
        stand = dt.date.fromisoformat(stand_iso).strftime("%d.%m.%Y")

    # ---------------- Datensaetze
    artists, albums, a_idx, b_idx = [], [], {}, {}
    out_rows, bad_years = [], []
    for k, r in enumerate(rows):
        y, ok = parse_year(r[3])
        if not ok:
            bad_years.append((k, r))
        if r[1] not in a_idx:
            a_idx[r[1]] = len(artists)
            artists.append(r[1])
        if r[2] not in b_idx:
            b_idx[r[2]] = len(albums)
            albums.append(r[2])
        out_rows.append([r[0], a_idx[r[1]], b_idx[r[2]], y])

    # ---------------- Qualitaetstor
    n = len(out_rows)
    gate = []
    filled = sum(1 for r in rows if r[0] and r[1])
    share = filled / n if n else 0
    gate.append(("(a) ≥ 99,9 % mit Songtitel und Interpret", n > 0 and share >= 0.999,
                 f"{filled} von {n} = {share * 100:.3f} %"))
    gate.append((f"(b) Jahr leer oder {YEAR_MIN}–{YEAR_MAX}", not bad_years,
                 f"{len(bad_years)} ungültige Jahre" + (f", z. B. {bad_years[0][1][:4]}" if bad_years else "")))
    if kind == "pdf":
        pp = meta["per_page"]
        outl = [i + 1 for i, c in enumerate(pp) if not (MIN_ROWS_PAGE <= c <= MAX_ROWS_PAGE)]
        # letzte Seite darf kuerzer sein
        outl_hard = [p for p in outl if not (p == len(pp) and pp[-1] >= 1)]
        gate.append(("(c) 25–50 Zeilen pro Seite (letzte Seite darf kürzer sein)", not outl_hard,
                     f"min {min(pp) if pp else 0}, max {max(pp) if pp else 0}, Ausreißer-Seiten: {outl or 'keine'}"))
        gate.append(("(c2) Jede Seite hat den Kopf Songtitel/Interpret/Titel/Jahr", not meta["pages_without_header"],
                     f"Seiten ohne Kopf: {meta['pages_without_header'] or 'keine'}"))
        if meta["page_nums"]:
            mx = meta["page_nums"][0][1]
            gate.append(("(c3) Seitenfuß 'Seite N von M' vollständig", len(meta["page_nums"]) == meta["pages"] == mx,
                         f"{len(meta['page_nums'])} Fußzeilen, PDF hat {meta['pages']} Seiten, Fuß nennt {mx}"))
        else:
            gate.append(("(c3) Seitenfuß 'Seite N von M' vorhanden", False, "kein Seitenfuß gefunden"))
    gate.append(("(e) Stand der Liste bekannt", bool(stand_iso), stand or "kein Datum gefunden"))
    if args.min_rows:
        gate.append((f"(f) mindestens {args.min_rows} Zeilen", n >= args.min_rows, f"{n} Zeilen"))
    ref_lines = []
    if args.reference:
        ok, ref_lines = reference_check(rows, args.reference)
        gate.append(("(d) Referenzseiten stimmen Zeile für Zeile", ok, "siehe Abschnitt Referenz"))
    passed = all(g[1] for g in gate)

    version = sha[:12]
    doc = {"version": version, "datenstand": stand_iso, "stand": stand, "zeilen": n,
           "artists": artists, "albums": albums, "rows": out_rows}
    vdoc = {"version": version, "stand": stand, "datenstand": stand_iso, "zeilen": n,
            "quelle": os.path.basename(src) if args.show_name else kind.upper(),
            "erzeugt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}

    # ---------------- Bericht
    rep = []
    rep.append("# parse_report.md\n")
    rep.append(f"- Quelle: `{os.path.basename(src)}` ({kind.upper()}; {len(data):,} Bytes)".replace(",", "."))
    rep.append(f"- Leser: {meta['engine']}")
    rep.append(f"- SHA-256: `{sha}` → version `{version}`")
    rep.append(f"- Stand der Liste: {stand or '–'} ({stand_iso or '–'})")
    if kind == "pdf":
        pp = meta["per_page"]
        rep.append(f"- Seitenzahl: {meta['pages']}")
        rep.append(f"- Zeilen pro Seite: Minimum {min(pp) if pp else 0}, Maximum {max(pp) if pp else 0}, "
                   f"Durchschnitt {(sum(pp) / len(pp)) if pp else 0:.1f}")
        hist = Counter(pp)
        rep.append(f"- Verteilung Zeilen/Seite: " + ", ".join(f"{k}×{v}" for k, v in sorted(hist.items())))
        rep.append(f"- Zeilenrechnung: {sum(pp)} Datenzeilen = alle Textzeilen minus {meta['pages']} Kopfzeilen "
                   f"minus {len(meta['page_nums'])} Fußzeilen")
    rep.append(f"- **Datensätze (Zeilen): {n}**")
    rep.append(f"- Interpreten (verschieden): {len(artists)}")
    rep.append(f"- Alben (verschieden): {len(albums)}")
    rep.append(f"- Ohne Jahr (0): {sum(1 for r in out_rows if r[3] == 0)}")
    rep.append(f"- Entfernte Zeichen: " + (", ".join(f"{k} ×{v}" for k, v in sorted(REMOVED.items())) or "keine"))
    rep.append("\n## Qualitätstor\n")
    for name, ok, det in gate:
        rep.append(f"- {'✅' if ok else '❌'} {name}: {det}")
    rep.append(f"\n**Ergebnis: {'BESTANDEN' if passed else 'NICHT BESTANDEN'}**\n")
    if ref_lines:
        rep.append("## Referenz\n")
        rep.extend(ref_lines)
        rep.append("")
    rep.append("## Jahresverteilung (Jahrzehnte)\n")
    dec = Counter((r[3] // 10 * 10) if r[3] else 0 for r in out_rows)
    rep.append("| Jahrzehnt | Zeilen |\n|---|---|")
    for k in sorted(dec):
        rep.append(f"| {'ohne Jahr' if k == 0 else str(k) + 'er'} | {dec[k]} |")
    rep.append("\n## Auffällige Zeilen\n")
    rep.extend(f"- {p}" for p in problems[:200]) if problems else rep.append("- keine")
    if bad_years:
        rep.extend(f"- ungültiges Jahr: {r[:4]}" for _, r in bad_years[:50])
    rep.append("\n## 30 zufällige Stichproben (Roh-Zeile → Datensatz)\n")
    rnd = random.Random(42)
    for k in sorted(rnd.sample(range(n), min(30, n))):
        r = out_rows[k]
        rep.append(f"- #{k + 1} (S. {rows[k][4]}) `{raw[k]}` → "
                   f"**{r[0]}** | {artists[r[1]]} | {albums[r[2]]} | {r[3]}")
    report = "\n".join(rep) + "\n"
    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as f:
            f.write(report)
        log(f"Bericht geschrieben: {args.report}")
    for name, ok, det in gate:
        log(f"Qualitätstor {'OK    ' if ok else 'FEHLER'} {name}: {det}")
    if not passed:
        log("ERGEBNIS: Qualitätstor NICHT bestanden. data.json bleibt unverändert.")
        return 2, doc
    # atomar schreiben
    os.makedirs(args.out, exist_ok=True)
    for name, obj in (("data.json", doc), ("version.json", vdoc)):
        fd, tmp = tempfile.mkstemp(dir=args.out, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, os.path.join(args.out, name))
    size = os.path.getsize(os.path.join(args.out, "data.json"))
    log(f"ERGEBNIS: OK, {n} Songs, Stand {stand}, version {version}, data.json {size / 1e6:.2f} MB")
    return 0, doc


def main(argv=None):
    ap = argparse.ArgumentParser(description="Musikliste: data.json aus PDF/CSV/XLSX erzeugen")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pdf")
    g.add_argument("--csv")
    g.add_argument("--xlsx")
    g.add_argument("--input", help="Typ wird automatisch erkannt")
    ap.add_argument("--out", default="site/")
    ap.add_argument("--report", default="parse_report.md")
    ap.add_argument("--stand", help="Stand JJJJ-MM-TT (für CSV/XLSX, sonst Datei-Änderungsdatum)")
    ap.add_argument("--reference", help="JSON mit Referenzseiten (nur beim Entwickeln)")
    ap.add_argument("--min-rows", type=int, default=0)
    ap.add_argument("--show-name", action="store_true", help="Dateinamen in version.json nennen")
    args = ap.parse_args(argv)
    try:
        code, _ = build(args)
    except SystemExit_ as e:
        log(f"FEHLER: {e.msg}")
        if args.report:
            with open(args.report, "w", encoding="utf-8") as f:
                f.write(f"# parse_report.md\n\n**FEHLER:** {e.msg}\n")
        return e.code
    return code


if __name__ == "__main__":
    sys.exit(main())
