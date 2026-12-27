#!/usr/bin/env python3
"""Tests für den Bereich Konzerte: Parser, Abruf, Workflow-Plan und Oberfläche.
Aufruf (aus dem Repository-Ordner, nach test_pipeline.py):
  python tests/test_konzerte.py --data-a /tmp/mltest/pdf --work /tmp/mlkonz --shots /tmp/mlkonz/shots
Optional: --csv <echte JUKEBOX_Konzerte.csv> (Standard: tests/konzerte_beispiel.csv, erfundene Daten), --chrome <Pfad>."""
import argparse, asyncio, collections, csv, datetime as dt, io, json, os, re, shutil, subprocess, sys, time

from playwright.async_api import async_playwright

import test_app as T
from test_app import HERE, REPO, RESULTS, check, pidx, pnorm
from test_pipeline import free_port, run

sys.path.insert(0, os.path.join(REPO, "tools"))
import build_konzerte as B  # noqa: E402

BUILD = os.path.join(REPO, "tools", "build_konzerte.py")
FETCH = os.path.join(REPO, "tools", "fetch_konzerte.py")
KOPF = "KonzertNr;Interpret;KonzertDatum;Konzertort;KonzertPreis;KonzertOpenAir;KonzertThomas;KonzertTina;KonzertBemerkung"


def jload(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def zeilen_csv(n, extra=()):
    return "\r\n".join([KOPF] + [f'"{k}";"Band {k}";"01.02.2000";"Köln, Halle";"10,00";"Nein";"Ja";"Nein";' for k in range(1, n + 1)] + list(extra)) + "\r\n"


# ------------------------------------------------------------------ 1. Parser
def test_parser(a, W):
    out = f"{W}/a"
    c, o = run([BUILD, "--csv", a.csv, "--stand", "2026-12-26", "--out", out])
    d = jload(f"{out}/konzerte.json"); v = jload(f"{out}/konzerte-version.json")
    # unabhängige Gegenprobe: Datensätze über das Muster "Nummer am Zeilenanfang" zählen
    raw = open(a.csv, encoding="utf-8-sig", newline="").read()
    n_ref = len(re.findall(r'^"\d+";"', raw, re.M))
    check("Parser: alle Konzerte gelesen (Mehrzeilen-Bemerkungen zählen nicht als eigene Zeilen)", c == 0 and len(d["rows"]) == n_ref == d["zeilen"],
          f"{len(d['rows'])} Konzerte, Gegenprobe {n_ref}, Textzeilen {raw.count(chr(10))}")
    check("Parser: Version und Stand in beiden Dateien gleich", v == {k: d[k] for k in ("version", "datenstand", "stand", "zeilen")} and d["stand"] == "26.12.2026", v)
    ref = list(csv.DictReader(io.StringIO(raw, newline=""), delimiter=";"))
    abw = [r["nr"] for r, x in zip(d["rows"], ref) if not (
        r["nr"] == x["KonzertNr"] and r["interpret"] == x["Interpret"] and r["ort"] == x["Konzertort"]
        and r["datum"] == "-".join(reversed(x["KonzertDatum"].split("."))) and f"{r['preis']:.2f}" == x["KonzertPreis"].replace(".", "").replace(",", ".")
        and [r["openair"], r["thomas"], r["tina"]] == [x[k] == "Ja" for k in ("KonzertOpenAir", "KonzertThomas", "KonzertTina")]
        and re.sub(r"\s+", " ", r["bemerkung"]) == re.sub(r"\s+", " ", x["KonzertBemerkung"]).strip())]
    check("Parser: jedes Feld jedes Konzerts stimmt mit der CSV überein", not abw, f"Abweichungen: {abw[:5]}")
    check("Parser: Zeilenumbrüche und Anführungszeichen in Bemerkungen erhalten",
          any("\n" in r["bemerkung"] for r in d["rows"]) and any('"' in r["bemerkung"] for r in d["rows"]) and not any("\r" in r["bemerkung"] for r in d["rows"]))
    check("Parser: Preise mit Komma, Tausenderpunkt, €, leer, Text", [B.parse_preis(x) for x in ("14,32", "1.078,84", "20 €", "", "0,00", "12.50", "frei")] == [14.32, 1078.84, 20, 0, 0, None, None])
    check("Parser: Datum mit Uhrzeit, Schalttag, unmögliches Datum", [B.parse_datum(x) for x in ("7.6.2026", "29.02.1992 00:00:00", "31.02.2000", "")] == ["2026-06-07", "1992-02-29", None, None])
    # Kodierungen
    vergleich = [{k: r[k] for k in r} for r in d["rows"]]
    for enc in ("utf-8", "cp1252"):
        p = f"{W}/enc_{enc}.csv"; open(p, "wb").write(raw.encode(enc))
        c, o = run([BUILD, "--csv", p, "--out", f"{W}/enc"])
        check(f"Parser: Kodierung {enc} ohne BOM erkannt", c == 0 and jload(f"{W}/enc/konzerte.json")["rows"] == vergleich)
    # Kaputte Eingaben: alte Liste bleibt unangetastet
    gut = open(f"{out}/konzerte.json", "rb").read()
    dup = zeilen_csv(30, ['"1";"X";"01.01.2001";"Y";"0,00";"Nein";"Nein";"Nein";'])
    halb = raw.encode("utf-8"); halb = halb[: halb.rfind(b'"', 0, len(halb) // 2)]
    for name, body, want in [("HTML statt CSV", b"<html>Anmelden</html>", 3), ("Spalte fehlt", zeilen_csv(30).replace("KonzertDatum", "Datum").encode(), 3),
                             ("fast leer (5 Konzerte)", zeilen_csv(5).encode(), 2), ("doppelte KonzertNr", dup.encode(), 2),
                             ("viele kaputte Daten", zeilen_csv(30).replace("01.02.2000", "99.99.9999").encode(), 2), ("abgeschnittene Datei", halb, None), ("leer", b"", 3)]:
        p = f"{W}/bad.csv"; open(p, "wb").write(body)
        c, o = run([BUILD, "--csv", p, "--out", out])
        check(f"Prüfung: {name} → Fehler, alte Konzertliste bleibt", (c != 0 if want is None else c == want) and open(f"{out}/konzerte.json", "rb").read() == gut and "Traceback" not in o,
              f"Exit {c}: {o.strip().splitlines()[-1]}")
    p = f"{W}/tipp.csv"; open(p, "w", encoding="utf-8", newline="").write(zeilen_csv(30, ['"31";"Tippfehler";"32.01.2001";"Köln";"0,00";"Nein";"Nein";"Nein";']))
    c, o = run([BUILD, "--csv", p, "--out", f"{W}/tipp"])
    r = jload(f"{W}/tipp/konzerte.json")["rows"][-1]
    check("Prüfung: ein einzelnes falsches Datum wirft das Konzert nicht raus (Datum unbekannt, Hinweis im Log)", c == 0 and r["interpret"] == "Tippfehler" and r["datum"] == "" and "Datensatz 31" in o)
    return d


# ------------------------------------------------------------------ 2. Abruf aus OneDrive (Mock) und Workflow-Plan
def test_abruf(a, W):
    port = free_port(); cfgp = f"{W}/mock.json"; link = f"http://127.0.0.1:{port}/s/GEHEIM-TOKEN-4711?e=abc"
    pdf = f"{W}/song.pdf"; open(pdf, "wb").write(b"%PDF-1.4" + b"0" * 120000 + b"%%EOF")
    songs = {"name": "Song-Liste.pdf", "file": pdf, "modified": "2026-12-15T10:00:00Z"}
    konz = {"name": "JUKEBOX_Konzerte.csv", "file": a.csv, "modified": "2026-12-26T16:42:26Z"}
    alt = {"name": "Konzertliste (nach Datum).pdf", "file": pdf, "modified": "2026-12-27T10:00:00Z"}
    def cfg(folder, **k):
        json.dump(dict({"pdf": pdf, "badger": "ok", "pc_folder": True, "classic_401": True, "v1": "login", "v3": "404", "folder": folder}, **k), open(cfgp, "w"))
    cfg([songs, konz, alt])
    srv = subprocess.Popen([sys.executable, os.path.join(HERE, "mock_onedrive.py"), str(port), cfgp]); time.sleep(0.8)
    def fetch(script=FETCH, state=None, **extra):
        gh = f"{W}/gh_out.txt"; open(gh, "w").close()
        env = {"ONEDRIVE_PDF_URL": link, "ONEDRIVE_KONZERTE_URL": "", "KONZERTE_DATEI": "", "ONEDRIVE_API_BASE": f"http://127.0.0.1:{port}/v1.0",
               "ONEDRIVE_BADGER_TOKEN_URL": f"http://127.0.0.1:{port}/badger/token", "ONEDRIVE_PERSONAL_CONTENT_BASE": f"http://127.0.0.1:{port}/pc/_api/v2.0",
               "FETCH_RETRY_PAUSE": "0.05", "GITHUB_OUTPUT": gh, "GITHUB_ACTIONS": "true"}
        env.update(extra)
        c, o = run([script, "--out", f"{W}/dl", "--state", state or f"{W}/keine.json", "--manual-dir", f"{W}/kein"], env=env)
        assert "GEHEIM-TOKEN" not in o, "Link im Log!"
        return c, o, dict(l.split("=", 1) for l in open(gh, encoding="utf-8").read().splitlines())
    try:
        c, o, x = fetch()
        check("Abruf: derselbe Ordner-Link liefert die Konzert-CSV (nur JUKEBOX_Konzerte.csv zählt)", c == 0 and x["changed"] == "true" and x["stand"] == "2026-12-26"
              and open(x["file"], "rb").read() == open(a.csv, "rb").read(), x)
        st = f"{W}/state_k.json"; json.dump({"sha256": x["sha256"]}, open(st, "w"))
        c, o, y = fetch(state=st)
        check("Abruf: gleiche CSV noch einmal → unverändert", c == 0 and y["changed"] == "false" and y["file"], y)
        neu = f"{W}/neu.csv"; shutil.copy(a.csv, neu)
        with open(neu, "a", encoding="utf-8", newline="") as f:
            f.write('"9999";"Neuling,Nora";"01.12.2026";"Köln, Gloria";"30,00";"Nein";"Nein";"Ja";"Neu dabei"\r\n')
        cfg([songs, dict(konz, file=neu)])
        c, o, z = fetch(state=st)
        cb, _ = run([BUILD, "--csv", z["file"], "--stand", "2027-01-15", "--out", f"{W}/b"])
        A, Bn = jload(f"{W}/a/konzerte.json"), jload(f"{W}/b/konzerte.json")
        check("Neu-Erkennung: ein Konzert mehr → geändert, neue Version, 1 Zeile mehr", z["changed"] == "true" and cb == 0 and Bn["version"] != A["version"] and Bn["zeilen"] == A["zeilen"] + 1)
        c, o, s = fetch(script=os.path.join(REPO, "tools", "fetch_pdf.py"))
        check("Songliste: wählt im selben Ordner weiter nur Song-Liste.pdf", c == 0 and "Gewählt: Song-Liste.pdf" in o and s["kind"] == "pdf")
        cfg([songs])
        c, o, x = fetch()
        check("CSV fehlt im Ordner → Warnung [W91], Exit 0, Songliste läuft weiter", c == 0 and x == {"file": "", "changed": "false"} and "[W91]" in o and "::warning" in o and "::error" not in o)
        html = f"{W}/x.html"; open(html, "w").write("<html>kaputt</html>")
        cfg([dict(konz, file=html)])
        c, o, x = fetch()
        check("CSV-Download liefert Müll → Warnung [W92], Exit 0", c == 0 and x["changed"] == "false" and "[W92]" in o)
        c, o, x = fetch(ONEDRIVE_PDF_URL="kaputt", ONEDRIVE_KONZERTE_URL="")
        check("Kein gültiger Link → Warnung [W90], Exit 0", c == 0 and "[W90]" in o)
        cfg([konz])
        c, o, x = fetch(ONEDRIVE_PDF_URL="kaputt", ONEDRIVE_KONZERTE_URL=link)
        check("Zweites Secret ONEDRIVE_KONZERTE_URL hat Vorrang", c == 0 and x["changed"] == "true")
    finally:
        srv.terminate()

    import yaml
    steps = yaml.safe_load(open(os.path.join(REPO, ".github/workflows/update.yml"), encoding="utf-8"))["jobs"]["aktualisieren"]["steps"]
    by = {s.get("id"): s for s in steps}
    def plan(changed="false", kchanged="false", kfile="x.csv", check_only="false", force="false", klive="k1", kda=True, live="v1"):
        pd = f"{W}/plan"; shutil.rmtree(pd, ignore_errors=True); os.makedirs(pd + "/site")
        open(pd + "/site/data.json", "w").write("{}"); open(pd + "/site/version.json", "w").write('{"version":"v1"}')
        if kda:
            open(pd + "/site/konzerte.json", "w").write("{}"); open(pd + "/site/konzerte-version.json", "w").write('{"version":"k1"}')
        env = dict(os.environ, CHANGED=changed, KCHANGED=kchanged, KFILE=kfile, FORCE=force, CHECK=check_only, EVENT="schedule", LIVE=live, KLIVE=klive, GITHUB_OUTPUT=pd + "/out")
        subprocess.run(["bash", "-e", "-c", by["plan"]["run"]], env=env, cwd=pd, check=True, capture_output=True)
        o = dict(l.split("=", 1) for l in open(pd + "/out").read().split())
        return "".join(k for k, n in (("S", "build"), ("K", "kbuild"), ("D", "deploy"), ("N", "neu"), ("s", "neu_songs"), ("k", "neu_konzerte")) if o[n] == "true")
    faelle = [("nichts neu", {}, ""), ("nur Konzerte neu", dict(kchanged="true"), "KDNk"), ("nur Songs neu", dict(changed="true"), "SDNs"),
              ("beide neu", dict(changed="true", kchanged="true"), "SKDNsk"), ("nur prüfen, Konzerte neu", dict(kchanged="true", check_only="true"), "Nk"), ("nur prüfen, beide neu", dict(changed="true", kchanged="true", check_only="true"), "Nsk"),
              ("noch nie gebaut", dict(kda=False, klive="fehlt"), "KD"), ("CSV fehlt, noch nie gebaut", dict(kda=False, kfile="", klive="fehlt"), ""),
              ("neu bauen", dict(force="true"), "SKD"), ("Seite zeigt alte Konzertliste", dict(klive="alt"), "DNk"), ("Seite zeigt alte Songliste", dict(live="alt"), "DNs"), ("Seite nicht lesbar", dict(klive="", live=""), "")]
    got = [(n, plan(**k), w) for n, k, w in faelle]
    check("Workflow-Plan: 12 Fälle (S/K bauen, D veröffentlichen, N neu, s/k welche Liste neu ist)", all(g == w for _, g, w in got), [(n, g) for n, g, _ in got])
    letzter = steps[-1]
    check("Workflow: fehlerhafte Konzertliste hält die Songliste nicht auf, Lauf wird erst am Ende rot", by["kbuild"].get("continue-on-error") is True and by["kfetch"].get("continue-on-error") is True
          and letzter["if"] == "steps.kbuild.outcome == 'failure'" and "exit 1" in letzter["run"])
    # Speicher-Schritt wirklich ausführen (ohne git)
    sp = next(s for s in steps if (s.get("name") or "").startswith("state.json"))["run"]
    py = re.search(r"python - <<'PY'\n(.*?)\nPY\n", sp, re.S).group(1)
    sd = f"{W}/save"; shutil.rmtree(sd, ignore_errors=True); os.makedirs(sd + "/site"); shutil.copy(f"{W}/a/konzerte-version.json", sd + "/site/")
    subprocess.run([sys.executable, "-c", py], cwd=sd, check=True, env=dict(os.environ, BUILD="false", KBUILD="success", KSHA="abc", KSOURCE="q"), capture_output=True)
    check("Workflow: Konzerte haben eine eigene state_konzerte.json, state.json bleibt unberührt", jload(sd + "/state_konzerte.json")["sha256"] == "abc" and not os.path.exists(sd + "/state.json"))


# ------------------------------------------------------------------ 3. Oberfläche
def anzeige(s):
    """unabhängige Referenz für die Namensanzeige"""
    if s.count(",") != 1 or ", " in s:
        return s
    n, v = s.split(",")
    for t in (" & ", " und ", " and "):
        if t in v:
            return v.replace(t, f" {n}{t}", 1)
    return f"{v} {n}"


def ort_teile(ort):
    """unabhängige Referenz: Stadt und Konzertort (Venue)"""
    s, _, v = (t.strip() for t in ort.partition(","))
    if s == "Landschaftspark Duisburg Nord": s, v = "Duisburg", "Landschaftspark Nord, " + v
    if s == "Paderborn-Schloß Neuhaus": s, v = "Paderborn", "Schloß Neuhaus, " + v
    return s, v


def ref_suche(rows, artist="", place="", stadt="", note="", von="", bis="", pvon=None, pbis=None, **ja):
    def hit(q, *texte):
        return all(any(w in pidx(t) for t in texte) for w in pnorm(q).split())
    return [r for r in rows if hit(artist, r["interpret"], anzeige(r["interpret"])) and hit(place, r["ort"]) and hit(stadt, ort_teile(r["ort"])[0]) and hit(note, r["bemerkung"])
            and (not von or r["datum"] >= von) and (not bis or r["datum"] <= bis) and (pvon is None or r["preis"] >= pvon) and (pbis is None or r["preis"] <= pbis)
            and all(r[k] == w for k, w in ja.items())]


async def test_ui(a, W, D):
    rows = D["rows"]; shots = a.shots; os.makedirs(shots, exist_ok=True)
    root = f"{W}/www"; shutil.rmtree(root, ignore_errors=True)
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "prepare_site.py"), os.path.join(REPO, "site"), root, "test"], check=True, capture_output=True)
    os.makedirs(f"{root}/_versions/A")
    for f in ("data.json", "version.json"):
        shutil.copy(os.path.join(a.data_a, f), f"{root}/_versions/A/{f}")
    def stelle(ver):   # welche Konzertliste die Seite ausliefert
        for f in ("konzerte.json", "konzerte-version.json"):
            if ver: shutil.copy(f"{W}/{ver}/{f}", f"{root}/{f}")
            elif os.path.exists(f"{root}/{f}"): os.remove(f"{root}/{f}")
    stelle("a"); T.State.current = "A"
    httpd, port = T.serve(root); url = f"http://127.0.0.1:{port}/"
    async with async_playwright() as p:
        launch = {"args": ["--no-sandbox"]}
        if a.chrome: launch["executable_path"] = a.chrome
        br = await p.chromium.launch(**launch)
        errors = []
        async def ctx_(scheme="light", w=390, h=844):
            return await br.new_context(viewport={"width": w, "height": h}, device_scale_factor=2, user_agent=T.UA, is_mobile=True, has_touch=True, color_scheme=scheme, locale="de-DE")
        async def page(c, konzerte=True):
            pg = await c.new_page()
            pg.on("pageerror", lambda e: errors.append(str(e))); pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            await pg.goto(url); await pg.wait_for_function("window.__ready && window.__updateChecked && window.__kChecked")
            if konzerte: await pg.click('.seg-area [data-area="konzerte"]')
            return pg
        async def shot(pg, name): await pg.wait_for_timeout(150); await pg.screenshot(path=f"{shots}/{name}.png")
        ids = "() => [...document.querySelectorAll('#k-list .row')].map(r => window.__ml.K.data.rows[+r.dataset.i].nr)"
        async def treffer(pg): await pg.wait_for_timeout(130); return await pg.evaluate(ids)
        nrs = lambda l: [r["nr"] for r in l]
        async def tri(pg, k, v): await pg.click(f'[data-ktri="{k}"] button[data-value="{v}"]')
        async def datum(pg, id_, v): await pg.fill(id_, v); await pg.dispatch_event(id_, "change")
        async def reset(pg):
            if await pg.is_visible("#k-reset"): await pg.click("#k-reset")

        ab_ref = collections.defaultdict(list)
        for i, r in enumerate(rows): ab_ref[(r["datum"], r["ort"])].append(i)
        mehr = max(ab_ref.values(), key=len)
        um = next(r["interpret"] for r in rows if re.search("[äöü]", r["interpret"]))

        async def bedienung():
            c = await ctx_(); pg = await page(c)
            sichtbar = [await pg.is_visible(s) for s in ("#k-artist", "#k-list", "#q", "#list", ".seg-view")]
            check("Umschalter Songs | Konzerte: zeigt nur den gewählten Bereich", sichtbar == [True, True, False, False, False], sichtbar)
            pos = "(id) => { const r = document.getElementById(id).getBoundingClientRect(); return Math.round(r.%s); }"
            ks = [await pg.evaluate("Math.round(document.querySelector('#k-stand').parentElement.getBoundingClientRect().top)"), await pg.evaluate("getComputedStyle(document.querySelector('#k-stand')).fontSize")]
            await pg.click('.seg-area [data-area="songs"]')
            so = [await pg.evaluate(pos % "top", "stand"), await pg.evaluate("getComputedStyle(document.querySelector('#stand')).fontSize")]
            unter = await pg.evaluate("document.querySelector('.seg-view').getBoundingClientRect().top >= document.querySelector('#stand').getBoundingClientRect().bottom")
            await pg.click('.seg-area [data-area="konzerte"]')
            check("„Liste vom …“ steht bei Songs und Konzerten an derselben Stelle, über „Alle Songs | Interpreten“", ks == so and unter, [ks, so])
            check("Kopf: Stand und Anzahl der Konzertliste", (await pg.text_content("#k-stand")) == f"Liste vom 26.12.2026 · {len(rows)} Konzerte", await pg.text_content("#k-stand"))
            g = await treffer(pg); dat = {r["nr"]: r["datum"] for r in rows}
            check("Standard: alle Konzerte, neueste zuerst", len(g) == len(rows) and [dat[x] for x in g] == sorted(dat.values(), reverse=True))
            bad = await pg.evaluate("(l) => l.filter(([s, w]) => window.__ml.K.displayName(s) !== w).map(([s, w]) => [s, window.__ml.K.displayName(s), w])", [[r["interpret"], anzeige(r["interpret"])] for r in rows])
            check("Namen: „Nachname,Vorname“ wird zu „Vorname Nachname“ (auch mit „& Band“)", not bad and await pg.evaluate("window.__ml.K.displayName('Grau,TJ & Kapelle')") == "TJ Grau & Kapelle", bad[:3])
            # Freitext: jeder Interpret in beiden Reihenfolgen, jeder Ort
            fehl = []
            for n in sorted({r["interpret"] for r in rows}):
                for q in {n.replace(",", " "), anzeige(n), anzeige(n).lower()[1:-1]}:
                    got = await pg.evaluate("(q) => { const K = window.__ml.K; K.S.artist = q; K.refresh(true); return (%s)(); }" % ids, q)
                    if set(got) != set(nrs(ref_suche(rows, artist=q))) or not got: fehl.append(q)
            await reset(pg)
            for n in sorted({r["ort"] for r in rows}):
                for q in {n, n.split(",")[-1]}:
                    got = await pg.evaluate("(q) => { const K = window.__ml.K; K.S.place = q; K.refresh(true); return (%s)(); }" % ids, q)
                    if set(got) != set(nrs(ref_suche(rows, place=q))) or not got: fehl.append(q)
            await reset(pg)
            check("Suche: jeder Interpret (Vor-/Nachname in beiden Reihenfolgen, Wortteile) und jeder Ort wie in der Python-Referenz", not fehl, fehl[:5])
            orte = sorted({r["ort"] for r in rows} | {"Landschaftspark Duisburg Nord, Kraftzentrale", "Paderborn-Schloß Neuhaus, Stadion", "Ahlen", "Esch-sur-Alzette (Luxemburg), Rockhal", "A, B, C"})
            got = await pg.evaluate("l => l.map(o => window.__ml.K.splitOrt(o))", orte); bad = [(o, g) for o, g in zip(orte, got) if tuple(g) != ort_teile(o)]
            check("Stadt und Konzertort: Trennung am ersten Komma, ohne Komma nur Stadt, Korrekturliste greift", not bad, bad[:3])
            fehl = []; staedte = sorted({ort_teile(r["ort"])[0] for r in rows})
            for s in staedte:
                got = await pg.evaluate("(q) => { const K = window.__ml.K; K.S.city = q; K.refresh(true); return (%s)(); }" % ids, s)
                if set(got) != set(nrs(ref_suche(rows, stadt=s))) or not got: fehl.append(s)
            await reset(pg)
            check(f"Filter Stadt: jede der {len(staedte)} Städte wie in der Python-Referenz", not fehl, fehl[:5])
            await pg.fill("#k-city", "boc"); await pg.wait_for_timeout(150); vs = await pg.eval_on_selector_all("#k-city-sugg button", "e => e.map(x => x.textContent)")
            await pg.click("#k-city-sugg button >> nth=0"); g = await treffer(pg); await pg.fill("#k-place", "e"); await pg.wait_for_timeout(150)
            vo = await pg.eval_on_selector_all("#k-place-sugg button", "e => e.map(x => x.textContent)"); await pg.fill("#k-place", "zeche"); g2 = await treffer(pg); await pg.press("#k-place", "Enter")
            check("Stadt „Bochum“ per Vorschlag; „Konzertort“ schlägt dann nur Orte von dort vor; beides zusammen filtert", vs == ["Bochum"] and set(g) == set(nrs(ref_suche(rows, stadt="bochum"))) and vo and all(v.startswith("Bochum") for v in vo)
                  and g2 and set(g2) == set(nrs(ref_suche(rows, stadt="bochum", place="zeche"))) and len(g2) < len(g), [vs, vo, len(g), len(g2)])
            await reset(pg); check("Reset leert auch die Stadt", await pg.input_value("#k-city") == "")
            txt = await pg.evaluate("() => [...document.querySelectorAll('#k-list .row')].map(r => [+r.dataset.i, r.querySelector('.sub').textContent])")
            ab = [t for t in txt if t[1] != " · ".join(x for x in ort_teile(rows[t[0]]["ort"]) if x)]; check("Trefferliste zeigt „Stadt · Konzertort“ in jeder Zeile", not ab, ab[:3])
            q1 = pnorm(um); q2 = pnorm(um.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue"))
            await pg.fill("#k-artist", q1); g1 = await treffer(pg); await pg.fill("#k-artist", q2); g2 = await treffer(pg)
            check("Suche: Umlaute egal (ö = o = oe)", g1 == g2 and g1, f"{q1} / {q2}: {len(g1)}")
            await reset(pg)
            # Vorschläge
            await pg.fill("#k-artist", pnorm(um)[:3]); await pg.wait_for_timeout(150)
            vs = await pg.eval_on_selector_all("#k-artist-sugg button", "e => e.map(x => x.textContent)")
            await pg.click("#k-artist-sugg button >> nth=0"); g = await treffer(pg)
            check("Vorschläge unter dem Feld: höchstens 5, Antippen übernimmt und schließt", 0 < len(vs) <= 5 and await pg.input_value("#k-artist") == vs[0] and set(g) == set(nrs(ref_suche(rows, artist=vs[0])))
                  and not await pg.is_visible("#k-artist-sugg"), vs)
            await reset(pg)
            # Filter einzeln und kombiniert
            await pg.click("#k-filterbtn")
            ds = sorted(dat.values())
            vor = [await pg.input_value("#k-from"), await pg.input_value("#k-to")]
            check("Datum von/bis ist mit dem frühesten und spätesten Konzert vorbelegt, ohne als Filter zu zählen", vor == [ds[0], ds[-1]] and (await pg.text_content("#k-fcount")) == "" and not await pg.is_visible("#k-reset"), vor)
            von, bis = ds[len(ds) // 4], ds[len(ds) // 2]
            await datum(pg, "#k-from", von); g1 = await treffer(pg); await datum(pg, "#k-to", bis); g2 = await treffer(pg)
            check("Filter Datum von / von–bis (Grenzen eingeschlossen)", set(g1) == set(nrs(ref_suche(rows, von=von))) and set(g2) == set(nrs(ref_suche(rows, von=von, bis=bis))) and 0 < len(g2) < len(g1), f"{len(g1)}, {len(g2)}")
            await reset(pg)
            await pg.fill("#k-pfrom", "0"); g0 = await treffer(pg); await pg.fill("#k-pfrom", "20"); g1 = await treffer(pg); await pg.fill("#k-pto", "42,05"); g2 = await treffer(pg)
            check("Filter Ticketpreis: ab 0 zeigt alle, ab 20, 20 bis 42,05", len(g0) == len(rows) and set(g1) == set(nrs(ref_suche(rows, pvon=20))) and set(g2) == set(nrs(ref_suche(rows, pvon=20, pbis=42.05))), f"{len(g0)}, {len(g1)}, {len(g2)}")
            await reset(pg)
            ok, det = True, []
            for k in ("openair", "thomas", "tina"):
                n = {}
                for v in ("ja", "nein", ""):
                    await tri(pg, k, v); g = await treffer(pg); n[v] = len(g)
                    ok &= set(g) == set(nrs(ref_suche(rows, **({k: v == "ja"} if v else {}))))
                ok &= n["ja"] + n["nein"] == n[""] == len(rows) and n["ja"] > 0; det.append((k, n))
            check("Filter Open Air / mit Thomas / mit Tina: ja, nein, egal", ok, det)
            for q in ("vorband", "festival"):
                await pg.fill("#k-note", q); g = await treffer(pg)
                check(f"Filter Bemerkung: „{q}“, Fundstelle steht in der Liste", set(g) == set(nrs(ref_suche(rows, note=q))) and g and await pg.locator("#k-list .ksnip mark").count() >= len(g), len(g))
            await pg.fill("#k-note", ""); await pg.fill("#k-place", "köln"); await tri(pg, "tina", "ja"); await pg.fill("#k-pfrom", "20"); g = await treffer(pg)
            check("Kombination Ort + mit Tina + Preis", set(g) == set(nrs(ref_suche(rows, place="köln", tina=True, pvon=20))) and g and (await pg.text_content("#k-fcount")) == "(2)" and (await pg.text_content("#k-count")) == f"{len(g)} Treffer", len(g))
            await pg.click("#k-reset"); g = await treffer(pg)
            check("Reset: alles wieder da, Knopf weg", len(g) == len(rows) and not await pg.is_visible("#k-reset") and await pg.input_value("#k-place") == "")
            await pg.fill("#k-pfrom", "50"); await pg.fill("#k-pto", "10"); await treffer(pg)
            check("Leeres Ergebnis mit Hinweis auf vertauschtes von/bis", "„von“ ist größer als „bis“" in await pg.text_content("#k-empty") and await pg.is_visible("#k-empty"))
            await reset(pg)
            # Sortierung
            key = {"interpret": lambda r: pnorm(re.sub(r"^The ", "", r["interpret"]).replace(",", " ")), "ort": lambda r: pnorm(ort_teile(r["ort"])[1] or r["ort"]), "stadt": lambda r: pnorm(ort_teile(r["ort"])[0])}
            by = {r["nr"]: r for r in rows}; ok = True; lbl = []
            wert = {"interpret": lambda r: r["interpret"], "ort": lambda r: r["ort"], "stadt": lambda r: ort_teile(r["ort"])[0]}
            for s in ("interpret", "ort", "stadt"):
                await pg.click(f'#k-sort button[data-value="{s}"]'); up = [by[x] for x in await treffer(pg)]
                lbl.append(await pg.eval_on_selector_all("#k-dir button", "e => e.map(x => x.textContent + x.getAttribute('aria-pressed'))"))
                await pg.click('#k-dir button[data-value="ab"]'); dn = [by[x] for x in await treffer(pg)]
                # Reihenfolge prüfen: Anfangsbuchstaben auf-/absteigend, gleiche Werte zusammen, darin neueste zuerst
                f = lambda l: [key[s](r)[:1] for r in l]
                gruppen = [k for k, _ in __import__("itertools").groupby(wert[s](r) for r in up)]
                ok &= f(up) == sorted(f(up)) and f(dn) == sorted(f(dn), reverse=True) and len(gruppen) == len(set(gruppen))
                ok &= all(x["datum"] >= y["datum"] for x, y in zip(up, up[1:]) if wert[s](x) == wert[s](y))
            await pg.click('#k-sort button[data-value="datum"]'); await pg.click('#k-dir button[data-value="auf"]'); g = await treffer(pg)
            check("Sortierung Interpret (Nachname, ohne „The“), Ort, Stadt, Datum, jeweils auf und ab", ok and [dat[x] for x in g] == ds, lbl)
            await reset(pg)
            # Preisanzeige
            txt = await pg.evaluate("() => [...document.querySelectorAll('#k-list .row')].map(r => [+r.dataset.i, r.querySelector('.kprice').textContent, r.querySelector('.kright').firstChild.textContent, [...r.querySelectorAll('.tag')].map(t => t.textContent).join()])")
            def soll(r):
                pr = "–" if not r["preis"] else f"{r['preis']:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".") + " €"
                return [pr, dt.date.fromisoformat(r["datum"]).strftime("%d.%m.%Y"), ",".join(n for k, n in (("openair", "Open Air"), ("thomas", "Thomas"), ("tina", "Tina")) if r[k])]
            ab = [t for t in txt if [t[1].replace("\u00a0", " "), t[2], t[3]] != soll(rows[t[0]])]
            check("Trefferliste: Datum, Preis (0,00 als „–“) und Marken stimmen in jeder Zeile", not ab, ab[:3])
            # Am selben Abend
            fehl = []
            for i, r in enumerate(rows):
                got = await pg.evaluate("""(i) => { document.querySelector(`#k-list [data-i="${i}"]`).click(); const o = {}; let l = '';
                    for (const e of document.querySelector('#k-d-body').children) { if (e.className === 'd-label') l = e.textContent; else if (e.className === 'klinks') o[l] = [...e.children].map(b => +b.dataset.i); else if (e.className === 'knote') o.note = e.textContent; }
                    window.__ml.K.closeDetail(); return o; }""", i)
                abend = [x for x in ab_ref[(r["datum"], r["ort"])] if x != i]; weitere = [x for x, y in enumerate(rows) if y["interpret"] == r["interpret"] and x != i]
                if sorted(got.get("Am selben Abend", [])) != abend or sorted(got.get("Weitere Konzerte dieses Interpreten", [])) != weitere or got.get("note", "") != r["bemerkung"]: fehl.append(r["nr"])
            check("Detailkarte jedes Konzerts: „Am selben Abend“, „Weitere Konzerte“ und volle Bemerkung stimmen", not fehl and len(mehr) > 1, f"Fehler: {fehl[:5]}; größter Abend: {len(mehr)} Acts")
            await pg.click(f'#k-list [data-i="{mehr[0]}"]'); n0 = await pg.text_content("#k-d-name"); b0 = await pg.is_visible("#k-d-back")
            await pg.click("#k-d-body .klinks button >> nth=0"); n1 = await pg.text_content("#k-d-name"); b1 = await pg.is_visible("#k-d-back")
            await pg.click("#k-d-back"); n2 = await pg.text_content("#k-d-name"); await pg.click("#k-d-close")
            check("Detailkarte: Act vom selben Abend antippen, „Zurück“ führt zum vorigen Konzert", n0 == n2 != n1 and [b0, b1] == [False, True] and not await pg.is_visible("#k-detail"), [n0, n1, n2])
            # Zustand
            await pg.click("#k-filterbtn"); await pg.fill("#k-place", "bochum"); g = await treffer(pg)
            await pg.click('.seg-area [data-area="songs"]'); await pg.wait_for_timeout(150)
            song_ok = await pg.is_visible("#list .row >> nth=0") and "5.700" in await pg.text_content("#count")
            await pg.fill("#q", "hornsby"); await pg.wait_for_timeout(200); sc = await pg.text_content("#count")
            await pg.click('.seg-area [data-area="konzerte"]'); g2 = await treffer(pg)
            await pg.reload(); await pg.wait_for_function("window.__ready && window.__kChecked"); g3 = await treffer(pg)
            await pg.click('.seg-area [data-area="songs"]'); await pg.wait_for_timeout(200)
            check("Wechsel und Neustart: letzter Bereich gemerkt, beide Suchen bleiben erhalten, Songliste funktioniert", song_ok and g == g2 == g3 and g and await pg.input_value("#q") == "hornsby" and await pg.text_content("#count") == sc)
            # Hilfe und Einstellungen
            await pg.click("#helpbtn"); h1 = [await pg.is_visible("#help"), await pg.is_visible("#khelp")]; await pg.click("#help-close")
            await pg.click('.seg-area [data-area="konzerte"]'); await pg.click("#helpbtn"); h2 = [await pg.is_visible("#help"), await pg.is_visible("#khelp")]
            await shot(pg, "k06_hilfe"); await pg.click("#khelp-more"); h3 = [await pg.is_visible("#help"), await pg.is_visible("#khelp")]; await pg.click("#help-close")
            check("Hilfe: eigener Hilfetext im Bereich Konzerte, Weg zur allgemeinen Hilfe", [h1, h2, h3] == [[True, False], [False, True], [True, False]] and not await pg.is_visible("#help"))
            await reset(pg); await pg.click("#setbtn"); await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = true)")
            info = [await pg.text_content("#i-kstand"), await pg.text_content("#i-kcount")]
            await pg.click('[data-setting="density"] button[data-value="kompakt"]'); await pg.click("#set-close"); await pg.wait_for_timeout(100)
            komp = await pg.locator("#k-list .row.compact").count(); await shot(pg, "k07_kompakt")
            check("Einstellungen: Stand und Anzahl der Konzerte; Kompaktanzeige gilt auch hier", info == ["26.12.2026", str(len(rows))] and komp == len(rows), info)
            await c.close()

            # Neue Liste, Offline, erste Installation
            c = await ctx_(); pg = await page(c)
            await pg.evaluate("navigator.serviceWorker.ready"); await pg.reload(); await pg.wait_for_function("window.__ready && window.__kChecked")
            await c.set_offline(True); await pg.reload(); await pg.wait_for_function("window.__ready === true"); await pg.fill("#k-artist", pnorm(um)); g = await treffer(pg)
            check("Offline: Konzerte nach Neuladen ohne Netz durchsuchbar", set(g) == set(nrs(ref_suche(rows, artist=pnorm(um)))) and g and str(len(rows)) in await pg.text_content("#k-stand"))
            await c.set_offline(False); await pg.fill("#k-artist", ""); stelle("b")
            await pg.click("#setbtn"); await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = true)")
            await pg.click("#set-check"); await pg.wait_for_function("document.querySelector('#set-status').textContent.includes('geladen')")
            st = await pg.text_content("#set-status"); toast = await pg.text_content("#toast"); caches = [k for k in await pg.evaluate("caches.keys()") if "konzerte" in k]; await pg.click("#set-close")
            await pg.fill("#k-artist", "nora neuling"); g = await treffer(pg)
            check("Neue Konzertliste: nur sie wird gemeldet und geladen, neues Konzert ist findbar, alter Speicher gelöscht",
                  st == f"Neue Konzertliste geladen · Stand 15.01.2027 · {len(rows) + 1} Konzerte" and toast == "Neue Konzertliste geladen · Stand 15.01.2027" and g == ["9999"] and len(caches) == 1, f"{st} | {caches}")
            await c.close()

            # Knöpfe mit GitHub-Verbindung: nur die Konzertliste ist neu
            stelle("a"); ghd, ghp = T.serve_gh(); T.GH.onedrive_new = True; T.GH.after_build = "A"
            c = await ctx_("dark"); pg = await page(c)
            await pg.evaluate(f"() => {{ localStorage.setItem('musikliste-github-api', 'http://127.0.0.1:{ghp}'); localStorage.setItem('musikliste-github-poll', '40'); localStorage.setItem('musikliste-github', JSON.stringify({{repo: 'db/musikliste', token: 'gut'}})); }}")
            await pg.click("#setbtn"); await pg.evaluate("document.querySelector('#set-check').closest('details').open = true")
            fertig = "!document.querySelector('#set-status').textContent.endsWith('…') && !document.querySelector('#set-check').disabled"
            async def pruefen(welche, neu=True, fehlt=False):
                T.GH.welche, T.GH.onedrive_new, T.GH.konz_fehlt = welche, neu, fehlt
                await pg.click("#set-check"); await pg.wait_for_function(fertig)
                return [await pg.text_content("#set-status"), await pg.text_content("#set-reload-hint"), await pg.is_enabled("#set-reload")]
            tipp = " Tippe auf „Neue Listen holen“."; stand = await pg.evaluate("[document.querySelector('#i-stand').textContent, document.querySelector('#i-kstand').textContent]")
            m = {w: await pruefen(w) for w in ("SK", "S", "", "K")}
            await pg.wait_for_timeout(50); await pg.locator("#set-status").scroll_into_view_if_needed(); await shot(pg, "k09_konzertliste_neu")
            beide = "eine neue Songliste und eine neue Konzertliste"
            check("Prüfen sagt, welche Liste neu ist: beide, Songliste, Konzertliste (alte Workflow-Datei: „eine neue Liste“)",
                  m["SK"] == [f"In OneDrive liegen {beide}.{tipp}", f"Bereit zum Holen: {beide}.", True]
                  and m["S"] == [f"In OneDrive liegt eine neue Songliste.{tipp}", "Bereit zum Holen: eine neue Songliste.", True]
                  and m["K"] == [f"In OneDrive liegt eine neue Konzertliste.{tipp}", "Bereit zum Holen: eine neue Konzertliste.", True]
                  and m[""][0] == f"In OneDrive liegt eine neue Liste.{tipp}", m)
            n1, n2 = await pruefen("", neu=False), await pruefen("", neu=False, fehlt=True)
            check("Prüfen: nichts neu nennt beide Stände; nicht lesbare Konzertliste wird gesagt",
                  n1[0] == f"Beide Listen sind aktuell (Songs: Stand {stand[0]}, Konzerte: Stand {stand[1]}). In OneDrive liegt nichts Neueres." and not n1[2]
                  and n2[0] == f"Die Songliste ist aktuell (Stand {stand[0]}). Die Konzertliste ließ sich in OneDrive nicht lesen.", [n1, n2])
            T.GH.welche, T.GH.onedrive_new, T.GH.konz_fehlt = "K", True, False
            await pg.click("#set-check"); await pg.wait_for_function(fertig); s1 = await pg.text_content("#set-status")
            asyncio.get_running_loop().call_later(1.0, stelle, "b")   # Seite liefert die neue Liste erst kurz nach dem Lauf aus
            await pg.click("#set-reload"); await pg.wait_for_function(fertig, timeout=20000); s2 = await pg.text_content("#set-status")
            check("„Neue Listen holen“: wartet auch dann richtig, wenn nur die Konzertliste neu ist", s1.startswith("In OneDrive liegt eine neue Konzertliste") and s2 == f"Neue Konzertliste geladen · Stand 15.01.2027 · {len(rows) + 1} Konzerte", f"{s1} | {s2}")
            T.GH.onedrive_new = False; ghd.shutdown(); await c.close()

            n_err = len(errors); stelle(None); c = await ctx_(); pg = await page(c)
            leer = await pg.text_content("#k-empty"); await pg.click('.seg-area [data-area="songs"]'); await pg.wait_for_timeout(100)
            check("Konzertliste noch nicht veröffentlicht: klarer Hinweis, Songs laufen normal", leer == "Die Konzertliste ist noch nicht veröffentlicht." and await pg.is_visible("#list .row >> nth=0"), leer)
            errors[n_err:] = [e for e in errors[n_err:] if "404" not in e]; await c.close(); stelle("a")

            # Schrift im Text: Bemerkung darf kein HTML ausführen
            x = jload(f"{W}/a/konzerte.json"); x["version"] = "boese"; x["rows"][0].update(interpret="<img src=x onerror=window.__xss=1>", bemerkung="<b>x</b>", ort="<i>o</i>")
            json.dump(x, open(f"{root}/konzerte.json", "w")); json.dump({"version": "boese"}, open(f"{root}/konzerte-version.json", "w"))
            c = await ctx_(); pg = await page(c); await pg.click('#k-list [data-i="0"]'); await pg.wait_for_timeout(100)
            check("Text aus der CSV wird nie als HTML ausgeführt", await pg.evaluate("window.__xss === undefined && !document.querySelector('#k-list img, #k-list i, #k-d-body i')")); await c.close(); stelle("a")

        async def layout():
            # Screenshots und Layout
            lang = max(range(len(rows)), key=lambda i: len(rows[i]["bemerkung"]))
            for scheme, sfx in (("light", "hell"), ("dark", "dunkel")):
                c = await ctx_(scheme); pg = await page(c); await shot(pg, f"k01_liste_{sfx}")
                await pg.click(f'#k-list [data-i="{mehr[0]}"]'); await shot(pg, f"k04_detail_abend_{sfx}"); await pg.click("#k-d-close")
                await pg.click(f'#k-list [data-i="{lang}"]'); await shot(pg, f"k05_detail_bemerkung_{sfx}"); await pg.click("#k-d-close")
                await pg.click("#k-place"); await pg.keyboard.type("boch"); await shot(pg, f"k02_vorschlaege_{sfx}")
                oben = await pg.evaluate("[scrollY, document.querySelector('#top').getBoundingClientRect().top, visualViewport.offsetTop]")
                check(f"Tippen mitten in der Liste springt sofort nach oben zu den Treffern ({sfx})", oben == [0, 0, 0], oben); await pg.press("#k-place", "Enter")
                await pg.click("#k-filterbtn"); await tri(pg, "tina", "ja"); await shot(pg, f"k03_filter_{sfx}"); await c.close()
            lay = []
            for w, font in ((320, "normal"), (320, "sehrgross"), (375, "normal"), (390, "sehrgross"), (430, "gross"), (844, "normal")):
                c = await ctx_(w=w, h=390 if w == 844 else 700)
                await c.add_init_script(f"localStorage.setItem('musikliste-einstellungen', JSON.stringify({{font: '{font}'}}))")
                pg = await page(c); await shot(pg, f"k08_breite_{w}_{font}")
                maxe = """() => ({ sw: document.documentElement.scrollWidth, iw: innerWidth, cut: [...document.querySelectorAll('.bar button, #konzerte-top button, #konzerte-top input, #k-detail *')].filter(e => e.offsetParent && (e.getBoundingClientRect().right > innerWidth + 0.5 || (e.tagName === 'BUTTON' && e.scrollWidth > e.clientWidth + 1))).map(e => e.id || e.textContent.slice(0, 20)),
                    fs: Math.min(...[...document.querySelectorAll('#konzerte-top input')].map(i => parseFloat(getComputedStyle(i).fontSize))),
                    tap: Math.min(...[...document.querySelectorAll('button')].filter(b => b.offsetParent).map(b => b.getBoundingClientRect().height)) })"""
                await pg.click("#k-filterbtn"); await shot(pg, f"k08_breite_{w}_{font}_filter"); m1 = await pg.evaluate(maxe)
                await pg.click(f'#k-list [data-i="{lang}"]'); await shot(pg, f"k08_breite_{w}_{font}_detail"); m2 = await pg.evaluate(maxe)
                schliessen = await pg.evaluate("document.querySelector('#k-d-close').getBoundingClientRect().bottom <= innerHeight")
                lay.append((w, font, m1["sw"] <= w and m2["sw"] <= w and not m1["cut"] and not m2["cut"] and m1["fs"] >= 16 and min(m1["tap"], m2["tap"]) >= 47.5 and schliessen, m1, m2["cut"])); await c.close()
            check("Layout 320 bis 844 px, auch mit sehr großer Schrift: nichts abgeschnitten, Eingaben ≥ 16 px, Tippflächen ≥ 48 px, „Schließen“ immer sichtbar", all(l[2] for l in lay), [l for l in lay if not l[2]] or [(l[0], l[1]) for l in lay])

        if a.teil != "layout": await bedienung()
        if a.teil != "bedienung": await layout()
        check("Keine JavaScript-Fehler", not errors, errors[:5])
        await br.close()
    httpd.shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-a", required=True, help="Ordner mit data.json und version.json der Songliste (aus test_pipeline.py)")
    ap.add_argument("--csv", default=os.path.join(HERE, "konzerte_beispiel.csv"))
    ap.add_argument("--work", default="/tmp/mlkonz"); ap.add_argument("--shots", default="/tmp/mlkonz/shots"); ap.add_argument("--chrome")
    ap.add_argument("--teil", choices=["alles", "bedienung", "layout"], default="alles", help="zum parallelen Ausführen (je eigenes --work)")
    a = ap.parse_args()
    shutil.rmtree(a.work, ignore_errors=True); os.makedirs(a.work)
    d = test_parser(a, a.work)
    if a.teil != "layout": test_abruf(a, a.work)
    asyncio.run(test_ui(a, a.work, d))
    ok = sum(r["ok"] for r in RESULTS)
    print(f"\n{ok}/{len(RESULTS)} bestanden")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
