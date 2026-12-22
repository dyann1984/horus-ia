# Paquete PLE: qué está listo y qué falta

Cierre: 5 de enero de 2027, 23:59 UTC. **Estado: NO-GO para enviar.** Los requisitos son los verificados en la Overview de Kaggle el 20-12-2026 (`docs/ple_submission/SUBMISSION_LAYOUT.md`, rama `ple-submission-prep`). Vuelve a leerlos antes de enviar.

| Requisito | Estado | Detalle |
|---|---|---|
| Writeup de 2,000 palabras o menos, con los 5 criterios | Borrador listo | `WRITEUP.md`. Los huecos [PENDING] dependen de los artifacts |
| Imagen de portada | Lista | `cover.png` |
| Figura 1, arquitectura | Lista | `figure-1-architecture.png` |
| Figura 2, puntuación frente a coste | **Falta** | Necesita las 29 tareas dev |
| Figura 3, desglose de fallos | **Falta** | Necesita las 29 tareas dev |
| Comparación de 2 modelos o más en las 29 tareas | **Falta** | Necesita cuota de inferencia |
| `artifacts/` de las 29 tareas | **Falta, bloquea el envío** | `kit artifacts` no puede pasar sin ellos |
| Candidato `ple-official` 06ee631 | Congelado | No se ha tocado en esta misión |
| SHA de 40 caracteres y repositorio accesible | **Falta** | Repositorio privado: instalar la GitHub App `ple-submission` o hacerlo público |
| Unirse a la competencia y enviar | **Falta** | Solo puede hacerlo la titular de la cuenta |

## Antes de gastar cuota en las 29 tareas

Los dos pilotos dieron 0.0. Repetirlos sin cambios gastaría cuota para obtener lo mismo. Faltan, por orden:

1. Rechazar texto en `.xlsx`, `.pdf` y `.dxf`, y no dejar que un archivo inválido sustituya a uno válido.
2. Regenerar el ZIP desde los archivos comprobados.
3. Quitar del mensaje final lo que la comprobación desmiente.
4. Exigir la lectura de los documentos del proyecto antes de escribir entregables.
5. Llevar al candidato la corrección de vigas (commit 1eebd72). Comprobado en una copia de `ple-official`: da 39.50 kN·m donde la solución exacta es 40.

Los cinco cambian el candidato oficial, así que requieren la decisión de la titular.

**Límite conocido.** Con la cuota gratuita de Groq (200,000 tokens al día para gpt-oss-120b), el segundo piloto consumió casi un día entero en una tarea. A ese ritmo, 29 tareas necesitarían unos 29 días y quedan 14. Hace falta reducir el consumo por tarea o conseguir otra cuota gratuita permitida por las reglas.

## Volver a generar las imágenes

```
node docs/ple_submission_v7/render.mjs
```

Las cifras salen de `amonra/evidence.json`, que se genera con `bench/ra/build_evidence.py`.
