# HORUS PHOENIX CLOUD V1 — Guía de despliegue

Todo lo que sigue cuesta 0 USD mientras se respeten las cuotas gratuitas. Ningún paso pide tarjeta, salvo Oracle, que queda marcado como bloqueado.

## 1. Repositorio y CI (ya hecho)

- Repositorio privado: https://github.com/dyann1984/horus-ia (ramas `main` y `feature/horus-phoenix-cloud`).
- La CI se ejecuta en cada *push* y puede lanzarse a mano con `gh workflow run "HORUS PHOENIX CI"`.
- Para evitar cargos, comprueba en GitHub → Settings → Billing que el límite de gasto de Actions y Codespaces sea 0 USD (es el valor por defecto sin método de pago).

## 2. Ejecución local (ligera, solo para inspección)

```powershell
$env:HORUS_ADMIN_TOKEN = "<elige-un-token-largo>"; .venv\Scripts\python.exe -m phoenix.server
```
Luego abre http://127.0.0.1:8080/. Sin `HORUS_ADMIN_TOKEN`, el servicio es de solo lectura.

## 3. GitHub Codespaces (requiere tu sesión)

1. Concede a `gh` el permiso de Codespaces. Abre el navegador para iniciar sesión: hazlo tú.
```powershell
gh auth refresh -h github.com -s codespace
```
2. Guarda los secretos en GitHub → Settings → Codespaces → Secrets, nunca en archivos: `HORUS_ADMIN_TOKEN` y, si los tienes, `GROQ_API_KEY` y `OPENROUTER_API_KEY`.
3. Crea un codespace de 2 núcleos, que consume la cuota a 2 horas-núcleo por hora:
```powershell
gh codespace create -R dyann1984/horus-ia -b feature/horus-phoenix-cloud -m basicLinux32gb
```
4. Dentro del codespace:
```bash
python -m unittest discover -s tests
docker build -f Dockerfile.phoenix -t horus-phoenix .
docker run -d -p 8080:8080 -e HORUS_ADMIN_TOKEN -v phoenix-data:/data horus-phoenix
```
El puerto 8080 queda reenviado como privado: su URL solo la abre tu sesión de GitHub.

5. Detén el codespace al terminar para no gastar cuota:
```powershell
gh codespace stop
```

## 4. Proveedores de inferencia (opcional, requiere tus cuentas)

| Proveedor | Variable | Modelo por defecto (confírmalo en la consola) |
|---|---|---|
| Groq | `GROQ_API_KEY` | `openai/gpt-oss-120b` (`HORUS_GROQ_MODEL` para cambiarlo) |
| OpenRouter | `OPENROUTER_API_KEY` | `openai/gpt-oss-120b:free` (`HORUS_OPENROUTER_MODEL`) |
| Autoalojado | `HORUS_LOCAL_BASE_URL` | `qwen3:8b` (`HORUS_LOCAL_MODEL`) |

`HORUS_MAX_USD` vale 0 por defecto. No lo subas sin una decisión expresa.

Para probar un proveedor de punta a punta, crea el trabajo `llm_probe`:
```bash
curl -X POST -H "Authorization: Bearer $HORUS_ADMIN_TOKEN" -d '{"kind":"llm_probe","payload":{}}' http://127.0.0.1:8080/api/jobs
```

## 5. Oracle Cloud (bloqueado)

El registro de Always Free exige tarjeta de crédito, y la regla vigente lo prohíbe. Si ANURYX lo autoriza más adelante, la imagen `Dockerfile.phoenix` funciona sin cambios en una VM Ampere A1 (arm64). Habría que construirla allí o con `docker buildx --platform linux/arm64`.

## 6. Competencia PLE

No cambia nada: `submission.yaml` y `serve.py` siguen como estaban. Para generar `artifacts/` hacen falta `eval/run.py`, Docker, Harbor y el modelo `google-cloud` de pago, o una respuesta de los organizadores con acceso patrocinado.
