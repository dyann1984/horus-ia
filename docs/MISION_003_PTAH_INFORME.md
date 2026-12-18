# OPERACIÓN EYE OF TRUTH — MISIÓN 003: HORUS V02 PTAH — Informe técnico

Fecha: 18-12-2026 · Alcance: `D:\HORUS IA` · Coste incurrido: **0** (sin llamadas a modelos, sin red, sin cambios en el sistema operativo, sin WSL2 ni Docker).
Todo lo que sigue se midió en esta máquina (Windows 11, i7-8750H, Python 3.13.17). Ningún verificador está certificado profesionalmente. Este informe no compara HORUS con competidores: no existe ninguna medición comparable.

> Aviso que acompaña a cada resultado de PTAH: *Automated deterministic check: it does not replace review and sign-off by a qualified, licensed professional engineer.*

## 1. Arquitectura

```
ptah/
  units.py    unidades SI con análisis dimensional y factores exactos por definición
  base.py     lectura de entradas (unidad obligatoria, rangos, claves no usadas), solvers lineales
  result.py   CalcResult: salidas, fórmula, referencias, entradas con fuente, supuestos, validez,
              incertidumbre, comprobaciones y verificaciones cruzadas
  imhotep.py  civil · atlas.py estructural · tesla.py eléctrica · vulcan.py mecánica · midas.py costes
  aegis.py    6 gates: PASS / FAIL / UNKNOWN / NOT APPLICABLE
  oracle.py   motor por tarea: catálogo por roles activos, caché, presupuesto adaptativo, contabilidad
```

**Integración con el harness:**
- `ptah_calc` es una herramienta de las etapas de planificador, ejecutor y verificador, y solo aparece cuando hay un rol de disciplina activo.
- Su descripción lista únicamente los calculadores de los roles activos.
- El verificador recibe el resumen del motor: llamadas, caché y último estado AEGIS.
- OSIRIS ejecuta el GATE 6 sobre los archivos escritos.
- El motor se crea en cada `solve()` y desaparece con él: no persiste nada entre tareas.

## 2. Inventario de verificadores

Las propiedades de materiales y fluidos, los coeficientes, los factores de seguridad, los límites normativos y las tablas de ampacidad son **entradas obligatorias**. PTAH no los supone. Los únicos datos incorporados son definiciones exactas y referencias publicadas: factores de conversión, R = 8,314462618 J/(mol·K), g₀ = 9,80665 m/s², resistividades de referencia IEC 60028 (Cu) y IEC 60889 (Al), y las constantes de Hyland-Wexler. Estas últimas se comprobaron contra la tabla de ASHRAE: 0,6117 / 2,3388 / 101,42 kPa a 0,01 / 20 / 100 °C, y 0,2599 kPa sobre hielo a −10 °C.

| Rol | Cálculo | Fórmula | Referencias | Verificación cruzada o física |
|---|---|---|---|---|
| IMHOTEP | `bearing_capacity` | q_u = cN_c s_c d_c + qN_q s_q d_q + ½γBN_γ s_γ d_γ; N_q = e^{π tanφ} tan²(45+φ/2) | Terzaghi 1943; Meyerhof 1963; Vesic 1973; Hansen 1970 | q_u con N_γ de Vesic, Meyerhof y Hansen (dispersión entre métodos) |
| | `elastic_settlement` | s = qB(1−ν²)I_s/E | Timoshenko & Goodier; Bowles | s ≥ 0 |
| | `consolidation_settlement` | S_c = H/(1+e₀)[C_s log(σ_c/σ₀) + C_c log(σ_f/σ_c)] | Terzaghi 1D; Das | S < H |
| | `manning` | V = (1/n)R^{2/3}S^{1/2}; Fr | Manning 1891; Chow 1959 | R ≤ A/T |
| | `hazen_williams` | h_f = 10,67 L Q^{1,852}/(C^{1,852} D^{4,8704}) | Williams & Hazen 1905 | aviso fuera de 0,3–3 m/s |
| | `material_quantities` | volúmenes, encofrado lateral, masa | geometría | volumen ≥ 0 |
| ATLAS | `beam` | Euler-Bernoulli por elementos finitos (Hermite, cargas consistentes, Gauss-3); V y M por equilibrio | Timoshenko & Gere; Przemieniecki 1968 | ΣF = 0, ΣM = 0; reacciones por estática pura si la viga es isostática |
| | `truss2d` | rigidez directa 2D | Przemieniecki; Hibbeler | ΣF_x = 0, ΣF_y = 0; clasificación isostática o hiperestática |
| | `equilibrium` | ΣF_x, ΣF_y, ΣM_O | estática | tolerancia relativa |
| | `section_properties` | A, centroide, I (ejes paralelos), S, Z (eje de áreas iguales) | Gere & Goodno | Z ≥ S_min |
| | `member_stress` | σ = N/A ± M/S; τ = VQ/(Ib); cota de von Mises | Gere & Goodno; von Mises 1913 | límites solo si el usuario los da |
| TESLA | `ac_power` | S = kVI; P = S·fp; Q = S·sen φ | IEEE 1459-2010 | S = √(P² + Q²) |
| | `voltage_drop` | ΔV = kIL(R cos φ + X sen φ) | IEC 60364-5-52 anexo G; IEEE 141 | caída fasorial exacta |
| | `dc_network` | análisis nodal modificado | Ho, Ruehli & Brennan 1975 | Kirchhoff de corrientes en cada nodo; Tellegen (potencia entregada = disipada) |
| | `load_balance` | I_p = conj(S/V); I_N = \|ΣI_p\| | Glover et al.; definición NEMA MG 1 | I_N = 0 si las fases están equilibradas |
| | `cable_capacity` | I_z = I_tabla·Πk; I_b ≤ I_n ≤ I_z; I₂ ≤ 1,45 I_z | IEC 60364-4-43 cl. 433.1; IEC 60364-5-52 (valores del usuario) | aviso de factores sin fuente |
| VULCAN | `ideal_gas` | pV = nRT | SI 2019 (R exacta) | T > 0 |
| | `sensible_heat` | Q = m c_p ΔT | primer principio | ΔT en escala absoluta rechazado |
| | `carnot_limits` | η = 1 − T_c/T_h; COP | segundo principio | valores declarados ≤ límite de Carnot |
| | `pipe_flow` | Darcy-Weisbach; Colebrook iterado | Colebrook 1939; Swamee-Jain 1976; Haaland 1983 | f contra Swamee-Jain y Haaland; régimen laminar contra Hagen-Poiseuille; régimen de transición → UNKNOWN |
| | `heat_conduction` | red de resistencias plana o cilíndrica con películas | Incropera | perfil de temperaturas monótono y cierre en T_out |
| | `heat_exchanger` | ε-NTU (contracorriente o paralelo); LMTD | Kays & London; Incropera | UA por LMTD con las salidas de ε-NTU; balance de energía; sin cruce de temperaturas |
| | `psychrometrics` | W, HR, h, v, punto de rocío (Hyland-Wexler) | ASHRAE Fundamentals cap. 1 | 0 ≤ HR ≤ 100 % |
| | `air_process` | cargas total, sensible y latente | ASHRAE Fundamentals | latente por diferencia frente a ṁ·ΔW·h_fg |
| MIDAS | `apu_matrix` | materiales con desperdicio + (equipos y mano de obra)/rendimiento + herramienta menor; indirectos, financiación y utilidad | práctica APU; decimal exacto de 60 dígitos | suma de categorías = costo directo |
| | `lifecycle_cost` | VP con escalamiento, reposiciones y valor residual; costo anual equivalente con el factor de recuperación de capital | ISO 15686-5; Newnan et al. | anualidad escalonada en forma cerrada; CAE × factor = VP |
| | `compare_alternatives` | ranking por VP; suma ponderada; dominancia de Pareto; sensibilidad al peso del costo | Newnan; Triantaphyllou 2000 | puntuaciones en [0, 1]; aviso de empate en VP |

### AEGIS

| Gate | Qué comprueba | Cómo decide |
|---|---|---|
| 1. Evidencia documental | Cada entrada cita su fuente (`source`) | PASS si todas la citan; UNKNOWN si falta alguna. Las fuentes no se verifican de forma independiente. |
| 2. Fórmulas y unidades | Análisis dimensional y rangos de entrada; valores declarados (`claims`) recalculados | FAIL ante una discrepancia mayor que la tolerancia (0,1 % por defecto) o dimensiones incompatibles; UNKNOWN si la salida no existe |
| 3. Consistencia física | Comprobaciones `phys:` y verificaciones cruzadas entre métodos independientes | FAIL, UNKNOWN o PASS |
| 4. Restricciones normativas | Límites `limit:` y límites del usuario | Un límite **sin fuente** da como máximo UNKNOWN. Si el cálculo depende de límites que nadie dio: UNKNOWN. Si no aplica: NOT APPLICABLE. |
| 5. Consistencia geométrica | Comprobaciones `geom:` y reglas `min`, `max`, `range`, `sum_equals`, `ratio_max`, `ratio_min` con unidades | FAIL, UNKNOWN o PASS |
| 6. Integridad de entregables | Que el archivo exista y no esté vacío; JSON válido sin NaN/Inf; CSV con número de columnas constante; texto de relleno (TODO, TBD…) | Lo ejecuta OSIRIS sobre los archivos escritos, hasta 20 archivos de 1 MB como máximo |

Para el resultado global, un FAIL en cualquier gate da FAIL, y un UNKNOWN da UNKNOWN. Ningún gate da PASS sin una comprobación que se haya ejecutado.

### ORACLE
- **Determinista primero:** la herramienta solo expone los calculadores de los roles activos (ATLAS solo: 2.365 caracteres; los cinco roles: 6.228 caracteres, unos 1.560 tokens).
- **Caché por tarea:** las entradas canónicas se reutilizan; 50 llamadas idénticas tardan 22,7 ms con caché frente a 1.049 ms sin ella.
- **Detección de inconsistencias:** las verificaciones cruzadas alimentan el GATE 3.
- **Presupuesto adaptativo:** malla de vigas de 40, 160 o 480 elementos; armaduras de hasta 40, 120 o 200 nodos; iteraciones de Colebrook según el tiempo restante y el nivel de complejidad.
- **Contabilidad:** llamadas, aciertos de caché, errores y milisegundos por calculador.

## 3. Pruebas

**Suite completa: 165 pruebas, todas OK (unos 8 s).**

| Archivo | Pruebas |
|---|---|
| `test_ptah_units.py` | 9 |
| `test_ptah_engines.py` | 42 |
| `test_ptah_aegis.py` | 14 |
| `test_ptah_integration.py` | 7 |
| `test_regression.py` | 5 (incluye la regresión del laboratorio PTAH) |
| Las 88 pruebas previas | sin cambios, todas OK |

**Fallos durante el desarrollo, todos corregidos:**
- **Un error real del motor:** el analizador de unidades lanzaba `IndexError` ante un paréntesis sin cerrar (`"12 (m"`). Ahora devuelve `UnitError`.
- **Cuatro errores de tolerancia en las pruebas:** las salidas se redondean a 12 cifras significativas.
- **Un caso del conjunto de desarrollo mal diseñado:** `de6` (EXP-003-F1).

## 4. HORUS BENCHMARK LAB (`bench/ptah_lab.py`)

| Medida | Desarrollo | Validación (separada) |
|---|---|---|
| Casos con solución analítica cerrada | **21/21**, error relativo máximo 8,5e-8 (validación: 1,4e-8) | **21/21** en su única corrida, sin ajustes posteriores |
| Unidades incompatibles rechazadas | 6/6 | 5/5 |
| Casos extremos o de frontera | 6/6 (tras corregir `de6`) | 6/6 |

- **Relaciones metamórficas, 9/9:**
  - escalado de cargas;
  - EI × 2 → flecha / 2;
  - simetría por reflexión;
  - SI frente a unidades US, con error relativo < 1e-9;
  - orden de las capas;
  - fuente × 2 → potencia × 4;
  - L × 2 → pérdida × 2;
  - salto de temperatura × 2 → potencia térmica × 2;
  - orden de las alternativas.
- **Mutación de valores declarados:**
  - 384 afirmaciones erróneas (×2, ×0,5, ×1,1, ×0,9, ×1,01, signo cambiado): **todas detectadas** (tasa 1,0).
  - 64 afirmaciones correctas: **0 falsas alarmas**.
- **Ablación por inyección de fallos:** 4/6 detectados con verificaciones cruzadas, frente a 2/6 sin ellas (EXP-003-A1). No detectados: N_q × 1,2 e inercia × 1,1 (EXP-003-A2).
- **Ablación de malla:** los momentos y las reacciones no dependen de la malla (diferencias de 1e-8). La flecha máxima difiere en 1,3e-4 con la malla baja y en 4,4e-5 con la normal.

Los conjuntos de desarrollo y validación son originales y sintéticos. Miden la corrección de las fórmulas implementadas, no la capacidad de resolver las tareas del concurso.

## 5. KHEPRI-1 frente a PTAH

| Aspecto | KHEPRI-1 (26978c3) | PTAH |
|---|---|---|
| Calculadores deterministas de ingeniería | 1 (APU) | 26 |
| Casos analíticos resolubles sin el modelo | 2/42 (APU) | 42/42 |
| Sistema de unidades | No (números sin unidad) | Sí: 11/11 errores de unidades rechazados |
| Verificación de cifras declaradas | Solo el revisor LLM | AEGIS GATE 2: detección 1,0 y 0 falsas alarmas en las mutaciones |
| Integridad de entregables | Existencia y tamaño | Además, el GATE 6 (formato, NaN, texto de relleno) |
| Router 16 casos / APU | 14/16 / 2/2 | 14/16 / 2/2 (sin cambios) |
| Sobrecarga del harness, 30 tareas simuladas (mediana) | 19,8 ms | 10,7 ms (dentro del ruido de la medición) |
| Pico del proceso del benchmark del harness | 59,6 MB | 61,6 MB |
| Herramientas que recibe el ejecutor | 2.317 caracteres | +2.365 a 6.228 según los roles (≈ 600 a 1.560 tokens) |

La puntuación de ingeniería en las tareas PLE de KHEPRI-1 frente a PTAH **no se ha medido**: requiere el evaluador oficial y un modelo real.

## 6. Recursos medidos

- **Latencia mediana por calculador:** 0,09–0,6 ms. La viga (160 elementos) tarda unos 25 ms. El máximo observado fue de 29–31 ms según la corrida (malla normal) y de 141 ms con la malla alta.
- **Memoria:** pico de asignaciones Python del laboratorio, 2,8 MB; pico del proceso, unos 78 MB (el contenedor de serve dispone de 4 GB).
- **Duración:** el laboratorio completo tarda unos 7 s y no usa red.

## 7. Auditoría de compatibilidad

- **Python 3.12 (`bench/compat_audit.py`):** los 38 archivos se analizan con la gramática de 3.12; no se usa ninguna API posterior a 3.12; el punto de entrada solo importa la biblioteca estándar, `openai`, `websockets` y módulos propios; el motor no usa red, subprocesos ni escritura a disco. **No hay un intérprete 3.12 instalado**, así que la ejecución real con 3.12 sigue pendiente (en WSL o en el build oficial).
- **MCP, streaming y protocolo:** las suites MCP (11), LLM con streaming (7) y WebSocket de extremo a extremo (2) siguen en verde, con PTAH activo en el mismo `solve()`.
- **`submission.yaml`:** sin cambios, y el validador oficial `kit.spec` lo aceptó en la misión 002.
- **Juego limpio:** ninguna ramificación por tarea; el catálogo depende solo de los roles inferidos de la instrucción; no se almacena contenido de las tareas.

## 8. Limitaciones conocidas

1. **Verificación sin modelo real:** los verificadores no se han probado contra tareas PLE reales ni con un modelo real.
2. **Fallos que el GATE 3 no detecta:** errores compartidos por todos los métodos (factores de capacidad portante) y errores en propiedades de sección. El GATE 2 los detecta solo si alguien declara el valor correcto.
3. **Vigas:** Euler-Bernoulli con EI uniforme, sin deformación por cortante, sin muelles ni cargas axiales. La flecha máxima se muestrea en los nodos.
4. **Armaduras:** sin pandeo. Solución densa, limitada a 200 nodos.
5. **Capacidad portante:** solo carga vertical centrada; sin inclinación, excentricidad ni nivel freático explícito (debe reflejarse en γ).
6. **Hidráulica:** Hazen-Williams solo vale para agua. Para conductos no circulares se usa el diámetro hidráulico, que es aproximado en régimen laminar.
7. **Psicrometría:** sin factor de mejora. Bulbo húmedo solo por encima de 0 °C.
8. **Normas:** PTAH no contiene tablas normativas. Ampacidades, factores y límites siempre los da el usuario.
9. **Router:** las limitaciones EXP-002-F1 y F2 siguen abiertas.
10. **Python:** solo se ejecutó con 3.13; la compatibilidad con 3.12 es estática.
11. **Fuentes:** el GATE 1 comprueba que se cite una fuente, no que la fuente sea correcta.

## 9. Dictamen GO/NO-GO

| Ámbito | Dictamen | Evidencia |
|---|---|---|
| Motor PTAH (corrección de fórmulas) | **GO** | 42/42 analíticos (21/21 en validación separada), 9/9 metamórficas, 11/11 unidades |
| AEGIS (verificación) | **GO con limitaciones** | Mutaciones 1,0 / 0,0; fallos inyectados 4/6 (2 limitaciones documentadas) |
| ORACLE | **GO** | Caché unas 46 veces más rápida en repeticiones; catálogo por roles; presupuesto medido |
| Integración en el harness | **GO** | 165/165 pruebas; MCP, streaming y protocolo sin regresiones |
| Compatibilidad con Python 3.12 | **GO condicionado** | Auditoría estática limpia; falta ejecutar con 3.12 |
| **Envío a la competición** | **NO-GO** | No hay ninguna puntuación oficial ni `artifacts/`; el efecto de PTAH en la puntuación no está medido |

**Siguiente paso recomendado: KHEPRI-2 / MAAT.**
- Cuando exista la infraestructura (WSL2, Docker y presupuesto aprobado): `kit check`, y después una ablación oficial de HORUS con PTAH frente a sin PTAH, con el mismo modelo.
- Añadir segundos métodos para las propiedades de sección y la capacidad portante.
