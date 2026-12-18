# HORUS PHOENIX CLOUD V1 — Informe de operación

Fecha: 18-12-2026 · Presupuesto: 0 MXN · Gasto: 0 · Rama: `feature/horus-phoenix-cloud`

## 0. Corrección de una premisa

La orden menciona «el correo enviado a Google». **Ese correo no se envió**: en la misión 006, Gmail pidió una verificación de identidad que solo puede completar la titular de la cuenta. El borrador sigue en `docs/CONSULTA_ORGANIZADORES_EN.md`.

## 1. Auditoría y preservación

| Paso | Resultado |
|---|---|
| Proyecto localizado | `D:\HORUS IA`: harness PLE (`serve.py`, `harness.py`), PTAH (27 calculadoras), AEGIS (6 compuertas), ORACLE, KHEPRI y MAAT; 66 archivos versionados |
| Respaldo previo | `D:\HORUS_BACKUPS\horus_ia_20261218T155700.bundle` (historial completo, verificado con `git bundle verify`) y `horus_ia_worktree_20261218T155700.zip` |
| Rama | `feature/horus-phoenix-cloud`, creada desde `0abac56` |
| Código existente | Preservado. La entrada PLE no importa el paquete nuevo. Las 186 pruebas de MAAT siguen pasando dentro de las 217 actuales. |

## 2. Qué se implementó

Detalle en `HORUS_CLOUD_ARCHITECTURE.md`.
- **Capa de proveedores** (`phoenix/providers.py`): HORUS corre sin cambiar su núcleo sobre cualquier API compatible con OpenAI. Elige por prioridad, disponibilidad, límites y presupuesto. Se recupera de errores, tiene cortacircuitos, controla tokens y costos (0 USD por defecto) y deja una traza por inferencia sin guardar el contenido.
- **Cola persistente** (`phoenix/jobs.py`): SQLite, arrendamientos, recuperación tras interrupciones, reintentos, concurrencia acotada y caché de resultados deterministas.
- **Seguridad** (`phoenix/guard.py` y `server.py`): validación de entradas, filtro de inyección de prompts, redacción de credenciales, autenticación Bearer, solo lectura por defecto, límite de frecuencia y auditoría.
- **Panel ANURYX** (`dashboard/index.html`): motores, proveedores, recursos, trabajos, resultados, latencia, tokens, costos, alertas y auditoría. Verificado en el navegador contra el servicio local.
- **Contenedor y nube:** `Dockerfile.phoenix` (no root, healthcheck), `.devcontainer` para Codespaces y CI de GitHub Actions con pruebas, seguridad, construcción y prueba de humo del contenedor.
- **Corrección de seguridad encontrada por la CI:** el GATE 6 analizaba XML no confiable de docx y xlsx. Ahora rechaza DTD y entidades antes de analizar, con su prueba.

## 3. Estado real de cada plataforma

| Plataforma | Estado | URL real |
|---|---|---|
| GitHub (repositorio privado) | **Desplegado** | https://github.com/dyann1984/horus-ia (privado: solo con tu sesión) |
| GitHub Actions | **En ejecución y en verde** | https://github.com/dyann1984/horus-ia/actions/runs/50398519152 |
| GitHub Codespaces | Configurado, no creado: `gh` necesita el permiso `codespace` (iniciar sesión de nuevo) | — |
| Oracle Cloud | **Bloqueado**: exige tarjeta de crédito; la regla vigente lo prohíbe | — |
| Groq / OpenRouter | Integrados en el código, sin claves (requieren tus cuentas) | — |
| Hugging Face | Integrado; excluido por presupuesto (precio por token variable) | — |
| Supabase | No usado: SQLite cubre la persistencia y el plan gratuito se pausa por inactividad | — |
| Vercel | No desplegado: el panel lo sirve el propio servicio; no se crearon cuentas | — |
| Kaggle | No usado: sin Docker, no aplica al protocolo PLE | — |

**No existe un servicio persistente público.** No se declara ningún despliegue que no exista.

## 4. Compatibilidad con la competencia

Las reglas exigen que `artifacts/` lo genere `eval/run.py` con el modelo `google-cloud` declarado. PHOENIX no sustituye al evaluador y rechaza explícitamente los trabajos `ple_task`. Las 29 tareas siguen sin poder ejecutarse en la nube gratuita por tres motivos:
- falta el modelo de pago;
- falta el juez;
- las tareas piden hasta 6 CPU y 16,25 GB, cuando el runner gratuito tiene 2 vCPU y 8 GB y Codespaces gratuito llega como mucho a 4 núcleos y 16 GB.

Se hicieron pruebas internas, y queda registrado que no equivalen a la evaluación oficial.

## 5. Intervenciones que necesito de ANURYX

1. **Codespaces:** ejecutar `gh auth refresh -h github.com -s codespace` (abre el inicio de sesión de GitHub).
2. **Inferencia gratuita (opcional):** crear cuentas en Groq u OpenRouter y guardar sus claves como *Codespaces secrets*.
3. **Oracle Cloud:** solo si autorizas registrar una tarjeta (sin cargo en Always Free). Hoy está prohibido.
4. **Correo a Google:** completar la verificación de la cuenta o enviarlo manualmente.

## 6. Dictamen

| Ámbito | Dictamen | Evidencia |
|---|---|---|
| Preservación de HORUS y MAAT | **GO** | 217/217 en local y en la nube; laboratorio MAAT sin regresiones |
| Capa de proveedores, cola, seguridad y panel | **GO** (uso interno) | Pruebas y CI en verde |
| Migración «completamente operativa» a la nube | **NO-GO** | Solo la CI corre en la nube. No hay servidor persistente: Oracle está bloqueado por la tarjeta y Codespaces por la falta de permiso. |
| Ejecución oficial de las 29 tareas PLE | **NO-GO** | Sin modelo `google-cloud` de pago, sin juez y sin recursos suficientes |
| Envío a Kaggle | **NO-GO** | Sin `artifacts/` oficiales; además requiere tu autorización |
