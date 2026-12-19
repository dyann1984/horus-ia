# HORUS V3 — Certificación interna

Fecha: 18-12-2026 · Código: `bb28a3a`. Es una verificación interna con evidencia reproducible. **No es una certificación oficial de PLE ni una certificación profesional de ingeniería.**

| Ámbito | Evidencia | Dictamen |
|---|---|---|
| Preservación de HORUS, MAAT y PHOENIX | 222/222 pruebas en local; Codespace 217/217 y MAAT 18/18 (V2) | **GO** |
| Secreto de Groq | Existe como secreto de Codespaces limitado al repositorio privado; nunca se imprimió (solo se comprobó su presencia y longitud) | **GO** |
| Disponibilidad de `openai/gpt-oss-120b` | Aparece en `/models` en las 2 ejecuciones | **GO** |
| Inferencia real, respuestas estructuradas y llamadas a herramientas | 7/7 en la ejecución 2 (5/7 en la 1; las causas se corrigieron) | **GO** |
| Integración con PTAH, ORACLE, AEGIS y el harness | El pipeline HORUS completo resolvió viga, caída de tensión y ciclo de vida dentro de 0,5 % | **GO** |
| Recuperación ante 429 y llamadas mal formadas | 26 respuestas 429 absorbidas sin perder tareas; `tool_use_failed` reintentado | **GO** |
| Presupuesto | 0 USD en el panel y en el registro de costos | **GO** |
| Panel | Métricas reales visibles por el túnel autenticado | **GO** |
| Respaldo y persistencia | Datos del servicio y resultados copiados a `D:\HORUS_BACKUPS`; volumen persistente | **GO** |
| `kit build` oficial | PASS en el Codespace | **GO** |
| `kit check --no-smoke` | FAIL en la etapa «model» (sin el proxy de Vertex) | **NO-GO** |
| 29 tareas oficiales de PLE | Groq no es un modelo `google-cloud` válido para `artifacts/`; faltan el juez e imágenes de 17 GB | **NO-GO** |

## Dictamen

- **RA ACTIVATION (motor de IA real en la nube a 0 USD): GO.**
- **Envío oficial a PLE: NO-GO.** Sigue dependiendo de acceso patrocinado a un modelo `google-cloud` y al juez.

Esta tabla no repite límites de la evidencia que ya están en el informe: 2 ejecuciones y 3 tareas no son una estimación estadística de precisión, y AEGIS da `UNKNOWN` en datos sin fuente citada.
