"""Excel-Export des Berichts: ein Tabellenblatt pro Monat."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from auswertung import Bericht, Monat, uhrzeit

KOPF = ["Datum", "Wochentag", "Beginn", "Ende", "Gefahrene km", "Ort", "Hinweis"]
BREITEN = [12, 12, 10, 10, 13, 22, 36]
ROT = "C81E1E"


def als_xlsx(bericht: Bericht) -> bytes:
    wb = Workbook()
    wb.remove(wb.active)
    fett = Font(bold=True)
    rot = Font(color=ROT)
    kopf_fuellung = PatternFill("solid", fgColor="DDE5F0")
    frei_fuellung = PatternFill("solid", fgColor="FDECEC")
    linie = Border(bottom=Side(style="thin", color="999999"))

    for monat in bericht.monate:
        ws = wb.create_sheet(title=monat.name[:31])
        ws.append([f"Dienstfahrten {monat.name}"])
        ws["A1"].font = Font(bold=True, size=14)
        ws.append([])
        ws.append(KOPF)
        for zelle in ws[3]:
            zelle.font = fett
            zelle.fill = kopf_fuellung
            zelle.border = linie

        for tag in monat.tage:
            hinweise = [h for h in (tag.feiertag, tag.hinweis) if h]
            ws.append([
                tag.datum,
                tag.wochentag,
                uhrzeit(tag, tag.beginn),
                uhrzeit(tag, tag.ende),
                tag.km,
                tag.ort,
                " · ".join(hinweise),
            ])
            ws.cell(ws.max_row, 1).number_format = "DD.MM.YYYY"
            if tag.frei:
                for zelle in ws[ws.max_row]:
                    zelle.font = rot
                    zelle.fill = frei_fuellung

        ws.append([])
        ws.append([f"{len(monat.tage)} Tage", None, None, None, monat.km])
        for zelle in ws[ws.max_row]:
            zelle.font = fett

        for i, breite in enumerate(BREITEN, start=1):
            ws.column_dimensions[ws.cell(3, i).column_letter].width = breite
        for zeile in ws.iter_rows(min_row=4, min_col=3, max_col=4):
            for zelle in zeile:
                zelle.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A4"

    if not bericht.monate:
        wb.create_sheet("Keine Dienstfahrten")

    puffer = io.BytesIO()
    wb.save(puffer)
    return puffer.getvalue()


def _km(wert: float) -> str:
    return f"{wert:,.0f}".replace(",", ".")


def als_text(monat: Monat) -> str:
    """Eine Zeile pro Tag, z. B. „29.07.2026 | 09:03 | 15:34 | 37 km | Stadtgebiet GN/AH“."""
    zeilen = [
        f"{tag.datum:%d.%m.%Y} | {uhrzeit(tag, tag.beginn)} | {uhrzeit(tag, tag.ende)} | "
        f"{_km(tag.km)} km | {tag.ort}"
        for tag in monat.tage
    ]
    zeilen += ["", f"Gesamtkilometer {monat.name}: {_km(monat.km)} km"]
    return "\n".join(zeilen) + "\n"
