# Misión 007 — Auditoría de V04 PHARAOH y corrección de AMUN

Fecha: 19-12-2026 · Rama `v5-amun` · Presupuesto gastado: **0 USD** (sin llamadas a modelos en esta misión).
Es una verificación interna. **No es un resultado oficial de PLE ni una certificación profesional de ingeniería.**

## 1. Estado real recuperado

La orden pedía continuar V04 PHARAOH. El repositorio muestra que PHARAOH ya estaba terminada y que el trabajo había avanzado:

| Versión | Rama / etiqueta | Commit | Estado |
|---|---|---|---|
| V3 RA | `v3-certified` | `096e46c` | Intacta |
| V4 PHARAOH | `v4-pharaoh`, `v4-certified` | `49be464` | Intacta; dictamen técnico GO del 18-12 (`HORUS_V4_CERTIFICATION.md`) |
| V5 AMUN | `v5-amun` | `da1f9b6` → `aefbe97` | En curso: código congelado para el holdout; campaña en vivo detenida por la cuota de Groq |

Pendiente al empezar: resultados de AMUN sin guardar en git (motor V3/V4/V5, MAAT y una campaña en vivo parcial). Se guardaron sin cambios en `2f4cef9`, y el código congelado quedó etiquetado como `v5-amun-frozen` (`da1f9b6`).

No se creó una rama «V05 RA»: V5 ya existe como `v5-amun`, y el nombre RA ya corresponde a V3.

## 2. Estado de cada módulo

| Módulo | Implementación | Evidencia en esta auditoría |
|---|---|---|
| HORUS (coordinación) | `harness.py`, `horus_core.py`, `horus_router.py` | Pruebas de protocolo, harness y e2e en verde |
| PTAH (cálculo determinista) | `ptah/` (27 calculadoras) | 455/455 problemas dentro de 1e-4 frente a referencias independientes |
| AEGIS (verificación) | `ptah/aegis.py`, 6 puertas | Fallo inyectado del 5 % detectado en 455/455; afirmaciones correctas aceptadas en 455/455 |
| ORACLE (contexto y tokens) | `ptah/oracle.py` | −38 % de tokens en llamadas repetidas (68 159 → 42 233 en dev) |
| THOTH (conocimiento) | `thoth/` | Solo pruebas unitarias y adversariales; **sin prueba en vivo con documentos reales** |
| AMUN (autocorrección) | `amun/` | Pruebas unitarias en verde; corrección de certificación en esta misión |

## 3. Pruebas

| Prueba | V3 | V4 | V5 congelada | V5 + corrección |
|---|---|---|---|---|
| Regresión (`unittest`) | 222/222 (informe V4) | **238/238** (re-ejecutada hoy) | 268/268 | **270/270** |
| PTAH dentro de 1e-4: pharaoh / dev / holdout | 130 / 195 / 117 | 130 / 195 / 117 | 135 / 200 / 120 | **135 / 200 / 120** |
| Fallo del 5 % detectado por AEGIS (dev) | 0/200 | 125/200 | 200/200 | **200/200** |
| AEGIS rechaza un resultado correcto (dev) | 9 | 9 | 9 | **4, todos por la puerta 4 (diseño)** |
| De ellos, falsas alarmas de cálculo (dev) | — | — | 9 | **0** |
| Holdout: rechazos de resultados correctos | 6 | 6 | 6 | 3 (2 de cálculo, 1 normativo) |

Las referencias son expresiones cerradas calculadas en `bench/pharaoh/problems.py`, no por PTAH. Las huellas SHA-256 de dev y holdout coinciden con `bench/amun/HOLDOUT_COMMITMENT.md`.

### En vivo (Groq `gpt-oss-20b`, 0 USD; solo problemas del holdout)

| Versión | Resueltos | Llamadas | Tokens por problema | HTTP 429 |
|---|---|---|---|---|
| V3 | 3/4 | 11 | 4 230 | 4 |
| V4 | 6/8 | 21 | 3 859 (primer bloque) | 0 |
| V5 | 5/6 (2 sin ejecutar por la cuota) | 19 | 3 200 (primer bloque) | 2 |

La muestra es demasiado pequeña para afirmar una precisión de razonamiento. La diferencia por disciplina se debe a un solo problema (`H-fina-lcc_level-1`: acierta V3 y fallan V4 y V5) y no es concluyente.

## 4. Problemas detectados y corregidos

Se encontraron en el conjunto **dev**: 9 resultados numéricamente exactos que AEGIS rechazaba, y que AMUN, por tanto, nunca certificaba.

1. **`resultant_forces` (5 casos, puerta 3).** La calculadora `equilibrium` exigía ΣF = 0 aunque la pregunta pidiera la resultante. Nuevo modo opcional `mode: "resultant"`, que suma sin exigir equilibrio. El modo por defecto (`check`) no cambia.
2. **`cable_derating` (4 casos, puerta 4).** El cable está sobrecargado (utilización > 1), así que el FAIL normativo es el veredicto correcto sobre el diseño, no un error del valor calculado. AMUN ahora solo bloquea la certificación si falla una puerta que juzga el cálculo (1, 2, 3, 5 o 6). El veredicto global se sigue informando.

Archivos modificados: `ptah/atlas.py`, `ptah/__init__.py`, `amun/selfcheck.py`, `bench/pharaoh/problems.py` (solo argumentos de PTAH, que no forman parte de la huella), `bench/pharaoh/run.py` (métrica separada), dos pruebas nuevas y `bench/experimental/amun/engine_*_v5_1.json`. Commit: `aefbe97`.

**Abierto (no corregido a propósito):** en el holdout siguen 2 falsas alarmas de la puerta 3 (`H-stru-cantilever_point-1`, `H-stru-bearing_strip-1`), que ya existían en V5 congelada. Corregirlas mirando el holdout lo contaminaría: hay que reproducirlas primero con nuevos casos de dev.

## 5. Objetivos internos de certificación

| Objetivo | Resultado | Dictamen |
|---|---|---|
| 100 % de regresión | 270/270 (V5), 238/238 (V4) | **Cumplido** |
| Precisión determinista > 99 % | 455/455 en el benchmark interno | **Cumplido** (benchmark interno, no PLE) |
| Precisión de razonamiento > 95 % | 5/6 en vivo para V5; la muestra no basta | **No medido** |
| Cero errores críticos de unidades | 0 en el motor (comprobación dimensional de AEGIS); en vivo, muestra insuficiente | **Cumplido solo en el motor** |
| Cero vulnerabilidades críticas conocidas | `bandit` y `pip-audit` no se re-ejecutaron hoy (no están instalados localmente); el último CI pasó | **Pendiente de re-verificar** |
| Ejecución reproducible | Motor determinista, huellas verificadas, commit registrado en cada resultado | **Cumplido** |
| 0 USD | 0 USD | **Cumplido** |

## 6. Compatibilidad con la competición

- El kit oficial (`D:\PLE-OFICIAL\ple`) no tiene cambios desde `5cf736f` (23-11-2026). Comprobado con `git fetch` el 19-12.
- `submission.yaml` declara `google-cloud/gemini-4-argon`. Ese modelo pasa por Vertex, que es de pago o requiere patrocinio. Vertex sigue desactivado y no hay credenciales en esta máquina.
- El evaluador oficial necesita Linux y un daemon de Docker. Aquí Docker está detenido, WSL solo tiene `docker-desktop` y no hay ninguna distribución Ubuntu.
- `kit check --no-smoke` falla en la etapa «model» (sin cambios desde V3).
- La consulta a los organizadores (`docs/CONSULTA_ORGANIZADORES_EN.md`) sigue sin enviarse.

## 7. Dictamen

- **V4 PHARAOH: GO técnico (confirmado).** 238/238 pruebas hoy; rama y etiquetas sin cambios.
- **V5 AMUN con la corrección: GO técnico interno** para el motor y la verificación. NO-GO para afirmar la precisión de razonamiento hasta completar la campaña en vivo.
- **Envío oficial a PLE: NO-GO.** Falta el acceso a un modelo `google-cloud` y al juez, y un entorno Linux con Docker.

## 8. Próximos pasos

1. Reanudar la campaña en vivo de AMUN en el Codespace (`bench/amun/cs_amun_live.sh`) con la cuota diaria de Groq, incluido el código `aefbe97`.
2. Reproducir en dev las 2 alarmas de la puerta 3 (voladizo con carga puntual, zapata corrida) con nuevas semillas y corregir solo a partir de esas reproducciones.
3. Prueba de THOTH con documentos técnicos reales.
4. Re-ejecutar `bandit` y `pip-audit` (CI) sobre `v5-amun`.
5. Enviar la consulta a los organizadores y decidir el acceso a Vertex patrocinado. Ambas decisiones son del usuario.
