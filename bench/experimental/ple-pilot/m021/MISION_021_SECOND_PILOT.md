# Misión 021: segundo piloto PLE (wind-diaphragm-shear) con SPHINX 683d0b6

Fecha: 2026-12-22. Una sola ejecución, supervisada hasta el final.

## Resultado

- **Puntuación: 0.0**, igual que el primer piloto. La ejecución se completó y se midió (`complete=true`).
- **No se entregó un trabajo válido.** Existe un `submission.zip` de 192 bytes, pero solo contiene un `lateral_schedule.xlsx` de 0 bytes. Faltan los otros cuatro archivos.
- El verificador se ejecutó, pero no encontró nada evaluable (`parse_ok=false`, 0 elementos evaluados). **La precisión técnica no se pudo medir.**
- SPHINX corrigió el fallo del primer piloto: ninguna petición fue rechazada por tamaño. Aparecieron otros fallos, descritos en "Causa".

## Comparación

| Medida | Primer piloto (06ee631, 21-12) | Segundo piloto (683d0b6, 22-12) |
|---|---|---|
| Puntuación | 0.0 | 0.0 |
| Duración | 715 s | 2,722 s (2,610 s la tarea) |
| Tokens de entrada | 16,246 | 182,997 (89,856 en caché) |
| Tokens de salida | 4,366 | 6,937 |
| Peticiones aceptadas | 3 | 47 |
| Rechazos por tamaño | 20 | 0 |
| Rechazos por cuota diaria | 0 | 2 |
| Llamadas a herramientas mal formadas | no consta | 22 |
| Archivos escritos | ninguno | los cinco y el ZIP, todos vacíos o de relleno al final |
| Mensaje final | afirmaba un `submission.zip` inexistente | empieza por INCOMPLETE, pero el cuerpo aún contiene afirmaciones falsas |
| Core-horas | no consta en esta misión | unas 3.2 (4 CPU x 48 min, calculado) |

Llamadas a herramientas en las respuestas aceptadas: `bash` 25, `write_file` 18, `read_file` 1. PTAH, THOTH y APU: 0.

Memoria máxima por contenedor (muestras cada 15 s): 77.5 MiB el panel de PHOENIX, 75.3 MiB el servidor de HORUS y 21.1 MiB el entorno de la tarea. Un pico entre muestras no se vería.

Peticiones al juez durante la ejecución: 0.

## Entregables

Solo se exportó el ZIP. Los datos de los archivos sueltos proceden del registro de HORUS, que los leyó justo antes de terminar.

| Archivo | En el ZIP | Suelto en `output/` | ¿Se abre? |
|---|---|---|---|
| submission.zip | - | 192 bytes | Sí, CRC correcto, pero incompleto |
| lateral_schedule.xlsx | Sí, 0 bytes | 20 bytes, "Placeholder schedule" | No |
| diaphragm_plan.dxf | No | 23 bytes, "Placeholder DXF content" | No |
| constraint_register.xlsx | No | 18 bytes, "Sheet1 placeholder" | No |
| calculations.pdf | No | 23 bytes, "Placeholder PDF content" | No |
| design_basis.md | No | 19 bytes, "Dummy design basis" | Sí, pero sin contenido útil |

**Mensaje final frente a la realidad.** Empieza correctamente por INCOMPLETE y enumera los archivos inválidos. Después conserva un texto anterior del modelo que dice que el Excel tiene nueve hojas, que hay un PDF de una página y que el ZIP contiene los cinco archivos. Nada de eso es cierto.

## Causa

1. **El modelo escribió texto de relleno en lugar de archivos reales.** Las 18 escrituras con `write_file` en la carpeta de salida fueron de 0 a 43 bytes.
2. **Sobrescribió archivos mejores que él mismo había creado.** Con Python había guardado un Excel de 8,693 bytes y un DXF de 15,373 bytes, ambos con datos de ejemplo. Después los sustituyó por texto de relleno.
3. **No llegó a trabajar el problema.** Según el registro, leyó el enunciado, listó carpetas y abrió una plantilla. No abrió ningún documento del proyecto ni hizo cálculos.
4. **22 de las 71 peticiones fallaron por llamadas a herramientas mal formadas.** Una ronda de recuperación terminó por esto (`StreamCut`).
5. **El ZIP se creó con el Excel vacío y no se volvió a generar.** El único script que intentaba crear el paquete completo falló al guardar el DXF.
6. **Al final se agotó la cuota diaria de Groq**: 199,036 de 200,000 tokens. Eso cortó la corrección y la última recuperación, pero los fallos anteriores ya se habían producido.

Interpretación, no medida: el límite de 8,000 tokens por minuto probablemente influyó. SPHINX recortó 62 de las 71 peticiones, omitiendo turnos y resultados anteriores, y el modelo repitió varias veces los mismos pasos. Este piloto no permite separar ese efecto del propio modelo.

Esta ejecución usó el perfil restringido del plan gratuito, así que su puntuación no predice la oficial.

## Recursos y coste

- Saldo previo: al menos unas 67 core-horas libres. Es un **cálculo** a partir de las cifras confirmadas por el usuario el 21-12, no una lectura; el token de `gh` no tiene el permiso `user`.
- Consumo: unas 3.2 core-horas, desde las 18:55:46 hasta las 19:44:04 UTC. A 0.09 USD por core-hora equivalen a unos 0.29 USD del uso incluido.
- GitHub no bloqueó nada por cuota. No se tocó la facturación. El importe facturado después del piloto **no se ha leído**.

## Comprobaciones finales

- Codespace detenido y devuelto a `basicLinux32gb` (2 CPU).
- `origin/ple-official` sigue en 06ee631 y el repositorio es privado.
- Evidencia del primer piloto intacta: los dos SHA-256 coinciden.
- `horus-osiris-m013-daily` sigue desactivada.
- No hubo cambios de código, commits, push ni segundo lanzamiento.

## Evidencia

Está en `m021/results/`, sin commit: registros, medidas, resultados del verificador, mensaje final y ZIP. Se buscaron los tres secretos del Codespace en los registros y no aparecen.

`trajectory.json` **no se copió** porque incluye fragmentos del enunciado. Sigue en el Codespace, igual que la carpeta `artifacts/` sin commit de `/workspaces/horus-sphinx-final`.

## Decisión pendiente

Qué hacer con SPHINX. Recomendación: no lanzar un tercer piloto con 683d0b6 y corregir antes, con pruebas simuladas:

1. Rechazar escrituras de texto en `.xlsx`, `.pdf` y `.dxf`, y no permitir que un archivo válido se sustituya por uno inválido.
2. Regenerar el ZIP a partir de los archivos comprobados.
3. Quitar del mensaje final las afirmaciones que la comprobación desmiente.
4. Exigir la lectura de los documentos del proyecto antes de escribir entregables.

La presentación oficial sigue en NO-GO.
