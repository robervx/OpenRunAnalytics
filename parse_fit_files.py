#!/usr/bin/env python3
"""
Extractor de datos de archivos FIT de Garmin.
Genera activities_cache.json con todos los datos de actividades 2015-2026.
"""
import fitparse
import os
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.join(PROJECT_DIR, 'DI_CONNECT', 'DI-Connect-Uploaded-Files') + '/'
PARTS = [
    'UploadedFiles_0-_Part1',
    'UploadedFiles_0-_Part2',
    'UploadedFiles_0-_Part3',
    'UploadedFiles_20260094-_Part1',
]
OUTPUT = os.path.join(PROJECT_DIR, 'activities_cache.json')

SPORT_MAP = {
    'running': 'running',
    'cycling': 'cycling',
    'swimming': 'swimming',
    'training': 'strength_training',
    'generic': 'other',
    'fitness_equipment': 'strength_training',
    'multisport': 'multisport',
    'walking': 'walking',
    'hiking': 'hiking',
    'transition': None,
}

# Bloque G (ver docs/PERFIL_CORREDOR.md): total_moving_time del resumen
# 'session' viene vacío en el 100% de las actividades de running del
# histórico FIT. Se reconstruye desde los mensajes 'record' (uno por
# segundo aprox.) sumando el tiempo con velocidad instantánea por encima
# de este umbral — por debajo se considera parado (semáforo, nudo de
# zapatilla, cruce). 0.5 m/s ~ 1.8 km/h, más lento que cualquier marcha.
MOVING_SPEED_THRESHOLD_MS = 0.5
# Huecos de timestamp mayores a esto no suman (pérdida de señal GPS o
# pausa manual del reloj) — evita inflar moving_s con saltos grandes.
MAX_GAP_S = 30

def compute_real_moving_s(ff):
    records = list(ff.get_messages('record'))
    if len(records) < 2:
        return None
    moving_s = 0.0
    prev_ts = None
    for r in records:
        ts = None
        speed = None
        for f in r.fields:
            if f.name == 'timestamp':
                ts = f.value
            elif f.name == 'enhanced_speed' and f.value is not None:
                speed = f.value
            elif f.name == 'speed' and speed is None and f.value is not None:
                speed = f.value
        if ts is None:
            continue
        if prev_ts is not None and speed is not None and speed >= MOVING_SPEED_THRESHOLD_MS:
            delta = (ts - prev_ts).total_seconds()
            if 0 < delta <= MAX_GAP_S:
                moving_s += delta
        prev_ts = ts
    return round(moving_s, 1) if moving_s > 0 else None

def parse_fit(path):
    try:
        ff = fitparse.FitFile(path)
        for record in ff.get_messages('session'):
            fields = {}
            for f in record.fields:
                fields[f.name] = f.value

            ts = fields.get('start_time')
            if ts is None:
                return None

            sport_raw = str(fields.get('sport', 'generic')).lower()
            sub_sport = str(fields.get('sub_sport', '')).lower()

            # Normalizar deporte
            sport = sport_raw
            if sport_raw == 'training' or sport_raw == 'fitness_equipment':
                sport = 'strength_training'
            if sub_sport in ('indoor_cycling', 'spin'):
                sport = 'indoor_cycling'
            if sub_sport in ('treadmill',):
                sport = 'treadmill_running'
            if sub_sport in ('trail',):
                sport = 'trail_running'
            if sub_sport in ('lap_swimming', 'pool_swimming'):
                sport = 'lap_swimming'

            dist = fields.get('total_distance')  # en metros (fitparse StandardUnits)
            elapsed = fields.get('total_elapsed_time')  # segundos
            moving = fields.get('total_moving_time')  # segundos

            # Filtrar actividades sin datos útiles
            if elapsed is None or elapsed < 60:
                return None

            real_moving_s = compute_real_moving_s(ff)

            return {
                'start_time': ts.strftime('%Y-%m-%dT%H:%M:%S') if hasattr(ts, 'strftime') else str(ts),
                'sport': sport,
                'sub_sport': sub_sport,
                'distance_m': round(float(dist), 1) if dist else None,
                'elapsed_s': round(float(elapsed), 1) if elapsed else None,
                'moving_s': round(float(moving), 1) if moving else None,
                'real_moving_s': real_moving_s,  # Bloque G — desde records, ver nota arriba
                'avg_hr': fields.get('avg_heart_rate'),
                'max_hr': fields.get('max_heart_rate'),
                'avg_speed_ms': round(float(fields.get('avg_speed', 0) or 0), 4),
                'max_speed_ms': round(float(fields.get('max_speed', 0) or 0), 4),
                'calories': fields.get('total_calories'),
                'ascent_m': fields.get('total_ascent'),
                'descent_m': fields.get('total_descent'),
                'avg_cadence': fields.get('avg_cadence') or fields.get('avg_running_cadence'),
                'training_effect': fields.get('total_training_effect'),
                'anaerobic_te': fields.get('total_anaerobic_training_effect'),
                'vo2max': fields.get('enhanced_avg_respiration_rate'),  # approx
            }
    except Exception:
        return None

def collect_paths():
    paths = []
    for part in PARTS:
        d = os.path.join(BASE, part)
        if os.path.isdir(d):
            for fname in os.listdir(d):
                if fname.endswith('.fit'):
                    paths.append(os.path.join(d, fname))
    return paths

def main():
    paths = collect_paths()
    total = len(paths)
    print(f"Total archivos FIT: {total}", flush=True)

    activities = []
    errors = 0
    done = 0

    with ThreadPoolExecutor(max_workers=6) as executor:
        futures = {executor.submit(parse_fit, p): p for p in paths}
        for future in as_completed(futures):
            done += 1
            result = future.result()
            if result:
                activities.append(result)
            else:
                errors += 1
            if done % 1000 == 0:
                pct = done / total * 100
                print(f"  {done}/{total} ({pct:.0f}%) — válidas: {len(activities)}", flush=True)

    # Ordenar por fecha
    activities.sort(key=lambda x: x['start_time'])

    print(f"\nCompletado: {len(activities)} actividades válidas, {errors} errores/vacíos")
    if activities:
        print(f"Rango: {activities[0]['start_time'][:10]} → {activities[-1]['start_time'][:10]}")

    with open(OUTPUT, 'w') as f:
        json.dump(activities, f, separators=(',', ':'))
    print(f"Guardado en: {OUTPUT} ({os.path.getsize(OUTPUT)//1024}KB)")

if __name__ == '__main__':
    main()
