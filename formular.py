"""Trägt die Auswertung in das PDF-Formular „Dienstfahrtenabrechnung“ ein.

Die leere Vorlage wird nur gelesen. Pro Monat entstehen im Ausgabeordner so viele
ausgefüllte PDFs wie nötig (zehn Zeilen je Formular), z. B.
„Dienstfahrtenabrechnung_M-Heger_07-2026_1.pdf“.

Vorlage und Ausgabeordner sind frei wählbar; die Auswahl steht in „einstellungen.json“.
Ohne Auswahl gelten die Ordner „eingabe“ (darin genau eine PDF-Datei) und „ausgabe“.

Geschrieben werden nur die beiden Kopffelder und die Tabellenzeilen. Alle Felder unterhalb
der Tabelle (Einrichtung, Bankverbindung, Abrechnung der Geschäftsstelle …) bleiben
unberührt, auch die berechneten Felder: Sie rechnen selbst, sobald im PDF-Programm ein Feld
von Hand geändert wird, und zeigen bis dahin 0.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from auswertung import Bericht, Tag

NAME = "M. Heger"
KENNZEICHEN = "GN-MH 466E"
ZWECK = "Betreuung Klienten"

ZEILEN = 10            # Zeilen je Formular
MAX_ORT = 35           # Zeichen im Feld „Fahrtstrecke“
MAX_KM = 999           # das km-Feld fasst drei Ziffern
ANGEKREUZT = "/Ja"

FELD_NAME = "Dienstfahrtabrechnung für"
FELD_KENNZEICHEN = "amtl Kennzeichen"
# Feldnamen der Tabellenzeile n (1 bis 10); die Ankreuzfelder heißen „Check Box4“ bis „…13“.
FELD_DATUM = "TagMonatJahr{n}"
FELD_STRECKE = "Fahrtstrecke{n}"
FELD_ZWECK = "Zweck der Fahrt{n}"
FELD_KM = "gefahrene km{n}"
FELD_KREUZ = "Check Box{n}"
KREUZ_VERSATZ = 3


class FormularFehler(Exception):
    pass


def ordner() -> Path:
    """Ordner, in dem ohne eigene Auswahl „eingabe“ und „ausgabe“ liegen."""
    return Path(os.environ.get("FAHRTEN_FORMULARE") or Path(__file__).parent)


# --------------------------------------------------------------------------- Einstellungen

def _einstellungen_datei() -> Path:
    return Path(os.environ.get("FAHRTEN_DATEN") or Path(__file__).parent) / "einstellungen.json"


def einstellungen() -> dict[str, str]:
    try:
        daten = json.loads(_einstellungen_datei().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return daten if isinstance(daten, dict) else {}


def einstellung_setzen(schluessel: str, wert: str) -> None:
    """Merkt sich „vorlage“ oder „ausgabe“. Ein leerer Wert stellt den Standard wieder her."""
    daten = einstellungen()
    if wert.strip():
        daten[schluessel] = wert.strip()
    else:
        daten.pop(schluessel, None)
    datei = _einstellungen_datei()
    try:
        teil = datei.with_suffix(".tmp")
        teil.write_text(json.dumps(daten, ensure_ascii=False, indent=2), encoding="utf-8")
        teil.replace(datei)
    except OSError:
        pass  # die Auswahl gilt dann nur für diesen Lauf


def vorlage() -> Path | None:
    """Das gewählte Formular, sonst die eine PDF-Datei im Ordner „eingabe“."""
    gewaehlt = einstellungen().get("vorlage")
    if gewaehlt:
        return Path(gewaehlt)
    eingabe = ordner() / "eingabe"
    vorlagen = sorted(eingabe.glob("*.pdf")) if eingabe.is_dir() else []
    return vorlagen[0] if len(vorlagen) == 1 else None


def ausgabeordner() -> Path:
    return Path(einstellungen().get("ausgabe") or ordner() / "ausgabe")


def _pfad(text: str) -> Path:
    return Path(text.strip()).expanduser()


def _werte(tage: list[Tag], hinweise: list[str]) -> dict[str, str]:
    werte = {FELD_NAME: NAME, FELD_KENNZEICHEN: KENNZEICHEN}
    for n, tag in enumerate(tage, start=1):
        werte[FELD_DATUM.format(n=n)] = f"{tag.datum:%d.%m.%Y}"
        werte[FELD_STRECKE.format(n=n)] = tag.ort[:MAX_ORT]
        werte[FELD_ZWECK.format(n=n)] = ZWECK
        werte[FELD_KREUZ.format(n=n + KREUZ_VERSATZ)] = ANGEKREUZT
        km = int(f"{tag.km:.0f}")
        if km > MAX_KM:
            hinweise.append(f"{tag.datum:%d.%m.%Y}: {km} km passen nicht in das Feld "
                            "(höchstens 999), bitte von Hand eintragen.")
        else:
            werte[FELD_KM.format(n=n)] = str(km)
    return werte


def _ausfuellen(vorlage: Path, werte: dict[str, str], ziel: Path) -> None:
    schreiber = PdfWriter(clone_from=PdfReader(vorlage))
    formular = schreiber._root_object["/AcroForm"]
    hatte_schalter = "/NeedAppearances" in formular
    schreiber.update_page_form_field_values(schreiber.pages[0], werte, auto_regenerate=False)
    # pypdf setzt dabei einen Schalter für das ganze Formular; die Vorlage hat ihn nicht.
    if not hatte_schalter and "/NeedAppearances" in formular:
        del formular[NameObject("/NeedAppearances")]

    vorhanden = set(schreiber.get_fields() or {})
    fehlend = sorted(set(werte) - vorhanden)
    if fehlend:
        raise FormularFehler("Das PDF-Formular passt nicht: Feld „" + fehlend[0] + "“ fehlt.")

    teil = ziel.with_suffix(".tmp")
    with open(teil, "wb") as f:
        schreiber.write(f)
    teil.replace(ziel)


def formulare_schreiben(bericht: Bericht, formular: Path | str | None = None,
                        zielordner: Path | str | None = None) -> tuple[list[Path], list[str]]:
    """Schreibt die Formulare aller Monate. Liefert (gespeicherte Dateien, Hinweise).

    Ohne Angabe gelten das gemerkte Formular und der gemerkte Ausgabeordner.
    """
    vorlage_datei = _pfad(str(formular)) if formular else vorlage()
    ausgabe = _pfad(str(zielordner)) if zielordner else ausgabeordner()
    if vorlage_datei is None:
        raise FormularFehler("Bitte zuerst das leere PDF-Formular auswählen.")
    if not vorlage_datei.is_file() or vorlage_datei.suffix.lower() != ".pdf":
        raise FormularFehler(f"Das PDF-Formular wurde nicht gefunden: {vorlage_datei}")
    try:
        ausgabe.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise FormularFehler(f"Ordner {ausgabe} kann nicht angelegt werden: {e}") from e

    dateien: list[Path] = []
    hinweise: list[str] = []
    for monat in bericht.monate:
        stamm = f"{vorlage_datei.stem}_{monat.monat:02d}-{monat.jahr}_"
        try:
            # Alte Formulare dieses Monats entfernen, damit keine überzähligen liegen bleiben.
            for alt in list(ausgabe.iterdir()):
                if alt.name.startswith(stamm) and re.fullmatch(r"\d+\.pdf", alt.name[len(stamm):]):
                    alt.unlink()
            for nr, anfang in enumerate(range(0, len(monat.tage), ZEILEN), start=1):
                ziel = ausgabe / f"{stamm}{nr}.pdf"
                werte = _werte(monat.tage[anfang:anfang + ZEILEN], hinweise)
                _ausfuellen(vorlage_datei, werte, ziel)
                dateien.append(ziel)
        except OSError as e:
            raise FormularFehler(f"PDF-Formular konnte nicht gespeichert werden: {e}") from e
        except FormularFehler:
            raise
        except Exception as e:  # beschädigte oder unerwartete Vorlage
            raise FormularFehler(f"PDF-Formular konnte nicht ausgefüllt werden: {e}") from e
    return dateien, hinweise
