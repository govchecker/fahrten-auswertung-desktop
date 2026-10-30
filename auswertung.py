"""Auswertung von Tronity-Fahrtenexporten (XLSX/XLS) nach Dienstfahrten pro Tag."""

from __future__ import annotations

import io
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

import feiertage
import geocode

KATEGORIE = "dienstfahrt"
GEBIET_LABEL = "Stadtgebiet GN/AH"
# Bezugspunkt für „am weitesten entfernt“.
BASISADRESSE = "Bergstraße 12, 63589 Altenhaßlau"

# Postleitzahlen von Gelnhausen und Linsengericht.
GEBIET_PLZ = {"63571", "63589"}
# Ortsnamen; ein Treffer genügt (Vergleich ohne Groß-/Kleinschreibung).
GEBIET_ORTE_HAUPT = {"gelnhausen", "linsengericht"}
# Stadt- bzw. Ortsteile, nur gewertet, wenn keine abweichende PLZ angegeben ist.
GEBIET_ORTSTEILE = {
    # Gelnhausen
    "gelnhausen-mitte", "hailer", "meerholz", "haitz", "höchst", "roth",
    # Linsengericht
    "altenhaßlau", "altenhasslau", "eidengesäß", "eidengesaess", "geislitz",
    "großenhausen", "grossenhausen", "lützelhausen", "luetzelhausen",
}

WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
          "September", "Oktober", "November", "Dezember"]

# Spaltenüberschriften im Tronity-Export.
SPALTEN = {
    "start": "start",
    "ende": "ende",
    "kategorie": "kategorien",
    "startadresse": "startadresse",
    "zieladresse": "zieladresse",
    "distanz": "distanz (km)",
}


class AuswertungsFehler(Exception):
    pass


@dataclass
class Fahrt:
    start: datetime
    ende: datetime
    startadresse: str
    zieladresse: str
    distanz_km: float


@dataclass
class Tag:
    datum: date
    beginn: datetime
    ende: datetime
    ort: str
    zieladresse: str
    entfernung_km: float | None
    fahrten: int
    km: float
    hinweis: str = ""

    @property
    def wochentag(self) -> str:
        return WOCHENTAGE[self.datum.weekday()]

    @property
    def feiertag(self) -> str | None:
        return feiertage.feiertag(self.datum)

    @property
    def frei(self) -> bool:
        """Samstag, Sonntag oder gesetzlicher Feiertag in Hessen."""
        return self.datum.weekday() >= 5 or self.feiertag is not None


@dataclass
class Monat:
    jahr: int
    monat: int
    tage: list[Tag] = field(default_factory=list)

    @property
    def name(self) -> str:
        return f"{MONATE[self.monat - 1]} {self.jahr}"

    @property
    def km(self) -> float:
        return sum(t.km for t in self.tage)

    @property
    def fahrten(self) -> int:
        return sum(t.fahrten for t in self.tage)

    @property
    def tage_aussen(self) -> int:
        return sum(t.ort != GEBIET_LABEL for t in self.tage)


@dataclass
class Bericht:
    dateiname: str
    monate: list[Monat]
    fahrten_gesamt: int
    dienstfahrten: int
    warnungen: list[str]

    @property
    def tage(self) -> int:
        return sum(len(m.tage) for m in self.monate)

    @property
    def km(self) -> float:
        return sum(m.km for m in self.monate)

    @property
    def tage_aussen(self) -> int:
        return sum(m.tage_aussen for m in self.monate)


# --------------------------------------------------------------------------- Einlesen

def _zeilen_lesen(daten: bytes) -> list[tuple]:
    # XLSX ist ein ZIP-Archiv; alles andere wird als altes XLS-Format gelesen.
    if not daten.startswith(b"PK"):
        import xlrd

        try:
            wb = xlrd.open_workbook(file_contents=daten)
        except xlrd.XLRDError as e:
            raise AuswertungsFehler(f"XLS-Datei konnte nicht gelesen werden: {e}") from e
        sh = wb.sheet_by_index(0)
        zeilen = []
        for r in range(sh.nrows):
            werte = []
            for c in range(sh.ncols):
                zelle = sh.cell(r, c)
                if zelle.ctype == xlrd.XL_CELL_DATE:
                    werte.append(xlrd.xldate.xldate_as_datetime(zelle.value, wb.datemode))
                else:
                    werte.append(zelle.value)
            zeilen.append(tuple(werte))
        return zeilen

    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(daten), read_only=True, data_only=True)
    except Exception as e:
        raise AuswertungsFehler(f"XLSX-Datei konnte nicht gelesen werden: {e}") from e
    return list(wb.worksheets[0].iter_rows(values_only=True))


def _zeitpunkt(wert) -> datetime | None:
    if isinstance(wert, datetime):
        return wert
    if wert is None or wert == "":
        return None
    text = str(wert).strip()
    for fmt in ("%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def _zahl(wert) -> float:
    if isinstance(wert, (int, float)):
        return float(wert)
    try:
        return float(str(wert).replace(",", "."))
    except (TypeError, ValueError):
        return 0.0


def fahrten_lesen(daten: bytes) -> tuple[list[Fahrt], int, list[str]]:
    """Liefert (Dienstfahrten, Anzahl aller Fahrten, Warnungen)."""
    zeilen = _zeilen_lesen(daten)
    if not zeilen:
        raise AuswertungsFehler("Die Datei enthält keine Daten.")

    kopf = [str(k).strip().lower() if k is not None else "" for k in zeilen[0]]
    index = {}
    for schluessel, name in SPALTEN.items():
        if name not in kopf:
            raise AuswertungsFehler(
                f"Spalte „{name}“ fehlt. Ist das ein Fahrten-Export von Tronity?"
            )
        index[schluessel] = kopf.index(name)

    def feld(zeile, schluessel):
        i = index[schluessel]
        return zeile[i] if i < len(zeile) else None

    fahrten, warnungen, gesamt = [], [], 0
    for nr, zeile in enumerate(zeilen[1:], start=2):
        if not any(v not in (None, "") for v in zeile):
            continue
        gesamt += 1
        kategorien = str(feld(zeile, "kategorie") or "").lower()
        if KATEGORIE not in kategorien:
            continue
        start, ende = _zeitpunkt(feld(zeile, "start")), _zeitpunkt(feld(zeile, "ende"))
        if start is None or ende is None:
            warnungen.append(f"Zeile {nr}: Start- oder Endzeit nicht lesbar, Fahrt übersprungen.")
            continue
        fahrten.append(Fahrt(
            start=start,
            ende=ende,
            startadresse=str(feld(zeile, "startadresse") or "").strip(),
            zieladresse=str(feld(zeile, "zieladresse") or "").strip(),
            distanz_km=_zahl(feld(zeile, "distanz")),
        ))
    return fahrten, gesamt, warnungen


# --------------------------------------------------------------------------- Orte

def ort_zerlegen(adresse: str) -> tuple[str | None, str]:
    """„Straße 1, 63571 Gelnhausen“ -> ("63571", "Gelnhausen")."""
    letzter_teil = adresse.rsplit(",", 1)[-1].strip()
    m = re.search(r"\b(\d{5})\s+(.+)$", letzter_teil)
    if m:
        return m.group(1), m.group(2).strip()
    return None, letzter_teil


def im_gebiet(adresse: str) -> bool:
    plz, ort = ort_zerlegen(adresse)
    ort_klein = ort.lower()
    if plz in GEBIET_PLZ:
        return True
    if any(name in ort_klein for name in GEBIET_ORTE_HAUPT):
        return True
    return plz is None and ort_klein in GEBIET_ORTSTEILE


# --------------------------------------------------------------------------- Auswertung

def _tag_auswerten(datum: date, fahrten: list[Fahrt], basis: tuple[float, float] | None,
                   warnungen: list[str]) -> Tag:
    beginn = min(f.start for f in fahrten)
    ende = max(f.ende for f in fahrten)
    km = sum(f.distanz_km for f in fahrten)
    ziele = list(dict.fromkeys(f.zieladresse for f in fahrten if f.zieladresse))

    tag = Tag(datum=datum, beginn=beginn, ende=ende, ort="", zieladresse="",
              entfernung_km=None, fahrten=len(fahrten), km=km)

    if not ziele:
        tag.ort = "unbekannt"
        tag.hinweis = "Keine Zieladresse vorhanden"
        return tag

    # Liegen alle Ziele im Gebiet, ist das Ergebnis unabhängig von der Entfernung.
    if all(im_gebiet(z) for z in ziele):
        tag.ort = GEBIET_LABEL
        return tag

    if basis is None:
        aussen = [z for z in ziele if not im_gebiet(z)]
        tag.zieladresse = aussen[0]
        tag.ort = ort_zerlegen(aussen[0])[1]
        tag.hinweis = "Ausgangspunkt nicht gefunden – Entfernung nicht geprüft"
        return tag

    entfernungen, unbekannt = [], []
    for z in ziele:
        k = geocode.koordinaten(z)
        if k:
            entfernungen.append((geocode.entfernung_km(basis, k), z))
        else:
            unbekannt.append(z)

    if entfernungen:
        tag.entfernung_km, tag.zieladresse = max(entfernungen)
    else:
        # Ohne Koordinaten: das erste Ziel außerhalb des Gebiets verwenden.
        tag.zieladresse = next(z for z in ziele if not im_gebiet(z))
    if unbekannt:
        orte = dict.fromkeys(ort_zerlegen(z)[1] for z in unbekannt)
        tag.hinweis = "Entfernung unbekannt: " + ", ".join(orte)
        warnungen.append(f"{datum:%d.%m.%Y}: Adresse nicht gefunden: " + "; ".join(unbekannt))

    tag.ort = GEBIET_LABEL if im_gebiet(tag.zieladresse) else ort_zerlegen(tag.zieladresse)[1]
    return tag


def auswerten(daten: bytes, dateiname: str, basisadresse: str = BASISADRESSE) -> Bericht:
    fahrten, gesamt, warnungen = fahrten_lesen(daten)

    basis = geocode.koordinaten(basisadresse)
    if basis is None:
        warnungen.insert(0, f"Ausgangspunkt „{basisadresse}“ wurde nicht gefunden "
                            "(keine Internetverbindung?). Entfernungen fehlen.")

    pro_tag: dict[date, list[Fahrt]] = defaultdict(list)
    for f in fahrten:
        pro_tag[f.start.date()].append(f)

    monate: dict[tuple[int, int], Monat] = {}
    for datum in sorted(pro_tag):
        tag = _tag_auswerten(datum, pro_tag[datum], basis, warnungen)
        schluessel = (datum.year, datum.month)
        monate.setdefault(schluessel, Monat(datum.year, datum.month)).tage.append(tag)

    return Bericht(
        dateiname=dateiname,
        monate=[monate[k] for k in sorted(monate)],
        fahrten_gesamt=gesamt,
        dienstfahrten=len(fahrten),
        warnungen=warnungen,
    )


def uhrzeit(tag: Tag, zeitpunkt: datetime) -> str:
    """HH:MM, bei Fahrten über Mitternacht mit Hinweis auf den Folgetag."""
    text = f"{zeitpunkt:%H:%M}"
    tage = (zeitpunkt.date() - tag.datum).days
    return f"{text} (+{tage})" if tage > 0 else text
