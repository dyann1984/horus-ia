# HORUS V3 — RA ACTIVATION — Informe

Fecha: 18-12-2026 · Rama: `feature/horus-phoenix-cloud` · Commit: `bb28a3a` (código) · Gasto real: **0 USD**

## 1. Recuperación del estado

| Comprobación | Resultado |
|---|---|
| Repositorio | Al día con `origin`; base `57368ae`; nada se eliminó |
| Suite local | **222/222**: las 217 anteriores más 5 nuevas |
| Codespace `horus-phoenix-979qx74jrwp6fx9j9` | Estaba `Shutdown` (apagado automático); se reactivó y funciona; contenedor `healthy` |
| Secretos de Codespaces | `HORUS_ADMIN_TOKEN` y **`GROQ_API_KEY`** (este último guardado por ANURYX a las 23:42 UTC; ámbito: solo `dyann1984/horus-ia`). Su existencia se verificó por nombre y longitud, sin mostrar el valor |

## 2. Activación de Groq

**Procedimiento seguro para la clave:** se abrió en el Terminal de ANURYX el comando `gh secret set GROQ_API_KEY --user --repos dyann1984/horus-ia`. Pide la clave con entrada oculta y la guarda cifrada en GitHub, limitada a este repositorio privado. La clave no pasa por el chat, ni por archivos, ni por el disco local. ANURYX lo guardó; después se reinició el Codespace, porque los secretos se inyectan al arrancar.

Lo implementado:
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

## 7. Inferencia real (Codespace → Groq, `openai/gpt-oss-120b`)

Las dos ejecuciones corrieron como trabajos `live_eval` del servicio, dentro del contenedor del Codespace. Son visibles en el panel y quedan en la auditoría.

| Paso | Ejecución 1 (`a18fc7f1…`, código `0e44edf`) | Ejecución 2 (`8f272908…`, código `bb28a3a`) |
|---|---|---|
| Disponibilidad del modelo | PASS | PASS |
| Respuesta exacta (391) | PASS, 0,92 s | PASS, 0,34 s |
| JSON estructurado | PASS | PASS |
| Llamada a herramienta `ptah_calc` | FAIL (error de calificación, ver abajo) | PASS: `beam`; respuesta final 45 kN·m y 8,44 mm |
| HORUS completo: viga | PASS: 45 / 8,4375 | PASS: 45,0000000254 / 8,43750000206 |
| HORUS completo: caída de tensión | FAIL: Groq rechazó una llamada a herramienta mal formada (`tool_use_failed`) y la tarea terminó | PASS: 6,32 V / 1,58 % (referencia 6,31852 V / 1,57963 %, dentro de 0,5 %) |
| HORUS completo: costo de ciclo de vida | PASS: 92.699,10 | PASS: 92.699,10 |
| **Total** | **5/7** | **7/7** |
| Llamadas (ok / 429 / corte) | 51 (31 / 17 / 3) | 71 (45 / 26 / —) |
| Tokens entrada / salida | 44.428 / 8.434 | 101.500 / 13.179 |
| Latencia por llamada (mediana / p95) | 703 / 1.526 ms | 763 / 1.999 ms |
| Costo | 0 USD | 0 USD |

**Correcciones entre ejecuciones** (commit `bb28a3a`, con una prueba nueva):
1. `gpt-oss` a veces emite una llamada a herramienta con JSON inválido, y Groq la rechaza con 400 `tool_use_failed`. El router ahora la trata como un fallo de generación reintentable, y el harness vuelve a muestrear.
2. La batería marcaba FAIL cuando el modelo corregía su propio error de herramienta. Ahora cuenta las llamadas a PTAH exitosas y registra el resultado de cada llamada.
3. Los identificadores de la organización de Groq se ocultan en las trazas de error.

**Observaciones:**
- Los límites del nivel gratuito (429) causan la mayor parte del tiempo total: unos 14 minutos para la batería. HORUS los absorbe con esperas y reintentos, sin perder ninguna tarea.
- AEGIS devuelve `UNKNOWN` en las tres tareas, por diseño: GATE 1 señala entradas sin fuente citada, y estas tareas son texto sin referencias normativas.
- En el paso de la caída de tensión el modelo redondeó a 2 decimales. El resultado está dentro de la tolerancia, aunque PTAH entregó el valor completo.
- Son 2 ejecuciones y 3 tareas. Es evidencia de funcionamiento, no una estimación estadística de precisión.

## 8. Panel

El panel se verificó desde el navegador mediante un túnel autenticado (`gh codespace ports forward`):
- Groq aparece **activo · gratis**, con 71 de 1.000 solicitudes diarias.
- Inferencia: 71 llamadas, mediana de 762,7 ms, 114.679 tokens y $0,0000 gastados.
- Trabajos recientes: «7/7 live checks» y «5/7 live checks, openai/gpt-oss-120b».
- La auditoría muestra los envíos de trabajos y los reinicios del servicio.

## 9. Respaldos fuera del Codespace

- `D:\HORUS_BACKUPS\phoenix_data_20261218T182913.tgz`: trabajos, auditoría y trazas de inferencia, sin contenido de prompts.
- `D:\HORUS_BACKUPS\v3_live_run1.json` y `v3_live_run2.json`.
- El código y `HORUS_V3_BENCHMARK.json` están en el repositorio privado.