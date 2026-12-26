#!/usr/bin/env python3
"""Tests für Parser, Downloader und Aktualisierung (Konzept Abschnitt 13).
Aufruf (aus dem Repository-Ordner):
  python tests/test_pipeline.py --pdf Musikliste_Testdatei.pdf --csv Musikliste_Testdatei.csv --work /tmp/mltest
Schreibt <work>/pipeline_results.json und gibt eine Übersicht aus."""
import argparse, json, os, random, re, shutil, socket, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
PY = sys.executable
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"test": name, "ok": bool(ok), "detail": str(detail)})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)


def run(args, env=None, cwd=None):
    e = dict(os.environ); e.update(env or {})
    p = subprocess.run([PY] + args, capture_output=True, text=True, env=e, cwd=cwd or REPO)
    return p.returncode, p.stdout + p.stderr


def rows_of(d):
    return [(r[0], d["artists"][r[1]], d["albums"][r[2]], r[3]) for r in d["rows"]]


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True); ap.add_argument("--csv", required=True)
    ap.add_argument("--work", default="/tmp/mltest")
    a = ap.parse_args()
    W = a.work
    shutil.rmtree(W, ignore_errors=True); os.makedirs(W)
    bd = os.path.join(REPO, "tools", "build_data.py")
    fp = os.path.join(REPO, "tools", "fetch_pdf.py")
    ref = os.path.join(HERE, "referenz_seiten_1452_1453.json")

    # ---------------- 1. Testdateien: PDF und CSV
    c1, o1 = run([bd, "--pdf", a.pdf, "--out", f"{W}/pdf", "--report", f"{W}/parse_report_pdf.md", "--reference", ref])
    c2, o2 = run([bd, "--csv", a.csv, "--stand", "2025-10-23", "--out", f"{W}/csv", "--report", f"{W}/parse_report_csv.md"])
    check("PDF-Weg: Qualitätstor inkl. Referenzseiten 1452/1453 bestanden", c1 == 0, o1.strip().splitlines()[-1])
    check("CSV-Weg: Qualitätstor bestanden", c2 == 0, o2.strip().splitlines()[-1])
    dp = json.load(open(f"{W}/pdf/data.json")); dc = json.load(open(f"{W}/csv/data.json"))
    P, C = rows_of(dp), rows_of(dc)
    check("PDF und CSV: gleiche Zeilenzahl 5.700", len(P) == len(C) == 5700, f"PDF {len(P)}, CSV {len(C)}")
    diffs = [(i, p, c) for i, (p, c) in enumerate(zip(P, C)) if p != c]
    trunc_only = all(p[0] == c[0] and p[3] == c[3] and c[1].startswith(p[1]) and c[2].startswith(p[2]) for _, p, c in diffs)
    check("PDF und CSV: Zeile für Zeile gleich (Ausnahme nur PDF-Kürzung)", trunc_only,
          f"{len(P) - len(diffs)} identisch, {len(diffs)} nur durch Kürzung in der PDF verschieden: " +
          "; ".join(f"Zeile {i + 1}: PDF '{p[2]}' / CSV '{c[2]}'" for i, p, c in diffs))
    check("Stand aus Seitenfuß = 23.10.2025", dp["stand"] == "23.10.2025", dp["stand"])

    # Zeilenrechnung über eine unabhängige Methode (pdftotext -layout)
    txt = subprocess.run(["pdftotext", "-layout", a.pdf, "-"], capture_output=True, text=True).stdout
    lines = [l for l in txt.splitlines() if l.strip()]
    heads = [l for l in lines if re.match(r"^\s*Songtitel\s+Interpret\s+Titel\s+Jahr\s*$", l)]
    foots = [l for l in lines if re.search(r"Seite \d+ von \d+", l)]
    datal = len(lines) - len(heads) - len(foots)
    check("Zeilenrechnung: Textzeilen − Kopf − Fuß = Zeilen in data.json", datal == len(dp["rows"]),
          f"{len(lines)} Textzeilen − {len(heads)} Kopfzeilen − {len(foots)} Fußzeilen = {datal}; data.json {len(dp['rows'])}")
    # 30 Stichproben gegen pdftotext
    rnd = random.Random(2025)
    norm = lambda s: re.sub(r"\s+", " ", s.replace("□", "")).strip()
    flat = [norm(l) for l in lines]
    sample, okc, bad = rnd.sample(range(len(P)), 30), 0, []
    for i in sample:
        s, ar, al, y = P[i]
        want = norm(f"{s} {ar} {al} {y if y else ''}")
        if want in flat:
            okc += 1
        else:
            bad.append(i + 1)
    check("30 zufällige Songs mit der PDF abgeglichen (pdftotext)", okc == 30, f"{okc}/30 gefunden, fehlend: {bad}")
    json.dump({"sample": [[i + 1] + list(P[i]) for i in sorted(sample)]}, open(f"{W}/stichproben.json", "w"), ensure_ascii=False)

    # Zusatztests aus den Fotoseiten
    p1 = [r for r in P[:38]]; p2 = P[38:76]
    check("Seite 1452 beginnt mit 'The Good Life | Cracker | Gentleman's blues | 1998'", p1[0] == ("The Good Life", "Cracker", "Gentleman's blues", 1998), p1[0])
    check("Seite 1452 endet mit 'The Great Divide (S.H.T.G.) (Bonus) | Simply Red | A new flame (Collector's edition) | 1989'",
          p1[-1] == ("The Great Divide (S.H.T.G.) (Bonus)", "Simply Red", "A new flame (Collector's edition)", 1989), p1[-1])
    check("Seite 1453 beginnt mit 'The Great Escape | … | Man overboard | 2009'", p2[0][0] == "The Great Escape" and p2[0][2:] == ("Man overboard", 2009), p2[0])
    check("Seite 1453 endet mit 'The Gunner's Dream | Waters,Roger | The lockdown sessions | 2023'",
          p2[-1] == ("The Gunner's Dream", "Waters,Roger", "The lockdown sessions", 2023), p2[-1])
    hb = [r for r in P if r[0] == "The Good Life" and r[1] == "Hornsby,Bruce"]
    check("Beide 'The Good Life' von Hornsby,Bruce (2019 und 2011) getrennt vorhanden", sorted(r[3] for r in hb) == [2011, 2019], hb)
    gp = [r for r in P if r[0].startswith("The Great Plains")]
    check("'The Great Plains' ohne Kästchen/Ersatzzeichen", gp and gp[0][0] == "The Great Plains", gp)
    check("Kürzungen unverändert übernommen", any(r[1] == "Campbell,Mike & The Dirty Kno" for r in P) and
          any(r[2] == "Rolling Stone Rare Trax 38 - Americana Vol. 1 (T" for r in P))
    check("Sonderzeichen erhalten", any(r[0] == 'The Good Ship "Moon"' for r in P) and any(r[2] == "@#%&*! Smilers" for r in P))

    # ---------------- 2. Synthetische PDF (reportlab, 120 Seiten)
    syn = f"{W}/syn.pdf"; syn3 = f"{W}/syn_plus3.pdf"; bad_cols = f"{W}/syn_ohne_spalten.pdf"
    run([os.path.join(HERE, "make_synthetic_pdf.py"), syn, "--pages", "120", "--csv", f"{W}/syn.csv"])
    run([os.path.join(HERE, "make_synthetic_pdf.py"), syn3, "--pages", "120", "--extra", "3"])
    run([os.path.join(HERE, "make_synthetic_pdf.py"), bad_cols, "--pages", "120", "--no-columns-page", "5"])
    c, o = run([bd, "--pdf", syn, "--out", f"{W}/syn_out", "--report", f"{W}/syn_report.md"])
    ds = json.load(open(f"{W}/syn_out/data.json"))
    check("Synthetische PDF (120 Seiten, Kopf und Fuß) wird geparst", c == 0 and len(ds["rows"]) == 4560, f"{len(ds['rows'])} Zeilen")
    c, o = run([bd, "--csv", f"{W}/syn.csv", "--stand", "2025-10-23", "--out", f"{W}/syn_csv", "--report", f"{W}/x.md"])
    check("Synthetische PDF = synthetische CSV", rows_of(json.load(open(f"{W}/syn_csv/data.json"))) == rows_of(ds))

    # ---------------- 3. Kaputte Eingaben
    good = open(f"{W}/syn_out/data.json", "rb").read()
    tr = f"{W}/abgeschnitten.pdf"
    b = open(syn, "rb").read(); open(tr, "wb").write(b[: len(b) // 2])
    c, o = run([bd, "--pdf", tr, "--out", f"{W}/syn_out", "--report", f"{W}/bad1.md"])
    check("Abgeschnittene PDF: Tor schlägt an, Exit ≠ 0, data.json unverändert",
          c != 0 and open(f"{W}/syn_out/data.json", "rb").read() == good, f"Exit {c}: {o.strip().splitlines()[-1]}")
    c, o = run([bd, "--pdf", bad_cols, "--out", f"{W}/syn_out", "--report", f"{W}/bad2.md"])
    check("Seite ohne die vier Spalten: Tor schlägt an, Exit ≠ 0, data.json unverändert",
          c != 0 and open(f"{W}/syn_out/data.json", "rb").read() == good, f"Exit {c}: {[l for l in o.splitlines() if 'FEHLER' in l][:2]}")
    nopdf = f"{W}/keine.pdf"; open(nopdf, "wb").write(b"<html>kein pdf</html>")
    c, o = run([bd, "--pdf", nopdf, "--out", f"{W}/syn_out", "--report", f"{W}/bad3.md"])
    check("HTML statt PDF: Exit ≠ 0", c != 0, f"Exit {c}: {o.strip().splitlines()[-1]}")

    # ---------------- 4. Downloader gegen lokalen Mock-Server
    port = free_port()
    cfgp = f"{W}/mock_config.json"
    secret = f"http://127.0.0.1:{port}/s/GEHEIM-TOKEN-4711?e=abc"
    def cfg(**kw):
        d = {"pdf": syn}; d.update(kw); json.dump(d, open(cfgp, "w"))
        if os.path.exists(cfgp + ".hits"): os.remove(cfgp + ".hits")
    cfg(v1="pdf")
    srv = subprocess.Popen([PY, os.path.join(HERE, "mock_onedrive.py"), str(port), cfgp])
    time.sleep(0.8)
    env = {"ONEDRIVE_PDF_URL": secret, "ONEDRIVE_API_BASE": f"http://127.0.0.1:{port}/v1.0",
           "ONEDRIVE_BADGER_TOKEN_URL": f"http://127.0.0.1:{port}/badger/token",
           "ONEDRIVE_PERSONAL_CONTENT_BASE": f"http://127.0.0.1:{port}/pc/_api/v2.0",
           "FETCH_RETRY_PAUSE": "0.1", "GITHUB_OUTPUT": f"{W}/gh_out.txt"}
    import base64
    sid = "u!" + base64.urlsafe_b64encode(secret.encode()).decode().rstrip("=")
    def fetch(state=None, extra=None, name=""):
        st = state or f"{W}/state_empty.json"
        if not state: json.dump({"sha256": ""}, open(st, "w"))
        e = dict(env); e.update(extra or {})
        c, o = run([fp, "--out", f"{W}/dl", "--state", st, "--manual-dir", f"{W}/kein_manual"], env=e)
        leak = ("GEHEIM-TOKEN" in o) or (sid[2:30] in o)
        open(f"{W}/log_{name}.txt", "w").write(o)
        return c, o, leak
    try:
        logs = {}
        for name, conf, want_variant in [
            ("V1 ok", dict(v1="pdf"), "V1"),
            ("V1 Anmeldeseite → V2 ok", dict(v1="login", v2="pdf"), "V2"),
            ("V1 404, V2 500 → V3 ok", dict(v1="404", v2="500", v3="pdf"), "V3"),
            ("V1 Redirect-Kette (3 Weiterleitungen) → PDF", dict(v1="redirect"), "V1"),
            ("V1 zu kleine PDF, V2 Fehler-JSON 401 → V3 ok", dict(v1="small", v2="json_error", v3="pdf"), "V3"),
        ]:
            cfg(**conf)
            c, o, leak = fetch(name=name.split()[0] + "_" + str(len(logs)))
            logs[name] = o
            ok = c == 0 and f"Erfolgreich mit {want_variant}" in o and not leak
            check(f"Downloader: {name}", ok, f"Exit {c}, Link im Log: {'JA' if leak else 'nein'}, " +
                  [l for l in o.splitlines() if "[I31]" in l or "[E30]" in l][0].split("] ", 2)[-1])
        cfg(v1="login", v2="404", v3="500")
        c, o, leak = fetch(name="alle_fehler")
        check("Downloader: alle Varianten scheitern → Exit 11, klare Meldung je Variante, Link nie im Log",
              c == 11 and o.count("[E30]") >= 4 and not leak, f"Exit {c}; " + " | ".join(l.split("[E30]   ")[-1] for l in o.splitlines() if "[E30]   " in l))
        cfg(v1="redirect_loop", v2="truncated", v3="html")
        c, o, leak = fetch(name="schleife")
        check("Downloader: Redirect-Schleife, abgeschnittene PDF, HTML-Vorschau → Exit 11", c == 11 and not leak, f"Exit {c}")
        # Versuche und Pause
        hits = open(cfgp + ".hits").read().splitlines()
        check("Downloader: jede Variante 3 Versuche", sum(1 for h in hits if "/root/content" in h) == 3 and
              sum(1 for h in hits if "/driveitem/content" in h) == 3, f"V2 {sum(1 for h in hits if '/root/content' in h)}×, V3 {sum(1 for h in hits if '/driveitem/content' in h)}×")
        check("Downloader: V1 hängt download=1 an", any("download=1" in h for h in hits))
        c, o, leak = fetch(extra={"ONEDRIVE_PDF_URL": ""}, name="ohne_secret")
        check("Downloader: Secret fehlt → [E10], Exit 10", c == 10 and "[E10]" in o, o.strip().splitlines()[-1][:120])
        c, o, leak = fetch(extra={"ONEDRIVE_PDF_URL": "Link: 1drv.ms/f/xyz"}, name="kaputtes_secret")
        check("Downloader: Secret ist kein Link → [E11], Exit 10", c == 10 and "[E11]" in o)

        # Neues Verfahren (Badger) - nachgestellt nach dem ersten Echtlauf bei Dennis:
        # altes API 401, V1 Anmeldeseite, V3 404
        os.makedirs(f"{W}/ordner", exist_ok=True)
        shutil.copy(syn, f"{W}/ordner/Musikliste.pdf")
        cfg(v1="login", v3="404", classic_401=True, badger="ok", pc_folder=True,
            folder=[{"name": "Song-Liste.pdf", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2025-10-23T10:05:00Z"},
                    {"name": "CD-Liste.pdf", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2025-12-01T10:05:00Z"}])
        c, o, leak = fetch(name="badger_ordner")
        check("Wie Dennis' Echtlauf (altes API 401, V1 Anmeldeseite, V3 404) mit Ordner-Link: neues Verfahren (Badger) lädt die Datei",
              c == 0 and "[I25]" in o and "Gewählt: Song-Liste.pdf" in o and not leak and "TOK123" not in o,
              [l.split("] ", 2)[-1] for l in o.splitlines() if "[I20]" in l][:2])
        cfg(v1="login", v3="404", classic_401=True, badger="ok", pc="pdf")
        c, o, leak = fetch(name="badger_datei")
        check("Datei-Link, altes API 401: Variante V4 (Badger) lädt die PDF",
              c == 0 and "Erfolgreich mit V4" in o and not leak, [l.split("] ", 2)[-1] for l in o.splitlines() if "[I31]" in l])
        cfg(v1="login", v3="404", classic_401=True, badger="fail", pc="pdf")
        c, o, leak = fetch(name="badger_kein_token")
        check("Kein Badger-Token: klare Meldung [W25], dann [E30]/[E31] mit Prüfhinweis, Exit 11",
              c == 11 and "[W25]" in o and "[E31]" in o and not leak, [l.split("] ", 2)[-1][:120] for l in o.splitlines() if "[W25]" in l or "[E31]" in l])
        cfg(v1="login", v3="404", classic_401=True, badger="ok", pc="login")
        c, o, leak = fetch(name="badger_anmeldung")
        check("Badger-Token ok, aber Freigabe verlangt Anmeldung: Exit 11, Hinweis [E31]", c == 11 and "[E31]" in o and not leak)

        # Ordner-Modus
        shutil.copy(syn, f"{W}/ordner/Musikliste.pdf"); shutil.copy(f"{W}/syn.csv", f"{W}/ordner/Musikliste.csv")
        cfg(folder=[{"name": "Musikliste.pdf", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2025-10-23T10:05:00Z"},
                    {"name": "Musikliste.csv", "file": f"{W}/ordner/Musikliste.csv", "modified": "2025-10-23T10:00:00Z"},
                    {"name": "alt.pdf", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2024-01-01T10:00:00Z"}])
        c, o, leak = fetch(name="ordner_csv", extra={"LISTE_DATEI": "*"})
        check("Ordner-Link: PDF und CSV < 10 min auseinander → CSV hat Vorrang", c == 0 and "Gewählt: Musikliste.csv" in o and not leak,
              [l for l in o.splitlines() if "[I22]" in l][0].split("] ", 2)[-1] if "[I22]" in o else o[-200:])
        out = open(env["GITHUB_OUTPUT"]).read()
        check("Ordner-Link: stand = Änderungsdatum in OneDrive (2025-10-23)", "stand=2025-10-23" in out.splitlines()[-2:][0] or "stand=2025-10-23" in out)
        cfg(folder=[{"name": "Musikliste.pdf", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2025-10-23T12:00:00Z"},
                    {"name": "Musikliste.csv", "file": f"{W}/ordner/Musikliste.csv", "modified": "2025-10-23T10:00:00Z"}])
        c, o, leak = fetch(name="ordner_pdf", extra={"LISTE_DATEI": "*"})
        check("Ordner-Link: PDF 2 h neuer als CSV → neueste Datei (PDF)", c == 0 and "Gewählt: Musikliste.pdf" in o)
        cfg(folder=[{"name": "notiz.txt", "file": f"{W}/ordner/Musikliste.csv", "modified": "2025-10-23T12:00:00Z"}])
        c, o, leak = fetch(name="ordner_leer", extra={"LISTE_DATEI": "*"})
        check("Ordner ohne passende Datei → [E21], Exit 12", c == 12 and "[E21]" in o)
        # Ordner wie beim Vater (JUKEBOX): viele PDFs, nur „Song-Liste.pdf“ zählt
        jb = ["CD-Liste.pdf", "CD-Zugänge.pdf", "Einkaufsliste.pdf", "Konzertliste nach Datum.pdf", "Konzertliste nach Ort.pdf"]
        cfg(folder=[{"name": n, "file": f"{W}/ordner/Musikliste.pdf", "modified": "2026-12-12T10:00:00Z"} for n in jb]
                   + [{"name": "song-liste.PDF", "file": f"{W}/ordner/Musikliste.pdf", "modified": "2026-11-01T10:00:00Z"}])
        c, o, leak = fetch(name="jukebox")
        check("Ordner mit vielen PDFs: nur „Song-Liste.pdf“ (Groß-/Kleinschreibung egal), auch wenn andere neuer sind",
              c == 0 and "Gewählt: song-liste.PDF" in o and not leak, [l.split("] ", 2)[-1] for l in o.splitlines() if "[I22]" in l])
        cfg(folder=[{"name": n, "file": f"{W}/ordner/Musikliste.pdf", "modified": "2026-12-12T10:00:00Z"} for n in jb])
        c, o, leak = fetch(name="jukebox_ohne")
        check("„Song-Liste.pdf“ fehlt → [E21] nennt den Dateinamen, Exit 12, andere PDFs werden nicht genommen",
              c == 12 and "keine Datei namens „Song-Liste.pdf“" in o, [l.split("] ", 2)[-1] for l in o.splitlines() if "[E21]" in l])

        # ---------------- 5. Unverändert / +3 Zeilen (ganzer Ablauf wie im Workflow)
        cfg(v1="pdf")
        st = f"{W}/state.json"; json.dump({"sha256": ""}, open(st, "w"))
        site = f"{W}/site_run"; shutil.rmtree(site, ignore_errors=True)
        def full_run(name):
            open(env["GITHUB_OUTPUT"], "w").close()
            c, o, leak = fetch(state=st, name=name)
            outs = dict(l.split("=", 1) for l in open(env["GITHUB_OUTPUT"]).read().splitlines() if "=" in l)
            built = None
            if outs.get("changed") == "true":
                cb, ob = run([bd, "--input", outs["file"], "--out", site, "--report", f"{W}/rep_{name}.md"])
                if cb == 0:
                    v = json.load(open(f"{site}/version.json"))
                    json.dump({"sha256": outs["sha256"], "version": v["version"], "zeilen": v["zeilen"]}, open(st, "w"))
                    built = v
            return outs, built, o
        o1, b1, _ = full_run("lauf1")
        o2, b2, log2 = full_run("lauf2")
        check("Gleiche PDF zweimal: zweiter Lauf meldet 'unverändert', nichts wird gebaut",
              o1.get("changed") == "true" and b1 and o2.get("changed") == "false" and b2 is None and "UNVERÄNDERT" in log2,
              f"Lauf 1: changed={o1.get('changed')}, version {b1 and b1['version']}; Lauf 2: changed={o2.get('changed')}")
        cfg(v1="pdf", pdf=syn3)
        o3, b3, _ = full_run("lauf3")
        check("PDF mit 3 zusätzlichen Zeilen: neue version und 3 Zeilen mehr",
              b3 and b3["version"] != b1["version"] and b3["zeilen"] == b1["zeilen"] + 3,
              f"{b1['zeilen']} → {b3 and b3['zeilen']} Zeilen, version {b1['version']} → {b3 and b3['version']}")
        # Notlösung manual/liste.pdf
        os.makedirs(f"{W}/manual", exist_ok=True); shutil.copy(syn, f"{W}/manual/liste.pdf")
        e = dict(env); e["ONEDRIVE_PDF_URL"] = ""
        c, o = run([fp, "--out", f"{W}/dl", "--state", st, "--manual-dir", f"{W}/manual"], env=e)
        check("Notlösung manual/liste.pdf wird statt OneDrive genutzt", c == 0 and "[I05]" in o)
    finally:
        srv.terminate()

    # ---------------- 6. Workflow-Datei
    import yaml
    wf = yaml.safe_load(open(os.path.join(REPO, ".github/workflows/update.yml"), encoding="utf-8"))
    on = wf.get(True) or wf.get("on")
    check("Workflow: gültiges YAML, Zeitplan '17 */6 * * *', workflow_dispatch, push",
          on["schedule"][0]["cron"] == "17 */6 * * *" and "workflow_dispatch" in on and "push" in on)
    steps = wf["jobs"]["aktualisieren"]["steps"]
    names = [st.get("name") for st in steps]
    appjs = open(os.path.join(REPO, "site", "app.js"), encoding="utf-8").read()
    check("Workflow: Eingabe 'nur_pruefen' und die Ergebnis-Schritte, deren Namen die App liest",
          "nur_pruefen" in on["workflow_dispatch"]["inputs"]
          and all(n in names and f'"{n}"' in appjs for n in ("Ergebnis: neue Liste in OneDrive", "Ergebnis: keine neue Liste in OneDrive",
                                                               "Ergebnis: Songliste ist neu", "Ergebnis: Konzertliste ist neu", "Ergebnis: Konzertliste nicht lesbar")), names)
    plan = next(st for st in steps if st.get("id") == "plan")["run"]
    def run_plan(changed, check_only, event="workflow_dispatch", live="v1"):
        tmp = os.path.join(W, "gh_plan_out.txt"); open(tmp, "w").close()
        env = dict(os.environ, CHANGED=changed, FORCE="false", CHECK=check_only, EVENT=event, LIVE=live, GITHUB_OUTPUT=tmp)
        pd = os.path.join(W, "gh_plan"); os.makedirs(os.path.join(pd, "site"), exist_ok=True)
        open(os.path.join(pd, "site", "data.json"), "w").write("{}")  # wie im Repo nach dem ersten Lauf
        open(os.path.join(pd, "site", "version.json"), "w").write('{"version": "v1"}')
        subprocess.run(["bash", "-c", plan], env=env, cwd=pd, check=True, capture_output=True)
        out = dict(l.split("=", 1) for l in open(tmp).read().split())
        assert out.pop("neu_songs") == out["neu"] and out.pop("neu_konzerte") == "false"
        assert out.pop("kbuild") == "false"   # Konzertliste: siehe test_konzerte.py
        return out
    p1, p2, p3 = run_plan("true", "true"), run_plan("true", "false"), run_plan("false", "false")
    check("Workflow: Nur-prüfen-Lauf baut und veröffentlicht nie, normaler Lauf baut nur bei Änderung",
          p1 == {"build": "false", "deploy": "false", "neu": "true"} and p2 == {"build": "true", "deploy": "true", "neu": "true"}
          and p3 == {"build": "false", "deploy": "false", "neu": "false"}, [p1, p2, p3])
    # Fall 15.12.2026: Liste gebaut und in state.json gespeichert, Veröffentlichen fehlgeschlagen
    q1, q2, q3 = run_plan("false", "false", live="alt"), run_plan("false", "true", live="alt"), run_plan("false", "false", live="")
    check("Workflow: Seite zeigt ältere Datenversion → Veröffentlichen wird nachgeholt, Prüfen meldet 'neu'; unbekannt → nichts",
          q1 == {"build": "false", "deploy": "true", "neu": "true"} and q2 == {"build": "false", "deploy": "false", "neu": "true"}
          and q3 == {"build": "false", "deploy": "false", "neu": "false"}, [q1, q2, q3])
    res_if = {st.get("name"): st.get("if") for st in steps}
    check("Workflow: Ergebnis-Schritte hängen an plan.neu (nicht nur an fetch.changed)",
          res_if["Ergebnis: neue Liste in OneDrive"] == "steps.plan.outputs.neu == 'true'", res_if["Ergebnis: neue Liste in OneDrive"])
    d1 = next(st for st in steps if st.get("id") == "deploy"); d2 = next((st for st in steps if st.get("id") == "deploy2"), None)
    check("Workflow: Veröffentlichen hat einen zweiten Versuch", d1.get("continue-on-error") is True and d2 is not None
          and "steps.deploy.outcome == 'failure'" in d2["if"], d2)
    save = next(st for st in steps if (st.get("name") or "").startswith("state.json"))["if"]
    check("Workflow: Nur-prüfen-Lauf speichert nichts im Repository", "nur_pruefen != 'true'" in save, save)
    check("Workflow: Rechte minimal (contents/pages/id-token write)", wf["permissions"] == {"contents": "write", "pages": "write", "id-token": "write"}, wf["permissions"])
    raw = open(os.path.join(REPO, ".github/workflows/update.yml"), encoding="utf-8").read()
    uses = [l for l in raw.splitlines() if "secrets." in l]
    check("Workflow: Secret nur als Umgebungsvariable der Download-Schritte, nie in echo/run", [u.strip() for u in uses] == ["ONEDRIVE_PDF_URL: ${{ secrets.ONEDRIVE_PDF_URL }}"] * 2 + ["ONEDRIVE_KONZERTE_URL: ${{ secrets.ONEDRIVE_KONZERTE_URL }}"], uses)
    al = shutil.which("actionlint") or ("/tmp/al/actionlint" if os.path.exists("/tmp/al/actionlint") else None)
    if al:
        p = subprocess.run([al, ".github/workflows/update.yml"], cwd=REPO, capture_output=True, text=True)
        check("Workflow: actionlint ohne Befund", p.returncode == 0, (p.stdout + p.stderr).strip() or "keine Meldungen")
    json.dump(RESULTS, open(f"{W}/pipeline_results.json", "w"), ensure_ascii=False, indent=1)
    n_ok = sum(r["ok"] for r in RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} bestanden")
    return 0 if n_ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
