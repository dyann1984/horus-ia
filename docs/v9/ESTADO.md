# HORUS V9 AMON: estado y certificación

Fecha: 24 de diciembre de 2026. Rama `v9-amon`, versión 9.0.0, código desplegado `f705168`. Vista previa: https://horus-ia-v9.vercel.app

**Dictamen: NO-GO para producción.** No hay fallos críticos conocidos en lo comprobado, pero las cuentas con Supabase real y las respuestas con Groq real no se han probado: el proyecto de Vercel `horus-ia-v9` no tiene sus variables. Sin etiqueta `v9-stable`.

V7, V8, `main`, producción y la etiqueta `v8-stable` no se tocaron. Costo adicional: 0 USD.

## Comprobaciones

| Comprobación | Resultado |
|---|---|
| Python: motores, regresión matemática, seguridad, idiomas, entregables | 624 pruebas, 2 omitidas en local por no tener `ezdxf`. La última ejecución completa dio 2 fallos de textos sin traducir, corregidos y repetidos en su módulo (20 de 20). La integración continua, con `ezdxf`, pasa completa sobre `f705168` |
| Web: unitarias, tipos, construcción | 26 de 26, sin errores, correcta |
| Navegador contra la URL real | Escritorio: 66 pasan, 3 omitidas. Teléfono de 360 px: 62 pasan, 6 omitidas, 1 falló por el límite de peticiones al ejecutar las dos mitades desde la misma IP; repetida, 10 de 10 |
| Cuentas y aislamiento | Dos cuentas en navegador con el SQL real sobre PostgreSQL en memoria. **Con Supabase real: sin probar** |
| Respuestas del modelo | Modelo simulado, con pruebas de inyección. **Con Groq real: sin probar** |
| Seguridad | `pip-audit`, `bandit`, `npm audit` y búsqueda de secretos sin hallazgos nuevos. Excepción anterior: CVE-2026-137940 de Pillow |

## Qué añade V9

- Diseño nuevo de ANURYX SYSTEMS, claro y oscuro, de 360 px a escritorio.
- Diagramas de cargas, cortante, momento, deformada y esfuerzos en la sección.
- Generadores de obra, matriz de riesgos con efecto calculado en costo y plazo, y reserva sugerida.
- Comparación de escenarios en PDF y Excel, con cada alternativa recalculada.
- Español e inglés en interfaz, respuestas, informes, errores y página 404.
- Proyectos en la cuenta y AMON, director de proyecto que propone y no calcula.

## Límites

- AMON comprueba que cada número que escribe el modelo exista en el cálculo o en lo que dijo la persona. No puede garantizar que lo haya puesto junto a la palabra correcta; por eso las tablas del motor van siempre al lado.
- Si hay documentos adjuntos, el modelo puede citar cifras de ellos. No tiene herramienta para proponer cambios.
- La conversación con AMON se queda en el navegador; no viaja con el proyecto.
- Los cortes no dibujan la escalera. Fachadas y cortes no incluyen pretiles, tinaco ni acabados.
- El unifilar propone circuitos; no reparte fases ni define la puesta a tierra.
- El flujo de efectivo no incluye anticipos, plazos de pago ni IVA.
- Sin análisis de sismo ni de viento: HORUS lo declara y no afirma que la estructura sea segura.
- Varios precios son valores de partida de HORUS sin fuente publicada; el informe los marca uno por uno.

## Para llegar a GO

1. **Supabase**, el mismo proyecto de V8: revisar el espacio libre, pegar `deploy/supabase-v9.sql` en SQL Editor y ejecutar. Solo añade; una prueba compara las tablas, permisos y funciones de V8 antes y después. En Authentication, URL Configuration, añadir `https://horus-ia-v9.vercel.app/**`.
2. **Vercel**, proyecto `horus-ia-v9`: `SUPABASE_URL`, `SUPABASE_ANON_KEY` (la clave pública, nunca la de servicio) y `GROQ_API_KEY`. Volver a desplegar.
3. Probar con cuentas reales: acceso, sincronización, aislamiento entre dos cuentas y hasta diez consultas a Groq.

## Cómo se despliega

`python deploy/stage.py <carpeta>`, y dentro de ella `vercel deploy --target preview` con `VERCEL_PREVIEW_FEEDBACK_ENABLED=0` (la barra de comentarios de Vercel choca con la política de contenido) y `HORUS_COMMIT`. Después `vercel alias set <despliegue> horus-ia-v9.vercel.app`. En `vercel.json`, `v9-amon` está desactivada a propósito para que no se construya dentro del proyecto de V8, que comparte el repositorio.
