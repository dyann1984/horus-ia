# Clasificación de las 29 tareas de desarrollo

Fecha: 28 de diciembre de 2026. Sirve para elegir el orden de la campaña con 200,000 tokens gratuitos al día (una tarea diaria).

**Qué es dato y qué es estimación.** Los archivos, los MB, el juez y el tipo de puntuación salen de los metadatos y enunciados públicos del conjunto de datos. La dificultad, el consumo y la probabilidad son juicio propio: ninguna tarea de esta lista ha puntuado todavía por encima de 0.0. «Probabilidad» es la de obtener *algún* punto con gpt-oss-120b en la cuota gratuita, no la de resolver la tarea.

El consumo está limitado por el presupuesto del harness (`HORUS_RUN_TOKENS`, 150,000 por tarea); «tope» indica que probablemente lo agote.

| Orden | Tarea | Archivos / MB | Juez | Puntos parciales | Dificultad | Consumo | Probabilidad |
|---|---|---|---|---|---|---|---|
| 1 | data-center-site-model | 7 / 0.0 | No | Sí: la mitad de la fracción de 17 requisitos si el IFC es válido | Alta | 100-150K | Media |
| 2 | seismic-diaphragm-shear | 43 / 10.1 | No | Sí | Alta | tope | Media-baja |
| 3 | roof-deck-design | 34 / 4.3 | No | Sí | Alta | tope | Media-baja |
| 4 | wind-diaphragm-shear | 40 / 3.6 | No | Sí | Alta | tope | Media-baja (0.0 en dos pilotos) |
| 5 | data-hall-device-takeoff | 41 / 37.2 | No | Sí | Alta (planos) | tope | Baja |
| 6 | division-26-specifications | 127 / 21.5 | No | Sí | Alta | tope | Baja |
| 7 | mv-conveyance-study | 69 / 27.9 | No | Sí | Alta | tope | Baja |
| 8 | heat-rejection-life-cycle-cost | sin medir | No | Sí | Alta | tope | Baja |
| 9 | cooling-water-flush-plan | 54 / 20.2 | No | Sí | Alta | tope | Baja |
| 10 | landscape-sheet-revision | 113 / 2.0 | Sí | No consta | Media | 100-150K | Baja |
| 11 | fire-test-validation-memo | 51 / 1.2 | Sí | No consta | Media | 80-120K | Baja (0.0 medido) |
| 12 | lv-cable-sizing | 33 / 3.6 | Sí | Sí | Muy alta | tope | Baja |
| 13 | frame-extension-method | 36 / 63.4 | No | Sí | Muy alta | tope | Baja |
| 14 | foundation-strategy | 51 / 107.9 | Sí | Sí | Muy alta | tope | Baja |
| 15 | eor-review-corrections | 95 / 18.3 | Sí | Sí | Muy alta | tope | Baja |
| 16 | data-hall-mep-routing | 10 / 1.4 | No | Solo tras tres filtros eliminatorios | Muy alta | tope | Muy baja |
| 17 | data-hall-mep-routing-offset | 10 / 1.4 | No | Solo tras tres filtros eliminatorios | Muy alta | tope | Muy baja |
| 18-29 | backfeed-energization-reply, emergency-spillway-check, engineers-estimate-check, fill-compaction-acceptance, fire-solve-convergence, footing-settlement-verification, les-mesh-resolution, permission-to-operate-memo, pre-application-capacity-response, shoring-design-verification, solar-supplemental-review, solar-witness-test-package | 2,300-3,160 / 33-48 cada una | Sí | No consta | Alta: entorno MCP con miles de archivos | tope | Muy baja |

Todas dan 6 horas al agente, así que el límite real es la cuota diaria, no el tiempo.

## Criterio del orden

1. Puntos parciales declarados y evaluador programático: un entregable incompleto pero válido ya puede sumar, y no gasta la cuota del juez.
2. Poco que leer: leer es lo que agotó la cuota en la primera tarea oficial.
3. Las doce tareas con servidor MCP quedan al final: necesitan más lectura, más espacio en disco y juez.

Del 29 de diciembre al 4 de enero caben como máximo siete tareas, si cada día se recupera la cuota completa.
