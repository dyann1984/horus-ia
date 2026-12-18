# HORUS V3 — RA ACTIVATION — Informe

Fecha: 18-12-2026 · Rama: `feature/horus-phoenix-cloud` · Commit: `806694e` · Presupuesto: 0 USD · Gasto: 0

## 1. Recuperación del estado

| Comprobación | Resultado |
|---|---|
| Repositorio | Al día con `origin`; base `57368ae`; nada se eliminó |
| Suite local | **221/221**: las 217 anteriores más 4 nuevas |
| Codespace `horus-phoenix-979qx74jrwp6fx9j9` | Estaba `Shutdown` (apagado automático); se reactivó y funciona; contenedor `healthy` |
| Secretos de Codespaces | `HORUS_ADMIN_TOKEN` presente; **`GROQ_API_KEY` ausente** |

## 2. Activación de Groq

**Procedimiento seguro para la clave:** se abrió en el Terminal de ANURYX el comando `gh secret set GROQ_API_KEY --user --repos dyann1984/horus-ia`. Pide la clave con entrada oculta y la guarda cifrada en GitHub, limitada a este repositorio privado. La clave no pasa por el chat, ni por archivos, ni por el disco local. **Al cierre de este informe el secreto todavía no existe.**

Lo implementado y probado sin la clave:
- **Router preparado para errores reales:**
  - los 429 y 5xx del proveedor llegan al harness, que espera 5, 15, 30, 60 y 120 s y reintenta;
  - se respeta `Retry-After`;
  - si ningún proveedor está disponible, se reintenta más tarde;
  - si se agota el presupuesto (402), se entrega lo que ya existe sin reintentar.
- **Compatibilidad con Groq:** se eliminan del historial reenviado los campos que Groq rechaza (`reasoning_content`, bloques de razonamiento, metadatos de llamadas a herramientas). La salida se limita a 8.192 tokens, porque el nivel gratuito cuenta tokens por minuto.
- **Evaluación en vivo** (`phoenix/live.py`, tipo de trabajo `live_eval`), con los valores esperados fijados antes de llamar al modelo:
  1. el modelo `openai/gpt-oss-120b` aparece en `/models`;
  2. respuesta exacta (17 × 23 = 391);
  3. JSON estructurado (`response_format: json_object`);
  4. llamada a la herramienta `ptah_calc`, con PTAH y AEGIS ejecutados y respuesta final contrastada (45 kN·m y 8,4375 mm);
  5. el pipeline completo de HORUS (triage, ORACLE, plan, trabajo, AEGIS/OSIRIS y revisión) sobre tres tareas de ingeniería: viga, caída de tensión y costo de ciclo de vida. Se califica el `results.json` escrito, con una tolerancia de 0,5 %.
- **Aislamiento del sandbox:** los comandos del modelo corren sin las claves en su entorno, y los archivos quedan confinados al directorio de trabajo.
- **Panel:** muestra el resultado de cada trabajo en una línea y las trazas de inferencia (latencia, tokens y costo) del router del servicio.

## 3. Integración con los motores

El modelo se conecta a HORUS **sin tocar el núcleo**: `harness.set_client(RouterClient)`.
- PTAH (27 calculadoras) y AEGIS (6 compuertas) se exponen como la herramienta `ptah_calc`.
- ORACLE selecciona las calculadoras según el triage.
- MAAT queda como laboratorio de regresión.
- El harness es el mismo que usa el protocolo oficial (`serve.py`).

## 4. Kit oficial de PLE (en el Codespace, repositorio oficial en `5cf736f`)

| Etapa | Resultado |
|---|---|
| `kit validate` | **ok**: `horus-khepri`, `google-cloud/gemini-4-argon`, egress none |
| `kit check --no-smoke` | **FAIL en la etapa «model»**: exige `MODEL_PROXY_URL` y `MODEL_PROXY_KEY`, que en local solo da `kit/model_proxy` sobre Vertex de pago. No se falseó con un proxy simulado. |
| `kit build` | **PASS**: bundle de 115 MiB construido con la imagen oficial del builder en 47 s; imagen de servicio `plebench-serve:68e4e875786650d6` |
| `kit up` | Se detiene en la misma etapa «model» |

## 5. Alternativas para las 29 tareas oficiales

Sin cambios respecto a V2. Groq **no** es una ruta válida para `artifacts/`: las reglas exigen el modelo `google-cloud/<id>`. Sirve para pruebas internas de HORUS, no para puntuar en PLE. La única vía de 0 USD sigue siendo el acceso patrocinado por los organizadores, y el correo sigue sin enviarse.

## 6. Persistencia

- Datos del servicio (trabajos y auditoría) respaldados fuera del Codespace en `D:\HORUS_BACKUPS\phoenix_data_20261218T173812.tgz`.
- Volumen Docker `phoenix-data` y `--restart unless-stopped`. El historial de auditoría sobrevive a los reinicios (corregido en V2).
- Código subido al repositorio privado.

## 7. Pendiente para completar V3

1. Introducir la clave en la pestaña de Terminal «Groq secret».
2. Reiniciar el Codespace: los secretos nuevos solo se inyectan al arrancar.
3. Ejecutar `cs_live.sh`: redespliegue con `GROQ_API_KEY` y `HORUS_PROVIDERS=groq`, trabajo `live_eval`, respaldo y métricas del panel. Los resultados se añaden a `HORUS_V3_BENCHMARK.json`.
