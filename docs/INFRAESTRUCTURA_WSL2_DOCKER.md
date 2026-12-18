# Infraestructura para la evaluación oficial PLE — estrategia WSL2 + Docker en D:

Estado medido el 18-12-2026: WSL 3.0.5 (admite `--install --location`, `--manage --move` y `--set-sparse`); la única distro es `docker-desktop`, detenida; el daemon de Docker está detenido; no existe `%USERPROFILE%\.wslconfig`; Docker Desktop usa la carpeta de datos por defecto (en C:). Quedan 23,2 GB libres en C: y 136,3 GB en D:.

**Nada de esto se ha ejecutado.** Instalar una distro, cambiar `.wslconfig` o mover el disco de Docker modifica la configuración del sistema, requiere privilegios de administrador y debe hacerlo el usuario.

## 1. Requisitos de RAM y CPU para las 29 tareas (fuente: `eval/README.md` y `eval/run.py` del kit)

| Componente | CPU | Memoria |
|---|---|---|
| Contenedor de tarea | 2 a 4 | 4 a 12 GB (según el `task.toml` de cada tarea) |
| Contenedores de serve + egress (por tarea) | 2 | 4,25 GB |
| **Ranura de la tarea más grande** | **6** | **16,25 GB** |
| Verificador (al calificar) | — | Un contenedor adicional por tarea |

`eval/run.py` calcula la concurrencia como `min(CPU de Docker / CPU por ranura, memoria de Docker / memoria por ranura)`, con un mínimo de 1.

**Equipo actual:** 15,8 GB de RAM física y 12 hilos.
- La VM de WSL no puede recibir 16,25 GB sin dejar a Windows sin memoria. Un límite razonable es 12 GB, más swap en D:.
- Con 12 GB caben las tareas cuyo contenedor pide hasta unos 7,5 GB (7,5 + 4,25 ≈ 11,75 GB). Las tareas de 8 a 12 GB solo correrían con swap: lento y con riesgo de OOM, y los verificadores con límite de tiempo puntúan peor bajo contención.
- No se sabe qué tareas superan los 7,5 GB hasta leer los `task.toml` del dataset (requiere el token de Hugging Face). Primer paso, al tener acceso: tabular `cpus` y `memory_mb` de las 29 tareas con un script de solo lectura.
- **Conclusión:** el equipo local sirve para desarrollar, para `kit check` y para un subconjunto del dev set. La corrida completa de las 29 tareas, que es la que produce los `artifacts/` enviables, debe hacerse en una máquina remota (sección 4).

Disco: unos 10 GB de imágenes base, más unos 17 GB de imágenes de mundo MCP, más las imágenes de tarea y las ejecuciones. Hay que reservar **al menos 100 GB en D:**.

## 2. Pasos en Windows (los ejecuta el usuario, como administrador)

1. Ubuntu instalado directamente en D:
   ```powershell
   wsl --install -d Ubuntu-24.04 --location D:\WSL\Ubuntu-24.04 --no-launch
   ```
   Si la distro ya existe en C:, se puede mover con `wsl --manage Ubuntu-24.04 --move D:\WSL\Ubuntu-24.04`.
2. `%USERPROFILE%\.wslconfig`:
   ```ini
   [wsl2]
   memory=12GB
   processors=10
   swap=16GB
   swapFile=D:\\WSL\\swap.vhdx

   [experimental]
   sparseVhd=true
   ```
   Después: `wsl --shutdown`.
3. Docker Desktop:
   - Settings → Resources → Advanced → *Disk image location* = `D:\DockerDesktop`.
   - Resources → WSL integration → activar Ubuntu-24.04.
   - Arrancar el daemon.
4. Comprobación: `docker info` debe mostrar un servidor con unos 10 CPU y unos 12 GB.

## 3. Pasos dentro de Ubuntu (WSL)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh          # uv
uv tool install harbor==0.20.0 --with websockets          # Harbor, versión exigida por el kit
git clone https://github.com/google-research/ple.git ~/ple
git clone "/mnt/d/HORUS IA" ~/horus-khepri                 # la entrada vive en el sistema de archivos Linux
git -C ~/horus-khepri config core.autocrlf input
cd ~/ple && uv run python -m kit validate ~/horus-khepri  # no requiere modelo ni Docker
```

Credenciales (solo con autorización explícita y en `~/ple/local.env`, nunca en la entrada):
- `HF_TOKEN`: después de aceptar los términos del dataset.
- `MODEL_PROXY_URL` y `MODEL_PROXY_KEY`: `kit/model_proxy/start.sh` sobre Vertex AI. **Se factura**, así que requiere un presupuesto aprobado.

## 4. Alternativas de ejecución remota que cumplen las reglas

Las reglas permiten generar `artifacts/` en cualquier máquina, siempre que salgan de `eval/run.py` con el harness y el `model_api` enviados. El kit exige un daemon Docker **local** a la máquina que lo ejecuta (no acepta un `DOCKER_HOST` remoto), así que la opción remota es una VM Linux completa que ejecute el kit.

| Opción | Ventajas | Riesgos y requisitos |
|---|---|---|
| VM x86-64 en Google Compute Engine (mismo proyecto GCP que Vertex AI) | Una sola facturación y una sola autenticación para el proxy; latencia baja hacia Vertex AI | Coste por hora: hay que consultar la tarifa vigente antes de aprobarla. Apagar la VM al terminar |
| VM x86-64 en otro proveedor (Azure, AWS) | Flexibilidad de tamaños | El proxy sigue llamando a Vertex AI, así que hace falta exportar credenciales de GCP a la VM con cuidado |
| GitHub Codespaces o un servidor Linux propio | Sin otra cuenta en la nube | Hay que confirmar soporte de Docker, disco de 100 GB o más y suficiente RAM; los límites del plan pueden no alcanzar |

Dimensionamiento mínimo para las 29 tareas una a una: **8 vCPU, 32 GB de RAM y 200 GB de disco SSD, x86-64**. Hay que evitar ARM, porque la emulación de `linux/amd64` penaliza los verificadores con límite de tiempo. Con 16 vCPU y 64 GB caben unas 2 tareas en paralelo.

Cumplimiento: el harness corre detrás del proxy de salida del kit; las claves viven solo en el `local.env` de la VM; solo se procesan tareas del dev set público; los `artifacts/` se generan con `eval/run.py` y se suben con git. No se precisan aquí precios por hora porque no se han verificado; hay que consultarlos en la calculadora oficial del proveedor el día de la aprobación.

> Nota: el texto de la misión se cortó en «Investigar alternativas de ejecución remota que cum…». Se ha interpretado como «que cumplan las reglas del concurso». Hay que confirmarlo.
