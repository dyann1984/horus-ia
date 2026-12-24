# HORUS V9 AMON: arquitectura y hoja de ruta

Estado (23 de diciembre de 2026): las etapas 1 a 4 están programadas y probadas en la rama `v9-amon`. Falta desplegar y certificar con servicios reales; ver [ESTADO.md](ESTADO.md). Este documento conserva el diseño original.

## Qué cambia

V8 calcula bien, pero sus dos mitades no se hablan: el proyecto se ejecuta sin modelo de lenguaje, y la consulta usa el modelo sin conocer el proyecto. Además, los proyectos solo viven en un navegador.

En V9 el proyecto es el centro. Vive en la cuenta de la persona, se modifica conversando y crece por especialidades. **AMON** es quien dirige: entiende lo que se pide, propone un cambio y se lo pasa al motor. Nunca calcula ni guarda por su cuenta.

## Reglas que no cambian

1. Toda cifra sale del motor (PTAH) y pasa por AEGIS. El modelo redacta y propone.
2. Sin modelo, sin cuota o sin cuenta, HORUS sigue calculando y entregando.
3. 0 USD: solo planes gratuitos, sin tarjeta y sin activar créditos.
4. V7 y V8 no se tocan. Un proyecto de V8 da las mismas cifras en V9 o se explica por qué no.

## De dónde se parte

| Pieza de V8 | Cómo está | Qué limita |
|---|---|---|
| `amonra/project/run.py` | `execute()` hace doce tareas en orden fijo | Añadir una especialidad obliga a tocar esa función |
| `web/lib/projects.ts` | Guarda en IndexedDB, hasta 40 versiones por proyecto | No hay copia en la cuenta ni otro equipo |
| `amonra/chat.py` | 1,186 líneas: enrutador, herramientas, correcciones y respuesta | No recibe el proyecto; cuesta cambiarlo sin riesgo |
| `amonra/project/scenarios.py` | Compara y busca alternativas con ejecuciones completas | Solo se usa desde Scenario Lab |
| `deploy/supabase.sql` | Conversaciones y cuota, con seguridad por fila | No hay tabla de proyectos |
| `amonra/claims.py` | Retira lo que el motor no respalda | Se conserva tal cual |

## Arquitectura

```
Navegador ── proyecto (copia local) ── conversación del proyecto
     │
API FastAPI (misma función de Vercel)
     ├─ AMON        petición → propuesta de cambio → confirmación de la persona
     ├─ Proyecto    grafo de especialidades → PTAH → AEGIS → entregables (ANUBIS, OSIRIS)
     └─ Cuentas     proyectos, versiones, conversaciones y cuota
     │
Supabase (seguridad por fila)        Groq (opcional)
```

### 1. Proyectos en la cuenta

- Tabla `projects`: identificador, dueño, nombre, especificación, origen de cada dato, avance, número de versión y fecha.
- Tabla `project_versions`: especificación, nota y resumen de cada versión.
- **No se guardan los resultados completos.** Se calculan de nuevo al abrir, como ya hace la importación de JSON: solo se confía en la especificación. Así ocupan poco y nadie puede guardar una cifra falsa.
- El navegador conserva su copia y funciona sin conexión con la cuenta. Si dos equipos cambiaron la misma versión, se guardan ambas y la persona elige; nunca se sobrescribe en silencio.
- Mismas reglas que `conversations`: cada fila es de su dueño, con un máximo por persona.

### 2. AMON, el director

- Recibe un resumen corto del proyecto y tres herramientas: leer una parte del resultado, proponer un cambio y buscar alternativas.
- Un cambio solo puede usar los campos que ya admite `scenarios.CHANGES`, y el motor lo valida.
- Se ejecuta como escenario y se muestra antes y después: costo, plazo y alertas. La versión nueva se crea cuando la persona acepta.
- «Baja el costo 10 %» no lo resuelve el modelo: llama a `scenarios.search`, que prueba las combinaciones una a una.
- Un documento adjunto nunca puede proponer cambios. Solo la persona.

### 3. Especialidades como módulos

`execute()` pasa a recorrer un registro. Cada módulo declara qué necesita, qué entrega, qué comprueba y qué dibuja. El orden sale de esas dependencias. Los primeros módulos nuevos usan datos que V8 ya calcula:

| Módulo | Parte de | Entrega |
|---|---|---|
| Flujo de efectivo | Presupuesto y programa | Gasto por semana y curva acumulada |
| Unifilar | Cargas, alimentador e interruptor | SVG y DXF |
| Fachadas y cortes | Planta, muros y vanos | SVG y DXF |

Sismo y viento quedan fuera de V9 salvo decisión expresa: exigen elegir un reglamento, tener su texto y que un ingeniero revise los casos de referencia.

### 4. Separación de `chat.py`

Se divide en enrutador, herramientas, revisión y respuesta, sin cambiar su comportamiento. Es condición para añadir AMON, y las pruebas actuales deben pasar sin editarse.

## Entorno y costo

| Recurso | Decisión | Límite conocido |
|---|---|---|
| GitHub | Rama `v9-amon` con integración continua | Sin costo nuevo |
| Vercel | Proyecto propio, `horus-ia-v9`, en la etapa 1. Hasta entonces la rama no construye nada: usaría el proyecto y las claves de V8 | El plan gratuito es para uso no comercial |
| Supabase | El mismo proyecto `horus-ia`. Solo se añaden tablas; no se cambia ni se borra ninguna de V8 | Hay que revisar el espacio libre antes de aplicar cada cambio |
| Groq | Mismos modelos gratuitos | Medido el 22 de diciembre: 100 peticiones al día por modelo. En la certificación de V8, una pregunta con cálculo gastó de 6,000 a 13,000 tokens. Con la misma cuenta, V8 y V9 comparten cuota |

Las pruebas usan modelos simulados y Postgres en memoria. Groq real se reserva para el cierre de cada etapa, con un máximo de diez consultas.

## Hoja de ruta

Cada etapa termina con su criterio cumplido y una etiqueta. No se empieza la siguiente antes.

| Etapa | Contenido | Termina cuando |
|---|---|---|
| 0. Base | Rama, integración continua, protección de V8 y este documento | La integración continua pasa en `v9-amon` |
| 1. Referencia y orden | Cifras de V8 fijadas como prueba en varios proyectos; `chat.py` dividido; registro de módulos; proyecto de Vercel propio | Los proyectos de referencia dan cifras idénticas a V8 y las pruebas de V8 pasan sin editarse |
| 2. Proyectos en la cuenta | Tablas, sincronización y conflictos | Un proyecto creado en un equipo se abre en otro con el mismo total; otra cuenta recibe 404; sin conexión no se pierde nada |
| 3. AMON | Conversación dentro del proyecto, propuestas y confirmación | En un conjunto propio de peticiones en los dos idiomas, ninguna crea una versión sin confirmar ni muestra una cifra ajena al motor; los documentos con órdenes no cambian nada |
| 4. Módulos nuevos | Flujo de efectivo, unifilar, fachadas y cortes | El flujo suma lo mismo que el presupuesto; los DXF se abren con un lector ajeno a HORUS y sus medidas coinciden con la planta |
| 5. Certificación | Igual que V8, más lo nuevo | Dictamen GO y etiqueta `v9-stable` |

Orden recomendado: el de la tabla. La etapa 2 va antes que AMON porque resuelve la pérdida de proyectos, que hoy es el mayor riesgo para quien usa HORUS, y no depende de la cuota del modelo.

## Riesgos

| Riesgo | Qué se hace |
|---|---|
| La cuota gratuita no alcanza para conversar sobre proyectos | Resumen corto del proyecto, lo resoluble por reglas no gasta modelo, y todo cambio puede hacerse también con el formulario |
| Al dividir código cambian cifras | Primero las referencias de V8, después los cambios |
| Un cambio en Supabase afecta a V8 | Solo tablas nuevas, probadas antes en memoria, con respaldo |
| El modelo gratuito se retira o cambia | El enrutador ya admite relevo; sin modelo queda el motor |

## Decisiones que son del propietario

1. Crear el proyecto gratuito `horus-ia-v9` en Vercel (etapa 1).
2. Aplicar las tablas nuevas en el Supabase que usa V8 (etapa 2).
3. Si HORUS se va a vender: el plan gratuito de Vercel no lo permite, y habría que elegir otro alojamiento.

## Volver a V8

Etiqueta `v8-stable`, rama `respaldo-v8-estable-d5f4810` y despliegue https://horus-ia-v8.vercel.app. Dictamen en [CERTIFICACION.md](../v8/CERTIFICACION.md).
