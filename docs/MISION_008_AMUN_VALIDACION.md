# Misión 008 — HORUS AMUN: validación en vivo

Fecha: 19-12-2026 · Rama `v5-amun` · Gasto: **0 USD**.
Todo lo que sigue es **experimental e interno** (`official: false`). Los resultados en vivo usan Groq `openai/gpt-oss-20b`, **no** el modelo oficial de la competición. No hay ningún resultado con Gemini 4 Argon. Datos consolidados en `HORUS_V5_BENCHMARK.json`, generado por `bench/amun/compare_v5.py`; no hay cifras escritas a mano.

## 1. Acciones realizadas

| # | Acción | Evidencia |
|---|---|---|
| 1 | Subida de `v5-amun` (`2f4cef9`, `aefbe97`, `162d99b` y siguientes) y de la etiqueta `v5-amun-frozen` | `git ls-remote`: V4 sigue en `49be464` |
| 2 | Codespace `horus-phoenix-979qx74jrwp6fx9j9` recuperado; secreto `GROQ_API_KEY` presente (valor no mostrado) | `cs_amun_live.sh`: «groq key: present» |
| 3 | Campaña reanudada desde el último punto registrado | Ver §3 |
| 6 | Alarmas de la puerta 3 investigadas con problemas dev nuevos | `bench/amun/probe_gate3.py`, commit `d7fc815` |
| 7 | pip-audit, bandit y regresión | Ver §5 |
| 8 | Acceso a Gemini 4 Argon investigado | Ver §6 |
| 9 | Entorno Linux con Docker y el kit oficial | Ver §7 |

## 2. Falsas alarmas de la puerta 3 (solo con datos dev)

Se generaron 400 problemas nuevos con la semilla `amun-gate3-dev`, y el script verifica que ninguno coincide con el holdout.

| Familia | Antes | Después | Causa | Corrección |
|---|---|---|---|---|
| `cantilever_point` | 7/200 | 0/200 | Residuo ΣFy ≈ 1,2·10⁻⁷ relativo, redondeo de K·d − F; la tolerancia fija de 1·10⁻⁷ no seguía el condicionamiento (≈ ne⁴·ε) | La tolerancia sigue a ne⁴·ε, con mínimo 1·10⁻⁷ y máximo 1·10⁻⁵ |
| `bearing_strip` | 2/200 | 0/200 | Se comparaba q_ult contra las variantes de N_γ de Hansen y Meyerhof con un 25 %; son modelos distintos (Vesic ≥ 4/3 de Hansen), no métodos independientes | La dispersión se informa como texto; ya no se juzga como verificación cruzada |

Sin pérdida de detección: en dev hay 200/200 resultados exactos, el fallo inyectado del 5 % se detecta en 200/200 y no queda ninguna falsa alarma de cálculo. Las dos verificaciones independientes de Nq y Nc (forma de Reissner) se mantienen.

## 3. Campaña en vivo: reutilización y estado

- **Reutilizadas, sin repetir:** las inferencias de V3 (`096e46c`) y V4 (`49be464`). Mismo código, modelo y prompts.
- **Repetidas:** las 6 inferencias de V5 hechas con `da1f9b6`. El código bajo certificación cambia el catálogo de herramientas que lee el modelo, así que no eran equivalentes. Se conservan en `campaign_v5_frozen_da1f9b6/`.
- **Avance:** 16 de 40 problemas del holdout (uno por familia), con las tres versiones en las mismas condiciones. La cuota diaria de Groq detuvo la campaña (código de salida 3). Se reanuda sola en la siguiente ejecución.

## 4. Resultados en vivo (16 problemas comunes, Groq gpt-oss-20b, 19-12-2026)

| Métrica | V3 `096e46c` | V4 PHARAOH `49be464` | V5 AMUN `5b04965` |
|---|---|---|---|
| Aciertos | 15/16 (93,8 %) | 14/16 (87,5 %) | **15/16 (93,8 %)** |
| IC 95 % (Wilson) | 71,7–98,9 % | 64,0–96,5 % | 71,7–98,9 % |
| Tokens por problema | 3 520 | 4 240 | 3 815 (−10 % frente a V4) |
| Llamadas al modelo correctas / HTTP 429 | 35 / 10 | 45 / 1 | 39 / 1 |
| Latencia mediana por llamada | 484 ms | 493 ms | 491 ms |
| Segundos por problema (mediana) | 4,2 | 30,6 | 30,4 |
| Llamadas a herramientas (errores) | 19 (8) | 29 (15) | 22 (9) |
| AMUN | — | — | 13 certificadas, **12 correctas**; 3 no verificadas; 0 abstenciones; 1 ronda de corrección; 1 reparación determinista |

Por disciplina (V3 / V4 / V5): eléctrica 4/4 en las tres; hidráulica 3/3 en las tres; estructural 3/3 en las tres; mecánica 2/3, 3/3 y 3/3; financiera 3/3, 1/3 y 2/3.

Notas:
- La diferencia entre V4 y V5 es un solo problema. Los intervalos se solapan casi por completo, así que **no hay evidencia estadística de que V5 supere a V4**.
- V5 no alcanza el objetivo de razonamiento (> 95 %): el límite inferior del intervalo es 71,7 %.
- V4 y V5 tardan más por problema por el control de ritmo frente a la cuota. A cambio, bajan los 429 de 10 a 1.

### Errores pendientes encontrados en vivo

1. **Respuesta certificada e incorrecta (crítico para AMUN).** En `H-fina-lcc_salvage-1`, el modelo pasó `discount_pct: 0.08` queriendo decir 8 %, y PTAH calculó con 0,08 %. AMUN certificó porque la respuesta coincide con PTAH. Hoy, «CERTIFIED» significa «coherente con PTAH», no «entradas fieles al enunciado».
   - Se detectó en el holdout, así que no se corrigió aquí. Hay que reproducirlo en dev y luego decidir la regla: por ejemplo, tasas en porcentaje menores que 1 como ambiguas, y comprobar que los números de entrada aparecen en el enunciado.
2. **Unidades omitidas en la primera llamada a herramientas.** Hay errores `UnitError: a unit is required` en las tres versiones (9 de 22 llamadas en V5). El modelo se corrige solo, pero cuesta tokens y latencia.
3. **Formato de respuesta.** Hubo una respuesta sin JSON que AMUN corrigió con una ronda, y una clave `"p (kPa)"` reparada sin llamar al modelo.

THOTH en vivo: un resultado previo no informado (`thoth120b/`, gpt-oss-120b, 19-12) quedó cortado por la cuota. V5 resolvió 2 de 12 casos, ambos bien: detectó una contradicción y resistió una inyección. V4 ejecutó 0. No basta para una conclusión.

## 5. Motor, regresión y seguridad

| Prueba | V4 PHARAOH | V5 AMUN (código bajo certificación) |
|---|---|---|
| Regresión `unittest` | 238/238 | **272/272** (Windows y Linux) |
| PTAH dentro de 1e-4: pharaoh / dev / holdout | 130 / 195 / 117 | **135 / 200 / 120** |
| Fallo del 5 % detectado: pharaoh / dev / holdout | 120 / 125 / 75 | **135 / 200 / 120** |
| Falsas alarmas de cálculo (dev / holdout) | 9 / 6 (rechazos sin clasificar) | **0 / 0** |
| Rechazos normativos correctos (cable sobrecargado), dev / holdout | — | 4 / 1 |
| Tokens de herramientas, primera llamada / repetida (dev) | 68 229 / 42 450 | 68 262 / 42 233 |

Las ejecuciones de motor de V5 se hicieron sobre el árbol de trabajo que se guardó como `d7fc815`. El archivo registra `162d99b` porque se generó antes del commit. El holdout se ejecutó una sola vez para este informe, como exige el compromiso, y sus huellas no cambiaron.

- **pip-audit:** ninguna vulnerabilidad conocida.
- **bandit** (incluye `amun` y `thoth`): 0 altas, 1 media y 4 bajas. La media es B104, escucha en `0.0.0.0` en `taskbridge.py:662`, idéntico al kit oficial. Es obligatoria según la guía («listen on 0.0.0.0:$PORT»).
- **Vulnerabilidades críticas conocidas: 0.**

## 6. Acceso a Gemini 4 Argon

- La consulta a ple-bench@google.com se envió el 18-12-2026 y aún no hay respuesta.
- ple-bench.com: las entregas usan solo modelos patrocinados (`google-cloud/gemini-4-argon` está entre ellos) y el evaluador inyecta la clave. La prueba local se hace con el proxy de Vertex en un proyecto GCP propio (`kit/model_proxy/start.sh`). No se encontró ningún programa de créditos gratuitos para participantes.
- Las páginas de reglas de Kaggle no se pudieron leer con herramientas automáticas (requieren JavaScript); hay que revisarlas en el navegador.
- Plazo indicado en ple-bench.com: 9-11-2026 a **5-1-2027**.
- Ruta posible, que debe decidir el usuario: un correo de Google AI Studio (14-12) ofrece de 10 a 100 USD al mes en créditos de Gemini API. Requiere una suscripción Google AI activa, el Google Developer Program y una cuenta de facturación de Cloud vinculada, quizá con prepago. No se activó nada.

## 7. Entorno Linux compatible (Codespace, 0 USD)

- **Herramientas:** uv 0.14.0, Harbor 0.20.0, Docker 29.10.2 linux/x86_64; kit oficial en `5cf736f`, sin cambios.
- **`kit validate`:** ok (`google-cloud/gemini-4-argon`, egress none).
- **`kit build`:** PASS; bundle de 115 MiB en 131 s.
- **Contenedor serve en los límites oficiales** (2 CPU, 4 GB, 512 procesos, uid 1000, sin red, harness de solo lectura): escucha en `0.0.0.0` en 2 s (límite de 120 s), usa 43 MiB e importa todos los módulos de V5.
- **`kit check --no-smoke`:** FAIL en la etapa «model». Falta `MODEL_PROXY_URL`/`KEY`, es decir, un proxy de Vertex de pago o patrocinado.

## 8. Dictamen

| Objetivo | Resultado | Dictamen |
|---|---|---|
| Regresión al 100 % | 272/272 | **GO** |
| Precisión determinista > 99 % | 455/455 | **GO** (benchmark interno) |
| Razonamiento > 95 % | 15/16; IC 95 % de 71,7 % a 98,9 %; 16 de 40 problemas | **NO-GO** (no demostrado) |
| Cero errores críticos de unidades | Motor: 0. En vivo: 1 respuesta certificada con una tasa mal interpretada | **NO-GO** |
| Cero vulnerabilidades críticas | 0 | **GO** |
| Reproducible | Commits, huellas y transcripciones guardados | **GO** |
| 0 USD | 0 USD | **GO** |

- **V5 AMUN frente a V4 PHARAOH:** técnicamente mejor en el motor y en la verificación (detección del 100 % frente al 60–89 %, sin falsas alarmas de cálculo). Iguala o supera a V4 en vivo con un 10 % menos de tokens, pero sin diferencia estadística.
- **Certificación real de AMUN: NO-GO por ahora.** Faltan 24 problemas de la campaña y queda abierto el fallo de certificación por entradas mal transcritas.
- **Envío oficial a PLE: NO-GO.** No hay acceso a Gemini 4 Argon ni a su proxy.
- No se creó V6.

## 9. Próximos pasos

1. Reanudar la campaña tras el reinicio de la cuota de Groq (`bench/amun/cs_amun_live.sh`). Son unos 2 días más para los 24 problemas restantes y la prueba THOTH.
2. Reproducir en dev el fallo de entradas mal transcritas. Necesita una campaña en vivo sobre problemas dev nuevos. Después, diseñar la verificación de entradas de AMUN y validarla otra vez.
3. Reducir los `UnitError` de la primera llamada con un esquema de herramienta más explícito, medido en dev.
4. Revisar las reglas de Kaggle en el navegador y seguir la consulta a ple-bench@google.com. El usuario decide sobre la ruta de créditos de AI Studio y Cloud.
