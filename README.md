# Musikliste

Web-App (PWA) für das iPhone: Die Songliste aus der CD-Datenbank durchsuchen, schnell und auch ohne Internet.
Die Liste kommt automatisch aus OneDrive: Ein GitHub-Lauf holt alle 6 Stunden die Export-Datei,
baut daraus `data.json` und veröffentlicht die App auf GitHub Pages.

Inbetriebnahme Schritt für Schritt: **ANLEITUNG_DENNIS.md**. Bedienung für das iPhone: **ANLEITUNG_VATER.md**.

## Aufbau

```
site/                       die App (wird auf GitHub Pages veröffentlicht)
  index.html app.js style.css sw.js manifest.webmanifest icon-180/192/512.png
  konzerte.js               Bereich „Konzerte“ (Suche, Filter, Liste, Detailkarte)
  data.json version.json    entstehen im Lauf (nicht von Hand bearbeiten)
  app-logo.png              App-Logo oben links und in der Hilfe (einfach durch eine eigene Datei gleichen Namens ersetzen)
  konzerte.json konzerte-version.json   Konzertliste, entsteht im Lauf
  logo-maske.png            DB-42-Logo als Form (nur in den Einstellungen), wird in der Farbe der Farbwelt eingefärbt
tools/
  fetch_pdf.py              holt die Datei aus OneDrive (Ordner- oder Datei-Link), vergleicht SHA-256 mit state.json
  fetch_konzerte.py         holt JUKEBOX_Konzerte.csv aus demselben Ordner (nutzt fetch_pdf.py), Vergleich mit state_konzerte.json
  build_konzerte.py         CSV → konzerte.json + konzerte-version.json, mit Prüfung
  build_data.py             PDF/CSV/XLSX → data.json + version.json + parse_report.md, mit Qualitätstor
  prepare_site.py           kopiert site/ nach _site/ und trägt Versionen in sw.js ein
  make_icons.py             erzeugt die Icons (Pillow)
tests/                      Abnahmetests (Parser, Downloader gegen lokalen Mock-Server, Playwright)
manual/                     Notlösung: liste.pdf hier ablegen, dann wird OneDrive nicht gefragt
.github/workflows/update.yml  der automatische Lauf "Liste aktualisieren"
state.json                  SHA-256 und Version der zuletzt veröffentlichten Liste (Startwert leer)
state_konzerte.json         dasselbe für die Konzertliste (entsteht im Lauf)
heartbeat.txt               entsteht im Lauf, höchstens alle 30 Tage aktualisiert
```

## Ablauf des Laufs

1. `fetch_pdf.py` lädt die Datei über das Secret `ONEDRIVE_PDF_URL` (Ordner: neueste Datei; Datei-Link: drei Varianten).
2. SHA-256 gleich wie in `state.json` → Ende, nichts wird veröffentlicht.
3. Geändert → `build_data.py` parst und prüft das Qualitätstor. Fehler → Lauf rot, alte Liste bleibt online, `parse_report` hängt am Lauf.
4. Bestanden → Commit von `state.json`, `site/data.json`, `site/version.json`, Deployment auf Pages.
5. Heartbeat: höchstens alle 30 Tage ein Commit von `heartbeat.txt`, damit GitHub den Zeitplan nicht abschaltet.

Auslöser: Zeitplan `17 */6 * * *` (UTC), Knopf „Run workflow“ (mit Option „neu bauen“), Änderungen an `site/`, `tools/`, `manual/` oder der Workflow-Datei.

## Lokal ausführen

```bash
pip install pymupdf pdfplumber openpyxl
python tools/build_data.py --pdf datei.pdf --out site/
python tools/build_data.py --csv datei.csv --stand 2025-10-23 --out site/
python tools/prepare_site.py site _site && python -m http.server -d _site 8000
```

Tests (brauchen zusätzlich `reportlab pyyaml playwright` und Chromium):

```bash
python tests/test_pipeline.py --pdf Musikliste_Testdatei.pdf --csv Musikliste_Testdatei.csv --work /tmp/mltest
python tests/test_konzerte.py --data-a /tmp/mltest/pdf        # optional --csv JUKEBOX_Konzerte.csv
python tests/test_app.py --data-a /tmp/mltest/pdf --csv Musikliste_Testdatei.csv --work /tmp/mlapp --shots tests/screenshots
```

## Annahmen

Wo das Konzept offen war, gilt die einfachste robuste Wahl:

1. **Versionskennung:** `version` ist in `version.json` **und** `data.json` die ersten 12 Zeichen des SHA-256 der Quelldatei (Abschnitt 9 hat Vorrang vor dem Beispiel in Abschnitt 5). Das Datum steht zusätzlich als `datenstand` (JJJJ-MM-TT) und `stand` (TT.MM.JJJJ).
2. **Daten liegen im Repository:** `site/data.json` und `site/version.json` werden zusammen mit `state.json` committet. So kann ein Lauf, der nur durch eine Code-Änderung ausgelöst wird, die App ohne neuen Download veröffentlichen. Ist noch keine `data.json` da, baut jeder Lauf neu.
3. **Sortierung „Songtitel“** = Reihenfolge der PDF (die Liste des Vaters ist bereits so sortiert). Bei gleichen Songtiteln bleibt die PDF-Reihenfolge erhalten. Interpret-Sortierung: deutsche Sortierung des Rohtexts ohne führendes „The “; Jahr: neu → alt, ohne Jahr am Ende.
4. **Umlaute:** Suche nach „muller“, „müller“ und „mueller“ findet „Müller“ (Index enthält beide Schreibweisen). Zusätzlich gilt ø→o, æ→ae, œ→oe, ł→l.
5. **Jahresfilter:** Mehrere Jahrzehnte werden mit ODER verknüpft; „von–bis“ gilt zusätzlich (UND). Jahrzehnt-Chips 50er bis 2020er; ältere Jahre sind über „von–bis“ erreichbar.
6. **Interpreten-Ansicht:** Das Suchfeld filtert dort die Interpreten-Namen, der Buchstabe bezieht sich auf den Interpreten. „Mehr von diesem Interpreten“ öffnet die Songs des Interpreten; „Zurück“ führt dorthin, wo man herkam (Suche bleibt erhalten).
7. **Kaputte Zeichen:** Entfernt werden U+FFFD, Kästchen/geometrische Zeichen U+25A0–U+25FF (das „□“ in der Testdatei), Private-Use-, Steuer- und Formatzeichen.
8. **Überlaufender Text in der Jahr-Spalte:** In der Jahr-Spalte gilt nur eine vierstellige Zahl als Jahr; andere Wörter dort gehören zum Album (Parser-Verfeinerung nach Test mit synthetischer PDF).
9. **Qualitätstor zusätzlich:** jede Seite hat den Spaltenkopf; Seitenfuß „Seite N von M“ vollständig; die letzte Seite darf weniger als 25 Zeilen haben; Stand-Datum muss gefunden werden; im Lauf mindestens 100 Zeilen (schützt vor leeren Dateien).
10. **Datei-Link-Varianten** akzeptieren außer PDF (> 100 KB, mit `%%EOF` am Ende, sonst gilt der Download als abgebrochen) auch CSV (Kopfzeile mit Songtitel/Interpret) und XLSX.
11. **Neues OneDrive-Verfahren (nach dem ersten Echtlauf ergänzt):** Das alte API `api.onedrive.com/v1.0/shares` antwortet bei privaten Konten mit 401 (`UnauthenticatedVroomException`). Darum holt `fetch_pdf.py` wie die OneDrive-Webseite ein anonymes Sitzungs-Token (`api-badgerp.svc.ms`) und fragt `my.microsoftpersonalcontent.com/_api/v2.0/shares/u!…` ab: beim Ordner-Link zuerst, beim Datei-Link als zusätzliche Variante V4. Das Token wird nie ausgegeben. Es ist kein offiziell dokumentierter Weg; ändert Microsoft ihn, bleibt die Notlösung `manual/liste.pdf`.
12. **Ordner-Listing:** Download über `@content.downloadUrl` aus dem Listing, sonst über `drives/<id>/items/<id>/content`. Gibt das Listing keinen Ordner zurück, werden die drei Datei-Varianten probiert.
13. **Stand bei CSV/XLSX:** Änderungsdatum in OneDrive (Ordner-Listing), beim Datei-Link der `Last-Modified`-Kopf, sonst das Datum des Laufs.
14. **Fehlercodes:** Jede Log-Meldung hat einen Code (`[I..]` Info, `[W..]` Warnung, `[E..]` Fehler), erklärt in ANLEITUNG_DENNIS.md.
15. **Tippfehler-Vorschlag** („Meintest du …?“) ist eingebaut, weil er ohne Mehraufwand stabil lief.
16. **Referenzseiten 1452/1453:** Das Foto lag nicht vor. Die Testdatei bildet diese Seiten als Seite 1 und 2 nach. Die Referenz (`tests/referenz_seiten_1452_1453.json`) stammt aus der Test-CSV, mit der in der PDF sichtbaren Kürzung „raritie“; sie wird nur beim Entwickeln geprüft (`--reference`), nicht im Lauf.
17. **PDF vs. CSV:** Beide ergeben 5.700 Zeilen. 5.699 Zeilen sind identisch; in einer Zeile ist der Albumtitel in der PDF gekürzt („…oddities and raritie“), die CSV hat den vollen Text („…rarities“). Nach Konzept werden Kürzungen der PDF unverändert übernommen und nicht ergänzt.
18. **Service Worker:** Cache-Name `musikliste-app-<Commit>-<Datenversion>`; die Daten liegen in `musikliste-daten-<version>`, alte werden nach erfolgreichem Update gelöscht. Neue Daten lädt die App selbst (Abschnitt 9.2), auch beim Zurückkehren in die App.
20. **Einstellungen und Hilfe** sind eigene Seiten im Stil aufklappbarer Karten (Icon links, Pfeil rechts, Logo oben rechts, Zurück-Pfeil, Version unten). Einstellungen: Karten Anzeige, Suche, Zuletzt gesucht, Liste & Aktualisierung, darunter „Alle Einstellungen zurücksetzen“. Hilfe (Knopf „?“ neben dem Zahnrad): 6 Themen, das erste ist aufgeklappt. Inhalt der **Einstellungsseite (Zahnrad oben rechts):** Schriftgröße (normal/groß/sehr groß), Hell/Dunkel/Automatisch, Farbwelt (Zeche = Logo-Farben, Standard; außerdem Blau, Grün, Petrol, Bordeaux, Orange, Violett, Graphit), Sortierung beim Start, Suchverhalten (Teilwörter/Wortanfang/ganze Wörter, Akzente gleich behandeln an/aus), Trefferanzeige (ausführlich/kompakt), Listen-Info mit „zuletzt geprüft“, „Jetzt auf neue Liste prüfen“, „Offline-Daten neu laden“, Zuletzt gesucht (anzeigen/löschen), Hilfe mit App-Version. Alles wird nur auf dem Gerät gespeichert (localStorage).
21. **„Anzahl Treffer pro Seite“** entfällt: Die Liste lädt beim Scrollen fortlaufend (virtuelles Rendern), Seiten gibt es nicht. Stattdessen gibt es die kompakte Anzeige.
22. **Zuletzt gesucht** merkt sich bis zu 8 Suchen: nach Enter, beim Verlassen des Suchfelds, beim Öffnen eines Songs oder nach 2,5 s ohne Tippen (ab 2 Zeichen).
23. **Offener Filterbereich:** Der Kopf scrollt dann mit (nicht fixiert), damit die Treffer auf kleinen Bildschirmen erreichbar bleiben.
24. **App-Version** in der Hilfe = Commit des Laufs (von `prepare_site.py` eingetragen).
19. **Action-Versionen:** checkout@v5, setup-python@v6, upload-artifact@v4, configure-pages@v5, upload-pages-artifact@v4, deploy-pages@v4.
25. **Knöpfe mit GitHub-Verbindung:** „Auf neue Listen prüfen“ startet über die GitHub-API einen Lauf mit `nur_pruefen` (baut nichts) und liest das Ergebnis an zwei Schrittnamen ab; „Neue Listen holen“ startet den normalen Lauf und lädt danach die veröffentlichte Liste. Schlüssel = fein begrenztes Token (nur Actions dieses Repos), nur im localStorage des Geräts, nie im Repo (öffentliche Seite).
26. **Nur `Song-Liste.pdf`:** Im OneDrive-Ordner liegen weitere PDFs. fetch_pdf.py berücksichtigt nur die Datei `Song-Liste.pdf` (Groß-/Kleinschreibung egal), alle anderen werden ignoriert. Fehlt sie: `[E21]`, Exit 12. Anderer Name über die Umgebungsvariable `LISTE_DATEI` (Repo-Variable), `*` = alte Regel (neueste Datei).
27. **Konzerte:** eigener Datensatz mit eigener Version, damit jede Liste einzeln als „neu“ erkannt wird. Fehler bei den Konzerten blockieren die Songliste nicht. `tests/konzerte_beispiel.csv` enthält erfundene Daten; die echte CSV gehört nicht in dieses öffentliche Repo.
28. **Preis 0,00** heißt „kein Preis bekannt“: Anzeige „–“, im Preisfilter zählt er als 0 €.
29. **Namen der Konzerte:** „Nachname,Vorname“ wird als „Vorname Nachname“ gezeigt und nach Nachname sortiert; „Grey,JJ & Mofro“ wird „JJ Grey & Mofro“.
30. **„Am selben Abend“** = gleiches Datum und gleicher Konzertort.
31. **Jahresprüfung der Songliste:** erlaubt bis zum nächsten Kalenderjahr (vorher fest bis 2026).
32. **Stadt und Konzertort:** In der CSV steht „Stadt, Konzertort“. Die App trennt am ersten Komma; ohne Komma ist alles die Stadt. Ausnahmen stehen in `ORT_KORREKTUR` in `site/konzerte.js`. `konzerte.json` behält den ungeteilten Text. Das Feld „Konzertort“ sucht weiter im ganzen Text.
