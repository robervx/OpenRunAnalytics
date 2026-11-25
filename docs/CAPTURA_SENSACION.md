# Captura de RPE y sensación — de aquí en adelante

> No existe este dato en el histórico 2015-2025 (confirmado, no reconstruible).
> Esto define cómo empezar a capturarlo desde ya con la mínima fricción
> posible, reusando un campo que ya existe (`description` de la actividad en
> Intervals.icu) en vez de montar una herramienta nueva.

## Por qué aquí y no en otro sitio

`FORMATO_INFORME_GEMINI.md` ya termina cada informe con 3-5 preguntas al
atleta (RPE por tramo, si el ritmo rápido fue buscado, molestias concretas).
Hoy esas respuestas se quedan en el chat con Gemini y se pierden — no llegan
a ningún dato consultable. La idea es cerrar ese círculo: la respuesta se
escribe en la **descripción de la actividad en Intervals.icu** (el mismo
sitio donde ya se edita cualquier actividad, sin apps nuevas), y
`fetch_intervals_activities.py` la extrae automáticamente en el siguiente
sync.

## Convención (mínima, escribible desde el móvil)

En cualquier parte de la descripción de la actividad:

```
RPE 7
#piernas_cansadas #calor
```

- `RPE` seguido de un número 1-10 (con o sin `:`, ej. `RPE: 7` también vale).
- Cualquier número de tags `#palabra_clave` (sin espacios, usa `_`), libres —
  no hace falta una lista cerrada. Ejemplos útiles: `#piernas_cansadas`,
  `#calor`, `#ligero`, `#aductores`, `#sin_ganas`, `#sobrado`.
- El resto de la descripción (contexto, cómo fue la sesión) se guarda tal
  cual en `notes` — el parser solo extrae `RPE` y los `#tags`, no borra nada.
- Si no se escribe `RPE`, el campo queda `null` — no es obligatorio, es
  oportunista: lo que se capture, se capture.

## Parser (implementado)

`fetch_intervals_activities.py` → `extract_rpe_and_tags(description)`:
- `rpe`: `re.search(r'RPE\s*:?\s*(\d{1,2})', description)`, sólo si el valor
  cae en 1-10 (si no, se descarta como ruido, no como error).
- `sensation_tags`: `re.findall(r'#(\w+)', description)`.

Los dos campos se añaden a la fila de `activities_cache_full.json` cuando la
fuente es `intervals`, y de ahí pasan a `activities_master.csv` por el mismo
mecanismo que ya usa `avg_cadence` (paso directo, sin filtrar claves). En
`db/schema.sql`, `activities.rpe` y `activities.sensation_tags` ya están
preparados para recibirlos el día que se conecte Postgres.

## Qué permite cruzar esto (una vez haya muestra)

- RPE real vs. Training Effect de Garmin/zona de FC de Intervals: ¿tu
  percepción de esfuerzo coincide con lo que mide el reloj, o sistemáticamente
  sientes más/menos duro de lo que dice la FC? (relevante para ajustar el
  motor de insights de `docs/MOTOR_DE_INSIGHTS.md`, que hoy solo usa señales
  objetivas).
- Tags de sensación × AEI de la sesión: si `#piernas_cansadas` aparece a
  menudo en sesiones con AEI bajo, es una señal de fatiga que hoy no se
  captura en ningún KPI objetivo.
- Tags × franja horaria (ver `docs/PERFIL_CORREDOR.md`): si `#calor` se
  concentra en sesiones de tarde, confirma (con dato propio, no solo
  inferencia por mes) el aviso de confusión por temperatura ya señalado ahí.

## Qué NO resuelve esto

No reconstruye nada de 2015-2025. No sustituye el histórico objetivo (pace,
FC, cadencia) — lo complementa sólo desde ahora. Y solo funciona si de verdad
se escribe tras cada sesión; no hay recordatorio automático todavía (posible
mejora futura: que el sync incremental, cuando detecte una actividad nueva
sin `RPE` en la descripción, marque un pendiente en la app).
