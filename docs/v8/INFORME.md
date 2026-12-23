# HORUS V8: informe de la evolución a plataforma de proyectos

La auditoría posterior, con sus correcciones y las cifras de prueba vigentes, está en [CERTIFICACION.md](CERTIFICACION.md).

Base: `v7-ra-experience` (86a4e64). Rama: `v8-command-center`. Respaldo: rama `respaldo-pre-v8-86a4e64`.

## Qué cambió

HORUS tenía un motor de cálculo verificado y una conversación. Ahora tiene **proyectos**: una frase se convierte en anteproyecto, diseño preliminar, cantidades, presupuesto, programa y documentos, y todo se puede modificar por versiones.

| Requisito | Estado | Dónde |
|---|---|---|
| Identidad visual, modo claro y oscuro | Hecho | `web/app/globals.css`, `Theme.tsx` |
| Modelo isométrico, plano con cotas y cajetín | Hecho | `Iso.tsx`, `drawings.py` |
| Centro de operaciones | Hecho | `/command-center` |
| Proyecto desde lenguaje natural | Hecho, vivienda de 1 o 2 niveles | `/projects/new` |
| HORUS Agent Network | Hecho | `/network` |
| Doce especialidades con su estado | Hecho | `/spaces` |
| PDF, DOCX, XLSX, CSV, SVG y JSON, más DXF y ZIP | Hecho | Entregables |
| HORUS Scenario Lab | Hecho | `/scenarios` |
| Portada y proyecto demostrativo | Hecho | `/` |
| Fotografías de construcción | Pendiente | Ver Pendientes |

No se quitó ninguna función. La conversación pasó de `/` a `/consulta`; la red de consultas es la segunda pestaña de `/network`.

## Cómo se comprueba un proyecto

Los cálculos de ingeniería pasan por PTAH y las seis puertas de AEGIS. Además:

- el costo se calcula otra vez por explosión de insumos;
- la duración, recorriendo la cadena más larga;
- el volumen del firme, por superficie;
- los salarios se comparan con el mínimo de CONASAMI para 2027, la mano de obra con la referencia del IMSS (DOF, 6 de febrero de 2026) y el costo por m² con un rango de mercado publicado;
- cada archivo se vuelve a abrir antes de entregarse. En Excel se cambian tres precios y el total debe coincidir con una ejecución nueva del motor.

## Pruebas

| Conjunto | Resultado |
|---|---|
| Python (motor, API, seguridad, proyectos) | 490 de 490; antes 463 |
| Web, unitarias | 15 de 15; antes 10 |
| Navegador, escritorio y 360 px, contra la compilación de producción | 77 de 77 ejecutadas; 1 omitida en móvil a propósito |
| Accesibilidad con axe (WCAG 2.1 AA), 19 pantallas en claro y oscuro | 0 violaciones |
| Barrido de 2,160 proyectos | Sin fallas salvo medidas mínimas, que se avisan |

Errores encontrados y corregidos en el camino: un muro contado dos veces que inflaba el costo 4 %, y la flecha de la losa maciza leída con la unidad equivocada. Ambos tienen prueba.

## Límites

- Solo vivienda de uno o dos niveles, de 40 a 400 m², con planta rectangular.
- Sin análisis sísmico ni de viento. Las losas se analizan en una dirección.
- Es un anteproyecto. No sirve para construir ni tramitar licencias sin un Director Responsable de Obra.
- Cerca del 30 % del costo de materiales usa precios supuestos por HORUS. Los rendimientos y desperdicios también son supuestos. La aplicación los señala y deja cambiarlos.
- Los rangos publicados vienen de sitios comerciales, no de un tabulador oficial. Los mínimos de locales se tomaron de una nota que cita la norma de la Ciudad de México.
- Los proyectos viven en el navegador. Para pasarlos a otro equipo se usa el archivo JSON.
- Las doce tareas de un proyecto son deterministas y se ejecutan en secuencia. No interviene un modelo de lenguaje.
- El modelo de lenguaje y Supabase no se probaron aquí: no había claves.

## Pendientes

1. Desplegar. No se tocó producción.
2. Fotografías: faltan archivos propios o con licencia comprobable. No se usaron imágenes de terceros.
3. Sincronizar proyectos con la cuenta de Supabase.
4. Otros tipos de edificio, fachadas y cortes, sismo, unifilar e isométricos.
5. Quitar la excepción de `pip-audit` para CVE-2026-137940 cuando Pillow publique la corrección. HORUS no abre imágenes, así que no le afecta.
6. El plan gratuito de Vercel es para uso no comercial. Para vender HORUS hará falta otro alojamiento o plan.
