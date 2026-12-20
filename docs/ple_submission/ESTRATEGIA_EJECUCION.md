# Estrategia de ejecución de los 29 dev tasks oficiales (0 USD)

Estado: diseño. Nada se ha ejecutado contra el dataset oficial, porque todavía no hay acceso.

## 1. Requisitos que fija el kit (verificados en `eval/README.md` y `docs/artifacts.md`, kit `5cf736f`)

- **Recursos por tarea:**
  - contenedor de la tarea: de 2 a 4 CPU y de 4 a 12 GB de memoria;
  - contenedores serve y egress: 2 CPU y 4,25 GB más;
  - con el dev set completo, el kit dimensiona cada hueco para la tarea más grande (6 CPU y 16,25 GB).
- **Imágenes:**
  - 12 tareas `rubric` usan «world images» de unos **17 GB**, que se construyen una sola vez y tienen al menos 1 h de margen para el build;
  - hacen falta unos **10 GB** más para las imágenes base.
- **Tiempo:** el límite es **6 h por tarea**.
- **Juez:** 17 tareas necesitan juez (`rubric` y `checks-judge`).
- **Ejecuciones parciales:** `eval/run.py --tasks <id>` actualiza solo esas carpetas de `artifacts/` y deja intactas las demás. Así se puede ejecutar por lotes **sobre el mismo checkout de la entrada**, sin editar nada a mano.
- **Coherencia del arnés:** si el arnés cambia entre lotes, `kit artifacts` avisa de que hay «older» tasks. Por eso **todos los lotes deben usar el mismo commit `ple-official`**.

## 2. Modelo: declarar `google-cloud/gpt-oss-120b` y servirlo con Groq gpt-oss-120b

- **La ruta compatible con el kit:**
  - `submission.yaml` declara `google-cloud/gpt-oss-120b` (rama `ple-official`, `06ee631`);
  - `eval/run.py` lo resuelve con `MODEL_PROXY_URL`, que apunta a una pasarela LiteLLM local (`pilot/litellm_groq.yaml`), y esa pasarela sirve el nombre `gpt-oss-120b` desde Groq con el mismo modelo.
- **Por qué esta ruta:**
  - el manifiesto registra el `model_api` declarado y el `harness_tree` del commit, así que `kit artifacts` los acepta como «same»;
  - si se ejecutara con `openai-compatible/...` y luego se cambiara el yaml, `kit artifacts` avisaría de que el arnés cambió después de los artifacts, porque `submission.yaml` forma parte del digest.
- **Respaldo en las reglas:** Kaggle permite expresamente este uso de un modelo personal, siempre que se declare en la Writeup. El correo pendiente pide confirmarlo.
- **Juez:** un modelo distinto en Groq, a través de la misma pasarela (`JUDGE_BASE_URL`), declarado en la Writeup. Los organizadores vuelven a calificar con el juez oficial.
  - El modelo concreto está **por confirmar** en la lista de modelos de Groq.
  - No puede ser gpt-oss-20b mientras dure la campaña AMUN.

## 3. Infraestructura gratuita: dónde cabe cada tarea

| Opción | Recursos | Encaja con | Estado |
|---|---|---|---|
| Codespace actual (`basicLinux32gb`) | 2 núcleos, 8 GB, 32 GB de disco (15 GB libres) | Solo tareas `checks` pequeñas (tarea de 4 GB + serve de 4,25 GB ≈ al límite). Las world images de 17 GB no caben en disco. | Disponible, con el `kit check` ya validado ahí |
| Codespace de 4 núcleos / 16 GB | Consume las horas gratuitas el doble de rápido | Tareas de hasta 8 GB | Cambiar el tipo de máquina es una acción de la usuaria; hay que ver primero las horas que quedan |
| Este PC con WSL2 + Docker | 15,8 GB de RAM y disco local | La mayoría de las tareas, una a una, y las world images | Requiere instalar WSL2 y Docker (aprobación de la usuaria) |
| GitHub Actions (repo privado) | 2 núcleos, 7 GB, unos 14 GB de disco, 6 h por job | Tareas pequeñas. El tope de 6 h coincide justo con el límite por tarea. | Minutos gratuitos limitados; las claves irían como secrets |

Notas:
- Las cifras de cuotas gratuitas de GitHub son de memoria y hay que comprobarlas en la página de facturación (enlace en `ACCIONES_MANUALES.md`) antes de usarlas.
- **Descartadas:** Kaggle Notebooks y Colab (no tienen Docker), las nubes «always free» que piden tarjeta (riesgo de cargo) y cualquier cuenta adicional para multiplicar cuotas (va contra los términos del proveedor).

## 4. Tokens: el cuello de botella real

- **Cuota de Groq gpt-oss-120b:** 200 000 tokens/día (TPD) y 8 000 TPM.
- **Lo que gastan nuestros problemas propios:** entre 45 000 y 60 000 tokens cada uno.
- **Lo que gastará un dev task oficial:** no está medido. Son tareas mucho más largas, de hasta 6 h y con varios entregables; lo mide el piloto.
- Escenarios, solo para dimensionar y sin ser resultados:

  | Tokens por tarea | Días de Groq para 29 tareas | ¿Llega al 5-ene? |
  |---|---|---|
  | 100 k | ≈ 15 | Al límite |
  | 300 k | ≈ 44 (una tarea de 300 k no cabe en un solo día) | No |

- **Si no llega, la decisión es priorizar, no gastar:**
  1. ejecutar primero las tareas `checks` deterministas, más baratas y donde PTAH aporta más;
  2. a cada tarea sin artifacts el kit la cuenta como 0, pero la entrega sigue siendo válida;
  3. un segundo proveedor gratuito de **gpt-oss-120b** (mismo modelo) puede sumar cuota, previa verificación de sus términos y límites en su página oficial.
- **Coordinación con las campañas:** la campaña OSIRIS usa la misma cuota de gpt-oss-120b, de 12:00 a 14:40 UTC. Si el candidato ya está decidido, conviene **pausar la campaña OSIRIS** durante la generación de artifacts. Es una decisión de la usuaria.

## 5. Piloto oficial (en cuanto exista `HF_TOKEN`)

`pilot/pilot_one_task.sh`:
- **Antes de empezar:**
  - se niega a arrancar sin `HF_TOKEN`;
  - corre bajo el bloqueo compartido de campañas.
- **Arranque:** levanta la pasarela y ejecuta `kit check` y `eval/run.py --tasks <id>`.
- **Mediciones:**
  - tiempo total;
  - memoria por contenedor, muestreada cada 15 s;
  - disco de Docker antes y después;
  - tamaño de `artifacts/<id>`;
  - score y tokens de `results.json`;
  - resultado de `kit artifacts`.

Tarea propuesta: `wind-diaphragm-shear`. Es estructural, se califica con `checks` (sin juez) y es de cálculo, que es el terreno de PTAH. Además debería caber en el Codespace. Si el piloto muestra que no cabe, se repite en WSL2.

## 6. Calendario

| Fecha | Paso |
|---|---|
| Al llegar el acceso al dataset | Piloto de 1 tarea; decidir infraestructura y orden de tareas con los datos medidos |
| +1 día | Lote 1: tareas `checks` pequeñas en el Codespace |
| Siguientes | Lotes por día según la cuota; las world images, en WSL2 si se aprueba |
| 2–3 ene | Segundo modelo en un subconjunto (criterio Cross-Model); figuras |
| 4 ene | `kit check` y `kit artifacts`, commit de `artifacts/` en `ple-official`, push |
| 5 ene | Enviar la Writeup antes de las 23:59 UTC |
