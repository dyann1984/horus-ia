# Misión 016 — HORUS: Official Pilot

Fecha: 2026-12-20 · Gasto: 0 USD · Inferencias de modelo: **0** · Repositorio privado (comprobado: `PRIVATE`) · AMUN, OSIRIS y ANUBIS sin cambios

## Dictamen: **NO-GO** (bloqueado por el acceso al dataset, no por la técnica)

- El piloto **no se pudo ejecutar**: no existe un `HF_TOKEN`.
  - Los secretos de Codespaces son solo `GROQ_API_KEY` y `HORUS_ADMIN_TOKEN`, y en este PC tampoco hay token.
  - Sin token no se puede descargar ninguna tarea, porque el dataset está restringido (`gated: auto`).
- Por eso **no hay** puntuación, tokens, memoria, almacenamiento ni calidad medidos. No se presenta ninguna cifra inventada.
- Todo lo demás está **listo y verificado en Linux**. En cuanto el token exista, el piloto se lanza con un solo comando (sección 6).

| # | Punto | Resultado |
|---|---|---|
| 1 | Publicación y respaldo | `ple-official` = `06ee631` en el repositorio privado; etiqueta anotada `ple-candidate-001` → `06ee631` publicada |
| 2 | AMUN, OSIRIS y ANUBIS | Sin cambios: `v6-osiris` `2f2e8ec`, `ple-readiness` `c41d1d9`, `anubis-capabilities` `2889f92` |
| 3 | Juez | `qwen/qwen3.8-27b` en Groq, plan gratuito, con cuota propia (sección 2) |
| 4 | Script del piloto en Linux | Sintaxis correcta y prueba en seco correcta sin inferencias (sección 3) |
| 5 | Pasarela local y transparencia | Autorizada por la regla de Kaggle sobre «personal LLM … API key»; el modelo y el juez reales quedan declarados en la Writeup (sección 4) |
| 6–7 | Piloto y mediciones | **No ejecutado:** falta el acceso al dataset |
| 8 | Viabilidad de las 29 tareas | Depende de las peticiones por tarea, que el piloto medirá. Hay un **límite nuevo y estricto**: 100 peticiones al día (sección 5) |
| 9 | Presupuesto y visibilidad | 0 USD; repositorio privado |

## 1. Publicación

```
06ee631b2364c1caa2d72ac7a0f9c957dbb97107  refs/heads/ple-official
a8694bb9eb4f5efd3fd549b19a7f3db72059a37e  refs/tags/ple-candidate-001  (-> 06ee631)
```

## 2. Juez seleccionado

Fuente: página oficial de límites de Groq, https://console.groq.com/docs/rate-limits, leída el 2026-12-20, plan gratuito.

| Modelo | RPM | RPD | TPM | TPD | Uso |
|---|---|---|---|---|---|
| `openai/gpt-oss-120b` | 10 | **100** | 8K | 200K | Arnés (el modelo declarado) |
| `openai/gpt-oss-20b` | 10 | 100 | 8K | 200K | Campaña AMUN: no se toca |
| `qwen/qwen3.8-27b` | 10 | 100 | 8K | 200K | **Juez** |

- **Por qué este juez:**
  - es el único modelo de texto general del plan gratuito, aparte de los dos gpt-oss;
  - tiene su propia cuota, sin quitar peticiones al arnés ni a AMUN;
  - cuesta 0 USD.
- **Disponibilidad:** el endpoint `/models` de Groq, que no gasta inferencia, confirma que los tres modelos están disponibles.
- **Si está permitido:** el kit acepta cualquier juez compatible con OpenAI (`JUDGE_BASE_URL`), y Kaggle exige declararlo en la Writeup.
- **Advertencias:**
  - es más débil que el juez oficial (Claude Opus 5.5), así que las puntuaciones locales de las tareas `rubric` solo se aproximan a las oficiales;
  - el piloto elegido (`wind-diaphragm-shear`) se califica con `checks` y **no usa juez**.

## 3. Verificación del piloto en Linux (Codespace, sin inferencias)

Los archivos subidos al Codespace tienen el mismo sha256 que los locales: `pilot_one_task.sh` `6bc9c45c…34c1` y `litellm_groq.yaml` `1f10ee9a…676c`.

| Comprobación | Resultado |
|---|---|
| `bash -n` | OK |
| Sin `HF_TOKEN` | Se niega a arrancar (exit 1, «request dataset access first; nothing was run») |
| `DRY_RUN=1` | La pasarela LiteLLM arranca y sirve `['gpt-oss-120b', 'horus-judge']` |
| Acceso desde los contenedores | La pasarela responde HTTP 200 en la IP del bridge de Docker |
| Archivo de entorno | Se generan las 6 claves esperadas y se borra al terminar |
| Bloqueo | FREE; kit `5cf736f`; entrada `06ee631` |
| Limpieza | No quedan procesos de la pasarela al salir |

- **Cambios en el script desde la M015:**
  - el juez queda fijado;
  - nuevo modo `DRY_RUN`;
  - la espera de la pasarela sube a 5 min y falla de forma explícita;
  - se corrige la variable `SAMPLER` bajo `set -u`.
- **Sin verificar:** las llamadas reales a herramientas de gpt-oss a través de LiteLLM, porque se probaron en la M009 por otra vía. Es lo primero que comprueba el piloto, con `kit check` antes de la tarea.

## 4. Pasarela local: base en las reglas y transparencia

- **Lo que dicen las reglas** (Kaggle Overview, verificada en la M014): se pueden generar `artifacts/` «with any self-hosted open-weight model or personal LLM subscription/API key», y cambiar `model_api` antes del commit no descalifica, siempre que la Writeup documente el modelo y el juez locales.
- **Encaje:**
  - nuestra clave de Groq es una clave personal de API;
  - la pasarela solo traduce el nombre del modelo, y los pesos son los mismos (gpt-oss-120b, de pesos abiertos).
- **Transparencia** (`WRITEUP_DRAFT.md`, ya actualizado):
  - dice que los artifacts se hicieron con gpt-oss-120b servido por Groq a través de una pasarela LiteLLM;
  - nombra el juez, `qwen/qwen3.8-27b`;
  - explica por qué el manifiesto registra `google-cloud/gpt-oss-120b`.
- **Confirmación pendiente:** la confirmación expresa de los organizadores está en el borrador de correo, que sigue **sin enviar**.

## 5. Viabilidad de las 29 tareas (sin datos del piloto)

**Restricciones medidas o publicadas:**

| Límite | Valor | Fuente |
|---|---|---|
| Peticiones al modelo del arnés | **100 al día** | Página de Groq |
| Tokens | 200 000 al día y 8 000 por minuto | Página de Groq |
| Tiempo por tarea | 6 h | Kit |
| Días útiles | 21-12 → 3-01 ≈ **14 días** | Dejando el 4-01 para checks y commit |
| Problemas propios (no son PLE) | 11 llamadas / 45 k tokens / 277 s (V5 S1) y 18 llamadas / 61 k / 412 s (V6 C1) | M012 |

**Consecuencias:**
- **Ninguna tarea puede pasar de unas 100 llamadas al modelo** porque una ejecución no puede repartirse entre días. Una tarea que necesite más se corta con un 429 y puntúa como incompleta.
- Las 29 tareas en 14 días exigen **una media de ~2 tareas al día: ≤ 50 llamadas y ≤ 100 k tokens por tarea**, y eso con la campaña OSIRIS pausada, porque comparte la cuota de gpt-oss-120b.

| Llamadas / tokens por tarea (medido en el piloto) | Tareas por día | 29 tareas en | ¿Antes del 5-ene? |
|---|---|---|---|
| ≤ 33 / ≤ 66 k | 3 | ≈ 10 días | Sí, con margen |
| ≤ 50 / ≤ 100 k | 2 | ≈ 15 días | Al límite: sobran 1 o 2 tareas |
| ≈ 100 / ≈ 200 k | 1 | 29 días | No: unas 14 tareas; el resto cuenta 0 |
| > 100 | — | — | No: las tareas no terminan con este proveedor |

La cifra de llamadas de los problemas propios (11–18) cae en la fila «Sí». Pero las tareas oficiales son más largas y tienen más entregables, así que **no se puede extrapolar**: solo el piloto lo decide.

## 6. Qué hace falta para pasar a GO

1. **Diana:**
   - solicita el acceso al dataset;
   - crea un token de lectura;
   - lo guarda como secreto de Codespaces `HF_TOKEN` (https://github.com/settings/codespaces), asignado al repositorio `dyann1984/horus-ia`.

   Si el Codespace ya está en marcha, hay que reiniciarlo para que reciba el secreto.
2. **Agente:** ejecuta el piloto, con el bloqueo de campañas libre y fuera de la ventana de OSIRIS (12:00–14:40 UTC):
   ```bash
   cd /workspaces && GROQ_API_KEY=$(grep -m1 '^GROQ_API_KEY=' /workspaces/.codespaces/shared/.env | cut -d= -f2-) \
     MODEL_PROXY_KEY=pilot-$RANDOM$RANDOM TASK=wind-diaphragm-shear bash /workspaces/ple-pilot-tools/pilot_one_task.sh
   ```
3. **Criterio de GO**, con los resultados del piloto:
   - `kit check` en verde;
   - la tarea termina sin 429 y `kit artifacts` la marca como utilizable;
   - consume ≤ 50 llamadas y ≤ 100 k tokens;
   - cabe en la memoria y el disco del Codespace.

   Si se cumplen, **GO** a ejecutar las 29 tareas por lotes. Si no, se ejecuta un subconjunto priorizado y se documenta en la Writeup.
