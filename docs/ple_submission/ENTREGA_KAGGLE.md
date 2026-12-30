# Entrega en Kaggle: pasos y dictamen

Cierre oficial: **5 de enero de 2027, 23:59 UTC** (17:59 en el centro de México). Una sola entrega por equipo; se puede retirar, editar y reenviar hasta el cierre. Reglas leídas en Kaggle el 28 de diciembre de 2026.

## Dictamen al 30 de diciembre de 2026: candidato técnico GO, envío NO-GO

El candidato pasa las comprobaciones oficiales y tiene dos tareas medidas. No se debe enviar todavía: el Writeup conserva marcas [PENDING], faltan el hash final y el acceso del jurado al repositorio, y la puntuación medida es 0.0 en todas las ejecuciones.

| Requisito | Estado | Evidencia |
|---|---|---|
| Pruebas de regresión | Cumplido | 391 de 391 en Linux (a74b313, 30 de diciembre); 382 de 382 en Windows con la versión anterior |
| Candidato sin rechazos por tamaño | Cumplido solo en simulación | 0 de 390 peticiones; máximo 156,123 tokens por tarea simulada |
| `kit check` con cancelación y MCP | Cumplido en el candidato actual, a74b313 | 30 de diciembre: `kit_check_exit=0`; pasaron construcción, modelo, conexión, prueba de humo, MCP y cancelación |
| Al menos una tarea utilizable en `artifacts/` | Cumplido, con puntuación 0.0 | `kit artifacts`: «2 of 29 dev tasks usable»: `fire-test-validation-memo` (sin cuota antes de entregar, hecha con una versión anterior) y `data-center-site-model` (30 de diciembre, 6d76eb0; el verificador respondió `IFC_INVALID`). Las dos se hicieron con versiones anteriores a a74b313 |
| Alguna tarea con puntuación mayor que 0 | Pendiente | cuatro ejecuciones medidas, las cuatro con 0.0 |
| Segundo modelo | No medido | declarado como límite en el Writeup; sin cuota gratuita compatible |
| Writeup de 2,000 palabras o menos con 3 figuras | Borrador | `WRITEUP.md`; faltan los datos marcados [PENDING] |
| Inscripción en el concurso | Hecha | confirmada por la titular el 28 de diciembre; formulario con portada y enlaces listo, sin enviar |

Mezclar tareas de versiones distintas del código solo produce un aviso del kit, no un rechazo.

Pasa a GO cuando `kit check` y `kit artifacts` terminen bien en el commit final y haya al menos una tarea medida y utilizable. Una puntuación baja no invalida la entrada; un artefacto inventado, sí.

## Evaluación (Codespace)

1. Una vez al día: `bash docs/ple_submission/campaign/run_campaign.sh daily` (hace `kit check` si este código aún no lo pasó, y luego una tarea). El orden está en `TAREAS.md`.
2. Cambiar el Codespace a 4 núcleos y 16 GB. Consume las horas gratuitas al doble; parar si GitHub avisa de que se agotan.
3. Los 200,000 tokens diarios de Groq se recuperan de forma gradual en 24 horas; el script espera ese plazo, ejecuta una tarea y sube el resultado a GitHub.
4. No cambiar el código entre tareas: el script lo comprueba.
5. Pasar las filas de `ledger.tsv` a `runs.tsv`, añadir la clase de fallo tras leer cada ejecución, poner en `checks.json` el estado de `kit check` y `kit artifacts`, y regenerar figuras, informe y carpeta con `python docs/ple_submission/build_package.py --out "D:\HORUS IA\ENTREGA_KAGGLE"`.

## Commit final

1. El script ya guarda y sube `artifacts/` tras cada tarea; comprobarlo con `git status`.
2. `uv run python -m kit artifacts <repo>` debe terminar sin rechazos.
3. Copiar la salida de `git rev-parse HEAD` (40 caracteres) al inicio del Writeup.

## Kaggle (lo hace la persona titular de la cuenta)

1. Inscripción: hecha.
2. Dar acceso al repositorio: instalar la GitHub App `ple-submission` solo en `horus-ia`, y hacerlo público al cierre; o hacerlo público antes.
3. **New Writeup**: pegar `WRITEUP.md` sin la nota de borrador y sin ningún [PENDING].
4. Media Gallery: portada y las tres figuras, en PNG (`build_package.py` las crea en la carpeta de entrega).
5. Project Links: `https://github.com/dyann1984/horus-ia`.
6. Pulsar **Submit** y comprobar que aparece como enviado. Un borrador guardado no cuenta.
