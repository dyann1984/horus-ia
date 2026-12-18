# HORUS PHOENIX CLOUD V1 — Auditoría de seguridad

Fecha: 18-12-2026. Alcance: `phoenix/`, `dashboard/`, `Dockerfile.phoenix`, `.devcontainer/`, CI y repositorio remoto. Es una auditoría interna, no una certificación profesional.

## 1. Controles implementados y su evidencia

| Control | Implementación | Evidencia |
|---|---|---|
| Repositorio privado | `gh repo create --private` | `gh repo view` devuelve `"visibility":"PRIVATE"` |
| Secretos fuera del código | Las claves se leen de variables de entorno en cada llamada; `.gitignore` y `.dockerignore` excluyen `.env`, claves y credenciales | `bench/secret_scan.py` sin hallazgos, en local y en CI |
| Secretos fuera de registros | `guard.redact` en la auditoría; las trazas guardan un hash, no el texto | Las pruebas verifican que ni el prompt ni el token aparecen en trazas, estado o auditoría |
| Autenticación | Bearer con `HORUS_ADMIN_TOKEN` y comparación de tiempo constante (`hmac.compare_digest`) | `test_auth_validation_and_end_to_end_job` (401) |
| Mínimo privilegio | Sin token, el servicio es de solo lectura (403). Las cargas de los trabajos solo se muestran al operador. El contenedor corre sin root. Escucha en 127.0.0.1 salvo en el contenedor. | `test_read_only_without_token_and_rate_limit`; CI comprueba `User=horus` |
| Límite de consumo | 30 escrituras por minuto y cliente, cuerpo de 128 KB, carga de 64 KB, cadenas de 20.000 caracteres, profundidad de 20, presupuesto de 0 USD, tope de 2 M tokens, RPM y RPD por proveedor | Pruebas de 429, 413, `JobError`, presupuesto y tope de tokens |
| Inyección de prompts | `guard.screen`: anulación de instrucciones, exfiltración de secretos, secuestro de rol, comandos de red o destructivos y caracteres bidireccionales invisibles. Las cargas marcadas se rechazan (422) y se audita el motivo, no el texto. | `Guard.test_injection_and_secrets`, prueba 422 |
| Validación de salidas | El JSON sale con `allow_nan=False`. Los resultados de PTAH pasan por las 6 compuertas de AEGIS. El GATE 6 revisa la integridad de los entregables. | Suite previa (186 pruebas de MAAT) |
| Cabeceras HTTP | `X-Content-Type-Options`, `Referrer-Policy`, CSP con `frame-ancestors 'none'` y `Cache-Control: no-store` | Prueba de servicio |
| Auditoría de operaciones | `audit.jsonl`, de solo anexado: arranques, envíos, rechazos y motivos | Prueba de servicio |
| Sin ejecución arbitraria | Solo los tipos de trabajo registrados; no hay ningún tipo «shell» | Prueba 400 con `kind: shell` |
| Escaneo de vulnerabilidades | CI: `pip-audit` (dependencias) y `bandit -ll` (código) | Ver `HORUS_BENCHMARK_RESULTS.json` → `ci` |
| CI con permisos mínimos | `permissions: contents: read`; la imagen se construye pero no se publica | `.github/workflows/phoenix-ci.yml` |

## 2. Riesgos residuales

1. **El filtro de inyección es heurístico.** Bloquea patrones conocidos, pero puede dar falsos negativos ante paráfrasis y falsos positivos ante textos técnicos legítimos. No sustituye el aislamiento: la defensa principal sigue siendo que los trabajos no ejecutan órdenes arbitrarias.
2. **Token único de administrador**, sin usuarios ni rotación automática. Conviene servir el panel solo tras HTTPS (los puertos reenviados de Codespaces y un proxy inverso lo hacen).
3. **`http.server` de la biblioteca estándar** no es un servidor endurecido para Internet. Exponerlo directamente a Internet no se recomienda; detrás de un proxy y con autenticación es aceptable para uso interno.
4. **El límite de frecuencia vive en memoria** y por proceso: se reinicia con el servicio.
5. **Las claves de proveedores en Codespaces** deben guardarse como *Codespaces secrets* del repositorio, nunca en `devcontainer.json`.
6. **El token de `gh` en esta máquina** tiene permisos `repo` y `workflow`. Su custodia es responsabilidad de ANURYX.
7. **Privacidad de los niveles gratuitos:** algunos proveedores pueden usar los datos enviados para mejorar sus productos. Ninguna tarea oculta ni dato confidencial debe pasar por ellos.
