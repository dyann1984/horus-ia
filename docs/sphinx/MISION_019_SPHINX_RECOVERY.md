# Misión 019 — SPHINX RECOVERY

Fecha: 2026-12-21 · Rama `ple-sphinx-recovery`, creada desde `06ee631` · Inferencias: 0 · Gasto: 0 USD

## Dictamen

| Decisión | Dictamen | Base |
|---|---|---|
| Corrección de los defectos técnicos del piloto | **GO** | Reproducidos y corregidos en simulación; regresión completa en verde |
| Segundo piloto | **GO condicionado** | Antes hay que pasar `kit check` con este commit y tener la cuota diaria completa (sección 6) |
| Envío oficial a PLE | **NO-GO** | No hay ninguna puntuación real con este código |

Lo demostrado es que el arnés ya no envía peticiones que excedan el límite y no declara entregas inexistentes.
**No está demostrado que el modelo resuelva la tarea**, ni hay predicción de puntuación.

## 1. Qué falló en el piloto

1. **Peticiones demasiado grandes.** Groq rechazó 20 de 23 (`Requested` entre 8 005 y 10 408; límite 8 000 TPM).
   El arnés, el SDK y la pasarela repetían el mismo contenido.
2. **Entrega falsa.** El modelo describió un `submission.zip` que no existía y ese texto fue el mensaje final.
   Nadie comparó los archivos que pedía la tarea con los que había en disco.

## 2. Contabilidad de Groq

Groq no documenta cómo cuenta la salida reservada. La evidencia propia es:

- Una petición de la campaña AMUN: 826 tokens de entrada + 4 096 de `max_completion_tokens` = 4 922, justo lo que indicó Groq.
- Otra petición registrada dio menos que esa suma (4 286 frente a 841 + 4 096).
- En el piloto, `Requested` cambió entre reintentos del mismo contenido, y hubo peticiones aceptadas con
  `max_completion_tokens` = 8 000.

Interpretación: entrada más una estimación variable de la salida, que en estos datos nunca supera
`max_completion_tokens`. El gobernador reserva siempre la suma completa, que es la cota superior.

El estimador de tokens no usa tokenizador, porque el contenedor no tiene internet. En las 16 peticiones que se
pudieron reconstruir por su hash quedó entre un 38 % y un 52 % por encima del conteo real; tras ajustar el peso de las
herramientas, 7 de ellas se comprueban en las pruebas (entre +5 % y +45 %). Son peticiones cortas con herramientas:
con texto largo o tablas densas no hay conteos reales con los que compararlo. Si Groq informa más tokens de los
estimados, el estimador se corrige al alza, nunca a la baja.

## 3. Correcciones

**Gobernador de tokens (`sphinx/governor.py`)**
- Mide instrucciones, historial, argumentos de llamadas, herramientas y salida reservada antes de enviar.
- Tope por petición: 7 200 tokens (10 % bajo el límite). También respeta la ventana de un minuto.
- Reduce en este orden: resultados antiguos, turnos antiguos (quedan como registro de lo ejecutado y escrito),
  herramientas opcionales, notas de rol y, solo al final, el encargo. En ese caso conserva literalmente las líneas con
  requisitos y deja el texto completo en un archivo del contenedor. Si tampoco caben, lo indica en la petición.
- Ante un rechazo por tamaño (413, o el 429 de la pasarela) construye una petición menor; nunca reenvía la misma.
- Si no existe una petición útil que quepa, no la envía. Si se agota la cuota diaria, no insiste.

**Verificación de entregables (`sphinx/delivery.py`)**
- Deduce del encargo los archivos exigidos y comprueba existencia, ruta, tamaño, formato y SHA-256.
- En los ZIP verifica el CRC, los miembros exigidos y que cada uno se abra.
- Si falta algo o está dañado, devuelve el trabajo al modelo (hasta 3 rondas, y otra comprobación al final).
- Si sigue faltando, el mensaje empieza por `INCOMPLETE` y el resumen del modelo se retiene.
- El mensaje aclara que el control es de archivos, no de ingeniería, y que no se emite ninguna certificación.

**Recuperado de OSIRIS (`sphinx/focus.py`)**: catálogo PTAH reducido, APU solo si hay costos, plan corto y rescate
de llamadas mal formadas. No se trajeron el ciclo OSIRIS, los checkpoints ni los escritores ANUBIS.

**Defecto adicional encontrado:** un ZIP con un miembro corrupto lanzaba `zlib.error` sin capturar y terminaba la
tarea. Existía ya en `06ee631`; está corregido en `ptah/deliverables.py`.

## 4. Verificación

Regresión: **321 pruebas, todas en verde** (285 anteriores y 36 nuevas).

Simulación con un encargo original, un modelo de guion y límites como los de Groq (`bench/sphinx/simulate.py`):

| 18 escenarios | `06ee631` | SPHINX |
|---|---|---|
| Peticiones aceptadas | 24 | 366 |
| Rechazos por tamaño | 180 | **0** |
| Reenvíos sin cambios | 150 | **0** |
| Rechazos por minuto lleno | 24 | **0** |
| Entregas falsas | 6 | **0** |
| Paquete entregado | 0 | **12 de 12 posibles** |

En los otros 6 escenarios el modelo simulado nunca entrega; SPHINX lo declara incompleto en todos. Con el conteo
«observado», `06ee631` repite el patrón del piloto: 3 peticiones aceptadas, rechazos repetidos y entrega falsa.

En la simulación no hubo rechazos porque el margen los evitó. La respuesta a un rechazo se prueba aparte, con un
proveedor que cuenta un 25 % más y con un 413 real.

Prueba de mutación (se desactiva cada corrección y las pruebas deben fallar): **7 de 7 detectadas**. En la primera pasada una no se detectó (miembros del ZIP que el encargo no nombra) y se añadió la prueba que faltaba.

No se usaron respuestas del piloto ni verificadores para ajustar nada. El encargo del piloto solo sirvió para medir
su tamaño y comprobar que se detectan sus seis archivos.

## 5. Límites conocidos

- **Contexto muy justo.** Con un encargo como el del piloto (unos 2 300 tokens) cada petición cabe con el texto íntegro.
  Pero desde el primer turno de trabajo quedan fuera PTAH, THOTH y APU, y cada respuesta se limita a unos
  1 700–2 100 tokens, razonamiento incluido. Los scripts deben escribirse por partes.
- **Pocas llamadas.** A unos 6 000 tokens por llamada, los 200 000 diarios dan para unas 33, y el ritmo es de
  aproximadamente una por minuto. Es poco para un paquete de cinco archivos con 22 familias obligatorias.
- **El mismo tope se aplicaría en la evaluación oficial.** `HORUS_TPM_LIMIT` está en `submission.yaml`, que forma parte
  de la candidatura. Con un modelo patrocinado sin ese límite sería una desventaja: hay que decidirlo antes de enviar.
- La lista de archivos exigidos sale de reglas de texto. Un encargo redactado de forma inusual puede ocultar un archivo
  o exigir uno que solo se menciona.
- «Se abre correctamente» no detecta datos inventados con apariencia real.
- Probado en Windows. Falta Linux, `kit check` y cualquier petición real a Groq.

## 6. Condiciones para el segundo piloto

1. Autorizar la publicación de esta rama en el repositorio privado, o su copia al Codespace.
2. Pasar `kit check` con este commit. Consume unas 25 peticiones y será la primera medida real del gobernador.
   Criterio: ningún rechazo por tamaño.
3. Lanzar el piloto otro día, con la cuota completa y OSIRIS en pausa.
4. Usar la pasarela sin reintentos (`docs/sphinx/litellm_groq_no_retries.yaml`), aún sin probar en marcha.

Un segundo piloto válido sería el que deje un archivo evaluable, sea cual sea su puntuación.

## 7. Estado conservado

- `ple-official`, `ple-candidate-001`, `v3-certified` y `v5-amun-frozen` siguen en sus commits.
- Los resultados del primer piloto están intactos en `bench/experimental/ple-pilot/incoming/`.
- `wind-diaphragm-shear` no se volvió a ejecutar. Codespace apagado (2 CPU), OSIRIS en pausa, repositorio privado.
- La rama es local: no se ha publicado.
