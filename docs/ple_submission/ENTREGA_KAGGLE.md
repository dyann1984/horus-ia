# Entrega en Kaggle: pasos y dictamen

Cierre oficial: **5 de enero de 2027, 23:59 UTC** (17:59 en el centro de México). Una sola entrega por equipo; se puede retirar, editar y reenviar hasta el cierre. Reglas leídas en Kaggle el 28 de diciembre de 2026.

## Dictamen al 28 de diciembre de 2026: NO-GO

| Requisito | Estado | Evidencia |
|---|---|---|
| Pruebas de regresión | Cumplido | 366 de 366 en Windows, Python 3.12 |
| Candidato sin rechazos por tamaño | Cumplido solo en simulación | 0 de 384 peticiones |
| `kit check` con cancelación y MCP en este commit | Pendiente | necesita el Codespace |
| Al menos una tarea utilizable en `artifacts/` | Pendiente | los dos pilotos anteriores puntuaron 0.0 |
| Segundo modelo | Pendiente | depende de la cuota gratuita |
| Writeup de 2,000 palabras o menos con 3 figuras | Borrador | `WRITEUP.md`; faltan los datos marcados [PENDING] |
| Inscripción en el concurso | Sin confirmar | la página mostraba «Join Hackathon» sin sesión |

Pasa a GO cuando `kit check` y `kit artifacts` terminen bien en el commit final y haya al menos una tarea medida y utilizable. Una puntuación baja no invalida la entrada; un artefacto inventado, sí.

## Evaluación (Codespace)

1. `bash docs/ple_submission/campaign/run_campaign.sh check`
2. Cambiar el Codespace a 4 núcleos y 16 GB. Consume las horas gratuitas al doble; parar si GitHub avisa de que se agotan.
3. `bash docs/ple_submission/campaign/run_campaign.sh run`, una vez al día tras renovarse la cuota de Groq.
4. No cambiar el código entre tareas: el script lo comprueba.
5. Pasar las filas de `ledger.tsv` a `runs.tsv`, añadir la clase de fallo tras leer cada ejecución y correr `figures.py`.

## Commit final

1. En el Codespace: `git add artifacts && git commit -m "PLE artifacts" && git push`.
2. `uv run python -m kit artifacts <repo>` debe terminar sin rechazos.
3. Copiar la salida de `git rev-parse HEAD` (40 caracteres) al inicio del Writeup.

## Kaggle (lo hace la persona titular de la cuenta)

1. Entrar en la competición *Physical-Engineering's Last Exam*, pulsar **Join Hackathon** y aceptar las reglas.
2. Dar acceso al repositorio: instalar la GitHub App `ple-submission` solo en `horus-ia`, y hacerlo público al cierre; o hacerlo público antes.
3. **New Writeup**: pegar `WRITEUP.md` sin la nota de borrador y sin ningún [PENDING].
4. Media Gallery: portada y las tres figuras, exportadas a PNG.
5. Project Links: `https://github.com/dyann1984/horus-ia`.
6. Pulsar **Submit** y comprobar que aparece como enviado. Un borrador guardado no cuenta.
