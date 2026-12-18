# HORUS PHOENIX CLOUD V1 — Arquitectura

Fecha: 18-12-2026 · Rama: `feature/horus-phoenix-cloud` · Repositorio privado: https://github.com/dyann1984/horus-ia

## 1. Principio rector

HORUS tiene dos modos que **no se mezclan**.

| Modo | Punto de entrada | Modelo | Evaluador | Validez para PLE |
|---|---|---|---|---|
| **Competencia** | `serve.py` → `harness.solve` (protocolo WebSocket oficial) | El que entrega el evaluador (`google-cloud/gemini-4-argon`, declarado en `submission.yaml`) | `eval/run.py` oficial con Docker y Harbor | La única válida |
| **PHOENIX** (interno) | `python -m phoenix.server` | Proveedores gratuitos compatibles con OpenAI, a través de `RouterClient` | Pruebas internas (suite, laboratorio MAAT y benchmark) | **Ninguna**: no genera `artifacts/` |

`serve.py` y `harness.py` no importan `phoenix`; lo comprueba la auditoría de compatibilidad. La entrada a la competencia queda exactamente igual que en el commit `0abac56`.

## 2. Componentes

```
                 ┌──────────── dashboard/index.html (panel ANURYX) ────────────┐
                 │                         GET /api/status                       │
 cliente ──HTTP──► phoenix/server.py ── auth Bearer · límite · tamaño · guard ──► auditoría (audit.jsonl)
                 │        │ POST /api/jobs                                        │
                 │        ▼                                                       │
                 │  phoenix/jobs.py  (SQLite WAL: cola, arrendamientos, reintentos, caché)
                 │        │ Runner (asyncio, semáforo de concurrencia)            │
                 │        ▼                                                       │
                 │  phoenix/handlers.py: ptah · selftest · maat_lab · llm_probe · ple_task (rechazado)
                 │        │                              │                        │
                 │   PTAH / AEGIS / ORACLE         phoenix/providers.py (RouterClient)
                 │   (motor determinista)           Groq → OpenRouter :free → autoalojado → HF*
                 └────────────────────────────────── trazas (trace.jsonl) ────────┘
   * HF tiene precio por token variable: se trata como de pago y el presupuesto 0 USD lo excluye.
```

| Módulo | Responsabilidad | Dependencias |
|---|---|---|
| `phoenix/providers.py` | Selecciona el proveedor por prioridad, disponibilidad, límites (RPM y RPD) y presupuesto. Ante 408/409/425/429/5xx, tiempos agotados o errores de conexión pasa al siguiente. Tiene un cortacircuitos (3 fallos → 120 s fuera) y un tope de tokens. Registra una traza por intento con un hash de la petición, nunca su texto. | `openai` (ya era una dependencia) |
| `phoenix/jobs.py` | Cola persistente con estados queued, running, done y failed. Recupera trabajos cuyo arrendamiento expiró, reintenta hasta `max_attempts`, deduplica e idempotiza por hash del contenido, sirve de caché a los trabajos deterministas y permite concurrencia acotada. | stdlib (`sqlite3`, `asyncio`) |
| `phoenix/guard.py` | Valida cargas (tipo, profundidad, longitud), detecta inyección de prompts y credenciales incrustadas, y redacta secretos en los registros. | stdlib |
| `phoenix/server.py` | API y estado del panel. Las escrituras exigen `HORUS_ADMIN_TOKEN`; sin él, el servicio es de solo lectura. Añade cabeceras de seguridad. | stdlib (`http.server`) |
| `dashboard/index.html` | Panel ANURYX: motores, proveedores, recursos, trabajos, resultados, latencia, tokens, costos, alertas y auditoría. | ninguna (HTML + JS sin CDN) |
| `Dockerfile.phoenix` | Imagen `python:3.12-slim` con usuario no root (uid 10001), volumen `/data` y `HEALTHCHECK`. | — |
| `.devcontainer/` | Entorno de Codespaces: Python 3.12 y Docker-in-Docker. | — |
| `.github/workflows/phoenix-ci.yml` | CI con pruebas, MAAT, benchmark, compatibilidad, escaneo de secretos, pip-audit, bandit, construcción de la imagen y prueba de humo. | GitHub Actions |

## 3. Proveedores evaluados (consultados el 18-12-2026)

| Plataforma | Cuota gratuita verificada | Requisito que bloquea | Rol asignado | Estado |
|---|---|---|---|---|
| **GitHub Actions** (repositorio privado) | 2.000 min/mes; runner de 2 vCPU, 8 GB y 14 GB SSD | ninguno | CI, seguridad y construcción de contenedores | **Desplegado y en ejecución** |
| **GitHub Codespaces** | 120 horas-núcleo y 15 GB-mes; bloqueo al agotarse si no hay método de pago | `gh` necesita el permiso `codespace`, que requiere iniciar sesión de nuevo | Desarrollo y ejecución del contenedor | Configurado (`.devcontainer`), **no creado** |
| **Oracle Cloud Always Free** | Ampere A1 con 4 OCPU y 24 GB, sin caducidad | **Exige tarjeta de crédito** en el registro (no admite prepago ni virtual) | Servidor principal | **Bloqueado**: la regla vigente prohíbe registrar tarjetas |
| **Kaggle** | Cuadernos con GPU y cuota semanal | Sin demonio Docker y sin entrada de red general | Cálculo intensivo fuera del protocolo | No usado (no aplica a PLE) |
| **Hugging Face Inference Providers** | Crédito mensual menor de 0,10 USD (cuenta gratuita) | Precio por token variable | Inferencia | En el catálogo, **excluido** con 0 USD |
| **Groq** | Límites por modelo y por organización (RPM, RPD, TPM, TPD); las cifras públicas son contradictorias | Cuenta y clave | Inferencia principal (prioridad 10) | En el catálogo, **sin clave** |
| **OpenRouter** (`:free`) | 50 peticiones/día y 20/min sin créditos comprados | Cuenta y clave | Respaldo (prioridad 20) | En el catálogo, **sin clave** |
| **Supabase Free** | 0,5 GB de base de datos, 500 MB de RAM, pausa tras 7 días de inactividad | Cuenta | Persistencia remota | **No usado**: SQLite local cubre la persistencia; la pausa por inactividad no conviene para trabajos |
| **Vercel Hobby** | No verificado en esta sesión | Cuenta | Panel estático | **No desplegado**: el panel lo sirve el propio servicio |

## 4. Recuperación y resiliencia

| Fallo | Mecanismo | Prueba |
|---|---|---|
| Proveedor con 429/5xx o tiempo agotado | Pasa al siguiente proveedor elegible | `test_fallback_on_rate_limit_and_trace`, `test_timeout_falls_back` |
| Proveedor que falla repetidamente | Cortacircuitos con enfriamiento | `test_missing_key_rate_limits_and_breaker` |
| Proceso eliminado con un trabajo en curso | El arrendamiento expira, el trabajo vuelve a la cola y se agota al llegar al límite de intentos | `test_crash_recovery_and_attempt_limit` |
| Reinicio del servicio | SQLite conserva cola y resultados | `test_persist_dedupe_and_run` |
| Excepción en un manejador | Se registra el error, se reintenta y el runner sigue en marcha | `test_retries_errors_and_concurrency` |
| Corte del flujo del modelo | El harness ya reintenta (`StreamCut`); el router lo anota como «stream cut» | `test_harness_runs_unchanged_through_router` |

## 5. Ejecución de las 29 tareas PLE

La ruta oficial no cambia: `eval/run.py` con Docker, Harbor 0.20.0, el modelo `google-cloud` declarado (Vertex AI de pago) y el juez Claude Opus 5.5. PHOENIX **no la sustituye**: el tipo de trabajo `ple_task` se rechaza de forma explícita (`test_ple_task_is_refused_not_faked`). En la nube gratuita disponible (runner de 2 vCPU y 8 GB, o Codespaces de 2–4 núcleos) no caben las tareas de hasta 6 CPU y 16,25 GB, y sigue faltando el modelo de pago.
