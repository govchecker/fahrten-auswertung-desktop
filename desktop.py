"""Desktop-Fassung der Fahrten-Auswertung: eigenes Fenster statt Browser.

Startet die Flask-App auf einem freien Port nur für diesen Rechner (127.0.0.1) und zeigt
sie in einem Qt-Fenster an. Downloads (Excel, Text) öffnen einen Speichern-Dialog,
„Drucken / PDF“ den Druckdialog des Systems.

Start:  .venv/bin/python desktop.py
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import subprocess
import sys
import threading
from pathlib import Path

# Der Adress-Cache muss beschreibbar sein und Updates überstehen. In der AppImage ist der
# Programmordner schreibgeschützt, deshalb liegt er im Datenordner des Benutzers. Das muss
# vor dem Import von app/geocode passieren.
DATEN = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "fahrten-auswertung"
DATEN.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("FAHRTEN_DATEN", str(DATEN))
os.environ.setdefault("FAHRTEN_SECRET_KEY", secrets.token_hex(16))

from PySide6.QtCore import QStandardPaths, Qt, QUrl, Signal  # noqa: E402
from PySide6.QtGui import QDesktopServices, QIcon  # noqa: E402
from PySide6.QtPrintSupport import QPrintDialog, QPrinter  # noqa: E402
from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

# Leeres PDF-Formular (eingabe) und ausgefüllte Formulare (ausgabe) liegen in den Dokumenten.
FORMULARE = Path(os.environ.get("FAHRTEN_FORMULARE") or Path(QStandardPaths.writableLocation(
    QStandardPaths.StandardLocation.DocumentsLocation) or Path.home()) / "Fahrten-Auswertung")
for _name in ("eingabe", "ausgabe"):
    (FORMULARE / _name).mkdir(parents=True, exist_ok=True)
os.environ["FAHRTEN_FORMULARE"] = str(FORMULARE)

import formular  # noqa: E402
from app import app as flask_app  # noqa: E402

# Die Seite zum Erstellen der Formulare zeigt dann Knöpfe für den Auswahldialog des Systems.
flask_app.config["NATIVE_AUSWAHL"] = True

TITEL = "Fahrten-Auswertung"
ICON = Path(__file__).parent / "fahrten-auswertung.svg"


def ermittle_version() -> str:
    """Versionsnummer für die Titelleiste.

    In der AppImage schreibt build-appimage.sh sie in die Datei VERSION. Beim Start aus dem
    Quellordner kommt sie aus dem letzten Git-Tag (v1.2.3 -> 1.2.3), sonst bleibt sie leer.
    """
    ordner = Path(__file__).parent
    try:
        return (ordner / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        pass
    try:
        ergebnis = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            cwd=ordner, capture_output=True, text=True, timeout=5, check=True,
        )
        return ergebnis.stdout.strip().removeprefix("v")
    except (OSError, subprocess.SubprocessError):
        return ""


VERSION = ermittle_version()


def fenstertitel(seitentitel: str = "") -> str:
    titel = seitentitel or TITEL
    return f"{titel} – Version {VERSION}" if VERSION else titel


class Seite(QWebEnginePage):
    """Öffnet Links nach außen im normalen Browser statt im App-Fenster."""

    # „vorlage“ oder „ausgabe“: der Benutzer möchte Formular bzw. Ausgabeordner auswählen.
    auswahl = Signal(str)

    def __init__(self, basis: str, parent=None):
        super().__init__(parent)
        self.basis = basis

    def acceptNavigationRequest(self, url: QUrl, typ, hauptframe: bool) -> bool:
        if url.toString().startswith(self.basis) and url.path().startswith("/waehlen/"):
            self.auswahl.emit(url.path().rsplit("/", 1)[-1])
            return False
        if url.scheme() in ("http", "https") and not url.toString().startswith(self.basis):
            QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, typ, hauptframe)


class Fenster(QMainWindow):
    def __init__(self, basis: str):
        super().__init__()
        self.setWindowTitle(fenstertitel())
        self.resize(1200, 850)

        self.ansicht = QWebEngineView(self)
        seite = Seite(basis, self.ansicht)
        self.ansicht.setPage(seite)
        seite.profile().downloadRequested.connect(self.herunterladen)
        seite.printRequested.connect(self.drucken)
        # Verzögert, damit der Dialog nicht mitten in der Navigation geöffnet wird.
        seite.auswahl.connect(self.waehlen, Qt.ConnectionType.QueuedConnection)
        seite.titleChanged.connect(lambda t: self.setWindowTitle(fenstertitel(t)))
        self.ansicht.pdfPrintingFinished.connect(self.pdf_fertig)
        self.ansicht.setUrl(QUrl(basis))
        self.setCentralWidget(self.ansicht)

    def herunterladen(self, download: QWebEngineDownloadRequest) -> None:
        ordner = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        vorschlag = str(Path(ordner or Path.home()) / download.suggestedFileName())
        ziel, _ = QFileDialog.getSaveFileName(self, "Speichern unter", vorschlag)
        if not ziel:
            download.cancel()
            return
        download.setDownloadDirectory(str(Path(ziel).parent))
        download.setDownloadFileName(Path(ziel).name)
        download.accept()

    def waehlen(self, was: str) -> None:
        """Dialog für das leere PDF-Formular („vorlage“) oder den Ausgabeordner („ausgabe“)."""
        if was == "vorlage":
            bisher = formular.vorlage()
            start = str(bisher if bisher and bisher.exists() else formular.ordner() / "eingabe")
            pfad, _ = QFileDialog.getOpenFileName(self, "Leeres PDF-Formular auswählen", start,
                                                  "PDF-Dateien (*.pdf)")
        elif was == "ausgabe":
            pfad = QFileDialog.getExistingDirectory(self, "Ordner für die fertigen Formulare",
                                                    str(formular.ausgabeordner()))
        else:
            return
        if not pfad:
            return
        formular.einstellung_setzen(was, pfad)
        self.ansicht.page().runJavaScript(
            f"document.getElementById({json.dumps(was)}).value = {json.dumps(pfad)};")

    def drucken(self) -> None:
        # Im Druckdialog lässt sich auch „In Datei drucken (PDF)“ wählen.
        self.drucker = QPrinter(QPrinter.PrinterMode.PrinterResolution)
        dialog = QPrintDialog(self.drucker, self)
        if dialog.exec() != QPrintDialog.DialogCode.Accepted:
            return
        if self.drucker.outputFormat() == QPrinter.OutputFormat.PdfFormat:
            # Die PDF schreibt Chromium selbst, mit echtem Text. print() würde jede Seite als
            # riesiges Bild rendern, das ergibt leere Seiten.
            self.ansicht.printToPdf(self.drucker.outputFileName(), self.drucker.pageLayout(),
                                    self.drucker.pageRanges())
            return
        self.ansicht.printFinished.connect(self.druck_fertig)
        self.ansicht.print(self.drucker)

    def druck_fertig(self, erfolg: bool) -> None:
        self.ansicht.printFinished.disconnect(self.druck_fertig)
        if not erfolg:
            QMessageBox.warning(self, TITEL, "Das Drucken ist fehlgeschlagen.")

    def pdf_fertig(self, datei: str, erfolg: bool) -> None:
        if not erfolg:
            QMessageBox.warning(self, TITEL, f"Die PDF-Datei konnte nicht erstellt werden:\n{datei}")


def main() -> int:
    # Port 0: das System vergibt einen freien Port, so stört eine zweite Instanz nicht.
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    server = make_server("127.0.0.1", 0, flask_app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    qt = QApplication(sys.argv)
    qt.setApplicationName(TITEL)
    qt.setDesktopFileName("fahrten-auswertung")  # Wayland: Zuordnung zu Symbol und Starter
    if ICON.exists():
        qt.setWindowIcon(QIcon(str(ICON)))

    fenster = Fenster(f"http://127.0.0.1:{server.server_port}/")
    fenster.show()
    ergebnis = qt.exec()
    server.shutdown()
    return ergebnis


if __name__ == "__main__":
    sys.exit(main())
