# Fahrten-Auswertung

Eine Desktop-App für Linux (AppImage), die Fahrten-Exporte von [Tronity](https://www.tronity.io) (XLSX/XLS)
auswertet und daraus einen übersichtlichen Monatsbericht über alle **Dienstfahrten** erstellt.

![Monatsbericht mit Kennzahlen und Tagesübersicht](docs/bericht.png)

## Was die App macht

Aus dem Fahrten-Export ermittelt die App für jeden Tag, an dem gefahren wurde:

| Spalte | Bedeutung |
|---|---|
| **Datum** | Tag mit Wochentag, Feiertage mit Namen |
| **Beginn** | Startzeit der ersten Dienstfahrt des Tages |
| **Ende** | Endzeit der letzten Dienstfahrt des Tages |
| **km** | Summe der an diesem Tag gefahrenen Kilometer |
| **Ort** | Das am weitesten entfernte Ziel des Tages |

Dabei gelten diese Regeln:

- **Nur Dienstfahrten** – Fahrten anderer Kategorien werden ignoriert, tauchen aber in
  der Kennzahl „von … Fahrten insgesamt“ auf.
- **Stadtgebiet GN/AH** – Liegt das weiteste Ziel des Tages in Gelnhausen oder
  Linsengericht (einschließlich aller Stadt- und Ortsteile wie Hailer, Meerholz,
  Eidengesäß, Altenhaßlau, Geislitz usw. bzw. der Postleitzahlen 63571 und 63589),
  steht im Bericht einheitlich **Stadtgebiet GN/AH**. Liegt es außerhalb, wird der
  tatsächliche Ortsname angezeigt (orange markiert).
- **Weitestes Ziel** – gemessen als Luftlinie vom Ausgangspunkt
  Bergstraße 12, 63589 Altenhaßlau.
- **Rote Zeilen** – Samstage, Sonntage und gesetzliche Feiertage in Hessen werden rot
  hervorgehoben; bei Feiertagen steht der Name neben dem Wochentag.
- **Monatsweise** – Jeder Monat bekommt eine eigene Tabelle mit Summenzeile
  (Tage und Gesamtkilometer).

## Installation (AppImage)

Die App ist eine einzelne Datei, z. B. `Fahrten-Auswertung-1.0.2-linux-x86_64.AppImage`
(die Zahl ist die Version). Sie bringt Python
und alle Bibliotheken mit und muss nicht installiert werden. Gedacht ist sie für
**CachyOS (KDE Plasma, Wayland)** und **Linux Mint** (ab Version 21, X11). Sie sollte
aber auf jedem aktuellen x86_64-Linux laufen.

1. Die AppImage auf den Rechner kopieren, z. B. nach `~/Programme/`.
2. Ausführbar machen, entweder im Dateimanager über *Eigenschaften → Berechtigungen →
   Ausführbar* oder im Terminal:

   ```sh
   chmod +x Fahrten-Auswertung-*-linux-x86_64.AppImage
   ```

3. Doppelklick auf die Datei oder `./Fahrten-Auswertung-1.0.2-linux-x86_64.AppImage` starten.

**Ins Startmenü aufnehmen (optional):** Unter CachyOS geht das bequem mit
[Gear Lever](https://flathub.org/apps/it.mijorus.gearlever) (Flatpak), unter Linux Mint mit
[AppImageLauncher](https://github.com/TheAssassin/AppImageLauncher). Beide legen einen
Starter samt Symbol an.

## Benutzung

1. **Starten:** Die AppImage öffnen, es erscheint das Fenster der Fahrten-Auswertung.
2. **Datei auswählen:** Den Fahrten-Export von Tronity (XLSX oder XLS) in die
   gestrichelte Fläche ziehen oder per Klick auswählen, dann auf **Auswerten** klicken.

   ![Startseite mit Dateiauswahl](docs/startseite.png)

3. **Bericht lesen:** Oben stehen vier Kennzahlen (Dienstfahrten, Fahrtage, gefahrene
   Kilometer, Tage außerhalb GN/AH), darunter pro Monat eine Tagesübersicht. Bei
   mehreren Monaten führt eine Leiste über den Tabellen direkt zum jeweiligen Monat.
4. **Exportieren:** Bei jedem Export fragt ein Dialog, wo die Datei gespeichert werden soll
   (vorgeschlagen wird der Ordner *Downloads*).
   - **Excel** (Knopf oben rechts): eine XLSX-Datei mit einem Tabellenblatt pro Monat,
     Wochenenden und Feiertage ebenfalls rot markiert.
   - **Textdatei** (Knopf am jeweiligen Monat): eine einfache Textdatei pro Monat:

     ```
     29.07.2026 | 09:03 | 15:34 | 37 km | Stadtgebiet GN/AH
     ...

     Gesamtkilometer Juli 2026: 757 km
     ```

   - **Formulare erstellen** (Knopf oben rechts): trägt die Fahrtage in das Formular
     „Dienstfahrtenabrechnung“ ein, siehe [PDF-Formular ausfüllen](#pdf-formular-ausfüllen).
   - **Drucken / PDF**: öffnet den Druckdialog. Für eine PDF-Datei dort
     *In Datei drucken (PDF)* wählen. Jeder Monat kommt auf eine eigene Seite.
5. **Nächste Datei:** Über **Neue Datei** oben rechts zur Startseite zurückkehren.

Die App läuft nur auf deinem Rechner. Ausgewählte Dateien werden nirgendwohin übertragen
und nicht dauerhaft gespeichert. Ein dunkles Design wird automatisch verwendet, wenn dein
System darauf eingestellt ist.

## PDF-Formular ausfüllen

Die App kann die Fahrtage direkt in das Formular „Dienstfahrtenabrechnung“ eintragen.

1. Im Bericht auf **Formulare erstellen** klicken.
2. **Leeres PDF-Formular:** über **Auswählen …** die leere Formular-Datei aussuchen.
3. **Ordner für die fertigen Formulare:** über **Auswählen …** den Ordner aussuchen, in dem
   die ausgefüllten Formulare landen sollen.
4. Auf der Seite unten noch einmal auf **Formulare erstellen** klicken. Danach zeigt die App, wie viele Formulare
   gespeichert wurden und in welchem Ordner sie liegen.

Die App merkt sich beide Angaben, beim nächsten Mal genügen Schritt 1 und 4.

Ohne eigene Auswahl schlägt die App den Ordner `Dokumente/Fahrten-Auswertung/ausgabe` vor.
Liegt genau eine PDF-Datei in `Dokumente/Fahrten-Auswertung/eingabe`, wird sie als
Formular vorgeschlagen. Beide Ordner legt die App beim ersten Start an.

So wird ausgefüllt:

- **Zehn Zeilen pro Formular** – sind es mehr Fahrtage, entstehen mehrere Dateien, z. B.
  `Dienstfahrtenabrechnung_M-Heger_07-2026_1.pdf` und `…_07-2026_2.pdf`.
- **Jeder Monat beginnt ein neues Formular**, auch wenn das vorherige noch nicht voll ist.
- **Pro Zeile** stehen Datum, Ort (als Fahrtstrecke), „Betreuung Klienten“ als Zweck und
  die gefahrenen Kilometer (auf ganze km gerundet). Das Kästchen der Zeile wird angekreuzt.
- **Oben** stehen Name und Kennzeichen.
- **Alles unterhalb der Tabelle bleibt unverändert** (Einrichtung, Bankverbindung, Abrechnung
  der Geschäftsstelle). Die Summen im grauen Feld rechnet das Formular selbst aus. Das
  passiert erst, wenn im PDF-Programm ein Feld von Hand geändert wird, bis dahin steht dort 0.
- **Das leere Formular bleibt unverändert.** Formularfelder und Berechnungen bleiben in den
  ausgefüllten Dateien erhalten, sie lassen sich also weiter am PC bearbeiten.
- **Erneutes Ausfüllen** ersetzt die vorhandenen Formulare desselben Monats.

## Gut zu wissen

- **Geokodierung:** Um das weiteste Ziel zu bestimmen, rechnet die App Adressen über
  OpenStreetMap (Nominatim) in Koordinaten um. Jede Adresse wird nur einmal abgefragt
  und in `~/.local/share/fahrten-auswertung/geocache.json` gespeichert. Danach klappt die
  Auswertung für bekannte Orte auch ohne Internet. Die erste Auswertung kann deshalb
  etwas dauern (bei ca. 600 Fahrten rund 1–2 Minuten). Liegen alle Ziele eines Tages in
  GN/AH, ist keine Abfrage nötig.
- **Adress-Cache übernehmen:** Die `geocache.json` aus der Web-Version oder von einem
  anderen Rechner einfach in den Ordner oben kopieren.
- **Nicht gefundene Adressen** erscheinen als Hinweis im Bericht, die Auswertung läuft
  trotzdem weiter.
- **Fahrten über Mitternacht** zählen zum Starttag. Die Endzeit wird dann z. B. als
  „00:15 (+1)“ angezeigt.
- **Startet nicht?** Die AppImage im Terminal starten, dann erscheinen Fehlermeldungen.
  Ältere Systeme als Linux Mint 21 / Ubuntu 22.04 werden nicht unterstützt.

## AppImage selbst bauen

Voraussetzung: **Docker**. Gebaut wird in einem Ubuntu-22.04-Container, damit die
AppImage auch auf älteren Systemen wie Linux Mint läuft und nicht nur auf dem Rechner,
auf dem gebaut wurde.

```sh
./build-appimage.sh
```

Das Ergebnis liegt in `dist/Fahrten-Auswertung-<Version>-linux-x86_64.AppImage`. Die Version
kommt aus dem letzten Git-Tag (`v1.0.2` → `1.0.2`). Der erste Build lädt ein
fertiges Python ([python-appimage](https://github.com/niess/python-appimage)), Qt
(PySide6 mit QtWebEngine) und [appimagetool](https://github.com/AppImage/appimagetool)
herunter und dauert einige Minuten.

Auf GitHub baut der Workflow `.github/workflows/appimage.yml` die AppImage bei jedem Tag
`v*` (z. B. `v1.0.0`) und hängt sie an das Release an. Die Versionsnummer steht auch in der
Titelleiste des Fensters.

**Ohne AppImage starten (zum Entwickeln):** `./start.sh` legt eine virtuelle
Python-Umgebung an und öffnet das Fenster direkt aus dem Quellordner.

## Anpassen

| Was | Wo |
|---|---|
| Ausgangspunkt für die Entfernungsmessung | `BASISADRESSE` in [auswertung.py](auswertung.py) |
| Orte/PLZ, die zum Stadtgebiet GN/AH zählen | `GEBIET_PLZ`, `GEBIET_ORTE_HAUPT`, `GEBIET_ORTSTEILE` in [auswertung.py](auswertung.py) |
| Ausgewertete Kategorie | `KATEGORIE` in [auswertung.py](auswertung.py) |
| Feiertage (derzeit Hessen) | [feiertage.py](feiertage.py) |
| Name, Kennzeichen und Zweck der Fahrt im PDF-Formular | `NAME`, `KENNZEICHEN`, `ZWECK` in [formular.py](formular.py) |

Nach einer Änderung die AppImage neu bauen.

## Projektaufbau

| Datei | Aufgabe |
|---|---|
| [desktop.py](desktop.py) | App-Fenster (Qt WebEngine), interner Server, Speichern- und Druckdialog |
| [app.py](app.py) | Flask-Oberfläche (Upload, Bericht, Downloads) |
| [auswertung.py](auswertung.py) | Einlesen der Datei und Auswertung pro Tag/Monat |
| [geocode.py](geocode.py) | Geokodierung über OpenStreetMap mit lokalem Cache |
| [feiertage.py](feiertage.py) | Gesetzliche Feiertage in Hessen |
| [export.py](export.py) | Excel- und Text-Export |
| [formular.py](formular.py) | Ausfüllen des PDF-Formulars „Dienstfahrtenabrechnung“ |
| [build-appimage.sh](build-appimage.sh) | Baut die AppImage |
| [fahrten-auswertung.desktop](fahrten-auswertung.desktop), [fahrten-auswertung.svg](fahrten-auswertung.svg) | Starter und Symbol |
| [templates/](templates/), [static/](static/) | HTML-Seiten und Design |
