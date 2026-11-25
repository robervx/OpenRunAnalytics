#!/usr/bin/env python3
"""
Sube el "Plan 10K Ibercaja 2027 — Sub-39" (Plan_10K_Ibercaja_2027_actualizado_24nov.md)
a Intervals.icu como eventos de calendario (NOTE/WORKOUT).

Idempotente: cada evento tiene un external_id estable (PLAN_PREFIX + fecha + slug).
Antes de cargar, borra cualquier evento previo con ese mismo prefijo en el rango
gestionado, para poder relanzar el script sin duplicar si se corrige algo.

La API key se pide por getpass en este terminal: nunca se escribe en un archivo
ni se comparte fuera de esta máquina. No hace nada hasta que escribas la frase
de confirmación.

Uso:
    python3 upload_plan_10k_ibercaja.py
"""
from __future__ import annotations

import getpass
import json
import sys
from datetime import date, timedelta
from typing import Any

import requests

BASE = "https://intervals.icu/api/v1/athlete/0"
PROFILE_URL = BASE
LIST_URL = f"{BASE}/events"
UPLOAD_URL = f"{BASE}/events/bulk?upsert=true"
DELETE_URL = f"{BASE}/events/bulk-delete"

PLAN_PREFIX = "aip-10kibercaja2027"
MANAGE_FROM = date(2026, 11, 16)
RACE_DAY = date(2027, 1, 10)
DEFAULT_TIME = "07:00:00"  # el plan original no especifica hora; ajustable a mano después


def iso_local(day: date, time_str: str = DEFAULT_TIME) -> str:
    return f"{day.isoformat()}T{time_str}"


def eid(day: date, slug: str) -> str:
    return f"{PLAN_PREFIX}-{day.isoformat()}-{slug}"


def note(day: date, name: str, description: str, slug: str, color: str = "gray") -> dict[str, Any]:
    return {
        "category": "NOTE",
        "start_date_local": iso_local(day),
        "name": name,
        "description": description,
        "color": color,
        "external_id": eid(day, slug),
    }


def run(day: date, name: str, description: str, slug: str) -> dict[str, Any]:
    return {
        "category": "WORKOUT",
        "start_date_local": iso_local(day),
        "type": "Run",
        "name": name,
        "description": description,
        "target": "PACE",
        "external_id": eid(day, slug),
    }


def build_plan() -> list[dict[str, Any]]:
    e: list[dict[str, Any]] = []

    e.append(note(
        date(2026, 11, 16),
        "RECUPERACIÓN tras 30K Sagunt",
        "Lunes-martes sin carrera. Caminar y movilidad sin dolor. Tras 30 km, el buen estado "
        "subjetivo no elimina la fatiga mecánica. Si dolor localizado de antepié al caminar o "
        "al ponerse de puntillas, NO correr y consultar. No compensar sesiones.",
        "recovery-sagunt",
    ))
    e.append(run(
        date(2026, 11, 19),
        "Reentrada 30' muy fácil",
        "- 30m 5:50-5:15/km Pace\n\n"
        "SOLO si gemelo y antepié están asintomáticos al caminar. RPE 2–3/10. Si hay dolor, "
        "sustituir por descanso/caminar.",
        "reentrada-30",
    ))
    e.append(run(
        date(2026, 11, 22),
        "Aeróbico 45' suave",
        "- 45m 5:35-5:00/km Pace\n\n"
        "Solo si el jueves no provocó molestias en las 24–48 h posteriores. RPE 3/10. Sin "
        "progresión final.",
        "aerobico-45",
    ))
    e.append(run(
        date(2026, 11, 24),
        "Reactivación · 3–4 × 6' controlados",
        "- 15m 5:30-5:00/km Pace\n\n3x (4.ª repetición opcional)\n- 6m 4:15-4:10/km Pace\n"
        "- 2m 5:50-5:10/km Pace\n\n- 10m 5:35-5:05/km Pace\n\n"
        "RPE 5–6/10. Cuarta repetición solo si el tercer bloque sigue cómodo, sin molestias y "
        "sin aumento marcado del esfuerzo. No acelerar para terminar. Conversación entrecortada, "
        "no buscar el límite. Si duermes muy mal o hay dolor: 35' fácil en su lugar.",
        "reactivacion-3-4x6",
    ))
    e.append(run(
        date(2026, 11, 26),
        "Aeróbico 40' + 4 progresivos",
        "- 40m 5:30-4:55/km Pace\n\n4x\n- 15s progressive\n- 1m 5:50-5:10/km Pace\n\n"
        "RPE 3–4/10. Progresivos ágiles, no sprints; eliminar si el gemelo está cargado.",
        "aerobico-40-4prog",
    ))
    e.append(run(
        date(2026, 11, 28),
        "OPCIONAL · Rodaje extra 30' fácil",
        "- 30m 5:30-4:55/km Pace\n\n"
        "4.º día SOLO con buen descanso y recuperación. Omitir sin compensar.",
        "opcional-30",
    ))
    e.append(run(
        date(2026, 11, 29),
        "Aeróbico 65'",
        "- 65m 5:30-4:55/km Pace\n\nRPE 3–4/10. Terreno llano, sin final fuerte.",
        "aerobico-65",
    ))
    e.append(run(
        date(2026, 12, 1),
        "Umbral · 5×4'",
        "- 15m 5:30-5:00/km Pace\n\n5x\n- 4m 4:03-3:58/km Pace\n- 2m 5:50-5:10/km Pace\n\n"
        "- 10m 5:35-5:05/km Pace\n\nRPE 6–7/10, homogeneidad. Si se dispara el esfuerzo, parar "
        "en 4 repeticiones.",
        "umbral-5x4",
    ))
    e.append(run(
        date(2026, 12, 3),
        "Aeróbico 45'",
        "- 45m 5:30-4:55/km Pace\n\nRPE 3/10. Sin final progresivo.",
        "aerobico-45b",
    ))
    e.append(run(
        date(2026, 12, 5),
        "OPCIONAL · Rodaje extra 35'",
        "- 35m 5:30-4:55/km Pace\n\nOmitir si fatiga o sueño insuficiente. Nada de HYROX intenso.",
        "opcional-35",
    ))
    e.append(run(
        date(2026, 12, 6),
        "Aeróbico 75'",
        "- 75m 5:30-4:55/km Pace\n\nRPE 3–4/10. Si hay carga de gemelo o antepié, reducir a 60'.",
        "aerobico-75",
    ))
    e.append(run(
        date(2026, 12, 8),
        "10K específico · 4×1.000 m",
        "- 18m 5:30-5:00/km Pace\n\n3x\n- 15s progressive\n- 1m 5:50-5:10/km Pace\n\n4x\n"
        "- 1km 4:00-3:56/km Pace\n- 2m 5:50-5:10/km Pace\n\n- 12m 5:35-5:05/km Pace\n\n"
        "RPE 7/10, acabar con margen. No son series a tope. Si no hay recuperación, 3 repeticiones.",
        "especifico-4x1000",
    ))
    e.append(run(
        date(2026, 12, 10),
        "Aeróbico 45' + 4 progresivos",
        "- 45m 5:30-4:55/km Pace\n\n4x\n- 20s progressive\n- 1m 5:50-5:10/km Pace\n\n"
        "Progresivos fluidos, no esprintar. Omitir si hay molestias.",
        "aerobico-45-4prog",
    ))
    e.append(run(
        date(2026, 12, 12),
        "OPCIONAL · Rodaje extra 30–35'",
        "- 35m 5:30-4:55/km Pace\n\nSolo si no interfiere con la tirada del domingo.",
        "opcional-30-35",
    ))
    e.append(run(
        date(2026, 12, 13),
        "Aeróbico 75–80'",
        "- 78m 5:30-4:55/km Pace\n\nRPE 3–4/10. Máximo orientativo 80', no perseguir kilómetros.",
        "aerobico-75-80",
    ))
    e.append(run(
        date(2026, 12, 15),
        "Subumbral · 3×8' (reducible a 2)",
        "- 15m 5:30-5:00/km Pace\n\n3x\n- 8m 4:10-4:05/km Pace\n- 2m 5:50-5:10/km Pace\n\n"
        "- 10m 5:35-5:05/km Pace\n\nSemana de test 5K: RPE 5–6/10, SIN fatigar. Si hay "
        "sueño/fatiga, hacer 2×8' o 35' fácil.",
        "subumbral-3x8",
    ))
    e.append(run(
        date(2026, 12, 17),
        "Aeróbico 35–40'",
        "- 38m 5:30-4:55/km Pace\n\nRPE 3/10. Preparar test, no acumular fatiga.",
        "aerobico-35-40",
    ))
    e.append(note(
        date(2026, 12, 19),
        "Descanso antes del test 5K",
        "No cuarto rodaje esta semana. Sueño, hidratación, recuperación.",
        "descanso-pretest",
    ))
    e.append(run(
        date(2026, 12, 20),
        "TEST 5K · calibración sub-39",
        "- 18m 5:30-5:00/km Pace\n\n4x\n- 20s progressive\n- 1m 5:50-5:10/km Pace\n\n"
        "- 5km 4:05-3:35/km Pace\n\n- 12m 5:35-5:05/km Pace\n\n5K fuerte y regular, sin salir "
        "desbocado. Registrar tiempo, parciales, RPE, sueño y condiciones. Rangos orientativos: "
        "≤18:45 muy favorable; 18:46–19:05 favorable con reservas; >19:05 reevaluar. No es una "
        "equivalencia matemática exacta con 10K.",
        "test5k",
    ))
    e.append(run(
        date(2026, 12, 22),
        "Aeróbico 40' post-test",
        "- 40m 5:30-4:55/km Pace\n\nSi quedan agujetas del test, descanso o 25' regenerativos.",
        "aerobico-40-posttest",
    ))
    e.append(run(
        date(2026, 12, 24),
        "10K específico · 5×1.000 m",
        "- 18m 5:30-5:00/km Pace\n\n5x\n- 1km 3:57-3:52/km Pace\n- 2m 5:50-5:10/km Pace\n\n"
        "- 12m 5:35-5:05/km Pace\n\nRPE 7–8/10, ritmo controlado. Si test 5K no respalda objetivo "
        "o estás cansado, bajar ritmo a 4:00–4:05/km y/o hacer 4 repeticiones.",
        "especifico-5x1000",
    ))
    e.append(run(
        date(2026, 12, 26),
        "OPCIONAL · Rodaje extra 30'",
        "- 30m 5:30-4:55/km Pace\n\nOpcional por agenda navideña y recuperación. Omitir sin "
        "compensar.",
        "opcional-30b",
    ))
    e.append(run(
        date(2026, 12, 27),
        "Aeróbico 70'",
        "- 70m 5:30-4:55/km Pace\n\nRPE 3–4/10. No más volumen por el hecho de tener tiempo.",
        "aerobico-70",
    ))
    e.append(run(
        date(2026, 12, 29),
        "Específico 10K · 3×2.000 m",
        "- 18m 5:30-5:00/km Pace\n\n3x\n- 2km 4:00-3:56/km Pace\n- 2m30s 5:50-5:10/km Pace\n\n"
        "- 12m 5:35-5:05/km Pace\n\nSesión clave. RPE 7–8/10, control del tercer bloque. Si "
        "ritmo 3:56–4:00 es insostenible, ajustar objetivo de carrera.",
        "especifico-3x2000",
    ))
    e.append(run(
        date(2026, 12, 31),
        "Aeróbico 40' + 4 progresivos",
        "- 40m 5:30-4:55/km Pace\n\n4x\n- 20s progressive\n- 1m 5:50-5:10/km Pace\n\n"
        "No competir en los progresivos. Si mala noche, 30' suaves.",
        "aerobico-40-4prog-b",
    ))
    e.append(run(
        date(2027, 1, 2),
        "OPCIONAL · Rodaje extra 30'",
        "- 30m 5:30-4:55/km Pace\n\nOpcional, siempre a RPE 3/10.",
        "opcional-30c",
    ))
    e.append(run(
        date(2027, 1, 3),
        "Aeróbico 60'",
        "- 60m 5:30-4:55/km Pace\n\nSin final rápido. Empezamos a reducir fatiga.",
        "aerobico-60",
    ))
    e.append(note(
        date(2027, 1, 4),
        "SEMANA DE CARRERA · reducir fatiga",
        "Nada de HYROX duro ni fuerza con agujetas. Priorizar sueño, hidratación y llegar fresco.",
        "semana-carrera",
        "orange",
    ))
    e.append(run(
        date(2027, 1, 5),
        "Afinamiento · 3×1.000 m",
        "- 15m 5:30-5:00/km Pace\n\n3x\n- 1km 3:56-3:53/km Pace\n- 2m30s 5:50-5:10/km Pace\n\n"
        "- 10m 5:35-5:05/km Pace\n\nRPE máximo 7/10. Debes terminar con ganas de otra "
        "repetición. No es un test.",
        "afinamiento-3x1000",
    ))
    e.append(run(
        date(2027, 1, 7),
        "Rodaje fácil 30–35'",
        "- 33m 5:30-4:55/km Pace\n\nRPE 2–3/10. Sin fatiga residual.",
        "facil-30-35",
    ))
    e.append(note(
        date(2027, 1, 9),
        "Descanso precompetición",
        "Preparar material y desayuno. Opcional paseo/movilidad, sin necesidad de correr.",
        "descanso-precompeticion",
    ))
    e.append(run(
        date(2027, 1, 10),
        "10K IBERCAJA · objetivo sub-39'",
        "- 15m 5:30-5:00/km Pace\n\n4x\n- 15s progressive\n- 1m 5:50-5:10/km Pace\n\n"
        "- 10km 3:58-3:50/km Pace\n\n- 10m 5:35-5:05/km Pace\n\nObjetivo <39:00 = 3:54/km. "
        "Estrategia orientativa si el test lo avala: km 1–2 3:56–3:58; km 3–7 3:53–3:55; km 8–10 "
        "competir. Si las sensaciones o test no avalan 39', ajustar. Calentamiento y vuelta a la "
        "calma fuera del tiempo oficial de carrera.",
        "carrera-10k",
    ))

    return e


def get_existing_plan_events(api_key: str) -> list[dict[str, Any]]:
    r = requests.get(
        LIST_URL,
        params={"oldest": MANAGE_FROM.isoformat(), "newest": RACE_DAY.isoformat()},
        auth=("API_KEY", api_key),
        timeout=60,
    )
    r.raise_for_status()
    data = r.json()
    return [
        ev for ev in data
        if isinstance(ev.get("external_id"), str) and ev["external_id"].startswith(PLAN_PREFIX)
    ]


def main() -> int:
    events = build_plan()
    print("PLAN 10K IBERCAJA 2027 — SUB-39")
    print("=" * 60)
    print(f"Periodo gestionado: {MANAGE_FROM} -> {RACE_DAY}")
    print(f"Eventos/notas a crear: {len(events)}")
    print(f"Hora por defecto usada (el plan no especificaba): {DEFAULT_TIME}")
    print()

    api_key = getpass.getpass("Pega tu API Key de Intervals.icu: ").strip()
    if not api_key:
        print("Cancelado: API key vacía.")
        return 1

    try:
        profile = requests.get(PROFILE_URL, auth=("API_KEY", api_key), timeout=30)
        profile.raise_for_status()
        print(f"Autenticado como: {profile.json().get('name')}")
    except requests.RequestException as exc:
        print(f"Error leyendo perfil: {exc}", file=sys.stderr)
        return 1

    try:
        old = get_existing_plan_events(api_key)
    except requests.RequestException as exc:
        print(f"Error leyendo calendario: {exc}", file=sys.stderr)
        if getattr(exc, "response", None) is not None:
            print(exc.response.text, file=sys.stderr)
        return 1

    print(f"Eventos previos de este plan detectados en el periodo: {len(old)}")
    if old:
        print("Se eliminarán antes de cargar, para evitar duplicados.")
    print()

    confirm = input("Escribe APLICAR PLAN 10K IBERCAJA para continuar: ").strip()
    if confirm != "APLICAR PLAN 10K IBERCAJA":
        print("Operación cancelada.")
        return 0

    try:
        if old:
            payload = [{"id": ev["id"]} for ev in old if ev.get("id") is not None]
            if payload:
                d = requests.put(
                    DELETE_URL,
                    auth=("API_KEY", api_key),
                    headers={"Content-Type": "application/json"},
                    data=json.dumps(payload).encode("utf-8"),
                    timeout=60,
                )
                d.raise_for_status()
                print(f"Borrado previo completado: {d.text}")

        r = requests.post(
            UPLOAD_URL,
            auth=("API_KEY", api_key),
            headers={"Content-Type": "application/json"},
            data=json.dumps(events, ensure_ascii=False).encode("utf-8"),
            timeout=90,
        )
        r.raise_for_status()
        result = r.json()
    except requests.RequestException as exc:
        print(f"Error al actualizar Intervals.icu: {exc}", file=sys.stderr)
        if getattr(exc, "response", None) is not None:
            print(exc.response.text, file=sys.stderr)
        return 1

    print(f"Correcto: {len(result)} eventos/notas creados.")
    print("Revisa el calendario en intervals.icu desde el 16/11/2026.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
