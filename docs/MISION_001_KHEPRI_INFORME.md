# OPERACIÓN HORUS — MISIÓN 001: KHEPRI — Informe de entrega

Fecha: 18-12-2026 · Alcance: `D:\HORUS IA` (código HORUS V01 KHEPRI) y kit oficial PLE.
Este informe recoge solo resultados que se han medido. No se ha hecho ninguna llamada a modelos ni a APIs de pago, y no se ha generado ningún artefacto de evaluación.

---

## 1. Diagnóstico del entorno

| Componente | Estado medido | Requisito PLE | Veredicto |
|---|---|---|---|
| SO | Windows 11 Pro 10.0.26300 | Linux o WSL2 | Hay que usar WSL2 |
| CPU | i7-8750H, 6 núcleos / 12 hilos | Docker con al menos 6 CPU para el dev set completo | OK |
| RAM | 15,8 GB en total, 4,3 GB libres al medir | Docker con **16,25 GB** para la tarea más grande del dev set | **Insuficiente** para la tarea más grande; sí alcanza para un subconjunto |
| GPU | Quadro P600 4 GB + UHD 630 | No es necesaria (el modelo es remoto) | No aplica |
| Disco C: | 23,2 GB libres | Unos 10 GB de imágenes base + unos 17 GB por mundo MCP | **Riesgo**: el VHD de Docker Desktop está en C: por defecto |
| Disco D: | 136,3 GB libres | — | OK: conviene mover allí el disco de Docker y WSL |
| Python | 3.13.17 (`Python313`); el `python` de WindowsApps es un stub; no hay 3.12 | 3.12 en el contenedor (lo instala `uv`) | Aceptable en local; en el build se usa 3.12 |
| Git | 2.55.0.windows.5 | Git de WSL dentro del sistema de archivos Linux | Hace falta el git de WSL |
| uv | **No instalado** | Obligatorio | Pendiente |
| Harbor 0.20.0 | **No instalado** | Obligatorio para `eval/run.py` | Pendiente |
| Docker | Cliente 29.9.2; **daemon detenido** (`docker info` sin servidor) | Daemon local (no se admite DOCKER_HOST remoto) | Pendiente arrancarlo |
| WSL | 3.0.5, kernel 6.18.58; solo hay la distro `docker-desktop` (detenida) | Una distro Linux (Ubuntu) para el kit | **Falta la distro** |
| gcloud / Vertex AI | No instalado | Proxy de modelos `kit/model_proxy` (facturado al proyecto GCP) | Pendiente, y requiere autorizar un presupuesto |
| Hugging Face | Sin token configurado | Aceptar los términos del dataset restringido y crear un token de lectura | Pendiente |

**Repositorio oficial:** clonado en `D:\PLE-OFICIAL\ple`, commit `5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2` (23-11-2026, «Add Gemini 4 Carbon, Neon, and Hydrogen…»), con 100 archivos. Para el uso real hay que volver a clonarlo dentro de WSL (`~/ple`): con una copia en `D:\` (`/mnt/d`), `core.autocrlf` y `core.symlinks` rompen `kit check`.

## 2. Reglas oficiales relevantes (síntesis de `docs/rules.md`, `kit/README.md`, `docs/protocol.md` y `docs/models.md`)

- **Entrada** = un commit de GitHub con `submission.yaml`, el harness y la carpeta `artifacts/` exportada por `eval/run.py` sobre las **29 tareas dev**. El ranking final se hará sobre **56 tareas ocultas**.
- **Puntuación**: cada tarea vale de 0 a 1. En las tareas con objetivo de diseño, `s = 0.4·p + 0.6·G·O'`: incumplir una restricción dura limita el ítem a 0,4.
- **Modelo**: uno de los 11 modelos `google-cloud/<id>`. El evaluador inyecta `OPENAI_BASE_URL` y `OPENAI_API_KEY`, y la clave solo sirve para el modelo declarado (cualquier otro devuelve 403). No se permiten claves en el repositorio.
- **Contenedor de serve**: 2 CPU, 4 GB, sistema de archivos raíz de solo lectura, 1 GB en `/tmp` y en `$HOME`; debe escuchar en `$PORT` antes de 120 s. Salida a red **solo** hacia el endpoint del modelo, sin herramientas alojadas por el proveedor.
- **Tarea**: hasta 6 h; `exec`, `read_file` y `write_file` hasta 10 MB; frames de 16 MiB; más de 20 frames malformados terminan la tarea; hasta 8 peticiones concurrentes.
- **Juego limpio**: no se puede codificar respuestas ni detectar tareas concretas; no se pueden leer los graders ni los `artifacts/` propios; no se pueden **registrar ni guardar los prompts o archivos de las tareas de test**; `artifacts/` nunca se edita a mano.
- **12 tareas dev de tipo rubric usan servidores MCP** (documentos, hojas de cálculo, correo, CAD). Los rubric graders leen `final_message`.

## 3. Auditoría del código HORUS V01 KHEPRI

Inventario: 11 archivos (91.940 bytes) — `harness.py`, `taskbridge.py`, `horus_core.py`, `serve.py`, `submission.yaml`, `requirements.txt`, `README.md`, `LICENSE`, `.gitignore`, `tests/test_core.py`, `tests/test_protocol.py`.

### 3.1 Procedencia (verificada)
Los blob SHA que declara el README coinciden exactamente con `sample_submissions/plan-verify` en el commit clonado (`serve.py` 926eaf5…, `taskbridge.py` 26cc3d6…, `requirements.txt` 13ba6db…, `submission.yaml` 7c501ca…). Se conservan los avisos Apache-2.0 y la marca «Modified for HORUS IA».

### 3.2 Diferencias frente al upstream
- `taskbridge.py`: solo 7 líneas cambiadas; eliminan del stderr y del frame `error` el texto de los frames y de las excepciones. Esto ayuda a cumplir la regla de no registrar contenido de las tareas.
- `harness.py`: se añaden (a) el routing por palabras clave de `horus_core.route_roles` como sugerencia en el prompt, (b) la herramienta `calculate_apu`, (c) logs sin argumentos de herramientas ni texto del plan, (d) un veredicto vacío del verificador se trata como no concluyente y (e) un sufijo en el mensaje final.

### 3.3 Hallazgos (de mayor a menor severidad)

| # | Severidad | Hallazgo | Evidencia |
|---|---|---|---|
| H1 | **Crítica (puntuación)** | El harness **no tiene soporte MCP**: no usa `MCPClient` ni `session.mcp_servers`. Las 12 tareas rubric con mundo MCP no pueden usar sus aplicaciones. `kit check` solo emite un aviso. | Grep: 0 apariciones en `harness.py`; `custom-openai` sí lo implementa |
| H2 | **Alta (estabilidad)** | `calculate_apu` lanza un `TypeError` **no capturado** cuando el modelo envía `items_json` como lista JSON en vez de cadena. Sale de `agent()` y termina la tarea con `error` (o con el resumen previo, si ya existía). | Sonda `probe_apu_tool.py`: `items_as_list_not_string: UNCAUGHT TypeError` |
| H3 | Alta (puntuación) | El mensaje final siempre termina con «Independent review: not confirmed.» cuando no hay PASS. Los rubric graders leen `final_message`, así que el sufijo puede restar puntos sin aportar al entregable. | `harness.py:538` |
| H4 | Media | Las llamadas al modelo no usan streaming, con un timeout de 1800 s. Es justo el límite de inactividad del proxy de salida (30 min); con razonamiento `high` largo se corta. La documentación oficial recomienda streaming. | `harness.py:92`, `docs/models.md` |
| H5 | Media | `harness.py` no tiene ninguna prueba: no se importa en los tests porque exige `MODEL_NAME` al cargarse. Las pruebas cubren `horus_core` y un frame de protocolo. | `tests/` |
| H6 | Media | Faltan requisitos de una entrada: no es un repositorio git, no hay `artifacts/` y no hay `.gitattributes` con `eol=lf`. | Listado del directorio |
| H7 | Baja | El routing por palabras clave es poco fiable: «code», «standard» y «document» aparecen en casi cualquier tarea. ORACLE, ATLAS y otros no tienen pistas suficientes. Solo afecta al texto del prompt. | `horus_core.py:8-17` |
| H8 | Baja | `amount()` rechaza valores negativos, así que no se pueden representar créditos ni deducciones en un APU. Es una decisión documentada, pero limita el uso. | `horus_core.py:34` |
| H9 | Info | `submission.yaml` declara `gemini-4-argon` sin evidencia empírica; el README lo marca como provisional. | `submission.yaml:16` |

Puntos fuertes: aritmética decimal exacta y validada, minimización de logs, separación de roles planificador / ejecutor / verificador, gestión de tiempos heredada del upstream, sin secretos en el código y con la licencia en regla.

## 4. Resultados reales de pruebas

| Ejecución | Intérprete | Resultado |
|---|---|---|
| `python -m unittest discover -s tests -v` | Python 3.13.17 del sistema, sin dependencias | **13 OK, 1 ERROR**: `test_protocol` → `ModuleNotFoundError: No module named 'websockets'` |
| La misma, en un venv aislado (scratchpad) con `openai==3.26.1` y `websockets==15.0.1` fijados | Python 3.13.17 | **14/14 OK** (0,481 s) |
| `python -m compileall -q .` | venv | OK (exit 0; pycache redirigido fuera del proyecto) |
| Sonda de robustez de `calculate_apu` (6 casos) | venv | 5 errores controlados y **1 excepción no capturada** (H2) |
| `kit check` / `eval/run.py` | — | **No ejecutados**: faltan el daemon de Docker, WSL Ubuntu, uv, Harbor, el proxy de modelo con presupuesto y el token HF |

Nota: las pruebas se corrieron con 3.13, no con la 3.12 del contenedor oficial. Hay que repetirlas con 3.12 vía `uv`.

## 5. Arquitectura propuesta (12 agentes)

### 5.1 Principio de diseño
El contenedor de serve tiene 2 CPU y 4 GB, y hay **un único modelo** permitido. Por eso los 12 «agentes» **no** son procesos ni modelos separados: son **perfiles de rol** (prompt + herramientas + verificadores deterministas) que se ejecutan sobre el mismo cliente de modelo y se activan bajo demanda. Toda la lógica pesada (parsers, solvers) es Python determinista, instalado en `/opt/harness` durante el build. Los datos del contenedor de tarea se leen con `read_file`, o los scripts se ejecutan allí con `exec` cuando las herramientas del contenedor lo permiten.

```
                         ┌──────────── HORUS CORE (orquestador) ────────────┐
 task msg ─► Triage ───► │ presupuesto de tiempo/tokens · selección de roles │
 (instr. + inventario    │ plan ► ejecutar ► verificar ► corregir ► entregar │
  de archivos + MCP)     └───────┬───────────────┬───────────────┬──────────┘
                                 │               │               │
        Especialistas de dominio │   Servicios transversales      │  Cierre
   IMHOTEP  civil/geotecnia      │   THOTH   lectura PDF/DOCX/XLSX │  AEGIS  verificación
   ATLAS    estructural          │   THEMIS  normas con evidencia  │         independiente
   TESLA    eléctrica            │   DAEDALUS IFC/CAD/BIM + MCP    │  OSIRIS entregables,
   VULCAN   mecánica/térmica     │   MIDAS   APU, cantidades, LCC  │         formato, rutas,
                                 │   ORACLE  optimización/simulac. │         final_message
```

| Agente | Responsabilidad | Implementación concreta |
|---|---|---|
| HORUS CORE | Triage, presupuesto y bucle plan-ejecución-verificación | Evolución de `harness.py` con streaming, compactación de contexto y el MCP de `custom-openai` |
| IMHOTEP | Asentamientos, capacidad portante, drenaje, movimiento de tierras | Calculadoras: consolidación unidimensional, capacidad portante de Terzaghi/Meyerhof, método racional |
| ATLAS | Cargas, combinaciones, diafragmas, perfiles de acero | Tributación de cargas de viento y sismo, cortante en diafragma, chequeos de miembros (con unidades) |
| TESLA | Caída de tensión, ampacidad, cortocircuito, capacidad de alimentadores | Calculadora de caída de tensión y ampacidad, con tablas **solo de archivos de la tarea** |
| VULCAN | Refrigeración, hidráulica, flushing, CFD/LES | Darcy-Weisbach / Hazen-Williams y balance térmico |
| MIDAS | APU, cuantificaciones, costes de ciclo de vida | `horus_core.calculate_apu` robustecido + VPN/LCC en Decimal |
| DAEDALUS | IFC4, rutas MEP sin choques, herramientas CAD por MCP | `ifcopenshell` en el bundle + detector de choques por cajas envolventes |
| THOTH | Extracción de planos, especificaciones, comentarios y revisiones | `pypdf`/`pdfplumber`, `python-docx`, `openpyxl` en el bundle |
| THEMIS | Registro de restricciones y trazabilidad normativa | Registro estructurado «restricción → fuente → verificación»; sin citar normas que no estén en la tarea |
| AEGIS | Verificación independiente: recálculo, dimensiones, restricciones duras | Contexto nuevo + verificadores deterministas; un FAIL devuelve una lista accionable |
| ORACLE | Optimización cuando la tarea tiene un objetivo (coste mínimo, etc.) | Búsqueda en rejilla o con `scipy.optimize` bajo restricciones duras (G = 1 antes de optimizar O) |
| OSIRIS | Entregables: rutas exactas, formatos legibles por el grader, `final_message` | Comprobación de existencia, formato y apertura de cada entregable + resumen final claro |

### 5.2 Ejecución adaptativa (que no se activen agentes innecesarios)
1. **Triage barato** (sin modelo): un inventario de `workdir` (extensiones, tamaños), `mcp_servers` y palabras clave de la instrucción produce un vector de señales: `has_ifc`, `has_pdf`, `has_xlsx`, `has_mcp`, `has_objective`, `discipline_scores`.
2. **Selección por umbral**: se activan como máximo **2 especialistas de dominio** con puntuación por encima del umbral. Los servicios transversales se activan **solo por señal** (DAEDALUS si hay IFC/CAD/MCP-CAD; THOTH si hay documentos; MIDAS si hay coste o cantidades; ORACLE si hay un objetivo de optimización). AEGIS y OSIRIS se activan **siempre**.
3. **El modelo confirma o corrige** la selección en el paso de planificación, con una sola llamada y sin coste adicional.
4. **Escalado por evidencia**: si AEGIS detecta un fallo de dominio no cubierto, CORE activa al especialista que falta para la ronda de corrección.
5. **Herramientas por rol**: cada rol solo ve sus herramientas. Así el catálogo enviado es menor (menos tokens y menos errores de llamada); el catálogo MCP puede ocupar unos 500 KB y se filtra.

### 5.3 Metodología HELIOS/HERMES aplicada (cumpliendo el juego limpio)
No se han inspeccionado las carpetas `HELIOS*` ni `HERMES AI`; la metodología se aplica tal como la define la misión.
- **Benchmarks independientes**: (a) dev set oficial de 29 tareas vía `eval/run.py`; (b) **holdout sintético propio de ANURYX** (tareas redactadas por el equipo, nunca derivadas de las tareas de test) para medir generalización.
- **Ablaciones**: base `plan-verify` frente a +MCP, +verificadores, +routing, +ORACLE y −AEGIS, con el mismo modelo y la misma semilla de tareas.
- **Caché**: el caché de prefijos del proveedor (Gemini lo hace solo; Claude con `cache_control`) y un caché **en memoria y por sesión** de resultados de herramientas. **Prohibido** un caché persistente entre tareas con contenido de tareas, porque viola «no almacenar prompts ni archivos de test».
- **Optimización de recursos**: 4 GB de RAM y 2 CPU; archivos grandes leídos por partes; límite de concurrencia por debajo de 8; tokens y tiempo por tarea registrados con `session.usage`.
- **Regresión**: suite unitaria + protocolo + harness con un modelo simulado (fake `AsyncOpenAI`) + `kit check` en cada versión, con el commit SHA, la puntuación por tarea, el coste, los tokens y la categoría de fallo.
- **Certificación GO/NO-GO** por hito, con criterios medibles (sección 8).

## 6. Requisitos pendientes

Infraestructura (lo hace el usuario o se autoriza explícitamente):
1. Instalar una distro **Ubuntu en WSL2** y mover el VHD de Docker y WSL a `D:` (C: solo tiene 23 GB libres).
2. Arrancar **Docker Desktop** y asignarle el máximo viable (unas 12 CPU, unos 13–14 GB). No llega a los 16,25 GB: la tarea más grande podría no ejecutarse en local, así que hay que planificar un subconjunto o una VM en la nube.
3. Dentro de WSL: `uv`, `uv tool install harbor==0.20.0 --with websockets` y volver a clonar `ple` en `~/ple`.
4. **Hugging Face**: aceptar los términos de `google/physical-engineerings-last-exam` y crear un token de lectura (en `local.env`, fuera del repositorio).
5. **Modelo y juez**: proyecto GCP con Vertex AI + `gcloud auth application-default login` + `kit/model_proxy/start.sh`. **Requiere autorizar un presupuesto**: el harness y el juez (Claude Opus 5.5) se facturan al proyecto.
6. Repositorio git propio para la entrada (en WSL) con `.gitattributes` `* text=auto eol=lf` y un remoto en GitHub.

Código (se puede empezar ya, sin coste):
7. Corregir H2 (capturar `TypeError` y aceptar lista o cadena en `items_json`).
8. Integrar MCP (H1), basándose en `custom-openai`.
9. Streaming y compactación de contexto (H4).
10. Quitar el sufijo del mensaje final o moverlo al log (H3).
11. Pruebas del harness con un modelo simulado (H5).

## 7. Plan de implementación

| Fase | Entregable | Criterio de salida |
|---|---|---|
| **KHEPRI-1** (ahora, sin coste) | Correcciones H2, H3 y H5; `git init`; `.gitattributes`; pruebas con 3.12 vía uv | Suite verde, sonda APU sin excepciones no capturadas |
| **KHEPRI-2** (infraestructura) | WSL Ubuntu, Docker, uv, Harbor, token HF, proxy de modelo | `kit check --no-smoke` llega a `listen`; `kit models` lista los 11 modelos |
| **KHEPRI-3** (línea base oficial, con presupuesto) | `kit check` completo (smoke + MCP); dev set con el `plan-verify` **sin modificar** y con HORUS actual | Puntuación base medida y registrada (SHA, coste, tokens) |
| **PTAH** | MCP + streaming + triage adaptativo + THOTH/DAEDALUS/MIDAS deterministas | Mejora medible frente a la base sin regresiones en tareas `checks` |
| **MAAT** | Ablaciones y holdout sintético | Cada módulo justifica su coste; los que no aportan se eliminan |
| **SEKHMET** | Presupuesto de tokens y tiempo, compactación y filtrado del catálogo MCP | Coste por tarea dentro del presupuesto fijado |
| **RA** | Comparación de al menos 2 modelos sponsored sobre las 29 tareas | Elección del `model_api` con evidencia |
| **ASCENDANT** | Artefactos exportados por `eval/run.py`, write-up de menos de 2.000 palabras | `kit check` → `ready to submit` |

## 8. Dictamen GO/NO-GO

| Ámbito | Dictamen | Motivo |
|---|---|---|
| Base de código para continuar el desarrollo | **GO condicionado** | Protocolo correcto (14/14 en un venv con las dependencias fijadas), procedencia verificada, aritmética APU correcta. Condición: corregir H2 antes de cualquier ejecución con modelo. |
| Evaluación oficial local (`kit check`, `eval/run.py`) | **NO-GO** | Faltan el daemon de Docker, WSL Ubuntu, uv, Harbor, el token HF y el proxy de modelo con presupuesto autorizado; la RAM no alcanza para la tarea más grande. |
| Envío a la competición | **NO-GO** | No hay `artifacts/`, no es un repositorio git, falta MCP (12/29 tareas afectadas), hay un fallo de estabilidad (H2) y no hay ninguna puntuación medida. |

Siguiente acción recomendada: **KHEPRI-1** (correcciones de código sin coste) en paralelo con **KHEPRI-2** (infraestructura, a cargo del usuario).
