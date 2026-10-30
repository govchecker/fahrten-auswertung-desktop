"""Web-Oberfläche zur Auswertung von Tronity-Fahrtenexporten.

Wird von desktop.py in einem eigenen Fenster angezeigt. Zum Entwickeln auch direkt im
Browser startbar:  .venv/bin/python app.py   ->  http://127.0.0.1:5000
Einstellungen über Umgebungsvariablen: FAHRTEN_DATEN (Ordner für den Adress-Cache),
FAHRTEN_SECRET_KEY
"""

from __future__ import annotations

import io
import os
import uuid
import webbrowser
from collections import OrderedDict
from pathlib import Path
from threading import Lock, Timer

from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for

import auswertung
import export

ERLAUBTE_ENDUNGEN = (".xlsx", ".xls")

app = Flask(__name__)
# Der Schlüssel signiert nur die Fehlermeldungen (flash), es gibt keine Anmeldung.
app.secret_key = os.environ.get("FAHRTEN_SECRET_KEY", "fahrten-auswertung-lokal")
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024

# Berichte für Anzeige und Download, nur im Arbeitsspeicher. Es bleiben nur die jüngsten
# erhalten, damit der Speicher nicht unbegrenzt wächst.
MAX_BERICHTE = 50
_berichte: OrderedDict[str, auswertung.Bericht] = OrderedDict()
_berichte_sperre = Lock()


@app.get("/")
def start():
    return render_template("index.html")


@app.post("/auswerten")
def auswerten():
    datei = request.files.get("datei")
    if not datei or not datei.filename:
        flash("Bitte eine Datei auswählen.")
        return redirect(url_for("start"))
    if not datei.filename.lower().endswith(ERLAUBTE_ENDUNGEN):
        flash("Nur XLSX- oder XLS-Dateien werden unterstützt.")
        return redirect(url_for("start"))

    try:
        bericht = auswertung.auswerten(datei.read(), datei.filename)
    except auswertung.AuswertungsFehler as e:
        flash(str(e))
        return redirect(url_for("start"))

    bericht_id = uuid.uuid4().hex
    with _berichte_sperre:
        _berichte[bericht_id] = bericht
        while len(_berichte) > MAX_BERICHTE:
            _berichte.popitem(last=False)
    return redirect(url_for("bericht", bericht_id=bericht_id))


@app.get("/bericht/<bericht_id>")
def bericht(bericht_id: str):
    b = _berichte.get(bericht_id) or abort(404)
    return render_template("bericht.html", bericht=b, bericht_id=bericht_id,
                           uhrzeit=auswertung.uhrzeit, gebiet=auswertung.GEBIET_LABEL)


@app.get("/bericht/<bericht_id>/download.xlsx")
def download(bericht_id: str):
    b = _berichte.get(bericht_id) or abort(404)
    name = Path(b.dateiname).stem + " - Auswertung Dienstfahrten.xlsx"
    return send_file(
        io.BytesIO(export.als_xlsx(b)),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True,
        download_name=name,
    )


@app.get("/bericht/<bericht_id>/<int:jahr>-<int:monat>.txt")
def download_text(bericht_id: str, jahr: int, monat: int):
    b = _berichte.get(bericht_id) or abort(404)
    m = next((m for m in b.monate if (m.jahr, m.monat) == (jahr, monat)), None) or abort(404)
    return send_file(
        io.BytesIO(export.als_text(m).encode("utf-8")),
        mimetype="text/plain",
        as_attachment=True,
        download_name=f"Dienstfahrten {jahr}-{monat:02d} {m.name.split()[0]}.txt",
    )


if __name__ == "__main__":
    Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000)
