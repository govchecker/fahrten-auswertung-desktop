"""Geokodierung über OpenStreetMap Nominatim mit dauerhaftem lokalem Cache."""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

# Der Ordner lässt sich per FAHRTEN_DATEN verlegen (z. B. auf ein Docker-Volume).
CACHE_DATEI = Path(os.environ.get("FAHRTEN_DATEN", Path(__file__).parent)) / "geocache.json"
URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "fahrten-auswertung/1.0 (private Fahrtenbuch-Auswertung)"
MIN_ABSTAND_S = 1.1  # Nominatim erlaubt höchstens eine Anfrage pro Sekunde.

_sperre = threading.Lock()
_letzte_anfrage = 0.0
_cache: dict[str, list[float] | None] | None = None


class NetzwerkFehler(Exception):
    pass


def _cache_laden() -> dict:
    global _cache
    if _cache is None:
        try:
            _cache = json.loads(CACHE_DATEI.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            _cache = {}
    return _cache


def _cache_speichern() -> None:
    tmp = CACHE_DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(_cache, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(CACHE_DATEI)


def _normalisieren(adresse: str) -> str:
    return re.sub(r"\s+", " ", adresse.replace(" ,", ",")).strip()


def _anfrage(text: str) -> list[float] | None:
    global _letzte_anfrage
    warten = _letzte_anfrage + MIN_ABSTAND_S - time.monotonic()
    if warten > 0:
        time.sleep(warten)
    params = urllib.parse.urlencode({
        "q": text, "format": "json", "limit": 1, "countrycodes": "de",
    })
    req = urllib.request.Request(f"{URL}?{params}", headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as antwort:
            daten = json.load(antwort)
    except Exception as e:
        raise NetzwerkFehler(str(e)) from e
    finally:
        _letzte_anfrage = time.monotonic()
    if not daten:
        return None
    return [float(daten[0]["lat"]), float(daten[0]["lon"])]


def _varianten(adresse: str):
    """Zuerst die vollständige Adresse, dann ohne POI-Namen, zuletzt nur „PLZ Ort“."""
    teile = [t.strip() for t in adresse.split(",") if t.strip()]
    yield ", ".join(teile)
    if len(teile) > 2:
        yield ", ".join(teile[-2:])
    if len(teile) > 1:
        yield teile[-1]


def koordinaten(adresse: str) -> tuple[float, float] | None:
    """Koordinaten (lat, lon) einer Adresse oder None, wenn nicht auffindbar."""
    adresse = _normalisieren(adresse)
    if not adresse:
        return None
    with _sperre:
        cache = _cache_laden()
        if adresse in cache:
            treffer = cache[adresse]
            return tuple(treffer) if treffer else None
        treffer = None
        try:
            for variante in dict.fromkeys(_varianten(adresse)):
                if variante not in cache:
                    cache[variante] = _anfrage(variante)
                treffer = cache[variante]
                if treffer:
                    break
        except NetzwerkFehler:
            return None  # Nicht cachen, damit es beim nächsten Mal erneut versucht wird.
        cache[adresse] = treffer
        _cache_speichern()
        return tuple(treffer) if treffer else None


def entfernung_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Luftlinie nach der Haversine-Formel."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0 * math.asin(math.sqrt(h))
