# Misión 014 — HORUS PLE Final Readiness

Fecha: 2026-12-20 (17:00 UTC) · Gasto: 0 USD · Sin inferencias · OSIRIS y los candidatos sin cambios (rama solo de documentación `ple-submission-prep`)

## Dictamen

| Punto | Estado verificado |
|---|---|
| Bloqueo de «artifacts solo con Vertex» | **Resuelto por las reglas.** Kaggle permite generar `artifacts/` con un modelo local o personal, sin cuenta de Vertex, y cambiar `model_api` antes del commit. En Stage 2, Google pone la clave sin costo. |
| Bloqueo real que queda | **Cómputo y tokens para ejecutar los 29 dev tasks**, el acceso al dataset y las acciones que solo puede hacer la usuaria (unirse en Kaggle, aceptar los términos del dataset, enviar el correo). |
| Envío oficial | **NO-GO todavía**: no hay `artifacts/` ni Writeup. Es **alcanzable** antes del 5 de enero de 2027 si se desbloquea el cómputo (plan en la sección 7). |

## 1. Requisitos exactos de envío

Fuente: Kaggle, pestañas Overview y Rules, leídas el 2026-12-20 con el navegador.

- **Canal único:** una **Kaggle Writeup** de un máximo de 2 000 words. Se puede retirar, editar y volver a enviar hasta el cierre. Los borradores sin enviar no se evalúan. La inscripción directa en ple-bench.com está cerrada.
- **Plazos** (11:59 PM UTC):
  - **5 de enero de 2027**: entrega final (Writeup más repositorio con `artifacts/`).
  - 19 de enero: Stage 1 juzgado; pasa el Top 100.
  - 26 de enero: Stage 2 y ganadores.
- **Contenido de la Writeup:**
  - los 5 criterios de la rúbrica;
  - una imagen de portada;
  - 3 figuras: arquitectura, score frente a costo y desglose de fallas en los 29 dev tasks;
  - el SHA de 40 caracteres al inicio y la URL del repositorio en Project Links;
  - el modelo y el juez locales que se usaron.
- **Commit:**
  - en la raíz: `submission.yaml` con un modelo `google-cloud/*`, `serve.py`, `harness.py`, licencia Apache-2.0 o MIT y `artifacts/` sin comprimir, generado por `eval/run.py`;
  - debe pasar `kit check` y `kit artifacts`;
  - si el repositorio es privado: instalar la GitHub App `ple-submission` y hacerlo público al cierre.
- **Reglas:**
  - equipos de hasta 5 personas y **un solo envío por equipo**;
  - los datos son solo para uso en la competencia;
  - el código ganador va bajo Apache-2.0 o MIT, y la Writeup bajo CC BY 4.0.
- **Stage 2:**
  - se vuelve a calificar `artifacts/` y se re-ejecuta en vivo una muestra aleatoria de dev; si no se reproduce, hay descalificación;
  - 56 tareas ocultas × 3 ejecuciones;
  - frontera de Pareto entre score y costo, con un mínimo de 0,138;
  - los errores 400 y los crashes cuentan en contra.

## 2. Créditos, acceso patrocinado y ejecución remota

- **No hay créditos ni ejecución remota para el desarrollo.** Ninguna fuente oficial lo ofrece: ni Kaggle, ni ple-bench.com, ni el kit.
- **Lo que sí está autorizado** (Kaggle Overview):
  - desarrollo local sin facturación de Vertex, con «any self-hosted open-weight model or personal LLM subscription/API key»;
  - sin obligación de pagar llamadas al juez LLM en desarrollo;
  - en Stage 2, Google aporta la clave del modelo patrocinado.
- **Discrepancia a confirmar:** `docs/rules.md` del kit dice que los `artifacts/` deben venir del `model_api` declarado. El texto más reciente de Kaggle lo flexibiliza explícitamente. El correo de seguimiento pide confirmación para nuestra configuración concreta.

## 3. Correo de seguimiento

- Hay un **borrador** en Gmail como respuesta al hilo del 18-12. **No se envió.** El texto está en `FOLLOWUP_EMAIL.md`.
- Pide 5 confirmaciones concretas:
  1. artifacts generados con gpt-oss-120b de un proveedor gratuito;
  2. juez local de pesos abiertos;
  3. `artifacts/` parcial;
  4. cómputo patrocinado;
  5. qué revisión del dataset usar.
- Del primer correo sigue sin haber respuesta (revisado hoy).

## 4. Dataset oficial

Fuente: API de Hugging Face, revisada el 2026-12-20.

- **Acceso:** `google/physical-engineerings-last-exam` es público con `gated: auto`, es decir, aprobación automática al llenar el formulario. Desde aquí, los archivos devuelven **401**: este equipo no tiene token de HF y la usuaria todavía no tiene acceso concedido aquí.
- **Términos del formulario:** nombre, afiliación y uso previsto, más 4 compromisos:
  - no entrenar ni destilar con los datos;
  - no exponer los datos a un modelo mientras se evalúa en PLE;
  - no redistribuirlos;
  - aceptar que el acceso queda registrado.
  Aceptarlos es una acción personal de la usuaria.
- **Revisiones:** el dataset cambió el **2026-12-11** (`cff3e54`), después del kit, que fija `tasks_revision: b3857a3`. El kit no tiene commits nuevos desde el 23-11. `eval/run.py` descarga la revisión más reciente.

## 5. Manifiesto, instalación y estructura

- `SUBMISSION_LAYOUT.md` describe la estructura requerida, la instalación y reproducción, la propuesta de `submission.yaml` (sin aplicar) y la lista de control de la Writeup.
- `candidate_manifest.json` es el manifiesto de ambos candidatos, calculado con `kit.artifacts.harness_tree` del kit oficial; `candidate_manifest.py` lo reproduce.

| Candidato | Commit | `harness_tree` | Archivos | Tamaño |
|---|---|---|---|---|
| v6-osiris | `2f2e8ec` | `99c7ec74…a363ed` | 258 | 5,0 MB |
| ple-readiness (V5) | `c41d1d9` | `e6a3ff71…2de5c7` | 185 | 4,4 MB |

- En ambos están todos los archivos obligatorios de la raíz.
- El escaneo de credenciales está limpio: no hay `.env` en el historial ni patrones de claves.

## 6. Requisitos obligatorios que todavía no cumplimos

| # | Requisito | Estado | Quién |
|---|---|---|---|
| 1 | Unirse a la competencia en Kaggle («Join Hackathon», aceptar las Rules) | No verificable desde aquí (el navegador del agente no tiene sesión) | Usuaria |
| 2 | Acceso al dataset en HF (formulario y términos) | Sin acceso desde este equipo | Usuaria |
| 3 | `artifacts/` de los dev tasks generado por `eval/run.py` | **No existe** | Requiere cómputo, tokens y juez |
| 4 | `kit artifacts` en verde | Imposible sin el punto 3 | — |
| 5 | `submission.yaml` final: el `model_api` coherente con el modelo de desarrollo; `HORUS_OSIRIS`/`HORUS_ANUBIS` si el candidato es OSIRIS | Pendiente de decidir; hoy declara gemini-4-argon y no activa OSIRIS | Usuaria, tras la comparación |
| 6 | Writeup: 5 criterios, portada, 3 figuras, comparación con 2 o más modelos en los 29 dev tasks, modelo y juez declarados | No iniciada (necesita los resultados de dev) | Equipo |
| 7 | Repositorio visible para la evaluación: la App `ple-submission` o público al cierre | Privado, sin la App | Usuaria |
| 8 | SHA final de 40 caracteres y nombre de entrada (`name`) | Pendiente | — |

Ya cumplido: archivos raíz, licencia Apache-2.0, `kit check --cancel-test` completo (misiones 009 y 011), tamaño y ausencia de secretos.

## 7. Plan para desbloquear la participación oficial (16 días)

| Cuándo | Acción | Presupuesto |
|---|---|---|
| 21–22 dic | **Usuaria:** unirse en Kaggle, pedir acceso al dataset en HF y enviar el borrador del correo. | 0 |
| 21–24 dic | La campaña OSIRIS frente a AMUN programada (12:00–14:40 UTC) da la primera comparación directa C1/S1. **Elegir candidato antes del 24-12.** | 0 (Groq gratis) |
| 22–23 dic | **Piloto de 1 dev task** con el candidato, en Linux con Docker: medir tokens y tiempo reales por tarea. Sin esta medida no se puede planificar el resto. | 0 |
| 23 dic | Decidir **dónde** se ejecuta. Opciones: un Codespace más grande dentro de las horas gratuitas mensuales; WSL2 con Docker en este equipo (necesita la aprobación de la usuaria; 15,8 GB de RAM; no cabe la tarea más grande). Decidir también **con qué modelo**: Groq gpt-oss-120b (200 k tokens/día, probablemente insuficiente) u otros niveles gratuitos con cuota mayor, cuyas cifras de terceros hay que verificar en las páginas oficiales antes de usarlos. | 0 |
| 24 dic – 2 ene | `eval/run.py` sobre todos los dev tasks que quepan, priorizando las tareas pequeñas. Cada tarea sin artifacts vale 0, pero el envío sigue siendo válido mientras al menos una tarea tenga artifacts utilizables. | 0 |
| 2–3 ene | Segundo modelo en un subconjunto, para el criterio Cross-Model. Figuras y Writeup. | 0 |
| 4 ene | Aplicar el `submission.yaml` final, pasar `kit check` y `kit artifacts`, hacer commit y push, instalar la App o publicar el repositorio. | 0 |
| 5 ene (antes de 23:59 UTC) | Enviar la Writeup con el SHA. | 0 |

**Riesgo principal:** los tokens y el cómputo por tarea. Están sin medir; el piloto del 22–23 dic lo resuelve.

## 8. Campañas programadas: no se superponen

| Tarea | Ventana (UTC) | Modelo | Fin |
|---|---|---|---|
| `horus-osiris-m013-daily` | Diaria desde las 12:03 (con aleatorización de hasta 200 s); ninguna ejecución arranca después de las 14:40; cada ejecución dura como máximo 20 min | gpt-oss-120b | ≈ 15:00, luego apaga el Codespace |
| `horus-amun-resume-2026-12-21` | Una vez, el 21-12 a las 15:20 (sondea hasta 5 h) | gpt-oss-20b | ≤ 20:20 aprox., luego apaga el Codespace |

- Las cuotas son independientes (modelos distintos) y quedan al menos 15 min de margen.
- La tarea OSIRIS no arranca si encuentra AMUN corriendo.
- **Riesgo residual:** si la app está cerrada a las 15:20 del 21-12 y se abre entre las 12:03 y las 14:40 de otro día, ambas tareas se disparan a la vez. AMUN no comprueba OSIRIS, y al terminar apagaría el Codespace. No modifiqué la tarea AMUN («no interfieras»). Mitigación: tener la app abierta el 21-12 a las 15:20.
- El Codespace está apagado («Shutdown»).

Fuentes: Kaggle Overview y Rules de `physical-engineerings-last-exam`; ple-bench.com y `/competition/guide`; `google-research/ple` `5cf736f` (`docs/rules.md`, `docs/artifacts.md`, `kit/README.md`, `eval/dev_set.yaml`); API de Hugging Face del dataset.
