# HORUS PHOENIX CLOUD V1 — Certificación interna

Fecha: 18-12-2026 · Commit verificado: `42d3452` (rama `feature/horus-phoenix-cloud`).

Esta es una verificación interna basada en pruebas reproducibles. **No** es una certificación profesional de ingeniería ni de seguridad. Tampoco es una evaluación oficial de PLE.

## Pruebas ejecutadas

| Tipo | Dónde | Resultado | Evidencia |
|---|---|---|---|
| Unitarias, integración y regresión (217, incluidas las 186 de MAAT) | Local (Windows, Python 3.13) y nube (GitHub Actions, Ubuntu, Python 3.12) | 217/217 en ambos | Run [50398519152](https://github.com/dyann1984/horus-ia/actions/runs/50398519152) |
| Regresión de ingeniería: laboratorio MAAT | Local y nube | 18/18 en validación, 12/12 fallos detectados, 34.945 llamadas de fuzzing sin defectos | `HORUS_BENCHMARK_RESULTS.json` |
| Regresión del harness frente a KHEPRI-1 | Local y nube | Sin indicadores de regresión; router 14/16 y APU 2/2, igual que antes | ídem |
| Seguridad: secretos, dependencias, análisis estático | Nube | Escaneo limpio; pip-audit sin vulnerabilidades conocidas; bandit sin hallazgos de severidad media o superior tras corregir uno real | Run 50398519152, trabajo `security` |
| Seguridad del servicio: autenticación, solo lectura, límite de frecuencia, inyección, redacción | Local y nube | Todas las pruebas pasan | `tests/test_phoenix.py` |
| Rendimiento | Local | Router: 2,1 ms por llamada. Cola: unos 300 trabajos/s. Caché de PTAH: 0,8 ms frente a 1.089 ms en frío. | `HORUS_BENCHMARK_RESULTS.json` |
| Recuperación ante fallos | Local y nube | Cambio de proveedor ante 429, 5xx y tiempo agotado; cortacircuitos; trabajos recuperados tras perder el arrendamiento; persistencia tras reinicio | `tests/test_phoenix.py` |
| Contenedor | Nube | Imagen construida; `/healthz` y `/api/status` responden; POST sin token da 401; usuario no root | Run 50398519152, trabajo `container` |

## Lo que NO se certifica

1. Ninguna de las 29 tareas PLE se ejecutó con el evaluador oficial, porque requiere el modelo `google-cloud` de pago, Docker con los recursos de las tareas y el juez. No hay puntuación PLE.
2. No hubo ninguna inferencia real con un proveedor (Groq, OpenRouter, HF), porque no hay claves configuradas. El router se probó con proveedores simulados, incluida una ejecución completa del harness a través de él.
3. No hay ningún despliegue persistente accesible desde Internet. Lo que corre en la nube es la CI, efímera por diseño.
4. Oracle Cloud, Codespaces, Supabase, Vercel y Kaggle no se aprovisionaron (ver `HORUS_PHOENIX_CLOUD_REPORT.md`).
