#!/usr/bin/env python3
"""Solo lectura: imprime el JSON completo de la actividad más reciente, para
ver los nombres de campo exactos que usa Intervals.icu (training effect,
carga, etc). No modifica nada."""
import getpass
import json
import requests

BASE = "https://intervals.icu/api/v1/athlete/0"

api_key = getpass.getpass("Pega tu API Key de Intervals.icu: ").strip()
r = requests.get(
    f"{BASE}/activities",
    params={"oldest": "2026-11-20", "newest": "2026-11-25"},
    auth=("API_KEY", api_key),
    timeout=30,
)
r.raise_for_status()
acts = r.json()
print(f"{len(acts)} actividades en el rango\n")
if acts:
    print(json.dumps(acts[-1], indent=2, ensure_ascii=False))
