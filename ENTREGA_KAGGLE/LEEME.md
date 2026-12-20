# Qué adjuntar en Kaggle

**Estado: borrador. No enviar todavía.** Las tres ejecuciones medidas han puntuado 0.0. Faltan las evaluaciones del 29 de diciembre al 4 de enero.

| Archivo | Dónde va |
|---|---|
| `WRITEUP.md` | Texto del Writeup. Antes de pegar la versión final: quitar la nota DRAFT y completar cada [PENDING] |
| `figures/fig1_architecture.png` | Galería: figura 1, arquitectura |
| `figures/fig2_score_vs_cost.png` | Galería: figura 2, puntuación frente a tokens |
| `figures/fig3_failures.png` | Galería: figura 3, fallos |
| `HORUS_Technical_Report.pdf` | Adjunto: informe técnico |
| `REPRODUCE.md` | Adjunto: cómo repetir las pruebas y evaluaciones |
| `measured_runs.csv` | Adjunto: datos de las ejecuciones medidas |
| `figures/fig4_tokens.png` | Opcional: ya está dentro del informe |

Los `.svg` son las mismas figuras en formato editable.

## Antes de pulsar Submit

1. El repositorio de GitHub es privado. El jurado no podrá abrir el enlace si no se hace público o no se le da acceso con la GitHub App del concurso.
2. El Writeup debe llevar el hash de 40 caracteres del commit final.
3. El enlace de Vercel abre otra aplicación de HORUS, no el candidato evaluado. Si se mantiene, conviene decirlo en su descripción.
4. Cierre: 5 de enero de 2027, 17:59 en el centro de México (23:59 UTC).

La carpeta se regenera desde el repositorio con `python docs/ple_submission/build_package.py --out "D:\HORUS IA\ENTREGA_KAGGLE"`.
