#!/usr/bin/env python3
"""fetch_konzerte.py: Holt JUKEBOX_Konzerte.csv aus demselben OneDrive-Ordner wie die Songliste.

Es wird derselbe Freigabelink benutzt (Secret ONEDRIVE_PDF_URL). Nur wenn die Konzerte einmal in einem
anderen Ordner liegen sollten, kommt dessen Link in das zweite Secret ONEDRIVE_KONZERTE_URL.

Die Konzertliste ist eine Zugabe: Fehlt sie oder klappt der Download nicht, gibt es eine Warnung [W91]/[W92],
die Songliste läuft trotzdem weiter und die zuletzt veröffentlichte Konzertliste bleibt online (Exit 0).

Notlösung ohne OneDrive: manual/konzerte.csv

Ausgaben (GitHub Actions): file, changed (true|false), sha256, stand (JJJJ-MM-TT), source
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys

import fetch_pdf as f

KONZERTE_DATEI = (os.environ.get("KONZERTE_DATEI") or "JUKEBOX_Konzerte.csv").strip()
KOPF = ("konzertnr", "interpret", "konzertdatum")


def log(code: str, msg: str) -> None:
    print(f"[fetch_konzerte] [{code}] {msg}", flush=True)


def warnung(msg: str) -> None:
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning title=Konzertliste::{msg}", flush=True)


def ohne_ergebnis(code: str, msg: str) -> int:
    log(code, msg + " Die bisherige Konzertliste bleibt online, die Songliste ist nicht betroffen.")
    warnung(f"[{code}] {msg}")
    f.set_output("file", "")
    f.set_output("changed", "false")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="downloads")
    ap.add_argument("--state", default="state_konzerte.json")
    ap.add_argument("--manual-dir", default="manual")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    manual = os.path.join(a.manual_dir, "konzerte.csv")
    if os.path.isfile(manual):
        data, source = open(manual, "rb").read(), "manual/konzerte.csv"
        stand = dt.date.today().isoformat()
        log("I05", f"Notlösung aktiv: {source} liegt im Repository. OneDrive wird für die Konzerte nicht abgefragt.")
    else:
        link = (os.environ.get("ONEDRIVE_KONZERTE_URL") or os.environ.get("ONEDRIVE_PDF_URL") or "").strip()
        if not link.lower().startswith(("https://", "http://")) or " " in link:
            return ohne_ergebnis("W90", "Kein gültiger OneDrive-Link im Secret.")
        kind, _ = f.link_kind(link)
        res, status = f.try_folder(link, kind, datei=KONZERTE_DATEI, kopf=KOPF, melden=lambda m: None)
        if status == 12:
            return ohne_ergebnis("W91", f"Im OneDrive-Ordner fehlt die Datei „{KONZERTE_DATEI}“.")
        if not res:
            return ohne_ergebnis("W92", f"„{KONZERTE_DATEI}“ ließ sich nicht aus OneDrive laden"
                                        f"{'' if status else ' (der Link führt nicht zu einem Ordner)'}.")
        data, _, stand, name = res
        source = f"OneDrive-Ordner: {name}"

    sha = hashlib.sha256(data).hexdigest()
    path = os.path.join(a.out, "konzerte.csv")
    with open(path, "wb") as fh:
        fh.write(data)
    old = {}
    if os.path.isfile(a.state):
        try:
            old = json.load(open(a.state, encoding="utf-8"))
        except Exception:
            log("W40", f"{a.state} ist unlesbar und wird als leer behandelt.")
    changed = old.get("sha256") != sha
    log("I40", f"Datei: CSV, {f.fmtn(len(data))} Bytes, SHA-256 {sha[:12]}…")
    log("I41" if changed else "I42", "GEÄNDERT, die Konzertliste wird neu gebaut." if changed else "UNVERÄNDERT.")
    f.set_output("file", path)
    f.set_output("changed", "true" if changed else "false")
    f.set_output("sha256", sha)
    f.set_output("stand", stand)
    f.set_output("source", source.replace("\n", " "))
    return 0


if __name__ == "__main__":
    sys.exit(main())
