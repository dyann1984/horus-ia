# Misión 011 — HORUS ANUBIS: INTEGRATION

Fecha: 2026-12-20 · Rama: `anubis-capabilities` (privada, `dyann1984/horus-ia`) · Presupuesto gastado: 0 USD

## Veredicto

| Decisión | Veredicto | Motivo |
|---|---|---|
| Capacidades ANUBIS (experimentales, `HORUS_ANUBIS=1`) | **GO** | 341/341 pruebas; benchmark de integración 8/8 con validadores independientes; 17 pruebas adversariales; `kit check --cancel-test` oficial pasa todas las etapas con ANUBIS activado. |
| Fusionar `anubis-capabilities` en `main` o `v5-amun` | **NO-GO (todavía)** | Como pidió la misión. Además, la campaña AMUN sigue incompleta (24/40) y ANUBIS no se ha medido con un modelo resolviendo tareas reales. |
| Envío a la competición PLE | **NO-GO** | No hay acceso al modelo `google-cloud` (el kit marca `unready: own-model`). Google no ha respondido. Ninguna de las 29 tareas públicas se puede medir a 0 USD. |

## Commits y etiquetas

| Commit | Contenido |
|---|---|
| `ec1d2f7` | Escritores de Word (.docx) y DXF R12. El lector DXF ahora entiende POLYLINE/VERTEX de R12. |
| `ac05c7e` | Geometría IFC avanzada: perfiles circular, circular hueco, I y poligonal; tuberías y ductos; aberturas; materiales; Psets. |
| `d3db949` | Análisis de planos raster: PNG, Otsu, extracción de muros y líneas con espesor y escala. Herramientas `write_docx` y `write_dxf`. |
| `9d91790` | Endurecimiento y pruebas adversariales. |
| `5679413` | Benchmark de integración y lectura adversarial con validadores externos. |
| (este) | Informe de la misión 011 y evidencia del `kit check`. |

- Etiqueta de respaldo `anubis-m010` = `afedad5`, publicada.
- Estas etiquetas no se tocaron: `v3-certified`, `v4-certified`, `v4-pharaoh-verified`, `v5-amun-frozen` y `ple-readiness-m009`.
- No hubo fusión en `main` ni en `v5-amun`. En `v5-amun` solo se añadieron datos de la campaña (`bcde551`).

## 1. Capacidades completadas

- **Word:** `anubis/docxw.py` escribe títulos 1–3, párrafos (negrita y cursiva), listas, tablas y saltos de página.
  - Los bytes son deterministas y pasan GATE 6.
  - El informe del escritor lista los marcadores sin completar (TBD, `[insert …]`).
  - Validado con python-docx 1.2.0.
- **DXF:** `anubis/dxfw.py` escribe R12 en mm, cm, m, in y ft.
  - Entidades: líneas, polilíneas, círculos, arcos, textos y cotas. Las cotas se dibujan como entidades simples con la medida.
  - Un texto no puede inyectar códigos de grupo.
  - ezdxf 1.4.5 lo abre y su auditoría no da errores.
- **IFC avanzado:**
  - Nuevos perfiles circular, circular hueco, I y poligonal, y los tipos `IfcPipeSegment` e `IfcDuctSegment`.
  - Aberturas con `IfcOpeningElement` + `IfcRelVoidsElement`, materiales y conjuntos de propiedades.
  - IfcOpenShell 0.9.0 no encuentra problemas de esquema, y los volúmenes que calcula coinciden con los valores teóricos:
    - muro con 2 aberturas: 2,934 m³
    - viga I: 0,03113 m³
    - losa poligonal: 5,4 m³
    - en caras curvas la diferencia es < 1 %, por la teselación
- **Planos raster:** `anubis/raster.py` decodifica PNG con la biblioteca estándar y extrae líneas horizontales y verticales con longitud y espesor; con escala, en unidades reales.
  - `inspect_file` lo usa en los PNG (parámetro `units_per_pixel`).
  - Con `HORUS_VISION=1` la imagen además se muestra al modelo.

## 2. Benchmark de integración (`bench/anubis/integration.py`)

Hay 8 problemas originales escritos para este benchmark: no se usó ningún dato de PLE ni del dataset.

- viga simplemente apoyada
- APU de concreto por m³
- caída de tensión en un cable de BT
- cubicación de losa con abertura
- velocidad en una tubería
- dimensionamiento de una zapata
- costo de ciclo de vida al 8 %
- cubicación desde un plano escaneado

Un resolvedor determinista, sin modelo, produce los entregables (xlsx con fórmulas, docx, dxf, ifc y zip con MANIFEST) por la ruta real de herramientas de HORUS. Lectores independientes los califican contra valores de referencia en forma cerrada.

| Resultado | Valor |
|---|---|
| Problemas | **8/8** |
| Comprobaciones | **50/50** |
| Validadores | openpyxl 3.1.5, python-docx 1.2.0, ezdxf 1.4.5, IfcOpenShell 0.9.0.post1, zipfile |
| Controles negativos | Se detectaron los tres: valor desviado 1 %, volumen IFC desviado 5 % y miembro del ZIP sustituido. |

- Evidencia: `bench/experimental/anubis/integration.json`.
- Los paquetes generados están en `bench/experimental/anubis/integration/`.
- Este benchmark mide si HORUS convierte números correctos en entregables correctos y legibles. **No** mide el criterio de un modelo.

## 3. Seguridad

`tests/test_anubis_security.py` tiene 17 pruebas adversariales:

- **ZIP:** bomba de descompresión de 60 MB comprimida a menos de 200 kB; rutas `../`, absolutas y de Windows.
- **XML:** billion laughs y XXE en docx, xlsx y svg.
- **PNG:** bomba de píxeles (20000²), bomba de inflado y PNG truncado.
- **PDF:** bomba Flate y `/Length` falso.
- **DXF:** basura y límite de entidades.
- **Inyección:** STEP (nombre con `');#1=IFCPROJECT(…`) y XML de Office.
- **IFC:** GlobalId duplicados.
- **MCP:** blobs sobredimensionados.
- **Paquetes:** miembros fuera del directorio de trabajo.
- **Fórmulas:** de 3000 niveles de profundidad, ciclos y anidamiento de 500 paréntesis.

Defectos reales encontrados y corregidos (`9d91790`):

- `write_xlsx` aceptaba fórmulas DDE o con alcance externo (`=cmd|…`, `WEBSERVICE`, `HYPERLINK`, `CALL`, `IMPORTXML`…).
  - Ahora las rechaza.
  - Un texto que empieza con apóstrofo se guarda como texto, como en Excel.
  - Al leer un libro, esas fórmulas se señalan en `formula_audit.risky`.
- El evaluador de fórmulas no tenía límites de longitud ni de anidamiento: ahora son 8192 caracteres y 64 niveles.
- Una cadena de referencias muy profunda provocaba `RecursionError`. Ahora se informa como no soportada.
- `read_docx` ahora informa los vínculos externos (plantillas remotas) y las macros VBA.

Además, `bench/anubis/adversarial_external.py` verifica que un nombre hostil escrito por ANUBIS lo lean los validadores externos como dato y nada más. Resultado: **6/6**.

- IfcOpenShell: un solo proyecto y el nombre intacto.
- python-docx: un solo párrafo.
- ezdxf: solo la entidad TEXT.
- openpyxl: celda de texto, no fórmula.

## 4. Regresión y kit oficial

- **Suite completa:** **341/341 OK**. Antes de ANUBIS eran 285; tras la misión 010, 312.
- **Kit oficial:** `kit check --cancel-test` sobre `anubis-capabilities` (`5679413`) con `HORUS_ANUBIS=1`.
  - Se ejecutó en un clon desechable (`/workspaces/horus-kitcheck-anubis`). El checkout de la campaña no se tocó.
  - Modelo: gpt-oss-120b de Groq (cuota gratuita), a través de una pasarela LiteLLM local. Groq responde con error Cloudflare 1010 si se llama directamente desde el proxy de salida.
  - Código de salida 0.

| Etapa | Resultado |
|---|---|
| submission.yaml, files (218), build (46 s) | PASS |
| model (2,0 s), listen (3 s) | PASS |
| smoke | PASS: 15 s, 9 solicitudes |
| mcp | PASS: 86 s, 14 solicitudes |
| cancel | PASS: `done` en menos de 10 s |
| artifacts | WARN: aún no hay `artifacts/` (exige `eval/run.py`) |

Evidencia: `bench/experimental/anubis/kit_check.json`. `ready: false, unready: own-model` es lo esperado en una ejecución con modelo propio.

## 5. Campaña AMUN

| Fecha | Qué pasó |
|---|---|
| 20-12 | La campaña se reanudó a las 14:43 UTC y se pausó por cuota hacia las 15:00 UTC (código 3). |
| 20-12, 15:29 UTC | Cuota de gpt-oss-20b: 1 solicitud restante; se repone en unas 23 h 45 min. |
| 21-12, 15:20 UTC | Queda programada una tarea única, «horus-amun-resume-2026-12-21», con estos pasos: verificar cuota → respaldar el estado → reanudar (se conservan los 24 casos válidos por versión) → copiar los resultados en local sin commit → detener el Codespace. Necesita la aplicación abierta. |

Resultado a la fecha, sobre 24 problemas comunes de 40:

| Versión | Aciertos |
|---|---|
| V5 | 23/24 |
| V3 | 22/24 |
| V4 | 20/24 |

El Codespace quedó detenido.

## 6. Correo y dataset

- **Google:** el hilo enviado el 18-12 a ple-bench@google.com sigue con un solo mensaje. **Sin respuesta.**
- **Dataset en HF:** https://huggingface.co/datasets/google/physical-engineerings-last-exam. Está protegido (`gated: auto`) y no se descargó.

## 7. Limitaciones

- No se midió ningún modelo usando ANUBIS en tareas de ingeniería. El benchmark usa un resolvedor determinista, y el `kit check` solo cubre las tareas smoke y MCP.
- **Raster:**
  - Solo PNG no entrelazado y líneas horizontales o verticales; no hay diagonales, arcos ni OCR.
  - Es Python puro: 5,4 s para 4 MP, así que un escaneo A1 a 300 ppp (unos 35 MP) tardaría cerca de 50 s.
- **DXF:** se escribe en R12. Las cotas son entidades simples, no objetos DIMENSION asociativos.
- **IFC:** los perfiles poligonales solo se extruyen en vertical, y no hay geometría booleana más allá de las aberturas.
- **Word:** no hay imágenes, encabezados ni pies de página, ni ecuaciones.
- **Fórmulas:** las de alcance externo se rechazan al escribir, pero no se reescriben.
- **Validadores:** los externos (ifcopenshell, python-docx, ezdxf) solo están en el entorno de pruebas, no en el bundle.
- **Kit:** la respuesta final del smoke MCP incluye la línea «Open items noted in the final review: done»; es cosmético.

## 8. Pendiente

1. Resultado de la reanudación de AMUN del 21-12, y su commit de datos en `v5-amun` si la usuaria lo aprueba.
2. Respuesta de Google o acceso a un modelo `google-cloud`: sin ello, el envío sigue en NO-GO.
3. Decisión de la usuaria sobre fusionar `anubis-capabilities`.
