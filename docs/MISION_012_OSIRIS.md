# Misión 012 — HORUS V6 OSIRIS

Fecha: 2026-12-20 · Rama: `v6-osiris` (creada desde `anubis-capabilities` `2889f92`; local, sin publicar) · Gasto: 0 USD

## Dictamen

| Decisión | Dictamen | Base |
|---|---|---|
| Ciclo autónomo OSIRIS (experimental, `HORUS_OSIRIS=1`) | **GO para seguir midiendo** | 355/355 pruebas deterministas; funciona de punta a punta con un modelo real: C1 aprobado con todos sus entregables verificados por lectores externos. |
| «OSIRIS supera a AMUN» | **Sin evidencia (NO-GO para reemplazar V5)** | Solo hay 1 ejecución calificada por versión, sobre problemas distintos; no existe todavía ningún problema común. Cualquier comparación de precisión sería inventada. |
| Envío oficial PLE | **NO-GO** | No hay acceso al modelo patrocinado `google-cloud/*` ni respuesta de Google. No se ha hecho ninguna evaluación oficial. |

## Tres categorías, separadas

| Categoría | Qué mide | Dónde está |
|---|---|---|
| **A. Pruebas deterministas** (sin modelo) | Que el código y el benchmark funcionan. No es una medida de HORUS. | `tests/` (355 pruebas); `bench/experimental/osiris/selftest.json` |
| **B. Inferencias reales** (gpt-oss-120b en Groq, nivel gratuito, ejecución local) | Lo que HORUS resuelve de verdad. No es oficial. | `bench/experimental/osiris/live/osiris-state/` |
| **C. Evaluaciones oficiales PLE** | — | **Ninguna.** Requieren el modelo patrocinado y el evaluador oficial. |

## 1. Rama y versiones preservadas

- `v6-osiris` se creó desde `anubis-capabilities`. V5 AMUN (`v5-amun`, `v5-amun-frozen`), `ple-readiness`, `anubis-capabilities` y todas las etiquetas certificadas quedan intactas.
- La línea base «AMUN» de la comparación es `ple-readiness` (`c41d1d9`): el arnés V5 más las correcciones de proveedor del kit y la de porcentajes, sin ANUBIS ni OSIRIS.
  - El checkout congelado `5b04965` no sirve contra Groq: envía el campo `channel`, que el proveedor rechaza (HTTP 400). Ese defecto se corrigió en `63be3cc`.
  - Se usó una copia desechable; el checkout de la campaña AMUN no se tocó.

| Commit | Contenido |
|---|---|
| `d7cea23` | Raster v2: diagonales, círculos, rectángulos, regiones, velocidad. |
| `4c4f629` | Ciclo OSIRIS: verificación determinista, reparación, checkpoints, recuperación. |
| `7b58d0d` | Benchmark de 24 problemas, referencias independientes, calificador externo, ejecutor en vivo. |
| `c94e166` | Recuperación: tool call malformada del modelo → se vuelve a pedir. |
| `088e5e5` | Límite de tamaño del nivel gratuito (413), herramientas según formato, requisitos sin duplicados. |
| (este) | Informe y evidencia. |

## 2. El ciclo OSIRIS (`osiris/`)

El ciclo tiene siete fases:

1. **Requisitos:** lista determinista de archivos y resultados pedidos, sacada del enunciado.
2. **Inspección:** inventario, MCP y triage.
3. **Plan:** planificador de solo lectura.
4. **Trabajo:** el modelo elige las herramientas (PTAH, escritores ANUBIS, bash, MCP), con un checkpoint tras cada turno.
5. **Verificación determinista y reparación:** cada entregable se abre con los lectores ANUBIS y los scripts Python se ejecutan. Los hallazgos vuelven al modelo, con un máximo de 2 rondas.
6. **Revisión AEGIS:** contexto nuevo, seguida de una ronda de corrección.
7. **Entrega verificada:** el mensaje final declara lo que todavía falla.

Mecanismos de soporte:
- **Checkpoints:** se guardan dentro del contenedor de la propia tarea, por juego limpio: el arnés no conserva contenido de las tareas. Si una ejecución se interrumpe y se relanza, reanuda desde la fase y el turno. Esto se comprobó en vivo: «resuming from checkpoint at phase 'working'».
- **Control de tiempo:** cada fase tiene su cuota del tiempo total y hay una reserva final.
- **Recuperación ante fallos:** la del V5 (esperas, recorte de contexto), más dos casos nuevos encontrados en vivo:
  - el modelo emite una tool call que no se puede analizar → se vuelve a pedir;
  - la petición supera el límite de tokens por minuto (413) → se recorta y se reintenta.
- **Herramientas:** solo se ofrecen los escritores de los formatos que pide la tarea. Así baja el tamaño de cada petición, y el modelo sigue decidiendo.
- **Sin resolvedores fijos:** el modelo recibe solo el enunciado y un directorio de trabajo vacío.

## 3. Benchmark de 24 problemas (`bench/osiris/`)

- **Problemas:** 6 civiles, 6 estructurales, 6 eléctricos y 6 mecánicos, escritos para este benchmark; no contienen nada de PLE.
- **Entregables:** XLSX en 15 problemas, DOCX en 15, Python en 11, DXF en 3, IFC en 3 y ZIP en 5.
- **Referencias:** en forma cerrada en `references.py`, independientes de PTAH y ANUBIS; el arnés nunca las ve.
- **Calificador:** solo lectores externos: openpyxl (valores en caché), python-docx, ezdxf (con auditoría), IfcOpenShell (validación de esquema y volúmenes de geometría), zipfile y python3.

**Autoprueba determinista (categoría A, no es una medida):**

| Prueba | Resultado |
|---|---|
| Juegos correctos | 24/24 aprobados |
| Un valor desviado 3 % | 24/24 rechazados |
| Archivo faltante | 24/24 rechazados |
| Geometría DXF/IFC desviada 5 % | 6/6 rechazados |

La autoprueba encontró y corrigió una tolerancia demasiado laxa en valores menores que 1.

## 4. Planos raster (ANUBIS raster v2)

- **Líneas diagonales:** se detectan con componentes conexas y momentos, y dan ángulo, longitud y espesor. Si una línea las cruza, los tramos colineales se unen; en la prueba de 25 MP, 2 tramos se unieron en uno de 5122 px.
- **Identificación de elementos:** muros horizontales y verticales con espesor; círculos y anillos con radio (40,6 px contra 40 reales); rectángulos (habitaciones) con medidas exteriores e interiores (6,6×3,9 y 6,2×3,5 m, exactos); marcas como símbolos o texto.
- **Procesamiento por regiones:** recorte con `region`, y mapa de densidad de tinta por teselas.
- **Alta resolución:**
  - Un plano sintético de 25 MP tarda **1,7 s**, cuando antes un plano de 4 MP tardaba 5,4 s.
  - Se logró pasando el trabajo por píxel a C (`translate`, expresiones regulares sobre filas y columnas, SWAR para el filtro Up de PNG).
  - Por encima de 12 MP se hace un OR-pooling 2×2, con ±1 px de error en las posiciones.
- **Límite:** no hay OCR; los filtros Paeth y Average de PNG siguen en Python puro.

## 5. Inferencias reales (categoría B)

Condiciones:
- Modelo `openai/gpt-oss-120b` en Groq, nivel gratuito: 100 solicitudes al día (ventana móvil) y 8000 tokens por minuto. Las demás cuentas de modelos de Groq devuelven 404, y gpt-oss-20b queda reservado para AMUN.
- `REASONING_EFFORT=low`, `MAX_OUTPUT_TOKENS=8000`, 1200 s por problema.
- Un proceso por problema y versión, con el orden alternado. Calificación externa.

| Versión | Problema | Resultado | Tiempo | Llamadas | Tokens (entrada + salida) | Latencia mediana por llamada | Detalle |
|---|---|---|---|---|---|---|---|
| V6 OSIRIS (`088e5e5`) | C1 Excavación | **PASS** (resultados 3/3; xlsx y docx correctos) | 411,7 s | 18 | 57 380 + 3 286 | 24,0 s | 5 tool calls malformadas recuperadas; entrega verificada en la primera pasada (0 reparaciones). |
| V5 AMUN (`c41d1d9`) | S1 Viga | **PASS** (resultados 4/4; xlsx, docx y zip correctos) | 276,9 s | 11 | 41 162 + 4 019 | 25,5 s | Corrió con la compactación por defecto (60 000 caracteres). |
| V5 AMUN | C1 | INTERRUMPIDO por la cuota diaria | 390,8 s | 11 | 44 705 + 3 585 | — | No cuenta como fallo; se repite desde cero en la próxima ejecución. |

Precisión, tokens y latencia, sin extrapolar:
- **Precisión:** V6 1/1 y V5 1/1, pero sobre problemas distintos. **No hay problema común** (`common_ids: []`), así que no hay comparación válida.
- **Tokens por problema resuelto:** V6 60,7 k (C1) frente a V5 45,2 k (S1). Son problemas distintos; no es una comparación limpia.
- **Latencia por llamada:** similar (24–26 s). La domina el proveedor gratuito.

**Defectos encontrados en vivo y corregidos** (los intentos se conservan como `superseded_*.jsonl`, no se borraron):
1. Groq devuelve HTTP 400 cuando gpt-oss genera argumentos de herramienta con JSON inválido. Ambas versiones lo trataban como error final; V6 ahora vuelve a pedir.
2. Las peticiones de V6 llegaban a unos 9500 tokens y superaban el límite de 8000 por minuto (413). Corrección: recuperación de 413, compactación del contexto y herramientas filtradas por formato.
3. El extractor de requisitos tomaba los nombres de archivo de la descripción del ZIP como entregables adicionales.

**Comparación AMUN frente a OSIRIS: pendiente.** Con unas 15–20 solicitudes por problema y versión, las 48 ejecuciones necesitan unas 800 solicitudes, es decir, unos 8 días de cuota gratuita de gpt-oss-120b. La campaña se reanuda sola: `bench/osiris/run.py campaign`, con el estado en `/workspaces/osiris-state`. V6 reanuda desde su checkpoint; V5 empieza de nuevo.

## 6. Campaña AMUN

No se modificó. Usa gpt-oss-20b, con una cuota separada que OSIRIS no tocó, y sus 24 casos válidos por versión se conservan. La tarea programada para el 21-12 a las 15:20 UTC sigue en pie. El plazo del runner de OSIRIS (13:30 UTC del 21-12) evita que coincidan.

## 7. Google y acceso al modelo patrocinado

- **Correo:** sin respuesta. El hilo del 18-12 a ple-bench@google.com tiene solo el mensaje enviado; en la bandeja solo hay notificaciones de Kaggle y avisos de cuenta.
- **Acceso:** según `docs/models.md` del kit oficial, los modelos `google-cloud/<id>` solo están disponibles en la evaluación oficial. En local requieren un proxy sobre Vertex AI facturado al proyecto propio, lo que está fuera del presupuesto de 0 USD.
  - No hay ninguna ruta autorizada gratuita documentada; la única vía es una respuesta de los organizadores.
  - `google-cloud/gpt-oss-120b` está en la lista: el modelo que usamos en Groq es la misma familia, lo que hace representativas estas pruebas de desarrollo, aunque no son oficiales.

## 8. Limitaciones

- La muestra real es de n=1 por versión: no permite afirmaciones de precisión ni de superioridad.
- Los resultados en vivo dependen del nivel gratuito de Groq: cuota diaria, tokens por minuto y tool calls malformadas.
- V5 S1 corrió con la compactación por defecto; V6 C1 y las ejecuciones siguientes, con 16 000 caracteres.
- Los validadores externos están en un venv del Codespace y en el entorno de pruebas local, no en el bundle.
- Raster: no hay OCR, los filtros Paeth y Average son lentos en Python puro, y no hay arcos parciales ni texto.
