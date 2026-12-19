# HORUS V4 PHARAOH — Dictamen técnico interno

Fecha: 18-12-2026 · Rama `v4-pharaoh`. Es una verificación interna con evidencia reproducible (`bench/pharaoh`, `HORUS_V4_BENCHMARK.json`). **No es una certificación oficial de PLE ni una certificación profesional de ingeniería.**

| # | Objetivo | Evidencia | Dictamen |
|---|---|---|---|
| 1 | Respaldo de V3 y rama `v4-pharaoh` | Etiqueta `v3-certified` en `096e46c`; *bundle* verificado; V3 y su panel sin cambios | **GO** |
| 2 | Benchmark de 100 o más problemas | 135 problemas, 27 familias, referencias independientes de PTAH, reproducible | **GO** |
| 3 | Cinco disciplinas | Estructural 40, eléctrica 25, hidráulica 25, mecánica 30, financiera 15 | **GO** |
| 4 | THOTH | Índice verificable (archivo, líneas, hash) sin base de normas propia; no inventa | **GO** (solo pruebas unitarias; sin uso en vivo) |
| 5 | AEGIS reforzado | Fallo inyectado detectado: V3 0/135 → V4 120/135; GATE 2 sin regresión (135/135 en ambos sentidos) | **GO** |
| 6 | Menos tokens | −42,4 % en resultados repetidos de PTAH, −4,8 % en la primera llamada, −8,9 % en vivo con la misma tasa de aciertos | **GO** |
| 7 | Cuotas y concurrencia | En vivo, los 429 bajaron de 8 a 0; la cuota diaria se reporta sin reintentos inútiles. El costo es más tiempo total (306 s frente a 163 s) | **GO** con la observación de latencia |
| 8 | Vertex sin cargos | Ruta preparada y cerrada a 0 USD; diagnóstico sin conexión | **GO** (preparado, no activo) |
| 9 | Separación experimental / oficial | `official: false`; rechazo de `artifacts/` probado | **GO** |
| 10 | Regresión y comparativo | 238/238 pruebas (V3 222/222), MAAT idéntico, `kit build` PASS; informe V3 contra V4 | **GO** |
| — | Presupuesto | 0 USD gastados (Groq gratuito) | **GO** |
| — | `kit check --no-smoke` y envío oficial a PLE | FAIL en la etapa «model»; requiere el proxy de Vertex (de pago o patrocinado) y el juez | **NO-GO** |

## Dictamen

- **V4 PHARAOH como evolución técnica de HORUS: GO.** Puede integrarse cuando ANURYX lo decida; la rama queda lista para revisión.
- **Envío oficial a PLE: NO-GO.** Sin cambios: falta el acceso a un modelo `google-cloud` y al juez, y no se hará ningún envío hasta cumplir las reglas.

Pendiente, y con la cuota del nivel gratuito tardaría días:
- los 135 problemas en vivo;
- el harness completo de V4 en vivo con `gpt-oss-120b`;
- una prueba de THOTH con documentos reales.
