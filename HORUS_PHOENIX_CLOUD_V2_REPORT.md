# HORUS PHOENIX CLOUD V2 — Despliegue en GitHub Codespaces

Fecha: 18-12-2026 · Presupuesto: 0 MXN · Gasto: 0 · Commit desplegado: `4a41af6`

## 1. Permisos y cuotas

| Comprobación | Resultado |
|---|---|
| Permisos de `gh` | `codespace`, `repo`, `workflow`, `gist`, `read:org` |
| Máquinas ofrecidas para el repositorio | `basicLinux32gb` (2 núcleos, 8 GB, 32 GB) y `standardLinux32gb` (4 núcleos, 16 GB, 32 GB) |
| Cuota gratuita (documentación de GitHub) | 120 horas-núcleo y 15 GB-mes al mes; sin método de pago, el uso se bloquea al agotarse en lugar de cobrarse |
| Consumo real leído por API | **No disponible**: el informe de uso necesita el permiso `user`, que no se pidió. Estimación propia: unas 3 horas-núcleo hoy (tres creaciones de unos 20–45 min en 2 núcleos). |

## 2. Límites de consumo aplicados

| Límite | Valor |
|---|---|
| Máquina | La más pequeña: 2 núcleos (2 horas-núcleo por hora) |
| Apagado automático por inactividad | 30 min (`--idle-timeout 30m`) |
| Borrado automático tras detenerse | 72 h (`--retention-period 72h`) |
| Contenedor HORUS | 1 CPU, 1 GB de RAM, 256 procesos, sin root |
| Presupuesto de inferencia | `HORUS_MAX_USD=0` |
| Token de administrador | Secreto de Codespaces de usuario, limitado a este repositorio. Nunca se imprimió; hay una copia local fuera del repositorio en `D:\HORUS_BACKUPS\phoenix_admin_token.txt`. |

## 3. Incidencias del despliegue (todas resueltas)

1. **Primer Codespace en modo de recuperación** (Alpine): el componente Docker-in-Docker rechaza Moby con la imagen base. Solución: `"moby": false`.
2. **`remoteEnv` vaciaba el secreto** del token. Solución: eliminarlo, porque Codespaces inyecta los secretos por sí mismo.
3. **Sin servidor SSH** en la imagen de Python, así que `gh codespace ssh` no podía entrar. Solución: componente `sshd`.
4. **Las sesiones SSH no exportan los secretos.** El despliegue los lee de `/workspaces/.codespaces/shared/.env`, sin mostrarlos.
5. **El historial de auditoría del panel se perdía al reiniciar** (el archivo sí persistía). Corregido en `4a41af6`, con su prueba.

Los dos Codespaces fallidos se borraron. Solo queda `horus-phoenix-979qx74jrwp6fx9j9`.

## 4. Pruebas reales en la nube (Codespace, Linux, Python 3.12.16, Docker 29.10.2)

| Prueba | Resultado |
|---|---|
| Suite completa | **217 pruebas, OK** (7,5 s) |
| Laboratorio MAAT | 18/18, fallos 12/12, 34.945 llamadas de fuzzing, 0 defectos |
| Construcción de `Dockerfile.phoenix` | Correcta en 28 s; usuario `horus` |
| `/healthz` | `{"ok": true}` |
| POST sin token / con token incorrecto | 401 / 401 |
| Carga con inyección de prompt | 422 (rechazada y auditada) |
| Trabajo `ptah` (viga 6 m, 10 kN/m) | `done`, M_max = 45,0000000254 kN·m (exacto: wL²/8 = 45). AEGIS da UNKNOWN porque las entradas no citan fuente (GATE 1), como corresponde. |
| Trabajo `selftest` dentro del contenedor | `done`: 217 pruebas, OK |
| Trabajo `ple_task` | `failed` a propósito: exige el evaluador oficial |
| Reenvío del mismo cálculo | Deduplicado: devuelve el resultado guardado |
| `docker kill` y reinicio | Los trabajos persisten (2 terminados, 1 fallido) |
| Redespliegue con la imagen nueva | Trabajos y 18 eventos de auditoría conservados |
| Consumo del contenedor | 19 MiB de RAM, 0,15 % de CPU en reposo |
| URL sin sesión | 302 → `github.dev/pf-signin` (inicio de sesión de GitHub obligatorio) |

## 5. URL del panel (privada y autenticada)

**https://horus-phoenix-979qx74jrwp6fx9j9-8080.app.github.dev**

- Solo la abre la cuenta propietaria (`dyann1984`) con sesión de GitHub. Puerto con visibilidad `private`.
- **No es un servicio 24/7.** El Codespace se apaga tras 30 min sin actividad de terminal o SSH, y entonces la URL deja de responder. Para reactivarlo:
```powershell
gh codespace ssh -c horus-phoenix-979qx74jrwp6fx9j9 -- docker start horus-phoenix
```
El contenedor tiene `--restart unless-stopped` y los datos viven en el volumen `phoenix-data`.
- Las escrituras de la API exigen además el token de administrador.

## 6. Proveedores gratuitos

El catálogo queda así:

| Proveedor | Prioridad | Coste | Estado |
|---|---|---|---|
| Groq | 10 | Gratuito | Sin clave |
| OpenRouter `:free` | 20 | Gratuito | Sin clave |
| **Gemini AI Studio** (nuevo, nivel gratuito) | 30 | Gratuito | Sin clave |
| Autoalojado | 50 | Gratuito | Solo si se configura `HORUS_LOCAL_BASE_URL` |
| Hugging Face | 90 | Tratado como de pago | Excluido por el presupuesto de 0 USD |

**Ninguna clave está configurada, así que no se ha hecho ninguna inferencia real.** Crear las cuentas te corresponde a ti. Después:
```powershell
gh secret set GROQ_API_KEY --user --repos dyann1984/horus-ia
```
Y lo mismo con `OPENROUTER_API_KEY` o `GEMINI_API_KEY`. El nivel gratuito de Gemini y de otros proveedores puede usar los datos enviados para mejorar sus productos: solo para pruebas internas, nunca con datos de tareas ocultas.

## 7. Alternativas para las 29 tareas PLE oficiales

| Vía | Viabilidad con 0 USD | Motivo |
|---|---|---|
| Codespaces 2 núcleos (desplegado) | **No** | 2 CPU y 8 GB frente a ranuras de hasta 6 CPU y 16,25 GB; 32 GB de disco frente a ~10 GB de imágenes base más ~17 GB por mundo |
| Codespaces 4 núcleos y 16 GB | **Parcial, no recomendado** | Cabrían algunas tareas de 2 CPU, pero no las de 4–6 CPU. Solo 30 h al mes frente a ~174 h secuenciales. Además siguen faltando el modelo y el juez. |
| `kit check --no-smoke` en Codespaces | **Sí, posible** (siguiente paso) | Valida la construcción del bundle y el servidor sin modelo. No da «ready to submit» ni genera `artifacts/`. |
| GitHub Actions, repositorio privado | No | 2 vCPU, 8 GB, 14 GB y trabajos de 6 h como máximo |
| Runners públicos (4 vCPU y 16 GB gratis) | **No permitido** | Exige un repositorio público, y publicar código propietario está prohibido |
| Prueba gratuita de Google Cloud (300 USD, 90 días) | **Bloqueado** | Exige tarjeta. Además, los créditos no cubren modelos de socios gestionados, así que el juez Claude Opus 5.5 en Vertex quedaría fuera. |
| Gemini AI Studio gratuito | **No válido** para `artifacts/` | Las reglas exigen el modelo `google-cloud/<id>` a través del proxy oficial (Vertex) |
| Acceso patrocinado por los organizadores | **La única vía de 0 USD** | El correo sigue sin enviarse: pendiente de tu verificación de cuenta |

## 8. Dictamen V2

| Ámbito | Dictamen |
|---|---|
| Despliegue de HORUS en la nube (Codespaces) con panel privado | **GO**, con evidencia: URL autenticada y pruebas reales en verde |
| Servicio 24/7 | **NO-GO**: Codespaces se apaga por inactividad y Oracle exige tarjeta |
| Inferencia con proveedores gratuitos | **Pendiente**: faltan tus claves |
| Las 29 tareas PLE oficiales | **NO-GO** con 0 USD, salvo acceso patrocinado |
