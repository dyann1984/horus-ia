# Misión 017 — HORUS: First Official Pilot

Fecha: 2026-12-20, 17:44–18:00 UTC · Candidato `ple-official` `06ee631` (etiqueta `ple-candidate-001`) · Gasto: **0 USD** · Repositorio privado · AMUN, OSIRIS y ANUBIS sin cambios

## Dictamen: **NO-GO** para las 29 tareas por ahora. El piloto `wind-diaphragm-shear` **no se pudo lanzar**

| | Resultado real |
|---|---|
| `kit check` oficial | **PASS en las 7 etapas** (exit 0) con el modelo declarado `google-cloud/gpt-oss-120b`, servido por la pasarela local → Groq |
| Piloto `wind-diaphragm-shear` | **No ejecutado.** La tarea exige un contenedor de 4 CPU y el Codespace tiene 2: Docker lo rechaza («range of CPUs is from 0.01 to 2.00, as there are only 2 CPUs available»). Además, solo quedaban 26 de las 100 peticiones diarias de gpt-oss-120b. |
| Puntuación, entregables, artifacts y manifiesto | **No existen**: no hubo ejecución de la tarea. No se presenta ninguna cifra inventada. |

El bloqueo es **de hardware y de cuota, no del arnés ni de las reglas**. Se resuelve con una máquina de 4 CPU (disponible gratis para este repositorio) y un día de cuota completa (sección 6).

## 1. HF_TOKEN y acceso al dataset

- El secreto `HF_TOKEN` está en el Codespace (shell de login y `.env` compartido). Su valor no se ha mostrado en ningún momento.
- `whoami`: token válido, de lectura.
- `tasks/wind-diaphragm-shear/task.toml` responde **200 con token y 401 sin token** en `main`, en `cff3e54` y en `b3857a3`: el acceso está concedido.
- **Revisión:** la rama `main` del dataset es `cff3e546…`. Según el código del kit (`eval/run.py:747`) y la ficha del dataset, el runner oficial descarga la última revisión y la registra en `results.json`. La revisión fijada en `dev_set.yaml` (`b3857a3`) sigue accesible. Son compatibles.

## 2. Condiciones de uso: sin incompatibilidad

| Condición | Cómo se cumple |
|---|---|
| HF: no entrenar ni destilar con los datos | No se entrena nada. |
| HF: no exponer los datos a un modelo o agente mientras se evalúa en PLE (es decir, no darle los verificadores ni las respuestas) | El runner oficial aísla el verificador en su propio contenedor. El arnés solo recibe el enunciado y los archivos de trabajo, igual que con el proveedor oficial. Del dataset solo se leyeron las líneas de recursos de un `task.toml`. |
| HF: no redistribuir | Los datos se quedan en el Codespace (caché del kit). No se copió ningún archivo de tarea a este PC ni al repositorio. Ni siquiera se envió el enunciado de la tarea al modelo, porque no se ejecutó. |
| Kaggle: artifacts con un modelo o clave personal, declarados en la Writeup | Groq gpt-oss-120b (clave personal), declarado en `WRITEUP_DRAFT.md` junto al juez. |
| Proveedor | Groq: «By default, Groq does not retain customer data for inference requests» (console.groq.com/docs/your-data, leída hoy). |

## 3. Cuota de Groq (cabeceras reales, 17:44 UTC)

| Modelo | Peticiones restantes / día | Recarga completa en |
|---|---|---|
| `openai/gpt-oss-120b` (arnés) | **26 / 100** | 17 h 45 min (≈ 4,2 peticiones/hora) |
| `qwen/qwen3.8-27b` (juez) | 99 / 100 | 14 min |

- Tras el `kit check` quedan **unas 2** peticiones de gpt-oss-120b.
- El bloqueo de campañas estuvo libre en todo momento. No había procesos de AMUN ni de OSIRIS.

## 4. Mediciones reales (`kit check`, `06ee631`)

| Medida | Valor |
|---|---|
| Etapas | submission.yaml, files (185), build, model, listen, smoke, mcp: **PASS**; artifacts: WARN («no artifacts/ yet») |
| Build | bundle de 115 MiB en 80 s |
| Modelo | primera respuesta en 1,7 s a través del egress proxy |
| smoke | 12 peticiones, 7 295 tokens de entrada / 316 de salida, 19 s |
| mcp | 13 peticiones, 6 636 / 448, 64 s |
| Total | ≈ 27 peticiones al modelo (incluidos 2–3 reintentos) y ≈ 14 700 tokens, con 22 respuestas 200 en la pasarela |
| Errores | 1 × 429 por el límite por minuto (10 RPM) en la etapa mcp, reintentado por el arnés; la etapa pasó. Avisos de la interfaz web de LiteLLM, sin efecto. |
| Memoria | Pico muestreado de 129 MiB (contenedor de build). Los contenedores serve viven menos que el intervalo de muestreo (15 s), así que no se midió su pico. |
| Almacenamiento | +0,76 GB en Docker (imágenes +0,18 GB, caché de build +0,58 GB); quedan 14 GB libres en `/var/lib/docker` |
| Costo | 0 USD de inferencia (plan gratuito de Groq). Las horas de Codespaces corren contra la cuota gratuita; su saldo no se puede leer desde aquí sin ampliar los permisos de `gh` (no se pidieron). |

La evidencia está en `evidence/kit_check_m017_06ee631.log`, sin secretos.

## 5. Recursos que exige el piloto (`task.toml`, solo la sección de recursos)

| | CPU | Memoria |
|---|---|---|
| Contenedor de la tarea | 4 | 8 192 MB |
| Serve y egress del arnés (kit) | 2 | 4,25 GB |
| Codespace actual (`basicLinux32gb`) | 2 ❌ | 7,9 GB ❌ |
| **Codespace `standardLinux32gb`** (disponible para el repositorio) | 4 ✅ (Docker acepta límites ≤ CPU del host) | 16 GB ✅ (12,25 GB necesarios) |
| Este PC (i7-8750H, Docker Desktop y WSL2 ya instalados) | 12 hilos ✅ | 15,8 GB (justo) |

Otros límites de la tarea: build del entorno ≤ 40 min, agente ≤ 6 h, verificador de 4 CPU / 8 GB ≤ 80 min. El entorno del agente tiene red «public» y el agente ninguna salvo el modelo.

## 6. Viabilidad de las 29 tareas antes del 5-ene-2027

Lo que sí está medido hoy:
- **Coste fijo del arnés:** el ciclo plan → trabajo → revisión gasta unas 12 peticiones incluso en una tarea trivial (smoke).
- **Cuota diaria de gpt-oss-120b:** 100 peticiones, compartida con la campaña OSIRIS.
- **Máquina:** el piloto necesita 4 CPU. Ninguna tarea cabe en el Codespace actual, y la máquina de 4 CPU consume las horas gratuitas el doble de rápido.

Lo que **no** está medido: las peticiones, los tokens y el tiempo de una tarea oficial. Sin ese dato la viabilidad no se puede afirmar. Los límites duros conocidos son:
- con 1 tarea a la vez y ≤ 100 peticiones al día, el techo es **1–3 tareas al día** según su tamaño;
- del 22-12 al 3-01 hay 13 días: entre **13 y 39 tareas como máximo**, y solo si la campaña OSIRIS cede la cuota;
- las tareas que superen unas 100 peticiones no pueden terminar con este proveedor.

**Conclusión:** completar las 29 tareas es posible solo en el escenario favorable, con ≤ 33 peticiones por tarea, la máquina de 4 CPU y OSIRIS en pausa. El piloto decide si estamos en ese escenario.

## 7. Cuándo y cómo reanudar (requiere 2 decisiones de la usuaria)

1. **Cambiar el Codespace a `standardLinux32gb` (4 CPU / 16 GB).** Es un ajuste de la cuenta; consume las horas gratuitas el doble de rápido. Hay que comprobar antes el saldo en https://github.com/settings/billing/summary, con el límite de gasto en 0 USD. Debe hacerse **cuando no corra AMUN**: su tarea programada va del 21-12 a las 15:20 UTC hasta ≤ 20:20 UTC.
2. **Liberar la cuota de gpt-oss-120b.** La campaña OSIRIS diaria (12:00–14:40 UTC) la consume. Si se pausa el 21-12, el cubo está casi lleno (≈ 100 peticiones) hacia las **20:30 UTC del 21-12**, justo después de AMUN.

**Propuesta:** piloto el **21-12 a las 20:30 UTC**, en `standardLinux32gb`, con la campaña OSIRIS pausada ese día. Sin pausar OSIRIS, la cuota completa no vuelve hasta unas 18 h después de su ejecución.

## 8. Archivos

- En `ple-submission-prep`:
  - este informe;
  - `evidence/kit_check_m017_06ee631.log`;
  - `pilot/pilot_one_task.sh`, con el nuevo modo `CHECK_ONLY`, que ejecuta solo el `kit check`.
- En el Codespace (no se publica): `/workspaces/ple-pilot/kitcheck-20261220T174649Z/`. El `local.env` con secretos se borró.
