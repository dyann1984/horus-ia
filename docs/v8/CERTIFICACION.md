# HORUS IA 8.0.0: auditoría y certificación

Fecha: 23 de diciembre de 2026. Rama: `v8-certification`. Código certificado y desplegado en Preview: `ea8ac85`.

## Dictamen

- **GO** para revisar la versión en Preview.
- **NO-GO** para producción. Falta probar la URL de Preview desde el navegador y hacer inferencia real con el modelo de lenguaje. Las dos cosas necesitan el acceso del propietario.

Producción no se tocó.

PASS: comprobado aquí. PARTIAL: funciona con un límite que se indica. BLOCKED: no se pudo comprobar.

## Resultados

| Área | Estado | Evidencia |
|---|---|---|
| Suite de Python | PASS | 500 de 500, 30 archivos |
| Tipos, pruebas unitarias web y compilación | PASS | `tsc` sin errores, 18 de 18, `next build` correcto |
| Navegador, escritorio y 360 px, compilación local | PASS | 79 correctas; 1 omitida en móvil a propósito |
| Integración continua en GitHub | PASS | Correcta en `ea8ac85` |
| Aspecto: 10 páginas y 5 pestañas, claro, oscuro y móvil | PASS | Sin errores de consola, respuestas fallidas, desbordes ni controles sin nombre |
| PTAH contra valores calculados a mano | PASS | 9 de 9; los 27 ejemplos se ejecutan sin puertas en falla |
| Entregables | PASS | Los 9 formatos descargados y abiertos con lectores ajenos a HORUS; el total coincide en PDF, DOCX, XLSX, CSV y JSON |
| Peticiones hostiles a la API | PASS | Encontraron dos errores 500, ya corregidos |
| Dependencias | PARTIAL | npm: 0 vulnerabilidades. Python: Pillow, CVE-2026-137940, sin corrección publicada. HORUS no abre imágenes |
| Despliegue en Preview | PARTIAL | Vercel lo da por listo; la página no se abrió porque pide sesión |
| Modelo de lenguaje real (Groq) | BLOCKED | `horus-ia-v8` no tiene clave. En `horus-ia-v7` la hay, pero pide sesión de Vercel y cuenta o código de HORUS |
| Cuentas y sincronización con Supabase | BLOCKED | Mismo motivo |

## Componentes

| Componente | Estado | Qué hace de verdad |
|---|---|---|
| HORUS CORE | PASS en proyectos, BLOCKED con modelo | Ordena las tareas y la ruta crítica; en consultas dirige al modelo |
| PTAH | PASS | 27 calculadoras deterministas |
| AEGIS | PASS | Seis puertas y segundas rutas. En proyectos señala fallas, no las corrige solo |
| THOTH, ORACLE | PASS | Matemáticas; búsqueda y cita en documentos |
| OSIRIS, ANUBIS | PASS | Escriben los archivos y los vuelven a abrir antes de entregarlos |
| IMHOTEP, ATLAS, TESLA, VULCAN, MIDAS | PARTIAL | Cálculo preliminar real; sin sismo, viento, unifilar, isométricos ni flujo de caja |
| THEMIS, DAEDALUS | PASS en proyectos, BLOCKED con modelo | Requisitos y planta por reglas; en consultas son papeles del modelo |
| Enrutador de modelos | PARTIAL | Probado con modelos simulados: cuota, relevo y reintento |
| Herramientas MCP | PARTIAL | Probadas con un servidor simulado |
| Proyectos, Scenario Lab, Centro de operaciones | PASS | Cálculo real en el servidor |
| Persistencia | PARTIAL | Los proyectos viven en el navegador y se respaldan en JSON; el historial del servidor es temporal |

Las doce tareas de un proyecto son deterministas y van en secuencia. No son agentes autónomos con modelo.

## Errores corregidos

Todos en código de V8. Salvo los tres últimos, que son de presentación, cada uno tiene prueba de regresión.

1. Un proyecto iniciado antes de terminar de leer los guardados se perdía y la página quedaba en «Calculando…» para siempre. Salió como fallo intermitente y se reprodujo de forma fija.
2. Una conexión en silencio esperaba sin fin. Ahora se explica y se puede repetir.
3. La flecha de losa maciza comparaba solo la parte inmediata con el límite total. Ahora usa inercia efectiva y carga sostenida.
4. El interruptor podía ser de 55 A o quedar por encima de lo que admite el conductor.
5. La superficie del terreno se leía como construida.
6. «No quiero losa maciza» se leía como petición.
7. El presupuesto se perdía en algunas frases.
8. «Un baño y medio» se quedaba en uno sin avisar.
9. Una ampliación se calculaba como casa nueva. Ahora se rechaza con explicación.
10. Una fecha imposible o caracteres de control en el nombre daban error 500.
11. Faltaba el paquete ZIP con manifiesto SHA-256.
12. Los errores de documentos salían en inglés.
13. La web se anunciaba como 7.1.0 y Arena no mencionaba V8.
14. En móvil el botón de enviar caía a otra línea; en el programa se encimaban dos rótulos.

## Arquitectura

Navegador (Next.js 16, React 19, IndexedDB) → API FastAPI en una función de Vercel → motores de Python. `amonra/project` ejecuta los proyectos sin modelo de lenguaje. `amonra/chat.py` usa el modelo solo si hay clave, cuota y permiso; si no, responde con el motor y lo dice. Supabase es opcional.

## Despliegues

- Preview: https://horus-ia-v8-5fxb270kc-dyann1984s-projects.vercel.app (pide sesión de Vercel; sin modelo).
- Preview para probar el modelo: https://horus-ia-v7-w1wdibmcr-dyann1984s-projects.vercel.app (mismo código, en el proyecto `horus-ia-v7`, sin mover su alias).
- La integración de Vercel con GitHub falla al compilar esta rama porque la raíz del repositorio no contiene la web. El despliegue correcto sale de `deploy/stage.py`.

## Límites

- Anteproyecto de vivienda de 1 o 2 niveles, de 40 a 400 m². No sirve para construir sin un Director Responsable de Obra.
- Cerca del 30 % del costo de materiales usa precios supuestos, señalados y editables. El cable del alimentador cuesta lo mismo con cualquier calibre.
- El plan gratuito de Vercel es para uso no comercial.

## Para pasar a GO

1. Iniciar sesión en Vercel y recorrer la Preview: proyecto, escenarios, API y descargas.
2. Entrar en HORUS con cuenta o código y hacer consultas reales dentro de la cuota gratuita.
3. Autorizar el paso a producción.
