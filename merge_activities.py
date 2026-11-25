#!/usr/bin/env python3
"""
merge_activities.py
Merges JSON summarized activity backups with the FIT cache (activities_cache.json).
Priority: FIT cache wins on deduplication (±5 min window).
Output: activities_cache_full.json
"""

import json
import os
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
FIT_CACHE = os.path.join(BASE, 'activities_cache.json')
OUTPUT = os.path.join(BASE, 'activities_cache_full.json')

FITNESS_DIR = os.path.join(BASE, 'DI_CONNECT', 'DI-Connect-Fitness')
JSON_FILES = [
    'rober_vx@rocketmail.com_3003_summarizedActivities.json',
    'rober_vx@rocketmail.com_1001_summarizedActivities.json',
    'rober_vx@rocketmail.com_2002_summarizedActivities.json',
    'rober_vx@rocketmail.com_0_summarizedActivities.json',
]

# -------------------------------------------------------------------
# Sport normalization map for Garmin activityType strings
# -------------------------------------------------------------------
SPORT_MAP = {
    'running': 'running',
    'trail_running': 'trail_running',
    'cycling': 'cycling',
    'indoor_cycling': 'indoor_cycling',
    'swimming': 'swimming',
    'lap_swimming': 'lap_swimming',
    'open_water_swimming': 'swimming',
    'strength_training': 'strength_training',
    'fitness_equipment': 'strength_training',
    'training': 'strength_training',
    'walking': 'walking',
    'hiking': 'hiking',
    'skiing': 'skiing',
    'snowboarding': 'snowboarding',
    'tennis': 'tennis',
    'soccer': 'soccer',
    'basketball': 'basketball',
    'yoga': 'yoga',
    'pilates': 'pilates',
    'elliptical': 'elliptical',
    'rowing': 'rowing',
    'paddling': 'paddling',
    'rock_climbing': 'rock_climbing',
    'generic': 'other',
    'other': 'other',
}

def normalize_sport(raw: str) -> str:
    if not raw:
        return 'other'
    key = str(raw).lower().strip()
    return SPORT_MAP.get(key, key)


def parse_json_activities(filepath: str) -> list:
    """Parse a Garmin summarizedActivities JSON file into unified format."""
    print(f"  Loading {os.path.basename(filepath)} ...", end=' ', flush=True)
    with open(filepath, 'rb') as fb:
        if fb.read(10).strip(b'\x00') == b'':
            print("VACÍO/CORRUPTO (skipped)")
            return []
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            raw = json.load(f)
    except Exception as e:
        print(f"ERROR ({e}) (skipped)")
        return []

    # Structure: [{"summarizedActivitiesExport": [...]}]  OR  [...]
    if isinstance(raw, list) and len(raw) > 0:
        first = raw[0]
        if isinstance(first, dict) and 'summarizedActivitiesExport' in first:
            activities = first['summarizedActivitiesExport']
        elif isinstance(first, dict) and 'activityType' in first:
            activities = raw
        else:
            # Try to flatten all summarizedActivitiesExport keys
            activities = []
            for item in raw:
                if isinstance(item, dict):
                    export = item.get('summarizedActivitiesExport', [])
                    if export:
                        activities.extend(export)
                    elif 'activityType' in item:
                        activities.append(item)
    else:
        activities = []

    results = []
    skipped = 0
    for a in activities:
        try:
            ts_ms = a.get('beginTimestamp')
            if ts_ms is None:
                skipped += 1
                continue
            ts_s = int(ts_ms) / 1000.0
            dt = datetime.fromtimestamp(ts_s, tz=timezone.utc)
            start_time = dt.strftime('%Y-%m-%dT%H:%M:%S')

            elapsed_raw = a.get('duration') or a.get('elapsedDuration')
            elapsed_s = round(float(elapsed_raw) / 1000.0, 1) if elapsed_raw else None
            if not elapsed_s or elapsed_s < 60:
                skipped += 1
                continue

            moving_raw = a.get('movingDuration')
            moving_s = round(float(moving_raw) / 1000.0, 1) if moving_raw else None

            dist_raw = a.get('distance')
            # distance in summarizedActivities is in cm
            distance_m = round(float(dist_raw) / 100.0, 1) if dist_raw else None

            elev_raw = a.get('elevationGain')
            ascent_m = round(float(elev_raw) / 100.0, 1) if elev_raw else None

            sport_raw = a.get('activityType', 'other')
            sport = normalize_sport(sport_raw)

            avg_speed_raw = a.get('avgSpeed')
            avg_speed_ms = round(float(avg_speed_raw), 4) if avg_speed_raw else None

            entry = {
                'start_time': start_time,
                'sport': sport,
                'sub_sport': None,
                'distance_m': distance_m,
                'elapsed_s': elapsed_s,
                'moving_s': moving_s,
                'avg_hr': a.get('avgHr'),
                'max_hr': a.get('maxHr'),
                'avg_speed_ms': avg_speed_ms,
                'calories': a.get('calories'),
                'ascent_m': ascent_m,
                'descent_m': None,
                'training_effect': a.get('aerobicTrainingEffect'),
                'anaerobic_te': a.get('anaerobicTrainingEffect'),
                'source': 'json_backup',
            }
            results.append(entry)
        except Exception as e:
            skipped += 1
            continue

    print(f"{len(results)} activities ({skipped} skipped)")
    return results


def load_fit_cache(filepath: str) -> list:
    """Load the FIT cache JSON."""
    print(f"  Loading FIT cache {os.path.basename(filepath)} ...", end=' ', flush=True)
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)
    # Ensure source field is set
    for a in data:
        if 'source' not in a:
            a['source'] = 'fit_cache'
    print(f"{len(data)} activities")
    return data


def to_epoch(start_time_str: str) -> float:
    """Convert start_time string to epoch seconds."""
    dt = datetime.strptime(start_time_str, '%Y-%m-%dT%H:%M:%S')
    return dt.replace(tzinfo=timezone.utc).timestamp()


def deduplicate(fit_acts: list, json_acts: list, window_s: int = 300) -> list:
    """
    Merge FIT cache + JSON backup, deduplicate by ±window_s.
    FIT cache activities take priority.
    """
    print(f"\n  Deduplicating: {len(fit_acts)} FIT + {len(json_acts)} JSON backup...")

    # Build epoch index for FIT activities
    fit_epochs = []
    for a in fit_acts:
        try:
            fit_epochs.append(to_epoch(a['start_time']))
        except Exception:
            fit_epochs.append(None)

    kept_json = []
    duplicates = 0
    for ja in json_acts:
        try:
            ja_epoch = to_epoch(ja['start_time'])
        except Exception:
            continue
        is_dup = False
        for fe in fit_epochs:
            if fe is not None and abs(ja_epoch - fe) <= window_s:
                is_dup = True
                break
        if is_dup:
            duplicates += 1
        else:
            kept_json.append(ja)

    print(f"  Duplicates removed (JSON covered by FIT): {duplicates}")
    print(f"  JSON activities kept (unique): {len(kept_json)}")

    merged = fit_acts + kept_json
    return merged


def sort_and_save(activities: list, output_path: str):
    """Sort chronologically and save."""
    def sort_key(a):
        try:
            return a['start_time']
        except Exception:
            return ''

    activities.sort(key=sort_key)
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(activities, f, indent=None, separators=(',', ':'))
    print(f"\n  Saved {len(activities)} activities to {output_path}")
    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"  File size: {size_mb:.1f} MB")


def print_stats(activities: list):
    """Print breakdown by year and source."""
    from collections import Counter
    years = Counter()
    sources = Counter()
    sports = Counter()
    for a in activities:
        try:
            year = a['start_time'][:4]
            years[year] += 1
        except Exception:
            pass
        sources[a.get('source', 'unknown')] += 1
        sports[a.get('sport', 'unknown')] += 1

    print("\n--- Activities by Year ---")
    for y in sorted(years.keys()):
        print(f"  {y}: {years[y]}")

    print("\n--- Activities by Source ---")
    for s, c in sources.most_common():
        print(f"  {s}: {c}")

    print("\n--- Top Sports ---")
    for s, c in sports.most_common(10):
        print(f"  {s}: {c}")

    dates = sorted([a['start_time'] for a in activities if a.get('start_time')])
    if dates:
        print(f"\n  Date range: {dates[0]} → {dates[-1]}")
    print(f"  TOTAL: {len(activities)} activities")


def main():
    print("=" * 60)
    print("MERGE ACTIVITIES")
    print("=" * 60)

    # 1. Load JSON backup files
    print("\n[1] Loading JSON backup files...")
    all_json = []
    for fname in JSON_FILES:
        fpath = os.path.join(FITNESS_DIR, fname)
        if os.path.exists(fpath):
            acts = parse_json_activities(fpath)
            all_json.extend(acts)
        else:
            print(f"  SKIPPED (not found): {fname}")

    print(f"\n  Total JSON activities loaded: {len(all_json)}")

    # 2. Load FIT cache
    print("\n[2] Loading FIT cache...")
    fit_acts = load_fit_cache(FIT_CACHE)

    # 3. Deduplicate
    print("\n[3] Deduplicating (FIT cache wins)...")
    merged = deduplicate(fit_acts, all_json, window_s=300)

    # 4. Sort and save
    print("\n[4] Sorting and saving...")
    sort_and_save(merged, OUTPUT)

    # 5. Stats
    print("\n[5] Statistics:")
    print_stats(merged)

    print("\nDone. Output: activities_cache_full.json")


if __name__ == '__main__':
    main()
