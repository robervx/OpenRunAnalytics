#!/usr/bin/env python3
"""
analyze_runner_profile.py
Bloques A+B+C+F de la auditoria "Perfil del corredor": huella de ritmo/cadencia,
rendimiento por franja horaria y afinidad tipo-de-sesion x hora.
Lee activities_master.csv (ya debe incluir start_time/hour/avg_cadence -- ver
Bloque 0). Solo lectura de datos + agregados; no escribe en el CSV.

Reusa definiciones ya documentadas en docs/METODOLOGIA_KPIS.md:
  - AEI (KPI 5): velocidad_m_min / FC_media
  - Bandas de Training Effect (KPI 6) para clasificar tipo de sesion
"""
import csv
import os
import statistics as st
from collections import defaultdict

BASE = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(BASE, 'activities_master.csv')

HOUR_BUCKETS = [
    ('Madrugada (0-6h)', range(0, 6)),
    ('Mañana (6-11h)', range(6, 11)),
    ('Mediodía (11-14h)', range(11, 14)),
    ('Tarde (14-19h)', range(14, 19)),
    ('Noche (19-24h)', range(19, 24)),
]


def bucket_for_hour(h):
    for name, rng in HOUR_BUCKETS:
        if h in rng:
            return name
    return 'Sin clasificar'


def session_type(te_aer, te_an):
    if te_aer is None:
        return None
    if te_an is not None and te_an >= 2.0:
        return 'Intervalos/VO2max'
    if te_aer >= 3.0:
        return 'Tempo/Umbral'
    return 'Rodaje/Base'


def to_float(v):
    try:
        return float(v) if v not in (None, '') else None
    except ValueError:
        return None


def load_rows():
    with open(CSV_PATH, encoding='utf-8') as f:
        return list(csv.DictReader(f))


def main():
    rows = load_rows()
    print(f"Filas totales: {len(rows)}")

    runs = [r for r in rows if r['sport'] == 'running']
    print(f"Running: {len(runs)}")

    # ---- Bloque F: filtros de calidad de dato ----
    clean = []
    discarded = defaultdict(int)
    for r in runs:
        pace = to_float(r['pace_min_km'])
        dist = to_float(r['distance_km'])
        cad = to_float(r['avg_cadence'])
        if not pace or pace < 2.5 or pace > 12.0:
            discarded['pace fuera de rango (<2:30 o >12:00/km)'] += 1
            continue
        if not dist or dist < 0.5:
            discarded['distancia < 500m'] += 1
            continue
        if cad and (cad * 2 < 120 or cad * 2 > 230):
            discarded['cadencia implausible (<120 o >230 spm doblada)'] += 1
            continue
        clean.append(r)

    print(f"\n--- Bloque F: calidad de dato ---")
    print(f"Running válidas tras filtrar: {len(clean)} ({len(runs)-len(clean)} descartadas)")
    for k, v in discarded.items():
        print(f"  descartadas por {k}: {v}")

    # ---- Bloque A: huella de ritmo y cadencia ----
    print(f"\n--- Bloque A: huella de ritmo y cadencia ---")
    paces = [to_float(r['pace_min_km']) for r in clean]
    cads = [to_float(r['avg_cadence']) * 2 for r in clean if to_float(r['avg_cadence'])]
    print(f"Pace medio: {st.mean(paces):.2f} min/km (mediana {st.median(paces):.2f}, desv {st.pstdev(paces):.2f})")
    print(f"Cadencia media (spm, doblada): {st.mean(cads):.1f} (mediana {st.median(cads):.1f}, desv {st.pstdev(cads):.1f})")

    # cadencia por año (tendencia)
    by_year = defaultdict(list)
    for r in clean:
        cad = to_float(r['avg_cadence'])
        if cad:
            by_year[r['year']].append(cad * 2)
    print("\nCadencia media por año:")
    for y in sorted(by_year.keys()):
        vals = by_year[y]
        print(f"  {y}: {st.mean(vals):.1f} spm (n={len(vals)})")

    # relación cadencia vs pace (percentiles de pace)
    paired = [(to_float(r['pace_min_km']), to_float(r['avg_cadence']) * 2)
              for r in clean if to_float(r['avg_cadence'])]
    paired.sort(key=lambda x: x[0])
    n = len(paired)
    print("\nCadencia media por quintil de ritmo (de más rápido a más lento):")
    for i in range(5):
        chunk = paired[i*n//5:(i+1)*n//5]
        if chunk:
            avg_pace = st.mean(p for p, _ in chunk)
            avg_cad = st.mean(c for _, c in chunk)
            print(f"  Q{i+1} pace~{avg_pace:.2f} min/km -> cadencia {avg_cad:.1f} spm (n={len(chunk)})")

    # ---- Bloque B: rendimiento por franja horaria ----
    print(f"\n--- Bloque B: rendimiento por franja horaria (AEI = KPI 5 de METODOLOGIA_KPIS.md) ---")
    by_bucket = defaultdict(list)
    for r in clean:
        h = to_float(r['hour'])
        if h is None:
            continue
        hr = to_float(r['avg_hr'])
        speed = to_float(r['avg_speed_ms'])
        if not hr or not speed:
            continue
        aei = (speed * 60.0) / hr
        by_bucket[bucket_for_hour(int(h))].append({
            'aei': aei, 'pace': to_float(r['pace_min_km']), 'hr': hr,
            'cad': to_float(r['avg_cadence']),
        })

    order = [b[0] for b in HOUR_BUCKETS]
    for b in order:
        items = by_bucket.get(b, [])
        if not items:
            print(f"  {b}: sin datos suficientes")
            continue
        aeis = [i['aei'] for i in items]
        paces_b = [i['pace'] for i in items]
        hrs = [i['hr'] for i in items]
        print(f"  {b}: n={len(items)} | AEI medio={st.mean(aeis):.3f} | "
              f"pace medio={st.mean(paces_b):.2f} min/km | FC media={st.mean(hrs):.0f} bpm")

    # ---- Bloque C: afinidad tipo de sesión x franja horaria ----
    print(f"\n--- Bloque C: tipo de sesión x franja horaria (bandas TE de KPI 6) ---")
    cross = defaultdict(lambda: defaultdict(list))
    te_coverage = 0
    for r in clean:
        te_aer = to_float(r['training_effect'])
        te_an = to_float(r['anaerobic_te'])
        if te_aer is None:
            continue
        te_coverage += 1
        h = to_float(r['hour'])
        if h is None:
            continue
        b = bucket_for_hour(int(h))
        typ = session_type(te_aer, te_an)
        hr = to_float(r['avg_hr'])
        speed = to_float(r['avg_speed_ms'])
        aei = (speed * 60.0) / hr if (hr and speed) else None
        cross[typ][b].append(aei)

    print(f"Actividades con Training Effect registrado: {te_coverage}/{len(clean)} "
          f"({te_coverage/len(clean)*100:.0f}%)")
    for typ in ['Rodaje/Base', 'Tempo/Umbral', 'Intervalos/VO2max']:
        print(f"\n  {typ}:")
        for b in order:
            vals = [v for v in cross[typ].get(b, []) if v is not None]
            if vals:
                print(f"    {b}: n={len(vals)} | AEI medio={st.mean(vals):.3f}")
            else:
                print(f"    {b}: n=0")


if __name__ == '__main__':
    main()
