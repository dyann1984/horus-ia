# HORUS IA V7 RA: auditoría inicial (ANKH)

Fecha: 22-12-2026.

## Punto de partida

- **Último commit estable:** `2f2e8ec` en `v6-osiris`, con 361 de 361 pruebas correctas.
- **Respaldo:** paquete git completo `horus-pre-v7-20261222.bundle`, fuera del repositorio y verificado con `git bundle verify`.
- **Rama de trabajo:** `v7-ra-production`, creada desde ese commit en un árbol de trabajo separado. Ninguna rama anterior cambió.

## Qué había y qué se hizo con ello

| Pieza | Estado encontrado | Decisión en V7 |
|---|---|---|
| PTAH, 27 calculadoras | Funciona sin modelo | Se reutiliza, con una corrección en vigas |
| AEGIS, 6 puertas | Funciona | Se reutiliza y se muestra en la interfaz |
| THOTH, búsqueda documental | Funciona | Se reutiliza sobre archivos en memoria |
| Bucle de agente (`harness.py`) | Pensado para tareas en contenedor | Se reutiliza con herramientas restringidas |
| Enrutador PHOENIX | Cuotas y presupuesto | Se reutiliza, solo con proveedores gratuitos |
| Panel PHOENIX | Panel de operación básico | Se conserva; V7 usa una interfaz nueva |
| SPHINX (`ple-sphinx-recovery`) | Entra en conflicto con V6 en `harness.py` y `horus_tools.py` | No se integra |
| Interfaz web y API pública | No existían | Se construyen |

## Defectos encontrados

1. **Vigas: momento extremo subestimado.** PTAH evaluaba el momento solo a la derecha de cada sección. Con un empotramiento en el extremo derecho daba 39.50 en lugar de 40 kN·m, y con un momento aplicado 3.92 en lugar de 4. Corregido en `1eebd72`, con pruebas de solución exacta. **V5, V6 y `ple-official` conservan el error.**
2. **Comparación en vivo sesgada.** Un primer recuento contaba como fallos los problemas que la cuota del proveedor no dejó ejecutar. Corregido antes de publicar: ahora se comparan los 36 problemas comunes.
