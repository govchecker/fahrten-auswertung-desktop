#!/bin/sh
# Startet die Fahrten-Auswertung ohne AppImage direkt aus dem Quellordner (zum Entwickeln).
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
    python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
fi
exec .venv/bin/python desktop.py "$@"
