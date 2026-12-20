# Misión 013 — OSIRIS: optimización competitiva

Fecha: 2026-12-20 · Rama `v6-osiris` (publicada en el repositorio privado) · Gasto: 0 USD

## Dictamen

| Decisión | Dictamen | Base |
|---|---|---|
| Optimizaciones de OSIRIS | **GO (verificadas de forma determinista)** | 361/361 pruebas; overhead por petición −20,6 % frente a M012, medido sobre los 24 problemas. |
| Comparación directa C1/S1, AMUN frente a OSIRIS | **PENDIENTE: sin cuota hoy** | El balde de 200 k tokens/día de gpt-oss-120b se vació a las 16:40 UTC del 20-12. No se inventó ningún resultado. |
| «OSIRIS supera a AMUN» y paso a V7 | **NO-GO** | Falta la medición en vivo con configuraciones equivalentes. Por regla de la misión, no se avanza a V7. |
| Envío oficial PLE | **NO-GO** | Sin respuesta de Google y sin acceso gratuito al modelo patrocinado. |

## 1. Publicación y respaldo

- `v6-osiris` está publicada en `dyann1984/horus-ia` (privado).
- La etiqueta `osiris-m012` apunta a `be161ba` y sirve de respaldo.
- Commit de esta misión: `05ece3b`.
- `main`, `v5-amun`, `ple-readiness`, `anubis-capabilities` y todas las etiquetas anteriores no se tocaron. No hubo ninguna fusión.

## 2. Hallazgos que guiaron la optimización

Ambos salen de la evidencia de M012.

1. **El límite real es de tokens, no de solicitudes.**
   - El 429 que detuvo V5 C1 fue el TPD de gpt-oss-120b: 200 000 tokens al día.
   - La espera que indica Groq (11 min 40 s para 1 621 tokens) muestra que es un balde que se rellena de forma continua, unos 139 tokens por minuto, es decir, unos 8,3 k por hora.
   - Un problema consume entre 45 k y 60 k tokens, así que caben unas 4 ejecuciones al día. Reducir tokens es la palanca principal.
2. **Dónde se fueron las 18 llamadas de V6 en C1** (reconstruido del checkpoint y los logs):

   | Fase | Llamadas | Detalle |
   |---|---|---|
   | Planificador | ~4 | Escribió un plan de 6 636 caracteres que luego viajó en cada petición del worker. |
   | Worker | 4 | |
   | Revisor AEGIS | 9 | Volvió a abrir los archivos con herramientas. Las **5 llamadas malformadas** ocurrieron aquí. |

## 3. Optimizaciones (commit `05ece3b`)

| Medida pedida | Implementación |
|---|---|
| Selección dinámica de herramientas | Los escritores ANUBIS se ofrecen solo para los formatos que pide la tarea, como en M012. Además: `calculate_apu` solo si la tarea habla de costos; el worker ya no recibe `check_deliverable`, porque sus escrituras se validan al momento; el catálogo PTAH describe en detalle los 5 cálculos más afines a la tarea y nombra los demás, que siguen disponibles. |
| Contexto compacto | Sin conversación de planificación cuando la tarea no tiene archivos de entrada. Cuando sí los tiene, el plan se limita a 12 pasos. La compactación se fija en 16 000 caracteres para **ambas** versiones; la línea base V5 respeta la misma variable. |
| Caché de cálculos deterministas | PTAH ya tenía caché LRU por clave canónica (ORACLE). Se conserva. Además, el revisor recibe el registro de cálculos PTAH en lugar de recalcular. |
| Reutilización de resultados intermedios | El revisor AEGIS recibe el contenido de cada entregable leído por los lectores deterministas (celdas de XLSX, texto de DOCX, salida de los scripts ejecutados, miembros del ZIP, entidades de DXF/IFC). Solo abre un archivo si algo no aparece ahí. |
| Validación anticipada de entregables | Justo después de escribir un entregable requerido, se abre (o se ejecuta, si es un script) y el resultado se agrega a la respuesta de esa misma herramienta. El defecto se corrige en el turno, sin esperar una ronda de reparación. |
| Errores de llamadas a herramientas | Ver la sección 4. |

**Medición determinista** (`bench/osiris/overhead.py`, sin modelo; datos en `bench/experimental/osiris/overhead_m013.json`). Son caracteres fijos que viajan en cada petición (especificaciones de herramientas), sumados sobre los 24 problemas:

| Versión | Especificaciones de herramientas (24 problemas) | C1 | S1 |
|---|---|---|---|
| V5 AMUN (`c41d1d9`) | 129 498 | 5 783 | 5 855 |
| V6 M012 (`be161ba`) | 171 237 | 7 619 | 8 319 |
| **V6 M013 (`05ece3b`)** | **135 906 (−20,6 %)** | **5 877** | **6 482** |

Los ahorros estructurales (sin planificador en tareas sin archivos, revisor sin reabrir archivos) son mayores que estos, pero **solo se pueden confirmar en vivo**. Sobre la traza de C1 se esperarían unas 6 a 8 llamadas en lugar de 18. Es una expectativa, no un resultado.

## 4. Errores de generación de llamadas a herramientas

- **Causa:** gpt-oss en Groq a veces emite argumentos que no son JSON válido. Groq responde 400 `tool_use_failed` e incluye la generación cruda en `failed_generation`. El arnés descartaba esa copia, por eso M012 no pudo diagnosticar las 5 fallas de C1.
- **Cambios:**
  1. La copia del proveedor se conserva (`StreamBadRequest.body`) y se registra en el log, primeros 300 caracteres.
  2. **Rescate sin reintento:** si la copia contiene una llamada a una herramienta de la petición con argumentos legibles en modo tolerante (formato harmony `to=functions.X<|message|>{…}`, objeto `{name, arguments|parameters}`, bloques ```json, saltos de línea crudos dentro de cadenas), la llamada se ejecuta directamente. No se gasta otra muestra.
  3. Si no hay rescate, se envía **una sola** nota correctiva (JSON válido, escapar comillas y saltos de línea, contenidos largos por partes), que se retira cuando la llamada siguiente sale bien. Así se evita volver a muestrear el mismo contexto, que en C1 falló 5 veces seguidas.
  4. Las llamadas a herramientas inexistentes (por ejemplo `python`) no se rescatan: se vuelven a pedir con la nota.
- **Pruebas:** rescate harmony, rescate JSON y casos que no se pueden rescatar; nota única que se retira; los otros errores 400 siguen fallando.

## 5. Inferencias reales en esta misión

**Ninguna nueva.** El balde de gpt-oss-120b quedó vacío a las 16:40 UTC del 20-12, al cerrar M012.

| Fuente | Estado |
|---|---|
| Resultados vivos válidos | Son los de M012: V6 C1 PASS con `088e5e5` y V5 S1 PASS con `c41d1d9`. |
| Comparabilidad | V5 S1 corrió con compactación de 60 000; ninguno de los dos se ejecutó en la misma configuración que la otra versión. |
| Comparación directa | Todavía no existe. |

**Preparado para la medición** (no consume nada hasta que se lance):

- En el Codespace, `/workspaces/osiris-v6` está en `05ece3b` (pruebas OSIRIS en verde allí) y `/workspaces/osiris-v5` en `c41d1d9`.
- El lanzador `/workspaces/osiris_m013.sh` usa:
  - gpt-oss-120b, `REASONING_EFFORT=low`, `MAX_OUTPUT_TOKENS=8000`, `HORUS_COMPACT_CHARS=16000` y 1200 s por problema, idénticos para ambas versiones;
  - un estado nuevo en `/workspaces/osiris-m013`.
- El orden empieza por C1 y S1, y alterna qué versión va primero.
- Es reanudable y se detiene solo al agotar la cuota diaria o al llegar al plazo.
- **Ventana propuesta:** 12:00–14:40 UTC, con el balde casi lleno (unos 160 k tokens el 21-12). No arranca ninguna ejecución después de las 14:40, así que no se cruza con la tarea AMUN de las 15:20 UTC, que usa gpt-oss-20b y puede tardar hasta 5 h.
- **Costo previsto:** C1+S1 en ambas versiones necesita entre 150 y 170 k tokens, un día de cuota. Los 48 casos completos necesitan entre 8 y 12 días gratuitos.

El Codespace quedó apagado.

## 6. Campaña AMUN

No se tocó. La tarea programada del 21-12 a las 15:20 UTC sigue habilitada y sus resultados se conservan.

## 7. Organizadores y acceso patrocinado

- **Correo:** el hilo del 18-12 a ple-bench@google.com sigue sin respuesta, revisado de nuevo hoy.
- **Rutas documentadas en el kit** (`docs/models.md`):
  - Los modelos `google-cloud/<id>` se sirven en la evaluación oficial.
  - En local requieren un proxy propio sobre Vertex AI, facturado al proyecto propio: queda excluido por el presupuesto de 0 USD.
  - También se admite «cualquier otro proxy LiteLLM u OpenAI-compatible que sirva esos nombres», que es como usamos gpt-oss-120b de Groq para desarrollo local.
- **Conclusión:** no hay una ruta gratuita autorizada hacia los modelos patrocinados. Solo los organizadores pueden abrir una.

## 8. Métricas comparativas: estado

| Métrica | V5 AMUN | V6 OSIRIS | ¿Comparable? |
|---|---|---|---|
| Precisión | S1 1/1 | C1 1/1 | No: problemas distintos. |
| Tiempo, tokens y llamadas | S1: 277 s, 45,2 k tokens, 11 llamadas | C1: 412 s, 60,7 k tokens, 18 llamadas (código M012) | No |
| Errores recuperados | 0 registrados | 5 llamadas malformadas y 1 campo rechazado | Parcial |
| Calidad de entregables (lectores externos) | 3/3 | 2/2 | No |
| Overhead por petición, 24 problemas | 129 498 caracteres | 135 906 caracteres | **Sí, determinista** |

La comparación vigente se completará con la campaña M013. Hasta entonces, la superioridad de OSIRIS no está demostrada.
