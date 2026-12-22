# HORUS IA V7 RA: certificación final

ANURYX SYSTEMS, 22-12-2026.

## Veredicto

| Entrega | Veredicto | Motivo |
|---|---|---|
| Plataforma pública | **GO** | Funciona de extremo a extremo con el motor real |
| Conversación con modelo | **Pendiente de clave** | El código está probado con un proveedor simulado. Nunca ha respondido con un modelo real en V7 |
| Envío a PLE | **NO-GO** | Faltan los artifacts de 29 tareas y los dos pilotos dieron 0.0 |

## Enlaces

- **Sitio:** https://horus-ia-v7.vercel.app
- **API:** https://horus-ia-v7.vercel.app/api/docs
- **Código:** https://github.com/dyann1984/horus-ia/tree/v7-ra-production (repositorio privado)

## Confirmaciones de código

| Commit | Contenido |
|---|---|
| `2f2e8ec` | Punto de partida estable |
| `1eebd72` | Corrección de momentos en vigas |
| `4843318` | Backend AMON RA |
| `64509b8` | Interfaz, despliegue y CI |

## Resultados medidos

| Prueba | Resultado |
|---|---|
| Pruebas de Python (motor y API) | 395 de 395 |
| Pruebas unitarias de la web | 6 de 6 |
| Extremo a extremo en local, escritorio y 360 px | 31 de 31 |
| Extremo a extremo en el sitio público | 31 de 31 |
| Motor V7: problemas de solución exacta | 455 de 455 |
| Motor V7: errores del 5 % detectados | 455 de 455, sin falsas alarmas |
| Vulnerabilidades conocidas en dependencias | 0 en Python, 0 en npm |

Las pruebas de extremo a extremo usan el motor real. La única respuesta alterada es un corte de red provocado para comprobar el mensaje de error. Los 455 problemas son un banco interno, no una puntuación de PLE.

## Fases

| Fase | Estado |
|---|---|
| I. ANKH, auditoría | Completa: `HORUS_V7_AUDIT.md` |
| II. AMON RA, backend | Completa |
| III. EYE OF HORUS, interfaz | Completa: 6 pantallas |
| IV. AEGIS PRIME, seguridad | Completa, con riesgos declarados: `docs/v7/SEGURIDAD.md` |
| V. OBELISK, infraestructura | Parcial: GitHub y Vercel activos. Falta la clave de Groq. Supabase no está conectado |
| VI. MAAT, pruebas | Completa salvo la conversación con un modelo real |
| VII. ASCENSION, entregables | Completa salvo los artifacts de PLE |

## Presupuesto: 0 USD

- El proyecto está en el plan Hobby de Vercel, gratuito, según `vercel teams ls`.
- No se introdujo ninguna tarjeta ni se activó ningún servicio de pago.
- V7 no ha hecho ninguna llamada a un modelo: el servidor no tiene clave.
- El código fija el presupuesto en 0 USD y solo admite proveedores gratuitos.

No se ha leído la página de facturación de Vercel ni la de GitHub.

## Limitaciones

1. **Historial temporal.** El servidor puede reiniciarse. El navegador guarda una copia de los cálculos.
2. **Supabase sin conectar.** Crear el proyecto y sus claves corresponde a la titular de la cuenta.
3. **Límites de uso por instancia.** No son globales.
4. **Evidencia sin declarar.** El formulario no pide la fuente de cada dato y AEGIS lo indica.
5. **V6 frente a V7.** El motor solo cambia en vigas. V7 aporta la plataforma, no una mejora demostrada en tareas de PLE.
6. **La corrección de vigas no está en `ple-official`.** El candidato oficial no se ha tocado.

## Documentos

- `docs/v7/MANUAL_TECNICO.md`, `docs/v7/MANUAL_USUARIO.md`, `docs/v7/SEGURIDAD.md`
- `docs/ple_submission_v7/`: Writeup, imágenes y lista de requisitos
