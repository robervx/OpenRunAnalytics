# OpenRunAnalytics

**Convierte tu reloj Garmin en un entrenador de datos.** Un pipeline open source que sincroniza tu historial de entrenamiento, calcula los indicadores de carga/forma que usan los laboratorios de rendimiento (CTL, ATL, TSB, ACWR, VDOT, AEI, Polarization Index…) y usa un modelo de IA gratuito (Gemini) para convertir esos números en una decisión de entrenador: qué hacer hoy y por qué.

No es un dashboard más que te enseña gráficas. Es la base técnica —pipeline de datos, fórmulas con referencias científicas y prompts— para que cualquiera con un Garmin pueda montarse su propio sistema de análisis, tanto si el objetivo es mejorar como corredor como si el objetivo es aprender a hacer esto como data scientist.

> Este repositorio contiene **código, documentación y esquema de base de datos**. No contiene datos personales de entrenamiento, ni credenciales, ni tokens — ver [¿Por qué no hay datos aquí?](#por-qué-no-hay-datos-aquí).

---

## Esquema de conexión

```
┌─────────────────┐      ┌──────────────────┐      ┌──────────────────────┐
│  Garmin Connect  │      │   Intervals.icu   │      │   OpenRunAnalytics    │
│  (reloj, app)    │      │  (API key fija,   │      │   (este proyecto)     │
│                  │      │   sin login       │      │                       │
│  Histórico ──────┼─────▶│   interactivo)    │─────▶│  sync / build /       │
│  (export GDPR,   │      │                   │      │  dashboard            │
│   garth/login)   │      │  Fuente de verdad │      │                       │
└─────────────────┘      │  para el día a día │      └──────────┬────────────┘
                          └──────────────────┘                   │
                                                                  │ datos sincronizados
                                                                  ▼
                                                   ┌───────────────────────────┐
                                                   │   Gemini (free tier)      │
                                                   │   genera el informe de    │
                                                   │   la sesión con el estilo │
                                                   │   definido en             │
                                                   │   docs/FORMATO_INFORME_   │
                                                   │   GEMINI.md               │
                                                   └───────────────────────────┘
```

**Por qué dos fuentes (Garmin *y* Intervals.icu) y no solo una:**
- **Garmin Connect** es la fuente del histórico completo (`sync_garmin.py`, vía [`garth`](https://github.com/matin/garth)/`garminconnect`). Garmin empezó a bloquear logins automatizados repetidos desde IPs de datacenter (429 *Too Many Requests*), así que el login interactivo no es viable para un sync en vivo desde un servidor serverless.
- **Intervals.icu** se usa como fuente de verdad para el día a día: tiene API key fija (sin login interactivo) y ya centraliza actividades + wellness + calendario de entrenamiento. El sitio en producción (`vercel-site/api/sync.py`) lee de aquí, no de Garmin directamente.
- El histórico de Garmin se trata como un *backfill* congelado una vez migrado a Intervals.icu como fuente viva.

## Qué hace cada pieza

| Pieza | Qué hace | Dónde |
|---|---|---|
| **Sync histórico** | Descarga el histórico completo desde Garmin Connect (actividades, FIT files, sueño) | `sync_garmin.py`, `parse_fit_files.py`, `parse_recent_fits.py` |
| **Sync incremental** | Trae actividades y wellness recientes desde Intervals.icu | `fetch_intervals_activities.py`, `fetch_planned_events.py` |
| **Fusión / limpieza** | Combina y normaliza las distintas fuentes en un dataset único | `merge_activities.py`, `export_csv.py` |
| **Cálculo de KPIs** | CTL/ATL/TSB, ACWR, VDOT, Aerobic Efficiency Index, Sleep Score, Polarization Index — ver `docs/METODOLOGIA_KPIS.md` para las fórmulas, rangos de interpretación y referencias | `build_dashboard.py`, `garmin_dashboard.py` |
| **Dashboard** | Genera el HTML estático con el dashboard interactivo | `build_dashboard.py` → `vercel-site/index.html` |
| **Sitio en producción** | Función serverless que sirve datos en vivo desde Intervals.icu al dashboard | `vercel-site/api/sync.py` (Vercel) |
| **Motor de insights** | Reglas que combinan señales (carga + sueño + estructura del entrenamiento) en una única decisión priorizada, no una lista de métricas sueltas | `docs/MOTOR_DE_INSIGHTS.md` |
| **Informe con IA** | Plantilla de estilo y estructura para que un modelo (Gemini, gratuito) redacte el informe de cada sesión como lo haría un entrenador | `docs/FORMATO_INFORME_GEMINI.md` |
| **Plan de carrera → calendario** | Ejemplo real de cómo subir un plan de entrenamiento estructurado (sesiones + notas) al calendario de Intervals.icu vía API, de forma idempotente | `upload_plan_10k_ibercaja.py` |
| **Esquema de BD** | Modelo de datos pensado para persistir histórico, planes, objetivos y feedback de la IA (Postgres/Neon) | `db/schema.sql` |

## Cómo consigues y trabajas tus propios datos

Este repo no incluye ningún dato de entrenamiento: ni CSVs, ni JSON de actividades, ni el export de Garmin. Así es como los consigues tú:

### 1. Histórico completo (export GDPR de Garmin)
1. Entra en [Garmin Connect → Account settings → Export your data](https://www.garmin.com/en-US/account/datamanagement/exportdata/) y pide tu export completo.
2. Garmin te manda un ZIP con carpetas como `DI_CONNECT/`, `DI-Connect-Fitness-Uploaded-Files/`, `customer_data/`, etc. Descomprímelo en la raíz del proyecto (esas carpetas ya están en `.gitignore`, nunca se suben).
3. `parse_fit_files.py` / `parse_recent_fits.py` leen los `.fit` de ese export y generan el CSV/JSON normalizado que consume el resto del pipeline.

### 2. Sync en vivo (Garmin Connect, vía login)
1. Instala dependencias: `pip install -r requirements.txt`.
2. Crea un archivo `.garmin_credentials` en la raíz (nunca se sube, está en `.gitignore`):
   ```
   EMAIL=tu@email.com
   PASSWORD=tupassword
   ```
   o exporta `GARMIN_EMAIL` / `GARMIN_PASSWORD` como variables de entorno.
3. Ejecuta `python3 sync_garmin.py`. La primera vez hace login completo (puede pedir MFA); guarda el token OAuth en `.garmin_tokens/` para no tener que repetir login cada vez.

### 3. Sync del día a día (Intervals.icu)
1. Crea una cuenta en [intervals.icu](https://intervals.icu) y conecta tu Garmin (Intervals.icu importa tu histórico automáticamente al conectarlo, y sigue los nuevos envíos).
2. Copia tu API key desde Settings → Developer.
3. `fetch_intervals_activities.py` y `fetch_planned_events.py` te la piden por `getpass` en el terminal — nunca se guarda en ningún archivo.

### 4. Generar el dashboard
```bash
python3 build_dashboard.py   # lee el dataset normalizado y genera dashboard.html
```

### 5. Desplegar tu propia versión en Vercel
`vercel-site/` es el sitio desplegable. Variables de entorno necesarias en el proyecto de Vercel:
- `INTERVALS_API_KEY` — tu API key de Intervals.icu.
- `SYNC_TOKEN` — un secreto que tú generas (ej. `python3 -c "import secrets; print(secrets.token_urlsafe(24))"`) y que debe coincidir con el `SYNC_TOKEN` embebido en `index.html` al generar tu propio dashboard.

### 6. Subir un plan de entrenamiento al calendario
`upload_plan_10k_ibercaja.py` es un ejemplo real de cómo cargar un plan completo (sesiones + notas, con fechas y ritmos objetivo) al calendario de Intervals.icu vía su API bulk de eventos, de forma idempotente (relanzar el script no duplica nada). Pide la API key por `getpass` y exige escribir una frase de confirmación antes de tocar el calendario. Útil como plantilla para programar tu propio plan.

### 7. Informe de cada sesión con IA (gratis)
Pega el resumen de la sesión (sacado del dashboard o de Intervals.icu) junto con el estilo definido en [`docs/FORMATO_INFORME_GEMINI.md`](docs/FORMATO_INFORME_GEMINI.md) en el modelo gratuito de [Gemini](https://gemini.google.com/) (o en su API, capa gratuita). El resultado es un informe con la estructura y el tono de un entrenador que conoce tu historial — no una interpretación genérica de métricas sueltas.

## ¿Por qué no hay datos aquí?

Tu historial de entrenamiento, sueño y ubicación es información personal sensible — y el export de Garmin incluye además datos de cuenta (nombre, dirección, email). Por eso este repo excluye explícitamente, vía `.gitignore`:
- El export GDPR completo de Garmin (`customer_data/`, `DI_CONNECT/`, etc.)
- Cachés y datasets derivados (`activities_cache*.json`, `*_master.csv`, `Activities*.csv`)
- Credenciales y tokens (`.garmin_credentials`, `.garmin_tokens/`, `vercel-site/.vercel/`)
- Logs locales

Lo que sí se sube es exactamente lo que necesitas para reconstruir el pipeline con **tus** datos. El ejemplo de plan de carrera (`upload_plan_10k_ibercaja.py`) sí se sube: no contiene credenciales ni datos de cuenta, solo fechas y ritmos de entrenamiento, y sirve como plantilla real de cómo automatizar la carga de un plan.

## Fundamento científico

Las fórmulas e insights no son inventados: se apoyan en el modelo impulse-response de **Banister (1991)** para CTL/ATL/TSB, el trabajo de **Gabbett (2016)** sobre ACWR y riesgo de lesión, **Seiler (2009)** sobre distribución polarizada del entrenamiento, y **Halson (2014)**/**Plews (2013)** sobre recuperación y HRV. El detalle, con fórmulas paso a paso y rangos de interpretación, está en [`docs/METODOLOGIA_KPIS.md`](docs/METODOLOGIA_KPIS.md) y [`docs/MOTOR_DE_INSIGHTS.md`](docs/MOTOR_DE_INSIGHTS.md).

## Licencia

MIT — usa, copia y adapta este pipeline para tu propio entrenamiento o como proyecto de aprendizaje.
