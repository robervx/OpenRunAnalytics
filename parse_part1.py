#!/usr/bin/env python3
"""
parse_part1.py
Parses ~8840 FIT files from UploadedFiles_0-_Part1/ using parallel workers.
Saves to activities_cache_part1.json, then merges with activities_cache_full.json.

USAGE (run manually, takes ~1-2 hours):
    python3 /Users/Rober/Desktop/Garmin_Rober_Historico/parse_part1.py

REQUIREMENTS:
    pip install fitparse
"""

import fitparse
import os
import json
import glob
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone

BASE_FIT = '/Users/Rober/Desktop/Garmin_Rober_Historico/DI_CONNECT/DI-Connect-Uploaded-Files/UploadedFiles_0-_Part1/'
OUTPUT_PART1 = '/Users/Rober/Desktop/Garmin_Rober_Historico/activities_cache_part1.json'
FULL_CACHE = '/Users/Rober/Desktop/Garmin_Rober_Historico/activities_cache_full.json'
DEDUP_WINDOW_S = 300  # ±5 minutes


def parse_fit(path: str):
    """Parse a single FIT file and return the session record as a dict, or None."""
    try:
        ff = fitparse.FitFile(path)
        for record in ff.get_messages('session'):
            fields = {f.name: f.value for f in record.fields}
            ts = fields.get('start_time')
            if ts is None:
                return None

            elapsed = fields.get('total_elapsed_time')
            if not elapsed or float(elapsed) < 60:
                return None

            sport_raw = str(fields.get('sport', 'generic')).lower()
            sub_sport_raw = str(fields.get('sub_sport', '')).lower()
            sport = sport_raw

            # Sport normalization
            if sport_raw in ('training', 'fitness_equipment', 'gym_and_fitness_equipment'):
                sport = 'strength_training'
            if 'indoor_cycling' in sub_sport_raw or 'spin' in sub_sport_raw or 'virtual_activity' in sub_sport_raw:
                sport = 'indoor_cycling'
            if sub_sport_raw in ('trail',):
                sport = 'trail_running'
            if 'lap_swimming' in sub_sport_raw or 'pool_swimming' in sub_sport_raw:
                sport = 'lap_swimming'
            if 'open_water' in sub_sport_raw:
                sport = 'swimming'

            dist = fields.get('total_distance')
            moving = fields.get('total_moving_time')
            avg_speed = fields.get('avg_speed')

            return {
                'start_time': ts.strftime('%Y-%m-%dT%H:%M:%S'),
                'sport': sport,
                'sub_sport': sub_sport_raw,
                'distance_m': round(float(dist), 1) if dist else None,
                'elapsed_s': round(float(elapsed), 1),
                'moving_s': round(float(moving), 1) if moving else None,
                'avg_hr': fields.get('avg_heart_rate'),
                'max_hr': fields.get('max_heart_rate'),
                'avg_speed_ms': round(float(avg_speed), 4) if avg_speed else None,
                'calories': fields.get('total_calories'),
                'ascent_m': fields.get('total_ascent'),
                'descent_m': fields.get('total_descent'),
                'training_effect': fields.get('total_training_effect'),
                'anaerobic_te': fields.get('total_anaerobic_training_effect'),
                'source': 'fit_part1',
            }
    except Exception:
        return None
    return None


def to_epoch(start_time_str: str) -> float:
    dt = datetime.strptime(start_time_str, '%Y-%m-%dT%H:%M:%S')
    return dt.replace(tzinfo=timezone.utc).timestamp()


def deduplicate_merge(new_acts: list, existing_acts: list, window_s: int = DEDUP_WINDOW_S) -> list:
    """
    Merge new_acts into existing_acts, deduplicating by ±window_s.
    Existing activities take priority.
    """
    print(f"\nDeduplicating: {len(existing_acts)} existing + {len(new_acts)} new Part1...")

    existing_epochs = []
    for a in existing_acts:
        try:
            existing_epochs.append(to_epoch(a['start_time']))
        except Exception:
            existing_epochs.append(None)

    kept_new = []
    duplicates = 0
    for na in new_acts:
        try:
            na_epoch = to_epoch(na['start_time'])
        except Exception:
            continue
        is_dup = any(
            fe is not None and abs(na_epoch - fe) <= window_s
            for fe in existing_epochs
        )
        if is_dup:
            duplicates += 1
        else:
            kept_new.append(na)

    print(f"  Duplicates (Part1 covered by existing): {duplicates}")
    print(f"  Part1 activities kept (unique): {len(kept_new)}")

    merged = existing_acts + kept_new
    merged.sort(key=lambda a: a.get('start_time', ''))
    return merged


def main():
    print("=" * 60)
    print("PARSE PART1 FIT FILES")
    print("=" * 60)

    # Collect all FIT files
    fit_files = glob.glob(os.path.join(BASE_FIT, '**', '*.fit'), recursive=True)
    fit_files += glob.glob(os.path.join(BASE_FIT, '**', '*.FIT'), recursive=True)
    fit_files = list(set(fit_files))
    total = len(fit_files)
    print(f"\nFound {total} FIT files in {BASE_FIT}")

    if total == 0:
        print("ERROR: No FIT files found. Check the path.")
        return

    start_time = time.time()
    results = []
    errors = 0
    processed = 0

    print(f"\nParsing with ThreadPoolExecutor(max_workers=8) ...")
    print("Progress updates every 1000 files.\n")

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {executor.submit(parse_fit, fp): fp for fp in fit_files}

        for future in as_completed(futures):
            processed += 1
            result = future.result()
            if result is not None:
                results.append(result)
            else:
                errors += 1

            if processed % 1000 == 0:
                elapsed = time.time() - start_time
                rate = processed / elapsed if elapsed > 0 else 0
                eta = (total - processed) / rate if rate > 0 else 0
                print(
                    f"  [{processed}/{total}] "
                    f"Valid: {len(results)} | Errors/skipped: {errors} | "
                    f"Rate: {rate:.0f}/s | ETA: {eta:.0f}s"
                )

    elapsed_total = time.time() - start_time
    print(f"\nParsing complete in {elapsed_total:.0f}s")
    print(f"Valid sessions: {len(results)} | Errors/skipped: {errors}")

    # Save Part1 cache
    results.sort(key=lambda a: a.get('start_time', ''))
    print(f"\nSaving {len(results)} activities to {OUTPUT_PART1} ...")
    with open(OUTPUT_PART1, 'w', encoding='utf-8') as f:
        json.dump(results, f, separators=(',', ':'))
    size_mb = os.path.getsize(OUTPUT_PART1) / (1024 * 1024)
    print(f"  Saved. File size: {size_mb:.1f} MB")

    # Merge with full cache
    if os.path.exists(FULL_CACHE):
        print(f"\nMerging with {FULL_CACHE} ...")
        with open(FULL_CACHE, 'r', encoding='utf-8') as f:
            existing = json.load(f)
        merged = deduplicate_merge(results, existing, window_s=DEDUP_WINDOW_S)
    else:
        print(f"\nNo full cache found at {FULL_CACHE}. Saving Part1 as full cache.")
        merged = results

    print(f"\nSaving merged cache ({len(merged)} activities) to {FULL_CACHE} ...")
    with open(FULL_CACHE, 'w', encoding='utf-8') as f:
        json.dump(merged, f, separators=(',', ':'))
    size_mb = os.path.getsize(FULL_CACHE) / (1024 * 1024)
    print(f"  Saved. File size: {size_mb:.1f} MB")

    # Stats by year
    from collections import Counter
    years = Counter(a['start_time'][:4] for a in merged if a.get('start_time'))
    print("\n--- Merged activities by year ---")
    for y in sorted(years.keys()):
        print(f"  {y}: {years[y]}")
    print(f"  TOTAL: {len(merged)}")

    print(f"\nDone. Re-run export_csv.py to refresh the CSV files.")


if __name__ == '__main__':
    main()
