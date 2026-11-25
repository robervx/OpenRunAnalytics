#!/usr/bin/env python3
"""
sync_garmin.py — Sincronización automática con Garmin Connect API
================================================================
Descarga actividades nuevas, VO₂Max y carga de entrenamiento desde
Garmin Connect, actualiza activities_cache.json y regenera el dashboard.

USO:
  python3 sync_garmin.py                  # sincroniza desde último dato
  python3 sync_garmin.py --days 30        # fuerza los últimos 30 días
  python3 sync_garmin.py --full           # regenera dashboard sin fetch
  python3 sync_garmin.py --login          # renueva sesión (si caduca)

CONFIGURACIÓN (primera vez):
  Crea el archivo .garmin_credentials con:
    EMAIL=tu@email.com
    PASSWORD=tupassword
  O bien exporta las variables de entorno:
    export GARMIN_EMAIL=tu@email.com
    export GARMIN_PASSWORD=tupassword
"""
import os, sys, json, math, datetime, argparse, subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
CACHE     = BASE / 'activities_cache.json'
CREDS     = BASE / '.garmin_credentials'
TOKENS    = BASE / '.garmin_tokens'    # garth OAuth token cache
DASHBOARD = BASE / 'build_dashboard.py'
SYNC_LOG  = BASE / 'sync_log.json'

# ─────────────────────────────────────────────────────────────────────────────
# CREDENCIALES
# ─────────────────────────────────────────────────────────────────────────────
def load_credentials():
    """Lee credenciales desde .garmin_credentials o variables de entorno."""
    email    = os.environ.get('GARMIN_EMAIL')
    password = os.environ.get('GARMIN_PASSWORD')

    if not email and CREDS.exists():
        for line in CREDS.read_text().splitlines():
            if '=' in line:
                k, v = line.split('=', 1)
                if k.strip() == 'EMAIL':    email    = v.strip()
                if k.strip() == 'PASSWORD': password = v.strip()

    if not email or not password:
        print("\n❌ No se encontraron credenciales.")
        print("   Crea el archivo .garmin_credentials con:")
        print("     EMAIL=tu@email.com")
        print("     PASSWORD=tupassword")
        print("   O exporta GARMIN_EMAIL y GARMIN_PASSWORD como variables de entorno.\n")
        sys.exit(1)

    return email, password

# ─────────────────────────────────────────────────────────────────────────────
# LOGIN CON TOKEN CACHE
# ─────────────────────────────────────────────────────────────────────────────
def get_client():
    """Devuelve cliente Garmin autenticado. Reutiliza token si está vigente."""
    import warnings
    warnings.filterwarnings('ignore')   # silencia urllib3/OpenSSL warnings

    from garminconnect import Garmin

    email, password = load_credentials()
    client = Garmin(email, password, is_cn=False)

    # Intentar cargar token guardado (evita relogin cada ejecución)
    token_dir = TOKENS
    if token_dir.exists():
        try:
            client.login(tokenstore=str(token_dir))
            print("  ✅ Sesión reutilizada (OAuth token)")
            return client
        except Exception:
            print("  ⚠️  Token expirado, reautenticando...")

    # Login con usuario/contraseña
    try:
        client.login()
        # Guardar token para próximas ejecuciones
        token_dir.mkdir(exist_ok=True)
        client.garth.dump(str(token_dir))
        print("  ✅ Login correcto — token guardado")
    except Exception as e:
        print(f"  ❌ Error de login: {e}")
        sys.exit(1)

    return client

# ─────────────────────────────────────────────────────────────────────────────
# NORMALIZACIÓN DE ACTIVIDADES
# ─────────────────────────────────────────────────────────────────────────────
def normalize_sport(act):
    """Convierte el activityType de Garmin API a nuestro esquema."""
    t = str(act.get('activityType', {}).get('typeKey', 'other')).lower()
    if any(k in t for k in ['running', 'trail_running', 'track_running', 'treadmill']):
        if 'trail' in t:  return 'trail_running'
        if 'treadmill' in t: return 'treadmill_running'
        return 'running'
    if any(k in t for k in ['cycling', 'indoor_cycling', 'virtual_ride', 'road_biking']):
        if 'indoor' in t or 'virtual' in t: return 'indoor_cycling'
        return 'cycling'
    if 'swimming' in t or 'lap_swimming' in t:
        return 'lap_swimming'
    if any(k in t for k in ['strength', 'fitness', 'gym', 'training']):
        return 'strength_training'
    if 'walking' in t or 'hiking' in t:
        return 'walking'
    return 'other'

def garmin_act_to_cache(act):
    """Convierte una actividad de la API al formato de activities_cache.json."""
    start_raw = act.get('startTimeLocal') or act.get('startTimeGMT', '')
    if not start_raw: return None

    # Parsear timestamp
    try:
        dt = datetime.datetime.strptime(start_raw[:19], '%Y-%m-%d %H:%M:%S')
        start_time = dt.strftime('%Y-%m-%dT%H:%M:%S')
    except Exception:
        return None

    dist_m   = act.get('distance') or 0          # API devuelve metros directamente
    elapsed  = act.get('duration') or 0           # segundos
    moving   = act.get('movingDuration') or elapsed

    if elapsed < 60: return None                  # actividades muy cortas: ignorar

    sport    = normalize_sport(act)
    sub_sport = str(act.get('activityType', {}).get('typeKey', '')).lower()

    avg_speed = act.get('averageSpeed') or 0      # m/s

    return {
        'start_time': start_time,
        'sport':      sport,
        'sub_sport':  sub_sport,
        'distance_m': round(float(dist_m), 1) if dist_m else None,
        'elapsed_s':  round(float(elapsed), 1),
        'moving_s':   round(float(moving), 1),
        'avg_hr':     act.get('averageHR'),
        'max_hr':     act.get('maxHR'),
        'avg_speed_ms': round(float(avg_speed), 4),
        'calories':   act.get('calories'),
        'ascent_m':   act.get('elevationGain'),
        'descent_m':  act.get('elevationLoss'),
        'training_effect': act.get('aerobicTrainingEffect'),
        'anaerobic_te':    act.get('anaerobicTrainingEffect'),
    }

# ─────────────────────────────────────────────────────────────────────────────
# SINCRONIZACIÓN DE ACTIVIDADES
# ─────────────────────────────────────────────────────────────────────────────
def sync_activities(client, start_date: str, end_date: str):
    """Descarga actividades en el rango dado y las añade al cache."""
    print(f"\n📥 Descargando actividades {start_date} → {end_date}...")

    # Cargar cache existente
    existing = []
    if CACHE.exists():
        with open(CACHE) as f:
            existing = json.load(f)

    existing_keys = {a['start_time'] for a in existing}

    # Fetch por páginas (límite 100 por llamada)
    new_acts = []
    start_dt = datetime.date.fromisoformat(start_date)
    end_dt   = datetime.date.fromisoformat(end_date)

    try:
        raw = client.get_activities_by_date(start_date, end_date)
        print(f"  API devolvió {len(raw)} actividades en el rango")
    except Exception as e:
        print(f"  ❌ Error fetching actividades: {e}")
        return 0

    added = 0
    for act in raw:
        parsed = garmin_act_to_cache(act)
        if not parsed: continue
        if parsed['start_time'] in existing_keys: continue
        new_acts.append(parsed)
        existing_keys.add(parsed['start_time'])
        added += 1

    if new_acts:
        all_acts = existing + new_acts
        all_acts.sort(key=lambda x: x['start_time'])
        with open(CACHE, 'w') as f:
            json.dump(all_acts, f, separators=(',', ':'))
        print(f"  ✅ {added} actividades nuevas añadidas → cache total: {len(all_acts)}")
    else:
        print(f"  ℹ️  Sin actividades nuevas")

    return added

# ─────────────────────────────────────────────────────────────────────────────
# SINCRONIZACIÓN VO₂MAX
# ─────────────────────────────────────────────────────────────────────────────
def sync_vo2max(client, start_date: str, end_date: str):
    """Actualiza MetricsMaxMetData con datos recientes de VO₂Max."""
    print("\n📥 Actualizando VO₂Max...")

    metrics_dir = BASE / 'DI_CONNECT' / 'DI-Connect-Metrics'
    live_file   = metrics_dir / 'MetricsMaxMetData_LIVE.json'

    # Rango de fechas: día a día (la API acepta fecha por fecha)
    start_dt = datetime.date.fromisoformat(start_date)
    end_dt   = datetime.date.fromisoformat(end_date)
    delta    = datetime.timedelta(days=7)

    records  = []
    cursor   = start_dt
    while cursor <= end_dt:
        date_str = cursor.strftime('%Y-%m-%d')
        try:
            data = client.get_max_metrics(date_str)
            if isinstance(data, list):
                for d in data:
                    if d.get('sport') == 'RUNNING' and d.get('vo2MaxValue', 0) > 0:
                        records.append({
                            'calendarDate': d.get('calendarDate', date_str),
                            'vo2MaxValue':  d['vo2MaxValue'],
                            'fitnessAge':   d.get('fitnessAge'),
                            'sport':        'RUNNING',
                        })
        except Exception:
            pass
        cursor += delta

    if records:
        # Cargar existentes y fusionar
        existing = []
        if live_file.exists():
            with open(live_file) as f:
                existing = json.load(f)
        existing_dates = {r['calendarDate'] for r in existing}
        new_recs = [r for r in records if r['calendarDate'] not in existing_dates]
        if new_recs:
            all_recs = sorted(existing + new_recs, key=lambda x: x['calendarDate'])
            with open(live_file, 'w') as f:
                json.dump(all_recs, f, separators=(',', ':'))
            print(f"  ✅ {len(new_recs)} registros VO₂Max nuevos guardados")
        else:
            print(f"  ℹ️  VO₂Max ya actualizado")
    else:
        print(f"  ℹ️  Sin datos VO₂Max nuevos")

# ─────────────────────────────────────────────────────────────────────────────
# SINCRONIZACIÓN TRAINING STATUS
# ─────────────────────────────────────────────────────────────────────────────
def sync_training_status(client, start_date: str, end_date: str):
    """Actualiza TrainingHistory con datos recientes de carga y estado."""
    print("\n📥 Actualizando Training Status...")

    metrics_dir = BASE / 'DI_CONNECT' / 'DI-Connect-Metrics'
    live_file   = metrics_dir / 'TrainingHistory_LIVE.json'

    start_dt = datetime.date.fromisoformat(start_date)
    end_dt   = datetime.date.fromisoformat(end_date)
    delta    = datetime.timedelta(days=1)

    records = []
    cursor  = start_dt
    while cursor <= end_dt:
        date_str = cursor.strftime('%Y-%m-%d')
        try:
            data = client.get_training_status(date_str)
            if isinstance(data, dict):
                load = (data.get('weeklyTrainingLoadSum') or
                        data.get('trainingLoad') or 0)
                status = (data.get('trainingStatus') or
                          data.get('trainingStatusPhrase') or '')
                if load or status:
                    records.append({
                        'calendarDate':        date_str,
                        'weeklyTrainingLoadSum': load,
                        'trainingStatus':       status,
                        'loadTunnelMin':        data.get('loadTunnelMin'),
                        'loadTunnelMax':        data.get('loadTunnelMax'),
                        'sport':                'RUNNING',
                    })
        except Exception:
            pass
        cursor += delta

    if records:
        existing = []
        if live_file.exists():
            with open(live_file) as f:
                existing = json.load(f)
        existing_dates = {r['calendarDate'] for r in existing}
        new_recs = [r for r in records if r['calendarDate'] not in existing_dates]
        if new_recs:
            all_recs = sorted(existing + new_recs, key=lambda x: x['calendarDate'])
            with open(live_file, 'w') as f:
                json.dump(all_recs, f, separators=(',', ':'))
            print(f"  ✅ {len(new_recs)} registros de carga nuevos guardados")
        else:
            print(f"  ℹ️  Training status ya actualizado")
    else:
        print(f"  ℹ️  Sin datos de training status en el rango")

# ─────────────────────────────────────────────────────────────────────────────
# SINCRONIZACIÓN ATL/CTL
# ─────────────────────────────────────────────────────────────────────────────
def sync_atl_ctl(client, start_date: str, end_date: str):
    """Descarga datos ATL/CTL/ACWR diarios desde Garmin Connect API."""
    print("\n📥 Actualizando ATL/CTL/ACWR...")

    metrics_dir = BASE / 'DI_CONNECT' / 'DI-Connect-Metrics'
    live_file   = metrics_dir / 'MetricsAcuteTrainingLoad_LIVE.json'

    start_dt = datetime.date.fromisoformat(start_date)
    end_dt   = datetime.date.fromisoformat(end_date)

    records = []
    cursor  = start_dt
    while cursor <= end_dt:
        date_str = cursor.strftime('%Y-%m-%d')
        try:
            # Try training readiness endpoint (includes ATL/CTL on some accounts)
            data = client.get_training_readiness(date_str)
            if isinstance(data, dict):
                atl = data.get('acuteLoad') or data.get('dailyTrainingLoadAcute')
                ctl = data.get('chronicLoad') or data.get('dailyTrainingLoadChronic')
                acwr = data.get('acuteChronicWorkloadRatio') or data.get('dailyAcuteChronicWorkloadRatio')
                if atl or ctl:
                    records.append({
                        'calendarDate': date_str,
                        'dailyTrainingLoadAcute': atl or 0,
                        'dailyTrainingLoadChronic': ctl or 0,
                        'dailyAcuteChronicWorkloadRatio': acwr or 0,
                        'acwrStatus': data.get('acwrStatus', ''),
                        'source': 'live_api',
                    })
        except Exception:
            pass
        cursor += datetime.timedelta(days=1)

    if records:
        existing = []
        if live_file.exists():
            try:
                with open(live_file) as f:
                    existing = json.load(f)
            except Exception:
                existing = []
        existing_dates = {r['calendarDate'] for r in existing}
        new_recs = [r for r in records if r['calendarDate'] not in existing_dates]
        if new_recs:
            all_recs = sorted(existing + new_recs, key=lambda x: x['calendarDate'])
            with open(live_file, 'w') as f:
                json.dump(all_recs, f, separators=(',', ':'))
            print(f"  ✅ {len(new_recs)} días ATL/CTL nuevos guardados")
        else:
            print(f"  ℹ️  ATL/CTL ya actualizado")
    else:
        print(f"  ℹ️  Sin datos ATL/CTL disponibles vía API")

# ─────────────────────────────────────────────────────────────────────────────
# LOG DE SINCRONIZACIÓN
# ─────────────────────────────────────────────────────────────────────────────
def read_last_sync():
    """Lee la fecha de la última sincronización exitosa."""
    if SYNC_LOG.exists():
        with open(SYNC_LOG) as f:
            log = json.load(f)
        return log.get('last_sync_date')
    # Si no hay log, usar la fecha más reciente del cache
    if CACHE.exists():
        with open(CACHE) as f:
            acts = json.load(f)
        if acts:
            return acts[-1]['start_time'][:10]
    return None

def write_sync_log(synced_until: str, added: int):
    log = {
        'last_sync_date': synced_until,
        'last_sync_ts':   datetime.datetime.now().isoformat(),
        'activities_added': added,
    }
    with open(SYNC_LOG, 'w') as f:
        json.dump(log, f, indent=2)

# ─────────────────────────────────────────────────────────────────────────────
# REGENERAR DASHBOARD
# ─────────────────────────────────────────────────────────────────────────────
def rebuild_dashboard():
    print("\n🔄 Regenerando dashboard...")
    result = subprocess.run(
        [sys.executable, str(DASHBOARD)],
        cwd=str(BASE), capture_output=True, text=True
    )
    if result.returncode == 0:
        print(result.stdout[-300:])
        print("  ✅ Dashboard actualizado")
    else:
        print("  ❌ Error regenerando dashboard:")
        print(result.stderr[-500:])
        return False
    return True

def deploy_to_vercel(no_open=False):
    """Sube vercel-site/ a Vercel y obtiene la URL de producción."""
    vercel_dir = BASE / 'vercel-site'
    if not vercel_dir.exists():
        print("  ⚠️  vercel-site/ no encontrado, saltando deploy")
        return

    print("\n🚀 Desplegando en Vercel...")
    # Buscar npx en rutas habituales
    npx = 'npx'
    for candidate in ['/usr/local/bin/npx', str(Path.home()/'.local/bin/npx'), 'npx']:
        if Path(candidate).exists() or candidate == 'npx':
            npx = candidate
            break

    result = subprocess.run(
        [npx, 'vercel', '--prod', '--yes'],
        cwd=str(vercel_dir), capture_output=True, text=True
    )
    if result.returncode == 0:
        # Extraer URL de producción del output
        url = None
        for line in (result.stdout + result.stderr).splitlines():
            if 'vercel.app' in line and ('Aliased' in line or 'Production' in line):
                parts = line.split()
                for p in parts:
                    if 'vercel.app' in p:
                        url = p.strip()
                        break
        if url:
            print(f"  ✅ Publicado en: {url}")
        else:
            print("  ✅ Deploy completado")
            print(result.stdout[-200:])
        if not no_open and url:
            subprocess.Popen(['open', url])
    else:
        print("  ❌ Error en deploy Vercel:")
        print((result.stdout + result.stderr)[-400:])

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description='Sincroniza Garmin Connect y regenera dashboard')
    parser.add_argument('--days',   type=int, default=None,
                        help='Número de días hacia atrás a sincronizar (default: desde último sync)')
    parser.add_argument('--full',   action='store_true',
                        help='Solo regenera el dashboard sin hacer fetch')
    parser.add_argument('--login',  action='store_true',
                        help='Fuerza relogin (borra token guardado)')
    parser.add_argument('--no-open', action='store_true',
                        help='No abre el navegador al terminar')
    parser.add_argument('--no-deploy', action='store_true',
                        help='No publica en Vercel (solo regenera HTML)')
    args = parser.parse_args()

    print("=" * 55)
    print("  🏃 Garmin Dashboard Sync")
    print("=" * 55)

    if args.full:
        ok = rebuild_dashboard()
        if ok: deploy_to_vercel(no_open=args.no_open)
        return

    # Borrar token si se pide relogin
    if args.login and TOKENS.exists():
        import shutil
        shutil.rmtree(TOKENS)
        print("  Token borrado — se pedirá nuevo login")

    today = datetime.date.today()

    # Determinar rango de fechas
    if args.days:
        start_date = str(today - datetime.timedelta(days=args.days))
    else:
        last = read_last_sync()
        if last:
            # Desde 2 días antes del último sync (por actividades tardías)
            start_dt = datetime.date.fromisoformat(last) - datetime.timedelta(days=2)
            start_date = str(start_dt)
            print(f"  Último sync: {last} → sincronizando desde {start_date}")
        else:
            # Primera vez: últimos 90 días
            start_date = str(today - datetime.timedelta(days=90))
            print(f"  Primera sync — últimos 90 días desde {start_date}")

    end_date = str(today)

    # Conectar
    print("\n🔑 Conectando con Garmin Connect...")
    client = get_client()

    # Sincronizar
    added = sync_activities(client, start_date, end_date)
    sync_vo2max(client, start_date, end_date)
    sync_training_status(client, start_date, end_date)
    sync_atl_ctl(client, start_date, end_date)

    # Guardar log
    write_sync_log(end_date, added)

    # Regenerar dashboard y publicar en Vercel
    ok = rebuild_dashboard()
    if ok and not args.no_deploy:
        deploy_to_vercel(no_open=args.no_open)

    print("\n" + "=" * 55)
    print(f"  ✅ Sync completado — {added} actividades nuevas")
    print(f"  🌐 https://limite-personal-rober.vercel.app")
    print("=" * 55)

if __name__ == '__main__':
    main()
