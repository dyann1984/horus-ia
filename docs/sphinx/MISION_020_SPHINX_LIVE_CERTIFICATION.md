# Misión 020 — SPHINX LIVE CERTIFICATION

Fecha: 2026-12-21, 21:59–22:53 UTC · Rama `ple-sphinx-recovery` · Gasto de inferencia: 0 USD (plan gratuito de Groq)

## Dictamen

| Decisión | Dictamen | Base |
|---|---|---|
| Control de peticiones frente a Groq | **GO** | 77 peticiones reales aceptadas, 0 rechazos 413 y 0 rechazos 429 |
| Segundo piloto en el plan gratuito | **GO condicionado** | Condiciones en la sección 7. Sirve para comprobar el recorrido completo, no para estimar la nota oficial |
| Envío oficial a PLE | **NO-GO** | Ninguna tarea oficial puntuada con este código |

Lo que sigue sin demostrarse es que el modelo complete un paquete de ingeniería real con esta cuota.

## 1. Cuota real de Groq

Leída en las cabeceras de respuesta. Según la documentación de Groq, `limit-requests` es diario y `limit-tokens` por minuto.

| | Límite | Restante 21:59 | 22:16 | 22:22 | 22:52 |
|---|---|---|---|---|---|
| `gpt-oss-120b`, peticiones al día | 100 | 99 | 83 | 64 | **17** |
| `gpt-oss-120b`, tokens por minuto | 8 000 | 7 912 | 7 665 | 6 333 | 7 436 |
| `qwen3.8-27b` (juez), peticiones al día | 100 | 99 | 99 | 98 | 97 |

- Una petición diaria se recupera cada 14 min 24 s. La cuota completa vuelve hacia las **18:50 UTC del 22-12**, si nada más
  la usa.
- El límite por minuto se recarga de forma continua (unos 133 tokens por segundo), según los tiempos de las cabeceras.
- La página de Groq indica 200 000 tokens al día para este modelo, pero no deja claro de qué plan es la tabla, y las
  cabeceras no lo muestran.
- Groq no cuenta los tokens en caché para sus límites. La caché actuó de forma irregular (1 de 18 peticiones en un
  `kit check` y 5 de 21 en otro), así que no se cuenta con ese ahorro.

## 2. `kit check` real

| | `06ee631` (misión 017) | `16c33fd` (autorizado) | `7474c56` (intermedio) | `683d0b6` (final) |
|---|---|---|---|---|
| Etapas | 7 PASS | 7 PASS | 7 PASS | 7 PASS |
| Peticiones aceptadas en la pasarela | 22 | 15 | 18 | 21 |
| Rechazos 413 / por tamaño | 0 | **0** | **0** | **0** |
| Rechazos 429 | 1 | **0** | **0** | **0** |
| Tokens en `smoke` + `mcp` (entrada / salida) | 13 931 / 764 | 9 563 / 421 | 11 527 / 642 | 14 732 / 975 |
| Tiempo de `smoke` (límite 600 s) | 19 s | 424 s | 66 s | **24 s** |
| Tiempo de `mcp` (límite 420 s) | 64 s | 305 s | 128 s | **76 s** |
| Llamadas a herramientas | — | no registradas | 11 | 14 |
| Costo | 0 USD | 0 USD | 0 USD | 0 USD |

En todos los casos hay un aviso esperado: todavía no existe `artifacts/`. El contador `request(s)` del propio kit da
cifras mayores (21–30 por prueba); aquí se cuentan las peticiones al modelo que registró la pasarela.

- **Defecto encontrado:** `16c33fd` esperaba casi un minuto entre peticiones, incluso pequeñas, y pasó con poco margen.
  La versión final pide una respuesta más corta cuando eso evita la espera, y calcula la espera con la recarga continua.
- En la ejecución de `16c33fd` falló el registrador de detalle que añadí a la pasarela, por un error mío. Por eso faltan sus
  llamadas a herramientas. No afectó a las peticiones.

## 3. PTAH, THOTH y APU recuperados

| | Antes | Ahora |
|---|---|---|
| Esquemas de las tres herramientas, con un encargo como el del piloto (tokens estimados) | 1 205 | 407 |
| Con ese encargo, herramientas disponibles tras el primer turno de trabajo | ninguna | las tres |
| Peticiones simuladas que ofrecen PTAH y THOTH | no medido | 366 de 366 |

- **Esquemas compactos:** con límite de tokens, cada herramienta conserva todas sus funciones con una descripción mínima.
- **Carga bajo demanda:** PTAH muestra solo los nombres de sus cálculos. Si se le llama sin entradas, o con entradas
  erróneas, devuelve todo lo que ese cálculo necesita.
- **Selección dinámica:** solo se ofrecen los cálculos de los roles activos, primero los más cercanos al encargo. APU
  aparece si el encargo habla de costos.
- **Orden de recorte:** antes de retirar una herramienta se recortan historial, notas de rol y resultados largos, cuyo
  texto completo queda en un archivo del contenedor.

Con un encargo del tamaño del piloto, las tres herramientas y el texto íntegro caben también tras 25 turnos. Quedan
entre 1 800 y 2 900 tokens para cada respuesta.

### Prueba en vivo con un encargo propio

`kit check` no ofrece estas herramientas, porque sus tareas son mínimas. Se probaron aparte con
`bench/sphinx/live_tools.py`.

Hubo tres rondas. Las dos primeras sirvieron para encontrar defectos:

| Defecto encontrado en vivo | Corrección |
|---|---|
| Si el modelo llama a una herramienta inexistente (`python`), Groq responde 400 y **la etapa terminaba** | Se vuelve a pedir, con un aviso |
| PTAH señalaba los errores de uno en uno: 5 llamadas perdidas | El primer error devuelve todas las entradas necesarias |
| Groq informó una vez de 4 137 tokens para una petición que rondaba los 2 100, y las respuestas quedaban recortadas toda la sesión | Una cifra anómala deja de influir tras 3 peticiones |

En la tercera ronda, las cuatro respuestas fueron correctas (comprobadas a mano) en 3 peticiones aceptadas. Pero **el modelo casi no
usó las herramientas**: hizo una llamada a PTAH, que falló por las entradas, y luego resolvió por su cuenta. No llamó a THOTH ni a
APU.

**Conclusión:** la disponibilidad está recuperada. El uso eficaz por parte de `gpt-oss-120b` con razonamiento bajo **no está
demostrado**: en las tres rondas ningún cálculo de PTAH terminó bien. De las dos llamadas a THOTH, la primera falló por un error de
mi sesión de prueba y la segunda no encontró la referencia. Tampoco hubo ninguna petición real grande: la mayor tuvo 3 522
tokens de entrada, así que el tramo de 5 000 a 7 200 solo está simulado.

## 4. Plan gratuito y evaluación oficial

La documentación oficial (`docs/models.md`, `docs/rules.md`) no menciona ningún límite de tokens por minuto. El que tenía
`submission.yaml` procedía solo de Groq y habría recortado también la evaluación.

Ahora `HORUS_TPM_LIMIT` vale `auto`: la primera petición es pequeña y su respuesta indica el límite del proveedor.

| | Plan gratuito (8 000 por minuto) | Sin límite, o de 200 000 o más |
|---|---|---|
| Salida máxima | hasta 7 200 menos la entrada | 32 000 |
| Razonamiento | bajo | alto |
| Historial antes de compactar | 16 000 caracteres | 60 000 caracteres |
| Herramientas | esquemas compactos | esquemas completos |
| Resultados largos | recortados, con copia en archivo | completos |

- La detección se comprobó en vivo con Groq, directamente y a través de la pasarela.
- El perfil sin límite **solo está probado en simulación**: no hay acceso gratuito a un proveedor así.
- Son condiciones distintas: una nota obtenida en el plan gratuito no predice la oficial. Y los `artifacts/` exportados
  desde Groq reflejarían el perfil restringido.

## 5. Entregables inexistentes

No pueden darse por entregados:
- Si falta un archivo exigido, el mensaje final empieza por `INCOMPLETE` y se retiene el resumen del modelo.
- En los 6 escenarios simulados en que el modelo nunca entrega, hubo 0 entregas falsas.
- En los `kit check` reales, los archivos se comprobaron en disco antes del mensaje final.

El control cubre existencia, formato e integridad, no la calidad de la ingeniería. Depende de reconocer en el encargo qué
archivos se exigen.

## 6. Regresión

- **341 pruebas, todas en verde.** 56 de ellas son de SPHINX.
- Prueba de mutación: 11 de 11 correcciones desactivadas fueron detectadas. Una se escapó en la versión final y se precisó su
  prueba.
- Simulación de 18 escenarios: 366 peticiones aceptadas, 0 rechazos, 0 entregas falsas.

## 7. Condiciones para el segundo piloto

1. Autorizar la publicación de la versión final de la rama. Lo autorizado en esta misión era `16c33fd`.
2. Lanzarlo con la cuota diaria completa: desde las 18:50 UTC del 22-12, con OSIRIS en pausa.
3. Cambiar el Codespace a 4 CPU y 16 GB solo durante el piloto.
4. Usar la pasarela sin reintentos, ya probada en esta misión.

**Qué esperar:** con 100 peticiones y unos 200 000 tokens al día caben unas 33 llamadas de 6 000 tokens. Es poco para un
paquete de cinco archivos. El criterio de éxito debería ser que deje un archivo evaluable sin rechazos por tamaño, no una
nota concreta.

## 8. Estado conservado

- `06ee631` sigue intacto en `ple-official` y `ple-candidate-001`.
- `wind-diaphragm-shear` no se ejecutó. OSIRIS sigue en pausa y el repositorio es privado.
- Codespace en 2 CPU, apagado al terminar.
