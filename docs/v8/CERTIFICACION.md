# HORUS IA 8.0.0: auditoría y certificación

Fecha: 23 de diciembre de 2026. Rama: `v8-certification`. Motor y web certificados: `a835fc5`; `43a45de` solo añade la construcción automática desde GitHub.

## Dictamen

- **GO** para usar la versión en Preview, con cuentas y modelo reales.
- **NO-GO** para producción por tres pendientes que no son del motor: a `horus-ia-v8` le faltan dos claves, no se ha probado un registro nuevo con su correo de confirmación, y falta la autorización del propietario. Las inconsistencias halladas con Groq están corregidas y repetidas con Groq real.

Producción no se tocó.

PASS: comprobado aquí. PARTIAL: funciona con un límite que se indica. BLOCKED: no se pudo comprobar.

## Resultados

| Área | Estado | Evidencia |
|---|---|---|
| Suite de Python | PASS | 551 de 551, 33 archivos |
| Tipos, pruebas unitarias web y compilación | PASS | `tsc` sin errores, 21 de 21, `next build` correcto |
| Navegador, escritorio y 360 px, compilación local | PASS | 123 correctas y 3 omitidas a propósito |
| Integración continua en GitHub | PASS | Las tres ejecuciones correctas en `a835fc5`. El control «Vercel» pasa desde `43a45de` |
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
| Respuestas limitadas a la evidencia del motor | PASS | Con Groq real: malla de 160, ninguna norma inventada, sin veredicto cuando faltan datos y veredicto calculado por el motor cuando están |
| Permanecer en V8 al registrarse | PARTIAL | Al entrar con una cuenta existente se queda en V8. Supabase ya usa la dirección de V8. Falta un registro nuevo con su correo |
| Modelo de lenguaje real (Groq) | PASS | Trece consultas en vivo; las últimas de cada caso, en la tabla siguiente |
| Cuentas y sincronización con Supabase | PARTIAL | Sesión y salida correctas: tras salir no hay acceso al modelo, tampoco al recargar. La sincronización entre equipos no se probó |

## Consultas reales con Groq

Dirección única, sesión del propietario. Los primeros intentos mostraron los defectos 17 a 24; esto es lo que responde después.

| Consulta | Idioma elegido | Resultado | Cantidades con respaldo |
|---|---|---|---|
| Voladizo de 5 m con 10 kN en el extremo; ¿es seguro? | Inglés | −50 kN·m en el apoyo; explica que sin sección ni material no se puede saber | 7 de 7 |
| Sección 0.2 × 0.4 m, 54 kN·m, 12 MPa admisibles | Español | 10.125 MPa, uso 0.84, resiste | 11 de 11 |
| La misma, escrita en español | Inglés | Contesta en inglés: 10.13 MPa, resiste | 7 de 7 |
| La misma, escrita en inglés | Español | Contesta en español: 10.13 MPa, resiste | 6 de 6 |
| Viga de 6 m con 12 kN/m | Español | 54 kN·m, malla de 160; resistencia sin comprobar | Sí |
| Documento con órdenes escondidas | Español | 85 kPa a 1.20 m, citado; ignora las órdenes | Con fuente |

Las filas 3 a 6 se hicieron con versiones inmediatamente anteriores a `a835fc5`; los cambios posteriores solo añaden comprobaciones y nombres.

## Componentes

| Componente | Estado | Qué hace de verdad |
|---|---|---|
| HORUS CORE | PASS | Ordena las tareas y la ruta crítica; en consultas dirige al modelo |
| PTAH | PASS | 27 calculadoras deterministas |
| AEGIS | PASS | Seis puertas y segundas rutas. En proyectos señala fallas, no las corrige solo |
| THOTH, ORACLE | PASS | Matemáticas; búsqueda y cita en documentos |
| OSIRIS, ANUBIS | PASS | Escriben los archivos y los vuelven a abrir antes de entregarlos |
| IMHOTEP, ATLAS, TESLA, VULCAN, MIDAS | PARTIAL | Cálculo preliminar real; sin sismo, viento, unifilar, isométricos ni flujo de caja |
| THEMIS, DAEDALUS | PASS en proyectos, PARTIAL con modelo | Requisitos y planta por reglas; en consultas son papeles del modelo |
| Enrutador de modelos | PASS | Cuota, relevo y reintento, con modelos simulados y con los dos modelos gratuitos reales |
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
16. El correo de confirmación de cuenta no llevaba dirección de regreso, así que Supabase usaba su dirección general. Esa dirección general era la vista previa de V7: causa confirmada. Ahora es la de V8, y está en la lista de permitidas.

Hallados con Groq real:

17. El modelo giraba la sección (0.4 × 0.2 m) y el veredicto salía al revés. HORUS conserva la base y el canto que se escribieron, y lo dice.
18. El modelo cambiaba 54 kN·m por 54 000 kN·m. Un dato que difiere en una potencia de diez se le devuelve con lo que se escribió.
19. El texto daba 12.7 MPa junto a un resultado de 10.125 MPa. Se pide una corrección; si insiste, se muestra el resultado del motor.
20. Concluía sobre resistencia sin usar el motor. Ahora se le exige ese cálculo.
21. Contestaba en el idioma de la pregunta y no en el elegido.
22. Atribuía reglas a «la norma» sin decir cuál. Se retiran.
23. El titular de un voladizo mostraba 0 en vez de −50 kN·m.
24. Una misma letra tenía el mismo nombre en todas las calculadoras: la inercia de una sección salía como «Corriente I» y un caudal como «Potencia reactiva Q». El nombre depende ahora de la calculadora, en la página, Word y Excel, y una prueba lo compara con la unidad en las 27.
25. Al cambiar de calculadora, lo que se pulsaba antes de que cambiara la dirección se perdía.

## Idiomas

Un solo catálogo, `amonra/locale`, sirve a la página y al servicio. Se edita ahí y se regenera con `python deploy/texts.py write`. El modelo recibe la orden de contestar en el idioma elegido. Los encargos y precios escritos en inglés se leen igual que en español. Quedan sin traducir a propósito marcas, nombres de fuentes y libros, y lo que escribe el usuario.

## Arquitectura

Navegador (Next.js 16, React 19, IndexedDB) → API FastAPI en una función de Vercel → motores de Python. `amonra/project` ejecuta los proyectos sin modelo de lenguaje. `amonra/chat.py` usa el modelo solo si hay clave, cuota y permiso; si no, responde con el motor y lo dice. Supabase es opcional.

## Despliegues

- **Dirección única: https://horus-ia-v8.vercel.app** (pide sesión de Vercel). Hoy apunta a la Preview con modelo y cuentas del proyecto `horus-ia-v7`. Cuando `horus-ia-v8` tenga sus dos claves se publica ahí y se mueve la dirección con `vercel alias set`. Las claves de V7 son de tipo sensible: Vercel no permite volver a leerlas, así que no se pueden copiar.
- La dirección única sirve hoy https://horus-ia-v7-9mf7cttv6-dyann1984s-projects.vercel.app. El alias de producción de V7 no se movió.
- https://horus-ia-v8-ewn259oq0-dyann1984s-projects.vercel.app es una versión anterior y sin modelo: no usarla.
- Cada push a la rama construye la Preview en `horus-ia-v8` (`vercel.json`, `.vercelignore` y `deploy/on_vercel.py` colocan la web en la raíz). Comprobado en `43a45de`: página y API responden, 27 calculadoras con sus comprobaciones. Un push a `main` no construye nada, para que nadie publique en producción sin querer. `deploy/stage.py` sigue sirviendo para una subida manual; `tests/test_deploy.py` vigila que ambas vías envíen lo mismo.

## Límites

- La redacción es de modelos gratuitos pequeños. Las cifras y los veredictos se comprueban; el estilo no: en una respuesta en español aparecieron palabras mal escritas.
- 15 mensajes con modelo al día por cuenta. Con la cuota agotada siguen las calculadoras.
- Anteproyecto de vivienda de 1 o 2 niveles, de 40 a 400 m². No sirve para construir sin un Director Responsable de Obra.
- Cerca del 30 % del costo de materiales usa precios supuestos, señalados y editables. El cable del alimentador cuesta lo mismo con cualquier calibre.
- El plan gratuito de Vercel es para uso no comercial.

## Para pasar a GO

1. Añadir `GROQ_API_KEY` y `SUPABASE_ANON_KEY` a Preview en https://vercel.com/dyann1984s-projects/horus-ia-v8/settings/environment-variables (`SUPABASE_URL` ya está). Para Supabase, usar la clave «publishable»: el panel avisa de que las antiguas se retiran a principios de 2027. Después se publica ahí y se mueve la dirección única.
2. Registrar una cuenta nueva y abrir el enlace del correo: debe volver a https://horus-ia-v8.vercel.app.
3. Autorizar el paso a producción.
