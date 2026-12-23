# HORUS IA 8.0.0: auditoría y certificación

Fecha: 23 de diciembre de 2026. Rama: `v8-certification`. Código certificado y desplegado en Preview: `b0c5fe3`.

## Dictamen

- **GO** para revisar la versión en Preview.
- **NO-GO** para producción. Las inconsistencias de la primera prueba con Groq están corregidas y tienen pruebas con respuestas simuladas, pero falta repetirlas con Groq real, y falta probar entrada y salida con una cuenta real. Las dos cosas necesitan la sesión de HORUS del propietario.

Producción no se tocó.

PASS: comprobado aquí. PARTIAL: funciona con un límite que se indica. BLOCKED: no se pudo comprobar.

## Resultados

| Área | Estado | Evidencia |
|---|---|---|
| Suite de Python | PASS | 529 de 529, 32 archivos. Tras los últimos rótulos se repitieron las 15 de idioma |
| Tipos, pruebas unitarias web y compilación | PASS | `tsc` sin errores, 21 de 21, `next build` correcto |
| Navegador, escritorio y 360 px, compilación local | PASS | 117 correctas y 3 omitidas a propósito; tras los últimos rótulos se repitió el archivo de idiomas, que ahora incluye una prueba más |
| Integración continua en GitHub | PASS | Correcta en `e9288db`, que solo añade un arreglo de pruebas al código desplegado |
| Aspecto: 10 páginas y 5 pestañas, claro, oscuro y móvil | PASS | Sin errores de consola, respuestas fallidas, desbordes ni controles sin nombre |
| PTAH contra valores calculados a mano | PASS | 9 de 9; los 27 ejemplos se ejecutan sin puertas en falla |
| Entregables | PASS | Los 9 formatos descargados y abiertos con lectores ajenos a HORUS; el total coincide en PDF, DOCX, XLSX, CSV y JSON |
| Peticiones hostiles a la API | PASS | Encontraron dos errores 500, ya corregidos |
| Dependencias | PARTIAL | npm: 0 vulnerabilidades. Python: Pillow, CVE-2026-137940, sin corrección publicada. HORUS no abre imágenes |
| Preview, proyecto por la interfaz | PASS | Vivienda de 160 m²: $1,266,561, igual que en local; las nueve pestañas con contenido y sin desbordes |
| Preview, cálculos | PASS | 27 de 27 ejemplos sin puertas en falla; viga de 6 m con 12 kN/m: 54 kN·m; PHARAOH 135 de 135 en 1.2 s |
| Preview, entregables | PASS | Los 9 formatos con su huella SHA-256 correcta; el ZIP, además, con el botón real |
| Preview, escenarios y documentos | PASS | Comparación, búsqueda de alternativas y búsqueda en un documento |
| Español e inglés: 15 páginas, proyecto, consulta, 27 calculadoras, API y 9 formatos | PASS | Selector visible que se conserva; una prueba compara ambos idiomas y no admite textos iguales salvo nombres. Mismas cifras en los dos |
| Preview en inglés | PASS | Consulta de viga: 54 kN·m; los 9 formatos en inglés con su huella correcta |
| Respuestas limitadas a la evidencia del motor | PARTIAL | Con respuestas simuladas se retiran la malla de 40 elementos, EN 1991-1-5 y el veredicto de resistencia. Falta con Groq real |
| Permanecer en V8 al registrarse | PARTIAL | El registro ya envía la dirección de V8. Supabase la respeta solo si está en su lista de direcciones permitidas |
| Modelo de lenguaje real (Groq) | BLOCKED | `horus-ia-v8` no tiene clave. La Preview en `horus-ia-v7` tiene el modelo configurado y disponible, pero HORUS pide cuenta o código |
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

15. La IA podía afirmar una malla de 40 elementos cuando el motor usa 160, citar una norma ajena o dar por comprobada la resistencia. `amonra/claims.py` contrasta cada afirmación con lo que devolvió el motor, retira la que no tiene respaldo y lo dice. El resultado de una viga declara su alcance: sin sección, material y límite no hay veredicto de resistencia.
16. El correo de confirmación de cuenta no llevaba dirección de regreso, así que Supabase usaba su dirección general. Es la causa más probable de acabar en V7; la configuración de Supabase no se pudo ver desde aquí.

## Idiomas

Un solo catálogo, `amonra/locale`, sirve a la página y al servicio. Se edita ahí y se regenera con `python deploy/texts.py write`. El modelo recibe la orden de contestar en el idioma elegido. Los encargos y precios escritos en inglés se leen igual que en español. Quedan sin traducir a propósito marcas, nombres de fuentes y libros, y lo que escribe el usuario.

## Arquitectura

Navegador (Next.js 16, React 19, IndexedDB) → API FastAPI en una función de Vercel → motores de Python. `amonra/project` ejecuta los proyectos sin modelo de lenguaje. `amonra/chat.py` usa el modelo solo si hay clave, cuota y permiso; si no, responde con el motor y lo dice. Supabase es opcional.

## Despliegues

- **Dirección única: https://horus-ia-v8.vercel.app** (pide sesión de Vercel). Hoy apunta a la Preview con modelo y cuentas del proyecto `horus-ia-v7`. Cuando `horus-ia-v8` tenga sus variables se publica ahí y se mueve la dirección con `vercel alias set`. Las claves de V7 son de tipo sensible: Vercel no permite volver a leerlas, así que no se pueden copiar.
- Preview: https://horus-ia-v8-ewn259oq0-dyann1984s-projects.vercel.app (pide sesión de Vercel; sin modelo).
- Preview para probar el modelo: https://horus-ia-v7-i22t8cfyy-dyann1984s-projects.vercel.app (mismo código, en el proyecto `horus-ia-v7`, sin mover su alias).
- La integración de Vercel con GitHub falla al compilar esta rama porque la raíz del repositorio no contiene la web. El despliegue correcto sale de `deploy/stage.py`.

## Límites

- Anteproyecto de vivienda de 1 o 2 niveles, de 40 a 400 m². No sirve para construir sin un Director Responsable de Obra.
- Cerca del 30 % del costo de materiales usa precios supuestos, señalados y editables. El cable del alimentador cuesta lo mismo con cualquier calibre.
- El plan gratuito de Vercel es para uso no comercial.

## Para pasar a GO

1. En Supabase, Authentication, URL Configuration: añadir la dirección de V8 a Redirect URLs.
2. Entrar en HORUS en la Preview con modelo, para repetir con Groq real las consultas en ambos idiomas y probar la salida.
3. Añadir `GROQ_API_KEY`, `SUPABASE_URL` y `SUPABASE_ANON_KEY` a Preview de `horus-ia-v8`.
4. Autorizar el paso a producción.
