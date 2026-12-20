# Misión 015: HORUS, Road to Kaggle

Fecha: 2026-12-20 · Gasto: 0 USD · Sin inferencias de modelo · OSIRIS, AMUN y ANUBIS sin cambios · Repositorio privado (comprobado: `PRIVATE`)

## Dictamen

| Punto | Estado verificado |
|---|---|
| 1. OSIRIS, AMUN y ANUBIS intactos | **Sí.** El código de las ramas `v6-osiris` (`2f2e8ec`), `ple-readiness` (`c41d1d9`) y `anubis-capabilities` no cambió. El candidato oficial es una rama nueva que solo cambia `submission.yaml`. |
| 2. Candidato oficial | **Preparado:** rama local `ple-official` (`06ee631`) = V5 AMUN (`c41d1d9`) más `submission.yaml` con `google-cloud/gpt-oss-120b`. El parser del kit lo acepta como modelo enviable. Las pruebas pasan (285/285). |
| 3. Estrategia distribuida | **Diseñada** (`ESTRATEGIA_EJECUCION.md`). El límite real son los tokens, no las máquinas. |
| 4. Piloto oficial | **Preparado, no ejecutado:** falta el acceso al dataset. `pilot/pilot_one_task.sh` se niega a arrancar sin `HF_TOKEN`. |
| 5. Artifacts frente a reglas y kit | **Ruta verificada en el código del kit** (sección 3). `kit artifacts` sobre el candidato: REFUSED, solo porque no hay `artifacts/` (las 29 tareas, «missing»). |
| 6. Writeup | **Borrador iniciado** (`WRITEUP_DRAFT.md`) con los 5 criterios. Todo lo que no está medido aparece como [PENDING]. |
| 7. Bloqueo AMUN/OSIRIS | **Implementado y probado** en el Codespace. Las dos tareas programadas lo usan. |
| 8. Presupuesto y visibilidad | 0 USD; no se publicó nada. Solo se subió `ple-submission-prep`, como estaba autorizado. |
| 9. Acciones manuales | `ACCIONES_MANUALES.md`: 12 acciones con enlaces. |

## 1. Capacidades activadas en el candidato oficial

| Capacidad | Evidencia | ¿Activada? |
|---|---|---|
| V5 AMUN (PTAH, AEGIS, MCP, protocolo) | `kit check --cancel-test` completo (M009); S1 PASS en vivo con gpt-oss-120b (M012) | **Sí** (base del candidato) |
| ANUBIS (`HORUS_ANUBIS=1`) | Pruebas deterministas y `kit check` (M011), pero nunca medida con un modelo en tareas de ingeniería; además, no está en `c41d1d9` | No |
| OSIRIS (`HORUS_OSIRIS=1`) | 1 PASS en vivo (C1) y −20,6 % de overhead, sin comparación común con AMUN (M013: NO-GO) | No |

- `env` fija los ajustes de las ejecuciones verificadas: `REASONING_EFFORT=low`, `MAX_OUTPUT_TOKENS=8000` y `HORUS_COMPACT_CHARS=16000`. El arnés de `c41d1d9` lee las tres variables (`harness.py:54,61,70`).
- El nombre de la entrada pasa a ser `horus-amun`.
- Si la campaña demuestra la mejora de OSIRIS, el cambio es: la base `v6-osiris` y `HORUS_OSIRIS: "1"` en `env`.

## 2. Bloqueo compartido de campañas

- **Mecanismo:** `/workspaces/horus_campaign_lock.sh` (copia en `campaign_lock/`, sha256 `5168cdb2…a9ee`, igual en el Codespace) usa un `flock` del kernel. El bloqueo se libera solo cuando muere el proceso titular, así que nunca queda un bloqueo huérfano.
- **Prueba en el Codespace:**

  | Caso | Resultado |
  |---|---|
  | Estado inicial | FREE |
  | Con un titular activo | BUSY |
  | Segundo arranque | Rechazado, código 75 |
  | Tras terminar el titular | FREE |
  | Tras un `kill -9` del titular | FREE; el siguiente arranca |
  | Código de salida 3 (pausa por cuota) | Se propaga intacto |

- **Tareas programadas actualizadas:** solo cambian la orquestación, no el código de las campañas.
  - Ambas comprueban `--status`, arrancan a través del bloqueo y apagan el Codespace solo si está FREE.
  - AMUN espera hasta 1 h si OSIRIS lo tiene; si sigue ocupado, se pospone sin apagar nada.
  - El piloto también corre bajo el mismo bloqueo.

## 3. ¿Valen los artifacts del modelo de desarrollo? (código del kit `5cf736f`)

- **Qué comprueba `kit artifacts`** (`kit/artifacts.py`):
  - el digest del dev set;
  - el `harness_tree` del manifiesto frente al commit enviado;
  - los blobs de cada archivo y del mensaje final.

  No compara el proveedor del modelo; `model_api` solo queda registrado en el manifiesto (`kit/export.py:89`).
- **Si el arnés cambia después de la ejecución,** solo pasa sin aviso un cambio en archivos de documentación (`DOCS_RE`). `submission.yaml` forma parte del digest: cambiar `model_api` después de generar los artifacts produce el aviso «the harness changed after these artifacts were made». Por eso se declara `google-cloud/gpt-oss-120b` **antes** de ejecutar, y el modelo se sirve con `MODEL_PROXY_URL`, una pasarela LiteLLM hacia Groq con el mismo modelo.
- **Ejecuciones por lotes:** `--tasks` actualiza solo esas tareas (`docs/artifacts.md`), así que se puede ejecutar por lotes y en días distintos sobre el mismo commit.
- **Reglas de Kaggle** (verificadas en la M014): permiten artifacts hechos con un modelo personal, declarándolo en la Writeup. El correo pendiente pide la confirmación expresa.
- **Sin verificar todavía:**
  - qué revisión del dataset acepta el dev set: el kit fija `b3857a3` y el dataset está en `cff3e54`;
  - el comportamiento real de LiteLLM con las llamadas a herramientas de gpt-oss en el kit. En la M009 funcionó con `openai-compatible`, pero no con `MODEL_PROXY_URL`. El piloto lo comprueba.

## 4. Riesgos

1. **Tokens por dev task, sin medir.** Con 200 k tokens/día de Groq, quizá no se lleguen a ejecutar las 29 tareas antes del 5-ene. Mitigación: piloto, orden por tareas `checks` y pausar la campaña OSIRIS (decisión de la usuaria).
2. **World images de 17 GB:** no caben en el disco del Codespace. Requieren WSL2 + Docker en el PC (aprobación de la usuaria).
3. **Juez local:** el modelo está por confirmar; tiene que ser un modelo con cuota propia en Groq.
4. **Scripts del piloto:** no se pudieron revisar con `bash -n` en local (no hay bash en Windows). El bloqueo sí se ejecutó y probó en Linux.

## 5. Archivos

- En `ple-submission-prep` (`docs/ple_submission/`):
  - `ESTRATEGIA_EJECUCION.md`;
  - `WRITEUP_DRAFT.md`;
  - `ACCIONES_MANUALES.md`;
  - `campaign_lock/horus_campaign_lock.sh`;
  - `pilot/pilot_one_task.sh`;
  - `pilot/litellm_groq.yaml`;
  - este informe.
- Candidato: rama local `ple-official`, `06ee631`, sin subir. Subirla al repositorio privado necesita tu autorización.
