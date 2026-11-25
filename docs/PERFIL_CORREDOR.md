# Perfil del corredor — cadencia, ritmo y rendimiento por franja horaria

> Extiende `METODOLOGIA_KPIS.md` (no lo sustituye): reutiliza la fórmula de AEI
> (KPI 5) y las bandas de Training Effect (KPI 6) ya documentadas, aplicadas a
> un eje nuevo — cadencia y hora del día — que los 8 KPIs actuales no cubren.
> Script: `analyze_runner_profile.py`. Datos: `activities_master.csv` tras el
> fix de Bloque 0 (ver entrada 2026-11-26 en `PROMPT_auditoria_integral.md`).

## 0. Requisito previo — fix de datos (Bloque 0)

Antes de este análisis, `activities_master.csv` no tenía ni cadencia ni hora
local real:

- `avg_cadence` existía en el extractor (`parse_fit_files.py`) pero el
  `activities_cache.json` en disco se había generado con una versión anterior
  del script, sin esa columna. Se reparó relanzando el pipeline completo
  (`parse_fit_files.py` → `merge_activities.py` → `export_csv.py`).
- Los timestamps de los `.fit` son **UTC** (protocolo FIT), y nunca se
  convertían a hora local — así que "mañana/tarde/noche" habría estado mal en
  1-2h según la época del año. Se añadió conversión a `Europe/Madrid` con
  `zoneinfo` (ver `LOCAL_TZ` en `export_csv.py`).
- **Validación cruzada** (no solo "el código corre sin error"): dos maratones
  reales del histórico caen exactamente donde deberían con hora local —
  2016-04-10 a las 09:01 (Maratón de Madrid, salida ~9:00) y 2022-12-04 a las
  08:35 (Maratón de Valencia, salida 08:30). Si hubiera quedado en UTC,
  aparecerían a las 11:01 y 09:35 — claramente mal.
- La cadencia de FIT viene **por pierna** (convención del protocolo Garmin,
  no un bug): `avg_cadence × 2` = zancadas/min reales. Todas las cifras de
  este documento ya están dobladas.

## 1. Limpieza de datos — qué se descarta y por qué

De 2.598 actividades `running`, **1.274 pasan el filtro de calidad** (51% se
descarta). Esto no es ruido aleatorio — tiene una causa raíz:

**`moving_min` está vacío en el 100% de las actividades de running** (0/2.598).
El campo `total_moving_time` del FIT casi nunca viene relleno en estos
archivos, así que `pace_min_km` en *todo* el dataset histórico (no solo en
este análisis — también en AEI, VDOT, etc. del dashboard) se calcula sobre
`elapsed_min` (tiempo de reloj, incluye semáforos, fuentes, estiramientos,
y los casos extremos: actividades olvidadas sin pulsar stop).

Efecto medible: 929 actividades con pace fuera de [2:30, 12:00] min/km — desde
20km "en" 37 min (1:50/km, imposible — probablemente fallo de GPS/distancia)
hasta 2,7km "en" 48 horas (actividad no detenida). Se descartan junto con
distancias <500m (123) y cadencias dobladas fuera de [120, 230] spm (272,
casi siempre arrastradas por el mismo problema de tiempo).

**Esto es más importante que cualquier KPI nuevo de este documento:** si se
reconstruyera el tiempo en movimiento real desde el stream de `record` del
FIT (velocidad instantánea > umbral, no el resumen de `session`), el pace —
y por tanto AEI, VDOT y Training Effect Distribution de **toda la app**, no
solo de este análisis — dejaría de estar sesgado por las paradas. Ver
propuesta de Bloque G al final.

## 2. Huella de ritmo y cadencia

Sobre las 1.274 actividades limpias:

- Pace medio: **4:56 min/km** (mediana 4:50, SD 1:02 — rango muy amplio,
  normal con 11 años de tiradas largas a series cortas mezcladas).
- Cadencia media: **173,9 spm** (mediana 176, SD 10,8).
- **Sin tendencia de mejora a 11 años**: 171,8 spm en 2015 → 175,1 spm en 2026,
  oscilando sin dirección clara año a año (172-176 todo el rango). No hay
  evidencia de que la zancada/técnica haya cambiado de forma sostenida — si el
  objetivo es trabajar cadencia, no ha sido un eje de progresión hasta ahora.

**Cadencia por quintil de ritmo** (de más rápido a más lento):

| Quintil | Pace medio | Cadencia media |
|---|---|---|
| Q1 (más rápido) | 3:43 min/km | 181,7 spm |
| Q2 | 4:29 min/km | 177,8 spm |
| Q3 | 4:50 min/km | 175,0 spm |
| Q4 | 5:11 min/km | 172,1 spm |
| Q5 (más lento) | 6:25 min/km | 163,1 spm |

Relación clara y monótona: subes el ritmo sobre todo con zancada, pero también
con cadencia (+18,6 spm entre el quintil más lento y el más rápido). Útil como
referencia: si en una serie fuerte la cadencia no sube de ~178-180 spm, la
velocidad está viniendo de zancada, no de frecuencia — dato para trabajar en
pista si el objetivo es economía de carrera.

## 3. Rendimiento por franja horaria

Franjas: Madrugada (0-6h, sin datos suficientes), Mañana (6-11h), Mediodía
(11-14h), Tarde (14-19h), Noche (19-24h). AEI = fórmula de KPI 5, sin ajustar
por temperatura/desnivel (ver aviso abajo).

**Agregado (todas las sesiones mezcladas) — ninguna diferencia es grande:**

| Franja | n | AEI medio | Pace medio | FC media |
|---|---|---|---|---|
| Mañana | 227 | 1,394 | 5:02 | 151 |
| Mediodía | 83 | 1,353 | 5:02 | 153 |
| Tarde | 172 | 1,378 | 4:56 | 154 |
| Noche | 556 | 1,404 | 4:53 | 154 |

Entrenas sobre todo de noche (556 de 1.038 sesiones con FC+velocidad válidas:
más de la mitad). Esto solo ya dice algo: tu "normal" es entrenar después de
trabajar, no por la mañana — cualquier comparación debe tenerlo en cuenta
(poca muestra en el resto de franjas = menos fiable).

**Desagregado por tipo de sesión (bandas TE de KPI 6) — aquí sí hay señal:**

| Tipo | Mañana | Mediodía | Tarde | Noche |
|---|---|---|---|---|
| Rodaje/Base | 1,521 (n=93) | 1,437 (n=38) | 1,431 (n=73) | 1,484 (n=218) |
| Tempo/Umbral | 1,332 (n=97) | 1,301 (n=33) | 1,352 (n=70) | 1,351 (n=170) |
| Intervalos/VO2max | 1,295 (n=21) | 1,265 (n=6) | 1,338 (n=16) | 1,391 (n=27) |

**Lectura crítica, no solo "la tabla dice":**

- **Rodajes fáciles: mejor por la mañana que por la tarde** (1,521 vs 1,431).
  Comprobado con test t de Welch: mañana vs. tarde, t=2,28, diferencia
  significativa al nivel habitual (p≈0,02-0,03). Mañana vs. mediodía (p≈0,09)
  y mañana vs. noche (p≈0,34) **no** son significativas — la noche, con mucha
  más muestra, no se diferencia claramente de la mañana.
- **Aviso de confusión importante:** el AEI aquí no está ajustado por
  temperatura (la propia fórmula de KPI 5 dice cómo hacerlo, pero este dataset
  no trae temperatura por actividad). Que la tarde salga peor en rodajes es
  exactamente lo que predice el calor de la tarde en España, no
  necesariamente un efecto circadiano real. **No se puede separar "rindo peor
  de tarde" de "hace más calor por la tarde" con los datos actuales.**
- **Intervalos/VO2max: mejor de noche (1,391) que a mediodía (1,265)**, pero
  la muestra de mediodía es n=6 — no suficiente para afirmar nada, solo para
  marcar la pregunta.
- **Tempo/Umbral: prácticamente plano** (1,30-1,35 en todas las franjas) —
  aquí la hora del día no parece importar.

**Conclusión honesta:** hay un indicio real (no una certeza) de que los
rodajes fáciles salen mejor por la mañana que por la tarde. No hay evidencia
suficiente todavía para "las series me van mejor de noche" (n demasiado
pequeño) ni para separar hora del día de temperatura. Antes de usar esto para
decidir cuándo entrenar, hace falta: (a) temperatura por actividad si está en
el FIT, (b) repetir el corte solo con meses de invierno para controlar calor,
(c) más sesiones de intervalos en todas las franjas.

## 4. Próximos bloques propuestos (no implementados aún)

- **Bloque D — Captura de sensación hacia delante.** No hay RPE/sensación
  histórica (confirmado con Rober) — no se puede reconstruir 2015-2025. Diseñar
  un campo mínimo (RPE 1-10 + 1 etiqueta) capturable desde ya, probablemente
  reusando el campo de notas de Intervals.icu con una convención simple.
- **Bloque E — Esquema de datos para la app.** Extender `db/schema.sql` para
  persistir estas vistas (perfil de cadencia, AEI por franja×tipo) en vez de
  recalcularlas en cada build estático.
- **Bloque G — Tiempo en movimiento real desde el stream FIT.** Reconstruir
  `moving_s` real contando segundos con velocidad instantánea > umbral en los
  mensajes `record` de cada `.fit` (no el resumen `session`). Arreglaría el
  sesgo de pace descrito en la sección 1 para **toda la app**, no solo este
  análisis. Más costoso (hay que reprocesar los 25.836 FIT a nivel de registro,
  no de resumen) — requiere decisión explícita antes de lanzarlo porque
  reemplazaría `pace_min_km`, `moving_min` y por tanto AEI/VDOT en producción.

## Referencias
Mismas que `METODOLOGIA_KPIS.md` (Banister 1991, Gabbett 2016, Seiler 2009,
Halson 2014, Plews 2013) — este documento no añade bases científicas nuevas,
solo un eje de análisis nuevo sobre los mismos datos.
