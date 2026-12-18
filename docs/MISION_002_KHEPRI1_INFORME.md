# OPERACIÓN EYE OF TRUTH — MISIÓN 002: KHEPRI-1 — Informe de entrega

Fecha: 18-12-2026 · Alcance: `D:\HORUS IA` · Coste incurrido: **0** (ninguna llamada a modelos ni a APIs de pago).
Todo lo que sigue se ha medido en esta máquina (Windows 11, Python 3.13.17, openai 3.26.1, websockets 15.0.1) salvo donde se indica.

## Fase 1 — Estabilización

| Requisito | Implementación | Evidencia |
|---|---|---|
| `calculate_apu` acepta listas y cadenas JSON | `parse_items` acepta lista, cadena JSON, bytes o `{"items": [...]}` | `test_apu.TestInputForms`, `test_tools.test_apu_accepts_list_and_string` |
| Validación de parámetros, unidades, cantidades, precios, precisión e inválidos | Rechaza NaN/Inf, negativos, booleanos, `None`, comas decimales, valores > 1e15, % > 1000; exige que `price_unit` coincida con `unit`; precisión de 60 dígitos (exacta); copia redondeada opcional ROUND_HALF_UP sin tocar el valor exacto; avisos de duplicados, cantidades cero y campos ignorados | 15 pruebas en `test_apu.py`; un producto de 1e15 × 1e15 se mantiene exacto, mientras que el contexto por defecto de Python lo redondearía |
| Una llamada incorrecta no termina el harness | `ToolBox.run` convierte cualquier excepción en `error: …`, salvo `Cancelled` | `test_tools.py` (JSON malformado, tipos erróneos, fallo interno simulado, herramienta inexistente); `test_harness.test_apu_list_call_does_not_end_task` |
| Mensaje final honesto | Es el resultado del ejecutor. Ya no añade «Independent review: PASS/not confirmed». Solo añade «Open items noted in the final review» si quedaron huecos sin corregir. Sin resumen, lista solo los archivos que las herramientas registraron como escritos | `test_harness.TestFlow`, `test_regression.test_final_message_never_claims_review` |
| Recuperación de errores y límites de tiempo | Reintentos para 408/409/429/5xx, conexiones caídas y streams cortados; recorte de contexto ante un 400 por desbordamiento; el planificador y el verificador degradan sin abortar; el ejecutor solo propaga el error si no produjo nada (así el evaluador lo reintenta como «no iniciado»); `bash` limitado por el plazo de la etapa; cierre ordenado cerca del plazo | `test_harness.TestRobustness` (9 casos), `test_e2e_protocol.test_cancel_still_sends_done` |
| Streaming | **Activado por defecto.** `docs/protocol.md` recomienda hacer streaming de las llamadas largas (el proxy cierra conexiones con 30 min de inactividad) y `docs/models.md` confirma que los 11 modelos admiten tool calling con streaming. Se conservan los campos del proveedor (firmas de pensamiento de Gemini, bloques firmados de Claude). `HORUS_STREAM=0` lo desactiva | `test_llm.py` (7 pruebas), `test_harness.test_signature_round_trips_to_next_call` |

## Fase 2 — Integración MCP

- **Auditoría del cliente de `taskbridge.py`**: `MCPClient` es correcto para Streamable HTTP (respuestas JSON y SSE, `Mcp-Session-Id`, `MCP-Protocol-Version`, paginación con `nextCursor`). Limitaciones: un único `timeout_sec` por cliente; el error de respuesta truncada (más de 10 MB) llega como `MCPError`. Ambas se cubren en `horus_mcp.py`.
- **Descubrimiento**: se conecta a cada servidor de `mcp_servers`; un servidor caído se registra en el log y se omite.
- **Selección dinámica**: si el catálogo cabe (48 herramientas o menos y 40.000 caracteres de esquema o menos), todas se exponen directamente. Si no, las 16 más relevantes (palabras de la instrucción + pistas de los roles activos THOTH/MIDAS/DAEDALUS) se exponen directamente, y el resto se busca con `mcp_find` / `mcp_call`.
- **Validación**: argumentos requeridos, tipos declarados, `enum` y `additionalProperties: false`, antes de llamar al servidor.
- **Permisos**: el planificador y el verificador solo pueden llamar a herramientas de lectura (`readOnlyHint` o un verbo de lectura). Una herramienta marcada como destructiva queda solo para el ejecutor.
- **Respuestas extensas**: se recortan a 20.000 caracteres conservando la cabeza y la cola, y el texto completo se guarda en `/tmp/horus_mcp/` dentro del contenedor de la tarea, fuera de los entregables.
- **Red**: todo el tráfico pasa por la petición `http` del protocolo oficial (`taskbridge.mcp_allows` rechaza URL ajenas a la tarea).
- **Pruebas con servidores simulados**: 11 pruebas en `test_mcp.py` (paginación con SSE, servidor caído, validación, permisos, `isError`, contenido de imagen, respuesta de 200.000 caracteres guardada sin pérdida, timeout, catálogo de 301 herramientas), más una tarea de extremo a extremo por WebSocket con MCP.

## Fase 3 — HORUS ADAPTIVE CORE

- `horus_router.triage` es determinista, sin modelo, sin red y sin estado. Usa la instrucción, el inventario de archivos (un único `find` acotado, sin leer contenidos) y los nombres de las herramientas MCP.
- HORUS CORE, AEGIS y OSIRIS están siempre activos. Los especialistas de disciplina se limitan a 1, 2 o 3 según el nivel de complejidad (SIMPLE/STANDARD/COMPLEX), y una disciplina secundaria necesita una señal clara. Los servicios (MIDAS, DAEDALUS, THOTH, THEMIS, ORACLE) solo entran con evidencia. THEMIS ignora un «code» suelto y ORACLE exige un objetivo más trabajo concreto.
- **Sin conversaciones redundantes**: los roles son briefs y permisos dentro de una conversación por etapa. Las etapas comparten un resumen de evidencias (archivos escritos, comprobación de entregables, errores), no transcripciones completas.
- **OSIRIS determinista**: un único `exec` comprueba que cada archivo escrito existe y no está vacío. El resultado llega al verificador.
- **Memoria temporal y aislada**: `Evidence` y `MCPHub` se crean en cada `solve()` y desaparecen con él. No hay escritura a disco ni estado global con contenido de las tareas, y los logs solo llevan nombres de herramientas (`test_sessions_share_no_memory`, `test_logs_hold_no_arguments`).

## Fase 4 — Metodología HELIOS

| Medida | Resultado (`bench/run_bench.py --tasks 30`) |
|---|---|
| Enrutador, 16 casos sintéticos independientes | **14/16**; recall de roles requeridos 0,957; 1 activación prohibida; 1,75 roles opcionales de media |
| APU, 2 casos de referencia calculados a mano | 2/2 |
| Tareas simuladas completadas | 30/30 |
| Latencia del harness por tarea (modelo simulado) | mediana unos 20 ms, p95 unos 130 ms |
| CPU por tarea | mediana unos 16 ms |
| Memoria | pico de asignaciones Python 1,07 MB; pico del proceso 59,4 MB (el contenedor de serve permite 4 GB) |
| Conexión y selección de un catálogo MCP de 500 herramientas | unos 43 ms |
| APU de 1.000 partidas | unos 34 ms |

- **Línea base reproducible**: `bench/baseline.json`; `tests/test_regression.py` falla si se pierde algún caso que antes pasaba o algún valor de referencia.
- **Registro**: `experiments/registro.jsonl` (automático) y `experiments/README.md`. Este último incluye el diario de experimentos (EXP-001 13/16 → EXP-002 14/16, aceptado; 2 fallos pendientes documentados y no sobreajustados) y el esquema para la evaluación real: puntuación, tokens, coste (`null` mientras no haya una tarifa verificada) y categorías de error.
- **Límite**: estas cifras miden el harness con un modelo simulado, no la puntuación de ingeniería.

## Fase 5 — Infraestructura

- Git local inicializado (`main`), con `core.autocrlf=input` y `.gitattributes` con `eol=lf`.
- `.gitignore` excluye `.venv`, `.env*`, `local.env`, credenciales (`*.pem`, `*.key`, `*credentials*.json`, `application_default_credentials.json`, tokens de HF), temporales y `bench/results/`. `artifacts/` **no** se ignora a propósito. El escaneo de secretos no encontró nada.
- `core.symlinks=false` en este clon de Windows. El kit lo rechaza, así que la entrada debe clonarse dentro de WSL (documentado).
- El validador oficial `kit.spec` acepta `submission.yaml` sin errores. `python -m kit validate` no arranca en Windows (`ModuleNotFoundError: fcntl`): el kit exige Linux o WSL2.
- Estrategia WSL2 + Docker en D:, análisis de RAM de las 29 tareas y alternativas remotas: `docs/INFRAESTRUCTURA_WSL2_DOCKER.md`. **Conclusión: la tarea más grande necesita una ranura de 16,25 GB y este equipo tiene 15,8 GB, así que la corrida completa debe hacerse en una VM remota x86-64 (al menos 8 vCPU, 32 GB y 200 GB).**

## Resultados de pruebas

92 pruebas, todas OK, en unos 11 s (`python -m unittest discover -s tests`):

| Archivo | Pruebas |
|---|---|
| `test_core.py` (originales) | 13 |
| `test_protocol.py` (originales) | 1 |
| `test_apu.py` | 15 |
| `test_tools.py` | 11 |
| `test_mcp.py` | 11 |
| `test_router.py` | 10 |
| `test_llm.py` | 7 |
| `test_harness.py` | 18 |
| `test_e2e_protocol.py` | 2 |
| `test_regression.py` | 4 |

Durante el desarrollo aparecieron 3 fallos y los 3 se corrigieron:
- Dos eran de las propias pruebas: una comparación contra el contexto decimal de 28 dígitos de Python, y una búsqueda MCP hecha desde un rol de solo lectura.
- Uno era real, en `run_bench.compare`, y no lo cubría ninguna prueba. Se corrigió y se añadió `test_compare_flags`.

## Requisitos pendientes

1. Que el usuario instale Ubuntu en WSL2 y configure Docker en D: (pasos en `docs/INFRAESTRUCTURA_WSL2_DOCKER.md`).
2. Token de Hugging Face y aceptación de los términos del dataset; después, tabular `memory_mb` de las 29 tareas.
3. Presupuesto aprobado para Vertex AI (harness y juez) y, si se elige, para una VM remota.
4. Primera ejecución de `kit check` (smoke + MCP), y después la línea base oficial: `plan-verify` sin modificar frente a HORUS, con el mismo modelo.
5. Repetir las pruebas con Python 3.12 (la versión del build oficial) dentro de WSL.
6. Repositorio remoto en GitHub para la entrada.

## Dictamen GO/NO-GO

| Ámbito | Dictamen | Evidencia |
|---|---|---|
| Estabilidad del harness (Fase 1) | **GO** | 92/92 pruebas; ninguna llamada mal formada termina la tarea; el mensaje final no declara verificaciones |
| Integración MCP (Fase 2) | **GO para evaluación** | 11 pruebas con servidores simulados más una de extremo a extremo; pendiente de validar con los mundos MCP reales en `kit check` |
| Adaptive core (Fase 3) | **GO condicionado** | Enrutador 14/16 en el benchmark sintético; 2 limitaciones documentadas; su efecto en la puntuación necesita una ablación con un modelo real |
| Metodología HELIOS (Fase 4) | **GO** | Línea base, regresión y registro operativos |
| Infraestructura local (Fase 5) | **NO-GO** hasta completar los pasos del usuario | Sin distro WSL, Docker detenido, RAM insuficiente para la tarea más grande |
| **Envío a la competición** | **NO-GO** | No hay ninguna puntuación oficial medida ni `artifacts/` |

Siguiente hito recomendado: **KHEPRI-2**, en cuanto exista la infraestructura: `kit check` completo y la línea base oficial con presupuesto aprobado.
