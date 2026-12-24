# HORUS V9 AMON: estado

Fecha: 23 de diciembre de 2026. Rama `v9-amon`, versión 9.0.0. **Todavía no hay dictamen GO ni etiqueta `v9-stable`**: nada de V9 se ha desplegado ni probado con Vercel, Supabase o Groq reales.

V7, V8, `main` y la etiqueta `v8-stable` no se tocaron.

## Etapas

| Etapa | Estado | Evidencia | Falta |
|---|---|---|---|
| 1. Referencia y orden | Código PASS | 11 proyectos y 2 rechazos de V8 fijados desde el código de `v8-stable`: cifras idénticas. `chat.py` dividido y registro de módulos sin editar ninguna prueba de V8 | Proyecto de Vercel `horus-ia-v9` |
| 2. Proyectos en la cuenta | Código PASS | Dos equipos y dos cuentas en un navegador real, con el SQL real sobre PostgreSQL en memoria: mismo total, 404 para otra cuenta, sin conexión no se pierde nada y los conflictos conservan las dos copias | Aplicar `deploy/supabase-v9.sql` y repetirlo con Supabase real |
| 3. AMON | Código PASS | 47 peticiones en dos idiomas: ninguna crea una versión ni da una cifra ajena al motor. Un documento con órdenes no cambia nada. Modelo simulado | Hasta diez consultas con Groq real |
| 4. Módulos nuevos | PASS | El flujo suma el presupuesto al centavo en los 11 proyectos; los DXF se abren con `ezdxf` y miden lo mismo que la planta | |
| 5. Certificación | BLOCKED | | Un despliegue |

Pruebas: 593 de Python, 26 unitarias de la web y las de navegador en escritorio y 360 px. En las pruebas de V8 solo cambió, en la etapa 4, el número de tareas que se espera en pantalla: de 12 a 15.

## Límites

- AMON comprueba que cada número que escribe el modelo exista en el cálculo o en lo que dijo la persona. No puede garantizar que lo haya puesto junto a la palabra correcta; por eso las tablas del motor van siempre al lado.
- Si hay documentos adjuntos, el modelo puede citar cifras de ellos. No tiene herramienta para proponer cambios.
- La conversación con AMON se queda en el navegador; no viaja con el proyecto.
- Los cortes no dibujan la escalera. Fachadas y cortes no incluyen pretiles, tinaco ni acabados.
- El unifilar propone circuitos; no reparte fases ni define la puesta a tierra.
- El flujo de efectivo no incluye anticipos, plazos de pago ni IVA.
- Sin análisis de sismo ni de viento.

## Para desplegar

1. **Supabase**, el mismo proyecto de V8: SQL Editor, pegar `deploy/supabase-v9.sql` y ejecutar. Solo añade; una prueba compara las tablas, permisos y funciones de V8 antes y después. Antes hay que revisar el espacio libre. En Authentication, URL Configuration, añadir `https://horus-ia-v9.vercel.app/**` a las direcciones permitidas.
2. **Vercel**: proyecto nuevo `horus-ia-v9` desde este repositorio, plan gratuito. Variables: `SUPABASE_URL`, `SUPABASE_ANON_KEY` (la clave pública, nunca la de servicio) y `GROQ_API_KEY`.
3. En `vercel.json`, `v9-amon` está desactivada a propósito para que no se construya dentro del proyecto de V8, que comparte el repositorio. Se activa junto con una condición que limite la construcción a `horus-ia-v9`.

Sin el paso 1, V9 funciona igual y guarda los proyectos en el navegador. Sin `GROQ_API_KEY`, AMON atiende por reglas cambios, metas de costo o tiempo y lecturas del proyecto.
