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
| EXP-002-F2 | 18-12-2026 | Fallo pendiente: `syn-16-multi-discipline` no activa ATLAS como segunda disciplina (1 señal frente a 2 de TESLA) | Recall incompleto en tareas multidisciplina | Hipótesis para PTAH: el umbral secundario debería depender del nivel de complejidad; requiere ablación (no abordada en PTAH) |
| EXP-003 | 18-12-2026 | PTAH lab, primera corrida (`bench/ptah_lab.py`) | Desarrollo 21/21; **validación 21/21 en su única corrida**; 11/11 unidades incompatibles rechazadas; 9/9 relaciones metamórficas; detección de afirmaciones erróneas 1,0 y falsas alarmas 0,0; 4/6 fallos inyectados detectados | Validación medida una sola vez y sin ajustes posteriores |
| EXP-003-F1 | 18-12-2026 | Caso extremo `de6` (desarrollo): diseñado como «nodo flotante», pero el circuito sí tiene solución única | Error del caso, no del motor | Caso corregido (isla `3-4` sin referencia); línea base `bench/ptah_baseline.json` guardada después |
| EXP-003-A1 | 18-12-2026 | Ablación: verificaciones cruzadas desactivadas | Fallos inyectados detectados: 4/6 con verificaciones cruzadas, 2/6 sin ellas (Colebrook ×1,15 y ε-NTU erróneo solo los detectan las verificaciones cruzadas) | Se mantienen las verificaciones cruzadas |
| EXP-003-A2 | 18-12-2026 | Fallos no detectados: Nq ×1,2 (compartido por todos los métodos de Nγ) e inercia de sección ×1,1 | Ninguna comprobación independiente cubre esos valores | Limitación documentada; candidatos a verificación por un segundo método en MAAT |
| EXP-003-A3 | 18-12-2026 | Ablación de presupuesto de malla (viga con carga trapezoidal parcial y voladizo) | low 40 elementos, 2,8 ms; normal 159, 15 ms; high 479, 141 ms; momento igual a 1,7e-8; flecha máxima difiere 1,3e-4 (low) y 4,4e-5 (normal) respecto de high | Momentos y reacciones no dependen de la malla; la flecha máxima, sí (muestreo en nodos) |
| EXP-004 | 18-12-2026 | MAAT: segundos métodos (Reissner, integración b(y)), AEGIS endurecido, caché LRU por SI | Validación MAAT **18/18 en corrida única** (commit 8fe3a2c); regresiones frente a PTAH: ninguna; fallos 12/12; fuzzing 34.945 llamadas, 0 defectos | Aceptado |
| EXP-004-F1 | 18-12-2026 | Falsa alarma heredada: voladizo con momento puro daba GATE 3 FAIL (ruido FE 9,5e-6 N frente a un umbral basado en la carga neta 0) | Presente en la línea base PTAH (`v04`) sin reportar | Umbral escalado con Σ\|cargas\| y Σ\|M\|/L; pruebas añadidas |
| EXP-004-F2 | 18-12-2026 | Fuzzer, primera corrida: 107 defectos (ZeroDivision en unidades, subnormales, TypeError en armaduras, NaN en eco) | Errores no controlados | Corregidos; 0 defectos en 5 semillas |
| EXP-004-A1 | 18-12-2026 | Ablación de la clave de caché | 30/40 aciertos con la clave SI frente a 0/40 con la clave cruda; 29 frente a 58 ms | Clave SI |
| EXP-004-A2 | 18-12-2026 | Ablación LRU frente a llenar y detener | Entrada frecuente tardía: 18/19 frente a 0/19 aciertos | LRU |
| EXP-003-A4 | 18-12-2026 | Ablación de la caché de ORACLE (50 llamadas idénticas) | 22,7 ms con caché frente a 1049 ms sin ella | Se mantiene la caché por tarea |

## Límites de lo medido

El benchmark sintético mide el comportamiento y el coste computacional del harness con un modelo simulado. **No mide la puntuación de ingeniería.** Esa puntuación solo puede salir de `eval/run.py` con un modelo real, lo que requiere un presupuesto autorizado.
