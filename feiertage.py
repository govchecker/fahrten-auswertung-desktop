"""Gesetzliche Feiertage in Hessen."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache


def ostersonntag(jahr: int) -> date:
    """Gregorianischer Ostersonntag (anonymer Algorithmus nach Meeus/Jones/Butcher)."""
    a, b, c = jahr % 19, jahr // 100, jahr % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    monat = (h + l - 7 * m + 114) // 31
    tag = (h + l - 7 * m + 114) % 31 + 1
    return date(jahr, monat, tag)


@lru_cache
def feiertage(jahr: int) -> dict[date, str]:
    ostern = ostersonntag(jahr)
    return {
        date(jahr, 1, 1): "Neujahr",
        ostern - timedelta(days=2): "Karfreitag",
        ostern + timedelta(days=1): "Ostermontag",
        date(jahr, 5, 1): "Tag der Arbeit",
        ostern + timedelta(days=39): "Christi Himmelfahrt",
        ostern + timedelta(days=50): "Pfingstmontag",
        ostern + timedelta(days=60): "Fronleichnam",
        date(jahr, 10, 3): "Tag der Deutschen Einheit",
        date(jahr, 12, 25): "1. Weihnachtsfeiertag",
        date(jahr, 12, 26): "2. Weihnachtsfeiertag",
    }


def feiertag(tag: date) -> str | None:
    return feiertage(tag.year).get(tag)
