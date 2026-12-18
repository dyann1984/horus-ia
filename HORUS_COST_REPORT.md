# HORUS PHOENIX CLOUD V1 — Informe de costos

Presupuesto autorizado: **0 MXN / 0 USD**. Gasto real hasta el 18-12-2026: **0 USD**.

| Recurso | Uso en esta operación | Costo | Protección contra cargos |
|---|---|---|---|
| GitHub (repositorio privado) | 1 repositorio | 0 | Plan gratuito |
| GitHub Actions | Ejecuciones de CI de esta rama (ver `HORUS_BENCHMARK_RESULTS.json`) | 0, dentro de 2.000 min/mes | Sin método de pago: al agotarse la cuota se bloquea, no se cobra |
| GitHub Codespaces | Ninguno (no creado) | 0 | Igual: 120 horas-núcleo y 15 GB-mes, luego bloqueo |
| Oracle Cloud | Ninguno (exige tarjeta) | 0 | No registrado |
| Groq / OpenRouter / HF | Ninguno (sin claves) | 0 | `HORUS_MAX_USD=0`; los proveedores de pago o de precio desconocido se excluyen por código (`test_zero_budget_never_uses_paid_or_unknown_price`) |
| Vertex AI / modelo `google-cloud` | Ninguno | 0 | No hay proyecto de facturación |
| Supabase / Vercel / Kaggle | Ninguno | 0 | No se crearon cuentas |
| Equipo local | Pruebas ligeras (unos 30 s por suite; servicio de inspección detenido al terminar) | 0 | No se ejecutaron cargas pesadas ni Docker local |

## Costo para completar la evaluación oficial (estimación, no contratado)

Las 29 tareas requieren un modelo `google-cloud` a través de Vertex AI (facturado al participante) más el juez. Sin la respuesta de los organizadores ni presupuesto autorizado, ese costo **no se puede cubrir con 0 USD**. La cifra depende de los tokens reales por tarea, que no se han medido con un modelo real, así que no se estima aquí.
