#!/usr/bin/env python3
"""
Descarga (solo lectura) actividades desde Intervals.icu y las fusiona en
activities_cache_full.json, en el mismo shape que ya usa build_dashboard.py.

No modifica nada en Intervals.icu — solo GET /activities. La API key se pide
por getpass: nunca se escribe en un archivo ni se comparte fuera de esta
máquina.

Fusiona por start_time (dedup): si una actividad con el mismo start_time ya
existe en el caché, no se duplica. Así se puede relanzar sin miedo a
solapar con el rango ya cargado.

Uso:
    python3 fetch_intervals_activities.py --oldest 2026-05-10 --newest 2026-11-25
"""
from __future__ import annotations

import argparse
import getpass
import json
import re
import sys
from pathlib import Path

import requests

BASE = "https://intervals.icu/api/v1/athlete/0"
ACTIVITIES_URL = f"{BASE}/activities"
CACHE_FILE = Path(__file__).resolve().parent / "activities_cache_full.json"


def normalize_sport(key: str) -> str:
    k = str(key or '').lower()
    if 'trail' in k: return 'trail_running'
    if 'run' in k: return 'running'
    if 'virtualride' in k or 'indoor' in k or 'spin' in k: return 'indoor_cycling'
    if 'ride' in k or 'cycl' in k or 'bike' in k: return 'cycling'
    if 'swim' in k: return 'swimming'
    if 'weighttraining' in k or 'strength' in k or 'workout' in k: return 'strength_training'
    if 'walk' in k or 'hik' in k: return 'walking'
    return 'other'


RPE_RE = re.compile(r'RPE\s*:?\s*(\d{1,2})', re.IGNORECASE)
TAG_RE = re.compile(r'#(\w+)')


def extract_rpe_and_tags(description: str | None) -> tuple[int | None, list[str]]:
    """Convención manual, ver docs/CAPTURA_SENSACION.md: 'RPE 7' + '#tags'
    en la descripción de la actividad en Intervals.icu."""
    if not description:
        return None, []
    rpe = None
    m = RPE_RE.search(description)
    if m:
        val = int(m.group(1))
        if 1 <= val <= 10:
            rpe = val
    tags = TAG_RE.findall(description)
    return rpe, tags


def to_cache_row(act: dict) -> dict | None:
    st = act.get('start_date_local') or act.get('start_date')
    if not st:
        return None
    elapsed = float(act.get('elapsed_time') or act.get('moving_time') or 0)
    if elapsed < 60:
        return None
    dist_m = float(act.get('distance') or 0)
    avg_speed = dist_m / elapsed if elapsed > 0 else 0
    rpe, tags = extract_rpe_and_tags(act.get('description'))
    return {
        'start_time':      st[:19],
        'sport':           normalize_sport(act.get('type')),
        'sub_sport':       None,
        'distance_m':      round(dist_m, 1),
        'elapsed_s':       round(elapsed, 1),
        'moving_s':        round(float(act.get('moving_time') or elapsed), 1),
        'avg_hr':          act.get('average_heartrate') or act.get('icu_average_hr'),
        'max_hr':          act.get('max_heartrate'),
        'avg_speed_ms':    round(avg_speed, 4),
        'calories':        act.get('calories'),
        'ascent_m':        act.get('total_elevation_gain'),
        'descent_m':       None,
        # Garmin's Training Effect (0-5) no existe en Intervals.icu — en su
        # lugar, Intervals ya calcula tiempo real por zona de FC, que es
        # justo lo que necesita compute_te_distribution() para clasificar
        # la sesión (ver build_dashboard.py).
        'training_effect': None,
        'anaerobic_te':    None,
        'hr_zone_times':   act.get('icu_hr_zone_times'),  # segundos en cada zona 1..7
        'training_load':   act.get('icu_training_load'),
        # TODO verificar nombre real del campo contra una respuesta real de la
        # API (no se ha podido comprobar en esta sesión, sin acceso a Intervals.icu) -- candidatos típicos de su esquema.
        'avg_cadence':     act.get('icu_average_cadence') or act.get('average_cadence'),
        'rpe':             rpe,            # ver docs/CAPTURA_SENSACION.md
        'sensation_tags':  tags,
        'source':          'intervals',
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--oldest", required=True, help="YYYY-MM-DD")
    parser.add_argument("--newest", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    api_key = getpass.getpass("Pega tu API Key de Intervals.icu: ").strip()
    if not api_key:
        print("Cancelado: API key vacía.", file=sys.stderr)
        return 1

    try:
        r = requests.get(
            ACTIVITIES_URL,
            params={"oldest": args.oldest, "newest": args.newest},
            auth=("API_KEY", api_key),
            timeout=60,
        )
        r.raise_for_status()
        raw_acts = r.json()
    except requests.RequestException as exc:
        print(f"Error leyendo actividades: {exc}", file=sys.stderr)
        if getattr(exc, "response", None) is not None:
            print(exc.response.text, file=sys.stderr)
        return 1

    new_rows = [row for row in (to_cache_row(a) for a in raw_acts) if row]
    print(f"Actividades recibidas de Intervals en el rango: {len(raw_acts)}")
    print(f"Válidas (>=60s) tras transformar: {len(new_rows)}")

    existing = json.loads(CACHE_FILE.read_text(encoding="utf-8")) if CACHE_FILE.exists() else []
    seen = {a.get("start_time") for a in existing}

    added = 0
    for row in new_rows:
        if row["start_time"] in seen:
            continue
        existing.append(row)
        seen.add(row["start_time"])
        added += 1

    existing.sort(key=lambda a: a.get("start_time") or "")
    CACHE_FILE.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Añadidas (nuevas, sin duplicar): {added}")
    print(f"Total en caché ahora: {len(existing)}")
    print(f"Guardado en: {CACHE_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
