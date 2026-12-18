# OPERACIÓN HORUS 005 — RA: CLOUD INFRASTRUCTURE — Informe de viabilidad

Fecha: 18-12-2026 · Presupuesto autorizado: **0 USD** · Gasto real: **0 USD**.
No se instaló nada ni se registró ninguna tarjeta. No se contrató ningún servicio, no se publicó código y no se envió ningún mensaje.
Las únicas consultas de red fueron lecturas públicas: documentación, metadatos públicos del conjunto de datos de Hugging Face y la comprobación del `HEAD` remoto del repositorio oficial.
Los avances de MAAT siguen intactos: 186/186 pruebas en verde, y ningún archivo de `ptah/`, `bench/` ni `tests/` ha cambiado en esta misión.

## 1. Fuentes oficiales consultadas

- **Repositorio oficial:** `google-research/ple`. La copia local `D:\PLE-OFICIAL\ple` está en `5cf736f` (23-11-2026), igual que el `HEAD` remoto.
- **Documentos leídos:** `README.md`, `docs/rules.md`, `docs/models.md`, `docs/local-models.md`, `eval/README.md`, `eval/dev_set.yaml` y `kit/README.md`.
- **Conjunto de datos:** `google/physical-engineerings-last-exam` en Hugging Face, protegido con aprobación automática.
  - Metadatos públicos: `HEAD` `cff3e54…` (11-12-2026), distinto de `tasks_revision b3857a3…` en `dev_set.yaml`. `eval/run.py` usa por defecto el último commit.
  - El contenido de las tareas, incluido `task.toml`, devuelve **401** sin aceptar los términos con una cuenta.

## 2. Hallazgo decisivo: qué produce un `artifacts/` válido

1. **Modelo declarado.** `docs/rules.md` exige que `artifacts/` lo exporte `eval/run.py` con el harness entregado y el modelo `google-cloud/<id>` declarado. No vale otro modelo ni editarlo a mano.
2. **Facturación.** En local, esos modelos solo se sirven con `kit/model_proxy`, que usa Vertex AI **facturado al proyecto de Google Cloud del participante** (`docs/models.md`). Una pasarela LiteLLM propia que sirva los mismos nombres también vale, pero llama igualmente a un proveedor de pago.
3. **Modelos propios.** Un modelo propio (`gemini/`, `openai/`, `anthropic/` u `openai-compatible/`) solo sirve para ejecuciones locales. `kit check` **nunca** lo da por "ready to submit".
4. **Docker.** `kit check` y `eval/run.py` exigen un daemon Docker **local**; un `DOCKER_HOST` remoto no está soportado. Construyen para `linux/amd64`.

**Consecuencia:** con 0 USD y sin créditos de los organizadores, **no existe ninguna vía oficial para producir el `artifacts/` de las 29 tareas** que acepta una entrega. Lo gratuito solo sirve para ensayos locales sin valor de entrega. Además, esos ensayos también necesitan Docker en algún sitio.

## 3. Requisitos de las 29 tareas

**Datos oficiales comunes:**
- Límite de 360 min por tarea en todas (`dev_set.yaml`).
- Contenedor de tarea de 2–4 CPU y 4–12 GB.
- Contenedores de serve y salida: 2 CPU y 4,25 GB adicionales.
- El hueco mayor del conjunto completo es de 6 CPU y 16,25 GB.
- Unos 10 GB de imágenes base.
- Las 12 tareas con entorno de mundo usan imágenes de unos 17 GB cada una, con al menos 1 h de construcción.
- Todo se construye para `linux/amd64`.

Las columnas «Archivos» y «MB» vienen de los metadatos públicos del conjunto de datos (sin leer contenido protegido). Los **CPU y la RAM exactos por tarea** están en cada `task.toml`, que solo se puede leer tras aceptar los términos. Aquí figuran como el rango oficial y no se inventan.

| # | Tarea | Calificación | ¿Juez LLM? | Entorno | Archivos | MB | Docker | CPU / RAM |
|---|---|---|---|---|---|---|---|---|
| 1 | data-hall-mep-routing | checks | No | Dockerfile | 34 | 2,4 | Sí | 2–4 / 4–12 GB (protegido) |
| 2 | fire-test-validation-memo | rubric | Sí | Dockerfile | 65 | 1,7 | Sí | ídem |
| 3 | data-hall-mep-routing-offset | checks | No | Dockerfile | 34 | 2,3 | Sí | ídem |
| 4 | eor-review-corrections | checks-judge | Sí | Dockerfile y verificador propio | 117 | 17,8 | Sí | ídem |
| 5 | foundation-strategy | checks-judge | Sí | Dockerfile y verificador propio | 73 | 103,1 | Sí | ídem |
| 6 | landscape-sheet-revision | rubric | Sí | Dockerfile | 127 | 2,4 | Sí | ídem |
| 7 | data-center-site-model | checks | No | Dockerfile | 42 | 61,4 | Sí | ídem |
| 8 | engineers-estimate-check | rubric | Sí | **Mundo (compose y MCP)** | 2304 | 31,8 | Sí, imagen de unos 17 GB | ídem |
| 9 | footing-settlement-verification | rubric | Sí | **Mundo** | 2298 | 32,0 | ídem | ídem |
| 10 | solar-supplemental-review | rubric | Sí | **Mundo** | 3051 | 42,9 | ídem | ídem |
| 11 | solar-witness-test-package | rubric | Sí | **Mundo** | 3051 | 43,0 | ídem | ídem |
| 12 | frame-extension-method | checks | No | Dockerfile y verificador | 55 | 60,9 | Sí | ídem |
| 13 | fire-solve-convergence | rubric | Sí | **Mundo** | 2356 | 33,6 | Sí, unos 17 GB | ídem |
| 14 | les-mesh-resolution | rubric | Sí | **Mundo** | 2356 | 33,6 | ídem | ídem |
| 15 | mv-conveyance-study | checks | No | Dockerfile y verificador | 89 | 26,8 | Sí | ídem |
| 16 | data-hall-device-takeoff | checks | No | Dockerfile y verificador | 71 | 35,9 | Sí | ídem |
| 17 | division-26-specifications | checks | No | Dockerfile y verificador | 151 | 21,0 | Sí | ídem |
| 18 | heat-rejection-life-cycle-cost | checks | No | Dockerfile y verificador | 74 | 75,4 | Sí | ídem |
| 19 | cooling-water-flush-plan | checks | No | Dockerfile y verificador | 73 | 19,5 | Sí | ídem |
| 20 | wind-diaphragm-shear | checks | No | Dockerfile y verificador | 65 | 3,8 | Sí | ídem |
| 21 | seismic-diaphragm-shear | checks | No | Dockerfile y verificador | 64 | 9,8 | Sí | ídem |
| 22 | roof-deck-design | checks | No | Dockerfile y verificador | 58 | 4,3 | Sí | ídem |
| 23 | fill-compaction-acceptance | rubric | Sí | **Mundo** | 2417 | 34,8 | Sí, unos 17 GB | ídem |
| 24 | shoring-design-verification | rubric | Sí | **Mundo** | 2417 | 34,8 | ídem | ídem |
| 25 | emergency-spillway-check | rubric | Sí | **Mundo** | 2365 | 33,7 | ídem | ídem |
| 26 | pre-application-capacity-response | rubric | Sí | **Mundo** | 3181 | 46,3 | ídem | ídem |
| 27 | permission-to-operate-memo | rubric | Sí | **Mundo** | 3181 | 46,3 | ídem | ídem |
| 28 | backfeed-energization-reply | rubric | Sí | **Mundo** | 3181 | 46,3 | ídem | ídem |
| 29 | lv-cable-sizing | checks-judge | Sí | Dockerfile y verificador de ejecución | 60 | 3,7 | Sí | ídem |

**Resumen:**
- 12 tareas `checks` no necesitan juez.
- 17 sí lo necesitan (14 `rubric` y 3 `checks-judge`).
- 12 usan entornos de mundo pesados.
- Las 29 necesitan Docker.
- El peor caso de tiempo, ejecutándolas de una en una, es de 174 h más preparación y calificación (`eval/README.md`).

## 4. GitHub Actions

| Aspecto | Repositorio privado (obligatorio: no publicar código) | Repositorio público |
|---|---|---|
| Runner estándar `ubuntu-latest` | 2 vCPU, 8 GB, 14 GB SSD | 4 vCPU, 16 GB, 14 GB SSD |
| Minutos gratuitos | 2.000 al mes (plan Free) | Ilimitados |
| Duración máxima de un job | 6 h | 6 h |
| Docker | Sí (daemon local del runner) | Sí |
| ¿Cabe una tarea (2–4 CPU más 2 CPU de serve)? | **No**: 4–6 CPU necesarias frente a 2 | Solo las de 2 CPU, y justas; las de 4 CPU no |
| ¿Caben las imágenes de mundo (unos 17 GB más 10 GB base)? | **No** (14 GB) | **No** (14 GB) |
| ¿Cabe una tarea de 6 h más construcción y calificación en un job de 6 h? | No, el job se corta antes | No |
| Minutos frente al conjunto completo | 174 h ≫ 33 h al mes | — |
| Coste del modelo y del juez | Sigue siendo Vertex facturado | Ídem |
| Compatibilidad con el mandato | Exige subir código a GitHub (autorización expresa) | **Prohibido**: publicaría código propietario |

- **`kit check`** (prueba de humo y prueba MCP) en un runner privado: el contenedor de serve ya reserva 2 CPU, todo el runner. Además, la prueba de conectividad del modelo necesita una pasarela con un modelo `google-cloud`, es decir, de pago. **No lo he ejecutado**: crear un repositorio y subir código exige autorización.
- **`kit validate`** (sin Docker) sí cabe en Actions, pero ya se puede hacer en local.
- **Runners mayores:** siempre son de pago, también en repositorios públicos.

**Conclusión:** GitHub Actions gratuito **no permite completar ninguna de las 29 tareas** con el procedimiento oficial. Sí podría ejecutar en integración continua las 186 pruebas de HORUS y `kit validate`.

## 5. Modelos locales y APIs gratuitas

| Opción | ¿Permitida para desarrollo? | ¿Vale para la entrega? | Viabilidad aquí |
|---|---|---|---|
| `gemini/<model>` (AI Studio, nivel gratuito) | Sí, solo en local | No | Los límites gratuitos son por proyecto y por día, y no encontré la lista vigente de modelos gratuitos. Unas 174 h de trabajo agéntico superan con mucho cualquier límite diario. Según sus términos, en el nivel gratuito **Google puede usar las entradas y salidas para mejorar sus productos**, y revisores humanos pueden leerlas. Eso choca con la confidencialidad del código y de los datos de ANURYX. |
| `openai-compatible/` con vLLM, SGLang, llama.cpp u Ollama | Sí, solo en local (`docs/local-models.md`) | No | Esta máquina tiene i7-8750H, 15,8 GB de RAM y Quadro P600 de 4 GB. Los modelos probados oficialmente son `gpt-oss-20b` y `gpt-oss-120b`; el de 120B pide unos 80 GB de GPU. Con 4 GB de VRAM no cabe un modelo útil con llamadas a herramientas y contexto largo. Además, instalar el servidor y Docker está fuera del mandato. |
| `openai/` y `anthropic/` | Sí, solo en local | No | Son de pago. |
| Juez para las 17 tareas | Por defecto Claude Opus 5.5 | — | Solo con modelo propio se puede usar ese modelo como juez, y la puntuación solo es aproximada (`eval/README.md`). |

## 6. Linux con Docker y un servidor de inferencia separado

El procedimiento oficial lo contempla (`docs/local-models.md`, sección 3):
- el servidor del modelo y su puerta de acceso Caddy se ejecutan en otra máquina;
- se pasa `--model-base-url http://<máquina>:8090/v1`, o un nombre HTTPS público si hay NAT (por ejemplo, Cloudflare Tunnel, que corta con error 524 si no hay respuesta en 125 s);
- el servidor debe devolver llamadas a herramientas con y sin streaming.

| Combinación | Docker | Inferencia | ¿Producción oficial de `artifacts/`? | Coste |
|---|---|---|---|---|
| GitHub Actions privado con API gratuita | Insuficiente | Gemini gratuito (solo local) | No | 0 USD, inviable |
| Kaggle, Colab o Cloud Shell | **Sin daemon Docker** | — | No | 0 USD, inviable |
| Notebook con GPU gratuita (Kaggle o Colab) como servidor de inferencia expuesto con túnel | Haría falta otra máquina con Docker | Modelo abierto (solo local) | No | No verificado; probablemente contrario a las condiciones de uso de esas plataformas. **No recomendado.** |
| Máquina Linux propia o prestada (≥ 6 CPU, ≥ 16,25 GB, ≥ 100 GB de disco) con pasarela Vertex | Sí | Modelo `google-cloud` | **Sí** | Hardware fuera del mandato; Vertex de pago |
| Ídem con **créditos de los organizadores** | Sí | Modelo `google-cloud` | **Sí** | 0 USD si los créditos existen (pendiente de la consulta) |

## 7. Costes reales

| Partida | Coste |
|---|---|
| Cómputo, si existiera una máquina con Docker | GitHub Actions privado: 0 USD hasta 2.000 min al mes, pero no sirve. GCP: exige tarjeta, prohibido. |
| Modelo `google-cloud` en las 29 tareas | **No cuantificado**. No tengo precios verificados de Vertex para estos modelos ni una medición del consumo de tokens de HORUS por tarea. No invento la cifra; se puede estimar con un ensayo autorizado de 1 tarea. |
| Juez (17 tareas) | Ídem, no cuantificado |
| Almacenamiento y descargas | Unos 10 GB de imágenes base, más unos 17 GB por mundo, más unos 1 GB de datos de tareas |
| **Gasto de esta misión** | **0 USD** |

## 8. Entregables

- **Este informe:** `docs/MISION_005_RA_INFORME.md`.
- **Borrador de la consulta en inglés, sin enviar:** `docs/CONSULTA_ORGANIZADORES_EN.md`. Pregunta por la pasarela patrocinada, el juez, los créditos, los entornos gratuitos, los artefactos parciales, los runners de integración continua y la revisión del conjunto de datos.
- **MAAT preservado:** commits `8fe3a2c`, `6123493` y `dea796e` intactos; 186/186 pruebas.

## 9. Dictamen GO/NO-GO

| Pregunta | Dictamen | Motivo |
|---|---|---|
| ¿Se pueden completar las 29 tareas oficiales con 0 USD? | **NO-GO** | Un `artifacts/` válido exige un modelo `google-cloud` servido por Vertex de pago, y Docker con 4–6 CPU y hasta 16,25 GB por hueco. Ningún recurso gratuito verificado cumple ambas condiciones. |
| GitHub Actions para las tareas | **NO-GO** | El runner privado tiene 2 vCPU, 8 GB y 14 GB de disco; el público violaría la confidencialidad. |
| GitHub Actions para pruebas de HORUS y `kit validate` | **GO condicionado** | Viable y gratuito en un repositorio privado, pero exige autorizar que se suba el código a GitHub. |
| Ensayos locales con APIs gratuitas o modelos locales | **NO-GO** | Sin Docker no hay ejecución; el nivel gratuito de Gemini cede los datos; la máquina no puede servir un modelo útil. |
| Enviar la consulta a los organizadores | **GO, en cuanto ANURYX lo apruebe** | Es la única vía a 0 USD que podría desbloquear la evaluación oficial. |
| Envío a la competición | **NO-GO** | No hay `artifacts/` oficiales. |

**Decisiones que corresponden a ANURYX SYSTEMS:**
1. aprobar y enviar la consulta;
2. alternativamente, autorizar un presupuesto de Vertex y una máquina Linux con Docker (propia o en la nube);
3. si se quiere integración continua, autorizar un repositorio privado de GitHub.

**Calendario:** la competición cierra el 05-01-2027 (ple-bench.com). La respuesta de los organizadores debe llegar con margen para unas 174 h de ejecución secuencial, o menos en paralelo.

## Fuentes externas

- **GitHub:**
  - [hardware de los runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
  - [límites de Actions](https://docs.github.com/en/actions/reference/limits)
  - [facturación de Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
  - [runners mayores](https://docs.github.com/en/actions/reference/runners/larger-runners)
- **Gemini API:**
  - [términos](https://ai.google.dev/gemini-api/terms)
  - [límites de uso](https://ai.google.dev/gemini-api/docs/rate-limits)
- **Hugging Face:** [conjuntos de datos protegidos](https://huggingface.co/docs/hub/datasets-gated)
- **Competición:** [página de la competición](https://ple-bench.com/competition)
