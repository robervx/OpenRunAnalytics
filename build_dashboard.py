#!/usr/bin/env python3
"""
Límite Personal — Dashboard de Rendimiento Deportivo
Genera dashboard.html con datos Garmin 2015-2026
"""
import json, os, math, datetime, glob, shutil
from collections import defaultdict

BASE          = os.path.dirname(os.path.abspath(__file__))
BASE_CONNECT  = os.path.join(BASE, 'DI_CONNECT')
BASE_FITNESS  = os.path.join(BASE_CONNECT, 'DI-Connect-Fitness')
BASE_METRICS  = os.path.join(BASE_CONNECT, 'DI-Connect-Metrics')
BASE_WELLNESS = os.path.join(BASE_CONNECT, 'DI-Connect-Wellness')
FIT_CACHE     = os.path.join(BASE, 'activities_cache_full.json')
FIT_CACHE_ALT = os.path.join(BASE, 'activities_cache.json')
TODAY         = datetime.date.today()
TODAY_STR     = str(TODAY)

# Objetivos de temporada 2026
GOALS = {
    '5km':  {'label': '5 km sub-17:45',   'dist': 5.000,  'target_s': 17*60+45},
    '10km': {'label': '10 km sub-36:30',  'dist': 10.000, 'target_s': 36*60+30},
    'hm':   {'label': 'Media sub-1:20:00','dist': 21.097, 'target_s': 80*60},
    'mar':  {'label': 'Maratón sub-2:58', 'dist': 42.195, 'target_s': 178*60},
}

# ─── HELPERS ───────────────────────────────────────────────────────────────
def fmt_time(s):
    if not s or s <= 0: return '--'
    s = int(s); h, rem = divmod(s, 3600); m, sec = divmod(rem, 60)
    return f"{h}:{m:02d}:{sec:02d}" if h else f"{m}:{sec:02d}"

def fmt_pace(s_per_km):
    if not s_per_km or s_per_km <= 0 or s_per_km > 1200: return '--:--'
    m, s = divmod(int(s_per_km), 60)
    return f"{m}:{s:02d}"

def valid_json(path):
    if not os.path.exists(path): return False
    with open(path, 'rb') as f: return f.read(10).strip(b'\x00') != b''

def normalize_sport(s):
    s = str(s).lower()
    if any(k in s for k in ['trail']): return 'trail_running'
    if any(k in s for k in ['run','track','street','treadmill']): return 'running'
    if any(k in s for k in ['indoor_cycling','spin','virtual']): return 'indoor_cycling'
    if any(k in s for k in ['cycl','bike','road_bik']): return 'cycling'
    if 'swim' in s or 'pool' in s or 'lap_swim' in s: return 'swimming'
    if any(k in s for k in ['strength','training','gym','fitness_equip']): return 'strength_training'
    if 'walk' in s or 'hik' in s: return 'walking'
    return 'other'

def days_ago(date_str):
    try:
        d = datetime.date.fromisoformat(date_str[:10])
        return (TODAY - d).days
    except: return 999

# ─── DATA LOADING ──────────────────────────────────────────────────────────
def load_all_activities():
    cache = FIT_CACHE if valid_json(FIT_CACHE) else FIT_CACHE_ALT
    if valid_json(cache):
        print(f"  Actividades: {cache}")
        with open(cache) as f: raw = json.load(f)
        acts = []
        for a in raw:
            sport = normalize_sport(a.get('sport',''))
            dist_km = (a.get('distance_m') or 0) / 1000
            elapsed = a.get('elapsed_s') or 0
            # Bloque G (docs/PERFIL_CORREDOR.md): total_moving_time del resumen
            # FIT viene vacío en el 100% de las actividades de running; usar
            # real_moving_s (reconstruido desde los records) antes que
            # elapsed — si no, el pace se calcula sobre tiempo parado incluido.
            moving  = a.get('real_moving_s') or a.get('moving_s') or elapsed
            if elapsed < 60: continue
            pace_s = (moving / dist_km) if dist_km > 0.1 else None
            acts.append({
                'date': a['start_time'][:10], 'dt': a['start_time'],
                'sport': sport, 'dist_km': round(dist_km,3),
                'elapsed_s': elapsed, 'moving_s': moving,
                'avg_hr': a.get('avg_hr'), 'max_hr': a.get('max_hr'),
                'calories': a.get('calories'), 'ascent_m': a.get('ascent_m'),
                'te': a.get('training_effect'), 'pace_s': pace_s,
                'avg_speed_ms': a.get('avg_speed_ms'),
                'anaerobic_te': a.get('anaerobic_te'),
                'hr_zone_times': a.get('hr_zone_times'),  # [s] por zona 1..7, actividades Intervals
                'source': a.get('source','fit'),
            })
        acts.sort(key=lambda x: x['dt'])
        return acts

    # Fallback JSON
    acts = []
    seen = set()
    for fname in ['rober_vx@rocketmail.com_3003_summarizedActivities.json',
                  'rober_vx@rocketmail.com_1001_summarizedActivities.json']:
        path = os.path.join(BASE_FITNESS, fname)
        if not valid_json(path): continue
        with open(path) as f: data = json.load(f)
        for a in data[0]['summarizedActivitiesExport']:
            ts  = datetime.datetime.fromtimestamp(a['beginTimestamp']/1000)
            key = ts.strftime('%Y-%m-%dT%H:%M')
            if key in seen: continue
            seen.add(key)
            dist_km  = a.get('distance',0)/100/1000
            elapsed  = (a.get('duration') or 0)/1000
            moving   = (a.get('movingDuration') or a.get('duration',0))/1000
            pace_s   = (moving/dist_km) if dist_km>0.1 else None
            acts.append({
                'date': ts.strftime('%Y-%m-%d'), 'dt': ts.strftime('%Y-%m-%dT%H:%M:%S'),
                'sport': normalize_sport(a.get('activityType','')),
                'dist_km': round(dist_km,3), 'elapsed_s': elapsed, 'moving_s': moving,
                'avg_hr': a.get('avgHr'), 'max_hr': a.get('maxHr'),
                'calories': a.get('calories'), 'ascent_m': (a.get('elevationGain') or 0)/100,
                'te': a.get('aerobicTrainingEffect'), 'pace_s': pace_s,
                'avg_speed_ms': None, 'source': 'json',
            })
    acts.sort(key=lambda x: x['dt'])
    return acts

def load_vo2max():
    recs = []
    for fname in sorted(os.listdir(BASE_METRICS)):
        if not fname.startswith('MetricsMaxMetData_'): continue
        path = os.path.join(BASE_METRICS, fname)
        if not valid_json(path): continue
        with open(path) as f: data = json.load(f)
        for d in (data if isinstance(data,list) else [data]):
            if d.get('sport')=='RUNNING' and float(d.get('vo2MaxValue',0))>0:
                recs.append({'date': d['calendarDate'], 'vo2max': float(d['vo2MaxValue']),
                             'fitness_age': d.get('fitnessAge')})
    recs.sort(key=lambda x: x['date'])
    by_month = {}
    for r in recs:
        ym = r['date'][:7]
        if ym not in by_month or r['vo2max'] > by_month[ym]['vo2max']:
            by_month[ym] = r
    return sorted(by_month.values(), key=lambda x: x['date'])

def load_training_history():
    all_th = []
    for fname in sorted(os.listdir(BASE_METRICS)):
        if not fname.startswith('TrainingHistory_'): continue
        path = os.path.join(BASE_METRICS, fname)
        if not valid_json(path): continue
        with open(path) as f: data = json.load(f)
        for d in (data if isinstance(data,list) else [data]):
            if d.get('weeklyTrainingLoadSum') and d.get('sport')=='RUNNING':
                all_th.append({
                    'date': d['calendarDate'], 'load': d['weeklyTrainingLoadSum'],
                    'status': d.get('trainingStatus',''), 'trend': d.get('fitnessLevelTrend',''),
                    'load_min': d.get('loadTunnelMin'), 'load_max': d.get('loadTunnelMax'),
                })
    all_th.sort(key=lambda x: x['date'])
    by_date = {}
    for r in all_th: by_date[r['date']] = r
    return sorted(by_date.values(), key=lambda x: x['date'])

def load_sleep():
    sleep_by_date = {}
    for fpath in sorted(glob.glob(os.path.join(BASE_WELLNESS,'*sleepData*.json'))):
        with open(fpath,'rb') as f:
            if f.read(10).strip(b'\x00')==b'': continue
        try:
            with open(fpath) as f: data = json.load(f)
            for d in (data if isinstance(data,list) else [data]):
                date = d.get('calendarDate')
                if not date: continue
                total = (d.get('deepSleepSeconds',0)+d.get('lightSleepSeconds',0)+d.get('remSleepSeconds',0))
                if total < 3600: continue
                sleep_by_date[date] = {
                    'total_h': round(total/3600,2),
                    'deep_h':  round(d.get('deepSleepSeconds',0)/3600,2),
                    'rem_h':   round(d.get('remSleepSeconds',0)/3600,2),
                    'light_h': round(d.get('lightSleepSeconds',0)/3600,2),
                }
        except: pass
    return sleep_by_date

def load_prs():
    path = os.path.join(BASE_FITNESS,'rober_vx@rocketmail.com_personalRecord.json')
    with open(path) as f: data = json.load(f)
    return data[0]['personalRecords']

def load_profile():
    path = os.path.join(BASE_WELLNESS,'10307370_userBioMetricProfileData.json')
    with open(path) as f: data = json.load(f)
    p = data[0] if isinstance(data,list) else data
    return {
        'height_cm': p.get('height',168),
        'weight_kg': round((p.get('weight') or 68000)/1000,1),
        'vo2max': p.get('vo2Max',55),
        'lthr': int(p.get('lactateThresholdHeartRate') or 175),
        'ftp': p.get('functionalThresholdPower',177),
    }

# ─── NEW FUNCTIONS ─────────────────────────────────────────────────────────
def load_atl_ctl():
    """Parse all MetricsAcuteTrainingLoad_*.json. Return dict keyed by YYYY-MM-DD."""
    by_date = {}
    for fname in sorted(os.listdir(BASE_METRICS)):
        if not fname.startswith('MetricsAcuteTrainingLoad_'): continue
        path = os.path.join(BASE_METRICS, fname)
        if not valid_json(path): continue
        try:
            with open(path) as f: data = json.load(f)
            for d in (data if isinstance(data, list) else [data]):
                ts = d.get('calendarDate')
                if not ts: continue
                # calendarDate may be epoch-ms (int) or ISO string (LIVE files)
                if isinstance(ts, str):
                    date_str = ts[:10]
                    sort_key = date_str
                else:
                    date_str = datetime.datetime.utcfromtimestamp(ts / 1000).strftime('%Y-%m-%d')
                    sort_key = d.get('timestamp', ts)
                entry = {
                    'atl':         d.get('dailyTrainingLoadAcute', 0),
                    'ctl':         d.get('dailyTrainingLoadChronic', 0),
                    'acwr':        d.get('dailyAcuteChronicWorkloadRatio', 0),
                    'acwr_status': d.get('acwrStatus', ''),
                    '_ts':         sort_key,
                }
                # Keep latest entry per date (highest _ts)
                if date_str not in by_date or entry['_ts'] > by_date[date_str]['_ts']:
                    by_date[date_str] = entry
        except Exception as e:
            print(f"  Warning load_atl_ctl {fname}: {e}")
    return by_date

def compute_aei(acts):
    """Aerobic Efficiency Index for running sessions, last 90 days."""
    cutoff = str(TODAY - datetime.timedelta(days=90))
    result = []
    for a in acts:
        if a['date'] < cutoff: continue
        if a.get('sport') != 'running': continue
        avg_hr = a.get('avg_hr') or 0
        pace_s = a.get('pace_s') or 0
        if avg_hr <= 0 or pace_s <= 0: continue
        if not (240 <= pace_s <= 600): continue
        if not (100 <= avg_hr <= 185): continue
        speed_m_min = 1000.0 / (pace_s / 60.0)
        aei = speed_m_min / avg_hr
        result.append({'date': a['date'], 'aei': round(aei, 4), 'pace_s': pace_s, 'avg_hr': avg_hr})
    return result

def classify_session_by_zones(zone_times, duration_s=0):
    """zone_times: [s] en zonas 1..7 (Intervals.icu). Z1+Z2=base, Z3=tempo,
    Z4-Z7=calidad — ver KPIs_Entrenamiento_Lab.md KPI 6 y 8.

    Umbrales calibrados contra actividades reales (nov-2026): el primer
    intento (high>=15%) clasificaba como "calidad" hasta tiradas largas de
    2h+ que solo tenían un 17% en Z4 por simple deriva cardiaca acumulada
    en el tiempo, no por intención de hacer series. Por eso una tirada
    larga (>90min) con mayoría de tiempo en Z1-Z2 se fuerza a 'base' antes
    de mirar porcentajes de zona alta.
    """
    total = sum(zone_times) if zone_times else 0
    if not total:
        return None
    low     = (zone_times[0] + zone_times[1]) / total  # Z1+Z2
    mid     = zone_times[2] / total                     # Z3
    high    = sum(zone_times[3:]) / total               # Z4-Z7
    z1_only = zone_times[0] / total

    if duration_s >= 90 * 60 and low >= 0.55:
        return 'base'          # tirada larga: deriva cardiaca no es "calidad"
    if high >= 0.30:
        return 'quality'       # Z4-Z7 claramente dominante
    if (mid + high) >= 0.45:
        return 'tempo'         # trabajo sostenido por encima de Z1-Z2, sin ser series duras
    if z1_only >= 0.85:
        return 'recovery'
    return 'base'

def classify_session_by_te(te, ate):
    """Fallback para actividades antiguas sin zonas (Garmin Training Effect)."""
    if not te or te == 0:
        return 'unknown'
    if te >= 3.5 and ate is not None and ate >= 1.5:
        return 'quality'
    if te >= 3.0 and (ate is None or (0.5 <= ate < 3.0)):
        return 'tempo'
    if te >= 1.0 and te < 3.5 and (ate is None or ate < 1.5):
        return 'base'
    if te < 1.5:
        return 'recovery'
    return 'unknown'

def compute_te_distribution(acts, days=28):
    """Clasifica sesiones de los últimos `days` días. Usa tiempo real en zona
    de FC (Intervals.icu) cuando está disponible; si no, cae al Training
    Effect de Garmin (actividades antiguas)."""
    cutoff = str(TODAY - datetime.timedelta(days=days))
    counts = {'base': 0, 'tempo': 0, 'quality': 0, 'recovery': 0, 'unknown': 0}
    zone_totals = [0] * 7
    for a in acts:
        if a['date'] < cutoff: continue
        zt = a.get('hr_zone_times')
        label = classify_session_by_zones(zt, a.get('elapsed_s') or 0) if zt else None
        if label is None:
            label = classify_session_by_te(a.get('te'), a.get('anaerobic_te'))
        else:
            for i in range(min(7, len(zt))):
                zone_totals[i] += zt[i]
        counts[label] += 1
    total = sum(counts.values())
    low_s, mid_s = zone_totals[0] + zone_totals[1], zone_totals[2]
    if mid_s > 0:
        pi = low_s / mid_s
    else:
        # sin suficiente dato de zonas reales: aproximación por nº de sesiones
        pi = (counts['base'] + counts['recovery']) / max(counts['tempo'], 1)
    counts['total'] = total
    counts['pi'] = round(pi, 2)
    return counts

def days_since_last_quality_session(acts, lookback_days=60):
    """Días desde la última sesión clasificada 'quality', mirando hacia atrás
    hasta lookback_days. None si no hay ninguna en ese rango."""
    cutoff = str(TODAY - datetime.timedelta(days=lookback_days))
    for a in reversed(acts):
        if a['date'] < cutoff:
            break
        zt = a.get('hr_zone_times')
        label = classify_session_by_zones(zt, a.get('elapsed_s') or 0) if zt else None
        if label is None:
            label = classify_session_by_te(a.get('te'), a.get('anaerobic_te'))
        if label == 'quality':
            return days_ago(a['date'])
    return None

# ─── MOTOR DE INSIGHTS ──────────────────────────────────────────────────────
# Ver docs/MOTOR_DE_INSIGHTS.md para la justificación científica completa de
# cada regla. Principio: un único insight primario (nunca una lista plana de
# señales sueltas), porque el riesgo real es combinado, no la suma de partes
# (Gabbett 2016 + Halson 2014: ACWR alto y sueño bajo multiplican el riesgo,
# no se promedian).
def generate_insights(tsb, acwr, acwr_status, sleep_today, sleep_scores_7d,
                       ctl_diff_7d, aei_diff_7v30, te_base_pct, te_tempo_pct,
                       te_quality_pct, pi, days_since_quality, vdot):
    low_sleep_nights_7d = sum(1 for s in sleep_scores_7d if s is not None and s < 50)
    sleep_today_v = sleep_today if sleep_today is not None else 50  # neutral si no hay dato

    def fmt_pct(x): return f"{x:.0f}" if x is not None else "?"

    primary = None

    # Regla 1: riesgo compuesto (ACWR muy alto + sueño muy bajo)
    if acwr is not None and acwr > 1.5 and sleep_today_v < 50:
        primary = {
            'title': 'Descanso total — riesgo compuesto', 'severity': 'danger', 'rule': 1,
            'why': f"ACWR {acwr:.2f} y sueño {fmt_pct(sleep_today)}/100 hoy: la carga ya es alta y el cuerpo no está recuperando — el riesgo no se suma, se multiplica (Gabbett 2016; Halson 2014).",
        }
    # Regla 2: ACWR solo muy alto
    elif acwr is not None and acwr > 1.5:
        primary = {
            'title': 'Reduce carga ya — ACWR en zona de riesgo', 'severity': 'danger', 'rule': 2,
            'why': f"ACWR {acwr:.2f}, por encima de 1.5 — Gabbett (2016) lo asocia a un riesgo de lesión 2-4x mayor.",
        }
    # Regla 3: sueño crítico solo
    elif sleep_today is not None and sleep_today < 35:
        primary = {
            'title': 'Prioriza dormir — no sesión dura', 'severity': 'danger', 'rule': 3,
            'why': f"Sleep Score {sleep_today:.0f}/100 — por debajo de 35, el daño de una sesión exigente supera el beneficio (Halson 2014).",
        }
    # Regla 4: carga moderada-alta + deuda de sueño acumulada
    elif acwr is not None and 1.3 <= acwr <= 1.5 and low_sleep_nights_7d >= 3:
        primary = {
            'title': 'Semana de bajar intensidad', 'severity': 'warning', 'rule': 4,
            'why': f"ACWR {acwr:.2f} (zona alta) y {low_sleep_nights_7d} noches con sueño <50/100 en los últimos 7 días — no es un mal dato puntual, es una tendencia.",
        }
    # Regla 5: sweet spot
    elif tsb is not None and -5 <= tsb <= 10 and sleep_today_v >= 55:
        primary = {
            'title': 'Sweet spot — entrena con calidad', 'severity': 'success', 'rule': 5,
            'why': f"TSB {tsb:+.0f} (fitness y fatiga equilibrados) con sueño {fmt_pct(sleep_today)}/100 — zona de adaptación óptima (Banister 1991).",
        }
    # Regla 6: zona gris persistente
    elif pi is not None and pi < 1.5 and days_since_quality is not None and days_since_quality >= 10:
        primary = {
            'title': 'Rompe la zona gris — mete una serie', 'severity': 'warning', 'rule': 6,
            'why': f"Polarization Index {pi:.2f} (bajo) y {days_since_quality} días sin sesión de calidad — patrón de zona gris, no un día suelto (Seiler 2009).",
        }
    # Regla 7: demasiado fresco
    elif tsb is not None and tsb > 25:
        primary = {
            'title': 'Añade carga — estás perdiendo forma', 'severity': 'warning', 'rule': 7,
            'why': f"TSB {tsb:+.0f}, por encima de +25 — llevas demasiados días sin estímulo suficiente y el CTL empieza a diluirse.",
        }
    # Regla 8: fatiga temprana vía AEI
    elif aei_diff_7v30 is not None and aei_diff_7v30 < -0.02 and acwr is not None and acwr > 1.0:
        primary = {
            'title': 'Fatiga acumulada probable, no pérdida de forma', 'severity': 'warning', 'rule': 8,
            'why': f"Tu AEI ha bajado {abs(aei_diff_7v30):.3f} (7d vs 30d) mientras la carga sigue subiendo — señal más temprana de fatiga que el rendimiento mismo.",
        }
    # Regla 9: sin alarmas
    else:
        primary = {
            'title': 'Entrena según el plan', 'severity': 'neutral', 'rule': 9,
            'why': "Sin señales de alarma ni de oportunidad especial en carga, sueño o distribución.",
        }

    secondary = []
    if primary['rule'] not in (1, 2, 4) and ctl_diff_7d is not None:
        if ctl_diff_7d > 3:
            secondary.append({'title': 'CTL subiendo', 'detail': f"+{ctl_diff_7d:.0f} en 7 días — bloque de carga consolidando."})
        elif ctl_diff_7d < -3:
            secondary.append({'title': 'CTL bajando', 'detail': f"{ctl_diff_7d:.0f} en 7 días — volumen reciente insuficiente para mantener la base."})
    if primary['rule'] != 6 and te_base_pct is not None:
        secondary.append({
            'title': 'Distribución 28 días',
            'detail': f"Base {fmt_pct(te_base_pct)}% · Tempo {fmt_pct(te_tempo_pct)}% · Calidad {fmt_pct(te_quality_pct)}%",
        })

    return {'primary': primary, 'secondary': secondary[:2]}

def compute_sleep_score(sleep_by_date, date_str):
    """Return 0-100 sleep quality score or None.

    Pesos 40/30/20/10 según KPIs_Entrenamiento_Lab.md KPI 7. El export de
    Garmin no trae interrupciones/despertares como dato propio, así que el
    10% restante usa % de sueño ligero como proxy (más ligero = más
    fragmentado) — es una aproximación declarada, no la "penalización de
    interrupciones" literal del doc, que no tenemos cómo medir con estos datos.
    """
    if date_str not in sleep_by_date: return None
    s = sleep_by_date[date_str]
    total_score  = min(s['total_h'] / 8.0, 1.0) * 40
    deep_score   = min(s['deep_h'] / 1.5, 1.0) * 30
    rem_score    = min(s['rem_h'] / 1.75, 1.0) * 20
    light_pct    = s['light_h'] / max(s['total_h'], 0.1)
    interruption_proxy_score = max(0, (0.5 - light_pct)) * 20  # máximo 10 pts (light_pct=0 -> 0.5*20=10)
    score = total_score + deep_score + rem_score + interruption_proxy_score
    return round(min(score, 100), 1)

def sleep_action(score):
    if score is None: return "Sin datos"
    if score >= 70:   return "Sesión completa ✓"
    if score >= 55:   return "Evita máximos"
    if score >= 40:   return "Reduce 20% intensidad"
    if score >= 25:   return "Suave o movilidad"
    return "Descanso activo"

# ─── VDOT & PREDICTIONS ────────────────────────────────────────────────────
def vdot_from_race(dist_km, time_s):
    if time_s<=0 or dist_km<=0: return 0
    t = time_s/60; v = dist_km*1000/t
    vo2     = -4.60 + 0.182258*v + 0.000104*v**2
    pct_max =  0.80 + 0.1894393*math.exp(-0.012778*t) + 0.2989558*math.exp(-0.1932605*t)
    return round(vo2/pct_max,2) if pct_max>0 else 0

def predict_time(dist_km, vdot):
    if vdot<=0: return None
    lo_s, hi_s = dist_km*120, dist_km*900
    for _ in range(80):
        mid_s = (lo_s+hi_s)/2
        if vdot_from_race(dist_km,mid_s)>vdot: lo_s=mid_s
        else: hi_s=mid_s
        if abs(hi_s-lo_s)<0.1: break
    return (lo_s+hi_s)/2

def riegel(t1_s, d1_km, d2_km):
    # El exponente estándar de Riegel (1.06) es conocido por ser optimista
    # específicamente al extrapolar de media a maratón completo (el fade de
    # resistencia específica de maratón no es solo "más distancia a la misma
    # pérdida relativa" — depende de series largas/nutrición que un ritmo de
    # media no demuestra). Se usa 1.15 solo para ese salto concreto; ver
    # auditoría de predicciones en docs/PROMPT_auditoria_integral.md.
    exp = 1.15 if (d1_km < 30.0 and d2_km >= 30.0) else 1.06
    return t1_s*(d2_km/d1_km)**exp

def jack_daniels_paces(endurance_vdot, speed_vdot=None):
    """Ritmos Jack Daniels usando velocidad directa en curva VO2-velocidad.
    Fracciones calibradas contra las tablas de Running Formula (Daniels, 2014).
    Arquitectura dual-VDOT: E/M/T/I usan VDOT de resistencia (HM/10k);
    R usa VDOT de velocidad (1-milla) que refleja capacidad neuromuscular.
    """
    svdot = speed_vdot if speed_vdot and speed_vdot > endurance_vdot else endurance_vdot
    def pace_s_per_km(vdot, fraction):
        vo2_target = fraction * vdot
        a, b, c = 0.000104, 0.182258, -(vo2_target + 4.60)
        disc = b * b - 4 * a * c
        if disc < 0: return None
        v = (-b + math.sqrt(disc)) / (2 * a)   # m/min
        return 60000.0 / v                       # s/km
    r_pace = pace_s_per_km(svdot, 0.98)
    return {
        'E': pace_s_per_km(endurance_vdot, 0.63),   # ~63 % VO2max — fácil/conversacional
        'M': pace_s_per_km(endurance_vdot, 0.70),   # ~70 %  — ritmo de maratón
        'T': pace_s_per_km(endurance_vdot, 0.79),   # ~79 %  — umbral/tempo
        'I': pace_s_per_km(endurance_vdot, 0.90),   # ~90 %  — intervalos VO2max
        'R': r_pace,                                 # ~98 % speed VDOT — repeticiones
        'R_200m': r_pace * 0.2 if r_pace else None,  # tiempo para 200m en segundos
        'R_400m': r_pace * 0.4 if r_pace else None,  # tiempo para 400m en segundos
    }

def build_predictions(prs, vo2_hist, profile):
    race_ref = {
        'Best 1km Run':1.0,'Best 5km Run':5.0,'Best 10km Run':10.0,
        'Best Half Marathon':21.097,'Best Full Marathon':42.195,'Best 1mile Run':1.609,
    }
    pr_best = {}
    for p in sorted(prs, key=lambda x: x['createdDate']):
        rt = p.get('personalRecordType','')
        if rt not in race_ref: continue
        dist = race_ref[rt]; t_s = float(p['value'])
        pace = t_s/dist
        if pace<150 or pace>700: continue
        if rt not in pr_best or t_s<pr_best[rt][0]:
            pr_best[rt] = (t_s, rt, p['createdDate'])

    vdot_candidates = []
    for rt,(t_s,label,date) in pr_best.items():
        v = vdot_from_race(race_ref[rt], t_s)
        if v>35: vdot_candidates.append((v, race_ref[rt], t_s, label, date))
    vdot_candidates.sort(key=lambda x:-x[0])
    best_vdot_overall,anchor_d,anchor_t,vdot_label,vdot_date = vdot_candidates[0] if vdot_candidates else (55,10,2273,'estimado','')

    def select_vdot_for_dist(target_km):
        """Return appropriate VDOT for target distance, avoiding short-distance extrapolation."""
        if target_km >= 30.0:
            # Marathon: only use marathon/ultra data
            pool = [(v,d) for v,d,_,_,_ in vdot_candidates if d >= 30.0]
            if not pool:
                # Fall back to HM with endurance penalty
                pool_hm = [(v,d) for v,d,_,_,_ in vdot_candidates if d >= 15.0]
                return max(v for v,d in pool_hm) * 0.96 if pool_hm else best_vdot_overall * 0.88
            return max(v for v,d in pool)
        if target_km >= 5.0:
            # 5k and above: exclude distances shorter than 3km (no mile/1k extrapolation)
            pool = [(v,d) for v,d,_,_,_ in vdot_candidates if d >= 3.0]
            return max(v for v,d in pool) if pool else best_vdot_overall
        # Short distances: use all
        return best_vdot_overall

    best_vdot = best_vdot_overall  # keep for 1km/mile predictions only

    cutoff = str(TODAY-datetime.timedelta(days=180))
    recent = [v['vo2max'] for v in vo2_hist if v['date']>=cutoff]
    current_vo2max = max(recent) if recent else profile['vo2max']

    # VDOT histórico desde PRs para scatter
    vdot_history = []
    for p in prs:
        rt = p.get('personalRecordType','')
        if rt not in race_ref: continue
        t_s = float(p['value']); dist=race_ref[rt]; pace=t_s/dist
        if pace<150 or pace>700: continue
        v = vdot_from_race(dist,t_s)
        if v>35: vdot_history.append({'date':p['createdDate'],'vdot':v,'label':rt})
    vdot_history.sort(key=lambda x:x['date'])

    distances = [
        (1.0,'1 km','1km'),(1.609,'1 Milla','1mi'),(5.0,'5 km','5km'),
        (10.0,'10 km','10km'),(21.097,'Media Maratón','hm'),(42.195,'Maratón','mar'),
    ]
    pr_key_map = {1.0:'Best 1km Run',1.609:'Best 1mile Run',5.0:'Best 5km Run',
                  10.0:'Best 10km Run',21.097:'Best Half Marathon',42.195:'Best Full Marathon'}
    # Build a lookup of the best PR time (+ fecha) per distance para anclar Riegel
    pr_times_by_dist = {}
    pr_dates_by_dist = {}
    for pr_d, pr_key in [(1.609,'Best 1mile Run'),(5.0,'Best 5km Run'),
                          (10.0,'Best 10km Run'),(21.097,'Best Half Marathon'),
                          (42.195,'Best Full Marathon')]:
        if pr_key in pr_best:
            pr_times_by_dist[pr_d] = pr_best[pr_key][0]
            pr_dates_by_dist[pr_d] = pr_best[pr_key][2]

    preds = []
    for dist,label,key in distances:
        dist_vdot = select_vdot_for_dist(dist)
        t_vdot   = predict_time(dist, dist_vdot)

        # Ancla de Riegel: la distancia disponible que minimiza ratio de
        # distancia + antigüedad del PR. Nunca la misma distancia objetivo
        # (para eso ya está la columna "PR Actual"; Riegel ahí sería
        # redundante). Antes se forzaba "la más corta disponible", lo que
        # maximizaba la extrapolación en vez de minimizarla — ej. el 5K se
        # anclaba en la milla (3.1x de distancia) en vez del 10K (2x).
        other_dists = {d: t for d, t in pr_times_by_dist.items() if d != dist}
        if other_dists:
            def _anchor_score(d, _dist=dist):
                age_years = days_ago(pr_dates_by_dist[d]) / 365.0
                return abs(math.log(d / _dist)) + 0.1 * age_years
            riegel_anchor_d = min(other_dists, key=_anchor_score)
            riegel_anchor_t = other_dists[riegel_anchor_d]
        else:
            riegel_anchor_d, riegel_anchor_t = anchor_d, anchor_t
        t_riegel = riegel(riegel_anchor_t, riegel_anchor_d, dist) if riegel_anchor_d != dist else t_vdot

        # Light Riegel weight — VDOT dominates, Riegel adds realism at longer distances
        riegel_w = 0.30 if dist >= 30.0 else 0.20 if dist >= 10.0 else 0.15
        t_pred   = t_vdot*(1-riegel_w) + t_riegel*riegel_w if t_vdot and t_riegel else t_vdot
        t_v2     = predict_time(dist, dist_vdot*1.02)
        t_v5     = predict_time(dist, dist_vdot*1.05)
        pr_info  = pr_best.get(pr_key_map.get(dist))
        goal_s   = None
        if key=='5km':  goal_s=GOALS['5km']['target_s']
        if key=='10km': goal_s=GOALS['10km']['target_s']
        if key=='hm':   goal_s=GOALS['hm']['target_s']
        if key=='mar':  goal_s=GOALS['mar']['target_s']
        preds.append({
            'dist':dist,'label':label,'key':key,
            't_pred':t_pred,'t_vdot':t_vdot,'t_riegel':t_riegel,
            't_v2':t_v2,'t_v5':t_v5,
            'pr_s': pr_info[0] if pr_info else None,
            'pr_date': pr_info[2] if pr_info else None,
            'goal_s': goal_s,
        })
    jd = jack_daniels_paces(select_vdot_for_dist(5.0), speed_vdot=best_vdot_overall)
    return {
        'vdot': best_vdot, 'vdot_label': vdot_label, 'vdot_date': vdot_date,
        'best_vdot_overall': best_vdot_overall,
        'current_vo2max': current_vo2max, 'preds': preds, 'pr_best': pr_best,
        'vdot_history': vdot_history, 'jd_paces': jd,
    }

# ─── ACTIVITY ANALYSIS ─────────────────────────────────────────────────────
def analyze_activities(acts, sleep_by_date):
    if not acts: return {}

    # ── Últ. entrenamiento ──
    last = acts[-1]
    last_pace = fmt_pace(last['pace_s']) if last['sport']=='running' and last['pace_s'] else None

    # ── Esta semana ──
    monday = TODAY - datetime.timedelta(days=TODAY.weekday())
    week_acts  = [a for a in acts if a['date'] >= str(monday)]
    week_km    = round(sum(a['dist_km'] for a in week_acts),1)
    week_hrs   = round(sum(a['elapsed_s'] for a in week_acts)/3600,1)

    # Media últimas 4 semanas (excluyendo actual)
    prev4_km = []
    for i in range(1,5):
        ws = monday - datetime.timedelta(weeks=i)
        we = ws + datetime.timedelta(days=6)
        km = sum(a['dist_km'] for a in acts if str(ws)<=a['date']<=str(we))
        prev4_km.append(km)
    avg4_km = round(sum(prev4_km)/4,1) if prev4_km else 0

    # ── Últimos 30 días ──
    d30 = str(TODAY - datetime.timedelta(days=30))
    d60 = str(TODAY - datetime.timedelta(days=60))
    acts30 = [a for a in acts if a['date'] >= d30]
    acts_prev30 = [a for a in acts if d60 <= a['date'] < d30]
    km30   = round(sum(a['dist_km'] for a in acts30),1)
    km_p30 = round(sum(a['dist_km'] for a in acts_prev30),1)
    sessions30 = len(acts30)
    hrs30  = round(sum(a['elapsed_s'] for a in acts30)/3600,1)

    # ── Sueño últimos 7 días ──
    sleep7 = []
    for i in range(7):
        d = str(TODAY - datetime.timedelta(days=i))
        if d in sleep_by_date: sleep7.append(sleep_by_date[d])
    avg_sleep   = round(sum(s['total_h'] for s in sleep7)/len(sleep7),1) if sleep7 else None
    avg_deep    = round(sum(s['deep_h'] for s in sleep7)/len(sleep7),1) if sleep7 else None
    avg_rem     = round(sum(s['rem_h'] for s in sleep7)/len(sleep7),1) if sleep7 else None

    # ── Racha ──
    streak = 0; d = TODAY
    act_dates = {a['date'] for a in acts}
    while str(d) in act_dates or str(d) == TODAY_STR:
        if str(d) in act_dates: streak += 1
        d -= datetime.timedelta(days=1)
        if (TODAY - d).days > 365: break
    max_streak = 0; cur = 0
    for a in acts:
        if cur==0:
            cur=1; prev=a['date']
        else:
            prev_d = datetime.date.fromisoformat(prev)
            this_d = datetime.date.fromisoformat(a['date'])
            if (this_d-prev_d).days==1: cur+=1
            elif (this_d-prev_d).days>1: max_streak=max(max_streak,cur); cur=1
            prev=a['date']
    max_streak = max(max_streak, cur)

    # ── Totales por año ──
    by_year = defaultdict(lambda:{'km':0,'sessions':0,'hrs':0})
    for a in acts:
        yr = a['date'][:4]
        by_year[yr]['km']       += a['dist_km']
        by_year[yr]['sessions'] += 1
        by_year[yr]['hrs']      += a['elapsed_s']/3600
    yearly = []
    for yr in sorted(by_year.keys()):
        v = by_year[yr]
        yearly.append({'year':yr,'km':round(v['km'],0),'sessions':v['sessions'],'hrs':round(v['hrs'],0)})

    yr_now  = str(TODAY.year)
    yr_prev = str(TODAY.year-1)
    km_ytd  = by_year[yr_now]['km']
    km_last = by_year[yr_prev]['km']
    # KM mismo período año anterior
    same_day_last = str(TODAY.replace(year=TODAY.year-1))
    km_last_ytd = round(sum(a['dist_km'] for a in acts if a['date'][:4]==yr_prev and a['date']<=same_day_last),1)

    # ── KM mensuales ──
    this_month = TODAY_STR[:7]
    last_month = (TODAY.replace(day=1)-datetime.timedelta(days=1)).strftime('%Y-%m')
    km_this_m = round(sum(a['dist_km'] for a in acts if a['date'][:7]==this_month),1)
    km_last_m = round(sum(a['dist_km'] for a in acts if a['date'][:7]==last_month),1)
    same_month_lastyear = f"{TODAY.year-1}-{TODAY.month:02d}"
    km_same_m_ly = round(sum(a['dist_km'] for a in acts if a['date'][:7]==same_month_lastyear),1)

    # ── Volumen mensual histórico (para chart) ──
    monthly = defaultdict(lambda:{'km':0,'km_bike':0,'count':0,'hrs':0})
    for a in acts:
        ym = a['date'][:7]
        monthly[ym]['hrs'] += a['elapsed_s']/3600
        monthly[ym]['count'] += 1
        if a['sport'] in ('running','trail_running'):
            monthly[ym]['km'] += a['dist_km']
        elif a['sport'] in ('cycling','indoor_cycling'):
            monthly[ym]['km_bike'] += a['dist_km']
    monthly_list = [{'month':ym,'km':round(v['km'],1),'km_bike':round(v['km_bike'],1),
                     'count':v['count'],'hrs':round(v['hrs'],1)}
                    for ym,v in sorted(monthly.items())]

    # ── Evolución pace (running >3km) ──
    pace_year = defaultdict(list); hr_year = defaultdict(list)
    for a in acts:
        if a['sport'] not in ('running','trail_running'): continue
        if a['dist_km']<3 or not a['pace_s']: continue
        if 220<a['pace_s']<700:
            yr = a['date'][:4]; pace_year[yr].append(a['pace_s'])
            if a.get('avg_hr') and 100<a['avg_hr']<200:
                hr_year[yr].append(a['avg_hr'])
    pace_evol = []
    for yr in sorted(pace_year):
        p=sorted(pace_year[yr]); n=len(p)
        if n>=5:
            pace_evol.append({'year':yr,'p10':round(p[n//10],1),'p50':round(p[n//2],1),
                              'p75':round(p[n*3//4],1),'count':n})
    hr_evol = [{'year':yr,'avg':round(sum(v)/len(v),1)} for yr,v in sorted(hr_year.items()) if v]

    # ── Distribución deporte ──
    sport_km = defaultdict(float)
    for a in acts:
        sport_km[a['sport']] += a['dist_km'] if a['dist_km'] else (a['elapsed_s']/3600)*10
    sport_dist = sorted(sport_km.items(), key=lambda x:-x[1])

    # ── Eficiencia aeróbica Z2 ──
    aero_monthly = defaultdict(list)
    for a in acts:
        if a['sport']!='running': continue
        hr=a.get('avg_hr'); sp=a.get('avg_speed_ms')
        if not hr or not sp or not a['pace_s']: continue
        if 130<=hr<=155 and a['dist_km']>=4 and 250<=a['pace_s']<=450:
            eff = sp/hr*1000
            if 10<eff<40: aero_monthly[a['date'][:7]].append(eff)
    aero_eff = [{'month':ym,'eff':round(sum(v)/len(v),2)}
                for ym,v in sorted(aero_monthly.items()) if len(v)>=1]

    # ── Sueño histórico mensual ──
    sleep_monthly = defaultdict(list)
    for date,s in sleep_by_date.items():
        sleep_monthly[date[:7]].append(s['total_h'])
    sleep_hist = [{'month':ym,'avg':round(sum(v)/len(v),1)}
                  for ym,v in sorted(sleep_monthly.items()) if v]

    return {
        'total_count': len(acts), 'first_date': acts[0]['date'], 'last_date': acts[-1]['date'],
        'last': last, 'last_pace': last_pace,
        'week_acts': len(week_acts), 'week_km': week_km, 'week_hrs': week_hrs, 'avg4_km': avg4_km,
        'km30': km30, 'km_p30': km_p30, 'sessions30': sessions30, 'hrs30': hrs30,
        'avg_sleep': avg_sleep, 'avg_deep': avg_deep, 'avg_rem': avg_rem,
        'streak': streak, 'max_streak': max_streak,
        'yearly': yearly,
        'km_ytd': round(km_ytd,0), 'km_last': km_last, 'km_last_ytd': km_last_ytd,
        'km_this_m': km_this_m, 'km_last_m': km_last_m, 'km_same_m_ly': km_same_m_ly,
        'monthly_list': monthly_list, 'pace_evol': pace_evol, 'hr_evol': hr_evol,
        'sport_dist': sport_dist, 'aero_eff': aero_eff, 'sleep_hist': sleep_hist,
    }

def analyze_load(th, acts):
    if not th: return {'current':{},'load_series':[],'load_2y':[],'aero_eff':[],'status_dist':{}}
    current = th[-1] if th else {}
    cutoff_2y = str(TODAY - datetime.timedelta(days=730))
    load_2y = [r for r in th if r['date']>=cutoff_2y]
    status_dist = defaultdict(int)
    for r in th:
        if r['status']: status_dist[r['status']] += 1
    # % días en rango últimos 30d
    th30 = [r for r in th if r['date']>=str(TODAY-datetime.timedelta(days=30))]
    in_range = sum(1 for r in th30 if r.get('load_min') and r.get('load_max')
                   and r['load_min']<=r['load']<=r['load_max'])
    in_range_pct = round(in_range/len(th30)*100) if th30 else 0
    # Tendencia VO2 (3m antes vs ahora)
    return {'current':current,'load_2y':load_2y,'load_series':th,
            'status_dist':dict(status_dist),'in_range_pct':in_range_pct}

# generate_coach_advice() se retiró — sustituido por generate_insights()
# (ver docs/MOTOR_DE_INSIGHTS.md): señales combinadas en un único insight
# primario en vez de hasta 4 tarjetas independientes sin relación entre sí.

# ─── HTML GENERATOR ────────────────────────────────────────────────────────
def generate_html(acts, act_stats, load_data, pred_data, vo2_hist, profile, sleep_by_date,
                  atl_ctl_data=None, aei_data=None, te_dist=None, training_history=None):
    s = act_stats
    l = load_data
    p = pred_data
    current = l.get('current',{})
    if atl_ctl_data is None: atl_ctl_data = {}
    if aei_data is None:     aei_data = []
    if te_dist is None:      te_dist = {'base':0,'tempo':0,'quality':0,'recovery':0,'unknown':0,'total':0,'pi':0}
    if training_history is None: training_history = []

    # Serializar datos para JS
    monthly_js    = json.dumps(s.get('monthly_list',[]))
    pace_evol_js  = json.dumps(s.get('pace_evol',[]))
    hr_evol_js    = json.dumps(s.get('hr_evol',[]))
    vo2_js        = json.dumps([{'date':v['date'],'vo2':v['vo2max'],'age':v.get('fitness_age')} for v in vo2_hist])
    load_2y_js    = json.dumps([{'date':r['date'],'load':r['load'],'min':r.get('load_min'),'max':r.get('load_max')} for r in l.get('load_2y',[])])
    aero_eff_js   = json.dumps(s.get('aero_eff',[]))
    sleep_hist_js = json.dumps(s.get('sleep_hist',[]))
    sport_dist_js = json.dumps([{'sport':k,'km':round(v,0)} for k,v in s.get('sport_dist',[])])
    vdot_hist_js  = json.dumps(p.get('vdot_history',[]))
    yearly_js     = json.dumps(s.get('yearly',[]))

    # ── ATL/CTL data for JS (últimos 180 días CON DATO, no 180 días de
    # calendario) — la fuente (export de Garmin) puede llevar meses sin
    # actualizarse; anclar a "hoy" dejaba la ventana vacía y rompía tanto el
    # gráfico como las tarjetas TSB/ACWR de Laboratorio en cuanto pasaban
    # 180 días desde el último dato real. Se ancla a la fecha del dato más
    # reciente disponible, sea cual sea.
    all_atl_ctl_series_full = sorted(
        [{'date': d, 'atl': v['atl'], 'ctl': v['ctl'], 'acwr': v['acwr'], 'status': v['acwr_status']}
         for d, v in atl_ctl_data.items()],
        key=lambda x: x['date']
    )
    latest_data_date = all_atl_ctl_series_full[-1]['date'] if all_atl_ctl_series_full else str(TODAY)
    cutoff_180 = str(datetime.date.fromisoformat(latest_data_date) - datetime.timedelta(days=180))
    atl_ctl_series = [e for e in all_atl_ctl_series_full if e['date'] >= cutoff_180]
    atl_ctl_js = json.dumps(atl_ctl_series)
    aei_js     = json.dumps(aei_data)

    # ── LABORATORIO KPIs ──
    # Latest ATL/CTL — use the most recent entry with ACWR > 0 (actual training data)
    # Se busca sobre TODO el histórico (no solo la ventana de 180d del gráfico),
    # para que la tarjeta de hoy nunca se quede sin dato solo por antigüedad.
    active_entries = [e for e in all_atl_ctl_series_full if e.get('acwr', 0) > 0]
    latest_atl_ctl = active_entries[-1] if active_entries else (all_atl_ctl_series_full[-1] if all_atl_ctl_series_full else None)
    lab_atl  = latest_atl_ctl['atl']  if latest_atl_ctl else None
    lab_ctl  = latest_atl_ctl['ctl']  if latest_atl_ctl else None
    lab_tsb  = (lab_ctl - lab_atl)    if (lab_ctl is not None and lab_atl is not None) else None
    lab_acwr = latest_atl_ctl['acwr'] if latest_atl_ctl else None
    lab_acwr_status = latest_atl_ctl['status'] if latest_atl_ctl else ''
    lab_data_date = latest_atl_ctl['date'] if latest_atl_ctl else None
    lab_data_days_ago = (TODAY - datetime.date.fromisoformat(lab_data_date)).days if lab_data_date else None
    lab_data_stale = lab_data_days_ago is not None and lab_data_days_ago > 14

    # TSB label/color — Garmin uses its own load scale (hundreds to thousands), not TSS 0-150
    # Use ACWR-based status as primary signal; TSB direction as secondary
    if lab_tsb is None:
        tsb_label = 'Sin datos'; tsb_color = '#8b8fa8'
    elif lab_tsb > 100:
        tsb_label = 'MUY FRESCO'; tsb_color = '#00d4aa'
    elif lab_tsb > 20:
        tsb_label = 'FRESCO';    tsb_color = '#4ecdc4'
    elif lab_tsb >= -50:
        tsb_label = 'SWEET SPOT'; tsb_color = '#ffd93d'
    elif lab_tsb >= -200:
        tsb_label = 'CARGADO';   tsb_color = '#ffa502'
    else:
        tsb_label = 'RIESGO';    tsb_color = '#ff4757'

    # ACWR color — includes OPTIMAL status from Garmin
    ACWR_COLORS = {'LOW':'#00d4aa','OPTIMAL':'#6c63ff','MODERATE':'#ffd93d','HIGH':'#ffa502','VERY_HIGH':'#ff4757'}
    acwr_color = ACWR_COLORS.get(lab_acwr_status, '#8b8fa8')

    # Sleep score yesterday
    yesterday_str = str(TODAY - datetime.timedelta(days=1))
    sleep_score_y = compute_sleep_score(sleep_by_date, yesterday_str)
    sleep_action_y = sleep_action(sleep_score_y)
    sleep_score_color = (
        '#00d4aa' if (sleep_score_y and sleep_score_y >= 70) else
        '#ffd93d' if (sleep_score_y and sleep_score_y >= 55) else
        '#ffa502' if (sleep_score_y and sleep_score_y >= 40) else
        '#ff4757'
    )

    # Decisión HOY — la frase y severidad las decide generate_insights() más
    # abajo (necesita te_pi/days_since_quality, que aún no están calculados
    # en este punto); daily_decision() se retiró, ver MOTOR_DE_INSIGHTS.md.

    # CTL trend (vs 7 days ago)
    cutoff_7d = str(TODAY - datetime.timedelta(days=7))
    ctl_7d_ago = next((v['ctl'] for d, v in sorted(atl_ctl_data.items()) if d <= cutoff_7d), None)
    ctl_arrow = '→'; ctl_arrow_color = '#8b8fa8'; ctl_diff_7d = None
    if lab_ctl and ctl_7d_ago:
        ctl_diff_7d = lab_ctl - ctl_7d_ago
        if ctl_diff_7d > 3:   ctl_arrow, ctl_arrow_color = '↑', '#00d4aa'
        elif ctl_diff_7d < -3: ctl_arrow, ctl_arrow_color = '↓', '#ff4757'

    # AEI last 7d vs 30d
    aei_7d  = [x['aei'] for x in aei_data if x['date'] >= str(TODAY - datetime.timedelta(days=7))]
    aei_30d = [x['aei'] for x in aei_data if x['date'] >= str(TODAY - datetime.timedelta(days=30))]
    aei_avg7  = round(sum(aei_7d)/len(aei_7d), 3)   if aei_7d  else None
    aei_avg30 = round(sum(aei_30d)/len(aei_30d), 3) if aei_30d else None
    aei_arrow = '→'; aei_arrow_color = '#8b8fa8'; aei_diff_7v30 = None
    if aei_avg7 and aei_avg30:
        aei_diff_7v30 = aei_avg7 - aei_avg30
        if aei_diff_7v30 > 0.002:   aei_arrow, aei_arrow_color = '↑', '#00d4aa'
        elif aei_diff_7v30 < -0.002: aei_arrow, aei_arrow_color = '↓', '#ff4757'

    # Training status (last from training_history)
    last_th = training_history[-1] if training_history else {}
    th_status = last_th.get('status', '')
    _SC = {'PRODUCTIVE':'#00d4aa','MAINTAINING':'#4ecdc4','RECOVERY':'#ffd93d',
           'PEAKING':'#6c63ff','OVERREACHING':'#ff4757','DETRAINING':'#8b8fa8','UNPRODUCTIVE':'#ffa502'}
    th_color  = _SC.get(th_status, '#8b8fa8')
    th_es = {
        'PRODUCTIVE':'Productivo','MAINTAINING':'Mantenimiento','RECOVERY':'Recuperación',
        'PEAKING':'Pico de forma','OVERREACHING':'Sobrecarga','DETRAINING':'Desentrenamiento','UNPRODUCTIVE':'No productivo',
    }.get(th_status, th_status or 'Sin datos')

    # TE distribution percentages for display
    te_total = max(te_dist.get('total', 0), 1)
    te_base_pct    = round(te_dist.get('base', 0) / te_total * 100)
    te_tempo_pct   = round(te_dist.get('tempo', 0) / te_total * 100)
    te_quality_pct = round(te_dist.get('quality', 0) / te_total * 100)
    te_rec_pct     = round(te_dist.get('recovery', 0) / te_total * 100)
    te_pi          = te_dist.get('pi', 0)

    # TE diagnosis — "zona gris" es específicamente exceso de Z3/tempo, no
    # cualquier déficit de base. Si falta base pero es por exceso de CALIDAD
    # (no de tempo), el problema es otro: riesgo de sobrecarga, no zona gris.
    if te_quality_pct < 10:
        te_diagnosis = "⚠️ Sin trabajo de calidad — añade 1 sesión de intervalos/semana"
        te_diag_color = '#ffd93d'
    elif te_tempo_pct >= 20 and te_quality_pct < 20:
        te_diagnosis = "⚠️ Zona gris dominante — polariza el entrenamiento"
        te_diag_color = '#ffa502'
    elif te_base_pct < 50 and te_quality_pct >= 25:
        te_diagnosis = "⚠️ Mucha calidad, poca base — vigila la recuperación"
        te_diag_color = '#ffa502'
    elif te_base_pct < 60:
        te_diagnosis = "⚠️ Falta volumen de base respecto a calidad/tempo"
        te_diag_color = '#ffa502'
    else:
        te_diagnosis = "✓ Distribución equilibrada"
        te_diag_color = '#00d4aa'

    # Semáforo bars
    # Carga: ATL/CTL %
    sem_carga_pct = min(100, round(lab_atl / max(lab_ctl, 1) * 100)) if (lab_atl and lab_ctl) else 0
    sem_carga_color = acwr_color

    # Sueño últimos 7 días avg sleep score
    sleep_scores_7d = [compute_sleep_score(sleep_by_date, str(TODAY - datetime.timedelta(days=i))) for i in range(7)]
    sleep_scores_7d = [x for x in sleep_scores_7d if x is not None]
    sem_sleep_avg = round(sum(sleep_scores_7d)/len(sleep_scores_7d)) if sleep_scores_7d else 0
    sem_sleep_color = '#00d4aa' if sem_sleep_avg >= 70 else ('#ffd93d' if sem_sleep_avg >= 55 else '#ff4757')

    # Motor de insights — ver docs/MOTOR_DE_INSIGHTS.md. Un único insight
    # primario (la decisión de hoy) + hasta 2 secundarios, en vez de tarjetas
    # sueltas por señal.
    days_since_quality = days_since_last_quality_session(acts)
    insights = generate_insights(
        tsb=lab_tsb, acwr=lab_acwr, acwr_status=lab_acwr_status,
        sleep_today=sleep_score_y, sleep_scores_7d=sleep_scores_7d,
        ctl_diff_7d=ctl_diff_7d, aei_diff_7v30=aei_diff_7v30,
        te_base_pct=te_base_pct, te_tempo_pct=te_tempo_pct, te_quality_pct=te_quality_pct,
        pi=te_pi, days_since_quality=days_since_quality, vdot=p['vdot'],
    )
    _INSIGHT_COLOR = {'danger': '#ff4757', 'warning': '#ffa502', 'success': '#00d4aa', 'neutral': '#8b8fa8'}
    insight_primary_color = _INSIGHT_COLOR[insights['primary']['severity']]
    insight_secondary_html = ''.join(
        f'<div class="advice-card advice-info"><div class="advice-title">{sec["title"]}</div>'
        f'<div class="advice-text">{sec["detail"]}</div></div>'
        for sec in insights['secondary']
    )

    # Medias históricas de sueño para la página de Metodología (dinámico, no
    # hardcodeado — antes el texto decía "7.2h"/"41/100" fijos que se
    # desincronizaban en cuanto cambiaba la fórmula).
    all_sleep_dates = list(sleep_by_date.keys())
    all_sleep_scores = [s for s in (compute_sleep_score(sleep_by_date, d) for d in all_sleep_dates) if s is not None]
    hist_sleep_h = round(sum(v['total_h'] for v in sleep_by_date.values())/len(sleep_by_date), 1) if sleep_by_date else 0
    hist_sleep_score = round(sum(all_sleep_scores)/len(all_sleep_scores)) if all_sleep_scores else 0

    # Calidad: % sessions TE >= 3.0 in last 14 days
    cutoff_14 = str(TODAY - datetime.timedelta(days=14))
    acts14 = [a for a in acts if a['date'] >= cutoff_14]
    quality_sessions = sum(1 for a in acts14 if (a.get('te') or 0) >= 3.0)
    sem_quality_pct = round(quality_sessions / max(len(acts14), 1) * 100)
    sem_quality_color = '#00d4aa' if sem_quality_pct >= 30 else ('#ffd93d' if sem_quality_pct >= 15 else '#8b8fa8')

    # Status color (needed below for the existing code)
    STATUS_COLOR = {
        'PRODUCTIVE':'#00d4aa','MAINTAINING':'#4ecdc4','RECOVERY':'#ffd93d',
        'PEAKING':'#6c63ff','OVERREACHING':'#ff4757','DETRAINING':'#8b8fa8','UNPRODUCTIVE':'#ffa502',
    }

    # Status color
    STATUS_COLOR = {
        'PRODUCTIVE':'#00d4aa','MAINTAINING':'#4ecdc4','RECOVERY':'#ffd93d',
        'PEAKING':'#6c63ff','OVERREACHING':'#ff4757','DETRAINING':'#8b8fa8','UNPRODUCTIVE':'#ffa502',
    }
    STATUS_ES = {
        'PRODUCTIVE':'Productivo','MAINTAINING':'Mantenimiento','RECOVERY':'Recuperación',
        'PEAKING':'Pico de forma','OVERREACHING':'Sobrecarga','DETRAINING':'Desentrenamiento','UNPRODUCTIVE':'No productivo',
    }
    status_str   = current.get('status','')
    status_color = STATUS_COLOR.get(status_str,'#8b8fa8')
    status_es    = STATUS_ES.get(status_str, status_str)

    # KPI helpers
    load_now = current.get('load',0) or 0
    lmin = current.get('load_min') or 400
    lmax = current.get('load_max') or 700
    load_pct = min(100, round(load_now/lmax*100)) if lmax>0 else 0
    load_label = 'DENTRO' if lmin<=load_now<=lmax else ('BAJO' if load_now<lmin else 'ALTO')
    load_lbl_color = '#00d4aa' if load_label=='DENTRO' else ('#ffd93d' if load_label=='BAJO' else '#ff4757')

    # VO2 tendencia
    vo2_now  = p['current_vo2max']
    cut3m = str(TODAY-datetime.timedelta(days=90))
    cut6m = str(TODAY-datetime.timedelta(days=180))
    vo2_3m = [v['vo2max'] for v in vo2_hist if v['date']>=cut3m]
    vo2_prev= [v['vo2max'] for v in vo2_hist if cut6m<=v['date']<cut3m]
    vo2_avg3 = sum(vo2_3m)/len(vo2_3m) if vo2_3m else vo2_now
    vo2_avg_prev = sum(vo2_prev)/len(vo2_prev) if vo2_prev else vo2_avg3
    vo2_arrow = '↑' if vo2_avg3>vo2_avg_prev+0.3 else ('↓' if vo2_avg3<vo2_avg_prev-0.3 else '→')
    vo2_arrow_color = '#00d4aa' if vo2_arrow=='↑' else ('#ff4757' if vo2_arrow=='↓' else '#8b8fa8')

    # Sueño KPI
    sleep_val = s.get('avg_sleep')
    sleep_ok  = '✅ Recuperador' if (sleep_val and sleep_val>=7) else ('⚠️ Justo' if (sleep_val and sleep_val>=6) else '❌ Insuficiente')
    sleep_color = '#00d4aa' if (sleep_val and sleep_val>=7) else ('#ffd93d' if (sleep_val and sleep_val>=6) else '#ff4757')

    # Último entrenamiento
    last = s.get('last',{})
    sport_emoji = {'running':'🏃','trail_running':'⛰️','cycling':'🚴','indoor_cycling':'🚴',
                   'swimming':'🏊','lap_swimming':'🏊','strength_training':'💪','walking':'🚶','other':'🎯'}
    last_emoji  = sport_emoji.get(last.get('sport',''),'🎯')
    last_days   = days_ago(last.get('date',''))
    last_days_s = 'Hoy' if last_days==0 else ('Ayer' if last_days==1 else f'Hace {last_days} días')

    # Semana vs media
    week_km  = s.get('week_km',0)
    avg4     = s.get('avg4_km',0)
    wk_diff  = round(week_km-avg4,1)
    wk_arrow = '↑' if wk_diff>0 else '↓'
    wk_color = '#00d4aa' if wk_diff>=0 else '#ffd93d'

    # 30d vs mes anterior
    km30   = s.get('km30',0)
    km_p30 = s.get('km_p30',0)
    d30_diff  = round(km30-km_p30,1)
    d30_pct   = round((km30-km_p30)/km_p30*100) if km_p30>0 else 0
    d30_color = '#00d4aa' if d30_diff>=0 else '#ffd93d'

    # Objetivos
    def goal_html(key):
        g = GOALS[key]
        pr_key_map = {'5km':'Best 5km Run','10km':'Best 10km Run','hm':'Best Half Marathon','mar':'Best Full Marathon'}
        pr_name    = pr_key_map[key]
        pr_info    = p['pr_best'].get(pr_name)
        pr_s       = pr_info[0] if pr_info else None
        pred_entry = next((x for x in p['preds'] if x['key']==key),None)
        pred_s     = pred_entry['t_pred'] if pred_entry else None
        tgt        = g['target_s']
        gap_s      = (pr_s - tgt) if pr_s else None
        # % progreso: cuánto del gap se ha cerrado desde hace 2 años
        # Simple: si PR < target → conseguido; si no, muestra gap
        achieved   = pr_s and pr_s <= tgt
        pct_done   = min(100, round(tgt/pr_s*100)) if pr_s else 0
        bar_color  = '#00d4aa' if achieved else ('#6c63ff' if pct_done>=95 else '#ffd93d')
        gap_str    = f'-{fmt_time(abs(gap_s))}' if gap_s and gap_s>0 else ('✅ Conseguido' if achieved else '--')
        pr_str     = fmt_time(pr_s) if pr_s else '--'
        pred_str   = fmt_time(pred_s) if pred_s else '--'
        gap_color_g = '#00d4aa' if achieved else '#ffd93d'
        return (f'<div class="goal-card">'
                f'<div class="goal-title">🎯 {g["label"]}</div>'
                f'<div class="goal-row"><span>PR actual</span><strong>{pr_str}</strong></div>'
                f'<div class="goal-row"><span>Predicción VDOT</span><strong>{pred_str}</strong></div>'
                f'<div class="goal-row"><span>Gap al objetivo</span>'
                f'<strong style="color:{gap_color_g}">{gap_str}</strong></div>'
                f'<div class="goal-progress-bar">'
                f'<div style="width:{pct_done}%;background:{bar_color}"></div></div>'
                f'<div class="goal-pct">{pct_done}% hacia el objetivo</div>'
                f'</div>')

    # Predicciones tabla
    pred_rows = ''
    for pr in p['preds']:
        pr_s   = pr['pr_s']
        pred_s = pr['t_pred']
        goal_s = pr['goal_s']
        gap    = round((pred_s - pr_s)/60, 1) if (pred_s and pr_s) else None
        gap_str= (f'{gap:+.1f}min' if gap else '--')
        gap_color = '#ffd93d' if (gap and gap<0) else ('#00d4aa' if (gap and gap>0) else '#8b8fa8')
        vs_goal = ''
        if goal_s and pred_s:
            diff_g = pred_s - goal_s
            vs_goal = f'<span style="color:{"#00d4aa" if diff_g<0 else "#ff4757"}">{"✅" if diff_g<0 else "❌"} {fmt_time(abs(diff_g))}</span>'
        pred_rows += f'''<tr>
          <td>{pr["label"]}</td>
          <td><strong>{fmt_time(pred_s)}</strong></td>
          <td>{fmt_time(pr["t_vdot"])}</td>
          <td>{fmt_time(pr["t_riegel"])}</td>
          <td>{fmt_time(pr_s)} {f'<span class="pr-date">({pr["pr_date"][:7] if pr["pr_date"] else ""})</span>' if pr_s else ''}</td>
          <td style="color:{gap_color}">{gap_str}</td>
          <td>{vs_goal}</td>
        </tr>'''

    # JD Paces
    jd = p.get('jd_paces',{})
    jd_desc = {
        'E': ('Easy / Regenerativo','Z1-Z2, conversación fluida','80% del volumen total'),
        'M': ('Marathon pace','Z3, esfuerzo controlado','Rodajes largos tempos'),
        'T': ('Threshold / Umbral','Z4, comfortably hard','Series 4-8min o continuos 20-40min'),
        'I': ('Interval VO2Max','Z5, muy duro','Series 3-5min, pausa completa'),
        'R': ('Repetitions / Velocidad','Z5+, máximo','200-400m con recuperación total'),
    }
    jd_rows = ''
    for key in ['E','M','T','I','R']:
        pace_s = jd.get(key)
        name,feel,use = jd_desc[key]
        if key == 'R':
            r200 = jd.get('R_200m')
            r400 = jd.get('R_400m')
            def fmt_split(t):
                if not t: return '—'
                m = int(t) // 60; s = int(t) % 60
                return f'{m}:{s:02d}'
            extra = f'<br><span style="color:#8b8fa8;font-size:0.8em">200m: {fmt_split(r200)} · 400m: {fmt_split(r400)}</span>'
        else:
            extra = ''
        jd_rows += f'''<tr>
          <td><strong style="color:#6c63ff">{key}</strong></td>
          <td>{name}</td>
          <td><strong>{fmt_pace(pace_s)}</strong> /km{extra}</td>
          <td>{feel}</td>
          <td style="color:#8b8fa8">{use}</td>
        </tr>'''

    # Status table for methodology
    status_rows = ''
    STATUS_INFO = [
        ('PRODUCTIVE','#00d4aa','Productivo','La carga genera adaptación positiva. El cuerpo mejora.','Mantén estructura. Puedes añadir un estímulo de calidad.'),
        ('MAINTAINING','#4ecdc4','Mantenimiento','Entrenas regularmente pero sin progresión clara.','Considera aumentar volumen o añadir calidad gradualmente.'),
        ('RECOVERY','#ffd93d','Recuperación','El cuerpo asimila carga reciente. Estado transitorio.','Actividad suave. No añadas estímulos. Duerme bien.'),
        ('PEAKING','#6c63ff','Pico de forma','Máximo estado de forma. Difícil de mantener >2 semanas.','Compite. Volumen bajo, sesiones cortas de calidad.'),
        ('OVERREACHING','#ff4757','Sobrecarga','Carga excede capacidad de recuperación. Riesgo lesión.','Reduce volumen 20-30%. Prioriza descanso y nutrición.'),
        ('DETRAINING','#8b8fa8','Desentrenamiento','Carga insuficiente. Pérdida gradual de adaptaciones.','Vuelve progresivamente. 3-4 sesiones suaves/semana.'),
        ('UNPRODUCTIVE','#ffa502','No productivo','Carga presente pero sin generar mejora.','Varía estímulos. Revisa descanso, nutrición e hidratación.'),
    ]
    for code,color,name,what,action in STATUS_INFO:
        active = '⭐' if code==status_str else ''
        status_rows += f'''<tr>
          <td><span class="status-chip" style="background:{color}20;color:{color};border:1px solid {color}">{name}</span> {active}</td>
          <td>{what}</td>
          <td>{action}</td>
        </tr>'''

    html = f'''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Límite Personal — Rober</title>
<link rel="manifest" href="manifest.json">
<meta name="theme-color" content="#6c63ff">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="LímiteP">
<link rel="apple-touch-icon" href="icon-192.png">
<script>if("serviceWorker" in navigator)navigator.serviceWorker.register("/sw.js");</script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/chartjs-adapter-date-fns@3.0.0/dist/chartjs-adapter-date-fns.bundle.min.js"></script>
<style>
*{{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0f1117;color:#e0e0e0;display:flex;height:100vh;overflow:hidden}}

/* ── SIDEBAR (desktop) ── */
#sidebar{{width:220px;min-width:220px;background:#12141f;border-right:1px solid #2a2d3e;display:flex;flex-direction:column;transition:width .25s;overflow:hidden;position:relative;z-index:10}}
#sidebar.collapsed{{width:52px;min-width:52px}}
.sb-logo{{padding:20px 16px 12px;border-bottom:1px solid #2a2d3e;white-space:nowrap}}
.sb-logo .logo-title{{font-size:1.1rem;font-weight:700;color:#fff;letter-spacing:-.3px}}
.sb-logo .logo-sub{{font-size:.72rem;color:#6c63ff;margin-top:2px}}
#sidebar.collapsed .logo-title,#sidebar.collapsed .logo-sub{{display:none}}
.sb-nav{{flex:1;padding:12px 0;overflow-y:auto}}
.sb-item{{display:flex;align-items:center;gap:12px;padding:11px 16px;cursor:pointer;border-radius:6px;margin:2px 8px;transition:background .15s;white-space:nowrap;color:#8b8fa8;font-size:.88rem}}
.sb-item:hover{{background:#1e2130;color:#e0e0e0}}
.sb-item.active{{background:#6c63ff20;color:#6c63ff;font-weight:600}}
.sb-item .sb-icon{{font-size:1.1rem;min-width:20px;text-align:center}}
#sidebar.collapsed .sb-label{{display:none}}
.sb-toggle{{padding:12px 16px;border-top:1px solid #2a2d3e;cursor:pointer;color:#8b8fa8;font-size:.8rem;display:flex;align-items:center;gap:8px;white-space:nowrap}}
.sb-toggle:hover{{color:#e0e0e0}}
#sidebar.collapsed .sb-toggle-label{{display:none}}

/* ── MAIN ── */
#main{{flex:1;overflow-y:auto;padding:28px 32px}}
.section{{display:none}}.section.active{{display:block}}
h1.page-title{{font-size:1.5rem;font-weight:700;margin-bottom:6px}}
.page-sub{{color:#8b8fa8;font-size:.88rem;margin-bottom:24px}}

/* ── KPI GRID ── */
.kpi-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:20px}}
.kpi-card{{background:#1a1d2e;border-radius:12px;padding:18px 20px;border:1px solid #2a2d3e}}
.kpi-label{{font-size:.72rem;color:#8b8fa8;text-transform:uppercase;letter-spacing:.8px;margin-bottom:8px}}
.kpi-value{{font-size:1.8rem;font-weight:700;line-height:1}}
.kpi-sub{{font-size:.78rem;color:#8b8fa8;margin-top:6px}}
.kpi-badge{{display:inline-block;padding:3px 10px;border-radius:20px;font-size:.75rem;font-weight:700;margin-top:6px}}

/* ── CARDS ── */
.card{{background:#1a1d2e;border-radius:12px;padding:20px 24px;border:1px solid #2a2d3e;margin-bottom:16px}}
.card h3{{font-size:.95rem;font-weight:700;color:#e0e0e0;margin-bottom:16px;display:flex;align-items:center;gap:8px}}
.grid-2{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
.grid-3{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}}
.mini-stat{{text-align:center;padding:14px}}
.mini-stat .val{{font-size:1.5rem;font-weight:700}}
.mini-stat .lbl{{font-size:.72rem;color:#8b8fa8;margin-top:4px}}

/* ── GOALS ── */
.goal-card{{background:#12141f;border:1px solid #2a2d3e;border-radius:10px;padding:16px}}
.goal-title{{font-weight:700;margin-bottom:12px;font-size:.9rem}}
.goal-row{{display:flex;justify-content:space-between;font-size:.82rem;color:#8b8fa8;margin-bottom:6px}}
.goal-progress-bar{{background:#2a2d3e;border-radius:4px;height:6px;margin:10px 0 4px;overflow:hidden}}
.goal-progress-bar div{{height:100%;border-radius:4px;transition:width .5s}}
.goal-pct{{font-size:.72rem;color:#8b8fa8;text-align:right}}

/* ── ADVICE ── */
.advice-card{{border-radius:10px;padding:14px 18px;margin-bottom:12px;border-left:4px solid}}
.advice-success{{background:#00d4aa15;border-color:#00d4aa}}
.advice-warning{{background:#ffd93d15;border-color:#ffd93d}}
.advice-danger{{background:#ff475715;border-color:#ff4757}}
.advice-info{{background:#6c63ff15;border-color:#6c63ff}}
.advice-purple{{background:#6c63ff15;border-color:#6c63ff}}
.advice-secondary{{background:#8b8fa815;border-color:#8b8fa8}}
.advice-title{{font-weight:700;font-size:.9rem;margin-bottom:6px}}
.advice-text{{font-size:.83rem;color:#c0c0c8;line-height:1.5}}

/* ── TABLES ── */
.table-scroll{{overflow-x:auto;-webkit-overflow-scrolling:touch}}
table{{width:100%;border-collapse:collapse;font-size:.84rem}}
th{{text-align:left;padding:10px 12px;color:#8b8fa8;font-size:.72rem;text-transform:uppercase;letter-spacing:.6px;border-bottom:1px solid #2a2d3e;white-space:nowrap}}
td{{padding:9px 12px;border-bottom:1px solid #1e2130;white-space:nowrap}}
tr:hover td{{background:#1e2130}}
.pr-date{{color:#8b8fa8;font-size:.72rem;font-weight:400}}
.status-chip{{padding:3px 10px;border-radius:20px;font-size:.75rem;font-weight:700}}

/* ── CHARTS ── */
.chart-wrap{{position:relative;height:220px}}
.chart-wrap-lg{{position:relative;height:300px}}
.chart-wrap-sm{{position:relative;height:160px}}

/* ── METHODOLOGY ── */
.method-section{{margin-bottom:28px}}
.method-section h3{{font-size:1rem;font-weight:700;color:#6c63ff;margin-bottom:10px;padding-bottom:8px;border-bottom:1px solid #2a2d3e}}
.method-section p{{font-size:.85rem;color:#c0c0c8;line-height:1.7;margin-bottom:8px}}
.formula-box{{background:#0f1117;border:1px solid #2a2d3e;border-radius:8px;padding:12px 16px;font-family:monospace;font-size:.82rem;color:#6c63ff;margin:10px 0;overflow-x:auto}}
.benchmark-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px}}
.benchmark-item{{background:#12141f;border-radius:8px;padding:10px;text-align:center}}
.benchmark-item .bval{{font-size:1rem;font-weight:700;color:#6c63ff}}
.benchmark-item .blbl{{font-size:.72rem;color:#8b8fa8;margin-top:3px}}

/* ── SYNC BUTTON ── */
#sync-btn{{
  position:fixed;top:14px;right:16px;z-index:200;
  background:#6c63ff;color:#fff;border:none;border-radius:24px;
  padding:8px 16px;font-size:.82rem;font-weight:600;cursor:pointer;
  display:flex;align-items:center;gap:6px;box-shadow:0 2px 12px #6c63ff44;
  transition:background .2s,transform .1s;
}}
#sync-btn:hover{{background:#5a52e0}}
#sync-btn:active{{transform:scale(.96)}}
#sync-btn.syncing{{background:#2a2d3e;cursor:default}}
#sync-btn .spin{{display:inline-block;animation:spin 1s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
#sync-toast{{
  position:fixed;bottom:80px;left:50%;transform:translateX(-50%);
  background:#1a1d2e;border:1px solid #2a2d3e;border-radius:10px;
  padding:10px 20px;font-size:.82rem;color:#e0e0e0;z-index:300;
  opacity:0;transition:opacity .3s;pointer-events:none;white-space:nowrap;
}}
#sync-toast.show{{opacity:1}}

/* ── BOTTOM NAV (mobile only) ── */
#bottom-nav{{display:none}}

/* ════════════════════════════════════
   MOBILE  ≤ 768px
════════════════════════════════════ */
@media(max-width:768px){{
  html,body{{overflow-x:hidden;max-width:100vw}}
  #main{{overflow-x:hidden}}
  /* Ocultar sidebar, mostrar bottom nav */
  #sidebar{{display:none}}
  #bottom-nav{{
    display:flex;position:fixed;bottom:0;left:0;right:0;z-index:100;
    background:#12141f;border-top:1px solid #2a2d3e;
    padding:6px 0 max(6px,env(safe-area-inset-bottom));
  }}
  .bn-item{{
    flex:1;display:flex;flex-direction:column;align-items:center;
    gap:3px;padding:4px 2px;cursor:pointer;color:#8b8fa8;
    font-size:.62rem;font-weight:500;-webkit-tap-highlight-color:transparent;
    transition:color .15s;
  }}
  .bn-item.active{{color:#6c63ff}}
  .bn-item .bn-icon{{font-size:1.6rem;line-height:1}}
  .bn-item .bn-label{{font-size:.72rem;letter-spacing:.2px;font-weight:600}}

  /* Main ocupa pantalla completa, padding-bottom para nav */
  body{{display:block;height:100vh;overflow:hidden}}
  #main{{
    height:100vh;overflow-y:auto;padding:16px 14px 80px;
    -webkit-overflow-scrolling:touch;
  }}

  /* Tipografía mobile */
  h1.page-title{{font-size:1.4rem;margin-bottom:6px;font-weight:800}}
  .page-sub{{font-size:.75rem;margin-bottom:16px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}

  /* KPIs: 2 columnas */
  .kpi-grid{{grid-template-columns:repeat(2,1fr);gap:10px;margin-bottom:14px}}
  .kpi-card{{padding:14px;border-radius:10px}}
  .kpi-value{{font-size:1.5rem}}
  .kpi-label{{font-size:.65rem}}
  .kpi-sub{{font-size:.70rem}}

  /* Grids → 1 columna */
  .grid-2{{grid-template-columns:1fr}}
  .grid-3{{grid-template-columns:1fr}}

  /* Cards */
  .card{{padding:14px;border-radius:10px}}
  .card h3{{font-size:.85rem;margin-bottom:12px}}

  /* Mini stats 2 col */
  .card > div[style*="grid-template-columns: 1fr 1fr"]{{
    grid-template-columns:1fr 1fr !important
  }}
  .mini-stat .val{{font-size:1.25rem}}
  .mini-stat .lbl{{font-size:.65rem}}

  /* Objetivo cards → vertical */
  .goal-card{{padding:12px}}
  .goal-title{{font-size:.82rem}}
  .goal-row{{font-size:.75rem}}

  /* Gráficos más cortos */
  .chart-wrap{{height:180px}}
  .chart-wrap-lg{{height:220px}}
  .chart-wrap-sm{{height:140px}}

  /* Advice */
  .advice-card{{padding:11px 14px}}
  .advice-title{{font-size:.85rem}}
  .advice-text{{font-size:.78rem}}

  /* Tabla con scroll horizontal */
  .table-scroll{{margin:0 -14px;padding:0 14px}}
  table{{font-size:.78rem;min-width:520px}}
  th,td{{padding:7px 10px}}

  /* Metodología */
  .benchmark-grid{{grid-template-columns:repeat(2,1fr)}}
  .method-section p{{font-size:.8rem}}
  .formula-box{{font-size:.75rem}}
  div[style*="repeat(4,1fr)"]{{grid-template-columns:repeat(2,1fr)!important}}
  div[style*="repeat(4, 1fr)"]{{grid-template-columns:repeat(2,1fr)!important}}
}}

/* Tablet 769-1100 */
@media(min-width:769px) and (max-width:1100px){{
  .kpi-grid{{grid-template-columns:repeat(2,1fr)}}
  .grid-2{{grid-template-columns:1fr}}
  #main{{padding:20px 24px}}
}}
</style>
</head>
<body>

<!-- SIDEBAR -->
<div id="sidebar">
  <div class="sb-logo">
    <div class="logo-title">⚡ Límite Personal</div>
    <div class="logo-sub">Análisis de rendimiento · Rober</div>
  </div>
  <nav class="sb-nav">
    <div class="sb-item active" onclick="showSection('hoy',this)">
      <span class="sb-icon">⚡</span><span class="sb-label">Hoy</span>
    </div>
    <div class="sb-item" onclick="showSection('carga',this)">
      <span class="sb-icon">📊</span><span class="sb-label">Carga & Recuperación</span>
    </div>
    <div class="sb-item" onclick="showSection('predicciones',this)">
      <span class="sb-icon">🔮</span><span class="sb-label">Predicciones</span>
    </div>
    <div class="sb-item" onclick="showSection('evolucion',this)">
      <span class="sb-icon">📈</span><span class="sb-label">Evolución Fisiológica</span>
    </div>
    <div class="sb-item" onclick="showSection('historial',this)">
      <span class="sb-icon">📅</span><span class="sb-label">Historial Volumen</span>
    </div>
    <div class="sb-item" onclick="showSection('metodologia',this)">
      <span class="sb-icon">📚</span><span class="sb-label">Metodología</span>
    </div>
  </nav>
  <div class="sb-toggle" onclick="toggleSidebar()">
    <span id="toggleIcon">◀</span>
    <span class="sb-toggle-label">Colapsar</span>
  </div>
</div>

<!-- SYNC BUTTON -->
<button id="sync-btn" onclick="triggerSync()">
  <span id="sync-icon">🔄</span> Sincronizar
</button>
<div id="sync-toast"></div>

<!-- BOTTOM NAV (móvil) -->
<nav id="bottom-nav">
  <div class="bn-item active" onclick="showSection('hoy',this)">
    <span class="bn-icon">⚡</span><span class="bn-label">Hoy</span>
  </div>
  <div class="bn-item" onclick="showSection('carga',this)">
    <span class="bn-icon">📊</span><span class="bn-label">Carga</span>
  </div>
  <div class="bn-item" onclick="showSection('predicciones',this)">
    <span class="bn-icon">🔮</span><span class="bn-label">Pred.</span>
  </div>
  <div class="bn-item" onclick="showSection('evolucion',this)">
    <span class="bn-icon">📈</span><span class="bn-label">Evolución</span>
  </div>
  <div class="bn-item" onclick="showSection('historial',this)">
    <span class="bn-icon">📅</span><span class="bn-label">Historial</span>
  </div>
  <div class="bn-item" onclick="showSection('metodologia',this)">
    <span class="bn-icon">📚</span><span class="bn-label">Método</span>
  </div>
</nav>

<!-- MAIN -->
<div id="main">

<!-- ═══ TAB 0: LABORATORIO ═══ -->
<div id="sec-hoy" class="section active">
  <h1 class="page-title">⚡ Hoy</h1>
  <p class="page-sub">{TODAY_STR} · {s.get("total_count",0):,} actividades registradas · {s.get("first_date","")} → {s.get("last_date","")}</p>

  {"<div class='advice-card advice-warning' style='margin-bottom:16px'><div class='advice-title'>ℹ️ Datos ATL/CTL: última sincronización " + lab_data_date + " (" + str(lab_data_days_ago) + " días)</div><div class='advice-text'>Los indicadores TSB y ACWR muestran tu estado en esa fecha. Esto es normal: los datos de carga profunda (ATL/CTL) vienen del exportado de Garmin Connect, no de la sincronización automática diaria. <strong>Para actualizar:</strong> ejecuta <code>python3 sync_garmin.py</code> desde Terminal — el script conecta con Garmin Connect y descarga los datos más recientes.</div></div>" if lab_data_stale else ""}

  <!-- INSIGHT PRIMARIO — la decisión de hoy, un único mensaje combinado -->
  <div class="advice-card advice-{'success' if insights['primary']['severity']=='success' else ('danger' if insights['primary']['severity']=='danger' else ('warning' if insights['primary']['severity']=='warning' else 'secondary'))}" style="margin-bottom:12px">
    <div class="advice-title" style="font-size:1.05rem">{insights["primary"]["title"]}</div>
    <div class="advice-text">{insights["primary"]["why"]}</div>
  </div>
  {insight_secondary_html}

  <!-- FILA 1: TSB / ACWR / Sleep anoche -->
  <div class="kpi-grid" style="margin-top:16px">
    <div class="kpi-card">
      <div class="kpi-label">TSB HOY (CTL − ATL)</div>
      <div class="kpi-value" style="color:{tsb_color}">{f"{lab_tsb:+.0f}" if lab_tsb is not None else "--"}</div>
      <div style="margin-top:6px">
        <span class="kpi-badge" style="background:{tsb_color}25;color:{tsb_color};border:1px solid {tsb_color}">{tsb_label}</span>
      </div>
      <div class="kpi-sub">CTL {f"{lab_ctl:.0f}" if lab_ctl else "--"} · ATL {f"{lab_atl:.0f}" if lab_atl else "--"}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">ACWR (Ratio carga aguda/crónica)</div>
      <div class="kpi-value" style="color:{acwr_color}">{f"{lab_acwr:.2f}" if lab_acwr is not None else "--"}</div>
      <div style="margin-top:6px">
        <span class="kpi-badge" style="background:{acwr_color}25;color:{acwr_color};border:1px solid {acwr_color}">{lab_acwr_status or "Sin datos"}</span>
      </div>
      <div class="kpi-sub">{'⚠️ Dato de hace ' + str(lab_data_days_ago) + 'd' if lab_data_stale else 'Datos Garmin · ' + (lab_data_date or '--')}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Sleep Anoche</div>
      <div class="kpi-value" style="color:{sleep_score_color}">{f"{sleep_score_y:.0f}" if sleep_score_y is not None else "--"}<span style="font-size:1rem;font-weight:400">/100</span></div>
      <div style="margin-top:6px">
        <span class="kpi-badge" style="background:{sleep_score_color}25;color:{sleep_score_color};border:1px solid {sleep_score_color}">{sleep_action_y}</span>
      </div>
      <div class="kpi-sub">{yesterday_str}</div>
    </div>
  </div>

  <!-- FILA 2: VO2Max / CTL / AEI / Estado Garmin -->
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">VO₂Max</div>
      <div class="kpi-value" style="color:#6c63ff">{vo2_now:.0f} <span style="font-size:1.2rem;color:{vo2_arrow_color}">{vo2_arrow}</span></div>
      <div class="kpi-sub">ml·kg⁻¹·min⁻¹ · {("Mejorando" if vo2_arrow=="↑" else "Bajando" if vo2_arrow=="↓" else "Estable")} vs hace 3 meses</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">CTL (Fitness)</div>
      <div class="kpi-value">{f"{lab_ctl:.0f}" if lab_ctl else "--"} <span style="font-size:1.2rem;color:{ctl_arrow_color}">{ctl_arrow}</span></div>
      <div class="kpi-sub">Carga crónica · tendencia 7d</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">AEI (Eficiencia aeróbica)</div>
      <div class="kpi-value">{f"{aei_avg7:.3f}" if aei_avg7 else "--"} <span style="font-size:1.2rem;color:{aei_arrow_color}">{aei_arrow}</span></div>
      <div class="kpi-sub">Últ. 7d · media 30d: {f"{aei_avg30:.3f}" if aei_avg30 else "--"}</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Estado Garmin</div>
      <div style="margin:6px 0">
        <span class="kpi-badge" style="background:{status_color}25;color:{status_color};border:1px solid {status_color}">{status_es or "Sin datos"}</span>
      </div>
      <div class="kpi-sub">Carga {load_now:.0f} · Banda {lmin:.0f}–{lmax:.0f}</div>
    </div>
  </div>

  <!-- OBJETIVOS — el patrón más accionable de la app, primero -->
  <div class="card" style="margin-bottom:16px">
    <h3>🎯 Objetivos temporada 2026</h3>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px">
      {goal_html("5km")}
      {goal_html("10km")}
      {goal_html("hm")}
      {goal_html("mar")}
    </div>
  </div>

  <!-- FILA 3: última sesión / semana / 30 días / sueño 7d -->
  <div class="kpi-grid">
    <div class="kpi-card">
      <div class="kpi-label">Último entrenamiento</div>
      <div style="font-size:1.5rem">{last_emoji}</div>
      <div style="font-size:.9rem;font-weight:700;margin:4px 0">{last.get("sport","").replace("_"," ").title()}</div>
      <div class="kpi-sub">{last.get("dist_km",0):.1f} km · {fmt_time(last.get("elapsed_s"))} · {last_days_s}</div>
      {f'<div class="kpi-sub">{s.get("last_pace","")}/km</div>' if s.get("last_pace") else ''}
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Esta semana</div>
      <div class="kpi-value">{week_km} <span style="font-size:.9rem;font-weight:400">km</span></div>
      <div class="kpi-sub">{s.get("week_acts",0)} sesiones · {s.get("week_hrs",0):.1f}h</div>
      <div class="kpi-sub" style="color:{wk_color}">{wk_arrow} {abs(wk_diff):.1f} km vs media 4 sem ({avg4:.1f} km)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Últimos 30 días</div>
      <div class="kpi-value">{km30} <span style="font-size:.9rem;font-weight:400">km</span></div>
      <div class="kpi-sub">{s.get("sessions30",0)} sesiones · {s.get("hrs30",0):.1f}h</div>
      <div class="kpi-sub" style="color:{d30_color}">{("+" if d30_pct>=0 else "")}{d30_pct}% vs mes anterior ({km_p30:.0f} km)</div>
    </div>
    <div class="kpi-card">
      <div class="kpi-label">Sueño (7 días)</div>
      <div class="kpi-value">{f"{sleep_val:.1f}" if sleep_val else "--"} <span style="font-size:.9rem;font-weight:400">h</span></div>
      <div class="kpi-sub">Profundo {s.get("avg_deep","--")}h · REM {s.get("avg_rem","--")}h</div>
      <div class="kpi-sub"><span style="color:{sleep_color}">{sleep_ok}</span></div>
    </div>
  </div>

  <!-- DISTRIBUCIÓN DEL ESTÍMULO -->
  <div class="card" style="margin-bottom:16px">
    <h3>📊 Distribución del Estímulo (28 días)</h3>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px">
      <div class="mini-stat">
        <div class="val" style="color:#4ecdc4">{te_base_pct}%</div>
        <div class="lbl">Base (Z1-Z2)</div>
      </div>
      <div class="mini-stat">
        <div class="val" style="color:#ffd93d">{te_tempo_pct}%</div>
        <div class="lbl">Tempo</div>
      </div>
      <div class="mini-stat">
        <div class="val" style="color:#ff6b6b">{te_quality_pct}%</div>
        <div class="lbl">Calidad</div>
      </div>
      <div class="mini-stat">
        <div class="val" style="color:#a29bfe">{te_rec_pct}%</div>
        <div class="lbl">Recuperación</div>
      </div>
    </div>
    <div style="padding:10px 14px;border-radius:8px;background:#12141f;border-left:3px solid {te_diag_color};margin-bottom:12px">
      <span style="color:{te_diag_color};font-size:.85rem;font-weight:600">{te_diagnosis}</span>
    </div>
    <div style="font-size:.82rem;color:#8b8fa8">
      Índice de Polarización: <strong style="color:#e0e0e0">{te_pi:.2f}</strong>
      <span style="margin-left:8px">{("✓ Bien polarizado" if te_pi >= 2.0 else "⚠️ Aumenta el contraste base/calidad")}</span>
    </div>
  </div>

  <!-- VOLUMEN Y VDOT -->
  <div class="grid-2" style="margin-bottom:20px">
    <div class="card">
      <h3>📦 Métricas de volumen</h3>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
        <div class="mini-stat">
          <div class="val">{s.get("total_count",0):,}</div>
          <div class="lbl">Sesiones totales históricas</div>
        </div>
        <div class="mini-stat">
          <div class="val">{s.get("km_ytd",0):.0f}</div>
          <div class="lbl">km en {TODAY.year} (vs {s.get("km_last_ytd",0):.0f} km mismo período {TODAY.year-1})</div>
        </div>
        <div class="mini-stat">
          <div class="val">{s.get("km_this_m",0):.0f}</div>
          <div class="lbl">km este mes (vs {s.get("km_last_m",0):.0f} mes ant. · {s.get("km_same_m_ly",0):.0f} año ant.)</div>
        </div>
        <div class="mini-stat">
          <div class="val" style="color:#6c63ff">{s.get("streak",0)}</div>
          <div class="lbl">Racha actual (días) · Récord: {s.get("max_streak",0)} días</div>
        </div>
      </div>
    </div>
    <div class="card">
      <h3>🏷️ Estado y predicción</h3>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
        <div class="mini-stat">
          <div class="val" style="color:#6c63ff">{p["vdot"]:.1f}</div>
          <div class="lbl">VDOT actual · desde {p["vdot_label"]}</div>
        </div>
        <div class="mini-stat">
          <div class="val">{load_now:.0f}</div>
          <div class="lbl"><span style="color:{load_lbl_color};font-weight:700">{load_label}</span> · Óptimo {lmin:.0f}–{lmax:.0f}</div>
        </div>
        <div class="mini-stat" style="grid-column:1/-1">
          <span class="kpi-badge" style="background:{th_color}25;color:{th_color};border:1px solid {th_color}">{th_es}</span>
          <div class="lbl" style="margin-top:4px">Training Status · {last_th.get("date","") or "Sin datos"}</div>
        </div>
      </div>
    </div>
  </div>

  <!-- SEMÁFORO DE ENTRENAMIENTO -->
  <div class="card">
    <h3>🚦 Semáforo de Entrenamiento</h3>
    <div style="display:flex;flex-direction:column;gap:14px">
      <div>
        <div style="display:flex;justify-content:space-between;font-size:.8rem;color:#8b8fa8;margin-bottom:5px">
          <span>Carga (ATL/CTL)</span>
          <span style="color:{sem_carga_color};font-weight:700">{sem_carga_pct}%</span>
        </div>
        <div style="background:#2a2d3e;border-radius:4px;height:8px;overflow:hidden">
          <div style="width:{min(sem_carga_pct,100)}%;background:{sem_carga_color};height:100%;border-radius:4px;transition:width .5s"></div>
        </div>
      </div>
      <div>
        <div style="display:flex;justify-content:space-between;font-size:.8rem;color:#8b8fa8;margin-bottom:5px">
          <span>Sueño (media 7 días)</span>
          <span style="color:{sem_sleep_color};font-weight:700">{sem_sleep_avg}/100</span>
        </div>
        <div style="background:#2a2d3e;border-radius:4px;height:8px;overflow:hidden">
          <div style="width:{sem_sleep_avg}%;background:{sem_sleep_color};height:100%;border-radius:4px;transition:width .5s"></div>
        </div>
      </div>
      <div>
        <div style="display:flex;justify-content:space-between;font-size:.8rem;color:#8b8fa8;margin-bottom:5px">
          <span>Calidad (% sesiones TE≥3.0, 14 días)</span>
          <span style="color:{sem_quality_color};font-weight:700">{sem_quality_pct}%</span>
        </div>
        <div style="background:#2a2d3e;border-radius:4px;height:8px;overflow:hidden">
          <div style="width:{sem_quality_pct}%;background:{sem_quality_color};height:100%;border-radius:4px;transition:width .5s"></div>
        </div>
      </div>
    </div>
  </div>
</div>

<!-- ═══ TAB 2: CARGA ═══ -->
<div id="sec-carga" class="section">
  <h1 class="page-title">Carga & Recuperación</h1>
  <p class="page-sub">Garmin Training Load · Estado de entrenamiento · Eficiencia aeróbica</p>

  <!-- CTL/ATL Historial real Garmin -->
  <div class="card">
    <h3>📈 CTL / ATL — Historial Real Garmin (180 días)</h3>
    <div class="chart-wrap-lg"><canvas id="atlCtlChart"></canvas></div>
    <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:14px">
      <div class="mini-stat">
        <div class="val" style="color:#6c63ff">{f"{lab_ctl:.0f}" if lab_ctl else "--"}</div>
        <div class="lbl">CTL (Fitness)</div>
      </div>
      <div class="mini-stat">
        <div class="val" style="color:#ff6b6b">{f"{lab_atl:.0f}" if lab_atl else "--"}</div>
        <div class="lbl">ATL (Fatiga)</div>
      </div>
      <div class="mini-stat">
        <div class="val" style="color:{tsb_color}">{f"{lab_tsb:+.0f}" if lab_tsb is not None else "--"}</div>
        <div class="lbl">TSB (Forma)</div>
      </div>
      <div class="mini-stat">
        <div class="val">
          <span class="kpi-badge" style="background:{acwr_color}25;color:{acwr_color};border:1px solid {acwr_color};font-size:.8rem">{f"ACWR {lab_acwr:.2f}" if lab_acwr else "--"}</span>
        </div>
        <div class="lbl">Estado ACWR</div>
      </div>
    </div>
  </div>

  <div class="card">
    <h3>📊 Carga semanal vs banda óptima (2 años)</h3>
    <div class="chart-wrap-lg"><canvas id="loadChart"></canvas></div>
  </div>
  <div class="grid-2">
    <div class="card">
      <h3>🏷️ Distribución de estados por año</h3>
      <div class="chart-wrap"><canvas id="statusChart"></canvas></div>
    </div>
    <div class="card">
      <h3>💨 Eficiencia aeróbica Z2 (speed/HR)</h3>
      <div class="chart-wrap"><canvas id="aeroChart"></canvas></div>
    </div>
  </div>
  <div class="card">
    <h3>💤 Sueño promedio mensual</h3>
    <div class="chart-wrap"><canvas id="sleepChart"></canvas></div>
  </div>
</div>

<!-- ═══ TAB 3: PREDICCIONES ═══ -->
<div id="sec-predicciones" class="section">
  <h1 class="page-title">Predicciones de carrera</h1>
  <p class="page-sub">VDOT {p["vdot"]:.1f} · Combinado 60% Jack Daniels + 40% Riegel · Datos desde PRs registrados</p>

  <div class="card">
    <h3>🏁 Tabla de tiempos predichos</h3>
    <div class="table-scroll"><table>
      <thead><tr>
        <th>Distancia</th><th>Pred. Principal</th><th>VDOT puro</th><th>Riegel</th>
        <th>PR actual</th><th>Gap PR→Pred</th><th>vs Objetivo</th>
      </tr></thead>
      <tbody>{pred_rows}</tbody>
    </table></div>
    <p style="font-size:.75rem;color:#8b8fa8;margin-top:12px">⚠️ Predicción = 60% VDOT (Jack Daniels 1979) + 40% Riegel (1977). Válida para condiciones óptimas de carrera.</p>
  </div>

  <div class="grid-2">
    <div class="card">
      <h3>📈 Evolución VDOT desde PRs históricos</h3>
      <div class="chart-wrap-lg"><canvas id="vdotHistChart"></canvas></div>
    </div>
    <div class="card">
      <h3>🏃 Ritmos de entrenamiento Jack Daniels</h3>
      <p style="font-size:.78rem;color:#8b8fa8;margin-bottom:12px">Basados en VDOT {p["vdot"]:.1f}</p>
      <div class="table-scroll"><table>
        <thead><tr><th>Tipo</th><th>Nombre</th><th>Ritmo</th><th>Sensación</th><th>Uso</th></tr></thead>
        <tbody>{jd_rows}</tbody>
      </table></div>
    </div>
  </div>
</div>

<!-- ═══ TAB 4: EVOLUCIÓN ═══ -->
<div id="sec-evolucion" class="section">
  <h1 class="page-title">Evolución Fisiológica</h1>
  <p class="page-sub">VO₂Max, ritmos, frecuencia cardíaca — tendencias desde {s.get("first_date","2015")}</p>

  <div class="card">
    <h3>🫁 VO₂Max estimado Garmin (2018–2026)</h3>
    <div class="chart-wrap-lg"><canvas id="vo2Chart"></canvas></div>
  </div>
  <div class="grid-2">
    <div class="card">
      <h3>⚡ Evolución de ritmo por año (running >3km)</h3>
      <div class="chart-wrap-lg"><canvas id="paceChart"></canvas></div>
    </div>
    <div class="card">
      <h3>❤️ FC media por año (carreras >3km)</h3>
      <div class="chart-wrap-lg"><canvas id="hrChart"></canvas></div>
    </div>
  </div>
</div>

<!-- ═══ TAB 5: HISTORIAL ═══ -->
<div id="sec-historial" class="section">
  <h1 class="page-title">Historial de Volumen</h1>
  <p class="page-sub">km corriendo por mes · 2015–2026 · {s.get("total_count",0):,} actividades totales</p>

  <div class="card">
    <h3>📅 KM mensuales — Running (2015–2026)</h3>
    <div class="chart-wrap-lg"><canvas id="monthlyChart"></canvas></div>
  </div>
  <div class="grid-2">
    <div class="card">
      <h3>🥧 Distribución por deporte (km totales)</h3>
      <div class="chart-wrap"><canvas id="sportChart"></canvas></div>
    </div>
    <div class="card">
      <h3>📋 Resumen anual</h3>
      <div class="table-scroll"><table>
        <thead><tr><th>Año</th><th>KM running</th><th>Sesiones</th><th>Horas totales</th></tr></thead>
        <tbody>{''.join(f"<tr><td>{y['year']}</td><td><strong>{y['km']:.0f}</strong></td><td>{y['sessions']}</td><td>{y['hrs']:.0f}h</td></tr>" for y in s.get('yearly',[]))}</tbody>
      </table></div>
    </div>
  </div>
</div>

<!-- ═══ TAB 6: METODOLOGÍA ═══ -->
<div id="sec-metodologia" class="section">
  <h1 class="page-title">Metodología & Explicación</h1>
  <p class="page-sub">Cómo funcionan los 8 KPIs del Laboratorio · Con ejemplos de tu historial real</p>

  <!-- ÍNDICE RÁPIDO -->
  <div class="card" style="margin-bottom:16px">
    <h3>🗺️ Los 8 KPIs y su propósito</h3>
    <div class="table-scroll"><table>
      <thead><tr><th>#</th><th>KPI</th><th>Responde a</th><th>Cuándo mirarlo</th></tr></thead>
      <tbody>
        <tr><td style="color:#6c63ff;font-weight:700">1</td><td><strong>CTL</strong> — Fitness crónico</td><td>¿Cuánta forma tengo acumulada?</td><td>Semanal</td></tr>
        <tr><td style="color:#6c63ff;font-weight:700">2</td><td><strong>ATL</strong> — Fatiga aguda</td><td>¿Cuánto me he cargado esta semana?</td><td>Diario</td></tr>
        <tr><td style="color:#6c63ff;font-weight:700">3</td><td><strong>TSB</strong> — Forma del día</td><td>¿Estoy listo para rendir hoy?</td><td>Cada mañana</td></tr>
        <tr><td style="color:#ff4757;font-weight:700">4</td><td><strong>ACWR</strong> — Semáforo de lesión</td><td>¿Estoy cargando demasiado rápido?</td><td>Cada mañana</td></tr>
        <tr><td style="color:#00d4aa;font-weight:700">5</td><td><strong>AEI</strong> — Eficiencia aeróbica</td><td>¿Mi aeróbico está mejorando?</td><td>Por sesión</td></tr>
        <tr><td style="color:#ffd93d;font-weight:700">6</td><td><strong>TE Distribution</strong> — Calidad del estímulo</td><td>¿Estoy entrenando bien o solo mucho?</td><td>Semanal</td></tr>
        <tr><td style="color:#4ecdc4;font-weight:700">7</td><td><strong>Sleep Score</strong> — Recuperación</td><td>¿Dormí lo suficiente para adaptar?</td><td>Cada mañana</td></tr>
        <tr><td style="color:#a29bfe;font-weight:700">8</td><td><strong>VO₂Max</strong> — Capacidad aeróbica</td><td>¿Mi motor está creciendo?</td><td>Mensual</td></tr>
      </tbody>
    </table></div>
  </div>

  <!-- BLOQUE CTL / ATL / TSB -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>📈 CTL — Carga Crónica (tu nivel de forma acumulada)</h3>
      <p><strong>CTL</strong> significa <em>Chronic Training Load</em>. Piénsalo como <strong>el saldo de tu cuenta bancaria de fitness</strong>: va subiendo cada vez que entrenas con constancia durante semanas y meses, y baja cuando paras o reduces carga. Garmin lo calcula con una media ponderada de los últimos 42 días (6 semanas): los entrenamientos recientes pesan más que los de hace 6 semanas, pero todos suman.</p>
      <p>No refleja cómo te sientes mañana — refleja quién eres como atleta hoy. Un CTL alto significa que tu cuerpo está adaptado para aguantar trabajo continuado. Un CTL bajo significa que cualquier semana exigente puede ser demasiado.</p>
      <div class="formula-box">CTL hoy = CTL ayer + (carga_hoy − CTL ayer) ÷ 42
→ Constante 42 = días que tarda en consolidarse una adaptación aeróbica</div>
      <p><strong>Tu historial:</strong> Tu CTL ha oscilado entre 219 (semanas de poca carga) y 587 (pico máximo registrado el 23 de marzo 2026). El valor óptimo para un runner amateur avanzado es mantenerse entre 300 y 500 durante la temporada.</p>
      <div class="benchmark-grid">
        <div class="benchmark-item"><div class="bval" style="color:#8b8fa8">&lt;150</div><div class="blbl">Sin base</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#4ecdc4">150–300</div><div class="blbl">Base moderada</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#6c63ff">300–500</div><div class="blbl">Forma sólida</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#ffd93d">&gt;500</div><div class="blbl">Alto rendimiento</div></div>
      </div>
    </div>

    <div class="method-section">
      <h3>⚡ ATL — Carga Aguda (la fatiga de esta semana)</h3>
      <p><strong>ATL</strong> significa <em>Acute Training Load</em>. Es la <strong>fatiga acumulada en los últimos 7 días</strong>. Si el CTL es tu cuenta bancaria, el ATL es lo que has gastado esta semana. Garmin lo calcula igual que el CTL pero con una ventana de 7 días, así que reacciona muy rápido a los entrenamientos recientes.</p>
      <p>Cuando entrenas duro varios días seguidos, el ATL sube rápido. Cuando descansas 2–3 días, baja igual de rápido. Eso es normal — el problema aparece cuando el ATL sube <em>mucho más rápido</em> que el CTL, porque significa que estás cargando más de lo que tu base puede absorber.</p>
      <div class="formula-box">ATL hoy = ATL ayer + (carga_hoy − ATL ayer) ÷ 7
→ Constante 7 = ventana de fatiga aguda (una semana)</div>
      <p><strong>Tu historial:</strong> El 28 de febrero 2026 tu ATL llegó a <span style="color:#ff4757;font-weight:700">1.251</span> — el valor más alto registrado. Ese mismo día tu CTL era 361. La diferencia fue tan extrema que el sistema marcó riesgo máximo. Verás esto explicado en detalle en el apartado ACWR.</p>
    </div>

    <div class="method-section">
      <h3>⚖️ TSB — Training Stress Balance (la forma del día)</h3>
      <p><strong>TSB</strong> es la diferencia entre fitness y fatiga. Es el indicador más directo de cómo llegarás a un entrenamiento o una carrera. Un TSB positivo significa que tienes más fitness que fatiga — estás fresco y con capacidad de rendir. Un TSB negativo significa que la fatiga supera al fitness acumulado — estás en deuda de recuperación.</p>
      <div class="formula-box">TSB = CTL − ATL

Ejemplo del 5 de marzo 2026 (tu día más equilibrado registrado):
  CTL = 418  (fitness acumulado)
  ATL = 428  (fatiga reciente, muy parecida al CTL)
  TSB = 418 − 428 = −10  → SWEET SPOT (cargado pero no en riesgo)</div>
      <p>El TSB ideal para un día de entrenamiento duro es entre −50 y +50 (en las unidades de Garmin). Para competir, busca TSB entre +50 y +150 — fresco pero sin perder forma. Por encima de +200 llevas demasiados días sin carga y estás perdiendo fitness.</p>
      <div class="table-scroll"><table>
        <thead><tr><th>TSB (Garmin)</th><th>Estado</th><th>Qué hacer</th></tr></thead>
        <tbody>
          <tr><td style="color:#ff4757">&lt; −200</td><td>Riesgo de sobreentrenamiento</td><td>Reduce carga inmediatamente, prioriza sueño</td></tr>
          <tr><td style="color:#ffa502">−200 a −50</td><td>Cargado — zona de trabajo duro</td><td>Normal en bloques de carga, monitoriza sueño</td></tr>
          <tr><td style="color:#ffd93d">−50 a +50</td><td><strong>SWEET SPOT</strong> — equilibrio óptimo</td><td>Entrena con calidad, aquí ocurren las adaptaciones</td></tr>
          <tr><td style="color:#4ecdc4">+50 a +200</td><td>Fresco — listo para rendir</td><td>Ideal para competir o sesión de máxima calidad</td></tr>
          <tr><td style="color:#8b8fa8">&gt; +200</td><td>Demasiado fresco — desentrenando</td><td>Añade carga antes de perder la forma acumulada</td></tr>
        </tbody>
      </table></div>
    </div>
  </div>

  <!-- BLOQUE ACWR — el más importante para el amateur -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>🚨 ACWR — El Semáforo de Lesión</h3>
      <p><strong>ACWR</strong> significa <em>Acute:Chronic Workload Ratio</em>. Es la métrica más validada científicamente para predecir el riesgo de lesión. La publicó Tim Gabbett en el <em>British Journal of Sports Medicine</em> (2016) después de estudiar durante años a atletas de rugby, fútbol y atletismo. La idea es tan simple como potente:</p>
      <div class="formula-box">ACWR = ATL ÷ CTL  =  (carga de la semana) ÷ (carga media de las 6 semanas)

→ Cuánto de lo que haces esta semana supera a lo que tu cuerpo está adaptado a hacer</div>

      <!-- Ejemplo real con datos de Rober -->
      <div class="advice-card advice-danger" style="margin:16px 0">
        <div class="advice-title">📋 Caso real: 28 de febrero 2026 — ACWR 3.4 VERY HIGH</div>
        <div class="advice-text">
          Este es el valor más extremo de tu historial registrado y un buen ejemplo de lo que el ACWR detecta.<br><br>
          <strong>CTL = 361</strong> → tu nivel de fitness base en ese momento. Refleja 6 semanas de entrenamiento habitual.<br>
          <strong>ATL = 1.251</strong> → lo que habías cargado en los últimos 7 días. Casi cuatro veces tu base crónica.<br>
          <strong>ACWR = 1.251 ÷ 361 = <span style="color:#ff4757">3.4</span></strong> → la carga aguda fue 3.4 veces tu base acumulada.<br><br>
          Según el modelo de Gabbett, un ACWR &gt; 1.5 multiplica el riesgo de lesión por 2–4 respecto a un ACWR de 1.0. Con 3.4 estabas en zona de alarma máxima. Garmin lo marcó <span style="color:#ff4757;font-weight:700">VERY HIGH</span>.<br><br>
          La buena noticia: <strong>una semana después (5 de marzo) tu ACWR era 1.0 (OPTIMAL)</strong> — CTL=418, ATL=428. Te recuperaste bien. Pero si en ese período de carga extrema hubieses tenido una sesión de calidad encima, el riesgo de lesión muscular o tendinosa habría sido muy alto.
        </div>
      </div>

      <p>La <strong>ventana segura</strong> está entre 0.8 y 1.3. Por encima de 1.3 el riesgo empieza a crecer exponencialmente. Por debajo de 0.8 estás desentrenando — no es peligroso, pero pierdes forma.</p>

      <div class="table-scroll"><table>
        <thead><tr><th>ACWR</th><th>Estado Garmin</th><th>Riesgo</th><th>Qué hacer</th></tr></thead>
        <tbody>
          <tr><td style="color:#8b8fa8">&lt; 0.5</td><td>LOW</td><td>Desentrenamiento</td><td>Añade carga gradualmente, +10% máximo por semana</td></tr>
          <tr><td style="color:#00d4aa">0.5 – 0.8</td><td>LOW</td><td>Muy bajo</td><td>Puedes aumentar carga con seguridad</td></tr>
          <tr><td style="color:#6c63ff">0.8 – 1.3</td><td>OPTIMAL</td><td>Ninguno — zona ideal</td><td>Mantén y añade calidad. Aquí ocurren las adaptaciones</td></tr>
          <tr><td style="color:#ffd93d">1.3 – 1.5</td><td>MODERATE / HIGH</td><td>Moderado</td><td>No añadas más carga. Asegura sueño &gt;7.5h</td></tr>
          <tr><td style="color:#ffa502">1.5 – 2.0</td><td>HIGH</td><td>Alto</td><td>Reduce volumen 30%, solo rodajes suaves</td></tr>
          <tr><td style="color:#ff4757">&gt; 2.0</td><td>VERY HIGH</td><td><strong>Muy alto</strong></td><td>Descanso activo, no entrenes duro hasta bajar a &lt;1.3</td></tr>
        </tbody>
      </table></div>

      <p style="margin-top:12px"><strong>Por qué el ACWR importa más que el volumen total:</strong> puedes hacer 100 km en una semana sin riesgo si llevas meses a 80–90 km semanales (ACWR ≈ 1.1). Pero si llevas 3 semanas a 40 km y de repente haces 100, el ACWR será 2.5 y el riesgo será muy alto, aunque 100 km te parezca poco para otro corredor. <em>No es cuánto haces, es cuánto más de lo habitual estás haciendo.</em></p>
    </div>
  </div>

  <!-- BLOQUE AEI -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>💨 AEI — Índice de Eficiencia Aeróbica</h3>
      <p>El <strong>AEI</strong> (Aerobic Efficiency Index) mide cuánta velocidad produces por cada latido cardíaco. Es el indicador más sensible de progreso aeróbico en el día a día — más útil que el VO₂Max para detectar si el entrenamiento está funcionando, porque responde mucho más rápido.</p>
      <p>Si en enero haces 5:30/km a 145 bpm y en marzo haces 5:10/km a 142 bpm, tu AEI ha mejorado: más velocidad, menos esfuerzo. Eso es lo que buscamos.</p>
      <div class="formula-box">AEI = velocidad (m/min) ÷ FC media (bpm)

Ejemplo con tu ritmo actual (5:13/km a 140 bpm):
  velocidad = 1.000 m ÷ 5.22 min = 191.6 m/min
  AEI = 191.6 ÷ 140 = 1.37

Para mejorar AEI: mismo esfuerzo (FC) → más velocidad, O misma velocidad → menos FC</div>
      <p>El AEI solo es comparable en condiciones similares: misma ruta o perfil, temperatura parecida, mismo estado de fatiga. Un día caluroso o con mucho desnivel reducirá el AEI sin que hayas empeorado.</p>
      <div class="benchmark-grid">
        <div class="benchmark-item"><div class="bval" style="color:#8b8fa8">&lt;1.20</div><div class="blbl">Baja eficiencia</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#4ecdc4">1.20–1.35</div><div class="blbl">Moderado</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#6c63ff">1.35–1.50</div><div class="blbl">Tu zona objetivo</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#ffd93d">&gt;1.50</div><div class="blbl">Alto rendimiento</div></div>
      </div>
      <p style="margin-top:10px"><strong>Cómo mejorar el AEI:</strong> el 80% del trabajo aeróbico debe ser en Z1/Z2 (por debajo de 155 bpm). Semana a semana, el corazón se vuelve más eficiente y bombea más sangre por latido (mayor volumen sistólico). Con 6–8 semanas de base aeróbica bien hecha, el AEI sube 0.05–0.10 puntos — equivalente a correr 15–20 segundos/km más rápido al mismo esfuerzo.</p>
    </div>
  </div>

  <!-- BLOQUE TRAINING EFFECT + POLARIZACIÓN -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>🎯 Training Effect — Calidad del estímulo</h3>
      <p>Garmin asigna a cada sesión dos puntuaciones de 0 a 5: <strong>Training Effect Aeróbico</strong> y <strong>Training Effect Anaeróbico</strong>. El aeróbico indica cuánto ha contribuido la sesión al desarrollo del motor de resistencia (mitocondrias, capilarización, volumen sistólico). El anaeróbico indica cuánto ha trabajado el sistema de alta intensidad (potencia máxima, velocidad, VO₂Max).</p>
      <div class="table-scroll"><table>
        <thead><tr><th>TE</th><th>Efecto aeróbico</th><th>Efecto anaeróbico</th></tr></thead>
        <tbody>
          <tr><td>0.0 – 1.0</td><td>Sin efecto / recuperación activa</td><td>Sin impacto</td></tr>
          <tr><td>1.0 – 2.0</td><td>Mantenimiento de la base</td><td>Ligero estímulo</td></tr>
          <tr><td>2.0 – 3.0</td><td>Mejora moderada de resistencia</td><td>Mejora moderada de potencia</td></tr>
          <tr><td style="color:#6c63ff">3.0 – 4.0</td><td><strong>Mejora significativa</strong> ← objetivo diario</td><td>Mejora significativa</td></tr>
          <tr><td style="color:#ffd93d">4.0 – 5.0</td><td>Alta sobrecarga — usar con moderación</td><td>Alta sobrecarga máxima</td></tr>
        </tbody>
      </table></div>
      <p style="margin-top:10px"><strong>Tu distribución en los últimos 28 días:</strong> Base {te_dist.get("base",0)} sesiones · Tempo {te_dist.get("tempo",0)} sesiones · Calidad {te_dist.get("quality",0)} sesiones · Recuperación {te_dist.get("recovery",0)} sesiones. Tu media aeróbica histórica es 1.8 — zona de mantenimiento, que indica que la mayoría de sesiones no producen suficiente estímulo de mejora.</p>
    </div>

    <div class="method-section">
      <h3>🔬 Polarization Index — La estructura que lo cambia todo</h3>
      <p>El <strong>Polarization Index (PI)</strong> mide si tu entrenamiento está bien distribuido o cae en la llamada <em>zona gris</em>. La investigación de Stephen Seiler con atletas de élite mundial (2009) demostró que los mejores corredores, ciclistas y remeros hacen aproximadamente el <strong>80% del volumen en intensidad baja</strong> (conversación fácil) y el <strong>15–20% en intensidad alta</strong> (intervalos, series). Evitan la zona media (tempo/umbral) como entrenamiento dominante.</p>
      <p>La <strong>zona gris</strong> es el error más común del amateur: entrenar siempre a un ritmo medio que no es suficientemente fácil para recuperarse ni suficientemente duro para crear el estímulo de calidad. Pareces cansado pero no mejoras.</p>
      <div class="formula-box">PI = % sesiones base/recuperación ÷ % sesiones en zona media (tempo)

PI &gt; 2.5 → entrenamiento polarizado  ✓
PI 1.5–2.5 → semi-polarizado
PI &lt; 1.5 → zona gris dominante  ✗ — señal de alarma</div>
      <p><strong>Cómo detectar la zona gris en tus sesiones:</strong> si el TE aeróbico es siempre 2.5–3.5 y el anaeróbico entre 1.0–2.0, estás en zona gris. Los rodajes fáciles deberían tener TE aeróbico 2.0–3.0 con anaeróbico &lt;0.5. Las sesiones duras deberían tener TE aeróbico 3.5–5.0 con anaeróbico &gt;2.0. Si todos tus entrenamientos se parecen, polariza.</p>
    </div>
  </div>

  <!-- BLOQUE SLEEP SCORE -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>💤 Sleep Recovery Score — La base de todo</h3>
      <p>El entrenamiento no te hace más fuerte. Te hace más fuerte <em>después de descansar</em>. Durante el sueño profundo (fase NREM-3), la hipófisis secreta el 70% de la hormona del crecimiento diaria, que es la responsable de reparar las microroturas musculares del entrenamiento. Durante el sueño REM se consolida la memoria motora — literalmente, los gestos técnicos mejoran mientras duermes.</p>
      <p>Tu media histórica de sueño es <strong>{hist_sleep_h}h</strong> con una calidad media de <strong>{hist_sleep_score}/100</strong>. Con &lt;50/100 de calidad, la síntesis proteica muscular cae un 18% (Halson, 2014). Es como entrenar con el depósito de recuperación lleno a la mitad.</p>
      <div class="formula-box">Sleep Score = (horas_total ÷ 8h × 40) + (sueño_profundo ÷ 1.5h × 30) + (sueño_REM ÷ 1.75h × 20) + proxy_interrupciones(÷10, por % de sueño ligero)

Objetivos por fase:
  Total: 7.5 – 9h
  Sueño profundo: ≥ 1.5h (≈20% del total)
  Sueño REM:      ≥ 1.75h (≈22% del total)
  Ligero:         el resto (~58%)</div>
      <div class="table-scroll"><table>
        <thead><tr><th>Sleep Score</th><th>Decisión de entrenamiento</th><th>Por qué</th></tr></thead>
        <tbody>
          <tr><td style="color:#00d4aa">&gt; 70</td><td>Sesión completa — puedes añadir intensidad</td><td>Recuperación óptima, adaptaciones consolidadas</td></tr>
          <tr><td style="color:#4ecdc4">55 – 70</td><td>Sesión normal — evita máximos absolutos</td><td>Buena recuperación, leve déficit de profundo/REM</td></tr>
          <tr><td style="color:#ffd93d">40 – 55</td><td>Reduce intensidad 20%, prioriza técnica</td><td>Recuperación parcial — el músculo no reparado completamente</td></tr>
          <tr><td style="color:#ffa502">25 – 40</td><td>Rodaje muy suave o movilidad</td><td>La hormona del crecimiento no completó su ciclo</td></tr>
          <tr><td style="color:#ff4757">&lt; 25</td><td><strong>Descanso total</strong> — no entrenes duro</td><td>Entrenamiento duro con este score produce más daño que beneficio</td></tr>
        </tbody>
      </table></div>
      <p style="margin-top:10px"><strong>Palancas para mejorar tu Sleep Score (hoy en {hist_sleep_score}/100):</strong> hora de dormir constante (±30 min, incluido fin de semana) · no entrenar a &gt;65% FC después de las 19h · habitación a 17–19°C · oscuridad total (el sueño profundo mejora ~30%) · sin cafeína después de las 14h.</p>
    </div>
  </div>

  <!-- BLOQUE VO2MAX + ESTADOS -->
  <div class="card" style="margin-bottom:16px">
    <div class="method-section">
      <h3>🎯 VO₂Max — El motor aeróbico</h3>
      <p>El <strong>VO₂Max</strong> es la cantidad máxima de oxígeno (en ml) que tu cuerpo puede consumir por kg de peso y por minuto durante un esfuerzo máximo. Es el mejor predictor de rendimiento en pruebas de resistencia de más de 5 minutos. Garmin lo estima mediante el algoritmo FirstBeat, que analiza la relación entre FC y velocidad en tus rodajes.</p>
      <p><strong>Tu rango histórico:</strong> 51–61 ml/kg/min. Actualmente en 55–57, bajando levemente desde el máximo de 61 registrado en tu mejor etapa. Para consolidar el salto al siguiente nivel necesitas superar 58 de forma estable durante 8+ semanas.</p>
      <div class="formula-box">VDOT (Jack Daniels) — más preciso que VO₂Max para predecir rendimiento:
VDOT = VO2 / %VO2max
VO2 = -4.60 + 0.182258·v + 0.000104·v²   (v en m/min)
%VO2max = 0.80 + 0.1894·e^(−0.012778·t) + 0.2989·e^(−0.1932·t)   (t en min)</div>
      <div class="benchmark-grid">
        <div class="benchmark-item"><div class="bval" style="color:#8b8fa8">&lt;45</div><div class="blbl">Principiante</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#4ecdc4">45–55</div><div class="blbl">Intermedio avanzado</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#6c63ff">55–62</div><div class="blbl">Tu zona actual</div></div>
        <div class="benchmark-item"><div class="bval" style="color:#ffd93d">&gt;62</div><div class="blbl">Elite amateur</div></div>
      </div>
      <p style="margin-top:10px"><strong>Cómo sube el VO₂Max:</strong> 80% base aeróbica (Z1/Z2 aumenta el volumen sistólico del corazón) + 20% intervalos VO₂Max (4–6×4 min al 95% FC_max con 3 min recuperación). Sin la base no puedes aguantar los intervalos. Sin los intervalos, la base sola apenas sube el VO₂Max pasados los primeros meses.</p>
    </div>

    <div class="method-section">
      <h3>🏷️ Estados de entrenamiento Garmin</h3>
      <p>Garmin analiza la tendencia de VO₂Max estimado frente a la carga reciente para clasificar tu estado cada 7 días aproximadamente. Es un resumen del CTL/ATL interpretado:</p>
      <div class="table-scroll"><table>
        <thead><tr><th>Estado</th><th>Qué significa</th><th>Qué hacer</th></tr></thead>
        <tbody>{status_rows}</tbody>
      </table></div>
    </div>

    <div class="method-section">
      <h3>🔮 Predicciones de rendimiento</h3>
      <p><strong>VDOT (Jack Daniels):</strong> Predice el tiempo óptimo en cualquier distancia si entrenases específicamente para ella, partiendo de tu VDOT actual.</p>
      <p><strong>Riegel (1977):</strong> Extrapolación empírica basada en fatiga acumulada. Funciona bien dentro de 2–3x la distancia de referencia.</p>
      <div class="formula-box">Riegel: T2 = T1 × (D2 ÷ D1)^1.06
Predicción final = 60% VDOT + 40% Riegel</div>
      <p>Limitaciones: ambos asumen condiciones óptimas (recuperado, clima neutro, terreno llano). Ajusta +2–3% para carrera real típica.</p>
    </div>
  </div>

  <!-- BLOQUE CÓMO SE CONECTAN -->
  <div class="card">
    <div class="method-section">
      <h3>🧠 Cómo se conectan los 8 KPIs — el circuito completo</h3>
      <p>Los 8 KPIs no son independientes. Forman un sistema de retroalimentación donde cada uno informa al siguiente. Así fluye la información cada mañana:</p>
      <div style="background:#0f1117;border:1px solid #2a2d3e;border-radius:8px;padding:16px;margin:12px 0;font-size:.83rem;line-height:2">
        <span style="color:#ffd93d">Sleep Score</span> → ¿el cuerpo pudo recuperarse anoche?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#ff4757">ACWR</span> → ¿la carga acumulada esta semana es segura?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#6c63ff">TSB</span> → ¿tengo más fitness que fatiga hoy?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#00d4aa">Decisión HOY</span> → descanso / suave / base / calidad<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#4ecdc4">Training Effect</span> → ¿el estímulo de la sesión fue el correcto?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#a29bfe">AEI</span> → ¿mejora la eficiencia semana a semana?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#ffd93d">CTL</span> → ¿el fitness crónico sube mes a mes?<br>
        &nbsp;&nbsp;&nbsp;&nbsp;↓<br>
        <span style="color:#6c63ff">VO₂Max</span> → ¿el motor aeróbico crece? (revisión mensual)
      </div>
      <p>Los consejos de la sección Laboratorio son <strong>reglas deterministas basadas en datos</strong>, no IA generativa. El sistema evalúa los 8 KPIs en tiempo real y aplica las recomendaciones de la metodología 80/20 (Seiler, 2010), el modelo impulse-response de Banister (1991) y el índice ACWR de Gabbett (2016).</p>
      <p style="font-size:.78rem;color:#8b8fa8;margin-top:8px">Referencias: Banister EW (1991) · Gabbett TJ — BJSM (2016) · Halson SL — Sports Medicine (2014) · Plews DJ et al. (2013) · Seiler S &amp; Tønnessen E — Sportscience (2009) · Walker M — Why We Sleep (2017)</p>
    </div>
  </div>
</div>

</div><!-- /main -->

<script>
const monthly    = {monthly_js};
const paceEvol   = {pace_evol_js};
const hrEvol     = {hr_evol_js};
const vo2Data    = {vo2_js};
const load2y     = {load_2y_js};
const aeroEff    = {aero_eff_js};
const sleepHist  = {sleep_hist_js};
const sportDist  = {sport_dist_js};
const vdotHist   = {vdot_hist_js};
const atlCtlData = {atl_ctl_js};
const aeiData    = {aei_js};

const SPORT_COLORS = {{
  running:'#ff6b6b',cycling:'#4ecdc4',swimming:'#45b7d1',
  strength_training:'#a29bfe',walking:'#fdcb6e',indoor_cycling:'#00cec9',
  trail_running:'#e17055',lap_swimming:'#74b9ff',other:'#636e72'
}};

function showSection(id, el) {{
  document.querySelectorAll('.section').forEach(s=>s.classList.remove('active'));
  document.querySelectorAll('.sb-item, .bn-item').forEach(i=>i.classList.remove('active'));
  document.getElementById('sec-'+id).classList.add('active');
  // Activar el elemento clickado (sidebar o bottom nav)
  if(el) el.classList.add('active');
  // Scroll arriba en móvil
  document.getElementById('main').scrollTo(0,0);
  initCharts(id);
}}

function toggleSidebar() {{
  const sb = document.getElementById('sidebar');
  sb.classList.toggle('collapsed');
  document.getElementById('toggleIcon').textContent = sb.classList.contains('collapsed') ? '▶' : '◀';
}}

const chartInstances = {{}};
function destroyChart(id) {{ if(chartInstances[id]) {{ chartInstances[id].destroy(); delete chartInstances[id]; }} }}

const CHART_DEFAULTS = {{
  color:'#e0e0e0',
  scales:{{ x:{{ticks:{{color:'#8b8fa8'}},grid:{{color:'#2a2d3e'}}}},
            y:{{ticks:{{color:'#8b8fa8'}},grid:{{color:'#2a2d3e'}}}} }},
  plugins:{{legend:{{labels:{{color:'#8b8fa8',boxWidth:12}}}},tooltip:{{backgroundColor:'#1a1d2e',titleColor:'#e0e0e0',bodyColor:'#8b8fa8',borderColor:'#2a2d3e',borderWidth:1}}}}
}};

function initCharts(section) {{
  if(section==='historial') {{
    try{{
      destroyChart('monthly');
      const ctx=document.getElementById('monthlyChart').getContext('2d');
      chartInstances['monthly']=new Chart(ctx,{{
        type:'bar',
        data:{{labels:monthly.map(m=>m.month),datasets:[
          {{label:'KM Running',data:monthly.map(m=>m.km),backgroundColor:'#ff6b6b99',borderColor:'#ff6b6b',borderWidth:1}},
          {{label:'KM Bici',data:monthly.map(m=>m.km_bike),backgroundColor:'#4ecdc499',borderColor:'#4ecdc4',borderWidth:1}},
        ]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,plugins:{{...CHART_DEFAULTS.plugins,legend:{{position:'top',labels:{{color:'#8b8fa8'}}}}}},scales:{{x:{{stacked:false,...CHART_DEFAULTS.scales.x,ticks:{{maxTicksLimit:24}}}},y:CHART_DEFAULTS.scales.y}}}}
      }});
    }}catch(e){{console.error('monthlyChart',e);}}

    try{{
      destroyChart('sport');
      const ctx2=document.getElementById('sportChart').getContext('2d');
      const colors=sportDist.map(d=>SPORT_COLORS[d.sport]||'#636e72');
      chartInstances['sport']=new Chart(ctx2,{{
        type:'doughnut',
        data:{{labels:sportDist.map(d=>d.sport.replace(/_/g,' ')),
               datasets:[{{data:sportDist.map(d=>d.km),backgroundColor:colors,borderWidth:2,borderColor:'#1a1d2e'}}]}},
        options:{{responsive:true,maintainAspectRatio:false,plugins:{{...CHART_DEFAULTS.plugins,legend:{{position:'right',labels:{{color:'#8b8fa8',boxWidth:12}}}}}}}}
      }});
    }}catch(e){{console.error('sportChart',e);}}
  }}

  if(section==='carga') {{
    try{{
      destroyChart('atlCtl');
      const ctxAtl=document.getElementById('atlCtlChart').getContext('2d');
      chartInstances['atlCtl']=new Chart(ctxAtl,{{
        type:'line',
        data:{{labels:atlCtlData.map(d=>d.date),datasets:[
          {{label:'CTL (Fitness)',data:atlCtlData.map(d=>d.ctl),borderColor:'#6c63ff',backgroundColor:'#6c63ff15',fill:false,tension:.3,pointRadius:0,borderWidth:2}},
          {{label:'ATL (Fatiga)',data:atlCtlData.map(d=>d.atl),borderColor:'#ff6b6b',backgroundColor:'#ff6b6b15',fill:false,tension:.3,pointRadius:0,borderWidth:2}},
        ]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,
          scales:{{x:{{...CHART_DEFAULTS.scales.x,ticks:{{maxTicksLimit:12}}}},y:CHART_DEFAULTS.scales.y}},
          plugins:{{...CHART_DEFAULTS.plugins,legend:{{position:'top',labels:{{color:'#8b8fa8',boxWidth:12}}}}}}
        }}
      }});
    }}catch(e){{console.error('atlCtlChart',e);}}

    try{{
      destroyChart('load');
      const ctx=document.getElementById('loadChart').getContext('2d');
      chartInstances['load']=new Chart(ctx,{{
        type:'line',
        data:{{labels:load2y.map(d=>d.date),datasets:[
          {{label:'Carga semanal',data:load2y.map(d=>d.load),borderColor:'#6c63ff',backgroundColor:'#6c63ff20',fill:true,tension:.3,pointRadius:0}},
          {{label:'Óptimo min',data:load2y.map(d=>d.min),borderColor:'#00d4aa60',borderDash:[4,4],pointRadius:0,fill:false}},
          {{label:'Óptimo max',data:load2y.map(d=>d.max),borderColor:'#00d4aa60',borderDash:[4,4],pointRadius:0,fill:'-1',backgroundColor:'#00d4aa15'}},
        ]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:{{...CHART_DEFAULTS.scales.x,ticks:{{maxTicksLimit:12}}}},y:CHART_DEFAULTS.scales.y}}}}
      }});
    }}catch(e){{console.error('loadChart',e);}}

    try{{
      destroyChart('aero');
      const ctx2=document.getElementById('aeroChart').getContext('2d');
      chartInstances['aero']=new Chart(ctx2,{{
        type:'line',
        data:{{labels:aeroEff.map(d=>d.month),datasets:[{{label:'Eficiencia Z2',data:aeroEff.map(d=>d.eff),borderColor:'#00d4aa',backgroundColor:'#00d4aa20',fill:true,tension:.4,pointRadius:3}}]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false}}
      }});
    }}catch(e){{console.error('aeroChart',e);}}

    try{{
      destroyChart('sleep');
      const ctx3=document.getElementById('sleepChart').getContext('2d');
      chartInstances['sleep']=new Chart(ctx3,{{
        type:'line',
        data:{{labels:sleepHist.map(d=>d.month),datasets:[{{label:'Sueño promedio (h)',data:sleepHist.map(d=>d.avg),borderColor:'#a29bfe',backgroundColor:'#a29bfe20',fill:true,tension:.4,pointRadius:2}}]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:{{...CHART_DEFAULTS.scales.x,ticks:{{maxTicksLimit:18}}}},y:{{...CHART_DEFAULTS.scales.y,min:4,max:10}}}}}}
      }});
    }}catch(e){{console.error('sleepChart',e);}}

    try{{
      destroyChart('status');
      const ctx4=document.getElementById('statusChart').getContext('2d');
      const statusMap={{}};
      load2y.forEach(d=>{{
        if(!d.date) return;
        const yr=d.date.slice(0,4);
        const st=(d.status||'').replace(/^"|"$/g,'');
        if(!st) return;
        if(!statusMap[yr]) statusMap[yr]={{}};
        statusMap[yr][st]=(statusMap[yr][st]||0)+1;
      }});
      const years=Object.keys(statusMap).sort();
      const statuses=['PRODUCTIVE','MAINTAINING','RECOVERY','OVERREACHING','PEAKING','DETRAINING','UNPRODUCTIVE'];
      const statusColors={{'PRODUCTIVE':'#00d4aa','MAINTAINING':'#4ecdc4','RECOVERY':'#ffd93d','OVERREACHING':'#ff4757','PEAKING':'#6c63ff','DETRAINING':'#8b8fa8','UNPRODUCTIVE':'#ffa502'}};
      chartInstances['status']=new Chart(ctx4,{{
        type:'bar',
        data:{{labels:years,datasets:statuses.map(st=>({{
          label:st,
          data:years.map(yr=>(statusMap[yr]||{{}})[st]||0),
          backgroundColor:statusColors[st]+'99',
          borderColor:statusColors[st],
          borderWidth:1
        }}))   }},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:{{...CHART_DEFAULTS.scales.x,stacked:true}},y:{{...CHART_DEFAULTS.scales.y,stacked:true}}}},plugins:{{...CHART_DEFAULTS.plugins,legend:{{position:'bottom',labels:{{color:'#8b8fa8',boxWidth:10}}}}}}}}
      }});
    }}catch(e){{console.error('statusChart',e);}}
  }}

  if(section==='evolucion') {{
    try{{
      destroyChart('vo2');
      const ctx=document.getElementById('vo2Chart').getContext('2d');
      chartInstances['vo2']=new Chart(ctx,{{
        type:'line',
        data:{{labels:vo2Data.map(d=>d.date),datasets:[
          {{label:'VO₂Max (ml·kg⁻¹·min⁻¹)',data:vo2Data.map(d=>d.vo2),borderColor:'#6c63ff',backgroundColor:'#6c63ff20',fill:true,tension:.4,pointRadius:2}},
          {{label:'Edad cardiovascular',data:vo2Data.map(d=>d.age),borderColor:'#ffd93d80',borderDash:[4,4],pointRadius:0,yAxisID:'y2'}},
        ]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:CHART_DEFAULTS.scales.x,y:{{...CHART_DEFAULTS.scales.y,title:{{display:true,text:'VO₂Max',color:'#8b8fa8'}}}},y2:{{position:'right',ticks:{{color:'#8b8fa8'}},grid:{{drawOnChartArea:false}},title:{{display:true,text:'Edad cardiovascular',color:'#8b8fa8'}}}}}}}}
      }});
    }}catch(e){{console.error('vo2Chart',e);}}

    try{{
      destroyChart('pace');
      const ctx2=document.getElementById('paceChart').getContext('2d');
      chartInstances['pace']=new Chart(ctx2,{{
        type:'line',
        data:{{labels:paceEvol.map(d=>d.year),datasets:[
          {{label:'P10 (mejor 10%)',data:paceEvol.map(d=>d.p10),borderColor:'#00d4aa',tension:.3,pointRadius:4}},
          {{label:'P50 (mediana)',data:paceEvol.map(d=>d.p50),borderColor:'#6c63ff',tension:.3,pointRadius:4}},
          {{label:'P75 (ritmo habitual)',data:paceEvol.map(d=>d.p75),borderColor:'#ff6b6b',tension:.3,pointRadius:4}},
        ]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:CHART_DEFAULTS.scales.x,y:{{...CHART_DEFAULTS.scales.y,reverse:true,ticks:{{callback:v=>{{const m=Math.floor(v/60);return m+':'+(Math.round(v%60)).toString().padStart(2,'0')}}}}}}}}}}
      }});
    }}catch(e){{console.error('paceChart',e);}}

    try{{
      destroyChart('hr');
      const ctx3=document.getElementById('hrChart').getContext('2d');
      chartInstances['hr']=new Chart(ctx3,{{
        type:'bar',
        data:{{labels:hrEvol.map(d=>d.year),datasets:[{{label:'FC media (bpm)',data:hrEvol.map(d=>d.avg),backgroundColor:'#ff6b6b80',borderColor:'#ff6b6b',borderWidth:2,borderRadius:4}}]}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false}}
      }});
    }}catch(e){{console.error('hrChart',e);}}
  }}

  if(section==='predicciones') {{
    try{{
      destroyChart('vdotHist');
      const ctx=document.getElementById('vdotHistChart').getContext('2d');
      const byDist={{}};
      vdotHist.forEach(d=>{{
        const dist=d.label||'other';
        if(!byDist[dist]) byDist[dist]=[];
        byDist[dist].push({{x:d.date,y:d.vdot}});
      }});
      const distColors={{'Best 5km Run':'#ff6b6b','Best 10km Run':'#4ecdc4','Best Half Marathon':'#6c63ff','Best Full Marathon':'#ffd93d','Best 1km Run':'#00d4aa','Best 1mile Run':'#a29bfe'}};
      chartInstances['vdotHist']=new Chart(ctx,{{
        type:'scatter',
        data:{{datasets:Object.entries(byDist).map(([label,data])=>({{
          label:label.replace('Best ','').replace(' Run',''),data,
          backgroundColor:(distColors[label]||'#8b8fa8')+'99',
          borderColor:distColors[label]||'#8b8fa8',
          pointRadius:6
        }}))}},
        options:{{...CHART_DEFAULTS,responsive:true,maintainAspectRatio:false,scales:{{x:{{...CHART_DEFAULTS.scales.x,type:'category',ticks:{{maxTicksLimit:10}}}},y:{{...CHART_DEFAULTS.scales.y,title:{{display:true,text:'VDOT',color:'#8b8fa8'}}}}}}}}
      }});
    }}catch(e){{console.error('vdotHistChart',e);}}
  }}
}}

// Init primera pestaña al cargar
initCharts('hoy');

// ── SYNC ─────────────────────────────────────────────────────────────────
const SYNC_TOKEN = 'wBUuuMWWgiBxWPzav8ZHFffP8W3sN8qB';

function toast(msg, duration) {{
  duration = duration || 3500;
  const t = document.getElementById('sync-toast');
  if(!t) return;
  t.textContent = msg;
  t.classList.add('show');
  setTimeout(function(){{ t.classList.remove('show'); }}, duration);
}}

async function triggerSync() {{
  const btn = document.getElementById('sync-btn');
  const icon = document.getElementById('sync-icon');
  if(!btn || btn.classList.contains('syncing')) return;
  btn.classList.add('syncing');
  icon.classList.add('spin');
  icon.textContent = '⟳';
  btn.innerHTML = '<span id="sync-icon" class="spin">⟳</span> Sincronizando...';
  toast('⏳ Conectando con Garmin Connect...');
  try {{
    const res = await fetch('/api/sync', {{
      method: 'POST',
      headers: {{'Content-Type':'application/json','X-Sync-Token': SYNC_TOKEN}}
    }});
    const data = await res.json();
    if(!res.ok) {{ toast('❌ ' + (data.error || 'Error ' + res.status), 5000); return; }}
    applyLiveData(data);
    toast('✅ ' + data.count + ' actividades · ' + data.synced_at, 4000);
  }} catch(e) {{
    toast('❌ Sin conexión: ' + e.message, 5000);
  }} finally {{
    btn.classList.remove('syncing');
    btn.innerHTML = '<span id="sync-icon">🔄</span> Sincronizar';
  }}
}}

function _fmt(s) {{
  if(!s||s<=0) return '--';
  s=Math.round(s); const h=Math.floor(s/3600),m=Math.floor((s%3600)/60),sec=s%60;
  return h ? h+':'+(m+'').padStart(2,'0')+':'+(sec+'').padStart(2,'0') : m+':'+(sec+'').padStart(2,'0');
}}
function _pace(s) {{
  if(!s||s<=0||s>1200) return '--:--';
  return Math.floor(s/60)+':'+(Math.round(s%60)+'').padStart(2,'0');
}}
const _sportEmoji = {{'running':'🏃','trail_running':'⛰️','cycling':'🚴','indoor_cycling':'🚴',
  'swimming':'🏊','lap_swimming':'🏊','strength_training':'💪','walking':'🚶'}};

function applyLiveData(data) {{
  const acts = (data.activities||[]).slice().sort((a,b)=>a.start_time>b.start_time?1:-1);
  const cards = document.querySelectorAll('.kpi-card');

  // Último entrenamiento (card 5, índice 4)
  if(acts.length > 0 && cards[4]) {{
    const last = acts[acts.length-1];
    const distKm = ((last.distance_m||0)/1000).toFixed(1);
    const sport  = last.sport || 'other';
    const date   = last.start_time.slice(0,10);
    const diff   = Math.floor((new Date()-new Date(date))/86400000);
    const when   = diff===0?'Hoy':diff===1?'Ayer':'Hace '+diff+' días';
    const pace   = (last.moving_s && last.distance_m>100 && sport.includes('run'))
                   ? _pace(last.moving_s/(last.distance_m/1000)) : null;
    const v = cards[4].querySelector('.kpi-value');
    if(v) v.textContent = (_sportEmoji[sport]||'🎯');
    const subs = cards[4].querySelectorAll('.kpi-sub');
    if(subs[0]) subs[0].textContent = distKm+' km · '+_fmt(last.elapsed_s)+' · '+when;
    if(subs[1] && pace) subs[1].textContent = pace+'/km';
  }}

  // Training status (card 1, índice 0)
  const ts = data.training_status || {{}};
  if(ts.status && cards[0]) {{
    const STATUS_ES = {{'PRODUCTIVE':'Productivo','MAINTAINING':'Mantenimiento','RECOVERY':'Recuperación',
      'PEAKING':'Pico de forma','OVERREACHING':'Sobrecarga','DETRAINING':'Desentrenamiento','UNPRODUCTIVE':'No productivo'}};
    const STATUS_COL = {{'PRODUCTIVE':'#00d4aa','MAINTAINING':'#4ecdc4','RECOVERY':'#ffd93d',
      'PEAKING':'#6c63ff','OVERREACHING':'#ff4757','DETRAINING':'#8b8fa8','UNPRODUCTIVE':'#ffa502'}};
    const col = STATUS_COL[ts.status]||'#8b8fa8';
    const badge = cards[0].querySelector('.kpi-badge');
    if(badge) {{
      badge.textContent = STATUS_ES[ts.status]||ts.status;
      badge.style.color = col; badge.style.background = col+'25'; badge.style.borderColor = col;
    }}
    const sub = cards[0].querySelector('.kpi-sub');
    if(sub && ts.load) sub.textContent = 'Carga '+Math.round(ts.load)+' · Banda '+Math.round(ts.load_min||0)+'–'+Math.round(ts.load_max||0);
  }}

  // VO2Max (card 4, índice 3)
  if(data.vo2max && cards[3]) {{
    const v = cards[3].querySelector('.kpi-value');
    if(v) v.innerHTML = Math.round(data.vo2max)+' <span style="font-size:1.2rem">→</span>';
  }}

  // Esta semana (card 6, índice 5)
  if(cards[5]) {{
    const mon = new Date(); mon.setDate(mon.getDate()-mon.getDay()+(mon.getDay()===0?-6:1));
    const monStr = mon.toISOString().slice(0,10);
    const wActs  = acts.filter(a=>a.start_time.slice(0,10)>=monStr);
    const wKm    = wActs.reduce((s,a)=>s+(a.distance_m||0)/1000,0);
    const wHrs   = wActs.reduce((s,a)=>s+(a.elapsed_s||0)/3600,0);
    const v = cards[5].querySelector('.kpi-value');
    if(v) v.innerHTML = wKm.toFixed(1)+' <span style="font-size:.9rem;font-weight:400">km</span>';
    const subs = cards[5].querySelectorAll('.kpi-sub');
    if(subs[0]) subs[0].textContent = wActs.length+' sesiones · '+wHrs.toFixed(1)+'h';
  }}
}}
</script>
</body>
</html>'''
    return html

# ─── MAIN ──────────────────────────────────────────────────────────────────
def main():
    os.chdir(BASE)
    print("=== Límite Personal — Dashboard v2 ===\n")

    print("1. Cargando actividades...")
    acts = load_all_activities()
    print(f"   {len(acts)} actividades ({acts[0]['date'][:4] if acts else '?'} – {acts[-1]['date'][:4] if acts else '?'})")

    print("2. Sueño...")
    sleep = load_sleep()
    print(f"   {len(sleep)} noches")

    print("3. VO₂Max histórico...")
    vo2_hist = load_vo2max()
    print(f"   {len(vo2_hist)} registros")

    print("4. Carga de entrenamiento...")
    th = load_training_history()
    print(f"   {len(th)} registros")

    print("5. PRs y perfil...")
    prs     = load_prs()
    profile = load_profile()

    print("6. Analizando actividades...")
    act_stats = analyze_activities(acts, sleep)

    print("7. Analizando carga...")
    load_data = analyze_load(th, acts)

    print("8. Predicciones VDOT + Riegel...")
    pred_data = build_predictions(prs, vo2_hist, profile)
    print(f"   VDOT: {pred_data['vdot']} ({pred_data['vdot_label']})")

    print("9. ATL/CTL real Garmin...")
    atl_ctl_data = load_atl_ctl()
    print(f"   {len(atl_ctl_data)} días con datos ATL/CTL")

    print("10. AEI (Aerobic Efficiency Index)...")
    aei_data = compute_aei(acts)
    print(f"    {len(aei_data)} sesiones running últimos 90d con AEI")

    print("11. Distribución TE (28 días)...")
    te_dist = compute_te_distribution(acts)
    print(f"    Base {te_dist['base']} · Tempo {te_dist['tempo']} · Calidad {te_dist['quality']} · Rec {te_dist['recovery']}")

    print("12. Generando HTML...")
    html = generate_html(acts, act_stats, load_data, pred_data, vo2_hist, profile, sleep,
                         atl_ctl_data=atl_ctl_data, aei_data=aei_data, te_dist=te_dist,
                         training_history=th)

    out = os.path.join(BASE, 'dashboard.html')
    with open(out,'w',encoding='utf-8') as f: f.write(html)
    sz = os.path.getsize(out)//1024
    print(f"\n✅ {out} ({sz} KB)")
    print(f"   Datos: {act_stats['total_count']} actividades · {act_stats['first_date']} → {act_stats['last_date']}")
    print(f"   VDOT: {pred_data['vdot']} | VO₂Max: {pred_data['current_vo2max']:.0f}")
    print(f"   Estado: {load_data['current'].get('status','')} | Carga: {load_data['current'].get('load',0)}")

    # Copiar a vercel-site/ para deploy
    vercel_dir = os.path.join(BASE, 'vercel-site')
    if os.path.isdir(vercel_dir):
        dest = os.path.join(vercel_dir, 'index.html')
        shutil.copy(out, dest)
        print(f"   📂 Copiado a vercel-site/index.html")

    print(f"\n→ open '{out}'")

if __name__ == '__main__':
    main()
