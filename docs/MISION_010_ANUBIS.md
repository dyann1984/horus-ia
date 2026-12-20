# Misión 010 — Operación ANUBIS

Fecha: 2026-12-20 (UTC). Presupuesto gastado: **0 USD** (sin facturación activada ni servicios contratados).
Rama experimental: `anubis-capabilities` (creada desde `ple-readiness` en c41d1d9). El holdout no se usó para
ajustar nada; el código de la campaña activa (`v5-amun`) no se modificó.

## 1. Resumen

| # | Encargo | Resultado |
|---|---|---|
| 1 | Subir `ple-readiness` sin tocar versiones anteriores | Hecho: `c9fde3a..c41d1d9` (avance rápido, sin forzar). Etiqueta `ple-readiness-m009` = c9fde3a conserva el estado de la misión 009. Etiquetas `v3-certified`, `v4-*`, `v5-amun-frozen` intactas. |
| 2 | Reanudar AMUN con cuota Groq | Hecho: la cuota estaba disponible a las 14:43 UTC. La campaña pasó de 16/40 a **24/40** problemas por versión y se pausó sola a las 15:00 UTC por la cuota diaria (salida 3). Codespace **detenido**. Resultados en `v5-amun` bcde551 (solo datos). |
| 3 | Porcentajes | Corregido y verificado en c41d1d9 (`ptah/ratios.py`, `ptah/midas.py`): fracción decimal, porcentaje, puntos porcentuales y puntos básicos se distinguen; un número sin unidad menor que 1 en un campo `*_pct` se rechaza como ambiguo. Reproducido con 200 casos **nuevos** de desarrollo (semilla `anubis-pct-dev`): antes 200/200 valores erróneos certificados por AMUN; después 0 erróneos. Pruebas de regresión y de certificación en `tests/test_ptah_ratios.py`. |
| 4 | Capacidades nuevas | Paquete `anubis/` (solo biblioteca estándar), activado con `HORUS_ANUBIS=1`; ver §2. |
| 5 | Bibliotecas ligeras | Ninguna dependencia nueva en `requirements.txt`. `pypdf` se usa solo si está instalado. |
| 6 | Infraestructura gratuita | §4. |
| 7 | Dataset de Hugging Face | Requiere aceptación personal; enlace en §5. |
| 8 | Respuesta de los organizadores | **No hay respuesta**: el hilo enviado a ple-bench@google.com el 18-12 sigue con un solo mensaje (revisado el 20-12). |
| 9 | 0 USD | Cumplido. Groq gratuito, Codespace dentro de la cuota personal gratuita, sin tarjeta. |
| 10 | Matriz de 29 tareas | `bench/anubis/readiness_29.json`; §6. |

Pruebas: **312/312** (285 anteriores + 27 nuevas de ANUBIS), con y sin la bandera.

## 2. Capacidades ANUBIS (rama experimental)

| Capacidad | Módulo | Herramienta del modelo | Verificación |
|---|---|---|---|
| Lectura de documentos técnicos | `anubis/ooxml.py`, `anubis/pdf.py` | `inspect_file` | docx: títulos, párrafos, tablas; PDF: pypdf o lector propio de operadores Tj/TJ (FlateDecode), con `pdftotext` del contenedor como respaldo si el texto sale ilegible |
| Hojas de cálculo | `anubis/ooxml.py`, `anubis/formula.py` | `inspect_file`, `write_xlsx` | El lector recalcula cada fórmula y la compara con el valor guardado (detecta valores obsoletos). El escritor guarda el valor calculado de cada fórmula soportada, para que pandas/openpyxl `data_only` vean números. Evaluador propio sin `eval`. |
| Planos y diagramas | `anubis/drawings.py` | `inspect_file` (`show_image`) | DXF: capas, entidades, longitudes por capa, textos, cotas (valor medido y texto sustituido, que se marca), unidades `$INSUNITS`, extensión. SVG: textos y formas. Imágenes: tamaño; se muestran a un modelo con visión solo si `HORUS_VISION=1`. DWG no se lee (formato cerrado). |
| IFC | `anubis/ifc.py` | `build_ifc`, `check_deliverable` | IFC4 con proyecto, unidades, sitio, edificio, niveles, muros/losas/vigas/columnas/zapatas extruidos y GlobalIds deterministas. Validador: envoltura, referencias, GlobalIds, un IfcProject, unidades, contención espacial. |
| Paquetes ZIP | `anubis/package.py` | `package_zip`, `check_deliverable` | Rutas seguras, marcas de tiempo fijas (mismos datos → mismos bytes), `MANIFEST.json` con SHA-256, GATE 6 sobre el ZIP y cada miembro; un hash alterado da FAIL. |
| MCP avanzado | `anubis/mcpx.py`, `horus_mcp.py` | `mcp_resources` | Validación JSON-schema a cualquier profundidad (`$ref`, `anyOf/oneOf`, patrones, límites); resultados binarios (imágenes, blobs) guardados como archivos; un reintento solo en herramientas de lectura ante fallos transitorios; renovación de sesión MCP perdida; `resources/list` y `resources/read`. |

Comprobación externa (`bench/anubis/external_check.py`, resultado en `bench/experimental/anubis/external_check.json`):
- **openpyxl 3.1.5** (`data_only=True`) lee los 7 valores calculados del APU de muestra y coinciden todos.
- **IfcOpenShell 0.9.0** abre el IFC4: 1 proyecto, 6 elementos contenidos en sus niveles, cajas de geometría
  iguales a las dimensiones pedidas y **0 incidencias** en la validación de esquema.
- El ZIP de entrega pasa GATE 6 (y sus miembros xlsx e ifc).

Límites conocidos: no hay escritor de docx ni de DXF; IFC solo genera cajas extruidas (sin huecos ni MEP); las
imágenes enviadas al modelo quedan en el historial (coste de tokens); la visión depende del modelo oficial.

## 3. Campaña AMUN (holdout, gpt-oss-20b, 0 USD)

| Versión | Problemas ejecutados | Conjunto común (24) | Wilson 95 % | Fallos |
|---|---|---|---|---|
| V3 | 26 | 22/24 | 74,2–97,7 % | H-fina-unit_price-1, H-mech-ideal_gas-1 |
| V4 | 24 | 20/24 | 64,1–93,3 % | H-fina-lcc_escalating-1, H-fina-lcc_level-1, H-fina-unit_price-1, H-mech-plane_wall-1 |
| V5 | 24 | **23/24** | 79,8–99,3 % | H-fina-lcc_salvage-1 (certificado erróneamente) |

- No se repitió ninguna inferencia válida: `campaign.py` salta los problemas con resultado (`usage` o `error`);
  un bloque cortado por 429 queda `not_run` y se reintenta en la próxima sesión.
- V5 certificó 17 respuestas; 16 correctas y 1 errónea, el mismo caso de porcentaje de la misión 008. La
  corrección (c41d1d9) se obtuvo con casos nuevos de desarrollo y **no** se aplicó al V5 congelado.
- La cuota de Groq es una ventana móvil de 24 h: el siguiente intento útil es después de ~15:00 UTC del
  21-12 (o antes, según cuánto consumo caduque). Faltan 16 problemas por versión y la prueba THOTH.

## 4. Infraestructura gratuita (requisito: Docker; contenedor del agente 2 CPU / 4 GB; tareas hasta 6 CPU / ~16 GB; imágenes de mundo ~17 GB)

| Opción | CPU / RAM / disco | Docker | Coste | Dictamen |
|---|---|---|---|---|
| GitHub Codespaces (cuenta personal) | 2 núcleos / 8 GB / 32 GB | Sí | 120 h-núcleo y 15 GB-mes gratis; se bloquea sin método de pago | **En uso.** Sirve para `kit check` y la campaña; no para tareas de mundo ni de 6 CPU. |
| GitHub Actions, repositorio **público** | 4 vCPU / 16 GB / 14 GB SSD | Sí | Gratis e ilimitado en repos públicos | Mejor opción gratuita en CPU/RAM, pero exige repo público (decisión del usuario; el dataset nunca debe subirse, sus términos lo prohíben), 14 GB de disco no alcanzan para imágenes de ~17 GB y 16 GB < 16,25 GB de la tarea mayor. |
| GitHub Actions, repositorio privado | 2 vCPU / 7–8 GB / 14 GB | Sí | Minutos gratis limitados | Insuficiente. |
| Kaggle Notebooks | 4 CPU / 16–29 GB / ~20 GB | **No** (contenedor fijo) | Gratis | No ejecuta el evaluador oficial. |
| Google Colab gratis | No publicado | **No** (sin demonio Docker) | Gratis | No ejecuta el evaluador oficial. |
| Oracle Always Free | 4 OCPU / 24 GB | Sí | Requiere tarjeta | Prohibido por la regla de 0 USD sin tarjeta. |

Conclusión: ninguna opción gratuita sin tarjeta cubre a la vez Docker, 6 CPU/16 GB y ~17 GB de imágenes. La
puntuación oficial además exige el modelo `google-cloud/*` declarado (Vertex, facturado).

## 5. Dataset oficial de Hugging Face

- Repositorio: `google/physical-engineerings-last-exam`, público pero **restringido** (`gated: auto`), cabeza
  `cff3e54` (11-12-2026). Sin token, el README se descarga (200) y `tasks/*/task.toml` devuelve **401**.
- Requiere **aceptación personal** con nombre, afiliación, uso previsto y cuatro compromisos, entre ellos no
  entrenar con los datos, **no exponerlos a ningún modelo/agente mientras se evalúa en PLE** y no
  redistribuirlos.
- Enlace exacto para solicitar acceso (con la sesión de la cuenta de Hugging Face iniciada):
  https://huggingface.co/datasets/google/physical-engineerings-last-exam
- Después: crear un token de **solo lectura** en https://huggingface.co/settings/tokens y guardarlo fuera del
  repositorio (secreto de Codespaces `HF_TOKEN`).

## 6. Matriz de preparación de las 29 tareas públicas

Detalle por tarea en `bench/anubis/readiness_29.json`. "READY" significa que HORUS puede producir y
autocomprobar el tipo de entregable; **no** es una puntuación: ninguna tarea se ha ejecutado (sin acceso al
dataset ni al modelo oficial).

| Estado | Tareas |
|---|---|
| Arnés GO | 29/29 (protocolo, herramientas, MCP y cancelación validados por `kit check` en la misión 009) |
| Entregable READY | 18 |
| Entregable PARTIAL | 11 (enrutado MEP x2, diafragmas viento/sismo, especificaciones div. 26, memorandos con juez, revisión de lámina, convergencia CFD, malla LES, apuntalamiento, diagrama unifilar en imagen) |
| Medibles a 0 USD | 0 |

Dictamen: arnés técnico **GO**; envío oficial **NO-GO** (falta acceso al dataset, al modelo `google-cloud/*`
y al juez; sin respuesta de los organizadores).

## 7. Commits

| Rama | Commit | Contenido |
|---|---|---|
| ple-readiness / anubis-capabilities | c41d1d9 | PTAH: porcentajes (misión anterior, verificado aquí) |
| anubis-capabilities | 5f81421 | documentos y hojas de cálculo |
| anubis-capabilities | 11c9802 | planos y diagramas |
| anubis-capabilities | 2af86e9 | IFC y ZIP |
| anubis-capabilities | 7aa70e1 | MCP avanzado |
| anubis-capabilities | 7aa56f0 | herramientas, arnés y 27 pruebas |
| anubis-capabilities | 1b1b39e | comprobación externa (openpyxl, IfcOpenShell) |
| v5-amun | bcde551 | resultados de la campaña (solo datos) |

## Fuentes

- GitHub Actions: https://docs.github.com/en/actions/reference/runners/github-hosted-runners
- GitHub Codespaces (uso incluido): https://docs.github.com/en/billing/concepts/product-billing/github-codespaces
- Colab FAQ: https://research.google.com/colaboratory/faq.html
- Kaggle (entorno fijo): https://github.com/Kaggle/docker-python
- Dataset: https://huggingface.co/datasets/google/physical-engineerings-last-exam (metadatos públicos de la API)
