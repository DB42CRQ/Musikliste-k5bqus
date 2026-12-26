# Musikliste: Komplette Anleitung für Dennis

Diese Anleitung führt vom Nullpunkt bis zum Alltag. Etwa 45 Minuten für die erste Einrichtung.
Am Ende hat dein Vater die App auf dem iPhone, und eine neue Liste kommt mit zwei Knopfdrücken (oder automatisch alle 6 Stunden).

**So hängt alles zusammen:** Vater legt die Liste in seinen OneDrive-Ordner „Musikliste“ → ein GitHub-Lauf holt sie (über den geheimen Link im Secret) und baut daraus die Daten → GitHub Pages stellt die App bereit → das iPhone lädt die Daten und speichert sie für offline.

> **Zwei goldene Regeln aus der Praxis**
> 1. Dateien immer per **Add file → Upload files** hochladen, **nie** Inhalt kopieren und in den GitHub-Editor einfügen. Beim Einfügen geht die Einrückung kaputt, und Python- und YAML-Dateien funktionieren dann nicht mehr (IndentationError, ungültiger Workflow).
> 2. Den OneDrive-Link nirgends hinschreiben außer ins Secret `ONEDRIVE_PDF_URL`. Er steht nie im Code und nie im Log.

---

## Teil A: OneDrive beim Vater vorbereiten

### A1. Ordner anlegen und erste Liste hineinlegen
1. Beim Vater <https://onedrive.live.com> öffnen (mit seinem Microsoft-Konto) → **Eigene Dateien**.
2. **+ Neu → Ordner**, Name: `Musikliste`.
3. Den Ordner öffnen und die aktuelle Liste (PDF-Export) hineinziehen. Sie muss **genau `Song-Liste.pdf`** heißen
   (Groß-/Kleinschreibung egal). Alle anderen Dateien im Ordner (CD-Liste, Konzertliste usw.) werden ignoriert.
   Anderer Name gewünscht: im Repo unter **Settings → Secrets and variables → Actions → Variables** eine Variable `LISTE_DATEI` anlegen (z. B. `Meine Liste.pdf`).

4. **Konzerte:** Die Datei `JUKEBOX_Konzerte.csv` muss im **selben Ordner** liegen, genau mit diesem Namen (Groß-/Kleinschreibung egal).
   Mehr ist nicht nötig: Derselbe Ordner-Link und dasselbe Secret gelten für beide Dateien.
   Anderer Name: Variable `KONZERTE_DATEI` anlegen (gleiche Stelle wie `LISTE_DATEI`).

### A2. Ordner teilen und Link kopieren
1. Zurück zu **Eigene Dateien**, beim Ordner `Musikliste` auf **Teilen** (bzw. Rechtsklick → Teilen).
2. Linkeinstellungen: **Jeder mit dem Link**, **Kann anzeigen** (nicht bearbeiten). Kein Ablaufdatum, kein Kennwort.
3. **Link kopieren**. Teile immer den **Ordner**, nicht die Datei: Dann bleibt der Link gleich, auch wenn später eine neue Datei hineinkommt.

### A3. Link prüfen
1. Ein **privates Browserfenster** öffnen (Edge: Strg+Umschalt+N, Chrome: Strg+Umschalt+N).
2. Link einfügen. Du musst den Ordner mit der PDF sehen, **ohne** Anmeldung.
   Fragt OneDrive nach einer Anmeldung: Freigabe aus A2 wiederholen.

---

## Teil B: GitHub einrichten (einmalig)

Wenn das Repository schon läuft (bei dir: `Musikliste-k5bqus`), überspringe B1 bis B3 und mach bei B4 weiter.

### B1. Konto und Repository
1. <https://github.com/signup> → kostenloses Konto.
2. **+ → New repository**, Name z. B. `musikliste-k5bqus`, **Public**, Haken bei **Add a README file**, **Create repository**.
   (Public ist für kostenloses Pages nötig. Der OneDrive-Link und der Schlüssel landen nicht darin.)

### B2. Pages einschalten
**Settings → Pages → Build and deployment → Source: GitHub Actions.** Gilt sofort.

### B3. Dateien hochladen
1. ZIP `musikliste-repo.zip` entpacken.
2. Im Repository **Add file → Upload files**, den **Inhalt** des Ordners `musikliste-repo` hineinziehen (`site`, `tools`, `tests`, `manual`, `state.json`, `README.md`, Anleitungen). **Commit changes**.
3. Die Workflow-Datei: Windows sperrt oder versteckt den Ordner `.github` beim Hochladen oft („Ordnerzugriff verweigert“). Deshalb so:
   - Gibt es im Repo noch keinen Ordner `.github`: **Add file → Create new file**, Name `.github/workflows/platzhalter.txt`, ein Wort hineinschreiben, Commit. Damit existiert der Ordner.
   - Dann im Repo in `.github` → `workflows` gehen, dort **Add file → Upload files** und die Datei `update.yml` (aus `upload_workflow/`) hineinziehen. Commit. (Den Platzhalter kannst du danach löschen.)
   - Gibt es `update.yml` schon: genauso hochladen, gleicher Name ersetzt die alte Datei.

### B4. Secret mit dem Link anlegen oder austauschen
1. **Settings → Secrets and variables → Actions**.
2. Neu: **New repository secret**, Name genau `ONEDRIVE_PDF_URL`, Wert = Link aus A2. **Add secret**.
   Austauschen: beim vorhandenen Secret auf den Stift (**Update**), neuen Link einfügen, speichern.
3. Nur den Link einfügen, ohne Leerzeichen oder Zeilenumbruch.
4. **Nur falls die Konzert-CSV einmal in einem anderen Ordner liegt:** diesen Ordner genauso freigeben (A2) und seinen Link als
   zweites Secret `ONEDRIVE_KONZERTE_URL` anlegen. Zurzeit **nicht nötig**, die CSV liegt im selben Ordner wie die Songliste.

### B5. Ersten Lauf starten
1. **Actions → Liste aktualisieren → Run workflow → Run workflow**.
   (Haken „Liste neu bauen“ erzwingt einen Neubau, auch wenn die Datei gleich ist.)
2. Nach 1 bis 3 Minuten: **grüner Haken** = gut. Rotes X = Teil F.
3. Im Log „Liste herunterladen“ steht `[I22]` mit dem gewählten Dateinamen, bei „Liste parsen“ `ERGEBNIS: OK, … Songs, Stand …`.

### B6. App-Adresse prüfen
1. **Settings → Pages**: „Your site is live at …“ (bei dir `https://db42crq.github.io/Musikliste-k5bqus/`).
2. Auf deinem Handy öffnen. Oben steht „Liste vom TT.MM.JJJJ · … Songs“. Kurz etwas suchen.

---

## Teil C: Schlüssel für die Knöpfe „Auf neue Listen prüfen“ und „Neue Listen holen“

Ohne Schlüssel sieht die App nur die zuletzt veröffentlichte Liste. Mit Schlüssel startet sie selbst den GitHub-Lauf und schaut direkt in OneDrive.

1. GitHub → Profilbild → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Name „Musikliste App“, Ablauf so lang wie möglich (Erinnerung im Kalender eintragen).
3. **Repository access: Only select repositories** → nur das Musikliste-Repo.
4. **Permissions → Repository permissions → Actions: Read and write.** Sonst nichts.
5. **Generate token**, Schlüssel kopieren (er wird nur einmal angezeigt). Am einfachsten per Nachricht an das Vater-iPhone schicken und dort kopieren, danach die Nachricht löschen.

Der Schlüssel kann nur Läufe dieses Repos starten und ansehen, nichts lesen oder ändern. Er liegt nur auf dem iPhone, nie im Repository.

---

## Teil D: App auf dem iPhone des Vaters einrichten

1. In **Safari** die App-Adresse aus B6 öffnen.
2. **Teilen** (Viereck mit Pfeil) → **Zum Home-Bildschirm** → **Hinzufügen**.
3. Die App **über das neue Symbol** öffnen (wichtig: das Symbol hat einen eigenen Speicher, getrennt von Safari).
4. Zahnrad → **GitHub-Verbindung**: Repository steht schon drin, Schlüssel einfügen → **Speichern und testen** → „Gespeichert. Die Verbindung … funktioniert.“
5. Zahnrad → **Liste & Aktualisierung → Auf neue Listen prüfen**. Nach etwa 1 Minute: „Beide Listen sind aktuell …“.
6. Schrift, Hell/Dunkel und Farbwelt nach Geschmack einstellen. **ANLEITUNG_VATER.pdf** ausdrucken und dazulegen.

---

## Teil E: Alltag

- **Neue Liste:** Vater speichert den neuen Export wieder als `Song-Liste.pdf` im Ordner (alte Datei ersetzen; den **Ordner** nie löschen, sonst ist der Link weg).
- **In der App:** **Auf neue Listen prüfen** (ca. 1 Minute). Die App sagt, ob die Songliste, die Konzertliste oder beide neu sind, dann wird **Neue Listen holen** aktiv. Antippen, nach 1 bis 3 Minuten steht „Neue Songliste geladen · …“ oder „Neue Konzertliste geladen · …“.
- **Automatisch:** Alle 6 Stunden schaut GitHub selbst nach. Die App lädt eine neue Liste beim nächsten Öffnen mit Internet.
- **Neue Konzerte:** `JUKEBOX_Konzerte.csv` im Ordner ersetzen. Der Rest läuft wie bei der Songliste, beide Knöpfe prüfen und holen beide Dateien.
- **Von Hand:** Actions → Liste aktualisieren → Run workflow.
- Schlägt ein Lauf fehl, bleibt die alte Liste online und du bekommst eine E-Mail von GitHub.
- **Schlüssel läuft ab:** App meldet „GitHub-Schlüssel ungültig oder abgelaufen“ → neuen Schlüssel (Teil C) erzeugen und in der App eintragen.
- **iPhone verloren:** Schlüssel auf GitHub löschen (Fine-grained tokens → Delete).
- **Updates von mir:** ZIP entpacken, Inhalt per **Upload files** in die oberste Ebene des Repos. Ändert sich `update.yml`, separat wie in B3 in `.github/workflows` hochladen.

---

## Teil F: Fehlersuche

So findest du die Meldungen: **Actions** → den roten Lauf anklicken → Job **aktualisieren** →
den roten Schritt aufklappen. Jede Meldung hat einen Code in eckigen Klammern, z. B. `[E30]`.
Den Bericht des Parsers findest du im Lauf ganz unten unter **Artifacts → parse_report**.

Der OneDrive-Link steht **nie** im Log. Du kannst Logs also gefahrlos weitergeben.

### Schritt „Liste herunterladen“ (fetch_pdf.py)

| Code | Bedeutung | Was tun |
|---|---|---|
| `[I05]` | Notlösung aktiv: `manual/liste.pdf` (oder .csv/.xlsx) wird benutzt, OneDrive wird nicht gefragt. | Normal, wenn gewollt. Sonst die Datei in `manual/` löschen. |
| `[I10]` | Link-Typ erkannt (`personal` = privates OneDrive, `sharepoint`, `unbekannt`), Host und Länge. | Nur Info. Länge hilft beim Vergleich mit dem kopierten Link. |
| `[W10]` | Host ist weder 1drv.ms/onedrive.live.com noch sharepoint.com. | Prüfen, ob wirklich ein OneDrive-Link im Secret steht. |
| `[E10]` | **Secret fehlt oder ist leer.** | B4 wiederholen. Name genau `ONEDRIVE_PDF_URL`. |
| `[E11]` | **Secret ist kein Link** (beginnt nicht mit `https://` oder enthält Leerzeichen). | Secret neu anlegen (gleicher Name, **Update**), nur den Link einfügen. |
| `[I20]` | Ergebnis des Ordner-Listings mit HTTP-Status und Antwortart. | Siehe Tabelle „Antwortarten“ unten. |
| `[I21]` | Ordner erkannt, Liste der Dateien mit Größe und Änderungsdatum. | Prüfen, ob die neueste Export-Datei dabei ist. |
| `[I22]` | Diese Datei wurde gewählt. Es zählt nur `Song-Liste.pdf` (Groß-/Kleinschreibung egal), alles andere im Ordner wird ignoriert. | Info. |
| `[E21]` | **Im Ordner fehlt `Song-Liste.pdf`.** Die Liste `[I21]` darüber zeigt, was drinliegt. | Datei genau so benennen (z. B. „Song Liste.pdf“ oder „Song-Liste (1).pdf“ zählt nicht). |
| `[I25]` | Anonymes Sitzungs-Token („Badger“) für das neue OneDrive-Verfahren erhalten. | Info. |
| `[W25]` | Token nicht erhalten (HTTP-Status dahinter). Dann bleiben nur die alten Wege, die bei vielen privaten Konten mit 401 scheitern. | Lauf später wiederholen. Bleibt es: Notlösung `manual/liste.pdf` und mir das Log schicken. |
| `[I26]` | 1drv.ms-Kurzlink aufgelöst, mit oder ohne „redeem-Code“. | Info. |
| `[W23]` / `[E22]` | Datei im Ordner gefunden, Download klappt nicht. | Lauf später wiederholen; bleibt es, Ordner neu freigeben. |
| `[I24]` | Kein Ordner-Listing möglich, Link wird als Datei-Link behandelt. | Normal bei einem Datei-Link. Bei einem Ordner-Link: siehe `[E30]`. |
| `[W30]` | Ein Versuch einer Variante ist fehlgeschlagen (Variante, Versuch x/3, HTTP-Status, Antwortart, Weiterleitungen). | Nur Info, solange danach `[I31]` kommt. |
| `[I31]` | **Erfolgreich** mit V1, V2, V3 oder V4 (V4 = neues Verfahren für private Konten). | Alles gut. |
| `[E30]` | **Keine Variante hat eine Datei geliefert.** Darunter je Variante die letzte Antwort. | Siehe „Antwortarten“. Wenn nichts hilft: Notlösung `manual/liste.pdf`. |
| `[E31]` | Muster „Anmeldeseite + HTTP 401“. | Link in einem **privaten Browserfenster** öffnen (Edge: Strg+Umschalt+N). Fragt OneDrive nach einer Anmeldung, ist die Freigabe nicht „Jeder mit dem Link“: neu freigeben (A2), Secret ersetzen. Zeigt das Fenster den Ordner ohne Anmeldung, liegt es am Abruf: Log schicken. |
| `[I40]` | Datei geladen: Typ, Größe, SHA-256. | Info. |
| `[I41]` | **Geändert**, die Liste wird neu gebaut. | Info. |
| `[I42]` | **Unverändert**, es wird nichts veröffentlicht. | Alles gut, grüner Lauf. |
| `[W40]` | `state.json` unlesbar, wird als leer behandelt. | Datei `state.json` im Repository mit dem Original aus der ZIP ersetzen. |

### Antwortarten (in `[I20]`, `[W30]`, `[E30]`)

| Meldung | Bedeutung | Was tun |
|---|---|---|
| `HTML-Anmeldeseite` | OneDrive verlangt eine Anmeldung. Der Link ist nicht „Jeder mit dem Link“ oder wurde widerrufen. | A2 wiederholen: Linkeinstellung **Jeder**, **Kann anzeigen**. Neuen Link ins Secret. |
| `HTML-Seite (Vorschau statt Datei)` | OneDrive zeigt die Vorschau-Webseite statt der Datei. Bei V1 mit privaten Links häufig. | Normal, wenn V2 oder V3 danach klappt. |
| `HTTP 401` / `Fehler-JSON (code=unauthenticated … UnauthenticatedVroomException)` | Beim **alten** Verfahren (api.onedrive.com) normal: Microsoft lässt dort bei vielen privaten Konten keine anonymen Abrufe mehr zu. Das neue Verfahren (`[I25]`, „privat neu“, V4) übernimmt dann. | Nur ein Problem, wenn auch „privat neu“/V4 scheitert, siehe `[E31]`. |
| `HTTP 403` | Zugriff verweigert (Freigabe entfernt oder eingeschränkt). | Freigabe prüfen, neu teilen. |
| `HTTP 404` / `itemNotFound` | Link oder Datei gibt es nicht mehr (z. B. Datei gelöscht und neu angelegt). | Neu teilen, Secret aktualisieren. Künftig Datei **ersetzen**, nicht löschen. |
| `HTTP 429` / `HTTP 5xx` | OneDrive überlastet oder gestört. | Nichts tun, der nächste Lauf in 6 Stunden versucht es erneut. |
| `PDF … (zu klein, < 100 KB)` | Leere oder falsche Datei. | Export prüfen. |
| `PDF …, aber unvollständig (Ende %%EOF fehlt)` | Download abgebrochen oder Export noch nicht fertig hochgeladen. | Später erneut starten. |
| `Weiterleitung ohne Ende` | Weiterleitungs-Schleife (oft Anmeldung/Cookie-Seite). | Wie HTML-Anmeldeseite. |
| `keine Antwort (URLError…/timeout)` | Netzwerkproblem zwischen GitHub und OneDrive. | Später erneut starten. |

### Schritt „Liste parsen und Qualitätstor prüfen“ (build_data.py)

Am Ende steht `ERGEBNIS: OK, 66123 Songs, Stand …` oder `Qualitätstor NICHT bestanden`.
Bei einem Fehler bleibt die alte Liste online. Darüber steht, welche Prüfung fehlschlug:

| Meldung | Bedeutung | Was tun |
|---|---|---|
| `FEHLER (a) ≥ 99,9 % mit Songtitel und Interpret` | Viele Zeilen ohne Songtitel/Interpret: Layout geändert oder Seiten ohne Spalten. | parse_report ansehen (Abschnitt „Auffällige Zeilen“). Export-Einstellungen beim Vater prüfen. |
| `FEHLER (b) Jahr leer oder 1900–…` (bis nächstes Jahr) | Ungültige Jahreszahlen (z. B. Text in der Jahr-Spalte). | parse_report zeigt Beispiele. |
| `FEHLER (c) 25–50 Zeilen pro Seite` | Seiten mit ungewöhnlich vielen/wenigen Zeilen. | Schriftgröße/Layout des Exports geändert? |
| `FEHLER (c2) Jede Seite hat den Kopf` | Auf manchen Seiten fehlt die Kopfzeile „Songtitel Interpret Titel Jahr“. | Export-Layout prüfen. |
| `FEHLER (c3) Seitenfuß` | Seitenfuß „Seite N von M“ fehlt oder passt nicht zur Seitenzahl. Oft: Datei abgeschnitten. | Erneut exportieren. |
| `FEHLER (e) Stand der Liste bekannt` | Kein Datum im Seitenfuß gefunden. | Export mit Datum im Fuß. |
| `FEHLER (f) mindestens 100 Zeilen` | Datei fast leer. | Export prüfen. |
| `FEHLER: Die PDF hat keine Textebene` | Eingescannte PDF ohne Text. | Aus der Datenbank direkt als PDF/CSV exportieren, nicht scannen. |
| `FEHLER: PDF nicht lesbar` | Kaputte oder abgeschnittene PDF. | Erneut exportieren. |
| `FEHLER: Kopfzeile unvollständig` | CSV/Excel ohne Spalten Songtitel, Interpret, Titel, Jahr. | Spaltennamen im Export prüfen. |

### Schritte „Konzertliste herunterladen“ und „Konzertliste bauen und prüfen“

Probleme mit den Konzerten halten die Songliste nie auf. Die zuletzt veröffentlichte Konzertliste bleibt online.

| Code / Meldung | Bedeutung | Was tun |
|---|---|---|
| `[W90]` | Kein gültiger Link im Secret. | B4. |
| `[W91]` | `JUKEBOX_Konzerte.csv` fehlt im Ordner (Lauf bleibt grün). | Datei hineinlegen, genau so benennen. |
| `[W92]` | CSV gefunden, Download klappt nicht oder es ist keine Konzert-CSV. | Nächsten Lauf abwarten, sonst Export prüfen. |
| `Prüfung FEHLER (a) … (e)` und `[E95]` | Die CSV ist auffällig: weniger als 20 Konzerte, Spalten fehlen, KonzertNr doppelt oder über 5 % unlesbare Felder. Der Lauf wird am Ende rot. | Export wiederholen. |
| `Hinweis: Datensatz N: Feld … nicht lesbar` | Tippfehler in einem einzelnen Konzert, z. B. ein Datum, das es nicht gibt. Das Konzert erscheint trotzdem. | In der Datenbank korrigieren. |

Notlösung ohne OneDrive: `manual/konzerte.csv` hochladen (ist dann öffentlich sichtbar).

### Schritt „state.json, Daten und Heartbeat speichern“

| Code | Bedeutung |
|---|---|
| `[I70]` | state.json bzw. state_konzerte.json mit neuer Version, Zeilenzahl und Stand geschrieben. |
| `[I71]` | heartbeat.txt aktualisiert (höchstens alle 30 Tage). |
| `[I72]` | Nichts zu speichern. |
| `[I73]` / `[W73]` | Gespeichert bzw. Push-Versuch wiederholt. Bleibt er rot: Settings → Actions → General → Workflow permissions auf **Read and write** stellen. |

### Schritt „Auf GitHub Pages veröffentlichen“

- Fehler `Get Pages site failed` oder `Not Found`: B2 fehlt (Pages-Quelle **GitHub Actions**).
- Fehler „Branch main is not allowed to deploy to github-pages“: Settings → Environments → github-pages →
  bei „Deployment branches“ `main` erlauben.

### Notlösung ohne OneDrive

Klappt OneDrive gar nicht: Im Repository in den Ordner `manual` gehen → **Add file → Upload files** →
die Export-PDF hochladen und vorher in **`liste.pdf`** umbenennen → Commit. Der Lauf startet von selbst
und nimmt diese Datei (`[I05]`). Achtung: Die PDF ist dann öffentlich im Repository sichtbar.
Zurück zu OneDrive: `manual/liste.pdf` löschen.

### Lokal prüfen (optional)

Mit Python auf dem eigenen Rechner: `python tools/build_data.py --pdf datei.pdf --out site/`
erzeugt dieselben Dateien und den Bericht `parse_report.md`.


### Lauf aus der App (Knöpfe)

| Code / Meldung | Bedeutung | Was tun |
|---|---|---|
| `[I60]` | Plan: Ereignis, geändert ja/nein, bauen/veröffentlichen. | Info. |
| `[I61]` | Nur-prüfen-Lauf (Knopf „Auf neue Listen prüfen“): baut und speichert nichts. | Info. |
| `[I62]` / `[I63]` | In OneDrive liegt etwas Neues (mit Angabe Songliste/Konzertliste) / nichts Neues. Die App liest das Ergebnis an den Schrittnamen „Ergebnis: …“ ab (nicht umbenennen). | Info. |
| `[I64]` | Welche Datenversion die Seite gerade ausliefert (Schritt „Veröffentlichte Version prüfen“). | Info. |
| `[W65]` | Die Seite zeigt noch eine ältere Liste als gebaut wurde (ein früheres Veröffentlichen ist fehlgeschlagen). Das Veröffentlichen wird jetzt nachgeholt; „Auf neue Listen prüfen“ meldet dann „neue Liste“. | Nichts tun, ggf. in der App „Neue Listen holen“ tippen. |
| `[W66]` | Die Konzertliste ließ sich nicht aus OneDrive lesen. Die App sagt das beim Prüfen dazu. | Schritt „Konzertliste herunterladen“ ansehen (`[W90]` bis `[W92]`). |
| `[W80]` | Veröffentlichen auf GitHub Pages ist fehlgeschlagen (GitHub-Störung), zweiter Versuch nach 60 s. | Nichts tun. Scheitert auch der 2. Versuch, holt der nächste Lauf es nach (`[W65]`). |
| App: „Die Workflow-Datei auf GitHub ist noch die alte (HTTP 422 …)“ | `update.yml` kennt „nur prüfen“ nicht oder ist kaputt eingefügt. | `update.yml` neu per Upload in `.github/workflows` (B3). |
| App: „GitHub-Schlüssel ist ungültig oder abgelaufen“ | HTTP 401. | Neuer Schlüssel (Teil C), in der App eintragen. |
| App: „Schlüssel darf den Lauf nicht starten“ | HTTP 403/404: falsches Repository oder Recht „Actions“ fehlt. | Schlüssel prüfen: nur dieses Repo, Actions: Read and write. |
| App: „GitHub antwortet gerade nicht richtig (HTTP …)“ | Anderer Fehler, Code und Grund stehen in Klammern. | Screenshot an mich. |
| App: „Der GitHub-Lauf ist fehlgeschlagen“ | Lauf rot. | Actions → roten Lauf öffnen, Code nachschlagen. |
| App: „GitHub braucht gerade sehr lange“ | Lauf nach 12 Minuten nicht fertig (GitHub-Warteschlange). | Später erneut prüfen. |
