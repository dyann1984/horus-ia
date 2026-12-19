# HORUS V4 — PHARAOH — Informe técnico

Fecha: 18-12-2026 · Rama `v4-pharaoh` (desde el commit certificado `096e46c`) · Presupuesto: 0 USD · Gasto real: **0 USD**

**Importante:** todos los resultados de este informe son experimentales e internos de HORUS. **No son resultados de PLE.** Los archivos llevan `"official": false`, y el ejecutor se niega a escribir dentro de `artifacts/`.

## 1. Respaldo y aislamiento de V3

- Etiqueta `v3-certified` en `096e46c`, subida al repositorio privado.
- Respaldo completo `D:\HORUS_BACKUPS\horus_v3_certified_20261218T183441.bundle`, verificado con `git bundle verify`.
- V4 se desarrolla solo en la rama `v4-pharaoh`. La rama `feature/horus-phoenix-cloud` no se tocó.
- El panel del Codespace sigue sirviendo la versión V3 certificada (`horus-phoenix`, `healthy`).
- Las comparaciones usan un *worktree* de solo lectura de V3, sin modificarlo.

## 2. Benchmark PHARAOH: 135 problemas independientes

`bench/pharaoh/problems.py` contiene 27 familias × 5 variantes:

| Disciplina | Problemas | Familias |
|---|---|---|
| Estructural / geotécnica | 40 | viga simplemente apoyada (carga distribuida y puntual), voladizo (puntual y distribuida), sección rectangular, esfuerzo combinado, asentamiento elástico, consolidación |
| Eléctrica | 25 | potencia trifásica y monofásica, caída de tensión, divisor de tensión, resistencias en paralelo |
| Hidráulica | 25 | Manning rectangular y trapecial, Hazen-Williams, tubería turbulenta (Colebrook), tubería laminar |
| Mecánica / térmica | 30 | gas ideal, calor sensible, Carnot, muro compuesto, intercambiador a contraflujo y en paralelo (ε-NTU) |
| Financiera | 15 | costo de ciclo de vida nivelado, con escalamiento y con valor de rescate |

- Las referencias se calculan con expresiones cerradas de libro de texto, en código que **no importa PTAH**; una prueba lo verifica.
- Colebrook se resuelve con su propio punto fijo.
- Los parámetros salen de semillas fijas: el conjunto es reproducible y propio, y no procede de datos de evaluación.
- Los problemas citan métodos, no cláusulas de normas.

## 3. Componentes nuevos

| Objetivo | Implementación | Verificación |
|---|---|---|
| THOTH (evidencia verificable) | `thoth/`: índice BM25 por tarea sobre los documentos de la propia tarea (texto y PDF con `pdftotext`). Cada cita lleva archivo, líneas y SHA-256. `locate` comprueba una norma y una cláusula, o responde «no encontrado». No incluye ninguna base de normas: no puede inventar referencias. Se expone como herramienta `thoth_search`. | Pruebas: búsqueda, ubicación, cláusula ausente, «en 2026» no se confunde con EN, indexado a través de la sesión |
| AEGIS GATE 2: fórmulas | `ptah/formulas.py`: recálculo independiente con forma cerrada para 15 de las 27 calculadoras. Los casos sin forma cerrada (vigas generales, armaduras, redes) no reciben dictamen. | Detecta un resultado alterado; no da dictamen sobre una viga general |
| AEGIS GATE 3: física | `ptah/physics.py`: temperaturas absolutas > 0 K, eficiencias en [0, 1], COP > 0, S² = P² + Q², balance de potencia en CC, segunda ley en intercambiadores, coherencia entre régimen y Re | Prueba con una eficiencia de 1,2 |
| AEGIS GATE 4 y 6: normas | Las fuentes de los límites se localizan con THOTH en los documentos de la tarea. Si no aparecen, el resultado es UNKNOWN, no PASS. Las normas citadas en los entregables también se buscan. | Pruebas: localizada, no encontrada y entregable |
| Tokens | Trazabilidad de PTAH (fórmula, referencias, supuestos, validez) una vez por cálculo y tarea; 9 cifras significativas; compactación proactiva de resultados antiguos en el harness | Pruebas y medición (sección 4) |
| Cuotas y concurrencia | Ritmo proactivo por tokens por minuto; aprende los límites que declaran los 429; la cuota diaria agotada se reporta de inmediato (402, sin reintentos inútiles); límite de concurrencia por proveedor; el texto del límite se conserva en las trazas sin el ID de la organización | Pruebas con reloj simulado |
| Vertex AI | Ruta `vertex` mediante el proxy del kit de PLE, declarada como de pago y **cerrada** con presupuesto 0 USD y sin `HORUS_ENABLE_VERTEX=1`. `bench/vertex_readiness.py` diagnostica sin conexión qué falta. | Prueba: no elegible a 0 USD, ni siquiera con clave e interruptor activos |
| Separación de resultados | `bench/experimental/` con `official: false`; rechazo de `artifacts/` | Prueba de rechazo |

## 4. Resultados V3 contra V4 (GitHub Codespace, 2 núcleos y 8 GB)

### Modo motor (135 problemas, sin modelo)

| Métrica | V3 (`096e46c`) | V4 (`8be4cb2`) |
|---|---|---|
| PTAH dentro de 1e-4 de la referencia | 130/135 | 130/135 |
| Valores declarados verdaderos aceptados por GATE 2 | 135/135 | 135/135 |
| Valores declarados con un 5 % de error rechazados por GATE 2 | 135/135 | 135/135 |
| **Fallo del motor inyectado (+5 %) detectado por AEGIS** | **0/135** | **120/135** |
| Auditoría de fórmulas aplicada | — | 120 problemas |
| Reglas físicas aplicadas | — | 55 problemas |
| Tokens del resultado de la herramienta, primera llamada | 46.676 | 44.418 (−4,8 %) |
| **Tokens del resultado, llamada repetida del mismo cálculo** | 46.642 | **26.882 (−42,4 %)** |
| Mediana por cálculo | 0,39 ms | 0,49 ms |

- **Las 5 diferencias de PTAH son todas de Hazen-Williams (0,05–0,08 %).** PTAH usa el exponente D^4,8704, una variante documentada en su fórmula, y el enunciado usa 4,87. Es una diferencia de convención, no un error de cálculo. **PTAH no se ajustó al benchmark.**
- **Los 15 fallos inyectados que V4 no detecta** son los de esfuerzo combinado y de redes de CC. En esos casos no existe auditoría de forma cerrada, y el fallo afecta a una tensión de nodo sin romper el balance de potencia.

### Modo en vivo (Groq, `openai/gpt-oss-20b`, los mismos 10 problemas: 2 por disciplina; V3 `096e46c`, V4 `1df59d3`)

| Métrica | V3 | V4 |
|---|---|---|
| Problemas correctos (tolerancia 0,5 %) | 8/10 | 8/10 |
| Llamadas exitosas al modelo | 25 | 22 |
| **Respuestas 429** | **8** | **0** |
| Tokens totales | 35.132 | 32.022 (−8,9 %) |
| Tokens por problema resuelto | 4.392 | 4.003 |
| Latencia mediana por llamada | 554 ms | 431 ms |
| Tiempo total | 163 s | 306 s |
| Costo | 0 USD | 0 USD |

- **Los dos fallos son los mismos en V3 y en V4:** Manning rectangular y trapecial. Se leyó el JSON de respuesta, pero no las claves pedidas.
- Repetí esos dos problemas con V4 guardando el texto de la respuesta, y pasaron 2/2. **Esa repetición no se suma al marcador:** atribuyo los fallos originales a la variación del muestreo, sin la respuesta bruta para confirmarlo.
- **V4 tarda más en total porque espera antes de cada llamada para no superar la cuota.** Usa el límite de 8.000 tokens por minuto de la tabla de Groq. En esta ejecución eso eliminó los 429, pero puede ser conservador para el modelo de 20b.

## 5. Regresión y kit oficial

| Comprobación | V3 | V4 |
|---|---|---|
| Suite unitaria (Codespace) | 222/222 | 238/238; también 238/238 en local |
| Laboratorio MAAT | 18/18, fallos 12/12, 34.945 llamadas de fuzzing, 0 defectos | idéntico |
| Auditoría de compatibilidad | — | ok, 61 archivos |
| `kit validate` / `kit build` | ok / PASS | ok / **PASS** (115 MiB, 76 s, imagen `plebench-serve:28c311ca3c1ad200`, que importa `thoth`, `formulas` y `physics` sin red) |
| `kit check --no-smoke` | FAIL en «model» | FAIL en «model»: igual que V3, porque requiere el proxy de Vertex |

## 6. Respaldos

- `D:\HORUS_BACKUPS\horus_v3_certified_20261218T183441.bundle`: V3 antes de cualquier cambio.
- `D:\HORUS_BACKUPS\pharaoh_cloud_results_20261218T191357.tgz`: resultados y trazas de la nube.
- Al cierre, un *bundle* de V4 (ver la certificación).
- Todos los resultados están también en el repositorio privado, en `bench/experimental/` y `HORUS_V4_BENCHMARK.json`.

## 7. Límites de la evidencia

- La comparación en vivo cubre 10 de los 135 problemas, por la cuota diaria de tokens del nivel gratuito; el modo motor sí cubre los 135. Con la cuota gratuita, los 135 problemas en vivo requieren varios días.
- La comparación en vivo usó `gpt-oss-20b` para ambas versiones. La cuota diaria de `gpt-oss-120b` ya se había consumido casi por completo en las ejecuciones de V3 de ese mismo día.
- Las ejecuciones en vivo son únicas y secuenciales (primero V3, luego V4), así que tienen ruido de muestreo.
- No se repitió en vivo el harness completo (planificación, trabajo y verificación) con V4; su compactación está cubierta por pruebas unitarias.
- THOTH no se ejercitó en vivo, porque los problemas no incluyen documentos.
- La inyección de fallos usa el mismo tipo de fórmulas que el benchmark. Demuestra la nueva capacidad de AEGIS para recalcular, no su cobertura en tareas arbitrarias.
