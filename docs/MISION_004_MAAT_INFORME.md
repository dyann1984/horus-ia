# MISIÓN 004: HORUS V03 MAAT — Informe técnico

Fecha: 18-12-2026 · Alcance: `D:\HORUS IA` · Coste: **0**. No hubo llamadas a modelos ni cambios en el sistema operativo, y no se instalaron WSL2 ni Docker. La red solo se usó para consultar documentación pública.
Todo lo que sigue se midió en esta máquina (Windows 11, Python 3.13). Ningún verificador está certificado profesionalmente. No hay ninguna medición comparable con otros participantes.

## 0. Evidencia reproducible

| Qué | Dónde | Cómo reproducir |
|---|---|---|
| Motor congelado antes de la validación | commit `8fe3a2c` | `git show 8fe3a2c --stat` |
| Conjunto de validación de MAAT, versionado **antes** de su única corrida | `bench/maat_val.json` (en `8fe3a2c`) | — |
| Resultados del laboratorio, con SHA-256 de los archivos de casos | `bench/results/maat_20261218T190045.json` (local; `bench/results/` está excluido de git, y el resumen queda versionado en `registro.jsonl`) | `python bench/maat_lab.py` |
| Registro de cada corrida (incluida una de depuración sin validación) | `experiments/registro.jsonl` | — |
| Fuzzer con semillas fijas | `bench/ptah_fuzz.py` | `python bench/ptah_fuzz.py --seed 7` |
| Pruebas | `tests/` (186) | `python -m unittest discover -s tests` |

Repetir `maat_lab.py` vuelve a ejecutar el conjunto de validación, que a partir de ahora solo sirve como conjunto de regresión.

## 1. Las dos vulnerabilidades de PTAH (EXP-003-A2): corregidas

| Fallo inyectado | PTAH | MAAT | Segundo método independiente |
|---|---|---|---|
| N_q × 1,2 (compartido por todos los métodos de N_γ) | no detectado | **detectado** | Forma de Reissner: N_q = (1+sen φ)/(1−sen φ)·e^{π tan φ}, y N_c = (N_q−1)·cos φ/sen φ, con límite 2+π en φ = 0. El código es distinto del principal. |
| Inercia de sección × 1,1 | no detectado | **detectado** | Integración del perfil de ancho b(y). En rectángulos: Gauss de 2 puntos por tramo, exacto para b constante. En círculos: Simpson compuesto en y = R sen t. Comprueba A, centroide, I y **Z plástico**. |

La batería ampliada de fallos detecta **12/12**, también fallos pequeños: N_q × 1,01, N_c × 0,99, I × 1,001, centroide × 1,01, área × 0,995 y Z × 1,05. Sin las verificaciones cruzadas solo se detectan 2/12. La primera corrida de la batería no detectó Z × 1,05; añadí la integración de Z y después sí lo detectó. Ninguno de los nuevos segundos métodos da falsas alarmas: las pruebas recorren φ de 0 a 50° y las cinco formas de sección.

## 2. AEGIS endurecido

| Debilidad encontrada | Antes | Ahora |
|---|---|---|
| **Falsa alarma (EXP-004-F1).** Un voladizo con momento puro daba GATE 3 = FAIL (ruido de 9,5·10⁻⁶ N en la reacción). Ya ocurría en la línea base de PTAH (caso `v04`); el informe de PTAH no lo detectó porque solo comprobaba valores. | El umbral de ruido escalaba solo con la carga vertical neta (0 aquí) y se aplicaba como 10⁻¹² relativo | El umbral escala con Σ\|cargas\| y Σ\|momentos\|/L; el suelo de ruido se usa con su significado correcto. Cuatro pruebas cubren momentos puros y cargas opuestas. |
| `claim_tol` hasta 0,5: un valor declarado con un 40 % de error podía dar PASS | 0,5 | Máximo **0,05**; si no es un número, error |
| Fuentes de relleno (`" "`, `n/a`, `TBD`, `assumed`, `12`…) contaban como fuente | GATE 1/4 = PASS | Se tratan como "not stated": GATE 1 UNKNOWN; un límite con esa fuente da como máximo UNKNOWN |
| Valores declarados NaN/Inf | FAIL implícito | FAIL explícito con el motivo |
| Salidas no finitas | No se revisaban | GATE 2 = FAIL, con la ruta de cada valor |
| CSV con `1e999` (se lee como infinito) | Pasaba | GATE 6 = FAIL |
| Entradas crudas con NaN eco en el resultado | JSON inválido, `allow_nan=False` fallaba | El eco es siempre JSON finito |

## 3. Pruebas adversariales (fuzzer)

- **Método:** se parte de los 26 calculadores, con semillas de desarrollo y de pruebas unitarias (nunca de validación). En cada entrada se inyectan 36 valores hostiles: NaN e Inf, unidades erróneas, tipos erróneos, contenedores vacíos o enormes, `1 m/0`, `1e-320 m`, cadenas de 5.000 caracteres, etc. Además se aplican mutaciones anidadas al azar.
- **Resultado inicial (antes de corregir):** 5.117 llamadas, **107 defectos**:
  - `ZeroDivisionError` en el analizador de unidades (`m/0`);
  - divisiones por cero con magnitudes subnormales;
  - `TypeError` en las coordenadas de armaduras;
  - JSON no finito en `apu_matrix`.

  Además, 9 calculadores no tenían semilla; se les añadió.
- **Correcciones:**
  - división por cero y factor cero en las unidades son errores de entrada;
  - las magnitudes deben estar en 10⁻¹⁵⁰–10¹⁵⁰ SI, o ser 0;
  - las coordenadas y cargas de armaduras deben ser números;
  - el eco de entradas se sanea.
- **Resultado final:** 5 semillas, 34.945 llamadas, **0 defectos**, los 26 calculadores cubiertos.
  - Cada llamada termina en un resultado finito o en un error de entrada con mensaje.
  - La llamada más lenta tardó unos 40 ms.

## 4. ORACLE optimizado

| Ablación | PTAH | MAAT |
|---|---|---|
| Clave de caché (40 llamadas: 10 secciones escritas de 4 formas: mm, m, cm, `mm` sin espacio) | 0 aciertos, 57,7 ms | **30 aciertos, 29,3 ms**; los mismos 10 resultados distintos |
| Política de caché (más de 256 entradas; una entrada frecuente que aparece tarde) | se llena y se detiene: 0/19 aciertos | **LRU: 18/19 aciertos** |
| Entradas con distinta fuente | — | No se fusionan, porque la fuente afecta al GATE 1 |
| Eco de entradas en un acierto con otra escritura | — | Cada llamada ve su propio texto (trazabilidad) |

Coste de los segundos métodos (mediana de 200 llamadas):

| Caso | Sin segundo método | Con segundo método |
|---|---|---|
| Sección en I | ≈ 1,1 ms | ≈ 1,2 ms |
| Anillo | 0,5 ms | 3,2 ms |
| Capacidad portante | 0,67 ms | 0,67 ms |

Todo queda muy por debajo del presupuesto de 6 h por tarea.

## 5. Validación independiente y regresiones

| Conjunto | Resultado |
|---|---|
| **Validación de MAAT (nueva, 18 casos analíticos), corrida única** | **18/18**, error relativo máximo 3,3·10⁻⁸ |
| Unidades incompatibles de MAAT | 5/5 rechazadas |
| Extremos de MAAT (anillo con D/t = 1.000, φ ≈ 0, geometrías imposibles) | 4/4 |
| Desarrollo PTAH (regresión) | 21/21 (PTAH 21) |
| Validación PTAH (ahora regresión) | 21/21 (PTAH 21) |
| Extremos y unidades PTAH | 12/12 y 11/11 |
| Relaciones metamórficas | 9/9 (PTAH 9) |
| Mutación de valores declarados | detección 1,0; falsas alarmas 0,0 (iguales que PTAH) |
| Comprobaciones físicas en todos los casos | todas PASS (en PTAH, `v04` daba FAIL) |
| Indicadores de regresión frente a PTAH | **ninguno** |
| Harness frente a KHEPRI-1 (`run_bench.py`, 30 tareas simuladas) | sin indicadores; router 14/16 y APU 2/2, sin cambios; mediana 21,5 ms; pico 61,7 MB |
| Auditoría estática de Python 3.12 | 41 archivos, `ok: true` |
| Suite de pruebas | **186/186** (165 anteriores y 21 nuevas en `tests/test_maat.py`) |

La validación de MAAT se escribió completa y se versionó antes de ejecutarla. Las expresiones esperadas son fórmulas cerradas que no usan código de PTAH. Aun así, la escribió el mismo autor en la misma sesión, así que no equivale a una revisión externa.

## 6. Infraestructura gratuita para la evaluación oficial

**Qué exige el evaluador oficial** (repositorio oficial):
- Docker y Harbor 0.20.0.
- 6 CPU y 16,25 GB por tarea para el conjunto de desarrollo completo.
- Unos 10 GB de imágenes base, más las imágenes de mundo de las 12 tareas de rúbrica (unos 17 GB cada una).
- Hasta 6 h por tarea.
- Acceso al conjunto de datos de Hugging Face, que exige aceptar sus condiciones.
- Un juez (por defecto Claude Opus 5.5).

El `artifacts/` de la entrega lo debe generar el propio participante con `eval/run.py`, usando un modelo `google-cloud/<id>`. Según `docs/models.md`, el proxy local de esos modelos va contra Vertex AI y se factura al proyecto de Google Cloud del participante.

| Opción | ¿Sirve para la evaluación oficial? | Motivo |
|---|---|---|
| **Kaggle Notebooks** | **No** | No encontré documentación oficial que permita un daemon Docker dentro del notebook, y hay informes de la comunidad de que no está disponible. Sin Docker no se pueden ejecutar Harbor ni el kit. Los recursos citados por terceros (unos 4 CPU, 16 GB y 20 GB de disco persistente) quedan además por debajo de lo que piden las tareas. |
| **Google Colab (gratuito)** | **No** | El runtime alojado no ofrece Docker; los informes hablan de alternativas sin daemon (udocker, Apptainer) que Harbor no usa. El "runtime local" de Colab se ejecuta en la propia máquina, así que no aporta capacidad. |
| **Cloud Shell** | **No** | VM pequeña y efímera; 50 h por semana; sesiones de 12 h como máximo; Docker no persiste. No caben ni una tarea de 6 CPU y 16 GB ni las imágenes de 17 GB. |
| **GCP Always Free (e2-micro)** | **No** | 1 VM e2-micro (fracción de vCPU, 1 GB) y 30 GB de disco. |
| **Prueba gratuita de GCP (300 USD, 90 días)** | **Posible solo para cómputo, con riesgo** | Podría pagar una VM con Docker. Pero fuentes de terceros, no confirmadas en los términos oficiales, indican que desde el 16-11-2026 el crédito ya no cubre los servicios de la plataforma Gemini/Vertex AI ni los modelos de socios como Claude. Además mencionan un límite de 8 núcleos simultáneos. Exige registrar una tarjeta y la cuenta puede generar cargos al pasar a pago. **Queda fuera de lo autorizado** ("no generar cargos") sin una decisión expresa. |
| **Gemini API, nivel gratuito (AI Studio)** | Solo para pruebas locales | Un modelo propio (`gemini/<model>`) solo vale para ejecuciones locales (`docs/models.md`) y no para el `artifacts/` de una entrega. Los límites son bajos y dependen del modelo. |
| **Máquina propia con WSL2 y Docker** | Técnicamente sí | Está excluida por el mandato actual: no instalar WSL2 ni Docker. |

Según la información pública (ple-bench.com y la ficha de Kaggle citada por buscadores), **durante el desarrollo local no hace falta una cuenta de facturación de Vertex AI**, se pueden usar modelos propios en local, y para la etapa oficial **"el evaluador suministra la clave"**. No encontré ninguna oferta de créditos de cómputo gratuitos para participantes. La página de Kaggle no se pudo leer directamente (solo cargaba el título), así que sus reglas no están verificadas aquí. La pregunta correcta para los organizadores (ple-bench@google.com) es si hay créditos o un modo de generar `artifacts/` sin facturación propia.

**Conclusión de infraestructura:** ningún recurso gratuito de Google verificado permite ejecutar hoy el evaluador oficial completo. La vía realista es una máquina Linux o WSL2 con Docker y un presupuesto aprobado. Si no, hay que esperar a que los organizadores aclaren los créditos.

## 7. Limitaciones conocidas

1. **Validación del mismo autor:** el conjunto independiente de MAAT lo escribió el mismo autor; falta validación externa y casos PLE reales.
2. **Segundo método solo para N_q/N_c:** el método de Reissner es una reformulación algebraica independiente, no otra teoría. Un error conceptual compartido (por ejemplo, una fórmula de Terzaghi mal aplicada) no se detectaría. N_γ sigue cubierto por la dispersión entre Vesic, Meyerhof y Hansen.
3. **Secciones `rectangles`:** si los rectángulos se solapan, ambos métodos coinciden y el solape no se detecta.
4. **Rango de magnitudes:** con 10⁻¹⁵⁰–10¹⁵⁰ SI se rechazan entradas absurdas, pero también cualquier caso físico extremo fuera de ese rango (no hay ninguno en ingeniería civil).
5. **`claim_tol` máximo del 5 %:** un entregable con valores redondeados a dos cifras puede necesitar declarar el valor con más precisión.
6. **Router:** las limitaciones EXP-002-F1 y F2 siguen abiertas, sin cambios.
7. **Python 3.12:** solo se audita de forma estática; la ejecución se probó con 3.13.
8. **Sin evaluación oficial:** el efecto de MAAT en la puntuación PLE no está medido.

## 8. Dictamen GO/NO-GO

| Ámbito | Dictamen | Evidencia |
|---|---|---|
| Corrección de las dos vulnerabilidades | **GO** | 12/12 fallos detectados, incluidos fallos del 0,1 %, sin falsas alarmas |
| AEGIS endurecido | **GO** | 7 debilidades cerradas; 1 falsa alarma heredada de PTAH corregida |
| Robustez adversarial | **GO** | 34.945 llamadas hostiles, 0 defectos |
| ORACLE | **GO** | La caché por magnitud SI casi duplica la velocidad en repeticiones; LRU 18/19 frente a 0/19 |
| Validación independiente | **GO** | 18/18 en corrida única; ninguna regresión frente a PTAH ni KHEPRI-1 |
| Infraestructura gratuita para la evaluación oficial | **NO-GO** | Kaggle, Colab, Cloud Shell y Always Free no ejecutan Docker o no tienen capacidad. La prueba de GCP implica tarjeta y riesgo de cargos, y su crédito probablemente ya no cubre Vertex. |
| **Envío a la competición** | **NO-GO** | Sin `artifacts/` oficiales y sin puntuación real |

**Decisión que corresponde a ANURYX SYSTEMS:** autorizar una de dos vías:
1. WSL2 y Docker en esta máquina, o en otra Linux (más de 6 CPU, más de 16 GB, más de 100 GB de disco), con un presupuesto de Vertex aprobado;
2. consultar a los organizadores si existen créditos.

Hasta entonces, el siguiente trabajo útil sin coste es la misión SEKHMET (router y compresión de contexto) o ampliar MAAT con casos PLE de desarrollo reconstruidos.
