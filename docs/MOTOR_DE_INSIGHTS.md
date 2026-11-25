# Motor de insights — Especificación

> Esto es lo que diferencia la app de "un dashboard más": no enseñar números,
> sino decir qué hacer y por qué, combinando señales como lo haría un
> entrenador que te conoce, no mostrando cada métrica por separado.

## Principio rector: insights compuestos, no señales aisladas

El modelo impulse-response de Banister (1991) — la base de todo este sistema
(CTL/ATL/TSB) — ya asume que fitness y fatiga son un **sistema acoplado**, no
dos números independientes. El error de la mayoría de dashboards es romper
esa idea en la interfaz: mostrar TSB en una tarjeta, ACWR en otra, sueño en
otra, cada una con su propio semáforo, y dejar que el usuario haga él mismo
la síntesis.

Este motor hace la síntesis. Nunca enseña una señal sola si hay una segunda
señal que la agrava o la contradice — porque el riesgo real casi nunca es
aditivo, es **sinérgico**: un ACWR de 1.4 con sueño de 70/100 no es lo mismo
que un ACWR de 1.4 con sueño de 35/100, aunque el ACWR sea idéntico en ambos
casos (Gabbett, 2016; Halson, 2014). El motor debe detectar esa combinación,
no mostrar dos tarjetas separadas que el usuario tiene que cruzar mentalmente.

## Señales de entrada (todas ya calculadas en el pipeline)

| Señal | De dónde sale | Rango normal |
|---|---|---|
| TSB (CTL−ATL) | `load_atl_ctl()` | ver KPI 3 |
| ACWR + estado Garmin | `load_atl_ctl()` | 0.8–1.3 óptimo (Gabbett 2016) |
| Tendencia CTL 7d | diff vs hace 7 días | subiendo = bloque de carga en marcha |
| Sleep Score (anoche, media 7d) | `compute_sleep_score()` | ver KPI 7 |
| AEI tendencia 7d vs 30d | `compute_aei()` | subiendo = mejora aeróbica real |
| Distribución TE / Polarization Index (28d) | `compute_te_distribution()` | 80/10/10 ideal (Seiler, 2009) |
| Días desde la última sesión de calidad | derivado de `te_dist` por fecha | — |
| VDOT actual / tier | `build_predictions()` | ver KPI 1 |

## Reglas — por orden de prioridad (la primera que aplica gana el insight PRIMARIO)

El insight primario es **uno solo** — la decisión de hoy. El resto de señales
relevantes aparecen como insights secundarios (máx. 2), nunca como lista
plana de "todo lo que está raro".

| # | Condición (combinada) | Insight primario | Por qué (referencia) |
|---|---|---|---|
| 1 | ACWR > 1.5 **y** Sleep Score < 50 | "Descanso total — riesgo compuesto" (rojo) | Gabbett (2016): ACWR>1.5 multiplica x2-4 el riesgo de lesión. Halson (2014): con sueño <50, la síntesis proteica cae 18%, así que el cuerpo tampoco puede absorber la carga ya acumulada. Las dos cosas juntas no se promedian, se multiplican. |
| 2 | ACWR > 1.5 (solo) | "Reduce carga ya — ACWR en zona de riesgo" (rojo) | Gabbett (2016), umbral validado en rugby/fútbol/atletismo. |
| 3 | Sleep Score < 35 (solo) | "Prioriza dormir — no sesión dura" (rojo) | Halson (2014): por debajo de 25-35, el daño del entrenamiento duro supera el beneficio. |
| 4 | ACWR 1.3–1.5 **y** ≥3 noches de Sleep Score <50 en 7d | "Semana de bajar intensidad" (ámbar) | Combinación carga moderada-alta + deuda de sueño acumulada, no solo un mal dato puntual. |
| 5 | TSB entre −5 y +10 **y** Sleep Score ≥55 | "Sweet spot — entrena con calidad" (verde) | Zona de adaptación óptima (Banister, 1991); sueño adecuado para consolidarla. |
| 6 | Polarization Index < 1.5 **y** ≥10 días sin sesión de calidad | "Rompe la zona gris — mete una serie" (ámbar) | Seiler (2009): la zona gris (ritmo medio constante) no genera ni recuperación ni adaptación; el PI bajo + ausencia prolongada de calidad lo confirma como patrón, no un día suelto. |
| 7 | TSB > +25 | "Añade carga — estás perdiendo forma" (ámbar) | Demasiados días sin estímulo suficiente diluye el CTL acumulado. |
| 8 | AEI bajando >0.02 en 7d **y** ACWR >1.0 | "Fatiga acumulada probable, no pérdida de forma" (ámbar) | Un AEI que cae mientras la carga sube es la señal más temprana de fatiga (más sensible que VO2max — KPI 5), antes de que aparezca en el rendimiento. |
| 9 | Ninguna de las anteriores | "Entrena según el plan" (verde/neutro) | Sin señales de alarma ni de oportunidad especial. |

**Insights secundarios** (hasta 2, solo si no están ya cubiertos por el primario):
- Tendencia de CTL (↑/↓/→) — contexto de si el bloque de carga actual está consolidando.
- Distribución TE de los últimos 28 días, si no disparó la regla 6.
- VDOT/tier, solo si cambió de categoría en las últimas 4 semanas (evita ruido).

## Formato de salida esperado

```json
{
  "primary": {"title": "...", "why": "...", "severity": "danger|warning|success|neutral", "rule": 1},
  "secondary": [{"title": "...", "detail": "..."}]
}
```

`why` siempre en una frase, citando el dato concreto (no la regla genérica) —
ej. "ACWR 1.62 y sueño medio 42/100 esta semana", no "carga alta y mal sueño".

## Qué sustituye esto

- `daily_decision()` (línea ~832 de `build_dashboard.py`): se queda como
  fallback de severidad visual, pero la frase y el "por qué" los decide este
  motor.
- `generate_coach_advice()`: sus 4 reglas (status Garmin, banda de carga,
  sueño, VDOT) se integran como condiciones de entrada de la tabla de arriba
  en vez de vivir como 4 tarjetas independientes.

## Referencias
Banister EW (1991) · Gabbett TJ — BJSM (2016) · Halson SL — Sports Medicine (2014) · Plews DJ et al. (2013) · Seiler S & Tønnessen E — Sportscience (2009)
