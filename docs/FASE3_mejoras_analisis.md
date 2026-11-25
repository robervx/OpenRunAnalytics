# Fase 3 — Mejorar la capacidad de análisis y entendimiento

> Entregable de la Fase 3 del prompt de auditoría integral: propuestas, no
> implementación. Todas dependen de tener la base de datos (Neon) conectada,
> porque necesitan **persistir estado entre visitas** — algo que un sitio
> estático regenerado por build_dashboard.py no puede hacer por diseño.

## Por qué no se pueden hacer ya

El pipeline actual es: `activities_cache_full.json` → `build_dashboard.py` →
HTML estático. Cada vez que se regenera, es una foto nueva — no hay memoria
de "qué decía el insight la semana pasada" ni de "qué cambié en el plan y
por qué". Las 3 propuestas de abajo necesitan exactamente esa memoria, así
que son el primer caso de uso real que justifica terminar de conectar Neon.

## Propuesta 1 — Registro de cambios de plan

**Qué resuelve:** hoy, si ajustas el plan (como hicimos con la 4ª repetición
opcional del 24/11 en el plan de Valencia), no queda constancia de *por qué*
se ajustó ni si funcionó.

**Cómo:** cada vez que el motor de insights sugiera algo que tú apliques
manualmente en Intervals.icu, un botón "Marcar como aplicado" escribe una
fila en `plan_changes` (ya está en `db/schema.sql`): `proposed_by='ia'`,
`reason` = el `why` del insight, `diff` = qué cambió. La app muestra después
un timeline: "12/12: redujiste volumen 20% porque ACWR estaba en 1.6 → la
semana siguiente ACWR bajó a 1.1". Convierte cada decisión en un experimento
con resultado visible, no en una intuición que se olvida.

## Propuesta 2 — Registro de experimentos personales

**Qué resuelve:** cosas como "esta semana duermo antes" o "pruebo sin
cafeína por la tarde" no tienen dónde vivir hoy — ni se anotan, ni se puede
comprobar después si de verdad cambiaron algo.

**Cómo:** tabla nueva `experiments(id, started_at, ended_at, hypothesis,
metric_tracked)` — por ejemplo `metric_tracked='sleep_score'`. La app calcula
automáticamente la media de esa métrica en los 7 días antes y los 7-14 días
después de `started_at`, y lo muestra como "Antes: 58/100 → Después:
71/100 — hipótesis confirmada". Esto es lo que te diferencia de un
dashboard: no solo mides, hipotetizas y compruebas.

## Propuesta 3 — Comparativa de bloques (no solo hoy)

**Qué resuelve:** el motor de insights ya dice "qué hacer hoy", pero no
responde "¿funcionó lo que hice hace un mes?" — necesitas comparar bloques
de 4-8 semanas, no solo el día actual.

**Cómo:** vista `v_block_comparison` sobre `training_load_daily` +
`activities`: agrupa por bloques de 4 semanas y muestra CTL inicio→fin, AEI
inicio→fin, % calidad/base/tempo, y Polarization Index — con un semáforo de
"este bloque fue mejor/peor que el anterior en lo que te propusiste". Se
apoya directamente en las tablas que ya están en `db/schema.sql`
(`training_load_daily`, `activities`), sin tablas nuevas.

## Qué falta para poder construir esto

1. Conectar Neon (pendiente desde la sesión del esquema).
2. Aplicar `db/schema.sql` (incluye ya las tablas `plan_changes`; falta
   añadir `experiments` cuando se decida construir la Propuesta 2).
3. Migrar el pipeline de "regenerar HTML estático" a "leer de Postgres en
   cada carga" — cambio de arquitectura mayor, fuera del alcance de esta
   auditoría puntual.
