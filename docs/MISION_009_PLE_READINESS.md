# Misión 009 — HORUS: preparación para la competición PLE

Rama `ple-readiness` (creada en 7958da5). Fecha: 2026-12-19/20 (UTC). Presupuesto gastado: **0 USD**.
Fuentes: kit oficial `google/ple` en 5cf736f (`docs/models.md`, `docs/artifacts.md`, `docs/rules.md`,
`kit/README.md`, `eval/dev_set.yaml`), páginas `ple-bench.com/competition/{agents,guide}` y ejecuciones propias.
Ninguna cifra de este informe procede de una inferencia que no se haya ejecutado.

## 1. Dictamen

| Ámbito | Dictamen | Motivo |
|---|---|---|
| Arnés técnico (protocolo, herramientas, MCP, cancelación, contenedor oficial) | **GO** | `kit check --cancel-test` oficial pasa **todas** sus etapas (§4), tras corregir dos defectos reales que el propio kit descubrió. |
| Entrega oficial a Kaggle | **NO-GO** | Sin acceso de 0 USD a un modelo `google-cloud/*` no se pueden producir los `artifacts/` obligatorios (§3). Groq no sirve para ello y no se ha usado para ello. |
| Certificación AMUN (V5) | **Pendiente** | La campaña en vivo sigue en 16/40 problemas por cuota de Groq (§6); hay un caso CERTIFICADO e incorrecto sin resolver. |

Fecha límite publicada en ple-bench.com: **2027-01-05**.

## 2. Modelos patrocinados y contrato del evaluador

Los 11 modelos `google-cloud/<id>` (todos con llamada a herramientas): gemini-4-argon, gemini-4-carbon,
gemini-4-neon, gemini-4-hydrogen, gemini-3.8-flash, gemini-3.1-pro-preview, claude-opus-5-5, gpt-oss-120b,
glm-5.2, gemma-4-26b, llama-4-maverick.

Variables que inyecta el evaluador y cómo las consume HORUS (verificado en el código y en el contenedor):

| Variable | Uso en HORUS | Evidencia |
|---|---|---|
| `MODEL_NAME` | `harness.py:52` lo pasa como `model` | etapa `model` y `smoke` de `kit check` |
| `MODEL_BASE_URL` / `OPENAI_BASE_URL` | el SDK `openai.AsyncOpenAI()` lee `OPENAI_BASE_URL` | ídem: el contenedor habló con la pasarela por el proxy de salida |
| `MODEL_API_KEY` / `OPENAI_API_KEY` | ídem (`OPENAI_API_KEY`) | ídem; la clave no está en el repositorio (etapa `files`: "no API key") |
| `MODEL_API` | no se usa (no hace falta) | — |

Parámetros sensibles por modelo (`docs/models.md` l. 158-178) frente a lo que envía HORUS (`harness.py:221`):

| Regla oficial | HORUS | Estado |
|---|---|---|
| Opus 5.5: 400 con `temperature`, `top_p`, `top_k`, `budget_tokens`, `tool_choice` forzado | envía solo `tool_choice` `auto`/`none`, sin temperatura ni presupuesto | conforme |
| Esfuerzo por defecto: `max` Claude/GLM, `high` Gemini/gpt-oss | `REASONING_EFFORT` o `max` para claude/glm, `high` para el resto | conforme |
| Argon: `low/medium/high`; 400 con `thinkingBudget`; ≤ 65 536 tokens de salida | `high`; sin `thinkingBudget`; `max_completion_tokens` 32 000 | conforme |
| Herramientas del proveedor prohibidas (400) | solo herramientas de función propias | conforme |
| No reintentar un 400 sin cambiar la petición | el nuevo reintento (§4) quita antes el campo rechazado | conforme |

No verificado con el modelo real: el comportamiento de Argon, Opus 5.5 y gpt-oss-120b **a través de la pasarela
oficial**. Requiere su clave o el proxy de Vertex.

## 3. Vía patrocinada sin coste: bloqueante real

- Las reglas exigen que `artifacts/` lo escriba `eval/run.py` con el arnés entregado y el modelo
  `google-cloud/<id>` declarado. No vale un artefacto hecho a mano ni de otro modelo.
- En local eso solo funciona con `kit/model_proxy/start.sh`: LiteLLM sobre Vertex AI en un proyecto GCP
  propio, **facturado a ese proyecto**. Además, cada tarea con juez (17 de 29) llama al juez por la misma vía.
- **No se ha encontrado ninguna vía de 0 USD.**
  - La consulta a ple-bench@google.com se envió el 2026-12-18 y sigue sin respuesta.
  - Los créditos de la API de Gemini de AI Studio exigen suscripción y cuenta de facturación. No se han activado.
- Groq (`gpt-oss-20b`/`120b`) sirve para desarrollo y para el `kit check` local con un modelo propio, que el
  kit admite y nunca declara "ready to submit". **No** produce artefactos válidos, y no se ha usado para eso.
- Decisión que solo puede tomar la dirección:
  - (a) esperar créditos de los organizadores;
  - (b) autorizar un gasto de Vertex acotado. Antes conviene un ensayo de 1 tarea para medir los tokens por tarea, porque hoy esa cifra no se conoce.

## 4. Protocolo, herramientas, MCP y cancelación: verificado con el kit oficial

Entorno: Codespace Linux (2 núcleos, 7 GB, Docker 29.10.2). Se usó un clon desechable
`/workspaces/horus-kitcheck`; el checkout de la campaña no se tocó. El modelo, solo para pruebas locales, fue
`openai-compatible/gpt-oss-120b` detrás de una pasarela LiteLLM local hacia Groq, con
`--model-base-url http://localhost:4100/v1`.

1. **Llamar directamente a Groq desde el contenedor no funciona.** Devuelve HTTP 403 "error code 1010": Cloudflare rechaza la firma de `urllib`
   que usa la etapa `model` del kit. Por eso se usó la pasarela local.
2. **Defecto 1 (corregido, 63be3cc).** HORUS devolvía al modelo el campo `channel`, que LiteLLM añade a las
   respuestas de gpt-oss, y Groq respondía 400. Ahora solo se reenvían los campos admitidos (`ECHO_FIELDS`).
   Se conservan los bloques firmados de Claude y las firmas de Gemini dentro de las llamadas a herramientas.
3. **Defecto 2 (corregido, 1d9a97f y 9be2bdd).** Groq rechaza `reasoning_content` en los turnos del asistente,
   y otros proveedores lo necesitan. Ante un 400 que nombra un campo **opcional** del historial propio, HORUS lo
   quita y reintenta una sola vez por campo. Nunca quita `role`, `content` ni las llamadas a herramientas.
4. Resultado final de `kit check --cancel-test` (código de salida 0):

```
[PASS] submission.yaml / files (162) / build (bundle 115 MiB, 48 s)
[PASS] model: answered in 0.8 s through the egress proxy
[PASS] listen: websocket accepted 3 s after start
[PASS] smoke: hello.txt written, done in 5 s, 9 requests
[PASS] mcp: mcp.txt written, done in 63 s, 13 requests (herramienta MCP apps__secret_word usada)
[PASS] cancel: done within 10 s of the cancel
[WARN] artifacts: no artifacts/ yet
```

Pruebas unitarias: **275/275** (antes 272; se añadieron 3: campos de pasarela no reenviados, campo rechazado que
se quita y se reintenta, y campo esencial que no se reintenta).

Lo que `kit check` no cubre, según el propio kit: la calificación de las 29 tareas, la concurrencia y la
restricción de la clave al modelo declarado.

## 5. Las 29 tareas públicas: matriz de capacidades

Datos de `eval/dev_set.yaml` (revisión b3857a3). Todas tienen un límite de 360 min. Por dominio: civil 9, eléctrica 9,
mecánica 7, estructural 4. El contenido de las tareas está en el dataset restringido de Hugging Face y no se ha descargado,
así que la columna "riesgo" se basa en el tipo de entregable, no en haber resuelto la tarea.

| Tipo de entregable | Tareas | Calif. | Capacidad HORUS hoy | Riesgo / hueco |
|---|---|---|---|---|
| `solution.py` (enrutado MEP) | data-hall-mep-routing, -offset | checks | escribe y ejecuta Python en el contenedor; GATE 6 comprueba que existe y no está vacío | geometría 3D sin colisiones: depende del modelo; no hay motor PTAH de enrutado |
| `model.ifc` | data-center-site-model | checks | GATE 6 valida la cabecera y la estructura IFC (`ptah/deliverables.py`) | generar un IFC válido depende de las bibliotecas del contenedor de la tarea (no verificado) |
| `submission.zip` (paquetes de cálculo) | eor-review-corrections, foundation-strategy, frame-extension-method, mv-conveyance-study, data-hall-device-takeoff, division-26-specifications, heat-rejection-life-cycle-cost, cooling-water-flush-plan, wind/seismic-diaphragm-shear, roof-deck-design, lv-cable-sizing (12) | checks (9), checks-judge (3) | bash/python para empaquetar; GATE 6 abre zip/xlsx/docx/pdf; PTAH cubre vigas, cimentaciones, cables, LCC y APU | formato interno de cada zip no publicado; las 3 con juez necesitan el juez Opus 5.5 (Vertex) para puntuar en local |
| Memorando en `/app/files/` + mensaje final | fire-test-validation-memo, landscape-sheet-revision | rubric | flujo planificador → trabajador → verificador; THOTH cita evidencias | puntúa un juez LLM: no se puede medir sin Vertex |
| "Mundo" (compose + MCP, `/filesystem/`, `/app/output/`, `.apps_data/`) | engineers-estimate-check, footing-settlement-verification, solar-supplemental-review, solar-witness-test-package, fire-solve-convergence, les-mesh-resolution, fill-compaction-acceptance, shoring-design-verification, emergency-spillway-check, pre-application-capacity-response, permission-to-operate-memo, backfeed-energization-reply (12) | rubric | cliente MCP verificado (etapa `mcp`); THOTH lee PDF si hay `pdftotext` | imágenes de unos 17 GB: no caben en el Codespace (32 GB de disco y 2 núcleos frente a 4–6 necesarios); juez LLM |

Capacidades que faltan o que no se han comprobado:

1. **Lectura de planos** (PDF, DWG o raster): sin OCR ni visión, solo `pdftotext`.
2. **Hojas de cálculo y documentos:** se leen con lo que tenga el contenedor de la tarea. HORUS no trae `openpyxl` ni `python-docx` propios, porque se ejecutan allí y no en el contenedor de servicio.
3. **Generación de IFC.**
4. **Formato interno de los `submission.zip`:** solo se ve con los datos de las tareas.
5. **Infraestructura:** ejecutar las tareas de mundo y las 17 con juez necesita una máquina de al menos 6 CPU, 16 GB y 100 GB, más Vertex.

## 6. Campaña AMUN (Groq, solo desarrollo; separada de cualquier resultado oficial)

- Estado al 2026-12-20 00:10 UTC: **16/40** problemas del holdout por versión, sin cambios.
  - V3: 15/16, IC 95 % de Wilson [0,717–0,989].
  - V4: 14/16, IC [0,640–0,965].
  - V5: 15/16, IC [0,717–0,989].
  - Detalle completo en `MISION_008_AMUN_VALIDACION.md`.
- Reanudación a las 00:08 UTC, con el mismo código (5b04965) y retomando lo ya hecho:
  - una sonda a Groq devolvió 200;
  - la campaña recibió un 429 en la primera llamada y se pausó limpiamente (`ran: 0`, salida 3). No se ha duplicado ninguna inferencia.
  - **El cupo diario de Groq no se reinicia a medianoche UTC:** es una ventana móvil. Hay que relanzar la campaña después de las 23:05 UTC del 2026-12-20.
- La consolidación final (`bench/amun/compare_v5.py`) queda pendiente de que la campaña termine.
- Abierto y sin corregir: H-fina-lcc_salvage-1 quedó CERTIFICADO pero es incorrecto (`discount_pct` 0,08 se interpretó como 0,08 % en lugar de 8 %). Se detectó en el holdout, así que primero hay que reproducirlo con problemas de desarrollo nuevos.

## 7. Formato de entrega (verificado en la documentación oficial)

- Una entrega es **un commit de GitHub** que contiene:
  - `submission.yaml` con `model_api: google-cloud/<id>`, sin claves;
  - `serve.py` y el arnés;
  - `artifacts/`, exportado por `eval/run.py` y validado con `kit artifacts`.
- `artifacts/manifest.json` registra `harness.tree`, `harness.files` y los identificadores de blob de cada tarea. Si el arnés cambia después de generar los artefactos, la entrega deja de ser válida.
- Límites:
  - 95 MiB por archivo;
  - 256 MiB y 2 000 archivos por tarea;
  - 512 MiB y 10 000 archivos en total para `artifacts/`;
  - repositorio ≤ 1 GiB.
- Puntuación de desarrollo: la de los artefactos entregados sobre 29 tareas. El conjunto de prueba (56 tareas) está oculto.

## 8. Cambios de esta misión

| Commit | Contenido |
|---|---|
| 63be3cc | `horus_llm.py`: solo se reenvían campos de mensaje admitidos (`ECHO_FIELDS`) |
| 1d9a97f | `harness.py`: un 400 que nombra un campo opcional propio lo quita y se reintenta una vez |
| 9be2bdd | `harness.py`: el campo se lee a través del cuerpo citado por el SDK |

Lo que no se ha tocado:
- `v5-amun`, que contiene el código de la campaña activa;
- `v4-pharaoh`;
- las etiquetas v3-certified, v4-certified, v4-pharaoh-verified y v5-amun-frozen.

No se ha creado V6. No se ha activado ninguna facturación, suscripción ni Vertex. Ninguna clave aparece en salidas ni en archivos.

## 9. Próximos pasos

1. **Dirección:** decidir entre créditos de los organizadores y un gasto de Vertex acotado. Sin eso no hay entrega.
2. Relanzar la campaña AMUN después de las 23:05 UTC y consolidarla.
3. Reproducir con problemas de desarrollo nuevos el error de porcentaje de `discount_pct` y corregirlo.
4. Si llega acceso al modelo: `kit check` con `MODEL_PROXY_URL`, y luego un ensayo de 1 tarea para medir tokens y coste, antes de las 29.
