#!/usr/bin/env python3
"""
export_csv.py
Generates activities_master.csv and sleep_master.csv from the unified activity cache,
sleep data, VO2Max, and training load metrics.
"""

import json
import os
import csv
import glob
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from collections import defaultdict

# FIT timestamps are seconds since UTC 1989-12-31 (FIT protocol spec) and
# fitparse decodes them to naive-UTC datetimes; the JSON-backup path in
# merge_activities.py also builds its start_time as UTC. Convert to local
# time here so 'date'/'hour'/'weekday' reflect wall-clock time, not UTC.
LOCAL_TZ = ZoneInfo('Europe/Madrid')

BASE = os.path.dirname(os.path.abspath(__file__))
FULL_CACHE = os.path.join(BASE, 'activities_cache_full.json')
CACHE = os.path.join(BASE, 'activities_cache.json')
WELLNESS_DIR = os.path.join(BASE, 'DI_CONNECT', 'DI-Connect-Wellness')
METRICS_DIR = os.path.join(BASE, 'DI_CONNECT', 'DI-Connect-Metrics')
OUT_ACTIVITIES = os.path.join(BASE, 'activities_master.csv')
OUT_SLEEP = os.path.join(BASE, 'sleep_master.csv')

RUNNING_SPORTS = {'running', 'trail_running', 'lap_swimming'}  # pace meaningful for running


# -------------------------------------------------------------------
# Loaders
# -------------------------------------------------------------------

def load_activities() -> list:
    path = FULL_CACHE if os.path.exists(FULL_CACHE) else CACHE
    print(f"Loading activities from {os.path.basename(path)} ...", end=' ', flush=True)
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    print(f"{len(data)} activities")
    return data


def load_sleep() -> dict:
    """
    Returns dict: calendarDate (str 'YYYY-MM-DD') ->
        {deep_s, light_s, rem_s, awake_s}  (summed across multiple entries per day)
    """
    print("Loading sleep data ...", end=' ', flush=True)
    pattern = os.path.join(WELLNESS_DIR, '*sleepData*.json')
    files = sorted(glob.glob(pattern))

    daily = defaultdict(lambda: {'deep_s': 0, 'light_s': 0, 'rem_s': 0, 'awake_s': 0, 'count': 0})

    for fpath in files:
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            if not content or content == 'null':
                continue
            records = json.loads(content)
            if not isinstance(records, list):
                continue
            for r in records:
                date = r.get('calendarDate')
                if not date:
                    continue
                deep = r.get('deepSleepSeconds', 0) or 0
                light = r.get('lightSleepSeconds', 0) or 0
                rem = r.get('remSleepSeconds', 0) or 0
                awake = r.get('awakeSleepSeconds', 0) or 0
                # Skip OFF_WRIST / zero entries only if ALL are zero
                if deep == 0 and light == 0 and rem == 0:
                    continue
                daily[date]['deep_s'] += deep
                daily[date]['light_s'] += light
                daily[date]['rem_s'] += rem
                daily[date]['awake_s'] += awake
                daily[date]['count'] += 1
        except Exception as e:
            pass  # skip malformed files silently

    print(f"{len(daily)} nights with sleep data")
    return dict(daily)


def load_vo2max() -> dict:
    """
    Returns dict: calendarDate -> max vo2MaxValue for that date.
    """
    print("Loading VO2Max data ...", end=' ', flush=True)
    pattern = os.path.join(METRICS_DIR, 'MetricsMaxMetData_*.json')
    files = sorted(glob.glob(pattern))

    daily = {}
    total = 0
    for fpath in files:
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                records = json.load(f)
            for r in records:
                date = r.get('calendarDate')
                val = r.get('vo2MaxValue')
                if date and val is not None:
                    try:
                        val = float(val)
                        if date not in daily or val > daily[date]:
                            daily[date] = val
                        total += 1
                    except Exception:
                        pass
        except Exception:
            pass

    print(f"{len(daily)} dates with VO2Max ({total} raw records)")
    return daily


def load_training_history() -> dict:
    """
    Returns dict: calendarDate -> {weekly_load, training_status}
    When multiple records exist for same date, keep latest (by timestamp).
    """
    print("Loading training history ...", end=' ', flush=True)
    pattern = os.path.join(METRICS_DIR, 'TrainingHistory_*.json')
    files = sorted(glob.glob(pattern))

    daily = {}
    total = 0
    for fpath in files:
        try:
            with open(fpath, 'r', encoding='utf-8') as f:
                records = json.load(f)
            for r in records:
                date = r.get('calendarDate')
                if not date:
                    continue
                load = r.get('weeklyTrainingLoadSum')
                status = r.get('trainingStatus')
                ts = r.get('timestamp', '')
                # Keep the record with latest timestamp per date
                if date not in daily or ts > daily[date].get('_ts', ''):
                    daily[date] = {
                        'weekly_load': load,
                        'training_status': status,
                        '_ts': ts,
                    }
                total += 1
        except Exception:
            pass

    print(f"{len(daily)} dates with training history ({total} raw records)")
    return daily


# -------------------------------------------------------------------
# Lookup helpers
# -------------------------------------------------------------------

def get_sleep_for_activity(act_date: str, sleep_dict: dict) -> dict:
    """
    Return sleep data for the night BEFORE the activity (or same day).
    Priority: day before > same day > None
    """
    try:
        dt = datetime.strptime(act_date, '%Y-%m-%d')
        prev = (dt - timedelta(days=1)).strftime('%Y-%m-%d')
    except Exception:
        return {}
    return sleep_dict.get(prev) or sleep_dict.get(act_date) or {}


def get_closest_vo2max(act_date: str, vo2_dict: dict, window_days: int = 7):
    """Return the closest VO2Max value within ±window_days."""
    if not vo2_dict:
        return None
    try:
        target = datetime.strptime(act_date, '%Y-%m-%d')
    except Exception:
        return None

    best_val = None
    best_diff = window_days + 1
    for date_str, val in vo2_dict.items():
        try:
            d = datetime.strptime(date_str, '%Y-%m-%d')
            diff = abs((d - target).days)
            if diff <= window_days and diff < best_diff:
                best_diff = diff
                best_val = val
        except Exception:
            pass
    return best_val


def round_safe(val, digits=2):
    try:
        return round(float(val), digits)
    except (TypeError, ValueError):
        return None


# -------------------------------------------------------------------
# CSV generation
# -------------------------------------------------------------------

def build_activities_csv(activities: list, sleep_dict: dict, vo2_dict: dict, train_dict: dict):
    print(f"\nGenerating {OUT_ACTIVITIES} ...")

    fieldnames = [
        'date', 'start_time', 'hour', 'year', 'month', 'weekday',
        'sport', 'sub_sport',
        'distance_km', 'elapsed_min', 'moving_min', 'pace_min_km',
        'avg_hr', 'max_hr', 'avg_cadence', 'calories', 'ascent_m', 'descent_m',
        'training_effect', 'anaerobic_te',
        'avg_speed_ms',
        'source',
        'sleep_total_h', 'sleep_deep_h', 'sleep_rem_h', 'sleep_light_h',
        'daily_vo2max',
        'weekly_load', 'training_status',
    ]

    rows_written = 0
    rows_skipped = 0

    with open(OUT_ACTIVITIES, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for a in activities:
            try:
                st = a.get('start_time', '')
                if not st:
                    rows_skipped += 1
                    continue

                dt_utc = datetime.strptime(st, '%Y-%m-%dT%H:%M:%S').replace(tzinfo=timezone.utc)
                dt = dt_utc.astimezone(LOCAL_TZ)
                act_date = dt.strftime('%Y-%m-%d')

                elapsed_s = a.get('elapsed_s')
                # Bloque G: total_moving_time del FIT viene vacío en el 100%
                # de las actividades de running — usar real_moving_s
                # (reconstruido desde records) antes que elapsed_s.
                moving_s = a.get('real_moving_s') or a.get('moving_s')
                dist_m = a.get('distance_m')
                sport = a.get('sport', 'other')

                dist_km = round_safe(dist_m / 1000.0, 3) if dist_m else None
                elapsed_min = round_safe(elapsed_s / 60.0, 2) if elapsed_s else None
                moving_min = round_safe(moving_s / 60.0, 2) if moving_s else None

                # Pace only for running sports with valid distance — sobre
                # tiempo en movimiento real, no de reloj (ver nota arriba)
                pace_min_km = None
                pace_basis_min = moving_min or elapsed_min
                if sport in ('running', 'trail_running') and dist_km and dist_km > 0 and pace_basis_min:
                    pace_min_km = round_safe(pace_basis_min / dist_km, 3)

                # Sleep (night before)
                slp = get_sleep_for_activity(act_date, sleep_dict)
                deep_s = slp.get('deep_s', 0)
                light_s = slp.get('light_s', 0)
                rem_s = slp.get('rem_s', 0)
                awake_s = slp.get('awake_s', 0)
                total_s = deep_s + light_s + rem_s + awake_s
                sleep_total_h = round_safe(total_s / 3600.0, 2) if total_s else None
                sleep_deep_h = round_safe(deep_s / 3600.0, 2) if deep_s else None
                sleep_rem_h = round_safe(rem_s / 3600.0, 2) if rem_s else None
                sleep_light_h = round_safe(light_s / 3600.0, 2) if light_s else None

                # VO2Max (closest ±7 days)
                vo2 = get_closest_vo2max(act_date, vo2_dict, window_days=7)

                # Training load (same day)
                th = train_dict.get(act_date, {})
                weekly_load = th.get('weekly_load')
                training_status = th.get('training_status')

                row = {
                    'date': act_date,
                    'start_time': dt.strftime('%Y-%m-%dT%H:%M:%S'),
                    'hour': dt.hour,
                    'year': dt.year,
                    'month': dt.month,
                    'weekday': dt.strftime('%A'),
                    'sport': sport,
                    'sub_sport': a.get('sub_sport') or '',
                    'distance_km': dist_km,
                    'elapsed_min': elapsed_min,
                    'moving_min': moving_min,
                    'pace_min_km': pace_min_km,
                    'avg_hr': a.get('avg_hr'),
                    'max_hr': a.get('max_hr'),
                    'avg_cadence': a.get('avg_cadence'),
                    'calories': a.get('calories'),
                    'ascent_m': a.get('ascent_m'),
                    'descent_m': a.get('descent_m'),
                    'training_effect': a.get('training_effect'),
                    'anaerobic_te': a.get('anaerobic_te'),
                    'avg_speed_ms': a.get('avg_speed_ms'),
                    'source': a.get('source', 'unknown'),
                    'sleep_total_h': sleep_total_h,
                    'sleep_deep_h': sleep_deep_h,
                    'sleep_rem_h': sleep_rem_h,
                    'sleep_light_h': sleep_light_h,
                    'daily_vo2max': vo2,
                    'weekly_load': weekly_load,
                    'training_status': training_status,
                }
                writer.writerow(row)
                rows_written += 1

            except Exception as e:
                rows_skipped += 1
                continue

    size_kb = os.path.getsize(OUT_ACTIVITIES) / 1024
    print(f"  activities_master.csv: {rows_written} rows, {size_kb:.0f} KB ({rows_skipped} skipped)")
    return rows_written


def build_sleep_csv(sleep_dict: dict):
    print(f"\nGenerating {OUT_SLEEP} ...")

    fieldnames = ['date', 'total_h', 'deep_h', 'rem_h', 'light_h', 'awake_h', 'quality_score']
    rows_written = 0

    with open(OUT_SLEEP, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for date in sorted(sleep_dict.keys()):
            s = sleep_dict[date]
            deep_s = s.get('deep_s', 0)
            light_s = s.get('light_s', 0)
            rem_s = s.get('rem_s', 0)
            awake_s = s.get('awake_s', 0)
            total_s = deep_s + light_s + rem_s + awake_s

            if total_s == 0:
                continue

            total_h = round(total_s / 3600.0, 2)
            deep_h = round(deep_s / 3600.0, 2)
            rem_h = round(rem_s / 3600.0, 2)
            light_h = round(light_s / 3600.0, 2)
            awake_h = round(awake_s / 3600.0, 2)
            quality = round((deep_s + rem_s) / total_s * 100, 1) if total_s > 0 else None

            writer.writerow({
                'date': date,
                'total_h': total_h,
                'deep_h': deep_h,
                'rem_h': rem_h,
                'light_h': light_h,
                'awake_h': awake_h,
                'quality_score': quality,
            })
            rows_written += 1

    size_kb = os.path.getsize(OUT_SLEEP) / 1024
    print(f"  sleep_master.csv: {rows_written} rows, {size_kb:.0f} KB")
    return rows_written


# -------------------------------------------------------------------
# Main
# -------------------------------------------------------------------

def main():
    print("=" * 60)
    print("EXPORT CSV")
    print("=" * 60)

    print("\n[1] Loading data sources...")
    activities = load_activities()
    sleep_dict = load_sleep()
    vo2_dict = load_vo2max()
    train_dict = load_training_history()

    print("\n[2] Building CSVs...")
    n_acts = build_activities_csv(activities, sleep_dict, vo2_dict, train_dict)
    n_sleep = build_sleep_csv(sleep_dict)

    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"  activities_master.csv : {n_acts} rows")
    print(f"  sleep_master.csv      : {n_sleep} rows")
    print(f"\n  Files saved to: {BASE}")
    print("Done.")


if __name__ == '__main__':
    main()
