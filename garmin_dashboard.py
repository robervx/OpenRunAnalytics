#!/usr/bin/env python3
"""
Garmin Dashboard Generator
Parses Garmin Connect export data and generates a beautiful HTML dashboard.
"""

import json
import os
import math
import datetime
from collections import defaultdict

# ─── PATHS ───────────────────────────────────────────────────────────────────
BASE_DIR = "/Users/Rober/Desktop/Garmin_Rober_Historico/DI_CONNECT"
FITNESS_DIR = os.path.join(BASE_DIR, "DI-Connect-Fitness")
METRICS_DIR = os.path.join(BASE_DIR, "DI-Connect-Metrics")
WELLNESS_DIR = os.path.join(BASE_DIR, "DI-Connect-Wellness")
OUTPUT_PATH = "/Users/Rober/Desktop/Garmin_Rober_Historico/dashboard.html"

ACTIVITY_FILES = [
    os.path.join(FITNESS_DIR, "rober_vx@rocketmail.com_1001_summarizedActivities.json"),
    os.path.join(FITNESS_DIR, "rober_vx@rocketmail.com_3003_summarizedActivities.json"),
]
PR_FILE = os.path.join(FITNESS_DIR, "rober_vx@rocketmail.com_personalRecord.json")
PROFILE_FILE = os.path.join(WELLNESS_DIR, "10307370_userBioMetricProfileData.json")

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def is_valid_file(path):
    """Check file exists and has non-zero content."""
    if not os.path.exists(path):
        return False
    with open(path, 'rb') as f:
        return bool(f.read(10).strip(b'\x00'))


def load_json(path):
    with open(path) as f:
        return json.load(f)


def fmt_pace(seconds_per_km):
    """Format pace in m:ss/km."""
    if not seconds_per_km or seconds_per_km <= 0:
        return "--:--"
    mins = int(seconds_per_km) // 60
    secs = int(seconds_per_km) % 60
    return f"{mins}:{secs:02d}"


def fmt_time(total_seconds):
    """Format time as h:mm:ss or mm:ss."""
    s = int(total_seconds)
    h = s // 3600
    m = (s % 3600) // 60
    sec = s % 60
    if h > 0:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"


def ts_to_date(ts_ms):
    """Convert Unix ms timestamp to date string."""
    return datetime.datetime.fromtimestamp(ts_ms / 1000).strftime('%Y-%m-%d')


# ─── LOAD ACTIVITIES ─────────────────────────────────────────────────────────

def load_all_activities():
    activities = []
    for path in ACTIVITY_FILES:
        if not is_valid_file(path):
            print(f"  Skipping (empty/missing): {path}")
            continue
        data = load_json(path)
        acts = data[0]['summarizedActivitiesExport']
        activities.extend(acts)
        print(f"  Loaded {len(acts)} activities from {os.path.basename(path)}")
    print(f"  Total activities: {len(activities)}")
    return activities


def process_activities(raw_activities):
    """Process and filter activities, computing derived fields."""
    processed = []
    for a in raw_activities:
        ts = a.get('beginTimestamp', 0)
        if not ts:
            continue
        dist_cm = a.get('distance', 0) or 0
        dur_ms = a.get('duration', 0) or 0
        moving_ms = a.get('movingDuration', 0) or dur_ms

        dist_m = dist_cm / 100.0
        dist_km = dist_m / 1000.0
        dur_s = dur_ms / 1000.0
        moving_s = moving_ms / 1000.0

        act_type = a.get('activityType', 'unknown')
        date_str = ts_to_date(ts)

        # Compute pace (s/km) only for running-like activities with valid distance
        pace_s_km = None
        if dist_m >= 500 and moving_s > 0:
            pace_s_km = moving_s / dist_km
            # Filter outliers: pace between 2:30/km (150s) and 15:00/km (900s)
            if pace_s_km < 150 or pace_s_km > 900:
                pace_s_km = None

        is_run = act_type in ('running', 'trail_running', 'street_running', 'track_running')

        processed.append({
            'id': a.get('activityId'),
            'name': a.get('name', ''),
            'type': act_type,
            'date': date_str,
            'year': int(date_str[:4]),
            'month': date_str[:7],
            'dist_km': dist_km,
            'dur_s': dur_s,
            'moving_s': moving_s,
            'pace_s_km': pace_s_km,
            'avg_hr': a.get('avgHr'),
            'max_hr': a.get('maxHr'),
            'calories': a.get('calories', 0) or 0,
            'aerobic_te': a.get('aerobicTrainingEffect', 0) or 0,
            'anaerobic_te': a.get('anaerobicTrainingEffect', 0) or 0,
            'vo2max': a.get('vO2MaxValue'),
            'elevation_gain': (a.get('elevationGain') or 0) / 100.0,  # cm to m
            'is_run': is_run,
        })

    processed.sort(key=lambda x: x['date'])
    return processed


# ─── LOAD VO2MAX HISTORY ─────────────────────────────────────────────────────

def load_vo2max_history():
    entries = []
    for fname in sorted(os.listdir(METRICS_DIR)):
        if 'MaxMet' not in fname:
            continue
        path = os.path.join(METRICS_DIR, fname)
        if not is_valid_file(path):
            continue
        data = load_json(path)
        for r in data:
            if r.get('sport') == 'RUNNING' and r.get('vo2MaxValue'):
                entries.append({
                    'date': r['calendarDate'],
                    'vo2max': float(r['vo2MaxValue']),
                    'fitness_age': r.get('fitnessAge', '?'),
                })
    entries.sort(key=lambda x: x['date'])
    print(f"  Loaded {len(entries)} VO2Max records")
    return entries


# ─── LOAD TRAINING HISTORY ───────────────────────────────────────────────────

def load_training_history():
    entries = []
    for fname in sorted(os.listdir(METRICS_DIR)):
        if not fname.startswith('TrainingHistory'):
            continue
        path = os.path.join(METRICS_DIR, fname)
        if not is_valid_file(path):
            continue
        data = load_json(path)
        entries.extend(data)
    entries.sort(key=lambda x: x['calendarDate'])
    # Deduplicate by date (keep last)
    seen = {}
    for e in entries:
        seen[e['calendarDate']] = e
    result = sorted(seen.values(), key=lambda x: x['calendarDate'])
    print(f"  Loaded {len(result)} training history records")
    return result


# ─── LOAD PERSONAL RECORDS ───────────────────────────────────────────────────

def load_personal_records():
    if not is_valid_file(PR_FILE):
        return {}
    data = load_json(PR_FILE)
    prs = data[0]['personalRecords']

    # Group by type, keeping all historical entries
    by_type = defaultdict(list)
    for p in prs:
        by_type[p['personalRecordType']].append({
            'date': p['createdDate'],
            'value_s': float(p['value']),
            'current': p.get('current', False),
            'activity_id': p.get('activityId'),
        })

    # Sort each type by date
    for t in by_type:
        by_type[t].sort(key=lambda x: x['date'])

    print(f"  Loaded PR types: {list(by_type.keys())}")
    return dict(by_type)


# ─── LOAD USER PROFILE ───────────────────────────────────────────────────────

def load_profile():
    if not is_valid_file(PROFILE_FILE):
        return {}
    data = load_json(PROFILE_FILE)
    p = data[0]
    return {
        'height_cm': p.get('height', 168),
        'weight_kg': (p.get('weight', 68000)) / 1000.0,
        'vo2max': p.get('vo2Max', 55),
        'lthr': p.get('lactateThresholdHeartRate', 175),
        'ftp': p.get('functionalThresholdPower', 177),
    }


# ─── RACE PREDICTIONS (VDOT / JACK DANIELS) ──────────────────────────────────

def vo2_at_pace(v_m_per_min, t_min):
    """
    Jack Daniels equation: VO2 at a given velocity v (m/min) and time t (min).
    """
    vo2 = -4.60 + 0.182258 * v_m_per_min + 0.000104 * v_m_per_min**2
    frac = 0.8 + 0.1894393 * math.exp(-0.012778 * t_min) + 0.2989558 * math.exp(-0.1932605 * t_min)
    return vo2 / frac


def predict_time_vdot(distance_m, vdot):
    """
    Given distance in meters and VDOT, numerically find race time in seconds.
    Uses Jack Daniels equation: find t such that vo2_at_pace(dist/t, t) = vdot.
    """
    # Binary search: t in seconds
    lo, hi = distance_m / 1000.0, distance_m / 1.0  # from super-fast to very slow
    for _ in range(60):
        mid = (lo + hi) / 2.0
        t_min = mid / 60.0
        v_m_min = distance_m / t_min
        v = vo2_at_pace(v_m_min, t_min)
        if v > vdot:
            lo = mid  # too fast (too much VO2)
        else:
            hi = mid
    return (lo + hi) / 2.0


def riegel_predict(known_dist_m, known_time_s, target_dist_m):
    """Riegel's formula: T2 = T1 * (D2/D1)^1.06"""
    return known_time_s * (target_dist_m / known_dist_m) ** 1.06


def compute_race_predictions(vo2max, best_10k_s, best_hm_s):
    """Compute race predictions using VDOT and Riegel."""
    distances = {
        '1km': 1000,
        '5km': 5000,
        '10km': 10000,
        'Half Marathon': 21097,
        'Marathon': 42195,
    }

    # VDOT predictions
    vdot_preds = {}
    for name, dist in distances.items():
        t_s = predict_time_vdot(dist, vo2max)
        vdot_preds[name] = t_s

    # Riegel predictions from best 10km
    riegel_from_10k = {}
    for name, dist in distances.items():
        if dist != 10000:
            riegel_from_10k[name] = riegel_predict(10000, best_10k_s, dist)

    # Riegel predictions from best HM
    riegel_from_hm = {}
    for name, dist in distances.items():
        if dist != 21097 and dist >= 5000:
            riegel_from_hm[name] = riegel_predict(21097, best_hm_s, dist)

    # VO2Max improvement scenarios
    scenarios = {}
    for label, target_vo2 in [('VO2Max +2 (57)', vo2max + 2), ('VO2Max +5 (60)', vo2max + 5)]:
        preds = {}
        for name, dist in distances.items():
            t_s = predict_time_vdot(dist, target_vo2)
            preds[name] = t_s
        scenarios[label] = preds

    return vdot_preds, riegel_from_10k, riegel_from_hm, scenarios


# ─── TRAINING ZONES ──────────────────────────────────────────────────────────

def compute_hr_zones(lthr):
    """Compute HR training zones based on LTHR (Friel method)."""
    return {
        'Z1 Recovery': (0, int(lthr * 0.85)),
        'Z2 Aerobic': (int(lthr * 0.85), int(lthr * 0.89)),
        'Z3 Tempo': (int(lthr * 0.90), int(lthr * 0.94)),
        'Z4 SubLactate': (int(lthr * 0.95), int(lthr * 0.99)),
        'Z5a Lactate': (int(lthr * 1.00), int(lthr * 1.02)),
        'Z5b VO2Max': (int(lthr * 1.03), int(lthr * 1.06)),
        'Z5c Anaerobic': (int(lthr * 1.06), 220),
    }


# ─── STATISTICS ──────────────────────────────────────────────────────────────

def compute_monthly_volume(activities):
    """Monthly km by sport type."""
    monthly = defaultdict(lambda: defaultdict(float))
    for a in activities:
        if a['dist_km'] > 0:
            monthly[a['month']][a['type']] += a['dist_km']
    return dict(monthly)


def compute_weekly_volume(activities, weeks=52):
    """Weekly km for last N weeks."""
    cutoff = (datetime.date.today() - datetime.timedelta(weeks=weeks)).isoformat()
    weekly = defaultdict(float)
    for a in activities:
        if a['date'] >= cutoff and a['is_run'] and a['dist_km'] > 0:
            # Get ISO week
            d = datetime.date.fromisoformat(a['date'])
            week_str = d.strftime('%Y-W%W')
            weekly[week_str] += a['dist_km']
    return dict(sorted(weekly.items()))


def compute_yearly_running_km(activities):
    """Total running km per year."""
    yearly = defaultdict(float)
    for a in activities:
        if a['is_run'] and a['dist_km'] > 0:
            yearly[a['year']] += a['dist_km']
    return dict(sorted(yearly.items()))


def compute_sport_distribution(activities):
    """Count and km by sport."""
    counts = defaultdict(int)
    kms = defaultdict(float)
    for a in activities:
        t = a['type']
        # Normalize
        if t in ('running', 'trail_running', 'street_running', 'track_running'):
            t = 'Running'
        elif t == 'strength_training':
            t = 'Strength'
        elif t in ('indoor_cycling', 'road_biking', 'cycling', 'mountain_biking', 'cyclocross'):
            t = 'Cycling'
        elif t in ('lap_swimming', 'swimming'):
            t = 'Swimming'
        elif t == 'hiking':
            t = 'Hiking'
        else:
            t = 'Other'
        counts[t] += 1
        kms[t] += a['dist_km']
    return dict(counts), dict(kms)


def compute_pace_trend(activities):
    """Average pace per month for run activities (10k-ish: 8-12km)."""
    monthly = defaultdict(list)
    for a in activities:
        if a['is_run'] and a['pace_s_km'] and 8 <= a['dist_km'] <= 15:
            monthly[a['month']].append(a['pace_s_km'])
    result = {}
    for m, paces in monthly.items():
        result[m] = sum(paces) / len(paces)
    return dict(sorted(result.items()))


def compute_recent_30d_volume(activities):
    """Total running km in last 30 days."""
    cutoff = (datetime.date.today() - datetime.timedelta(days=30)).isoformat()
    total = sum(a['dist_km'] for a in activities
                if a['is_run'] and a['date'] >= cutoff and a['dist_km'] > 0)
    return round(total, 1)


def compute_te_distribution(activities):
    """Training effect distribution."""
    ae_dist = defaultdict(int)
    an_dist = defaultdict(int)
    for a in activities:
        if a['is_run']:
            ae = round(a['aerobic_te'])
            an = round(a['anaerobic_te'])
            if 0 < ae <= 5:
                ae_dist[ae] += 1
            if 0 < an <= 5:
                an_dist[an] += 1
    return dict(ae_dist), dict(an_dist)


def compute_monthly_km_by_year(activities):
    """Monthly km for each year - for grouped chart."""
    data = defaultdict(lambda: defaultdict(float))
    for a in activities:
        if a['is_run'] and a['dist_km'] > 0:
            data[a['year']][int(a['month'][5:])] += a['dist_km']
    return {yr: dict(months) for yr, months in data.items()}


# ─── MAIN ────────────────────────────────────────────────────────────────────

def main():
    print("Loading data...")

    # Load everything
    raw_activities = load_all_activities()
    activities = process_activities(raw_activities)
    vo2max_history = load_vo2max_history()
    training_history = load_training_history()
    personal_records = load_personal_records()
    profile = load_profile()

    print(f"\nProfile: {profile}")

    # Key metrics
    vo2max = profile.get('vo2max', 55)
    lthr = profile.get('lthr', 175)
    ftp = profile.get('ftp', 177)
    height_cm = profile.get('height_cm', 168)
    weight_kg = profile.get('weight_kg', 68.1)

    # Latest fitness age from VO2Max history
    latest_fitness_age = vo2max_history[-1]['fitness_age'] if vo2max_history else '20'

    # Latest training status
    latest_status = training_history[-1] if training_history else {}
    training_status = latest_status.get('trainingStatus', 'PRODUCTIVE')
    training_trend = latest_status.get('fitnessLevelTrend', 'INCREASING')

    # Current PRs
    best_5k_s = next((e['value_s'] for e in personal_records.get('Best 5km Run', []) if e['current']), 1091.5)
    best_10k_s = next((e['value_s'] for e in personal_records.get('Best 10km Run', []) if e['current']), 2273.8)
    best_hm_s = next((e['value_s'] for e in personal_records.get('Best Half Marathon', []) if e['current']), 4922.8)
    best_marathon_s = next((e['value_s'] for e in personal_records.get('Best Full Marathon', []) if e['current']), 11198.8)
    best_1k_s = next((e['value_s'] for e in personal_records.get('Best 1km Run', []) if e['current']), 178.1)
    best_1mile_s = next((e['value_s'] for e in personal_records.get('Best 1mile Run', []) if e['current']), 291.0)

    # Statistics
    monthly_volume = compute_monthly_volume(activities)
    weekly_volume = compute_weekly_volume(activities, weeks=52)
    yearly_running = compute_yearly_running_km(activities)
    sport_counts, sport_kms = compute_sport_distribution(activities)
    pace_trend = compute_pace_trend(activities)
    recent_30d = compute_recent_30d_volume(activities)
    ae_dist, an_dist = compute_te_distribution(activities)
    monthly_by_year = compute_monthly_km_by_year(activities)

    # Race predictions
    vdot_preds, riegel_10k, riegel_hm, scenarios = compute_race_predictions(
        vo2max, best_10k_s, best_hm_s
    )

    # HR Zones
    hr_zones = compute_hr_zones(lthr)

    # ─── PREPARE JS DATA ─────────────────────────────────────────────────────

    # VO2Max timeline (monthly averages)
    vo2_monthly = {}
    for e in vo2max_history:
        month = e['date'][:7]
        if month not in vo2_monthly:
            vo2_monthly[month] = []
        vo2_monthly[month].append(e['vo2max'])
    vo2_timeline = {m: sum(v)/len(v) for m, v in vo2_monthly.items()}
    vo2_timeline_sorted = sorted(vo2_timeline.items())

    # Monthly running km (all months)
    running_monthly = {}
    for month, sports in monthly_volume.items():
        km = sum(v for k, v in sports.items()
                 if k in ('running', 'trail_running', 'street_running', 'track_running'))
        if km > 0:
            running_monthly[month] = round(km, 1)
    running_monthly_sorted = sorted(running_monthly.items())

    # PR timelines for chart
    pr_timelines = {}
    for pr_type in ['Best 5km Run', 'Best 10km Run', 'Best Half Marathon', 'Best Full Marathon', 'Best 1km Run', 'Best 1mile Run']:
        entries = personal_records.get(pr_type, [])
        pr_timelines[pr_type] = [
            {'x': e['date'], 'y': round(e['value_s'], 1)}
            for e in entries
        ]

    # Weekly run volume (last 52 weeks)
    weekly_sorted = sorted(weekly_volume.items())
    # Convert week strings to approximate dates
    def week_to_date(week_str):
        # '2023-W04' -> date of Monday
        try:
            yr, wk = week_str.split('-W')
            d = datetime.datetime.strptime(f'{yr} {int(wk)} 1', '%Y %W %w')
            return d.strftime('%Y-%m-%d')
        except:
            return week_str

    weekly_data = [{'x': week_to_date(w), 'y': round(km, 1)} for w, km in weekly_sorted]

    # Pace trend
    pace_trend_data = [{'x': m + '-15', 'y': round(v, 1)} for m, v in sorted(pace_trend.items())]

    # Training effect distribution
    ae_labels = [str(i) for i in range(1, 6)]
    ae_values = [ae_dist.get(i, 0) for i in range(1, 6)]
    an_labels = [str(i) for i in range(1, 6)]
    an_values = [an_dist.get(i, 0) for i in range(1, 6)]

    # Monthly km by year
    years = sorted(monthly_by_year.keys())
    months_labels = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']

    # Training history - weekly load
    th_load_data = []
    seen_weeks = set()
    for e in training_history:
        d = e['calendarDate']
        try:
            dt = datetime.date.fromisoformat(d)
            week = dt.strftime('%Y-W%W')
            if week not in seen_weeks:
                seen_weeks.add(week)
                th_load_data.append({'x': d, 'y': e.get('weeklyTrainingLoadSum', 0)})
        except:
            pass

    # ─── GENERATE HTML ───────────────────────────────────────────────────────

    today = datetime.date.today().strftime('%d %B %Y').upper()
    current_year = datetime.date.today().year

    # Status color
    status_colors = {
        'PRODUCTIVE': '#a8ff3e',
        'MAINTAINING': '#00d4ff',
        'RECOVERY': '#ff6b35',
        'UNPRODUCTIVE': '#ff4444',
        'PEAKING': '#ffdd00',
        'OVERREACHING': '#ff0000',
        'DETRAINING': '#888888',
    }
    status_color = status_colors.get(training_status, '#a8ff3e')

    trend_icons = {
        'INCREASING': '↑',
        'DECREASING': '↓',
        'NO_CHANGE': '→',
    }
    trend_icon = trend_icons.get(training_trend, '→')

    def js_list(data):
        return json.dumps(data)

    def js_dict(data):
        return json.dumps(data)

    # Build scenario comparison data
    scenario_table_rows = ""
    dist_labels = ['1km', '5km', '10km', 'Half Marathon', 'Marathon']
    current_prs = {
        '1km': best_1k_s,
        '5km': best_5k_s,
        '10km': best_10k_s,
        'Half Marathon': best_hm_s,
        'Marathon': best_marathon_s,
    }

    for dist in dist_labels:
        curr_s = current_prs[dist]
        vdot_s = vdot_preds[dist]
        r10k_s = riegel_10k.get(dist, None)
        r_hm_s = riegel_hm.get(dist, None)
        sc57 = scenarios['VO2Max +2 (57)'][dist]
        sc60 = scenarios['VO2Max +5 (60)'][dist]

        def diff(pred, actual):
            if pred and actual:
                d = actual - pred
                sign = '+' if d > 0 else ''
                return f"{sign}{fmt_time(abs(d))}" if d != 0 else "="
            return "-"

        row = f"""
        <tr>
            <td class="td-dist">{dist}</td>
            <td class="td-pr">{fmt_time(curr_s)}</td>
            <td class="td-vdot">{fmt_time(vdot_s)}</td>
            <td class="td-rie">{fmt_time(r10k_s) if r10k_s else fmt_time(vdot_s)}</td>
            <td class="td-rie2">{fmt_time(r_hm_s) if r_hm_s else '-'}</td>
            <td class="td-sc1">{fmt_time(sc57)}</td>
            <td class="td-sc2">{fmt_time(sc60)}</td>
        </tr>"""
        scenario_table_rows += row

    # Build HR zones table
    hr_zone_rows = ""
    zone_colors = ['#4488ff', '#44ccff', '#44ff88', '#ffcc44', '#ff8844', '#ff4444', '#cc00ff']
    for i, (zone_name, (lo, hi)) in enumerate(hr_zones.items()):
        hr_zone_rows += f"""
        <tr>
            <td><span class="zone-badge" style="background:{zone_colors[i]}">{zone_name}</span></td>
            <td>{lo} - {hi if hi < 220 else '220+'} bpm</td>
        </tr>"""

    # Build PR history section
    pr_history_html = ""
    pr_display = [
        ('Best 1km Run', '1 km', best_1k_s),
        ('Best 5km Run', '5 km', best_5k_s),
        ('Best 10km Run', '10 km', best_10k_s),
        ('Best Half Marathon', 'Half Marathon', best_hm_s),
        ('Best Full Marathon', 'Full Marathon', best_marathon_s),
        ('Best 1mile Run', '1 Mile', best_1mile_s),
    ]
    for pr_key, pr_label, curr_s in pr_display:
        entries = personal_records.get(pr_key, [])
        if entries:
            first_s = entries[0]['value_s']
            improvement = round((first_s - curr_s) / first_s * 100, 1) if first_s > curr_s else 0
            pr_history_html += f"""
            <div class="pr-card">
                <div class="pr-distance">{pr_label}</div>
                <div class="pr-time">{fmt_time(curr_s)}</div>
                <div class="pr-meta">
                    <span class="pr-date">{entries[-1]['date']}</span>
                    <span class="pr-improvement">↑ {improvement}% better</span>
                </div>
                <div class="pr-first">First: {fmt_time(first_s)} ({entries[0]['date']})</div>
            </div>"""

    # Sport distribution data
    sport_names = list(sport_counts.keys())
    sport_count_vals = [sport_counts[s] for s in sport_names]
    sport_km_vals = [round(sport_kms.get(s, 0), 1) for s in sport_names]
    sport_colors_map = {
        'Running': '#a8ff3e',
        'Strength': '#ff6b35',
        'Cycling': '#00d4ff',
        'Swimming': '#4466ff',
        'Hiking': '#ffdd00',
        'Other': '#888888',
    }
    sport_color_list = [sport_colors_map.get(s, '#888888') for s in sport_names]

    # Build sport summary HTML (avoid nested f-strings)
    sport_summary_parts = []
    for s in sport_names:
        color = sport_colors_map.get(s, '#888')
        km_val = int(round(sport_kms.get(s, 0)))
        cnt = sport_counts[s]
        sport_summary_parts.append(
            f'<div style="display:flex; justify-content:space-between; align-items:center; padding:8px 12px; background:var(--bg3); border-radius:6px;">'
            f'<div style="display:flex; align-items:center; gap:10px;">'
            f'<div style="width:10px; height:10px; border-radius:50%; background:{color}"></div>'
            f'<span style="font-size:0.85rem;">{s}</span>'
            f'</div>'
            f'<div style="text-align:right;">'
            f'<span style="font-weight:700;">{cnt}</span>'
            f'<span style="color:var(--text2); font-size:0.75rem; margin-left:8px;">{km_val} km</span>'
            f'</div>'
            f'</div>'
        )
    sport_summary_html = '\n'.join(sport_summary_parts)

    # Monthly by year data for chart
    years_for_chart = [y for y in years if y >= 2019]
    year_colors = {
        2019: '#00d4ff44',
        2020: '#ff6b3544',
        2021: '#a8ff3e44',
        2022: '#ffdd0044',
        2023: '#cc44ff44',
        2024: '#ff4488aa',
        2025: '#00ffbb',
        2026: '#ffffff',
    }
    year_border_colors = {
        2019: '#00d4ff',
        2020: '#ff6b35',
        2021: '#a8ff3e',
        2022: '#ffdd00',
        2023: '#cc44ff',
        2024: '#ff4488',
        2025: '#00ffbb',
        2026: '#ffffff',
    }

    # Compute total activity stats
    total_runs = sum(1 for a in activities if a['is_run'])
    total_run_km = round(sum(a['dist_km'] for a in activities if a['is_run']), 0)
    total_activities = len(activities)
    active_years = len(set(a['year'] for a in activities))
    avg_weekly_km = round(total_run_km / max(active_years * 52, 1), 1)

    # ─── WRITE HTML ──────────────────────────────────────────────────────────

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ROBER — Garmin Analytics Dashboard</title>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns@3/dist/chartjs-adapter-date-fns.bundle.min.js"></script>
<style>
  :root {{
    --bg: #0f1117;
    --bg2: #161b22;
    --bg3: #1c2333;
    --border: #30363d;
    --blue: #00d4ff;
    --lime: #a8ff3e;
    --orange: #ff6b35;
    --text: #e6edf3;
    --text2: #8b949e;
    --red: #ff4444;
    --yellow: #ffdd00;
    --purple: #cc44ff;
  }}

  * {{ box-sizing: border-box; margin: 0; padding: 0; }}

  body {{
    background: var(--bg);
    color: var(--text);
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    line-height: 1.5;
    min-height: 100vh;
  }}

  /* ── HEADER ── */
  .header {{
    background: linear-gradient(135deg, #0d1117 0%, #1a1f2e 50%, #0f1117 100%);
    border-bottom: 1px solid var(--border);
    padding: 24px 32px;
    position: sticky;
    top: 0;
    z-index: 100;
    backdrop-filter: blur(12px);
  }}
  .header-top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 16px;
  }}
  .athlete-name {{
    font-size: 2.4rem;
    font-weight: 900;
    letter-spacing: 0.2em;
    background: linear-gradient(90deg, var(--blue), var(--lime));
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    background-clip: text;
  }}
  .header-date {{
    color: var(--text2);
    font-size: 0.85rem;
    letter-spacing: 0.1em;
  }}
  .garmin-badge {{
    display: flex;
    align-items: center;
    gap: 8px;
    background: var(--bg3);
    border: 1px solid var(--border);
    border-radius: 20px;
    padding: 6px 16px;
    font-size: 0.75rem;
    color: var(--text2);
  }}
  .garmin-dot {{ width: 8px; height: 8px; border-radius: 50%; background: var(--lime); animation: pulse 2s infinite; }}
  @keyframes pulse {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.3; }} }}

  .quick-stats {{
    display: flex;
    gap: 24px;
    flex-wrap: wrap;
  }}
  .quick-stat {{
    display: flex;
    flex-direction: column;
  }}
  .quick-stat-label {{ font-size: 0.7rem; color: var(--text2); letter-spacing: 0.08em; text-transform: uppercase; }}
  .quick-stat-value {{ font-size: 1.1rem; font-weight: 700; color: var(--text); }}
  .quick-stat-value.accent {{ color: var(--lime); }}

  /* ── MAIN CONTENT ── */
  .main {{ padding: 24px 32px; max-width: 1600px; margin: 0 auto; }}

  /* ── SECTION TITLE ── */
  .section-title {{
    font-size: 0.75rem;
    font-weight: 700;
    letter-spacing: 0.15em;
    text-transform: uppercase;
    color: var(--text2);
    border-left: 3px solid var(--blue);
    padding-left: 12px;
    margin-bottom: 16px;
    margin-top: 40px;
  }}

  /* ── CARD GRID ── */
  .card-grid {{ display: grid; gap: 16px; }}
  .grid-4 {{ grid-template-columns: repeat(4, 1fr); }}
  .grid-3 {{ grid-template-columns: repeat(3, 1fr); }}
  .grid-2 {{ grid-template-columns: repeat(2, 1fr); }}
  .grid-2-1 {{ grid-template-columns: 2fr 1fr; }}
  .grid-1-2 {{ grid-template-columns: 1fr 2fr; }}
  .grid-3-1 {{ grid-template-columns: 3fr 1fr; }}

  .card {{
    background: var(--bg2);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 20px;
    position: relative;
    overflow: hidden;
  }}
  .card::before {{
    content: '';
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 2px;
    background: linear-gradient(90deg, var(--blue), transparent);
  }}
  .card.accent-lime::before {{ background: linear-gradient(90deg, var(--lime), transparent); }}
  .card.accent-orange::before {{ background: linear-gradient(90deg, var(--orange), transparent); }}

  .card-title {{
    font-size: 0.7rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.12em;
    color: var(--text2);
    margin-bottom: 12px;
  }}
  .card-value {{
    font-size: 2rem;
    font-weight: 800;
    color: var(--text);
  }}
  .card-value.big {{ font-size: 2.6rem; }}
  .card-value.blue {{ color: var(--blue); }}
  .card-value.lime {{ color: var(--lime); }}
  .card-value.orange {{ color: var(--orange); }}
  .card-sub {{
    font-size: 0.8rem;
    color: var(--text2);
    margin-top: 4px;
  }}

  /* ── VO2MAX GAUGE ── */
  .gauge-container {{
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 8px 0;
  }}
  .gauge-svg {{ width: 180px; height: 100px; }}
  .gauge-value {{
    font-size: 2.2rem;
    font-weight: 900;
    color: var(--lime);
    text-align: center;
    margin-top: -8px;
  }}
  .gauge-label {{ font-size: 0.75rem; color: var(--text2); text-align: center; }}
  .gauge-range {{ font-size: 0.65rem; color: var(--text2); text-align: center; margin-top: 4px; }}

  /* ── STATUS BADGE ── */
  .status-badge {{
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 8px 16px;
    border-radius: 24px;
    font-weight: 700;
    font-size: 0.9rem;
    letter-spacing: 0.05em;
  }}
  .status-dot {{ width: 10px; height: 10px; border-radius: 50%; }}

  /* ── PREDICTION TABLE ── */
  .pred-table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 0.85rem;
  }}
  .pred-table th {{
    background: var(--bg3);
    color: var(--text2);
    padding: 8px 12px;
    text-align: left;
    font-size: 0.7rem;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    border-bottom: 1px solid var(--border);
  }}
  .pred-table td {{
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    font-weight: 600;
  }}
  .pred-table tr:hover td {{ background: var(--bg3); }}
  .td-dist {{ color: var(--text2); font-weight: 400 !important; }}
  .td-pr {{ color: var(--lime); }}
  .td-vdot {{ color: var(--blue); }}
  .td-rie {{ color: var(--text); }}
  .td-rie2 {{ color: var(--text); }}
  .td-sc1 {{ color: var(--orange); }}
  .td-sc2 {{ color: var(--yellow); }}

  /* ── PR CARDS ── */
  .pr-grid {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-top: 8px;
  }}
  .pr-card {{
    background: var(--bg3);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 16px;
    transition: border-color 0.2s;
  }}
  .pr-card:hover {{ border-color: var(--lime); }}
  .pr-distance {{ font-size: 0.7rem; color: var(--text2); text-transform: uppercase; letter-spacing: 0.1em; margin-bottom: 6px; }}
  .pr-time {{ font-size: 1.6rem; font-weight: 800; color: var(--lime); }}
  .pr-meta {{ display: flex; justify-content: space-between; margin-top: 8px; }}
  .pr-date {{ font-size: 0.72rem; color: var(--text2); }}
  .pr-improvement {{ font-size: 0.72rem; color: var(--blue); font-weight: 600; }}
  .pr-first {{ font-size: 0.68rem; color: var(--text2); margin-top: 4px; opacity: 0.7; }}

  /* ── HR ZONES ── */
  .zone-badge {{
    display: inline-block;
    padding: 2px 10px;
    border-radius: 12px;
    font-size: 0.72rem;
    font-weight: 600;
    color: #000;
  }}
  .zones-table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  .zones-table td {{ padding: 8px 12px; border-bottom: 1px solid var(--border); }}

  /* ── CHART CONTAINERS ── */
  .chart-wrap {{ position: relative; width: 100%; }}
  .chart-wrap canvas {{ max-height: 280px; }}
  .chart-wrap.tall canvas {{ max-height: 340px; }}
  .chart-wrap.short canvas {{ max-height: 200px; }}

  /* ── METRICS GRID ── */
  .metrics-row {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 12px;
    margin-top: 8px;
  }}
  .metric-item {{
    background: var(--bg3);
    border-radius: 8px;
    padding: 12px 16px;
    display: flex;
    flex-direction: column;
  }}
  .metric-label {{ font-size: 0.68rem; color: var(--text2); text-transform: uppercase; letter-spacing: 0.1em; }}
  .metric-value {{ font-size: 1.3rem; font-weight: 800; color: var(--text); margin-top: 2px; }}
  .metric-unit {{ font-size: 0.72rem; color: var(--text2); }}

  /* ── FOOTER ── */
  .footer {{
    text-align: center;
    padding: 32px;
    color: var(--text2);
    font-size: 0.75rem;
    border-top: 1px solid var(--border);
    margin-top: 48px;
  }}

  /* ── RESPONSIVE ── */
  @media (max-width: 1100px) {{
    .grid-4 {{ grid-template-columns: repeat(2, 1fr); }}
    .grid-3 {{ grid-template-columns: repeat(2, 1fr); }}
    .grid-2-1, .grid-1-2, .grid-3-1, .grid-2 {{ grid-template-columns: 1fr; }}
    .pr-grid {{ grid-template-columns: repeat(2, 1fr); }}
  }}
  @media (max-width: 700px) {{
    .main {{ padding: 16px; }}
    .header {{ padding: 16px; }}
    .grid-4 {{ grid-template-columns: 1fr; }}
    .pr-grid {{ grid-template-columns: 1fr; }}
    .quick-stats {{ gap: 12px; }}
    .athlete-name {{ font-size: 1.6rem; }}
  }}
</style>
</head>
<body>

<!-- ═══ HEADER ═══ -->
<header class="header">
  <div class="header-top">
    <div>
      <div class="athlete-name">ROBER</div>
      <div class="header-date">{today} &nbsp;|&nbsp; Garmin Analytics Dashboard</div>
    </div>
    <div class="garmin-badge">
      <div class="garmin-dot"></div>
      GARMIN CONNECT EXPORT · 2015–2026
    </div>
  </div>
  <div class="quick-stats">
    <div class="quick-stat">
      <div class="quick-stat-label">Total Activities</div>
      <div class="quick-stat-value accent">{total_activities:,}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Running KM</div>
      <div class="quick-stat-value accent">{int(total_run_km):,} km</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Years Active</div>
      <div class="quick-stat-value">{active_years}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">VO2Max</div>
      <div class="quick-stat-value accent">{int(vo2max)}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Best 10K</div>
      <div class="quick-stat-value">{fmt_time(best_10k_s)}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Best HM</div>
      <div class="quick-stat-value">{fmt_time(best_hm_s)}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Best Marathon</div>
      <div class="quick-stat-value">{fmt_time(best_marathon_s)}</div>
    </div>
    <div class="quick-stat">
      <div class="quick-stat-label">Last 30 days</div>
      <div class="quick-stat-value accent">{recent_30d} km</div>
    </div>
  </div>
</header>

<main class="main">

<!-- ═══ ESTADO ACTUAL ═══ -->
<div class="section-title">Estado Actual · Current Status</div>
<div class="card-grid grid-4">

  <!-- VO2Max Gauge -->
  <div class="card accent-lime">
    <div class="card-title">VO2Max (VDOT)</div>
    <div class="gauge-container">
      <svg class="gauge-svg" viewBox="0 0 200 110">
        <defs>
          <linearGradient id="gaugeGrad" x1="0%" y1="0%" x2="100%" y2="0%">
            <stop offset="0%" style="stop-color:#4466ff"/>
            <stop offset="30%" style="stop-color:#00d4ff"/>
            <stop offset="60%" style="stop-color:#a8ff3e"/>
            <stop offset="80%" style="stop-color:#ffdd00"/>
            <stop offset="100%" style="stop-color:#ff4444"/>
          </linearGradient>
        </defs>
        <!-- Background arc -->
        <path d="M 20 100 A 80 80 0 0 1 180 100" stroke="#2a2f3a" stroke-width="16" fill="none" stroke-linecap="round"/>
        <!-- Colored arc (VO2Max=55, scale 40-75, range=35) -->
        <!-- (55-40)/35 = 42.8% of 180deg = 77deg -->
        <path d="M 20 100 A 80 80 0 0 1 180 100" stroke="url(#gaugeGrad)" stroke-width="16" fill="none" stroke-linecap="round"
              stroke-dasharray="251.3" stroke-dashoffset="{int(251.3 * (1 - (vo2max - 40) / 35))}"/>
        <!-- Zones labels -->
        <text x="18" y="118" fill="#8b949e" font-size="9" text-anchor="middle">40</text>
        <text x="100" y="24" fill="#8b949e" font-size="9" text-anchor="middle">57</text>
        <text x="182" y="118" fill="#8b949e" font-size="9" text-anchor="middle">75</text>
        <!-- Needle -->
        <circle cx="100" cy="100" r="4" fill="#a8ff3e"/>
      </svg>
      <div class="gauge-value">{int(vo2max)}</div>
      <div class="gauge-label">mL/kg/min</div>
      <div class="gauge-range">Escala: 40 (Bajo) → 75 (Élite)</div>
    </div>
  </div>

  <!-- Fitness Age -->
  <div class="card">
    <div class="card-title">Fitness Age</div>
    <div class="card-value big blue">{latest_fitness_age}</div>
    <div class="card-sub">años de edad fisiológica</div>
    <div style="margin-top:16px;">
      <div style="font-size:0.72rem; color:var(--text2); margin-bottom:6px;">Perfil Físico</div>
      <div style="display:flex; gap:16px;">
        <div>
          <div style="font-size:0.65rem; color:var(--text2);">Altura</div>
          <div style="font-size:1rem; font-weight:700;">{int(height_cm)} cm</div>
        </div>
        <div>
          <div style="font-size:0.65rem; color:var(--text2);">Peso</div>
          <div style="font-size:1rem; font-weight:700;">{weight_kg:.1f} kg</div>
        </div>
        <div>
          <div style="font-size:0.65rem; color:var(--text2);">BMI</div>
          <div style="font-size:1rem; font-weight:700;">{weight_kg/(height_cm/100)**2:.1f}</div>
        </div>
      </div>
    </div>
  </div>

  <!-- Training Status -->
  <div class="card">
    <div class="card-title">Estado de Entrenamiento</div>
    <div style="margin: 12px 0;">
      <div class="status-badge" style="background:{status_color}22; border:1px solid {status_color}; color:{status_color};">
        <div class="status-dot" style="background:{status_color};"></div>
        {training_status}
      </div>
    </div>
    <div class="card-sub">Tendencia: {trend_icon} {training_trend.replace('_', ' ')}</div>
    <div style="margin-top:12px; font-size:0.72rem; color:var(--text2);">Último registro: {latest_status.get('calendarDate', 'N/A')}</div>
    <div style="margin-top:8px;">
      <div style="font-size:0.65rem; color:var(--text2); margin-bottom:4px;">CARGA SEMANAL</div>
      <div style="font-size:1.4rem; font-weight:800; color:var(--orange);">{latest_status.get('weeklyTrainingLoadSum', 0)}</div>
    </div>
  </div>

  <!-- Volume & Times -->
  <div class="card accent-orange">
    <div class="card-title">Mejores Marcas</div>
    <div style="display:flex; flex-direction:column; gap:8px; margin-top:4px;">
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.72rem; color:var(--text2);">5 KM</span>
        <span style="font-weight:800; color:var(--lime);">{fmt_time(best_5k_s)}</span>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.72rem; color:var(--text2);">10 KM</span>
        <span style="font-weight:800; color:var(--lime);">{fmt_time(best_10k_s)}</span>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.72rem; color:var(--text2);">MEDIA MARATÓN</span>
        <span style="font-weight:800; color:var(--lime);">{fmt_time(best_hm_s)}</span>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span style="font-size:0.72rem; color:var(--text2);">MARATÓN</span>
        <span style="font-weight:800; color:var(--lime);">{fmt_time(best_marathon_s)}</span>
      </div>
      <div style="border-top:1px solid var(--border); padding-top:8px; display:flex; justify-content:space-between;">
        <span style="font-size:0.72rem; color:var(--text2);">Últimos 30 días</span>
        <span style="font-weight:800; color:var(--orange);">{recent_30d} km</span>
      </div>
    </div>
  </div>

</div>

<!-- ═══ PREDICCIONES ═══ -->
<div class="section-title">Predicciones de Carrera · Race Predictions</div>
<div class="card-grid grid-2">

  <div class="card">
    <div class="card-title">VDOT Jack Daniels · Riegel · Escenarios VO2Max</div>
    <table class="pred-table">
      <thead>
        <tr>
          <th>Distancia</th>
          <th style="color:var(--lime)">PR Actual</th>
          <th style="color:var(--blue)">VDOT ({int(vo2max)})</th>
          <th>Riegel/10K</th>
          <th>Riegel/HM</th>
          <th style="color:var(--orange)">VO2→57</th>
          <th style="color:var(--yellow)">VO2→60</th>
        </tr>
      </thead>
      <tbody>
        {scenario_table_rows}
      </tbody>
    </table>
  </div>

  <div class="card">
    <div class="card-title">Escenarios de Mejora VO2Max</div>
    <div style="font-size:0.8rem; color:var(--text2); margin-bottom:16px;">
      Basado en la fórmula Jack Daniels VDOT. Una mejora de VO2Max se traduce directamente en tiempos más rápidos.
    </div>

    <div style="display:flex; gap:12px; margin-bottom:20px; flex-wrap:wrap;">
      <div style="flex:1; background:var(--bg3); border-radius:8px; padding:16px; border:1px solid var(--blue)22;">
        <div style="font-size:0.65rem; color:var(--text2); text-transform:uppercase; letter-spacing:.1em;">Actual</div>
        <div style="font-size:1.8rem; font-weight:900; color:var(--blue);">VO2 {int(vo2max)}</div>
        <div style="font-size:0.75rem; color:var(--text2);">HM: {fmt_time(vdot_preds['Half Marathon'])}</div>
        <div style="font-size:0.75rem; color:var(--text2);">Mar: {fmt_time(vdot_preds['Marathon'])}</div>
      </div>
      <div style="flex:1; background:var(--bg3); border-radius:8px; padding:16px; border:1px solid var(--orange)22;">
        <div style="font-size:0.65rem; color:var(--text2); text-transform:uppercase; letter-spacing:.1em;">Escenario +2</div>
        <div style="font-size:1.8rem; font-weight:900; color:var(--orange);">VO2 57</div>
        <div style="font-size:0.75rem; color:var(--text2);">HM: {fmt_time(scenarios['VO2Max +2 (57)']['Half Marathon'])}</div>
        <div style="font-size:0.75rem; color:var(--text2);">Mar: {fmt_time(scenarios['VO2Max +2 (57)']['Marathon'])}</div>
      </div>
      <div style="flex:1; background:var(--bg3); border-radius:8px; padding:16px; border:1px solid var(--yellow)22;">
        <div style="font-size:0.65rem; color:var(--text2); text-transform:uppercase; letter-spacing:.1em;">Escenario +5</div>
        <div style="font-size:1.8rem; font-weight:900; color:var(--yellow);">VO2 60</div>
        <div style="font-size:0.75rem; color:var(--text2);">HM: {fmt_time(scenarios['VO2Max +5 (60)']['Half Marathon'])}</div>
        <div style="font-size:0.75rem; color:var(--text2);">Mar: {fmt_time(scenarios['VO2Max +5 (60)']['Marathon'])}</div>
      </div>
    </div>

    <div style="font-size:0.72rem; color:var(--text2); line-height:1.6;">
      <strong style="color:var(--text);">Método VDOT:</strong> Ecuación de Jack Daniels — VO2 = (-4.60 + 0.182258·v + 0.000104·v²) / (0.8 + 0.1894·e⁻⁰·⁰¹²⁸ᵗ + 0.2990·e⁻⁰·¹⁹³³ᵗ)<br>
      <strong style="color:var(--text);">Método Riegel:</strong> T₂ = T₁ × (D₂/D₁)¹·⁰⁶ — calibrado desde PR reales
    </div>
  </div>

</div>

<!-- ═══ EVOLUCIÓN VO2MAX ═══ -->
<div class="section-title">Evolución Histórica · Historical Trends</div>
<div class="card-grid grid-2">

  <div class="card">
    <div class="card-title">VO2Max Trend (2018–2026)</div>
    <div class="chart-wrap tall">
      <canvas id="vo2maxChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Volumen Mensual de Carrera (km/mes)</div>
    <div class="chart-wrap tall">
      <canvas id="monthlyRunChart"></canvas>
    </div>
  </div>

</div>

<div class="card-grid grid-2">

  <div class="card">
    <div class="card-title">Ritmo Medio en Esfuerzos de ~10km (por mes)</div>
    <div class="chart-wrap">
      <canvas id="paceTrendChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Carga de Entrenamiento Semanal (TrainingLoad)</div>
    <div class="chart-wrap">
      <canvas id="trainingLoadChart"></canvas>
    </div>
  </div>

</div>

<!-- ═══ RECORDS PERSONALES ═══ -->
<div class="section-title">Records Personales · Personal Records</div>

<div class="pr-grid">
  {pr_history_html}
</div>

<div class="card-grid grid-2" style="margin-top:16px;">

  <div class="card">
    <div class="card-title">Progresión PRs por Distancia</div>
    <div class="chart-wrap tall">
      <canvas id="prProgressChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Volumen Semanal (últimas 52 semanas)</div>
    <div class="chart-wrap tall">
      <canvas id="weeklyVolumeChart"></canvas>
    </div>
  </div>

</div>

<!-- ═══ DISTRIBUCIÓN POR DEPORTE ═══ -->
<div class="section-title">Distribución por Deporte · Sport Distribution</div>
<div class="card-grid grid-3">

  <div class="card">
    <div class="card-title">Actividades por Deporte (total: {total_activities})</div>
    <div class="chart-wrap">
      <canvas id="sportCountChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Kilómetros por Deporte</div>
    <div class="chart-wrap">
      <canvas id="sportKmChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Resumen Deportivo</div>
    <div style="display:flex; flex-direction:column; gap:10px; margin-top:8px;">
      {sport_summary_html}
    </div>
  </div>

</div>

<!-- ═══ ANÁLISIS DE CARGA ═══ -->
<div class="section-title">Análisis de Carga · Training Load Analysis</div>
<div class="card-grid grid-2">

  <div class="card">
    <div class="card-title">KM Mensuales por Año</div>
    <div class="chart-wrap tall">
      <canvas id="monthlyByYearChart"></canvas>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Efecto de Entrenamiento · Training Effect Distribution</div>
    <div style="margin-bottom:16px;">
      <div style="font-size:0.72rem; color:var(--text2); margin-bottom:8px;">EFECTO AERÓBICO (Running)</div>
      <div class="chart-wrap short">
        <canvas id="aerobicTeChart"></canvas>
      </div>
    </div>
    <div>
      <div style="font-size:0.72rem; color:var(--text2); margin-bottom:8px;">EFECTO ANAERÓBICO (Running)</div>
      <div class="chart-wrap short">
        <canvas id="anaerobicTeChart"></canvas>
      </div>
    </div>
  </div>

</div>

<!-- KM por Año -->
<div class="card" style="margin-top:16px;">
  <div class="card-title">KM Anuales de Carrera</div>
  <div class="chart-wrap">
    <canvas id="yearlyKmChart"></canvas>
  </div>
</div>

<!-- ═══ MÉTRICAS FISIOLÓGICAS ═══ -->
<div class="section-title">Métricas Fisiológicas · Physiological Metrics</div>
<div class="card-grid grid-3">

  <div class="card accent-lime">
    <div class="card-title">Métricas Clave</div>
    <div class="metrics-row">
      <div class="metric-item">
        <div class="metric-label">LTHR</div>
        <div class="metric-value">{int(lthr)}</div>
        <div class="metric-unit">bpm</div>
      </div>
      <div class="metric-item">
        <div class="metric-label">FTP</div>
        <div class="metric-value">{int(ftp)}</div>
        <div class="metric-unit">watts</div>
      </div>
      <div class="metric-item">
        <div class="metric-label">VO2Max</div>
        <div class="metric-value">{int(vo2max)}</div>
        <div class="metric-unit">mL/kg/min</div>
      </div>
    </div>
    <div class="metrics-row" style="margin-top:12px;">
      <div class="metric-item">
        <div class="metric-label">W/kg</div>
        <div class="metric-value">{ftp/weight_kg:.2f}</div>
        <div class="metric-unit">FTP/peso</div>
      </div>
      <div class="metric-item">
        <div class="metric-label">Ritmo LTHR</div>
        <div class="metric-value">{fmt_pace(best_10k_s / (10000/1000))}</div>
        <div class="metric-unit">/km (10K pace)</div>
      </div>
      <div class="metric-item">
        <div class="metric-label">Fitness Age</div>
        <div class="metric-value" style="color:var(--lime);">{latest_fitness_age}</div>
        <div class="metric-unit">años</div>
      </div>
    </div>
  </div>

  <div class="card">
    <div class="card-title">Zonas de Frecuencia Cardíaca (Friel, LTHR={int(lthr)}bpm)</div>
    <table class="zones-table">
      {hr_zone_rows}
    </table>
  </div>

  <div class="card">
    <div class="card-title">Ritmos de Entrenamiento</div>
    <div style="display:flex; flex-direction:column; gap:8px; font-size:0.82rem;">
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #4488ff;">
        <span style="color:var(--text2);">Z1-Z2 Aeróbico</span>
        <span style="font-weight:700; color:#4488ff;">{fmt_pace(best_10k_s/10*1.25)} – {fmt_pace(best_10k_s/10*1.40)} /km</span>
      </div>
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #44ccff;">
        <span style="color:var(--text2);">Z3 Tempo</span>
        <span style="font-weight:700; color:#44ccff;">{fmt_pace(best_10k_s/10*1.10)} – {fmt_pace(best_10k_s/10*1.20)} /km</span>
      </div>
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #44ff88;">
        <span style="color:var(--text2);">Z4 Umbral</span>
        <span style="font-weight:700; color:#44ff88;">{fmt_pace(best_10k_s/10*1.02)} – {fmt_pace(best_10k_s/10*1.08)} /km</span>
      </div>
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #ffcc44;">
        <span style="color:var(--text2);">Z5 Intervalo</span>
        <span style="font-weight:700; color:#ffcc44;">{fmt_pace(best_10k_s/10*0.95)} – {fmt_pace(best_10k_s/10*1.00)} /km</span>
      </div>
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #ff8844;">
        <span style="color:var(--text2);">Z5b VO2Max</span>
        <span style="font-weight:700; color:#ff8844;">{fmt_pace(best_5k_s/5*0.98)} – {fmt_pace(best_5k_s/5*1.02)} /km</span>
      </div>
      <div style="display:flex; justify-content:space-between; padding:8px 12px; background:var(--bg3); border-radius:6px; border-left:3px solid #ff4444;">
        <span style="color:var(--text2);">Z5c Repeticiones</span>
        <span style="font-weight:700; color:#ff4444;">≤ {fmt_pace(best_1k_s*1.03)} /km</span>
      </div>
    </div>
  </div>

</div>

</main>

<footer class="footer">
  Generado el {datetime.date.today().strftime('%Y-%m-%d')} · Datos Garmin Connect 2015–2026 · {total_activities} actividades · {int(total_run_km):,} km totales corridos
</footer>

<script>
// ═══ DATA ═══
const vo2maxTimeline = {js_list([[d, round(v, 1)] for d, v in vo2_timeline_sorted])};
const runningMonthly = {js_list([[d, v] for d, v in running_monthly_sorted])};
const paceTrendData = {js_list(pace_trend_data)};
const weeklyVolumeData = {js_list(weekly_data)};
const prTimelines = {js_dict({k: v for k, v in pr_timelines.items() if v})};
const sportNames = {js_list(sport_names)};
const sportCountVals = {js_list(sport_count_vals)};
const sportKmVals = {js_list(sport_km_vals)};
const sportColors = {js_list(sport_color_list)};
const aeLabels = {js_list(ae_labels)};
const aeValues = {js_list(ae_values)};
const anValues = {js_list(an_values)};
const yearlyKm = {js_dict({str(k): round(v, 1) for k, v in sorted(yearly_running.items())})};
const monthlyByYear = {js_dict({str(k): {str(m): round(v, 1) for m, v in mv.items()} for k, mv in sorted(monthly_by_year.items()) if k >= 2019})};
const trainingLoadData = {js_list(th_load_data[-200:])};  // last 200 records

Chart.defaults.color = '#8b949e';
Chart.defaults.borderColor = '#30363d';
Chart.defaults.font.family = "'Inter', -apple-system, sans-serif";

const chartDefaults = {{
  responsive: true,
  maintainAspectRatio: true,
  plugins: {{
    legend: {{ labels: {{ boxWidth: 12, padding: 16, font: {{ size: 11 }} }} }},
    tooltip: {{ backgroundColor: '#1c2333', borderColor: '#30363d', borderWidth: 1, padding: 12 }}
  }},
  scales: {{
    x: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }},
    y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
  }}
}};

// ── VO2MAX CHART ──
new Chart(document.getElementById('vo2maxChart'), {{
  type: 'line',
  data: {{
    labels: vo2maxTimeline.map(d => d[0]),
    datasets: [{{
      label: 'VO2Max',
      data: vo2maxTimeline.map(d => d[1]),
      borderColor: '#a8ff3e',
      backgroundColor: 'rgba(168,255,62,0.08)',
      borderWidth: 2.5,
      pointRadius: 2,
      pointHoverRadius: 5,
      fill: true,
      tension: 0.3
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'month' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }}, maxTicksLimit: 12 }} }},
      y: {{ min: 50, max: 65, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }},
    plugins: {{
      ...chartDefaults.plugins,
      annotation: {{}}
    }}
  }}
}});

// ── MONTHLY RUN CHART ──
new Chart(document.getElementById('monthlyRunChart'), {{
  type: 'bar',
  data: {{
    labels: runningMonthly.map(d => d[0]),
    datasets: [{{
      label: 'km/mes',
      data: runningMonthly.map(d => d[1]),
      backgroundColor: (ctx) => {{
        const v = ctx.raw;
        if (v >= 200) return 'rgba(168,255,62,0.85)';
        if (v >= 150) return 'rgba(0,212,255,0.7)';
        if (v >= 100) return 'rgba(0,212,255,0.4)';
        return 'rgba(0,212,255,0.2)';
      }},
      borderRadius: 4,
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'month' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }}, maxTicksLimit: 16 }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }}
  }}
}});

// ── PACE TREND CHART ──
new Chart(document.getElementById('paceTrendChart'), {{
  type: 'line',
  data: {{
    datasets: [{{
      label: 'Ritmo medio ~10km (s/km)',
      data: paceTrendData,
      borderColor: '#00d4ff',
      backgroundColor: 'rgba(0,212,255,0.08)',
      borderWidth: 2,
      pointRadius: 3,
      fill: true,
      tension: 0.4
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'month' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }}, maxTicksLimit: 12 }} }},
      y: {{
        reverse: true,
        grid: {{ color: '#21262d' }},
        ticks: {{
          font: {{ size: 10 }},
          callback: (v) => {{
            const m = Math.floor(v/60); const s = Math.round(v%60);
            return m + ':' + String(s).padStart(2,'0');
          }}
        }}
      }}
    }},
    plugins: {{
      ...chartDefaults.plugins,
      tooltip: {{
        ...chartDefaults.plugins.tooltip,
        callbacks: {{
          label: (ctx) => {{
            const v = ctx.raw.y;
            const m = Math.floor(v/60); const s = Math.round(v%60);
            return 'Ritmo: ' + m + ':' + String(s).padStart(2,'0') + ' /km';
          }}
        }}
      }}
    }}
  }}
}});

// ── TRAINING LOAD CHART ──
new Chart(document.getElementById('trainingLoadChart'), {{
  type: 'line',
  data: {{
    datasets: [{{
      label: 'Carga semanal',
      data: trainingLoadData,
      borderColor: '#ff6b35',
      backgroundColor: 'rgba(255,107,53,0.08)',
      borderWidth: 2,
      pointRadius: 1,
      fill: true,
      tension: 0.3
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'month' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }}, maxTicksLimit: 12 }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }}
  }}
}});

// ── PR PROGRESS CHART ──
const prColors = {{ 'Best 1km Run': '#ff4444', 'Best 5km Run': '#a8ff3e', 'Best 10km Run': '#00d4ff', 'Best Half Marathon': '#ff6b35', 'Best Full Marathon': '#ffdd00', 'Best 1mile Run': '#cc44ff' }};
const prLabels = {{ 'Best 1km Run': '1km', 'Best 5km Run': '5km', 'Best 10km Run': '10km', 'Best Half Marathon': 'HM', 'Best Full Marathon': 'Marathon', 'Best 1mile Run': '1 Mile' }};
const prDatasets = Object.entries(prTimelines).map(([k, v]) => ({{
  label: prLabels[k] || k,
  data: v,
  borderColor: prColors[k] || '#888',
  backgroundColor: (prColors[k] || '#888') + '22',
  borderWidth: 2,
  pointRadius: 4,
  pointHoverRadius: 7,
  fill: false,
  tension: 0.2
}}));

new Chart(document.getElementById('prProgressChart'), {{
  type: 'line',
  data: {{ datasets: prDatasets }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'year' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }},
      y: {{
        reverse: true,
        grid: {{ color: '#21262d' }},
        ticks: {{
          font: {{ size: 10 }},
          callback: (v) => {{
            if (v <= 0) return '';
            const h = Math.floor(v/3600); const m = Math.floor((v%3600)/60); const s = Math.round(v%60);
            if (h > 0) return h + 'h' + String(m).padStart(2,'0') + 'm';
            return m + ':' + String(s).padStart(2,'0');
          }}
        }}
      }}
    }},
    plugins: {{
      ...chartDefaults.plugins,
      tooltip: {{
        ...chartDefaults.plugins.tooltip,
        callbacks: {{
          label: (ctx) => {{
            const v = ctx.raw.y;
            const h = Math.floor(v/3600); const m = Math.floor((v%3600)/60); const s = Math.round(v%60);
            let t = h > 0 ? h + ':' + String(m).padStart(2,'0') + ':' + String(s).padStart(2,'0') : m + ':' + String(s).padStart(2,'0');
            return ctx.dataset.label + ': ' + t;
          }}
        }}
      }}
    }}
  }}
}});

// ── WEEKLY VOLUME CHART ──
new Chart(document.getElementById('weeklyVolumeChart'), {{
  type: 'bar',
  data: {{
    datasets: [{{
      label: 'km/semana',
      data: weeklyVolumeData,
      backgroundColor: 'rgba(168,255,62,0.6)',
      borderColor: 'rgba(168,255,62,0.9)',
      borderWidth: 1,
      borderRadius: 3,
    }}]
  }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ type: 'time', time: {{ unit: 'week' }}, grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }}, maxTicksLimit: 20 }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }}
  }}
}});

// ── SPORT DISTRIBUTION CHARTS ──
new Chart(document.getElementById('sportCountChart'), {{
  type: 'doughnut',
  data: {{
    labels: sportNames,
    datasets: [{{ data: sportCountVals, backgroundColor: sportColors, borderColor: '#161b22', borderWidth: 3, hoverOffset: 8 }}]
  }},
  options: {{
    responsive: true, maintainAspectRatio: true,
    plugins: {{ legend: {{ position: 'bottom', labels: {{ boxWidth: 12, padding: 12, font: {{ size: 11 }} }} }},
      tooltip: {{ backgroundColor: '#1c2333', borderColor: '#30363d', borderWidth: 1, padding: 12 }} }}
  }}
}});

new Chart(document.getElementById('sportKmChart'), {{
  type: 'doughnut',
  data: {{
    labels: sportNames,
    datasets: [{{ data: sportKmVals, backgroundColor: sportColors, borderColor: '#161b22', borderWidth: 3, hoverOffset: 8 }}]
  }},
  options: {{
    responsive: true, maintainAspectRatio: true,
    plugins: {{ legend: {{ position: 'bottom', labels: {{ boxWidth: 12, padding: 12, font: {{ size: 11 }} }} }},
      tooltip: {{ backgroundColor: '#1c2333', borderColor: '#30363d', borderWidth: 1, padding: 12,
        callbacks: {{ label: (ctx) => ctx.label + ': ' + ctx.raw.toFixed(0) + ' km' }} }} }}
  }}
}});

// ── MONTHLY BY YEAR CHART ──
const yearColors = {{
  '2019': 'rgba(0,212,255,0.5)', '2020': 'rgba(255,107,53,0.5)', '2021': 'rgba(168,255,62,0.5)',
  '2022': 'rgba(255,221,0,0.5)', '2023': 'rgba(204,68,255,0.5)', '2024': 'rgba(255,68,136,0.85)',
  '2025': 'rgba(0,255,187,0.9)', '2026': 'rgba(255,255,255,0.9)'
}};
const yearBorders = {{
  '2019': '#00d4ff', '2020': '#ff6b35', '2021': '#a8ff3e', '2022': '#ffdd00',
  '2023': '#cc44ff', '2024': '#ff4488', '2025': '#00ffbb', '2026': '#ffffff'
}};
const monthLabels = ['Ene','Feb','Mar','Abr','May','Jun','Jul','Ago','Sep','Oct','Nov','Dic'];
const yearDatasets = Object.entries(monthlyByYear).map(([yr, months]) => ({{
  label: yr,
  data: Array.from({{length:12}}, (_, i) => months[String(i+1)] || 0),
  backgroundColor: yearColors[yr] || 'rgba(128,128,128,0.4)',
  borderColor: yearBorders[yr] || '#888',
  borderWidth: 2,
  borderRadius: 3,
}}));
new Chart(document.getElementById('monthlyByYearChart'), {{
  type: 'bar',
  data: {{ labels: monthLabels, datasets: yearDatasets }},
  options: {{
    ...chartDefaults,
    scales: {{
      x: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }}
  }}
}});

// ── TRAINING EFFECT CHARTS ──
const teConfig = (values, label, color) => ({{
  type: 'bar',
  data: {{
    labels: ['1 - Mínimo', '2 - Mantiene', '3 - Mejora', '4 - Muy Mejora', '5 - Sobrecarga'],
    datasets: [{{ label, data: values, backgroundColor: [
      'rgba(68,136,255,0.7)', 'rgba(0,212,255,0.7)', 'rgba(168,255,62,0.7)',
      'rgba(255,221,0,0.7)', 'rgba(255,68,68,0.7)'
    ], borderRadius: 4 }}]
  }},
  options: {{
    responsive: true, maintainAspectRatio: true,
    plugins: {{ legend: {{ display: false }}, tooltip: {{ backgroundColor: '#1c2333', borderColor: '#30363d', borderWidth: 1, padding: 10 }} }},
    scales: {{
      x: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }} }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 9 }} }} }}
    }}
  }}
}});
new Chart(document.getElementById('aerobicTeChart'), teConfig(aeValues, 'Aeróbico', '#a8ff3e'));
new Chart(document.getElementById('anaerobicTeChart'), teConfig(anValues, 'Anaeróbico', '#ff6b35'));

// ── YEARLY KM CHART ──
new Chart(document.getElementById('yearlyKmChart'), {{
  type: 'bar',
  data: {{
    labels: Object.keys(yearlyKm),
    datasets: [{{
      label: 'km anuales',
      data: Object.values(yearlyKm),
      backgroundColor: Object.keys(yearlyKm).map(yr => yearColors[yr] || 'rgba(0,212,255,0.5)'),
      borderColor: Object.keys(yearlyKm).map(yr => yearBorders[yr] || '#00d4ff'),
      borderWidth: 2,
      borderRadius: 6,
    }}]
  }},
  options: {{
    ...chartDefaults,
    plugins: {{
      ...chartDefaults.plugins,
      datalabels: {{}}
    }},
    scales: {{
      x: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 11 }} }} }},
      y: {{ grid: {{ color: '#21262d' }}, ticks: {{ font: {{ size: 10 }} }} }}
    }}
  }}
}});

</script>
</body>
</html>"""

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        f.write(html)

    print(f"\nDashboard generated: {OUTPUT_PATH}")
    size_kb = os.path.getsize(OUTPUT_PATH) / 1024
    print(f"File size: {size_kb:.1f} KB")


if __name__ == '__main__':
    main()
