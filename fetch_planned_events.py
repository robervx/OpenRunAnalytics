#!/usr/bin/env python3
"""
Descarga (solo lectura) el calendario planificado desde Intervals.icu y lo
deja en JSON listo para cargar en `planned_events` (ver db/schema.sql).

No escribe nada en Intervals.icu — solo GET /events. La API key se pide por
getpass en este mismo terminal: nunca se escribe en un archivo ni se comparte
fuera de esta máquina.

Uso:
    python3 fetch_planned_events.py --oldest 2026-11-16 --newest 2027-01-10
"""
from __future__ import annotations

import argparse
import getpass
import json
import sys
from pathlib import Path

import requests

BASE = "https://intervals.icu/api/v1/athlete/0"
PROFILE_URL = BASE
EVENTS_URL = f"{BASE}/events"
OUT_DIR = Path(__file__).resolve().parent / "db" / "seed"


def fetch_profile(api_key: str) -> dict:
    r = requests.get(PROFILE_URL, auth=("API_KEY", api_key), timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_events(api_key: str, oldest: str, newest: str) -> list[dict]:
    r = requests.get(
        EVENTS_URL,
        params={"oldest": oldest, "newest": newest},
        auth=("API_KEY", api_key),
        timeout=60,
    )
    print(f"[debug] GET {r.url} -> HTTP {r.status_code}", file=sys.stderr)
    r.raise_for_status()
    body = r.json()
    if not body:
        print(f"[debug] cuerpo crudo de la respuesta: {r.text[:500]}", file=sys.stderr)
    return body


def to_planned_event_row(ev: dict) -> dict:
    """Mapea el payload de Intervals al shape de la tabla planned_events."""
    start_local = ev.get("start_date_local") or ""
    return {
        "external_id": ev.get("external_id"),
        "source": "intervals",
        "intervals_event_id": ev.get("id"),
        "day": start_local[:10] if start_local else None,
        "start_at": start_local or None,
        "category": ev.get("category"),
        "name": ev.get("name"),
        "description": ev.get("description"),
        "target_type": ev.get("target"),
        "planned_distance_m": ev.get("distance") or ev.get("distance_planned"),
        "planned_duration_s": ev.get("moving_time"),
        "origin": "intervals",
        "raw": ev,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--oldest", required=True, help="YYYY-MM-DD")
    parser.add_argument("--newest", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()

    api_key = getpass.getpass("Pega tu API Key de Intervals.icu (no se guarda en ningún sitio): ").strip()
    if not api_key:
        print("Cancelado: API key vacía.", file=sys.stderr)
        return 1

    try:
        profile = fetch_profile(api_key)
        print(f"Autenticado como: {profile.get('name')} (athlete id {profile.get('id')})")
        print()
    except requests.RequestException as exc:
        print(f"Error leyendo perfil: {exc}", file=sys.stderr)
        if getattr(exc, "response", None) is not None:
            print(exc.response.text, file=sys.stderr)
        return 1

    try:
        events = fetch_events(api_key, args.oldest, args.newest)
    except requests.RequestException as exc:
        print(f"Error leyendo calendario: {exc}", file=sys.stderr)
        if getattr(exc, "response", None) is not None:
            print(exc.response.text, file=sys.stderr)
        return 1

    rows = [to_planned_event_row(ev) for ev in events]

    print(f"Periodo: {args.oldest} -> {args.newest}")
    print(f"Eventos encontrados: {len(rows)}")
    print()
    for row in sorted(rows, key=lambda r: r["day"] or ""):
        print(f"  {row['day']}  [{row['category']:<7}]  {row['name']}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUT_DIR / f"planned_events_{args.oldest}_{args.newest}.json"
    out_file.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print()
    print(f"Guardado en: {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
