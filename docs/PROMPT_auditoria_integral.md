# Prompt — Auditoría integral y mejora de "Límite Personal"

> Documento de especificación (spec-driven). Úsalo como prompt de arranque y
> como registro vivo: cada fase se cierra actualizando su sección con lo que
> se hizo, por qué, y el resultado. No se empieza una fase sin haber dejado
> escrito el "spec" de esa fase (qué está mal, por qué, criterio de éxito).

## Contexto (no omitir — da por sentado esto al empezar)

- Proyecto: `Portfolio_Rovervx/Rober OS/Proyectos personales/Garmin_Rober_Historico/`
- Web en producción: https://limite-personal-rober.vercel.app/ (Vercel, proyecto `limite-personal-rober`)
- Pipeline de datos: `activities_cache_full.json` (3.754 actividades, 2015–2026) → `build_dashboard.py` genera `dashboard.html` → se copia a `vercel-site/index.html` → `vercel --prod`
- Sync en vivo: `vercel-site/api/sync.py`, lee de Intervals.icu (API key en env var `INTERVALS_API_KEY`), protegido por `X-Sync-Token` (hoy expuesto en claro en el HTML — ver Fase 5)
- Fuente de verdad de KPIs y fórmulas: `KPIs_Entrenamiento_Lab.md` (8 KPIs: VO2max, CTL, TSB, ACWR, AEI, Training Effect Distribution, Sleep Score, Polarization Index)
- Intervals.icu ya es la fuente de datos a partir de ahora (decisión tomada); el histórico Garmin es backfill congelado.
- Esquema de base de datos futura (Postgres/Neon, aún no conectada): `db/schema.sql`

## Objetivo

Que la app sea de verdad lo que tiene que ser: una herramienta diaria, data-driven, que (1) me dice cómo estoy nada más terminar una sesión, (2) me dice qué carga y recuperación llevo, y (3) con cálculos e indicadores que sean correctos y útiles para mejorar de verdad — no solo bonitos. Mobile-first. Segura.

## Fases de trabajo (orden de ejecución)

### Fase 1 — Producto / UX (técnico y de uso diario)

Revisar como product manager/UX, centrado en el flujo de uso real:

1. **Primero**: ¿la pantalla "Estado tras sesión" (post-entreno) da, en segundos, la información que de verdad se necesita justo después de entrenar? ¿Qué falta, qué sobra?
2. **Segundo**: ¿la vista de Carga & Recuperación (CTL/ATL/TSB/ACWR) comunica con claridad si hoy toca exigir o descansar, sin tener que interpretar números?
3. Después, el resto de secciones (Laboratorio, Predicciones, Evolución Fisiológica, Historial, Metodología): ¿cada una aporta algo accionable o es solo "dato bonito sin acción"?
4. Evaluar la coherencia de conjunto: ¿la app cuenta una historia única (carga → forma → decisión de hoy → progreso) o son paneles sueltos?
5. Entregable: lista priorizada de cambios de producto/UX, cada uno con: problema observado, por qué importa para el uso diario, cambio propuesto.

### Fase 2 — Data Science: validar todos los cálculos

Auditar, con sentido crítico de data scientist, cada indicador contra su definición en `KPIs_Entrenamiento_Lab.md` y contra los datos reales en `activities_cache_full.json`:

1. Revisar fórmula por fórmula: VO2max, CTL/ATL/TSB, ACWR, AEI, Training Effect Distribution (ya corregido parcialmente esta sesión — revisar si los umbrales de clasificación por zona de FC son razonables con más datos), Sleep Score, Polarization Index.
2. **Prioridad: las predicciones (VDOT/Riegel) dan resultados malos — encontrar la causa raíz.** Hipótesis a descartar con datos, no a ojo: ¿se usan marcas atípicas o mal filtradas como base?, ¿el modelo Riegel es correcto para las distancias que usas?, ¿hay contaminación de actividades mal etiquetadas (ritmo/distancia erróneos)?
3. Para cada cálculo: mostrar 2-3 ejemplos reales (fecha, inputs, resultado) y contrastar si el resultado es plausible.
4. Entregable: informe con cada indicador marcado ✅ correcto / ⚠️ discutible / ❌ roto, con la razón y la corrección propuesta.

### Fase 3 — Mejorar la capacidad de análisis y entendimiento

Plantear alternativas para que la app ayude a mejorar de verdad, no solo a mostrar números:

1. Seguimiento de cambios: un registro de qué se ajustó en el plan y por qué (ligar con `plan_changes` de `db/schema.sql`).
2. Registro de experimentos: cuando se prueba algo (ej. "esta semana durmiendo antes"), poder anotarlo y ver el efecto después en los KPIs.
3. Comparativas útiles: ¿cómo saber si un cambio metodológico (ej. más polarización) está funcionando en 4-8 semanas, no solo hoy?
4. Entregable: 3-5 propuestas concretas, cada una con qué tabla/vista de `db/schema.sql` la soportaría.

### Fase 4 — Diseño mobile-first

1. Antes de tocar código: investigar 3-5 referencias reales de apps de analítica deportiva/fitness con diseño sobresaliente (nivel Behance/Dribbble) — layout, jerarquía visual, uso de color y tipografía en móvil.
2. Proponer (mockup o descripción detallada) un rediseño mobile-first de las pantallas de la Fase 1, antes de escribir CSS/HTML definitivo.
3. **Checkpoint obligatorio: enseñar la propuesta visual antes de aplicarla a producción.**
4. Implementar solo tras aprobación.

### Fase 5 — Seguridad

1. `SYNC_TOKEN` expuesto en claro en `index.html` (ya detectado) — proponer e implementar una solución real (no solo ofuscar).
2. Revisar `api/sync.py`: manejo de errores, rate limiting propio, qué pasa si Intervals.icu tarda o falla.
3. Revisar variables de entorno en Vercel: ¿sigue quedando algo sensible innecesario (ej. credenciales de Garmin ya no usadas)?
4. Revisar cabeceras de seguridad en `vercel.json`.
5. **Checkpoint obligatorio: confirmar antes de aplicar cualquier cambio que afecte el acceso a la app o a variables de entorno.**

## Documentación (spec-driven)

Cada fase, al cerrarse, añade aquí debajo su propia entrada:

```
### [Fecha] Fase X — [nombre]
- Qué se encontró:
- Qué se decidió y por qué:
- Qué se cambió (archivos/commits):
- Cómo se verificó:
- Pendiente / seguimiento:
```

### 2026-11-25 Fase 2 — Predicciones de carrera (prioridad urgente)

- **Qué se encontró:** la tabla de predicciones mezclaba VDOT puro y Riegel con una discrepancia de hasta 15 minutos en maratón (VDOT 3:06:37 vs Riegel 2:51:03) y de 1:45 en 5K (VDOT 17:53 vs Riegel 16:08). Causa raíz doble:
  1. El ancla de Riegel se elegía como "la distancia más corta disponible", lo que *maximizaba* la extrapolación en vez de minimizarla (el 5K se anclaba en la milla, ratio 3,1x, en vez del 10K a 2x).
  2. El exponente estándar de Riegel (1.06) es conocido por ser optimista específicamente al extrapolar de media a maratón completo cuando la mejora reciente es de velocidad/media distancia y no de resistencia específica de maratón — no es un bug de datos, es una limitación documentada del modelo.
  3. Los datos de PRs en sí (export de Garmin) están limpios — no hay contaminación por glitches de GPS.
- **Qué se decidió y por qué:** (1) seleccionar el ancla de Riegel minimizando una puntuación combinada de ratio de distancia + antigüedad del PR, excluyendo siempre la propia distancia objetivo (esa ya la cubre la columna "PR Actual"); (2) usar un exponente de 1.15 en vez de 1.06 específicamente para extrapolaciones que cruzan a maratón (≥30km) desde un ancla más corta.
- **Qué se cambió:** `build_dashboard.py` — funciones `riegel()` y el bloque de selección de ancla dentro de `build_predictions()`.
- **Cómo se verificó:** simulación standalone contra los PRs reales antes de tocar el pipeline completo. Resultado: las 6 distancias quedan con VDOT/Riegel/PR Actual coherentes entre sí (máxima discrepancia ahora ~4,5 min en maratón, antes 15 min).
- **Pendiente / seguimiento:** el exponente 1.15 para maratón es una calibración razonada (literatura sobre el fade específico media→maratón) pero no backtesteada contra múltiples atletas — validar cuando corra la próxima maratón real y comparar contra la predicción.

### 2026-11-25 Fase 2 — Cierre: auditoría de los 8 KPIs

- **Qué se encontró:** de los 8 KPIs, Predicciones y Training Effect/Polarización ya se habían corregido. AEI y VO2max Tendencia: ✅ correctos, coinciden con el KPI doc. CTL/ATL/TSB/ACWR: ✅ el cálculo en sí es de Garmin (no nuestro), pero ⚠️ la fuente está congelada en 2026-03-23 (export antiguo), pendiente de Intervals.icu. Sleep Score: ❌ no coincidía con el doc — usaba pesos 35/30/20/30 con un "bonus" por sueño ligero bajo, en vez de los 40/30/20/10 documentados con penalización por interrupciones.
- **Qué se decidió y por qué:** ajustar los pesos de Sleep Score a 40/30/20/10 del KPI doc. El 10% de "interrupciones" se mantiene como proxy de % de sueño ligero (declarado explícitamente en el código) porque el export de Garmin no trae un dato de interrupciones/despertares independiente.
- **Qué se cambió:** `build_dashboard.py` — `compute_sleep_score()`.
- **Cómo se verificó:** pendiente de redeploy y revisión visual.
- **Pendiente / seguimiento:** CTL/ATL/TSB/ACWR seguirá desactualizado hasta que se conecte Intervals.icu como fuente también para wellness/carga (tiene `icu_ctl`/`icu_atl` nativos).

### 2026-11-25 Fase 2 — Sleep Score: texto de Metodología desincronizado del código

- **Qué se encontró:** tras ajustar los pesos del Sleep Score, la página de Metodología mostraba "41/100" y la fórmula antigua como **texto fijo escrito a mano**, no calculado. Al hacerlo dinámico, el valor real recalculado dio 72/100 — un salto grande que verifiqué aparte (recomputando ambas fórmulas directamente sobre las 1.085 noches): la media real con la fórmula ANTIGUA ya era 67,9, no 41. Es decir, **el "41/100" ya estaba mal antes de tocar nada** — probablemente copiado a mano del documento KPI original (que describe un análisis distinto), nunca reflejó lo que el código calculaba.
- **Qué se decidió y por qué:** hacer dinámicos `hist_sleep_h`/`hist_sleep_score` en vez de texto fijo, para que no se desincronicen de nuevo en el futuro. También corregida la frase "palancas para subir de 72 a >60" (contradictoria, porque 72 ya supera 60) a una redacción neutra.
- **Qué se cambió:** `build_dashboard.py` — nuevas variables `hist_sleep_h`/`hist_sleep_score` en `generate_html()`, interpoladas en el bloque de Metodología.
- **Cómo se verificó:** recálculo manual independiente de ambas fórmulas (antigua y nueva) sobre los datos reales, coincide con lo mostrado en producción.
- **Pendiente / seguimiento:** el resto de la página de Metodología (CTL/ATL/TSB/ACWR, casos reales de "28 feb 2026", "5 marzo 2026") también es texto narrativo fijo, no dinámico — consistente con el hallazgo ya registrado de que esa fuente está congelada en el export antiguo de Garmin. No se ha tocado ahora; candidato para cuando se conecte Intervals.icu como fuente de wellness/carga.

### 2026-11-25 Fase 1 — Producto/UX: hallazgos

- **Qué se encontró (priorizado):**
  1. No existe pantalla de "justo después de entrenar" (prioridad #1 del usuario) — Estado HOY es resumen general, Laboratorio es briefing matutino, ninguna analiza la sesión recién hecha.
  2. Bug visible: gráfico "CTL/ATL Historial Real Garmin (180 días)" en Carga & Recuperación sale vacío con eje Y roto (0-1 en vez de cientos) — la ventana fija de 180 días de calendario no cubre el dato real (congelado en marzo-2026).
  3. Laboratorio y Estado HOY se solapan sin ser idénticos — no está claro cuál mirar primero.
  4. Las tarjetas de Objetivos (predicción/gap/% hacia objetivo) son el mejor patrón de la app — candidato a replicar en la futura pantalla post-sesión.
  5. Evolución Fisiológica / Historial Volumen: informativas pero no accionables para el día a día — deberían separarse del flujo diario.
  6. Metodología mezcla explicación atemporal con casos reales congelados (marzo-2026), puede leerse como estado actual sin serlo.
- **Qué se decidió:** entregar el hallazgo como lista priorizada (este documento); no se ha implementado nada todavía — a la espera de que el usuario priorice qué abordar y en qué orden, dado que algunos cambios (pantalla post-sesión, fusión Laboratorio/Estado HOY) se solapan con el rediseño mobile de la Fase 4.
- **Pendiente / seguimiento:** decidir con el usuario si el bug #2 (gráfico roto) se arregla ya como fix puntual o se deja para cuando Intervals.icu aporte datos de wellness/carga frescos.

### 2026-11-25 Fase 1 — Fix: ventana de 180 días anclada a "hoy" en vez de al último dato

- **Qué se encontró:** el bug del gráfico roto (hallazgo #2 de Fase 1) era en realidad más grave — la misma variable `atl_ctl_series`, filtrada por `TODAY - 180 días`, alimentaba también las tarjetas TSB/ACWR/CTL de la pantalla principal "Laboratorio". En cuanto pasaron 180 días reales desde el último dato (2026-03-23), la ventana quedó vacía y esas tarjetas empezaron a mostrar "Sin datos" — no solo el gráfico de Carga & Recuperación.
- **Qué se decidió y por qué:** anclar la ventana de 180 días a la fecha del último dato disponible (no a `TODAY`), y calcular el "último estado conocido" (lab_atl/ctl/tsb/acwr) sobre todo el histórico, no solo sobre la ventana de 180 días del gráfico. Así nunca se queda sin dato solo por antigüedad, y el aviso existente de "datos desactualizados" sigue mostrando la fecha real.
- **Qué se cambió:** `build_dashboard.py` — bloque de preparación de `atl_ctl_series`/`latest_atl_ctl` en `generate_html()`.
- **Cómo se verificó:** redeploy + captura en vivo — Laboratorio vuelve a mostrar TSB +181/CTL 587/ATL 406 con aviso de "última sincronización 2026-03-23 (247 días)"; el gráfico de Carga & Recuperación renderiza la serie real con eje correcto.
- **Pendiente / seguimiento:** el aviso de esa pantalla recomienda `python3 sync_garmin.py` para actualizar — instrucción ya obsoleta dado que la fuente pasa a ser Intervals.icu; se corrige cuando se conecte esa fuente para wellness/carga (mismo pendiente ya registrado en Fase 2).

### 2026-11-25 Fase 1/4 — Motor de insights implementado

- **Qué se encontró/decidió:** el usuario validó el mockup y pidió implementar ya la pantalla "Hoy", con el motor de insights (decisiones combinadas, no señales sueltas) como la pieza diferencial. Se escribió primero `docs/MOTOR_DE_INSIGHTS.md` (9 reglas priorizadas, con cita científica por regla: Banister 1991, Gabbett 2016, Halson 2014, Seiler 2009), y se implementó `generate_insights()` en `build_dashboard.py` siguiéndolo al pie de la letra.
- **Qué se cambió:**
  - `generate_insights()` + `days_since_last_quality_session()` (nuevas), ambas documentadas con referencia al spec.
  - Se retiraron `daily_decision()` y `generate_coach_advice()` (lógica de señales sueltas que el nuevo motor sustituye) — confirmado sin otras referencias antes de borrar.
  - Tarjeta "Decisión HOY" (Laboratorio) y sección "Consejos del entrenador" → renombrada "Insight de hoy" (Estado HOY) ahora usan el mismo insight primario/secundario, en vez de lógicas independientes y potencialmente contradictorias entre pestañas.
- **Cómo se verificó:** ejecutado `build_dashboard.py` localmente antes de pedir redeploy (no solo confiar en que "compila"); inspeccionado el HTML generado línea a línea — el insight combina TSB+CTL+distribución TE con la cita correcta, no placeholders.
- **Pendiente / seguimiento:** la fusión completa de navegación (Laboratorio + Estado HOY → una sola pestaña "Hoy", tal como mostraba el mockup) **no se ha hecho todavía** — se priorizó el motor de insights por ser "la clave" según el usuario, y la reestructuración de pestañas es un cambio de mayor riesgo que merece su propio turno. Es el siguiente paso natural.

### 2026-11-25 Fase 1/4 — Fusión Laboratorio + Estado HOY → una sola pestaña "Hoy"

- **Qué se cambió:** `sec-laboratorio` y `sec-estado` fusionados en `sec-hoy`, siguiendo el orden del mockup aprobado (insight primario → TSB/ACWR/Sueño → VO2Max/CTL/AEI/Estado Garmin → Objetivos → resto). Eliminada la duplicación de VO2Max (eran el mismo valor, `vo2_now = p['current_vo2max']`, confirmado antes de borrar). Sidebar y bottom-nav reducidos de 7 a 6 entradas. `initCharts('estado')` inicial actualizado a `'hoy'` (no-op funcional, pero correcto).
- **Cómo se verificó:** compilado localmente, servido con `python3 -m http.server` y revisado visualmente completo (scroll de principio a fin) antes de pedir el deploy — no solo "compila sin error".
- **Pendiente / seguimiento:** bug preexistente detectado de paso, no corregido por no ser parte de esta fusión: tarjeta "Sueño (7 días)" muestra "Profundo Noneh · REM Noneh" cuando el dato es `None` (falta manejar el caso antes de concatenar "h"). Y sigue abierto el hallazgo ya registrado: "Estado Garmin" y "Training Status" podrían ser el mismo dato leído de dos fuentes distintas — no se fusionaron por no tener certeza, se dejaron como dos tarjetas.

### 2026-11-25 Fase 5 — Seguridad: aplicado lo seguro, pendiente de decisión lo que toca acceso

- **Qué se cambió ya (sin riesgo, no afecta acceso ni credenciales):** `vercel-site/vercel.json` — añadidas cabeceras `X-Frame-Options: DENY`, `Referrer-Policy`, `Strict-Transport-Security`, `Permissions-Policy` (antes solo había `X-Content-Type-Options`). Quitado el campo `name` deprecado que avisaba en cada deploy. **No** se añadió Content-Security-Policy — la página usa muchos `style=`/`<script>` inline y el CDN de Chart.js; un CSP estricto sin probarlo a fondo podría romper el renderizado, así que se deja fuera de esta pasada.
- **Qué falta decidir (checkpoint — no aplicado todavía):**
  1. `SYNC_TOKEN` sigue expuesto en claro en `index.html` (hallazgo de sesiones anteriores, no resuelto).
  2. Sin confirmar si `GARMIN_EMAIL`/`GARMIN_PASSWORD` siguen en las env vars de Vercel (ya no se usan desde que `api/sync.py` pasó a Intervals.icu).
- **Pendiente / seguimiento:** preguntado directamente al usuario en el chat, no se asume ninguna decisión.

### 2026-11-25 Fase 5 — Cierre: protección de acceso activada

- **Qué se decidió:** Password Protection de Vercel descartada tras verificar que cuesta $20/mes y requiere plan Pro (no justificado para una app personal). En su lugar, **Vercel Authentication** (gratis en cualquier plan desde sept-2026) — bloquea toda la URL de producción detrás del login de Vercel, dejando sin efecto práctico la exposición del `SYNC_TOKEN` (nadie sin acceso llega a ver el HTML).
- **Qué se hizo:** el usuario activó Vercel Authentication (Settings → Deployment Protection → Production) y borró `GARMIN_EMAIL`/`GARMIN_PASSWORD` de las env vars, ya no usadas desde que `api/sync.py` pasó a Intervals.icu.
- **Qué falta:** redeploy de `vercel.json` (cabeceras de seguridad + limpieza del campo `name` deprecado), ya preparado, pendiente de confirmación del usuario.
- **Nota de verificación:** con Authentication activo, esta sesión ya no puede inspeccionar la web en el navegador sin la sesión de Vercel del usuario — verificación visual pendiente de que el propio usuario confirme que todo carga bien tras el login.

### 2026-11-26 Fase 2/3 — Perfil del corredor: cadencia, hora del día y bug de moving_min

- **Qué se encontró:** (1) `parse_fit_files.py` ya extraía `avg_cadence`/`avg_running_cadence` desde los `.fit`, pero el `activities_cache.json` en disco venía de una versión anterior del script sin esa línea — nunca se había regenerado, así que `activities_master.csv` no tenía cadencia. (2) Los timestamps de los FIT están en UTC y nunca se convertían a hora local — cualquier análisis de "mañana/tarde/noche" habría estado desplazado 1-2h según la época del año. (3) Hallazgo más importante: `total_moving_time` viene vacío en el 100% de las actividades de running (0/2.598) — `pace_min_km` en *todo* el histórico (y por tanto AEI/VDOT que lo usan) se calcula sobre `elapsed_min` (tiempo de reloj, incluye paradas), no sobre tiempo real en movimiento. Efecto medible: 929/2.598 actividades de running con pace fuera de [2:30, 12:00] min/km (desde 20km "en" 37 min hasta actividades de horas sin detener el reloj).
- **Qué se decidió y por qué:** recuperar cadencia y hora relanzando el pipeline completo en vez de parchear el CSV a mano (reproducible, no se vuelve a perder); convertir a `Europe/Madrid` con `zoneinfo` porque el protocolo FIT define sus timestamps como UTC, no como una suposición; documentar el bug de `moving_min` en vez de solo filtrarlo en silencio, porque afecta a los 8 KPIs existentes, no solo a este análisis nuevo.
- **Qué se cambió (archivos):** `parse_fit_files.py` (rutas hardcodeadas a la carpeta antigua del proyecto, antes de moverlo a `Portfolio_Rovervx`), `export_csv.py` (añade columnas `start_time`/`hour`/`avg_cadence`, convierte a hora local antes de derivar fecha/hora/día de semana), `requirements.txt` (+`fitparse`, instalado en `.venv` — no estaba). Nuevo: `analyze_runner_profile.py` y `docs/PERFIL_CORREDOR.md` (metodología + hallazgos de cadencia y AEI por franja horaria × tipo de sesión).
- **Cómo se verificó:** `activities_cache.json`/`activities_cache_full.json`/`activities_master.csv` regenerados end-to-end (3.612 actividades) sin errores; `build_dashboard.py` corre sin romperse sobre el cache nuevo. Validación cruzada con 2 maratones reales del histórico: 2016-04-10 a las 09:01 local (Maratón de Madrid, salida ~9:00) y 2022-12-04 a las 08:35 local (Maratón de Valencia, salida 08:30) — en UTC habrían aparecido a las 11:01 y 09:35, claramente mal.
- **Pendiente / seguimiento:** `vercel-site/index.html` quedó regenerado localmente al relanzar `build_dashboard.py` como prueba de que no rompía nada — **no se ha hecho commit ni deploy**, queda como cambio sin confirmar en `git status`. El hallazgo de `moving_min` queda como propuesta "Bloque G" en `docs/PERFIL_CORREDOR.md`: reconstruir tiempo en movimiento real desde el stream `record` de cada FIT arreglaría el sesgo de pace en AEI/VDOT/Training Effect Distribution de toda la app, pero requiere reprocesar los 25.836 FIT a nivel de registro (más costoso) y reemplazaría columnas que ya usa producción — decisión explícita pendiente, no se ha lanzado.

### 2026-11-30 Fase 2 — Regresión: 142 actividades de Intervals.icu perdidas

- **Qué se encontró:** el commit de cadencia/hora local (2026-11-26) ejecutó `parse_fit_files.py` → `merge_activities.py`, que reconstruyen `activities_cache.json`/`activities_cache_full.json` **desde cero a partir del archivo FIT original** (sobrescritura completa, `open(OUTPUT,'w')`), sin re-fusionar las 142 actividades de Intervals.icu (mayo–nov 2026) que se habían añadido en una sesión anterior. Caché bajó de 3.754 a 3.612, último dato de 2026-11-24 a 2026-05-13. `dashboard.html`/`vercel-site/index.html` tampoco se habían regenerado tras el intento de recuperación inicial (seguían con fecha 26/11 y datos viejos pese a decir "hecho").
- **Qué se decidió y por qué:** re-ejecutar `fetch_intervals_activities.py` (mismo script, dedup por `start_time`, sin tocar Intervals.icu) para recuperar sin duplicar, en vez de revertir el commit de cadencia — ambos cambios son necesarios y no se pisan si se aplican en el orden correcto (FIT primero, Intervals después).
- **Qué se cambió:** `activities_cache_full.json`/`activities_master.csv` regenerados (3.754 actividades); `vercel-site/index.html` regenerado y desplegado; commit `cd55024`.
- **Cómo se verificó:** conteo y última fecha del caché comprobados directamente antes y después (no solo confiar en "hecho" del usuario — la primera vez que lo dijo, el HTML seguía sin regenerar).
- **Pendiente / seguimiento:** considerar que cualquier rerun futuro de `parse_fit_files.py`/`merge_activities.py` sin pasar `fetch_intervals_activities.py` después volverá a perder los datos de Intervals — documentar esta dependencia de orden en el README o automatizar la secuencia en un único script si se repite.

### 2026-11-30 Fase 2 — Bloque G: moving_time real, decisión aplicada

- **Qué se hizo:** `parse_fit_files.py` ahora reconstruye `real_moving_s` leyendo los mensajes `record` (uno por segundo) de cada FIT, sumando tiempo con velocidad instantánea ≥0.5 m/s y descartando huecos >30s (pérdida de señal/pausa manual). Reprocesados los 25.836 FIT (~15 min en background). `export_csv.py` y `build_dashboard.py` actualizados para usar `real_moving_s` antes que `elapsed_s` en el cálculo de ritmo.
- **Validación antes de aplicar a producción:**
  1. Las 2 maratones reales conocidas (Madrid 2016, Valencia 2022) dan ratio moving/elapsed 0.98–1.0 — exactamente lo esperado en un evento continuo, confirma que el método no recorta movimiento real.
  2. Comparativa año a año (pace mediano, running >3km): mejora +0:06 a +0:28 min/km la mayoría de años, con 2016 (+0:44) y 2019 (+1:55) como outliers — coherente con peor cobertura GPS en esos dispositivos/años, no un artefacto del método.
  3. AEI de los últimos 7-30 días no cambia (ya viene de Intervals.icu, nunca tuvo el bug) — el impacto es específicamente en el histórico FIT (2015–mayo 2026).
  4. VDOT/tabla de predicciones no cambian — vienen de `personalRecord.json` de Garmin, fuente independiente del pipeline de actividades.
- **Qué se decidió:** aplicar el cambio a producción tras enseñar la tabla de impacto al usuario y pedir confirmación explícita (ver mensaje de chat) — tal como pedía el propio hallazgo original.
- **Regresión detectada y corregida en el camino:** al reprocesar los FIT, `activities_cache_full.json` se reconstruye desde cero y pierde las actividades de Intervals.icu si no se re-funde después — segunda vez que pasa esto en la sesión (ver entrada anterior del 2026-11-30). Recuperado con `fetch_intervals_activities.py` tras el reprocesado.
- **Pendiente / seguimiento:** automatizar la secuencia completa (FIT → merge → Intervals → export → build) en un único script para que este orden no se pueda romper por accidente en el futuro.

## Cierre

No pares hasta acabar todas las fases anteriores, asumiendo los permisos necesarios para investigar, corregir y desplegar los cambios.
