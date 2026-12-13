# Musikliste: Inbetriebnahme für Dennis

Diese Anleitung setzt kein GitHub-Wissen voraus. Rechne mit etwa 45 Minuten.
Am Ende hast du eine Webadresse wie `https://deinname.github.io/musikliste-k5bqus/`,
die du deinem Vater schickst. Danach läuft alles von allein.

**Was du brauchst:** einen Computer mit Browser, den Ordner `musikliste-repo` (aus der ZIP-Datei entpackt)
und deinen Vater (oder seinen OneDrive-Zugang) für Schritt 5.

---

## Schritt 1: GitHub-Konto anlegen

1. Öffne <https://github.com/signup>.
2. E-Mail-Adresse, Passwort und einen Benutzernamen eingeben (der Benutzername steht später in der Webadresse,
   z. B. `dennis-b`). Bestätigungs-Code aus der E-Mail eingeben.
3. Fragen nach Team/Plan überspringen: Der kostenlose Plan („Free“) reicht.
4. Empfohlen: Unter **Settings → Password and authentication** die Zwei-Faktor-Anmeldung einschalten.

## Schritt 2: Repository anlegen

Ein „Repository“ ist ein Projektordner bei GitHub.

1. Oben rechts auf **+** → **New repository**.
2. **Repository name:** `musikliste-k5bqus` (oder `musikliste-` plus 6 beliebige Zeichen; der Zufallsteil
   macht die Adresse schwer zu erraten).
3. **Public** auswählen (nötig für kostenloses GitHub Pages; der OneDrive-Link landet *nicht* darin).
4. Haken bei **Add a README file** setzen (damit das Repository nicht leer ist).
5. **Create repository** klicken.

## Schritt 3: GitHub Pages auf „GitHub Actions“ stellen

1. Im Repository oben auf **Settings** (Zahnrad).
2. Links **Pages**.
3. Unter **Build and deployment → Source** die Auswahl **GitHub Actions** wählen. (Nicht „Deploy from a branch“.)
   Es gibt keinen Speichern-Knopf, die Auswahl gilt sofort.

## Schritt 4: OneDrive-Ordner freigeben (mit deinem Vater)

Empfohlen ist ein **Ordner-Link**, dann ist egal, wie die Export-Datei heißt.

1. Dein Vater öffnet <https://onedrive.live.com> (oder die OneDrive-App am PC) und legt einen Ordner
   **Musikliste** an.
2. Er exportiert die Liste aus der CD-Datenbank künftig immer in diesen Ordner (PDF, CSV oder Excel).
3. Rechtsklick auf den Ordner **Musikliste** → **Teilen**.
4. Bei den Link-Einstellungen (Zahnrad oder „Jeder mit dem Link…“):
   **Jeder** bzw. **Jeder mit dem Link** wählen, Berechtigung **Kann anzeigen** (nicht bearbeiten),
   kein Ablaufdatum, kein Kennwort.
5. **Link kopieren**. Er sieht etwa so aus: `https://1drv.ms/f/c/…` oder `https://onedrive.live.com/…`.
6. Den Link schickt er dir (z. B. per Mail). Du brauchst ihn nur einmal, in Schritt 5.

> Notlösung Datei-Link: Teilt dein Vater nur die PDF-Datei selbst, muss er sie bei jedem Export
> **am selben Ort mit demselben Namen ersetzen**, nicht löschen und neu anlegen. Sonst ändert sich der Link.

## Schritt 5: Secret ONEDRIVE_PDF_URL anlegen

Ein „Secret“ ist ein geheimer Wert, den nur der automatische Lauf lesen kann. Niemand sieht ihn,
auch nicht im Log.

1. Im Repository **Settings** → links **Secrets and variables** → **Actions**.
2. Grüner Knopf **New repository secret**.
3. **Name:** `ONEDRIVE_PDF_URL` (genau so, Großbuchstaben, Unterstriche).
4. **Secret:** den Link aus Schritt 4 einfügen. Nur den Link, ohne Leerzeichen, ohne Anführungszeichen.
5. **Add secret**.

(Der Name bleibt `ONEDRIVE_PDF_URL`, auch wenn es ein Ordner-Link ist.)

## Schritt 6: Dateien hochladen

1. Im Repository oben auf **Code** (Startseite des Repositorys).
2. **Add file** → **Upload files**.
3. Öffne auf deinem Computer den Ordner `musikliste-repo` und ziehe **seinen Inhalt** (nicht den Ordner selbst)
   in das Browserfenster: `site`, `tools`, `tests`, `manual`, `state.json`, `README.md`, `.gitignore`
   und `.github`.
4. Unten **Commit changes** klicken.
5. Prüfen: Auf der Startseite müssen jetzt die Ordner `site`, `tools`, `tests`, `manual` und **`.github`** stehen.

### Falls der Ordner `.github` fehlt (häufig!)

Mac und Windows verstecken Ordner, die mit einem Punkt beginnen. Dann die Workflow-Datei von Hand anlegen:

1. **Add file** → **Create new file**.
2. In das Namensfeld genau eintippen: `.github/workflows/update.yml`
   (beim Tippen der Schrägstriche entstehen automatisch die Ordner).
3. Die Datei `musikliste-repo/.github/workflows/update.yml` auf deinem Computer mit einem Texteditor öffnen
   (Mac: TextEdit, Windows: Editor), alles markieren, kopieren und in das große Feld einfügen.
   (Versteckte Dateien zeigen: Mac im Finder `Cmd + Shift + .`, Windows im Explorer *Ansicht → Ausgeblendete Elemente*.)
4. **Commit changes…** → **Commit changes**.

Genauso mit `.gitignore` (optional, nicht nötig für den Betrieb).

## Schritt 7: Ersten Lauf starten

Das Hochladen startet meist schon automatisch einen Lauf. So startest du ihn selbst:

1. Im Repository oben **Actions**.
2. Falls ein Hinweis „Workflows aren't being run on this repository“ kommt: **I understand my workflows, go ahead and enable them**.
3. Links **Liste aktualisieren** → rechts **Run workflow** → grüner Knopf **Run workflow**.
4. Nach wenigen Sekunden erscheint ein Lauf. Draufklicken, dann auf **aktualisieren**, um die Schritte zu sehen.
   Ein Lauf dauert 1 bis 5 Minuten.
5. **Grüner Haken** = alles gut. **Rotes X** = siehe „Fehlersuche“ unten.

## Schritt 8: Adresse prüfen

1. Im erfolgreichen Lauf steht beim Job oben die Adresse (z. B. `https://dennis-b.github.io/musikliste-k5bqus/`).
   Alternativ: **Settings → Pages**, dort „Your site is live at …“.
2. Adresse auf dem eigenen Handy öffnen. Oben muss stehen: **„Liste vom TT.MM.JJJJ · 66.123 Songs“**
   (deine echte Anzahl).
3. Kurz testen: einen Interpreten suchen, einen Buchstaben im Filter antippen.
4. Adresse an deinen Vater schicken, zusammen mit **ANLEITUNG_VATER.pdf**.

## So läuft es danach

- Zusätzlich können die Knöpfe in der App einen Lauf starten (Abschnitt 9). Alle 6 Stunden prüft GitHub, ob sich die Datei in OneDrive geändert hat. Nur dann wird neu gebaut.
- **Sofort aktualisieren:** Actions → Liste aktualisieren → Run workflow
  (Haken „Liste neu bauen, auch wenn sie unverändert ist“ erzwingt einen Neubau).
- Schlägt ein Lauf fehl, bleibt die alte Liste online und du bekommst eine E-Mail von GitHub.
- Die App auf dem iPhone holt die neue Liste beim nächsten Öffnen mit Internet und zeigt kurz
  „Neue Liste geladen · Stand …“.

---

## Fehlersuche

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
| `[E10]` | **Secret fehlt oder ist leer.** | Schritt 5 wiederholen. Name genau `ONEDRIVE_PDF_URL`. |
| `[E11]` | **Secret ist kein Link** (beginnt nicht mit `https://` oder enthält Leerzeichen). | Secret neu anlegen (gleicher Name, **Update**), nur den Link einfügen. |
| `[I20]` | Ergebnis des Ordner-Listings mit HTTP-Status und Antwortart. | Siehe Tabelle „Antwortarten“ unten. |
| `[I21]` | Ordner erkannt, Liste der Dateien mit Größe und Änderungsdatum. | Prüfen, ob die neueste Export-Datei dabei ist. |
| `[I22]` | Diese Datei wurde gewählt (neueste; bei < 10 min Abstand CSV vor Excel vor PDF). | Falls die falsche gewählt wird: alte Exporte aus dem Ordner löschen. |
| `[E21]` | **Ordner enthält keine .pdf, .csv oder .xlsx.** | Vater soll in den freigegebenen Ordner exportieren. |
| `[I25]` | Anonymes Sitzungs-Token („Badger“) für das neue OneDrive-Verfahren erhalten. | Info. |
| `[W25]` | Token nicht erhalten (HTTP-Status dahinter). Dann bleiben nur die alten Wege, die bei vielen privaten Konten mit 401 scheitern. | Lauf später wiederholen. Bleibt es: Notlösung `manual/liste.pdf` und mir das Log schicken. |
| `[I26]` | 1drv.ms-Kurzlink aufgelöst, mit oder ohne „redeem-Code“. | Info. |
| `[W23]` / `[E22]` | Datei im Ordner gefunden, Download klappt nicht. | Lauf später wiederholen; bleibt es, Ordner neu freigeben. |
| `[I24]` | Kein Ordner-Listing möglich, Link wird als Datei-Link behandelt. | Normal bei einem Datei-Link. Bei einem Ordner-Link: siehe `[E30]`. |
| `[W30]` | Ein Versuch einer Variante ist fehlgeschlagen (Variante, Versuch x/3, HTTP-Status, Antwortart, Weiterleitungen). | Nur Info, solange danach `[I31]` kommt. |
| `[I31]` | **Erfolgreich** mit V1, V2, V3 oder V4 (V4 = neues Verfahren für private Konten). | Alles gut. |
| `[E30]` | **Keine Variante hat eine Datei geliefert.** Darunter je Variante die letzte Antwort. | Siehe „Antwortarten“. Wenn nichts hilft: Notlösung `manual/liste.pdf`. |
| `[E31]` | Muster „Anmeldeseite + HTTP 401“. | Link in einem **privaten Browserfenster** öffnen (Edge: Strg+Umschalt+N). Fragt OneDrive nach einer Anmeldung, ist die Freigabe nicht „Jeder mit dem Link“: neu freigeben (Schritt 4), Secret ersetzen. Zeigt das Fenster den Ordner ohne Anmeldung, liegt es am Abruf: Log schicken. |
| `[I40]` | Datei geladen: Typ, Größe, SHA-256. | Info. |
| `[I41]` | **Geändert**, die Liste wird neu gebaut. | Info. |
| `[I42]` | **Unverändert**, es wird nichts veröffentlicht. | Alles gut, grüner Lauf. |
| `[W40]` | `state.json` unlesbar, wird als leer behandelt. | Datei `state.json` im Repository mit dem Original aus der ZIP ersetzen. |

### Antwortarten (in `[I20]`, `[W30]`, `[E30]`)

| Meldung | Bedeutung | Was tun |
|---|---|---|
| `HTML-Anmeldeseite` | OneDrive verlangt eine Anmeldung. Der Link ist nicht „Jeder mit dem Link“ oder wurde widerrufen. | Schritt 4 wiederholen: Linkeinstellung **Jeder**, **Kann anzeigen**. Neuen Link ins Secret. |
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
| `FEHLER (b) Jahr leer oder 1900–2026` | Ungültige Jahreszahlen (z. B. Text in der Jahr-Spalte). | parse_report zeigt Beispiele. |
| `FEHLER (c) 25–50 Zeilen pro Seite` | Seiten mit ungewöhnlich vielen/wenigen Zeilen. | Schriftgröße/Layout des Exports geändert? |
| `FEHLER (c2) Jede Seite hat den Kopf` | Auf manchen Seiten fehlt die Kopfzeile „Songtitel Interpret Titel Jahr“. | Export-Layout prüfen. |
| `FEHLER (c3) Seitenfuß` | Seitenfuß „Seite N von M“ fehlt oder passt nicht zur Seitenzahl. Oft: Datei abgeschnitten. | Erneut exportieren. |
| `FEHLER (e) Stand der Liste bekannt` | Kein Datum im Seitenfuß gefunden. | Export mit Datum im Fuß. |
| `FEHLER (f) mindestens 100 Zeilen` | Datei fast leer. | Export prüfen. |
| `FEHLER: Die PDF hat keine Textebene` | Eingescannte PDF ohne Text. | Aus der Datenbank direkt als PDF/CSV exportieren, nicht scannen. |
| `FEHLER: PDF nicht lesbar` | Kaputte oder abgeschnittene PDF. | Erneut exportieren. |
| `FEHLER: Kopfzeile unvollständig` | CSV/Excel ohne Spalten Songtitel, Interpret, Titel, Jahr. | Spaltennamen im Export prüfen. |

### Schritt „state.json, Daten und Heartbeat speichern“

| Code | Bedeutung |
|---|---|
| `[I70]` | state.json mit neuer Version, Zeilenzahl und Stand geschrieben. |
| `[I71]` | heartbeat.txt aktualisiert (höchstens alle 30 Tage). |
| `[I72]` | Nichts zu speichern. |
| `[I73]` / `[W73]` | Gespeichert bzw. Push-Versuch wiederholt. Bleibt er rot: Settings → Actions → General → Workflow permissions auf **Read and write** stellen. |

### Schritt „Auf GitHub Pages veröffentlichen“

- Fehler `Get Pages site failed` oder `Not Found`: Schritt 3 fehlt (Pages-Quelle **GitHub Actions**).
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

## 9. Knöpfe „Auf neue Liste prüfen“ und „Neue Liste holen“ (GitHub-Verbindung)

Ohne Verbindung sieht die App nur die zuletzt veröffentlichte Liste (OneDrive wird automatisch alle 6 Stunden abgeglichen). Mit Verbindung schauen die Knöpfe direkt in OneDrive nach:
- **Auf neue Liste prüfen** startet einen kurzen Lauf, der nur nachsieht (baut nichts, ca. 1 Minute).
- **Neue Liste holen** startet den normalen Lauf und lädt die neue Liste danach aufs Gerät (1 bis 3 Minuten).

Einrichten (einmal pro iPhone):
1. GitHub → Profilbild → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token.
2. Name „Musikliste App“, Ablauf so lang wie möglich. Repository access: **Only select repositories** → nur dein Musikliste-Repo.
3. Permissions → Repository permissions → **Actions: Read and write**. Sonst nichts. Generate token, Schlüssel kopieren.
4. In der App: Einstellungen → GitHub-Verbindung → Repository prüfen (wird erkannt) → Schlüssel einfügen → **Speichern und testen**.

Der Schlüssel liegt nur auf diesem Gerät, nie im Repository. Er kann nur Läufe dieses Repos starten. Bei Verlust des iPhones: Token auf GitHub löschen. Läuft er ab, meldet die App „Schlüssel ungültig oder abgelaufen“: neuen erzeugen und eintragen.
