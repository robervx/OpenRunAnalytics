"""
Vercel Serverless Function — /api/sync
Lee actividades y wellness recientes desde Intervals.icu y las devuelve en el
shape que ya consume el frontend (applyLiveData en index.html).

Sustituye al login directo contra Garmin Connect (garminconnect), que Garmin
empezó a bloquear con 429 "Too Many Requests" en su SSO: cada invocación de
esta función hacía un login completo nuevo desde una IP de datacenter de
Vercel, y Garmin lo trataba como abuso. Intervals.icu usa API key fija
(sin login interactivo), por eso no tiene ese problema.
"""
from http.server import BaseHTTPRequestHandler
import json, os, warnings
from datetime import date, timedelta
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from base64 import b64encode

BASE = "https://intervals.icu/api/v1/athlete/0"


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


def intervals_to_cache(act: dict) -> dict | None:
    st = act.get('start_date_local') or act.get('start_date')
    if not st:
        return None
    elapsed = float(act.get('elapsed_time') or act.get('moving_time') or 0)
    if elapsed < 60:
        return None
    dist_m = float(act.get('distance') or 0)
    avg_speed = dist_m / elapsed if elapsed > 0 else 0
    return {
        'start_time':      st[:19],
        'sport':           normalize_sport(act.get('type')),
        'distance_m':      round(dist_m, 1),
        'elapsed_s':       round(elapsed, 1),
        'moving_s':        round(float(act.get('moving_time') or elapsed), 1),
        'avg_hr':          act.get('average_heartrate') or act.get('icu_average_hr'),
        'max_hr':          act.get('max_heartrate'),
        'calories':        act.get('calories'),
        'ascent_m':        act.get('total_elevation_gain'),
        # Garmin's Training Effect no existe en Intervals.icu; no usado por
        # el frontend de todas formas (ver applyLiveData en index.html).
        'training_effect': None,
        'anaerobic_te':    None,
        'avg_speed_ms':    round(avg_speed, 4),
        'source':          'intervals',
    }


def _intervals_get(path: str, api_key: str, params: dict | None = None) -> list | dict:
    url = f"{BASE}{path}"
    if params:
        url += "?" + urlencode(params)
    auth = b64encode(f"API_KEY:{api_key}".encode()).decode()
    req = Request(url, headers={
        "Authorization": f"Basic {auth}",
        "User-Agent": "LimitePersonalRober/1.0 (+https://limite-personal-rober.vercel.app)",
    })
    with urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode())


# Clasificación aproximada TSB (ver KPIs_Entrenamiento_Lab.md KPI 3), ya que
# Intervals no tiene el concepto de "training status" categórico de Garmin.
def status_from_tsb(tsb: float) -> str:
    if tsb > 25:   return 'DETRAINING'
    if tsb > 10:   return 'PEAKING'
    if tsb > -5:   return 'PRODUCTIVE'
    if tsb > -10:  return 'MAINTAINING'
    return 'OVERREACHING'


class handler(BaseHTTPRequestHandler):

    def log_message(self, *args):
        pass  # silencia logs del servidor

    # ── CORS preflight ──────────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    # ── Sync endpoint ───────────────────────────────────────────────
    def do_POST(self):
        token = self.headers.get('X-Sync-Token', '')
        expected = os.environ.get('SYNC_TOKEN', '')
        if not expected or token != expected:
            return self._json(401, {'error': 'Token inválido'})

        api_key = os.environ.get('INTERVALS_API_KEY', '')
        if not api_key:
            return self._json(500, {'error': 'INTERVALS_API_KEY no configurada en Vercel'})

        end_d = date.today()
        start_d = end_d - timedelta(days=30)

        try:
            raw_acts = _intervals_get(
                "/activities", api_key,
                {"oldest": str(start_d), "newest": str(end_d)},
            )
        except Exception as e:
            return self._json(502, {'error': f'Error leyendo actividades de Intervals.icu: {e}'})

        activities = [a for a in (intervals_to_cache(x) for x in raw_acts) if a]

        # Wellness de hoy: vo2max + ctl/atl para derivar un "training status" aproximado
        vo2max = None
        training_status = {}
        try:
            wellness = _intervals_get(f"/wellness/{end_d}", api_key)
            if isinstance(wellness, dict):
                v = wellness.get('vo2max') or wellness.get('icu_vo2max')
                vo2max = float(v) if v else None
                ctl = wellness.get('ctl') or wellness.get('icu_ctl')
                atl = wellness.get('atl') or wellness.get('icu_atl')
                if ctl is not None and atl is not None:
                    tsb = float(ctl) - float(atl)
                    training_status = {
                        'status': status_from_tsb(tsb),
                        'load': float(atl),
                        'load_min': None,
                        'load_max': None,
                    }
        except Exception:
            pass  # wellness es best-effort; las actividades son lo importante

        self._json(200, {
            'activities':      activities,
            'count':           len(activities),
            'training_status': training_status,
            'vo2max':          vo2max,
            'synced_at':       str(end_d),
            'range':           f'{start_d} → {end_d}',
        })

    # ── Helpers ─────────────────────────────────────────────────────
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin',  '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, X-Sync-Token')

    def _json(self, status: int, data: dict):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',   'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)
