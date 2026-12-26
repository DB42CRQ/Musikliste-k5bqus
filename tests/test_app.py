#!/usr/bin/env python3
"""Abnahmetests der App mit Playwright (Chromium, 390x844, deviceScaleFactor 3, iPhone-User-Agent).
Aufruf (aus dem Repository-Ordner, nach test_pipeline.py):
  python tests/test_app.py --data-a /tmp/mltest/pdf --csv Musikliste_Testdatei.csv --work /tmp/mlapp --shots tests/screenshots
Optional: --chrome /usr/bin/google-chrome (sonst Playwright-Chromium)."""
import argparse, asyncio, csv, json, os, random, re, shutil, socket, subprocess, sys, threading, time, unicodedata
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler, BaseHTTPRequestHandler
from playwright.async_api import async_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 "
      "(KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"test": name, "ok": bool(ok), "detail": str(detail)})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)


# ------------------------------------------------------------------ unabhaengige Referenz-Suche (Python)
SPECIAL = {"ß": "ss", "ø": "o", "æ": "ae", "œ": "oe", "ł": "l", "đ": "d", "ð": "d", "þ": "th", "ı": "i"}


def pnorm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = "".join(SPECIAL.get(c, c) for c in s)
    s = re.sub(r"['’‘`´ʼ.]", "", s)
    s = re.sub(r"[^\w]|_", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def snorm(s):
    s = unicodedata.normalize("NFC", s.lower())
    s = re.sub(r"['’‘`´ʼ.]", "", s)
    s = re.sub(r"[^\w]|_", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def pidx(s):
    n = pnorm(s)
    if re.search("[äöüÄÖÜ]", s):
        alt = pnorm(s.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue"))
        if alt != n:
            n += " \x01 " + alt
    return n


class Ref:
    def __init__(self, d):
        self.d = d
        self.rows = [(r[0], d["artists"][r[1]], d["albums"][r[2]], r[3]) for r in d["rows"]]
        self.n = [(pidx(s), pidx(a), pidx(b)) for s, a, b, _ in self.rows]

    def count(self, q, scope="all", yr=None, mode="teil", strict=False):
        w = pnorm(q).split()
        def has(f, x):
            if mode == "teil":
                return x in f
            return re.search(r"(?:^| )" + re.escape(x) + (r"(?: |$)" if mode == "ganz" else ""), f) is not None
        sw = snorm(q).split()
        c = 0
        for (s, a, b), r in zip(self.n, self.rows):
            f = {"all": s + " \x02 " + a + " \x02 " + b, "song": s, "artist": a, "album": b}[scope]
            if all(has(f, x) for x in w) and (yr is None or (r[3] and yr[0] <= r[3] <= yr[1])):
                if strict:
                    g = {"all": snorm(r[0]) + " \x02 " + snorm(r[1]) + " \x02 " + snorm(r[2]), "song": snorm(r[0]), "artist": snorm(r[1]), "album": snorm(r[2])}[scope]
                    if not all(has(g, x) for x in sw):
                        continue
                c += 1
        return c


# ------------------------------------------------------------------ Testserver
class State:
    root = ""
    current = "A"      # welche Datenversion ausgeliefert wird
    abort = False      # data.json mitten im Download abbrechen


def make_handler():
    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=State.root, **k)

        def log_message(self, *a):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-cache")
            super().end_headers()

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in ("/data.json", "/version.json"):
                f = os.path.join(State.root, "_versions", State.current, path[1:])
                body = open(f, "rb").read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                if State.abort and path == "/data.json":
                    self.wfile.write(body[: len(body) // 2]); self.wfile.flush()
                    self.close_connection = True
                    try:
                        self.connection.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return
                self.wfile.write(body)
                return
            return super().do_GET()
    return H


def serve(root):
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    State.root = root
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler())
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


# ------------------------------------------------------------------ nachgebaute GitHub-API (eigener Port, mit CORS wie api.github.com)
class GH:
    token = "gut"
    legacy = False        # alte API: Dispatch antwortet 204 ohne Lauf-Nummer
    fail = False          # Lauf endet mit Fehler
    welche = "S"          # was neu ist: S Songliste, K Konzertliste, SK beide, "" alte Workflow-Datei ohne diese Angabe
    konz_fehlt = False    # Konzertliste liess sich nicht lesen
    onedrive_new = False  # in OneDrive liegt eine neue Liste
    branch = "main"
    old_wf = False
    after_build = "B"     # diese Datenversion liefert die Seite nach einem Bau aus
    runs = {}
    dispatches = []
    seen_auth = []


def make_gh_handler():
    class G(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def cors(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Authorization, Accept, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def reply(self, code, obj=None):
            body = json.dumps(obj).encode() if obj is not None else b""
            self.send_response(code); self.cors()
            if obj is not None:
                self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204); self.cors(); self.send_header("Content-Length", "0"); self.end_headers()

        def authed(self):
            a = self.headers.get("Authorization", "")
            GH.seen_auth.append(a)
            if a != "Bearer " + GH.token:
                self.reply(401, {"message": "Bad credentials"}); return False
            return True

        def do_GET(self):
            if not self.authed():
                return
            path = self.path.split("?")[0]
            pre = "/repos/db/musikliste/actions"
            if path == "/repos/db/musikliste":
                return self.reply(200, {"default_branch": GH.branch})
            if path == pre + "/workflows/update.yml":
                return self.reply(200, {"id": 1, "name": "Liste aktualisieren", "path": ".github/workflows/update.yml"})
            if path == pre + "/workflows/update.yml/runs":
                lst = [{"id": k, "created_at": r["created"]} for k, r in sorted(GH.runs.items(), reverse=True)]
                return self.reply(200, {"total_count": len(lst), "workflow_runs": lst})
            m = re.match(re.escape(pre) + r"/runs/(\d+)(/jobs)?$", path)
            if m and int(m.group(1)) in GH.runs:
                r = GH.runs[int(m.group(1))]
                if m.group(2):
                    neu = r["neu"]
                    steps = [{"name": "Liste herunterladen", "conclusion": "success"},
                             {"name": "Ergebnis: neue Liste in OneDrive", "conclusion": "success" if neu else "skipped"},
                             {"name": "Ergebnis: keine neue Liste in OneDrive", "conclusion": "skipped" if neu else "success"},
                             {"name": "Ergebnis: Songliste ist neu", "conclusion": "success" if neu and "S" in GH.welche else "skipped"},
                             {"name": "Ergebnis: Konzertliste ist neu", "conclusion": "success" if neu and "K" in GH.welche else "skipped"},
                             {"name": "Ergebnis: Konzertliste nicht lesbar", "conclusion": "success" if GH.konz_fehlt else "skipped"}]
                    return self.reply(200, {"total_count": 1, "jobs": [{"id": 1, "steps": steps}]})
                r["polls"] += 1
                if r["polls"] == 1:
                    return self.reply(200, {"id": r["id"], "status": "queued", "conclusion": None, "html_url": "x"})
                if r["polls"] == 2:
                    return self.reply(200, {"id": r["id"], "status": "in_progress", "conclusion": None, "html_url": "x"})
                if not r["done"]:
                    r["done"] = True
                    if r["neu"] and not r["check"] and not GH.fail:
                        State.current = GH.after_build   # Lauf hat gebaut und veroeffentlicht
                return self.reply(200, {"id": r["id"], "status": "completed", "conclusion": "failure" if GH.fail else "success", "html_url": "x"})
            return self.reply(404, {"message": "Not Found"})

        def do_POST(self):
            if not self.authed():
                return
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path.split("?")[0] != "/repos/db/musikliste/actions/workflows/update.yml/dispatches":
                return self.reply(404, {"message": "Not Found"})
            GH.dispatches.append(body)
            if GH.old_wf and body.get("inputs"):
                return self.reply(422, {"message": "Unexpected inputs provided: [\"nur_pruefen\"]"})
            if body.get("ref") != GH.branch:
                return self.reply(422, {"message": "No ref found for: " + body.get("ref", "")})
            rid = 1000 + len(GH.runs)
            check_only = (body.get("inputs") or {}).get("nur_pruefen") == "true"
            GH.runs[rid] = {"id": rid, "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "polls": 0, "done": False,
                            "neu": GH.onedrive_new, "check": check_only}
            if GH.legacy or not body.get("return_run_details"):
                return self.reply(204)
            return self.reply(200, {"workflow_run_id": rid, "run_url": "x", "html_url": "x"})
    return G


def serve_gh():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_gh_handler())
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


def build_version(src_csv, out_dir, extra_rows=0, stand="2025-10-23"):
    os.makedirs(out_dir, exist_ok=True)
    tmp = out_dir + "_src.csv"
    rows = list(csv.reader(open(src_csv, encoding="utf-8-sig"), delimiter=";"))
    for k in range(extra_rows):
        rows.append([f"Zzz Neuer Testsong {k + 1}", "Neumann,Nora", "Version B Album", "2026"])
    with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
        csv.writer(f, delimiter=";").writerows(rows)
    p = subprocess.run([sys.executable, os.path.join(REPO, "tools", "build_data.py"), "--csv", tmp, "--stand", stand,
                        "--out", out_dir, "--report", out_dir + "_report.md"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr


def synth_70k(d, n=70000, seed=1):
    rnd = random.Random(seed)
    rows = []
    base = d["rows"]
    while len(rows) < n:
        r = rnd.choice(base)
        suffix = rnd.choice(["", "", " (live)", " (Remastered)", " (Demo)", f" Teil {rnd.randint(2, 9)}"])
        rows.append([r[0] + suffix, r[1], r[2], r[3]])
    rows.sort(key=lambda r: r[0].lower())
    return {"version": "synth70k0001", "datenstand": "2025-10-23", "stand": "23.10.2025", "zeilen": n,
            "artists": d["artists"], "albums": d["albums"], "rows": rows}


# ------------------------------------------------------------------ Tests
async def main_async(a):
    W = a.work
    shutil.rmtree(W, ignore_errors=True)
    os.makedirs(a.shots, exist_ok=True)
    root = os.path.join(W, "www")
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "prepare_site.py"), os.path.join(REPO, "site"), root, "test"], check=True,
                   capture_output=True)
    os.makedirs(os.path.join(root, "_versions", "A"))
    for f in ("data.json", "version.json"):
        shutil.copy(os.path.join(a.data_a, f), os.path.join(root, "_versions", "A", f))
    build_version(a.csv, os.path.join(root, "_versions", "B"), extra_rows=3, stand="2026-01-15")
    d70 = synth_70k(json.load(open(os.path.join(a.data_a, "data.json"))))
    os.makedirs(os.path.join(root, "_versions", "P"))
    json.dump(d70, open(os.path.join(root, "_versions", "P", "data.json"), "w"), ensure_ascii=False, separators=(",", ":"))
    json.dump({"version": d70["version"], "stand": d70["stand"], "zeilen": d70["zeilen"]}, open(os.path.join(root, "_versions", "P", "version.json"), "w"))
    A = json.load(open(os.path.join(a.data_a, "data.json")))
    ref = Ref(A)
    # Konzertliste (erfundene Beispieldaten); die eigentlichen Konzert-Tests stehen in test_konzerte.py
    subprocess.run([sys.executable, os.path.join(REPO, "tools", "build_konzerte.py"), "--csv", os.path.join(HERE, "konzerte_beispiel.csv"),
                    "--stand", "2025-10-23", "--out", root], check=True, capture_output=True)
    httpd, port = serve(root)
    url = f"http://127.0.0.1:{port}/"

    async with async_playwright() as p:
        launch = {"args": ["--no-sandbox"]}
        if a.chrome:
            launch["executable_path"] = a.chrome
        browser = await p.chromium.launch(**launch)

        async def new_ctx(scheme="light", width=390, height=844):
            return await browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=3,
                                             user_agent=UA, is_mobile=True, has_touch=True, color_scheme=scheme,
                                             service_workers="allow", locale="de-DE")

        errors = []

        async def open_page(ctx):
            pg = await ctx.new_page()
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            await pg.goto(url)
            await pg.wait_for_function("window.__ready === true")
            await pg.wait_for_function("window.__updateChecked === true")
            return pg

        async def search(pg, q, scope="all"):
            await pg.click(f'.seg-scope button[data-scope="{scope}"]')
            await pg.fill("#q", q)
            await pg.wait_for_timeout(200)
            txt = await pg.text_content("#count")
            m = re.match(r"([\d.]+)", txt.strip())
            return int(m.group(1).replace(".", "")) if m else -1

        async def visible_texts(pg, sel=".row .song"):
            return await pg.eval_on_selector_all(f"#list:not([hidden]) {sel}, #sub:not([hidden]) {sel}, #artists:not([hidden]) {sel}", "els => els.map(e => e.textContent)")

        async def all_result_rows(pg):
            return await pg.evaluate("""() => { const out=[]; for (const b of document.querySelectorAll('#list .row')) out.push(b.textContent); return out; }""")

        async def reset(pg):
            if await pg.is_visible("#reset"):
                await pg.click("#reset")
            await pg.wait_for_timeout(120)

        # ---------- Datenintegritaet in der App
        State.current = "A"
        ctx = await new_ctx()
        pg = await open_page(ctx)
        stand = await pg.text_content("#stand")
        n_app = await pg.evaluate("window.__ml.N")
        check("App: Zeilenzahl = data.json (5.700)", n_app == len(A["rows"]) == 5700, f"App {n_app}, data.json {len(A['rows'])}; Kopfzeile: '{stand}'")
        check("App: Kopfzeile 'Liste vom 23.10.2025 · 5.700 Songs'", stand.strip() == "Liste vom 23.10.2025 · 5.700 Songs", stand)
        cnt = await pg.text_content("#count")
        check("Leeres Suchfeld: komplette Liste mit Gesamtzahl", "5.700" in cnt and "gesamt" in cnt, cnt)
        # Normalisierung JS = Python fuer alle Texte
        mism = await pg.evaluate("""(rows) => { let bad=[]; for (const [s, n] of rows) { if (window.__ml.normIdx(s) !== n) bad.push([s, window.__ml.normIdx(s), n]); } return bad.slice(0,5); }""",
                                 [[s, pidx(s)] for s in set([r[0] for r in ref.rows] + A["artists"] + A["albums"])])
        check("Normalisierung: App und unabhängige Python-Referenz identisch für alle Texte", not mism, mism or "alle gleich")

        # ---------- Suche: >= 10 echte Beispiele
        cases = [
            ("Interpret", "hornsby", "all"),
            ("Titelwort", "gospel", "all"),
            ("Teilwort mitten im Wort", "ounta", "all"),
            ("zwei Wörter vertauscht (bruce hornsby)", "bruce hornsby", "all"),
            ("zwei Wörter (hornsby bruce)", "hornsby bruce", "all"),
            ("Apostroph weggelassen (gunners dream)", "gunners dream", "all"),
            ("Punkte weggelassen (rem)", "rem", "artist"),
            ("Akzent (beyonce → Beyoncé)", "beyonce", "all"),
            ("Akzent (cafe → Café)", "cafe", "all"),
            ("Umlaut ü als u (muller)", "muller", "all"),
            ("Umlaut ü als ue (mueller)", "mueller", "all"),
            ("Umlaut ü direkt (müller)", "müller", "all"),
            ("Umlaut Ä als ae (aerzte)", "aerzte", "artist"),
            ("Ø → o (oresund)", "oresund", "all"),
            ("Akzent (sinead)", "sinead", "artist"),
            ("Sonderzeichen (smilers)", "smilers", "all"),
            ("Anführungszeichen (moon)", "moon", "song"),
            ("Suchbereich Album (live)", "live", "album"),
            ("great divide", "great divide", "all"),
        ]
        for label, q, scope in cases:
            exp = ref.count(q, scope)
            got = await search(pg, q, scope)
            check(f"Suche: {label}: '{q}' [{scope}]", got == exp and exp > 0, f"erwartet {exp}, App {got}")
        await reset(pg)
        # Spezielle Abnahmen
        c1 = await search(pg, "hornsby bruce"); r1 = await all_result_rows(pg)
        c2 = await search(pg, "bruce hornsby"); r2 = await all_result_rows(pg)
        check("'hornsby bruce' und 'bruce hornsby' identisch, ≥ 3 Zeilen inkl. 'The Good Life (live)'",
              r1 == r2 and c1 >= 3 and any("The Good Life (live)" in r for r in r1), f"{c1} Zeilen")
        await search(pg, "gunners dream"); rows = await all_result_rows(pg)
        check("'gunners dream' findet Pink Floyd und Waters, Roger", any("Pink Floyd" in r for r in rows) and any("Waters, Roger" in r for r in rows), rows)
        await search(pg, "rem"); rows = await all_result_rows(pg)
        check("'rem' findet 'The Great Beyond' und 'The great beyond' von R.E.M.",
              any(r.startswith("The Great BeyondR.E.M.") for r in rows) and any(r.startswith("The great beyondR.E.M.") for r in rows), f"{len(rows)} Zeilen")
        n_gd = await search(pg, "great divide")
        await pg.click("#filterbtn")
        await pg.fill("#yfrom", "2019"); await pg.fill("#yto", "2019"); await pg.wait_for_timeout(500)
        rows = await all_result_rows(pg)
        check("'great divide' ≥ 5; mit Jahr 2019–2019 genau die 2 Zeilen von Nelson, Willie",
              n_gd >= 5 and len(rows) == 2 and all("Nelson, Willie" in r and "The late great Willie - pure stuff" in r for r in rows)
              and not any("Wynn" in r or "Young" in r for r in rows), f"ohne Filter {n_gd}, mit Filter {rows}")
        # Hervorhebung bei entfernten Apostrophen und Punkten
        await reset(pg)
        await search(pg, "gunners")
        mk = await pg.eval_on_selector_all("#list mark", "e => e.map(x => x.textContent)")
        await search(pg, "rem", "artist")
        mk2 = await pg.eval_on_selector_all("#list mark", "e => e.map(x => x.textContent)")
        check("Hervorhebung korrekt trotz Apostroph/Punkten ('Gunner's', 'R.E.M')", "Gunner's" in mk and any(m.startswith("R.E.M") for m in mk2), f"{mk[:2]} {mk2[:2]}")
        await search(pg, "waters", "artist"); rows = await all_result_rows(pg)
        n_song = await search(pg, "waters", "song")
        check("Suchbereich 'Interpret' + 'waters' findet 'The Gunner's Dream'; 'Songtitel' + 'waters' nicht",
              any(r.startswith("The Gunner's Dream") for r in rows) and n_song == ref.count("waters", "song"),
              f"Interpret: {len(rows)} Zeilen, Songtitel: {n_song} (erwartet {ref.count('waters', 'song')})")
        await reset(pg)
        # Sortierung
        await search(pg, "")
        await pg.click('.seg-sort button[data-sort="artist"]'); await pg.wait_for_timeout(150)
        await pg.fill("#q", "waterboys"); await pg.wait_for_timeout(200)
        order = await pg.evaluate("""() => { const S=window.__ml; return null; }""")
        await pg.fill("#q", ""); await pg.wait_for_timeout(200)
        art_order = await pg.evaluate("""() => [...document.querySelectorAll('#list .row .sub')].map(e => e.textContent.split(' · ')[0])""")
        # Lage von "The Waterboys": zwischen Interpreten mit W
        firsts = [pnorm(re.sub(r'^The ', '', x))[:1] for x in art_order]
        check("Sortierung Interpret: erster Block alphabetisch (führendes 'The' ignoriert)", firsts == sorted(firsts), firsts[:12])
        pos = await pg.evaluate("""() => { const all=[]; return 0; }""")
        await reset(pg)

        # ---------- Filter
        await search(pg, "")
        await pg.click('.seg-letterby button[data-letterby="artist"]')
        await pg.click('#letters button[data-letter="7"]'); await pg.wait_for_timeout(200)
        cnt_h = await pg.text_content("#count")
        subs = await pg.evaluate("""() => [...document.querySelectorAll('#list .row .sub')].map(e => e.textContent)""")
        exp_h = sum(1 for r in ref.rows if re.sub(r"^the\s+", "", r[1], flags=re.I)[:1].upper() == "H")
        hb = await pg.evaluate("""() => { const S = window.__ml; return 0; }""")
        await pg.fill("#q", "hornsby"); await pg.wait_for_timeout(200)
        n_hh = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        check("Buchstabe H + Schalter Interpret enthält Hornsby, Bruce (Trefferzahl stimmt)", cnt_h.startswith(f"{exp_h:,}".replace(",", ".")) and n_hh == ref.count("hornsby"),
              f"H: {cnt_h} (erwartet {exp_h}); H + 'hornsby': {n_hh}")
        await pg.screenshot(path=os.path.join(a.shots, "filter_buchstabe_H_interpret.png"))
        await pg.fill("#q", ""); await pg.wait_for_timeout(150)
        await pg.click('.seg-letterby button[data-letterby="song"]')
        await pg.click('#letters button[data-letter="19"]'); await pg.wait_for_timeout(200)
        cnt_t = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        the_all = sum(1 for r in ref.rows if r[0].lower().startswith("the "))
        exp_t = sum(1 for r in ref.rows if (re.search(r"\w", r[0]) and pnorm(re.search(r"\w", r[0]).group(0))[:1] == "t"))
        check("Buchstabe T + Schalter Songtitel enthält alle 'The …'-Songs", cnt_t == exp_t and cnt_t >= the_all, f"T: {cnt_t} (erwartet {exp_t}, davon 'The …': {the_all})")
        await pg.click('#letters button[data-letter="19"]'); await pg.wait_for_timeout(150)
        check("Erneutes Antippen hebt den Buchstaben auf", "5.700" in await pg.text_content("#count"))
        await pg.click('#decades button[data-decade="1970"]'); await pg.wait_for_timeout(150)
        c70 = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        await pg.click('#decades button[data-decade="1980"]'); await pg.wait_for_timeout(150)
        c7080 = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        e70 = sum(1 for r in ref.rows if 1970 <= r[3] <= 1979); e80 = sum(1 for r in ref.rows if 1980 <= r[3] <= 1989)
        check("Jahrzehnt 70er; 70er + 80er kombinierbar", c70 == e70 and c7080 == e70 + e80, f"70er {c70}/{e70}, 70er+80er {c7080}/{e70 + e80}")
        await pg.screenshot(path=os.path.join(a.shots, "filter_jahrzehnte.png"))
        await reset(pg)
        await pg.click("#filterbtn") if not await pg.is_visible("#filters") else None
        await pg.fill("#yfrom", "1990"); await pg.fill("#yto", "1999"); await pg.wait_for_timeout(500)
        cy = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        ey = sum(1 for r in ref.rows if 1990 <= r[3] <= 1999)
        await pg.fill("#q", "live"); await pg.wait_for_timeout(250)
        cyl = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        eyl = ref.count("live", "all", (1990, 1999))
        check("Jahr von–bis 1990–1999, kombiniert mit Suchtext 'live'", cy == ey and cyl == eyl, f"1990–1999: {cy}/{ey}; + 'live': {cyl}/{eyl}")
        no_year_hidden = ref.count("", "all") - sum(1 for r in ref.rows if r[3] == 0)
        await pg.fill("#q", ""); await pg.fill("#yfrom", "1900"); await pg.fill("#yto", "2100"); await pg.wait_for_timeout(500)
        cny = int(re.match(r"[\d.]+", (await pg.text_content("#count")).strip()).group(0).replace(".", ""))
        check("Songs ohne Jahr nur ohne Jahresfilter sichtbar", cny == no_year_hidden, f"mit Filter 1900–2100: {cny}, erwartet {no_year_hidden} (5.700 − {5700 - no_year_hidden} ohne Jahr)")
        vis = await pg.is_visible("#reset")
        await pg.click("#reset"); await pg.wait_for_timeout(200)
        after = await pg.text_content("#count")
        check("Zurücksetzen: Knopf sichtbar, danach wieder alle Songs und Knopf weg", vis and "5.700" in after and not await pg.is_visible("#reset"), after)
        # leeres Ergebnis + Tippfehler
        await search(pg, "hornsbx")
        empty = await pg.text_content("#empty")
        check("Leeres Ergebnis: 'Nichts gefunden. Tipp: weniger Wörter eingeben.' + 'Meintest du: hornsby?'",
              "Nichts gefunden. Tipp: weniger Wörter eingeben." in empty and "Meintest du: hornsby?" in empty, empty)
        await pg.click("#sugg"); await pg.wait_for_timeout(200)
        check("'Meintest du' übernimmt den Vorschlag", (await pg.input_value("#q")) == "hornsby" and ref.count("hornsby") == int((await pg.text_content("#count")).split()[0]))
        # Zustand bleibt bei Detailkarte erhalten
        await reset(pg)
        await search(pg, "great")
        await pg.click('#filterbtn') if not await pg.is_visible("#filters") else None
        await pg.click('#decades button[data-decade="2000"]'); await pg.wait_for_timeout(150)
        before = await pg.text_content("#count")
        await pg.click("#list .row >> nth=0"); await pg.wait_for_timeout(150)
        det = await pg.is_visible("#detail")
        await pg.click("#d-close"); await pg.wait_for_timeout(150)
        check("Detailkarte öffnen und schließen: Suchtext und Filter bleiben", det and before == await pg.text_content("#count") and await pg.input_value("#q") == "great", before)
        # Mehr von diesem Interpreten / Ganzes Album
        await reset(pg)
        await search(pg, "gunners dream")
        await pg.click("#list .row >> nth=1"); await pg.wait_for_timeout(100)
        await pg.click("#d-more"); await pg.wait_for_timeout(250)
        sub_t = await pg.text_content("#subtitle"); sub_c = await pg.text_content("#count")
        exp_w = sum(1 for r in ref.rows if r[1] == "Waters,Roger")
        check("'Mehr von diesem Interpreten' zeigt alle Songs von Waters, Roger", sub_t == "Waters, Roger" and sub_c.startswith(str(exp_w)), f"{sub_t}: {sub_c} (erwartet {exp_w})")
        await pg.click("#back"); await pg.wait_for_timeout(250)
        back_ok = await pg.is_visible("#list") and await pg.input_value("#q") == "gunners dream"
        check("Zurück-Pfeil führt zurück zur Trefferliste, Suche bleibt erhalten", back_ok)
        await pg.click('.seg-view button[data-view="artists"]'); await pg.fill("#q", "waters"); await pg.wait_for_timeout(250)
        await pg.click("#artists .row >> nth=0"); await pg.wait_for_timeout(200)
        await pg.click("#back"); await pg.wait_for_timeout(200)
        check("Interpreten-Ansicht → Interpret antippen → Zurück: wieder Interpreten-Liste", await pg.is_visible("#artists") and not await pg.is_visible("#sub"))
        await pg.click('.seg-view button[data-view="songs"]'); await pg.wait_for_timeout(150)
        await search(pg, "gunners dream")
        await pg.click("#list .row >> nth=0"); await pg.wait_for_timeout(100)
        await pg.click("#d-albumbtn"); await pg.wait_for_timeout(250)
        exp_alb = sum(1 for r in ref.rows if r[2] == "The final cut")
        check("'Ganzes Album' zeigt alle Zeilen des Albums 'The final cut'", (await pg.text_content("#subtitle")) == "Album: The final cut" and (await pg.text_content("#count")).startswith(str(exp_alb)), await pg.text_content("#count"))
        await pg.click("#back"); await pg.wait_for_timeout(250)
        check("Zurück aus dem Album: Suche 'gunners dream' noch aktiv", await pg.input_value("#q") == "gunners dream" and await pg.is_visible("#list"))
        # Interpreten-Ansicht
        await reset(pg)
        await pg.click('.seg-view button[data-view="artists"]'); await pg.wait_for_timeout(250)
        ac = await pg.text_content("#count")
        check("Interpreten-Ansicht: alle Interpreten mit Songanzahl", ac.startswith(f"{len(set(r[1] for r in ref.rows))}"), ac)
        await pg.click('.seg-view button[data-view="songs"]')
        await ctx.close()

        # ---------- Screenshots hell und dunkel
        for scheme in ("light", "dark"):
            sfx = "hell" if scheme == "light" else "dunkel"
            ctx = await new_ctx(scheme)
            pg = await open_page(ctx)
            await pg.screenshot(path=os.path.join(a.shots, f"01_hauptansicht_{sfx}.png"))
            await pg.fill("#q", "great divide"); await pg.wait_for_timeout(300)
            await pg.screenshot(path=os.path.join(a.shots, f"02_suche_treffer_{sfx}.png"))
            await pg.fill("#q", ""); await pg.wait_for_timeout(150)
            await pg.click("#filterbtn"); await pg.click('#decades button[data-decade="1990"]'); await pg.click('#letters button[data-letter="19"]')
            await pg.wait_for_timeout(250)
            await pg.screenshot(path=os.path.join(a.shots, f"03_filterbereich_{sfx}.png"))
            await pg.click("#reset"); await pg.click("#filterbtn")
            await pg.click('.seg-view button[data-view="artists"]'); await pg.wait_for_timeout(250)
            await pg.screenshot(path=os.path.join(a.shots, f"04_interpreten_{sfx}.png"))
            await pg.click("#artists .row >> nth=2"); await pg.wait_for_timeout(250)
            await pg.screenshot(path=os.path.join(a.shots, f"05_interpret_songs_{sfx}.png"))
            await pg.click("#back"); await pg.click('.seg-view button[data-view="songs"]'); await pg.wait_for_timeout(200)
            await pg.fill("#q", "good life live"); await pg.wait_for_timeout(250)
            await pg.click("#list .row >> nth=0"); await pg.wait_for_timeout(200)
            await pg.screenshot(path=os.path.join(a.shots, f"06_detailkarte_{sfx}.png"))
            await ctx.close()
        check("Screenshots hell und dunkel erstellt (Hauptansicht, Suche, Filter, Interpreten, Detailkarte)", True, a.shots)

        # ---------- Einstellungsseite
        State.current = "A"
        ctx = await new_ctx()
        pg = await open_page(ctx)
        num = lambda t: int(re.match(r"[\d.]+", t.strip()).group(0).replace(".", ""))
        async def setting(key, val):
            await pg.click(f'[data-setting="{key}"] button[data-value="{val}"]'); await pg.wait_for_timeout(80)
        await pg.click("#setbtn"); await pg.wait_for_timeout(200)
        logos = await pg.evaluate("""() => { const h = document.querySelector('img.logo'); const m = document.querySelector('#settings .logo-mask');
            const cs = getComputedStyle(m); const mi = cs.webkitMaskImage || cs.maskImage;
            return [[h.getAttribute('src'), h.complete && h.naturalWidth > 0], [mi.includes('logo-maske.png'), m.offsetWidth > 40]]; }""")
        mask_ok = await pg.evaluate("fetch('logo-maske.png').then(r => r.ok)")
        n_cards = await pg.evaluate("document.querySelectorAll('#settings details.acc').length")
        all_closed = await pg.evaluate("[...document.querySelectorAll('#settings details.acc')].every(d => !d.open)")
        check("Einstellungen: Seite öffnet über das Zahnrad, 5 zugeklappte Karten (inkl. GitHub-Verbindung), App-Logo im Kopf, DB-42-Logo in den Einstellungen",
              await pg.is_visible("#settings") and n_cards == 5 and all_closed and logos == [["app-logo.png", True], [True, True]] and mask_ok, f"{n_cards} Karten, Logos {logos}")
        await pg.screenshot(path=os.path.join(a.shots, "10_einstellungen_hell.png"))
        await pg.click("#settings details.acc >> nth=0 >> summary"); await pg.wait_for_timeout(100)
        opened = await pg.evaluate("document.querySelector('#settings details.acc').open")
        check("Karte 'Anzeige' klappt beim Antippen auf", opened)
        await pg.screenshot(path=os.path.join(a.shots, "10b_einstellungen_anzeige_offen.png"))
        await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = true)")
        info = await pg.evaluate("[...document.querySelectorAll('.info dd')].map(d => d.textContent)")
        check("Einstellungen: Listen-Info (Stand, Songs, zuletzt geprüft, Version) und App-Version",
              info[0] == "23.10.2025" and info[1] == "5.700" and info[2] != "noch nie" and info[3] == A["version"] and await pg.text_content("#i-app") == "test", info)
        fs0 = await pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.sample')).fontSize)")
        await setting("font", "gross"); fs1 = await pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.sample')).fontSize)")
        await setting("font", "sehrgross"); fs2 = await pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.sample')).fontSize)")
        check("Schriftgröße normal → groß → sehr groß", fs0 < fs1 < fs2, f"{fs0} → {fs1} → {fs2} px")
        await pg.screenshot(path=os.path.join(a.shots, "11_einstellungen_sehr_gross.png"))
        await setting("font", "normal")
        await setting("theme", "dunkel"); bg_d = await pg.evaluate("getComputedStyle(document.body).backgroundColor")
        await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = false); document.querySelector('#settings').scrollTop = 0")
        await pg.screenshot(path=os.path.join(a.shots, "10_einstellungen_dunkel.png"))
        await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = true)")
        await setting("theme", "hell"); bg_h = await pg.evaluate("getComputedStyle(document.body).backgroundColor")
        check("Hell/Dunkel fest einstellbar (unabhängig vom System)", bg_d == "rgb(29, 27, 22)" and bg_h == "rgb(243, 242, 238)", f"dunkel {bg_d}, hell {bg_h}")
        accents = {}; logo_cols = {}
        for pal in ("zeche", "blau", "gruen", "petrol", "bordeaux", "orange", "violett", "graphit"):
            await setting("palette", pal)
            accents[pal] = await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--accent').trim()")
            logo_cols[pal] = await pg.evaluate("getComputedStyle(document.querySelector('#settings .logo-mask')).backgroundColor")
            if pal in ("blau", "bordeaux", "orange"):
                await pg.evaluate("document.querySelector('#settings').scrollTop = 0")
                await pg.screenshot(path=os.path.join(a.shots, f"16_logo_farbwelt_{pal}.png"), clip={"x": 0, "y": 0, "width": 390, "height": 120})
        check("Farbwelt: 8 Paletten mit unterschiedlicher Akzentfarbe", len(set(accents.values())) == 8, accents)
        check("DB-42-Logo in den Einstellungen nimmt die Farbe der Farbwelt an", len(set(logo_cols.values())) == 8, logo_cols)
        await setting("palette", "zeche"); await setting("theme", "auto")
        await setting("sort", "artist")
        await pg.click("#set-close"); await pg.wait_for_timeout(200)
        first = await pg.evaluate("[...document.querySelectorAll('#list .row .sub')].slice(0,3).map(e => e.textContent.split(' · ')[0])")
        await pg.reload(); await pg.wait_for_function("window.__ready === true")
        kept = await pg.evaluate("[window.__ml.SET.sort, window.__ml.SET.palette, document.documentElement.dataset.palette]")
        check("Sortierung beim Start = Interpret, Einstellungen bleiben nach Neuladen erhalten",
              first and pnorm(first[0])[:1] == "a" and kept == ["artist", "zeche", "zeche"], f"{first}, {kept}")
        await pg.click("#setbtn"); await pg.evaluate("document.querySelectorAll('#settings details').forEach(d => d.open = true)"); await setting("sort", "song")
        for mode, q, scope in (("anfang", "moun", "all"), ("anfang", "ounta", "all"), ("ganz", "mountain", "all"), ("ganz", "moun", "all")):
            await setting("match", mode); await pg.click("#set-close")
            got = await search(pg, q, scope); exp = ref.count(q, scope, mode=mode)
            check(f"Suchverhalten '{mode}': '{q}'", got == exp, f"erwartet {exp}, App {got}")
            await pg.click("#setbtn")
        await setting("match", "teil")
        await pg.click("#set-accents"); await pg.click("#set-close")
        g1 = await search(pg, "beyonce"); g2 = await search(pg, "beyoncé")
        check("Akzente beachten: 'beyonce' findet nicht mehr 'Beyoncé', 'beyoncé' schon",
              g1 == ref.count("beyonce", strict=True) and g2 == ref.count("beyoncé", strict=True) and g2 > 0 and g1 == 0, f"beyonce {g1}, beyoncé {g2}")
        await pg.click("#setbtn"); await pg.click("#set-accents")
        await setting("density", "kompakt"); await pg.click("#set-close")
        await search(pg, "")
        comp = await pg.evaluate("[document.querySelectorAll('#list .row.compact').length, document.querySelector('#list .row').offsetHeight]")
        await pg.screenshot(path=os.path.join(a.shots, "12_trefferanzeige_kompakt.png"))
        await pg.click("#setbtn"); await setting("density", "ausfuehrlich"); await pg.click("#set-close"); await pg.wait_for_timeout(100)
        full_h = await pg.evaluate("document.querySelector('#list .row').offsetHeight")
        check("Trefferanzeige kompakt: Zeilen in einer Zeile, niedriger als ausführlich", comp[0] > 0 and comp[1] < full_h, f"kompakt {comp[1]} px, ausführlich {full_h} px")
        # Zuletzt gesucht
        await pg.fill("#q", "hornsby"); await pg.press("#q", "Enter"); await pg.wait_for_timeout(150)
        await pg.fill("#q", "gunners dream"); await pg.press("#q", "Enter"); await pg.wait_for_timeout(150)
        await pg.fill("#q", ""); await pg.wait_for_timeout(200)
        chips = await pg.eval_on_selector_all("#recent button", "e => e.map(x => x.textContent)")
        await pg.screenshot(path=os.path.join(a.shots, "13_zuletzt_gesucht.png"))
        await pg.click("#recent button >> nth=1"); await pg.wait_for_timeout(200)
        q_after = await pg.input_value("#q")
        await pg.click("#setbtn")
        lst = await pg.eval_on_selector_all("#recent-list li", "e => e.map(x => x.textContent)")
        await pg.click("#set-recent-clear")
        lst2 = await pg.eval_on_selector_all("#recent-list li", "e => e.map(x => x.textContent)")
        check("Zuletzt gesucht: Chips unter dem Suchfeld, antippen sucht erneut, Verlauf löschen",
              chips[:2] == ["gunners dream", "hornsby"] and q_after == "hornsby" and lst[:2] == ["gunners dream", "hornsby"] and lst2 == [], f"{chips} → {q_after}; gelöscht: {lst2}")
        # Prüfen und neu laden
        await pg.click("#set-check"); await pg.wait_for_function("document.querySelector('#set-status').textContent !== 'Prüfe …'")
        st1 = await pg.text_content("#set-status")
        State.current = "B"
        await pg.click("#set-check"); await pg.wait_for_function("!document.querySelector('#set-status').textContent.endsWith('…')")
        st2 = await pg.text_content("#set-status"); cnt2 = await pg.text_content("#i-count")
        st3 = [await pg.is_disabled("#set-reload"), await pg.text_content("#set-reload-hint")]
        await ctx.set_offline(True)
        await pg.click("#set-check"); await pg.wait_for_timeout(200)
        st4 = await pg.text_content("#set-status")
        await ctx.set_offline(False)
        check("'Auf neue Listen prüfen' ohne GitHub-Verbindung: aktuell / neue Liste / offline",
              st1 == "Beide Listen sind aktuell (Songs: Stand 23.10.2025, Konzerte: Stand 23.10.2025)." and st2 == "Neue Songliste geladen · Stand 15.01.2026 · 5.703 Songs" and cnt2 == "5.703" and st4.startswith("Keine Internetverbindung"),
              f"'{st1}' | '{st2}' | '{st4}'")
        check("'Neue Listen holen' ist ausgegraut, solange die Prüfung nichts Neues gefunden hat",
              st3[0] and st3[1].startswith("„Neue Listen holen“ wird aktiv"), st3)
        await pg.click("#set-defaults")
        d_ok = await pg.evaluate("JSON.stringify(window.__ml.SET)")
        check("'Alle Einstellungen zurücksetzen'", json.loads(d_ok) == {"font": "normal", "theme": "auto", "palette": "zeche", "sort": "song", "match": "teil", "accents": True, "density": "ausfuehrlich", "recent": True}, d_ok)
        await pg.click("#set-close")
        # Hilfe
        await pg.click("#helpbtn"); await pg.wait_for_timeout(150)
        hc = await pg.evaluate("[document.querySelectorAll('#help details.acc').length, document.querySelector('#help details.acc').open, document.querySelector('#help img.page-logo').getAttribute('src'), document.querySelector('#i-app').textContent]")
        await pg.screenshot(path=os.path.join(a.shots, "15_hilfe.png"))
        await pg.click("#help details.acc >> nth=2 >> summary"); await pg.wait_for_timeout(100)
        await pg.screenshot(path=os.path.join(a.shots, "15b_hilfe_filter_offen.png"))
        await pg.click("#help-close"); await pg.wait_for_timeout(100)
        check("Hilfe: eigener Knopf neben dem Zahnrad, 9 Themen als Karten, erstes offen, App-Version, schließt wieder",
              hc[0] == 9 and hc[1] and hc[2] == "app-logo.png" and hc[3] == "test" and not await pg.is_visible("#help"), hc)
        await ctx.close()
        State.current = "A"

        # ---------- GitHub-Verbindung: beide Knöpfe starten wirklich den Lauf (nachgebaute GitHub-API)
        ghd, ghport = serve_gh()
        State.current = "A"
        ctx = await new_ctx("dark"); pg = await open_page(ctx)
        await pg.evaluate(f"""() => {{ localStorage.setItem('musikliste-github-api', 'http://127.0.0.1:{ghport}');
                                      localStorage.setItem('musikliste-github-poll', '40'); }}""")
        await pg.click("#setbtn"); await pg.wait_for_timeout(100)
        hint0 = await pg.text_content("#set-gh-hint")
        await pg.click("#acc-github summary")
        await pg.evaluate("document.querySelector('#set-check').closest('details').open = true")
        guess = await pg.evaluate("[window.__ml.ghRepoGuess('db42crq.github.io', '/Musikliste-k5bqus/'), window.__ml.ghRepoGuess('127.0.0.1', '/')]")
        check("GitHub: Repository wird aus der Pages-Adresse erkannt", guess == ["db42crq/Musikliste-k5bqus", ""], guess)
        await pg.fill("#gh-repo", "db/musikliste"); await pg.fill("#gh-token", "falsch")
        await pg.click("#gh-save"); await pg.wait_for_function("!document.querySelector('#gh-status').textContent.endsWith('…')")
        bad = await pg.text_content("#gh-status"); bad_saved = await pg.evaluate("localStorage.getItem('musikliste-github')")
        await pg.fill("#gh-token", "gut")
        await pg.click("#gh-save"); await pg.wait_for_function("!document.querySelector('#gh-status').textContent.endsWith('…')")
        good = await pg.text_content("#gh-status"); gstate = await pg.text_content("#gh-state")
        tok_field = await pg.input_value("#gh-token"); hint1 = await pg.text_content("#set-gh-hint")
        await pg.screenshot(path=os.path.join(a.shots, "16_github_verbindung.png"))
        check("GitHub: falscher Schlüssel wird abgelehnt und nicht gespeichert, richtiger gespeichert",
              bad.startswith("Nicht gespeichert: Der GitHub-Schlüssel ist ungültig") and bad_saved is None
              and good == "Gespeichert. Die Verbindung zu db/musikliste funktioniert." and gstate == "Verbunden mit db/musikliste"
              and tok_field == "" and hint0.startswith("Ohne GitHub-Verbindung") and hint1 == "", f"{bad} | {good} | {gstate}")

        async def press(btn):
            await pg.click(btn)
            await pg.wait_for_function("!document.querySelector('#set-status').textContent.endsWith('…') && !document.querySelector('#set-check').disabled", timeout=20000)
            return await pg.text_content("#set-status")

        GH.onedrive_new = False; GH.dispatches.clear()
        c1 = await press("#set-check")
        check("'Auf neue Listen prüfen' startet einen Nur-prüfen-Lauf: OneDrive unverändert",
              c1 == "Beide Listen sind aktuell (Songs: Stand 23.10.2025, Konzerte: Stand 23.10.2025). In OneDrive liegt nichts Neueres."
              and GH.dispatches[-1] == {"ref": "main", "inputs": {"nur_pruefen": "true"}, "return_run_details": True}, f"{c1} | {GH.dispatches}")
        dis1 = await pg.is_disabled("#set-reload")
        GH.onedrive_new = True
        c2 = await press("#set-check"); n2 = await pg.text_content("#i-count")
        en1 = not await pg.is_disabled("#set-reload")
        await pg.reload(); await pg.wait_for_function("window.__ready === true")
        await pg.click("#setbtn"); await pg.evaluate("document.querySelector('#set-check').closest('details').open = true")
        en2 = not await pg.is_disabled("#set-reload")
        check("'Neue Listen holen' wird erst aktiv, wenn eine neue Liste gefunden wurde, auch nach Neustart",
              dis1 and en1 and en2, [dis1, en1, en2])
        check("'Auf neue Listen prüfen' meldet neue Liste in OneDrive, lädt aber noch nichts",
              c2 == "In OneDrive liegt eine neue Songliste. Tippe auf „Neue Listen holen“." and n2 == "5.700" and State.current == "A", f"{c2} | {n2}")
        await pg.screenshot(path=os.path.join(a.shots, "17_neue_liste_in_onedrive.png"))
        h1 = await press("#set-reload"); n3 = await pg.text_content("#i-count"); stand3 = await pg.text_content("#stand")
        check("'Neue Listen holen' startet den Lauf, wartet auf die neue Liste und lädt sie aufs Gerät",
              h1 == "Neue Songliste geladen · 5.703 Songs · Stand 15.01.2026" and n3 == "5.703" and "5.703" in stand3
              and GH.dispatches[-1] == {"ref": "main", "inputs": {}, "return_run_details": True}, f"{h1} | {n3} | {GH.dispatches[-1]}")
        await pg.screenshot(path=os.path.join(a.shots, "18_neue_liste_geholt.png"))
        dis2 = await pg.is_disabled("#set-reload")
        check("Nach dem Holen ist 'Neue Listen holen' wieder ausgegraut", dis2)
        GH.onedrive_new = False
        GH.legacy = True
        c3 = await press("#set-check"); GH.legacy = False
        check("Ältere GitHub-API ohne Lauf-Nummer: der gestartete Lauf wird trotzdem gefunden",
              c3 == "Beide Listen sind aktuell (Songs: Stand 15.01.2026, Konzerte: Stand 23.10.2025). In OneDrive liegt nichts Neueres.", c3)
        GH.old_wf = True
        w1 = await press("#set-check"); GH.old_wf = False
        GH.branch = "master"
        w2 = await press("#set-check"); GH.branch = "main"
        check("Alte Workflow-Datei wird klar gemeldet, anderer Standard-Branch funktioniert",
              w1.startswith("Die Workflow-Datei auf GitHub ist noch die alte") and "HTTP 422" in w1 and "nichts Neueres" in w2, f"{w1} | {w2}")
        GH.fail = True
        await pg.evaluate("localStorage.setItem('musikliste-neu-verfuegbar', '1')"); await pg.click("#setbtn") if not await pg.is_visible("#settings") else None
        await pg.click("#set-close"); await pg.click("#setbtn")
        f1 = await press("#set-reload"); GH.fail = False
        f1b = not await pg.is_disabled("#set-reload")
        GH.token = "neu"
        f2 = await press("#set-check"); GH.token = "gut"
        await ctx.set_offline(True)
        f3 = await pg.click("#set-reload") or await pg.text_content("#set-status")
        check("Nach fehlgeschlagenem Holen bleibt der Knopf aktiv (nochmal versuchen)", f1b)
        await ctx.set_offline(False)
        check("Fehlerfälle: Lauf fehlgeschlagen / Schlüssel abgelaufen / offline, Liste bleibt",
              f1.startswith("Der GitHub-Lauf ist fehlgeschlagen") and f2.startswith("Der GitHub-Schlüssel ist ungültig oder abgelaufen")
              and f3.startswith("Keine Internetverbindung") and await pg.text_content("#i-count") == "5.703", f"{f1} | {f2} | {f3}")
        leaked = [x for x in GH.seen_auth if x and x not in ("Bearer gut", "Bearer falsch")]
        await pg.evaluate("document.querySelector('#acc-github').open = true")
        await pg.click("#gh-remove"); await pg.wait_for_timeout(100)
        rm = [await pg.text_content("#gh-state"), await pg.evaluate("localStorage.getItem('musikliste-github')")]
        check("GitHub: Schlüssel geht nur an die GitHub-API, Verbindung lässt sich entfernen",
              not leaked and rm == ["Nicht verbunden", None], f"{leaked} | {rm}")
        await ctx.close(); ghd.shutdown()
        State.current = "A"
        # Paletten-Uebersicht (Screenshots)
        for scheme in ("light", "dark"):
            ctx = await new_ctx(scheme); pg = await open_page(ctx)
            await pg.fill("#q", "great"); await pg.wait_for_timeout(250)
            for pal in ("zeche", "blau", "bordeaux", "orange"):
                await pg.evaluate("(p) => { document.documentElement.dataset.palette = p; }", pal)
                await pg.wait_for_timeout(60)
                await pg.screenshot(path=os.path.join(a.shots, f"14_farbwelt_{pal}_{'hell' if scheme == 'light' else 'dunkel'}.png"))
            await ctx.close()

        # ---------- Layout
        lay = []
        for w in (320, 375, 390, 430):
            ctx = await new_ctx(width=w)
            pg = await open_page(ctx)
            await pg.click("#filterbtn"); await pg.fill("#q", "the"); await pg.wait_for_timeout(250)
            m = await pg.evaluate("""() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth,
                fs: Math.min(...[...document.querySelectorAll('input')].map(i => parseFloat(getComputedStyle(i).fontSize))),
                tap: Math.min(...[...document.querySelectorAll('button')].filter(b => b.offsetParent).map(b => b.getBoundingClientRect().height))})""")
            lay.append((w, m))
            if w == 320:
                await pg.screenshot(path=os.path.join(a.shots, "07_breite_320.png"))
            await ctx.close()
        check("Layout: kein horizontaler Überlauf bei 320/375/390/430 px", all(m["sw"] <= m["iw"] for _, m in lay), [(w, m["sw"], m["iw"]) for w, m in lay])
        check("Eingabefelder ≥ 16 px, Touch-Ziele ≥ 48 px", all(m["fs"] >= 16 and m["tap"] >= 47.5 for _, m in lay), [(w, m["fs"], round(m["tap"], 1)) for w, m in lay])

        # ---------- Offline
        ctx = await new_ctx()
        pg = await open_page(ctx)
        await pg.wait_for_function("navigator.serviceWorker && navigator.serviceWorker.controller !== null || (navigator.serviceWorker.ready.then(() => true))")
        await pg.evaluate("navigator.serviceWorker.ready")
        await pg.reload(); await pg.wait_for_function("window.__ready === true")
        sw_ok = await pg.evaluate("!!navigator.serviceWorker.controller")
        await ctx.set_offline(True)
        await pg.reload(); await pg.wait_for_function("window.__ready === true", timeout=10000)
        n_off = await search(pg, "hornsby bruce")
        st_off = await pg.text_content("#stand")
        check("Offline: Seite neu geladen ohne Netz, Suche funktioniert", sw_ok and n_off == ref.count("hornsby bruce") and "5.700" in st_off, f"Service Worker aktiv: {sw_ok}, Treffer {n_off}, '{st_off}'")
        await pg.screenshot(path=os.path.join(a.shots, "08_offline_suche.png"))
        await ctx.close()

        # ---------- Aktualisierung A -> B, Abbruch, offline
        State.current = "A"; State.abort = False
        ctx = await new_ctx()
        pg = await open_page(ctx)
        vA = await pg.evaluate("JSON.parse(localStorage.getItem('musikliste-meta')).version")
        State.current = "B"; State.abort = True
        await pg.reload(); await pg.wait_for_function("window.__updateChecked === true")
        await pg.wait_for_timeout(500)
        stA = await pg.text_content("#stand"); nA = await search(pg, "neuer testsong")
        check("Download bricht mittendrin ab: alte Liste bleibt aktiv, keine Fehlermeldung", "5.700" in stA and nA == 0 and not await pg.is_visible("#toast"), stA)
        State.abort = False
        await pg.fill("#q", ""); await pg.reload(); await pg.wait_for_function("window.__updateChecked === true")
        await pg.wait_for_selector("#toast:not([hidden])", timeout=5000)
        toast = await pg.text_content("#toast")
        await pg.screenshot(path=os.path.join(a.shots, "09_banner_neue_liste.png"))
        nB = await search(pg, "neuer testsong")
        stB = await pg.text_content("#stand")
        vB = await pg.evaluate("JSON.parse(localStorage.getItem('musikliste-meta')).version")
        caches_ = await pg.evaluate("caches.keys()")
        check("Neue Version B: Banner 'Neue Songliste geladen · Stand 15.01.2026', Suche findet die 3 neuen Zeilen",
              toast == "Neue Songliste geladen · Stand 15.01.2026" and nB == 3 and "5.703" in stB and vA != vB,
              f"Banner '{toast}', Kopf '{stB}', Treffer {nB}, version {vA} → {vB}")
        check("Alte Daten-Caches werden gelöscht", sum(1 for k in caches_ if k.startswith("musikliste-daten-")) == 1, caches_)
        await ctx.set_offline(True)
        await pg.reload(); await pg.wait_for_function("window.__ready === true")
        nOff = await search(pg, "neuer testsong")
        check("Netz aus nach Update: App läuft mit gespeicherter Version B weiter", nOff == 3 and "5.703" in await pg.text_content("#stand"))
        await ctx.close()

        # ---------- Leistung: 70.000 synthetische Zeilen
        State.current = "P"
        perf = {}
        for label, throttle in (("ohne Drosselung", 1), ("CPU 4× gedrosselt (≈ älteres iPhone)", 4)):
            ctx = await new_ctx()
            pg = await ctx.new_page()
            cdp = await ctx.new_cdp_session(pg)
            await cdp.send("Emulation.setCPUThrottlingRate", {"rate": throttle})
            await pg.goto(url); await pg.wait_for_function("window.__ready === true", timeout=60000)
            n = await pg.evaluate("window.__ml.N")
            load = await pg.evaluate("window.__loadMs"); build = await pg.evaluate("window.__buildMs")
            times = {}
            for q in ("love", "the", "hornsby bruce", "great divide", "e", "zzzz", "gunners dream live"):
                ms = await pg.evaluate("""(q) => { const S = window.__ml.S; S.q = q; let best = 1e9;
                    for (let k = 0; k < 5; k++) { const t = performance.now(); window.__ml.search(); best = Math.min(best, performance.now() - t); }
                    return best; }""", q)
                times[q] = round(ms, 1)
            await pg.evaluate("window.__ml.S.q = ''")
            await pg.fill("#q", "great"); await pg.wait_for_timeout(300)
            ui = await pg.evaluate("window.__lastSearchMs")
            perf[label] = {"zeilen": n, "ladezeit_ms": round(load), "index_ms": round(build), "suche_ms": times, "max_ms": max(times.values())}
            await ctx.close()
        p1 = perf["ohne Drosselung"]; p4 = perf["CPU 4× gedrosselt (≈ älteres iPhone)"]
        check("Leistung: Suche bei 70.000 Zeilen < 100 ms", p1["zeilen"] == 70000 and p1["max_ms"] < 100 and p4["max_ms"] < 100,
              f"max {p1['max_ms']} ms (gedrosselt {p4['max_ms']} ms)")
        check("Leistung: Ladezeit bei 70.000 Zeilen < 1,5 s", p1["ladezeit_ms"] < 1500, f"{p1['ladezeit_ms']} ms (gedrosselt {p4['ladezeit_ms']} ms)")
        json.dump(perf, open(os.path.join(W, "perf.json"), "w"), ensure_ascii=False, indent=1)
        errors[:] = [e for e in errors if "ERR_CONTENT_LENGTH_MISMATCH" not in e  # absichtlicher Abbruch-Test
                     and "status of 401" not in e and "status of 422" not in e]                          # absichtlich falscher GitHub-Schlüssel
        check("Keine JavaScript-Fehler in der Konsole (außer abgebrochenem Download und falschem Schlüssel, beides absichtlich)", not errors, errors[:5])
        await browser.close()
    httpd.shutdown()
    json.dump(RESULTS, open(os.path.join(W, "app_results.json"), "w"), ensure_ascii=False, indent=1)
    ok = sum(r["ok"] for r in RESULTS)
    print(f"\n{ok}/{len(RESULTS)} bestanden")
    return 0 if ok == len(RESULTS) else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-a", required=True, help="Ordner mit data.json und version.json (Version A)")
    ap.add_argument("--csv", required=True)
    ap.add_argument("--work", default="/tmp/mlapp")
    ap.add_argument("--shots", default=os.path.join(HERE, "screenshots"))
    ap.add_argument("--chrome", default=None)
    a = ap.parse_args()
    sys.exit(asyncio.run(main_async(a)))


if __name__ == "__main__":
    main()
