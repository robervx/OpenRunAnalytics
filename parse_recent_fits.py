#!/usr/bin/env python3
"""
Parser rápido: solo Part2 (2022-2025), Part3 (2025) y Part4 (2026)
Cubre exactamente los datos que faltan en los JSON de actividades.
"""
import fitparse, os, json
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = '/Users/Rober/Desktop/Garmin_Rober_Historico/DI_CONNECT/DI-Connect-Uploaded-Files/'
# Solo los 3 parts que cubren 2022-2026 (datos ausentes en JSON)
PARTS = ['UploadedFiles_0-_Part2', 'UploadedFiles_0-_Part3', 'UploadedFiles_20260094-_Part1']
OUTPUT = '/Users/Rober/Desktop/Garmin_Rober_Historico/activities_cache.json'

def parse_fit(path):
    try:
        ff = fitparse.FitFile(path)
        for record in ff.get_messages('session'):
            fields = {f.name: f.value for f in record.fields}
            ts = fields.get('start_time')
            if ts is None:
                return None
            elapsed = fields.get('total_elapsed_time')
            if not elapsed or elapsed < 60:
                return None

            sport_raw = str(fields.get('sport', 'generic')).lower()
            sub_sport = str(fields.get('sub_sport', '')).lower()
            sport = sport_raw
            if sport_raw in ('training', 'fitness_equipment'):
                sport = 'strength_training'
            if 'indoor_cycling' in sub_sport or 'spin' in sub_sport:
                sport = 'indoor_cycling'
            if sub_sport in ('trail',):
                sport = 'trail_running'
            if 'lap_swimming' in sub_sport or 'pool' in sub_sport:
                sport = 'lap_swimming'

            dist = fields.get('total_distance')
            moving = fields.get('total_moving_time')

            return {
                'start_time': ts.strftime('%Y-%m-%dT%H:%M:%S'),
                'sport': sport,
                'sub_sport': sub_sport,
                'distance_m': round(float(dist), 1) if dist else None,
                'elapsed_s': round(float(elapsed), 1),
                'moving_s': round(float(moving), 1) if moving else None,
                'avg_hr': fields.get('avg_heart_rate'),
                'max_hr': fields.get('max_heart_rate'),
                'avg_speed_ms': round(float(fields.get('avg_speed') or 0), 4),
                'calories': fields.get('total_calories'),
                'ascent_m': fields.get('total_ascent'),
                'descent_m': fields.get('total_descent'),
                'training_effect': fields.get('total_training_effect'),
                'anaerobic_te': fields.get('total_anaerobic_training_effect'),
            }
    except Exception:
        return None

def main():
    paths = []
    for part in PARTS:
        d = os.path.join(BASE, part)
        if os.path.isdir(d):
            for f in os.listdir(d):
                if f.endswith('.fit'):
                    paths.append(os.path.join(d, f))

    total = len(paths)
    print(f"Archivos a procesar: {total} (Part2+3+4, años 2022-2026)", flush=True)

    activities = []
    done = 0

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(parse_fit, p): p for p in paths}
        for future in as_completed(futures):
            done += 1
            result = future.result()
            if result:
                activities.append(result)
            if done % 1000 == 0:
                print(f"  {done}/{total} ({done/total*100:.0f}%) — válidas: {len(activities)}", flush=True)

    activities.sort(key=lambda x: x['start_time'])
    print(f"\nCompleto: {len(activities)} actividades válidas de {total} archivos")
    if activities:
        print(f"Rango: {activities[0]['start_time'][:10]} → {activities[-1]['start_time'][:10]}")

    with open(OUTPUT, 'w') as f:
        json.dump(activities, f, separators=(',', ':'))
    size = os.path.getsize(OUTPUT) // 1024
    print(f"Guardado: {OUTPUT} ({size} KB)", flush=True)
    print("DONE", flush=True)

if __name__ == '__main__':
    main()
