-- ============================================================================
-- Esquema Postgres — Coach de entrenamiento (Garmin histórico -> Intervals.icu)
-- Un solo usuario. Fuente de verdad única a partir de hoy: Intervals.icu.
-- El histórico Garmin (2015-2026, ~3612 actividades) se sube a Intervals como
-- backfill una vez ("Import All Garmin Data" / export FIT) y de ahí se importa
-- a esta base; no queda un source distinto para "lo viejo" vs "lo nuevo".
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Conexión al proveedor de datos (hoy solo Intervals.icu; estructura lista
--    para un segundo proveedor el día que haga falta, sin añadir user_id)
-- ----------------------------------------------------------------------------
create table connections (
  id               smallserial primary key,
  provider         text not null default 'intervals',   -- 'intervals' | futuro
  external_athlete_id text not null,
  last_sync_at     timestamptz,
  status           text not null default 'active',       -- active | paused | error
  created_at       timestamptz not null default now(),
  unique (provider)
);

-- ----------------------------------------------------------------------------
-- 2. Actividades — la tabla central. unique(source, source_id) permite
--    reimportar/relanzar el sync sin duplicar (idempotente).
-- ----------------------------------------------------------------------------
create table activities (
  id               bigserial primary key,
  source           text not null default 'intervals',
  source_id        text not null,
  start_at         timestamptz not null,
  sport            text not null,                 -- running | cycling | strength | swimming | ...
  sub_sport        text,
  distance_m       numeric,
  elapsed_s        numeric,
  moving_s         numeric,
  avg_hr           smallint,
  max_hr           smallint,
  avg_speed_ms     numeric,
  avg_pace_s_km    numeric,
  avg_cadence      smallint,       -- convención FIT: zancadas por pierna/min; real = ×2.
                                    -- OJO: sin verificar si Intervals.icu (source='intervals')
                                    -- reporta ya el valor real o la misma convención por pierna --
                                    -- comprobar con una respuesta real antes de mezclar fuentes en v_cadence_pace_quintile.
  calories         integer,
  ascent_m         numeric,
  descent_m        numeric,
  training_effect     numeric(3,1),   -- aeróbico, escala Firstbeat 0.0-5.0
  anaerobic_te         numeric(3,1),
  training_load        numeric,       -- TSS / rTSS, según fórmula por deporte (ver vista v_tss)
  vo2max_snapshot      numeric,       -- si Garmin/Intervals lo reporta para esa sesión
  rpe              smallint check (rpe between 1 and 10),  -- percepción de esfuerzo, capturada a mano (ver docs/CAPTURA_SENSACION.md)
  sensation_tags   text[],           -- ej. {'piernas_cansadas','calor','ligero'} -- mismo origen que rpe
  name             text,
  notes            text,
  raw              jsonb not null,    -- payload completo tal cual lo da la API, para trazabilidad
  created_at       timestamptz not null default now(),
  unique (source, source_id)
);
create index ix_activities_start_at on activities (start_at);
create index ix_activities_sport    on activities (sport, start_at);
create index ix_activities_raw_gin  on activities using gin (raw);

-- ----------------------------------------------------------------------------
-- 3. Definición de zonas de FC — versionada por fecha de vigencia, porque el
--    FC_max/LTHR cambia con la forma física (hoy: FC_max~190, LTHR~169 bpm).
--    Así el Polarization Index usa siempre la zona vigente en cada fecha,
--    no la de hoy aplicada retroactivamente a 2015.
-- ----------------------------------------------------------------------------
create table hr_zone_definitions (
  id               smallserial primary key,
  effective_from   date not null,
  zone             smallint not null check (zone between 1 and 5),
  min_bpm          smallint not null,
  max_bpm          smallint,         -- null = sin techo (zona 5)
  unique (effective_from, zone)
);

-- ----------------------------------------------------------------------------
-- 4. Minutos por zona de FC, por actividad — extraído de los streams del FIT
--    (parse_fit_files.py) o del endpoint de zonas de Intervals si lo trae.
--    Formato largo: una fila por zona, no columnas fijas z1..z5.
-- ----------------------------------------------------------------------------
create table activity_hr_zone_minutes (
  activity_id      bigint not null references activities(id) on delete cascade,
  zone             smallint not null check (zone between 1 and 5),
  minutes          numeric not null,
  primary key (activity_id, zone)
);

-- ----------------------------------------------------------------------------
-- 5. Splits/laps — opcional por ahora (no confirmado), pero sin coste dejarlo
--    listo: si no se rellena, simplemente queda vacía.
-- ----------------------------------------------------------------------------
create table activity_laps (
  id               bigserial primary key,
  activity_id      bigint not null references activities(id) on delete cascade,
  lap_index        smallint not null,
  start_at         timestamptz,
  distance_m       numeric,
  elapsed_s        numeric,
  avg_hr           smallint,
  avg_pace_s_km    numeric,
  unique (activity_id, lap_index)
);

-- ----------------------------------------------------------------------------
-- 6. Wellness diario — sueño, FC reposo, HRV, VO2max puntual, body battery.
--    day es PK: siempre hay como mucho un registro de wellness por día.
-- ----------------------------------------------------------------------------
create table wellness_daily (
  day              date primary key,
  sleep_total_s    numeric,
  sleep_deep_s     numeric,
  sleep_rem_s      numeric,
  sleep_light_s    numeric,
  sleep_awake_s    numeric,
  sleep_quality_score numeric,     -- 0-100, el que ya calculas en sleep_master.csv
  resting_hr       smallint,
  hrv              numeric,
  body_battery_min smallint,
  body_battery_max smallint,
  vo2max           numeric,
  weight_kg        numeric,
  raw              jsonb
);

-- ----------------------------------------------------------------------------
-- 7. Comportamientos diarios — de DI-Connect LifestyleLogging. Conjunto fijo
--    de 4 tipos hoy; si Garmin añade uno nuevo, se añade la columna entonces
--    (no merece una tabla EAV para 4 flags).
-- ----------------------------------------------------------------------------
create table daily_behaviors (
  day              date primary key,
  alcohol          boolean,
  morning_caffeine_count smallint,
  heavy_meals      boolean,
  vigorous_exercise boolean
);

-- ----------------------------------------------------------------------------
-- 8. Carga laboral (turnos Policía Local) — para correlacionar con
--    rendimiento/recuperación, como contexto fijo que recibe la IA.
-- ----------------------------------------------------------------------------
create table work_load_daily (
  day              date primary key,
  shift            text,              -- mañana | tarde | noche | libre | ...
  hours            numeric,
  perceived_effort smallint check (perceived_effort between 1 and 5),
  notes            text
);

-- ----------------------------------------------------------------------------
-- 9. Carga de entrenamiento derivada — CTL/ATL/TSB/ACWR son EMA recursivas
--    (cada día depende del valor del día anterior): NO se pueden expresar
--    como vista SQL plana a buen rendimiento. Las recalcula el worker tras
--    cada sync y las deja aquí; de lectura es tan barato como una vista.
-- ----------------------------------------------------------------------------
create table training_load_daily (
  day              date primary key,
  tss              numeric not null default 0,   -- suma de training_load de activities ese día
  ctl              numeric not null,              -- EMA 42d
  atl              numeric not null,              -- EMA 7d
  tsb              numeric generated always as (ctl - atl) stored,
  acwr             numeric generated always as (case when ctl = 0 then null else atl / ctl end) stored,
  computed_at      timestamptz not null default now()
);

-- ----------------------------------------------------------------------------
-- 10. Carreras y objetivos (del documento original, sección 4 — sin cambios
--     de fondo, solo sin user_id)
-- ----------------------------------------------------------------------------
create table races (
  id               bigserial primary key,
  name             text not null,
  race_date        date not null,
  distance_m       numeric,
  elev_gain_m      numeric,
  priority         char(1) check (priority in ('A','B','C')),
  official_time_s  integer,
  chip_time_s      integer,
  overall_pos      integer,
  category_pos     integer,
  conditions       text,
  notes            text,
  activity_id      bigint references activities(id)   -- tiempo oficial vs tiempo de reloj
);

-- ----------------------------------------------------------------------------
-- 10b. Calendario planificado — lo que YA vive en Intervals.icu (eventos de
--      tipo NOTE/WORKOUT/RACE). external_id es la clave de Intervals, no la
--      generamos nosotros salvo que origin='manual'/'ia'.
-- ----------------------------------------------------------------------------
create table planned_events (
  id               bigserial primary key,
  external_id      text not null unique,
  source           text not null default 'intervals',
  intervals_event_id bigint,
  day              date not null,
  start_at         timestamptz,
  category         text not null,    -- NOTE | WORKOUT | RACE
  name             text not null,
  description      text,
  target_type      text,             -- PACE | HR | POWER | null
  planned_distance_m numeric,
  planned_duration_s numeric,
  race_id          bigint references races(id),
  origin           text not null default 'intervals',  -- intervals | manual | ia
  raw              jsonb
);
create index ix_planned_events_day on planned_events (day);

create table goals (
  id               bigserial primary key,
  kind             text not null,   -- race_time | weekly_km | consistency | weight | vo2max | ctl
  title            text not null,
  target_value     numeric,
  unit             text,
  deadline         date,
  race_id          bigint references races(id),
  status           text not null default 'active',  -- active | achieved | dropped
  progress         numeric
);

create table season_blocks (
  id               bigserial primary key,
  name             text not null,
  phase            text not null,   -- base | especifico | afinado | recuperacion | transicion
  start_day        date not null,
  end_day          date not null,
  notes            text
);

-- ----------------------------------------------------------------------------
-- 11. IA y control de cambios de plan (humano en el bucle)
-- ----------------------------------------------------------------------------
create table ai_feedback (
  id               bigserial primary key,
  activity_id      bigint references activities(id),
  created_at       timestamptz not null default now(),
  model            text not null,          -- p.ej. 'gemini-2.5-flash'
  prompt_version   text not null,
  summary          text not null,
  flags            jsonb
);

create table plan_changes (
  id               bigserial primary key,
  created_at       timestamptz not null default now(),
  proposed_by      text not null default 'ia',   -- ia | usuario
  reason           text,
  diff             jsonb not null,
  status           text not null default 'pending',  -- pending | applied | rejected
  applied_at       timestamptz
);

-- ----------------------------------------------------------------------------
-- 12. Observabilidad del sync
-- ----------------------------------------------------------------------------
create table sync_log (
  id               bigserial primary key,
  kind             text not null,     -- historico | incremental
  started_at       timestamptz not null,
  finished_at      timestamptz,
  items            integer,
  error            text
);

-- ============================================================================
-- Vistas analíticas — 100% derivables, se recalculan solas en cada consulta
-- ============================================================================

-- KPI 1: tendencia de VO2max (de wellness_daily, que ya trae el snapshot diario)
create view v_vo2max_trend as
select day, vo2max,
       avg(vo2max) over (order by day rows between 27 preceding and current row) as vo2max_4w_avg
from wellness_daily
where vo2max is not null
order by day;

-- KPI 5: Aerobic Efficiency Index por sesión de running
create view v_aei as
select id as activity_id, start_at,
       (avg_speed_ms * 60) / nullif(avg_hr, 0) as aei
from activities
where sport = 'running' and avg_hr is not null and avg_speed_ms is not null;

-- Perfil del corredor (docs/PERFIL_CORREDOR.md) — Bloque A: cadencia real
-- (convención FIT ×2) por quintil de ritmo. mejor_ritmo_s_km más bajo = más
-- rápido, por eso el quintil 1 es el de ritmo más exigente.
create view v_cadence_pace_quintile as
select quintil_pace,
       avg(pace_s_km)      as pace_s_km_medio,
       avg(cadencia_spm)   as cadencia_media_spm,
       count(*)            as n
from (
  select avg_pace_s_km                as pace_s_km,
         avg_cadence * 2              as cadencia_spm,
         ntile(5) over (order by avg_pace_s_km) as quintil_pace
  from activities
  where sport = 'running'
    and avg_cadence is not null
    and avg_pace_s_km between 150 and 720   -- filtro de 2:30-12:00 min/km, igual que analyze_runner_profile.py
) q
group by quintil_pace
order by quintil_pace;

-- Perfil del corredor — Bloques B/C: AEI medio por franja horaria × tipo de
-- sesión (bandas de Training Effect de KPI 6). Sin ajuste por temperatura —
-- ver aviso de confusión por calor en docs/PERFIL_CORREDOR.md antes de leer
-- diferencias entre franjas como un efecto puramente circadiano.
create view v_aei_by_hour_and_type as
select
  case
    when extract(hour from start_at at time zone 'Europe/Madrid') < 6  then 'madrugada'
    when extract(hour from start_at at time zone 'Europe/Madrid') < 11 then 'manana'
    when extract(hour from start_at at time zone 'Europe/Madrid') < 14 then 'mediodia'
    when extract(hour from start_at at time zone 'Europe/Madrid') < 19 then 'tarde'
    else 'noche'
  end as franja_horaria,
  case
    when anaerobic_te is not null and anaerobic_te >= 2.0 then 'intervalos'
    when training_effect is not null and training_effect >= 3.0 then 'tempo'
    when training_effect is not null then 'rodaje'
    else null
  end as tipo_sesion,
  avg((avg_speed_ms * 60) / nullif(avg_hr, 0)) as aei_medio,
  count(*) as n
from activities
where sport = 'running' and avg_hr is not null and avg_speed_ms is not null
group by 1, 2
order by 1, 2;

-- KPI 6: distribución TE por semana
create view v_te_weekly as
select date_trunc('week', start_at)::date as week,
       avg(training_effect) as avg_aerobic_te,
       avg(anaerobic_te)    as avg_anaerobic_te,
       count(*) filter (where training_effect between 3.0 and 4.0) as sesiones_calidad,
       count(*) as total_sesiones
from activities
group by 1 order by 1;

-- KPI 8: Polarization Index semanal, a partir de minutos reales por zona
create view v_polarization_weekly as
select date_trunc('week', a.start_at)::date as week,
       sum(z.minutes) filter (where z.zone in (1,2)) as min_z1z2,
       sum(z.minutes) filter (where z.zone = 3)       as min_z3,
       sum(z.minutes) filter (where z.zone in (4,5))  as min_z4z5,
       (sum(z.minutes) filter (where z.zone in (1,2)) /
        nullif(sum(z.minutes) filter (where z.zone = 3), 0)) as polarization_index
from activities a
join activity_hr_zone_minutes z on z.activity_id = a.id
group by 1 order by 1;

-- Mejores marcas por distancia estándar (5K/10K/half/marathon), ±2% de tolerancia
create view v_personal_bests as
select sport,
       round(distance_m / 1000.0) as distancia_km_aprox,
       min(elapsed_s / nullif(distance_m,0) * 1000) as mejor_ritmo_s_km,
       (array_agg(id order by elapsed_s / nullif(distance_m,0) asc))[1] as activity_id
from activities
where sport = 'running' and distance_m > 0
group by 1, 2;

create view v_goal_progress as
select g.*,
       r.race_date, r.name as race_name
from goals g
left join races r on r.id = g.race_id;
