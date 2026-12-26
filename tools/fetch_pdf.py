#!/usr/bin/env python3
"""fetch_pdf.py: Holt die aktuelle Musikliste aus einem OneDrive-Freigabelink.

Ablauf (Konzept Abschnitt 9.1):
  0. Liegt manual/liste.pdf (oder .csv/.xlsx) im Repository, wird diese Datei genommen (Notlösung).
  1. Ordner-Link: Inhalt listen, neueste Datei (.csv/.xlsx/.pdf) wählen
     (innerhalb von 10 Minuten gilt: CSV vor XLSX vor PDF) und herunterladen.
  2. Datei-Link: Varianten nacheinander, je 3 Versuche mit 10 s Pause:
       V1 Freigabelink + download=1
       V2 api.onedrive.com/v1.0/shares/u!<id>/root/content        (privates OneDrive, altes Verfahren)
       V3 <host>/_api/v2.0/shares/u!<id>/driveitem/content          (SharePoint)
       V4 my.microsoftpersonalcontent.com/_api/v2.0/shares/u!<id>/driveitem/content
          mit anonymem "Badger"-Token (privates OneDrive, neues Verfahren seit 2025)
     Beim Ordner-Link wird das neue Verfahren zuerst probiert.
  3. SHA-256 berechnen und mit state.json vergleichen.

Der Link selbst wird NIE ausgegeben. Jede Meldung hat einen Code (z. B. [E30]),
die Bedeutung steht in ANLEITUNG_DENNIS.md.

Ausgaben (für GitHub Actions in $GITHUB_OUTPUT, sonst auf stdout):
  file, kind (pdf|csv|xlsx), sha256, version, changed (true|false), stand (JJJJ-MM-TT oder leer), source

Exit-Codes: 0 ok · 10 Secret fehlt/ungültig · 11 Download fehlgeschlagen · 12 Ordner ohne passende Datei
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
MIN_PDF = 100 * 1024
TRIES = int(os.environ.get("FETCH_TRIES", "3"))
PAUSE = float(os.environ.get("FETCH_RETRY_PAUSE", "10"))
TIMEOUT = float(os.environ.get("FETCH_TIMEOUT", "120"))
API_PERSONAL = os.environ.get("ONEDRIVE_API_BASE", "https://api.onedrive.com/v1.0").rstrip("/")
SAME_EXPORT = dt.timedelta(minutes=10)
PRIO = {".csv": 0, ".xlsx": 1, ".pdf": 2}


def fmtn(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def log(code: str, msg: str) -> None:
    print(f"[fetch_pdf] [{code}] {msg}", flush=True)


def gh_error(msg: str) -> None:
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::error title=Musikliste::{msg}", flush=True)


def set_output(key: str, val: str) -> None:
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{key}={val}\n")
    print(f"[fetch_pdf] output {key}={val}", flush=True)


# ------------------------------------------------------------------ HTTP
class _Redirects(urllib.request.HTTPRedirectHandler):
    def __init__(self):
        self.hops = []
        self.urls = []  # volle Adressen, nur intern (nie ausgeben)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self.hops.append((code, urllib.parse.urlsplit(newurl).netloc))
        self.urls.append(newurl)
        if len(self.hops) > 15:
            raise urllib.error.HTTPError(newurl, 310, "zu viele Weiterleitungen", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Resp:
    def __init__(self, status, ctype, body, hops, err=None, headers=None, urls=None):
        self.status, self.ctype, self.body, self.hops, self.err = status, ctype or "", body or b"", hops, err
        self.headers = headers or {}
        self.urls = urls or []


def http_get(url: str, accept: str = "*/*", headers=None, data: bytes | None = None) -> Resp:
    rd = _Redirects()
    opener = urllib.request.build_opener(rd)
    h = {"User-Agent": UA, "Accept": accept, "Accept-Language": "de-DE,de;q=0.9,en;q=0.8"}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h, data=data, method="POST" if data is not None else "GET")
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return Resp(r.status, r.headers.get("Content-Type"), r.read(), rd.hops, headers=dict(r.headers), urls=rd.urls)
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return Resp(e.code, e.headers.get("Content-Type") if e.headers else "", body, rd.hops, urls=rd.urls)
    except Exception as e:  # DNS, Timeout, TLS, Verbindungsabbruch
        return Resp(0, "", b"", rd.hops, err=f"{type(e).__name__}: {str(e)[:160]}", urls=rd.urls)


# ------------------------------------------------------------------ Badger (privates OneDrive, neues Verfahren)
# Microsoft laesst anonyme Abrufe ueber api.onedrive.com bei vielen privaten Konten nicht mehr zu
# (HTTP 401 "UnauthenticatedVroomException"). Die OneDrive-Webseite selbst holt dafuer ein
# anonymes Sitzungs-Token ("Badger") und fragt my.microsoftpersonalcontent.com ab. Genau das tun wir auch.
BADGER_TOKEN_URL = os.environ.get("ONEDRIVE_BADGER_TOKEN_URL", "https://api-badgerp.svc.ms/v1.0/token")
API_PERSONAL_NEW = os.environ.get("ONEDRIVE_PERSONAL_CONTENT_BASE", "https://my.microsoftpersonalcontent.com/_api/v2.0").rstrip("/")
BADGER_APP_ID = "1141147648"
BADGER_APP_UUID = "5cbed6ac-a083-4e14-b191-b4ba07653de2"
_BADGER = {}


def badger_headers():
    """Anonymes Token holen (einmal pro Lauf). Gibt Header-Dict oder None zurueck."""
    if "h" in _BADGER:
        return _BADGER["h"]
    r = http_get(BADGER_TOKEN_URL, accept="application/json",
                 headers={"Content-Type": "application/json", "AppId": BADGER_APP_ID},
                 data=json.dumps({"appId": BADGER_APP_UUID}).encode())
    tok = None
    if r.status == 200:
        try:
            tok = json.loads(r.body.decode("utf-8")).get("token")
        except Exception:
            tok = None
    if tok:
        log("I25", "Anonymes OneDrive-Sitzungs-Token (Badger) erhalten.")
        _BADGER["h"] = {"Authorization": "Badger " + tok, "Prefer": "autoredeem"}
    else:
        log("W25", f"Anonymes Sitzungs-Token (Badger) nicht erhalten: HTTP {r.status or '-'} · {classify(r)}")
        _BADGER["h"] = None
    return _BADGER["h"]


_IDS = {}


def share_ids(link: str):
    if link not in _IDS:
        _IDS[link] = _share_ids(link)
    return _IDS[link]


def _share_ids(link: str):
    """Share-IDs fuer das neue Verfahren: aus dem Link selbst und, falls die Weiterleitung von
    1drv.ms einen redeem-Code liefert, aus diesem (ohne die Adressen auszugeben)."""
    ids = [share_id(link)]
    if "1drv.ms" in urllib.parse.urlsplit(link).netloc.lower() or os.environ.get("FETCH_EXPAND_ALWAYS"):
        r = http_get(link, accept="text/html")
        for u in [link] + r.urls:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(u).query)
            red = (q.get("redeem") or [""])[0]
            if red:
                rid = "u!" + red.rstrip("=")
                if rid not in ids:
                    ids.append(rid)
                log("I26", "Kurzlink aufgelöst: enthält einen redeem-Code (Konto nutzt das neue OneDrive-Verfahren).")
                break
        else:
            log("I26", f"Kurzlink aufgelöst ohne redeem-Code ({describe_hops(r.hops)}).")
    return ids


def classify(r: Resp) -> str:
    """Kurzbeschreibung der Antwortart, ohne Link."""
    b = r.body
    if r.err:
        return f"keine Antwort ({r.err})"
    if b[:4] == b"%PDF":
        if len(b) < MIN_PDF:
            return f"PDF, {fmtn(len(b))} Bytes (zu klein, < 100 KB)"
        if b"%%EOF" not in b[-2048:]:
            return f"PDF, {fmtn(len(b))} Bytes, aber unvollständig (Ende %%EOF fehlt, Download abgebrochen?)"
        return f"PDF, {fmtn(len(b))} Bytes"
    if 300 <= r.status < 400:
        return f"Weiterleitung ohne Ende (HTTP {r.status}, zu viele Weiterleitungen oder Schleife)"
    if b[:2] == b"PK":
        return f"ZIP/XLSX, {fmtn(len(b))} Bytes"
    head = b[:4000].decode("utf-8", "replace").lower()
    if "html" in r.ctype.lower() or "<html" in head or "<!doctype" in head:
        if any(k in head for k in ("login.live.com", "login.microsoftonline.com", "sign in", "anmelden", "signin")):
            return "HTML-Anmeldeseite (Link verlangt eine Anmeldung oder ist nicht 'Jeder mit dem Link')"
        return "HTML-Seite (Vorschau statt Datei)"
    if "json" in r.ctype.lower() or head.lstrip().startswith("{"):
        try:
            j = json.loads(b.decode("utf-8", "replace"))
            e = j.get("error", {}) if isinstance(j, dict) else {}
            if e:
                return f"Fehler-JSON (code={e.get('code')!s}, message={str(e.get('message'))[:120]})"
            return "JSON"
        except Exception:
            return "JSON (unlesbar)"
    if "songtitel" in head.split("\n", 1)[0]:
        return f"CSV-Text, {fmtn(len(b))} Bytes"
    if not b:
        return "leere Antwort"
    return f"unbekannter Inhalt ({r.ctype or 'ohne Content-Type'}, {len(b)} Bytes)"


def accept_file(r: Resp, want: str | None = None, kopf=("songtitel", "interpret")) -> str | None:
    """Gibt 'pdf'/'xlsx'/'csv' zurück, wenn die Antwort brauchbar ist. kopf = Spalten, die eine CSV haben muss."""
    if r.status != 200 or r.err:
        return None
    b = r.body
    if b[:4] == b"%PDF" and len(b) >= MIN_PDF and b"%%EOF" in b[-2048:] and want in (None, "pdf"):
        return "pdf"
    if b[:2] == b"PK" and len(b) > 1000 and want in (None, "xlsx"):
        return "xlsx"
    if want in (None, "csv"):
        head = b[:4000].split(b"\n", 1)[0]   # nur die Kopfzeile (ein Schnitt mitten im Umlaut würde das Dekodieren stören)
        for enc in ("utf-8-sig", "cp1252"):
            try:
                first = head.decode(enc).split("\n", 1)[0].lower()
                if all(k in first for k in kopf):
                    return "csv"
            except UnicodeDecodeError:
                continue
    return None


def describe_hops(hops) -> str:
    if not hops:
        return "keine Weiterleitung"
    parts = []
    for c, h in hops:
        if parts and parts[-1][0] == (c, h):
            parts[-1][1] += 1
        else:
            parts.append([(c, h), 1])
    return f"{len(hops)} Weiterleitungen: " + " → ".join(f"{c} {h}" + (f" (×{k})" if k > 1 else "") for (c, h), k in parts)


# ------------------------------------------------------------------ Link
def share_id(link: str) -> str:
    return "u!" + base64.urlsafe_b64encode(link.encode("utf-8")).decode("ascii").rstrip("=")


def link_kind(link: str):
    p = urllib.parse.urlsplit(link)
    host = p.netloc.lower()
    if host.endswith("sharepoint.com") or "-my.sharepoint" in host:
        return "sharepoint", host
    if host in ("1drv.ms", "onedrive.live.com", "onedrive.com", "www.onedrive.com") or host.endswith("live.com"):
        return "personal", host
    return "unbekannt", host


def with_download1(link: str) -> str:
    p = urllib.parse.urlsplit(link)
    q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
    q = [(k, v) for k, v in q if k.lower() != "download"] + [("download", "1")]
    return urllib.parse.urlunsplit((p.scheme, p.netloc, p.path, urllib.parse.urlencode(q), p.fragment))


def sp_base(link: str) -> str:
    p = urllib.parse.urlsplit(link)
    return f"{p.scheme}://{p.netloc}/_api/v2.0"


# ------------------------------------------------------------------ Ordner
def parse_time(s: str):
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except Exception:
        return None


# Nur diese Datei im Ordner zaehlt (Gross-/Kleinschreibung egal). "*" = alte Regel (neueste passende Datei).
LISTE_DATEI = (os.environ.get("LISTE_DATEI") or "Song-Liste.pdf").strip()


def name_matches(name: str, datei: str | None = None) -> bool:
    datei = datei or LISTE_DATEI
    if datei == "*":
        return True
    return name.strip().casefold() == datei.casefold()


def pick_file(items, datei: str | None = None):
    """Nur Dateien mit dem Namen LISTE_DATEI; davon die neueste (bei "*": innerhalb von 10 Minuten CSV vor XLSX vor PDF)."""
    cands = []
    for it in items:
        name = it.get("name", "")
        if not name_matches(name, datei):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext not in PRIO or "folder" in it:
            continue
        t = parse_time(it.get("lastModifiedDateTime", "")) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        cands.append((t, ext, it))
    if not cands:
        return None, []
    newest = max(c[0] for c in cands)
    group = [c for c in cands if newest - c[0] <= SAME_EXPORT]
    group.sort(key=lambda c: (PRIO[c[1]], -c[0].timestamp()))
    return group[0], sorted(cands, key=lambda c: c[0], reverse=True)


def try_folder(link: str, kind: str, datei: str | None = None, kopf=("songtitel", "interpret"), melden=gh_error):
    """Gibt (ergebnis, status) zurück. datei: gesuchter Dateiname (Standard LISTE_DATEI), kopf: Pflichtspalten einer CSV,
    melden: Funktion für die Meldung im GitHub-Lauf (fetch_konzerte.py nimmt eine Warnung statt eines Fehlers).
    ergebnis = (bytes, dateityp, stand, name) oder None.
    status: True = Ordner ok, 11/12 = Ordner, aber Fehler (Exit-Code), False = kein Ordner."""
    datei = datei or LISTE_DATEI
    sid = share_id(link)
    urls = []  # (Beschriftung, Adresse, Header, Basis fuer Element-Download)
    if kind in ("personal", "unbekannt"):
        bh = badger_headers()
        if bh:
            for k, sid2 in enumerate(share_ids(link)):
                urls.append((f"Ordner-Listing privat neu (my.microsoftpersonalcontent.com …/driveitem/children{', redeem-Code' if k else ''})",
                             f"{API_PERSONAL_NEW}/shares/{sid2}/driveitem/children", bh, API_PERSONAL_NEW))
        urls.append(("Ordner-Listing privat (api.onedrive.com …/root/children)", f"{API_PERSONAL}/shares/{sid}/root/children", None, API_PERSONAL))
    if kind in ("sharepoint", "unbekannt"):
        urls.append(("Ordner-Listing SharePoint (…/_api/v2.0/shares/…/driveitem/children)", f"{sp_base(link)}/shares/{sid}/driveitem/children", None, sp_base(link)))
    for label, url, hdr, base in urls:
        r = http_get(url, accept="application/json", headers=hdr)
        log("I20", f"{label}: HTTP {r.status or '-'} · {classify(r)} · {describe_hops(r.hops)}")
        if r.status != 200:
            continue
        try:
            j = json.loads(r.body.decode("utf-8"))
        except Exception:
            continue
        items = j.get("value")
        if not isinstance(items, list):
            continue
        log("I21", f"Ordner erkannt: {len(items)} Einträge")
        for it in items[:30]:
            log("I21", f"  - {it.get('name')} · {it.get('size', '?')} Bytes · geändert {it.get('lastModifiedDateTime', '?')}")
        chosen, cands = pick_file(items, datei)
        if not chosen:
            if datei == "*":
                log("E21", "Der Ordner enthält keine .pdf-, .csv- oder .xlsx-Datei.")
                melden("[E21] Der OneDrive-Ordner enthält keine .pdf-, .csv- oder .xlsx-Datei.")
            else:
                log("E21", f"Im Ordner liegt keine Datei namens „{datei}“ (Groß-/Kleinschreibung egal). "
                           f"Alle anderen Dateien werden absichtlich ignoriert. Datei genau so benennen.")
                melden(f"[E21] Im OneDrive-Ordner fehlt die Datei „{datei}“.")
            return None, 12
        t, ext, it = chosen
        log("I22", f"Gewählt: {it.get('name')} (geändert {it.get('lastModifiedDateTime')}, "
                   f"{len(cands)} passende Datei(en), Regel: nur „{datei}“, andere Dateien im Ordner werden ignoriert)")
        dl = it.get("@content.downloadUrl") or it.get("@microsoft.graph.downloadUrl")
        tries = []
        if dl:
            tries.append(("Download-Adresse aus dem Listing", dl))
        drive_id = (it.get("parentReference") or {}).get("driveId")
        if it.get("id") and drive_id:
            tries.append(("Download über Element-ID", f"{base}/drives/{urllib.parse.quote(drive_id)}/items/{urllib.parse.quote(it['id'])}/content"))
        want = ext[1:]
        for lbl, du in tries:
            for n in range(1, TRIES + 1):
                rr = http_get(du, headers=hdr if lbl == "Download über Element-ID" else None)
                got = accept_file(rr, want, kopf)
                log("I23" if got else "W23", f"{lbl}, Versuch {n}/{TRIES}: HTTP {rr.status or '-'} · {classify(rr)}")
                if got:
                    stand = t.date().isoformat() if t.year > 1 else ""
                    return (rr.body, got, stand, it.get("name")), True
                if n < TRIES:
                    time.sleep(PAUSE)
        log("E22", "Die gewählte Datei aus dem Ordner ließ sich nicht herunterladen.")
        melden("[E22] Datei im OneDrive-Ordner gefunden, aber Download fehlgeschlagen.")
        return None, 11
    log("I24", "Kein Ordner-Listing möglich, behandle den Link als Datei-Link.")
    return None, False


# ------------------------------------------------------------------ Datei-Link
def try_file(link: str, kind: str):
    sid = share_id(link)
    variants = [
        ("V1 Freigabelink + download=1", with_download1(link)),
        ("V2 privates OneDrive (api.onedrive.com …/root/content)", f"{API_PERSONAL}/shares/{sid}/root/content"),
        ("V3 SharePoint (…/_api/v2.0/shares/…/driveitem/content)", f"{sp_base(link)}/shares/{sid}/driveitem/content"),
    ]
    if kind in ("personal", "unbekannt") and badger_headers():
        for k, sid2 in enumerate(share_ids(link)):
            variants.append((f"V4 privates OneDrive neu (my.microsoftpersonalcontent.com …/driveitem/content{', redeem-Code' if k else ''})",
                             f"{API_PERSONAL_NEW}/shares/{sid2}/driveitem/content"))
    summary = []
    for label, url in variants:
        last = None
        hdr = badger_headers() if label.startswith("V4") else None
        for n in range(1, TRIES + 1):
            r = http_get(url, headers=hdr)
            got = accept_file(r)
            desc = classify(r)
            log("I30" if got else "W30", f"{label}, Versuch {n}/{TRIES}: HTTP {r.status or '-'} · {desc} · {describe_hops(r.hops)}")
            if got:
                log("I31", f"Erfolgreich mit {label}.")
                lm = r.headers.get("Last-Modified")
                stand = ""
                if lm:
                    try:
                        stand = dt.datetime.strptime(lm, "%a, %d %b %Y %H:%M:%S %Z").date().isoformat()
                    except ValueError:
                        stand = ""
                return r.body, got, stand, label
            last = f"HTTP {r.status or '-'} · {desc}"
            if n < TRIES:
                time.sleep(PAUSE)
        summary.append(f"{label}: {last}")
    log("E30", "Keine Variante hat eine gültige Datei geliefert (PDF > 100 KB, CSV oder XLSX).")
    if any("Anmeldeseite" in x for x in summary) and any("401" in x for x in summary):
        log("E31", "Muster: Anmeldeseite + HTTP 401. Prüfen: Link in einem privaten Browserfenster (ohne Anmeldung) öffnen. "
                   "Fragt OneDrive dort nach einer Anmeldung, ist die Freigabe nicht 'Jeder mit dem Link' "
                   "(z. B. 'Bestimmte Personen') oder abgelaufen: neu freigeben, Secret ersetzen.")
    for s in summary:
        log("E30", "  " + s)
    gh_error("[E30] Download aus OneDrive fehlgeschlagen. Details im Log (Schritt 'Liste herunterladen').")
    return None


# ------------------------------------------------------------------ Hauptteil
def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="downloads")
    ap.add_argument("--state", default="state.json")
    ap.add_argument("--manual-dir", default="manual")
    ap.add_argument("--url", help="nur für Tests; sonst Umgebungsvariable ONEDRIVE_PDF_URL")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)

    data = kind = None
    stand = ""
    source = ""
    for ext in ("pdf", "csv", "xlsx"):
        mp = os.path.join(a.manual_dir, f"liste.{ext}")
        if os.path.isfile(mp):
            data, kind, source = open(mp, "rb").read(), ext, f"manual/liste.{ext}"
            stand = ""  # PDF: aus dem Seitenfuß; CSV/XLSX: Commit-Datum unten
            log("I05", f"Notlösung aktiv: {source} liegt im Repository ({fmtn(len(data))} Bytes). OneDrive wird nicht abgefragt.")
            if ext != "pdf":
                stand = dt.datetime.fromtimestamp(os.path.getmtime(mp), dt.timezone.utc).date().isoformat()
            break

    if data is None:
        link = (a.url or os.environ.get("ONEDRIVE_PDF_URL") or "").strip()
        if not link:
            log("E10", "Das Secret ONEDRIVE_PDF_URL fehlt oder ist leer. "
                       "Repository → Settings → Secrets and variables → Actions → New repository secret.")
            gh_error("[E10] Secret ONEDRIVE_PDF_URL fehlt oder ist leer.")
            return 10
        if not link.lower().startswith(("https://", "http://")) or " " in link:
            log("E11", f"Das Secret ONEDRIVE_PDF_URL ist kein Link (beginnt nicht mit https://, Länge {len(link)} Zeichen). "
                       "Bitte nur den Link einfügen, ohne Anführungszeichen oder Text davor.")
            gh_error("[E11] Secret ONEDRIVE_PDF_URL ist kein gültiger Link.")
            return 10
        kind_l, host = link_kind(link)
        log("I10", f"Link-Typ: {kind_l} (Host {host}, Länge {len(link)} Zeichen). Der Link selbst wird nicht ausgegeben.")
        if kind_l == "unbekannt":
            log("W10", "Host ist weder 1drv.ms/onedrive.live.com noch *.sharepoint.com. Versuche trotzdem alle Wege.")
        res, is_folder = try_folder(link, kind_l)
        if res:
            data, kind, stand, name = res
            source = f"OneDrive-Ordner: {name}"
        elif is_folder:
            return int(is_folder)
        else:
            r2 = try_file(link, kind_l)
            if not r2:
                return 11
            data, kind, stand, label = r2
            source = f"OneDrive-Datei-Link ({label.split(' ')[0]})"

    sha = hashlib.sha256(data).hexdigest()
    path = os.path.join(a.out, f"liste.{kind}")
    with open(path, "wb") as f:
        f.write(data)
    old = {}
    if os.path.isfile(a.state):
        try:
            old = json.load(open(a.state, encoding="utf-8"))
        except Exception:
            log("W40", "state.json ist unlesbar und wird als leer behandelt.")
    changed = old.get("sha256") != sha
    log("I40", f"Datei: {kind.upper()}, {fmtn(len(data))} Bytes, SHA-256 {sha[:12]}…")
    if changed:
        log("I41", f"GEÄNDERT gegenüber state.json (bisher {str(old.get('sha256') or 'leer')[:12]}). Die Liste wird neu gebaut.")
    else:
        log("I42", "UNVERÄNDERT (gleicher SHA-256 wie in state.json). Es wird nichts veröffentlicht.")
    set_output("file", path)
    set_output("kind", kind)
    set_output("sha256", sha)
    set_output("version", sha[:12])
    set_output("changed", "true" if changed else "false")
    set_output("stand", stand)
    set_output("source", source.replace("\n", " "))
    return 0


if __name__ == "__main__":
    sys.exit(main())
