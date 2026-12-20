# Misión 018 — HORUS: Pilot Activation (programación)

Fecha: 2026-12-20 · Gasto: 0 USD · Sin inferencias en esta fase · Versiones certificadas intactas

| Punto | Estado |
|---|---|
| Recursos gratuitos | La usuaria lo confirmó en la facturación de GitHub: presupuesto adicional de Codespaces de 0 USD con bloqueo de consumo y unas 106 horas-núcleo disponibles. El agente no pudo leerlo: ningún navegador tiene sesión de GitHub y el token de `gh` no tiene el scope `user`. |
| OSIRIS | **Pausado** (`horus-osiris-m013-daily`, `enabled: false`) para reservar la cuota de gpt-oss-120b. |
| AMUN | Sin cambios: se ejecuta una vez el 21-12 a las 15:20 UTC, bajo el bloqueo compartido. |
| Piloto | Tarea única `horus-ple-pilot-2026-12-21`, el 21-12 a las 20:30 UTC (modo Auto). |
| Cambio de máquina | Lo hace la tarea del piloto **en el momento de ejecutarlo**, no antes. Así AMUN corre en 2 núcleos y no gasta horas dobles. Al terminar, la tarea vuelve a `basicLinux32gb` y apaga el Codespace. |
| Script | `SKIP_CHECK=1` reutiliza el `kit check` que pasó sobre `06ee631` (ahorra unas 27 peticiones); `local.env` se borra siempre al salir (`249deca`). |

## Salvaguardas de la tarea

1. Si `gh` tiene el scope `user`, vuelve a comprobar la facturación. Se detiene si el uso de Codespaces tiene `netAmount` > 0 o quedan menos de 40 horas-núcleo. Si GitHub rechaza arrancar o cambiar la máquina, se detiene sin rodeos.
2. Espera a que AMUN libere el bloqueo, hasta 90 minutos. Si sigue ocupado, se detiene.
3. Verifica 4 CPU, 16 GB y que Docker acepte `--cpus 4 --memory 8192m`.
4. Hace 1 petición mínima para leer la cuota de gpt-oss-120b. Se detiene si quedan menos de 70 peticiones e informa cuándo estará llena. Comprueba el acceso al dataset (HEAD = 200).
5. Lanza el piloto con el runner oficial y vigila hasta 9 horas.
6. Recoge la puntuación, `results.json`, la salida de `kit artifacts`, `manifest.json`, los entregables (solo nombres y tamaños), los tokens, las llamadas, los 429, la memoria y el disco. Copia los artifacts a `bench/experimental/ple-pilot/incoming/`, sin commit.
7. Siempre al final: vuelve a la máquina pequeña, apaga el Codespace e intenta reactivar OSIRIS. Si la app no le deja, avisa a la usuaria para que la reactive.
8. Escribe el informe `MISION_018_PILOT_ACTIVATION.md` con la viabilidad de las 29 tareas, calculada con datos medidos, y el dictamen GO/NO-GO.

## Requisito operativo

La app de Claude tiene que estar abierta y el equipo encendido el 21-12 entre las 15:20 y las 20:30 UTC. Si está cerrada, la tarea se ejecuta al abrirla, y sus salvaguardas siguen activas.