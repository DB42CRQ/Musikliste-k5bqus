#!/usr/bin/env python3
"""build_konzerte.py: Erzeugt konzerte.json und konzerte-version.json aus JUKEBOX_Konzerte.csv.

Format der CSV: Trennzeichen ;, Felder in Anführungszeichen, "" als Escape, Zeilenumbrüche innerhalb der Bemerkung.
Kodierung wird erkannt (UTF-8 mit/ohne BOM, Windows-1252).

Aufruf:  python tools/build_konzerte.py --csv JUKEBOX_Konzerte.csv --stand 2026-12-26 --out site/

Geschrieben wird nur, wenn die Prüfung bestanden ist. Im Log stehen nur Zeilennummern, keine Inhalte.
Exit-Codes: 0 = ok, 2 = Prüfung nicht bestanden, 3 = Datei unlesbar / falsches Format.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sys
import tempfile

from build_data import _decode, clean

# Spalte in der CSV -> Feld in konzerte.json
SPALTEN = {"konzertnr": "nr", "interpret": "interpret", "konzertdatum": "datum", "konzertort": "ort",
           "konzertpreis": "preis", "konzertopenair": "openair", "konzertthomas": "thomas", "konzerttina": "tina",
           "konzertbemerkung": "bemerkung"}
JA, NEIN = {"ja", "wahr", "true", "-1", "1", "x"}, {"nein", "falsch", "false", "0", ""}


class Fehler(Exception):
    pass


def log(msg: str) -> None:
    print(f"[build_konzerte] {msg}", flush=True)


def parse_datum(s: str):
    """TT.MM.JJJJ (auch mit angehängter Uhrzeit) -> JJJJ-MM-TT, sonst None."""
    m = re.match(r"^\s*(\d{1,2})\.(\d{1,2})\.(\d{4})(?:\s+[\d:]+)?\s*$", s or "")
    if not m:
        return None
    try:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        return None


def parse_preis(s: str):
    """'1.234,50 €' -> 1234.5; leer -> 0 (= unbekannt); None = keine Zahl."""
    t = re.sub(r"[\s€]|EUR", "", s or "")
    if not t:
        return 0
    if not re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?|\d+(,\d+)?", t):
        return None
    v = round(float(t.replace(".", "").replace(",", ".")), 2)
    return int(v) if v == int(v) else v


def parse_ja(s: str):
    t = (s or "").strip().lower()
    return True if t in JA else False if t in NEIN else None


def parse_text(s: str) -> str:
    """Bemerkung: Zeilenumbrüche bleiben erhalten, Leerraum wird bereinigt."""
    zeilen = [clean(z) for z in re.split(r"\r\n|\r|\n", s or "")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(zeilen)).strip()


def parse_csv(data: bytes):
    """Gibt (zeilen, probleme, kodierung) zurück. probleme: Liste (Datensatz-Nummer, Feldname)."""
    text, enc = _decode(data)
    try:
        table = list(csv.reader(io.StringIO(text, newline=""), delimiter=";", strict=True))
    except csv.Error as e:
        raise Fehler(f"CSV nicht lesbar ({e}). Wurde die Datei vollständig exportiert?")
    if not table:
        raise Fehler("Die CSV ist leer.")
    kopf = [clean(h).lower() for h in table[0]]
    fehlt = [k for k in SPALTEN if k not in kopf]
    if fehlt:
        raise Fehler("Kopfzeile unvollständig, es fehlt: " + ", ".join(fehlt))
    pos = {feld: kopf.index(sp) for sp, feld in SPALTEN.items()}
    rows, prob = [], []
    for n, z in enumerate(table[1:], 1):
        if not any(c.strip() for c in z):
            continue
        if len(z) != len(kopf):
            prob.append((n, "Spaltenzahl"))
            continue
        g = lambda feld: z[pos[feld]]
        r = {"nr": clean(g("nr")), "interpret": clean(g("interpret")), "datum": parse_datum(g("datum")),
             "ort": clean(g("ort")), "preis": parse_preis(g("preis")), "openair": parse_ja(g("openair")),
             "thomas": parse_ja(g("thomas")), "tina": parse_ja(g("tina")), "bemerkung": parse_text(g("bemerkung"))}
        prob += [(n, k) for k in ("datum", "preis", "openair", "thomas", "tina") if r[k] is None]
        prob += [(n, k) for k in ("nr", "interpret", "ort") if not r[k]]
        # Ein Tippfehler in einem Feld wirft das Konzert nicht raus: Datum bleibt leer ("unbekannt"), Rest auf Standard
        r["datum"] = r["datum"] or ""
        r["preis"] = r["preis"] or 0
        for k in ("openair", "thomas", "tina"):
            r[k] = bool(r[k])
        rows.append(r)
    return rows, prob, enc


def pruefen(rows, prob, min_rows):
    n = len(rows)
    nrs = [r["nr"] for r in rows if r["nr"]]
    def anteil(*felder):
        return sum(1 for _, k in prob if k in felder)
    grenze = max(1, n // 20)   # höchstens 5 % fehlerhafte Felder
    return [
        (f"(a) mindestens {min_rows} Konzerte", n >= min_rows, f"{n}"),
        ("(b) Zeilen haben alle Spalten", anteil("Spaltenzahl") == 0, f"{anteil('Spaltenzahl')} Abweichungen"),
        ("(c) Interpret, Ort und Datum gefüllt (≥ 95 %)", anteil("interpret", "ort", "datum") <= grenze, f"{anteil('interpret', 'ort', 'datum')} Fehler"),
        ("(d) Preis und Ja/Nein-Felder lesbar (≥ 95 %)", anteil("preis", "openair", "thomas", "tina") <= grenze, f"{anteil('preis', 'openair', 'thomas', 'tina')} Fehler"),
        ("(e) KonzertNr eindeutig", len(set(nrs)) == len(nrs), f"{len(nrs) - len(set(nrs))} doppelt"),
    ]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Musikliste: konzerte.json aus der Konzert-CSV erzeugen")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out", default="site/")
    ap.add_argument("--stand", help="Stand JJJJ-MM-TT (sonst heutiges Datum)")
    ap.add_argument("--min-rows", type=int, default=20)
    a = ap.parse_args(argv)
    try:
        data = open(a.csv, "rb").read()
        rows, prob, enc = parse_csv(data)
    except (OSError, Fehler) as e:
        log(f"FEHLER: {e}")
        return 3
    log(f"{len(rows)} Konzerte gelesen, Kodierung {enc}")
    for n, feld in prob[:30]:
        log(f"Hinweis: Datensatz {n}: Feld „{feld}“ leer oder nicht lesbar")
    tor = pruefen(rows, prob, a.min_rows)
    for name, ok, det in tor:
        log(f"Prüfung {'OK    ' if ok else 'FEHLER'} {name}: {det}")
    if not all(ok for _, ok, _ in tor):
        log("ERGEBNIS: Prüfung NICHT bestanden. Die bisherige Konzertliste bleibt online.")
        return 2
    datenstand = a.stand or dt.date.today().isoformat()
    stand = dt.date.fromisoformat(datenstand).strftime("%d.%m.%Y")
    version = hashlib.sha256(data).hexdigest()[:12]
    kopf = {"version": version, "datenstand": datenstand, "stand": stand, "zeilen": len(rows)}
    os.makedirs(a.out, exist_ok=True)
    for name, obj in (("konzerte.json", dict(kopf, rows=rows)), ("konzerte-version.json", kopf)):
        fd, tmp = tempfile.mkstemp(dir=a.out, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, separators=(",", ":"))
        os.replace(tmp, os.path.join(a.out, name))
    log(f"ERGEBNIS: OK, {len(rows)} Konzerte, Stand {stand}, version {version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
