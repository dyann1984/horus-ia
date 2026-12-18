# Registro de experimentos HORUS (metodología HELIOS)

Este registro solo contiene resultados medidos. Un experimento fallido se registra igual que uno exitoso.

## Archivos

| Archivo | Contenido |
|---|---|
| `registro.jsonl` | Una línea por ejecución de `bench/run_bench.py`, escrita automáticamente |
| `../bench/results/*.json` | Resultado completo de cada ejecución del benchmark |
| `../bench/baseline.json` | Línea base que protege `tests/test_regression.py` |
| `eval_runs.jsonl` (se creará al haber evaluación real) | Una línea por tarea evaluada con el kit oficial (esquema abajo) |

## Esquema para evaluaciones reales (`eval_runs.jsonl`)

Se rellena **solo** a partir de `runs/<run>/results.json` del kit oficial. No se escribe a mano ninguna puntuación.

```json
{
  "run": "horus-khepri-20270105-101500",
  "date": "2027-01-05T10:15:00Z",
  "git": "<sha del harness>", "dirty": false,
  "model_api": "google-cloud/<id>", "reasoning_effort": "high",
  "task": "<id de la tarea dev>", "grading": "checks|rubric|checks-judge",
  "score": 0.0, "status": "ok|error|timeout|unmeasured",
  "runtime_s": 0, "input_tokens": 0, "output_tokens": 0, "cache_read_tokens": 0,
  "cost_usd": null,
  "cost_basis": "tokens x price per token from the provider's price page on <date>, or null",
  "errors": ["<categoría>"],
  "ablation": "base|+mcp|+router|-aegis|...",
  "notes": ""
}
```

- `cost_usd` queda en `null` mientras no se tenga la tarifa vigente documentada; nunca se estima con precios inventados.
- Categorías de error: `harness-crash`, `protocol`, `model-4xx`, `model-5xx`, `timeout`, `deliverable-missing`, `format`, `wrong-number`, `judge-failed`.
- Las tareas de test ocultas **nunca** se registran (regla de juego limpio). Solo se registran tareas del dev set y del holdout sintético propio.

## Diario de experimentos

| ID | Fecha | Cambio | Resultado medido | Decisión |
|---|---|---|---|---|
| EXP-001 | 18-12-2026 | Línea base del benchmark sintético (16 casos de enrutador, 2 APU, 30 tareas simuladas) | Enrutador 13/16, recall 0,913, 1 activación prohibida; APU 2/2; mediana 21,6 ms por tarea simulada | Se registra como base v0 |
| EXP-002 | 18-12-2026 | Formas verbales de optimización (`minimizes`, `optimizing`…) en ORACLE; `slab`, `girder` y `joist` en ATLAS | Enrutador 14/16, recall 0,957; APU 2/2; pico del proceso 59,4 MB | **Aceptado**, línea base guardada |
| EXP-002-F1 | 18-12-2026 | Fallo pendiente: `syn-05-apu` activa ATLAS por «concrete» en una tarea de costes | Falso positivo; el coste es un brief extra en el prompt | No se corrige (corregirlo sería sobreajustar); se revisará con datos reales |
| EXP-002-F2 | 18-12-2026 | Fallo pendiente: `syn-16-multi-discipline` no activa ATLAS como segunda disciplina (1 señal frente a 2 de TESLA) | Recall incompleto en tareas multidisciplina | Hipótesis para PTAH: el umbral secundario debería depender del nivel de complejidad; requiere ablación |

## Límites de lo medido

El benchmark sintético mide el comportamiento y el coste computacional del harness con un modelo simulado. **No mide la puntuación de ingeniería.** Esa puntuación solo puede salir de `eval/run.py` con un modelo real, lo que requiere un presupuesto autorizado.
