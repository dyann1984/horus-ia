# HORUS IA V7 RA: manual técnico

## Arquitectura

Un solo proyecto de Vercel, un solo dominio:

```
Navegador ── / ........... web/     Next.js 16, React 19, TypeScript, Tailwind 4 (páginas estáticas)
         └── /api/* ...... api/index.py → amonra/ (FastAPI) → ptah, thoth, amun, anubis, osiris, harness, phoenix
```

| Ruta | Contenido |
|---|---|
| `amonra/app.py` | Rutas, límites, errores y eventos SSE |
| `amonra/engine.py` | Catálogo, cálculo, selección de calculadoras y estado medido de los agentes |
| `amonra/chat.py` | Conversación con modelo y respuesta sin modelo |
| `amonra/documents.py` | Lectura de archivos y búsqueda con THOTH |
| `amonra/bench.py`, `evidence.json` | Medición en vivo y resultados históricos |
| `amonra/security.py`, `store.py`, `config.py` | Acceso, historial y variables |
| `web/components/Eye.tsx` | El ojo: una parte por puerta de AEGIS |

La referencia completa de la API está en `/api/docs`.

## Ejecutar en local

Necesitas Python 3.12 o posterior y Node 22 o posterior.

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-api.txt uvicorn httpx
.venv/Scripts/python -m uvicorn api.index:app --port 8000
```

En otra terminal:

```
cd web
npm ci
npm run dev
```

Abre http://localhost:3000. En Linux y macOS, usa `.venv/bin/python`.

## Pruebas

```
.venv/Scripts/python -m unittest discover -s tests
cd web
npm test
npm run build
npx playwright test
```

Las pruebas de Playwright necesitan la web y la API en marcha. Con `BASE_URL` apuntan a otro sitio, por ejemplo al público. Con `PW_CHANNEL=chrome` usan el Chrome instalado.

## Desplegar

```
python deploy/stage.py <carpeta>
vercel link --yes --project horus-ia-v7 --cwd <carpeta>
vercel deploy --prod --cwd <carpeta> -e HORUS_COMMIT=<commit>
```

`deploy/stage.py` copia solo archivos confirmados en git y de una lista permitida. Los datos de campañas, las pruebas y las notas nunca se suben. El enlace con el proyecto se hace una sola vez por carpeta.

## Configurar el modelo y la administración

Las variables están explicadas en `.env.example`. Para activar la conversación con modelo hacen falta dos, en Vercel, Settings, Environment Variables, entorno Production:

1. `GROQ_API_KEY`: una clave del plan gratuito de Groq.
2. `HORUS_ADMIN_TOKEN`: un texto aleatorio de 24 caracteres o más.

Después vuelve a desplegar. En Admin puedes crear códigos de invitado. Si prefieres que cualquiera converse, define `HORUS_PUBLIC_CHAT=1`; gastará la cuota compartida.

La web usa `openai/gpt-oss-20b` en Groq para no consumir la cuota de `gpt-oss-120b`, reservada a las campañas.

## Recuperación

| Situación | Qué hacer |
|---|---|
| Un despliegue falla | `vercel rollback` vuelve al anterior |
| Se filtró un código de invitado | Cambia `HORUS_ADMIN_TOKEN` y vuelve a desplegar: se anulan todos |
| Se filtró la clave de Groq | Revócala en Groq, crea otra y sustitúyela en Vercel |
| La cuota del modelo se agotó | No hay que hacer nada: las calculadoras siguen y el chat lo explica |
| Se perdió el repositorio | `git clone horus-pre-v7-20261222.bundle` recupera todo lo anterior a V7 |

## Límites conocidos

- **Historial temporal.** Vercel reinicia las instancias. El navegador guarda los últimos 20 cálculos. Con un servidor propio y `HORUS_RA_DATA`, el historial es permanente. Supabase no está conectado.
- **Límites por instancia.** Si Vercel abre varias instancias, cada una cuenta por separado las peticiones, los tokens del día y las conversaciones. La cuota del propio plan gratuito es el tope final.
- **Cancelar** solo funciona si la petición llega a la misma instancia. El botón Detener del chat cierra la conexión y no depende de eso.
- **Sin fuente por dato.** El formulario no pide la fuente de cada valor, así que la puerta de evidencia queda en "Sin dato".
- **Plan Hobby de Vercel.** Es gratuito y para uso personal no comercial. Un uso comercial exige otro plan.

## Experiencia 7.1

| Archivo | Qué hace |
|---|---|
| `amonra/trace.py` | Eventos `step` de cada ejecución: módulo, fase, estado, duración. La interfaz solo dibuja estos eventos. |
| `amonra/reader.py` | Lee problemas completos sin modelo. Si falta o sobra un dato, no resuelve. |
| `amonra/mathlab.py` | Estudio numérico de una función, sin `eval`: solo admite una lista cerrada de operaciones. |
| `amonra/spaces.py` | Módulos de trabajo y su estado real: `ready`, `model` o `pending`. |
| `amonra/accounts.py` | Cuentas y conversaciones en Supabase con el token de cada persona. |
| `web/lib/talks.ts` | Conversaciones en el navegador (IndexedDB) y en la cuenta. |
| `brand/build.py` | Genera los recortes del logotipo oficial desde `brand/horus-ia-original.webp`. |

### Activar cuentas (opcional, plan gratuito)

1. Crea un proyecto en Supabase y ejecuta `deploy/supabase.sql` en su editor SQL.
2. En el servidor, define `SUPABASE_URL` y `SUPABASE_ANON_KEY` (la clave pública). Una clave `service_role` o secreta se rechaza.
3. Vuelve a desplegar. Cada persona con cuenta tiene `HORUS_MEMBER_CHAT_PER_DAY` mensajes con modelo al día.

`web/tests/supabase.test.ts` prueba esas reglas SQL en un Postgres en memoria. Todavía no se han probado contra un proyecto
real de Supabase.


## Proyectos (V8)

| Archivo | Qué hace |
|---|---|
| `amonra/project/brief.py` | Lee el encargo en español. Lo que no está escrito queda como supuesto o pendiente. |
| `amonra/project/layout.py` | Genera la planta, los muros y los vanos, y revisa medidas mínimas y terreno. |
| `amonra/project/run.py` | Las doce tareas, sus entregas y la validación por segunda ruta. |
| `amonra/project/costs.py`, `prices.py` | Matrices, explosión de insumos y precios con su fuente y fecha. |
| `amonra/project/schedule.py` | Ruta crítica. |
| `amonra/project/scenarios.py` | Comparación y búsqueda de alternativas. |
| `amonra/project/files.py`, `drawings.py` | Los ocho entregables y sus comprobaciones. |
| `amonra/project/disciplines.py` | Las doce especialidades y su estado real. |
| `web/lib/projects.ts` | Proyectos en IndexedDB, versiones y avance. |

Después de cambiar el motor de proyectos, ejecuta `python -m amonra.project.demo`: la portada muestra ese resultado y una prueba los compara.
