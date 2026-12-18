# MISIÓN 006 — Consulta, Codespaces y optimización de HORUS — Informe

Fecha: 18-12-2026 · Presupuesto: 0 USD · Gasto real: **0 USD**. No se crearon recursos, no se contrató nada, no se publicó código y no se hizo ningún envío a Kaggle.

## 1. Consulta a los organizadores

- **Texto:** ampliado según lo pedido. Solicita acceso patrocinado a (a) los modelos `google-cloud`, (b) el juez y (c) infraestructura Linux con Docker para participantes independientes, y mantiene seis preguntas de planificación. Está en `docs/CONSULTA_ORGANIZADORES_EN.md`.
- **Estado: NO ENVIADA.** Claude in Chrome no estaba conectado. En el navegador integrado de la app, la ventana de redacción de Gmail quedó con el destinatario y el asunto, pero el cuerpo no se rellenó: Gmail lo dirigió a su asistente de escritura. Después, la pestaña pasó a una página de verificación de identidad de la cuenta de Google, que corresponde a la titular de la cuenta. No se pulsó «Enviar».

## 2. GitHub Codespaces (sin crear recursos)

| Aspecto | Dato (documentación de GitHub) | Requisito PLE |
|---|---|---|
| Cuota gratuita, cuenta personal | 120 horas-núcleo y 15 GB-mes al mes; sin método de pago, el uso se bloquea al agotarse | Unas 174 h de tareas, más imágenes de mundo |
| Máquina de 2 núcleos | 8 GB de RAM, 32 GB de disco, unas 60 h al mes | 4–6 CPU y hasta 16,25 GB por hueco |
| Máquina de 4 núcleos | 16 GB de RAM, unas 30 h al mes | Sirve solo para tareas de 2 CPU (más 2 de serve) |
| Docker | Se puede habilitar en el dev container; hay informes de usuarios con discos útiles menores que los anunciados | 10 GB base más unos 17 GB por mundo, al límite de 32 GB |
| Código | Exige un repositorio en GitHub (privado) | Subir código requiere autorización |
| Modelo y juez | No los resuelve: siguen siendo Vertex de pago o un modelo propio sin valor de entrega | — |

**Dictamen: NO-GO para la evaluación oficial.** Como mucho permitiría un `kit check` sin modelo (`--no-smoke` no da «ready to submit») o pruebas aisladas. Las horas no alcanzan para las 29 tareas, y el bloqueo de fondo (un modelo `google-cloud` de pago) sigue en pie.

## 3. Optimización de HORUS

### 3.1 Reducción de tokens (medida)

`bench/token_audit.py` mide lo que HORUS envía al modelo aparte de la tarea. Los tokens se estiman como caracteres/4: es una aproximación, no un tokenizador.

| Elemento | Antes | Después |
|---|---|---|
| Políticas de las etapas | 2.079 caracteres | igual |
| Herramientas del ejecutor | 2.191 caracteres | igual |
| Especificación de `ptah_calc` con los cinco roles | 6.153 caracteres | 6.315 (+162 por la opción `detail`) |
| **Respuesta de `ptah_calc`**, 5 cálculos típicos | **19.371 caracteres** | **7.939 (−59 %)** |

La respuesta de cada herramienta se reenvía en todos los turnos siguientes de la conversación, así que ahí está el ahorro relevante: unas 700 palabras-token menos por llamada y por turno. La vista compacta, que es la predeterminada:
- conserva todas las salidas, la fórmula, las referencias, los supuestos, la validez, la incertidumbre, los avisos y todo lo que **no** pasa (comprobaciones, verificaciones cruzadas y hallazgos de los gates);
- resume lo que pasa con un recuento;
- elimina el eco de las entradas del propio modelo y los duplicados SI.

El veredicto no cambia. `detail: "full"` devuelve el registro completo.

### 3.2 Validación de entregables (GATE 6 ampliado)

**Carencia encontrada:** OSIRIS solo revisaba los archivos escritos con `write_file`/`edit_file`. Los entregables reales de PLE (docx, xlsx, IFC, zip) se generan con scripts de bash, así que **nunca se revisaban**.

**Corrección:** un descubrimiento acotado y de solo lectura (`find -mmin`, máximo 200 archivos, sin escribir marcadores en el contenedor) localiza los archivos de tipo entregable modificados durante la tarea.

**Nuevo validador `ptah/deliverables.py`** (solo biblioteca estándar):

| Formato | Qué comprueba |
|---|---|
| zip, docx, xlsx | Que el archivo comprimido sea válido (CRC); rutas inseguras (`..`, absolutas); protección contra bombas de descompresión; partes obligatorias |
| docx | XML bien formado, texto no vacío, texto de relleno (`TODO`, `[insert …]`) |
| xlsx | Celdas de error (`#REF!`, `#DIV/0!`…) → FAIL. **Fórmulas sin valor en caché** → UNKNOWN: openpyxl no guarda valores, y un lector que use valores en caché ve esas celdas vacías. |
| IFC | Envoltorio ISO-10303-21, `FILE_SCHEMA`, identificadores únicos, sin referencias a entidades inexistentes, exactamente un `IFCPROJECT` |
| pdf | Cabecera y marcador `%%EOF` |

**Error propio corregido:** la expresión de texto de relleno no detectaba `[insert …]`, porque `\b` no coincide antes de `[`. Lo encontró la prueba nueva.

### 3.3 Eficiencia computacional

- **Anillo:** el segundo método de la sección anular bajó de 400 a 160 paneles de Simpson. El error medido es 1,7·10⁻⁸ frente a la tolerancia de 10⁻⁷, y el tiempo pasó de unos 3,2 a unos 2,2 ms.
- **Defecto propio detectado por la auditoría de compatibilidad:** una edición hecha con PowerShell había dejado un BOM UTF-8 en `ptah/oracle.py`. Está eliminado y se buscaron otros en todo el repositorio (no había más).

## 4. Pruebas independientes

| Batería | Resultado |
|---|---|
| Suite | **200/200**: las 186 de MAAT, más 13 de entregables y 1 de vista completa. Una prueba de integración pasó de comprobar el formato completo al compacto. |
| Laboratorio MAAT (la validación MAAT ya es solo regresión) | 18/18; fallos inyectados 12/12; fuzzing con 34.945 llamadas y 0 defectos; regresiones frente a PTAH: ninguna |
| Harness frente a KHEPRI-1 (`run_bench.py`) | sin indicadores de regresión; router 14/16 y APU 2/2, sin cambios; pico 61,3 MB |
| Compatibilidad con Python 3.12 (estática) | 44 archivos, `ok: true` |

## 5. Limitaciones

1. **Tokens:** la reducción está medida en caracteres. Su efecto en coste y puntuación con un modelo real no se ha medido.
2. **Descubrimiento:** depende de que los relojes de modificación sean fiables y excluye `/tmp`, `/opt`, `/home` y `/root`. Un entregable guardado ahí solo se revisa si se escribió con `write_file`.
3. **Alcance de GATE 6:** comprueba la estructura, no el contenido de ingeniería, ni el esquema IFC completo (que necesitaría IfcOpenShell). Tampoco recalcula fórmulas de Excel.
4. **Consulta:** sigue sin enviarse.

## 6. Dictamen

| Ámbito | Dictamen |
|---|---|
| Consulta a los organizadores | **Pendiente**: la verificación de cuenta y el envío corresponden a ANURYX |
| GitHub Codespaces para la evaluación oficial | **NO-GO** |
| Optimización (tokens, GATE 6, eficiencia) | **GO**: 200/200, sin regresiones |
| Envío a la competición | **NO-GO**: sin `artifacts/` oficiales |
