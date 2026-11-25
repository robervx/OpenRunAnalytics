# Metodología — Guía de 8 KPIs Esenciales para corredores

> Pensada para aplicarse sobre cualquier histórico de Garmin de varios años.
> Los números de ejemplo en este documento son ilustrativos (`ejemplo:` ·
> sustitúyelos por los tuyos al aplicar la metodología a tus propios datos).

---

## Por qué estos 8 KPIs y no otros

La ciencia deportiva moderna —desde el modelo impulse-response de Banister (1991) hasta los estudios de polarización de Seiler (2010) y la monitorización de HRV de Plews (2013)— converge en que el rendimiento de un atleta amateur de alto nivel se puede controlar casi completamente con tres dimensiones: **carga**, **capacidad** y **recuperación**. Los 8 KPIs cubren exactamente estas tres dimensiones con lo que tienes disponible en Garmin.

---

## Los 8 KPIs

| # | KPI | Dimensión | Frecuencia clave |
|---|-----|-----------|-----------------|
| 1 | **VO2max Tendencia** | Capacidad aeróbica | Semanal / Mensual |
| 2 | **CTL — Fitness Crónico** | Carga → Fitness | Diario / Semanal |
| 3 | **TSB — Forma del Día** | Balance carga | Diario |
| 4 | **Ratio ATL:CTL** | Riesgo acumulado | Semanal |
| 5 | **Aerobic Efficiency Index (AEI)** | Calidad aeróbica | Por sesión / Semanal |
| 6 | **Training Effect Distribution** | Calidad de estímulo | Por sesión / Semanal |
| 7 | **Sleep Recovery Score** | Recuperación | Diario |
| 8 | **Polarization Index (PI)** | Estructura del entrenamiento | Mensual |

---

## KPI 1 — VO2max Tendencia

### Qué mide
La capacidad máxima de consumo de oxígeno en ml/kg/min. Es el indicador de fitness aeróbico estructural más validado en ciencia deportiva.

### Cómo se calcula (Garmin lo estima, pero esto es lo que hay detrás)
Garmin usa el modelo FirstBeat basado en la relación FC/velocidad en rodajes estables:

```
VO2max_estimado = (velocidad_m/s × 60) / (0.8 + 0.1894393 × e^(-0.012778 × FC_media) + 0.2989558 × e^(-0.1 × FC_media))
```

La versión manual más precisa usa el **Test de Cooper** (12 min máximos):
```
VO2max = (distancia_metros - 504.9) / 44.73
```

O con la FC de reposo (Karvonen):
```
VO2max_estimado = 15 × (FC_max / FC_reposo)
```

### Seguimiento
| Periodo | Acción |
|---------|--------|
| **Diario** | No actuar sobre variaciones diarias (±1 punto = ruido de sensor) |
| **Semanal** | Anotar el valor del mismo día cada semana (mejor: martes post-rodaje fácil) |
| **Mensual** | Calcular la tendencia de 4 semanas. Subida ≥ +1 = bloque productivo |

### Interpretación y acciones

| VO2max | Estado | Qué hacer |
|--------|--------|-----------|
| < 52 | Base muy comprometida | 8+ semanas solo Z1/Z2, no competir |
| 52–55 | Fitness de base | Trabajar volumen aeróbico, 1 sesión de tempo/semana |
| 55–58 | Transición al alto rendimiento amateur | Introducir 1 sesión de intervalos VO2max/semana |
| 58–61 | Nivel competitivo masters | Mantener con periodización, añadir fuerza específica |
| > 61 | Techo de élite amateur | Peak de temporada, tapar y competir |

**Alerta:** Si cae > 2 puntos en 2 semanas sin haber bajado volumen, es señal de sobreentrenamiento o enfermedad.

---

## KPI 2 — CTL (Chronic Training Load) — Fitness Crónico

### Qué mide
La **carga acumulada de los últimos 42 días** (6 semanas), que actúa como proxy del nivel de fitness actual. A mayor CTL, mayor capacidad de sostener trabajo de calidad.

### Base científica
Modelo Performance Manager de Banister (1991), popularizado por Coggan & Allen. La constante de 42 días refleja el tiempo biológico que tarda en consolidarse una adaptación aeróbica.

### Cómo calcular (paso a paso desde tus datos)

**Paso 1 — Calcular TSS de cada sesión** (Training Stress Score)

Para **running** (sin potenciómetro):
```
TSS_running = (duración_h × FC_media × FC_factor) / (LTHR × 100) × 100

Donde:
  FC_factor = FC_media / LTHR
  LTHR = tu FC en Umbral Láctico (aprox. FC_media en 60-min máximo esfuerzo)

Ejemplo de estimación de LTHR a partir de FC_max:
  LTHR_estimada = FC_max × 0.89
  (ejemplo: FC_max ≈ 190 bpm → LTHR estimada ≈ 169 bpm)
```

Versión simplificada con pace (hrTSS de Garmin equivale a esto):
```
rTSS = (duración_min / 60) × NGP² / FTP²_pace × 100

Donde NGP = Normalized Graded Pace
```

Para **ciclismo indoor y fuerza** usa el campo `training_effect` de Garmin como proxy:
```
TSS_proxy = training_effect × (duración_min / 60) × 20
```

**Paso 2 — Calcular CTL (EMA de 42 días)**:
```
CTL_hoy = CTL_ayer + (TSS_hoy - CTL_ayer) / 42
```

**Equivalencia rápida con el campo `weekly_load`:**
```
CTL_aproximado = promedio_rolling_42d(weekly_load_diario)
```

### Rangos objetivo

| CTL | Interpretación | Nivel |
|-----|---------------|-------|
| < 40 | Sin base de entrenamiento | Principiante |
| 40–60 | Base moderada | Amateur recreativo |
| 60–80 | Base sólida | Zona objetivo típica de un amateur consolidado |
| 80–100 | Alto rendimiento amateur | Objetivo pico de temporada |
| > 100 | Élite / profesional | Solo con histórico muy largo |

La regla de oro para subir CTL de forma segura es no aumentarlo más de **+3–5 por semana** (equivale a la regla del 10% de volumen).

### Seguimiento

| Periodo | Acción |
|---------|--------|
| **Diario** | Ver evolución. Si baja > 2 puntos/día, volumen insuficiente |
| **Semanal** | El CTL del viernes debe ser ≥ al del lunes anterior |
| **Mensual** | Trazar curva. Un mesociclo de carga sube CTL 8–15 puntos |

---

## KPI 3 — TSB (Training Stress Balance) — Forma del Día

### Qué mide
La **diferencia entre fitness y fatiga**. Es el indicador más directo de si estás listo para rendir o necesitas recuperar.

```
TSB = CTL − ATL

Donde:
  ATL (Acute Training Load) = EMA de 7 días de TSS (fatiga aguda)
  CTL = EMA de 42 días (fitness)
```

**ATL se calcula igual que CTL pero con constante 7:**
```
ATL_hoy = ATL_ayer + (TSS_hoy - ATL_ayer) / 7
```

### La zona de rendimiento óptimo

```
          Fresco       En forma    Sobreentrenado
TSB:  >+25      +10 a +25   -10 a +10   -10 a -30     < -30
       Desentren.  Peak/Taper  SWEET SPOT   Fatiga       Peligro
```

| TSB | Estado | Qué hacer HOY |
|-----|--------|---------------|
| > +25 | Demasiado fresco / desentrenando | Añade carga, no pierdas CTL |
| +10 a +25 | **PEAK** — listo para competir | Compite o entrena intenso |
| -5 a +10 | **SWEET SPOT** | Entrena con calidad |
| -10 a -5 | Carga moderada | Entrena pero prioriza recuperación nocturna |
| -20 a -10 | **Zona de carga** | Normal en mesociclos duros, monitoriza sueño |
| < -30 | **Zona de riesgo** | Reduce carga inmediatamente |

### Seguimiento diario
- Calcula antes de salir a entrenar
- TSB > 0 → puedes añadir intensidad
- TSB < -20 → sesión fácil o descanso activo

---

## KPI 4 — Ratio ATL:CTL (Acute:Chronic Workload Ratio)

### Qué mide
El riesgo de lesión por acumulación de carga excesiva a corto plazo. Validado por Gabbett (2016) en el British Journal of Sports Medicine como predictor de lesión.

```
ACWR = ATL / CTL
```

### La ventana de seguridad

```
ACWR ideal = 0.8 a 1.3  ← zona verde de entrenamiento óptimo
ACWR < 0.8  = desentrenamiento (bajo riesgo de lesión pero pérdida de forma)
ACWR > 1.3  = ZONA DE PELIGRO (riesgo de lesión x 2–4)
ACWR > 1.5  = STOP — reducir carga inmediatamente
```

Semanas muy dispares en volumen (p. ej. una semana de 10 km seguida de una de 100 km) producen con frecuencia un ACWR en zona de riesgo — es la causa más común de picos de lesión o bajadas bruscas de forma en corredores amateur.

### Seguimiento semanal

| Lunes | Revisar ACWR de la semana anterior |
|-------|-----------------------------------|
| Si ACWR > 1.3 | Semana de reducción del 20-30% de carga |
| Si ACWR 1.0–1.3 | Semana normal o leve incremento |
| Si ACWR < 0.8 | Puedes cargar, pero hazlo gradual |

---

## KPI 5 — Aerobic Efficiency Index (AEI)

### Qué mide
La **eficiencia cardiovascular**: cuánto rendimiento externo (velocidad/pace) obtienes por unidad de esfuerzo interno (FC). Es el indicador de progreso aeróbico más sensible en el día a día.

### Cálculo

Para **running**:
```
AEI_running = velocidad_media_m_min / FC_media

Ejemplo de cálculo:
  Pace 5:13 min/km → velocidad = 1000/5.22 = 191.6 m/min
  FC_media = 140 bpm
  AEI = 191.6 / 140 = 1.37

Cuanto más alto el AEI, más eficiente eres.
```

Para **ciclismo** (si tuvieras potencia):
```
AEI_cycling = Potencia_media_W / FC_media
```

### Normalización por temperatura y desnivel
La FC sube ~1 bpm por cada 1°C sobre 20°C y ~10 bpm por cada 300m de desnivel acumulado/hora. Ajuste:
```
FC_normalizada = FC_media - (temperatura - 20) × 1 - (desnivel_m/h ÷ 300) × 10
AEI_ajustado = velocidad / FC_normalizada
```

### Rangos de referencia (running)

| AEI (running) | Estado |
|---------------|--------|
| < 1.20 | Baja eficiencia, priorizar Z1/Z2 |
| 1.20–1.35 | Eficiencia moderada |
| 1.35–1.50 | Buena base aeróbica |
| > 1.50 | Alto rendimiento (sub 4:30 km a FC 140) |

### Seguimiento
- **Por sesión:** registrar AEI de cada rodaje fácil (misma ruta, mismas condiciones)
- **Semanal:** comparar AEI de rodajes similares. Si sube > 0.02/semana, estás mejorando
- **Mensual:** trazar tendencia. En un bloque de base bien ejecutado, AEI sube 0.05–0.10 en 4 semanas

**Alerta:** Si AEI baja >0.05 en una semana con mismas condiciones → fatiga acumulada o inicio de enfermedad.

---

## KPI 6 — Training Effect Distribution (Distribución del Estímulo)

### Qué mide
El **balance entre trabajo aeróbico y anaeróbico** de cada sesión y de la semana. Garmin lo reporta en dos valores (0.0–5.0): `training_effect` (aeróbico) y `anaerobic_te`.

### Escala de Training Effect (Garmin / FirstBeat)

| Valor | Efecto Aeróbico | Efecto Anaeróbico |
|-------|----------------|------------------|
| 0.0–1.0 | Sin efecto / recuperación | Sin impacto |
| 1.0–2.0 | Mantenimiento | Mantenimiento |
| 2.0–3.0 | Mejora moderada | Mejora moderada |
| 3.0–4.0 | **Mejora significativa** ← objetivo diario | Mejora significativa |
| 4.0–5.0 | Alta sobrecarga (usar con moderación) | Alta sobrecarga |

### Ejemplo de diagnóstico
Si tu TE aeróbico medio ronda **1.8** (mantenimiento) y tu TE anaeróbico medio ronda **0.4** (casi sin impacto), tu entrenamiento tiende a caer en la **"zona gris"** (ni base ni calidad) — el error más común en atletas amateur.

### Distribución óptima según ciencia (Modelo Noruego / Seiler)

| Tipo | % sesiones | TE objetivo |
|------|-----------|-------------|
| Rodajes fáciles / Z1-Z2 | **75–80%** | 2.0–3.0 aeróbico / 0.0–0.5 anaeróbico |
| Tempo / umbral / Z3 | **5–10%** | 3.0–4.0 aeróbico / 0.5–1.5 anaeróbico |
| Intervalos VO2max / Z4-Z5 | **10–15%** | 3.5–5.0 aeróbico / 2.0–5.0 anaeróbico |

### Seguimiento

| Periodo | Qué revisar |
|---------|------------|
| **Por sesión** | ¿El TE coincide con el objetivo de esa sesión? |
| **Semanal** | ¿Cuántas sesiones de cada tipo? Calcula el ratio |
| **Mensual** | ¿La distribución cumple el modelo 80/10/10? |

**Acción inmediata:** Si tienes >3 sesiones con TE aeróbico entre 2.5–3.5 y TE anaeróbico entre 1.0–2.0 en la misma semana, estás en "zona gris". Polariza: o más fácil o más duro.

---

## KPI 7 — Sleep Recovery Score

### Qué mide
La **capacidad de recuperación nocturna**, que determina cuánta adaptación real produce el entrenamiento. Sin sueño de calidad, el CTL sube pero las adaptaciones no se consolidan.

La investigación (Walker, 2017; Halson, 2014) muestra que con un score de calidad de sueño por debajo de 50/100, la síntesis proteica muscular puede caer hasta un 18% y el VO2max funcional bajar 2–4%.

### Cómo Garmin calcula el Quality Score
```
Sleep_Score = (tiempo_sueño/8h × 40) + (sueño_profundo/1.5h × 30) + (sueño_REM/1.75h × 20) + (penalización_interrupciones × 10)

Objetivo por fase (adulto atleta):
  Total: 7.5–9h
  Sueño profundo: ≥ 1.5h (20% del total)
  Sueño REM: ≥ 1.75h (22% del total)
  Ligero: resto
```

### Tabla de decisión diaria

| Sleep Score | Acción de entrenamiento |
|-------------|------------------------|
| > 70 | Sesión completa, puedes añadir intensidad |
| 55–70 | Sesión normal, evita intervalos máximos |
| 40–55 | Reduce intensidad 20%, prioriza técnica |
| 25–40 | Rodaje muy suave o descanso activo (yoga/movilidad) |
| < 25 | **Día de descanso total** — el entrenamiento duro con este score produce más daño que beneficio |

### Seguimiento

| Periodo | Acción |
|---------|--------|
| **Diario** | Primera decisión del día antes de planificar la sesión |
| **Semanal** | Si > 3 días con score < 50 en la semana → semana de recuperación automática |
| **Mensual** | Correlacionar score medio con CTL y VO2max. Identifica tu "umbral de sueño" |

### Para mejorar el score
1. Hora de dormir constante (±30 min max, incluido fines de semana)
2. No entrenar a >65% FC_max después de las 19h
3. No cafeína después de las 14h
4. Temperatura habitación: 17–19°C
5. Oscuridad total (sueño profundo mejora 30%)

---

## KPI 8 — Polarization Index (PI)

### Qué mide
El grado en que tu entrenamiento está **polarizado** (extremos de intensidad) vs concentrado en zonas medias. Es el KPI mensual más importante para planificar mesociclos.

### Base científica
Seiler & Tønnessen (2009) demostraron que atletas de elite mundial dedican ~80% del volumen a baja intensidad (Z1/Z2) y ~15-20% a alta intensidad (Z4/Z5), evitando la zona media (Z3). Este modelo ha sido replicado en ciclismo, natación, remo y running.

### Definición de zonas (ejemplo con FC_max ≈ 190 bpm)
```
Ejemplo: FC_max ≈ 190 bpm → LTHR estimada ≈ 169 bpm (89% FC_max)

Zona 1: FC < 133 bpm  (< 70% FC_max) — recuperación/base
Zona 2: FC 133–158 bpm (70–83% FC_max) — aeróbico extensivo  ← Z1+Z2 = 80%
Zona 3: FC 158–170 bpm (83–89% FC_max) — tempo ← EVITAR como zona dominante
Zona 4: FC 170–181 bpm (89–95% FC_max) — umbral ← parte del 20%
Zona 5: FC > 181 bpm  (> 95% FC_max) — VO2max/neuromuscular ← parte del 20%
```
(Sustituye el FC_max del ejemplo por el tuyo para recalcular tus zonas.)

### Cálculo del Polarization Index
```
PI = (% tiempo Z1+Z2) / (% tiempo Z3)

PI > 2.5 → entrenamiento polarizado (óptimo)
PI 1.5–2.5 → semi-polarizado
PI < 1.5 → "zona gris" dominante (subóptimo)
```

### Interpretación

| PI | Diagnóstico | Acción |
|----|------------|--------|
| > 3.0 | Bien polarizado pero quizá demasiado conservador | Añadir 1 sesión VO2max/semana |
| 2.0–3.0 | **Rango óptimo** | Mantener estructura |
| 1.5–2.0 | Semi-polarizado | Convertir sesiones Z3 en Z2 o Z4 |
| < 1.5 | Zona gris | Reestructurar completamente |

### Seguimiento mensual
Revisa el PI junto con el TE anaeróbico medio (KPI 6): una FC media de running baja (zona 2) combinada con TE anaeróbico medio bajo suele indicar que falta el componente de alta intensidad — hay base, pero falta el estímulo que rompe el plateau.

---

## Sistema de Seguimiento Integrado

### Dashboard diario (5 minutos cada mañana)

```
1. Sleep Score de anoche          → ¿Qué tipo de sesión puedo hacer?
2. TSB de hoy                     → ¿Cuánta carga puedo asumir?
3. AEI de ayer (si entrené)       → ¿Cómo respondió el cuerpo?
4. TE de ayer                     → ¿El estímulo fue el correcto?
```

### Revisión semanal (domingo, 15 minutos)

```
1. CTL: ¿Subió o bajó esta semana?
2. ACWR: ¿Estoy en zona segura (0.8–1.3)?
3. TE Distribution: ¿Cumplí el plan 80/10/10?
4. Sleep Score medio: ¿Fue > 50 de media?
5. VO2max: ¿Tendencia estable o en subida?
```

### Revisión mensual (último domingo del mes, 30 minutos)

```
1. CTL inicio vs fin de mes: ¿Subió entre 5–15 puntos? ✓
2. VO2max tendencia 4 semanas: ¿+1 o más?
3. Polarization Index: ¿Cumplió >2.0?
4. AEI tendencia: ¿Mejoró 0.03+ en sesiones comparables?
5. Sleep Score medio: ¿Objetivo >55?
6. Planificar próximo mesociclo según resultados
```

---

## Cómo construir tu propio plan de acción

Con estos 8 KPIs calculados sobre tu propio histórico, prioriza cambios según este orden de impacto típico en corredores amateur:

**1. Sueño antes que volumen.** Si tu Sleep Score medio está por debajo de 50, es casi siempre el cambio de mayor ROI: con un score bajo, una parte significativa del trabajo de entrenamiento no se consolida como adaptación. Mejora el sueño antes de añadir más volumen.

**2. Polariza si tu TE anaeróbico medio es bajo (<0.5-0.8).** Añadir 1 sesión de intervalos VO2max por semana (p. ej. 4–6×4 min al 95% FC_max con 3 min de recuperación) suele mover el VO2max de forma apreciable en 8–12 semanas, si el PI (KPI 8) está en zona gris.

**3. Estabiliza el ACWR.** Si tus semanas varían mucho en volumen, estabilizar la carga en un rango de ACWR 0.9–1.2 durante 3 meses consecutivos produce una adaptación más sólida que cualquier semana récord de volumen.

### Ejemplo de periodización por bloques

```
Bloque 1 (8-10 semanas):  BASE — CTL objetivo +10, ACWR ~0.9, PI>2.5, Sleep>60
Bloque 2 (6-8 semanas):   DESARROLLO — introducir 1 sesión VO2max/semana, CTL +8
Bloque 3 (2-3 semanas):   PEAK — TSB subiendo hacia +15, tapar 10 días antes del objetivo
Bloque 4 (1-2 semanas):   TRANSICIÓN — reducción 40% carga, mantener 1 sesión de calidad
```

---

## Fórmulas de referencia rápida

```bash
# TSB diario
TSB = CTL - ATL

# CTL (actualizar cada día)
CTL_hoy = CTL_ayer + (TSS_hoy - CTL_ayer) / 42

# ATL (actualizar cada día)
ATL_hoy = ATL_ayer + (TSS_hoy - ATL_ayer) / 7

# ACWR semanal
ACWR = ATL / CTL

# AEI (por sesión de running)
AEI = (1000 / pace_min_km × 1/60 × 1000) / FC_media
    = (1000 / pace_min_km) / FC_media  # en m/min por bpm

# Zonas FC — ejemplo con FC_max ~190
Z1: < 133  Z2: 133-158  Z3: 158-170  Z4: 170-181  Z5: > 181

# Polarization Index
PI = tiempo_Z1Z2% / tiempo_Z3%

# LTHR estimada
LTHR = FC_max × 0.89
```

---

## Referencias científicas

- Banister, E.W. (1991). Modeling elite athletic performance. *Physiological Testing of Elite Athletes*.
- Coggan, A. & Allen, H. (2010). *Training and Racing with a Power Meter*. VeloPress.
- Gabbett, T.J. (2016). The training-injury prevention paradox. *British Journal of Sports Medicine*, 50(5), 273-280.
- Halson, S.L. (2014). Sleep in elite athletes and nutritional interventions. *Sports Medicine*, 44(S1), 13-23.
- Plews, D.J. et al. (2013). Heart rate variability in elite triathletes. *International Journal of Sports Physiology and Performance*, 8(4).
- Seiler, S. & Tønnessen, E. (2009). Intervals, thresholds, and long slow distance. *Sportscience*, 13, 32-53.
- Walker, M. (2017). *Why We Sleep*. Scribner.
