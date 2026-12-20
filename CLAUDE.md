# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Linux desktop app (shipped as an AppImage) that turns Tronity trip exports (XLSX/XLS) into a monthly report of business trips ("Dienstfahrten"). Everything is in German: identifiers, comments, UI text, commit messages, and README. Keep it that way, and keep the README's plain style (written for non-technical users) when you update it.

## Commands

```sh
./start.sh                      # create .venv from requirements.txt on first run, open the Qt window
.venv/bin/python app.py         # Flask only, in the browser at http://127.0.0.1:5000 (no Qt needed)
./build-appimage.sh             # build dist/Fahrten-Auswertung-<version>-linux-x86_64.AppImage in an Ubuntu 22.04 Docker container
./build-appimage.sh --nativ     # build without Docker (used by CI on ubuntu-22.04)
VERSION=1.2.3 ./build-appimage.sh   # override the version (default: latest git tag with the "v" removed)
```

There are no tests, linter config, or type checker. To check the evaluation logic without the GUI, call `auswertung.auswerten(Path("export.xlsx").read_bytes(), "export.xlsx")` directly. Note that this sends geocoding requests to Nominatim for addresses that aren't cached yet.

CI (`.github/workflows/appimage.yml`) builds on `v*` tags and attaches the AppImage to the GitHub release.

## Architecture

The app is a Flask web app shown in a Qt WebEngine window:

- `desktop.py` is the entry point. It starts the Flask app with werkzeug `make_server` on `127.0.0.1` port 0 (a random free port, so several instances can run at once) in a daemon thread, then opens a `QWebEngineView`. Browser actions are routed to native Qt: downloads go through `downloadRequested` to a save-file dialog, `window.print()` goes through `printRequested` to `QPrintDialog`, and links to external sites open in the system browser.
- **Printing to PDF:** if the user picks "Print to file (PDF)" in the dialog, `drucken()` calls `printToPdf()` so Chromium writes a PDF with real text. Don't send PDF output through `QWebEngineView.print(QPrinter)`: it renders every page as a huge image, and the resulting pages showed up blank. Only real printers use `print()`.
- **Import-order constraint:** `desktop.py` sets the `FAHRTEN_DATEN` (default `~/.local/share/fahrten-auswertung`) and `FAHRTEN_SECRET_KEY` env vars *before* importing `app`. This is needed because `geocode.CACHE_DATEI` is computed at import time and the AppImage's own directory is read-only. If `FAHRTEN_DATEN` is unset (e.g. when running `app.py` alone), the cache goes in the source directory.
- `app.py` handles routes for upload, report view, and the XLSX and per-month TXT downloads. Reports are stored only in memory, in an `OrderedDict` keyed by a UUID (a bounded LRU with `MAX_BERICHTE`). Uploaded files are never written to disk.
- `auswertung.py` is the core logic. It reads the export (`PK` magic bytes mean openpyxl, anything else uses xlrd), looks up columns by header name (`SPALTEN`), and keeps only trips whose category contains `KATEGORIE`. It groups trips by **start date**, so a trip past midnight counts toward the day it started, and `uhrzeit()` shows an end time like "00:15 (+1)". It then builds the `Bericht` → `Monat` → `Tag` dataclasses. For each day, the "Ort" is the destination farthest from `BASISADRESSE` (straight-line distance). If every destination is inside the GN/AH area (`im_gebiet`: postal code, town name, or district names), no geocoding happens and the label is `GEBIET_LABEL`.
- `formular.py` fills the "Dienstfahrtenabrechnung" PDF form (AcroForm) with pypdf: one row per `Tag`, 10 rows per form, a new form for each month. The user picks the blank template and the output folder on the "Formulare erstellen" page (`templates/formulare.html`); both are remembered in `<FAHRTEN_DATEN>/einstellungen.json`. Defaults without a choice: the single `*.pdf` in `<FAHRTEN_FORMULARE>/eingabe` and `<FAHRTEN_FORMULARE>/ausgabe` (`desktop.py` sets `FAHRTEN_FORMULARE` to `~/Dokumente/Fahrten-Auswertung`; plain `app.py` uses the source directory). The template is only ever read; output files are named `<template stem>_<MM>-<YYYY>_<n>.pdf` and replace that month's earlier numbered files. The "Auswählen …" buttons only exist in the Qt window (`NATIVE_AUSWAHL`): they link to `/waehlen/<was>`, which `Seite.acceptNavigationRequest` intercepts to open a native dialog; `Fenster.waehlen` saves the choice and writes it into the input field via JavaScript. In the browser the paths are typed in. **Only the two header fields and the table rows may be written.** Every field below the table (Einrichtung, bank details, the grey accounting block with the calculated totals, "Anzahl Mitfahrer") must stay exactly as in the template, and the form's fields and calculation scripts must survive. That is why `NeedAppearances` is not set and the totals are not pre-computed: the user explicitly rejected writing the calculated fields from code. They show 0 until a field is edited by hand in a PDF viewer, which triggers the form's own scripts. Field names and limits (e.g. km: 3 digits, integer) are constants at the top of the module.
- `export.py` renders the same `Bericht` as XLSX (one sheet per month) or plain text per month. `feiertage.py` gives Hessian public holidays, computed from the Easter date.
- `templates/` and `static/style.css` are server-rendered Jinja. The CSS handles dark mode (`prefers-color-scheme`) and print layout (one month per page).
- `geocode.py` geocodes addresses through Nominatim and keeps a persistent JSON cache (`geocache.json`). Requests are throttled to ≤1/s under a global lock. Each lookup tries the full address first, then the last two comma-separated parts, then only "PLZ Ort". Results that weren't found (`None`) are cached, but network errors are not, so they get retried next time.

## AppImage build notes

- The bundled Python is a relocatable python-appimage (3.12, manylinux2014), plus PySide6 from pip. The build removes many Qt modules and translations to save space. If a new Qt module is needed, check the removal patterns in step 3 of `build-appimage.sh`.
- The window title shows the version (`ermittle_version()` in `desktop.py`). The build script writes it to a `VERSION` file inside the AppImage; when run from the source folder it comes from `git describe`.
- **When adding a new `.py` module or asset directory, also add it to the `cp -r` line in `build-appimage.sh`**, or the AppImage won't include it.
- `AppRun` (generated inside the build script) sets `QTWEBENGINE_DISABLE_SANDBOX=1` (Ubuntu/Mint block the user namespaces Chromium's sandbox needs), sets `QT_QPA_PLATFORMTHEME=xdgdesktopportal` for native file dialogs, uses the system CA bundle for HTTPS, and runs Python with `-E -s`.
- Target systems are CachyOS (KDE/Wayland) and Linux Mint 21+ (X11). Building on Ubuntu 22.04 sets the glibc baseline. `setDesktopFileName("fahrten-auswertung")` must match the `.desktop` file so Wayland shows the right icon.

## Privacy

Trip exports and `geocache.json` contain personal location data and are gitignored (`*.xlsx`, `*.xls`, `geocache.json`). The same goes for the PDF form folders `eingabe/` and `ausgabe/`. Never commit them.
