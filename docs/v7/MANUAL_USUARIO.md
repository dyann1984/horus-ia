# HORUS IA V7 RA: manual de usuario

Sitio: https://horus-ia-v7.vercel.app

## Calcular

1. Abre **Intelligence Lab** y elige una calculadora.
2. Cambia los datos del ejemplo. Escribe cada valor con su unidad: `6 m`, `12 kN/m`, `200 GPa`.
3. Pulsa **Calcular**.
4. Lee la frase junto al ojo antes de usar el resultado.
5. Descarga la memoria en Word, o los datos en CSV o JSON.

Para usar opciones que no aparecen en el formulario, pulsa **Editar como JSON**. Debajo verás los campos admitidos.

## Leer el ojo

Cada parte del ojo es una comprobación.

| Aspecto | Significado |
|---|---|
| Dorado | Correcta |
| Rojo | Falla: no uses el resultado |
| Línea discontinua | Falta un dato para decidir |
| Contorno continuo | No aplica a este cálculo |

La ceja, que es la evidencia, suele quedar discontinua: HORUS no sabe de dónde sacaste los datos. Comprobarlo te toca a ti.

## Conversar

Describe el problema con tus palabras. Sin código de acceso, HORUS te dice qué calculadora lo resuelve. Con un código, si el servidor tiene un modelo configurado, conversa y calcula. Debajo de cada respuesta verás si sus cantidades coinciden con un cálculo del motor.

## Buscar en documentos

Adjunta hasta 6 archivos, 2.5 MB en total: PDF, Word, Excel, texto, CSV, DXF, SVG o IFC. HORUS cita el archivo y las líneas. Si algo no aparece, lo dice. Los archivos no se guardan.

## Otras pantallas

- **Command Center:** estado del motor, cuotas y tus ejecuciones.
- **Agent Network:** qué hace cada agente y cuáles atenderían un problema.
- **Benchmark Arena:** resultados de cada versión y una medición en vivo.
- **Admin:** solo para quien opera el servidor.

## Importante

HORUS es una comprobación automática. No sustituye la revisión y firma de un profesional responsable.
